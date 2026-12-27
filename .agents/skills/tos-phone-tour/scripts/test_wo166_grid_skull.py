"""Work order 166 (issue #145): what the first live battle under the green grid 結界地型 showed, without a recording. The boards are the fixtures of the tools (450x540, no HUD) with the grid laid over them by
grid_board.lay; the runes with a skull are real crops of 90x90 pixels (make_wo166_fixtures.py). No device. The recorded battle itself is in test_wo166_replay.py, the way through the service in bridge/test_grid.py.

  Pulse    the grid is seen at every phase of its pulse (-0.73 to 1.82 in the battle), also where it is as bright as a green beam; the beam is no grid; a moved rune is refused at every phase
  Skull    rule e of turn.ordinary: a rune with a Pandora skull plays as its colour when the rest of the rune is a saved plain or enhanced one, with or without an eye badge; a skull rune with another
           mark (a shield, ice, a shock, a sign, a lock, thorn, the weathered look, a dark screen) stops, recorded or painted; what the solver gets for a glowing rune that the reader flags
"""
from functools import lru_cache
from hashlib import sha256
import inspect
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import grid_board
import make_wo166_fixtures as made
import marks
import special_cells
import spin_one
import test_wo164_grid as core
import turn
from turn import Stop

sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))
import state_kinds  # noqa: E402

import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

GALLERY, NAME = core.GALLERY, turn.NAMES
PHASES = [round(-0.75 + 0.2 * n, 2) for n in range(14)]   # -0.75 to 1.85: a little more than the recorded pulse
RUNES = dict(zip((name for name, *_ in made.SKULLS), np.hsplit(cv2.imread(str(HERE / 'fixtures' / 'wo166' / 'skull-runes.png')), len(made.SKULLS))))
LETTER = {name: letter for name, letter, *_ in made.SKULLS}
PLAYS = [name for name, _, look, *_ in made.SKULLS if look in ('enhanced', 'badge')]
OTHER_MARK = [name for name in RUNES if name not in PLAYS]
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


def with_rune(board, at, crop):
    shown = frame(board)
    core.cell(shown, *at)[:] = crop
    return shown


@lru_cache(maxsize=1)
def skull_layer():
    """(keep, add): what a Pandora skull does to the rune under it, seen = rune * keep + add. From the six saved runes with a skull and the plain ones (turn.atlas): 18 equations for 4 numbers a pixel."""
    plain, marked = GALLERY[:-6], GALLERY[-6:]
    pairs = [(min((g for k, g in plain if k == name), key=lambda g: int((turn.cell_difference(cell, g)[:40, :40] > 24).sum())), cell) for name, cell in marked]
    rune, seen = (np.stack([p[i] for p in pairs]).astype(float) for i in (0, 1))
    middle, middle_seen = rune.mean(0), seen.mean(0)
    keep = np.clip(((rune - middle) * (seen - middle_seen)).sum((0, 3)) / np.maximum(((rune - middle) ** 2).sum((0, 3)), 1), 0, 1)[..., None]
    return keep, middle_seen - middle * keep


def with_skull(crop):
    keep, add = skull_layer()
    return np.clip(crop * keep + add, 0, 255).round().astype(np.uint8)


def taken(shown, letters, at, among='wfgldh'):
    """The letters (of AMONG) with which the planning side takes the rune at the cell AT of SHOWN (a frame), as spin_one._run goes: what the reader flags goes to the solver as a mark or the solver
    stops, and then turn.ordinary judges the solver's letters. '' = it stops."""
    dead, i, out, where = spin_one.skulls_of(shown), at[1] * 6 + at[0], '', f'{at[0]},{at[1]}'
    try:
        clean, _ = spin_one.take_grid(shown)
    except Stop as stop:   # neither the hue nor the symbol reads the cell: it stops before the search
        assert f': {where} (' in str(stop), stop
        return ''
    flags = {(x, y): label for x, y, label in special_cells.inspect(clean) or []}
    given = {**turn.skull_marks(clean, dead)[0], **turn.enhanced_marks(clean)[0]}
    for letter in among if at not in flags else given.get(at, ''):
        try:
            turn.ordinary(drag.board(clean), core.names(letters[:i] + letter + letters[i + 1:]), GALLERY, dead=dead)
        except Stop as stop:
            assert where in str(stop), stop
        else:
            out += letter
    return out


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

    def test_a_phase_that_no_picture_has(self):
        """A grid that fades in is not the bright grid (its edge is dim). One that is brighter than any recorded one is seen, and stops: never a board read with the haze."""
        board = core.BOARDS['plain'][0]
        self.assertFalse(grid_board.on_wood(frame(board)))   # no grid at all: the wood fits the model, at phase -3.4
        self.assertFalse(grid_board.on_wood(grid_board.lay(frame(board), -1.6)))
        shown = grid_board.lay(frame(board), 2.6)
        self.assertGreater(marks.overlay_scores(shown)['grid_value'], marks.GRID_VALUE)
        self.assertTrue(grid_board.seen(shown))
        with self.assertRaisesRegex(Stop, '^grid_unreadable: .*fades in or out'):
            spin_one.take_grid(shown)

    def test_a_pixel_above_the_pulse_and_one_below_it(self):
        """A small change of 12x12 pixels on one rune, brighter and darker: both lie outside the pulse, at the dark and at the bright moment."""
        board = core.BOARDS['plain'][0]
        for planning, live in ((-0.7, 1.7), (1.7, -0.7), (0.2, 0.5)):
            first = grid_board.lay(frame(board), planning)
            for name, level in (('brighter', 255), ('darker', 0)):
                changed = frame(board)
                core.cell(changed, 2, 2)[20:32, 40:52] = level
                with self.subTest(name, planning=planning, live=live):
                    self.assertRegex(grid_board.check(first, grid_board.lay(changed, live)) or '', 'pixels changed by more than the pulse of the grid explains, in the cells 2,2')

    def test_a_typed_plan_takes_the_dim_grid_only(self):
        """Review 166, M3: the rules of `drag.py --overlay grid` for what the haze hides were measured on the grid up to GRID_VALUE. Off the route a real mark passed on a brighter one."""
        board, letters = core.BOARDS['plain']
        path, text = [(0, 0), (1, 0)], core.plan_text(letters)
        for phase, typed in ((0.2, True), (1.7, False)):
            shown = grid_board.lay(frame(board), phase)
            with self.subTest(phase=phase):
                self.assertEqual((marks.overlay_scores(shown)['grid_value'] > marks.GRID_VALUE, 'grid' in marks.find_overlays(shown)), (not typed, True))
                self.assertEqual('grid' in marks.typed_overlays(shown), typed)
                ignored, line = drag.overlay_ignored(shown, 'grid', text, path)
                self.assertEqual((bool(ignored), 'the board comparison stays on all cells' in line), (typed, not typed), line)
                gate = special_cells.PreTouch.__new__(special_cells.PreTouch)   # only what _overlay_cells reads: no picture test of the gate stands before it for a bright grid
                gate.overlay, gate.overlay_keep, gate.replaced, gate.letters, gate._flagged, gate.notes = 'grid', {(0, 0), (1, 0), (2, 0)}, set(), special_cells.plan_letters(text), [], []
                nothing = type('Found', (), dict(go=None, end=None, cells={}))()
                if typed:
                    self.assertEqual(gate._overlay_cells(shown, set(), nothing, nothing), set())
                else:
                    with self.assertRaisesRegex(special_cells.Refused, 'the green grid is at the bright part of its pulse .*Capture again'):
                        gate._overlay_cells(shown, set(), nothing, nothing)

    def test_a_plain_rune_that_the_reader_flags(self):
        """Review 166, M1: `Light$` on a plain Light rune. spin_one.grid_doubt names it (the service then asks for another picture); a real mark, an enhanced rune and a board without the grid are none."""
        board, letters = core.BOARDS['plain']
        self.assertEqual(letters[6 + 4], 'l')
        shown = frame(board)
        cell = core.cell(shown, 4, 1)
        cell[..., 1] = (cell[..., 1] * 0.95).astype(np.uint8)   # the saved rune still, by the limits of rule a
        self.assertEqual(special_cells.inspect(shown), [(4, 1, 'Light$')])
        for phase in (-0.7, 0.4, 1.7):
            self.assertEqual(spin_one.grid_doubt(grid_board.lay(shown, phase)), [(4, 1, 'Light$')], phase)
            self.assertEqual(spin_one.grid_doubt(grid_board.lay(frame(board), phase)), [], phase)
        self.assertEqual(spin_one.grid_doubt(shown), [])
        for name, crop in (('an enhanced Heart with a skull', RUNES['heart']), ('an enhanced Dark', dict(turn.enhanced_atlas())['Dark']), ('a glass shield', core.MARKS['glass shield'][0])):
            core.cell(shown, 4, 1)[:] = crop
            hazed = grid_board.lay(shown, 0.4)
            with self.subTest(name):
                self.assertEqual([(x, y) for x, y, _ in special_cells.inspect(spin_one.take_grid(hazed)[0])], [(4, 1)])   # the reader flags it with the name of a colour (Heart+, Water^)
                self.assertEqual(spin_one.grid_doubt(hazed), [])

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


class Skull(Once):
    def test_the_layer_of_the_skull_is_the_one_of_the_game(self):
        """The painted cases below stand on it: laid over the saved plain and enhanced runes it gives the saved and the recorded runes with a skull."""
        keep, add = skull_layer()
        for name, cell in GALLERY[-6:]:
            best = min(turn.cell_strong_stats(with_skull(g), cell) for k, g in GALLERY[:-6] if k == name)
            self.assertLessEqual(best[0], 45, (name, best))
        enhanced = dict(turn.enhanced_atlas())
        self.assertTrue(turn.within_limits(turn.cell_strong_stats(with_skull(enhanced['Wood']), RUNES['wood'])))   # (the three others lie under the grid that was taken out: the skull lies above it)

    def test_the_mask_covers_the_skull_and_nothing_else(self):
        mask, (keep, add) = turn.skull_mask(), skull_layer()
        self.assertTrue(0.38 < mask.mean() < 0.48, mask.mean())
        self.assertFalse(mask[:45, :45].any())   # the upper left quarter shows the rune
        opaque = (keep[..., 0] < 0.5) & (np.abs(add).max(axis=2) > 40)
        self.assertGreater(float(mask[opaque].mean()), 0.97)

    def test_the_saved_enhanced_runes_are_the_six_colours(self):
        saved = turn.enhanced_atlas()
        self.assertEqual([name for name, _ in saved], [NAME[c] for c in 'wfgldh'])
        for name, cell in saved:
            shown = with_rune(core.BOARDS['plain'][0], (2, 2), cell)
            self.assertIn(name, (grid_board.overlay_read.marks.read_cell(shown, 2, 2)[0], grid_board.overlay_read.read_cell(shown, 2, 2).letter and NAME[grid_board.overlay_read.read_cell(shown, 2, 2).letter]))
            others = [turn.cell_strong_stats(cell, g, mask=turn.skull_mask())[0] for k, g in [*saved, *GALLERY[:-6]] if not (k == name and g is cell) and not np.array_equal(g, cell)]
            self.assertGreater(min(others), 100, name)   # another colour, and the plain rune of the same colour, is far from it: also in the part that a skull leaves free

    def test_the_recorded_runes_with_a_skull(self):
        """At a corner, in the middle and in the bottom row; without the grid and under it, where the skull lies above the grid."""
        board, letters = core.BOARDS['one']
        for name in RUNES:
            for at, phase in (((0, 0), None), ((3, 2), 1.8), *([((5, 4), None)] if name in PLAYS else ())):
                shown = with_rune(board, at, RUNES[name])
                if phase is not None:
                    hazed = grid_board.lay(shown, phase)
                    core.cell(hazed, *at)[turn.skull_mask()] = RUNES[name][turn.skull_mask()]
                    shown = hazed
                with self.subTest(name, at=at, phase=phase):
                    if name in PLAYS:
                        self.assertIn(at, spin_one.skulls_of(shown))
                    self.assertEqual(taken(shown, letters, at, 'wfgldh' if phase is None else LETTER[name]), LETTER[name] if name in PLAYS else '')   # under the grid: its own colour only (30 cells to compare each time)

    def test_a_skull_over_every_enhanced_rune(self):
        """Light, Dark and Wood too: the battle showed Heart, Water and Fire, an older recording Wood. Light and Dark with a skull were never recorded: painted only."""
        board, letters = core.BOARDS['two']
        for name, cell in turn.enhanced_atlas():
            shown = with_rune(board, (1, 3), with_skull(cell))
            with self.subTest(name):
                self.assertEqual(taken(shown, letters, (1, 3)), turn.LETTER[name])

    def test_the_first_light_or_dark_one_is_named_so_that_its_pictures_are_kept(self):
        """Issue #160 (review 166, L2): the lines of the real turn.ordinary, whatever rule took the rune."""
        board, letters = core.BOARDS['two']
        i = 3 * 6 + 1
        for name, cell in turn.enhanced_atlas():
            for skull in (True, False):
                shown = with_rune(board, (1, 3), with_skull(cell) if skull else GALLERY[[k for k, _ in GALLERY].index(name)][1])
                dead = spin_one.skulls_of(shown)
                notes = turn.ordinary(drag.board(shown), core.names(letters[:i] + turn.LETTER[name] + letters[i + 1:]), GALLERY, dead=dead)
                lines = spin_one.keep_pictures('m1', notes, dead)
                with self.subTest(name, skull=skull):
                    self.assertEqual([line[:21] for line in lines], ['KEEP_PICTURES 1,3: an'] if skull and name in ('Light', 'Dark') else [], notes)
                    self.assertTrue(all('m1.ref.raw' in line for line in lines))
        source = inspect.getsource(spin_one._run)
        self.assertIn('keep_lines = keep_pictures(name, accepted, dead)', source)

    def test_a_skull_rune_with_another_mark_stops(self):
        """The marks of the core tests (a shield, ice, a shock, a sign, a sticky glow) under a painted skull. No recording has a shock, a sign or a sticky glow with a skull."""
        board, letters = core.BOARDS['two']
        for mark, (crop, _) in core.MARKS.items():
            for at in ((2, 1), (4, 4)):
                with self.subTest(mark, at=at):
                    self.assertEqual(taken(with_rune(board, at, with_skull(crop)), letters, at), '')
        rim = state_kinds.rim_template()[1]   # and the rim of a real glass shield on each enhanced rune
        for name, cell in turn.enhanced_atlas():
            glass = cell.copy()
            glass[rim] = core.MARKS['glass shield'][0][rim]
            with self.subTest('a shield on an enhanced rune', name=name):
                self.assertEqual(taken(with_rune(board, (2, 1), with_skull(glass)), letters, (2, 1)), '')

    def test_each_mark_on_each_enhanced_rune_with_a_skull(self):
        """Rule e itself, whatever the reader says: the pixels that a mark changes, on each of the six enhanced runes under a painted skull. The marks are those of the core tests (without a skull) and the
        recorded ones with a skull (weathered, a lock glow, thorn ...), of which the part counts that the skull leaves free."""
        board, plain, enhanced, free, least = core.BOARDS['two'][0], GALLERY[:-6], turn.enhanced_atlas(), ~turn.skull_mask(), 10 ** 9
        marks_ = [(mark, crop, np.ones((90, 90), bool), 'wfgldh') for mark, (crop, _) in core.MARKS.items()] + [(name, RUNES[name], free, LETTER[name]) for name in OTHER_MARK]
        for mark, crop, where, letters in marks_:
            changed = min(((turn.cell_difference(crop, cell) > 24) & where for name, cell in [*plain, *enhanced] if turn.LETTER[name] in letters), key=lambda diff: int(diff.sum()))
            for name, cell in enhanced:
                marked = with_skull(cell)
                marked[changed] = with_skull(crop)[changed] if where is not free else crop[changed]
                shown = with_rune(board, (2, 1), marked)
                strong = min(turn.cell_strong_stats(marked, saved, mask=turn.skull_mask())[0] for colour, saved in enhanced if colour == name)
                least = min(least, strong)
                for flag in (None, name + '+', name + '^'):
                    with self.subTest(mark, name=name, flag=flag, strong=strong):
                        self.assertIsNone(turn.skull_rule(shown, (2, 1), name, marked, GALLERY, special_cells._no_badges(), flag))
        self.assertGreater(least, 200)   # 283: the weathered look on a Fire (the limit of rule a is 45 strong pixels)

    def test_a_mark_that_no_reader_names_on_an_eye_badge_rune_with_a_skull(self):
        """Review 164, L1: the white burst of a recorded weathered rune on the free part of a rune with an eye badge AND a skull. No reader flags it; the picture of the rest stops it."""
        board, letters = core.BOARDS['one']
        weathered, plain = RUNES['weathered Light'], next(g for k, g in GALLERY[-1:])
        burst = (turn.cell_difference(weathered, plain) > 40) & ~turn.skull_mask()
        self.assertGreater(int(burst.sum()), 300)
        for name in ('badge on an enhanced Water', 'badge on a plain Dark'):
            clean = with_rune(board, (0, 0), RUNES[name])
            self.assertEqual(taken(clean, letters, (0, 0)), LETTER[name])
            cell = RUNES[name].copy()
            cell[burst] = weathered[burst]
            with self.subTest(name):
                self.assertEqual(taken(with_rune(board, (0, 0), cell), letters, (0, 0)), '')
            # review 166, M2: under the grid too. The skull lies above it, so on the board without the grid the skull can score below its limit: rule d took the rune then, and nothing compared the rest.
            # (Near the edge of the board, where the haze is thick, the badge reader refuses such a rune also without the burst: the stricter side)
            for at, phase, crop, plays in (((3, 2), 0.2, RUNES[name], True), ((3, 2), 1.8, RUNES[name], True), *((at, phase, cell, False) for at, phase in (((3, 2), 0.2), ((5, 0), 0.2), ((4, 1), 1.8), ((0, 2), 1.0)))):
                shown = grid_board.lay(with_rune(board, at, crop), phase)
                core.cell(shown, *at)[turn.skull_mask()] = crop[turn.skull_mask()]
                with self.subTest(name, at=at, phase=phase, plays=plays):
                    self.assertIn(at, spin_one.skulls_of(shown))
                    self.assertEqual(taken(shown, letters, at, LETTER[name]), LETTER[name] if plays else '')

    def test_what_goes_to_the_solver(self):
        """Only a rune with a skull that the reader flags because it glows (Heart+); a rune that the reader names by itself stays its reading, and a cell without a skull is not looked at."""
        board, letters = core.BOARDS['one']
        shown = with_rune(board, (0, 0), RUNES['heart'])
        core.cell(shown, 4, 2)[:] = RUNES['water']
        self.assertEqual(special_cells.inspect(shown), [(0, 0, 'Heart+')])
        out, lines = turn.skull_marks(shown, {(0, 0), (4, 2)})
        self.assertEqual(out, {(0, 0): 'h'})
        self.assertRegex(lines[0], r'^cell 0,0: read as Heart\+, passed to the solver as Heart \(rule e: a Pandora skull on an enhanced rune: .*the reader flag Heart\+ is its glow')
        self.assertEqual(turn.skull_marks(shown, set()), ({}, []))   # nobody saw a skull: the solver stops as before
        self.assertEqual(turn.skull_marks(with_rune(board, (0, 0), RUNES['glass shield']), {(0, 0)}), ({}, []))
        i = 4 + 2 * 6
        names = core.names('h' + letters[1:i] + 'w' + letters[i + 1:])
        notes = turn.ordinary(drag.board(shown), names, GALLERY, dead={(0, 0), (4, 2)})
        self.assertEqual([line.partition(':')[0] for line in notes if 'rule e' in line], ['cell 0,0 Heart', 'cell 4,2 Water'])
        with self.assertRaisesRegex(Stop, 'unknown_or_special_cell:0,0'):
            turn.ordinary(drag.board(shown), names, GALLERY)

    def test_a_flag_that_a_glow_does_not_make(self):
        """The same picture with another flag of the reader: rule e does not take it, whatever the rest looks like."""
        shown = with_rune(core.BOARDS['one'][0], (0, 0), RUNES['heart'])
        rule = lambda flag: turn.skull_rule(shown, (0, 0), 'Heart', core.cell(shown, 0, 0).copy(), GALLERY, special_cells._no_badges(), flag)   # noqa: E731
        for flag in (None, 'Heart+', 'Water^'):
            self.assertIn('enhanced', rule(flag), flag)
        for flag in ('Heart*', 'Heart#', 'Heart%', 'Heart$', 'Heart&', 'Heart!', 'Heart~', 'Heart+&', 'Heart*+', 'Hurricane', 'Badge?Heart/Fire', 'Fog', ''):
            self.assertIsNone(rule(flag), flag)

    def test_a_rune_that_the_owner_set_beside_a_skull_rune(self):
        """turn.ordinary with DEAD (orders 164 and 166) and OWNER (order 160): a set cell is judged by no rule here, rule e too; a skull rune that nobody set keeps rule e and its comparison, whatever is set
        beside it."""
        board, letters = core.BOARDS['one']
        burst = (turn.cell_difference(RUNES['weathered Light'], next(g for k, g in GALLERY[-1:])) > 40) & ~turn.skull_mask()
        weathered = RUNES['badge on a plain Dark'].copy()
        weathered[burst] = RUNES['weathered Light'][burst]
        shown, i = with_rune(board, (0, 0), RUNES['heart']), 3 + 2 * 6
        core.cell(shown, 3, 2)[:] = RUNES['badge on a plain Dark']
        dead = {(0, 0), (3, 2)}
        self.assertLessEqual(dead, spin_one.skulls_of(shown))
        judged = lambda picture, first, owner: turn.ordinary(drag.board(picture), core.names(first + letters[1:i] + 'd' + letters[i + 1:]), GALLERY, dead=dead, owner=owner)   # noqa: E731
        rule_e = lambda notes: [note[5:8] for note in notes if 'accepted by rule e' in note]   # noqa: E731
        self.assertEqual(rule_e(judged(shown, 'h', None)), ['0,0', '3,2'])
        with self.assertRaisesRegex(Stop, 'unknown_or_special_cell:0,0'):
            judged(shown, 'w', None)
        notes = judged(shown, 'w', {(0, 0): None})   # his word: Water. The gate and spin_one.owner_planned judge the cell, not this function
        self.assertEqual((rule_e(notes), [note for note in notes if note.startswith('cell 0,0')]), (['3,2'], []))
        self.assertEqual(rule_e(judged(shown, 'h', {(3, 2): None})), ['0,0'])
        core.cell(shown, 3, 2)[:] = weathered
        with self.assertRaisesRegex(Stop, 'unknown_or_special_cell:3,2'):
            judged(shown, 'w', {(0, 0): None})
        self.assertEqual(rule_e(judged(shown, 'h', {(3, 2): None})), ['0,0'])

    def test_the_caller_of_the_run(self):
        """spin_one._run looks for the skulls on the capture as it came and gives the glowing ones to the solver together with the enhanced runes."""
        source = inspect.getsource(spin_one._run)
        self.assertRegex(source, r'dead = skulls_of\(raw\)\n\s+glowing, glow_lines = turn\.skull_marks\(frame, dead\)')
        self.assertRegex(source, r'\{\*\*glowing, \*\*enhanced\}')
        self.assertLess(source.index('{**glowing, **enhanced}'), source.index('if cell not in owner'))   # (order 160) the filter for the set cells comes after both: no cell gets two marks for the solver


if __name__ == '__main__':
    unittest.main()
