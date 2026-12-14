"""Work order 86 (A), the Python side of --dissolve-later (the solver tests are in phone/test-dissolve-later.js):
spin.sh option pattern, the turn.py option (one move only, never a plan field), the frame mode of autospin.js. No device.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import cv2
import numpy as np

import drag
import stage_plan
import turn

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
AUTOSPIN = ROOT / 'phone/autospin.js'


def solver(frame, *flags):
    proc = subprocess.run(['node', str(AUTOSPIN), '--turn-frame', '--dry', '--raw-board-log', *flags], input=turn.frame_input(frame),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, check=False)
    return proc.returncode, proc.stdout.decode('utf-8')


class Wiring(unittest.TestCase):
    def test_spin_sh_pattern_accepts_cells_and_nothing_else(self):
        text = (HERE / 'spin.sh').read_text(encoding='utf-8')
        m = re.search(r"--dissolve-later\) pattern='([^']+)'", text)
        self.assertTrue(m, 'spin.sh has no --dissolve-later pattern')
        pattern = m.group(1)
        for good in ('5,0', '0,0+3,4', '1,1+2,2+3,3'):
            self.assertTrue(re.fullmatch(pattern, good), good)
        for bad in ('6,0', '5,5', '5', '5,0+', '5,0;ls', '5,0 ', 'l', '5,0+1,1+2,2+3,3+4,4+0,0+1,0'):
            self.assertFalse(re.fullmatch(pattern, bad), bad)
        self.assertRegex(text, 'for k in .*--enhanced-cell --dissolve-later --start')   # a mechanic target is solved alone: the flag is refused next to it

    def test_dissolve_later_is_not_a_stage_plan_field(self):
        # the shocked cell changes every turn: a plan wave cannot hold it (the same reason as --stop-cell)
        self.assertNotIn('dissolve-later', stage_plan.FLAGS)
        with self.assertRaises(ValueError):
            stage_plan.check({'dissolve-later': '5,0'}, stage_plan.SOLVER, 'solver')

    def test_turn_option_holds_for_one_move(self):
        with tempfile.TemporaryDirectory() as d:
            ref = Path(d) / 'ref.png'
            ref.write_bytes(b'\x89PNG')
            base = [d, '--wave-ref', str(ref), '--first-wave-no', 'l']
            a = turn.options(base + ['--dissolve-later', '5,0', '--max-turns', '1'])
            self.assertEqual(a.dissolve_later, '5,0')
            self.assertIn('--first-wave-no=l', a.flags)
            self.assertNotIn('--dissolve-later=5,0', a.flags)   # added per move, from the operator's reading
            self.assertEqual(turn.options(base + ['--dissolve-later', '5,0+1,1', '--max-turns', '1']).dissolve_later, '5,0+1,1')
            self.assertIsNone(turn.options(base).dissolve_later)
            for bad in (['--dissolve-later', '5,0', '--max-turns', '2'], ['--dissolve-later', '6,0', '--max-turns', '1'],
                        ['--dissolve-later', 'l', '--max-turns', '1'], ['--dissolve-later', '5,0+', '--max-turns', '1']):
                with self.assertRaises(ValueError, msg=bad):
                    turn.options(base + bad)

    def test_solver_flags_keep_the_flag_and_take_the_policy(self):
        flags = ['--first-wave-no=l', '--dissolve-later=5,0']
        out = turn.solver_flags(flags, 23, 23, False, {})
        self.assertEqual(out[:2], flags)
        self.assertIn('--combo-policy=auto', out)


class Reader(unittest.TestCase):
    def plain_frame(self):
        frame = np.zeros((1170, 540, 3), np.uint8)
        drag.board(frame)[:] = cv2.imread(str(HERE / 'fixtures/turn-plain.png'))
        return frame

    def test_the_turn_frame_reader_takes_the_flag_and_refuses_a_bad_cell(self):
        frame = self.plain_frame()
        code, text = solver(frame, '--dissolve-later=0,0', '--first-wave-no=w,f,g,l,d,h', '--max-moves=12', '--search-states=300000')
        self.assertIn('DISSOLVE_LATER_CELLS=0,0 ', text)
        self.assertNotIn('--turn-frame only with', text)
        self.assertRegex(text, r'DISSOLVE_LATER_(RESULT|RUNG|STALL)')
        code, text = solver(frame, '--dissolve-later=0,0', '--max-moves=12')   # review 86 round 2: no ban of the colour of the marked rune
        self.assertIn('ABORT=dissolve-later-colour', text)
        code, text = solver(frame, '--dissolve-later=6,0')
        self.assertNotEqual(code, 0)
        self.assertIn('--turn-frame only with', text)


if __name__ == '__main__':
    unittest.main()
