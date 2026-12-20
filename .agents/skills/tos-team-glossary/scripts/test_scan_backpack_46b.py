"""Work order 46b: fixes from the first live scan trial (2026-12-09). No phone, no network.

Fixtures: the live trial run (two stop frames, saved crops, checkpoint) read from the main folder."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scan_backpack as sb
import inventory as inv
from test_scan_backpack import ENOUGH_DISK, Base, CARDS, FakeDevice, need_archive, png, read_image, scroll_world, stub_header, stub_recorder

TRIAL = next((p for p in (inv.ROOT / 'phone/screenshots/cards-20261209-0953-scan',
                          Path(r'C:\Projects\autospinner\phone\screenshots\cards-20261209-0953-scan'))
              if (p / 'stop-20261209-095451.png').is_file()), None)
need_trial = unittest.skipUnless(TRIAL, 'live trial fixtures not present')


def trial_scanner(say=None):
    scanner = sb.Scanner(None, TRIAL, None, sleep=lambda s: None, say=say or (lambda t: None))
    scanner.total = 908
    scanner.recorded = {int(k): v for k, v in json.loads((TRIAL / 'progress.json').read_text(encoding='utf-8'))['rows'].items()}
    return scanner


@need_trial
class Continuity(unittest.TestCase):
    """Point 1: animated overlays (and a 2 px resting offset) must not look like a scroll error."""

    def setUp(self):
        self.stop = read_image(str(TRIAL / 'stop-20261209-095451.png'))
        self.scanner = trial_scanner()
        self.rows = detect = sb.detect_grid(self.stop)
        self.assertTrue(detect[0]['usable'])

    def test_the_old_check_failed_on_the_unchanged_grid_and_the_new_one_passes(self):
        row = self.rows[0]
        for slot in range(1, 6):
            crop = self.scanner.crop_of(slot)
            now = sb.portraits.portrait(self.stop, slot - 1, 0, row['cy'])
            old = float(np.abs(now.astype(np.int16) - crop.astype(np.int16)).mean()) < 6  # the old limit
            self.assertFalse(old, slot)
            self.assertTrue(sb.crop_matches(self.stop, slot - 1, row['cy'], crop), slot)

    def test_resume_check_passes_on_the_live_stop_frame(self):
        rows = self.scanner.rows_of(self.stop, 0)
        self.assertEqual(self.scanner.verify_overlap(self.stop, rows), 5)

    def test_a_really_different_card_fails_for_every_cell_pair(self):
        row = self.rows[0]
        for slot in range(1, 6):
            crop = self.scanner.crop_of(slot)
            for col in range(5):
                if col != slot - 1:
                    self.assertFalse(sb.crop_matches(self.stop, col, row['cy'], crop), (slot, col))

    def test_several_different_cards_stop_the_run(self):
        frame = self.stop.copy()
        for cx in sb.CENTERS[:3]:
            frame[496:612, cx - 58:cx + 58] = 255 - frame[496:612, cx - 58:cx + 58]
        scanner = trial_scanner()
        with self.assertRaisesRegex(sb.ScanStop, 'does not show its saved portrait'):
            scanner.verify_overlap(frame, scanner.rows_of(frame, 0))

    def test_one_odd_slot_among_agreeing_ones_does_not_decide_alone(self):
        frame = self.stop.copy()
        frame[496:612, sb.CENTERS[1] - 58:sb.CENTERS[1] + 58] = 255 - frame[496:612, sb.CENTERS[1] - 58:sb.CENTERS[1] + 58]
        scanner = trial_scanner()
        self.assertEqual(scanner.verify_overlap(frame, scanner.rows_of(frame, 0)), 4)

    def test_a_single_visible_recorded_slot_must_match_itself(self):
        frame = self.stop.copy()
        scanner = trial_scanner()
        scanner.recorded = {1: scanner.recorded[1]}
        self.assertEqual(scanner.verify_overlap(frame, scanner.rows_of(frame, 0)), 1)
        frame[496:612, sb.CENTERS[0] - 58:sb.CENTERS[0] + 58] = 255 - frame[496:612, sb.CENTERS[0] - 58:sb.CENTERS[0] + 58]
        scanner.last_frame = None
        with self.assertRaisesRegex(sb.ScanStop, 'Slot 1 does not show'):
            scanner.verify_overlap(frame, scanner.rows_of(frame, 0))

    def test_matching_slots_must_agree_on_one_list_offset(self):
        frame = self.stop.copy()
        # Cells 0-2 shifted 6 px down, cells 3-4 left in place: the offsets disagree.
        for cx in sb.CENTERS[:3]:
            frame[500:620, cx - 58:cx + 58] = self.stop[494:614, cx - 58:cx + 58]
        scanner = trial_scanner()
        with self.assertRaisesRegex(sb.ScanStop, 'different list offsets|does not show'):
            scanner.verify_overlap(frame, scanner.rows_of(frame, 0))


class ScreenSource:
    """A device that replays a list of frames (the last one repeats) and records every input."""

    def __init__(self, frames):
        self.frames, self.n, self.inputs, self.serial = frames, 0, [], 'fake'

    def start_checks(self):
        pass

    def ready(self):
        pass

    def screencap(self):
        frame = self.frames[min(self.n, len(self.frames) - 1)]
        self.n += 1
        return png(frame)

    def longpress(self, *a):
        self.inputs.append(('press',) + a)

    def swipe(self, *a):
        self.inputs.append(('swipe',) + a)

    def back(self):
        self.inputs.append(('back',))


@need_archive
class Dialog(Base):
    """Point 2: a bounded wait without input when a dialog covers the grid."""

    def setUp(self):
        super().setUp()
        self.grid = read_image(str(CARDS / '0001-grid.png'))
        self.dialog = (self.grid * .5).astype(np.uint8)  # dimmed: a dialog overlay fails the gate
        self.sleeps = []

    def scanner_for(self, device):
        s = sb.Scanner(device, self.run_dir, None, sleep=self.sleeps.append, say=self.lines.append, free_space=ENOUGH_DISK)
        return s

    def test_the_wait_goes_on_when_the_grid_returns_and_sends_no_input(self):
        device = ScreenSource([self.dialog] * 4 + [self.grid])
        s = self.scanner_for(device)
        frame, _ = s.settle_grid(*s.grab(), 'test')
        self.assertTrue(sb.is_grid(frame))
        self.assertEqual(device.inputs, [])
        self.assertEqual(self.sleeps, [2, 2, 2, 2])
        self.assertTrue(any('going on' in t for t in self.lines))

    def test_the_wait_stops_after_60_seconds_with_no_input(self):
        device = ScreenSource([self.dialog])
        s = self.scanner_for(device)
        with self.assertRaisesRegex(sb.ScanStop, 'waited 60 s'):
            s.settle_grid(*s.grab(), 'test')
        self.assertEqual(device.inputs, [])
        self.assertEqual((len(self.sleeps), sum(self.sleeps)), (30, 60))
        self.assertTrue(list(self.run_dir.glob('stop-*.png')))

    def test_a_dialog_after_the_long_press_is_waited_out_and_the_detail_is_used(self):
        grids, offsets = scroll_world()
        detail = read_image(str(CARDS / '0001-detail.png'))
        device = FakeDevice(grids, detail, offsets)
        real = device.screencap
        calls = {'n': 0}
        dimmed = png((detail * .5).astype(np.uint8))

        def screencap():
            if device.screen == 'detail' and calls['n'] < 3:
                calls['n'] += 1
                return dimmed
            return real()
        device.screencap = screencap
        s = self.scanner(device, max_slots=1)
        result = s.scan()
        self.assertEqual(result['new'], 1)
        self.assertEqual([i[0] for i in device.inputs], ['swipe', 'press', 'back'])  # the wait added no input
        self.assertTrue(any('waiting up to 60 s without any input' in t for t in self.lines))

    def test_a_start_dialog_that_stays_still_means_no_input(self):
        device = ScreenSource([self.dialog])
        with self.assertRaisesRegex(sb.ScanStop, 'Not the ordinary backpack'):
            self.scanner(device).scan()
        self.assertEqual(device.inputs, [])


@need_archive
class EarlyStop(Base):
    """Point 4: seconds per card also when a run stops early."""

    def test_stop_after_some_cards_prints_the_measured_seconds_per_card(self):
        grids, offsets = scroll_world()
        team = png(read_image(str(CARDS / 'team-screen.png')))
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets, press_screen={3: team})
        ticks = iter(range(0, 100000, 5))
        s = self.scanner(device, max_slots=10, clock=lambda: next(ticks))
        with self.assertRaises(sb.ScanStop):
            s.scan()
        line = next(t for t in self.lines if 'STOPPED EARLY' in t)
        self.assertRegex(line, r'2 new slots in \d+ s = [\d.]+ s per card')
        state = json.loads((self.run_dir / sb.STATE).read_text(encoding='utf-8'))
        self.assertEqual(state['stopped_after_slots'], 2)
        self.assertIsNotNone(state['seconds_per_card'])

    def test_stop_before_any_card_says_so(self):
        device = ScreenSource([np.zeros((2340, 1080, 3), np.uint8)])
        s = self.scanner(device)
        with self.assertRaises(sb.ScanStop):
            s.scan()
        self.assertTrue(any('STOPPED EARLY: 0 new slots' in t and 'no seconds per card' in t for t in self.lines))


@need_archive
class DiskSpace(Base):
    """Work order 106 (issue #74): the 6 GB rule is tested with an injected free-space reading, never with the free space of the real disk."""

    def start_with(self, free, **kw):
        grids, offsets = scroll_world()
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets)
        return self.scanner(device, free_space=free, **kw), device

    def test_low_space_refuses_with_the_message_and_sends_no_input(self):
        asked = []
        s, device = self.start_with(lambda path: asked.append(path) or 1024 * 2 ** 20)
        with self.assertRaises(sb.ScanStop) as caught:
            s.start()
        self.assertEqual(str(caught.exception), 'Only 1024 MB free; a full scan keeps about 3.5 GB of frames.')
        self.assertEqual(asked, [self.run_dir], 'the disk of the run folder is asked')
        self.assertEqual(device.inputs, [])

    def test_the_limit_is_6_gb_exactly(self):
        s, _ = self.start_with(lambda path: 6 * 2 ** 30 - 1)
        with self.assertRaisesRegex(sb.ScanStop, r'^Only 6143 MB free; a full scan keeps about 3\.5 GB of frames\.$'):
            s.start()
        s, _ = self.start_with(lambda path: 6 * 2 ** 30)
        frame, anchor = s.start()
        self.assertEqual(anchor[0].split('/')[0], '904')

    def test_with_plenty_of_space_the_scan_starts_whatever_the_real_disk_says(self):
        full_disk = shutil._ntuple_diskusage(2 ** 40, 2 ** 40 - 2 ** 20, 2 ** 20)   # the real disk reported as nearly full (1 MB free)
        with patch.object(sb.shutil, 'disk_usage', return_value=full_disk):
            s, _ = self.start_with(ENOUGH_DISK)
            frame, anchor = s.start()
        self.assertEqual(anchor[0].split('/')[0], '904')

    def test_the_live_default_is_the_real_reading(self):
        full_disk = shutil._ntuple_diskusage(2 ** 40, 2 ** 40 - 2 ** 20, 2 ** 20)
        grids, offsets = scroll_world()
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets)
        s = sb.Scanner(device, self.run_dir, None, sleep=lambda x: None, say=self.lines.append, recorder=stub_recorder, header=stub_header(904))
        self.assertIs(s.free_space, sb.real_free_space)
        with patch.object(sb.shutil, 'disk_usage', return_value=full_disk) as usage:
            with self.assertRaisesRegex(sb.ScanStop, 'Only 1 MB free'):
                s.start()
        usage.assert_called_once_with(self.run_dir)
        self.assertEqual(sb.real_free_space(self.run_dir), shutil.disk_usage(self.run_dir).free)


@need_trial
class Orb(unittest.TestCase):
    """Point 3: the shimmering attribute orb has no fixed pixels; its colour is read instead."""

    def test_trial_details_give_their_attribute(self):
        got = [inv.detail_icons(read_image(str(TRIAL / f's0000{i}-detail.png')))[0] for i in range(1, 6)]
        self.assertEqual(got, ['\u6697', '\u6c34', '\u6728', '\u6728', '\u5149'])
        self.assertEqual(inv.orb_attribute(read_image(str(TRIAL / 's00001-detail.png'))), '\u6697')

    def test_a_grid_or_dark_screen_gives_no_attribute(self):
        self.assertEqual(inv.orb_attribute(read_image(str(TRIAL / 's00001-grid.png'))), '')
        self.assertEqual(inv.orb_attribute(np.zeros((2340, 1080, 3), np.uint8)), '')


@need_trial
class Resolve(unittest.TestCase):
    """Point 3: resolve every pending slot afterwards, no phone."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = Path(temp.name) / 'scan'
        self.run.mkdir()
        shutil.copytree(TRIAL / 'crops', self.run / 'crops')
        for item in ('progress.json', *[f's0000{i}-{k}.png' for i in range(1, 6) for k in ('grid', 'detail')]):
            shutil.copy(TRIAL / item, self.run / item)

    def wiki(self, cards):
        calls = []

        def lookup(number, cache, fetch):
            calls.append((number, fetch))
            return cards.get(str(number))
        return lookup, calls

    def test_resolve_reads_the_orb_and_resolves_from_the_cache_in_one_go(self):
        card = dict(name='\u5047\u9762\u9a0eDecade', rarity='6', attribute='\u6697', race='\u4eba\u985e', url='https://wiki.example/2704')
        lookup, calls = self.wiki({'2704': card})
        with patch.object(inv, 'wiki_for_number', lookup):
            result = inv.resolve(self.run, fetch=False)
        self.assertEqual(result['resolved'], 1)
        self.assertEqual(sorted(d['slot'] for d in result['still_pending']), ['2', '3', '4', '5'])
        self.assertTrue(all('No cached wiki entry' in d['reason'] for d in result['still_pending']))
        row = inv.load(self.run)['rows']['1']
        self.assertEqual((row['status'], row['attribute']), ('agreed', '\u6697'))
        self.assertEqual(len(calls), 5)
        self.assertFalse(any(fetch for _, fetch in calls))

    def test_resolve_passes_the_fetch_flag_and_touches_no_review_queue(self):
        lookup, calls = self.wiki({})
        with patch.object(inv, 'wiki_for_number', lookup):
            result = inv.resolve(self.run, fetch=True)
        self.assertTrue(calls and all(fetch for _, fetch in calls))
        self.assertTrue(result['fetch'])
        self.assertFalse(any('review_id' in r for r in inv.load(self.run)['rows'].values()))

    def test_resolve_is_a_cli_command(self):
        import subprocess
        import sys
        out = subprocess.run([sys.executable, str(Path(inv.__file__)), 'resolve', '--help'],
                             capture_output=True, encoding='utf-8')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('--fetch', out.stdout)


class FuzzyName(unittest.TestCase):
    """Addendum: the card number is the identity; the name is a fuzzy cross-check."""

    def test_rules_and_similarity(self):
        from card_identity import name_match
        wiki = '\u5047\u9762\u9a0e\u58ebDecade'
        self.assertEqual(name_match(wiki, wiki), ('exact', 1.0))
        self.assertEqual(name_match('\u5047\u9762\u9a91\u58ebDecade', wiki)[0], 'exact')  # simplified
        self.assertEqual(name_match('\uff24ecade \u5047\u9762\u2027\u9a0e\u58eb'.replace('\uff24ecade \u5047', '\u5047'), wiki)[0], 'fuzzy name')
        self.assertEqual(name_match('\u5047\u9762\u58ebDecade', wiki)[0], 'fuzzy name')  # missing character
        self.assertEqual(name_match('\u5047\u9762\u9a0e\u58ebDecaxe', wiki)[0], 'fuzzy name')  # wrong character
        self.assertEqual(name_match('Decade', wiki)[0], 'fuzzy name')  # subsequence, half of the characters
        self.assertEqual(name_match('', wiki), ('number only', 0.0))
        self.assertEqual(name_match('unknown', wiki), ('number only', 0.0))
        self.assertIsNone(name_match('\u4e0d\u76f8\u5e72', wiki))
        self.assertGreaterEqual(name_match('\u5047\u9762\u58ebDecade', wiki)[1], .5)

    def test_unread_attribute_never_blocks_but_a_contradiction_does(self):
        card = dict(name='\u5047\u9762\u9a0eDecade', rarity='6', attribute='\u6697', race='\u4eba\u985e', url='u')
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card):
            base = dict(card_id='2704', ocr_name='\u5047\u9762\u9a0eDecade', attribute='', race='', rarity='')
            accepted, reason = inv.identify(base, None, False)
            self.assertEqual((reason, accepted['match_rule'], accepted['unchecked']), ('', 'exact', ['attribute', 'race', 'rarity']))
            self.assertIn('Contradiction on attribute', inv.identify(dict(base, attribute='\u706b'), None, False)[1])
            self.assertEqual(inv.identify(dict(base, card_id=''), None, False)[1], 'Unreadable card number.')
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: None):
            self.assertIn('No cached wiki entry', inv.identify(base, None, False)[1])


if __name__ == '__main__':
    unittest.main()
