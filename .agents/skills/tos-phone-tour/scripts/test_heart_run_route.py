"""Issue #38 (review 89, L8): the replay of heart_run.py compares the flags of a move only. These tests send the 13 recorded moves of run 4 of 地獄級 (gods-night/b, m150 to m163) through the two
parts that it leaves out:
  - the board: the reader on the recorded frame of each move against the letters that the run planned with (mN.board);
  - the route: the flags that the plan gives, through the real planner on the recorded board. The touch-route moves are in test_wo89_heart_run.py (FarmColumns, runs 4 to 7), the others are here.
Read only, no phone. Skipped when the recordings are not there."""
import unittest

import cv2

import heart_run as hr
from test_wo89_heart_run import B, DIVA, pairs, plan_board

NEEDS_108 = 'ABORT=touch-two-phase phase 1 needs 108 of the 100 steps'


@unittest.skipIf(B is None or not (B / 'm163.board').is_file(), 'the recorded run (gods-night/b) is not on this machine')
class RunFour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan = hr.load_plan('diva-hell')
        cls.moves = [(plan, plan['waves'][wave - 1], plan['waves'][wave - 1]['heart']['moves'][index - 1], n) for wave, index, n in pairs(DIVA)]

    def test_the_reader_gives_no_wrong_letter_for_the_board_of_any_move(self):
        unread = {150: 4, 151: 2, 152: 2, 158: 1, 159: 1}   # cells that the reader does not name (brackets, glass, glow): a hand-off, never a letter
        for _, _, move, n in self.moves:
            with self.subTest(move=n):
                rows = [line.split() for line in (B / f'm{n}.board').read_text(encoding='utf-8').splitlines() if line.strip()]
                read = hr.board_letters(cv2.resize(cv2.imread(str(B / f'm{n}.ref.png')), (540, 1170), interpolation=cv2.INTER_AREA))
                self.assertEqual({cell: letter for cell, letter in read.items() if letter is not None and letter != rows[cell[1]][cell[0]]}, {})
                self.assertLessEqual(sum(letter is None for letter in read.values()), unread.get(n, 0))
                if hr.expected_board(move) and n not in unread:
                    self.assertEqual(hr.check_board(read, move), (True, 'the board is the one the cast makes'))

    def test_the_flags_of_the_plan_give_a_route_on_the_recorded_board(self):
        """m152, m154 and m155 were planned with 120 steps. The plan has 100 steps now (m156 took too long), and the two-phase planner cannot charge three columns with them: these three moves of
        the plan stop at the planner. Runs 5 to 7 played them as touch-route moves (columns 0:34,1:34,5:15, then 0:34,1:20,5:34, then 0:34,1:20,5:5)."""
        for plan, wave, move, n in self.moves:
            if move['route'] != 'two-phase':
                continue
            result, bad, points = plan_board(B / f'm{n}.board', hr.planner_flags(plan, wave, move))
            with self.subTest(move=n):
                if n in (152, 154, 155):
                    self.assertIn(NEEDS_108, bad)
                    continue
                self.assertEqual(bad, '')
                self.assertTrue(result.endswith('ok'), result)
                for slot in move['launch']:
                    self.assertGreaterEqual(points[slot - 1], move['target'], f'slot {slot} cannot launch: {points}')


if __name__ == '__main__':
    unittest.main()
