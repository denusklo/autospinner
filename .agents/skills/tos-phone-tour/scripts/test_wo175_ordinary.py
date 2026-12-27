"""Work order 175 (issues #175 and #168): what turn.ordinary asks about the plain runes of a board on which the owner has set some runes, or on which some runes are locked. Small crops and two recorded boards
(fixtures); no node process, no device.

  SetRunes  a plain rune beside set ones is taken again, and a mark on it still stops (issue #175)
  Light     what is the light of a neighbour and what is a line
  Locked    the ten plain runes beside twenty locked ones are looked at too
"""
import random
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import marks
import special_cells
import test_today_95 as today
import test_wo175_light as light
import turn

LAYOUT = 'wdlwgh wfglhd fhwdlg hwfgdl wlhfgd'.replace(' ', '')   # as on a recorded board six of these runes are, at their place, also saved ones of turn.atlas: 24 are not, so the old look comes from 4 set runes on
LABELS = [turn.NAMES[k] for k in LAYOUT]
EXACT = (1, 4, 5, 10, 11, 14)
REFUSED = (0, 3, 29)   # the plain runes that the old look refuses here: no saved example is near enough
MARKS = (('dotted outline', 'a line along an edge'), ('line', 'a line along an edge'), ('crack', 'a mark or a crack in the middle'))


def cell_at(place):
    return place % 6, place // 6


SAID = {}


def remembered(real):
    """The pixel test REAL of rule a, asked one time for the same picture (these tests ask it for thirty cells of hundreds of boards)."""
    def test(cell, label, gallery, *args, **more):
        key = (real.__name__, cell.tobytes(), label, len(gallery), args, tuple(sorted(more.items())))
        if key not in SAID:
            SAID[key] = real(cell, label, gallery, *args, **more)
        return SAID[key]
    return test


def quiet(case):
    """For one test: the node reader sees nothing on these boards, and there is no eye badge."""
    for target, name, value in ((turn, 'reader_flags', lambda *a, **k: set()), (turn, 'enhanced_letters', lambda *a, **k: {}), (special_cells, 'badges_of', lambda frame: special_cells._no_badges()),
                                (turn, 'tolerant_cell_match', remembered(turn.tolerant_cell_match)), (turn, 'edge_line_ok', remembered(turn.edge_line_ok))):
        patcher = patch.object(target, name, value)
        patcher.start()
        case.addCleanup(patcher.stop)


class SetRunes(unittest.TestCase):
    def setUp(self):
        quiet(self)

    def check(self, board, given=(), labels=LABELS, **more):
        return turn.ordinary(board, labels, turn.atlas(), answers=[], owner={cell_at(i): labels[i] for i in given}, **more)

    @staticmethod
    def draws(count, kept=()):
        """Three draws of COUNT set runes, none of KEPT and none of the six exact ones (with those the board would keep its many inexact cells)."""
        dice = random.Random(175 + count)
        return [sorted(dice.sample([i for i in range(30) if i not in kept and i not in EXACT], count)) for _ in range(3)]

    def test_a_plain_board_passes_with_any_number_of_set_runes(self):
        """Before, 4 set runes and more made the check compare a plain rune with examples of other places: 49 percent of the draws with 8 set runes on 1,008 recorded boards were refused."""
        board = today.board_of_today(LABELS)
        for count in (0, 1, 3, 4, 5, 6, 8, 12, 21):
            for given in self.draws(count, REFUSED):
                with self.subTest(given=given):
                    self.assertEqual(len(self.check(board, given)), 24 - count)
                    if count >= 4:   # the twin: without the pictures of today, the check of before
                        with patch.object(turn, 'today_atlas', return_value={}), self.assertRaisesRegex(turn.Stop, r'^unknown_or_special_cell:0,0$'):
                            self.check(board, given)

    def test_a_mark_on_one_rune_beside_set_runes_stops(self):
        for kind, words in MARKS:
            for place in (0, 14, 19, 29):   # one that the old look refuses, one that is a saved rune, a plain one, one in the bottom row
                board = today.mark(today.board_of_today(LABELS), kind, place)
                for count in (0, 4, 5, 6, 8, 20):
                    for given in self.draws(count, {*REFUSED, place}):
                        with self.subTest(kind=kind, place=place, given=given), self.assertRaisesRegex(turn.Stop, f'^unknown_or_special_cell:{place % 6},{place // 6}(: {words}|$)'):
                            self.check(board, given)

    def test_half_a_line_between_plain_runes_still_stops_beside_set_runes(self):
        """The look with the pictures of today asks for a whole line; the old one saw a part of a line too, when it came. That stays."""
        for place, rows in ((8, slice(5, 50)), (15, slice(30, 60)), (29, slice(20, 65))):
            board = today.board_of_today(LABELS)
            line = turn.tiles(board)[place][rows, 2]
            line[:] = np.clip(line.astype(int) + 23, 0, 255)
            for count in (4, 5, 6, 8):
                for given in self.draws(count, {*REFUSED, place, place - 7, place - 1, place + 5}):   # (no set rune on the side of the line)
                    with self.subTest(place=place, given=given), self.assertRaisesRegex(turn.Stop, f'^unknown_or_special_cell:{place % 6},{place // 6}$'):
                        self.check(board, given)
            self.assertEqual(len(self.check(board)), 24)   # (without a set rune the board is accepted, as before)

    def test_two_halves_of_one_line_are_no_light_of_each_other(self):
        """A faint line over the border of two plain runes, one half on each; also when the owner has set one of the two."""
        board = today.board_of_today(LABELS)
        for place, columns in ((14, 87), (15, 2)):
            line = turn.tiles(board)[place][20:65, columns]
            line[:] = np.clip(line.astype(int) + 23, 0, 255)
        for given in self.draws(5, {*REFUSED, 8, 9, 10, 13, 14, 15, 16, 20, 21, 22}):
            for more, first in (((), 14), ((14,), 15), ((15,), 14)):
                with self.subTest(given=given, more=more), self.assertRaisesRegex(turn.Stop, f'^unknown_or_special_cell:{first % 6},{first // 6}$'):
                    self.check(board, [*given, *more])

    def test_nothing_changes_without_the_pictures_of_today(self):
        """A board that the game draws in another way (one level on every pixel): the old look alone, as before."""
        board = today.board_of_today(LABELS)
        board[board < 255] += 1
        given = self.draws(12, REFUSED)[0]
        with patch.object(turn, 'neighbours_light', side_effect=AssertionError), self.assertRaisesRegex(turn.Stop, r'^unknown_or_special_cell:0,0$'):
            self.check(board, given)
        self.assertEqual(len(self.check(board)), 30)


class Light(unittest.TestCase):
    """turn.neighbours_light with the recorded crops of issue #95: plain runes with the light of a neighbour in them."""
    def test_the_recorded_light_of_a_neighbour(self):
        crops = np.hsplit(cv2.imread(str(turn.HERE / 'fixtures/issue95/lit.png')), 4)
        beside = {14: 13, 1: 0, 8: 9}   # the badge on its left, the burning rune on its left, the shocked rune on its right
        for (place, name, what), cell in zip(today.LIT[:3], crops, strict=False):
            labels = LABELS[:place] + [name] + LABELS[place + 1:]
            board = today.board_of_today(labels)
            cells = turn.tiles(board)
            cells[place][:] = cell
            with self.subTest(what):
                self.assertFalse(turn.neighbours_light(cells, name, place))   # beside plain runes only it is a line
                cells[beside[place]][:] = 90
                self.assertEqual(turn.neighbours_light(cells, name, place), 'fire hazard' not in what)   # the smoke of a burning rune makes 26 pixels of the four lines darker: that stays a stop
                cells[beside[place]][:] = turn.today_atlas()['Fire', beside[place]]   # a plain rune of another colour than the label gives no light either
                self.assertFalse(turn.neighbours_light(cells, name, place))
                self.assertEqual(turn.neighbours_light(cells, name, place, known={cell_at(beside[place]): 'x'}), 'fire hazard' not in what)   # but a known mark on it can

    def lit(self, place, rows, columns, by, special):
        cells = turn.tiles(today.board_of_today(LABELS))
        part = cells[place][rows, columns]
        part[:] = np.clip(part.astype(int) + by, 0, 255)
        for other in special:
            cells[other][:] = 90
        return turn.neighbours_light(cells, LABELS[place], place)

    def test_which_side_and_how_much(self):
        whole = slice(None)
        for rows, columns, straight, corners in ((2, slice(20, 60), 8, (7, 9)), (87, slice(20, 60), 20, (19, 21)), (slice(20, 60), 2, 13, (7, 19)), (slice(20, 60), 87, 15, (9, 21))):   # the edges of the rune at 14
            for other in range(30):
                if other != 14:
                    with self.subTest(rows=rows, columns=columns, special=other):
                        self.assertEqual(self.lit(14, rows, columns, 23, [other]), other in (straight, *corners))
        self.assertTrue(self.lit(14, 2, slice(20, 30), 23, []))        # 10 pixels are no line
        self.assertFalse(self.lit(14, 2, slice(20, 31), 23, []))
        self.assertTrue(self.lit(14, 50, whole, 23, []))               # not at an edge: not asked here (stands_out asks it)
        self.assertTrue(self.lit(0, 40, 40, 23, []))
        for rows, columns in ((2, slice(20, 60)), (slice(20, 60), 2)):   # the first rune of the board: nothing lies above it or on its left, so no light comes from there
            self.assertFalse(self.lit(0, rows, columns, 23, range(1, 30)))

    def test_what_gives_light(self):
        """At least 2,000 pixels that are no plain rune of any colour: the recorded runes with a skull, enhanced ones, and one with an eye badge."""
        for place in (0, 8, 29):
            for (name, at), cell in turn.today_atlas().items():
                if at == place:
                    self.assertFalse(turn.gives_light(cell, place), name)
                    part = cell.copy()
                    part[2:24, 0:90] = 255 - part[2:24, 0:90]      # 1,980 pixels
                    self.assertFalse(turn.gives_light(part, place), name)
                    part[24:26, 0:90] = 255 - part[24:26, 0:90]
                    self.assertEqual(turn.gives_light(part, place), (turn.unlike_today(part, name, place)[0].sum() >= 2000), name)
            for name, cell in [*turn.atlas()[-6:], *turn.enhanced_atlas()]:
                self.assertTrue(turn.gives_light(cell, place), name)
        self.assertTrue(turn.gives_light(turn.today_atlas()['Wood', 8], 8, known={(2, 1)}))

    def test_light_does_not_darken(self):
        """The gold ring of an eye badge covers at most 7 pixels of the four lines; half a dark line has 40."""
        bright = slice(20, 40)
        for dark, answer in ((8, True), (9, False)):
            cells = turn.tiles(today.board_of_today(LABELS))
            cells[8][:] = 90
            line = cells[14][2]
            line[bright] = np.clip(line[bright].astype(int) + 23, 0, 255)
            line[40:40 + dark] = np.clip(line[40:40 + dark].astype(int) - 23, 0, 255)
            self.assertTrue((turn.today_atlas()[LABELS[14], 14][2, 40:49].max(1) >= 32).all())   # (there is room for darker pixels)
            self.assertEqual(turn.neighbours_light(cells, LABELS[14], 14), answer, dark)


class Locked(unittest.TestCase):
    """The recorded planning capture with six locked Wood runes (5/l4 of 2026-12-27) and the one with twenty locked runes."""
    def setUp(self):
        quiet(self)
        notes = {(0, 1): 'Heart', (1, 2): 'Heart', (4, 2): 'Water'}   # its three enhanced runes: the cell classifier is no part of the repository
        patcher = patch.object(turn, 'enhanced_letters', lambda framed, cells: {c: dict(name=notes[c]) for c in cells if c in notes})
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(turn, 'enhanced_describe', lambda cell, note: 'recorded')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.board = marks.board(light.frame('wood6')).copy()
        self.labels = [turn.NAMES[k] for k in 'lfhwfwhdggdgfhfhwhlfdghlfldggw']
        self.locked = marks.find_locked(light.frame('wood6'))

    def check(self, board, locked=None):
        return turn.ordinary(board, self.labels, turn.atlas(), dict(self.locked), answers=[], locked=self.locked if locked is None else locked)

    def test_a_line_or_a_crack_on_a_plain_rune_beside_locked_ones_stops(self):
        """Each locked cell lowered the limits of the two looks before: with 6 of them no look was left on this board, with 20 on no board."""
        self.assertEqual(len(self.check(self.board)), 24)
        for place in (0, 6, 14, 20, 23, 28):
            if cell_at(place) in self.locked or cell_at(place) in ((0, 1), (1, 2), (4, 2)):
                continue
            for kind, words in MARKS:
                board = today.mark(self.board.copy(), kind, place)
                with self.subTest(place=place, kind=kind):
                    with self.assertRaisesRegex(turn.Stop, f'^unknown_or_special_cell:{place % 6},{place // 6}: {words}'):
                        self.check(board)
                    self.assertEqual(len(self.check(board, locked=())), 24)   # the twin: as cells under any other known mark

    def test_the_locked_cells_count_on_no_side(self):
        """The number of locked cells changes no question about the others: the edge look and its form are the ones of the same board without them."""
        asked = []

        def edge(cell, label, gallery, bottom=False, shimmer=False, mask=None):
            asked.append(shimmer)
            return True
        board = today.board_of_today(LABELS)
        with patch.object(turn, 'edge_line_ok', edge):
            for count, form in ((3, {None}), (4, {True}), (12, {True}), (13, {False}), (20, {False})):   # 24 inexact runes: less than 21 are left from 4 on, less than 12 from 13 on
                locked = {cell_at(i): LABELS[i] for i in [i for i in range(30) if i not in EXACT][:count]}
                asked.clear()
                turn.ordinary(board, LABELS, turn.atlas(), locked, answers=[], locked=locked)
                self.assertEqual(set(asked) or {None}, form, count)
                asked.clear()
                turn.ordinary(board, LABELS, turn.atlas(), locked, answers=[])   # the twin: each exempt cell lowers the limit, so no edge is asked
                self.assertEqual(asked, [], count)

    def test_the_glow_in_the_middle_of_a_neighbour(self):
        """The light of a locked rune reaches 26 pixels into the cell beside it, so 6 into the middle (20 to 69) that the look asks about. Only brighter pixels there are its light."""
        board = today.board_of_today(LABELS)
        locked = {cell_at(13): 'Heart'}   # the left neighbour of the rune at 14
        for columns, by, words in ((slice(20, 26), 12, None), (slice(20, 27), 12, 'middle of the rune .30 pixels'), (slice(20, 26), -12, 'middle of the rune .180 pixels')):
            lit = board.copy()
            part = turn.tiles(lit)[14][30:60, columns]
            part[:] = np.clip(part.astype(int) + by, 0, 255)
            with self.subTest(columns=columns, by=by):
                if words is None:
                    self.assertTrue((part.astype(int) - turn.tiles(board)[14][30:60, columns] > 8).any(axis=2).sum() > 100)
                    turn.ordinary(lit, LABELS, turn.atlas(), locked, answers=[], locked=locked)
                    with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:2,2: a mark or a crack in the middle'):
                        turn.ordinary(lit, LABELS, turn.atlas(), locked, answers=[])   # beside any other mark it is a stop
                else:
                    with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:2,2: a mark or a crack in the ' + words):
                        turn.ordinary(lit, LABELS, turn.atlas(), locked, answers=[], locked=locked)


if __name__ == '__main__':
    unittest.main()
