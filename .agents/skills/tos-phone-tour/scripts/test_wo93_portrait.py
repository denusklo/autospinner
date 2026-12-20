"""Work order 93, item 3: start a drag on a portrait (起動浮標; drag.py --start-portrait N, autospin.js --touch-route --start-portrait N --portrait-colour L).

Replay-proven on the recorded frames of the main folder (read only; skipped when they are not there):
  gods-night/b  m392, cd392 (buoy on slot 4), m393, cd393, m394, cd394, m396, cd396 (buoy on slot 6), the sends of 2026-12-16 that landed under the commander's wrapper
  relic9/G5/b   a391, a392, c2, c3, f2, sd1, w2b (buoy on slot 4 or 6)
What the game does with the rune that the character rune displaces is NOT proven: cr396.mp4 (60 s, 60 fps, 540x1170) shows, from the first touch frame (frame 6 of a 30 fps cut that starts
at 7.6 s), the board lit up, the card face of the member on the start cell and the water rune of that cell nowhere on the board; the face then travels with the finger and every rune it
passes moves into the cell it leaves (the normal swap). It shows no second rune and no rune thrown out, and it cannot tell whether the displaced rune is deleted or kept aside. So the
planner keeps the start cell and the cell where the held rune lands out of every first-batch group (START_PORTRAIT_RESULT).
NOT proven here: a move through the tool path on the phone with this option (m392 and m396 landed under the commander's wrapper with the same touch recipe).
"""
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
import drag
import marks
import replay93
import special_cells

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures(children=True)  # touch-mode.js (live tool) makes portrait93-* folders in the temp folder

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
G5 = SHOTS / 'relic9' / 'G5' / 'b' if SHOTS else None
HAVE = B is not None and (B / 'cd392.ref.raw').is_file() and G5 is not None and (G5 / 'a391.png').is_file()
REVIEW = replay93.REVIEW
BUOY_FRAMES = {B / 'm392.ref.png': 4, B / 'cd392.ref.raw': 4, B / 'm393.ref.png': 6, B / 'cd393.ref.raw': 6, B / 'm394.ref.png': 6, B / 'cd394.ref.raw': 6, B / 'm396.ref.png': 6, B / 'cd396.ref.raw': 6}
G5_FRAMES = {'a391': 4, 'a392': 6, 'c2': 6, 'c3': 6, 'f2': 4, 'sd1': 4, 'w2b': 4}


def small(frame):
    return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[0] == 2340 else frame


def plan_with(text, slot, colour='Water', ok=True, first='0,3 1,3 2,3'):
    return text.rstrip('\n') + f'\n[TOS] FIRST_WAVE_CLEARED={first}\n[TOS] START_PORTRAIT={slot} colour={colour} (the card type)\n[TOS] START_PORTRAIT_RESULT=the start cell and the end cell are in no first-batch group ' + ('ok' if ok else 'MISS') + '\n'


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class BuoyPicture(unittest.TestCase):
    def test_the_buoy_is_found_on_the_right_portrait_of_the_recorded_frames(self):
        for path, slot in BUOY_FRAMES.items():
            with self.subTest(path.name):
                frame = small(replay93.frame_of(path))
                self.assertEqual(marks.find_buoy(frame), slot)
                self.assertTrue(marks.buoy_dimmed(frame))
        for name, slot in G5_FRAMES.items():
            with self.subTest(name):
                frame = small(cv2.imread(str(G5 / f'{name}.png')))
                self.assertEqual(marks.find_buoy(frame), slot)
                self.assertTrue(marks.buoy_dimmed(frame))

    def test_no_buoy_and_no_dimmed_board_on_any_other_frame(self):
        """The 265 reference frames of gods-night/b and the frames of relic9 G5 (S7 and G8 have none): only the 15 frames above are buoy frames. One sweep, bounded."""
        wrong = []
        paths = sorted(B.glob('m[0-9]*.ref.png')) + sorted(B.glob('cd*.ref.raw')) + sorted(G5.glob('*.png')) + sorted((SHOTS / 'relic9' / 'S7').glob('w1_0*.png'))
        known = {p.name for p in BUOY_FRAMES} | {f'{n}.png' for n in G5_FRAMES}
        for path in paths:
            frame = replay93.frame_of(path) if path.suffix == '.raw' else cv2.imread(str(path))
            if frame is None:
                continue
            frame = small(frame)
            if frame.shape != (1170, 540, 3) or path.name in known:
                continue
            if marks.find_buoy(frame) is not None or (marks.buoy_dimmed(frame) and marks.find_buoy(frame) is not None):
                wrong.append(path.name)
        self.assertEqual(wrong, [])

    def test_the_dimmed_board_needs_every_cell_dim_and_none_dark(self):
        frame = small(replay93.frame_of(B / 'cd396.ref.raw')).copy()
        self.assertTrue(marks.buoy_dimmed(frame))
        bright = small(replay93.frame_of(B / 'm372.ref.png'))
        self.assertFalse(marks.buoy_dimmed(bright))
        black = frame.copy()
        black[620:1070] = 0
        self.assertFalse(marks.buoy_dimmed(black))   # a dark screen is no board
        self.assertIsNone(marks.find_buoy(bright))

    def test_two_buoy_marks_give_none(self):
        frame = small(replay93.frame_of(B / 'cd392.ref.raw')).copy()
        right = frame[440:600, 90*3:90*4].copy()
        frame[440:600, 90*5:90*6] = right   # the same rhombus on slot 6 as well
        self.assertIsNone(marks.find_buoy(frame))


class Recipe(unittest.TestCase):
    def test_the_option_and_the_lead_of_the_finger(self):
        self.assertEqual(drag.take_start_portrait_option(['a', '--start-portrait', '4', 'b']), (['a', 'b'], 4))
        self.assertEqual(drag.take_start_portrait_option(['a']), (['a'], None))
        for bad in (['--start-portrait'], ['--start-portrait', '0'], ['--start-portrait', '7'], ['--start-portrait', 'x'], ['--start-portrait', '4', '--start-portrait', '6']):
            with self.subTest(bad):
                with self.assertRaises(ValueError):
                    drag.take_start_portrait_option(bad)
        self.assertEqual(drag.portrait_lead(4), ((630, 1090), (630, 1125), (630, 1160), (630, 1195), (630, 1230)))   # the points of the sends m392 (slot 4)
        self.assertEqual(drag.portrait_lead(6)[0], (990, 1090))   # m396 (slot 6)
        path = [(3, 0), (3, 1), (3, 2)]
        plain = drag.checked_points(path, ())
        with_lead = drag.checked_points(path, (), lead=drag.portrait_lead(4))
        self.assertEqual(with_lead[:5] + plain, with_lead[:5] + with_lead[5:])
        self.assertEqual(with_lead[5:], plain)

    def test_the_plan_must_start_on_the_top_cell_of_the_column_and_say_so(self):
        text = '[TOS] PATH=3,0 3,1\n[TOS] DRY_RUN=1\n'
        drag.start_portrait_plan(plan_with(text, 4), 4, [(3, 0), (3, 1)])
        with self.assertRaises(drag.GuardRefusal) as caught:
            drag.start_portrait_plan(plan_with(text, 4), 4, [(2, 0), (3, 1)])
        self.assertIn('top cell', str(caught.exception))
        with self.assertRaises(drag.GuardRefusal) as caught:
            drag.start_portrait_plan(text, 4, [(3, 0), (3, 1)])
        self.assertIn('START_PORTRAIT=4', str(caught.exception))
        with self.assertRaises(drag.GuardRefusal):
            drag.start_portrait_plan(plan_with(text, 6), 4, [(3, 0), (3, 1)])   # the plan was made for another slot
        with self.assertRaises(drag.GuardRefusal) as caught:
            drag.start_portrait_plan(plan_with(text, 4, ok=False), 4, [(3, 0), (3, 1)])
        self.assertIn('START_PORTRAIT_RESULT', str(caught.exception))
        # review 93 round 1 (L): the gate looks at FIRST_WAVE_CLEARED itself, a RESULT line that says ok is not enough
        for first in ('3,0 3,1', '1,1 2,1'):
            with self.assertRaises(drag.GuardRefusal) as caught:
                drag.start_portrait_plan(plan_with(text, 4, first=first), 4, [(3, 0), (3, 1)] if first == '3,0 3,1' else [(3, 0), (2, 1)])
            self.assertIn('first batch', str(caught.exception))
        with self.assertRaises(drag.GuardRefusal):
            drag.start_portrait_plan(text + '[TOS] START_PORTRAIT=4 colour=Water' + chr(10) + '[TOS] START_PORTRAIT_RESULT=x ok' + chr(10), 4, [(3, 0), (3, 1)])   # no FIRST_WAVE_CLEARED line
        # drag.route() already refuses a *_RESULT line that does not end in ok
        with self.assertRaises(ValueError):
            drag.route(plan_with('[TOS] PATH=3,0 3,1\n', 4, ok=False) + '[TOS] DRY_RUN=1\n')


@unittest.skipUnless(HAVE and REVIEW is not None and (REVIEW / 'labels.csv').is_file(), 'the recordings of 2026-12-16 or the review store are not on this machine')
class GateReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_data, cls.old_inspect = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect
        replay93.use_main_classifier()

    @classmethod
    def tearDownClass(cls):
        special_cells.inspect = cls.old_inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def test_m392_slot_4_and_m396_slot_6_pass_the_gate_with_the_option(self):
        """m396: 30 Water runes with eye badges on the dimmed board: before, 30 refusals 'glow or overlay ... saturation 87 outside 100..192' (the commander skipped the badge rule for all 30 cells)."""
        first, _, pre = replay93.gate('gods-night/b', 'm392', 'cd392.ref.raw', start_portrait=4)
        self.assertEqual(first, 'ok')
        first, _, pre = replay93.gate('gods-night/b', 'm396', 'cd396.ref.raw', start_portrait=6)
        self.assertEqual(first, 'ok')
        notes = ' '.join(pre.notes)
        self.assertIn('cell 5,0 is replaced by the character rune', notes)
        self.assertIn('buoy move, dimmed board: 29 badge cell(s)', notes)
        first, _, _ = replay93.gate('gods-night/b', 'm396', 'cd396.ref.raw')   # without the option: refused by name (review 93 round 1)
        self.assertIn('the move must start on that portrait', first)
        first, _, _ = replay93.gate('gods-night/b', 'm392', 'cd392.ref.raw')
        self.assertIn('the board is the dimmed board of a buoy move', first)

    def test_the_buoy_must_be_on_the_named_portrait(self):
        first, _, _ = replay93.gate('gods-night/b', 'm392', 'cd392.ref.raw', start_portrait=6)
        self.assertIn('is on the portrait of slot 4', first)
        first, _, _ = replay93.gate('gods-night/b', 'm396', 'cd396.ref.raw', start_portrait=4)
        self.assertIn('on the portrait of slot 6', first)

    def test_a_bright_board_or_a_frame_without_a_buoy_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            run.mkdir()
            (run / 'm399.plan').write_text((B / 'm399.plan').read_text(encoding='utf-8'), encoding='utf-8')
            cv2.imwrite(str(run / 'm399.ref.png'), cv2.imread(str(B / 'm399.ref.png')))
            old, replay93.SHOTS = replay93.SHOTS, Path(tmp)
            try:
                first, _, _ = replay93.gate('run', 'm399', 'm399.ref.png', start_portrait=4)
            finally:
                replay93.SHOTS = old
        self.assertIn('not seen on any portrait', first)

    def test_a_wrong_plan_letter_on_a_dimmed_cell_is_refused(self):
        plan = (B / 'm396.plan').read_text(encoding='utf-8')
        row = re.search(r'^\[TOS\] BOARD_ROW2=(.*)$', plan, re.M)
        cells = row[1].split(',')
        cells[2] = 'Dark'   # the cell is a Water rune; the candidates of the dimmed reading are Water and Light
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            run.mkdir()
            (run / 'm396.plan').write_text(plan.replace(row[0], '[TOS] BOARD_ROW2=' + ','.join(cells)), encoding='utf-8')
            (run / 'cd396.ref.raw').write_bytes((B / 'cd396.ref.raw').read_bytes())
            old, replay93.SHOTS = replay93.SHOTS, Path(tmp)
            try:
                first, _, _ = replay93.gate('run', 'm396', 'cd396.ref.raw', start_portrait=6)
            finally:
                replay93.SHOTS = old
        self.assertIn('2,2', first)
        self.assertNotEqual(first, 'ok')


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class Solver(unittest.TestCase):
    def plan(self, *extra):
        board = Path(tempfile.mkdtemp()) / 'board.txt'
        board.write_text('l d h f h l\nl g d g l g\nd d w h f h\nl h w w h g\nl w d g l w\n')
        shields = ['--shield-rule=clear_none'] + [a for c in ('0,0', '5,0', '0,1', '4,1', '0,3', '0,4', '4,4') for a in ('--shield-cell', c)]
        done = sp.run(['node', str(ROOT / 'phone/autospin.js'), '--board', str(board), '--dry', '--raw-board-log', '--workers', '1', '--touch-route', '--touch-steps', '60', '--touch-cols=1:34',
                       '--first-combos=2+', *shields, *extra], capture_output=True, text=True, encoding='utf-8', timeout=150)
        return done.stdout + done.stderr

    def test_the_planner_starts_on_the_portrait_cell_with_the_card_colour_and_keeps_the_start_and_the_held_rune_out_of_the_first_batch(self):
        text = self.plan('--start-portrait', '6', '--portrait-colour', 'd')
        self.assertRegex(text, r'START_PORTRAIT=6 colour=Dark')
        self.assertRegex(text, r'(?m)START_PORTRAIT_RESULT=.* ok$')
        self.assertIn('BOARD_ROW0=Light+,Dark,Heart,Fire,Heart,Dark', text)   # 5,0 is the character rune: a plain Dark (the board had a glass Light there)
        self.assertNotIn('5,0 ', re.search(r'SHIELD_CELLS=(.*?) \(', text)[1] + ' ')
        route = drag.route(text)
        self.assertEqual(route[0], (5, 0))
        first = {tuple(map(int, c.split(','))) for c in re.search(r'FIRST_WAVE_CLEARED=(.*)', text)[1].split()}
        self.assertNotIn(route[0], first)
        self.assertNotIn(route[-1], first)
        drag.start_portrait_plan(text, 6, route)
        self.assertRegex(text, r'(?m)TOUCH_RESULT=.* ok$')

    def test_refusals_of_the_command_line(self):
        self.assertIn('--portrait-colour', self.plan('--start-portrait', '6'))
        self.assertIn('--start-portrait N', self.plan('--start-portrait', '9', '--portrait-colour', 'd'))
        self.assertIn('no --start', self.plan('--start-portrait', '6', '--portrait-colour', 'd', '--start=1,1'))


if __name__ == '__main__':
    unittest.main()
