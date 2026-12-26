"""Work order 155 round 2 (issue #135; review 155, H1): the LIVE cell itself must look like a clean rune of the user.

The finding: the guard compared the picture of the question with a clean rune, and the live cell with the question. Two marks passed that way although rule a of the cell check
stops them with no answer. (1) A thin outline: the verdict judges the crop of the item, which is cut from the doubled frame, and in that crop a line of one pixel keeps about
88 % of its contrast and a dot 77 %. (2) A mark that is brighter at the turn than at the question.

  Sentence    the recipe of the review at the gate, on the three kinds of board: the same cell ends with a provisional answer as it ends with no answer. And the ask flow
              (judge_store.decide) says for the cell of the question what rule b says for a live cell with that picture. Round 3 (review 155 round 2, M1): a frame that comes
              after the answer for a plain rune.
  CleanRunes  the clean runes of the user in the size of the live board (mark_guard.Clean.live).
  Beside      a cell beside a bracket: rule b and the ask flow leave out what rule a leaves out (a recorded board).
The rule on pictures is in test_mark_guard_155.py (LiveForms), the subset proof in test_mark_guard_155_subset.py. No phone, no model call, no recordings.
"""
import contextlib
import shutil
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import judge_policy
import judge_store
import known_states as ks
import mark_guard
from test_judge import env, silent, EMULATOR, PHONE
from test_mark_guard import Board, CELL, MARKED, NO_FLAG, OPEN, OUTLINED, USER, dotted, read_once, solid, board_answers, turn
from test_mark_guard_155 import rule_a, twin
from test_mark_guard_lows import Recorded

WATER, PLAIN_WATER = CELL['clean-water'], twin(CELL['plain-water'])      # the plain Water of another capture (not the very picture of the cell 2,0 of the board)


def without_the_live_comparison():
    """The guard before round 2, in memory: a cell of a board is not compared with a clean rune (the picture of the question still is)."""
    return patch.object(mark_guard, 'judge_cell', lambda *_: OPEN)


def without_the_strict_line():
    """The guard before round 3, in memory, on a board that differs as a whole: no edge line between the live cell and the question. (On such a board nothing else asks this limit.)"""
    return patch.object(turn, 'CELL_EDGE_LINE', 90)


class Sentence(Board):
    """A provisional answer opens no cell that the cell check stops for a mark when there is no answer. The cell 0,3 of one board, two times: with no answer (rule a alone: its
    gallery has the plain rune), and with a judge record `normal` of the true colour that the real policy of the phone lets count. The other cells that the gallery does not
    have are EXEMPT here (cells under a known mark). The user does not answer them: his word `normal` for an outlined rune makes it a clean example, and then the gap does
    not show."""

    EXEMPT = [(col, row) for col, row, _ in MARKED + OUTLINED[1:]]
    TWINS = dict(strict=0, shimmer=4, none=7)      # with 6 exempt cells: 5, 12 and 17 inexact cells (a board differs as a whole from 21 - 6 on)
    # name: (the picture at the question, the picture at the turn, the kind of board, rule a takes the live cell with no answer)
    FOUND = {'a dotted outline of contrast 14': (dotted(WATER, 14), dotted(WATER, 14), 'strict', False),           # the pictures that opened before round 2
             'a dotted outline of contrast 23': (dotted(WATER, 23), dotted(WATER, 23), 'shimmer', False),
             'a line of contrast 88': (solid(WATER, 88), solid(WATER, 88), 'none', False),
             'a dotted outline of contrast 96': (dotted(WATER, 96), dotted(WATER, 96), 'none', False),
             'a line of contrast 72, at the turn 136': (solid(WATER, 72), solid(WATER, 136), 'none', False)}
    OTHERS = {'a dotted outline of contrast 32': (dotted(WATER, 32), dotted(WATER, 32), 'shimmer', False),         # stopped by the picture of the question, as before
              'a line of contrast 64': (solid(WATER, 64), solid(WATER, 64), 'none', True),                         # the floor of rule a on each kind of board: it opens
              'a dotted outline of contrast 16': (dotted(WATER, 16), dotted(WATER, 16), 'shimmer', True),
              'a dotted outline of contrast 8': (dotted(WATER, 8), dotted(WATER, 8), 'strict', True),
              'a plain rune, strict': (PLAIN_WATER, PLAIN_WATER, 'strict', True),
              'a plain rune, shimmer': (PLAIN_WATER, PLAIN_WATER, 'shimmer', True),
              'a plain rune, none': (PLAIN_WATER, PLAIN_WATER, 'none', True)}

    def setUp(self):
        super().setUp()
        read_once(self)
        self.no_answer = self.review                                    # the store with the clean runes of the user and no provisional record

    def end(self, state, picture, unknown=()):
        """(True, the note) when the cell check takes the cell 0,3 with PICTURE on it, on a board of STATE; (False, the stop) when it stops on it."""
        try:
            notes, _ = self.ordinary(live={(0, 3): picture}, state=self.TWINS[state], exempt=self.EXEMPT, unknown=unknown)
        except turn.Stop as stop:
            self.assertTrue(str(stop).startswith('unknown_or_special_cell:0,3'), str(stop))
            return False, str(stop)
        note, = [note for note in notes if note.startswith('cell 0,3 Water: ')]
        return True, note

    def asked_with(self, name, picture):
        """A new copy of the store with ONE record: the judge says `normal` for the cell 0,3 of a capture that shows PICTURE there. Returns the record."""
        self.review = self.tmp / f'review-{name}'
        shutil.copytree(self.TEMPLATE[0], self.review)
        self.keys = dict(self.TEMPLATE[1])
        key = self.judged_on(self.second_capture(f'run-{name}', change={(0, 3): picture}), 0, 3, 'water')
        record = judge_store.load(self.review)[key]
        self.assertEqual(judge_store.base_decide(self.review, record, judge_policy.load(), 'phone'), OPEN)       # the policy and the colour test alone say yes
        return record

    def test_the_cell_ends_with_a_provisional_answer_as_it_ends_with_no_answer(self):
        for n, (name, (asked, now, state, taken)) in enumerate({**self.FOUND, **self.OTHERS}.items()):
            with self.subTest(picture=name, board=state):
                self.review = self.no_answer
                alone, why = self.end(state, now)
                self.assertEqual(alone, taken, why)
                self.assertTrue(why == 'unknown_or_special_cell:0,3' if not taken else 'accepted by rule a' in why, why)
                record = self.asked_with(n, asked)
                opened, why = self.end(state, now)                                                    # the same board with the answer
                self.assertEqual(opened, alone, why)
                unknown, new_look = self.end(state, now, unknown=[(0, 3)])                            # and when the gallery does not have the look of the rune: only the answer is left
                self.assertEqual(unknown, taken, new_look)
                if taken:
                    self.assertIn('accepted by rule b (PROVISIONAL judge answer', new_look)
                if name in self.FOUND:                                                                # the picture of the question passes; the live cell is what stops it
                    self.assertEqual(mark_guard.verdict(self.review, record, mark_guard.Clean(self.review), state), OPEN)
                    grew = not np.array_equal(asked, now)                                             # brighter at the turn: the strict line against the question stops it first (round 3)
                    words = 'the live cell is not the picture that the provisional answer was given for: ' if grew else 'the live cell is not a clean normal water rune: '
                    for text in (why, new_look):
                        self.assertIn('a provisional answer was refused: mark guard: ' + words, text)
                    if grew:                                                                          # without that line the comparison with the clean rune still stops it
                        with without_the_strict_line():
                            opened, why = self.end(state, now)
                        self.assertFalse(opened)
                        self.assertIn('a provisional answer was refused: mark guard: the live cell is not a clean normal water rune: ', why)
                    with without_the_live_comparison(), without_the_strict_line() if grew else contextlib.nullcontext():     # the twin: before round 2 the same record opened the cell
                        opened, note = self.end(state, now)
                    self.assertTrue(opened and 'accepted by rule b (PROVISIONAL judge answer' in note, note)

    def test_a_frame_that_comes_after_the_answer_for_a_plain_rune_is_not_hidden_by_it(self):
        """Round 3 (review 155 round 2, M1), the case of the review end to end. A plain rune whose look the gallery of rule a does not have: only an answer opens it, and the judge says `normal` for
        it. Then a thin frame comes, and the live board shows it. On a normal board (it differs from the gallery as a whole) neither rule a nor the comparison with the clean rune asks for an edge
        line. So the strict line between the live cell and the question is the only test that sees a frame of 9 to 79 levels: it stops on each kind of board."""
        self.asked_with('plain', PLAIN_WATER)
        live = lambda state, picture: self.end(state, picture, unknown=[(0, 3)])   # noqa: E731
        frames = {f'a line of {level} levels round the rune': solid(PLAIN_WATER, level) for level in (9, 12, 40, 79)}
        frames.update({'a dotted outline of 40 levels': dotted(PLAIN_WATER, 40), 'a darker line of 40 levels': solid(PLAIN_WATER, -40)})
        for state in self.TWINS:
            opened, note = live(state, PLAIN_WATER)                                                   # the control: the rune as it was at the question opens on this board
            self.assertTrue(opened and 'accepted by rule b (PROVISIONAL judge answer' in note, note)
            for name, now in frames.items():
                with self.subTest(frame=name, board=state):
                    opened, why = live(state, now)
                    self.assertFalse(opened, why)
                    self.assertIn('a provisional answer was refused: mark guard: the live cell is not the picture that the provisional answer was given for: ', why)
                    self.assertIn(' weak pixels in one edge line (limits 45, 40, 14, 400, 10); a mark can have come after the question', why)
        for name, now in frames.items():
            with self.subTest(frame=name, board='the normal board, without the strict line'), without_the_strict_line():
                opened, note = live('none', now)                                                      # the twin: before round 3 the answer for the plain rune opened the frame
                self.assertTrue(opened and 'accepted by rule b (PROVISIONAL judge answer' in note, note)

    def test_the_ask_flow_says_for_the_cell_of_the_question_what_rule_b_says_for_a_live_cell(self):
        """judge_store.decide: "it counts" only when the cell of the frame of the question, in the size of the live board, passes. What it cannot know is a mark that gets brighter
        after the question (72, then 136): it says yes for the picture of the question, and the turn stops."""
        policy = judge_policy.load()
        for n, (name, (asked, now, state, taken)) in enumerate({**self.FOUND, **self.OTHERS}.items()):
            with self.subTest(picture=name, board=state):
                record = self.asked_with(n, asked)
                with patch.object(mark_guard, 'board_form', lambda path, state=state: state):         # the frame of the question is a board of that kind (AskForms has board_form itself)
                    ok, why = judge_store.decide(self.review, record, policy, 'phone')
                    self.assertEqual(ok, rule_a(asked, 'water', state), why)
                    self.assertEqual(ok, self.end(state, asked, unknown=[(0, 3)])[0], why)
                    if name in self.FOUND and not ok:
                        self.assertTrue(why.startswith('mark guard: the cell of the question, in the size of the live board, is not a clean normal water rune: '), why)
                        with without_the_live_comparison():
                            self.assertEqual(judge_store.decide(self.review, record, policy, 'phone'), OPEN)

    def test_a_clean_rune_that_cannot_be_read_for_the_live_cell_opens_nothing(self):
        record = self.asked_with('plain', PLAIN_WATER)
        self.assertTrue(self.end('none', PLAIN_WATER, unknown=[(0, 3)])[0])
        for broken in (patch.object(mark_guard.Clean, 'live', side_effect=OSError('gone')), patch.object(mark_guard, 'weak_pixels', side_effect=RuntimeError('boom'))):
            with broken:
                opened, why = self.end('none', PLAIN_WATER, unknown=[(0, 3)])
                self.assertFalse(opened)
                self.assertIn('a provisional answer was refused: mark guard: it cannot run (', why)
                ok, why = judge_store.decide(self.review, record, judge_policy.load(), 'phone')
                self.assertFalse(ok)
                self.assertIn('mark guard: it cannot run (', why)
        with patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN), patch.object(ks.KnownStates, 'clean_places', lambda self, state: []):
            opened, why = self.end('none', PLAIN_WATER, unknown=[(0, 3)])                     # no clean rune of the user at all: nothing to compare the live cell with
            self.assertFalse(opened)
            self.assertIn('the user has confirmed no clean normal water rune', why)

    def test_a_list_of_answers_without_its_clean_runes_opens_nothing(self):
        self.asked_with('plain', PLAIN_WATER)
        with env(**PHONE):
            found, _ = silent(board_answers.recent, self.review, board=[PLAIN_WATER if n == 18 else cell for n, cell in enumerate(self.SMALL)], similar=turn.answer_pixels, edge='none')
            give = lambda: silent(board_answers.match, found, PLAIN_WATER, 0, 3, 'Water', turn.answer_pixels, flagged=NO_FLAG, edge='none')[0]   # noqa: E731
            self.assertIsNotNone(give())
            for answer in found:
                answer['clean'] = None
            self.assertIsNone(give())
            self.assertIn('mark guard: it cannot run (AttributeError', found.guard[(0, 3)])


class CleanRunes(Board):
    """mark_guard.Clean.live: the user's clean runes for a cell in the size of the live board. The review crop is cut from the doubled frame, so the reduced crop of a half-size
    capture is softer than the capture. The rune then gives its cell on that capture too."""

    def test_a_rune_of_a_half_size_capture_gives_its_reduced_crop_and_its_cell(self):
        clean, two = mark_guard.Clean(self.review), 0
        pictures = clean.live('normal')
        for col, row, colour in USER:
            n = 6 * row + col
            small = cv2.resize(self.TILES[n], (90, 90), interpolation=cv2.INTER_AREA)
            expected = [small] if np.array_equal(small, self.SMALL[n]) else [small, self.SMALL[n]]
            mine, = [own for name, own in pictures if name == colour]
            self.assertEqual(len(mine), len(expected), colour)
            self.assertTrue(all(np.array_equal(one, other) for one, other in zip(mine, expected)), colour)
            two += len(expected) == 2
        self.assertGreaterEqual(two, 3)
        self.assertEqual(len(clean('normal')), len(USER))                                             # the verdict about the crop of a question gets the crops, as before
        self.assertEqual(clean.live('enhanced'), [])
        with patch.object(ks, 'user_only', side_effect=AssertionError('the answers were read again')), patch.object(mark_guard, 'question_cell', side_effect=AssertionError('a frame was read again')):
            self.assertIs(clean.live('normal'), pictures)

    def test_a_plain_rune_of_another_capture_opens_on_a_strict_board_because_of_the_cell(self):
        """The plain Dark 2,2 has 12 weak pixels in one edge line against the reduced crop of the clean Dark (the limit is 10), and 9 against its cell."""
        clean, dark = mark_guard.Clean(self.review), self.SMALL[14]
        self.assertFalse(mark_guard.judge(dark, 'dark', 'normal', clean('normal'))[0])                # the crops alone, as the verdict gets them
        self.assertEqual(mark_guard.judge_cell(dark, 'dark', 'normal', clean.live('normal')), OPEN)
        self.judged(2, 2, 'dark', ['normal'], confidence=0.95)
        self.user_says(MARKED, OUTLINED)
        notes, _ = self.ordinary(unknown=[(2, 2)])
        self.assertIn('cell 2,2 Dark: accepted by rule b (PROVISIONAL judge answer', '\n'.join(notes))

    def test_a_rune_of_a_full_size_frame_gives_one_picture(self):
        run = self.tmp / 'full'
        run.mkdir()
        cv2.imwrite(str(run / 'ref.png'), self.FULL)
        import ask_user
        import review_queue as q
        from test_judge import ORDINARY
        _, (key,) = ask_user.ask(run, ['5,2'], review=self.review)
        q.human_label(self.review, key, dict(base='wood', state=['normal'], handling=ORDINARY))
        place = next(place for base, _, place in ks.user_only(self.review).clean_places('normal') if place and place[1] == str((run / 'ref.png').resolve()))
        self.assertIsNone(mark_guard._cell_of(place))
        small = cv2.resize(self.TILES[17], (90, 90), interpolation=cv2.INTER_AREA)
        self.assertTrue(np.array_equal(mark_guard.question_cell(run / 'ref.png', 5, 2), small))        # the cell of a halved full-size frame is the reduced crop

    def test_an_enhanced_answer_is_held_against_the_clean_enhanced_runes_and_opens_one(self):
        """Review 155 round 2, L2. A recorded enhanced Fire (run7-b4-board.png 3,1) in the cells 4,0 and 5,0 of a capture. The user calls 5,0 enhanced: a clean enhanced Fire. On the emulator, where the
        policy lets the state count, the judge's `enhanced` for 4,0 opens it. Held against the clean NORMAL Fire of the user the same rune has over 1,000 strong pixels."""
        bright = turn.tiles(cv2.imread(str(turn.HERE / 'fixtures/run7-b4-board.png')))[9].copy()
        both = {(4, 0): bright, (5, 0): bright}
        run = self.second_capture('enhanced', change=both)
        import ask_user
        import review_queue as q
        from test_judge import ORDINARY
        _, (key,) = ask_user.ask(run, ['5,0'], review=self.review)
        q.human_label(self.review, key, dict(base='fire', state=['enhanced'], handling=ORDINARY))
        self.judged_on(run, 4, 0, 'fire', ['enhanced'])
        clean = mark_guard.Clean(self.review)
        self.assertEqual([colour for colour, _ in clean.live('enhanced')], ['fire'])
        self.assertEqual(mark_guard.judge_cell(bright, 'fire', 'enhanced', clean.live('enhanced'), edge='none'), OPEN)
        self.assertGreater(mark_guard.numbers(bright, CELL['clean-fire'])[0][0], 1000)
        self.assertFalse(mark_guard.judge_cell(bright, 'fire', 'enhanced', clean.live('normal'), edge='none')[0])
        others = [(col, row) for col, row, _ in MARKED + OUTLINED if (col, row) not in both]           # the other cells that the gallery does not have: cells under a known mark here
        for environment, opens in ((EMULATOR, True), (PHONE, False)):                                 # on a phone the policy lets no enhanced answer count
            try:
                notes, _ = self.ordinary(live=both, state='none', exempt=others, **environment)
            except turn.Stop as stop:
                self.assertFalse(opens, str(stop))
                self.assertEqual(str(stop), 'unknown_or_special_cell:4,0')
                continue
            self.assertTrue(opens)
            self.assertIn('cell 4,0 Fire: accepted by rule b (PROVISIONAL judge answer', '\n'.join(notes))
            self.assertIn('cell 5,0 Fire: accepted by rule b (user answered Fire/enhanced', '\n'.join(notes))

    def test_a_frame_that_is_not_the_frame_of_the_answer_gives_no_cell(self):
        places = {(col, row): place for _, _, place in ks.user_only(self.review).clean_places('normal') for col, row in [place[2:]]}
        pixels, path, col, row = places[(0, 0)]
        self.assertTrue(np.array_equal(mark_guard._cell_of((pixels, path, col, row)), self.SMALL[0]))
        self.assertIsNone(mark_guard._cell_of(None))                                                  # a portable row of the catalogue
        self.assertIsNone(mark_guard._cell_of(('0' * 64, path, col, row)))                            # the hash of another picture
        self.assertIsNone(mark_guard._cell_of((pixels, path, 3, 0)))                                  # another cell of the frame
        self.assertIsNone(mark_guard._cell_of((pixels, str(self.tmp / 'gone.png'), col, row)))
        (self.tmp / 'no-picture.png').write_bytes(b'no picture')
        self.assertIsNone(mark_guard._cell_of((pixels, str(self.tmp / 'no-picture.png'), col, row)))
        other = self.second_capture('other', change={(0, 0): dotted(self.SMALL[0], 32)}) / 'ref.png'
        self.assertIsNone(mark_guard._cell_of((pixels, str(other), col, row)))                        # the frame changed after the answer: the crop alone stays


class Beside(Recorded):
    """The Water 1,4 of a recorded board beside the position brackets of 0,4: the glow of the brackets lies on it. Rule a leaves that strip out, and so must the comparison of the
    live cell with the clean rune."""

    FRAME = 'brackets-w1.png'
    SOFT = {(0, 4): 'position', (5, 4): 'position'}

    def test_the_live_cell_beside_a_bracket_opens_with_the_mask_of_rule_a_and_not_without_it(self):
        self.user(1, 2, 'water', 'normal')
        record = self.record(1, 4, 'water')
        mask, cell = turn.soft_masks(self.SOFT)[(1, 4)], self.LIVE[25]
        with env(**EMULATOR):
            found, _ = silent(board_answers.recent, self.review, board=self.LIVE, similar=turn.answer_pixels)
            self.assertIsNotNone(silent(board_answers.match, found, cell, 1, 4, 'Water', turn.answer_pixels, flagged=NO_FLAG, mask=mask)[0])
            self.assertIsNone(silent(board_answers.match, found, cell, 1, 4, 'Water', turn.answer_pixels, flagged=NO_FLAG)[0])
        self.assertIn('mark guard: the live cell is not a clean normal water rune: ', found.guard[(1, 4)])
        self.assertEqual(judge_store.decide(self.review, record, judge_policy.load(), 'emulator'), OPEN)          # the ask flow takes the brackets out too, from the frame of the question

    def test_turn_ordinary_gives_rule_b_the_mask_that_rule_a_uses(self):
        given = {}

        def pixel_rule(cell, label, gallery, bottom=False, mask=None):
            given.setdefault('rule a', mask)
            return False

        def match(answers, cell, col, row, colour, similar, mask=None, **more):
            given['rule b'] = mask
            raise turn.Stop('asked')
        labels = ['Water'] * 30
        exempt = {(n % 6, n // 6): 'Water' for n in range(30) if n != 25}
        board = np.vstack([np.hstack(self.LIVE[6 * r:6 * r + 6]) for r in range(5)])
        with patch.object(turn, 'tolerant_cell_match', pixel_rule), patch.object(board_answers, 'match', match), self.assertRaisesRegex(turn.Stop, '^asked$'):
            turn.ordinary(board, labels, [('Water', CELL['clean-water'])], exempt, answers=[], soft=self.SOFT)
        self.assertIs(given['rule b'], given['rule a'])
        self.assertTrue(np.array_equal(given['rule b'], turn.soft_masks(self.SOFT)[(1, 4)]))


if __name__ == '__main__':
    unittest.main()
