"""Work order 117: the two HP bars of one boss (issue #19), --clear-all with frozen runes (issue #23), the three free-text sticky answers (issue #25).
No device, no input, no recordings: the fixtures (fixtures/wo117) are cut from saved frames.

bars-*.png        rows 424 to 457, columns 88 to 455 of a 540x1170 frame: only the HP bars. two_* = two bars, one_* = one bar; the number is the active bar.
                  two_a/one_a: sat-1212/relic (300, 320, 340, 360-1); two_b/one_b: preset-run/s4/b (q3, p2, r4, v3_5); one_c: arena-1214/cmd/b4w1-after;
                  video_a: a frame of a lossy video (sat-1212/relic/v2/e206).
                  Round 2 (review 117): glow_right, glow_left: gods-night/pc/w9g and w9l, a glow over two full bars; one_glow22: gods-night/b/cd355-after, one bar at 22 percent
                  under a glow; alone_*: one bar for each enemy on a background like a frame (20260711-233122_after-spin, enota6-20261203-101435/w1).
frozen-board.png  the board of relics-20261204-1121/rank1/drag-gate-1796357708662425000.raw: eight full ice crystals.
"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / 'phone/tools'))
import board_answers
import enemy
import known_states
import special_cells
import status
import turn
import test_frozen_73 as F
import test_kinds_62 as K

FIX = HERE / 'fixtures/wo117'
MOVABLE = special_cells.MOVABLE_HANDLING


def bars_frame(name):
    frame = np.full((1170, 540, 3), 45, np.uint8)
    frame[424:458, 88:456] = cv2.imread(str(FIX / f'bars-{name}.png'))
    return frame


def signal_text(frame):
    """What the wave signal reads (enemy.hp_stack). It is stricter than the text for a person (enemy.hp_text, issue #80)."""
    return enemy.text_of(enemy.hp_stack(frame))


class TwoBars(unittest.TestCase):
    def test_the_active_upper_bar_comes_first(self):
        for name, text in (('two_a81', '81%+100%'), ('two_a40', '40%+100%'), ('two_a11', '11%+100%'), ('two_b67', '67%+100%'), ('two_b100', '100%+100%')):
            with self.subTest(name):
                self.assertEqual(enemy.hp_text(bars_frame(name)), text)

    def test_one_bar_prints_as_before(self):
        for name, text in (('one_a100', '100%'), ('one_b100', '100%'), ('one_b5', '5%'), ('one_c100', '100%')):
            with self.subTest(name):
                self.assertEqual(enemy.hp_text(bars_frame(name)), text)

    def test_an_upper_bar_that_is_not_readable_is_a_question_mark(self):
        self.assertEqual((signal_text(bars_frame('video_a')), enemy.hp_text(bars_frame('video_a'))), ('?+100%', '81%+100%'))   # the two ends of the bar say more
        frame = bars_frame('two_a40')
        frame[424:441, 200:240] = 255                       # a damage number over a part of the upper bar
        self.assertEqual(enemy.hp_text(frame), '?+100%')

    def test_an_empty_upper_bar_is_zero(self):
        frame = bars_frame('two_a11')
        frame[431:435, 111:160] = (12, 13, 12)
        self.assertEqual(enemy.hp_text(frame), '0%+100%')

    def test_the_comparison_of_two_frames_still_uses_the_lower_bar_only(self):
        self.assertEqual(enemy.hp_bars(bars_frame('two_a11')), [(111, 429, 100)])
        self.assertEqual(enemy.hp_bars(bars_frame('two_a11')), enemy.hp_bars(bars_frame('one_a100')))
        self.assertEqual(enemy.changed(bars_frame('two_a81'), bars_frame('two_a11')), 'same')

    def test_the_status_line_carries_it(self):
        data = dict(status.UNKNOWN, warnings=[], hp=(120, 200), enemy_cd=[1], cd_complete=True)
        text = status.line(data, board='ordinary', enemy_hp=enemy.hp_text(bars_frame('two_a11')))
        self.assertIn(' enemy_hp=11%+100% ', text)


class PiecesOfABar(unittest.TestCase):
    """Review 117 (Medium): a glow leaves a piece of the bar, and the percentage of a piece looked like a dying enemy."""

    X0, X1 = 102, 438                                        # the two bars of glow_right and glow_left; both are full
    TRACK = (12, 13, 12)

    def darkened(self, name, percent):
        frame = bars_frame(name)
        frame[enemy.UPPER_FILL, self.X0 + round((self.X1 - self.X0) * percent / 100):self.X1] = self.TRACK
        return frame

    @staticmethod
    def ornament(frame, x, side, bar):
        colours, compared = enemy._ornament(bar, side)
        left = x - colours.shape[1] if side < 0 else x
        frame[enemy.CAP_ROWS[bar]:enemy.CAP_ROWS[bar] + enemy.CAP_HEIGHT, left:left + colours.shape[1]][compared] = colours[compared]

    def test_a_piece_never_gives_a_number_for_the_active_bar(self):
        self.assertEqual(enemy.hp_bars(bars_frame('glow_right')), [(398, 438, 100)])      # the pieces that the gates still see
        self.assertEqual(enemy.hp_bars(bars_frame('glow_left')), [(102, 166, 100)])
        for percent in (100, 90, 70, 50, 20, 0):
            with self.subTest(percent):
                self.assertEqual(signal_text(self.darkened('glow_right', percent)), '?+100%')   # the piece is full up to the real right end: a full lower bar
                self.assertEqual(signal_text(self.darkened('glow_left', percent)), '?+?')
                for name in ('glow_right', 'glow_left'):   # issue #80: from the two ends of each bar, behind the glow; `?`: the glow covers the edge of the fill
                    self.assertIn(enemy.hp_text(self.darkened(name, percent)), (f'{percent}%+100%', '?+100%'))
        self.assertEqual([enemy.hp_text(self.darkened('glow_right', percent)) for percent in (100, 90, 50, 20, 0)], ['100%+100%', '90%+100%', '50%+100%', '20%+100%', '0%+100%'])

    def test_the_frame_of_the_upper_bar_outside_the_piece_is_enough(self):
        frame = self.darkened('glow_right', 50)
        for bar in ('upper', 'lower'):
            self.ornament(frame, 398, -1, bar)               # an effect that looks like the ornaments
        self.assertTrue(enemy.whole_bar(frame, 398, 438))
        self.assertEqual(enemy.upper_bar(frame, 398, 438), '?')

    def test_each_missing_ornament_is_enough(self):
        self.assertEqual(enemy.hp_text(bars_frame('two_a40')), '40%+100%')
        for bar, side, x, text in (('upper', -1, 111, '?+100%'), ('upper', 1, 429, '?+100%'), ('lower', -1, 111, '?+100%'), ('lower', 1, 429, '?+?')):
            with self.subTest(bar=bar, side=side):
                frame = bars_frame('two_a40')
                top = enemy.CAP_ROWS[bar]
                frame[top:top + enemy.CAP_HEIGHT, slice(x - 14, x - 1) if side < 0 else slice(x + 1, x + 13)] = (190, 235, 250)   # pale: the cap rule of hp_bars takes it for a cap
                self.assertEqual(enemy.hp_text(frame), text)

    def test_a_piece_of_a_single_bar(self):
        frame = bars_frame('one_glow22')
        self.assertEqual(enemy.hp_bars(frame), [(357, 427, 0)])
        self.assertEqual((signal_text(frame), enemy.hp_text(frame)), ('?', '21%'))   # it was 0% ("dying"); the bar has 21 or 22 percent

    def test_a_piece_that_is_full_up_to_the_right_end_keeps_its_number(self):
        """Issue #80 (dmg-1218/b8/f26): a heart hides the left end of a full bar. The ends alone say nothing there."""
        frame = bars_frame('one_a100')
        frame[440:458, 111:125] = (60, 60, 230)
        with patch('bar_ends.read', return_value=[(111, 429, '?', None)]):
            with patch.object(enemy, 'hp_stack', return_value=[(125, 429, 100, None)]):
                self.assertEqual(enemy.hp_text(frame), '100%')
            with patch.object(enemy, 'hp_stack', return_value=[(125, 429, '?', None)]):
                self.assertEqual(enemy.hp_text(frame), '?')

    def test_an_enemy_with_three_bars_has_no_number_for_the_active_one(self):
        """Issue #80: gods-night/b, m43 (three full bars) was `100%+100%`. The crop is the one of the bridge tests."""
        frame = np.full((1170, 540, 3), 45, np.uint8)
        frame[408:458, 88:456] = cv2.imread(str(Path(__file__).resolve().parents[4] / 'bridge' / 'golden' / 'three-bars.png'))
        self.assertEqual((signal_text(frame), enemy.hp_text(frame)), ('100%+100%', '?+100%'))

    def test_a_single_bar_on_a_background_like_a_frame_is_not_two_bars(self):
        self.assertEqual(enemy.hp_text(bars_frame('alone_25')), '25%')
        self.assertEqual(enemy.hp_text(bars_frame('alone_pair')), '100%,100%')


class FrozenClearAll(F.Crops180, K.Answers):
    """Owner decision 11 of 2026-12-22: the tools keep refusing. The Node solver is real."""

    CELLS = [(0, 4), (1, 2), (1, 3), (1, 4), (3, 4), (4, 4), (5, 3), (5, 4)]

    def setUp(self):
        super().setUp()
        self.frame = turn.embed_board(cv2.imread(str(FIX / 'frozen-board.png')))
        self.runs = 0

    def marks(self):
        with patch.object(board_answers, 'review_dir', lambda review=None: self.review):
            return turn.frozen_marks(self.frame)

    def plan(self, flags, marks):
        self.runs += 1
        log = self.data / f'plan{self.runs}.log'
        try:
            path, _ = turn.dry(self.frame, turn.merge_mark_cells(['--max-path=8', '--beam=100', *flags], marks), 90, log, frozen=marks)
            return path, log.read_text(encoding='utf-8-sig')
        except turn.Stop as stop:
            self.assertNotIn('[TOS] PATH=', log.read_text(encoding='utf-8-sig'))
            return None, str(stop)

    def test_without_the_users_answer_every_plan_is_refused(self):
        marks, lines = self.marks()
        self.assertEqual((marks, len(lines)), ({}, len(self.CELLS)))
        self.assertTrue(all('no user answer for the state frozen' in line for line in lines))
        for flags in (['--clear-all=h'], []):
            path, text = self.plan(flags, marks)
            self.assertIsNone(path)
            self.assertIn('ABORT=unknown-or-special', text)

    def test_with_the_answer_clear_all_is_refused_with_its_own_reason_for_every_colour(self):
        self.answer('frozen', 'water', MOVABLE, 'frozen-full1.png')
        marks, _ = self.marks()
        self.assertEqual(sorted(marks), self.CELLS)
        for colour in ('w', 'f', 'g', 'l', 'd', 'h', 'h,w'):
            with self.subTest(colour):
                path, text = self.plan([f'--clear-all={colour}'], marks)
                self.assertIsNone(path)
                self.assertIn('ABORT=clear-all-frozen', text)
        path, text = self.plan([], marks)                    # the refusal belongs to --clear-all: the same board without it has a plan
        self.assertTrue(path)
        self.assertIn('FROZEN_RESULT=frozen:8/8 ok', text)


class StickyFreeText(K.Answers):
    """Issue #25, owner decision 5: the three answers of 2026-12-09 name the state in free words with the handling "normal". They stay as they are; the cells
    (2,3 and 1,4 of this board) are sticky, do not touch."""

    THREE = [('sticky. when drag touched, it will stop. can suggest new name for this states', 'water', 'sticky-water-139.png'),
             ('same as sticky', 'heart', 'sticky-heart-140.png'), ('sticky.', 'heart', 'sticky-heart-139.png')]

    def free_text(self):
        with patch.object(K, 'human_label', lambda review, key, form: real(review, key, dict(form, state=['new'], new_state=form['state']))):
            for state, base, crop in self.THREE:
                self.answer(state, base, K.ORDINARY, crop)

    def test_they_never_open_the_cells(self):
        self.free_text()
        self.assertIsNone(known_states.KnownStates(self.review, provisional=None).kind_handling('sticky')[0])
        self.assertIn('no user answer for the state sticky', self.refused('w2'))

    def test_next_to_a_real_answer_the_cells_are_do_not_touch(self):
        self.free_text()
        self.answer('sticky', 'water', K.DO_NOT_TOUCH)
        self.assertEqual(known_states.KnownStates(self.review, provisional=None).kind_handling('sticky'), (K.DO_NOT_TOUCH, ''))
        self.accepted('w2')                                  # the recorded route stays out of both cells
        for cell, route in (('2,3', [(2, 2), (2, 3), (3, 3)]), ('1,4', [(1, 3), (1, 4), (2, 4)])):
            with self.subTest(cell):
                self.assertIn(f'passes through the sticky cell {cell}', self.refused('w2', K.compose('w2', route)))


real = K.human_label


if __name__ == '__main__':
    unittest.main()
