"""Work order 58: drag profile by transport, device schedule, Wi-Fi observation. Offline, fake clock, no ADB, no touch."""
from contextlib import ExitStack, contextmanager
import io
import os
from pathlib import Path
from shutil import which
import subprocess
import tempfile
from threading import Thread
import time
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import drag
import freeze_live
import special_cells
import touch_profile as tp
import turn
from test_guards import Clock

USB = ['adb', '-s', 'R58M80ABCDE']
WIFI = ['adb', '-s', '192.0.2.3:5555']
PATH = [(0, 0), (1, 0), (1, 1)]
LONG = [(2, 0), (3, 0), (4, 0), (4, 1), (4, 2), (5, 2), (5, 3), (4, 3), (4, 2), (3, 2), (3, 1), (2, 1), (2, 2), (1, 2)]


OK_STATS = dict(lines=30, pause_ms=30, gap_ms_min=31.0, gap_ms_median=33.0, gap_ms_p90=35.0, gap_ms_max=40.0,
                overhead_ms_median=3.0)


def snake(n):
    cells = [(x if y % 2 == 0 else 5 - x, y) for y in range(5) for x in range(6)]
    return (cells + cells[::-1][1:])[:n]


def no_profile_env():
    env = {k: v for k, v in os.environ.items() if k not in ('TOS_DRAG_PROFILE', 'TOS_DRAG_SCHEDULE', 'TOS_DRAG_OBSERVER')}
    return patch.dict(os.environ, env, clear=True)


def parse(chunks):
    """Replay the lines of the device schedule on the phone's clock: [(ms after DOWN, line)], sleep lines resolved."""
    now, out = 0.0, []
    for _, data in chunks:
        for line in data.decode().splitlines():
            if line.startswith('s'):
                now += float(line[1:]) * 1000
            elif line != 'c':
                out.append((round(now, 3), line))
    return out


def phone_run(writes, stall=None):
    """What the phone does with the written chunks. writes: [(host time s, bytes)]. stall = (start, end): a write that
    is made in that window arrives at its end (the link is in order, so it releases a burst). The phone's loop reads a
    line when it has one, and sleeps on s lines. Returns [(phone time s, line)] without c and s lines."""
    t, out = 0.0, []
    for at, data in writes:
        if stall and stall[0] <= at < stall[1]:
            at = stall[1]
        t = max(t, at)
        for line in data.decode().splitlines():
            if line.startswith('s'):
                t += float(line[1:])
            elif line != 'c':
                out.append((t, line))
    return out


def host_run(writes, stall=None):
    """The same for the host schedule: the packets are separate writes, the phone acts on each when it arrives."""
    out, last = [], 0.0
    for at, data in writes:
        if stall and stall[0] <= at < stall[1]:
            at = stall[1]
        last = max(last, at)
        for line in data.decode().splitlines():
            if line != 'c':
                out.append((last, line))
    return out


class Choice(unittest.TestCase):
    def test_default_by_transport(self):
        with no_profile_env():
            for serial in ('R58M80ABCDE', '7c2bb5d7', 'ABCDEF0123456789'):
                p = tp.choose(serial); self.assertEqual(p.name, 'fast-hold'); self.assertIn('USB', p.why)
            for serial in ('192.0.2.3:5555', '10.0.0.7:37123', 'phone.local:5555',
                           'adb-R58M80ABCDE-xYz1Ab._adb-tls-connect._tcp', 'adb-R58M80ABCDE-xYz1Ab._adb-tls-connect._tcp.'):
                p = tp.choose(serial); self.assertEqual(p.name, 'wifi-hold', serial); self.assertIn('Wi-Fi', p.why)
            for serial in (None, '', 'emulator-5554', 'a b', 'usb:thing/x'):
                p = tp.choose(serial); self.assertEqual(p.name, 'conservative', serial); self.assertIn('default', p.why)
            self.assertEqual(tp.selected().name, 'conservative')   # tools without a transport rule keep their default

    def test_explicit_profile_always_wins(self):
        for name in ('conservative', 'fast', 'fast-hold', 'wifi-hold', 'custom:5:10:2'):
            with patch.dict(os.environ, TOS_DRAG_PROFILE=name):
                for serial in ('R58M80ABCDE', '192.0.2.3:5555', None):
                    p = tp.choose(serial); self.assertEqual(p.name, name)
                    self.assertIn('explicit', p.why); self.assertIn(name, p.why)
        with patch.dict(os.environ, TOS_DRAG_PROFILE='nonsense'):
            with self.assertRaisesRegex(ValueError, 'wifi-hold'): tp.choose('192.0.2.3:5555')
        with patch.dict(os.environ, TOS_DRAG_PROFILE=''):   # set but empty is a mistake, not "unset"
            with self.assertRaises(ValueError): tp.choose('R58M80ABCDE')

    def test_tools_with_their_own_timing_keep_their_default(self):
        root = Path(__file__).parent
        for name in ('freeze_live.py', 'freeze_probe.py', 'spin_one.py'):
            self.assertNotIn('.choose(', (root / name).read_text(encoding='utf-8'), name)
        with no_profile_env():   # the freeze guard asks selected(): conservative on every transport
            self.assertEqual(freeze_live.touch_profile.selected().name, 'conservative')

    def test_turn_loop_takes_the_profile_of_the_transport(self):
        seen = []
        with no_profile_env(), patch.object(turn, 'run_turns', side_effect=lambda a, adb, out, profile, session: seen.append(profile)):
            for adb in (USB, WIFI):
                turn.run_loop(Mock(max_turns=1), adb, Path('.'))
            with patch.dict(os.environ, TOS_DRAG_PROFILE='conservative'):
                turn.run_loop(Mock(max_turns=1), WIFI, Path('.'))
            with patch.dict(os.environ, TOS_DRAG_SCHEDULE='x'), self.assertRaises(ValueError):
                turn.run_loop(Mock(max_turns=1), WIFI, Path('.'))
        self.assertEqual([p.name for p in seen], ['fast-hold', 'wifi-hold', 'conservative'])
        self.assertIn('USB', seen[0].why); self.assertIn('explicit', seen[2].why)

    def test_wifi_hold_is_between_fast_hold_and_conservative(self):
        w, f, c = tp.WIFI_HOLD, tp.FAST_HOLD, tp.CONSERVATIVE
        self.assertEqual((w.steps, w.pause_ms, w.dwell, w.end_hold, w.end_rest_ms), (6, 12, 2, 0, 200))
        self.assertTrue(f.steps * f.pause_ms < w.steps * w.pause_ms < c.steps * c.pause_ms)   # ms per cell: 32 < 72 < 150
        self.assertTrue(f.dwell <= w.dwell <= c.dwell)
        self.assertTrue(150 <= w.end_rest_ms <= 250)
        self.assertGreater(w.end_rest_ms, 8 * f.end_hold)   # fast-hold rests 6 x 8 ms = 48 ms
        self.assertEqual((f.end_rest_ms, c.end_rest_ms, tp.FAST.end_rest_ms), (0, 0, 0))   # the others did not change
        # M2: the fixed time before UP, for a route limit (work order 59 max_moves must subtract it)
        self.assertEqual((tp.end_ms(w), tp.end_ms(f), tp.end_ms(c), tp.end_ms(tp.FAST)), (200, 48, 0, 0))
        with self.assertRaises(ValueError): tp.Profile('x', 4, 8, 1, 0, 401)
        with self.assertRaises(ValueError): tp.Profile('x', 4, 8, 1, 0, -1)
        # the route: same cells and turns as the others, 6 points per cell, 2 at each turn, one final point
        pts = list(tp.points(PATH, w)); self.assertEqual(len(pts), 6 * 2 + 2 + 1)


class Schedules(unittest.TestCase):
    def test_timeline_host_and_rest(self):
        for profile in (tp.FAST, tp.FAST_HOLD, tp.CONSERVATIVE, tp.WIFI_HOLD):
            pts = list(tp.points(LONG, profile)); events = tp.timeline(pts, profile)
            self.assertEqual([e[1] for e in events], ['d'] + ['m'] * (len(pts) - 1) + ['u'])
            self.assertEqual([e[0] for e in events[:-1]], [n * profile.pause_ms for n in range(len(pts))])
            self.assertEqual(events[-1][0] - events[-2][0], profile.end_rest_ms)
            self.assertEqual([e[2:] for e in events[:-1]], pts)
        self.assertEqual(tp.packet('d', 90, 1330), b'd 0 90 1330 100\nc\n'); self.assertEqual(tp.packet('u'), b'u 0\nc\n')

    def test_device_schedule_lines(self):
        for profile in (tp.FAST_HOLD, tp.WIFI_HOLD, tp.CONSERVATIVE):
            pts = list(tp.points(LONG, profile)); events = tp.timeline(pts, profile)
            chunks, end_ms, sleeps = drag.device_chunks(pts, profile)
            self.assertEqual(end_ms, events[-1][0])
            lines = parse(chunks)
            self.assertEqual([(t, l.split()[0]) for t, l in lines], [(float(e[0]), e[1]) for e in events])
            for (t, line), (_, kind, x, y) in zip(lines, events):
                self.assertEqual(line, tp.packet(kind, x, y).decode().split('\n')[0])
            self.assertEqual(chunks[0][1].split(b'\n')[0], tp.packet('d', *pts[0]).split(b'\n')[0])   # DOWN is the first line
            self.assertEqual(sum(d.count(b'\ns') + d.startswith(b's') for _, d in chunks), sleeps)
            self.assertEqual(chunks[-1][1].count(b'u 0\n'), 1); self.assertEqual(b''.join(d for _, d in chunks).count(b'u 0\n'), 1)
            self.assertTrue(chunks[-1][1].endswith(b'u 0\nc\n'))
            for (due, data), (later, _) in zip(chunks, chunks[1:]):   # about CHUNK_MS each, ordered, small enough for the pipe
                self.assertLessEqual(later - due, drag.CHUNK_MS + profile.end_rest_ms + profile.pause_ms)
                self.assertLess(len(data), 1500)
            self.assertEqual([c[0] for c in chunks], sorted(c[0] for c in chunks))
        pts = list(tp.points(LONG, tp.WIFI_HOLD)); data = b''.join(d for _, d in drag.device_chunks(pts, tp.WIFI_HOLD)[0])
        self.assertIn(b's0.200\nu 0\nc\n', data)   # one rest on the last cell, then UP, all on the phone's clock
        self.assertNotIn(b'\n\n', data); self.assertTrue(all(len(line) < 40 for line in data.split(b'\n')))

    def test_mode_by_transport(self):
        with no_profile_env():
            self.assertEqual((drag.schedule_mode(USB), drag.schedule_mode(WIFI)), ('host', 'device'))
            self.assertEqual((drag.maatouch_command(USB), drag.maatouch_command(WIFI)), (drag.MAATOUCH, drag.PACER))
            for mode in ('host', 'device'):
                with patch.dict(os.environ, TOS_DRAG_SCHEDULE=mode):
                    self.assertEqual((drag.schedule_mode(USB), drag.schedule_mode(WIFI)), (mode, mode))
            with patch.dict(os.environ, TOS_DRAG_SCHEDULE='x'), self.assertRaises(ValueError): drag.schedule_mode(USB)
        self.assertTrue(drag.PACER.endswith(drag.MAATOUCH)); self.assertNotIn('"', drag.PACER)   # one level of quoting less

    def test_a_link_stall_collapses_the_host_schedule_not_the_device_schedule(self):
        """The mechanism, with numbers: a 150 ms stall (shorter than LEAD_S) while the drag runs."""
        profile = tp.FAST_HOLD; pts = list(tp.points(LONG, profile)); events = tp.timeline(pts, profile)
        stall = (0.300, 0.450)
        host = [(e[0] / 1000, tp.packet(e[1], e[2], e[3])) for e in events]   # one write per packet, on time
        chunks, end_ms, _ = drag.device_chunks(pts, profile)
        dev = [(max(0.0, due / 1000 - drag.LEAD_S), data) for due, data in chunks]
        got_host, got_dev = host_run(host, stall), phone_run(dev, stall)
        ideal = [e[0] / 1000 for e in events]
        gaps = lambda run: [b[0] - a[0] for a, b in zip(run, run[1:])]
        burst = [g for g in gaps(got_host) if g == 0]
        self.assertGreaterEqual(len(burst), 150 // profile.pause_ms - 1)   # about 18 packets land in one instant
        self.assertAlmostEqual(max(gaps(got_host)), 0.150, delta=0.01)         # then a gap of the whole stall
        self.assertEqual([round(t, 6) for t, _ in got_dev], [round(t, 6) for t in ideal])   # the phone's spacing is exact
        # the last MOVE and the rest before UP: a stall that holds back the last MOVE and the UP together
        last = events[-2][0] / 1000
        for profile, rest_kept in ((tp.FAST_HOLD, False), (tp.WIFI_HOLD, True)):
            pts = list(tp.points(LONG, profile)); events = tp.timeline(pts, profile); last = events[-2][0] / 1000
            stall = (last - 0.040, last + 0.140)   # a stall that ends 140 ms after the last MOVE was due
            host = [(e[0] / 1000, tp.packet(e[1], e[2], e[3])) for e in events]
            chunks, _, _ = drag.device_chunks(pts, profile)
            dev = [(max(0.0, due / 1000 - drag.LEAD_S), data) for due, data in chunks]
            h, d = host_run(host, stall), phone_run(dev, stall)
            rest_host = h[-1][0] - h[-2][0]; rest_dev = d[-1][0] - d[-2][0]
            self.assertAlmostEqual(rest_dev, profile.end_rest_ms / 1000, places=6)   # on the phone the rest is whole
            if rest_kept:   # wifi-hold: the 200 ms rest on the host still shows 200 ms, because UP waits after the MOVE
                self.assertGreaterEqual(rest_host, 0.0)
            else:           # fast-hold: UP follows the last MOVE after 0 ms; a stall removes even the 6 x 8 ms rest
                self.assertEqual(rest_host, 0.0)

    @unittest.skipUnless(which('bash'), 'needs bash')
    def test_pacer_loop_runs_for_real_and_keeps_spacing_after_a_burst(self):
        pause_ms, count = 25, 12
        data = b''.join(f's{pause_ms / 1000:.3f}\nm 0 {i} 2 100\nc\n'.encode() for i in range(count)) + b'u 0\nc\n'
        proc = subprocess.Popen([which('bash'), '--noprofile', '--norc', '-c', drag.PACER_LOOP], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, bufsize=0)
        seen = []
        def read():
            for line in iter(proc.stdout.readline, b''): seen.append((time.perf_counter(), line.decode().rstrip()))
        reader = Thread(target=read, daemon=True); reader.start()
        began = time.perf_counter()
        proc.stdin.write(data); proc.stdin.close()   # one burst: all lines arrive at once
        proc.wait(timeout=120); reader.join(30); proc.stdout.close()
        lines = [l for _, l in seen]
        self.assertEqual(lines[:2], ['m 0 0 2 100', 'c'])   # c lines pass through; s lines never reach the sink
        self.assertEqual([l for l in lines if l.startswith('m ')], [f'm 0 {i} 2 100' for i in range(count)])
        self.assertEqual(lines[-2:], ['u 0', 'c']); self.assertFalse([l for l in lines if l.startswith('s')])
        stamps = [t for t, l in seen if l.startswith('m ')]
        gaps = [b - a for a, b in zip(stamps, stamps[1:])]
        self.assertGreaterEqual(min(gaps), pause_ms / 1000 * 0.9)   # never collapsed, although they arrived together
        self.assertGreaterEqual(stamps[0] - began, pause_ms / 1000 * 0.9)

    def test_pacer_test_reports_overhead(self):
        stats = drag.pacer_stats([0, 14_000_000, 27_000_000, 41_000_000], 12)
        self.assertEqual((stats['lines'], stats['gap_ms_min'], stats['gap_ms_max'], stats['overhead_ms_median']), (4, 13.0, 14.0, 2.0))
        with self.assertRaises(ValueError): drag.pacer_stats([5], 12)

    @unittest.skipUnless(which('bash'), 'needs bash')
    def test_pacer_test_command_against_a_local_shell(self):
        """Not the shortest gap (the test above looks at each one): on a full machine one late stamp makes the next gap short, and this test was red in 10 of 23 runs there for no fault (issue #176)."""
        sink = 'while IFS= read -r l; do echo $l $(date +%s%N); done'
        shell = lambda text: [which('bash'), '--noprofile', '--norc', '-c', text]   # noqa: E731
        stamps, stats_of = [], drag.pacer_stats
        with patch.object(drag, 'pacer_stats', side_effect=lambda times, pause: stamps.extend(times) or stats_of(times, pause)):
            stats = drag.pacer_test(shell(drag.PACER_LOOP + ' | ' + sink), 20, 12)
        self.assertEqual(stats['lines'], 12); self.assertGreaterEqual(stats['gap_ms_median'], 18)
        self.assertGreaterEqual((stamps[-1] - stamps[0]) / 1e6, 11 * 18)
        # No clock finds a lost pause where a program start takes longer than the pause (the PC: 25 ms). So a `sleep` that only tells: each pause comes, with its length, before its line.
        told = subprocess.run(shell('sleep() { echo "slept $1"; }; ' + drag.PACER_LOOP), input=b's0.020\nm 0 0 0 100\n' * 12, stdout=subprocess.PIPE, timeout=120)
        self.assertEqual(told.stdout.decode().splitlines(), ['slept 0.020', 'm 0 0 0 100'] * 12)


class DeviceSend(unittest.TestCase):
    """send_once over a Wi-Fi serial with a fake clock and a recording stream."""
    def setUp(self):
        self.stack = ExitStack(); self.addCleanup(self.stack.close)
        self.run = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(no_profile_env())
        drag.CHECKED.clear(); self.addCleanup(drag.CHECKED.clear)
        self.selftest = self.stack.enter_context(patch.object(drag, 'pacer_test', return_value=OK_STATS))
        self.frame = np.zeros((1170, 540, 3), np.uint8)
        drag.board(self.frame)[:] = cv2.imread(str(turn.HERE / 'fixtures/turn-plain.png'))
        self.raw = cv2.cvtColor(self.frame, cv2.COLOR_BGR2RGB).tobytes()
        real = special_cells.PreTouch
        self.stack.enter_context(patch.object(special_cells, 'PreTouch',
                                              lambda path, **kw: real(path, **kw, inspector=lambda frame, timeout=10: None)))

    def png(self):   # the native capture of the same board
        return cv2.resize(self.frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)

    def drag(self, adb, profile=None, path=PATH, session=False, fail_at=None):
        clock = Clock(); writes = []; events = []
        stream = Mock(returncode=0)
        def write(data):
            writes.append((clock.now, bytes(data)))
            if fail_at is not None and len(writes) == fail_at: raise BrokenPipeError('lost stream')
            return len(data)
        stream.stdin.write.side_effect = write
        @contextmanager
        def touch(*args): events.append(args); yield stream
        a = drag.Attempt()
        with ExitStack() as st:
            m = lambda obj, name, *new, **kw: st.enter_context(patch.object(obj, name, *new, **kw))
            m(drag, 'time', clock); m(drag, 'device_ready'); m(drag, 'capture_ready')
            m(drag, 'capture_raw', return_value=self.raw); m(drag, 'maatouch_stream', touch)
            m(drag, 'observe_board', side_effect=lambda a_, b, c, attempt, *_, **kw: setattr(attempt, 'confirmed', True))
            m(drag, 'capture_png', side_effect=lambda *_: (clock.sleep(4.0), self.png())[1])
            m(drag, 'native_board_digest', return_value=b'0' * 64)
            logs = []
            try:
                gate = self.run / f'gate{len(list(self.run.iterdir()))}.raw'   # one new file per call
                drag.send_once(adb, path, drag.board(self.frame), gate, a, log=logs.append, profile=profile)
                error = None
            except Exception as e:   # the stream fault is the subject of one test
                error = e
        return a, writes, logs, clock, error

    def test_usb_default_is_the_host_schedule_with_fast_hold(self):
        a, writes, logs, clock, error = self.drag(USB)
        self.assertIsNone(error); self.assertEqual((a.schedule, a.exit_code()), ('host', 0))
        self.assertEqual(writes[0][1], b'd 0 90 1330 100\nc\n'); self.assertEqual(writes[-1][1], b'u 0\nc\n')
        self.assertTrue(all(len(w[1]) < 30 for w in writes))                 # one packet per write
        audit = next(l for l in logs if 'profile=' in l)
        self.assertIn('profile=fast-hold', audit); self.assertIn('USB serial R58M80ABCDE', audit)
        self.assertIn('schedule=host', audit)

    def test_wifi_default_is_wifi_hold_on_the_device_schedule(self):
        a, writes, logs, clock, error = self.drag(WIFI, path=LONG)
        self.assertIsNone(error); self.assertEqual((a.schedule, a.exit_code(), a.release_scheduled), ('device', 0, True))
        audit = next(l for l in logs if 'profile=' in l)
        self.assertIn('profile=wifi-hold', audit); self.assertIn('Wi-Fi serial 192.0.2.3:5555', audit)
        self.assertIn('schedule=device', audit)
        data = b''.join(w[1] for w in writes)
        self.assertTrue(data.startswith(b'd 0 ')); self.assertEqual(data.count(b'u 0\nc\n'), 1)   # one UP, not two
        self.assertTrue(data.endswith(b's0.200\nu 0\nc\n'))
        pts = list(tp.points(LONG, tp.WIFI_HOLD)); chunks, end_ms, _ = drag.device_chunks(pts, tp.WIFI_HOLD)
        self.assertEqual(data, b''.join(d for _, d in chunks))
        # the host stays ahead of the phone by at most LEAD_S, and never lets the phone run dry
        down_at = writes[0][0]
        for (due, _), (at, _) in zip(chunks, writes):
            self.assertLessEqual(at - down_at, max(0.0, due / 1000 - drag.LEAD_S) + 1e-9)
        later = [(at - down_at, due / 1000) for (due, _), (at, _) in zip(chunks, writes) if due / 1000 > drag.LEAD_S]
        self.assertTrue(later); self.assertTrue(all(abs(at - (due - drag.LEAD_S)) < 1e-6 for at, due in later))
        self.assertGreaterEqual(clock.now - down_at, end_ms / 1000)   # the host waited for the phone's UP before it went on

    def test_explicit_profile_and_schedule_override(self):
        with patch.dict(os.environ, TOS_DRAG_PROFILE='fast', TOS_DRAG_SCHEDULE='host'):
            a, writes, logs, _, error = self.drag(WIFI)
        self.assertIsNone(error); self.assertEqual(a.schedule, 'host'); self.assertEqual(writes[-1][1], b'u 0\nc\n')
        self.assertIn('profile=fast', next(l for l in logs if 'profile=' in l)); self.assertIn('explicit', logs[-1] + ''.join(logs))
        with patch.dict(os.environ, TOS_DRAG_SCHEDULE='device'):
            a, writes, logs, _, error = self.drag(USB, tp.CONSERVATIVE)
        self.assertEqual(a.schedule, 'device'); self.assertIn('given by the caller', ''.join(logs))

    def test_host_schedule_rests_before_up(self):
        with patch.dict(os.environ, TOS_DRAG_SCHEDULE='host'):
            a, writes, logs, clock, error = self.drag(WIFI, tp.WIFI_HOLD)
        self.assertIsNone(error)
        up, last = writes[-1], writes[-2]
        self.assertEqual(up[1], b'u 0\nc\n'); self.assertAlmostEqual(up[0] - last[0], 0.200, places=6)
        self.assertEqual(len(writes), 1 + len(list(tp.points(PATH, tp.WIFI_HOLD))) - 1 + 1)

    def test_a_write_fault_in_device_mode_still_releases_once(self):
        a, writes, logs, clock, error = self.drag(WIFI, path=LONG, fail_at=3)
        self.assertIsInstance(error, BrokenPipeError); self.assertEqual(a.exit_code(), 3); self.assertFalse(a.release_scheduled)
        self.assertEqual(writes[-1][1], b'u 0\nc\n')   # one release attempt after the fault
        self.assertEqual(b''.join(w[1] for w in writes).count(b'u 0\nc\n'), 1)

    def test_warning_before_a_chunk_stops_the_schedule(self):
        stream_check = Mock(side_effect=[None, None, drag.GuardRefusal('MaaTouch warning')])
        clock = Clock(); writes = []; stream = Mock(returncode=0)
        stream.stdin.write.side_effect = lambda d: (writes.append(bytes(d)), len(d))[1]
        stream.check_status = stream_check
        @contextmanager
        def touch(*args): yield stream
        a = drag.Attempt()
        with patch.object(drag, 'time', clock), patch.object(drag, 'device_ready'), patch.object(drag, 'capture_ready'), \
             patch.object(drag, 'capture_raw', return_value=self.raw), patch.object(drag, 'maatouch_stream', touch), \
             patch.object(drag, 'observe_board'), patch.object(drag, 'capture_png', side_effect=lambda *_: self.png()), \
             patch.object(drag, 'native_board_digest'), self.assertRaises(drag.GuardRefusal):
            drag.send_once(WIFI, LONG, drag.board(self.frame), self.run / 'gate.raw', a, log=lambda *_: None)
        self.assertEqual(a.exit_code(), 3)
        self.assertEqual(b''.join(writes).count(b'u 0\nc\n'), 1)   # the release after the warning
        self.assertLess(len(writes), 8)   # no more chunks were written


class WifiObservation(unittest.TestCase):
    """Work order 58, item 4: a capture that starts inside the window may finish after it."""
    TRANSFER = 5.0

    def setUp(self):
        rng = np.random.default_rng(58)
        self.gate = rng.integers(0, 256, (2340, 1080, 3), dtype=np.uint8)
        self.final = self.gate.copy()
        x0, y0 = drag.BOARD_LEFT + 2 * drag.CELL, drag.BOARD_TOP + 1 * drag.CELL
        self.final[y0:y0 + drag.CELL, x0:x0 + drag.CELL] = rng.integers(0, 256, (drag.CELL, drag.CELL, 3), dtype=np.uint8)
        self.digest = {k: drag.png_board_digest(v) for k, v in (('gate', self.gate), ('final', self.final))}
        self.before = drag.board(drag.fast_png(self.gate))
        self.moving = []
        for n in range(40):   # an animation: another board every 0.2 s, never equal to the gate or the final board
            frame = self.gate.copy(); y = drag.BOARD_TOP + 3 * drag.CELL
            frame[y:y + 20, drag.BOARD_LEFT:drag.BOARD_LEFT + 20 + n] = 7 * n % 255
            self.moving.append(frame)

    def run_case(self, *, settles, capture_s, transfer=None, window=8.0, final_after=None, hard=None, mode='animate'):
        """Board: mode animate: it animates until settles; mode late: it stays the gate board until settles. Then it shows
        the final board. Native probes take 0.05 s, a PNG transfer `transfer` seconds.
        Returns (attempt, clock, times the transfers started, error)."""
        transfer = self.TRANSFER if transfer is None else transfer
        clock = Clock(); clock.sleep(0.5)
        def board_at(t):
            if t < settles: return self.moving[int(t / 0.2) % len(self.moving)] if mode == 'animate' else self.gate
            return self.final if final_after is None or t < final_after else self.moving[0]
        starts = []
        def probe(adb, deadline):
            clock.sleep(0.05); return drag.png_board_digest(board_at(clock.now))
        def shot(adb, deadline):
            starts.append(clock.now); frame = board_at(clock.now)
            if deadline - clock.now < transfer:   # the capture cannot finish inside what it was given
                clock.sleep(max(0.0, deadline - clock.now)); raise subprocess.TimeoutExpired('screencap', deadline)
            clock.sleep(transfer); return frame
        a = drag.Attempt(down=True); a.capture_s = capture_s; a.hard_deadline = hard
        error = None
        with patch.object(drag, 'time', clock), patch.object(drag, 'ThreadPoolExecutor', clock.png_worker), \
             patch.object(drag, 'capture_ready', side_effect=lambda *_: clock.sleep(.05)), \
             patch.object(drag, 'native_board_digest', side_effect=probe), \
             patch.object(drag, 'capture_png', side_effect=lambda adb, deadline: shot(adb, deadline)):
            try:
                drag.observe_board(WIFI, self.before, (), a, window, png_before=self.before, native_before=self.digest['gate'])
            except (drag.ObservationExpired, subprocess.TimeoutExpired) as e:
                error = e
        return a, clock, starts, error

    def test_final_transfer_that_starts_inside_the_window_and_ends_after_it_confirms(self):
        # the board stops at 5.5 s; the transfer of the final board then starts at about 5.8 s and takes 5 s: ready at 10.8 s
        for mode in ('animate', 'late'):
            a, clock, starts, error = self.run_case(settles=5.5, capture_s=4.8, mode=mode)
            self.assertIsNone(error, mode); self.assertEqual(a.exit_code(), 0); self.assertTrue(a.confirmed)
            self.assertGreater(clock.now, 8.0)                    # confirmed after the 8 s window, on positive evidence
            self.assertTrue(all(s < 8.0 for s in starts))         # every transfer started inside the window
            self.assertGreaterEqual(a.stable_s, drag.STABLE_SECONDS); self.assertTrue(a.saw_change)
            self.assertGreaterEqual(a.window_end, clock.now - 0.5)   # the logged window end covers what was waited for

    def test_without_a_measured_capture_the_old_window_applies(self):
        a, clock, starts, error = self.run_case(settles=5.5, capture_s=None, mode='late')   # the first transfer starts late
        self.assertIsInstance(error, (drag.ObservationExpired, subprocess.TimeoutExpired)); self.assertEqual(a.exit_code(), 3)
        self.assertFalse(a.confirmed); self.assertLessEqual(clock.now, 8.0 + 1e-6)

    def test_transfers_of_the_observation_itself_teach_the_grace(self):
        # no capture before the drag, but the first transfers (of boards that are gone by then) took 5 s: the next one gets grace
        a, clock, starts, error = self.run_case(settles=5.5, capture_s=None, mode='animate')
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0); self.assertGreater(clock.now, 8.0)
        self.assertAlmostEqual(a.capture_s, self.TRANSFER, delta=0.4)

    def test_a_transfer_that_takes_longer_than_its_grace_is_a_real_unknown(self):
        a, clock, starts, error = self.run_case(settles=5.5, capture_s=1.0, transfer=9.0, mode='late')   # grace 2.5 s
        self.assertIsNotNone(error); self.assertEqual(a.exit_code(), 3); self.assertFalse(a.confirmed)
        self.assertLess(clock.now, 8.0 + 1.5 * 1.0 + 1.0)   # it waited for the grace and not longer

    def test_no_transfer_starts_after_the_window(self):
        for mode in ('animate', 'late'):
            a, clock, starts, error = self.run_case(settles=9.0, capture_s=4.8, mode=mode)   # nothing settled in the window
            self.assertIsNotNone(error, mode); self.assertEqual(a.exit_code(), 3)
            self.assertTrue(all(s < 8.0 for s in starts)); self.assertLess(clock.now, 8.0 + 1.0)

    def test_the_board_that_changes_again_while_the_late_transfer_runs_is_not_confirmed(self):
        a, clock, starts, error = self.run_case(settles=5.5, capture_s=4.8, mode='late')
        self.assertEqual(a.exit_code(), 0)
        a, clock, starts, error = self.run_case(settles=5.5, capture_s=4.8, final_after=8.5, mode='late')   # moves again at 8.5 s
        self.assertEqual(a.exit_code(), 3); self.assertFalse(a.confirmed); self.assertLess(clock.now, 9.5)

    def test_hard_limit_caps_the_grace(self):
        a, clock, starts, error = self.run_case(settles=5.5, capture_s=4.8, hard=9.0, mode='late')
        self.assertEqual(a.exit_code(), 3); self.assertLessEqual(clock.now, 9.0 + 0.2)   # one probe step after the cap

    def test_send_once_measures_the_capture_it_waits_for(self):
        clock = Clock(); seen = {}
        def png(adb, deadline):
            clock.sleep(4.2); return self.gate
        a = drag.Attempt()
        with ExitStack() as st, no_profile_env():
            m = lambda obj, name, *new, **kw: st.enter_context(patch.object(obj, name, *new, **kw))
            m(drag, 'time', clock); m(drag, 'device_ready'); m(drag, 'capture_ready'); m(drag, 'capture_png', side_effect=png)
            m(drag, 'native_board_digest', return_value=b'0' * 64)
            m(drag, 'capture_raw', side_effect=RuntimeError('stop after the PNG'))
            m(drag, 'maatouch_stream', side_effect=lambda *_: contextmanager(lambda: (yield Mock()))())
            with self.assertRaises(RuntimeError):
                drag.send_once(WIFI, PATH, self.before, Path(tempfile.gettempdir()) / 'never.raw', a, log=lambda *_: None)
        self.assertAlmostEqual(a.capture_s, 4.2); self.assertFalse(a.down)
        self.assertAlmostEqual(drag.capture_grace(a), 1.5 * 4.2 + 1.0); self.assertEqual(drag.capture_grace(drag.Attempt()), 0.0)


if __name__ == '__main__':
    unittest.main()
