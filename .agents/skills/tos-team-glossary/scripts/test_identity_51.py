"""Work order 51: card identity when the shown title differs from the wiki title (skin or other title).

Real name pairs come from the scan cards-20261209-1041-scanA. The two frame tests read saved frames from the
MAIN folder (C:\\Projects\\autospinner\\phone\\screenshots\\cards-20261209-1041-scanA) read-only and skip when absent.
They never read the live progress.json (it changes when the commander runs resolve)."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import cv2

import glossary
import inventory as inv
from card_identity import RULE_RANK, character_match, split_title

MAIN_RUN = Path(os.environ.get('TOS_SHOTS') or r'C:\Projects\autospinner\phone\screenshots') / 'cards-20261209-1041-scanA'
TITLE = 'character name (title differs)'

# (number, OCR name, wiki name, attribute, race)
PAIRS = [
    (823, '祥瑞之氣·艾瑪', '敏銳天蠍 ‧ 艾瑪', '暗', '神族'),
    (481, '幽怨新娘·烏爾德', '記憶與遺忘 ‧ 女武神烏爾德', '水', '神族'),  # contained in the wiki character (3 characters)
    (411, '瞩目耀劍·會長奈寶尼', '公爵奈寶尼', '光', '人類'),            # no dot in the wiki name
    (2411, '大紅蓮團狙擎手·庸子', '庸子', '火', '人類'),
    (2054, '花漾嫣艷·夏娃', '魔性原罪 · 夏娃', '暗', '神族'),
    (1047, '愛恨交之歌·美狄亞', '罪與責之承諾 ‧ 美狄亞', '暗', '神族'),
]


def card(name, attribute='暗', race='神族'):
    return dict(name=name, rarity='7', attribute=attribute, race=race, url='u')


def identify(number, ocr, wiki, attribute, race, seen=None, **values):
    """Identify with a wiki card (attribute, race) and the observed values; seen overrides observed ones."""
    base = dict(card_id=number, ocr_name=ocr, attribute=attribute, race=race, rarity='')
    with patch.object(inv, 'wiki_for_number', lambda n, c, f: card(wiki, attribute, race)), \
            patch.object(inv, 'skin_names', lambda n, c, f: []):
        return inv.identify(dict(base, **values, **(seen or {})), None, False)


class CharacterName(unittest.TestCase):
    def test_split_title(self):
        self.assertEqual(split_title('祥瑞之氣·艾瑪'), ('祥瑞之氣', '艾瑪'))
        self.assertEqual(split_title('敏銳天蠍 ‧ 艾瑪'), ('敏銳天蠍', '艾瑪'))
        self.assertEqual(split_title('魔性原罪 · 夏娃'), ('魔性原罪', '夏娃'))
        self.assertEqual(split_title('公爵奈寶尼'), ('', '公爵奈寶尼'))

    def test_real_pairs_are_accepted_with_both_titles_recorded(self):
        for number, ocr, wiki, attribute, race in PAIRS:
            with self.subTest(ocr=ocr):
                accepted, reason = identify(number, ocr, wiki, attribute, race)
                self.assertEqual(reason, '')
                self.assertEqual((accepted['match_rule'], accepted['name']), (TITLE, wiki))
                self.assertEqual((accepted['ocr_title'], accepted['wiki_title']), (split_title(ocr)[0], split_title(wiki)[0]))

    def test_other_character_or_short_part_is_not_accepted(self):
        self.assertIsNone(character_match('祥瑞之氣·艾瑪', '敏銳天蠍 ‧ 瑪麗'))
        self.assertIsNone(character_match('精擎·杨', '顯聖真君 ‧ 楊戩'))   # one character is too short
        self.assertIsNone(character_match('魅刺星·机', '魑魅剋星 ‧ 檮杌'))
        self.assertIsNone(character_match('維珍尼亞', '西摩'))
        self.assertIsNone(character_match('穆公義·風紀肯', '大地霸主鄧肯'))
        self.assertIsNone(character_match('', '西摩'))
        self.assertIn('does not match', identify(1752, '維珍尼亞', '西摩', '光', '機械族')[1])

    def test_short_name_inside_a_longer_different_one_is_refused(self):
        # Review 51 round 1: different people share a short name part (Nos. 1060/1061, 2222/2223, 901).
        self.assertIsNone(character_match('某稱·諾瓦利斯', '另稱 ‧ 瓦利'))
        self.assertIsNone(character_match('某稱·瓦利', '另稱 ‧ 諾瓦利斯'))
        self.assertIsNone(character_match('影中有你·鑽石與琥珀', '恆久閃耀 ‧ 鑽石'))
        self.assertIsNone(character_match('甲·伊登', '永祭之伊登'))
        self.assertIn('does not match', identify(1060, '紅海滑浪·諾瓦利斯', '闇噬的蘊 ‧ 瓦利', '木', '神族')[1])
        # 3 or more characters inside, or equal names, are still accepted; the real ratio is stored.
        self.assertEqual(character_match('甲·烏爾德', '記憶與遺忘 ‧ 女武神烏爾德'), (TITLE, 0.667))
        self.assertEqual(character_match('甲·庸子', '庸子'), (TITLE, 1.0))
        self.assertEqual(character_match('甲·薇兒丹蒂', '乙 ‧ 薇爾丹蒂')[0], TITLE)

    def test_attribute_and_race_contradictions_keep_the_slot_pending(self):
        for field, wrong in (('attribute', '火'), ('race', '魔族')):
            with self.subTest(field=field):
                accepted, reason = identify(823, '祥瑞之氣·艾瑪', '敏銳天蠍 ‧ 艾瑪', '暗', '神族', seen={field: wrong})
                self.assertEqual(accepted, {})
                self.assertIn('Contradiction on ' + field, reason)

    def test_exact_and_fuzzy_name_keep_their_rules(self):
        self.assertEqual(identify(823, '敏銳天蠍·艾瑪', '敏銳天蠍 ‧ 艾瑪', '暗', '神族')[0]['match_rule'], 'exact')
        self.assertEqual(identify(1380, '蓮池正旦·泰芙努特', '天律善心 ‧ 泰芙努特', '暗', '神族')[0]['match_rule'], 'fuzzy name')

    def test_skin_linked_by_the_wiki_is_used_first(self):
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card('敏銳天蠍 ‧ 艾瑪')), \
                patch.object(inv, 'skin_names', lambda n, c, f: [(6001, '祥瑞之氣 ‧ 艾瑪')]):
            ok = dict(card_id=823, ocr_name='祥瑞之氣·艾瑪', attribute='暗', race='神族')
            accepted, reason = inv.identify(ok, None, False)
            self.assertEqual((reason, accepted['match_rule'], accepted['skin'], accepted['skin_id']), ('', 'skin', '祥瑞之氣 ‧ 艾瑪', 6001))
            # A weak (fuzzy) match on the main title does not hide the skin.
            accepted, _ = inv.identify(dict(ok, ocr_name='敏銳蠍·艾瑪'), None, False)
            self.assertEqual(accepted['match_rule'], 'fuzzy name')  # that is the main title, no skin named
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card('祥瑞金龍 ‧ 艾瑪')),                 patch.object(inv, 'skin_names', lambda n, c, f: [(6001, '祥瑞之氣 ‧ 艾瑪')]):
            # The main title matches only weakly (fuzzy 0.67): the exact skin wins.
            accepted, _ = inv.identify(ok, None, False)
            self.assertEqual((accepted['match_rule'], accepted['skin_id']), ('skin', 6001))
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card('敏銳天蠍 ‧ 艾瑪')),                 patch.object(inv, 'skin_names', side_effect=AssertionError('no skin request for a strong match')):
            self.assertEqual(inv.identify(dict(ok, ocr_name='敏銳天蠍·艾瑪x'), None, False)[0]['match_rule'], 'fuzzy name')
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card('敏銳天蠍 ‧ 艾瑪')),                 patch.object(inv, 'skin_names', lambda n, c, f: [(6001, '祥瑞之氣 ‧ 艾瑪')]):
            # An exact main title needs no skin.
            self.assertEqual(inv.identify(dict(ok, ocr_name='敏銳天蠍·艾瑪'), None, False)[0]['match_rule'], 'exact')
            # A contradiction still wins.
            self.assertIn('Contradiction on race', inv.identify(dict(ok, race='人類'), None, False)[1])

    def test_slot_447_is_the_skin_of_No_1752(self):
        # Template:1752 (西摩) has skinto = 6167; Template:6167 is 維珍尼亞 with skinfrom = 1752.
        skin = dict(id=6167, name='維珍尼亞', attribute='光', race='機械族', skinfrom=1752)
        seen = dict(card_id=1752, ocr_name='维珍尼亞', attribute='光', race='機械族')
        def run(numbers, skin_card):
            with patch.object(inv, 'wiki_for_number', lambda n, c, f: card('西摩', '光', '機械族')),                     patch.object(inv, 'skin_numbers', lambda n, c, f: numbers),                     patch.object(inv, 'skin_card', lambda n, c, f: skin_card):
                return inv.identify(seen, None, False)
        accepted, reason = run([6167], skin)
        self.assertEqual((reason, accepted['match_rule'], accepted['skin_id'], accepted['skin']), ('', 'skin', 6167, '維珍尼亞'))
        # Unknown skin list (not cached), skin template unknown, or one that points to another card: pending.
        for numbers, found in ((None, skin), ([6167], None), ([6167], dict(skin, skinfrom=1753)), ([], skin),
                               ([6167], dict(skin, name='另一個名字'))):
            self.assertEqual(run(numbers, found)[0], {}, (numbers, found))

    def test_slot_555_is_the_skin_of_No_2223_without_a_skin_field(self):
        # Template:6349 has skinfrom = 2223 and no `skin = 1`; the short name inside is no longer the only proof.
        skin = dict(id=6349, name='影中有你 ‧ 鑽石與琥珀', attribute='光', race='妖精類', skinfrom=2223)
        seen = dict(card_id=2223, ocr_name='影中有你·鑽石與琥珀', attribute='光', race='妖精類')
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card('恆久閃耀 ‧ 鑽石', '光', '妖精類')), \
                patch.object(inv, 'skin_numbers', lambda n, c, f: [6313, 6349]), \
                patch.object(inv, 'skin_card', lambda n, c, f: skin if n == 6349 else dict(skin, id=6313, name='另一名字', skinfrom=2223)):
            accepted, reason = inv.identify(seen, None, False)
        self.assertEqual((reason, accepted['match_rule'], accepted['skin_id']), ('', 'skin', 6349))

    def test_skin_names_are_strict_about_missing_data(self):
        with patch.object(inv, 'skin_numbers', side_effect=ValueError('bad')):
            self.assertEqual(inv.skin_names(1752, None, False), [])
        with patch.object(inv, 'skin_numbers', lambda n, c, f: [6167]), patch.object(inv, 'skin_card', side_effect=ValueError('x')):
            self.assertEqual(inv.skin_names(1752, None, False), [])

    def test_rank_puts_the_new_rules_among_the_weakest(self):
        self.assertLess(RULE_RANK['number and attributes'], RULE_RANK[TITLE])
        self.assertLess(RULE_RANK[TITLE], RULE_RANK['fuzzy name'])
        self.assertLess(RULE_RANK['fuzzy name'], RULE_RANK['exact'])


class Banner(unittest.TestCase):
    def test_banner_name_is_never_used(self):
        banner = '我集了新的封印卡一狂士·八舞耶俱矢與'
        accepted, reason = identify(1061, banner, '唁魂學者 ‧ 瓦利', '木', '神族', name_unreadable='banner')
        self.assertEqual((reason, accepted['match_rule']), ('', 'number and attributes'))
        # Attribute or race unread: stays pending.
        for field in ('attribute', 'race'):
            accepted, reason = identify(1061, banner, '唁魂學者 ‧ 瓦利', '木', '神族', name_unreadable='banner', seen={field: ''})
            self.assertEqual(accepted, {})
            self.assertIn('Name unreadable (banner)', reason)
        # A contradiction still wins.
        self.assertIn('Contradiction on race', identify(1061, '', '唁魂學者 ‧ 瓦利', '木', '神族', name_unreadable='banner', seen=dict(race='人類'))[1])

    @unittest.skipUnless(MAIN_RUN.is_dir(), 'main folder scan run not available')
    def test_saved_banner_frame_and_clear_frame(self):
        banner = cv2.imread(str(MAIN_RUN / 's00011-detail.png'))
        clear = cv2.imread(str(MAIN_RUN / 's00447-detail.png'))
        self.assertTrue(inv.has_banner(banner))
        self.assertFalse(inv.has_banner(clear))
        self.assertEqual(inv.detail_icons(banner)[0], '')          # the orb is cut off by the banner
        self.assertEqual(inv.detail_icons(banner, True)[0], '木')  # the visible part of the ring is enough
        self.assertEqual(inv.detail_icons(clear)[0], '光')

    @unittest.skipUnless(MAIN_RUN.is_dir(), 'main folder scan run not available')
    def test_retry_identity_on_the_pending_slot_11_row(self):
        # Fixed copy of the pending row 11 as the scan recorded it. The live progress.json changes when the
        # commander runs resolve (row 11 becomes agreed), so it is not read. Only the immutable frame is.
        row = {'snapshot': 'cards-20261209-1041-scanA', 'slot': '11', 'grid': 's00011-grid.png', 'detail': 's00011-detail.png',
               'col': 0, 'row': 2, 'center_y': 970, 'layout': 'detail', 'crop': 'crops/x.png', 'key': [],
               'ocr_name': '我集了新的封印卡一狂士·八舞耶俱矢與', 'level': '99 MAX', 'card_id': 1061, 'skill_level': '',
               'cd': '7', 'race': '神族', 'attribute': '', 'rarity': '', 'hp': '3227', 'attack': '1361', 'recovery': '364',
               'portrait_name': '', 'distance': None, 'name': '', 'status': 'pending', 'source': '',
               'reason': 'OCR name does not match the wiki name: 唁魂學者 ‧ 瓦利'}
        card11 = card('唁魂學者 ‧ 瓦利', '木', '神族')
        # ask_user.local() maps to the run folder, so patch the frame lookup to the main folder (read-only).
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card11), \
                patch.object(inv, 'saved', lambda run, name: MAIN_RUN / name):
            new = inv.retry_identity(MAIN_RUN, row, None, False)
        self.assertEqual(new['status'], 'agreed')
        self.assertEqual((new['match_rule'], new['ocr_name'], new['name_unreadable']), ('number and attributes', '', 'banner'))
        self.assertEqual(new['banner_ocr_name'], row['ocr_name'])
        self.assertEqual(new['attribute'], '木')


class WikiSkinData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    @staticmethod
    def packet(text):
        return {'parse': {'wikitext': {'*': text}}}

    def test_skinto_is_parsed_cached_and_never_refetched(self):
        with patch.object(glossary, 'request_url', return_value=self.packet('{{x\n|skinto = 6038, 6197,6275\n|a=b}}')) as api:
            self.assertEqual(glossary.skin_numbers(1046, self.cache, True), [6038, 6197, 6275])
            self.assertEqual(glossary.skin_numbers(1046, self.cache, False), [6038, 6197, 6275])
            self.assertEqual(api.call_count, 1)
        self.assertIn('Template%3A1046', glossary.json.loads((self.cache / '1046-skins.json').read_bytes())['url'])
        with patch.object(glossary, 'request_url', return_value=self.packet('|name=x\n|skinto =\n')):
            self.assertEqual(glossary.skin_numbers(1047, self.cache, True), [])  # no skin: cached as empty
        self.assertIsNone(glossary.skin_numbers(1048, self.cache, False))        # not cached, no fetch: unknown

    def test_an_old_empty_skin_list_is_asked_again_with_fetch_only(self):   # review 51 L
        import os
        import time
        for text, want in (('|name=x\n|skinto =\n', []), ('|skinto = 6038', [6038])):
            cache = self.cache / want.__repr__()
            cache.mkdir()
            with patch.object(glossary, 'request_url', return_value=self.packet(text)):
                glossary.skin_numbers(1047, cache, True)
            old = time.time() - 31 * 86400
            os.utime(cache / '1047-skins.json', (old, old))
            with patch.object(glossary, 'request_url', return_value=self.packet('|skinto = 6999')) as api:
                self.assertEqual(glossary.skin_numbers(1047, cache, False), want)      # offline: never asked
                again = glossary.skin_numbers(1047, cache, True)
            self.assertEqual(again, want if want else [6999])                          # empty: asked again; a list is kept
            self.assertEqual(api.call_count, 0 if want else 1)

    def test_bad_skinto_is_refused_and_not_cached(self):
        for text in ('|skinto = 61x7', '|skinto = 1\n|skinto = 2'):
            with patch.object(glossary, 'request_url', return_value=self.packet(text)), self.assertRaises(ValueError):
                glossary.skin_numbers(1752, self.cache, True)
        with patch.object(glossary, 'request_url', return_value={'error': 'x'}), self.assertRaises(ValueError):
            glossary.skin_numbers(1752, self.cache, True)
        self.assertFalse((self.cache / '1752-skins.json').exists())

    TEMPLATE = ('{{召喚獸\n|{{{1|}}}\n|name = 維珍尼亞\n|attr = 光\n|rare = 7\n|id = 6167\n|race = 機械族\n'
                '|skin = 1\n|skinfrom = 1752\n}}')

    def test_skin_card_is_read_from_its_own_template_and_cached(self):
        with patch.object(glossary, 'request_url', return_value=self.packet(self.TEMPLATE)) as api:
            card = glossary.skin_card(6167, self.cache, True)
            self.assertEqual((card['name'], card['attribute'], card['race'], card['skinfrom']), ('維珍尼亞', '光', '機械族', 1752))
            self.assertEqual(glossary.skin_card(6167, self.cache, False)['name'], '維珍尼亞')
            self.assertEqual(api.call_count, 1)
        self.assertIsNone(glossary.skin_card(6168, self.cache, False))

    def test_skin_card_without_skin_field_but_with_skinfrom_is_a_skin(self):
        # Newer skin templates (6349, 6370, ...) have only skinfrom, no `skin = 1`.
        text = self.TEMPLATE.replace('|skin = 1\n', '')
        with patch.object(glossary, 'request_url', return_value=self.packet(text)):
            self.assertEqual(glossary.skin_card(6167, self.cache, True)['skinfrom'], 1752)

    def test_skin_card_refuses_a_template_that_is_not_a_skin(self):
        # No skinfrom (Template:6061), a different id, no name: refused and nothing cached.
        for bad in (self.TEMPLATE.replace('|skinfrom = 1752\n', ''), self.TEMPLATE.replace('id = 6167', 'id = 6168'),
                    self.TEMPLATE.replace('維珍尼亞', '')):
            with patch.object(glossary, 'request_url', return_value=self.packet(bad)), self.assertRaises(ValueError):
                glossary.skin_card(6167, self.cache, True)
        self.assertFalse((self.cache / '6167-skincard.json').exists())

    def test_http_429_waits_and_retries_then_gives_up(self):
        def err():
            return HTTPError('u', 429, 'Too Many', {'Retry-After': '7'}, None)
        waits = []
        with patch.object(glossary, 'request_url', side_effect=[err(), err(), {'ok': 1}]):
            self.assertEqual(glossary.request_retry('u', sleep=waits.append), {'ok': 1})
        self.assertEqual(waits, [7.0, 10])
        waits.clear()
        with patch.object(glossary, 'request_url', side_effect=[err()] * 5), self.assertRaises(HTTPError):
            glossary.request_retry('u', sleep=waits.append)
        self.assertEqual(len(waits), 4)
        with patch.object(glossary, 'request_url', side_effect=HTTPError('u', 500, 'x', {}, None)), self.assertRaises(HTTPError):
            glossary.request_retry('u', sleep=waits.append)
        self.assertEqual(len(waits), 4)  # other errors are not retried


if __name__ == '__main__':
    unittest.main()
