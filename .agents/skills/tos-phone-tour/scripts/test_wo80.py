"""Work order 80, point 2: the start/end shield (始終盾) read over three captures and the burst of the GO tag and the sparks of the END mark over the edge of the
neighbour cells (the cells that the gate refused on the phone in the arena of 2026-12-12/13: sat-1212 battle 2 wave 5, battle 3 wave 3, battle 5 wave 5).

The boards are strips of saved captures (fixtures/wo80/*-board.png, rows 620-1070 of the 540x1170 frame): `a` frames show both marks, `end-missed` frames are
captures where the END sparks were not seen (marks.find_end finds nothing), `big-spill` has the largest burst over a neighbour. No device is touched.
"""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import marks
from replay93 import paint_out_sparks
import special_cells
import spin_one
import turn

FIX = HERE / 'fixtures/wo80'
WAVES = {'b2w5': ((5, 2), (1, 3)), 'b3w3': ((0, 0), (1, 4)), 'b5w5': ((2, 1), (4, 0))}   # GO and END of the three waves (read from the pictures)
_REAL_INSPECT = special_cells.inspect


def patient_inspect(frame, timeout=120, detail=False):
    return _REAL_INSPECT(frame, timeout=timeout, detail=detail)


def setUpModule():
    special_cells.inspect = patient_inspect


def tearDownModule():
    special_cells.inspect = _REAL_INSPECT


def frame(name):
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = cv2.imread(str(FIX / f'{name}-board.png'))
    return out


def missed_frame(wave):
    """A capture where the END sparks are NOT seen. Work order 93: the sparks test of marks.find_end now finds the sparks of the recorded `end-missed` captures (b2w5 at 1,3 and
    b3w3 at 1,4, the cells of the good captures), so the capture is made by painting the red sparks of the END cell and its ring out of the recorded one."""
    return paint_out_sparks(frame(f'{wave}-end-missed'), WAVES[wave][1])


class RouteOverCaptures(unittest.TestCase):
    def test_both_marks_are_read_on_a_good_capture(self):
        for wave, route in WAVES.items():
            with self.subTest(wave):
                self.assertEqual(marks.read_route([frame(f'{wave}-a')]), route)

    def test_a_capture_that_misses_the_end_sparks_gives_go_alone_and_the_next_captures_complete_it(self):
        for wave, (go, end) in (('b2w5', WAVES['b2w5']), ('b3w3', WAVES['b3w3'])):
            with self.subTest(wave):
                missed, good = missed_frame(wave), frame(f'{wave}-a')
                self.assertEqual(marks.find_end(frame(f'{wave}-end-missed')), end)   # work order 93: the recorded capture shows the sparks and is read now
                self.assertEqual(marks.read_route([missed]), (go, None))
                self.assertEqual(marks.read_route([missed, missed, good]), (go, end))
                self.assertEqual(marks.read_route([missed, good, missed]), (go, end))

    def test_a_mark_in_two_places_is_refused(self):
        with self.assertRaises(marks.RouteIssue) as caught:
            marks.read_route([frame('b2w5-a'), frame('b3w3-a')])      # GO at 5,2 and GO at 0,0
        self.assertIn('go_in_2_places', str(caught.exception))
        gos, ends = iter([(1, 1), (1, 1), (1, 1)]), iter([(2, 2), None, (3, 3)])
        with patch.object(marks, 'find_go', side_effect=lambda f: next(gos)), patch.object(marks, 'find_end', side_effect=lambda f: next(ends)):
            with self.assertRaises(marks.RouteIssue) as caught:
                marks.read_route([0, 1, 2])
        self.assertIn('end_in_2_places', str(caught.exception))

    def test_no_go_tag_in_any_capture_is_no_route(self):
        plain = np.zeros((1170, 540, 3), np.uint8)
        self.assertEqual(marks.read_route([plain, plain]), (None, None))

    def test_mark_info_looks_again_only_when_one_mark_is_missing(self):
        missed, good = missed_frame('b2w5'), frame('b2w5-a')
        with self.assertRaises(turn.Stop) as caught:
            turn.mark_info(missed)                                   # one capture: GO without END, as before
        self.assertEqual(str(caught.exception), 'go_mark_without_end_mark')
        calls = []
        info = turn.mark_info(missed, more=lambda: calls.append(1) or [missed, good])
        self.assertEqual((info['route'], info['flags'][:2], len(calls)), (((5, 2), (1, 3)), ['--start=5,2', '--end=1,3'], 1))
        info = turn.mark_info(good, more=lambda: calls.append(1) or [])
        self.assertEqual((info['route'], len(calls)), (((5, 2), (1, 3)), 1))   # both marks on the first capture: no further capture
        with self.assertRaises(turn.Stop) as caught:
            turn.mark_info(missed, more=lambda: [missed, missed])    # END never seen in three captures
        self.assertEqual(str(caught.exception), 'go_mark_without_end_mark')
        with self.assertRaises(turn.Stop) as caught:
            turn.mark_info(missed, more=lambda: [frame('b3w3-a')])  # the GO tag somewhere else in a later capture
        self.assertIn('start_end_marks_moved', str(caught.exception))

    def test_more_frames_captures_twice_without_a_touch(self):
        with patch.object(turn.time, 'sleep') as sleep, patch.object(turn.drag, 'capture_raw', return_value=b'raw') as capture, patch.object(turn.drag, 'raw_frame', return_value='f'):
            self.assertEqual(turn.more_frames(['adb']), ['f', 'f'])
        self.assertEqual((capture.call_count, sleep.call_count), (2, 2))


class SpillOverTheEdge(unittest.TestCase):
    """The gate (turn.inspect_cells: reader, pixel rules, reader flags) on the recorded boards."""
    gallery = None

    @classmethod
    def setUpClass(cls):
        cls.gallery = turn.atlas()

    def inspect(self, name, more=()):
        return turn.inspect_cells(frame(name), self.gallery, 120, more=lambda: [frame(m) for m in more])

    def test_every_recorded_start_end_board_passes_the_gate(self):
        for name, more in (('b2w5-a', ()), ('b2w5-098', ()), ('b2w5-big-spill', ()), ('b2w5-end-missed', ('b2w5-a', 'b2w5-a')),
                           ('b3w3-a', ()), ('b3w3-end-missed', ('b3w3-a', 'b3w3-a')), ('b3w3-spill', ()), ('b5w5-a', ())):
            if not (FIX / f'{name}-board.png').is_file():
                continue
            with self.subTest(name):
                self.assertEqual(len(self.inspect(name, more)), 30)

    def test_without_the_spill_rule_the_same_boards_are_refused_on_a_neighbour(self):
        """The refusals of the phone: 5,1 (b2w5), 1,0 (b3w3), 2,0 (b5w5)."""
        with patch.object(turn, 'spill_masks', return_value={}):
            for name, cell in (('b2w5-a', '5,1'), ('b3w3-a', '1,0'), ('b5w5-a', '2,0')):
                with self.subTest(name), self.assertRaises(turn.Stop) as caught:
                    self.inspect(name)
                self.assertEqual(str(caught.exception), f'unknown_or_special_cell:{cell}')

    def test_the_spill_rule_does_not_excuse_a_real_difference(self):
        """Next to the GO cell (5,2) the cell 4,2 is the one on its left: its right edge faces the mark."""
        def board_with(patcher):
            f = frame('b2w5-a')
            cell = f[620 + 2 * 90:620 + 3 * 90, 4 * 90:5 * 90]
            patcher(cell)
            return f

        def refused(f):
            with self.assertRaises(turn.Stop):
                turn.inspect_cells(f, self.gallery, 120)

        refused(board_with(lambda c: c.__setitem__((slice(30, 60), slice(30, 60)), (128, 128, 128))))              # a grey blob in the middle of the rune
        refused(board_with(lambda c: c.__setitem__((slice(10, 70), slice(10, 40)), (40, 230, 60))))                # a green blob away from the facing edge
        refused(board_with(lambda c: c.__setitem__((slice(10, 80), slice(50, 90)), (40, 230, 60))))                # green over the facing strip: more than a spill (above SPILL_MAX)

    def test_masks_exist_only_for_the_neighbours_and_face_the_mark(self):
        masks = turn.spill_masks({(5, 2): 'go', (1, 3): 'end'})
        self.assertNotIn((5, 2), masks)
        self.assertNotIn((1, 3), masks)
        self.assertEqual(sorted(c for c in masks if c[0] >= 4), [(4, 1), (4, 2), (4, 3), (5, 1), (5, 3)])
        left = np.full((90, 90, 3), 60, np.uint8)
        lit = left.copy()
        lit[40:50, 70:80] = (40, 230, 60)          # lime in the right edge strip of 4,2 (the GO tag is to its right)
        self.assertTrue(masks[(4, 2)](lit, left)[40:50, 70:80].all())
        lit2 = left.copy()
        lit2[40:50, 5:15] = (40, 230, 60)          # lime on the far side is not excused
        self.assertFalse(masks[(4, 2)](lit2, left).any())
        red = left.copy()
        red[40:50, 70:80] = (30, 30, 230)          # the colours of the END mark do not excuse a cell next to the GO tag alone
        self.assertFalse(masks[(4, 2)](red, left)[40:50, 70:80].any())
        self.assertEqual(turn.spill_of(dict(route=((1, 1), (2, 2)))), {(1, 1): 'go', (2, 2): 'end'})
        self.assertEqual(turn.spill_of(dict(route=None)), {})

    def test_a_colour_the_exemplar_has_there_is_not_excused(self):
        masks = turn.spill_masks({(5, 2): 'go'})
        example = np.full((90, 90, 3), 60, np.uint8)
        example[40:50, 70:80] = (40, 230, 60)      # a Wood rune has green there itself
        same = example.copy()
        self.assertFalse(masks[(4, 2)](same, example).any())


class SpinPlaysStartEnd(unittest.TestCase):
    def test_spin_reads_the_marks_and_types_start_and_end_by_itself(self):
        f = frame('b2w5-end-missed')
        good = frame('b2w5-a')
        with patch.object(turn, 'more_frames', return_value=[good, good]):
            got = spin_one.start_end_marks(f, ['--clear-all=l', '--max-moves=30'], ['adb'])
        self.assertEqual(got['options'][:2], ['--clear-all=l', '--max-moves=30'])
        self.assertIn('--start=5,2', got['options'])
        self.assertIn('--end=1,3', got['options'])
        self.assertEqual(got['marked']['route'], ((5, 2), (1, 3)))
        self.assertEqual(sorted(got['exempt']), [(1, 3), (5, 2)])

    def test_typed_start_and_end_must_name_the_cells_of_the_marks(self):
        good = frame('b2w5-a')
        got = spin_one.start_end_marks(good, ['--start=5,2', '--end=1,3'], ['adb'])
        self.assertEqual(sorted(o for o in got['options'] if o.startswith(('--start', '--end'))), ['--end=1,3', '--start=5,2'])   # once, not twice
        with self.assertRaises(turn.Stop) as caught:
            spin_one.start_end_marks(good, ['--start=0,0', '--end=1,3'], ['adb'])
        self.assertIn('typed_start_differs_from_the_mark', str(caught.exception))

    def test_a_board_without_a_go_tag_is_left_alone(self):
        plain = np.zeros((1170, 540, 3), np.uint8)
        got = spin_one.start_end_marks(plain, ['--clear-all=l'], ['adb'])
        self.assertEqual((got['options'], got['exempt'], got['marked']), (['--clear-all=l'], {}, None))


class ArenaStripsAnimate(unittest.TestCase):
    """Work order 80, point 4: `wave_stage_or_dialog_changed` at move 0 on sat-1212 battle 2 (4 of 4 loops): the top strip (rows 0-119) of the reference and
    of the planning capture differ in 1 or 2 pixels of row 119 by 1 to 3 levels (the glow of the defender and the pink arrows under the portraits move)."""

    def pairs(self):
        out = []
        for ref in sorted((FIX / 'strips').glob('*-ref.png')):
            out.append((ref.name, cv2.imread(str(ref)), cv2.imread(str(ref).replace('-ref.png', '-live.png'))))
        self.assertEqual(len(out), 4)
        return out

    def test_the_recorded_strips_differ_a_little_and_pass_in_the_arena_only(self):
        for name, ref, live in self.pairs():
            with self.subTest(name):
                self.assertFalse(np.array_equal(ref, live))
                self.assertLessEqual(int((np.abs(ref.astype(int) - live.astype(int)).max(2) > 3).sum()), 0)   # 1 to 3 levels
                with patch.object(turn, 'ARENA', True):
                    self.assertTrue(turn.strips_unchanged(ref, live))
                with patch.object(turn, 'ARENA', False):
                    self.assertFalse(turn.strips_unchanged(ref, live))      # a PvE plan keeps the exact comparison

    def test_a_dialog_a_banner_or_a_result_screen_still_changes_the_scene(self):
        _, ref, live = self.pairs()[0]
        with patch.object(turn, 'ARENA', True):
            for rows, cols in ((slice(30, 60), slice(100, 400)), (slice(0, 120), slice(0, 540)), (slice(110, 120), slice(0, 540)), (slice(50, 54), slice(10, 20))):
                changed = live.copy()
                changed[rows, cols] = 255 - changed[rows, cols]
                pixels = int((np.abs(changed.astype(int) - ref.astype(int)).max(2) > turn.ARENA_STRIP_LEVEL).sum())
                self.assertEqual(turn.strips_unchanged(ref, changed), pixels <= turn.ARENA_STRIP_PIXELS, (rows, cols, pixels))
            big = live.copy()
            big[30:60, 100:400] = 255 - big[30:60, 100:400]
            self.assertFalse(turn.strips_unchanged(ref, big))
            few = live.copy()
            few[119, 270:272] = 255                      # two bright pixels: a glow (24 levels or more) is still within the limit
            self.assertTrue(turn.strips_unchanged(ref, few))


class HelperList(unittest.TestCase):
    """Work order 80, point 5: helper.py select refused twice ("the list moved or was covered") because the portraits and chips of the list animate: two captures of
    a resting list differ by 5.1 and 5.2 on average (the limit was 1.5). The rows are now compared by their SHIFT."""

    def frame(self, name):
        import helper
        band = cv2.imread(str(FIX / name))      # 300 recorded rows of the list, repeated over the list area
        out = np.zeros((helper.H, helper.W, 3), np.uint8)
        rows = helper.LIST_BOTTOM - helper.LIST_TOP
        out[helper.LIST_TOP:helper.LIST_BOTTOM] = np.tile(band, (rows // 300 + 1, 1, 1))[:rows]
        return out

    def test_two_captures_of_a_resting_list_are_the_same_list(self):
        import helper
        first, second = self.frame('helper-list1-a.png'), self.frame('helper-list1-b.png')   # the two animation phases that both recorded attempts showed
        for n, (a, b) in enumerate(((first, second), (second, first)), 1):
            self.assertGreater(float(np.mean(cv2.absdiff(a[helper.LIST_TOP:helper.LIST_BOTTOM], b[helper.LIST_TOP:helper.LIST_BOTTOM]))), 1.5)   # the old limit refused them
            self.assertTrue(helper.same_list(a, b), n)
            dx, dy, peak = helper.list_shift(a, b)
            self.assertLess(max(abs(dx), abs(dy)), 0.2)
            self.assertGreater(peak, 0.5)

    def test_a_list_that_moved_is_not_the_same_list(self):
        import helper
        a, b = self.frame('helper-list1-a.png'), self.frame('helper-list1-b.png')
        for shift in (3, 6, 40, 120):
            self.assertFalse(helper.same_list(a, np.roll(b, shift, axis=0)), shift)       # a fling that still runs
            self.assertFalse(helper.same_list(a, np.roll(b, -shift, axis=0)), shift)
        self.assertFalse(helper.same_list(a, np.roll(b, 4, axis=1)))                      # sideways too
        self.assertAlmostEqual(helper.list_shift(a, np.roll(b, 3, axis=0))[1], 3.0, delta=0.2)

    def test_a_covered_or_other_screen_is_not_the_same_list(self):
        import helper
        a = self.frame('helper-list1-a.png')
        self.assertFalse(helper.same_list(a, np.zeros_like(a)))
        dimmed = (a * 0.4).astype(np.uint8)
        self.assertFalse(helper.same_list(a, dimmed))
        popup = a.copy()
        popup[helper.LIST_TOP + 500:helper.LIST_TOP + 1200, 100:980] = 200
        self.assertFalse(helper.same_list(a, popup))

    def test_the_select_button_is_tapped_at_its_label(self):
        import helper
        src = (HERE / 'helper.py').read_text(encoding='utf-8')
        self.assertIn("select_tap=(int(button[0]), int(button[1])) if button else None", src)
        self.assertNotIn("int(button[1]) - 115", src)


if __name__ == '__main__':
    unittest.main()
