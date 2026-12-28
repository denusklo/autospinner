"""Issue #12: the lightning of a shocked rune (電擊) over the plain runes beside it. The board is a recorded one (pot-1217/w2g3_1.png): 3,1 Wood and 0,2 Light are shocked, and the lightning of 3,1 lies over 2,1.
The last class has a whole recorded series of another board (op-20261228/9g/k). It skips without the recordings."""
import contextlib
import io
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scratch
import drag
import fake_device
import plan_replay
import spin_one
import test_weathered as weathered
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


RECORDED = Path(os.environ.get('TOS_SHOTS') or turn.PHONE / 'screenshots') / 'op-20261228/9g/k'
SERIES = [RECORDED / f'w{n}.raw' for n in range(1, 7)]


@unittest.skipUnless(all(file.is_file() for file in (*SERIES, RECORDED / 'ws.ref.raw')), 'the recorded series op-20261228/9g/k is not on this machine (TOS_SHOTS)')
class Series(unittest.TestCase):
    """電擊之木 on the free stage, 2026-12-28: six captures of one still board, about 1.5 s apart. Its two Wood runes are shocked, and lightning lies over the plain runes beside them. That day `spin.sh --shocked-series`
    named both runes and their colour, and then the cell check stopped at the Water rune 1,1. Here the same captures go through both tools up to the end of the route on the fake phone. No live move has proven it."""
    ROWS = 'dllwff gwddhh lwdhhf hhgwfh wwldlf'   # read by eye that day
    SHOCKED = {(0, 1), (2, 3)}

    def sent(self, tool, planning, live, spill_of=turn.spill_of):
        """(the cells that the finger entered, what the tool said, the plan log) of a move that is planned on the capture PLANNING; LIVE (its name, or its bytes) is the capture before the touch."""
        run, said, stop = Path(tempfile.mkdtemp()), io.StringIO(), ''
        phone = fake_device.FakeDevice([fake_device.Scene('x', pre=[RECORDED / planning], gate=live if isinstance(live, bytes) else RECORDED / live, post=None)], advance_on_drag=False, clock=fake_device.FakeClock(wall=time.time()))
        files = [Path(shutil.copy(file, run)) for file in SERIES]
        for n, file in enumerate(files):
            os.utime(file, (phone.clock.time() - 9 + n,) * 2)   # taken just before this move

        def loop():
            cv2.imwrite(str(run / 'ref.png'), drag.raw_frame((RECORDED / planning).read_bytes()))
            hud = dict(hp=[120, 200], enemy_cd=[2], cd_complete=True, warnings=[], buttons=[], dialog=[], transition=False, result=False)   # (the words on the screen are read by OCR: other tests)
            with patch.object(turn, 'scan', lambda *a: dict(hud)), patch.object(turn.screen, 'engine', lambda: None), patch.object(turn, 'shadow', lambda image: None):
                turn.main([str(run), '--wave-ref', str(run / 'ref.png'), '--shocked-series', ','.join(map(str, files)), '--max-turns', '1', '--solver-seconds', '120'])
        with patch.object(turn, 'spill_of', spill_of), phone.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), contextlib.suppress(fake_device.RecordingEnded):
            try:
                if tool == 'turn':
                    loop()
                else:
                    spin_one.run(run, 'x', ['--shocked-series=' + ','.join(map(str, files)), '--search-ms=0', '--search-states=60000'])
            except (turn.Stop, SystemExit) as e:
                stop = str(e)
        logs = [file.read_text(encoding='utf-8-sig') for file in (run / 'x.log', *run.glob('turn-loop-*/*.log')) if file.is_file()]
        return [cell for d in phone.drags for cell in d.cells()], said.getvalue() + stop, next((text for text in logs if '[TOS] PATH=' in text), '')

    def test_both_tools_play_the_board_and_touch_no_shocked_rune(self):
        for tool, planning, live in (('spin_one', 'ws.ref.raw', 'w6.raw'), ('spin_one', 'w1.raw', 'w4.raw'), ('turn', 'w2.raw', 'w5.raw')):
            with self.subTest(tool, planning=planning):
                cells, said, text = self.sent(tool, planning, live)
                self.assertEqual(re.findall(r'SHOCK_COLOUR (\d,\d) (\w+)', said), [('0,1', 'Wood'), ('2,3', 'Wood')])
                self.assertTrue(cells, said[-800:])   # the finger went down
                board, route, _, _ = plan_replay.played(text)
                self.assertEqual(''.join(board[x, y] for y in range(5) for x in range(6)), self.ROWS.replace(' ', ''))
                self.assertEqual(cells, route)
                self.assertFalse(set(cells) & self.SHOCKED)   # a touch on one of them ends the move

    def test_a_rune_that_cracks_after_the_plan_stops_the_touch(self):
        """Review of the join, B-M1. The series and the planning picture stay as they were recorded. On the last capture alone each rune that stands beside no shocked one has a small spot, and it is weathered: the
        comparison of the captures allows that, and a touch would end the move. The control has the spots alone."""
        far = [(x, y) for y in range(5) for x in range(6) if all(max(abs(x - a), abs(y - b)) > 1 for a, b in self.SHOCKED)]
        letters = self.ROWS.replace(' ', '')
        for tool, planning, live, cracks in (('spin_one', 'ws.ref.raw', 'w6.raw', False), ('spin_one', 'ws.ref.raw', 'w6.raw', True), ('turn', 'w2.raw', 'w5.raw', True)):
            picture = drag.raw_frame((RECORDED / live).read_bytes()).copy()
            for x, y in far:
                part = picture[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90]
                part[:] = weathered.spotted(weathered.look('weathered', letters[6 * y + x]) if cracks else part)
            with self.subTest(tool, cracks=cracks):
                cells, said, _ = self.sent(tool, planning, cv2.cvtColor(picture, cv2.COLOR_BGR2RGB).tobytes())
                self.assertEqual((bool(cells), 'The route enters weathered rune(s)' in said), (not cracks, cracks), said[-600:])

    def test_without_the_names_of_the_shocked_runes_it_is_the_stop_of_that_day(self):
        real = turn.spill_of
        cells, said, _ = self.sent('spin_one', 'ws.ref.raw', 'w6.raw', lambda marked, shocked=(): real(marked))
        self.assertEqual(cells, [])
        self.assertIn('unknown_or_special_cell:1,1', said)


if __name__ == '__main__':
    unittest.main()
