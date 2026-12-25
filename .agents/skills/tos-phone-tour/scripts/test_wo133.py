"""Work order 133: on the free custom stage (召喚師自設關卡, preview) the key 離開預覽 is the battle screen, not a dialog, and a dim key is never a board. No device, no input, no OCR model.

The dangerous direction: a real dialog that reads as a board is a touch into a dialog. So most of this file is negative: every word of a dialog over a lit key, the words of the key at another place or without
its picture, a key that is dim, faded, moved, covered or veiled. The core tests run from small crops of the key (fixtures/wo133, make_wo133_fixtures.py) and typed OCR rows; `RecordedFrames` reads the
local recordings (TOS_SHOTS) with the OCR rows that the real model gave (fixtures/wo133/rows.json) and is skipped without them.
"""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest

import cv2
import numpy as np

import make_wo118_fixtures as prompts
import make_wo133_fixtures as fixtures
import screen
import selection_prompt
import status
import turn

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'fixtures' / 'wo133'
FRAMES = json.loads((FOLDER / 'frames.json').read_text(encoding='utf-8'))
ROWS = json.loads((FOLDER / 'rows.json').read_text(encoding='utf-8'))
KEYS = fixtures.load()
LABEL, HP = ('離開预', .83, 162, 245), ('1000/1000', .99, 800, 1218)
FALSE_BATTLE = ('stone-run/r3w/e0.png', 'yizhuan-2/b/d11.ref.raw', 'yizhuan-2/b/t10.png')   # of the `dialogs` list: a real battle screen, and the story dialog of work order 116 (see RecordedFrames)
DIALOG_WORDS = ('確定', '取消', '是否', '繼續戰鬥', '復活', '關閉', '離開', '確認', '重試', 'LEVEL UP!', '獲得召喚師', '領取', 'OK', 'Yes', 'No', 'Confirm', 'Cancel', 'Retry')


def reader(*rows):
    """An OCR engine that reads ROWS (text, score, x, y of the 1080x2340 frame) on the full frame and nothing on a crop."""
    def read(image, **_):
        if image.shape[:2] != (2340, 1080):
            return None, None
        return [([[x - 5, y - 5], [x + 5, y - 5], [x + 5, y + 5], [x - 5, y + 5]], text, score) for text, score, x, y in rows], None
    return read


class Floor:   # what turn.hud_state reads
    min_hp_percent, stop_cd = 50, None


def key(shows):
    """The crop of keys.png whose description starts with SHOWS."""
    return next(crop for crop, row in KEYS if row['shows'].startswith(shows))


LIT, DIM = key('a capture of the tools'), key('a skill dialog')


def scan(frame, *rows):
    return turn.scan(frame, reader(*rows))


def judge(frame, *rows):
    """(the word of STATUS, the answer or the stop of the fast loop, the scan) of typed OCR rows."""
    data = scan(frame, *rows)
    try:
        loop = turn.hud_state(data, Floor)
    except turn.Stop as stop:
        loop = str(stop).split(':')[0]
    return status.screen_state(data), loop, data


class ThePicture(unittest.TestCase):
    """screen.preview_key: the four characters at one place, lit or dim."""
    def test_every_recorded_look(self):
        for crop, row in KEYS:
            frame = fixtures.paste(crop)
            with self.subTest(row['shows']):
                self.assertEqual(screen.preview_key(frame), row['key'])
                self.assertEqual(screen.preview_key(cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)), row['key'])   # a full-size capture
        self.assertEqual([sum(row['key'] == k for _, row in KEYS) for k in ('lit', 'dim', None)], [6, 9, 2])

    def test_nothing_there(self):
        for frame in (np.zeros((1170, 540, 3), np.uint8), np.full((1170, 540, 3), 200, np.uint8), np.random.default_rng(133).integers(0, 255, (1170, 540, 3), dtype=np.uint8)):
            self.assertIsNone(screen.preview_key(frame))

    def test_a_key_that_moved_is_not_the_key(self):
        """A game version that draws the key elsewhere: the words count as a dialog again (as before this order), the tools never guess."""
        for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2), (6, 3)):
            frame = np.roll(fixtures.paste(LIT), (dy, dx), axis=(0, 1))
            self.assertIsNone(screen.preview_key(frame), (dx, dy))

    def test_a_covered_or_blurred_key_is_not_the_key(self):
        x1, y1, x2, y2 = screen.PREVIEW_AT
        plain = fixtures.paste(LIT)
        for name, box in (('last character', (x2 - 17, y1, x2, y2)), ('first character', (x1, y1, x1 + 16, y2)), ('lower half', (x1, y1 + 10, x2, y2))):
            frame = plain.copy()
            frame[box[1]:box[3], box[0]:box[2]] = 30
            self.assertIsNone(screen.preview_key(frame), name)
        self.assertIsNone(screen.preview_key(cv2.GaussianBlur(plain, (0, 0), 4)))   # the loading panel over the leave of the preview blurs the whole screen (phone-heart/x1)

    def test_only_the_full_brightness_is_lit(self):
        """The game draws the lit key with ONE brightness (mean 93.3 to 93.4 on 1,112 of 1,117 recorded lit frames); every other brightness is a fade or a dimmed screen."""
        plain = fixtures.paste(LIT).astype(np.float32)
        for share, want in ((1.0, 'lit'), (.98, 'lit'), (.93, 'dim'), (.75, 'dim'), (.5, 'dim'), (.25, 'dim'), (1.1, 'dim'), (1.3, 'dim')):
            self.assertEqual(screen.preview_key(np.clip(plain * share, 0, 255).astype(np.uint8)), want, share)
        for grey, part in ((0, .1), (0, .5), (93, .15), (128, .15), (255, .15)):   # a veil over the key: darker, paler (93: the same mean, less contrast) or brighter, never lit
            self.assertEqual(screen.preview_key((plain * (1 - part) + grey * part).astype(np.uint8)), 'dim', (grey, part))
        for add in (12, -12):   # the same contrast, another mean
            self.assertEqual(screen.preview_key(np.clip(plain + add, 0, 255).astype(np.uint8)), 'dim', add)

    def test_the_label_is_the_key_only_at_its_place_and_with_its_text(self):
        for text in ('離開预', '離開预覺', '離開預覽', '離開预號', '离开预览'):
            self.assertTrue(screen.preview_label(text, 162, 245), text)
        for text in ('離開', '離開戰鬥', '離開預覽嗎', '離開預覽？確定', '是否離開預覽', '確定', '取消', '預覽', '進入預覽', ''):
            self.assertFalse(screen.preview_label(text, 162, 245), text)
        for x, y in ((540, 245), (162, 300), (162, 180), (60, 245), (540, 1240), (240, 245)):
            self.assertFalse(screen.preview_label('離開预', x, y), (x, y))


class TheScreen(unittest.TestCase):
    """turn.scan, status.screen_state and turn.hud_state from typed OCR rows."""
    judge = staticmethod(judge)

    def test_the_lit_key_is_the_battle_screen(self):
        for text, score in (('離開预', .832), ('離開预', .76), ('離開预覺', .67), ('離開預覽', .99)):
            state, loop, data = self.judge(fixtures.paste(LIT), (text, score, 162, 245), HP)
            self.assertEqual((state, loop, data['dialog'], data['preview']), ('battle', 'battle', [], 'ready'), (text, score))
        for crop, row in KEYS:
            if row['key'] == 'lit':
                self.assertEqual(self.judge(fixtures.paste(crop), LABEL, HP)[:2], ('battle', 'battle'), row['shows'])

    def test_every_dialog_word_over_a_lit_key_is_a_dialog(self):
        for word in DIALOG_WORDS + screen.WARN + screen.BUTTONS:
            state, loop, _ = self.judge(fixtures.paste(LIT), LABEL, HP, (word, .9, 540, 1240))
            self.assertEqual(state, 'dialog', word)
            self.assertIn(loop, ('dialog_or_menu', 'warning_or_unreadable_scan'), word)

    def test_a_lit_key_over_every_recorded_dialog_changes_nothing(self):
        """The rows that OCR read on every recorded dialog, with the lit key and its label added: the screen is what it was without the key. The key can only take its own label away."""
        plain, lit, seen = np.zeros((1170, 540, 3), np.uint8), fixtures.paste(LIT), {}
        for name in FRAMES['dialogs']:
            rows = [tuple(row) for row in ROWS[name]] or [('text', .9, 540, 1300)]   # a screen without one word of the decision: OCR did read something
            before, after = self.judge(plain, *rows)[:2], self.judge(lit, LABEL, *rows)[:2]
            self.assertEqual(after, before, name)
            seen[before[0]] = seen.get(before[0], 0) + 1
        self.assertEqual(seen, {'dialog': 14, 'other': 7, 'battle': 3})   # battle: FALSE_BATTLE

    def test_a_skill_dialog_is_a_dialog_even_if_the_key_were_lit(self):
        """The game dims the key under a skill dialog (50 of 50). If it did not, the words of the dialog still decide."""
        dialogs = [name for name in FRAMES['busy'] if any(screen.normalize(t) in ('确定', '取消') for t, *_ in ROWS[name])]
        self.assertEqual(len(dialogs), 50)
        for name in dialogs:
            self.assertEqual(self.judge(fixtures.paste(LIT), *map(tuple, ROWS[name]))[:2], ('dialog', 'dialog_or_menu'), name)

    def test_the_words_of_the_key_at_another_place_are_a_dialog(self):
        """A question `離開預覽？` in the middle, or the key drawn at another place."""
        for text, x, y in (('離開預覽', 540, 1240), ('離開预', 540, 245), ('是否離開預覽', 162, 245), ('離開戰鬥', 162, 245), ('離開预', 162, 300)):
            self.assertEqual(self.judge(fixtures.paste(LIT), LABEL, HP, (text, .9, x, y))[:2], ('dialog', 'dialog_or_menu'), (text, x, y))

    def test_the_words_without_the_picture_are_a_dialog(self):
        """The text alone never opens the screen: no key, a moved key, a covered key, the key of the editor."""
        moved = np.roll(fixtures.paste(LIT), 4, axis=1)
        covered = fixtures.paste(LIT)
        covered[113:133, 95:114] = 0
        for name, frame in (('nothing', np.zeros((1170, 540, 3), np.uint8)), ('moved', moved), ('covered', covered), ('editor', fixtures.paste(key('the editor: the key')))):
            state, loop, data = self.judge(frame, LABEL, HP)
            self.assertEqual((state, loop, data['preview']), ('dialog', 'dialog_or_menu', None), name)

    def test_a_dim_key_is_never_a_battle_screen(self):
        """Whatever OCR reads: 127 of the 298 recorded frames with a dim key read `battle` before this order (the key was read below the score limit)."""
        for crop, row in KEYS:
            if row['key'] != 'dim':
                continue
            for label in (LABEL, ('離開预', .739, 162, 245), ('離開预覺', .57, 161, 245), None):
                state, loop, data = self.judge(fixtures.paste(crop), *([label] if label else []), HP)
                self.assertEqual((state, loop, data['preview']), ('other', 'preview_busy', 'busy'), (row['shows'], label))
            self.assertEqual(self.judge(fixtures.paste(crop), LABEL, HP, ('確定', .99, 340, 1640), ('取消', .99, 740, 1640))[:2], ('dialog', 'dialog_or_menu'), row['shows'])

    def test_a_dim_key_and_a_selection_prompt_keep_the_stop_of_the_prompt(self):
        frame = prompts.paint(fixtures.paste(DIM), 'phone-heart/s5.png')
        self.assertEqual(selection_prompt.read(frame).state, 'open')
        for label in (LABEL, ('離開预覺', .64, 161, 245)):
            state, loop, data = self.judge(frame, label, HP)
            self.assertEqual((state, loop, data['preview']), ('battle', 'battle', 'prompt'))   # the word of the screen before this order, when OCR read the key badly
            with self.assertRaisesRegex(turn.Stop, '^selection_prompt:'):   # what the loop does next, before any plan
                turn.no_selection_prompt(frame)
            self.assertEqual(status.read_board(frame)[0], status.PROMPT_BOARD)
        self.assertEqual(self.judge(frame, LABEL, HP, ('取消', .9, 540, 1640))[0], 'dialog')

    def test_other_stops_come_first(self):
        lit, dim = fixtures.paste(LIT), fixtures.paste(DIM)
        self.assertEqual(self.judge(lit, LABEL)[:2], ('other', 'unknown_team_hp'))                                        # a popup without a word covers the HP strip
        self.assertEqual(self.judge(lit, LABEL, ('100/1000', .99, 800, 1218))[1], 'low_team_hp')
        self.assertEqual(self.judge(lit, LABEL, HP, ('Battle 02/05', .9, 540, 780))[:2], ('other', 'wave_transition'))
        self.assertEqual(self.judge(dim, LABEL, HP, ('Battle 02/05', .9, 540, 780))[:2], ('other', 'wave_transition'))   # the banner has its own word
        self.assertEqual(self.judge(dim, LABEL, HP, ('背包已滿', .9, 540, 900))[:2], ('dialog', 'warning_or_unreadable_scan'))
        self.assertEqual(self.judge(lit)[:2], ('?', 'warning_or_unreadable_scan'))                                         # OCR read nothing at all

    def test_a_screen_without_the_key_is_judged_as_before(self):
        plain = np.zeros((1170, 540, 3), np.uint8)
        state, loop, data = self.judge(plain, HP)
        self.assertEqual((state, loop, data['preview']), ('battle', 'battle', None))
        self.assertEqual(self.judge(plain, HP, ('離開', .9, 540, 1240))[:2], ('dialog', 'dialog_or_menu'))

    def test_a_scan_without_the_field_is_judged_as_before(self):
        """Test doubles and saved scans of older runs have no `preview`."""
        data = scan(np.zeros((1170, 540, 3), np.uint8), HP)
        del data['preview']
        self.assertEqual((status.screen_state(data), turn.hud_state(data, Floor)), ('battle', 'battle'))


class TheCount(unittest.TestCase):
    """Work order 144 (issue #116): a row of a dialog can hold a count of the account. The refill offer (relic9/s1b.png) says how many Magic Stones are left after it. The file holds NEUTRAL there, the builder
    writes it by itself, and the decision reads the words, the score and the place of the row, never the number. A count meets the sentence at run time only. It is one of MADE_UP of
    docs/shared-harness/test_privacy.py (numbers that no local recording has; its class MadeUpNumbers reads this class), or a test takes every count of one to three digits, or a part of them in equal steps."""
    FRAME, ROW, SEEN = 'relic9/s1b.png', '使用後將剩餘{}粒魔法石', (.959, 614, 1042)   # the score and the place that OCR gave
    COUNTS, FULL_WIDTH = ('98207', '98,207', '982,407,915'), {0x30 + n: 0xFF10 + n for n in range(10)}   # made up. The digits as a full-width font has them

    def test_every_number_of_the_file_is_neutral_or_a_constant_of_the_game(self):
        self.assertIn([self.ROW.format(fixtures.NEUTRAL), *self.SEEN], ROWS[self.FRAME])
        numbers = {text for rows in ROWS.values() for text, *_ in rows if re.search(r'\d', text) and not re.fullmatch(r'\d{1,4}/1000', text)}   # N/1000: the team HP
        self.assertEqual(numbers, {*fixtures.CONSTANTS, self.ROW.format(fixtures.NEUTRAL)})

    def test_the_row_is_a_refill_offer_with_any_count(self):
        """With the other rows of the dialog, and alone over a readable HP number (then nothing else on the screen says dialog): the same words, the same warning, the same stop."""
        plain, others = np.zeros((1170, 540, 3), np.uint8), [tuple(row) for row in ROWS[self.FRAME] if row[0] != self.ROW.format(fixtures.NEUTRAL)]
        self.assertEqual(len(others), 3)
        self.assertEqual(judge(plain, HP)[:2], ('battle', 'battle'))
        for count in (fixtures.NEUTRAL, *self.COUNTS, *range(0, 1000, 37), '', 'l'):   # '', l: OCR lost the digit or read a letter
            text = self.ROW.format(count)
            for rows, warnings in (([(text, *self.SEEN), HP], [text]), ([others[0], (text, *self.SEEN), *others[1:]], [others[0][0], text])):
                state, loop, data = judge(plain, *rows)
                self.assertEqual((state, loop, data['warnings']), ('dialog', 'warning_or_unreadable_scan', warnings), 'the neutral count' if count == fixtures.NEUTRAL else 'another count')

    def test_the_builder_writes_the_neutral_count_by_itself(self):
        """make_wo133_fixtures.decision_rows is the only way of a row into the file: whatever count OCR reads, in the recorded sentence or in one that nobody recorded yet."""
        for read in (self.ROW, '使用后将剩余{}粒魔法石', '使用後将剩馀{}粒魔法石', '現有魔法石：{}', '{}粒魔法石', '獲贈{}粒魔法石', '背包上限已滿 {}', '分解 ({})', '確定購買 {}'):
            for count in (*self.COUNTS, *range(0, 1000, 1 if read == self.ROW else 37), self.COUNTS[0].translate(self.FULL_WIDTH)):
                if read.format(count) not in fixtures.CONSTANTS:   # 獲贈 and the one stone of the reward: a number of the game
                    self.assertEqual(fixtures.decision_rows([(read.format(count), .9594, 613.6, 1042.3)]), [[read.format(fixtures.NEUTRAL), *self.SEEN]], read)
        for count in (*(f' {n} ' for n in range(0, 1000, 37)), 'l', 'IO'):   # between 剩餘 and 粒 also what is no digit
            self.assertEqual(fixtures.decision_rows([(self.ROW.format(count), .9594, 613.6, 1042.3)]), [[self.ROW.format(fixtures.NEUTRAL), *self.SEEN]])
        both = '背包上限已滿 {0}/{0}'
        self.assertEqual(fixtures.decision_rows([(both.format(self.COUNTS[0]), .9, 540, 700)]), [[both.format(fixtures.NEUTRAL), .9, 540, 700]])

    def test_the_builder_keeps_the_constants_and_every_word(self):
        for text in (*fixtures.CONSTANTS, '以 1 粒魔法石完全回復體力', '確定', '背包上限已滿', '離開預', 'Battle'):
            self.assertEqual(fixtures.decision_rows([(text, .9, 540, 700)]), [[text, .9, 540, 700]])
        words = '剩餘魔法石 {} 粒'   # a word between 剩餘 and the count stays: the decision reads it
        self.assertEqual(fixtures.decision_rows([(words.format(self.COUNTS[0]), .9, 540, 700)]), [[words.format(fixtures.NEUTRAL), .9, 540, 700]])

    def test_a_rebuild_changes_no_row(self):
        """The builder gives each row of the file back as it stands there."""
        for name, rows in ROWS.items():
            self.assertEqual(fixtures.decision_rows(rows), rows, name)


class TheStatusLine(unittest.TestCase):
    def line(self, crop, *rows):
        return status.build(fixtures.paste(crop), reader(*rows))

    def test_a_dim_key_says_why(self):
        text = self.line(DIM, LABEL, HP)
        self.assertIn(' board=not-a-board screen=other ', text)
        self.assertTrue(text.endswith(' other=preview_busy'), text)
        self.assertIn('dialog=确定', self.line(DIM, LABEL, HP, ('確定', .99, 340, 1640)))
        self.assertNotIn('other=', self.line(DIM, LABEL, HP, ('確定', .99, 340, 1640)))

    def test_the_read_step_counts_on_the_lit_screen_only(self):
        """The read of the arena rule (`--defender NAME`): before this order it was refused on 36 of 55 recorded free-stage frames, because the key read as a dialog."""
        import wave_change
        board = np.full((1170, 540, 3), 160, np.uint8)
        for crop, rows, recorded in ((LIT, (LABEL, HP), True), (DIM, (LABEL, HP), False), (DIM, (('離開预覺', .57, 161, 245), HP), False), (LIT, (LABEL, HP, ('取消', .9, 540, 1640)), False),
                                     (LIT, (LABEL,), False)):
            with self.subTest(rows=rows, dim=crop is DIM), tempfile.TemporaryDirectory() as tmp:
                frame = fixtures.paste(crop, board)
                data = scan(frame, *rows)
                _, lines = status.wave_signal(tmp, frame, None, data, status.screen_state(data), read='起結有序', arena=True)
                self.assertEqual(any(line.startswith('READ_NOT_RECORDED') for line in lines), not recorded)
                self.assertEqual((wave_change.load_state(tmp) or {}).get('defender'), '起結有序' if recorded else None)


@unittest.skipUnless((Path(os.environ.get('TOS_SHOTS') or turn.PHONE / 'screenshots') / 'free-1218/b_goend/s1.png').is_file(), 'the local recordings are not on this machine')
class RecordedFrames(unittest.TestCase):
    """The tables of the order on the real pixels, with the rows that the real OCR read (rows.json)."""
    @classmethod
    def setUpClass(cls):
        shots = Path(os.environ.get('TOS_SHOTS') or turn.PHONE / 'screenshots')
        cls.data = {}
        for group in ('free55', 'dialogs', 'busy', 'prompts'):
            for name in FRAMES[group]:
                frame = status.small_frame(status.load(shots / name))
                if name not in cls.data:
                    cls.data[name] = frame, scan(frame, *map(tuple, ROWS[name]))

    def test_the_55_free_stage_frames_are_the_battle_screen(self):
        self.assertEqual(len(FRAMES['free55']), 55)
        for name in FRAMES['free55']:
            frame, data = self.data[name]
            with self.subTest(name):
                self.assertEqual((status.screen_state(data), turn.hud_state(data, Floor), data['dialog']), ('battle', 'battle', []))
                self.assertEqual(data['preview'], 'prompt' if selection_prompt.read(frame).state else 'ready')

    def test_36_of_them_were_a_dialog_before(self):
        """The words of the key above the score limit: what the scan of master called a dialog."""
        self.assertEqual(sum(any(screen.preview_label(t, x, y) and s >= .75 for t, s, x, y in ROWS[name]) for name in FRAMES['free55']), 36)

    def test_no_dialog_became_a_board(self):
        for name in FRAMES['dialogs']:
            _, data = self.data[name]
            with self.subTest(name):
                self.assertIsNone(data['preview'])   # not the free stage: this order changes nothing there
                if name in FALSE_BATTLE:
                    continue
                self.assertNotEqual(status.screen_state(data), 'battle')
                with self.assertRaises(turn.Stop):
                    turn.hud_state(data, Floor)

    def test_the_story_dialog_is_stopped_by_the_board_reader(self):
        """Its HP strip stays readable, so the screen word is `battle` (before this order too). The board under it is dark: no reader takes it for a board (work order 116)."""
        import special_cells
        for name in FALSE_BATTLE[1:]:
            frame, data = self.data[name]
            self.assertEqual(status.screen_state(data), 'battle')
            flagged = special_cells.inspect(frame, detail=True)
            self.assertEqual({label for _, _, label in flagged}, {'Dim'})
            self.assertEqual(len(flagged), 30)

    def test_no_busy_free_stage_frame_is_a_board(self):
        """Skill dialogs, the loading panel, the banner, the dissolve, GAME OVER, the fade between lit and dim."""
        words = 0
        for name in FRAMES['busy']:
            frame, data = self.data[name]
            with self.subTest(name):
                self.assertEqual(data['preview'], 'busy')
                self.assertIn(status.screen_state(data), ('dialog', 'other'))
                with self.assertRaises(turn.Stop):
                    turn.hud_state(data, Floor)
                words += status.screen_state(data) == 'dialog'
        self.assertEqual(words, 50)   # every skill dialog still reads as a dialog, by the words of its own keys

    def test_every_open_prompt_keeps_its_own_stop(self):
        for name in FRAMES['prompts']:
            frame, data = self.data[name]
            with self.subTest(name):
                self.assertEqual(data['preview'], 'prompt')
                self.assertIn(status.screen_state(data), ('battle', 'other'))   # other: OCR did not read the HP (5 emulator frames)
                self.assertTrue((selection_prompt.problem(frame) or '').startswith('selection_prompt'))


if __name__ == '__main__':
    unittest.main()
