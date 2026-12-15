"""Work order 89, item 9: a real --max-moves option for spin.sh (spin_one.route_flags) and turn.py. Replay-proven: no device. (The turn.py loop is tested in test_turn.py.)"""
import unittest

import route_limit as rl
import spin_one
import touch_profile as tp
from pathlib import Path

HERE = Path(__file__).resolve().parent


class MaxMoves(unittest.TestCase):
    def test_the_typed_cap_makes_the_route_shorter_and_pins_nothing(self):
        out = spin_one.route_flags(['--first-combos=5+', '--max-moves=40'], tp.FAST_HOLD)
        self.assertEqual(out, ['--first-combos=5+', '--max-moves=40'])
        self.assertEqual(spin_one.route_flags(['--max-moves=500'.replace('500', '127')], tp.FAST_HOLD), ['--max-moves=%d' % min(127, rl.max_moves(None, tp.FAST_HOLD))])
        # the team cap and the typed cap: the smaller wins
        self.assertEqual(spin_one.route_flags(['--max-moves=30'], tp.FAST_HOLD, None, 20), ['--max-moves=20'])
        self.assertEqual(spin_one.route_flags(['--max-moves=30'], tp.FAST_HOLD, None, 50), ['--max-moves=30'])
        # the move time still sets the room, the cap only lowers it
        self.assertEqual(spin_one.route_flags(['--move-time-ms=8000', '--max-moves=40'], tp.FAST_HOLD), ['--max-moves=40'])
        self.assertEqual(spin_one.route_flags(['--max-moves=10'], tp.CONSERVATIVE), ['--max-moves=10'])
        self.assertEqual(spin_one.route_flags(['--max-moves=60'], tp.CONSERVATIVE), ['--max-moves=%d' % rl.max_moves(None, tp.CONSERVATIVE)])   # 23: a cap above the room does nothing

    def test_twice_is_refused(self):
        with self.assertRaises(ValueError):
            spin_one.route_flags(['--max-moves=10', '--max-moves=20'], tp.FAST_HOLD)

    def test_spin_sh_takes_the_option_and_does_not_count_it_as_a_pin(self):
        text = (HERE / 'spin.sh').read_text(encoding='utf-8')
        self.assertIn("--max-moves) pattern='^([1-9]|[1-9][0-9]|1[0-2][0-9])$'", text)
        policy_lines = [line for line in text.splitlines() if '--max-path' in line and 'seen' in line]
        self.assertTrue(all('--max-moves' not in line for line in policy_lines))


if __name__ == '__main__':
    unittest.main()
