"""Work order 104 round 2 (review 104, Medium 2): the core rules of `--overlay` WITHOUT the recordings of the main folder.

The cells come from `fixtures/overlay104/cells.npz` (13 crops of 90x90 pixels, the rune only: no HUD, no name, no number; made by make_wo104_fixtures.py from the boards of 2026-12-16
and of the send m51): one plain rune of each colour under the grid, a real glass shield (ordinary and on an enhanced Heart), a real no-entry sign on a Water rune, two frost hearts that
only the symbol reads, a rune under flames, a shocked Light (its name in the file is `shocked_water`). A synthetic board of 30 such crops is a frame for `overlay_board_check`, the exposure
check and `PreTouch._overlay_cells`. Skipped tests: none (all run without the main folder; the recorded tests of test_wo104_overlay.py all skip without it).
"""
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import marks
import overlay_read
import replay104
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

    def test_a_plan_whose_rule_the_first_batch_cannot_judge_refuses_a_hidden_corner(self):
        """Issue #162 (review 104 round 3, Low 1): the hidden cell 5,4 can complete no line of three after the move, so the window test alone lets each of these plans pass."""
        for line in ('NO_SOLVABLE_RESULT=Fire:0 ok', 'DISSOLVE_LATER_RESULT=0,3:batch2 of 2 batches, batch 1 colours Wood (no skyfall assumed) ok', 'CLEAR_ALL_TARGET=Heart:3 (every rune of the type)'):
            with self.subTest(line=line):
                text = synthetic_plan(PATH, extra=f'[TOS] {line}\n')
                with self.assertRaises(drag.GuardRefusal) as caught:
                    self.check(text, board_frame(text, hidden={(5, 4)}))
                self.assertIn(line.split('=')[0], str(caught.exception))
                self.assertIn('no unverified cell', self.check(text, board_frame(text)))   # each cell reads: the plan passes as before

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
        for line in ('[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n', '[TOS] L_GROUPS_RESULT=2/2 ok\n', '[TOS] START_PORTRAIT_RESULT=ok\n', '[TOS] PUZZLE_PLAN=x\n', '[TOS] FIRST_WAVE_HAVE_TARGET=Fire:5\n', '[TOS] FIRST_WAVE_TARGET=2\n'):   # the TARGET lines too
            with self.subTest(line=line):
                risk = overlay_read.exposure(synthetic_plan(PATH, extra=line), PATH, {(3, 3), (4, 3)})
                self.assertTrue(risk.refused, risk.why)
                self.assertIn('rule line', risk.why)

    def test_a_rule_about_every_batch_refuses_any_unverified_cell_even_one_that_cannot_complete_a_line(self):
        """Review 104 round 2, Low 1: those lines are judged on the first batch only by the window test; the cascade follows the shield rule only. Stricter: no judgement, refusal."""
        lines = {'EDGE_NO_CLEAR_CELLS': '[TOS] EDGE_NO_CLEAR_CELLS=0,2\n', 'CURSE_CELLS': '[TOS] CURSE_CELLS=0,2\n', 'AVOID_CLEAR_RESULT': '[TOS] AVOID_CLEAR_RESULT=Fire locked_cleared=0 ok\n',
                 'RESERVE_RESULT': '[TOS] RESERVE_RESULT=Fire:3 ok\n', 'TWO_MATCH': '[TOS] TWO_MATCH=Fire (dissolve at a run of 2)\n', 'KEEP_RESULT': '[TOS] KEEP_RESULT=kept f ok\n',
                 'CURSE_RESULT': '[TOS] CURSE_RESULT=ok\n', 'NO_SOLVABLE_RESULT': '[TOS] NO_SOLVABLE_RESULT=Fire:0 ok\n', 'DISSOLVE_LATER_RESULT': '[TOS] DISSOLVE_LATER_RESULT=0,3:batch2 ok\n',
                 'CLEAR_ALL_TARGET': '[TOS] CLEAR_ALL_TARGET=Heart:3\n', 'TOTAL_COMBOS_TARGET': '[TOS] TOTAL_COMBOS_TARGET=7 (exactly)\n', 'TOTAL_COMBOS_RESULT': '[TOS] TOTAL_COMBOS_RESULT=7/7 replay ok\n',
                 'WANT_GROUP_TARGET': '[TOS] WANT_GROUP_TARGET=Water:5\n', 'WANT_GROUP_RESULT': '[TOS] WANT_GROUP_RESULT=Water:5 ok\n', 'CONVERT_TARGET': '[TOS] CONVERT_TARGET=Heart count=3\n',
                 'CONVERT_RESULT': '[TOS] CONVERT_RESULT=start Heart replay ok\n', 'TYPE_RUNES_RESULT': '[TOS] TYPE_RUNES_RESULT=Fire 6 of 6 at least (first batch 3) ok\n',
                 'MOST_COMBOS_RESULT': '[TOS] MOST_COMBOS_RESULT=2 of 4 at most ok\n'}
        self.assertEqual(set(lines), set(overlay_read.EVERY_BATCH_LINES))
        for name, line in lines.items():
            with self.subTest(name):
                text = synthetic_plan(PATH, extra=line)
                self.assertEqual(overlay_read.every_batch_lines(text), [name])
                risk = overlay_read.exposure(text, PATH, {(5, 4)})   # a corner cell that cannot complete any window after the move
                self.assertTrue(risk.refused, risk.why)
                self.assertIn('speak about every batch', risk.why)
                self.assertFalse(overlay_read.exposure(text, PATH, set()).refused)   # nothing unverified: nothing to judge
        plain = overlay_read.exposure(synthetic_plan(PATH), PATH, {(5, 4)})
        self.assertFalse(plain.refused)

    # The other *_RESULT and *_TARGET lines of the solver. For the first group the window test is enough: a hidden cell can break such a demand only by a line of three in the first batch.
    FIRST_BATCH = {'FIRST_WAVE_HAVE_TARGET', 'FIRST_WAVE_HAVE_RESULT', 'FIRST_WAVE_HAVE_ENHANCED_TARGET', 'FIRST_WAVE_HAVE_ENHANCED_RESULT', 'FIRST_WAVE_NO_RESULT', 'FIRST_ATTR_COMBOS_TARGET',
                   'FIRST_ATTR_COMBOS_RESULT', 'MECH_TARGET', 'COLOUR_RUNES_RESULT', 'SQUARES_RESULT', 'L_GROUPS_RESULT', 'SHAPE_TARGET', 'SHAPE_RESULT', 'START_PORTRAIT_RESULT',
                   'EQUAL_GROUPS_RESULT'}   # (the last one: work order 179)
    OTHER_REASON = {'SHIELD_RESULT': 'its rule is followed through every batch', 'FROZEN_RESULT': 'a frozen rune is in no group, whatever the other runes are', 'PREFER_RESULT': 'a wish, no demand',
                    'TOUCH_RESULT': 'touches of the columns, no dissolve', 'ONE_TOUCH_RESULT': 'the cells of the route, no dissolve'}

    def test_each_result_line_of_the_solver_is_in_the_list_or_has_a_reason(self):
        """Issue #162: KEEP_RESULT was missing in EVERY_BATCH_LINES for some hours. A new line of the solver fails here until somebody decides: into the list (it speaks about every batch, or
        a hidden cell breaks it with no line of three), or into the tables above."""
        names, built = set(), set()
        for file in (HERE.parents[3] / 'phone').glob('*.js'):
            if not file.name.startswith(('test-', 'bench-')):
                for name, suffix in re.findall(r'([A-Z][A-Z_]*|\})_(RESULT|TARGET)=', file.read_text(encoding='utf-8')):
                    names.add(f'{name}_{suffix}') if name != '}' else built.add((file.name, suffix))
        self.assertEqual(built, {('mech-mode.js', 'RESULT')}, 'a name that the program puts together: SQUARES_RESULT and L_GROUPS_RESULT are in the table')
        names |= {'SQUARES_RESULT', 'L_GROUPS_RESULT'}
        listed = {n for n in overlay_read.EVERY_BATCH_LINES if n.endswith(('_RESULT', '_TARGET'))}
        self.assertEqual(names, listed | self.FIRST_BATCH | set(self.OTHER_REASON))
        self.assertFalse(listed & (self.FIRST_BATCH | set(self.OTHER_REASON)))

    def test_a_shield_decision_whose_total_is_not_the_shield_cells_cannot_be_judged(self):
        text = synthetic_plan(PATH, shields=[(0, 4), (1, 4)])
        self.assertFalse(overlay_read.exposure(text, PATH, {(5, 0)}).refused)
        wrong = text.replace('cleared 0 of 2', 'cleared 0 of 3')
        risk = overlay_read.exposure(wrong, PATH, {(5, 0)})
        self.assertTrue(risk.refused)
        self.assertIn('SHIELD_CELLS names 2', risk.why)
        no_cells = '\n'.join(l for l in text.splitlines() if 'SHIELD_CELLS' not in l) + '\n'
        risk = overlay_read.exposure(no_cells, PATH, {(5, 0)})
        self.assertTrue(risk.refused)
        self.assertIn('names none', risk.why)

    def test_the_touch_lines_are_no_rule_lines(self):
        text = synthetic_plan(PATH, extra='[TOS] TOUCH_RESULT=2 column(s) ok\n[TOS] TOUCH_TARGET=5\n[TOS] TOUCH_GROUPS=5 group(s)\n')
        self.assertEqual(overlay_read.rule_lines(text), [])

    def test_a_wish_is_no_rule_line(self):
        """Work order 170 (`--prefer`): no demand can break when a cell of a window has another colour: the plan is judged as the one without the line, for the same cells of the test above."""
        text = synthetic_plan(PATH, extra='[TOS] PREFER=Fire (a wish)\n[TOS] PREFER_RESULT=f 5 of 6 (first batch 3) ok\n')
        self.assertEqual((overlay_read.rule_lines(text), overlay_read.every_batch_lines(text)), ([], []))
        for cells in ({(3, 3), (4, 3)}, {(5, 4)}):
            self.assertEqual(overlay_read.exposure(text, PATH, cells), overlay_read.exposure(synthetic_plan(PATH), PATH, cells))
        self.assertEqual(overlay_read.rule_lines(text + '[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n'), ['FIRST_WAVE_NO_RESULT'])

    def test_a_shield_plan_that_the_route_does_not_reproduce_is_refused_even_without_another_rule_line(self):
        wrong = synthetic_plan(PATH, shields=[(0, 4)], first={(0, 0), (1, 0), (2, 0)})
        self.assertEqual(overlay_read.rule_lines(wrong), [])
        risk = overlay_read.exposure(wrong, PATH, {(5, 0)})
        self.assertEqual((risk.judged, risk.refused), (False, True))
        self.assertIn('cannot be judged', risk.why)

    def test_a_shield_count_that_the_typed_board_does_not_give_cannot_be_judged(self):
        """Review 104 round 3, Low 2: the rule keep_one holds for 0 and for 1 dissolved shields, so only the count of the plan says that the replay is another plan."""
        text = synthetic_plan(PATH, shields=[(0, 4), (1, 4)], rule='keep_one')
        self.assertFalse(overlay_read.exposure(text, PATH, {(5, 0)}).refused)
        risk = overlay_read.exposure(text.replace('cleared 0 of 2', 'cleared 1 of 2'), PATH, {(5, 0)})
        self.assertEqual((risk.judged, risk.refused), (False, True))
        self.assertIn('does not reproduce the plan (1, rule keep_one)', risk.why)

    def test_a_route_that_does_not_reproduce_the_plan_cannot_be_judged(self):
        wrong = synthetic_plan(PATH, extra='[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n', first={(0, 0), (1, 0), (2, 0)})
        risk = overlay_read.exposure(wrong, PATH, {(3, 3)})
        self.assertEqual((risk.judged, risk.refused), (False, True))
        self.assertIn('cannot be judged', risk.why)
        quiet = synthetic_plan(PATH, first={(0, 0), (1, 0), (2, 0)})
        risk = overlay_read.exposure(quiet, PATH, {(3, 3)})
        self.assertEqual((risk.judged, risk.refused), (False, False))

    def runs(self, text, cells):
        """(Exposure, boards enumerated) of one exposure call: the boards are counted at `cascade_fast`, the function that the enumeration calls for every board."""
        calls = []
        real = overlay_read.cascade_fast
        with patch.object(overlay_read, 'cascade_fast', lambda *a: calls.append(1) or real(*a)):
            return overlay_read.exposure(text, PATH, cells), len(calls)

    def test_a_passed_check_is_reused_for_a_subset_and_not_for_another_cell(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        big = {(3, 3), (4, 3), (5, 3)}
        first, boards = self.runs(text, big)
        self.assertFalse(first.refused)
        self.assertEqual(boards, 6 ** 3)
        again, boards = self.runs(text, {(3, 3)})
        self.assertIn('verdict of the gate frame', again.why)
        self.assertEqual(boards, 0)
        other, boards = self.runs(text, {(3, 3), (1, 4)})
        self.assertNotIn('verdict of the gate frame', other.why)
        self.assertEqual(boards, 6 ** 2)

    def test_a_refused_check_is_never_the_answer_of_a_later_one(self):
        """Review 104 round 3, Low 2: with a refused enumeration stored like a passed one, the second question passed."""
        text = synthetic_plan(PATH, shields=[(2, 3)])   # 2,3 with the unverified 3,3 and 4,3: a line of three through the shield
        for cells in ({(3, 3), (4, 3)}, {(3, 3), (4, 3)}):
            risk = overlay_read.exposure(text, PATH, cells)
            self.assertTrue(risk.refused)
            self.assertIn('the shield rule clear_none breaks', risk.why)
        self.assertEqual(overlay_read._PASSED, [])

    CELLS10 = [(x, y) for y in (0, 1) for x in range(6) if (x, y) not in PATH][:10]   # the shape of m390: ten unverified cells, far from the shield

    def test_review_104_medium_ten_cells_on_the_gate_frame_and_the_same_ten_on_the_live_frame_enumerate_once(self):
        """The case of m390 that the reuse rule of round 2 missed: the live frame has the SAME ten cells (more than 5, more than 3)."""
        text = synthetic_plan(PATH, shields=[(0, 4)])
        ten = set(self.CELLS10)
        self.assertEqual(len(ten), 10)
        first, boards = self.runs(text, ten)
        self.assertFalse(first.refused, first.why)
        self.assertEqual(boards, 16176)   # the typed board and every assignment with at most 3 wrong cells
        same, boards = self.runs(text, ten)
        self.assertEqual(boards, 0)
        self.assertIn('verdict of the gate frame', same.why)
        for size in (9, 6):   # a subset of more than 5 cells: the bounded check of the gate frame is the same bounded question
            with self.subTest(size=size):
                sub, boards = self.runs(text, set(self.CELLS10[:size]))
                self.assertEqual(boards, 0)
                self.assertIn('verdict of the gate frame', sub.why)
        for size in (3, 2, 1):   # at most 3 cells: every assignment of them has at most 3 wrong cells
            with self.subTest(size=size):
                self.assertEqual(self.runs(text, set(self.CELLS10[:size]))[1], 0)
        for size in (4, 5):   # 4 or 5 cells are checked against EVERY colour (7,776 boards at most): the bounded check of ten cells does not cover that, so it is computed again
            with self.subTest(size=size):
                sub, boards = self.runs(text, set(self.CELLS10[:size]))
                self.assertEqual(boards, 6 ** size)
                self.assertNotIn('verdict of the gate frame', sub.why)

    def test_the_check_of_a_subset_is_not_used_for_a_larger_or_other_set(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        self.runs(text, set(self.CELLS10[:4]))
        _, boards = self.runs(text, set(self.CELLS10[:5]))   # a superset
        self.assertEqual(boards, 6 ** 5)
        _, boards = self.runs(text, {(5, 4), (4, 4)})   # other cells
        self.assertEqual(boards, 6 ** 2)

    def test_the_verdict_is_not_used_for_another_plan_board_shield_or_route(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        ten = set(self.CELLS10)
        self.runs(text, ten)
        rows = [[overlay_read.special_cells.plan_letters(text)[x, y] for x in range(6)] for y in range(5)]
        names = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}
        board_rows = [[names[c] for c in row] for row in rows]
        other_board = [list(row) for row in board_rows]
        other_board[3][3], other_board[3][4] = other_board[3][4], other_board[3][3]   # another typed board (a change far from the route)
        cases = {
            'another shield cell': synthetic_plan(PATH, shields=[(1, 4)]),
            'another typed board': synthetic_plan(PATH, shields=[(0, 4)], rows=other_board),
            'another shield rule': synthetic_plan(PATH, shields=[(0, 4)], rule='keep_one'),
            'another plan line': synthetic_plan(PATH, shields=[(0, 4)], extra='[TOS] L_GROUPS_RESULT=2/2 ok\n'),
        }
        for label, other in cases.items():
            with self.subTest(label):
                _, boards = self.runs(other, ten)
                self.assertGreater(boards, 0, label)
        calls = []
        real = overlay_read.cascade_fast
        with patch.object(overlay_read, 'cascade_fast', lambda *a: calls.append(1) or real(*a)):
            overlay_read.exposure(text, [(0, 0), (0, 1)], ten - {(0, 1)})   # another route (same plan text)
        self.assertGreater(len(calls), 0)

    def test_the_shield_rules_of_the_plan(self):
        ok = overlay_read.shield_rule_ok
        self.assertEqual([ok('clear_none', 0, 2), ok('clear_none', 1, 2), ok('clear_all', 2, 2), ok('clear_all', 1, 2), ok('keep_one', 1, 2), ok('keep_one', 2, 2), ok('keep:2', 0, 2), ok('keep:2', 1, 2), ok('floor', 0, 2)],
                         [True, False, True, False, True, False, True, False, None])


class FastCascade(unittest.TestCase):
    """`cascade_fast` (the enumeration of many boards) gives the same batches as the reference `cascade` (review 104 round 3: the check is faster, its result is not changed)."""
    def test_the_same_batches_on_random_boards_with_shields(self):
        import random
        rng = random.Random(104)
        order = [(x, y) for y in range(5) for x in range(6)]
        multi = 0
        for n in range(4000):
            colours = rng.choice('wf wfg wfgl wfgldh'.split())
            letters = [rng.choice(colours) for _ in range(30)]
            flags = [rng.random() < 0.25 for _ in range(30)]
            board = dict(zip(order, letters))
            shield = {c for c, flag in zip(order, flags) if flag}
            reference = overlay_read.cascade(board, shield)[0]
            self.assertEqual(overlay_read.cascade_fast(letters, flags), reference, (letters, flags))
            multi += len(reference) >= 2
        self.assertGreater(multi, 200)   # the boards do cascade through more than one batch

    def test_the_exposure_is_the_same_with_the_reference_cascade_also_where_it_refuses(self):
        """Random sets of unverified cells around a shielded rune: the Exposure (verdict and text) with `cascade_fast` equals the one with the reference `cascade` in its place."""
        import random
        rng = random.Random(1043)
        order = [(x, y) for y in range(5) for x in range(6)]

        def reference(letters, flags):
            return overlay_read.cascade(dict(zip(order, letters)), {c for c, flag in zip(order, flags) if flag})[0]
        free = [c for c in order if c not in PATH]
        refused = 0
        for n in range(24):
            cells = set(rng.sample(free, rng.choice([1, 2, 3, 4])))
            text = synthetic_plan(PATH, shields=[rng.choice([(0, 4), (2, 3), (3, 2)])], rule=rng.choice(['clear_none', 'keep_one']))
            overlay_read._PASSED.clear()
            fast = overlay_read.exposure(text, PATH, cells)
            overlay_read._PASSED.clear()
            with patch.object(overlay_read, 'cascade_fast', reference):
                slow = overlay_read.exposure(text, PATH, cells)
            self.assertEqual(fast, slow)
            refused += fast.refused
        self.assertGreater(refused, 2)   # the comparison includes refusals, not only passes

    def test_a_board_without_a_line_has_no_batch(self):
        letters = [NAMES[PATTERN[y][x]][0].lower() for y in range(5) for x in range(6)]
        self.assertEqual(overlay_read.cascade_fast(letters, [False] * 30), [])


class LiveFrameAge(unittest.TestCase):
    """Review 104 round 3, Medium: the live-frame path through the REAL `drag.send_once` with an injected clock (no wall clock). The clock moves by CAPTURE_COST_S per capture and BOARD_COST_S
    per board of the shield enumeration only, so the result does not depend on the speed of the machine; the capture age limit is the real one (3.0 s)."""
    def setUp(self):
        overlay_read._PASSED.clear()

    def run_send(self, text, frame, hidden_on_gate_frame, board_cost=replay104.BOARD_COST_S):
        keep = keep_of(text)
        gate_frame = board_frame(text, hidden=hidden_on_gate_frame)
        clock = replay104.Clock()
        verdicts = []
        send = replay104.make_real_send_once(clock, verdicts)
        ignore = tuple(sorted({(x, y) for x in range(6) for y in range(5)} - keep))
        drag.overlay_board_check(gate_frame, text, keep)   # the gate frame: pays for its own enumeration (not inside the capture window)

        def veto(live):
            drag.overlay_board_check(live, text, keep)
        self.lines = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(overlay_read, 'cascade_fast', clock.counting(overlay_read.cascade_fast, board_cost)):
            try:
                send(('no-device',), PATH, drag.board(gate_frame), Path(tmp) / 'gate.raw', 'live', frame, (), self.lines.append, veto, ignore)
            except drag.GuardRefusal as refusal:
                verdicts.append(('live', str(refusal)))
        return verdicts[0][1]

    def test_the_same_ten_cells_on_the_gate_frame_and_the_live_frame_pass_the_capture_age(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        ten = ExposureRules.CELLS10
        self.assertEqual(self.run_send(text, board_frame(text, hidden=ten), ten), 'ok')

    def test_the_replay_does_measure_the_age_a_live_frame_that_enumerates_again_is_refused_as_too_old(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        ten = ExposureRules.CELLS10
        with patch.object(overlay_read, '_covered', lambda question, unverified: False):   # the reuse of round 2 that never applied to ten cells
            verdict = self.run_send(text, board_frame(text, hidden=ten), ten)
        self.assertIn('Capture age', verdict)
        self.assertIn('exceeds 3.0 s', verdict)
        self.assertIn('3 gate captures, every one too old', verdict)

    def test_a_live_frame_with_a_cell_more_is_computed_again_inside_the_window(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        gate = ExposureRules.CELLS10[:4]
        live = ExposureRules.CELLS10[:5]   # one cell more than the gate frame: 7,776 boards, again
        self.assertEqual(self.run_send(text, board_frame(text, hidden=live), gate), 'ok')   # 7,776 * 0.19 ms = 1.5 s: inside the limit
        self.assertFalse(any('gate capture 1 was' in line for line in self.lines))

    def test_a_slow_enumeration_is_refused_as_too_old_and_a_fresh_capture_then_reuses_what_the_first_one_proved(self):
        text = synthetic_plan(PATH, shields=[(0, 4)])
        gate = ExposureRules.CELLS10[:4]
        live = ExposureRules.CELLS10[:5]
        # 7,776 boards at 0.5 ms = 3.9 s: the first live capture is too old and is NOT sent. Nothing was touched; the second capture asks the same question about the same cells: the verdict of the
        # first one stands (a passed enumeration says nothing about a frame), so it takes no time and the send passes. The age limit itself is never raised.
        self.assertEqual(self.run_send(text, board_frame(text, hidden=live), gate, board_cost=0.0005), 'ok')
        self.assertTrue(any('gate capture 1 was' in line and 'nothing was touched' in line for line in self.lines), self.lines)

    def test_the_gate_frame_of_ten_cells_would_be_too_slow_inside_the_window_at_the_cost_of_the_old_cascade(self):
        """The model: 16,176 boards at 0.19 ms is 3.07 s, more than the limit minus one capture (3.0 - 0.3 s)."""
        self.assertGreater(16176 * replay104.BOARD_COST_S + replay104.CAPTURE_COST_S, drag.MAX_CAPTURE_AGE)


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
        with self.assertRaises(special_cells.Refused) as caught:   # the REAL sign crop off the route: the sign detector names it (review 104, Low 2)
            self.run_cells('Water%', (3, 3), 'noentry_water')
        self.assertIn('no-entry sign score', str(caught.exception))
        for score, refused in ((0.64, False), (0.65, True)):
            with self.subTest(score=score), patch.object(marks, 'noentry_scores', return_value=np.full((5, 6), score)):
                if refused:
                    with self.assertRaises(special_cells.Refused):
                        self.run_cells('Fire%', (3, 3), None)
                else:
                    self.assertEqual(self.run_cells('Fire%', (3, 3), None), {(3, 3)})
        with patch.object(marks, 'find_noentry', return_value={(3, 3)}), self.assertRaises(special_cells.Refused) as caught:   # the detector alone, with a low score
            self.run_cells('Fire%', (3, 3), None)
        self.assertIn('the sign detector names it', str(caught.exception))

    def test_the_refusal_of_a_shocked_flag_carries_the_numbers_of_the_lightning(self):
        for crop, words in (('shocked_water', 'in 4 corner(s) (shocked cells from 0.09), the shock test names it'), (None, 'lightning arc share 0.00 in 0 corner(s)')):
            with self.subTest(crop=crop), self.assertRaises(special_cells.Refused) as caught:
                self.run_cells('Light^', (3, 0), crop, 'grid', keep={(0, 0), (1, 0), (3, 0)})   # 3,0 is a Light, and so is the crop
            self.assertIn(words, str(caught.exception))


class Fixtures(unittest.TestCase):
    def test_the_fixture_is_small_and_has_no_screen(self):
        self.assertEqual(sorted(CELLS)[0], 'flames_hidden')
        self.assertEqual({c.shape for c in CELLS.values()}, {(90, 90, 3)})
        self.assertLess(FIXTURE.stat().st_size, 400000)


if __name__ == '__main__':
    unittest.main()
