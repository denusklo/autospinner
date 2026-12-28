"""Issue #194: the Low findings of the review of work order 175 (boards with locked runes and with sticky ones). The boards and the fake phone are the ones of test_wo175_lock.py and test_wo175_sticky.py."""
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import numpy as np

import scratch
import marks
import special_cells
import test_wo175_light as light
import test_wo175_lock as lock
import test_wo175_sticky as sticky
import turn

setUpModule, tearDownModule = scratch.module_fixtures()
HERE = Path(__file__).resolve().parent
frame, put, tile = light.frame, light.put, light.tile


class Outline(unittest.TestCase):
    """L1. A mark that only adds light is not seen on a locked rune. The node reader knows the gold outline of a shape."""
    PLAN = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(lock.names(lock.WOOD6_BOARD)[6 * y:6 * y + 6]) for y in range(5)) + '\n[TOS] AVOID_CLEAR_RESULT=Wood:0 locked_cleared=0 ok\n'

    def gate(self, said, board='wood6'):
        """The reason of the gate for BOARD when the node reader SAID this about it, or None."""
        live = frame(board)
        gate = special_cells.PreTouch(None, route=[(0, 0), (1, 0)], plan_text=self.PLAN)
        special_cells.remember_badges(live, said)
        try:
            gate.known_marks(live, [])
        except special_cells.Refused as e:
            return str(e)
        return None

    def test_a_sure_outline_on_a_board_with_locked_runes_stops(self):
        self.assertIn('locked runes and the gold outline of a shape', self.gate('[TOS] ABORT=puzzle_outline cells=1,2,3,7'))

    def test_no_other_answer_of_the_reader_does(self):
        """32 of 74 recorded pictures with locked runes read as `_uncertain`: the glow of many runes. None reads as the sure one."""
        for said in ('[TOS] ABORT=puzzle_outline_uncertain cells=1,2,3,7', '[TOS] ORDINARY_CELLS=30', '[TOS] ABORT=unknown-or-special '):
            self.assertNotIn('outline', self.gate(said) or '', said)
        self.assertNotIn('locked runes', self.gate('[TOS] ABORT=puzzle_outline cells=1,2,3,7', board='water') or '')


class Lost(unittest.TestCase):
    """L3. Lines that no test noticed when they were lost (the fifth one: test_wo175_sticky.Send.test_the_fast_loop_does_the_same)."""
    def test_the_bottom_row_beside_a_locked_rune(self):
        live = frame('wood6-live')
        corner = live[620 + 360 + 5:620 + 360 + 25, 90 * 2 + 78:90 * 3]   # 240 pixels of the cell 2,4, beside the locked rune 3,4; the rune itself has no pixel there
        corner[:] = np.minimum(255, corner.astype(int) + 100)
        said = lock.check(frame('wood6'), live)
        self.assertRegex(said or '', r'the cell 2,4 beside a locked rune changed too much: \d+ pixels')
        self.assertIsNone(lock.check(frame('wood6'), frame('wood6-live')))

    def test_a_board_with_another_mark_or_an_outline_keeps_the_exact_comparison(self):
        """spin_one.py is the only caller: the grid, an outline that the team ignores, a shocked, sticky, frozen or glass rune each take the new comparison away."""
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'glow_board\.only\(.*', source), ["glow_board.only(route_marked['marked'], animated, frozen, shielded)   # work order 175: a board with locked runes and nothing else special"])
        self.assertIn("    locked = None if grid or outline else glow_board.only(route_marked['marked'], animated, frozen, shielded)", source)
        self.assertIn('    animated = tuple(shocked) + tuple(sorted(sticky', source)

    def test_spin_sh_names_the_locked_runes_to_the_cell_check(self):
        """Without the names the glow of the locked runes reads as a line or a crack on the plain runes beside them."""
        seen, ordinary = [], turn.ordinary

        def watched(*args, **kw):
            seen.append(sorted(kw.get('locked') or ()))
            return ordinary(*args, **kw)
        with patch.object(turn, 'ordinary', watched):
            touches, said, _ = lock.Send().spin(frame('wood6-live'))
        self.assertTrue(touches, said)
        self.assertEqual(seen[0], sorted(lock.WOOD6))


class OneOrTwo(unittest.TestCase):
    """L4. `--sticky` typed, and one or two locked runes on the board (marks.find_locked wants three)."""
    def test_one_locked_rune_stops(self):
        sticky_board = frame('water')
        self.assertTrue(sticky.answered(turn.sticky_marks, sticky_board, True)[0])
        for cell, picture in (((1, 1), tile(frame('wood6'), (3, 3))), ((0, 2), tile(frame('seven'), min(lock.SEVEN)))):
            board = put(sticky_board.copy(), cell, picture)
            self.assertEqual(marks.find_locked(board), {})
            with self.assertRaisesRegex(turn.Stop, f'sticky_looks_locked:{cell[0]},{cell[1]}: '):
                sticky.answered(turn.sticky_marks, board, True)


if __name__ == '__main__':
    unittest.main()
