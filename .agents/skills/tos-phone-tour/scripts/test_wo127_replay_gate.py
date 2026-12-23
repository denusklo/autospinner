"""Work order 127: the gate of drag.py on the recorded plans (FIRST_WAVE_NO alone, the 淨化印記 mark under a no-entry sign) and the clean-rune test on every recorded marked rune (replay127.py).
Needs the recordings of the main folder (phone/screenshots, local): without them every test skips (2 tests)."""
import unittest

import replay127

recorded = unittest.skipUnless(replay127.SHOTS is not None, 'the recordings of the main folder are not on this machine')


@recorded
class Gate(unittest.TestCase):
    def test_the_gate_refuses_the_recorded_hand_plans_and_accepts_the_plan_with_the_colour_blocked(self):
        rows = dict(replay127.gate_rows())
        for name in ('p2a', 'p2b'):
            self.assertIn('FIRST_WAVE_NO= alone is not enough', rows[f'gate preset-run/s4/{name} hand plan {name}.txt (FIRST_WAVE_NO=Water alone)'])
            self.assertEqual(rows[f'gate preset-run/s4/{name} plan of the solver with --no-solvable=w and the cells that find_noentry reads'], 'ok')
        self.assertEqual(next(v for k, v in rows.items() if k.startswith('gate daji-yizhuan/c1.ref.raw')), 'ok')
        self.assertIn('is not a clean rune: the rune is dimmed', next(v for k, v in rows.items() if k.startswith('gate gods-night/b/c44-after.png')))

    def test_every_recorded_marked_rune(self):
        rows = dict(replay127.sign_rows())
        self.assertIn('refused as not clean: 3;', rows['gods-night/b: 3 marked cells'])
        self.assertIn('refused as not clean: 0;', rows['daji-yizhuan: 46 marked cells'])


if __name__ == '__main__':
    unittest.main()
