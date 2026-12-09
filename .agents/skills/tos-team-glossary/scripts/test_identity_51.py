"""Work order 51: card identity when the shown title differs from the wiki title (skin or other title).

Real name pairs come from the scan cards-20261209-1041-scanA. The two frame tests read saved frames from the
MAIN folder (C:\\Projects\\autospinner\\phone\\screenshots\\cards-20261209-1041-scanA) read-only and skip when absent."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import cv2

import inventory as inv
from card_identity import RULE_RANK, character_match, split_title

MAIN_RUN = Path(r'C:\Projects\autospinner\phone\screenshots\cards-20261209-1041-scanA')
TITLE = 'character name (title differs)'

# (number, OCR name, wiki name, attribute, race)
PAIRS = [
    (823, '祥瑞之氣·艾瑪', '敏銳天蠍 ‧ 艾瑪', '暗', '神族'),
    (481, '幽怨新娘·烏爾德', '記憶與遺忘 ‧ 女武神烏爾德', '水', '神族'),  # contained in the wiki character
    (411, '瞩目耀劍·會長奈寶尼', '公爵奈寶尼', '光', '人類'),            # no dot in the wiki name
    (2411, '大紅蓮團狙擎手·庸子', '庸子', '火', '人類'),
    (2054, '花漾嫣艷·夏娃', '魔性原罪 · 夏娃', '暗', '神族'),
    (1047, '愛恨交之歌·美狄亞', '罪與責之承諾 ‧ 美狄亞', '暗', '神族'),
    (2223, '影中有你·鑽石與琥珀', '恆久閃耀 ‧ 鑽石', '光', '人類'),       # OCR character contains the wiki one
]


def card(name, attribute='暗', race='神族'):
    return dict(name=name, rarity='7', attribute=attribute, race=race, url='u')


def identify(number, ocr, wiki, attribute, race, seen=None, **values):
    base = dict(card_id=number, ocr_name=ocr, attribute=attribute, race=race, rarity='')
    with patch.object(inv, 'wiki_for_number', lambda n, c, f: card(wiki, attribute, race)):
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

    def test_attribute_and_race_contradictions_keep_the_slot_pending(self):
        for field, wrong in (('attribute', '火'), ('race', '魔族')):
            with self.subTest(field=field):
                accepted, reason = identify(823, '祥瑞之氣·艾瑪', '敏銳天蠍 ‧ 艾瑪', '暗', '神族', seen={field: wrong})
                self.assertEqual(accepted, {})
                self.assertIn('Contradiction on ' + field, reason)

    def test_exact_and_fuzzy_name_keep_their_rules(self):
        self.assertEqual(identify(823, '敏銳天蠍·艾瑪', '敏銳天蠍 ‧ 艾瑪', '暗', '神族')[0]['match_rule'], 'exact')
        self.assertEqual(identify(1380, '蓮池正旦·泰芙努特', '天律善心 ‧ 泰芙努特', '暗', '神族')[0]['match_rule'], 'fuzzy name')

    def test_skin_listed_by_the_wiki_is_used_first(self):
        wiki = dict(card('敏銳天蠍 ‧ 艾瑪'), skins=['祥瑞之氣 ‧ 艾瑪'])
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: wiki):
            accepted, reason = inv.identify(dict(card_id=823, ocr_name='祥瑞之氣·艾瑪', attribute='暗', race='神族'), None, False)
        self.assertEqual((reason, accepted['match_rule'], accepted['skin']), ('', 'skin', '祥瑞之氣 ‧ 艾瑪'))

    def test_rank_puts_the_new_rules_among_the_weakest(self):
        self.assertLess(RULE_RANK['number and attributes'], RULE_RANK[TITLE])
        self.assertLess(RULE_RANK[TITLE], RULE_RANK['fuzzy name'])
        self.assertLess(RULE_RANK['fuzzy name'], RULE_RANK['exact'])


class Banner(unittest.TestCase):
    def test_banner_name_is_never_used(self):
        # The name is banner text, number 1061 and race 神族 and attribute 木 agree with the wiki.
        values = dict(card_id=1061, ocr_name='我集了新的封印卡一狂士·八舞耶俱矢與', name_unreadable='banner',
                      attribute='木', race='神族', rarity='')
        accepted, reason = identify(1061, values['ocr_name'], '唁魂學者 ‧ 瓦利', '木', '神族', name_unreadable='banner')
        self.assertEqual((reason, accepted['match_rule']), ('', 'number and attributes'))
        # Attribute or race unread: stays pending.
        for field in ('attribute', 'race'):
            accepted, reason = identify(1061, values['ocr_name'], '唁魂學者 ‧ 瓦利', '木', '神族', name_unreadable='banner', seen={field: ''})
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
    def test_retry_identity_on_the_saved_slot_11_row(self):
        import json
        row = json.loads((MAIN_RUN / 'progress.json').read_bytes())['rows']['11']
        card11 = card('唁魂學者 ‧ 瓦利', '木', '神族')
        # ask_user.local() maps to the run folder, so patch the frame lookup to the main folder (read-only).
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: card11), \
                patch.object(inv, 'saved', lambda run, name: MAIN_RUN / name):
            new = inv.retry_identity(MAIN_RUN, row, None, False)
        self.assertEqual(new['status'], 'agreed')
        self.assertEqual((new['match_rule'], new['ocr_name'], new['name_unreadable']), ('number and attributes', '', 'banner'))
        self.assertEqual(new['banner_ocr_name'], row['ocr_name'])


if __name__ == '__main__':
    unittest.main()
