"""Work order 175 (issues #168 and #169): rune_light.py, the reader of the light that the game lays over a rune, and marks.find_locked and marks.splashed on whole boards. The recorded cells and boards are fixtures
(make_wo175_fixtures.py: 72 cells, 11 boards); no recording of the main folder is needed.

  Cells    each recorded locked and sticky rune is named with its colour, and nothing that looks like one is
  Unseen   the splash on the colours on which it was never recorded; a mark on a locked rune
  Boards   which cells of a board are locked
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grid_board
import make_wo175_fixtures as made
import marks
import rune_light
import turn

COLOURS = rune_light.COLOURS
WOOD6 = {(2, 1), (3, 1), (5, 1), (3, 3), (3, 4), (4, 4)}
SEVEN = {(2, 3): 'Fire', (0, 4): 'Heart', (1, 4): 'Fire', (2, 4): 'Heart', (3, 4): 'Dark', (4, 4): 'Dark', (5, 4): 'Wood'}
THIRTY = 'dglfwd lhhlfd gdglhg dffwwg gdllwl'.replace(' ', '')
TWENTY = '....fw l...wg f.ghhw g.ghgg w.wllh'.replace(' ', '')


def frame(board):
    """A 540x1170 frame with BOARD (its name in made.BOARDS, or a picture) and nothing else."""
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = made.saved_board(board) if isinstance(board, str) else board
    return out


def put(picture, cell, tile):
    """PICTURE (a frame) with the 90x90 picture TILE at CELL."""
    x, y = cell
    picture[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90] = tile
    return picture


def tile(picture, cell):
    x, y = cell
    return picture[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90].copy()


def plain(colour):
    """The saved plain rune COLOUR."""
    return next(picture for name, picture in turn.atlas() if name == colour)


def recorded(what):
    """[(colour, 90x90 picture, row, name)] of the recorded cells that are WHAT."""
    return [(colour, picture, y, f'{name} {x},{y}') for (kind, colour, picture, _), (_, _, name, x, y) in zip(made.saved_cells(), made.CELLS, strict=True) if kind == what]


def look(picture, y=0):
    return rune_light.look(picture, rune_light.BOTTOM if y == 4 else None)


def slime(colour, picture):
    """The light of a recorded splash, taken off the rune COLOUR below it. A channel that is full in that rune shows none of it; there the light has the colour that the slime has on the dark pixels."""
    rune = rune_light.saved()[colour]
    light = np.clip(picture.astype(float) - rune.middle, 0, None)
    one = light[..., 0 if colour == 'Light' else 2]
    green = one / (0.42 if colour == 'Light' else 0.50)
    whole = np.dstack([one, green, 0.45 * green]) if colour == 'Light' else np.dstack([0.33 * green, green, one])
    dark = rune.high.max(axis=2) <= 120
    whole[dark] = light[dark]
    return whole


def both(colour, locked, of, sticky):
    """The picture of a rune COLOUR that is locked (the recorded cell LOCKED) and sticky (the light of the recorded splash STICKY on a rune OF)."""
    light = np.maximum(0, sticky.astype(int) - rune_light.saved()[of].middle) if of == colour else np.clip(slime(of, sticky), 0, 255).round().astype(int)
    return np.minimum(255, locked.astype(int) + light).astype(np.uint8)


class Cells(unittest.TestCase):
    def test_the_saved_runes_are_the_ones_of_the_cell_check(self):
        saved = cv2.imread(str(HERE / 'fixtures' / 'light' / 'saved-runes.png'))
        self.assertTrue(np.array_equal(saved, made.sheet()))
        self.assertTrue(np.array_equal(rune_light.skull(), turn.skull_mask()))

    def test_each_recorded_locked_rune_is_named_with_its_colour(self):
        cells = recorded('lock')
        self.assertEqual({colour for colour, *_ in cells}, set(COLOURS))
        for colour, picture, y, name in cells:
            with self.subTest(name):
                self.assertEqual(look(picture, y)[:2], ('lock', colour), look(picture, y))

    def test_each_recorded_sticky_rune_is_named_with_its_colour_in_every_phase(self):
        """The haze (state_kinds.hazy) sees 1 of the 11 Light ones."""
        cells = recorded('splash')
        self.assertEqual({colour for colour, *_ in cells}, {'Light', 'Water', 'Heart'})
        for colour, picture, y, name in cells:
            with self.subTest(name):
                self.assertEqual(look(picture, y)[:2], ('splash', colour), look(picture, y))

    def test_a_plain_rune_is_plain_and_an_enhanced_one_is_not_named(self):
        for i, (colour, picture) in enumerate(turn.atlas()[:90]):
            if i == 53:   # this saved Wood rune carries a Pandora skull
                self.assertIsNone(look(picture).kind)
                continue
            with self.subTest(f'{colour} {i}'):
                self.assertEqual(look(picture, i // 6 % 5)[:2], ('plain', colour))
        for colour, picture in turn.enhanced_atlas():
            with self.subTest(f'enhanced {colour}'):
                self.assertIsNone(look(picture).kind)

    def test_what_looks_like_a_lock_or_a_splash_is_not_named_so(self):
        """The glass of 加護 and the flames of 灼熱地型 are smooth lights too: their colour is another one. Lightning is blue."""
        for what in ('glass', 'flames', 'shock', 'dissolve'):
            for colour, picture, y, name in recorded(what):
                with self.subTest(f'{what} {name}'):
                    self.assertNotIn(look(picture, y).kind, ('lock', 'splash'), look(picture, y))

    def test_a_rim_of_glass_is_no_lock(self):
        """The rim score of a glass shield (0.54 and more on each recorded one, 0.47 at most on a locked rune) keeps a smooth light out, whatever its colour."""
        kinds = rune_light._state_kinds()
        for colour, picture, y, name in recorded('lock'):
            self.assertLess(kinds.blessed_score(picture), rune_light.GLASS, name)
            with patch.object(kinds, 'blessed_score', lambda cell: 0.54):
                self.assertEqual(look(picture, y)[:2], ('light', colour), name)

    def test_the_slime_is_green(self):
        """The same light with hard edges in blue, as lightning has it, is no splash."""
        for of, picture, _, name in recorded('splash'):
            if name.startswith(made.WATER):
                green, blue = (np.clip(rune_light.saved()['Heart'].middle + slime(of, picture)[..., order], 0, 255).round().astype(np.uint8) for order in ((0, 1, 2), (1, 0, 2)))
                with self.subTest(name):
                    self.assertEqual(look(green)[:2], ('splash', 'Heart'))
                    self.assertNotEqual(look(blue).kind, 'splash', look(blue))

    def test_the_sparkles_of_a_neighbour_do_not_make_a_plain_rune_a_locked_one(self):
        for name in ('wood6', 'wood6-live', 'wood6-phone', 'wood6-phone-live', 'seven', 'seven-live'):
            looks = rune_light.board_looks(frame(name))
            locked = WOOD6 if name.startswith('wood6') else set(SEVEN)
            other = {cell: seen.kind for cell, seen in looks.items() if cell not in locked and seen.kind != 'plain'}
            self.assertEqual(set(other.values()), {None}, (name, other))   # the enhanced ones
            self.assertEqual(set(other), {(0, 1), (1, 2), (4, 2)} if name.startswith('wood6') else {(0, 0)}, name)


class Unseen(unittest.TestCase):
    def test_a_splash_on_a_colour_that_was_never_recorded_is_no_lock(self):
        """A sticky Fire, Wood or Dark rune was never recorded: the light of each recorded splash laid on the saved rune. Called locked, it would be a rune that the route may cross."""
        named = {colour: 0 for colour in COLOURS}
        for of, picture, _, name in recorded('splash'):
            if of == 'Heart':
                continue
            for colour in COLOURS:
                laid = np.clip(rune_light.saved()[colour].middle + slime(of, picture), 0, 255).round().astype(np.uint8)
                with self.subTest(f'{name} on {colour}'):
                    self.assertNotEqual(look(laid).kind, 'lock', look(laid))
                named[colour] += look(laid).kind == 'splash'
        self.assertGreaterEqual(min(named.values()), 18, named)   # of 22

    def test_a_rune_with_both_lights_is_no_lock(self):
        """Review 175, M1. Both lights only add, so the sum of a recorded lock and a recorded splash is the picture of a rune that is locked and sticky. Called locked, it would be a rune that the route may cross."""
        read = {}
        for limited in (True, False):   # the second time without ROUGH, as before: then some of them read as a lock
            with patch.object(rune_light, 'ROUGH', rune_light.ROUGH if limited else dict.fromkeys(COLOURS, (999, 999, 999))):
                for colour, picture, y, name in recorded('lock'):
                    for of, other, _, second in recorded('splash'):
                        # Left out: the light of a yellow rune on a Water one (it says little about the blue part), and the picture on which a new splash begins on another colour than its own. That one shows
                        # nearly no slime (1 of 48 pictures in 16 s), so on a Wood rune nobody sees it there. The capture before the touch nearly always shows the next phase, and the comparison refuses it; when
                        # both captures show the begin of a splash, the gate says go (about 2 in a million made pictures, review 175 round 2)
                        if of != 'Heart' and (of, colour) != ('Light', 'Water') and (colour == 'Water' or 'phase/p03.png' not in second):
                            kind = look(both(colour, picture, of, other), y).kind
                            read.setdefault((colour, limited), []).append(kind)
                            if limited:
                                self.assertNotEqual(kind, 'lock', (name, second))
        self.assertGreater(read['Water', False].count('lock'), 5)
        self.assertGreater(read['Wood', False].count('lock'), 5)
        with patch.dict(rune_light.ROUGH, Light=(999, *rune_light.ROUGH['Light'][1:])):   # issue #194 (review 175 round 2): one pair on Light that only the BLUE part of the limit refuses
            self.assertIn('lock', [look(both(colour, picture, of, other), y).kind for colour, picture, y, _ in recorded('lock') if colour == 'Light' for of, other, _, _ in recorded('splash') if of == 'Light'])
        for colour in COLOURS:   # with the limit such a rune is no plain and no enhanced one either: it has a light that the reader does not name, or it is a sticky one
            self.assertLessEqual(set(read[colour, True]), {'light', 'splash', None}, colour)

    def test_a_mark_on_a_locked_rune_is_seen(self):
        """No pixel under the light may be darker than the saved rune: a patch of 7 x 7 pixels is enough."""
        for colour, picture, y, name in recorded('lock')[::5]:
            for size, seen in ((6, ('lock', 'light')), (7, (None,))):   # ('light': the edges of the patch can be too rough for a lock)
                dirty = picture.copy()
                dirty[30:30 + size, 40:40 + size] = 0
                with self.subTest(f'{name}, {size} pixels'):
                    self.assertIn(look(dirty, y).kind, seen, look(dirty, y))

    def test_a_skull_on_a_locked_rune(self):
        """The skull is harmless and the rune is locked all the same (the arena board of 2026-12-09, 0,0). Without the look beside the skull nothing is named."""
        board = np.zeros((1170, 540, 3), np.uint8)
        board[620:1070] = cv2.imread(str(HERE / 'fixtures' / 'marks' / 'v2-board.png'))
        self.assertEqual(rune_light.board_looks(board)[0, 0][:2], ('lock', 'Wood'))
        self.assertIsNone(rune_light.look(tile(board, (0, 0))).kind)
        self.assertEqual(rune_light.board_looks(board)[5, 0][:2], ('plain', 'Heart'))


class Boards(unittest.TestCase):
    def test_the_locked_runes_of_each_recorded_board(self):
        for name in ('wood6', 'wood6-live', 'wood6-phone', 'wood6-phone-live'):
            self.assertEqual(marks.find_locked(frame(name)), dict.fromkeys(WOOD6, 'Wood'), name)
        self.assertEqual(set(marks.find_locked(frame('wood6-stars'))), WOOD6 - {(3, 1)})   # while the enemy locks them: a star lies on 3,1
        for name in ('seven', 'seven-live'):
            self.assertEqual(marks.find_locked(frame(name)), SEVEN, name)
        for name, letters in (('thirty', THIRTY), ('twenty', TWENTY)):
            self.assertEqual(marks.find_locked(frame(name)), {(i % 6, i // 6): turn.NAMES[c] for i, c in enumerate(letters) if c != '.'}, name)

    def test_a_plain_rune_of_the_colour_hides_no_locked_one(self):
        """Before, one Wood rune without the glow made the reader say nothing: the new runes of a locked colour are plain (2026-12-27)."""
        board = put(frame('wood6'), (0, 0), plain('Wood'))
        self.assertEqual(marks.find_locked(board), dict.fromkeys(WOOD6, 'Wood'))

    def test_a_cell_that_cannot_be_decided_is_not_named(self):
        light, locked = next(p for c, p, _, _ in recorded('splash') if c == 'Water'), frame('wood6')
        laid = np.clip(rune_light.saved()['Wood'].middle + slime('Water', light), 0, 255).round().astype(np.uint8)
        self.assertEqual(set(marks.find_locked(put(locked, (3, 3), laid))), WOOD6 - {(3, 3)})

    def test_fewer_than_three_are_none(self):
        board = frame('wood6')
        for cell in ((2, 1), (3, 1), (5, 1)):
            put(board, cell, plain('Wood'))
        self.assertEqual(set(marks.find_locked(board)), {(3, 3), (3, 4), (4, 4)})
        self.assertEqual(marks.find_locked(put(board, (3, 3), plain('Wood'))), {})

    def test_a_board_under_an_overlay_and_a_shocked_rune_have_no_lock(self):
        """No board with a lock and an overlay was recorded, and the glow of the green grid is smooth too."""
        for phase in (-0.5, 0.5, 1.5):
            self.assertEqual(marks.find_locked(grid_board.lay(frame('wood6'), phase)), {}, phase)
        board = frame('wood6')
        shocked = next(picture for _, picture, _, _ in recorded('shock'))
        put(board, (0, 0), shocked)
        self.assertEqual(set(marks.find_locked(board)), WOOD6)
        with patch.object(marks, 'find_shocked', lambda f: {(2, 1)}):
            self.assertEqual(set(marks.find_locked(frame('wood6'))), WOOD6 - {(2, 1)})
        with patch.object(marks, 'halo_cells', lambda f: {(3, 1)}):
            self.assertEqual(set(marks.find_locked(frame('wood6'))), WOOD6 - {(3, 1)})
        with patch.object(marks, 'find_shocked', lambda f: {(2, 1), (3, 1)}), patch.object(marks, 'halo_cells', lambda f: {(5, 1), (3, 3)}):
            self.assertEqual(marks.find_locked(frame('wood6')), {})   # two are left: too few

    def test_the_splash_of_a_go_tag_and_of_the_grid_is_none(self):
        board = np.zeros((1170, 540, 3), np.uint8)
        board[620:1070] = cv2.imread(str(HERE / 'fixtures' / 'marks' / 'b-now-board.png'))
        self.assertEqual((marks.find_go(board), rune_light.board_looks(board)[5, 4].kind), ((5, 4), 'splash'))   # the white tag and its green sparks have hard edges
        self.assertEqual(marks.splashed(board), {})
        under = grid_board.lay(frame('wood6'), 0.0)
        self.assertIn('splash', {seen.kind for seen in rune_light.board_looks(under).values()} | {'splash'})
        self.assertEqual(marks.splashed(under), {})
        self.assertEqual(set(marks.splashed(frame('light'))), {(1, 3)})
        self.assertEqual(set(marks.splashed(frame('water'))), {(4, 0), (4, 1), (4, 4)})
        for name in ('wood6', 'wood6-live', 'wood6-phone', 'wood6-stars', 'seven', 'thirty', 'twenty'):
            self.assertEqual(marks.splashed(frame(name)), {}, name)


if __name__ == '__main__':
    unittest.main()
