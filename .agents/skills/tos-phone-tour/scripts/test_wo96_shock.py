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
import unittest.mock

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
    def test_the_shocked_wood_passes_by_its_lightning_in_five_of_six_captures_of_a_series_and_never_on_one_frame(self):
        hits = [n for n, f in zip(W2G3, frames(W2G3)) if (3, 1) in marks.shocked_named(f, [(3, 1)], halo=True)]
        self.assertEqual(len(hits), 5, hits)   # w2g3_2 (lightning 0.17 in 3 corners) misses
        for name, frame in zip(W2G3, frames(W2G3)):
            if name in hits:
                self.assertEqual(marks.shocked_named(frame, [(3, 1)], halo=True), {(3, 1): 'halo'}, name)
            # review 96 round 1: ONE frame never proves a cell by its lightning alone (halo=False is the default)
            self.assertNotIn((3, 1), marks.shocked_named(frame, [(3, 1)]), name)

    def test_the_white_test_alone_missed_the_wood_in_most_captures(self):
        """The failure of 10:18 to 10:20 (five refusals): white 0.06 to 0.20 against the limit 0.26."""
        missed = [n for n, f in zip(W2G3, frames(W2G3)) if (3, 1) not in marks.find_shocked(f)]
        self.assertGreaterEqual(len(missed), 5, missed)

    def test_the_shocked_light_passes_in_every_capture_and_the_heart_in_most(self):
        for name, frame in zip(W2G3, frames(W2G3)):
            self.assertIn((0, 2), marks.shocked_named(frame, [(0, 2)], halo=True), name)
        light = [n for n, f in zip(W2G4, frames(W2G4)) if (4, 2) in marks.shocked_named(f, [(4, 2)], halo=True)]
        heart = [n for n, f in zip(W2G4, frames(W2G4)) if (0, 1) in marks.shocked_named(f, [(0, 1)], halo=True)]
        self.assertEqual(len(light), 14, light)
        self.assertGreaterEqual(len(heart), 12, heart)   # the old test named it in 8 of 14 (blue 0.06 to 0.09 on the rest)

    def test_the_series_proves_every_shocked_cell(self):
        for names, cells in ((W2G3, [(3, 1), (0, 2)]), (W2G4, [(0, 1), (4, 2)])):
            result = marks.shocked_series(frames(names), cells)
            self.assertEqual(marks.series_proven(result), set(cells), result)

    def test_the_gate_frames_of_the_first_two_waves_still_pass(self):
        for name in ('w2gate.png', 'w1go.png'):
            self.assertEqual(set(marks.shocked_named(shock_colour.load(POT / name), [(3, 1), (2, 4)])), {(3, 1), (2, 4)}, name)   # the white test: one frame is enough

    def test_a_plain_cell_next_to_a_shocked_cell_is_not_named_by_the_lightning(self):
        """A neighbour's lightning spills into the corners (0.19 on one side): the neighbours must not pass the halo test."""
        for name, frame in zip(W2G3, frames(W2G3)):
            for neighbour in ((3, 2), (2, 1), (4, 1), (3, 0)):
                with self.subTest(name, cell=neighbour):
                    self.assertNotIn(neighbour, marks.shocked_named(frame, [neighbour], halo=True))
        for name, frame in zip(W2G4, frames(W2G4)):
            for neighbour in ((0, 2), (1, 1), (0, 0), (4, 1), (4, 3), (3, 2), (5, 2)):
                with self.subTest(name, cell=neighbour):
                    self.assertNotIn(neighbour, marks.shocked_named(frame, [neighbour], halo=True))

    def test_the_halo_alone_never_names_an_unnamed_cell(self):
        """The test for 'looks shocked and is not named' stays the old white test: a frame with the Wood unnamed does not list it as 'seen'."""
        frame = shock_colour.load(POT / 'w2g3_5.png')
        self.assertNotIn((3, 1), marks.find_shocked(frame))

    def test_a_board_without_shock_names_nothing(self):
        plain = shock_colour.load(POT / 'bm1.png') if (POT / 'bm1.png').is_file() else None
        if plain is None:
            self.skipTest('no plain frame')
        self.assertEqual(marks.halo_cells(plain), set())
        self.assertEqual(marks.shocked_named(plain, [(0, 0), (3, 1), (5, 4)], halo=True), {})

    def test_a_frost_frame_is_not_read_by_the_lightning(self):
        """諸神 W? frost (寒之氣): a blue haze in the corners made 96 cells read like lightning; the halo test is off when the frost overlay is seen."""
        frost = SHOTS / 'gods-night/b/drag-gate-1797418212873587300.raw'
        if not frost.is_file():
            self.skipTest('no frost frame')
        frame = shock_colour.load(frost)
        self.assertIn('frost', marks.find_overlays(frame))
        self.assertEqual(marks.halo_cells(frame), set())
        self.assertEqual(marks.shocked_named(frame, [(0, 0), (0, 4), (5, 0)], halo=True), {})


@SKIP
class Colour(unittest.TestCase):
    def test_the_wood_reads_wood_with_its_confidence(self):
        result = shock_colour.read_series(frames(W2G3), (3, 1))
        self.assertEqual(result['colour'], 'Wood')
        self.assertGreaterEqual(result['confidence'], 0.6)

    def test_light_and_heart_never_read_the_violet_of_the_lightning(self):
        """Every capture of these cells is washed out (0.7 to 0.9 of the body is white); the saturated edge pixels are the violet of the lightning and read Dark in work order 96. Work order 101
        reads the minimum image of the series: the answer is the true colour or none (the 14 captures are two series: w2g4_1..6 and m3, at most 8 captures each)."""
        truth = {(0, 2): 'Light', (0, 1): 'Heart', (4, 2): 'Light'}
        for names, cell in ((W2G3, (0, 2)), (W2G4[:6], (0, 1)), (W2G4[:6], (4, 2)), (W2G4[6:], (0, 1)), (W2G4[6:], (4, 2))):
            with self.subTest(cell=cell):
                result = shock_colour.read_series(frames(names), cell)
                self.assertIn(result['colour'], (None, truth[cell]), result)

    def test_a_plain_cell_reads_its_colour_over_a_series(self):
        result = shock_colour.read_series(frames(W2G3), (1, 1))   # a plain Wood rune of the same board
        self.assertEqual((result['colour'], result['stability']), ('Wood', 1.0))   # the strict form again (review 101)

    def test_fewer_than_four_captures_give_no_answer(self):
        result = shock_colour.read_series(frames(W2G3[:3]), (3, 1))
        self.assertIsNone(result['colour'])
        self.assertIn('at least 4', result['reason'])

    def test_the_command_line_prints_one_line(self):
        cmd = [sys.executable, str(HERE / 'shock_colour.py'), '3,1'] + [str(POT / n) for n in W2G3]
        done = sp.run(cmd, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r'SHOCK_COLOUR 3,1 captures=6 symbol=Wood .* colour=Wood stability=\d\.\d+')
        done = sp.run(cmd[:2] + ['0,0'] + cmd[3:], capture_output=True, text=True)   # a plain cell that is not shocked reads or not: one line either way
        self.assertIn(done.returncode, (0, 1))
        self.assertEqual(len(done.stdout.strip().splitlines()), 1)

    def test_a_synthetic_series_washed_in_every_capture_gives_no_answer(self):
        base = frames(W2G3)[0].copy()
        x, y = 3, 1
        washed = base.copy()
        washed[620 + 90*y:620 + 90*y + 90, 90*x:90*x + 90] = 250   # a white flash over the cell in every capture: nothing shows
        series_ = [washed.copy() for _ in range(6)]
        for i, f in enumerate(series_):
            f[0, 0] = i   # six different captures, all white over the cell
        result = shock_colour.read_series(series_, (3, 1))
        self.assertIsNone(result['colour'])
        self.assertIn('not confident', result['reason'])


@SKIP
class Gate(unittest.TestCase):
    """PreTouch._shocked on the recorded frames (the reader's flags are not needed here)."""
    def pre(self, shocked, series=(), route=((0, 0), (0, 1))):
        return special_cells.PreTouch(None, review=None, inspector=lambda frame: [], route=route, plan_text='', shocked=shocked, shocked_series=series)

    def test_one_frame_never_names_the_wood_by_its_lightning(self):
        frame = shock_colour.load(POT / 'w2g3_5.png')   # lightning 0.29: the old refusal stands without a series
        with self.assertRaisesRegex(special_cells.Refused, 'Named as shocked but not recognised.*3,1'):
            self.pre([(3, 1), (0, 2)])._shocked(frame)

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
            self.pre([(3, 1)])._shocked(shock_colour.load(POT / 'w2gate.png'))   # 2,4 (a Light) is shocked and unnamed: the white test sees it
        with self.assertRaisesRegex(special_cells.Refused, 'not of the board that is played'):
            self.pre([(3, 1)], series=frames(W2G3))._shocked(frame)   # the unnamed shocked 0,2 differs between the captures: the tie refuses first

    def test_a_series_of_another_board_proves_nothing(self):
        """Review 96 round 1 (M): captures of another board (free-stage wood, 8 captures of a board with shocked Wood) must not prove the named cells of this board."""
        other = SHOTS / 'free-1218/a_wood'
        if not (other / 's1.png').is_file():
            self.skipTest('free-1218 is not on this machine')
        series = [shock_colour.load(other / f's{i}.png') for i in range(1, 9)]
        frame = shock_colour.load(POT / 'w2g3_5.png')
        with self.assertRaisesRegex(special_cells.Refused, r'Shocked series: capture 1 of 8 is not of the board that is played'):
            self.pre([(3, 1), (0, 2)], series=series)._shocked(frame)

    def test_a_series_of_the_same_board_after_a_move_is_refused(self):
        """The same stage, the board of the next move (w2g4: the Heart and Light board of m3) against the reference of m2 (w2g3)."""
        frame = shock_colour.load(POT / 'w2g3_5.png')
        with self.assertRaisesRegex(special_cells.Refused, 'not of the board that is played'):
            self.pre([(3, 1), (0, 2)], series=frames(W2G4[:6]))._shocked(frame)

    def test_a_series_that_cannot_be_compared_refuses(self):
        frame = shock_colour.load(POT / 'w2g3_5.png')
        bad = [np.zeros((10, 10, 3), np.uint8)] * 6
        with self.assertRaises(special_cells.Refused):
            self.pre([(3, 1), (0, 2)], series=bad)._shocked(frame)

    def test_the_refusal_names_the_lightning_numbers(self):
        frame = shock_colour.load(POT / 'w2g3_5.png')
        with self.assertRaisesRegex(special_cells.Refused, r'0,0 \(white .*lightning .* corners\)') as caught:
            self.pre([(3, 1), (0, 2), (0, 0)])._shocked(frame)
        self.assertIn('--shocked-series', str(caught.exception))
        self.assertIn('taken in this run after the last move', str(caught.exception))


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



class SeriesFresh(unittest.TestCase):
    """Review 96 round 1 (M): the captures of --shocked-series are taken in this run, after the last move (drag.check_series_fresh, fails closed)."""
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.ref = self.run / 'ref.raw'
        self.ref.write_bytes(b'x')

    def make(self, name, age, folder=None):
        path = (folder or self.run) / name
        path.write_bytes(b'x')
        t = __import__('time').time() - age
        os.utime(path, (t, t))
        return str(path)

    def test_captures_of_this_run_after_the_last_move_pass(self):
        self.make('drag-gate-1.post.raw', 100)
        paths = [self.make(f's{i}.raw', 50 - i) for i in range(4)]
        drag.check_series_fresh(self.run, self.ref, paths)

    def test_a_capture_older_than_the_last_move_is_refused(self):
        paths = [self.make(f's{i}.raw', 200) for i in range(4)]
        self.make('drag-gate-1.post.raw', 100)
        with self.assertRaisesRegex(ValueError, 'older than the last move of this run'):
            drag.check_series_fresh(self.run, self.ref, paths)

    def test_a_capture_outside_the_run_folder_is_refused(self):
        import tempfile
        with tempfile.TemporaryDirectory() as other:
            paths = [self.make(f's{i}.raw', 10, Path(other)) for i in range(4)]
            with self.assertRaisesRegex(ValueError, 'not in the run folder'):
                drag.check_series_fresh(self.run, self.ref, paths)

    def test_a_capture_far_older_than_the_reference_or_from_the_future_is_refused(self):
        os.utime(self.ref, None)
        old = [self.make('old.raw', 3600)]
        with self.assertRaisesRegex(ValueError, '10 minutes older'):
            drag.check_series_fresh(self.run, self.ref, old)
        future = [self.make('future.raw', -3600)]
        with self.assertRaisesRegex(ValueError, 'future'):
            drag.check_series_fresh(self.run, self.ref, future)


@SKIP
class Lone(unittest.TestCase):
    def test_a_plain_glass_cell_between_shocked_runes_passes_the_lightning_test_but_never_one_frame(self):
        """Review 96 round 1 (M): gods-night/b c32 (8 shocked Lights): 4,1 is a glass Water between three of them (lightning 0.31 in 4 corners). The white test, the only one-frame test, finds the
        eight real cells and not this one; the lightning needs a series."""
        raw = SHOTS / 'gods-night/b/c32.ref.raw'
        if not raw.is_file():
            self.skipTest('no c32 frame')
        frame = shock_colour.load(raw)
        self.assertNotIn((4, 1), marks.shocked_named(frame, [(4, 1)]))
        self.assertEqual(len(marks.find_shocked(frame)), 8)


FREE = SHOTS / 'free-1218' if SHOTS else None
FREE_TRUTH = {'a_water': ('Water', ['0,1', '4,1', '5,1', '4,2', '5,2', '3,4']), 'a_fire': ('Fire', ['0,0', '1,0', '1,1', '2,1', '0,2', '5,3', '5,4']),
              'a_wood': ('Wood', ['1,0', '1,1']), 'a_light': ('Light', ['3,0', '3,1', '3,4']), 'a_dark': ('Dark', ['4,1', '1,2'])}


@unittest.skipIf(FREE is None or not (FREE / 'a_dark/s1.png').is_file(), 'free-1218 is not on this machine')
class FreeStageColour(unittest.TestCase):
    """The labelled shocked series of 2026-12-18 (LABELS.md: every rune of the skill colour is shocked; 8 captures per colour, 1.4 to 1.5 s apart by the file times). The reviewer found that the hue votes read the BLUE OF THE
    LIGHTNING (shocked Dark voted Water, shocked Fire voted Heart, Light and Water); the answer needs a confident symbol and the Water band does not vote."""
    @classmethod
    def setUpClass(cls):
        cls.series = {d: [shock_colour.load(FREE / d / f's{i}.png') for i in range(1, 9)] for d in FREE_TRUTH}

    def test_no_wrong_colour_on_any_labelled_series_and_the_full_series_of_eight(self):
        answered = {}
        for d, (truth, cells) in FREE_TRUTH.items():
            for c in cells:
                got = shock_colour.read_series(self.series[d], tuple(map(int, c.split(','))))
                if got['colour']:
                    self.assertEqual(got['colour'], truth, (d, c, got['reason']))
                    answered[(d, c)] = got['colour']
        self.assertEqual(set(answered.values()), {'Water', 'Fire', 'Wood', 'Light', 'Dark'})   # work order 101: every colour answers on some cells (the minimum image of the series), none wrongly
        self.assertIn(('a_wood', '1,0'), answered)

    def test_every_subset_of_four_to_eight_captures_of_the_wood_and_dark_cells_never_answers_wrong(self):
        import itertools
        for d in ('a_wood', 'a_dark', 'a_fire'):
            truth, cells = FREE_TRUTH[d]
            for c in cells[:2]:
                cell = tuple(map(int, c.split(',')))
                for k in range(4, 9, 2):
                    for idx in itertools.islice(itertools.combinations(range(8), k), 0, None, 7):
                        got = shock_colour.read_series([self.series[d][i] for i in idx], cell)
                        self.assertIn(got['colour'], (None, truth), (d, c, idx, got['reason']))

    def test_the_blue_of_the_lightning_is_never_read_as_the_colour(self):
        for cell in ((4, 1), (1, 2)):
            got = shock_colour.read_series(self.series['a_dark'], cell)
            self.assertIn(got['colour'], (None, 'Dark'), got)

    def test_more_than_eight_captures_are_refused_as_no_answer(self):
        long = self.series['a_wood'] + self.series['a_wood'][:2]
        got = shock_colour.read_series(long, (1, 0))
        self.assertIsNone(got['colour'])
        self.assertIn('at most 8', got['reason'])

    def test_a_symbol_that_disagrees_with_the_hue_votes_is_no_answer(self):
        with unittest.mock.patch.object(shock_colour, '_symbol', return_value=('Heart', 0.9, 0.9)):
            got = shock_colour.read_series(self.series['a_wood'], (1, 0))
        self.assertIsNone(got['colour'])
        self.assertIn('is not Heart coloured', got['reason'])   # the symbol says Heart, the ring of the gem is green: the colour box vetoes it
        with unittest.mock.patch.object(shock_colour, '_symbol', return_value=(None, 0.1, 0.0)):
            got = shock_colour.read_series(self.series['a_wood'], (1, 0))
        self.assertIsNone(got['colour'])
        self.assertIn('not confident', got['reason'])

    def test_the_shocked_series_proves_the_labelled_cells_and_no_other_cell(self):
        for d, (truth, cells) in FREE_TRUTH.items():
            cells_t = [tuple(map(int, c.split(','))) for c in cells]
            others = [(x, y) for y in range(5) for x in range(6) if (x, y) not in cells_t]
            result = marks.shocked_series(self.series[d], cells_t + others)
            self.assertEqual(marks.series_proven(result), set(cells_t), d)

if __name__ == '__main__':
    unittest.main()
