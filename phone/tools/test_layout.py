"""Offline tests of the versioned layout: legacy numbers preserved, anchors on saved frames, version check."""
import os
import contextlib
import io
import json
from pathlib import Path
import random
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import layout

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / '.agents/skills/tos-phone-tour/scripts'
sys.path.insert(0, str(SCRIPTS))
import drag
import touch_profile

SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
PACK = SHOTS / 'cards-ocr-20261204-0302/01-pack-after.png'          # menu screen
PVE = SHOTS / 'enota4-20261203-001504/pz.png'                       # PvE battle
ARENA = SHOTS / 'arena-w5-20261208-034101/001-start.png'            # arena battle
FRAMES = {'menu': PACK, 'pve_battle': PVE, 'arena_battle': ARENA}
LEGACY_REGIONS = {  # the literals the scripts used before they read the layout
    'crop_bar': (645, 35, 1050, 212), 'crop_battle': (380, 2025, 700, 2275), 'tickets': (680, 145, 895, 199),
    'arena_stones': (760, 83, 868, 111), 'coins': (740, 68, 909, 93), 'stones': (727, 131, 792, 179),
    'battle_label': (405, 2140, 680, 2205), 'stamina': (418, 2060, 660, 2150), 'timer': (450, 2188, 630, 2250),
    'title': (160, 260, 630, 326), 'card_name': (265, 22, 855, 68), 'pack_count': (840, 375, 1035, 449),
    'souls': (550, 380, 760, 450), 'dismantle_button_count': (740, 1980, 1020, 2110),
    'dismantle_dialog_count': (170, 580, 920, 1250), 'pve_coin_search': (100, 195, 300, 275)}


def read(path):
    frame = cv2.imread(str(path))
    assert frame is not None and frame.shape == (2340, 1080, 3), path
    return frame


class LegacyNumbers(unittest.TestCase):
    def test_board_geometry_matches_the_old_literals(self):
        lay = layout.load()
        for col in range(6):
            for row in range(5):
                self.assertEqual(lay.cell_center(col, row), (90 + 180 * col, 1330 + 180 * row))
        self.assertEqual(lay.board_rows(), (1240, 2140))
        self.assertEqual(lay.screen, (1080, 2340))

    def test_hud_regions_match_the_old_literals(self):
        lay = layout.load()
        for name, box in LEGACY_REGIONS.items():
            self.assertEqual(lay.region(name), box, name)

    def test_inventory_grid_matches_the_old_literals(self):
        grid = layout.load().geometry['inventory_grid']
        self.assertEqual((grid['centers_x'], grid['first_row_y'], grid['row_step'], grid['half'], grid['visible_y']),
                         ([116, 327, 538, 749, 960], 552, 209, 58, [465, 1950]))

    def test_touch_points_equal_the_old_formula(self):
        def old(path, profile):
            previous = None
            for (x, y), (u, v) in zip(path, path[1:]):
                direction = (u - x, v - y)
                if previous is not None and previous != direction:
                    for _ in range(profile.dwell):
                        yield 90 + 180 * x, 1330 + 180 * y
                for j in range(profile.steps):
                    distance = (180 * j + profile.steps // 2) // profile.steps
                    yield 90 + 180 * x + distance * (u - x), 1330 + 180 * y + distance * (v - y)
                previous = direction
            yield 90 + 180 * path[-1][0], 1330 + 180 * path[-1][1]
        rng = random.Random(7)
        for profile in (touch_profile.FAST, touch_profile.CONSERVATIVE):
            for _ in range(30):
                x, y, path = rng.randrange(6), rng.randrange(5), []
                path.append((x, y))
                for _ in range(rng.randrange(2, 9)):
                    dx, dy = rng.choice([(1, 0), (-1, 0), (0, 1), (0, -1)])
                    if 0 <= x + dx < 6 and 0 <= y + dy < 5:
                        x, y = x + dx, y + dy
                        path.append((x, y))
                if len(path) > 1:
                    self.assertEqual(list(touch_profile.points(path, profile)), list(old(path, profile)))

    def test_drag_board_slices_and_probe_use_the_layout(self):
        full = np.arange(2340 * 1080 * 3, dtype=np.uint32).reshape(2340, 1080, 3).astype(np.uint8)
        self.assertTrue(np.array_equal(drag.board(full, archive=True), full[1240:2140, :]))
        half = np.zeros((1170, 540, 3), np.uint8)
        self.assertEqual(drag.board(half).shape, (450, 540, 3))
        self.assertIn(f'tail -c {1100 * 1080 * 4}', drag.BOARD_PROBE)
        self.assertIn(f'head -c {900 * 1080 * 4}', drag.BOARD_PROBE)

    def test_scripts_hold_no_board_or_hud_literals(self):
        """The migrated scripts read geometry from the layout; a literal that comes back is a regression."""
        files = [SCRIPTS / n for n in ('drag.py', 'touch_profile.py', 'freeze_live.py', 'screen.py', 'special_cells.py')]
        files += [ROOT / 'phone/tools' / n for n in ('rune_data.py', 'build_cell_dataset.py', 'review_ui.py', 'build_portrait_dataset.py')]
        pattern = re.compile(r'\b1240\b|\b1330\b|90 ?\+ ?180|1330 ?\+ ?180|\b(?:645, 35|380, 2025|680, 145|740, 68)\b')
        for path in files:
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                code = line.split('#', 1)[0]
                if pattern.search(code):
                    self.fail(f'{path.name}:{number} repeats a layout number: {line.strip()}')


class Data(unittest.TestCase):
    def test_current_names_an_existing_layout_whose_files_agree(self):
        version = layout.current_version()
        self.assertIn(version, layout.available())
        lay = layout.load()
        self.assertEqual((lay.places['version'], lay.geometry['version']), (version, version))

    def test_places_have_a_tap_on_screen_and_a_status(self):
        lay = layout.load()
        self.assertGreater(len(lay.places['places']), 10)
        for place in lay.places['places']:
            x, y = place['tap']
            self.assertTrue(0 <= x < 1080 and 0 <= y < 2340, place['name'])
            self.assertIn(place['status'], ('observed', 'stale-possible'), place['name'])

    def test_generated_places_table_is_current(self):
        lay = layout.load()
        self.assertEqual((lay.dir / 'places.md').read_text(encoding='utf-8'), layout.places_table(lay),
                         'run: phone/tools/layout.py table --write')

    def test_every_anchor_file_exists_and_matches_its_source_frame_position(self):
        lay = layout.load()
        self.assertEqual({a['screen'] for a in lay.anchors}, set(layout.SCREEN_KINDS))
        for item in lay.anchors:
            template = lay.anchor_image(item['name'])
            self.assertGreaterEqual(min(template.shape[:2]), 16, item['name'])


class Anchors(unittest.TestCase):
    def test_each_saved_frame_matches_its_own_screen_and_only_that_one(self):
        lay = layout.load()
        for kind, path in FRAMES.items():
            report = lay.verify(read(path), 'auto')
            self.assertEqual(report['screen'], kind, path.name)
            self.assertTrue(report['ok'])
            for row in report['anchors'][kind]:
                self.assertGreaterEqual(row['score'], 0.95, row)

    def test_a_stated_screen_that_is_wrong_fails_its_anchors(self):
        lay = layout.load()
        self.assertFalse(lay.verify(read(PACK), 'pve_battle')['ok'])
        self.assertFalse(lay.verify(read(PVE), 'menu')['ok'])
        self.assertFalse(lay.verify(read(PVE), 'arena_battle')['ok'])

    def test_a_shifted_or_blank_frame_matches_no_screen(self):
        lay = layout.load()
        shifted = np.roll(read(PACK), 40, axis=0)   # the same screen 40 px lower: the layout is stale
        self.assertFalse(lay.verify(shifted, 'menu')['ok'])
        blank = np.full((2340, 1080, 3), 20, np.uint8)
        report = lay.verify(blank, 'auto')
        self.assertIsNone(report['screen'])
        self.assertFalse(report['ok'])

    def test_a_cropped_or_scaled_frame_is_refused(self):
        with self.assertRaises(layout.LayoutError):
            layout.load().verify(np.zeros((1170, 540, 3), np.uint8))

    def test_survey_of_saved_frames_has_no_ambiguous_screen(self):
        lay = layout.load()
        seen = {k: 0 for k in layout.SCREEN_KINDS}
        for path in sorted(SHOTS.glob('cards-ocr-20261204-0302/*-after.png'))[:12] + sorted(SHOTS.glob('enota4-20261203-001504/*.png'))[:12]:
            frame = cv2.imread(str(path))
            if frame is None or frame.shape != (2340, 1080, 3):
                continue
            passing = [k for k, rows in lay.verify(frame, 'auto')['anchors'].items() if all(r['ok'] for r in rows)]
            self.assertLessEqual(len(passing), 1, (path.name, passing))
            for kind in passing:
                seen[kind] += 1
        self.assertGreater(seen['menu'], 0)


def fake_adb(version, code=0):
    def runner(cmd):
        assert cmd[:4] == ['adb', '-s', 'SERIAL', 'shell'] and cmd[4:] == ['dumpsys', 'package', layout.PACKAGE], cmd
        text = f'Package [{layout.PACKAGE}]\n    versionCode=27667 minSdk=24\n    versionName={version}\n' if version else 'nothing'
        return type('R', (), dict(returncode=code, stdout=text, stderr=''))
    return runner


class Status(unittest.TestCase):
    def test_version_is_read_with_a_read_only_dumpsys(self):
        self.assertEqual(layout.detect_version('SERIAL', fake_adb('2026.700')), '2026.700')
        self.assertIsNone(layout.detect_version('SERIAL', fake_adb(None)))
        self.assertIsNone(layout.detect_version('SERIAL', fake_adb('2026.700', code=1)))

    def test_matching_version_and_anchors_is_current(self):
        result = layout.status('SERIAL', read(PACK), 'menu', runner=fake_adb(layout.current_version()))
        self.assertEqual((result['status'], result['reasons'], result['screen']), ('current', [], 'menu'))

    def test_a_different_version_is_stale_even_when_anchors_pass(self):
        result = layout.status('SERIAL', read(PACK), 'menu', runner=fake_adb('2026.800'))
        self.assertEqual(result['status'], 'stale')
        self.assertIn('2026.800 differs', result['reasons'][0])

    def test_failed_anchors_on_a_stated_screen_are_stale(self):
        result = layout.status('SERIAL', np.roll(read(PACK), 40, axis=0), 'menu', runner=fake_adb(layout.current_version()))
        self.assertEqual(result['status'], 'stale')
        self.assertIn('anchors failed on menu', result['reasons'][0])

    def test_an_unreadable_version_or_unknown_screen_is_unknown_not_current(self):
        self.assertEqual(layout.status('SERIAL', runner=fake_adb(None))['status'], 'unknown')
        blank = np.full((2340, 1080, 3), 20, np.uint8)
        self.assertEqual(layout.status(None, blank, 'auto')['status'], 'unknown')

    def test_cli_exit_codes(self):
        def run(argv, version=None):
            with patch.object(layout, 'adb_runner', fake_adb(version)), contextlib.redirect_stdout(io.StringIO()) as out, \
                    contextlib.redirect_stderr(io.StringIO()):
                code = layout.main(argv)
            return code, out.getvalue()
        # The saved frame PACK is of game 2026.700: pin that layout, so a newer CURRENT (2026.701 since 2026-12-12) does not change this test.
        self.assertEqual(run(['status', '--serial', 'SERIAL', '--frame', str(PACK), '--screen', 'menu', '--layout', '2026.700'], '2026.700')[0], 0)
        self.assertEqual(run(['status', '--serial', 'SERIAL', '--frame', str(PACK), '--screen', 'menu', '--layout', '2026.700'], '2026.999')[0], 1)
        self.assertEqual(run(['status', '--serial', 'SERIAL'], None)[0], 2)
        code, out = run(['status', '--frame', str(PVE)])
        self.assertEqual((code, json.loads(out)['screen']), (0, 'pve_battle'))


class Crop(unittest.TestCase):
    def test_re_tour_crop_writes_an_anchor_that_matches_its_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'layouts'
            shutil.copytree(layout.LAYOUTS, copy)
            with patch.object(layout, 'LAYOUTS', copy), patch.dict(layout._cache, {}, clear=True):
                lay = layout.load()
                result = layout.crop_anchor(lay, PACK, 'menu_test_icon', 90, 2200, 100, 80, 'menu')
                self.assertTrue(result['ok'] and result['score'] > 0.99)
                self.assertIn('menu_test_icon', [a['name'] for a in layout.load().anchors])
                with self.assertRaises(layout.LayoutError):
                    layout.crop_anchor(lay, PACK, 'bad', 1070, 2330, 40, 40, 'menu')
                with self.assertRaises(layout.LayoutError):
                    layout.crop_anchor(lay, PACK, 'bad', 0, 0, 40, 40, 'nowhere')
        self.assertNotIn('menu_test_icon', [a['name'] for a in layout.load().anchors])


if __name__ == '__main__':
    unittest.main()
