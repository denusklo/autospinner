"""Work order 128 (issue #81): the full backpack scan records a second copy of a card with the same detail page by its slot. No phone, no network, no OCR.

Core tests (synthetic pictures, the real inventory.record; the readings of the page are injected): the copy gets a row of its own slot with its own evidence and
`copy_of`; an equal page with another portrait, changed evidence of the first copy and every other refusal text stay refusals; three copies; the exports and an update
scan against such a run count the copies; the inputs of the scan module are the same.
Replay tests (local archives, 2 tests, they skip without them): the full scan over saved frames of cards-20261209-1041-scanA with two copies (slots 14 and 17), with the
tap table compared by value against the scan that refuses; the four pairs that the live run cards-20261213-update refused (slots 131 to 138).
"""
import contextlib
import csv
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import inventory as inv
import scan_backpack as sb
import update_scan as us
import test_update_scan as tu
from test_scan_backpack import ARCH, ENOUGH_DISK, FakeDevice, png
from test_update_resume_117 import texture

ANCHOR = ['20/21', 'order', 'arrow']
CARD = dict(card_id='323', level='1', skill_level='1', attribute='w', race='x', rarity='3', cd='', hp='', attack='', recovery='', ocr_name='n', name_unreadable='')
IDENTITY = dict(name='name323', status='agreed', source='url', match_rule='exact', match_similarity=1.0, unchecked=[])
LIVE = ARCH / 'cards-20261213-update' if ARCH else None


class Readings:
    """Replaces the OCR of a page, the wiki lookup and the header; everything else of inventory.record is real."""

    def install(self, test, values=lambda image: CARD, identity=lambda v: IDENTITY, anchor=ANCHOR):
        for name, new in (('details', lambda reader, image, layout: dict(values(image))), ('identify', lambda v, cache, fetch: (dict(identity(v)), '')),
                          ('header', lambda reader, image: list(anchor))):
            patcher = patch.object(inv, name, new)
            patcher.start()
            test.addCleanup(patcher.stop)


def pair_grid(seed, columns, row=2, cy=994):
    """A grid picture whose cells in COLUMNS show the same portrait."""
    grid = texture(seed)
    half = sb.portraits.HALF
    source = sb.portraits.portrait(texture(77), 0, row, cy)
    for col in columns:
        x, y = sb.portraits.center(col, row, cy)
        grid[y - half:y + half, x - half:x + half] = source
    return grid


class Copy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.run = self.base / 'run'
        self.run.mkdir()
        Readings().install(self)
        self.lines = []
        self.page = png(texture(1), 1)

    def scanner(self, cls=sb.Scanner, **kw):
        return cls(None, self.run, None, free_space=ENOUGH_DISK, say=self.lines.append, **kw)

    def job(self, slot, columns=(0, 1, 2), page=None):
        """The two captures of SLOT (row 2 of the screen); COLUMNS show the same portrait."""
        (self.run / f's{slot:05d}-grid.png').write_bytes(png(pair_grid(100 + slot, columns), 1))
        (self.run / f's{slot:05d}-detail.png').write_bytes(self.page if page is None else page)
        return dict(slot=slot, grid=f's{slot:05d}-grid.png', detail=f's{slot:05d}-detail.png', col=(slot - 1) % 5, row=2, cy=994)

    def work(self, *jobs, scanner=None):
        scanner = scanner or self.scanner()
        scanner.start_worker()
        for job in jobs:
            scanner.jobs.put(job)
        scanner.finish_worker()
        return scanner

    def rows(self):
        return inv.load(self.run)['rows']

    def test_a_second_copy_is_recorded_by_its_slot_with_its_own_evidence(self):
        scanner = self.work(self.job(11), self.job(12))
        self.assertEqual((scanner.refused, scanner.refused_streak, scanner.worker_error, scanner.copies), ([], 0, None, {12: 11}))
        rows = self.rows()
        self.assertEqual(sorted(rows), ['11', '12'])
        first, second = rows['11'], rows['12']
        self.assertEqual((second['slot'], second['copy_of'], second['grid'], second['detail'], second['col']), ('12', '11', 's00012-grid.png', 's00012-detail.png', 1))
        self.assertEqual(first['detail_sha256'], second['detail_sha256'])
        self.assertNotEqual(first['grid_sha256'], second['grid_sha256'])
        self.assertNotIn('copy_of', first)
        self.assertEqual(set(second) - set(first), {'copy_of'})        # the same fields as a row of inventory.record
        self.assertTrue(inv.identified(second))
        inv.evidence(self.run, second)                                   # its files, hashes and crop agree
        # recording the slot again (a resume) finds the same row and changes nothing
        job = self.job(12)
        self.assertEqual(inv.record(self.run, 12, job['grid'], job['detail'], job['col'], job['row'], job['cy'], 'detail', None), second)

    def test_before_the_fix_it_was_a_refusal(self):
        with patch.object(sb.Scanner, 'refusal_handled', lambda self, slot, job, exc: False):
            scanner = self.work(self.job(11), self.job(12))
        self.assertEqual((scanner.refused, sorted(self.rows())), ([12], ['11']))

    def test_three_copies_all_point_to_the_first(self):
        scanner = self.work(self.job(11), self.job(12), self.job(13))
        self.assertEqual((scanner.refused, scanner.copies), ([], {12: 11, 13: 11}))
        self.assertEqual([self.rows()[s].get('copy_of') for s in ('11', '12', '13')], [None, '11', '11'])

    def test_an_equal_page_with_another_portrait_stays_refused(self):
        scanner = self.work(self.job(11), self.job(12, columns=()))
        self.assertEqual((scanner.refused, scanner.copies, sorted(self.rows())), ([12], {}, ['11']))
        self.assertTrue(any('portrait differs from slot 11' in line for line in self.lines), self.lines)

    def test_three_refusals_in_a_row_still_stop_the_scan(self):
        scanner = self.work(self.job(11), *(self.job(s, columns=()) for s in (12, 13, 14)))
        self.assertIn('three refused slots in a row', scanner.worker_error)

    def test_changed_evidence_of_the_first_copy_is_a_refusal(self):
        self.work(self.job(11))
        (self.run / 's00011-grid.png').write_bytes(png(texture(9), 1))
        scanner = self.work(self.job(12))
        self.assertEqual((scanner.refused, sorted(self.rows())), ([12], ['11']))

    def test_another_refusal_text_and_a_missing_picture_are_never_a_copy(self):
        self.work(self.job(11))
        scanner, job = self.scanner(), self.job(12)
        for text in ('Slot already has different evidence. Do not replace it.', 'This grid cell already has a slot.', 'Backpack count, slot or sort order changed. Start a new snapshot.'):
            self.assertFalse(scanner.refusal_handled(12, job, ValueError(text)), text)
        (self.run / job['grid']).unlink()
        self.assertFalse(scanner.refusal_handled(12, job, ValueError('This detail capture already belongs to another slot.')))
        self.assertEqual(sorted(self.rows()), ['11'])

    def test_the_refusal_text_is_the_text_of_the_record_and_of_the_update_scan(self):
        self.assertEqual(sb.COPY_REFUSAL, us.DUPLICATE_REFUSAL)
        self.work(self.job(11))
        job = self.job(12)
        with self.assertRaisesRegex(ValueError, sb.COPY_REFUSAL):
            inv.record(self.run, 12, job['grid'], job['detail'], 1, 2, 994, 'detail', None)

    def test_the_export_has_both_copies(self):
        self.work(self.job(11), self.job(12))
        inv.export(self.run, self.base / 'out', queue=self.base / 'queue')
        with (self.base / 'out/inventory.csv').open(encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(r['slot'], r['card_id'], r['status'], r['detail']) for r in rows],
                         [('11', '323', 'agreed', 's00011-detail.png'), ('12', '323', 'agreed', 's00012-detail.png')])

    def test_an_update_scan_against_this_run_counts_two_cards(self):
        self.work(self.job(11), self.job(12))
        index = us.OldIndex(self.run)                                   # no unresolved row, both crops readable
        walk = {1: dict(kind='matched', old_slot=11), 2: dict(kind='matched', old_slot=11)}
        plan = us.plan_update(index.rows, walk, {}, 2)
        self.assertEqual((len(plan['kept']), plan['copies'], plan['removed'], plan['problems']), (2, [], [], []))   # before: one `copy` row that was not new

    def test_the_new_code_sends_no_input(self):
        for name in ('refusal_handled', 'record_copy'):
            used = set(getattr(sb.Scanner, name).__code__.co_names)
            self.assertFalse(used & {'dev', 'longpress', 'swipe', 'tap', 'back', 'grab', 'screencap', 'unlink', 'remove', 'replace'}, name)


def painted(*anchors):
    """A flat screen with the saved screen ANCHORS at their places: the real gates of the scan know it."""
    out = np.full(sb.FULL, 60, np.uint8)
    for name in anchors:
        image, place = sb._anchor(name)
        out[place['y']:place['y'] + place['h'], place['x']:place['x'] + place['w']] = image
    return out


class WorkerError(unittest.TestCase):
    """Issue #111: an error in the record of a copy (the OCR, no memory) ended the worker thread without a word: the scan pressed on, recorded nothing more and could end with DONE and exit 0.
    The real command, scan loop, gates, worker and record over a made-up backpack of four copies of one card (slots 2, 3 and 4 have the page of slot 1). The device is the fake one."""

    CARDS = 4

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = Path(temp.name) / 'run'
        self.page, self.grid = painted('detail_hp', 'detail_atk', 'detail_tabs'), painted('grid_title', 'grid_buttons')
        top, half = sb.GEO['top_edge'], sb.portraits.HALF                # the list: one row of cards
        for name, x, y in [('edge_top', 70, top), *(('edge_left', sb.CENTERS[c] - sb.GEO['centre_dx'], top + 25) for c in range(self.CARDS))]:
            image, _ = sb._anchor(name)
            self.grid[y:y + image.shape[0], x:x + image.shape[1]] = image
        for c in range(self.CARDS):
            x, y = sb.portraits.center(c, 0, sb.FIRST_Y)
            self.grid[y - half:y + half, x - half:x + half] = texture(77)[:2 * half, :2 * half]

    def scan(self, broken=None):
        """(exit code, what the command said, slots that were pressed) of `scan_backpack.py RUN`. The reading of page number BROKEN of this call raises RuntimeError."""
        pages, scanners = [], []

        def details(image):
            pages.append(1)
            if len(pages) == broken:
                raise RuntimeError('the OCR has no memory')
            return CARD
        anchor = [f'{self.CARDS}/5', 'order', 'arrow']
        Readings().install(self, values=details, anchor=anchor)
        device = FakeDevice([self.grid], self.page)
        device.variant = lambda: png(self.page, 1)                       # every card shows the same page, byte for byte
        back = device.back

        def back_and_wait():
            """The worker is as fast as the phone here: after each BACK it has handled the slot, or it has ended."""
            back()
            scanner = scanners[0]
            for _ in range(6000):
                if device.presses[-1] in scanner.results or not scanner.worker.is_alive():
                    return
                time.sleep(.01)
            self.fail('the worker did not handle the slot in a minute')
        device.back = back_and_wait
        real = sb.Scanner

        def make(*args, **kw):
            scanners.append(real(*args, header=lambda reader, frame: list(anchor), sleep=lambda s: None, free_space=ENOUGH_DISK, **kw))
            return scanners[0]
        said = io.StringIO()
        with patch.object(sb, 'Scanner', make), patch.object(sb, 'Device', lambda **kw: device), patch.object(inv.screen, 'engine', lambda: None), \
                contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = sb.main([str(self.run)])
        return code, said.getvalue(), device.presses

    def rows(self):
        return sorted(map(int, inv.load(self.run)['rows']))

    def test_the_backpack_of_this_test_is_scanned_to_the_end(self):
        code, said, pressed = self.scan()
        self.assertEqual((code, pressed, self.rows()), (0, [1, 2, 3, 4], [1, 2, 3, 4]), said)
        self.assertIn('DONE (all slots handled): 4 new slots', said)
        self.assertIn('copies with the same detail page 3', said)

    def test_an_error_in_the_record_of_a_copy_stops_the_scan_with_its_text(self):
        code, said, pressed = self.scan(broken=2)                        # page 1: the record of slot 1; page 2: the record of slot 2 as a copy
        self.assertEqual((code, pressed, self.rows()), (2, [1, 2], [1]), said)   # no press after the error
        self.assertIn('STOPPED: Recording failed: RuntimeError: the OCR has no memory', said)
        self.assertNotIn('DONE', said)
        code, said, pressed = self.scan()                                # the same command again: the slots without a record are opened again
        self.assertEqual((code, pressed, self.rows()), (0, [2, 3, 4], [1, 2, 3, 4]), said)

    def test_the_error_at_the_last_slot_is_no_done_either(self):
        code, said, pressed = self.scan(broken=4)                        # the loop never looks again after the last press
        self.assertEqual((code, pressed, self.rows()), (2, [1, 2, 3, 4], [1, 2, 3]), said)
        self.assertIn('STOPPED: Recording failed: RuntimeError: the OCR has no memory', said)
        self.assertNotIn('DONE', said)

    def test_three_refused_slots_at_the_end_stop_the_scan_too(self):
        half = sb.portraits.HALF
        for c in range(1, self.CARDS):                                   # the page of slot 1 under other portraits: three refusals, the third one at the last slot
            x, y = sb.portraits.center(c, 0, sb.FIRST_Y)
            self.grid[y - half:y + half, x - half:x + half] = texture(80 + c)[:2 * half, :2 * half]
        code, said, pressed = self.scan()
        self.assertEqual((code, pressed, self.rows()), (2, [1, 2, 3, 4], [1]), said)
        self.assertIn('STOPPED: Recording failed: three refused slots in a row (last 4)', said)

    def test_the_worker_of_both_scans_names_an_error_in_its_decision_about_a_refusal(self):
        self.run.mkdir()

        def refuse(*args, **kw):
            raise ValueError(sb.COPY_REFUSAL)

        def broken(*args):
            raise MemoryError('no memory for the picture')
        for scanner in (sb.Scanner(None, self.run, None, recorder=refuse, say=lambda t: None), us.UpdateScanner(None, self.run, None, None, recorder=refuse, say=lambda t: None)):
            with self.subTest(type(scanner).__name__), patch.object(type(scanner), 'refusal_handled', broken):
                scanner.start_worker()
                scanner.jobs.put(dict(slot=2, grid='g', detail='d', col=1, row=0, cy=552))
                scanner.finish_worker()
                self.assertEqual(scanner.worker_error, 'MemoryError: no memory for the picture')
                with self.assertRaisesRegex(sb.ScanStop, 'Recording failed: MemoryError'):
                    scanner.check_worker()


@unittest.skipUnless(tu.SCAN_A and (tu.SCAN_A / 'progress.json').is_file(), 'local archive cards-20261209-1041-scanA not present')
class FullScanReplay(unittest.TestCase):
    """The real scan loop over the first saved scroll positions of scanA. Slots 14 and 17 are two copies of one card and show the same page here."""

    def scan(self, folder, handled=True):
        grids, offsets, _ = tu.world()
        detail = cv2.imread(str(tu.SCAN_A / 's00001-detail.png'))
        device = FakeDevice(grids, detail, offsets)
        device.variant = lambda: png(detail, 100 + (14 if device.presses[-1] == 17 else device.presses[-1]))   # one page per slot, 17 = 14
        folder.mkdir()
        scanner = sb.Scanner(device, folder, None, header=lambda reader, frame: list(tu.ANCHOR), sleep=lambda s: None, say=lambda t: None,
                             free_space=ENOUGH_DISK, max_slots=17)
        if handled:
            return scanner, scanner.scan(), device
        with patch.object(sb.Scanner, 'refusal_handled', lambda self, slot, job, exc: False):
            return scanner, scanner.scan(), device

    def test_the_copy_is_recorded_and_the_tap_table_is_the_same(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        Readings().install(self, anchor=tu.ANCHOR)
        patcher = patch.object(cv2, 'imread', tu.cached_imread(cv2.imread))
        patcher.start()
        self.addCleanup(patcher.stop)
        _, before, old = self.scan(Path(temp.name) / 'before', handled=False)
        scanner, after, new = self.scan(Path(temp.name) / 'after')
        self.assertEqual((before['refused'], before['recorded']), ([17], 16))
        self.assertEqual((after['refused'], after['recorded']), ([], 17))
        self.assertEqual(scanner.copies, {17: 14})
        rows = inv.load(Path(temp.name) / 'after')['rows']
        self.assertEqual(sorted(map(int, rows)), list(range(1, 18)))
        self.assertEqual([s for s, r in rows.items() if r.get('copy_of')], ['17'])
        self.assertEqual(new.inputs, old.inputs)                         # every press, swipe and BACK, by value and in order
        self.assertEqual(new.presses, list(range(1, 18)))


@unittest.skipUnless(LIVE and (LIVE / 's00138-detail.png').is_file(), 'local archive cards-20261213-update not present')
class LivePairs(unittest.TestCase):
    """The four pairs that the live run of 2026-12-13 refused: the saved captures, the press positions of its actions.log."""

    def test_the_four_refused_slots_are_recorded_as_copies(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        run = Path(temp.name)
        saved = json.loads((LIVE / 'progress.json').read_text(encoding='utf-8'))
        by_page = {}
        Readings().install(self, values=lambda image: by_page[inv.digest(image.tobytes())], identity=lambda v: IDENTITY, anchor=saved['anchor'])
        presses = {int(s): (int(x), int(y)) for x, y, s in
                   re.findall(r'input swipe (\d+) (\d+) \d+ \d+ \d+ \(long press slot (\d+)\)', (LIVE / 'actions.log').read_text(encoding='utf-8'))}
        lines = []
        scanner = sb.Scanner(None, run, None, free_space=ENOUGH_DISK, say=lines.append)
        scanner.start_worker()
        for slot in range(131, 139):
            for kind in ('grid', 'detail'):
                shutil.copy(LIVE / f's{slot:05d}-{kind}.png', run)
            if str(slot) in saved['rows']:
                row = saved['rows'][str(slot)]
                by_page[inv.digest(inv.screen.read_frame(run / row['detail']).tobytes())] = {k: row.get(k, '') for k in CARD}
            cy = presses[slot][1]
            scanner.jobs.put(dict(slot=slot, grid=f's{slot:05d}-grid.png', detail=f's{slot:05d}-detail.png', col=(slot - 1) % 5,
                                  row=round((cy - sb.FIRST_Y) / sb.GEO['row_pitch']), cy=cy))
        scanner.finish_worker()
        self.assertEqual(scanner.refused, [], lines)
        self.assertEqual(scanner.copies, {132: 131, 134: 133, 136: 135, 138: 137})
        rows = inv.load(run)['rows']
        for copy, first in scanner.copies.items():
            self.assertEqual(rows[str(copy)]['card_id'], saved['rows'][str(first)]['card_id'])


if __name__ == '__main__':
    unittest.main()
