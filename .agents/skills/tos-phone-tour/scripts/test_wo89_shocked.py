"""Work order 89, item 5: more than six animated cells. `drag.py --shocked "c,r ..."` names up to 12 shocked cells (電擊), each proven by a picture test; `--animated` stays at 6.

Replay-proven on the recorded frames (main folder phone/screenshots, read only; the file is skipped when they are not there):
  gods-night/b/m32.ref.png and c32.ref.raw (諸神 W2: eight shocked Light runes; the tool refused the move because --animated takes six),
  arena-1214/b1c/s6.png (5,0), arena-1214b/b2/w2a.png (3,4), arena-1214c/b3/w4-x.png (0,4): one shocked rune each (the arena moves of 2026-12-14 were sent by hand with --animated).
NOT phone-proven: a move with the new option (the mechanism of ONE animated cell was sent on the phone in the arena; eight cells never).
"""
import os
from pathlib import Path
import subprocess as sp
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import drag
import marks
import special_cells


def main_shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'gods-night' / 'b').is_dir()), None)


SHOTS = main_shots()
W2 = {(1, 0), (4, 0), (3, 1), (5, 1), (2, 2), (1, 3), (1, 4), (3, 4)}   # read from m32.ref.png by eye: the eight white cells with blue lightning
ARENA = {'arena-1214/b1c/s6.png': {(5, 0)}, 'arena-1214b/b2/w2a.png': {(3, 4)}, 'arena-1214c/b3/w4-x.png': {(0, 4)}}


def png_frame(path):
    return cv2.resize(cv2.imread(str(path)), (540, 1170), interpolation=cv2.INTER_AREA)


def raw_frame(path):
    return cv2.cvtColor(np.frombuffer(Path(path).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)


class Option(unittest.TestCase):
    def test_the_option_takes_up_to_twelve_cells_and_animated_stays_at_six(self):
        cells = ' '.join(f'{c},{r}' for c, r in sorted(W2))
        rest, got = drag.take_shocked_option(['RUN', 'REF', 'PLAN', '--shocked', cells])
        self.assertEqual((rest, set(got)), (['RUN', 'REF', 'PLAN'], W2))
        twelve = ' '.join(f'{c},{r}' for r in range(4) for c in range(3))
        self.assertEqual(len(drag.take_shocked_option(['--shocked', twelve])[1]), 12)
        with self.assertRaises(ValueError):
            drag.take_shocked_option(['--shocked', twelve + ' 3,0'])   # 13 cells
        seven = ' '.join(f'{c},{r}' for c, r in sorted(W2)[:7])
        with self.assertRaisesRegex(ValueError, '1 to 6'):
            drag.take_animated_option(['--animated', seven])   # unknown animation stays at six
        for bad in ('6,0', '0,5', '1,1 1,1', ''):
            with self.assertRaises(ValueError):
                drag.take_shocked_option(['--shocked', bad])
        with self.assertRaises(ValueError):
            drag.take_shocked_option(['--shocked'])


class Combined(unittest.TestCase):
    def test_animated_and_shocked_together_are_refused(self):
        """Review 89 round 2 (L4): 6 unknown + 12 shocked cells would leave 18 of 30 cells out of the board comparison."""
        with self.assertRaisesRegex(ValueError, 'not both'):
            drag.main(['--plan-test', 'x.plan', '--animated', '0,0', '--shocked', '1,0'])


@unittest.skipIf(SHOTS is None or not (SHOTS / 'arena-1214c' / 'b3' / 'w4-x.png').is_file(), 'the recordings of 2026-12-14 and 2026-12-15 are not on this machine')
class Picture(unittest.TestCase):
    def test_the_eight_shocked_cells_of_gods_w2_are_recognised_and_nothing_else(self):
        for name, frame in (('m32.ref.png', png_frame(SHOTS / 'gods-night/b/m32.ref.png')), ('c32.ref.raw', raw_frame(SHOTS / 'gods-night/b/c32.ref.raw'))):
            with self.subTest(name):
                self.assertEqual(marks.find_shocked(frame), W2)

    def test_the_single_shocked_cells_of_the_arena_frames(self):
        for name, cells in ARENA.items():
            with self.subTest(name):
                self.assertEqual(marks.find_shocked(png_frame(SHOTS / name)), cells)

    def test_the_flicker_of_the_lightning_stays_above_the_limits(self):
        """Two gate captures of the same W2 board: the weakest cell measured white 0.28 (the first capture 0.39); both captures name all eight cells."""
        for name in ('drag-gate-1797279173629487200.raw', 'drag-gate-1797279182369403400.raw'):
            frame = raw_frame(SHOTS / 'gods-night/b' / name)
            self.assertEqual(marks.find_shocked(frame), W2, name)

    def test_a_beam_and_a_puzzle_outline_are_not_shocked(self):
        """Review 89 round 2 (M3): a Water rune under a white 連環光牢 beam (m39: 8 cells, white 0.26-0.27, blue 0.08) and inside a white puzzle outline (white 0.22-0.25, blue 0.34)
        read as shocked with the first limits and could be named with --shocked. The static frames of the phone folders that were measured now read none."""
        for name in ('gods-night/b/m39.ref.png', 'gods-night/rc-m38b.png', 'gods-night/pc/t1c.png', 'gods-night/pc/w9g.png'):
            with self.subTest(name):
                self.assertEqual(marks.find_shocked(png_frame(SHOTS / name)), set())
        self.assertEqual(marks.find_shocked(raw_frame(SHOTS / 'gods-night/b/drag-gate-1797281566572584400.raw')), set())

    def test_the_beam_cells_cannot_be_named(self):
        frame = png_frame(SHOTS / 'gods-night/b/m39.ref.png')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=((0, 0), (0, 1)), plan_text='', shocked=[(1, 0), (2, 0)])
        with self.assertRaisesRegex(special_cells.Refused, 'Named as shocked but not recognised'):
            pre._shocked(frame)

    def test_what_looks_nearly_shocked_is_not(self):
        """The nearest negatives of the four frames: a plain enhanced Light rune (white 0.26, blue 0.00) and a glass shield (white 0.17, blue 0.26)."""
        scores = marks.shock_scores(png_frame(SHOTS / 'gods-night/b/m32.ref.png'))
        white, blue = scores[(3, 3)]   # the enhanced Heart rune
        self.assertTrue(white >= 0.2 and blue < 0.05, scores[(3, 3)])
        white, blue = scores[(4, 1)]   # the Water glass shield
        self.assertTrue(blue >= 0.2 and white < 0.2, scores[(4, 1)])


@unittest.skipIf(SHOTS is None or not (SHOTS / 'arena-1214c' / 'b3' / 'w4-x.png').is_file(), 'the recordings of 2026-12-14 and 2026-12-15 are not on this machine')
class Gate(unittest.TestCase):
    """PreTouch._shocked and the use of it by known_marks, on the recorded frames, with the reader's flags injected (the node reader is not run)."""
    def pre(self, shocked, route=((0, 0), (0, 1))):
        return special_cells.PreTouch(None, review=None, inspector=lambda frame: [], route=route, plan_text='', shocked=shocked)

    def test_eight_named_cells_on_the_w2_board_are_known(self):
        frame = png_frame(SHOTS / 'gods-night/b/m32.ref.png')
        pre = self.pre(sorted(W2))
        self.assertEqual(pre._shocked(frame), W2)
        self.assertTrue(any('shocked cells' in note for note in pre.notes))

    def test_a_named_cell_that_does_not_look_shocked_is_refused_with_its_numbers(self):
        frame = png_frame(SHOTS / 'gods-night/b/m32.ref.png')
        with self.assertRaisesRegex(special_cells.Refused, r'Named as shocked but not recognised.*0,0 \(white') as caught:
            self.pre(sorted(W2 | {(0, 0)}))._shocked(frame)
        self.assertIn('Unknown animation stays refused', str(caught.exception))

    def test_a_shocked_cell_that_the_plan_does_not_name_is_refused(self):
        frame = png_frame(SHOTS / 'gods-night/b/m32.ref.png')
        with self.assertRaisesRegex(special_cells.Refused, 'look shocked and are not named') as caught:
            self.pre(sorted(W2 - {(3, 4)}))._shocked(frame)
        self.assertIn('3,4', str(caught.exception))

    def test_a_route_through_a_shocked_cell_is_refused(self):
        frame = png_frame(SHOTS / 'gods-night/b/m32.ref.png')
        with self.assertRaisesRegex(special_cells.Refused, 'route enters shocked'):
            self.pre(sorted(W2), route=((0, 0), (1, 0), (1, 1)))._shocked(frame)

    def test_more_than_twelve_is_refused(self):
        frame = png_frame(SHOTS / 'gods-night/b/m32.ref.png')
        thirteen = [(c, r) for r in range(5) for c in range(6)][:13]
        with self.assertRaisesRegex(special_cells.Refused, 'at most 12'):
            self.pre(thirteen)._shocked(frame)

    def test_without_names_nothing_changes(self):
        frame = png_frame(SHOTS / 'gods-night/b/m32.ref.png')
        pre = self.pre(())
        self.assertEqual(pre._shocked(frame), set())

    def test_the_arena_cell_passes_known_marks_with_the_reader_flag(self):
        """The reader flags the shocked rune as `Water^`; with the cell named it is known and nothing is left to explain."""
        for name, cells in ARENA.items():
            (x, y), = cells
            frame = png_frame(SHOTS / name)
            pre = self.pre([(x, y)], route=((2, 2), (2, 3)))
            left = pre.known_marks(frame, [(x, y, 'Water^')])
            self.assertNotIn((x, y), [(c[0], c[1]) for c in left], name)
            unnamed = self.pre([], route=((2, 2), (2, 3))).known_marks(frame, [(x, y, 'Water^')])
            self.assertIn((x, y), [(c[0], c[1]) for c in unnamed], name)   # without the name the ordinary rule (an answer for the pixels) still applies


if __name__ == '__main__':
    unittest.main()
