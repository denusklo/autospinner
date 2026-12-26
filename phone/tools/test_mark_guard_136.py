"""Issue #136 (review 148 round 2): two rules of the mark guard that had no test (R2-L1), and what "it counts" means for a colour with two handlings in the old answers (R2-L3).
The board `Board` and the fixtures come from test_mark_guard.py. No phone, no model call, no recordings."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import judge_policy
import judge_store
import mark_guard
from test_judge import silent, PHONE
from test_mark_guard import Board, CELL, NO_FLAG, OPEN, dotted, board_answers, turn


class SameCleanRune(unittest.TestCase):
    def test_the_strict_edge_line_holds_against_the_clean_rune_of_the_other_limits(self):
        """One clean rune fails the edge line alone, the other one fails the strong pixels alone. Together they must not let the picture pass: each limit would find a rune that suits it."""
        plain = CELL['clean-water']
        cell = dotted(plain, 14)                                         # against the plain rune: 18 dots over 8 in one edge line, none over 16
        burst = cell.copy()
        burst[30:60, 30:60] = 255                                        # against this one: 900 strong pixels in the middle, and nothing at the edge
        (strong, faint, edge, _), (far, _, clean_edge, _) = (mark_guard.numbers(cell, rune) for rune in (plain, burst))
        self.assertTrue(turn.within_limits(strong) and faint <= mark_guard.MAX_FAINT and edge > turn.CELL_EDGE_LINE, (strong, faint, edge))
        self.assertTrue(not turn.within_limits(far) and clean_edge <= turn.CELL_EDGE_LINE, (far, clean_edge))
        runes = [('water', plain), ('water', burst)]
        self.assertFalse(mark_guard.judge(cell, 'water', 'normal', runes)[0])
        self.assertEqual(mark_guard.judge(cell, 'water', 'normal', [*runes, ('water', cell)]), OPEN)     # ONE clean rune that holds every limit is sufficient


class Counts(Board):
    def test_a_refused_answer_for_equal_pixels_on_another_board_takes_the_word_back(self):
        """The cover half of M3: the cover takes no provisional answer for pixels that have a refused record, on any board, so `decide` must not say that the clean record counts."""
        key, policy = self.judged(2, 0, 'water', ['normal'], confidence=0.95), judge_policy.load()
        self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[key], policy, 'phone'), OPEN)
        run = self.second_capture(change={(n % 6, n // 6): self.SMALL[12 + (n + 7) % 18] for n in range(12, 30)})      # another board: the rows 2 to 4 have other runes, and 2,0 has the same pixels
        other = self.judged_on(run, 2, 0, 'water')
        self.assertFalse(judge_store.same_rune(self.review, key, other, unreadable=True))
        self.assertTrue(judge_store.same_input(self.review, key, other))
        records = judge_store.load(self.review)
        self.assertEqual(judge_store.decide(self.review, records[key], policy, 'phone'), OPEN)           # both are clean
        with patch.object(mark_guard, 'frame_flags', lambda path: {} if str(self.RUN) in str(path) else {(2, 0): 'Water+'}):     # the reader flags the rune on the other board
            ok, why = judge_store.decide(self.review, records[key], policy, 'phone')
            self.assertFalse(ok)
            self.assertIn(f'another provisional answer about this rune (item {other[:12]}) was refused', why)
            rules, _ = self.rules()
            self.assertFalse(rules.covered(self.png(2, 0))[0])                                           # the cover says the same

    def test_it_counts_is_true_for_a_colour_with_two_handlings_in_the_old_answers(self):
        """The user gave the normal Fire two handlings (old answers). The cover then takes no provisional normal Fire. The turn asks the cover for a cell that the reader flags only, and the
        guard refuses such a cell. A cell without a flag is asked at rule b, which has no such rule: so "it counts" is true, and the turn goes on."""
        self.user(3, 3, 'fire', 'normal', handling='unknown')
        key, policy = self.judged(5, 0, 'fire', ['normal'], confidence=0.95), judge_policy.load()
        record = judge_store.load(self.review)[key]
        self.assertEqual(judge_store.decide(self.review, record, policy, 'phone'), OPEN)
        rules, _ = self.rules()
        self.assertFalse(rules.covered(self.png(5, 0))[0])
        found, _ = self.recent(**PHONE)
        said, _ = silent(board_answers.match, found, self.SMALL[5], 5, 0, 'Fire', turn.answer_pixels, flagged=NO_FLAG)
        self.assertIn('named Fire/normal for this cell', said[0])
        self.flags[(5, 0)] = 'Fire#'
        self.assertFalse(judge_store.decide(self.review, record, policy, 'phone')[0])


if __name__ == '__main__':
    unittest.main()
