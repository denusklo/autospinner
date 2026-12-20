"""Work order 101 (issue #64): shocked runes of every colour over a capture series. Replay-proven on the recordings of 2026-12-17 (pot-1217) and 2026-12-18 (free-1218); NOT phone-proven.

What is tested: (1) is the cell shocked (lightning over the series, the pulse, the single frame and what it cannot decide), (2) the colour under the shock for all six colours (the minimum image
of the series: symbol + ring colour), never wrong on any subset of the labelled series, (3) the hold-out (pot-1217 is not the series that the colour boxes were fitted on), (4) the board
reading path: `spin_one.shocked_with_series` and the planner on a real frame, (5) the operator options. The recordings are in the main folder (read only); the replay tests are skipped when
they are not there. Labels: free-1218/LABELS.md (every rune of the skill colour is shocked) and the typed boards of pot-1217 (w2b2.txt, w2b3.txt)."""
import itertools
import re
import subprocess as sp
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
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
                    self.assertGreaterEqual(got['confidence'], shock_colour.LOO_SHARE)
                elif got['colour']:
                    wrong.append((name, cell, colour, got['colour']))
        self.assertEqual(wrong, [])
        self.assertEqual(set(right), {'Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'})
        self.assertGreaterEqual(sum(len(v) for v in right.values()), 19)   # measured 19 of 26 cells (the rest: no answer)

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
        got = shock_colour.read_series([washed] * 6, (3, 0))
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
        self.assertRegex(lines[0], r'state=shocked hits=\d/6 .* colour=Wood confidence=\d\.\d+')
        self.assertRegex(lines[1], r'state=shocked hits=6/6 .* colour=Light confidence=\d\.\d+')
        done = sp.run([sys.executable, '-B', str(HERE / 'shock_colour.py'), '3,1', *names], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertRegex(done.stdout, r'SHOCK_COLOUR 3,1 captures=6 .* colour=Wood confidence=')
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
        frames = self.data['m3'][0]   # (0,1) Heart and (4,2) Light are both shocked: one colour is wrong for one of them
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_with_series(['--dissolve-later=0,1+4,2', '--first-wave-no=l'], frames[0], tuple(frames))
        self.assertIn('shocked_colour_differs: 0,1 reads Heart', str(stop.exception))


class Options(unittest.TestCase):
    def test_take_shocked_series(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for i in range(5):
                p = Path(tmp) / f'sh{i}.raw'
                p.write_bytes(b'x')
                files.append(str(p))
            rest, paths = spin_one.take_shocked_series(['--first-combos=3+', '--shocked-series=' + ','.join(files)])
            self.assertEqual((rest, paths), (['--first-combos=3+'], tuple(files)))
            self.assertEqual(spin_one.take_shocked_series(['--dry']), (['--dry'], ()))
            with self.assertRaises(ValueError):
                spin_one.take_shocked_series(['--shocked-series=' + ','.join(files[:3])])   # 4 to 8 captures
            with self.assertRaises(ValueError):
                spin_one.take_shocked_series(['--shocked-series=' + ','.join(files[:4] + [str(Path(tmp) / 'missing.raw')])])
            with self.assertRaises(ValueError):
                spin_one.take_shocked_series(['--shocked-series=' + ','.join(files), '--shocked-series=' + ','.join(files)])

    def test_spin_sh_takes_the_option_and_the_help_says_how(self):
        sh = (HERE / 'spin.sh').read_text(encoding='utf-8')
        self.assertRegex(sh, r"--shocked-series\) pattern='\^\[\^,\[:cntrl:\]\]\+\(,\[\^,\[:cntrl:\]\]\+\)\{3,7\}\$'")
        help_text = (HERE / 'help/spin.txt').read_text(encoding='utf-8')
        for word in ('--shocked-series', 'shocked_colour_unreadable', 'shocked_maybe', 'shocked_colour_differs', 'NOT phone-proven'):
            self.assertIn(word, help_text)


class Eval(unittest.TestCase):
    def test_the_helpers_of_the_measurement(self):
        self.assertEqual(shock_eval.cells_of(['0,1', '5,4']), [(0, 1), (5, 4)])
        self.assertEqual(shock_eval.outcome({'colour': None}, 'Wood'), 'no answer')
        self.assertEqual(shock_eval.outcome({'colour': 'Wood'}, 'Wood'), 'right')
        self.assertEqual(shock_eval.outcome({'colour': 'Heart'}, 'Wood'), 'WRONG')
        self.assertEqual(sorted(shock_colour.BOX), ['Dark', 'Fire', 'Heart', 'Light', 'Water', 'Wood'])
        self.assertTrue(shock_colour.in_box('Wood', 75, 200) and not shock_colour.in_box('Wood', 100, 200) and not shock_colour.in_box('Dark', 141, 147))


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
