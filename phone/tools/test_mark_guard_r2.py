"""Work order 148 round 2 (issue #125; review 148, M1): the mark guard at the gate.

  Outline   M1 at the gate: a faint outline with a provisional `normal` that passes the real policy of the phone (the reviewer's rig).
  Reader    the reader of rule a is a witness of the guard, on the frame of the question and on the live board.
  Live      the live cell against the cell of the frame of the question: a mark that came after the question.
The rule itself on pictures, the table of the tests of rule a and the first gate tests are in test_mark_guard.py (the board `Board` and the fixtures come from there). The
other files of round 2: test_mark_guard_witness.py and test_mark_guard_subset.py (M2), test_mark_guard_ask.py (M3, L5), test_mark_guard_lows.py (L4, the real reader).
No phone, no model call, no recordings: every test runs from the tracked fixtures.
"""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import judge_store
import mark_guard
from test_judge import env, silent, EMULATOR, PHONE
from test_mark_guard import Board, MARKED, NO_FLAG, OPEN, OUTLINED, PLAIN, dotted, rune, solid, board_answers, special_cells, turn


class Outline(Board):
    """Review 148, M1, at the gate: the reviewer's rig. The cell check of master stops on a faint outline when there is no answer (the edge-line test of rule a). A
    provisional `normal` that is true in colour passes the real policy of the phone. Round 1: rule b took the cell. Now the guard refuses it."""

    def test_with_no_answer_the_cell_check_stops_on_each_outline(self):
        self.user_says(MARKED)
        for col, row, colour in OUTLINED:
            with self.assertRaises(turn.Stop) as stop:
                self.ordinary()
            self.assertEqual(str(stop.exception), f'unknown_or_special_cell:{col},{row}')
            self.user(col, row, colour, 'normal')                                    # the word of the user opens it, as before
        notes, _ = self.ordinary()
        self.assertEqual(sum('accepted by rule b (user answered' in note for note in notes), len(MARKED + OUTLINED))

    def test_a_provisional_normal_does_not_open_an_outline(self):
        import judge_policy
        self.user_says(MARKED)
        for col, row, colour in OUTLINED:
            key = self.judged(col, row, colour, ['normal'], confidence=0.95)
            self.assertEqual(judge_store.base_decide(self.review, judge_store.load(self.review)[key], judge_policy.load(), 'phone'), OPEN, (col, row))   # the colour policy says yes
        for environment in (PHONE, EMULATOR):
            found, _ = self.recent(**environment)
            self.assertEqual([a for a in found if a['provisional']], [], environment)
            self.assertEqual(sorted(found.guard), sorted((c, r) for c, r, _ in OUTLINED))
            rules, _ = self.rules(**environment)
            for col, row, colour in OUTLINED:
                self.assertFalse(rules.covered(self.png(col, row))[0])
        for col, row, colour in OUTLINED:
            with self.assertRaises(turn.Stop) as stop:
                self.ordinary()
            text = str(stop.exception)
            self.assertTrue(text.startswith(f'unknown_or_special_cell:{col},{row}: a provisional answer was refused: mark guard: the picture is not a clean normal {colour} rune'), text)
            self.assertIn('weak pixels in one edge line', text)
            self.user(col, row, colour, 'normal')
        self.assertEqual(judge_store.uses(self.review), [])

    def test_the_two_made_outlines_are_held_by_the_edge_line_alone(self):
        """With the edge limits taken out the guard is the guard of round 1: it lets the dotted and the solid outline count (the hole of M1). The recorded puzzle outline
        (2,3) is also over the strong limits: it stays refused."""
        for col, row, colour in OUTLINED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        with patch.object(turn, 'CELL_EDGE_LINE', 90), patch.object(turn, 'CELL_EDGE_STRONG_LINE', 90):
            found, _ = self.recent()
        self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), [(0, 3), (1, 3)])
        self.assertEqual(sorted(found.guard), [(2, 3)])


class Reader(Board):
    """Round 2: the reader of rule a (special_cells.inspect) is a witness of the guard too, on the frame of the question and on the live board. A provisional answer never
    stands in for the reader."""

    def test_a_cell_that_the_reader_flags_on_the_frame_of_the_question_is_refused(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.flags = {(2, 0): 'Water+'}
        for environment in (PHONE, EMULATOR):
            found, _ = self.recent(**environment)
            self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), [(2, 1), (2, 2), (5, 0)])
            self.assertEqual(found.guard, {(2, 0): 'mark guard: the reader flags the cell on the frame of the question (Water+); a provisional answer never stands in for the reader'})
            rules, _ = self.rules(**environment)
            ok, why = rules.covered(self.png(2, 0))
            self.assertFalse(ok)
            self.assertIn('the reader flags the cell on the frame of the question', why)
            self.assertEqual(silent(rules.covered, self.png(5, 0))[0], OPEN)
        self.flags = {}
        self.assertEqual(self.recent()[0].guard, {})                                   # the same store, the reader flags nothing: every plain answer counts

    def test_a_frame_with_a_puzzle_outline_opens_nothing(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.flags = 'puzzle'
        found, _ = self.recent()
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertEqual(set(found.guard.values()), {'mark guard: the frame of the question shows a puzzle outline; a provisional answer says nothing about it'})

    def test_a_reader_that_gives_no_answer_is_a_refusal(self):
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        with patch.object(mark_guard, 'frame_flags', side_effect=special_cells.Refused('The cell reader failed before touch. No touch.')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertIn('mark guard: the picture cannot be compared (Refused', found.guard[(2, 0)])
        self.assertFalse(rules.covered(self.png(2, 0))[0])

    def test_the_cell_check_does_not_take_a_provisional_answer_for_a_cell_that_the_reader_flags_on_the_live_board(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED)
        with self.assertRaises(turn.Stop) as stop:
            self.ordinary(flagged=[(2, 0)], unknown=PLAIN)
        self.assertEqual(str(stop.exception), 'unknown_or_special_cell:2,0: a provisional answer was refused: mark guard: the reader flags the cell on the live board; '
                                              'a provisional answer never stands in for the reader')
        self.assertEqual(judge_store.uses(self.review), [])                            # the refused answer was not used and not logged
        self.user(2, 0, 'water', 'normal')                                             # the word of the user still opens a cell that the reader flags
        notes, _ = self.ordinary(flagged=[(2, 0)], unknown=PLAIN)
        self.assertIn('cell 2,0 Water: accepted by rule b (user answered', '\n'.join(notes))

    def test_a_caller_that_did_not_ask_the_reader_gets_no_provisional_answer(self):
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        found, _ = self.recent()
        said, err = silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels)
        self.assertIsNone(said)
        self.assertEqual(found.guard[(2, 0)], 'mark guard: the reader was not asked about the live cell; a provisional answer never stands in for the reader')
        self.assertIn('REFUSED: mark guard: the reader was not asked', err)
        self.assertEqual(judge_store.uses(self.review), [])

    def enhanced(self):
        """turn.enhanced_marks on the frame of this store when the reader flags 2,0 as the electric candidate Water^ and rule c does not name it."""
        half = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        with env(**EMULATOR), patch.object(special_cells, 'inspect', lambda frame, **kw: [(2, 0, 'Water^')]), patch.object(turn, 'end_spill_marks', lambda frame, flagged: ({}, [])), \
                patch.object(turn, 'enhanced_letters', lambda framed, cells_: {}):
            return silent(turn.enhanced_marks, half, review=self.review)[0]

    def test_a_provisional_enhanced_never_names_an_electric_candidate(self):
        """Every candidate of turn.enhanced_marks is a cell that the reader flags. The guard of the record is taken out here, so only the live part is left."""
        self.judged(2, 0, 'water', ['enhanced'], confidence=0.95)
        with patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN):
            marks_, lines = self.enhanced()
            self.assertEqual(marks_, {})
            self.assertEqual(lines, ['cell 2,0: read as Water^, NOT passed to the solver, a provisional answer was refused: mark guard: the reader flags the cell on the live board; '
                                     'a provisional answer never stands in for the reader'])
            with patch.object(mark_guard, 'live', lambda cell, question, bottom=False, flagged=None, edge=None, **_: OPEN):      # the twin: without the live part the answer names the cell
                marks_, lines = self.enhanced()
            self.assertEqual(marks_, {(2, 0): 'w'})
        self.user(2, 0, 'water', 'enhanced')                                           # the word of the user names it, as before
        self.assertEqual(self.enhanced()[0], {(2, 0): 'w'})


class Live(Board):
    """Round 2: a provisional answer is a verdict about the picture of the question. Rule b ties it to the live cell with the strong limits alone; the live part of the guard
    (mark_guard.live) holds the faint limit and the edge line between the two pictures too."""

    def setUp(self):
        super().setUp()
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED)

    def test_the_same_picture_opens(self):
        notes, _ = self.ordinary(unknown=[(2, 0)])
        self.assertIn('cell 2,0 Water: accepted by rule b (PROVISIONAL judge answer', '\n'.join(notes))

    def test_a_mark_that_came_after_the_question_is_not_opened(self):
        plain = self.SMALL[2]
        tint = plain.copy()
        tint[20:50, 20:50] = np.clip(plain[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)
        for name, picture, words in (('dotted outline 32', dotted(plain, 32), '18 weak pixels in one edge line'), ('solid line 64', solid(plain, 64), 'weak pixels in one edge line'),
                                     ('a tint of 900 pixels', tint, '0 strong pixels, a patch of 0, 0 in one line, ')):
            with self.subTest(mark=name):
                self.assertTrue(turn.answer_pixels(picture, plain), 'rule b alone (the strong limits) takes the live cell for the picture of the question')
                with self.assertRaises(turn.Stop) as stop:
                    self.ordinary(unknown=[(2, 0)], live={(2, 0): picture})
                text = str(stop.exception)
                self.assertTrue(text.startswith('unknown_or_special_cell:2,0: a provisional answer was refused: mark guard: the live cell is not the picture that the provisional '
                                                'answer was given for'), text)
                self.assertIn(words, text)
        self.assertEqual(judge_store.uses(self.review), [])

    def test_an_answer_of_the_user_stands_for_the_picture_that_he_answered(self):
        """The word of the user wins over the judge answer, and nothing judges it. Until round 3 of work order 155 it also opened an outline that came after it; now the live cell must show the
        picture that he answered, as for a provisional answer (test_mark_guard_155_owner.py has the cases)."""
        self.user(2, 0, 'water', 'normal')
        notes, _ = self.ordinary(unknown=[(2, 0)])
        self.assertIn('cell 2,0 Water: accepted by rule b (user answered', '\n'.join(notes))
        with self.assertRaises(turn.Stop) as stop:
            self.ordinary(unknown=[(2, 0)], live={(2, 0): dotted(self.SMALL[2], 32)})
        self.assertTrue(str(stop.exception).startswith('unknown_or_special_cell:2,0: the answer of the user was not used: the live cell is not the picture that the user answered: '), str(stop.exception))

    def test_the_live_cell_is_compared_with_the_cell_of_the_capture_not_with_the_crop(self):
        """The crop of the item is cut from the doubled frame. Reduced again it has weak differences along the edge with no change at all (here 12 in one line for the plain
        Dark): compared with the crop, the live part would refuse a board that did not change."""
        self.assertTrue(np.array_equal(mark_guard.question_cell(self.frame, 2, 2), self.SMALL[14]))
        crop = cv2.resize(self.TILES[14], (90, 90), interpolation=cv2.INTER_AREA)
        self.assertGreater(mark_guard.numbers(self.SMALL[14], crop)[2], turn.CELL_EDGE_LINE)
        self.assertEqual(mark_guard.live(self.SMALL[14], mark_guard.question_cell(self.frame, 2, 2), flagged=NO_FLAG, rune=rune('dark')), OPEN)

    def test_a_question_frame_that_cannot_be_read_opens_nothing(self):
        with patch.object(mark_guard, 'question_cell', side_effect=OSError('gone')):
            found, _ = self.recent()
        self.assertEqual([a['question'] for a in found if a['provisional']], [None])
        self.assertIsNone(silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG)[0])
        self.assertEqual(found.guard[(2, 0)], 'mark guard: the live cell cannot be compared with the picture of the question')
        for bad in (None, np.zeros((180, 180, 3), np.uint8), self.SMALL[2].astype(np.float32)):
            self.assertFalse(mark_guard.live(bad, self.SMALL[2], flagged=NO_FLAG)[0])
            self.assertFalse(mark_guard.live(self.SMALL[2], bad, flagged=NO_FLAG)[0])
        found, _ = self.recent()
        with patch.object(mark_guard, 'numbers', side_effect=RuntimeError('boom')):
            self.assertIsNone(silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG)[0])
            self.assertIn('mark guard: it cannot run (RuntimeError', found.guard[(2, 0)])


if __name__ == '__main__':
    unittest.main()
