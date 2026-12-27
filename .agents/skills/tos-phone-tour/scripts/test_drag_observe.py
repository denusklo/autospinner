"""Work order 48 (backlog A3): the post-release observer with saved arena frames and simulated timing. No ADB, no touch.

The frames come from phone/screenshots/arena-t1 (gate and last observed frame of real drags). A worktree has no
screenshots: set TOS_SHOTS to the main folder's phone/screenshots, otherwise these tests are skipped.
"""
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import drag
from test_guards import Clock

SHOTS = Path(os.environ.get('TOS_SHOTS') or Path(__file__).resolve().parents[4] / 'phone' / 'screenshots')
ARENA = SHOTS / 'arena-t1'
GATE = ARENA / 'drag-gate-1796747254621394600.raw'
POST = ARENA / 'drag-gate-1796747254621394600.post.raw'
RESULT = ARENA / 'c4.png'   # the Complete screen
ADB = ['adb', '-s', 'usb-serial']
RELEASE = 0.3   # the clock when the observer starts (release plus the 0.3 s sleep)


@unittest.skipUnless(GATE.is_file() and POST.is_file() and RESULT.is_file(), 'arena-t1 frames not found (set TOS_SHOTS)')
class ObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate = GATE.read_bytes()
        cls.final = POST.read_bytes()
        cls.before = drag.board(drag.raw_frame(cls.gate))
        full = cv2.imread(str(RESULT))
        cls.result = cv2.cvtColor(drag.fast_png(full), cv2.COLOR_BGR2RGB).tobytes()
        assert drag.changed_cells(cls.before, drag.board(drag.raw_frame(cls.final)))

    def middle(self, n):
        """A cascade step: the final board with a different set of cells still at the gate board (all distinct)."""
        a = np.frombuffer(self.gate, np.uint8).reshape(1170, 540, 3).copy()
        b = np.frombuffer(self.final, np.uint8).reshape(1170, 540, 3)
        for k in range(30):
            if (k * 7 + n * 13) % 5 < 2:   # varies with n
                x, y = k % 6, k // 6
                a[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90] = b[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90]
        return a.tobytes()

    def observe(self, frame_at, *, latency=0.7, hard=True, window=8.0):
        """frame_at(t) is the screen at t seconds on the simulated clock; a capture sees it when it starts."""
        clock = Clock(); clock.sleep(RELEASE)
        attempt = drag.Attempt(down=True)
        if hard: attempt.hard_deadline = clock.now + drag.OBSERVE_MAX_SECONDS

        def check_output(cmd, timeout):
            self.assertEqual(cmd[:4], ADB + ['exec-out'])
            frame = frame_at(clock.now)
            if latency > timeout:
                clock.sleep(timeout); raise subprocess.TimeoutExpired(cmd, timeout)
            clock.sleep(latency); return frame
        deadline = clock.now + window
        with patch.object(drag, 'time', clock), patch.object(drag, 'capture_ready'), patch.object(drag.sp, 'check_output', check_output), patch.object(drag, 'take_frame', check_output):
            try:
                drag.observe_board(ADB, self.before, (), attempt, deadline)
                error = None
            except (drag.ObservationExpired, subprocess.TimeoutExpired) as caught:
                error = caught
        return attempt, error, clock.now

    def test_short_animation_confirms(self):
        a, error, end = self.observe(lambda t: self.final if t > 2.0 else self.before_raw())
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0); self.assertGreaterEqual(a.stable_s, 1)

    def before_raw(self): return self.gate

    def test_long_combo_animation_outlasts_the_old_window(self):
        # The board changes every 1.5 s until 14 s after the release, then rests: the old fixed 8 s window gave exit 3.
        def screen(t):
            if t < 0.5: return self.gate
            if t < 14.0: return self.middle(int(t / 1.5))
            return self.final
        a, error, _ = self.observe(screen, hard=False)
        self.assertIsInstance(error, drag.ObservationExpired); self.assertEqual(a.exit_code(), 3)
        a, error, end = self.observe(screen)
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0); self.assertGreaterEqual(a.stable_s, 1)
        self.assertGreater(end, 14.0); self.assertLess(end, drag.OBSERVE_MAX_SECONDS)

    def test_slow_capture_confirms(self):
        # A capture takes 2 s (slow Wi-Fi): two fresh frames of the same board are still 1 s apart.
        a, error, _ = self.observe(lambda t: self.final if t > 1.0 else self.gate, latency=2.0)
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0)

    def test_capture_cut_short_by_the_window_is_an_expired_window(self):
        # Before: subprocess.TimeoutExpired of a few ms, logged as a failed capture. Now: the window expired.
        a, error, _ = self.observe(lambda t: self.middle(int(t * 10)), latency=0.9, hard=False)
        self.assertIsInstance(error, drag.ObservationExpired); self.assertEqual(a.exit_code(), 3)

    def test_result_screen_is_a_changed_stable_scene(self):
        a, error, _ = self.observe(lambda t: self.result if t > 1.5 else self.gate)
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0)

    def test_next_wave_after_a_long_animation(self):
        # The cascade runs 9 s, then the scene (new wave, different board) rests.
        def screen(t):
            if t < 9.0: return self.middle(int(t / 1.2))
            return self.result
        a, error, _ = self.observe(screen)
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0)

    def test_no_change_stays_uncertain_after_the_old_window(self):
        a, error, end = self.observe(lambda t: self.gate)
        self.assertIsInstance(error, drag.ObservationExpired); self.assertEqual(a.exit_code(), 3)
        self.assertFalse(a.saw_change); self.assertLessEqual(end, RELEASE + 8.0 + 1.0)

    def test_transient_change_that_returns_stays_uncertain(self):
        a, error, end = self.observe(lambda t: self.final if 1.0 < t < 2.2 else self.gate)
        self.assertIsInstance(error, drag.ObservationExpired); self.assertEqual(a.exit_code(), 3)
        self.assertLess(end, 13.0)   # the window grew only 6 s past the last movement

    def test_endless_animation_stops_at_the_hard_limit(self):
        a, error, end = self.observe(lambda t: self.middle(int(t * 3)), latency=0.5)
        self.assertIsInstance(error, drag.ObservationExpired); self.assertEqual(a.exit_code(), 3)
        self.assertLessEqual(end, RELEASE + drag.OBSERVE_MAX_SECONDS + 1.0)

    def test_noise_on_an_unchanged_board_does_not_hold_the_window_open(self):
        # Review r1 (Medium): a one-pixel flicker of the unchanged board, then an unrelated change at 12 s.
        flick = np.frombuffer(self.gate, np.uint8).copy().reshape(1170, 540, 3)
        flick[700, 100] ^= 1
        noisy = flick.tobytes()
        def screen(t):
            if t > 12.0: return self.final
            return noisy if int(t) % 2 else self.gate
        a, error, end = self.observe(screen)
        self.assertIsInstance(error, drag.ObservationExpired); self.assertEqual(a.exit_code(), 3)
        self.assertFalse(a.saw_change); self.assertLessEqual(end, RELEASE + 8.0 + 1.0)

    def test_png_window_does_not_grow_without_a_verified_change(self):
        a = drag.Attempt(down=True); a.hard_deadline = 30.0
        clock = Clock(); clock.sleep(RELEASE)
        digests = iter([bytes([48 + i % 10]) * 64 for i in range(1000)])   # the native board differs every probe
        with patch.object(drag, 'time', clock), patch.object(drag, 'capture_ready'),              patch.object(drag, 'native_board_digest', side_effect=lambda *_: next(digests)),              patch.object(drag, 'capture_png', side_effect=lambda *_: (clock.sleep(0.5), np.zeros((2340, 1080, 3), np.uint8))[1]),              patch.object(drag, 'ThreadPoolExecutor', clock.png_worker):
            with self.assertRaises(drag.ObservationExpired):
                drag.observe_board(['adb', '-s', '1.2.3.4:5555'], self.before, (), a, clock.now + 8.0,
                                   png_before=self.before, native_before=b'0' * 64)
        self.assertLessEqual(clock.now, RELEASE + 9.0)

    def test_observer_never_sends_input(self):
        with patch.object(drag.sp, 'Popen', side_effect=AssertionError('input')):
            a, error, _ = self.observe(lambda t: self.final)
        self.assertIsNone(error)


if __name__ == '__main__':
    unittest.main()
