"""Work order 54: rule `number and attributes` for a name that OCR cannot read.

Real rows: slot 98 (No. 1043, OCR 精擎·杨, wiki 顯聖真君 ‧ 楊戩) and slot 255 (No. 2508, OCR 魅刺星·机, wiki
魑魅剋星 ‧ 檮杌) of cards-20261209-1041-scanA. Frames and the wiki cache are read from the MAIN folder, read-only;
the tests skip when it is absent. They never read the live progress.json."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import glossary
import inventory as inv
from card_identity import RULE_RANK, character_match, name_key

MAIN = Path(os.environ['TOS_SHOTS']).parents[1] if os.environ.get('TOS_SHOTS') else Path(r'C:\Projects\autospinner')
MAIN_RUN = MAIN / 'phone/screenshots/cards-20261209-1041-scanA'
MAIN_CACHE = MAIN / 'phone/datasets/cards/wiki-by-number'
RULE = 'number and attributes'

ROW98 = {'snapshot': 'cards-20261209-1041-scanA', 'slot': '98', 'grid': 's00098-grid.png', 'detail': 's00098-detail.png',
         'col': 2, 'row': 3, 'center_y': 1149, 'layout': 'detail', 'crop': 'crops/x.png', 'key': [],
         'ocr_name': '精擎·杨', 'level': '99 MAX', 'card_id': 1043, 'skill_level': '', 'cd': '12', 'race': '人類',
         'attribute': '木', 'rarity': '', 'hp': '3445', 'attack': '1641', 'recovery': '477', 'portrait_name': '',
         'distance': None, 'name': '', 'status': 'pending', 'source': '',
         'reason': 'OCR name does not match the wiki name: 顯聖真君 ‧ 楊戩', 'name_unreadable': ''}
ROW255 = dict(ROW98, slot='255', grid='s00255-grid.png', detail='s00255-detail.png', col=4, row=2, center_y=974,
              ocr_name='魅刺星·机', level='7/99', card_id=2508, skill_level='9', cd='8', race='', attribute='水',
              hp='1894', attack='710', recovery='81',
              reason='OCR name does not match the wiki name: 魑魅剋星 ‧ 檮杌')


def card(number, name, attribute, race, rarity, space):
    return dict(id=number, name=name, attribute=attribute, race=race, rarity=rarity, space=space, url='u')


C1043 = card(1043, '顯聖真君 ‧ 楊戩', '木', '人類', '7', '22')
C2508 = card(2508, '魑魅剋星 ‧ 檮杌', '水', '獸類', '6', '20')


def identify(wiki, **values):
    base = dict(card_id=wiki['id'], ocr_name='不認得·' + wiki['name'][0], attribute=wiki['attribute'], race=wiki['race'], rarity='', space='')
    with patch.object(inv, 'wiki_for_number', lambda n, c, f: wiki), patch.object(inv, 'skin_names', lambda n, c, f: []):
        return inv.identify(base | values, None, False)


class Rule(unittest.TestCase):
    def test_accepted_with_the_space_read(self):   # review 54 M1: the space is required, a rarity alone is not enough
        for wiki, values in ((C1043, dict(space='22')), (C2508, dict(space='20')), (C2508, dict(space='20', rarity='6'))):
            accepted, reason = identify(wiki, **values)
            self.assertEqual((reason, accepted['match_rule'], accepted['name']), ('', RULE, wiki['name']))
            self.assertEqual(accepted['match_similarity'], 0.0)

    def test_every_missing_or_wrong_reading_keeps_it_pending(self):
        cases = [dict(space='22', attribute=''), dict(space='22', race=''), dict(),  # unread race, attribute, rarity and space
                 dict(space='22', attribute='水'), dict(space='22', race='獸類'), dict(space='21'), dict(rarity='6'),
                 dict(space='22', rarity='6'), dict(space='22', card_id=43),
                 dict(space='22', card_id='7'), dict(rarity='6', race='獸類', attribute='水')]   # a rarity alone
        for values in cases:
            with self.subTest(values=values):
                accepted, reason = identify(C1043, **values)
                self.assertEqual(accepted, {})
                self.assertIn('does not match', reason)

    def test_misread_number_with_an_unlike_name_stays_pending(self):
        # True card 1005 (紫髏巨人 ‧ 尤彌爾) misread as 1075 (諾維雅 ‧ 克利夫): attribute, race and space agree.
        wiki = card(1075, '諾維雅 ‧ 克利夫', '暗', '神族', '7', '22')
        accepted, reason = identify(wiki, ocr_name='紫髏巨人·尤彌爾', space='22', rarity='7')
        self.assertEqual(accepted, {}); self.assertIn('does not match', reason)
        for name in ('', 'unknown'):  # no readable name: not this rule either
            self.assertEqual(identify(wiki, ocr_name=name, space='22')[0].get('match_rule'), 'number only')
        self.assertEqual(identify(wiki, ocr_name='紫髏·克利', space='22')[0]['match_rule'], RULE)  # shares characters

    def test_same_series_neighbour_is_the_documented_residual(self):
        # Review 54 M1: a misread number can land on a neighbour of the same series (shared word 巨人) with the same attribute, race,
        # rarity AND space. This rule cannot tell the two apart; the accepted row says 'number and attributes' and stays reviewable.
        # If this rule is ever tightened (name similarity), this expectation must change on purpose.
        wiki = card(1075, '赤岩巨人 ‧ 格林', '火', '人類', '6', '24')
        accepted, _ = identify(wiki, ocr_name='紫髏巨人·尤彌爾', space='24', rarity='6')
        self.assertEqual(accepted.get('match_rule'), RULE)
        # the same neighbour with another space is refused
        self.assertEqual(identify(wiki, ocr_name='紫髏巨人·尤彌爾', space='22', rarity='6')[0], {})

    def test_weak_race_only_on_request(self):
        import cv2
        frame = MAIN_RUN / 's00255-detail.png'
        if not frame.is_file(): self.skipTest('no main folder frame')
        reader = inv.screen.engine(); image = inv.screen.read_frame(frame)
        self.assertEqual(inv.details(reader, image, 'detail')['race'], '')
        self.assertEqual(inv.details(reader, image, 'detail', weak_race=True)['race'], '獸類')

    def test_contradiction_text_and_a_good_name_still_win(self):
        accepted, reason = identify(C1043, ocr_name='顯聖真君 ‧ 楊戩', space='22', race='獸類')  # readable name, wrong race
        self.assertEqual(accepted, {}); self.assertIn('Contradiction on race', reason)
        accepted, _ = identify(C1043, ocr_name='顯聖真君 ‧ 楊戩', space='22')  # a readable name keeps its own rule
        self.assertEqual(accepted['match_rule'], 'exact')

    def test_traditional_and_simplified_characters_are_equal(self):
        self.assertEqual(name_key('楊戩'), name_key('杨戬'))
        self.assertEqual(name_key('機'), name_key('机'))
        self.assertEqual(name_key('精擎·杨'), name_key('精擎 · 楊'))
        self.assertEqual(character_match('某稱·杨戬', '顯聖真君 ‧ 楊戩')[0], 'character name (title differs)')
        self.assertEqual(character_match('某稱·楊戩', '顯聖真君 ‧ 杨戬')[1], 1.0)

    def test_rule_is_among_the_weakest(self):
        self.assertEqual(RULE_RANK[RULE], 1)
        state = dict(rows={'1': dict(slot='1', match_rule='exact'), '2': dict(slot='2', match_rule=RULE, match_similarity=0.0)})
        self.assertEqual(inv.weakest(state, 1)[0]['slot'], '2')

    def test_wiki_entry_carries_the_space(self):
        match = glossary.IDENTITY.fullmatch('名稱 魑魅剋星 ‧ 檮杌 屬性 水 編號 2508 稀有 6★ 空間 20 種族 獸類 系列 ')
        self.assertEqual(glossary.numbered_identity(2508, match, 'u')['space'], '20')


@unittest.skipUnless(MAIN_RUN.is_dir() and MAIN_CACHE.is_dir(), 'main folder scan run not available')
class SavedRows(unittest.TestCase):
    def retry(self, row):
        with patch.object(inv, 'saved', lambda run, name: MAIN_RUN / name):
            return inv.retry_identity(MAIN_RUN, dict(row), MAIN_CACHE, False)

    def test_slot_98_and_255_resolve_with_the_new_rule(self):
        for row, name, space in ((ROW98, '顯聖真君 ‧ 楊戩', '22'), (ROW255, '魑魅剋星 ‧ 檮杌', '20')):
            with self.subTest(slot=row['slot']):
                new = self.retry(row)
                self.assertEqual((new['status'], new['match_rule'], new['name'], new['space']), ('agreed', RULE, name, space))
                self.assertTrue(inv.identified(new))
                self.assertEqual(inv.weakest(dict(rows={'x': new}), 1)[0]['rule'], RULE)

    def test_a_wrong_wiki_card_is_not_accepted(self):
        # Same frame and number but a wiki entry with another race: the slot stays pending (contradiction).
        with patch.object(inv, 'wiki_for_number', lambda n, c, f: dict(C2508, race='人類')),                 patch.object(inv, 'skin_names', lambda n, c, f: []), \
                patch.object(inv, 'saved', lambda run, name: MAIN_RUN / name):
            new = inv.retry_identity(MAIN_RUN, dict(ROW255), None, False)
        self.assertEqual(new['status'], 'pending')


if __name__ == '__main__':
    unittest.main()
