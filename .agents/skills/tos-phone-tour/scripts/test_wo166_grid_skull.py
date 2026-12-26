"""Work order 166 (issue #145): what the first live battle under the green grid 結界地型 showed, without a recording. The boards are the fixtures of the tools (450x540, no HUD) with the grid laid over them by
grid_board.lay. No device. The recorded battle itself is in test_wo166_replay.py, the way through the service in bridge/test_grid.py.

  Pulse    the grid is seen at every phase of its pulse (-0.73 to 1.82 in the battle), also where it is as bright as a green beam; the beam is no grid; a moved rune is refused at every phase
"""
from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import grid_board
import marks
import special_cells
import spin_one
import test_wo164_grid as core
import turn
from turn import Stop

sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

GALLERY = core.GALLERY
PHASES = [round(-0.75 + 0.2 * n, 2) for n in range(14)]   # -0.75 to 1.85: a little more than the recorded pulse
_real, _read = special_cells.inspect, {}


def inspect_once(frame, timeout=10, detail=False):
    """The real cell reader with its badge reading, once for each picture (each call starts a node process)."""
    key, place = (sha256(frame.tobytes()).digest(), detail), special_cells._frame_key(frame)
    if key not in _read:
        try:
            _read[key] = _real(frame, 60, detail), special_cells._BADGES.get(place)
        except special_cells.Refused as refused:
            _read[key] = refused, special_cells._BADGES.get(place)
    said, badges = _read[key]
    if badges is not None:
        special_cells._BADGES[place] = badges
    if isinstance(said, Exception):
        raise said
    return said


def frame(board):
    return turn.embed_board(board)   # the frame that turn.ordinary makes of a board: one reading for both


class Once(unittest.TestCase):
    def setUp(self):
        once = patch.object(special_cells, 'inspect', inspect_once)
        once.start()
        self.addCleanup(once.stop)


class Pulse(Once):
    def test_the_saved_light_is_the_one_of_the_whole_pulse(self):
        """The game changes ONE opacity, so the light at phase 0 is the same number of steps at each pixel (3.35: that is how far a board without the grid lies below phase 0). The light of ten pictures up to phase
        0.99 did not hold it at the white lines (2.7 to 3.8), and a plan on the brightest picture was refused on a dark one."""
        low, step, _, _ = grid_board._picture()
        known = step[..., 1] >= 10
        self.assertGreater(int(known.sum()), 100_000)
        fifth, middle, most = np.percentile(low[..., 1][known] / step[..., 1][known], [5, 50, 95])
        self.assertTrue(3.1 < fifth < middle < most < 3.65, (fifth, middle, most))

    def test_the_grid_is_seen_at_every_phase_and_the_board_is_read(self):
        bright = 0
        for name, (board, letters) in core.BOARDS.items():
            for phase in PHASES:
                shown = grid_board.lay(frame(board), phase)
                with self.subTest(name, phase=phase):
                    self.assertEqual(marks.find_overlays(shown), {'grid'})
                    bright += marks.overlay_scores(shown)['grid_value'] > marks.GRID_VALUE
                    found = grid_board.look(shown)
                    self.assertAlmostEqual(found.phase, phase, delta=0.03)
                    self.assertIsNone(grid_board.unread(found.frame, core.names(letters)))
        self.assertGreaterEqual(bright, 4)   # the phases where the green edge is as bright as a beam: there grid_board.on_wood decides

    def test_the_brightest_board_is_an_ordinary_board(self):
        board, letters = core.BOARDS['one']
        shown = grid_board.lay(frame(board), 1.82)
        clean, grid = spin_one.take_grid(shown)
        self.assertIsNone(special_cells.inspect(clean))
        lines = turn.ordinary(drag.board(clean), core.names(letters), GALLERY)
        self.assertEqual({'rule a' in line for line in lines}, {True})
        self.assertEqual(spin_one.grid_cells(grid, clean, shown, core.names(letters), lines), dict(own=set(), skulls=set()))

    def test_a_beam_as_bright_as_the_grid_is_none(self):
        """連環光牢 (gods-night/b/m39; the real picture is in test_wo166_replay.py): bright green lines through the outer rows and columns, a glow beside them, and wood that shows no grid."""
        for name, (board, _) in core.BOARDS.items():
            for wide, strength in ((70, 0.7), (70, 0.8), (70, 1.0), (90, 0.8), (90, 0.9), (90, 1.0)):
                shown = frame(board)
                picture = shown[620:1070].astype(float)
                yy, xx = np.mgrid[:450, :540]
                near = np.minimum(np.minimum(np.abs(xx - 45), np.abs(xx - 495)), np.minimum(np.abs(yy - 45), np.abs(yy - 405)))
                glow = (np.clip(1 - near / wide, 0, 1) * strength)[..., None]
                shown[620:1070] = np.clip(picture * (1 - glow) + glow * np.array([70, 255, 120]), 0, 255).astype(np.uint8)
                scores = marks.overlay_scores(shown)
                with self.subTest(name, wide=wide, strength=strength):
                    self.assertGreaterEqual(min(scores['grid']), marks.GRID_EDGE)   # its green edge alone passes
                    self.assertFalse(grid_board.on_wood(shown))
                    phase = grid_board._phase(marks.board(shown))[0]
                    self.assertTrue(grid_board.PHASES[0] < phase < grid_board.PHASES[1], phase)   # its light reads as a phase of the pulse: only the share of the wood tells it from the grid
                    if scores['grid_value'] > marks.GRID_VALUE:
                        self.assertNotIn('grid', marks.find_overlays(shown))
                        self.assertIsNone(spin_one.take_grid(shown)[1])
                    else:   # a dimmer light is taken for the grid by its edge, as before this order, and stops
                        self.assertEqual((wide, strength), (70, 0.8))
                        with self.assertRaisesRegex(Stop, '^grid_unreadable: '):
                            spin_one.take_grid(shown)

    def test_the_grid_is_there_also_when_a_part_of_the_wood_is_hidden(self):
        """A bright grid behind falling runes: it IS the grid (never a board read with the haze), and the board is not read."""
        shown = grid_board.lay(frame(core.BOARDS['two'][0]), 1.7)
        shown[620:620 + 180] = np.clip(shown[620:620 + 180].astype(int) + 60, 0, 255).astype(np.uint8)
        self.assertGreater(marks.overlay_scores(shown)['grid_value'], marks.GRID_VALUE)
        self.assertTrue(grid_board.seen(shown))
        with self.assertRaisesRegex(Stop, '^grid_unreadable: .*explains only'):
            spin_one.take_grid(shown)

    def test_two_runes_that_changed_places_at_every_phase(self):
        for name, (board, letters) in core.BOARDS.items():
            pairs = [((x, y), (x + 1, y)) for y in range(5) for x in range(5)] + [((x, y), (x, y + 1)) for y in range(4) for x in range(6)]
            pairs = [(a, b) for a, b in pairs if letters[a[1] * 6 + a[0]] != letters[b[1] * 6 + b[0]]]
            for n, live in enumerate(PHASES):
                planning = PHASES[-1 - n]   # the darkest against the brightest, and the other way round
                first = grid_board.lay(frame(board), planning)
                self.assertIsNone(grid_board.check(first, grid_board.lay(frame(board), live)), (name, planning, live))
                for a, b in pairs[n::len(PHASES)]:
                    moved = frame(board)
                    core.cell(moved, *a)[:], core.cell(moved, *b)[:] = core.cell(moved, *b).copy(), core.cell(moved, *a).copy()
                    said = grid_board.check(first, grid_board.lay(moved, live)) or ''
                    self.assertRegex(said, 'pixels changed by more than the pulse', (name, planning, live, a, b))
                    self.assertGreater(int(said.split()[0]), 2000, (name, planning, live, a, b))


if __name__ == '__main__':
    unittest.main()
