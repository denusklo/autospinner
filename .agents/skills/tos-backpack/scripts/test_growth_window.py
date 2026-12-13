"""Work order 81: a level WINDOW for growth_plan.py and growth.py ("about Lv 90, any level from 85 to 95").

Recorded frames of the refusal of 2026-12-13 (phone/screenshots/sun-play/daji of the main folder; read-only): 染香綺狐 ‧ 妲己 No. 2770,
Lv 1/99, 8,000,000 Exp to the cap, bonus +13%. daji/05-after.png is the 強化合成 level tab; daji/g-probe2/001..004-before.png are the
grid, the detail page (card number 2770), the grid after BACK and the card popup, whose name the OCR reads as 染香狐·妲己 (the plan name
is 染香綺狐 ‧ 妲己: that name difference stopped the live run). OCR replays the committed cache (ocr_cache); every test that needs the
archive skips when it is absent.

The selection of material tiles and the preview of the panel after it were never recorded: the fake game below adds a unit per tap,
draws a mark on the tile and scripts the panel read of that frame (Exp to the cap, fee, and the level the preview SHOWS: a parameter of
each test). The first live use must check it (see the REPORT of work order 81). No phone, no network."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import growth as gw  # noqa: E402
import growth_plan as gp  # noqa: E402
import growth_read as gr  # noqa: E402
import ocr_cache  # noqa: E402
import test_growth_tap as tt  # noqa: E402


def legacy_plan_window(read, *args, **kw):
    """The window plan WITHOUT the Exp model: the number under the tile is the Exp (factor 1.0, the rule of work order 81). The tests of this file drive a
    fake game of that rule (a tap adds one unit and marks the tile). Work order 82 found that the real game gives more (x1.5 same colour x bonus) and opens
    a quantity selector: those mechanics are tested in test_growth_82.py; this helper keeps the older mechanics tests on their own rule."""
    kw.setdefault('factor', 1.0)
    return gp.plan_window(read, *args, **kw)

SUN = next((p for p in (HERE.parents[3] / 'phone/screenshots/sun-play', Path(r'C:\Projects\autospinner\phone\screenshots\sun-play'))
            if (p / 'growth-read/05-after.png').is_file() and (p / 'daji/g-probe2/004-before.png').is_file()), None)
need_frames = unittest.skipUnless(SUN, 'sun-play/growth-read and sun-play/daji frames not present')
NAME = '染香綺狐 ‧ 妲己'
STATES = {('skill', False): 'growth-read/03-after.png', ('level', False): 'growth-read/04-after.png', ('level', True): 'growth-read/05-after.png'}
_img = {}
_read = {}


def frame(rel):
    if rel not in _img:
        _img[rel] = cv2.imread(str(SUN / rel))
    return _img[rel].copy()


def live_read(rel):
    """Real read (cached OCR) of any frame of sun-play (e.g. growth-read/06-scroll2.png)."""
    if rel not in _read:
        ocr_cache.install()
        r = gr.read_image(frame(rel), gr.screen.engine(), rel)
        r.pop('_crop')
        _read[rel] = r
    return copy.deepcopy(_read[rel])


def state_read(state=('level', False)):
    """Real read (cached OCR) of one recorded state of the live 強化合成 screen of 2026-12-13."""
    if state not in _read:
        ocr_cache.install()
        r = gr.read_image(frame(STATES[state]), gr.screen.engine(), STATES[state])
        r.pop('_crop')
        _read[state] = r
    return copy.deepcopy(_read[state])


def daji_read():
    """level tab, 顯示所有 off: only the Wood items (the card is Wood) of 染香綺狐 ‧ 妲己, Lv 1/99, 8,000,000 Exp, +13%."""
    return state_read(('level', False))


def tile(read, value, attribute='木'):
    return next(m for m in read['materials'] if m['value'] == value and m['attribute'] == attribute)


def window_plan(read=None, **kw):
    read = read or daji_read()
    return legacy_plan_window(read, 90, **kw)


def approved(read, plan, name=NAME):
    return gw.wrap(read, plan, 2770, [2, 4], 100_000, 'user, test', name=name)


def synthetic_read(rows, level=1, cap=99, need=8_000_000, bonus=13):
    return dict(tab='level', show_all=True, exp_to_max=need, bonus_percent=bonus, fee=0, skill_exp_to_max=8260, warnings=[],
                target=dict(attribute='木', level=level, max_level=cap, skill_level=1, max_skill_level=10, name=None),
                materials=[dict(tile=[i % 5, i // 5], exp_y=698, attribute=a, value=v, owned=o) for i, (a, v, o) in enumerate(rows)])


class Planner(unittest.TestCase):
    def test_window_bounds_and_the_pick_are_the_smallest_total_above_the_lower_bound(self):
        read = synthetic_read([('木', 1_000_000, 10), ('木', 400_000, 3), ('木', 150_000, 4), ('木', 40_000, 2)])
        r = legacy_plan_window(read, 90)
        w = r['window']
        self.assertEqual((w['level_min'], w['level_max'], w['target_level']), (85, 95, 90))
        self.assertEqual(w['exp_lo'], 5_877_552)            # 8,000,000 x (84/98)^2, rounded up
        self.assertEqual(w['exp_hi'], 7_517_700)           # one below the Exp of Lv 96: 8,000,000 x (95/98)^2
        self.assertTrue(r['reached'])
        self.assertGreaterEqual(r['total'], w['exp_lo'])
        self.assertLessEqual(r['total'], w['exp_hi'])
        # brute force over the counts: nothing smaller reaches the lower bound; among equal totals the fewest items
        kinds = [(1_000_000, 10), (400_000, 3), (150_000, 4), (40_000, 2)]
        best = None
        import itertools
        for counts in itertools.product(*[range(c + 1) for _, c in kinds]):
            total = sum(v * n for (v, _), n in zip(kinds, counts))
            if total >= w['exp_lo'] and (best is None or (total, sum(counts)) < best):
                best = (total, sum(counts))
        self.assertEqual((r['total'], r['items']), best)
        self.assertEqual(r['waste'], r['total'] - w['exp_lo'])
        self.assertEqual(w['predicted_level'], gp.predicted_level(r['total'], 1, 99, 8_000_000))

    def test_the_text_names_the_predicted_level_the_exp_used_and_the_items(self):
        read = synthetic_read([('木', 1_000_000, 10), ('木', 150_000, 4)])
        out = gp.text(legacy_plan_window(read, 90))
        for word in ('level window Lv 85..95', 'Exp used', 'PREDICTED Lv', 'x 木 1,000,000', 'cached wiki Exp curve'):
            self.assertIn(word, out)

    def test_default_window_is_plus_minus_five_and_explicit_bounds_are_used(self):
        read = synthetic_read([('木', 1_000_000, 20), ('木', 150_000, 4)])
        self.assertEqual((legacy_plan_window(read, 90)['window']['level_min'], legacy_plan_window(read, 90)['window']['level_max']), (85, 95))
        w = legacy_plan_window(read, 90, 88, 92)['window']
        self.assertEqual((w['level_min'], w['level_max']), (88, 92))
        self.assertGreater(w['exp_lo'], legacy_plan_window(read, 90)['window']['exp_lo'])

    def test_an_item_of_seven_million_or_more_is_never_picked(self):
        for reserve in (None, {'level': {'reserve_value_at_least': 10 ** 12, 'allow': []}}):     # even when nothing is reserved
            read = synthetic_read([('木', 70_000_000, 6), ('木', 11_111_111, 2), ('木', 7_000_000, 3), ('木', 1_000_000, 8)])
            r = legacy_plan_window(read, 90, reserve=reserve)
            self.assertTrue(r['reached'], reserve)
            self.assertTrue(all(s['value'] < gp.BIG_ITEM for s in r['selection']), r['selection'])
            self.assertEqual(r['total'], 6_000_000)

    def test_no_plan_when_only_a_big_item_reaches_the_window(self):
        read = synthetic_read([('木', 7_000_000, 3), ('木', 70_000_000, 2), ('木', 1_000_000, 4)])
        r = legacy_plan_window(read, 90)
        self.assertFalse(r['reached'])
        self.assertEqual(r['selection'], [])
        self.assertIn('no plan', ' '.join(r['warnings']))
        self.assertIn('7,000,000', ' '.join(r['warnings']))
        self.assertIn('NO PLAN', gp.text(r))

    def test_no_plan_when_the_smallest_set_above_the_lower_bound_is_above_the_window(self):
        read = synthetic_read([('木', 4_900_000, 1), ('木', 1_500_000, 1)])
        self.assertTrue(legacy_plan_window(read, 90)['reached'])                 # 6,400,000 is inside Lv 85..95
        r = legacy_plan_window(read, 86, 85, 86)                                  # but not inside Lv 85..86 (about 5.9M to 6.2M)
        self.assertFalse(r['reached'])
        self.assertEqual((r['selection'], r['total']), ([], 0))
        self.assertIn('already above Lv 86', ' '.join(r['warnings']))
        r = legacy_plan_window(synthetic_read([('木', 4_900_000, 2)]), 90)       # the only way to the window is 9,800,000
        self.assertFalse(r['reached'])
        self.assertIn('already above Lv 95', ' '.join(r['warnings']))

    def test_window_input_errors(self):
        read = synthetic_read([('木', 1_000_000, 10)])
        for args, word in (((90, 91, 95), 'level_min <= target'), ((90, 85, 100), 'above the level cap')):
            with self.assertRaises(gp.PlanError) as cm:
                legacy_plan_window(read, *args)
            self.assertIn(word, str(cm.exception))
        with self.assertRaises(gp.PlanError):
            legacy_plan_window(synthetic_read([('木', 1_000_000, 10)], level=90), 90, 85, 95)      # already inside / above the window
        with self.assertRaises(gp.PlanError):
            legacy_plan_window(dict(read, tab='skill'), 90)
        with self.assertRaises(gp.PlanError):
            legacy_plan_window(synthetic_read([('木', 1_000_000, 10)], level=None), 90)
        with self.assertRaises(gp.PlanError):
            legacy_plan_window(read, 90, margin=20)

    def test_margin_aims_above_the_lower_bound(self):
        read = synthetic_read([('木', 1_000_000, 10), ('木', 150_000, 4), ('木', 40_000, 9)])
        a, b = legacy_plan_window(read, 90), legacy_plan_window(read, 90, margin=2)
        self.assertGreater(b['total'], a['total'])
        self.assertGreaterEqual(b['window']['predicted_level'], 87)

    def test_factor_one_is_the_old_rule_and_says_so(self):
        # Work order 82: the bonus scenario of work order 81 is gone; the Exp model includes the bonus. An explicit --factor 1.0 is the old rule: warned.
        r = legacy_plan_window(synthetic_read([('木', 6_000_000, 1), ('木', 1_000_000, 5)], bonus=13), 86, 85, 87)
        self.assertEqual(r['window']['bonus_percent'], 13)
        self.assertTrue(any('--factor 1.0 takes the number under the tile' in w for w in r['warnings']), r['warnings'])
        self.assertNotIn('predicted_level_if_bonus', r['window'])

    def test_skill_goal_and_the_old_full_level_plan_are_unchanged(self):
        tiles = [dict(value=1_000_000, attribute='火', owned=10), dict(value=70_000_000, attribute='水', owned=2)]
        r = gp.plan(6_000_000, tiles, 'level', '火')
        self.assertNotIn('window', r)
        self.assertEqual((r['reached'], r['total']), (True, 6_000_000))
        self.assertEqual(gp.main(['--target-level', '90']), 2)       # a window needs READ.json

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, big = Path(tmp) / 'ok.json', Path(tmp) / 'big.json'
            ok.write_text(json.dumps([synthetic_read([('木', 1_000_000, 10), ('木', 40_000, 5)])]), encoding='utf-8')
            big.write_text(json.dumps([synthetic_read([('木', 70_000_000, 5)])]), encoding='utf-8')
            self.assertEqual(gp.main([str(ok), '--target-level', '90']), 0)
            self.assertEqual(gp.main([str(ok), '--target-level', '90', '--json']), 0)
            self.assertEqual(gp.main([str(big), '--target-level', '90']), 3)                       # no plan: only a big item
            self.assertEqual(gp.main([str(ok), '--target-level', '95', '--level-min', '96']), 2)   # min above target
            self.assertEqual(gp.main([str(ok), '--level-min', '80']), 2)                            # bounds without a target
            self.assertEqual(gp.main([str(ok), '--target-level', '90', '--goal', 'skill']), 2)


@need_frames
class FromTheLiveFrames(unittest.TestCase):
    def test_the_recorded_level_tab_is_read(self):
        r = daji_read()
        self.assertEqual((r['tab'], r['show_all'], r['exp_to_max'], r['bonus_percent'], r['fee']), ('level', False, 8_000_000, 13, 0))
        t = r['target']
        self.assertEqual((t['attribute'], t['level'], t['max_level']), ('木', 1, 99))
        self.assertEqual((tile(r, 6_000_000)['owned'], tile(r, 1_000_000)['owned'], tile(r, 550_000)['owned']), (10, 46, 16))
        self.assertEqual({m['attribute'] for m in r['materials']}, {'木'})

    def test_the_check_box_is_read_on_the_new_layout(self):
        # 2026.701 moved the 顯示所有 button left (a refresh button sits right of it): 04-after is OFF, 05-after is ON.
        self.assertFalse(state_read(('level', False))['show_all'])
        self.assertTrue(state_read(('level', True))['show_all'])
        self.assertEqual(state_read(('skill', False))['tab'], 'skill')

    def test_window_plan_of_the_user_choice(self):
        r = daji_read()
        plan = legacy_plan_window(r, 90)
        self.assertTrue(plan['reached'])
        w = plan['window']
        self.assertEqual((w['level_min'], w['level_max'], w['exp_lo']), (85, 95, 5_877_552))
        self.assertTrue(w['level_min'] <= w['predicted_level'] <= w['level_max'])
        self.assertTrue(all(s['value'] < gp.BIG_ITEM for s in plan['selection']))
        self.assertEqual(plan['need'], 8_000_000)
        self.assertEqual(sum(s['value'] * s['count'] for s in plan['selection']), plan['total'])
        self.assertTrue(all(s['count'] <= s['owned'] and s['tile'] for s in plan['selection']))
        # the same read gives an approved plan file that growth.py accepts
        loaded = gw.load_plan(approved(r, plan))
        self.assertEqual(loaded['window'], dict(target_level=90, level_min=85, level_max=95, exp_lo=w['exp_lo'], exp_hi=w['exp_hi']))
        self.assertLess(loaded['total'], loaded['need'])

    def test_window_plan_from_the_show_all_list_uses_only_wood_first(self):
        r = state_read(('level', True))
        plan = legacy_plan_window(r, 90)
        self.assertTrue(plan['reached'])
        self.assertTrue(all(s['value'] < gp.BIG_ITEM for s in plan['selection']))
        self.assertEqual(plan['selection'][0]['attribute'], '木')

    def test_frames_are_classified(self):
        want = {'growth-read/03-after.png': 'growth', 'growth-read/04-after.png': 'growth', 'growth-read/05-after.png': 'growth',
                'growth-read/02-after.png': 'popup', 'daji/g-probe2/001-before.png': 'grid', 'daji/g-probe2/002-before.png': 'detail',
                'daji/g-probe2/003-before.png': 'grid', 'daji/g-probe2/004-before.png': 'popup'}
        for name, kind in want.items():
            self.assertEqual(gw.classify(frame(name)), kind, name)


class LiveGame:
    """Replays the frames of the live run of 2026-12-13: grid, detail page, popup of 染香綺狐 ‧ 妲己 and the three states of the 強化合成
    screen (skill tab, level tab, level tab with 顯示所有). Taps are checked against the places of the live run. `preview` is what the
    game shows as the level after the selection: a function of the Exp given so far, a number, or None (cannot be read)."""

    def __init__(self, preview, factor=1.0, rule='add', detail='daji/g-probe2/002-before.png'):
        self.screen, self.inputs, self.serial = 'grid', [], 'fake'
        self.preview, self.factor, self.rule = preview, factor, rule      # rule: what a second tap on a selected tile does: add a unit / toggle (remove it)
        self.units, self.tile_taps, self.reads = {}, 0, {}
        self.detail, self.state = detail, ('skill', False)
        self.base = {st: (frame(rel), state_read(st)) for st, rel in STATES.items()}
        self.stopped = lambda: False

    def start_checks(self):
        pass

    def screencap(self):
        return tt.png(self.current(), len(self.inputs) % 9)

    def current(self):
        if self.screen == 'grid':
            return frame('daji/g-probe2/001-before.png' if not any(i[0] == 'back' for i in self.inputs) else 'daji/g-probe2/003-before.png')
        if self.screen == 'detail':
            return frame(self.detail)
        if self.screen == 'popup':
            return frame('daji/g-probe2/004-before.png')
        return self.rendered()

    def given(self):
        read = self.base[self.state][1]
        return sum(m['value'] * self.units.get(tuple(m['tile']), 0) for m in read['materials'])

    def rendered(self):
        img, read = self.base[self.state][0].copy(), copy.deepcopy(self.base[self.state][1])
        exp = round(self.given() * self.factor)
        if self.units:
            read['exp_to_max'] = max(0, 8_000_000 - exp)
            read['target']['level'] = self.preview(exp) if callable(self.preview) else self.preview
            for m in read['materials']:
                if self.units.get(tuple(m['tile'])):
                    cx = gr.CENTERS[m['tile'][0]]
                    img[m['exp_y'] - 165:m['exp_y'] - 135, cx - 70:cx - 40] = (0, 255, 255)
        read['_texts'] = []
        sid = len(self.reads) + 1
        self.reads[sid] = read
        img[0:2, 0:2] = (tt.MARK[0], sid, tt.MARK[1])
        return img

    def read_fn(self, img):
        assert img[0, 0][0] == tt.MARK[0] and img[0, 0][2] == tt.MARK[1], 'a frame that this game did not draw'
        return copy.deepcopy(self.reads[int(img[0, 0][1])])

    def tile_at(self, x, y):
        for m in self.base[self.state][1]['materials']:
            cx, cy = gw.tile_point(m['tile'][0], m['exp_y'])
            if abs(x - cx) <= 70 and abs(y - cy) <= 70:
                return tuple(m['tile'])

    def longpress(self, x, y, ms):
        self.inputs.append(('longpress', x, y))
        assert self.screen == 'grid' and ms >= 800 and abs(x - 538) <= 40 and abs(y - 1389) <= 40, (x, y)
        self.screen = 'detail'

    def back(self):
        self.inputs.append(('back',))
        assert self.screen == 'detail'
        self.screen = 'grid'

    def tap(self, x, y):
        self.inputs.append(('tap', x, y))
        assert not (gr.CONFIRM[0] <= x <= gr.CONFIRM[2] and gr.CONFIRM[1] <= y <= gr.CONFIRM[3]), f'the 確定 button was tapped at {x},{y}'
        if self.screen == 'grid':
            assert abs(x - 540) <= 40 and abs(y - 1389) <= 40, (x, y)
            self.screen = 'popup'
        elif self.screen == 'popup':
            assert 130 <= x <= 385 and 1215 <= y <= 1590, (x, y)       # the 強化合成 card: the operator tapped 257,1404
            self.screen = 'growth'
        elif self.screen == 'growth':
            tab, show = self.state
            if 410 <= y <= 480:
                self.state = ('level' if x < 540 else 'skill', show) if ('level' if x < 540 else 'skill', show) in STATES else self.state
            elif 270 <= y <= 330 and 650 <= x <= 915:                      # the 顯示所有 button of 2026.701
                self.state = (tab, not show) if (tab, not show) in STATES else self.state
            else:
                t = self.tile_at(x, y)
                assert t is not None, f'tap {x},{y} is on no tile'
                self.tile_taps += 1
                if self.rule == 'toggle' and self.units.get(t):
                    del self.units[t]
                else:
                    self.units[t] = self.units.get(t, 0) + 1
        else:
            raise AssertionError(f'tap on screen {self.screen}')


def run_live(game, plan, dry=False, **kw):
    kw.setdefault('tap_rule', 'add')                        # this fake game adds a unit per tap unless rule='toggle'
    kw.setdefault('version_fn', lambda: gw.POINTS.version)
    log = []
    game.stopped = lambda: any(line.startswith(('STOPPED', 'HOLD')) for line in log)
    plan = gw.load_plan(plan)
    with tempfile.TemporaryDirectory() as tmp:
        engine = gr.screen.engine()
        code, g = gw.run(plan, Path(tmp) / 'run', game, dry=dry, say=log.append, read_fn=game.read_fn, sleep=lambda s: None, clock=tt.Clock(),
                         number_fn=kw.pop('number_fn', None) or (lambda img: gw.inv.details(engine, img, 'detail')['card_id']),
                         popup_fn=kw.pop('popup_fn', None) or (lambda img: gw.inv.details(engine, img, 'popup')), **kw)
        files = sorted(p.name for p in (Path(tmp) / 'run').iterdir())
        log_file = Path(tmp) / 'run/actions.log'
        game.actions = log_file.read_text(encoding='utf-8') if log_file.exists() else ''
    game.sent = list(g.pad.sent)
    return code, g, log, files


def level_of(exp):
    return gp.predicted_level(exp, 1, 99, 8_000_000)


def full_plan():
    """A full-level plan on the same screen: 6,000,000 x 1 + 1,000,000 x 2 = the 8,000,000 to the cap."""
    r = daji_read()
    plan = gp.plan(8_000_000, r['materials'], 'level', '木', {'level': {'reserve_value_at_least': 7_000_000, 'allow': []}})
    assert plan['reached'] and 'window' not in plan
    return approved(r, plan)


@need_frames
class WindowRun(unittest.TestCase):
    def setUp(self):
        self.read = daji_read()
        self.plan = window_plan(self.read)
        self.data = approved(self.read, self.plan)
        self.units = self.plan['items']

    def test_accepted_when_the_game_preview_is_inside_the_window(self):
        game = LiveGame(preview=90)
        code, g, log, files = run_live(game, self.data, max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertEqual(game.tile_taps, self.units)
        self.assertTrue(any('PREVIEW OK' in line and 'Lv 90' in line for line in log), log)
        self.assertTrue(any('PREVIEW: level after fusion 90/99' in line for line in log), log)
        self.assertTrue(any('確定 button was NOT pressed' in line for line in log))
        self.assertIn('final.png', files)
        tt.never_forbidden(self, game)

    def test_the_window_edges_are_inside(self):
        for level in (85, 95):
            code, _, log, _ = run_live(LiveGame(preview=level), self.data, max_taps=60)
            self.assertEqual(code, 0, (level, log))

    def test_refused_when_the_game_preview_is_outside_the_window(self):
        for level in (84, 96, 99):
            game = LiveGame(preview=level)
            code, g, log, files = run_live(game, self.data, max_taps=60)
            self.assertEqual(code, 6, (level, log))
            self.assertEqual(game.tile_taps, self.units, 'nothing may be deselected by guess: no undo tap')
            self.assertEqual(sum(game.units.values()), self.units)
            self.assertIn('final.png', files)
            text = '\n'.join(log)
            self.assertIn(f'Lv {level} after fusion, outside the window Lv 85..95', text)
            self.assertIn('NOTHING was deselected', text)
            self.assertIn('x 木', text)                                    # what is selected is reported
            self.assertIn('do NOT press', text)
            self.assertIn(gw.USER_ONLY, text)
            self.assertNotIn('unless you accept', text)
            self.assertNotIn('clear the selection by hand', text)
            self.assertNotIn('READY', text)
            tt.never_forbidden(self, game)

    def test_refused_when_the_preview_cannot_be_read(self):
        game = LiveGame(preview=None)
        code, _, log, files = run_live(game, self.data, max_taps=60)
        self.assertEqual(code, 6, log)
        self.assertEqual(game.tile_taps, self.units)
        self.assertTrue(any('cannot be read' in line for line in log), log)
        self.assertIn('final.png', files)
        self.assertFalse(any('READY' in line for line in log))

    def test_refused_when_the_panel_still_shows_the_start_level(self):
        game = LiveGame(preview=1)                     # the panel does not show the level after fusion
        code, _, log, _ = run_live(game, self.data, max_taps=60)
        self.assertEqual(code, 6, log)
        self.assertTrue(any('still shows the start level 1' in line for line in log), log)
        self.assertEqual(game.tile_taps, self.units)

    def test_a_different_exp_than_planned_never_taps_a_tile_again_without_the_toggle_rule(self):
        for rule in (None, 'add'):
            game = LiveGame(preview=90, factor=1.13)   # the game adds the +13% bonus, the plan says 1.0
            code, _, log, _ = run_live(game, self.data, max_taps=60, tap_rule=rule)
            self.assertEqual(code, 5, (rule, log))
            self.assertEqual(game.tile_taps, 1, 'no undo tap')
            self.assertTrue(any('NO UNDO' in line for line in log))
            self.assertTrue(any('SELECTION MAY BE LEFT' in line and gw.USER_ONLY in line for line in log))

    def test_with_the_toggle_rule_a_different_exp_is_undone_by_one_more_tap(self):
        game = LiveGame(preview=90, factor=1.13, rule='toggle')
        code, _, log, _ = run_live(game, self.data, max_taps=60, tap_rule='toggle')
        self.assertEqual(code, 4, log)
        self.assertEqual((game.tile_taps, game.units), (2, {}))
        self.assertTrue(any('UNDONE' in line for line in log))

    def test_the_default_probe_is_one_tile_one_tap_and_stops_without_undo(self):
        data = approved(self.read, window_plan(self.read, margin=2))          # 4 tiles: the probe taps the first one only
        game = LiveGame(preview=90)
        code, _, log, files = run_live(game, data, max_taps=1, tap_rule=None)       # the default of the command line
        self.assertEqual(code, 7, log)
        self.assertEqual((game.tile_taps, sum(game.units.values())), (1, 1))
        self.assertIn('final.png', files)
        text = '\n'.join(log)
        self.assertIn('level 90/99', text)                                       # the probe shows what the panel says
        self.assertIn('NOT learned: what a second tap on the same tile does', text)
        self.assertNotIn('UNDONE', text)
        self.assertEqual(game.sent[-1][0], 'tile')                               # the last input was the tap, nothing after it

    def test_a_plan_of_one_unit_is_finished_by_the_probe_tap_and_still_judged_by_the_preview(self):
        self.assertEqual(self.units, 1)
        code, _, log, _ = run_live(LiveGame(preview=90), self.data, max_taps=1, tap_rule=None)
        self.assertEqual(code, 0, log)
        code, _, log, _ = run_live(LiveGame(preview=96), self.data, max_taps=1, tap_rule=None)
        self.assertEqual(code, 6, log)

    def test_the_default_window_plan_has_one_unit_per_tile_and_needs_no_tap_rule(self):
        self.assertTrue(self.plan['window']['one_per_tile'])
        self.assertTrue(all(s['count'] == 1 for s in self.plan['selection']))
        game = LiveGame(preview=90, rule='toggle')          # even a game where a second tap removes a unit: no tile is tapped twice
        code, _, log, _ = run_live(game, self.data, max_taps=60, tap_rule=None)
        self.assertEqual(code, 0, log)
        self.assertEqual(game.tile_taps, self.units)
        self.assertEqual(len(game.units), self.units)
        self.assertEqual(len({(s[1], s[2]) for s in game.sent if s[0] == 'tile'}), self.units)

    def test_a_row_of_several_units_is_refused_without_tap_rule_add_before_any_input(self):
        read = synthetic_read([('木', 1_000_000, 10), ('木', 150_000, 4)])
        plan = legacy_plan_window(read, 90)
        self.assertFalse(plan['window']['one_per_tile'])
        self.assertTrue(any('second tap on a selected tile' in w for w in plan['warnings']))
        data = gw.wrap(read, plan, 2770, [2, 4], 100_000, 'user, test')
        for rule in (None, 'toggle'):
            game = LiveGame(preview=90)
            with self.assertRaises(gw.PlanError):
                run_live(game, data, max_taps=60, tap_rule=rule)
            self.assertEqual(game.inputs, [])

    def test_factor_plan_with_the_bonus_is_accepted_when_the_game_adds_the_bonus(self):
        plan = window_plan(self.read, factor=1.13)
        game = LiveGame(preview=lambda exp: level_of(exp), factor=1.13)
        code, _, log, _ = run_live(game, approved(self.read, plan), max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertTrue(85 <= level_of(round(plan['total'])) <= 95)

    def test_the_show_all_list_is_switched_on_and_the_plan_runs(self):
        read = state_read(('level', True))
        plan = legacy_plan_window(read, 90)
        data = approved(read, plan)
        self.assertTrue(data['list']['show_all'])
        game = LiveGame(preview=90)
        code, _, log, _ = run_live(game, data, max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertEqual(game.state, ('level', True))
        kinds = [s[0] for s in game.sent]
        self.assertIn('tab_level', kinds)
        self.assertIn('show_all', kinds)
        self.assertEqual(kinds.count('tile'), plan['items'])

    def test_the_full_level_path_is_unchanged(self):
        data = full_plan()
        self.assertNotIn('window', data['plan'])
        game = LiveGame(preview=None)                  # no window: the preview level is not consulted
        code, _, log, _ = run_live(game, data, max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertEqual(game.given(), 8_000_000)
        self.assertFalse(any('PREVIEW' in line for line in log))
        short = copy.deepcopy(data)
        short['plan']['selection'] = short['plan']['selection'][:1]
        with self.assertRaises(gw.PlanError):          # a plan that does not fill the level and names no window is refused
            gw.load_plan(short)

    def test_a_full_level_plan_is_refused_when_the_screen_has_another_need(self):
        data = full_plan()
        data['plan']['need'] = 6_000_000
        code, _, log, _ = run_live(LiveGame(preview=None), data, max_taps=60)
        self.assertEqual(code, 3, log)                 # "the screen shows 8000000, the plan needs 6,000,000" of the refusal of 12-13
        self.assertTrue(any('exp_to_max' in line and '8000000' in line for line in log))

    def test_never_a_big_item_and_no_skill_item_in_the_taps(self):
        game = LiveGame(preview=90)
        run_live(game, self.data, max_taps=60)
        for t in game.units:
            m = next(x for x in self.read['materials'] if tuple(x['tile']) == t)
            self.assertLess(m['value'], gw.BIG_ITEM)
            self.assertEqual(m['attribute'], '木')
        self.assertNotIn('tab_skill', [s[0] for s in game.sent])


@need_frames
class Identity(unittest.TestCase):
    def setUp(self):
        self.read = daji_read()
        self.data = approved(self.read, window_plan(self.read))

    def test_the_recorded_popup_shows_the_name_the_plan_does_not_have(self):
        engine = gr.screen.engine()
        info = gw.inv.details(engine, frame('daji/g-probe2/004-before.png'), 'popup')
        self.assertEqual((info['ocr_name'], str(info['level'])), ('染香狐·妲己', '1'))
        detail = gw.inv.details(engine, frame('daji/g-probe2/002-before.png'), 'detail')
        self.assertEqual(str(detail['card_id']), '2770')
        self.assertNotEqual(gw.normalize(info['ocr_name']), gw.normalize(NAME))

    def test_a_name_difference_alone_does_not_refuse_when_the_number_matches(self):
        game = LiveGame(preview=90)
        code, _, log, _ = run_live(game, self.data, max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertTrue(any('NOTE: the popup shows' in line and '2770' in line and 'number decides' in line for line in log), log)

    def test_a_matching_name_says_nothing(self):
        data = approved(self.read, window_plan(self.read), name='染香狐·妲己')
        code, _, log, _ = run_live(LiveGame(preview=90), data, max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertFalse(any('NOTE: the popup shows' in line for line in log))

    def test_refused_when_the_number_cannot_be_read(self):
        for unreadable in ('', None, 'x'):
            game = LiveGame(preview=90)
            code, _, log, _ = run_live(game, self.data, number_fn=lambda img, u=unreadable: u)
            self.assertEqual(code, 3, (unreadable, log))
            self.assertEqual([i[0] for i in game.inputs], ['longpress'], 'no BACK and nothing after the unreadable number')
            self.assertTrue(any('unreadable' in line for line in log))

    def test_refused_when_the_number_differs_even_if_the_name_matches(self):
        data = approved(self.read, window_plan(self.read), name='染香狐·妲己')
        game = LiveGame(preview=90)
        code, _, log, _ = run_live(game, data, number_fn=lambda img: '2771')
        self.assertEqual(code, 3, log)
        self.assertEqual([i[0] for i in game.inputs], ['longpress'])

    def test_name_difference_is_refused_where_the_number_is_not_known(self):
        game = LiveGame(preview=90)
        game.screen = 'popup'                         # a dry run that starts on the popup: the number is not on it
        code, _, log, _ = run_live(game, self.data, dry=True)
        self.assertEqual((code, game.inputs), (3, []))
        self.assertTrue(any('染香狐·妲己' in line for line in log), log)

    def test_a_popup_attribute_that_differs_refuses(self):
        game = LiveGame(preview=90)
        code, _, log, _ = run_live(game, self.data, popup_fn=lambda img: dict(ocr_name='染香狐·妲己', level='1', attribute='火'))
        self.assertEqual(code, 3, log)
        self.assertEqual(game.tile_taps, 0)
        self.assertTrue(any('attribute' in line for line in log))

    def test_a_popup_level_that_differs_refuses(self):
        game = LiveGame(preview=90)
        data = copy.deepcopy(self.data)
        data['target']['level'] = 5
        code, _, log, _ = run_live(game, data)
        self.assertEqual(code, 3, log)
        self.assertEqual(game.tile_taps, 0)

    def test_dry_run_on_the_level_tab_reports_the_window(self):
        game = LiveGame(preview=90)
        game.screen, game.state = 'growth', ('level', False)
        code, _, log, _ = run_live(game, self.data, dry=True)
        self.assertEqual((code, game.inputs), (0, []), log)
        self.assertTrue(any('window plan Lv 85..95' in line for line in log), log)


@need_frames
class ReaderFindingsOfTheOperator(unittest.TestCase):
    """The reader findings of the live run (SUN-PLAY-REPORT, follow-up (1))."""

    def test_finding_1_the_show_all_box_is_read_right_in_every_recorded_state(self):
        for rel, want in (('growth-read/04-after.png', False), ('growth-read/05-after.png', True), ('growth-read/06-scroll1.png', True),
                          ('growth-read/06-scroll4.png', True), ('growth-read/07-after.png', False), ('growth-read/03-after.png', False)):
            self.assertEqual(live_read(rel)['show_all'], want, rel)

    def test_finding_1_the_old_layout_of_2026_700_is_still_read_right(self):
        if not tt.RUN18:
            self.skipTest('run18 frames not present')
        for name, want in (('e4', False), ('e5', True), ('16-after', True), ('15-after', False)):
            r = tt.real_read(tt.image(name), name)
            self.assertEqual(r['show_all'], want, name)
        self.assertNotEqual(gr.show_all_box(tt.image('e5')), gr.show_all_box(frame('growth-read/05-after.png')))   # two places of the box

    def test_finding_1_the_box_place_comes_from_the_points_table(self):
        variants = gr.POINTS.regions['show_all_checkbox']
        self.assertEqual(gr.show_all_box(frame('growth-read/04-after.png')), variants[0]['inner'])
        self.assertIsNone(variants[-1].get('detect'))

    def test_finding_2_the_11111111_light_tile_is_read(self):
        r = live_read('growth-read/06-scroll2.png')
        big = [m for m in r['materials'] if m['value'] == 11_111_111]
        self.assertEqual(len(big), 1, [m['value'] for m in r['materials']])
        self.assertEqual((big[0]['tile'], big[0]['attribute'], big[0]['owned']), ([1, 2], '光', 0))
        row2 = [(m['tile'][0], m['value']) for m in r['materials'] if m['tile'][1] == 2]
        self.assertEqual(row2, [(0, 70_000_000), (1, 11_111_111), (2, 10_000_000), (3, 10_000_000), (4, 7_000_000)])

    def test_finding_2_empty_places_at_the_end_of_the_list_are_no_tiles(self):
        self.assertEqual(len(live_read('growth-read/04-after.png')['materials']), 13)      # 13 tiles, two empty places in the last row
        last = live_read('growth-read/06-scroll6.png')
        self.assertEqual(max(m['tile'][1] for m in last['materials']), 4)
        self.assertEqual([m['tile'][0] for m in last['materials'] if m['tile'][1] == 4], [0, 1, 2])

    def test_finding_3_with_the_box_on_the_first_screen_has_no_six_million_wood_tile_and_says_so(self):
        on, off = live_read('growth-read/05-after.png'), live_read('growth-read/04-after.png')
        self.assertFalse([m for m in on['materials'] if m['value'] == 6_000_000])
        self.assertTrue([m for m in off['materials'] if m['value'] == 6_000_000 and m['attribute'] == '木'])
        self.assertTrue(any('顯示所有 is on' in w and 'longer than one screen' in w for w in on['warnings']))
        scrolled = live_read('growth-read/06-scroll1.png')
        self.assertTrue([m for m in scrolled['materials'] if m['value'] == 6_000_000 and m['attribute'] == '木'])      # it is further down

    def test_finding_3_the_planner_passes_the_box_on_warning_to_the_user(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'on.json'
            path.write_text(json.dumps([live_read('growth-read/05-after.png')]), encoding='utf-8')
            for args in ([str(path), '--target-level', '90'], [str(path)]):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    gp.main(args)
                self.assertIn('顯示所有 is on', out.getvalue(), args)

    def test_finding_3_with_the_box_off_a_plan_uses_the_six_million_tile_and_runs(self):
        read = daji_read()
        plan = legacy_plan_window(read, 90, margin=2)                  # aims at about Lv 87: the six million Wood item is the first pick
        self.assertEqual(plan['selection'][0]['value'], 6_000_000)
        self.assertEqual(plan['selection'][0]['tile'], [0, 0])
        data = approved(read, plan)
        self.assertFalse(data['list']['show_all'])
        game = LiveGame(preview=90)
        code, g, log, _ = run_live(game, data, max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertIn((0, 0), game.units)
        self.assertNotIn('show_all', [s[0] for s in game.sent])    # the box stays off

    def test_finding_3_a_plan_from_the_box_on_first_screen_runs_when_the_box_is_switched_on(self):
        read = state_read(('level', True))
        plan = legacy_plan_window(read, 90)
        game = LiveGame(preview=90)
        code, _, log, _ = run_live(game, approved(read, plan), max_taps=60)
        self.assertEqual(code, 0, log)
        self.assertEqual(game.state, ('level', True))


class ExpCurve(unittest.TestCase):
    """Finding 4: the screen shows the Exp to the cap only; the first guess uses the cached wiki curve (source in the data file)."""

    def test_the_data_file_has_its_source_and_the_fetched_table(self):
        data = gp.curves()
        self.assertIn('tos.fandom.com', data['source']['site'])
        self.assertTrue(data['source']['pages'] and data['source']['rule_checked'])
        table = data['tables']['8000000']['cumulative_by_level_1_to_99']
        self.assertEqual((len(table), table[0], table[1], table[84], table[89], table[94], table[98]), (99, 0, 833, 5_877_552, 6_598_085, 7_360_267, 8_000_000))
        self.assertEqual(data['totals'].count(8_000_000), 1)
        self.assertEqual(len(data['totals']), 21)      # the wiki list: 50萬 to 900萬 in steps of 50萬, then 1000萬, 1100萬, 1200萬 (no 950萬)

    def test_the_rule_of_the_wiki_equals_the_fetched_table(self):
        import math
        table = gp.curves()['tables']['8000000']['cumulative_by_level_1_to_99']
        self.assertEqual(table, [math.ceil(8_000_000 * (level - 1) ** 2 / 98 ** 2 - 1e-9) for level in range(1, 100)])
        self.assertEqual(gp.Curve(8_000_000).source, 'wiki table')
        self.assertEqual(gp.Curve(6_000_000).source, 'wiki rule')
        self.assertEqual(gp.Curve(6_000_000).at(99), 6_000_000)

    def test_the_curve_of_the_card_is_found_from_the_screen(self):
        c, now = gp.curve_for(1, 99, 8_000_000)
        self.assertEqual((c.total, now), (8_000_000, 0))
        c, now = gp.curve_for(50, 99, 8_000_000 - gp.Curve(8_000_000).at(50) - 1000)      # Lv 50 and 1,000 Exp into the level
        self.assertEqual((c.total, now - c.at(50)), (8_000_000, 1000))
        with self.assertRaises(gp.PlanError) as cm:
            gp.curve_for(1, 99, 8_123_456)
        self.assertIn('not known', str(cm.exception))
        c, _ = gp.curve_for(1, 99, 8_000_000, total=8_000_000)
        self.assertEqual(c.total, 8_000_000)
        with self.assertRaises(gp.PlanError):
            gp.curve_for(1, 30, 1_000_000)                                       # another level cap: no cached curve

    def test_level_of_is_the_game_table_not_a_float(self):
        c = gp.Curve(8_000_000)
        self.assertEqual([c.level_of(x) for x in (0, 832, 833, 5_877_551, 5_877_552, 6_598_084, 6_598_085, 7_999_999, 8_000_000)],
                         [1, 1, 2, 84, 85, 89, 90, 98, 99])

    def test_the_window_of_the_card_in_exp(self):
        read = synthetic_read([('木', 1_000_000, 10), ('木', 150_000, 4), ('木', 40_000, 9), ('木', 8_000, 9)])
        plan = legacy_plan_window(read, 90)
        w = plan['window']
        self.assertEqual((w['exp_lo'], w['exp_hi'], w['curve_total'], w['curve_source']), (5_877_552, 7_517_700, 8_000_000, 'wiki table'))
        self.assertIn('wiki Exp curve', w['model'])
        self.assertEqual(w['predicted_level'], gp.Curve(8_000_000).level_of(plan['total']))
        # a card at Lv 40 with progress: the window is counted from where the card stands
        c = gp.Curve(8_000_000)
        now = c.at(40) + 5000
        read = synthetic_read([('木', 1_000_000, 10), ('木', 150_000, 4), ('木', 40_000, 9), ('木', 8_000, 9)], level=40, need=8_000_000 - now)
        p2 = legacy_plan_window(read, 60, 58, 62)
        self.assertEqual(p2['window']['exp_lo'], c.at(58) - now)
        self.assertEqual(p2['window']['exp_hi'], c.at(63) - now - 1)
        self.assertTrue(58 <= p2['window']['predicted_level'] <= 62)

    def test_cli_curve_total(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'r.json'
            path.write_text(json.dumps([synthetic_read([('木', 1_000_000, 10), ('木', 40_000, 9)], need=8_123_456)]), encoding='utf-8')
            self.assertEqual(gp.main([str(path), '--target-level', '70']), 2)                           # no listed curve fits the screen
            self.assertEqual(gp.main([str(path), '--target-level', '70', '--curve-total', '8000000']), 2)   # named, but Exp 8,123,456 is not at Lv 1 of it


@need_frames
class PreviewFieldsOnOlderFixtures(unittest.TestCase):
    """The preview of the window check is the 強化詳情 panel: level, Exp to the cap, coin cost, 強化經驗加成. No frame of a FILLED preview
    exists (the operator did not tap a tile on 2026-12-13): the panel fields are read here on the older growth fixtures of 2026-12-09
    and on the live frames; the window check on a live filled preview is NOT phone-proven."""

    def test_the_panel_fields_the_window_check_needs_are_read(self):
        reads = [live_read('growth-read/04-after.png'), live_read('growth-read/05-after.png')]
        if tt.RUN18:
            reads += [tt.real_read(tt.image(n), n) for n in ('e5', 'f1', '16-after')]
        for r in reads:
            t = r['target']
            self.assertIsNotNone(t['level'], r['frame'])
            self.assertEqual(t['max_level'], 99, r['frame'])
            self.assertIsNotNone(r['exp_to_max'], r['frame'])
            self.assertIsNotNone(r['fee'], r['frame'])
            self.assertIsNotNone(r['bonus_percent'], r['frame'])

    def test_a_preview_that_misses_a_field_cannot_be_accepted(self):
        game = LiveGame(preview=None)
        code, _, log, _ = run_live(game, approved(daji_read(), window_plan()), max_taps=60)
        self.assertEqual(code, 6)


class WindowPlanFile(unittest.TestCase):
    def good(self):
        read = synthetic_read([('木', 1_000_000, 10), ('木', 400_000, 3), ('木', 150_000, 4)])
        plan = legacy_plan_window(read, 90)
        self.assertTrue(plan['reached'])
        return gw.wrap(read, plan, 2770, [2, 4], 100_000, 'user, test', name=NAME)

    def test_good_window_plan(self):
        data = self.good()
        loaded = gw.load_plan(data)
        self.assertEqual((loaded['window']['level_min'], loaded['window']['level_max'], loaded['window']['target_level']), (85, 95, 90))
        self.assertLess(loaded['total'], loaded['need'])

    def test_refusals(self):
        def bad(change, word):
            data = self.good()
            change(data)
            with self.assertRaises(gw.PlanError, msg=word) as cm:
                gw.load_plan(data)
            self.assertIn(word, str(cm.exception))
        bad(lambda d: d['plan']['window'].update(level_min=96), 'level_min <= target_level')
        bad(lambda d: d['plan']['window'].update(level_max='95'), 'whole numbers')
        bad(lambda d: d['plan']['window'].update(target_level=None), 'whole numbers')
        bad(lambda d: d['plan']['window'].update(exp_lo=d['plan']['total'] + 1), 'below the window')
        bad(lambda d: d['plan']['window'].update(exp_hi=d['plan']['total'] - 1), 'above the window')
        bad(lambda d: (d['plan']['selection'][0].update(value=7_000_000, count=1, owned=3), d['plan']['window'].pop('exp_lo'), d['plan']['window'].pop('exp_hi')), '7,000,000')
        bad(lambda d: d['plan'].update(window=[85, 95]), 'object')
        bad(lambda d: d.update(mode='skill') or d['plan'].update(goal='skill'), 'level tab')
        bad(lambda d: d['plan'].update(reached=False), 'reached')
        bad(lambda d: d['plan'].update(fill_exp=True), 'fill_exp')

    def test_without_a_window_the_old_rule_holds(self):
        data = self.good()
        data['plan'].pop('window')
        with self.assertRaises(gw.PlanError) as cm:
            gw.load_plan(data)
        self.assertIn('less than the need', str(cm.exception))

    def test_wrap_check_plan_and_the_plan_cli_make_a_file_the_tool_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            read = synthetic_read([('木', 1_000_000, 10), ('木', 400_000, 3), ('木', 150_000, 4)])
            (tmp / 'read.json').write_text(json.dumps([read]), encoding='utf-8')
            (tmp / 'plan.json').write_text(json.dumps(legacy_plan_window(read, 90)), encoding='utf-8')
            out = tmp / 'approved.json'
            self.assertEqual(gw.main(['--wrap', str(tmp / 'read.json'), str(tmp / 'plan.json'), '--target-number', '2770', '--cell', '2,4',
                                      '--approved-by', 'user 2026-12-13', '--max-fee', '100000', '--out', str(out)]), 0)
            self.assertEqual(gw.main(['--check-plan', str(out)]), 0)


if __name__ == '__main__':
    unittest.main()
