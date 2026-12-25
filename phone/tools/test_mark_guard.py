"""Work order 148 (issue #125): the mark guard. A provisional answer `normal` (or `enhanced`) never opens a rune with a mark that no reader explains.

Three parts:
  Pictures   the rule itself on recorded cells (fixtures/mark-guard: weathered runes, a no-entry sign on Light, glows, a grid overlay, a dim board, badges, sparks; plain runes).
  Explained  the marks that are taken out (GO and END sparks, position brackets) on the recorded boards of fixtures/judge-boards.
  Gate       the real gate path in a private store: rule b (board_answers.recent / match, turn.ordinary), the store-wide cover (KnownStates.covered, PreTouch._require), on a
             phone, an emulator and the fake phone. Each refusal has a twin test `WithoutTheGuard` that takes the guard out in memory: the same record then opens the cell, so
             the refusal is the guard's and nothing else's.
No phone, no model call, no recordings: every test runs from the tracked fixtures.
"""
import contextlib
import inspect
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import judge_store
import known_states as ks
import mark_guard
import review_queue as q
from rune_data import cells, frame
from test_judge import Store, env, silent, EMULATOR, FAKE, PHONE, ORDINARY

SCRIPTS = Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'
sys.path.insert(0, str(SCRIPTS))
import board_answers  # noqa: E402
import marks  # noqa: E402
import special_cells  # noqa: E402
import turn  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / 'fixtures'
META = json.loads((FIXTURES / 'mark-guard' / 'cells.json').read_text(encoding='utf-8'))['cells']
STRIP = cv2.imread(str(FIXTURES / 'mark-guard' / 'cells.png'))
CELL = {m['name']: STRIP[:, 90 * i:90 * i + 90].copy() for i, m in enumerate(META)}
INFO = {m['name']: m for m in META}
CLEAN = [(m['colour'], CELL[m['name']]) for m in META if m['what'] == 'clean']
WEATHERED = [m['name'] for m in META if m['what'] == 'weathered']
OPEN = (True, '')
NO_FLAG = lambda: False   # noqa: E731  the reader of rule a flags nothing on the live board (the argument `flagged` of board_answers.match and mark_guard.live)


def dotted(cell, contrast, lines=(2, 87)):
    """CELL with a dotted outline: one pixel brighter by CONTRAST every 5 pixels in the columns LINES (the outline of review 148, M1, and of turn.py: work orders 52, 57, 62)."""
    out = cell.astype(np.int16)
    for y in range(4, 90, 5):
        for x in lines:
            out[y, x] += contrast
    return np.clip(out, 0, 255).astype(np.uint8)


def solid(cell, contrast):
    """CELL with a solid line round it (2 pixels inside the tile), brighter by CONTRAST."""
    out = cell.astype(np.int16)
    out[2, 2:88] += contrast
    out[87, 2:88] += contrast
    out[3:87, 2] += contrast
    out[3:87, 87] += contrast
    return np.clip(out, 0, 255).astype(np.uint8)


# made cells of the board of the gate tests (the reviewer's outlines of M1): the clean Water with a dotted outline of contrast 32, and with a solid line of contrast 64
CELL['outline32-water'] = dotted(CELL['clean-water'], 32)
CELL['solid64-water'] = solid(CELL['clean-water'], 64)
INFO['outline32-water'] = INFO['solid64-water'] = dict(INFO['clean-water'], what='made outline')


def judged(name, colour=None, state='normal', clean=CLEAN, mask=None):
    return mark_guard.judge(CELL[name], colour or INFO[name]['colour'], state, clean, bottom=INFO[name]['bottom'], mask=mask)


class Pictures(unittest.TestCase):
    def test_the_fixture_is_what_the_tests_say(self):
        self.assertEqual(STRIP.shape, (90, 90 * len(META), 3))
        self.assertEqual(sorted({m['colour'] for m in META if m['what'] == 'clean'}), ['dark', 'fire', 'heart', 'light', 'water', 'wood'])
        self.assertEqual(len(WEATHERED), 5)
        self.assertEqual(sorted(m['name'] for m in META if m['what'] == 'plain'), ['plain-dark', 'plain-dark-bottom', 'plain-fire', 'plain-light', 'plain-water'])
        self.assertEqual(sorted(m['name'] for m in META if m['what'] == 'plain rune of another look'), ['look-dark', 'look-fire', 'look-light', 'look-water'])

    def test_each_weathered_rune_is_refused_with_a_named_reason_for_its_true_colour(self):
        for name in WEATHERED:
            ok, why = judged(name)
            self.assertFalse(ok, name)
            self.assertTrue(why.startswith('mark guard: the picture is not a clean normal ' + INFO[name]['colour']), why)
            self.assertIn('a mark that no reader explains', why)

    def test_the_no_entry_sign_and_the_glows_are_refused_for_the_true_colour_and_for_the_colour_of_the_reader(self):
        # order 136: the reader says Fire for the Light under the sign, Water for the glowing Light, Light for the burning Fire
        for name, reader in (('noentry-light', 'fire'), ('noentry-light-2', 'fire'), ('glow-light', 'water'), ('glow-fire', 'light')):
            for colour in (INFO[name]['colour'], reader):
                for state in mark_guard.STATES:
                    ok, why = judged(name, colour, state, clean=CLEAN)   # the clean normal runes also as the stand-in for clean enhanced ones: still refused
                    self.assertFalse(ok, (name, colour, state))
                    self.assertIn('mark guard', why)

    def test_a_plain_rune_of_another_capture_passes(self):
        for name in (m['name'] for m in META if m['what'] == 'plain'):
            self.assertEqual(judged(name), OPEN, name)

    def test_a_plain_rune_of_another_look_is_refused_by_the_edge_line_and_by_nothing_else(self):
        """Round 2, the cost of the edge-line test: these four recorded plain runes passed the guard of round 1. The board behind a rune has two tones; a clean rune of the
        other tone differs along the whole edge. With the two edge limits taken out they pass again: no other test holds them."""
        for name in ('look-water', 'look-fire', 'look-light', 'look-dark'):
            ok, why = judged(name)
            self.assertFalse(ok, name)
            self.assertIn('weak pixels in one edge line', why)
            with patch.object(turn, 'CELL_EDGE_LINE', 90), patch.object(turn, 'CELL_EDGE_STRONG_LINE', 90):
                self.assertEqual(judged(name), OPEN, name)

    def test_a_plain_rune_does_not_pass_as_another_colour(self):
        for name in (m['name'] for m in META if m['what'] in ('plain', 'clean')):
            for colour in ('water', 'fire', 'wood', 'light', 'dark', 'heart'):
                if colour != INFO[name]['colour']:
                    self.assertFalse(judged(name, colour)[0], (name, colour))

    def test_the_marks_that_the_guard_does_not_take_out_are_refused(self):
        for name in ('grid-heart', 'dim-wood', 'badge-heart', 'badge-brackets-water', 'skull-dark', 'shield-heart', 'sparks-fire', 'sparks-dark'):
            ok, why = judged(name)
            self.assertFalse(ok, name)
            self.assertIn('mark guard: the picture is not a clean', why)

    def test_the_next_unknown_mark_is_refused_too(self):
        """No reader knows these marks, and no test of the guard names them: a small solid patch, a thin cross, a wide faint tint."""
        base = CELL['clean-water']
        patch_ = base.copy()
        patch_[40:48, 40:48] = (255, 255, 255)                       # 64 pixels: over the patch limit of 40
        cross = base.copy()
        cross[44:46, 20:70] = (255, 255, 255)                        # a line of 50: over the line limit of 14
        tint = np.clip(base.astype(int) + 50, 0, 255).astype(np.uint8)
        tint[:, :45] = base[:, :45]                                  # half of the cell brighter by 50: no strong pixel where the rune is not near white
        for name, cell in (('patch', patch_), ('cross', cross), ('tint', tint)):
            ok, why = mark_guard.judge(cell, 'water', 'normal', CLEAN)
            self.assertFalse(ok, name)
        self.assertEqual(mark_guard.judge(base, 'water', 'normal', CLEAN), OPEN)

    def test_the_faint_limit_alone_refuses_a_wide_faint_mark(self):
        base = CELL['clean-heart']
        tint = base.copy()
        tint[20:50, 20:50] = np.clip(base[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)   # 900 pixels darker by 60: under the strong threshold of 80
        strong, faint, edge, inside = mark_guard.numbers(tint, base)
        self.assertEqual((strong, edge), ((0, 0, 0), 0))
        self.assertGreater(faint, mark_guard.MAX_FAINT)
        self.assertFalse(inside)
        self.assertFalse(mark_guard.judge(tint, 'heart', 'normal', CLEAN)[0])
        with patch.object(mark_guard, 'MAX_FAINT', 8100):
            self.assertEqual(mark_guard.judge(tint, 'heart', 'normal', CLEAN), OPEN)   # only the faint limit held it

    def test_the_grid_overlay_is_held_by_the_faint_limit_and_by_the_line_limit(self):
        (count, patch_size, line), faint, edge, inside = mark_guard.numbers(CELL['grid-heart'], CELL['clean-heart'])
        self.assertGreater(faint, 4 * mark_guard.MAX_FAINT)
        self.assertFalse(inside)

    def test_no_answer_of_the_guard_is_a_refusal(self):
        cell = CELL['plain-water']
        for clean in ([], None, [('fire', CELL['clean-fire'])], [('water', None)], [('water', np.zeros((50, 50, 3), np.uint8))]):
            ok, why = mark_guard.judge(cell, 'water', 'normal', clean)
            self.assertFalse(ok)
            self.assertIn('the user has confirmed no clean normal water rune', why)
        for bad in (None, np.zeros((90, 90), np.uint8), np.zeros((180, 180, 3), np.uint8), CELL['plain-water'].astype(np.float32)):
            ok, why = mark_guard.judge(bad, 'water', 'normal', CLEAN)
            self.assertFalse(ok)
            self.assertIn('cannot be read', why)

    def test_a_saved_crop_of_180_pixels_is_a_clean_example_too(self):
        big = [(colour, cv2.resize(cell, (180, 180), interpolation=cv2.INTER_CUBIC)) for colour, cell in CLEAN]
        self.assertEqual(mark_guard.judge(CELL['plain-water'], 'water', 'normal', big), OPEN)
        self.assertFalse(mark_guard.judge(CELL['weathered-water'], 'water', 'normal', big)[0])

    def test_the_bottom_row_needs_a_clean_rune_of_the_bottom_row(self):
        self.assertEqual(judged('plain-dark-bottom'), OPEN)
        rest = [(colour, cell) for colour, cell in CLEAN if cell is not CELL['clean-dark-bottom']]
        self.assertFalse(judged('plain-dark-bottom', clean=rest)[0])      # the band under the board differs: refused (the stricter side)

    def test_only_normal_and_enhanced_are_judged(self):
        for states, expected in ((['normal'], 'normal'), (['enhanced'], 'enhanced'), ([], 'normal'), (['position'], None), (['enhanced', 'race_mark'], None), (['weathered'], None),
                                 (['iced'], None), (None, 'normal')):
            self.assertEqual(mark_guard.state_of(dict(states=states)), expected, states)
        self.assertIsNone(mark_guard.state_of(dict(states=7)))



# ------------------------------------------------------------------------------------------------ round 2 (review 148, M1): every mark test of rule a
# The pixel tests of rule a of turn.ordinary, from the code (tolerant_cell_match: within_limits and within_band; edge_line_ok: the strict form and the form for a shimmering
# board), and the faint limit of the guard. Each entry: where its limit lives and a value that takes the test out. The reader of rule a (reader_flags) is tested at the gate.
LIMITS = dict(count=(turn, 'CELL_MAX_STRONG', 8100), patch=(turn, 'CELL_MAX_BLOB', 8100), line=(turn, 'CELL_MAX_LINE', 90), band=(turn, 'CELL_BAND_STRONG', 8100),
              faint=(mark_guard, 'MAX_FAINT', 8100), edge=(turn, 'CELL_EDGE_LINE', 90), shimmer=(turn, 'CELL_EDGE_STRONG_LINE', 90))


@contextlib.contextmanager
def only(*keep):
    """Inside the block only the pixel tests KEEP are in force; every other limit is so wide that its test says yes to every picture."""
    with contextlib.ExitStack() as stack:
        for name, (module, attribute, value) in LIMITS.items():
            if name not in keep:
                stack.enter_context(patch.object(module, attribute, value))
        yield


def inverted(cell, rows, cols):
    """CELL with the pixels ROWS x COLS made black where the rune is bright and white where it is dark: a strong difference in each of them."""
    out = cell.copy()
    block = out[rows, cols]
    block[:] = np.where(block.max(axis=-1, keepdims=True) > 127, 0, 255)
    return out


def made(test):
    """(cell, clean runes, bottom): a picture MADE for the pixel test TEST of rule a. It fails that test and no other."""
    water, bottom = CELL['clean-water'], CELL['clean-dark-bottom']
    if test == 'count':                                     # 64 single pixels, 4 apart: no patch, 8 in one line
        cell = water.copy()
        for y in range(24, 56, 4):
            cell = inverted(cell, slice(y, y + 1), slice(24, 56, 4))
        return cell, [('water', water)], False
    if test == 'patch':                                     # one block of 6 x 7 = 42 pixels: under the count limit of 45, 7 in one line
        return inverted(water, slice(60, 66), slice(20, 27)), [('water', water)], False
    if test == 'line':                                      # one line of 16 pixels
        return inverted(water, slice(40, 41), slice(30, 46)), [('water', water)], False
    if test == 'band':                                      # the band under the board (rows 82 to 89 of a bottom cell): 61 of 90 pixels in each of its rows
        return inverted(bottom, slice(82, 90), slice(10, 71)), [('dark', bottom)], True
    if test == 'faint':                                     # 900 pixels darker by 60: under the strong threshold of 80
        cell = water.copy()
        cell[20:50, 20:50] = np.clip(water[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)
        return cell, [('water', water)], False
    if test == 'edge':                                      # a dotted outline of contrast 14: over the weak threshold of 8, under the threshold 16 of the shimmer form
        return dotted(water, 14), [('water', water)], False
    if test == 'shimmer':
        # The dotted outline of contrast 32, and two clean runes: one has the same outline and a tint of 12 levels in the middle (inside every limit against this one rune,
        # but far: 4,900 weak pixels), the other is the plain rune (near: 36 weak pixels). The shimmer form asks the NEAREST clean rune: 18 dots over 16 in one edge line.
        cell = dotted(water, 32)
        far = cell.copy()
        far[10:80, 10:80] = np.clip(cell[10:80, 10:80].astype(int) + 12, 0, 255).astype(np.uint8)
        return cell, [('water', far), ('water', water)], False
    raise KeyError(test)


RECORDED = dict(count='weathered-water', patch='weathered-water', line='weathered-water', band='plain-dark-bottom', faint='grid-heart', edge='outline-dark', shimmer='outline-dark')


class RuleA(unittest.TestCase):
    """Review 148, M1: the guard holds EVERY pixel test of rule a (and its own faint limit), not a part of them. Round 1 had no edge-line test: a faint outline opened."""

    def test_the_table_names_every_limit_of_rule_a(self):
        """The limits that the pixel tests of rule a read (turn.within_limits, within_band, edge_line_ok). A new limit of rule a must come into the table, and so into the guard."""
        source = ''.join(inspect.getsource(part) for part in (turn.tolerant_cell_match, turn.within_limits, turn.within_band, turn.edge_line_ok, turn._edge_top, turn.cell_strong_stats))
        used = set(re.findall(r'\bCELL_[A-Z_]+\b', source))
        self.assertEqual(used, {'CELL_MAX_STRONG', 'CELL_MAX_BLOB', 'CELL_MAX_LINE',                          # within_limits: count, patch, line
                                'CELL_BAND_STRONG', 'CELL_BAND_ROW', 'CELL_BOTTOM_BAND', 'CELL_STRONG',       # within_band; the strong threshold
                                'CELL_WEAK', 'CELL_EDGE_LINE',                                                # edge_line_ok, the strict form
                                'CELL_EDGE_STRONG', 'CELL_EDGE_STRONG_LINE', 'CELL_SHIMMER_MIN'})             # the form for a shimmering board (CELL_SHIMMER_MIN: its text only)
        self.assertEqual(sorted(LIMITS), sorted(RECORDED))

    def test_each_test_alone_refuses_its_recorded_cell(self):
        for test, name in RECORDED.items():
            clean = [(colour, cell) for colour, cell in CLEAN if not (test == 'band' and cell is CELL['clean-dark-bottom'])]   # band: no clean rune from the bottom row
            with self.subTest(test=test, cell=name):
                self.assertFalse(judged(name, clean=clean)[0])
                with only(test):
                    self.assertFalse(judged(name, clean=clean)[0], 'this test alone must refuse the cell')
                with only():
                    self.assertEqual(judged(name, clean=clean), OPEN, 'with no pixel test in force the cell opens')

    def test_each_test_alone_refuses_its_made_cell_and_no_other_test_does(self):
        for test in LIMITS:
            cell, clean, bottom = made(test)
            colour = clean[0][0]
            with self.subTest(test=test):
                self.assertFalse(mark_guard.judge(cell, colour, 'normal', clean, bottom=bottom)[0])
                with only(test):
                    self.assertFalse(mark_guard.judge(cell, colour, 'normal', clean, bottom=bottom)[0], 'this test alone must refuse the cell')
                with only(*(set(LIMITS) - {test})):
                    self.assertEqual(mark_guard.judge(cell, colour, 'normal', clean, bottom=bottom), OPEN, 'every OTHER test says yes: the cell fails this test only')

    def test_the_outlines_of_the_review_are_refused_by_the_edge_line(self):
        """The reviewer's faint outline first: dotted with contrast 32 and 64, a solid line of contrast 64. Round 1: strong pixels (0, 0, 0) and (4, 1, 2), 0 to 352 faint
        pixels, inside every limit: the guard said yes."""
        water = CELL['clean-water']
        for name, cell in (('dotted 32', dotted(water, 32)), ('dotted 64', dotted(water, 64)), ('solid 64', solid(water, 64)), ('dotted 14', dotted(water, 14))):
            with self.subTest(outline=name):
                strong, faint, edge, inside = mark_guard.numbers(cell, water)
                self.assertTrue(turn.within_limits(strong) and faint <= mark_guard.MAX_FAINT, (strong, faint))     # the limits of round 1 do not see it
                self.assertGreater(edge, turn.CELL_EDGE_LINE)
                ok, why = mark_guard.judge(cell, 'water', 'normal', CLEAN)
                self.assertFalse(ok)
                self.assertIn(f'{edge} weak pixels in one edge line', why)
                with only('count', 'patch', 'line', 'band', 'faint'):                                            # the guard of round 1
                    self.assertEqual(mark_guard.judge(cell, 'water', 'normal', CLEAN), OPEN)
        # The floor, as in rule a: a dot of 8 levels or less is not seen, and of the 18 dots of contrast 12 only 10 are over 8 after the best shift (the limit is 10).
        self.assertEqual(mark_guard.judge(dotted(water, 8), 'water', 'normal', CLEAN), OPEN)
        self.assertEqual(mark_guard.judge(dotted(water, 12), 'water', 'normal', CLEAN), OPEN)

    def test_what_the_guard_opens_passes_every_pixel_test_of_rule_a(self):
        """The decision of the commander as a property: for every picture of the strip and every made picture, with each colour: when the guard says yes, the pixel rule of
        rule a (tolerant_cell_match) and BOTH forms of its edge-line test say yes against the same clean runes. And the guard says yes to some picture (no empty proof)."""
        pictures = [(name, cell, INFO[name]['bottom']) for name, cell in CELL.items()] + [(f'made {test}', made(test)[0], made(test)[2]) for test in LIMITS]
        gallery = [(colour.capitalize(), cell) for colour, cell in CLEAN]
        opened = 0
        for name, cell, bottom in pictures:
            for colour in ('water', 'fire', 'wood', 'light', 'dark', 'heart'):
                if mark_guard.judge(cell, colour, 'normal', CLEAN, bottom=bottom)[0]:
                    opened += 1
                    label = colour.capitalize()
                    self.assertTrue(turn.tolerant_cell_match(cell, label, gallery, bottom=bottom), (name, colour))
                    self.assertTrue(turn.edge_line_ok(cell, label, gallery, bottom=bottom, shimmer=False), (name, colour))
                    self.assertTrue(turn.edge_line_ok(cell, label, gallery, bottom=bottom, shimmer=True), (name, colour))
        self.assertGreaterEqual(opened, 12)   # the 7 clean runes and the 5 plain ones, each with its own colour


class Explained(unittest.TestCase):
    """The recorded boards of fixtures/judge-boards (work order 79): GO at 5,2 and END at 1,3 with sparks in the neighbours; position brackets at 0,4 and 5,4."""

    @staticmethod
    def board(name):
        frame = cv2.imread(str(FIXTURES / 'judge-boards' / name))
        return marks.analyse(frame), turn.tiles(turn.drag.board(frame))

    def test_the_sparks_of_go_and_end_are_taken_out_on_the_neighbours(self):
        """The clean rune is a plain rune of the same board (round 2: the edge-line test needs a clean rune of the same look; the strip has none for this board)."""
        found, tiles = self.board('goend-096.png')
        self.assertEqual((found.go, found.end), ((5, 2), (1, 3)))
        clean = [('light', tiles[6 * 1 + 2])]                                                  # the plain Light at 2,1
        mask, why = mark_guard.explained(found, 1, 2)                                          # the Light above END
        self.assertEqual(why, '')
        self.assertFalse(mark_guard.judge(tiles[6 * 2 + 1], 'light', 'normal', clean)[0])      # the sparks alone refuse it
        self.assertEqual(mark_guard.judge(tiles[6 * 2 + 1], 'light', 'normal', clean, mask=mask), OPEN)

    def test_a_spark_halo_on_the_edge_line_is_refused_although_the_sparks_are_taken_out(self):
        """Round 2, a cost of the edge-line test: the mask takes the sparks out, their faint halo stays. The Dark at 4,2 beside GO has no strong pixel left and 7 faint
        ones, but 16 weak pixels in one edge line. Round 1 opened it. Without the edge limit it opens again: no other test holds it."""
        found, tiles = self.board('goend-096.png')
        clean = [('dark', tiles[6 * 2 + 0])]                                                   # the plain Dark at 0,2
        mask, _ = mark_guard.explained(found, 4, 2)
        strong, faint, edge, inside = mark_guard.numbers(tiles[6 * 2 + 4], clean[0][1], False, mask)
        self.assertEqual((strong, inside), ((0, 0, 0), False))
        self.assertLess(faint, mark_guard.MAX_FAINT)
        self.assertGreater(edge, turn.CELL_EDGE_LINE)
        self.assertFalse(mark_guard.judge(tiles[6 * 2 + 4], 'dark', 'normal', clean, mask=mask)[0])
        with patch.object(turn, 'CELL_EDGE_LINE', 90), patch.object(turn, 'CELL_EDGE_STRONG_LINE', 90):
            self.assertEqual(mark_guard.judge(tiles[6 * 2 + 4], 'dark', 'normal', clean, mask=mask), OPEN)

    def test_a_cell_under_a_mark_with_its_own_check_is_refused_by_name(self):
        found, _ = self.board('goend-096.png')
        for cell, words in (((5, 2), 'a GO tag'), ((1, 3), 'an END mark'), ((0, 4), 'a Pandora skull')):
            mask, why = mark_guard.explained(found, *cell)
            self.assertIsNone(mask)
            self.assertIn(f'the cell is under {words}', why)
        for name, cells_ in (('noentry', {(2, 2)}), ('locked', {(3, 3)})):
            fake = marks.Marks(None, None, set(), set(), set(), {})
            setattr(fake, name, cells_)
            self.assertIn('the cell is under a', mark_guard.explained(fake, *next(iter(cells_)))[1])

    def test_position_brackets_are_taken_out_on_the_cell_and_on_its_neighbours(self):
        found, tiles = self.board('brackets-w1.png')
        self.assertEqual(set(found.position), {(0, 4), (5, 4)})
        for (x, y), colour, (cx, cy) in (((0, 4), 'wood', (0, 0)), ((5, 4), 'light', (3, 0)), ((1, 4), 'water', (1, 2))):   # the cell, and a plain rune of the same board
            clean = [(colour, tiles[6 * cy + cx])]
            mask, why = mark_guard.explained(found, x, y)
            self.assertEqual(why, '')
            self.assertFalse(mark_guard.judge(tiles[6 * y + x], colour, 'normal', clean, bottom=y == 4)[0], (x, y))
            self.assertEqual(mark_guard.judge(tiles[6 * y + x], colour, 'normal', clean, bottom=y == 4, mask=mask), OPEN, (x, y))

    def test_a_mask_does_not_hide_a_mark_on_the_rune(self):
        found, tiles = self.board('brackets-w1.png')
        mask, _ = mark_guard.explained(found, 5, 4)
        clean = [('light', tiles[3])]
        self.assertEqual(mark_guard.judge(tiles[29], 'light', 'normal', clean, bottom=True, mask=mask), OPEN)
        marked = tiles[29].copy()
        marked[30:60, 30:60] = CELL['weathered-light'][30:60, 30:60]     # the white burst in the middle of the bracket rune
        self.assertFalse(mark_guard.judge(marked, 'light', 'normal', clean, bottom=True, mask=mask)[0])
        found, tiles = self.board('goend-096.png')
        mask, _ = mark_guard.explained(found, 1, 2)
        clean = [('light', tiles[6 * 1 + 2])]
        marked = tiles[6 * 2 + 1].copy()
        marked[30:60, 30:60] = CELL['weathered-light'][30:60, 30:60]
        self.assertFalse(mark_guard.judge(marked, 'light', 'normal', clean, mask=mask)[0])

    def test_a_cell_far_from_every_mark_has_no_mask(self):
        found, _ = self.board('goend-096.png')
        self.assertEqual(mark_guard.explained(found, 3, 0), (None, ''))

    def test_go_without_end_takes_nothing_out(self):
        found, tiles = self.board('goend-096.png')
        alone = marks.Marks(found.go, None, set(), set(), set(), {})
        mask, why = mark_guard.explained(alone, 5, 1)
        self.assertEqual((mask, why), (None, ''))


def stand_in_reader(test):
    """The reader of rule a on the frame of a question (a node run, mark_guard.frame_flags) is a stand-in in the store tests: it flags the cells of test.flags (none at the
    start; the word 'puzzle' for a frame with a puzzle outline). RealReader asks the real reader about a recorded board."""
    test.flags = {}
    reader = patch.object(mark_guard, 'frame_flags', lambda path: test.flags)
    reader.start()
    test.addCleanup(reader.stop)


# the board of the gate tests: (name of the fixture cell, what the test does with it); the other cells are filled with clean runes
LAYOUT = {(0, 0): 'clean-water', (1, 0): 'weathered-water', (2, 0): 'plain-water', (3, 0): 'clean-fire', (4, 0): 'weathered-fire', (5, 0): 'plain-fire',
          (0, 1): 'clean-light', (1, 1): 'weathered-light', (2, 1): 'plain-light', (3, 1): 'noentry-light', (4, 1): 'glow-light', (5, 1): 'glow-fire',
          (0, 2): 'clean-dark', (1, 2): 'weathered-dark', (2, 2): 'plain-dark', (3, 2): 'clean-heart', (4, 2): 'grid-heart', (5, 2): 'clean-wood',
          (0, 3): 'outline32-water', (1, 3): 'solid64-water', (2, 3): 'outline-dark'}
FILL = ('clean-wood', 'clean-heart', 'clean-dark', 'clean-light', 'clean-fire', 'clean-water')
USER = [(0, 0, 'water'), (3, 0, 'fire'), (0, 1, 'light'), (0, 2, 'dark'), (3, 2, 'heart'), (5, 2, 'wood')]   # the cells that the user confirms as normal: the clean runes
MARKED = [(1, 0, 'water'), (4, 0, 'fire'), (1, 1, 'light'), (1, 2, 'dark')]                                  # the weathered runes, each with its true colour
PLAIN = [(2, 0, 'water'), (5, 0, 'fire'), (2, 1, 'light'), (2, 2, 'dark')]
OUTLINED = [(0, 3, 'water'), (1, 3, 'water'), (2, 3, 'dark')]   # round 2 (M1): the reviewer's dotted outline (contrast 32), his solid line (64), a recorded puzzle outline


class Board(Store):
    """A private review folder with a 540x1170 capture whose 30 cells are recorded rune pictures (the fixture cells). The review crops are cut from the doubled frame, as on the phone."""

    GUARD = True   # the real guard (the synthetic stores of the older tests take it out)

    @classmethod
    def setUpClass(cls):
        half = np.zeros((1170, 540, 3), np.uint8)                       # a capture of the phone as the recorder makes it; only the board rows are filled
        cls.NAMES = [LAYOUT.get((n % 6, n // 6)) or FILL[(n + n // 6) % 6] for n in range(30)]
        cls.SMALL = [CELL[name] for name in cls.NAMES]                  # the live board of rule b: the 90 pixel cells of the capture
        half[620:1070] = np.vstack([np.hstack(cls.SMALL[6 * r:6 * r + 6]) for r in range(5)])
        cls.PNG = cv2.imencode('.png', half)[1].tobytes()
        # One frame file for all tests of the class, and the answers of the user made once and copied (each test still has its own review folder): the readers keep what they
        # read of a frame per file, so the 2340x1080 picture is decoded once and not for every item of every test.
        cls.SHARED = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.SHARED.cleanup)
        cls.RUN = Path(cls.SHARED.name) / 'run'
        cls.RUN.mkdir()
        (cls.RUN / 'ref.png').write_bytes(cls.PNG)
        cls.FULL = frame(cls.RUN / 'ref.png', True)                     # the doubled frame that the review crops are cut from (rune_data.frame)
        cls.TILES = [t.copy() for t in cells(cls.FULL)]
        cls.TEMPLATE = None

    def setUp(self):
        super().setUp()
        cls = type(self)
        stand_in_reader(self)
        self.run, self.frame = cls.RUN, cls.RUN / 'ref.png'
        if cls.TEMPLATE is None:
            for col, row, colour in USER:
                self.user(col, row, colour, 'normal')
            cls.TEMPLATE = Path(cls.SHARED.name) / 'review', dict(self.keys)
            shutil.copytree(self.review, cls.TEMPLATE[0])
        else:
            shutil.copytree(cls.TEMPLATE[0], self.review)
            self.keys = dict(cls.TEMPLATE[1])

    def recent(self, **environment):
        with env(**(environment or PHONE)):
            return silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels)

    def rules(self, **environment):
        with env(**(environment or PHONE)):
            return silent(ks.KnownStates, self.review, context=dict(run='RUN-148', turn='turn-1'))

    def png(self, col, row):
        return cv2.imencode('.png', self.TILES[6 * row + col])[1].tobytes()

    def ordinary(self, flagged=(), unknown=(), live=None, **environment):
        """turn.ordinary on the board of the frame, with the saved answers of this store. The readers that start node or the classifier are stand-ins: the reader flags FLAGGED,
        no cell has a badge, no cell is enhanced. The gallery holds every cell but the weathered, the plain and the outlined ones: a weathered rune and an outline go to rule b;
        a plain one goes there when it is in UNKNOWN ([(col, row, ...)]: the pixel rule of rule a says no for it, the stand-in for a look that the gallery of turn.atlas does
        not have, while the user has confirmed a clean rune of that look). LIVE: {(col, row): picture}, the cells of the live board that changed after the question."""
        labels = [INFO[name]['colour'].capitalize() for name in self.NAMES]
        asked = {(c, r) for c, r, _ in MARKED + PLAIN + OUTLINED}
        gallery = [(labels[i], self.SMALL[i]) for i in range(30) if (i % 6, i // 6) not in asked]
        small = list(self.SMALL)
        for (col, row), picture in (live or {}).items():
            small[6 * row + col] = picture
        board = np.vstack([np.hstack(small[6 * r:6 * r + 6]) for r in range(5)])
        hidden, real = [small[6 * cell[1] + cell[0]] for cell in unknown], turn.tolerant_cell_match

        def pixel_rule(cell, label, gallery_, bottom=False, mask=None):
            return not any(np.array_equal(cell, picture) for picture in hidden) and real(cell, label, gallery_, bottom=bottom, mask=mask)
        import badge_kind
        with env(**(environment or PHONE)), patch.object(turn, 'reader_flags', lambda *a, **k: set(flagged)), patch.object(special_cells, 'badges_of', lambda frame: badge_kind.NONE), \
                patch.object(turn, 'enhanced_letters', lambda framed, cells_: {}), patch.object(turn, 'tolerant_cell_match', pixel_rule):
            return silent(turn.ordinary, board, labels, gallery, review=self.review)

    def second_capture(self, name='run2', change=None, mark=1):
        """Another capture of the board of this store in its own run folder: one pixel of the last cell differs (the board is unchanged; MARK: which pixel, so that two
        captures are two pictures), CHANGE = {(col, row): picture} puts other pictures on cells. Returns the run folder."""
        half = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        half[620 + 4 * 90 + 45, 5 * 90 + 44 + mark, 0] ^= 8
        for (col, row), picture in (change or {}).items():
            half[620 + 90 * row:710 + 90 * row, 90 * col:90 * col + 90] = picture
        run = self.tmp / name
        run.mkdir()
        cv2.imwrite(str(run / 'ref.png'), half)
        return run

    def judged_on(self, run, col, row, base, states=('normal',), handling=ORDINARY, when=None, confidence=0.95):
        """A judge record for the cell COL, ROW of the capture in RUN (another item than the one of the first capture). WHEN: its time."""
        _, (key,) = ask_user.ask(run, [f'{col},{row}'], review=self.review)
        judge_store.put(self.review, judge_store.make_record(key, 'anthropic/claude-opus-5-5', dict(base=base, states=list(states), handling=handling, confidence=confidence, reason='sample'), when=when))
        return key

    def user_says(self, *groups):
        """The user himself answers these cells as normal runes of their colour: his word (the cell check then takes them by rule b, and they are clean runes for the guard)."""
        for col, row, colour in (cell for group in groups for cell in group):
            self.user(col, row, colour, 'normal')


class Gate(Board):
    def test_the_colour_policy_alone_lets_every_weathered_answer_count(self):
        """The hole: the policy of the phone tests the colour only. Each weathered record passes it; only the guard is left."""
        import judge_policy
        for col, row, colour in MARKED:
            key = self.judged(col, row, colour, ['normal'], confidence=0.95)
            self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[key], judge_policy.load(), 'phone'), OPEN, (col, row))
        with env(**PHONE):
            self.assertEqual(len(judge_store.current(self.review)[0]), len(MARKED))

    def test_rule_b_does_not_get_a_weathered_answer_that_is_true_in_colour(self):
        for col, row, colour in MARKED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        for environment in (PHONE, EMULATOR, FAKE):
            found, err = self.recent(**environment)
            self.assertEqual([a for a in found if a['provisional']], [], environment)
            self.assertEqual(sorted(found.guard), sorted((c, r) for c, r, _ in MARKED))
            for why in found.guard.values():
                self.assertTrue(why.startswith('mark guard: the picture is not a clean normal'), why)
            self.assertEqual(err.count('REFUSED: mark guard'), len(MARKED), err)
            for col, row, colour in MARKED:
                self.assertIsNone(board_answers.match(found, self.SMALL[6 * row + col], col, row, colour.capitalize(), turn.answer_pixels, flagged=NO_FLAG))
        self.assertEqual(judge_store.uses(self.review), [])                    # nothing was used, nothing was logged

    def test_rule_b_still_gets_a_plain_answer(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        found, err = self.recent()
        self.assertEqual(sorted((a['col'], a['row'], a['colour']) for a in found if a['provisional']), sorted((c, r, colour.capitalize()) for c, r, colour in PLAIN))
        self.assertEqual(found.guard, {})
        said, _ = silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG)
        self.assertIn('PROVISIONAL judge answer', said[0])

    def test_the_cover_does_not_take_a_weathered_answer(self):
        for col, row, colour in MARKED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        for environment in (PHONE, EMULATOR, FAKE):
            rules, err = self.rules(**environment)
            self.assertEqual(len(rules.guard_refused), len(MARKED))
            self.assertEqual(rules._prov_crops, {})
            self.assertEqual(sum('REFUSED: mark guard' in line for line in rules.provisional_notes), len(MARKED))
            for col, row, colour in MARKED:
                ok, why = rules.covered(self.png(col, row))
                self.assertFalse(ok)
                self.assertIn('a provisional answer for these pixels was refused: mark guard', why)
        self.assertEqual(judge_store.uses(self.review), [])

    def test_the_cover_still_takes_a_plain_answer(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        rules, err = self.rules()
        self.assertEqual(rules.guard_refused, {})
        for col, row, colour in PLAIN:
            self.assertEqual(silent(rules.covered, self.png(col, row))[0], OPEN)

    def test_the_check_before_the_touch_names_the_guard(self):
        self.judged(1, 0, 'water', ['normal'], confidence=0.95)
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        with env(**PHONE):
            pre = special_cells.PreTouch(None, review=self.review)
            _, err = silent(pre._require, self.FULL, [(2, 0, 'Water+')])           # the plain rune: covered
            with self.assertRaises(special_cells.Refused) as refused:
                silent(pre._require, self.FULL, [(1, 0, 'Water+')])
        self.assertIn('1,0:Water+ (a provisional answer for these pixels was refused: mark guard', str(refused.exception))
        self.assertTrue(any('REFUSED: mark guard' in note for note in pre.notes))

    def test_the_cell_check_stops_on_the_weathered_rune_and_names_the_guard(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.judged(1, 0, 'water', ['normal'], confidence=0.95)
        with self.assertRaises(turn.Stop) as stop:
            self.ordinary(unknown=PLAIN)
        text = str(stop.exception)
        self.assertTrue(text.startswith('unknown_or_special_cell:1,0: a provisional answer was refused: mark guard: the picture is not a clean normal water rune'), text)

    def test_the_cell_check_takes_the_plain_runes_by_rule_b(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED)                                          # the user himself answers the weathered runes and the outlines as normal: his word
        notes, err = self.ordinary(unknown=PLAIN)                                 # the gallery of the tool does not know the look of the plain runes: only an answer opens them
        text = '\n'.join(notes)
        for col, row, colour in PLAIN:
            self.assertIn(f'cell {col},{row} {colour.capitalize()}: accepted by rule b (PROVISIONAL judge answer', text)
        for col, row, colour in MARKED:
            self.assertIn(f'cell {col},{row} {colour.capitalize()}: accepted by rule b (user answered', text)

    def test_a_user_answer_is_never_judged(self):
        for col, row, colour in MARKED:
            self.user(col, row, colour, 'normal')
        with patch.object(mark_guard, 'verdict', side_effect=AssertionError('the guard was asked about a user answer')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertEqual(found.guard, {})
        self.assertEqual(sorted((a['col'], a['row']) for a in found), sorted((c, r) for c, r, _ in USER + MARKED))
        self.assertTrue(all(a['refused'] is None for a in found))
        for col, row, colour in MARKED:
            self.assertEqual(rules.covered(self.png(col, row)), OPEN)

    def test_without_a_provisional_record_the_guard_is_not_asked(self):
        with patch.object(mark_guard, 'verdict', side_effect=AssertionError('asked')), patch.object(mark_guard, 'Clean', side_effect=AssertionError('read')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertEqual(len(found), len(USER))
        self.assertEqual(rules.guard_refused, {})

    def test_the_no_entry_sign_and_the_glows_refuse_for_the_true_colour_and_for_the_colour_of_the_reader(self):
        cells_ = ((3, 1), (4, 1), (5, 1))                                      # the Light under the sign, the glowing Light, the burning Fire
        for what, colours in (('true', ('light', 'light', 'fire')), ('reader', ('fire', 'water', 'light'))):
            for state in ('normal', 'enhanced'):
                with self.subTest(colour=what, state=state):
                    for (col, row), colour in zip(cells_, colours):
                        self.judged(col, row, colour, [state], confidence=0.95)   # the newest record replaces the one before
                    found, _ = self.recent(**EMULATOR)                             # the emulator lets every colour and state count: only the guard is left
                    rules, _ = self.rules(**EMULATOR)
                    self.assertEqual([a for a in found if a['provisional']], [])
                    self.assertEqual(sorted(found.guard), sorted(cells_))
                    for col, row in cells_:
                        self.assertFalse(rules.covered(self.png(col, row))[0])
                        self.assertIn(ks.crop_hash(self.png(col, row)), rules.guard_refused)

    def test_an_enhanced_answer_needs_a_clean_enhanced_rune_of_the_user(self):
        self.judged(2, 0, 'water', ['enhanced'], confidence=0.95)                  # a plain picture, called enhanced; the user confirmed no enhanced Water
        found, _ = self.recent(**EMULATOR)
        rules, _ = self.rules(**EMULATOR)
        self.assertIn('the user has confirmed no clean enhanced water rune', found.guard[(2, 0)])
        self.assertIn('no clean enhanced water rune', next(iter(rules.guard_refused.values())))

    def test_a_clean_example_needs_the_normal_handling_and_the_state_alone(self):
        rules, _ = self.rules()
        self.assertEqual(sorted(base for base, _ in rules.clean_exemplars('normal')), sorted(colour for _, _, colour in USER))
        self.user(4, 2, 'heart', 'normal', handling='unknown')                    # the grid overlay, called normal with no handling rule: no clean example
        self.user(5, 1, 'fire', ['enhanced', 'race_mark'])                         # a state set that is not `enhanced` alone: no clean enhanced example
        rules, _ = self.rules()
        self.assertEqual(sorted(base for base, _ in rules.clean_exemplars('normal')), sorted(colour for _, _, colour in USER))
        self.assertEqual(rules.clean_exemplars('enhanced'), [])
        self.judged(1, 0, 'water', ['normal'], confidence=0.95)                    # refused by the guard
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)                    # a plain rune: it counts
        rules, _ = self.rules()
        self.assertEqual(len(rules._prov_crops), 1)
        self.assertEqual(len(rules.clean_exemplars('normal')), len(USER))         # a provisional answer is never an example, also when it counts

    def test_without_a_clean_rune_of_the_colour_nothing_opens(self):
        self.judged(5, 0, 'fire', ['normal'], confidence=0.95)
        self.assertEqual(self.recent()[0].guard, {})
        q.human_label(self.review, self.keys[(3, 0)], dict(base='fire', state=['enhanced'], handling=ORDINARY))   # the user changes his only clean Fire answer
        found, _ = self.recent()
        self.assertIn('the user has confirmed no clean normal fire rune', found.guard[(5, 0)])
        rules, _ = self.rules()
        self.assertIn('no clean normal fire rune', next(iter(rules.guard_refused.values())))

    def test_a_guard_that_cannot_run_refuses(self):
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        for broken in (patch.object(mark_guard, 'frame_marks', side_effect=ValueError('no frame')), patch.object(mark_guard, 'judge', side_effect=RuntimeError('boom')),
                       patch.object(ks.KnownStates, 'clean_exemplars', side_effect=OSError('gone'))):
            with broken:
                found, _ = self.recent()
                rules, _ = self.rules()
            self.assertIn('mark guard: the picture cannot be compared', found.guard[(2, 0)])
            self.assertEqual(len(rules.guard_refused), 1)
        with patch.object(mark_guard, 'verdict', side_effect=RuntimeError('boom')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertIn('mark guard: it cannot run', found.guard[(2, 0)])
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertIn('mark guard: it cannot run', next(iter(rules.guard_refused.values())))
        self.assertFalse(rules.covered(self.png(2, 0))[0])

    def test_the_guard_does_not_ask_who_wrote_the_record(self):
        key = self.judged(1, 0, 'water', ['normal'], confidence=0.95)
        record = judge_store.load(self.review)[key]
        clean = mark_guard.Clean(self.review)
        for who in ('judge:anthropic/claude-opus-5-5', 'app', 'user', '', None):
            ok, why = mark_guard.verdict(self.review, dict(record, who=who, model='x', confidence=1.0), clean)
            self.assertFalse(ok, who)
        other = self.judged(2, 0, 'water', ['normal'])
        plain = judge_store.load(self.review)[other]
        for who in ('judge:anthropic/claude-opus-5-5', 'app'):
            self.assertEqual(mark_guard.verdict(self.review, dict(plain, who=who), clean), OPEN)

    def test_a_record_whose_states_cannot_be_read_is_refused(self):
        key = self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        record = judge_store.load(self.review)[key]
        clean = mark_guard.Clean(self.review)
        self.assertEqual(mark_guard.verdict(self.review, record, clean), OPEN)
        for states in (None, 7, 'normal', [7], [None], {'normal': 1}):
            ok, why = mark_guard.verdict(self.review, dict(record, states=states), clean)
            self.assertFalse(ok, states)
            self.assertIn('no readable state', why)
        self.assertFalse(mark_guard.verdict(self.review, None, clean)[0])
        self.assertEqual(mark_guard.verdict(self.review, dict(record, states=[]), clean), OPEN)       # no state named = a plain rune: judged as normal
        self.assertFalse(mark_guard.verdict(self.review, dict(record, states=[], key='0' * 64), clean)[0])   # an item that does not exist

    def test_another_state_is_not_judged_and_counts_as_before(self):
        self.judged(1, 0, 'water', ['position'], confidence=0.95)
        with patch.object(mark_guard, 'judge', side_effect=AssertionError('judged')):
            rules, _ = self.rules(**EMULATOR)
        self.assertEqual(rules.guard_refused, {})
        self.assertEqual(silent(rules.kind_handling, 'position')[0], (ORDINARY, ''))


class SyntheticStore(Store):
    """The frame of the older judge tests (test_judge.Store): flat colours and no clean rune of the user. The real guard refuses every plain answer there, on every device
    class; that is why those tests take the guard out (Store.GUARD)."""

    GUARD = True

    def setUp(self):
        super().setUp()
        stand_in_reader(self)

    def test_a_flat_colour_with_no_clean_rune_of_the_user_opens_nothing(self):
        self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        self.judged(1, 0, 'water', ['enhanced'], confidence=0.95)
        board = [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]
        for environment in (EMULATOR, FAKE):
            with env(**environment):
                found, _ = silent(board_answers.recent, self.review, board=board, similar=lambda live, saved, bottom=False: True)
                rules, _ = silent(ks.KnownStates, self.review)
            self.assertEqual(list(found), [])
            self.assertEqual(sorted(found.guard), [(0, 0), (1, 0)])
            self.assertIn('the user has confirmed no clean normal fire rune', found.guard[(0, 0)])
            self.assertEqual(len(rules.guard_refused), 2)
            self.assertEqual(rules.lookup('fire', 'normal').token, None)

    def test_a_user_answer_for_a_flat_colour_makes_it_a_clean_example(self):
        self.user(1, 0, 'fire', 'normal')                                   # the next cell: nearly the same flat colour
        self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        with env(**EMULATOR):
            rules, _ = silent(ks.KnownStates, self.review)
        self.assertEqual(rules.guard_refused, {})
        self.assertEqual(silent(rules.covered, cv2.imencode('.png', self.tiles[0])[1].tobytes())[0], OPEN)


class WithoutTheGuard(Board):
    """The negative tests of Gate once more with the guard taken out in memory: the same records then open the same cells. So each refusal above is the guard's."""

    def setUp(self):
        super().setUp()
        for out in (patch.object(mark_guard, 'verdict', lambda review, record, clean_of: OPEN), patch.object(mark_guard, 'live', lambda cell, question, bottom=False, flagged=None: OPEN)):
            out.start()
            self.addCleanup(out.stop)
        for col, row, colour in MARKED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)

    def test_rule_b_gets_every_weathered_answer(self):
        for environment in (PHONE, EMULATOR, FAKE):
            found, _ = self.recent(**environment)
            self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), sorted((c, r) for c, r, _ in MARKED))
            for col, row, colour in MARKED:
                said, _ = silent(board_answers.match, found, self.SMALL[6 * row + col], col, row, colour.capitalize(), turn.answer_pixels, flagged=NO_FLAG)
                self.assertIn('PROVISIONAL judge answer', said[0])

    def test_the_cover_takes_every_weathered_answer(self):
        rules, _ = self.rules()
        for col, row, colour in MARKED:
            self.assertEqual(silent(rules.covered, self.png(col, row))[0], OPEN)

    def test_the_check_before_the_touch_lets_the_weathered_rune_pass(self):
        with env(**PHONE):
            pre = special_cells.PreTouch(None, review=self.review)
            silent(pre._require, self.FULL, [(1, 0, 'Water+')])

    def test_the_cell_check_takes_the_weathered_runes_by_rule_b(self):
        for col, row, colour in PLAIN + OUTLINED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        notes, _ = self.ordinary(unknown=PLAIN)
        text = '\n'.join(notes)
        for col, row, colour in MARKED + PLAIN + OUTLINED:
            self.assertIn(f'cell {col},{row} {colour.capitalize()}: accepted by rule b (PROVISIONAL judge answer', text)

    def test_the_marks_of_order_136_open_with_the_colour_that_the_policy_takes(self):
        for (col, row), colour in (((3, 1), 'fire'), ((4, 1), 'water'), ((5, 1), 'light')):
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        found, _ = self.recent(**EMULATOR)
        self.assertEqual(len([a for a in found if a['provisional']]), len(MARKED) + 3)


if __name__ == '__main__':
    unittest.main()
