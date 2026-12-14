"""Work order 88: after-release taps on the team portraits, in the same touch stream as the drag. Offline, fake clock, no ADB, no touch.

The fake phone here is the recording stream of test_drag_transport.py (every write with the fake clock). The taps must stand in the
stream AFTER the drag's UP, with the delay, hold and gaps that were asked for, and never when the drag was refused or faulted.
NOT phone-proven: the first live use is on a free custom stage or the emulator.
"""
from contextlib import ExitStack, contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import drag
import layout
import special_cells
import taps as tp_taps
import touch_profile as tp
import turn
from test_drag_transport import OK_STATS, PATH, LONG, USB, WIFI, no_profile_env, parse, phone_run
from test_guards import Clock

SOLVE = '[TOS] SOLVE ms=1 engine=T start=0,0 moves=2 first=%d firstAttr=0 firstRunes=3 combos=3 chains=0 weight=1\n'
PLAN = '[TOS] PATH=0,0 1,0 1,1\n[TOS] DRY_RUN=1\n'


def portrait_row(frame, seed=5):
    """Paint something that looks like portrait art (noise) into the portrait row of a 540x1170 frame."""
    rng = np.random.default_rng(seed)
    frame[505:595, :] = rng.integers(40, 255, (90, 540, 3), dtype=np.uint8)
    return frame


class Options(unittest.TestCase):
    def test_slots_become_portrait_points_from_the_layout(self):
        rest, spec = tp_taps.take_options(['RUN', 'REF', 'PLAN', '--launch-slots', '1,2,6'])
        self.assertEqual(rest, ['RUN', 'REF', 'PLAN'])
        lay = layout.load()
        self.assertEqual(spec.points, (lay.portrait_center(1), lay.portrait_center(2), lay.portrait_center(6)))
        self.assertEqual(spec.points, ((90, 1090), (270, 1090), (990, 1090)))
        self.assertEqual((spec.delay_ms, spec.gap_ms, spec.hold_ms, spec.min_groups, spec.mode), (100, 40, 60, 2, 'sequence'))
        self.assertEqual(spec.slots, (1, 2, 6))
        self.assertEqual(tp_taps.take_options(['RUN'])[1], None)

    def test_path_arguments_pass_through(self):   # drag.main gets Path objects from the tests (a TypeError of the first version)
        rest, spec = tp_taps.take_options([Path('run'), Path('ref.png'), Path('plan.txt')])
        self.assertEqual((rest, spec), ([Path('run'), Path('ref.png'), Path('plan.txt')], None))

    def test_explicit_points_and_timing(self):
        rest, spec = tp_taps.take_options(['--after-release-taps', '90,1099 270,1050', '--tap-delay-ms=200', '--tap-gap-ms', '120', '--launch-min-groups', '3'])
        self.assertEqual((spec.points, spec.delay_ms, spec.gap_ms, spec.min_groups), (((90, 1099), (270, 1050)), 200, 120, 3))
        self.assertEqual(rest, [])

    def test_points_outside_a_portrait_are_refused(self):
        for bad in ('90,1300', '540,2000', '90,900', '180,1099', '1075,1099', '90,1239', '0,0'):
            with self.assertRaisesRegex(tp_taps.TapError, 'not inside a portrait box'):
                tp_taps.take_options(['--after-release-taps', bad])
        with self.assertRaisesRegex(tp_taps.TapError, 'Use 1 to 6 taps'):
            tp_taps.take_options(['--after-release-taps', ' '.join(['90,1099'] * 7)])
        tp_taps.take_options(['--after-release-taps', ' '.join(['90,1099'] * 6)])   # six is the most

    def test_bad_values_are_refused(self):
        for args in (['--launch-slots', '7'], ['--launch-slots', '1,1'], ['--launch-slots', '0'], ['--launch-slots', '1,2', '--after-release-taps', '90,1099'],
                     ['--launch-slots', '1', '--tap-delay-ms', '-5'], ['--launch-slots', '1', '--tap-gap-ms', '5'], ['--launch-slots', '1', '--tap-hold-ms', '5'],
                     ['--tap-delay-ms', '100'], ['--launch-slots'], ['--launch-slots', '1', '--launch-slots', '2'], ['--launch-slots', '1', '--launch-min-groups', '0']):
            with self.assertRaises(tp_taps.TapError, msg=args):
                tp_taps.take_options(args)

    def test_events_have_the_asked_delay_hold_and_gap(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6'])   # the defaults: 100 ms after the UP, hold 60, gap 40
        ev = tp_taps.events(spec)
        self.assertEqual([(t, k) for t, k, _ in ev], [(100, 'd'), (160, 'u'), (200, 'd'), (260, 'u'), (300, 'd'), (360, 'u')])
        self.assertEqual([pts[0] for _, k, pts in ev if k == 'd'], [(90, 1090), (270, 1090), (990, 1090)])
        self.assertEqual(tp_taps.end_ms(spec), 360)
        _, slow = tp_taps.take_options(['--launch-slots', '1,2,6', '--tap-delay-ms', '150', '--tap-gap-ms', '150'])
        self.assertEqual([(t, k) for t, k, _ in tp_taps.events(slow)], [(150, 'd'), (210, 'u'), (360, 'd'), (420, 'u'), (570, 'd'), (630, 'u')])

    def test_the_plan_must_state_enough_groups(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1'])
        self.assertEqual(tp_taps.check_plan(SOLVE % 2 + PLAN, spec), 2)
        with self.assertRaisesRegex(tp_taps.TapError, 'has 1 group'):
            tp_taps.check_plan(SOLVE % 1 + PLAN, spec)
        with self.assertRaisesRegex(tp_taps.TapError, 'does not state'):
            tp_taps.check_plan(PLAN, spec)
        with self.assertRaisesRegex(tp_taps.TapError, 'does not state'):
            tp_taps.check_plan(SOLVE % 3 + SOLVE % 3 + PLAN, spec)   # two SOLVE lines: not one plan
        _, one = tp_taps.take_options(['--launch-slots', '1', '--launch-min-groups', '1'])
        self.assertEqual(tp_taps.check_plan(SOLVE % 1 + PLAN, one), 1)


class PortraitCheck(unittest.TestCase):
    def test_art_passes_dark_and_dim_screens_do_not(self):
        points = ((90, 1099), (990, 1099))
        art = portrait_row(np.zeros((1170, 540, 3), np.uint8))
        self.assertEqual(len(tp_taps.portrait_check(art, points)), 2)
        with self.assertRaisesRegex(tp_taps.TapError, 'no portrait'):
            tp_taps.portrait_check(np.zeros((1170, 540, 3), np.uint8), points)
        dim = (art * 0.15).astype(np.uint8)   # a dialog dims the row
        with self.assertRaisesRegex(tp_taps.TapError, 'no portrait'):
            tp_taps.portrait_check(dim, points)
        flat = np.full((1170, 540, 3), 120, np.uint8)
        with self.assertRaisesRegex(tp_taps.TapError, 'no portrait'):
            tp_taps.portrait_check(flat, points)

    def test_recorded_emulator_frame(self):
        shots = Path(os.environ.get('TOS_SHOTS', r'C:\Projects\autospinner\phone\screenshots'))
        a0, a1 = shots / 'emulator/heart/a0.png', shots / 'emulator/heart/a1.png'
        if not a0.is_file() or not a1.is_file():
            self.skipTest('the recorded emulator frames are local data and are not here')
        small = lambda f: cv2.resize(cv2.imread(str(f)), (540, 1170), interpolation=cv2.INTER_AREA)
        slots = tuple(layout.load().portrait_center(s) for s in range(1, 7))
        self.assertEqual(len(tp_taps.portrait_check(small(a0), slots)), 6)   # the battle screen: six portraits
        with self.assertRaises(tp_taps.TapError):
            tp_taps.portrait_check(small(a1), slots)                        # a dark frame of the same run


class Schedule(unittest.TestCase):
    def test_taps_follow_the_up_on_the_phones_clock(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6'])
        pts = list(tp.points(LONG, tp.WIFI_HOLD))
        plain = drag.device_plan(pts, tp.WIFI_HOLD)
        plan = drag.device_plan(pts, tp.WIFI_HOLD, spec)
        self.assertEqual((plain.end_ms, plain.up_ms), (plan.up_ms, plan.up_ms))
        self.assertEqual(b''.join(d for _, d in plan.chunks)[:len(b''.join(d for _, d in plain.chunks))], b''.join(d for _, d in plain.chunks),
                         'the drag part is the schedule without taps, byte for byte')
        lines = parse(plan.chunks)
        ups = [t for t, l in lines if l == 'u 0']
        self.assertEqual(len(ups), 4)   # the drag's UP and three tap UPs
        self.assertEqual(ups[0], plan.up_ms)
        tail = lines[[i for i, (_, l) in enumerate(lines) if l == 'u 0'][0] + 1:]
        self.assertEqual([(round(t - plan.up_ms), l) for t, l in tail],
                         [(100, 'd 0 90 1090 100'), (160, 'u 0'), (200, 'd 0 270 1090 100'), (260, 'u 0'), (300, 'd 0 990 1090 100'), (360, 'u 0')])
        self.assertEqual(plan.end_ms, plan.up_ms + 360)
        self.assertEqual(sum(1 for _, l in lines if l.startswith('d ')), 1 + 3)

    def test_without_taps_nothing_changes(self):
        pts = list(tp.points(LONG, tp.WIFI_HOLD))
        plan = drag.device_plan(pts, tp.WIFI_HOLD)
        self.assertEqual((plan.chunks, plan.end_ms, plan.sleeps), drag.device_chunks(pts, tp.WIFI_HOLD))
        self.assertEqual((plan.up_ms, plan.up_chunk), (plan.end_ms, len(plan.chunks) - 1))


class TapSend(unittest.TestCase):
    """send_once with a fake clock and a recording stream (the rig of test_drag_transport.DeviceSend), a portrait row in the gate frame."""
    def setUp(self):
        self.stack = ExitStack(); self.addCleanup(self.stack.close)
        self.run = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(no_profile_env())
        drag.CHECKED.clear(); self.addCleanup(drag.CHECKED.clear)
        self.stack.enter_context(patch.object(drag, 'pacer_test', return_value=OK_STATS))
        self.frame = np.zeros((1170, 540, 3), np.uint8)
        drag.board(self.frame)[:] = cv2.imread(str(turn.HERE / 'fixtures/turn-plain.png'))
        portrait_row(self.frame)
        real = special_cells.PreTouch
        self.stack.enter_context(patch.object(special_cells, 'PreTouch', lambda path, **kw: real(path, **kw, inspector=lambda frame, timeout=10: None)))
        _, self.spec = tp_taps.take_options(['--launch-slots', '1,2,6'])

    def drag(self, adb, spec, path=PATH, profile=None, fail_at=None, frame=None, reference=None):
        frame = self.frame if frame is None else frame
        raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
        clock = Clock(); writes = []
        stream = Mock(returncode=0)
        def write(data):
            writes.append((clock.now, bytes(data)))
            if fail_at is not None and len(writes) == fail_at: raise BrokenPipeError('lost stream')
            return len(data)
        stream.stdin.write.side_effect = write
        @contextmanager
        def touch(*args): yield stream
        a = drag.Attempt()
        with ExitStack() as st:
            m = lambda obj, name, *new, **kw: st.enter_context(patch.object(obj, name, *new, **kw))
            m(drag, 'time', clock); m(drag, 'device_ready'); m(drag, 'capture_ready')
            m(drag, 'capture_raw', return_value=raw); m(drag, 'maatouch_stream', touch)
            m(drag, 'observe_board', side_effect=lambda a_, b, c, attempt, *_, **kw: setattr(attempt, 'confirmed', True))
            m(drag, 'capture_png', side_effect=lambda *_: (clock.sleep(1.0), cv2.resize(frame, (1080, 2340)))[1])
            m(drag, 'native_board_digest', return_value=b'0' * 64)
            logs = []
            try:
                gate = self.run / f'gate{len(list(self.run.iterdir()))}.raw'
                drag.send_once(adb, path, drag.board(self.frame) if reference is None else reference, gate, a, log=logs.append, profile=profile, taps=spec)
                error = None
            except Exception as e:
                error = e
        return a, writes, logs, clock, error

    def test_device_schedule_one_stream_taps_after_the_up(self):
        a, writes, logs, clock, error = self.drag(WIFI, self.spec, path=LONG)
        self.assertIsNone(error); self.assertEqual((a.schedule, a.exit_code(), a.release_scheduled), ('device', 0, True))
        data = b''.join(w[1] for w in writes)
        pts = list(tp.points(LONG, tp.WIFI_HOLD)); plan = drag.device_plan(pts, tp.WIFI_HOLD, self.spec)
        self.assertEqual(data, b''.join(d for _, d in plan.chunks))   # the stream is exactly the planned schedule: one session, taps after the UP
        self.assertEqual(data.count(b'd 0 '), 4); self.assertEqual(data.count(b'u 0\nc\n'), 4)
        first_tap = data.index(b'd 0 90 1090 100')
        self.assertLess(data.index(b'u 0\nc\n'), first_tap, 'never before the release packet')
        up_index = data.index(b'u 0\nc\n')
        self.assertNotIn(b'd 0', data[up_index:data.index(b'd 0 90 1090')])
        # the phone's own clock: the gaps and the hold of the plan
        ran = phone_run([(at, d) for at, d in writes])
        times = [(t, l) for t, l in ran]
        up_t = next(t for t, l in times if l == 'u 0')
        rel = [(round((t - up_t) * 1000), l) for t, l in times if t > up_t]
        self.assertEqual(rel, [(100, 'd 0 90 1090 100'), (160, 'u 0'), (200, 'd 0 270 1090 100'), (260, 'u 0'), (300, 'd 0 990 1090 100'), (360, 'u 0')])
        audit = next(l for l in logs if 'profile=' in l)
        self.assertIn('taps=3/3 slots=[1, 2, 6]', audit); self.assertIn('mode=sequence delay_ms=100 gap_ms=40 hold_ms=60', audit)
        self.assertIn('(after the UP, same stream)', audit)
        self.assertIsNotNone(a.up_at)
        self.assertGreaterEqual(clock.now - writes[0][0], plan.end_ms / 1000)   # the stream stays open until the phone ran the last tap

    def test_host_schedule_taps_after_the_up_with_the_asked_gaps(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsNone(error); self.assertEqual((a.schedule, a.exit_code(), a.release_scheduled), ('host', 0, True))
        packets = [d for _, d in writes]
        UP = b'u 0\nc\n'
        self.assertEqual(packets.count(UP), 4)   # the drag's UP once, and one UP per tap: no second drag UP
        up_i = packets.index(UP)
        self.assertTrue(all(p.startswith(b'm 0') or p.startswith(b'd 0') for p in packets[:up_i]), 'only the move before the UP')
        tail = writes[up_i:]
        self.assertEqual([d for _, d in tail], [UP, b'd 0 90 1090 100\nc\n', UP, b'd 0 270 1090 100\nc\n', UP, b'd 0 990 1090 100\nc\n', UP])
        gaps = [round((tail[i + 1][0] - tail[i][0]) * 1000) for i in range(len(tail) - 1)]
        self.assertEqual(gaps, [100, 60, 40, 60, 40, 60])
        self.assertIn('taps=3/3', next(l for l in logs if 'profile=' in l))
        self.assertLess(a.down_to_up_ms, (tail[-1][0] - writes[0][0]) * 1000)   # the move time of the drag does not include the taps

    def test_without_taps_the_stream_is_the_old_one(self):
        a, writes, logs, clock, error = self.drag(USB, None)
        self.assertIsNone(error); self.assertEqual(writes[-1][1], b'u 0\nc\n'); self.assertEqual([d for _, d in writes].count(b'u 0\nc\n'), 1)
        self.assertNotIn('taps=', next(l for l in logs if 'profile=' in l))

    def test_a_refused_drag_sends_no_tap_and_no_touch(self):
        other = np.full_like(drag.board(self.frame), 90)   # the gate board differs from the reference
        for adb in (USB, WIFI):
            a, writes, logs, clock, error = self.drag(adb, self.spec, reference=other)
            self.assertIsInstance(error, drag.GuardRefusal); self.assertEqual(writes, []); self.assertFalse(a.down)

    def test_no_portrait_under_a_tap_point_refuses_before_touch(self):
        frame = self.frame.copy(); frame[490:600, :] = 0
        for adb in (USB, WIFI):
            a, writes, logs, clock, error = self.drag(adb, self.spec, frame=frame)
            self.assertIsInstance(error, drag.GuardRefusal); self.assertRegex(str(error), 'no portrait'); self.assertEqual(writes, []); self.assertFalse(a.down)

    def test_a_fault_before_the_up_releases_once_and_sends_no_tap(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec, path=LONG, fail_at=5)
        self.assertIsNotNone(error)
        data = b''.join(w[1] for w in writes)
        self.assertNotIn(b'1090', data); self.assertEqual(data.count(b'u 0\nc\n'), 1)   # one release, no tap at all
        a, writes, logs, clock, error = self.drag(WIFI, self.spec, path=LONG, fail_at=1)
        self.assertNotIn(b'1090', b''.join(w[1] for w in writes))

    def test_a_fault_in_a_tap_releases_the_tap_once(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        n_up = [d for _, d in writes].index(b'u 0\nc\n') + 1   # 1-based position of the drag's UP
        a, writes, logs, clock, error = self.drag(USB, self.spec, fail_at=n_up + 3)   # the DOWN of the second tap fails
        self.assertIsNotNone(error)
        packets = [d for _, d in writes]
        self.assertEqual(packets.count(b'u 0\nc\n'), 3)   # the drag's UP, the first tap's UP, one release for the DOWN that failed
        self.assertEqual(packets[-1], b'u 0\nc\n')
        self.assertNotIn(b'd 0 990 1090 100\nc\n', packets)

    def test_the_device_drag_limit_counts_the_drag_not_the_taps(self):
        _, long_taps = tp_taps.take_options(['--launch-slots', '1,2,3,4,5,6', '--tap-delay-ms', '3000', '--tap-gap-ms', '2000'])
        a, writes, logs, clock, error = self.drag(WIFI, long_taps)
        self.assertIsNone(error)   # 3 s + 6 taps: the taps take longer than 5 s in all, the move itself is short


class Together(unittest.TestCase):
    """--tap-mode together: one contact per portrait, every DOWN in one commit, every UP in one commit; and the layout facts."""
    def test_options_and_events(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6', '--tap-mode', 'together'])
        self.assertEqual(spec.mode, 'together')
        self.assertEqual([(t, k, len(p)) for t, k, p in tp_taps.events(spec)], [(100, 'd', 3), (160, 'u', 3)])
        pk = tp_taps.packets(spec)
        self.assertEqual(pk[0][1], b'd 0 90 1090 100\nd 1 270 1090 100\nd 2 990 1090 100\nc\n')
        self.assertEqual(pk[1][1], b'u 0\nu 1\nu 2\nc\n')
        self.assertEqual(tp_taps.release_packet(spec), b'u 0\nu 1\nu 2\nc\n')
        self.assertEqual(tp_taps.end_ms(spec), 160)
        _, seq = tp_taps.take_options(['--launch-slots', '1,2'])
        self.assertEqual(tp_taps.release_packet(seq), b'u 0\nc\n')
        with self.assertRaises(tp_taps.TapError):
            tp_taps.take_options(['--launch-slots', '1', '--tap-mode', 'both'])

    def test_device_schedule_has_one_commit_for_all_downs_and_one_for_all_ups(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6', '--tap-mode', 'together'])
        plan = drag.device_plan(list(tp.points(LONG, tp.WIFI_HOLD)), tp.WIFI_HOLD, spec)
        data = b''.join(d for _, d in plan.chunks)
        self.assertTrue(data.endswith(b's0.100\nd 0 90 1090 100\nd 1 270 1090 100\nd 2 990 1090 100\nc\ns0.060\nu 0\nu 1\nu 2\nc\n'))
        self.assertEqual(data.count(b'c\n'), data.count(b'\nc\n') + (1 if data.startswith(b'c\n') else 0))
        self.assertEqual(plan.end_ms, plan.up_ms + 160)

    def test_layout_portrait_row_is_the_commanders_row_in_both_layouts(self):
        lay = layout.load()
        self.assertEqual([lay.portrait_center(s) for s in range(1, 7)], [(x, 1090) for x in (90, 270, 450, 630, 810, 990)])
        for version in ('2026.700', '2026.701'):
            self.assertEqual(layout.Layout(version).portraits(), lay.portraits())
        self.assertTrue(lay.is_portrait_point(90, 1090) and not lay.is_portrait_point(90, 1240))


class TogetherSend(TapSend):
    """The send rig of TapSend with the together mode (the inherited tests are skipped: they test the sequence mode)."""
    def setUp(self):
        super().setUp()
        _, self.spec = tp_taps.take_options(['--launch-slots', '1,2,6', '--tap-mode', 'together'])

    def test_device_stream_is_the_planned_schedule(self):
        a, writes, logs, clock, error = self.drag(WIFI, self.spec, path=LONG)
        self.assertIsNone(error)
        plan = drag.device_plan(list(tp.points(LONG, tp.WIFI_HOLD)), tp.WIFI_HOLD, self.spec)
        self.assertEqual(b''.join(w[1] for w in writes), b''.join(d for _, d in plan.chunks))
        ran = phone_run(list(writes))
        up_t = next(t for t, l in ran if l == 'u 0')
        rel = [(round((t - up_t) * 1000), l) for t, l in ran if t > up_t]
        self.assertEqual(rel, [(100, 'd 0 90 1090 100'), (100, 'd 1 270 1090 100'), (100, 'd 2 990 1090 100'), (160, 'u 0'), (160, 'u 1'), (160, 'u 2')])
        self.assertIn('mode=together', next(l for l in logs if 'profile=' in l))

    def test_host_stream_one_write_for_all_downs_one_for_all_ups(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsNone(error)
        tail = writes[[d for _, d in writes].index(b'u 0\nc\n'):]
        self.assertEqual([d for _, d in tail], [b'u 0\nc\n', b'd 0 90 1090 100\nd 1 270 1090 100\nd 2 990 1090 100\nc\n', b'u 0\nu 1\nu 2\nc\n'])
        self.assertEqual([round((tail[i + 1][0] - tail[i][0]) * 1000) for i in range(2)], [100, 60])
        self.assertEqual(a.taps_done, 3)

    def test_a_fault_on_the_commit_of_all_downs_releases_every_contact(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        n_up = [d for _, d in writes].index(b'u 0\nc\n') + 1
        a, writes, logs, clock, error = self.drag(USB, self.spec, fail_at=n_up + 1)   # the write of the three DOWN lines fails
        self.assertIsNotNone(error)
        self.assertEqual(writes[-1][1], b'u 0\nu 1\nu 2\nc\n')

    def test_a_refused_drag_sends_nothing(self):
        other = np.full_like(drag.board(self.frame), 90)
        a, writes, logs, clock, error = self.drag(USB, self.spec, reference=other)
        self.assertIsInstance(error, drag.GuardRefusal); self.assertEqual(writes, [])


for _name in [n for n in dir(TapSend) if n.startswith('test_')]:
    if not hasattr(TogetherSend, _name) or getattr(TogetherSend, _name) is getattr(TapSend, _name):
        if _name not in TogetherSend.__dict__:
            setattr(TogetherSend, _name, None)   # unittest skips an attribute that is not callable


class Dry(unittest.TestCase):
    def run_main(self, text, *args):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'plan.txt'; plan.write_text(text, encoding='utf-8')
            out = io.StringIO()
            with no_profile_env(), patch.dict(os.environ, TOS_DRAG_PROFILE='fast-hold'), redirect_stdout(out):
                code = drag.main(['--tap-test', str(plan), *args])
        return code, json.loads(out.getvalue())

    def test_dry_mode_prints_the_planned_taps(self):
        code, info = self.run_main(SOLVE % 3 + PLAN, '--launch-slots', '1,2,6')
        self.assertEqual(code, 0)
        self.assertEqual(info['verdict'], 'allowed'); self.assertEqual(info['points'], [[90, 1090], [270, 1090], [990, 1090]])
        self.assertEqual(info['plan_first_batch_groups'], 3)
        up = info['drag_up_ms_after_down']
        self.assertEqual(info['events_after_down_ms'][0], [up + 100, 'd', [[90, 1090]]])
        self.assertEqual(info['events_after_down_ms'][-1], [up + 360, 'u', [[990, 1090]]])
        code, info = self.run_main(SOLVE % 1 + PLAN, '--launch-slots', '1')
        self.assertEqual(code, 1); self.assertIn('refused', info['verdict'])
        code, info = self.run_main(SOLVE % 1 + PLAN, '--launch-slots', '1', '--launch-min-groups', '1')
        self.assertEqual(code, 0)
        with self.assertRaises(ValueError):
            self.run_main(SOLVE % 3 + PLAN, '--after-release-taps', '540,2000')

    def test_execute_plan_refuses_a_plan_with_too_few_groups_before_any_touch(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp); plan = run / 'plan.txt'; plan.write_text(SOLVE % 1 + PLAN, encoding='utf-8')
            _, spec = tp_taps.take_options(['--launch-slots', '1,2'])
            with patch.object(drag, 'send_once') as sent, redirect_stdout(io.StringIO()), patch('sys.stderr', io.StringIO()):
                code = drag.execute_plan(USB, run, run / 'ref.png', plan, [(0, 0), (1, 0), (1, 1)], np.zeros((450, 540, 3), np.uint8), taps=spec)
            self.assertEqual(code, 1); sent.assert_not_called()
            self.assertIn('first batch', (run / 'actions.log').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
