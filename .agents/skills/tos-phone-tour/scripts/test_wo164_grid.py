"""Work order 164 (issue #145): a board under the green grid 結界地型, without a recording. The boards are the fixtures of the tools (450x540, no HUD) with the grid laid over them by grid_board.lay (the
measured picture of the grid at a phase of its pulse); the marks are real crops. No device. The recorded boards of 2026-12-16 and 2026-12-26 are in test_wo164_replay.py, the way through the service in
bridge/test_grid.py.

  Picture    the grid is found, its phase is read, and without it the board is the board of before: every reader, the comparison with the saved runes, the letters
  Refused    no grid, a grid that fades, a thing over the wood, another overlay: grid_board.look refuses, never guesses
  Marks      a real mark under the grid, or above it, still stops: the cell check of the planning side and the gate
  Live       the check of a live picture: every phase of the same board passes; two runes that changed places, one other rune, a new mark, a picture without the grid do not
  Skull      rule e of turn.ordinary (a Pandora skull is harmless), with and without the grid
"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import grid_board
import marks
import special_cells
import spin_one
import turn
from turn import Stop

import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

FX = HERE / 'fixtures'
KINDS = HERE.parents[3] / 'phone' / 'tools' / 'fixtures' / 'state-kinds'
NATIVE = cv2.imread(str(FX / 'turn-native.png'))
BOARDS = {'plain': (cv2.imread(str(FX / 'turn-plain.png')), turn.PLAIN), 'one': (NATIVE[:450], 'hdghghfwldhdgdfdhgdhhfwghwllfl'), 'two': (NATIVE[450:], 'ddflggwffhglldwhhwhdglldfwffdl')}
PHASES = (-0.2, 0.4, 1.0)
GALLERY = turn.atlas()


def names(letters):
    return [turn.NAMES[c] for c in letters]


def frame(board):
    out = np.full((1170, 540, 3), 45, np.uint8)
    out[620:1070] = board
    return out


def cell(picture, x, y):
    return picture[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90]


def crop(path):
    return cv2.resize(cv2.imread(str(path)), (90, 90), interpolation=cv2.INTER_AREA)


def of_board(name, x, y):
    board = cv2.imread(str(FX / name))
    return board[90 * y:90 * y + 90, 90 * x:90 * x + 90]


# name -> (a real picture of the mark, 90x90; the colour of the rune under it)
MARKS = {
    'glass shield': (crop(KINDS / 'blessed-w4b-12.png'), None),
    'full ice crystal': (crop(KINDS / 'frozen-full1.png'), None),
    'partly iced': (crop(KINDS / 'iced-light.png'), 'l'),
    'no-entry sign': (of_board('wo127/slash-p2a-board.png', 0, 2), 'w'),
    'shock': (of_board('wo127/shocked-a15b1w3-gate-board.png', 4, 4), None),
    'sticky glow': (of_board('wo127/sticky-relic-board.png', 2, 3), 'w'),
}


def plan_text(letters, first='0,0 1,0 2,0'):
    rows = names(letters)
    return ''.join(f'[TOS] BOARD_ROW{y}=' + ','.join(rows[6 * y:6 * y + 6]) + '\n' for y in range(5)) + f'[TOS] PATH=0,0 1,0\n[TOS] FIRST_WAVE_CLEARED={first}\n[TOS] DRY_RUN=1 (no touch sent)\n'


def gate(reference, live=None, letters='', overlay=grid_board.PLANNED):
    """The gate of a planned grid move: the preflight on REFERENCE, then the veto on LIVE. OVERLAY None: the gate of an ordinary move."""
    ref = Path(tempfile.mkdtemp()) / 'ref.png'
    cv2.imwrite(str(ref), reference)
    pre = special_cells.PreTouch(ref, route=[(0, 0), (1, 0)], plan_text=plan_text(letters), overlay=overlay, overlay_keep={(0, 0), (1, 0), (2, 0)} if overlay else None)
    pre.preflight()
    if live is not None:
        pre.veto(live)
    return pre


class Picture(unittest.TestCase):
    def test_the_phase_is_read_and_the_board_comes_back(self):
        for name, (board, letters) in BOARDS.items():
            for phase in PHASES:
                shown = grid_board.lay(frame(board), phase)
                self.assertTrue(grid_board.seen(shown), (name, phase))
                self.assertGreater(int(np.abs(shown[620:1070].astype(int) - board).max()), 80)   # the haze and the lines really change the picture
                found = grid_board.look(shown)
                self.assertAlmostEqual(found.phase, phase, delta=0.03, msg=name)
                self.assertGreater(found.share, 0.98)
                off = np.abs(found.frame[620:1070].astype(int) - board).max(axis=2)
                self.assertLessEqual(float(np.percentile(off, 99)), 4, (name, phase))   # rounding, made larger where the haze is thick
                self.assertTrue(np.array_equal(found.frame[:620], shown[:620]) and np.array_equal(found.frame[1070:], shown[1070:]))
                self.assertIsNone(grid_board.unread(found.frame, names(letters)))
                self.assertFalse(grid_board.seen(found.frame))

    def test_the_readers_and_the_cell_check_see_an_ordinary_board(self):
        for name, (board, letters) in BOARDS.items():
            shown = grid_board.lay(frame(board), 1.0)
            with self.assertRaises(Stop, msg=name):   # with the haze no cell passes
                turn.ordinary(drag.board(shown), names(letters), GALLERY)
            clean, grid = spin_one.take_grid(shown)
            self.assertIsNone(special_cells.inspect(clean), name)
            lines = turn.ordinary(drag.board(clean), names(letters), GALLERY)
            self.assertTrue(all('accepted by rule a' in line for line in lines), lines)
            rule = spin_one.grid_cells(grid, clean, shown, names(letters), lines)
            self.assertEqual(rule['own'], set())
            self.assertLessEqual(rule['skulls'], {(5, 3)} if name == 'one' else set())   # that board has a real skull there. In the game it lies above the grid; here the grid lies over it, so its score is near the limit

    def test_a_wrong_letter_is_named(self):
        board, letters = BOARDS['plain']
        clean = grid_board.look(grid_board.lay(frame(board), 0.4)).frame
        wrong = names(letters)
        wrong[8], wrong[29] = 'Fire' if wrong[8] != 'Fire' else 'Water', 'Fire' if wrong[29] != 'Fire' else 'Water'
        said = grid_board.unread(clean, wrong)
        self.assertRegex(said, r'^2,1 \(the plan has [wf], the picture ' + letters[8] + r': .*; 5,4 \(the plan has [wf], the picture ' + letters[29] + ': ')

    def test_one_reading_is_enough_only_for_a_look_with_a_colour_rule_of_its_own(self):
        board, letters = BOARDS['plain']
        clean = frame(board)
        only_hue = grid_board.overlay_read.Reading(letters[7], 'hue', 'hue 0.86')
        real = grid_board.overlay_read.read_board
        with patch.object(grid_board.overlay_read, 'read_board', lambda f: {**real(f), (1, 1): only_hue}):
            self.assertRegex(grid_board.unread(clean, names(letters)), '^1,1 ')
            self.assertIsNone(grid_board.unread(clean, names(letters), own={(1, 1)}))
            self.assertIsNone(grid_board.unread(clean))   # before the search nothing is decided: the search goes on, and the plan is judged with its letters
        conflict = grid_board.overlay_read.Reading(None, 'conflict', 'hue w, symbol d')
        with patch.object(grid_board.overlay_read, 'read_board', lambda f: {**real(f), (1, 1): conflict}):
            for kw in (dict(), dict(own={(1, 1)}), dict(skulls={(1, 1)})):
                self.assertRegex(grid_board.unread(clean, names(letters), **kw), '^1,1 ')
            self.assertRegex(grid_board.unread(clean), '^1,1 ')

    def test_the_name_of_a_planned_grid_move(self):
        self.assertEqual((grid_board.PLANNED, grid_board.PLANNED in {'grid'}, isinstance(grid_board.PLANNED, grid_board.Planned)), ('grid', True, True))
        self.assertIn('taken out of the picture', f'{grid_board.PLANNED}')
        self.assertFalse(isinstance('grid', grid_board.Planned))   # what `drag.py --overlay grid` gives


class Refused(unittest.TestCase):
    def check(self, picture, why):
        with self.assertRaisesRegex(grid_board.Unexplained, why):
            grid_board.look(picture)

    def test_no_grid(self):
        self.check(frame(BOARDS['plain'][0]), 'not on this picture')
        self.assertEqual(spin_one.take_grid(frame(BOARDS['plain'][0]))[1], None)   # an ordinary board goes on as it came
        self.check(np.zeros((2340, 1080, 3), np.uint8), 'no 540x1170 frame')

    def test_a_grid_that_fades_in(self):
        shown = grid_board.lay(frame(BOARDS['one'][0]), -1.15)
        self.assertTrue(grid_board.seen(shown))   # the picture test of marks.py still sees it (from about -1.3 to 1.45)
        self.check(shown, 'fades in or out')
        with self.assertRaisesRegex(Stop, '^grid_unreadable: .*fades in or out'):
            spin_one.take_grid(shown)

    def test_a_thing_over_the_wood(self):
        shown = grid_board.lay(frame(BOARDS['one'][0]), 0.4)
        shown[620 + 90:620 + 360] = np.clip(shown[620 + 90:620 + 360].astype(int) + 40, 0, 255).astype(np.uint8)   # a light over three rows
        self.assertTrue(grid_board.seen(shown))
        self.check(shown, 'explains only')

    def test_a_typed_overlay_keeps_its_rules(self):
        """`drag.py --overlay grid` (a typed plan) is not this path: its gate reads the picture as it came, and a flag of the reader on the route refuses as before."""
        shown = grid_board.lay(frame(BOARDS['one'][0]), 1.0)
        pre = special_cells.PreTouch(None, overlay='grid', overlay_keep={(0, 0)})
        self.assertFalse(pre._planned_grid())
        self.assertIs(pre._without_grid(shown), shown)


def stopped(shown, letters, mark, at):
    """The Stop of the planning side for a grid board SHOWN with the picture of MARK at the cell AT, whatever colour the solver gives that cell; None when one colour is accepted."""
    i, said = at[1] * 6 + at[0], None
    try:
        clean, grid = spin_one.take_grid(shown)
    except Stop as stop:
        return str(stop)
    for colour in MARKS[mark][1] or 'wfgldh':
        plan = names(letters[:i] + colour + letters[i + 1:])
        try:
            spin_one.grid_cells(grid, clean, shown, plan, turn.ordinary(drag.board(clean), plan, GALLERY, dead=spin_one.skulls_of(shown)))
        except Stop as stop:
            said = str(stop)
        else:
            return None
    return said


class Marks(unittest.TestCase):
    def painted(self, mark, at, above):
        """A plain board with the picture of MARK at the cell AT: under the grid, or (ABOVE) laid on the finished picture."""
        board, letters = BOARDS['one']
        shown = frame(board)
        if not above:
            cell(shown, *at)[:] = MARKS[mark][0]
        shown = grid_board.lay(shown, 0.7)
        if above:
            cell(shown, *at)[:] = MARKS[mark][0]
        return shown, letters

    def test_a_real_mark_under_or_above_the_grid_stops_the_planning_side(self):
        for mark in MARKS:
            for at in ((5, 0), (2, 2), (0, 4)):
                for above in (False, True):
                    shown, letters = self.painted(mark, at, above)
                    with self.subTest(mark=mark, at=at, above=above):
                        self.assertRegex(stopped(shown, letters, mark, at) or 'ACCEPTED', f'{at[0]},{at[1]}|grid_unreadable')

    def test_the_gate_judges_the_picture_without_the_grid(self):
        board, letters = BOARDS['one']
        first, second = (grid_board.lay(frame(board), phase) for phase in (0.1, 0.9))
        pre = gate(first, second, letters)
        self.assertEqual(len([n for n in pre.notes if 'green grid' in n]), 2, pre.notes)
        self.assertEqual(marks.find_overlays(pre.reference), set())
        ignored, line = drag.overlay_ignored(pre.reference, grid_board.PLANNED, plan_text(letters), [(0, 0), (1, 0)])   # what drag.execute_plan does with it: its comparison covers all 30 cells
        self.assertEqual(ignored, set())
        self.assertIn('taken out of the picture before any reader', line)
        self.assertIn('the board comparison stays on all cells', line)
        def verdict(*pictures, **kw):
            try:
                gate(*pictures, letters, **kw)
            except special_cells.Refused as refusal:
                return str(refusal).split(':')[0]
            return 'passes'
        refused = 0
        for mark in MARKS:   # each mark gets the verdict that it gets on the same board without the grid: the grid explains nothing
            for at in ((5, 0), (2, 2)):
                plain = frame(board)
                cell(plain, *at)[:] = MARKS[mark][0]
                want = verdict(plain, None, overlay=None)
                with self.subTest(mark=mark, at=at):
                    self.assertEqual(verdict(self.painted(mark, at, False)[0], None), want)
                    self.assertEqual(verdict(first, self.painted(mark, at, False)[0]), want)
                refused += want != 'passes'
        self.assertGreaterEqual(refused, 8)   # what passes this gate alone on a board without the grid (a mark that the reader does not flag) is stopped by turn.ordinary and by the comparison of the pictures
        with self.assertRaisesRegex(special_cells.Refused, 'the capture before the touch.*not on this picture'):
            gate(first, frame(board), letters)   # the grid is gone
        with self.assertRaisesRegex(special_cells.Refused, 'the reference capture.*not on this picture'):
            gate(frame(board), None, letters)

    def test_a_board_with_another_special_thing_stops_by_name(self):
        for name, board, said in (('the sign', 'wo127/slash-p2a-board.png', 'runes with the no entry sign'), ('the lock glow', 'marks/v2-board.png', 'locked runes'),
                                  ('GO and END', 'marks/w5-board.png', 'a GO tag')):
            with self.subTest(name), self.assertRaisesRegex(Stop, 'grid_with_mark: .*' + said):
                spin_one.take_grid(grid_board.lay(frame(cv2.imread(str(FX / board))), 0.5))
        spin_one.grid_alone(None, frozen_runes={(0, 0): 'w#'})   # no grid: nothing
        spin_one.grid_alone(object(), frozen_runes={}, a_shape_outline=None)
        with self.assertRaisesRegex(Stop, 'frozen runes at 0,0; a shape outline'):
            spin_one.grid_alone(object(), frozen_runes={(0, 0): 'w#'}, a_shape_outline=object())


class Live(unittest.TestCase):
    def test_every_phase_of_the_same_board(self):
        for board, letters in BOARDS.values():
            pictures = [grid_board.lay(frame(board), phase) for phase in (-0.25, 0.0, 0.5, 1.0)]
            self.assertGreater(int(np.abs(pictures[0].astype(int) - pictures[-1]).max()), 25)   # the pulse
            for planning in pictures:
                for live in pictures:
                    self.assertIsNone(grid_board.check(planning, live))
                    self.assertIsNone(spin_one.grid_changed(planning, live, names(letters), dict(own=set(), skulls=set())))

    def test_a_moved_rune_is_always_refused(self):
        for board, letters in BOARDS.values():
            planning = grid_board.lay(frame(board), 0.1)
            for a, b in [((x, y), (x + 1, y)) for y in range(5) for x in range(5)] + [((x, y), (x, y + 1)) for y in range(4) for x in range(6)]:
                if letters[a[1] * 6 + a[0]] == letters[b[1] * 6 + b[0]]:
                    continue
                moved = frame(board)
                cell(moved, *a)[:], cell(moved, *b)[:] = cell(moved, *b).copy(), cell(moved, *a).copy()
                said = grid_board.check(planning, grid_board.lay(moved, 0.9))
                self.assertRegex(said or '', rf'pixels changed by more than the pulse .*{a[0]},{a[1]}\b', (a, b))
                self.assertRegex(said, rf'{b[0]},{b[1]}\b')

    def test_a_new_mark_a_lost_grid_and_another_overlay_are_refused(self):
        board, letters = BOARDS['one']
        rule = dict(own=set(), skulls=set())
        planning = grid_board.lay(frame(board), 0.1)
        for mark, (picture, _) in MARKS.items():
            for above in (False, True):
                live = frame(board)
                if not above:
                    cell(live, 3, 1)[:] = picture
                live = grid_board.lay(live, 0.6)
                if above:
                    cell(live, 3, 1)[:] = picture
                self.assertRegex(spin_one.grid_changed(planning, live, names(letters), rule) or '', r'3,1', (mark, above))
        self.assertRegex(spin_one.grid_changed(planning, frame(board), names(letters), rule), 'the green grid is not on this picture')
        self.assertRegex(spin_one.grid_changed(planning, grid_board.lay(frame(board), -1.15), names(letters), rule), 'fades')
        frost = frame(board)   # the pale blue edge of 寒之氣 (marks.find_overlays)
        frost[620:1070, :20] = frost[620:1070, -20:] = frost[620:640] = (235, 225, 190)
        self.assertEqual(marks.find_overlays(frost), {'frost'})
        self.assertRegex(spin_one.grid_changed(planning, frost, names(letters), rule), 'the green grid is not on this picture')

    def test_the_letters_are_read_again(self):
        """The pixels alone do not decide: a live picture whose pixels are inside the pulse but whose rune is not read as the plan has it is refused too."""
        board, letters = BOARDS['one']
        planning = grid_board.lay(frame(board), 0.1)
        wrong = names(letters)
        wrong[13] = 'Heart' if wrong[13] != 'Heart' else 'Dark'
        self.assertRegex(spin_one.grid_changed(planning, planning, wrong, dict(own=set(), skulls=set())), '^not read as the plan has them: 1,2 ')


class Skull(unittest.TestCase):
    def board(self, phase=None, extra=None, at=((0, 0), (5, 2))):
        """The board `plain` with a Pandora skull at two cells (the saved runes with a skull). With PHASE: under the grid, the skull above it."""
        picture, letters = BOARDS['plain']
        dead = {name: c for name, c in GALLERY[-6:]}
        shown = frame(picture)
        for x, y in at:
            cell(shown, x, y)[:] = dead[turn.NAMES[letters[y * 6 + x]]]
        if extra:
            extra(shown)
        if phase is None:
            return shown, letters
        out = grid_board.lay(shown, phase)
        for x, y in at:   # the skull is not hazed: where it covers the rune the picture stays as it is
            covered = np.abs(dead[turn.NAMES[letters[y * 6 + x]]].astype(int) - cell(frame(picture), x, y)).max(axis=2) > 24
            cell(out, x, y)[covered] = cell(shown, x, y)[covered]
        return out, letters

    def test_a_skull_under_the_grid_plays_as_its_colour(self):
        for phase in PHASES:
            shown, letters = self.board(phase)
            self.assertEqual(spin_one.skulls_of(shown), {(0, 0), (5, 2)})
            clean, grid = spin_one.take_grid(shown)
            lines = turn.ordinary(drag.board(clean), names(letters), GALLERY, dead=spin_one.skulls_of(shown))
            rule = spin_one.grid_cells(grid, clean, shown, names(letters), lines)
            self.assertEqual(rule['skulls'], {(0, 0), (5, 2)})
            self.assertIsNone(spin_one.grid_changed(shown, self.board(0.6)[0], names(letters), rule))
            wrong = names(letters)
            wrong[0] = 'Heart' if wrong[0] != 'Heart' else 'Water'
            with self.assertRaisesRegex(Stop, 'unknown_or_special_cell:0,0'):
                turn.ordinary(drag.board(clean), wrong, GALLERY, dead={(0, 0), (5, 2)})
            with self.assertRaisesRegex(Stop, 'grid_cell_unread: .*0,0 '):
                spin_one.grid_cells(grid, clean, shown, wrong, lines)

    def test_rule_e_needs_the_skull_the_colour_and_a_plain_rest(self):
        shown, letters = self.board()
        tile = lambda f, x, y: cell(f, x, y).copy()   # noqa: E731
        none = special_cells._no_badges()
        args = lambda f, x=0, y=0, name=None: (f, (x, y), name or turn.NAMES[letters[y * 6 + x]], tile(f, x, y), GALLERY[:-6], none)   # noqa: E731  (without the saved runes with a skull: rule e alone)
        self.assertIn('Pandora skull', turn.skull_rule(*args(shown)))
        self.assertIsNone(turn.skull_rule(*args(shown, name='Heart' if letters[0] != 'h' else 'Wood')))
        cut = shown.copy()
        cell(cut, 0, 0)[8:30, 8:44] = 255   # a white thing on the free part of the rune
        self.assertIsNone(turn.skull_rule(*args(cut)))
        badge = none._replace(refused={(0, 0): (f'{turn.NAMES[letters[0]]}/Dark', 'a grey skull look in the lower-right corner: Pandora skull')})
        self.assertIn('eye-badge', turn.skull_rule(*args(shown)[:-1], badge))
        self.assertIsNone(turn.skull_rule(*args(shown)[:-1], none._replace(refused={(0, 0): ('Heart/Wood', 'a grey skull look: Pandora skull')})))
        self.assertIsNone(turn.skull_rule(*args(shown)[:-1], none._replace(unsure={(0, 0): (f'{turn.NAMES[letters[0]]}/Dark', 'a GO tag')})))
        share = float(turn.skull_mask().mean())
        self.assertTrue(0.3 < share < 0.7, share)

    def test_the_fast_loop_has_no_rule_e(self):
        shown, letters = self.board(0.4)
        clean, _ = spin_one.take_grid(shown)
        with self.assertRaisesRegex(Stop, 'unknown_or_special_cell:0,0'):
            turn.ordinary(drag.board(clean), names(letters), GALLERY[:-6])   # nobody says that a skull is there


if __name__ == '__main__':
    unittest.main()
