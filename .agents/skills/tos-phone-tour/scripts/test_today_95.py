"""Issue #95: the look for a line or a crack on one rune, with the plain runes of today at each place of the board (turn.today_atlas, stands_out, ordinary). Small crops only; no recordings, no device."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import board_answers
import special_cells
import turn

LAYOUT = 'wflgdw hfgldh wfgldh wfgdhl wfgdlh'.replace(' ', '')   # none of these 30 is, at its place, also an exemplar of turn.atlas: all 30 are inexact cells
LABELS = [turn.NAMES[k] for k in LAYOUT]
# plain recorded runes with the light of a neighbour in them: (place, colour, what), in the order of fixtures/issue95/lit.png
LIT = ((14, 'Dark', 'the gold ring of the eye badge on its left: 24 pixels of the left edge'), (1, 'Heart', 'the red glow of a fire hazard on its left: 43 pixels of the left edge'),
       (8, 'Dark', 'the lightning of a shocked rune on its right: 60 pixels in 7 of the 9 parts of the right edge'), (24, 'Water', 'a rune with a Pandora skull'))


def board_of_today(labels=LABELS):
    cells = [turn.today_atlas()[name, place] for place, name in enumerate(labels)]
    return np.vstack([np.hstack(cells[n:n + 6]) for n in range(0, 30, 6)]).copy()


def lighter(cell, mask, by):
    cell[mask] = np.clip(cell[mask].astype(int) + by, 0, 255).astype(np.uint8)


def mark(board, kind, place):
    """One faint mark on the rune at PLACE of BOARD: no other limit of the check sees it."""
    cell, mask = turn.tiles(board)[place], np.zeros((90, 90), np.uint8)
    if kind == 'dotted outline':
        mask[4:80:5, 2] = mask[4:80:5, 87] = 1
    elif kind == 'line':
        mask[3] = 1
    else:
        cv2.line(mask, (24, 24), (62, 58), 1, 1)
    lighter(cell, mask > 0, {'dotted outline': 23, 'line': 12, 'crack': -23}[kind])
    return board


class Look(unittest.TestCase):
    def setUp(self):
        for target, name, value in ((turn, 'reader_flags', lambda *a, **k: set()), (turn, 'enhanced_letters', lambda *a, **k: {}), (special_cells, 'badges_of', lambda frame: special_cells._no_badges())):
            patcher = patch.object(target, name, value)   # what the reader says of a faint mark: nothing (no node process here)
            patcher.start()
            self.addCleanup(patcher.stop)

    def check(self, board, labels=LABELS, **more):
        return turn.ordinary(board, labels, turn.atlas(), answers=[], **more)

    def test_each_picture_of_today_is_a_plain_rune_for_the_check_of_before(self):
        self.assertEqual(len(turn.today_atlas()), 180)
        for (name, place), cell in turn.today_atlas().items():
            with self.subTest(name=name, place=place):
                self.assertTrue(turn.tolerant_cell_match(cell, name, turn.atlas()[:-6], bottom=place >= 24))

    def test_a_faint_line_or_crack_on_one_rune_stops_and_the_plain_board_passes(self):
        self.assertEqual(len(self.check(board_of_today())), 30)
        marks, every = (('dotted outline', 0, 'a line along an edge'), ('line', 5, 'a line along an edge'), ('crack', 8, 'a mark or a crack in the middle'), ('dotted outline', 29, 'a line along an edge')), board_of_today()
        for kind, place, words in marks:
            mark(every, kind, place)
            with self.subTest(kind=kind, place=place), self.assertRaisesRegex(turn.Stop, f'^unknown_or_special_cell:{place % 6},{place // 6}: {words}'):
                self.check(mark(board_of_today(), kind, place))
        with patch.object(turn, 'today_atlas', return_value={}):   # without the pictures of today a board with all four marks passed
            self.assertEqual(len(self.check(every)), 30)

    def test_the_light_of_a_neighbour_and_a_skull_are_no_line_and_no_crack(self):
        for (place, name, what), cell in zip(LIT, np.hsplit(cv2.imread(str(turn.HERE / 'fixtures/issue95/lit.png')), 4), strict=True):
            labels = LABELS[:place] + [name] + LABELS[place + 1:]
            board = board_of_today(labels)
            turn.tiles(board)[place][:] = cell
            with self.subTest(what):
                self.assertFalse(turn.as_today(cell, name, place))
                self.assertTrue(any(note.startswith(f'cell {place % 6},{place // 6} {name}') for note in self.check(board, labels)))

    def test_cells_that_are_not_judged_do_not_take_the_look_away(self):
        board = mark(board_of_today(), 'line', 8)
        others = [(i % 6, i // 6) for i in range(18, 26)]
        for x, y in others:
            turn.tiles(board)[6 * y + x][:] = 90   # no plain rune
        for name, more in (('set by the owner', dict(owner={cell: None for cell in others})), ('under a known mark', dict(exempt={cell: 'x' for cell in others}))):
            with self.subTest(name), self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:2,1: a line'):
                self.check(board, **more)

    def test_a_board_that_is_drawn_in_another_way_is_judged_as_before(self):
        board = mark(board_of_today(), 'line', 8)
        board[board < 255] += 1   # no rune is the one of today
        self.assertEqual(len(self.check(board)), 30)

    def test_beside_a_go_or_end_mark_only_a_line_counts(self):
        spill = {(3, 1): 'go', (5, 4): 'end'}   # the sparks reach the middle of a neighbour
        known = dict(exempt={cell: 'x' for cell in spill}, spill=spill)
        self.assertEqual(len(self.check(mark(board_of_today(), 'crack', 8), **known)), 28)
        with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:2,1: a line'):
            self.check(mark(board_of_today(), 'line', 8), **known)

    def test_the_eye_badge_does_not_answer_for_a_rune_that_the_reader_flags(self):
        """The look stops the FIRST rune of the board, so nothing has asked the reader yet. Rule d (the eye badge) must know its flags all the same: before the look such a rune was a stop."""
        badges = special_cells._no_badges()._replace(accepted={(0, 0): LAYOUT[0]})
        board = mark(board_of_today(), 'line', 0)
        with patch.object(special_cells, 'badges_of', lambda frame: badges):
            self.assertIn('accepted by rule d', self.check(board)[0])   # the reader sees no other mark on it: the badge explains the light
            with patch.object(turn, 'reader_flags', lambda *a, **k: {(0, 0)}), self.assertRaisesRegex(turn.Stop, '^unknown_or_special_cell:0,0: a line along an edge'):
                self.check(board)

    def test_a_provisional_answer_does_not_stand_in_for_the_look(self):
        asked = []
        with patch.object(board_answers, 'match', lambda answers, cell, x, y, *a, flagged, **k: asked.append(((x, y), flagged()))), self.assertRaises(turn.Stop):
            self.check(mark(board_of_today(), 'crack', 8))
        self.assertEqual(asked, [((2, 1), True)])


if __name__ == '__main__':
    unittest.main()
