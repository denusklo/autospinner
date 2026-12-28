"""Issue #12: the lightning of a shocked rune (電擊) over the plain runes beside it. The board is a recorded one (pot-1217/w2g3_1.png): 3,1 Wood and 0,2 Light are shocked, and the lightning of 3,1 lies over 2,1."""
import contextlib
import io
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scratch
import fake_device
import spin_one
import turn

setUpModule, tearDownModule = scratch.module_fixtures()
HERE = Path(__file__).resolve().parent
BOARD = cv2.imread(str(HERE / 'fixtures' / 'issue12' / 'lightning.png'))
LABELS = [turn.NAMES[letter] for letter in 'wlwdhg lgdghg ldlgdh gglhhd gfgwwd'.replace(' ', '')]
SHOCKED = {(3, 1): 'Wood', (0, 2): 'Light'}


def check(board, shocked=SHOCKED, spill=True, go=()):
    """The stop of the cell check, or None. GO: cells that are said to have a GO tag."""
    try:
        turn.ordinary(board, LABELS, turn.atlas(), {**shocked, **dict.fromkeys(go, 'go')}, spill={**turn.spill_of(None, shocked if spill else ()), **dict.fromkeys(go, 'go')})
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
        self.assertIn('unknown_or_special_cell:4,1' + words, check(shaded((4, 1), -45), go=[(5, 2)]) or 'None')   # also when a GO tag stands on the other side: its light makes nothing darker either
        self.assertIsNone(check(shaded((4, 1), 30)))

    def test_another_rune_stops(self):
        for cell in ((2, 1), (4, 1), (3, 0)):
            board = BOARD.copy()
            x, y = cell
            board[90 * y:90 * y + 90, 90 * x:90 * x + 90] = BOARD[90 * 4:, 90:180]   # the Fire rune of the board
            with self.subTest(cell):
                self.assertIn(f'unknown_or_special_cell:{x},{y}', check(board) or 'None')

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


class SpinOne(unittest.TestCase):
    """The same board through spin_one.py (spin.sh and the app), as a dry run on the fake phone. Which runes are shocked is given: a series of captures proves it (test_wo101*.py), and here is one picture."""
    def planned(self, spill_of=turn.spill_of):
        """(the cells of the route, None) or (None, the stop)."""
        frame, folder = np.zeros((1170, 540, 3), np.uint8), Path(tempfile.mkdtemp())
        frame[620:1070] = BOARD
        raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
        named = lambda options, *a: ([*options, '--stop-cell=3,1+0,2', '--no-end-cell=3,1+0,2'], dict(SHOCKED), list(SHOCKED), [])   # noqa: E731
        phone, quiet = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw], gate=raw, post=None)], advance_on_drag=False), io.StringIO()
        with patch.object(turn, 'enhanced_marks', lambda *a: ({}, [])), patch.object(spin_one, 'shocked_with_series', named), patch.object(turn, 'spill_of', spill_of), phone.installed(), \
                fake_device.environment('FAKE0001'), contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            try:
                spin_one.run(folder, 'x', ['--dry', '--search-ms=0', '--search-states=20000'])
            except turn.Stop as stop:
                return None, str(stop)
        path = re.search(r'(?m)^\[TOS\] PATH=(.*)$', (folder / 'x.log').read_text(encoding='utf-8-sig'))
        return {tuple(map(int, cell.split(','))) for cell in path[1].split()}, None

    def test_it_names_the_shocked_runes_to_the_cell_check(self):
        path, stop = self.planned()
        self.assertIsNone(stop)
        self.assertFalse(path & set(SHOCKED))
        real = turn.spill_of
        self.assertRegex(self.planned(lambda marked, shocked=(): real(marked))[1], 'unknown_or_special_cell:(3,0|2,1)')   # without the shocked runes: a stop, as before


if __name__ == '__main__':
    unittest.main()
