"""Tests of custom_stage.py (issue #31): the serial, the keyboard over the results of the search, the names. No device and no reader: the boxes below are what the reader gave for the recorded
screens of the emulator (2026-12-13 and 2026-12-14, phone/screenshots/emulator, local). They show no account data."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import custom_stage as cs
import make_custom_stage_fixtures as made
import replay133

# (text, x, y) of the reader on the lower half of the screen
BIG = [('遥選人技能', 540, 1198), ('技能', 156, 1297), ('OK', 978, 1426)]                    # heart/cs/180542-007-results.png: the big keyboard covers the results ("no result" in the old tool)
BAR = [('toolbar', 452, 1183), ('OK', 978, 2194)]                                            # fog/cs-run/145226-004-paste.png: the floating bar covers the search box
RESULTS = [('遥選人技能', 540, 1197), ('技能', 155, 1296), ('角色狀熊', 541, 1418), ('ACT', 106, 1624), ('人效果', 540, 1774)]   # heart/e1.png: the same search without the keyboard
EMPTY = [('遥選人技能', 540, 1197), ('防盾', 156, 1297), ('此列表没有内容', 540, 1748)]      # heart/e9.png: the search for the name that the list had


def frame(boxes):
    fr = cs.Frame(Path('screen.png'), None)
    fr._boxes = [dict(text=t, x=x, y=y, x1=x - 20, x2=x + 20, y1=y - 15, y2=y + 15, score=1.0) for t, x, y in boxes]
    return fr


class Device:
    """Gives the frames one after the other and keeps the taps."""

    def __init__(self, *frames):
        self.frames, self.taps = list(frames), []

    def cap(self, tag='f'):
        return self.frames.pop(0)

    def tap(self, x, y, why):
        self.taps.append((x, y))

    def log(self, text):
        pass


@patch.object(cs.time, 'sleep', lambda s: None)
class Keyboard(unittest.TestCase):
    def test_the_ok_key_of_the_big_keyboard_and_of_the_floating_bar(self):
        for boxes, at in ((BIG, (978, 1426)), (BAR, (978, 2194))):
            ok = cs.keyboard_ok(frame(boxes))
            self.assertEqual((ok['x'], ok['y']), at)
            after = frame(RESULTS)
            device = Device(after)
            self.assertIs(cs.close_keyboard(device, frame(boxes), 'results'), after)
            self.assertEqual(device.taps, [at])

    def test_without_a_keyboard_nothing_is_tapped(self):
        for boxes in (RESULTS, EMPTY):
            device, now = Device(), frame(boxes)
            self.assertIs(cs.close_keyboard(device, now, 'results'), now)
            self.assertEqual(device.taps, [])

    def test_a_keyboard_that_stays_stops_the_tool(self):
        device = Device(*(frame(BIG) for _ in range(3)))
        with self.assertRaisesRegex(cs.Stop, 'the keyboard does not close'):
            cs.close_keyboard(device, frame(BIG), 'results')
        self.assertEqual(len(device.taps), 3)

    def test_the_way_back_to_the_editor_closes_it_first(self):
        editor = frame([('角色剪貼板', 196, 1637), ('另存新檔', 652, 1820)])
        device = Device(editor)
        self.assertIs(cs.to_editor(device, frame(BIG)), editor)
        self.assertEqual(device.taps, [(978, 1426)])


PREP = json.loads((made.OUT / 'prep.json').read_text(encoding='utf-8'))
FLAGS = np.split(cv2.imread(str(made.OUT / 'prep.png')), len(PREP))
REAL, PREVIEW = [i for i, p in enumerate(PREP) if p['real']], next(i for i, p in enumerate(PREP) if not p['real'])
EDITOR = [('進入預覽', 160, 250), ('角色剪貼板', 196, 1637), ('另存新檔', 652, 1820)]
BOARD = [('離開預覽', 162, 245), ('重置技能', 540, 2190)]
SHOTS = replay133.shots()


def prep(words, flag=None):
    """The 戰鬥準備 of the recorded screen WORDS, with the flag of the recorded screen FLAG (the same one without it)."""
    fr = frame([tuple(b) for b in PREP[words]['boxes']])
    fr.img = np.zeros((2340, 1080, 3), np.uint8)
    x1, y1, x2, y2 = made.ROW
    fr.img[y1:y2, x1:x2] = FLAGS[words if flag is None else flag]
    return fr


@patch.object(cs.time, 'sleep', lambda s: None)
class Play(unittest.TestCase):
    """Issue #203 (review of group H, L2): `play` took each 戰鬥準備 for the one of the free preview. On a real stage its 確定 starts the battle and takes stamina."""

    def play(self, *frames):
        """The taps of `play` that starts on the first of the FRAMES, and its stop (None: the board came)."""
        with tempfile.TemporaryDirectory() as folder:
            board = frame(BOARD)
            board.path = Path(folder) / 'board.png'
            board.path.write_bytes(b'x')
            device = Device(*frames[1:], board)
            device.run = Path(folder)
            try:
                cs.cmd_play(device, SimpleNamespace(no_save=True), frames[0])
            except cs.Stop as stop:
                return device.taps, str(stop)
            return device.taps, None

    def test_the_battle_preparation_of_a_real_stage_gets_no_tap(self):
        self.assertEqual(len(REAL), 6)
        for i in REAL:
            with self.subTest(PREP[i]['source']):
                self.assertTrue(cs.is_state(prep(i), 'battle_prep'))   # the state alone does not tell the two apart
                taps, stop = self.play(prep(i))
                self.assertEqual(taps, [])
                self.assertIn('not the one of the free preview', stop)

    def test_the_free_preview_is_played(self):
        self.assertEqual(self.play(prep(PREVIEW)), ([(888, 2236)], None))

    def test_both_signs_are_needed(self):
        self.assertTrue(any('DEFAULT' in text for i in REAL for text, _, _ in PREP[i]['boxes']), 'a real stage with DEFAULT TEAM is one of the six')
        for i in REAL:
            self.assertEqual(self.play(prep(PREVIEW, flag=i))[0], [], 'DEFAULT TEAM, and the name of a stage on the flag')
        own_team = next(i for i in REAL if not any('DEFAULT' in text for text, _, _ in PREP[i]['boxes']))
        self.assertEqual(self.play(prep(own_team, flag=PREVIEW))[0], [], 'an empty flag, and the own team')
        no_picture = prep(PREVIEW)
        no_picture.img = None
        self.assertEqual(self.play(no_picture)[0], [])

    def test_after_its_own_tap_on_the_preview_key(self):
        """From the editor the command opens the preview itself: the 戰鬥準備 that comes is that one, with each team."""
        own_team = next(i for i in REAL if not any('DEFAULT' in text for text, _, _ in PREP[i]['boxes']))
        for screen in (prep(PREVIEW), prep(own_team, flag=PREVIEW)):
            self.assertEqual(self.play(frame(EDITOR), screen), ([(144, 252), (888, 2236)], None))

    @unittest.skipUnless(SHOTS, 'the recordings are not on this machine')
    def test_the_recorded_screens_through_the_real_reader(self):
        previews = [p for p in sorted((SHOTS / 'emulator').rglob('*prep*.png'))]
        if not previews or not all((SHOTS / name).is_file() for name in made.REAL):
            self.skipTest('the recorded screens are not on this machine')
        for name in made.REAL:
            with self.subTest(name):
                taps, stop = self.play(cs.Frame(SHOTS / name, cv2.imread(str(SHOTS / name))))
                self.assertEqual(taps, [])
                self.assertIn('not the one of the free preview', stop)
        played = 0
        for path in previews[::6]:
            fr = cs.Frame(path, cv2.imread(str(path)))
            if cs.is_state(fr, 'battle_prep'):   # some of these pictures still show the editor
                played += 1
                taps, stop = self.play(fr)
                self.assertEqual((len(taps), stop), (1, None), path.name)
        self.assertGreater(played, 3)


class Search(unittest.TestCase):
    """cmd_set_skill up to the results: the panels before it are stand-ins."""

    def run_it(self, name, *frames):
        device, said = Device(*frames), {}
        device.key = lambda code, why: said.update(key=code)
        panel = lambda *a: (frame(RESULTS), 1197)
        with patch.multiple(cs, is_state=lambda fr, s: s == 'editor', goto_wave=lambda d, fr, w: fr, open_enemy=panel, stable_panel=panel, clear_slots=lambda d, fr, ty: fr, slot_filled=lambda fr, ty: [False] * 5,
                            title_y=lambda fr, label: 1197, wait_state=lambda *a: frame(RESULTS), set_clipboard=lambda text: said.update(text=text), list_cards=lambda fr: [],
                            find_tiles=lambda fr: [(106, 1590)] if any(b['text'] == 'ACT' for b in fr.boxes) else [], pick_from_list=self.reached), patch.object(cs.time, 'sleep', lambda s: None):
            args = type('Args', (), dict(name=name, detail='5 回合', wave=1, no_save=True))
            try:
                cs.cmd_set_skill(device, args, frame(RESULTS))
            except cs.Stop as stop:
                said['stop'] = str(stop)
        return said, device.taps

    @staticmethod
    def reached(device, fr, name, detail):
        raise cs.Stop('the list is open')

    def test_the_recorded_stop_is_gone(self):
        """2026-12-14, 18:05:43: `STOP: search '技能': no result`. The results were there, under the big keyboard."""
        said, taps = self.run_it('技能', frame(BIG), frame(RESULTS), frame(RESULTS))
        self.assertEqual((said['text'], said['key'], said['stop']), ('技能', 279, 'the list is open'))
        self.assertEqual(taps[-2:], [(978, 1426), (106, 1590)], 'the OK key, then the first icon of the results')

    def test_an_empty_list_is_named(self):
        said, taps = self.run_it('防盾50%', frame([('防禦盾', 156, 1297), ('OK', 978, 1426)]), frame(EMPTY))
        self.assertEqual((said['text'], said['stop']), ('防禦盾', "search '防禦盾': no result (the game says that the list is empty) (screen.png)"))
        self.assertEqual(taps[-1], (978, 1426), 'nothing is picked')


class Names(unittest.TestCase):
    def test_a_name_of_the_list_gives_the_search_of_the_game(self):
        for name, text in (('鋼縛-技能', '錮縛'), ('鋼縛－技能、攻擊', '錮縛'), ('縛－人技能', '錮縛'), ('錮縛 - 技能', '錮縛'), ('防盾50%', '防禦盾'), ('防禦盾 50%', '防禦盾'), ('光以外弱攻25%', '光以外弱攻'),
                           ('凍結之光', '凍結之光'), ('凍結之光－符石轉光', '凍結之光'), ('迷霧', '迷霧'), ('防崩壞', '防崩壞'), ('100連', '100連')):
            with self.subTest(name):
                self.assertEqual(cs.search_text(name), text)

    def test_the_reads_of_one_name_are_that_name_and_no_other(self):
        for read in ('【缚-技能】', '【鋼-技能】', '【-技能】', '【錮縛 - 技能】'):   # heart/e2.png and e5.png: the reader on 【錮縛 - 技能】
            for name in ('錮縛 - 技能', '鋼縛-技能'):
                self.assertTrue(cs.name_match(name, read.strip('【】')), (name, read))
        self.assertTrue(cs.name_match('防禦盾', '防盾50%'))
        for name, other in (('錮縛 - 技能', '鋼-木技能'), ('鋼縛-技能', '鋼縛-木技能'), ('錮縛 - 技能', '防盾50%'), ('防禦盾', '防崩壞'), ('防禦盾', '盾'), ('迷霧', '移形換影'),
                            ('錮縛 - 步一傷50,000點', '—步一傷50,000點')):   # the long dash is the 一 of 一步一傷
            self.assertFalse(cs.name_match(name, other), (name, other))


class Serial(unittest.TestCase):
    def test_only_an_emulator_gets_a_call(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cs.sp, 'run', side_effect=AssertionError('a call to a device')):
            for serial in ('FAKE0001', '192.0.2.9:5555', 'emulator-5554:5555', '', None):
                with self.subTest(serial), self.assertRaisesRegex(SystemExit, 'is not an emulator'):
                    cs.Dev(serial, Path(tmp) / 'run')
            self.assertFalse((Path(tmp) / 'run').exists())
            self.assertEqual(cs.Dev('emulator-5554', Path(tmp) / 'run').adb[-2:], ['-s', 'emulator-5554'])

    def test_the_picture_of_the_icon_frame_is_there(self):
        self.assertEqual(cs.tile_template()[0].shape, (169, 169))


if __name__ == '__main__':
    unittest.main()
