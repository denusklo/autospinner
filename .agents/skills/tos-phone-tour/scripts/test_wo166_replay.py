"""Work order 166 (issue #145): the recorded pictures of the first live battle under the green grid 結界地型 (2026-12-26, 15:43 to 16:12): 36 pictures of the recorder of ten boards over the whole pulse of the grid
(make_wo164_grid.BATTLE; the letters were compared by eye with each picture). Read only in the main folder; every test skips without the recordings (the core tests are test_wo166_grid_skull.py). No device.
"""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import grid_board
import make_wo164_grid as made
import marks
import special_cells
import spin_one
import turn

HERE_ARE = made.SHOTS is not None and all((made.SHOTS / name).is_file() for _, _, names in made.BATTLE.values() for name in names)
MODEL = Path(os.environ.get('TOS_CELLS_DATA') or HERE.parents[3] / 'phone' / 'datasets' / 'cells')
SKULLS = {'A': {(0, 0), (5, 0)}, 'B': {(0, 0), (5, 0)}, 'C': {(5, 0), (0, 4)}, 'D': {(0, 0), (5, 0)}, 'E': {(5, 0), (0, 3)}, 'F': {(5, 3)}, 'G': {(0, 2)}, 'H': {(0, 2)}, 'I': {(0, 3)}, 'J': {(5, 0), (0, 3)}}   # by eye
GLOWING = {'D': (0, 0), 'H': (0, 2), 'I': (0, 3)}   # an enhanced rune with a skull: the planning side refused each picture of these boards
NOT_THE_GRID = ('gods-night/b/m39.ref.png', 'commander/look-20261226/3-dialog.png', 'commander/look-20261226/4-title1.png', 'commander/look-20261226/5-title2.png')   # the green beam of 連環光牢, and dialogs over the grid
_kept = {}


def picture(name):
    if name not in _kept:
        _kept[name] = made.frame_of(name)
    return _kept[name].copy()


def names(board):
    return [turn.NAMES[c] for c in made.BATTLE[board][0].replace(' ', '')]


@unittest.skipUnless(HERE_ARE, 'the recordings of the battle of 2026-12-26 are not here')
class Battle(unittest.TestCase):
    def test_the_grid_is_seen_on_every_picture(self):
        phases, bright = [], 0
        for board, (_, _, files) in made.BATTLE.items():
            for name in files:
                with self.subTest(name):
                    raw = picture(name)
                    self.assertEqual(marks.find_overlays(raw), {'grid'})
                    look = grid_board.look(raw)
                    phases.append(look.phase)
                    bright += marks.overlay_scores(raw)['grid_value'] > marks.GRID_VALUE
                    skulls = spin_one.skulls_of(raw)
                    self.assertLessEqual(skulls, SKULLS[board])
                    self.assertIsNone(grid_board.unread(look.frame, names(board), own=set(made.BATTLE[board][1]), skulls=skulls))   # all 30 letters at every phase
        self.assertEqual((len(phases), bright), (36, 4))   # four were not seen: two refused Go, two boards read with the haze
        self.assertLess(min(phases), -0.7)
        self.assertGreater(max(phases), 1.7)

    def test_the_flags_of_the_reader_on_every_picture(self):
        """Review 166, M1: without the grid the cell reader flags one plain rune on ONE of the 36 pictures (a fire share of 0.1803, limit 0.18). spin_one.grid_doubt names it, and the service asks for another one."""
        doubts = {}
        for board, (_, special, files) in made.BATTLE.items():
            for name in files:
                clean, _ = spin_one.take_grid(picture(name))
                flagged = [(x, y, label) for x, y, label in special_cells.inspect(clean) or [] if (x, y) not in special]
                self.assertEqual(spin_one.grid_doubt(picture(name)), flagged, name)
                if flagged:
                    doubts[name.rpartition('/')[0][-4:] + '/' + name.rpartition('/')[2]] = flagged
        self.assertEqual(doubts, {'7329/t003.ref.raw': [(5, 3, 'Light$')]})

    def test_what_is_no_grid(self):
        for name in NOT_THE_GRID:
            if (made.SHOTS / name).is_file():
                with self.subTest(name):
                    self.assertNotIn('grid', marks.find_overlays(picture(name)))

    @unittest.skipUnless((MODEL / 'models/ACTIVE').is_file() or (MODEL / 'model.npz').is_file(), 'no cell model (set TOS_CELLS_DATA): the boards have enhanced runes without a skull')
    def test_each_board_is_an_ordinary_board_with_its_skulls(self):
        gallery = turn.atlas()
        for board, (_, _, files) in made.BATTLE.items():
            raw = picture(files[-1])
            with self.subTest(board):
                clean, grid = spin_one.take_grid(raw)
                dead = spin_one.skulls_of(raw)
                flagged = {(x, y) for x, y, _ in special_cells.inspect(clean) or []}
                given = turn.skull_marks(clean, dead)[0]
                self.assertEqual(given, {(0, 0): 'h'} if board == 'D' else {})   # `Heart+`: only this one is flagged
                self.assertEqual(flagged & dead, set(given))
                notes = turn.ordinary(drag.board(clean), names(board), gallery, dead=dead)
                spin_one.grid_cells(grid, clean, raw, names(board), notes)
                glows = [note for note in notes if 'a Pandora skull on an enhanced rune' in note]
                self.assertEqual([note[5:8] for note in glows], ['%d,%d' % GLOWING[board]] if board in GLOWING else [])

    def test_every_two_pictures_of_one_board(self):
        most, pairs = 0, 0
        for board, (_, _, files) in made.BATTLE.items():
            for first in files:
                for second in files:
                    if first != second:
                        pairs += 1
                        with patch.object(grid_board, 'PULSE_OFF', 30):   # 28.5 levels outside at most: the limit of 40 has room (43.5 before the light was measured over the whole pulse)
                            self.assertIsNone(grid_board.check(picture(first), picture(second)), (first, second))
                        most = max(most, int(np.abs(marks.board(picture(first)).astype(int) - marks.board(picture(second))).max()))
        self.assertGreater(pairs, 100)
        self.assertGreater(most, 60)   # the pulse from its darkest to its brightest moment: more than the limit of the comparison (PULSE_OFF)

    def test_two_runes_that_changed_places_on_every_picture(self):
        least = 10 ** 9
        for board, (text, _, files) in made.BATTLE.items():
            letters = text.replace(' ', '')
            pairs = [((x, y), (x + 1, y)) for y in range(5) for x in range(5)] + [((x, y), (x, y + 1)) for y in range(4) for x in range(6)]
            pairs = [(a, b) for a, b in pairs if letters[a[1] * 6 + a[0]] != letters[b[1] * 6 + b[0]]]
            for n, name in enumerate(files):
                look = grid_board.look(picture(name))
                for a, b in pairs[n::len(files) * 3]:
                    moved = look.frame.copy()
                    one, two = (marks.cell_of(moved[620:1070], *c) for c in (a, b))
                    one[:], two[:] = two.copy(), one.copy()
                    said = grid_board.check(picture(files[n - 1]), grid_board.lay(moved, look.phase))
                    self.assertRegex(said or '', 'pixels changed by more than the pulse', (name, a, b))
                    least = min(least, int(said.split()[0]))
        self.assertGreater(least, 4000)


if __name__ == '__main__':
    unittest.main()
