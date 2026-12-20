"""Work order 104 round 2 (review 104, Medium 2): the core rules of `--overlay` WITHOUT the recordings of the main folder.

The cells come from `fixtures/overlay104/cells.npz` (13 crops of 90x90 pixels, the rune only: no HUD, no name, no number; made by make_wo104_fixtures.py from the boards of 2026-12-16
and of the send m51): one plain rune of each colour under the grid, a real glass shield (ordinary and on an enhanced Heart), a real no-entry sign on a Water rune, two frost hearts that
only the symbol reads, a rune under flames, a shocked Water. A synthetic board of 30 such crops is a frame for `overlay_board_check`, the exposure check and `PreTouch._overlay_cells`.
Skipped tests: none (all 29 run without the main folder; the 25 recorded tests of test_wo104_overlay.py all skip without it).
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import marks
import overlay_read
import special_cells

FIXTURE = HERE / 'fixtures' / 'overlay104' / 'cells.npz'
_data = np.load(FIXTURE)
CELLS = {str(n): c for n, c in zip(_data['names'], _data['cells'])}
LETTERS = 'wfgldh'
NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart']
PATTERN = [[(x + 2 * y) % 6 for x in range(6)] for y in range(5)]   # no line of three
HIDE = 'flames_hidden'


def synthetic_plan(path, extra='', shields=(), first=None, rows=None, rule='clear_none'):
    rows = rows or [[NAMES[v] for v in PATTERN[y]] for y in range(5)]
    text = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(rows[y]) for y in range(5)) + '\n[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in path) + '\n'
    cleared = overlay_read.first_dissolve(text, path)[2] if first is None else first
    text += '[TOS] FIRST_WAVE_CLEARED=' + ' '.join(f'{x},{y}' for x, y in sorted(cleared)) + '\n'
    if shields:
        text += '[TOS] SHIELD_CELLS=' + ' '.join(f'{x},{y}' for x, y in shields) + ' (test)\n[TOS] SHIELD_RESULT=cleared 0 of %d (first batch 0); rule %s ok\n' % (len(shields), rule)
    return text + extra + '[TOS] DRY_RUN=1 (no touch sent)\n'


def board_frame(plan_text, hidden=(), replace=None):
    """A 540x1170 frame: every cell of the typed board is the plain crop of its colour; the cells in HIDDEN show the flames crop; REPLACE {cell: crop name} pastes another crop."""
    letters = special_cells.plan_letters(plan_text)
    frame = np.zeros((1170, 540, 3), np.uint8)
    for (x, y), letter in letters.items():
        name = HIDE if (x, y) in set(hidden) else (replace or {}).get((x, y), 'plain_' + letter)
        frame[620 + 90 * y:620 + 90 * y + 90, 90 * x:90 * x + 90] = CELLS[name]
    return frame


PATH = [(0, 0), (1, 0)]


def keep_of(text, path=PATH):
    return drag.overlay_compare_cells(text, path) or set(path)


class Readers(unittest.TestCase):
    def test_the_plain_crops_read_by_hue_and_symbol(self):
        frame = board_frame(synthetic_plan(PATH))
        for (x, y), reading in overlay_read.read_board(frame).items():
            self.assertEqual((reading.letter, reading.how), (LETTERS[PATTERN[y][x]], 'hue+symbol'), (x, y))

    def test_the_symbol_reads_the_frost_hearts_that_the_hue_vote_cannot(self):
        for name in ('frost_heart_symbol_a', 'frost_heart_symbol_b'):
            frame = board_frame(synthetic_plan(PATH), replace={(5, 0): name})   # (5,0) is a Heart in the pattern
            self.assertIsNone(marks.read_cell(frame, 5, 0)[0], name)
            reading = overlay_read.read_cell(frame, 5, 0)
            self.assertEqual((reading.letter, reading.how), ('h', 'symbol'), name)

    def test_a_rune_under_flames_reads_nothing(self):
        frame = board_frame(synthetic_plan(PATH), hidden={(0, 3)})
        self.assertEqual((overlay_read.read_cell(frame, 0, 3).letter, overlay_read.read_cell(frame, 0, 3).how), (None, None))

    def test_two_confident_readings_that_differ_name_nothing(self):
        import symbol_runes
        frame = board_frame(synthetic_plan(PATH))
        with patch.object(symbol_runes, 'read_symbol', return_value=('Dark', 0.95, 0.60)):
            reading = overlay_read.read_cell(frame, 1, 1)   # a Heart by the hue
        self.assertEqual((reading.letter, reading.how), (None, 'conflict'))


class Gate(unittest.TestCase):
    def setUp(self):
        overlay_read._PASSED.clear()

    """`drag.overlay_board_check`: the typed board against the frame, the hidden kept cells, the number of readable cells and the exposure of the unverified cells."""
    def check(self, text, frame, path=PATH):
        return drag.overlay_board_check(frame, text, keep_of(text, path))

    def test_a_board_that_reads_and_agrees_passes_and_says_so(self):
        text = synthetic_plan(PATH)
        line = self.check(text, board_frame(text))
        self.assertIn('plan board agrees with 30 readable cells', line)
        self.assertIn('no unverified cell', line)

    def test_a_changed_cell_refuses_with_the_cell_named_on_the_route_and_off_it(self):
        text = synthetic_plan(PATH)
        for cell in ((0, 0), (4, 3)):   # a route cell and an ignored cell that reads
            with self.subTest(cell=cell):
                other = 'plain_' + LETTERS[(PATTERN[cell[1]][cell[0]] + 1) % 6]
                with self.assertRaises(drag.GuardRefusal) as caught:
                    self.check(text, board_frame(text, replace={cell: other}))
                self.assertIn(f'{cell[0]},{cell[1]} plan', str(caught.exception))

    def test_a_hidden_route_cell_refuses(self):
        text = synthetic_plan(PATH)
        with self.assertRaises(drag.GuardRefusal) as caught:
            self.check(text, board_frame(text, hidden={(1, 0)}))
        self.assertIn('hidden by the overlay', str(caught.exception))
        self.assertIn('1,0', str(caught.exception))

    def test_at_least_twelve_cells_must_read(self):
        text = synthetic_plan(PATH)
        cells = [(x, y) for y in range(5) for x in range(6) if (x, y) not in PATH]
        self.check(text, board_frame(text, hidden=cells[:16]))   # 14 read: no refusal of the count (the exposure check is the next layer, no rule line: passes)
        with self.assertRaises(drag.GuardRefusal) as caught:
            self.check(text, board_frame(text, hidden=cells[:19]))   # 11 read
        self.assertIn('Only 11 of 30 cells', str(caught.exception))
        self.check(text, board_frame(text, hidden=cells[:18]))   # 12 read: the limit itself passes

    def test_the_exposure_refusal_acts_in_the_gate(self):
        """Review 104, Medium 2: with the refusal of `overlay_board_check` switched off this test fails (the other exposure tests call `overlay_read.exposure` only)."""
        for extra in ('[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n', '[TOS] EDGE_NO_CLEAR_CELLS=0,3 4,3\n', '[TOS] CURSE_CELLS=0,3\n', '[TOS] PUZZLE_PLAN=1\n'):
            with self.subTest(extra=extra):
                text = synthetic_plan(PATH, extra=extra)
                frame = board_frame(text, hidden={(3, 3), (4, 3)})   # with (5,3) read, 3,3-4,3-5,3 can form
                with self.assertRaises(drag.GuardRefusal) as caught:
                    self.check(text, frame)
                self.assertIn('Unverified cells outside the route and the first batch could break the plan', str(caught.exception))
        quiet = synthetic_plan(PATH)
        self.assertIn('combo count could differ', self.check(quiet, board_frame(quiet, hidden={(3, 3), (4, 3)})))   # no rule line: logged, not refused

    def test_a_later_batch_of_the_shield_plan_is_followed_through_the_gate(self):
        """The wrong cell 0,3 (typed Light, unverified) leaves the first batch (the Water line 1,3 2,3 3,3) as planned; after the fall a Fire line 0,3 1,3 2,3 holds the shielded rune 2,3
        (the shield at 2,2 fell on it) and the rule clear_none breaks in batch 2. The first-batch window test said 'damage only' for this plan (review 104, Medium 1)."""
        rows = [['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'], ['Wood', 'Light', 'Dark', 'Heart', 'Water', 'Fire'], ['Dark', 'Fire', 'Fire', 'Wood', 'Wood', 'Light'],
                ['Light', 'Water', 'Water', 'Water', 'Dark', 'Heart'], ['Wood', 'Light', 'Dark', 'Heart', 'Water', 'Fire']]
        path = [(3, 2), (4, 2)]   # two Wood runes: the swap changes nothing
        text = synthetic_plan(path, shields=[(2, 2)], rows=rows)
        board, shield, first = overlay_read.first_dissolve(text, path)
        self.assertEqual(first, {(1, 3), (2, 3), (3, 3)})
        self.assertEqual(overlay_read.cascade(board, shield)[0], [0])   # as typed the shield survives every batch
        wrong = {**board, (0, 3): 'f'}
        self.assertEqual(overlay_read.cascade(wrong, shield)[0], [0, 1])   # with a Fire at 0,3 it dissolves in batch 2
        frame = board_frame(text, hidden={(0, 3)})
        with self.assertRaises(drag.GuardRefusal) as caught:
            self.check(text, frame, path)
        self.assertIn('glass-shielded runes dissolve in some batch', str(caught.exception))
        self.assertIn('0,3=f (typed l)', str(caught.exception))
        far = synthetic_plan(path, shields=[(2, 2)], rows=rows)   # the same plan with the unverified cell somewhere harmless: passes
        line = self.check(far, board_frame(far, hidden={(5, 4)}), path)
        self.assertIn('shield rule clear_none holds', line)

    def test_a_shield_rule_that_the_typed_board_itself_breaks_is_not_judged(self):
        rows = [['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'], ['Wood', 'Light', 'Dark', 'Heart', 'Water', 'Fire'], ['Dark', 'Fire', 'Fire', 'Wood', 'Wood', 'Light'],
                ['Light', 'Water', 'Water', 'Water', 'Dark', 'Heart'], ['Wood', 'Light', 'Dark', 'Heart', 'Water', 'Fire']]
        path = [(3, 2), (4, 2)]
        text = synthetic_plan(path, shields=[(2, 3)], rows=rows)   # the shield sits IN the planned Water line: clear_none is already broken
        with self.assertRaises(drag.GuardRefusal) as caught:
            self.check(text, board_frame(text, hidden={(5, 4)}), path)
        self.assertIn('cannot be judged', str(caught.exception))

    def test_too_many_unverified_cells_for_the_budget_are_refused_with_a_shield_rule(self):
        rows = [['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'], ['Wood', 'Light', 'Dark', 'Heart', 'Water', 'Fire'], ['Dark', 'Fire', 'Fire', 'Wood', 'Wood', 'Light'],
                ['Light', 'Water', 'Water', 'Water', 'Dark', 'Heart'], ['Wood', 'Light', 'Dark', 'Heart', 'Water', 'Fire']]
        path = [(3, 2), (4, 2)]
        text = synthetic_plan(path, shields=[(2, 2)], rows=rows)
        risk = overlay_read.exposure(text, path, {(x, y) for x in range(6) for y in range(5)} - set(path) - {(1, 3), (2, 3), (3, 3), (2, 2)})
        self.assertTrue(risk.refused)
        self.assertIn('cannot be checked', risk.why)


class ExposureRules(unittest.TestCase):
    def setUp(self):
        overlay_read._PASSED.clear()

    """overlay_read.exposure on the synthetic board of no line (moved here from test_wo104_overlay.py: it needs no recording)."""
    def test_the_synthetic_board_has_no_line_and_the_swap_makes_none(self):
        self.assertEqual(overlay_read.first_dissolve(synthetic_plan(PATH), PATH)[2], set())

    def test_nothing_unverified_costs_nothing(self):
        risk = overlay_read.exposure(synthetic_plan(PATH), PATH, set())
        self.assertEqual((risk.judged, risk.refused, risk.windows), (True, False, []))

    def test_unverified_cells_that_cannot_complete_a_line_cost_nothing(self):
        risk = overlay_read.exposure(synthetic_plan(PATH), PATH, {(5, 4)})
        self.assertEqual((risk.judged, risk.refused, risk.windows), (True, False, []))
        self.assertIn('cannot complete any line', risk.why)

    def test_a_window_that_can_form_without_a_rule_line_is_a_combo_difference_only(self):
        risk = overlay_read.exposure(synthetic_plan(PATH), PATH, {(3, 3), (4, 3)})
        self.assertTrue(risk.windows)
        self.assertFalse(risk.refused)
        self.assertIn('combo count could differ', risk.why)
        self.assertIn('join planned groups', risk.why)

    def test_a_window_with_another_first_batch_rule_line_refuses(self):
        for line in ('[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n', '[TOS] WANT_GROUP_RESULT=2 groups ok\n', '[TOS] START_PORTRAIT_RESULT=ok\n', '[TOS] EDGE_NO_CLEAR_CELLS=0,0\n', '[TOS] PUZZLE_PLAN=x\n'):
            with self.subTest(line=line):
                risk = overlay_read.exposure(synthetic_plan(PATH, extra=line), PATH, {(3, 3), (4, 3)})
                self.assertTrue(risk.refused, risk.why)
                self.assertIn('rule line', risk.why)

    def test_the_touch_lines_are_no_rule_lines(self):
        text = synthetic_plan(PATH, extra='[TOS] TOUCH_RESULT=2 column(s) ok\n[TOS] TOUCH_TARGET=5\n[TOS] TOUCH_GROUPS=5 group(s)\n')
        self.assertEqual(overlay_read.rule_lines(text), [])

    def test_a_route_that_does_not_reproduce_the_plan_cannot_be_judged(self):
        wrong = synthetic_plan(PATH, extra='[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n', first={(0, 0), (1, 0), (2, 0)})
        risk = overlay_read.exposure(wrong, PATH, {(3, 3)})
        self.assertEqual((risk.judged, risk.refused), (False, True))
        self.assertIn('cannot be judged', risk.why)
        quiet = synthetic_plan(PATH, first={(0, 0), (1, 0), (2, 0)})
        risk = overlay_read.exposure(quiet, PATH, {(3, 3)})
        self.assertEqual((risk.judged, risk.refused), (False, False))

    def test_a_passed_check_is_reused_for_a_subset_and_not_for_another_cell(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        big = {(3, 3), (4, 3), (5, 3)}
        first = overlay_read.exposure(text, PATH, big)
        self.assertFalse(first.refused)
        again = overlay_read.exposure(text, PATH, {(3, 3)})
        self.assertIn('earlier frame', again.why)
        other = overlay_read.exposure(text, PATH, {(3, 3), (1, 4)})
        self.assertNotIn('earlier frame', other.why)

    def test_the_shield_rules_of_the_plan(self):
        ok = overlay_read.shield_rule_ok
        self.assertEqual([ok('clear_none', 0, 2), ok('clear_none', 1, 2), ok('clear_all', 2, 2), ok('clear_all', 1, 2), ok('keep_one', 1, 2), ok('keep_one', 2, 2), ok('keep:2', 0, 2), ok('keep:2', 1, 2), ok('floor', 0, 2)],
                         [True, False, True, False, True, False, True, False, None])


class Flags(unittest.TestCase):
    """`PreTouch._overlay_cells`: every reader flag on a cell of the route or the first batch refuses; off them a flag is taken for the overlay except an unclear shield or sign."""
    PLAN = synthetic_plan(PATH)
    KEEP = {(0, 0), (1, 0)}   # (0,0) Water, (1,0) Fire

    def run_cells(self, label, cell, crop, overlay='frost', rest=None, keep=None):
        pre = special_cells.PreTouch(None, review=Path('.'), route=PATH, plan_text=self.PLAN, overlay=overlay, overlay_keep=keep or self.KEEP)
        pre._flagged = [(cell[0], cell[1], label)]
        frame = board_frame(self.PLAN, replace={cell: crop} if crop else None)
        seen = type('Seen', (), {'cells': {}})()
        with patch.object(marks, 'find_overlays', return_value={overlay}):
            return pre._overlay_cells(frame, rest if rest is not None else {cell}, marks.Marks(None, None, set()), seen)

    def test_the_real_noentry_sign_on_a_kept_water_cell_refuses_under_every_overlay(self):
        for overlay in ('frost', 'burn', 'grid'):
            with self.subTest(overlay=overlay):
                with self.assertRaises(special_cells.Refused) as caught:
                    self.run_cells('Water%', (0, 0), 'noentry_water', overlay)
                self.assertIn('0,0 flag Water%', str(caught.exception))
                self.assertIn('no-entry sign score', str(caught.exception))

    def test_the_real_shield_on_an_enhanced_heart_refuses_on_a_kept_cell_under_every_overlay(self):
        """Review 104, High 1: the shield of send m51 (rim score 0.54) was called plain. (5,0) is a Heart: it joins the kept cells."""
        for overlay in ('frost', 'burn', 'grid'):
            with self.subTest(overlay=overlay):
                with self.assertRaises(special_cells.Refused) as caught:
                    self.run_cells('Heart+', (5, 0), 'shield_enhanced_heart', overlay, keep={(0, 0), (1, 0), (5, 0)})
                self.assertIn('5,0 flag Heart+', str(caught.exception))
                self.assertIn('glass-shield rim score 0.5', str(caught.exception))

    def test_every_flag_letter_refuses_on_a_kept_cell_also_on_a_plain_rune(self):
        for label in ('Water+', 'Water%', 'Water^', 'Water&', 'Water$', 'Water#', 'Water~', 'Water!', 'Water+&', 'Water'):
            with self.subTest(label=label):
                with self.assertRaises(special_cells.Refused) as caught:
                    self.run_cells(label, (0, 0), None)
                self.assertIn('the reader flags a cell of the route or of the first batch', str(caught.exception))
                self.assertIn('HAND', str(caught.exception))

    def test_a_cell_that_cannot_be_read_on_the_route_refuses_before_the_flags(self):
        pre = special_cells.PreTouch(None, review=Path('.'), route=PATH, plan_text=self.PLAN, overlay='burn', overlay_keep=self.KEEP)
        pre._flagged = []
        frame = board_frame(self.PLAN, hidden={(1, 0)})
        with patch.object(marks, 'find_overlays', return_value={'burn'}):
            with self.assertRaises(special_cells.Refused) as caught:
                pre._overlay_cells(frame, set(), marks.Marks(None, None, set()), type('Seen', (), {'cells': {}})())
        self.assertIn('the overlay hides', str(caught.exception))

    def test_a_flag_off_the_route_is_taken_for_the_overlay(self):
        for label in ('Fire$', 'Fire&', 'Fire#', 'Fire^'):
            self.assertEqual(self.run_cells(label, (3, 3), None), {(3, 3)}, label)
        self.assertEqual(self.run_cells('Light+', (3, 3), None), {(3, 3)})   # a plain rune: the rim score is low

    def test_an_unclear_shield_off_the_route_refuses_at_its_limit(self):
        import state_kinds
        for score, refused in ((0.55, False), (0.56, True), (0.90, True)):
            with self.subTest(score=score), patch.object(state_kinds, 'blessed_score', return_value=score):
                if refused:
                    with self.assertRaises(special_cells.Refused) as caught:
                        self.run_cells('Light+', (3, 3), None)
                    self.assertIn('flags a cell off the route', str(caught.exception))
                else:
                    self.assertEqual(self.run_cells('Light+', (3, 3), None), {(3, 3)})

    def test_a_real_shield_off_the_route_refuses_and_a_sign_at_its_limit_too(self):
        with self.assertRaises(special_cells.Refused):
            self.run_cells('Light+', (3, 3), 'shield_ordinary')
        for score, refused in ((0.64, False), (0.65, True)):
            with self.subTest(score=score), patch.object(marks, 'noentry_scores', return_value=np.full((5, 6), score)):
                if refused:
                    with self.assertRaises(special_cells.Refused):
                        self.run_cells('Fire%', (3, 3), None)
                else:
                    self.assertEqual(self.run_cells('Fire%', (3, 3), None), {(3, 3)})


class Fixtures(unittest.TestCase):
    def test_the_fixture_is_small_and_has_no_screen(self):
        self.assertEqual(sorted(CELLS)[0], 'flames_hidden')
        self.assertEqual({c.shape for c in CELLS.values()}, {(90, 90, 3)})
        self.assertLess(FIXTURE.stat().st_size, 400000)


if __name__ == '__main__':
    unittest.main()
