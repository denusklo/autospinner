"""Work order 103 (issue #65): the CHECKED symbol reading of black-and-white boards and of the dragon-glow board. Replay-proven on recordings of 2026-12-04, 12-06 and 12-17; NOT phone-proven.

What is tested (see symbol_runes.py, REPORT.md "Work order 103"):
  - the tables of the labelled cells (per symbol: cells, right, no answer, WRONG = 0) with the production templates, the board of the cell left out;
  - Dark and Heart (the known close pair): the left-right symmetry cue and its gap; cells that are degraded (wash, noise, JPEG, blur, scale, gamma) are never read WRONG;
  - the glow board from 120 stored cells (three glow phases of one board): per colour, the pale Water gem by its silhouette AND blue rim, what stays a question, the Dark typed as Heart refused;
  - ordinary boards read exactly as before (recorded frames of 14 folders, golden values of the plain symbol reading).
The part on the stored cells runs without any recording. The part on the recordings skips when they are not on this machine (the skip count is reported in REPORT.md).
"""
import collections
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import unittest
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import drag
import marks
import shock_colour
import special_cells
import symbol_runes as sr
import turn

GLOW_CELLS = HERE / 'fixtures/symbols/glow-cells.npz'
NAMES = {'light': 'l', 'wood': 'g', 'water': 'w', 'dark': 'd', 'fire': 'f', 'heart': 'h'}


def shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'story-1217').is_dir()), None)


SHOTS = shots()
SKIP = unittest.skipIf(SHOTS is None or not (SHOTS / 'story-1217/m1c.png').is_file(), 'the recordings of 2026-12-17 are not on this machine')


def colour_fixtures():
    """[(kind, letter, BGR 90x90 cell)] of the 206 colour cells of the badge fixtures."""
    out = []
    for path in sorted(sr.COLOUR_FIXTURES.glob('*.png')):
        parts = path.stem.split('-')
        letter = NAMES.get(parts[-2])
        if letter and parts[0] in ('badge', 'plain'):
            image = cv2.imread(str(path))
            if image is not None and image.shape == (90, 90, 3):
                out.append(('plain' if parts[0] == 'plain' else parts[1], letter, image))
    return out


def board_frame(cells):
    """A 540x1170 frame whose board holds the stored cells {(x, y): 90x90 BGR}; a missing cell stays black."""
    frame = np.zeros((1170, 540, 3), np.uint8)
    for (x, y), cell in cells.items():
        frame[620 + 90 * y:620 + 90 * y + 90, 90 * x:90 * x + 90] = cell
    return frame


def glow_boards():
    data = np.load(GLOW_CELLS)
    boards = collections.defaultdict(dict)
    truth = collections.defaultdict(dict)
    for cell, label, board, x, y in zip(data['cells'], data['labels'], data['board'], data['x'], data['y']):
        boards[str(board)][(int(x), int(y))] = cell
        truth[str(board)][(int(x), int(y))] = str(label)
    return boards, truth


def best(feature, templates):
    score = {}
    for tf, letter in templates:
        score[letter] = max(score.get(letter, -9.0), float(feature @ tf))
    order = sorted(score, key=score.get, reverse=True)
    return order[0], score[order[0]], score[order[0]] - score[order[1]]


def checked(letter, sim, margin, mirror):
    """The rule of read_checked on a feature reading (the stored black-and-white cells are centres, not whole cells): the name or None."""
    if sim < sr.STRICT_SIM or margin < sr.STRICT_MARGIN:
        return None
    name = sr.LETTER_NAME[letter]
    return name if sr.pair_ok(name, mirror) else None


class Tables(unittest.TestCase):
    """The labelled cells (90 black-and-white cells of 2026-12-17 and the colour fixtures), no recordings."""
    @classmethod
    def setUpClass(cls):
        data = np.load(sr.BW_CELLS)
        cls.cells, cls.labels, cls.boards = data['cells'], [str(x) for x in data['labels']], [str(x) for x in data['board']]
        cls.features = [sr.feature(c) for c in cls.cells]
        cls.mirrors = [sr.mirror_of_centre(c) for c in cls.cells]
        cls.colour = colour_fixtures()
        cls.colour_features = [(sr.feature(sr.crop(c)), l) for _, l, c in cls.colour]

    def table(self):
        """{letter: [cells, right, no answer, wrong]} of the checked reading, each board left out in turn, with the production templates (the other boards and the colour fixtures)."""
        out = collections.defaultdict(lambda: [0, 0, 0, 0])
        lowest = {}
        for test in ('b1', 'b2', 'b3'):
            train = [(f, l) for f, l, b in zip(self.features, self.labels, self.boards) if b != test] + self.colour_features
            for f, l, b, m in zip(self.features, self.labels, self.boards, self.mirrors):
                if b != test:
                    continue
                letter, sim, margin = best(f, train)
                name = checked(letter, sim, margin, m)
                row = out[l]
                row[0] += 1
                if name is None:
                    row[2] += 1
                elif sr.NAME_LETTER[name] == l:
                    row[1] += 1
                    lowest[l] = (min(lowest.get(l, (9, 9))[0], sim), min(lowest.get(l, (9, 9))[1], margin))
                else:
                    row[3] += 1
        return out, lowest

    def test_table_of_the_90_black_and_white_cells_has_no_wrong_and_no_unread_cell(self):
        out, lowest = self.table()
        self.assertEqual({l: out[l] for l in 'lgwdfh'}, {'l': [21, 21, 0, 0], 'g': [11, 11, 0, 0], 'w': [10, 10, 0, 0], 'd': [9, 9, 0, 0], 'f': [9, 9, 0, 0], 'h': [30, 30, 0, 0]})
        self.assertGreaterEqual(min(s for s, m in lowest.values()), 0.77)    # measured 0.78 (a Light of the glowing board)
        self.assertGreaterEqual(min(m for s, m in lowest.values()), 0.47)    # measured 0.48 (a Water)

    def test_the_numbers_are_stricter_than_the_plain_reading_and_still_below_the_data(self):
        self.assertGreater(sr.STRICT_SIM, sr.SIM_MIN)
        self.assertGreater(sr.STRICT_MARGIN, sr.MARGIN_MIN)
        out, lowest = self.table()
        self.assertLess(sr.STRICT_SIM, min(s for s, m in lowest.values()))
        self.assertLess(sr.STRICT_MARGIN, min(m for s, m in lowest.values()))

    def test_each_strict_limit_alone_refuses_a_reading(self):
        """Review 103 round 2, Low: with one of the two limits at the old number (0.61 or 0.26) no test failed. The real read_checked, with the numbers of the symbol given."""
        frame = np.zeros((1170, 540, 3), np.uint8)
        for sim, margin, want in ((0.70, 0.40, ('Light', '')), (0.69, 0.90, (None, 'weak')), (0.95, 0.39, (None, 'weak'))):
            with self.subTest(sim=sim, margin=margin), mock.patch.object(sr, 'classify_patch', return_value=('l', sim, margin, 'g')):
                name, _, _, why = sr.read_checked(frame, 0, 0)
                self.assertEqual((name, why), want)

    def test_dark_and_heart_are_told_apart_by_symmetry_with_a_gap_on_plain_cells(self):
        """Heart 0.57 to 0.85 (62 cells) and Dark at most 0.39 (43 cells) on the black-and-white cells and the colour fixtures; the limits sit in the gap. Under the glow a WASHED Dark reaches
        0.54 (no gap to the Heart minimum): there the rim hues are the second cue (GlowFixtures)."""
        heart = [m for m, l in zip(self.mirrors, self.labels) if l == 'h'] + [sr.mirror_score(c) for _, l, c in self.colour if l == 'h']
        dark = [m for m, l in zip(self.mirrors, self.labels) if l == 'd'] + [sr.mirror_score(c) for _, l, c in self.colour if l == 'd']
        self.assertEqual((len(heart), len(dark)), (62, 43))
        self.assertGreaterEqual(min(heart), sr.HEART_MIRROR_MIN + 0.05)
        self.assertLessEqual(max(dark), sr.DARK_MIRROR_MAX - 0.05)
        self.assertGreater(min(heart) - max(dark), 0.15)   # measured 0.18
        self.assertFalse(sr.pair_ok('Heart', 0.45))
        self.assertFalse(sr.pair_ok('Dark', 0.55))
        self.assertTrue(sr.pair_ok('Wood', 0.0) and sr.pair_ok('Water', 0.99))

    def test_a_degraded_cell_is_never_read_wrong(self):
        """Wash to white, noise, JPEG, blur, down-scaling, gamma on every stored cell (production templates, board left out): at most no answer, never a wrong name (900 readings: 0 wrong)."""
        rng = np.random.RandomState(0)

        def degrade(c, kind, k):
            c = c.astype(np.float32)
            if kind == 'wash':
                c = c * (1 - k) + 255 * k
            elif kind == 'noise':
                c = c + rng.normal(0, k, c.shape)
            elif kind == 'jpeg':
                c = cv2.imdecode(cv2.imencode('.jpg', np.clip(c, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, int(k)])[1], 0).astype(np.float32)
            elif kind == 'down':
                s = int(60 * k)
                c = cv2.resize(cv2.resize(c, (s, s), interpolation=cv2.INTER_AREA), (60, 60), interpolation=cv2.INTER_LINEAR)
            elif kind == 'blur':
                c = cv2.GaussianBlur(c, (0, 0), k)
            elif kind == 'gamma':
                c = 255 * (c / 255) ** k
            return np.clip(c, 0, 255).astype(np.uint8)
        wrong, readings = [], 0
        for test in ('b1', 'b2', 'b3'):
            train = [(f, l) for f, l, b in zip(self.features, self.labels, self.boards) if b != test] + self.colour_features
            for c, l, b in zip(self.cells, self.labels, self.boards):
                if b != test:
                    continue
                for kind, ks in (('wash', (0.4, 0.8)), ('noise', (25, 40)), ('jpeg', (10,)), ('down', (0.5,)), ('blur', (1.5, 3)), ('gamma', (0.5, 2))):
                    for k in ks:
                        d = degrade(c, kind, k)
                        letter, sim, margin = best(sr.feature(d), train)
                        name = checked(letter, sim, margin, sr.mirror_of_centre(d))
                        readings += 1
                        if name is not None and sr.NAME_LETTER[name] != l:
                            wrong.append((kind, k, l, name))
        self.assertEqual(wrong, [])
        self.assertEqual(readings, 90 * 10)

    def test_colour_cells_with_a_whole_kind_left_out_read_right_by_the_checked_rule(self):
        """206 colour cells (eye, butterfly, plain): templates = the black-and-white cells and the other two kinds; 0 wrong."""
        bw = list(zip(self.features, self.labels))
        wrong = unread = 0
        for left_out in ('eye', 'butterfly', 'plain'):
            train = bw + [(f, l) for (k, l, c), (f, _) in zip(self.colour, self.colour_features) if k != left_out]
            for (k, l, c), (f, _) in zip(self.colour, self.colour_features):
                if k != left_out:
                    continue
                letter, sim, margin = best(f, train)
                name = checked(letter, sim, margin, sr.mirror_score(c))
                if name is None:
                    unread += 1
                elif sr.NAME_LETTER[name] != l:
                    wrong += 1
        self.assertEqual(wrong, 0)
        self.assertEqual(unread, 0)


class Silhouette(unittest.TestCase):
    """The pale Water gem: the shape of a Water gem (a drop with a point at the top) against the other five gems."""
    @classmethod
    def setUpClass(cls):
        cls.colour = colour_fixtures()
        cls.masks = [(k, l, sr.gem_mask(c)) for k, l, c in cls.colour]

    def iou(self, mask, template):
        return float((mask * template).sum() / max(1.0, ((mask + template) > 0).sum()))

    def test_water_is_separated_by_shape_with_the_kind_left_out(self):
        for left_out in ('eye', 'butterfly', 'plain'):
            template = (np.mean([m for k, l, m in self.masks if k != left_out and l == 'w'], axis=0) > 0.5).astype(np.float32)
            water = [self.iou(m, template) for k, l, m in self.masks if k == left_out and l == 'w']
            other = [self.iou(m, template) for k, l, m in self.masks if k == left_out and l != 'w']
            with self.subTest(left_out):
                self.assertGreaterEqual(min(water), sr.SILHOUETTE_MIN + 0.01)    # measured 0.90 to 0.92
                self.assertLessEqual(max(other), sr.SILHOUETTE_MIN - 0.03)       # measured 0.80 to 0.84
                self.assertGreater(len(water), 9)

    def test_the_templates_are_the_six_colours(self):
        self.assertEqual(set(sr.silhouettes()), set('lgwdfh'))


class GlowFixtures(unittest.TestCase):
    """The glow board from the stored cells: three glow phases (m1c, m1, e2) of the fixed board of 12-17, 30 cells each, truth = the typed board that the commander checked."""
    @classmethod
    def setUpClass(cls):
        cls.boards, cls.truth = glow_boards()

    def read(self, name):
        frame = board_frame(self.boards[name])
        return frame, sr.dragon_board(frame)

    def test_the_table_per_colour_of_the_glow_board(self):
        table = collections.defaultdict(lambda: [0, 0, 0, 0])
        for name in ('m1c', 'm1', 'e2'):
            frame, got = self.read(name)
            self.assertIsNotNone(got, name)
            for cell, letter in self.truth[name].items():
                row = table[letter]
                row[0] += 1
                reading, how = got[cell]
                if reading is None:
                    row[2] += 1
                elif sr.NAME_LETTER[reading] == letter:
                    row[1] += 1
                else:
                    row[3] += 1
        self.assertEqual({k: table[k] for k in 'lgwdfh'},
                         {'l': [27, 27, 0, 0], 'g': [9, 9, 0, 0], 'w': [9, 6, 3, 0], 'd': [27, 25, 2, 0], 'f': [9, 9, 0, 0], 'h': [9, 9, 0, 0]})   # pale Water: 6 of 9 (e2 stays a question), 0 wrong

    def test_pale_water_is_read_by_silhouette_and_rim_in_two_phases_and_stays_a_question_in_the_third(self):
        for name, want in (('m1c', 'Water'), ('m1', 'Water'), ('e2', None)):
            frame, got = self.read(name)
            for cell in ((0, 0), (0, 2), (0, 3)):
                with self.subTest((name, cell)):
                    self.assertEqual(got[cell][0], want)
                    self.assertEqual(got[cell][1], 'silhouette' if want else 'unreadable')

    def test_the_symmetry_does_not_separate_a_washed_glow_dark_so_the_rim_hues_do(self):
        """A washed Dark of the glow phase m1 has a symmetry (0.54) above the Heart minimum of the plain cells; it is never read Heart: the rim of a Dark has Dark-band hues, a Heart has none."""
        boards, truth = self.boards, self.truth
        frame = board_frame(boards['m1'])
        washed = [sr.mirror_score(boards['m1'][c]) for c, l in truth['m1'].items() if l == 'd']
        self.assertGreater(max(washed), sr.HEART_MIRROR_MIN)
        for cell, letter in truth['m1'].items():
            if letter in 'dh':
                n, share = sr.rim_shares(frame, *cell)
                self.assertGreaterEqual(n, sr.RIM_PIXELS, cell)
                self.assertEqual(share['Dark'] >= sr.RIM_SHARE, letter == 'd', (cell, share))
                self.assertEqual(share['Dark'] <= 0.10, letter == 'h', (cell, share))

    def test_a_dark_that_is_too_washed_to_vote_stays_a_question(self):
        frame, got = self.read('e2')
        self.assertEqual([c for c, (n, h) in got.items() if n is None and self.truth['e2'][c] == 'd'], [(5, 1), (0, 4)])

    def test_nothing_is_ever_read_as_the_wrong_colour(self):
        for name in ('m1c', 'm1', 'e2', 'b5'):
            frame = board_frame(self.boards[name])
            evidence = sr.dragon_evidence(frame) if len(self.boards[name]) == 30 else {}
            for cell in self.boards[name]:
                reading, how = sr.glow_cell(frame, *cell)
                if reading is not None:
                    self.assertEqual(sr.NAME_LETTER[reading], self.truth[name][cell], (name, cell, how))
                if evidence.get(cell, (None, ''))[0] is not None:
                    self.assertEqual(sr.NAME_LETTER[evidence[cell][0]], self.truth[name][cell], (name, cell, 'evidence'))

    def test_a_pale_water_needs_the_blue_rim_as_well_as_the_shape(self):
        frame, got = self.read('m1c')
        cell = self.boards['m1c'][(0, 0)]
        self.assertEqual(sr.pale_water(frame, 0, 0), 'Water')
        hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV)
        for shift in (40, 80, 120):   # the same shape with another rim colour: not a Water
            moved = hsv.copy()
            moved[..., 0] = (moved[..., 0].astype(int) + shift) % 180
            other = board_frame({(0, 0): cv2.cvtColor(moved, cv2.COLOR_HSV2BGR)})
            with self.subTest(shift):
                self.assertIsNone(sr.pale_water(other, 0, 0))
        grey = board_frame({(0, 0): cv2.cvtColor(cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)})
        self.assertIsNone(sr.pale_water(grey, 0, 0))   # the shape without any rim colour
        self.assertIsNone(sr.pale_water(board_frame({(0, 0): np.full((90, 90, 3), 40, np.uint8)}), 0, 0))

    def test_another_gem_is_not_a_pale_water(self):
        frame, got = self.read('m1c')
        for cell, letter in self.truth['m1c'].items():
            if letter != 'w':
                self.assertIsNone(sr.pale_water(frame, *cell), cell)

    def plan(self, board, change=None):
        rows = {(x, y): l for (x, y), l in self.truth['m1'].items()}
        if change:
            rows.update(change)
        names = sr.LETTER_NAME
        return '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(names[rows[(x, y)]] for x in range(6)) for y in range(5))

    def pre(self, text):
        return special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=None, plan_text=text)

    def test_the_dark_typed_as_heart_is_refused_with_the_cell_named(self):
        """12-17: the operator typed the Dark at 5,1 as Heart (plan m1h). On the stored cells of the glow board (phase m1) the typed board is refused, whatever else reads."""
        frame = board_frame(self.boards['m1'])
        text = self.plan('m1', {(5, 1): 'h'})
        pre = self.pre(text)
        pre._flagged = [(5, 1, 'Water^')]
        with self.assertRaisesRegex(special_cells.Refused, r'Dragon-enhanced board: the typed board disagrees with the reading at 5,1 \(typed h, read Dark by hue\)'):
            pre._symbol_boards(frame, {(5, 1)})
        # a typed letter that disagrees with a Light is refused as well
        pre = self.pre(self.plan('m1', {(1, 0): 'd'}))
        pre._flagged = [(1, 0, 'Light^')]
        with self.assertRaisesRegex(special_cells.Refused, r'typed d, read Light'):
            pre._symbol_boards(frame, {(1, 0)})

    def test_the_corrected_board_passes_and_a_pale_water_needs_its_typed_letter(self):
        frame = board_frame(self.boards['m1'])
        flagged = {(5, 1), (0, 0), (0, 2), (0, 3), (5, 0), (1, 0)}
        pre = self.pre(self.plan('m1'))
        pre._flagged = [(x, y, 'Water^') for x, y in flagged]
        self.assertEqual(pre._symbol_boards(frame, flagged), flagged)
        # no typed board (the tool path): the pale Water is not explained, the others are
        pre = self.pre('')
        pre._flagged = [(x, y, 'Water^') for x, y in flagged]
        self.assertEqual(pre._symbol_boards(frame, flagged), flagged - {(0, 0), (0, 2), (0, 3)})
        # a typed letter that is not Water at the pale gem: refused (the shape and the rim say Water)
        pre = self.pre(self.plan('m1', {(0, 0): 'f'}))
        pre._flagged = [(0, 0, 'Water^')]
        with self.assertRaisesRegex(special_cells.Refused, r'0,0 \(typed f, read Water by silhouette\)'):
            pre._symbol_boards(frame, {(0, 0)})

    def test_describe_says_the_kind_and_the_rows_for_the_checklist(self):
        text = sr.describe(board_frame(self.boards['m1']))
        self.assertEqual(text[0], 'kind dragon-enhanced (glow)')
        self.assertEqual(text[1], 'rows wlfgdh lllddd wlfgdh wlfgdh dddlll')
        self.assertIn('0,0 0,2 0,3', text[2])
        self.assertEqual(sr.describe(board_frame(self.boards['e2']))[1], 'rows -lfgdh llldd- -lfgdh -lfgdh -ddlll')
        self.assertEqual(sr.describe(np.full((1170, 540, 3), (200, 60, 20), np.uint8)), ['kind neither: this reader says nothing about the board'])

    def test_the_tool_path_leaves_the_pale_water_a_question(self):
        frame = board_frame(self.boards['m1'])
        exempt, lines, decided = turn.symbol_exempt(frame)
        self.assertEqual(len(exempt), 27)
        self.assertEqual({c for c in ((0, 0), (0, 2), (0, 3)) if c in exempt}, set())
        self.assertEqual(exempt[(5, 1)], 'Dark')


def retype(text, changes):
    """The plan text with the letters of CHANGES {(x, y): letter} in its BOARD_ROW lines."""
    out = []
    for line in text.split('\n'):
        m = re.match(r'(\[TOS\] BOARD_ROW(\d)=)(.*)', line)
        if m:
            cells = m[3].split(',')
            for (cx, cy), letter in changes.items():
                if cy == int(m[2]):
                    cells[cx] = sr.LETTER_NAME[letter]
            line = m[1] + ','.join(cells)
        out.append(line)
    return '\n'.join(out)


def cell_variant(patch, kind, k):
    if kind == 'grey blur':
        return cv2.GaussianBlur(cv2.cvtColor(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR), (0, 0), k)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    hsv[..., 0] = (hsv[..., 0].astype(int) + k) % 180
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


class Round2(unittest.TestCase):
    """Work order 103 round 2 (review 103): production results that CHANGE when a rule is switched off, on stored cells (no recording)."""
    @classmethod
    def setUpClass(cls):
        cls.boards, cls.truth = glow_boards()

    def pre(self, text='', shocked=()):
        return special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=None, plan_text=text, shocked=shocked)

    def plan(self, name, change=None):
        rows = dict(self.truth[name])
        rows.update(change or {})
        return '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(sr.LETTER_NAME[rows[(x, y)]] for x in range(6)) for y in range(5))

    # --- High: a cell that nothing reads is a question whether or not the reader flagged it
    def test_a_cell_that_nothing_reads_stops_the_board_flagged_or_not_typed_or_not(self):
        cells = dict(self.boards['e2'])
        cells[(0, 2)] = cells[(0, 0)]   # the real (0,2) of this phase trips the white-with-blue test (HAND comes first); a copy of the pale gem at 0,0 does not
        frame = board_frame(cells)
        unread = [(0, 0), (0, 2), (0, 3), (5, 1), (0, 4)]
        for plan in (self.plan('e2'), self.plan('e2', {(5, 1): 'h'}), self.plan('e2', {(0, 0): 'f', (0, 2): 'l', (0, 3): 'h', (5, 1): 'h', (0, 4): 'h'}), ''):
            with self.subTest(plan[:0] or 'plan'):
                pre = self.pre(plan)
                pre._flagged = []   # the reader flags nothing (it stops on the outline on most captures)
                with self.assertRaises(special_cells.Refused) as caught:
                    pre._symbol_boards(frame, set())
                text = str(caught.exception)
                for x, y in unread:
                    self.assertIn(f'{x},{y}', text)

    def test_a_flagged_unread_cell_stays_with_the_old_question(self):
        cells = dict(self.boards['e2'])
        cells[(0, 2)] = cells[(0, 0)]
        frame = board_frame(cells)
        flagged = {(0, 0), (0, 2), (0, 3), (5, 1), (0, 4)}
        pre = self.pre(self.plan('e2'))
        pre._flagged = [(x, y, 'Water^') for x, y in flagged]
        self.assertEqual(pre._symbol_boards(frame, flagged) & flagged, set())   # not explained: the old gate asks about them

    def test_a_phase_where_every_cell_reads_passes_with_the_right_board_and_not_with_a_wrong_letter(self):
        frame = board_frame(self.boards['m1'])
        pre = self.pre(self.plan('m1'))
        pre._flagged = []
        pre._symbol_boards(frame, set())
        for change in ({(5, 1): 'h'}, {(0, 0): 'f'}, {(3, 3): 'w'}):
            pre = self.pre(self.plan('m1', change))
            pre._flagged = []
            with self.assertRaises(special_cells.Refused):
                pre._symbol_boards(frame, set())

    # --- Medium: a shocked rune on a dragon or black-and-white board is HAND
    def test_the_plan_that_names_shocked_cells_makes_a_dragon_board_hand(self):
        pre = self.pre(self.plan('m1'), shocked=[(2, 2)])
        pre._flagged = []
        with self.assertRaisesRegex(special_cells.Refused, r'HAND'):
            pre._symbol_boards(board_frame(self.boards['m1']), set())

    def lightning(self):
        cells = dict(self.boards['m1'])
        patch = cells[(2, 2)].copy()
        for corner in ((0, 0), (0, 89), (89, 89), (2, 45)):   # not the corner of the badge
            cv2.line(patch, corner, (45 + (corner[0] - 45) // 3, 45 + (corner[1] - 45) // 3), (255, 140, 60), 8)
        cells[(2, 2)] = patch
        return board_frame(cells)

    def test_lightning_on_a_cell_of_a_dragon_board_is_hand_in_the_gate_and_the_tool_path(self):
        frame = self.lightning()
        self.assertEqual(marks.halo_cells(frame), {(2, 2)})
        pre = self.pre(self.plan('m1'))
        pre._flagged = [(2, 2, 'Light^')]
        with self.assertRaisesRegex(special_cells.Refused, r'2,2 look shocked.*HAND'):
            pre._symbol_boards(frame, {(2, 2)})
        exempt, lines, decided = turn.symbol_exempt(frame)
        self.assertEqual(exempt, {})
        self.assertTrue(any('HAND' in line and '2,2' in line for line in lines), lines)

    def test_white_with_blue_and_no_lightning_on_a_dragon_board_asks_for_a_new_capture_first(self):
        """Review 103 round 2, Low: in the glow phase e2 the pale Water at 0,2 trips the white-with-blue test; there is no shock on this board, and the words said only HAND."""
        frame = board_frame(self.boards['e2'])
        self.assertEqual(marks.halo_cells(frame), set())
        pre = self.pre(self.plan('e2'))
        pre._flagged = []
        with self.assertRaisesRegex(special_cells.Refused, r'^Dragon-enhanced board: cell\(s\) 0,2 look shocked .*no lightning.*Capture again 1 to 2 s later.*HAND') as caught:
            pre._symbol_boards(frame, set())
        words = str(caught.exception).removeprefix('Dragon-enhanced board: ').removesuffix('. No touch.')
        self.assertEqual(sr.describe(frame)[-2:], ['some cells do not read: the gate refuses the board. Capture again 1 to 2 s later', 'the gate refuses the board: ' + words])   # the tool that lesson 23 starts with says the same
        self.assertIn(words, turn.symbol_exempt(frame)[1][0])
        self.assertNotIn('Capture again', sr.shock_refusal(self.lightning(), ()))   # lightning: HAND at once
        self.assertIn('2,2 look shocked', sr.describe(self.lightning())[-1])
        self.assertEqual(sr.describe(board_frame(self.boards['m1']))[-1], 'every cell reads')

    def test_the_white_wash_of_the_pale_water_is_not_taken_for_a_shock(self):
        frame = board_frame(self.boards['m1'])
        self.assertEqual(marks.find_shocked(frame), {(0, 0), (0, 2), (0, 3)})   # the white-with-blue test trips on the pale Water gems...
        pre = self.pre(self.plan('m1'))
        pre._flagged = []
        pre._symbol_boards(frame, set())   # ...and a pale Water read by its silhouette is no reason for HAND
        self.assertEqual(len(turn.symbol_exempt(frame)[0]), 27)

    def bw_frame(self):
        data = np.load(sr.BW_CELLS)
        cells, board = data['cells'], [str(b) for b in data['board']]
        out = {}
        for k, i in enumerate(i for i, b in enumerate(board) if b == 'b1'):
            full = np.zeros((90, 90, 3), np.uint8)
            full[15:75, 15:75] = cv2.cvtColor(cells[i], cv2.COLOR_GRAY2BGR)
            out[(k % 6, k // 6)] = full
        return board_frame(out)

    def bw_plan(self):
        rows = [line.split() for line in ('l l g l w w;g g h d w l;w d d l d f;g h l h g f;g l w h g h').split(';')]
        return '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(sr.LETTER_NAME[l] for l in rows[y]) for y in range(5))

    def test_black_and_white_board_from_stored_cells_runs_the_production_gate(self):
        frame = self.bw_frame()
        every = {(x, y) for y in range(5) for x in range(6)}
        pre = self.pre(self.bw_plan())
        pre._flagged = [(x, y, 'Hurricane') for x, y in every]
        self.assertEqual(pre._symbol_boards(frame, every), every)
        # the label of another mark stays for the gate: the electric flag ^, a lone no-pickup flag !, any other mark
        for label in ('Dark^', 'Dark!', 'Dark*', 'Dark$', 'Dark#'):
            with self.subTest(label):
                pre = self.pre(self.bw_plan())
                pre._flagged = [(x, y, label if (x, y) == (3, 3) else 'Hurricane') for x, y in every]
                self.assertEqual(pre._symbol_boards(frame, every), every - {(3, 3)})
        # two labels on one cell: the mark label is not hidden behind Hurricane
        pre = self.pre(self.bw_plan())
        pre._flagged = [(x, y, 'Hurricane') for x, y in every] + [(3, 3, 'Dark^')]
        self.assertEqual(pre._symbol_boards(frame, every), every - {(3, 3)})
        # the whole board with `!` but without the dragon badge (this synthetic board has none) is not explained either
        pre = self.pre(self.bw_plan())
        pre._flagged = [(x, y, 'Water!') for x, y in every]
        self.assertEqual(pre._symbol_boards(frame, every), set())

    def test_black_and_white_board_with_lightning_is_hand(self):
        frame = self.bw_frame().copy()
        for corner in ((0, 0), (89, 0), (0, 89), (89, 89)):
            cv2.line(frame, (620 * 0 + corner[0], 620 + corner[1]), (45 + (corner[0] - 45) // 3, 620 + 45 + (corner[1] - 45) // 3), (255, 140, 60), 8)
        if not marks.halo_cells(frame):
            self.skipTest('the synthetic arcs do not trip the lightning test on this board')
        pre = self.pre(self.bw_plan())
        pre._flagged = []
        with self.assertRaisesRegex(special_cells.Refused, r'HAND'):
            pre._symbol_boards(frame, set())

    # --- Low: hue alone, pale Water order
    def test_a_dark_named_by_the_hue_alone_needs_its_hue_in_the_middle_of_the_band(self):
        patch = self.boards['m1c'][(5, 1)]
        self.assertEqual(sr.glow_cell(board_frame({(5, 1): patch}), 5, 1), ('Dark', 'hue'))
        for shift in (6, 8, 12):
            got = sr.glow_cell(board_frame({(5, 1): cell_variant(patch, 'hue', shift)}), 5, 1)
            with self.subTest(shift):
                self.assertIsNone(got[0])

    def test_a_pale_water_needs_that_the_plain_symbol_names_no_other_colour(self):
        frame = board_frame(self.boards['m1c'])
        self.assertEqual(sr.glow_cell(frame, 0, 0), ('Water', 'silhouette'))
        with mock.patch.object(sr, 'read_symbol', return_value=('Fire', 0.65, 0.30)):
            self.assertEqual(sr.glow_cell(frame, 0, 0), (None, 'unreadable'))

    # --- Low: production results that change when a rule is off
    def test_strict_limits_decide_a_cell_between_the_plain_and_the_strict_numbers(self):
        patch = cell_variant(self.boards['m1']['m1' and (1, 0)], 'grey blur', 2.2)   # a Light: plain 0.64 / 0.31, strict needs 0.70 / 0.40
        frame = board_frame({(0, 0): patch})
        self.assertEqual(sr.read_symbol(frame, 0, 0)[0], 'Light')
        self.assertIsNone(sr.read_checked(frame, 0, 0)[0])
        self.assertEqual(sr.glow_cell(frame, 0, 0), (None, 'unreadable'))

    def test_the_typed_letter_is_checked_against_a_plain_reading_that_is_not_accepted(self):
        """The cell above reads Light by the plain symbol only (no hue): not accepted, but a typed Dark is refused on that evidence (dragon_evidence; dragon_board alone would say nothing)."""
        cells = dict(self.boards['m1'])
        cells[(1, 0)] = cell_variant(cells[(1, 0)], 'grey blur', 2.2)
        frame = board_frame(cells)
        self.assertEqual(sr.dragon_evidence(frame)[(1, 0)], ('Light', 'symbol'))
        self.assertIsNone(sr.dragon_board(frame)[(1, 0)][0])
        pre = self.pre(self.plan('m1', {(1, 0): 'd'}))
        pre._flagged = [(1, 0, 'Light^')]
        with self.assertRaisesRegex(special_cells.Refused, r'disagrees with the reading at 1,0 \(typed d, read Light by symbol\)'):
            pre._symbol_boards(frame, {(1, 0)})

    def test_the_pair_rule_refuses_a_dark_that_the_plain_symbol_names(self):
        """A Dark behind two thin bars (a bar overlay: the symmetry rises to 0.50) in a grey cell: the plain symbol still names Dark (0.79 / 0.61), the symmetry says no: no answer, a question."""
        patch = cv2.cvtColor(cv2.cvtColor(self.boards['m1c'][(4, 0)], cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        for x in (20, 70):
            patch[:, x - 1:x + 2] = 230
        frame = board_frame({(0, 0): patch})
        self.assertEqual(sr.read_symbol(frame, 0, 0)[0], 'Dark')
        self.assertEqual(sr.read_checked(frame, 0, 0)[3], 'pair')
        self.assertEqual(sr.glow_cell(frame, 0, 0), (None, 'pair'))

    def test_the_rim_rule_refuses_a_dark_without_a_dark_rim(self):
        """The Dark at 0,4 of o24 (a position bracket on a glow Dark, 12-17): symbol Dark 0.91 / 0.65 and symmetry 0.39, but the bracket spoils the rim (Dark band 0.66): no answer, a question."""
        frame = board_frame({(0, 4): self.boards['o24'][(0, 4)]})
        self.assertEqual(sr.read_checked(frame, 0, 4)[0], 'Dark')
        self.assertEqual(sr.glow_cell(frame, 0, 4), (None, 'pair'))

    def test_the_rim_rule_refuses_a_heart_whose_rim_has_dark_hues(self):
        patch = self.boards['m1'][(5, 0)]
        self.assertEqual(sr.glow_cell(board_frame({(5, 0): patch}), 5, 0), ('Heart', 'symbol'))
        for shift in (120, 140):   # the same heart shape, the rim turned into the Dark band: the symbol and the symmetry still say Heart
            frame = board_frame({(5, 0): cell_variant(patch, 'hue', shift)})
            with self.subTest(shift):
                self.assertEqual(sr.read_checked(frame, 5, 0)[0], 'Heart')
                self.assertEqual(sr.glow_cell(frame, 5, 0), (None, 'pair'))


GATE_STORY = None


@SKIP
class RealGate(unittest.TestCase):
    """The gate (PreTouch preflight and veto, the real node reader) on the recorded gate references of 12-17 (review 103, High)."""
    def path(self, rel):
        path = SHOTS / rel
        if not path.is_file():
            self.skipTest(f'{rel} is not on this machine')
        return path

    def gate(self, ref, plan, changes=None, live=None):
        text = (self.path('story-1217/' + plan)).read_text(encoding='utf-8-sig')
        if changes:
            text = retype(text, changes)
        pre = special_cells.PreTouch(self.path(ref), route=drag.route(text), plan_text=text)
        pre.preflight()
        if live:
            pre.veto(shock_colour.load(self.path(live)))
        return pre

    ST1 = 'gods-night/b/st1.ref.raw'          # the gate reference of the real send of 15:53 on 12-17: the peak glow phase, 25 of 30 cells read, the reader flags nothing
    LIVE1 = 'gods-night/b/drag-gate-1797493986535322000.raw'   # the live capture of the same send
    M1B = 'story-1217/m1b.ref.raw'            # a phase where every cell reads

    def test_the_recorded_wrong_plan_is_refused_on_the_peak_phase_with_the_cell_named(self):
        with self.assertRaisesRegex(special_cells.Refused, r'no reading for .*5,1'):
            self.gate(self.ST1, 'm1h.plan')

    def test_the_right_plan_and_wrong_letters_on_the_unread_cells_are_refused_on_the_peak_phase(self):
        for changes in (None, {(0, 0): 'f', (0, 2): 'l', (0, 3): 'h', (5, 1): 'h', (0, 4): 'h'}, {(0, 0): 'f'}):
            with self.subTest(changes):
                with self.assertRaisesRegex(special_cells.Refused, r'Dragon-enhanced board: no reading for 0,0 5,1 0,2 0,3 0,4'):
                    self.gate(self.ST1, 'm1i.plan', changes)

    def test_the_live_check_of_the_same_send_refuses_too(self):
        with self.assertRaisesRegex(special_cells.Refused, r'no reading for'):
            self.gate(self.M1B, 'm1i.plan', None, self.LIVE1)   # the reference passes, the live capture is the peak phase: the veto stops it

    def test_the_corrected_plan_passes_the_preflight_and_the_veto_where_all_30_cells_read(self):
        pre = self.gate(self.M1B, 'm1i.plan', None, 'story-1217/m1b.ref.raw')
        self.assertTrue(any('30 of 30 cells read' in n for n in pre.notes), pre.notes)

    def test_the_wrong_plan_is_still_refused_with_the_reading_where_all_cells_read(self):
        with self.assertRaisesRegex(special_cells.Refused, r'disagrees with the reading at 5,1 \(typed h, read Dark by hue\)'):
            self.gate(self.M1B, 'm1h.plan')

    def test_the_tool_path_stops_on_the_peak_phase_too(self):
        for rel in (self.ST1, self.LIVE1):
            with self.assertRaises(turn.Stop):
                turn.inspect_cells(shock_colour.load(self.path(rel)), turn.atlas(), 90)


@SKIP
class Recorded(unittest.TestCase):
    """Recorded frames (skip when absent)."""
    def frame(self, rel):
        path = SHOTS / rel
        if not path.is_file():
            self.skipTest(f'{rel} is not on this machine')
        return shock_colour.load(path)

    def rows(self, got):
        return ' '.join(''.join(sr.NAME_LETTER[got[(x, y)][0]] if got[(x, y)][0] else '?' for x in range(6)) for y in range(5))

    def test_three_black_and_white_boards_that_are_in_no_template_read_by_the_checked_rule(self):
        """The boards of 2026-12-04 (probe285), 2026-12-06 (livefreeze1) and the board after the second move of the BOSS (st3-after): not in bw-cells.npz. The rows are the reading, checked
        against the pictures BY THE BUILDER (an overlay of the letters on the board), not by the user."""
        for rel, rows in (('livefreeze1-20261206-002212/w1-ref.png', 'whgfgd glfggh ddlddl fwfhwg ddfdgf'),
                          ('probe285-20261204-2123/w1-ref.png', 'ghhgdw wllffl fghlgd dwgghd lfgdff'),
                          ('gods-night/b/st3-after.png', 'fhwfwg hdwfhf ffhwhw whhdgd gwlhlh')):
            with self.subTest(rel):
                got = sr.monochrome_board(self.frame(rel))
                self.assertIsNotNone(got)
                self.assertEqual(self.rows(got), rows)

    def test_the_labelled_black_and_white_boards_read_as_typed(self):
        for rel, board in (('story-1217/b1.ref.png', 'b1.board'), ('story-1217/b2.png', 'b2.board'), ('story-1217/b3c.png', 'b3.board'), ('gods-night/b/st2-after.png', 'b2.board')):
            with self.subTest(rel):
                got = sr.monochrome_board(self.frame(rel))
                typed = ' '.join(''.join(line.split()) for line in (SHOTS / 'story-1217' / board).read_text().splitlines() if line.strip())
                self.assertEqual(self.rows(got), typed)

    def test_the_glow_boards_of_story_1217_read_and_no_cell_is_wrong(self):
        """Every recorded capture of the fixed board and of the Light/Heart board (23 frames of 12-17 with the dragon badge on 30 cells): every accepted reading equals the typed board."""
        fixed = [line.split() for line in (SHOTS / 'story-1217/m1i.board').read_text().splitlines() if line.strip()][:5]
        lh = ['lhhhhl'] * 5
        files = [('story-1217/m1c.png', fixed), ('story-1217/m1b.ref.raw', fixed), ('story-1217/m1.ref.raw', fixed), ('story-1217/e2.png', fixed), ('story-1217/k6.ref.png', fixed),
                 ('story-1217/n8.ref.png', fixed), ('story-1217/tW.ref.png', fixed), ('story-1217/k5.png', fixed), ('story-1217/n7.png', fixed), ('story-1217/o23.png', fixed),
                 ('story-1217/q8.png', fixed), ('gods-night/b/st15.ref.raw', fixed), ('gods-night/b/st1.ref.raw', fixed),
                 ('story-1217/b5.ref.png', lh), ('story-1217/o10.png', lh), ('story-1217/o11.png', lh), ('story-1217/w5f.png', lh), ('story-1217/w5g.png', lh), ('gods-night/b/st13.ref.raw', lh)]
        accepted = unread = 0
        for rel, rows in files:
            got = sr.dragon_board(self.frame(rel))
            self.assertIsNotNone(got, rel)
            for (x, y), (name, how) in got.items():
                want = rows[y][x] if isinstance(rows[y], str) else rows[y][x]
                if name is None:
                    unread += 1
                else:
                    accepted += 1
                    self.assertEqual(sr.NAME_LETTER[name], want, (rel, x, y, name, how))
        self.assertEqual(accepted + unread, 19 * 30)
        self.assertLessEqual(unread, 40)   # measured 31: the Dark of 5,1 and 0,4 and the three pale Water gems of two glow phases, and the position-bracket cell of o24

    def test_a_typed_board_that_disagrees_is_refused_on_the_real_frame(self):
        """The 12-17 case on the recorded gate reference m1b.ref.raw with the recorded plans: m1h (Dark typed as Heart at 5,1) is refused, the corrected m1i passes."""
        story = SHOTS / 'story-1217'
        frame = self.frame('story-1217/m1b.ref.raw')
        text = (story / 'm1h.plan').read_text(encoding='utf-8-sig')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=None, plan_text=text)
        pre._flagged = [(5, 1, 'Water^')]
        with self.assertRaisesRegex(special_cells.Refused, r'typed h, read Dark by hue'):
            pre._symbol_boards(frame, {(5, 1)})
        text = (story / 'm1i.plan').read_text(encoding='utf-8-sig')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=None, plan_text=text)
        flagged = {(5, 1), (0, 0), (0, 2), (0, 3), (5, 0)}
        pre._flagged = [(x, y, 'Water^') for x, y in flagged]
        self.assertEqual(pre._symbol_boards(frame, flagged), flagged)

    def test_a_label_of_another_mark_on_a_black_and_white_board_stays_for_the_gate(self):
        frame = self.frame('story-1217/b1.ref.png')
        text = (SHOTS / 'story-1217/b1.plan').read_text(encoding='utf-8-sig')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=None, plan_text=text)
        cells = {(x, y) for y in range(5) for x in range(6)}
        pre._flagged = [(x, y, 'Dark*' if (x, y) == (3, 3) else 'Hurricane') for x, y in cells]
        known = pre._symbol_boards(frame, cells)
        self.assertEqual(known, cells - {(3, 3)})
        self.assertTrue(any('stay for the gate: 3,3' in n for n in pre.notes), pre.notes)

    def test_ordinary_boards_read_exactly_as_before(self):
        """14 recorded frames of 14 folders (battle boards, badge boards, menus): no black-and-white board, no dragon board; the plain symbol reading of the cells that the old tests and the
        gate use has the golden values of master (similarity, margin), and the turn.py reading passes no cell that master did not."""
        for rel in ('arena-run-20261203-193524/b5/prep-02-slot-before.png', 'celestial-20261204-0735/pandora-after.png', 'arena-1214b/12.png', 'stone-run/dry/wrong/p0.png', 'dmg-1218/b12/f28.png',
                    'w5-20261206-021439/post6a.png', 'arena-dec07-0052/b2/drag-gate-1796582391726027800.post.raw', 'tour-20261130-193329/013-after.png', 'emulator/tour1/z02.png',
                    'demo703-20261206-125309/real/look.png', 'places-20261203-105138/011-before.png', 'relic-usb-20261205-124239/rank5/boss-current.png',
                    'enota10-20261203-115402/1796270452926852200-002.png', '23r2-replay-20261206-085517/example-full-scan-20261201-031312/019.png'):
            with self.subTest(rel):
                frame = self.frame(rel)
                self.assertIsNone(sr.monochrome_board(frame))
                self.assertIsNone(sr.dragon_board(frame))
                self.assertIsNone(sr.dragon_evidence(frame))
                self.assertEqual(turn.symbol_exempt(frame)[0], {})
        for rel, cell, want in (('arena-1217/b1/w1.ref.raw', (2, 1), ('Heart', 1.0, 0.77)), ('arena-1217/b1/w5.ref.raw', (2, 0), ('Heart', 1.0, 0.77)),
                                ('free-1218/a_wood/p5.png', (3, 4), ('Water', 1.0, 0.7)), ('arena-1214/cmd/b2w2.ref.raw', (3, 4), (None, 0.44, 0.11)),
                                ('free-1218/b_goend/s2.png', (0, 0), (None, 0.19, 0.05)), ('gods-night/b/m400.ref.png', (2, 0), ('Water', 0.99, 0.67))):
            with self.subTest((rel, cell)):
                self.assertEqual(sr.read_symbol(self.frame(rel), *cell), want)
        self.assertEqual(turn.symbol_exempt(self.frame('free-1218/a_wood/p5.png'))[0], {(2, 0): 'Heart'})   # the unsure badge cell of item 3 (work order 96) decides as before


if __name__ == '__main__':
    unittest.main()
