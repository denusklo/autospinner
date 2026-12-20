"""Work order 49: fast re-check after BACK, and --allow-wifi (no phone, no network, fake adb).

Needs the saved frames of cards-20261206-142416 (local archive, read from the main folder)."""
import subprocess
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scan_backpack as sb
from test_scan_backpack import ENOUGH_DISK, Base, CARDS, need_archive, png, read_image, stub_header, stub_recorder
from test_scan_backpack_46c import Scripted

IP = '192.168.1.50:5555'
FOCUS = b'  mWakefulness=Awake\n  mCurrentFocus=Window{1 u0 com.madhead.tos.zh/com.madhead.tos.Main}\n'


@need_archive
class FastRecheckAfterBack(Base):
    def setUp(self):
        super().setUp()
        self.grid = read_image(str(CARDS / '0001-grid.png'))
        self.clean = png(read_image(str(CARDS / '0001-detail.png')), 3)
        self.black = png(np.zeros_like(self.grid), 3)
        self.grid_png = png(self.grid, 3)
        self.sleeps = []

    def run_scan(self, backs):
        d = Scripted(self.grid, [self.clean], backs)
        marks = []
        real_back = d.back
        d.back = lambda: (marks.append(len(self.sleeps)), real_back())
        s = sb.Scanner(d, self.run_dir, None, sleep=self.sleeps.append, say=self.lines.append, recorder=stub_recorder,
                       header=stub_header(904), max_slots=1, free_space=ENOUGH_DISK)
        return s, d, marks

    def test_closing_animation_is_rechecked_at_0_4_s_not_2_s(self):
        s, d, marks = self.run_scan([[self.black, self.black, self.grid_png]])
        s.scan()
        waits = self.sleeps[marks[0]:]
        self.assertEqual(waits[:2], [sb.FAST_STEP, sb.FAST_STEP])
        self.assertTrue(any('after BACK: expected screen is back after about 0.8 s' in l for l in self.lines), self.lines)
        self.assertEqual([i[0] for i in d.inputs], ['swipe', 'press', 'back'])   # no extra input

    def test_the_60_s_bound_and_the_no_input_rule_are_unchanged(self):
        s, d, marks = self.run_scan([[self.black]])
        with self.assertRaisesRegex(sb.ScanStop, 'unexpected screen after BACK'):
            s.scan()
        waited = sum(self.sleeps[marks[0]:])
        self.assertAlmostEqual(waited, sb.WAIT_MAX, places=6)
        self.assertEqual([i[0] for i in d.inputs], ['swipe', 'press', 'back'])   # nothing sent while waiting
        self.assertTrue(any('waiting up to 60 s without any input' in l for l in self.lines))

    def test_other_waits_keep_the_2_s_step(self):
        s = sb.Scanner(Scripted(self.grid, [], []), self.run_dir, None, sleep=self.sleeps.append, say=self.lines.append, free_space=ENOUGH_DISK)
        s.dev.queue = [self.black, self.grid_png]
        self.assertIsNotNone(s.wait_for(sb.is_grid, 'test'))
        self.assertEqual(self.sleeps, [sb.WAIT_STEP, sb.WAIT_STEP])


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


class FakeAdb:
    """Stands in for subprocess.run. fail_input = (n, 'before'|'after'): the n-th input fails before it is delivered, or
    is delivered and the answer is lost (timeout). lost_after_input: the link drops after the first input.
    slow_from / slow: every capture from the n-th on moves the clock by `slow` seconds."""

    def __init__(self, frames, clock):
        self.frames, self.clock = frames, clock
        self.calls, self.inputs, self.state = [], [], 'grid'
        self.fail_input = None
        self.lost_after_input = False
        self.slow_from, self.slow = None, 0
        self.gate_slow = 0
        self.captures = 0
        self.lost = False

    def __call__(self, cmd, **kw):
        assert kw.get('timeout'), f'adb call without timeout: {cmd}'
        self.calls.append(cmd)
        done = lambda out: subprocess.CompletedProcess(cmd, 0, out, b'')   # noqa: E731
        if cmd[:2] == ['adb', 'devices']:
            return done(f'List of devices attached\n{IP}\tdevice\n\n'.encode())
        args = cmd[3:]
        if self.lost:
            raise subprocess.CalledProcessError(1, cmd, b'', b'error: device offline')
        if args[:1] == ['get-state']:
            return done(b'device\n')
        if args[:1] == ['shell'] and 'getprop' in args[1]:
            return done(b'Mi9TPro\nabc123\n')
        if args[:1] == ['shell'] and 'dumpsys' in args[1]:
            self.clock.t += self.gate_slow
            return done(FOCUS)
        if args[:1] == ['exec-out']:
            self.captures += 1
            if self.slow_from and self.captures >= self.slow_from:
                self.clock.t += self.slow
            return done(self.frames[self.state])
        self.inputs.append(args)               # an input: ['shell', 'input', kind, ...]
        n = len(self.inputs)
        if self.fail_input and self.fail_input[0] == n and self.fail_input[1] == 'before':
            raise subprocess.CalledProcessError(1, cmd, b'', b'error: closed')
        if args[2] == 'keyevent':
            self.state = 'grid'
        elif args[2] == 'swipe' and args[3:5] == args[5:7]:
            self.state = 'detail'
        if self.fail_input and self.fail_input[0] == n:   # delivered, the answer never came back
            raise subprocess.TimeoutExpired(cmd, kw['timeout'])
        if self.lost_after_input:
            self.lost = True
        return done(b'')


@need_archive
class WifiDevice(Base):
    def setUp(self):
        super().setUp()
        grid = png(read_image(str(CARDS / '0001-grid.png')), 3)
        detail = png(read_image(str(CARDS / '0001-detail.png')), 3)
        self.clock = Clock()
        self.adb = FakeAdb(dict(grid=grid, detail=detail), self.clock)
        for target in (patch.object(sb.subprocess, 'run', self.adb), patch('drag.capture_ready')):
            target.start()
            self.addCleanup(target.stop)

    def device(self, **kw):
        return sb.Device(IP, allow_wifi=True, clock=self.clock, **kw)

    def scan(self, **kw):
        return sb.Scanner(self.device(**kw), self.run_dir, None, sleep=lambda s: None, say=self.lines.append, recorder=stub_recorder,
                          header=stub_header(904), max_slots=1, free_space=ENOUGH_DISK)

    def kinds(self):
        return [i[2] for i in self.adb.inputs]

    def test_serial_must_be_a_pinned_ip_and_port(self):
        for bad in ('R58M123ABC', '192.168.1.50', '192.168.1.300:5555', '192.168.1.50:0', '192.168.1.50:70000',
                    'adb-x._adb-tls-connect._tcp', 'emulator-5554'):
            with self.subTest(bad), self.assertRaises(sb.ScanStop):
                sb.Device(bad, allow_wifi=True)
        with patch.dict('os.environ', {}, clear=True), self.assertRaisesRegex(sb.ScanStop, 'TOS_SERIAL'):
            sb.Device(None, allow_wifi=True)
        self.assertEqual(self.device().serial, IP)

    def test_without_the_flag_a_wifi_serial_is_still_refused(self):
        with patch('inventory.subprocess.check_output', return_value=b'unknown'):
            with self.assertRaisesRegex(ValueError, 'not USB'):
                sb.Device(IP).start_checks()
        self.assertFalse(sb.Device('R58M123ABC').allow_wifi)

    def test_start_states_the_transport_and_needs_a_ready_listed_device(self):
        self.scan().start()
        self.assertTrue(any(line.startswith('transport: Wi-Fi ' + IP) for line in self.lines), self.lines)
        offline = subprocess.CompletedProcess([], 0, b'List of devices attached\n' + IP.encode() + b'\toffline\n', b'')
        with patch.object(sb.subprocess, 'run', lambda cmd, **kw: offline):
            with self.assertRaisesRegex(sb.ScanStop, 'offline'):
                self.device().start_checks()

    def test_every_adb_call_has_a_timeout_and_one_atomic_command_per_input(self):
        result = self.scan().scan()           # FakeAdb asserts a timeout on each call
        self.assertEqual(result['new'], 1)
        self.assertEqual(self.kinds(), ['swipe', 'swipe', 'keyevent'])
        press = [i for i in self.adb.inputs if i[2] == 'swipe' and i[3:5] == i[5:7]]
        self.assertEqual(len(press), 1)
        self.assertEqual(press[0][7], str(sb.GEO['press_ms']))   # x y x y duration in ONE command
        self.assertEqual(len(press[0]), 8)

    def test_slow_capture_stops_before_the_next_input(self):
        self.adb.slow_from, self.adb.slow = 5, sb.WIFI_CAPTURE_LIMIT + 1   # the first capture after the long press
        with self.assertRaisesRegex(sb.ScanStop, 'capture took'):
            self.scan().scan()
        self.assertEqual(self.kinds(), ['swipe', 'swipe'])       # no BACK after the slow frame

    def test_a_capture_within_the_limit_is_fine(self):
        self.adb.slow_from, self.adb.slow = 1, sb.WIFI_CAPTURE_LIMIT - 1
        self.assertEqual(self.scan().scan()['new'], 1)

    def test_connection_lost_between_the_gate_and_the_input_stops_and_never_retries(self):
        self.adb.fail_input = (2, 'before')     # the long press: the gate (dumpsys) passed, the input call fails
        with self.assertRaisesRegex(sb.ScanStop, 'not sent again'):
            self.scan().scan()
        self.assertEqual(self.kinds(), ['swipe', 'swipe'])       # to-top swipe and ONE press attempt, no repeat, no BACK
        self.assertEqual(sum(c[3:5] == ['shell', 'input'] for c in self.adb.calls if len(c) > 4 and c[3] == 'shell'), 2)

    def test_an_input_that_times_out_after_delivery_is_not_sent_again(self):
        self.adb.fail_input = (2, 'after')
        with self.assertRaisesRegex(sb.ScanStop, 'timed out'):
            self.scan().scan()
        self.assertEqual(len(self.adb.inputs), 2)
        self.assertIn('long press', (self.run_dir / 'actions.log').read_text(encoding='utf-8'))   # the attempt is on record

    def test_connection_lost_after_the_input_stops_with_no_further_input(self):
        self.adb.lost_after_input = True
        with self.assertRaisesRegex(sb.ScanStop, 'connection lost'):
            self.scan().scan()
        self.assertEqual(len(self.adb.inputs), 1)                # the to-top swipe was delivered, then the link dropped

    def test_a_slow_awake_check_sends_no_input(self):
        self.adb.gate_slow = sb.WIFI_CAPTURE_LIMIT + 1
        d = self.device()
        with self.assertRaisesRegex(sb.ScanStop, 'check took'):
            d.longpress(540, 800, 900)
        self.assertEqual(self.adb.inputs, [])

    def test_an_old_gate_frame_sends_no_input(self):
        d = self.device()
        d.screencap()
        self.clock.t += 2 * sb.WIFI_CAPTURE_LIMIT + 1    # CPU work or a stall between the capture and the input
        for send in (lambda: d.longpress(540, 800, 900), lambda: d.swipe(540, 900, 540, 800, 300), d.back, lambda: d.tap(5, 5)):
            with self.assertRaisesRegex(sb.ScanStop, 'old'):
                send()
        self.assertEqual(self.adb.inputs, [])
        d.screencap()                                      # a fresh capture allows the input again
        d.back()
        self.assertEqual(self.kinds(), ['keyevent'])

    def test_an_input_before_any_capture_sends_nothing_over_wifi(self):   # review 49 L: no frame, no input
        d = self.device()
        with self.assertRaisesRegex(sb.ScanStop, 'no screen was captured'):
            d.back()
        self.assertEqual(self.adb.inputs, [])

    def test_the_stop_text_says_input_only_for_input_calls(self):          # review 49 L: wording
        self.adb.lost = True
        d = self.device()
        with self.assertRaisesRegex(sb.ScanStop, 'no input was sent by this call'):
            d.ready()
        with self.assertRaisesRegex(sb.ScanStop, 'input may or may not have arrived'):
            d.run('shell', 'input', 'keyevent', '4', timeout=10)

    def test_capture_limit_is_validated(self):
        import contextlib, io
        for bad in ('0', '-1', 'nan', '1e9', '31'):
            with self.subTest(bad), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                sb.main(['x', '--allow-wifi', '--wifi-capture-limit', bad])

    def test_the_state_names_the_transport(self):
        s = self.scan()
        s.scan()
        self.assertEqual(s.state().get('transport'), 'wifi')


if __name__ == '__main__':
    unittest.main()
