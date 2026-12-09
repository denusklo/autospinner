"""Work order 59: route limit from the move time and the touch profile; the solver escalates by itself inside it.

Offline. The node solver tests are in phone/test-ladder.js (counts of work); this file tests the Python side: the limit
numbers, the plan field and the flag that spin.sh / spin_one.py / turn.py pass. The saved arena frame is in
test_ladder_frame.py (slow tier).
"""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import spin_one
import stage_plan
import touch_profile as tp
import turn


class Limit(unittest.TestCase):
    def test_numbers_for_the_three_profiles(self):
        # about 192 ms per cell conservative, about 38 ms per cell fast-hold (+ 48 ms end hold)
        self.assertAlmostEqual(tp.ms_per_cell(tp.CONSERVATIVE), 192.6, delta=0.1)
        self.assertAlmostEqual(tp.ms_per_cell(tp.FAST_HOLD), 37.7, delta=0.1)
        self.assertEqual(tp.max_moves(None, tp.CONSERVATIVE), 25)
        self.assertEqual(tp.max_moves(5000, tp.CONSERVATIVE), 25)
        self.assertEqual(tp.max_moves(None, tp.FAST_HOLD), 131)
        self.assertEqual(tp.max_moves(None, tp.FAST), 132)
        # the numbers node's test-ladder.js uses
        self.assertEqual((tp.max_moves(None, tp.CONSERVATIVE), tp.max_moves(None, tp.FAST_HOLD)), (25, 131))

    def test_model_matches_the_scheduled_time_of_a_route_with_the_measured_turn_share(self):
        # A route of the limit's length that turns on 71% of its cells (the share measured on saved plans) is scheduled
        # inside the move time. A route that turns on every cell is not: the limit is an average, see touch_profile.
        for profile in (tp.CONSERVATIVE, tp.FAST, tp.FAST_HOLD):
            n = tp.max_moves(5000, profile)
            path, x, y, horizontal, err = [(0, 0)], 0, 0, True, 0.0
            for i in range(n):
                err += tp.TURN_SHARE
                if err >= 1:
                    err -= 1; horizontal = not horizontal      # a turn
                x, y = (x + 1, y) if horizontal else (x, y + 1)
                path.append((x, y))
            turns = sum(1 for p, q, r in zip(path, path[1:], path[2:]) if (q[0]-p[0], q[1]-p[1]) != (r[0]-q[0], r[1]-q[1]))
            self.assertAlmostEqual(turns / (n - 1), tp.TURN_SHARE, delta=0.05)
            with patch.object(tp.layout, 'cell_center', lambda cx, cy: (90 + 180*cx, 1330 + 180*cy)):
                packets = len(list(tp.points(path, profile))) - 1
            self.assertLessEqual(packets * profile.pause_ms, 5000 * 1.03, profile.name)
            self.assertGreaterEqual(packets * profile.pause_ms, 5000 * 0.9, profile.name)

    def test_longer_move_time_longer_route_and_bad_values_refused(self):
        self.assertGreater(tp.max_moves(8000, tp.CONSERVATIVE), tp.max_moves(5000, tp.CONSERVATIVE))
        for bad in (0, 999, 60001, 5000.0, '5000', -1):
            with self.assertRaises(ValueError):
                tp.max_moves(bad, tp.CONSERVATIVE)
        self.assertLessEqual(tp.max_moves(60000, tp.FAST), 999)   # node accepts at most 999

    def test_active_profile_is_used_by_default(self):
        for name, wanted in (('conservative', 25), ('fast', 132), ('fast-hold', 131)):
            with patch.dict(os.environ, TOS_DRAG_PROFILE=name):
                self.assertEqual(tp.max_moves(), wanted, name)

    def test_spin_one_passes_the_limit_and_keeps_the_user_flags(self):
        out = spin_one.route_flags(['--clear-all=f', '--first-combos=5+'], tp.CONSERVATIVE)
        self.assertEqual(out, ['--clear-all=f', '--first-combos=5+', '--max-moves=25'])
        out = spin_one.route_flags(['--first-combos=5+', '--move-time-ms=8000'], tp.FAST_HOLD)
        self.assertEqual(out, ['--first-combos=5+', '--max-moves=%d' % tp.max_moves(8000, tp.FAST_HOLD)])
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

    def test_turn_options_take_the_limit_from_the_command_line_or_the_plan(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, TOS_DRAG_PROFILE='conservative'):
            base = [tmp, '--wave-ref', str(turn.HERE/'fixtures/turn-plain.png'), '--first-combos', '5+']
            self.assertEqual(turn.options(base).max_moves, 25)
            self.assertEqual(turn.options(base + ['--move-time-ms', '8000']).max_moves, tp.max_moves(8000, tp.CONSERVATIVE))
            with patch.dict(os.environ, TOS_DRAG_PROFILE='fast-hold'):
                self.assertEqual(turn.options(base).max_moves, 131)
            with self.assertRaises(ValueError):
                turn.options(base + ['--move-time-ms', '10'])
            # the plan carries its own move time; the command line wins
            plan = Path(tmp)/'plan.json'
            text = (stage_plan.PLANS/'penance.json').read_text(encoding='utf-8-sig')
            import json
            data = json.loads(text); data['move_time_ms'] = 7000
            plan.write_text(json.dumps(data), encoding='utf-8')
            a = turn.options([tmp, '--plan', str(plan)])
            self.assertEqual(a.max_moves, tp.max_moves(7000, tp.CONSERVATIVE))
            b = turn.options([tmp, '--plan', str(plan), '--move-time-ms', '6000'])
            self.assertEqual(b.max_moves, tp.max_moves(6000, tp.CONSERVATIVE))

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
