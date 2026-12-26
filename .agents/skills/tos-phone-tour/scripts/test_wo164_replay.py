"""Work order 164 (issue #145): every recorded picture of a board under the green grid 結界地型 (a sweep of 23,670 pictures of the main folder found them): the ten that measured the grid, three boards of two
battles (make_wo164_grid.FRAMES), and five that did not, one of them a board of a third battle (UNSEEN). Read only in the main folder; every test skips without the recordings (the core tests are
test_wo164_grid.py; the way through the service is bridge/test_grid.py, class Recorded). No device.
"""
from pathlib import Path
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import grid_board
import make_wo164_grid as made
import marks
import special_cells
import spin_one
import test_wo164_grid as core
import turn

BOARDS = [(board, *made.FRAMES[board]) for board in made.FRAMES] + [(board, *made.UNSEEN[board]) for board in made.UNSEEN]
FRAMES = {}
for _board, _, _, _names in BOARDS:
    FRAMES[_board] = FRAMES.get(_board, []) + _names
TEXT = {board: text.replace(' ', '') for board, text, _, _ in BOARDS}
HERE_ARE = made.SHOTS is not None and all((made.SHOTS / name).is_file() for names in FRAMES.values() for name in names)
_kept = {}


def picture(name):
    if name not in _kept:
        _kept[name] = made.frame_of(name)
    return _kept[name].copy()


def names(board):
    return [turn.NAMES[c] for c in TEXT[board]]


@unittest.skipUnless(HERE_ARE, 'the recorded grid boards of the main folder are not here')
class Recorded(unittest.TestCase):
    def test_every_board_is_an_ordinary_board_without_the_grid(self):
        gallery = turn.atlas()
        for board, _, special, files in BOARDS:
            for name in files:
                with self.subTest(name):
                    raw = picture(name)
                    self.assertEqual(marks.find_overlays(raw), {'grid'})
                    flagged = special_cells.inspect(raw) or []
                    self.assertGreaterEqual(len(flagged), 5)   # with the grid: 5 to 12 cells
                    clean, grid = spin_one.take_grid(raw)
                    self.assertTrue(-0.7 < grid.phase < 1.05 and grid.share > 0.94, grid[:2])
                    self.assertEqual(special_cells.inspect(clean), [(3, 2, 'Water^')] if board == 'owner2' else None)   # 3,2 is an enhanced Dark: the electric candidate of any board
                    if not special:
                        lines = turn.ordinary(drag.board(clean), names(board), gallery)
                        self.assertEqual((len(lines), {'rule a' in line for line in lines}), (30, {True}))
                        self.assertEqual(spin_one.grid_cells(grid, clean, raw, names(board), lines), dict(own=set(), skulls=set()))
                    else:
                        for i, (cell, name_) in enumerate(zip(turn.tiles(drag.board(clean)), names(board))):
                            if (i % 6, i // 6) not in special:
                                self.assertTrue(turn.tolerant_cell_match(cell, name_, gallery, bottom=i >= 24), (i % 6, i // 6))
                        dead = {(5, 0)} if board == 'owner2' else {(0, 2), (5, 0)}   # owner2 has a second one at 0,0, under the red frame that our app drew on these native pictures
                        self.assertEqual(spin_one.skulls_of(raw), dead)
                        badges = special_cells.badges_of(clean)
                        self.assertEqual(badges.accepted, {(5, 4): 'd'} if board == 'owner2' else {})
                        for x, y in dead:
                            self.assertIn('Pandora skull', turn.skull_rule(clean, (x, y), names(board)[6 * y + x], turn.tiles(drag.board(clean))[6 * y + x], gallery, badges) or '', (x, y))
                        self.assertIsNone(grid_board.unread(clean, names(board), own=set(special), skulls=dead | {(0, 0)}))

    def test_a_real_mark_painted_on_a_recorded_grid_board_stops_the_plan(self):
        """The marks of the core tests, under the grid (the rune is replaced, the grid of that picture is laid on again) and above it (pasted on the picture as it came)."""
        for board, name in (('first', FRAMES['first'][0]), ('second', FRAMES['second'][1])):
            raw, look = picture(name), grid_board.look(picture(name))
            for n, (mark, (crop, _)) in enumerate(core.MARKS.items()):
                for at, above in ((((5, 1), (0, 3), (4, 0))[n % 3], False), (((2, 2), (3, 3), (1, 1))[n % 3], n % 2 == 0)):
                    shown = raw.copy() if above else look.frame.copy()
                    core.cell(shown, *at)[:] = crop
                    shown = shown if above else grid_board.lay(shown, look.phase)
                    with self.subTest(name, mark=mark, at=at, above=above):
                        self.assertRegex(core.stopped(shown, TEXT[board], mark, at) or 'ACCEPTED', f'{at[0]},{at[1]}|grid_unreadable')
                        self.assertRegex(spin_one.grid_changed(raw, shown, names(board), dict(own=set(), skulls=set())) or 'GO', f'{at[0]},{at[1]}|grid explains only')

    def test_the_pulse_and_nothing_else_between_two_pictures_of_one_board(self):
        most = 0
        for board, files in FRAMES.items():
            for first in files:
                for second in files:
                    self.assertIsNone(grid_board.check(picture(first), picture(second)), (first, second))
                    most = max(most, int(np.abs(marks.board(picture(first)).astype(int) - marks.board(picture(second))).max()))
        self.assertTrue(45 <= most <= 60, most)   # the pulse itself: two pictures of one board differ by up to so many levels
        for first, second in ((FRAMES['first'][0], FRAMES['second'][0]), (FRAMES['second'][1], FRAMES['owner2'][0]), (FRAMES['owner2'][1], FRAMES['first'][0])):
            self.assertRegex(grid_board.check(picture(first), picture(second)), 'pixels changed by more than the pulse')

    def test_a_moved_rune_is_refused_on_every_recorded_picture(self):
        count, least = 0, 10 ** 9
        for board, files in FRAMES.items():
            text = TEXT[board]
            pairs = [((x, y), (x + 1, y)) for y in range(5) for x in range(5)] + [((x, y), (x, y + 1)) for y in range(4) for x in range(6)]
            pairs = [(a, b) for a, b in pairs if text[a[1] * 6 + a[0]] != text[b[1] * 6 + b[0]]]
            for n, name in enumerate(files):
                raw, look = picture(name), grid_board.look(picture(name))
                for a, b in pairs[n::len(files)] if len(files) > 1 else pairs[::2]:   # every pair of the board, on one of its pictures; the board with one picture: every second pair
                    moved = look.frame.copy()
                    one, two = (marks.cell_of(moved[620:1070], *c) for c in (a, b))
                    one[:], two[:] = two.copy(), one.copy()
                    said = grid_board.check(picture(files[n - 1]), grid_board.lay(moved, look.phase))
                    self.assertRegex(said or '', 'pixels changed by more than the pulse', (name, a, b))
                    count, least = count + 1, min(least, int(said.split()[0]))
                if board in ('first', 'second'):   # (what lies above the grid, a skull, does not come back: a dark pixel there is no rune under the light of the grid)
                    self.assertIsNone(grid_board.check(raw, grid_board.lay(look.frame, look.phase)))   # the way there and back changes nothing that counts
        self.assertGreaterEqual(count, 80)
        self.assertGreater(least, 5000)


if __name__ == '__main__':
    unittest.main()
