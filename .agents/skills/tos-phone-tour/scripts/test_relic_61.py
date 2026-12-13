"""Work order 61: the Python side of the three new solver functions: cells where a touch ends the move (--stop-rows,
--stop-cell), the enhanced demand (--first-wave-have-enhanced, --enhanced-cell), and the flags that reach the solver.

The solver tests are in phone/test-touch-ends.js (algorithms) and phone/test-relic-61.js (command line, boards). Here:
the stage plan keys, spin.sh option patterns, turn.merge_mark_cells, and the real Node reader on two frames: the repo fixture
fixtures/turn-plain.png and (with TOS_SHOTS) relic-run/cmd-w3.png, wave 3 with its fifteen enhanced runes. No device.
"""
import os
from pathlib import Path
import re
import subprocess
import unittest

import cv2
import numpy as np

import drag
import stage_plan
import turn

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
W3 = SHOTS / 'relic-run/cmd-w3.png'
AUTOSPIN = ROOT / 'phone/autospin.js'


def solver(frame, *flags):
    """autospin --turn-frame --dry on one native frame (the same call as turn.dry); returns (exit code, text)."""
    proc = subprocess.run(['node', str(AUTOSPIN), '--turn-frame', '--dry', '--raw-board-log', *flags], input=turn.frame_input(frame),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, check=False)
    return proc.returncode, proc.stdout.decode('utf-8')


class PlanAndOptions(unittest.TestCase):
    def test_stage_plan_accepts_the_new_solver_keys(self):
        for key, good, bad in (('first-wave-have-enhanced', 'w,f,g,l,d', 'x'), ('stop-rows', '0,4', '5')):
            self.assertIn(key, stage_plan.FLAGS)
            stage_plan.check({key: good}, stage_plan.SOLVER, 'solver')
            with self.assertRaises(ValueError):
                stage_plan.check({key: bad}, stage_plan.SOLVER, 'solver')
        with self.assertRaises(ValueError):
            stage_plan.check({'stop-rows': '0,1,2,3,4,0'}, stage_plan.SOLVER, 'solver')   # at most five rows

    def test_spin_sh_has_patterns_for_the_new_options(self):
        text = (HERE / 'spin.sh').read_text(encoding='utf-8')
        self.assertIn('--first-wave-have-enhanced', text)
        self.assertIn("--stop-rows) pattern='^[0-4](,[0-4]){0,4}$'", text)
        self.assertIn("--stop-cell|--enhanced-cell) pattern='^[0-5],[0-4](\\+[0-5],[0-4]){0,29}$'", text)
        # the patterns accept what the Node flags accept
        for pattern, good, bad in ((r'^[0-4](,[0-4]){0,4}$', '0,4', '0,5'), (r'^[0-5],[0-4](\+[0-5],[0-4]){0,29}$', '0,2+1,2+2,2', '6,2')):
            self.assertTrue(re.fullmatch(pattern, good))
            self.assertFalse(re.fullmatch(pattern, bad))

    def test_solver_flags_name_the_room_only_when_the_plan_cap_is_smaller(self):
        self.assertEqual(turn.solver_flags(['--first-combos=5+'], 23, 23, False, {}), ['--first-combos=5+', '--max-moves=23'])
        self.assertEqual(turn.solver_flags(['--max-path=16'], 16, 120, True, {}), ['--max-path=16', '--max-moves=16', '--route-room=120', '--ladder', '--combo-policy=auto'])   # work order 70: no explicit target, the plan's max-path is the first search only
        self.assertEqual(turn.solver_flags([], 120, 120, True, {}), ['--max-moves=120', '--ladder', '--combo-policy=auto'])

    def test_merge_mark_cells_adds_enhanced_cells_only_with_the_enhanced_demand(self):
        marks = {(0, 4): 'd', (1, 4): 'd'}
        plain = turn.merge_mark_cells(['--first-combos=5+'], marks)
        self.assertEqual(plain, ['--first-combos=5+', '--mark-cells=0,4:d+1,4:d'])           # unchanged without the demand
        have = turn.merge_mark_cells(['--first-wave-have-enhanced=w,f,g,l,d'], marks)
        self.assertEqual(have, ['--first-wave-have-enhanced=w,f,g,l,d', '--mark-cells=0,4:d+1,4:d', '--enhanced-cell=0,4+1,4'])
        # a cell that the operator typed is extended, not duplicated
        typed = turn.merge_mark_cells(['--first-wave-have-enhanced=w', '--enhanced-cell=0,2'], marks)
        self.assertEqual([f for f in typed if f.startswith('--enhanced-cell=')], ['--enhanced-cell=0,2+0,4+1,4'])
        self.assertEqual(turn.merge_mark_cells(['--first-wave-have-enhanced=w'], {}), ['--first-wave-have-enhanced=w'])


class Reader(unittest.TestCase):
    def plain_frame(self):
        frame = np.zeros((1170, 540, 3), np.uint8)
        drag.board(frame)[:] = cv2.imread(str(HERE / 'fixtures/turn-plain.png'))
        return frame

    def test_the_turn_frame_reader_takes_the_new_flags_and_refuses_bad_ones(self):
        frame = self.plain_frame()
        code, text = solver(frame, '--stop-rows=0,4', '--max-moves=23')
        self.assertEqual(code, 0, text)
        self.assertIn('TOUCH_ENDS_CELLS=0,0 1,0', text)
        self.assertIn('CELL_FLAGS_ROWS=888888|000000|000000|000000|888888', text)
        code, text = solver(frame, '--stop-rows=5')
        self.assertNotEqual(code, 0)
        self.assertIn('--turn-frame only with', text)
        code, text = solver(frame, '--stop-cell=2,3+1,4')
        self.assertEqual(code, 0, text)
        self.assertIn('TOUCH_ENDS_CELLS=2,3 1,4', text)
        # a plain frame has no enhanced rune: the demand is refused at once, in words
        code, text = solver(frame, '--first-wave-have-enhanced=w')
        self.assertIn('ABORT=first-wave-have-enhanced-impossible', text)
        self.assertIn('--enhanced-cell x,y', text)
        # a stop row on a plain turn changes nothing else: no route touches a stop cell before its last step
        code, text = solver(frame, '--stop-rows=0,4', '--max-moves=23')
        path = [tuple(map(int, p.split(','))) for p in re.search(r'\[TOS\] PATH=(.*)', text).group(1).split()]
        self.assertTrue(all(y not in (0, 4) for _, y in path[:-1]), path)

    @unittest.skipUnless(W3.is_file(), 'relic-run frames not found (set TOS_SHOTS)')
    def test_wave_3_frame_the_reader_sees_the_enhanced_runes_it_has_signatures_for(self):
        frame = cv2.resize(cv2.imread(str(W3)), (540, 1170), interpolation=cv2.INTER_AREA)
        # The three enhanced Dark runes read as the electric candidate Water^ in one frame: a known mark (turn.enhanced_marks does it
        # with the classifier; here by hand) gives their colour, --enhanced-cell their identity. Wood has no signature: typed too.
        base = ['--mark-cells=0,4:d+1,4:d+2,4:d', '--max-moves=120']
        code, text = solver(frame, *base, '--first-wave-have-enhanced=w,f,g,l,d')
        enh = re.search(r'ENHANCED_CELLS=(.*?) \(', text).group(1)
        for cell in ('0,1:Fire', '1,1:Fire', '2,1:Fire', '0,3:Light', '1,3:Light', '2,3:Light'):
            self.assertIn(cell, enh, 'the reader marks enhanced Fire and Light by signature: ' + enh)
        # work order 85: this frame carries the race badge on every rune, and a badge rune is an enhanced race rune of its colour (kind race_badge): enhanced Wood is seen through the
        # badge (0,2 1,2 2,2 here) and nowhere else; without the badge there is still no signature for enhanced Wood
        badge_wood = re.search(r'BADGE_CELLS=(.*?) \(', text).group(1)
        wood_cells = {c.split(':')[0] for c in badge_wood.split() if c.endswith(':g')}
        for part in enh.split():
            if part.endswith(':Wood'):
                self.assertIn(part.split(':')[0], wood_cells, 'enhanced Wood only through the race badge')
        self.assertNotIn('no enhanced Wood rune is marked', text)   # work order 85: through the race badge the reader marks enhanced Wood; before, this ABORT was the answer (typed --enhanced-cell below still works)
        code, text = solver(frame, *base, '--enhanced-cell=0,4+1,4+2,4+0,2+1,2+2,2', '--first-wave-have-enhanced=w,f,g,l,d')
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r'FIRST_WAVE_HAVE_ENHANCED_RESULT=Water:\d,Fire:3,Wood:3,Light:3,Dark:3 ok')
        # the plan comes through turn.parse_plan like any other plan: a route and the final dry marker, no refusal
        path, _labels = turn.parse_plan(code, text)
        self.assertGreater(len(path), 1)


if __name__ == '__main__':
    unittest.main()
