"""Work order 64: dismantle_candidates.py (pure logic, a fake curl, one saved crop). No network, no phone."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dismantle_candidates as dc  # noqa: E402

SCAN_A = next((p for p in (HERE.parents[3] / 'phone/screenshots/cards-20261209-1041-scanA',
                           Path(r'C:\Projects\autospinner\phone\screenshots\cards-20261209-1041-scanA')) if (p / 'progress.json').is_file()), None)
LISTS = {'evolution': {270, 271}, 'fodder': {319}, 'skill': {617}}
REC = '|name = 暗影幼龍\n|attr = 暗\n|rare = 2\n|id = 1119\n|series = 魔幼龍\n|source = \n|evoto = 1120\n'


def row(**kw):
    return dict(dict(slot='117', card_id='1119', name='暗影幼龍', status='agreed', rarity='2', level='3/30'), **kw)


class Parse(unittest.TestCase):
    def test_record_and_lists(self):
        rec = dc.record('{{召喚獸\n|{{{1|}}}\n|name = 破損的女戰神守護石像\n|id = 323\n|evo = 272,272\n|evoto = 324\n|source = \n}}')
        self.assertEqual((rec['name'], rec['id'], rec['evo'], rec['evoto'], rec['source']), ('破損的女戰神守護石像', '323', '272,272', '324', ''))
        self.assertEqual(dc.listed_ids('{{241|小圖鑑}} {{242|小图鉴}} {{ 243 }} {{寵物列表}}'), {241, 242, 243})


class Fetch(unittest.TestCase):
    def wiki(self, answers):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sleeps, self.urls = [], []

        def run(cmd, **kw):
            self.urls.append(cmd[-1])
            return subprocess.CompletedProcess(cmd, 0, answers.pop(0), b'')
        return dc.Wiki(tmp.name, run=run, sleep=self.sleeps.append)

    def page(self, text):
        body = '{"query":{"pages":{"1":{"revisions":[{"slots":{"main":{"*":%s}}}]}}}}' % __import__('json').dumps(text)
        return (body + '\n200').encode()

    def test_429_is_retried_with_a_wait_and_the_answer_is_cached(self):
        wiki = self.wiki([b'\n429', b'\n429', self.page('hello')])
        self.assertEqual(wiki.text('Template:5'), 'hello')
        self.assertEqual(self.sleeps, list(dc.RETRY_WAITS[:2]))
        self.assertEqual(len(self.urls), 3)
        self.assertEqual(wiki.text('Template:5'), 'hello')       # cached: no new request
        self.assertEqual(len(self.urls), 3)

    def test_it_gives_up_after_the_last_retry_and_reads_only_with_get(self):
        wiki = self.wiki([b'\n429'] * (len(dc.RETRY_WAITS) + 1))
        with self.assertRaisesRegex(OSError, 'rate limit'):
            wiki.text('Template:6')
        self.assertTrue(all('action=query' in u and 'edit' not in u for u in self.urls))
        self.assertEqual(self.sleeps, list(dc.RETRY_WAITS))

    def test_offline_needs_the_cache(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with self.assertRaisesRegex(OSError, 'offline'):
            dc.Wiki(tmp.name, offline=True).text('Template:7')


class Verdict(unittest.TestCase):
    def judge(self, r=None, rec=REC, lists=LISTS, tagged=False, owned=(), rich=None):
        return dc.judge(r or row(), dc.record(rec), lists, tagged, set(owned), rich or {})

    def test_safe_when_nothing_else_is_found(self):
        verdict, reasons = self.judge()
        self.assertEqual(verdict, 'safe')
        self.assertTrue(any('1120' in x for x in reasons))      # the possible evolution is still named

    def test_a_team_tag_a_material_list_or_a_limited_source_keeps_the_card(self):
        self.assertEqual(self.judge(tagged=True)[0], 'keep')
        self.assertEqual(self.judge(lists=dict(LISTS, skill={1119}))[0], 'keep')
        self.assertEqual(self.judge(lists=dict(LISTS, evolution={1119}))[0], 'keep')
        self.assertEqual(self.judge(rec=REC.replace('|source = ', '|source = 2019 周年登入獎賞'))[0], 'keep')
        self.assertEqual(self.judge(owned={1120})[0], 'keep')

    def test_unknown_cases(self):
        self.assertEqual(self.judge(rec='')[0], 'unknown')                                       # record not readable
        self.assertEqual(self.judge(r=row(rarity='3'))[0], 'unknown')                            # wiki and scan disagree
        self.assertEqual(self.judge(r=row(name='別的卡'))[0], 'unknown')
        self.assertEqual(self.judge(r=row(status='pending', name=''))[0], 'unknown')
        self.assertEqual(self.judge(r=row(card_id='1120'))[0], 'unknown')                        # number differs from the record
        self.assertEqual(self.judge(rich={'魔幼龍': 4})[0], 'unknown')                           # a collection series
        self.assertEqual(self.judge(lists=dict(LISTS, evolution={1120}))[0], 'unknown')          # evolves into a listed material
        self.assertEqual(dc.judge(row(), None, LISTS, False, set(), {}, wiki_ok=False)[0], 'unknown')

    def test_keep_beats_unknown_and_the_reasons_keep_both(self):
        verdict, reasons = self.judge(tagged=True, rich={'魔幼龍': 4})
        self.assertEqual(verdict, 'keep')
        self.assertTrue(any('series' in x for x in reasons))

    def test_low_ids_use_three_digits_in_the_record(self):
        self.assertEqual(self.judge(r=row(card_id='56'), rec='|name = 暗影幼龍\n|rare = 2\n|id = 056\n')[0], 'safe')


@unittest.skipUnless(SCAN_A, 'cards-20261209-1041-scanA not present')
class Tag(unittest.TestCase):
    def test_the_saved_tags_are_found_and_an_untagged_portrait_is_not(self):
        import json
        rows = json.loads((SCAN_A / 'progress.json').read_text(encoding='utf-8'))['rows']
        templates = dc.tag_templates()
        score = lambda s: dc.tag_score(cv2.imread(str(SCAN_A / rows[str(s)]['crop'])), templates)   # noqa: E731
        self.assertGreaterEqual(score(1), dc.TAG_LIMIT)    # 代表
        self.assertGreaterEqual(score(3), dc.TAG_LIMIT)    # 使用中
        self.assertGreaterEqual(score(38), dc.TAG_LIMIT)
        for slot in (4, 5, 430, 811):
            self.assertLess(score(slot), dc.TAG_LIMIT, slot)


if __name__ == '__main__':
    unittest.main()
