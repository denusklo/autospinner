"""Offline regressions. The suite does not need an ADB transport or a wiki connection."""
import csv
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import glossary as wiki
import inventory as inv
import teams

sys.path.insert(0, str(inv.ROOT / '.agents/skills/tos-phone-tour/scripts'))
import ocr_cache  # noqa: E402

ocr_cache.install()  # OCR model output replayed from tos-phone-tour/scripts/fixtures/ocr-cache.json


# Speed: images are decoded once per content (callers get a private copy), and the atomic-write
# helper's disk sync is skipped (the tests check what is written, not durability).
_frames = {}
_real_read_frame = inv.screen.read_frame


def cached_read_frame(path):
    data = Path(path).read_bytes()
    key = hashlib.sha1(data).digest()  # by content: the tests copy the same images into new temp folders
    if key not in _frames:
        _frames[key] = _real_read_frame(path)
    return _frames[key].copy()


inv.screen.read_frame = cached_read_frame
os.fsync = lambda fd: None

ARCH = Path(os.environ.get('TOS_SHOTS') or inv.ROOT / 'phone/screenshots')
FULL = ARCH / 'full-scan-20261201-031312'
GRID = '018.png'
DETAIL = 'details/1796067509742228100-open-320.jpg'
OTHER = ARCH / 'cards2-20261204-0316'


class Scan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = inv.screen.engine()
        cls.grid = inv.screen.read_frame(FULL / GRID)
        cls.crop = inv.portraits.portrait(cls.grid, 4, 4, 1387)
        # A controlled gallery tests the agreement gate, not classifier accuracy.
        cls.gallery = [dict(name='銘黃金閃・萊昂內爾', gallery=True, vector=inv.match_portrait.vector(cls.crop))]
        cls.rows = inv.details(cls.reader, inv.screen.read_frame(FULL / DETAIL), 'popup')
        cls.anchor = inv.header(cls.reader, cls.grid)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.run_dir = Path(temp.name) / 'offline'; self.run_dir.mkdir()
        self.queue = self.run_dir.parent / 'review'
        (self.run_dir / 'details').mkdir()
        for f in (GRID, DETAIL):
            shutil.copyfile(FULL / f, self.run_dir / f)

    def record(self, **kw):
        args = dict(run=self.run_dir, slot=320, grid=GRID, detail=DETAIL, col=4, row=4,
                    y=1387, layout='popup', reader=self.reader, gallery=self.gallery)
        # Use the real readings from setUpClass for repeated state tests.
        with patch.object(inv, 'details', return_value=self.rows), patch.object(inv, 'header', return_value=self.anchor):
            return inv.record(**(args | kw))

    def test_popup_evidence(self):
        r = self.record()
        self.assertEqual(self.anchor[:2], ['904/905', '入手时间'])
        self.assertEqual((r['status'], r['name'], r['level'], r['skill_level'], r['race'], r['cd']),
                         ('pending', '', '1', '10', '機械族', '8'))
        self.assertEqual((r['hp'], r['attack'], r['recovery']), ('1723', '655', '115'))
        self.assertEqual((r['rarity'], r['attribute'], r['card_id']), ('', '', ''))
        self.assertTrue((self.crop == inv.screen.read_frame(self.run_dir / r['crop'])).all())
        self.assertEqual(r['reason'], 'Unreadable card number.')
        self.assertEqual(inv.name_key(r['portrait_name']), inv.name_key(r['ocr_name']))

    def test_full_detail_and_noninventory(self):
        r = inv.details(self.reader, inv.screen.read_frame(OTHER / 'd01-after.png'), 'detail')
        self.assertEqual((r['level'], r['card_id'], r['race'], r['skill_level'], r['cd']), ('1 MAX', 2372, '強化素材', '1', '14'))
        self.assertEqual((r['attribute'], r['rarity']), ('光', '5'))
        self.assertEqual(inv.detail_icons(inv.screen.read_frame(OTHER / 'd02-after.png')), ('暗', '5'))
        image = inv.screen.read_frame(ARCH / 'cards-ocr-20261204-0302/05-detail-after.png')
        self.assertEqual(inv.detail_icons(image), ('光', '3'))
        image[60:145, 55:150] = 0; image[65:107, 301:329] = 0
        # The badge centre is gone, but the colour ring of the orb still gives the attribute (2026.700 fallback).
        self.assertEqual(inv.detail_icons(image), ('光', ''))
        image[20:190, 20:190] = 0  # the whole orb is gone: no attribute
        self.assertEqual(inv.detail_icons(image), ('', ''))
        with self.assertRaisesRegex(ValueError, 'ordinary backpack'):
            inv.header(self.reader, inv.screen.read_frame(OTHER / 'd01-before.png'))
        with self.assertRaisesRegex(ValueError, 'ordinary backpack'):
            inv.header(self.reader, inv.screen.read_frame(OTHER / 'd01-after.png'))

    def test_resume_export_and_substitution(self):
        a = self.record(); self.assertEqual(a, self.record())
        dest = self.run_dir / 'export'; inv.export(self.run_dir, dest)
        self.assertEqual(len(wiki.inventory_rows(dest / 'inventory.csv')), 1)
        self.assertFalse(wiki.accepted(dest / 'inventory.csv'))
        with self.assertRaisesRegex(ValueError, 'different evidence'):
            self.record(y=1388)
        with self.assertRaisesRegex(ValueError, 'already has a slot'):
            self.record(slot=325)
        with self.assertRaisesRegex(ValueError, 'another slot'):
            self.record(slot=319, col=3)
        (self.run_dir / a['crop']).write_bytes(b'damaged')
        with self.assertRaisesRegex(ValueError, 'Portrait changed'):
            self.record()
        with self.assertRaisesRegex(ValueError, 'Portrait changed'):
            inv.export(self.run_dir, dest)

    def test_failed_journal_write_does_not_consume_slot(self):
        with patch.object(inv, 'store', side_effect=OSError('full disk')):
            with self.assertRaisesRegex(OSError, 'full disk'):
                self.record()
        self.assertFalse(inv.load(self.run_dir)['rows'])
        self.assertEqual(self.record()['slot'], '320')
        dest = self.run_dir / 'export'; dest.mkdir()
        (dest / 'inventory.csv').write_text('snapshot,slot\nold,1\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'previous snapshot'):
            inv.export(self.run_dir, dest)

    def test_legacy_checkpoint_and_bindingless_export_are_read_only(self):
        self.record(); dest = self.run_dir / 'published'; inv.export(self.run_dir, dest)
        target = dest / 'inventory.csv'
        with target.open(encoding='utf-8', newline='') as f: rows = list(csv.DictReader(f))
        rows[0].pop('scan_id')
        with target.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, rows[0]); writer.writeheader(); writer.writerows(rows)
        before = target.read_bytes()
        with self.assertRaisesRegex(ValueError, 'previous snapshot'): inv.export(self.run_dir, dest)
        self.assertEqual(target.read_bytes(), before)
        state = inv.load(self.run_dir); del state['scan_id']; inv.store(self.run_dir, state)
        journal = (self.run_dir / 'progress.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'scan ID'): self.record()
        self.assertEqual((self.run_dir / 'progress.json').read_bytes(), journal)

    def test_pending_continues_and_batch_answers_bind_to_the_slot(self):
        r = self.record(gallery=[]); self.assertEqual((r['status'], r['name']), ('pending', ''))
        self.assertEqual(self.record(gallery=[]), r)
        detail = 'details/1796067494486376500-open-321.jpg'
        shutil.copyfile(FULL / detail, self.run_dir / detail)
        self.record(slot=321, col=0, detail=detail)
        links = inv.questions(self.run_dir, self.queue)
        self.assertEqual(set(links), {'320', '321'})
        self.assertEqual(inv.questions(self.run_dir, self.queue), links)
        self.assertEqual(len(inv.review_queue.sheet(self.queue)), 2)
        self.assertFalse((self.run_dir / 'review').exists())
        key = links['321'].split('?id=')[1]
        self.assertEqual(inv.review_queue.item(self.queue, key)['slot'], '321')
        inv.review_queue.human_label(self.queue, key, {'name': 'unknown'})
        self.assertEqual(inv.answers(self.run_dir, self.queue), 0)
        inv.review_queue.human_label(self.queue, key, {'name': '第二張卡'})
        self.assertEqual(inv.answers(self.run_dir, self.queue), 1)
        self.assertEqual(inv.load(self.run_dir)['rows']['321']['name'], '第二張卡')
        self.assertEqual(inv.answers(self.run_dir, self.queue), 0)
        note = self.run_dir / 'answer.txt'; note.write_text('name=銘黃金閃・萊昂內爾\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'review-page'):
            inv.review(self.run_dir, 320, 'answer.txt', '銘黃金閃・萊昂內爾', [])
        note.write_text(f"slot=320\ndetail_sha256={r['detail_sha256']}\nname=銘黃金閃・萊昂內爾\nattribute=光\n", encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'review-page'):
            inv.review(self.run_dir, 320, 'answer.txt', '銘黃金閃・萊昂內爾', ['attribute=光'])
        inv.review_queue.human_label(self.queue, links['320'].split('?id=')[1], {'name':'銘黃金閃・萊昂內爾'})
        self.assertEqual(inv.answers(self.run_dir, self.queue), 1)
        note.write_text(f"slot=320\ndetail_sha256={r['detail_sha256']}\nattribute=光\n", encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'exact field=value'):
            inv.review(self.run_dir, 320, 'answer.txt', None, ['rarity=6'])
        inv.review(self.run_dir, 320, 'answer.txt', None, ['attribute=光'])
        r = self.record(); self.assertEqual((r['status'], r['attribute']), ('answered', '光'))
        self.assertIn('answer.txt#', r['source'])
        self.assertEqual(inv.progress(inv.load(self.run_dir))['accepted'], 2)
        note.write_text('modified', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Saved answer changed'):
            self.record()

    def test_newer_page_answers_correct_and_withdraw_an_imported_name(self):
        run, queue = self.run_dir, self.queue
        r = self.record(); url = inv.questions(run, queue)['320']; key = url.split('?id=')[1]
        save = lambda name: inv.review_queue.human_label(queue, key, {'name': name})
        def exported(dest):
            inv.export(run, run / dest, queue=queue)
            return wiki.inventory_rows(run / dest / 'inventory.csv')[0]
        first = save('First reading'); self.assertEqual(inv.answers(run, queue), 1)
        self.assertEqual(exported('first')['name'], 'First reading')
        note = run / 'level.txt'; note.write_text(f"slot=320\ndetail_sha256={r['detail_sha256']}\nlevel=2\n", encoding='utf-8')
        inv.review(run, 320, note.name, None, ['level=2'])
        correction = save('Corrected name')
        original = inv.load(run)
        for change in ({'slot':'319'}, {'detail_sha256':'0'*64}):
            state = inv.load(run); state['rows']['320'].update(change); inv.store(run, state)
            before = (run/'progress.json').read_bytes()
            with self.assertRaises(ValueError): inv.answers(run, queue)
            self.assertEqual((run/'progress.json').read_bytes(), before); inv.store(run, original)
        self.assertEqual(inv.answers(run, queue), 1)
        fixed = exported('corrected'); self.assertEqual((fixed['status'], fixed['name'], fixed['level']), ('answered', 'Corrected name', '2'))
        self.assertIn(correction['time'], fixed['source']); self.assertIn('level.txt#', fixed['source'])
        self.assertEqual(inv.answers(run, queue), 0)
        save('unknown'); self.assertEqual(inv.answers(run, queue), 1)
        withdrawn = exported('withdrawn'); self.assertEqual((withdrawn['status'], withdrawn['name']), ('pending', ''))
        self.assertEqual(wiki.accepted(run/'withdrawn/inventory.csv'), [])
        self.assertEqual(inv.progress(inv.load(run))['questions'], {'320':url})
        self.assertEqual(inv.answers(run, queue), 0)
        before = (run/'progress.json').read_bytes()
        inv.review_queue.change(queue, lambda rows: rows.update({key:first}))
        with self.assertRaises(ValueError): inv.answers(run, queue)
        self.assertEqual((run/'progress.json').read_bytes(), before)
        save('Confirmed again'); self.assertEqual(inv.answers(run, queue), 1)
        self.assertEqual(exported('reconfirmed')['name'], 'Confirmed again')

    def test_unknown_answer_cannot_confirm_a_copy_or_select_a_leader(self):
        self.record(gallery=[]); inv.questions(self.run_dir, self.queue)
        r = self.record(gallery=[])
        journal = self.run_dir / 'progress.json'; before = journal.read_bytes()
        note = self.run_dir / 'cannot-identify.txt'
        for name in ('unknown', '  UnKnOwN  ', 'ＵＮＫＮＯＷＮ'):
            note.write_text(f"slot=320\ndetail_sha256={r['detail_sha256']}\nname={name}\n", encoding='utf-8')
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'review-page'):
                inv.review(self.run_dir, 320, note.name, name, [])
            self.assertEqual(journal.read_bytes(), before)
        self.assertEqual(inv.progress(inv.load(self.run_dir))['accepted'], 0)
        dest = self.run_dir / 'published'; inv.export(self.run_dir, dest)
        path = dest / 'inventory.csv'
        self.assertEqual(wiki.inventory_rows(path)[0]['status'], 'pending')
        self.assertEqual(wiki.inventory_rows(path)[0]['name'], '')
        # Old CSVs can contain answered=unknown. Give the pool five other eligible cards.
        other = [dict(snapshot=r['snapshot'], slot=str(i), status='agreed', name='card'+str(i),
                      attack='2000', hp='1000', race='神族', scan_id=inv.load(self.run_dir)['scan_id']) for i in range(1, 6)]
        legacy = dict(wiki.inventory_rows(path)[0], status='answered', name='unknown')
        mixed = self.run_dir / 'old.csv'
        with mixed.open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, inv.FIELDS); w.writeheader(); w.writerows([legacy, *other])
        with patch.object(wiki, 'wiki_for', side_effect=FileNotFoundError) as lookups:
            text, missing = wiki.render(mixed, self.run_dir, False)
        self.assertEqual(missing, 6); self.assertIn('Unresolved slots: 320', text)
        self.assertEqual({c.args[0] for c in lookups.call_args_list}, {row['name'] for row in other})
        rows = wiki.accepted(mixed)
        self.assertIsNone(teams.candidate(rows, 'demo', leader_slot=320))
        self.assertNotIn('unknown', [s['name'] for s in teams.candidate(rows, 'demo')['slots']])
        self.assertIsNone(teams.candidate([legacy, *other], 'demo', leader_slot=320))
        # Reopen an old journal without modifying it. A later, specific name can resolve it.
        state = inv.load(self.run_dir); state['rows']['320'].update(status='answered', name='unknown')
        inv.store(self.run_dir, state); old_bytes = journal.read_bytes()
        reopened = inv.load(self.run_dir)
        self.assertEqual(inv.progress(reopened)['questions'], {'320': r['question']})
        self.assertEqual(inv.progress(reopened)['accepted'], 0); self.assertEqual(journal.read_bytes(), old_bytes)
        name = self.gallery[0]['name']
        note.write_text(f"slot=320\ndetail_sha256={r['detail_sha256']}\nname={name}\n", encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'review-page'):
            inv.review(self.run_dir, 320, note.name, name, [])
        # Old 'question' checkpoints must still consume a bound answer through the page.
        inv.review_queue.human_label(self.queue, r['review_id'], {'name':name})
        self.assertEqual(inv.answers(self.run_dir, self.queue), 1)
        self.assertEqual(inv.progress(inv.load(self.run_dir))['accepted'], 1)

    def test_legacy_link_to_page_to_checkpoint(self):
        from threading import Thread
        from urllib.parse import urlencode,urlsplit
        from http.client import HTTPConnection
        import review_ui as ui
        self.record(); run=self.run_dir; local=run/'review'
        with patch.object(inv.ask_user.screen,'engine',return_value=None), patch.object(inv.ask_user,'label_detail',return_value={'ocr_name':None}):
            md,[key]=inv.ask_user.ask(run,['4,4'],card=True,image=GRID,detail=DETAIL,slot='320',center_y=1387,layout='popup',review=local)
        state=inv.load(run); state['rows']['320'].update(status='question',question=md.relative_to(run).as_posix()); inv.store(run,state)
        with patch.object(inv,'retry_identity',side_effect=lambda run,r,*_:r): links=inv.questions(run,self.queue)
        url=links['320']; self.assertIn(url,md.read_text(encoding='utf-8')); self.assertIn(key,inv.review_queue.sheet(self.queue))
        h=ui.server(0,self.queue,run); t=Thread(target=h.serve_forever,daemon=True); t.start()
        try:
            c=HTTPConnection(*h.server_address); c.request('GET','/?'+urlsplit(url).query); resp=c.getresponse()
            self.assertEqual(resp.status,200); self.assertIn(b'name="name"',resp.read()); c.close()
            c=HTTPConnection(*h.server_address); c.request('POST','/save',urlencode(dict(token=h.token,id=key,name='頁面確認')),
                                                         {'Content-Type':'application/x-www-form-urlencoded'})
            resp=c.getresponse(); self.assertEqual(resp.status,303); resp.read(); c.close()
        finally: h.shutdown(); t.join(); h.server_close()
        original=inv.load(run)
        for change in ({'slot':'319'},{'detail_sha256':'0'*64}):
            state=inv.load(run); state['rows']['320'].update(change); inv.store(run,state)
            before=(run/'progress.json').read_bytes()
            with self.assertRaises(ValueError): inv.answers(run,self.queue)
            self.assertEqual((run/'progress.json').read_bytes(),before); inv.store(run,original)
        self.assertEqual(inv.answers(run,self.queue),1)
        self.assertEqual(inv.load(run)['rows']['320']['name'],'頁面確認')

    def test_conflicting_match_and_wrong_card_form(self):
        g = [dict(self.gallery[0], name='銘黃金閃・萊昂內爾+')]
        self.assertEqual(self.record(gallery=g)['status'], 'pending')

    def test_same_physical_cell_and_renamed_pair_cannot_be_two_slots(self):
        self.record()
        checkpoint = self.run_dir / 'progress.json'; before = checkpoint.read_bytes()
        shutil.copyfile(self.run_dir / DETAIL, self.run_dir / 'renamed.jpg')
        shutil.copyfile(self.run_dir / GRID, self.run_dir / 'renamed-grid.png')
        for row, y, detail in ((4, 1388, 'renamed.jpg'), (3, 1178, 'renamed.jpg'),
                               (4, 1388, 'unused-detail.png'), (3, 1388, 'unused-detail.png')):
            with self.subTest(row=row, y=y, detail=detail):
                shutil.copyfile(OTHER / 'd01-after.png', self.run_dir / 'unused-detail.png')
                with self.assertRaises(ValueError):
                    self.record(slot=325, grid='renamed-grid.png', detail=detail, row=row, y=y)
                self.assertEqual(checkpoint.read_bytes(), before)

    def test_bad_detail_or_layout_does_not_reserve_next_slot(self):
        self.record(); checkpoint = self.run_dir / 'progress.json'; before = checkpoint.read_bytes()
        grid, detail = '019.png', 'details/1796067494486376500-open-321.jpg'
        for f in (grid, detail): shutil.copyfile(FULL / f, self.run_dir / f)
        (self.run_dir / 'bad.png').write_bytes(b'not an image')
        args = dict(run=self.run_dir, slot=321, grid=grid, col=0, row=2, y=912, reader=self.reader,
                    gallery=[dict(self.gallery[0], vector=inv.match_portrait.vector(
                        inv.portraits.portrait(inv.screen.read_frame(FULL / grid), 0, 2, 912)))])
        with patch.object(inv.ask_user, 'ask', side_effect=AssertionError('Wrong screens are not name questions')):
            for bad, layout in [(GRID, 'popup'), ('bad.png', 'popup'), (detail, 'detail')]:
                with self.subTest(detail=bad, layout=layout), self.assertRaises(ValueError):
                    inv.record(**args, detail=bad, layout=layout)
                self.assertEqual(checkpoint.read_bytes(), before)
            self.assertEqual(inv.record(**args, detail=detail, layout='popup')['status'], 'pending')
        self.assertEqual(set(inv.load(self.run_dir)['rows']), {'320', '321'})

    def test_multi_slot_and_repeated_note_fields_refused_without_writes(self):
        r = self.record(gallery=[]); key = inv.questions(self.run_dir,self.queue)['320'].split('?id=')[1]
        inv.review_queue.human_label(self.queue,key,{'name':'頁面確認'})
        self.assertEqual(inv.answers(self.run_dir,self.queue),1)
        checkpoint = self.run_dir / 'progress.json'; before = checkpoint.read_bytes()
        binding = f"slot=320\ndetail_sha256={r['detail_sha256']}\n"
        complete = binding + 'rarity=6\n'
        note = self.run_dir / 'mixed.txt'
        for extra in ('slot=1\ndetail_sha256=' + '0'*64 + '\nname=another card\n', 'slot=320\n',
                      f"detail_sha256={r['detail_sha256']}\n", 'name=another card\n', 'rarity=7\n', 'rarity=6\n'):
            note.write_text(complete + extra, encoding='utf-8')
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                inv.review(self.run_dir, 320, 'mixed.txt', None, ['rarity=6'])
            self.assertEqual(checkpoint.read_bytes(), before)

    def test_export_refuses_another_scan_with_same_basename(self):
        self.record(); dest = self.run_dir.parent / 'published'; inv.export(self.run_dir, dest)
        target = dest / 'inventory.csv'; before = target.read_bytes()
        other = self.run_dir.parent / 'branch' / self.run_dir.name
        other.mkdir(parents=True); (other / 'details').mkdir()
        for f in (GRID, DETAIL): shutil.copyfile(FULL / f, other / f)
        self.record(run=other)
        with self.assertRaises(ValueError): inv.export(other, dest)
        self.assertEqual(target.read_bytes(), before)
        self.assertNotEqual(inv.load(other)['scan_id'], inv.load(self.run_dir)['scan_id'])
        inv.export(self.run_dir, dest); self.assertEqual(target.read_bytes(), before)

    def test_export_refuses_missing_or_changed_published_evidence(self):
        self.record(); grid, detail = '019.png', 'details/1796067494486376500-open-321.jpg'
        for f in (grid, detail): shutil.copyfile(FULL / f, self.run_dir / f)
        self.record(slot=321, grid=grid, detail=detail, col=0, row=2, y=912)
        dest = self.run_dir / 'published'; inv.export(self.run_dir, dest)
        target = dest / 'inventory.csv'; before = target.read_bytes()
        state = inv.load(self.run_dir); row = state['rows'].pop('320'); inv.store(self.run_dir, state)
        with self.assertRaises(ValueError): inv.export(self.run_dir, dest)
        self.assertEqual(target.read_bytes(), before)
        state['rows']['320'] = row
        row.update(detail=detail, detail_sha256=inv.digest((FULL / detail).read_bytes())); inv.store(self.run_dir, state)
        with self.assertRaises(ValueError): inv.export(self.run_dir, dest)
        self.assertEqual(target.read_bytes(), before)

    def test_anchor_and_slot_guards(self):
        self.record()
        state = inv.load(self.run_dir); state['anchor'][0] = '903/905'; inv.store(self.run_dir, state)
        with self.assertRaisesRegex(ValueError, 'sort order changed'):
            self.record(slot=319, col=3)
        with self.assertRaisesRegex(ValueError, 'Wrong column'):
            self.record(slot=319)
        with self.assertRaisesRegex(ValueError, 'clipped'):
            self.record(slot=319, col=3, y=300)

    def test_pinned_capture_only(self):
        import drag
        from subprocess import CompletedProcess
        self.assertTrue((FULL / GRID).read_bytes().startswith(b'\x89PNG'))
        for serial,transport,usb_selector,code,allowed in (
                ('TEST-USB', b'usb:1-2', b'', 0, True), ('TEST-USB', b'192.0.2.1:5555', b'TEST-USB', 0, False),
                ('TEST-USB', b'unknown', b'TEST-USB\r\n', 0, True), ('TEST-USB', b'unknown', b'OTHER', 0, False),
                ('TEST-USB', b'unknown', b'TEST-USB', 1, False), ('192.0.2.1:5555', b'unknown', b'192.0.2.1:5555', 0, False)):
            cmds = []
            def selector(argv, **kw):
                self.assertEqual(argv, ['adb','-d','get-serialno']); self.assertEqual(transport,b'unknown'); self.assertNotIn(':',serial)
                return CompletedProcess(argv,code,stdout=usb_selector)
            def command(argv, **kw):
                self.assertEqual(argv[:3], ['adb', '-s', serial]); cmds.append(argv[3:])
                if argv[3:] == ['get-devpath']: return transport
                if argv[3:] == ['exec-out', 'screencap', '-p']: return (FULL / GRID).read_bytes()
                self.fail('Unexpected ADB command')
            with patch.dict('os.environ', TOS_SERIAL=serial), patch.object(inv.subprocess, 'check_output', command), patch.object(inv.subprocess, 'run', selector), patch.object(drag, 'capture_ready') as ready:
                out = self.run_dir / 'capture.png'; out.unlink(missing_ok=True)
                if allowed:
                    inv.capture(out); self.assertEqual(out.read_bytes(), (FULL / GRID).read_bytes())
                    ready.assert_called_once_with(['adb', '-s', 'TEST-USB'])
                    with self.assertRaises(FileExistsError): inv.capture(out)
                else:
                    with self.assertRaisesRegex(ValueError, 'not USB'): inv.capture(out)
                    ready.assert_not_called(); self.assertEqual(cmds, [['get-devpath']])


class References(unittest.TestCase):
    def wiki_inputs(self, structured=True):
        # Rebuild the two table headings around the archived text; these captures lack HTML.
        folder = ARCH / 'drops-20261204-0128'; name = '銀曉信徒'
        def extract(file):
            return (folder / file).read_text(encoding='utf-8').split('## ' + name + '\n')[1].split('\n')[0]
        a = dict(title=name, pageid=549)
        text = extract('wiki-stats.txt')
        if structured:
            prefix, rest = text.split('主動技 名稱', 1)
            active, rest = rest.split('隊長技 名稱', 1)
            leader, tail = rest.split('來源 友情', 1)
            text = (prefix + '<table><tr><th>主動技 名稱</th><td>' + active + '</td></tr>'
                    + '<tr><th>隊長技 名稱</th><td>' + leader + '</td></tr></table> 來源 友情 ' + tail)
        return name, {'parse': dict(a, wikitext={'*': extract('wiki-cards.txt')})}, {'parse': dict(a, text={'*': '<div>' + text + '</div>'})}

    def test_wiki_template_series_skill_cd_and_id(self):
        name, raw, html = self.wiki_inputs(); data = wiki.card_page(name, raw, html, {549})
        self.assertEqual((data['id'], data['attribute'], data['rarity'], data['race'], data['series']), (549, '光', '3', '人類', '異神使徒'))
        self.assertIn('聖之力', data['leader']); self.assertIn('橫掃攻擊', data['active'])
        self.assertIn('最小CD 5', data['active']); self.assertEqual(data['team'], '')
        with self.assertRaisesRegex(ValueError, 'number'): wiki.card_page(name, raw, html, {550})
        with self.assertRaisesRegex(ValueError, 'Different card page'): wiki.card_page(name + '+', raw, html, set())
        raw['parse']['wikitext']['*'] = '{{550|圖鑑}}'
        with self.assertRaisesRegex(ValueError, 'number'): wiki.card_page(name, raw, html, set())

    def test_multiple_actives_and_team_condition_are_not_combined(self):
        name, raw, html = self.wiki_inputs()
        text = html['parse']['text']['*'].replace('<tr><th>隊長技', '<tr><th>主動技 二 名稱</th><td>測試技能 初始CD 9 效果 測試</td></tr><tr><th>隊長技')
        html['parse']['text']['*'] = text.replace('</table>', '<tr><th>隊伍技能</th><td>條件 全隊為龍類 效果 測試</td></tr></table>')
        entry = wiki.card_page(name, raw, html, {549})
        self.assertIn(' / 測試技能 初始CD 9', entry['active'])
        self.assertIn('全隊為龍類', entry['team']); self.assertNotIn('全隊為龍類', entry['leader'])

    def render_case(self, card, rows):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); path = root / 'inventory.csv'
            with path.open('w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, inv.FIELDS); writer.writeheader(); writer.writerows(rows)
            output = root / 'glossary.md'
            with patch.object(sys, 'argv', ['glossary.py', str(path), str(root), str(output)]), patch.object(wiki, 'wiki_for', return_value=card) as api:
                rc = wiki.main()
            return output.read_text(encoding='utf-8'), rc, api.call_count

    def skill_case(self, leader_effect, second, suffix=''):
        name, raw, html = self.wiki_inputs(structured=False); table = html['parse']['text']
        prefix = table['*'].split('主動技 名稱')[0]
        table['*'] = prefix + ('<table><tr><th>主動技 名稱</th><td>甲 初始CD 10 效果 測試</td></tr>'
                               f'<tr><th>主動技 二 名稱</th><td>乙 {second}</td></tr>'
                               f'<tr><th>隊長技 名稱</th><td>聖之力 效果 {leader_effect}攻擊力 1.5 倍{suffix}</td></tr>'
                               '<tr><th>隊伍技能</th><td>條件 全隊為龍類</td></tr></table> 來源 友情</div>')
        result = wiki.card_page(name, raw, html, {549})
        return self.render_case(result, [dict(snapshot='example', slot=1, name=name, status='agreed', card_id=549)])

    def test_inline_skill_link_does_not_end_leader_effect(self):
        suffix = '；若未發動 <a href="/wiki/test">主動技能</a> 則此加成不適用。'
        text, rc, _ = self.skill_case('光屬性 ', '初始CD 8 效果 控制', suffix)
        leader = next(line for line in text.splitlines() if line.startswith('- Leader:'))
        self.assertIn('攻擊力 1.5 倍', leader)
        self.assertIn('若未發動 主動技能 則此加成不適用', leader)
        self.assertNotIn('條件 全隊為龍類', leader); self.assertEqual(rc, 0)

    def test_skill_without_table_headings_requires_review(self):
        name, raw, html = self.wiki_inputs(structured=False)
        html['parse']['text']['*'] = html['parse']['text']['*'].replace('1.5 倍 來源', '1.5 倍 但未發動 <a>主動技能</a> 時無效 來源')
        with tempfile.TemporaryDirectory() as tmp, patch.object(wiki, 'request', side_effect=[raw, html]):
            root = Path(tmp); path = root / 'inventory.csv'
            with path.open('w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, inv.FIELDS); w.writeheader(); w.writerow(dict(snapshot='test', slot=1, status='agreed', name=name))
            text, missing = wiki.render(path, root, True)
            self.assertEqual(missing, 1); self.assertIn('No recognized wiki skill table headings', text)
            self.assertNotIn('1.5 倍', text)

    def test_skill_icon_restriction_or_incomplete_effect(self):
        text, rc, _ = self.skill_case('<img alt="光屬性" src="light.png">', '初始CD 8 效果 測試')
        self.assertIn('光屬性 攻擊力', text); self.assertEqual(rc, 0)
        for icon in ('<img src="x.png">', '<img alt="File:icon.png">'):
            with self.subTest(icon=icon):
                text, rc, _ = self.skill_case(icon, '初始CD 8 效果 測試')
                self.assertEqual(rc, 2); self.assertIn('unknown icon', text)

    def test_each_active_needs_its_own_numeric_cd(self):
        for second in ('效果 未知', '初始CD ? 效果 CD 2', '效果 減少 CD 3'):
            with self.subTest(second=second):
                text, rc, _ = self.skill_case('光屬性 ', second)
                self.assertEqual(rc, 2); self.assertRegex(text, r'乙[^\n]*CD unknown')
                self.assertNotRegex(text, r'甲[^/]*CD unknown')

    def test_question_only_and_mixed_glossary_keep_unresolved_slots(self):
        rows = [dict(snapshot='my-scan', slot=7, status='question', portrait_name='DoNotPublish'),
                dict(snapshot='my-scan', slot=2, status='question', ocr_name='DoNotPublish')]
        text, rc, calls = self.render_case(None, rows)
        self.assertEqual((rc, calls), (2, 0)); self.assertIn('Snapshot: my-scan', text)
        self.assertIn('Unresolved slots: 2, 7', text); self.assertNotIn('DoNotPublish', text)
        name, raw, html = self.wiki_inputs()
        html['parse']['text']['*'] = html['parse']['text']['*'].replace('</table>', '<tr><th>隊伍技能</th><td>條件 全隊為龍類</td></tr></table>')
        card = wiki.card_page(name, raw, html, {549})
        text, rc, calls = self.render_case(card, rows + [dict(snapshot='my-scan', slot=3, status='agreed', name=name, card_id=549)])
        self.assertEqual((rc, calls), (2, 1)); self.assertIn('Unresolved slots: 2, 7', text); self.assertIn('## ' + name, text)

    def test_cache_is_offline_by_default(self):
        name, raw, html = self.wiki_inputs()
        with tempfile.TemporaryDirectory() as t, patch.object(wiki, 'request', side_effect=[raw, html]) as api:
            cache = Path(t)
            with self.assertRaises(FileNotFoundError): wiki.wiki_for(name, {549}, cache)
            api.assert_not_called()
            result = wiki.wiki_for(name, {549}, cache, True)
            self.assertEqual(wiki.wiki_for(name, {549}, cache), result); self.assertEqual(api.call_count, 2)
            api.side_effect = [raw, html]
            with self.assertRaisesRegex(ValueError, 'number'):
                wiki.wiki_for(name, {550}, cache, True)
            self.assertEqual(len(list(cache.glob('*-review-*.json'))), 1)
            self.assertEqual(wiki.wiki_for(name, {549}, cache), result)

    def test_team_screen_and_candidates(self):
        s = teams.team_screen(ARCH / 'nav-1796035058-team.jpg', inv.screen.engine())
        self.assertEqual((s['team'], s['hp'], s['recovery']), ('1-1', '12926', '5678'))
        self.assertEqual([r['cd'] for r in s['slots']], list('67655'))
        self.assertTrue(all(r['name'] is None for r in s['slots']))
        rows = [dict(snapshot='test', slot=str(i), status='agreed', name='member' + str(i), race='龍類' if i != 5 else '神族',
                     hp='123', attack=str(i * 10), recovery='5') for i in range(1, 7)]
        roster = teams.candidate(rows, 'demo')
        self.assertEqual((roster['base_attack'], roster['base_hp'], roster['base_recovery']), (150, 615, 25))
        self.assertIsNone(teams.candidate(rows, 'demo', leader_slot=999))
        self.assertEqual(teams.candidate(rows, 'demo', leader_slot=6)['slots'][0]['slot'], '6')
        self.assertEqual(len({r['slot'] for r in roster['slots']}), 5)
        self.assertIsNone(teams.candidate(rows, 'dragon')); self.assertIsNone(teams.candidate(rows[:4], 'demo'))
        dragon = dict(rows[0], slot='999', name='卿雲護庇・蒼璧', race='龍類')
        roster = teams.candidate([*rows, dragon], 'dragon')
        self.assertEqual(roster['slots'][0]['slot'], '999')
        self.assertTrue(all(r['name'] != 'member5' for r in roster['slots']))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); unittest.main()
