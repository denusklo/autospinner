"""Offline tests for freeze_live.py. Fake device; the solver runs for real on saved boards."""
import argparse
import os
import queue
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path

import cv2
import numpy as np

import freeze_live as fl
from freeze_probe import first_batch

FX = Path(__file__).resolve().parent / 'fixtures/freeze-live'
ROOT_DIR = Path(__file__).resolve().parents[4]
REAL_ORDINARY = fl.autospin_ordinary
REAL_CLASSIFY = fl.classify
SOLVER = ['--beam', '400', '--max-path', '30']


def frame(hud, board_shade=0):
    img = np.zeros((2340, 1080, 3), np.uint8)
    img[1240:2240] = board_shade
    if hud == 'gold-patch':
        img[195:275, 100:300] = cv2.imread(str(FX / 'hud-arena.png'))
        img[215:255, 135:175] = (0, 200, 240)  # solid gold square, no coin
    else:
        img[195:275, 100:300] = cv2.imread(str(FX / hud))
    return img


def board(name):
    return [r.split() for r in (FX / name).read_text().splitlines()]


class FakeTouch:
    def __init__(self, dev):
        self.dev = dev
        self.stdin = self

    def write(self, b):
        b = bytes(b)
        if self.dev.zero_write:
            return 0
        if self.dev.write_delay and b.startswith(b'm') and 'CONT' in self.dev.events:
            time.sleep(self.dev.write_delay)
        if self.dev.short_write and len(b) > 2:
            b = b[:len(b) // 2]  # accept half; the caller must send the rest
        t = b.decode()
        self.dev.raw.append(t)
        if self.dev.eof_at and t.startswith(self.dev.eof_at):
            self.status_lines.put(None)  # EOF seen by the reader thread while the pipe still accepts data
        if self.dev.injector_late and t.startswith('d'):
            self.status_lines.put(self.dev.injector_late)
        if t.split():
            self.dev.events.append(t.split()[0])
        self.dev.stream.append((len(self.dev.events) - 1, t))
        return len(b)

    def close(self):
        self.dev.events.append('close')
        q = getattr(self, 'status_lines', None)
        if q is not None and not self.dev.no_eof:
            q.put(None)  # the reader thread of the real session puts None at EOF

    def poll(self):
        return self.dev.early_exit if 'close' not in self.dev.events else self.dev.mt_exit

    def wait(self, timeout=None):
        if self.dev.wait_interrupt:
            raise KeyboardInterrupt
        return self.dev.mt_exit

    def kill(self):
        self.dev.events.append('kill')


class FakeDevice:
    """frames: idle, pre-down, frozen."""

    def __init__(self, hud='hud-pve.png', frozen_hud=None, header=True, png_error_at=None,
                 pre_down_shade=0, cont_ok=True, stop_ok=True, mt_exit=0, cell_change=None,
                 stop_delay=0, cont_raises=0, focus_lost_after_cont=False, short_write=False,
                 wait_interrupt=False, touch_raises=False, zero_write=False, guard_fail=None,
                 rec_pid='999', injector=None, png_interrupt=False, frozen_timeout=False,
                 arm_ok=True, rec_alive=True, disarm_ok=True, push_ok=True, cont_delay=0,
                 write_delay=0, injector_late=None, arm_delay=0, guard_busy=False, disarm_delay=0, phone=None, reserve_unconfirmed=False, early_exit=None, no_eof=False, eof_at=None):
        self.events, self.shell, self.stream, self.timeouts, self.raw = [], [], [], [], []
        self.zero_write, self.guard_fail, self.prechecks, self.rec_pid = zero_write, guard_fail, 0, rec_pid
        self.injector, self.png_interrupt, self.frozen_timeout = injector, png_interrupt, frozen_timeout
        self.arm_ok, self.rec_alive, self.disarm_ok, self.guard_args = arm_ok, rec_alive, disarm_ok, []
        self.push_ok, self.cont_delay, self.write_delay = push_ok, cont_delay, write_delay
        self.injector_late, self.arm_delay = injector_late, arm_delay
        self.guard_busy, self.disarm_delay = guard_busy, disarm_delay
        self.reserve_unconfirmed = reserve_unconfirmed
        self.early_exit, self.no_eof, self.eof_at = early_exit, no_eof, eof_at
        self.sessions = {}
        self.phone = phone if phone is not None else {}  # shared by two fake runs on the same phone
        pre_down = frame(hud, pre_down_shade)
        if cell_change:
            x, y = fl.cell_center(cell_change)
            pre_down[y - 50:y + 50, x - 50:x + 50] = (40, 200, 40)
        self.frames = [frame(hud), pre_down, frame(frozen_hud or hud)]
        self.header, self.png_error_at, self.npng = header, png_error_at, 0
        self.cont_ok, self.stop_ok, self.mt_exit = cont_ok, stop_ok, mt_exit
        self.stop_delay, self.cont_raises = stop_delay, cont_raises
        self.focus_lost_after_cont, self.short_write = focus_lost_after_cont, short_write
        self.wait_interrupt, self.touch_raises = wait_interrupt, touch_raises

    def sh(self, cmd, timeout=15):
        self.shell.append(cmd)
        self.events.append('sh')
        if 'dumpsys power' in cmd:
            self.prechecks += 1
            if self.guard_fail == 'asleep' and self.prechecks == 3:
                return 'mWakefulness=Asleep'
            return 'mWakefulness=Awake'
        if 'mCurrentFocus' in cmd:
            if self.focus_lost_after_cont and 'CONT' in self.events:
                return '  mCurrentFocus=Window{2 u0 com.android.systemui/x}'
            if self.guard_fail == 'focus' and self.prechecks == 3:
                return '  mCurrentFocus=Window{2 u0 com.android.systemui/x}'
            return '  mCurrentFocus=Window{1 u0 com.madhead.tos.zh/com.unity3d.player.UnityPlayerActivity}'
        if cmd.startswith('pidof'):
            if self.guard_fail == 'pids' and self.prechecks == 3:
                return '1234 5678\n'
            return '1234\n'
        return ''

    def push_guard(self, timeout=15):
        self.events.append('push')
        return self.push_ok

    def arm_guard(self, pid, seconds, timeout=15):
        time.sleep(self.arm_delay)
        self.events.append('arm')
        self.guard_args.append((pid, seconds))
        return '777' if self.arm_ok else None

    def reserve_session(self, pid, timeout=10):
        if self.reserve_unconfirmed:
            self.sessions[pid] = 'tok'
            self.events.append('reserve-uncertain')
            return False
        if pid in self.phone:
            self.events.append('reserve-refused')
            return False
        self.phone[pid] = self
        self.events.append('reserve')
        return True

    def release_session(self, pid, timeout=10):
        if self.phone.get(pid) is self:
            del self.phone[pid]
        self.events.append('release')
        return True

    def guard_idle(self, pid, timeout=10):
        self.events.append('idle-check')
        return not self.guard_busy

    def disarm_guard(self, pid, timeout=10):
        time.sleep(self.disarm_delay)
        self.events.append('disarm')
        return self.disarm_ok

    def record_alive(self, pid, name):
        return self.rec_alive

    def signal(self, sig, pid, timeout=15):
        self.timeouts.append((sig, timeout))
        if sig == 'STOP' and self.stop_delay:
            time.sleep(self.stop_delay)
        if sig == 'CONT' and self.cont_raises:
            self.cont_raises -= 1
            self.events.append('CONT-interrupted')
            raise KeyboardInterrupt
        if sig == 'CONT' and self.cont_delay:
            time.sleep(self.cont_delay)
        self.events.append(sig)
        return self.stop_ok if sig == 'STOP' else self.cont_ok

    def png(self, path, timeout=20):
        self.timeouts.append(('png', timeout))
        self.npng += 1
        if self.png_interrupt and self.npng == 1:
            raise KeyboardInterrupt
        if self.frozen_timeout and self.npng == 3:
            raise TimeoutError('frozen capture timed out')
        if self.png_error_at == self.npng:
            raise TimeoutError('screencap hung')
        img = self.frames[min(self.npng - 1, 2)]
        cv2.imwrite(str(path), img)
        return img

    def touch(self):
        self.events.append('open')
        if self.touch_raises:
            raise OSError('adb died')
        if not self.header:
            return None
        t = FakeTouch(self)
        t.status_lines = queue.Queue()
        if self.injector:
            t.status_lines.put(self.injector)
        return t

    def record_start(self, name):
        self.events.append('rec-start')
        return self.rec_pid

    def record_stop(self, pid, name, out):
        self.events.append('rec-stop')
        return str(out)

    def after_cont(self):
        """Packets sent after the last confirmed CONT."""
        if 'CONT' not in self.events:
            return []
        i = len(self.events) - 1 - self.events[::-1].index('CONT')
        return [t for k, t in self.stream if k > i]


def args(mode, run, **kw):
    a = dict(mode=mode, run=str(run), start=(2, 2), step=(3, 2), serial='d6c36aba', record=False, solver=SOLVER,
             move_budget=60.0)
    a.update(kw)
    return argparse.Namespace(**a)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = (fl.classify, fl.weathered, fl.FREEZE_LIMIT, fl.ORB_WAIT, fl.first_batch, fl.autospin_ordinary)
        self.board = board('703-board.txt')
        self.reads = 0
        self.swap = ((2, 2), (3, 2))

        def cls(png, img, overlay, timeout=20):
            self.reads += 1
            b = [r[:] for r in self.board]
            if self.reads > 1:  # frozen frame: the step has swapped two runes
                (a, c), (d, e) = self.swap
                b[c][a], b[e][d] = b[e][d], b[c][a]
            return b
        fl.classify = cls
        fl.autospin_ordinary = lambda img, timeout=30: [r[:] for r in self.board]

    def tearDown(self):
        fl.classify, fl.weathered, fl.FREEZE_LIMIT, fl.ORB_WAIT, fl.first_batch, fl.autospin_ordinary = self.saved

    def assert_safe_end(self, dev):
        ev = dev.events
        if 'STOP' in ev:
            self.assertIn('CONT', ev[ev.index('STOP'):], 'CONT after STOP')
        if 'd' in ev:
            self.assertEqual(ev.count('d'), 1, 'exactly one DOWN')
            self.assertEqual(ev.count('u'), 1, 'exactly one UP')
            self.assertLess(ev.index('d'), ev.index('u'))

    def assert_no_route(self, dev):
        self.assertEqual([t for t in dev.after_cont() if t.startswith('m ')], [], 'no move after CONT')


class Refusals(Base):
    def assert_refused_no_touch(self, dev, a):
        with self.assertRaises(fl.Refused):
            fl.run(a, dev)
        self.assertNotIn('d', dev.events)

    def test_arena_frame_refused_without_touch(self):
        dev = FakeDevice('hud-arena.png')
        self.assert_refused_no_touch(dev, args('orbs', self.tmp))
        self.assertNotIn('open', dev.events)

    def test_hud_detector(self):
        self.assertTrue(fl.is_pve(frame('hud-pve.png')))
        self.assertFalse(fl.is_pve(frame('hud-arena.png')))
        self.assertFalse(fl.is_pve(frame('gold-patch')))
        self.assertFalse(fl.is_pve(np.zeros((2340, 1080, 3), np.uint8)))

    def test_missing_serial(self):
        self.assert_refused_no_touch(FakeDevice(), args('orbs', self.tmp, serial=None))

    def test_off_board_and_non_neighbour(self):
        self.assert_refused_no_touch(FakeDevice(), args('orbs', self.tmp, start=(2, -1), step=(2, 0)))
        self.assert_refused_no_touch(FakeDevice(), args('orbs', self.tmp, step=(4, 2)))
        with self.assertRaises(argparse.ArgumentTypeError):
            fl.cell('2,-1')

    def test_solver_option_allowlist(self):
        for bad in (['--drag-from', '1,1'], ['--board', 'x'], ['--confirm'], ['--beam', '1;rm'],
                    ['--beam', '400', '--beam', '500']):
            self.assert_refused_no_touch(FakeDevice(), args('reveal', self.tmp, solver=bad))
        self.assert_refused_no_touch(FakeDevice(), args('orbs', self.tmp, solver=['--first-combos', '4']))
        self.assertEqual(fl.solver_flags(['--first-combos=4+', '--beam', '600'], 'weather'),
                         ['--first-combos', '4+', '--beam', '600'])

    def test_unknown_idle_board(self):
        self.board[0][0] = '?'
        self.assert_refused_no_touch(FakeDevice(), args('weather', self.tmp))

    def test_no_maatouch_header(self):
        self.assert_refused_no_touch(FakeDevice(header=False), args('orbs', self.tmp))

    def test_screen_changed_before_down(self):
        dev = FakeDevice(pre_down_shade=90)
        self.assert_refused_no_touch(dev, args('weather', self.tmp))
        self.assertIn('close', dev.events)

    def test_single_cell_change_before_down(self):
        self.assert_refused_no_touch(FakeDevice(cell_change=(0, 0)), args('weather', self.tmp))

    def test_pre_down_capture_timeout_is_exit_1(self):
        dev = FakeDevice(png_error_at=2)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 1)
        self.assertNotIn('d', dev.events)
        self.assertIn(('png', 3), dev.timeouts, 'pre-touch capture has a 3 s limit')

    def test_same_colour_step_refused(self):
        self.board[2][3] = self.board[2][2]
        self.assert_refused_no_touch(FakeDevice(), args('weather', self.tmp))

    def test_final_guard_failures_send_no_packet(self):
        for kind in ('asleep', 'focus', 'pids'):
            dev = FakeDevice(guard_fail=kind)
            with self.assertRaises(fl.Refused):
                fl.run(args('weather', self.tmp), dev)
            self.assertEqual(dev.raw, [], kind)

    def test_recorder_must_start_before_down(self):
        dev = FakeDevice(rec_pid=None)
        self.assert_refused_no_touch(dev, args('weather', self.tmp, record=True))

    def test_interrupt_in_preflight_is_exit_1(self):
        orig = fl.Device
        fl.Device = lambda serial: FakeDevice(png_interrupt=True)
        try:
            code = fl.main(['weather', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2', '--serial', 'x'])
        finally:
            fl.Device = orig
        self.assertEqual(code, 1)

    def test_failed_solver_is_rejected(self):
        orig = fl.sp.run
        fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=1, stdout='PATH=3,2 4,2\n')
        try:
            self.assertIsNone(fl.plan(board('703-board.txt'), (3, 2), self.tmp, SOLVER))
        finally:
            fl.sp.run = orig

    def test_recorder_stopped_when_touch_start_fails(self):
        dev = FakeDevice(touch_raises=True)
        self.assertEqual(fl.run(args('weather', self.tmp, record=True), dev), 1)
        self.assertEqual(dev.events.count('rec-stop'), 1)
        dev = FakeDevice(header=False)
        self.reads = 0
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp, record=True), dev)
        self.assertEqual(dev.events.count('rec-stop'), 1)

    def test_variant_runes_are_unknown(self):
        text = chr(10).join(' | '.join(['wood:shocked 1.000'] + ['fire:normal 1.000'] * 5) for _ in range(5))
        cells = fl.parse_shadow(text)
        self.assertEqual(cells[0][0][0], '?')
        self.assertEqual(cells[0][1][0], 'f')

    def test_serial_pinned(self):
        self.assertEqual(fl.Device('d6c36aba').a[:3], ['adb', '-s', 'd6c36aba'])

    def test_header_parser(self):
        def q(lines):
            x = queue.Queue()
            for l in lines:
                x.put(l)
            return x
        self.assertTrue(fl.header_ok(q(['v 1', '^ 10 1080 2340 255', '$ 4321']), 1))
        self.assertTrue(fl.header_ok(q(['^ 10 1080 2340 255', '$ 255']), 1))
        for bad in (['$ 4321'], ['^ 10 x', '$ 1'], [], [None], ['^ 0 1 1 0', '$ 0'],
                    ['^ 10 1080 2340 255', '^ 1 2 3', '$ 5'], ['^ 10 720 1280 255', '$ 5'],
                    ['^ 10 1080 2340 255', 'junk', '$ 5'], ['^ 10 2340 1080 255', '$ 5'],
                    ['^ 10 1080 2340 1', '$ 5'], ['^ 10 1080 2340 255', '$ 0']):
            self.assertFalse(fl.header_ok(q(bad), 0.2), bad)


class Frozen(Base):
    def test_screencap_error_after_stop_resumes_and_releases(self):
        dev = FakeDevice(png_error_at=3)  # timeout while frozen: clean release, no route
        self.assertEqual(fl.run(args('reveal', self.tmp), dev), 4)
        self.assert_safe_end(dev)

    def test_keyboard_interrupt_resumes_releases_and_exits_3(self):
        def boom(*a, **k):
            raise KeyboardInterrupt
        fl.weathered = boom
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assert_safe_end(dev)
        self.assert_no_route(dev)

    def test_deadline_sends_no_route(self):
        fl.FREEZE_LIMIT = 0.3
        orig = fl.weathered
        fl.weathered = lambda *a: (time.sleep(0.8), orig(*a))[1]
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        self.assert_safe_end(dev)
        self.assert_no_route(dev)

    def test_frozen_calls_are_bounded_by_the_deadline(self):
        fl.FREEZE_LIMIT = 2.0
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp), dev)
        frozen = [t for s, t in dev.timeouts[dev.timeouts.index(('STOP', dev.timeouts[[s for s, _ in dev.timeouts].index('STOP')][1])):]
                  if s in ('png', 'STOP')]
        self.assertTrue(all(t <= 2.0 for t in frozen), frozen)

    def test_slow_stop_confirmation_past_deadline_sends_no_route(self):
        fl.FREEZE_LIMIT = 0.05
        fl.weathered = lambda *a: []
        dev = FakeDevice(stop_delay=0.2)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        self.assert_no_route(dev)
        self.assert_safe_end(dev)

    def test_unconfirmed_cont_sends_no_route(self):
        dev = FakeDevice(cont_ok=False)
        fl.weathered = lambda *a: []
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assert_no_route(dev)
        self.assertEqual([s for s, _ in dev.timeouts].count('CONT'), 3, 'one shared budget of 3 CONT attempts')
        self.assertIn('u', dev.events)

    def test_interrupted_cont_retries_and_sends_no_route(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice(cont_raises=1)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assertIn('CONT', dev.events)
        self.assert_no_route(dev)
        self.assert_safe_end(dev)

    def test_unconfirmed_stop_resumes_and_releases(self):
        dev = FakeDevice(stop_ok=False)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assert_safe_end(dev)

    def test_partial_writes_are_completed_without_replay(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice(short_write=True)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 0)
        text = ''.join(dev.raw)
        self.assertEqual(text.count('d 0 '), 1)
        self.assertTrue(text.endswith('u 0\nc\n'))
        self.assertTrue(all(re.fullmatch(r'(d 0 \d+ \d+ 100|m 0 \d+ \d+ 100|u 0|c)', l)
                            for l in text.strip().split('\n')), 'every command line is whole')

    def test_refused_write_is_uncertain(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice(zero_write=True)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assertNotIn('STOP', dev.events, 'stop after a refused write; never replay')

    def test_guard_armed_before_stop_and_disarmed_after_cont(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp), dev)
        ev = dev.events
        self.assertLess(ev.index('arm'), ev.index('STOP'))
        self.assertLess(ev.index('CONT'), ev.index('disarm'))
        self.assertEqual(dev.guard_args, [('1234', fl.FREEZE_LIMIT + 1)])

    def test_unconfirmed_guard_means_no_pause(self):
        dev = FakeDevice(arm_ok=False)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        self.assertNotIn('STOP', dev.events)
        self.assert_safe_end(dev)

    def test_frozen_capture_timeout_releases_with_exit_4(self):
        dev = FakeDevice(frozen_timeout=True)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        self.assert_safe_end(dev)

    def test_injector_message_is_uncertain(self):
        fl.weathered = lambda *a: []
        self.assertEqual(fl.run(args('weather', self.tmp), FakeDevice(injector_late='ignored touch')), 3)

    def test_interrupt_in_final_wait_returns_3(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice(wait_interrupt=True)
        self.assertEqual(fl.run(args('weather', self.tmp, record=True), dev), 3)
        self.assertIn('kill', dev.events)
        self.assertEqual(dev.events.count('rec-stop'), 1)

    def test_maatouch_bad_exit_is_uncertain(self):
        fl.weathered = lambda *a: []
        self.assertEqual(fl.run(args('weather', self.tmp), FakeDevice(mt_exit=1)), 3)

    def test_log_failure_does_not_block_cleanup(self):
        (self.tmp / 'actions.log').mkdir()
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp), dev)
        self.assert_safe_end(dev)
        self.assertIn('close', dev.events)

    def test_focus_lost_before_continuation(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice(focus_lost_after_cont=True)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assert_no_route(dev)
        self.assert_safe_end(dev)

    def test_arena_frozen_frame_releases_in_place(self):
        dev = FakeDevice('hud-pve.png', frozen_hud='hud-arena.png')
        self.assertEqual(fl.run(args('orbs', self.tmp), dev), 4)
        self.assert_safe_end(dev)

    def test_recording_started_and_stopped(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp, record=True), dev)
        self.assertEqual(dev.events.count('rec-start'), 1)
        self.assertEqual(dev.events.count('rec-stop'), 1)
        self.assertLess(dev.events.index('rec-start'), dev.events.index('d'))


class Recorder(Base):
    def device(self, alive):
        d = fl.Device('d6c36aba')
        self.calls = []
        def sh(cmd, timeout=15):
            self.calls.append(cmd)
            if 'PROC_EXISTS' in cmd:
                return {'alive': 'screenrecord /sdcard/fp-1.mp4\nPROC_EXISTS', 'gone': 'PROC_GONE',
                        'unknown': ''}[alive]
            return ''
        d.sh = sh
        return d

    def test_pull_failure_keeps_remote_copy(self):
        d = self.device(alive='gone')
        orig = fl.sp.run
        fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=1)
        try:
            msg = d.record_stop('999', 'fp-1.mp4', self.tmp / 'nope.mp4')
        finally:
            fl.sp.run = orig
        self.assertIn('/sdcard/fp-1.mp4', msg)
        self.assertFalse(any(c.startswith('rm ') for c in self.calls))
        self.assertFalse(any(c.startswith('kill -INT') for c in self.calls), 'no signal to a process that is not ours')

    def test_recorder_that_does_not_exit_keeps_remote_copy(self):
        d = self.device(alive='alive')
        orig = fl.time.sleep
        fl.time.sleep = lambda s: None
        try:
            msg = d.record_stop('999', 'fp-1.mp4', self.tmp / 'nope.mp4')
        finally:
            fl.time.sleep = orig
        self.assertIn('not confirmed', msg)
        self.assertTrue(any(c.startswith('kill -INT 999') for c in self.calls))
        self.assertFalse(any(c.startswith('rm ') for c in self.calls))


    def test_unknown_status_keeps_remote_copy(self):
        d = self.device(alive='unknown')
        orig = fl.sp.run
        fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=0)
        try:
            msg = d.record_stop('999', 'fp-1.mp4', self.tmp / 'nope.mp4')
        finally:
            fl.sp.run = orig
        self.assertIn('not confirmed', msg)
        self.assertFalse(any(c.startswith('rm ') for c in self.calls))


class Orbs(Base):
    def run_orbs(self, answer, delay=0.5):
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
        dev = FakeDevice()
        if answer is not None:
            def later():
                end = time.time() + 30
                while time.time() < end:
                    try:
                        m = re.search(r'write the orb count \(3, 4 or 5\) to (\S+)',
                                      (self.tmp / 'actions.log').read_text(encoding='utf-8'))
                    except OSError:
                        m = None
                    if m:
                        time.sleep(delay)
                        Path(m[1]).write_text(answer)
                        return
                    time.sleep(0.05)
            threading.Thread(target=later, daemon=True).start()
        return fl.run(args('orbs', self.tmp), dev), dev

    def test_missing_answer_releases(self):
        code, dev = self.run_orbs(None)
        self.assertEqual(code, 4)
        self.assert_safe_end(dev)
        self.assert_no_route(dev)

    def test_answer_from_an_earlier_attempt_is_ignored(self):
        (self.tmp / 'orbs-answer.txt').write_text('3')
        (self.tmp / 'orbs-answer-1.txt').write_text('3')
        code, dev = self.run_orbs(None)
        self.assertEqual(code, 4)
        self.assert_no_route(dev)

    def test_invalid_answer_releases(self):
        code, dev = self.run_orbs('7')
        self.assertEqual(code, 4)
        self.assert_no_route(dev)

    def test_answer_during_planning_is_accepted(self):
        code, dev = self.run_orbs('3', delay=0)
        self.assertEqual(code, 0)

    def test_full_stream_after_cont_matches_verified_path(self):
        code, dev = self.run_orbs('3')
        self.assertEqual(code, 0)
        self.assert_safe_end(dev)
        path = fl.route((self.tmp / 'plan-3.log').read_text(encoding='utf-8'))
        after = [r[:] for r in self.board]
        after[2][2], after[2][3] = after[2][3], after[2][2]
        self.assertEqual(first_batch([''.join(r) for r in after], path), 3)
        expected = [f'm 0 {x} {y} 100\nc\n' for x, y in fl.points(path)] + ['u 0\nc\n']
        self.assertEqual(dev.after_cont(), expected)

    def test_replay_rejects_wrong_count(self):
        fl.first_batch = lambda rows, path: 4  # the solver log says 3, the replay disagrees
        code, dev = self.run_orbs('3')
        self.assertEqual(code, 4)
        self.assert_no_route(dev)

    def test_missed_step_releases(self):
        self.swap = ((0, 0), (0, 0))  # frozen board shows no swap
        code, dev = self.run_orbs('3')
        self.assertEqual(code, 4)


class Round6(Base):
    """Regression tests for the round-5 findings (REVIEW-20c-FINDINGS.md)."""

    def test_guard_script_and_commands(self):
        # High 1+2: one single-quote level, tag, pid file, replace-on-arm, disarm.
        d = fl.Device('d6c36aba')
        cmds = []
        d.push_guard = lambda timeout=15: True
        d.sh = lambda cmd, timeout=15: cmds.append(cmd) or 'GUARD=4242\nDISARMED'
        self.assertEqual(d.arm_guard('1234', 21.0), '4242')
        self.assertTrue(d.disarm_guard('1234'))
        self.assertTrue(d.guard_token.isdigit())
        self.assertRegex(cmds[0], rf"^su -c 'sh {fl.GUARD_PATH} arm 1234 21 \d+'$")
        self.assertRegex(cmds[1], rf"^su -c 'sh {fl.GUARD_PATH} disarm 1234 0 \d+'$")
        for c in cmds:
            self.assertEqual(c.count("'"), 2, 'no nested quotes')
        self.assertIn("freeze-guard.sh run $P ", fl.GUARD_SH)
        self.assertIn('kill -9 $G', fl.GUARD_SH)
        self.assertIn('if [ "$cur" = "$4" ]; then kill -CONT', fl.GUARD_SH, 'timer checks its token before CONT')
        self.assertIn('TOKEN_FAIL', fl.GUARD_SH)
        self.assertNotIn('\r', fl.GUARD_SH)
        self.assertNotIn(chr(0), fl.GUARD_SH)
        self.assertIn("tr '\\0' ' '", fl.GUARD_SH)
        d.sh = lambda cmd, timeout=15: 'GUARD_FAIL'
        self.assertIsNone(d.arm_guard('1234', 21))
        d.sh = lambda cmd, timeout=15: ''
        self.assertFalse(d.disarm_guard('1234'))

    def test_guard_not_pushed_means_not_armed(self):
        d = fl.Device('d6c36aba')
        d.push_guard = lambda timeout=15: False
        d.sh = lambda *a, **k: 'GUARD=1'
        self.assertIsNone(d.arm_guard('1', 5))

    def test_old_timer_cannot_resume_next_turn(self):
        # High 1: each probe arms its own guard and removes it after confirmed CONT.
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp), dev)
        self.assertEqual(dev.events.count('arm'), 1)
        self.assertEqual(dev.events.count('disarm'), 1)
        self.assertLess(dev.events.index('CONT'), dev.events.index('disarm'))

    def test_unconfirmed_cont_keeps_guard(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice(cont_ok=False)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assertNotIn('disarm', dev.events, 'the guard is the last resort')

    def test_existing_mark_blocks_route(self):
        # High 3: a cell marked before the step (skill 185) stays blocked.
        self.board = board('w7-board.txt')
        self.swap = ((5, 0), (4, 0))
        fl.weathered = lambda *a: []
        orig = fl.crack_scores

        def scores(img):
            a = np.zeros((5, 6))
            a[1, 4] = .3
            return a
        fl.crack_scores = scores
        try:
            dev = FakeDevice()
            code = fl.run(args('weather', self.tmp, start=(5, 0), step=(4, 0)), dev)
        finally:
            fl.crack_scores = orig
        self.assertEqual(code, 0)
        path = fl.route((self.tmp / 'plan-plan.log').read_text(encoding='utf-8'))
        self.assertNotIn((4, 1), path)
        self.assertIn('!', (self.tmp / 'board-plan.txt').read_text())

    def test_existing_mark_on_start_or_step_refused(self):
        orig = fl.crack_scores
        fl.crack_scores = lambda img: np.where(np.arange(30).reshape(5, 6) == 14, .3, 0.0)  # (2,2)
        try:
            dev = FakeDevice()
            with self.assertRaises(fl.Refused):
                fl.run(args('weather', self.tmp), dev)
            self.assertNotIn('d', dev.events)
        finally:
            fl.crack_scores = orig

    def test_plan_longer_than_requested_limit_rejected(self):
        # High 4: 42 moves came back for --max-path 3.
        p = fl.plan(board('703-board.txt'), (3, 2), self.tmp,
                    ['--clear-all', 'h', '--beam', '400', '--max-path', '3'])
        self.assertIsNone(p)

    def test_stall_after_cont_sends_only_up(self):
        # High 5
        fl.weathered = lambda *a: []
        fl.MAX_GAP = 0.001
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        finally:
            fl.MAX_GAP = 0.5
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])

    def test_injector_rejection_before_down_sends_no_move(self):
        # High 6
        dev = FakeDevice(injector='bad size')
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 1)  # r6 Medium: no DOWN attempted
        self.assertEqual(dev.raw, [], 'zero touch packets, not even UP')
        self.assertNotIn('STOP', dev.events)
        dev = FakeDevice(injector_late='bad size')  # a rejection after DOWN stays uncertain
        self.reads = 0
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assertNotIn('m', dev.events)
        self.assertEqual(dev.events.count('u'), 1)

    def test_autospin_must_confirm_ordinary_board(self):
        # Medium 1: locked and other special cells.
        fl.autospin_ordinary = lambda img, timeout=30: None
        dev = FakeDevice()
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp), dev)
        self.assertNotIn('d', dev.events)
        fl.autospin_ordinary = lambda img, timeout=30: [['w'] * 6 for _ in range(5)]
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp), FakeDevice())

    def test_autospin_ordinary_parser(self):
        names = ','.join(['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'] * 5)
        orig = fl.sp.run
        try:
            fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=0, stdout=f'[TOS] ORDINARY_CELLS={names}\n'.encode())
            got = REAL_ORDINARY(frame('hud-pve.png'))
            self.assertEqual(got[0], list('wfgldh'))
            fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=0, stdout=b'[TOS] ABORT=unknown-or-special 0,0:Water^\n')
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png')))
            fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=0, stdout=b'[TOS] ORDINARY_CELLS=Water,Fire\n')
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png')))
            fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=1, stdout=f'[TOS] ORDINARY_CELLS={names}\n'.encode())
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png')))
        finally:
            fl.sp.run = orig

    # ---- round 6 findings ----
    def test_late_stop_keeps_guard(self):
        # High 1: STOP not confirmed (it may still arrive): the guard must stay armed.
        dev = FakeDevice(stop_ok=False)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assertIn('CONT', dev.events)
        self.assertNotIn('disarm', dev.events)

    def test_guard_script_pushed_before_down_and_refused_if_not(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp), dev)
        self.assertLess(dev.events.index('push'), dev.events.index('d'))
        dev = FakeDevice(push_ok=False)
        self.reads = 0
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp), dev)
        self.assertEqual(dev.raw, [])

    def test_slow_guard_arm_releases_in_place(self):
        # High 2
        fl.PRE_STOP_BUDGET = 0.2
        try:
            dev = FakeDevice(arm_delay=0.5)
            self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        finally:
            fl.PRE_STOP_BUDGET = 3.0
        self.assertNotIn('STOP', dev.events)
        self.assertIn('disarm', dev.events)
        self.assert_safe_end(dev)

    def test_slow_cont_reply_sends_no_route(self):
        # High 3a: the clock starts before the CONT request.
        fl.weathered = lambda *a: []
        dev = FakeDevice(cont_delay=3.0)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        self.assertEqual([t for t in dev.after_cont() if t.startswith('m ')], [])

    def test_blocked_move_write_stops_the_route(self):
        # High 3b: a 0.8 s write counts as a stall; no further move.
        fl.weathered = lambda *a: []
        dev = FakeDevice(write_delay=0.8)
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 3)
        moves = [t for t in dev.after_cont() if t.startswith('m ')]
        self.assertEqual(len(moves), 1)

    def test_reveal_needs_independent_agreement(self):
        # Medium 3: a tile that the shadow reader calls ordinary but autospin does not.
        other = [r[:] for r in self.board]
        other[0][0] = 'w' if other[0][0] != 'w' else 'f'
        dev = FakeDevice()
        # The idle board is exempt in reveal mode; only the frozen frame (3rd capture) is checked.
        fl.autospin_ordinary = lambda img, timeout=30: other
        self.assertEqual(fl.run(args('reveal', self.tmp), dev), 4)
        self.assert_no_route(dev)
        self.assert_safe_end(dev)

    def test_reveal_agreement_passes_when_readers_match(self):
        dev = FakeDevice()
        self.assertEqual(fl.run(args('reveal', self.tmp), dev), 0)

    def test_interrupt_in_recorder_delay_returns_3(self):
        # Medium 4: interrupt inside the six-second delay, not after run returns.
        fl.weathered = lambda *a: []
        real = time.sleep

        def sleep(x):
            if x == 6:
                raise KeyboardInterrupt
            real(x)
        fl.time = argparse.Namespace(sleep=sleep, monotonic=time.monotonic, time=time.time, time_ns=time.time_ns)
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, record=True), dev), 3)
        finally:
            fl.time = time
        self.assertEqual(dev.events.count('rec-stop'), 1)

    def test_record_stop_reports_a_phone_copy_that_stays(self):
        d = fl.Device('d6c36aba')
        out = self.tmp / 'probe.mp4'
        out.write_bytes(b'x')
        d.sh = lambda cmd, timeout=15: 'PROC_GONE' if 'PROC_EXISTS' in cmd else ('STILL' if 'rm -f' in cmd else '')
        orig = fl.sp.run
        fl.sp.run = lambda *a, **k: argparse.Namespace(returncode=0)
        try:
            self.assertIn('NOT removed', d.record_stop('9', 'fp-1.mp4', out))
            d.sh = lambda cmd, timeout=15: 'PROC_GONE' if 'PROC_EXISTS' in cmd else 'REMOVED'
            self.assertEqual(d.record_stop('9', 'fp-1.mp4', out), str(out))
        finally:
            fl.sp.run = orig

    # ---- round 7 findings ----
    def test_signals_go_through_the_guard_script_with_the_attempt_token(self):
        # High 1: the phone orders STOP against expiry for the same attempt.
        d = fl.Device('d6c36aba')
        cmds = []
        d.push_guard = lambda timeout=15: True
        d.sh = lambda cmd, timeout=15: cmds.append(cmd) or 'GUARD=4242\nSIGNAL_OK\nDISARMED'
        self.assertEqual(d.arm_guard('1234', 21), '4242')
        tok = d.tokens['1234']
        self.assertTrue(d.signal('STOP', '1234'))
        self.assertTrue(d.signal('CONT', '1234'))
        self.assertTrue(d.disarm_guard('1234'))
        self.assertTrue(cmds[1].endswith(f"stop 1234 0 {tok}'"), cmds[1])
        self.assertTrue(cmds[2].endswith(f"cont 1234 0 {tok}'"), cmds[2])
        self.assertTrue(cmds[3].endswith(f"disarm 1234 0 {tok}'"), cmds[3])
        d.sh = lambda cmd, timeout=15: cmds.append(cmd) or 'EXPIRED'
        d.tokens['1234'] = tok
        self.assertFalse(d.signal('STOP', '1234'), 'an expired attempt must not report STOP')
        d2 = fl.Device('d6c36aba')  # not armed: plain kill (used by tests and by old callers)
        d2.sh = lambda cmd, timeout=15: cmds.append(cmd) or 'SIGNAL_OK'
        self.assertTrue(d2.signal('CONT', '77'))
        self.assertIn('kill -CONT 77', cmds[-1])

    def test_disarm_not_owner_is_not_an_error_but_keeps_token_logic(self):
        d = fl.Device('d6c36aba')
        d.push_guard = lambda timeout=15: True
        d.tokens['5'] = '111'
        d.sh = lambda cmd, timeout=15: 'NOT_OWNER'
        self.assertTrue(d.disarm_guard('5'))
        d.tokens.clear()
        self.assertFalse(d.disarm_guard('5'), 'no token: nothing of ours to remove')

    def test_late_stop_confirmation_releases_without_route(self):
        # High 2: the budget covers the STOP confirmation, and STOP is bounded by it.
        fl.weathered = lambda *a: []
        fl.PRE_STOP_BUDGET = 1.0
        try:
            dev = FakeDevice(stop_delay=1.3)
            self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        finally:
            fl.PRE_STOP_BUDGET = 3.0
        self.assert_no_route(dev)
        self.assert_safe_end(dev)
        stop_to = [t for k, t in dev.timeouts if k == 'STOP'][0]
        self.assertLessEqual(stop_to, 1.0)

    def test_slow_input_overruns_the_turn_budget(self):
        # High 3: slow packets (each below the gap limit) still end the route.
        fl.weathered = lambda *a: []
        fl.PACKET_COST = 0.0
        try:
            dev = FakeDevice(write_delay=0.03)
            code = fl.run(args('weather', self.tmp, move_budget=1.5), dev)
        finally:
            fl.PACKET_COST = 0.02
        self.assertEqual(code, 3)
        moves = [t for t in dev.after_cont() if t.startswith('m ')]
        self.assertTrue(0 < len(moves) < 100, len(moves))
        self.assertEqual(dev.events.count('u'), 1)

    def test_route_that_cannot_finish_is_not_started(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp, move_budget=2.0), dev), 4)
        self.assertEqual([t for t in dev.after_cont() if t.startswith('m ')], [])
        self.assert_safe_end(dev)

    def test_down_has_one_final_injector_check(self):
        # Medium 2: the status check is the last step before DOWN and not repeated inside the write.
        calls = []

        class Q(queue.Queue):
            def empty(q):
                calls.append(len(dev.raw))
                return super().empty()
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        orig = dev.touch

        def touch():
            t = orig()
            t.status_lines = Q()
            return t
        dev.touch = touch
        fl.run(args('weather', self.tmp), dev)
        self.assertEqual(calls.count(0), 1, 'one status check before the first packet')

    def test_guard_arm_timeout_releases_in_place_exit_4(self):
        # Low: a real arm timeout is documented as exit 4.
        dev = FakeDevice()

        def boom(pid, seconds, timeout=15):
            raise fl.sp.TimeoutExpired('adb', 5)
        dev.arm_guard = boom
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        self.assertNotIn('STOP', dev.events)
        self.assert_safe_end(dev)

    def test_reveal_held_cells_must_agree_in_both_readers(self):
        # Medium 3: explicit disagreement on the held cell or the cell above it.
        for c, r in ((3, 2), (3, 1)):
            other = [x[:] for x in self.board]
            other[r][c] = 'w' if other[r][c] != 'w' else 'f'
            fl.autospin_ordinary = lambda img, timeout=30, o=other: o
            self.reads = 0
            dev = FakeDevice()
            self.assertEqual(fl.run(args('reveal', self.tmp), dev), 4, (c, r))
            self.assert_no_route(dev)

    # ---- round 8 findings ----
    def test_default_budget_is_the_base_five_seconds(self):
        # High: the saved 28-move route (357 packets, 5.4 s of sleep alone) cannot finish in 5 s.
        fl.weathered = lambda *a: []
        a = args('weather', self.tmp)
        del a.move_budget
        self.assertEqual(fl.MOVE_BUDGET, 5.0)
        dev = FakeDevice()
        self.assertEqual(fl.run(a, dev), 4)
        self.assertEqual([t for t in dev.after_cont() if t.startswith('m ')], [])
        self.assert_safe_end(dev)

    def test_budget_must_be_finite_and_positive(self):
        for bad in (0, -1, float('nan'), float('inf'), None):
            dev = FakeDevice()
            self.reads = 0
            with self.assertRaises(fl.Refused, msg=repr(bad)):
                fl.run(args('weather', self.tmp, move_budget=bad), dev)
            self.assertEqual(dev.raw, [])

    def test_budget_checked_after_sleep_and_after_the_last_write(self):
        # Medium: a slow last packet must not return 0.
        pts = [(1, 1), (2, 2), (3, 3)]
        writes = []
        vals = iter([0.1, 0.1, 0.1] * 2 + [0.1, 0.1, 9.0])  # before sleep, after sleep, after write
        with self.assertRaises(RuntimeError) as cm:
            fl.send_route(lambda t: writes.append(t), pts, lambda: next(vals), 1.0)
        self.assertEqual(len(writes), 3, 'the last packet was written, then the overrun is reported')
        self.assertIn('write', str(cm.exception))
        writes.clear()
        vals = iter([0.1, 5.0])  # overrun right after the sleep: that packet is not written
        with self.assertRaises(RuntimeError):
            fl.send_route(lambda t: writes.append(t), pts, lambda: next(vals), 1.0)
        self.assertEqual(writes, [])

    def test_late_stop_skips_capture_planning_and_orb_wait(self):
        # Medium: the late confirmation resumes and releases at once.
        fl.PRE_STOP_BUDGET = 0.6
        t0 = time.monotonic()
        try:
            dev = FakeDevice(stop_delay=0.8)
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            fl.PRE_STOP_BUDGET = 3.0
        self.assertEqual(code, 4)
        self.assertEqual(dev.npng, 2, 'no frozen capture')
        self.assertLess(time.monotonic() - t0, 8, 'no planning and no 40 s answer wait')
        self.assertEqual(self.reads, 1, 'only the idle board was read')
        self.assert_safe_end(dev)

    def test_no_time_left_for_stop_sends_no_stop(self):
        fl.PRE_STOP_BUDGET = 0.0
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        finally:
            fl.PRE_STOP_BUDGET = 3.0
        self.assertNotIn('STOP', dev.events)
        self.assert_safe_end(dev)

    def test_stop_timeout_is_the_real_time_left(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp), dev)
        stop_to = [t for k, t in dev.timeouts if k == 'STOP'][0]
        self.assertLess(stop_to, fl.PRE_STOP_BUDGET)

    def _linux(self, body, timeout=90):
        """Run BODY on a real sh in a private directory of its own (unique per call): the guard script,
        fake commands and lock files live there; only that directory and its own processes are removed."""
        import shutil
        import subprocess
        import uuid
        if not shutil.which('wsl'):
            self.skipTest('no WSL')
        base = 'fgt-' + uuid.uuid4().hex[:10]
        d = '/tmp/' + base
        script = fl.GUARD_SH.replace('/data/local/tmp', d)
        body = (body.replace('[f]gt/', '[f]' + base[1:] + '/').replace('/tmp/fgt', d)
                .replace('/tmp/fakebin', d + '/bin'))
        test = (f"mkdir -p {d}/bin; cat > {d}/freeze-guard.sh <<'GEOF'\n" + script +
                f"\nGEOF\nG='sh {d}/freeze-guard.sh'\nst() {{ awk '{{print $3}}' /proc/$1/stat; }}\n"
                "ms() { date +%s%3N; }\n" + body +
                f"\npkill -9 -f '{d}/freeze-guard.sh run'; rm -rf {d}\n")
        out = subprocess.run(['wsl', '-d', 'Ubuntu', '--', 'sh', '-s'], input=test.encode(), capture_output=True,
                             timeout=timeout, env=dict(os.environ, MSYS_NO_PATHCONV='1')).stdout.decode()
        return {l.split()[0]: ' '.join(l.split()[1:]) for l in out.splitlines() if l[:1].isupper()}, out

    def test_guard_script_semantics_on_linux(self):
        # Ordering of STOP, expiry, CONT and disarm on a real sh with a dummy process.
        got, out = self._linux("""
sleep 60 & D=$!
echo ARM_A $($G arm $D 30 AAA | cut -c1-6)
echo ARM_B_WHILE_A_ACTIVE $($G arm $D 30 BBB)
echo DISARM_B $($G disarm $D 0 BBB)
echo DISARM_A $($G disarm $D 0 AAA)
echo TOK_AFTER $(cat /tmp/fgt/freeze-guard-$D.tok)
echo ARM_B $($G arm $D 30 BBB | cut -c1-6)
echo STOP_B $($G stop $D 0 BBB) $(st $D)
echo CONT_B $($G cont $D 0 BBB) $(st $D)
echo LATE_STOP_AFTER_CONT $($G stop $D 0 BBB) $(st $D)
$G arm $D 1 CCC >/dev/null
echo STOP_C $($G stop $D 0 CCC) $(st $D)
sleep 2.5
echo AFTER_EXPIRY $(st $D)
echo STOP_AFTER_EXPIRY $($G stop $D 0 CCC) $(st $D)
kill -9 $D
""")
        self.assertEqual(got['ARM_A'], 'GUARD=', out)
        self.assertEqual(got['ARM_B_WHILE_A_ACTIVE'], 'GUARD_BUSY', 'a second attempt cannot replace an active one')
        self.assertEqual(got['DISARM_B'], 'NOT_OWNER')
        self.assertEqual(got['DISARM_A'], 'DISARMED')
        self.assertTrue(got['TOK_AFTER'].startswith('off:AAA'))
        self.assertEqual(got['ARM_B'], 'GUARD=')
        self.assertEqual(got['STOP_B'], 'SIGNAL_OK T')
        self.assertEqual(got['CONT_B'], 'SIGNAL_OK S')
        self.assertEqual(got['LATE_STOP_AFTER_CONT'], 'EXPIRED S', 'a pending STOP after CONT is refused')
        self.assertEqual(got['STOP_C'], 'SIGNAL_OK T')
        self.assertEqual(got['AFTER_EXPIRY'], 'S', 'the timer resumed the game')
        self.assertEqual(got['STOP_AFTER_EXPIRY'], 'EXPIRED S', 'STOP after expiry is refused')

    def test_second_attempt_cannot_cancel_the_only_timer_of_a_stopped_game(self):
        # High (r9): A stops; B tries to arm, then disarm; A's CONT must still work.
        got, out = self._linux("""
sleep 60 & D=$!
$G arm $D 30 AAA >/dev/null
echo STOP_A $($G stop $D 0 AAA) $(st $D)
echo B_ARM $($G arm $D 30 BBB)
echo B_DISARM $($G disarm $D 0 BBB) $(st $D)
echo GUARD_A $(ps -eo args | grep -c "[f]gt/freeze-guard.sh run $D 30 AAA")
echo A_CONT $($G cont $D 0 AAA) $(st $D)
$G arm $D 30 CCC >/dev/null; $G disarm $D 0 CCC >/dev/null
kill -STOP $D
echo B_ACK $($G cont $D 0 BBB) $(st $D)
kill -9 $D
""")
        self.assertEqual(got['STOP_A'], 'SIGNAL_OK T', out)
        self.assertEqual(got['B_ARM'], 'GUARD_BUSY')
        self.assertEqual(got['B_DISARM'], 'NOT_OWNER T')
        self.assertEqual(got['GUARD_A'], '1', "A's timer is still armed")
        self.assertEqual(got['A_CONT'], 'SIGNAL_OK S')
        self.assertEqual(got['B_ACK'], 'NOT_OWNER T', "another attempt's terminal state is not acknowledged")

    def test_check_verb_refuses_busy_states(self):
        got, out = self._linux("""
sleep 60 & D=$!
echo IDLE0 $($G check $D 0 x)
$G arm $D 30 AAA >/dev/null
echo ARMED $($G check $D 0 x)
$G disarm $D 0 AAA >/dev/null
echo AFTER_DISARM $($G check $D 0 x)
kill -STOP $D
echo STOPPED $($G check $D 0 x)
kill -CONT $D
( exec 9>/tmp/fgt/freeze-guard-$D.flk; flock -x 9; exec sleep 3 ) &
sleep 0.5
echo LOCKED $($G check $D 0 x)
kill -9 $D
""")
        self.assertEqual(got['IDLE0'], 'IDLE', out)
        self.assertEqual(got['ARMED'], 'BUSY_GUARD')
        self.assertEqual(got['AFTER_DISARM'], 'IDLE')
        self.assertEqual(got['STOPPED'], 'BUSY_STOPPED')
        self.assertEqual(got['LOCKED'], 'BUSY_LOCK')

    def test_lock_error_sends_no_unlocked_signal(self):
        # Medium (r9): flock failing must stop arm and STOP; the timer retries until the lock works.
        got, out = self._linux("""
sleep 60 & D=$!
mkdir -p /tmp/fakebin; printf '#!/bin/sh\\n[ -e /tmp/fgt/fail ] && exit 1\\nexec /usr/bin/flock "$@"\\n' > /tmp/fakebin/flock
chmod +x /tmp/fakebin/flock
export PATH=/tmp/fakebin:$PATH
touch /tmp/fgt/fail
echo ARM_FAIL $($G arm $D 30 AAA)
echo NO_GUARD $(ps -eo args | grep -c "[f]gt/freeze-guard.sh run")
rm /tmp/fgt/fail
$G arm $D 5 BBB >/dev/null
$G stop $D 0 BBB >/dev/null
touch /tmp/fgt/fail
echo STOP_FAIL $($G stop $D 0 BBB) $(st $D)
sleep 5
echo TIMER_BLOCKED $(st $D)
rm /tmp/fgt/fail
sleep 2
echo TIMER_RETRY_OK $(st $D)
kill -9 $D
""")
        self.assertEqual(got['ARM_FAIL'], 'LOCK_FAIL', out)
        self.assertEqual(got['NO_GUARD'], '0')
        self.assertEqual(got['STOP_FAIL'], 'LOCK_FAIL T')
        self.assertEqual(got['TIMER_BLOCKED'], 'T', 'the timer sends nothing without the lock')
        self.assertEqual(got['TIMER_RETRY_OK'], 'S', 'it retries and resumes once the lock works')

    def test_stale_cont_leaves_the_newer_attempt_stopped_and_armed(self):
        # Ownership is checked before CONT.
        got, out = self._linux("""
sleep 60 & D=$!
$G arm $D 30 AAA >/dev/null
$G disarm $D 0 AAA >/dev/null
$G arm $D 30 BBB >/dev/null
echo STOP_B $($G stop $D 0 BBB) $(st $D)
echo STALE_CONT_A $($G cont $D 0 AAA) $(st $D)
echo GUARD_B $(ps -eo args | grep -c "[f]gt/freeze-guard.sh run $D 30 BBB")
echo CONT_B $($G cont $D 0 BBB) $(st $D)
echo CONT_B_AGAIN $($G cont $D 0 BBB)
kill -9 $D
""")
        self.assertEqual(got['STOP_B'], 'SIGNAL_OK T', out)
        self.assertEqual(got['STALE_CONT_A'], 'NOT_OWNER T', 'B stays stopped')
        self.assertEqual(got['GUARD_B'], '1', 'B guard stays armed')
        self.assertEqual(got['CONT_B'], 'SIGNAL_OK S')
        self.assertEqual(got['CONT_B_AGAIN'], 'SIGNAL_OK')

    def test_first_runes_cannot_be_combined(self):
        # High (r9): spin.sh refuses this combination too.
        for bad in (['--first-combos', '3', '--first-runes', '6+'], ['--first-runes', '6+', '--first-attr-combos', '3'],
                    ['--first-runes=6+', '--first-combos=3']):
            self.reads = 0
            dev = FakeDevice()
            with self.assertRaises(fl.Refused, msg=bad):
                fl.run(args('reveal', self.tmp, solver=bad), dev)
            self.assertEqual(dev.raw, [])
        self.assertEqual(fl.solver_flags(['--first-runes', '6+'], 'reveal'), ['--first-runes', '6+'])
        self.assertEqual(fl.solver_flags(['--first-combos', '3', '--first-attr-combos', '3'], 'reveal'),
                         ['--first-combos', '3', '--first-attr-combos', '3'])

    def test_busy_guard_refuses_before_any_touch(self):
        dev = FakeDevice(guard_busy=True)
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp), dev)
        self.assertEqual(dev.raw, [])
        self.assertNotIn('STOP', dev.events)
        self.assertNotIn('arm', dev.events)

    def test_up_is_sent_before_a_slow_disarm(self):
        # Medium (r9): the finger goes up right after CONT; disarm comes after UP.
        fl.weathered = lambda *a: []
        for kw in (dict(), dict(arm_delay=0.5)):
            dev = FakeDevice(disarm_delay=0.3, **kw)
            if kw:
                fl.PRE_STOP_BUDGET = 0.2
            try:
                self.reads = 0
                fl.run(args('weather', self.tmp), dev)
            finally:
                fl.PRE_STOP_BUDGET = 3.0
            ev = dev.events
            self.assertIn('disarm', ev)
            self.assertLess(ev.index('u'), ev.index('disarm'), kw)

    # ---- round 10 findings ----
    def test_second_run_cannot_touch_while_the_first_holds_the_pid(self):
        # High: reservation before DOWN, kept through UP; the second injector sends zero packets.
        fl.weathered = lambda *a: []
        phone = {}
        first = FakeDevice(phone=phone)
        second = FakeDevice(phone=phone)
        phone['1234'] = first  # the first run holds the PID (as if it were between DOWN and UP)
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp), second)
        self.assertEqual(second.raw, [])
        self.assertNotIn('d', second.events)
        self.assertNotIn('open', second.events, 'no injector was even started')
        self.assertEqual(phone, {'1234': first}, 'the second run did not release the first reservation')

    def test_reservation_spans_down_to_up_and_is_released_after(self):
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp), dev)
        ev = dev.events
        self.assertLess(ev.index('reserve'), ev.index('d'))
        self.assertLess(ev.index('u'), ev.index('release'))
        self.assertEqual(dev.phone, {})
        # refused before touch (busy guard): released too
        dev = FakeDevice(guard_busy=True)
        self.reads = 0
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp), dev)
        self.assertIn('release', dev.events)
        self.assertEqual(dev.phone, {})

    def test_reserve_session_commands(self):
        d = fl.Device('d6c36aba')
        cmds = []
        d.push_guard = lambda timeout=15: True
        d.sh = lambda cmd, timeout=15: cmds.append(cmd) or 'RESERVED'
        self.assertTrue(d.reserve_session('1234'))
        d.sh = lambda cmd, timeout=15: cmds.append(cmd) or 'RELEASED'
        self.assertTrue(d.release_session('1234'))
        self.assertIn(' reserve 1234 0 ', cmds[0])
        self.assertIn(' release 1234 0 ', cmds[1])
        d.sh = lambda cmd, timeout=15: 'BUSY_SESSION'
        self.assertFalse(d.reserve_session('1234'))
        self.assertFalse(d.release_session('1234'), 'nothing reserved by this run')

    def test_session_reservation_on_linux(self):
        got, out = self._linux("""
sleep 60 & D=$!
echo RES_A $($G reserve $D 0 AAA)
echo RES_B $($G reserve $D 0 BBB)
echo REL_B $($G release $D 0 BBB)
echo STILL_A $($G reserve $D 0 CCC)
echo REL_A $($G release $D 0 AAA)
echo RES_C $($G reserve $D 0 CCC)
kill -9 $D
""")
        self.assertEqual(got['RES_A'], 'RESERVED', out)
        self.assertEqual(got['RES_B'], 'BUSY_SESSION')
        self.assertEqual(got['REL_B'], 'NOT_OWNER', 'only the owner releases')
        self.assertEqual(got['STILL_A'], 'BUSY_SESSION')
        self.assertEqual(got['REL_A'], 'RELEASED')
        self.assertEqual(got['RES_C'], 'RESERVED')

    def test_orbs_mode_refuses_first_runes(self):
        for bad in (['--first-runes', '6+'], ['--first-runes=6+', '--beam', '400']):
            dev = FakeDevice()
            self.reads = 0
            with self.assertRaises(fl.Refused, msg=bad):
                fl.run(args('orbs', self.tmp, solver=bad), dev)
            self.assertEqual(dev.raw, [])
            self.assertNotIn('reserve', dev.events)
        self.assertEqual(fl.solver_flags(['--first-runes', '6+'], 'reveal'), ['--first-runes', '6+'])

    def test_guard_startup_failure_leaves_nothing_active(self):
        got, out = self._linux("""
sleep 60 & D=$!
mkdir -p /tmp/fakebin; printf '#!/bin/sh\\nexit 1\\n' > /tmp/fakebin/nohup; chmod +x /tmp/fakebin/nohup
echo ARM_FAIL $(PATH=/tmp/fakebin:$PATH $G arm $D 30 AAA)
echo CHECK_AFTER $($G check $D 0 x)
echo ARM_NEXT $($G arm $D 30 BBB | cut -c1-6)
echo STOP_B $($G stop $D 0 BBB) $(st $D)
echo STOP_A_REFUSED $($G stop $D 0 AAA) $(st $D)
$G cont $D 0 BBB >/dev/null
kill -9 $D
""")
        self.assertEqual(got['ARM_FAIL'], 'GUARD_FAIL', out)
        self.assertEqual(got['CHECK_AFTER'], 'IDLE', 'no active token without a timer')
        self.assertEqual(got['ARM_NEXT'], 'GUARD=', 'a new attempt starts without manual cleanup')
        self.assertEqual(got['STOP_B'], 'SIGNAL_OK T')
        self.assertEqual(got['STOP_A_REFUSED'], 'EXPIRED T')

    def test_legacy_terminal_values_are_idle_only_when_nothing_is_live(self):
        got, out = self._linux("""
sleep 60 & D=$!
for v in off expired; do
  echo $v > /tmp/fgt/freeze-guard-$D.tok
  echo CHECK_$v $($G check $D 0 x)
  echo CONT_$v $($G cont $D 0 AAA)
  echo ARM_$v $($G arm $D 30 AAA | cut -c1-6)
  $G disarm $D 0 AAA >/dev/null
done
echo off > /tmp/fgt/freeze-guard-$D.tok
kill -STOP $D
echo CHECK_STOPPED $($G check $D 0 x)
echo ARM_STOPPED $($G arm $D 30 AAA)
kill -CONT $D
$G arm $D 30 BBB >/dev/null
echo off > /tmp/fgt/freeze-guard-$D.tok
echo CHECK_LIVE_GUARD $($G check $D 0 x)
kill -9 $D
""")
        for v in ('off', 'expired'):
            self.assertEqual(got['CHECK_' + v], 'IDLE', out)
            self.assertEqual(got['CONT_' + v], 'NOT_OWNER', 'legacy values never acknowledge CONT')
            self.assertEqual(got['ARM_' + v], 'GUARD=')
        self.assertEqual(got['CHECK_STOPPED'], 'BUSY_STOPPED')
        self.assertEqual(got['ARM_STOPPED'], 'GUARD_BUSY')
        self.assertEqual(got['CHECK_LIVE_GUARD'], 'BUSY_GUARD')

    # ---- round 11 findings ----
    def test_uncertain_reserve_reply_is_undone_with_the_saved_token(self):
        # Medium: the reply times out; the phone may have reserved. The token is saved first.
        d = fl.Device('d6c36aba')
        d.push_guard = lambda timeout=15: True
        calls = []

        def guard(verb, pid, seconds=0, timeout=15, token=None):
            calls.append((verb, token))
            if verb == 'reserve':
                raise fl.sp.TimeoutExpired('adb', 10)
            return 'RELEASED'
        d._guard = guard
        self.assertFalse(d.reserve_session('1234'))
        self.assertEqual([v for v, _ in calls], ['reserve', 'release'])
        self.assertEqual(calls[0][1], calls[1][1], 'release uses the token of the reserve request')
        self.assertEqual(d.sessions, {}, 'undone')
        # undo not confirmed: the token stays so that the caller can report the PID
        d2 = fl.Device('d6c36aba')
        d2.push_guard = lambda timeout=15: True

        def dead(verb, pid, seconds=0, timeout=15, token=None):
            raise fl.sp.TimeoutExpired('adb', 10)
        d2._guard = dead
        self.assertFalse(d2.reserve_session('1234'))
        self.assertIn('1234', d2.sessions)
        # BUSY_SESSION is certain: nothing of ours, no release attempt
        d3 = fl.Device('d6c36aba')
        d3.push_guard = lambda timeout=15: True
        calls3 = []
        d3._guard = lambda verb, *a, **k: calls3.append(verb) or 'BUSY_SESSION'
        self.assertFalse(d3.reserve_session('1234'))
        self.assertEqual(calls3, ['reserve'])
        self.assertEqual(d3.sessions, {})

    def test_run_reports_the_pid_when_the_reservation_cannot_be_undone(self):
        dev = FakeDevice(reserve_unconfirmed=True)
        with self.assertRaisesRegex(fl.Refused, 'freeze-session-1234'):
            fl.run(args('weather', self.tmp), dev)
        self.assertEqual(dev.raw, [])
        self.assertNotIn('open', dev.events)

    def test_reserve_and_release_report_real_file_errors(self):
        got, out = self._linux("""
sleep 60 & D=$!
mkdir -p /tmp/fakebin
printf '#!/bin/sh\\n/bin/mkdir "$@" && /bin/mkdir "$1/tok"\\n' > /tmp/fakebin/mkdir; chmod +x /tmp/fakebin/mkdir
echo RES_TOKEN_FAIL $(PATH=/tmp/fakebin:$PATH $G reserve $D 0 AAA)
echo SESSION_LEFT $(ls -d /tmp/fgt/freeze-session-$D 2>/dev/null | wc -l)
rm /tmp/fakebin/mkdir
echo RES_OK $($G reserve $D 0 AAA)
printf '#!/bin/sh\\ncase "$*" in *freeze-session*) exit 1;; esac\\nexec /bin/rm "$@"\\n' > /tmp/fakebin/rm; chmod +x /tmp/fakebin/rm
echo REL_FAIL $(PATH=/tmp/fakebin:$PATH $G release $D 0 AAA)
rm /tmp/fakebin/rm
echo REL_OK $($G release $D 0 AAA)
kill -9 $D
""")
        self.assertEqual(got['RES_TOKEN_FAIL'], 'RESERVE_FAIL', out)
        self.assertEqual(got['SESSION_LEFT'], '0', 'an incomplete reservation is undone')
        self.assertEqual(got['RES_OK'], 'RESERVED')
        self.assertEqual(got['REL_FAIL'], 'RELEASE_FAIL', 'a failed removal is reported')
        self.assertEqual(got['REL_OK'], 'RELEASED')
        d = fl.Device('d6c36aba')
        d.push_guard = lambda timeout=15: True
        d._guard = lambda *a, **k: 'RESERVE_FAIL'
        self.assertFalse(d.reserve_session('1234'))
        d.sessions['1234'] = 'x'
        d._guard = lambda *a, **k: 'RELEASE_FAIL'
        self.assertFalse(d.release_session('1234'))
        self.assertIn('1234', d.sessions)

    def test_linux_tests_use_private_directories(self):
        import re as _re
        got1, out1 = self._linux("echo DIR1 ${G#sh }\n")
        got2, out2 = self._linux("echo DIR2 ${G#sh }\n")
        self.assertRegex(out1, r'/tmp/fgt-[0-9a-f]{10}/freeze-guard.sh')
        self.assertNotEqual(got1.get('DIR1'), got2.get('DIR2'))

    def test_lock_waits_for_a_slow_live_owner(self):
        got, out = self._linux('''
sleep 60 & D=$!
$G arm $D 30 BBB >/dev/null
( exec 9>/tmp/fgt/freeze-guard-$D.flk; flock -x 9; exec sleep 3 ) &
sleep 0.5
S=$(ms); R=$($G stop $D 0 BBB); E=$(ms)
echo SLOW $R $(st $D) $((E-S))
kill -9 $D
''')
        r, state, took = got['SLOW'].split()
        self.assertEqual((r, state), ('SIGNAL_OK', 'T'), out)
        self.assertGreater(int(took), 2000, 'a live owner keeps the lock; nobody breaks in after 5 s or less')

    def test_lock_is_released_when_the_owner_dies(self):
        got, out = self._linux('''
sleep 60 & D=$!
$G arm $D 30 BBB >/dev/null
sh -c 'exec 9>/tmp/fgt/freeze-guard-'$D'.flk; flock -x 9; exec sleep 30' & H=$!
sleep 0.5; kill -9 $H; sleep 0.2
S=$(ms); R=$($G stop $D 0 BBB); E=$(ms)
echo DEAD $R $(st $D) $((E-S))
kill -9 $D
''')
        r, state, took = got['DEAD'].split()
        self.assertEqual((r, state), ('SIGNAL_OK', 'T'), out)
        self.assertLess(int(took), 1500)

    def test_saved_locked_rune_screen_is_not_ordinary(self):
        img = cv2.resize(cv2.imread(str(FX / 'locks-ref.png')), (1080, 2340))
        self.assertIsNone(REAL_ORDINARY(img))

    def test_recorder_that_is_not_alive_is_refused(self):
        # Medium 2
        dev = FakeDevice(rec_alive=False)
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp, record=True), dev)
        self.assertNotIn('d', dev.events)

    def test_record_alive_needs_name_in_cmdline(self):
        d = fl.Device('d6c36aba')
        d.sh = lambda cmd, timeout=15: 'screenrecord /sdcard/fp-1.mp4 '
        self.assertTrue(d.record_alive('9', 'fp-1.mp4'))
        d.sh = lambda cmd, timeout=15: ''
        self.assertFalse(d.record_alive('9', 'fp-1.mp4'))

    def test_recorder_cleanup_exception_returns_3(self):
        # Medium 3
        fl.weathered = lambda *a: []
        dev = FakeDevice()

        def boom(*a, **k):
            raise sp_timeout()
        sp_timeout = fl.sp.TimeoutExpired.__call__ if False else (lambda: fl.sp.TimeoutExpired('adb', 60))
        dev.record_stop = boom
        self.assertEqual(fl.run(args('weather', self.tmp, record=True), dev), 3)

    def test_late_interrupt_after_touch_returns_3(self):
        # Medium 4: Ctrl+C after DOWN, even while the outcome is logged.
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        orig_run, orig_dev = fl.run, fl.Device
        fl.Device = lambda serial: dev

        def late(a, d=None):
            code = orig_run(a, d)
            a.touched = True
            raise KeyboardInterrupt
        fl.run = late
        try:
            self.assertEqual(fl.main(['weather', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2',
                                      '--serial', 'x']), 3)
        finally:
            fl.run, fl.Device = orig_run, orig_dev


class Work20e(Base):
    """First live run (2026-12-06): exit code after a normal MaaTouch end; enhanced runes."""

    def test_maatouch_normal_end_137_after_up_is_not_a_failure(self):
        # Header-only sessions on the phone ended with rc 137 ("Killed") every time.
        self.assertIn(137, fl.MAATOUCH_END_CODES)
        fl.autospin_ordinary = lambda img, timeout=30, **k: None  # reveal: no route, released in place
        dev = FakeDevice(mt_exit=137)
        self.assertEqual(fl.run(args('reveal', self.tmp), dev), 4, 'released in place, turn used')
        self.assert_safe_end(dev)
        fl.weathered = lambda *a: []
        fl.autospin_ordinary = lambda img, timeout=30, **k: [r[:] for r in self.board]
        self.reads = 0
        self.assertEqual(fl.run(args('weather', self.tmp), FakeDevice(mt_exit=137)), 0)

    def test_other_exit_codes_and_a_failed_up_stay_uncertain(self):
        fl.autospin_ordinary = lambda img, timeout=30, **k: None
        for rc in (1, 2, -9, 143, 255):
            self.reads = 0
            self.assertEqual(fl.run(args('reveal', self.tmp), FakeDevice(mt_exit=rc)), 3, rc)
        self.reads = 0
        dev = FakeDevice(mt_exit=137, zero_write=True)  # DOWN refused: real uncertainty
        self.assertEqual(fl.run(args('reveal', self.tmp), dev), 3)

    def test_shadow_enhanced_variant_is_its_base_colour(self):
        row = lambda first: ' | '.join([first] + ['fire:normal 1.000'] * 5)
        text = chr(10).join([row('dark:enhanced 0.851')] + [row('wood:normal 1.000')] * 4)
        cells = fl.parse_shadow(text)
        self.assertEqual(cells[0][0][:2], ('d', 0.851))
        self.assertEqual(cells[0][0][2], 'enhanced')
        for variant in ('shocked', 'locked', 'weathered', 'frozen', 'other'):
            c = fl.parse_shadow(chr(10).join([row(f'dark:{variant} 0.9')] + [row('wood:normal 1.000')] * 4))
            self.assertEqual(c[0][0][0], '?', variant)

    def _live_frame(self):
        """The saved live frame, with the cell above the held finger, (1,3), replaced by the pixels of
        (0,3): autospin calls that finger-overlay cell unknown, which is a separate problem."""
        img = cv2.imread(str(FX / 'enhanced-dark-frozen.png'))
        x0, y0 = fl.cell_center((0, 3))
        x1, y1 = fl.cell_center((1, 3))
        img[y1 - 90:y1 + 90, x1 - 90:x1 + 90] = img[y0 - 90:y0 + 90, x0 - 90:x0 + 90]
        return img

    def _classify_pinned(self, img, overlay):
        """The real classifier logic (hue check, confidence rule) on the shadow output pinned in a fixture:
        the local model is ignored by git and every run would append to the real shadow.jsonl log."""
        text = (FX / 'enhanced-dark-frozen.shadow.txt').read_text(encoding='utf-8')
        orig = fl.sp.run
        calls = []

        def run(cmd, *a, **k):
            calls.append(cmd)
            if any('shadow_board.py' in str(x) for x in cmd):
                return argparse.Namespace(stdout=text, returncode=0)
            return orig(cmd, *a, **k)
        fl.sp.run = run
        try:
            b = REAL_CLASSIFY(self.tmp / 'frame.png', img, overlay)
        finally:
            fl.sp.run = orig
        self.assertEqual(len(calls), 1)
        return b

    def test_real_enhanced_dark_cell_from_the_live_run(self):
        # probe2/frozen.png of the first live run: cell (2,1) is an enhanced Dark rune.
        img = self._live_frame()
        b = self._classify_pinned(img, {(1, 4), (1, 3)})
        self.assertEqual(b[1][2], 'd')
        self.assertEqual(b.enhanced, {(2, 1): 'd'})
        self.assertFalse(any('?' in r for r in b), [''.join(r) for r in b])
        # the independent reader reads that cell as the electric candidate in one frame
        self.assertIsNone(REAL_ORDINARY(img), 'without the enhanced hint the board is refused')
        self.assertEqual(REAL_ORDINARY(img, enhanced=b.enhanced), [r[:] for r in b])

    def test_unknown_cell_on_the_live_frame_is_still_refused(self):
        # The untouched frame has an unknown cell above the held finger: refused even with the hint.
        img = cv2.imread(str(FX / 'enhanced-dark-frozen.png'))
        self.assertIsNone(REAL_ORDINARY(img, enhanced={(2, 1): 'd'}))

    def test_unknown_flag_blocks_the_enhanced_fallback(self):
        # Medium (r13): autospin rejected (0,0) as unknown but still printed a colour for it.
        names = ['Wood:35.178.104:1'] + ['Fire:213.36.16:0'] * 29
        names[8] = 'Water^:225.77.237:0'  # enhanced Dark at (2,1)
        orig = fl.sp.run
        try:
            fl.sp.run = lambda *a, **k: argparse.Namespace(
                returncode=0, stdout=('[TOS] CELL_RGB=' + ','.join(names) + '\n[TOS] ABORT=x\n').encode())
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png'), enhanced={(2, 1): 'd'}))
            names[0] = 'Wood:35.178.104:0'
            got = REAL_ORDINARY(frame('hud-pve.png'), enhanced={(2, 1): 'd'})
            self.assertEqual(got[1][2], 'd')
            names[5] = 'Fire:213.36.16'  # a malformed entry (no unknown flag) is refused too
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png'), enhanced={(2, 1): 'd'}))
            self.assertFalse(fl.enhanced_as_candidate('Water^:225.77.237:1', 'd'))
        finally:
            fl.sp.run = orig

    def test_crop_of_the_enhanced_cell_pasted_elsewhere(self):
        img = self._live_frame()
        crop = cv2.imread(str(FX / 'enhanced-dark-cell.png'))
        self.assertEqual(crop.shape[:2], (180, 180))
        x, y = fl.cell_center((5, 4))
        img[y - 90:y + 90, x - 90:x + 90] = crop
        got = REAL_ORDINARY(img, enhanced={(2, 1): 'd', (5, 4): 'd'})
        self.assertIsNotNone(got)
        self.assertEqual(got[4][5], 'd')
        self.assertEqual(got[1][2], 'd')
        self.assertIsNone(REAL_ORDINARY(img, enhanced={(2, 1): 'd'}), 'the pasted cell needs its own hint')

    def test_cell_rgb_alone_never_reaches_adb(self):
        # High (r13): --cell-rgb without the offline frame mode must be rejected before any subprocess.
        import subprocess
        pre = self.tmp / 'block.js'
        pre.write_text("const cp = require('child_process');\n"
                       "for (const k of ['exec','execSync','execFile','execFileSync','spawn','spawnSync','fork'])\n"
                       "  cp[k] = () => { console.log('SUBPROCESS_BLOCKED ' + k); process.exit(77); };\n",
                       encoding='utf-8')
        auto = str(ROOT_DIR / 'phone/autospin.js')
        full = ['--turn-frame', '--dry', '--inspect-cells']
        for extra in (['--cell-rgb'], ['--cell-rgb', '--dry'], ['--cell-rgb', '--turn-frame', '--dry'],
                      ['--cell-rgb', '--inspect-cells'], ['--cell-rgb', '--turn-frame', '--inspect-cells'],
                      # other spellings (r14): value forms, other separators and case, repeats, prefixes
                      ['--cell-rgb=true'], ['--cell-rgb=1'], ['--cell-rgb='], ['--cell_rgb'], ['--CELL-RGB'],
                      ['--cellrgb'], ['--cell-rgbx'], ['--Cell_Rgb=true', '--dry'],
                      ['--cell-rgb=true'] + full, ['--cell_rgb'] + full, ['--cell-rgb', '--cell-rgb'] + full,
                      ['--cell-rgb', '--cell-rgb=1'] + full):
            r = subprocess.run(['node', '-r', str(pre), auto] + extra, input=b'', capture_output=True, timeout=60)
            out = (r.stdout + r.stderr).decode(errors='replace')
            self.assertNotEqual(r.returncode, 0, extra)
            self.assertNotIn('SUBPROCESS_BLOCKED', out, extra)
            self.assertIn('--cell-rgb only with', out, extra)
        # with all three flags it stays offline: an empty frame is refused, again without a subprocess
        r = subprocess.run(['node', '-r', str(pre), auto, '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'],
                           input=b'', capture_output=True, timeout=60)
        out = (r.stdout + r.stderr).decode(errors='replace')
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn('SUBPROCESS_BLOCKED', out)
        self.assertIn('Incomplete turn frame', out)

    def test_maatouch_death_before_the_close_is_uncertain(self):
        # Medium (r13): UP was written to a pipe, but the process was gone before the close.
        fl.autospin_ordinary = lambda img, timeout=30, **k: None
        for rc in (137, 0, 1):
            self.reads = 0
            dev = FakeDevice(mt_exit=137, early_exit=rc)
            self.assertEqual(fl.run(args('reveal', self.tmp), dev), 3, rc)
            self.assertEqual(dev.events.count('u'), 1, 'UP is never resent')

    def test_eof_in_the_status_queue_before_the_close_is_uncertain(self):
        # Medium (r14): EOF arrived (reader thread) before the close, poll() still says running.
        fl.autospin_ordinary = lambda img, timeout=30, **k: None
        for where in ('d', 'u'):  # EOF before UP, EOF after UP
            self.reads = 0
            dev = FakeDevice(mt_exit=137, eof_at=where)
            self.assertEqual(fl.run(args('reveal', self.tmp), dev), 3, where)
            self.assertEqual(dev.events.count('u'), 1, 'exactly one UP')
        self.reads = 0
        self.assertEqual(fl.run(args('reveal', self.tmp), FakeDevice(mt_exit=137)), 4, 'normal end is still 4')

    def test_status_stream_must_reach_eof_after_the_close(self):
        fl.autospin_ordinary = lambda img, timeout=30, **k: None
        self.reads = 0
        fl.EOF_WAIT = 0.2
        try:
            self.assertEqual(fl.run(args('reveal', self.tmp), FakeDevice(mt_exit=137, no_eof=True)), 3)
            self.reads = 0
            self.assertEqual(fl.run(args('reveal', self.tmp), FakeDevice(mt_exit=137)), 4, 'with EOF: normal end')
        finally:
            fl.EOF_WAIT = 3.0

    def test_enhanced_candidate_rule_is_strict(self):
        ok = fl.enhanced_as_candidate
        self.assertTrue(ok('Water^:225.77.237', 'd'))
        self.assertTrue(ok('Water^:220.80.230', 'd'))
        self.assertFalse(ok('Water^:225.77.237', 'w'), 'wrong colour')
        self.assertFalse(ok('Water^:172.248.247', 'w'), 'a real electric colour')
        self.assertFalse(ok('Water^:191.251.250', 'd'))
        self.assertFalse(ok('Water^:200.77.237', 'd'), 'too far from the signature')
        self.assertFalse(ok('Heart&:225.77.237', 'd'), 'a curse is not an enhanced rune')
        self.assertFalse(ok('Water!:225.77.237', 'd'), 'a briar is not an enhanced rune')
        self.assertFalse(ok('Water^:225.77.237', 'g'), 'no enhanced Wood signature is known')
        self.assertFalse(ok('Water^:bad', 'd'))

    def test_other_special_cells_still_refuse_with_the_enhanced_hint(self):
        names = ['Water^:225.77.237:0'] + ['Fire:213.36.16:0'] * 28 + ['Heart&:199.98.131:0']
        orig = fl.sp.run
        try:
            fl.sp.run = lambda *a, **k: argparse.Namespace(
                returncode=0, stdout=('[TOS] CELL_RGB=' + ','.join(names) + '\n[TOS] ABORT=x\n').encode())
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png'), enhanced={(0, 0): 'd'}))
            names[-1] = 'Fire:213.36.16:0'
            got = REAL_ORDINARY(frame('hud-pve.png'), enhanced={(0, 0): 'd'})
            self.assertEqual(got[0][0], 'd')
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png'), enhanced={(1, 0): 'd'}), 'hint for another cell')
            self.assertIsNone(REAL_ORDINARY(frame('hud-pve.png'), enhanced={}), 'no hint: refused')
        finally:
            fl.sp.run = orig

    def test_reveal_run_accepts_a_board_with_an_enhanced_rune(self):
        board = [r[:] for r in self.board]
        enhanced = {(2, 1): board[1][2]}
        fl.autospin_ordinary = lambda img, timeout=30, enhanced=None: (
            [r[:] for r in board] if enhanced == {(2, 1): board[1][2]} else None)
        orig = fl.classify

        def cls(png, img, overlay, timeout=20):
            b = fl.Board([r[:] for r in board])
            b.enhanced = dict(enhanced)
            return b
        fl.classify = cls
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('reveal', self.tmp), dev), 0)
        finally:
            fl.classify = orig


class Weather(Base):
    def test_route_avoids_weathered_cell(self):
        self.board = board('w7-board.txt')
        self.swap = ((5, 0), (4, 0))
        fl.weathered = lambda pre, frozen, held: [(4, 1), (2, 3)]
        dev = FakeDevice()
        code = fl.run(args('weather', self.tmp, start=(5, 0), step=(4, 0)), dev)
        self.assertEqual(code, 0)
        self.assert_safe_end(dev)
        path = fl.route((self.tmp / 'plan-plan.log').read_text(encoding='utf-8'))
        self.assertEqual(path[0], (4, 0))
        self.assertFalse({(4, 1), (2, 3)} & set(path))
        self.assertIn('d!', (self.tmp / 'board-plan.txt').read_text())
        expected = [f'm 0 {x} {y} 100\nc\n' for x, y in fl.points(path)] + ['u 0\nc\n']
        self.assertEqual(dev.after_cont(), expected)

    def test_plan_rejects_blocked_path(self):
        b = board('w7-board.txt')
        p = fl.plan(b, (4, 0), self.tmp, SOLVER, blocked=[(4, 1), (3, 0), (5, 0)])
        self.assertTrue(p is None or not ({(4, 1), (3, 0), (5, 0)} & set(p)))

    def test_disagreeing_frozen_board_releases(self):
        orig = fl.classify

        def cls(png, img, overlay, timeout=20):
            b = orig(png, img, overlay)
            if self.reads > 1:
                b[4][0] = 'd' if b[4][0] != 'd' else 'w'
            return b
        fl.classify = cls
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp), dev), 4)
        self.assert_safe_end(dev)

    def test_marked_cell_with_other_rune_releases(self):
        orig = fl.classify

        def cls(png, img, overlay, timeout=20):
            b = orig(png, img, overlay)
            if self.reads > 1:
                b[1][4] = 'w' if b[1][4] != 'w' else 'f'
            return b
        fl.classify = cls
        fl.weathered = lambda *a: [(4, 1)]
        self.assertEqual(fl.run(args('weather', self.tmp), FakeDevice()), 4)

    def test_board_mismatch_rules(self):
        exp = board('703-board.txt')
        got = [r[:] for r in exp]
        got[1][4] = '?'
        self.assertEqual(fl.board_mismatch(got, exp, marks=[(4, 1)]), [])
        self.assertEqual(fl.board_mismatch(got, exp), [(4, 1)])
        self.assertEqual(fl.board_mismatch(None, exp), ['unreadable'])


class Reveal(Base):
    def test_overlay_needs_hue_even_with_high_confidence(self):
        img = np.zeros((2340, 1080, 3), np.uint8)  # blank cells: no hue evidence
        text = chr(10).join(' | '.join(['fire:normal 1.000'] * 6) for _ in range(5))
        orig_run = fl.sp.run
        fl.classify = self.saved[0]
        try:
            fl.sp.run = lambda *a, **k: argparse.Namespace(stdout=text)
            b = fl.classify(Path('x.png'), img, overlay={(3, 2)})
        finally:
            fl.sp.run = orig_run
        self.assertEqual(b[2][3], '?')
        self.assertEqual(b[0][0], 'f')


class RevealRun(Base):
    def test_incomplete_reveal_releases_with_only_up(self):
        orig = fl.classify

        def cls(png, img, overlay, timeout=20):
            b = orig(png, img, overlay)
            b[0][0] = '?'
            return b
        fl.classify = cls
        dev = FakeDevice()
        self.assertEqual(fl.run(args('reveal', self.tmp), dev), 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])


class Cli(Base):
    def test_documented_commands_parse(self):
        seen = []
        orig = fl.run
        fl.run = lambda a, dev=None: seen.append(a) or 1
        try:
            for cmd in (['weather', '--run', str(self.tmp), '--start', '5,0', '--step', '4,0', '--record', '--',
                         '--first-combos', '4+', '--beam', '800', '--max-path', '30'],
                        ['reveal', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2', '--record', '--',
                         '--first-combos', '3+', '--beam', '600', '--max-path', '30'],
                        ['orbs', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2', '--record', '--',
                         '--beam', '600', '--max-path', '30']):
                self.assertEqual(fl.main(cmd), 1)
        finally:
            fl.run = orig
        self.assertEqual([a.mode for a in seen], ['weather', 'reveal', 'orbs'])
        self.assertEqual(seen[0].start, (5, 0))
        self.assertEqual(seen[2].solver, ['--beam', '600', '--max-path', '30'])


if __name__ == '__main__':
    unittest.main(verbosity=1)
