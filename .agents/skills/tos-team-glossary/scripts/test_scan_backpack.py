"""Offline tests of scan_backpack.py with a fake adb that replays saved frames. No phone, no network.

Frames come from the local archive phone/screenshots (not tracked): the 2026-12-01 scroll scan and
cards-20261206-142416. Tests that need them skip when the archive is absent.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scan_backpack as sb
import inventory as inv

sys.path.insert(0, str(inv.ROOT / '.agents/skills/tos-phone-tour/scripts'))
import ocr_cache  # noqa: E402

ARCHIVES = [inv.ROOT / 'phone/screenshots', Path(r'C:\Projects\autospinner\phone\screenshots')]
ARCH = next((p for p in ARCHIVES if (p / 'cards-20261206-142416/0001-grid.png').is_file()), None)
SCROLL = ARCH / 'full-scan-20261201-031312' if ARCH else None
CARDS = ARCH / 'cards-20261206-142416' if ARCH else None
need_archive = unittest.skipUnless(ARCH and (SCROLL / '054.png').is_file(), 'local screenshot archive not present')
TABLE = '名稱 假面騎士Decade 屬性 暗 編號 2704 稀有 6★ 空間 14 種族 人類 系列 假面騎士'


_images = {}


def read_image(path, flags=cv2.IMREAD_COLOR):
    """cv2.imread with a cache: the tests read the same few archive frames again in every test (50 ms each). The cache keeps the
    decoded frame and returns a copy, so a test may change what it gets (work order 60)."""
    key = (str(path), flags)
    if key not in _images:
        _images[key] = cv2.imread(str(path), flags)
    image = _images[key]
    return None if image is None else image.copy()


# Work order 106 (issue #74): the scanner refuses to start below 6 GB free. The tests never read the free space of the real disk: they inject a reading.
ENOUGH_DISK = lambda path: 100 * 2 ** 30  # noqa: E731

_encoded = {}


def png(image, level=3):
    # Encoding a full frame costs 0.1 to 0.3 s and the tests replay the same few frames, each test reading them again from the
    # archive (a new array). Work order 60: the cache is keyed by the CONTENT of the frame (and the level, which gives different
    # bytes to the same picture), so every distinct frame is encoded once per process, not once per test.
    key = (hashlib.md5(np.ascontiguousarray(image).tobytes()).digest(), image.shape, level)
    if key not in _encoded:
        # Stored (uncompressed) PNG: decoding is four times faster than level 3. The level only has to give the same picture different
        # bytes (the scanner refuses two slots with the same capture): it adds that many padding bytes after IEND, which decoders ignore.
        _encoded[key] = cv2.imencode('.png', image, [cv2.IMWRITE_PNG_COMPRESSION, 0])[1].tobytes() + b'\0' * level
    return _encoded[key]


class FakeDevice:
    """Replays saved frames. Grid frames are scroll positions; a press on a portrait opens a detail."""

    def __init__(self, grids, detail, offsets=None, pos=0, press_screen=None):
        self.grids, self.detail, self.pos, self.screen = grids, detail, pos, 'grid'
        self.offsets = offsets or [0] * len(grids)
        self.inputs, self.presses, self.n = [], [], 0
        self.press_screen = press_screen or {}
        self.override = None
        self.serial = 'fake'

    def start_checks(self):
        pass

    def ready(self):
        pass

    def screencap(self):
        if self.override is not None:
            return self.override
        if self.screen == 'detail':
            return self.variant()
        return png(self.grids[self.pos], 3)

    def variant(self):
        # Same pixels, different PNG bytes: every detail capture is a distinct file.
        return png(self.detail, 1 + self.n % 9)

    def slot_under(self, x, y):
        col = min(range(5), key=lambda c: abs(sb.CENTERS[c] - x))
        assert abs(sb.CENTERS[col] - x) <= 40, f'press x {x} is not on a portrait column'
        assert 548 <= y <= 1700, f'press y {y} outside the safe band'
        row = round((y + self.offsets[self.pos] - 552) / sb.GEO['row_pitch'])
        return 5 * row + col + 1

    def longpress(self, x, y, ms):
        assert self.screen == 'grid' and ms >= 800
        self.inputs.append(('press', x, y))
        slot = self.slot_under(x, y)
        self.presses.append(slot)
        self.n += 1
        if slot in self.press_screen:
            self.override = self.press_screen[slot]
            return
        self.screen = 'detail'

    def swipe(self, x1, y1, x2, y2, ms):
        assert x1 == x2 == sb.GEO['swipe_x'] and 700 <= min(y1, y2) and max(y1, y2) <= 1700
        self.inputs.append(('swipe', y1, y2))
        step = 1 if y1 > y2 else -1
        self.pos = max(0, min(len(self.grids) - 1, self.pos + step))

    def back(self):
        self.inputs.append(('back',))
        self.screen = 'grid'
        self.override = None


def stub_header(total):
    return lambda reader, frame: [f'{total}/{total + 1}', 'order', 'arrow']


def stub_recorder(run, slot, grid, detail, col, row, cy, layout, reader, fetch=False):
    # A checkpoint like inventory.record's: rows with a saved portrait crop.
    state = inv.load(run)
    crop = portraits_crop(run, grid, col, row, cy)
    state['rows'][str(slot)] = dict(slot=str(slot), status='pending', name='', crop=crop, grid=grid, detail=detail)
    inv.store(run, state)
    return state['rows'][str(slot)]


def portraits_crop(run, grid, col, row, cy):
    image = read_image(str(Path(run) / grid))
    crop = sb.portraits.portrait(image, col, row, cy)
    rel = f'crops/{abs(hash((grid, col, cy)))}.png'
    (Path(run) / 'crops').mkdir(exist_ok=True)
    cv2.imwrite(str(Path(run) / rel), crop)
    return rel


def scroll_world():
    grids = [read_image(str(SCROLL / f'{i:03}.png')) for i in range(6)]
    offsets, total = [0], 0
    for line in (SCROLL / 'scan.jsonl').read_text(encoding='utf-8').splitlines():
        v = json.loads(line)
        if 'votes' in v:
            total += round(np.median([d for d, s in v['votes'] if s > .8]) * 2.4)
            offsets.append(total)
    return grids, offsets[:6]


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run_dir = Path(temp.name) / 'scan'
        self.run_dir.mkdir()
        self.lines = []

    def scanner(self, device, **kw):
        kw.setdefault('recorder', stub_recorder)
        kw.setdefault('free_space', ENOUGH_DISK)
        kw.setdefault('header', stub_header(904))
        s = sb.Scanner(device, self.run_dir, None, sleep=lambda s: None, say=self.lines.append, **kw)
        return s


@need_archive
class Geometry(unittest.TestCase):
    def test_grid_is_detected_from_the_frame_on_old_and_new_captures(self):
        for path in (CARDS / '0001-grid.png', SCROLL / '000.png', SCROLL / '030.png', SCROLL / '054.png'):
            frame = read_image(str(path))
            self.assertTrue(sb.is_grid(frame), path.name)
            rows = sb.detect_grid(frame)
            usable = [r for r in rows if r['usable']]
            self.assertGreaterEqual(len(usable), 4, path.name)
            self.assertTrue(all(len(r['cells']) >= 4 for r in usable), path.name)
            for r in usable:
                for col, cx in r['cells'].items():
                    self.assertLessEqual(abs(cx - sb.CENTERS[col]), sb.GEO['col_tolerance'])

    def test_first_row_at_the_top_and_row_lattice(self):
        rows = sb.detect_grid(read_image(str(CARDS / '0001-grid.png')))
        self.assertEqual(rows[0]['top'], 466)
        self.assertEqual(rows[0]['cy'], 552)
        self.assertEqual([r['usable'] for r in rows[:7]], [True] * 6 + [False])

    def test_screens_are_told_apart(self):
        grid, detail = (read_image(str(CARDS / n)) for n in ('0001-grid.png', '0001-detail.png'))
        team = read_image(str(CARDS / 'team-screen.png'))
        self.assertTrue(sb.is_grid(grid) and not sb.is_detail(grid))
        self.assertTrue(sb.is_detail(detail) and not sb.is_grid(detail))
        self.assertFalse(sb.is_grid(team) or sb.is_detail(team))
        dimmed = (grid * .5).astype(np.uint8)
        self.assertFalse(sb.is_grid(dimmed))

    def test_scroll_shift_is_measured_on_saved_scroll_frames(self):
        grids, offsets = scroll_world()
        for i in range(1, 5):
            shift, votes = sb.measure_shift(grids[i - 1], grids[i], True)
            self.assertLessEqual(abs(shift - (offsets[i] - offsets[i - 1])), 3, (i, votes))
            back, _ = sb.measure_shift(grids[i], grids[i - 1], False)
            self.assertEqual(back, shift)
        with self.assertRaises(sb.ScanStop):
            sb.measure_shift(grids[0], grids[4], True)  # a jump of several screens has no overlap


@need_archive
class Scan(Base):
    def test_full_pass_over_a_short_list_with_the_real_record(self):
        ocr_cache.install()
        cache = self.run_dir.parent / 'wiki'
        cache.mkdir()

        def request_url(address):
            cells = ''.join(f'<td>{t}</td>' for t in TABLE.split())
            return {'parse': {'text': {'*': f'<table><tr>{cells}</tr></table>'}}}
        grid, detail = (read_image(str(CARDS / n)) for n in ('0001-grid.png', '0001-detail.png'))
        device = FakeDevice([grid], detail)
        reader = inv.screen.engine()

        def record(run, *a, fetch=False, **k):
            return inv.record(run, *a, cache=cache, fetch=True, **k)
        scanner = sb.Scanner(device, self.run_dir, reader, recorder=record, max_slots=7,
                             sleep=lambda s: None, say=self.lines.append, free_space=ENOUGH_DISK)
        with patch('glossary.request_url', request_url):
            result = scanner.scan()
        self.assertEqual(result['new'], 7)
        self.assertEqual(device.presses, [1, 2, 3, 4, 5, 6, 7])
        # Only long-press, back and the swipe to the top: no other input.
        kinds = [i[0] for i in device.inputs]
        self.assertEqual(kinds[0], 'swipe')
        self.assertEqual(kinds[1:], ['press', 'back'] * 7)
        rows = inv.load(self.run_dir)['rows']
        self.assertEqual(sorted(map(int, rows)), list(range(1, 8)))
        self.assertTrue(all(r['status'] == 'agreed' and r['name'] == '假面騎士Decade' for r in rows.values()))
        self.assertEqual(result['refused'], [])
        log = (self.run_dir / 'actions.log').read_text(encoding='utf-8')
        self.assertIn('long press slot 7', log)
        self.assertEqual(json.loads((self.run_dir / sb.STATE).read_text(encoding='utf-8'))['last_slot'], 7)

    def test_wrong_screen_after_the_press_stops_with_no_further_input(self):
        grids, offsets = scroll_world()
        team = png(read_image(str(CARDS / 'team-screen.png')))
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets, press_screen={3: team})
        scanner = self.scanner(device, max_slots=10)
        with self.assertRaisesRegex(sb.ScanStop, 'unexpected screen'):
            scanner.scan()
        self.assertEqual(device.inputs[-1][0], 'press')  # no BACK, nothing after the bad screen
        self.assertEqual(device.presses, [1, 2, 3])
        self.assertTrue(list(self.run_dir.glob('stop-*.png')))
        self.assertEqual(sorted(map(int, inv.load(self.run_dir)['rows'])), [1, 2])

    def test_a_dialog_or_other_screen_at_the_start_means_no_input(self):
        grids, offsets = scroll_world()
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets)
        device.override = png(read_image(str(CARDS / 'team-screen.png')))
        with self.assertRaisesRegex(sb.ScanStop, 'Not the ordinary backpack'):
            self.scanner(device).scan()
        self.assertEqual(device.inputs, [])


@need_archive
class Round2(Base):
    """Review round 1: no input unless the frame it is computed from just passed the gate."""

    def world(self):
        grids, offsets = scroll_world()
        return grids, offsets, read_image(str(CARDS / '0001-detail.png'))

    def test_a_slightly_dimmed_screen_fails_both_gates(self):
        grid, detail = (read_image(str(CARDS / n)) for n in ('0001-grid.png', '0001-detail.png'))
        for factor in (.97, .9, .5):
            self.assertFalse(sb.is_grid((grid * factor).astype(np.uint8)), factor)
            self.assertFalse(sb.is_detail((detail * factor).astype(np.uint8)), factor)
        self.assertTrue(sb.is_grid(grid) and sb.is_detail(detail))

    def test_h1_overlay_between_the_last_checked_capture_and_the_press_means_no_press(self):
        grids, offsets, detail = self.world()
        device = FakeDevice(grids, detail, offsets)
        real, count = device.screencap, [0]

        def shot():
            count[0] += 1
            data = real()
            if count[0] >= 4:  # (stays covered; a dialog that never goes away stops after the wait) start, to_top (new, again), then the capture the first press would use
                return png((grids[0] * .5).astype(np.uint8), 3)
            return data
        device.screencap = shot
        with self.assertRaisesRegex(sb.ScanStop, 'Unexpected screen'):
            self.scanner(device, max_slots=3).scan()
        self.assertEqual([i[0] for i in device.inputs], ['swipe'])  # only the verified swipe to the top

    def test_do_slot_refuses_an_unverified_frame(self):
        grids, offsets, detail = self.world()
        device = FakeDevice(grids, detail, offsets)
        scanner = self.scanner(device)
        dim = (grids[0] * .5).astype(np.uint8)
        with self.assertRaises(sb.ScanStop):
            scanner.do_slot(dim, png(dim), 1, 0, 116, 552, 0)
        self.assertEqual(device.inputs, [])

    def test_h2_overlay_after_the_no_movement_recapture_stops(self):
        grids, offsets, detail = self.world()
        device = FakeDevice(grids, detail, offsets)
        scanner = self.scanner(device)
        shots = [png(grids[0])]
        dim = png((grids[0] * .5).astype(np.uint8))
        device.screencap = lambda: shots.pop(0) if shots else dim
        device.swipe = lambda *a: device.inputs.append(('swipe',))
        with self.assertRaisesRegex(sb.ScanStop, 'Unexpected screen'):
            scanner.scroll(grids[0], 0)
        self.assertEqual(len(device.inputs), 1)

    def test_m1_resume_stops_before_any_press_when_the_count_changed(self):
        grids, offsets, detail = self.world()
        self.scanner(FakeDevice(grids, detail, offsets), max_slots=7).scan()
        second = FakeDevice(grids, detail, offsets)
        with self.assertRaisesRegex(sb.ScanStop, 'changed since the checkpoint'):
            self.scanner(second, header=stub_header(905), max_slots=3).scan()
        self.assertEqual(second.inputs, [])

    def test_m1_resume_verifies_saved_crops_before_trusting_slot_numbers(self):
        grids, offsets, detail = self.world()
        self.scanner(FakeDevice(grids, detail, offsets), max_slots=7).scan()
        changed = [g.copy() for g in grids]
        for g in changed:  # different cards now sit in slots 1-5 (first row); one slot alone no longer decides
            for cx in sb.CENTERS:
                g[552 - 58:552 + 58, cx - 58:cx + 58] = 255 - g[552 - 58:552 + 58, cx - 58:cx + 58]
        second = FakeDevice(changed, detail, offsets)
        with self.assertRaisesRegex(sb.ScanStop, 'Slot 1 does not show its saved portrait'):
            self.scanner(second, max_slots=3).scan()
        self.assertNotIn('press', [i[0] for i in second.inputs])

    def test_m2_rows_of_identical_cards_make_the_shift_ambiguous(self):
        base = read_image(str(CARDS / '0001-grid.png'))
        tile = base[466:675].copy()
        same = base.copy()
        for y in range(466, 1800, 209):
            h = min(209, 1800 - y)
            same[y:y + h] = tile[:h]
        with self.assertRaisesRegex(sb.ScanStop, 'ambiguous|supported'):
            sb.measure_shift(same, same, True)

    def test_m2_real_rows_still_give_one_shift_with_support(self):
        grids, offsets = scroll_world()
        shift, support = sb.measure_shift(grids[0], grids[1], True)
        self.assertLessEqual(abs(shift - offsets[1]), 3)
        self.assertGreaterEqual(support, 6)


class Console(unittest.TestCase):
    def run_py(self, code):
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONUTF8',)}
        env['PYTHONIOENCODING'] = 'cp1252:strict'
        return subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, env=env, cwd=Path(__file__).parent, timeout=120)

    def test_the_charmap_class_is_real_and_fixed(self):
        control = self.run_py("print('假面騎士Decade 暗')")
        self.assertNotEqual(control.returncode, 0)
        self.assertIn(b'charmap', control.stderr)
        fixed = self.run_py("import scan_backpack as sb; sb.utf8_console(); print('假面騎士Decade 暗'); "
                            "import sys; print('暗', file=sys.stderr)")
        self.assertEqual(fixed.returncode, 0, fixed.stderr)
        self.assertIn('假面騎士Decade'.encode('utf-8'), fixed.stdout)

    def test_logging_a_cjk_name_works_on_a_cp1252_console(self):
        code = ("import tempfile, shutil, pathlib, scan_backpack as sb; sb.utf8_console(); d = pathlib.Path(tempfile.mkdtemp());"
                "s = sb.Scanner(None, d, None); s.say('slot 1 agreed 2704 假面騎士Decade 暗');"
                "text = (d / 'scan.log').read_text(encoding='utf-8'); shutil.rmtree(d, True);"   # work order 106: the child removes its own folder
                "print(text)")
        run = self.run_py(code)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('假面騎士Decade'.encode('utf-8'), run.stdout)

    def test_help_shows_cjk_on_a_cp1252_pipe(self):
        run = self.run_py("import sys; sys.argv = ['scan_backpack.py', '--help']; import scan_backpack as sb; sb.main()")
        self.assertEqual(run.returncode, 0, run.stderr)
        text = run.stdout.decode('utf-8')
        for word in ('--max-slots', '--check', 'Exit codes', '召喚獸背包'):
            self.assertIn(word, text)


class Guards(unittest.TestCase):
    def test_every_input_is_a_known_kind_and_the_press_band_avoids_the_buttons(self):
        self.assertLess(sb.GEO['centre_y_max'], 1815)   # right-hand buttons start at y 1815
        self.assertEqual(sb.GEO['press_ms'], 900)
        text = Path(sb.__file__).read_text(encoding='utf-8')
        # The device methods are the only place that sends input: long-press, swipe, BACK, chat-room X tap.
        self.assertEqual(sorted(set(__import__('re').findall(r"'input', ([^)]+?)[,)]", text))), sorted({"'swipe'", "'keyevent'", "'tap'"}))
        # The tap exists only for the X of the chat room (work order 46c) and has one caller.
        self.assertEqual(len(__import__('re').findall(r'\.dev\.tap\(', text)), 1)


if __name__ == '__main__':
    unittest.main()
