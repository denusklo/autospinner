"""Work order 52 acceptance: replay every saved refusal frame of the arena runs through the real pipeline
(raw frame -> enhanced_marks -> solver dry run -> turn.ordinary). Data from the main folder (TOS_SHOTS, TOS_REVIEW,
TOS_CELLS_DATA); the tests skip when the frames are absent. No device, no touch."""
import os
from pathlib import Path
import subprocess
import unittest

import drag
import turn

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE / 'screenshots')
ARENA = SHOTS / 'arena-task'
LIVE = SHOTS / 'arena-1209'
# Boards that must pass with no user answer: rule a for plain cells, rule c for a confident enhanced rune (g4 has one).
PASS = ('run7/t1', 'run7/t2', 'run7/t3', 'run7/t4', 'run7/t5', 'run9/d1', 'run10/e2', 'run11/g2', 'run11/g4',
        'run12/h1', 'run13/i1', 'run13/i2')
# Boards with an enhanced rune that needs rule b (a fresh answer) or c: run7 t7 passes by rule c with the classifier;
# run8 c2/c3 (enhanced Wood at 1,3, no Wood signature), run9 d3 (enhanced Wood under a skull) and run12 h3 (2,2) need an answer.
ANSWER_OR_ENHANCED = ('run7/t7',)
# Work order 57: arena 5 wave 1 (18 inexact cells, plain board); the edge-line guard refused 1,0 / 3,0 / 1,2 though all was plain.
PASS_1209 = ('z1', 'z1b', 'z1c', 'z1d')
NEED_ANSWER = ('run8/c2', 'run8/c3', 'run9/d3', 'run12/h3')


def replay(name):
    path = (LIVE if name in PASS_1209 else ARENA) / (name + '.ref.raw')
    frame = drag.raw_frame(path.read_bytes())
    marks, lines = turn.enhanced_marks(frame, answers=[])
    cmd = ['node', str(turn.PHONE / 'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', '--first-combos=5+',
           *turn.merge_mark_cells([], marks)]
    result = subprocess.run(cmd, input=turn.frame_input(frame), capture_output=True, timeout=120)
    if result.returncode:
        raise turn.Stop('solver: ' + result.stdout.decode('utf-8', 'replace').strip().splitlines()[-1][:100])
    _, labels = turn.parse_plan(0, result.stdout.decode('utf-8-sig'))
    return turn.ordinary(drag.board(frame), labels, turn.atlas(), answers=[]), lines


class Replay(unittest.TestCase):
    def need(self, names):
        if not all((ARENA / (n + '.ref.raw')).is_file() for n in names):
            self.skipTest('arena-task frames not found (set TOS_SHOTS to the main folder phone/screenshots)')

    def test_plain_boards_pass_without_an_answer(self):
        self.need(PASS)
        for name in PASS:
            with self.subTest(name):
                notes, _ = replay(name)
                self.assertTrue(notes and all('rule a' in n or 'rule c' in n for n in notes), notes)   # no answer was given: never rule b

    def test_arena_1209_plain_board_passes_without_an_answer(self):
        if not all((LIVE / (n + '.ref.raw')).is_file() for n in PASS_1209):
            self.skipTest('arena-1209 frames not found (set TOS_SHOTS to the main folder phone/screenshots)')
        for name in PASS_1209:
            with self.subTest(name):
                notes, _ = replay(name)
                self.assertTrue(len(notes) == 18 and all('rule a' in n for n in notes), notes)

    def test_enhanced_boards_pass_by_rule_c_or_stop_for_an_answer(self):
        self.need(ANSWER_OR_ENHANCED + NEED_ANSWER)
        data = Path(os.environ.get('TOS_CELLS_DATA') or turn.PHONE / 'datasets/cells')
        if data.is_dir():
            for name in ANSWER_OR_ENHANCED:
                with self.subTest(name):
                    notes, _ = replay(name)
                    self.assertTrue(any('rule c' in n for n in notes), notes)
        for name in NEED_ANSWER:     # no fresh answer: strict refusal, never a guess
            with self.subTest(name), self.assertRaises(turn.Stop):
                replay(name)


if __name__ == '__main__':
    unittest.main()
