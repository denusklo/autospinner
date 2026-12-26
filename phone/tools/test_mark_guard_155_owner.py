"""Work order 155 round 3 (issue #135; review 155 round 2, M2): the answer that the USER gave himself opens only the rune that he answered.

His answer is not judged by the mark guard: no clean rune, no reader (test_mark_guard.Gate has that). But his word stands for the picture that he saw. Rule b tied it to the live cell with the
strong limits alone (turn.answer_pixels), so a thin frame or a tint that came after his answer was hidden by it. Now the live cell must show the picture of the question inside every pixel limit of
the guard, with the strict edge line on every board (mark_guard.same_picture: the comparison that a provisional answer had already).

  Owner    rule b of turn.ordinary and of turn.enhanced_marks, on the three kinds of board: a mark that came or grew after his answer; a mark that he saw; a newer answer; the words of the stop;
           a picture that cannot be compared.
  Sparks   the price, on recorded captures of ONE board: the sparks of GO and END move, so his answer for a neighbour of them often does not fit the next capture.
No phone, no model call, no recordings: every test runs from the tracked fixtures.
"""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import mark_guard
import review_queue as q
from test_judge import env, silent, EMULATOR, PHONE, ORDINARY
from test_mark_guard import Board, FIXTURES, MARKED, NO_FLAG, OPEN, OUTLINED, dotted, solid, board_answers, special_cells, turn

UNUSED = 'the answer of the user was not used: the live cell is not the picture that the user answered: '
SINCE = '; a mark can have come after the answer of the user'


def tint(cell, size=30):
    """CELL with a block of SIZE x SIZE pixels in its middle, darker by 60: no strong pixel (the threshold is 80), 900 faint ones."""
    out = cell.copy()
    out[20:20 + size, 20:20 + size] = np.clip(out[20:20 + size, 20:20 + size].astype(int) - 60, 0, 255).astype(np.uint8)
    return out


def before_round_3():
    """Rule b before this change, in memory: the strong limits alone tie the answer of the user to the live cell."""
    return patch.object(mark_guard, 'same_picture', lambda cell, question, bottom=False, user=False: OPEN)


class Owner(Board):
    """The plain Water 2,0 of the board: the gallery of the tests does not have its look (`unknown`), so only an answer opens it. The user answers it as a normal Water."""

    def setUp(self):
        super().setUp()
        self.user_says(MARKED, OUTLINED)                                        # the other cells that need an answer have one: his word for weathered runes and outlines too
        self.plain = self.SMALL[2]

    def end(self, picture, state='none', cell=(2, 0), **more):
        """(True, the note) when the cell check takes CELL with PICTURE on it on a board of STATE, else (False, the stop)."""
        try:
            notes, self.said = self.ordinary(unknown=[cell], live={cell: picture}, state=state, **more)
        except turn.Stop as stop:
            self.assertTrue(str(stop).startswith(f'unknown_or_special_cell:{cell[0]},{cell[1]}'), str(stop))
            return False, str(stop)
        note, = [note for note in notes if note.startswith(f'cell {cell[0]},{cell[1]} ')]
        return True, note

    def test_a_mark_that_comes_after_his_answer_is_not_hidden_by_it(self):
        self.assertEqual(self.end(self.plain), (False, 'unknown_or_special_cell:2,0'))                            # no answer: a stop with no words about one
        self.user(2, 0, 'water', 'normal')
        later = {f'a line of {level} levels round the rune': solid(self.plain, level) for level in (9, 12, 40, 79)}
        later.update({'a dotted outline of 40 levels': dotted(self.plain, 40), 'a darker line of 40 levels': solid(self.plain, -40), 'a tint of 900 pixels': tint(self.plain)})
        for state in self.STATES:
            opened, note = self.end(self.plain, state)                                                           # the control: the rune that he answered
            self.assertTrue(opened and 'accepted by rule b (user answered Water/normal for this cell' in note, note)
            for name, now in later.items():
                with self.subTest(mark=name, board=state):
                    self.assertTrue(turn.answer_pixels(now, self.plain), 'the strong limits of rule b alone take it for the rune that he answered')
                    opened, why = self.end(now, state)
                    self.assertFalse(opened, why)
                    self.assertTrue(why.startswith('unknown_or_special_cell:2,0: ' + UNUSED) and why.endswith(SINCE), why)
                    self.assertIn('(limits 45, 40, 14, 400, 10)', why)
        with before_round_3():                                                                                   # the twin: his answer hid each of them
            for name, now in later.items():
                opened, note = self.end(now)
                self.assertTrue(opened and 'accepted by rule b (user answered' in note, (name, note))

    def test_a_mark_that_he_saw_opens_and_one_that_grew_does_not(self):
        """His word stands for the picture: he called the weathered Water 1,0 and the dotted outline 0,3 (32 levels) normal. Those pictures open; the same outline at 64 levels does not."""
        for cell in ((1, 0), (0, 3)):
            opened, note = self.end(self.SMALL[6 * cell[1] + cell[0]], cell=cell)
            self.assertTrue(opened and 'accepted by rule b (user answered' in note, note)
        for name, now in (('the same outline, brighter', dotted(self.SMALL[0], 64)), ('a line in the place of the dots', solid(self.SMALL[0], 32))):
            opened, why = self.end(now, cell=(0, 3))
            self.assertFalse(opened, name)
            self.assertIn(UNUSED, why)

    def test_his_newer_answer_for_the_rune_with_the_frame_opens_it(self):
        """The way out: he answers the question about the new picture. Two answers for one cell of one board: each one stands for its own picture."""
        self.user(2, 0, 'water', 'normal')
        framed = solid(self.plain, 40)
        self.assertFalse(self.end(framed)[0])
        _, (key,) = ask_user.ask(self.second_capture('with-a-frame', change={(2, 0): framed}), ['2,0'], review=self.review)
        q.human_label(self.review, key, dict(base='water', state=['normal'], handling=ORDINARY))
        for picture in (framed, self.plain):
            opened, note = self.end(picture)
            self.assertTrue(opened and 'accepted by rule b (user answered' in note, note)
        self.assertFalse(self.end(solid(self.plain, 79))[0])                    # neither of the two pictures

    def test_the_ornament_under_the_board_moves_and_his_answer_for_a_bottom_rune_still_opens(self):
        """In the bottom row the last rows of a cell show the frame under the board, where an ornament moves (turn.CELL_BOTTOM_BAND). It is no part of the rune."""
        self.user(1, 4, 'water', 'normal')
        rune = self.SMALL[25]
        moved = rune.copy()
        moved[82:88, 10:30] = 255 - moved[82:88, 10:30]                          # 120 pixels of the band (the limit is 140)
        opened, note = self.end(moved, cell=(1, 4))
        self.assertTrue(opened and 'accepted by rule b (user answered' in note, note)
        opened, why = self.end(solid(moved, 40), cell=(1, 4))
        self.assertFalse(opened)
        self.assertIn(UNUSED, why)

    def test_a_refused_provisional_answer_beside_his_is_not_the_reason_of_the_stop(self):
        """His answer wins over a judge answer for the cell (work order 79). When the picture changed, the stop names HIS answer, and the judge answer does not come back in its place."""
        self.judged_on(self.second_capture('judged'), 2, 0, 'water')
        self.user(2, 0, 'water', 'normal')
        opened, why = self.end(solid(self.plain, 40))
        self.assertFalse(opened)
        self.assertTrue(why.startswith('unknown_or_special_cell:2,0: ' + UNUSED), why)
        self.assertNotIn('provisional', why)

    def test_the_word_enhanced_names_an_electric_candidate_only_in_the_picture_that_he_answered(self):
        """turn.enhanced_marks: the reader flags 2,0 as Water^, rule c does not name it, and he called it an enhanced Water."""
        self.user(2, 0, 'water', 'enhanced')

        def marks_of(picture):
            half = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
            half[620:710, 180:270] = picture
            with env(**PHONE), patch.object(special_cells, 'inspect', lambda frame, **kw: [(2, 0, 'Water^')]), patch.object(turn, 'end_spill_marks', lambda frame, flagged: ({}, [])), \
                    patch.object(turn, 'enhanced_letters', lambda framed, cells_: {}):
                return silent(turn.enhanced_marks, half, review=self.review)[0]
        self.assertEqual(marks_of(self.plain)[0], {(2, 0): 'w'})
        found, lines = marks_of(solid(self.plain, 40))
        self.assertEqual(found, {})
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith('cell 2,0: read as Water^, NOT passed to the solver, ' + UNUSED), lines)
        with before_round_3():
            self.assertEqual(marks_of(solid(self.plain, 40))[0], {(2, 0): 'w'})

    def test_a_picture_that_cannot_be_compared_opens_nothing(self):
        self.user(2, 0, 'water', 'normal')
        with env(**PHONE):
            read = lambda **more: silent(board_answers.recent, self.review, similar=turn.answer_pixels, **more)[0]   # noqa: E731
            ask = lambda found: silent(board_answers.match, found, self.plain, 2, 0, 'Water', turn.answer_pixels)    # noqa: E731
            for found in (read(board=self.SMALL), read()):                                                       # rule b, and the 10-minute window
                self.assertTrue(all(np.array_equal(a['question'], self.SMALL[6 * a['row'] + a['col']]) for a in found if not a['provisional']))
                self.assertIn('user answered Water/normal', ask(found)[0][0])
                self.assertEqual(found.changed, {})
                with patch.object(mark_guard, 'numbers', side_effect=RuntimeError('boom')):
                    said, err = ask(found)
                self.assertIsNone(said)
                self.assertEqual(found.changed[(2, 0)], 'the live cell cannot be compared with the picture of the question (RuntimeError: boom)')
                self.assertIn('The answer of the user for cell 2,0 is NOT USED: the live cell cannot be compared', err)
            with patch.object(mark_guard, 'question_cell', side_effect=OSError('gone')):                         # the frame of the question cannot be read for the comparison
                found = read(board=self.SMALL)
            self.assertIsNone(ask(found)[0])
            self.assertEqual(found.changed, {(2, 0): 'the live cell cannot be compared with the picture of the question'})
            self.assertIsNone(ask([dict(a) for a in found])[0])                                                  # a plain list: refused too, with no place for the reason
        with patch.object(mark_guard, 'question_cell', side_effect=OSError('gone')), self.assertRaises(turn.Stop) as stop:   # the cell check stops at the first cell that needs an answer
            self.ordinary(unknown=[(2, 0)])
        self.assertEqual(str(stop.exception), 'unknown_or_special_cell:1,0: the answer of the user was not used: the live cell cannot be compared with the picture of the question')

    def test_his_answer_is_tied_to_the_picture_and_judged_by_nothing_else(self):
        """No clean rune, no reader, no board state, no mask: a cell that the reader flags opens by his word as before."""
        self.user(2, 0, 'water', 'normal')
        with patch.object(mark_guard, 'live', side_effect=AssertionError('judged')), patch.object(mark_guard, 'judge', side_effect=AssertionError('judged')), \
                patch.object(mark_guard, 'verdict', side_effect=AssertionError('judged')), patch.object(mark_guard, 'Clean', side_effect=AssertionError('judged')):
            for state in self.STATES:
                self.assertTrue(self.end(self.plain, state)[0])
            opened, note = self.end(self.plain, flagged=[(2, 0)])
            self.assertTrue(opened and 'accepted by rule b (user answered' in note, note)
        self.assertEqual(self.said, '')                                          # nothing on stderr


class Sparks(unittest.TestCase):
    """Three recorded captures of one unchanged board (fixtures/judge-boards: GO at 5,2, END at 1,3; the picture is unchanged but for the sparks). His answer has no mask, as before: a live cell with
    moving sparks is no proof. So beside GO and END he is asked again more often: the strong limits alone refuse 17 of 36 pairs of a cell and a next capture, the strict line 5 more."""

    def test_beside_go_and_end_the_moving_sparks_can_refuse_his_answer_and_elsewhere_nothing_does(self):
        boards = [turn.tiles(turn.drag.board(cv2.imread(str(FIXTURES / 'judge-boards' / f'goend-09{n}.png')))) for n in (6, 7, 8)]
        marks_ = {(5, 2), (1, 3), (5, 0), (0, 4)}                                # GO, END and two Pandora skulls: exempt cells
        beside = {(x, y) for x in range(6) for y in range(5) for a, b in ((5, 2), (1, 3)) if max(abs(x - a), abs(y - b)) == 1} - marks_
        count = dict.fromkeys(('pairs', 'strong limits', 'and the picture'), 0)
        for asked, live in ((0, 1), (1, 2), (0, 2)):
            for n in range(30):
                cell = n % 6, n // 6
                if cell in marks_:
                    continue
                strong = turn.answer_pixels(boards[live][n], boards[asked][n], n >= 24)
                same = strong and mark_guard.same_picture(boards[live][n], boards[asked][n], n >= 24, user=True)[0]
                if cell not in beside:
                    self.assertTrue(np.array_equal(boards[live][n], boards[asked][n]) and same, cell)            # away from the marks nothing moves
                    continue
                count['pairs'] += 1
                count['strong limits'] += strong
                count['and the picture'] += same
        self.assertEqual(count, {'pairs': 36, 'strong limits': 19, 'and the picture': 14})


if __name__ == '__main__':
    unittest.main()
