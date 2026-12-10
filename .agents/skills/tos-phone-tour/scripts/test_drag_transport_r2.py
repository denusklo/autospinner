"""Work order 58 round 2 (review 58 M1, M3, L3): self-test of the phone's sleep loop, phone-side release, cut writes.
Offline, fake clock, no ADB, no touch."""
from contextlib import ExitStack, contextmanager
import os
from shutil import which
import subprocess
import time
import unittest
from unittest.mock import Mock, patch

import drag
import touch_profile as tp
from test_guards import Clock
import test_drag_transport as base
from test_drag_transport import OK_STATS, LONG, USB, WIFI, no_profile_env, snake


class SelfTest(unittest.TestCase):
    """M1: the phone's sleep loop is timed before the first device drag."""
    def setUp(self):
        self.stack = ExitStack(); self.addCleanup(self.stack.close)
        self.stack.enter_context(no_profile_env()); drag.CHECKED.clear(); self.addCleanup(drag.CHECKED.clear)
        self.far = time.monotonic() + 1000

    def run_check(self, stats=None, error=None, profile=tp.WIFI_HOLD, adb=WIFI):
        with patch.object(drag, 'pacer_test', side_effect=error, return_value=stats or OK_STATS) as test:
            return drag.ensure_schedule(adb, profile, self.far), test

    def test_good_phone_passes_once_and_measures_the_overhead(self):
        overhead, test = self.run_check()
        self.assertEqual(overhead, 3.0); self.assertEqual(drag.schedule_mode(WIFI), 'device')
        self.assertEqual(test.call_args.args[1:], (drag.PACER_CHECK_PAUSE_MS, drag.PACER_CHECK_LINES))
        self.assertEqual(test.call_args.args[0][:4], WIFI + ['shell'])
        overhead, test = self.run_check(); self.assertEqual(overhead, 3.0); test.assert_not_called()   # once per serial
        overhead, test = self.run_check(adb=['adb', '-s', '10.0.0.9:5555']); test.assert_called_once()  # another phone

    def test_usb_and_host_mode_never_run_it(self):
        overhead, test = self.run_check(adb=USB); self.assertIsNone(overhead); test.assert_not_called()
        with patch.dict(os.environ, TOS_DRAG_SCHEDULE='host'):
            overhead, test = self.run_check(); self.assertIsNone(overhead); test.assert_not_called()

    def test_failed_check_falls_back_to_host_in_auto_mode(self):
        bad = dict(OK_STATS, gap_ms_median=2.0, gap_ms_min=0.0, overhead_ms_median=-28.0)   # sleep did not wait
        for stats, error in ((bad, None), (dict(OK_STATS, overhead_ms_median=7.0), None), (None, OSError('adb gone')),
                             (None, ValueError('Expected 30 stamped lines, got 0'))):
            drag.CHECKED.clear()
            overhead, _ = self.run_check(stats, error)
            self.assertIsNone(overhead, (stats, error))
            self.assertEqual((drag.schedule_mode(WIFI), drag.maatouch_command(WIFI)), ('host', drag.MAATOUCH))
            self.assertEqual(drag.CHECKED[tuple(WIFI)][0], 'host'); self.assertTrue(drag.CHECKED[tuple(WIFI)][1])

    def test_explicit_device_mode_refuses_instead_of_falling_back(self):
        with patch.dict(os.environ, TOS_DRAG_SCHEDULE='device'):
            with self.assertRaisesRegex(drag.GuardRefusal, 'Device schedule refused'):
                self.run_check(dict(OK_STATS, gap_ms_median=2.0, overhead_ms_median=-28.0))
            drag.CHECKED.clear()
            with self.assertRaises(drag.GuardRefusal): self.run_check(None, OSError('adb gone'))

    def test_limit_depends_on_the_profile(self):
        overhead, _ = self.run_check(dict(OK_STATS, overhead_ms_median=7.0), profile=tp.CONSERVATIVE)   # 7 <= 15 / 2
        self.assertEqual(overhead, 7.0)
        drag.CHECKED.clear()
        overhead, _ = self.run_check(dict(OK_STATS, overhead_ms_median=7.0), profile=tp.WIFI_HOLD)      # 7 > 12 / 2
        self.assertIsNone(overhead)

    def test_not_enough_time_for_the_self_test_falls_back(self):
        with patch.object(drag, 'pacer_test') as test:
            self.assertIsNone(drag.ensure_schedule(WIFI, tp.WIFI_HOLD, time.monotonic() + 5))
        test.assert_not_called(); self.assertEqual(drag.schedule_mode(WIFI), 'host')

    # Work order 60: no wall clock. The sink stamps with a VIRTUAL clock: every line costs 1 ms, and a sleep that really
    # waits is replaced by a line "t<seconds>" that the sink adds to the clock. The real pacer loop text (case, read, echo)
    # still runs in bash; only the wait is virtual, so the verdict does not depend on how fast the host forks `date`.
    VIRTUAL_SINK = ('{ now=0; while IFS= read -r l; do case $l in t*) a=${l#t}; now=$((now + 10#${a#*.}));; '
                    '*) now=$((now + 1)); echo $l $((now * 1000000));; esac; done; }')

    def virtual_stats(self, sleep_word):
        loop = drag.PACER_LOOP.replace('sleep ${l#s}', sleep_word)
        self.assertNotEqual(loop, drag.PACER_LOOP)
        argv = [which('bash'), '--noprofile', '--norc', '-c', loop + ' | ' + self.VIRTUAL_SINK]
        return drag.pacer_test(argv, drag.PACER_CHECK_PAUSE_MS, drag.PACER_CHECK_LINES)

    @unittest.skipUnless(which('bash'), 'needs bash')
    def test_a_sleep_that_does_not_wait_cannot_pass_the_check(self):
        waits = self.virtual_stats('echo t${l#s}')        # a phone whose sleep waits (virtual): the check passes
        self.assertEqual(waits['gap_ms_median'], drag.PACER_CHECK_PAUSE_MS + 1)
        lazy = self.virtual_stats('true ${l#s}')          # a phone whose sleep does nothing
        self.assertEqual(lazy['gap_ms_median'], 1.0)
        self.assertLess(lazy['gap_ms_median'], 0.9 * drag.PACER_CHECK_PAUSE_MS)
        self.assertGreaterEqual(waits['gap_ms_median'], 0.9 * drag.PACER_CHECK_PAUSE_MS)
        # and the real check refuses on it: ensure_schedule falls back to the host schedule and says why
        for stats, mode in ((lazy, 'host'), (waits, 'device')):
            drag.CHECKED.clear()
            with patch.object(drag, 'pacer_test', return_value=stats):
                drag.ensure_schedule(WIFI, tp.WIFI_HOLD, self.far)
            self.assertEqual(drag.CHECKED[tuple(WIFI)][0], mode)
            if mode == 'host': self.assertIn('does not wait', drag.CHECKED[tuple(WIFI)][1])


class DeviceSendReview(base.DeviceSend):
    """M1 and M3 and L3 on send_once. The inherited tests run again with the same fixture."""
    def test_self_test_runs_once_and_the_log_says_the_up_is_an_estimate(self):
        a, writes, logs, clock, error = self.drag(WIFI, path=LONG)
        self.assertIsNone(error); self.selftest.assert_called_once(); self.assertEqual(a.overhead_ms, 3.0)
        audit = next(l for l in logs if 'profile=' in l)
        self.assertIn('up_confirmed=False', audit); self.assertIn('overhead_ms=3.0', audit)

    def test_failed_self_test_uses_the_host_schedule(self):
        self.selftest.return_value = dict(OK_STATS, gap_ms_median=1.0, overhead_ms_median=-29.0)
        a, writes, logs, clock, error = self.drag(WIFI, path=LONG)
        self.assertIsNone(error); self.assertEqual(a.schedule, 'host'); self.assertFalse(a.release_scheduled)
        self.assertEqual(writes[-1][1], b'u 0\nc\n'); self.assertTrue(all(len(w[1]) < 30 for w in writes))
        self.assertNotIn('up_confirmed', next(l for l in logs if 'profile=' in l))

    def test_explicit_device_with_a_failed_self_test_does_not_touch(self):
        self.selftest.side_effect = OSError('adb gone')
        with patch.dict(os.environ, TOS_DRAG_SCHEDULE='device'):
            a, writes, logs, clock, error = self.drag(WIFI, path=LONG)
        self.assertIsInstance(error, drag.GuardRefusal); self.assertFalse(a.down); self.assertEqual(writes, [])

    def test_a_device_drag_longer_than_the_move_time_is_refused_before_touch(self):
        self.selftest.return_value = dict(OK_STATS, overhead_ms_median=5.9)
        a, writes, logs, clock, error = self.drag(WIFI, path=snake(59))
        self.assertIsInstance(error, drag.GuardRefusal); self.assertRegex(str(error), 'longer than the 5 s move time')
        self.assertFalse(a.down); self.assertEqual(writes, [])
        a, writes, logs, clock, error = self.drag(WIFI, path=snake(20))   # a short one is fine
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0)

    def test_the_wait_for_the_up_uses_the_measured_overhead(self):
        self.selftest.return_value = dict(OK_STATS, overhead_ms_median=5.0)
        a, writes, logs, clock, error = self.drag(WIFI, path=LONG)
        pts = list(tp.points(LONG, tp.WIFI_HOLD)); chunks, end_ms, sleeps = drag.device_chunks(pts, tp.WIFI_HOLD)
        self.assertGreaterEqual(clock.now - writes[0][0], end_ms / 1000 + sleeps * 0.005 + 0.3 - 1e-6)

    def drag_with_short_write(self, which_write):
        clock = Clock(); writes = []; stream = Mock(returncode=0); count = [0]
        def write(data):
            count[0] += 1; writes.append(bytes(data))
            return len(data) - 3 if count[0] == which_write else len(data)
        stream.stdin.write.side_effect = write
        @contextmanager
        def touch(*args): yield stream
        a = drag.Attempt()
        with ExitStack() as st:
            m = lambda obj, name, *new, **kw: st.enter_context(patch.object(obj, name, *new, **kw))
            m(drag, 'time', clock); m(drag, 'device_ready'); m(drag, 'capture_ready')
            m(drag, 'capture_raw', return_value=self.raw)
            m(drag, 'maatouch_stream', touch); m(drag, 'observe_board'); m(drag, 'capture_png', side_effect=lambda *_: self.png())
            m(drag, 'native_board_digest', return_value=b'0' * 64)
            with self.assertRaises(OSError):
                drag.send_once(WIFI, LONG, drag.board(self.frame), self.run / f'g{which_write}.raw', a, log=lambda *_: None)
        return a, writes

    def test_a_cut_last_chunk_is_not_followed_by_a_second_up(self):
        pts = list(tp.points(LONG, tp.WIFI_HOLD)); n = len(drag.device_chunks(pts, tp.WIFI_HOLD)[0])
        a, writes = self.drag_with_short_write(n)   # the write that carries the UP is cut
        self.assertEqual(a.exit_code(), 3); self.assertTrue(a.release_scheduled)
        self.assertEqual(len(writes), n)             # nothing after it: the phone's loop releases at its input end

    def test_a_cut_middle_chunk_still_ends_with_one_host_release(self):
        a, writes = self.drag_with_short_write(3)
        self.assertEqual(a.exit_code(), 3); self.assertFalse(a.release_scheduled)
        self.assertEqual(writes[-1], b'u 0\nc\n'); self.assertEqual(b''.join(writes).count(b'u 0\nc\n'), 1)


class PacerRelease(unittest.TestCase):
    """M3: the phone's loop releases a contact that is still down when its input ends."""
    def run_loop(self, data):
        if not which('bash'): self.skipTest('needs bash')
        done = subprocess.run([which('bash'), '--noprofile', '--norc', '-c', drag.PACER_LOOP], input=data,
                              stdout=subprocess.PIPE, timeout=120)
        return done.stdout.decode().split()

    def test_input_ends_after_a_down_releases_once(self):
        out = self.run_loop(b'd 0 1 2 100\nc\ns0.010\nm 0 3 4 100\nc\n')
        self.assertEqual(out.count('u'), 1); self.assertEqual(out[-3:], ['u', '0', 'c'])

    def test_a_complete_drag_gets_no_extra_release(self):
        out = self.run_loop(b'd 0 1 2 100\nc\ns0.010\nm 0 3 4 100\nc\nu 0\nc\n')
        self.assertEqual(out.count('u'), 1); self.assertEqual(out[-3:], ['u', '0', 'c'])

    def test_a_cut_line_is_dropped_and_the_contact_is_still_released(self):
        out = self.run_loop(b'd 0 1 2 100\nc\nm 0 3')   # the last line has no newline: never forwarded
        self.assertEqual(out, ['d', '0', '1', '2', '100', 'c', 'u', '0', 'c'])

    def test_a_down_up_down_without_the_last_up_is_released(self):
        out = self.run_loop(b'd 0 1 2 100\nc\nu 0\nc\nd 0 5 6 100\nc\n')
        self.assertEqual(out.count('u'), 2); self.assertEqual(out[-3:], ['u', '0', 'c'])

    def test_no_down_no_release(self):
        self.assertNotIn('u', self.run_loop(b's0.010\nm 0 3 4 100\nc\n'))


if __name__ == '__main__':
    unittest.main()
