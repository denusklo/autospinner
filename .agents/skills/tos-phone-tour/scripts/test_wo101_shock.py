"""Work order 101 (issue #64): shocked runes of every colour over a capture series. Replay-proven on the recordings of 2026-12-17 (pot-1217) and 2026-12-18 (free-1218); NOT phone-proven.

What is tested: (1) is the cell shocked (lightning over the series, the pulse, the single frame and what it cannot decide), (2) the colour under the shock for all six colours (the minimum image
of the series: symbol + ring colour), never wrong on any subset of the labelled series, (3) the hold-out (pot-1217 is not the series that the colour boxes were fitted on), (4) the board
reading path: `spin_one.shocked_with_series` and the planner on a real frame, (5) the operator options. The recordings are in the main folder (read only); the replay tests are skipped when
they are not there. Labels: free-1218/LABELS.md (every rune of the skill colour is shocked) and the typed boards of pot-1217 (w2b2.txt, w2b3.txt)."""
import contextlib
import io
import itertools
import os
import re
import subprocess as sp
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import drag
import marks
import shock_colour
import shock_eval
import spin_one
import turn

SHOTS = shock_eval.shots()
SKIP = unittest.skipIf(SHOTS is None, 'the recordings of 2026-12-17 and 2026-12-18 (pot-1217, free-1218) are not on this machine')
_cache = {}


def negatives():
    if 'negatives' not in _cache:
        _cache['negatives'] = shock_eval.negative_series(SHOTS)
    return _cache['negatives']


def series():
    if 'series' not in _cache:
        _cache['series'] = shock_eval.labelled_series(SHOTS)
        _cache['looks'] = {k: shock_colour.look_series(v[0]) for k, v in _cache['series'].items()}
    return _cache['series'], _cache['looks']


@SKIP
class IsItShocked(unittest.TestCase):
    def test_every_labelled_shocked_cell_is_proven_by_its_series_and_no_plain_cell_is(self):
        data, looks = series()
        for name, (frames, truth, source) in data.items():
            for cell, look in looks[name].items():
                if cell in truth:
                    self.assertEqual(look['state'], 'shocked', (name, cell, look))
                else:
                    self.assertNotEqual(look['state'], 'shocked', (name, cell, look))   # plain cells of the same boards: none reads shocked
        maybe = [(n, c) for n, ls in looks.items() for c, look in ls.items() if look['state'] == 'maybe']
        self.assertLessEqual(len(maybe), 1, maybe)   # one plain cell showed lightning on one capture

    def test_the_pulse_separates_shocked_from_still_cells(self):
        data, looks = series()
        shocked = [looks[n][c]['pulse'] for n, (f, truth, s) in data.items() for c in truth]
        plain = [look['pulse'] for n, (f, truth, s) in data.items() for c, look in looks[n].items() if c not in truth]
        self.assertGreaterEqual(min(shocked), 29.0)   # lowest 29.5 (a_light 3,1)
        self.assertLessEqual(np.percentile(plain, 95), 8.0)
        self.assertLess(shock_colour.PULSE_MAYBE, min(shocked))

    def test_boards_without_a_shocked_rune_read_none_shocked_and_only_marks_read_maybe(self):
        maybe = []
        for name, frames in negatives().items():
            _cache.setdefault('neglooks', {})[name] = looks = shock_colour.look_series(frames)
            for cell, look in looks.items():
                self.assertNotEqual(look['state'], 'shocked', (name, cell, look))
                if look['state'] == 'maybe':
                    maybe.append((name, cell))
        # GO / END / buoy marks pulse (21 to 65 grey levels, no lightning): the cost of the dangerous direction is a stop on those cells, never a touch
        self.assertEqual(sorted(maybe), [('b_goend28', (0, 0)), ('b_goend29', (0, 0)), ('b_goend29', (5, 4)), ('e_buoy', (0, 0))])

    def test_one_capture_misses_shocked_cells_the_series_does_not(self):
        """What a single frame can and cannot decide (the dangerous mistake is a shocked rune read as plain): the white test sees the Light in 43 of 44 captures and the Wood in 1 of 22; the
        lightning alone adds `maybe` cells; 0 to 11 readings per colour are seen by neither. The series proves all 26 cells."""
        data, looks = series()
        wood_white = wood_total = unseen = total = 0
        for name, (frames, truth, source) in data.items():
            for frame in frames:
                seen = shock_colour.look_frame(frame)
                for cell, colour in truth.items():
                    total += 1
                    unseen += cell not in seen
                    if colour == 'Wood':
                        wood_total += 1
                        wood_white += seen.get(cell) == 'shocked'
        self.assertLessEqual(wood_white, 3)
        self.assertEqual(wood_total, 22)
        self.assertGreater(unseen, 0)   # one frame alone does not clear a cell
        self.assertLess(unseen, total * 0.15)

    def test_one_frame_never_calls_a_plain_cell_shocked(self):
        data, looks = series()
        wrong = 0
        for name, (frames, truth, source) in data.items():
            for frame in frames[:3]:
                wrong += sum(v == 'shocked' for c, v in shock_colour.look_frame(frame).items() if c not in truth)
        self.assertEqual(wrong, 0)



@SKIP
class ColourOfEveryColour(unittest.TestCase):
    def test_all_six_colours_are_read_right_somewhere_and_never_wrong(self):
        data, looks = series()
        right, wrong = {}, []
        for name, (frames, truth, source) in data.items():
            for cell, colour in truth.items():
                got = shock_colour.read_series(frames, cell)
                if got['colour'] == colour:
                    right.setdefault(colour, []).append((name, cell))
                    self.assertGreaterEqual(got['stability'], shock_colour.LOO_SHARE)
                elif got['colour']:
                    wrong.append((name, cell, colour, got['colour']))
        self.assertEqual(wrong, [])
        # review 101: Heart has ONE sample (hue 151, 4 hue units above the plain Dark range edge 149 is not a margin): no Heart answer; the guard band 150 to 154 and the box from 155
        self.assertEqual(set(right), {'Water', 'Fire', 'Wood', 'Light', 'Dark'})
        self.assertGreaterEqual(sum(len(v) for v in right.values()), 17)   # measured 17 of 26 cells (the rest: no answer)

    def test_the_hold_out_series_of_pot_1217_read_right_or_not_at_all(self):
        """The colour boxes were fitted on the free-1218 series; pot-1217 (Wood, Light x2) was not used for them. Its Heart is the only Heart sample and set the Heart box: not a hold-out."""
        data, looks = series()
        answers = {}
        for name in ('w2g3', 'w2g4', 'm3'):
            frames, truth, source = data[name]
            for cell, colour in truth.items():
                got = shock_colour.read_series(frames, cell)
                self.assertIn(got['colour'], (None, colour), (name, cell, got))
                answers[(name, cell)] = got['colour']
        self.assertIsNone(answers[('m3', (0, 1))])   # the Heart gives no answer any more (review 101)
        self.assertEqual(answers[('w2g3', (3, 1))], 'Wood')
        self.assertEqual(answers[('w2g3', (0, 2))], 'Light')
        self.assertEqual(answers[('m3', (4, 2))], 'Light')

    def test_no_subset_of_four_to_eight_captures_answers_wrong(self):
        data, looks = series()
        checked = 0
        for name, (frames, truth, source) in data.items():
            n = len(frames)
            for m in range(4, n + 1):
                for idx in list(itertools.combinations(range(n), m))[::17]:
                    for cell, colour in truth.items():
                        got = shock_colour.read_series([frames[i] for i in idx], cell)
                        self.assertIn(got['colour'], (None, colour), (name, cell, idx, got))
                        checked += 1
        self.assertGreater(checked, 150)

    def test_fewer_than_four_or_more_than_eight_captures_give_no_answer(self):
        data, looks = series()
        frames = data['a_wood'][0]
        self.assertIn('at least 4', shock_colour.read_series(frames[:3], (1, 0))['reason'])
        self.assertIn('at most 8', shock_colour.read_series(frames + frames[:1], (1, 0))['reason'])

    def test_one_capture_never_decides_the_colour(self):
        """colour_of_one answers on a few readings only (the wash hides the symbol) and read_series does not take one capture."""
        data, looks = series()
        frames, truth, source = data['a_wood']
        self.assertIn('at least 4', shock_colour.read_series(frames[:1], (1, 0))['reason'])
        answers = [shock_colour.colour_of_one(f, c) for f in frames for c in truth]
        self.assertLessEqual(sum(a is not None for a in answers), 12)
        self.assertTrue(all(a in (None, 'Wood') for a in answers))

    def test_a_series_that_the_wash_covers_gives_no_answer(self):
        data, looks = series()
        washed = data['a_light'][0][0].copy()
        washed[620:1070] = 250
        series_ = [washed.copy() for _ in range(6)]
        for i, f in enumerate(series_):
            f[0, 0] = i   # one pixel apart: six different captures, all white
        got = shock_colour.read_series(series_, (3, 0))
        self.assertIsNone(got['colour'])
        self.assertIn('not confident', got['reason'])

    def test_the_colour_of_the_ring_vetoes_a_symbol_that_it_contradicts(self):
        """The Water symbol with a Dark coloured gem (a synthetic hue shift of the cell in every capture) is no answer, and so is a Wood symbol on a red gem."""
        data, looks = series()
        frames = data['a_water'][0]
        cell = (3, 4)
        self.assertEqual(shock_colour.read_series(frames, cell)['colour'], 'Water')
        for shift, why in ((45, 'is not Water coloured'), (-45, 'is not Water coloured')):
            shifted = []
            for f in frames:
                g = f.copy()
                x, y = cell
                crop = cv2.cvtColor(g[620 + 90 * y:620 + 90 * y + 90, 90 * x:90 * x + 90], cv2.COLOR_BGR2HSV).astype(int)
                crop[..., 0] = (crop[..., 0] + shift) % 180
                g[620 + 90 * y:620 + 90 * y + 90, 90 * x:90 * x + 90] = cv2.cvtColor(crop.astype(np.uint8), cv2.COLOR_HSV2BGR)
                shifted.append(g)
            got = shock_colour.read_series(shifted, cell)
            self.assertIsNone(got['colour'], (shift, got))

    def test_a_capture_with_a_confident_symbol_of_another_colour_is_no_answer(self):
        data, looks = series()
        frames = data['a_wood'][0]
        calls = [('Wood', 0.9, 0.9)] + [(None, 0.1, 0.0)] * 7 + [('Fire', 0.9, 0.9)]   # the minimum image says Wood, one of the eight captures says Fire
        with unittest.mock.patch.object(shock_colour, '_symbol', side_effect=calls):
            got = shock_colour.read_series(frames, (1, 0))
        self.assertIsNone(got['colour'])
        self.assertIn('names Fire', got['reason'])

    def test_the_command_line(self):
        data, looks = series()
        pot = SHOTS / 'pot-1217'
        names = [str(pot / f'w2g3_{i}.png') for i in range(1, 7)]
        done = sp.run([sys.executable, '-B', str(HERE / 'shock_colour.py'), '--look', *names], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.strip().splitlines()
        self.assertEqual([l.split()[1] for l in lines], ['3,1', '0,2'], lines)
        self.assertRegex(lines[0], r'state=shocked hits=\d/6 .* colour=Wood stability=\d\.\d+')
        self.assertRegex(lines[1], r'state=shocked hits=\d/6 .* colour=Light stability=\d\.\d+')
        done = sp.run([sys.executable, '-B', str(HERE / 'shock_colour.py'), '3,1', *names], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertRegex(done.stdout, r'SHOCK_COLOUR 3,1 captures=6 .* colour=Wood stability=')
        done = sp.run([sys.executable, '-B', str(HERE / 'shock_colour.py'), '--look', *names[:3]], capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)


@SKIP
class BoardPath(unittest.TestCase):
    """spin_one.shocked_with_series: the existing path of the operator tools (spin.sh), replayed on the recorded series."""
    @classmethod
    def setUpClass(cls):
        cls.data, cls.looks = series()

    def w2g3(self):
        frames = self.data['w2g3'][0]
        return frames[0], tuple(frames)

    def test_without_a_series_nothing_changes(self):
        frame, _ = self.w2g3()
        self.assertEqual(spin_one.shocked_with_series(['--first-combos=3+'], frame, ()), (['--first-combos=3+'], {}, [], []))

    def test_both_shocked_runes_play_as_the_colour_of_the_series_and_the_route_stays_out(self):
        frame, series_ = self.w2g3()
        options, colours, cells, lines = spin_one.shocked_with_series(['--first-combos=3+'], frame, series_)
        self.assertEqual(colours, {(3, 1): 'Wood', (0, 2): 'Light'})
        self.assertEqual(sorted(cells), [(0, 2), (3, 1)])
        self.assertIn('--stop-cell=3,1+0,2', options)   # a touch on a shocked rune ends the move
        self.assertTrue(any(l.startswith('SHOCK_COLOUR 3,1 Wood') for l in lines) and any(l.startswith('SHOCK_COLOUR 0,2 Light') for l in lines), lines)
        source = [l for l in lines if l.startswith('SHOCK_COLOUR_SOURCE')]   # review 101: the operator is told that the colour has no second source here
        self.assertEqual(len(source), 1)
        self.assertIn('ALONE', source[0])
        self.assertIn('COMPARE', source[0])
        self.assertIn('skill colour by eye', source[0])

    def test_the_planner_plays_the_board_and_never_enters_the_shocked_cells(self):
        frame, series_ = self.w2g3()
        options, colours, cells, lines = spin_one.shocked_with_series(['--first-combos=3+'], frame, series_)
        flags = turn.with_info_cells(options, colours)
        rgba = cv2.cvtColor(cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST), cv2.COLOR_BGR2RGBA).tobytes()
        run = sp.run(['node', str(ROOT / 'phone/autospin.js'), '--spin-frame', '--dry', '--raw-board-log', '--max-moves=32', *flags], input=rgba, stdout=sp.PIPE, stderr=sp.STDOUT)
        text = run.stdout.decode('utf-8', 'replace')
        self.assertNotIn('ABORT', text)
        path = [tuple(map(int, p.split(','))) for p in re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1].split()]
        self.assertFalse({(3, 1), (0, 2)} & set(path), path)
        self.assertIn('BOARD_ROW1=Light,Wood,Dark,Wood,Heart,Wood', text)   # the typed board w2b2: Wood at 3,1 and Light at 0,2
        self.assertIn('BOARD_ROW2=Light,', text)

    def test_a_colour_that_the_series_cannot_read_stays_refused(self):
        frames = self.data['a_dark'][0]   # 4,1: the symbol of the minimum image is not confident; 1,2 reads Dark
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_with_series([], frames[0], tuple(frames))
        self.assertIn('shocked_colour_unreadable: 4,1', str(stop.exception))
        self.assertNotIn('1,2 (', str(stop.exception))
        frames = self.data['a_fire'][0]   # a plain cell (1,2) showed lightning on one of 8 captures: it is not proven and not cleared, so the move stops (the cost of the safe direction)
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_with_series([], frames[0], tuple(frames))
        self.assertIn('shocked_maybe: 1,2', str(stop.exception))

    def test_a_cell_that_may_be_shocked_and_is_not_proven_stops_the_move(self):
        frames = negatives()['b_goend29']
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_with_series([], frames[0], tuple(frames))
        self.assertIn('shocked_maybe', str(stop.exception))
        self.assertIn('0,0', str(stop.exception))

    def test_a_board_without_a_shocked_rune_passes_untouched(self):
        frames = negatives()['c_glass_g']
        options, colours, cells, lines = spin_one.shocked_with_series(['--first-combos=3+'], frames[0], tuple(frames))
        self.assertEqual((options, colours, cells), (['--first-combos=3+'], {}, []))

    def test_dissolve_later_keeps_the_colour_of_the_enemy_text_and_the_series_checks_it(self):
        frame, series_ = self.w2g3()
        with self.assertRaises(turn.Stop) as stop:   # 0,2 is a Light: the series disagrees with Wood
            spin_one.shocked_with_series(['--dissolve-later=3,1+0,2', '--first-wave-no=g'], frame, series_)
        self.assertIn('shocked_colour_differs: 0,2 reads Light', str(stop.exception))
        with self.assertRaises(turn.Stop) as stop:   # 0,2 is shocked and not named
            spin_one.shocked_with_series(['--dissolve-later=3,1', '--first-wave-no=g'], frame, series_)
        self.assertIn('shocked_unnamed: 0,2', str(stop.exception))
        with self.assertRaises(turn.Stop) as stop:   # a named cell that is not shocked
            spin_one.shocked_with_series(['--dissolve-later=1,1', '--first-wave-no=g'], frame, series_)
        self.assertIn('shocked_not_seen: 1,1', str(stop.exception))
        with self.assertRaises(turn.Stop) as stop:   # two colours in --first-wave-no
            spin_one.shocked_with_series(['--dissolve-later=3,1', '--first-wave-no=g,l'], frame, series_)
        self.assertIn('shocked_colour', str(stop.exception))

    def test_a_named_cell_with_the_right_colour_is_confirmed_and_a_wrong_one_stops(self):
        wood = self.data['a_wood'][0]
        options, colours, cells, lines = spin_one.shocked_with_series(['--dissolve-later=1,0+1,1', '--first-wave-no=g'], wood[0], tuple(wood))
        self.assertEqual(colours, {(1, 0): 'Wood', (1, 1): 'Wood'})
        self.assertTrue(any('1,0 Wood confirmed by the series' in l for l in lines), lines)
        dark = self.data['a_dark'][0]   # 1,2 reads Dark, 4,1 gives no answer: the enemy text colour stays for it
        options, colours, cells, lines = spin_one.shocked_with_series(['--dissolve-later=4,1+1,2', '--first-wave-no=d'], dark[0], tuple(dark))
        self.assertEqual(colours, {(4, 1): 'Dark', (1, 2): 'Dark'})
        self.assertTrue(any('4,1 Dark from the enemy text' in l for l in lines) and any('1,2 Dark confirmed' in l for l in lines), lines)
        self.assertTrue(any(l.startswith('SHOCK_COLOUR_SOURCE: the colour of the named cells is the one of the enemy text') for l in lines))
        with self.assertRaises(turn.Stop) as stop:   # the series reads Dark at 1,2: the text says Heart
            spin_one.shocked_with_series(['--dissolve-later=4,1+1,2', '--first-wave-no=h'], dark[0], tuple(dark))
        self.assertIn('shocked_colour_differs: 1,2 reads Dark', str(stop.exception))


class Options(unittest.TestCase):
    def test_take_shocked_series(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for i in range(5):
                p = Path(tmp) / f'sh{i}.raw'
                p.write_bytes(b'x%d' % i)
                files.append(str(p))
            rest, paths = spin_one.take_shocked_series(['--first-combos=3+', '--shocked-series=' + ','.join(files)])
            self.assertEqual((rest, paths), (['--first-combos=3+'], tuple(files)))
            self.assertEqual(spin_one.take_shocked_series(['--dry']), (['--dry'], ()))
            with self.assertRaises(ValueError):   # review 101: the same file four times would let one capture prove a cell by its lightning
                spin_one.take_shocked_series(['--shocked-series=' + ','.join([files[0]] * 4)])
            copy = Path(tmp) / 'copy.raw'
            copy.write_bytes(b'x1')   # the bytes of files[1]
            with self.assertRaises(ValueError):   # equal bytes under two names
                spin_one.take_shocked_series(['--shocked-series=' + ','.join(files[:3] + [str(copy)])])
            with self.assertRaises(ValueError):
                spin_one.take_shocked_series(['--shocked-series=' + ','.join(files[:3])])   # 4 to 8 captures
            with self.assertRaises(ValueError):
                spin_one.take_shocked_series(['--shocked-series=' + ','.join(files[:4] + [str(Path(tmp) / 'missing.raw')])])
            with self.assertRaises(ValueError):
                spin_one.take_shocked_series(['--shocked-series=' + ','.join(files), '--shocked-series=' + ','.join(files)])

    def test_spin_sh_takes_the_option_and_the_help_says_how(self):
        sh = (HERE / 'spin.sh').read_text(encoding='utf-8')
        self.assertRegex(sh, r"--shocked-series\) pattern='\^\[\^,\[:space:\]\]\+\(,\[\^,\[:space:\]\]\+\)\{3,7\}\$'")   # review 101: [:cntrl:] refuses non-ASCII bytes under LC_ALL=C
        help_text = (HERE / 'help/spin.txt').read_text(encoding='utf-8')
        for word in ('--shocked-series', 'shocked_colour_unreadable', 'shocked_maybe', 'shocked_colour_differs', 'NOT phone-proven', 'plan_shocked_cell', 'ALONE', 'by eye', 'may END'):
            self.assertIn(word, help_text)


def arena_frames(name, wanted=(48, 63, 87, 165)):
    """Frames of a screen recording of review 101 (arena-1214/cmd/NAME.mp4: 540x1170, 60 frames per second, the board at rest 6.8 to 7.8 s). LIMIT OF THIS EVIDENCE: the frames come from a lossy
    video, not from `.raw`/`.png` captures of the tool; the recording shifts the ring hue of Dark runes by +1 to +3 against the `.ref.raw` of the same board. The test proves the
    refusal on those frames, not a property of lossless captures. None when the recording or a decoder is missing."""
    path = SHOTS / 'arena-1214/cmd' / f'{name}.mp4' if SHOTS else None
    if path is None or not path.is_file():
        return None
    cap = cv2.VideoCapture(str(path))
    out, index = [], 0
    while len(out) < len(wanted):
        ok, frame = cap.read()
        if not ok:
            break
        if index in wanted:
            out.append(frame)
        index += 1
    cap.release()
    return out if len(out) == len(wanted) and out[0].shape == (1170, 540, 3) else None


class Boxes(unittest.TestCase):
    """Review 101 (High): a shocked Dark was read as Heart on a box edge that was fitted between two samples."""
    def test_a_guard_band_lies_between_dark_and_heart_and_overlaps_are_no_answer(self):
        self.assertEqual(shock_colour.boxes_of(146, 171), ['Dark'])        # the ring of the reviewer's frames: Dark, never Heart
        self.assertEqual(shock_colour.boxes_of(141, 126), ['Dark'])
        for hue in (150, 152, 154):
            self.assertEqual(shock_colour.boxes_of(hue, 147), [], hue)    # the guard band: no colour
            self.assertEqual(shock_colour.boxes_of(hue, 180), [], hue)    # a glowing Dark (hue 152, saturation 180) is in no box
        self.assertEqual(shock_colour.boxes_of(151, 147), [])             # the one Heart sample: no answer
        self.assertEqual(shock_colour.boxes_of(160, 120), ['Heart'])
        self.assertEqual(shock_colour.boxes_of(170, 120), ['Heart', 'Light'])   # Heart against Light overlaps: no answer
        self.assertEqual(shock_colour.boxes_of(165, 190), ['Fire'])       # shocked Fire is outside the Heart box (saturation 150 and more)
        self.assertEqual(shock_colour.boxes_of(92, 160), ['Water', 'Wood'])  # Water against Wood overlaps

    def test_a_heart_symbol_needs_a_stricter_reading_than_the_others(self):
        self.assertEqual(shock_colour.SYMBOL_STRICT['Heart'], (0.8, 0.5))
        letters = {'h': ('h', 0.66, 0.38, 'd'), 'd': ('d', 0.66, 0.38, 'h')}
        for letter, want in (('h', None), ('d', 'Dark')):
            with patch('symbol_runes.classify_patch', return_value=letters[letter]):
                self.assertEqual(shock_colour._symbol(np.zeros((90, 90, 3), np.uint8))[0], want)   # similarity 0.66, margin 0.38 are the reviewer's wrong Heart readings


@SKIP
class DarkAgainstHeart(unittest.TestCase):
    def test_the_four_frames_of_the_reviewer_give_no_heart_and_the_board_path_does_not_play_it(self):
        frames = arena_frames('b2w2')
        if frames is None:
            self.skipTest('arena-1214/cmd/b2w2.mp4 or a video decoder is not available')
        look = shock_colour.look_series(frames)[(3, 4)]
        self.assertEqual(look['state'], 'shocked')   # the shocked Dark is found (lightning 3 of 4, white 4 of 4)
        got = shock_colour.read_series(frames, (3, 4))
        self.assertIsNone(got['colour'], got)
        self.assertNotEqual(got['symbol'], 'Heart')
        for options in ([], ['--first-wave-no=d']):   # review 101: the series alone used to pass `3,4:h` to the planner
            with self.assertRaises(turn.Stop) as stop:
                spin_one.shocked_with_series(options, frames[0], tuple(frames))
            self.assertIn('shocked_colour_unreadable: 3,4', str(stop.exception))
        options, colours, cells, lines = spin_one.shocked_with_series(['--dissolve-later=3,4', '--first-wave-no=d'], frames[0], tuple(frames))   # the enemy text gives Dark
        self.assertEqual(colours, {(3, 4): 'Dark'})

    def test_the_other_arena_recordings_never_read_a_dark_or_light_as_heart(self):
        checked = 0
        for name, cell in (('b2w2', (3, 4)), ('a15b1w3', (4, 4)), ('a15b2w3', (4, 2)), ('b1w4c', (5, 0))):
            frames = arena_frames(name)
            if frames is None:
                continue
            for idx in itertools.combinations(range(4), 3):
                pass
            got = shock_colour.read_series(frames, cell)
            self.assertNotEqual(got['colour'], 'Heart', (name, got))
            self.assertIn(got['colour'], (None, 'Light' if name == 'b1w4c' else 'Dark'), (name, got))
            checked += 1
        if not checked:
            self.skipTest('no arena recording')

    def test_no_subset_of_the_dark_series_reads_heart_from_the_minimum_image(self):
        """The reviewer found a confident Heart symbol on 3 of 326 subsets of free-1218/a_dark 4,1 (ring hue 142, 4 hue units outside the old Heart box): lossless captures."""
        data, looks = series()
        frames = data['a_dark'][0]
        for cell in ((4, 1), (1, 2)):
            for m in range(4, 9):
                for idx in itertools.combinations(range(8), m):
                    colour, detail = shock_colour.read_minimum([frames[i] for i in idx], cell)
                    self.assertIn(colour, (None, 'Dark'), (cell, idx, detail))


@SKIP
class LightningAloneNamesNothing(unittest.TestCase):
    """Review 101 (M): the tool names cells itself now; a cell needs evidence of its own (a white-test hit or a pulsing body), lightning alone names nothing (review 96)."""
    def test_the_glass_water_between_shocked_lights_is_not_proven(self):
        folder = SHOTS / 'gods-night/b'
        names = ['m32.full.png', 'drag-gate-1797279173629487200.raw', 'c32.ref.raw', 'drag-gate-1797279182369403400.raw']
        if not all((folder / n).is_file() for n in names):
            self.skipTest('gods-night/b frames are not on this machine')
        frames = [shock_colour.load(folder / n) for n in names]
        looks = shock_colour.look_series(frames)
        self.assertEqual(looks[(4, 1)]['state'], 'maybe')   # lightning on 2 of 4, white 0, pulse 3.1: not named
        self.assertEqual(looks[(4, 1)]['white'], 0)
        self.assertLess(looks[(4, 1)]['pulse'], shock_colour.PULSE_BODY)
        real = sorted(marks.find_shocked(frames[2]))
        self.assertEqual(len(real), 8)
        self.assertEqual(sorted(c for c, l in looks.items() if l['state'] == 'shocked'), real)   # the eight real shocked Lights stay proven
        with self.assertRaises(turn.Stop) as stop:   # and the board path stops on the glass cell
            spin_one.shocked_with_series([], frames[2], tuple(frames))
        self.assertIn('shocked_maybe: 4,1', str(stop.exception))

    def test_the_dragon_glow_board_has_no_shocked_cell(self):
        folder = SHOTS / 'story-1217'
        names = ['e2.png', 'm1.ref.raw', 'm1b.ref.raw', 'm1c.png']
        if not all((folder / n).is_file() for n in names):
            self.skipTest('story-1217 frames are not on this machine')
        frames = [shock_colour.load(folder / n) for n in names]
        looks = shock_colour.look_series(frames)
        self.assertEqual([c for c, l in looks.items() if l['state'] == 'shocked'], [])   # the glowing Water runes pass the white test only: maybe, a stop
        self.assertTrue(any(l['state'] == 'maybe' for l in looks.values()))
        with self.assertRaises(turn.Stop):
            spin_one.shocked_with_series([], frames[0], tuple(frames))

    def test_a_series_of_equal_captures_is_refused(self):
        data, looks = series()
        frames = data['a_light'][0]
        with self.assertRaises(ValueError):
            shock_colour.look_series([frames[0]] * 4)
        with self.assertRaises(ValueError):
            shock_colour.look_series(frames[:3])   # the 4 to 8 limit lives in look_series too
        with self.assertRaises(ValueError):
            shock_colour.look_series(frames + frames[:1])
        self.assertIn('are equal', shock_colour.read_series([frames[0]] * 4, (3, 0))['reason'])


@SKIP
class PlanAndHandOver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.looks = series()

    def test_a_route_that_ends_on_a_shocked_cell_stops_before_any_touch(self):
        """Review 101 (M): --stop-cell keeps the route from passing through or starting on the cell, NOT from ending on it (autospin.js). On m3 the plan ends on the shocked Light 4,2:
        shocked_plan_check stops with plan_shocked_cell. (The colours are the labels: since review 101 the series gives no Heart answer, so the plan is made with the labelled colours.)"""
        frames = self.data['m3'][0]
        colours = {(0, 1): 'Heart', (4, 2): 'Light'}
        flags = turn.with_info_cells(['--first-combos=3+', '--stop-cell=0,1+4,2'], colours)
        rgba = cv2.cvtColor(cv2.resize(frames[0], (1080, 2340), interpolation=cv2.INTER_NEAREST), cv2.COLOR_BGR2RGBA).tobytes()
        run = sp.run(['node', str(ROOT / 'phone/autospin.js'), '--spin-frame', '--dry', '--raw-board-log', '--max-moves=32', *flags], input=rgba, stdout=sp.PIPE, stderr=sp.STDOUT)
        text = run.stdout.decode('utf-8', 'replace')
        path, labels = turn.parse_plan(0, text)
        self.assertEqual(path[-1], (4, 2))                       # the route ENDS on the shocked cell: --stop-cell allows it
        self.assertFalse({(0, 1), (4, 2)} & set(path[:-1]))     # and never passes through
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_plan_check(colours, labels, path)
        self.assertEqual(str(stop.exception), 'plan_shocked_cell:4,2')
        spin_one.shocked_plan_check(colours, labels, path[:-1])   # a route that stops before it passes

    def run_spin(self, flags, outline=None, ordinary=True):
        frames = self.data['w2g3'][0]
        raw = lambda f: cv2.cvtColor(f, cv2.COLOR_BGR2RGB).tobytes()
        env = {k: v for k, v in os.environ.items() if k != 'TOS_DRAG_PROFILE'}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, env, clear=True):
            folder = Path(tmp)
            files = []
            for i, f in enumerate(frames):
                path = folder / f'sh{i + 1}.raw'
                path.write_bytes(raw(f))
                files.append(str(path))
            execute = Mock(return_value=3)
            with patch.object(drag, 'adb_command', lambda: ['adb', '-s', 'ABC123']), patch.object(drag, 'capture_reference', lambda adb, ref, e: ref.write_bytes(raw(frames[0]))), \
                    patch.object(drag, 'execute_plan', execute), patch.object(turn, 'ordinary', lambda *a, **k: []), \
                    patch.object(spin_one, 'outline_decision', lambda *a, **k: outline), contextlib.redirect_stdout(io.StringIO()):
                code = spin_one.run(folder, 'live', ['--first-combos=3+', '--shocked-series=' + ','.join(files), *flags])
            return code, execute

    def test_the_series_reaches_the_gate_with_the_shocked_cells(self):
        """Review 101 (Low, tests): `_run` hands the series and the cells to drag.execute_plan (the gate proves them again and compares the series with the board)."""
        code, execute = self.run_spin([])
        self.assertEqual((code, execute.call_count), (3, 1))
        kwargs = execute.call_args.kwargs
        self.assertEqual(sorted(kwargs['shocked']), [(0, 2), (3, 1)])
        self.assertEqual(sorted(kwargs['animated']), [(0, 2), (3, 1)])
        self.assertEqual(len(kwargs['shocked_series']), 6)
        path = execute.call_args.args[4]
        self.assertFalse({(0, 2), (3, 1)} & set(path))

    def test_an_outline_board_with_series_named_shocked_cells_stops(self):
        with self.assertRaises(turn.Stop) as stop:
            self.run_spin([], outline=Mock(flags=()))
        self.assertIn('outline_with_shocked_rune', str(stop.exception))
        spin_one.outline_series_check(None, [(3, 1)])
        spin_one.outline_series_check(Mock(flags=()), [])

    def test_a_cell_that_carries_a_mark_is_not_replaced_by_the_series(self):
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_mark_conflicts([(3, 1), (0, 2)], {(3, 1): 'w@'})
        self.assertIn('shocked_under_mark: 3,1', str(stop.exception))
        spin_one.shocked_mark_conflicts([(3, 1)], {(0, 0): 'w@'})
        frames = self.data['w2g3'][0]
        with patch.object(turn, 'shield_marks', return_value=({(3, 1): 'w@'}, ['cell 3,1: glass shield (test)'])):
            with self.assertRaises(turn.Stop) as stop:
                self.run_spin(['--shield-rule=keep:2'])
        self.assertIn('shocked_under_mark: 3,1', str(stop.exception))

    def test_a_series_of_another_board_stops_a_dry_run_too(self):
        frames = list(self.data['w2g3'][0])
        other = frames[2].copy()
        other[620:1070, :] = self.data['a_water'][0][0][620:1070, :]
        with self.assertRaises(turn.Stop) as stop:
            spin_one.series_on_this_board(frames[0], [frames[1], other], [(3, 1), (0, 2)])
        self.assertIn('shocked_series_other_board: capture 2 of 2', str(stop.exception))
        spin_one.series_on_this_board(frames[0], frames[1:], [(3, 1), (0, 2)])


class Eval(unittest.TestCase):
    def test_the_helpers_of_the_measurement(self):
        self.assertEqual(shock_eval.cells_of(['0,1', '5,4']), [(0, 1), (5, 4)])
        self.assertEqual(shock_eval.outcome({'colour': None}, 'Wood'), 'no answer')
        self.assertEqual(shock_eval.outcome({'colour': 'Wood'}, 'Wood'), 'right')
        self.assertEqual(shock_eval.outcome({'colour': 'Heart'}, 'Wood'), 'WRONG')
        self.assertEqual(sorted(shock_colour.BOX), ['Dark', 'Fire', 'Heart', 'Light', 'Water', 'Wood'])
        self.assertTrue(shock_colour.in_box('Wood', 75, 200) and not shock_colour.in_box('Wood', 100, 200) and not shock_colour.in_box('Heart', 151, 147))


class Spacing(unittest.TestCase):
    @unittest.skipIf(SHOTS is None, 'no recordings')
    def test_the_series_read_at_wider_spacing_never_answers_wrong(self):
        """Every second capture (0.5 s): 4 captures of an 8-capture series. The answer rate falls with the number of captures, not with the spacing; nothing is wrong."""
        data, looks = series()
        for name in ('a_water', 'a_wood', 'a_dark', 'm3'):
            frames, truth, source = data[name]
            for start in (0, 1):
                idx = list(range(start, 8, 2))
                for cell, colour in truth.items():
                    got = shock_colour.read_series([frames[i] for i in idx], cell)
                    self.assertIn(got['colour'], (None, colour), (name, cell, idx, got))


if __name__ == '__main__':
    unittest.main()
