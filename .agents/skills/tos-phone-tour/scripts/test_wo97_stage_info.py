"""Work order 97 (issue 67): stage_info.py after its first live run. No phone.

Part 1 (always): the stand-in `fake_stage.FakeStage` (now with the numbers of the live run: a swipe of 400 px scrolls 417 px, the box of the skill list is taller than what shows, an open wave can
land 6 px too high) and four panel-only fixtures of recorded frames (`fixtures/wo97/`): the false stop, the retake of an old capture, the outputs of every stop, the resume, the scroll, the last rows,
the bars, BOSS and RANDOM.
Part 2 (needs the local archive `phone/screenshots/si-1218`, else skipped): the reading side of the live run 2 replayed on its saved frames (`replay_stage_info.py`).
Time is a fake clock: no assertion about wall time.
"""
import atexit
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import types
import unittest
from unittest import mock

import cv2
import numpy as np

import ocr_cache
ocr_cache.install()

import fake_stage as F  # noqa: E402
import replay_stage_info as P  # noqa: E402
import sim_support as T  # noqa: E402
import stage_info as S  # noqa: E402
import play_sheet  # noqa: E402
import stage_plan as sp  # noqa: E402
import stage_reader as R  # noqa: E402
from test_stage_info import SHOTS, SEED, read_back, truth_of, walk  # noqa: E402

# every walk writes frames (3 MB each): the temporary folders of this file go away when the process ends (the disk of the machine was nearly full of leftovers of older test runs)
_MADE = []
_real_mkdtemp = tempfile.mkdtemp


def _mkdtemp(*a, **k):
    path = _real_mkdtemp(*a, **k)
    _MADE.append(path)
    return path


tempfile.mkdtemp = _mkdtemp
atexit.register(lambda: [shutil.rmtree(d, ignore_errors=True) for d in _MADE])

HERE = Path(__file__).resolve().parent
FIX = HERE / 'fixtures' / 'wo97'
SI = SHOTS / 'si-1218'
HAVE_SI = (SI / 'si2' / 'progress.json').is_file() and (SI / 'c0.png').is_file()


def load_fix(name):
    return R.load(FIX / f'{name}.png')


def shot_of(frame):
    screen, why = R.classify(frame)
    return S.Shot(1, frame, screen, why)


class Clock:
    """A fake clock: `S.time` is replaced by it, a capture of the device costs what the test says."""

    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    perf_counter = monotonic

    def sleep(self, seconds):
        self.t += seconds


class SlowDevice(T.SimDevice):
    def __init__(self, stage, clock, cost):
        super().__init__(stage)
        self.clock, self.cost, self.n = clock, cost, 0

    def capture(self):
        self.clock.t += self.cost(self.n)
        self.n += 1
        return super().capture()


class CountDevice(T.SimDevice):
    """Records the order of captures (c) and inputs (T)."""

    def __init__(self, stage):
        super().__init__(stage)
        self.order = []

    def capture(self):
        self.order.append('c')
        return super().capture()

    def tap(self, x, y):
        self.order.append('T')
        super().tap(x, y)

    def swipe(self, *a):
        self.order.append('T')
        super().swipe(*a)


def run_main(stage, *args, device=None, out=None, reader=None):
    out = Path(out or tempfile.mkdtemp(prefix='si97-'))
    code = S.main(['--out', str(out), '--stage', 'demo', '--settle', '0', *args], device=device or T.SimDevice(stage), reader=reader or T.FakeReader())
    return code, out


def outputs(out):
    return json.loads((Path(out) / 'STAGE-INFO.json').read_text(encoding='utf-8')), (Path(out) / 'STAGE-INFO.md').read_text(encoding='utf-8')


def sk(title, n, glyph='•'):
    return F.SSkill(title, [f'{title} 行{i + 1}' for i in range(n)], [glyph if i % 2 == 0 else '⇒' for i in range(n)])


def live_shape():
    """The shape of the stage of the live run: 7 rows WAVE 2 to WAVE 8 (two bars in WAVE 2 and WAVE 8, two enemies in WAVE 5), BOSS with three bars, RANDOM with four enemies."""
    one = lambda name, hp, *skills: F.SEnemy(name, '1', [F.SBar(hp=hp, skills=list(skills))])   # noqa: E731
    return F.FakeStage([
        F.SWave('WAVE 2', [F.SEnemy('甲', '1', [F.SBar(hp='632 兆', skills=[sk('【鋼技】', 2), sk('【首消盾】', 4), sk('【消水】', 1), sk('【終結】', 2)]),
                                                F.SBar(hp='694 兆', skills=[sk('【電擊】', 5), sk('【不同盾】', 3), sk('【消水2】', 1), sk('【終結2】', 2)])])]),
        F.SWave('WAVE 3', [one('乙', '578 兆', sk('【防盾】', 2), sk('【屬盾】', 2), sk('【消暗】', 1), sk('【終結3】', 2))]),
        F.SWave('WAVE 4', [one('丙', '525 兆', sk('【地型】', 5), sk('【消火】', 1), sk('【連擊盾】', 3), sk('【終結4】', 2))]),
        F.SWave('WAVE 5', [one('丁', '352 兆', sk('【淨世】', 2), sk('【光盾】', 3), sk('【亡命】', 2), sk('【消水5】', 1)), one('戊', '345 兆', sk('【突擊】', 1), sk('【暗盾】', 3), sk('【亡命2】', 2), sk('【消木】', 1))]),
        F.SWave('WAVE 6', [one('己', '559 兆', sk('【結界】', 4), sk('【護盾】', 2), sk('【消光】', 1), sk('【終結6】', 2))]),
        F.SWave('WAVE 7', [one('庚', '704 兆', sk('【電擊木】', 6), sk('【T盾】', 4), sk('【消木7】', 1), sk('【終結7】', 2))]),
        F.SWave('WAVE 8', [F.SEnemy('辛', '1', [F.SBar(hp='641 兆', skills=[sk('【減傷】', 2), sk('【佑律】', 3), sk('【消光8】', 1), sk('【終結8】', 2)]),
                                                F.SBar(hp='682 兆', skills=[sk('【首攻】', 1), sk('【世】', 2), sk('【版盾】', 2), sk('【消光9】', 1), sk('【終結9】', 2)])])]),
        F.SWave('BOSS', [F.SEnemy('王', '1', [F.SBar(hp='595 兆', skills=[sk('【王一1】', 2), sk('【王一2】', 3)], note='第一階段'),
                                                F.SBar(hp='600 兆', skills=[sk('【王二1】', 4), sk('【王二2】', 1), sk('【王二3】', 2)], note='第二階段'),
                                                F.SBar(hp='610 兆', skills=[sk('【王三1】', 2), sk('【王三2】', 2)], note='第三階段')])]),
        F.SWave('RANDOM', [one('炮一', '519 兆', sk('【十字盾】', 2), sk('【火佑】', 2), sk('【消火R】', 1), sk('【終結R】', 2)), one('炮二', '519 兆', sk('【十字盾2】', 2)),
                           one('炮三', '519 兆', sk('【十字盾3】', 2)), one('炮四', '519 兆', sk('【十字盾4】', 2))]),
    ], opened=None)


# ---------------------------------------------------------------------------------------------------------------- 1. the false stop
class FalseStop(unittest.TestCase):
    """Finding 1: 'WAVE 3 did not open at the top of the list' while the frame shows it open (c0)."""

    def walker(self):
        return T.make_walker(T.demo_stage())[0]

    def test_the_live_frame_the_open_wave_is_found_by_its_arrow(self):
        frame = load_fix('c0-wave3-open-rule-hidden')
        self.assertEqual(R.classify(frame)[0], 'wave_panel')
        bands = R.bands(frame)
        self.assertEqual([(b['expanded'], b.get('clipped')) for b in bands], [(True, True)])
        self.assertLessEqual(abs(bands[0]['y'] - S.BAND_TOP), 10, 'the walk takes it for the wave at the top')
        w = self.walker()
        self.assertIsNotNone(w.top_band(shot_of(frame)))
        self.assertEqual(w.bring_to_top(shot_of(frame)).id, 1, 'no swipe: it is near enough to the top')
        q = R.portraits(frame)
        self.assertEqual([(x['selected'], x['cut']) for x in q], [(True, False)], 'the portrait row moves with the wave row')
        self.assertEqual(len([h for h in R.headers(frame) if h['kind'] == 'skill' and not h['expanded']]), 4)

    def test_a_wave_that_is_really_closed_is_still_no_pass(self):
        w = self.walker()
        closed = load_fix('h0-closed-rows')   # WAVE 2 .. WAVE 7 closed, the first row at y 996
        self.assertIsNone(w.top_band(shot_of(closed)), 'a closed row at the top is not an open wave')
        self.assertFalse(any(b.get('clipped') for b in R.bands(closed)))
        # the live frame without its arrow: nothing marks an open wave, so no pass
        frame = load_fix('c0-wave3-open-rule-hidden').copy()
        frame[985:1090, 940:1040] = frame[1100:1205, 940:1040].mean(axis=(0, 1)).astype(np.uint8)
        self.assertEqual(R.bands(frame), [])
        self.assertIsNone(w.top_band(shot_of(frame)))

    def test_other_open_waves_at_the_top_are_found_by_their_rule_as_before(self):
        w = self.walker()
        for name in ('h2-boss-three-bars', 'h4-random-four-portraits'):
            frame = load_fix(name)
            self.assertFalse(any(b.get('clipped') for b in R.bands(frame)), name)
            self.assertIsNotNone(w.top_band(shot_of(frame)), name)

    def test_a_stage_whose_open_wave_lands_with_a_hidden_rule_is_read_to_the_end(self):
        stage = T.demo_stage()
        stage.waves[3:3] = [F.SWave(f'WAVE {4 + i}', [F.SEnemy('填', '1', [F.SBar(skills=[sk(f'【填{i}】', 2)])])]) for i in range(5)]   # room under the last wave, so that the wave list can scroll as on the phone
        stage.open_at = 990   # every wave that a tap opens lands 6 px too high
        w, out, code = walk(stage)
        self.assertEqual(code, 0)
        self.assertEqual(read_back(w), truth_of(stage))
        self.assertEqual([x['label'] for x in w.waves], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'WAVE 7', 'WAVE 8', 'BOSS'])
        self.assertEqual(stage.bad_taps, [])

    def test_without_the_fix_the_same_stage_stops_and_a_wave_that_does_not_open_stops_too(self):
        stage = T.demo_stage()
        stage.open_at = 990
        with mock.patch.object(R, '_clipped_open_band', lambda g, found: []):
            w, out, code = walk(stage)
        self.assertEqual(code, S.EXIT_LIMIT, 'the old behaviour: a false stop')
        self.assertEqual([x['label'] for x in w.waves], ['WAVE 1'])
        # a wave that REALLY does not open (the tap changes nothing): the stop stays, with the frame kept as evidence
        stage = T.demo_stage()
        stage.outer_to_open = lambda i: None
        w, out, code = walk(stage)
        self.assertEqual(code, S.EXIT_LIMIT)
        self.assertEqual([x['label'] for x in w.waves], ['WAVE 1'], 'WAVE 2 was not read')
        self.assertTrue(list((Path(out) / 'frames').glob('stop-*.png')), 'the frame at the stop is kept')
        self.assertIn('STOP frame kept', (Path(out) / 'taps.log').read_text(encoding='utf-8'))

    def test_the_stop_says_what_it_saw(self):
        stage = T.demo_stage()
        stage.outer_to_open = lambda i: None
        code, out = run_main(stage)
        self.assertEqual(code, S.EXIT_LIMIT)
        data, md = outputs(out)
        self.assertIn('did not open at the top of the list', data['incomplete']['why'])
        self.assertIn('bands seen', data['incomplete']['why'])


# ---------------------------------------------------------------------------------------------------------------- 2. the age rule
class AgeRule(unittest.TestCase):
    """Finding 3: a capture that is too old is thrown away and taken again, BEFORE any input. The limit of 1.2 s stays (review 92)."""

    def setUp(self):
        self.clock = Clock()
        patcher = mock.patch.object(S, 'time', types.SimpleNamespace(monotonic=self.clock.monotonic, perf_counter=self.clock.perf_counter, sleep=self.clock.sleep))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_numbers(self):
        self.assertEqual(S.MAX_AGE, 1.2, 'the limit of the reviewer is not raised')
        self.assertEqual(S.FRESH_TRIES, 5)
        self.assertEqual(S.Pilot.fresh_tries, 5)

    def walk_with(self, cost):
        stage = T.demo_stage()
        pilot = S.Pilot(SlowDevice(stage, self.clock, cost), tempfile.mkdtemp(prefix='si97-'), settle=0, gap=0)
        return stage, pilot

    def test_one_slow_capture_does_not_end_the_walk_and_no_input_goes_out_on_the_old_frame(self):
        stage, pilot = self.walk_with(lambda n: 1.5 if 2 <= n < 4 else 0.4)   # the second look (captures 3 and 4) is too old
        pilot.look()
        pilot.swipe(540, 1290, 540, 1790, 600, 'test')
        text = (pilot.out / 'taps.log').read_text(encoding='utf-8')
        self.assertEqual(text.count('RETAKE'), 1, text)
        self.assertLess(text.index('RETAKE'), text.index('SEND'), 'the old frame was thrown away BEFORE the input')
        ages = [float(m[1]) for ln in text.splitlines() if ln.startswith('SEND') for m in re.finditer(r'([\d.]+) s old', ln)]
        self.assertTrue(ages and all(a <= S.MAX_AGE for a in ages), ages)
        self.assertEqual(pilot.retakes, 1)

    def test_every_try_too_old_ends_the_walk_with_nothing_sent(self):
        stage, pilot = self.walk_with(lambda n: 1.5)
        with self.assertRaises(S.StopWalk) as cm:
            pilot.swipe(540, 1290, 540, 1790, 600, 'test')
        self.assertEqual(cm.exception.code, S.EXIT_LIMIT)
        self.assertEqual(stage.events, [], 'no input')
        text = (pilot.out / 'taps.log').read_text(encoding='utf-8')
        self.assertEqual(text.count('RETAKE'), S.FRESH_TRIES)
        self.assertIn('nothing was sent', text)

    def test_a_slow_capture_after_a_long_walk_is_survived_end_to_end(self):
        costs = {}

        def cost(n):   # eight captures in a row are slow (the live run lost its walk to one such look after 8 minutes)
            return 1.6 if 100 <= n <= 107 else 0.3
        stage = T.demo_stage()
        code, out = run_main(stage, device=SlowDevice(stage, self.clock, cost))
        self.assertEqual(code, 0)
        data, md = outputs(out)
        self.assertNotIn('incomplete', data)
        self.assertEqual([w['label'] for w in data['waves']], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'BOSS'])
        self.assertIn('RETAKE', (out / 'taps.log').read_text(encoding='utf-8'))

    def test_a_stop_on_the_age_rule_writes_the_waves_it_has(self):
        stage = T.demo_stage()
        code, out = run_main(stage, device=SlowDevice(stage, self.clock, lambda n: 1.6 if n >= 90 else 0.3))
        self.assertEqual(code, S.EXIT_LIMIT)
        data, md = outputs(out)
        self.assertIn('capture takes longer than 1.2 s', data['incomplete']['why'])
        self.assertIn('INCOMPLETE', md)
        self.assertTrue(data['incomplete']['waves_read'] or data['incomplete']['partial'])


class CaptureRule(unittest.TestCase):
    """The proposal `--carry-witness` is off by default and the rule of review 92 stays: two captures before an input. With it one capture, the same equality test."""

    def pilot(self, carry):
        stage = T.demo_stage()
        dev = CountDevice(stage)
        return stage, dev, S.Pilot(dev, tempfile.mkdtemp(prefix='si97-'), settle=0, gap=0, carry=carry)

    def test_default_is_two_captures_before_each_input(self):
        stage, dev, p = self.pilot(None)
        self.assertFalse(S.Pilot.carry)
        p.look()
        p.swipe(540, 1290, 540, 1790, 600, 't')
        p.swipe(540, 1030, 540, 1530, 600, 't')
        self.assertEqual(''.join(dev.order), 'cc' + 'ccTcc' + 'ccTcc')

    def test_with_the_proposal_the_pair_before_an_input_is_the_last_capture_and_a_new_one(self):
        stage, dev, p = self.pilot(True)
        p.look()
        p.swipe(540, 1290, 540, 1790, 600, 't')
        p.swipe(540, 1030, 540, 1530, 600, 't')
        self.assertEqual(''.join(dev.order), 'cc' + 'cTcc' + 'cTcc', 'an input clears the witness: the look after it takes its own pair')

    def test_the_new_capture_must_still_equal_the_witness(self):
        stage = T.demo_stage()
        a = stage.capture().copy()
        b = a.copy()
        b[1100:1300, 100:900] = 255   # the panel changed
        seq = [a, a, b, b, b]

        class Dev:
            def capture(self):
                return seq.pop(0)
        p = S.Pilot(Dev(), tempfile.mkdtemp(prefix='si97-'), settle=0, gap=0, carry=True)
        p.look()           # a, a: still
        shot = p.look()    # witness a, new capture b: not equal, so another capture: b, b
        self.assertTrue(np.array_equal(shot.frame, b))
        self.assertEqual(seq, [b], 'the look took two captures (b, b) because the first new one differed from the witness')

    def test_an_old_witness_is_not_used(self):
        clock = Clock()
        with mock.patch.object(S, 'time', types.SimpleNamespace(monotonic=clock.monotonic, perf_counter=clock.perf_counter, sleep=clock.sleep)):
            stage, dev, p = self.pilot(True)
            p.look()
            clock.t += S.WITNESS_AGE + 1
            n = len(dev.order)
            p.look()
            self.assertEqual(len(dev.order) - n, 2)


# ---------------------------------------------------------------------------------------------------------------- 3. every stop writes what was read
class Stops(unittest.TestCase):
    """Finding 2: at EVERY stop STAGE-INFO.json and STAGE-INFO.md are written for the waves that are read, marked INCOMPLETE with the wave and the reason, exit code not 0; then --resume finishes."""

    def check_incomplete(self, out, code, want_code=None):
        self.assertNotEqual(code, 0)
        if want_code is not None:
            self.assertEqual(code, want_code)
        data, md = outputs(out)
        self.assertIn('incomplete', data)
        self.assertEqual(data['incomplete']['code'], code)
        self.assertTrue(data['incomplete']['wave'])
        self.assertTrue(data['incomplete']['why'].startswith('STOP'))
        self.assertTrue(any(b.startswith('INCOMPLETE') for b in data['blocking']), 'the play sheet refuses the file through `blocking`')
        self.assertIn('**INCOMPLETE', md)
        self.assertIn(data['incomplete']['wave'], md.split('\n\n')[1] if md.startswith('#') else md)
        progress = json.loads((out / 'progress.json').read_text(encoding='utf-8'))
        self.assertEqual([w['label'] for w in progress['waves']], data['incomplete']['waves_read'])
        return data, md

    def test_action_limit(self):
        code, out = run_main(T.demo_stage(), '--max-actions', '20')
        data, md = self.check_incomplete(out, code, S.EXIT_LIMIT)
        self.assertGreaterEqual(len(data['waves']), 1)
        self.assertIn('| WAVE 1 |', md)

    def test_unknown_screen(self):
        stage = T.demo_stage()
        real = stage.tap
        n = [0]

        def tap(x, y):
            real(x, y)
            n[0] += 1
            if n[0] == 12:
                stage.screen = 'dialog'
        stage.tap = tap
        code, out = run_main(stage)
        data, md = self.check_incomplete(out, code, S.EXIT_UNKNOWN)
        self.assertIn('unknown screen', data['incomplete']['why'])

    def test_the_stop_file(self):
        stage = T.demo_stage()
        out = Path(tempfile.mkdtemp(prefix='si97-'))
        real = stage.tap
        n = [0]

        def tap(x, y):
            real(x, y)
            n[0] += 1
            if n[0] == 12:
                (out / 'STOP').write_text('stop', encoding='utf-8')
        stage.tap = tap
        code, out = run_main(stage, out=out)
        data, md = self.check_incomplete(out, code, S.EXIT_ERROR)
        self.assertIn('STOP', data['incomplete']['why'])
        self.assertEqual(len([e for e in stage.events if e[0] == 'tap']), 12, 'no input after the file showed')

    def test_an_error_of_the_tool_itself(self):
        stage = T.demo_stage()
        real = S.Walker.read_enemy
        n = [0]

        def read_enemy(self, *a, **k):
            n[0] += 1
            if n[0] == 3:
                raise RuntimeError('a bug')
            return real(self, *a, **k)
        with mock.patch.object(S.Walker, 'read_enemy', read_enemy):
            code, out = run_main(stage)
        data, md = self.check_incomplete(out, code, S.EXIT_ERROR)
        self.assertIn('RuntimeError: a bug', data['incomplete']['why'])

    def test_the_bars_that_are_finished_of_the_wave_that_was_read_are_kept_as_partial(self):
        stage = T.demo_stage()
        real = S.Walker.open_phase

        def open_phase(self, shot, number):
            if number == 2:
                raise S.StopWalk(S.EXIT_LIMIT, 'STOP test: the row of bar 2 could not be opened')
            return real(self, shot, number)
        with mock.patch.object(S.Walker, 'open_phase', open_phase):
            code, out = run_main(stage)
        data, md = self.check_incomplete(out, code, S.EXIT_LIMIT)
        self.assertEqual(data['incomplete']['wave'], 'WAVE 2')
        self.assertEqual(data['incomplete']['partial'], ['WAVE 2'])
        part = [w for w in data['waves'] if w.get('partial')][0]
        self.assertEqual(len(part['enemies'][0]['bars']), 1, 'bar 1 is read, bar 2 is not')
        self.assertTrue(part['enemies'][0]['bars'][0]['skills'])
        self.assertIn('WAVE 2 (PARTIAL)', md)
        self.assertNotIn('partial', json.loads((out / 'progress.json').read_text(encoding='utf-8'))['waves'][0])

    def test_resume_finishes_the_reading_and_does_not_read_a_finished_wave_again(self):
        stage = T.demo_stage()
        code, out = run_main(stage, '--max-actions', '18')
        self.assertEqual(code, S.EXIT_LIMIT)
        data, _ = outputs(out)
        done = data['incomplete']['waves_read']
        self.assertTrue(done and len(done) < 4, done)
        before = json.loads((out / 'progress.json').read_text(encoding='utf-8'))['waves']
        n_events = len(stage.events)
        log_before = (out / 'taps.log').read_text(encoding='utf-8')
        code2, _ = run_main(stage, '--resume', out=out)
        self.assertEqual(code2, 0)
        data2, md2 = outputs(out)
        self.assertNotIn('incomplete', data2)
        self.assertNotIn('INCOMPLETE', md2)
        self.assertEqual([w['label'] for w in data2['waves']], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'BOSS'])
        self.assertEqual([w['label'] for w in data2['waves'][:len(before)]], [w['label'] for w in before])
        self.assertEqual([[b['frames'] for e in w['enemies'] for b in e['bars']] for w in data2['waves'][:len(before)]],
                         [[b['frames'] for e in w['enemies'] for b in e['bars']] for w in before], 'the finished waves are the ones of the first run (same frames), not read again')
        new_log = (out / 'taps.log').read_text(encoding='utf-8')[len(log_before):]
        for label in done:
            self.assertNotIn(f'open {label}', new_log)
        self.assertGreater(len(stage.events), n_events)
        # the whole text of the stage is there once
        walker_rows = []
        for w in data2['waves']:
            for e in w['enemies']:
                for b in e['bars']:
                    for s in b['skills']:
                        walker_rows.append((w['label'], b['name'], (b['bar'] or 1) - 1, s['title'], [ln['text'] for ln in s['lines']]))
        self.assertEqual(walker_rows, truth_of(stage))

    def test_a_cut_row_block_still_comes_back_after_a_stop_and_a_resume(self):
        """The block of review 94 (issue 50) stays: a RANDOM row with a cut portrait row is BLOCKING after the resume as well."""
        stage = live_shape()
        code, out = run_main(stage, '--max-actions', '120')
        self.assertEqual(code, S.EXIT_LIMIT)
        code2, out2 = run_main(stage, '--resume', out=out)
        self.assertEqual(code2, S.EXIT_COUNT)
        data, md = outputs(out)
        self.assertTrue(any(b.startswith('RANDOM: ') for b in data['blocking']))
        self.assertIn('BLOCKING', md)


# ---------------------------------------------------------------------------------------------------------------- 4. the scroll and the last rows
class Scroll(unittest.TestCase):
    """Finding 4 (speed and text): the live swipe of 400 px scrolled 417 px; the window that measures the scroll is 430 px: two views overlapped by 12 px."""

    def test_a_swipe_leaves_an_overlap_that_can_be_measured(self):
        swipe = abs(S.INNER_SWIPE[1] - S.INNER_SWIPE[3])
        scroll = round(S.SCROLL_GAIN * swipe)
        self.assertGreaterEqual(R.INNER[3] - R.INNER[1] - scroll, 80, 'two views share at least 80 px')
        self.assertLess(R.INNER[3] - R.INNER[1] - round(S.SCROLL_GAIN * 400), 20, 'the old swipe left almost nothing')

    @unittest.skipUnless(HAVE_SI, 'local archive (phone/screenshots/si-1218) not present')
    def test_the_recorded_views_of_the_old_swipe_could_not_be_measured(self):
        a, b = R.load(SI / 'si2/frames/024.png'), R.load(SI / 'si2/frames/026.png')
        self.assertIsNone(R.shift(a, b), 'the live run: two views 417 px apart')
        self.assertEqual(R.shift(R.load(SI / 'si2/frames/026.png'), R.load(SI / 'si2/frames/028.png')), 354, 'a short last scroll was measured')

    def test_an_unmeasurable_scroll_uses_the_scroll_of_the_swipe_and_says_so(self):
        stage = T.demo_stage()
        real = R.shift

        def shift(a, b, **k):   # the views of a FULL swipe overlap too little to measure (as the live views did); a short last scroll and the wave list can be measured
            got = real(a, b, **k)
            return got if k.get('region') or got is None or abs(got - 313) > 40 else None
        with mock.patch.object(R, 'shift', shift):
            w, out, code = walk(stage)
        self.assertEqual(code, 0)
        self.assertEqual(read_back(w), truth_of(stage), 'the text is stitched right from the known scroll')
        flags = ' '.join(f for wv in [w.resolve_wave(x) for x in w.waves] for e in wv['enemies'] for b in e['bars'] for f in b['flags'])
        self.assertIn('the known scroll of a swipe (313 px) was used', flags)

    def test_the_last_row_of_every_list_is_read_whole_after_the_wave_list_is_scrolled(self):
        stage = T.demo_stage()
        w, out, code = walk(stage)
        self.assertEqual(code, 0)
        self.assertEqual(read_back(w), truth_of(stage))
        self.assertIn('wave list up: show the last rows whole', (Path(out) / 'taps.log').read_text(encoding='utf-8'))
        self.assertNotIn('###', json.dumps(read_back(w), ensure_ascii=False), 'no row came from a half drawn view')

    def test_without_that_view_the_last_row_is_half_drawn(self):
        """Control: the stand-in garbles a row that is cut at the edge, as the real OCR does (the live frames: '≥ 消耗召師 10n%生命力')."""
        stage = T.demo_stage()
        with mock.patch.object(R, 'cut_below', lambda frame: False):
            w, out, code = walk(stage)
        self.assertEqual(code, 0)
        self.assertNotEqual(read_back(w), truth_of(stage))
        self.assertIn('###', json.dumps(read_back(w), ensure_ascii=False))

    def test_the_wave_list_comes_back_for_the_next_enemy_of_the_wave(self):
        stage = F.FakeStage([F.SWave('WAVE 1', [F.SEnemy('甲', '1', [F.SBar(skills=[sk('【a1】', 3), sk('【a2】', 5), sk('【a3】', 4)])]),
                                                 F.SEnemy('乙', '1', [F.SBar(skills=[sk('【b1】', 5), sk('【b2】', 3), sk('【b3】', 4)])])]),
                             F.SWave('WAVE 2', [F.SEnemy('丙', '1', [F.SBar(skills=[sk('【c1】', 1)])])])], opened=0)
        w, out, code = walk(stage)
        self.assertEqual(code, 0)
        self.assertEqual([len(x['enemies']) for x in w.waves], [2, 1])
        self.assertEqual(read_back(w), truth_of(stage))
        log = (Path(out) / 'taps.log').read_text(encoding='utf-8')
        self.assertIn('wave list up: show the last rows whole', log)
        self.assertIn('wave list back down', log)
        self.assertEqual(stage.bad_taps, [])

    def test_every_input_stays_inside_the_box_of_the_guard(self):
        stage = live_shape()
        walk(stage)
        for e in stage.events:
            pts = [(e[1], e[2])] + ([(e[3], e[4])] if e[0] == 'swipe' else [])
            for x, y in pts:
                self.assertTrue(60 <= x <= 1000 and 1000 <= y <= 1945, e)


# ---------------------------------------------------------------------------------------------------------------- 5. bars, BOSS, RANDOM, the whole shape of the live stage
class Shape(unittest.TestCase):
    """Findings 4 to 7 on the shape of the live stage."""

    @classmethod
    def setUpClass(cls):
        cls.stage = live_shape()
        cls.out = Path(tempfile.mkdtemp(prefix='si97-'))
        cls.code = S.main(['--out', str(cls.out), '--stage', 'live shape', '--settle', '0'], device=T.SimDevice(cls.stage), reader=T.FakeReader())
        cls.data, cls.md = outputs(cls.out)

    def test_every_row_is_reached_boss_with_three_bars_and_random_with_its_block(self):
        self.assertEqual(self.code, S.EXIT_COUNT, 'RANDOM has more portraits than the row shows: BLOCKING as designed (the operator reads it)')
        self.assertEqual([w['label'] for w in self.data['waves']], ['WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'WAVE 7', 'WAVE 8', 'BOSS', 'RANDOM'])
        self.assertNotIn('incomplete', self.data)
        self.assertEqual(self.stage.bad_taps, [])

    def test_random_is_reported_not_missing(self):
        blocks = [b for b in self.data['blocking'] if b.startswith('RANDOM: ')]
        self.assertEqual(len(blocks), 1, self.data['blocking'])
        self.assertIn('read this wave by hand', blocks[0])
        self.assertIn('BLOCKING', self.md)
        random = self.data['waves'][-1]
        self.assertEqual(len(random['enemies']), 3, 'the three portraits in view are read, the cut fourth is not')
        self.assertTrue(random['more_portraits'])
        self.assertIn('| RANDOM |', self.md)

    def test_boss_has_three_bars_each_with_its_own_numbers_and_skills(self):
        boss = self.data['waves'][-2]
        self.assertEqual(boss['label'], 'BOSS')
        bars = boss['enemies'][0]['bars']
        self.assertEqual([b['bar'] for b in bars], [1, 2, 3])
        self.assertEqual([b['hp']['text'] for b in bars], ['595 兆', '600 兆', '610 兆'])
        self.assertEqual([[s['title'] for s in b['skills']] for b in bars], [['【王一1】', '【王一2】'], ['【王二1】', '【王二2】', '【王二3】'], ['【王三1】', '【王三2】']])

    def test_the_skills_of_every_bar_are_the_skills_of_the_bar(self):
        """Finding 4: bar 1 had its skills under the row of the bar (`phases`), bar 2 had them as plain `skills`: the first bar looked empty."""
        for label in ('WAVE 2', 'WAVE 8'):
            wave = [w for w in self.data['waves'] if w['label'] == label][0]
            bars = wave['enemies'][0]['bars']
            self.assertEqual(len(bars), 2, label)
            for b in bars:
                self.assertTrue(b['skills'], f'{label} bar {b["bar"]}: skills in the field `skills`')
                self.assertTrue(all(not ph['skills'] for ph in b['phases']), 'no skill is listed twice')
        w2 = [w for w in self.data['waves'] if w['label'] == 'WAVE 2'][0]['enemies'][0]['bars']
        self.assertEqual([s['title'] for s in w2[0]['skills']], ['【鋼技】', '【首消盾】', '【消水】', '【終結】'])
        self.assertEqual([s['title'] for s in w2[1]['skills']], ['【電擊】', '【不同盾】', '【消水2】', '【終結2】'])
        self.assertIn('| WAVE 2 | 甲 | 1 |', self.md)
        self.assertIn('| WAVE 2 | 甲 | 2 |', self.md)

    def test_the_whole_text_is_read(self):
        rows = []
        for w in self.data['waves']:
            for e in w['enemies']:
                for b in e['bars']:
                    for s in b['skills']:
                        rows.append((w['label'], b['name'], (b['bar'] or 1) - 1, s['title'], [ln['text'] for ln in s['lines']]))
        truth = [t for t in truth_of(self.stage) if t[3] not in {'【十字盾4】'}]   # the cut fourth enemy of RANDOM is not read
        self.assertEqual(rows, truth)

    def test_def_and_names_are_in_the_outputs(self):
        w3 = self.data['waves'][1]['enemies'][0]['bars'][0]
        self.assertEqual((w3['name'], w3['defense']['text']), ('乙', '2,000'))
        self.assertIn('| WAVE 3 | 乙 | - | 1 | 578 兆 | 1,000 | 2,000 |', self.md)


# ---------------------------------------------------------------------------------------------------------------- 6. DEF, names, OCR
class NamesAndText(unittest.TestCase):
    def test_a_name_in_two_scripts_is_one_name(self):
        merged, bad = R.stats_agree([dict(name='武裝機體序号5213', icons=None), dict(name='武裝機體序號5213', icons=None)])
        self.assertEqual(merged['name'], '武裝機體序號5213', 'the traditional form stays')
        self.assertFalse([b for b in bad if b.startswith('name: captures')])

    def test_two_different_readings_of_a_name_show_the_better_one_flagged(self):
        merged, bad = R.stats_agree([dict(name='蔷力射·飛', name_score=0.86), dict(name='蕃力射·飛', name_score=0.9)])
        self.assertEqual(merged['name'], '蕃力射·飛')
        self.assertTrue([b for b in bad if b.startswith('name: captures disagree')])

    def test_known_names_the_rule_of_the_known_text(self):
        names = R.load_names(S.NAMES)
        self.assertEqual(R.known_name('崇宫真那', names)[0], '崇宮真那', 'the script of the OCR')
        self.assertEqual(R.known_name('迎風逐·阿爾法與貝塔', names)[0], '迎風逐戰・阿爾法與貝塔', 'one dropped glyph')
        self.assertEqual(R.known_name('一折', names)[0], '鳶一折紙', 'two dropped glyphs, exactly one known name that holds them')
        name, note, basis = R.known_name('蔷力射·飛', names)
        self.assertEqual(name, '蔷力射·飛', 'not a part of a known name: the phone text stays')
        self.assertIn('no known name', note)
        self.assertEqual(basis, 'unverified')
        self.assertEqual([R.known_name(n, names)[2] for n in ('崇宫真那', '一折', '迎風逐·阿爾法與貝塔', '完全不同')], ['known', 'restored', 'restored', 'unverified'])
        self.assertEqual(R.known_name('折', names)[0], '折', 'one glyph is too little')
        self.assertEqual(R.known_name('完全不同', names)[0], '完全不同')

    def test_the_icon_number_is_split_from_the_title(self):
        self.assertEqual(R.split_badge('【≥30連擊盾】30'), ('【≥30連擊盾】', '30'))
        self.assertEqual(R.split_badge('【凈世】STAT'), ('【凈世】', 'STAT'))
        self.assertEqual(R.split_badge('【防盾50%】'), ('【防盾50%】', ''))
        self.assertEqual(R.split_badge('【首消不同種類盾-5組-心符石通'), ('【首消不同種類盾-5組-心符石通', ''), 'a title that wraps has no bracket yet')

    def test_the_simplified_forms_of_the_live_run_are_repaired(self):
        for wrong, right in (('属', '屬'), ('内', '內'), ('随', '隨'), ('凈', '淨'), ('减', '減')):
            self.assertEqual(R.repair(f'{wrong}性')[0], f'{right}性')

    def test_known_text_restores_a_dropped_glyph_only_when_the_rest_agrees(self):
        known = R.load_known(SEED)
        got = R.known_text('【首消 ≥7 組屬性符石盾】', '首批消除≥7組性符石 才能對敵人造成傷害。', known)
        self.assertEqual(got['status'], 'confirmed', '屬 dropped: the known text is taken')
        self.assertIn('屬性', got['text'])
        got = R.known_text('【首消 ≥7 組屬性符石盾】', '首批消除≥8組性符石 才能對敵人造成傷害。', known)
        self.assertEqual(got['status'], 'differs', 'another number: the phone text stays')
        got = R.known_text('【防禦盾 50%】', '每回合最多只能對敵人造成 人生命力50%的攻擊傷害', known)
        self.assertEqual(got['status'], 'confirmed', '敵 dropped')
        entries, _ = R.find_known('【防盾50%】', known)
        self.assertTrue(entries, '禦 dropped in the TITLE: the known title is found')

    def test_title_forms_of_the_live_run(self):
        self.assertEqual(R.clean_title('【百攻CD1】'), '【首攻CD1】')
        self.assertEqual(R.clean_title('【減傷狀熊】'), '【減傷狀態】')
        self.assertEqual(R.clean_title('【減傷状熊】'), '【減傷狀態】', 'the OCR gave a simplified 状 first')

    def test_the_default_names_are_loaded(self):
        reader = S.Reader([])
        self.assertTrue(any(n['name'] == '崇宮真那' for n in reader.names))


class RawCapture(unittest.TestCase):
    def raw(self, head=16, w=1080, h=2340, fmt=1, fill=7):
        body = np.full((h, w, 4), fill, np.uint8)
        body[..., 3] = 255
        header = b''.join(int(v).to_bytes(4, 'little') for v in (w, h, fmt, 0)[:head // 4])
        return header + body.tobytes()

    def test_both_headers_decode_to_bgr(self):
        for head in (16, 12):
            data = self.raw(head)
            frame = S.decode_raw(data)
            self.assertEqual(frame.shape, (2340, 1080, 3))
            self.assertEqual(tuple(frame[5, 5]), (7, 7, 7))
        rgba = np.zeros((2340, 1080, 4), np.uint8)
        rgba[..., 0], rgba[..., 2], rgba[..., 3] = 200, 10, 255   # red 200, blue 10
        data = (1080).to_bytes(4, 'little') + (2340).to_bytes(4, 'little') + (1).to_bytes(4, 'little') + (0).to_bytes(4, 'little') + rgba.tobytes()
        self.assertEqual(tuple(S.decode_raw(data)[0, 0]), (10, 0, 200), 'BGR')

    def test_a_wrong_size_or_format_is_refused(self):
        self.assertIsNone(S.decode_raw(self.raw(16, w=1080, h=2000)))
        self.assertIsNone(S.decode_raw(self.raw(16, fmt=4)))
        self.assertIsNone(S.decode_raw(b'12345'))

    def test_the_probe_prints_the_seconds_and_compares_the_pictures(self):
        class Dev:
            def __init__(self):
                self.t = 0.0
                self.png = np.full((2340, 1080, 3), 9, np.uint8)

            def capture(self, mode):
                self.t += 1.0 if mode == 'png' else 0.5
                return self.png.copy()
        dev = Dev()
        lines = []
        times = S.probe_capture(dev, say=lines.append, n=3, clock=lambda: dev.t)
        self.assertEqual(times, {'png': [1.0] * 3, 'raw': [0.5] * 3})
        self.assertIn('the same picture', lines[-1])


# ---------------------------------------------------------------------------------------------------------------- 7. the reading side of the live run 2, replayed
@unittest.skipUnless(HAVE_SI, 'local archive (phone/screenshots/si-1218) not present')
class ReplayOfLiveRun2(unittest.TestCase):
    """The saved frames of the live run 2 (39 of 206 looks), read again with the code of this work order. The hand reading is the operator's report and the frames (by eye, 2026-12-19)."""

    # wave, enemy, bar: (name, CD, HP, ATK, DEF, number of skill rows)
    HAND = {
        ('WAVE 2', 1, 1): ('崇宮真那', '1', '632兆', '1,472,329', '720,000,000', 4),
        ('WAVE 2', 1, 2): ('崇宮真那', '1', '694兆', '1,562,306', '720,000,000', 4),
        ('WAVE 3', 1, None): ('迎風逐戰・阿爾法與貝塔', '1', '578兆', '1,305,024', '620,000,000', 4),
        ('WAVE 4', 1, None): ('武裝機體序號5213', '2', '525兆', '2,472,305', '870,000,000', 4),
        ('WAVE 5', 1, None): ('部件・飛船', '2', '352兆', '1,595,374', '420,000,000', 4),
        ('WAVE 5', 2, None): ('部件・機翼', '2', '345兆', '1,564,273', '430,000,000', 4),
        ('WAVE 6', 1, None): (None, '1', '559兆', '1,398,541', '630,000,000', 4),   # the name is not recoverable: shown as read, flagged
        ('WAVE 7', 1, None): ('碧鉑鐳槍・萊昂內爾', '2', '704兆', '2,645,628', '950,000,000', 4),
        ('WAVE 8', 1, 1): ('鳶一折紙', '1', '641兆', '1,433,462', '770,000,000', 4),
        ('WAVE 8', 1, 2): ('鳶一折紙', '1', '682兆', '1,492,385', '770,000,000', 5),
    }

    @classmethod
    def setUpClass(cls):
        cls.waves = P.replay(SI / 'si2', 400, say=lambda *a: None)
        cls.cells = {}
        for w in cls.waves:
            for e in w['enemies']:
                for b in e['bars']:
                    cls.cells[(w['label'], e['index'], b['bar'])] = b

    def test_every_wave_from_2_to_8_with_numbers_name_def_cd_and_the_skills_of_every_bar(self):
        self.assertEqual(sorted(self.cells), sorted(self.HAND))
        for key, (name, cd, hp, atk, defense, rows) in self.HAND.items():
            b = self.cells[key]
            self.assertEqual((b['cd'], b['hp']['text'], b['atk']['text'], b['defense']['text']), (cd, hp, atk, defense), key)
            self.assertEqual(len(b['skills']), rows, key)
            self.assertTrue(all(not ph['skills'] for ph in b['phases']), key)
            if name is not None:
                self.assertEqual(b['name'], name, key)
            else:
                self.assertTrue(b['name'], 'a name is shown (the better of two readings)')
                self.assertTrue([f for f in b['stats_flags'] if f.startswith('name: captures disagree')], 'and it is flagged')

    def test_the_first_bar_of_two_bar_enemies_has_its_skills(self):
        for key, titles in ((('WAVE 2', 1, 1), ['【消水禁咒】', '【終結倒數】']), (('WAVE 8', 1, 1), ['【光之佑律】', '【消光禁咒】', '【終結倒數】'])):
            got = [s['title'] for s in self.cells[key]['skills']]
            for t in titles:
                self.assertIn(t, got, key)

    def test_the_repairs_of_finding_6(self):
        w3 = [s for s in self.cells[('WAVE 3', 1, None)]['skills']]
        self.assertEqual([s['title'] for s in w3][:2], ['【防禦盾 50%】', '【首消 ≥7 組屬性符石盾】'], '禦 and 屬 dropped in the titles: the known titles are taken')
        self.assertEqual(w3[1]['basis'], 'confirmed_by_known', '屬 dropped in the text, the rest agrees')
        w4 = [s['title'] for s in self.cells[('WAVE 4', 1, None)]['skills']]
        self.assertIn('【≥30連擊盾】', w4, 'the icon number 30 is not glued to the title')
        self.assertFalse([t for t in w4 if t.endswith('30')])
        w5 = [s['title'] for s in self.cells[('WAVE 5', 1, None)]['skills']]
        self.assertIn('【淨世】', w5, '凈 -> 淨')
        w8 = [s['title'] for s in self.cells[('WAVE 8', 1, 2)]['skills']]
        self.assertEqual(w8[0], '【首攻 CD1】', 'the title is the known one: 百 is not a word of the title')
        self.assertEqual(self.cells[('WAVE 8', 1, 1)]['skills'][0]['title'], '【減傷狀態】')
        self.assertFalse([f for f in self.cells[('WAVE 8', 1, 2)]['flags'] if 'icon' in f], 'the row without an icon is counted as such now')
        for b in self.cells.values():
            for s in b['skills']:
                self.assertFalse(re.search(r'[属内随凈减]', s['text'] + s['title']), (s['title'], s['text']))

    def test_the_last_view_of_a_list_is_cut_by_the_panel_except_before_a_bar_row(self):
        """`cut_below` on the last view of every recorded section: True for the last bar of an enemy (the text runs under the frame of the panel), False for bar 1 (a closed bar row follows)."""
        for key, b in self.cells.items():
            last = R.load(SI / 'si2' / 'frames' / b['frames'][-1])
            self.assertEqual(R.cut_below(last), key[2] in (None, 2), key)

    def test_what_the_tool_cannot_read_is_flagged_not_passed(self):
        """Every cell that differs from the hand reading carries a flag: the last row of each list (cut at the bottom in these frames) is `unverified` or `differs`, never `verified`."""
        for key, b in self.cells.items():
            last = b['skills'][-1]
            if last['title'] == '【終結倒數】' and '敵人倒數 2 回合後' not in last['text'] and not last['text'].startswith('• 敵人倒數'):
                self.assertNotEqual(last['basis'], 'confirmed_by_known', key)
                self.assertTrue(last['needs_look'], key)

    def test_the_outputs_are_written(self):
        out = Path(tempfile.mkdtemp(prefix='si97-'))
        S.write_outputs(out, 'replay', self.waves, ['replay'])
        md = (out / 'STAGE-INFO.md').read_text(encoding='utf-8')
        for label in ('WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'WAVE 7', 'WAVE 8'):
            self.assertIn(f'| {label} |', md)
        self.assertIn('| WAVE 2 | 崇宮真那 | 1 | 1 | 632兆 | 1,472,329 | 720,000,000 |', md)
        self.assertIn('| WAVE 8 | 鳶一折紙 [restored name] | 2 | 1 | 682兆 | 1,492,385 | 770,000,000 |', md)


@unittest.skipUnless(HAVE_SI, 'local archive (phone/screenshots/si-1218) not present')
class RecordedHandFrames(unittest.TestCase):
    """The operator's own frames of the same stage (h0 to h5)."""

    def test_boss_three_bar_rows_and_random_portraits_on_the_fixtures(self):
        boss = load_fix('h2-boss-three-bars')
        rows = [h for h in R.headers(boss) if h['kind'] == 'phase' and not h['expanded']]
        self.assertEqual(len(rows), 3)
        rnd = R.portraits(load_fix('h4-random-four-portraits'))
        self.assertEqual([(q['selected'], q['cut']) for q in rnd], [(True, False), (False, False), (False, False), (False, True)], 'the cut fourth portrait is found: BLOCKING as designed')
        reader = S.Reader([])
        self.assertEqual(reader.phase_number(boss, rows[0]['y']), 1)
        self.assertEqual([reader.phase_number(boss, h['y']) for h in rows], [1, 2, 3])

    def test_the_row_labels_boss_and_random_are_read_on_the_hand_frame(self):
        frame = R.load(SI / 'h1.png')
        reader = S.Reader([])
        labels = [reader.band_label(frame, b['y']) for b in R.bands(frame)]
        self.assertEqual(labels, ['BOSS', 'RANDOM'])

    def test_a_view_with_the_last_row_whole_reads_clean(self):
        """h1: the wave list scrolled up (what `peek_below` does): the last row 終結倒數 of WAVE 8 bar 2 reads right; the cut view of the live run read '≥ 消耗召師 10n%生命力'."""
        eng = R.new_engine()
        known = R.load_known(SEED)
        whole = R.frame_items(eng, R.load(SI / 'h1.png'), 0, 0)
        phases, skills, _ = R.skills_of(R.merge_items([[it for it in whole if it.y < 1700]]), known)
        last = (skills + [s for p in phases for s in p['skills']])[-1]
        self.assertEqual(last['title'], '【終結倒數】')
        self.assertEqual(last['basis'], 'confirmed_by_known', last['text_ocr'])
        cut = R.frame_items(eng, R.load(SI / 'si2/frames/067.png'), 0, 0)
        phases, skills, _ = R.skills_of(R.merge_items([cut]), known)
        last = (skills + [s for p in phases for s in p['skills']])[-1]
        self.assertNotEqual(last['basis'], 'confirmed_by_known', 'the cut view does not pass for the known text')
        self.assertTrue(last['needs_look'])


# ---------------------------------------------------------------------------------------------------------------- review 97, round 1
def expected_rows(stage, skip=('【十字盾4】',)):
    return [t for t in truth_of(stage) if t[3] not in skip]


def rows_of(data):
    rows = []
    for w in data['waves']:
        for e in w['enemies']:
            for b in e['bars']:
                for s in b['skills']:
                    rows.append((w['label'], b['name'], (b['bar'] or 1) - 1, s['title'], [ln['text'] for ln in s['lines']]))
    return rows


_RANGES = {}


def wave_action_ranges(make_stage):
    """[(label, first action, last action)] of every wave of a full walk: the inputs the Pilot had made when the wave was started and when it was finished."""
    if make_stage in _RANGES:
        return _RANGES[make_stage]
    stage = make_stage()
    marks = []
    real = S.Walker.read_wave

    def read_wave(self, label, shot):
        start = self.p.actions
        real(self, label, shot)
        marks.append((label, start, self.p.actions))
    with mock.patch.object(S.Walker, 'read_wave', read_wave):
        run_main(stage)
    _RANGES[make_stage] = marks
    return marks


class RestartInsideAWave(unittest.TestCase):
    """Review 97 High: after a stop in the middle of a wave, `--resume` reads THAT wave again from its start (its skill list put back to the top; a bar that was left open does not count), and
    a reading that holds a half-read wave is INCOMPLETE and refused by the play sheet until it is read in full."""

    def points(self, make_stage, labels):
        """Two stop points in each of the waves: in the middle and two inputs before its end (the bars, the rows of the second bar)."""
        out = []
        for label, a, b in wave_action_ranges(make_stage):
            if label in labels:
                out += [(label, (a + b) // 2), (label, b - 2)]
        return out

    def check_point(self, make_stage, label, k, want_code):
        stage = make_stage()
        code, out = run_main(stage, '--max-actions', str(k))
        self.assertEqual(code, S.EXIT_LIMIT, (label, k))
        data, md = outputs(out)
        self.assertIn('incomplete', data)
        self.assertTrue(any(b.startswith('INCOMPLETE') for b in data['blocking']))
        code2, _ = run_main(stage, '--resume', out=out)
        self.assertEqual(code2, want_code, (label, k))
        data2, md2 = outputs(out)
        self.assertNotIn('incomplete', data2, (label, k))
        self.assertEqual(rows_of(data2), expected_rows(stage), f'{label}: stop after {k} inputs, then --resume: every skill of every bar once')
        self.assertEqual([w['label'] for w in data2['waves']], [w.label for w in stage.waves], (label, k))
        for w in data2['waves']:
            for e in w['enemies']:
                self.assertTrue(e['bars'], (label, k, w['label']))
        for w in stage.waves:
            self.assertIn(f'| {w.label} |', md2, (label, k))
        self.assertEqual(stage.bad_taps, [])

    def stops_in(self, label, which):
        """Work order 98 (review round 1): the two stop points of a wave are two tests (`which` 0 = the middle, 1 = two inputs before the end): the same points as before, in tests that a shard can hold apart."""
        pts = self.points(live_shape, (label,))
        self.assertEqual(len(pts), 2)
        label, k = pts[which]
        with self.subTest(wave=label, actions=k):
            self.check_point(live_shape, label, k, S.EXIT_COUNT)   # RANDOM stays BLOCKING (exit 6), as designed

    def test_stops_inside_wave_2_of_the_live_shape_two_bars_middle(self):
        self.stops_in('WAVE 2', 0)

    def test_stops_inside_wave_2_of_the_live_shape_two_bars_near_the_end(self):
        self.stops_in('WAVE 2', 1)

    def test_stops_inside_wave_8_of_the_live_shape_two_bars_middle(self):
        self.stops_in('WAVE 8', 0)

    def test_stops_inside_wave_8_of_the_live_shape_two_bars_near_the_end(self):
        self.stops_in('WAVE 8', 1)

    def test_stops_inside_the_boss_of_the_live_shape_three_bars_middle(self):
        self.stops_in('BOSS', 0)

    def test_stops_inside_the_boss_of_the_live_shape_three_bars_near_the_end(self):
        self.stops_in('BOSS', 1)

    def demo_points(self, part):
        pts = self.points(T.demo_stage, ('WAVE 3', 'BOSS')) + [('WAVE 2', 16), ('WAVE 2', 19)]   # 16: the stop inside bar 2 of WAVE 2 that the review found wrong
        self.assertEqual(len(pts), 6)
        for label, k in pts[part * 2:part * 2 + 2]:
            with self.subTest(wave=label, actions=k):
                self.check_point(T.demo_stage, label, k, 0)

    def test_stops_inside_every_wave_of_the_demo_stage_wave_3(self):
        self.demo_points(0)

    def test_stops_inside_every_wave_of_the_demo_stage_boss(self):
        self.demo_points(1)

    def test_stops_inside_every_wave_of_the_demo_stage_wave_2(self):
        self.demo_points(2)

    def test_control_without_the_proof_the_same_stop_is_read_wrong(self):
        orig = S.Walker.list_at_top
        with mock.patch.object(S.Walker, 'list_at_top', lambda self, shot, force=False: orig(self, shot, False)):
            stage = T.demo_stage()
            code, out = run_main(stage, '--max-actions', '16')
            self.assertEqual(code, S.EXIT_LIMIT)
            code2, _ = run_main(stage, '--resume', out=out)
            data2, md2 = outputs(out)
        self.assertNotEqual(rows_of(data2), expected_rows(stage), 'the old restart lost rows of WAVE 2')

    def test_a_wave_found_open_is_put_back_to_its_top_by_a_proof_not_by_the_place_of_its_first_row(self):
        """The recorded views 028, 086, 088 and 184 have their first row at y 1551 to 1566: the old shortcut (first row at 1580 or less) took them for the top."""
        if HAVE_SI:
            for name in ('028', '086', '088', '184'):
                hs = [h for h in R.headers(R.load(SI / 'si2/frames' / f'{name}.png')) if R.INNER[1] <= h['y'] <= R.INNER[3]]
                self.assertLessEqual(hs[0]['y'], 1580, name)
        stage = T.demo_stage()
        w, out = T.make_walker(stage)
        calls = []
        real = S.Walker.to_wave_top
        with mock.patch.object(S.Walker, 'to_wave_top', lambda self, shot: calls.append(1) or real(self, shot)):
            w.run()
        self.assertEqual(len(calls), 1, 'only the wave that was found open (WAVE 1) is proven to be at its top; waves that the walk opens itself are not')

    def test_a_half_read_wave_in_a_reading_is_refused_by_the_play_sheet(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        stage = T.demo_stage()
        code, out = run_main(stage, '--max-actions', '24')
        data, _ = outputs(out)
        self.assertTrue(play_sheet.reading_problems(plan, data), 'a real stop is refused')
        # the same file with the marks removed: the second barrier looks at what the file holds
        bare = json.loads(json.dumps(data))
        bare['blocking'] = []
        del bare['incomplete']
        self.assertTrue([p for p in play_sheet.reading_problems(plan, bare) if 'only in part' in p], 'a wave with partial: true')
        for w in bare['waves']:
            w.pop('partial', None)
        bare['waves'][-1]['enemies'][0]['bars'] = []
        self.assertTrue([p for p in play_sheet.reading_problems(plan, bare) if 'enemy with no bar' in p], 'an enemy with no bar read')
        only_key = json.loads(json.dumps(data))
        only_key['blocking'] = []
        self.assertTrue([p for p in play_sheet.reading_problems(plan, only_key) if 'INCOMPLETE' in p], 'the key `incomplete` alone refuses')

    def test_the_blocks_of_a_wave_survive_a_resume(self):
        stage = live_shape()
        code, out = run_main(stage)
        self.assertEqual(code, S.EXIT_COUNT)
        progress = json.loads((out / 'progress.json').read_text(encoding='utf-8'))
        random = [w for w in progress['waves'] if w['label'] == 'RANDOM'][0]
        self.assertTrue(random['blocks'])
        self.assertEqual(S.wave_blocks([random]), random['blocks'])
        self.assertEqual(S.wave_blocks([random], ['RANDOM']), [])


class PeekBox(unittest.TestCase):
    """Review 97 Medium: the view `wave list up` must not read the closed wave rows under the open wave (the label of the next wave went into the last skill)."""

    def composite(self):
        """WAVE 3 (no bars: its row triangle is at x 99), last view, scrolled up by 252 px, with the closed rows BOSS and RANDOM of the recorded frame h1 under its list."""
        a, h = load_fix('w3-last-view-cut'), load_fix('h1-w8-end-whole')
        out = a.copy()
        out[985:1925 - 252] = a[985 + 252:1925]
        out[1925 - 252:1925] = h[1925 - 252:1925]
        return out

    def test_the_box_ends_above_the_next_wave_row(self):
        frame = self.composite()
        bands = [b['y'] for b in R.bands(frame) if not b['expanded']]
        self.assertEqual(len(bands), 2, 'BOSS and RANDOM show under the list')
        inner = R.peek_inner(frame, 252)
        self.assertLess(inner[3], min(bands))
        self.assertEqual(inner[1], 1278)
        self.assertEqual(R.peek_inner(load_fix('c0-wave3-open-rule-hidden'), 252)[3], R.INNER[3] - 252 + 40, 'no closed row under the list: the box ends 40 px under the moved bottom')

    def test_the_label_of_the_next_wave_is_not_a_line_of_the_last_skill(self):
        eng = R.new_engine()
        known = R.load_known(SEED)
        frame = self.composite()
        old = R.frame_items(eng, frame, 0, 0, None, (R.INNER[0], 1278, R.INNER[2], R.INNER[3]))   # the box of the first version of the peek: its bottom stayed at 1940
        self.assertTrue([it for it in old if it.text in ('BOSS', 'RANDOM') or (it.line and it.line.text in ('BOSS', 'RANDOM'))], 'control: the old box reads the labels')
        items = R.frame_items(eng, frame, 0, 0, None, R.peek_inner(frame, 252))
        texts = [it.text if it.kind != 'line' else it.line.text for it in items]
        self.assertFalse([t for t in texts if t in ('BOSS', 'RANDOM') or 'WAVE' in t], texts)
        phases, skills, flags = R.skills_of(R.merge_items([items]), known)
        last = (skills + [x for p in phases for x in p['skills']])[-1]
        self.assertEqual(last['title'], '【終結倒數】')
        self.assertNotIn('BOSS', last['text'])
        self.assertNotIn('RANDOM', last['text'])
        self.assertFalse([f for f in flags if f.startswith('note:')])

    def test_the_wave_with_bars_h1_without_the_hand_filter(self):
        eng = R.new_engine()
        frame = load_fix('h1-w8-end-whole')
        items = R.frame_items(eng, frame, 0, 0, None, R.peek_inner(frame, 252))
        texts = [it.text if it.kind != 'line' else it.line.text for it in items]
        self.assertFalse([t for t in texts if t in ('BOSS', 'RANDOM')], texts)
        phases, skills, flags = R.skills_of(R.merge_items([items]), R.load_known(SEED))
        self.assertFalse([f for f in flags if f.startswith('note:')], 'BOSS and RANDOM were notes of the bar')
        last = (skills + [x for p in phases for x in p['skills']])[-1]
        self.assertEqual(last['basis'], 'confirmed_by_known', last['text_ocr'])

    def test_the_walk_uses_that_box(self):
        stage = T.demo_stage()
        seen = []
        real = R.peek_inner
        with mock.patch.object(R, 'peek_inner', lambda f, s: seen.append(s) or real(f, s)):
            w, out, code = walk(stage)
        self.assertEqual(code, 0)
        self.assertTrue(seen)
        self.assertEqual(read_back(w), truth_of(stage))


class NameBasis(unittest.TestCase):
    """Review 97 Medium: a name has a basis like a skill text; only a name that IS a known name needs no look; out of sample the figure is measured on another stage."""

    def test_a_name_that_is_not_known_is_marked_in_the_table_and_in_the_list_for_the_eye(self):
        self.assertEqual(R.known_name('孤寂心·華霜婷', R.load_names(S.NAMES))[2], 'unverified')
        self.assertEqual(R.known_name('一折', [])[2], 'unverified')
        waves = [dict(label='WAVE 1', enemies=[dict(index=1, flags=[], bars=[dict(bar=None, name='孤寂心·華霜婷', name_basis='unverified', cd='1', hp=dict(text='282兆', value=1), atk=dict(text='727,396', value=1),
                                                                                  defense=dict(text='510,000,000', value=1), stats_flags=[], flags=['unverified name: needs a look (no known name for it)'],
                                                                                  phases=[], skills=[])])])]
        md = S.markdown('x', waves, [])
        self.assertIn('孤寂心·華霜婷 [unverified name]', md)
        self.assertIn('| CHECK |', md)
        self.assertTrue([i for i in S.needs_look(waves) if 'unverified name' in i['what']])

    def test_the_replay_of_run_2_with_an_empty_name_list_marks_every_name(self):
        if not HAVE_SI:
            self.skipTest('local archive (phone/screenshots/si-1218) not present')
        waves = P.replay(SI / 'si2', 400, names=[], say=lambda *a: None)
        for w in waves:
            for e in w['enemies']:
                for b in e['bars']:
                    self.assertEqual(b['name_basis'], 'unverified', w['label'])
                    self.assertTrue([f for f in b['flags'] if f.startswith('unverified name')], (w['label'], b['name']))
        names = {w['label']: w['enemies'][0]['bars'][0]['name'] for w in waves}
        self.assertEqual(names['WAVE 3'], '迎風逐·阿爾法與貝塔', 'wrong (戰 dropped) and no longer unmarked')
        self.assertEqual(names['WAVE 8'], '一折')

    def test_out_of_sample_names_of_the_stage_of_diva(self):
        """Names of ANOTHER stage (為歌姬獻上喝采 地獄級, hand reading `diva/STAGE-INFO.md`, frames `diva/hl`), read with the name list of this stage: 6 of the 8 frames give the hand name (the
        script folded), 2 do not (a dropped 鳴 and a dropped 誘); none is `known`, none is restored to a wrong name, all 8 are marked unverified."""
        D = SHOTS / 'diva' / 'hl'
        if not (D / 'b01.png').is_file():
            self.skipTest('local archive (phone/screenshots/diva) not present')
        hand = {'b01': '萌龍響樂‧卑彌呼', 'c02': '體鳴清脆‧鐵片琴', 'd01': '邦德思基', 'd07': '魅魔奏音‧艾莉亞', 'd10': '歌姬‧誘宵美九', 'd31724': '孤寂心‧華霜婷', 'd51633': '空靈音色‧言洛語', 'e21793': '歌姬‧誘宵美九'}
        names = R.load_names(S.NAMES)
        eng = R.new_engine()
        right = []
        for key, want in hand.items():
            f = R.load(D / f'{key}.png')
            st = R.parse_sticky(R.ocr_panel(eng, f), f)
            got, note, basis = R.known_name(st['name'], names)
            self.assertEqual(basis, 'unverified', (key, st['name']))
            self.assertEqual(got, st['name'])
            if R.norm(got) == R.norm(want):
                right.append(key)
        self.assertEqual(sorted(right), ['b01', 'd01', 'd07', 'd10', 'd31724', 'd51633'], 'the two misses are c02 (體清脆) and e21793 (歌姬‧宵美九)')

    def test_the_names_of_this_stage_are_in_sample(self):
        """The 10 known names are the hand names of the stage of run 2: the "9 of 10 names" of the first report is in sample."""
        text = (HERE / 'stage_names.json').read_text(encoding='utf-8')
        self.assertIn('hand reading 2026-12-18', text)
        self.assertEqual(len(R.load_names(S.NAMES)), 10)


class LateFrame(unittest.TestCase):
    """Review 97 Low: the age is examined once more after the guard and `expect` (the last check before the SEND line)."""

    def test_a_frame_that_turns_too_old_before_the_send_is_retaken(self):
        clock = Clock()
        with mock.patch.object(S, 'time', types.SimpleNamespace(monotonic=clock.monotonic, perf_counter=clock.perf_counter, sleep=clock.sleep)):
            stage = T.demo_stage()
            p = S.Pilot(T.SimDevice(stage), tempfile.mkdtemp(prefix='si97-'), settle=0, gap=0)
            slow = [True]

            def expect(frame):   # the read of the frame takes long the first time
                if slow[0]:
                    slow[0] = False
                    clock.t += 1.25
                return True
            p.look()
            p.swipe(540, 1290, 540, 1790, 600, 'warm')
            p.tap('header', 300, 1745, 'test', expect=expect)
            text = (p.out / 'taps.log').read_text(encoding='utf-8')
            self.assertIn('RETAKE', text)
            ages = [float(m[1]) for ln in text.splitlines() if ln.startswith('SEND') for m in re.finditer(r'([\d.]+) s old', ln)]
            self.assertTrue(ages and all(a <= 1.2 for a in ages), ages)



# Work order 98 (review round 1): how the 77 tests are shared over the 11 shards of docs/shared-harness/shard_unittest.py. Measured in ONE process, one test at a time (jobs 1, busy machine, seconds; the full table
# is in the report): the stop-and-resume walks of RestartInsideAWave were 4 tests of 51 to 77 s (each stops the walk at 2 to 6 points of a stage and reads it again from the start: no shared setup, no cache can
# help); they are now 9 tests of 20 to 38 s with the SAME stop points. Shape (21 s) and ReplayOfLiveRun2 (4.5 s) have a setUpClass that a split by position paid in every shard that held one of their tests: a
# class is kept together so that it is paid once. About 45 s per shard at most in that measure (the runner at below-normal priority was 1.8 to 2.2 times slower in the runs of the report: 50 to 90 s).
R_ = 'RestartInsideAWave.'
SHARD_GROUPS = [
    [R_ + 'test_stops_inside_the_boss_of_the_live_shape_three_bars_near_the_end'],
    [R_ + 'test_stops_inside_the_boss_of_the_live_shape_three_bars_middle', R_ + 'test_a_half_read_wave_in_a_reading_is_refused_by_the_play_sheet'],
    [R_ + 'test_stops_inside_wave_8_of_the_live_shape_two_bars_middle', R_ + 'test_control_without_the_proof_the_same_stop_is_read_wrong'],
    [R_ + 'test_stops_inside_wave_8_of_the_live_shape_two_bars_near_the_end', R_ + 'test_a_wave_found_open_is_put_back_to_its_top_by_a_proof_not_by_the_place_of_its_first_row'],
    [R_ + 'test_stops_inside_wave_2_of_the_live_shape_two_bars_middle'],
    [R_ + 'test_stops_inside_wave_2_of_the_live_shape_two_bars_near_the_end', R_ + 'test_stops_inside_every_wave_of_the_demo_stage_wave_3'],
    [R_ + 'test_stops_inside_every_wave_of_the_demo_stage_boss', R_ + 'test_the_blocks_of_a_wave_survive_a_resume'],
    [R_ + 'test_stops_inside_every_wave_of_the_demo_stage_wave_2', 'AgeRule', 'NameBasis', 'PeekBox'],
    ['Shape', 'FalseStop', 'ReplayOfLiveRun2'],
    ['Stops'],
    ['Scroll', 'CaptureRule', 'NamesAndText', 'RawCapture', 'RecordedHandFrames', 'LateFrame'],
]


if __name__ == '__main__':
    unittest.main()
