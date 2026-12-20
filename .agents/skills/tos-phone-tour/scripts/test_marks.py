"""Work order 42 addendum: GO tag, END mark and Pandora skull are known states (no per-turn user answer) only when
the plan starts on GO and ends on END. Fixtures: board crops of two 始終盾 frames (arena-t1 W5, 贖罪的苦行 W4).
The Node cell reader runs for real. No device access."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import special_cells
import enhanced
from special_cells import Refused

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

W5 = dict(go=(5, 4), end=(3, 2), skulls={(0, 0), (5, 0)}, go_colour='Heart', end_colour='Fire', flagged=[(5, 4, 'Water^')])
W4 = dict(go=(5, 3), end=(1, 3), skulls={(5, 1)}, go_colour='Wood', end_colour='Light', flagged=[(5, 1, 'Dark+'), (5, 3, 'Wood+')])


def frame(name):
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = cv2.imread(str(HERE/f'fixtures/marks/{name}-board.png'))
    return out


def plan_text(f):
    """A plan log board built from the colours the detector sees (what a solver log would carry)."""
    found = marks.analyse(f)
    import badge_kind
    badges = special_cells.badges_of(f).accepted   # work order 85: a race badge hides the rune from the crude colour reader of marks.py; the badge reader gives the colour (what the solver log carries)
    rows = []
    for y in range(5):
        row = []
        for x in range(6):
            name = badge_kind.WORD[badges[(x, y)]] if (x, y) in badges else marks.base_colour(f, x, y, skull=(x, y) in found.skulls, tag=(x, y) == found.go)
            row.append(name)
        rows.append(f'[TOS] BOARD_ROW{y}=' + ','.join(row))
    return '\n'.join(rows) + '\n[TOS] PATH=0,0 1,0\n[TOS] DRY_RUN=1\n'


class Marks(unittest.TestCase):
    def check(self, name, want):
        f = frame(name)
        found = marks.analyse(f)
        self.assertEqual((found.go, found.end, found.skulls), (want['go'], want['end'], want['skulls']))
        self.assertEqual(marks.base_colour(f, *found.go, tag=True), want['go_colour'])
        self.assertEqual(marks.base_colour(f, *found.end), want['end_colour'])

    def test_go_end_and_skulls_are_recognised_with_their_base_colour(self):
        self.check('w5', W5)    # GO over Heart, END over Fire
        self.check('w4t', W4)   # GO over Wood, END over Light

    def test_a_board_without_marks_has_none(self):
        board = cv2.imread(str(HERE/'fixtures/arena-t1-board.png'))
        f = np.zeros((1170, 540, 3), np.uint8)
        f[620:1070] = board
        found = marks.analyse(f)
        self.assertEqual((found.go, found.end), (None, None))

    def test_go_is_found_in_a_second_frame_of_the_same_stage(self):
        # drag-gate frame of the same W4 (a raw recorder frame): GO and END at the same cells
        import drag
        raw = HERE.parents[3]/'phone/screenshots/onward-20261206-015529/drag-gate-1796494305251699800.raw'
        if not raw.exists():
            self.skipTest('saved frame not present')
        found = marks.analyse(drag.raw_frame(raw.read_bytes()))
        self.assertEqual((found.go, found.end), (W4['go'], W4['end']))

    def test_a_removed_go_tag_is_not_found(self):
        f = frame('w5')
        x, y = W5['go']
        cell = f[620 + 90*y:710 + 90*y, 90*x:90*x + 90]
        cell[25:75, 10:85] = cell[0:50, 10:85]    # paint over the tag with another part of the board
        self.assertIsNone(marks.find_go(f))


class KnownMarks(unittest.TestCase):
    def pretouch(self, name, route, text=None, flagged=None):
        want = W5 if name == 'w5' else W4
        f = frame(name)
        reference = Path(tempfile.mkdtemp())/'ref.png'
        cv2.imwrite(str(reference), f)
        pre = special_cells.PreTouch(reference, review=Path(tempfile.mkdtemp())/'review', route=route,
                                     plan_text=plan_text(f) if text is None else text)
        return pre, f, want

    def test_real_reader_flags_the_go_cell_and_the_plan_may_use_it(self):
        for name, want in (('w5', W5), ('w4t', W4)):
            route = [want['go'], (0, 3), want['end']]
            pre, f, _ = self.pretouch(name, route)
            # work order 85 round 3: the reader keeps flagging the GO tag and the skull on a badge rune (the second layer of phone/badge-overlays.js), as before the kind
            self.assertEqual(special_cells.inspect(f), want['flagged'] if name == 'w5' else
                             [(x, y, label) for x, y, label in want['flagged']])
            pre.preflight(); pre.veto(f)       # no user answer exists: the marks need none

    def test_wrong_start_or_end_is_refused(self):
        route_ok = [W5['go'], (4, 3), W5['end']]
        for route in ([(0, 0), (4, 3), W5['end']], [W5['go'], (4, 3), (0, 0)], [W5['end'], W5['go']]):
            pre, f, _ = self.pretouch('w5', route)
            with self.assertRaisesRegex(Refused, 'the GO mark is at'):
                pre.preflight()
        pre, f, _ = self.pretouch('w5', route_ok)
        pre.preflight()
        # the fresh pre-touch frame is checked too
        pre, f, _ = self.pretouch('w5', [(0, 0), W5['end']])
        with self.assertRaises(Refused):
            pre.veto(f)

    def test_go_without_a_route_is_refused(self):
        pre, f, _ = self.pretouch('w5', None)
        with self.assertRaisesRegex(Refused, 'no plan route'):
            pre.preflight()

    def test_plan_letter_that_disagrees_with_the_colour_under_the_mark_is_refused(self):
        f = frame('w5')
        good = plan_text(f)
        gx, gy = W5['go']
        lines = good.splitlines()
        cells = lines[gy].split('=')[1].split(',')
        cells[gx] = 'Water'
        lines[gy] = f'[TOS] BOARD_ROW{gy}=' + ','.join(cells)
        pre, _, _ = self.pretouch('w5', [W5['go'], W5['end']], text='\n'.join(lines))
        with self.assertRaisesRegex(Refused, 'rune under the mark is Heart'):
            pre.preflight()

    def test_skull_cell_needs_its_colour_to_match_the_plan(self):
        f = frame('w4t')
        lines = plan_text(f).splitlines()
        cells = lines[1].split('=')[1].split(',')
        cells[5] = 'Water'                                  # (5,1) really is Dark under the skull
        lines[1] = '[TOS] BOARD_ROW1=' + ','.join(cells)
        pre, _, _ = self.pretouch('w4t', [W4['go'], W4['end']], text='\n'.join(lines))
        with self.assertRaisesRegex(Refused, 'rune under the mark is Dark'):
            pre.preflight()

    def test_anything_else_unknown_still_needs_an_answer(self):
        # w4t with the END mark hidden: GO without END is refused; and an unknown cell besides the marks stays unknown
        f = frame('w4t')
        ex, ey = W4['end']
        f[620 + 90*ey - 12:620 + 90*ey + 102, 90*ex - 12:90*ex + 102] = f[620:620 + 114, 360:474]  # paint over END spikes
        reference = Path(tempfile.mkdtemp())/'ref.png'
        cv2.imwrite(str(reference), f)
        pre = special_cells.PreTouch(reference, review=Path(tempfile.mkdtemp())/'review', route=[W4['go'], W4['end']])
        with self.assertRaises(Refused):
            pre.preflight()

    def test_the_shocked_s3_frame_is_not_a_known_mark(self):
        board = cv2.imread(str(HERE/'fixtures/s3-special-water.png'))
        reference = Path(tempfile.mkdtemp())/'ref.png'
        cv2.imwrite(str(reference), board)
        pre = special_cells.PreTouch(reference, review=Path(tempfile.mkdtemp())/'review', route=[(0, 0), (1, 0)])
        # The cell is an enhanced Heart that one frame reads as Water^; work order 48 accepts it with the cell model.
        # This test is about marks, so the enhanced rule is off (test_enhanced_runes.py covers it).
        with patch.object(enhanced, 'resolve', return_value={}), self.assertRaisesRegex(Refused, 'without a user answer'):
            pre.preflight()


if __name__ == '__main__':
    unittest.main()
