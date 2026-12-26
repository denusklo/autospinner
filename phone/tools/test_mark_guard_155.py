"""Work order 155 (issue #135; review 148 round 2, R2-M1): the mark guard asks the edge form that rule a asks for THE BOARD of the answer.

Rule a of turn.ordinary asks the strict edge line on a board with fewer than 12 inexact cells, the form for a shimmering board from 12 on, and NO edge form on a board that
differs from its gallery as a whole. Round 2 of order 148 asked both forms always. Now rule b gives the state of its board to the guard (`edge`), and the guard asks the
form of that state. Where the board is not known (the cover, the 10-minute window, a caller with no state) both forms stay.

  Forms      the rule on pictures: each made outline and each recorded marked cell under each board state; the guard against the real tests of rule a for that state.
  LiveForms  the live part (mark_guard.live) under each board state. Round 2 (review 155, H1): the live cell itself against the NEAREST clean rune of the user. Round 3
             (review 155 round 2, M1): the live cell against the question with the strict edge line on every board.
The other files of this order (each one a fast test file): test_mark_guard_155_gate.py, test_mark_guard_155_h1.py (round 2: the finding at the gate and in the ask flow),
test_mark_guard_155_ask.py, test_mark_guard_155_subset.py.
No phone, no model call, no recordings: every test runs from the tracked fixtures.
"""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import judge_policy
import judge_store
import mark_guard
from test_judge import env, silent, EMULATOR, FAKE, PHONE
from test_mark_guard import Board, CELL, CLEAN, INFO, MARKED, META, NO_FLAG, OPEN, OUTLINED, PLAIN, WEATHERED, dotted, made, rune, solid, LIMITS, only, board_answers, marks, turn

STATES = ('strict', 'shimmer', 'none')          # the words of turn.ordinary for the state of its board
LOOSE = dict(strict=0, shimmer=1, none=2)
WATER = CELL['clean-water']
MARKS = WEATHERED + ['noentry-light', 'noentry-light-2', 'glow-light', 'glow-fire', 'grid-heart', 'dim-wood', 'badge-heart', 'badge-brackets-water', 'skull-dark', 'shield-heart',
                     'sparks-fire', 'sparks-dark', 'outline-dark']     # every recorded cell of the strip with a mark on it (outline-dark: a recorded puzzle outline)
# The made outlines: the three of review 148 M1 and the 16 variants of the second review (dotted 23 and 16, dots in the rows, on four sides, darker dots, the lines 1 / 88
# and 4 / 85, solid 16 and 10; the floor of rule a: dotted 12, 10, 8, solid 8, lines outside the edge lines), and dotted 14.


def dotted_rows(cell, contrast, lines=(2, 87)):
    out = cell.astype(np.int16)
    for x in range(4, 90, 5):
        for y in lines:
            out[y, x] += contrast
    return np.clip(out, 0, 255).astype(np.uint8)


OUTLINES = {'dotted 32': dotted(WATER, 32), 'dotted 64': dotted(WATER, 64), 'solid 64': solid(WATER, 64), 'dotted 23': dotted(WATER, 23), 'dotted 16': dotted(WATER, 16),
            'dotted 14': dotted(WATER, 14), 'dots in the rows 32': dotted_rows(WATER, 32), 'dots on four sides 32': dotted_rows(dotted(WATER, 32), 32),
            'darker dots 32': dotted(WATER, -32), 'dotted, lines 1 and 88': dotted(WATER, 32, (1, 88)), 'dotted, lines 4 and 85': dotted(WATER, 32, (4, 85)),
            'solid 16': solid(WATER, 16), 'solid 10': solid(WATER, 10), 'dotted 12': dotted(WATER, 12), 'dotted 10': dotted(WATER, 10), 'dotted 8': dotted(WATER, 8),
            'solid 8': solid(WATER, 8), 'dotted, lines 0 and 89': dotted(WATER, 32, (0, 89)), 'dotted, lines 6 and 83': dotted(WATER, 32, (6, 83))}
FLOOR = ('dotted 12', 'dotted 10', 'dotted 8', 'solid 8', 'dotted, lines 0 and 89', 'dotted, lines 6 and 83')   # rule a takes each of these in BOTH forms (review 148 round 2)


def rule_a(cell, colour, state, clean=CLEAN, bottom=False, mask=None):
    """The pixel tests that RULE A ITSELF asks on a board of STATE, with the clean runes as its gallery (the real functions of turn.py; turn.ordinary: tolerant_cell_match,
    then edge_line_ok unless the board differs as a whole, in the shimmer form from turn.CELL_SHIMMER_MIN inexact cells on)."""
    gallery, label = [(c.capitalize(), picture) for c, picture in clean], colour.capitalize()
    return bool(turn.tolerant_cell_match(cell, label, gallery, bottom=bottom, mask=mask)
                and (state == 'none' or turn.edge_line_ok(cell, label, gallery, bottom=bottom, shimmer=state == 'shimmer', mask=mask)))


def guard(cell, colour, state, clean=CLEAN, bottom=False):
    return mark_guard.judge(cell, colour, 'normal', clean, bottom=bottom, edge=state)


class Forms(unittest.TestCase):
    def test_only_the_two_words_of_rule_a_take_an_edge_test_away(self):
        self.assertEqual([mark_guard.edge_form(word) for word in ('none', 'shimmer')], ['none', 'shimmer'])
        for unknown in (None, 'strict', 'both', '', 'NONE', 'None', 'Shimmer', ' none', 'whole', 0, 1, 2, True, False, ['none'], ('none',), {'none'}, b'none', 21.0):
            with self.subTest(value=unknown):
                self.assertEqual(mark_guard.edge_form(unknown), 'both')
                self.assertEqual(board_answers.edge_of(unknown), None)
                ok, why = mark_guard.judge(OUTLINES['dotted 32'], 'water', 'normal', CLEAN, edge=unknown)     # a state that the guard does not know asks both forms
                self.assertFalse(ok)
                self.assertIn('18 weak pixels in one edge line (limits 45, 40, 14, 400, 10)', why)
                self.assertFalse(mark_guard.live(OUTLINES['dotted 32'], WATER, flagged=NO_FLAG, edge=unknown, rune=rune('water'))[0])
        self.assertEqual([board_answers.edge_of(word) for word in ('none', 'shimmer')], ['none', 'shimmer'])
        self.assertEqual([board_answers.edge_of(word, board=False) for word in ('none', 'shimmer')], [None, None])   # no board (the 10-minute window): no state

    def test_each_made_outline_under_each_board_state_is_decided_as_rule_a_decides_it_there(self):
        """The outlines of review 148 (M1) and the 16 variants of the second review. On a board where rule a asks the strict form, and where the board is not known, each one
        is refused as before. On a shimmering board and on a board that differs as a whole the guard says what rule a says there against the same clean rune."""
        opened = {state: [] for state in STATES}
        for name, cell in OUTLINES.items():
            for state in STATES:
                with self.subTest(outline=name, state=state):
                    ok, why = guard(cell, 'water', state)
                    self.assertEqual(ok, rule_a(cell, 'water', state), why)          # the guard = the tests of rule a for that board (the faint limit holds none of these)
                    if ok:
                        opened[state].append(name)
            self.assertEqual(guard(cell, 'water', 'strict')[0], mark_guard.judge(cell, 'water', 'normal', CLEAN)[0], name)   # strict = the board is not known = as before
        self.assertEqual(sorted(opened['strict']), sorted(FLOOR))                    # as before work order 155: the floor of rule a, nothing else
        for name in ('dotted 32', 'dotted 64', 'solid 64', 'dotted 23', 'dots in the rows 32', 'dots on four sides 32', 'darker dots 32', 'dotted, lines 1 and 88',
                     'dotted, lines 4 and 85'):
            self.assertNotIn(name, opened['shimmer'])                                # a dot over 16 levels: the form for a shimmering board still stops it
            ok, why = guard(OUTLINES[name], 'water', 'shimmer')
            self.assertIn('an edge line stands out', why)
        self.assertEqual(sorted(set(opened['shimmer']) - set(FLOOR)), ['dotted 14', 'dotted 16', 'solid 10', 'solid 16'])   # 16 levels or less: the floor of rule a on a shimmering board
        self.assertEqual(sorted(opened['none']), sorted(OUTLINES))                   # no edge form: rule a itself takes each of them on such a board

    def test_every_recorded_marked_cell_is_refused_under_every_board_state(self):
        for name in MARKS:
            for state in STATES:
                with self.subTest(cell=name, state=state):
                    ok, why = mark_guard.judge(CELL[name], INFO[name]['colour'], 'normal', CLEAN, bottom=INFO[name]['bottom'], edge=state)
                    self.assertFalse(ok)
                    self.assertIn('mark guard: the picture is not a clean normal', why)
                    self.assertIn('strong pixels', why)                              # held by the strong limits, the band or the faint limit: no edge form is necessary
            with only('edge', 'shimmer'):                                            # the twin: with these limits out, the board state alone would open it
                self.assertEqual(mark_guard.judge(CELL[name], INFO[name]['colour'], 'normal', CLEAN, bottom=INFO[name]['bottom'], edge='none'), OPEN, name)
        for name in (m['name'] for m in META if m['what'] in ('plain', 'clean')):
            for state in STATES:
                self.assertEqual(mark_guard.judge(CELL[name], INFO[name]['colour'], 'normal', CLEAN, bottom=INFO[name]['bottom'], edge=state), OPEN, (name, state))

    def test_a_plain_rune_of_another_look_opens_where_rule_a_asks_no_edge_form(self):
        """The cost of round 2 that this order gives back: a plain rune on the other tone of the board differs along its whole edge from the clean rune of the user."""
        for name in ('look-water', 'look-fire', 'look-light', 'look-dark'):
            colour = INFO[name]['colour']
            self.assertFalse(guard(CELL[name], colour, 'strict')[0], name)
            self.assertFalse(mark_guard.judge(CELL[name], colour, 'normal', CLEAN)[0], name)
            self.assertEqual(guard(CELL[name], colour, 'none'), OPEN, name)
            self.assertTrue(rule_a(CELL[name], colour, 'none'), name)                # rule a with that clean rune in its gallery takes the cell on such a board
            self.assertEqual(guard(CELL[name], colour, 'shimmer')[0], rule_a(CELL[name], colour, 'shimmer'), name)

    def test_what_the_guard_opens_passes_the_tests_that_rule_a_asks_on_that_board(self):
        """The sentence of order 148 as a property, for each board state: when the guard says yes, the real pixel tests of rule a for that state say yes against the same
        clean runes (on a strict board: both edge forms, the stricter option). And a looser state never closes what a stricter one opens."""
        pictures = ([(name, cell, INFO[name]['bottom']) for name, cell in CELL.items()] + [(f'made {test}', made(test)[0], made(test)[2]) for test in LIMITS]
                    + [(name, cell, False) for name, cell in OUTLINES.items()])
        gallery = [(colour.capitalize(), cell) for colour, cell in CLEAN]
        count = dict.fromkeys(STATES, 0)
        for name, cell, bottom in pictures:
            for colour in ('water', 'fire', 'wood', 'light', 'dark', 'heart'):
                said = {state: mark_guard.judge(cell, colour, 'normal', CLEAN, bottom=bottom, edge=state)[0] for state in STATES}
                self.assertLessEqual(said['strict'], said['shimmer'], (name, colour))
                self.assertLessEqual(said['shimmer'], said['none'], (name, colour))
                for state in STATES:
                    if said[state]:
                        count[state] += 1
                        self.assertTrue(rule_a(cell, colour, state, bottom=bottom), (name, colour, state))
                if said['strict']:
                    self.assertTrue(turn.edge_line_ok(cell, colour.capitalize(), gallery, bottom=bottom, shimmer=True), (name, colour))
        self.assertGreaterEqual(count['strict'], 12)
        self.assertGreater(count['shimmer'], count['strict'])
        self.assertGreater(count['none'], count['shimmer'])

    def test_the_numbers_do_not_depend_on_the_board_state_only_the_word_inside_does(self):
        cell = OUTLINES['dotted 32']
        strict, shimmer, none = (mark_guard.numbers(cell, WATER, edge=state) for state in STATES)
        self.assertEqual(strict[:3], shimmer[:3])
        self.assertEqual(strict[:3], none[:3])
        self.assertEqual((strict[2], strict[3], shimmer[3], none[3]), (18, False, True, True))
        self.assertEqual(mark_guard.numbers(cell, WATER), strict)

    def test_the_reason_names_the_board_state(self):
        ok, why = guard(CELL['weathered-water'], 'water', 'none')
        self.assertIn('the strict edge line is not asked on this board: it differs from the gallery of the cell check as a whole', why)
        ok, why = guard(CELL['weathered-water'], 'water', 'shimmer')
        self.assertIn('the strict edge line is not asked on this board: it shimmers', why)
        self.assertIn('(limits 45, 40, 14, 400, 10)', guard(CELL['weathered-water'], 'water', 'strict')[1])


class LiveForms(unittest.TestCase):
    """The live part: the live cell against the cell of the frame of the question and against the nearest clean rune of the user, with the edge form of the LIVE board."""

    RUNE = rune('water', [('water', WATER)])

    def test_an_outline_that_came_after_the_question_is_refused_on_every_board(self):
        """Round 3 (review 155 round 2, M1). The question showed the plain rune, the live cell has an outline. The two pictures are of the same rune on the same board, so the strict
        edge line decides on EVERY board: also on a board that differs as a whole, where rule a and the comparison with the clean rune ask no edge form and take the outline.
        Until round 3 this step had the form of the board, and the answer hid the outline there."""
        window = {**OUTLINES, **{f'solid {c}': solid(WATER, c) for c in (9, 12, 40, 78, 79)}, **{f'dotted {c}': dotted(WATER, c) for c in (40, 78)}}
        hidden = 0
        for name, cell in window.items():
            for state in STATES + (None,):
                with self.subTest(outline=name, state=state):
                    ok, why = mark_guard.live(cell, WATER, flagged=NO_FLAG, edge=state, rune=self.RUNE)
                    self.assertEqual(ok, name in FLOOR, why)                                                    # the floor of the strict line, the same on each board
                    if not ok:
                        self.assertTrue(why.startswith('mark guard: the live cell is not the picture that the provisional answer was given for: '), why)
                        self.assertIn(' weak pixels in one edge line (limits 45, 40, 14, 400, 10); a mark can have come after the question', why)
                        hidden += rule_a(cell, 'water', state or 'strict') and mark_guard.judge_cell(cell, 'water', 'normal', self.RUNE[2], edge=state)[0]   # nothing else stops it there
            self.assertEqual(rule_a(cell, 'water', 'none'), True, name)
        self.assertEqual(hidden, len(window) - len(FLOOR) + 6)                                                  # each one on a board that differs as a whole, 6 of them on a shimmering board too
        self.assertIn('18 weak pixels in one edge line', mark_guard.live(OUTLINES['dotted 32'], WATER, flagged=NO_FLAG, edge='none', rune=self.RUNE)[1])
        with patch.object(turn, 'CELL_EDGE_LINE', 90):                                                          # the twin: without the strict line the same frame opens (the rounds 1 and 2)
            self.assertEqual(mark_guard.live(window['solid 40'], WATER, flagged=NO_FLAG, edge='none', rune=self.RUNE), OPEN)

    def test_an_outline_that_the_question_showed_too_is_judged_against_the_clean_rune(self):
        """Round 2. The question and the live board show the SAME outline, so the comparison with the question says yes. Only the clean rune of the user is left: the answer is the
        one that rule a gives for the live cell with that clean rune in its gallery."""
        opened = {state: [] for state in STATES}
        window = {**OUTLINES, **{f'dotted {c}': dotted(WATER, c) for c in (80, 88, 96, 120)}, **{f'solid {c}': solid(WATER, c) for c in (72, 88, 104)}}
        for name, cell in window.items():
            for state in STATES:
                with self.subTest(outline=name, state=state):
                    ok, why = mark_guard.live(cell, cell, flagged=NO_FLAG, edge=state, rune=self.RUNE)
                    self.assertEqual(ok, rule_a(cell, 'water', state, clean=[('water', WATER)]), why)
                    if ok:
                        opened[state].append(name)
                    else:
                        self.assertTrue(why.startswith('mark guard: the live cell is not a clean normal water rune: '), why)
        self.assertEqual(sorted(opened['strict']), sorted(FLOOR))
        self.assertEqual(sorted(set(window) - set(opened['none'])), ['dotted 120', 'dotted 88', 'dotted 96', 'solid 104', 'solid 88'])     # over 80 levels: a strong line

    def test_a_faint_tint_that_the_question_showed_too_is_refused_by_the_clean_rune(self):
        """Review 155 round 2, L2: the faint limit holds in the comparison with the clean rune too. The question and the live board show the SAME tint (900 pixels darker by 60: no strong pixel, no edge
        line), so the comparison with the question says yes. Rule a has no faint limit: this one is the guard's own."""
        tint = WATER.copy()
        tint[20:50, 20:50] = np.clip(WATER[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)
        for state in STATES:
            ok, why = mark_guard.live(tint, tint, flagged=NO_FLAG, edge=state, rune=self.RUNE)
            self.assertFalse(ok, state)
            self.assertTrue(why.startswith('mark guard: the live cell is not a clean normal water rune: against the nearest of 1 clean runes that the user confirmed it has 0 strong pixels, '), why)
            self.assertTrue(rule_a(tint, 'water', state, clean=[('water', WATER)]))
        with patch.object(mark_guard, 'MAX_FAINT', 8100):                                                       # the twin: nothing else holds it
            self.assertEqual(mark_guard.live(tint, tint, flagged=NO_FLAG, edge='none', rune=self.RUNE), OPEN)

    def test_the_nearest_clean_rune_decides_and_not_a_far_one_that_hides_the_mark(self):
        """The one case of review 155 that a comparison with ANY clean rune left open (arena-1209/z7 0,2, a line of contrast 88 round a Wood rune): a clean rune from the other tone
        of the board is brighter along its whole edge, so the line is less than 80 levels brighter than that rune. The clean rune of the same look shows the whole line."""
        edge = np.ones((90, 90, 1), np.int16)
        edge[6:84, 6:84] = 0
        other_tone = np.clip(WATER.astype(np.int16) + 17 * edge, 0, 255).astype(np.uint8)
        clean = [('water', other_tone), ('water', WATER)]
        ring = solid(WATER, 88)
        self.assertEqual(mark_guard.judge(ring, 'water', 'normal', clean, edge='none'), OPEN)                    # any clean rune: the far one hides the line
        self.assertLess(mark_guard.weak_pixels(ring, WATER), mark_guard.weak_pixels(ring, other_tone))
        ok, why = mark_guard.live(ring, ring, flagged=NO_FLAG, edge='none', rune=rune('water', clean))
        self.assertFalse(ok)
        self.assertIn('the live cell is not a clean normal water rune: against the nearest of 2 clean runes that the user confirmed it has', why)
        for plain in (WATER, other_tone):                                                                       # a plain rune of either tone still opens
            self.assertEqual(mark_guard.live(plain, plain, flagged=NO_FLAG, edge='none', rune=rune('water', clean)), OPEN)

    def test_a_mark_that_is_brighter_at_the_turn_than_at_the_question(self):
        """Round 2, cause 2 of the finding: a line of contrast 72 at the question (under the floor of rule a) and of contrast 136 at the turn. Two tests stop it, and each one is
        sufficient: the strict edge line against the question (round 3), and the live cell against a clean rune (round 2)."""
        asked, now = solid(WATER, 72), solid(WATER, 136)
        self.assertEqual(guard(asked, 'water', 'none'), OPEN)                                                    # the question alone counts, as rule a takes that picture
        ok, why = mark_guard.live(now, asked, flagged=NO_FLAG, edge='none', rune=self.RUNE)
        self.assertFalse(ok)
        self.assertTrue(why.startswith('mark guard: the live cell is not the picture that the provisional answer was given for: '), why)
        without_the_line, without_the_clean_rune = patch.object(turn, 'CELL_EDGE_LINE', 90), patch.object(mark_guard, 'judge_cell', lambda *_: OPEN)
        with without_the_line:
            ok, why = mark_guard.live(now, asked, flagged=NO_FLAG, edge='none', rune=self.RUNE)
            self.assertFalse(ok)
            self.assertTrue(why.startswith('mark guard: the live cell is not a clean normal water rune: '), why)
        with without_the_clean_rune:
            self.assertFalse(mark_guard.live(now, asked, flagged=NO_FLAG, edge='none', rune=self.RUNE)[0])
        with without_the_line, without_the_clean_rune:                                                           # the twin: without both it opens (the state of round 1)
            self.assertEqual(mark_guard.live(now, asked, flagged=NO_FLAG, edge='none', rune=self.RUNE), OPEN)

    def test_a_caller_that_gives_no_clean_rune_opens_nothing(self):
        for state in STATES:
            self.assertEqual(mark_guard.live(WATER, WATER, flagged=NO_FLAG, edge=state),
                             (False, 'mark guard: the live cell was not compared with a clean rune of the user; the picture of the question alone opens nothing'))
            for clean in (None, [], [('fire', CELL['clean-fire'])]):
                self.assertIn('the user has confirmed no clean normal water rune', mark_guard.live(WATER, WATER, flagged=NO_FLAG, edge=state, rune=rune('water', clean))[1])
            self.assertIn('no clean enhanced water rune', mark_guard.live(WATER, WATER, flagged=NO_FLAG, edge=state, rune=rune('water', [], 'enhanced'))[1])

    def test_what_judge_cell_takes_passes_the_pixel_tests_of_rule_a_with_the_clean_runes_as_the_gallery(self):
        """The sentence as a property, for a clean rune with two pictures (a half-size capture) beside another clean rune: outlines of contrast -24 to 24 on four plain cells, on each kind of board. The
        plain Water with a line of contrast -16 is the case that the proof on made stores found: the farther picture holds the edge form for a shimmering board, the nearer one does not."""
        soft = lambda cell: cv2.resize(cv2.resize(cell, (180, 180), interpolation=cv2.INTER_CUBIC), (90, 90), interpolation=cv2.INTER_AREA)   # noqa: E731
        opened = found = 0
        for name in ('plain-water', 'plain-fire', 'plain-light', 'plain-dark'):
            colour = INFO[name]['colour']
            own = CELL[f'clean-{colour}']
            runes = [(colour, (np.clip(own.astype(np.int16) + 24, 0, 255).astype(np.uint8),)), (colour, (soft(own), own))]
            gallery = [(colour, picture) for _, pictures in runes for picture in pictures]
            for contrast in range(-24, 25, 4):
                for shape in (solid, dotted):
                    cell = shape(CELL[name], contrast)
                    for state in STATES:
                        ok, _ = mark_guard.judge_cell(cell, colour, 'normal', runes, edge=state)
                        taken = rule_a(cell, colour, state, clean=gallery) and (state != 'strict' or rule_a(cell, colour, 'shimmer', clean=gallery))     # strict: both edge forms
                        self.assertLessEqual(ok, taken, (name, shape.__name__, contrast, state))
                        opened += ok
                    alone = [mark_guard.judge(cell, colour, 'normal', [(colour, picture)], edge='shimmer')[0] for picture in (soft(own), own)]
                    found += any(alone) and not mark_guard.judge_cell(cell, colour, 'normal', runes, edge='shimmer')[0]
        self.assertGreaterEqual(opened, 60)
        self.assertGreaterEqual(found, 1)                                    # one picture alone takes the cell, and the two together do not

    def test_the_pictures_of_the_nearest_rune_are_the_gallery(self):
        """A clean rune of a half-size capture has two pictures (Clean.live). The pictures of a farther rune do not help."""
        soft = cv2.resize(cv2.resize(CELL['clean-dark'], (180, 180), interpolation=cv2.INTER_CUBIC), (90, 90), interpolation=cv2.INTER_AREA)
        dark = CELL['clean-dark']
        judged = lambda *runes: mark_guard.judge_cell(dark, 'dark', 'normal', [('dark', pictures) for pictures in runes])   # noqa: E731
        self.assertFalse(judged((soft,))[0])                                                                     # the softer picture alone: over 10 weak pixels in one edge line
        self.assertEqual(judged((soft, dark)), OPEN)
        self.assertEqual(judged((dark,)), OPEN)
        far = np.clip(dark.astype(np.int16) + 30, 0, 255).astype(np.uint8)
        self.assertFalse(judged((far,))[0])
        self.assertEqual(judged((far,), (soft, dark)), OPEN)
        self.assertFalse(mark_guard.judge_cell(far, 'dark', 'normal', [('dark', (soft, dark))])[0])
        for bad in (None, np.zeros((180, 180, 3), np.uint8), dark.astype(np.float32)):
            self.assertIn('cannot be read', mark_guard.judge_cell(bad, 'dark', 'normal', [('dark', (dark,))])[1])
        self.assertIn('no clean normal dark rune', mark_guard.judge_cell(dark, 'dark', 'normal', [('dark', ()), ('water', (WATER,))])[1])

    def test_the_mask_of_rule_a_counts_for_the_clean_rune_only(self):
        """A spark that lies in the mask of rule a is left out when the live cell is held against the clean rune. The comparison with the question has no mask, as before."""
        spark = WATER.copy()
        spark[10:20, 60:70] = (0, 0, 255)
        mask = np.zeros((90, 90), bool)
        mask[5:25, 55:75] = True
        self.assertEqual(mark_guard.live(spark, spark, flagged=NO_FLAG, edge='none', rune=self.RUNE, mask=mask), OPEN)
        self.assertIn('the live cell is not a clean normal water rune', mark_guard.live(spark, spark, flagged=NO_FLAG, edge='none', rune=self.RUNE)[1])
        self.assertIn('the live cell is not the picture that the provisional answer was given for', mark_guard.live(spark, WATER, flagged=NO_FLAG, edge='none', rune=self.RUNE, mask=mask)[1])

    def test_a_mark_that_is_no_edge_line_is_refused_on_every_board(self):
        tint = WATER.copy()
        tint[20:50, 20:50] = np.clip(WATER[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)       # 900 faint pixels
        burst = WATER.copy()
        burst[30:60, 30:60] = CELL['weathered-water'][30:60, 30:60]
        for state in STATES:
            for name, cell in (('tint', tint), ('burst', burst), ('weathered', CELL['weathered-water']), ('another rune', CELL['clean-fire'])):
                ok, why = mark_guard.live(cell, WATER, flagged=NO_FLAG, edge=state, rune=self.RUNE)
                self.assertFalse(ok, (name, state))
                self.assertIn('the live cell is not the picture', why)

    def test_the_reader_holds_on_every_board(self):
        for state in STATES:
            self.assertEqual(mark_guard.live(WATER, WATER, flagged=NO_FLAG, edge=state, rune=self.RUNE), OPEN)
            self.assertIn('the reader flags the cell on the live board', mark_guard.live(WATER, WATER, flagged=lambda: True, edge=state, rune=self.RUNE)[1])
            self.assertIn('the reader was not asked', mark_guard.live(WATER, WATER, edge=state, rune=self.RUNE)[1])
            for bad in (None, np.zeros((180, 180, 3), np.uint8)):
                self.assertFalse(mark_guard.live(bad, WATER, flagged=NO_FLAG, edge=state, rune=self.RUNE)[0])
                self.assertFalse(mark_guard.live(WATER, bad, flagged=NO_FLAG, edge=state, rune=self.RUNE)[0])


class Spy:
    """The board states that the guard was asked with (the argument `edge` of mark_guard.verdict and mark_guard.live), while the real functions run."""

    def __init__(self, test):
        self.verdict, self.live = [], []
        real_verdict, real_live = mark_guard.verdict, mark_guard.live

        def verdict(review, record, clean_of, edge=None):
            self.verdict.append(edge)
            return real_verdict(review, record, clean_of, edge)

        def live(cell, question, bottom=False, flagged=None, edge=None, **more):
            self.live.append(edge)
            return real_live(cell, question, bottom, flagged, edge, **more)
        for name, spy in (('verdict', verdict), ('live', live)):
            patcher = patch.object(mark_guard, name, spy)
            patcher.start()
            test.addCleanup(patcher.stop)


def twin(picture):
    out = picture.copy()
    out[45, 45, 0] ^= 1
    return out


if __name__ == '__main__':
    unittest.main()
