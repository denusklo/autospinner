"""Work order 114 (issue #21): the reader of the defender's long-press dialog (defender_list.read_dialog): the OCR of the dialog panel names the entry of plans/arena/defenders.json.

No device, no input, no model: the OCR replays the committed cache (ocr_cache.install) for the small crops of fixtures/defender/dialog/ (the panel region of one recorded dialog per defender text,
860x715; no top bar, no HUD, no player name: the title, the defender's own attack and defence, the rule text). A cache miss fails the file in strict mode. The class `Replay` reads all 89 recorded
dialogs (44 of arena-1215, 45 of arena-1214) from the recordings of the main folder and is skipped on a machine without them (it says so); the other classes need no recording.
"""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
import unittest.mock

import cv2
import numpy as np

import defender_list as dl
import ocr_cache

ocr_cache.install()
HERE = Path(__file__).resolve().parent
DIALOGS = HERE / 'fixtures' / 'defender' / 'dialog'
MANIFEST = json.loads((DIALOGS / 'manifest.json').read_text(encoding='utf-8'))


def crop(name):
    path = DIALOGS / f'{name}.png'
    return cv2.imread(str(path if path.exists() else DIALOGS / f'{name}.jpg'))


def frame_of(name):
    """A full 1080x2340 capture that holds the crop at its place and is black elsewhere (what read_dialog cuts is exactly the crop)."""
    x1, y1, x2, y2 = dl.DIALOG_REGION
    canvas = np.zeros((2340, 1080, 3), np.uint8)
    canvas[y1:y2, x1:x2] = crop(name)
    return canvas


class Recorded(unittest.TestCase):
    def test_every_recorded_dialog_names_its_entry_or_says_unlisted(self):
        count = 0
        for name, info in MANIFEST.items():
            if info.get('panel') is False:
                continue
            got = dl.read_panel(crop(name))
            self.assertTrue(got.is_defender, (name, got.line()))
            self.assertEqual(got.key, info['key'], (name, got.line()))
            if info['key'] is None:
                self.assertEqual(got.basis, 'unlisted', name)   # never the nearest entry
            count += 1
        self.assertEqual(count, 20)

    def test_the_two_gold_cross_defenders_are_told_apart_by_the_text(self):
        """The icon of 全消光盾 and of 毛倡妓 is the same picture (test_wo114_defender): the dialog separates them."""
        a, b = dl.read_panel(crop('clear_all_light')), dl.read_panel(crop('move_time'))
        self.assertEqual((a.key, a.basis), ('clear-all-shield', 'text'))
        self.assertEqual((b.key, b.basis), ('move-time-light', 'name+text'))
        self.assertEqual(b.entry['move']['flags'], ['--first-wave-no=l'])

    def test_a_defender_entry_named_by_the_title_and_its_own_text_wins_and_the_general_rule_is_listed_beside_it(self):
        got = dl.read_panel(crop('tsukuyomi'))
        self.assertEqual((got.key, got.basis, got.also), ('tsukuyomi', 'name+text', ('first-no-colour',)))   # round 2: the title alone does not name it any more

    def test_both_shape_variants_and_the_disguise_are_told_by_their_text(self):
        self.assertEqual(dl.read_panel(crop('shape_strict')).key, 'shape-strict')
        self.assertEqual(dl.read_panel(crop('shape_loose')).key, 'shape-loose')
        got = dl.read_panel(crop('disguise'))
        self.assertEqual((got.key, got.also), ('disguise-runes', ()))   # the clear-all rule is in the same text: the `not` of clear-all-shield keeps it out
        self.assertTrue(dl.stops(got.entry))

    def test_a_title_in_two_lines_that_covers_the_stat_row_is_still_a_defender_dialog(self):
        got = dl.read_panel(crop('accumulate_light_long_title'))
        self.assertEqual((got.is_defender, got.key), (True, 'n-rune-shield'))
        self.assertFalse(got.numbers)   # the stat row is under the second title line: the OCR does not see it, the rule text names the entry

    def test_the_long_text_of_the_shock_defender_is_read_to_its_end(self):
        got = dl.read_panel(crop('shock_first_no'))
        self.assertEqual(got.key, 'shock-first-no')
        self.assertIn('停止移動符石', got.body.replace(' ', ''))   # the last line of eight


class Negative(unittest.TestCase):
    def test_a_battle_frame_without_the_dialog_is_refused_without_a_model_call(self):
        for name in ('none_battle_a', 'none_battle_b'):
            with unittest.mock.patch('ocr.read_image', side_effect=AssertionError('the model must not run')):
                got = dl.read_panel(crop(name))
            self.assertEqual((got.is_defender, got.basis, got.entry), (False, 'refused', None), name)
            self.assertIn('no dark panel', got.why)

    def test_a_dialog_of_another_kind_is_not_read_as_a_defender_skill(self):
        """The text of a login announcement and of a dialog with a button: a dark panel and a title, but no stat row and no entry that the title or the text names."""
        for title, body in (('遊戲公告', '請神風之塔的音樂伴你踏上征途吧！ 確定'), ('提示', '確定要離開嗎？ 取消 確定'), ('', '')):
            got = dl.name_dialog(title, body, numbers=False, structure=True)
            self.assertEqual((got.is_defender, got.basis, got.entry), (False, 'refused', None), (title, got.line()))
        got = dl.name_dialog('遊戲公告', '請神風之塔的音樂伴你踏上征途吧！', numbers=False, structure=False)
        self.assertEqual((got.is_defender, got.basis), (False, 'refused'))

    def test_a_stat_row_alone_makes_a_defender_dialog_that_no_entry_explains_unlisted_not_named(self):
        got = dl.name_dialog('某某‧甲乙', '每回合隨機將所有符石變成問號', numbers=True, structure=True)
        self.assertEqual((got.is_defender, got.basis, got.entry), (True, 'unlisted', None))
        self.assertIn('--defender unlisted', got.why)

    def test_the_title_and_the_text_of_different_entries_are_ambiguous(self):
        # 洛基 (a name of shape-loose) over the text of the strict shape rule
        got = dl.name_dialog('罪愆篡改‧洛基', '需以與敵人相同屬性的符石，以指定的形狀消除(不可連同形狀外旁邊的符石消除)才會對敵人造成攻擊傷害', numbers=True, structure=True)
        self.assertEqual((got.basis, got.entry), ('ambiguous', None))
        self.assertEqual(sorted(got.candidates), ['shape-loose', 'shape-strict'])
        # 黑嘉嘉 over a plain clear-all text (no 看透符石): the disguise is not in the text, the title says so
        got = dl.name_dialog('情定棋局‧黑嘉嘉', '【全消暗盾】首批消除場上所有暗符石才能對敵人造成攻擊傷害否則敵人承受傷害變為1', numbers=True, structure=True)
        self.assertEqual((got.basis, got.entry), ('ambiguous', None))

    def test_a_text_with_two_rules_that_only_one_entry_explains_is_not_named(self):
        data = dl.current()
        start_end = dl.entry(data, 'start-end')
        body = ('每回合以指定位置(綠色漩渦)的符石開始轉珠及在指定位置(紅色漩渦)結束轉珠，才會發動攻擊和回復。' + '首批消除光屬性的連擊及對敵人發動攻擊，敵人會反擊自身攻擊傷害並無法移動符石的符石。')
        got = dl.name_dialog('某某', body, numbers=True, structure=True, data=data)
        self.assertEqual((got.basis, got.entry), ('partial', None), got.line())
        self.assertIn('second rule', got.why)
        self.assertEqual(got.candidates, ('start-end',))
        self.assertEqual(start_end['dialog']['max_chars'], 76)

    def test_a_wrong_sized_crop_or_frame_is_refused(self):
        self.assertEqual(dl.read_panel(np.zeros((100, 100, 3), np.uint8)).basis, 'refused')
        self.assertEqual(dl.read_dialog(np.zeros((1170, 540, 3), np.uint8)).basis, 'refused')
        self.assertEqual(dl.read_dialog(None).basis, 'refused')

    def test_two_short_pieces_must_be_exact(self):
        """The edit tolerance of ocr.contains reads `同時消除水、` as `同時消除五` (one letter): short pieces are exact (the 莫比烏斯 dialog of arena-1215 battle 5 was named 五屬盾 before)."""
        got = dl.read_panel(crop('three_runes'))
        self.assertEqual((got.is_defender, got.key, got.basis), (True, None, 'unlisted'), got.line())
        self.assertFalse(dl.rule_matches(dl.entry(dl.current(), 'n-colour-shield'), dl._norm('同時消除水、木符石、光強化符石')))


# Review 114 round 2: a name needs the agreement of the text; a fixed number comes from the text. Texts as the OCR reads them (simplified or traditional: ocr.normalize makes them the same).
DARK_CONVERSION = '首回合敵人會轉換成暗屬性，將隨機1種符石轉化為暗符石。首批消除暗符石，該回合全隊攻擊力變0。敵人根據首消暗符石組數，額外追打相應次數攻擊。'
LIGHT_CONVERSION = DARK_CONVERSION.replace('暗', '光')
COMBO_8 = '≥8連擊盾·追擊 8COM。8連擊(Combo)或以上會對敵人造成攻擊傷害，否則敵人會按召喚師發動連擊(Combo)數目的多寡而作出相應次數的攻擊。'
WEATHERING = '每回合移動符石時隨機將1粒符石風化，風化符石一經觸碰即時停止移動符石，對召喚師造成{n}點傷害。'
FIVE_COLOUR = '五屬盾 同時消除五種屬性符石才能對敵人造成傷害，否則敵人承受傷害變為1。'
LOCK = '每回合將2粒符石鎖定，被鎖定的符石無法移動，消除被鎖定的符石時全隊攻擊力下降。'


def name(title, body, numbers=True):
    return dl.name_dialog(title, body, numbers=numbers, structure=True)


class NameNeedsTheText(unittest.TestCase):
    """Review 114 round 2 (Medium): a title alone named an entry (月讀 over a Light conversion was `tsukuyomi` with --first-wave-no=d; 巴風特 over any text was `combo-shield-8`)."""

    def test_the_title_月讀_over_a_light_conversion_does_not_name_tsukuyomi(self):
        got = name('晚安好夢‧月讀', LIGHT_CONVERSION)
        self.assertIsNone(got.entry, got.line())
        self.assertEqual((got.basis, got.candidates), ('ambiguous', ('first-no-colour', 'tsukuyomi')))   # the title says one thing, the text another: the operator decides
        self.assertEqual(name('別的怪', LIGHT_CONVERSION).key, 'first-no-colour')   # the text alone names the general rule (X from the text)
        self.assertEqual(name('晚安好夢‧月讀', LIGHT_CONVERSION).colours, 'l')

    def test_the_title_月讀_over_the_dark_conversion_names_it_and_over_an_unrelated_text_names_nothing(self):
        got = name('晚安好夢‧月讀', DARK_CONVERSION)
        self.assertEqual((got.key, got.basis, got.also), ('tsukuyomi', 'name+text', ('first-no-colour',)))
        got = name('晚安好夢‧月讀', '1回合內，火符石無法被消除')
        self.assertEqual((got.key, got.basis, got.candidates), (None, 'unlisted', ('tsukuyomi',)), got.line())
        self.assertIn('a name alone names nothing', got.why)
        # the Dark conversion of ANOTHER defender is the general rule, not 月讀
        self.assertEqual(name('睡魔', DARK_CONVERSION).key, 'first-no-colour')

    def test_a_short_name_in_the_title_never_names_an_entry_over_a_text_that_does_not_fit(self):
        for title, text in (('惡魔巴風特', '1回合內，火符石無法被消除'), ('巴風特', LOCK), ('罪愆篡改‧洛基', '每回合隨機將所有符石變成問號'), ('獅吼震森‧木法沙', '每回合隨機將所有符石變成問號'),
                            ('特殊機體序號2234', WEATHERING.format(n='3000')), ('逐日旅程‧夸父', LOCK), ('血植巽足‧鐵拐李', LOCK), ('姬臣', '1回合內，火符石無法被消除')):
            got = name(title, text)
            self.assertEqual((got.is_defender, got.key, got.basis), (True, None, 'unlisted'), (title, got.line()))
            self.assertTrue(got.candidates, title)

    def test_one_character_with_several_cards_comes_out_right_or_unlisted(self):
        """Recorded in arena-1216 and arena-1217: 艾爾莎 (a five-colour shield on one card, a lock on another), 關羽 (two cards)."""
        self.assertEqual(name('艾爾莎‧葛蘭西爾特', FIVE_COLOUR).key, 'n-colour-shield')   # the text names it, the first card
        got = name('妖精女王‧艾爾莎', LOCK)    # the second card: a lock that the list has no entry for
        self.assertEqual((got.key, got.basis), (None, 'unlisted'), got.line())
        got = name('妖精女王‧艾爾莎', FIVE_COLOUR)   # no title of a character is a name of an entry: the text decides
        self.assertEqual(got.key, 'n-colour-shield')
        for title in ('關羽', '武聖‧關羽'):
            self.assertEqual(name(title, LOCK).basis, 'unlisted', title)
            self.assertEqual(name(title, FIVE_COLOUR).key, 'n-colour-shield', title)

    def test_the_title_with_the_right_text_still_names_it(self):
        self.assertEqual(name('惡魔巴風特', COMBO_8).key, 'combo-shield-8')
        self.assertEqual(name('特殊機體序號2234', WEATHERING.format(n='9000')).key, 'weathering')
        self.assertEqual(name('罪愆篡改‧洛基', '需以指定的形狀消除相應數量的光符石(可連同形狀外旁邊的符石消除)才會對敵人造成攻擊傷害').basis, 'name+text')


class FixedNumbers(unittest.TestCase):
    """Review 114 round 2 (Medium): `combo-shield-8` had the flag --total-combos=8+ and no check of the number: the same skill with a 10 was named and the flag was too low."""

    def test_the_text_with_an_8_names_the_entry_and_another_number_does_not(self):
        self.assertEqual((name('', COMBO_8).key, name('', COMBO_8).basis), ('combo-shield-8', 'text'))
        for other in ('10', '12', '6', '18', '28'):
            body = COMBO_8.replace('8', other)
            got = name('惡魔巴風特', body)
            self.assertIsNone(got.entry, (other, got.line()))
            self.assertEqual(got.basis, 'unlisted', other)
            self.assertEqual(name('', body).basis, 'unlisted', other)   # no title either
            self.assertTrue(dl.rule_matches(dl.entry(dl.current(), 'combo-shield-8'), dl._norm(body)) is False, other)

    def test_an_8_that_is_no_combo_count_does_not_name_the_entry(self):
        """Review 114 round 2 (Low): a 10-combo text that holds another 8 was named with --total-combos=8+."""
        ten = COMBO_8.replace('8', '10')
        for body in ('8回合內，' + ten, ten + ' 8', ten.replace('。', '，造成8點傷害。', 1), COMBO_8.replace('8連擊(', '10連擊('), COMBO_8.replace('8', '')):
            self.assertEqual((name('', body).basis, name('惡魔巴風特', body).entry), ('unlisted', None), body)

    def test_the_recorded_dialog_of_the_entry_reads_8_from_its_own_text(self):
        got = dl.read_panel(crop('combo_shield_8'))
        self.assertEqual((got.key, got.basis), ('combo-shield-8', 'name+text'))
        self.assertIn('8', got.counts)

    def test_every_entry_with_a_fixed_number_in_its_flags_or_its_text_rule_names_that_number_in_the_rule(self):
        for e in dl.current()['entries']:
            fixed = {n for flag in e['move']['flags'] for n in re.findall(r'=(\d+)', flag)}
            if not fixed:
                continue
            rule = e['dialog']
            for n in fixed:
                self.assertTrue(n in rule.get('numbers', []) or any(n in piece for alt in rule['match'] for piece in alt), (e['key'], n, rule))
        # the other fixed-number entry: the weathering damage is a piece of its text (the 3000 variant of arena-1216 is not named)
        weathering = dl.entry(dl.current(), 'weathering')
        self.assertTrue(any('9000' in piece for alt in weathering['dialog']['match'] for piece in alt))
        self.assertIsNone(name('特殊機體序號2234', WEATHERING.format(n='3000')).entry)

    def test_the_numbers_field_is_checked_by_the_schema(self):
        data = copy.deepcopy(dl.load())
        data['entries'][0]['dialog']['numbers'] = ['eight']
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'defenders.json'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'dialog'):
                dl.load(path)


class TextSays(unittest.TestCase):
    def test_the_colour_and_the_numbers_of_the_text_are_read_for_the_x_and_n_of_a_rule_entry(self):
        got = dl.read_panel(crop('clear_all_light'))
        self.assertEqual((got.key, got.colours), ('clear-all-shield', 'l'))
        got = dl.read_panel(crop('accumulate_wood'))
        self.assertEqual((got.key, got.colours, got.counts), ('n-rune-shield', 'g', ('10',)))
        self.assertEqual(got.as_dict()['colours'], 'g')

    def test_the_command_prints_what_the_text_says(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'dialog.png'
            cv2.imwrite(str(path), frame_of('clear_all_light'))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = dl.main(['dialog', str(path)])
            self.assertEqual(code, 0)
            self.assertIn('TEXT SAYS (ocr): colours l;', out.getvalue())


class Tools(unittest.TestCase):
    def test_read_dialog_cuts_the_region_of_a_full_capture(self):
        got = dl.read_dialog(frame_of('shape_strict'))
        self.assertEqual((got.key, got.basis), ('shape-strict', 'name+text'))

    def test_the_command_line_prints_the_entry_and_exits_0_or_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'dialog.png'
            cv2.imwrite(str(path), frame_of('first_no_light'))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = dl.main(['dialog', str(path)])
            self.assertEqual(code, 0)
            lines = out.getvalue().splitlines()
            self.assertTrue(lines[0].startswith('DEFENDER_DIALOG first-no-colour (basis name+text'), lines[0])
            self.assertTrue(any(l.startswith('DEFENDER_LIST first-no-colour') for l in lines))
            cv2.imwrite(str(path), frame_of('after_death_time'))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = dl.main(['dialog', str(path)])
            self.assertEqual(code, 2)
            self.assertIn('DEFENDER_DIALOG unlisted', out.getvalue())
            self.assertIn('TEXT (ocr):', out.getvalue())
            self.assertIn('TEXT SAYS (ocr): colours', out.getvalue())   # round 3 (Low): the dialogs of the crossed swords are unlisted and the stop reason points to this line
            self.assertIn('it can hold two rules', out.getvalue())

    def test_the_reading_has_a_dict_for_the_log(self):
        d = dl.read_panel(crop('weathering')).as_dict()
        self.assertEqual((d['key'], d['basis'], d['is_defender']), ('weathering', 'name+text', True))


class ListRules(unittest.TestCase):
    def check(self, change, text):
        data = copy.deepcopy(dl.load())
        change(data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'defenders.json'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, text):
                dl.load(path)

    def test_the_shipped_rules_have_frames_and_a_limit(self):
        data = dl.load()
        ruled = [e for e in data['entries'] if 'dialog' in e]
        self.assertEqual(len(ruled), 16)   # round 2: every entry has a text rule (月讀 got one from its recorded dialog): no entry can be named by its title alone
        self.assertEqual(len(ruled), len(data['entries']))
        for e in ruled:
            self.assertTrue(e['dialog']['frames'], e['key'])
            self.assertTrue(all(f.startswith('phone/screenshots/arena-12') for f in e['dialog']['frames']), e['key'])
        self.assertTrue(dl.entry(data, 'tsukuyomi')['dialog']['name_required'])

    def test_a_rule_without_a_match_a_limit_or_frames_is_invalid(self):
        self.check(lambda d: d['entries'][0]['dialog'].update(match=[]), 'dialog')
        self.check(lambda d: d['entries'][0]['dialog'].update(match=[[]]), 'dialog')
        self.check(lambda d: d['entries'][0]['dialog'].pop('max_chars'), 'dialog')
        self.check(lambda d: d['entries'][0]['dialog'].update(max_chars=5000), 'dialog')
        self.check(lambda d: d['entries'][0]['dialog'].update(frames=[]), 'dialog')
        self.check(lambda d: d['entries'][0]['dialog'].update(extra=1), 'dialog')

    def test_the_schema_file_has_the_dialog_field(self):
        schema = json.loads(dl.SCHEMA_FILE.read_bytes())
        self.assertIn('dialog', schema['properties']['entries']['items']['properties'])


@unittest.skipUnless((Path(os.environ.get('TOS_SHOTS') or 'C:/Projects/autospinner/phone/screenshots') / 'arena-1215' / 'b6' / 'w1-e.png').is_file(),
                     'the recordings arena-1215 / arena-1214 are not on this machine (set TOS_SHOTS)')
class Replay(unittest.TestCase):
    """Every recorded dialog (replay114.py --dialogs): 89 = 44 (arena-1215) + 45 (arena-1214b, arena-1214c). Before work order 114 there was no reader: 0 named."""

    def test_every_recorded_dialog_names_the_right_entry_or_none(self):
        os.environ.setdefault('TOS_SHOTS', 'C:/Projects/autospinner/phone/screenshots')
        import replay114
        rows = replay114.dialog_rows()
        self.assertEqual(len(rows), 89)
        wrong = [(label, want, got.line()) for label, name, want, got in rows if got.key != want]
        self.assertEqual(wrong, [])
        named = sum(1 for _, _, want, _ in rows if want)
        self.assertEqual((named, len(rows) - named), (77, 12))
        # every body is within the limit of its entry (the limit is what keeps a two-rule dialog out)
        for label, name, want, got in rows:
            if want and got.entry.get('dialog'):
                import ocr
                self.assertLessEqual(len(ocr.normalize(got.body)), got.entry['dialog']['max_chars'], label)


if __name__ == '__main__':
    unittest.main()
