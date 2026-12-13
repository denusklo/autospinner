"""Work order 81, item 6: the whole 'level up a card' route persists in tracked files.

 - ONE table of tap and swipe points: layouts/<game version>/growth/points.json (read by growth_points.py): name, screen, check.
 - growth.py takes every point, zone and forbidden zone from it and sends only inputs of that table; its actions.log names the point,
   the coordinates, the frame before and the frame after.
 - the recipe 'Level up a card' of the backpack skill names commands that exist (`--help` runs) and options that exist.
 - the label of a point is on the recorded live frame at that place (OCR, cached).
Frames: phone/screenshots/sun-play of the main folder (read-only); the tests that need them skip when the archive is absent."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import growth as gw  # noqa: E402
import growth_points as gpts  # noqa: E402
import ocr_cache  # noqa: E402
import test_growth_window as tw  # noqa: E402

ROOT = HERE.parents[3]
SKILL = HERE.parent / 'SKILL.md'
POINTS = gpts.load()
NAMES = set(POINTS.points)


def inside(xy, box):
    return box[0] <= xy[0] <= box[2] and box[1] <= xy[1] <= box[3]


class Table(unittest.TestCase):
    def test_the_layout_in_use_has_the_table_and_every_point_is_complete(self):
        self.assertEqual(POINTS.version, (ROOT / '.agents/skills/tos-phone-tour/layouts/CURRENT').read_text(encoding='utf-8').strip())
        for name, p in POINTS.points.items():
            for key in ('kind', 'screen', 'driver', 'check'):
                self.assertTrue(p.get(key), (name, key))
            self.assertIn(p['screen'], gpts.SCREENS, name)
            self.assertTrue(p.get('seen'), f'{name}: where was it seen?')
            if p['kind'] in ('tap', 'longpress'):
                self.assertTrue(p.get('xy') or p.get('zone') or p.get('status'), name)

    def test_the_route_points_are_all_there(self):
        for name in ('backpack_open', 'grid_to_top', 'grid_scroll', 'cell', 'detail_back', 'popup_fusion', 'popup_close', 'tab_level', 'tab_skill',
                     'show_all', 'tile', 'list_scroll', 'growth_back_arrow'):
            self.assertIn(name, NAMES)
        self.assertIn('NOT RECORDED', POINTS.points['list_scroll']['status'])      # honest: the swipe of the operator was not logged
        self.assertEqual(set(POINTS.forbidden), {'確定 button', '填滿經驗值 button', 'bottom bar (分解封印卡, 移至素材背包, panel)'})

    def test_refs_are_resolved_from_places_and_geometry_not_copied(self):
        for name, p in POINTS.points.items():
            if p.get('ref'):
                raw = POINTS.raw['points'][name]
                self.assertNotIn('xy', raw, f'{name}: a ref point has no copy of its coordinates')
                self.assertNotIn('swipe', raw, name)
        places = {x['name']: x['tap'] for x in POINTS.layout.places['places']}
        self.assertEqual(list(POINTS.xy('backpack_open')), places['背包'])
        geo = POINTS.layout.geometry['backpack_scan']
        self.assertEqual(POINTS.points['grid_scroll']['swipe'], [geo['swipe_x'], geo['swipe_from_y'], geo['swipe_x'], geo['swipe_to_y'], geo['swipe_ms']])
        self.assertEqual(POINTS.points['grid_to_top']['swipe'], [geo['swipe_x'], geo['swipe_to_y'], geo['swipe_x'], geo['swipe_from_y'], geo['swipe_ms']])

    def test_fixed_points_lie_in_their_zone_and_outside_every_forbidden_zone(self):
        for name, p in POINTS.points.items():
            if p.get('xy') and p['driver'].startswith('growth.py'):
                self.assertTrue(inside(p['xy'], p['zone']), name)
            if p.get('xy') and p['screen'] != 'city':        # the forbidden zones belong to the backpack screens, not the city
                for fname, box in POINTS.forbidden.items():
                    self.assertFalse(inside(p['xy'], box), (name, fname))
        self.assertLessEqual(POINTS.zones['tile'][3], POINTS.forbidden['bottom bar (分解封印卡, 移至素材背包, panel)'][1])

    def test_a_layout_without_the_table_stops_the_tool(self):
        with self.assertRaises(gpts.PointsError) as cm:
            gpts.Points('2026.700')
        self.assertIn('tour the 強化合成 route again', str(cm.exception))

    def test_a_bad_table_is_refused(self):
        probe = gpts.Points.__new__(gpts.Points)
        probe.layout = POINTS.layout
        cases = (('popup_fusion', lambda p: p.pop('check'), 'check'),
                 ('show_all', lambda p: p.update(xy=[5, 5]), 'outside its zone'),
                 ('tile', lambda p: p.pop('zone'), 'zone'),
                 ('tab_level', lambda p: p.update(screen='nowhere'), 'unknown'),
                 ('backpack_open', lambda p: p.update(ref={'places': 'no such place'}), 'places.json'),
                 ('popup_close', lambda p: p.pop('xy'), 'needs xy'))
        for name, change, word in cases:
            point = json.loads(json.dumps(POINTS.raw['points'][name]))
            change(point)
            with self.assertRaises(gpts.PointsError, msg=name) as cm:
                probe._resolve(name, point)
            self.assertIn(word, str(cm.exception), name)

    def test_the_command_prints_the_table(self):
        self.assertEqual(gpts.main([]), 0)
        run = subprocess.run([sys.executable, str(HERE / 'growth_points.py'), '--help'], capture_output=True, timeout=120)
        self.assertEqual(run.returncode, 0)


class OnePlace(unittest.TestCase):
    def test_growth_constants_are_the_table(self):
        self.assertEqual(gw.TAP_ZONES, POINTS.zones)
        self.assertEqual(gw.FORBIDDEN, POINTS.forbidden)
        self.assertEqual(gw.FUSION_POINT, POINTS.xy('popup_fusion'))
        self.assertEqual(gw.SHOW_ALL_POINT, POINTS.xy('show_all'))
        self.assertEqual(gw.TAB_POINTS, {'level': POINTS.xy('tab_level'), 'skill': POINTS.xy('tab_skill')})
        self.assertEqual((gw.TILE_DY, gw.TILE_BOX), (POINTS.regions['tile']['dy'], tuple(POINTS.regions['tile']['box'])))
        self.assertEqual(gw.gr.CONFIRM, POINTS.confirm)

    def test_no_coordinate_literals_in_the_tools(self):
        for name in ('growth.py', 'growth_read.py'):
            source = (HERE / name).read_text(encoding='utf-8')
            for pattern in (r'^\w*(POINT|ZONES|FORBIDDEN|TAB_POINTS)\w*\s*=\s*[\(\{]\s*\d', r'^\w*(POINT|ZONES)\w*\s*=\s*\(\d', r'^CONFIRM\s*=\s*\(\d', r'^TABS\s*=\s*\{[^}]*\d{3}'):
                self.assertIsNone(re.search(pattern, source, re.M), (name, pattern))
        for pattern in (r"send\([^)]*,\s*[1-9]\d*\s*,\s*[1-9]\d*", r"\.tap\(\s*\d"):
            self.assertIsNone(re.search(pattern, (HERE / 'growth.py').read_text(encoding='utf-8')), pattern)

    def test_every_send_of_the_tool_names_a_growth_point_of_the_table(self):
        source = (HERE / 'growth.py').read_text(encoding='utf-8')
        named = set(re.findall(r"self\.send\(\w+, '(\w+)'", source))
        self.assertIn("f'tab_{mode}'", source)
        named |= {'tab_level', 'tab_skill'}
        self.assertTrue({'cell', 'popup_fusion', 'show_all', 'tile', 'detail_back', 'tab_level', 'tab_skill'} <= named, named)
        for name in named:
            self.assertIn(name, NAMES, name)
            self.assertTrue(POINTS.points[name]['driver'].startswith('growth.py'), name)
        self.assertEqual(set(POINTS.point_names('growth.py')), {'cell', 'detail_back', 'popup_fusion', 'tab_level', 'tab_skill', 'show_all', 'tile'})

    def test_a_point_that_is_not_in_the_table_or_the_wrong_screen_is_refused_before_any_input(self):
        class Dev:
            def tap(self, *a):
                raise AssertionError('input sent')

            longpress = back = tap

        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            g = gw.Growth(Dev(), gw.load_plan(tw.approved(tw.synthetic_read([('木', 1_000_000, 10)]), tw.legacy_plan_window(
                tw.synthetic_read([('木', 1_000_000, 10)]), 90))), Path(tmp))
            blank = np.zeros((2340, 1080, 3), np.uint8)       # classify() calls this 'other'
            with self.assertRaises(gw.Stop) as cm:
                g.send(blank, 'confirm', 900, 1780, 'x')
            self.assertIn('not a growth.py point', str(cm.exception))
            with self.assertRaises(gw.Stop) as cm:
                g.send(blank, 'show_all', 770, 296, 'x')
            self.assertIn('belongs to the growth screen', str(cm.exception))
            self.assertEqual(list(Path(tmp).iterdir()), [])


@tw.need_frames
class FromTheRun(unittest.TestCase):
    """A whole run on the recorded frames: every input is a named point of the table, with its frames in actions.log."""

    def run_flow(self):
        read = tw.state_read(('level', True))
        data = tw.approved(read, tw.legacy_plan_window(read, 90))
        game = tw.LiveGame(preview=90)
        log = []
        game.stopped = lambda: False
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            engine = tw.gr.screen.engine()
            code, g = gw.run(gw.load_plan(data), Path(tmp) / 'run', game, say=log.append, read_fn=game.read_fn, sleep=lambda s: None, clock=tw.tt.Clock(),
                             max_taps=60, tap_rule='add', version_fn=lambda: gw.POINTS.version,
                             number_fn=lambda img: gw.inv.details(engine, img, 'detail')['card_id'],
                             popup_fn=lambda img: gw.inv.details(engine, img, 'popup'))
            files = sorted(p.name for p in (Path(tmp) / 'run').iterdir())
            actions = (Path(tmp) / 'run/actions.log').read_text(encoding='utf-8')
        self.assertEqual(code, 0, log)
        return game, g, files, actions

    def test_every_input_is_a_point_of_the_table_inside_its_zone(self):
        game, g, files, actions = self.run_flow()
        kinds = [s[0] for s in g.pad.sent]
        self.assertTrue({'cell', 'popup_fusion', 'tab_level', 'show_all', 'tile'} <= set(kinds), kinds)
        for kind, x, y, why in g.pad.sent:
            p = POINTS.points[kind]
            self.assertTrue(p['driver'].startswith('growth.py'), kind)
            if p['kind'] == 'key':                       # BACK: no coordinates
                self.assertEqual((x, y), (0, 0))
                continue
            self.assertTrue(inside((x, y), p['zone']), (kind, x, y))
            if p.get('xy'):
                self.assertEqual((x, y), tuple(p['xy']), kind)
            for fname, box in POINTS.forbidden.items():
                self.assertFalse(inside((x, y), box), (kind, fname))
        popup = [s for s in g.pad.sent if s[0] == 'popup_fusion']
        self.assertEqual([(s[1], s[2]) for s in popup], [POINTS.xy('popup_fusion')])

    def test_actions_log_has_the_point_the_coordinates_and_both_frames_of_every_input(self):
        game, g, files, actions = self.run_flow()
        inputs = [l for l in actions.splitlines() if ' | point ' in l]
        afters = [l for l in actions.splitlines() if ' | after: ' in l]
        self.assertEqual(len(inputs), len(game.inputs))
        self.assertEqual(len(afters), len(inputs))
        for line in inputs:
            ts, before, what, point, why = [part.strip() for part in line.split(' | ', 4)]
            name = point.split(' ', 1)[1]
            self.assertIn(name, NAMES)
            self.assertRegex(what, r'^(tap|longpress) \d+,\d+$|^back$')
            self.assertIn(before, files)
            after = next(a for a in afters if a.split(' | ')[1] == before).split(' | after: ')[1]
            self.assertTrue(after in files, (before, after))
        self.assertIn('final.png', files)
        self.assertIn('| point detail_back |', actions)
        self.assertTrue(any(l.endswith('after: final.png') for l in afters))

    def test_a_stop_still_closes_the_log(self):
        game = tw.LiveGame(preview=None)
        data = tw.approved(tw.daji_read(), tw.window_plan())
        code, g, log, files = tw.run_live(game, data, max_taps=60)
        self.assertEqual(code, 6)
        self.assertIn('after: ', game.actions.splitlines()[-1])


@tw.need_frames
class Labels(unittest.TestCase):
    """The label of a point is on the live frame at that place (OCR of the recorded frame; the layout check made before the tap is the
    screen anchor, this pins what the operator reads there)."""
    FRAMES = {'backpack_open': 'growth-read/01-before.png', 'popup_fusion': 'growth-read/03-before.png', 'tab_level': 'growth-read/04-after.png',
              'tab_skill': 'growth-read/04-after.png', 'show_all': 'growth-read/04-after.png', 'growth_back_arrow': 'growth-read/04-after.png'}

    def test_the_label_is_at_the_place(self):
        ocr_cache.install()
        engine = tw.gr.screen.engine()
        norm = tw.gw.normalize
        for name, rel in self.FRAMES.items():
            label = POINTS.points[name]['label']
            x1, y1, x2, y2 = label['region']
            rows = tw.gr.screen.rows(engine, tw.frame(rel)[y1:y2, x1:x2], x1, y1)
            texts = [norm(t) for t, score, x, y in rows if score >= .7]
            want = norm(label['text'])
            # the OCR may drop a character of a title (選素材 for 選擇素材): a read of 3+ characters that is a subsequence counts
            ok = any(want in t or (len(t) >= 3 and self.subsequence(t, want)) for t in texts)
            self.assertTrue(ok, (name, label['text'], texts))
            if POINTS.points[name].get('xy'):
                self.assertTrue(label['region'][0] - 300 <= POINTS.points[name]['xy'][0] <= label['region'][2] + 300, name)

    @staticmethod
    def subsequence(small, big):
        it = iter(big)
        return all(c in it for c in small)

    def test_the_fixed_points_lie_on_the_button_of_their_label(self):
        for name in ('tab_level', 'tab_skill', 'show_all', 'popup_fusion'):
            p = POINTS.points[name]
            self.assertTrue(inside(p['xy'], p['label']['region']), name)


class OneWording(unittest.TestCase):
    """Review 81 M3: one wording everywhere: only the USER presses 確定 and decides to leave; the operator touches nothing and reports."""

    def test_the_four_places_say_the_same_and_no_text_lets_the_operator_clear_a_selection(self):
        self.assertIn('Only the USER presses 確定', gw.USER_ONLY)
        self.assertIn('touches nothing', gw.USER_ONLY)
        skill = SKILL.read_text(encoding='utf-8')
        points = POINTS.path.read_text(encoding='utf-8')
        for name, text in (('SKILL.md', skill), ('points.json', points), ('growth.py docstring', gw.__doc__)):
            self.assertIn('USER', text, name)
            for bad in ('clear it by hand', 'clear the selection by hand', 'unless you accept', 'leave with the back arrow'):
                self.assertNotIn(bad, text, (name, bad))
        self.assertIn('touches nothing', skill)
        self.assertIn('the operator touches nothing', points)
        source = (HERE / 'growth.py').read_text(encoding='utf-8')
        for bad in ('clear it by hand', 'clear the selection by hand', 'unless you accept'):
            self.assertNotIn(bad, source, bad)
        self.assertIn('the USER decides', POINTS.points['growth_back_arrow']['check'])


class Recipe(unittest.TestCase):
    """The recipe 'Level up a card' of the backpack skill: its commands run `--help` and its options exist."""

    def recipe(self):
        text = SKILL.read_text(encoding='utf-8')
        start = text.index('## Level up a card')
        end = text.find('\n## ', start + 5)
        return text[start:end if end != -1 else None]

    def test_the_recipe_exists_and_is_short_and_names_the_rules(self):
        section = self.recipe()
        steps = [l for l in section.splitlines() if re.match(r'^\d+\.', l)]
        self.assertTrue(5 <= len(steps) <= 10, len(steps))
        for word in ('確定', 'duplicate', '7,000,000', 'window', '--target-level', '--where', '--wrap', '--dry', '--proven', '--tap-rule', 'layout.py status', 'USER', 'points.json', 'growth_back_arrow', '技能強化'):
            self.assertIn(word, section)

    def test_every_command_of_the_recipe_runs_help_and_knows_its_options(self):
        section = self.recipe()
        commands = {}
        for line in section.splitlines():
            for token in re.findall(r'`([^`]+)`', line):
                m = re.match(r'(?:\$B|\.agents/skills/tos-backpack/scripts)/(\w+\.py)\b(.*)', token) or re.match(r'(?:\$S|\.agents/skills/tos-phone-tour/scripts)/(\w+\.py)\b(.*)', token)
                if m:
                    commands.setdefault(m[1], set()).update(re.findall(r'--[a-z][a-z-]*', m[2]))
        self.assertTrue({'growth_read.py', 'growth_plan.py', 'growth.py'} <= set(commands), commands)
        for script, options in commands.items():
            path = HERE / script
            if not path.exists():
                path = ROOT / '.agents/skills/tos-phone-tour/scripts' / script
            self.assertTrue(path.exists(), script)
            run = subprocess.run([sys.executable, str(path), '--help'], capture_output=True, timeout=170, env={**__import__('os').environ, 'PYTHONIOENCODING': 'utf-8'})
            self.assertEqual(run.returncode, 0, (script, run.stderr[-400:]))
            helptext = run.stdout.decode('utf-8', 'replace')
            for option in options:
                self.assertIn(option, helptext, (script, option))


if __name__ == '__main__':
    unittest.main()
