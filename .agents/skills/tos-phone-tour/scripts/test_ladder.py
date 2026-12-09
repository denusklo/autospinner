"""Work order 59: route limit from the move time and the profile of the drag; the solver escalates by itself inside it.

Offline. The node solver tests are in phone/test-ladder.js (counts of work); this file tests the Python side: the limit
numbers (route_limit.py), the exact schedule check, the profile hand-off, the plan field and the flags that spin.sh /
spin_one.py / turn.py pass. The saved arena frame is in test_ladder_frame.py (slow tier).
"""
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import drag
import route_limit as rl
import spin_one
import stage_plan
import touch_profile as tp
import turn


def zigzag(n):
    """A route of N cells that turns on every cell (the worst case for the schedule)."""
    path, x, y = [(0, 0)], 0, 0
    for i in range(n):
        x, y = (x + 1, y) if i % 2 == 0 else (x, y + 1)
        path.append((x, y))
    return path


def straight(n):
    return [(i, 0) for i in range(n + 1)]


class Limit(unittest.TestCase):
    def test_numbers_for_the_profiles(self):
        # worst case (a turn on every cell), 150 ms spare, the last cell hold counted
        self.assertEqual(rl.ms_per_cell(tp.CONSERVATIVE), 210)
        self.assertEqual(rl.ms_per_cell(tp.FAST_HOLD), 40)
        self.assertEqual(rl.max_moves(None, tp.CONSERVATIVE), 23)
        self.assertEqual(rl.max_moves(5000, tp.CONSERVATIVE), 23)
        self.assertEqual(rl.max_moves(None, tp.FAST_HOLD), 120)
        self.assertEqual(rl.max_moves(None, tp.FAST), 121)
        # the numbers node's test-ladder.js uses
        self.assertEqual((rl.max_moves(None, tp.CONSERVATIVE), rl.max_moves(None, tp.FAST_HOLD)), (23, 120))

    def test_a_route_of_the_limit_fits_the_move_time_in_the_worst_case(self):
        # Review round 1: an average model let 25-move routes need 5010 ms. A zigzag of exactly the limit must fit with the spare.
        for profile in (tp.CONSERVATIVE, tp.FAST, tp.FAST_HOLD):
            for move_time in (3000, 5000, 8000):
                n = rl.max_moves(move_time, profile)
                need = rl.check_schedule(zigzag(n), profile, move_time)       # raises when it does not fit
                self.assertLessEqual(need, move_time - rl.MARGIN_MS, (profile.name, move_time))
                self.assertGreater(need, move_time - rl.MARGIN_MS - rl.ms_per_cell(profile) - 1, 'the limit is tight, not wasteful')

    def test_end_rest_of_a_wi_fi_profile_is_counted(self):
        # work order 58 profiles carry end_rest_ms (one rest on the last cell before UP); the limit and the schedule include it
        wifi = SimpleNamespace(name='wifi-hold', steps=6, pause_ms=12, dwell=2, end_hold=0, end_rest_ms=200)
        plain = SimpleNamespace(name='plain', steps=6, pause_ms=12, dwell=2, end_hold=0, end_rest_ms=0)
        self.assertLess(rl.max_moves(5000, wifi), rl.max_moves(5000, plain))
        n = rl.max_moves(5000, wifi)
        self.assertLessEqual(rl.check_schedule(zigzag(n), wifi, 5000), 5000 - rl.MARGIN_MS)
        self.assertEqual(rl.scheduled_ms(straight(3), wifi) - rl.scheduled_ms(straight(3), plain), 200)

    def test_schedule_check_refuses_a_slow_route(self):
        n = rl.max_moves(5000, tp.CONSERVATIVE)
        with self.assertRaises(ValueError) as e:
            rl.check_schedule(zigzag(n + 3), tp.CONSERVATIVE, 5000)
        self.assertIn('route_too_slow:', str(e.exception))
        rl.check_schedule(straight(n + 3), tp.CONSERVATIVE, 5000)     # a straight route of that length is faster and passes

    def test_longer_move_time_longer_route_and_bad_values_refused(self):
        self.assertGreater(rl.max_moves(8000, tp.CONSERVATIVE), rl.max_moves(5000, tp.CONSERVATIVE))
        for bad in (0, 999, 60001, 5000.0, '5000', -1):
            with self.assertRaises(ValueError):
                rl.max_moves(bad, tp.CONSERVATIVE)
        self.assertLessEqual(rl.max_moves(60000, tp.FAST), 999)   # node accepts at most 999

    def test_profile_of_the_drag_is_used(self):
        # Review round 1 (High): the limit must use the profile that the drag uses. Before work order 58 that is selected().
        with patch.dict(os.environ, TOS_DRAG_PROFILE='fast-hold'):
            self.assertEqual(rl.profile_for('ABC123'), tp.FAST_HOLD)
        # With work order 58 the drag uses touch_profile.choose(serial): USB fast-hold when TOS_DRAG_PROFILE is not set.
        env = {k: v for k, v in os.environ.items() if k != 'TOS_DRAG_PROFILE'}
        with patch.dict(os.environ, env, clear=True), patch.object(tp, 'choose', lambda serial: tp.FAST_HOLD if serial == 'ABC123' else tp.CONSERVATIVE, create=True):
            self.assertEqual(rl.profile_for('ABC123'), tp.FAST_HOLD)
            self.assertEqual(rl.max_moves(None, rl.profile_for('ABC123')), 120)
            self.assertEqual(rl.profile_for('10.0.0.5:5555'), tp.CONSERVATIVE)

    def test_spin_one_plans_with_the_profile_of_the_device_not_the_default(self):
        frame = np.zeros((1170, 540, 3), np.uint8)
        drag.board(frame)[:] = cv2.imread(str(turn.HERE/'fixtures/turn-plain.png'))
        raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
        env = {k: v for k, v in os.environ.items() if k != 'TOS_DRAG_PROFILE'}
        seen = []

        def solve(cmd, *a, **kw):
            seen.append(cmd)
            return Mock(returncode=1)          # no plan: spin_one stops before any touch

        def reference(adb, ref, expires):
            ref.write_bytes(raw)

        def run(flags, serial='ABC123', **extra_env):
            seen.clear()
            with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {**env, **extra_env}, clear=True), \
                    patch.object(drag, 'adb_command', lambda: ['adb', '-s', serial]), \
                    patch.object(drag, 'capture_reference', reference), patch.object(spin_one.subprocess, 'run', solve), \
                    patch.object(turn, 'enhanced_marks', lambda f, **kw: ({}, [])):
                code = spin_one.run(Path(tmp), 'fa5', flags)
            self.assertEqual(code, 1)
            return [s for s in seen[0] if s.startswith('--max-moves=')]

        # Work order 60: the limit follows the profile that drag.py REALLY uses for the pinned device (touch_profile.choose of
        # the serial; work order 58 made it depend on the transport). choose() is NOT patched here: the real rule runs.
        flags = ['--clear-all=f', '--first-combos=5+']
        self.assertEqual(run(flags), ['--max-moves=%d' % rl.max_moves(None, tp.FAST_HOLD)])         # USB serial: fast-hold (120 cells)
        self.assertEqual(run(flags)[0], '--max-moves=120')
        # Wi-Fi serial: wifi-hold on the device schedule; every sleep line costs overhead, so the limit is the one that spin_one computes from
        # device_sleep_ms (unmeasured: the worst value the drag accepts, 6 ms = 32 cells), not the host-only number
        wifi_adb = ['adb', '-s', '10.0.0.5:5555']
        with patch.dict(os.environ, env, clear=True), patch.dict(drag.CHECKED, clear=True):
            wifi_limit = rl.max_moves(None, tp.WIFI_HOLD, rl.device_sleep_ms(wifi_adb, tp.WIFI_HOLD))
        self.assertEqual(wifi_limit, 32)
        self.assertEqual(run(flags, '10.0.0.5:5555'), ['--max-moves=%d' % wifi_limit])
        self.assertEqual(run(flags, TOS_DRAG_PROFILE='conservative'), ['--max-moves=23'])           # an explicit profile always wins
        self.assertEqual(run(flags + ['--move-time-ms=8000']), ['--max-moves=%d' % rl.max_moves(8000, tp.FAST_HOLD)])
        # no device information (no serial) or a serial that is neither USB nor Wi-Fi: conservative
        self.assertEqual(rl.profile_for(None), tp.CONSERVATIVE)
        self.assertEqual(rl.max_moves(None, rl.profile_for(None)), 23)
        self.assertEqual(run(flags, 'emulator-5554'), ['--max-moves=23'])
        # whatever the serial, the limit equals the one of the profile that the drag chooses
        for serial in ('ABC123', '10.0.0.5:5555', 'emulator-5554'):
            with patch.dict(os.environ, env, clear=True), patch.dict(drag.CHECKED, clear=True):
                expected = rl.max_moves(None, tp.choose(serial), rl.device_sleep_ms(['adb', '-s', serial], tp.choose(serial)))
            self.assertEqual(run(flags, serial), ['--max-moves=%d' % expected])

    # ---- Review 59, M1: the device schedule (Wi-Fi) counts the overhead of every sleep line ----
    def drag_planned_s(self, n, profile, overhead_ms):
        """What drag.py computes before it refuses (planned = end_ms / 1000 + sleeps * slack), for a zigzag of N cells."""
        points = list(tp.points(zigzag(n), profile))
        _, end_ms, sleeps = drag.device_chunks(points, profile)
        return end_ms / 1000 + sleeps * overhead_ms / 1000

    def test_constants_match_the_drag(self):
        self.assertEqual(rl.MAX_DEVICE_DRAG_MS, round(drag.MAX_DEVICE_DRAG_S * 1000))

    def test_device_limit_is_lower_and_never_refused_by_the_drag(self):
        # The review's case: wifi-hold at the old limit (48) is planned 5.93 s at 3 ms per sleep and refused by the drag.
        wifi = tp.WIFI_HOLD
        self.assertGreater(self.drag_planned_s(rl.max_moves(5000, wifi), wifi, 3), drag.MAX_DEVICE_DRAG_S)
        for profile in (tp.CONSERVATIVE, tp.FAST_HOLD, tp.WIFI_HOLD):
            for overhead in (0.0, 3.0, 5.0, profile.pause_ms / 2):       # the last one is the worst value that the drag still accepts
                n = rl.max_moves(5000, profile, overhead)
                self.assertLessEqual(n, rl.max_moves(5000, profile))
                self.assertLessEqual(self.drag_planned_s(n, profile, overhead), drag.MAX_DEVICE_DRAG_S, (profile.name, overhead, n))
                self.assertLessEqual(rl.check_schedule(zigzag(n), profile, 5000, overhead), rl.limit_ms(5000, overhead))
                # tight: a few more cells of the worst case do not fit any more
                self.assertGreater(rl.scheduled_ms(zigzag(n + 4), profile, overhead), rl.limit_ms(5000, overhead) - rl.ms_per_cell(profile, overhead) * 4)
        self.assertEqual(rl.max_moves(5000, tp.WIFI_HOLD, 6.0), 32)      # the numbers in the help
        self.assertEqual(rl.max_moves(5000, tp.WIFI_HOLD, 3.0), 38)      # the review: about 38 at 3 ms

    def test_device_check_refuses_a_route_that_the_drag_would_refuse(self):
        wifi = tp.WIFI_HOLD
        with self.assertRaises(ValueError) as e:
            rl.check_schedule(zigzag(48), wifi, 5000, 3.0)                # the host check alone passes this route
        self.assertIn('device schedule', str(e.exception))
        rl.check_schedule(zigzag(48), wifi, 5000)
        # the sleeps are counted as the drag counts them (one per MOVE packet, one for the end rest)
        for profile in (tp.WIFI_HOLD, tp.FAST_HOLD):
            points = list(tp.points(zigzag(20), profile))
            self.assertEqual(rl.sleeps_of(zigzag(20), profile), drag.device_chunks(points, profile)[2])

    def test_device_sleep_ms_follows_the_schedule_and_the_self_test(self):
        adb = ['adb', '-s', '10.0.0.5:5555']
        wifi = tp.WIFI_HOLD
        with patch.dict(os.environ, {'TOS_DRAG_SCHEDULE': 'host'}):
            self.assertIsNone(rl.device_sleep_ms(adb, wifi))
        with patch.dict(os.environ, {'TOS_DRAG_SCHEDULE': 'device'}), patch.dict(drag.CHECKED, clear=True):
            self.assertEqual(rl.device_sleep_ms(adb, wifi), 6.0)           # no measurement yet: the worst value the drag accepts
            drag.CHECKED[tuple(adb)] = ('device', 2.5)
            self.assertEqual(rl.device_sleep_ms(adb, wifi), 2.5)           # measured
            drag.CHECKED[tuple(adb)] = ('device', 7.0)                     # above half the pause: drag.py uses the host schedule
            self.assertIsNone(rl.device_sleep_ms(adb, wifi))

    def test_route_flags_with_the_device_limit(self):
        out = spin_one.route_flags(['--first-combos=5+'], tp.WIFI_HOLD, 6.0)
        self.assertEqual(out, ['--first-combos=5+', '--max-moves=32'])
        self.assertEqual(spin_one.route_flags(['--first-combos=5+'], tp.WIFI_HOLD), ['--first-combos=5+', '--max-moves=%d' % rl.max_moves(None, tp.WIFI_HOLD)])

    def test_spin_one_route_flags_keep_the_user_flags(self):
        out = spin_one.route_flags(['--clear-all=f', '--first-combos=5+'], tp.CONSERVATIVE)
        self.assertEqual(out, ['--clear-all=f', '--first-combos=5+', '--max-moves=23'])
        out = spin_one.route_flags(['--first-combos=5+', '--move-time-ms=8000'], tp.FAST_HOLD)
        self.assertEqual(out, ['--first-combos=5+', '--max-moves=%d' % rl.max_moves(8000, tp.FAST_HOLD)])
        self.assertNotIn('--move-time-ms=8000', out)
        with self.assertRaises(ValueError):
            spin_one.route_flags(['--move-time-ms=8000', '--move-time-ms=9000'], tp.CONSERVATIVE)
        # an explicit pin stays a pin: the limit is passed next to it, never instead of it
        self.assertEqual(spin_one.route_flags(['--beam=600', '--max-path=90'], tp.FAST_HOLD)[:2], ['--beam=600', '--max-path=90'])

    def test_spin_sh_accepts_the_move_time_and_prints_the_ladder_lines(self):
        text = (turn.HERE/'spin.sh').read_text(encoding='utf-8')
        self.assertIn("--move-time-ms) pattern='^[1-9][0-9]{3,4}$'", text)
        for word in ('MAX_MOVES=', 'ESCALATE ', 'LADDER_WORK', 'NOT_FOUND'):
            self.assertIn(word, text)

    def test_turn_options_read_the_move_time_and_the_ladder_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = [tmp, '--wave-ref', str(turn.HERE/'fixtures/turn-plain.png'), '--first-combos', '5+']
            a = turn.options(base)
            self.assertEqual((a.move_time, a.ladder), (None, False))          # typed solver flags pin the search
            self.assertEqual(turn.options(base + ['--move-time-ms', '8000']).move_time, 8000)
            with self.assertRaises(ValueError):
                turn.options(base + ['--move-time-ms', '10'])
            # the plan carries its own move time; the command line wins
            plan = Path(tmp)/'plan.json'
            data = json.loads((stage_plan.PLANS/'penance.json').read_text(encoding='utf-8-sig')); data['move_time_ms'] = 7000
            plan.write_text(json.dumps(data), encoding='utf-8')
            self.assertEqual(turn.options([tmp, '--plan', str(plan)]).move_time, 7000)
            self.assertEqual(turn.options([tmp, '--plan', str(plan), '--move-time-ms', '6000']).move_time, 6000)
            # a plan wave: beam and max-path of the plan are the first search, the ladder is on
            b = turn.options([tmp, '--plan', str(plan), '--wave', '1', '--wave-ref', str(turn.HERE/'fixtures/turn-plain.png')])
            self.assertTrue(b.ladder)

    def test_plan_field_move_time_ms_is_optional_and_checked(self):
        data = stage_plan.json.loads((stage_plan.PLANS/'penance.json').read_text(encoding='utf-8-sig'))
        stage_plan.check(data, stage_plan.SCHEMA, 'plan')   # without the field: valid
        for good in (1000, 5000, 60000):
            stage_plan.check({**data, 'move_time_ms': good}, stage_plan.SCHEMA, 'plan')
        for bad in (999, 60001, '5000', 5000.5, None):
            with self.assertRaises(ValueError):
                stage_plan.check({**data, 'move_time_ms': bad}, stage_plan.SCHEMA, 'plan')


if __name__ == '__main__':
    unittest.main()
