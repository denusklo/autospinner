"""Work order 108 (issues #10, #9, #40): the comparison of two captures of a GO/END board (marked_board.py), used by the veto of spin.sh (spin_one) and of turn.py.

CORE (no recording): the BOARDS of real captures (phone/tools/fixtures/goend-108, cut by make_wo108_fixtures.py: 540x450, the runes only, no HUD, no name, no number) are pasted into a black
frame. Two pairs of the same send (planning capture, capture before the touch): `arena-c5w2` (arena 2026-12-14, butterfly badges, GO 2,2 Light, END 4,3 Fire) and `free-b28` (the free stage,
team 1-28, GO 0,0 and END 5,4 on enhanced Hearts, the two captures 0.25 s apart). The exact comparison of master refuses both (the burst and the sparks differ on every capture).
RECORDED (the recordings of the main folder, read only): see test_wo108_replay.py. NOT proven here: a live move on the phone.
"""
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'phone/tools'))
import marked_board
import marks
import replay93

FIX = ROOT / 'phone/tools/fixtures/goend-108'
POS = ROOT / 'phone/tools/fixtures/position-107'
# The plan board of the arena send c5w2 (colour names only).
C5W2 = ('Light Wood Wood Light Water Water', 'Dark Heart Water Dark Fire Water', 'Water Dark Light Heart Water Wood', 'Fire Water Light Fire Fire Water', 'Heart Wood Wood Light Heart Fire')
C5W2_LABELS = [name for row in C5W2 for name in row.split()]
ROUTE = {'arena-c5w2': ((2, 2), (4, 3)), 'free-b28': ((0, 0), (5, 4))}


def frame(name):
    image = cv2.imread(str(FIX / f'{name}.png'))
    assert image is not None and image.shape == (450, 540, 3), name
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = image
    return out


def pair(name):
    return frame(f'{name}-a'), frame(f'{name}-b'), ROUTE[name]


def exempt_of(planning, route):
    go, end = route
    found = {go: marked_board.colour_under(planning, 'go', go), end: marked_board.colour_under(planning, 'end', end)}
    return {cell: colour for cell, colour in found.items() if colour}


def run(name, mutate=None, labels=None, exempt=None, route=None):
    """marked_board.check on the pair NAME; MUTATE(live frame) edits a copy of the live capture."""
    a, b, wanted = pair(name)
    live = b.copy()
    if mutate:
        mutate(live)
    return marked_board.check(marks.board(a), live, route or wanted, exempt_of(a, wanted) if exempt is None else exempt, labels)


def cell_slice(x, y):
    return (slice(620 + 90 * y, 620 + 90 * y + 90), slice(90 * x, 90 * x + 90))


class Animation(unittest.TestCase):
    def test_the_two_captures_of_a_real_send_are_never_equal_and_the_comparison_passes(self):
        """The reason of the order: master's veto is np.array_equal of the two boards."""
        for name in ROUTE:
            with self.subTest(name):
                a, b, route = pair(name)
                self.assertFalse(np.array_equal(marks.board(a), marks.board(b)))
                self.assertGreater(int((marks.board(a) != marks.board(b)).any(2).sum()), 4000)   # thousands of pixels, not noise
                self.assertIsNone(marked_board.check(marks.board(a), b, route, exempt_of(a, route), C5W2_LABELS if name == 'arena-c5w2' else None))

    def test_every_changed_pixel_lies_inside_the_halo_of_the_two_marks(self):
        for name in ROUTE:
            with self.subTest(name):
                a, b, route = pair(name)
                changed = (marks.board(a) != marks.board(b)).any(2)
                self.assertTrue(changed.any())
                self.assertFalse((changed & ~marked_board.halo_mask(route)).any())

    def test_the_marks_are_found_on_both_captures(self):
        for name in ROUTE:
            a, b, (go, end) = pair(name)
            for f in (a, b):
                self.assertEqual((marks.find_go(f), marks.find_end(f)), (go, end), name)


class TheBoardChanged(unittest.TestCase):
    """The dangerous direction: a board that changed between the captures must fail."""
    def test_one_changed_pixel_outside_the_halo_refuses(self):
        def mutate(live):
            live[620 + 5, 5] = (live[620 + 5, 5].astype(int) + 1) % 256   # cell 0,0: 130 px from the nearest mark rectangle
        self.assertRegex(run('arena-c5w2', mutate), 'changed outside the GO and END marks: 1 pixels in the cells 0,0')

    def test_another_rune_in_a_far_cell_refuses(self):
        def mutate(live):
            live[cell_slice(0, 0)] = live[cell_slice(1, 4)]
        self.assertRegex(run('arena-c5w2', mutate), 'outside the GO and END marks')

    def test_another_rune_in_a_neighbour_of_a_mark_refuses(self):
        """The cells next to GO and END are inside the halo (the burst and the sparks reach into them): a swapped rune is caught by the changed pixels or the hue vote."""
        a, b, route = pair('arena-c5w2')
        go, end = route
        neighbours = [(x, y) for y in range(5) for x in range(6) if (x, y) not in route and marked_board.halo_mask(route)[90 * y:90 * y + 90, 90 * x:90 * x + 90].any()]
        self.assertGreaterEqual(len(neighbours), 8)
        wrong = 0
        for cell in neighbours:
            for source in ((0, 0), (1, 4), (4, 0), (0, 2)):
                if C5W2_LABELS[source[1] * 6 + source[0]] == C5W2_LABELS[cell[1] * 6 + cell[0]]:
                    continue
                with self.subTest(cell=cell, source=source):
                    result = run('arena-c5w2', lambda live: live.__setitem__(cell_slice(*cell), live[cell_slice(*source)]), labels=C5W2_LABELS)
                    self.assertIsNotNone(result)
                    wrong += 1
        self.assertGreater(wrong, 30)

    def test_a_cell_of_the_far_side_of_a_neighbour_is_still_compared_exactly(self):
        """A neighbour of END is only half inside the halo: a hue shift of the whole rune changes the pixels of the far side too, and the exact test refuses it first."""
        def mutate(live):
            patch = live[cell_slice(3, 3)]
            hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
            hsv[..., 0] = (hsv[..., 0].astype(int) + 100) % 180
            live[cell_slice(3, 3)] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        self.assertRegex(run('arena-c5w2', mutate, labels=C5W2_LABELS), r'outside the GO and END marks: \d+ pixels in the cells 3,3')

    def test_the_hue_vote_of_a_neighbour_is_the_second_line_when_the_halo_and_the_pixel_count_do_not_see_it(self):
        """With a halo that covers the whole cell and no limit on the changed pixels, only the hue vote against the plan letter is left: it names the cell."""
        from unittest import mock

        def mutate(live):
            patch = live[cell_slice(3, 3)]
            hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
            hsv[..., 0] = (hsv[..., 0].astype(int) + 100) % 180
            live[cell_slice(3, 3)] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        with mock.patch.object(marked_board, 'HALO', 200), mock.patch.object(marked_board, 'NEIGHBOUR_HOT_MAX', 10 ** 6):
            self.assertRegex(run('arena-c5w2', mutate, labels=C5W2_LABELS), r'the cell 3,3 next to a mark reads \w+ on the live capture but the plan has Fire')
        with mock.patch.object(marked_board, 'HALO', 200), mock.patch.object(marked_board, 'NEIGHBOUR_HOT_MAX', 10 ** 6):
            self.assertIsNone(run('arena-c5w2', None, labels=C5W2_LABELS))   # the same limits pass the real pair

    def test_a_neighbour_that_changed_in_too_many_pixels_is_the_third_line(self):
        from unittest import mock

        def mutate(live):
            live[cell_slice(3, 3)] = live[cell_slice(1, 4)]   # a Wood rune in the Fire cell
        with mock.patch.object(marked_board, 'HALO', 200):
            self.assertRegex(run('arena-c5w2', mutate), r'the cell 3,3 next to a mark changed in \d+ pixels \(limit 1200\): another rune')

    def test_the_colour_under_go_changed_between_the_captures_refuses(self):
        def mutate(live):
            patch = live[cell_slice(2, 2)]
            hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
            keep = hsv[..., 1] >= 60   # the white plate keeps its colour: the tag is still the tag
            hsv[..., 0] = np.where(keep, (hsv[..., 0].astype(int) + 75) % 180, hsv[..., 0])
            live[cell_slice(2, 2)] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        self.assertRegex(run('arena-c5w2', mutate), r'colour under the GO mark at \(2, 2\) reads \w+ on the live capture but Light on the planning capture')

    def test_the_colour_under_end_that_the_planning_capture_did_not_read_as_now_refuses(self):
        a, b, route = pair('arena-c5w2')
        self.assertRegex(marked_board.check(marks.board(a), b, route, {route[1]: 'Water'}), r'colour under the END mark at \(4, 3\) reads Fire on the live capture but Water')

    def test_a_size_change_refuses(self):
        a, b, route = pair('arena-c5w2')
        self.assertRegex(marked_board.check(marks.board(a)[:, :-6], b, route, {}), 'differ in size')


class TheMarksAreRead(unittest.TestCase):
    """A mark misread, a mark taken for another, a route that does not run from GO to END."""
    def test_a_route_that_runs_from_end_to_go_refuses(self):
        a, b, (go, end) = pair('arena-c5w2')
        self.assertRegex(run('arena-c5w2', route=(end, go)), r'GO tag is at \(2, 2\) but the plan starts at \(4, 3\)')

    def test_a_route_that_ends_next_to_end_refuses(self):
        self.assertRegex(run('arena-c5w2', route=((2, 2), (4, 4))), r'END mark is at \(4, 3\) but the plan ends at \(4, 4\)')

    def test_a_live_capture_without_the_end_sparks_refuses_and_says_capture_again(self):
        def mutate(live):
            patch = live[620 + 90 * 3 - 40:620 + 90 * 3 + 130, 90 * 4 - 40:90 * 4 + 130]
            hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
            patch[((hsv[..., 0] <= 8) | (hsv[..., 0] >= 170)) & (hsv[..., 1] >= 110)] = (20, 20, 20)
        self.assertRegex(run('arena-c5w2', mutate, exempt={}), r'END mark is not on the live capture \(the sparks animate: capture again\)')

    def test_a_live_capture_without_the_go_tag_refuses(self):
        def mutate(live):
            live[cell_slice(2, 2)] = live[cell_slice(0, 0)]
        self.assertRegex(run('arena-c5w2', mutate, exempt={}), 'GO tag is not on the live capture')

    def test_the_bracket_of_a_position_board_is_no_go_and_no_end(self):
        """Another mark (position brackets, order 107) pasted onto the board: GO and END stay where they are, and the changed cell refuses by itself."""
        bracket = cv2.imread(str(POS / 'w1-water-bright.png'))
        a, b, route = pair('arena-c5w2')
        for cell in ((0, 0), (5, 0), (1, 2)):
            with self.subTest(cell):
                live = b.copy()
                live[cell_slice(*cell)] = bracket
                self.assertEqual((marks.find_go(live), marks.find_end(live)), route)
                self.assertIsNotNone(marked_board.check(marks.board(a), live, route, exempt_of(a, route), C5W2_LABELS))

    def test_go_end_only_keeps_the_exact_comparison_for_every_other_mark(self):
        route = ((2, 2), (4, 3))
        base = dict(route=route, exempt={(2, 2): 'Light', (4, 3): 'Fire'}, locked=[], blocked=[], plain={}, soft={})
        self.assertEqual(marked_board.go_end_only(base), route)
        self.assertIsNone(marked_board.go_end_only(None))
        self.assertIsNone(marked_board.go_end_only({**base, 'route': None}))
        self.assertIsNone(marked_board.go_end_only(base, shocked=[(1, 1)]))
        self.assertIsNone(marked_board.go_end_only({**base, 'exempt': {**base['exempt'], (0, 0): 'Water'}}))   # a no-entry sign or a skull on the board
        self.assertIsNone(marked_board.go_end_only({**base, 'locked': [(0, 0)]}))
        self.assertIsNone(marked_board.go_end_only({**base, 'blocked': ['Water']}))
        self.assertIsNone(marked_board.go_end_only({**base, 'plain': {(0, 0): 'Water'}}))
        self.assertIsNone(marked_board.go_end_only({**base, 'soft': {(0, 0): 'position'}}))


class TheToolsUseIt(unittest.TestCase):
    def test_both_vetoes_call_the_comparison_for_a_go_end_board_and_keep_the_exact_one_otherwise(self):
        spin = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        turn_text = (HERE / 'turn.py').read_text(encoding='utf-8')
        self.assertIn('marked_board.go_end_only(route_marked[\'marked\'], animated)', spin)   # work order 127: the shocked AND the sticky cells of the move (a board with one of them keeps the tolerant compare without them, never the GO/END comparison)
        self.assertIn('marked_board.check(before, live, go_end, route_marked[\'exempt\'], labels)', spin)
        self.assertIn('elif not np.array_equal(before, drag.board(live)):', spin)
        self.assertIn('marked_board.go_end_only(marked, animated.cells)', turn_text)
        self.assertIn('marked_board.check(board, live, go_end, marked[\'exempt\'], labels)', turn_text)
        self.assertIn("elif not np.array_equal(board, drag.board(live)):", turn_text)


class SpinSh(unittest.TestCase):
    """spin.sh does not read the icon of the wave: with the defender 起結有序 named by the operator and no GO tag on the board it must stop, not plan an ordinary board."""
    def test_a_named_start_end_defender_and_no_go_tag_stops(self):
        import spin_one
        import turn
        a, b, route = pair('arena-c5w2')
        no_go = a.copy()
        no_go[cell_slice(2, 2)] = no_go[cell_slice(0, 0)]
        self.assertIsNone(marks.find_go(no_go))
        with self.assertRaisesRegex(turn.Stop, 'start_end_marks_not_seen'):
            spin_one.start_end_marks(no_go, [], None, start_end_named=True)
        self.assertEqual(spin_one.start_end_marks(no_go, ['--x'], None), dict(options=['--x'], exempt={}, marked=None))   # not named: as before

    def test_with_the_go_tag_the_flags_and_the_colours_under_the_marks_come_from_the_board(self):
        import spin_one
        a, b, route = pair('arena-c5w2')
        got = spin_one.start_end_marks(a, [], None, start_end_named=True)
        self.assertIn('--start=2,2', got['options'])
        self.assertIn('--end=4,3', got['options'])
        self.assertEqual(got['exempt'], {(2, 2): 'Light', (4, 3): 'Fire'})
        self.assertEqual(marked_board.go_end_only(got['marked']), route)


if __name__ == '__main__':
    unittest.main()
