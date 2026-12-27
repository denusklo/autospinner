"""Work order 88: after-release taps on the team portraits, in the same touch stream as the drag. Offline, fake clock, no ADB, no touch.

The fake phone here is the recording stream of test_drag_transport.py (every write with the fake clock). The taps must stand in the
stream AFTER the drag's UP, with the delay, hold and gap of the measured rule (emulator, EMU-HEART-REPORT.md "Window test with in-stream
taps" and a second take: UP, 60 ms, one tap per portrait 250 ms apart, `d <n> x y 50` + commit, 30 ms, `u <n>` + commit, 300 ms before the stream is closed;
the window limits are EMULATOR numbers),
NEVER with two contacts down at the same time (a stuck pointer blocked all input of the emulator), and never when the drag was refused or faulted.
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
import route_limit
import touch_budget
import touch_profile as tp
import turn
from test_drag_transport import OK_STATS, PATH, LONG, USB, WIFI, no_profile_env, parse, phone_run
from test_guards import Clock

REAL_READ = drag.read_touching_pointers
SOLVE = '[TOS] SOLVE ms=1 engine=T start=0,0 moves=2 first=%d firstAttr=0 firstRunes=3 combos=3 chains=0 weight=1\n'
PLAN = '[TOS] PATH=0,0 1,0 1,1\n[TOS] DRY_RUN=1\n'
UP = b'u 0\nc\n'
D1, U1 = b'd 1 90 1090 50\nc\n', b'u 1\nc\n'
D2, U2 = b'd 2 270 1090 50\nc\n', b'u 2\nc\n'
D3, U3 = b'd 3 990 1090 50\nc\n', b'u 3\nc\n'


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
        self.assertEqual((spec.delay_ms, spec.gap_ms, spec.hold_ms, spec.min_groups), (60, 250, 30, 2))
        self.assertEqual((spec.window_ms, spec.short_max_taps, spec.cascade_groups, spec.cascade_window_ms), (600, 2, 3, 1000))
        self.assertEqual(spec.slots, (1, 2, 6))
        self.assertEqual(tp_taps.take_options(['RUN'])[1], None)

    def test_path_arguments_pass_through(self):   # drag.main gets Path objects from the tests (a TypeError of an early version)
        rest, spec = tp_taps.take_options([Path('run'), Path('ref.png'), Path('plan.txt')])
        self.assertEqual((rest, spec), ([Path('run'), Path('ref.png'), Path('plan.txt')], None))

    def test_explicit_points_and_timing(self):
        rest, spec = tp_taps.take_options(['--after-release-taps', '90,1090 270,1050', '--tap-delay-ms=200', '--tap-gap-ms', '120', '--launch-min-groups', '3'])
        self.assertEqual((spec.points, spec.delay_ms, spec.gap_ms, spec.min_groups), (((90, 1090), (270, 1050)), 200, 120, 3))
        self.assertEqual(rest, [])

    def test_points_outside_a_portrait_are_refused(self):
        for bad in ('90,1300', '540,2000', '90,900', '180,1090', '1075,1090', '90,1239', '0,0'):
            with self.assertRaisesRegex(tp_taps.TapError, 'not inside a portrait box'):
                tp_taps.take_options(['--after-release-taps', bad])
        with self.assertRaisesRegex(tp_taps.TapError, 'Use 1 to 6 taps'):
            tp_taps.take_options(['--after-release-taps', ' '.join(['90,1090'] * 7)])
        tp_taps.take_options(['--after-release-taps', '90,1090 270,1090 450,1090 630,1090 810,1090 990,1090', '--tap-gap-ms', '150'])   # six is the most (the default gap of 250 ms would start the sixth after 1310 ms)
        with self.assertRaisesRegex(tp_taps.TapError, 'twice'):   # L5: one launch tap per member
            tp_taps.take_options(['--after-release-taps', '90,1090 90,1090'])

    def test_bad_values_are_refused(self):
        for args in (['--launch-slots', '7'], ['--launch-slots', '1,1'], ['--launch-slots', '0'], ['--launch-slots', '1,2', '--after-release-taps', '90,1090'],
                     ['--launch-slots', '1', '--tap-delay-ms', '-5'], ['--launch-slots', '1', '--tap-delay-ms', '0'],   # D = 0 (in the release commit) does not launch
                     ['--launch-slots', '1', '--tap-gap-ms', '40'], ['--launch-slots', '1', '--tap-gap-ms', '99'], ['--launch-slots', '1', '--tap-gap-ms', '351'],   # 40 ms apart did not fire
                     ['--launch-slots', '1', '--tap-hold-ms', '5'], ['--launch-slots', '1', '--tap-hold-ms', '100', '--tap-gap-ms', '100'], ['--launch-slots', '1', '--tap-window-ms', '50'],   # a tap must be up before the next
                     ['--tap-delay-ms', '100'], ['--launch-slots'], ['--launch-slots', '1', '--launch-slots', '2'], ['--launch-slots', '1', '--launch-min-groups', '0'],
                     ['--launch-slots', '1', '--tap-delay-ms', '400']):
            with self.assertRaises(tp_taps.TapError, msg=args):
                tp_taps.take_options(args)

    def test_no_flag_opens_the_window_past_the_absolute_caps(self):
        """Review M4: the limits are parameters, but every one has a constant cap (window <= 600 ms, cascade window <= 1000 ms, short max <= 3 taps, cascade groups >= 2, last start <= 1000 ms)."""
        six = ['--launch-slots', '1,2,3,4,5,6', '--tap-delay-ms', '300', '--tap-gap-ms', '350', '--launch-min-groups', '1']
        for extra in (['--tap-cascade-groups', '1', '--tap-window-cascade-ms', '3000'],        # the reviewer's first command: the plan with first=1 got 2050 ms
                      ['--tap-window-cascade-ms', '3000'], ['--tap-window-ms', '3000'], ['--tap-short-max', '6'], ['--tap-cascade-groups', '1'], ['--tap-window-ms', '601'],
                      ['--tap-short-max', '4'], ['--tap-window-cascade-ms', '1001']):
            with self.assertRaises(tp_taps.TapError, msg=extra):
                tp_taps.take_options(['--launch-slots', '1,2,6', '--launch-min-groups', '1'] + extra)
        with self.assertRaises(tp_taps.TapError):   # the last tap would start at 2050 ms: refused by the absolute last start, whatever the other flags
            tp_taps.take_options(six)
        # a hand-built spec with big limits is refused by validate_timing too (the check does not trust the options)
        big = tp_taps.TapSpec(((90, 1090), (270, 1090)), (), 60, 250, 30, 1, 3000, 6, 1, 3000)
        with self.assertRaisesRegex(tp_taps.TapError, 'absolute cap'):
            tp_taps.validate_timing(big)
        tp_taps.take_options(['--launch-slots', '1,2,6', '--tap-short-max', '3', '--tap-window-ms', '600', '--tap-cascade-groups', '2', '--tap-window-cascade-ms', '1000'])   # the caps themselves pass

    def test_there_is_no_simultaneous_mode(self):
        for args in (['--launch-slots', '1,2', '--tap-mode', 'together'], ['--launch-slots', '1,2', '--tap-mode=together'], ['--launch-slots', '1', '--tap-mode', 'sequence']):
            with self.assertRaisesRegex(tp_taps.TapError, 'no --tap-mode.*Simultaneous contacts are forbidden'):
                tp_taps.take_options(args)
        self.assertFalse(hasattr(tp_taps.TapSpec((( 90, 1090),)), 'mode'))

    def test_events_and_packets_are_the_measured_stream(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6'])   # the defaults: 60 ms after the UP, hold 30, 250 ms from start to start
        ev = tp_taps.events(spec)
        self.assertEqual([(t, k, c) for t, k, _, c in ev], [(60, 'd', 1), (90, 'u', 1), (310, 'd', 2), (340, 'u', 2), (560, 'd', 3), (590, 'u', 3)])
        self.assertEqual([p for _, k, p, _ in ev if k == 'd'], [(90, 1090), (270, 1090), (990, 1090)])
        self.assertEqual([d for _, d, _, _ in tp_taps.packets(spec)], [D1, U1, D2, U2, D3, U3])   # the lines of the emulator trial (pressure 50)
        self.assertEqual(tp_taps.end_ms(spec), 590)
        self.assertEqual(tp_taps.release_packet(2), U2)
        # every tap is up before the next goes down
        for (t1, k1, _, _), (t2, k2, _, _) in zip(ev, ev[1:]):
            self.assertLess(t1, t2)
        self.assertEqual([k for _, k, _, _ in ev], ['d', 'u'] * 3)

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

    def test_the_window_depends_on_the_groups_of_the_plan(self):
        """EMULATOR numbers: a 1 or 2 group plan gets 2 taps and the last must start within 600 ms; 3 taps need 3 or more groups (cascades: 1000 ms)."""
        two = ['--launch-slots', '1,2', '--launch-min-groups', '1']
        three = ['--launch-slots', '1,2,6', '--launch-min-groups', '1']
        _, s2 = tp_taps.take_options(two)
        self.assertEqual(tp_taps.check_plan(SOLVE % 1 + PLAN, s2), 1)   # 2 taps, the last starts at 310 ms: fine with 1 group
        _, s3 = tp_taps.take_options(three)
        for groups in (1, 2):
            with self.assertRaisesRegex(tp_taps.TapError, r'3 taps need a plan of 3 or more groups \(this one has %d: at most 2 taps' % groups):
                tp_taps.check_plan(SOLVE % groups + PLAN, s3)
        self.assertEqual(tp_taps.check_plan(SOLVE % 3 + PLAN, s3), 3)   # 3 taps, the last starts at 560 ms
        _, s4 = tp_taps.take_options(['--launch-slots', '1,2,3,4', '--launch-min-groups', '1'])   # last start 810 ms: only inside the cascade window
        self.assertEqual(tp_taps.check_plan(SOLVE % 4 + PLAN, s4), 4)
        _, s5 = tp_taps.take_options(['--launch-slots', '1,2,3,4,5', '--launch-min-groups', '1', '--tap-gap-ms', '200'])
        self.assertEqual(tp_taps.check_plan(SOLVE % 3 + PLAN, s5), 3)   # last start 860 ms
        with self.assertRaises(tp_taps.TapError):   # no plan reaches past the longest window: 5 taps at 250 ms would start the last one at 1060 ms
            tp_taps.take_options(['--launch-slots', '1,2,3,4,5', '--launch-min-groups', '1'])
        _, slow = tp_taps.take_options(['--launch-slots', '1,2', '--tap-gap-ms', '350', '--tap-delay-ms', '300', '--launch-min-groups', '1'])
        with self.assertRaisesRegex(tp_taps.TapError, 'would start 650 ms after the release; the window for a plan of 1 group'):
            tp_taps.check_plan(SOLVE % 1 + PLAN, slow)   # 300 + 350 = 650 ms is past the 600 ms window of a 1-group plan
        self.assertEqual(tp_taps.check_plan(SOLVE % 3 + PLAN, slow), 3)   # the same taps fit the longer window of a cascade plan

    def test_the_window_limits_are_parameters(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6', '--launch-min-groups', '1', '--tap-short-max', '3', '--tap-window-ms', '600'])
        self.assertEqual(tp_taps.check_plan(SOLVE % 1 + PLAN, spec), 1)   # the operator raised the short limit to 3 taps
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6', '--launch-min-groups', '1', '--tap-cascade-groups', '2'])
        self.assertEqual(tp_taps.check_plan(SOLVE % 2 + PLAN, spec), 2)   # 3 taps already from 2 groups
        _, spec = tp_taps.take_options(['--launch-slots', '1,2', '--launch-min-groups', '1', '--tap-window-ms', '200'])
        with self.assertRaisesRegex(tp_taps.TapError, 'window for a plan of 1 group'):
            tp_taps.check_plan(SOLVE % 1 + PLAN, spec)   # a shorter window: the second tap would start at 310 ms
        with self.assertRaises(tp_taps.TapError):   # the longest window is a limit of the spec itself
            tp_taps.take_options(['--launch-slots', '1,2,3,4,5', '--tap-window-cascade-ms', '900', '--tap-gap-ms', '250'])


class OneContact(unittest.TestCase):
    """THE HARD RULE: never more than one contact down at the same time."""
    def test_sequential_streams_pass(self):
        self.assertEqual(tp_taps.check_single_contact(b'd 0 1 1 100\nc\nm 0 1 2 100\nc\nu 0\nc\n' + D1 + U1 + D2 + U2), 3)
        self.assertEqual(tp_taps.check_single_contact('s0.060\n' + D1.decode() + 's0.030\n' + U1.decode()), 1)

    def test_simultaneous_contacts_are_refused(self):
        for bad in (b'd 1 90 1090 50\nd 2 270 1090 50\nd 3 450 1090 50\nc\nu 1\nu 2\nu 3\nc\n',   # the three simultaneous contacts that blocked the emulator
                    D1 + D2 + U1 + U2,                                                         # the second DOWN before the first UP
                    b'd 0 1 1 100\nc\n' + D1 + b'u 1\nc\nu 0\nc\n',                              # a tap while the drag finger is still down
                    b'd 1 90 1090 50\nc\nd 1 90 1090 50\nc\nu 1\nc\n'):                          # the same contact twice
            with self.assertRaisesRegex(tp_taps.TapError, 'More than one contact'):
                tp_taps.check_single_contact(bad)
        with self.assertRaisesRegex(tp_taps.TapError, 'not down'):
            tp_taps.check_single_contact(U1)
        with self.assertRaisesRegex(tp_taps.TapError, 'still down'):
            tp_taps.check_single_contact(D1)

    def test_every_stream_that_the_code_builds_is_one_contact_at_a_time(self):
        for slots in ('1', '1,2', '1,2,3,4,5', '1,2,3,4,5,6'):
            _, spec = tp_taps.take_options(['--launch-slots', slots, '--tap-gap-ms', '150'])
            for profile in (tp.FAST_HOLD, tp.WIFI_HOLD, tp.CONSERVATIVE):
                drag_part = b''.join(tp.packet(k, x, y) for _, k, x, y in tp.timeline(list(tp.points(LONG, profile)), profile))
                self.assertEqual(tp_taps.check_single_contact(drag_part + b''.join(d for _, d, _, _ in tp_taps.packets(spec))), 1 + len(spec.points))
        # a hand-made spec with overlapping taps is refused before any touch (validate_timing and the stream check)
        bad = tp_taps.TapSpec(((90, 1090), (270, 1090)), (), 60, 20, 30, 1)
        with self.assertRaisesRegex(tp_taps.TapError, 'up before the next'):
            tp_taps.validate_timing(bad)

    def test_pointer_state_reader(self):
        """Review round 3, M2: 'ok' only when the text POSITIVELY shows an empty touch state; the known stuck patterns stay 'stuck'; everything else is 'unknown'."""
        healthy = 'Input Dispatcher State at time 123:\n  TouchStates: <no displays touched>\n'
        self.assertEqual(tp_taps.pointer_state(healthy), ('ok', []))
        self.assertEqual(tp_taps.pointer_state('  gesture monitor\n    touchingPointers=[]\n'), ('ok', []))
        self.assertEqual(tp_taps.pointer_state('x touchingPointers=[]\n y touchingPointers=[Pointer(id=2)]'), ('stuck', ['Pointer(id=2)']))
        self.assertEqual(tp_taps.pointer_state('INPUT MANAGER State\n  TouchStatesByDisplay:\n    0: pointerIds=0x4 source=0x1002'), ('stuck', ['pointerIds=0x4']))
        self.assertEqual(tp_taps.pointer_state(healthy + '  Last Raw Touch: pointerCount=2\n')[0], 'stuck')
        self.assertEqual(tp_taps.pointer_state('  TouchStatesByDisplay:\n    0: down=true, split=true, deviceId=2, source=0x1002\n')[0], 'stuck')
        # a header, an error, a third format: NOT healthy (the review's texts)
        for text in ('Input Dispatcher State:\n  pointerIds=0x0\n', 'Input Dispatcher State at time 1:\n', 'Error dumping service info: (input dispatcher state not available)',
                     '  TouchStates:\n    0: deviceId=-1 split=true\n', 'pointerIds=00000000000000000000000000000100', 'touchingPointerIds=00000100',
                     'nothing about input here', '', None):
            self.assertEqual(tp_taps.pointer_state(text), ('unknown', None), text)

    def test_the_real_dump_of_the_phone_at_rest_is_healthy_and_its_variants_are_not(self):
        """Fixture: the first 400 lines of `adb shell dumpsys input` of the USB test phone (serial not written) at rest (USB, game in the foreground, no finger down)."""
        dump = (Path(__file__).parent / 'fixtures/dumpsys-input-rest-usb.txt').read_text(encoding='utf-8')
        self.assertIn('Input Dispatcher State:', dump); self.assertIn('TouchStates: <no displays touched>', dump); self.assertIn('Last Raw Touch: pointerCount=0', dump)
        self.assertEqual(tp_taps.pointer_state(dump), ('ok', []))
        down = dump.replace('Last Raw Touch: pointerCount=0', 'Last Raw Touch: pointerCount=1').replace('Last Cooked Touch: pointerCount=0', 'Last Cooked Touch: pointerCount=1')
        self.assertEqual(tp_taps.pointer_state(down)[0], 'stuck')
        touched = dump.replace('  TouchStates: <no displays touched>\n', '  TouchStatesByDisplay:\n    0: down=true, split=false, deviceId=4, source=0x00001002\n      Windows:\n        0: pointerIds=0x4\n')
        self.assertEqual(tp_taps.pointer_state(touched)[0], 'stuck')
        without = dump.replace('  TouchStates: <no displays touched>\n', '')
        self.assertEqual(tp_taps.pointer_state(without), ('unknown', None))   # the positive line is gone: not healthy
        self.assertEqual(tp_taps.pointer_state(dump.split('Input Dispatcher State:')[0]), ('unknown', None))   # only the manager part

    def test_the_move_time_margin_covers_the_six_phone_samples(self):
        """Review round 3, M1. Real minus planned (USB, fast-hold, host schedule) on the phone: +317 ms at r120 (515 packets), +239, +227, +219, +139, +108."""
        samples = ((120, 317), (120, 239), (116, 227), (116, 219), (60, 139), (30, 108))
        for cells, extra in samples:
            packets = len(list(tp.points(touch_budget.column_run(cells), tp.FAST_HOLD))) - 1
            self.assertGreater(tp_taps.touch_margin_ms(packets), extra, (cells, extra))   # the margin is larger than what the phone added
        self.assertEqual(tp_taps.HOST_MS_PER_PACKET, 0.85)
        # the phone-proven drags are accepted: 120 cells took 4,437 ms really (r120), 116 cells 4.4 s
        for cells in (30, 60, 116, 120):
            planned, packets, margin, limit = tp_taps.touch_schedule(touch_budget.column_run(cells), tp.FAST_HOLD)
            self.assertLessEqual(planned + margin, 5000)
        # long routes are refused although the planned schedule alone would fit: 141 cells = 4,840 ms planned
        self.assertLess(route_limit.scheduled_ms(touch_budget.column_run(141), tp.FAST_HOLD), 4850)
        for cells in (128, 135, 141):
            with self.assertRaisesRegex(ValueError, 'route_too_slow'):
                tp_taps.touch_schedule(touch_budget.column_run(cells), tp.FAST_HOLD)

class PortraitCheck(unittest.TestCase):
    def test_art_passes_dark_and_dim_screens_do_not(self):
        points = ((90, 1090), (990, 1090))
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

    def test_layout_portrait_row_is_the_commanders_row_in_both_layouts(self):
        lay = layout.load()
        self.assertEqual([lay.portrait_center(s) for s in range(1, 7)], [(x, 1090) for x in (90, 270, 450, 630, 810, 990)])
        for version in ('2026.700', '2026.701'):
            self.assertEqual(layout.Layout(version).portraits(), lay.portraits())
        self.assertTrue(lay.is_portrait_point(90, 1090) and not lay.is_portrait_point(90, 1240))


class Schedule(unittest.TestCase):
    def test_the_device_plan_has_no_taps(self):
        with self.assertRaises(TypeError):
            drag.device_plan(list(tp.points(LONG, tp.WIFI_HOLD)), tp.WIFI_HOLD, object())   # taps are refused on the device schedule (review H1)

    def test_without_taps_nothing_changes(self):
        pts = list(tp.points(LONG, tp.WIFI_HOLD))
        plan = drag.device_plan(pts, tp.WIFI_HOLD)
        self.assertEqual((plan.chunks, plan.end_ms, plan.sleeps), drag.device_chunks(pts, tp.WIFI_HOLD))
        self.assertEqual((plan.up_ms, plan.up_chunk), (plan.end_ms, len(plan.chunks) - 1))


class TapSend(unittest.TestCase):
    """send_once with a fake clock and a recording stream (the rig of test_drag_transport.DeviceSend), a portrait row in the gate frame. USB, host schedule:
    taps are refused over Wi-Fi and on the device schedule (review H1)."""
    def setUp(self):
        self.stack = ExitStack(); self.addCleanup(self.stack.close)
        self.run = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(no_profile_env())
        drag.CHECKED.clear(); self.addCleanup(drag.CHECKED.clear)
        self.stack.enter_context(patch.object(drag, 'pacer_test', return_value=OK_STATS))
        self.pointers = self.stack.enter_context(patch.object(drag, 'read_touching_pointers', return_value=('ok', [])))   # dumpsys input: nothing touching
        self.frame = np.zeros((1170, 540, 3), np.uint8)
        drag.board(self.frame)[:] = cv2.imread(str(turn.HERE / 'fixtures/turn-plain.png'))
        portrait_row(self.frame)
        real = special_cells.PreTouch
        self.stack.enter_context(patch.object(special_cells, 'PreTouch', lambda path, **kw: real(path, **kw, inspector=lambda frame, timeout=10: None)))
        _, self.spec = tp_taps.take_options(['--launch-slots', '1,2,6'])

    def drag(self, adb, spec, path=PATH, profile=None, fail_at=None, frame=None, reference=None, after=None, stall_after=None, stall_s=1.0, write_cost=0.0):
        """AFTER: the frame that the screen check after the taps sees (default: the same). STALL_AFTER: a packet after whose write the host is stalled for STALL_S."""
        frame = self.frame if frame is None else frame
        raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
        raw_after = raw if after is None else cv2.cvtColor(after, cv2.COLOR_BGR2RGB).tobytes()
        raws = [raw, raw_after]
        clock = Clock(); writes = []
        stream = Mock(returncode=0)
        def write(data):
            writes.append((clock.now, bytes(data)))
            if fail_at is not None and len(writes) == fail_at: raise BrokenPipeError('lost stream')
            if stall_after is not None and bytes(data) == stall_after: clock.sleep(stall_s)
            if write_cost: clock.sleep(write_cost)
            return len(data)
        stream.stdin.write.side_effect = write
        @contextmanager
        def touch(*args): yield stream
        a = drag.Attempt()
        self.observed = Mock()
        with ExitStack() as st:
            m = lambda obj, name, *new, **kw: st.enter_context(patch.object(obj, name, *new, **kw))
            m(drag, 'time', clock); m(drag, 'device_ready'); m(drag, 'capture_ready')
            m(drag, 'capture_raw', side_effect=lambda *_: raws.pop(0) if len(raws) > 1 else raws[0]); m(drag, 'maatouch_stream', touch)
            m(drag, 'observe_board', side_effect=lambda a_, b, c, attempt, deadline_, *_, **kw: (self.observed(deadline_), setattr(attempt, 'confirmed', True))[1])
            m(drag, 'capture_png', side_effect=lambda *_: (clock.sleep(1.0), cv2.resize(frame, (1080, 2340)))[1])
            m(drag, 'native_board_digest', return_value=b'0' * 64)
            logs = []
            self.stderr = io.StringIO()
            try:
                gate = self.run / f'gate{len(list(self.run.iterdir()))}.raw'
                with patch('sys.stderr', self.stderr):
                    drag.send_once(adb, path, drag.board(self.frame) if reference is None else reference, gate, a, log=logs.append, profile=profile, taps=spec)
                error = None
            except Exception as e:
                error = e
        return a, writes, logs, clock, error

    # ------------------------------------------------------------------------------------ H1: no taps on Wi-Fi or on the device schedule
    def test_taps_are_refused_over_wifi_and_on_the_device_schedule_before_any_touch(self):
        for adb, env in ((WIFI, {}), (WIFI, {'TOS_DRAG_SCHEDULE': 'host'}), (USB, {'TOS_DRAG_SCHEDULE': 'device'}), (WIFI, {'TOS_DRAG_SCHEDULE': 'device'})):
            with patch.dict(os.environ, env):
                a, writes, logs, clock, error = self.drag(adb, self.spec, path=LONG)
            self.assertIsInstance(error, drag.GuardRefusal, (adb, env)); self.assertRegex(str(error), 'Taps are refused over Wi-Fi and on the device schedule')
            self.assertEqual(writes, [], (adb, env)); self.assertFalse(a.down); self.assertEqual(a.exit_code(), 1)
        # the same drag without taps is still allowed on the device schedule (unchanged behaviour)
        a, writes, logs, clock, error = self.drag(WIFI, None, path=LONG)
        self.assertIsNone(error); self.assertEqual(a.schedule, 'device')

    def test_host_schedule_taps_after_the_up_with_the_measured_gaps(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsNone(error); self.assertEqual((a.schedule, a.exit_code(), a.release_scheduled), ('host', 0, True))
        packets = [d for _, d in writes]
        self.assertEqual(packets.count(UP), 1)   # the drag's UP once
        up_i = packets.index(UP)
        self.assertTrue(all(p.startswith(b'm 0') or p.startswith(b'd 0') for p in packets[:up_i]), 'only the move before the UP')
        tail = writes[up_i:]
        self.assertEqual([d for _, d in tail], [UP, D1, U1, D2, U2, D3, U3])
        self.assertEqual([round((tail[i + 1][0] - tail[i][0]) * 1000) for i in range(len(tail) - 1)], [60, 30, 220, 30, 220, 30])   # D 60, hold 30, start to start 250
        self.assertEqual(tp_taps.check_single_contact(b''.join(packets)), 4)
        audit = next(l for l in logs if 'profile=' in l)
        self.assertIn('taps=3/3 slots=[1, 2, 6]', audit); self.assertIn('delay_ms=60 gap_ms=250 hold_ms=30', audit)
        self.assertIn('one_contact_at_a_time pointer_checked=True pointer_unknown=None stuck=None taps_dropped=0 dialog=False', audit)
        self.assertLess(a.down_to_up_ms, (tail[-1][0] - writes[0][0]) * 1000)   # the move time of the drag does not include the taps
        self.assertGreaterEqual(clock.now - tail[-1][0], tp_taps.CLOSE_WAIT_S - 1e-6)   # 300 ms after the last UP, then the stream is closed

    def test_without_taps_the_stream_is_the_old_one_and_dumpsys_is_not_read(self):
        a, writes, logs, clock, error = self.drag(USB, None)
        self.assertIsNone(error); self.assertEqual(writes[-1][1], UP); self.assertEqual([d for _, d in writes].count(UP), 1)
        self.assertNotIn('taps=', next(l for l in logs if 'profile=' in l))
        self.pointers.assert_not_called()

    def test_a_refused_drag_sends_no_tap_and_no_touch(self):
        other = np.full_like(drag.board(self.frame), 90)   # the gate board differs from the reference
        a, writes, logs, clock, error = self.drag(USB, self.spec, reference=other)
        self.assertIsInstance(error, drag.GuardRefusal); self.assertEqual(writes, []); self.assertFalse(a.down)

    def test_no_portrait_under_a_tap_point_refuses_before_touch(self):
        frame = self.frame.copy(); frame[490:600, :] = 0
        a, writes, logs, clock, error = self.drag(USB, self.spec, frame=frame)
        self.assertIsInstance(error, drag.GuardRefusal); self.assertRegex(str(error), 'no portrait'); self.assertEqual(writes, []); self.assertFalse(a.down)

    def test_a_spec_with_overlapping_taps_never_reaches_the_phone(self):
        bad = tp_taps.TapSpec(((90, 1090), (270, 1090)), (), 60, 20, 30, 1)
        a, writes, logs, clock, error = self.drag(USB, bad)
        self.assertIsInstance(error, (drag.GuardRefusal, tp_taps.TapError)); self.assertEqual(writes, []); self.assertFalse(a.down)

    def test_a_fault_before_the_up_releases_once_and_sends_no_tap(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec, path=LONG, fail_at=5)
        self.assertIsNotNone(error)
        data = b''.join(w[1] for w in writes)
        self.assertNotIn(b'1090', data); self.assertEqual(data.count(UP), 1)   # one release, no tap at all

    def test_a_fault_in_a_tap_releases_that_tap_once_and_the_pointers_are_checked(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        n_up = [d for _, d in writes].index(UP) + 1   # 1-based position of the drag's UP
        self.pointers.reset_mock()
        a, writes, logs, clock, error = self.drag(USB, self.spec, fail_at=n_up + 3)   # the DOWN of the second tap fails
        self.assertIsNotNone(error)
        packets = [d for _, d in writes]
        self.assertEqual(packets[-3:], [U1, D2, U2])   # tap 1 complete, the DOWN of tap 2 failed, tap 2 released once (contact 2)
        self.assertNotIn(D3, packets)
        self.pointers.assert_called_once()   # the check runs after a fault too

    # ------------------------------------------------------------------------------------ M3: a late tap is dropped, never sent
    def test_a_late_tap_is_dropped_and_the_later_ones_with_it(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec, stall_after=U1, stall_s=1.0)   # the host stalls for 1 s after tap 1
        self.assertIsNone(error)
        packets = [d for _, d in writes]
        self.assertIn(D1, packets); self.assertIn(U1, packets)   # tap 1 was on time and is complete
        self.assertNotIn(D2, packets); self.assertNotIn(D3, packets)   # the late DOWN of tap 2 is never sent, and not the next one
        self.assertEqual(tp_taps.check_single_contact(b''.join(packets)), 2)
        self.assertEqual((a.taps_dropped, a.taps_done, a.tap_down), (2, 1, False))
        self.assertTrue(any('TAPS DROPPED' in l for l in logs)); self.assertIn('TAPS DROPPED: 2 of 3', self.stderr.getvalue())
        self.assertIn('taps=1/3', next(l for l in logs if 'profile=' in l)); self.assertIn('taps_dropped=2', next(l for l in logs if 'profile=' in l))

    def test_a_small_delay_is_still_sent_and_the_times_do_not_add_up(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec, stall_after=U1, stall_s=0.05)   # 50 ms late: inside the 100 ms limit
        self.assertIsNone(error); self.assertEqual((a.taps_dropped, a.taps_done), (0, 3))
        tail = writes[[d for _, d in writes].index(UP):]
        up_t = tail[0][0]
        for (t, _), due in zip(tail[1:], (60, 90, 310, 340, 560, 590)):
            self.assertAlmostEqual((t - up_t) * 1000, due, delta=51)   # absolute times: the 50 ms stall is not carried on
        self.assertAlmostEqual((tail[-1][0] - up_t) * 1000, 590, delta=1)

    # ------------------------------------------------------------------------------------ review round 3, M1: the real time of the drag
    def test_taps_are_dropped_when_the_real_drag_took_the_whole_move_time(self):
        run120 = touch_budget.column_run(120)
        a, writes, logs, clock, error = self.drag(USB, self.spec, path=run120)   # on time (the planned 4.1 s): the taps go out
        self.assertIsNone(error); self.assertEqual((a.exit_code(), a.taps_done, a.overrun_ms), (0, 3, None))
        self.pointers.reset_mock()
        a, writes, logs, clock, error = self.drag(USB, self.spec, path=run120, write_cost=0.01)   # every packet 10 ms late: the drag takes about 9 s
        self.assertIsNone(error)
        packets = [d for _, d in writes]
        for tap in (D1, U1, D2, D3):
            self.assertNotIn(tap, packets)   # no tap was sent
        self.assertEqual(packets.count(UP), 1)
        self.assertEqual((a.taps_dropped, a.taps_done), (3, 0)); self.assertGreater(a.overrun_ms, 4850)
        self.assertEqual(a.exit_code(), 5)
        self.assertIn('MOVE TOO LONG', self.stderr.getvalue()); self.assertTrue(any('TAPS DROPPED' in l and 'may have ended the move itself' in l for l in logs))
        self.assertIn('taps_dropped=3', next(l for l in logs if 'profile=' in l))
        self.pointers.assert_called_once()   # the rest of the flow (pointer check, observation) still runs

    def test_the_guard_is_the_move_time_minus_150_ms(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec, path=touch_budget.column_run(120), write_cost=0.0007)   # about +0.4 s over the plan: 4.5 s real, still inside 4,850 ms
        self.assertIsNone(error); self.assertEqual((a.taps_done, a.overrun_ms, a.exit_code()), (3, None, 0))

    # ------------------------------------------------------------------------------------ the pointer check
    def test_no_touching_pointer_after_the_taps_is_a_plain_success(self):
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0); self.pointers.assert_called_once()
        self.assertTrue(any('no touching pointer after the taps' in l for l in logs))
        self.observed.assert_called_once(); self.assertEqual(self.stderr.getvalue(), '')

    def test_a_stuck_pointer_is_an_error_that_stops_the_operator(self):
        self.pointers.return_value = ('stuck', ['Pointer(id=2)'])
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsInstance(error, drag.StuckPointer); self.assertRegex(str(error), 'STUCK POINTER.*STOP.*REBOOT')
        self.assertEqual(a.stuck, ['Pointer(id=2)']); self.assertEqual(a.exit_code(), 4)
        self.assertTrue(any('STUCK POINTER' in l for l in logs))
        self.observed.assert_not_called()   # no observation, nothing more is sent

    def test_a_state_that_cannot_be_judged_is_said_on_stderr_not_ignored(self):
        self.pointers.return_value = ('unknown', None)
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0)
        self.assertTrue(a.pointer_unknown); self.assertIn('POINTER STATE UNKNOWN', self.stderr.getvalue())
        self.assertTrue(any('UNKNOWN' in l for l in logs))
        self.pointers.side_effect = OSError('adb gone')
        a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsNone(error); self.assertIn('could not be read', a.pointer_unknown); self.assertIn('POINTER STATE UNKNOWN', self.stderr.getvalue())

    def test_the_real_reader_on_a_healthy_emulator_dump_and_on_a_hit(self):
        self.pointers.side_effect = REAL_READ   # the real reader, with dumpsys faked
        if True:
            healthy = b'Input Dispatcher State at time 1:\n  FocusedApplications: <none>\n  TouchStates: <no displays touched>\n'
            with patch.object(drag.sp, 'check_output', return_value=healthy):
                a, writes, logs, clock, error = self.drag(USB, self.spec)
            self.assertIsNone(error); self.assertIsNone(a.pointer_unknown)   # no touchingPointers text at all is the healthy emulator state
            stuck = b'Input Dispatcher State at time 1:\n  GestureMonitor\n    touchingPointers=[Pointer(id=2)]\n'
            with patch.object(drag.sp, 'check_output', return_value=stuck):
                a, writes, logs, clock, error = self.drag(USB, self.spec)
            self.assertIsInstance(error, drag.StuckPointer); self.assertEqual(a.exit_code(), 4)
            old = b'Input Dispatcher State:\n  TouchStatesByDisplay:\n    0: down=true, deviceId=2, source=0x1002 pointerIds=0x4\n'
            with patch.object(drag.sp, 'check_output', return_value=old):
                a, writes, logs, clock, error = self.drag(USB, self.spec)
            self.assertIsInstance(error, drag.StuckPointer)   # an older Android: pointerIds=0x4
            with patch.object(drag.sp, 'check_output', return_value=b'permission denied'):
                a, writes, logs, clock, error = self.drag(USB, self.spec)
            self.assertIsNone(error); self.assertTrue(a.pointer_unknown); self.assertIn('POINTER STATE UNKNOWN', self.stderr.getvalue())

    def test_the_dumpsys_read_does_not_eat_the_observation_window(self):
        seen = []
        real = drag.check_pointers
        def slow(adb, attempt, limit, log, gate):
            clock_now = drag.time.monotonic(); drag.time.sleep(12.0)   # a slow dumpsys
            r = real(adb, attempt, limit, log, gate); seen.append(clock_now); return r
        with patch.object(drag, 'check_pointers', slow):
            a, writes, logs, clock, error = self.drag(USB, self.spec)
        self.assertIsNone(error); self.assertEqual(a.exit_code(), 0)
        self.assertGreater(self.observed.call_args[0][0], clock.now, 'the observation deadline is renewed after the slow read')

    # ------------------------------------------------------------------------------------ M5: a dialog after the taps
    def test_a_dialog_after_the_taps_is_not_a_success(self):
        dark = self.frame.copy(); dark[490:600, :] = (dark[490:600, :] * 0.1).astype(np.uint8)   # the dialog dims the portrait row
        a, writes, logs, clock, error = self.drag(USB, self.spec, after=dark)
        self.assertIsInstance(error, drag.TapDialog); self.assertRegex(str(error), 'skill dialog may be open.*取消')
        self.assertEqual((a.confirmed, a.dialog, a.exit_code()), (False, True, 3))
        self.assertTrue(any('no portrait row is visible' in l for l in logs))
        a, writes, logs, clock, error = self.drag(USB, self.spec)   # the portrait row is still there: a plain success
        self.assertIsNone(error); self.assertEqual((a.confirmed, a.dialog, a.exit_code()), (True, False, 0))

    def test_execute_plan_exits_4_with_a_clear_line_on_a_stuck_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp); plan = run / 'plan.txt'; plan.write_text(SOLVE % 3 + PLAN, encoding='utf-8')
            def stuck(adb, path, reference, gate, attempt, *a, **kw):
                attempt.down = True; attempt.stuck = ['Pointer(id=2)']
                raise drag.StuckPointer('STUCK POINTER: dumpsys input lists touching pointers [\'Pointer(id=2)\'] after the taps. STOP')
            err = io.StringIO()
            with patch.object(drag, 'send_once', side_effect=stuck), patch.object(special_cells, 'PreTouch', return_value=Mock(notes=[])), \
                    redirect_stdout(io.StringIO()), patch('sys.stderr', err):
                code = drag.execute_plan(USB, run, run / 'ref.png', plan, [(0, 0), (1, 0), (1, 1)], np.zeros((450, 540, 3), np.uint8), taps=self.spec)
            self.assertEqual(code, 4)
            self.assertIn('STUCK POINTER', err.getvalue()); self.assertIn('STOP', err.getvalue()); self.assertIn('REBOOT', err.getvalue())
            self.assertNotIn('restart the app', err.getvalue())   # L1: the game restart did not clear the emulator pointer, a reboot did
            self.assertIn('exit=4', (run / 'actions.log').read_text(encoding='utf-8'))

    def test_the_last_line_says_when_the_picture_does_not_decide_about_the_launches(self):
        """Issue #38 (review 89 round 3, L3): an unsure reading printed no LAUNCH text at all, as a move without taps."""
        def last_line(taps_done, launch):
            def sent(adb, path, reference, gate, attempt, *a, **kw):
                attempt.down = attempt.confirmed = True
                attempt.taps_done, attempt.launch = taps_done, launch
            with tempfile.TemporaryDirectory() as tmp, patch.object(drag, 'send_once', side_effect=sent), patch.object(special_cells, 'PreTouch', return_value=Mock(notes=[])), \
                    redirect_stdout(io.StringIO()) as out:
                plan = Path(tmp) / 'plan.txt'
                plan.write_text(SOLVE % 3 + PLAN, encoding='utf-8')
                self.assertEqual(drag.execute_plan(USB, Path(tmp), Path(tmp) / 'ref.png', plan, [(0, 0), (1, 0), (1, 1)], np.zeros((450, 540, 3), np.uint8), taps=self.spec if taps_done else None), 0)
            return out.getvalue()
        self.assertIn(' LAUNCH unsure (portrait glow picture test', last_line(3, None))
        self.assertIn(' LAUNCH launched=3/3 ', last_line(3, {'launched': 3, 'planned': 3, 'still_charged': [], 'charged_now': []}))
        self.assertNotIn('LAUNCH', last_line(0, None))   # no tap was sent: nothing to report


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
        self.assertEqual((info['window_ms'], info['last_tap_start_ms'], info['close_wait_ms'], info['one_contact_at_a_time'], info['limits_are']), (600, 560, 300, True, 'emulator numbers'))
        up = info['drag_up_ms_after_down']
        self.assertEqual(info['events_after_down_ms'][0], [up + 60, 'd', [90, 1090], 1])
        self.assertEqual(info['events_after_down_ms'][-1], [up + 590, 'u', [990, 1090], 3])
        self.assertEqual(info['stream_after_up'][:3], ['s0.060', 'd 1 90 1090 50', 'c'])
        code, info = self.run_main(SOLVE % 1 + PLAN, '--launch-slots', '1')
        self.assertEqual(code, 1); self.assertIn('refused', info['verdict'])
        code, info = self.run_main(SOLVE % 1 + PLAN, '--launch-slots', '1', '--launch-min-groups', '1')
        self.assertEqual(code, 0)
        code, info = self.run_main(SOLVE % 2 + PLAN, '--launch-slots', '1,2,6')
        self.assertEqual(code, 1); self.assertIn('3 taps need a plan of 3 or more groups', info['verdict'])   # a 2 group plan gets 2 taps
        code, info = self.run_main(SOLVE % 1 + PLAN, '--launch-slots', '1,2', '--launch-min-groups', '1')
        self.assertEqual(code, 0)
        code, info = self.run_main(SOLVE % 3 + PLAN, '--launch-slots', '1,2,3,4,5,6', '--tap-gap-ms', '150')
        self.assertEqual(code, 0)
        with self.assertRaises(ValueError):
            self.run_main(SOLVE % 3 + PLAN, '--after-release-taps', '540,2000')
        with self.assertRaisesRegex(ValueError, 'no --tap-mode'):
            self.run_main(SOLVE % 3 + PLAN, '--launch-slots', '1,2', '--tap-mode', 'together')

    def test_execute_plan_refuses_a_plan_with_too_few_groups_before_any_touch(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp); plan = run / 'plan.txt'; plan.write_text(SOLVE % 1 + PLAN, encoding='utf-8')
            _, spec = tp_taps.take_options(['--launch-slots', '1,2'])
            with patch.object(drag, 'send_once') as sent, redirect_stdout(io.StringIO()), patch('sys.stderr', io.StringIO()):
                code = drag.execute_plan(USB, run, run / 'ref.png', plan, [(0, 0), (1, 0), (1, 1)], np.zeros((450, 540, 3), np.uint8), taps=spec)
            self.assertEqual(code, 1); sent.assert_not_called()
            self.assertIn('first batch', (run / 'actions.log').read_text(encoding='utf-8'))

    def test_execute_plan_refuses_three_taps_on_a_two_group_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp); plan = run / 'plan.txt'; plan.write_text(SOLVE % 2 + PLAN, encoding='utf-8')
            _, spec = tp_taps.take_options(['--launch-slots', '1,2,6'])
            with patch.object(drag, 'send_once') as sent, redirect_stdout(io.StringIO()), patch('sys.stderr', io.StringIO()):
                code = drag.execute_plan(USB, run, run / 'ref.png', plan, [(0, 0), (1, 0), (1, 1)], np.zeros((450, 540, 3), np.uint8), taps=spec)
            self.assertEqual(code, 1); sent.assert_not_called()
            self.assertIn('3 taps need a plan of 3 or more groups', (run / 'actions.log').read_text(encoding='utf-8'))


class MoveTime(unittest.TestCase):
    """Review H2: a plan with taps or TOUCH_ lines that is longer than the move time on the exact schedule is refused before any touch."""
    LONG_ROUTE = '[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in touch_budget.column_run(170)) + '\n[TOS] DRY_RUN=1\n'

    def run_plan(self, text, taps=None, env=None):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp); plan = run / 'plan.txt'; plan.write_text(text, encoding='utf-8')
            path = drag.route(text)
            err = io.StringIO()
            with patch.dict(os.environ, env or {'TOS_DRAG_PROFILE': 'fast-hold'}), patch.object(drag, 'send_once') as sent, patch.object(special_cells, 'PreTouch', return_value=Mock(notes=[])), \
                    redirect_stdout(io.StringIO()), patch('sys.stderr', err):
                code = drag.execute_plan(USB, run, run / 'ref.png', plan, path, np.zeros((450, 540, 3), np.uint8), taps=taps)
            return code, sent, (run / 'actions.log').read_text(encoding='utf-8')

    def test_a_touch_plan_longer_than_the_move_time_is_refused(self):
        code, sent, log = self.run_plan('[TOS] TOUCH_RESULT=3 column(s) ok\n' + self.LONG_ROUTE)
        self.assertEqual(code, 1); sent.assert_not_called(); self.assertIn('route_too_slow', log)
        self.assertIn('fits the move time'.replace('fits', 'must fit'), log)

    def test_a_plan_with_taps_longer_than_the_move_time_is_refused(self):
        _, spec = tp_taps.take_options(['--launch-slots', '1,2,6'])
        code, sent, log = self.run_plan(SOLVE % 3 + self.LONG_ROUTE, taps=spec)
        self.assertEqual(code, 1); sent.assert_not_called(); self.assertIn('route_too_slow', log)

    def test_a_short_touch_plan_and_an_ordinary_long_plan_are_not_refused_by_this_check(self):
        short = '[TOS] TOUCH_RESULT=1 column(s) ok\n[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in touch_budget.column_run(100)) + '\n[TOS] DRY_RUN=1\n'
        code, sent, log = self.run_plan(short)
        sent.assert_called_once()   # 100 cells fit fast-hold (the limit of a column run is about 127 cells with the packet margin)
        code, sent, log = self.run_plan(self.LONG_ROUTE)   # no TOUCH_ line, no taps: the old behaviour (turn.py and spin.sh check their own plans)
        sent.assert_called_once()

    def test_the_profile_of_the_transport_decides(self):
        # the same 100 cells on the conservative profile (no serial known) are far too long
        short = '[TOS] TOUCH_RESULT=1 column(s) ok\n[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in touch_budget.column_run(100)) + '\n[TOS] DRY_RUN=1\n'
        code, sent, log = self.run_plan(short, env={'TOS_DRAG_PROFILE': 'conservative'})
        self.assertEqual(code, 1); sent.assert_not_called()

    def test_dry_mode_says_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'plan.txt'; plan.write_text(SOLVE % 3 + self.LONG_ROUTE, encoding='utf-8')
            out = io.StringIO()
            with no_profile_env(), patch.dict(os.environ, TOS_DRAG_PROFILE='fast-hold'), redirect_stdout(out):
                code = drag.main(['--tap-test', str(plan), '--launch-slots', '1,2,6'])
        self.assertEqual(code, 1); self.assertIn('route_too_slow', json.loads(out.getvalue())['verdict'])

    def test_touch_budget_checks_a_step_count(self):
        import io as _io
        from contextlib import redirect_stdout as rs
        for steps, code in ((100, 0), (120, 0), (127, 0), (128, 2), (141, 2), (200, 2)):   # 141 'fit' before the packet margin (review round 3, M1)
            with rs(_io.StringIO()) as out:
                self.assertEqual(touch_budget.main(['--profile', 'fast-hold', '--steps', str(steps)]), code, steps)
        note = Path(touch_budget.__file__).read_text(encoding='utf-8')
        self.assertNotIn('turn.py refuses a route whose exact schedule', note)   # the old, untrue sentence
        self.assertIn('drag.py refuses', note)


if __name__ == '__main__':
    unittest.main()
