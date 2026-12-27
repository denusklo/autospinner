"""Issue #38 (review 89, L8): the replay of heart_run.py compares the flags of a move only. These tests send the 13 recorded moves of run 4 of 地獄級 (gods-night/b, m150 to m163) through the two
parts that it leaves out:
  - the board: the reader on the recorded frame of each move against the letters that the run planned with (mN.board);
  - the route: the flags that the plan gives, through the real planner on the recorded board. The touch-route moves from W4 on are in test_wo89_heart_run.py (FarmColumns, runs 4 to 7), the others are here.
Read only, no phone. Skipped when the recordings are not there."""
import unittest

import cv2

import heart_run as hr
from test_wo89_heart_run import B, DIVA, pairs, plan_board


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

    def test_the_two_phase_moves_of_the_plan_give_a_route_on_the_recorded_board(self):
        self.assertEqual([n for _, _, move, n in self.moves if move['route'] == 'two-phase'], [150, 151])
        for plan, wave, move, n in self.moves[:2]:
            result, bad, points = plan_board(B / f'm{n}.board', hr.planner_flags(plan, wave, move))
            with self.subTest(move=n):
                self.assertEqual(bad, '')
                self.assertTrue(result.endswith('ok'), result)
                for slot in move['launch']:
                    self.assertGreaterEqual(points[slot - 1], move['target'], f'slot {slot} cannot launch: {points}')


@unittest.skipIf(B is None or not (B / 'm215.board').is_file(), 'the recorded runs (gods-night/b) are not on this machine')
class TheBank(unittest.TestCase):
    """Issue #163: W2 from move 2 on and W3 are the line of runs 5 to 7. Run 4 planned these moves with 120 steps, and three of them need 108 of the 100 that the plan permits. A move also charges the
    slots of a later one, so the four moves go through the real planner in a row, each with the hearts that the move before left."""
    MOVES = [(2, 2), (2, 3), (2, 4), (3, 1)]
    COLUMNS = {152: [1, 0, 0, 0], 172: [0, 0, 0, 0], 192: [0, 0, 0, 0], 212: [0, 0, 0, 0]}   # which columns of the plan give a route; run 4 needs the second ones on its first board

    def test_each_move_launches_on_the_boards_of_runs_4_to_7(self):
        plan = hr.load_plan('diva-hell')
        for first, columns in self.COLUMNS.items():
            bank, used = (0, 0, 0), []
            for n, (wave_no, index) in enumerate(self.MOVES, first):
                wave = plan['waves'][wave_no - 1]
                move = wave['heart']['moves'][index - 1]
                flags = [f for f in hr.planner_flags(plan, wave, move, bank) if not f.startswith('--touch-cols=')]
                for number, cols in enumerate(move['touch_cols']):
                    result, bad, points = plan_board(B / f'm{n}.board', [*flags, f'--touch-cols={cols}'])
                    if not bad:
                        break
                used.append(number)
                with self.subTest(board=n):
                    self.assertEqual(bad, '')
                    self.assertTrue(result.endswith('ok'), result)
                    for slot in move['launch']:
                        self.assertGreaterEqual(points[slot - 1], move['target'], f'slot {slot} cannot launch: {points}')
                bank = hr.hearts_after(bank, set(move['launch']), points)
            self.assertEqual(used, columns)


if __name__ == '__main__':
    unittest.main()
