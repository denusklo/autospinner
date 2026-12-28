"""Work order 155 (issue #135; review 148 round 2, R2-M1): the board state at the gate. Rule b of turn.ordinary gives the state of its board to the mark guard.

  Handover   turn.ordinary gives the state that rule a itself reads (the counts at the limits, exempt cells), on the board of test_mark_guard.Board; the outline cells with
             no answer (rule a alone) and with a provisional answer (rule b) end the same way on each board; every recorded mark stays closed on a board with no edge form;
             the cover, the 10-minute window and a caller with no state keep both forms; the reader, the live part and the witness rule hold on every board.
The rule on pictures is in test_mark_guard_155.py (the outlines and the helper `rule_a` come from there). No phone, no model call, no recordings.
"""
import inspect
import unittest
from unittest.mock import patch

import numpy as np

import judge_policy
import judge_store
import mark_guard
from test_judge import env, silent, EMULATOR, FAKE, PHONE
from test_mark_guard import Board, INFO, MARKED, NO_FLAG, OPEN, OUTLINED, PLAIN, dotted, board_answers, turn
from test_mark_guard_155 import OUTLINES, STATES, Spy, rule_a, twin


class Handover(Board):
    """Rule b on the board of the tests. `state` of Board.ordinary changes the gallery of rule a: 11 cells are inexact (strict), 13 (shimmer) or all 30 (none)."""

    EXACT = [(n % 6, n // 6) for n in range(30) if (n % 6, n // 6) not in Board.ASKED]      # the 19 cells that the gallery has

    def changed(self, count):
        """The live board with COUNT of the exact cells changed by one level in one pixel: 11 + COUNT cells are inexact, and each of them still passes rule a."""
        return {cell: twin(self.SMALL[6 * cell[1] + cell[0]]) for cell in self.EXACT[:count]}

    def test_the_board_of_the_tests_has_the_three_states(self):
        self.assertEqual([self.inexact(self.STATES[state]) for state in STATES], [11, 13, 30])
        self.assertEqual((turn.CELL_SHIMMER_MIN, turn.CELL_GLOBAL_MIN), (12, 21))

    def test_turn_ordinary_gives_the_state_that_rule_a_reads_at_each_limit(self):
        """11 inexact cells: no state (both forms). 12 and 20: shimmer. 21: none. And with exempt cells the test of rule a is `inexact >= 21 - exempt`."""
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED)
        for count, exempt, expected in ((0, (), None), (1, (), 'shimmer'), (9, (), 'shimmer'), (10, (), 'none'), (19, (), 'none'),
                                        (0, self.EXACT[:9], None),               # 11 inexact, 9 exempt: 11 < 21 - 9
                                        (0, self.EXACT[:10], 'none'),            # 11 inexact, 10 exempt: 11 >= 21 - 10 (the board differs as a whole; fewer than 12: not "shimmer")
                                        (5, self.EXACT[10:15], 'none'),          # 16 inexact, 5 exempt
                                        (4, self.EXACT[10:14], 'shimmer')):      # 15 inexact, 4 exempt: 15 < 17
            with self.subTest(inexact=11 + count, exempt=len(exempt)):
                spy = Spy(self)
                notes, _ = self.ordinary(unknown=[(2, 0)], live=self.changed(count), exempt=exempt)
                self.assertIn('cell 2,0 Water: accepted by rule b (PROVISIONAL judge answer', '\n'.join(notes))
                self.assertEqual((spy.verdict, spy.live), ([expected], [expected]))

    def asked_forms(self, count, exempt=(), owner=()):
        """(the edge form that RULE A asks for a cell, the state that turn.ordinary gives to RULE B) on the board of the tests with COUNT exact cells changed: 11 + COUNT inexact cells. The first one
        is read from the call of rule a itself: turn.edge_line_ok with its argument `shimmer`, or no call at all. OWNER: cells that the owner set (work order 160)."""
        small = list(self.SMALL)
        for (col, row), picture in self.changed(count).items():
            small[6 * row + col] = picture
        board = np.vstack([np.hstack(small[6 * r:6 * r + 6]) for r in range(5)])
        labels = [INFO[name]['colour'].capitalize() for name in self.NAMES]
        named = lambda cells_: {(col, row): labels[6 * row + col] for col, row in cells_}   # noqa: E731
        asked, given = [], []

        def edge_line_ok(cell, label, gallery, bottom=False, shimmer=False, mask=None):
            asked.append('shimmer' if shimmer else 'strict')
            raise turn.Stop('rule a asked')

        def match(answers, cell, col, row, colour, similar, edge=None, **more):
            given.append(edge)
            raise turn.Stop('rule b asked')
        more = dict(owner=named(owner)) if owner else {}
        with patch.object(turn, 'edge_line_ok', edge_line_ok), patch.object(board_answers, 'match', match), patch.object(turn, 'reader_flags', lambda *a, **k: set()):
            for pixels in (True, False):       # the pixel limits say yes: rule a asks its edge form (or takes the cell without one); they say no: rule b is asked
                with patch.object(turn, 'tolerant_cell_match', lambda *a, **k: pixels):
                    try:
                        turn.ordinary(board, labels, self.gallery(0), named(exempt), answers=[], **more)
                    except turn.Stop:
                        pass
        return (asked or ['none'])[0], given[0]

    def test_rule_b_gets_the_edge_form_that_rule_a_asks(self):
        for count, exempt, expected in ((0, (), 'strict'), (1, (), 'shimmer'), (9, (), 'shimmer'), (10, (), 'none'), (19, (), 'none'), (0, self.EXACT[:9], 'strict'), (0, self.EXACT[:10], 'none'),
                                        (4, self.EXACT[10:14], 'shimmer')):
            with self.subTest(inexact=11 + count, exempt=len(exempt)):
                self.assertEqual(self.asked_forms(count, exempt), (expected, expected))

    def test_a_cell_that_the_owner_set_makes_no_edge_form_softer(self):
        """Work order 160: a set cell counts on no side of the limits of rule a. 11 cells are inexact here and 1 to 19 more are set (each of them is inexact): rule a asks the strict form, and so must the
        guard for a provisional answer about ANOTHER rune. With `len(inexact)` in the line `edge = ...` of turn.ordinary the guard gets `shimmer` from the first set cell on."""
        if 'owner' not in inspect.signature(turn.ordinary).parameters:
            return                                                                # a turn.ordinary from before work order 160 knows no set cells: nothing to ask (no skip: the second machine wants a name for each one)
        for count in (1, 9, 12, 19):
            with self.subTest(set_cells=count):
                self.assertEqual(self.asked_forms(count, owner=self.EXACT[:count]), ('strict', 'strict'))
        self.assertEqual(self.asked_forms(3, owner=self.EXACT[:2]), ('shimmer', 'shimmer'))            # one changed cell that nobody set: 12 inexact cells

    def test_an_outline_ends_with_a_provisional_answer_as_it_ends_with_no_answer_on_each_board(self):
        """THE sentence of this order at the gate, on the real path of both sides. The same outline cells, the same boards. First: rule a alone, no answer (the gallery has
        the plain rune). Then: the gallery does not have the look, the user confirmed the plain rune, a provisional `normal` that the real policy of the phone lets count.
        Dotted 32 at 0,3: a stop on a strict and on a shimmering board; it opens only where rule a itself takes it (no edge form). Dotted 16: stopped only where rule a asks
        the strict form (16 levels is the floor of the form for a shimmering board; through the crop of a review item a dot of 14 levels is under the floor of the strict form
        too, as before this order)."""
        self.user_says(MARKED, OUTLINED[1:])
        taken_by_rule_a = {'dotted 32': dict(strict=False, shimmer=False, none=True), 'dotted 16': dict(strict=False, shimmer=True, none=True)}
        boards = {'dotted 32': {}, 'dotted 16': {(0, 3): OUTLINES['dotted 16']}}
        for name, live in boards.items():
            for state in STATES:
                with self.subTest(outline=name, state=state, answer='none'):
                    try:
                        notes, _ = self.ordinary(live=live, state=state)
                        alone = 'cell 0,3 Water: not pixel-identical, accepted by rule a' in '\n'.join(notes)
                    except turn.Stop as stop:
                        alone = False
                        self.assertEqual(str(stop), 'unknown_or_special_cell:0,3')
                    self.assertEqual(alone, taken_by_rule_a[name][state])
        key32 = self.judged(0, 3, 'water', ['normal'], confidence=0.95)                # the question for dotted 32: the first capture
        self.assertEqual(judge_store.base_decide(self.review, judge_store.load(self.review)[key32], judge_policy.load(), 'phone'), OPEN)   # the policy alone says yes
        for state in STATES:
            with self.subTest(outline='dotted 32', state=state, answer='provisional'):
                self.assertEqual(self.by_rule_b({}, state), taken_by_rule_a['dotted 32'][state])
        run16 = self.second_capture('with-16', change={(0, 3): OUTLINES['dotted 16']})
        self.judged_on(run16, 0, 3, 'water')
        for state, expected in (('strict', False), ('shimmer', False), ('none', True)):
            # two answers about ONE rune now (dotted 32 on the first capture, dotted 16 on the second one): the cell opens only where the guard refuses neither
            with self.subTest(outline='dotted 16, with the record for dotted 32 beside it', state=state):
                self.assertEqual(self.by_rule_b(boards['dotted 16'], state), expected)

    def test_dotted_16_alone_opens_on_a_shimmering_board_as_rule_a_takes_it_there(self):
        self.user_says(MARKED, OUTLINED[1:])
        live = {(0, 3): OUTLINES['dotted 16']}
        run16 = self.second_capture('with-16', change=live)
        self.judged_on(run16, 0, 3, 'water')                                          # one answer: for the capture on which 0,3 has the dotted outline of contrast 16
        self.assertEqual([self.by_rule_b(live, state) for state in STATES], [False, True, True])
        self.assertEqual([rule_a(OUTLINES['dotted 16'], 'water', state) for state in STATES], [False, True, True])     # rule a with the clean Water of the user in its gallery

    def by_rule_b(self, live, state, cell=(0, 3), **environment):
        """True when the cell check takes CELL by rule b with a provisional answer on the board of STATE; False when it stops on that cell and names the guard."""
        try:
            notes, _ = self.ordinary(unknown=[cell], live=live, state=state, **environment)
        except turn.Stop as stop:
            self.assertTrue(str(stop).startswith(f'unknown_or_special_cell:{cell[0]},{cell[1]}: a provisional answer was refused: mark guard: '), str(stop))
            return False
        self.assertIn(f'cell {cell[0]},{cell[1]} Water: accepted by rule b (PROVISIONAL judge answer', '\n'.join(notes))
        return True

    def test_every_recorded_mark_stays_closed_on_a_board_with_no_edge_form(self):
        cells_ = MARKED + [(3, 1, 'light'), (4, 1, 'light'), (5, 1, 'fire'), (4, 2, 'heart'), (2, 3, 'dark')]    # weathered x 4, no-entry, two glows, the grid, a puzzle outline
        for col, row, colour in cells_ + PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        policy, records = judge_policy.load(), judge_store.load(self.review)
        for state in ('shimmer', 'none'):
            for environment, klass in ((PHONE, 'phone'), (EMULATOR, 'emulator'), (FAKE, 'fake')):
                with env(**environment):
                    found, _ = silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels, edge=state)
                self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), sorted((c, r) for c, r, _ in PLAIN), (state, klass))
                listed = {(c, r) for c, r, _ in cells_ if judge_store.base_decide(self.review, records[self.keys[(c, r)]], policy, klass)[0]}   # the policy of the class lets it count
                self.assertEqual(set(found.guard), listed, (state, klass))
                self.assertGreaterEqual(len(listed), 8)
                self.assertEqual(found.edge, state)
        self.user_says(OUTLINED[:2])
        for col, row, colour in sorted(cells_, key=lambda cell: (cell[1], cell[0])):  # the cell check goes row by row
            with self.assertRaises(turn.Stop) as stop:
                self.ordinary(unknown=PLAIN + cells_, state='none', **EMULATOR)      # each cell goes to rule b; the emulator lets each record count: only the guard is left
            why = 'the cell is under a no-entry sign; that mark has its own check' if (col, row) == (3, 1) else 'the picture is not a clean normal'   # (issue #177: the tools know the orange sign over a Light rune)
            self.assertTrue(str(stop.exception).startswith(f'unknown_or_special_cell:{col},{row}: a provisional answer was refused: mark guard: {why}'),
                            str(stop.exception))
            self.user(col, row, colour, 'normal')
        self.assertEqual({use['what'].rsplit(' ', 1)[-1] for use in judge_store.uses(self.review)}, {f'{c},{r}' for c, r, _ in PLAIN})   # only the plain runes were opened by an answer

    def test_the_cover_the_window_and_a_caller_with_no_state_keep_both_forms(self):
        self.judged(0, 3, 'water', ['normal'], confidence=0.95)
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        with env(**PHONE):
            for name, call in (('no state', lambda: board_answers.recent(self.review, board=self.SMALL, similar=turn.answer_pixels)),
                               ('strict', lambda: board_answers.recent(self.review, board=self.SMALL, similar=turn.answer_pixels, edge='strict')),
                               ('a word that is no state', lambda: board_answers.recent(self.review, board=self.SMALL, similar=turn.answer_pixels, edge='whole')),
                               ('the 10-minute window', lambda: board_answers.recent(self.review, edge='none'))):
                found, _ = silent(call)
                self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), [(2, 0)], name)
                self.assertIn('18 weak pixels in one edge line (limits 45, 40, 14, 400, 10)', found.guard[(0, 3)], name)
                self.assertIsNone(found.edge, name)
            found, _ = silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels, edge='none')
            self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), [(0, 3), (2, 0)])
        for environment in (PHONE, EMULATOR, FAKE):
            rules, _ = self.rules(**environment)                                      # the store-wide cover: equal pixels on every later board
            self.assertFalse(rules.covered(self.png(0, 3))[0])
            self.assertIn('18 weak pixels in one edge line (limits 45, 40, 14, 400, 10)', rules.guard_refused[next(iter(rules.guard_refused))])
            self.assertEqual(silent(rules.covered, self.png(2, 0))[0], OPEN)

    def test_a_list_that_was_judged_for_a_looser_state_gives_no_provisional_answer(self):
        self.judged(0, 3, 'water', ['normal'], confidence=0.95)
        cell = self.SMALL[18]
        with env(**PHONE):
            for judged_for, asked, opens in (('none', 'none', True), ('none', 'shimmer', False), ('none', 'strict', False), ('none', None, False), ('shimmer', None, False),
                                             ('shimmer', 'none', False), (None, 'none', False), (None, None, False)):
                found, _ = silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels, edge=judged_for)
                said, _ = silent(board_answers.match, found, cell, 0, 3, 'Water', turn.answer_pixels, flagged=NO_FLAG, edge=asked)
                self.assertEqual(said is not None, opens, (judged_for, asked))
                if judged_for == 'none' and asked != 'none':
                    self.assertEqual(found.guard[(0, 3)], 'mark guard: the provisional answer was judged for another board state than the one of this board')
            found = board_answers.Answers(silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels, edge='none')[0], edge='none')
            self.assertIsNone(silent(board_answers.match, found, cell, 0, 3, 'Water', turn.answer_pixels, edge='none')[0])     # nobody asked the reader: refused, as before

    def test_the_reader_and_the_live_part_hold_on_a_board_with_no_edge_form(self):
        self.judged(0, 3, 'water', ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED[1:])
        self.assertTrue(self.by_rule_b({}, 'none'))                                   # the control: the outline opens on this board
        with self.assertRaises(turn.Stop) as stop:                                    # the reader flags the live cell
            self.ordinary(unknown=[(0, 3)], state='none', flagged={(0, 3)})
        self.assertIn('the reader flags the cell on the live board', str(stop.exception))
        plain = self.SMALL[18]
        tint = plain.copy()
        tint[20:50, 20:50] = np.clip(plain[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)
        with self.assertRaises(turn.Stop) as stop:                                    # a faint mark that came after the question
            self.ordinary(unknown=[(0, 3)], state='none', live={(0, 3): tint})
        self.assertIn('the live cell is not the picture that the provisional answer was given for', str(stop.exception))
        self.flags = {(0, 3): 'Water+'}                                               # the reader flags the cell on the frame of the question
        self.assertFalse(self.by_rule_b({}, 'none'))
        self.flags = 'puzzle'                                                         # a frame with a puzzle outline opens nothing
        self.assertFalse(self.by_rule_b({}, 'none'))
        self.flags = {}
        with patch.object(mark_guard, 'frame_flags', side_effect=RuntimeError('the reader gave no answer')):
            self.assertFalse(self.by_rule_b({}, 'none'))
        with patch.object(mark_guard, 'judge', side_effect=RuntimeError('boom')):     # every error is a refusal
            self.assertFalse(self.by_rule_b({}, 'none'))
        self.assertTrue(self.by_rule_b({}, 'none'))

    def test_a_cell_with_a_refused_record_takes_no_provisional_answer_on_any_board(self):
        """The witness rule of review 148 M2 does not depend on the board state: `refused` is what the guard says for THIS board."""
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        tint = self.SMALL[2].copy()
        tint[20:50, 20:50] = np.clip(tint[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)   # 900 faint pixels: "the same board" for rule b, over the faint limit of the guard
        self.assertTrue(turn.answer_pixels(tint, self.SMALL[2]))
        marked = self.second_capture('with-a-tint', change={(2, 0): tint}, mark=1)
        outlined = self.second_capture('with-an-outline', change={(2, 0): dotted(self.SMALL[2], 32)}, mark=2)
        with env(**PHONE):
            both = lambda state: sorted((a['col'], a['row']) for a in silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels, edge=state)[0] if a['provisional'])   # noqa: E731
            self.assertEqual([both(state) for state in STATES], [[(2, 0)]] * 3)
            self.judged_on(outlined, 2, 0, 'water')                                   # the same rune on a capture with a faint outline: refused where rule a asks an edge form
            self.assertEqual([len(both(state)) for state in STATES], [0, 0, 2])       # no edge form: the guard refuses neither, the two answers agree, the cell opens
            self.judged_on(marked, 2, 0, 'water')                                     # the same rune with a faint tint: refused on every board
            self.assertEqual([both(state) for state in STATES], [[], [], []])


if __name__ == '__main__':
    unittest.main()
