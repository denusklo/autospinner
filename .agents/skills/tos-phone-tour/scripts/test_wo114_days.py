"""Work order 114 round 2 (review 114, High): the defender ICON on every recorded arena day, the dialog of the same wave as the truth (`replay114_days.py`).

The truth is `fixtures/defender/day_truth.json` (per wave: the key of the defender list, the colours and the numbers that the dialog text names; no name and no text). The classes that need the
recordings of the main folder (`phone/screenshots`) are skipped without them and say so: `Days` (five days, the frames whose NAME says their wave) and `Relic` (the six frames of the rainbow
orb on the relic stage). `Truth` needs no recording. The whole table, with the frames whose name does not say the wave, is `python replay114_days.py` (about eight minutes).

The measured table (right / stop / WRONG per day; WRONG must be 0) is in REPORT.md, section Work order 114 round 3.
"""
import json
import os
from pathlib import Path
import re
import unittest

import replay114_days as days

SHOTS = Path(os.environ.get('TOS_SHOTS') or 'C:/Projects/autospinner/phone/screenshots')
HAVE = (SHOTS / 'arena-1216' / 'b1' / 'w4t.png').is_file() and (SHOTS / 'arena-1217' / 'b4' / 'w1t.png').is_file() and (SHOTS / 'sat-1212' / 'relic' / '270-cap.png').is_file()
os.environ.setdefault('TOS_SHOTS', str(SHOTS))


class Truth(unittest.TestCase):
    def test_the_truth_file_has_no_text_and_no_name(self):
        raw = days.TRUTH_FILE.read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'[\u2e80-\u9fff\uff00-\uffef]', raw), 'the truth file holds a Chinese character (a name or a text of a dialog)')
        data = json.loads(raw)
        self.assertEqual(sorted(data), sorted(days.DAYS))
        waves = sum(len(v) for v in data.values())
        self.assertEqual(waves, 20 + 25 + 42 + 25 + 24)

    def test_the_swords_dialogs_of_three_colours_say_the_colour_and_the_judge_takes_it_from_the_text(self):
        data = json.loads(days.TRUTH_FILE.read_text(encoding='utf-8'))
        colours = {''.join(t['colours']) for day in data.values() for truths in day.values() for t in truths if t['key'] is None and 'first_no_colour:' in t['text']}
        self.assertTrue({'d', 'f', 'l'} <= colours, colours)   # 志村新八 Dark, 庸子 Fire, 真崎杏子 Light are recorded
        truth = [dict(key=None, colours='d', numbers=[], text=['first_no_colour:', 'first_no:d'])]
        self.assertEqual(days.judge('first_no_colour', truth)[0], 'right')
        self.assertEqual(days.judge('first_no:d', truth)[0], 'right')
        self.assertEqual(days.judge('first_no:l', truth)[0], 'WRONG')   # the old reading of the swords on a Dark dialog
        self.assertEqual(days.judge('unknown', truth)[0], 'stop')

    def test_a_conversion_that_goes_on_without_its_ban_is_wrong_and_the_stop_is_a_stop_not_right(self):
        """Review 114 round 2 (Medium 2): the judge counted a bare `convert` as right on a dialog that bans Dark in the first batch."""
        for truth in (dict(key='first-no-colour', colours='d', numbers=['0', '1'], text=[]), dict(key='tsukuyomi', colours='d', numbers=['0', '1'], text=[]),
                      dict(key=None, colours='d', numbers=[], text=['convert:', 'first_no:d'])):
            verdict, why = days.judge('convert', [truth])
            self.assertEqual(verdict, 'WRONG', truth)
            self.assertIn('NO BAN', why)
            self.assertEqual(days.judge('convert_unread', [truth])[0], 'stop')
            self.assertEqual(days.judge('convert+first_no:d@slot2', [truth])[0], 'right')
            self.assertEqual(days.judge('convert+first_no:l@slot2', [truth])[0], 'WRONG')

    def test_the_judge_refuses_a_number_or_colour_that_the_text_does_not_name(self):
        entry = [dict(key='combo-side-mark', colours='', numbers=['5', '6'], text=[])]
        self.assertEqual(days.judge('combo_floor:6', entry)[0], 'right')
        self.assertEqual(days.judge('combo_floor:8', entry)[0], 'WRONG')
        accumulate = [dict(key='n-rune-shield', colours='g', numbers=['10'], text=[])]
        self.assertEqual(days.judge('accumulate:g', accumulate)[0], 'right')
        self.assertEqual(days.judge('accumulate:l', accumulate)[0], 'WRONG')


@unittest.skipUnless(HAVE, 'the recordings arena-1214b/1214c/1215/1216/1217 and sat-1212/relic are not on this machine (set TOS_SHOTS)')
class Days(unittest.TestCase):
    """The frames whose file name says their wave (`wN`, `wN-e`, `wN-x`, `wN-skill`, `wNt`): judged against the dialog of that wave. Measured at the head of round 3 (exact frames: right / stop /
    WRONG / CHECK): see WANT."""

    # day -> (right, stop, CHECK) of the exact frames (arena-1217 has one more frame without a dialog); WRONG is 0 on every day
    WANT = {'arena-1214b': (20, 0, 0), 'arena-1214c': (24, 28, 0), 'arena-1215': (82, 6, 0), 'arena-1216': (20, 27, 0), 'arena-1217': (48, 32, 0)}

    def table(self, day):
        return days.rows(day, days.load_truth(day), exact_only=True)

    def check(self, day):
        table = self.table(day)
        count = days.summary(table)
        wrong = [r for r in table if r[5] == 'WRONG']
        self.assertEqual(wrong, [], (day, wrong[:5]))
        self.assertEqual((count['right'], count['stop'], count['CHECK']), self.WANT[day], (day, count))

    def test_arena_1214b(self):
        self.check('arena-1214b')

    def test_arena_1214c(self):
        self.check('arena-1214c')

    def test_arena_1215(self):
        self.check('arena-1215')

    def test_arena_1216(self):
        self.check('arena-1216')

    def test_arena_1217(self):
        self.check('arena-1217')


@unittest.skipUnless(HAVE, 'the recordings are not on this machine (set TOS_SHOTS)')
class Relic(unittest.TestCase):
    """The rainbow orb as the first icon of wave 5 of the relic stage 淪喪於光芒 (no dialog was recorded; the operator's note names no disguise): the tool STOPS there and gives no flag. What the skill
    says is an owner question (REPORT.md, Work order 114 round 2)."""

    FRAMES = ('270-cap.png', 'cmd-w4b2c-after.png', 'w5c.ref.png', 'w5m1d.ref.raw', 'drag-gate-1797117058368640900.raw', 'drag-gate-1797117122610194000.raw')

    def test_the_six_recorded_frames_stop_with_no_flag(self):
        for name in self.FRAMES:
            r = days.defender.read(days.frame_of(SHOTS / 'sat-1212' / 'relic' / name))
            self.assertEqual((r.kind, r.stop, r.flags), ('disguise', True, ()), (name, r.line()))


if __name__ == '__main__':
    unittest.main()
