"""Work order 96, item 1 (issue #64): shocked runes of every colour. Replay-proven on the frames of 2026-12-17 (potential stage 潛能解放, pot-1217): the shocked Wood that the white
test never recognised, the shocked Light and Heart, the series colour reader, and the negatives (plain boards, frost, beams, neighbours of a shocked cell). NOT phone-proven.

The recordings are in the main folder (phone/screenshots, read only); the tests are skipped when they are not there. TRUE COLOURS come from the boards that the commander typed:
w2b2.txt (w2g3 series: Wood at 3,1 and Light at 0,2) and w2b3.txt (w2g4 and m3 series: Heart at 0,1 and Light at 4,2); w2board.txt (w2gate, w1go: Light at 3,1 and 2,4).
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
import shock_colour
import special_cells


def shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'pot-1217').is_dir()), None)


SHOTS = shots()
POT = SHOTS / 'pot-1217' if SHOTS else None
SKIP = unittest.skipIf(SHOTS is None or not (POT / 'w2g3_1.png').is_file(), 'the recordings of 2026-12-17 (pot-1217) are not on this machine')
W2G3 = [f'w2g3_{i}.png' for i in range(1, 7)]
W2G4 = [f'w2g4_{i}.png' for i in range(1, 7)] + [f'm3/s{i}.png' for i in range(1, 9)]


def frames(names):
    return [shock_colour.load(POT / n) for n in names]


@SKIP
class Recognition(unittest.TestCase):
    def test_the_shocked_wood_is_named_by_its_lightning_in_five_of_six_captures(self):
        hits = [n for n, f in zip(W2G3, frames(W2G3)) if (3, 1) in marks.shocked_named(f, [(3, 1)])]
        self.assertEqual(len(hits), 5, hits)   # w2g3_2 (lightning 0.17 in 3 corners) needs the series
        for name, frame in zip(W2G3, frames(W2G3)):
            if name in hits:
                self.assertEqual(marks.shocked_named(frame, [(3, 1)]), {(3, 1): 'halo'}, name)

    def test_the_white_test_alone_missed_the_wood_in_most_captures(self):
        """The failure of 10:18 to 10:20 (five refusals): white 0.06 to 0.20 against the limit 0.26."""
        missed = [n for n, f in zip(W2G3, frames(W2G3)) if (3, 1) not in marks.find_shocked(f)]
        self.assertGreaterEqual(len(missed), 5, missed)

    def test_the_shocked_light_passes_in_every_capture_and_the_heart_in_most(self):
        for name, frame in zip(W2G3, frames(W2G3)):
            self.assertIn((0, 2), marks.shocked_named(frame, [(0, 2)]), name)
        light = [n for n, f in zip(W2G4, frames(W2G4)) if (4, 2) in marks.shocked_named(f, [(4, 2)])]
        heart = [n for n, f in zip(W2G4, frames(W2G4)) if (0, 1) in marks.shocked_named(f, [(0, 1)])]
        self.assertEqual(len(light), 14, light)
        self.assertGreaterEqual(len(heart), 12, heart)   # the old test named it in 8 of 14 (blue 0.06 to 0.09 on the rest)

    def test_the_series_proves_every_shocked_cell(self):
        for names, cells in ((W2G3, [(3, 1), (0, 2)]), (W2G4, [(0, 1), (4, 2)])):
            result = marks.shocked_series(frames(names), cells)
            self.assertEqual(marks.series_proven(result), set(cells), result)

    def test_the_gate_frames_of_the_first_two_waves_still_pass(self):
        for name in ('w2gate.png', 'w1go.png'):
            self.assertEqual(set(marks.shocked_named(shock_colour.load(POT / name), [(3, 1), (2, 4)])), {(3, 1), (2, 4)}, name)

    def test_a_plain_cell_next_to_a_shocked_cell_is_not_named_by_the_lightning(self):
        """A neighbour's lightning spills into the corners (0.19 on one side): the neighbours must not pass the halo test."""
        for name, frame in zip(W2G3, frames(W2G3)):
            for neighbour in ((3, 2), (2, 1), (4, 1), (3, 0)):
                with self.subTest(name, cell=neighbour):
                    self.assertNotIn(neighbour, marks.shocked_named(frame, [neighbour]))
        for name, frame in zip(W2G4, frames(W2G4)):
            for neighbour in ((0, 2), (1, 1), (0, 0), (4, 1), (4, 3), (3, 2), (5, 2)):
                with self.subTest(name, cell=neighbour):
                    self.assertNotIn(neighbour, marks.shocked_named(frame, [neighbour]))

    def test_the_halo_alone_never_names_an_unnamed_cell(self):
        """The test for 'looks shocked and is not named' stays the old white test: a frame with the Wood unnamed does not list it as 'seen'."""
        frame = shock_colour.load(POT / 'w2g3_5.png')
        self.assertNotIn((3, 1), marks.find_shocked(frame))

    def test_a_board_without_shock_names_nothing(self):
        plain = shock_colour.load(POT / 'bm1.png') if (POT / 'bm1.png').is_file() else None
        if plain is None:
            self.skipTest('no plain frame')
        self.assertEqual(marks.halo_cells(plain), set())
        self.assertEqual(marks.shocked_named(plain, [(0, 0), (3, 1), (5, 4)]), {})

    def test_a_frost_frame_is_not_read_by_the_lightning(self):
        """諸神 W? frost (寒之氣): a blue haze in the corners made 96 cells read like lightning; the halo test is off when the frost overlay is seen."""
        frost = SHOTS / 'gods-night/b/drag-gate-1797418212873587300.raw'
        if not frost.is_file():
            self.skipTest('no frost frame')
        frame = shock_colour.load(frost)
        self.assertIn('frost', marks.find_overlays(frame))
        self.assertEqual(marks.halo_cells(frame), set())
        self.assertEqual(marks.shocked_named(frame, [(0, 0), (0, 4), (5, 0)]), {})


@SKIP
class Colour(unittest.TestCase):
    def test_the_wood_reads_wood_with_its_confidence(self):
        result = shock_colour.read_series(frames(W2G3), (3, 1))
        self.assertEqual(result['colour'], 'Wood')
        self.assertGreaterEqual(result['confidence'], 0.6)
        self.assertEqual(result['votes'], {'Wood': 4})

    def test_light_and_heart_give_no_answer_not_a_wrong_colour(self):
        """Every capture of these cells is washed out (0.7 to 0.9 of the body is white); the saturated edge pixels are the violet of the lightning and would read Dark."""
        for names, cell in ((W2G3, (0, 2)), (W2G4, (0, 1)), (W2G4, (4, 2))):
            with self.subTest(cell=cell):
                result = shock_colour.read_series(frames(names), cell)
                self.assertIsNone(result['colour'], result)
                self.assertNotIn('Dark', result['votes'])

    def test_a_plain_cell_reads_its_colour_over_a_series(self):
        result = shock_colour.read_series(frames(W2G3), (1, 1))   # a plain Wood rune of the same board
        self.assertEqual((result['colour'], result['confidence']), ('Wood', 1.0))

    def test_fewer_than_four_captures_give_no_answer(self):
        result = shock_colour.read_series(frames(W2G3[:3]), (3, 1))
        self.assertIsNone(result['colour'])
        self.assertIn('at least 4', result['reason'])

    def test_the_command_line_prints_one_line(self):
        cmd = [sys.executable, str(HERE / 'shock_colour.py'), '3,1'] + [str(POT / n) for n in W2G3]
        done = sp.run(cmd, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r'SHOCK_COLOUR 3,1 captures=6 usable=6 votes=\{.Wood.: 4\} colour=Wood confidence=0\.67')
        done = sp.run(cmd[:2] + ['0,2'] + cmd[3:], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn('no_answer', done.stdout)

    def test_a_synthetic_series_a_washed_pulse_does_not_vote(self):
        base = frames(W2G3)[0].copy()
        x, y = 3, 1
        washed = base.copy()
        washed[620 + 90*y:620 + 90*y + 90, 90*x:90*x + 90] = 250   # a white flash over the cell
        result = shock_colour.read_capture(washed, (3, 1))
        self.assertFalse(result['usable'])
        self.assertEqual(result['why'], 'washed out by the pulse')


@SKIP
class Gate(unittest.TestCase):
    """PreTouch._shocked on the recorded frames (the reader's flags are not needed here)."""
    def pre(self, shocked, series=(), route=((0, 0), (0, 1))):
        return special_cells.PreTouch(None, review=None, inspector=lambda frame: [], route=route, plan_text='', shocked=shocked, shocked_series=series)

    def test_the_wood_cell_is_named_by_its_lightning_on_a_capture_where_the_lightning_shows(self):
        frame = shock_colour.load(POT / 'w2g3_5.png')
        pre = self.pre([(3, 1), (0, 2)])
        self.assertEqual(pre._shocked(frame), {(3, 1), (0, 2)})
        self.assertTrue(any('3,1 by its lightning only' in note for note in pre.notes), pre.notes)

    def test_the_capture_that_was_refused_five_times_needs_the_series_and_gets_it(self):
        """The gate frame of the refusals of 10:18 to 10:20 (3,1: white 0.07, blue 0.09, lightning 0.12 in 2 corners): one capture cannot prove it, six captures do."""
        frame = shock_colour.load(POT / 'w2gate2.png')
        with self.assertRaisesRegex(special_cells.Refused, 'Named as shocked but not recognised.*3,1'):
            self.pre([(3, 1), (0, 2)])._shocked(frame)
        pre = self.pre([(3, 1), (0, 2)], series=frames(W2G3))
        self.assertEqual(pre._shocked(frame), {(3, 1), (0, 2)})
        self.assertTrue(any('3,1 proven by a series of 6 captures' in note for note in pre.notes), pre.notes)

    def test_a_cell_that_pulses_away_is_proven_by_the_series_and_is_noted(self):
        frame = shock_colour.load(POT / 'w2g4_5.png')   # the Heart at 0,1: blue 0.08, lightning in two corners
        self.assertNotIn((0, 1), marks.shocked_named(frame, [(0, 1)]))
        with self.assertRaisesRegex(special_cells.Refused, 'Named as shocked but not recognised'):
            self.pre([(0, 1), (4, 2)], route=((2, 2), (2, 3)))._shocked(frame)
        pre = self.pre([(0, 1), (4, 2)], series=frames(W2G4), route=((2, 2), (2, 3)))
        self.assertEqual(pre._shocked(frame), {(0, 1), (4, 2)})
        self.assertTrue(any('0,1 proven by a series of 14 captures' in note for note in pre.notes), pre.notes)

    def test_the_series_does_not_prove_a_plain_cell_and_the_other_checks_stay(self):
        frame = shock_colour.load(POT / 'w2g3_5.png')
        with self.assertRaisesRegex(special_cells.Refused, 'Named as shocked but not recognised.*1,1'):
            self.pre([(3, 1), (0, 2), (1, 1)], series=frames(W2G3))._shocked(frame)
        with self.assertRaisesRegex(special_cells.Refused, 'route enters shocked'):
            self.pre([(3, 1), (0, 2)], series=frames(W2G3), route=((3, 0), (3, 1)))._shocked(frame)
        with self.assertRaisesRegex(special_cells.Refused, 'look shocked and are not named'):
            self.pre([(3, 1)], series=frames(W2G3))._shocked(frame)   # 0,2 (the Light) is shocked and unnamed

    def test_the_refusal_names_the_lightning_numbers(self):
        frame = shock_colour.load(POT / 'w2g3_5.png')
        with self.assertRaisesRegex(special_cells.Refused, r'0,0 \(white .*lightning .* corners\)') as caught:
            self.pre([(3, 1), (0, 2), (0, 0)])._shocked(frame)
        self.assertIn('--shocked-series', str(caught.exception))


class Option(unittest.TestCase):
    def test_the_series_option(self):
        with self.assertRaisesRegex(ValueError, 'once'):
            drag.take_shocked_series_option(['--shocked-series'])
        with self.assertRaisesRegex(ValueError, '4 to 8'):
            drag.take_shocked_series_option(['--shocked-series', 'a b c'])
        with self.assertRaisesRegex(ValueError, 'No such capture'):
            drag.take_shocked_series_option(['--shocked-series', 'a b c d'])
        here = str(HERE / 'shock_colour.py')
        rest, got = drag.take_shocked_series_option(['RUN', '--shocked-series', ' '.join([here] * 4), 'REF'])
        self.assertEqual((rest, got), (['RUN', 'REF'], (here,) * 4))
        self.assertEqual(drag.take_shocked_series_option(['RUN']), (['RUN'], ()))

    def test_the_series_needs_shocked_and_a_live_drag(self):
        here = str(HERE / 'shock_colour.py')
        with self.assertRaisesRegex(ValueError, 'name them'):
            drag.main(['RUN', 'REF', 'PLAN', '--shocked-series', ' '.join([here] * 4)])
        with self.assertRaisesRegex(ValueError, 'live drag only'):
            drag.main(['--plan-test', 'x.plan', '--shocked', '1,0', '--shocked-series', ' '.join([here] * 4)])


if __name__ == '__main__':
    unittest.main()
