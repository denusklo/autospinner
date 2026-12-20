"""Work order 98 (issue 68): the screen anchors of stage_info.py / stage_entry.py rest on fixed frame art and labels only. No phone.

The live run of 2026-12-20 stopped on `unknown (not 戰鬥準備 (anchor prep_ability))`: the picture of the anchor held the tops of the ability item ICONS, the bar had 5 items and not 4, the score fell to 0.838.
Part 1 (always): the anchors are what they say (labels and art, windows outside the zones that the account changes), and the classifier does not care what is in those zones (synthetic: a real frame with the HUD,
the team strip, the item bar, the stage name and the item slots replaced by noise; a frame with a popup pasted over the panel).
Part 2 (needs the local archive TOS_SHOTS, else skipped): `fixtures/wo98/anchor-frames.json` lists the frames: positives from six days and many stages (the min score per anchor is printed: the table of the report),
the 戰鬥準備 without the ABILITY bar (refused with its own reason), and the negative set: every dialog, popup and other screen that we have (背包上限已滿, friend request, 體力不足 refill offer, skill dialog, result
and loading screens, the helper list and dialog, the stage list, the battle) and every frame whose anchors match in part. No negative frame is ever a 戰鬥準備 screen or the panel.
"""
import json
import os
from pathlib import Path
import unittest

import cv2
import numpy as np

import stage_reader as R

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
MANIFEST = json.loads((HERE / 'fixtures' / 'wo98' / 'anchor-frames.json').read_text(encoding='utf-8'))
HAVE = (SHOTS / 'live2-1218/d1.png').is_file() and (SHOTS / 'relic9/p03.png').is_file()
PREP = ('prep_title', 'prep_ability', 'prep_confirm', 'prep_flag')

# What the account (or the stage) changes on 戰鬥準備, as boxes x1, y1, x2, y2 of the 1080x2340 frame. No anchor window may touch one.
VARIABLE = {
    'HUD (name, level, stamina bar, coins, stones, avatar, menu)': (0, 0, 1080, 225),
    'team strip, helper slot, skills, the rows of the team (隊伍資訊)': (0, 375, 1080, 905),
    'ability item icons (the count and the icons change with the account; they sit in the middle of the bar)': (160, 1999, 920, 2090),
    'stage name and its level (text on the black bar, x 190 to 700)': (185, 2086, 700, 2160),
    'item slots and the turn limit line (the first slot starts at x 178)': (170, 2160, 640, 2330),
}


def say(text):
    print(text.encode('ascii', 'backslashreplace').decode('ascii'))


def window(a):
    h, w = a['image'].shape
    m = a.get('margin', 0)
    mx, my = (m, m) if isinstance(m, int) else m
    return (a['x'] - mx, a['y'] - my, a['x'] + w + mx, a['y'] + h + my)


def touches(box, other):
    return not (box[2] <= other[0] or other[2] <= box[0] or box[3] <= other[1] or other[3] <= box[1])


class AnchorsAreFixedArt(unittest.TestCase):
    def test_every_anchor_says_what_it_uses_and_has_a_role(self):
        for a in R.anchors():
            self.assertTrue(a.get('uses'), a['name'])
            self.assertIn(a.get('role'), ('core', 'layout', 'tab'), a['name'])

    def test_no_anchor_window_touches_what_the_account_changes(self):
        for a in R.anchors():
            if a['screen'] not in ('prep', 'tab'):
                continue
            box = window(a)
            for what, zone in VARIABLE.items():
                if a['name'].startswith('tab_') and zone[1] == 375:
                    continue   # the tab bar (y 935-975) is the lower edge of the zone of the team strip; the bar itself is fixed art (checked on frames of six days)
                self.assertFalse(touches(box, zone), f'anchor {a["name"]} {box} touches: {what}')

    def test_the_ability_anchor_is_the_label_and_not_the_icons(self):
        a = next(x for x in R.anchors() if x['name'] == 'prep_ability')
        h, w = a['image'].shape
        self.assertLess(window(a)[3], 1999, 'the first icon row is at y 1999; the old anchor (45 px high) reached y 2005 and held the tops of the icons')
        self.assertLessEqual(h, 36)

    def test_the_flag_anchor_stops_before_the_stage_name(self):
        a = next(x for x in R.anchors() if x['name'] == 'prep_flag')
        self.assertLess(window(a)[2], 190, 'the stage name starts at x 190')

    def test_the_gray_conversion_is_the_one_of_the_frame(self):
        """The old loader read the template with IMREAD_GRAYSCALE and the frame went through cvtColor: a still frame scored 0.95 against its own template on the flat dark parts of the banner."""
        a = next(x for x in R.anchors() if x['name'] == 'prep_flag')
        color = cv2.imread(str(R.layout.LAYOUTS / R.layout.current_version() / 'stage_info' / 'prep_flag.png'), cv2.IMREAD_COLOR)
        self.assertTrue((R.gray(color) == a['image']).all())
        canvas = np.zeros((2340, 1080, 3), np.uint8)
        canvas[a['y']:a['y'] + color.shape[0], a['x']:a['x'] + color.shape[1]] = color
        self.assertGreaterEqual(R.match_anchor(canvas, a)['score'], 0.999)


@unittest.skipUnless(HAVE, 'local screenshot archive not present (set TOS_SHOTS)')
class TheAccountDoesNotMatter(unittest.TestCase):
    """A real frame (today's 戰鬥準備 with 5 ability items) with every part that the account changes replaced by noise: the screen stays the same."""
    F = SHOTS / 'live2-1218' / 'd1.png'

    @classmethod
    def setUpClass(cls):
        cls.frame = R.load(cls.F)
        cls.rng = np.random.default_rng(98)

    def noisy(self, box):
        x1, y1, x2, y2 = box
        f = self.frame.copy()
        f[y1:y2, x1:x2] = self.rng.integers(0, 255, (y2 - y1, x2 - x1, 3), dtype=np.uint8)
        return f

    def test_the_real_frame_is_the_panel(self):
        self.assertEqual(R.classify(self.frame)[0], 'wave_panel')

    def test_each_variable_zone_replaced_by_noise(self):
        for what, zone in VARIABLE.items():
            if zone[1] == 375:
                zone = (0, 380, 1080, 900)   # the tab bar below it is part of the screen test
            screen, why = R.classify(self.noisy(zone))
            self.assertEqual(screen, 'wave_panel', f'{what}: {why}')

    def test_the_item_bar_with_fewer_or_other_items(self):
        f = self.frame.copy()
        f[1999:2090, 250:830] = f[2000:2001, 250:830]   # the icons gone: an account with no ability items at all in the bar (the bar itself stays)
        self.assertEqual(R.classify(f)[0], 'wave_panel')
        other = R.load(SHOTS / 'si-1218' / 'b1.png')   # 4 items that morning
        self.assertEqual(R.classify(other)[0], 'team_tab')
        self.assertGreaterEqual(R.match_anchor(self.frame, next(a for a in R.anchors() if a['name'] == 'prep_ability'))['score'], 0.99)
        self.assertGreaterEqual(R.match_anchor(other, next(a for a in R.anchors() if a['name'] == 'prep_ability'))['score'], 0.99)

    def test_a_popup_pasted_over_the_panel_is_not_the_panel(self):
        """The stage-skill tooltip does not dim the screen. Pasted over the tab bar of a plain frame it must not leave a panel."""
        popup = R.load(SHOTS / 'relic9' / 'S5' / 'sc.png')[760:1030, 0:1080]
        f = self.frame.copy()
        f[760:1030, 0:1080] = popup
        screen, why = R.classify(f)
        self.assertEqual(screen, 'unknown', why)
        small = self.frame.copy()
        small[925:985, 300:700] = popup[170:230, 300:700]   # a layer over a part of the tab bar only: the colour test alone saw a tab here
        self.assertEqual(R.classify(small)[0], 'unknown')

    def test_dimmed_frames_are_not_a_screen(self):
        for k in (0.5, 0.7, 0.85):
            self.assertEqual(R.classify((self.frame * k).astype(np.uint8))[0], 'unknown', k)


@unittest.skipUnless(HAVE, 'local screenshot archive not present (set TOS_SHOTS)')
class FramesOfSixDays(unittest.TestCase):
    @staticmethod
    def scores(frame):
        return {a['name']: R.match_anchor(frame, a) for a in R.anchors()}

    def test_positives_from_every_day_and_stage(self):
        rows, days = [], set()
        low = {n: 1.0 for n in PREP + ('tab_info', 'tab_team', 'overview_title')}
        for p in MANIFEST['positive']:
            path = SHOTS / p['frame']
            if not path.is_file():
                continue
            frame = R.load(path)
            screen, why = R.classify(frame)
            self.assertEqual(screen, p['screen'], f'{p["frame"]}: {why}')
            sc = self.scores(frame)
            for n in PREP:
                self.assertTrue(sc[n]['ok'], f'{p["frame"]} {n} {sc[n]}')
                low[n] = min(low[n], sc[n]['score'])
            tab = 'tab_team' if screen == 'team_tab' else 'tab_info'
            low[tab] = min(low[tab], sc[tab]['score'])
            days.add(p['day'])
            rows.append(p['frame'])
        self.assertGreaterEqual(len(rows), 30)
        self.assertGreaterEqual(len(days), 5, days)
        say(f'ANCHOR TABLE positives: {len(rows)} frames of {len(days)} days {sorted(days)}; lowest score per anchor on the right screen: ' + ', '.join(f'{n} {v:.3f}' for n, v in low.items() if n in PREP + ('tab_info', 'tab_team')))
        for n in PREP + ('tab_info', 'tab_team'):
            self.assertGreaterEqual(low[n], 0.97, n)

    def test_the_frames_of_the_second_live_run(self):
        """The four frames of the operator (5 ability items): the very frames where the old anchor scored 0.838."""
        for name in ('prep_info_tab_5abil_A', 'prep_team_tab_5abil_A', 'prep_team_tab_5abil_B', 'prep_team_tab_5abil_entry_stop003'):
            path = SHOTS / 'live2-1218' / 'fixtures-wo98' / f'{name}.png'
            if not path.is_file():
                self.skipTest('fixtures of the operator not present')
            screen, why = R.classify(R.load(path))
            self.assertIn(screen, ('wave_panel', 'team_tab'), f'{name}: {why}')
            self.assertGreaterEqual(self.scores(R.load(path))['prep_ability']['score'], 0.99)

    def test_the_first_run_still_passes(self):
        """The replay of the first run: every frame of si-1218 that was a screen of the walk is the same screen as before."""
        n = 0
        for run in ('si', 'si2'):
            for path in sorted((SHOTS / 'si-1218' / run / 'frames').glob('[0-9]*.png')):
                self.assertEqual(R.classify(R.load(path))[0], 'wave_panel', f'{run}/{path.name}')
                n += 1
        self.assertGreaterEqual(n, 40)

    def test_no_negative_frame_is_a_prep_screen(self):
        rows, kinds = 0, {}
        top = {n: (0.0, '') for n in PREP}
        for group in ('dialog', 'hard', 'sample'):
            for item in MANIFEST[group]:
                frame_path = item['frame'] if isinstance(item, dict) else item
                path = SHOTS / frame_path
                if not path.is_file():
                    continue
                frame = R.load(path)
                if frame.shape[:2] != (2340, 1080):
                    continue
                screen, why = R.classify(frame)
                self.assertEqual(screen, 'unknown', f'{group}: {frame_path} is classified as {screen}')
                rows += 1
                kinds[group] = kinds.get(group, 0) + 1
                sc = self.scores(frame)
                if all(sc[n]['ok'] for n in PREP):
                    continue   # (a prep screen that the tab test refuses: popups, story layout)
                for n in PREP:
                    if sc[n]['score'] > top[n][0]:
                        top[n] = (sc[n]['score'], frame_path)
        self.assertGreaterEqual(kinds.get('dialog', 0), 14)
        self.assertGreaterEqual(rows, 200)
        say(f'ANCHOR TABLE negatives: {rows} frames {kinds} classified unknown; highest single anchor score on a frame that is not a full prep screen: ' + ', '.join(f'{n} {v[0]:.3f}' for n, v in top.items()))

    def test_the_named_dialogs_each_fail_the_core_anchors_or_the_tab_bar(self):
        by = {}
        for item in MANIFEST['dialog']:
            path = SHOTS / item['frame']
            if not path.is_file():
                continue
            frame = R.load(path)
            sc = self.scores(frame)
            failed = [n for n in PREP if not sc[n]['ok']]
            screen, why = R.classify(frame)
            self.assertEqual(screen, 'unknown', item['frame'])
            by[item['frame']] = (item['what'], failed or [why])
        self.assertIn('stone-run/r2b/p0.png', by, 'the 背包上限已滿 frame of the incident of 2026-12-17')
        for frame, (what, why) in by.items():
            say(f'  DIALOG {frame}: {what} -> {why}')

    def test_prep_without_the_ability_bar_is_refused_with_its_own_reason(self):
        n = 0
        for item in MANIFEST['nobar']:
            path = SHOTS / item['frame']
            if not path.is_file():
                continue
            screen, why = R.classify(R.load(path))
            self.assertEqual(screen, 'unknown', item['frame'])
            self.assertIn('without the ABILITY bar', why, item['frame'])
            self.assertTrue(self.scores(R.load(path))['prep_title']['ok'])
            n += 1
        self.assertGreaterEqual(n, 10)

    def test_a_dialog_pasted_over_a_prep_frame_never_leaves_a_prep_screen(self):
        base = R.load(SHOTS / 'live2-1218' / 'd1.png')
        for rel in ('stone-run/r2b/p0.png', 'diva/h5/r01.png', 'relic9/s1b.png'):
            dlg = R.load(SHOTS / rel)
            for box in ((0, 560, 1080, 1700), (0, 300, 1080, 2000)):
                f = base.copy()
                f[box[1]:box[3], box[0]:box[2]] = dlg[box[1]:box[3], box[0]:box[2]]
                self.assertEqual(R.classify(f)[0], 'unknown', (rel, box))


if __name__ == '__main__':
    unittest.main()
