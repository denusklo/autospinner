"""Offline tests for freeze_live.py. Fake device; the solver runs for real on saved boards."""
import argparse
import contextlib
import functools
import io
import shutil
import sys
import json
import os
import queue
import re
import tempfile
import scratch  # work order 106: remove_tree (a folder with a file that is still held does not fail the test)
import threading
import time
import unittest
from unittest.mock import patch
from pathlib import Path

import cv2
import numpy as np

import freeze_live as fl
import subprocess_cache
from freeze_probe import first_batch

FX = Path(__file__).resolve().parent / 'fixtures/freeze-live'
ROOT_DIR = Path(__file__).resolve().parents[4]
ORB_FX = FX.parent / 'orbs'
sys.path.insert(0, str(ROOT_DIR / 'phone/tools'))
import orb_count as oc  # noqa: E402
# These tests cover the enhanced-signature parser. The user-answer requirement for enhanced runes
# (special_cells.require_answers) has its own tests in test_special_cells.py.
import special_cells
special_cells.require_answers = lambda *args, **kw: None
# The Node solver, the cell reader and the shadow reader are deterministic: replay their saved output.
subprocess_cache.install()


class VirtualClock:
    """A deterministic clock for freeze_live and the fake device. Nothing in the tests waits for real.

    sleep(), join() and get() block the calling thread on the virtual time. Virtual time advances only when
    EVERY participating thread (the test thread and the threads started through spawn()) is blocked, and then
    jumps to the earliest wake-up. A thread that is merely slow (a loaded machine) is running, so time stands
    still: the order of events no longer depends on the speed of the machine. Blocked threads re-check their
    condition every millisecond of real time because any thread can make it true (a queue put, a thread exit).
    """
    def __init__(self):
        self.now = 1000.0
        self.cv = threading.RLock()
        self.running = 1          # the test thread
        self.waiting = {}         # thread id -> (wake time or None, ready predicate)

    def monotonic(self):
        return self.now

    def __getattr__(self, name):   # time(), time_ns(), perf_counter() ... stay real
        return getattr(time, name)

    def _block(self, ready, wake):
        me = threading.get_ident()
        with self.cv:
            while True:
                if ready():
                    return True
                if wake is not None and self.now >= wake:
                    return False
                self.running -= 1
                self.waiting[me] = (wake, ready)
                try:
                    if self.running <= 0 and not any(r() for _, r in self.waiting.values()):
                        due = [w for w, _ in self.waiting.values() if w is not None]
                        if due and min(due) > self.now:
                            self.now = min(due)
                            continue   # time moved: re-check at once (finally restores the counters)
                    self.cv.release()          # poll: any thread can make the condition true
                    try:
                        time.sleep(0.0005)
                    finally:
                        self.cv.acquire()
                finally:
                    self.waiting.pop(me, None)
                    self.running += 1

    def sleep(self, seconds):
        if seconds > 0:
            self._block(lambda: False, self.now + seconds)

    def spawn(self, target):
        def run():
            try:
                target()
            finally:
                with self.cv:
                    self.running -= 1
        with self.cv:
            self.running += 1
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        return worker

    def join(self, worker, timeout):
        self._block(lambda: not worker.is_alive(), self.now + timeout)

    def event(self):
        clock = self
        class VirtualEvent:
            def __init__(self): self.flag = False
            def set(self): self.flag = True
            def clear(self): self.flag = False
            def is_set(self): return self.flag
            def wait(self, timeout=None):
                clock._block(lambda: self.flag, None if timeout is None else clock.now + timeout)
                return self.flag
        return VirtualEvent()

    def thread(self, target, args=(), daemon=True):
        clock = self
        class VirtualThread:
            def start(self):
                self.worker = clock.spawn(lambda: target(*args))
            def join(self, timeout=None):
                clock.join(self.worker, 1e9 if timeout is None else timeout)
            def is_alive(self):
                return self.worker.is_alive()
        return VirtualThread()

    def get(self, lines, timeout):
        if not self._block(lambda: not lines.empty(), self.now + timeout):
            raise queue.Empty
        try:
            return lines.get_nowait()
        except queue.Empty:
            raise


CLOCK = VirtualClock()
fl.time = CLOCK
fl.CLOCK = CLOCK


def real_time(test):
    """Decorator: this test needs real elapsed time (a real worker thread or pipe). It uses the real clock."""
    def wrapper(self, *args, **kw):
        saved = fl.time, fl.CLOCK
        fl.time, fl.CLOCK = time, fl.RealClock()
        try:
            return test(self, *args, **kw)
        finally:
            fl.time, fl.CLOCK = saved
    wrapper.__name__ = test.__name__
    wrapper.__doc__ = test.__doc__
    return wrapper
REAL_ORDINARY = fl.autospin_ordinary
REAL_CLASSIFY = fl.classify
SOLVER = ['--beam', '400', '--max-path', '30']


# Encoding a 1080x2340 PNG costs 20 ms and the tests save the same few frames hundreds of times: encode each
# distinct image once and write the saved bytes (the file is identical to what cv2.imwrite would write).
_real_imwrite = cv2.imwrite
_png_bytes = {}


def _cached_imwrite(path, img, params=None):
    if params is not None or not str(path).lower().endswith('.png') or not isinstance(img, np.ndarray):
        return _real_imwrite(path, img) if params is None else _real_imwrite(path, img, params)
    import zlib
    data = np.ascontiguousarray(img).data
    key = (img.shape, zlib.crc32(data))
    data = _png_bytes.get(key)
    if data is None:
        ok, encoded = cv2.imencode('.png', img)
        if not ok:
            return False
        data = _png_bytes[key] = encoded.tobytes()
    Path(path).write_bytes(data)
    return True


cv2.imwrite = _cached_imwrite


# The orb counter is deterministic (template matching on the frame): compute each distinct frame once. Tests that
# need a failing detector replace oc.count_orbs themselves, which still works.
_real_count_orbs = oc.count_orbs
_orb_results = {}


def _cached_count_orbs(frozen, *args, **kw):
    import copy
    import zlib
    if not isinstance(frozen, np.ndarray):
        return _real_count_orbs(frozen, *args, **kw)   # None, a bad shape: the real refusal
    key = (frozen.shape, zlib.crc32(np.ascontiguousarray(frozen).data), args, tuple(sorted(kw.items())))
    if key not in _orb_results:
        _orb_results[key] = _real_count_orbs(frozen, *args, **kw)
    return copy.deepcopy(_orb_results[key])


oc.count_orbs = _cached_count_orbs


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
        if self.dev.slow_at and b.startswith(b'm') and 'CONT' in self.dev.events:
            self.dev.mcount += 1
            if self.dev.mcount == self.dev.slow_at[0]:
                CLOCK.sleep(self.dev.slow_at[1])  # one slow write, e.g. the last one
        if self.dev.write_delay and b.startswith(b'm') and 'CONT' in self.dev.events:
            CLOCK.sleep(self.dev.write_delay)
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
                 write_delay=0, injector_late=None, arm_delay=0, guard_busy=False, disarm_delay=0, phone=None, reserve_unconfirmed=False, early_exit=None, no_eof=False, eof_at=None, frozen_shade=0, video_bytes=b'fake video', slow_at=None, video_remove_fail=False, video_partial=False):
        self.events, self.shell, self.stream, self.timeouts, self.raw = [], [], [], [], []
        self.zero_write, self.guard_fail, self.prechecks, self.rec_pid = zero_write, guard_fail, 0, rec_pid
        self.injector, self.png_interrupt, self.frozen_timeout = injector, png_interrupt, frozen_timeout
        self.arm_ok, self.rec_alive, self.disarm_ok, self.guard_args = arm_ok, rec_alive, disarm_ok, []
        self.push_ok, self.cont_delay, self.write_delay = push_ok, cont_delay, write_delay
        self.injector_late, self.arm_delay = injector_late, arm_delay
        self.guard_busy, self.disarm_delay = guard_busy, disarm_delay
        self.reserve_unconfirmed = reserve_unconfirmed
        self.early_exit, self.no_eof, self.eof_at = early_exit, no_eof, eof_at
        self.video_bytes = video_bytes
        self.slow_at, self.video_remove_fail, self.mcount = slow_at, video_remove_fail, 0
        self.video_partial = video_partial
        self.sessions = {}
        self.phone = phone if phone is not None else {}  # shared by two fake runs on the same phone
        pre_down = frame(hud, pre_down_shade)
        if cell_change:
            x, y = fl.cell_center(cell_change)
            pre_down[y - 50:y + 50, x - 50:x + 50] = (40, 200, 40)
        self.frames = [frame(hud), pre_down, frame(frozen_hud or hud, frozen_shade)]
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
        CLOCK.sleep(self.arm_delay)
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
        CLOCK.sleep(self.disarm_delay)
        self.events.append('disarm')
        return self.disarm_ok

    def record_alive(self, pid, name):
        return self.rec_alive

    def signal(self, sig, pid, timeout=15):
        self.timeouts.append((sig, timeout))
        if sig == 'STOP' and self.stop_delay:
            CLOCK.sleep(self.stop_delay)
        if sig == 'CONT' and self.cont_raises:
            self.cont_raises -= 1
            self.events.append('CONT-interrupted')
            raise KeyboardInterrupt
        if sig == 'CONT' and self.cont_delay:
            CLOCK.sleep(self.cont_delay)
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
        Path(out).write_bytes(self.video_bytes)
        if self.video_partial:  # a failed pull that left a partial local file
            return f'not saved; remote copy kept at /sdcard/{name}'
        if self.video_remove_fail:
            return f'{out} (saved, but the phone copy was NOT removed: /sdcard/{name})'
        return str(out)

    def after_cont(self):
        """Packets sent after the last confirmed CONT."""
        if 'CONT' not in self.events:
            return []
        i = len(self.events) - 1 - self.events[::-1].index('CONT')
        return [t for k, t in self.stream if k > i]


def args(mode, run, **kw):
    a = dict(mode=mode, run=str(run), start=(2, 2), step=(3, 2), serial='FAKE0001', record=False, solver=SOLVER,
             move_budget=60.0)
    a.update(kw)
    return argparse.Namespace(**a)


class Base(unittest.TestCase):
    def setUp(self):
        # The orb prompt (with the answer path) is shown on the console at once; its log file line is written
        # after the release. The fake agents therefore read the path from the captured console, like the real one.
        self._stdout = io.StringIO()
        self._redirect = contextlib.redirect_stdout(self._stdout)
        self._redirect.__enter__()
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(scratch.remove_tree, self.tmp)   # work order 106 (issue #74): every test made a folder (fake session with frames) and left it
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
        self._redirect.__exit__(None, None, None)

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
        self.assertEqual(fl.Device('FAKE0001').a[:3], ['adb', '-s', 'FAKE0001'])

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
        fl.weathered = lambda *a: (CLOCK.sleep(0.8), orig(*a))[1]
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
        d = fl.Device('FAKE0001')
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
    def run_orbs(self, answer, delay=0.5, frozen=None, **kw):
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
        dev = FakeDevice()
        if frozen is not None:
            dev.frames[2] = frozen
        if answer is not None:
            def later():
                end = time.time() + 30
                seen = len(re.findall(r'write the orb count \(3, 4 or 5\) to (\S+)', self._stdout.getvalue()))  # prompts of earlier runs in this test
                while time.time() < end:
                    found = re.findall(r'write the orb count \(3, 4 or 5\) to (\S+)', self._stdout.getvalue())
                    if len(found) > seen:  # the prompt of THIS run
                        CLOCK.sleep(delay)
                        Path(found[-1]).write_text(answer)
                        return
                    CLOCK.sleep(0.05)
            CLOCK.thread(target=later).start()
        return fl.run(args('orbs', self.tmp, **kw), dev), dev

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

    def test_fast_profile_applies_to_opening_and_resumed_route(self):
        with patch.dict(os.environ, TOS_DRAG_PROFILE='fast'):
            code, dev = self.run_orbs('3')
        self.assertEqual(code, 0); self.assert_safe_end(dev)
        path = fl.route((self.tmp/'plan-3.log').read_text(encoding='utf-8'))
        moves = lambda cells: [f'm 0 {x} {y} 100\nc\n' for x, y in fl.points(cells, fl.touch_profile.FAST)]
        self.assertEqual(dev.after_cont(), moves(path) + ['u 0\nc\n'])
        self.assertEqual([p for _,p in dev.stream if p.startswith('m ')], moves(self.swap) + moves(path))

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
        d = fl.Device('FAKE0001')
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
        d = fl.Device('FAKE0001')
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
        real = CLOCK.sleep

        def sleep(x):
            if x == 6:
                raise KeyboardInterrupt
            real(x)
        fl.time = argparse.Namespace(sleep=sleep, monotonic=CLOCK.monotonic, time=time.time, time_ns=time.time_ns)
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, record=True), dev), 3)
        finally:
            fl.time = CLOCK
        self.assertEqual(dev.events.count('rec-stop'), 1)

    def test_record_stop_reports_a_phone_copy_that_stays(self):
        d = fl.Device('FAKE0001')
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
        d = fl.Device('FAKE0001')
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
        d2 = fl.Device('FAKE0001')  # not armed: plain kill (used by tests and by old callers)
        d2.sh = lambda cmd, timeout=15: cmds.append(cmd) or 'SIGNAL_OK'
        self.assertTrue(d2.signal('CONT', '77'))
        self.assertIn('kill -CONT 77', cmds[-1])

    def test_disarm_not_owner_is_not_an_error_but_keeps_token_logic(self):
        d = fl.Device('FAKE0001')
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
        t0 = CLOCK.monotonic()
        try:
            dev = FakeDevice(stop_delay=0.8)
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            fl.PRE_STOP_BUDGET = 3.0
        self.assertEqual(code, 4)
        self.assertEqual(dev.npng, 2, 'no frozen capture')
        self.assertLess(CLOCK.monotonic() - t0, 8, 'no planning and no 40 s answer wait')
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
        # The result of this script on a real sh is saved (fixtures/freeze-live/guard-shell-cache.json). It is
        # keyed by the guard script and the test body, so a changed script runs for real again. Regenerate with
        # regen_subprocess_cache.py (needs WSL; node docs/shared-harness/regen-test-caches.js does not record this cache).
        cache_key = subprocess_cache.shell_key(fl.GUARD_SH, body)
        saved = subprocess_cache.shell_get(cache_key)
        if saved is not None:
            return {l.split()[0]: ' '.join(l.split()[1:]) for l in saved.splitlines() if l[:1].isupper()}, saved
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
        subprocess_cache.shell_put(cache_key, out)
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
        d = fl.Device('FAKE0001')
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
        d = fl.Device('FAKE0001')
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
        d2 = fl.Device('FAKE0001')
        d2.push_guard = lambda timeout=15: True

        def dead(verb, pid, seconds=0, timeout=15, token=None):
            raise fl.sp.TimeoutExpired('adb', 10)
        d2._guard = dead
        self.assertFalse(d2.reserve_session('1234'))
        self.assertIn('1234', d2.sessions)
        # BUSY_SESSION is certain: nothing of ours, no release attempt
        d3 = fl.Device('FAKE0001')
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
        d = fl.Device('FAKE0001')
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
        # Work order 134: the half-size fixture is enlarged as the tools enlarge a half frame (native_frame: the same pixels on every machine).
        # Before, `cv2.resize(..., (1080, 2340))` (linear) gave other pixels on macOS arm64, so another reading of the frame and a cache miss.
        import native_frame
        img = native_frame.to_native(cv2.imread(str(FX / 'locks-ref.png')))
        self.assertEqual(img.shape, (2340, 1080, 3))
        self.assertIsNone(REAL_ORDINARY(img))

    def test_recorder_that_is_not_alive_is_refused(self):
        # Medium 2
        dev = FakeDevice(rec_alive=False)
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp, record=True), dev)
        self.assertNotIn('d', dev.events)

    def test_record_alive_needs_name_in_cmdline(self):
        d = fl.Device('FAKE0001')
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
            t0 = CLOCK.monotonic()
            self.assertEqual(fl.run(args('reveal', self.tmp), FakeDevice(mt_exit=137, no_eof=True)), 3)
            without_eof = CLOCK.monotonic() - t0
            self.reads = 0
            t0 = CLOCK.monotonic()
            self.assertEqual(fl.run(args('reveal', self.tmp), FakeDevice(mt_exit=137)), 4, 'with EOF: normal end')
            with_eof = CLOCK.monotonic() - t0
            # the missing EOF costs exactly the (virtual) EOF wait: it is bounded, not open-ended
            self.assertAlmostEqual(without_eof - with_eof, fl.EOF_WAIT, delta=0.05)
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


class Demo22(Base):
    """Work order 22: --demo (weather and orbs)."""

    run_orbs = Orbs.run_orbs

    def w7(self):
        self.board = board('w7-board.txt')
        self.swap = ((5, 0), (4, 0))
        return dict(start=(5, 0), step=(4, 0))

    def expected(self):
        e = [r[:] for r in self.board]
        e[0][5], e[0][4] = e[0][4], e[0][5]
        return e

    def summaries(self):
        return sorted(self.tmp.glob('demo-*-summary.json'))

    def summary(self):
        files = self.summaries()
        self.assertEqual(len(files), 1, files)
        return json.loads(files[0].read_text(encoding='utf-8'))

    def test_safe_route_is_verified_by_replay(self):
        self.w7()
        e = self.expected()
        rows = [''.join(r) for r in e]
        path = fl.safe_route(e, (4, 0), [(4, 1), (2, 3)])
        self.assertEqual(path, [(4, 0), (4, 1)])
        # every prefix, including the last swap into the target, makes zero combos
        for k in range(1, len(path)):
            self.assertEqual(first_batch(rows, path[:k + 1]), 0)
        # try every single target: the result is None or a verified route that stops on first contact
        longer = 0
        for tx in range(6):
            for ty in range(5):
                tgt = (tx, ty)
                if tgt == (4, 0):
                    continue
                got = fl.safe_route(e, (4, 0), [tgt, (0, 4)])
                if got is None:
                    continue
                self.assertEqual(got[0], (4, 0))
                self.assertIn(got[-1], (tgt, (0, 4)))
                self.assertFalse({tgt, (0, 4)} & set(got[:-1]), 'never crosses a target before its end')
                self.assertLessEqual(len(got) - 1, fl.DEMO_MAX_MOVES)
                for k in range(1, len(got)):
                    self.assertEqual(first_batch(rows, got[:k + 1]), 0, (tgt, got))
                direct = [(4, 0), tgt]
                if abs(tgt[0] - 4) + abs(tgt[1]) == 1 and first_batch(rows, direct) != 0:
                    longer += 1  # the direct swap would match, the route went another way
        # a target whose direct swap matches is never entered directly
        unsafe = [t for t in ((3, 0), (5, 0), (4, 1)) if first_batch(rows, [(4, 0), t]) != 0]
        for t in unsafe:
            got = fl.safe_route(e, (4, 0), [t])
            self.assertTrue(got is None or got != [(4, 0), t])
        self.assertIsNone(fl.safe_route(e, (4, 0), []))
        self.assertIsNone(fl.safe_route(e, (4, 0), [(4, 0)]))

    def test_weather_demo_sends_only_the_safe_route(self):
        kw = self.w7()
        fl.weathered = lambda pre, frozen, held: [(4, 1), (2, 3)]
        dev = FakeDevice()
        code = fl.run(args('weather', self.tmp, demo=True, **kw), dev)
        self.assertEqual(code, 0, 'safe route sent')
        self.assert_safe_end(dev)
        sm = self.summary()
        self.assertEqual(sm['sent_path'], [[4, 0], [4, 1]])
        self.assertEqual(sm['outcome'], 0)
        self.assertTrue(sm['demo'])
        e = self.expected()
        self.assertEqual(sm['weathered_runes'], {'4,1': e[1][4], '2,3': e[3][2]})
        self.assertEqual(sm['weathered_rune_names']['4,1'], fl.RUNE_NAME[e[1][4]])
        # the best route was computed and saved, but it is not what was sent
        self.assertTrue(sm['best_path'] and sm['best_path'] != sm['sent_path'])
        self.assertEqual(sm['best_first_combos'], first_batch([''.join(r) for r in e], [tuple(c) for c in sm['best_path']]))
        self.assertTrue((self.tmp / sm['best_plan_file']).exists())
        self.assertIn('[TOS] DRY_RUN=1', (self.tmp / sm['best_plan_file']).read_text(encoding='utf-8'))
        sent = [f'm 0 {x} {y} 100\nc\n' for x, y in fl.points([tuple(c) for c in sm['sent_path']])] + ['u 0\nc\n']
        self.assertEqual(dev.after_cont(), sent, 'the stream is the safe route and the release only')
        best = [f'm 0 {x} {y} 100\nc\n' for x, y in fl.points([tuple(c) for c in sm['best_path']])]
        self.assertNotEqual(dev.after_cont()[:len(best)], best)
        self.assertIn('demo best route', (self.tmp / 'actions.log').read_text(encoding='utf-8'))

    def test_weather_demo_without_a_weathered_cell_releases(self):
        kw = self.w7()
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **kw), dev), 4)
        self.assert_no_route(dev)
        self.assert_safe_end(dev)
        sm = self.summary()
        self.assertIsNone(sm['sent_path'])
        self.assertEqual(sm['outcome'], 4)
        self.assertIn('no newly detected weathered cell', sm['reason'])

    def test_weather_demo_with_no_safe_route_releases(self):
        kw = self.w7()
        fl.weathered = lambda *a: [(4, 1)]
        orig = fl.safe_route
        fl.safe_route = lambda *a, **k: None
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **kw), dev), 4)
        finally:
            fl.safe_route = orig
        self.assert_no_route(dev)
        self.assertEqual(self.summary()['outcome'], 4)

    def test_weather_demo_keeps_the_safety_rules(self):
        # the demo route still goes through the budget and the usual refusals
        kw = self.w7()
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(guard_busy=True)
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp, demo=True, **kw), dev)
        self.assertEqual(dev.raw, [])
        self.reads = 0
        dev = FakeDevice(cont_ok=False)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        self.assert_no_route(dev)

    def test_demo_is_refused_in_reveal_mode(self):
        dev = FakeDevice()
        with self.assertRaises(fl.Refused):
            fl.run(args('reveal', self.tmp, demo=True), dev)
        self.assertEqual(dev.raw, [])

    def test_orbs_demo_saves_the_exact_route_and_releases(self):
        code, dev = self.run_orbs('3', demo=True)
        self.assertEqual(code, 4, 'release in place')
        self.assert_no_route(dev)
        self.assert_safe_end(dev)
        sm = self.summary()
        self.assertEqual(sm['orb_count'], 3)
        self.assertIsNone(sm['sent_path'])
        self.assertEqual(sm['outcome'], 4)
        self.assertEqual(sm['best_first_combos'], 3, 'the saved route makes exactly N first-batch combos')
        self.assertTrue(sm['best_plan_file'].endswith('-best-orbs-3.log'))
        self.assertTrue((self.tmp / sm['best_plan_file']).exists())
        # without --demo the same answer sends the route (exit 0)
        self.reads = 0
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        code, dev = self.run_orbs('3')
        self.assertEqual(code, 0)

    def test_orbs_demo_without_an_answer_releases_and_writes_a_summary(self):
        code, dev = self.run_orbs(None, demo=True)
        self.assertEqual(code, 4)
        self.assertEqual(self.summary()['outcome'], 4)

    # ---- round 1 findings (REVIEW-22-FINDINGS-r1) ----
    def test_demo_refuses_an_opening_swap_that_makes_a_combo(self):
        # High: both fixture cases, zero packets, exit 1 (Refused).
        for mode, board_name, start, step in (('orbs', '703-board.txt', (3, 1), (4, 1)),
                                              ('weather', 'w7-board.txt', (3, 0), (3, 1))):
            self.board = board(board_name)
            rows = [''.join(r) for r in self.board]
            self.assertGreater(first_batch(rows, [start, step]), 0, 'the fixture swap really makes a combo')
            self.reads = 0
            dev = FakeDevice()
            with self.assertRaisesRegex(fl.Refused, 'Demo'):
                fl.run(args(mode, self.tmp, demo=True, start=start, step=step), dev)
            self.assertEqual(dev.raw, [])
            self.assertNotIn('open', dev.events)
            self.assertNotIn('reserve', dev.events)
        # without --demo the same swap is not refused here (ordinary probe behaviour is unchanged)
        self.board = board('w7-board.txt')
        self.reads = 0
        fl.weathered = lambda *a: []
        dev = FakeDevice()
        fl.run(args('weather', self.tmp, start=(3, 0), step=(3, 1)), dev)
        self.assertIn('d', dev.events)

    def test_demo_refuses_an_idle_board_with_a_match(self):
        self.board = board('w7-board.txt')
        self.board[0][0] = self.board[0][1] = self.board[0][2] = 'w'
        dev = FakeDevice()
        with self.assertRaisesRegex(fl.Refused, 'idle board already has a match'):
            fl.run(args('weather', self.tmp, demo=True, start=(5, 0), step=(4, 0)), dev)
        self.assertEqual(dev.raw, [])

    def test_solver_refusal_releases_and_records_the_cause(self):
        # High: --first-combos 30 cannot be met; nothing is sent.
        kw = self.w7()
        fl.weathered = lambda *a: [(4, 1), (2, 3)]
        dev = FakeDevice()
        code = fl.run(args('weather', self.tmp, demo=True, solver=['--beam', '400', '--max-path', '30',
                                                                      '--first-combos', '30'], **kw), dev)
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        sm = self.summary()
        self.assertIsNone(sm['best_plan_file'])
        self.assertIsNone(sm['sent_path'])
        self.assertIn('dry solver refused', sm['reason'])
        # the weathered cells that were seen stay recorded
        self.assertEqual(sm['weathered_new'], [[2, 3], [4, 1]])

    def test_weather_demo_needs_the_saved_plan_before_contact(self):
        # Medium (r10): a failed save releases in place; no contact route is authorized.
        kw = self.w7()
        fl.weathered = lambda *a: [(4, 1)]
        real = fl.os.replace

        def replace(src, dst):
            if 'best-plan' in str(dst):
                raise OSError('disk full')
            return real(src, dst)
        fl.os.replace = replace
        try:
            dev = FakeDevice()
            code = fl.run(args('weather', self.tmp, demo=True, **kw), dev)
        finally:
            fl.os.replace = real
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'], 'no move packet without the saved plan')
        sm = self.summary()
        self.assertIsNone(sm['best_plan_file'])
        self.assertTrue(any('disk full' in e for e in sm['evidence_errors']))
        self.assertIn('could not be saved', sm['reason'])
        self.assertEqual(sm['transmission'], 'none')

    def test_weather_demo_plan_save_is_bounded_by_the_deadline(self):
        kw = self.w7()
        fl.weathered = lambda *a: [(4, 1)]
        real_write = Path.write_text
        gate = CLOCK.event()

        def write_text(self_, *a, **k):
            if 'best-plan' in self_.name:
                gate.wait(6)  # a stalled volume
            return real_write(self_, *a, **k)
        Path.write_text = write_text
        fl.FREEZE_LIMIT = 1.0
        start = CLOCK.monotonic()
        try:
            dev = FakeDevice()
            code = fl.run(args('weather', self.tmp, demo=True, **kw), dev)
        finally:
            gate.set()
            Path.write_text = real_write
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        self.assertLess(CLOCK.monotonic() - start, 5.0, 'the host did not wait for the stalled save')
        self.assertIn('did not finish before the freeze deadline', json.dumps(self.summary()['evidence_errors']))

    def test_orbs_demo_plan_copy_failure_after_the_release_is_exit_3_and_not_linked(self):
        # Low (r10): the link and the message exist only after the rename succeeded.
        real = fl.os.replace

        def replace(src, dst):
            if 'best-orbs' in str(dst):
                raise OSError('disk full')
            return real(src, dst)
        fl.os.replace = replace
        try:
            code, dev = self.run_orbs('3', demo=True)
        finally:
            fl.os.replace = real
        self.assertEqual(code, 3)
        self.assertEqual([t for t in dev.after_cont() if t.startswith('m ')], [])
        sm = self.summary()
        self.assertIsNone(sm['best_plan_file'])
        self.assertTrue(any('disk full' in e for e in sm['evidence_errors']))
        self.assertNotIn('is saved', sm['reason'] or '')
        # an interrupt in the final rename: no link to a missing file, the error is recorded
        for f in self.tmp.glob('*'):
            f.unlink()

        def interrupt(src, dst):
            if 'best-orbs' in str(dst):
                raise KeyboardInterrupt
            return real(src, dst)
        fl.os.replace = interrupt
        self.reads = 0
        try:
            code, dev = self.run_orbs('3', demo=True)
        finally:
            fl.os.replace = real
        self.assertEqual(code, 3)
        sm = self.summary()
        self.assertIsNone(sm['best_plan_file'])
        self.assertTrue(any('KeyboardInterrupt' in e for e in sm['evidence_errors']))
        self.assertNotIn('is saved', sm['reason'] or '')
        # success: linked, and the file exists
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        code, dev = self.run_orbs('3', demo=True)
        self.assertEqual(code, 4)
        sm = self.summary()
        self.assertTrue((self.tmp / sm['best_plan_file']).exists())
        self.assertIn('is saved', sm['reason'])

    def test_max_path_limits_the_contact_route(self):
        # High: --max-path 1 and a target 5 moves away: only UP after CONT.
        kw = self.w7()
        fl.weathered = lambda *a: [(2, 3)]
        dev = FakeDevice()
        code = fl.run(args('weather', self.tmp, demo=True, solver=['--beam', '400', '--max-path', '1'], **kw), dev)
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        sm = self.summary()
        self.assertIsNone(sm['proposed_path'])
        self.assertIn('at most 1 moves', sm['reason'])
        self.assertIsNone(fl.safe_route(self.expected(), (4, 0), [(2, 3)], max_moves=1))
        # and the limit is enforced again right before sending
        fl.weathered = lambda *a: [(4, 1)]
        orig = fl.safe_route
        fl.safe_route = lambda *a, **k: [(4, 0), (3, 0), (2, 0)]  # a bad search result: 2 moves
        try:
            self.reads = 0
            dev = FakeDevice()
            code = fl.run(args('weather', self.tmp, demo=True, solver=['--beam', '400', '--max-path', '1'],
                               **self.w7()), dev)
        finally:
            fl.safe_route = orig
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])

    def test_sent_path_only_after_complete_transmission(self):
        # Medium: budget refusal, interrupted transmission, and a complete one.
        kw = self.w7()
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, move_budget=0.01, **kw), dev), 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        sm = self.summary()
        self.assertIsNone(sm['sent_path'])
        self.assertEqual(sm['proposed_path'], [[4, 0], [4, 1]])
        self.assertEqual(sm['transmission'], 'none')
        self.assertIn('turn budget', sm['reason'])
        # interrupted after 3 packets
        for f in self.tmp.glob('demo-*'):
            f.unlink()
        self.reads = 0
        orig = fl.send_route

        def partial(write, pts, active, budget, **kw):
            for t in pts[:3]:
                write(f'm 0 {t[0]} {t[1]} 100\nc\n')
            raise RuntimeError('stall')
        fl.send_route = partial
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        finally:
            fl.send_route = orig
        sm = self.summary()
        self.assertIsNone(sm['sent_path'])
        self.assertEqual(sm['transmission'], 'interrupted')
        self.assertEqual(sm['packets_sent'], 3)
        self.assertGreater(sm['packets_total'], 3)
        self.assertEqual(len([t for t in dev.after_cont() if t.startswith('m ')]), 3)
        # complete
        for f in self.tmp.glob('demo-*'):
            f.unlink()
        self.reads = 0
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 0)
        sm = self.summary()
        self.assertEqual(sm['sent_path'], sm['proposed_path'])
        self.assertEqual(sm['transmission'], 'complete')
        self.assertEqual(sm['packets_sent'], sm['packets_total'])

    def test_two_turns_in_one_run_directory_keep_both_records(self):
        fl.weathered = lambda *a: [(4, 1)]
        recs = []
        for i in range(2):
            self.reads = 0
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 0)
            CLOCK.sleep(0.01)
        files = self.summaries()
        self.assertEqual(len(files), 2)
        plans = set()
        for f in files:
            sm = json.loads(f.read_text(encoding='utf-8'))
            self.assertEqual(sm['summary_file'], f.name)
            self.assertTrue((self.tmp / sm['best_plan_file']).exists())
            self.assertIn(sm['id'], sm['best_plan_file'])
            plans.add(sm['best_plan_file'])
        self.assertEqual(len(plans), 2, 'each turn keeps its own plan file')
        self.assertFalse(list(self.tmp.glob('*.tmp')), 'no temporary file is left')

    def test_summary_write_error_is_reported_and_leaves_no_stale_file(self):
        fl.weathered = lambda *a: [(4, 1)]
        real = fl.os.replace

        def replace(src, dst):
            if str(dst).endswith('-summary.json'):
                raise OSError('read-only')
            return real(src, dst)
        fl.os.replace = replace
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        finally:
            fl.os.replace = real
        self.assertEqual(self.summaries(), [])
        self.assertIn('demo summary not written', (self.tmp / 'actions.log').read_text(encoding='utf-8'))

    def test_old_marks_do_not_prove_skill_204(self):
        kw = self.w7()
        fl.weathered = lambda *a: []  # no NEW mark
        orig = fl.crack_scores
        fl.crack_scores = lambda img: np.where(np.arange(30).reshape(5, 6) == 10, .3, 0.0)  # existing (4,1)
        try:
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **kw), dev), 4)
            self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
            sm = self.summary()
            self.assertEqual(sm['weathered_existing'], [[4, 1]])
            self.assertEqual(sm['weathered_new'], [])
            self.assertIn('no newly detected', sm['reason'])
            # an old mark nearer than a new one: the route goes to the new one and never touches the old one
            for f in self.tmp.glob('demo-*'):
                f.unlink()
            self.reads = 0
            fl.weathered = lambda *a: [(2, 3)]
            dev = FakeDevice()
            code = fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev)
        finally:
            fl.crack_scores = orig
        sm = self.summary()
        self.assertEqual(sm['weathered_new'], [[2, 3]])
        self.assertEqual(sm['weathered_existing'], [[4, 1]])
        if sm['proposed_path']:
            self.assertEqual(sm['proposed_path'][-1], [2, 3])
            self.assertNotIn([4, 1], sm['proposed_path'])
        self.assertIn(code, (0, 4))
        self.assertIsNone(fl.safe_route(self.expected(), (4, 0), [(2, 3)], blocked=[(4, 1), (3, 0), (5, 0), (4, 2)]),
                          'blocked cells are never entered')

    def test_safe_route_may_pass_a_cell_again_when_the_board_changed(self):
        rows = 'ffwffg/gffwfw/ggwwgw/wgfggf/wwgwwg'.split('/')
        board_ = [list(r) for r in rows]
        path = fl.safe_route(board_, (5, 1), [(3, 0)])
        self.assertEqual(path, [(5, 1), (4, 1), (3, 1), (3, 2), (4, 2), (4, 1), (4, 0), (3, 0)])
        self.assertEqual(len(path) - 1, 7)
        self.assertLessEqual(len(path) - 1, fl.DEMO_MAX_MOVES)
        for k in range(1, len(path)):
            self.assertEqual(first_batch(rows, path[:k + 1]), 0)
        self.assertIsNone(fl.safe_route(board_, (5, 1), [(3, 0)], max_moves=6))
        self.assertEqual(path.count((4, 1)), 2, 'the route passes (4,1) twice')

    def test_orbs_demo_solves_only_the_answered_count(self):
        calls = []
        real = fl.plan

        def spy(*a, **k):
            calls.append(k.get('exact'))
            return real(*a, **k)
        fl.plan = spy
        try:
            code, dev = self.run_orbs('5', demo=True)
        finally:
            fl.plan = real
        self.assertEqual(code, 4)
        self.assertEqual(calls, [5], 'one exact solve, for the answer only')
        sm = self.summary()
        self.assertEqual(sm['orb_count'], 5)
        # ordinary orbs mode is unchanged: all three counts are solved before the answer is read
        calls.clear()
        fl.plan = spy
        try:
            self.reads = 0
            code, dev = self.run_orbs('5')
        finally:
            fl.plan = real
        self.assertEqual(sorted(c for c in calls if c), [3, 4, 5])

    def test_summary_fields_exist_and_record_observations_without_a_plan(self):
        keys = {'mode', 'demo', 'id', 'start', 'step', 'weathered_new', 'weathered_existing', 'weathered_runes',
                'weathered_rune_names', 'orb_detector', 'weathered_artwork', 'weathered_uncertain', 'weathered_unreliable', 'evidence_errors', 'orb_count', 'best_path', 'best_first_combos', 'best_solver_combos',
                'best_plan_file', 'proposed_path', 'sent_path', 'transmission', 'packets_total', 'packets_sent',
                'reason', 'final_error', 'causes', 'outcome', 'idle_image', 'frozen_image', 'video', 'summary_file'}
        # orbs: a valid answer, no plan
        real = fl.plan
        fl.plan = lambda *a, **k: None
        try:
            code, dev = self.run_orbs('3', demo=True)
        finally:
            fl.plan = real
        self.assertEqual(code, 4)
        sm = self.summary()
        self.assertEqual(set(sm), keys)
        self.assertEqual(sm['orb_count'], 3)
        self.assertIsNone(sm['best_plan_file'])
        self.assertIn('no validated exact-3 plan', sm['reason'])
        # orbs: no usable answer
        for f in self.tmp.glob('demo-*'):
            f.unlink()
        self.reads = 0
        code, dev = self.run_orbs(None, demo=True)
        sm = self.summary()
        self.assertIsNone(sm['orb_count'])
        self.assertIn('no usable orb answer', sm['reason'])
        # weather: the frozen board disagrees; the marks that were seen are still recorded
        for f in self.tmp.glob('demo-*'):
            f.unlink()
        kw = self.w7()
        fl.weathered = lambda *a: [(2, 3)]
        orig = fl.classify

        def cls(png, img, overlay, timeout=20):
            b = orig(png, img, overlay)
            if self.reads > 1:
                b[4][0] = 'd' if b[4][0] != 'd' else 'w'
            return b
        fl.classify = cls
        self.reads = 0
        dev = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **kw), dev), 4)
        sm = self.summary()
        self.assertEqual(set(sm), keys)
        self.assertEqual(sm['weathered_new'], [[2, 3]])
        self.assertIn('frozen board disagrees', sm['reason'])
        self.assertEqual(sm['weathered_runes'], {'3,2'.replace('3,2', '2,3'): self.expected()[3][2]})

    def test_error_after_the_touch_is_recorded_as_the_reason(self):
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(cont_ok=False)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        sm = self.summary()
        self.assertIn('CONT not confirmed', sm['reason'])
        self.assertEqual(sm['outcome'], 3)

    def test_first_batch_and_solver_combos_are_separate_fields(self):
        kw = self.w7()
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice()
        fl.run(args('weather', self.tmp, demo=True, **kw), dev)
        sm = self.summary()
        self.assertNotIn('best_combos', sm)
        log_text = (self.tmp / sm['best_plan_file']).read_text(encoding='utf-8')
        self.assertEqual(sm['best_solver_combos'], int(re.search(r'\[TOS\] SOLVE .*?\bcombos=(\d+)', log_text)[1]))
        self.assertEqual(sm['best_first_combos'], first_batch([''.join(r) for r in self.expected()],
                                                             [tuple(c) for c in sm['best_path']]))
        text = (self.tmp / 'actions.log').read_text(encoding='utf-8')
        self.assertIn('first-batch combos (replay)', text)
        self.assertNotIn('predicted combos', text)

    # ---- round 2 findings (REVIEW-22-FINDINGS-r2) ----
    def _crack_sequence(self, *arrays):
        """crack_scores is called for the idle frame (existing marks), then by the detector for idle and frozen."""
        seq = list(arrays)
        return lambda img: seq.pop(0)

    def _scores(self, **cells):
        a = np.zeros((5, 6))
        for key, v in cells.items():
            c, r = int(key[1]), int(key[3])
            a[r, c] = v
        return a

    def test_brighter_idle_mark_is_not_a_new_target(self):
        # Medium (r2): (4,1) is an idle mark (0.083) that gets brighter (0.175); the detector says "new".
        fl.crack_scores_orig = fl.crack_scores
        idle, frozen = self._scores(c4r1=.083), self._scores(c4r1=.175)
        try:
            fl.crack_scores = self._crack_sequence(idle, idle, frozen)
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 4)
            self.assertEqual(dev.after_cont(), ['u 0\nc\n'], 'only UP after CONT')
            sm = self.summary()
            self.assertEqual(sm['weathered_existing'], [[4, 1]])
            self.assertEqual(sm['weathered_new'], [])
            self.assertIn('no newly detected', sm['reason'])
            # with a separate new mark (2,3) the route may go there, never through or into (4,1)
            for f in self.tmp.glob('demo-*'):
                f.unlink()
            self.reads = 0
            frozen2 = self._scores(c4r1=.175, c2r3=.2)
            fl.crack_scores = self._crack_sequence(idle, idle, frozen2)
            dev = FakeDevice()
            code = fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev)
        finally:
            fl.crack_scores = fl.crack_scores_orig
        sm = self.summary()
        self.assertEqual(sm['weathered_new'], [[2, 3]])
        self.assertEqual(sm['weathered_existing'], [[4, 1]])
        if sm['proposed_path']:
            self.assertEqual(sm['proposed_path'][-1], [2, 3])
            self.assertNotIn([4, 1], sm['proposed_path'])
        self.assertIn(code, (0, 4))

    def test_blocked_cells_have_priority_over_targets(self):
        e = self.expected() if self.w7() else None
        self.assertIsNone(fl.safe_route(e, (4, 0), [(4, 1)], blocked=[(4, 1)]))
        got = fl.safe_route(e, (4, 0), [(4, 1)])
        self.assertEqual(got, [(4, 0), (4, 1)], 'without the block it is a target')

    def test_each_turn_keeps_its_own_evidence(self):
        # Medium (r2): frozen.png, idle.png and the video are saved under the attempt ID.
        turns = []
        for marks, shade, video in (([(4, 1)], 40, b'video one'), ([(2, 3)], 90, b'video two')):
            self.reads = 0
            fl.weathered = lambda *a, m=marks: m
            dev = FakeDevice(frozen_shade=shade, video_bytes=video)
            code = fl.run(args('weather', self.tmp, demo=True, record=True, **self.w7()), dev)
            self.assertIn(code, (0, 4))
            turns.append((dev, video))
            CLOCK.sleep(0.01)
        files = self.summaries()
        self.assertEqual(len(files), 2)
        seen = set()
        for f, (dev, video) in zip(files, turns):
            sm = json.loads(f.read_text(encoding='utf-8'))
            for key in ('idle_image', 'frozen_image', 'video'):
                self.assertTrue(sm[key] and sm[key].startswith(sm['id']), (key, sm[key]))
                self.assertTrue((self.tmp / sm[key]).exists())
                seen.add(sm[key])
            self.assertTrue(np.array_equal(cv2.imread(str(self.tmp / sm['frozen_image'])), dev.frames[2]),
                            'the frozen image is the one of this turn')
            self.assertTrue(np.array_equal(cv2.imread(str(self.tmp / sm['idle_image'])), dev.frames[0]))
            self.assertEqual((self.tmp / sm['video']).read_bytes(), video)
        self.assertEqual(len(seen), 6, 'six distinct evidence files')
        self.assertFalse((self.tmp / 'probe.mp4').exists(), 'demo videos never use the shared name')
        self.assertFalse(list(self.tmp.glob('*.tmp')))

    def test_a_turn_without_a_frozen_capture_has_no_frozen_image(self):
        self.reads = 0
        dev = FakeDevice(frozen_timeout=True)
        fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev)
        sm = self.summary()
        self.assertIsNone(sm['frozen_image'], 'no stale image of an earlier turn is claimed')
        self.assertTrue(sm['idle_image'])

    def test_exit_3_records_the_cause_for_an_injector_exit_code(self):
        # Medium (r2): the route was transmitted, the injector exited with code 1.
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(mt_exit=1)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        sm = self.summary()
        self.assertEqual(sm['transmission'], 'complete')
        self.assertIn('MaaTouch exit code 1', sm['final_error'])
        self.assertNotIn('sent completely', sm['reason'])
        self.assertIn('uncertain', sm['reason'])
        sent = [f'm 0 {x} {y} 100\nc\n' for x, y in fl.points([tuple(c) for c in sm['sent_path']])] + ['u 0\nc\n']
        self.assertEqual(dev.after_cont(), sent, 'no extra packet')

    def test_exit_3_records_the_cause_for_a_focus_loss_after_cont(self):
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(focus_lost_after_cont=True)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        sm = self.summary()
        self.assertIn('not focused', sm['final_error'])
        self.assertEqual(sm['transmission'], 'none')
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        self.assertTrue(sm['causes'])

    def test_exit_3_causes_for_cleanup_steps(self):
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(early_exit=137, mt_exit=137)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        self.assertIn('exited early', self.summary()['final_error'])
        for f in self.tmp.glob('demo-*'):
            f.unlink()
        self.reads = 0
        dev = FakeDevice(cont_ok=False)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        self.assertIn('CONT', self.summary()['final_error'])

    def test_idle_marks_are_known_before_the_frozen_observation(self):
        # Low (r2): a timeout on the frozen capture; the idle mark was known before DOWN.
        orig = fl.crack_scores
        fl.crack_scores = lambda img: self._scores(c4r1=.3)
        try:
            dev = FakeDevice(frozen_timeout=True)
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 4)
        finally:
            fl.crack_scores = orig
        sm = self.summary()
        self.assertEqual(sm['weathered_existing'], [[4, 1]])
        self.assertIsNone(sm['weathered_new'], 'null until a frozen observation exists')
        self.assertEqual(sm['weathered_runes'], {'4,1': self.expected()[1][4]})
        self.assertEqual(sm['weathered_rune_names'], {'4,1': fl.RUNE_NAME[self.expected()[1][4]]})

    # ---- round 3 findings (REVIEW-22-FINDINGS-r3) ----
    ENH = (4, 1)  # the enhanced rune of these tests: below the held cell (4,0)

    def _enh_base(self, cell=None, crop_at=None):
        """A blank PvE frame with the real clean enhanced-Dark cell pasted at CELL."""
        cell = cell or self.ENH
        img = frame('hud-pve.png')
        crop = cv2.imread(str(FX / 'enhanced-dark-cell.png'))
        x, y = fl.cell_center(cell)
        img[y - 90:y + 90, x - 90:x + 90] = crop
        return img

    def _cracks(self, img, cell=None, alpha=1.0, until=None):
        """White strokes (a stand-in for the archived W7 crack pixels), blended at ALPHA."""
        cell = cell or self.ENH
        x, y = fl.cell_center(cell)
        over = img.copy()
        for k in range(14):
            cv2.line(over, (x - 70 + 8 * k, y - 60), (x - 20 + 8 * k, y + 60), (255, 255, 255), 5)
            if until and fl.crack_scores(cv2.addWeighted(over, alpha, img, 1 - alpha, 0))[cell[1], cell[0]] > until:
                break
        return cv2.addWeighted(over, alpha, img, 1 - alpha, 0)

    def _enh_classifier(self, enhanced):
        """Board reads: the idle read, then the frozen read with the step applied (so no board mismatch)."""
        orig = fl.classify

        def cls(png, img, overlay, timeout=20):
            self.reads += 1
            b = fl.Board([r[:] for r in self.board])
            if self.reads > 1:
                (a, c), (d, e) = self.swap
                b[c][a], b[e][d] = b[e][d], b[c][a]
            b.enhanced = dict(enhanced)
            return b
        fl.classify = cls
        fl.autospin_ordinary = lambda img, timeout=30, **k: [r[:] for r in self.board]
        return orig

    def _run_enh(self, pre, frozen, enhanced):
        kw = self.w7()
        self.reads = 0
        orig = self._enh_classifier(enhanced)
        try:
            dev = FakeDevice()
            dev.frames = [pre, pre, frozen]
            code = fl.run(args('weather', self.tmp, demo=True, **kw), dev)
        finally:
            fl.classify = orig
        return code, dev

    def test_clean_enhanced_artwork_with_a_new_crack_reaches_the_cell(self):
        # Medium (r3) + Low (r4): clean artwork 0.083 -> 0.161; the frozen read has the step applied.
        pre = self._enh_base()
        frozen = self._cracks(pre, until=.16)
        base = fl.crack_scores(pre)[1, 4]
        self.assertTrue(.07 < base < fl.ENHANCED_ART_MAX)
        self.assertGreater(fl.crack_scores(frozen)[1, 4], .15)
        self.assertTrue(fl.verified_clean_art(pre, self.ENH, 'd'))
        code, dev = self._run_enh(pre, frozen, {self.ENH: 'd'})
        sm = self.summary()
        self.assertEqual(code, 0, sm['reason'])
        self.assertEqual(sm['weathered_artwork'], [[4, 1]])
        self.assertEqual(sm['weathered_existing'], [])
        self.assertEqual(sm['weathered_new'], [[4, 1]])
        self.assertEqual(sm['sent_path'], [[4, 0], [4, 1]], 'the contact route to the cracked cell is sent')
        self.assertEqual(sm['transmission'], 'complete')
        self.assertNotIn('frozen board disagrees', sm['reason'])

    def test_faint_crack_on_enhanced_artwork_is_uncertain_not_clean(self):
        # Medium (r4): a 50 % crack scores 0.109 (below the 0.12 cutoff) but is not the clean artwork.
        pre = self._cracks(self._enh_base(), alpha=.5)
        score = fl.crack_scores(pre)[1, 4]
        self.assertTrue(.07 < score < fl.ENHANCED_ART_MAX, score)
        self.assertFalse(fl.verified_clean_art(pre, self.ENH, 'd'))
        frozen = self._cracks(self._enh_base(), until=.16)
        code, dev = self._run_enh(pre, frozen, {self.ENH: 'd'})
        sm = self.summary()
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'], 'only UP after CONT')
        self.assertEqual(sm['weathered_artwork'], [])
        self.assertEqual(sm['weathered_uncertain'], [[4, 1]])
        self.assertEqual(sm['weathered_existing'], [[4, 1]], 'blocked')
        self.assertEqual(sm['weathered_new'], [])
        self.assertNotIn('frozen board disagrees', sm['reason'])

    def test_enhanced_cell_with_a_high_idle_score_stays_blocked_and_uncertain(self):
        pre = self._cracks(self._enh_base(), until=.16)
        code, dev = self._run_enh(pre, pre, {self.ENH: 'd'})
        sm = self.summary()
        self.assertEqual(code, 4)
        self.assertEqual(sm['weathered_uncertain'], [[4, 1]])
        self.assertEqual(sm['weathered_existing'], [[4, 1]])
        self.assertEqual(sm['weathered_new'], [])
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        self.assertNotIn('frozen board disagrees', sm['reason'])

    def test_artwork_reference_exists_for_dark_only(self):
        pre = self._enh_base()
        self.assertTrue(fl.verified_clean_art(pre, self.ENH, 'd'))
        for letter in 'wfglh':
            self.assertFalse(fl.verified_clean_art(pre, self.ENH, letter), 'no reference: stays uncertain')
        # the art shifted by one or two pixels is still clean
        shifted = frame('hud-pve.png')
        x, y = fl.cell_center(self.ENH)
        shifted[y - 90 + 2:y + 90 + 2, x - 90 + 1:x + 90 + 1] = cv2.imread(str(FX / 'enhanced-dark-cell.png'))
        self.assertTrue(fl.verified_clean_art(shifted, self.ENH, 'd'))

    def test_the_artwork_of_the_swapped_rune_is_not_a_new_mark(self):
        # Medium (r4): the enhanced rune moves from the step cell (4,0) onto the start cell (5,0); no crack.
        pre = self._enh_base(cell=(4, 0))
        frozen = frame('hud-pve.png')
        x, y = fl.cell_center((5, 0))
        frozen[y - 90:y + 90, x - 90:x + 90] = cv2.imread(str(FX / 'enhanced-dark-cell.png'))
        self.assertEqual(fl.crack_scores(pre)[0, 5], 0)
        self.assertGreater(fl.crack_scores(frozen)[0, 5], .07)
        self.assertEqual(fl.weathered(pre, frozen, (4, 0)), [(5, 0)], 'the detector alone calls it new')
        code, dev = self._run_enh(pre, frozen, {(4, 0): 'd'})
        sm = self.summary()
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'], 'only UP after CONT')
        self.assertEqual(sm['weathered_new'], [])
        self.assertEqual(sm['weathered_unreliable'], [[5, 0]])
        self.assertEqual(sm['weathered_artwork'], [[4, 0]])
        self.assertIn('no newly detected', sm['reason'])

    def test_enhanced_rule_does_not_touch_ordinary_idle_marks(self):
        # a brighter ordinary old mark (not enhanced) is still existing, as before
        orig = fl.crack_scores
        idle, frozen = self._scores(c4r1=.083), self._scores(c4r1=.175)
        try:
            fl.crack_scores = self._crack_sequence(idle, idle, frozen)
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 4)
        finally:
            fl.crack_scores = orig
        sm = self.summary()
        self.assertEqual(sm['weathered_existing'], [[4, 1]])
        self.assertEqual(sm['weathered_artwork'], [])
        self.assertEqual(sm['weathered_unreliable'], [])

    def test_removal_timeout_keeps_the_pulled_local_video(self):
        # Low (r4): the pull is confirmed, the removal on the phone times out.
        d = fl.Device('FAKE0001')
        out = self.tmp / 'v.mp4'

        def sh(cmd, timeout=15):
            if 'PROC_EXISTS' in cmd:
                return 'PROC_GONE'
            if 'rm -f' in cmd:
                raise fl.sp.TimeoutExpired('adb', 10)
            return ''
        d.sh = sh
        orig = fl.sp.run

        def pull(*a, **k):
            out.write_bytes(b'pulled video')
            return argparse.Namespace(returncode=0)
        fl.sp.run = pull
        try:
            msg = d.record_stop('9', 'fp-1.mp4', out)
        finally:
            fl.sp.run = orig
        self.assertTrue(msg.startswith(str(out)))
        self.assertIn('NOT removed', msg)
        self.assertIn('removal failed', msg)
        # run level: the summary links the local video and reports the cleanup error
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(video_bytes=b'saved video', video_remove_fail=True)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, record=True, **self.w7()), dev), 3)
        sm = self.summary()
        self.assertEqual((self.tmp / sm['video']).read_bytes(), b'saved video')
        self.assertIn('NOT removed', sm['final_error'])

    def test_a_partial_pull_is_not_linked(self):
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(video_partial=True)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, record=True, **self.w7()), dev), 3)
        sm = self.summary()
        self.assertIsNone(sm['video'], 'a partial local file is not evidence')
        self.assertTrue(list(self.tmp.glob('demo-*-probe.mp4')), 'the partial file exists on disk')
        self.assertIn('recording failed', sm['final_error'])

    def test_idle_image_copy_failure_refuses_before_down(self):
        real = fl.shutil.copy2

        def copy2(src, dst, *a, **k):
            if 'idle' in str(dst):
                raise OSError('disk full')
            return real(src, dst, *a, **k)
        fl.shutil.copy2 = copy2
        try:
            dev = FakeDevice()
            with self.assertRaisesRegex(fl.Refused, 'idle image could not be saved'):
                fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev)
        finally:
            fl.shutil.copy2 = real
        self.assertEqual(dev.raw, [])
        self.assertNotIn('open', dev.events)

    def test_frozen_image_copy_failure_after_the_release_is_exit_3_and_the_next_turn_is_fine(self):
        # The copy is made after UP (round 11: no storage access while the game is paused).
        fl.weathered = lambda *a: [(4, 1)]
        real = fl.shutil.copy2
        fail_once = [True]

        def copy2(src, dst, *a, **k):
            if 'frozen' in str(dst) and fail_once[0]:
                fail_once[0] = False
                raise OSError('disk full')
            return real(src, dst, *a, **k)
        fl.shutil.copy2 = copy2
        try:
            dev1 = FakeDevice(frozen_shade=40)
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev1), 3)
            CLOCK.sleep(0.01)
            self.reads = 0
            dev2 = FakeDevice(frozen_shade=90)
            self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev2), 0)
        finally:
            fl.shutil.copy2 = real
        first, second = [json.loads(f.read_text(encoding='utf-8')) for f in self.summaries()]
        self.assertIsNone(first['frozen_image'])
        self.assertTrue(first['evidence_errors'] and 'disk full' in first['evidence_errors'][0])
        self.assertIn('frozen image could not be saved', first['final_error'])
        self.assertTrue(second['frozen_image'] and (self.tmp / second['frozen_image']).exists())
        self.assertEqual(second['evidence_errors'], [])

    def test_slow_final_write_is_complete_and_exit_3(self):
        # Low (r3): all packets were written; the timing error is separate.
        fl.weathered = lambda *a: [(4, 1)]
        dev0 = FakeDevice()
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev0), 0)
        total = self.summary()['packets_total']
        for f in self.tmp.glob('demo-*'):
            f.unlink()
        self.reads = 0
        dev = FakeDevice(slow_at=(total, 0.8))
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, **self.w7()), dev), 3)
        sm = self.summary()
        self.assertEqual(sm['packets_sent'], sm['packets_total'])
        self.assertEqual(sm['transmission'], 'complete')
        self.assertEqual(sm['sent_path'], sm['proposed_path'])
        self.assertIn('stall', sm['final_error'])
        moves = [t for t in dev.after_cont() if t.startswith('m ')]
        self.assertEqual(len(moves), total, 'no packet beyond the route')
        self.assertEqual(dev.after_cont()[-1], 'u 0\nc\n')

    def test_video_path_is_recorded_when_only_the_phone_cleanup_failed(self):
        # Low (r3): the local video exists; the remote copy could not be removed.
        fl.weathered = lambda *a: [(4, 1)]
        dev = FakeDevice(video_bytes=b'saved video', video_remove_fail=True)
        self.assertEqual(fl.run(args('weather', self.tmp, demo=True, record=True, **self.w7()), dev), 3)
        sm = self.summary()
        self.assertTrue(sm['video'])
        self.assertEqual((self.tmp / sm['video']).read_bytes(), b'saved video')
        self.assertIn('NOT removed', sm['final_error'])

    def test_demo_flag_on_the_command_line(self):
        seen = []
        orig = fl.run
        fl.run = lambda a, dev=None: seen.append(a) or 1
        try:
            fl.main(['weather', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2', '--demo', '--serial', 'x'])
            fl.main(['weather', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2', '--serial', 'x'])
        finally:
            fl.run = orig
        self.assertTrue(seen[0].demo)
        self.assertFalse(seen[1].demo)


class Fresh24(Base):
    """Work order 24: --fresh-limit (pre-touch capture timeout and age) and the Wi-Fi serial form."""

    def slow_device(self, png_cost=0.0, pre_check_cost=0.0, post_check_cost=0.0):
        """A fake phone on a fake clock: the pre-touch PNG, the check before it and the check after it cost
        seconds on the clock. A PNG that costs more than its timeout raises TimeoutExpired like adb would."""
        offset = [0.0]
        real = CLOCK.monotonic

        class Slow(FakeDevice):
            def sh(inner, cmd, timeout=15):
                out = super(Slow, inner).sh(cmd, timeout)
                if 'dumpsys power' in cmd:
                    if inner.prechecks == 2:
                        offset[0] += pre_check_cost
                    if inner.prechecks == 3:
                        offset[0] += post_check_cost
                return out

            def png(inner, path, timeout=20):
                if inner.npng == 1:  # the pre-touch capture (second PNG of the run)
                    inner.pre_touch_timeout = timeout
                    offset[0] += min(png_cost, timeout)
                    if png_cost > timeout:
                        inner.npng += 1
                        raise fl.sp.TimeoutExpired('adb', timeout)
                return super(Slow, inner).png(path, timeout)
        base = real()  # frozen: the host's real elapsed time never enters the pre-DOWN interval

        def sleep(seconds):
            offset[0] += seconds  # simulated, instant

        fl.time = argparse.Namespace(sleep=sleep, monotonic=lambda: base + offset[0], time=time.time,
                                     time_ns=time.time_ns)
        return Slow()

    def tearDown(self):
        fl.time = CLOCK
        super().tearDown()

    def run_with(self, dev, **kw):
        fl.weathered = lambda *a: []
        self.reads = 0
        return fl.run(args('weather', self.tmp, **kw), dev)

    def test_default_is_three_seconds_and_unchanged(self):
        self.assertEqual(fl.FRESH_LIMIT, 3.0)
        dev = FakeDevice()
        self.run_with(dev)
        self.assertIn(('png', 3.0), dev.timeouts)
        # a 2.9 s capture passes, a 5.9 s capture is refused before touch (exit 1)
        dev = self.slow_device(png_cost=2.9)
        self.assertEqual(self.run_with(dev), 0)
        self.assertEqual(dev.pre_touch_timeout, 3.0)
        dev = self.slow_device(png_cost=5.9)
        self.assertEqual(self.run_with(dev), 1)
        self.assertNotIn('d', dev.events)
        self.assertEqual(dev.raw, [])

    def test_eight_seconds_accepts_a_wifi_capture_of_5_9_seconds(self):
        dev = self.slow_device(png_cost=5.9)
        code = self.run_with(dev, fresh_limit=8.0)
        self.assertEqual(code, 0)
        self.assertEqual(dev.pre_touch_timeout, 8.0, 'the capture timeout is the chosen limit')
        self.assertIn('fresh limit 8 s', (self.tmp / 'actions.log').read_text(encoding='utf-8'))
        self.assert_safe_end(dev)

    def test_age_is_measured_from_before_the_request(self):
        # PNG 5.9 s (inside the 8 s timeout) but the check before it took 4 s: the age is 9.9 s.
        dev = self.slow_device(png_cost=5.9, pre_check_cost=4.0)
        with self.assertRaisesRegex(fl.Refused, 'too old'):
            self.run_with(dev, fresh_limit=8.0)
        self.assertNotIn('d', dev.events)
        self.assertEqual(dev.raw, [])
        # a slow check AFTER the capture counts too
        dev = self.slow_device(png_cost=5.9, post_check_cost=3.0)
        with self.assertRaisesRegex(fl.Refused, 'too old'):
            self.run_with(dev, fresh_limit=8.0)
        self.assertEqual(dev.raw, [])
        # with 10 s the same 9.9 s age is accepted
        dev = self.slow_device(png_cost=5.9, pre_check_cost=4.0)
        self.assertEqual(self.run_with(dev, fresh_limit=10.0), 0)

    def test_other_rules_stay_with_a_long_limit(self):
        # per-cell unchanged-board check, PvE gate and focus re-check still refuse
        fl.weathered = lambda *a: []
        for kw, name in ((dict(cell_change=(0, 0)), 'cell'), (dict(pre_down_shade=90), 'board'),
                         (dict(guard_fail='focus'), 'focus'), (dict(guard_fail='pids'), 'pid')):
            self.reads = 0
            dev = FakeDevice(**kw)
            with self.assertRaises(fl.Refused, msg=name):
                fl.run(args('weather', self.tmp, fresh_limit=10.0), dev)
            self.assertEqual(dev.raw, [], name)
        self.reads = 0
        dev = FakeDevice('hud-arena.png')
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp, fresh_limit=10.0), dev)
        self.assertEqual(dev.raw, [])

    def test_out_of_range_or_non_finite_values_refuse_before_touch(self):
        for bad in (0.99, 0, -1, 10.01, 11, 100, float('nan'), float('inf'), float('-inf'), None, '3', True, [3],
                    10 ** 400, -10 ** 400, 2 ** 1024):
            dev = FakeDevice()
            self.reads = 0
            with self.assertRaises(fl.Refused, msg=repr(bad)):
                fl.run(args('weather', self.tmp, fresh_limit=bad), dev)
            self.assertEqual(dev.raw, [])
            self.assertEqual(dev.npng, 0, 'refused before any phone call')
            self.assertEqual(dev.events, [], repr(bad))
        for good in (1.0, 1, 3, 3.0, 5.9, 8, 10.0, 10):
            self.assertEqual(fl.check_fresh_limit(good), float(good))
        for huge in (10 ** 400, -10 ** 400, 2 ** 1024, float('nan')):
            with self.assertRaises(fl.Refused, msg=repr(huge)):  # Refused, never OverflowError
                fl.check_fresh_limit(huge)

    def test_command_line_option(self):
        seen = []
        orig = fl.run
        fl.run = lambda a, dev=None: seen.append(a) or 1
        base = ['weather', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2', '--serial', 'x']
        try:
            fl.main(base)
            fl.main(base + ['--fresh-limit', '8'])
            fl.main(base + ['--fresh-limit=nan'])
        finally:
            fl.run = orig
        self.assertEqual(seen[0].fresh_limit, 3.0)
        self.assertEqual(seen[1].fresh_limit, 8.0)
        # nan reaches run(), which refuses (exit 1 in main)
        self.assertEqual(fl.main(base + ['--fresh-limit=nan', '--run', str(self.tmp)]), 1)
        self.assertEqual(fl.main(base + ['--fresh-limit', '11']), 1)

    OK_SERIALS = ('FAKE0001', 'emulator-5554', '192.0.2.3:5555', '10.0.0.1:1', '255.255.255.255:65535',
                  'adb-ABC123._adb-tls-connect._tcp', 'phone.local:5555', 'my-phone:5555', 'a.b.c.example.org:65535',
                  '[fd00::1]:5555', '[::1]:5037', '[2001:db8::8a2e:370:7334]:5555', '[::ffff:192.0.2.3]:5555')
    BAD_SERIALS = ('', ' ', 'a b', ';rm -rf /', '$(id)', '192.0.2.3:', ':5555', '192.0.2.3:0', '192.0.2.3:65536',
                   '300.1.1.1:5555', '192.0.2.3:5555 ', '-s', '--help', None, 5555,
                   '192.0.2.3',              # a bare address needs its port
                   '1.2.3.4', '0.0.0.0',
                   '\u0661\u0669\u0662.0.2.3:5555',   # non-ASCII digits
                   '192.0.2.3:\u0665\u0665\u0665\u0665', '[fd00::1]', '[fd00::1]:0', '[fd00::g]:5555',
                   '[fd00::1', 'fd00::1]:5555', 'fd00::1:5555', 'phone.local:', 'phone..local:5555',
                   '-phone.local:5555', 'phone_local:5555', 'phone.local:5555;id', 'phone local:5555',
                   'h\u00f6st:5555', 'ph\u2024one.local:5555')

    def test_wifi_serial_forms(self):
        for ok in self.OK_SERIALS:
            self.assertTrue(fl.valid_serial(ok), ok)
        for bad in self.BAD_SERIALS:
            self.assertFalse(fl.valid_serial(bad), repr(bad))

    def test_valid_serials_reach_adb_unchanged_and_pinned(self):
        # the exact string is the single argument after -s (host names and IPv6 endpoints included)
        for ok in self.OK_SERIALS:
            self.assertEqual(fl.Device(ok).a, ['adb', '-s', ok], ok)
        fl.weathered = lambda *a: []
        for ok in ('192.0.2.3:5555', 'phone.local:5555', '[fd00::1]:5555'):
            self.reads = 0
            dev = FakeDevice()
            self.assertEqual(fl.run(args('weather', self.tmp, serial=ok), dev), 0, ok)

    def test_invalid_serials_refuse_before_any_phone_call(self):
        for bad in ('a b', '192.0.2.3:99999', 'x;y', '192.0.2.3', '[fd00::1]', 'phone.local:0'):
            self.reads = 0
            dev = FakeDevice()
            with self.assertRaises(fl.Refused, msg=bad):
                fl.run(args('weather', self.tmp, serial=bad), dev)
            self.assertEqual(dev.npng, 0)
            self.assertEqual(dev.events, [])
        # the missing serial is still refused
        with self.assertRaises(fl.Refused):
            fl.run(args('weather', self.tmp, serial=None), FakeDevice())

    def test_the_fake_clock_ignores_real_elapsed_time(self):
        # Low (r1): 2.9 s and 9.9 s cases pass even if the host is slow (the clock moves only by the costs)
        real_sleep = CLOCK.sleep
        for kw, limit in ((dict(png_cost=2.9), 3.0), (dict(png_cost=5.9, pre_check_cost=4.0), 10.0)):
            dev = self.slow_device(**kw)
            orig_png = dev.png

            def png(path, timeout=20, orig=orig_png):
                real_sleep(0.3)  # a slow host: PNG output, comparison and scheduling take real time
                return orig(path, timeout)
            dev.png = png
            self.assertEqual(self.run_with(dev, fresh_limit=limit), 0, kw)


def orb_frame(name):
    """A full 1080 x 2340 frame from a saved crop of the enemy area (rows 150-1250), HUD and coin included."""
    crop = _orb_crop(name)
    full = np.zeros((2340, 1080, 3), np.uint8)
    full[oc.ROW0:oc.ROW1] = crop
    return full


@functools.lru_cache(maxsize=None)
def _orb_crop(name):
    crop = cv2.imread(str(ORB_FX / name))
    crop.setflags(write=False)
    return crop


class Orb25(Base):
    """Work order 25: the 703 orb counter (shadow and auto)."""

    run_orbs = Orbs.run_orbs
    LABELS = json.loads((ORB_FX / 'labels.json').read_text(encoding='utf-8'))['labels']
    _plans = None  # the real exact-3/4/5 plans of the saved 703 board, solved once for the whole class

    @classmethod
    def setUpClass(cls):
        """Solve the three exact plans once with the real solver: the tests then do not depend on how fast the
        host solves while a 5 s freeze deadline runs (a slow solve would skip a count after the deadline)."""
        tmp = Path(tempfile.mkdtemp())
        cls.addClassCleanup(scratch.remove_tree, tmp)   # work order 106 (issue #74)
        e = [r[:] for r in board('703-board.txt')]
        e[2][2], e[2][3] = e[2][3], e[2][2]
        cls._plans = {}
        for n in (3, 4, 5):
            path = fl.plan(e, (3, 2), tmp, SOLVER, exact=n, timeout=120)
            cls._plans[n] = (path, (tmp / f'plan-{n}.log').read_text(encoding='utf-8'),
                             (tmp / f'board-{n}.txt').read_text(encoding='utf-8'), [r[:] for r in e])

    def setUp(self):
        super().setUp()
        self._real_plan = fl.plan
        cls = type(self)

        def cached(board_, start, run, solver, blocked=(), exact=None, timeout=60, defer=False):
            hit = cls._plans.get(exact)
            if hit is None or tuple(start) != (3, 2) or [r[:] for r in board_] != hit[3] or blocked:
                return cls._real_plan_fn(board_, start, run, solver, blocked=blocked, exact=exact, timeout=timeout,
                                         defer=defer)
            if defer:
                fl.PLAN_TEXT[(str(Path(run)), str(exact))] = hit[1]
            else:
                (Path(run) / f'plan-{exact}.log').write_text(hit[1], encoding='utf-8')
            (Path(run) / f'board-{exact}.txt').write_text(hit[2], encoding='utf-8')
            return list(hit[0]) if hit[0] else hit[0]
        cls._real_plan_fn = self._real_plan
        fl.plan = cached

    def tearDown(self):
        fl.plan = self._real_plan
        super().tearDown()

    def record(self):
        files = sorted(self.tmp.glob('orb-detector-*.json'))
        self.assertEqual(len(files), 1, files)
        return json.loads(files[0].read_text(encoding='utf-8'))

    def stream(self, dev):
        return [t for t in dev.after_cont() if t.startswith('m ')]

    # ---- the detector on the labelled frames
    def test_labelled_frames(self):
        self.assertEqual(self.LABELS, {'frozen-3.png': 3, 'frozen-5.png': 5, 'frozen-4.png': 4,
                                       'idle-0.png': 0, 'idle-0b.png': 0})
        for name, n in self.LABELS.items():
            res = oc.count_orbs(orb_frame(name))
            self.assertEqual(res['count'], n, name)
            self.assertTrue(res['confident'], (name, res['reason']))
            self.assertGreater(res['confidence'], .5, name)
            self.assertEqual(len(res['boxes']), n)
            self.assertIsNone(res['reason'])
            for b in res['boxes']:
                self.assertGreaterEqual(b['score'], oc.ACCEPT)
                self.assertEqual((b['w'], b['h']), (58, 58))

    def test_orb_positions_on_the_frames(self):
        want = {'frozen-3.png': [(609, 415), (669, 761), (339, 639)],
                'frozen-5.png': [(404, 756), (737, 563), (641, 780), (560, 404), (354, 524)],
                'frozen-4.png': [(672, 758), (386, 738), (406, 452), (692, 472)]}
        for name, centres in want.items():
            got = [(b['x'] + 29, b['y'] + 29) for b in oc.count_orbs(orb_frame(name))['boxes']]
            for cx, cy in centres:
                self.assertTrue(any(abs(cx - x) <= 4 and abs(cy - y) <= 4 for x, y in got), (name, cx, cy, got))

    def test_the_small_status_icon_under_cd_is_not_counted(self):
        # (202,531) on every frame: the smaller icon
        for name in ('frozen-3.png', 'idle-0.png'):
            full = orb_frame(name)
            icon = np.zeros_like(full)
            icon[501:561, 172:232] = full[501:561, 172:232]  # only the icon
            res = oc.count_orbs(icon)
            self.assertEqual(res['count'], 0, name)
            best = oc.matches(icon)[0][0] if oc.matches(icon) else 0
            self.assertLess(best, oc.AMBIGUOUS, f'the icon scores {best:.2f}')
        for name in ('frozen-3.png', 'frozen-5.png', 'frozen-4.png'):
            for b in oc.count_orbs(orb_frame(name))['boxes']:
                self.assertFalse(abs(b['x'] + 29 - 202) < 30 and abs(b['y'] + 29 - 531) < 30, 'the icon is a box')

    def test_the_detector_refuses_when_unsure(self):
        # wrong size
        res = oc.count_orbs(np.zeros((1170, 540, 3), np.uint8))
        self.assertFalse(res['confident'])
        self.assertIsNone(res['count'])
        self.assertIn('1080 x 2340', res['reason'])
        self.assertFalse(oc.count_orbs(None)['confident'])
        # an ambiguous match: an orb faded into the background until its score is in the unsure band
        base = orb_frame('idle-0.png')
        src = orb_frame('frozen-5.png')
        cx, cy = 404, 756
        found = None
        for alpha in np.arange(.9, .2, -.02):
            img = base.copy()
            patch = src[cy - 40:cy + 40, cx - 40:cx + 40].astype(np.float32)
            bg = img[900 - 40:900 + 40, 800 - 40:800 + 40].astype(np.float32)
            img[900 - 40:900 + 40, 800 - 40:800 + 40] = (alpha * patch + (1 - alpha) * bg).astype(np.uint8)
            top = oc.matches(img)[0]
            if oc.AMBIGUOUS + .03 < top[0] < oc.ACCEPT - .03 and abs(top[1] - 800) < 6:
                found = img
                break
        self.assertIsNotNone(found, 'a faded orb must reach the unsure band')
        res = oc.count_orbs(found)
        self.assertFalse(res['confident'])
        self.assertIn('between', res['reason'])
        # more than five orbs
        img = orb_frame('frozen-5.png')
        for k, (x, y) in enumerate(((200, 900), (300, 1000), (900, 900))):
            img[y - 32:y + 32, x - 32:x + 32] = src[cy - 32:cy + 32, cx - 32:cx + 32]
        res = oc.count_orbs(img)
        self.assertGreater(res['count'], 5)
        self.assertFalse(res['confident'])
        self.assertIn('more than 5', res['reason'])

    def test_command_line(self):
        import contextlib
        import io
        f = self.tmp / 'frame.png'
        cv2.imwrite(str(f), orb_frame('frozen-4.png'))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(oc.main([str(f), '--json']), 0)
        self.assertEqual(json.loads(buf.getvalue())['count'], 4)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            oc.main([str(f)])
        self.assertIn('orbs: 4 confident=True', buf.getvalue())

    # ---- shadow mode: log only, never act
    def test_shadow_logs_the_detector_next_to_the_agent_answer(self):
        code, dev = self.run_orbs('4', frozen=orb_frame('frozen-4.png'))
        self.assertEqual(code, 0, 'the agent answer is used as before')
        rec = self.record()
        self.assertEqual(rec['mode'], 'shadow')
        self.assertEqual(rec['detector']['count'], 4)
        self.assertTrue(rec['detector']['confident'])
        self.assertEqual(rec['answer'], 4)
        self.assertEqual(rec['answer_source'], 'agent')
        self.assertTrue(rec['agree'])
        self.assertIsNone(rec['review_item'])
        self.assertIn('orb detector (shadow): count 4', (self.tmp / 'actions.log').read_text(encoding='utf-8'))
        self.assertFalse(list(self.tmp.glob('orb-review-*')))

    def test_shadow_never_acts_on_the_detector(self):
        # no agent answer: the turn releases in place although the detector is confident
        code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'))
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        self.assertEqual(list(self.tmp.glob('orbs-answer-*.txt')), [])

    def test_disagreement_creates_a_review_item_with_the_frame(self):
        code, dev = self.run_orbs('5', frozen=orb_frame('frozen-3.png'))
        self.assertEqual(code, 0, 'the agent answer still decides')
        rec = self.record()
        self.assertFalse(rec['agree'])
        self.assertTrue(rec['review_item'])
        md = (self.tmp / rec['review_item']).read_text(encoding='utf-8')
        self.assertIn('# Recognition question', md)
        self.assertIn('Agent answer: 5', md)
        self.assertIn('Detector: 3', md)
        self.assertIn('status icon under "CD"', md)
        img = re.search(r'\]\((orb-review-[^)]+\.png)\)', md)[1]
        self.assertTrue(np.array_equal(cv2.imread(str(self.tmp / img)), cv2.imread(str(self.tmp / 'frozen.png'))))
        self.assertIn('disagrees with the agent', (self.tmp / 'actions.log').read_text(encoding='utf-8'))

    def test_any_numeric_disagreement_creates_a_review_item(self):
        # Medium (r1): confidence is evidence, not a condition. Confident zero vs agent 4:
        code, dev = self.run_orbs('4', frozen=orb_frame('idle-0.png'))
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 0)
        self.assertFalse(rec['agree'])
        self.assertTrue(rec['review_item'])
        # an unsure detector (3, not confident) vs agent 4: the item exists too, with the confidence in it
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        fl.detect_orbs = lambda frozen: dict(count=3, confidence=.2, confident=False, boxes=[], reason='unsure')
        try:
            code, dev = self.run_orbs('4', frozen=orb_frame('frozen-3.png'))
        finally:
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 0, 'the agent answer decides')
        rec = self.record()
        self.assertTrue(rec['review_item'], 'an item for every disagreement')
        self.assertFalse(rec['agree'])
        md = (self.tmp / rec['review_item']).read_text(encoding='utf-8')
        self.assertIn('confident False', md)
        self.assertIn('Agent answer: 4', md)
        self.assertTrue((self.tmp / re.search(r'\]\((orb-review-[^)]+\.png)\)', md)[1]).exists())
        # agreeing answers: no item, even if unsure
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        fl.detect_orbs = lambda frozen: dict(count=4, confidence=.2, confident=False, boxes=[], reason='unsure')
        try:
            self.run_orbs('4', frozen=orb_frame('frozen-4.png'))
        finally:
            fl.detect_orbs = detect_orig
        self.assertIsNone(self.record()['review_item'])

    def test_a_faded_fourth_orb_is_a_disagreement_with_an_item(self):
        # the reviewer's case: a faded 4th orb, detector 3 and unsure, agent 4
        base = orb_frame('frozen-3.png')
        src = orb_frame('frozen-5.png')
        img = None
        for alpha in np.arange(.9, .2, -.02):
            g = base.copy()
            patch = src[756 - 40:756 + 40, 404 - 40:404 + 40].astype(np.float32)
            bg = g[1000 - 40:1000 + 40, 800 - 40:800 + 40].astype(np.float32)
            g[1000 - 40:1000 + 40, 800 - 40:800 + 40] = (alpha * patch + (1 - alpha) * bg).astype(np.uint8)
            res = oc.count_orbs(g)
            if res['count'] == 3 and not res['confident']:
                img = g
                break
        self.assertIsNotNone(img)
        code, dev = self.run_orbs('4', frozen=img)
        self.assertEqual(code, 0)
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 3)
        self.assertFalse(rec['detector']['confident'])
        self.assertEqual(rec['answer'], 4)
        self.assertTrue(rec['review_item'])

    # ---- round 1 findings of the review (REVIEW-25-FINDINGS-r1)
    def test_two_overlapping_orbs_are_two_peaks_and_the_count_is_unsure(self):
        # High (r1): the orb at (609,415) copied to (647,453), 54 px away; both match above 0.88.
        src = orb_frame('frozen-3.png')
        img = src.copy()
        img[453 - 32:453 + 32, 647 - 32:647 + 32] = src[415 - 32:415 + 32, 609 - 32:609 + 32]
        scores = [round(m[0], 2) for m in oc.matches(img) if m[0] >= oc.ACCEPT]
        self.assertEqual(len(scores), 4, 'two separate peaks')
        res = oc.count_orbs(img)
        self.assertEqual(res['count'], 4)
        self.assertFalse(res['confident'], 'overlapping orbs: unsure')
        self.assertIn('overlapping', res['reason'])
        # the same copy placed clear of the original is four confident orbs
        img2 = src.copy()
        img2[485 - 32:485 + 32, 679 - 32:679 + 32] = src[415 - 32:415 + 32, 609 - 32:609 + 32]
        self.assertEqual(oc.count_orbs(img2)['count'], 4, 'four separate peaks')
        self.assertFalse(oc.count_orbs(img2)['confident'], 'but not a ring: unsure')
        self.assertIn('ring', oc.count_orbs(img2)['reason'])
        # the original frames are unchanged by the smaller suppression
        for name, n in self.LABELS.items():
            self.assertEqual(oc.count_orbs(orb_frame(name))['count'], n, name)
        # auto never sends an exact-3 route for it; shadow records the disagreement
        code, dev = self.run_orbs(None, frozen=img, orb_detector='auto')
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        code, dev = self.run_orbs('3', frozen=img)
        self.assertEqual(code, 0, 'shadow: the agent answer decides')
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4)
        self.assertTrue(rec['review_item'])

    def test_detection_is_bounded_by_the_deadline(self):
        # High (r1): the fake clock passes the deadline during the detector: no answer, no planning.
        offset = [0.0]
        real = CLOCK.monotonic
        planned = []
        real_plan = fl.plan
        fl.plan = lambda *a, **k: planned.append(k.get('exact')) or real_plan(*a, **k)

        def slow(frozen):
            offset[0] += 100.0
            return dict(count=4, confidence=1.0, confident=True, boxes=[], reason=None)
        fl.detect_orbs = slow
        fl.time = argparse.Namespace(sleep=CLOCK.sleep, monotonic=lambda: real() + offset[0], time=time.time,
                                     time_ns=time.time_ns)
        try:
            for extra in (dict(), dict(demo=True)):
                for f in self.tmp.glob('*'):
                    f.unlink()
                offset[0] = 0.0
                self.reads = 0
                dev = FakeDevice()
                dev.frames[2] = orb_frame('frozen-4.png')
                fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
                code = fl.run(args('orbs', self.tmp, orb_detector='auto', **extra), dev)
                self.assertEqual(code, 4, extra)
                self.assertEqual(self.stream(dev), [], extra)
                self.assertEqual(planned, [], 'no planning after the deadline')
                self.assertEqual(list(self.tmp.glob('orbs-answer-*.txt')), [])
                self.assert_safe_end(dev)
                text = (self.tmp / 'actions.log').read_text(encoding='utf-8')
                self.assertIn('no answer, no planning', text)
        finally:
            fl.time = CLOCK
            fl.detect_orbs = detect_orig
            fl.plan = real_plan

    def test_a_blocked_detector_does_not_hold_up_the_release(self):
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 0.6, 0.0
        gate = CLOCK.event()
        fl.detect_orbs = lambda frozen: (gate.wait(5), dict(count=4, confidence=1.0, confident=True, boxes=[]))[1]
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        t0 = CLOCK.monotonic()
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            gate.set()
            fl.detect_orbs = detect_orig
        self.assertLess(CLOCK.monotonic() - t0, 4.0, 'the host did not wait for the detector')
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        self.assertEqual(list(self.tmp.glob('orbs-answer-*.txt')), [])
        rec = self.record() if list(self.tmp.glob('orb-detector-*.json')) else None
        if rec:
            self.assertIn('not finished', rec['detector']['reason'])

    def _agent_writes_during_planning(self, text):
        """The agent writes its answer while the plans are computed (the real race)."""
        real = fl.plan
        wrote = []

        def plan(*a, **k):
            if not wrote:
                path = re.findall(r'to (\S+orbs-answer-\d+\.txt)', self._stdout.getvalue())[-1]
                Path(path).write_text(text)
                wrote.append(path)
            return real(*a, **k)
        fl.plan = plan
        return real

    # ---- round 2 findings of the review (REVIEW-25-FINDINGS-r2)
    def _strip_frame(self):
        f = orb_frame('frozen-4.png')
        f[467:477, 660:724] = orb_frame('idle-0b.png')[467:477, 660:724]  # a 10 px strip across one orb
        return f

    def _disc_frame(self):
        f = orb_frame('frozen-3.png')
        src = f.copy()
        yy, xx = np.mgrid[0:2340, 0:1080]
        m = np.roll(np.roll(((xx - 609) ** 2 + (yy - 415) ** 2) <= 29 ** 2, 19, 0), 19, 1)
        shifted = np.roll(np.roll(src, 19, 0), 19, 1)
        f[m] = shifted[m]  # a 29 px disc copied 27 px away
        return f

    def test_a_covered_orb_does_not_give_a_confident_three(self):
        # High (r2): four distinct orbs, one partly covered: 3 matches that are not a ring of three.
        img = self._strip_frame()
        res = oc.count_orbs(img)
        self.assertEqual(res['count'], 3)
        self.assertFalse(res['confident'])
        self.assertIn('ring', res['reason'])
        self.assertIn('[90, 90, 180]', res['reason'])
        # auto with no agent answer: no route, no selection
        code, dev = self.run_orbs(None, frozen=img, orb_detector='auto')
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertIsNone(rec['answer'])
        self.assertIsNone(rec['answer_source'])

    def test_a_disc_copied_next_to_an_orb_is_not_hidden_by_the_suppression(self):
        img = self._disc_frame()
        peaks = [round(m[0], 2) for m in oc.matches(img)]
        self.assertTrue(any(oc.AMBIGUOUS <= v < oc.ACCEPT for v in peaks), peaks)
        res = oc.count_orbs(img)
        self.assertFalse(res['confident'])
        self.assertIn('between', res['reason'])
        code, dev = self.run_orbs(None, frozen=img, orb_detector='auto')
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])

    def test_the_ring_rule(self):
        for name, n in (('frozen-3.png', 3), ('frozen-4.png', 4), ('frozen-5.png', 5)):
            boxes = oc.count_orbs(orb_frame(name))['boxes']
            ok, text = oc.ring_fit([(b['x'] + 29, b['y'] + 29) for b in boxes])
            self.assertTrue(ok, text)
        # equal angles: a regular polygon passes, a shifted point or a missing one does not
        import math
        ring = lambda n, r=203, c=(539, 605), skip=(): [
            (c[0] + r * math.cos(2 * math.pi * k / n), c[1] + r * math.sin(2 * math.pi * k / n))
            for k in range(n) if k not in skip]
        for n in (3, 4, 5):
            self.assertTrue(oc.ring_fit(ring(n))[0], n)
        self.assertFalse(oc.ring_fit(ring(4, skip=(1,)))[0], 'one of four missing')
        self.assertFalse(oc.ring_fit(ring(5, skip=(2,)))[0], 'one of five missing')
        bad = ring(4)
        bad[0] = (bad[0][0] + 30, bad[0][1])
        self.assertFalse(oc.ring_fit(bad)[0], 'one orb moved')
        self.assertFalse(oc.ring_fit(ring(3, r=60))[0], 'implausible radius')
        self.assertFalse(oc.ring_fit(ring(4)[:2])[0], 'two orbs')
        # one or two matches are never confident
        img = orb_frame('frozen-3.png')
        img[761 - 40:761 + 40, 669 - 40:669 + 40] = orb_frame('idle-0.png')[761 - 40:761 + 40, 669 - 40:669 + 40]
        img[639 - 40:639 + 40, 339 - 40:339 + 40] = orb_frame('idle-0.png')[639 - 40:639 + 40, 339 - 40:339 + 40]
        res = oc.count_orbs(img)
        self.assertEqual(res['count'], 1)
        self.assertFalse(res['confident'])

    def test_review_files_are_written_after_the_release(self):
        # Medium (r2): a slow copy of the review frame must not delay CONT or UP.
        order = []
        real = fl.shutil.copy2
        holder = {}

        def slow_copy(src, dst, *a, **k):
            if 'orb-review' in str(dst):
                dev = holder['dev']
                order.append(('copy', 'CONT' in dev.events, 'u' in dev.events))
                CLOCK.sleep(0.3)
            return real(src, dst, *a, **k)
        fl.shutil.copy2 = slow_copy
        try:
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-3.png')
            holder['dev'] = dev
            answer_later = CLOCK.thread(target=self._answer_when_asked, args=('5',))
            answer_later.start()
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            fl.shutil.copy2 = real
        self.assertEqual(code, 0)
        self.assertEqual(order, [('copy', True, True)], 'copied after CONT and UP')
        self.assertTrue(self.record()['review_item'])

    def _answer_when_asked(self, text, delay=0.3):
        end = CLOCK.monotonic() + 30
        seen = len(re.findall(r'write the orb count \(3, 4 or 5\) to (\S+)', self._stdout.getvalue()))
        while CLOCK.monotonic() < end:
            found = re.findall(r'write the orb count \(3, 4 or 5\) to (\S+)', self._stdout.getvalue())
            if len(found) > seen:
                CLOCK.sleep(delay)
                Path(found[-1]).write_text(text)
                return
            CLOCK.sleep(0.05)

    def test_the_deadline_is_checked_before_each_solve(self):
        offset = [0.0]
        real = CLOCK.monotonic
        calls = []
        real_plan = fl.plan

        def plan(*a, **k):
            calls.append(k.get('exact'))
            offset[0] += 100.0  # the first solve runs past the deadline
            return real_plan(*a, **k)
        fl.plan = plan
        fl.time = argparse.Namespace(sleep=CLOCK.sleep, monotonic=lambda: real() + offset[0], time=time.time,
                                     time_ns=time.time_ns)
        try:
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            fl.time = CLOCK
            fl.plan = real_plan
        self.assertEqual(code, 4)
        self.assertEqual(calls, [3], 'no solve for 4 and 5 after the deadline')
        self.assertEqual(self.stream(dev), [])
        # demo: the exact solve is not started when the deadline passed while the answer was read
        for f in self.tmp.glob('*'):
            f.unlink()
        calls.clear()
        offset[0] = 0.0
        fl.time = argparse.Namespace(sleep=CLOCK.sleep, monotonic=lambda: real() + offset[0], time=time.time,
                                     time_ns=time.time_ns)
        real_read = fl.lookup_agent_answer

        def read(path):
            offset[0] += 100.0
            return real_read(path)
        fl.lookup_agent_answer = read
        fl.plan = plan
        try:
            self.reads = 0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
            t = CLOCK.thread(target=self._answer_when_asked, args=('4',))
            t.start()
            code = fl.run(args('orbs', self.tmp, demo=True), dev)
        finally:
            fl.time = CLOCK
            fl.plan = real_plan
            fl.lookup_agent_answer = real_read
        self.assertEqual(code, 4)
        self.assertEqual(calls, [], 'the exact solve was not started after the deadline')

    def test_a_slow_shadow_detector_does_not_cost_the_agent_turn(self):
        # Medium (r2): shadow never waits for the detector.
        gate = CLOCK.event()
        fl.detect_orbs = lambda frozen: (gate.wait(60), dict(count=4, confidence=1.0, confident=True, boxes=[]))[1]
        t0 = CLOCK.monotonic()
        try:
            code, dev = self.run_orbs('4', frozen=orb_frame('frozen-4.png'))
        finally:
            gate.set()
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 0, 'the agent route was sent')
        self.assertTrue(self.stream(dev))
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 4)
        self.assertEqual(rec['answer'], 4)
        self.assertEqual(rec['answer_source'], 'agent')
        self.assertIsNone(rec['detector']['count'])
        self.assertIn('not finished', rec['detector']['reason'])

    def test_demo_auto_keeps_an_answer_that_arrives_during_the_exact_solve(self):
        # Medium (r2): the race of round 1, now with --demo.
        real = fl.plan

        def plan(*a, **k):
            if k.get('exact') == 4:
                path = re.findall(r'to (\S+orbs-answer-\d+\.txt)', self._stdout.getvalue())[-1]
                Path(path).write_text('5')
            return real(*a, **k)
        fl.plan = plan
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto', demo=True)
        finally:
            fl.plan = real
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        for rec in (sm['orb_detector'], self.record()):
            self.assertEqual(rec['agent_answer_reread'], 5)
            self.assertEqual(rec['detector']['count'], 4)
            self.assertFalse(rec['agree'])
            self.assertTrue(rec['review_item'])
            self.assertTrue((self.tmp / rec['review_item']).exists())
        self.assertIsNone(sm['orb_detector']['answer'], 'a contradicted detector selection is withdrawn')

    def test_one_read_for_selection_and_record(self):
        # Low (r2): the file changes between two reads; shadow must use one.
        calls = []
        real = fl.lookup_agent_answer

        def read(path):
            calls.append(1)
            return (True, 4, 4, '4') if len(calls) == 1 else (True, 5, 5, '5')
        fl.lookup_agent_answer = read
        try:
            code, dev = self.run_orbs('4', frozen=orb_frame('frozen-4.png'))
        finally:
            fl.lookup_agent_answer = real
        self.assertEqual(len(calls), 1, 'shadow reads the agent file once')
        rec = self.record()
        self.assertEqual((rec['agent_answer'], rec['answer'], rec['answer_source']), (4, 4, 'agent'))
        self.assertTrue(rec['agree'])
        self.assertIsNone(rec['review_item'])

    def test_an_out_of_range_number_stays_in_the_record_and_the_review(self):
        # Low (r2): detector 4, agent 7: no route, but the observed number and an item are kept.
        real = self._agent_writes_during_planning('7')
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        finally:
            fl.plan = real
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 7)
        self.assertFalse(rec['agent_answer_valid'])
        self.assertIsNone(rec['answer'])
        self.assertFalse(rec['agree'])
        md = (self.tmp / rec['review_item']).read_text(encoding='utf-8')
        self.assertIn('Agent answer: 7', md)
        # shadow with an agent answer of 7: no route (not 3-5), observed number recorded
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        code, dev = self.run_orbs('7', frozen=orb_frame('frozen-4.png'))
        self.assertEqual(code, 4)
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 7)
        self.assertFalse(rec['agent_answer_valid'])
        self.assertTrue(rec['review_item'])
        # text that is not a number: no observed number, no item
        self.assertEqual(fl.read_agent_answer(self.tmp / 'missing.txt'), (None, None, ''))
        f = self.tmp / 'x.txt'
        f.write_text('four')
        self.assertEqual(fl.read_agent_answer(f), (None, None, 'four'))
        f.write_text(' 4\n')
        self.assertEqual(fl.read_agent_answer(f), (4, 4, '4'))
        f.write_text('7')
        self.assertEqual(fl.read_agent_answer(f), (7, None, '7'))

    def test_help_names_the_record_and_says_auto_never_writes_the_agent_file(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            fl.main(['--help'])
        text = ' '.join(buf.getvalue().split())
        self.assertIn('RUN/orb-detector-TOKEN.json', text)
        self.assertIn('never writes the agent answer file', text)
        self.assertNotIn('writes the answer itself', text)

    # ---- round 3 findings of the review (REVIEW-25-FINDINGS-r3)
    def _agent_file(self):
        return re.findall(r'to (\S+orbs-answer-\d+\.txt)', self._stdout.getvalue())[-1]

    def _run_with_cont_hook(self, text, **kw):
        """Run an orbs turn on the four-orb frame; the agent writes TEXT while CONT is on its way."""
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        orig = dev.signal
        wrote = []

        def signal(sig, pid, timeout=15):
            if sig == 'CONT' and not wrote and text is not None:
                Path(self._agent_file()).write_text(text)
                wrote.append(1)
            return orig(sig, pid, timeout)
        dev.signal = signal
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
        self.reads = 0
        return fl.run(args('orbs', self.tmp, **kw), dev), dev

    def test_a_contradicting_answer_during_cont_cancels_the_auto_route(self):
        # Medium (r3): the file appears after the final read, before CONT returns.
        code, dev = self._run_with_cont_hook('5', orb_detector='auto')
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [], 'no move packet, only UP')
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4)
        self.assertEqual(rec['agent_answer_late'], 5)
        self.assertTrue(rec['cancelled_before_send'])
        self.assertIsNone(rec['answer'])
        self.assertTrue(rec['review_item'])
        self.assertIn('Agent answer: 5', (self.tmp / rec['review_item']).read_text(encoding='utf-8'))
        self.assertIn('late agent answer', (self.tmp / 'actions.log').read_text(encoding='utf-8'))
        # the same number, or no answer: the route is sent
        for f in self.tmp.glob('*'):
            f.unlink()
        code, dev = self._run_with_cont_hook('4', orb_detector='auto')
        self.assertEqual(code, 0)
        self.assertTrue(self.stream(dev))
        self.assertFalse(self.record()['cancelled_before_send'])
        for f in self.tmp.glob('*'):
            f.unlink()
        code, dev = self._run_with_cont_hook(None, orb_detector='auto')
        self.assertEqual(code, 0)
        self.assertIsNone(self.record()['agent_answer_late'])

    def test_an_invalid_late_answer_also_cancels_and_is_kept(self):
        code, dev = self._run_with_cont_hook('-1', orb_detector='auto')
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['agent_answer_late'], -1)
        self.assertTrue(rec['review_item'])

    def test_a_route_in_progress_is_never_changed(self):
        # an answer after the first move packet changes nothing: no cancel, no resend
        real = fl.send_route
        wrote = []

        def send(write, pts, active, budget, **kw):
            def counted(text):
                write(text)
                if not wrote:
                    Path(self._agent_file()).write_text('5')
                    wrote.append(1)
            return real(counted, pts, active, budget, **kw)
        fl.send_route = send
        try:
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.send_route = real
        self.assertEqual(code, 0)
        first_rec = self.record()
        moves = self.stream(dev)
        self.assertGreater(len(moves), 100, 'the whole route was sent')
        self.assertEqual(dev.events.count('u'), 1)
        # a control run without the late answer sends the identical stream: nothing was changed or resent
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        dev2 = FakeDevice()
        dev2.frames[2] = orb_frame('frozen-4.png')
        self.assertEqual(fl.run(args('orbs', self.tmp, orb_detector='auto'), dev2), 0)
        self.assertEqual(self.stream(dev2), moves)
        rec = first_rec
        self.assertFalse(rec['cancelled_before_send'])
        self.assertEqual((rec['answer'], rec['answer_source']), (4, 'detector'), 'the decision is unchanged')
        self.assertEqual(rec['agent_answer_after'], 5, 'the later answer is kept as separate evidence')
        self.assertTrue(rec['review_item'])

    def test_a_shadow_detector_result_that_is_ready_before_the_evidence_is_kept(self):
        # Medium (r3): agent 5, the detector finishes while CONT is on its way (after the shadow poll).
        gate = CLOCK.event()
        real_detect = detect_orig
        fl.detect_orbs = lambda frozen: (gate.wait(60), real_detect(frozen))[1]
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                gate.set()
                CLOCK.sleep(0.6)  # the detector (0.3 s of work) is ready before UP
            return orig(sig, pid, timeout)
        dev.signal = signal
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
        t = CLOCK.thread(target=self._answer_when_asked, args=('5', 0.2))
        t.start()
        try:
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            gate.set()
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 0, 'the agent route (5) is sent')
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4, 'the late but ready result is kept')
        self.assertEqual(rec['agent_answer'], 5, 'compared with the original agent answer')
        self.assertFalse(rec['agree'])
        self.assertTrue(rec['review_item'])
        self.assertEqual((rec['answer'], rec['answer_source']), (5, 'agent'))
        self.assertIn('late result', (self.tmp / 'actions.log').read_text(encoding='utf-8'))

    def test_shadow_demo_with_an_invalid_agent_answer_keeps_the_late_detector_result(self):
        # the second reproduction: detector done 50-100 ms after the host's poll, agent 7, demo
        real_detect = detect_orig
        fl.detect_orbs = lambda frozen: (CLOCK.sleep(0.15), real_detect(frozen))[1]
        try:
            code, dev = self.run_orbs('7', frozen=orb_frame('frozen-4.png'), demo=True)
        finally:
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 4)
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4)
        self.assertEqual(rec['agent_answer'], 7)
        self.assertFalse(rec['agent_answer_valid'])
        self.assertTrue(rec['review_item'])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        self.assertEqual(sm['orb_detector']['detector']['count'], 4)

    def test_one_validity_rule_for_selection_and_record(self):
        # Low (r3): '04' and '-1' are observed integers, never valid answers.
        f = self.tmp / 'a.txt'
        for text, want in (('04', (4, None, '04')), ('-1', (-1, None, '-1')), ('+4', (4, None, '+4')), ('+7', (7, None, '+7')), ('++4', (None, None, '++4')), ('+-4', (None, None, '+-4')),
                           ('4.0', (None, None, '4.0')), (' 5\n', (5, 5, '5')), ('003', (3, None, '003')),
                           ('7', (7, None, '7')), ('\u0664', (None, None, '\ufffd\ufffd')), ('', (None, None, '')),
                           ('12345678', (None, None, '12345678'))):
            f.write_text(text, encoding='utf-8')
            self.assertEqual(fl.read_agent_answer(f), want, repr(text))
        # shadow with '04': no route, nothing selected, consistent record
        code, dev = self.run_orbs('04', frozen=orb_frame('frozen-4.png'))
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 4)
        self.assertFalse(rec['agent_answer_valid'])
        self.assertIsNone(rec['answer'])
        self.assertIsNone(rec['answer_source'])
        # auto with detector 4 and a signed -1 during the planning: no route, the number stays, an item exists
        for f_ in self.tmp.glob('*'):
            f_.unlink()
        self.reads = 0
        real = self._agent_writes_during_planning('-1')
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        finally:
            fl.plan = real
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['agent_answer'], -1)
        self.assertFalse(rec['agent_answer_valid'])
        self.assertTrue(rec['review_item'])

    # ---- round 4 findings of the review (REVIEW-25-FINDINGS-r4)
    def _fake_clock(self):
        offset = [0.0]
        real = CLOCK.monotonic
        real_sleep = CLOCK.sleep
        ns = argparse.Namespace(sleep=real_sleep, monotonic=lambda: real() + offset[0], time=time.time,
                                time_ns=time.time_ns)
        fl.time = ns
        return offset, ns

    def _auto_turn(self, **kw):
        fl.FREEZE_LIMIT, fl.ORB_WAIT = kw.pop('limit', 1.0), 4.0
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        self.reads = 0
        return dev

    def test_a_slow_final_read_cannot_start_a_route_after_the_deadline(self):
        # Medium (r4): the three time checks run AFTER the last file access, before the first write.
        for case, delay, extra in (('deadline', 100.0, {}), ('2.5 s after CONT', 2.7, {}),
                                   ('turn budget', 2.0, dict(move_budget=9.0))):
            for f in self.tmp.glob('*'):
                f.unlink()
            offset, ns = self._fake_clock()
            real_read = fl.lookup_agent_answer
            dev = self._auto_turn()

            def read(path, dev=dev, delay=delay):
                if 'CONT' in dev.events:
                    offset[0] += delay  # the slow read at the first write boundary
                return real_read(path)
            fl.lookup_agent_answer = read
            try:
                code = fl.run(args('orbs', self.tmp, orb_detector='auto', **extra), dev)
            finally:
                fl.time = CLOCK
                fl.lookup_agent_answer = real_read
            self.assertEqual(self.stream(dev), [], f'{case}: no packet')
            self.assertEqual(dev.after_cont(), ['u 0\nc\n'], case)
            self.assertIn(code, (3, 4), case)
            self.assertEqual(dev.events.count('u'), 1)
        # the control: a fast read sends the route
        for f in self.tmp.glob('*'):
            f.unlink()
        dev = self._auto_turn()
        self.assertEqual(fl.run(args('orbs', self.tmp, orb_detector='auto'), dev), 0)
        self.assertTrue(self.stream(dev))

    def test_the_last_read_follows_the_first_sleep(self):
        # Low (r4): an answer published during the 15 ms sleep before the first write still cancels.
        offset, ns = self._fake_clock()
        dev = self._auto_turn()
        wrote = []
        real_sleep = CLOCK.sleep

        def sleep(seconds):
            if seconds == 0.015 and not wrote and 'CONT' in dev.events:
                Path(self._agent_file()).write_text('5')
                wrote.append(1)
            real_sleep(seconds)
        ns.sleep = sleep
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.time = CLOCK
        self.assertTrue(wrote)
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [], 'cancelled at the first write boundary')
        rec = self.record()
        self.assertTrue(rec['cancelled_before_send'])
        self.assertEqual(rec['agent_answer_late'], 5)
        self.assertTrue(rec['review_item'])

    def test_auto_keeps_a_disagreement_when_no_route_could_be_sent(self):
        # Medium (r4): demo (no route) with the answer supplied during CONT; and a blocked detector.
        code, dev = self._run_with_cont_hook('5', orb_detector='auto', demo=True)
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        for rec in (sm['orb_detector'], self.record()):
            self.assertEqual(rec['agent_answer_after'], 5)
            self.assertEqual(rec['detector']['count'], 4)
            self.assertTrue(rec['review_item'])
        # default budget: the route does not fit, no route; the answer is still kept
        for f in self.tmp.glob('*'):
            f.unlink()
        code, dev = self._run_with_cont_hook('5', orb_detector='auto', move_budget=5.0)
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['agent_answer_after'], 5)
        self.assertTrue(rec['review_item'])
        # a blocked detector that finishes at CONT, with 5 on disk: count recovered AND the answer kept
        for f in self.tmp.glob('*'):
            f.unlink()
        gate = CLOCK.event()
        fl.detect_orbs = lambda frozen: (gate.wait(60), detect_orig(frozen))[1]
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 0.8, 0.0
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                Path(self._agent_file()).write_text('5')
                gate.set()
                CLOCK.sleep(0.6)
            return orig(sig, pid, timeout)
        dev.signal = signal
        self.reads = 0
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            gate.set()
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4, 'the late count is recovered')
        self.assertEqual(rec['agent_answer_after'], 5, 'the answer already on disk is kept')
        self.assertTrue(rec['review_item'])

    def test_a_completed_detector_error_is_not_reported_as_a_timeout(self):
        # Low (r4)
        gate = CLOCK.event()
        fl.detect_orbs = lambda frozen: (gate.wait(60), dict(count=None, confidence=0.0, confident=False, boxes=[],
                                                              reason='detector error: template missing'))[1]
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                gate.set()
                CLOCK.sleep(0.3)
            return orig(sig, pid, timeout)
        dev.signal = signal
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
        t = CLOCK.thread(target=self._answer_when_asked, args=('7',))
        t.start()
        try:
            code = fl.run(args('orbs', self.tmp, demo=True), dev)
        finally:
            gate.set()
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 4)
        rec = self.record()
        self.assertIn('template missing', rec['detector']['reason'])
        self.assertNotIn('pending', rec['detector'])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        self.assertIn('template missing', sm['orb_detector']['detector']['reason'])
        self.assertNotIn('not finished', json.dumps(sm['orb_detector']['detector']))
        # a worker that never finishes stays "pending / not finished"
        for f in self.tmp.glob('*'):
            f.unlink()
        gate2 = CLOCK.event()
        fl.detect_orbs = lambda frozen: (gate2.wait(60), {})[1]
        self.reads = 0
        try:
            code, dev = self.run_orbs('7', frozen=orb_frame('frozen-4.png'), demo=True)
        finally:
            gate2.set()
            fl.detect_orbs = detect_orig
        rec = self.record()
        self.assertIn('not finished', rec['detector']['reason'])
        self.assertTrue(rec['detector']['pending'])

    def test_an_explicit_plus_sign_keeps_the_number(self):
        # Low (r4): +7 is observed 7 and invalid for selection.
        code, dev = self.run_orbs('+7', frozen=orb_frame('frozen-4.png'), demo=True)
        self.assertEqual(code, 4)
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 7)
        self.assertFalse(rec['agent_answer_valid'])
        self.assertTrue(rec['review_item'])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        self.assertEqual(sm['orb_detector']['agent_answer'], 7)
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        code, dev = self.run_orbs('+4', frozen=orb_frame('frozen-4.png'))
        self.assertEqual(code, 4, '+4 is not exactly 4: no route')
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 4)
        self.assertFalse(rec['agent_answer_valid'])
        self.assertIsNone(rec['answer'])

    # ---- round 5 findings of the review (REVIEW-25-FINDINGS-r5)
    def test_no_answer_file_read_after_the_deadline(self):
        # Medium (r5): the planning used the time; the slow lookups must not start after the deadline.
        for mode in ('auto', 'shadow'):
            for f in self.tmp.glob('*'):
                f.unlink()
            offset, ns = self._fake_clock()
            reads = []
            real_read = fl.lookup_agent_answer
            real_plan = fl.plan
            dev = self._auto_turn()

            def read(path, dev=dev):
                reads.append('CONT' in dev.events)
                offset[0] += 0.65  # a slow volume
                return real_read(path)

            def plan(*a, **k):
                offset[0] += 6.0  # the last solve ends after the 5 s freeze deadline
                return real_plan(*a, **k)
            fl.lookup_agent_answer = read
            fl.plan = plan
            self.reads = 0
            try:
                code = fl.run(args('orbs', self.tmp, orb_detector=mode), dev)
            finally:
                fl.time = CLOCK
                fl.lookup_agent_answer = real_read
                fl.plan = real_plan
            self.assertEqual(code, 4, mode)
            self.assertEqual(self.stream(dev), [], mode)
            self.assertNotIn(False, reads, f'{mode}: no read before CONT, i.e. none after the deadline')
            text = (self.tmp / 'actions.log').read_text(encoding='utf-8')
            self.assertIn('deadline passed', text)
            self.assertEqual(dev.after_cont(), ['u 0\nc\n'])

    def test_the_second_decision_read_is_skipped_when_the_deadline_passes_between_them(self):
        # demo: the first read is on time, the exact solve crosses the deadline, the re-read must not start
        offset, ns = self._fake_clock()
        pre_cont_reads = []
        real_read = fl.lookup_agent_answer
        real_plan = fl.plan
        dev = self._auto_turn()

        def read(path):
            pre_cont_reads.append('CONT' in dev.events)
            return real_read(path)

        def plan(*a, **k):
            offset[0] += 100.0
            return real_plan(*a, **k)
        fl.lookup_agent_answer = read
        fl.plan = plan
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto', demo=True), dev)
        finally:
            fl.time = CLOCK
            fl.lookup_agent_answer = real_read
            fl.plan = real_plan
        self.assertEqual(code, 4)
        self.assertEqual(pre_cont_reads.count(False), 1, 'one read before CONT, the re-read was skipped')

    def test_every_numeric_observation_is_compared_with_the_detector(self):
        # Low (r5): agent 4 during planning, corrected to 5 after the first packet.
        real = fl.send_route
        wrote = []
        agent_during_planning = self._agent_writes_during_planning('4')

        def send(write, pts, active, budget, **kw):
            def counted(text):
                write(text)
                if not wrote:
                    Path(self._agent_file()).write_text('5')
                    wrote.append(1)
            return real(counted, pts, active, budget, **kw)
        fl.send_route = send
        try:
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.send_route = real
            fl.plan = agent_during_planning
        self.assertEqual(code, 0, 'the decision (4) and the route are unchanged')
        rec = self.record()
        self.assertEqual((rec['agent_answer'], rec['answer'], rec['answer_source']), (4, 4, 'detector'))
        self.assertEqual(rec['agent_answer_after'], 5)
        self.assertFalse(rec['agree'], 'a later correction is a disagreement')
        self.assertEqual(rec['conflicts'], [dict(timing='after the release', value=5)])
        md = (self.tmp / rec['review_item']).read_text(encoding='utf-8')
        self.assertIn('Agent answer: 5 (after the release)', md)
        self.assertIn('Conflicting agent observations: 5 after the release', md)
        # a correction during CONT: cancelled, and the item names the value that disagrees (5), not the first (4)
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        agent_during_planning = self._agent_writes_during_planning('4')
        try:
            code, dev = self._run_with_cont_hook('5', orb_detector='auto')
        finally:
            fl.plan = agent_during_planning
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 4)
        self.assertEqual(rec['agent_answer_late'], 5)
        self.assertEqual(rec['conflicts'][0], dict(timing='before the first move', value=5))
        md = (self.tmp / rec['review_item']).read_text(encoding='utf-8')
        self.assertIn('Agent answer: 5 (before the first move)', md)
        self.assertNotIn('Agent answer: 4', md)
        # agreeing observations: no conflict, no item
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        agent_during_planning = self._agent_writes_during_planning('4')
        try:
            code, dev = self._run_with_cont_hook('4', orb_detector='auto')
        finally:
            fl.plan = agent_during_planning
        self.assertEqual(code, 0)
        rec = self.record()
        self.assertTrue(rec['agree'])
        self.assertEqual(rec['conflicts'], [])
        self.assertIsNone(rec['review_item'])

    def test_an_interrupted_solve_still_leaves_the_detector_record_and_the_item(self):
        # Low (r5): agent 5 on disk, detector 4 in the log, Ctrl+C during the first exact solve.
        real = fl.plan
        calls = []

        def plan(*a, **k):
            if not calls:
                calls.append(1)
                Path(self._agent_file()).write_text('5')
                CLOCK.sleep(0.3)  # the detector (0.25 s) is done
                raise KeyboardInterrupt
            return real(*a, **k)
        fl.plan = plan
        try:
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            self.reads = 0
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            fl.plan = real
        self.assertEqual(code, 3, 'an interrupt after the touch is uncertain')
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'], 'only UP after CONT')
        self.assert_safe_end(dev)
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4, 'the late detector result is recovered')
        self.assertIsNone(rec['answer'], 'the decision stays unset')
        self.assertIsNone(rec['answer_source'])
        self.assertEqual(rec['agent_answer_after'], 5)
        self.assertFalse(rec['agree'])
        self.assertTrue(rec['review_item'])
        self.assertTrue((self.tmp / rec['review_item']).exists())
        # auto: the same
        for f in self.tmp.glob('*'):
            f.unlink()
        calls.clear()
        fl.plan = plan
        try:
            self.reads = 0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.plan = real
        self.assertEqual(code, 3)
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4)
        self.assertEqual(rec['agent_answer_after'], 5)
        self.assertTrue(rec['review_item'])

    # ---- round 6 findings of the review (REVIEW-25-FINDINGS-r6)
    def test_one_bounded_lookup_and_the_release_does_not_wait_for_a_second_slow_call(self):
        # Medium (r6): the answer file is looked up ONCE per decision (no exists() plus read); a slow volume
        # costs one lookup, and the deadline is checked after it.
        for mode in ('auto', 'shadow'):
            for f in self.tmp.glob('*'):
                f.unlink()
            offset, ns = self._fake_clock()
            lookups = []
            cont_at = []
            real_lookup = fl.lookup_agent_answer
            real_plan = fl.plan
            dev = self._auto_turn(limit=1.0)
            deadline_gap = [None]

            def lookup(path, dev=dev):
                lookups.append(('CONT' in dev.events, offset[0]))
                offset[0] += 0.65  # each slow call on the volume
                return real_lookup(path)

            def plan(*a, **k):
                # the last solve ends 40 ms before the 5 s freeze deadline (limit 1 + ORB_WAIT 4)
                if deadline_gap[0] is None:
                    deadline_gap[0] = True
                    offset[0] += 4.5
                return real_plan(*a, **k)
            orig_signal = dev.signal

            def signal(sig, pid, timeout=15, orig=orig_signal):
                if sig == 'CONT':
                    cont_at.append(offset[0])
                return orig(sig, pid, timeout)
            dev.signal = signal
            fl.lookup_agent_answer = lookup
            fl.plan = plan
            self.reads = 0
            try:
                code = fl.run(args('orbs', self.tmp, orb_detector=mode), dev)
            finally:
                fl.time = CLOCK
                fl.lookup_agent_answer = real_lookup
                fl.plan = real_plan
            before_cont = [x for x in lookups if not x[0]]
            self.assertLessEqual(len(before_cont), 1, f'{mode}: at most one lookup before CONT')
            self.assertEqual(code, 4, mode)
            self.assertEqual(self.stream(dev), [], mode)
            if before_cont:
                # the release starts right after that single lookup, not after a second slow call
                self.assertLess(cont_at[0] - before_cont[0][1], 0.65 + 0.4, mode)

    def test_no_lookup_when_the_first_sleep_crosses_the_deadline(self):
        # Medium (r6): 8 ms left, the 15 ms sleep before the first write crosses the deadline.
        offset, ns = self._fake_clock()
        dev = self._auto_turn()
        lookups = []
        real_lookup = fl.lookup_agent_answer
        real_sleep = CLOCK.sleep

        def lookup(path):
            lookups.append(('CONT' in dev.events, 'u' in dev.events))
            return real_lookup(path)

        def sleep(seconds):
            if seconds == 0.015 and 'CONT' in dev.events:
                offset[0] += 100.0  # crosses the freeze deadline
            real_sleep(seconds)
        ns.sleep = sleep
        fl.lookup_agent_answer = lookup
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.time = CLOCK
            fl.lookup_agent_answer = real_lookup
        self.assertIn(code, (3, 4), 'the turn budget check or the gate stops it')
        self.assertEqual(self.stream(dev), [])
        self.assertEqual([x for x in lookups if x[0] and not x[1]], [], 'no lookup between CONT and UP')
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])

    def test_a_deadline_passed_during_the_last_lookup_cancels_without_losing_the_value(self):
        offset, ns = self._fake_clock()
        dev = self._auto_turn()
        real_lookup = fl.lookup_agent_answer

        def lookup(path):
            res = real_lookup(path)
            if 'CONT' in dev.events and 'u' not in dev.events:
                Path(path).write_text('5')  # published, then the slow read returns after the deadline
                res = real_lookup(path)
                offset[0] += 100.0
            return res
        fl.lookup_agent_answer = lookup
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.time = CLOCK
            fl.lookup_agent_answer = real_lookup
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        rec = self.record()
        self.assertEqual(rec['agent_answer_late'], 5, 'the value that was read is kept')
        self.assertTrue(rec['review_item'])

    def test_a_known_conflict_survives_a_later_path_change(self):
        # Medium (r6): the status comes from the same read; renaming the file afterwards changes nothing.
        agent_during = self._agent_writes_during_planning('4')
        real_lookup = fl.lookup_agent_answer
        dev = self._auto_turn()
        moved = []

        def lookup(path):
            res = real_lookup(path)
            if 'CONT' in dev.events and 'u' not in dev.events and res[1] == 5 and not moved:
                moved.append(Path(path).read_text())
                Path(path).unlink()  # removed right after the read: a later exists() would say "no answer"
            return res
        real_signal = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                Path(self._agent_file()).write_text('5')  # the correction arrives during CONT
            return real_signal(sig, pid, timeout)
        dev.signal = signal
        fl.lookup_agent_answer = lookup
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.lookup_agent_answer = real_lookup
            fl.plan = agent_during
        self.assertEqual(moved, ['5'])
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [], 'the conflict that was read cancels the route')
        rec = self.record()
        self.assertEqual(rec['agent_answer_late'], 5)
        self.assertTrue(rec['cancelled_before_send'])
        self.assertIn(dict(timing='before the first move', value=5), rec['conflicts'])

    def test_the_lookup_status_and_value_come_from_one_read(self):
        f = self.tmp / 'x.txt'
        self.assertEqual(fl.lookup_agent_answer(f), (False, None, None, ''))
        f.write_text('5')
        self.assertEqual(fl.lookup_agent_answer(f), (True, 5, 5, '5'))
        f.write_text('+7')
        self.assertEqual(fl.lookup_agent_answer(f), (True, 7, None, '+7'))
        f.write_text('four')
        self.assertEqual(fl.lookup_agent_answer(f), (True, None, None, 'four'))
        f.unlink()
        self.assertEqual(fl.lookup_agent_answer(f)[0], False)
        # the decision code has no second path check on the answer file
        src = Path(fl.__file__).read_text(encoding='utf-8')
        body = src[src.index("def run(args, dev=None):"):]
        self.assertNotIn('answer.exists()', body)
        self.assertNotIn('Path(sel_path).exists()', body)

    def test_an_observation_is_saved_when_the_read_returns(self):
        # Low (r6) a: shadow demo reads 5, starts the exact-5 solve; the file changes to 4; Ctrl+C in the solve.
        real = fl.plan

        def plan(*a, **k):
            if k.get('exact') == 5:
                Path(self._agent_file()).write_text('4')
                CLOCK.sleep(0.3)
                raise KeyboardInterrupt
            return real(*a, **k)
        fl.plan = plan
        try:
            code, dev = self.run_orbs('5', frozen=orb_frame('frozen-4.png'), demo=True)
        finally:
            fl.plan = real
        self.assertEqual(code, 3)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        rec = self.record()
        self.assertEqual(rec['agent_answer'], 5, 'the decision read was saved when it returned')
        self.assertEqual(rec['agent_answer_after'], 4)
        self.assertEqual(rec['detector']['count'], 4)
        self.assertFalse(rec['agree'])
        self.assertIn(dict(timing='at the decision', value=5), rec['conflicts'])
        self.assertTrue(rec['review_item'])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        self.assertEqual(sm['orb_detector']['agent_answer'], 5)

    def test_an_interrupted_detector_wait_still_leaves_the_record(self):
        # Low (r6) b: auto demo, Ctrl+C while waiting for the detector, 5 on disk, the worker returns 4 at CONT.
        gate = CLOCK.event()
        fl.detect_orbs = lambda frozen: (gate.wait(60), detect_orig(frozen))[1]
        real_get = fl.OrbDetector.get
        calls = []

        def get(self_, timeout):
            if timeout > 0.01 and not calls:  # the blocking wait of auto mode
                calls.append(1)
                Path(self_agent_file()).write_text('5')
                raise KeyboardInterrupt
            return real_get(self_, timeout)
        self_agent_file = self._agent_file
        fl.OrbDetector.get = get
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                gate.set()
                CLOCK.sleep(0.6)
            return orig(sig, pid, timeout)
        dev.signal = signal
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
        self.reads = 0
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto', demo=True), dev)
        finally:
            gate.set()
            fl.OrbDetector.get = real_get
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 3)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4, 'the worker was registered before the wait')
        self.assertEqual(rec['agent_answer_after'], 5)
        self.assertTrue(rec['review_item'])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        self.assertEqual(sm['orb_detector']['detector']['count'], 4)

    # ---- round 7 findings of the review (REVIEW-25-FINDINGS-r7)
    def test_only_a_missing_file_is_absent(self):
        # Medium (r7): a locked / denied / unreadable file is THERE but unreadable, never "no answer".
        f = self.tmp / 'a.txt'
        self.assertEqual(fl.lookup_agent_answer(f), (False, None, None, ''))
        f.write_text('5')
        real = Path.read_text

        def locked(self_, *a, **k):
            if self_.name == 'a.txt':
                raise PermissionError('locked')
            return real(self_, *a, **k)
        Path.read_text = locked
        try:
            res = fl.lookup_agent_answer(f)
        finally:
            Path.read_text = real
        self.assertEqual(res, (True, None, None, 'unreadable: PermissionError'))
        d = self.tmp / 'adir.txt'
        d.mkdir()
        res = fl.lookup_agent_answer(d)
        self.assertTrue(res[0])
        self.assertTrue(res[3].startswith('unreadable:'), res)

    def test_a_locked_answer_file_at_the_first_move_cancels_the_route(self):
        # the reviewer's case: agreed on 4, then 5 written during CONT and locked until the first packet
        real = Path.read_text
        locked = [False]

        def read_text(self_, *a, **k):
            if self_.name.startswith('orbs-answer-') and locked[0]:
                raise PermissionError('locked by the agent')
            return real(self_, *a, **k)
        dev = self._auto_turn()
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                Path(self._agent_file()).write_text('5')
                locked[0] = True
            return orig(sig, pid, timeout)
        dev.signal = signal
        Path.read_text = read_text
        try:
            # the lock is released after UP (the post-release read can see the answer)
            real_up = dev.touch

            def touch():
                t = real_up()
                real_close = t.close

                def close():
                    locked[0] = False
                    real_close()
                t.close = close
                return t
            dev.touch = touch
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            Path.read_text = real
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [], 'an unreadable answer is no permission to send')
        rec = self.record()
        self.assertIn('PermissionError', rec['agent_read_error'])
        self.assertTrue(rec['cancelled_before_send'])
        self.assertIsNone(rec['answer'])

    def test_an_unreadable_answer_blocks_the_decision_in_both_modes(self):
        real = Path.read_text

        def read_text(self_, *a, **k):
            if self_.name.startswith('orbs-answer-'):
                raise PermissionError('denied')
            return real(self_, *a, **k)
        Path.read_text = read_text
        try:
            # shadow: the agent file exists (the helper thread wrote it with write_text, which is not patched)
            code, dev = self.run_orbs('4', frozen=orb_frame('frozen-4.png'))
        finally:
            Path.read_text = real
        self.assertEqual(code, 4, 'shadow: no route from an unreadable answer')
        self.assertEqual(self.stream(dev), [])
        self.assertIn('PermissionError', self.record()['agent_read_error'])

    def test_a_stalled_read_does_not_hold_the_release(self):
        # Medium (r7): the host waits for the file I/O at most until the freeze deadline.
        gate = CLOCK.event()
        real_lookup = fl.lookup_agent_answer
        calls = []

        def stalled(path):
            calls.append(1)
            gate.wait(8)  # a hung volume
            return real_lookup(path)
        for mode in ('auto', 'shadow'):
            for f in self.tmp.glob('*'):
                f.unlink()
            calls.clear()
            gate.clear()
            fl.lookup_agent_answer = stalled
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 0.5, 2.0
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            cont_at = []
            orig = dev.signal
            t0 = [None]

            def signal(sig, pid, timeout=15, orig=orig):
                if sig == 'CONT':
                    cont_at.append(CLOCK.monotonic())
                return orig(sig, pid, timeout)
            dev.signal = signal
            self.reads = 0
            start = CLOCK.monotonic()
            try:
                code = fl.run(args('orbs', self.tmp, orb_detector=mode), dev)
            finally:
                gate.set()
                fl.lookup_agent_answer = real_lookup
            self.assertEqual(code, 4, mode)
            self.assertEqual(self.stream(dev), [], mode)
            self.assertTrue(calls, mode)
            # the 8 s stall did not delay CONT: the deadline (2.5 s after STOP) plus slack, far below 8 s
            self.assertLess(cont_at[0] - start, 6.0, mode)
            self.assertLess(CLOCK.monotonic() - start, 7.5, mode)

    def test_a_stalled_first_move_lookup_does_not_hold_cont_and_up(self):
        gate = CLOCK.event()
        real_lookup = fl.lookup_agent_answer
        dev = self._auto_turn()

        def stalled(path):
            if 'CONT' in dev.events and 'u' not in dev.events:
                gate.wait(8)
            return real_lookup(path)
        fl.lookup_agent_answer = stalled
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 1.5
        start = CLOCK.monotonic()
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            gate.set()
            fl.lookup_agent_answer = real_lookup
        self.assertIn(code, (3, 4))
        self.assertEqual(self.stream(dev), [])
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        self.assertLess(CLOCK.monotonic() - start, 7.5)

    def test_bounded_lookup(self):
        f = self.tmp / 'b.txt'
        f.write_text('4')
        self.assertEqual(fl.bounded_lookup(f, CLOCK.monotonic() + 5), (True, 4, 4, '4'))
        self.assertEqual(fl.bounded_lookup(self.tmp / 'none.txt', CLOCK.monotonic() + 5), (False, None, None, ''))
        # no time left: no lookup at all
        calls = []
        real = fl.lookup_agent_answer
        fl.lookup_agent_answer = lambda p: calls.append(1) or real(p)
        try:
            res = fl.bounded_lookup(f, CLOCK.monotonic() - 1)
        finally:
            fl.lookup_agent_answer = real
        self.assertEqual(calls, [])
        self.assertEqual(res, (True, None, None, 'unreadable: lookup timed out'))
        # a stalled read returns at the deadline
        gate = CLOCK.event()
        fl.lookup_agent_answer = lambda p: (gate.wait(5), (True, 4, 4, '4'))[1]
        t0 = CLOCK.monotonic()
        try:
            res = fl.bounded_lookup(f, CLOCK.monotonic() + 0.3)
        finally:
            gate.set()
            fl.lookup_agent_answer = real
        self.assertLess(CLOCK.monotonic() - t0, 1.5)
        self.assertEqual(res[3], 'unreadable: lookup timed out')

    def test_the_post_release_lookup_keeps_a_disagreement_that_it_read(self):
        # Low (r7): the file is renamed right after the post-UP lookup; the 5 that was read must stay.
        agent = self._agent_writes_during_planning('4')
        real_lookup = fl.lookup_agent_answer
        dev = self._auto_turn()
        state = {'done': False}

        def lookup(path):
            if 'u' in dev.events and not state['done']:
                Path(path).write_text('5')  # the correction arrives just before the post-UP lookup
                res = real_lookup(path)
                Path(path).unlink()  # renamed away right after it: a later exists() would say "none"
                state['done'] = True
                return res
            return real_lookup(path)
        fl.lookup_agent_answer = lookup
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto', demo=True), dev)
        finally:
            fl.lookup_agent_answer = real_lookup
            fl.plan = agent
        self.assertEqual(code, 4)
        rec = self.record()
        self.assertEqual(rec['agent_answer_after'], 5)
        self.assertFalse(rec['agree'])
        self.assertTrue(rec['review_item'])
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        self.assertEqual(sm['orb_detector']['agent_answer_after'], 5)

    # Round 8: one slow volume serves both the answer and actions.log.
    def _volume_stall(self, mode, after_cont):
        dev = self._auto_turn()
        fl.FREEZE_LIMIT, fl.ORB_WAIT = (20, 40) if after_cont else (2, 0)
        times, early_logs = {}, []
        released = CLOCK.event()

        class Events(list):
            def append(self, event):
                super().append(event)
                if event in ('STOP', 'CONT', 'u'):
                    times[event] = CLOCK.monotonic()
                if event == 'u':
                    released.set()
        dev.events = Events()
        real_open = Path.open
        rd = self.tmp / mode

        def slow_open(path, *a, **kw):
            if path.parent != rd:  # a fake agent from another turn can still have a write in progress
                return real_open(path, *a, **kw)
            answer = path.name.startswith('orbs-answer-')
            if answer and (not after_cont or 'CONT' in times) and not released.is_set():
                times.setdefault('stall', CLOCK.monotonic())
            if (answer or path.name == 'actions.log') and 'stall' in times and not released.is_set():
                if not answer:
                    early_logs.append('after CONT' if 'CONT' in times else 'before CONT')
                released.wait(max(0, times['stall'] + 3.35 - CLOCK.monotonic()))
            return real_open(path, *a, **kw)

        try:
            with patch.object(Path, 'open', slow_open):
                code = fl.run(args('orbs', rd, orb_detector=mode, move_budget=9.0), dev)
        finally:
            released.set()
        self.assertIn('stall', times)
        self.assertEqual(early_logs, [], 'no log access from the stalled read through UP')
        self.assertEqual(code, 4)
        self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
        self.assert_safe_end(dev)
        rec = json.loads(next(rd.glob('orb-detector-*.json')).read_text(encoding='utf-8'))
        self.assertIn('timed out', rec['agent_read_error'])
        self.assertIn('timed out', (rd / 'actions.log').read_text(encoding='utf-8'))
        return times

    def test_long_freeze_does_not_extend_the_first_packet_wait(self):
        times = self._volume_stall('auto', after_cont=True)
        self.assertLess(times['u'] - times['CONT'], fl.MAX_GAP + 0.4)

    def test_answer_timeout_logs_only_after_release_in_both_modes(self):
        for mode in ('auto', 'shadow'):
            with self.subTest(mode=mode):
                times = self._volume_stall(mode, after_cont=False)
                self.assertLessEqual(times['CONT'], times['u'])
                self.assertLess(times['u'] - times['STOP'], 3.0, 'UP before the guard')

    def test_first_lookup_reserves_route_time_and_counts_the_cont_reply(self):
        profile = fl.touch_profile.CONSERVATIVE
        route_cost = len(list(fl.points(self._plans[4][0], profile))) * fl.PACKET_COST
        opening = 0.35 + 11 * 0.015  # 11 opening packets, then the pre-STOP delay
        for case, cont_delay, budget, expected in [('CONT', 2.3, 60, 0.2),
                                                   ('route', 0, opening + route_cost + 0.1, 0.1)]:
            with self.subTest(case=case):
                dev = self._auto_turn(limit=56)
                now, waits = [100.0], []
                def advance(s):
                    now[0] += s
                clock = argparse.Namespace(monotonic=lambda: now[0], sleep=advance, time=time.time)
                original_signal = dev.signal
                def signal(sig, pid, timeout=15):
                    if sig == 'CONT':
                        advance(cont_delay)
                    return original_signal(sig, pid, timeout)
                dev.signal = signal
                def answer(path, until):
                    if 'CONT' in dev.events and 'u' not in dev.events:
                        waits.append(until - now[0])
                        return True, None, None, 'unreadable: lookup timed out'
                    return False, None, None, ''
                with patch.object(fl, 'time', clock), patch.object(fl, 'bounded_lookup', answer), \
                     patch.object(fl.touch_profile, 'selected', return_value=profile):
                    self.assertEqual(fl.run(args('orbs', self.tmp / case, orb_detector='auto', move_budget=budget), dev), 4)
                self.assertEqual(dev.after_cont(), ['u 0\nc\n'])
                self.assertEqual(len(waits), 1)
                self.assertAlmostEqual(waits[0], expected - 0.015)  # the first sleep also used time

    # ---- round 9 findings of the review (REVIEW-25-FINDINGS-r9)
    def _stall_plan_files(self, seconds, only=('plan-',)):
        """A storage stall on the plan logs and their demo copies (plan-N.log, plan-plan.log, *-best-*.log)."""
        real_write = Path.write_text
        marks = []

        def write_text(self_, *a, **k):
            if any(self_.name.startswith(o) or '-best-' in self_.name for o in only) and self_.suffix in ('.log', '.tmp'):
                marks.append((self_.name, CLOCK.monotonic()))
                CLOCK.sleep(seconds)
            return real_write(self_, *a, **k)
        Path.write_text = write_text
        return real_write, marks

    def test_plan_files_are_written_after_the_release_not_during_the_freeze(self):
        # Medium (r9): a storage stall on a plan log must not delay CONT and UP.
        for mode in ('auto', 'shadow'):
            for f in self.tmp.glob('*'):
                f.unlink()
            fl.PLAN_TEXT.clear()
            real_write, marks = self._stall_plan_files(1.2)
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')
            events = []
            orig = dev.signal

            def signal(sig, pid, timeout=15, orig=orig, events=events):
                events.append((sig, CLOCK.monotonic()))
                return orig(sig, pid, timeout)
            dev.signal = signal
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 4.0
            self.reads = 0
            t = CLOCK.thread(target=self._answer_when_asked, args=('4', 0.1))
            if mode == 'shadow':
                t.start()
            try:
                code = fl.run(args('orbs', self.tmp, orb_detector=mode, demo=True), dev)
            finally:
                Path.write_text = real_write
            self.assertEqual(code, 4, mode)
            cont_at = [x[1] for x in events if x[0] == 'CONT'][0]
            self.assertTrue(marks, f'{mode}: the plan files were written (after the release)')
            self.assertTrue(all(m[1] >= cont_at for m in marks), f'{mode}: no plan file I/O before CONT')
            sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
            if sm['best_plan_file']:
                self.assertTrue((self.tmp / sm['best_plan_file']).exists(), mode)
                self.assertTrue((self.tmp / 'plan-4.log').exists(), mode)

    def test_a_normal_auto_turn_writes_its_plan_logs_after_up(self):
        # non-demo auto with 3/4/5 plans: nothing of the plan logs is written before CONT
        fl.PLAN_TEXT.clear()
        real_write, marks = self._stall_plan_files(0.0)
        dev = self._auto_turn()
        order = []
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            order.append(sig)
            marks.append((f'<{sig}>', CLOCK.monotonic()))
            return orig(sig, pid, timeout)
        dev.signal = signal
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            Path.write_text = real_write
        self.assertEqual(code, 0)
        names = [m[0] for m in marks]
        cont = names.index('<CONT>')
        self.assertFalse([n for n in names[:cont] if n.startswith('plan-')], 'no plan log before CONT')
        for n in (3, 4, 5):
            self.assertTrue((self.tmp / f'plan-{n}.log').exists(), n)

    def test_the_whole_plan_call_is_bounded_by_the_deadline(self):
        # a plan() that hangs on file access cannot hold the release: the host abandons it at the deadline
        gate = CLOCK.event()
        real = fl.plan

        def hung(*a, **k):
            gate.wait(10)
            return real(*a, **k)
        fl.plan = hung
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 0.5, 1.0
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        start = CLOCK.monotonic()
        try:
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            gate.set()
            fl.plan = real
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        self.assertLess(CLOCK.monotonic() - start, 8.0, 'the 10 s hang did not delay the release')
        self.assertIn('did not finish before the deadline', (self.tmp / 'actions.log').read_text(encoding='utf-8'))

    def test_bounded_call(self):
        self.assertEqual(fl.bounded_call(lambda: 7, CLOCK.monotonic() + 5), (7, False))
        gate = CLOCK.event()
        t0 = CLOCK.monotonic()
        self.assertEqual(fl.bounded_call(lambda: gate.wait(5), CLOCK.monotonic() + 0.3), (None, True))
        gate.set()
        self.assertLess(CLOCK.monotonic() - t0, 1.5)
        with self.assertRaises(KeyboardInterrupt):
            fl.bounded_call(lambda: (_ for _ in ()).throw(KeyboardInterrupt()), CLOCK.monotonic() + 5)
        # no time left: the call is not waited for
        self.assertEqual(fl.bounded_call(lambda: CLOCK.sleep(0.3) or 1, CLOCK.monotonic() - 1), (None, True))

    def test_plan_defer_keeps_the_log_in_memory(self):
        fl.PLAN_TEXT.clear()
        b = board('703-board.txt')
        b[2][2], b[2][3] = b[2][3], b[2][2]
        path = fl.plan(b, (3, 2), self.tmp, SOLVER, exact=3, defer=True)
        self.assertTrue(path)
        self.assertFalse((self.tmp / 'plan-3.log').exists(), 'nothing written to the run folder yet')
        self.assertTrue((self.tmp / 'board-3.txt').exists(), 'the solver input is needed on disk')
        self.assertIn('[TOS] DRY_RUN=1', fl.PLAN_TEXT[(str(self.tmp), '3')])
        # the default still writes at once
        fl.plan(b, (3, 2), self.tmp, SOLVER, exact=4)
        self.assertTrue((self.tmp / 'plan-4.log').exists())

    def test_a_detector_that_finishes_during_the_post_release_lookup_is_kept(self):
        # Low (r9): shadow, no answer at the decision, 5 written during CONT, detector done during the lookup.
        gate = CLOCK.event()
        fl.detect_orbs = lambda frozen: (gate.wait(60), detect_orig(frozen))[1]
        real_lookup = fl.lookup_agent_answer
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                Path(self._agent_file()).write_text('5')
            return orig(sig, pid, timeout)
        dev.signal = signal

        def lookup(path):
            if 'u' in dev.events:  # the post-release lookup: the detector finishes while it runs
                gate.set()
                CLOCK.sleep(0.8)
            return real_lookup(path)
        fl.lookup_agent_answer = lookup
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 0.6, 0.0
        self.reads = 0
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='shadow'), dev)
        finally:
            gate.set()
            fl.lookup_agent_answer = real_lookup
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 4)
        rec = self.record()
        self.assertEqual(rec['agent_answer_after'], 5)
        self.assertEqual(rec['detector']['count'], 4, 'the late result was polled again before the comparison')
        self.assertNotIn('pending', rec['detector'])
        self.assertFalse(rec['agree'])
        self.assertTrue(rec['review_item'])

    # ---- round 10 findings of the review (REVIEW-25-FINDINGS-r10)
    def test_no_log_file_access_while_the_game_is_paused(self):
        # Medium (r10): from the STOP attempt on the log file is not touched until CONT; the console shows every
        # line at once (the agent gets the answer path in time); the file gets the lines after the release.
        for mode in ('auto', 'shadow'):
            for f in self.tmp.glob('*'):
                f.unlink()
            real_open = Path.open
            paused_opens = []
            dev = FakeDevice()
            dev.frames[2] = orb_frame('frozen-4.png')

            def opened(self_, *a, **k):
                if self_.name == 'actions.log' and 'STOP' in dev.events and 'CONT' not in dev.events:
                    paused_opens.append(1)
                return real_open(self_, *a, **k)
            Path.open = opened
            fl.FREEZE_LIMIT, fl.ORB_WAIT = 1.0, 3.0
            self.reads = 0
            try:
                code = fl.run(args('orbs', self.tmp, orb_detector=mode), dev)
            finally:
                Path.open = real_open
            self.assertEqual(code, {'auto': 0, 'shadow': 4}[mode], mode)  # auto sends its route, shadow has no agent
            self.assertEqual(paused_opens, [], f'{mode}: no log file access between STOP and CONT')
            self.assertIn('write the orb count', self._stdout.getvalue(), f'{mode}: the prompt is on the console')
            written = (self.tmp / 'actions.log').read_text(encoding='utf-8')
            self.assertIn('STOP sent', written, 'the deferred lines are written after the release')
            self.assertIn('write the orb count', written)

    def test_the_prompt_stall_cannot_delay_release(self):
        # the reviewer's case: the log open for the prompt stalls longer than the guard allows
        real_open = Path.open
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        stalled = []

        def opened(self_, *a, **k):
            if self_.name == 'actions.log' and 'STOP sent' not in ''.join(stalled) and 'CONT' not in dev.events \
                    and 'STOP' in dev.events:
                stalled.append('x')
                CLOCK.sleep(3.0)
            return real_open(self_, *a, **k)
        Path.open = opened
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 0.5, 1.0
        cont = []
        orig = dev.signal

        def signal(sig, pid, timeout=15):
            if sig == 'CONT':
                cont.append(CLOCK.monotonic())
            return orig(sig, pid, timeout)
        dev.signal = signal
        self.reads = 0
        stop_at = []
        orig2 = dev.signal

        def signal2(sig, pid, timeout=15):
            if sig == 'STOP':
                stop_at.append(CLOCK.monotonic())
            return orig2(sig, pid, timeout)
        dev.signal = signal2
        try:
            code = fl.run(args('orbs', self.tmp), dev)
        finally:
            Path.open = real_open
        self.assertEqual(code, 4)
        self.assertEqual(stalled, [], 'no log open between STOP and CONT')
        self.assertLess(cont[0] - stop_at[0], 2.5, 'CONT within the freeze limit plus slack, not after a stall')

    def test_the_frozen_image_copy_is_made_after_the_release(self):
        order = []
        real = fl.shutil.copy2
        dev = FakeDevice()

        def copy2(src, dst, *a, **k):
            if 'frozen' in str(dst):
                order.append(('CONT' in dev.events, 'u' in dev.events))
                CLOCK.sleep(0.3)
            return real(src, dst, *a, **k)
        fl.shutil.copy2 = copy2
        fl.weathered = lambda *a: [(4, 1)]
        try:
            code = fl.run(args('weather', self.tmp, demo=True, **Demo22.w7(self)), dev)
        finally:
            fl.shutil.copy2 = real
        self.assertIn(code, (0, 4))
        self.assertEqual(order, [(True, True)], 'copied after CONT and UP')

    def test_agent_answer_during_planning_is_not_attributed_to_the_detector(self):
        # Medium (r1): auto selects 4, the agent writes 5 while the plans are computed.
        real = self._agent_writes_during_planning('5')
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        finally:
            fl.plan = real
        self.assertEqual(code, 4, 'contradiction: release in place')
        self.assertEqual(self.stream(dev), [], 'no route for either count')
        rec = self.record()
        self.assertEqual(rec['detector']['count'], 4)
        self.assertEqual(rec['agent_answer'], 5)
        self.assertIsNone(rec['answer'])
        self.assertIsNone(rec['answer_source'])
        self.assertFalse(rec['agree'])
        self.assertTrue(rec['review_item'], 'the disagreement is kept')
        self.assertIn('disagree -> release in place', (self.tmp / 'actions.log').read_text(encoding='utf-8'))
        # the same value from the agent is no contradiction
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        real = self._agent_writes_during_planning('4')
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        finally:
            fl.plan = real
        self.assertEqual(code, 0)
        rec = self.record()
        self.assertEqual((rec['agent_answer'], rec['answer'], rec['answer_source']), (4, 4, 'detector'))
        self.assertTrue(rec['agree'])
        self.assertIsNone(rec['review_item'])

    def test_a_late_invalid_agent_file_also_blocks_the_detector_route(self):
        real = self._agent_writes_during_planning('7')
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        finally:
            fl.plan = real
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])

    # ---- auto mode
    def test_auto_selects_the_count_when_confident(self):
        code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        self.assertEqual(code, 0, 'the route for 4 orbs was sent with no agent answer')
        self.assertEqual(list(self.tmp.glob('orbs-answer-*.txt')), [], 'the agent file is never written by the tool')
        rec = self.record()
        self.assertEqual(rec['answer'], 4)
        self.assertIsNone(rec['agent_answer'])
        self.assertEqual(rec['answer_source'], 'detector')
        self.assertIsNone(rec['agree'], 'no agent answer to compare with')
        self.assertIsNone(rec['review_item'])
        self.assert_safe_end(dev)
        self.assertTrue(self.stream(dev))

    def test_auto_waits_for_the_agent_when_not_confident_or_not_3_to_5(self):
        # 0 orbs (confident but outside 3-5): the agent decides
        code, dev = self.run_orbs('3', frozen=orb_frame('idle-0.png'), orb_detector='auto')
        self.assertEqual(code, 0)
        rec = self.record()
        self.assertEqual(rec['answer_source'], 'agent')
        self.assertEqual(rec['answer'], 3)
        # unsure detector and no agent: release in place
        for f in self.tmp.glob('*'):
            f.unlink()
        self.reads = 0
        fl.detect_orbs = lambda frozen: dict(count=4, confidence=.2, confident=False, boxes=[], reason='unsure')
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        finally:
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 4)
        self.assertEqual(self.stream(dev), [])
        self.assertEqual(list(self.tmp.glob('orbs-answer-*.txt')), [])

    def test_auto_respects_the_deadline(self):
        fl.FREEZE_LIMIT, fl.ORB_WAIT = 0.0, 0.0
        called = []
        fl.detect_orbs = lambda frozen: called.append(1) or detect_orig(frozen)
        dev = FakeDevice()
        dev.frames[2] = orb_frame('frozen-4.png')
        try:
            code = fl.run(args('orbs', self.tmp, orb_detector='auto'), dev)
        finally:
            fl.detect_orbs = detect_orig
        self.assertEqual(code, 4)
        self.assertEqual(called, [], 'no detection after the deadline')
        self.assertEqual(list(self.tmp.glob('orbs-answer-*.txt')), [])
        self.assertIn('skipped', (self.tmp / 'actions.log').read_text(encoding='utf-8'))
        self.assertEqual(self.stream(dev), [])

    def test_auto_keeps_the_frozen_board_check(self):
        # a board mismatch releases in place before the detector can write an answer
        orig = fl.classify

        def cls(png, img, overlay, timeout=20):
            b = orig(png, img, overlay)
            if self.reads > 1:
                b[4][0] = 'd' if b[4][0] != 'd' else 'w'
            return b
        fl.classify = cls
        code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
        self.assertEqual(code, 4)
        self.assertEqual(list(self.tmp.glob('orbs-answer-*.txt')), [])
        self.assertEqual(self.stream(dev), [])

    def test_auto_with_demo_saves_the_route_and_releases(self):
        calls = []
        real = fl.plan

        def spy(*a, **k):
            calls.append(k.get('exact'))
            return real(*a, **k)
        fl.plan = spy
        try:
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-5.png'), orb_detector='auto', demo=True)
        finally:
            fl.plan = real
        self.assertEqual(code, 4, 'demo: release in place')
        self.assertEqual(self.stream(dev), [])
        self.assertEqual(calls, [5], 'one exact solve, for the detected count')
        sm = json.loads(sorted(self.tmp.glob('demo-*-summary.json'))[0].read_text(encoding='utf-8'))
        self.assertEqual(sm['orb_count'], 5)
        self.assertEqual(sm['orb_detector']['answer_source'], 'detector')
        self.assertEqual(sm['orb_detector']['detector']['count'], 5)
        self.assertEqual(sm['best_first_combos'], 5)

    def test_a_failing_detector_never_blocks_the_turn(self):
        def boom(frozen):
            raise RuntimeError('template missing')
        orig_cnt = oc.count_orbs
        oc.count_orbs = boom
        try:
            code, dev = self.run_orbs('4', frozen=orb_frame('frozen-4.png'))
            self.assertEqual(code, 0)
            rec = self.record()
            self.assertIsNone(rec['detector']['count'])
            self.assertIn('detector error', rec['detector']['reason'])
            for f in self.tmp.glob('orb-*'):
                f.unlink()
            self.reads = 0
            code, dev = self.run_orbs(None, frozen=orb_frame('frozen-4.png'), orb_detector='auto')
            self.assertEqual(code, 4, 'auto falls back to the agent, who is silent: release')
        finally:
            oc.count_orbs = orig_cnt

    def test_option_values(self):
        for bad in ('manual', '', None, 'AUTO'):
            dev = FakeDevice()
            self.reads = 0
            with self.assertRaises(fl.Refused, msg=repr(bad)):
                fl.run(args('orbs', self.tmp, orb_detector=bad), dev)
            self.assertEqual(dev.events, [])
        for mode in ('weather', 'reveal'):
            dev = FakeDevice()
            self.reads = 0
            with self.assertRaises(fl.Refused):
                fl.run(args(mode, self.tmp, orb_detector='auto'), dev)
            self.assertEqual(dev.events, [])
        seen = []
        orig = fl.run
        fl.run = lambda a, dev=None: seen.append(a) or 1
        base = ['orbs', '--run', str(self.tmp), '--start', '2,2', '--step', '3,2', '--serial', 'x']
        try:
            fl.main(base)
            fl.main(base + ['--orb-detector', 'auto'])
        finally:
            fl.run = orig
        self.assertEqual(seen[0].orb_detector, 'shadow')
        self.assertEqual(seen[1].orb_detector, 'auto')
        with self.assertRaises(SystemExit):
            fl.main(base + ['--orb-detector', 'manual'])


detect_orig = fl.detect_orbs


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
