"""Work order 76: the judge model answers rune questions first, the user confirms later. No model call, no phone: a FAKE judge
(a runner function) stands in for pi, every store is a private temp folder."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import blocks
import judge
import judge_policy
import judge_store
import known_states as ks
import labelled
import learn
import pane_answer
import review_queue as q
import review_ui as ui
import state_examples
from rune_data import cells, digest

ORDINARY = q.ORDINARY
MODEL = 'anthropic/claude-opus-5-5'
REAL_SHEET = state_examples.live_sheet
EMULATOR = {'TOS_SERIAL': 'emulator-5554'}
FAKE = {'TOS_FAKE_SESSION': 'x1'}
PHONE = {'TOS_SERIAL': 'R58M12ABCDE'}
CLEAN = ('TOS_SERIAL', 'ANDROID_SERIAL', 'TOS_FAKE_SESSION', judge_store.RUN_ENV, judge_store.TURN_ENV, judge_store.MODE_ENV)


class Tty(io.StringIO):
    """A stdin that says it is a terminal (the user at the keyboard)."""

    def isatty(self):
        return True


def env(**extra):
    """Patch os.environ: the device variables removed, then EXTRA set."""
    base = {k: v for k, v in os.environ.items() if k not in CLEAN}
    return patch.dict(os.environ, {**base, **extra}, clear=True)


def silent(fn, *args, **kwargs):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        return fn(*args, **kwargs), err.getvalue()


def reply(base='fire', states=('normal',), handling=ORDINARY, confidence=0.93, reason='A plain rune.', unknown=False):
    if unknown:
        return json.dumps(dict(unknown=True, confidence=confidence, reason=reason))
    return json.dumps(dict(unknown=False, type=base, states=list(states), handling=handling, confidence=confidence, reason=reason))


class FakeJudge:
    """The runner that replaces pi. REPLIES: {(col, row): text or an Exception}; a cell without an entry gets DEFAULT."""

    def __init__(self, replies=None, default=None):
        self.replies, self.default, self.calls, self.prompts = replies or {}, default, [], []

    def __call__(self, model, system_file, prompt_file, images, thinking):
        prompt = Path(prompt_file).read_text(encoding='utf-8')
        self.prompts.append(prompt)
        m = re.search(r'column (\d), row (\d)', prompt)
        cell = (int(m[1]), int(m[2]))
        self.calls.append((model, cell, [Path(i).name for i in images]))
        for image in images:
            assert Path(image).is_file() and Path(image).stat().st_size > 100
        text = self.replies.get(cell, self.default)
        if isinstance(text, Exception):
            raise text
        return dict(text=text if text is not None else reply(), seconds=1.5, model_ms=900,
                    usage=dict(input=10, output=20, cache_read=0, cache_write=100, total=130, cost=0.05))


class Store(unittest.TestCase):
    """A private review folder with a 6 x 5 frame whose 30 cells all look different."""

    PNG = None
    # Work order 148: the cells of this synthetic frame are flat colours, no rune pictures, and the user of these tests has confirmed no clean rune. The mark guard
    # (mark_guard.py) refuses every provisional `normal` or `enhanced` answer on such a store (test_mark_guard.SyntheticStore pins that). The tests that build on this class
    # are about the policy, the store, the uses and the identity rule, so the guard is taken out for them. test_mark_guard.Board sets GUARD = True: the same gate path with
    # recorded rune pictures and the real guard.
    GUARD = False

    @classmethod
    def setUpClass(cls):
        board = np.zeros((2340, 1080, 3), np.uint8)
        cls.TILES = [t.copy() for t in cells(board)]
        for n, tile in enumerate(cells(board)):
            tile[:] = (23 + n, 200 - 3 * n, 10 + 4 * n)
        cls.TILES = [t.copy() for t in cells(board)]
        cls.PNG = cv2.imencode('.png', board)[1].tobytes()     # encoded once, copied into every test folder

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        # pane_answer.prepare keeps example crops in <temp folder>/ask-user-states-<hash of the review path> (live behaviour, unchanged): one folder per test
        # in the real temp folder. Here the temp folder is the test folder (work order 106, issue #74).
        gettemp = patch.object(tempfile, 'gettempdir', return_value=str(self.tmp))
        gettemp.start()
        self.addCleanup(gettemp.stop)
        if not self.GUARD:
            import mark_guard
            for guard in (patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: (True, '')),
                          patch.object(mark_guard, 'asked', lambda review, record, clean, edge=None: (True, '')),   # work order 155 round 2: the cell of the question (the ask flow)
                          patch.object(mark_guard, 'live', lambda cell, question, bottom=False, flagged=None, edge=None, **_: (True, ''))):   # round 2: the live part of the guard (rule b)
                guard.start()
                self.addCleanup(guard.stop)
        self.review = self.tmp / 'review'
        self.run = self.tmp / 'run'
        self.run.mkdir()
        self.tiles = self.TILES
        (self.run / 'ref.png').write_bytes(self.PNG)
        self.frame = self.run / 'ref.png'
        self.sheet = self.tmp / 'sheet.png'
        cv2.imwrite(str(self.sheet), np.full((40, 40, 3), 90, np.uint8))

        def quick_sheet(path, review=None, folder=None, exclude=()):     # the real contact sheet is built once, in one test
            import shutil
            shutil.copyfile(self.sheet, path)
            return path
        patcher = patch.object(state_examples, 'live_sheet', side_effect=quick_sheet)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.keys = {}

    def ask(self, col, row):
        _, keys = ask_user.ask(self.run, [f'{col},{row}'], review=self.review)
        self.keys[(col, row)] = keys[0]
        return keys[0]

    def user(self, col, row, base='fire', state='normal', handling=ORDINARY):
        key = self.keys.get((col, row)) or self.ask(col, row)
        q.human_label(self.review, key, dict(base=base, state=state if isinstance(state, list) else [state], handling=handling))
        return key

    def stamp(self, key):
        return judge_store.load(self.review)[key]['time']

    def judged(self, col, row, base='fire', states=('normal',), handling=ORDINARY, confidence=0.93, model='anthropic/claude-opus-5-5', status=None):
        key = self.keys.get((col, row)) or self.ask(col, row)
        record = judge_store.make_record(key, model, dict(base=base, states=list(states), handling=handling, confidence=confidence, reason='sample'))
        judge_store.put(self.review, record)
        if status:
            judge_store.set_status(self.review, key, status)
        return key

    def provisional(self, runner, col=0, row=0):
        key = self.keys.get((col, row)) or self.ask(col, row)
        result = judge.judge_key(self.review, key, 'anthropic/claude-opus-5-5', cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet)
        record = judge.store_provisional(self.review, key, result)
        return key, result, record


# ------------------------------------------------------------------------------------------------ policy
class Policy(unittest.TestCase):
    def test_device_class(self):
        self.assertEqual(judge_policy.device_class({}), 'phone')                               # nothing known: the strict class
        self.assertEqual(judge_policy.device_class({'TOS_FAKE_SESSION': '1'}), 'fake')
        self.assertEqual(judge_policy.device_class({'TOS_FAKE_SESSION': '0'}), 'phone')
        self.assertEqual(judge_policy.device_class({'TOS_SERIAL': 'emulator-5554'}), 'emulator')
        self.assertEqual(judge_policy.device_class({'ANDROID_SERIAL': 'emulator-5556'}), 'phone')          # only TOS_SERIAL (or the serial given) counts
        self.assertEqual(judge_policy.device_class({'TOS_SERIAL': 'R58M12ABCDE'}), 'phone')
        self.assertEqual(judge_policy.device_class({'TOS_SERIAL': '192.168.1.5:5555'}), 'phone')
        self.assertEqual(judge_policy.device_class({'TOS_SERIAL': 'emulator-5554x'}), 'phone')   # only the exact emulator serial
        self.assertEqual(judge_policy.device_class({'TOS_FAKE_SESSION': '1', 'TOS_SERIAL': 'R58M12ABCDE'}), 'fake')

    def test_the_shipped_policy_is_valid_and_pins_exactly_what_the_user_approved(self):
        policy = judge_policy.load()
        self.assertEqual(set(policy['classes']), {'fake', 'emulator', 'phone'})
        self.assertTrue(policy['classes']['fake']['use'] and policy['classes']['emulator']['use'])
        # Work order 79, user approval 2026-12-12: the judge on the real phone, state normal only, ask mode after:90, colour check against the reader.
        self.assertEqual(policy['classes'], {'fake': {'use': True, 'mode': 'first'}, 'emulator': {'use': True, 'mode': 'first'},
                                             'phone': {'use': True, 'states': ['normal'], 'mode': 'after:90', 'reader_colour': True}})
        self.assertEqual(set(policy['models']), {'anthropic/claude-opus-5-5', 'anthropic/claude-fable-5-2'})
        self.assertTrue(all(0.5 <= t <= 1 for t in policy['models'].values()))
        answer = dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.999, model=MODEL)
        self.assertEqual(judge_policy.decide(answer, policy, 'phone')[0], True)                       # a plain colour rune counts on the phone (the colour check follows in judge_store.decide)
        self.assertEqual(judge_policy.decide(dict(answer, states=['enhanced']), policy, 'phone')[0], False)
        self.assertEqual(judge_policy.decide(answer, policy, 'emulator')[0], True)
        self.assertEqual(judge_policy.decide(answer, policy, 'fake')[0], True)

    def test_decide(self):
        policy = judge_policy.load()
        t = policy['models'][MODEL]
        ok = dict(base='water', states=['enhanced'], handling=ORDINARY, confidence=t, model=MODEL)
        self.assertEqual(judge_policy.decide(ok, policy, 'emulator'), (True, ''))
        self.assertIn('below the threshold', judge_policy.decide(dict(ok, confidence=t - 0.01), policy, 'emulator')[1])
        self.assertFalse(judge_policy.decide(dict(ok, base='unknown'), policy, 'emulator')[0])          # no type
        self.assertTrue(judge_policy.decide(dict(ok, base='unknown', states=['hidden']), policy, 'emulator')[0])
        for bad in (None, True, 'x', float('nan')):
            self.assertFalse(judge_policy.decide(dict(ok, confidence=bad), policy, 'emulator')[0])
        self.assertFalse(judge_policy.decide(ok, policy, 'tablet')[0])                                  # a class that is not listed

    def policy_file(self, **change):
        data = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))
        for key, value in change.items():
            data[key] = value
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'policy.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def test_real_phone_switch_and_its_states(self):
        classes = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))['classes']
        classes['phone'] = dict(use=True, states=['normal'], reader_colour=True)
        policy = judge_policy.load(self.policy_file(classes=classes))
        normal = dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.99, model=MODEL)
        self.assertEqual(judge_policy.decide(normal, policy, 'phone'), (True, ''))
        verdict = judge_policy.decide(dict(normal, states=['enhanced']), policy, 'phone')
        self.assertFalse(verdict[0])
        self.assertIn('not in the list of states', verdict[1])
        self.assertFalse(judge_policy.decide(dict(normal, states=['normal', 'sticky']), policy, 'phone')[0])
        self.assertFalse(judge_policy.decide(dict(normal, states=['shield']), policy, 'phone')[0])   # the old name reads as blessed: not listed
        classes['phone'] = dict(use=True, reader_colour=True)
        with self.assertRaises(judge_policy.PolicyError):                  # the switch without the list of safe states is refused
            judge_policy.load(self.policy_file(classes=classes))
        classes['phone'] = dict(use=True, states=['normal'])
        with self.assertRaises(judge_policy.PolicyError):                  # work order 79: the switch without the colour check is refused
            judge_policy.load(self.policy_file(classes=classes))
        classes['phone'] = dict(use=False)
        self.assertFalse(judge_policy.decide(dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.99, model=MODEL),
                                             judge_policy.load(self.policy_file(classes=classes)), 'phone')[0])   # the commander can switch the phone off again

    def test_a_broken_policy_fails_closed(self):
        classes = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))['classes']
        for bad in (dict(models={}), dict(models={MODEL: 0}), dict(models={MODEL: 1.5}), dict(models={MODEL: 'x'}), dict(models={MODEL: True}), dict(models=[MODEL]),
                    dict(threshold=0.85), dict(version=2), dict(extra=1),
                    dict(classes={'fake': classes['fake']}), dict(classes=dict(classes, phone=dict(use='yes'))),
                    dict(classes=dict(classes, phone=dict(use=False, states=['nonsense']))), dict(classes=dict(classes, phone=dict(use=False, junk=1)))):
            with self.assertRaises(judge_policy.PolicyError, msg=str(bad)):
                judge_policy.load(self.policy_file(**bad))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        broken = Path(folder.name) / 'p.json'
        broken.write_text('{not json', encoding='utf-8')
        policy, klass, error = judge_policy.effective('emulator', broken)
        self.assertIsNone(policy)
        self.assertIn('cannot read', error)
        self.assertIsNone(judge_policy.effective('emulator', Path(folder.name) / 'absent.json')[0])


# ------------------------------------------------------------------------------------------------ the reply and the judge call
class Reply(unittest.TestCase):
    def test_a_good_reply(self):
        a = judge.parse_reply('```json\n' + reply('wood', ['enhanced'], confidence=0.8) + '\n```')
        self.assertEqual((a['unknown'], a['base'], a['states'], a['handling'], a['confidence']), (False, 'wood', ['enhanced'], ORDINARY, 0.8))

    def test_state_rules_of_work_order_50_apply(self):
        self.assertEqual(judge.parse_reply(reply('fire', ['normal', 'enhanced']))['states'], ['enhanced'])      # normal means no state
        hidden = judge.parse_reply(reply('fire', ['hidden'], handling='unknown'))
        self.assertEqual((hidden['base'], hidden['states'], hidden['unknown']), ('unknown', ['hidden'], False))   # hidden hides the type
        self.assertEqual(judge.parse_reply(reply('fire', ['shield']))['states'], ['blessed'])                    # the old name reads as blessed
        self.assertEqual(judge.parse_reply(reply('fire', ['normal'], handling='normal'))['handling'], ORDINARY)

    def test_unknown_in_every_form(self):
        self.assertTrue(judge.parse_reply(reply(unknown=True, confidence=0.4))['unknown'])
        self.assertTrue(judge.parse_reply(reply('unknown', ['normal']))['unknown'])      # type unknown without hidden is no answer

    def test_invalid_replies_are_refused(self):
        for text in ('no json here', '{"unknown": false}', '[1]', '{"unknown": "no", "confidence": 0.5}', reply(confidence=1.5), reply(confidence=-0.1),
                     json.dumps(dict(unknown=False, type='metal', states=['normal'], handling=ORDINARY, confidence=0.9)),
                     json.dumps(dict(unknown=False, type='fire', states=['made_up'], handling=ORDINARY, confidence=0.9)),
                     json.dumps(dict(unknown=False, type='fire', states=[], handling=ORDINARY, confidence=0.9)),
                     json.dumps(dict(unknown=False, type='fire', states=['new'], handling=ORDINARY, confidence=0.9)),
                     json.dumps(dict(unknown=False, type='fire', states=['normal'], handling='whatever', confidence=0.9)),
                     json.dumps(dict(unknown=False, type='fire', states=['normal'], handling=ORDINARY, confidence=True))):
            with self.assertRaises(judge.Invalid, msg=text):
                judge.parse_reply(text)

    def test_question_mode(self):
        a = judge.parse_reply(json.dumps(dict(unknown=False, answer='yes', confidence=0.7, reason='r')), ['yes', 'no'], True)
        self.assertEqual(a['answer'], 'yes')
        self.assertTrue(judge.parse_reply(json.dumps(dict(unknown=False, answer='unknown', confidence=0.2)), ['yes', 'no'], True)['unknown'])
        with self.assertRaises(judge.Invalid):
            judge.parse_reply(json.dumps(dict(unknown=False, answer='maybe', confidence=0.7)), ['yes', 'no'], True)
        with self.assertRaises(judge.Invalid):
            judge.parse_reply(reply(), [], True)       # a question needs an answer text


class JudgeCall(Store):
    def test_the_judge_gets_the_crop_the_board_the_sheet_the_hints_and_the_rules(self):
        runner = FakeJudge()
        key = self.ask(3, 1)
        result = judge.judge_key(self.review, key, 'm1', cache=self.tmp / 'c', runner=runner, enemy_skill='Dark runes cannot be matched.')
        self.assertEqual(result['status'], 'answer')
        model, cell, images = runner.calls[0]
        self.assertEqual((model, cell, images), ('m1', (3, 1), ['1-crop.png', '2-board.png', '3-sheet.png']))
        prompt = runner.prompts[0]
        for needle in ('column 3, row 1', 'Dark runes cannot be matched.', 'Enemy skill text', 'sticky (Sticky', 'blessed (Glass shield',
                       q.ORDINARY, 'do not touch'):
            self.assertIn(needle, prompt)
        self.assertNotIn('Enemy skill text', judge.build_prompt(q.item(self.review, key)))     # no skill text, no section
        self.assertIn('"unknown" is the right answer', judge.SYSTEM)
        self.assertIn('Never infer an answer from what would be convenient for the move', judge.SYSTEM)

    def test_the_cache_is_per_model_and_crop_and_a_repeat_costs_nothing(self):
        runner = FakeJudge()
        key = self.ask(0, 0)
        cache = self.tmp / 'c'
        first = judge.judge_key(self.review, key, 'm1', cache=cache, runner=runner, sheet_file=self.sheet)
        again = judge.judge_key(self.review, key, 'm1', cache=cache, runner=runner, sheet_file=self.sheet)
        self.assertEqual((first['cached'], again['cached'], len(runner.calls)), (False, True, 1))
        self.assertEqual(again['answer'], first['answer'])
        judge.judge_key(self.review, key, 'm2', cache=cache, runner=runner, sheet_file=self.sheet)            # another model: asked
        self.assertEqual(len(runner.calls), 2)
        judge.judge_key(self.review, key, 'm1', cache=cache, runner=runner, sheet_file=self.sheet, enemy_skill='x')   # another enemy skill: asked
        self.assertEqual(len(runner.calls), 3)
        other = self.ask(1, 0)
        judge.judge_key(self.review, other, 'm1', cache=cache, runner=runner, sheet_file=self.sheet)          # another crop: asked
        self.assertEqual(len(runner.calls), 4)

    def test_an_error_is_never_cached_and_an_invalid_reply_is_cached_but_can_be_retried(self):
        key = self.ask(0, 0)
        cache = self.tmp / 'c'
        boom = FakeJudge(default=RuntimeError('the judge call took longer than 240 s'))
        r = judge.judge_key(self.review, key, 'm1', cache=cache, runner=boom, sheet_file=self.sheet)
        self.assertEqual(r['status'], 'error')
        self.assertIn('240', r['error'])
        self.assertFalse(list(cache.rglob('*.json')))
        ok = FakeJudge()
        self.assertEqual(judge.judge_key(self.review, key, 'm1', cache=cache, runner=ok, sheet_file=self.sheet)['status'], 'answer')
        key2 = self.ask(1, 0)
        bad = FakeJudge(default='I think it is fire')
        r = judge.judge_key(self.review, key2, 'm1', cache=cache, runner=bad, sheet_file=self.sheet)
        self.assertEqual(r['status'], 'invalid')
        self.assertEqual(judge.judge_key(self.review, key2, 'm1', cache=cache, runner=bad, sheet_file=self.sheet)['cached'], True)
        self.assertEqual(len(bad.calls), 1)
        retried = judge.judge_key(self.review, key2, 'm1', cache=cache, runner=ok, sheet_file=self.sheet, retry_invalid=True)
        self.assertEqual((retried['status'], retried['cached']), ('answer', False))

    def test_the_sheet_never_shows_the_crop_that_is_judged(self):
        key = self.user(0, 0, 'fire', 'sticky', 'do not touch')
        meta = q.item(self.review, key)
        shown = state_examples.describe(self.review, self.tmp / 'ex')
        self.assertEqual(shown['sticky']['caption'], 'Local user example: sticky')
        hidden = state_examples.describe(self.review, self.tmp / 'ex2', exclude={meta['crop_hash']})
        self.assertNotEqual(hidden['sticky']['caption'], 'Local user example: sticky')
        # the archive example is excluded by its pixels too
        archive = state_examples.archive_pixels('sticky')
        self.assertNotEqual(state_examples.describe(self.review, self.tmp / 'ex3', exclude={meta['crop_hash'], archive})['sticky']['caption'], 'Saved example: sticky')
        # judge_crop asks for exactly that: a sheet without the judged crop
        judge.judge_key(self.review, key, 'm1', cache=self.tmp / 'c', runner=FakeJudge())
        self.assertEqual(state_examples.live_sheet.call_args.kwargs['exclude'], {meta['crop_hash']})
        # and the real contact sheet is a PNG with every type and state (built once here)
        real = REAL_SHEET(self.tmp / 'real-sheet.png', self.review, self.tmp / 'ex4', exclude={meta['crop_hash']})
        self.assertTrue(Path(real).read_bytes().startswith(b'\x89PNG'))
        self.assertGreater(cv2.imread(str(real)).shape[0], 500)

    def test_unknown_stores_nothing_and_a_free_text_question_is_never_stored(self):
        runner = FakeJudge(default=reply(unknown=True, confidence=0.3, reason='blurred'))
        key, result, record = self.provisional(runner)
        self.assertEqual((result['status'], record), ('unknown', None))
        self.assertEqual(judge_store.load(self.review), {})
        out = io.StringIO()
        self.assertEqual(judge.main(['ask', '--frame', str(self.frame), '--cell', '0,0', '--question', 'Frozen?', '--store', '--review', str(self.review)], out), 1)
        self.assertIn('advisory only', out.getvalue())
        self.assertEqual(judge_store.load(self.review), {})

    def test_the_ask_command_with_and_without_store(self):
        runner = FakeJudge({(2, 1): reply('wood', ['enhanced'], confidence=0.88)})
        out = io.StringIO()
        args = ['ask', '--frame', str(self.frame), '--cell', '2,1', '--model', 'm1', '--review', str(self.review), '--cache', str(self.tmp / 'c')]
        self.assertEqual(judge.main(args, out, runner=runner), 0)
        result = json.loads(out.getvalue())
        self.assertEqual((result['status'], result['answer']['base'], result['answer']['states']), ('answer', 'wood', ['enhanced']))
        self.assertFalse(self.review.exists())                 # without --store nothing is written to the review folder
        out = io.StringIO()
        self.assertEqual(judge.main(args + ['--store'], out, runner=runner), 0)
        stored = json.loads(out.getvalue())
        self.assertEqual((stored['stored'], stored['policy']['device_class'], stored['policy']['counts']), (True, 'phone', False))
        self.assertEqual([(r['base'], r['states']) for r in judge_store.pending(self.review)], [('wood', ['enhanced'])])
        self.assertEqual(len(runner.calls), 1)                  # the second call came from the cache (same crop, model, text)
        out = io.StringIO()
        self.assertEqual(judge.main(['ask', '--frame', str(self.frame), '--cell', '2,1', '--model', 'm1', '--review', str(self.review),
                                     '--cache', str(self.tmp / 'c'), '--question', 'Is it enhanced?', '--options', 'yes', 'no'], out,
                                    runner=FakeJudge(default=json.dumps(dict(unknown=False, answer='yes', confidence=0.8, reason='bright')))), 0)
        self.assertEqual(json.loads(out.getvalue())['answer']['answer'], 'yes')
        self.assertEqual(judge.main(['ask', '--frame', str(self.frame), '--cell', '9,9', '--review', str(self.review)], io.StringIO()), 1)

    def test_only_a_plain_rune_question_is_judged(self):
        _, keys = ask_user.ask(self.run, ['0,0'], question='Which colour is the rune?', review=self.review)
        runner = FakeJudge()
        r = judge.provisional_answer(self.review, keys[0], 'm1', runner=runner, cache=self.tmp / 'c')
        self.assertEqual(r['status'], 'skipped')
        self.assertEqual(runner.calls, [])


# ------------------------------------------------------------------------------------------------ the benchmark
class Benchmark(Store):
    def build(self):
        self.user(0, 0, 'fire', 'normal')
        self.user(1, 0, 'water', 'enhanced')
        self.user(2, 0, 'wood', 'sticky', 'do not touch')
        self.user(3, 0, 'light', 'normal')
        self.user(4, 0, 'dark', ['enhanced'], 'unknown')

    def run_it(self, runner, **kw):
        return judge.run_benchmark(self.review, ['m1'], cache=self.tmp / 'c', runner=runner, workers=1, log=lambda t: None, **kw)

    def test_rows_scores_and_the_report_with_a_fake_judge(self):
        self.build()
        runner = FakeJudge({(0, 0): reply('fire', ['normal'], confidence=0.95),                  # right
                            (1, 0): reply('water', ['normal'], confidence=0.9),                  # type right, state wrong, confident
                            (2, 0): reply(unknown=True, confidence=0.3, reason='blurred'),       # unknown
                            (3, 0): reply('heart', ['normal'], confidence=0.6),                  # wrong, unsure
                            (4, 0): reply('dark', ['enhanced'], confidence=0.85)})               # right
        results, skipped = self.run_it(runner)
        self.assertEqual(skipped, [])
        rows = results['m1']
        self.assertEqual([r['score']['both_ok'] for r in rows], [True, False, False, False, True])
        s = judge.summarise(rows)
        self.assertEqual((s['n'], s['answered'], s['unknown'], s['type_ok'], s['state_ok'], s['both_ok']), (5, 4, 1, 3, 3, 2))
        self.assertEqual(s['by_state']['normal'], dict(n=2, answered=2, type_ok=1, state_ok=2, both_ok=1, unknown=0))
        self.assertEqual(s['by_state']['sticky']['unknown'], 1)
        wrong = s['confidently_wrong']
        self.assertEqual([(w['truth'], w['judge'], w['confidence']) for w in wrong], [('water:enhanced', 'water:normal', 0.9)])
        self.assertTrue(Path(wrong[0]['crop']).is_file())
        grid = {g['threshold']: g for g in s['thresholds']}
        self.assertEqual((grid[0.5]['answered'], grid[0.5]['wrong']), (4, 2))
        self.assertEqual((grid[0.9]['answered'], grid[0.9]['correct'], grid[0.9]['wrong']), (2, 1, 1))
        self.assertEqual((grid[0.95]['answered'], grid[0.95]['wrong']), (1, 0))
        self.assertEqual(s['tokens']['output'], 5 * 20)
        self.assertAlmostEqual(s['cost'], 0.25)
        self.assertEqual(judge.recommend({'m1': s})['m1']['threshold'], 0.95)
        out = self.tmp / 'out'
        judge.save_results(out, results, skipped)
        text = judge.markdown(judge.load_results(out), skipped)
        for needle in ('| m1 |', 'By state', 'Confidently WRONG', 'water:enhanced', 'lowest threshold with no wrong answer'):
            self.assertIn(needle, text)
        self.assertEqual(json.loads((out / 'skipped.json').read_text(encoding='utf-8')), [])

    def test_a_second_run_costs_nothing_and_a_failed_call_is_asked_again(self):
        self.build()
        runner = FakeJudge({(1, 0): RuntimeError('rate limit')})
        results, _ = self.run_it(runner)
        self.assertEqual(len(runner.calls), 5)
        self.assertEqual(judge.summarise(results['m1'])['errors'], 1)
        runner2 = FakeJudge()
        results, _ = self.run_it(runner2)
        self.assertEqual(len(runner2.calls), 1)                 # only the failed one
        self.assertEqual(judge.summarise(results['m1'])['errors'], 0)
        runner3 = FakeJudge()
        self.run_it(runner3)
        self.assertEqual(runner3.calls, [])

    def test_held_quarantined_changed_and_incomplete_rows_are_skipped(self):
        self.build()
        held = self.keys[(0, 0)]
        quarantined = self.keys[(1, 0)]
        row = q.sheet(self.review)[held]
        hold = self.tmp / 'hold.json'
        hold.write_text(json.dumps(dict(items={held: dict(answer_time=row['time'], reason='test')})), encoding='utf-8')
        (self.review / 'labels-quarantine.csv').write_text(quarantined + ',x,user\n', encoding='utf-8')
        decision = ask_user.ask(self.run, ['5,4'], question='A decision?', review=self.review)[1][0]
        q.human_label(self.review, decision, dict(answer='yes', question_version=q.prompt_version('A decision?'), remarks=''))
        with patch.object(ks, 'HOLD_FILE', hold), patch.object(learn, 'HOLD_FILE', hold):
            skipped = []
            items = judge.benchmark_items(self.review, skipped)
        reasons = dict(skipped)
        self.assertIn('held', reasons[held])
        self.assertEqual(reasons[quarantined], 'quarantined')
        self.assertEqual(sorted(i['key'] for i in items), sorted(self.keys[c] for c in ((2, 0), (3, 0), (4, 0))))
        self.assertNotIn(decision, [i['key'] for i in items] + [k for k, _ in skipped])       # a decision answer is no rune answer
        frame = cv2.imread(str(self.frame))
        frame[0:10, 0:10] = 7
        cv2.imwrite(str(self.frame), frame)                                                      # the source frame changed
        skipped = []
        self.assertEqual(judge.benchmark_items(self.review, skipped), [])
        self.assertTrue(all('source frame changed' in why or why == 'quarantined' or 'held' in why for _, why in skipped), skipped)

    def test_truth_states_read_the_free_text_the_user_typed_as_sticky(self):
        self.assertEqual(judge.truth_states('normal'), (['normal'], []))
        self.assertEqual(judge.truth_states('enhanced;disaster_mark'), (['enhanced', 'disaster_mark'], []))
        states, notes = judge.truth_states('same as sticky')
        self.assertEqual((states, len(notes)), (['sticky'], 1))
        self.assertEqual(judge.truth_states('sticky. when drag touched, it will stop')[0], ['sticky'])
        self.assertEqual(judge.truth_states('shield')[0], ['blessed'])
        self.assertEqual(judge.truth_states('briar;weird thing')[0], ['briar', 'other:weird thing'])

    def test_duplicate_crops_are_counted_once_in_tokens_and_cost(self):
        self.build()
        runner = FakeJudge()
        results, _ = self.run_it(runner)
        rows = results['m1']
        twin = dict(rows[0], item=dict(rows[0]['item'], key='f' * 64))     # the same pixels, another item
        s = judge.summarise(rows + [twin])
        self.assertEqual((s['n'], s['cost']), (6, 0.25))


# ------------------------------------------------------------------------------------------------ the provisional store
class StoreBasics(Store):
    def test_a_provisional_answer_is_never_in_the_label_sheet_nor_in_learning(self):
        key = self.judged(0, 0, 'fire', ['normal'])
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')          # the item exists, nobody answered
        self.assertFalse((self.review / 'labels.csv').read_text(encoding='utf-8').count('judge'))
        self.assertEqual(list(learn.user_answers(self.review)), [])
        self.assertEqual(learn.find_conflicts(self.review)[0], set())
        self.assertFalse(labelled.persist(self.review, q.sheet(self.review)[key], self.tmp / 'labelled'))
        self.assertFalse((self.tmp / 'labelled').exists())
        self.assertEqual(state_examples.describe(self.review)['normal']['caption'] == 'Local user example: normal', False)
        self.assertEqual(ks.KnownStates(self.review).exemplars('normal'), [])
        with env(**EMULATOR):
            rules = ks.KnownStates(self.review)
            self.assertEqual(rules.exemplars('normal'), [])
            self.assertEqual(rules.exemplars_with_base('enhanced'), [])
        raw = json.loads((self.review / judge_store.STORE).read_text(encoding='utf-8').splitlines()[0])
        self.assertEqual(raw['who'], 'judge:anthropic/claude-opus-5-5')
        self.assertEqual(raw['status'], 'provisional')

    def test_pending_lists_it_for_the_user_until_the_user_answers(self):
        a = self.judged(0, 0)
        b = self.judged(1, 0, 'water', ['enhanced'])
        self.judged(2, 0, status='wrong')
        self.assertEqual([r['key'] for r in judge_store.pending(self.review)], [a, b])
        self.user(0, 0, 'fire', 'normal')
        self.assertEqual([r['key'] for r in judge_store.pending(self.review)], [b])
        d = judge_store.describe(self.review, judge_store.load(self.review)[b])
        self.assertEqual((d['col'], d['row'], d['label'], d['uses']), (1, 0, 'water:enhanced', 0))
        self.assertTrue(Path(d['crop']).is_file())

    def test_a_record_is_validated(self):
        key = self.ask(0, 0)
        good = judge_store.make_record(key, 'm1', dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.9, reason='r'))
        for change in (dict(status='done'), dict(who='user'), dict(confidence=2), dict(time='2026-12-12T10:00:00'), dict(states=['normal', 'enhanced']),
                       dict(base='metal'), dict(handling='x')):
            with self.assertRaises(ValueError, msg=str(change)):
                judge_store.put(self.review, dict(good, **change))
        with self.assertRaises(ValueError):
            judge_store.make_record(key, 'm1', dict(base='fire', states=['normal'], handling=ORDINARY, confidence=True))
        _, keys = ask_user.ask(self.run, ['1,0'], question='free text', review=self.review)
        with self.assertRaises(ValueError):                         # a free-text question has no provisional answer
            judge_store.put(self.review, dict(good, key=keys[0]))
        (self.review / judge_store.STORE).write_text('not json\n' + json.dumps(dict(good, confidence=9)) + '\n', encoding='utf-8')
        skipped = []
        self.assertEqual(judge_store.load(self.review, skipped), {})
        self.assertEqual(len(skipped), 2)

    def test_the_mode_text(self):
        self.assertEqual(judge_store.parse_mode(None), ('off', 0))
        self.assertEqual(judge_store.parse_mode('first'), ('first', 0))
        self.assertEqual(judge_store.parse_mode('after:45'), ('after', 45.0))
        for bad in ('after:0', 'after:x', 'always', 'after:99999'):
            with self.assertRaises(judge_store.StoreError):
                judge_store.parse_mode(bad)


# ------------------------------------------------------------------------------------------------ what it may open
class OpensDoors(Store):
    def rule(self, base='fire', state='normal', **environment):
        with env(**environment):
            rules, err = silent(ks.KnownStates, self.review, context=dict(run='RUN-7', turn='turn-3'))
            return rules, rules.lookup(base, state)

    def test_emulator_and_fake_count_at_or_above_the_threshold_like_a_user_answer(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=judge_policy.load()['models'][MODEL])
        for environment in (EMULATOR, FAKE):
            rules, rule = self.rule(**environment)
            self.assertEqual((rule.token, rule.handling), ('f', ORDINARY), environment)
            png = cv2.imencode('.png', self.tiles[0])[1].tobytes()
            self.assertEqual(rules.covered(png), (True, ''))
            self.assertEqual(rules.lookup_crop(png, disguise_ruled_out=True).token, 'f')
        self.assertEqual(self.rule('fire', 'enhanced', **EMULATOR)[1].token, None)          # a state nobody answered

    def test_a_real_phone_waits_for_the_user_for_every_state_but_normal_and_for_a_cell_without_a_colour(self):
        """(Work order 79: normal counts on the phone when the reader sees the same colour; see test_judge_79.PhonePolicy. Here the tiles are dull
        gradients: the reader names another colour than the judge, so a normal answer does not count; an enhanced answer never does.)"""
        self.judged(0, 0, 'fire', ['normal'], confidence=0.999)
        self.judged(1, 0, 'water', ['enhanced'], confidence=0.999)
        for environment in (PHONE, {}):
            rules, rule = self.rule(**environment)
            self.assertIsNone(rule.token, environment)
            self.assertIn('no user answer', rule.reason)
            self.assertEqual(rules.covered(cv2.imencode('.png', self.tiles[0])[1].tobytes())[0], False)
            self.assertEqual(rules.covered(cv2.imencode('.png', self.tiles[1])[1].tobytes())[0], False)
        self.assertEqual(judge_store.uses(self.review), [])                                 # nothing was used, nothing is logged

    def test_below_the_threshold_unknown_or_unsettled_never_counts(self):
        self.judged(0, 0, 'fire', ['normal'], confidence=judge_policy.load()['models'][MODEL] - 0.01)
        self.assertIsNone(self.rule(**EMULATOR)[1].token)
        self.judged(1, 0, 'water', ['normal'], status='wrong')
        self.judged(2, 0, 'wood', ['normal'], status='confirmed')       # confirmed means the user's own answer exists; the record alone opens nothing
        self.judged(3, 0, 'unknown', ['normal'], confidence=0.99)         # no type
        for base in ('water', 'wood', 'unknown'):
            self.assertIsNone(self.rule(base, 'normal', **EMULATOR)[1].token, base)

    def test_a_user_answer_for_the_same_cell_always_wins(self):
        self.judged(0, 0, 'fire', ['normal'])
        key = self.keys[(0, 0)]
        self.user(0, 0, 'water', 'normal')                               # the user says water
        rules, rule = self.rule('fire', 'normal', **EMULATOR)
        self.assertIsNone(rule.token)
        self.assertEqual(self.rule('water', 'normal', **EMULATOR)[1].token, 'w')
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'wrong')      # and the judge answer is marked wrong

    def test_a_held_user_answer_blocks_the_cell_for_the_judge_too(self):
        key = self.user(0, 0, 'water', 'normal')
        row = q.sheet(self.review)[key]
        hold = self.tmp / 'hold.json'
        hold.write_text(json.dumps(dict(items={key: dict(answer_time=row['time'], reason='test')})), encoding='utf-8')
        # the judge answers the SAME cell later (an old record); the held user answer must keep the cell closed
        record = judge_store.make_record(key, 'm1', dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.99, reason='r'))
        judge_store._locked(self.review, lambda rows: rows.__setitem__(key, record))   # an old record (put() refuses an item that the user answered)
        with patch.object(ks, 'HOLD_FILE', hold), patch.object(learn, 'HOLD_FILE', hold), env(**EMULATOR):
            rules, _ = silent(ks.KnownStates, self.review)
            self.assertIsNone(rules.lookup('fire', 'normal').token)
            self.assertIsNone(rules.lookup('water', 'normal').token)

    def test_a_provisional_answer_can_open_a_kind_but_never_teaches_it(self):
        self.judged(0, 0, 'water', ['sticky'], 'do not touch')
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review)
            handling, why = rules.kind_handling('sticky')
            self.assertEqual((handling, why), ('do not touch', ''))
            self.assertEqual(rules.exemplars('sticky'), [])             # never an exemplar
        self.assertEqual(ks.KnownStates(self.review).kind_handling('sticky')[0], None)   # the real phone: no rule

    def test_every_use_prints_one_line_and_is_logged_with_the_run_and_the_turn(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.91)
        notes = []
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review, context=dict(run='RUN-7', turn='turn-3'), notify=notes.append)
            _, err = silent(rules.lookup, 'fire', 'normal')
            _, again = silent(rules.lookup, 'fire', 'normal')
        lines = [x for x in err.splitlines() if 'PROVISIONAL' in x]
        self.assertEqual(len(lines), 1, err)
        self.assertIn(key[:12], lines[0])
        self.assertIn('anthropic/claude-opus-5-5', lines[0])
        self.assertIn('confidence 0.91', lines[0])
        self.assertIn('NOT confirmed by the user', lines[0])
        self.assertIn('emulator', lines[0])
        self.assertEqual(again, '')                                      # once per answer and use
        self.assertEqual(notes, lines)
        self.assertEqual(rules.provisional_notes, lines)
        logged = judge_store.uses(self.review, key)
        self.assertEqual(len(logged), 1)
        self.assertEqual((logged[0]['run'], logged[0]['turn'], logged[0]['device_class'], logged[0]['answer']), ('RUN-7', 'turn-3', 'emulator', 'fire:normal'))

    def test_a_broken_policy_file_opens_nothing(self):
        self.judged(0, 0, 'fire', ['normal'])
        broken = self.tmp / 'broken.json'
        broken.write_text('nope', encoding='utf-8')
        usable, klass = judge_store.current(self.review, {'TOS_SERIAL': 'emulator-5554'}, broken)
        self.assertEqual((usable, klass), ([], 'emulator'))


# ------------------------------------------------------------------------------------------------ the board answers of turn.py
class BoardAnswers(Store):
    def board_answers(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'))
        import board_answers
        return board_answers

    def test_a_provisional_answer_counts_for_the_unchanged_board_only_where_the_policy_allows(self):
        ba = self.board_answers()
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.97)
        board = [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]
        similar = lambda live, saved, bottom=False: bool(np.abs(live.astype(int) - saved.astype(int)).max() < 8)
        with env(**PHONE):
            self.assertEqual(ba.recent(self.review, board=board, similar=similar), [])
        with env(**EMULATOR):
            found, err = silent(ba.recent, self.review, board=board, similar=similar)
            self.assertEqual([(a['col'], a['row'], a['colour'], a['state']) for a in found], [(0, 0, 'Fire', 'normal')])
            self.assertEqual(found[0]['provisional']['key'], key)
            said, err = silent(ba.match, found, board[0], 0, 0, 'Fire', similar)
            self.assertIn('PROVISIONAL judge answer', said[0])
            self.assertIn('not confirmed by the user', said[0])
            self.assertEqual(said[1], 'Fire')
            self.assertEqual(err.count('PROVISIONAL judge answer used'), 1)
        self.assertEqual(len(judge_store.uses(self.review, key)), 1)

    def test_a_user_answer_for_the_cell_replaces_the_judge_answer_there_too(self):
        ba = self.board_answers()
        self.judged(0, 0, 'fire', ['normal'], confidence=0.97)
        self.user(0, 0, 'water', 'normal')
        board = [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]
        similar = lambda live, saved, bottom=False: True
        with env(**EMULATOR):
            found, _ = silent(ba.recent, self.review, board=board, similar=similar)
        self.assertEqual([(a['colour'], a.get('provisional')) for a in found], [('Water', None)])


# ------------------------------------------------------------------------------------------------ the user's verdict
class Verdicts(Store):
    def use(self, run='RUN-1', turn='turn-9'):
        with env(**EMULATOR):
            rules, _ = silent(ks.KnownStates, self.review, context=dict(run=run, turn=turn))
            silent(rules.lookup, 'fire', 'normal')

    def test_correct_becomes_a_user_answer_and_trains_through_the_normal_path(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        with patch.object(learn, 'learn', return_value=dict(imported=[], refused={}, conflicts=[], fits=[], seconds=0.1)) as trained, \
                patch.object(learn, 'summary', return_value='ok'):
            out = pane_answer.confirm(key, 'correct', self.review, self.tmp / 'datasets', True, self.stamp(key), 'pane')
        self.assertEqual(out['status'], 'stored')
        row = q.sheet(self.review)[key]
        self.assertEqual((row['who'], row['source'], row['label'], row['handling']), ('user', 'user', 'fire:normal', ORDINARY))
        self.assertIn('confirmed by the user in the pane', row['remarks'])
        trained.assert_called_once()
        self.assertEqual(trained.call_args.args[:2], (self.review, key))
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'confirmed')
        self.assertEqual([k for k, _, _ in learn.user_answers(self.review)], [key])      # now it is training data
        self.assertEqual(judge_store.pending(self.review), [])
        with self.assertRaises(ValueError):
            pane_answer.confirm(key, 'correct', self.review, self.tmp / 'datasets', False, '2026-01-01T00:00:00+00:00', 'pane')      # nothing open any more

    def test_wrong_stops_it_at_once_and_lists_the_moves_that_used_it(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        self.use('RUN-1', 'turn-9')
        self.use('RUN-2', 'turn-1')
        out = pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'datasets', False, self.stamp(key))
        self.assertEqual(out['status'], 'wrong')
        self.assertEqual({(f['run'], f['turn']) for f in out['flagged']}, {('RUN-1', 'turn-9'), ('RUN-2', 'turn-1')})
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'wrong')
        flagged = judge_store.flagged(self.review)
        self.assertEqual(len(flagged), 2)
        self.assertEqual((flagged[0]['key'], flagged[0]['judge_answer'], flagged[0]['device_class']), (key, 'fire:normal', 'emulator'))
        with env(**EMULATOR):
            self.assertIsNone(silent(ks.KnownStates, self.review)[0].lookup('fire', 'normal').token)       # it stopped counting
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')                      # and no answer was invented
        listed, _ = silent(judge.main, ['flagged', '--review', str(self.review)], io.StringIO())
        self.assertEqual(listed, 0)

    def test_a_user_answer_given_directly_settles_the_judge_answer(self):
        same = self.judged(0, 0, 'fire', ['normal'])
        diff = self.judged(1, 0, 'water', ['normal'])
        self.use()
        self.user(0, 0, 'fire', 'normal')
        self.assertEqual(judge_store.load(self.review)[same]['status'], 'confirmed')
        self.user(1, 0, 'heart', 'normal')
        self.assertEqual(judge_store.load(self.review)[diff]['status'], 'wrong')
        self.assertEqual(judge_store.flagged(self.review), [])                         # the wrong one was never used: nothing to list
        key = self.judged(2, 0, 'dark', ['normal'])
        with env(**EMULATOR):
            rules, _ = silent(ks.KnownStates, self.review, context=dict(run='R', turn='T'))
            silent(rules.lookup, 'dark', 'normal')
        self.user(2, 0, 'dark', 'enhanced')                                             # same type, other state: wrong
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'wrong')
        self.assertEqual([f['key'] for f in judge_store.flagged(self.review)], [key])

    def test_skip_changes_nothing_and_the_terminal_flow_settles_each_answer(self):
        a = self.judged(0, 0, 'fire', ['normal'])
        b = self.judged(1, 0, 'water', ['normal'])
        c = self.judged(2, 0, 'wood', ['normal'])
        d = self.judged(3, 0, 'dark', ['normal'])
        self.assertEqual(pane_answer.confirm(d, 'skip', self.review, self.tmp / 'datasets', False)['status'], 'skipped')
        self.assertEqual(judge_store.load(self.review)[d]['status'], 'provisional')
        # the user: a correct, b wrong then answers light / normal, c skip, d quit
        typed = Tty('c\nw\n4\n1\n1\ns\nq\n')
        out = io.StringIO()
        with patch.object(learn, 'learn', return_value=dict(imported=[], refused={}, conflicts=[], fits=[], seconds=0.1)), patch.object(learn, 'summary', return_value=''):
            code = ask_user.main(['confirm', '--review', str(self.review), '--datasets', str(self.tmp / 'datasets'), '--plain', '--cols', '8'], out=out, stdin=typed)
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn('4 provisional judge answer(s)', text)
        self.assertIn('Done: 1 correct, 1 wrong, 1 skipped.', text)
        self.assertIn('judge anthropic/claude-opus-5-5 says: type fire; states normal', text)
        rows = q.sheet(self.review)
        self.assertEqual((rows[a]['who'], rows[a]['label']), ('user', 'fire:normal'))
        self.assertEqual((rows[b]['who'], rows[b]['base'], rows[b]['state'], rows[b]['handling']), ('user', 'light', 'normal', ORDINARY))
        self.assertEqual([judge_store.load(self.review)[k]['status'] for k in (a, b, c, d)], ['confirmed', 'wrong', 'provisional', 'provisional'])

    def test_confirm_cli_list_and_flags(self):
        key = self.judged(0, 0, 'fire', ['normal'])
        out = io.StringIO()
        self.assertEqual(ask_user.main(['confirm', '--list', '--review', str(self.review)], out=out), 0)
        listed = json.loads(out.getvalue())
        self.assertEqual([(i['key'], i['base'], i['confidence']) for i in listed['items']], [(key, 'fire', 0.93)])
        out = io.StringIO()
        self.assertEqual(ask_user.main(['confirm', '--key', key], out=out), 1)                       # --key needs --verdict
        out = io.StringIO()
        base = ['confirm', '--key', key, '--review', str(self.review), '--datasets', str(self.tmp / 'd'), '--no-learn']
        # no command line turns a judge answer into the user's answer: there is no --verdict correct, and wrong needs the stamp the user saw
        self.assertEqual(ask_user.main(base + ['--verdict', 'correct', '--stamp', self.stamp(key)], out=out), 1)
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')
        self.assertEqual(ask_user.main(base + ['--verdict', 'wrong'], out=io.StringIO()), 1)
        self.assertEqual(ask_user.main(base + ['--verdict', 'wrong', '--stamp', '2026-01-01T00:00:00+00:00'], out=io.StringIO()), 1)
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')
        out = io.StringIO()
        code = ask_user.main(base + ['--verdict', 'wrong', '--stamp', self.stamp(key), '--base', 'light', '--states', 'enhanced', '--handling', ORDINARY], out=out)
        result = json.loads(out.getvalue())
        self.assertEqual((code, result['status']), (0, 'wrong'))
        self.assertEqual(q.sheet(self.review)[key]['label'], 'light:enhanced')
        empty = io.StringIO()
        ask_user.main(['confirm', '--review', str(self.review)], out=empty, stdin=io.StringIO(''))
        self.assertIn('No provisional judge answers wait for you.', empty.getvalue())


# ------------------------------------------------------------------------------------------------ ask_user.py and the modes
class Clock:
    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds):
        self.now += seconds

    def monotonic(self):
        return self.now


class Modes(Store):
    def finish(self, mode, judge_fn, timeout=100.0, answer_at=None):
        """ask_user.finish with a virtual clock. ANSWER_AT: seconds after which the user answers."""
        summary, keys = ask_user.ask(self.run, ['0,0'], review=self.review)
        clock = Clock()
        real = ask_user.wait_for_answers

        def virtual(review, ks_, timeout_=ask_user.DEFAULT_TIMEOUT, poll=ask_user.DEFAULT_POLL, **_):
            def sleep(s):
                clock.sleep(s)
                if answer_at is not None and clock.now >= answer_at and not q.sheet(review)[keys[0]].get('who'):
                    q.human_label(review, keys[0], dict(base='water', state=['normal'], handling=ORDINARY))
            return real(review, ks_, timeout_, poll, sleep=sleep, clock=clock.monotonic)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), patch.object(ask_user, 'wait_for_answers', virtual):
            code = ask_user.finish(self.review, summary, keys, timeout, 2.0, out, mode, judge_fn)
        return code, (json.loads(out.getvalue()) if out.getvalue() else None), clock.now, keys[0]

    def judge_fn(self, calls, answer=True):
        def run():
            calls.append(1)
            if not answer:
                return None
            return [dict(id='x', provisional=True, base='fire', states=['normal'], handling=ORDINARY, confidence=0.9, reason='r', who='judge:m',
                         policy=dict(device_class='phone', counts=False, reason='no'))]
        return run

    def test_off_waits_for_the_user_and_never_asks_the_judge(self):
        calls = []
        code, result, now, _ = self.finish(('off', 0), self.judge_fn(calls), timeout=20)
        self.assertEqual((code, result['status'], calls), (2, 'timeout', []))
        self.assertGreaterEqual(now, 20)

    def test_first_asks_the_judge_at_once(self):
        calls = []
        code, result, now, _ = self.finish(('first', 0), self.judge_fn(calls))
        self.assertEqual((code, result['status'], len(calls), now), (3, 'provisional', 1, 0.0))
        self.assertIn('NOT a user answer', result['note'])
        self.assertTrue(result['answers'][0]['provisional'])

    def test_first_with_a_judge_unknown_goes_on_waiting_as_today(self):
        calls = []
        code, result, now, _ = self.finish(('first', 0), self.judge_fn(calls, answer=False), timeout=30)
        self.assertEqual((code, result['status'], len(calls)), (2, 'timeout', 1))
        self.assertGreaterEqual(now, 30)

    def test_after_n_falls_back_to_the_judge_when_nobody_answers(self):
        calls = []
        code, result, now, _ = self.finish(('after', 40), self.judge_fn(calls), timeout=900)
        self.assertEqual((code, result['status'], len(calls)), (3, 'provisional', 1))
        self.assertTrue(40 <= now < 45, now)                           # the judge came after N seconds, not after the timeout

    def test_after_n_does_not_ask_the_judge_when_the_user_answers_in_time(self):
        calls = []
        code, result, now, key = self.finish(('after', 40), self.judge_fn(calls), timeout=900, answer_at=10)
        self.assertEqual((code, result['status'], calls), (0, 'answered', []))
        self.assertEqual(result['answers'][0]['who'], 'user')
        self.assertEqual(q.sheet(self.review)[key]['who'], 'user')

    def test_after_n_with_a_judge_unknown_keeps_waiting_for_the_rest_of_the_timeout(self):
        calls = []
        code, result, now, _ = self.finish(('after', 40), self.judge_fn(calls, answer=False), timeout=100)
        self.assertEqual((code, result['status'], len(calls)), (2, 'timeout', 1))
        self.assertTrue(100 <= now < 106, now)                         # N + the rest = the original timeout
        calls = []
        code, result, now, _ = self.finish(('after', 40), self.judge_fn(calls, answer=False), timeout=100, answer_at=70)
        self.assertEqual((code, result['status']), (0, 'answered'))     # the user answers after the judge had said unknown

    def test_after_n_longer_than_the_timeout_times_out_without_the_judge_when_it_cannot_answer(self):
        calls = []
        code, result, now, _ = self.finish(('after', 500), self.judge_fn(calls, answer=False), timeout=30)
        self.assertEqual((code, result['status']), (2, 'timeout'))
        self.assertEqual(calls, [])                      # work order 79 round 2 (L4): the judge is never asked before the full N seconds have passed
        self.assertEqual(now, 30)

    def run_cli(self, *args, runner=None, **environment):
        out, err = io.StringIO(), io.StringIO()
        with env(**environment), contextlib.redirect_stderr(err):
            code = ask_user.main([str(self.run), '0,0', '--wait', '--timeout', '1', '--poll', '0.2', '--review', str(self.review), *args], out=out, judge_runner=runner)
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_the_command_line_with_the_environment_variable(self):
        runner = FakeJudge()
        with patch.object(judge, 'DEFAULT_MODEL', 'm-env'), patch.object(judge, 'default_cache', lambda review: self.tmp / 'cache'):
            code, result, err = self.run_cli(runner=runner, **{'ASK_USER_JUDGE': 'first'})
        # a real phone (no device set): the answer is stored for the user to confirm, but it does not count, so the wait goes on with the user
        self.assertEqual((code, result['status']), (2, 'timeout'), err)
        self.assertIn('does not count on this device (phone', err)
        self.assertEqual([(r['base'], r['model']) for r in judge_store.pending(self.review)], [('fire', 'm-env')])
        self.assertEqual(list(learn.user_answers(self.review)), [])
        code, result, err = self.run_cli(runner=runner)                                # off: nobody answers, as today
        self.assertEqual((code, result['status']), (2, 'timeout'))
        code, result, err = self.run_cli(runner=runner, **{'ASK_USER_JUDGE': 'banana'})
        self.assertEqual((code, result['status']), (2, 'timeout'))
        self.assertIn('The judge stays off', err)

    def test_a_decision_a_card_and_a_text_question_are_never_judged_by_the_command_line(self):
        runner = FakeJudge()
        out, err = io.StringIO(), io.StringIO()
        with env(**{'ASK_USER_JUDGE': 'first'}), contextlib.redirect_stderr(err):
            code = ask_user.main([str(self.run), '0,0', '--question', 'Which colour?', '--wait', '--timeout', '1', '--poll', '0.2', '--review', str(self.review)], out=out, judge_runner=runner)
        self.assertEqual((code, json.loads(out.getvalue())['status'], runner.calls), (2, 'timeout', []))


# ------------------------------------------------------------------------------------------------ pictures and the review page
class Pictures(Store):
    def test_the_block_renderer_works_in_a_terminal(self):
        png = self.tmp / 'p.png'
        pic = np.zeros((40, 40, 3), np.uint8)
        pic[:20] = (0, 0, 255)            # the upper half red (BGR), the lower half blue
        pic[20:] = (255, 0, 0)       # (40 rows: far from the edge the resampling keeps the colours exact)
        cv2.imwrite(str(png), pic)
        lines = blocks.render(png, 10, 5, truecolor=True)
        self.assertEqual(len(lines), 5)
        self.assertIn('\x1b[38;2;255;0;0m', lines[0])           # the red upper pixel is the foreground
        self.assertTrue(all(l.endswith(blocks.RESET) and '▀' in l for l in lines))
        self.assertIn('\x1b[38;2;0;0;255m', lines[-1])
        self.assertIn('\x1b[38;5;', blocks.render(png, 10, 5, truecolor=False)[0])      # the 256-colour palette
        plain = blocks.render(png, 10, 5, color=False)
        self.assertTrue(all('\x1b' not in l for l in plain) and len(plain) == 5)
        self.assertEqual(len(blocks.render(png.read_bytes(), 6, 3)), 3)                 # bytes work too
        with self.assertRaises(ValueError):
            blocks.render(png, 0, 5)
        out = io.StringIO()
        self.assertEqual(blocks.main([str(png), '--cols', '8', '--rows', '4', '--plain'], out), 0)
        self.assertEqual(len(out.getvalue().splitlines()), 4)
        self.assertTrue(blocks.is_truecolor({'COLORTERM': 'truecolor'}) and not blocks.is_truecolor({'COLORTERM': ''}))

    def test_the_review_page_section_and_its_buttons(self):
        a = self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        b = self.judged(1, 0, 'water', ['enhanced'], confidence=0.88)
        html = ui.provisional_page(self.review, 'TOKEN')
        for needle in ('Judge answers to confirm', f'/image/{a}/crop', 'type <b>fire</b>', 'confidence 0.90', 'Correct (my answer)', 'Wrong (I answer)', 'Skip', 'name="token" value="TOKEN"',
                       'does not train the classifier'):
            self.assertIn(needle, html)
        self.assertEqual(html.count('action="/confirm"'), 6)
        self.assertIn('Judge answers to confirm (2)', ui.provisional_link(self.review))
        self.assertIn('answered this question', ui.provisional_banner(self.review, a))
        self.assertEqual(ui.provisional_banner(self.review, self.ask(5, 4)), '')
        trained = []
        where = ui.settle_provisional(self.review, dict(id=a, verdict='correct', stamp=self.stamp(a)), lambda review, key: trained.append(key))
        self.assertEqual((where, trained), ('/provisional', [a]))
        self.assertEqual((q.sheet(self.review)[a]['who'], q.sheet(self.review)[a]['label']), ('user', 'fire:normal'))
        self.assertEqual(judge_store.load(self.review)[a]['status'], 'confirmed')
        where = ui.settle_provisional(self.review, dict(id=b, verdict='wrong', stamp=self.stamp(b)))
        self.assertEqual(where, f'/?id={b}&view=unanswered')
        self.assertEqual(judge_store.load(self.review)[b]['status'], 'wrong')
        self.assertIn('No provisional answers wait for you', ui.provisional_page(self.review, 'T'))
        for bad in (dict(id=a, verdict='correct', stamp='x'), dict(id=b, verdict='skip'), dict(id=self.ask(2, 0), verdict='correct'), dict(id=b, verdict='maybe')):
            with self.assertRaises(ValueError):
                ui.settle_provisional(self.review, bad)

    def test_the_review_server_routes(self):
        from http.client import HTTPConnection
        from threading import Thread
        from urllib.parse import urlencode
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        server = ui.server(0, self.review, self.run)
        thread = Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()

        def request(method, path, data=None, headers=None):
            c = HTTPConnection('127.0.0.1', server.server_port, timeout=60)
            try:
                c.request(method, path, data, headers or {})
                r = c.getresponse()
                return r.status, r.getheader('Location'), r.read()
            finally:
                c.close()
        typ = {'Content-Type': 'application/x-www-form-urlencoded'}
        try:
            code, _, html = request('GET', '/provisional')
            self.assertEqual(code, 200)
            self.assertIn(f'/image/{key}/crop'.encode(), html)
            self.assertEqual(request('GET', f'/image/{key}/crop')[0], 200)
            page = request('GET', '/?id=' + key)[2]
            self.assertIn(b'answered this question', page)
            self.assertEqual(request('POST', '/confirm', urlencode(dict(id=key, verdict='correct', stamp=self.stamp(key))), typ)[0], 403)        # no token
            self.assertEqual(request('POST', '/confirm', urlencode(dict(id=key, verdict='correct', stamp=self.stamp(key), token=server.token, x='1')), typ)[0], 400)   # extra field
            self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')
            self.assertEqual(request('POST', '/confirm', urlencode(dict(id=key, verdict='correct', stamp='2026-01-01T00:00:00+00:00', token=server.token)), typ)[0], 400)   # a stale stamp
            self.assertEqual(request('POST', '/confirm', urlencode(dict(id=key, verdict='correct', token=server.token)), typ)[0], 400)                               # no stamp
            self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')
            code, where, _ = request('POST', '/confirm', urlencode(dict(id=key, verdict='correct', stamp=self.stamp(key), token=server.token)), typ)
            self.assertEqual((code, where), (303, '/provisional'))
            self.assertEqual(q.sheet(self.review)[key]['who'], 'user')
        finally:
            server.shutdown()
            server.server_close()


# ------------------------------------------------------------------------------------------------ work order 76 round 2 (review findings)
class RoundTwo(Store):
    def provisional_for(self, col=0, row=0, confidence=0.93, model=MODEL, **kw):
        """Store a provisional answer through the real path (fake judge, cache)."""
        key = self.keys.get((col, row)) or self.ask(col, row)
        runner = FakeJudge(default=reply('fire', ['normal'], confidence=confidence))
        r = judge.provisional_answer(self.review, key, model, cache=self.tmp / 'cache', runner=runner, **kw)
        return key, r, runner

    # --- H2: a verdict of the user is final -------------------------------------------------------------------------------------
    def test_wrong_is_final_the_judge_cannot_bring_the_rejected_answer_back(self):
        key, first, runner = self.provisional_for()
        self.assertEqual(first['status'], 'provisional')
        pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'd', False, self.stamp(key))
        again = FakeJudge()
        r = judge.provisional_answer(self.review, key, MODEL, cache=self.tmp / 'cache', runner=again)   # the cache holds the same reply
        self.assertEqual(r['status'], 'rejected')
        self.assertEqual(again.calls, [])                                       # no model call either
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'wrong')
        self.assertEqual(judge_store.pending(self.review), [])
        with env(**EMULATOR):
            self.assertEqual(judge_store.current(self.review)[0], [])
            self.assertIsNone(silent(ks.KnownStates, self.review)[0].lookup('fire', 'normal').token)
        result = judge.judge_key(self.review, key, MODEL, cache=self.tmp / 'cache', runner=again, sheet_file=self.sheet)   # even a direct cache hit cannot store it
        with self.assertRaises(judge_store.StoreError):
            judge.store_provisional(self.review, key, result)
        with self.assertRaises(judge_store.StoreError):
            judge_store.put(self.review, judge_store.make_record(key, MODEL, dict(base='water', states=['normal'], handling=ORDINARY, confidence=0.99, reason='r')))
        # the modes: first and after:N do not return the rejected answer, and the judge is not asked
        with env(**EMULATOR):
            self.assertIsNone(silent(ask_user.judge_all, self.review, [key], MODEL, '', again, self.tmp / 'cache')[0])
        self.assertEqual(again.calls, [])

    def test_an_answer_of_the_user_closes_the_item_for_the_judge(self):
        key = self.user(0, 0, 'water', 'normal')
        runner = FakeJudge()
        self.assertEqual(judge.provisional_answer(self.review, key, MODEL, cache=self.tmp / 'c', runner=runner)['status'], 'rejected')
        self.assertEqual(runner.calls, [])
        with self.assertRaises(judge_store.StoreError):
            judge_store.put(self.review, judge_store.make_record(key, MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.99, reason='r')))
        self.assertEqual(judge_store.load(self.review), {})

    def test_the_pane_confirm_flow_shows_the_normal_form_with_the_judge_off(self):
        index = (Path(__file__).resolve().parents[2] / '.pi/extensions/ask-user/index.ts').read_text(encoding='utf-8')
        self.assertIn('signal, sandbox, true);', index)                                      # ask(..., judgeOff = true) after "wrong"
        self.assertIn('let mode: any = { kind: "off", seconds: 0, line: "Judge mode: off" };', index)   # work order 79: off unless the policy is read, and that only when canJudge
        self.assertIn('if (canJudge) {', index)
        self.assertIn('const canJudge = !judgeOff', index)

    # --- M5: an answer that does not count never ends the wait -------------------------------------------------------------------
    def test_an_answer_that_does_not_count_is_stored_for_the_user_but_the_wait_goes_on(self):
        for n, (environment, confidence, model) in enumerate(((PHONE, 0.99, MODEL), ({}, 0.99, MODEL), (EMULATOR, 0.30, MODEL), (EMULATOR, 0.99, 'other/model'))):
            key = self.ask(n, 0)
            with env(**environment):
                runner = FakeJudge(default=reply(states=['enhanced'] if environment in (PHONE, {}) else ['normal'], confidence=confidence))   # the phone counts normal only (work order 79)
                got, err = silent(ask_user.judge_all, self.review, [key], model, '', runner, self.tmp / 'cache')
            self.assertIsNone(got, (environment, confidence, model))
            self.assertIn('does not count on this device', err)
            self.assertIn(key, [r['key'] for r in judge_store.pending(self.review)])               # stored, listed for the user
        key = self.ask(5, 0)
        with env(**EMULATOR):                                                                      # a counting answer ends it
            got, err = silent(ask_user.judge_all, self.review, [key], MODEL, '', FakeJudge(default=reply(confidence=0.9)), self.tmp / 'cache2')
        self.assertEqual([(a['base'], a['policy']['counts'], a['policy']['device_class']) for a in got], [('fire', True, 'emulator')])
        self.assertIn('tokens in', err)                                                            # the cost of the live call is printed

    def test_the_command_line_ends_with_exit_3_only_for_an_answer_that_counts(self):
        with patch.object(judge, 'DEFAULT_MODEL', MODEL), patch.object(judge, 'default_cache', lambda review: self.tmp / 'cache'):
            out, err = io.StringIO(), io.StringIO()
            with env(**dict(EMULATOR, ASK_USER_JUDGE='first')), contextlib.redirect_stderr(err):
                code = ask_user.main([str(self.run), '0,0', '--wait', '--timeout', '1', '--poll', '0.2', '--review', str(self.review)], out=out,
                                     judge_runner=FakeJudge())
        self.assertEqual((code, json.loads(out.getvalue())['status']), (3, 'provisional'), err.getvalue())
        self.assertTrue(json.loads(out.getvalue())['answers'][0]['policy']['counts'])

    def test_judge_all_survives_an_error_and_asks_nobody_when_the_user_answered(self):
        key = self.ask(0, 0)
        with patch.object(judge, 'provisional_answer', side_effect=OSError('crop not readable')):
            got, err = silent(ask_user.judge_all, self.review, [key])
        self.assertIsNone(got)
        self.assertIn('judge failed: crop not readable', err)
        user_key = self.user(1, 0, 'water', 'normal')
        runner = FakeJudge()
        self.assertIsNone(ask_user.judge_all(self.review, [key, user_key], MODEL, '', runner, self.tmp / 'c'))
        self.assertEqual(runner.calls, [])

    # --- H3: the device class follows the device that gets the input ------------------------------------------------------------------
    def test_the_serial_in_use_decides_the_class(self):
        dc = judge_policy.device_class
        self.assertEqual(dc({'ANDROID_SERIAL': 'emulator-5554'}), 'phone')                         # not read at all
        self.assertEqual(dc({'ANDROID_SERIAL': 'emulator-5554'}, 'R58M12ABCDE'), 'phone')
        self.assertEqual(dc({'TOS_SERIAL': 'emulator-5554'}, 'R58M12ABCDE'), 'phone')             # given serial and TOS_SERIAL differ
        self.assertEqual(dc({'TOS_SERIAL': 'R58M12ABCDE'}, 'emulator-5554'), 'phone')
        self.assertEqual(dc({}, 'emulator-5554'), 'emulator')
        self.assertEqual(dc({'TOS_SERIAL': 'emulator-5554'}, 'emulator-5554'), 'emulator')
        self.assertEqual(dc({'TOS_SERIAL': 'emulator-5554'}), 'emulator')
        self.assertEqual(dc({}, ''), 'phone')                                                      # no known serial: a real phone
        self.assertEqual(dc({'TOS_FAKE_SESSION': '1'}, 'R58M12ABCDE'), 'fake')
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'))
        import special_cells
        self.judged(0, 0, 'fire', ['normal'], confidence=0.97)
        png = cv2.imencode('.png', self.tiles[0])[1].tobytes()

        def covered(serial, **environment):
            with env(**environment):
                pre = special_cells.PreTouch(None, review=self.review, serial=serial)
                return silent(pre._rules().covered, png)[0][0]
        self.assertTrue(covered(None, TOS_SERIAL='emulator-5554'))
        self.assertTrue(covered('emulator-5554'))
        self.assertFalse(covered('R58M12ABCDE', ANDROID_SERIAL='emulator-5554'))                   # freeze_live.py --serial REAL with a stale shell
        self.assertFalse(covered('R58M12ABCDE', TOS_SERIAL='emulator-5554'))
        self.assertFalse(covered('', TOS_SERIAL='emulator-5554'))
        self.assertFalse(covered(None, ANDROID_SERIAL='emulator-5554'))
        # freeze_live hands the serial that gets the input to the pre-touch check
        text = (Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts/freeze_live.py').read_text(encoding='utf-8')
        self.assertIn("special_cells.require_answers(img, needs_answer, serial=SERIAL_IN_USE or '')", text)
        self.assertIn('SERIAL_IN_USE = args.serial', text)
        frame = np.zeros((1170, 540, 3), np.uint8)
        with patch.object(special_cells, 'PreTouch') as pretouch:
            special_cells.require_answers(frame, [(0, 0, 'Water')], self.review, serial='R58M12ABCDE')
        self.assertEqual(pretouch.call_args.kwargs['serial'], 'R58M12ABCDE')

    # --- M4: only the benchmarked models count ---------------------------------------------------------------------------------------
    def test_only_the_models_of_the_policy_count_each_with_its_own_threshold(self):
        policy = judge_policy.load()
        answer = dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.99)
        self.assertTrue(judge_policy.decide(dict(answer, model='anthropic/claude-fable-5-2'), policy, 'emulator')[0])
        self.assertTrue(judge_policy.decide(dict(answer, model=MODEL), policy, 'fake')[0])
        verdict = judge_policy.decide(dict(answer, model='anthropic/claude-opus-4-8'), policy, 'emulator')
        self.assertFalse(verdict[0])
        self.assertIn('not in the judge policy', verdict[1])
        self.assertFalse(judge_policy.decide(answer, policy, 'emulator')[0])                       # no model at all
        self.judged(0, 0, 'fire', ['normal'], confidence=0.99, model='some/other-model')
        with env(**EMULATOR):
            self.assertIsNone(silent(ks.KnownStates, self.review)[0].lookup('fire', 'normal').token)

    # --- M6: a verdict is about the answer that the user saw --------------------------------------------------------------------------
    def test_a_changed_judge_answer_is_refused_at_confirm(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        seen = self.stamp(key)
        judge_store.put(self.review, judge_store.make_record(key, 'anthropic/claude-fable-5-2', dict(base='water', states=['sticky'], handling='do not touch',
                                                                                                    confidence=0.95, reason='other'), when='2030-01-01T00:00:00+00:00'))
        for verdict in ('correct', 'wrong'):
            with self.assertRaises(ValueError) as caught:
                pane_answer.confirm(key, verdict, self.review, self.tmp / 'd', False, seen, 'pane')
            self.assertIn('changed', str(caught.exception))
        with self.assertRaises(ValueError):
            pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'd', False, None)             # no stamp
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')                           # nothing was stored as the user's answer
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')
        with self.assertRaises(ValueError):                                                          # the review page, too
            ui.settle_provisional(self.review, dict(id=key, verdict='correct', stamp=seen))
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')
        self.assertEqual(pane_answer.confirm(key, 'skip', self.review, self.tmp / 'd', False)['status'], 'skipped')

    def test_correct_needs_the_channel_of_the_user_and_the_remark_names_it(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        for channel in (None, '', 'shell', 'agent'):
            with self.assertRaises(ValueError, msg=str(channel)):
                pane_answer.confirm(key, 'correct', self.review, self.tmp / 'd', False, self.stamp(key), channel)
        out = io.StringIO()
        self.assertEqual(pane_answer.main(['confirm', '--key', key, '--verdict', 'correct', '--stamp', self.stamp(key), '--no-learn',
                                           '--review', str(self.review), '--datasets', str(self.tmp / 'd')], out), 1)       # no --channel
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')
        for channel in ('page', 'terminal'):
            k = self.judged(1 if channel == 'page' else 2, 0, 'water', ['normal'], confidence=0.9)
            pane_answer.confirm(k, 'correct', self.review, self.tmp / 'd', False, self.stamp(k), channel)
            self.assertIn(f'confirmed by the user in the {channel}', q.sheet(self.review)[k]['remarks'])

    def test_the_terminal_dialog_does_not_take_c_from_a_pipe(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        out = io.StringIO()
        code = ask_user.main(['confirm', '--review', str(self.review), '--datasets', str(self.tmp / 'd'), '--plain', '--cols', '8'], out=out,
                             stdin=io.StringIO('c' + chr(10) + 'c' + chr(10) + 'q' + chr(10)))
        self.assertEqual(code, 0)
        self.assertIn('needs a real terminal', out.getvalue())
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')

    # --- M7: a provisional answer never changes what the user answers say --------------------------------------------------------------
    def test_a_provisional_answer_cannot_take_a_user_rule_or_exemplar_away(self):
        self.user(0, 0, 'fire', 'enhanced', ORDINARY)
        with env(**EMULATOR):
            before, _ = silent(ks.KnownStates, self.review)
            self.assertEqual((before.lookup('fire', 'enhanced').token, len(before.exemplars_with_base('enhanced'))), ('f', 1))
        # another cell, the same type and state, another handling: it used to make the user's rule "conflicting"
        self.judged(1, 0, 'fire', ['enhanced'], 'unknown', confidence=0.97)
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review)
            rule = rules.lookup('fire', 'enhanced')
            self.assertEqual((rule.token, rule.handling), ('f', ORDINARY))
            self.assertEqual(len(rules.exemplars_with_base('enhanced')), 1)
            self.assertEqual(rules.by_state[('fire', ('enhanced',))], {ORDINARY})
        self.assertIn('dropped: it disagrees with a saved answer', err)
        self.assertEqual(judge_store.uses(self.review), [])                    # a dropped answer is not a use
        # the same type and state with the same handling is no conflict, and still never an exemplar
        self.judged(2, 0, 'fire', ['enhanced'], ORDINARY, confidence=0.97)
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review)
            self.assertEqual(len(rules.exemplars_with_base('enhanced')), 1)
            self.assertTrue(rules.covered(cv2.imencode('.png', self.tiles[2])[1].tobytes())[0])
            self.assertFalse(rules.covered(cv2.imencode('.png', self.tiles[1])[1].tobytes())[0])   # the dropped one covers nothing

    def test_two_provisional_answers_that_disagree_do_not_both_count(self):
        self.judged(0, 0, 'fire', ['sticky'], 'do not touch', confidence=0.97)
        self.judged(1, 0, 'fire', ['sticky'], 'unknown', confidence=0.97)
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review)
        self.assertEqual(rules.by_state[('fire', ('sticky',))], {'do not touch'})
        self.assertEqual(err.count('dropped'), 1)

    # --- M9: the text that the judge was told is stored and shown -----------------------------------------------------------------------
    def test_the_enemy_skill_text_is_stored_and_shown_to_the_user(self):
        key, result, runner = self.provisional_for(enemy_skill='  Dark runes cannot be matched.  ')
        self.assertEqual(result['enemy_skill'], 'Dark runes cannot be matched.')
        self.assertIn('Dark runes cannot be matched.', runner.prompts[0])
        self.assertEqual(judge_store.load(self.review)[key]['enemy_skill'], 'Dark runes cannot be matched.')
        item = pane_answer.pending(self.review)['items'][0]
        self.assertEqual(item['enemy_skill'], 'Dark runes cannot be matched.')
        self.assertEqual(item['stamp'], self.stamp(key))
        self.assertIn('Dark runes cannot be matched.', ui.provisional_page(self.review, 'T'))
        out = io.StringIO()
        ask_user.main(['confirm', '--review', str(self.review), '--plain', '--cols', '8'], out=out, stdin=Tty('q' + chr(10)))
        self.assertIn('the judge was told: Dark runes cannot be matched.', out.getvalue())
        none_key, _, _ = self.provisional_for(1, 0)
        self.assertEqual(judge_store.load(self.review)[none_key]['enemy_skill'], '')
        self.assertIn('no enemy skill text', ui.provisional_page(self.review, 'T'))

    # --- low findings that were cheap -----------------------------------------------------------------------------------------------------
    def test_a_stale_lock_of_a_killed_process_is_cleared(self):
        self.review.mkdir(parents=True, exist_ok=True)
        lock = self.review / 'provisional.lock'
        lock.write_text('', encoding='utf-8')
        old = lock.stat().st_mtime - 3600
        os.utime(lock, (old, old))
        self.judged(0, 0, 'fire', ['normal'])
        self.assertEqual(len(judge_store.load(self.review)), 1)
        self.assertFalse(lock.exists())


class PreTouchWiring(Store):
    def test_pre_touch_logs_the_use_with_the_run_folder_and_the_reference_frame(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'))
        import special_cells
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        with env(**EMULATOR):
            pre = special_cells.PreTouch(self.frame, review=self.review)
            rules, err = silent(pre._rules)
            _, err = silent(rules.lookup, 'fire', 'normal')
        self.assertEqual(len([n for n in pre.notes if 'PROVISIONAL' in n]), 1, pre.notes)         # drag.py logs pre.notes to actions.log
        self.assertEqual(err.count('PROVISIONAL judge answer used'), 1)
        use, = judge_store.uses(self.review, key)
        self.assertEqual((use['run'], use['turn']), (str(self.run), 'ref.png'))
        with env(**PHONE):                                              # a real phone: nothing is used, nothing is noted
            pre = special_cells.PreTouch(self.frame, review=self.review)
            silent(pre._rules().lookup, 'fire', 'normal')
        self.assertEqual(pre.notes, [])
        self.assertEqual(len(judge_store.uses(self.review)), 1)


class Wiring(unittest.TestCase):
    def test_the_modules_that_train_or_hold_examples_never_open_the_provisional_store(self):
        """By construction: no reader of user answers for learning mentions the provisional store."""
        tools = Path(__file__).resolve().parent
        for name in ('learn.py', 'labelled.py', 'retrain.py', 'state_examples.py', 'feedback.py', 'build_portrait_dataset.py', 'train_cell_classifier.py'):
            text = (tools / name).read_text(encoding='utf-8')
            self.assertNotIn('judge_store', text, name)
            self.assertNotIn('provisional.jsonl', text, name)

if __name__ == '__main__':
    unittest.main()
