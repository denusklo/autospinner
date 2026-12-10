"""Exercise the number-first scan with saved images and a private wiki cache."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import numpy as np

import glossary as wiki
import inventory as inv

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
SLOT1 = ARCH / 'cards-20261206-142416'
# Test response only. The saved detail shows six marks. The archive has no wiki response for 2704.
TABLE = '名稱 假面騎士Decade 屬性 暗 編號 2704 稀有 6★ 空間 14 種族 人類 系列 假面騎士'


def rendered(text):
    return {'parse': {'text': {'*': '<table><tr>' + ''.join('<td>' + t + '</td>' for t in text.split()) + '</tr></table>'}}}


class Numbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = inv.screen.engine()

    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.run_dir = Path(temp.name) / 'scan'; self.run_dir.mkdir()
        self.cache = self.run_dir.parent / 'wiki-by-number'

    def test_numbered_slot1_with_empty_gallery_and_reused_cache(self):
        for f in ('0001-grid.png', '0001-detail.png'):
            shutil.copyfile(SLOT1 / f, self.run_dir / f)
        args = (self.run_dir, 1, '0001-grid.png', '0001-detail.png', 0, 0, None, 'detail', self.reader)
        with patch.object(wiki, 'request_url', return_value=rendered(TABLE)) as api:
            r = inv.record(*args, cache=self.cache)
            self.assertEqual((r['status'], r['card_id'], r['ocr_name']), ('pending', 2704, '假面士Decade'))
            self.assertEqual(inv.progress(inv.load(self.run_dir))['next_unscanned'], 2)
            api.assert_not_called()
            r = inv.record(*args, cache=self.cache, fetch=True)
            self.assertEqual(parse_qs(urlsplit(api.call_args.args[0]).query)['text'], ['{{2704|圖鑑}}'])
            self.assertEqual((r['status'], r['name'], r['attribute'], r['race'], r['rarity'], r['portrait_name']),
                             ('agreed', '假面騎士Decade', '暗', '人類', '6', ''))
            self.assertEqual((r['level'], r['hp']), ('99 MAX', '2914'))
            self.assertEqual(wiki.wiki_for_number(2704, self.cache, True)['name'], r['name'])
            api.assert_called_once()
        self.assertEqual(inv.questions(self.run_dir, self.run_dir.parent / 'review'), {})
        dest = self.run_dir / 'export'; inv.export(self.run_dir, dest)
        self.assertEqual([row['name'] for row in wiki.accepted(dest / 'inventory.csv')], [r['name']])

    def agreed_slot(self):
        for f in ('0001-grid.png', '0001-detail.png'):
            shutil.copyfile(SLOT1 / f, self.run_dir / f)
        with patch.object(wiki, 'request_url', return_value=rendered(TABLE)):
            r = inv.record(self.run_dir, 1, '0001-grid.png', '0001-detail.png', 0, 0, None, 'detail',
                           self.reader, cache=self.cache, fetch=True)
        self.assertEqual(r['status'], 'agreed')
        return r

    def number_note(self, number):
        detail = inv.load(self.run_dir)['rows']['1']['detail_sha256']
        note = self.run_dir / 'number.txt'
        note.write_text(f'slot=1\ndetail_sha256={detail}\ncard_id={number}\n', encoding='utf-8')
        return note

    def test_agreed_number_conflict_returns_to_page_review(self):
        run = self.run_dir; queue = run.parent / 'review'; r = self.agreed_slot()
        other = (ARCH / 'drops-20261204-0128/wiki-stats.txt').read_text(encoding='utf-8').split('## 貝貝豬\n')[1].splitlines()[0]
        with patch.object(wiki, 'request_url', return_value=rendered(other)):
            self.assertEqual(wiki.wiki_for_number(2372, self.cache, True)['race'], '強化素材')
        inv.export(run, run / 'first', queue=queue); first = (run / 'first/inventory.csv').read_bytes()
        note = self.number_note(2372)
        with patch.object(wiki, 'request_url', side_effect=AssertionError('Offline review')):
            inv.review(run, 1, note.name, None, ['card_id=2372'], cache=self.cache)
            inv.export(run, run / 'pending', queue=queue)
            row, = wiki.inventory_rows(run / 'pending/inventory.csv')
            self.assertEqual(tuple(row[k] for k in ('status', 'name', 'card_id', 'race', 'attribute', 'rarity')),
                             ('pending', '', '', '', '', ''))
            self.assertEqual(row['source'], note.name + '#' + inv.digest(note.read_bytes()))
            state = inv.load(run)['rows']['1']
            self.assertEqual(state['ocr_card_id'], 2704)
            self.assertEqual(state['review_notes'], [[note.name, inv.digest(note.read_bytes())]])
            key = inv.questions(run, queue, cache=self.cache)['1'].split('?id=')[1]
            self.assertEqual(inv.answers(run, queue, cache=self.cache), 0)
            inv.review_queue.human_label(queue, key, {'name': '貝貝豬'})
            self.assertEqual(inv.answers(run, queue, cache=self.cache), 1)
            inv.export(run, run / 'answered', queue=queue)
        row, = wiki.accepted(run / 'answered/inventory.csv')
        self.assertEqual(tuple(row[k] for k in ('name', 'card_id', 'race', 'attribute', 'rarity')),
                         ('貝貝豬', '2372', '', '', '5'))
        self.assertIn(note.name + '#' + inv.digest(note.read_bytes()), row['source'])
        self.assertNotIn(r['source'], row['source'])
        self.assertEqual((run / 'first/inventory.csv').read_bytes(), first)

    def test_old_agreed_number_note_blocks_export_before_writes(self):
        run = self.run_dir; self.agreed_slot(); note = self.number_note(2372)
        state = inv.load(run); r = state['rows']['1']; checksum = inv.digest(note.read_bytes())
        r.update(ocr_card_id=2704, card_id='2372', review_notes=[[note.name, checksum]])
        r['source'] += '; ' + note.name + '#' + checksum
        inv.store(run, state); journal = (run / 'progress.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'number note'):
            inv.export(run, run / 'unsafe', queue=run.parent / 'review')
        self.assertFalse((run / 'unsafe').exists()); self.assertEqual((run / 'progress.json').read_bytes(), journal)

    def test_batch_rechecks_legacy_slot_before_publishing(self):
        # Build a legacy checkpoint from the saved images, not from the active scan journal.
        grid, detail = '0001-grid.png', '0001-detail.png'
        for name in (grid, detail): shutil.copyfile(SLOT1 / name, self.run_dir / name)
        inv.record(self.run_dir, 1, grid, detail, 0, 0, None, 'detail', self.reader, cache=self.cache)
        state = inv.load(self.run_dir)
        state['rows']['1'].update(status='question', card_id=111, question='review/questions/question-e4056c0b2623166cadf56ecc.md')
        inv.store(self.run_dir, state)
        with patch.object(wiki, 'request_url', return_value=rendered(TABLE)) as api:
            self.assertEqual(inv.questions(self.run_dir, self.run_dir.parent / 'review', cache=self.cache, fetch=True), {})
            self.assertEqual(parse_qs(urlsplit(api.call_args.args[0]).query)['text'], ['{{2704|圖鑑}}'])
        self.assertEqual(inv.load(self.run_dir)['rows']['1']['name'], '假面騎士Decade')
        self.assertFalse((self.run_dir.parent / 'review').exists())

    def test_bad_wiki_entries_and_disagreements_stay_pending(self):
        values = dict(card_id=2704, ocr_name='假面士Decade', race='人類', attribute='暗')
        for text in (TABLE.replace('2704', '2705'), TABLE + ' ' + TABLE, 'No. 2704'):
            with self.subTest(text=text), patch.object(wiki, 'request_url', return_value=rendered(text)):
                self.assertFalse(inv.identify(values, self.cache, True)[0]); self.assertFalse(self.cache.exists())
        for raw in ({'error': 'missing'}, None, [], {'parse': {'text': {'*': '<p>' + TABLE + '</p>'}}}):
            with patch.object(wiki, 'request_url', return_value=raw):
                self.assertFalse(inv.identify(values, self.cache, True)[0])
        with patch.object(wiki, 'request_url', side_effect=TimeoutError):
            self.assertFalse(inv.identify(values, self.cache, True)[0])
        with patch.object(wiki, 'request_url', return_value=rendered(TABLE)):
            wiki.wiki_for_number(2704, self.cache, True)
        # A clear contradiction stays pending (46b: the number is the identity, the rest are cross-checks).
        for key, v in [('ocr_name', '不相干'), ('attribute', '火'), ('race', '魔族'), ('rarity', '5')]:
            with self.subTest(field=key, value=v):
                self.assertFalse(inv.identify(dict(values, **{key: v}), self.cache, False)[0])
        # Unreadable or fuzzy readings never block.
        for key, v, rule in [('ocr_name', '', 'number only'), ('ocr_name', '假面騎士Decade2', 'fuzzy name'),
                             ('ocr_name', '假面騎士Decade+', 'fuzzy name'), ('attribute', '', 'fuzzy name'),
                             ('race', '', 'fuzzy name'), ('rarity', '', 'fuzzy name')]:
            with self.subTest(field=key, value=v):
                accepted, _ = inv.identify(dict(values, **{key: v}), self.cache, False)
                self.assertEqual(accepted['name'], '假面騎士Decade')
                self.assertEqual(accepted['match_rule'], rule)
        for v in ('', None, '27O4', '2704/5', '0', '-1', '2704000', '../2704'):
            with self.subTest(number=v), patch.object(wiki, 'request_url', side_effect=AssertionError):
                self.assertEqual(inv.identify(dict(values, card_id=v), self.cache, True)[1], 'Unreadable card number.')
        path = self.cache / '2704.json'; packet = json.loads(path.read_bytes())
        packet['identity'] = packet['identity'].replace('2704', '2705'); path.write_text(json.dumps(packet))
        self.assertFalse(inv.identify(values, self.cache, False)[0])

    def test_page_answer_cannot_confirm_a_conflicting_number(self):
        for f in ('0001-grid.png', '0001-detail.png'):
            shutil.copyfile(SLOT1 / f, self.run_dir / f)
        queue = self.run_dir.parent / 'review'
        with patch.object(wiki, 'request_url', return_value=rendered(TABLE.replace('假面騎士Decade', '另一張卡'))):
            r = inv.record(self.run_dir, 1, '0001-grid.png', '0001-detail.png', 0, 0, None, 'detail',
                           self.reader, cache=self.cache, fetch=True)
        self.assertEqual(r['status'], 'pending')
        key = inv.questions(self.run_dir, queue, cache=self.cache)['1'].split('?id=')[1]
        inv.review_queue.human_label(queue, key, {'name': '假面騎士Decade'})
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        r = inv.load(self.run_dir)['rows']['1']
        self.assertEqual((r['name'], r['card_id'], r['ocr_card_id']), ('假面騎士Decade', '', 2704))
        export = self.run_dir / 'export'; inv.export(self.run_dir, export, queue=queue)
        self.assertEqual(wiki.accepted(export / 'inventory.csv')[0]['card_id'], '')
        inv.accept_answer(r, '另一張卡', self.cache)
        self.assertEqual(r['card_id'], 2704)

    def pending_answer(self, *, first_name='假面騎士Decade', **readings):
        grid, detail = '0001-grid.png', '0001-detail.png'
        for name in (grid, detail):
            shutil.copyfile(SLOT1 / name, self.run_dir / name)
        values = inv.details(self.reader, inv.screen.read_frame(self.run_dir / detail), 'detail') | readings
        queue = self.run_dir.parent / 'review'
        with patch.object(inv, 'details', return_value=values), patch.object(wiki, 'request_url', return_value=rendered(TABLE)):
            row = inv.record(self.run_dir, 1, grid, detail, 0, 0, None, 'detail', self.reader, cache=self.cache, fetch=True)
        self.assertEqual(row['status'], 'pending')
        key = inv.questions(self.run_dir, queue, cache=self.cache)['1'].split('?id=')[1]
        inv.review_queue.human_label(queue, key, {'name': first_name})
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        return queue, key

    def assert_disputed_field(self, field, bad, other, expected):
        queue, _ = self.pending_answer(**{field: bad})
        r = inv.load(self.run_dir)['rows']['1']
        self.assertEqual((r['name'], r['card_id'], r[field], r[other]), ('假面騎士Decade', 2704, '', expected))
        status = inv.progress(inv.load(self.run_dir))
        self.assertIn(field, status['metadata_review']['1']); self.assertNotIn(other, status['metadata_review']['1'])
        dest = self.run_dir / 'export'; inv.export(self.run_dir, dest, queue=queue)
        self.assertEqual(wiki.accepted(dest / 'inventory.csv')[0][field], '')
        correction = {'race': '人類', 'attribute': '暗'}[field]
        note = self.run_dir / 'metadata.txt'; note.write_text(
            f"slot=1\ndetail_sha256={r['detail_sha256']}\n{field}={correction}\n", encoding='utf-8')
        inv.review(self.run_dir, 1, note.name, None, [f'{field}={correction}'])
        self.assertNotIn(field, inv.progress(inv.load(self.run_dir))['metadata_review'].get('1', []))
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 0)

    def test_name_answer_does_not_confirm_disputed_race(self):
        self.assert_disputed_field('race', '龍類', 'attribute', '暗')

    def test_name_answer_does_not_confirm_disputed_attribute(self):
        self.assert_disputed_field('attribute', '火', 'race', '人類')

    def assert_page_revision(self, revised):
        queue, key = self.pending_answer(ocr_name='另一個名字')
        first = self.run_dir / 'first'; inv.export(self.run_dir, first, queue=queue)
        csv_path = first / 'inventory.csv'; before = csv_path.read_bytes()
        self.assertEqual(wiki.accepted(csv_path)[0]['name'], '假面騎士Decade')
        inv.review_queue.human_label(queue, key, {'name': revised})
        second = self.run_dir / 'second'
        with self.assertRaisesRegex(ValueError, 'answers'):
            inv.export(self.run_dir, second, queue=queue)  # No explicit import since the edit.
        self.assertFalse(second.exists())
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 0)
        row = inv.load(self.run_dir)['rows']['1']
        self.assertEqual(row['review_id'], key)
        inv.export(self.run_dir, second, queue=queue)
        current = wiki.accepted(second / 'inventory.csv')
        if revised == 'unknown':
            self.assertEqual((row['status'], row['name']), ('pending', ''))
            self.assertIn('1', inv.progress(inv.load(self.run_dir))['questions'])
            self.assertFalse(current)
        else:
            self.assertEqual((row['status'], row['name']), ('answered', revised))
            self.assertEqual([(r['name'], r['card_id']) for r in current], [(revised, '')])
            self.assertEqual(set(row['metadata_review']), {'attribute', 'race'})
        self.assertEqual(csv_path.read_bytes(), before)

    def assert_note_survives(self, transition):
        queue, key = self.pending_answer(card_id='')
        r = inv.load(self.run_dir)['rows']['1']; note = self.run_dir / 'race.txt'
        note.write_text(f"slot=1\ndetail_sha256={r['detail_sha256']}\nrace=人類\n", encoding='utf-8')
        inv.review(self.run_dir, 1, note.name, None, ['race=人類'])
        if transition == 'legacy':
            state = inv.load(self.run_dir); del state['rows']['1']['metadata_review']
            state['rows']['1']['attribute'] = '火'  # A note for race does not confirm the other trait.
            inv.store(self.run_dir, state)
        elif transition == 'withdrawal':
            inv.review_queue.human_label(queue, key, {'name': 'unknown'})
            self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
            self.assertEqual(inv.load(self.run_dir)['rows']['1']['status'], 'pending')
        inv.review_queue.human_label(queue, key, {'name': r['name']})
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        dest = self.run_dir / 'resaved'; inv.export(self.run_dir, dest, queue=queue)
        current = wiki.accepted(dest / 'inventory.csv')[0]
        self.assertEqual((current['name'], current['race'], current['attribute']), (r['name'], '人類', ''))
        self.assertEqual(inv.progress(inv.load(self.run_dir))['metadata_review']['1'], ['attribute'])
        self.assertIn(note.name + '#', current['source'])

    def test_resaving_the_same_name_keeps_note_confirmed_metadata(self):
        self.assert_note_survives('resave')

    def test_legacy_reimport_keeps_only_noted_trait_without_card_id(self):
        self.assert_note_survives('legacy')

    def test_reconfirmation_keeps_slot_bound_race_note_without_card_id(self):
        self.assert_note_survives('withdrawal')

    def test_reconfirmation_after_withdrawal_blocks_stale_pending_export(self):
        queue, key = self.pending_answer(ocr_name='另一個名字')
        inv.review_queue.human_label(queue, key, {'name': 'unknown'})
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        first = self.run_dir / 'withdrawn'; inv.export(self.run_dir, first, queue=queue)
        before = (first / 'inventory.csv').read_bytes()
        inv.review_queue.human_label(queue, key, {'name': '假面騎士Decade'})
        dest = self.run_dir / 'reconfirmed'
        with self.assertRaisesRegex(ValueError, 'answers'):
            inv.export(self.run_dir, dest, queue=queue)
        self.assertFalse(dest.exists())
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        inv.export(self.run_dir, dest, queue=queue)
        restored, = wiki.accepted(dest / 'inventory.csv')
        self.assertEqual((restored['name'], restored['card_id'], restored['race'], restored['attribute']),
                         ('假面騎士Decade', '2704', '人類', '暗'))
        self.assertEqual(inv.load(self.run_dir)['rows']['1']['metadata_review'], [])
        self.assertEqual((first / 'inventory.csv').read_bytes(), before)

    def test_corrected_typo_restores_verified_fields_in_new_csv(self):
        queue, key = self.pending_answer(ocr_name='不相干', first_name='假面士Decade')
        first = self.run_dir / 'typo'; inv.export(self.run_dir, first, queue=queue)
        path = first / 'inventory.csv'; before = path.read_bytes(); typo, = wiki.accepted(path)
        self.assertEqual((typo['name'], typo['card_id'], typo['race'], typo['attribute']), ('假面士Decade', '', '', ''))
        inv.review_queue.human_label(queue, key, {'name': '假面騎士Decade'})
        with patch.object(wiki, 'request_url', side_effect=AssertionError('Page imports must stay offline')):
            self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        dest = self.run_dir / 'corrected'; inv.export(self.run_dir, dest, queue=queue)
        corrected, = wiki.accepted(dest / 'inventory.csv')
        self.assertEqual((corrected['name'], corrected['card_id'], corrected['race'], corrected['attribute']),
                         ('假面騎士Decade', '2704', '人類', '暗'))
        self.assertEqual(inv.load(self.run_dir)['rows']['1']['metadata_review'], [])
        self.assertEqual(path.read_bytes(), before)

    def test_corrected_typo_keeps_a_conflict_blank_and_preserves_noted_trait(self):
        queue, key = self.pending_answer(race='龍類', first_name='假面士Decade')
        r = inv.load(self.run_dir)['rows']['1']; note = self.run_dir / 'attribute.txt'
        note.write_text(f"slot=1\ndetail_sha256={r['detail_sha256']}\nattribute=火\n", encoding='utf-8')
        inv.review(self.run_dir, 1, note.name, None, ['attribute=火'])
        inv.review_queue.human_label(queue, key, {'name': '假面騎士Decade'})
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        dest = self.run_dir / 'with-note'; inv.export(self.run_dir, dest, queue=queue)
        corrected, = wiki.accepted(dest / 'inventory.csv')
        self.assertEqual((corrected['card_id'], corrected['race'], corrected['attribute']), ('2704', '', '火'))
        self.assertEqual(inv.load(self.run_dir)['rows']['1']['metadata_review'], ['race'])
        self.assertIn('attribute.txt#', corrected['source'])

    def test_missing_cache_refuses_saved_number_until_name_is_saved_again(self):
        queue, key = self.pending_answer(ocr_name='不相干', first_name='假面士Decade')
        name = '假面騎士Decade'
        for label, cache, expected in [('missing', self.run_dir / 'no-cache', ('', '', '')),
                                       ('available', self.cache, ('2704', '人類', '暗'))]:
            inv.review_queue.human_label(queue, key, {'name': name})
            with patch.object(wiki, 'request_url', side_effect=AssertionError('No network on reimport')):
                self.assertEqual(inv.answers(self.run_dir, queue, cache=cache), 1)
            dest = self.run_dir / label; inv.export(self.run_dir, dest, queue=queue)
            row, = wiki.accepted(dest / 'inventory.csv')
            self.assertEqual((row['card_id'], row['race'], row['attribute']), expected)

    def assert_number_note_csv(self, name, expected, unresolved, *, cached=True, race='人類', extra=()):
        run = self.run_dir
        queue, key = self.pending_answer(card_id='', first_name=name, race=race)
        if cached:
            with patch.object(wiki, 'request_url', return_value=rendered(TABLE)):
                wiki.wiki_for_number(2704, self.cache, True)
        first = run / 'before-note'; inv.export(run, first, queue=queue)
        original = (first / 'inventory.csv').read_bytes()
        page = inv.review_queue.sheet(queue)[key]
        detail = inv.load(run)['rows']['1']['detail_sha256']
        note = run / 'number.txt'; corrections = ['card_id=2704', *extra]
        note.write_text('\n'.join(['slot=1', 'detail_sha256=' + detail, *corrections]) + '\n', encoding='utf-8')
        with patch.object(wiki, 'request_url', side_effect=AssertionError('Number notes must stay offline')):
            inv.review(run, 1, note.name, None, corrections, cache=self.cache)
            dest = run / 'after-note'; inv.export(run, dest, queue=queue)  # No page save or import.
        row, = wiki.accepted(dest / 'inventory.csv')
        self.assertEqual((row['name'], row['card_id'], row['race'], row['attribute']), (name, *expected))
        state = inv.load(run)['rows']['1']
        self.assertEqual(state['metadata_review'], unresolved)
        self.assertEqual((state['ocr_card_id'], state['ocr_race'], state['ocr_attribute']), ('', race, '暗'))
        checksum = inv.digest(note.read_bytes())
        self.assertEqual(state['review_notes'], [[note.name, checksum]])
        self.assertIn(note.name + '#' + checksum, row['source'])
        self.assertEqual(inv.review_queue.sheet(queue)[key], page)
        self.assertEqual((first / 'inventory.csv').read_bytes(), original)

    def test_number_note_after_matching_page_name_restores_traits_immediately(self):
        self.assert_number_note_csv('假面騎士Decade', ('2704', '人類', '暗'), [])

    def test_number_note_after_page_typo_cannot_confirm_id(self):
        self.assert_number_note_csv('假面士Decade', ('', '', ''), ['race', 'attribute'])

    def test_export_refuses_a_number_note_saved_by_the_old_review_command(self):
        run = self.run_dir
        queue, _ = self.pending_answer(card_id='', first_name='假面士Decade')
        with patch.object(wiki, 'request_url', return_value=rendered(TABLE)):
            wiki.wiki_for_number(2704, self.cache, True)
        state = inv.load(run); r = state['rows']['1']; note = run / 'old-number.txt'
        note.write_text(f"slot=1\ndetail_sha256={r['detail_sha256']}\ncard_id=2704\n", encoding='utf-8')
        checksum = inv.digest(note.read_bytes())
        r.update(card_id='2704', review_notes=[[note.name, checksum]])  # Old review wrote the ID directly.
        r['source'] += '; ' + note.name + '#' + checksum
        inv.store(run, state)
        dest = run / 'export'; journal = (run / 'progress.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'number note'):
            inv.export(run, dest, queue=queue)
        self.assertFalse(dest.exists()); self.assertEqual((run / 'progress.json').read_bytes(), journal)
        inv.review(run, 1, note.name, None, ['card_id=2704'], cache=self.cache)
        inv.export(run, dest, queue=queue)
        row, = wiki.accepted(dest / 'inventory.csv')
        self.assertEqual((row['name'], row['card_id'], row['race'], row['attribute']), ('假面士Decade', '', '', ''))

    def test_cache_number_command_then_offline_note_without_page_save(self):
        run = self.run_dir; queue, key = self.pending_answer(card_id=''); page = inv.review_queue.sheet(queue)[key]
        note = self.number_note(2704)
        def apply():
            inv.review(run, 1, note.name, None, ['card_id=2704'], cache=self.cache)
        def cli(*args):
            with patch.object(sys, 'argv', ['inventory.py', 'cache-number', str(run), '1', *args]), patch.object(inv, 'NUMBER_CACHE', self.cache):
                return inv.main()
        with patch.object(wiki, 'request_url', side_effect=AssertionError('No implicit network')):
            with self.assertRaisesRegex(ValueError, 'number note'):
                cli('--fetch')  # No saved note for this slot yet.
            apply(); inv.export(run, run / 'uncached', queue=queue)
            row, = wiki.accepted(run / 'uncached/inventory.csv'); self.assertEqual((row['card_id'], row['race']), ('', ''))
            with self.assertRaisesRegex(ValueError, 'cache'):
                cli()
        before = (run / 'progress.json').read_bytes(); raw = note.read_bytes()
        self.assertFalse(self.cache.exists())
        with patch.object(wiki, 'request_url', return_value=rendered(TABLE)) as api:
            note.write_bytes(raw + b'\n')
            with self.assertRaisesRegex(ValueError, 'changed'):
                cli('--fetch')
            api.assert_not_called(); note.write_bytes(raw)
            self.assertEqual(cli('--fetch'), 0); api.assert_called_once()
            self.assertEqual(parse_qs(urlsplit(api.call_args.args[0]).query)['text'], ['{{2704|圖鑑}}'])
        self.assertEqual((run / 'progress.json').read_bytes(), before)
        with patch.object(wiki, 'request_url', side_effect=AssertionError('Local cache only')):
            self.assertEqual(cli(), 0); apply(); inv.export(run, run / 'reapplied', queue=queue)
        row, = wiki.accepted(run / 'reapplied/inventory.csv')
        self.assertEqual(tuple(row[k] for k in ('name', 'card_id', 'race', 'attribute', 'rarity')),
                         ('假面騎士Decade', '2704', '人類', '暗', '6'))
        self.assertEqual(row['source'].count(note.name + '#'), 1)
        self.assertEqual(inv.load(run)['rows']['1']['review_notes'], [[note.name, inv.digest(raw)]])
        self.assertEqual(inv.review_queue.sheet(queue)[key], page)

    def test_cached_rarity_does_not_survive_a_withdrawal_or_override_a_note(self):
        run = self.run_dir; queue, key = self.pending_answer(ocr_name='不相干', rarity='')
        def exported_rarity(dest):
            inv.export(run, run / dest, queue=queue)
            return wiki.inventory_rows(run / dest / 'inventory.csv')[0]['rarity']
        self.assertEqual(exported_rarity('matched'), '6')
        for name, dest, expected in [('unknown', 'withdrawn', ''), ('假面士Decade', 'typo', ''), ('假面騎士Decade', 'restored', '6')]:
            inv.review_queue.human_label(queue, key, {'name': name}); inv.answers(run, queue, cache=self.cache)
            self.assertEqual(exported_rarity(dest), expected)
        r = inv.load(run)['rows']['1']; note = run / 'stars.txt'
        note.write_text(f"slot=1\ndetail_sha256={r['detail_sha256']}\nrarity=4\n", encoding='utf-8')
        inv.review(run, 1, note.name, None, ['rarity=4'], cache=self.cache)
        inv.review_queue.human_label(queue, key, {'name': r['name']}); inv.answers(run, queue, cache=self.cache)
        self.assertEqual(exported_rarity('noted'), '4')

    def test_number_note_without_cache_cannot_confirm_id(self):
        self.assert_number_note_csv('假面騎士Decade', ('', '', ''), ['race', 'attribute'], cached=False)

    def test_number_note_preserves_noted_trait_but_not_a_disputed_reading(self):
        self.assert_number_note_csv('假面騎士Decade', ('2704', '', '火'), ['race'], race='龍類', extra=['attribute=火'])

    def test_noted_number_supersedes_ocr_but_still_requires_matching_cached_name(self):
        queue, key = self.pending_answer(ocr_name='不相干')
        r = inv.load(self.run_dir)['rows']['1']; note = self.run_dir / 'number.txt'
        note.write_text(f"slot=1\ndetail_sha256={r['detail_sha256']}\ncard_id=2705\n", encoding='utf-8')
        inv.review(self.run_dir, 1, note.name, None, ['card_id=2705'], cache=self.cache)
        table = TABLE.replace('2704', '2705').replace('假面騎士Decade', '另一張卡')
        with patch.object(wiki, 'request_url', return_value=rendered(table)):
            wiki.wiki_for_number(2705, self.cache, True)
        inv.review_queue.human_label(queue, key, {'name': 'unknown'})
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        for dest, name, expected in [('mismatch', '假面騎士Decade', ('', '', '')), ('match', '另一張卡', ('2705', '人類', '暗'))]:
            inv.review_queue.human_label(queue, key, {'name': name})
            self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
            out = self.run_dir / dest; inv.export(self.run_dir, out, queue=queue)
            row, = wiki.accepted(out / 'inventory.csv')
            self.assertEqual((row['card_id'], row['race'], row['attribute']), expected)
            self.assertEqual(inv.load(self.run_dir)['rows']['1']['ocr_card_id'], 2704)
            self.assertIn('number.txt#', row['source'])

    def test_old_page_import_requires_metadata_recheck(self):
        queue, key = self.pending_answer(race='龍類')
        state = inv.load(self.run_dir); r = state['rows']['1']
        del r['metadata_review']; r['race'] = '龍類'  # Before round 2, the import retained this conflict.
        inv.store(self.run_dir, state)
        dest = self.run_dir / 'legacy'
        with self.assertRaisesRegex(ValueError, 'older import'):
            inv.export(self.run_dir, dest, queue=queue)
        self.assertFalse(dest.exists())
        note = self.run_dir / 'number.txt'
        note.write_text(f"slot=1\ndetail_sha256={r['detail_sha256']}\ncard_id=2704\n", encoding='utf-8')
        journal = self.run_dir / 'progress.json'; before = journal.read_bytes()
        with self.assertRaisesRegex(ValueError, 'older import'):
            inv.review(self.run_dir, 1, note.name, None, ['card_id=2704'], cache=self.cache)
        self.assertEqual(journal.read_bytes(), before)
        inv.review_queue.human_label(queue, key, {'name': r['name']})
        self.assertEqual(inv.answers(self.run_dir, queue, cache=self.cache), 1)
        inv.export(self.run_dir, dest, queue=queue)
        self.assertEqual(wiki.accepted(dest / 'inventory.csv')[0]['race'], '')

    def test_corrected_page_name_blocks_stale_export(self):
        self.assert_page_revision('已更正的名字')

    def test_withdrawn_page_name_cannot_be_exported(self):
        self.assert_page_revision('unknown')

    def test_title_keeps_separate_form_markers(self):
        image = inv.screen.read_frame(SLOT1 / '0001-detail.png')
        full = [('生命力', 1, 100, 950), ('SLv', 1, 700, 1200), ('假面騎士Decade', 1, 410, 47), ('+', .95, 560, 49)]
        title = inv.portraits.label_detail(self.reader, image, 'detail', full_rows=full)['ocr_name']
        self.assertEqual(title, '假面騎士Decade +')
        self.assertFalse(inv.close_name(title, '假面騎士Decade'))
        self.assertFalse(inv.close_name('機甲戰士Ⅰ', '機甲戰士Ⅱ'))
        self.assertFalse(inv.close_name('機甲戰士I', '機甲戰士Ⅱ'))
        self.assertTrue(inv.close_name('機甲戰士II', '機甲戰士Ⅱ'))
        self.assertFalse(inv.close_name('機甲戰士MKI', '機甲戰士MKII'))

    def test_archived_wiki_table_and_badges(self):
        body = (ARCH / 'drops-20261204-0128/wiki-stats.txt').read_text(encoding='utf-8').split('## 貝貝豬\n')[1].splitlines()[0]
        with patch.object(wiki, 'request_url', return_value=rendered(body)):
            values = inv.details(self.reader, inv.screen.read_frame(ARCH / 'cards2-20261204-0316/d01-after.png'), 'detail')
            accepted, reason = inv.identify(values, self.cache, True)
            self.assertEqual((accepted['name'], accepted['rarity'], reason), ('貝貝豬', '5', ''))
        for slot, attr in [(111, '水'), (114, '火'), (280, '木')]:
            image = inv.screen.read_frame(ARCH / f'dismantle8-20261202-233513/det-{slot}.png')
            self.assertEqual(inv.detail_icons(image)[0], attr)

    def test_rapidocr_hides_weak_fragment_but_number_reader_counts_its_box(self):
        footer = np.zeros((176, 440, 3), np.uint8)
        boxes = [np.array([[x, 70], [x+32, 70], [x+32, 100], [x, 100]], dtype=np.float32) for x in (190, 230)]
        reader = self.reader._real()  # this test patches the model internals, so it needs the real engine, not the cache
        with patch.object(reader, 'auto_text_det', return_value=(boxes, 0)), patch.object(
                reader, 'text_rec', return_value=([('27', .95), ('04', .49)], 0)) as recognize:
            self.assertEqual([r[0] for r in inv.screen.rows(reader, footer)], ['27'])
            recognize.reset_mock()
            self.assertIsNone(inv.portraits.footer_number(reader, footer))
            recognize.assert_not_called()

    def test_footer_cannot_substitute_stats_or_join_fragments(self):
        image = inv.screen.read_frame(SLOT1 / '0001-detail.png')
        rows = inv.screen.rows
        for tokens in [[], [('27', 1, 190, 86), ('04', 1, 240, 86)], [('27', .95, 190, 86), ('04', .69, 240, 86)],
                       [('2704', .69, 218, 86)], [('27O4', 1, 218, 86)], [('2914', 1, 90, 86)]]:
            def read(reader, im):
                return tokens if im.shape[:2] == (176, 440) else rows(reader, im)
            with self.subTest(tokens=tokens), patch.object(inv.screen, 'rows', read):
                self.assertIsNone(inv.portraits.label_detail(self.reader, image, 'detail')['ocr_no'])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); unittest.main()
