"""Work order 59: the saved arena frame fa5.ref.raw (battle 5 wave 4, 2026-12-09) reaches 5+ without extra flags.

Slow tier (real node solver, 15 s). Needs TOS_SHOTS=<main folder>/phone/screenshots; without the frame the tests are skipped.
The limit numbers and flags are in test_ladder.py; the solver ladder itself is in phone/test-ladder.js.
"""
import os
from pathlib import Path
import subprocess
import unittest

import drag
import touch_profile as tp
import turn

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE/'screenshots')
FA5 = SHOTS/'arena-1209/fa5.ref.raw'


@unittest.skipUnless(FA5.is_file(), 'needs the saved arena frame fa5.ref.raw (set TOS_SHOTS to the main screenshots folder)')
class SavedFrame(unittest.TestCase):
    """Arena battle 5 wave 4 (2026-12-09): the default search said routing-failed for --clear-all=f --first-combos=5+."""

    def solve(self, *flags):
        frame = drag.raw_frame(FA5.read_bytes())
        proc = subprocess.run(['node', str(turn.PHONE/'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', *flags],
                              input=turn.frame_input(frame), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=170)
        return proc.returncode, proc.stdout.decode('utf-8')

    def test_five_plus_without_extra_flags(self):
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--search-ms=0')
        self.assertEqual(code, 0, text)
        self.assertIn('ESCALATE', text)
        self.assertIn('CLEAR_ALL=Fire:4/4 ok', text)
        path, labels = turn.parse_plan(code, text, 5)         # the guard of turn.py: at least 5 total combos, a real route
        self.assertGreater(len(path) - 1, 25)                  # the 5+ route is longer than a conservative drag allows

    def test_conservative_limit_gives_no_five_plus_and_says_so(self):
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--max-moves=%d' % tp.max_moves(5000, tp.CONSERVATIVE),
                                '--search-ms=0', '--search-states=1200000')
        self.assertIn('NOT_FOUND after ladder to beam=', text)
        self.assertIn('(work budget used)', text)
        with self.assertRaises(turn.Stop) as stop:
            turn.parse_plan(code, text)
        self.assertIn('ABORT', str(stop.exception))           # turn.py refuses: it never plays a floor it did not reach

    def test_fast_hold_limit_reaches_five_plus(self):
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--max-moves=%d' % tp.max_moves(5000, tp.FAST_HOLD),
                                '--search-ms=0')
        path, labels = turn.parse_plan(code, text, 5)
        self.assertLessEqual(len(path) - 1, tp.max_moves(5000, tp.FAST_HOLD))


if __name__ == '__main__':
    unittest.main()
