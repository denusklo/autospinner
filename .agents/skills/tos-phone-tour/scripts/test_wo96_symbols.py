"""Work order 96, items 3 and 4 (issues #65 and the badge follow-up): runes read by their SYMBOL. Replay-proven on the recordings of 2026-12-17; NOT phone-proven.

  item 3  arena 2026-12-17 (team 1-28, butterfly badges): b1 W1 cell 2,1 `Badge?Heart/Fire` (END spikes from the red glow of a Heart) and b1 W5 cell 2,0 `Badge?Heart/Light` under the gold border of a
          shape outline (best colour Heart 0.70, need 0.7): both are Hearts; both were sent by hand (plans w1h and w5h) and landed.
  item 4  story 2026-12-17, 第二間章 第一話 BOSS 比夫隆 (幽閉空間: every rune black and white): b1, b2 and b3c, 90 cells typed by the operator and checked by the commander (sends at 16:00 and 16:07
          of gods-night/b/actions.log, the battle was cleared); the dragon-enhanced colour board m1c (純真狩獵; all 30 cells glow, a dragon badge on each) where the operator typed a Dark as Heart
          at 5,1 (plan m1h; m1i is the corrected one).
The black-and-white cells are stored in fixtures/symbols/bw-cells.npz (the reading is tested leave-one-board-out from it, with no recordings); the frames are read from the main folder.
"""
import os
from pathlib import Path
import re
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
import symbol_runes as sr
import turn


def shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'story-1217').is_dir()), None)


SHOTS = shots()
STORY = SHOTS / 'story-1217' if SHOTS else None
ARENA = SHOTS / 'arena-1217/b1' if SHOTS else None
SKIP = unittest.skipIf(SHOTS is None or not (STORY / 'm1c.png').is_file(), 'the recordings of 2026-12-17 are not on this machine')
FIXTURES = ROOT / 'phone/tools/fixtures/badge-runes'


def best_class(feature, templates):
    best = {}
    for tf, letter in templates:
        best[letter] = max(best.get(letter, -9.0), float(feature @ tf))
    order = sorted(best, key=best.get, reverse=True)
    return order[0], best[order[0]], best[order[0]] - best[order[1]]


def board_text(path):
    return [line.split() for line in path.read_text().splitlines() if line.strip()][:5]


class Fixtures(unittest.TestCase):
    """The reader from the stored cells only (no recordings needed)."""
    @classmethod
    def setUpClass(cls):
        data = np.load(sr.BW_CELLS)
        cls.cells, cls.labels, cls.boards = data['cells'], [str(x) for x in data['labels']], [str(x) for x in data['board']]
        cls.features = [sr.feature(c) for c in cls.cells]

    def test_the_stored_cells_are_90_and_cover_the_six_symbols(self):
        self.assertEqual(len(self.labels), 90)
        self.assertEqual(sorted(set(self.boards)), ['b1', 'b2', 'b3'])
        self.assertEqual(set(self.labels), set('lgwdfh'))

    def test_leave_one_board_out_reads_every_cell_with_confidence(self):
        """Templates from two boards, test on the third (b3 is the dragon-enhanced glowing one: Light and Heart, faint outlines)."""
        lowest_sim, lowest_margin = 9, 9
        for test in ('b1', 'b2', 'b3'):
            train = [(f, l) for f, l, b in zip(self.features, self.labels, self.boards) if b != test]
            for f, l, b in zip(self.features, self.labels, self.boards):
                if b != test:
                    continue
                got, sim, margin = best_class(f, train)
                self.assertEqual(got, l, (test, l, got, sim))
                lowest_sim, lowest_margin = min(lowest_sim, sim), min(lowest_margin, margin)
        self.assertGreaterEqual(lowest_sim, sr.SIM_MIN)
        self.assertGreaterEqual(lowest_margin, sr.MARGIN_MIN)
        self.assertGreaterEqual(lowest_sim, 0.65)    # measured 0.69
        self.assertGreaterEqual(lowest_margin, 0.55)   # measured 0.60

    def test_colour_runes_are_read_by_symbol_when_a_whole_kind_is_left_out(self):
        """The 206 colour cells of the badge fixtures (eye 96, butterfly 50, plain 60): templates = the black-and-white cells + the other two kinds."""
        names = {'light': 'l', 'wood': 'g', 'water': 'w', 'dark': 'd', 'fire': 'f', 'heart': 'h'}
        colour = []
        for path in sorted(FIXTURES.glob('*.png')):
            parts = path.stem.split('-')
            if parts[-2] in names and parts[0] in ('badge', 'plain'):
                kind = 'plain' if parts[0] == 'plain' else parts[1]
                colour.append((kind, names[parts[-2]], sr.feature(sr.crop(cv2.imread(str(path))))))
        self.assertEqual(len(colour), 206)
        bw = list(zip(self.features, self.labels))
        lowest_sim, lowest_margin = 9, 9
        for left_out in ('eye', 'butterfly', 'plain'):
            train = bw + [(f, l) for kind, l, f in colour if kind != left_out]
            tests = [(l, f) for kind, l, f in colour if kind == left_out]
            for letter, f in tests:
                got, sim, margin = best_class(f, train)
                self.assertEqual(got, letter, left_out)
                lowest_sim, lowest_margin = min(lowest_sim, sim), min(lowest_margin, margin)
        self.assertGreaterEqual(lowest_sim, 0.85)    # measured 0.89
        self.assertGreaterEqual(lowest_margin, 0.40)   # measured 0.45

    def test_a_menu_cell_or_a_blank_cell_has_no_confident_reading(self):
        blank = np.full((90, 90, 3), 40, np.uint8)
        letter, sim, margin, _ = sr.classify_patch(blank)
        self.assertFalse(sim >= sr.SIM_MIN and margin >= sr.MARGIN_MIN, (letter, sim, margin))
        noise = np.random.RandomState(1).randint(0, 255, (90, 90, 3)).astype(np.uint8)
        letter, sim, margin, _ = sr.classify_patch(noise)
        self.assertFalse(sim >= sr.SIM_MIN and margin >= sr.MARGIN_MIN, (letter, sim, margin))


@SKIP
class Boards(unittest.TestCase):
    def frame(self, name):
        return shock_colour.load(STORY / name)

    def test_the_three_black_and_white_boards_read_as_the_typed_boards(self):
        for image, board in (('b1.ref.png', 'b1.board'), ('b2.png', 'b2.board'), ('b3c.png', 'b3.board')):
            with self.subTest(image):
                rows = board_text(STORY / board)
                got = sr.monochrome_board(self.frame(image))
                self.assertIsNotNone(got)
                for y in range(5):
                    for x in range(6):
                        self.assertEqual(sr.NAME_LETTER[got[(x, y)][0]], rows[y][x], (image, x, y, got[(x, y)]))

    def test_two_older_black_and_white_boards_read_with_confidence_and_a_faded_colour_board_does_not(self):
        """Not in the templates: two black-and-white boards of 2026-12-04 and 2026-12-06 (the rows 0 and 2 of the first one checked by eye on the picture: w h g f g d / d d l d d l), and
        three arena frames that FADE to black (colour runes, dimmed: the symbols still read, but the board is not black and white)."""
        def raw(path):
            return cv2.cvtColor(np.frombuffer(Path(path).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
        first = SHOTS / 'livefreeze1-20261206-002212/drag-gate-1796488306560930700.raw'
        second = SHOTS / 'probe285-20261204-2123/drag-gate-1796390875869720900.raw'
        if not (first.is_file() and second.is_file()):
            self.skipTest('the older black-and-white boards are not on this machine')
        got = sr.monochrome_board(raw(first))
        self.assertIsNotNone(got)
        self.assertTrue(all(name for name, _, _ in got.values()))
        self.assertEqual(' '.join(sr.NAME_LETTER[got[(x, 0)][0]] for x in range(6)), 'w h g f g d')
        self.assertEqual(' '.join(sr.NAME_LETTER[got[(x, 2)][0]] for x in range(6)), 'd d l d d l')
        self.assertTrue(all(name for name, _, _ in sr.monochrome_board(raw(second)).values()))
        for name in ('arena-1214/cmd/drag-gate-1797188994428117000.post.raw', 'arena-1217/b2/drag-gate-1797488829152656600.post.raw', 'arena-1217/b3/drag-gate-1797489629185089500.post.raw'):
            if (SHOTS / name).is_file():
                self.assertIsNone(sr.monochrome_board(raw(SHOTS / name)), name)

    def test_a_colour_board_is_not_black_and_white(self):
        for image in ('m1c.png', 'm0c.png'):
            self.assertIsNone(sr.monochrome_board(self.frame(image)), image)
        self.assertIsNone(sr.monochrome_board(shock_colour.load(ARENA / 'w1.ref.raw')))

    def test_the_dragon_board_reads_30_of_30_cells_and_finds_the_dark_at_5_1(self):
        """Work order 103 (changed old test: it said 27 of 30, the three pale Water gems unread): the pale Water gems read by their silhouette and blue rim (see test_wo103_symbols)."""
        got = sr.dragon_board(self.frame('m1c.png'))
        self.assertIsNotNone(got)
        rows = board_text(STORY / 'm1i.board')
        unread = [c for c, (name, how) in got.items() if name is None]
        self.assertEqual(sorted(unread), [])
        for (x, y), (name, how) in got.items():
            self.assertEqual(sr.NAME_LETTER[name], rows[y][x], (x, y, name, how))
        self.assertEqual({c for c, (name, how) in got.items() if how == 'silhouette'}, {(0, 0), (0, 2), (0, 3)})
        self.assertEqual(got[(5, 1)], ('Dark', 'hue'))   # the symbol is washed out, the hue vote without the badge corner says Dark 0.95

    def test_only_the_boards_with_a_dragon_badge_on_every_cell_are_dragon_boards(self):
        for image in ('b1.ref.png', 'b2.png', 'm0c.png'):
            self.assertIsNone(sr.dragon_board(self.frame(image)), image)
        self.assertIsNone(sr.dragon_board(shock_colour.load(ARENA / 'w1.ref.raw')))   # an eye or butterfly badge is not the dragon emblem
        self.assertIsNotNone(sr.dragon_board(self.frame('b3c.png')))   # the glowing black-and-white board has it too


@SKIP
class Gate(unittest.TestCase):
    def check(self, image, plan, route_from=None):
        text = (STORY / plan).read_text(encoding='utf-8-sig')
        frame = shock_colour.load(STORY / image)
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text), plan_text=text)
        pre._flagged = [(x, y, 'Hurricane') for y in range(5) for x in range(6)]
        return pre, frame

    def test_black_and_white_boards_pass_the_symbol_rule_with_the_typed_board(self):
        for image, plan in (('b1.ref.png', 'b1.plan'), ('b2.png', 'b2.plan'), ('b3c.png', 'b3.plan')):
            with self.subTest(image):
                pre, frame = self.check(image, plan)
                known = pre._symbol_boards(frame, {(x, y) for y in range(5) for x in range(6)})
                self.assertEqual(len(known), 30)
                self.assertTrue(any('black-and-white board' in n and 'typed board agrees' in n for n in pre.notes), pre.notes)

    def test_a_typed_letter_that_the_symbol_contradicts_is_refused_and_named(self):
        text = (STORY / 'b1.plan').read_text(encoding='utf-8-sig')
        wrong = re.sub(r'(\[TOS\] BOARD_ROW1=Wood,Wood,)Heart', r'\1Dark', text)   # b1 row 1: g g h d w l: the Heart at 2,1 typed Dark
        self.assertNotEqual(wrong, text)
        frame = shock_colour.load(STORY / 'b1.ref.png')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(wrong), plan_text=wrong)
        pre._flagged = [(x, y, 'Hurricane') for y in range(5) for x in range(6)]
        with self.assertRaisesRegex(special_cells.Refused, r'typed board disagrees with the symbols at 2,1 \(typed d, symbol Heart'):
            pre._symbol_boards(frame, {(x, y) for y in range(5) for x in range(6)})

    def test_without_a_typed_board_nothing_is_accepted(self):
        frame = shock_colour.load(STORY / 'b1.ref.png')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=None, plan_text='')
        pre._flagged = [(x, y, 'Hurricane') for y in range(5) for x in range(6)]
        self.assertEqual(pre._symbol_boards(frame, {(x, y) for y in range(5) for x in range(6)}), set())

    def test_a_board_that_does_not_read_in_every_cell_is_not_accepted(self):
        frame = shock_colour.load(STORY / 'b1.ref.png').copy()
        frame[620:710, 0:90] = frame[620:710, 90:180]    # cell 0,0 replaced by a copy of cell 1,0 would still read: blank it instead
        frame[620:710, 0:90] = 30
        text = (STORY / 'b1.plan').read_text(encoding='utf-8-sig')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text), plan_text=text)
        pre._flagged = [(x, y, 'Hurricane') for y in range(5) for x in range(6)]
        mono = sr.monochrome_board(frame)
        if mono is not None:
            self.assertEqual(pre._symbol_boards(frame, {(x, y) for y in range(5) for x in range(6)}), set())

    def test_the_dragon_board_with_the_operators_error_is_refused_and_the_corrected_one_passes(self):
        frame = shock_colour.load(STORY / 'm1b.ref.raw')
        text = (STORY / 'm1h.plan').read_text(encoding='utf-8-sig')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text), plan_text=text)
        pre._flagged = [(5, 1, 'Water^')]
        with self.assertRaisesRegex(special_cells.Refused, r'Dragon-enhanced board: the typed board disagrees with the reading at 5,1 \(typed h, read Dark by hue\)'):
            pre._symbol_boards(frame, {(5, 1)})
        text = (STORY / 'm1i.plan').read_text(encoding='utf-8-sig')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text), plan_text=text)
        pre._flagged = [(5, 1, 'Water^'), (0, 0, 'Water^'), (5, 0, 'Water^')]
        self.assertEqual(pre._symbol_boards(frame, {(5, 1), (0, 0), (5, 0)}), {(5, 1), (0, 0), (5, 0)})   # work order 103: 0,0 is a pale Water read by its silhouette; the typed board has Water there
        self.assertTrue(any('dragon-enhanced board' in n for n in pre.notes), pre.notes)

    def test_a_flag_other_than_the_glow_is_not_explained(self):
        frame = shock_colour.load(STORY / 'm1b.ref.raw')
        text = (STORY / 'm1i.plan').read_text(encoding='utf-8-sig')
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text), plan_text=text)
        pre._flagged = [(5, 1, 'Dark$'), (5, 0, 'Heart!'), (4, 0, 'Dark*')]
        self.assertEqual(pre._symbol_boards(frame, {(5, 1), (5, 0), (4, 0)}), set())


@SKIP
class UnsureBadge(unittest.TestCase):
    """item 3: the two arena cells of 2026-12-17."""
    def pre(self, plan, labels, outline=False):
        text = (ARENA / plan).read_text(encoding='utf-8-sig')
        p = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text), plan_text=text)
        p._flagged = labels
        return p

    def badges(self, image, outline):
        before = special_cells.OUTLINE_IGNORED
        special_cells.OUTLINE_IGNORED = object() if outline else None
        try:
            frame = shock_colour.load(ARENA / image)
            return frame, special_cells.badges_of(frame)
        finally:
            special_cells.OUTLINE_IGNORED = before

    def test_the_symbol_decides_the_heart_under_the_end_spikes_and_under_the_outline(self):
        for image, plan, cell, names, outline in (('w1.ref.raw', 'w1h.plan', (2, 1), 'Heart/Fire', False), ('w5.ref.raw', 'w5h.plan', (2, 0), 'Heart/Light', True)):
            with self.subTest(image):
                frame, badges = self.badges(image, outline)
                self.assertIn(cell, {**badges.refused, **badges.unsure})
                p = self.pre(plan, [(cell[0], cell[1], f'Badge?{names}')])
                got = p._resolve_unsure_badges(frame, marks.analyse(frame), badges, dict(badges.unsure))
                self.assertEqual(got, {cell: 'h'})
                self.assertTrue(any('symbol in the middle of the rune is Heart' in n for n in p.notes), p.notes)

    def test_both_cells_pass_the_whole_gate_now(self):
        for image, plan, outline in (('w1.ref.raw', 'w1h.plan', False), ('w5.ref.raw', 'w5h.plan', True)):
            with self.subTest(image):
                before = special_cells.OUTLINE_IGNORED
                special_cells.OUTLINE_IGNORED = object() if outline else None
                try:
                    text = (ARENA / plan).read_text(encoding='utf-8-sig')
                    pre = special_cells.PreTouch(ARENA / image, route=drag.route(text), plan_text=text)
                    pre.preflight()
                finally:
                    special_cells.OUTLINE_IGNORED = before
                self.assertTrue(any('plays as Heart' in n for n in pre.notes), pre.notes)

    def test_the_plan_letter_must_equal_the_symbol(self):
        text = (ARENA / 'w1h.plan').read_text(encoding='utf-8-sig')
        wrong = re.sub(r'(\[TOS\] BOARD_ROW1=Fire,Fire,)Heart', r'\1Fire', text)
        self.assertNotEqual(wrong, text)
        pre = special_cells.PreTouch(ARENA / 'w1.ref.raw', route=drag.route(wrong), plan_text=wrong)
        with self.assertRaisesRegex(special_cells.Refused, 'plan has f at .*2, 1.*Heart'):
            pre.preflight()

    def test_the_rule_keeps_the_cell_unsure_when_it_should(self):
        frame, badges = self.badges('w1.ref.raw', False)
        cell = (2, 1)
        found = marks.analyse(frame)
        # a symbol that names a colour outside the two candidates
        p = self.pre('w1h.plan', [(2, 1, 'Badge?Water/Fire')])
        self.assertEqual(p._resolve_unsure_badges(frame, found, badges._replace(refused={cell: ('Water/Fire', badges.refused[cell][1])}), {}), {})
        # another mark on the cell (a second label), another reason (a glow), a GO tag on the board
        p = self.pre('w1h.plan', [(2, 1, 'Badge?Heart/Fire'), (2, 1, 'Water^')])
        self.assertEqual(p._resolve_unsure_badges(frame, found, badges, {}), {})
        p = self.pre('w1h.plan', [(2, 1, 'Badge?Heart/Fire')])
        glow = badges._replace(refused={cell: ('Heart/Fire', 'glow or overlay: saturation 87 outside 100..192')})
        self.assertEqual(p._resolve_unsure_badges(frame, found, glow, {}), {})
        class Go:   # a GO tag is on the board: the spikes may be a real END mark
            go = (0, 0)
            position = ()
        self.assertEqual(p._resolve_unsure_badges(frame, Go(), badges, {}), {})

    def test_the_typed_letter_stands_only_off_the_route_and_off_the_first_batch(self):
        """The behaviour rule for a cell that the symbol cannot read: the plan letter is one of the two candidates AND the plan proves the cell is not played in the first batch."""
        frame, badges = self.badges('w1.ref.raw', False)
        blank = frame.copy()
        blank[620 + 90:620 + 180, 180:270] = 40   # cell 2,1: no symbol
        cell = (2, 1)
        found = marks.analyse(blank)
        refused = badges._replace(refused={cell: ('Heart/Fire', 'best colour Heart has 0.60 of the votes (need 0.7)')})
        base = (ARENA / 'w1h.plan').read_text(encoding='utf-8-sig')
        def plan(first, path):
            text = re.sub(r'\[TOS\] FIRST_WAVE_CLEARED=.*', '[TOS] FIRST_WAVE_CLEARED=' + first, base)
            return re.sub(r'\[TOS\] PATH=.*', '[TOS] PATH=' + path, text)
        def run(text):
            p = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text), plan_text=text)
            p._flagged = [(2, 1, 'Badge?Heart/Fire')]
            return p._resolve_unsure_badges(blank, found, refused, {}), p
        got, p = run(plan('0,0 1,0 5,0', '4,2 4,1 5,1 5,2'))
        self.assertEqual(got, {cell: 'h'})
        self.assertTrue(any('typed letter h is one of the two candidates' in n for n in p.notes), p.notes)
        self.assertEqual(run(plan('0,0 2,1 5,0', '4,2 4,1 5,1 5,2'))[0], {})   # in the first batch
        self.assertEqual(run(plan('0,0 1,0 5,0', '4,2 3,2 3,1 2,1'))[0], {})   # on the route
        wrong = re.sub(r'(\[TOS\] BOARD_ROW1=Fire,Fire,)Heart', r'\1Water', plan('0,0 1,0 5,0', '4,2 4,1 5,1 5,2'))
        self.assertEqual(run(wrong)[0], {})   # the letter is not a candidate


class DropSymbolBadges(unittest.TestCase):
    """Review 96 round 1 (High): inspect_cells drops from the reader's BADGE_REFUSED / BADGE_UNSURE lines only the entries of the cells that the symbol decided, entry by entry."""
    LINE = '[TOS] BADGE_REFUSED=2,1:Heart/Fire (6 bright-red spikes around the cell (clean cells at most 5): END mark); 5,4:Light/Fire (7 bright-red spikes around the cell: END mark)'

    def test_only_the_entry_of_the_decided_cell_goes(self):
        got = turn.drop_symbol_badges('first\n' + self.LINE + '\nlast', {(2, 1)})
        self.assertEqual(got.splitlines()[1], '[TOS] BADGE_REFUSED=5,4:Light/Fire (7 bright-red spikes around the cell: END mark)')

    def test_a_line_with_no_entry_left_goes_and_another_cell_keeps_its_line(self):
        self.assertNotIn('BADGE_REFUSED', turn.drop_symbol_badges(self.LINE, {(2, 1), (5, 4)}))
        self.assertEqual(turn.drop_symbol_badges(self.LINE, {(0, 0)}), self.LINE)
        self.assertEqual(turn.drop_symbol_badges(self.LINE, set()), self.LINE)

    def test_an_unsure_line_keeps_its_tail_when_an_entry_stays(self):
        line = '[TOS] BADGE_UNSURE=1,1:Water/Dark (x); 2,2:Heart/Fire (y) (the old reading of the cell stays; the badge rule does not cover it)'
        self.assertEqual(turn.drop_symbol_badges(line, {(1, 1)}), '[TOS] BADGE_UNSURE=2,2:Heart/Fire (y) (the old reading of the cell stays; the badge rule does not cover it)')


@unittest.skipIf(SHOTS is None or not (SHOTS / 'free-1218/b_goend/s2.png').is_file(), 'free-1218 is not on this machine')
class GoEndBadgeBoard(unittest.TestCase):
    def test_the_refused_end_cell_of_a_badge_board_still_stops_the_tool(self):
        """free-stage b_goend s2 (END on a Light with the badge: `BADGE_REFUSED=5,4:Light/Fire ... END mark`): master stops; so does this branch (the round-1 High: it went on)."""
        for name in ('s2.png', 's5.png'):
            with self.subTest(name):
                with self.assertRaisesRegex(turn.Stop, r'cells_refused:.*BADGE_REFUSED=5,4:Light/Fire'):
                    turn.inspect_cells(shock_colour.load(SHOTS / 'free-1218/b_goend' / name), turn.atlas(), 90)

    def test_go_on_an_enhanced_heart_still_stops(self):
        with self.assertRaisesRegex(turn.Stop, 'mark_colour_unreadable:0,0'):
            turn.inspect_cells(shock_colour.load(SHOTS / 'free-1218/b_goend28/s1.png'), turn.atlas(), 90)


@SKIP
class Tool(unittest.TestCase):
    """The tool path (turn.inspect_cells): the cells the symbol names are passed as marks."""
    def test_the_unsure_badge_cell_and_the_black_and_white_boards_pass_inspect_cells(self):
        for frame, want in ((shock_colour.load(ARENA / 'w1.ref.raw'), {(2, 1): 'Heart'}),
                            (shock_colour.load(STORY / 'b1.ref.png'), {(0, 0): 'Light', (2, 0): 'Wood', (4, 0): 'Water'}),
                            (shock_colour.load(STORY / 'b2.png'), {(0, 0): 'Water', (1, 0): 'Dark', (2, 0): 'Fire'})):
            labels = turn.inspect_cells(frame, turn.atlas(), 90)
            for (x, y), name in want.items():
                self.assertEqual(labels[6 * y + x], name)

    def test_the_dragon_board_with_pale_water_gems_still_stops(self):
        with self.assertRaises(turn.Stop):
            turn.inspect_cells(shock_colour.load(STORY / 'm1c.png'), turn.atlas(), 90)

    def test_mark_info_exempts_only_what_the_symbols_name(self):
        info = turn.mark_info(shock_colour.load(STORY / 'm1c.png'))
        self.assertEqual(len(info['exempt']), 27)
        self.assertEqual(info['exempt'][(5, 1)], 'Dark')
        self.assertNotIn((0, 0), info['exempt'])


if __name__ == '__main__':
    unittest.main()
