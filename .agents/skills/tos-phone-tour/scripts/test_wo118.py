"""Work order 118 (issues #13, #39, #30): the selection prompt stops every tool, the first arena wave is gated, one wave signal. No device: small crops and the fake phone of fake_device.py."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import defender
import defender_list as dl
import drag
import enemy
import fake_device
import make_wo118_fixtures as fx
import ocr_cache
import outline_play
import replay118
import selection_prompt
import spin_one
import status
import team_profile
import turn
import wave_change as wc
from test_guards import run_spin as run_spin_sh   # noqa: E402  the shell of spin.sh without adb, node and ffmpeg

ocr_cache.install()
HERE = Path(__file__).resolve().parent
OUTLINE = HERE / 'fixtures' / 'wo90' / 'outline'
ARENA = dict(defender=None, arena=True, use_ignores=False)


def plain():
    """A battle frame with 30 ordinary runes and nothing else (no HUD)."""
    frame = np.full((1170, 540, 3), 45, np.uint8)
    frame[620:1070] = cv2.imread(str(HERE / 'fixtures' / 'turn-plain.png'))
    return frame


def in_arena(frame):
    out = frame.copy()
    out[wc.ARENA_AT] = cv2.imread(str(wc.ARENA_MARK))
    return out


def picture(name):
    return cv2.resize(cv2.imread(str(OUTLINE / f'{name}.png')), (540, 1170), interpolation=cv2.INTER_AREA)


def raw(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()


def run_spin(folder, pre, gate=None, post=None, flags=(), name='x', mode='stable'):
    """spin_one.run on the fake phone: (exit code or the text of the stop, the packets of the drags, the solver calls)."""
    scene = fake_device.Scene(name, pre=[raw(f) for f in pre], gate=raw(gate) if gate is not None else None, post=raw(post) if post is not None else None, post_mode=mode)
    dev, solved, real = fake_device.FakeDevice([scene], advance_on_drag=False), [], sp.run

    def watched(cmd, *a, **k):
        if '--spin-frame' in cmd:
            solved.append(cmd)
        return real(cmd, *a, **k)
    with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), patch.object(sp, 'run', watched):
        try:
            code = spin_one.run(Path(folder), name, ['--search-ms=0', '--search-states=20000', '--first-combos=2+', *flags])
        except (turn.Stop, ValueError) as error:
            code = str(error)
    return code, [e for d in dev.drags for e in d.events], solved


class PromptReader(unittest.TestCase):
    ROWS = json.loads((fx.FOLDER / 'corners.json').read_text(encoding='utf-8'))

    def test_every_recorded_prompt_is_open_also_with_chosen_columns_fog_and_a_dark_board(self):
        for name in self.ROWS['open']:
            self.assertEqual(selection_prompt.read(fx.paint(plain(), name)).state, 'open', name)
            self.assertTrue(selection_prompt.problem(fx.paint(plain(), name)).startswith('selection_prompt: '), name)

    def test_boards_after_the_choice_shape_borders_and_red_boards_are_no_prompt(self):
        for name in self.ROWS['not']:
            self.assertIsNone(selection_prompt.read(fx.paint(plain(), name)).state, name)
            self.assertIsNone(selection_prompt.problem(fx.paint(plain(), name)), name)
        self.assertIsNone(selection_prompt.problem(plain()))
        self.assertIsNone(selection_prompt.problem(picture('b3w2')))

    def test_a_board_between_the_two_is_a_stop_with_its_own_reason(self):
        frame, open_one = plain(), fx.paint(plain())
        for i, (x, y) in enumerate(fx.points()):
            if i < 11:
                frame[y - 9:y + 10, x - 9:x + 10] = open_one[y - 9:y + 10, x - 9:x + 10]
        self.assertEqual(selection_prompt.read(frame), ('maybe', 11))
        self.assertTrue(selection_prompt.problem(frame).startswith('selection_prompt_maybe: '))

    def test_both_capture_sizes_and_no_other(self):
        self.assertEqual(selection_prompt.read(cv2.resize(fx.paint(plain()), (1080, 2340), interpolation=cv2.INTER_NEAREST)).state, 'open')
        with self.assertRaises(ValueError):
            selection_prompt.read(np.zeros((100, 100, 3), np.uint8))


class PromptStopsTheTools(unittest.TestCase):
    def test_spin_stops_before_the_solver_and_before_any_touch(self):
        for name in ('gods-night/sd1.png', 'phone-heart/s5.png', 'sat-1212/352-before.png'):
            with tempfile.TemporaryDirectory() as tmp:
                code, touches, solved = run_spin(tmp, [fx.paint(plain(), name)], plain(), plain())
            self.assertTrue(str(code).startswith('selection_prompt: '), (name, code))
            self.assertEqual((touches, solved), ([], []), name)

    def test_spin_stops_on_the_capture_directly_before_the_touch(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, touches, solved = run_spin(tmp, [plain()], fx.paint(plain()), plain())
            log = (Path(tmp) / 'actions.log').read_text(encoding='utf-8')
        self.assertEqual((code, touches, len(solved)), (1, [], 1))
        self.assertIn('Refused before touch', log)

    def test_the_last_check_refuses_a_prompt_that_the_board_comparison_would_leave_out(self):
        """The comparisons of GO/END and shocked boards leave cells out; the prompt check stands before them and is a refusal without a touch."""
        with self.assertRaisesRegex(drag.GuardRefusal, '^selection_prompt: '):
            turn.no_selection_prompt(fx.paint(plain()), drag.GuardRefusal)
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        veto = source[source.index('    def veto(live):'):]
        self.assertLess(veto.index('no_selection_prompt(live'), veto.index('if go_end:'))

    def test_an_ordinary_board_is_planned_and_sent_as_before(self):
        after = plain()
        after[620:1070] = after[620:1070, ::-1]
        with tempfile.TemporaryDirectory() as tmp:
            code, touches, solved = run_spin(tmp, [plain()], plain(), after)
        self.assertEqual((code, len(solved)), (0, 1))
        self.assertTrue(touches)

    def test_the_cell_check_of_turn_names_the_prompt(self):
        with patch.object(turn.sp, 'run', side_effect=AssertionError('no reader runs')), self.assertRaisesRegex(turn.Stop, '^selection_prompt: '):
            turn.inspect_cells(fx.paint(plain()), None, 5)

    def test_status_says_selection_prompt_and_never_ordinary(self):
        """phone-heart s4 and s5 (columns chosen) read `board=ordinary` before."""
        with patch.object(sp, 'run', side_effect=AssertionError('no reader runs')):
            for name in ('phone-heart/s5.png', 'gods-night/sd1.png'):
                self.assertEqual(status.read_board(fx.paint(plain(), name)), ('special:selection_prompt', None))
        notes = []
        data = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(10, 10), enemy_cd=[1], cd_complete=True, wave_counters=[])
        for name in ('gods-night/sd1.png', 'gods-night/pc/w7e.png'):
            with patch.object(turn, 'scan', return_value=data):
                text = status.build(fx.paint(plain(), name), None, notes=notes)
            self.assertIn(' board=special:selection_prompt screen=battle ', text)
        self.assertTrue(notes and notes[0].startswith('SELECTION_PROMPT selection_prompt: '), notes)

    def test_an_outline_decision_never_covers_a_prompt(self):
        """The prompt has the border of a shape round all 30 cells: --use-team-ignores would have lifted the only stop of that board."""
        profile = team_profile.load(team_profile.path_of('1-28'))
        frame = picture('b3w2')
        self.assertIsNotNone(outline_play.decide(profile, True, defender.read(frame), None, frame)[0])
        for name in (None, '洛基'):
            decision, why = outline_play.decide(profile, True, defender.read(frame), name, fx.paint(frame))
            self.assertIsNone(decision)
            self.assertTrue(why.startswith('selection_prompt: '), why)


class SecondIcon(unittest.TestCase):
    """Review 90 round 2 (Low): an unknown second icon passed as `no second icon`."""
    PROFILE = team_profile.load(team_profile.path_of('1-28'))

    def decide(self, frame, name=None):
        with patch.object(defender, 'read_second', return_value=None):   # an icon that no template has
            return outline_play.decide(self.PROFILE, True, defender.Reading('puzzle', '', (), 0.95, 0.1, 'tpl', ignored=('puzzle:proven',)), name, frame)

    def test_the_recorded_shape_waves_still_pass(self):
        for name in ('b3w2', 'b4w2', 'b6w1', 'b7w1', 'b8w1', 'b9w1', 'b10w1'):
            self.assertIsNotNone(self.decide(picture(name))[0], (name, self.decide(picture(name))[1]))

    def test_a_picture_at_the_place_of_the_second_icon_is_refused_on_both_paths(self):
        frame = picture('b3w2')
        x, _ = defender.locate_cd(frame)
        top, left = defender.SLOT_TOP, x + defender.SLOT_LEFT
        icon = frame[top:top + defender.SLOT_H, left:left + defender.SLOT_W].copy()
        frame[top + defender.SLOT2_DY + 10:top + defender.SLOT2_DY + 10 + defender.SLOT_H - 14, left:left + defender.SLOT_W] = cv2.convertScaleAbs(icon[:defender.SLOT_H - 14], alpha=1.9)
        for name in (None, '洛基'):
            decision, why = self.decide(frame, name)
            self.assertIsNone(decision, name)
            self.assertIn('the place of a second icon is not quiet', why)

    def test_no_frame_and_a_washed_out_icon_grant_nothing(self):
        self.assertIsNone(self.decide(None)[0])
        frame = picture('b6w1')
        washed = defender.Reading('unknown', '', (), 0.55, 0.1, why='best crest_f 0.55 (below 0.6), structure 18.7, washed out')
        self.assertIsNone(outline_play.decide(self.PROFILE, True, washed, '木法沙', frame)[0])


class FirstWave(unittest.TestCase):
    """Issue #39, owner decision 14: in arena runs the wave gate from the first wave is the default."""

    def test_the_arena_mark(self):
        self.assertTrue(wc.arena_seen(in_arena(plain())))
        self.assertFalse(wc.arena_seen(plain()))
        dim = (in_arena(plain()) * 0.4).astype(np.uint8)   # under a dialog: no battle screen that a tool plays
        self.assertFalse(wc.arena_seen(dim))
        for name in ('b3w2', 'b6w1'):
            self.assertTrue(wc.arena_seen(picture(name)), name)   # recorded arena frames

    def test_a_fresh_folder_is_unread_until_the_read_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            for given in (ARENA, dict(ARENA, defender='unlisted')):   # a name on the move is no read
                with self.assertRaisesRegex(turn.Stop, '^read_defender: READ_DEFENDER: the first wave of this battle was not read'):
                    spin_one.read_pending(Path(tmp), given)
            wc.update(tmp, picture('b6w1'))   # a status step without --defender is no read either
            with self.assertRaisesRegex(turn.Stop, 'no defender was named'):
                spin_one.read_pending(Path(tmp), ARENA)
            wc.acknowledge(tmp, '木法沙')
            spin_one.read_pending(Path(tmp), ARENA)
            spin_one.read_pending(Path(tmp), dict(ARENA, arena=False))

    def test_a_result_screen_ends_the_read_of_the_battle(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.mark_read(tmp, '洛基')
            status.wave_signal(tmp, None, None, {}, 'result')
            self.assertIn('ended on its result screen', wc.unread(tmp))
            _, state = wc.update(tmp, picture('b6w1'))   # the first frame of the next battle: a new count, still unread
            self.assertEqual((state['wave_seen'], state['defender']), (1, None))
            self.assertIn('first wave', wc.unread(tmp))

    def test_spin_without_any_arena_option_is_gated_by_the_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, touches, solved = run_spin(tmp, [in_arena(plain())], in_arena(plain()), plain())
            self.assertTrue(str(code).startswith('read_defender: '), code)
            self.assertEqual((touches, solved), ([], []))
        with tempfile.TemporaryDirectory() as tmp:   # the same command after the read step
            wc.mark_read(tmp, 'unlisted')
            code, touches, solved = run_spin(tmp, [in_arena(plain())], in_arena(plain()), in_arena(plain()[::-1]))
            self.assertTrue(touches)
            self.assertIn('a move was sent', wc.unread(tmp))   # the next move needs a judged frame first, without --arena

    def test_a_stage_battle_needs_no_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, touches, solved = run_spin(tmp, [plain()], flags=['--dry'])
            self.assertEqual((code, len(solved)), (0, 1))


class ExitThree(unittest.TestCase):
    """Review 90: no test ran spin_one._run with a drag that ends with exit 3."""

    def test_an_uncertain_move_leaves_the_next_arena_move_refused(self):
        frame = in_arena(plain())
        after = in_arena(plain())
        after[620:1070] = after[620:1070, ::-1]
        with tempfile.TemporaryDirectory() as tmp:
            wc.mark_read(tmp, 'unlisted')
            with patch.object(drag, 'end_reason', return_value=None):   # no end-of-battle evidence on this synthetic frame (no OCR)
                code, touches, _ = run_spin(tmp, [frame], frame, after, mode='ends')
            self.assertEqual(code, 3)
            self.assertTrue(touches)
            state = wc.load_state(tmp)
            self.assertTrue(state['touch_pending'])
            for flags in ((), ('--defender=unlisted',), ('--arena',)):
                code, touches, solved = run_spin(tmp, [frame], frame, after, flags=flags, name='y' + str(len(flags)) + (flags[0][2] if flags else ''))
                self.assertTrue(str(code).startswith('read_defender: '), (flags, code))
                self.assertEqual((touches, solved), ([], []), flags)

    def test_a_refusal_before_the_touch_keeps_the_read(self):
        frame, other = in_arena(plain()), in_arena(plain())
        other[620:1070] = other[620:1070, ::-1]
        with tempfile.TemporaryDirectory() as tmp:
            wc.mark_read(tmp, 'unlisted')
            code, touches, _ = run_spin(tmp, [frame], other, frame)   # the board changed after planning
            self.assertEqual((code, touches), (1, []))
            self.assertIsNone(wc.unread(tmp))


class ReadNotRecorded(unittest.TestCase):
    def signal(self, state, data=None):
        with tempfile.TemporaryDirectory() as tmp:
            wc.save_state(tmp, dict(wc.new_state(), pending_read=True, wave_seen=2))
            text, lines = status.wave_signal(tmp, picture('b6w1') if state == 'battle' else None, None, data or {}, state, read='unlisted')
            return text, lines, wc.unread(tmp)

    def test_a_dialog_a_banner_a_result_and_another_screen_say_why_and_stay_refused(self):
        for state, data in (('dialog', {}), ('other', {}), ('?', {}), ('other', {'transition': True}), ('battle', {'transition': True}), ('result', {})):
            text, lines, unread = self.signal(state, data)
            self.assertTrue(lines and lines[0].startswith('READ_NOT_RECORDED: '), (state, data, lines))
            self.assertIsNotNone(unread, (state, data))
            self.assertRegex(text, r'^wave_changed=(unsure|no)', state)
        self.assertEqual(self.signal('dialog')[0], 'wave_changed=unsure wave_seen=2')

    def test_a_settled_battle_screen_records_the_read(self):
        text, lines, unread = self.signal('battle')
        self.assertEqual((lines, unread), ([], None))

    def test_a_name_without_a_run_folder_says_so(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status.main([str(OUTLINE / 'b6w1.png'), '--defender', '木法沙'])
        self.assertRegex(out.getvalue(), r'(?m)^READ_NOT_RECORDED: no --run RUN_DIR')

    def test_status_asks_for_the_read_of_the_first_arena_wave_without_an_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status.main([str(OUTLINE / 'b3w2.png'), '--run', tmp])
            lines = out.getvalue().splitlines()
            self.assertTrue(any(l.startswith('READ_DEFENDER: the first wave of this battle was not read') for l in lines), lines)
            self.assertTrue(lines[-1].startswith('STATUS wave_changed=no wave_seen=1 hp='), lines[-1])


class TheNameOfTheMove(unittest.TestCase):
    """Issue #115: `spin.sh RUN NAME --defender 起結有序` on the free stage, where the icon is unknown, printed `READ_DEFENDER: ... no name was given` above the STATUS line of its own move."""
    def said(self, run, name, *more):
        """The lines of the STATUS step after a move against `b6w1`: NAME is the picture on the screen now. The icon counts as unknown."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(status, 'defender_text', lambda frame: 'unknown'):
            self.assertEqual(status.main([str(OUTLINE / f'{name}.png'), '--ref', str(OUTLINE / 'b6w1.png'), '--run', run, '--arena', *more]), 0)
        return out.getvalue().splitlines()

    def test_its_entry_is_printed_while_the_wave_is_the_same_and_it_is_never_a_read(self):
        with tempfile.TemporaryDirectory() as run:
            wc.update(run, picture('b6w1'), arena=True)
            wc.acknowledge(run, 'shape-strict')
            before = self.said(run, 'b6w1')
            self.assertIn('no name was given', before[0])
            lines = self.said(run, 'b6w1', '--named', 'shape-strict')
            self.assertTrue(lines[0].startswith('DEFENDER_LIST shape-strict'), lines[0])
            self.assertTrue(lines[-1].startswith('STATUS wave_changed=no '), lines[-1])
            self.assertFalse([line for line in lines if line.startswith('READ_DEFENDER')], lines)
            lines = self.said(run, 'b3w2', '--named', 'shape-strict')   # another enemy: the name of the move before says nothing about it
            self.assertTrue([line for line in lines if line.startswith('READ_DEFENDER')], lines)
            self.assertFalse([line for line in lines if line.startswith('DEFENDER_LIST shape-strict')], lines)
            self.assertIsNotNone(wc.unread(run))
            self.said(run, 'b3w2', '--named', 'shape-strict')
            self.assertIsNotNone(wc.unread(run))                        # still: only status.py --defender is a read

    def test_the_result_screen_prints_no_entry(self):
        with patch.object(status, 'build', lambda *a, **k: 'STATUS wave_changed=no wave_seen=2 hp=? screen=result'), contextlib.redirect_stdout(io.StringIO()) as out:
            status.main([str(OUTLINE / 'b6w1.png'), '--arena', '--named', 'shape-strict'])
        self.assertEqual(out.getvalue(), 'STATUS wave_changed=no wave_seen=2 hp=? screen=result\n')

    def test_spin_sh_gives_the_name_to_the_status_step(self):
        if not shutil.which('bash'):
            self.skipTest('no bash')
        with tempfile.TemporaryDirectory() as tmp:
            tools, python = (Path(tmp) / part for part in ('tree/.agents/skills/tos-phone-tour/scripts', 'tree/.venv/bin/python'))
            tools.mkdir(parents=True)
            python.parent.mkdir(parents=True)
            for name in ('spin.sh', 'snap.sh'):
                (tools / name).write_bytes((HERE / name).read_bytes())
            python.write_bytes(b'#!/bin/bash\n[[ $2 == */status.py ]] && printf "%s\\n" "$@" > status.args\nexit 0\n')
            python.chmod(0o755)
            phone = '''
                timeout() { case "${*:5}" in 'shell dumpsys power') echo mWakefulness=Awake ;; 'shell dumpsys window | grep mCurrentFocus') echo 'focus com.madhead.tos.zh/mock' ;; *) printf capture ;; esac; }
                sleep() { :; }; ffmpeg() { : > "${!#}"; }
            '''
            for name, options, want in (('a', ['--defender', 'start-end'], ['--arena', '--named', 'start-end']), ('b', ['--arena'], ['--arena']), ('c', [], [])):
                done = run_spin_sh(tmp, [name, *options], phone, script=tools / 'spin.sh')
                asked = Path(tmp, 'status.args').read_text(encoding='utf-8').splitlines()
                self.assertEqual((done.returncode, asked[asked.index('--run') + 2:]), (0, want), done.stderr)
                self.assertNotIn('--defender', asked)


class Names(unittest.TestCase):
    BAD = ('x\ny', 'x\r', 'x\x1b[2J', 'a\x7f', '木\u2028x', '木\x85', 'unlisted\n', '洛基\u202e')

    def test_control_characters_are_refused_in_every_tool(self):
        for name in self.BAD:
            with self.assertRaisesRegex(dl.ListError, 'control characters', msg=repr(name)):
                dl.next_lines(None, name)
            with self.assertRaises(dl.ListError):
                dl.lookup(name)
            with self.assertRaises(ValueError):   # before any device access
                spin_one.named_defender(name)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(status.main([str(OUTLINE / 'b6w1.png'), '--defender', name]), 2, repr(name))
        for name in ('木法沙', '罪愆篡改 ‧ 洛基', 'unlisted', 'shape-strict'):
            dl.next_lines(None, name)

    def test_spin_sh_refuses_them_before_the_log_and_before_the_device(self):
        bash = shutil.which('bash')
        if not bash:
            self.skipTest('no bash')
        env = dict(os.environ, TOS_SERIAL='parser-test-serial')
        with tempfile.TemporaryDirectory() as tmp:
            for value in ('x\ny | forged', '木\u2028x', '木\x85', 'x\x1b[2J'):
                for args in (['--defender', value], [f'--defender={value}'], [f'--shocked-series={value},b,c,d']):
                    run = sp.run([bash, str(HERE / 'spin.sh'), tmp, 'try1', *args], stdout=sp.PIPE, stderr=sp.STDOUT, env=env, timeout=60)
                    self.assertIn('control character', run.stdout.decode('utf-8', 'replace'), args)
                    self.assertNotEqual(run.returncode, 0)
            self.assertEqual(os.listdir(tmp), [])

    def test_the_same_flag_with_another_value_is_a_clash(self):
        moon = dl.lookup('月讀')
        self.assertIn('--first-wave-no=d', moon['move']['flags'])
        self.assertEqual(dl.contradicts(moon, ('--first-wave-no=l',)), ['--first-wave-no=l'])
        self.assertEqual(dl.contradicts(moon, ('--first-wave-no=d', '--total-combos=7+')), [])
        self.assertEqual(dl.contradicts(dl.lookup('魯迪烏斯'), ('--first-wave-no=l',)), [])   # X in the entry names no colour


class OneSignal(unittest.TestCase):
    """Issue #30: one wave signal in STATUS and in the tools."""

    def test_no_tool_and_no_text_has_the_old_values(self):
        old = re.compile(r'\bwave=(\?|new|same|done|<n/total\|)')
        for path in [HERE / n for n in ('status.py', 'spin_one.py', 'spin.sh', 'turn.py', 'wave_change.py', 'defender_list.py', 'outline_play.py')] + sorted((HERE / 'help').glob('*')) + [HERE.parent / 'LESSONS.md', HERE.parent / 'SKILL.md']:
            self.assertIsNone(old.search(path.read_text(encoding='utf-8')), path.name)

    def test_every_line_has_the_signal_and_an_error_line_is_unsure(self):
        self.assertTrue(status.UNREADABLE.startswith('STATUS wave_changed=unsure hp=? '))
        self.assertIn("status='" + status.UNREADABLE, (HERE / 'spin.sh').read_text(encoding='utf-8'))
        for state in ('battle', 'dialog', 'other', '?'):
            self.assertTrue(status.line(status.UNKNOWN, state=state).startswith('STATUS wave_changed=unsure hp='), state)
        self.assertTrue(status.line(status.UNKNOWN, state='result').startswith('STATUS wave_changed=no hp='))

    def test_the_next_defender_check_of_turn_reads_the_signal_and_opens_nothing(self):
        """arena_next_wave used enemy.changed: `new` there is `yes` here, and every case that said `same` or nothing still goes on in no new case."""
        def frame(bars, art):
            out = plain()
            out[150:440] = art
            return out, [tuple(b) for b in bars]
        one = [(100, 440, 100)]
        cases = [(one, 20, one, 20), (one, 20, one, 200), (one, 20, [(100, 440, 60)], 200), (one, 20, [(150, 400, 100)], 20), (one, 20, [(150, 400, 50)], 20), (one, 20, [], 200),
                 ([(75, 130, 100), (200, 250, 100)], 20, [(75, 130, 100)], 20), ([(75, 130, 100), (200, 250, 100)], 20, [(75, 130, 100)], 200), ([(100, 440, 30)], 20, one, 20)]
        a = type('A', (), {})()
        a.stage, a.wave = dict(kind='arena', waves=[1, 2, 3]), 1
        data = dict(hp=(1, 1), dialog=[], warnings=[], transition=False, result=False)
        for before, art, after, art2 in cases:
            (f1, b1), (f2, b2) = frame(before, art), frame(after, art2)
            read = lambda f: b1 if (enemy.small_frame(f)[200, 200] == art).all() and f is f1 or f is f1 else b2   # noqa: E731
            stack = lambda f: [(x0, x1, p, None) for x0, x1, p in read(f)]   # noqa: E731  work order 126: the signal reads every bar; here each enemy has the one readable bar of the case
            with patch.object(enemy, 'hp_bars', side_effect=read), patch.object(enemy, 'hp_stack', side_effect=stack), patch.object(turn, 'arena_panel_unchanged', side_effect=lambda name, *_: name == 'party'):
                old = enemy.changed(f1, f2)
                fresh = all(p >= enemy.FRESH_PCT for _, _, p in b2)
                for banner in (False, True):
                    went_on = old == 'new' or (banner and old is None and fresh)
                    now = turn.arena_next_wave(a, f1, f2, data, (1, 1), banner) == 2
                    self.assertFalse(now and not went_on, (before, after, art2, banner, old))
                    if old == 'new':
                        self.assertTrue(now, (before, after, art2))

    def test_a_refilled_bar_in_the_arena_is_unsure(self):
        """Two equal defenders in a row (review 90): the damaged first one is replaced by a full one with the same picture."""
        fp = lambda pct: dict(bars=[[100, 440, pct]], art=np.full((14, 27, 3), 20).tolist(), counter=np.full((9, 48), 0).tolist())   # noqa: E731
        self.assertEqual(wc.judge(fp(40), fp(100)).text(), 'wave_changed=no bar_changed=yes sub_wave=ended')   # a stage: the second bar of the same enemy (work order 126: the HP-bar answer is on the line)
        self.assertEqual(wc.judge(fp(40), fp(100), arena=True).text(), 'wave_changed=unsure bar_changed=yes sub_wave=ended')
        self.assertEqual(wc.judge(fp(100), fp(100), arena=True).changed, 'no')   # the LIMIT: killed from a full bar, the frames are equal (said in the module text)
        self.assertIn('LIMIT', wc.__doc__)


@unittest.skipUnless(replay118.SHOTS, 'the recordings of the main folder are not here')
class Recorded(unittest.TestCase):
    def test_every_recorded_prompt_frame_is_open_and_the_frames_after_the_last_tap_are_not(self):
        rows = replay118.cases()
        self.assertGreater(len(rows), 170)
        for name, is_open in rows[::3]:
            self.assertEqual(selection_prompt.read(replay118.small(name)).state, 'open' if is_open else None, name)

    def test_the_tool_path_on_three_recorded_frames(self):
        for name in ('phone-heart/s5.png', 'relic9/G8/b/y2.png', 'sat-1212/relic/w4b2-ref.raw'):
            with contextlib.redirect_stderr(io.StringIO()):
                got = replay118.row(name)
            self.assertEqual(got['status'], 'special:selection_prompt', name)
            for column in ('spin', 'outline', 'turn'):
                self.assertIn('selection_prompt: ', got[column], (name, column))


if __name__ == '__main__':
    unittest.main()
