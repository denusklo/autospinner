"""Work order 110 (issues #10, #9, #40): the PLANNING side of the tools on a board with a GO tag and an END mark.

CORE (no recording; skipped: none; needs no cell classifier): crops of real captures (phone/tools/fixtures/goend-110, made by make_wo110_fixtures.py: whole cells, runes only, no HUD, no name, no number) are pasted at their own
place into a board of exact gallery runes (fixtures/turn-plain.png), and the cell check of the tools (`turn.ordinary`, with the spill of the GO burst and the END sparks) judges them. The six crops are
the neighbours of a mark that the tools stopped on (`unknown_or_special_cell`): the thin sparks lie on a rune that has the colour of the sparks (the colour mask of order 80 excused nothing there).
Three groups:
  1. SparkNeighbours: the real crops pass with their right colours; the same cells stop with every wrong colour; with the rule of this order switched off they stop again (the rule is what passes them).
  2. NotASpark and OneRuleAtATime: a patch that is not a thin spark of the mark (a blob, a wide band, a dark patch, a spark far from the mark, too many sparks, a spark of the other colour, a real special rune) stays a
     difference and stops; a real rune of every colour under the real sparks passes only with its own colour.
  3. FlagExplained: the `Light$` that the reader gives to a rune under the END sparks no longer stops the cell check when the sparks explain it and the colour is the plan's; not when they do not.
The colour under GO (the ring, marks.go_colour) and the wiring of the veto of spin.sh: test_wo110_gate.py.
"""
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'phone/tools'))
import marks
import special_cells
import turn

FIX = ROOT / 'phone/tools/fixtures/goend-110'
INDEX = json.loads((FIX / 'index.json').read_text(encoding='utf-8'))
BASE = cv2.imread(str(HERE / 'fixtures/turn-plain.png'))
# A recorded board is never pixel-identical to the gallery (the render differs a little on every cell): most of its cells are `inexact` and the board is judged as a whole (turn.CELL_GLOBAL_MIN, no
# edge-line rule). The plain board is shifted by 3 grey levels for the same reason, so that the pasted crops meet the rules that a real board meets.
SHIFTED = np.clip(BASE.astype(int) + 3, 0, 255).astype(np.uint8)
NAMES = turn.NAMES
OTHER = {l: [n for k, n in NAMES.items() if k != l] for l in NAMES}


def crop(name):
    return cv2.imread(str(FIX / f'{name}.png'))


def board_of(name, cell_patch=None):
    """(board 450x540, labels of the 30 cells, exempt {GO, END: colour}, spill) of the crop NAME pasted into the plain board. CELL_PATCH(cell image 90x90, x, y) may change a cell of the crop."""
    info = INDEX[name]
    board, labels = SHIFTED.copy(), [NAMES[c] for c in turn.PLAIN]
    image = crop(name)
    for j in range(info['rows']):
        for i in range(info['cols']):
            x, y = info['x0'] + i, info['y0'] + j
            cell = image[j * 90:j * 90 + 90, i * 90:i * 90 + 90].copy()
            if cell_patch:
                cell = cell_patch(cell, x, y)
            board[y * 90:y * 90 + 90, x * 90:x * 90 + 90] = cell
            labels[y * 6 + x] = NAMES[info['letters'][j * info['cols'] + i]]
    go, end = tuple(info['go']), tuple(info['end'])
    exempt = {go: labels[go[1] * 6 + go[0]], end: labels[end[1] * 6 + end[0]]}
    return board, labels, exempt, {go: 'go', end: 'end'}


def judge(board, labels, exempt, spill, flagged=()):
    """turn.ordinary on the board; the reader is injected (FLAGGED: its (x, y, label) list). Returns the notes, or raises turn.Stop."""
    with mock.patch.object(special_cells, 'inspect', lambda frame, *a, **k: list(flagged)):
        return turn.ordinary(board, labels, turn.atlas(), exempt, answers=[], spill=spill)


def stop_of(*args, **kw):
    try:
        judge(*args, **kw)
    except turn.Stop as stop:
        return str(stop)
    return None


class SparkNeighbours(unittest.TestCase):
    NAMES_OF_CROPS = ('m177', 'cd355', 'w3z', 'w4e', 'w4i', 'w2o')

    def test_the_six_real_crops_pass_with_their_colours(self):
        for name in self.NAMES_OF_CROPS:
            with self.subTest(name):
                board, labels, exempt, spill = board_of(name)
                flagged = [(*INDEX[name]['stop'], 'Light$')] if name in ('w4i', 'w2o') else []   # the reader's flag on the sparks (group 3 judges it)
                judge(board, labels, exempt, spill, flagged)

    def test_the_cell_that_used_to_stop_stops_with_every_other_colour(self):
        for name in ('m177', 'cd355', 'w3z', 'w4e'):
            x, y = INDEX[name]['stop']
            board, labels, exempt, spill = board_of(name)
            for wrong in OTHER[turn.LETTER[labels[y * 6 + x]]]:
                with self.subTest(f'{name} {labels[y * 6 + x]} as {wrong}'):
                    labels2 = list(labels)
                    labels2[y * 6 + x] = wrong
                    self.assertIsNotNone(stop_of(board, labels2, exempt, spill))

    def test_the_log_says_which_neighbour_needed_the_sliver_rule(self):
        """Review 110 round 2 (Low): the note of rule a names the spark sliver pixels that were left out, so that a live pass shows which cell used the rule."""
        # The numbers are the pixels of the cell. A cell that was compared two times had the double number (2,4 of w3z: 406, review 110 round 2, Low); 3,3 of w3z has the pixels of GO and of END.
        numbers = {'w3z': {(2, 4): 203, (3, 3): 322}, 'w4e': {(4, 4): 114, (3, 2): 223}}
        for name in ('m177', 'cd355', 'w3z', 'w4e'):
            with self.subTest(name):
                x, y = INDEX[name]['stop']
                board, labels, exempt, spill = board_of(name)
                notes = judge(board, labels, exempt, spill)
                for (cx, cy), pixels in numbers.get(name, {}).items():
                    self.assertTrue(any(n.startswith(f'cell {cx},{cy} ') and f'; {pixels} spark sliver pixels' in n for n in notes), notes)
                mine = [n for n in notes if n.startswith(f'cell {x},{y} ')]
                self.assertEqual(len(mine), 1, notes)
                self.assertRegex(mine[0], r'; \d+ spark sliver pixels of the GO/END mark were left out')

    def test_the_old_mask_stopped_every_one_of_them_and_the_sliver_rule_is_what_passes_them(self):
        """With spark_slivers switched off (the colour mask of order 80 alone) the four cells without a reader flag stop again: the rule of this order is what closes them."""
        zero = lambda cell, example, strip, kind: np.zeros((90, 90), bool)
        stopped = []
        for name in ('m177', 'cd355', 'w3z', 'w4e'):
            board, labels, exempt, spill = board_of(name)
            with mock.patch.object(turn, 'spark_slivers', zero):
                stopped.append(stop_of(board, labels, exempt, spill) is not None)
        self.assertEqual(stopped, [True, True, True, True])


def spark_light(name):
    """(mask, light): the spark pixels of the stop cell of crop NAME (boolean 90x90, as the rule finds them) and the light that they add on the rune (cell minus the nearest exemplar of its colour, int16)."""
    board, labels, exempt, spill = board_of(name)
    x, y = INDEX[name]['stop']
    cell = board[y * 90:y * 90 + 90, x * 90:x * 90 + 90]
    masks = turn.spill_masks(spill)
    best = None
    for base, example in turn.atlas():
        if base == labels[y * 6 + x]:
            found = turn.spark_slivers(cell, example, np.ones((90, 90), bool), 'end') | turn.spark_slivers(cell, example, np.ones((90, 90), bool), 'go')
            if best is None or found.sum() > best[0].sum():
                best = (found, cell.astype(np.int16) - example.astype(np.int16))
    return best


class NotASpark(unittest.TestCase):
    """The stop cell of `m177` (a Water rune under the red sparks of END, GO at 2,0, END at 3,2); END is below it, so the facing strip is the bottom 45 rows."""
    NAME = 'm177'

    def board(self, change):
        return board_of(self.NAME, lambda cell, x, y: change(cell) if (x, y) == tuple(INDEX[self.NAME]['stop']) else cell)

    def stop(self, change, old_mask=False, **kw):
        """The stop text (or None) of the board with the stop cell changed by CHANGE. The colour mask of order 80 is switched off (OLD_MASK False): only the rule of this order judges the sparks."""
        board, labels, exempt, spill = self.board(change)
        palette = (lambda cell, kind: np.zeros((90, 90), bool)) if not old_mask else turn.spill_palette
        with mock.patch.object(turn, 'spill_palette', palette):
            return stop_of(board, labels, exempt, spill, **kw)

    def test_the_real_sparks_pass_by_the_new_rule_alone(self):
        self.assertIsNone(self.stop(lambda cell: cell))

    def test_a_red_blob_in_the_strip_stays_a_difference(self):
        def blob(cell):
            cv2.circle(cell, (45, 72), 11, (30, 30, 250), -1)   # 22 px wide
            return cell
        self.assertIsNotNone(self.stop(blob))
        def huge(cell):
            cell[40:90, 10:80] = (30, 30, 250)   # a glow: also refused by the colour mask of order 80 (more than SPILL_MAX)
            return cell
        self.assertIsNotNone(self.stop(huge, old_mask=True))

    def test_a_wide_red_band_stays_a_difference(self):
        def band(cell):
            cell[70:84, 15:75] = (30, 30, 250)   # 14 px high, 60 wide
            return cell
        self.assertIsNotNone(self.stop(band))

    def test_a_thin_line_far_from_the_marks_stays_a_difference(self):
        def far(cell):
            cell[5:9, 20:60] = (30, 30, 250)   # a thin red line at the top, far side of the cell (the strip faces END, below)
            return cell
        self.assertIsNotNone(self.stop(far))

    def test_a_real_special_rune_or_sign_next_to_the_marks_stops(self):
        """Real marks of the recordings pasted at the stop cell: a frozen rune with a skull (fixtures/turn-frozen-skull.png) with every colour as the label; the no-entry sign and the skull of Pandora
        on the Water rune. (The Pandora cells of turn-pandora-other.png are in the gallery as exemplars: no test of the pixel rule.)"""
        frozen = cv2.imread(str(HERE / 'fixtures/turn-frozen-skull.png'))
        board, labels, exempt, spill = self.board(lambda cell: frozen.copy())
        x, y = INDEX[self.NAME]['stop']
        for name in NAMES.values():
            labels[y * 6 + x] = name
            with self.subTest('frozen skull as ' + name):
                self.assertIsNotNone(stop_of(board, labels, exempt, spill))

        def sign(cell):
            image = cv2.imread(str(HERE / 'fixtures/marks/noentry.png'))
            cell[10:80, 10:80] = image
            return cell

        def skull(cell):
            image = cv2.imread(str(HERE / 'fixtures/marks/skull.png'))
            cell[44:44 + image.shape[0], 46:46 + image.shape[1]] = image
            return cell
        for what in (sign, skull):
            with self.subTest(what.__name__):
                self.assertIsNotNone(self.stop(what))
                self.assertIsNotNone(self.stop(what, old_mask=True))

    def test_every_colour_under_the_real_sparks_passes_with_its_own_colour_and_stops_with_another(self):
        """The light that the real sparks add (cell minus exemplar) laid on a plain rune of each colour (taken from the plain board): that rune passes with its own colour only."""
        sparks, light = spark_light(self.NAME)
        self.assertGreater(int(sparks.sum()), 50)
        mask = cv2.dilate(sparks.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        x, y = INDEX[self.NAME]['stop']
        for donor_letter in 'wfgldh':
            at = turn.PLAIN.index(donor_letter)
            donor = SHIFTED[(at // 6) * 90:(at // 6) * 90 + 90, (at % 6) * 90:(at % 6) * 90 + 90].astype(np.int16)
            lit = donor.copy()
            lit[mask] = np.clip(donor[mask] + np.maximum(light[mask], 0), 0, 255)
            lit = lit.astype(np.uint8)
            board, labels, exempt, spill = self.board(lambda c, lit=lit: lit.copy())
            with self.subTest(f'{NAMES[donor_letter]} under the sparks'):
                labels[y * 6 + x] = NAMES[donor_letter]
                self.assertIsNone(stop_of(board, labels, exempt, spill))
                for wrong in OTHER[donor_letter]:
                    labels[y * 6 + x] = wrong
                    self.assertIsNotNone(stop_of(board, labels, exempt, spill), f'{NAMES[donor_letter]} judged as {wrong}')


class SliverRule(unittest.TestCase):
    """Every condition of a spark sliver (thin, small, added light, the light of the mark, in the facing strip, a small total) is pinned by a patch that breaks THAT condition only. Synthetic cell: a grey
    exemplar (100, 100, 100) and the same cell with a patch whose pixels are the exemplar plus a light DELTA (B, G, R): nothing saturates, so the numbers are exact. STRIP is the bottom 45 rows (the mark is below)."""
    EXAMPLE = np.full((90, 90, 3), 100, np.uint8)
    STRIP = np.zeros((90, 90), bool)
    STRIP[45:] = True

    def found(self, delta, rows=slice(60, 64), cols=slice(10, 50), kind='end', strip=None):
        cell = self.EXAMPLE.copy()
        cell[rows, cols] = np.clip(np.array(delta) + 100, 0, 255)
        return int(turn.spark_slivers(cell, self.EXAMPLE, self.STRIP if strip is None else strip, kind).sum())

    RED, GREEN, WHITE = (0, 0, 150), (0, 150, 0), (120, 120, 120)

    def test_control_a_thin_small_patch_of_added_red_light_is_a_spark_of_end(self):
        self.assertEqual(self.found(self.RED), 160)   # 4 x 40

    def test_area_over_the_limit_even_though_thin(self):
        self.assertEqual(self.found(self.RED, rows=slice(60, 64), cols=slice(0, 90)), 0)   # 4 x 90 = 360 > SLIVER_AREA
        self.assertEqual(self.found(self.RED, rows=slice(60, 64), cols=slice(0, 65)), 260)   # 4 x 65 = 260: the limit itself

    def test_width_over_the_limit_even_though_small(self):
        self.assertEqual(self.found(self.RED, rows=slice(60, 75), cols=slice(10, 25)), 0)   # 15 x 15 = 225 pixels, 15 wide
        self.assertEqual(self.found(self.RED, rows=slice(60, 72), cols=slice(10, 25)), 180)   # 12 wide: the limit itself

    def test_a_patch_that_darkens_is_no_light(self):
        self.assertEqual(self.found((-100, -100, 150)), 0)   # red on a dark base: the blue and green of the rune are gone
        self.assertEqual(self.found((-40, -40, 150)), 160)   # a small fall is the antialiasing of the edge (SLIVER_DARKER)
        self.assertEqual(self.found((-60, -60, 150)), 0)     # review 110 round 2: just over the limit, 40 to 80 must not pass

    def test_too_little_added_light(self):
        self.assertEqual(self.found((0, 0, 90)), 0)    # 90: a difference (more than 80), but less than SLIVER_ADDED
        self.assertEqual(self.found((0, 0, 100)), 160)

    def test_the_light_of_another_colour_than_the_mark_is_no_spark_of_it(self):
        self.assertEqual(self.found(self.GREEN, kind='end'), 0)
        self.assertEqual(self.found(self.GREEN, kind='go'), 160)
        self.assertEqual(self.found(self.RED, kind='go'), 0)
        self.assertEqual(self.found((150, 0, 0), kind='end'), 0)   # blue light: neither
        self.assertEqual(self.found((150, 0, 0), kind='go'), 0)

    def test_the_red_slack_of_the_light_of_end_is_20(self):
        """Review 110 round 2: added light that is yellow-green (hue 40, neither red nor orange) and where red is 50 below the green is no spark of END; for GO green leads."""
        self.assertEqual(self.found((0, 150, 100), kind='end'), 0)
        self.assertEqual(self.found((0, 150, 100), kind='go'), 160)

    def test_white_hot_light_is_a_spark_of_both(self):
        for kind in ('end', 'go'):
            self.assertEqual(self.found(self.WHITE, kind=kind), 160)

    def test_a_patch_outside_the_facing_strip(self):
        self.assertEqual(self.found(self.RED, rows=slice(10, 14)), 0)

    def test_two_patches_are_two_slivers_but_a_crowd_of_them_is_no_spill(self):
        """The total cap is in spill_masks: up to SPILL_MAX pixels of slivers are left out of the comparison; more are a glow that stays a difference."""
        masks = turn.spill_masks({(0, 3): 'end'})

        def left_out(lines):
            cell = self.EXAMPLE.copy()
            for top in lines:
                cell[top:top + 3, 4:64] = np.clip(np.array(self.RED) + 100, 0, 255)
            with mock.patch.object(turn, 'spill_palette', lambda c, kind: np.zeros((90, 90), bool)):
                return int(masks[(0, 2)](cell, self.EXAMPLE).sum())
        self.assertGreater(left_out([50, 60]), 0)                       # two lines of 3 x 60: 360 pixels
        self.assertEqual(left_out([46, 54, 62]), 0)                     # three lines: 540 pixels, over SPILL_MAX (450); review 110 round 2: a cap of 900 must not pass this
        self.assertEqual(left_out([46, 52, 58, 64, 70, 76]), 0)         # six lines: 1,080 pixels, over SPILL_MAX

class FlagExplained(unittest.TestCase):
    """w4i: a Light rune at 0,2 above END 0,3 that the reader flags `Light$` (the fire-hazard test counts the red pixels of the sparks)."""

    def run_it(self, name, labels_change=None, flagged=None, cell_patch=None):
        board, labels, exempt, spill = board_of(name, cell_patch)
        x, y = INDEX[name]['stop']
        if labels_change:
            labels[y * 6 + x] = labels_change
        return stop_of(board, labels, exempt, spill, flagged if flagged is not None else [(x, y, 'Light$')]), board, labels, exempt, spill

    def test_the_flag_of_the_sparks_is_explained_when_the_colour_is_the_plans(self):
        for name in ('w4i', 'w2o'):
            with self.subTest(name):
                stop, board, labels, exempt, spill = self.run_it(name)
                self.assertIsNone(stop)
                notes = []
                with mock.patch.object(special_cells, 'inspect', lambda frame, *a, **k: [(*INDEX[name]['stop'], 'Light$')]):
                    turn.reader_flags(turn.embed_board(board), exempt, {}, spill, labels, notes)
                self.assertTrue(any('END sparks spilling over' in n for n in notes), notes)

    def test_a_flag_on_a_cell_with_the_wrong_plan_colour_stops(self):
        for wrong in ('Water', 'Fire', 'Wood', 'Dark', 'Heart'):
            with self.subTest(wrong):
                stop, *_ = self.run_it('w4i', labels_change=wrong)
                self.assertIsNotNone(stop)

    def test_reader_flags_keeps_the_flag_when_the_plan_colour_is_not_the_colour_of_the_sparks_reading(self):
        """The explanation itself (not the pixel rule behind it): the plan says Water for the cell that the sparks explain as Light, so the flag stays."""
        board, labels, exempt, spill = board_of('w4i')
        x, y = INDEX['w4i']['stop']
        with mock.patch.object(special_cells, 'inspect', lambda frame, *a, **k: [(x, y, 'Light$')]):
            self.assertEqual(turn.reader_flags(turn.embed_board(board), exempt, {}, spill, labels, []), set())
            labels[y * 6 + x] = 'Water'
            self.assertEqual(turn.reader_flags(turn.embed_board(board), exempt, {}, spill, labels, []), {(x, y)})

    def test_the_old_cell_check_stopped_on_this_flag(self):
        """Without the explanation (spill and labels not given to reader_flags) the flag stops the cell as before."""
        board, labels, exempt, spill = board_of('w4i')
        real = turn.reader_flags
        with mock.patch.object(turn, 'reader_flags', lambda framed, exempt, soft, spill=None, labels=None, notes=None: real(framed, exempt, soft)):
            self.assertIsNotNone(stop_of(board, labels, exempt, spill, [(*INDEX['w4i']['stop'], 'Light$')]))

    def test_a_flag_on_a_cell_that_no_spark_touches_stays(self):
        board, labels, exempt, spill = board_of('w4i')
        far = (5, 0)   # the other side of the board
        self.assertIsNotNone(stop_of(board, labels, exempt, spill, [(*far, 'Light$')]))

    def test_a_flag_that_is_not_a_lone_dollar_stays(self):
        for flag in ('Light^', 'Light+', 'Light*'):
            with self.subTest(flag):
                board, labels, exempt, spill = board_of('w4i')
                self.assertIsNotNone(stop_of(board, labels, exempt, spill, [(*INDEX['w4i']['stop'], flag)]))

    def test_a_fire_hazard_rune_is_no_spark_cell(self):
        """A rune with a ring of red of its own (a Fire rune, label Light$) is not explained: the cell shows red outside the sparks (marks.spill_red)."""
        fire_at = turn.PLAIN.index('f')
        fire = BASE[(fire_at // 6) * 90:(fire_at // 6) * 90 + 90, (fire_at % 6) * 90:(fire_at % 6) * 90 + 90].copy()
        board, labels, exempt, spill = board_of('w4i', lambda cell, x, y: fire.copy() if (x, y) == tuple(INDEX['w4i']['stop']) else cell)
        self.assertIsNotNone(stop_of(board, labels, exempt, spill, [(*INDEX['w4i']['stop'], 'Light$')]))


if __name__ == '__main__':
    unittest.main()
