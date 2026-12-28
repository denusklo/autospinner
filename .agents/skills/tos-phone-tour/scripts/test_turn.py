"""Offline turn-loop tests. All device I/O is a mock, including the injector."""
import atexit
import shutil
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import drag
import ocr_cache
import strict_cache
import defender
import turn

# Saved local evidence (not in Git): in a builder worktree set TOS_SHOTS=<main folder>/phone/screenshots.
SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE/'screenshots')

# Work order 60 round 3: the tests must not read the user's private answer store. In the main folder phone/datasets/review is real and
# large (7 MB: labels, questions, crops); every turn of every test read it (special_cells.KnownStates, board_answers) and one test took
# 100 s instead of 1 s, so whole shards hit the 180 s guard, while a worktree (no store) was fast. All tests run against a store that does
# not exist, as in a worktree; the three tests that are about the saved answers read REAL_REVIEW (skip when it is absent).
REAL_REVIEW = Path(os.environ.get('TOS_REVIEW') or turn.PHONE/'datasets/review')
_ISOLATED = tempfile.mkdtemp(prefix='turn-no-review-')
atexit.register(shutil.rmtree, _ISOLATED, True)
os.environ['TOS_REVIEW'] = str(Path(_ISOLATED)/'review')   # never created
import known_states
import review_queue
known_states.REVIEW = review_queue.REVIEW = Path(_ISOLATED)/'review'

ocr_cache.install()  # OCR model output replayed from fixtures/ocr-cache.json; everything after the model runs for real


# --- speed helpers (same behaviour, no repeated heavy work) ---------------------------------------
# 1. The Node planning runs (`autospin.js --inspect-cells` and `--dry`) are replayed from a small committed fixture
#    keyed by (code hash of autospin.js/algorithm.js/parallel.js without comments, command, frame bytes).
#    Any code change, or a frame the fixture does not know, runs the real Node process instead (slow, correct).
#    One test (test_two_turns_and_result_real_dry_solver) always uses the real solver end to end.
#    Regenerate: TURN_CACHE_WRITE=1 .venv/Scripts/python .agents/skills/tos-phone-tour/scripts/test_turn.py
#    (work order 60: the file keeps only the entries that run used, and under FREEZE_CACHE=strict, which run-tests.js sets, a miss is
#    an error with this hint instead of a slow real solver run.)
# 2. Archived PNGs are decoded once per file version (callers get a private copy), and identical frames are
#    PNG-encoded once.
NODE_CACHE = turn.HERE / 'fixtures/turn-node-cache.json'
NODE_WRITE = os.environ.get('TURN_CACHE_WRITE') == '1'
_node_cache = None
_node_used = set()
_node_dirty = False
_code_hash = None


def code_hash():
    global _code_hash
    if _code_hash is None:
        digest = hashlib.sha1()
        for name in ('autospin.js', 'parallel.js'):
            digest.update(re.sub(r'(?m)^\s*//.*$|(?<=\s)//\s.*$', '', re.sub(r'/\*.*?\*/', '', (turn.PHONE/name).read_text(encoding='utf-8'), flags=re.S)).encode())
        digest.update(re.sub(r'(?m)^\s*//.*$|(?<=\s)//\s.*$', '', re.sub(r'/\*.*?\*/', '', (turn.PHONE.parent/'algorithm.js').read_text(encoding='utf-8'), flags=re.S)).encode())
        _code_hash = digest.hexdigest()
    return _code_hash


_inputs = {}
_digests = {}
_real_frame_input = turn.frame_input


def cached_frame_input(frame):
    """turn.frame_input memoized per frame content; the same bytes object also lets the node cache reuse its digest."""
    key = hashlib.sha1(repr(frame.shape).encode() + frame.tobytes()).digest()
    if key not in _inputs:
        _inputs[key] = _real_frame_input(frame)
    return _inputs[key]


def input_digest(data):
    if id(data) not in _digests:
        _digests[id(data)] = (data, hashlib.sha1(data).digest())  # keep a reference so the id stays unique
    return _digests[id(data)][1]


def cached_inspect(cmd, input=None, **kw):
    """Replay Node planning (`--inspect-cells` or `--dry`); anything else, and any cache miss, runs for real."""
    global _node_cache, _node_dirty
    if input is None or not any(f in cmd for f in ('--inspect-cells', '--dry')):
        return SUBPROCESS_RUN(cmd, input=input, **kw)
    if _node_cache is None:
        _node_cache = json.loads(NODE_CACHE.read_text(encoding='utf-8')) if NODE_CACHE.exists() else {}
    # Work order 60: the key must not contain the folder of this checkout (main folder or a builder worktree): the repository root is
    # replaced by a marker in the command.
    # Work order 134 (issue #85): and not the path separator of the machine (`<root>\\phone\\autospin.js` on Windows, `<root>/phone/autospin.js`
    # on macOS gave two keys for one call): a part that names a path below the root is written with forward slashes.
    portable = strict_cache.portable(cmd, turn.PHONE.parent)
    key = hashlib.sha1(code_hash().encode() + repr(portable).encode() + input_digest(input)).hexdigest()
    sink = kw.get('stdout')
    _node_used.add(key)
    if key not in _node_cache and not NODE_WRITE and strict_cache.enabled():
        strict_cache.miss(f'turn node cache miss for {cmd[2:4]}: the solver code or a frame changed')
    if key in _node_cache and not NODE_WRITE:
        code, text = _node_cache[key]
        if sink is not None and sink is not sp.PIPE:
            sink.write(text.encode('utf-8'))
            return Mock(returncode=code, stdout=None)
        return Mock(returncode=code, stdout=text.encode('utf-8'))
    real_kw = dict(kw, stdout=sp.PIPE, stderr=sp.STDOUT)
    proc = SUBPROCESS_RUN(cmd, input=input, **real_kw)
    _node_cache[key] = [proc.returncode, proc.stdout.decode('utf-8')]
    _node_dirty = True
    if sink is not None and sink is not sp.PIPE:
        sink.write(proc.stdout)
        return Mock(returncode=proc.returncode, stdout=None)
    return proc


def save_node_cache():
    if NODE_WRITE and _node_dirty:
        current = {k: v for k, v in _node_cache.items() if k in _node_used}
        NODE_CACHE.write_text(json.dumps(current, sort_keys=True, separators=(',', ':')), encoding='utf-8')


_frames = {}
_real_read_frame = turn.screen.read_frame


def cached_read_frame(path):
    path = Path(path)
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if key not in _frames:
        _frames[key] = _real_read_frame(path)
    return _frames[key].copy()

_png = {}


def cached_save_png(path, frame):
    """turn.save_png with the encoded bytes memoized per frame content (identical output)."""
    key = hashlib.sha1(repr(frame.shape).encode() + frame.tobytes()).digest()
    if key not in _png:
        ok, png = cv2.imencode('.png', frame)
        if not ok:
            raise OSError('Cannot encode the capture.')
        _png[key] = png.tobytes()
    with path.open('xb') as f:
        f.write(_png[key])


REAL_DEFENDER_READ = defender.read   # work order 72: setUp stubs defender.read; the arena tests below put the real reader back on a saved strip


class TurnTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.dir = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch('turn.save_png', side_effect=cached_save_png))
        self.frame = np.full((1170,540,3), 45, np.uint8)
        self.frame[620:1070] = cv2.imread(str(turn.HERE/'fixtures/turn-plain.png'))
        self.ref = self.dir/'ref.png'
        turn.save_png(self.ref, self.frame)
        self.args = [str(self.dir), '--wave-ref', str(self.ref)]
        self.hud = dict(hp=[120,200], enemy_cd=[2], cd_complete=True, warnings=[], buttons=[], dialog=[],
                        transition=False, result=False)
        self.rows = '\n'.join('[TOS] BOARD_ROW%d=' % i + ','.join(turn.NAMES[k] for k in turn.PLAIN[i*6:i*6+6])
                              for i in range(5))
        self.plan = self.rows + '\n[TOS] PATH=1,0 1,1\n[TOS] DRY_RUN=1 (no touch sent)\n'
        self.mock = lambda target, **kw: self.stack.enter_context(patch(target, **kw))
        self.env = self.stack.enter_context(patch.dict('os.environ', TOS_SERIAL='mock-usb'))
        self.ready = self.mock('drag.capture_ready')
        self.focus = self.mock('drag.device_ready')
        self.frames = []

        def capture(adb, deadline=None):
            self.assertEqual(adb, ['adb','-s','mock-usb'])
            frame = self.frames.pop(0) if self.frames else self.frame
            self.last_frame = frame
            return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()

        self.mock('drag.capture_raw', side_effect=capture)
        self.mock('turn.screen.engine')
        # Work order 72: the synthetic frames of this file have no skill icon and no CD label; an arena plan would stop on `unknown`. The reading of the
        # defender's icon is tested in test_defender.py and in ArenaDefenderTests below with real strips.
        self.defender = self.mock('defender.read', return_value=defender.Reading('none', '', (), 1.0, 0.0, why='stub'))
        # Work order 126: the wave signal reads every HP bar, and a bar counts as readable only between its two REAL gold ornaments (enemy.whole_bar, review 117). The synthetic bar of
        # this file (with_bar) has the simple caps of review 63, and its frames are the keys of the turn node cache, so the picture stays as it is: the test bar counts as a whole bar.
        # The ornament test itself runs on crops of real bars in test_wo117.py and test_wo126.py.
        self.mock('enemy.whole_bar', return_value=True)
        self.scan = self.mock('turn.scan', return_value=self.hud)
        self.shadow = self.mock('turn.shadow')
        self.mock('time.sleep')
        self.mock('turn.screen.read_frame', side_effect=cached_read_frame)
        self.mock('turn.frame_input', side_effect=cached_frame_input)
        self.mock('turn.sp.run', side_effect=cached_inspect)
        self.write = Mock(side_effect=lambda packet: len(packet))
        self.opens = 0

        @contextmanager
        def stream(adb, attempt):
            self.assertEqual(adb, ['adb','-s','mock-usb'])
            self.opens += 1
            yield Mock(stdin=Mock(write=self.write), poll=Mock(return_value=None), returncode=None)

        self.mock('drag.maatouch_stream', side_effect=stream)

        def observe(adb, before, animated, attempt, deadline, post_sample):
            self.assertTrue(attempt.down)
            changed = self.next_board(self.last_frame)
            post_sample(cv2.cvtColor(changed, cv2.COLOR_BGR2RGB).tobytes())
            attempt.confirmed = True

        self.observe = self.mock('drag.observe_board', side_effect=observe)

    @staticmethod
    def next_board(frame):
        after = frame.copy()
        cells = turn.tiles(drag.board(after))
        gallery = turn.atlas()
        def color(tile):
            return next(k for k,t in gallery if np.array_equal(tile,t))
        first = color(cells[0])
        cells[0][:] = next(t for t in cells[1:] if color(t) != first)
        return after

    def cli(self, *extra):
        out = StringIO()
        with redirect_stdout(out):
            code = turn.main(self.args + list(extra))
        result = json.loads(out.getvalue())
        self.assertEqual(code, result['exit'])
        return result

    def independent_cli(self, *args):
        # Each subcase represents a separate battle. cli() itself always uses the supplied run directory.
        run = tempfile.mkdtemp(dir=self.dir)
        with patch.object(self, 'args', [run, *self.args[1:]]):
            return self.cli(*args)

    def solver(self, text=None, code=0):
        def solve(cmd, input, stdout, **kw):
            if '--inspect-cells' in cmd:
                self.assertEqual(cmd[:2], ['node',str(turn.PHONE/'autospin.js')])
                return cached_inspect(cmd, input=input, stdout=stdout, **kw)
            self.assertIn('--dry', cmd)
            self.assertIn('--turn-frame', cmd)
            self.assertEqual(len(input), 1080*2340*4)
            stdout.write((self.plan if text is None else text).encode())
            return Mock(returncode=code)
        return self.mock('turn.sp.run', side_effect=solve)

    def test_two_turns_and_result_real_dry_solver(self):
        # The only real subprocess is the archived-frame Node solver. No ADB executable is used.
        next_frame = self.frame.copy()
        next_frame[620:710,:180] = self.frame[620:710,:180].reshape(90,2,90,3)[:,::-1].reshape(90,180,3)
        self.mock('turn.sp.run', side_effect=SUBPROCESS_RUN)  # real Node for both inspection and planning
        self.frames = [self.frame, self.frame, next_frame, next_frame, self.frame]
        self.scan.side_effect = [self.hud]*4 + [dict(self.hud, result=True, hp=None, buttons=['返回選單'])]
        result = self.cli('--first-combos','2+','--first-wave-no','l','--max-turns','2')
        self.assertEqual((result['exit'],result['sent'],self.opens), (0,2,1), result)
        records = [json.loads(s) for s in Path(result['log']).read_text().splitlines()]
        self.assertEqual([r['reason'] for r in records], ['changed_board_stable']*2+['stage_finished'])
        for r in records[:2]:
            self.assertTrue(r['down_attempted'])
            self.assertEqual(set(r['seconds']), {'ready','capture','screen','wave','shadow','solve','plain_cells','drag_and_settle','post_screen'})
        self.assertEqual(self.observe.call_count, 2)
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list), 2)
        self.assertEqual(sum(c.args[0].startswith(b'u ') for c in self.write.call_args_list), 2)

    def test_plan_handoffs_before_device_access(self):
        adb=self.mock('drag.adb_command'); plans=turn.stage_plan.PLANS
        self.args=[str(self.dir)]
        for file,n,mode in [('penance',3,'agent'),('pursuit',4,'freeze-orbs'),('pursuit',7,'puzzle-dry'),
                            ('momoyama',7,'freeze-weather'),('arena',1,'agent')]:
            r=self.cli('--plan',str(plans/(file+'.json')),'--wave',str(n))
            self.assertEqual(r['exit'],2,r); self.assertIn(f'W{n}:{mode}',r['reason'])
            self.assertFalse(r['down_attempted'])
        for extra in [('--wave','1'),('--plan',str(plans/'penance.json'),'--wave','0'),('--plan',str(plans/'pursuit.json'),'--wave','9'),
                      ('--plan',str(plans/'momoyama.json'),'--wave','4','--wave-ref',str(self.ref),'--first-wave-have','d')]:
            self.assertEqual(self.cli(*extra)['exit'],1,extra)
        adb.assert_not_called()

    def plan_refs(self, *, prepare=None):
        refs=self.dir/'verified'; refs.mkdir(exist_ok=True)
        stage=turn.stage_plan.load(turn.stage_plan.PLANS/'penance.json'); second=self.next_board(self.frame)
        enemies=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-enemies.png'),2)
        import shutil
        shipped=turn.stage_plan.PLANS/'penance/refs'
        shutil.copytree(shipped,self.dir/'penance/refs',dirs_exist_ok=True)
        for n,(dst,enemy) in enumerate(zip((self.frame,second),enemies,strict=True),1):
            dst[260:415,150:395]=enemy
            dst[250:281,82:108]=turn.screen.read_frame(shipped/f'w{n}/badge.png')
        if prepare: prepare(stage,self.frame,second)
        for n,img in enumerate((self.frame,second),1):
            path=refs/f'penance-w{n}.png'; path.unlink(missing_ok=True); turn.save_png(path,img)
        plan=self.dir/'plan.json'; plan.write_text(json.dumps(stage),encoding='utf-8')
        self.args=[str(self.dir),'--plan',str(plan),'--wave','1','--wave-refs',str(refs)]
        return second

    def test_plan_advances_only_to_verified_next_wave_after_confirmed_drag(self):
        def archived_hp(stage,old,new):
            old[596:620],new[596:620]=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-hp.png'),2)
        second=self.plan_refs(prepare=archived_hp); self.frames=[self.frame,self.frame,second,second,self.frame]
        def solve(frame,flags,timeout,log,minimum):
            labels=turn.inspect_cells(frame,turn.atlas(),timeout)
            log.write_text(self.plan,encoding='utf-8'); return [(1,0),(1,1)],labels
        solve=self.mock('turn.dry',side_effect=solve)
        def observe(adb,b,animated,attempt,deadline,sample):
            f=second if self.observe.call_count==1 else self.next_board(second)
            sample(cv2.cvtColor(f,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
        self.observe.side_effect=observe
        self.scan.side_effect=([dict(self.hud,hp=(205643,205643))]+[dict(self.hud,hp=(197375,205643))]*3
                               +[dict(self.hud,result=True,hp=None,buttons=['返回選單'])])
        err=StringIO()
        with redirect_stderr(err): r=self.cli('--max-turns','2')
        self.assertEqual((r['exit'],r['sent'],r['wave']),(0,2,2),r)
        # Work order 63: one STATUS line per move and one summary line per wave; the wave book verified the number
        self.assertEqual([l for l in err.getvalue().splitlines() if l.startswith('WAVE ')],
                         ['WAVE 1/6 cleared moves=1','WAVE 2/6 cleared moves=1 (stage finished)'],err.getvalue())
        self.assertEqual(len([l for l in err.getvalue().splitlines() if l.startswith('STATUS ')]),3)
        self.assertIn('wave=2/6',[l for l in err.getvalue().splitlines() if l.startswith('STATUS ')][0])
        # Work order 59 (review round 1): the route limit comes from the profile of THIS drag (route_limit), is cut to the plan's max-path,
        # and a plan's beam / max-path are the first search only (--ladder).
        limit=turn.route_limit.max_moves(None,turn.drag.touch_profile.selected())
        self.assertEqual([set(c.args[1]) for c in solve.call_args_list],
                         [{'--first-wave-have=d','--first-wave-no=g',f'--max-moves={limit}','--ladder','--combo-policy=auto'},   # work order 70: no explicit target in the plan: the policy
                          {'--first-wave-no=h','--first-wave-have=d','--max-path=27',f'--max-moves={min(limit,27)}','--ladder','--combo-policy=auto','--min-total-combos=6'}])   # and the plan's floor goes along
        self.assertEqual([c.args[-1] for c in solve.call_args_list],[None,6])
        rows=[json.loads(s) for s in Path(r['log']).read_text().splitlines()]
        self.assertEqual([(v['wave'],v['post_wave']) for v in rows[:2]],[(1,2),(2,2)])

    def test_plan_expired_window_with_a_verified_next_wave_is_a_played_move(self):
        # Work order 63: the killing move of a wave never settles the board (the screen goes on). The wave book still
        # identifies the next wave strictly; that is the evidence that the move was played, so the plan goes on.
        def archived_hp(stage,old,new):
            old[596:620],new[596:620]=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-hp.png'),2)
        second=self.plan_refs(prepare=archived_hp); self.frames=[self.frame,self.frame,second,second,self.frame]
        def solve(frame,flags,timeout,log,minimum):
            labels=turn.inspect_cells(frame,turn.atlas(),timeout)
            log.write_text(self.plan,encoding='utf-8'); return [(1,0),(1,1)],labels
        self.mock('turn.dry',side_effect=solve)
        def observe(adb,b,animated,attempt,deadline,sample):
            if self.observe.call_count==1:
                sample(cv2.cvtColor(second,cv2.COLOR_BGR2RGB).tobytes())
                raise drag.ObservationExpired('No stable changed board within the observation window.')
            sample(cv2.cvtColor(self.next_board(second),cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
        self.observe.side_effect=observe
        self.scan.side_effect=([dict(self.hud,hp=(205643,205643))]+[dict(self.hud,hp=(197375,205643))]*3
                               +[dict(self.hud,result=True,hp=None,buttons=['返回選單'])])
        err=StringIO()
        with redirect_stderr(err): r=self.cli('--max-turns','2')
        self.assertEqual((r['exit'],r['sent'],r['wave']),(0,2,2),r)
        rows=[json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertEqual(rows[0]['end_evidence'],'verified next wave 2 after the release')
        self.assertIn('WAVE 1/6 cleared moves=1',err.getvalue())

    def test_expired_window_after_a_wave_advance_in_the_planning_step_is_not_evidence(self):
        # Review 63 H1: the wave book advanced while PLANNING this turn (the move before was confirmed). The post-release frames
        # of this turn show the same wave and an unchanged board: nothing proves the move, so it stays uncertain.
        def archived_hp(stage,old,new):
            old[596:620],new[596:620]=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-hp.png'),2)
        second=self.plan_refs(prepare=archived_hp)
        first_after=self.next_board(self.frame)
        self.frames=[self.frame,self.frame,second,second]
        def solve(frame,flags,timeout,log,minimum):
            labels=turn.inspect_cells(frame,turn.atlas(),timeout)
            log.write_text(self.plan,encoding='utf-8'); return [(1,0),(1,1)],labels
        self.mock('turn.dry',side_effect=solve)
        def observe(adb,b,animated,attempt,deadline,sample):
            if self.observe.call_count==1:
                sample(cv2.cvtColor(first_after,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True; return
            sample(cv2.cvtColor(second,cv2.COLOR_BGR2RGB).tobytes())   # wave 2, the board did not change
            raise drag.ObservationExpired('No stable changed board within the observation window.')
        self.observe.side_effect=observe
        full,low=(205643,205643),(197375,205643)
        self.scan.side_effect=[dict(self.hud,hp=full),dict(self.hud,hp=full),dict(self.hud,hp=low),dict(self.hud,hp=low)]+[dict(self.hud,hp=low)]*4
        err=StringIO()
        with redirect_stderr(err): r=self.cli('--max-turns','3')
        self.assertEqual((r['exit'],r['sent'],r['screen_confirmed']),(2,1,False),r)
        rows=[json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertNotIn('end_evidence',rows[-1])
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),2)   # no third move was played

    def test_plan_expired_window_without_the_next_wave_stays_uncertain(self):
        second=self.plan_refs(); self.solver(); self.frames=[self.frame,self.frame]
        def observe(adb,b,animated,attempt,deadline,sample):
            sample(cv2.cvtColor(self.next_board(self.last_frame),cv2.COLOR_BGR2RGB).tobytes())
            raise drag.ObservationExpired('No stable changed board within the observation window.')
        self.observe.side_effect=observe
        r=self.cli('--max-turns','2'); self.assertEqual((r['exit'],r['sent'],r['screen_confirmed']),(2,0,False),r)
        self.assertIn('drag_uncertain_do_not_resend',r['reason'])

    def test_plan_next_agent_wave_latches_before_new_solver(self):
        second=self.plan_refs(prepare=lambda stage,old,new: stage['waves'][1].update(mode='agent')); self.solver()
        second[20,20]^=1  # The two signals identify the handoff. This is not a verified scene for a drag.
        def observe(adb,b,animated,attempt,deadline,sample):
            sample(cv2.cvtColor(second,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
        self.observe.side_effect=observe
        r=self.cli('--max-turns','3'); self.assertEqual((r['exit'],r['sent'],self.opens),(2,1,1),r)
        self.assertIn('post_release:plan_handoff:penance:W2:agent:',r['reason'])
        self.assertEqual((r['wave'],r['current_wave']),(1,2))
        self.assertFalse((Path(r['log']).parent/'turn-002.log').exists())

    def test_plan_duplicate_enemy_reference_is_not_a_wave_id(self):
        self.plan_refs(); path=self.dir/'verified/penance-w2.png'; path.unlink()
        other=self.next_board(self.frame); other[600,120]^=1; turn.save_png(path,other)
        r=self.cli(); self.assertIn('Ambiguous wave references',r['reason'])
        self.ready.assert_not_called(); self.write.assert_not_called()

    def test_plan_refuses_unverified_enemy_identity(self):
        self.solver()
        for same_names,one_pixel in ((True,True),(True,False),(False,True)):
            def prepare(stage,old,new):
                if same_names: stage['waves'][1]['enemies']=stage['waves'][0]['enemies'][:]
                if one_pixel:
                    new[:620]=old[:620]; new[449,210]^=1
            second=self.plan_refs(prepare=prepare)
            def observe(adb,b,animated,attempt,deadline,sample):
                sample(cv2.cvtColor(second,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
            self.observe.side_effect=observe; self.frames=[self.frame,self.frame]; self.write.reset_mock()
            r=self.independent_cli('--max-turns','2'); self.assertEqual((r['sent'],r['reason']),(1,'post_release:next_wave_identity_unverified'),r)
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)

    def test_plan_preserves_hp_evidence_and_selects_the_identified_floor(self):
        full,damaged=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-hp.png'),2)
        high=(205643,205643); low=(197375,205643)
        changed=damaged.copy(); changed[0,50]^=1
        self.solver()
        for before,after,reading,old_floor,new_floor,cli,reason in (
                (full,full,(180,200),50,80,50,'hp_reading_changed_without_pixels'),
                (full,damaged,(197374,205643),90,50,50,'hp_hud_changed'),
                (full,changed,low,90,50,50,'hp_hud_changed'),
                (full,damaged,low,100,50,50,'max_turns'),
                (full,damaged,low,50,100,50,'low_team_hp'),
                (full,damaged,low,50,50,100,'low_team_hp')):
            for delayed in (False,True):  # Identify W2 during observation or on the next planning capture.
                def prepare(stage,old,new):
                    old[596:620]=before; new[596:620]=after
                    for w,floor in zip(stage['waves'],(old_floor,new_floor)): w['min_hp_percent']=floor
                second=self.plan_refs(prepare=prepare); first_hp=(120,200) if before is after else high
                self.frames=[self.frame,self.frame,second]; intermediate=self.next_board(self.frame)
                def observe(adb,b,animated,attempt,deadline,sample):
                    sample(cv2.cvtColor(intermediate if delayed else second,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
                self.observe.side_effect=observe
                self.scan.side_effect=lambda f,_:dict(self.hud,hp=reading if np.array_equal(f[260:415],second[260:415]) else first_hp)
                r=self.independent_cli('--min-hp-percent',str(cli),'--max-turns','1')
                expected=('' if delayed or reason=='max_turns' else 'post_release:')+reason
                self.assertEqual((r['sent'],r['reason']),(1,expected),r)
                self.assertEqual(r['current_wave'],2,r)  # Identification is not permission to send.
                first=json.loads(Path(r['log']).read_text().splitlines()[0])
                self.assertEqual((first['wave'],first['down_attempted']),(1,True))
                if reason!='max_turns': self.assertEqual(r['wave'],1)

    def test_plan_unsupported_skill_ordinary_refused_before_device_access(self):
        adb=self.mock('drag.adb_command'); file=self.dir/'changed.json'
        for name,n in [('pursuit',4),('momoyama',7)]:
            stage=turn.stage_plan.load(turn.stage_plan.PLANS/(name+'.json'))
            stage['waves'][n-1].update(mode='ordinary',untouchable=[],skills_to_use=[])
            file.write_text(json.dumps(stage),encoding='utf-8'); r=self.cli('--plan',str(file),'--wave',str(n))
            self.assertEqual(r['exit'],1,r); self.assertIn('unsupported enemy skill',r['reason'])
        adb.assert_not_called(); self.write.assert_not_called()

    def test_plan_contradictory_shields_stop_before_device_access(self):
        adb=self.mock('drag.adb_command'); file=self.dir/'contradiction.json'
        for name,n in [('penance',1),('pursuit',8)]:
            stage=turn.stage_plan.load(turn.stage_plan.PLANS/(name+'.json')); w=stage['waves'][n-1]
            if name=='penance': del w['solver']['first-wave-no']
            else: w['mode']='ordinary'
            file.write_text(json.dumps(stage)); r=self.cli('--plan',str(file),'--wave',str(n))
            self.assertEqual(r['exit'],1,r); self.assertIn('Wood' if name=='penance' else 'handoff',r['reason'])
        adb.assert_not_called(); self.ready.assert_not_called(); self.assertEqual(self.opens,0)

    def test_plan_entry_hp_is_not_a_general_hud_exception(self):
        full,damaged=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-hp.png'),2)
        high=(205643,205643); low=(197375,205643)
        self.assertFalse(turn.hp_update(full,damaged,high,low))  # Same-wave rules must not change.
        second=self.plan_refs(); a=turn.options(self.args); book=turn.WaveBook(a,self.frame)
        self.frame[596:620]=damaged; second[596:620]=full; book.refs[2]=second
        book.inspect(self.frame,dict(self.hud,hp=low)); book.advance_from=1
        with self.assertRaisesRegex(turn.Stop,'hp_hud_changed'): book.inspect(second,dict(self.hud,hp=high))
        self.assertEqual(a.wave,1)  # A reversed pair cannot enable W2.

    def test_plan_entry_hit_requires_previous_enemy_art(self):
        full,damaged=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-hp.png'),2)
        second=self.plan_refs(); self.frame[turn.wave_id.ART]^=1; self.frame[596:620]=full; second[596:620]=damaged
        a=turn.options(self.args); book=turn.WaveBook(a,self.frame); book.refs[2]=second
        book.inspect(self.frame,dict(self.hud,hp=(205643,205643))); book.advance_from=1
        with self.assertRaisesRegex(turn.Stop,'hp_hud_changed'): book.inspect(second,dict(self.hud,hp=(197375,205643)))

    def test_plan_entry_hit_refuses_substitute_encounter_even_with_matching_local_refs(self):
        from test_wave_id import evidence
        hp=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-hp.png'),2)
        for case in ('stage','art','both'):
            a=turn.options(self.args+['--plan',str(turn.stage_plan.PLANS/'penance.json'),'--wave','1'])
            s=a.stage; a.plan=self.dir/case/'plan.json'; a.plan.parent.mkdir()
            first=self.frame.copy(); second=self.next_board(first)
            enemies=np.vsplit(turn.screen.read_frame(turn.HERE/'fixtures/penance-enemies.png'),2)
            if case!='art': s['name']='Another stage'; s['path']=['Another path']
            for n,(im,strip,enemy) in enumerate(zip((first,second),hp,enemies),1):
                if case!='art': s['waves'][n-1]['enemies']=[f'Other encounter {n}']
                im[260:415,150:395]=enemy; im[596:620]=strip
                if case!='stage': im[350,300]^=127
                _,_,source=evidence('penance',n); turn.wave_id.badge(im,82)[:]=turn.wave_id.badge(source,82)
                turn.wave_id.record(a.plan,s,n,im,skill=('1926','3248')[n-1],x=82)
            book=turn.WaveBook(a,first); book.inspect(first,dict(self.hud,hp=(205643,205643))); book.advance_from=1
            with self.assertRaisesRegex(turn.Stop,'hp_hud_changed'): book.inspect(second,dict(self.hud,hp=(197375,205643)))
            self.assertEqual((book.observed_wave,a.wave),(2,1)); self.write.assert_not_called()

    def test_plan_penance_w2_archived_total_combos(self):
        a=turn.options(self.args+['--plan',str(turn.stage_plan.PLANS/'penance.json'),'--wave','2'])
        frame=self.frame.copy(); frame[620:1070]=turn.screen.read_frame(turn.HERE/'fixtures/penance-w2-board.png')
        log=self.dir/'archived.log'
        path,_=turn.dry(frame,a.flags,30,log,a.min_total_combos); text=log.read_text(encoding='utf-8')
        self.assertRegex(text,r' first=[0-5] .* combos=[6-9] '); self.assertLessEqual(len(path)-1,27)
        self.assertRegex(text,r'FIRST_WAVE_HAVE_RESULT=Dark:[3-9] ok'); self.assertIn('FIRST_WAVE_NO_RESULT=Heart:0 ok',text)
        self.assertEqual(a.min_total_combos,6); self.write.assert_not_called()

    def test_plan_total_combo_refusals_before_touch(self):
        self.args+=['--plan',str(turn.stage_plan.PLANS/'penance.json'),'--wave','2']
        for summary,reason in [('','missing_or_ambiguous'),('first=6 combos=5','total_combos_below_minimum'),
                               ('first=6 combos=7 combos=3','missing_or_ambiguous'),('combos=6x','missing_or_ambiguous'),
                               ('combos=7\n[TOS] SOLVE combos=8','missing_or_ambiguous')]:
            with patch.object(self,'plan',f'[TOS] SOLVE {summary}\n'+self.plan):
                self.solver(); r=self.independent_cli(); self.assertIn(reason,r['reason']); self.assertEqual(r['sent'],0)
        self.write.assert_not_called()

    def test_auto_start_no_wave_or_private_reference(self):
        from test_wave_id import complete_fixture_preview,evidence
        s,_,w4=evidence('momoyama',4); complete_fixture_preview(s); w4[620:1070]=self.frame[620:1070]; plan=self.dir/'custom.json'
        plan.write_text(json.dumps(s)); turn.wave_id.record(plan,s,4,w4,skill='first-water-fire-wood',x=144)
        self.args=[str(self.dir),'--plan',str(plan)]; self.solver(); self.frames=[w4,w4,w4,self.next_board(w4)]
        r=self.cli(); self.assertEqual((r['exit'],r['sent'],r['wave'],r['reason']),(2,1,4,'max_turns'),r)
        record=json.loads(Path(r['log']).read_text().splitlines()[0]); self.assertIn('--first-wave-have=w,f,g',record['flags'])
        self.assertEqual(record['screen']['wave_evidence'],dict(enemy_art=4,skill_badge=4))
        for pixel,reason in [((250,144),'starting_wave_unverified'),((20,20),'starting_scene_unverified')]:
            corrupt=w4.copy(); corrupt[pixel]^=1; self.frames=[corrupt]; self.write.reset_mock()
            r=self.independent_cli(); self.assertEqual(r['sent'],0,r); self.assertIn(reason,r['reason']); self.write.assert_not_called()

    def test_auto_start_knows_the_shocked_cell_that_the_operator_named(self):
        """Issue #12: the start of an arena plan had `--dissolve-later`, the start of a stage plan did not and stopped on the named cell."""
        from test_wave_id import evidence
        s,_,clean=evidence('penance',1); clean[620:1070]=self.frame[620:1070]
        plan=self.dir/'plan.json'; plan.write_text(json.dumps(s)); turn.wave_id.record(plan,s,1,clean,skill='1926',x=82)
        self.args=[str(self.dir),'--plan',str(plan),'--dissolve-later','2,1']; self.solver(); self.frames=[clean]; seen=[]
        def look(a,frame,flags,image,*rest):
            seen.append((image.name,flags)); raise turn.Stop('looked')
        with patch.object(turn,'animated_cells',look): r=self.independent_cli()
        self.assertEqual((r['exit'],r['sent'],r['reason']),(2,0,'looked'),r)
        self.assertEqual(seen[0][0],'starting-wave.png'); self.assertIn('--dissolve-later=2,1',seen[0][1])

    def test_auto_start_transient_frozen_tile_stops_before_down(self):
        from test_wave_id import evidence
        s,_,clean=evidence('penance',1); clean[620:1070]=self.frame[620:1070]
        plan=self.dir/'plan.json'; plan.write_text(json.dumps(s)); turn.wave_id.record(plan,s,1,clean,skill='1926',x=82)
        unsafe=clean.copy(); turn.tiles(drag.board(unsafe))[0][:]=turn.screen.read_frame(turn.HERE/'fixtures/turn-frozen-skull.png')
        self.args=[str(self.dir),'--plan',str(plan)]; self.solver(); self.frames=[unsafe,clean,clean]
        r=self.cli(); self.assertRegex(r['reason'],'unknown_or_special_cell:0,0|unknown-or-special 0,0|iced_answer_missing:0,0'); self.assertEqual(r['sent'],0)
        self.assertEqual(len(self.frames),2); self.write.assert_not_called()

    def test_auto_start_refuses_old_team_or_helper_scene(self):
        from test_wave_id import evidence
        s,_,f=evidence('penance',1); f[620:1070]=self.frame[620:1070]; plan=self.dir/'copy.json'
        turn.wave_id.record(plan,s,1,f,skill='1926',x=82); self.args=[str(self.dir),'--plan',str(plan)]
        for field in ('team','helper'):
            changed=dict(s); changed[field]='Different '+field; plan.write_text(json.dumps(changed))
            self.assertFalse(turn.wave_id.Library(plan,changed).rows); self.frames=[f,f,f]
            r=self.independent_cli(); self.assertEqual((r['exit'],r['sent']),(2,0),r); self.assertIn('starting_wave_unverified',r['reason'])
            self.write.assert_not_called()

    def test_auto_start_counter_reports_special_without_solving(self):
        from test_wave_id import evidence
        _,_,frame=evidence('pursuit',4); self.frames=[frame]; self.args=[str(self.dir),'--plan',str(turn.stage_plan.PLANS/'pursuit.json')]
        self.scan.return_value=dict(self.hud,transition=True,wave_counters=[(4,8)])
        r=self.cli(); self.assertIn('plan_handoff:pursuit:W4:freeze-orbs',r['reason']); self.assertEqual(r['sent'],0); self.write.assert_not_called()

    def test_auto_momoyama_uses_recorded_next_scene_in_one_run(self):
        from test_wave_id import complete_fixture_preview,evidence
        s,_,second=evidence('momoyama',4); complete_fixture_preview(s); second[620:1070]=self.next_board(self.frame)[620:1070]
        plan=self.dir/'custom.json'; plan.write_text(json.dumps(s)); turn.wave_id.record(plan,s,4,second,skill='first-water-fire-wood',x=144)
        self.args+=['--plan',str(plan),'--wave','3']; self.frames=[self.frame,self.frame,second,second,self.frame]
        def solve(frame,flags,timeout,log,minimum):
            labels=turn.inspect_cells(frame,turn.atlas(),timeout); log.write_text(self.plan); return [(1,0),(1,1)],labels
        dry=self.mock('turn.dry',side_effect=solve)
        def observe(adb,b,animated,attempt,deadline,sample):
            f=second if self.observe.call_count==1 else self.next_board(second)
            sample(cv2.cvtColor(f,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
        self.observe.side_effect=observe; self.scan.side_effect=[self.hud]*4+[dict(self.hud,result=True,hp=None,buttons=['返回選單'])]
        r=self.cli('--max-turns','2'); self.assertEqual((r['exit'],r['sent'],r['wave']),(0,2,4),r)
        self.assertNotIn('--first-wave-have=w,f,g',dry.call_args_list[0].args[1]); self.assertIn('--first-wave-have=w,f,g',dry.call_args_list[1].args[1])

    def test_auto_counter_is_no_touch_and_requires_settled_reference(self):
        from test_wave_id import evidence
        s,_,f=evidence('momoyama',4); f[620:1070]=self.next_board(self.frame)[620:1070]
        banner=self.next_board(self.frame); banner[turn.wave_id.BANNER]=turn.screen.read_frame(turn.stage_plan.PLANS/'pursuit/refs/w4/counter.png')
        plan=self.dir/'custom.json'; plan.write_text(json.dumps(s)); turn.wave_id.record(plan,s,4,f,banner=banner)  # Artwork alone is insufficient.
        self.args+=['--plan',str(plan),'--wave','3']; self.solver()
        for failure,reason in [('', 'max_turns'),('warning','post_release:warning_or_unreadable_scan'),
                               ('scene','wave_stage_or_dialog_changed'),('skipped','post_release:wave_transition'),
                               ('banner','post_release:unverified_wave_banner'),('unstable','drag_uncertain_do_not_resend')]:
            settled=f.copy(); sample=banner.copy(); self.write.reset_mock()
            if failure=='scene': settled[22,11]^=1
            if failure=='banner': sample[700,10]^=1
            self.frames=[self.frame,self.frame,settled]; n=5 if failure=='skipped' else 4
            self.scan.side_effect=[self.hud,dict(self.hud,transition=True,wave_counters=[(n,8)],warnings=['stop'] if failure=='warning' else []),self.hud]
            def observe(adb,b,animated,attempt,deadline,post):
                post(cv2.cvtColor(sample,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=failure!='unstable'
            self.observe.side_effect=observe; r=self.independent_cli('--max-turns','1'); self.assertIn(reason,r['reason'],r)
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1,r)
            if not failure: self.assertEqual(r['current_wave'],4)

    def test_auto_banner_transient_frozen_or_final_unchanged_stops_before_another_down(self):
        from test_wave_id import evidence
        s,_,settled=evidence('momoyama',4); settled[620:1070]=self.next_board(self.frame)[620:1070]; self.solver()
        for case in ('frozen','unchanged'):
            plan=self.dir/case/'plan.json'; plan.parent.mkdir(); plan.write_text(json.dumps(s)); banner=self.frame.copy()
            banner[turn.wave_id.BANNER]=turn.screen.read_frame(turn.stage_plan.PLANS/'pursuit/refs/w4/counter.png')
            if case=='frozen': turn.tiles(drag.board(banner))[0][:]=turn.screen.read_frame(turn.HERE/'fixtures/turn-frozen-skull.png')
            turn.wave_id.record(plan,s,4,settled,banner=banner); self.args=[str(self.dir),'--plan',str(plan),'--wave','3','--wave-ref',str(self.ref)]
            self.frames=[self.frame,self.frame,settled,settled]; self.scan.side_effect=[self.hud,dict(self.hud,transition=True,wave_counters=[(4,8)]),self.hud]
            def observe(adb,b,animated,attempt,deadline,post):
                post(cv2.cvtColor(banner,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
                if case=='frozen': post(cv2.cvtColor(settled,cv2.COLOR_BGR2RGB).tobytes())
            self.write.reset_mock(); self.observe.side_effect=observe; r=self.independent_cli('--max-turns','2')
            self.assertEqual((r['exit'],r['sent']),(2,1),r)
            if case=='frozen': self.assertRegex(r['reason'],'unknown_or_special_cell:0,0|unknown-or-special 0,0|iced_answer_missing:0,0')
            else: self.assertEqual(r['reason'],turn.UNCHANGED)
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1,r)
            self.assertFalse((Path(r['log']).parent/'turn-002.log').exists())

    def test_plan_never_selects_later_wave_on_wrong_initial_frame(self):
        second=self.plan_refs(); self.frames=[second]
        r=self.cli(); self.assertEqual((r['exit'],r['sent']),(2,0),r); self.write.assert_not_called()

    def test_plan_post_refuses_changed_scene_even_with_next_reference(self):
        second=self.plan_refs(); self.solver(); second[100,10]^=1
        def observe(adb,b,animated,attempt,deadline,sample):
            sample(cv2.cvtColor(second,cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed=True
        self.observe.side_effect=observe
        r=self.cli('--max-turns','2'); self.assertIn('post_release:wave_stage_or_dialog_changed',r['reason'])
        self.assertEqual((self.opens,r['wave']),(1,1),r)

    def test_plan_momoyama_w4_retains_guards(self):
        self.args+=['--plan',str(turn.stage_plan.PLANS/'momoyama.json'),'--wave','4']
        a=turn.options(self.args); self.assertIn('--first-wave-have=w,f,g',a.flags); self.assertEqual(a.move_limit,30)
        self.assertEqual(turn.options(self.args+['--min-hp-percent','1']).min_hp_percent,50)
        for hud,reason in [(dict(self.hud,hp=[80,200]),'low_team_hp'),(dict(self.hud,dialog=['ok']),'dialog_or_menu'),
                           (dict(self.hud,transition=True),'wave_transition')]:
            self.scan.return_value=hud; self.assertEqual(self.cli()['reason'],reason)
        self.scan.return_value=self.hud; self.solver(); self.frames=[self.frame.copy()]; self.frames[0][700:730,4:34]=255
        self.assertIn('unknown_or_special_cell',self.cli()['reason']); self.write.assert_not_called()

    def test_max_turns(self):
        self.solver()
        self.frames = [self.frame,self.frame,self.next_board(self.frame)]
        result = self.cli()
        self.assertEqual((result['exit'], result['reason'], self.opens), (2,'max_turns',1))

    def test_final_capture_still_refuses_special_or_unknown_cells(self):
        base = self.archived_frame('t1')
        self.ref.unlink()
        turn.save_png(self.ref,base)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        for ice in (True,False):
            marked = base.copy()
            if ice:
                turn.tiles(drag.board(marked))[0][:] = turn.tiles(drag.board(self.archived_frame('t2')))[5]
            else:
                marked[620:650,0:30] = 255   # a white patch (a single changed pixel is accepted by rule a since work order 52)
            self.frames = [base,base,marked]
            self.write.reset_mock()
            r = self.independent_cli()
            self.assertEqual((r['exit'],r['sent']),(2,1),r)
            self.assertRegex(r['reason'],'final_board:.*(unknown.or.special|ABORT=|iced_answer_missing)')
            self.assertFalse((Path(r['log']).parent/'turn-002.log').exists())
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)

    def same_layout_variant(self):
        frame = self.frame.copy()
        # Different Light artwork, identical color and cell position.
        drag.board(frame)[:90,:90] = turn.screen.read_frame(turn.HERE/'fixtures/turn-pandora-light.png')
        self.assertFalse(np.array_equal(frame,self.frame))
        return frame

    def test_unchanged_after_move_even_if_pixels_differ(self):
        self.solver()
        for after,confirmed in ((self.same_layout_variant(),True),(self.frame,False)):
            def observe(adb,b,anim,attempt,deadline,sample):
                sample(cv2.cvtColor(after,cv2.COLOR_BGR2RGB).tobytes())
                attempt.confirmed = confirmed
                if not confirmed:
                    raise drag.ObservationExpired('No stable changed board within the observation window.')
            self.observe.side_effect = observe
            self.frames = [self.frame,self.frame]
            self.write.reset_mock()
            r = self.independent_cli('--max-turns','2')
            self.assertEqual((r['exit'],r['reason'],r['down_attempted'],r['screen_confirmed']),
                             (2,'board unchanged after move',True,confirmed),r)
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)
            self.assertFalse((Path(r['log']).parent/'turn-002.log').exists())

    def test_fresh_planning_or_limit_capture_reverted_to_previous_layout(self):
        self.solver()
        for limit in ('1','2'):
            self.frames = [self.frame,self.frame,self.same_layout_variant()]
            r = self.independent_cli('--max-turns',limit)
            self.assertEqual((r['exit'],r['sent'],r['reason']),(2,1,'board unchanged after move'),r)

    def test_same_layout_and_route_refused_but_different_route_allowed(self):
        self.solver()
        self.frames = [self.frame,self.frame,self.next_board(self.frame)]
        self.assertEqual(self.cli()['reason'],'max_turns')
        variant = self.same_layout_variant()
        self.frames = [variant]
        self.write.reset_mock()
        r = self.cli()
        self.assertEqual((r['exit'],r['sent'],r['reason']),(2,0,'same route already attempted for this layout'),r)
        self.write.assert_not_called()
        self.plan = self.plan.replace('PATH=1,0 1,1','PATH=2,0 2,1')
        self.frames = [variant,variant,self.next_board(variant)]
        r = self.cli()
        self.assertEqual((r['sent'],r['reason']),(1,'max_turns'),r)

    def test_history_listing_error_never_permits_a_send(self):
        self.solver()
        self.frames = [self.frame,self.frame,self.next_board(self.frame)]
        first = self.cli()
        self.assertEqual((first['sent'],first['reason']),(1,'max_turns'))
        prior = Path(first['log']).parent
        self.write.reset_mock()
        self.frames = [self.frame]
        self.assertEqual(self.cli()['reason'],'same route already attempted for this layout')
        self.write.assert_not_called()
        listdir = Path.iterdir
        for target in (self.dir,prior):
            for partial in (False,True):
                def denied(path):
                    if path == target:
                        if partial:
                            yield next(listdir(path))
                        raise PermissionError('directory listing denied')
                    yield from listdir(path)
                with self.subTest(target=target,partial=partial), patch.object(Path,'iterdir',denied):
                    self.frames = [self.frame]
                    r = self.cli()
                    self.assertEqual((r['exit'],r['sent'],r['reason']),
                                     (2,0,f'prior move outcome unknown: cannot list {target.name}'),r)
                    self.assertFalse(r['down_attempted'])
                    self.assertEqual(self.opens,1)  # Only the original drag opened a stream.
                    self.write.assert_not_called()
        self.frames = [self.frame]
        self.assertEqual(self.cli()['reason'],'same route already attempted for this layout')
        self.write.assert_not_called()

    def test_return_to_earlier_layout_does_not_repeat_the_route(self):
        a = self.frame
        b = self.next_board(a)
        again = self.same_layout_variant()
        gallery = turn.atlas()
        path = [(1,0),(1,1)]
        plans = [(path,turn.inspect_cells(f,gallery,20)) for f in (a,b,again)]
        self.assertNotEqual(plans[0],plans[1])
        self.assertEqual(plans[0],plans[2])
        changes = iter((b,again))
        def observe(adb,before,anim,attempt,deadline,sample):
            sample(cv2.cvtColor(next(changes),cv2.COLOR_BGR2RGB).tobytes())
            attempt.confirmed = True
        self.observe.side_effect = observe
        self.frames = [a,a,b,b,again]
        with patch('turn.dry',side_effect=plans):
            r = self.cli('--max-turns','3')
        self.assertEqual((r['sent'],r['exit'],r['reason']),(2,2,'same route already attempted for this layout'),r)
        self.assertEqual(self.opens,1)
        self.assertEqual(sum(call.args[0].startswith(b'd ') for call in self.write.call_args_list),2)
        self.assertEqual(sum(call.args[0] == b'u 0\nc\n' for call in self.write.call_args_list),2)

    def test_pre_touch_refusal_does_not_consume_move(self):
        self.solver()
        late = self.frame.copy()
        late[600,100] ^= 1
        self.frames = [self.frame,late]
        self.assertEqual(self.cli()['reason'],'hp_hud_changed')
        self.write.assert_not_called()
        self.frames = [self.frame,self.frame,self.next_board(self.frame)]
        r = self.cli()
        self.assertEqual((r['sent'],r['reason']),(1,'max_turns'),r)

    def test_flags_and_serial_before_capture(self):
        for args in [('--rounds','2'),('--shock-bases','h'),('--puzzle','cross'),('--first-combos','0'),
                     ('--first-combos','2','--first-combos=5+'),('--first-combos=1','--first-runes=3'),
                     ('--beam','20 --confirm'),('--max-turns','0'),('--min-hp-percent','0'),('--stop-cd','1')]:
            self.assertEqual(self.cli(*args)['exit'], 1, args)
        with patch.dict('os.environ', TOS_SERIAL=''):
            self.assertIn('TOS_SERIAL', self.cli()['reason'])
        self.ready.assert_not_called()

    def test_all_repeated_limits_refuse_before_device_access(self):
        adb = self.mock('drag.adb_command')
        for extra in [(f'--wave-ref={self.ref}',), ('--max-turns','1','--max-turns=100'),
                      ('--min-hp-percent=90','--min-hp-percent','1'), ('--stop-cd=5','--stop-cd=1'),
                      ('--enemy-count','3','--enemy-count=1'), ('--solver-seconds=5','--solver-seconds','120')]:
            with self.subTest(extra=extra):
                r = self.cli(*extra)
                self.assertEqual(r['exit'],1)
                self.assertIn('Repeated option:',r['reason'])
        adb.assert_not_called()

    def test_hud_refusals_before_solver(self):
        for update, reason, args in [({'hp':None},'unknown_team_hp',[]), ({'hp':[300,100]},'unknown_team_hp',[]),
                ({'hp':[99,200]},'low_team_hp',[]), ({'result':True,'warnings':['魔法石']},'warning_or_unreadable_scan',[]),
                ({'warnings':None},'warning_or_unreadable_scan',[]), ({'buttons':['取消']},'dialog_or_menu',[]),
                ({'dialog':['ok']},'dialog_or_menu',[]), ({'transition':True},'wave_transition',[]),
                ({'enemy_cd':[1]},'enemy_cd_limit',['--stop-cd','1','--enemy-count','1']),
                ({'cd_complete':False},'unknown_enemy_cd',['--stop-cd','1','--enemy-count','1']),
                ({'enemy_cd':[2]},'unknown_enemy_cd',['--stop-cd','1','--enemy-count','2'])]:
            with self.subTest(reason=reason):
                self.scan.return_value = dict(self.hud, **update)
                r = self.independent_cli(*args)
                self.assertEqual((r['exit'],r['reason']), (2,reason))
        self.shadow.assert_not_called()
        self.write.assert_not_called()

    def test_explicit_max_path_limits_actual_route(self):
        base = self.archived_frame('t1')
        self.ref.unlink()
        turn.save_png(self.ref,base)
        self.frames = [base]*3
        r = self.independent_cli('--first-combos=3+', '--max-path=1', '--move-time-ms', '30000')  # work order 59: a long move time, so the route limit (default 23 cells) does not cut the planner
        log = (Path(r['log']).parent/'turn-001.log').read_text(encoding='utf-8')
        moves = len(drag.route(log))-1
        self.assertGreater(moves, 1)  # Real target planner can extend its search beyond the CLI limit.
        self.assertEqual((r['exit'],r['reason'],r['sent'],self.opens),(2,f'max_path_exceeded:{moves}>1',0,0))
        self.write.assert_not_called()
        self.solver()  # A verified one-edge control may reach the injector at that same limit.
        self.frames = [base]*3
        self.assertEqual(self.independent_cli('--max-path','1')['sent'],1)

    def test_missing_cd_is_advisory_by_default(self):
        self.assertEqual(turn.hud_state(dict(self.hud, enemy_cd=None), turn.options(self.args)), 'battle')

    def test_capture_fault_is_an_error_only_before_touch(self):
        self.solver()
        self.observe.side_effect = OBSERVE_BOARD
        valid = cv2.cvtColor(self.frame,cv2.COLOR_BGR2RGB).tobytes()
        for phase,good in (('initial',0),('gate',1),('post',2)):
            for fault,reason in ((bytes(12),'got 12'),(sp.TimeoutExpired('recorder',30),'timed out')):
                with self.subTest(phase=phase,reason=reason):
                    self.write.reset_mock()
                    with patch('drag.capture_raw',side_effect=[valid]*good+[fault]) as capture:
                        r = self.independent_cli('--max-turns','2')
                    touched = phase == 'post'
                    self.assertEqual((r['exit'],r['sent'],r['down_attempted'],r['screen_confirmed']),
                                     (2 if touched else 1,0,touched,False),r)
                    self.assertIn(reason,r['reason'])
                    self.assertEqual(r['reason'].startswith('drag_uncertain_do_not_resend:'),touched)
                    self.assertEqual(capture.call_count,good+1)
                    self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),int(touched))
                    if not touched:
                        self.write.assert_not_called()

    def test_capture_fault_after_unchanged_sample_preserves_no_resend(self):
        self.solver()
        self.observe.side_effect = OBSERVE_BOARD
        valid = cv2.cvtColor(self.frame,cv2.COLOR_BGR2RGB).tobytes()
        cases = ((bytes(12),'got 12'), (sp.TimeoutExpired('recorder',30),'timed out'), (None,None))
        for fault,detail in cases:
            with self.subTest(detail=detail):
                now = 0.0
                samples = 0
                def capture(adb,deadline=None):
                    nonlocal now,samples
                    if self.write.called and deadline is not None:
                        samples += 1
                        self.assertLessEqual(samples,2)
                        if samples == 2:
                            if isinstance(fault,Exception):
                                raise fault
                            if fault is not None:
                                return fault
                            now = deadline  # Normal expiry. This late frame supplies no evidence.
                    return valid
                self.write.reset_mock()
                with patch('drag.capture_raw',side_effect=capture), patch('time.monotonic',side_effect=lambda:now):
                    r = self.independent_cli('--max-turns','2')
                self.assertEqual((samples,r['exit'],r['sent'],r['down_attempted'],r['screen_confirmed']),
                                 (2,2,0,True,False),r)
                if fault is None:
                    self.assertEqual(r['reason'],'board unchanged after move')
                else:
                    self.assertTrue(r['reason'].startswith('drag_uncertain_do_not_resend:'),r)
                    self.assertIn(detail,r['reason'])
                log = Path(r['log'])
                row = json.loads(log.read_text(encoding='utf-8'))
                self.assertEqual(row['reason'],r['reason'])
                self.assertEqual(row['post_layout'],[turn.NAMES[c] for c in turn.PLAIN])
                self.assertFalse(log.with_name('turn-002.log').exists())
                for packet in (b'd ',b'u '):
                    self.assertEqual(sum(c.args[0].startswith(packet) for c in self.write.call_args_list),1)

    def test_capture_fault_preserves_earlier_dialog_as_evidence(self):
        self.solver()
        self.observe.side_effect = OBSERVE_BOARD
        self.scan.side_effect = [self.hud,dict(self.hud,dialog=['ok'])]
        valid = cv2.cvtColor(self.frame,cv2.COLOR_BGR2RGB).tobytes()
        with patch('drag.capture_raw',side_effect=[valid]*3+[sp.TimeoutExpired('recorder',30)]):
            r = self.cli('--max-turns','2')
        self.assertEqual((r['exit'],r['sent'],r['post_state']), (2,0,'dialog_or_menu'))
        self.assertRegex(r['reason'],r'^drag_uncertain_do_not_resend: .*recorder.*timed out')
        row = json.loads(Path(r['log']).read_text(encoding='utf-8'))
        self.assertEqual(row['post_inspection_reason'],'post_release:dialog_or_menu')
        self.assertEqual(self.opens,1)

    def test_sleep_and_lost_foreground(self):
        self.ready.side_effect = CAPTURE_READY
        self.focus.side_effect = DEVICE_READY
        # Use the real readiness guards with mock ADB replies.
        for replies,reason in (([b'mWakefulness=Asleep'],'Phone is not awake. Do not unlock it.'),
                               ([b'mWakefulness=Awake',b'other app'],'Game is not in the foreground.')):
            with patch('drag.sp.check_output',side_effect=replies):
                r = self.independent_cli()
            self.assertEqual((r['exit'],r['reason']), (2,reason))
        self.scan.assert_not_called()
        self.write.assert_not_called()

    def test_refused_dry_logs(self):
        for text in ['path=0,0 1,0', self.plan.rstrip()+'\ntrailer', self.plan.replace('1,1','4,4'),
                     self.plan.replace('BOARD_ROW2','LAST_ROW2'), self.plan.replace('PATH=', 'PATH=1,0 1,1\nPATH='),
                     self.plan+'[TOS] ANY_RESULT=MISS', self.plan+'ABORT', 'board did not settle within 30s',
                     '[TOS] SETTLE_UNKNOWN=0,0', '[TOS] WARNING=x\n'+self.plan,
                     '[TOS] SOMETHING_RESULT=unreadable\n'+self.plan]:
            with self.subTest(text=text[-60:]), self.assertRaises(turn.Stop):
                turn.parse_plan(0,text)
        for token in ['Shock?','Water^','fog','Wood#','lock','bubble','weathered','shattered','puzzle','GO','Water@','end']:
            with self.subTest(token=token), self.assertRaisesRegex(turn.Stop, 'unknown_or_special'):
                turn.parse_plan(0,self.plan.replace('Light',token,1))
        self.solver('[TOS] FIRST_ATTR_COMBOS_RESULT=MISS\n'+self.plan)
        self.assertEqual(self.cli()['exit'],2)
        self.write.assert_not_called()

    def test_recognizer_timeout_and_error(self):
        proc = self.solver(code=1)
        self.assertEqual(self.independent_cli()['exit'],1)
        proc.side_effect = sp.TimeoutExpired('node',1)
        r = self.independent_cli()
        self.assertEqual((r['exit'],r['reason']), (2,'solver_timeout'))
        self.write.assert_not_called()

    def test_plain_solver_labels_are_not_sufficient(self):
        self.solver()
        # A narrow outline and a small corner badge leave the base color readable.
        for ys,xs in [(slice(620,624),slice(0,90)),(slice(702,710),slice(82,90))]:
            masked = self.frame.copy()
            masked[ys,xs] = 255
            self.frames = [masked]
            self.assertIn('unknown_or_special_cell:', self.independent_cli()['reason'])
        self.write.assert_not_called()

    def test_real_effect_crops_refuse_even_if_solver_reports_plain(self):
        gallery = turn.atlas()
        labels = [turn.NAMES[k] for k in turn.PLAIN]
        samples = [('enota3-20261202-234518/boss',1,2), ('arena-run-20261203-192938/fire-full',5,1),
                   ('relics-20261204-1121/rank1/t2',0,0), ('celestial-20261204-0735/locks-ref',0,0),
                   ('enota9-20261203-114650/boss',3,2), ('enota7-20261203-112122/boss',1,1),
                   ('enota6-20261203-101435/boss',1,1), ('enota4-20261203-001504/pz',4,1)]
        for stem, x, y in samples:
            frame = cv2.resize(cv2.imread(str(SHOTS/(stem+'.png'))), (540,1170), interpolation=cv2.INTER_AREA)
            board = drag.board(self.frame).copy()
            board[:90,:90] = turn.tiles(drag.board(frame))[6*y+x]
            for base in turn.NAMES.values():
                with self.subTest(stem=stem,base=base), self.assertRaisesRegex(turn.Stop,'unknown_or_special_cell:0,0'):
                    turn.ordinary(board, [base,*labels[1:]], gallery)

    def archived_frame(self, stem):
        path = SHOTS/'relics-20261204-1121/rank1'/f'{stem}.png'
        return cv2.resize(turn.screen.read_frame(path), (540,1170), interpolation=cv2.INTER_AREA)

    def test_real_pandora_board_and_skull_with_ice(self):
        board = self.archived_frame('t1')
        self.assertTrue(np.array_equal(turn.atlas()[-1][1], turn.tiles(drag.board(board))[12]))
        self.ref.unlink()
        turn.save_png(self.ref, board)
        self.frames = [board,board,self.next_board(board)]
        result = self.cli()
        self.assertEqual((result['sent'], result['reason']), (1,'max_turns'), result)
        # Use an actual ice-plus-skull tile on an otherwise accepted board. No corner mask.
        ice_skull = turn.tiles(drag.board(self.archived_frame('t2')))[5]
        for color in turn.NAMES.values():
            marked = drag.board(board).copy()
            marked[180:270,:90] = ice_skull
            labels = [turn.NAMES[k] for k in turn.PLAIN]
            labels[12] = color
            with self.subTest(color=color), self.assertRaisesRegex(turn.Stop,'unknown_or_special_cell:0,2'):
                turn.ordinary(marked, labels, turn.atlas())
        self.write.reset_mock()
        before = self.archived_frame('t2')
        self.ref.unlink()
        turn.save_png(self.ref, before)
        self.frames = [before,before,before]
        self.assertEqual(self.cli()['exit'], 2)
        self.write.assert_not_called()

    def test_all_pandora_colors_have_whole_tile_evidence(self):
        base = self.archived_frame('t1')
        rank = 'relics-20261204-1121/rank1/'
        refs = [('Water','celestial-local-20261204-0919/w4/ref.png',6), ('Fire',rank+'w8-ref.png',12),
                ('Wood',rank+'w5-ref.png',23), ('Dark',rank+'w4-ref.png',0), ('Heart',rank+'w8-ref.png',11)]
        for label, source, index in refs:
            with self.subTest(label=label):
                image = cv2.resize(turn.screen.read_frame(SHOTS/source), (540,1170), interpolation=cv2.INTER_AREA)
                tile = turn.tiles(drag.board(image))[index]
                self.assertTrue(any(k == label and np.array_equal(t,tile) for k,t in turn.atlas()))
                marked = base.copy()
                drag.board(marked)[180:270,360:450] = tile
                self.ref.unlink()
                turn.save_png(self.ref, base)
                self.frames = [marked,marked,self.next_board(marked)]
                r = self.cli()
                self.assertEqual((r['sent'],r['reason']), (1,'max_turns'),r)
                self.assertEqual(next(s for s in (Path(r['log']).parent/'turn-001.log').read_text(encoding='utf-8').splitlines()
                                      if s.startswith('[TOS] BOARD_ROW2=')).split('=')[1].split(',')[4],label)

    def test_recognized_low_contrast_outline_never_dispatches(self):
        base = self.archived_frame('t1')
        base[620:1070] = drag.board(self.frame)
        tiles = turn.tiles(drag.board(base))
        for dest, src in ((8,25),(20,25),(14,10),(15,6),(13,3)):
            tiles[dest][:] = tiles[src]
        marked = base.copy()
        # BGR values from the reviewer's boundary samples around index 14. All other pixels stay plain.
        fixes = [(200,185,23),(200,267,18),(177,200,21),(183,200,18),(267,200,18),(273,200,23),
                 (210,185,18),(210,267,16),(177,210,18),(183,210,14),(267,210,23),(273,210,27),
                 (240,177,23),(240,185,18),(240,267,21),(240,275,23),(177,240,18),(183,240,18),
                 (267,240,18),(273,240,25),(250,185,18),(250,267,21),(250,275,23),(177,250,18),
                 (183,250,18),(267,250,18),(273,250,27)]
        for x,y,b in fixes:
            drag.board(marked)[y,x] = [b,45,67 if (x,y)==(273,250) else 65]
        self.assertEqual(cv2.absdiff(marked,base).max(),16)
        self.ref.unlink()
        turn.save_png(self.ref,base)
        self.frames = [base,base,self.next_board(base)]
        self.assertEqual(self.cli()['reason'],'max_turns')
        self.write.reset_mock()
        self.frames = [marked]*3
        r = self.cli()
        self.assertIn('ABORT=puzzle_outline cells=14',r['reason'])
        self.assertEqual((r['exit'],r['sent']), (2,0))
        self.write.assert_not_called()

    def test_post_release_wave_latches_before_another_plan(self):
        base = self.archived_frame('t1')
        changed = base.copy()
        changed[620:710,:180] = base[620:710,:180].reshape(90,2,90,3)[:,::-1].reshape(90,180,3)
        banner = changed.copy()
        cv2.putText(banner,'Battle 02/08',(220,180),cv2.FONT_HERSHEY_SIMPLEX,.56,(155,)*3,1,cv2.LINE_AA)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.ref.unlink()
        turn.save_png(self.ref,base)
        self.observe.side_effect = OBSERVE_BOARD  # Exercise timed captures in the actual guard.
        for transient in (False, True):
            run = self.dir/str(transient)
            run.mkdir()
            self.args[0], self.args[-1] = str(run), str(self.ref)
            after = []
            def grab(adb,deadline=None):
                if not self.write.called or deadline is None:
                    f = base if not after else changed
                else:
                    f = changed if transient and after else banner
                    after.append(f)
                return cv2.cvtColor(f,cv2.COLOR_BGR2RGB).tobytes()
            self.write.reset_mock()
            clock = itertools.count(0,.12)
            with patch('drag.capture_raw',side_effect=grab), patch('time.monotonic',side_effect=lambda:next(clock)):
                r = self.cli('--max-turns','2')
            self.assertGreaterEqual(len(after),2)
            self.assertTrue(r['screen_confirmed'])
            self.assertEqual((r['exit'],r['sent'],r['reason']), (2,1,'post_release:wave_transition'))
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)
            self.assertTrue(np.array_equal(turn.screen.read_frame(Path(r['log']).parent/'turn-001.post-event.png'), banner))

    def test_post_release_retains_frozen_rune_before_second_plan(self):
        base = self.archived_frame('t1')
        after = base.copy()
        cells = turn.tiles(drag.board(after))
        cells[0][:],cells[1][:] = cells[1].copy(),cells[0].copy()
        frozen = after.copy()
        turn.tiles(drag.board(frozen))[0][:] = turn.tiles(drag.board(self.archived_frame('t2')))[5]
        self.ref.unlink()
        turn.save_png(self.ref,base)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.observe.side_effect = OBSERVE_BOARD
        for transient in (False,True):
            steps = iter([base,base,after,after,base])
            samples = []
            def capture(adb,deadline=None):
                if not self.write.called or deadline is None:
                    f = next(steps)
                else:
                    f = after if transient and len(samples) >= 2 else frozen
                    samples.append(f)
                return cv2.cvtColor(f,cv2.COLOR_BGR2RGB).tobytes()
            clock = itertools.count(0,.1)
            self.write.reset_mock()
            with patch('drag.capture_raw',side_effect=capture), patch('time.monotonic',side_effect=lambda:next(clock)):
                r = self.independent_cli('--max-turns','2')
            self.assertGreaterEqual(len(samples),4)
            self.assertEqual((r['exit'],r['sent'],r['screen_confirmed']),(2,1,True),r)
            self.assertTrue(r['reason'].startswith('post_release:'),r)
            self.assertRegex(r['reason'], 'unknown_or_special_cell:0,0|ABORT=unknown-or-special 0,0|iced_answer_missing:0,0')
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)
            out = Path(r['log']).parent
            self.assertFalse((out/'turn-002.log').exists())
            self.assertTrue(np.array_equal(turn.screen.read_frame(out/'turn-001.post-event.png'),frozen))

    def test_entire_native_w5_board(self):
        base = self.archived_frame('w5-ref')
        rank = SHOTS/'relics-20261204-1121/rank1'
        self.assertTrue(np.array_equal(base,turn.screen.read_frame(rank/'w5-ref.png')))
        self.ref.unlink()
        turn.save_png(self.ref,base)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.frames = [base,base,self.next_board(base)]
        r = self.cli()
        self.assertEqual((r['exit'],r['sent'],self.opens,r['reason']),(2,1,1,'max_turns'),r)
        self.assertTrue(any(c.args[0].startswith(b'd ') for c in self.write.call_args_list))

    def test_native_idle_phases_through_planning_gate_and_post(self):
        src = SHOTS/'relics-20261204-1121/arena'
        plan = turn.screen.read_frame(src/'light2-ref.png')
        gate = drag.raw_frame((src/'drag-gate-1796359398999076900.raw').read_bytes())
        self.assertFalse(np.array_equal(plan[:620],gate[:620]))
        self.assertTrue(np.array_equal(drag.board(plan),drag.board(gate)))
        self.ref.unlink()
        turn.save_png(self.ref,gate)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.frames = [plan,gate,self.next_board(plan)]
        r = self.cli()
        self.assertEqual((r['exit'],r['sent'],self.opens,r['reason']),(2,1,1,'max_turns'),r)
        # An additional prompt inside a verified animation must not inherit its permission.
        self.write.reset_mock()
        for x,y in ((220,180),(24,546)):
            prompt = gate.copy()
            cv2.putText(prompt,'OK',(x,y),cv2.FONT_HERSHEY_SIMPLEX,.45,(105,)*3,1,cv2.LINE_AA)
            self.frames = [plan,prompt]
            r = self.independent_cli()
            self.assertEqual((r['sent'],r['reason']),(0,'wave_stage_or_dialog_changed'),r)
            self.write.assert_not_called()

    def test_held_out_water_edge_variant_on_ordinary_board(self):
        src = SHOTS/'stamina2-20261203-230904'
        self.assertEqual((src/'w4a.txt').read_text().split()[17],'w')
        # The gallery crop came from the PNG. Read the held-out raw capture for this replay.
        held = drag.raw_frame((src/'drag-gate-1796312023503380500.raw').read_bytes())
        water = turn.tiles(drag.board(held))[17]
        base = turn.screen.read_frame(SHOTS/'relics-20261204-1121/arena/light2-ref.png')
        variant = base.copy()
        dest = turn.tiles(drag.board(variant))[17]
        self.assertEqual(np.argwhere(np.any(dest != water,axis=2)).tolist(),[[0,x] for x in range(43,47)])
        dest[:] = water
        self.ref.unlink()
        turn.save_png(self.ref,base)
        self.frames = [variant,variant,self.next_board(variant)]
        r = self.independent_cli()
        self.assertEqual((r['sent'],r['reason']),(1,'max_turns'),r)
        dest[0:30,40:70] = 255  # A different cell picture is not a verified variant (one changed pixel would be rule a).
        self.frames = [variant]*3
        self.write.reset_mock()
        self.assertEqual(self.independent_cli()['reason'],'unknown_or_special_cell:5,2')
        self.write.assert_not_called()

    def test_light2_live_planning_gate_and_hp_strip(self):
        src = SHOTS/'relics-20261204-1121/arena'
        ref,live = [turn.screen.read_frame(src/f'light2-{n}.png') for n in ('ref','live')]
        self.assertEqual(np.count_nonzero(np.any(ref[593:620]!=live[593:620],axis=2)),89)
        self.assertTrue(np.array_equal(ref[596:620],live[596:620]))
        self.ref.unlink()
        turn.save_png(self.ref,ref)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        for planning,gate in ((live,ref),(ref,live)):
            self.frames = [planning,gate,self.next_board(live)]
            r = self.independent_cli()
            self.assertEqual((r['sent'],r['reason']),(1,'max_turns'),r)
        for row in (594,602):
            prompt = live.copy()
            cv2.putText(prompt,'OK',(140,row+3),cv2.FONT_HERSHEY_SIMPLEX,.40,(105,)*3,1,cv2.LINE_AA)
            self.frames = [ref,prompt]
            self.write.reset_mock()
            self.assertEqual(self.independent_cli()['sent'],0)
            self.write.assert_not_called()

    def test_post_hp_update_not_a_wave_change_but_gate_is_exact(self):
        base = self.archived_frame('w5-ref')
        damaged = base.copy()
        damaged[597:620,385:397] = base[597:620,397:409]
        tiles = turn.tiles(drag.board(damaged))
        tiles[0][:],tiles[1][:] = tiles[1].copy(),tiles[0].copy()
        self.ref.unlink()
        turn.save_png(self.ref,base)
        reader = OCR_ENGINE()
        self.assertEqual(SCAN(damaged,reader)['hp'],(205633,205643))
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        end = self.next_board(damaged)
        post = [damaged,end]
        def observe(adb,before,anim,attempt,deadline,post_sample):
            post_sample(cv2.cvtColor(post.pop(0),cv2.COLOR_BGR2RGB).tobytes())
            attempt.confirmed = True
        self.observe.side_effect = observe
        self.frames = [base,base,damaged,damaged,end]
        r = self.independent_cli('--min-hp-percent','60','--max-turns','2')
        self.assertEqual((r['exit'],r['sent'],r['reason']),(2,2,'max_turns'),r)
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),2)
        for bad,reason in ((damaged.copy(),'post_release:low_team_hp'),(damaged.copy(),'post_release:hp_hud_changed')):
            floor = '100' if reason.endswith('low_team_hp') else '60'
            if floor == '60':
                bad[604,383] ^= 1  # Extra pixels near a valid digit change have no matching source.
            self.frames = [base,base]
            post[:] = [bad]
            self.assertEqual(self.independent_cli('--min-hp-percent',floor)['reason'],reason)
        # Damage with no board change in the fresh pre-touch sample must send zero packets.
        gate = base.copy()
        gate[596:620] = damaged[596:620]
        self.frames = [base,gate]
        self.write.reset_mock()
        self.assertEqual(self.independent_cli('--min-hp-percent','60')['reason'],'hp_hud_changed')
        self.write.assert_not_called()

    def test_native_hp_fill_and_digits_need_matching_values_and_pixels(self):
        src = SHOTS/'relics-20261204-1121/arena'
        frames = [turn.screen.read_frame(src/n) for n in ('light2-ref.png','water4-ref.png')]
        strips = [f[596:620] for f in frames]
        hp = [(311521,315000),(315000,315000)]
        for i in (0,1):
            self.assertTrue(turn.hp_update(strips[i],strips[1-i],hp[i],hp[1-i]))
            self.assertFalse(turn.hp_update(strips[i],strips[1-i],hp[i],(300000,315000)))
        added = strips[1].copy()
        added[4,100] ^= 1
        self.assertFalse(turn.hp_update(strips[0],added,*hp))

    def test_arena_receipt_stops_without_input(self):
        src = SHOTS/'arena-run-20261203-193524/b3/result.png'
        result = cv2.resize(turn.screen.read_frame(src),(540,1170),interpolation=cv2.INTER_AREA)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.frames = [result]
        r = self.cli()
        self.assertEqual((r['exit'],r['sent'],self.opens,r['reason']),(0,0,0,'stage_finished'),r)
        # Removing either the score or the return control invalidates the receipt.
        for y,Y in ((563,605),(1118,1152)):
            partial = result.copy()
            partial[y:Y] = 0
            self.frames = [partial]
            r = self.independent_cli()
            self.assertEqual((r['exit'],r['sent'],self.opens),(2,0,0),r)
        self.write.assert_not_called()

    def test_dialog_over_recognizable_receipt_stops_without_touch(self):
        src = SHOTS/'arena-run-20261203-193524/b3/result.png'
        over = cv2.resize(turn.screen.read_frame(src),(540,1170),interpolation=cv2.INTER_AREA)
        # Full-screen OCR misses this faint control; the arena receipt itself remains legible.
        cv2.putText(over,'OK',(220,700),cv2.FONT_HERSHEY_SIMPLEX,.45,(105,)*3,1,cv2.LINE_AA)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        data = SCAN(over,reader)
        self.assertTrue(data['result'])
        self.assertIn('ok',data['dialog'])
        self.frames = [over]
        r = self.cli()
        self.assertEqual((r['exit'],r['sent'],r['reason']),(2,0,'dialog_or_menu'),r)
        self.write.assert_not_called()
        samples = turn.PostSamples()
        samples.add(cv2.cvtColor(over,cv2.COLOR_BGR2RGB).tobytes())
        with self.assertRaisesRegex(turn.Stop,'post_release:dialog_or_menu'):
            samples.inspect(reader,turn.options(self.args),self.frame,{},self.dir/'overlay.png',turn.atlas())

    def test_connection_retry_dialog_vetoes_receipt_initial_and_post_release(self):
        clean = cv2.resize(turn.screen.read_frame(SHOTS/'arena-run-20261203-193524/b3/result.png'),
                           (540,1170),interpolation=cv2.INTER_AREA)
        overlay = clean.copy()
        # This is the reviewer's rendered connection panel. No system font is needed at test time.
        overlay[684:814,99:442] = turn.screen.read_frame(turn.HERE/'fixtures/turn-retry-dialog.png')
        self.assert_receipt_handoff(clean,overlay,'重試')

    def test_level_up_panel_vetoes_receipt_initial_and_post_release(self):
        folder = SHOTS/'enota7-20261203-112122'
        panel,clean = [cv2.resize(turn.screen.read_frame(folder/name),(540,1170),interpolation=cv2.INTER_AREA)
                       for name in ('010-before.png','012-before.png')]
        self.assert_receipt_handoff(clean,cv2.addWeighted(panel,.75,clean,.25,0),'LEVEL UP!')

    def test_summoner_reward_panel_vetoes_receipt_initial_and_post_release(self):
        folder = SHOTS/'enota7-20261203-112122'
        panel,clean = [cv2.resize(turn.screen.read_frame(folder/name),(540,1170),interpolation=cv2.INTER_AREA)
                       for name in ('011-before.png','012-before.png')]
        self.assert_receipt_handoff(clean,cv2.addWeighted(panel,.75,clean,.25,0),'獲得召喚師')

    def assert_receipt_handoff(self, clean, overlay, caption):
        battle = self.archived_frame('w5-ref')
        self.ref.unlink()
        turn.save_png(self.ref,battle)
        reader = OCR_ENGINE()
        scans = []
        def scan(f,_):
            data = SCAN(f,reader)
            scans.append(data)
            return data
        self.scan.side_effect = scan
        for post in (False,True):
            for frame,blocked in ((overlay,True),(clean,False)):
                with self.subTest(post=post,blocked=blocked,caption=caption):
                    self.frames = [battle,battle] if post else [frame]
                    def observe(adb,before,anim,attempt,deadline,sample):
                        self.assertTrue(attempt.down)
                        sample(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB).tobytes())
                        attempt.confirmed = True
                    self.observe.side_effect = observe
                    self.write.reset_mock()
                    r = self.independent_cli('--max-turns','2')
                    self.assertTrue(scans[-1]['result'])  # The receipt remains readable behind the overlay.
                    reason = ('post_release:' if post else '')+'dialog_or_menu' if blocked else 'stage_finished'
                    self.assertEqual((r['exit'],r['sent'],r['reason']),(2 if blocked else 0,int(post),reason),r)
                    self.assertEqual(turn.screen.normalize(caption) in scans[-1]['dialog'],blocked)
                    self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),int(post))
                    if not post:
                        self.write.assert_not_called()

    def test_post_receipt_requires_final_receipt_and_no_later_dialog(self):
        base = self.archived_frame('w5-ref')
        src = SHOTS
        result,dialog = [cv2.resize(turn.screen.read_frame(src/n),(540,1170),interpolation=cv2.INTER_AREA) for n in
                         ('arena-run-20261203-193524/b3/result.png','enota4-20261203-001504/dialog.png')]
        self.ref.unlink()
        turn.save_png(self.ref,base)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.observe.side_effect = OBSERVE_BOARD
        observed = []
        def capture(adb,deadline=None):
            f = base
            if self.write.called and deadline is not None:
                f = dialog if observed else result
                observed.append(f)
            return cv2.cvtColor(f,cv2.COLOR_BGR2RGB).tobytes()
        clock = itertools.count(0,.1)
        with patch('drag.capture_raw',side_effect=capture), patch('time.monotonic',side_effect=lambda:next(clock)):
            r = self.cli('--max-turns','3')
        self.assertEqual([f is dialog for f in observed],[False,True,True,True,True])
        self.assertEqual((r['exit'],r['sent'],r['reason']),(2,1,'post_release:unknown_team_hp'),r)
        self.assertTrue(np.array_equal(turn.screen.read_frame(Path(r['log']).parent/'turn-001.post-event.png'),dialog))
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)
        for seq,final in (([result,result],'finished'),([result,base,result],'battle_after_receipt'),
                          ([base,result,base],'battle_after_receipt'),([result,dialog,result],'unknown_team_hp')):
            samples = turn.PostSamples()
            for f in seq:
                samples.add(cv2.cvtColor(f,cv2.COLOR_BGR2RGB).tobytes())
            record = {}
            image = self.dir/('receipt-'+str(len(list(self.dir.glob('receipt*'))))+'.png')
            args = (reader,turn.options(self.args),base,record,image,turn.atlas())
            if final == 'finished':
                self.assertEqual(samples.inspect(*args),'finished')
            else:
                with self.assertRaisesRegex(turn.Stop,'post_release:'+final): samples.inspect(*args)
            self.assertEqual(record['post_event']['state'],final)
            self.assertEqual(record['post_event']['sample'],3 if seq[0] is base else 2)

    def test_first_unsafe_sample_preserves_reason_and_image_before_later_ocr(self):
        self.solver()
        src = SHOTS
        dialog,clean = [cv2.resize(turn.screen.read_frame(src/name),(540,1170),interpolation=cv2.INTER_AREA)
                        for name in ('enota4-20261203-001504/dialog.png','enota7-20261203-112122/012-before.png')]
        def observe(adb,before,anim,attempt,deadline,sample):
            for f in (first_frame,self.frame):
                sample(cv2.cvtColor(f,cv2.COLOR_BGR2RGB).tobytes())
            attempt.confirmed = True
        self.observe.side_effect = observe
        receipt = dict(self.hud,result=True,hp=None,buttons=['返回選單'])
        for first,first_frame,state,number in ((dict(self.hud,dialog=['ok']),dialog,'dialog_or_menu',1),
                                               (receipt,clean,'screen_unreadable',2)):
            with self.subTest(state=state):
                self.scan.reset_mock()
                self.scan.side_effect = [self.hud,first,RuntimeError('OCR unavailable')]
                self.write.reset_mock()
                r = self.independent_cli('--max-turns','2')
                self.assertEqual((r['exit'],r['sent'],r['reason']),(2,1,'post_release:'+state),r)
                self.assertTrue(r['screen_confirmed'])
                self.assertEqual(self.scan.call_count,1+number)
                log = Path(r['log'])
                event = json.loads(log.read_text(encoding='utf-8'))['post_event']
                self.assertEqual((event['sample'],event['state']),(number,state))
                if number == 1:
                    self.assertEqual(event['screen']['dialog'],['ok'])
                else:
                    self.assertIn('OCR unavailable',event['error'])
                saved = turn.screen.read_frame(log.with_name('turn-001.post-event.png'))
                self.assertTrue(np.array_equal(saved,first_frame if number == 1 else self.frame))
                self.assertFalse(log.with_name('turn-002.log').exists())
                self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)

    def test_enemy_cd_update_after_release_preserves_scene_and_gate(self):
        base = self.archived_frame('w5-ref')
        after = self.next_board(base)
        after[223:248,149:200] = self.archived_frame('t1')[223:248,188:239]
        end = after.copy()
        turn.tiles(drag.board(end))[2][:] = turn.tiles(drag.board(after))[1]
        self.ref.unlink()
        turn.save_png(self.ref,base)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        for f,cd in ((base,2),(after,1)):
            data = SCAN(f,reader)
            self.assertEqual((data['enemy_cd'],data['hp']),([cd],(205643,205643)))
        def observe(adb,b,anim,attempt,deadline,post_sample):
            post_sample(cv2.cvtColor(post.pop(0),cv2.COLOR_BGR2RGB).tobytes())
            attempt.confirmed = True
        self.observe.side_effect = observe
        post = [after,end]
        self.frames = [base,base,after,after,end]
        r = self.independent_cli('--max-turns','2')
        self.assertEqual((r['exit'],r['sent'],r['reason']),(2,2,'max_turns'),r)
        for y,x in ((234,168),(350,100)):
            unknown = after.copy()
            unknown[y,x] ^= 1
            self.frames = [base,base]
            post[:] = [unknown]
            self.assertEqual(self.independent_cli()['reason'],'post_release:wave_stage_or_dialog_changed')
        self.frames = [base,base]
        post[:] = [after]
        flags = ('--stop-cd','1','--enemy-count','1')
        self.assertEqual(self.independent_cli(*flags)['reason'],'post_release:enemy_cd_limit')
        # A fully readable counter above the configured limit must not cause a wave handoff.
        above = after.copy()
        above[223:248,149:200] = self.archived_frame('t1')[223:248,34:85]
        self.frames = [base,base,above]
        post[:] = [above]
        r = self.independent_cli(*flags)
        self.assertEqual((r['sent'],r['reason']),(1,'max_turns'),r)
        gate = base.copy()
        gate[223:248] = after[223:248]
        self.frames = [base,gate]
        self.write.reset_mock()
        self.assertEqual(self.independent_cli()['reason'],'wave_stage_or_dialog_changed')
        self.write.assert_not_called()

    def test_post_observation_capacity_fails_closed(self):
        samples = turn.PostSamples()
        for _ in range(2):
            with self.assertRaisesRegex(turn.Stop,'incomplete_post_observation'):
                samples.inspect(None,None,None,{},None,[])
            for i in range(13):
                samples.add(bytes([i]))
        self.assertEqual(len(samples.frames),12)

    def test_sparse_dotted_puzzle_outline_never_dispatches(self):
        for dot_length, contrast in ((1,255),(2,255),(1,32)):
            marked = self.frame.copy()
            board = drag.board(marked)
            dots = np.zeros(board.shape[:2],bool)
            for y in range(4,434,5):
                for x in (92,177):
                    dots[y:y+dot_length,x] = True
            for x in range(94,177,5):
                for y in (2,447):
                    dots[y,x:x+dot_length] = True
            if contrast == 255:
                board[dots] = 255
            else:
                board[dots] = np.where(board[dots] < 128, board[dots]+contrast, board[dots]-contrast)
            if dot_length == 1:
                self.assertEqual(np.any(marked != self.frame,axis=2).sum(),206)
            self.frames = [marked,marked,marked]
            result = self.independent_cli()
            self.assertEqual(result['exit'],2)
            self.assertIn('unknown_or_special_cell:', result['reason'])
            self.write.assert_not_called()

    def test_gate_rejects_new_dialog_and_wave_with_zero_packets(self):
        base = self.archived_frame('t1')
        self.ref.unlink()
        self.ref.unlink(missing_ok=True); turn.save_png(self.ref, base)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda frame,_: SCAN(frame,reader)
        for text, scale, shade, key in [('OK',.55,165,'dialog'), ('Battle 02/08',.56,155,'transition')]:
            live = base.copy()
            cv2.putText(live,text,(220,180),cv2.FONT_HERSHEY_SIMPLEX,scale,(shade,)*3,1,cv2.LINE_AA)
            with self.subTest(text=text):
                self.assertTrue(SCAN(live,reader)[key])
                self.frames = [base,live]
                r = self.independent_cli()
                self.assertEqual((r['exit'],r['reason'],r['sent']), (2,'wave_stage_or_dialog_changed',0))
                self.write.assert_not_called()
        self.assertEqual(self.opens,2)  # Both refusals occurred inside the final pre-touch gate.

    def test_prompt_and_malformed_banner_already_on_planning_frame(self):
        base = self.archived_frame('t1')
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.ref.unlink()
        turn.save_png(self.ref,base)
        for banner in (False,True):
            live = base.copy()
            font = cv2.FONT_HERSHEY_SIMPLEX
            if banner:
                width = cv2.getTextSize('Battle 02',font,.55,1)[0][0]
                for text,x in [('Battle 02',220),('/08',220+width+14)]:
                    cv2.putText(live,text,(x,180),font,.55,(135,)*3,1,cv2.LINE_AA)
                self.assertTrue(SCAN(live,reader)['transition'])
            else:
                cv2.putText(live,'OK',(220,180),font,.45,(105,)*3,1,cv2.LINE_AA)
                im = cv2.resize(live,(1080,2340),interpolation=cv2.INTER_CUBIC)
                self.assertTrue(any(t.upper() == 'OK' and s > .9 for t,s,_,_ in turn.screen.rows(reader,im[320:382,410:670])))
            self.frames = [live]*3  # A final gate on the planning frame alone would match.
            r = self.independent_cli()
            self.assertEqual((r['exit'],r['sent'],self.opens),(2,0,0))
            self.assertEqual(r['reason'], 'wave_transition' if banner else 'wave_stage_or_dialog_changed')
            self.write.assert_not_called()

    def test_non_gold_column_outlines_against_known_tiles(self):
        base = self.archived_frame('t1')
        self.ref.unlink()
        turn.save_png(self.ref,base)
        for dotted, expected_pixels in ((True,824),(False,3176)):
            live = base.copy()
            b = drag.board(live)
            mask = np.zeros(b.shape[:2],np.uint8)
            if dotted:
                for y in range(4,434,5):
                    for x in (92,177): mask[y:y+2,x:x+2] = 1
                for x in range(94,177,5):
                    for y in (2,447): mask[y:y+2,x:x+2] = 1
            else:
                cv2.rectangle(mask,(92,2),(177,447),1,2)
            b[mask==1] = np.clip(b[mask==1].astype(np.int16)+[23,12,0],0,255)
            delta = cv2.absdiff(base,live).max(axis=2)
            self.assertEqual((np.count_nonzero(delta),delta.max()),(expected_pixels,23))
            self.frames = [live]*3
            r = self.independent_cli()
            self.assertEqual((r['exit'],r['sent'],self.opens),(2,0,0))
            self.assertIn('unknown_or_special_cell:',r['reason'])
            self.write.assert_not_called()

    # --- work order 42: reinstall / graphics change and the arena ---------------------------------------
    def arena_plan(self, mode='ordinary'):
        plan = json.loads((turn.stage_plan.PLANS/'arena.json').read_text(encoding='utf-8'))
        plan['waves'][0]['mode'] = mode
        path = self.dir/'arena-copy.json'
        path.write_text(json.dumps(plan), encoding='utf-8')
        return path

    def test_arena_plan_runs_without_a_wave_reference_and_stops_on_a_defender_change(self):
        plan = self.arena_plan()
        base = self.frame.copy()
        self.args = [str(self.dir)]
        self.write.reset_mock()
        # animation of the defender and of our portraits only: tolerated
        animated = base.copy()
        animated[300:330, 200:260] = np.clip(base[300:330, 200:260].astype(np.int16) + 14, 0, 255).astype(np.uint8)
        animated[520:560, 40:120] = np.clip(base[520:560, 40:120].astype(np.int16) + 30, 0, 255).astype(np.uint8)
        self.frames = [base, animated, animated, self.next_board(animated)]
        r = self.cli('--plan', str(plan), '--wave', '1', '--waves-read')
        self.assertEqual((r['sent'], r['reason']), (1, 'max_turns'), r)
        self.assertNotIn(' wave=', r['status_line'])   # review: --wave 1 is the command line, not a reading of the frame (work order 118: no number is printed, the signal is `unsure`: no bar on this frame)
        self.assertIn('wave_changed=unsure', r['status_line'])
        # a different defender (large change of the enemy panel): stop for the agent before any touch
        changed = base.copy()
        changed[150:450, 60:480] = 255 - changed[150:450, 60:480]
        self.write.reset_mock()
        self.frames = [base, changed]
        r = self.cli('--plan', str(plan), '--wave', '1', '--waves-read')
        self.assertEqual((r['exit'], r['sent'], r['reason']), (2, 0, 'arena_defender_changed'), r)
        self.assertFalse(any(c.args[0].startswith(b'd ') for c in self.write.call_args_list))

    def test_arena_plan_needs_a_wave_and_takes_no_reference(self):
        plan = self.arena_plan()
        self.args = [str(self.dir)]
        for extra in (('--plan', str(plan)), ('--plan', str(plan), '--wave', '1', '--wave-ref', str(self.ref))):
            self.assertEqual(self.cli(*extra)['exit'], 1, extra)
        # the shipped template stays on agent: the agent specializes a copy after reading the preview
        r = self.cli('--plan', str(turn.stage_plan.PLANS/'arena.json'), '--wave', '1')
        self.assertEqual(r['exit'], 2); self.assertIn('W1:agent', r['reason'])

    # --- work order 63: the arena goes on with the next defender; an expired window with a result screen is a played move ----
    @staticmethod
    def with_bar(frame, x0, x1, pct=100, colour=(58, 230, 58)):
        """FRAME with an enemy HP bar (the UI frame rows of enemy.py and a left aligned fill) from x0 to x1."""
        out = frame.copy()
        for row, rgb in enemy_rows():
            out[row, x0:x1] = rgb[::-1]
        out[445:454, x0 - 8:x0 - 5] = (160, 168, 150)   # the ornament caps of the bar frame (review 63 M1: a bar needs both)
        out[445:454, x1 + 5:x1 + 8] = (160, 168, 150)
        out[447:451, x0:x0 + (x1 - x0) * pct // 100] = colour[::-1]
        out[447:451, x0 + (x1 - x0) * pct // 100:x1] = (8, 12, 14)
        return out

    def arena_waves_plan(self, modes, solvers=None):
        plan = json.loads((turn.stage_plan.PLANS/'arena.json').read_text(encoding='utf-8'))
        for w, mode in zip(plan['waves'], modes):
            w['mode'] = mode
        for w, solver in zip(plan['waves'], solvers or []):
            w['solver'] = solver
        path = self.dir/'arena-waves.json'
        path.write_text(json.dumps(plan), encoding='utf-8')
        return path

    def next_defender(self, base):
        """The frame of the next defender: another picture and another bar, the header, the party and the HP strip unchanged."""
        nxt = base.copy()
        nxt[150:440, 60:480] = 255 - nxt[150:440, 60:480]
        nxt[445:454] = self.frame[445:454]   # no bar of the first defender
        return self.with_bar(nxt, 150, 400)

    def run_arena_two_defenders(self, modes, solvers=None, extra=(), waves_read=True):
        plan = self.arena_waves_plan(modes, solvers)
        base = self.with_bar(self.frame, 100, 440)
        self.ref.unlink(); turn.save_png(self.ref, base)
        two = self.next_board(self.next_defender(base))   # defender 2 with another board
        labels = turn.inspect_cells(two, turn.atlas(), 20)
        plan_two = chr(10).join('[TOS] BOARD_ROW%d=' % i + ','.join(labels[i*6:i*6+6]) for i in range(5)) + chr(10) + '[TOS] PATH=2,0 2,1' + chr(10) + '[TOS] DRY_RUN=1 (no touch sent)' + chr(10)
        calls = []
        def solve(cmd, input, stdout, **kw):
            if '--inspect-cells' in cmd:
                return cached_inspect(cmd, input=input, stdout=stdout, **kw)
            calls.append(cmd)
            stdout.write((self.plan if len(calls) == 1 else plan_two).encode())
            return Mock(returncode=0)
        self.mock('turn.sp.run', side_effect=solve)
        def observe(adb, before, animated, attempt, deadline, post_sample):
            seen = two if self.observe.call_count == 1 else self.next_board(two)   # the first move kills defender 1
            post_sample(cv2.cvtColor(seen, cv2.COLOR_BGR2RGB).tobytes()); attempt.confirmed = True
        self.observe.side_effect = observe
        self.frames = [base, base, base, two, two, self.next_board(two)]
        self.args = [str(self.dir)]
        err = StringIO()
        with redirect_stderr(err):
            r = self.cli('--plan', str(plan), '--wave', '1', '--max-turns', '2', *(['--waves-read'] if waves_read else []), *extra)   # work order 90: the old tests are about what the plan vouches for: --waves-read
        return r, err.getvalue()

    def test_arena_plan_goes_on_with_the_next_defender_when_the_plan_says_ordinary(self):
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'])
        self.assertEqual((r['exit'], r['sent'], r['reason'], r['wave']), (2, 2, 'max_turns', 2), r)
        lines = [l for l in err.splitlines() if l.startswith('WAVE ')]
        self.assertEqual(lines[0], 'WAVE 1/5 cleared moves=1', err)
        self.assertEqual(lines[-1], 'WAVE 2/5 stopped moves=1 reason=max_turns', err)
        rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertEqual([x['wave'] for x in rows], [1, 2, 2])
        self.assertIn('wave=2/5', rows[1]['status_line'])

    def test_the_audit_record_shows_the_flags_of_the_wave_that_is_played(self):
        """Review 68 L1: the first turn of defender 2 was logged with the flags of defender 1."""
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'], [{}, {'first-combos': '5+'}])
        rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertEqual([x['wave'] for x in rows], [1, 2, 2])
        self.assertNotIn('--first-combos=5+', rows[0]['flags'])
        self.assertIn('--first-combos=5+', rows[1]['flags'])
        self.assertIn('--first-combos=5+', rows[2]['flags'])

    # --- work order 72: the defender's skill icon is read before the first move of a wave -----------------------------------------------------
    def read_strip(self, name):
        """Make turn.py read the saved strip NAME (fixtures/defender/frames) with the real reader, whatever the planning frame is."""
        strip = cv2.imread(str(defender.FIXTURES / 'frames' / f'{name}.png'))
        self.defender.side_effect = lambda frame: REAL_DEFENDER_READ(strip)

    def fresh_run(self):
        """A second battle in one test: a fresh run folder and reference, the mocks of setUp are kept (their counters reset)."""
        self.write.reset_mock(); self.observe.reset_mock(); self.defender.reset_mock(); self.opens = 0
        self.dir = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.ref = self.dir / 'ref.png'

    def run_arena_one(self, strip, solver=None, *extra, plan_move_time=None):
        self.read_strip(strip)
        plan = self.arena_waves_plan(['ordinary', 'agent', 'agent', 'agent', 'agent'], [solver or {}])
        if plan_move_time:
            data = json.loads(plan.read_text(encoding='utf-8'))
            data['move_time_ms'] = plan_move_time
            plan.write_text(json.dumps(data), encoding='utf-8')
        base = self.with_bar(self.frame, 100, 440)
        self.ref.unlink(missing_ok=True); turn.save_png(self.ref, base)
        calls = []
        def solve(cmd, input, stdout, **kw):
            if '--inspect-cells' in cmd:
                return cached_inspect(cmd, input=input, stdout=stdout, **kw)
            calls.append(cmd)
            stdout.write(self.plan.encode())
            return Mock(returncode=0)
        self.mock('turn.sp.run', side_effect=solve)
        self.frames = [base] * 8   # an empty icon slot is confirmed by a second capture (work order 80: turn.confirm_empty)
        self.args = [str(self.dir)]
        err = StringIO()
        with redirect_stderr(err):
            r = self.cli('--plan', str(plan), '--wave', '1', '--max-turns', '1', *(['--waves-read'] if '--defender' not in extra else []), *extra)   # work order 118: the first wave needs a read
        touches = sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list)
        return r, err.getvalue(), calls, touches

    def test_a_shield_icon_adds_its_flags_to_the_solver_call_and_one_line_says_so(self):
        for strip, flags in (('shield3', ['--first-wave-have=w,f,g,l,d']), ('shield_dl', ['--first-wave-have=d,l']), ('flame', ['--clear-all=f']),
                             ('crest_g', ['--first-wave-no=g']), ('combo5', ['--total-combos=5+']), ('six', ['--first-combos=6']),
                             ('sat_leaf', ['--clear-all=g']), ('sat_burst_side', ['--clear-all=f', '--total-combos=6+']), ('sat_ring5', ['--first-combos=5'])):
            with self.subTest(strip):
                r, err, calls, touches = self.run_arena_one(strip)
                self.assertEqual((r['exit'], r['sent'], touches), (2, 1, 1), (r, err))
                self.assertEqual(len(calls), 1)
                for flag in flags:
                    self.assertIn(flag, calls[0])
                lines = [l for l in err.splitlines() if l.startswith('DEFENDER ')]
                self.assertEqual(len(lines), 1, err)
                self.assertIn('wave 1/5', lines[0])
                self.assertIn('flags: ' + ' '.join(flags), lines[0])
                rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
                self.assertEqual(rows[0]['defender']['flags'], flags)
                note = defender.note_of(rows[0]['defender'])   # work order 86 round 3: the dots of a shield and a greyed sign follow as `defender_info=`
                self.assertTrue(rows[0]['status_line'].endswith('defender=' + defender.label_of(rows[0]['defender']) + (' defender_info=' + note if note else '')), rows[0]['status_line'])   # review 72 r2 L1
                for flag in flags:
                    self.assertIn(flag, rows[0]['flags'])
                self.fresh_run()

    def test_a_clean_backdrop_adds_nothing_and_the_plan_flags_stay(self):
        r, err, calls, touches = self.run_arena_one('backdrop', {'first-combos': '6+'})
        self.assertEqual((r['exit'], r['sent'], touches), (2, 1, 1), (r, err))
        self.assertIn('--first-combos=6+', calls[0])
        self.assertIn('DEFENDER wave 1/5: none', err)
        self.assertIn('flags: none', err)

    # --- work order 74: glass shields (加護) need the decision of the wave -----------------------------------------------------------------
    SHIELDED = ({(2, 2): 'd@', (4, 0): 'd@'}, ['cell 2,2: glass shield (test)', 'cell 4,0: glass shield (test)'])

    def test_shielded_runes_and_no_decision_stop_before_the_solver_and_before_any_touch(self):
        """The plan is silent and the arena defender icon maps to no shield rule: plan_handoff:shield_decision, nothing is chosen by default."""
        self.mock('turn.shield_marks', return_value=self.SHIELDED)
        r, err, calls, touches = self.run_arena_one('backdrop')
        self.assertEqual((r['exit'], r['sent'], touches, calls), (2, 0, 0, []), (r, err))
        self.assertTrue(r['reason'].startswith('plan_handoff:shield_decision: shielded runes at 4,0 2,2'), r['reason'])
        for word in ('enemy skill', 'clear_all', 'keep_one', 'keep:N', 'clear_none', 'never a default'):
            self.assertIn(word, r['reason'])

    def test_a_decision_of_the_wave_goes_to_the_solver_with_the_shield_marks(self):
        self.mock('turn.shield_marks', return_value=self.SHIELDED)
        for rule in ('clear_all', 'keep_one', 'keep:2', 'clear_none'):
            with self.subTest(rule):
                r, err, calls, touches = self.run_arena_one('backdrop', {'shield-rule': rule})
                self.assertEqual((r['exit'], r['sent'], touches), (2, 1, 1), (r, err))
                self.assertIn('--shield-rule=' + rule, calls[0])
                self.assertIn('--mark-cells=2,2:d@+4,0:d@', calls[0])
                rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
                self.assertIn('--shield-rule=' + rule, rows[0]['flags'])
                self.assertEqual(len(rows[0]['shield_cells']), 2)
                self.fresh_run()

    def test_without_shielded_runes_the_decision_is_not_asked(self):
        self.mock('turn.shield_marks', return_value=({}, []))
        r, err, calls, touches = self.run_arena_one('backdrop')
        self.assertEqual((r['exit'], r['sent'], touches), (2, 1, 1), (r, err))
        self.assertFalse(any(f.startswith('--shield-rule') for f in calls[0]))

    def test_the_command_line_flag_is_the_decision_of_a_typed_run(self):
        a = turn.options([str(self.dir), '--wave-ref', str(self.ref), '--shield-rule=keep:2'])
        self.assertEqual(a.flags, ['--shield-rule=keep:2'])
        for bad in ('all', 'keep', 'keep:0', 'keep:10', 'KEEP_ONE'):
            with self.assertRaises(ValueError):
                turn.options([str(self.dir), '--wave-ref', str(self.ref), '--shield-rule=' + bad])

    def test_a_floor_of_the_icon_and_a_higher_floor_of_the_plan_give_the_higher_one(self):
        r, err, calls, touches = self.run_arena_one('combo5', {'first-combos': '7+'})
        self.assertEqual([f for f in calls[0] if f.startswith('--first-combos')], ['--first-combos=7+'])

    def test_puzzle_start_end_and_unknown_icons_stop_before_any_touch_and_before_the_solver(self):
        for strip, kind in (('puzzle', 'puzzle'), ('sat_number', 'unknown'), ('sat_side_only', 'unknown'), ('sat_blank_fx', 'unknown'), ('hourglass', 'time_cut')):
            with self.subTest(strip):
                r, err, calls, touches = self.run_arena_one(strip)
                self.assertEqual((r['exit'], r['sent'], touches, calls), (2, 0, 0, []), (r, err))
                self.assertTrue(r['reason'].startswith(f'plan_handoff:defender_skill:{kind}'), r['reason'])
                self.assertEqual(sum(l.startswith('DEFENDER ') for l in err.splitlines()), 1, err)
                self.assertIn('defender=' + (kind if kind != 'unknown' else 'unknown'), r['status_line'])   # a stop before the touch carries the kind too
                self.fresh_run()

    def test_a_frame_without_a_cd_label_stops_as_unknown(self):
        self.defender.side_effect = lambda frame: REAL_DEFENDER_READ(np.zeros((1170, 540, 3), np.uint8))
        plan = self.arena_waves_plan(['ordinary', 'agent', 'agent', 'agent', 'agent'])
        base = self.with_bar(self.frame, 100, 440)
        self.ref.unlink(missing_ok=True); turn.save_png(self.ref, base)
        self.solver()
        self.frames = [base, base]
        self.args = [str(self.dir)]
        r = self.cli('--plan', str(plan), '--wave', '1', '--max-turns', '1', '--waves-read')
        self.assertEqual((r['exit'], r['sent']), (2, 0), r)
        self.assertIn('plan_handoff:defender_skill:unknown', r['reason'])

    def test_max_moves_caps_the_route_and_never_raises_the_room(self):
        """Work order 89: --max-moves N is the operator's cap of the route in cells (the trick before: a shorter --move-time-ms for the whole stage)."""
        def limit_of(calls):
            return int(next(f for f in calls[0] if f.startswith('--max-moves=')).split('=')[1])
        r0, err0, calls0, _ = self.run_arena_one('backdrop')
        room = limit_of(calls0)
        self.assertGreater(room, 10)   # the profile of the test rig (no device) is the conservative one: 23 cells
        self.fresh_run()
        r1, err1, calls1, _ = self.run_arena_one('backdrop', None, '--max-moves', '10')
        self.assertEqual(limit_of(calls1), 10, (r1, err1))
        self.fresh_run()
        r2, err2, calls2, _ = self.run_arena_one('backdrop', None, '--max-moves', '127')
        self.assertEqual(limit_of(calls2), room, (r2, err2))   # a larger cap never raises the room
        for bad in ('0', '128', '-3'):
            with self.assertRaises(ValueError):
                turn.options([str(self.dir), '--wave-ref', str(self.ref), '--max-moves', bad])

    def test_a_time_cut_goes_on_only_with_the_option_typed_for_it(self):
        r, err, calls, touches = self.run_arena_one('hourglass', None, '--time-cut-ms', '3000')
        self.assertEqual((r['exit'], r['sent'], touches), (2, 1, 1), (r, err))
        self.assertIn('time cut: the move time of this wave is 3000 ms (--time-cut-ms 3000', err)
        self.assertEqual(len(calls), 1)
        limit = int(next(f for f in calls[0] if f.startswith('--max-moves=')).split('=')[1])
        self.fresh_run()
        r2, err2, calls2, _ = self.run_arena_one('backdrop', None, '--move-time-ms', '5000')
        self.assertLess(limit, int(next(f for f in calls2[0] if f.startswith('--max-moves=')).split('=')[1]))   # the 3 s of the cut shorten the route limit
        # review 72 M1: --move-time-ms (or a plan field) below 5000 does NOT unlock the hourglass
        for extra in (('--move-time-ms', '3000'), ('--move-time-ms', '4900'), ('--move-time-ms', '5000')):
            self.fresh_run()
            r3, err3, calls3, touches3 = self.run_arena_one('hourglass', None, *extra)
            self.assertEqual((r3['exit'], r3['sent'], touches3, calls3), (2, 0, 0, []), (extra, r3))
            self.assertIn('plan_handoff:defender_skill:time_cut', r3['reason'])
        self.fresh_run()
        r4, err4, calls4, touches4 = self.run_arena_one('hourglass', None, plan_move_time=4000)
        self.assertEqual((r4['exit'], r4['sent'], touches4, calls4), (2, 0, 0, []), r4)
        self.assertIn('plan_handoff:defender_skill:time_cut', r4['reason'])      # a plan field of 4 s is no unlock either

    def test_time_cut_ms_is_checked_and_only_for_an_arena_plan(self):
        for bad in ('999', '5000', '30000'):
            self.args = [str(self.dir)]
            r = self.cli('--plan', str(self.arena_waves_plan(['ordinary'] * 5)), '--wave', '1', '--time-cut-ms', bad)
            self.assertEqual(r['exit'], 1, (bad, r))
        r = self.cli('--time-cut-ms', '3000', '--wave-ref', str(self.ref))
        self.assertEqual(r['exit'], 1, r)

    def test_a_wave_without_the_hourglass_ignores_time_cut_ms(self):
        r, err, calls, touches = self.run_arena_one('backdrop', None, '--time-cut-ms', '2000')
        limit = int(next(f for f in calls[0] if f.startswith('--max-moves=')).split('=')[1])
        self.fresh_run()
        r2, err2, calls2, _ = self.run_arena_one('backdrop', None)
        self.assertEqual(limit, int(next(f for f in calls2[0] if f.startswith('--max-moves=')).split('=')[1]))

    def test_a_none_wave_then_a_puzzle_wave_in_one_run_stops_at_the_second_without_a_touch(self):
        self.defender.side_effect = [defender.Reading('none', '', (), 1.0, 0.0, why='stub'), defender.Reading('puzzle', '', (), 1.0, 0.1, 'puzzle')] + [
            defender.Reading('puzzle', '', (), 1.0, 0.1, 'puzzle')] * 6
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'])
        self.assertEqual((r['exit'], r['sent']), (2, 1), (r, err))
        self.assertTrue(r['reason'].startswith('plan_handoff:defender_skill:puzzle'), r['reason'])
        self.assertIn('WAVE 1/5 cleared moves=1', err)
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list), 1)

    def test_a_lock_icon_with_a_lock_glow_goes_on_and_the_board_is_checked_at_the_first_step_only(self):
        self.mock('turn.mark_info', return_value=dict(exempt={}, flags=[], route=None, locked=[(0, 0)], blocked=[]))
        r, err, calls, touches = self.run_arena_one('lock')
        self.assertEqual((r['exit'], r['sent'], touches), (2, 1, 1), (r, err))
        # a later step of the same wave with no lock left on the board is not stopped
        self.fresh_run()
        calls_of_mark_info = []
        def marks_gone_after_two(frame, user_flags=(), more=None):
            calls_of_mark_info.append(1)   # call 1: the start check of the arena run, call 2: the first planning step; later steps: no lock left
            return dict(exempt={}, flags=[], route=None, locked=[(0, 0)] if len(calls_of_mark_info) <= 2 else [], blocked=[])
        self.mock('turn.mark_info', side_effect=marks_gone_after_two)
        self.read_strip('lock')
        plan = self.arena_waves_plan(['ordinary', 'agent', 'agent', 'agent', 'agent'])
        base = self.with_bar(self.frame, 100, 440)
        self.ref.unlink(missing_ok=True); turn.save_png(self.ref, base)
        self.solver()
        self.frames = [base, base, base, base, base]
        self.args = [str(self.dir)]
        r2 = self.cli('--plan', str(plan), '--wave', '1', '--max-turns', '2', '--waves-read')
        self.assertNotIn('lock_not_seen', r2['reason'], r2)
        self.assertGreaterEqual(r2['sent'], 1, r2)

    def test_a_start_end_icon_goes_on_with_the_marks_of_the_board_and_stops_without_them(self):
        """Work order 80: the whirl is no stop of its own any more: the GO and END marks of the board (turn.mark_info) give --start and --end; with no marks on
        the board the wave is never played plain."""
        self.mock('turn.mark_info', return_value=dict(exempt={}, flags=[], route=None, locked=[], blocked=[]))
        r, err, calls, touches = self.run_arena_one('sat_whirl')
        self.assertEqual((r['exit'], r['sent'], touches, calls), (2, 0, 0, []), (r, err))
        self.assertEqual(r['reason'], 'plan_handoff:defender_skill:start_end_marks_not_seen')
        self.fresh_run()
        self.mock('turn.mark_info', return_value=dict(exempt={}, flags=['--start=0,0', '--end=1,0'], route=((0, 0), (1, 0)), locked=[], blocked=[], notes=[], soft={}, plain={}))
        self.mock('turn.check_marked_plan')
        # Work order 108: the veto of a GO/END board looks for the GO tag and the END sparks on the live capture. The frames of this rig are synthetic (no tag): the comparison is stubbed here, and the
        # next test runs the same wave with the real comparison (refused before the touch). The comparison itself: test_wo108_marked_board.py.
        self.mock('marked_board.check', return_value=None)
        r, err, calls, touches = self.run_arena_one('sat_whirl')
        self.assertEqual((r['exit'], r['sent'], touches), (2, 1, 1), (r, err))
        self.assertIn('--start=0,0', calls[0])
        self.assertIn('--end=1,0', calls[0])

    def test_a_start_end_board_whose_live_capture_shows_no_go_tag_is_refused_before_the_touch(self):
        """Work order 108: turn.py's veto of a GO/END board is marked_board.check (the exact comparison of master refused every such board). A live capture without the GO tag: no touch."""
        self.mock('turn.mark_info', return_value=dict(exempt={}, flags=['--start=0,0', '--end=1,0'], route=((0, 0), (1, 0)), locked=[], blocked=[], notes=[], soft={}, plain={}))
        self.mock('turn.check_marked_plan')
        r, err, calls, touches = self.run_arena_one('sat_whirl')
        self.assertEqual((r['exit'], r['sent'], touches), (2, 0, 0), (r, err))
        self.assertTrue(r['reason'].startswith('board_did_not_settle:go_end:the GO tag is not on the live capture'), r['reason'])

    def test_a_lock_icon_without_a_lock_glow_on_the_board_stops(self):
        r, err, calls, touches = self.run_arena_one('lock')
        self.assertEqual((r['exit'], r['sent'], touches, calls), (2, 0, 0, []), (r, err))
        self.assertEqual(r['reason'], 'plan_handoff:defender_skill:lock_not_seen_on_board')

    def test_flags_of_the_plan_that_cannot_hold_with_the_icon_stop(self):
        r, err, calls, touches = self.run_arena_one('shield_dl', {'first-wave-no': 'd'})
        self.assertEqual((r['exit'], r['sent'], touches, calls), (2, 0, 0, []), r)
        self.assertIn('plan_handoff:defender_skill_conflict:colour_shield:d,l', r['reason'])

    def test_the_icon_is_read_once_per_wave_not_once_per_move(self):
        self.defender.return_value = defender.Reading('combo_floor', '5', ['--first-combos=5+'], 1.0, 0.1, 'combo5', floor=5)
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'])
        self.assertEqual(len([l for l in err.splitlines() if l.startswith('DEFENDER ')]), 2, err)   # defender 1 once, defender 2 once (it has two planning steps)
        rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertEqual([x['wave'] for x in rows], [1, 2, 2])
        self.assertTrue(all('--first-combos=5+' in x['flags'] for x in rows[:2]), [x['flags'] for x in rows])   # the two planning steps (the last row is the stop)

    def test_defender_name_prints_its_entry_for_the_first_wave_and_the_icon_entries_or_read_defender_for_the_others(self):
        """Work order 90: --defender NAME prints the entry of the defender list for the first wave; the next wave prints what its icon points to, or READ_DEFENDER. Printing only."""
        self.defender.side_effect = [defender.Reading('first_no', 'l', ['--first-wave-no=l'], 1.0, 0.1, 'crest'), defender.Reading('none', '', (), 1.0, 0.0, why='stub')] + [defender.Reading('none', '', (), 1.0, 0.0, why='stub')] * 6
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'], extra=('--defender', '魯迪烏斯'))
        self.assertIn('wave 1: DEFENDER_LIST first-no-colour', err)
        self.assertRegex(err, r'wave 2: READ_DEFENDER: the icon of this defender is none')
        rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertIn('--first-wave-no=l', rows[0]['flags'])   # the name added no flag and removed none: the icon reader decides

    def test_a_name_whose_entry_contradicts_the_icon_flags_is_a_hand_off(self):
        """Review 90 round 1 (Medium): 毛倡妓 reads clear_all:l by the icon; the entry says --first-wave-no=l. The tool must not plan the opposite of the entry."""
        self.defender.return_value = defender.Reading('clear_all', 'l', ['--clear-all=l'], 1.0, 0.1, 'cross')
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'], extra=('--defender', '毛倡妓'))
        self.assertEqual((r['exit'], r['sent']), (2, 0), r)
        self.assertIn('plan_handoff:defender_list_conflict:move-time-light', r['reason'])
        self.assertIn('--clear-all=l', r['reason'])
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list), 0)

    def test_a_wave_change_stops_the_loop_with_read_defender_unless_the_waves_are_declared_read(self):
        """Work order 90 (item 2): after the move that kills wave 1 the next frame shows another defender: the loop stops BEFORE any move on it, prints WAVE_CHANGED and READ_DEFENDER, and
        names the way on (--wave 2 --defender NAME). --waves-read (the plan lists every defender as read in the preview) is the old behaviour."""
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'], waves_read=False, extra=('--defender', 'unlisted'))
        self.assertEqual((r['exit'], r['sent']), (2, 1), r)
        self.assertTrue(r['reason'].startswith('read_defender: wave 2 may carry another defender'), r['reason'])
        self.assertIn('WAVE_CHANGED wave_changed=yes wave_seen=2', err)
        self.assertIn('READ_DEFENDER: another defender may be on the screen', err)
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list), 1)   # only the move on wave 1

    def test_the_first_wave_of_an_arena_run_needs_a_read_before_any_capture(self):
        """Work order 118 (issue #39, owner decision 14): the wave gate is the default from the first wave: without --defender and without --waves-read nothing is captured, planned or sent."""
        plan = self.arena_plan()
        self.args = [str(self.dir)]
        self.write.reset_mock()
        with patch('drag.capture_raw') as capture, patch('turn.sp.run') as solver:
            r = self.cli('--plan', str(plan), '--wave', '1')
            self.assertEqual((r['exit'], r['sent'], r['down_attempted']), (2, 0, False), r)
            self.assertTrue(r['reason'].startswith('read_defender: nobody said which defender stands in wave 1'), r['reason'])
            capture.assert_not_called(); solver.assert_not_called()
        self.assertFalse(self.write.call_args_list)
        self.assertEqual(list(self.dir.glob('turn-loop-*')), [])

    def test_a_move_of_the_arena_loop_leaves_a_read_for_spin_sh_and_a_refusal_before_the_touch_does_not(self):
        """Work order 118: one wave signal: the state of the run folder knows the moves of turn.py too."""
        import wave_change
        r, _ = self.run_arena_two_defenders(['ordinary', 'agent', 'agent', 'agent', 'agent'], extra=('--defender', 'unlisted'), waves_read=False)
        self.assertEqual(r['sent'], 1, r)
        self.assertIn('a move was sent', wave_change.unread(self.dir))
        self.fresh_run()
        wave_change.mark_read(self.dir, 'unlisted')
        with patch('drag.send_once', side_effect=drag.GuardRefusal('No touch.')):
            r, _, _, touches = self.run_arena_one('backdrop')
        self.assertEqual((r['sent'], r['down_attempted'], touches, r['reason']), (0, False, 0, 'No touch.'), r)
        self.assertIsNone(wave_change.unread(self.dir))   # the read before this run still holds

    def test_a_selection_prompt_stops_the_loop_before_any_plan_and_on_the_last_capture(self):
        """Work order 118 (issue #13): the game waits for the choice of a skill."""
        import make_wo118_fixtures
        prompt = make_wo118_fixtures.paint(self.frame)
        for frames, solved in (([prompt] * 4, 0), ([self.frame, prompt, prompt], 1)):   # on the planning capture; on the capture directly before the touch
            with self.subTest(solved=solved):
                self.write.reset_mock()
                solver = self.solver()
                self.frames = list(frames)
                r = json.loads(json.dumps(self.independent_cli('--max-turns', '1')))
                self.assertEqual((r['exit'], r['sent'], r['down_attempted']), (2, 0, False), r)
                self.assertTrue(r['reason'].startswith('selection_prompt: '), r['reason'])
                self.assertEqual(sum('--inspect-cells' not in c.args[0] for c in solver.call_args_list), solved)
                self.assertFalse(any(c.args[0].startswith(b'd ') for c in self.write.call_args_list))

    def test_waves_read_goes_on_across_a_wave_change_without_read_defender(self):
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'])   # --waves-read is the default of this helper
        self.assertEqual((r['sent'], r['reason']), (2, 'max_turns'), r)
        self.assertNotIn('WAVE_CHANGED', err)   # (the defender list may still print READ_DEFENDER for an icon that it cannot name: information, not a stop)
        self.assertNotIn('read_defender', r['reason'])

    def test_waves_read_needs_an_arena_plan(self):
        with self.assertRaisesRegex(ValueError, 'ARENA plan only'):
            turn.options([str(self.dir), '--wave-ref', str(self.ref), '--waves-read'])

    def test_defender_name_with_the_route_stop_stops_before_the_first_move(self):
        self.defender.return_value = defender.Reading('unknown', '', (), 0.3, 0.1, why='stub')
        r, err = self.run_arena_two_defenders(['ordinary', 'ordinary', 'agent', 'agent', 'agent'], extra=('--defender', '黑嘉嘉'))
        self.assertEqual((r['exit'], r['sent']), (2, 0), r)
        self.assertIn('plan_handoff:defender_list:disguise-runes', r['reason'])
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list), 0)

    def test_defender_needs_an_arena_plan_and_a_name_of_the_list(self):
        plan = self.arena_plan()
        with self.assertRaisesRegex(ValueError, 'no entry of that name'):
            turn.options([str(self.dir), '--plan', str(plan), '--wave', '1', '--defender', '潔琪'])
        a = turn.options([str(self.dir), '--plan', str(plan), '--wave', '1', '--defender', 'unlisted'])
        self.assertEqual(a.defender, 'unlisted')
        with self.assertRaisesRegex(ValueError, 'ARENA plan only'):
            turn.options([str(self.dir), '--wave-ref', str(self.ref), '--defender', '洛基'])

    def test_a_plan_without_an_arena_does_not_read_a_defender_for_the_flags(self):
        self.solver()
        self.frames = [self.frame, self.frame]
        r = self.cli('--max-turns', '1')
        err_rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertTrue(all('defender' not in row for row in err_rows), err_rows)

    def test_arena_plan_stops_with_a_clear_line_when_the_next_defender_is_not_ordinary(self):
        r, err = self.run_arena_two_defenders(['ordinary', 'agent', 'agent', 'agent', 'agent'])
        self.assertEqual((r['exit'], r['sent']), (2, 1), r)
        self.assertIn('plan_handoff:arena:W2:agent', r['reason'])
        self.assertIn('WAVE 1/5 cleared moves=1', err)
        self.assertRegex(err, r'WAVE 2/5 stopped moves=0 reason=plan_handoff:arena:W2:agent')
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list), 1)

    def test_arena_next_wave_needs_bars_party_header_and_a_full_enemy(self):
        a = type('A', (), {})(); a.stage = dict(kind='arena', waves=[1, 2, 3]); a.wave = 1
        base = self.with_bar(self.frame, 100, 440)
        data = dict(self.hud, hp=(120, 200))
        nxt = self.next_defender(base)
        self.assertEqual(turn.arena_next_wave(a, base, nxt, data, (120, 200)), 2)
        self.assertEqual(turn.arena_next_wave(a, base, base, data, (120, 200)), None)                  # the same enemy
        hurt = self.with_bar(nxt, 150, 400, pct=60)
        self.assertIsNone(turn.arena_next_wave(a, base, hurt, data, (120, 200)))                       # a damaged enemy is not a new one
        self.assertIsNone(turn.arena_next_wave(a, self.frame, nxt, data, (120, 200)))                  # no bar to compare with
        party = nxt.copy(); cv2.rectangle(party, (20, 520), (500, 580), (255, 255, 255), 6); cv2.line(party, (0, 503), (540, 596), (0, 0, 0), 5)
        self.assertIsNone(turn.arena_next_wave(a, base, party, data, (120, 200)))                      # another team
        header = nxt.copy(); header[10:60] = 250
        self.assertIsNone(turn.arena_next_wave(a, base, header, data, (120, 200)))                     # another header
        self.assertIsNone(turn.arena_next_wave(a, base, nxt, data, (150, 300)))                        # another HP maximum
        for key in ('dialog', 'warnings'):
            self.assertIsNone(turn.arena_next_wave(a, base, nxt, dict(data, **{key: ['x']}), (120, 200)))
        self.assertIsNone(turn.arena_next_wave(a, base, nxt, dict(data, result=True), (120, 200)))
        a.wave = 3                                                                                     # no next wave in the plan
        self.assertIsNone(turn.arena_next_wave(a, base, nxt, data, (120, 200)))

    def test_expired_window_with_a_result_screen_is_a_played_move_exit_0(self):
        self.solver()
        self.frames = [self.frame, self.frame]
        def expire(adb, before, animated, attempt, deadline, post_sample):
            post_sample(cv2.cvtColor(self.next_board(self.last_frame), cv2.COLOR_BGR2RGB).tobytes())
            raise drag.ObservationExpired('No stable changed board within the observation window.')
        self.observe.side_effect = expire
        self.scan.side_effect = [self.hud, dict(self.hud, result=True, hp=None, buttons=['返回選單'])]
        r = self.cli('--max-turns', '2')
        self.assertEqual((r['exit'], r['sent'], r['reason'], r['screen_confirmed']), (0, 1, 'stage_finished', True), r)
        rows = [json.loads(t) for t in Path(r['log']).read_text().splitlines()]
        self.assertEqual(rows[-1]['end_evidence'], 'result screen after the release')

    def test_expired_window_without_evidence_stays_uncertain(self):
        self.solver()
        self.frames = [self.frame, self.frame]
        def expire(adb, before, animated, attempt, deadline, post_sample):
            post_sample(cv2.cvtColor(self.next_board(self.last_frame), cv2.COLOR_BGR2RGB).tobytes())   # a new board, but nothing ended
            raise drag.ObservationExpired('No stable changed board within the observation window.')
        self.observe.side_effect = expire
        r = self.cli('--max-turns', '2')
        self.assertEqual((r['exit'], r['sent'], r['screen_confirmed']), (2, 0, False), r)
        self.assertIn('drag_uncertain_do_not_resend', r['reason'])

    def test_wave_lines(self):
        a = type('A', (), {})(); a.stage = dict(waves=[1, 2, 3]); a.wave = 2
        self.assertEqual(turn.wave_lines(a, 1, {1: 2}, None, None), ['WAVE 1/3 cleared moves=2'])
        self.assertEqual(turn.wave_lines(a, 2, {2: 1}, 2, 'low_team_hp'), ['WAVE 2/3 stopped moves=1 reason=low_team_hp'])
        self.assertEqual(turn.wave_lines(a, 2, {2: 1}, 0, 'stage_finished'), ['WAVE 2/3 cleared moves=1 (stage finished)'])
        self.assertEqual(turn.wave_lines(a, 2, {}, None, None), [])

    def test_non_arena_plans_still_compare_idle_phases_exactly(self):
        self.assertFalse(turn.ARENA)
        base = self.archived_frame('t1')
        moved = base.copy()
        moved[300:340, 200:300] = np.clip(base[300:340, 200:300].astype(np.int16) + 20, 0, 255).astype(np.uint8)
        with self.assertRaisesRegex(turn.Stop, 'wave_stage_or_dialog_changed'):
            turn.same_scene(base, moved)

    def new_install_board(self):
        board = cv2.imread(str(turn.HERE/'fixtures/arena-t1-board.png'))
        labels = (turn.HERE/'fixtures/arena-t1-labels.txt').read_text().split()
        return board, labels

    def test_new_install_board_passes_the_tolerant_rule(self):
        board, labels = self.new_install_board()
        gallery = turn.atlas()
        inexact = [i for i, (cell, label) in enumerate(zip(turn.tiles(board), labels))
                   if not any(b == label and np.array_equal(cell, e) for b, e in gallery)]
        self.assertGreaterEqual(len(inexact), 21)      # 27 of 30 on the reinstalled game
        turn.ordinary(board, labels, gallery)                              # accepted (reader agrees: Node runs)
        # measured margins on this board: worst cell
        worst = [0, 0, 0]
        for i in inexact:
            best = min(turn.cell_strong_stats(turn.tiles(board)[i], e) for b, e in gallery if b == labels[i])
            worst = [max(w, v) for w, v in zip(worst, best)]
        self.assertLessEqual(worst[0], turn.CELL_MAX_STRONG * 0.7)
        self.assertLessEqual(worst[1], turn.CELL_MAX_BLOB * 0.7)
        self.assertLessEqual(worst[2], turn.CELL_MAX_LINE * 0.85)

    # --- work order 52: every inexact cell is judged on its own (rule a tolerant, b user answer, c enhanced) ---
    def run7(self, name):
        board = cv2.imread(str(turn.HERE/f'fixtures/run7-{name}-board.png'))
        labels = (turn.HERE/f'fixtures/run7-{name}-labels.txt').read_text().split()
        return board, labels

    def old_install_board(self):
        board = self.archived_frame('t1')[620:1070].copy()
        gallery = turn.atlas()
        return board, [next(k for k, t in gallery if np.array_equal(t, c)) for c in turn.tiles(board)], gallery

    def test_one_odd_cell_passes_by_the_tolerant_rule_and_is_logged(self):
        board, labels, gallery = self.old_install_board()
        self.assertEqual(turn.ordinary(board, labels, gallery), [])
        board[0, 0] ^= 1
        notes = turn.ordinary(board, labels, gallery)
        self.assertEqual(len(notes), 1)
        self.assertIn('cell 0,0', notes[0]); self.assertIn('rule a', notes[0])

    def test_bottom_row_frame_band_is_not_compared_and_nothing_above_it(self):
        # run7 b3: the plain Heart at 5,4 differed from every exemplar only in rows 82 to 89 (frame under the board).
        board, labels = self.run7('b3')
        gallery = turn.atlas()
        cell = turn.tiles(board)[29]
        self.assertFalse(any(np.array_equal(cell, e) for b, e in gallery if b == 'Heart'))
        self.assertEqual(labels[29], 'Heart')
        self.assertFalse(turn.tolerant_cell_match(cell, 'Heart', gallery))                 # the plain rule still sees the band
        self.assertTrue(turn.tolerant_cell_match(cell, 'Heart', gallery, bottom=True))
        notes = turn.ordinary(board, labels, gallery)
        self.assertTrue(any(n.startswith('cell 5,4 Heart') and 'rule a' in n for n in notes), notes)
        for name, apply in {'patch above the band': lambda c: c.__setitem__((slice(40, 70), slice(30, 60)), 255),
                            'line above the band': lambda c: c.__setitem__((slice(10, 11), slice(0, 90)), 255)}.items():
            live = board.copy(); apply(turn.tiles(live)[29])
            with self.subTest(name), self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:5,4'):
                turn.ordinary(live, labels, gallery, answers=[])
        # the same band difference in a row above the bottom row is not forgiven
        live = board.copy(); turn.tiles(live)[23][:] = turn.tiles(board)[29]
        with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:5,3'):
            turn.ordinary(live, labels[:23] + ['Heart'] + labels[24:], gallery, answers=[])

    def answer(self, board, col, row, colour='Fire', state='enhanced', crop=None):
        from datetime import datetime, timezone
        cell = turn.tiles(board)[6*row+col] if crop is None else crop
        return dict(col=col, row=row, colour=colour, state=state, time=datetime.now(timezone.utc),
                    crop=cv2.resize(cell, (180, 180), interpolation=cv2.INTER_CUBIC), question=cell.copy())

    def test_user_answer_for_this_cell_accepts_an_enhanced_fire(self):
        board, labels = self.run7('b4')
        gallery = turn.atlas()
        self.assertEqual(labels[9], 'Fire')
        cell = turn.tiles(board)[9]
        self.assertFalse(turn.tolerant_cell_match(cell, 'Fire', gallery))     # 1001 strong pixels, patch 617: rule a cannot take it
        with patch.object(turn, 'enhanced_letters', return_value={}):           # isolate rule b
            with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:3,1'):
                turn.ordinary(board, labels, gallery, answers=[])
            notes = turn.ordinary(board, labels, gallery, answers=[self.answer(board, 3, 1)])
            self.assertTrue(any(n.startswith('cell 3,1 Fire') and 'rule b' in n for n in notes), notes)
            wrong = {'another cell': self.answer(board, 2, 1),
                     'another colour': self.answer(board, 3, 1, colour='Water'),
                     'another board (crop of another rune)': self.answer(board, 3, 1, crop=turn.tiles(board)[8])}
            for name, a in wrong.items():
                with self.subTest(name), self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:3,1'):
                    turn.ordinary(board, labels, gallery, answers=[a])

    def test_enhanced_rule_needs_the_colour_of_the_plan(self):
        board, labels = self.run7('b4')
        gallery = turn.atlas()
        note = dict(letter='f', name='Fire', rgb=(246, 100, 66), classifier=('fire', 'enhanced', 0.08), overridden=False)
        with patch.object(turn, 'enhanced_letters', return_value={(3, 1): note}):
            notes = turn.ordinary(board, labels, gallery, answers=[])
            self.assertTrue(any(n.startswith('cell 3,1 Fire') and 'rule c' in n for n in notes), notes)
            with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:3,1'):
                turn.ordinary(board, labels[:9] + ['Water'] + labels[10:], gallery, answers=[])
        with patch.object(turn, 'enhanced_letters', return_value={}), self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:3,1'):
            turn.ordinary(board, labels, gallery, answers=[])

    def test_enhanced_rule_on_the_saved_frame_with_the_real_classifier(self):
        data = Path(os.environ.get('TOS_CELLS_DATA') or turn.PHONE/'datasets/cells')
        if not data.is_dir():
            self.skipTest('no cell classifier data (set TOS_CELLS_DATA)')
        board, labels = self.run7('b4')
        notes = turn.ordinary(board, labels, turn.atlas(), answers=[])
        self.assertTrue(any(n.startswith('cell 3,1 Fire') and 'rule c' in n for n in notes), notes)

    def test_really_special_cells_among_other_cells_still_refuse(self):
        board, labels, gallery = self.old_install_board()
        crops = [('enota3-20261202-234518/boss', 1, 2), ('arena-run-20261203-192938/fire-full', 5, 1),
                 ('celestial-20261204-0735/locks-ref', 0, 0), ('enota4-20261203-001504/pz', 4, 1)]
        for stem, x, y in crops:
            frame = cv2.resize(cv2.imread(str(SHOTS/(stem+'.png'))), (540, 1170), interpolation=cv2.INTER_AREA)
            special = turn.tiles(drag.board(frame))[6*y+x]
            for index in (0, 13, 29):
                live = board.copy(); turn.tiles(live)[index][:] = special
                # an answer for ANOTHER cell, and an answer for this cell from another picture, never cover it
                other = self.answer(live, (index + 1) % 6, 1, colour=labels[index])
                with self.subTest(stem=stem, index=index), patch.object(turn, 'enhanced_letters', return_value={}), \
                        self.assertRaisesRegex(turn.Stop, f'unknown_or_special_cell:{index%6},{index//6}'):
                    turn.ordinary(live, labels, gallery, answers=[other])

    def test_board_answers_match_rules(self):
        import board_answers
        board, labels = self.run7('b4')
        cell = turn.tiles(board)[9]
        ok = lambda c, s: turn.within_limits(turn.cell_strong_stats(c, s))
        a = self.answer(board, 3, 1)
        self.assertIn('Fire/enhanced', board_answers.match([a], cell, 3, 1, 'Fire', ok)[0])
        self.assertIsNone(board_answers.match([a], cell, 2, 1, 'Fire', ok))
        self.assertIsNone(board_answers.match([a], cell, 3, 1, 'Water', ok))
        self.assertIsNone(board_answers.match([a], turn.tiles(board)[8], 3, 1, 'Fire', ok))
        # Work order 155 round 3: the answer stands for the picture that the user saw (`question`: the cell of the frame of his question). A line that came after it is inside the strong limits.
        framed = cell.copy()
        framed[2, 2:88] = np.clip(framed[2, 2:88].astype(int) - 40, 0, 255).astype(np.uint8)
        self.assertTrue(ok(framed, cv2.resize(a['crop'], (90, 90), interpolation=cv2.INTER_AREA)))
        self.assertIsNone(board_answers.match([a], framed, 3, 1, 'Fire', ok))
        self.assertIn('Fire/enhanced', board_answers.match([a, dict(a, question=framed)], framed, 3, 1, 'Fire', ok)[0])   # a newer answer of his for the changed picture
        self.assertIsNone(board_answers.match([dict(a, question=None)], cell, 3, 1, 'Fire', ok))                          # no picture to compare with: it opens nothing

    def test_tests_never_read_the_private_answer_store(self):
        # Work order 60 round 3: every other test runs against a store that does not exist (as in a worktree), not against the 7 MB store of
        # the main folder, whose answers made one test 100 s and whole shards time out.
        import board_answers
        import known_states
        import review_queue
        isolated = Path(os.environ['TOS_REVIEW'])
        self.assertNotEqual(isolated, REAL_REVIEW)
        self.assertEqual(board_answers.review_dir(), isolated)
        self.assertEqual(known_states.REVIEW, isolated)
        self.assertEqual(review_queue.REVIEW, isolated)
        self.assertFalse(isolated.exists())
        self.assertEqual(board_answers.recent(None, None), [])   # nothing is read, nothing is found

    def test_recent_reads_the_frame_of_a_question_once_per_file_version(self):
        # Work order 60 round 3: pre_cell_hash is what board_answers.recent uses to check an answered cell against its saved frame.
        import board_answers
        import rune_data
        path = self.dir/'pre.png'
        frame = np.zeros((2340, 1080, 3), np.uint8)
        frame[:] = (40, 80, 120)
        cv2.imwrite(str(path), frame)
        reads = []
        real = rune_data.frame
        def counting(p, allow_half=False):
            reads.append(str(p)); return real(p, allow_half)
        with patch.object(rune_data, 'frame', counting):
            first = [board_answers.pre_cell_hash(path, i) for i in (0, 7, 29)]
            again = [board_answers.pre_cell_hash(path, i) for i in (0, 7, 29)]
            self.assertEqual((first, len(reads)), (again, 1))             # the 30 hashes of a frame are computed once
            frame[:] = (41, 80, 120)                                       # the frame file changes (found live: arena-t1/f2.png)
            cv2.imwrite(str(path), frame)
            os.utime(path, ns=(1_000_000_000_000, 1_000_000_000_000 + len(reads)))   # a new modification time, whatever the clock grain
            changed = board_answers.pre_cell_hash(path, 0)
        self.assertEqual(len(reads), 2)                                    # read again
        self.assertNotEqual(changed, first[0])                             # and the check follows the new pixels
        with self.assertRaises(OSError):
            board_answers.pre_cell_hash(self.dir/'missing.png', 0)         # a missing frame still fails the row, as before

    def test_board_answers_from_the_saved_review_respect_the_time_window(self):
        from datetime import datetime, timezone
        import board_answers
        review = REAL_REVIEW
        if not (review/'labels.csv').is_file():
            self.skipTest('no review sheet (set TOS_REVIEW to the main folder phone/datasets/review)')
        at = lambda h, m: datetime(2026, 12, 9, h, m, tzinfo=timezone.utc)
        mine = lambda now: [(a['col'], a['row'], a['colour'], a['state']) for a in board_answers.recent(review, at(*now))]
        if (3, 1, 'Fire', 'enhanced') not in mine((7, 31)):
            self.skipTest('the 2026-12-09 arena answers are nore in this review')
        self.assertNotIn((3, 1, 'Fire', 'enhanced'), mine((7, 41)))        # 10 min 24 s later: too old
        self.assertNotIn((3, 1, 'Fire', 'enhanced'), mine((7, 29)))        # before the answer: not valid
        board, labels = self.run7('b4')
        with patch.object(turn, 'enhanced_letters', return_value={}):
            notes = turn.ordinary(board, labels, turn.atlas(), review=review, now=at(7, 31))
            self.assertTrue(any(n.startswith('cell 3,1 Fire') and 'rule b' in n for n in notes), notes)
            # work order 57: with the board in hand the window is gone; the answer holds hours later while the board is unchanged
            notes = turn.ordinary(board, labels, turn.atlas(), review=review, now=at(10, 45))
            self.assertTrue(any(n.startswith('cell 3,1 Fire') and 'rule b' in n for n in notes), notes)
            with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:3,1'):            # before the answer: no
                turn.ordinary(board, labels, turn.atlas(), review=review, now=at(7, 29))
        same = lambda c, saved, bottom: turn.answer_pixels(c, saved, bottom)
        got = lambda cells, h, m: [(a['col'], a['row']) for a in board_answers.recent(review, at(h, m), board=cells, similar=same)]
        cells = turn.tiles(board)
        self.assertEqual(got(cells, 10, 45), [(3, 1)])                 # hours later, board unchanged
        self.assertEqual(got(cells, 7, 29), [])                        # before the answer
        for name, i in {'another cell': 0, 'the answered cell': 9}.items():
            changed = [c.copy() for c in cells]; changed[i][20:70, 20:70] = 255   # a patch: the board is not the one of the question
            with self.subTest(name):
                self.assertEqual(got(changed, 10, 45), [])
        self.assertEqual(got(cells[:29], 10, 45), [])                  # not a board

    def test_edge_line_guard_stops_a_clean_outline_and_not_a_shimmer(self):
        gallery = turn.atlas()
        label, example = next((b, e) for b, e in gallery if b == 'Water')
        self.assertTrue(turn.edge_line_ok(example, label, gallery))
        dotted = example.copy().astype(np.int16)
        for y in range(4, 86, 5):
            dotted[y, 2] += 32
        self.assertFalse(turn.edge_line_ok(np.clip(dotted, 0, 255).astype(np.uint8), label, gallery))   # clean line, quiet cell
        self.assertFalse(turn.edge_line_ok(np.clip(dotted, 0, 255).astype(np.uint8), label, gallery, shimmer=True))
        # Work order 62 (review 57): a shimmer is small in amplitude (here 40 % of the pixels by +-12: more than CELL_WEAK, less
        # than CELL_EDGE_STRONG); an outline dot is not. The faint outline on a shimmering cell must stop.
        for name in ('Water', 'Wood', 'Heart', 'Dark'):
            label, example = next((b, e) for b, e in gallery if b == name)
            rng = np.random.RandomState(7)
            noise = np.where(rng.rand(90, 90) < 0.4, rng.choice([-12, 12], (90, 90)), 0)
            shimmer = np.clip(example.astype(np.int16) + noise[:, :, None], 0, 255).astype(np.uint8)
            with self.subTest(name):
                self.assertFalse(turn.edge_line_ok(shimmer, label, gallery))                      # few inexact cells: strict
                self.assertTrue(turn.edge_line_ok(shimmer, label, gallery, shimmer=True))          # the whole cell shimmers: passes
                for contrast in (32, 64):   # contrast 23 on the real shimmering board z1d: test_replay_52 (here the +-12 noise can hide half of the dots)
                    outlined = shimmer.astype(np.int16)
                    for y in range(4, 86, 5):
                        outlined[y, 2] += contrast
                        outlined[y, 87] += contrast
                    self.assertFalse(turn.edge_line_ok(np.clip(outlined, 0, 255).astype(np.uint8), label, gallery, shimmer=True), contrast)

    # --- work order 52, point 5: an enhanced rune that the reader calls X^ is passed to the solver as its base colour ---
    def run8_frame(self):
        board = cv2.imread(str(turn.HERE/'fixtures/run8-c2-board.png'))
        return board, turn.embed_board(board)

    def solver_text(self, frame, flags, mode='--turn-frame'):
        proc = sp.run(['node', str(turn.PHONE/'autospin.js'), mode, '--dry', '--raw-board-log', *flags],
                      input=turn.frame_input(frame), stdout=sp.PIPE, stderr=sp.STDOUT, timeout=120)
        return proc.stdout.decode('utf-8')

    def test_enhanced_dark_read_as_water_caret_goes_to_the_solver_as_dark(self):
        board, frame = self.run8_frame()
        self.assertIn('ABORT=unknown-or-special 3,0:Water^', self.solver_text(frame, ['--first-combos=5+']))
        said = self.answer(board, 3, 0, colour='Dark', state='enhanced')
        with patch.object(turn, 'enhanced_letters', return_value={}):             # isolate rule b
            marks, lines = turn.enhanced_marks(frame, answers=[said])
            self.assertEqual(marks, {(3, 0): 'd'})
            self.assertTrue(len(lines) == 1 and 'read as Water^' in lines[0] and 'as Dark' in lines[0] and 'rule b' in lines[0], lines)
            for name, a in {'state normal': self.answer(board, 3, 0, colour='Dark', state='normal'),
                            'another cell': self.answer(board, 2, 0, colour='Dark', state='enhanced'),
                            'another picture': self.answer(board, 3, 0, colour='Dark', state='enhanced', crop=turn.tiles(board)[8])}.items():
                with self.subTest(name):
                    self.assertEqual(turn.enhanced_marks(frame, answers=[a]), ({}, []))
            self.assertEqual(turn.enhanced_marks(frame, answers=[]), ({}, []))
        flags = turn.merge_mark_cells(['--first-combos=5+'], marks)
        self.assertEqual(flags, ['--first-combos=5+', '--mark-cells=3,0:d'])
        for mode in ('--turn-frame', '--spin-frame'):                              # both solver modes accept the flag
            with self.subTest(mode=mode):
                text = self.solver_text(frame, flags, mode)
                self.assertNotIn('ABORT', text); self.assertIn('MARK_CELLS=3,0:d', text)
                self.assertEqual(re.search(r'BOARD_ROW0=(.*)', text)[1].split(',')[3], 'Dark')
        self.assertEqual(turn.merge_mark_cells(['--mark-cells=1,1:w', '--x'], {(3, 0): 'd'}), ['--mark-cells=1,1:w+3,0:d', '--x'])
        self.assertEqual(turn.merge_mark_cells(['--x'], {}), ['--x'])

    def test_enhanced_dark_with_the_real_classifier_and_real_shocks_still_stop(self):
        data = Path(os.environ.get('TOS_CELLS_DATA') or turn.PHONE/'datasets/cells')
        if not data.is_dir():
            self.skipTest('no cell classifier data (set TOS_CELLS_DATA)')
        board, frame = self.run8_frame()
        marks, lines = turn.enhanced_marks(frame, answers=[])
        self.assertEqual(marks, {(3, 0): 'd'}); self.assertIn('rule c', lines[0])
        for stem, x, y in [('enota3-20261202-234518/boss', 1, 2), ('arena-run-20261203-192938/fire-full', 5, 1),
                           ('celestial-20261204-0735/locks-ref', 0, 0), ('enota9-20261203-114650/boss', 3, 2),
                           ('enota7-20261203-112122/boss', 1, 1), ('enota4-20261203-001504/pz', 4, 1)]:
            special = turn.tiles(drag.board(cv2.resize(cv2.imread(str(SHOTS/(stem+'.png'))), (540, 1170), interpolation=cv2.INTER_AREA)))[6*y+x]
            live = board.copy(); turn.tiles(live)[3][:] = special                       # in place of the enhanced Dark at 3,0
            with self.subTest(stem=stem):
                self.assertEqual(turn.enhanced_marks(turn.embed_board(live), answers=[]), ({}, []))

    def test_spin_one_passes_the_enhanced_cell_to_the_solver_and_logs_it(self):
        import spin_one
        board, frame = self.run8_frame()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            def capture(adb, ref, expires): ref.write_bytes(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
            seen, real = [], spin_one.subprocess.run
            def solve(cmd, **kw):
                if '--spin-frame' not in cmd: return real(cmd, **kw)   # work order 166: this board has a skull, so the cell reader looks at it before the solver (turn.skull_marks)
                seen.append(cmd); return Mock(returncode=1)
            with patch.dict(os.environ, TOS_SERIAL='x', TOS_DRAG_PROFILE='conservative'), patch.object(drag, 'capture_reference', capture), \
                    patch.object(turn, 'enhanced_marks', return_value=({(3, 0): 'd'}, ['cell 3,0: read as Water^, passed to the solver as Dark (rule b: test)'])), \
                    patch.object(spin_one.subprocess, 'run', solve):
                self.assertEqual(spin_one.run(folder, 'c9', ['--first-combos=5+']), 1)
            self.assertIn('--mark-cells=3,0:d', seen[0]); self.assertIn('--spin-frame', seen[0])
            self.assertIn('passed to the solver as Dark', (folder/'actions.log').read_text(encoding='utf-8'))

    # --- work order 52, point 3: animated objects do not stop the loop; a real wave change or dialog still does ---
    def run7_scene(self):
        folder = SHOTS/'arena-task/run7'
        names = ('w1-ref.png', 'turn-loop-073535ecf5a74481b4810cf916284974/turn-001.png',
                 'turn-loop-f108c4889ae0459a9c88bd2ae511f659/turn-001.png', 'w1-ref2.png')
        if not all((folder/n).is_file() for n in names):
            self.skipTest('run7 frames not found (set TOS_SHOTS to the main folder phone/screenshots)')
        return [turn.screen.read_frame(folder/n) for n in names]

    def test_butterfly_box_arrows_and_cd_blink_do_not_stop_the_wave_check(self):
        ref, *lives = self.run7_scene()
        hp, cd = (205643, 205643), [[54, 1], [291, 1]]
        for i, live in enumerate(lives):
            with self.subTest(frame=i):
                self.assertFalse(np.array_equal(ref, live))
                self.assertFalse(np.array_equal(ref[596:620], live[596:620]))             # was hp_hud_changed
                with self.assertRaises(turn.Stop):
                    turn.exact_scene(ref, live, hp, hp, cd, cd)                               # the old exact rule stops
                turn.same_scene(ref, live, hp, hp, cd, cd)                                    # passes now
                turn.same_scene(ref, live)

    def test_real_wave_change_dialog_and_hp_change_still_stop_with_the_saved_frames(self):
        ref, live, *_ = self.run7_scene()
        hp, cd = (205643, 205643), [[54, 1], [291, 1]]
        turn.same_scene(ref, live, hp, hp, cd, cd)
        other = self.archived_frame('t1')
        wave = live.copy(); wave[120:503] = other[120:503]                                 # another enemy picture (a new wave)
        dialog = live.copy(); dialog[300:560, 70:470] = (40, 40, 40); dialog[330:360, 100:440] = (230, 230, 230)
        banner = live.copy(); banner[20:100, 60:480] = (30, 30, 30)
        board = live.copy(); board[1100:1160, 100:440] = (20, 20, 20)
        enemy_patch = live.copy(); enemy_patch[200:230, 120:150] = 255                        # outside every animated box
        hp_bar = live.copy(); hp_bar[606:612, 100:300] = (20, 20, 20)                         # the HP bar itself
        hp_digit = live.copy(); hp_digit[604:612, 490:500] ^= 255                             # under the last arrow's columns, below its rows
        cd_digit = live.copy(); cd_digit[225:245, 62:75, 2] = 0                               # red channel of the CD row (another digit)
        for name, bad, why in (('wave', wave, 'wave_stage_or_dialog_changed'), ('dialog', dialog, 'wave_stage_or_dialog_changed'),
                               ('banner', banner, 'wave_stage_or_dialog_changed'), ('board', board, 'wave_stage_or_dialog_changed'),
                               ('enemy patch', enemy_patch, 'wave_stage_or_dialog_changed'), ('hp bar', hp_bar, 'hp_hud_changed'),
                               ('hp digit', hp_digit, 'hp_hud_changed'), ('cd digit', cd_digit, 'wave_stage_or_dialog_changed')):
            with self.subTest(name), self.assertRaisesRegex(turn.Stop, why):
                turn.same_scene(ref, bad, hp, hp, cd, cd)
        # a dialog that also covers the animated boxes stops too
        full = live.copy(); full[100:1100, :] = (30, 30, 30)
        with self.assertRaises(turn.Stop):
            turn.same_scene(ref, full, hp, hp, cd, cd)

    # --- work order 52, review round 1 ---
    def test_held_answer_never_counts(self):
        from datetime import datetime, timezone
        import board_answers, learn
        review = REAL_REVIEW
        if not (review/'labels.csv').is_file():
            self.skipTest('no review sheet (set TOS_REVIEW to the main folder phone/datasets/review)')
        now = datetime(2026, 12, 9, 7, 31, tzinfo=timezone.utc)
        mine = lambda: [(a['col'], a['row']) for a in board_answers.recent(review, now)]
        if (3, 1) not in mine():
            self.skipTest('the 2026-12-09 arena answers are not in this review')
        # fire:enhanced at 3,1 of run7 b4, found by the time of its answer: in a repaired copy of the answers (the second machine, issue #176) the item has another key
        (key, row), = [(k, r) for k, r in __import__('review_queue').sheet(review).items() if r['time'] == '2026-12-09T07:30:36.305615+00:00']
        hold = {key: {'answer_time': row['time'], 'reason': 'test'}}
        with patch.object(learn, 'load_hold', return_value=hold):
            self.assertNotIn((3, 1), mine())                                            # a held answer opens no rule
            board, labels = self.run7('b4')
            with patch.object(turn, 'enhanced_letters', return_value={}), self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:3,1'):
                turn.ordinary(board, labels, turn.atlas(), review=review, now=now)
        hold[key]['answer_time'] = '2000-01-01T00:00:00+00:00'                            # a newer answer lifts the hold
        with patch.object(learn, 'load_hold', return_value=hold):
            self.assertIn((3, 1), mine())

    def test_held_answer_does_not_open_the_enhanced_handover(self):
        import board_answers
        board, frame = self.run8_frame()
        with patch.object(turn, 'enhanced_letters', return_value={}), patch.object(board_answers, 'recent', return_value=[]):
            self.assertEqual(turn.enhanced_marks(frame), ({}, []))       # recent() drops held answers, so none is left to use

    def test_bottom_band_has_its_own_limits(self):
        gallery = turn.atlas()
        board, labels = self.run7('b4')
        for cell in (24, 29):                                              # the Wood corners of run7 b4: ornament only
            self.assertTrue(turn.tolerant_cell_match(turn.tiles(board)[cell], 'Wood', gallery, bottom=True))
        plain = next(e for b, e in gallery if b == 'Heart')
        dense = plain.copy(); dense[turn.CELL_BOTTOM_BAND:] = 255             # a white strip over the whole band: not an ornament
        self.assertFalse(turn.tolerant_cell_match(dense, 'Heart', gallery, bottom=True))
        for tile in (dense,):
            live = self.old_install_board()[0]; turn.tiles(live)[29][:] = tile
            labels = [turn.NAMES[k] for k in turn.PLAIN]; labels[29] = 'Heart'
            with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:5,4'):
                turn.ordinary(live, labels, gallery, answers=[])
        self.assertLessEqual(turn.CELL_BOTTOM_BAND, 82)
        # a whole ornament row (plain Wood at 1,4 on run10 e2: 90 strong pixels in ONE row) passes; a block of 160 pixels does not
        wood = next(e for b, e in gallery if b == 'Wood')
        row = wood.copy(); row[turn.CELL_BOTTOM_BAND + 2, :] = 255 - wood[turn.CELL_BOTTOM_BAND + 2, :]
        self.assertTrue(turn.tolerant_cell_match(row, 'Wood', gallery, bottom=True))
        column = wood.copy(); column[turn.CELL_BOTTOM_BAND:, 30:50] = 255 - wood[turn.CELL_BOTTOM_BAND:, 30:50]
        self.assertFalse(turn.tolerant_cell_match(column, 'Wood', gallery, bottom=True))

    def test_bounded_sweep_no_saved_special_rune_passes_rule_a(self):
        import sweep_special_cells
        with patch.object(turn, 'enhanced_letters', return_value={}):
            checked, accepted = sweep_special_cells.sweep(None, None, limit=40, log=lambda m: None)
        self.assertGreater(checked, 40)
        self.assertEqual(accepted, [])
        # with the local evidence: real labelled and reviewed crops, mark fixtures and saved effect frames (bounded, about 15 s)
        review = REAL_REVIEW
        if not (SHOTS.is_dir() and (review/'labels.csv').is_file()):
            self.skipTest('the synthetic part passed; no review sheet or screenshots for the real-evidence sweep (review 60 L: not silent)')
        with patch.object(turn, 'enhanced_letters', return_value={}):
            checked, accepted = sweep_special_cells.sweep(review, SHOTS, limit=40, log=lambda m: None)
        self.assertGreater(checked, 40)
        self.assertEqual(accepted, [])

    def test_overlays_on_the_new_install_board_still_stop(self):
        board, labels = self.new_install_board()
        gallery = turn.atlas()
        cases = {
            'white corner badge': lambda c: c.__setitem__((slice(0, 8), slice(82, 90)), 255),
            'white outline strip': lambda c: c.__setitem__((slice(0, 4), slice(0, 90)), 255),
            'dotted 1px outline': lambda c: [c.__setitem__((slice(y, y+1), 2), 255) for y in range(4, 90, 5)] and [c.__setitem__((slice(y, y+1), 87), 255) for y in range(4, 90, 5)],
            'dark skull-sized patch': lambda c: c.__setitem__((slice(48, 88), slice(52, 88)), 20),
            'crack line': lambda c: cv2.line(c, (5, 5), (80, 80), (255, 255, 255), 2),
        }
        for name, apply in cases.items():
            for index in (1, 14, 29):
                live = board.copy()
                apply(turn.tiles(live)[index])
                with self.subTest(case=name, cell=index), self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell'):
                    turn.ordinary(live, labels, gallery)

    def test_saved_special_frames_never_pass_the_tolerant_rule(self):
        # The eval-2 S3 frame (shocked or special heart) with the other 29 cells of the new board: stops at the cell.
        board, labels = self.new_install_board()
        special = turn.tiles(drag.board(cv2.imread(str(turn.HERE/'fixtures/s3-special-water.png'))))[27]
        for index in (0, 13, 27):
            live = board.copy()
            turn.tiles(live)[index][:] = special
            with self.subTest(index=index), self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell'):
                turn.ordinary(live, labels, turn.atlas())
        # the real effect crops (enhanced, locked, shocked, ice with skull, puzzle outline) are covered by
        # test_real_effect_crops_refuse_even_if_solver_reports_plain and test_real_pandora_board_and_skull_with_ice.

    # --- work order 56: the arena identity check uses strong edges, not block means (the fog behind the defender moves) ---
    def arena_fixture(self, name):
        panel = cv2.imread(str(turn.HERE/f'fixtures/arena-scene/{name}.png'))
        return panel[:383], panel[383:]   # enemy rows 120-503, party rows 503-596

    def test_arena_panel_rule_on_saved_panels(self):
        a, b, other = (self.arena_fixture(n) for n in ('tonight-a', 'tonight-b', 'other-defender'))
        # 2026-12-09 arena-1209/b1 third start (refused as arena_defender_changed): same defender, moving fog
        for i, kind in enumerate(('enemy', 'party')):
            self.assertTrue(turn.arena_panel_unchanged(kind, a[i], b[i]), kind)
        # a real defender change is still detected, in both directions; nothing at all is the same panel
        self.assertFalse(turn.arena_panel_unchanged('enemy', a[0], other[0]))
        self.assertFalse(turn.arena_panel_unchanged('enemy', other[0], a[0]))
        self.assertFalse(turn.arena_panel_unchanged('enemy', a[0], np.zeros_like(a[0])))
        self.assertFalse(turn.arena_panel_unchanged('party', a[1], np.zeros_like(a[1])))
        # a dialog/banner over the panel
        covered = a[0].copy(); covered[60:300, 40:500] = (30, 30, 30); cv2.rectangle(covered, (60, 100), (480, 260), (240, 240, 240), 3)
        self.assertFalse(turn.arena_panel_unchanged('enemy', a[0], covered))

    def test_arena_cd_badges_must_keep_count_and_place(self):
        self.assertTrue(turn.arena_cd_unchanged([(110, 1)], [(112, 2)]))      # the digit may change, the badge stays
        self.assertTrue(turn.arena_cd_unchanged(None, [(110, 1)]))            # not read yet is no evidence
        self.assertTrue(turn.arena_cd_unchanged([], []))
        self.assertFalse(turn.arena_cd_unchanged([(110, 1)], []))             # a badge that disappears (review)
        self.assertFalse(turn.arena_cd_unchanged([], [(110, 1)]))
        self.assertFalse(turn.arena_cd_unchanged([(110, 1)], [(110, 1), (300, 2)]))
        self.assertFalse(turn.arena_cd_unchanged([(110, 1)], [(200, 1)]))

    def shot_frame(self, rel):
        path = SHOTS/rel
        if not path.is_file():
            self.skipTest(f'saved frame not available: {rel}')
        return cv2.resize(turn.screen.read_frame(path), (540, 1170), interpolation=cv2.INTER_AREA)

    def gate_frames(self):
        files = sorted(f for f in (SHOTS/'arena-1209').glob('drag-gate-*.raw') if 'post' not in f.name)[:23]   # the operator may add later frames
        if len(files) < 23:
            self.skipTest('the arena-1209 pre-drag battle frames are not available')
        return [drag.raw_frame(f.read_bytes()) for f in files]

    # defenders seen in the 23 pre-drag battle frames of arena-1209 (read from the pictures; the same defender comes back
    # in every battle: frame index lists)
    GATE_GROUPS = [[0, 5, 10], [1, 6, 11], [2, 7, 12], [3, 8, 13], [4, 9, 14], [15, 22], [16], [17], [18, 19, 20], [21]]

    def test_arena_identity_on_every_pair_of_real_battle_frames(self):
        # Review round 1: 19 same-defender pairs must pass, 234 different-defender pairs must stop (arena_panel_unchanged).
        frames = self.gate_frames()
        group = {i: g for g, members in enumerate(self.GATE_GROUPS) for i in members}
        wrong = []
        for i, j in itertools.combinations(range(len(frames)), 2):
            same = turn.arena_panel_unchanged('enemy', frames[i][120:503], frames[j][120:503])
            if same != (group[i] == group[j]):
                wrong.append((i, j, same))
        self.assertEqual(wrong, [])

    def test_arena_identity_dialog_frames_still_differ(self):
        # selection dialogs of 2026-12-07 and 2026-12-09 are not battle frames, but a dialog over the panel must stop too
        for folder, x, y in [('arena-dec07-0052', 'a02-before', 'a21-before'), ('arena-1209', '1-before', '10-before')]:
            ref, live = self.shot_frame(f'{folder}/{x}.png'), self.shot_frame(f'{folder}/{y}.png')
            self.assertFalse(turn.arena_panel_unchanged('enemy', ref[120:503], live[120:503]), (folder, x, y))

    def test_arena_starts_of_2026_12_09_pass_and_the_result_screen_does_not(self):
        base = SHOTS/'arena-1209/b1'
        loops = sorted(base.glob('turn-loop-*'))
        if len(loops) != 3:
            self.skipTest('the three refused arena starts are not available')
        turn.ARENA = True
        try:
            for folder in loops:
                ref, live = (turn.screen.read_frame(folder/n) for n in ('arena-start.png', 'turn-001.png'))
                with self.subTest(folder=folder.name):
                    turn.exact_scene(ref, live, (232750, 232750), (232750, 232750), [(110, 1)], [(110, 1)])
            ref = turn.screen.read_frame(loops[0]/'arena-start.png')
            result = self.shot_frame('arena-1209/b1res.png')
            with self.assertRaises(turn.Stop):   # a result or banner screen
                turn.exact_scene(ref, result, (232750, 232750), (232750, 232750), [(110, 1)], [(110, 1)])
            other = self.gate_frames()[1].copy()
            other[:120] = ref[:120]; other[596:] = ref[596:]   # only the enemy panel differs: a different defender
            with self.assertRaisesRegex(turn.Stop, 'arena_defender_changed'):
                turn.exact_scene(ref, other, (232750, 232750), (232750, 232750), [(110, 1)], [(110, 1)])
        finally:
            turn.ARENA = False

    def test_planning_transition_after_confirmed_drag(self):
        base = self.archived_frame('t1')
        self.ref.unlink()
        turn.save_png(self.ref,base)
        banner = base.copy()
        cv2.putText(banner,'Battle 02/08',(220,180),cv2.FONT_HERSHEY_SIMPLEX,.56,(155,)*3,1,cv2.LINE_AA)
        reader = OCR_ENGINE()
        self.scan.side_effect = lambda f,_: SCAN(f,reader)
        self.frames = [base,base,banner]
        r = self.cli('--max-turns','2')
        self.assertEqual((r['exit'],r['sent'],r['reason']), (2,1,'wave_transition'))
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)

    def test_stale_board_hp_enemy_and_wave(self):
        self.solver()
        for y, reason, flags in [(100,'wave_stage_or_dialog_changed',[]), (622,'board_did_not_settle',[]),
                                 (600,'hp_hud_changed',[]), (231,'enemy_cd_region_changed',
                                  ['--stop-cd','1','--enemy-count','1'])]:
            live = self.frame.copy()
            if y == 100:
                live[y:y+60,140:220] = 240
                self.frames = [live]
                self.assertEqual(self.independent_cli()['reason'],reason)
            else:
                live[y,100] = 240
            self.frames = [self.frame,live]
            self.assertEqual(self.independent_cli(*flags)['reason'],reason)
        self.write.assert_not_called()

    def test_one_turn_warning_after_down_stops_before_first_move(self):
        self.solver()
        def status():
            if self.write.called: raise drag.GuardRefusal('MaaTouch rejected the input')
        @contextmanager
        def stream(adb, attempt):
            yield Mock(stdin=Mock(write=self.write), check_status=status, returncode=None)
        with patch.object(drag,'maatouch_stream',side_effect=stream) as opened:
            result = self.cli('--max-turns','1')
        opened.assert_called_once(); self.observe.assert_not_called()
        self.assertEqual((result['exit'],result['sent'],result['screen_confirmed']),(2,0,False),result)
        self.assertIn('drag_uncertain_do_not_resend',result['reason'])
        self.assertEqual([call.args[0][:1] for call in self.write.call_args_list],[b'd',b'u'])

    def test_no_retry_after_uncertain_send(self):
        self.solver()
        self.observe.side_effect = ValueError('did not settle')
        result = self.cli('--max-turns','3')
        self.assertTrue(result['reason'].startswith('drag_uncertain_do_not_resend:'))
        self.assertEqual((result['exit'],self.opens), (2,1))
        self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)

    def test_audit_and_status_failure_after_down_never_replays(self):
        self.solver()
        observer = self.observe.side_effect
        real_open = Path.open

        def fail_log(path,*args,**kwargs):
            if path.name == 'turns.jsonl':
                raise OSError('no space')
            return real_open(path,*args,**kwargs)

        class ClosedOutput:
            def write(self, _):
                raise BrokenPipeError('closed')

        for confirmed in (False,True):
            run = self.dir/str(confirmed)
            run.mkdir()
            self.args[0] = str(run)
            self.observe.side_effect = observer if confirmed else ValueError('no stable board')
            self.write.reset_mock()
            stderr = StringIO()
            with patch.object(Path,'open',fail_log), redirect_stdout(ClosedOutput()), redirect_stderr(stderr):
                code = turn.main(self.args + ['--max-turns','2'])
            r = json.loads(stderr.getvalue().strip().splitlines()[-1])  # the STATUS line (work order 56) comes before the final JSON
            self.assertEqual((code,r['exit'],r['down_attempted'],r['screen_confirmed'],r['sent']),
                             (2,2,True,confirmed,int(confirmed)))
            self.assertTrue(r['reason'].startswith('changed_board_stable' if confirmed else 'drag_uncertain'))
            self.assertIn('do_not_resend', r['reason'])
            self.assertIn('no space', r['audit_error'])
            backup = Path(r['log']).with_name('actions.log').read_text(encoding='utf-8').splitlines()[-1]
            self.assertEqual(json.loads(backup),r)
            self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.write.call_args_list),1)
            self.assertEqual(sum(c.args[0].startswith(b'u ') for c in self.write.call_args_list),1)

    def test_missing_post_frame_audit_stops_after_confirmed_change(self):
        self.solver()
        observer = self.observe.side_effect

        def confirm(*args):
            observer(*args)
            args[3].last_raw = b'test'

        self.observe.side_effect = confirm
        real_open = Path.open

        def fail_post(path,*args,**kwargs):
            if path.name.endswith('.post.raw'):
                raise OSError('no space')
            return real_open(path,*args,**kwargs)

        with patch.object(Path,'open',fail_post), redirect_stderr(StringIO()):
            result = self.cli('--max-turns','2')
        self.assertEqual((result['exit'],result['sent'],result['screen_confirmed'],self.opens),(2,1,True,1))
        self.assertIn('no space',result['audit_error'])

    def test_read_battle_fields_from_screen_rows(self):
        full = [('205643/205643',.99,780,1217), ('Battle 04/08',.85,500,600)]
        with patch('turn.screen.rows', side_effect=[full, [], [], [], [('CD 2',.95,100,471)]]):
            data = SCAN(self.frame, None)
        self.assertEqual(data['hp'], (205643,205643))
        self.assertEqual(data['enemy_cd'],[2])
        self.assertTrue(data['transition'])
        receipt = [('omplete',.94,550,638), ('獲得Exp',.94,270,852), ('返回選單',.95,180,2266)]
        for rows, done in [(receipt,True), (receipt[:1],False), (receipt[1:],False)]:
            with patch('turn.screen.rows', side_effect=itertools.chain([rows],itertools.repeat([]))):
                self.assertEqual(SCAN(self.frame,None)['result'],done)


def enemy_rows():
    import enemy
    return enemy.FRAME_ROWS


SUBPROCESS_RUN = sp.run
SCAN = turn.scan
OCR_ENGINE = turn.screen.engine
CAPTURE_READY = drag.capture_ready
DEVICE_READY = drag.device_ready
OBSERVE_BOARD = drag.observe_board
if __name__ == '__main__':
    import atexit
    atexit.register(save_node_cache)
    unittest.main()
