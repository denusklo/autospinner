"""Work order 155 (issue #135; review 148 round 2, R2-M1): the board state in the ask flow.

  AskForms   mark_guard.board_form (the pixels of the frame of the question: never looser than rule a on that frame, against the real turn.ordinary) and
             judge_store.decide = rule b on each board state; another answer about the rune; a form that cannot be read.
The rule on pictures is in test_mark_guard_155.py, the gate in test_mark_guard_155_gate.py. No phone, no model call, no recordings.
"""
import random
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import judge_policy
import judge_store
import mark_guard
from test_judge import env, silent, EMULATOR, FAKE, PHONE
from test_mark_guard import Board, INFO, MARKED, OPEN, OUTLINED, PLAIN, board_answers, turn
from test_mark_guard_155 import LOOSE, STATES, Spy


class AskForms(Board):
    """The ask flow (judge_store.decide -> mark_guard.counts): it says what rule b says for the board of the question, on each board state."""

    def frame_of(self, exact, name='made'):
        """A frame whose 30 cells are 30 different pictures, and the gallery of rule a with the first EXACT of them: 30 - EXACT cells are inexact."""
        pictures = []
        for n, picture in enumerate(self.SMALL):
            picture = picture.copy()
            picture[10, 10 + n, 1] ^= 1
            pictures.append(picture)
        half = np.zeros((1170, 540, 3), np.uint8)
        half[620:1070] = np.vstack([np.hstack(pictures[6 * r:6 * r + 6]) for r in range(5)])
        path = self.tmp / f'{name}-{exact}.png'
        cv2.imwrite(str(path), half)
        mark_guard._FORMS.clear()
        mark_guard._GALLERY[:] = pictures[:exact]
        return path

    def test_the_form_of_a_frame_at_the_limits_of_rule_a(self):
        with patch.object(judge_store, 'skipped_cells', lambda path: frozenset()):
            for inexact, expected in ((0, 'strict'), (11, 'strict'), (12, 'shimmer'), (20, 'shimmer'), (21, 'none'), (30, 'none')):
                self.assertEqual(mark_guard.board_form(self.frame_of(30 - inexact)), expected, inexact)

    def test_a_cell_that_a_turn_may_leave_out_does_not_count_for_the_shimmer_form(self):
        """Rule a counts its inexact cells without the exempt ones. The ask flow does not know them: it leaves out each cell that a turn MAY exempt (a mark with its own
        check, the cells of judge_store.skipped_cells, a flag of the reader). 13 inexact cells: the cells 17 to 29."""
        inexact = [(n % 6, n // 6) for n in range(17, 30)]
        for name, skipped, flags, expected in (('nothing is left out', (), {}, 'shimmer'), ('two inexact cells are flagged', (), {inexact[0]: 'Water^', inexact[1]: 'Fire+'}, 'strict'),
                                               ('one is flagged', (), {inexact[0]: 'Water^'}, 'shimmer'), ('flags on exact cells', (), {(0, 0): 'Water^', (1, 0): 'Fire^'}, 'shimmer'),
                                               ('two are cells of the picture readers', inexact[3:5], {}, 'strict'), ('one of each', inexact[3:4], {inexact[0]: 'Water^'}, 'strict'),
                                               ('a puzzle outline', (), 'puzzle', 'strict')):
            with self.subTest(case=name), patch.object(judge_store, 'skipped_cells', lambda path, skipped=skipped: frozenset(skipped)):
                self.flags = flags
                self.assertEqual(mark_guard.board_form(self.frame_of(17, name.replace(' ', '-'))), expected)
        self.flags = {}
        with patch.object(judge_store, 'skipped_cells', side_effect=AssertionError('read')), patch.object(mark_guard, 'frame_flags', side_effect=AssertionError('read')):
            self.assertEqual(mark_guard.board_form(self.frame_of(9, 'whole')), 'none')      # 21 inexact cells: `whole_board` of rule a whatever a turn leaves out
            self.assertEqual(mark_guard.board_form(self.frame_of(19, 'few')), 'strict')     # 11: both forms whatever a turn leaves out
        with patch.object(judge_store, 'skipped_cells', side_effect=ValueError('the marks cannot be read')):
            with self.assertRaises(ValueError):
                mark_guard.board_form(self.frame_of(17, 'unreadable'))
            record = judge_store.load(self.review).get(self.judged(2, 0, 'water', ['normal'], confidence=0.95))
            mark_guard._GALLERY[:] = [picture for _, picture in self.gallery(1)]                 # the frame of the record: 13 inexact cells, and its marks cannot be read
            mark_guard._FORMS.clear()
            self.assertIsNone(mark_guard.question_form(self.review, record))                     # no state: both forms
        self.assertIsNone(mark_guard.question_form(self.review, dict(key='0' * 64)))
        self.assertIsNone(mark_guard.question_form(self.review, None))

    def test_the_form_of_a_frame_is_never_looser_than_the_state_that_rule_a_reads_on_it(self):
        """A property on made boards, against the REAL turn.ordinary: any number of exact cells, any exempt cells (the ask flow sees them as cells that the reader flags),
        labels that are true. The state that rule a gives to rule b (the spy) is never stricter than board_form of the same frame."""
        rng = random.Random(155)
        labels = [INFO[name]['colour'].capitalize() for name in self.NAMES]
        seen = set()
        with patch.object(judge_store, 'skipped_cells', lambda path: frozenset()):
            for case in range(40):
                exact = rng.randint(4, 26)
                path = self.frame_of(exact, f'case{case}')
                tiles = turn.tiles(turn.drag.board(cv2.imread(str(path))))
                order = list(range(30))
                rng.shuffle(order)
                gallery = [(labels[n], tiles[n]) for n in sorted(order[:exact])]
                mark_guard._GALLERY[:] = [picture for _, picture in gallery]
                mark_guard._FORMS.clear()
                exempt = {(n % 6, n // 6): labels[n] for n in rng.sample(range(30), rng.choice((0, 0, 1, 2, 5, 9)))}
                self.flags = {cell: 'Water^' for cell in exempt}
                given = []

                def match(answers, cell, col, row, colour, similar, states=None, flagged=None, edge=None, mask=None):
                    given.append(edge)
                    raise turn.Stop('asked')
                with patch.object(board_answers, 'match', match), patch.object(turn, 'tolerant_cell_match', lambda *a, **k: False):   # each inexact cell goes to rule b
                    try:
                        board = np.vstack([np.hstack(tiles[6 * r:6 * r + 6]) for r in range(5)])
                        turn.ordinary(board, labels, gallery, exempt, answers=[])
                    except turn.Stop:
                        pass
                if not given:
                    continue                                                           # every cell is exact or exempt: rule a asks nothing
                mine = mark_guard.board_form(path)
                seen.add((given[0], mine))
                self.assertLessEqual(LOOSE[mine], LOOSE[given[0]], (case, exact, len(exempt), given[0], mine))
        self.assertTrue({('none', 'none'), ('shimmer', 'shimmer'), ('strict', 'strict')} <= seen, seen)   # no empty proof: each state was met and read the same

    def test_decide_says_what_rule_b_says_on_each_board_state(self):
        asked = MARKED + PLAIN + OUTLINED
        for col, row, colour in asked:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        policy, records = judge_policy.load(), judge_store.load(self.review)
        expected = dict(strict=PLAIN, shimmer=PLAIN, none=PLAIN + OUTLINED[:2])       # 2,3 is a recorded puzzle outline: over the strong limits on every board
        for state in STATES:
            self.board_state(state)                                                   # the frame of the question in the ask flow; the gallery of rule a at the turn
            for environment, klass in ((PHONE, 'phone'), (EMULATOR, 'emulator'), (FAKE, 'fake')):
                with env(**environment):
                    found, _ = silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels, edge=state)
                opened = {(a['col'], a['row']) for a in found if a['provisional']}
                self.assertEqual(opened, {(col, row) for col, row, _ in expected[state]}, (state, klass))
                for col, row, colour in asked:
                    ok, why = judge_store.decide(self.review, records[self.keys[(col, row)]], policy, klass)
                    self.assertEqual(ok, (col, row) in opened, (state, klass, col, row, why))
                    self.assertEqual(why.startswith('mark guard: '), not ok)
        # the state that turn.ordinary reads on these boards is the state that the ask flow read from the frame
        self.user_says(MARKED, OUTLINED[2:])
        for state in STATES:
            self.board_state(state)
            spy = Spy(self)
            try:
                self.ordinary(unknown=PLAIN, state=state)
            except turn.Stop:
                pass
            self.assertEqual(set(spy.verdict), {board_answers.edge_of(state)})
            self.assertEqual(mark_guard.board_form(self.frame), state)

    def test_another_answer_about_the_rune_is_judged_for_the_board_of_the_question_and_equal_pixels_on_another_board_with_both_forms(self):
        """counts(): the witness rule seen from the store. On a board with no edge form the outline 0,3 counts. A second record about the SAME rune (another capture of the
        unchanged board) is judged with the same form: it counts too. A record for EQUAL PIXELS on ANOTHER board is the witness of the cover, which asks both forms: it is
        refused, and then the first answer does not count either (the stricter side: review 148 round 2, R2-L1 b)."""
        self.board_state('none')
        key = self.judged(0, 3, 'water', ['normal'], confidence=0.95)
        policy = judge_policy.load()
        decide = lambda: judge_store.decide(self.review, judge_store.load(self.review)[key], policy, 'phone')   # noqa: E731
        self.assertEqual(decide(), OPEN)
        same = self.second_capture('the-same-board', mark=1)
        self.judged_on(same, 0, 3, 'water')
        self.assertEqual(decide(), OPEN)
        near = (12, 13, 18, 19, 24, 25)                                                  # 0,3 and its neighbours stay: the crop of an item is cut from the doubled frame
        other = self.second_capture('another-board', change={(n % 6, n // 6): self.SMALL[(n + 7) % 30] for n in range(30) if n not in near}, mark=2)
        other_key = self.judged_on(other, 0, 3, 'water')
        self.assertFalse(judge_store.same_rune(self.review, key, other_key))
        self.assertTrue(judge_store.same_input(self.review, key, other_key))
        ok, why = decide()
        self.assertFalse(ok)
        self.assertIn('mark guard: another provisional answer about this rune', why)
        self.assertIn('18 weak pixels in one edge line (limits 45, 40, 14, 400, 10)', why)
        with patch.object(judge_store, 'same_input', lambda review, one, two: False):   # the twin: without the rule for equal pixels the answer counts
            self.assertEqual(decide(), OPEN)

    def test_a_form_that_cannot_be_read_asks_both_forms(self):
        self.board_state('none')
        key = self.judged(0, 3, 'water', ['normal'], confidence=0.95)
        record, policy = judge_store.load(self.review)[key], judge_policy.load()
        self.assertEqual(judge_store.decide(self.review, record, policy, 'phone'), OPEN)
        for broken in (patch.object(mark_guard, 'board_form', side_effect=ValueError('no frame')), patch.object(mark_guard, 'board_form', lambda path: 'whole'),
                       patch.object(mark_guard, 'board_form', lambda path: None)):
            with broken:
                ok, why = judge_store.decide(self.review, record, policy, 'phone')
            self.assertFalse(ok)
            self.assertIn('18 weak pixels in one edge line (limits 45, 40, 14, 400, 10)', why)


if __name__ == '__main__':
    unittest.main()
