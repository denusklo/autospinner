"""Work order 117 (issue #34): the backpack scan resumes after stale captures, and a copy is not a refusal. No phone, no network.

Core tests (no recordings, synthetic pictures only):
  - a capture of an earlier run that no checkpoint row owns is moved aside (kept, never deleted) when its slot is opened again;
    any other existing file still stops the run (work order 62);
  - the update walk decides a refused slot as a COPY only when its detail page is byte-equal to one recorded slot AND its portrait
    matches that slot's saved portrait; one without the other stays refused;
  - plan_update and the export carry the copy as a `copy` row (status copy, not identified);
  - a card frame that scores just under the detection limit is found when it is the one missing cell of a full row (slot 508 of the live run);
    a cell that stays hidden is named at the end of the list, and its frame is kept.
Replay tests (the local archive cards-20261209-1041-scanA; they skip without it): the real walk, stopped after a refused slot, resumes
on the same RUN_NEW and finishes; the real missed cells are recovered. 4 tests skip without the archive.
"""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import inventory as inv
import scan_backpack as sb
import update_scan as us
import test_update_scan as tu
from test_scan_backpack import ENOUGH_DISK, FakeDevice, png


def texture(seed, shape=(2340, 1080, 3)):
    """Blocks of 24 px with random colours: two seeds differ after the blur of the portrait compare (plain noise would blur to grey)."""
    small = np.random.RandomState(seed).randint(0, 255, (shape[0] // 24 + 1, shape[1] // 24 + 1, 3)).astype(np.uint8)
    return np.kron(small, np.ones((24, 24, 1), np.uint8))[:shape[0], :shape[1]]


def make_run(path, rows=None):
    path = Path(path)
    (path / 'crops').mkdir(parents=True, exist_ok=True)
    inv.store(path, dict(snapshot='new', scan_id='b' * 32, rows=rows or {}, anchor=['20/21', 'order', 'arrow']))
    return path


class Stale(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = make_run(Path(temp.name) / 'new', {'23': dict(slot='23', grid='s00023-grid.png', detail='s00023-detail.png')})
        self.lines, self.actions = [], []
        self.scanner = sb.Scanner(None, self.run, None, sleep=lambda s: None, say=self.lines.append, free_space=ENOUGH_DISK)
        self.scanner.action = lambda before, after, what: self.actions.append(what)

    def put(self, name, data=b'x'):
        (self.run / name).write_bytes(data)

    def test_captures_without_a_row_are_found_and_the_owned_ones_are_not(self):
        for name in ('s00023-grid.png', 's00023-detail.png', 's00132-grid.png', 's00132-detail.png', 's00134-grid.png', 'scan.log', 'stop-1.png'):
            self.put(name)
        rows = {23: dict(grid='s00023-grid.png', detail='s00023-detail.png')}
        self.assertEqual(self.scanner.find_stale(rows), {132: ['s00132-detail.png', 's00132-grid.png'], 134: ['s00134-grid.png']})

    def test_before_the_fix_the_second_capture_of_a_slot_stopped_the_run(self):
        self.put('s00132-grid.png', b'old grid')
        with self.assertRaisesRegex(sb.ScanStop, 'File already exists'):
            self.scanner.write_new('s00132-grid.png', b'new grid')     # what do_slot did on a resume
        self.assertEqual((self.run / 's00132-grid.png').read_bytes(), b'old grid')

    def test_a_stale_slot_is_moved_aside_then_written_again_and_nothing_is_deleted(self):
        self.put('s00132-grid.png', b'old grid')
        self.put('s00132-detail.png', b'old detail')
        self.put('s00134-grid.png', b'other slot')
        self.scanner.stale = self.scanner.find_stale({})
        self.scanner.retire_stale(132)
        self.scanner.write_new('s00132-grid.png', b'new grid')
        self.assertEqual((self.run / 's00132-grid.png').read_bytes(), b'new grid')
        kept = sorted((self.run / sb.STALE_DIR).rglob('*.png'))
        self.assertEqual([p.name for p in kept], ['s00132-detail.png', 's00132-grid.png'])
        self.assertEqual({p.name: p.read_bytes() for p in kept}, {'s00132-detail.png': b'old detail', 's00132-grid.png': b'old grid'})
        self.assertEqual((self.run / 's00134-grid.png').read_bytes(), b'other slot')     # another slot: untouched
        self.assertEqual(sorted(self.scanner.stale), [134])
        self.assertTrue(any('moved' in a for a in self.actions) and any('kept' in line for line in self.lines))
        self.scanner.retire_stale(134)       # a second slot goes to the SAME folder of this run
        self.assertEqual(len(list((self.run / sb.STALE_DIR).iterdir())), 1)

    def test_a_file_that_the_start_did_not_list_still_stops_the_run(self):
        self.scanner.stale = {}
        self.put('s00132-grid.png', b'appeared during the run')
        self.scanner.retire_stale(132)              # nothing listed: nothing moves
        with self.assertRaisesRegex(sb.ScanStop, 'File already exists'):
            self.scanner.write_new('s00132-grid.png', b'new')
        self.assertEqual((self.run / 's00132-grid.png').read_bytes(), b'appeared during the run')
        self.assertFalse((self.run / sb.STALE_DIR).exists())

    def test_a_stale_folder_of_an_earlier_run_is_never_reused(self):
        self.put('s00132-grid.png')
        self.scanner.stale = self.scanner.find_stale({})
        fixed = sb.datetime(2026, 12, 23, 9, 0, 0)

        class Clock(sb.datetime):
            @classmethod
            def now(cls, tz=None):
                return fixed
        stamp = '20261223-090000'
        with patch.object(sb, 'datetime', Clock):
            (self.run / sb.STALE_DIR / stamp).mkdir(parents=True)
            (self.run / sb.STALE_DIR / stamp / 's00132-grid.png').write_bytes(b'earlier')
            self.scanner.retire_stale(132)
        self.assertEqual((self.run / sb.STALE_DIR / stamp / 's00132-grid.png').read_bytes(), b'earlier')
        self.assertEqual(len(list((self.run / sb.STALE_DIR).iterdir())), 2)

    def test_a_slot_with_a_row_is_never_stale_whatever_its_files_are_called(self):
        self.put('s00023-grid.png')
        self.put('s00132-grid.png')
        self.assertEqual(self.scanner.find_stale({23: dict(grid='other-name.png', detail='x.png')}), {132: ['s00132-grid.png']})


class WeakCell(unittest.TestCase):
    """A card frame that scores just under the limit of detect_grid (live: slot 508). The band is painted with the saved edge anchor."""

    TOP = 466

    def scanner(self, total=20):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        scanner = sb.Scanner(None, make_run(Path(temp.name) / 'n'), None, say=lambda t: None, free_space=ENOUGH_DISK)
        scanner.total = total
        return scanner

    def frame(self, col, noise):
        """A flat frame with the left card frame of column COL, weakened by noise of the given strength."""
        out = np.full((2340, 1080, 3), 60, np.uint8)
        edge = sb._edge('edge_left')
        h, w = edge.shape[:2]
        x = sb.CENTERS[col] - sb.GEO['centre_dx']
        grain = np.random.RandomState(1).normal(0, noise * edge.std(), (h, w))
        y = self.TOP + 25
        out[y:y + h, x:x + w] = np.clip(edge.astype(float) + grain, 0, 255).astype(np.uint8)[..., None]
        return out

    def row(self, cols):
        return dict(top=self.TOP, cy=self.TOP + sb.GEO['centre_dy'], usable=True, cells={c: sb.CENTERS[c] for c in cols})

    def rows_of(self, scanner, frame, row):
        with patch.object(sb, 'detect_grid', return_value=[row]):
            return scanner.rows_of(frame, 0)

    def weak_frame(self):
        for noise in np.arange(.3, 2, .05):
            frame = self.frame(3, noise)
            if sb.WEAK_EDGE <= sb.edge_at(frame, self.TOP, 3)[0] < .75:
                return frame
        self.fail('no noise level gives a weak card frame')

    def test_the_one_missing_cell_of_a_full_row_is_recovered_at_its_place(self):
        scanner = self.scanner()
        [row] = self.rows_of(scanner, self.weak_frame(), self.row([0, 1, 2, 4]))
        self.assertEqual(sorted(row['cells']), [0, 1, 2, 3, 4])
        self.assertLessEqual(abs(row['cells'][3] - sb.CENTERS[3]), sb.WEAK_EDGE_PX)
        self.assertEqual(scanner.undetected, {})

    def test_no_card_frame_is_not_recovered_and_the_frame_is_kept(self):
        scanner = self.scanner()
        blank = np.random.RandomState(3).randint(50, 70, (2340, 1080, 3)).astype(np.uint8)
        [row] = self.rows_of(scanner, blank, self.row([0, 1, 2, 4]))
        self.assertEqual(sorted(row['cells']), [0, 1, 2, 4])
        self.assertEqual(scanner.undetected, {4: 'cell-00004.png'})
        self.assertTrue((scanner.run / 'cell-00004.png').is_file())

    def test_the_last_short_row_and_a_row_with_two_missing_cells_are_never_filled(self):
        frame = self.weak_frame()                                    # a weak frame at column 3
        [row] = self.rows_of(self.scanner(total=4), frame, self.row([0, 1, 2]) | dict(usable=False))
        self.assertEqual(sorted(row['cells']), [0, 1, 2])
        with self.assertRaisesRegex(sb.ScanStop, 'found 3 portraits'):
            self.rows_of(self.scanner(), frame, self.row([0, 1, 2]))      # two missing cells: stops as before
        with self.assertRaisesRegex(sb.ScanStop, 'found 3 portraits'):
            self.rows_of(self.scanner(total=4), frame, self.row([0, 1, 2]))   # a last row of four cards: stops as before

    def test_the_end_of_list_stop_names_the_cell_and_its_frame(self):
        scanner = self.scanner()
        scanner.undetected = {508: 'cell-00508.png'}
        with self.assertRaises(sb.ScanStop) as got:
            scanner.end_of_list_stop([508], 'have no decision')
        for word in ('End of the list but 1 slots have no decision (first 508)', 'cell-00508.png', 'never pressed'):
            self.assertIn(word, str(got.exception))
        with self.assertRaises(sb.ScanStop) as plain:
            scanner.end_of_list_stop([9, 10], 'are unscanned')    # no known reason: the old text, no guess
        self.assertRegex(str(plain.exception), r'^End of the list but 2 slots are unscanned \(first 9\) \(frame stop-[\d-]+\.png\)$')

    @tu.need_scan_a
    def test_the_real_missed_cells_are_recovered_and_show_the_saved_card_of_their_slot(self):
        """Saved frames of the real scan in which detect_grid misses one cell: the recovered cell is the card that the scan recorded for that slot later."""
        saved = json.loads((tu.SCAN_A / 'progress.json').read_text(encoding='utf-8'))['rows']
        for seen, slot in ((59, 58), (62, 58), (92, 93), (499, 506), (609, 607), (613, 607)):
            with self.subTest(frame=seen, slot=slot):
                frame, me = cv2.imread(str(tu.SCAN_A / f's{seen:05d}-grid.png')), saved[str(seen)]
                scanner = self.scanner(total=len(saved))
                found = []
                for row in sb.detect_grid(frame):
                    k = (seen - 1) // 5 + round((row['cy'] - me['center_y']) / sb.GEO['row_pitch'])
                    if row['usable'] and len(row['cells']) == 4:
                        full = scanner.weak_cell(frame, row, k, 5)
                        [col] = set(full['cells']) - set(row['cells'])
                        crop = cv2.imread(str(tu.SCAN_A / saved[str(5 * k + col + 1)]['crop']))
                        self.assertTrue(sb.crop_ok(sb.crop_score(frame, col, row['cy'], crop)))
                        for near in (5 * k + col, 5 * k + col + 2):          # not the card of a neighbour slot
                            other = cv2.imread(str(tu.SCAN_A / saved[str(near)]['crop']))
                            self.assertFalse(sb.crop_ok(sb.crop_score(frame, col, row['cy'], other)))
                        found.append(5 * k + col + 1)
                self.assertEqual(found, [slot])


class Copy(unittest.TestCase):
    """The refusal of a second slot with a byte-equal detail page: a copy only with the same portrait."""

    GRID_ROW = dict(col=1, row=2, cy=994)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = make_run(Path(temp.name) / 'new')
        self.detail = png(texture(1), 1)
        self.owner_grid = texture(2)
        self.crop = sb.portraits.portrait(self.owner_grid, 0, 2, 994)         # slot 131: column 0 of the same row
        self.crop_name = f'crops/{inv.digest(cv2.imencode(".png", self.crop)[1].tobytes())}.png'
        cv2.imwrite(str(self.run / self.crop_name), self.crop)
        state = inv.load(self.run)
        state['rows']['131'] = dict(slot='131', status='pending', name='', crop=self.crop_name, detail_sha256=inv.digest(self.detail))
        inv.store(self.run, state)
        self.scanner = us.UpdateScanner(None, self.run, None, _Index(), free_space=ENOUGH_DISK, say=lambda t: None)

    def job(self, grid, detail=None):
        (self.run / 's00132-detail.png').write_bytes(self.detail if detail is None else detail)
        (self.run / 's00132-grid.png').write_bytes(png(grid, 1))
        return dict(slot=132, grid='s00132-grid.png', detail='s00132-detail.png', **self.GRID_ROW)

    def same_card_grid(self):
        grid = texture(3)
        x, y = sb.portraits.center(1, 2, 994)
        half = sb.portraits.HALF
        grid[y - half:y + half, x - half:x + half] = self.crop      # the same portrait in column 1
        return grid

    refusal = ValueError('This detail capture already belongs to another slot.')

    def test_same_detail_and_same_portrait_is_a_copy_of_the_recorded_slot(self):
        job = self.job(self.same_card_grid())
        self.assertTrue(self.scanner.refusal_handled(132, job, self.refusal))
        self.assertEqual(self.scanner.copies, {132: 131})
        self.assertEqual(self.scanner.results[132]['status'], 'copy')

    def test_same_detail_but_another_portrait_stays_a_refusal(self):
        job = self.job(texture(4))
        self.assertFalse(self.scanner.refusal_handled(132, job, self.refusal))
        self.assertEqual(self.scanner.copies, {})

    def test_another_detail_page_is_not_a_copy(self):
        job = self.job(self.same_card_grid(), detail=png(texture(5), 1))
        self.assertFalse(self.scanner.refusal_handled(132, job, self.refusal))

    def test_another_refusal_text_is_never_decided(self):
        job = self.job(self.same_card_grid())
        for text in ('Slot already has different evidence. Do not replace it.', 'This grid cell already has a slot.', 'Cannot decode the saved detail.'):
            self.assertFalse(self.scanner.refusal_handled(132, job, ValueError(text)), text)
        self.assertEqual(self.scanner.copies, {})

    def test_a_missing_owner_or_a_missing_picture_is_a_refusal_not_a_crash(self):
        job = self.job(self.same_card_grid())
        (self.run / 's00132-grid.png').unlink()
        self.assertFalse(self.scanner.refusal_handled(132, job, self.refusal))
        job = self.job(self.same_card_grid(), detail=png(texture(9), 2))     # no row has this detail page
        self.assertFalse(self.scanner.refusal_handled(132, job, self.refusal))

    def test_the_worker_does_not_count_a_decided_copy_as_refused(self):
        job = self.job(self.same_card_grid())
        scanner = self.scanner
        scanner.recorder = lambda *a, **k: (_ for _ in ()).throw(self.refusal)
        scanner.refused_streak = 2
        scanner.start_worker()
        scanner.jobs.put(dict(job, row=2))
        scanner.finish_worker()
        self.assertEqual((scanner.refused, scanner.refused_streak, scanner.worker_error), ([], 0, None))
        self.assertEqual(scanner.copies, {132: 131})
        # the three-refusals-in-a-row stop is unchanged for a real refusal
        scanner.copies.clear()
        scanner.start_worker()
        for slot in (140, 141, 142):
            scanner.jobs.put(dict(job, slot=slot, grid='missing.png', row=2))
        scanner.finish_worker()
        self.assertEqual(scanner.refused, [140, 141, 142])
        self.assertIn('three refused slots in a row', scanner.worker_error)


class _Index:
    scan_id, anchor, rows, crops = 'a' * 32, None, {}, {}


class PlanCopies(unittest.TestCase):
    def plan(self, walk, new_rows, old=None, total=None):
        old = old if old is not None else {1: dict(slot='1', card_id=7, name='n7', status='agreed')}
        walk = {1: dict(kind='matched', old_slot=1), **walk}
        return us.plan_update(old, walk, new_rows, total or len(walk))

    def test_a_copy_of_an_opened_card_is_accounted_once(self):
        new = dict(slot='2', status='pending', name='')
        plan = self.plan({2: dict(kind='new'), 3: dict(kind='copy', like=2)}, {2: new})
        self.assertTrue(plan['complete'], plan['problems'])
        self.assertEqual(plan['new_copies'], [dict(slot=3, like=2)])
        self.assertEqual([e['slot'] for e in plan['new']], [2])
        text = us.describe(plan, {1: dict(slot='1', card_id=7, name='n7', status='agreed')}, {2: new})
        self.assertEqual(text['copies_of_new'], [dict(slot=3, like_slot=2, copy_not_identified=True, card_id=None, name='')])

    def test_a_copy_of_nothing_is_a_problem(self):
        for like, rows in ((2, {}), (9, {2: dict(slot='2', status='pending', name='')}), (3, {3: dict(slot='3', status='pending', name='')})):
            plan = self.plan({2: dict(kind='new'), 3: dict(kind='copy', like=like)}, rows)
            self.assertFalse(plan['complete'], like)
            self.assertTrue(any('is a copy of slot' in p for p in plan['problems']), plan['problems'])
        plan = self.plan({3: dict(kind='copy', like=3)}, {3: dict(slot='3', status='pending', name='')})   # a slot cannot copy itself
        self.assertFalse(plan['complete'])

    def test_export_marks_the_copy_and_never_counts_it_as_identified(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        old_crop = np.full((2 * sb.portraits.HALF, 2 * sb.portraits.HALF, 3), 40, np.uint8)
        new_crop = np.full(old_crop.shape, 90, np.uint8)
        old, new = make_run(base / 'old'), make_run(base / 'new')
        names = {}
        for run, crop in ((old, old_crop), (new, new_crop)):
            data = cv2.imencode('.png', crop)[1].tobytes()
            (run / f'crops/{inv.digest(data)}.png').write_bytes(data)
            names[run] = f'crops/{inv.digest(data)}.png'
        inv.store(old, dict(snapshot='o', scan_id='a' * 32, anchor=['1/2', 'order', 'a'],
                            rows={'1': dict(slot='1', status='agreed', card_id=7, name='n7', crop=names[old])}))
        inv.store(new, dict(snapshot='n', scan_id='b' * 32, anchor=['3/4', 'order', 'a'],
                            rows={'2': dict(slot='2', status='agreed', card_id=8, name='n8', crop=names[new])}))
        (new / us.WALK).write_text(json.dumps(dict(old_run=str(old), old_scan_id='a' * 32, total=3, walk={
            '1': dict(kind='matched', old_slot=1), '2': dict(kind='new'), '3': dict(kind='copy', like=2)})), encoding='utf-8')
        # the export asks the review store for the answers of the new run: that store is local data, so the check is stubbed
        with patch.object(inv, 'check_export_answers', lambda *a, **k: None):
            plan = us.export_merged(old, new, base / 'merged', allow_pending_old=True)
        self.assertEqual([e['slot'] for e in plan['new_copies']], [3])
        with (base / 'merged' / 'inventory.csv').open(encoding='utf-8', newline='') as f:
            rows = {r['slot']: r for r in csv.DictReader(f)}
        self.assertEqual([(r['update'], r['status']) for r in map(rows.get, ('1', '2', '3'))], [('kept', 'agreed'), ('new', 'agreed'), ('copy', 'copy')])
        self.assertEqual((rows['3']['card_id'], rows['3']['name']), ('8', 'n8'))
        self.assertFalse(us.identified(rows['3']))
        self.assertIn('slot 2', rows['3']['note'])
        self.assertTrue((base / 'merged' / rows['3']['crop']).is_file())


@tu.need_scan_a
class Resume(unittest.TestCase):
    """The real update walk on saved scanA frames (first four scroll positions): stop after a refusal, resume on the same RUN_NEW."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        patcher = patch.object(cv2, 'imread', tu.cached_imread(cv2.imread))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.grids, self.offsets, self.rows = tu.world()
        self.detail = cv2.imread(str(tu.SCAN_A / 's00001-detail.png'))
        self.base, self.new, self.lines = base, base / 'new', []
        self.new.mkdir()

    def device(self, same_detail=False, **kw):
        device = FakeDevice(self.grids, self.detail, self.offsets, **kw)
        if same_detail:                     # every detail page has the same bytes, as two copies of one card have
            device.variant = lambda: png(self.detail, 1)
        return device

    def scanner(self, old, device, recorder=None, **kw):
        index = us.OldIndex(old)
        return us.UpdateScanner(device, self.new, None, index, recorder=recorder or guarded_recorder(), sleep=lambda s: None,
                                header=lambda reader, frame: list(tu.ANCHOR), say=self.lines.append, free_space=ENOUGH_DISK, **kw)

    def test_a_refused_slot_leaves_captures_and_the_resume_finishes(self):
        old = tu.make_old_run(self.base / 'old', drop={16, 62})       # slots 16 and 62 are different cards
        first = self.device(same_detail=True)
        part = self.scanner(old, first).scan()
        self.assertEqual(first.presses, [16, 62])
        self.assertEqual(part['refused'], [62])                        # equal detail page, other portrait: refused, as before
        self.assertTrue((self.new / 's00062-grid.png').is_file() and (self.new / 's00062-detail.png').is_file())
        self.assertNotIn('62', inv.load(self.new)['rows'])
        with patch.object(sb.Scanner, 'retire_stale', lambda self, slot: None):    # the state before the fix
            before = self.device(pos=first.pos)
            with self.assertRaisesRegex(sb.ScanStop, 'File already exists'):
                self.scanner(old, before).scan()
        second = self.device(pos=first.pos)                            # the resume: a distinct page this time
        done = self.scanner(old, second).scan()
        self.assertEqual(second.presses, [62])
        self.assertEqual(done['refused'], [])
        self.assertTrue(done['update']['complete'], done['update'])
        self.assertEqual(sorted(inv.load(self.new)['rows'], key=int), ['16', '62'])
        kept = sorted(p.name for p in (self.new / 'stale').rglob('*.png'))
        self.assertEqual(kept, ['s00062-detail.png', 's00062-grid.png'])
        self.assertTrue(any('moved to stale' in line for line in self.lines))

    def test_a_resume_that_stops_in_the_start_checks_keeps_the_saved_walk(self):
        old = tu.make_old_run(self.base / 'old', drop={14})
        first = self.device()
        self.scanner(old, first, max_slots=1).scan()
        saved = (self.new / us.WALK).read_bytes()
        scanner = self.scanner(old, self.device(pos=first.pos))
        scanner.header = lambda reader, frame: [tu.ANCHOR[0], tu.ANCHOR[1], 'another arrow']     # the sort direction changed
        with self.assertRaisesRegex(sb.ScanStop, 'sort differs|sort label|backpack changed'):
            scanner.scan()
        self.assertEqual((self.new / us.WALK).read_bytes(), saved)
        self.assertTrue(any(line.startswith('STOP: ') for line in self.lines))

    def test_two_copies_of_one_card_are_decided_as_a_copy_and_the_resume_does_not_open_them_again(self):
        # scanA slots 14 and 17 are two copies of one card (323): both are new for an old run without it
        old = tu.make_old_run(self.base / 'old', drop={14, 17})
        first = self.device(same_detail=True)
        part = self.scanner(old, first, max_slots=2).scan()
        self.assertEqual(first.presses, [14, 17])
        self.assertEqual(part['refused'], [])
        self.assertEqual(sorted(inv.load(self.new)['rows']), ['14'])     # slot 17 has no record of its own
        walk = json.loads((self.new / us.WALK).read_text(encoding='utf-8'))['walk']
        self.assertEqual((walk['14']['kind'], walk['17']), ('new', dict(kind='copy', like=14)))
        second = self.device(pos=first.pos, same_detail=True)
        done = self.scanner(old, second).scan()
        self.assertEqual(second.presses, [])                           # nothing is opened again
        self.assertTrue(done['update']['complete'], done['update'])
        plan = json.loads((self.new / us.PLAN).read_text(encoding='utf-8'))
        self.assertEqual([(e['slot'], e['like_slot']) for e in plan['copies_of_new']], [(17, 14)])
        self.assertEqual([e['slot'] for e in plan['new']], [14])


def guarded_recorder():
    """tu.recorder_with plus the guard of inventory.record: one detail page belongs to one slot."""
    inner = tu.recorder_with()

    def record(run, slot, grid, detail, col, row, cy, layout, reader, fetch=False):
        digest = hashlib.sha256((Path(run) / detail).read_bytes()).hexdigest()
        rows = inv.load(run)['rows']
        if any(r.get('detail_sha256') == digest for r in rows.values()):
            raise ValueError('This detail capture already belongs to another slot.')
        result = inner(run, slot, grid, detail, col, row, cy, layout, reader, fetch)
        state = inv.load(run)
        state['rows'][str(slot)]['detail_sha256'] = digest
        inv.store(run, state)
        return result
    return record


class Guards(unittest.TestCase):
    def test_the_new_code_sends_no_input_of_its_own(self):
        text = Path(us.__file__).read_text(encoding='utf-8')
        for word in ('.longpress(', '.swipe(', '.tap(', '.back(', "'input'"):
            self.assertNotIn(word, text)
        for name in ('retire_stale', 'find_stale', 'weak_cell', 'end_of_list_stop', 'refusal_handled'):
            body = getattr(sb.Scanner, name).__code__.co_names
            self.assertFalse({'longpress', 'swipe', 'tap', 'back', 'screencap'} & set(body), name)
            self.assertNotIn('unlink', body, name)      # nothing is deleted
            self.assertNotIn('remove', body, name)


if __name__ == '__main__':
    unittest.main()
