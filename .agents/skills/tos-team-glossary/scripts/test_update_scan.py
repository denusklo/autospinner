"""Work order 64: update scan (scan_backpack.py --update RUN_OLD RUN_NEW). No phone, no network.

The fake phone replays saved grids of cards-20261209-1041-scanA (main folder, read-only): the first four scroll
positions (slots 1-80). The old run is a copy of the first 80 saved rows with changes: cards missing (they show up as
new in the walk), extra rows (cards the user no longer has), duplicate cards added or removed. Tests that need the
frames skip when the archive is absent."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2

import scan_backpack as sb
import inventory as inv
import update_scan as us
from test_scan_backpack import ENOUGH_DISK, Base, FakeDevice, png

SCAN_A = next((p for p in (inv.ROOT / 'phone/screenshots/cards-20261209-1041-scanA',
                           Path(r'C:\Projects\autospinner\phone\screenshots\cards-20261209-1041-scanA'))
               if (p / 'progress.json').is_file() and (p / 's00001-grid.png').is_file()), None)
need_scan_a = unittest.skipUnless(SCAN_A, 'cards-20261209-1041-scanA not present')
TOTAL = 80
SORT = ['80/81', 'order', 'arrow']
ANCHOR = [f'{TOTAL}/{TOTAL + 1}', 'order', 'arrow']
_world = {}


def scan_a_rows():
    return json.loads((SCAN_A / 'progress.json').read_text(encoding='utf-8'))['rows']


def world():
    """(grids, offsets, rows): four scroll positions of scanA, one saved grid frame per position."""
    if not _world:
        rows = scan_a_rows()
        first = {}
        for k in sorted(map(int, rows)):
            offset = round(((k - 1) // 5) * sb.GEO['row_pitch'] + 552 - rows[str(k)]['center_y'])
            first.setdefault(offset, []).append(k)
        offsets, cur = [0], 0
        while len(offsets) < 4:
            cur = min((o for o in first if 620 <= o - cur <= 900), key=lambda o: abs(o - cur - 800))
            offsets.append(cur)
        grids = []
        for o in offsets:   # a saved frame in which the grid detection finds every portrait of every usable row
            for k in first[o]:
                frame = cv2.imread(str(SCAN_A / rows[str(k)]['grid']))
                if all(len(r['cells']) == 5 for r in sb.detect_grid(frame) if r['usable']):
                    grids.append(frame)
                    break
            else:
                raise AssertionError(f'no complete frame at offset {o}')
        _world.update(grids=grids, offsets=offsets, rows=rows)
    return _world['grids'], _world['offsets'], _world['rows']


def make_old_run(path, drop=(), extra=(), duplicate=(), anchor=None):
    """An old run directory: scanA rows 1..80 without `drop`; `extra` = scanA slots appended as old rows 200+
    (cards that are no longer in the list); `duplicate` = list slots whose row is copied once more (a copy that is gone)."""
    grids, offsets, rows = world()
    path.mkdir(parents=True)
    (path / 'crops').mkdir()
    out, n = {}, 200
    for s in range(1, TOTAL + 1):
        if s not in drop:
            out[str(s)] = dict(rows[str(s)])
    for s in extra:
        out[str(n)] = dict(rows[str(s)], slot=str(n))
        n += 1
    for s in duplicate:
        out[str(n)] = dict(rows[str(s)], slot=str(n))
        n += 1
    for r in out.values():
        shutil.copy(SCAN_A / r['crop'], path / r['crop'])
    state = dict(snapshot='old', scan_id='a' * 32, rows=out, anchor=anchor or ANCHOR)
    (path / 'progress.json').write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    return path


def recorder_with(identities=None):
    """inventory.record stand-in: a real portrait crop under its sha256 name; `identities` {slot: (card_id, name)}."""
    identities = identities or {}

    def record(run, slot, grid, detail, col, row, cy, layout, reader, fetch=False):
        state = inv.load(run)
        image = cv2.imread(str(Path(run) / grid))
        ok, data = cv2.imencode('.png', sb.portraits.portrait(image, col, row, cy))
        data = data.tobytes()
        rel = f'crops/{inv.digest(data)}.png'
        (Path(run) / 'crops').mkdir(exist_ok=True)
        (Path(run) / rel).write_bytes(data)
        r = dict(snapshot=state['snapshot'], slot=str(slot), status='pending', name='', crop=rel, grid=grid, detail=detail)
        if slot in identities:
            r.update(status='agreed', card_id=identities[slot][0], name=identities[slot][1])
        state['rows'][str(slot)] = r
        state.setdefault('anchor', ANCHOR)
        inv.store(run, state)
        return r
    return record


def tree_hash(path):
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(path).rglob('*')) if p.is_file()}


class Plan(unittest.TestCase):
    """plan_update on plain data (no frames)."""

    def old(self, ids):
        return {i + 1: dict(slot=str(i + 1), card_id=c, name=f'n{c}', status='agreed') for i, c in enumerate(ids)}

    def walk(self, ids, new_slots=()):
        return {s + 1: ({'kind': 'new'} if s + 1 in new_slots else {'kind': 'matched', 'old_slot': next(i + 1 for i, c in enumerate(self.ids) if c == ids[s])})
                for s in range(len(ids))}

    def plan(self, old_ids, new_ids, new_slots=(), new_rows=None):
        self.ids = old_ids
        return us.plan_update(self.old(old_ids), self.walk(new_ids, new_slots), new_rows or {}, len(new_ids))

    def test_nothing_changed(self):
        plan = self.plan([1, 2, 3], [1, 2, 3])
        self.assertTrue(plan['complete'])
        self.assertEqual((len(plan['kept']), plan['copies'], plan['new'], plan['removed']), (3, [], [], []))

    def test_a_missing_card_is_removed_and_a_moved_card_is_kept(self):
        plan = self.plan([1, 2, 3, 4], [3, 1, 4])
        self.assertTrue(plan['complete'])
        self.assertEqual([e['old_slot'] for e in plan['removed']], [2])
        self.assertEqual({e['slot']: e['old_slot'] for e in plan['kept']}, {1: 3, 2: 1, 3: 4})

    def test_counts_of_copies(self):
        more = self.plan([5, 5, 7], [5, 5, 5, 7])
        self.assertEqual([(e['slot'], e['like']) for e in more['copies']], [(3, 1)])
        self.assertEqual(more['removed'], [])
        fewer = self.plan([5, 5, 5, 7], [5, 7, 5])
        self.assertEqual([(e['old_slot'], e['group_size']) for e in fewer['removed']], [(3, 3)])
        self.assertTrue(fewer['complete'])

    def test_an_opened_card_of_a_known_number_replaces_the_leftover_row(self):
        row = dict(slot='2', card_id=9, name='n9', status='agreed')
        plan = self.plan([1, 9, 3], [1, 9, 3], new_slots={2}, new_rows={2: row})
        # the walk says slot 2 is new (portrait changed) although 9 matched nothing else: leftover old row 2 is covered
        self.assertEqual((plan['reread'], plan['new'], plan['removed']), ([dict(slot=2, old_slot=2)], [], []))

    def test_a_new_card_that_nothing_covers(self):
        row = dict(slot='2', card_id=99, name='n99', status='agreed')
        plan = self.plan([1, 2], [1, 99], new_slots={2}, new_rows={2: row})
        self.assertEqual(([e['slot'] for e in plan['new']], [e['old_slot'] for e in plan['removed']]), ([2], [2]))

    def test_an_undecided_slot_or_an_unrecorded_open_makes_it_incomplete(self):
        old = self.old([1, 2])
        self.assertFalse(us.plan_update(old, {1: {'kind': 'matched', 'old_slot': 1}}, {}, 2)['complete'])
        plan = us.plan_update(old, {1: {'kind': 'matched', 'old_slot': 1}, 2: {'kind': 'new'}}, {}, 2)
        self.assertFalse(plan['complete'])
        self.assertTrue(any('not recorded' in p for p in plan['problems']))

    def test_a_pending_new_row_is_new_and_listed_as_unresolved(self):
        plan = self.plan([1, 2], [1, 2], new_slots={2}, new_rows={2: dict(slot='2', status='pending', name='')})
        self.assertEqual(plan['unresolved_new'], [2])
        self.assertEqual(len(plan['new']), 1)
        self.assertEqual(len(plan['removed']), 1)   # nothing proves that the pending card is the old one

    def test_sort_difference(self):
        a = ['900/915', '入手时间', 'h1']
        self.assertEqual(us.sort_difference(a, ['905/915', '入手时间', 'h1']), '')
        self.assertIn('label', us.sort_difference(a, ['905/915', '編號', 'h1']))
        self.assertIn('arrow', us.sort_difference(a, ['905/915', '入手时间', 'h2']))
        self.assertTrue(us.sort_difference(None, a))


_crops = {}


def cached_imread(real):
    # Crops are content-addressed (crops/<sha256>.png): one read per process is enough for the tests
    # (every test makes new temp directories, and a Windows file read costs about 13 ms).
    def read(path, *args):
        p = Path(path)
        if p.parent.name != 'crops' or args:
            return real(path, *args)
        if p.name not in _crops:
            _crops[p.name] = real(path)
        return _crops[p.name].copy()
    return read


@need_scan_a
class Walk(Base):
    def setUp(self):
        super().setUp()
        patcher = patch.object(cv2, 'imread', cached_imread(cv2.imread))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.grids, self.offsets, self.rows = world()
        self.detail = cv2.imread(str(SCAN_A / 's00001-detail.png'))
        self.old = self.run_dir.parent / 'old'
        self.new = self.run_dir.parent / 'new'
        self.new.mkdir()

    def device(self, **kw):
        return FakeDevice(self.grids, self.detail, self.offsets, **kw)

    def update(self, old, device=None, identities=None, header=None, allow_sort_change=False, max_slots=None, new=None):
        self.index = us.OldIndex(old)
        scanner = us.UpdateScanner(device or self.device(), new or self.new, None, self.index, recorder=recorder_with(identities),
                                   header=header or (lambda reader, frame: list(ANCHOR)), sleep=lambda s: None,
                                   say=self.lines.append, allow_sort_change=allow_sort_change, max_slots=max_slots, free_space=ENOUGH_DISK)
        return scanner

    def test_only_the_new_cards_are_opened_wherever_they_are(self):
        for n, drop in enumerate(({16, 62, 64}, {1, 2, 79, 80})):
            with self.subTest(drop=sorted(drop)):
                old = make_old_run(self.run_dir.parent / f'old{n}', drop=drop, extra=(300, 301))
                before = tree_hash(old)
                new = self.run_dir.parent / f'new{n}'
                new.mkdir()
                device = self.device()
                scanner = self.update(old, device, new=new)
                result = scanner.scan()
                self.assertEqual(sorted(device.presses), sorted(drop))
                self.assertEqual(result['new'], len(drop))
                self.assertTrue(result['update']['complete'], result['update'])
                self.assertEqual(result['update']['removed'], 2)
                self.assertEqual(result['update']['matched'], TOTAL - len(drop))
                self.assertEqual({i[0] for i in device.inputs}, {'swipe', 'press', 'back'})
                self.assertEqual(before, tree_hash(old), 'the old run was changed')
                plan = json.loads((new / us.PLAN).read_text(encoding='utf-8'))
                self.assertEqual(sorted(e['slot'] for e in plan['new']), sorted(drop))
                self.assertEqual(sorted(e['old_slot'] for e in plan['removed']), [200, 201])
                self.assertEqual(sorted(inv.load(new)['rows'], key=int), [str(s) for s in sorted(drop)])

    def test_nothing_new_means_no_press_at_all(self):
        old = make_old_run(self.run_dir.parent / 'old', extra=())
        device = self.device()
        result = self.update(old, device).scan()
        self.assertEqual(device.presses, [])
        self.assertEqual({i[0] for i in device.inputs}, {'swipe'})
        self.assertEqual(result['update']['matched'], TOTAL)
        self.assertTrue(result['update']['complete'])
        # the same RUN_NEW against another old run (other scan ID) is refused before any input
        other = make_old_run(self.run_dir.parent / 'other')
        data = json.loads((other / 'progress.json').read_text(encoding='utf-8'))
        data['scan_id'] = 'b' * 32
        (other / 'progress.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        again = self.device()
        with self.assertRaisesRegex(sb.ScanStop, 'another old run'):
            self.update(other, again).scan()
        self.assertEqual(again.inputs, [])

    def test_counts_of_copies_without_opening_anything(self):
        # 323 is at slots 14 and 17. Old run has it once: the walk finds one more copy. 930 (slots 19, 21): the old run has it
        # three times, so one old copy is gone.
        old = make_old_run(self.run_dir.parent / 'old', drop={17}, duplicate=(19,))
        # drop {17} also removes a matching row for the list, so the second copy of 323 matches the first old row: extra copy
        device = self.device()
        result = self.update(old, device).scan()
        self.assertEqual(device.presses, [])
        plan = json.loads((self.new / us.PLAN).read_text(encoding='utf-8'))
        self.assertEqual([e['card_id'] for e in plan['copies_added']], [323])
        self.assertTrue(plan['copies_added'][0]['copy_not_identified'])
        self.assertEqual([(e['card_id'], e['copy_not_identified']) for e in plan['removed']], [(930, True)])
        self.assertEqual(result['update']['copies_added'], 1)
        # export: the added copy is a `copy` row (not an identified card), the removed copy is marked
        dest = self.run_dir.parent / 'merged'
        us.export_merged(old, self.new, dest)
        with (dest / 'inventory.csv').open(encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
        copy = [r for r in rows if r['update'] == 'copy']
        self.assertEqual([(r['slot'], r['card_id'], r['status']) for r in copy], [('17', '323', 'copy')])
        self.assertFalse(us.identified(copy[0]))
        self.assertIn('not opened', copy[0]['note'])
        self.assertEqual([(r['status'], r['update'], r['slot']) for r in rows if r['update'] == 'removed'], [('removed', 'removed', '')])

    def test_an_opened_card_with_the_number_of_a_leftover_old_row_is_a_reread(self):
        old = make_old_run(self.run_dir.parent / 'old', drop={63}, extra=(300,))
        r300 = self.rows['300']
        device = self.device()
        result = self.update(old, device, identities={63: (r300['card_id'], r300['name'])}).scan()
        self.assertEqual(device.presses, [63])
        plan = json.loads((self.new / us.PLAN).read_text(encoding='utf-8'))
        self.assertEqual([(e['slot'], e['old_slot']) for e in plan['reread']], [(63, 200)])
        self.assertEqual((plan['new'], plan['removed']), ([], []))

    def test_the_sort_must_be_the_sort_of_the_old_run(self):
        old = make_old_run(self.run_dir.parent / 'old', drop={16}, anchor=['900/915', '入手时间', 'h'])
        device = self.device()
        header = lambda reader, frame: [f'{TOTAL}/{TOTAL + 1}', '編號', 'h']   # noqa: E731
        with self.assertRaisesRegex(sb.ScanStop, 'sort differs.*sort label'):
            self.update(old, device, header=header).scan()
        self.assertEqual(device.inputs, [])           # refused before the first input
        device = self.device()
        result = self.update(old, device, header=header, allow_sort_change=True).scan()
        self.assertEqual(device.presses, [16])
        self.assertTrue(any('WARNING' in line for line in self.lines))
        self.assertTrue(result['update']['complete'])

    def test_sort_check_cli_sends_no_input(self):
        old = make_old_run(self.run_dir.parent / 'old', anchor=['900/915', '入手时间', 'h'])
        calls = []

        class Phone:
            def __init__(self, **kw):
                calls.append(kw)

        for label, code in (('入手时间', 0), ('編號', 2)):
            with patch.object(sb, 'Device', Phone), patch.object(inv.screen, 'engine', lambda: None), \
                    patch.object(sb, 'check_only', lambda d, r, label=label: dict(grid=True, detail=False, header=['900/915', label, 'h'])):
                code_got = sb.main(['--update', str(old), str(self.new), '--sort-check'])
            self.assertEqual(code_got, code, label)
        self.assertFalse(list(self.new.iterdir()))     # nothing written for a sort check

    def test_resume_never_opens_a_card_twice_and_never_trusts_a_position(self):
        old = make_old_run(self.run_dir.parent / 'old', drop={16, 62, 64}, extra=(300,))
        first = self.device()
        part = self.update(old, first, max_slots=1).scan()
        self.assertEqual(first.presses, [16])
        self.assertFalse(part['update']['complete'])
        with self.assertRaisesRegex(ValueError, 'not complete'):     # an incomplete update is not exported
            us.export_merged(old, self.new, self.run_dir.parent / 'merged-early')
        second = self.device(pos=first.pos)
        done = self.update(old, second).scan()
        self.assertEqual(second.presses, [62, 64])
        self.assertTrue(done['update']['complete'], done['update'])
        self.assertEqual(done['update']['removed'], 1)

    def test_the_old_run_is_checked_before_the_phone(self):
        old = make_old_run(self.run_dir.parent / 'old', drop={16})
        data = json.loads((old / 'progress.json').read_text(encoding='utf-8'))
        data['rows']['5']['status'] = 'pending'
        data['rows']['5']['name'] = ''
        (old / 'progress.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'unresolved'):
            us.OldIndex(old)
        self.assertEqual(len(us.OldIndex(old, allow_pending=True).rows), TOTAL - 1)
        (old / data['rows']['6']['crop']).unlink()
        with self.assertRaisesRegex(ValueError, 'no readable portrait'):
            us.OldIndex(old, allow_pending=True)

    def test_dialog_or_wrong_screen_stops_with_no_input(self):
        old = make_old_run(self.run_dir.parent / 'old', drop={16})
        device = self.device()
        device.override = png(cv2.imread(str(SCAN_A / 'stop-20261209-104343.png')))
        with self.assertRaises(sb.ScanStop):
            self.update(old, device).scan()
        self.assertEqual(device.inputs, [])

    def test_export_merges_old_and_new_and_marks_removed_rows(self):
        old = make_old_run(self.run_dir.parent / 'old', drop={16, 63}, extra=(300, 301), duplicate=(19,))
        r301 = self.rows['301']
        self.update(old, identities={63: (r301['card_id'], r301['name'])}).scan()
        dest = self.run_dir.parent / 'merged'
        plan = us.export_merged(old, self.new, dest)
        self.assertTrue(plan['complete'])
        with (dest / 'inventory.csv').open(encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
        by = lambda kind: [r for r in rows if r['update'] == kind]   # noqa: E731
        self.assertEqual([r['slot'] for r in by('reread')], ['63'])
        self.assertEqual([r['old_slot'] for r in by('reread')], ['201'])
        self.assertEqual([r['slot'] for r in by('new')], ['16'])
        removed = by('removed')
        self.assertEqual(sorted(r['old_slot'] for r in removed), ['200', '202'])
        self.assertTrue(all(r['status'] == 'removed' and r['slot'] == '' and r['name'] for r in removed))
        self.assertTrue(any('which copy is not known' in r['note'] for r in removed))
        self.assertEqual(len(by('kept')), TOTAL - 2)
        self.assertEqual(len(rows) - len(removed), TOTAL)           # the list the phone shows
        self.assertEqual(sorted(int(r['slot']) for r in rows if r['slot']), list(range(1, TOTAL + 1)))
        crops = {p.name for p in (dest / 'crops').iterdir()}
        self.assertTrue({Path(r['crop']).name for r in rows} <= crops)
        us.export_merged(old, self.new, dest)                       # the same export again is accepted
        (dest / 'inventory.csv').write_bytes((dest / 'inventory.csv').read_bytes() + b'x')
        with self.assertRaisesRegex(ValueError, 'Archive the previous snapshot'):
            us.export_merged(old, self.new, dest)

class Guards(unittest.TestCase):
    def test_the_update_module_sends_no_input_of_its_own(self):
        text = Path(us.__file__).read_text(encoding='utf-8')
        for word in ('.longpress(', '.swipe(', '.tap(', '.back(', "'input'"):
            self.assertNotIn(word, text)

    def test_update_arguments(self):
        with self.assertRaises(SystemExit):
            sb.main(['--sort-check'])
        with self.assertRaises(SystemExit):
            sb.main([])


if __name__ == '__main__':
    unittest.main()
