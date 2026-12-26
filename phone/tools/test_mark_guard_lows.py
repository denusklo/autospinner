"""Work order 148 (issue #125): the mark guard, the tests beside the main lines.

  SyntheticStore   the frame of the older judge tests (flat colours, no clean rune of the user): the real guard refuses every plain answer there.
  WithoutTheGuard  the negative tests of test_mark_guard.Gate once more with the guard taken out in memory: the same records then open the same cells.
  Lows             review 148, L4: the mutations that no test of round 1 caught (a clean rune in conflict, the 10-minute window).
  Brackets         review 148, L4: a cell beside a mark that is taken out, through `verdict` and the store, on a recorded board.
  RealReader       the reader of rule a itself (a node run) on a recorded board: its flag alone refuses a cell.
The board `Board` and the fixtures come from test_mark_guard.py. No phone, no model call, no recordings.
"""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import judge_store
import known_states as ks
import mark_guard
import review_queue as q
from test_judge import Store, env, silent, EMULATOR, FAKE, PHONE, ORDINARY
from test_mark_guard import Board, FIXTURES, MARKED, NO_FLAG, OPEN, OUTLINED, PLAIN, only, stand_in_reader, board_answers, special_cells, turn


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
        for out in (patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN), patch.object(mark_guard, 'live', lambda cell, question, bottom=False, flagged=None, edge=None, **_: OPEN)):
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


class Lows(Board):
    """Review 148, L4: the three mutations that no test of round 1 caught."""

    def test_a_rune_whose_type_and_state_are_in_conflict_is_no_clean_example(self):
        """The user answers the pixels of his clean Water (0,0) on a second capture as Fire: one picture with two types, so Water / normal and Fire / normal are in conflict.
        His other Water / normal answer (the made outline at 0,3: his word) has one answer for its own pixels, but its type and state are in conflict: no clean example."""
        _, (key,) = ask_user.ask(self.second_capture(), ['0,0'], review=self.review)
        q.human_label(self.review, key, dict(base='fire', state=['normal'], handling=ORDINARY))
        self.user(0, 3, 'water', 'normal')
        rules, _ = self.rules()
        self.assertLessEqual({('water', ('normal',)), ('fire', ('normal',))}, rules.conflicts)
        self.assertEqual(sorted(base for base, _ in rules.clean_exemplars('normal')), ['dark', 'heart', 'light', 'wood'])
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        found, _ = self.recent()
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertIn('the user has confirmed no clean normal water rune', found.guard[(2, 0)])
        rules, _ = self.rules()
        self.assertFalse(rules.covered(self.png(2, 0))[0])

    def test_the_ten_minute_window_is_guarded_too(self):
        """board_answers.recent without a board (the 10-minute window; no caller of today gives a provisional answer this way): the same guard."""
        self.judged(1, 0, 'water', ['normal'], confidence=0.95)          # the weathered Water
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)          # the plain Water
        for environment in (PHONE, EMULATOR):
            with env(**environment):
                found, err = silent(board_answers.recent, self.review)
            self.assertEqual([(a['col'], a['row']) for a in found if a['provisional']], [(2, 0)], environment)
            self.assertEqual(sorted(found.guard), [(1, 0)])
            self.assertIn('REFUSED: mark guard', err)
            self.assertIsNone(board_answers.match(found, self.SMALL[1], 1, 0, 'Water', lambda cell, small: True, flagged=NO_FLAG))


class Recorded(Store):
    """A private store whose frame is a recorded board of fixtures/judge-boards (540x1170, the board rows only). The marks of the frame and the reader of rule a are the
    REAL ones here (marks.analyse; special_cells.inspect, a node run): no stand-in."""

    GUARD = True
    FRAME = None

    @classmethod
    def setUpClass(cls):
        if cls.FRAME:
            cls.PNG = (FIXTURES / 'judge-boards' / cls.FRAME).read_bytes()
            cls.TILES = cls.LIVE = turn.tiles(turn.drag.board(cv2.imdecode(np.frombuffer(cls.PNG, np.uint8), cv2.IMREAD_COLOR)))

    def record(self, col, row, colour):
        key = self.judged(col, row, colour, ['normal'], confidence=0.95)
        return judge_store.load(self.review)[key]


class Brackets(Recorded):
    """Review 148, L4 (R5): a cell beside a mark that is taken out, through `verdict` and the store. brackets-w1.png: position brackets at 0,4 and 5,4."""

    FRAME = 'brackets-w1.png'

    def test_a_neighbour_of_a_bracket_cell_opens_through_the_store_and_only_with_the_mask(self):
        self.user(1, 2, 'water', 'normal')                               # a plain Water of the same board: the clean rune of the user
        record = self.record(1, 4, 'water')                              # the Water beside the bracket cell 0,4: the glow of the brackets is on it
        clean = mark_guard.Clean(self.review)
        self.assertEqual(mark_guard.verdict(self.review, record, clean), OPEN)
        with patch.object(mark_guard, 'explained', lambda found, col, row: (None, '')):      # the same picture with no mask
            ok, why = mark_guard.verdict(self.review, record, clean)
        self.assertFalse(ok)
        self.assertIn('mark guard: the picture is not a clean normal water rune', why)
        with env(**EMULATOR):
            found, _ = silent(board_answers.recent, self.review, board=self.LIVE, similar=turn.answer_pixels)
            rules, _ = silent(ks.KnownStates, self.review)
        self.assertEqual([(a['col'], a['row']) for a in found if a['provisional']], [(1, 4)])
        self.assertEqual(found.guard, {})
        self.assertEqual(rules.guard_refused, {})
        self.assertEqual(mark_guard.frame_flags(self.frame), {})          # the real reader flags no cell of this board


class RealReader(Recorded):
    """The reader of rule a itself, on a recorded board: goend-096.png. The real reader flags 1,0 (`Water^`); GO is at 5,2."""

    FRAME = 'goend-096.png'

    def test_the_flag_of_the_real_reader_alone_refuses_a_recorded_cell(self):
        flags = mark_guard.frame_flags(self.frame)
        self.assertIn((1, 0), flags)
        self.user(3, 0, 'water', 'normal')                               # the word of the user: a clean rune to compare with (the pixel tests are out below)
        record = self.record(1, 0, 'water')
        clean = mark_guard.Clean(self.review)
        with only():                                                     # no pixel test in force: only the reader is left
            ok, why = mark_guard.verdict(self.review, record, clean)
            self.assertFalse(ok)
            self.assertEqual(why, f'mark guard: the reader flags the cell on the frame of the question ({flags[(1, 0)]}); a provisional answer never stands in for the reader')
            with patch.object(mark_guard, 'frame_flags', lambda path: {}):
                self.assertEqual(mark_guard.verdict(self.review, record, clean), OPEN)      # without the reader the cell opens: nothing else held it
            with env(**EMULATOR):
                found, _ = silent(board_answers.recent, self.review, board=self.LIVE, similar=turn.answer_pixels)
                rules, _ = silent(ks.KnownStates, self.review)
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertIn('the reader flags the cell on the frame of the question', found.guard[(1, 0)])
        self.assertEqual(len(rules.guard_refused), 1)

    def test_a_cell_under_the_go_tag_is_refused_by_name_before_the_reader_is_asked(self):
        self.user(3, 0, 'wood', 'normal')
        record = self.record(5, 2, 'wood')
        with patch.object(mark_guard, 'frame_flags', side_effect=AssertionError('the reader was asked')):
            ok, why = mark_guard.verdict(self.review, record, mark_guard.Clean(self.review))
        self.assertFalse(ok)
        self.assertIn('the cell is under a GO tag', why)


if __name__ == '__main__':
    unittest.main()
