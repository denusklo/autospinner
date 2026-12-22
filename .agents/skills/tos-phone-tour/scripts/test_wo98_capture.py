"""Work order 98 (issue 68): the capture kind, the equality of captures, and the probe of stage_info.py. No phone, no wall clock (a fake clock).

What is measured (2026-12-20, USB, the second supervised run; `live2-1218/fixtures-wo98/PROBE.txt`): a png capture took 1.19 to 1.33 s (mean 1.24 s), a raw capture 0.53 to 0.56 s. The age of a frame under an input is
counted from the START of its capture, so with png every input of that day was thrown away and retaken (the limit of 1.2 s is the reviewer's and stays). The old probe said "NOT the same picture" for a png frame
against a raw frame that was taken seven seconds later and compared the WHOLE frame (the animated HUD orb, the ability bar): that is an animation, not the format, and the walk never compares two kinds anyway.

The tests: (1) a raw frame decodes to the same pixels as the png frame (both header sizes); (2) a walk uses ONE kind (a device that changes its kind ends the walk); (3) equal captures of each kind are equal and a REAL change
is seen (a dialog that appears, a block that opens, the tolerance at its edge: 0.3 % of the panel pixels); (4) a raw device is classified and walked like a png device; (5) the probe: the screen and the score of every anchor,
10 captures of each kind, READY or NOT READY with every reason.
"""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest import mock

import cv2
import numpy as np

import sim_support as T
import stage_info as S
import stage_reader as R

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

HERE = Path(__file__).resolve().parent
SHOTS = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots')
HAVE = (SHOTS / 'relic9/p05.png').is_file() and (SHOTS / 'relic9/p06.png').is_file() and (SHOTS / 'stone-run/r2b/p0.png').is_file()


def canvas(tab='info'):
    """The stand-in frame (the anchors of 戰鬥準備 on black) with a texture in the panel, so that a dim or a block shows in the pixels that the walk compares."""
    f = T.demo_stage().canvas(tab)
    rng = np.random.default_rng(98)
    f[990:1950, 70:870] = rng.integers(60, 200, (960, 800, 3), dtype=np.uint8)
    return f


def gain(frame, g=1.05):
    """Another colour space is a gain on the colours, not an offset on the black: 5 % brighter."""
    return np.clip(frame.astype(np.float32) * g, 0, 255).astype(np.uint8)


def raw_bytes(frame, head=16, fmt=1):
    h, w = frame.shape[:2]
    rgba = np.dstack([cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), np.full((h, w, 1), 255, np.uint8)])
    header = np.array([w, h, fmt, 0][:head // 4], dtype='<u4').tobytes()
    return header + rgba.tobytes()


def png_bytes(frame):
    return cv2.imencode('.png', frame)[1].tobytes()


def panel_block(frame, side):
    """A copy of the frame with a bright side x side block in the middle of the panel."""
    f = frame.copy()
    f[1400:1400 + side, 300:300 + side] = 255
    return f


class Clock:
    def __init__(self):
        self.t = 100.0

    def monotonic(self):
        return self.t

    perf_counter = monotonic

    def sleep(self, s):
        self.t += s


class TheRawFrameIsTheSamePicture(unittest.TestCase):
    def test_both_header_sizes_decode_to_the_pixels_of_the_png(self):
        f = canvas()
        self.assertTrue((S.decode_raw(raw_bytes(f, 16)) == f).all())
        self.assertTrue((S.decode_raw(raw_bytes(f, 12)) == f).all(), 'Android 9 and before: a header of 12 bytes')
        self.assertTrue((cv2.imdecode(np.frombuffer(png_bytes(f), np.uint8), cv2.IMREAD_COLOR) == f).all())

    def test_a_wrong_size_or_format_is_not_a_frame(self):
        f = canvas()
        self.assertIsNone(S.decode_raw(raw_bytes(f, 16)[:-7]))
        self.assertIsNone(S.decode_raw(raw_bytes(f, 16, fmt=5)), 'BGRA or any other format is refused, not guessed')
        small = np.zeros((100, 100, 3), np.uint8)
        self.assertIsNone(S.decode_raw(raw_bytes(small, 16)))

    def adb(self, mode, frames):
        dev = S.AdbDevice.__new__(S.AdbDevice)
        dev.mode, dev.adb = mode, ['adb']
        it = iter(frames)

        def run(args, timeout):
            f = next(it)
            data = raw_bytes(f) if args[-1] == 'screencap' else png_bytes(f)
            return types.SimpleNamespace(stdout=data, stderr=b'', returncode=0)
        dev._run = run
        return dev

    def test_the_device_gives_the_same_pixels_in_both_kinds_and_names_its_kind(self):
        f = canvas()
        png, raw = self.adb('png', [f, f]), self.adb('raw', [f, f])
        self.assertEqual((png.kind, raw.kind), ('png', 'raw'))
        self.assertTrue((png.capture() == raw.capture()).all())
        self.assertTrue((png.capture('raw') == raw.capture('png')).all(), 'the probe asks for a kind by name')


class OneKindPerWalk(unittest.TestCase):
    class Dev:
        def __init__(self, kinds, frame):
            self.kinds, self.frame, self.n = list(kinds), frame, 0

        @property
        def kind(self):
            return self.kinds[min(self.n - 1, len(self.kinds) - 1)]

        def capture(self):
            self.n += 1
            return self.frame.copy()

    def pilot(self, dev):
        d = tempfile.mkdtemp(prefix='si98-')
        self.addCleanup(lambda: __import__('shutil').rmtree(d, True))
        p = S.Pilot(dev, d, settle=0, gap=0)
        self.addCleanup(p.close)
        return p

    def test_a_raw_device_is_looked_at_like_a_png_device(self):
        for kind in ('png', 'raw'):
            p = self.pilot(self.Dev([kind], canvas()))
            shot = p.look()
            self.assertEqual(shot.screen, 'wave_panel', kind)
            self.assertEqual(p._kind, kind)

    def test_a_device_that_changes_its_kind_ends_the_walk(self):
        p = self.pilot(self.Dev(['raw', 'png'], canvas()))
        with self.assertRaises(S.StopWalk) as ctx:
            p.look()
        self.assertEqual(ctx.exception.code, S.EXIT_ERROR)
        self.assertIn('capture kind changed from raw to png', ctx.exception.line)
        self.assertIn('nothing was sent', ctx.exception.line)

    def test_the_walk_never_asks_the_device_for_a_kind_by_name(self):
        src = (HERE / 'stage_info.py').read_text(encoding='utf-8')
        self.assertEqual(src.count('self.dev.capture('), 1, 'one place takes a capture of the walk: Pilot._capture')
        self.assertNotIn('capture(mode', src.split('class Pilot')[1].split('class Reader')[0])
        entry = (HERE / 'stage_entry.py').read_text(encoding='utf-8')
        self.assertNotIn('self.dev.capture(', entry)


class EqualMeansEqualAndAChangeIsSeen(unittest.TestCase):
    TOL = 0.003   # the rule of the walk: fewer than 0.3 % of the pixels of the panel (x 60-880, y 985-1958: 797,860 px) differ by more than 24 gray levels

    def decoded(self, frame, kind):
        return S.decode_raw(raw_bytes(frame)) if kind == 'raw' else cv2.imdecode(np.frombuffer(png_bytes(frame), np.uint8), cv2.IMREAD_COLOR)

    def test_the_same_screen_in_either_kind_is_equal(self):
        f = canvas()
        for kind in ('png', 'raw'):
            a, b = self.decoded(f, kind), self.decoded(f, kind)
            self.assertTrue(R.view_equal(a, b, tol=self.TOL), kind)

    def test_a_gain_of_the_colours_of_one_kind_still_makes_two_frames_of_that_kind_equal(self):
        """If the raw frame has another colour space than the png (a gain of 5 % on the colours), pairs of raw frames are still equal, and the anchors still read it (the gray NCC does not see a gain; the brightness
        test allows 12 %)."""
        f = canvas()
        shifted = gain(f)
        self.assertTrue(R.view_equal(shifted, shifted.copy(), tol=self.TOL))
        self.assertEqual(R.classify(shifted)[0], 'wave_panel')

    def test_the_tolerance_at_its_edge(self):
        f = canvas()
        self.assertTrue(R.view_equal(f, panel_block(f, 40), tol=self.TOL), '1,600 px = 0.2 % of the panel: still the same picture (noise of an animated edge)')
        self.assertFalse(R.view_equal(f, panel_block(f, 64), tol=self.TOL), '4,096 px = 0.5 %: a different picture')

    def test_a_row_that_opens_is_seen(self):
        f = canvas()
        self.assertFalse(R.view_equal(f, panel_block(f, 300), tol=self.TOL), 'a skill row that opens moves a block of the panel')
        for kind in ('png', 'raw'):
            self.assertFalse(R.view_equal(self.decoded(f, kind), self.decoded(panel_block(f, 300), kind), tol=self.TOL), kind)

    def test_a_dialog_that_appears_is_seen(self):
        f = canvas()
        dim = (f * 0.5).astype(np.uint8)
        box = f.copy()
        box[800:1500, 100:980] = 200
        for other in (dim, box):
            for kind in ('png', 'raw'):
                self.assertFalse(R.view_equal(self.decoded(f, kind), self.decoded(other, kind), tol=self.TOL), kind)
        # the pilot of the walk: the capture before an input must be two EQUAL frames, so a screen that changes between them is never still
        self.assertEqual(R.classify(dim)[0], 'unknown')

    @unittest.skipUnless(HAVE, 'local screenshot archive not present (set TOS_SHOTS)')
    def test_recorded_frames_both_kinds(self):
        a, b, dlg, prep = (R.load(SHOTS / n) for n in ('relic9/p05.png', 'relic9/p06.png', 'stone-run/r2b/p0.png', 'stone-run/r3w/p0.png'))
        for kind in ('png', 'raw'):
            ra, rb, rd, rp = (self.decoded(x, kind) for x in (a, b, dlg, prep))
            self.assertTrue(R.view_equal(ra, self.decoded(a, kind), tol=self.TOL), kind)
            self.assertFalse(R.view_equal(ra, rb, tol=self.TOL), f'{kind}: the list scrolled')
            self.assertFalse(R.view_equal(rp, rd, tol=self.TOL), f'{kind}: the dialog 背包上限已滿 appeared over 戰鬥準備')
            self.assertEqual(R.classify(ra)[0], R.classify(a)[0], kind)


class FakePhone:
    """capture(mode): the cost of each kind in fake seconds, a frame from `frames[mode]` (a function of the number of the capture)."""

    def __init__(self, clock, cost, frame_for):
        self.clock, self.cost, self.frame_for, self.n = clock, cost, frame_for, {'png': 0, 'raw': 0}
        self.mode = 'png'

    def capture(self, mode=None):
        mode = mode or self.mode
        self.clock.t += self.cost[mode]
        self.n[mode] += 1
        return self.frame_for(mode, self.n[mode])


class TheProbe(unittest.TestCase):
    def run_probe(self, cost, frame_for, n=10):
        clock = Clock()
        dev = FakePhone(clock, cost, frame_for)
        lines = []
        result = S.probe(dev, say=lines.append, n=n, clock=clock.monotonic)
        return result, lines, dev

    def test_the_day_of_the_second_live_run_png_too_slow_raw_ready(self):
        f = canvas()
        (ready, kind, reasons), lines, dev = self.run_probe({'png': 1.27, 'raw': 0.55}, lambda m, i: f.copy())
        text = '\n'.join(lines)
        self.assertEqual((dev.n['png'], dev.n['raw']), (10, 10), '10 captures of each kind')
        self.assertTrue(ready)
        self.assertEqual(kind, 'raw')
        self.assertIn('kind png: NOT usable', text)
        self.assertIn('over the age limit of 1.2 s', text)
        self.assertIn('kind raw: usable', text)
        self.assertTrue(lines[-1].startswith('READY: use --capture raw'), lines[-1])
        self.assertIn('screen: wave_panel', text)
        for a in R.anchors():
            self.assertIn(f'anchor {a["name"]}', text, 'the score of every anchor is printed')

    def test_both_kinds_fast_png_stays_the_default(self):
        f = canvas()
        (ready, kind, _), lines, _ = self.run_probe({'png': 0.6, 'raw': 0.5}, lambda m, i: f.copy())
        self.assertEqual((ready, kind), (True, 'png'))
        self.assertIn('the default (--capture png)', lines[-1])

    def test_a_screen_that_the_walk_does_not_start_on_is_not_ready_and_says_why(self):
        f = (canvas() * 0.5).astype(np.uint8)
        (ready, kind, reasons), lines, _ = self.run_probe({'png': 0.6, 'raw': 0.5}, lambda m, i: f.copy())
        self.assertFalse(ready)
        self.assertIsNone(kind)
        self.assertTrue(lines[-1].startswith('NOT READY'), lines[-1])
        self.assertIn('the screen is not one that the walk starts on', lines[-1])
        self.assertIn('not 戰鬥準備 (anchor', lines[-1])
        self.assertIn('screen: unknown', '\n'.join(lines))

    def test_a_screen_that_moves_is_not_ready(self):
        f = canvas()
        (ready, kind, reasons), lines, _ = self.run_probe({'png': 0.6, 'raw': 0.5}, lambda m, i: panel_block(f, 120 if i % 2 else 10))
        self.assertFalse(ready)
        self.assertIn('pairs of consecutive captures are the same picture', lines[-1])

    def test_an_offset_between_the_kinds_is_reported_and_does_not_stop_a_kind(self):
        """The raw frame has a constant colour offset against the png frame (another colour space). The probe prints it; each kind is judged on its own pairs, and the anchors read both."""
        f = canvas()
        shifted = gain(f)
        (ready, kind, _), lines, _ = self.run_probe({'png': 1.3, 'raw': 0.5}, lambda m, i: shifted.copy() if m == 'raw' else f.copy())
        line = next(l for l in lines if l.startswith('last png frame against the raw frame'))
        offset = eval(line.split('(B, G, R): ')[1])
        self.assertTrue(all(5.0 < v < 8.0 for v in offset), offset)
        self.assertGreater(float(line.split(': ')[1].split(' %')[0]), 5.0, 'many pixels differ by more than 8 levels over the whole frame ...')
        self.assertIn('in the part of the panel that the walk compares: the same picture', '\n'.join(lines), '... and the walk rule (24 levels) still calls it one picture')
        self.assertEqual(kind, 'raw')

    def test_an_animation_in_one_band_shows_in_the_bands_not_in_the_panel(self):
        """The difference that the first probe called 'not the same picture': a bright patch in the HUD that moves from capture to capture."""
        f = canvas()
        calls = []

        def frame_for(mode, i):
            calls.append(mode)
            g = f.copy()
            g[20:140, 600:1000] = 255 if len(calls) % 2 else 0   # the HUD orb and the menu: png and raw are taken one after the other, so the two kinds see the two phases
            return g
        (ready, kind, _), lines, _ = self.run_probe({'png': 0.6, 'raw': 0.5}, frame_for)
        text = '\n'.join(lines)
        self.assertTrue(ready, text)
        self.assertIn('in the part of the panel that the walk compares: the same picture', text)
        line = next(l for l in lines if l.startswith('last png frame against the raw frame'))
        self.assertIn('per band (top to bottom) [', line)
        bands = eval(line.split('per band (top to bottom) ')[1].split(' %')[0])
        self.assertGreater(bands[0], 0)
        self.assertEqual(bands[2:], [0.0] * 4, 'the difference sits in the top band only')

    def test_raw_that_is_not_the_png_picture_is_not_ready(self):
        """Review round 1 (Low): READY for raw uses the cross-kind result. A raw frame that differs from the png frame of the same moment in the panel (the colour limits were measured on png) is not usable."""
        f = canvas()
        other = panel_block(f, 120)
        (ready, kind, reasons), lines, _ = self.run_probe({'png': 1.3, 'raw': 0.5}, lambda m, i: other.copy() if m == 'raw' else f.copy())
        self.assertFalse(ready, lines[-1])
        self.assertIn('NOT the same picture in the part of the panel', lines[-1])
        (ready, kind, _), lines, _ = self.run_probe({'png': 0.6, 'raw': 0.5}, lambda m, i: other.copy() if m == 'raw' else f.copy())
        self.assertEqual(kind, 'png', 'png alone is fine and stays the default')

    def test_a_raw_capture_that_fails_does_not_end_the_probe(self):
        f = canvas()
        clock = Clock()

        class Dev(FakePhone):
            def capture(self, mode=None):
                if mode == 'raw':
                    raise S.StopWalk(S.EXIT_NOT_READY, 'the raw screenshot has an unknown format (123 bytes): use --capture png')
                return super().capture(mode)
        dev = Dev(clock, {'png': 0.6, 'raw': 0.5}, lambda m, i: f.copy())
        lines = []
        ready, kind, _ = S.probe(dev, say=lines.append, n=3, clock=clock.monotonic)
        self.assertEqual((ready, kind), (True, 'png'))
        text = '\n'.join(lines)
        self.assertIn('capture raw: FAILED', text)
        self.assertIn('kind raw: NOT usable: the capture failed', text)
        self.assertIn('screen: wave_panel', text)

    def test_one_failed_png_capture_makes_raw_not_usable(self):
        """Review 98 round 2, finding 3 (work order 115): with no png result raw was never compared with png, and the probe said READY for raw."""
        f = canvas()
        clock = Clock()

        class Dev(FakePhone):
            def capture(self, mode=None):
                if (mode or self.mode) == 'png' and self.n['png'] == 6:
                    self.n['png'] += 1
                    raise S.StopWalk(S.EXIT_NOT_READY, 'the png capture does not decode')
                return super().capture(mode)
        dev = Dev(clock, {'png': 0.6, 'raw': 0.5}, lambda m, i: f.copy())
        lines = []
        ready, kind, reasons = S.probe(dev, say=lines.append, n=10, clock=clock.monotonic)
        text = '\n'.join(lines)
        self.assertIn('capture png: FAILED', text)
        self.assertIn('kind raw: NOT usable: raw was not compared with png', text)
        self.assertFalse(ready, lines[-1])
        self.assertIsNone(kind)
        self.assertTrue(lines[-1].startswith('NOT READY'), lines[-1])
        self.assertNotIn('READY: use --capture raw', text)

    def test_probe_without_a_serial_is_a_clean_message(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TOS_SERIAL', None)
            with contextlib.redirect_stdout(buf):
                code = S.main(['--probe'])
        self.assertEqual(code, S.EXIT_NOT_READY)
        self.assertTrue(buf.getvalue().startswith('STOP '), buf.getvalue())
        self.assertNotIn('Traceback', buf.getvalue())

    def test_probe_capture_of_work_order_97_uses_the_same_comparison(self):
        f = canvas()
        clock = Clock()
        dev = FakePhone(clock, {'png': 1.2, 'raw': 0.55}, lambda m, i: f.copy())
        lines = []
        times = S.probe_capture(dev, say=lines.append, n=3, clock=clock.monotonic)
        self.assertEqual(times, {'png': [1.2] * 3, 'raw': [0.55] * 3})
        self.assertFalse(any('NOT the same: do not use' in l for l in lines))

    def test_main_probe_prints_ready_and_returns_0(self):
        f = canvas()
        clock = Clock()
        dev = FakePhone(clock, {'png': 1.27, 'raw': 0.55}, lambda m, i: f.copy())
        buf = io.StringIO()
        with mock.patch.object(S, 'time', types.SimpleNamespace(monotonic=clock.monotonic, perf_counter=clock.perf_counter, sleep=clock.sleep)), contextlib.redirect_stdout(buf):
            code = S.main(['--probe'], device=dev)
        self.assertEqual(code, 0)
        self.assertIn('READY: use --capture raw', buf.getvalue())

    def test_main_probe_returns_3_when_not_ready(self):
        clock = Clock()
        dev = FakePhone(clock, {'png': 1.27, 'raw': 0.55}, lambda m, i: np.zeros((2340, 1080, 3), np.uint8))
        buf = io.StringIO()
        with mock.patch.object(S, 'time', types.SimpleNamespace(monotonic=clock.monotonic, perf_counter=clock.perf_counter, sleep=clock.sleep)), contextlib.redirect_stdout(buf):
            code = S.main(['--probe'], device=dev)
        self.assertEqual(code, S.EXIT_UNKNOWN)
        self.assertIn('NOT READY', buf.getvalue())

    def test_the_probe_sends_no_input(self):
        f = canvas()
        clock = Clock()
        dev = FakePhone(clock, {'png': 1.0, 'raw': 0.5}, lambda m, i: f.copy())
        dev.tap = dev.swipe = lambda *a: self.fail('the probe sent an input')
        S.probe(dev, say=lambda *_: None, n=2, clock=clock.monotonic)


class TheAgeRuleIsUnchanged(unittest.TestCase):
    def test_the_limit_is_still_the_reviewers_1_2_seconds(self):
        self.assertEqual(S.MAX_AGE, 1.2)
        self.assertEqual(S.Pilot.max_age, 1.2)
        self.assertEqual(S.Pilot.send_age, 1.2)
        self.assertEqual(S.Pilot.fast_age, 1.2)

    def test_png_at_the_measured_1_24_seconds_is_retaken_and_raw_goes_through(self):
        """What the live run of 2026-12-20 saw: with a capture of 1.24 s every frame is too old at the input. With the raw capture of 0.55 s the same walk sends."""
        for cost, sends in ((1.24, False), (0.55, True)):
            clock = Clock()
            dev = types.SimpleNamespace(kind='png', sent=[])
            frame = canvas('team')

            def capture(cost=cost):
                clock.t += cost
                return frame.copy()
            dev.capture = capture
            dev.tap = lambda x, y, dev=dev: dev.sent.append((x, y))
            d = tempfile.mkdtemp(prefix='si98-')
            with mock.patch.object(S, 'time', types.SimpleNamespace(monotonic=clock.monotonic, perf_counter=clock.perf_counter, sleep=clock.sleep)):
                p = S.Pilot(dev, d, settle=0, gap=0)
                try:
                    p.tap('tab_info', 800, 945, 'test')   # on the tab 隊伍資訊: the one tap that the guard allows there
                except S.StopWalk as stop:
                    self.assertFalse(sends, stop.line)
                    self.assertIn(f'longer than {S.MAX_AGE} s', stop.line)
                finally:
                    p.close()
            self.assertEqual(bool(dev.sent), sends, cost)


if __name__ == '__main__':
    unittest.main()
