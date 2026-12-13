"""Work order 82: three fixes from the first live use of the level-up tool (2026-12-13), replayed on the recorded frames of that evening.

Frames (read-only, main folder phone/screenshots/daji-level): probe2/005-before.png = 強化合成 on the 技能強化 tab (the screen opens there every time);
probe2/006-before.png = the 等級強化 list; 08.png = the QUANTITY SELECTOR over tile 0,0 (CLEAR, -, green count 1, +, MAX; panel Lv. MAX, +10,170,000,
累計經驗值 8,000,000 Exp, 所需金幣 100); APPROVED.json = the plan of that evening (one Wood 6,000,000 item, factor 1.0, max fee 0). The grid, detail page
and popup frames are those of test_growth_window (sun-play of the same evening). OCR replays the committed cache (ocr_cache).

What the frames PROVE and what is DERIVED / SYNTHETIC here:
 - proven: the selector over tile 0,0 and its panel (08.png); the skill list and the level list (005/006); the 6,000,000 x 1.5 x 1.13 = 10,170,000 sum.
 - DERIVED: the selector over any other tile (the same offsets from the tile centre: synthetic frames below paste the column of 08.png at another tile place
   on a darkened level list); the tab race frame (tab 等級強化 lit but the SKILL list still shown: the level frame with the list band of the skill frame; the
   live run saw the skill list 4 s after the tap, the frame of that moment was not saved).
 - NOT phone-proven: the + - CLEAR MAX buttons, the way to close the selector, a panel with a level below the cap (format derived), a second unit.
No phone, no network, no wall-clock assertion (the fake clock only counts reads)."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import growth as gw  # noqa: E402
import growth_plan as gp  # noqa: E402
import growth_points as gpts  # noqa: E402
import growth_read as gr  # noqa: E402
import growth_selector as gs  # noqa: E402
import ocr_cache  # noqa: E402
import test_growth_tap as tt  # noqa: E402
import test_growth_window as tw  # noqa: E402

DAJI = next((p for p in (HERE.parents[3] / 'phone/screenshots/daji-level', Path(r'C:\Projects\autospinner\phone\screenshots\daji-level'))
             if (p / '08.png').is_file() and (p / 'probe2/005-before.png').is_file()), None)
need_frames = unittest.skipUnless(DAJI and tw.SUN, 'daji-level and sun-play frames not present')
POINTS = gpts.load()
_img, _real = {}, {}


def dframe(rel):
    if rel not in _img:
        _img[rel] = cv2.imread(str(DAJI / rel))
    return _img[rel].copy()


def real_read(img):
    """The real read (cached OCR) of a frame."""
    key = hashlib.md5(np.ascontiguousarray(img).tobytes()).digest()
    if key not in _real:
        ocr_cache.install()
        r = gr.read_image(img, gr.screen.engine(), 'frame')
        r.pop('_crop')
        _real[key] = r
    return copy.deepcopy(_real[key])


def race_frame():
    """The level tab is lit but the list is still the SKILL list (derived: level frame + the list band of the skill frame)."""
    img = dframe('probe2/006-before.png')
    img[gr.LIST_TOP:gr.LIST_BOTTOM] = dframe('probe2/005-before.png')[gr.LIST_TOP:gr.LIST_BOTTOM]
    return img


def empty_list_frame():
    img = dframe('probe2/005-before.png')
    img[gr.LIST_TOP:gr.LIST_BOTTOM] = img[gr.LIST_TOP + 1020:gr.LIST_TOP + 1021]     # one flat line of the empty part of the list: no tiles
    return img


def selector_at(col, row):
    """DERIVED, synthetic: the selector column of 08.png (tile 0,0) pasted over another tile place of the darkened level list."""
    sel = dframe('08.png')
    base = (dframe('06.png').astype(np.float32) * .42).astype(np.uint8)
    strip = sel[270:830, 40:195]
    dx, dy = gr.CENTERS[col] - gr.CENTERS[0], row * 179
    out = base.copy()
    y1, x1 = 270 + dy, 40 + dx
    out[y1:y1 + strip.shape[0], x1:x1 + strip.shape[1]] = strip
    return out


class Game82(tw.LiveGame):
    """The live screens of 2026-12-13 plus the behaviour the evening showed: the screen opens on the skill tab; after a tap on 等級強化 the skill list can
    stay for `lag` captures; one tap on tile 0,0 opens the selector (08.png). tab_mode: 'switch' (the list changes after lag captures), 'never' (it never does),
    'lit_never' (the tab lights but the skill list stays for ever)."""

    def __init__(self, lag=0, tab_mode='switch', show_lag=0, open_lag=0, selector=None, recolour=None):
        super().__init__(preview=None)
        self.state = ('level', False)                      # tile_at() uses the 13 tiles of the level list (same grid as every list)
        self.recolour = recolour or {}
        self.lag, self.tab_mode, self.show_lag, self.open_lag = lag, tab_mode, show_lag, open_lag
        self.gstate, self.queue, self.captures, self.selector = 'skill', [], 0, selector
        self.tab_taps = self.tile_taps = 0

    def tap(self, x, y):
        if self.screen != 'growth':
            if self.screen == 'popup':
                self.gstate, self.queue = 'skill', ['empty'] * self.open_lag
            return super().tap(x, y)
        self.inputs.append(('tap', x, y))
        assert not (gr.CONFIRM[0] <= x <= gr.CONFIRM[2] and gr.CONFIRM[1] <= y <= gr.CONFIRM[3]), 'the 確定 button was tapped'
        assert self.gstate not in ('selector',) and not self.gstate.startswith('sel'), f'a tap at {x},{y} on the open selector'
        if 410 <= y <= 480:
            self.tab_taps += 1
            want = 'level' if x < 540 else 'skill'
            if self.tab_mode == 'never':
                return
            if self.tab_mode == 'lit_never':
                self.gstate, self.queue = 'race', []
                return
            self.queue = ['race'] * self.lag if want == 'level' else []
            self.gstate = want
        elif 270 <= y <= 330 and 650 <= x <= 915:
            self.queue = ['race_all'] * self.show_lag
            self.gstate = 'level_all' if self.gstate in ('level', 'race_all') else self.gstate
        else:
            t = self.tile_at(x, y) if self.gstate in ('level', 'level_all') else None
            assert t is not None, f'tap {x},{y} is on no tile of the level list'
            self.tile_taps += 1
            col, line = t
            self.gstate = 'selector' if (col, line) == (0, 0) and self.selector is None else f'sel{col},{line}'

    def current(self):
        if self.screen != 'growth':
            return super().current()
        self.captures += 1
        key = self.queue.pop(0) if self.queue else self.gstate
        if key == 'skill':
            return dframe('probe2/005-before.png')
        if key == 'level':
            return dframe('probe2/006-before.png')
        if key == 'race':
            return race_frame()
        if key == 'empty':
            return empty_list_frame()
        if key == 'level_all':
            return tw.frame('growth-read/05-after.png')
        if key == 'race_all':                                    # the check box is on, the list is still the OFF list
            img = tw.frame('growth-read/05-after.png')
            img[gr.LIST_TOP:gr.LIST_BOTTOM] = tw.frame('growth-read/04-after.png')[gr.LIST_TOP:gr.LIST_BOTTOM]
            return img
        if key == 'selector':
            return dframe('08.png')
        if key.startswith('sel'):
            col, line = (int(v) for v in key[3:].split(','))
            return selector_at(col, line)
        raise AssertionError(key)

    def read_fn(self, img):
        r = real_read(img)
        for m in r['materials']:
            if tuple(m['tile']) in self.recolour:
                m['attribute'] = self.recolour[tuple(m['tile'])]
        return r


CAP_WINDOW = dict(target_level=97, level_min=95, level_max=99)     # a window that reaches the cap: Lv. MAX is inside it


def data(rows, window=None, max_fee=100, factor=1.695, need=8_000_000, name=tw.NAME):
    plan = dict(goal='level', need=need, factor=factor, reached=True, total=0, selection=rows, reserved=[])
    if window:
        plan['window'] = window
    return gw.wrap(tw.daji_read(), plan, 2770, [2, 4], max_fee, 'user, test', name=name)


def row(value=6_000_000, factor=1.695, tile=(0, 0), attribute='木', count=1, owned=10, proven=True):
    return dict(value=value, attribute=attribute, count=count, owned=owned, tile=list(tile), factor=factor, proven=proven)


def run(game, plan, **kw):
    kw.setdefault('max_taps', 1)
    kw.setdefault('tap_rule', None)
    return tw.run_live(game, plan, **kw)


def texts(log):
    return '\n'.join(log)


@need_frames
class TabRace(unittest.TestCase):
    """Fix A: after a tab tap, wait for the wanted tab AND the changed list; only then read."""

    def test_the_race_frame_is_what_the_reader_calls_level_tab_with_the_skill_list(self):
        r = real_read(race_frame())
        self.assertEqual((r['tab'], r['materials'][0]['value'], r['materials'][0]['owned']), ('level', 23260, 2))   # the live stop: "shows Exp 23,260"
        s = real_read(dframe('probe2/006-before.png'))
        self.assertEqual((s['tab'], s['materials'][0]['value']), ('level', 6_000_000))

    def test_the_skill_list_after_the_tap_is_waited_for_then_the_run_passes(self):
        for lag in (0, 1, 3, 6):
            game = Game82(lag=lag)
            code, g, log, files = run(game, data([row()]))
            self.assertEqual(code, 7, (lag, log))                   # the probe of the selector: nothing stopped on the list
            self.assertEqual((game.tab_taps, game.tile_taps), (1, 1), 'the tab is tapped ONCE and never again')
            self.assertFalse(any('the screen shows Exp 23,260' in line for line in log), log)
            kinds = [s[0] for s in game.sent]
            self.assertEqual(kinds.count('tab_level'), 1)

    def test_a_list_that_never_changes_stops_before_any_tile_and_the_wait_is_bounded(self):
        for mode in ('never', 'lit_never'):
            game = Game82(tab_mode=mode)
            code, g, log, files = run(game, data([row()]))
            self.assertEqual(code, 3, (mode, log))
            self.assertEqual(game.tile_taps, 0, 'no tile is tapped')
            self.assertEqual(game.tab_taps, 1, 'the tab tap is not repeated')
            self.assertLessEqual(game.captures, gw.LIST_POLLS + 12, 'bounded number of captures')
            text = texts(log)
            self.assertIn('after the tab tap', text)
            self.assertTrue('tab is not lit' in text or 'still the list from before the tap' in text, text)
            self.assertIn('no material was tapped', text)

    def test_wait_list_needs_two_equal_reads_in_a_row(self):
        game = Game82(lag=0)
        code, g, log, files = run(game, data([row()]))
        self.assertEqual(code, 7, log)
        self.assertGreaterEqual(game.captures, 4)                   # open: 2 reads, after the tab tap: 2 reads, then the tile tap

    def test_the_same_wait_follows_show_all_and_the_opening_of_the_screen(self):
        read = tw.state_read(('level', True))
        plan = tw.gp.plan_window(read, 90, factor=1.0)              # list with 顯示所有 ON
        approved = tw.approved(read, plan)
        self.assertTrue(approved['list']['show_all'])
        game = Game82(lag=2, show_lag=3, open_lag=2)
        code, g, log, files = run(game, approved)
        kinds = [s[0] for s in game.sent]
        self.assertIn('tab_level', kinds)
        self.assertIn('show_all', kinds)
        self.assertEqual(kinds.count('show_all'), 1)
        self.assertEqual(game.gstate.startswith('sel') or game.gstate == 'selector', game.tile_taps > 0)
        self.assertFalse(any('captures' in line for line in log), log)           # no list wait ran out

    def test_show_all_that_never_gets_its_list_stops(self):
        read = tw.state_read(('level', True))
        approved = tw.approved(read, tw.gp.plan_window(read, 90, factor=1.0))
        game = Game82(lag=0, show_lag=10 ** 6)
        code, g, log, files = run(game, approved)
        self.assertEqual(code, 3, log)
        self.assertEqual(game.tile_taps, 0)
        self.assertIn('after the 顯示所有 tap', texts(log))
        self.assertLessEqual(game.captures, gw.LIST_POLLS + 12)

    def test_an_empty_list_while_the_screen_opens_is_not_read_as_the_list(self):
        game = Game82(lag=0, open_lag=3)
        code, g, log, files = run(game, data([row()]))
        self.assertEqual(code, 7, log)


@need_frames
class SelectorScreen(unittest.TestCase):
    """Fix B: the quantity selector is a known screen."""

    def test_frame_08_is_the_selector_with_count_1_and_the_panel(self):
        img = dframe('08.png')
        self.assertEqual(gw.classify(img), 'selector')
        ocr_cache.install()
        r = gs.read(gr.screen.engine(), img, (0, 698), '08.png')
        self.assertEqual(r['count'], 1)
        self.assertEqual((r['level'], r['gain'], r['cumulative_exp'], r['fee'], r['bonus_percent']), ('MAX', 10_170_000, 8_000_000, 100, 13))
        self.assertEqual((r['tile_centre'], r['col']), ((116, 608), 0))
        self.assertEqual(sorted(r['controls']), ['clear', 'max', 'minus', 'plus'])
        # PROVEN here: the five controls sit in one column over tile 0,0 at these distances from its centre
        self.assertEqual({n: (c[0] - r['tile_centre'][0], c[1] - r['tile_centre'][1]) for n, c in r['controls'].items()},
                         {'clear': (0, -285), 'minus': (0, -158), 'plus': (0, 41), 'max': (0, 168)})

    def test_the_panel_of_a_selection_is_not_read_as_the_distance_to_the_cap(self):
        r = real_read(dframe('08.png'))
        self.assertIsNone(r['exp_to_max'])                          # 8,000,000 is the 累計經驗值 here, by chance the same number as the Exp to the cap
        self.assertEqual((r['cumulative_exp'], r['gain'], r['level_shown'], r['fee']), (8_000_000, 10_170_000, 'MAX', 100))
        self.assertEqual(r['skill_exp_to_max'], 8260)

    def test_normal_screens_are_no_selector_and_the_normal_panel_is_unchanged(self):
        for rel in ('06.png', 'probe2/005-before.png', 'probe2/006-before.png', 'cmd-now.png', 'cmd-after.png', '03-after.png'):
            img = dframe(rel)
            self.assertEqual(gw.classify(img), 'growth', rel)
            self.assertFalse(gs.find(img)['found'], rel)
            r = real_read(img)
            self.assertEqual((r['gain'], r['level_shown'], r['cumulative_exp']), (None, None, None), rel)
        r = real_read(dframe('06.png'))
        self.assertEqual((r['exp_to_max'], r['target']['level'], r['target']['max_level'], r['fee']), (8_000_000, 1, 99, 0))

    def test_the_selector_follows_the_tile_derived_not_hard_coded(self):
        ocr_cache.install()
        for col, row_ in ((1, 0), (2, 1), (4, 0), (3, 3), (0, 2)):
            img = selector_at(col, row_)
            found = gs.find(img)
            self.assertTrue(found['found'], (col, row_, found['reason']))
            self.assertEqual((found['col'], found['tile_centre']), (col, (gr.CENTERS[col], 608 + 179 * row_)), (col, row_))
            exp_y = 698 + 179 * row_
            gs.read(gr.screen.engine(), img, (col, exp_y), 'synthetic')            # the tapped tile = the tile it sits on: accepted
            wrong = (col + 1) % 5
            with self.assertRaises(gs.NotSelector) as cm:
                gs.read(gr.screen.engine(), img, (wrong, exp_y), 'synthetic')
            self.assertIn('the tile that was tapped', str(cm.exception))
            with self.assertRaises(gs.NotSelector):
                gs.read(gr.screen.engine(), img, (col, exp_y + 179), 'synthetic')

    def test_a_selector_in_pieces_or_in_the_wrong_column_is_not_found(self):
        img = dframe('08.png')
        no_max = img.copy()
        no_max[740:810, 70:165] = 30
        self.assertFalse(gs.find(no_max)['found'])
        self.assertIn('CLEAR / MAX', gs.find(no_max)['reason'])
        no_plus = img.copy()
        no_plus[610:690, 70:165] = 30
        self.assertFalse(gs.find(no_plus)['found'])
        self.assertIn('plus', gs.find(no_plus)['reason'])
        self.assertEqual(gw.classify(no_plus), 'other')
        self.assertFalse(gs.find(np.zeros((100, 100, 3), np.uint8))['found'])

    def test_the_unseen_level_format_is_derived_and_says_so(self):
        source = (HERE / 'growth_read.py').read_text(encoding='utf-8')
        self.assertIn('NOT seen on a frame', source)
        self.assertIn('NOT PROVEN', json.dumps(POINTS.raw['points']['selector_plus']))

    def test_dry_run_on_the_selector_frame_sends_nothing_and_reads_it(self):
        game = Game82()
        game.screen, game.gstate = 'growth', 'selector'
        code, g, log, files = run(game, data([row()]), dry=True)
        self.assertEqual((code, game.inputs), (0, []), log)
        self.assertTrue(any('DRY: the quantity selector is open' in line and 'count 1' in line and '+ 10170000 Exp' in line and '所需金幣 100' in line for line in log), log)


@need_frames
class SelectorRun(unittest.TestCase):
    """Fix B and D on the live flow: tile tap -> selector -> read -> compare -> stop. Nothing is tapped on the selector; 確定 never."""

    def check_stop(self, game):
        last = game.sent[-1]
        self.assertEqual(last[0], 'tile', 'the last input is the tile tap: nothing was tapped on the selector')
        self.assertEqual(sum(1 for s in game.sent if s[0] == 'tile'), 1)
        tt.never_forbidden(self, game)

    def test_probe_one_tile_one_tap_the_selector_is_read_and_the_run_ends_with_exit_7(self):
        game = Game82(lag=2)
        code, g, log, files = run(game, data([row()]))
        self.assertEqual(code, 7, log)
        text = texts(log)
        for word in ('SELECTOR on tile 0,0', 'count 1', '+ 10,170,000 Exp', '所需金幣 100', 'measured factor 1.695', 'The selector is OPEN',
                     'selector_close', 'never tapped', gw.USER_ONLY):
            self.assertIn(word, text)
        self.assertIn('final.png', files)
        self.check_stop(game)
        self.assertEqual(game.tile_taps, 1)

    def test_the_fee_ceiling_is_checked_against_the_panel(self):
        game = Game82()
        code, g, log, files = run(game, data([row()], max_fee=99))
        self.assertEqual(code, 5, log)
        self.assertIn('fee 100 on the panel is above the plan ceiling --max-fee 99', texts(log))
        self.check_stop(game)
        code, _, log, _ = run(Game82(), data([row()], max_fee=100))
        self.assertEqual(code, 7, log)                               # equal to the ceiling is allowed
        code, _, log, _ = run(Game82(), data([row()], max_fee=0))    # the fee of the evening's plan
        self.assertEqual(code, 5, log)

    def test_a_panel_that_differs_by_more_than_one_percent_stops_and_reports_the_measured_factor(self):
        for wrong in (1.0, 1.5, 1.13, 1.8):
            game = Game82()
            code, g, log, files = run(game, data([row(factor=wrong)], window=CAP_WINDOW))
            self.assertEqual(code, 5, (wrong, log))
            text = texts(log)
            self.assertIn('FACTOR MISMATCH', text)
            self.assertIn('MEASURED FACTOR 1.695', text)
            self.assertIn('--factor 1.695', text)
            self.assertIn('do NOT continue on this plan', text)
            self.assertNotIn('PROBE DONE', text)
            self.check_stop(game)

    def test_inside_one_percent_is_accepted(self):
        for ok in (1.695, 1.693, 1.70, 1.6783):                      # 6,000,000 x f against 10,170,000: within 1 percent for f from 1.67822 to 1.71212
            code, _, log, _ = run(Game82(), data([row(factor=ok)], window=CAP_WINDOW))
            self.assertEqual(code, 7, (ok, log))
        code, _, log, _ = run(Game82(), data([row(factor=1.6779)], window=CAP_WINDOW))
        self.assertEqual(code, 5, log)

    def test_another_colour_reports_factor_for(self):
        plan = data([row(attribute='水', proven=False, factor=1.13)], window=CAP_WINDOW)
        game = Game82(recolour={(0, 0): '水'})                       # the screen shows the tile as a 水 item (only the Wood list was recorded)
        code, _, log, _ = run(game, plan)
        self.assertEqual(code, 5, log)
        self.assertIn('--factor-for 水=1.695', texts(log))

    def test_lv_max_is_refused_for_a_window_below_the_cap(self):
        window = dict(target_level=90, level_min=85, level_max=95)
        game = Game82(lag=1)
        code, g, log, files = run(game, data([row()], window=window))
        self.assertEqual(code, 6, log)
        text = texts(log)
        self.assertIn('the panel shows Lv. MAX (the level cap 99)', text)
        self.assertIn('outside the window Lv 85..95', text)
        self.assertIn('The selector is OPEN and NOTHING was tapped on it', text)
        self.assertNotIn('PROBE DONE', text)
        self.assertNotIn('READY', text)
        self.assertIn('final.png', files)
        self.check_stop(game)

    def test_lv_max_is_fine_for_a_window_that_reaches_the_cap(self):
        window = dict(target_level=99, level_min=95, level_max=99)
        code, _, log, _ = run(Game82(), data([row()], window=window))
        self.assertEqual(code, 7, log)

    def test_the_plan_of_the_evening_is_refused_with_every_reason(self):
        """daji-level/APPROVED.json: one Wood 6,000,000 item, factor 1.0, max fee 0, window 85..95. The tool now ends with exit 6 and names the reasons."""
        evening = json.loads((DAJI / 'APPROVED.json').read_text(encoding='utf-8'))
        game = Game82(lag=2)
        code, g, log, files = run(game, evening)
        self.assertEqual(code, 6, log)
        text = texts(log)
        self.assertIn('Lv. MAX', text)
        self.assertIn('FACTOR MISMATCH', text)
        self.assertIn('MEASURED FACTOR 1.695', text)
        self.assertIn('fee 100 on the panel is above the plan ceiling --max-fee 0', text)
        self.check_stop(game)
        self.assertEqual(game.tile_taps, 1)

    def test_probe_order_smallest_item_first_for_a_window_plan(self):
        window = dict(target_level=90, level_min=85, level_max=95)
        rows = [row(6_000_000, tile=(0, 0)), row(1_000_000, tile=(1, 0), owned=46), row(550_000, tile=(2, 0), owned=16)]
        game = Game82()
        run(game, data(rows, window=window))
        taps = [s for s in game.sent if s[0] == 'tile']
        self.assertEqual(len(taps), 1)
        self.assertEqual(taps[0][1], gr.CENTERS[2], 'the first tile is the 550,000 item (tile 2,0), not the first row')
        # a plan that is not a window plan keeps its own order
        game = Game82()
        run(game, data(rows))
        self.assertEqual([s for s in game.sent if s[0] == 'tile'][0][1], gr.CENTERS[0])

    def test_a_second_tap_never_happens_and_a_multi_unit_row_is_refused_without_the_rule(self):
        game = Game82()
        with self.assertRaises(gw.PlanError):
            run(game, data([row(count=2)]), max_taps=5)
        self.assertEqual(game.inputs, [])

    def test_an_unproven_factor_runs_only_as_the_one_unit_probe(self):
        plan = data([row(attribute='水', proven=False, factor=1.13)], window=CAP_WINDOW)
        loaded = gw.load_plan(plan)
        self.assertEqual([s['attribute'] for s in loaded['unproven']], ['水'])
        game = Game82()
        with self.assertRaises(gw.PlanError) as cm:
            run(game, plan, max_taps=60)
        self.assertIn('UNPROVEN', str(cm.exception))
        self.assertEqual(game.inputs, [])
        code, _, log, _ = run(Game82(recolour={(0, 0): '水'}), plan)  # the probe itself is allowed, and says so
        self.assertTrue(any(line.endswith('the first unit must show it on the panel') and 'UNPROVEN' in line for line in log), log)

    def test_the_old_rule_still_works_when_the_screen_stays_the_growth_screen(self):
        # the older fake games (test_growth_tap, test_growth_window) mark the tile and stay on the growth screen: that path is unchanged
        game = tw.LiveGame(preview=90)
        code, _, log, _ = tw.run_live(game, tw.approved(tw.daji_read(), tw.legacy_plan_window(tw.daji_read(), 90)), max_taps=60)
        self.assertEqual(code, 0, log)


@need_frames
class Planner(unittest.TestCase):
    """Fix C: effective Exp = tile value x attribute factor x (1 + bonus)."""

    def read(self, **over):
        r = tw.daji_read()
        r.update(over)
        return r

    def test_lv_1_to_about_90_on_this_card_needs_about_3_5_million_wood_exp(self):
        r = tw.daji_read()
        self.assertEqual(r['bonus_percent'], 13)
        plan = gp.plan_window(r, 90)
        w = plan['window']
        raw = sum(s['value'] * s['count'] for s in plan['selection'])
        self.assertTrue(3_400_000 <= raw <= 3_600_000, raw)                # about 3,500,000 Wood Exp (tile values)
        self.assertAlmostEqual(plan['factor'], 1.5 * 1.13, places=9)
        self.assertEqual(plan['total'], sum(s['exp_each'] * s['count'] for s in plan['selection']))
        self.assertTrue(w['exp_lo'] <= plan['total'] <= w['exp_hi'], (w, plan['total']))
        self.assertTrue(85 <= w['predicted_level'] <= 95)
        self.assertTrue(all(s['attribute'] == '木' and s['factor'] == plan['factor'] and s['proven'] is True for s in plan['selection']))
        self.assertTrue(all(s['value'] < gp.BIG_ITEM for s in plan['selection']))
        self.assertEqual(plan['exp_model']['bonus_percent'], 13)
        out = gp.text(plan)
        for word in ('x1.5 same colour', '+13% read from the screen', '1.695', 'another colour is UNPROVEN'):
            self.assertIn(word, out)
        # the six million item of the evening gives 10,170,000 > the window: it cannot be in the plan
        self.assertNotIn(6_000_000, [s['value'] for s in plan['selection']])
        loaded = gw.load_plan(tw.approved(r, plan))
        self.assertAlmostEqual(loaded['exp_total'], plan['total'], delta=len(plan['selection']))

    def test_the_bonus_is_read_from_the_screen_not_a_constant(self):
        a = gp.plan_window(self.read(bonus_percent=0), 90)
        b = gp.plan_window(self.read(bonus_percent=50), 90)
        self.assertAlmostEqual(a['factor'], 1.5)
        self.assertAlmostEqual(b['factor'], 2.25)
        raw = lambda p: sum(s['value'] * s['count'] for s in p['selection'])  # noqa: E731
        self.assertGreater(raw(a), raw(b))                                 # more bonus: fewer items
        with self.assertRaises(gp.PlanError) as cm:
            gp.plan_window(self.read(bonus_percent=None), 90)
        self.assertIn('強化經驗加成', str(cm.exception))

    def mixed(self):
        r = self.read()
        r['materials'] = [dict(m) for m in r['materials']] + [dict(tile=[0, 3], exp_y=1235, attribute='水', value=1_000_000, owned=20, owned_read='glyphs')]
        return r

    def test_another_colour_is_not_planned_as_proven(self):
        r = self.mixed()
        plan = gp.plan_window(r, 90)
        self.assertNotIn('水', [s['attribute'] for s in plan['selection']])
        self.assertTrue(any(x['attribute'] == '水' and 'UNPROVEN' in x['why'] for x in plan['reserved']), plan['reserved'])
        # opt in: the item may be planned, marked UNPROVEN, listed and warned
        r2 = self.mixed()
        r2['materials'] = [m for m in r2['materials'] if m['attribute'] == '水']
        plan2 = gp.plan_window(r2, 90, allow_other=True, margin=2)
        self.assertTrue(plan2['reached'])
        self.assertTrue(all(s['proven'] is False and s['attribute'] == '水' for s in plan2['selection']))
        self.assertEqual({u['attribute'] for u in plan2['unproven']}, {'水'})
        self.assertTrue(any('UNPROVEN Exp factor' in w for w in plan2['warnings']))
        self.assertIn('UNPROVEN factor', gp.text(plan2))
        self.assertAlmostEqual(plan2['selection'][0]['factor'], 1.13)    # the attribute part is an ASSUMPTION of the opt-in only
        loaded = gw.load_plan(tw.approved(r2, plan2))
        self.assertTrue(loaded['unproven'])

    def test_a_measured_factor_replaces_the_model_and_makes_the_colour_proven(self):
        r = self.mixed()
        r['materials'] = [m for m in r['materials'] if m['attribute'] == '水']
        plan = gp.plan_window(r, 90, factors_for={'水': 1.7}, margin=1)
        self.assertTrue(plan['reached'])
        self.assertTrue(all(s['proven'] is True and s['factor'] == 1.7 for s in plan['selection']))
        self.assertFalse(plan['unproven'])
        plan = gp.plan_window(tw.daji_read(), 90, factor=1.695)               # --factor = the measured total of the card colour
        self.assertAlmostEqual(plan['factor'], 1.695)

    def test_cli_flags(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'read.json'
            path.write_text(json.dumps([self.mixed()]), encoding='utf-8')
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(gp.main([str(path), '--target-level', '90', '--factor-for', '水']), 2)
            self.assertIn('ATTR=NUMBER', err.getvalue())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(gp.main([str(path), '--target-level', '90', '--factor-for', '水=1.7', '--json']), 0)
            self.assertAlmostEqual(json.loads(out.getvalue())['factor'], 1.695)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(gp.main([str(path), '--json']), 0)         # the full level plan uses the model too
            full = json.loads(out.getvalue())
            self.assertAlmostEqual(full['factor'], 1.695)
            self.assertGreaterEqual(full['total'], 8_000_000)
            self.assertNotIn('水', [s['attribute'] for s in full['selection']])

    def test_the_old_rules_without_a_screen_read_keep_factor_one(self):
        tiles = [dict(value=1_000_000, attribute='火', owned=10)]
        r = gp.plan(6_000_000, tiles, 'level', '火')
        self.assertEqual((r['reached'], r['total'], r['factor']), (True, 6_000_000, 1.0))


@need_frames
class PlanFile(unittest.TestCase):
    def test_rows_carry_their_factor_and_the_plan_file_checks_itself(self):
        window = dict(target_level=90, level_min=85, level_max=95, exp_lo=5_877_552, exp_hi=7_517_700)
        with self.assertRaises(gw.PlanError) as cm:
            gw.load_plan(data([row()], window=window))                      # 10,170,000 is above the window
        self.assertIn('above the window', str(cm.exception))
        loaded = gw.load_plan(data([row(1_000_000, factor=1.695, count=3, owned=46), row(550_000, tile=(2, 0), owned=16)], window=window))
        self.assertAlmostEqual(loaded['exp_total'], 3_000_000 * 1.695 + 550_000 * 1.695)
        self.assertEqual(loaded['total'], 3_550_000)
        for bad in (0, -1, 'x', True):
            with self.assertRaises(gw.PlanError):
                gw.load_plan(data([row(factor=bad)]))
        with self.assertRaises(gw.PlanError):
            gw.load_plan(data([row(proven='yes')]))

    def test_an_old_plan_file_without_row_factors_means_the_plan_factor(self):
        read = tw.daji_read()
        plan = tw.legacy_plan_window(read, 90)
        loaded = gw.load_plan(tw.approved(read, plan))
        self.assertTrue(all(s['factor'] == 1.0 for s in loaded['selection']))
        self.assertEqual(loaded['exp_total'], loaded['total'])


class Points(unittest.TestCase):
    def test_the_selector_points_are_in_the_table_with_their_status(self):
        for name in ('selector_plus', 'selector_minus', 'selector_clear'):
            self.assertIn('NOT PROVEN', POINTS.points[name]['status'], name)
            self.assertEqual(POINTS.points[name]['screen'], 'selector')
            self.assertTrue(POINTS.points[name].get('check') and POINTS.points[name].get('seen'), name)
        self.assertIn('NOT OBSERVED', POINTS.points['selector_close']['status'])
        self.assertIn('NEVER', POINTS.points['selector_max']['status'])
        # growth.py taps none of them: the growth.py points are the same seven as before
        self.assertEqual(set(POINTS.point_names('growth.py')), {'cell', 'detail_back', 'popup_fusion', 'tab_level', 'tab_skill', 'show_all', 'tile'})
        self.assertIn('selector', gpts.SCREENS)

    def test_no_send_names_a_selector_point(self):
        source = (HERE / 'growth.py').read_text(encoding='utf-8')
        self.assertNotIn("'selector_", source.replace("'selector_fn'", ''))

    def test_the_region_and_its_templates_are_checked_at_load(self):
        sel = POINTS.regions['selector']
        self.assertEqual(set(sel['templates']), {'clear', 'minus', 'plus', 'max'})
        for name, rel in sel['templates'].items():
            img = cv2.imread(str(POINTS.path.parent / rel))
            self.assertEqual(img.shape[:2], (2 * sel['template_half'],) * 2, name)
        self.assertIn('PROVEN for tile 0,0 only', sel['seen'])
        self.assertIn('DERIVED', sel['seen'])
        probe = gpts.Points.__new__(gpts.Points)
        probe.path = POINTS.path
        with self.assertRaises(gpts.PointsError):
            probe._check_selector(None)
        bad = json.loads(json.dumps(sel))
        bad['templates']['plus'] = 'missing.png'
        with self.assertRaises(gpts.PointsError) as cm:
            probe._check_selector(bad)
        self.assertIn('missing', str(cm.exception))

    @need_frames
    def test_the_offsets_are_what_frame_08_shows_from_the_tile_centre_of_tile_0_0(self):
        r = real_read(dframe('06.png'))
        first = r['materials'][0]
        centre = (gr.CENTERS[first['tile'][0]], first['exp_y'] + POINTS.regions['tile']['dy'])
        found = gs.find(dframe('08.png'))
        self.assertEqual(tuple(found['tile_centre']), centre)
        for name, (dx, dy) in POINTS.regions['selector']['offsets'].items():
            self.assertEqual(tuple(found['controls'][name][:2]), (centre[0] + dx, centre[1] + dy), name)

    def test_the_command_runs_help(self):
        run_ = subprocess.run([sys.executable, str(HERE / 'growth_selector.py'), '--help'], capture_output=True, timeout=170)
        self.assertEqual(run_.returncode, 0)


@need_frames
class Cli(unittest.TestCase):
    def test_growth_selector_cli_reads_frame_08(self):
        import contextlib
        import io
        ocr_cache.install()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = gs.main([str(DAJI / '08.png'), '--json'])
        self.assertEqual(code, 0)
        got = json.loads(out.getvalue())[0]
        self.assertEqual((got['count'], got['gain'], got['level'], got['fee']), (1, 10_170_000, 'MAX', 100))
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(gs.main([str(DAJI / '06.png')]), 2)
        self.assertIn('no quantity selector', err.getvalue())


class Recipe(unittest.TestCase):
    """Fix E: the recipe tells what the operator sees (selector, panel, fee, the 技能強化 start) and keeps its safety rules."""

    def section(self):
        text = (HERE.parent / 'SKILL.md').read_text(encoding='utf-8')
        start = text.index('## Level up a card')
        end = text.find('\n## ', start + 5)
        return text[start:end if end != -1 else None]

    def test_the_recipe_names_what_the_operator_sees_and_the_rules(self):
        section = self.section()
        for word in ('技能強化', 'quantity selector', 'CLEAR', 'MAX', '累計經驗值', '所需金幣', '100', '1.5', '1 percent', 'measured factor', 'Lv. MAX',
                     'NOT PROVEN', '--factor-for', '--allow-other-attribute', 'growth_selector.py', 'SMALLEST', 'USER', '確定', 'exit 7', 'selector_close'):
            self.assertIn(word, section, word)
        steps = [line for line in section.splitlines() if line[:2] in tuple(f'{n}.' for n in range(1, 10))]
        self.assertTrue(5 <= len(steps) <= 10, len(steps))
        for bad in ('clear it by hand', 'clear the selection by hand', 'unless you accept', '`--factor 1.13` when'):
            self.assertNotIn(bad, section)

    def test_the_documented_exit_codes_are_unchanged(self):
        doc = gw.__doc__
        for line in ('  0  done', '  2  usage or plan file error', '  3  stopped, no material was tapped', '  4  stopped after a material tap',
                     '  7  probe done', '  6  window plan', '  5  stopped and a selection may be LEFT'):
            self.assertIn(line, doc)
        self.assertIn('never taps 確定', doc)


if __name__ == '__main__':
    unittest.main()
