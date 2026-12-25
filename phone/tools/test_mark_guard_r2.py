"""Work order 148 round 2 (issue #125; review 148: M1, M2, M3 and the Low rows): the mark guard at the gate.

  Outline   M1 at the gate: a faint outline with a provisional `normal` that passes the real policy of the phone (the reviewer's rig).
  Reader    the reader of rule a is a witness of the guard, on the frame of the question and on the live board.
  Live      the live cell against the cell of the frame of the question: a mark that came after the question.
  Witness   M2: a record that the guard refuses is never an answer and stays a witness (rule b, the cover), as on master.
  Lows      L4 of the review: a clean rune in conflict, the 10-minute window, a mask through the store (Brackets), and the real reader on a recorded board (RealReader).
The made stores of the subset proof of M2 are in test_mark_guard_subset.py. The rule itself on pictures, the table of the tests of rule a and the first gate tests are in test_mark_guard.py (the board `Board` and the fixtures come from there).
No phone, no model call, no recordings: every test runs from the tracked fixtures.
"""
from datetime import datetime, timedelta, timezone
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
from test_mark_guard import Board, FIXTURES, MARKED, NO_FLAG, OPEN, OUTLINED, PLAIN, dotted, only, solid, board_answers, special_cells, turn


class Outline(Board):
    """Review 148, M1, at the gate: the reviewer's rig. The cell check of master stops on a faint outline when there is no answer (the edge-line test of rule a). A
    provisional `normal` that is true in colour passes the real policy of the phone. Round 1: rule b took the cell. Now the guard refuses it."""

    def test_with_no_answer_the_cell_check_stops_on_each_outline(self):
        self.user_says(MARKED)
        for col, row, colour in OUTLINED:
            with self.assertRaises(turn.Stop) as stop:
                self.ordinary()
            self.assertEqual(str(stop.exception), f'unknown_or_special_cell:{col},{row}')
            self.user(col, row, colour, 'normal')                                    # the word of the user opens it, as before
        notes, _ = self.ordinary()
        self.assertEqual(sum('accepted by rule b (user answered' in note for note in notes), len(MARKED + OUTLINED))

    def test_a_provisional_normal_does_not_open_an_outline(self):
        import judge_policy
        self.user_says(MARKED)
        for col, row, colour in OUTLINED:
            key = self.judged(col, row, colour, ['normal'], confidence=0.95)
            self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[key], judge_policy.load(), 'phone'), OPEN, (col, row))   # the colour policy says yes
        for environment in (PHONE, EMULATOR, FAKE):
            found, _ = self.recent(**environment)
            self.assertEqual([a for a in found if a['provisional']], [], environment)
            self.assertEqual(sorted(found.guard), sorted((c, r) for c, r, _ in OUTLINED))
            rules, _ = self.rules(**environment)
            for col, row, colour in OUTLINED:
                self.assertFalse(rules.covered(self.png(col, row))[0])
        for col, row, colour in OUTLINED:
            with self.assertRaises(turn.Stop) as stop:
                self.ordinary()
            text = str(stop.exception)
            self.assertTrue(text.startswith(f'unknown_or_special_cell:{col},{row}: a provisional answer was refused: mark guard: the picture is not a clean normal {colour} rune'), text)
            self.assertIn('weak pixels in one edge line', text)
            self.user(col, row, colour, 'normal')
        self.assertEqual(judge_store.uses(self.review), [])

    def test_the_two_made_outlines_are_held_by_the_edge_line_alone(self):
        """With the edge limits taken out the guard is the guard of round 1: it lets the dotted and the solid outline count (the hole of M1). The recorded puzzle outline
        (2,3) is also over the strong limits: it stays refused."""
        for col, row, colour in OUTLINED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        with patch.object(turn, 'CELL_EDGE_LINE', 90), patch.object(turn, 'CELL_EDGE_STRONG_LINE', 90):
            found, _ = self.recent()
        self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), [(0, 3), (1, 3)])
        self.assertEqual(sorted(found.guard), [(2, 3)])


class Reader(Board):
    """Round 2: the reader of rule a (special_cells.inspect) is a witness of the guard too, on the frame of the question and on the live board. A provisional answer never
    stands in for the reader."""

    def test_a_cell_that_the_reader_flags_on_the_frame_of_the_question_is_refused(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.flags = {(2, 0): 'Water+'}
        for environment in (PHONE, EMULATOR, FAKE):
            found, _ = self.recent(**environment)
            self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), [(2, 1), (2, 2), (5, 0)])
            self.assertEqual(found.guard, {(2, 0): 'mark guard: the reader flags the cell on the frame of the question (Water+); a provisional answer never stands in for the reader'})
            rules, _ = self.rules(**environment)
            ok, why = rules.covered(self.png(2, 0))
            self.assertFalse(ok)
            self.assertIn('the reader flags the cell on the frame of the question', why)
            self.assertEqual(silent(rules.covered, self.png(5, 0))[0], OPEN)
        self.flags = {}
        self.assertEqual(self.recent()[0].guard, {})                                   # the same store, the reader flags nothing: every plain answer counts

    def test_a_frame_with_a_puzzle_outline_opens_nothing(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.flags = 'puzzle'
        found, _ = self.recent()
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertEqual(set(found.guard.values()), {'mark guard: the frame of the question shows a puzzle outline; a provisional answer says nothing about it'})

    def test_a_reader_that_gives_no_answer_is_a_refusal(self):
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        with patch.object(mark_guard, 'frame_flags', side_effect=special_cells.Refused('The cell reader failed before touch. No touch.')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertIn('mark guard: the picture cannot be compared (Refused', found.guard[(2, 0)])
        self.assertFalse(rules.covered(self.png(2, 0))[0])

    def test_the_cell_check_does_not_take_a_provisional_answer_for_a_cell_that_the_reader_flags_on_the_live_board(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED)
        with self.assertRaises(turn.Stop) as stop:
            self.ordinary(flagged=[(2, 0)], unknown=PLAIN)
        self.assertEqual(str(stop.exception), 'unknown_or_special_cell:2,0: a provisional answer was refused: mark guard: the reader flags the cell on the live board; '
                                              'a provisional answer never stands in for the reader')
        self.assertEqual(judge_store.uses(self.review), [])                            # the refused answer was not used and not logged
        self.user(2, 0, 'water', 'normal')                                             # the word of the user still opens a cell that the reader flags
        notes, _ = self.ordinary(flagged=[(2, 0)], unknown=PLAIN)
        self.assertIn('cell 2,0 Water: accepted by rule b (user answered', '\n'.join(notes))

    def test_a_caller_that_did_not_ask_the_reader_gets_no_provisional_answer(self):
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        found, _ = self.recent()
        said, err = silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels)
        self.assertIsNone(said)
        self.assertEqual(found.guard[(2, 0)], 'mark guard: the reader was not asked about the live cell; a provisional answer never stands in for the reader')
        self.assertIn('REFUSED: mark guard: the reader was not asked', err)
        self.assertEqual(judge_store.uses(self.review), [])

    def enhanced(self):
        """turn.enhanced_marks on the frame of this store when the reader flags 2,0 as the electric candidate Water^ and rule c does not name it."""
        half = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        with env(**EMULATOR), patch.object(special_cells, 'inspect', lambda frame, **kw: [(2, 0, 'Water^')]), patch.object(turn, 'end_spill_marks', lambda frame, flagged: ({}, [])), \
                patch.object(turn, 'enhanced_letters', lambda framed, cells_: {}):
            return silent(turn.enhanced_marks, half, review=self.review)[0]

    def test_a_provisional_enhanced_never_names_an_electric_candidate(self):
        """Every candidate of turn.enhanced_marks is a cell that the reader flags. The guard of the record is taken out here, so only the live part is left."""
        self.judged(2, 0, 'water', ['enhanced'], confidence=0.95)
        with patch.object(mark_guard, 'verdict', lambda review, record, clean_of: OPEN):
            marks_, lines = self.enhanced()
            self.assertEqual(marks_, {})
            self.assertEqual(lines, ['cell 2,0: read as Water^, NOT passed to the solver, a provisional answer was refused: mark guard: the reader flags the cell on the live board; '
                                     'a provisional answer never stands in for the reader'])
            with patch.object(mark_guard, 'live', lambda cell, question, bottom=False, flagged=None: OPEN):      # the twin: without the live part the answer names the cell
                marks_, lines = self.enhanced()
            self.assertEqual(marks_, {(2, 0): 'w'})
        self.user(2, 0, 'water', 'enhanced')                                           # the word of the user names it, as before
        self.assertEqual(self.enhanced()[0], {(2, 0): 'w'})


class Live(Board):
    """Round 2: a provisional answer is a verdict about the picture of the question. Rule b ties it to the live cell with the strong limits alone; the live part of the guard
    (mark_guard.live) holds the faint limit and the edge line between the two pictures too."""

    def setUp(self):
        super().setUp()
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED)

    def test_the_same_picture_opens(self):
        notes, _ = self.ordinary(unknown=[(2, 0)])
        self.assertIn('cell 2,0 Water: accepted by rule b (PROVISIONAL judge answer', '\n'.join(notes))

    def test_a_mark_that_came_after_the_question_is_not_opened(self):
        plain = self.SMALL[2]
        tint = plain.copy()
        tint[20:50, 20:50] = np.clip(plain[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)
        for name, picture, words in (('dotted outline 32', dotted(plain, 32), '18 weak pixels in one edge line'), ('solid line 64', solid(plain, 64), 'weak pixels in one edge line'),
                                     ('a tint of 900 pixels', tint, '0 strong pixels, a patch of 0, 0 in one line, ')):
            with self.subTest(mark=name):
                self.assertTrue(turn.answer_pixels(picture, plain), 'rule b alone (the strong limits) takes the live cell for the picture of the question')
                with self.assertRaises(turn.Stop) as stop:
                    self.ordinary(unknown=[(2, 0)], live={(2, 0): picture})
                text = str(stop.exception)
                self.assertTrue(text.startswith('unknown_or_special_cell:2,0: a provisional answer was refused: mark guard: the live cell is not the picture that the provisional '
                                                'answer was given for'), text)
                self.assertIn(words, text)
        self.assertEqual(judge_store.uses(self.review), [])

    def test_an_answer_of_the_user_is_not_held_by_the_live_part(self):
        self.user(2, 0, 'water', 'normal')
        notes, _ = self.ordinary(unknown=[(2, 0)], live={(2, 0): dotted(self.SMALL[2], 32)})
        self.assertIn('cell 2,0 Water: accepted by rule b (user answered', '\n'.join(notes))

    def test_the_live_cell_is_compared_with_the_cell_of_the_capture_not_with_the_crop(self):
        """The crop of the item is cut from the doubled frame. Reduced again it has weak differences along the edge with no change at all (here 12 in one line for the plain
        Dark): compared with the crop, the live part would refuse a board that did not change."""
        self.assertTrue(np.array_equal(mark_guard.question_cell(self.frame, 2, 2), self.SMALL[14]))
        crop = cv2.resize(self.TILES[14], (90, 90), interpolation=cv2.INTER_AREA)
        self.assertGreater(mark_guard.numbers(self.SMALL[14], crop)[2], turn.CELL_EDGE_LINE)
        self.assertEqual(mark_guard.live(self.SMALL[14], mark_guard.question_cell(self.frame, 2, 2), flagged=NO_FLAG), OPEN)

    def test_a_question_frame_that_cannot_be_read_opens_nothing(self):
        with patch.object(mark_guard, 'question_cell', side_effect=OSError('gone')):
            found, _ = self.recent()
        self.assertEqual([a['question'] for a in found if a['provisional']], [None])
        self.assertIsNone(silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG)[0])
        self.assertEqual(found.guard[(2, 0)], 'mark guard: the live cell cannot be compared with the picture of the question')
        for bad in (None, np.zeros((180, 180, 3), np.uint8), self.SMALL[2].astype(np.float32)):
            self.assertFalse(mark_guard.live(bad, self.SMALL[2], flagged=NO_FLAG)[0])
            self.assertFalse(mark_guard.live(self.SMALL[2], bad, flagged=NO_FLAG)[0])
        found, _ = self.recent()
        with patch.object(mark_guard, 'numbers', side_effect=RuntimeError('boom')):
            self.assertIsNone(silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG)[0])
            self.assertIn('mark guard: it cannot run (RuntimeError', found.guard[(2, 0)])


class Witness(Board):
    """Review 148, M2 (the decision of the commander, as for order 145: a stop never removes a witness). A record that the guard refuses is never an answer, but it still
    speaks against another provisional record, as on master: rule b (two answers for one cell that disagree give no answer) and the cover (the clash rule). Round 1 took the
    refused record out first, so the other one counted: on the emulator and the fake phone a cell opened that master refuses."""

    WHEN = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    def at(self, minutes):
        return (self.WHEN + timedelta(minutes=minutes)).isoformat(timespec='seconds')

    def provisional(self, found):
        return sorted((a['col'], a['row'], a['colour'], a['state']) for a in found if a['provisional'])

    def test_rule_b_two_judge_answers_for_one_cell_that_disagree_give_no_answer(self):
        """S1 and S1c of the review: the plain Water 2,0 asked on two captures of the unchanged board."""
        for first in (dict(base='water', states=['enhanced']), dict(base='fire', states=['normal'])):      # each one is refused by the guard (no clean enhanced Water; no Fire)
            with self.subTest(first=first):
                run = self.second_capture(f"run-{first['base']}")
                self.judged_on(run, 2, 0, **first)
                self.judged(2, 0, 'water', ['normal'], confidence=0.95)                                   # the second answer: true, and the picture is clean
                for environment in (EMULATOR, FAKE):
                    found, _ = self.recent(**environment)
                    self.assertEqual(self.provisional(found), [], environment)                             # as on master: no answer for the cell
                    self.assertIn((2, 0), found.guard)
                    self.assertIsNone(board_answers.match(found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG))
                    with patch.object(mark_guard, 'verdict', lambda review, record, clean_of: OPEN):      # master (the guard out): the two answers disagree, no answer
                        self.assertEqual(self.provisional(self.recent(**environment)[0]), [])
                self.user_says(MARKED, OUTLINED)
                with self.assertRaises(turn.Stop) as stop:
                    self.ordinary(unknown=[(2, 0)], **EMULATOR)
                self.assertTrue(str(stop.exception).startswith('unknown_or_special_cell:2,0: a provisional answer was refused: mark guard'), str(stop.exception))

    def test_rule_b_a_cell_with_a_refused_record_takes_no_provisional_answer_also_when_the_other_one_agrees(self):
        """The stricter option. Two captures of one rune, both answers say Water / normal (so both pass the policy of the PHONE). On the second capture the rune has a faint
        outline: that record is refused. Master takes the cell (two answers that agree). Here the cell takes no provisional answer: the user decides."""
        run = self.second_capture(change={(2, 0): dotted(self.SMALL[2], 32)})
        self.judged_on(run, 2, 0, 'water')
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        for environment in (PHONE, EMULATOR, FAKE):
            found, _ = self.recent(**environment)
            self.assertEqual(self.provisional(found), [], environment)
            self.assertIn('weak pixels in one edge line', found.guard[(2, 0)])
            with patch.object(mark_guard, 'verdict', lambda review, record, clean_of: OPEN):
                self.assertEqual(self.provisional(self.recent(**environment)[0]), [(2, 0, 'Water', 'normal')] * 2)   # master
        self.user(2, 0, 'water', 'normal')                                                                # the answer of the user still wins
        found, _ = self.recent()
        self.assertEqual([(a['col'], a['row']) for a in found if not a['provisional'] and (a['col'], a['row']) == (2, 0)], [(2, 0)])

    def test_the_cover_a_refused_record_still_drops_a_later_record_for_the_same_pixels(self):
        """S3 / S4 of the review: an earlier record for the pixels of 2,0 that the guard refuses (Water / enhanced: the user confirmed no enhanced Water), a later record
        Water / position for the same pixels on another capture. Master keeps the older one and drops the later one: the kind `position` has no answer."""
        self.judged_on(self.RUN, 2, 0, 'water', ['enhanced'], when=self.at(0))
        self.judged_on(self.second_capture(), 2, 0, 'water', ['position'], when=self.at(1))
        for environment in (EMULATOR, FAKE):
            rules, err = self.rules(**environment)
            self.assertEqual(rules.kind_handling('position'), (None, 'no user answer for the state position'), environment)
            self.assertEqual(rules.lookup('water', 'position').token, None)
            self.assertEqual(rules.lookup('water', 'enhanced').token, None)                               # the refused record itself names nothing
            self.assertFalse(rules.covered(self.png(2, 0))[0])
            self.assertEqual(len(rules.guard_refused), 1)
            self.assertIn('dropped: it disagrees with a saved answer for the same pixels', err)
            with patch.object(mark_guard, 'verdict', lambda review, record, clean_of: OPEN):              # master (the guard out): the same answer for `position`
                self.assertEqual(self.rules(**environment)[0].kind_handling('position')[0], None)
        with env(**PHONE):                                                                                # on the phone no such state counts: nothing to drop, nothing opens
            self.assertEqual(judge_store.current(self.review)[0], [])

    def test_the_cover_pixels_with_a_refused_record_take_no_provisional_answer(self):
        """The stricter option, as at rule b: the same pixels on two captures; the earlier record is refused (the reader flags the cell on that frame), the later one agrees
        with it. Master covers the pixels. Here they are not covered: the user decides."""
        self.judged_on(self.RUN, 2, 0, 'water', when=self.at(0))
        run = self.second_capture()
        self.judged_on(run, 2, 0, 'water', when=self.at(1))
        frames = {str(self.RUN / 'ref.png'): {(2, 0): 'Water+'}}
        with patch.object(mark_guard, 'frame_flags', lambda path: frames.get(str(path), {})):
            for environment in (PHONE, EMULATOR, FAKE):
                rules, _ = self.rules(**environment)
                self.assertEqual(rules.covered(self.png(2, 0)), (False, 'a provisional answer for these pixels was refused: mark guard: the reader flags the cell on the frame of the '
                                                                        'question (Water+); a provisional answer never stands in for the reader'), environment)
                self.assertEqual(rules._prov_crops, {})
        rules, _ = self.rules()                                                                           # the reader flags nothing: both records count, the pixels are covered
        self.assertEqual(silent(rules.covered, self.png(2, 0))[0], OPEN)
        self.assertIn(rules._prov_crops[ks.crop_hash(self.png(2, 0))]['key'], judge_store.load(self.review))

    def test_the_cover_a_refused_record_still_votes_on_the_handling_of_its_state(self):
        """The kind `normal` has no clash rule on master. A provisional Fire / normal with the handling `do not touch` (the user has no Fire / normal answer) makes the
        handlings of the state normal differ on master: no rule. The guard refuses the record (no clean Fire); its vote stays."""
        q.human_label(self.review, self.keys[(3, 0)], dict(base='fire', state=['enhanced'], handling=ORDINARY))   # the user changes his only Fire / normal answer
        self.judged(5, 0, 'fire', ['normal'], handling='do not touch', confidence=0.95)
        for environment in (EMULATOR, FAKE):
            rules, _ = self.rules(**environment)
            self.assertEqual(len(rules.guard_refused), 1)
            handling, why = rules.kind_handling('normal')
            self.assertIsNone(handling, environment)
            self.assertIn('give different handling', why)
            self.assertEqual(rules.lookup('fire', 'normal').token, None)
            self.assertEqual(rules.lookup('water', 'normal').token, 'w')                                  # the answers of the user are as before
            with patch.object(mark_guard, 'verdict', lambda review, record, clean_of: OPEN):
                self.assertIsNone(self.rules(**environment)[0].kind_handling('normal')[0])                # master
        with env(**PHONE):
            rules = silent(ks.KnownStates, self.review)[0]
        self.assertEqual(rules.kind_handling('normal'), (ORDINARY, ''))                                   # on the phone the record does not pass the policy: no witness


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
        return judge_store.load(self.review)[self.judged(col, row, colour, ['normal'], confidence=0.95)]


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
