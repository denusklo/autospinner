"""Work order 67: growth.py drives the 強化合成 screen to the 確定 button and stops. Fake device, no phone, no network.

The fake device replays the frames recorded on 2026-12-09 (phone/screenshots/arena-task/run18 of the main folder: the grid,
the card detail page, the popup, the 強化合成 screen on the skill tab, on the level tab and with 顯示所有; run18/c1.png is a
dialog) and answers every tap the way the game did in that recording. The selection of material tiles was never recorded:
the fake game adds one unit per tap and draws a mark on the tile (the rule the tool is built for; the first live use checks it).
Frames after a tap are the recorded 16-after frame plus that mark; the panel numbers of those frames come from a scripted
read (the OCR reads the real frames only, from the committed cache). Every test asserts on the recorded input list that the
確定 button, 填滿經驗值 and the bottom bar were never tapped. Tests skip when the archive is absent."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import growth as gw  # noqa: E402
import growth_read as gr  # noqa: E402
import ocr_cache  # noqa: E402

sb = gw.sb
RUN18 = next((p for p in (HERE.parents[3] / 'phone/screenshots/arena-task/run18',
                          Path(r'C:\Projects\autospinner\phone\screenshots\arena-task\run18')) if (p / '16-after.png').is_file()), None)
need_frames = unittest.skipUnless(RUN18, 'run18 frames not present')

_img = {}
_enc = {}


def image(name):
    if name not in _img:
        _img[name] = cv2.imread(str(RUN18 / f'{name}.png'))
    return _img[name].copy()


def png(img, pad=0):
    key = (hashlib.md5(np.ascontiguousarray(img).tobytes()).digest(), pad)
    if key not in _enc:
        _enc[key] = cv2.imencode('.png', img, [cv2.IMWRITE_PNG_COMPRESSION, 0])[1].tobytes() + b'\0' * pad
    return _enc[key]


_real = {}


def real_read(img, name):
    if name not in _real:
        ocr_cache.install()
        r = gr.read_image(img, gr.screen.engine(), name)
        r.pop('_crop')
        _real[name] = r
    return copy.deepcopy(_real[name])


MARK = (7, 201)   # blue and red channel of the 2x2 marker pixel block in the top-left corner; green is the scripted read id
CONFIRM = gr.CONFIRM
GRID_CELL = (116, 1229)    # the 五河琴里 portrait of 13-before.png (col 0, row 3); the recorded tap was 117,1215


class FakeGame:
    """Replays the recorded screens. Taps are checked against the places the recording tapped."""

    def __init__(self, *, detail='e1', factor=1.0, dialog_after_units=None, misfire=None, undo_works=True, drop_taps=(), owned_live=None,
                 warn_after_units=None, fee_after_units=None, hide_selected=False, tap_error=None, read_error=None, no_mark=False):
        self.screen = 'grid'
        self.detail = detail
        self.inputs = []
        self.serial = 'fake'
        self.factor, self.dialog_after_units, self.misfire, self.undo_works = factor, dialog_after_units, misfire or {}, undo_works
        self.drop_taps, self.warn_after_units, self.fee_after_units = set(drop_taps), warn_after_units, fee_after_units
        self.tab, self.show = 'skill', False
        self.units = {}            # tile (col, line) -> units
        self.tile_taps = 0
        self.reads = {}
        self.base_img = image('16-after')
        self.base_read = real_read(self.base_img, '16-after')
        self.owned_live = owned_live or {}
        for m in self.base_read['materials']:
            if tuple(m['tile']) in self.owned_live:
                m['owned'] = self.owned_live[tuple(m['tile'])]
        self.hide_selected = hide_selected
        self.tap_error, self.read_error, self.no_mark = tap_error, read_error, no_mark
        self.stopped = lambda: False

    # --- the device seam of scan_backpack.Device
    def start_checks(self):
        pass

    def ready(self):
        pass

    def gate(self):
        pass

    def screencap(self):
        if self.dialog_after_units is not None and sum(self.units.values()) >= self.dialog_after_units and self.screen == 'growth':
            return png(image('c1'), 1)
        return png(self.current(), len(self.inputs) % 9)

    def current(self):
        if self.screen == 'grid':
            return image('13-before')
        if self.screen == 'detail':
            return image(self.detail)
        if self.screen == 'popup':
            return image('13-after')
        if self.units:
            return self.rendered()
        return image({('skill', False): '14-after', ('level', False): '15-after', ('level', True): '16-after'}[(self.tab, self.show)])

    def rendered(self):
        img = self.base_img.copy()
        read = copy.deepcopy(self.base_read)
        total = sum(m['value'] * self.units.get(tuple(m['tile']), 0) for m in read['materials'])
        read['exp_to_max'] = max(0, 6_000_000 - round(total * self.factor))
        read['_texts'] = []
        if self.warn_after_units is not None and sum(self.units.values()) >= self.warn_after_units:
            read['_texts'] = ['分解內容包含稀有或有潛力的封印卡']
        read['fee'] = 0
        if self.fee_after_units is not None and sum(self.units.values()) >= self.fee_after_units:
            read['fee'] = 500
        for m in read['materials']:
            n = self.units.get(tuple(m['tile']), 0)
            if n and not self.no_mark:
                cx = gr.CENTERS[m['tile'][0]]
                x1, y1 = cx - 70, m['exp_y'] - 165
                img[y1:y1 + 30, x1:x1 + 30] = (0, 255, 255)
        if self.hide_selected:     # a mark over the Exp text of a selected tile: the reader no longer finds it
            read['materials'] = [m for m in read['materials'] if tuple(m['tile']) not in self.units]
        sid = len(self.reads) + 1
        self.reads[sid] = read
        img[0:2, 0:2] = (MARK[0], sid, MARK[1])
        return img

    def read_fn(self, img):
        if self.read_error and sum(self.units.values()) >= self.read_error[0]:
            raise self.read_error[1]
        if img[0, 0][0] == MARK[0] and img[0, 0][2] == MARK[1]:
            return copy.deepcopy(self.reads[int(img[0, 0][1])])
        names = {('skill', False): '14-after', ('level', False): '15-after', ('level', True): '16-after'}
        r = real_read(img, names[(self.tab, self.show)])
        for m in r['materials']:
            if tuple(m['tile']) in self.owned_live:
                m['owned'] = self.owned_live[tuple(m['tile'])]
        return r

    def tile_at(self, x, y):
        for m in self.base_read['materials']:
            cx, cy = gw.tile_point(m['tile'][0], m['exp_y'])
            if abs(x - cx) <= 70 and abs(y - cy) <= 70:
                return tuple(m['tile'])
        return None

    def longpress(self, x, y, ms):
        self.inputs.append(('longpress', x, y))
        assert self.screen == 'grid' and ms >= 800 and abs(x - GRID_CELL[0]) <= 40 and abs(y - GRID_CELL[1]) <= 40, (x, y)
        self.screen = 'detail'

    def back(self):
        self.inputs.append(('back',))
        assert self.screen == 'detail'
        self.screen = 'grid'

    def tap(self, x, y):
        self.inputs.append(('tap', x, y))
        assert not (CONFIRM[0] <= x <= CONFIRM[2] and CONFIRM[1] <= y <= CONFIRM[3]), f'the 確定 button was tapped at {x},{y}'
        if self.screen == 'grid':
            assert abs(x - GRID_CELL[0]) <= 40 and abs(y - GRID_CELL[1]) <= 40, (x, y)
            self.screen = 'popup'
        elif self.screen == 'popup':
            assert 130 <= x <= 385 and 1215 <= y <= 1590, (x, y)
            self.screen = 'growth'
        elif self.screen == 'growth':
            if 410 <= y <= 480:
                self.tab = 'level' if x < 540 else 'skill'
            elif 270 <= y <= 330 and x >= 770:
                self.show = not self.show
            else:
                tile = self.tile_at(x, y)
                assert tile is not None, f'tap {x},{y} is on no tile'
                self.tile_taps += 1
                if self.tap_error and sum(self.units.values()) >= self.tap_error[0]:
                    raise self.tap_error[1]
                if self.tile_taps in self.drop_taps:
                    return
                tile = self.misfire.get(self.tile_taps, tile)
                if self.stopped() and self.undo_works and self.units.get(tile):
                    self.units[tile] -= 1
                    if not self.units[tile]:
                        del self.units[tile]
                elif not self.stopped():
                    self.units[tile] = self.units.get(tile, 0) + 1
                else:
                    self.units[tile] = self.units.get(tile, 0) + 1   # undo does not work: the tap adds
        else:
            raise AssertionError(f'tap on screen {self.screen}')


def make_plan(**over):
    """The plan: six units of the 1,000,000 tiles (3 of 水 tile 0,0 and 3 of 火 tile 1,0) = the 6,000,000 Exp to max."""
    read = real_read(image('16-after'), '16-after')
    read['tab'] = 'level'
    plan = dict(goal='level', need=6_000_000, factor=1.0, reached=True, total=6_000_000, selection=[
        dict(value=1_000_000, attribute='水', count=3, owned=52, tile=[0, 0]),
        dict(value=1_000_000, attribute='火', count=3, owned=42, tile=[1, 0])], reserved=[
        dict(value=70_000_000, attribute='水', owned=9, reserved=9, why='value 70,000,000 is reserved')])
    data = gw.wrap(read, plan, 11329, [0, 3], 0, 'user, test', name='五河琴里')
    for key, value in over.items():
        data[key] = value
    return data


def run_game(game, plan=None, dry=False, **kw):
    # Work order 81 round 3: the second-tap rule is explicit (this fake game adds a unit per tap: rule add) and the game version is checked.
    kw.setdefault('tap_rule', 'add')
    kw.setdefault('version_fn', lambda: gw.POINTS.version)
    log = []
    game.stopped = lambda: any(line.startswith('STOPPED') for line in log)
    plan = gw.load_plan(plan or make_plan())
    with tempfile.TemporaryDirectory() as tmp:
        code, g = gw.run(plan, Path(tmp) / 'run', game, dry=dry, say=log.append, read_fn=game.read_fn, sleep=lambda s: None,
                         number_fn=kw.pop('number_fn', None) or (lambda img: gw.inv.details(gr.screen.engine(), img, 'detail')['card_id']),
                         popup_fn=kw.pop('popup_fn', None) or (lambda img: gw.inv.details(gr.screen.engine(), img, 'popup')), **kw)
        files = sorted(p.name for p in (Path(tmp) / 'run').iterdir())
        actions = (Path(tmp) / 'run/actions.log').read_text(encoding='utf-8') if (Path(tmp) / 'run/actions.log').exists() else ''
    return code, g, log, files, actions


def in_box(x, y, box):
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += .7
        return self.t


def never_forbidden(test, game):
    for kind, *rest in game.inputs:
        if kind == 'tap':
            x, y = rest
            test.assertFalse(in_box(x, y, CONFIRM), f'the 確定 button position was tapped: {x},{y}')
            test.assertFalse(in_box(x, y, gw.FORBIDDEN['填滿經驗值 button']), f'填滿經驗值 tapped: {x},{y}')
            test.assertLess(y, 1790, f'the bottom bar was tapped: {x},{y}')


@need_frames
class Happy(unittest.TestCase):
    def test_whole_flow_to_the_confirm_button(self):
        game = FakeGame()
        code, g, log, files, actions = run_game(game, clock=Clock())
        self.assertEqual(code, 0, log)
        taps = [i for i in game.inputs]
        self.assertEqual(taps[0][0], 'longpress')
        self.assertEqual(taps[1], ('back',))
        self.assertEqual(taps[2][0], 'tap')
        self.assertTrue(130 <= taps[3][1] <= 385 and 1215 <= taps[3][2] <= 1590)          # 強化合成
        self.assertEqual(taps[4][1:], gw.TAB_POINTS['level'])                              # 等級強化
        self.assertEqual(taps[5][1:], gw.SHOW_ALL_POINT)                                   # 顯示所有
        tiles = taps[6:]
        self.assertEqual(len(tiles), 6)
        self.assertEqual([t[1] for t in tiles], [gr.CENTERS[0]] * 3 + [gr.CENTERS[1]] * 3)
        self.assertTrue(all(abs(t[2] - 608) <= 3 for t in tiles))                          # tile art of row 0
        never_forbidden(self, game)
        self.assertEqual(game.units, {(0, 0): 3, (1, 0): 3})
        self.assertTrue(any('READY' in line for line in log))
        self.assertTrue(any('確定 button was NOT pressed' in line for line in log))
        self.assertIn('final.png', files)
        self.assertIn('longpress', actions)
        self.assertEqual(sum(f.endswith('-before.png') for f in files), len(taps))

    def test_selected_tile_that_cannot_be_read_any_more(self):
        game = FakeGame(hide_selected=True)
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 0, log)
        self.assertEqual(game.units, {(0, 0): 3, (1, 0): 3})
        never_forbidden(self, game)

    def test_dry_run_sends_nothing(self):
        for start in ('growth16', 'grid', 'detail', 'popup'):
            game = FakeGame()
            game.screen = {'growth16': 'growth', 'grid': 'grid', 'detail': 'detail', 'popup': 'popup'}[start]
            if start == 'growth16':
                game.tab, game.show = 'level', True
            code, g, log, files, actions = run_game(game, dry=True)
            self.assertEqual(code, 0, (start, log))
            self.assertEqual(game.inputs, [], start)
            self.assertTrue(any('DRY: done, nothing sent' in line for line in log))

    def test_dry_run_on_the_level_tab_without_show_all_reports_the_switch(self):
        game = FakeGame()
        game.screen, game.tab, game.show = 'growth', 'level', False
        code, _, log, _, _ = run_game(game, dry=True)
        self.assertEqual((code, game.inputs), (0, []))
        self.assertTrue(any('differ from the plan' in line for line in log))

    def test_dry_run_unknown_screen_and_dialog(self):
        game = FakeGame(dialog_after_units=0)
        game.screen = 'growth'
        code, _, log, _, _ = run_game(game, dry=True)
        self.assertEqual((code, game.inputs), (3, []))
        self.assertTrue(any('not recognised' in line for line in log))


@need_frames
class Refusals(unittest.TestCase):
    def test_wrong_target_card_number(self):
        game = FakeGame(detail='a1')          # run18/a1.png: the detail page of 黃金蝦 No. 1819
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 3, log)
        self.assertEqual(game.inputs, [('longpress', *game.inputs[0][1:])])   # only the long-press: no BACK, no further input
        self.assertTrue(any('1819' in line and '11329' in line for line in log), log)
        never_forbidden(self, game)

    def test_dry_run_on_the_wrong_detail_page(self):
        game = FakeGame(detail='a1')
        game.screen = 'detail'
        code, _, log, _, _ = run_game(game, dry=True)
        self.assertEqual((code, game.inputs), (3, []))

    def test_a_popup_name_that_differs_is_a_note_when_the_card_number_matches(self):
        # Work order 81: the card NUMBER decides (read on the detail page of this run); the name is only noted.
        game = FakeGame()
        plan = make_plan()
        plan['target']['name'] = '村雨令音'
        code, _, log, _, _ = run_game(game, plan, clock=Clock())
        self.assertEqual(code, 0, log)
        self.assertTrue(any('NOTE: the popup shows' in line and '11329' in line for line in log), log)

    def test_a_popup_name_that_differs_refuses_when_the_number_was_not_read(self):
        game = FakeGame()
        game.screen = 'popup'                             # a dry run on the popup: the card number is not on it
        plan = make_plan()
        plan['target']['name'] = '村雨令音'
        code, _, log, _, _ = run_game(game, plan, dry=True)
        self.assertEqual((code, game.inputs), (3, []), log)
        game = FakeGame()
        code, _, log, _, _ = run_game(game, plan, clock=Clock(), number_fn=lambda img: '')
        self.assertEqual(code, 3, log)                    # the number cannot be read: nothing after the long-press
        self.assertEqual([i[0] for i in game.inputs], ['longpress'])

    def test_wrong_target_on_the_growth_screen(self):
        game = FakeGame()
        plan = make_plan()
        plan['plan']['need'] = 5_000_000
        code, _, log, _, _ = run_game(game, plan, clock=Clock())
        self.assertEqual(code, 3, log)
        self.assertEqual(len(game.inputs), 4)             # up to 強化合成; no tab, no tile
        self.assertTrue(any('exp_to_max' in line and '5,000,000' in line for line in log))

    def test_wrong_attribute_of_the_target(self):
        game = FakeGame()
        plan = make_plan()
        plan['target']['attribute'] = '水'
        code, _, log, _, _ = run_game(game, plan, clock=Clock())
        self.assertEqual(code, 3, log)
        self.assertEqual(game.tile_taps, 0)

    def test_missing_material(self):
        game = FakeGame()
        plan = make_plan()
        plan['plan']['selection'][1]['tile'] = [1, 7]      # a tile that is not on the screen
        code, _, log, _, _ = run_game(game, plan, clock=Clock())
        self.assertEqual(code, 3, log)
        self.assertEqual(game.tile_taps, 0)
        self.assertTrue(any('no such tile' in line for line in log))
        never_forbidden(self, game)

    def test_changed_value_attribute_and_count(self):
        for key, value, word in (('value', 1_100_000, 'Exp'), ('attribute', '光', 'attribute')):
            game = FakeGame()
            plan = make_plan()
            plan['plan']['selection'][0][key] = value
            plan['plan']['total'] = 6_000_000
            code, _, log, _, _ = run_game(game, plan, clock=Clock())
            self.assertEqual(code, 3, (key, log))
            self.assertEqual(game.tile_taps, 0)
        game = FakeGame(owned_live={(0, 0): 50})          # the live count is 50, the plan says 52
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 3, log)
        self.assertEqual(game.tile_taps, 0)
        self.assertTrue(any('count changed' in line for line in log))

    def test_dialog_over_the_screen_before_the_selection(self):
        game = FakeGame(dialog_after_units=0)
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 3, log)
        self.assertEqual(game.tile_taps, 0)
        self.assertLessEqual(len(game.inputs), 4)
        never_forbidden(self, game)

    def test_dialog_after_the_second_tap_leaves_the_selection(self):
        game = FakeGame(dialog_after_units=2)
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 5, log)
        self.assertEqual(game.tile_taps, 2)                # no input after the dialog showed
        self.assertTrue(any('do NOT press' in line for line in log))
        never_forbidden(self, game)

    def test_start_on_a_dialog_or_a_wrong_screen(self):
        game = FakeGame()
        game.screen = 'popup'
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual((code, game.inputs), (3, []))
        self.assertTrue(any('start on the ordinary backpack grid' in line for line in log))


@need_frames
class Mismatch(unittest.TestCase):
    # Work order 81 round 3 (review M2): this fake game follows the rule "a tap adds a unit", so a run NEVER taps a tile again (no undo):
    # a stop after a tap leaves the selection (exit 5) and says so. The undo by a second tap belongs to --tap-rule toggle (test_growth_window).
    def test_different_exp_stops_without_a_second_tap(self):
        game = FakeGame(factor=1.13)        # the game gives 113 percent: the plan expects 100 percent
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 5, log)
        self.assertEqual(game.units, {(0, 0): 1})
        self.assertEqual(game.tile_taps, 1)                # one unit, and NO undo tap
        self.assertTrue(any('NO UNDO' in line for line in log))
        self.assertTrue(any('SELECTION MAY BE LEFT' in line and gw.USER_ONLY in line for line in log))
        never_forbidden(self, game)

    def test_fee_above_the_ceiling(self):
        game = FakeGame(fee_after_units=2)
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 5, log)
        self.assertEqual(game.tile_taps, 2)                # two units, no undo tap
        self.assertTrue(any('fee' in line and 'ceiling' in line for line in log))

    def test_warning_text(self):
        game = FakeGame(warn_after_units=1)
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 5, log)
        self.assertEqual(game.tile_taps, 1)
        self.assertTrue(any('warning text' in line for line in log))

    def test_reserved_material_selected_by_a_misfire(self):
        game = FakeGame(misfire={2: (4, 0)})               # the second tap lands on the 暗 1,000,000 tile instead
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 5, log)
        self.assertEqual(game.tile_taps, 2)
        self.assertTrue(any('another tile changed' in line or 'expected' in line for line in log), log)
        never_forbidden(self, game)

    def test_tap_without_effect(self):
        game = FakeGame(drop_taps={1})
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 4, log)                     # nothing was selected: no tap is needed to undo anything
        self.assertTrue(any('no visible effect' in line for line in log))
        self.assertEqual(game.tile_taps, 1)

    def test_other_errors_after_a_tap_never_exit_2(self):
        import subprocess
        for name, game in (('adb failure on a tap', FakeGame(tap_error=(2, subprocess.CalledProcessError(1, 'adb')))),
                           ('KeyError in the read', FakeGame(read_error=(2, KeyError('fee')))),
                           ('ValueError in the read', FakeGame(read_error=(2, ValueError('bad')))),
                           ('Ctrl-C', FakeGame(read_error=(2, KeyboardInterrupt())))):
            code, _, log, _, _ = run_game(game, clock=Clock(), max_taps=60)
            self.assertEqual(code, 5, (name, log))
            self.assertTrue(any('SELECTION MAY BE LEFT' in line and 'do NOT press' in line for line in log), (name, log))
            never_forbidden(self, game)

    def test_error_before_any_tile_tap_is_exit_3(self):
        game = FakeGame(read_error=(0, KeyError('x')))
        game.screen = 'growth'
        game.tab, game.show = 'level', True
        # a start on the growth screen is refused (exit 3) before any error matters; an error in the first read still says "nothing tapped"
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 3, log)

    def test_no_selection_seen_but_panel_changed_is_exit_5(self):
        game = FakeGame(factor=0.0, fee_after_units=1, no_mark=True)    # exp stays, fee jumps, no mark on the tile
        code, _, log, _, _ = run_game(game, clock=Clock())
        self.assertEqual(code, 5, log)
        self.assertTrue(any('does not show the start values' in line for line in log), log)

    def test_cli_default_is_a_one_tap_probe(self):
        seen = []
        real_run, real_dev = gw.run, gw.sb.Device
        gw.run = lambda plan, run_dir, dev, **kw: (seen.append(kw), (0, None))[1]
        gw.sb.Device = lambda **kw: object()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                plan = Path(tmp) / 'p.json'
                plan.write_text(json.dumps(make_plan_nocache()), encoding='utf-8')
                for extra, want, rule in (([], 1, None), (['--proven'], gw.MAX_TAPS_DEFAULT, None), (['--max-taps', '3'], 3, None),
                                          (['--proven', '--tap-rule', 'add'], gw.MAX_TAPS_DEFAULT, 'add'), (['--tap-rule', 'toggle'], 1, 'toggle')):
                    self.assertEqual(gw.main([str(plan), str(Path(tmp) / 'run')] + extra), 0)
                    self.assertEqual(seen[-1]['max_taps'], want)
                    self.assertEqual(seen[-1]['tap_rule'], rule)
                    self.assertEqual(seen[-1]['plan_sha'], hashlib.sha256(plan.read_bytes()).hexdigest())
        finally:
            gw.run, gw.sb.Device = real_run, real_dev

    def test_max_taps(self):
        # the probe: ONE tile, ONE tap, read, stop (exit 7); nothing is undone because what a second tap does is not known
        for rule in (None, 'add', 'toggle'):
            game = FakeGame()
            code, _, log, files, _ = run_game(game, clock=Clock(), max_taps=1, tap_rule=rule)
            self.assertEqual(code, 7, (rule, log))
            self.assertEqual(game.tile_taps, 1, rule)
            self.assertEqual(game.units, {(0, 0): 1}, rule)
            text = '\n'.join(log)
            self.assertIn('PROBE DONE after 1 tap(s)', text)
            self.assertIn('NOT learned: what a second tap on the same tile does', text)
            self.assertIn(gw.USER_ONLY, text)
            self.assertNotIn('UNDONE', text)
            self.assertIn('final.png', files)
            never_forbidden(self, game)

    def test_the_game_version_must_be_the_version_of_the_points_table(self):
        for version in ('2026.702', None, ''):
            game = FakeGame()
            code, _, log, _, _ = run_game(game, clock=Clock(), version_fn=lambda v=version: v)
            self.assertEqual(code, 3, (version, log))
            self.assertEqual(game.inputs, [], 'no input before the version is known')
            self.assertTrue(any('points table is for 2026.701' in line and 'layout.py status' in line for line in log), log)
        game = FakeGame()
        game.screen = 'growth'
        code, _, log, _, _ = run_game(game, dry=True, version_fn=lambda: '2026.702')       # a dry run reads too: same gate
        self.assertEqual((code, game.inputs), (3, []))

    def test_the_default_version_check_asks_the_phone_by_the_serial(self):
        asked = []
        real = gw.layout.detect_version
        gw.layout.detect_version = lambda serial, runner=None: (asked.append(serial), '2026.701')[1]
        try:
            game = FakeGame()
            game.serial = 'SER123'
            code, _, log, _, _ = run_game(game, clock=Clock(), version_fn=None, max_taps=1)
            self.assertEqual((code, asked), (7, ['SER123']), log)
            gw.layout.detect_version = lambda serial, runner=None: None          # unreadable: stop, nothing sent
            game = FakeGame()
            code, _, log, _, _ = run_game(game, clock=Clock(), version_fn=None)
            self.assertEqual((code, game.inputs), (3, []))
        finally:
            gw.layout.detect_version = real

    def test_a_row_of_several_units_needs_a_known_tap_rule(self):
        for rule in (None, 'toggle'):
            game = FakeGame()
            with self.assertRaises(gw.PlanError) as cm:
                run_game(game, clock=Clock(), max_taps=60, tap_rule=rule)
            self.assertIn('what it does is not known', str(cm.exception))
            self.assertEqual(game.inputs, [])
        with self.assertRaises(gw.PlanError):
            run_game(FakeGame(), clock=Clock(), tap_rule='sideways')


class Guard(unittest.TestCase):
    def test_the_confirm_button_and_the_bottom_are_never_allowed(self):
        class Dev:
            def tap(self, x, y):
                raise AssertionError('input sent')

            longpress = tap

        pad = gw.Pad(Dev())
        for kind in gw.TAP_ZONES:
            for x in range(0, 1080, 20):
                for y in range(0, 2340, 20):
                    if in_box(x, y, CONFIRM) or in_box(x, y, gw.FORBIDDEN['填滿經驗值 button']) or y >= 1790:
                        with self.assertRaises(gw.Stop, msg=(kind, x, y)):
                            pad.check(kind, x, y)
        with self.assertRaises(gw.Stop):
            pad.check('confirm', 900, 1780)       # an unknown kind of tap
        for kind in ('tile', 'cell'):
            pad.check(kind, 540, 1200)

    def test_dry_pad_raises_on_any_input(self):
        pad = gw.Pad(object(), dry=True)
        with self.assertRaises(AssertionError):
            pad.tap('tile', 540, 600, 'x')
        with self.assertRaises(AssertionError):
            pad.back('x')

    def test_warning_words(self):
        self.assertEqual(gw.bad_texts(['1,000,000', '分解內容包含稀有或有潛力的封印卡', '可選擇最多50組選項進行強化，亦可選擇由系統自動選取素材提升至滿等。']),
                         ['分解內容包含稀有或有潛力的封印卡'])


class PlanFile(unittest.TestCase):
    def good(self):
        return json.loads(json.dumps({k: v for k, v in make_plan_nocache().items()}))

    def test_good_plan(self):
        plan = gw.load_plan(make_plan_nocache())
        self.assertEqual((plan['units'], plan['total'], plan['mode']), (6, 6_000_000, 'level'))

    def test_refusals(self):
        def bad(change, word):
            data = make_plan_nocache()
            change(data)
            with self.assertRaises(gw.PlanError, msg=word) as cm:
                gw.load_plan(data)
            self.assertIn(word, str(cm.exception))
        bad(lambda d: d.pop('approved'), 'approved')
        bad(lambda d: d['target'].pop('card_number'), 'card_number')
        bad(lambda d: d.update(fill_exp=True), 'fill_exp')
        bad(lambda d: d['plan'].update(fill_exp=True), 'fill_exp')
        bad(lambda d: d.update(mode='skill'), 'goal')
        bad(lambda d: d['plan'].update(reached=False), 'reached')
        bad(lambda d: d['plan']['selection'][0].update(count=99), 'count')
        bad(lambda d: d['plan']['selection'][0].update(tile=[1, 0]), 'share one tile')
        bad(lambda d: d['plan']['selection'][0].update(count=30, owned=52) or d['plan']['selection'][1].update(count=40, owned=42), 'single taps')
        bad(lambda d: d['plan']['selection'][0].update(value=10_000), 'less than the need')
        bad(lambda d: d['expect'].pop('max_fee'), 'max_fee')
        bad(lambda d: d['list'].pop('show_all'), 'show_all')
        bad(lambda d: d['plan']['reserved'].append(dict(value=1_000_000, attribute='水', owned=52, reserved=50, why='kept')), 'reserved')

    def test_wrap_cli_and_check_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = make_plan_nocache()
            read, plan = Path(tmp) / 'read.json', Path(tmp) / 'plan.json'
            read.write_text(json.dumps([real_read_cached()]), encoding='utf-8')
            plan.write_text(json.dumps(data['plan']), encoding='utf-8')
            out = Path(tmp) / 'approved.json'
            self.assertEqual(gw.main(['--wrap', str(read), str(plan), '--target-number', '11329', '--cell', '0,3', '--approved-by', 'user 2026-12-10',
                                      '--out', str(out)]), 0)
            self.assertEqual(gw.main(['--check-plan', str(out)]), 0)
            self.assertEqual(gw.main(['--wrap', str(read), str(plan), '--target-number', '11329', '--cell', '0,3', '--approved-by', 'user',
                                      '--out', str(out)]), 2)      # never overwrites
            self.assertEqual(gw.main([str(out), str(Path(tmp) / 'run'), '--check-plan', str(Path(tmp) / 'none.json')]), 2)


def real_read_cached():
    r = {k: v for k, v in make_read().items()}
    return r


def make_read():
    return {'frame': 'x', 'tab': 'level', 'show_all': True,
            'target': dict(attribute='火', level=1, max_level=99, skill_level=1, max_skill_level=12, portrait_sha256='0' * 64, name=None),
            'exp_to_max': 6_000_000, 'skill_exp_to_max': 14_260, 'bonus_percent': 113, 'fee': 0, 'materials': [], 'warnings': []}


def make_plan_nocache():
    plan = dict(goal='level', need=6_000_000, factor=1.0, reached=True, total=6_000_000, selection=[
        dict(value=1_000_000, attribute='水', count=3, owned=52, tile=[0, 0]),
        dict(value=1_000_000, attribute='火', count=3, owned=42, tile=[1, 0])], reserved=[
        dict(value=70_000_000, attribute='水', owned=9, reserved=9, why='value 70,000,000 is reserved')])
    return gw.wrap(make_read(), plan, 11329, [0, 3], 0, 'user, test', name='五河琴里')


@need_frames
class Screens(unittest.TestCase):
    def test_the_recorded_frames_are_classified(self):
        want = {'13-before': 'grid', '13-after': 'popup', 'e1': 'detail', '14-after': 'growth', '15-after': 'growth', '16-after': 'growth',
                'e3': 'growth', 'e4': 'growth', 'e5': 'growth', 'f1': 'growth', 'f2': 'growth', 'f3': 'growth', 'a1': 'detail', 'c1': 'other',
                '12-after': 'other', '4-after': 'popup', 'e2': 'popup'}
        for name, kind in want.items():
            self.assertEqual(gw.classify(image(name)), kind, name)

    def test_no_other_recorded_frame_looks_like_the_growth_screen(self):
        growth = {'14-after', '15-after', '15-before', '16-after', '16-before', 'e3', 'e4', 'e5', 'f1', 'f2', 'f3'}
        seen = 0
        for run in ('run18', 'run19', 'run20'):
            for path in sorted((RUN18.parent / run).glob('*.png')):
                img = cv2.imread(str(path))
                if img is None or img.shape != (2340, 1080, 3):
                    continue
                seen += 1
                expected = (run == 'run18' and path.stem in growth) or (run, path.stem) == ('run19', '1-before')   # run19/1-before is the 強化合成 screen
                self.assertEqual(gw.classify(img) == 'growth', expected, f'{run}/{path.name}')
        self.assertGreater(seen, 100)

    def test_tile_points_of_the_recorded_list_stay_off_the_confirm_button(self):
        r = real_read(image('16-after'), '16-after')
        for m in r['materials']:
            x, y = gw.tile_point(m['tile'][0], m['exp_y'])
            if m['exp_y'] < 1700:
                for name, box in gw.FORBIDDEN.items():
                    self.assertFalse(in_box(x, y, box), (m['tile'], name))
                self.assertTrue(in_box(x, y, gw.TAP_ZONES['tile']))

    def test_tile_change_ignores_the_recorded_noise(self):
        a, b = image('16-after'), image('e5')
        r = real_read(a, '16-after')
        for m in r['materials']:
            self.assertLess(gw.tile_changed(a, b, m['tile'][0], m['exp_y']), gw.TILE_OTHER_MAX, m['tile'])


if __name__ == '__main__':
    unittest.main()
