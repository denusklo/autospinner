"""Issue #12: the lightning of a shocked rune (電擊) over the plain runes beside it. The board is a recorded one (pot-1217/w2g3_1.png): 3,1 Wood and 0,2 Light are shocked, and the lightning of 3,1 lies over 2,1."""
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import turn

HERE = Path(__file__).resolve().parent
BOARD = cv2.imread(str(HERE / 'fixtures' / 'issue12' / 'lightning.png'))
LABELS = [turn.NAMES[letter] for letter in 'wlwdhg lgdghg ldlgdh gglhhd gfgwwd'.replace(' ', '')]
SHOCKED = {(3, 1): 'Wood', (0, 2): 'Light'}


def check(board, shocked=SHOCKED, spill=True):
    """The stop of the cell check, or None."""
    try:
        turn.ordinary(board, LABELS, turn.atlas(), shocked, spill=turn.spill_of(None, shocked if spill else ()))
    except turn.Stop as e:
        return str(e)
    return None


def patched(cell, rows, columns, colour):
    """The board with a patch of COLOUR (B, G, R) on CELL."""
    out, (x, y) = BOARD.copy(), cell
    out[90 * y + rows[0]:90 * y + rows[1], 90 * x + columns[0]:90 * x + columns[1]] = colour
    return out


class Lightning(unittest.TestCase):
    def test_the_recorded_board_passes(self):
        self.assertRegex(check(BOARD, spill=False), 'unknown_or_special_cell:(3,0|2,1)')   # as before (3,0: the look for a line along an edge)
        self.assertIsNone(check(BOARD))

    def test_what_is_no_lightning_stops(self):
        """Each of these patches is as large as a mark (100 pixels and more) and lies on the plain Dark rune 2,1 beside the shocked one, on the Wood rune 1,1 or on the Heart 4,1."""
        self.assertIsNone(check(patched((4, 1), (30, 45), (2, 12), (255, 230, 220))), 'blue and white light at the edge of the shocked rune')
        for what, board in (('a dark patch on the rune there', patched((4, 1), (30, 45), (14, 26), (20, 10, 20))), ('a dark patch on a yellow rune', patched((0, 1), (62, 74), (40, 52), (20, 10, 20))), ('a red one', patched((4, 1), (30, 45), (2, 12), (20, 20, 250))),
                            ('a green one', patched((4, 1), (30, 45), (2, 12), (40, 250, 40))), ('a yellow one', patched((2, 1), (30, 45), (76, 88), (40, 230, 250))),
                            ('white light farther than the lightning reaches', patched((2, 1), (30, 45), (40, 52), (255, 255, 255))),
                            ('white light on a rune that is beside no shocked one', patched((1, 0), (30, 45), (76, 88), (255, 255, 255)))):
            with self.subTest(what):
                self.assertIn('unknown_or_special_cell', check(board) or 'None')

    def test_another_rune_stops(self):
        for cell in ((2, 1), (4, 1), (3, 0)):
            board = BOARD.copy()
            x, y = cell
            board[90 * y:90 * y + 90, 90 * x:90 * x + 90] = BOARD[90 * 4:, 90:180]   # the Fire rune of the board
            with self.subTest(cell):
                self.assertIn(f'unknown_or_special_cell:{x},{y}', check(board) or 'None')

    def test_a_faint_mark_in_the_middle_stops(self):
        """Issue #206, L1: a mark that is only a little darker than the rune. Beside a shocked rune nobody asked for it any more, also on a rune without lightning. Light there is lightning and no mark."""
        def shaded(cell, levels, rows=slice(36, 52), columns=slice(38, 54)):
            out, (x, y) = BOARD.copy(), cell
            part = out[90 * y:90 * y + 90, 90 * x:90 * x + 90][rows, columns]
            part[:] = np.clip(part.astype(int) + levels, 0, 255)
            return out
        words = ': a mark or a crack in the middle of the rune'
        self.assertIn('unknown_or_special_cell:4,1' + words, check(shaded((4, 1), -45)) or 'None')   # beside 3,1
        self.assertIn('unknown_or_special_cell:1,3' + words, check(shaded((1, 3), -45, slice(24, 66), slice(43, 46))) or 'None')   # beside 0,2, a thin crack
        self.assertIsNone(check(shaded((4, 1), 30)))

    def test_too_much_light_is_no_lightning(self):
        with patch.object(turn, 'SHOCK_MAX', 100):
            self.assertRegex(check(BOARD), 'unknown_or_special_cell:(3,0|2,1)')
        mask, rune = turn.spill_masks({(3, 1): 'shock'})[4, 1], next(picture for name, picture in turn.atlas() if name == 'Dark')
        for rows, left_out in ((40, True), (60, False)):   # at most 1,200 strong pixels, and more than 1,250
            lit = rune.copy()
            lit[20:20 + rows, :30] = 255
            self.assertEqual(bool(mask(lit, rune).any()), left_out, rows)

    def test_go_and_end_keep_their_own_light(self):
        self.assertEqual(turn.spill_of(dict(route=((0, 0), (5, 4))), [(3, 1)]), {(3, 1): 'shock', (0, 0): 'go', (5, 4): 'end'})
        self.assertEqual(turn.spill_of(None), {})
        self.assertEqual(turn.spill_of(dict(route=((0, 0), (5, 4)))), {(0, 0): 'go', (5, 4): 'end'})

    def test_both_calls_of_the_fast_loop_name_the_shocked_runes(self):
        source = (HERE / 'turn.py').read_text(encoding='utf-8')
        self.assertEqual(source.count('spill=spill_of(marked, animated.shocked if animated is not None else ())'), 1)
        self.assertEqual(source.count('spill=spill_of(marked, animated.shocked),'), 1)
        self.assertEqual(source.count('spill=spill_of('), 2)


if __name__ == '__main__':
    unittest.main()
