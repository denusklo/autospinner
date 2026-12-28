"""Work order 98 (issue 68): the three findings of the first supervised run of stage_entry.py (2026-12-20, `arena-task/LIVE-TOOLS-2.md`). No phone, no wall clock.

(4) The row tap went out on a frame that was 2.45 s old: the entry classifies by OCR (seconds), its limits were 8 s for the look and 6 s at the SEND, and only 確定 had the rule of 1.2 s (review 95 M7).
    Now EVERY input (tap and swipe; the tool has no key input) goes out in this order: the slow checks on a frame, then a NEW pair of equal captures that show the same pixels as that frame, at most 1.2 s old at the SEND.
    The tests: a fake clock where an OCR costs 3 s and a capture 0.5 s; every SEND line of a whole entry says an age of at most 1.2 s; the same run with the new rule switched off is caught by the same check; a screen that
    changes between the slow checks and the input stops the entry with no input; a source test that nothing sends an input around `Pilot._deliver`.
(5) The stage name on the row: `祭记永生果實` (祀 read as 记) and `書寫命運卷` (the last glyph 軸 dropped) were refused. Now the best of the rows ON THE SCREEN must be clear (a margin over the second best; a tie or a
    weak best stops with both names), a dropped glyph reads (also the last one, except where the last glyph is the element that tells sibling stages apart), a substitution reads only as a LISTED pair that names its frame.
(6) The USB link dropped during a tap and the tap landed. An adb failure in the middle of an input is `INPUT UNCERTAIN`: the tool stops, says "may have been sent: inspect the phone" and never sends it again.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import types
import unittest
from unittest import mock

import cv2
import numpy as np

import ocr_cache
ocr_cache.install()

import entry_support as E  # noqa: E402
import helper  # noqa: E402
import stage_entry as SE  # noqa: E402
import stage_info as SI  # noqa: E402
import test_wo95_entry as W95  # noqa: E402

HERE = Path(__file__).resolve().parent
BOXES = json.loads((HERE / 'fixtures' / 'wo98' / 'stagelist-boxes.json').read_text(encoding='utf-8'))
CONF = json.loads((HERE / 'fixtures' / 'entry' / 'ocr-confusions.json').read_text(encoding='utf-8'))
HAVE = E.have_archive()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    perf_counter = monotonic

    def sleep(self, s):
        self.t += s


def fake_time(clock):
    import time
    return types.SimpleNamespace(monotonic=clock.monotonic, perf_counter=clock.perf_counter, sleep=clock.sleep, strftime=time.strftime)


class SlowEyes(SE.Eyes):
    """An OCR that costs seconds (fake ones): the reason why the entry cannot classify by OCR inside 1.2 s."""
    clock = None
    cost = 3.0
    calls = 0

    last = None

    def ocr(self, frame, x=0, y=0):
        out = super().ocr(frame, x, y)
        if frame is not SlowEyes.last:   # the first read of a capture costs `cost` fake seconds (a capture is a new object even when its pixels are the same: pessimistic against the memory of the real Eyes)
            SlowEyes.calls += 1
            SlowEyes.clock.t += SlowEyes.cost
        SlowEyes.last = frame
        return out


def timed_phone(phone, clock, cost):
    orig = phone.capture

    def capture():
        clock.t += cost
        return orig()
    phone.capture = capture
    phone.kind = 'raw'
    return phone


def ages(r):
    return [float(m) for m in re.findall(r'^SEND .*? frame \d+, ([\d.]+) s old', r.taps_log, re.M)]


# ---------------------------------------------------------------------------------------------------------------- (4)
@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class EveryInputIsYoung(unittest.TestCase):
    def slow_run(self, phone=None, args=(), fast=True, cost=0.5, wrap=None):
        clock = Clock()
        SlowEyes.clock, SlowEyes.calls, SlowEyes.last = clock, 0, None
        phone = timed_phone(phone or E.stone_run(), clock, cost)
        if wrap:
            wrap(phone, clock)
        patches = [mock.patch.object(SI, 'time', fake_time(clock)), mock.patch.object(SE, 'time', fake_time(clock)), mock.patch.object(SE, 'Eyes', SlowEyes)]
        if not fast:
            patches.append(mock.patch.object(SE.EntryPilot, 'fast_check', None))
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            r = W95.run(self, phone, args=list(args))
        return r, clock

    def test_every_send_of_a_whole_entry_is_at_most_1_2_seconds_old(self):
        r, clock = self.slow_run(args=['--confirm'])
        self.assertEqual(r.code, 0, r.text)
        found = ages(r)
        self.assertGreaterEqual(len(found), 6, 'row, helper slot, swipe, helper row, 選擇, 確定')
        self.assertEqual(len(found), len(r.inputs), 'one SEND line per input')
        self.assertGreater(SlowEyes.calls, 5, 'the OCR really ran (and cost fake seconds)')
        for age in found:
            self.assertLessEqual(age, SI.MAX_AGE, r.taps_log)
        self.assertGreater(clock.t - 1000.0, 10 * 3.0, 'the fake OCR took far more than 1.2 s per screen, so the rule is not met by luck')

    def test_the_same_run_without_the_new_rule_is_caught_by_the_same_check(self):
        """The old behaviour (the OCR on the looked frame, the input on that frame within 6 s): the SEND lines say 3 s and more. The check of the test above fails on it."""
        r, _ = self.slow_run(fast=False)
        self.assertEqual(r.code, 0, r.text)
        found = ages(r)
        self.assertTrue(found)
        self.assertTrue(any(a > SI.MAX_AGE for a in found), f'the ages {found}: the old rule let inputs go out on old frames (2.45 s on the phone)')

    def test_the_row_tap_is_young_too(self):
        r, _ = self.slow_run()
        first = re.search(r'^SEND tap (\d+),(\d+) \| stage_list row.*? ([\d.]+) s old', r.taps_log, re.M)
        self.assertIsNotNone(first, r.taps_log)
        self.assertLessEqual(float(first.group(3)), SI.MAX_AGE)

    def test_a_screen_that_changes_between_the_checks_and_the_input_sends_nothing(self):
        """After the slow checks of the stage list the phone shows the dialog 背包上限已滿: the new pair is equal but it is not the screen that was checked: no input."""
        phone = E.stone_run()
        phone.screens['bag'] = [E.load_frame('bag_dialog')]

        def flip(ph, clock):
            orig = ph.capture
            n = [0]

            def capture():
                n[0] += 1
                if n[0] == 5:   # captures 1-2: the look of step 1; 3-4: the look of the row tap (the slow checks); 5 is the first capture of the fast pair
                    ph.goto('bag')
                return orig()
            ph.capture = capture
        r, _ = self.slow_run(phone=phone, wrap=flip)
        self.assertEqual(r.inputs, [], 'no input at all')
        self.assertNotEqual(r.code, 0)
        self.assertTrue(any('nothing was sent' in l for l in r.stop_lines), r.text)
        self.assertTrue(any('not the one that the checks read' in l for l in r.stop_lines), r.text)

    def test_a_capture_that_is_too_slow_for_the_rule_ends_the_entry_with_no_input(self):
        r, _ = self.slow_run(cost=1.3)   # png on the day of the second run
        self.assertEqual(r.inputs, [])
        self.assertNotEqual(r.code, 0)
        self.assertTrue(any('nothing was sent' in l for l in r.stop_lines), r.text)
        self.assertIn('--capture raw', r.text)

    def test_the_confirm_tap_keeps_its_own_stricter_rule(self):
        r, _ = self.slow_run(args=['--confirm'])
        confirm = [l for l in r.taps_log.splitlines() if l.startswith('SEND tap 884,2234')]
        self.assertEqual(len(confirm), 1)
        self.assertLessEqual(float(re.search(r'([\d.]+) s old', confirm[0]).group(1)), SI.MAX_AGE)


class NoInputAroundTheRule(unittest.TestCase):
    def test_only_deliver_sends_an_input(self):
        """Every tap and swipe leaves the tool through `Pilot._deliver` (after the SEND line and the checks). There is no key input at all."""
        for name in ('stage_info.py', 'stage_entry.py', 'replay_stage_info.py'):
            path = HERE / name
            if not path.exists():
                continue
            src = path.read_text(encoding='utf-8')
            calls = re.findall(r'\bdev\.(tap|swipe|key|keyevent|text)\(', src)
            self.assertEqual(calls, [], f'{name}: an input that does not go through Pilot._deliver')
        src = (HERE / 'stage_info.py').read_text(encoding='utf-8')
        self.assertEqual(src.count("getattr(self.dev, name)(*args)"), 1)
        self.assertEqual(len(re.findall(r"self\._deliver\('(tap|swipe)'", src)), 2, 'Pilot.tap and Pilot.swipe')
        device = src.split('class AdbDevice')[1].split('def want_header')[0]
        self.assertEqual(sorted(re.findall(r'    def (\w+)\(self', device)), sorted(['__init__', '_run', 'kind', 'capture', '_input', 'tap', 'swipe']), 'the device has no key input; a new one must be added here and go through _deliver')

    INPUT_NAMES = ('tap', 'swipe', 'key', 'keyevent', 'text')
    INPUT_RECEIVERS = ('self', 'self.p', 'self.guard', 'Guard', 'EntryGuard', 'cls')   # the Pilot (its own tap and swipe), the Pilot of an entry, and the pure guards

    @classmethod
    def input_problems(cls, source, name):
        """The syntax tree of one source file (work order 115, review 98 round 2 finding 6): [text of each problem]. No assignment of `.dev` to a name; no call of tap, swipe, key, keyevent or text on
        ANY object but the Pilot and the guards (INPUT_RECEIVERS): a device in a plain name (`device.tap(...)`, a parameter) is found too; `getattr` on a `.dev` only inside `_deliver`."""
        import ast
        tree = ast.parse(source)
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node

        def inside(node, fn):
            while node in parents:
                node = parents[node]
                if isinstance(node, ast.FunctionDef) and node.name == fn:
                    return True
            return False

        def is_dev(node):
            return isinstance(node, ast.Attribute) and node.attr == 'dev'
        problems = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and is_dev(node.value):
                problems.append(f'{name} line {node.lineno}: `.dev` is assigned to a name (an alias of the device)')
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in cls.INPUT_NAMES and ast.unparse(node.func.value) not in cls.INPUT_RECEIVERS:
                problems.append(f'{name} line {node.lineno}: an input on `{ast.unparse(node.func.value)}` that does not go through the Pilot (Pilot._deliver)')
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr' and node.args and is_dev(node.args[0]):
                reads_kind = len(node.args) > 1 and isinstance(node.args[1], ast.Constant) and node.args[1].value == 'kind'   # the kind of the capture is a read, not an input
                if not (inside(node, '_deliver') or reads_kind):
                    problems.append(f'{name} line {node.lineno}: getattr on the device outside _deliver')
        return problems

    def test_no_alias_and_no_second_delivery_in_the_source(self):
        """Review round 1 (Low): an alias (`d = self.dev; d.tap(...)`) or a second `getattr(self.dev, ...)` was not seen by the text patterns. The syntax tree: no assignment of `.dev` to a name, no call of
        tap, swipe, key, keyevent or text on an object that is not the Pilot or a guard, and `getattr` on a `.dev` only inside `_deliver`."""
        for name in ('stage_info.py', 'stage_entry.py', 'replay_stage_info.py', 'stage_reader.py'):
            path = HERE / name
            if not path.exists():
                continue
            self.assertEqual(self.input_problems(path.read_text(encoding='utf-8'), name), [])

    def test_the_syntax_test_sees_an_alias(self):
        """The test above is not blind (work order 115, review 98 round 2 finding 6): it is the SAME function that runs on a bad source. An alias, a second delivery, a device in a plain name and a
        parameter are all found; a call on the Pilot is not."""
        bad = ('class P:\n    def go(self):\n        d = self.dev\n        d.tap(1, 2)\n    def other(self):\n        getattr(self.dev, "tap")(1, 2)\n'
               '    def third(self, device):\n        device.swipe(1, 2, 3, 4)\n    def fourth(self):\n        phone.keyevent(4)\n')
        problems = self.input_problems(bad, 'bad.py')
        self.assertEqual(len(problems), 5, problems)
        self.assertTrue(any('assigned to a name' in p for p in problems))
        self.assertTrue(any('getattr on the device' in p for p in problems))
        self.assertTrue(any('`device`' in p for p in problems))
        self.assertTrue(any('`phone`' in p for p in problems))
        good = 'class P:\n    def go(self):\n        self.p.tap("row", (1, 2))\n        self.tap(1, 2)\n        self.guard.swipe(1, 2, 3, 4)\n'
        self.assertEqual(self.input_problems(good, 'good.py'), [])

    def test_every_pilot_that_sends_has_the_age_rule(self):
        self.assertIsNone(SI.Pilot.fast_check, 'stage_info: its classification is by pixels, every look is already inside 1.2 s')
        self.assertEqual(SI.Pilot.max_age, SI.MAX_AGE)
        self.assertTrue(callable(SE.EntryPilot.fast_check), 'the entry: the slow checks, then the new pair')
        self.assertEqual(SE.EntryPilot.fast_age, SI.MAX_AGE)


class TheFastFrameIsClassifiedAndTheRowBandIsChecked(unittest.TestCase):
    """Review round 1 (Low): the new pair under an input is not only 'equal' to the read frame: a 戰鬥準備 frame is classified by its pixels too, and the band of the tapped row on the stage list may differ by 200 px at most."""

    def pilot(self):
        p = SE.EntryPilot.__new__(SE.EntryPilot)
        return p

    @unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
    def test_the_row_band(self):
        f = E.load_frame('stage_list')
        looked = SI.Shot(1, f, 'stage_list', 'x')
        p = self.pilot()
        y = 1062
        same = f.copy()
        self.assertTrue(p.fast_check(f, same, looked, (600, y)))
        inside = f.copy()
        inside[y - 20:y + 20, 400:440] = 255   # 1,600 px in the band of the tapped row: the still region (4,500 px) says equal, the band says no
        self.assertTrue(SE.R.view_equal(f, inside, region=SE.STILL_REGION, tol=0.003), 'the old check passes it')
        self.assertFalse(p.fast_check(f, inside, looked, (600, y)))
        outside = f.copy()
        outside[1500:1540, 400:440] = 255   # the same size on another row
        self.assertTrue(p.fast_check(f, outside, looked, (600, y)))

    @unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
    def test_a_prep_frame_is_classified(self):
        f = E.load_frame('prep_1_29')
        looked = SI.Shot(1, f, 'prep_team', 'x')
        p = self.pilot()
        self.assertTrue(p.fast_check(f, f.copy(), looked, (965, 560)))
        wrong = SI.Shot(1, f, 'prep_info', 'x')
        self.assertFalse(p.fast_check(f, f.copy(), wrong, (965, 560)), 'the checked screen was the tab 關卡資訊, the new frame is the tab 隊伍資訊')
        popup = f.copy()
        popup[945:960, 300:500] = 0   # a layer over the tab bar that moves less than 4,500 px (3,000)
        self.assertTrue(SE.R.view_equal(f, popup, region=SE.STILL_REGION, tol=0.003))
        self.assertFalse(p.fast_check(f, popup, looked, (965, 560)))


@unittest.skipUnless(os.path.isfile(str(Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots') / 'free-1218/a_fire/p4.png')), 'local screenshot archive not present (set TOS_SHOTS)')
class TheEntryNamesTheLayout(unittest.TestCase):
    def test_prep_without_the_ability_bar_has_its_own_reason_in_the_entry(self):
        shots = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots')
        frame = SE.R.load(shots / 'free-1218/a_fire/p4.png')
        p = SE.EntryPilot.__new__(SE.EntryPilot)
        screen, why = p.classify(frame)
        self.assertEqual(screen, 'unknown')
        self.assertIn('without the ABILITY bar', why)
        self.assertNotIn('no known screen', why)


# ---------------------------------------------------------------------------------------------------------------- (5)
def rows_of(name='list_a'):
    return SE.read_rows([tuple(b) for b in BOXES[name]['boxes']])


class TheNameOfTheRow(unittest.TestCase):
    def test_the_two_rows_of_the_live_run_are_found(self):
        rows = rows_of()
        self.assertEqual([r['name'] for r in rows], ['引英靈魂', '祭记永生果實', '書寫命運卷', '印證無常北域', '記錄罗神歷史'])
        row, why = SE.judge_rows(rows, '祭祀永生果實')
        self.assertIsNone(why)
        self.assertEqual((row['name'], row['status']), ('祭记永生果實', 'NEW'))
        row, why = SE.judge_rows(rows, '書寫命運卷軸')
        self.assertIsNone(why, 'the last glyph 軸 was dropped')
        self.assertEqual((row['name'], row['status']), ('書寫命運卷', 'NEW'))
        row, why = SE.judge_rows(rows, '引領英靈戰魂')
        self.assertEqual(row['name'], '引英靈魂', 'two glyphs dropped (領 and 戰), as on 2026-12-17')
        self.assertIsNone(SE.judge_rows(rows, '印證無常北域')[1])

    def test_a_different_stage_is_not_accepted(self):
        rows = rows_of()
        for wanted in ('祭祀永生果寶', '印證無常南域', '祭祀永生', '永生果實'):
            row, why = SE.judge_rows(rows, wanted)
            self.assertIsNone(row, wanted)
            self.assertIn('no row reads as', why)

    def test_a_substitution_reads_only_as_a_listed_pair(self):
        self.assertTrue(SE.stage_reads('祭记永生果實', '祭祀永生果實'))
        self.assertFalse(SE.stage_reads('祭礼永生果實', '祭祀永生果實'), 'an unlisted look-alike glyph is another stage')
        self.assertFalse(SE.stage_reads('祭祀永生果實', '祭记永生果實'), 'the pair is listed in one direction: the OCR reads 记 for 祀')
        self.assertTrue(SE.stage_reads('遙古獸鳴‧木', '遙古獸鳴‧木'))
        self.assertTrue(SE.stage_reads('遥古獸·木', '遙古獸鳴‧木'), 'a dropped glyph (鳴) and the folded characters of the OCR')
        self.assertFalse(SE.stage_reads('遥古獸·水', '遙古獸鳴‧木'))

    def test_the_last_glyph_of_a_sibling_family_is_never_dropped(self):
        self.assertFalse(SE.stage_reads('遙古獸鳴', '遙古獸鳴‧木'), 'the row of 木 and the row of 水 would read alike')
        self.assertFalse(SE.stage_reads('遙古獸鳴‧', '遙古獸鳴‧水'))
        self.assertTrue(SE.stage_reads('書寫命運卷', '書寫命運卷軸'), 'a name that does not end in an element may lose its last glyph')

    def test_an_inserted_glyph_never_reads(self):
        """Review round 1 (High): with one insert a drop became a substitution. No inserted glyph reads, on a row or on the flag."""
        self.assertFalse(SE.stage_reads('祭祀永生果實X', '祭祀永生果實'))
        self.assertFalse(SE.stage_reads('祭祀永生果實乙', '祭祀永生果實'))
        self.assertFalse(SE.stage_reads('承擔罪孽的擁抱夢', '承擔罪孽的擁抱'))
        self.assertFalse(SE.stage_reads('印證無常南域', '印證無常北域'), 'a drop and an insert is a substitution: another stage')
        self.assertFalse(SE.stage_reads('激水狂飙中級', '激水狂飆初級'))
        self.assertFalse(SE.stage_reads('光之試煉初級', '暗之試煉初級'))

    def test_the_flag_reads_the_level_only_after_the_complete_name(self):
        self.assertTrue(SE.flag_reads('承擔罪孽的擁抱夢魘級', '承擔罪孽的擁抱', '夢魘級'), 'the name and the level, --level given')
        self.assertTrue(SE.flag_reads('承擔罪孽的擁抱', '承擔罪孽的擁抱', '夢魘級'))
        self.assertFalse(SE.flag_reads('承擔罪孽的擁抱夢魘級', '承擔罪孽的擁抱'), 'the level glyphs are extra glyphs when --level is not given')
        self.assertFalse(SE.flag_reads('承擔罪孽的擁抱地獄級', '承擔罪孽的擁抱', '夢魘級'), 'another level')
        self.assertFalse(SE.flag_reads('承擔罪孽擁抱夢魘級夢', '承擔罪孽的擁抱', '夢魘級'))

    def test_a_flag_after_a_row_that_lost_its_last_glyph_must_show_it_also_with_a_level(self):
        """Review 98 round 2, finding 1 (work order 115): with --level the last glyph of the name was a middle glyph of `stage + level`, so a flag that lost it too passed after a row that lost it."""
        self.assertFalse(SE.flag_reads('書寫命運卷地獄級', '書寫命運卷軸', '地獄級', whole=True), 'the flag lost 軸 too')
        self.assertFalse(SE.flag_reads('試煉之地獄級', '試煉之二', '地獄級', whole=True))
        self.assertFalse(SE.flag_reads('書寫命運卷', '書寫命運卷軸', '地獄級', whole=True))
        self.assertTrue(SE.flag_reads('書寫命運卷軸地獄級', '書寫命運卷軸', '地獄級', whole=True), 'the flag shows the glyph and the level')
        self.assertTrue(SE.flag_reads('書寫命運卷軸', '書寫命運卷軸', '地獄級', whole=True))
        # without WHOLE (the row showed the whole name) the rule is as before
        self.assertTrue(SE.flag_reads('書寫命運卷地獄級', '書寫命運卷軸', '地獄級'))
        self.assertTrue(SE.flag_reads('書寫命運卷', '書寫命運卷軸'))
        # a repeated glyph at the end: whole means the LAST one must be kept in the reading
        self.assertTrue(SE.flag_reads('試煉之二', '試煉之二二', whole=True), 'one of two equal glyphs at the end: the text cannot tell which one was dropped; the last one is kept in the reading')

    def test_a_glyph_that_folds_to_several_characters_is_one_sign_that_is_never_dropped(self):
        """Review 98 round 2, finding 2 (work order 115): Ⅱ Ⅲ Ⅳ and ⑩ to ⑳ fold to more than one character; they were ignored on both sides, so 試煉之塔Ⅲ was an exact read of 試煉之塔Ⅱ."""
        for text, wanted in (('試煉之塔Ⅲ', '試煉之塔Ⅱ'), ('試煉之塔Ⅱ', '試煉之塔Ⅲ'), ('試煉之塔', '試煉之塔Ⅱ'), ('試煉之塔Ⅱ', '試煉之塔'), ('試煉之塔Ⅳ', '試煉之塔Ⅱ'), ('試煉之塔⑩', '試煉之塔⑪')):
            self.assertIsNone(SE.stage_match(text, wanted), (text, wanted))
            self.assertFalse(SE.flag_reads(text, wanted), (text, wanted))
        self.assertEqual(SE.stage_match('試煉之塔Ⅲ', '試煉之塔Ⅲ')['score'], 1.0)
        self.assertEqual(SE.stage_match('試煉之塔⑩', '試煉之塔⑩')['drops'], 0)
        rows = [dict(name='試煉之塔Ⅱ', y=500, sta=15, fee=0, status='NEW', extras=[], fee_line=False)]
        row, why = SE.judge_rows(rows, '試煉之塔Ⅲ')
        self.assertIsNone(row, 'a row of the wrong numeral is another stage')

    def test_the_real_flag_texts_of_the_review(self):
        """The flag texts that the real OCR gave (review 98): they drop and change glyphs like the rows. A drop reads, a changed glyph is another stage."""
        self.assertTrue(SE.flag_reads('诸神的決裂夢級', '諸神的決裂夢魘級'), 'a dropped glyph (魘), the simplified 诸 is folded')
        self.assertFalse(SE.flag_reads('诸神的決裂夢級', '諸神的決裂地獄級'), 'the review: master refused it, the round before accepted it (drop 地 and 獄, insert 夢)')
        self.assertFalse(SE.flag_reads('诸神的決裂夢級', '諸神的決裂地獄級', '地獄級'))
        for flag in ('遙古獸吼‧木', '遙古龍鳴‧木', '太古獸鳴‧木'):
            self.assertFalse(SE.flag_reads(flag, '遙古獸鳴‧木'), flag)
        self.assertTrue(SE.flag_reads('遥古獸·木', '遙古獸鳴‧木'))
        for flag, stage in (('印證無常南域', '印證無常北域'), ('激水狂飙中級', '激水狂飆初級'), ('光之試煉初級', '暗之試煉初級'), ('書寫命運卷宗', '書寫命運卷軸'), ('試煉之一', '試煉之二')):
            self.assertFalse(SE.flag_reads(flag, stage), (flag, stage))
        self.assertFalse(SE.flag_reads('第一話境门', '第一話鏡門'), 'a confusion that is not listed (with its frame) is a stop, not a guess')
        self.assertTrue(SE.flag_reads('承檐罪孽的抱夢魔級', '承擔罪孽的擁抱夢魘級'), 'issue #178: both confusions are listed with their frames now')
        self.assertFalse(SE.flag_reads('承檐罪孽的抱夢魔級', '承擔罪孽的擁抱地獄級'))

    def test_the_listed_pair_is_not_widened_to_the_traditional_glyph(self):
        self.assertTrue(SE.stage_reads('祭记永生果實', '祭祀永生果實'))
        self.assertFalse(SE.stage_reads('祭記永生果實', '祭祀永生果實'), '`normalize` folds 記 to 记; the pair is the glyph that the OCR wrote')

    def row(self, name, y=500):
        return dict(name=name, y=y, sta=15, fee=200000, status='NEW', extras=[], fee_line=True)

    def test_a_tie_stops_with_both_names(self):
        rows = [self.row('書寫命運卷', 500), self.row('書寫命運卷', 800)]
        row, why = SE.judge_rows(rows, '書寫命運卷軸')
        self.assertIsNone(row)
        self.assertIn('ambiguous', why)
        self.assertEqual(why.count('書寫命運卷'), 3, 'both rows and the wanted name are in the line')

    def test_two_rows_that_read_stop_unless_the_best_is_an_exact_read(self):
        """Review round 1 (Medium): a sibling row that lost fewer glyphs than the wanted row must not win by a margin (master stopped: two rows read)."""
        row, why = SE.judge_rows([self.row('引英靈魂', 500), self.row('引領英靈魂', 800)], '引領英靈戰魂')   # the real reading of the wanted row (0.667) and a sibling (0.833)
        self.assertIsNone(row)
        self.assertIn('2 rows read as', why)
        self.assertIn('引英靈魂', why)
        self.assertIn('引領英靈魂', why)
        row, why = SE.judge_rows([self.row('激水狂飆級', 500), self.row('激狂高級', 800)], '激水狂飆高級')
        self.assertIsNone(row, why)
        wanted = '祭祀永生果實實'
        exact, one_drop, two_drops = self.row('祭祀永生果實實'), self.row('祭祀永生果實'), self.row('祭祀永生果')
        row, why = SE.judge_rows([exact, one_drop], wanted)
        self.assertEqual(row['name'], '祭祀永生果實實', 'ONE exact read and one that lost a glyph: the exact one')
        row, why = SE.judge_rows([one_drop, two_drops], wanted)
        self.assertIsNone(row, 'no exact read: stop')
        row, why = SE.judge_rows([exact, self.row('祭祀永生果實實', 900)], wanted)
        self.assertIsNone(row, 'two exact reads: stop')

    def test_a_weak_best_stops(self):
        with mock.patch.object(SE, 'ROW_WEAK', 0.9):
            row, why = SE.judge_rows([self.row('祭祀永生果實')], '祭祀永生果實實')   # one dropped glyph of 7: 0.857
        self.assertIsNone(row)
        self.assertIn('weakly', why)
        self.assertIn('祭祀永生果實', why)

    def test_a_dropped_last_glyph_is_noted_and_the_flag_must_show_it(self):
        """書寫命運卷 is 書寫命運卷軸 and could be another name that ends in another glyph: the ROW line says so, and the flag of 戰鬥準備 (the check before 確定) must show the last glyph."""
        m = SE.stage_match('書寫命運卷', '書寫命運卷軸')
        self.assertTrue(m['last_dropped'])
        self.assertFalse(SE.stage_match('祭记永生果實', '祭祀永生果實')['last_dropped'])

    def test_the_stop_line_names_the_closest_rows_when_nothing_reads(self):
        row, why = SE.judge_rows(rows_of(), '祭礼永生果實')
        self.assertIsNone(row)
        self.assertIn('祭记永生果實', why)
        self.assertIn('looks like it', why)

    def test_every_listed_confusion_names_the_frame_that_proves_it(self):
        self.assertGreaterEqual(len(CONF['pairs']), 1)
        for pair in CONF['pairs']:
            for key in ('wanted', 'read', 'stage', 'ocr_text', 'frame', 'boxes', 'seen'):
                self.assertTrue(pair.get(key), (pair, key))
            self.assertEqual(len(pair['wanted']), 1)
            self.assertEqual(len(pair['read']), 1)
            self.assertIn(pair['wanted'], pair['stage'])
            self.assertIn(pair['read'], pair['ocr_text'])
            self.assertTrue(SE.stage_reads(pair['ocr_text'], pair['stage']), 'the listed pair explains the text')
            texts = [b[0] for b in BOXES[pair['boxes']]['boxes']]
            self.assertIn(pair['ocr_text'], texts, 'the stored OCR boxes of the proof frame hold the text that the OCR gave')
            self.assertEqual(BOXES[pair['boxes']]['source'], pair['frame'])
            self.assertEqual(sum(1 for p in CONF['pairs'] if (p['wanted'], p['read']) == (pair['wanted'], pair['read'])), 1, 'one entry per pair')

    def test_the_names_that_the_listed_pairs_open_read_as_no_other_stage(self):
        """Issue #178: each stage name of the proof frames, as the OCR read it, is that stage and none of the others."""
        names = {p['stage']: p['ocr_text'] for p in CONF['pairs']}
        self.assertGreaterEqual(len(names), 12)
        for stage, text in names.items():
            self.assertEqual([other for other in names if SE.stage_reads(text, other)], [stage])
        self.assertFalse(SE.stage_reads('日触之子地級', '月蝕之子 地獄級'))
        self.assertFalse(SE.stage_reads('激水狂飄高級', '激水狂飆 初級'))

    def test_the_network_error_is_a_dialog_with_a_name(self):
        """Issue #178: recorded three times directly after 確定; the OCR reads 與伺服器连接中#3."""
        boxes = [tuple(b) for b in BOXES['network_error']['boxes']]
        self.assertEqual(len(boxes), 2)
        for seen in (boxes, boxes[:1], boxes[1:]):
            screen, why = SE.classify_boxes(seen, np.zeros((2340, 1080, 3), np.uint8))
            self.assertEqual(screen, 'dialog')
            self.assertIn('network error', why)

    def test_the_same_list_with_and_without_its_fee(self):
        """Issue #178: five fee stages, first as the list opened with its portrait (list_a), then after the back arrow of 戰鬥準備 (list_back)."""
        fees, back = rows_of('list_a'), rows_of('list_back')
        self.assertEqual([(r['fee'], r['battles'], r['extras']) for r in fees], [(200000, None, [])] * 5)
        self.assertEqual([(r['fee'], r['battles'], r['extras']) for r in back], [(None, 5, [])] * 5)
        self.assertEqual([r['name'] for r in fees], [r['name'] for r in back])

    def test_the_proof_frame_is_in_the_archive_and_is_a_stage_list(self):
        shots = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots')
        for pair in CONF['pairs']:
            path = shots / pair['frame']
            if not path.is_file():
                self.skipTest('local archive not present')
            frame = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(frame.shape[:2], (2340, 1080))


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class TheRowsOfTheLiveListEndToEnd(unittest.TestCase):
    """The entry (step 1, --dry) on the pixels of a stage list with the words that the OCR gave on 2026-12-20."""

    def dry(self, stage, **kw):
        frame = E.load_frame('stage_list', boxes=BOXES['list_a']['boxes'])
        phone = E.FakePhone({'stage_list': [frame]}, 'stage_list')
        return W95.run(self, phone, args=['--dry', '--no-sheet', '--replay'], plan=None, stage=stage, **kw)

    def test_the_new_rows_are_found_in_a_dry_run(self):
        for stage, row in (('祭祀永生果實', '祭记永生果實'), ('書寫命運卷軸', '書寫命運卷')):
            r = self.dry(stage)
            self.assertTrue(any(l.startswith(f'ROW {row} NEW stamina 15 fee 200000') for l in r.lines), r.text)
            self.assertEqual(r.inputs, [])

    def test_the_clear_row_with_two_dropped_glyphs_is_found_with_replay(self):
        r = self.dry('引領英靈戰魂')
        self.assertTrue(any('ROW 引英靈魂 CLEAR' in l for l in r.lines), r.text)

    def test_a_stage_that_is_not_on_the_list_names_the_closest_rows(self):
        r = self.dry('祭祀永生果寶')
        self.assertTrue(r.stop_lines, r.text)
        self.assertIn('no row reads as', r.stop_lines[0])
        self.assertIn('祭记永生果實 (looks like it', r.stop_lines[0])
        self.assertIn('nothing was sent', r.stop_lines[0])
        self.assertEqual(r.inputs, [])


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class TheFlagBeforeConfirm(unittest.TestCase):
    """Review round 1 (High): the stage name flag is the last check before 確定. Whole entries on the stone-run fake phone with `--confirm`: the row text and the flag text are changed to the texts of the review.
    Master refused every one of these flags at step 7; the first round of order 98 tapped 確定 on them."""
    FLAG = '遥古獸·木'

    def phone(self, row=None, flag=None):
        phone = E.stone_run()
        if row:
            phone.screens['stage_list'] = [E.load_frame('stage_list', boxes=E.edit('stage_list', {self.FLAG: row}))]
        if flag:
            for screen, src in (('prep', 'prep_1_29'), ('prep_helper', 'prep_helper'), ('prep_info', 'prep_info')):
                phone.screens[screen] = [E.load_frame(src, boxes=E.edit(src, {self.FLAG: flag}))]
        return phone

    def enter(self, stage, row=None, flag=None, **kw):
        r = W95.run(self, self.phone(row, flag), args=['--confirm', '--no-sheet'], plan=None, stage=stage, **kw)
        return r

    def test_a_good_flag_enters(self):
        r = self.enter('遙古獸鳴‧木')
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(len(r.confirm_taps()), 1)

    def test_a_flag_with_another_glyph_is_refused_before_confirm(self):
        for flag in ('遙古獸吼‧木', '遙古龍鳴‧木', '太古獸鳴‧木', '遙古獸鳴‧水'):
            r = self.enter('遙古獸鳴‧木', flag=flag)
            self.assertNotEqual(r.code, 0, flag)
            self.assertEqual(r.confirm_taps(), [], f'{flag}: no 確定 tap')
            self.assertTrue(any('the stage name flag reads' in l for l in r.stop_lines), (flag, r.text))

    def test_a_row_that_lost_its_last_glyph_needs_a_flag_that_shows_it(self):
        r = self.enter('書寫命運卷軸', row='書寫命運卷', flag='書寫命運卷軸')
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(len(r.confirm_taps()), 1)
        self.assertTrue(any('last glyph of the name was not read on the row' in l for l in r.lines), r.text)
        for flag in ('書寫命運卷宗', '書寫命運卷'):
            r = self.enter('書寫命運卷軸', row='書寫命運卷', flag=flag)
            self.assertNotEqual(r.code, 0, flag)
            self.assertEqual(r.confirm_taps(), [], f'{flag}: no 確定 tap')
            self.assertTrue(any('the stage name flag reads' in l for l in r.stop_lines), (flag, r.text))
        r = self.enter('試煉之二', row='試煉之', flag='試煉之一')
        self.assertEqual(r.confirm_taps(), [])
        self.assertNotEqual(r.code, 0)


# ---------------------------------------------------------------------------------------------------------------- (6)
class AdbFailsInTheMiddleOfAnInput(unittest.TestCase):
    def pilot(self, dev):
        d = tempfile.mkdtemp(prefix='si98-')
        self.addCleanup(lambda: __import__('shutil').rmtree(d, True))
        p = SI.Pilot(dev, d, settle=0, gap=0)
        self.addCleanup(p.close)
        return p

    class Dev:
        kind = 'png'

        def __init__(self, tap_error=None, capture_fails_after_tap=False):
            self.frame = E_FRAME()
            self.tap_error, self.fail_capture = tap_error, capture_fails_after_tap
            self.taps, self.sent = [], False

        def capture(self):
            if self.sent and self.fail_capture:
                raise SI.StopWalk(SI.EXIT_NOT_READY, "STOP adb timed out (exec-out screencap -p); the last input may or may not have arrived: look at the phone")
            return self.frame.copy()

        def tap(self, x, y):
            self.taps.append((x, y))
            self.sent = True
            if self.tap_error:
                raise self.tap_error

    def test_a_failure_of_the_input_is_uncertain_and_is_never_repeated(self):
        for error in (SI.StopWalk(SI.EXIT_NOT_READY, "STOP adb input tap failed (exit 1: error: device 'x' not found); the input MAY HAVE BEEN SENT: inspect the phone"),
                      subprocess.TimeoutExpired(['adb'], 15), OSError('the pipe is broken'), RuntimeError('boom')):
            dev = self.Dev(tap_error=error)
            p = self.pilot(dev)
            with self.assertRaises(SI.StopWalk) as ctx:
                p.tap('tab_info', 800, 945, 'test')
            self.assertEqual(dev.taps, [(800, 945)], f'sent exactly once ({type(error).__name__})')
            self.assertEqual(ctx.exception.code, SI.EXIT_NOT_READY)
            self.assertIn('may have been sent', ctx.exception.line)
            self.assertIn('inspect the phone', ctx.exception.line)
            self.assertIn('does NOT repeat', ctx.exception.line)
            log = (p.out / 'taps.log').read_text(encoding='utf-8')
            self.assertIn('INPUT UNCERTAIN tap 800,945', log)
            self.assertIn('NOT repeated', log)
            self.assertEqual(log.count('SEND tap 800,945'), 1)

    def test_ctrl_c_during_an_input_is_uncertain_too(self):
        """Review round 1 (Low): Ctrl+C in the middle of an input: the SEND line is written, so INPUT UNCERTAIN must be too."""
        dev = self.Dev(tap_error=KeyboardInterrupt())
        p = self.pilot(dev)
        with self.assertRaises(SI.StopWalk) as ctx:
            p.tap('tab_info', 800, 945, 'test')
        self.assertEqual(dev.taps, [(800, 945)])
        self.assertIn('may have been sent', ctx.exception.line)
        self.assertIn('INPUT UNCERTAIN tap 800,945', (p.out / 'taps.log').read_text(encoding='utf-8'))

    def test_a_capture_that_fails_after_a_sent_input_says_so(self):
        dev = self.Dev(capture_fails_after_tap=True)
        p = self.pilot(dev)
        with self.assertRaises(SI.StopWalk) as ctx:
            p.tap('tab_info', 800, 945, 'test')
        self.assertEqual(dev.taps, [(800, 945)])
        self.assertIn('WAS SENT before this capture', ctx.exception.line)
        self.assertIn('does NOT repeat', ctx.exception.line)
        self.assertIn('INPUT RESULT UNKNOWN', (p.out / 'taps.log').read_text(encoding='utf-8'))

    def test_a_swipe_that_fails_is_the_same(self):
        class Dev(self.Dev):
            def swipe(self, *a):
                self.taps.append(a)
                raise SI.StopWalk(SI.EXIT_NOT_READY, 'STOP adb input swipe failed (exit 1); the input MAY HAVE BEEN SENT: inspect the phone')
        dev = Dev()
        dev.frame = E_FRAME('wave')
        p = self.pilot(dev)
        with self.assertRaises(SI.StopWalk) as ctx:
            p.swipe(540, 1900, 540, 1600, 600, 'test')
        self.assertEqual(len(dev.taps), 1)
        self.assertIn('may have been sent', ctx.exception.line)

    def test_the_adb_device_words_it_that_way(self):
        dev = SI.AdbDevice.__new__(SI.AdbDevice)
        dev.mode, dev.adb = 'png', ['adb', '-s', 'x']
        dev._run = lambda args, timeout: types.SimpleNamespace(returncode=1, stdout=b'', stderr=b"error: device 'x' not found\n")
        with self.assertRaises(SI.StopWalk) as ctx:
            dev.tap(800, 945)
        self.assertEqual(ctx.exception.code, SI.EXIT_NOT_READY)
        self.assertIn("device 'x' not found", ctx.exception.line)
        self.assertIn('MAY HAVE BEEN SENT', ctx.exception.line)
        real = SI.AdbDevice.__new__(SI.AdbDevice)
        real.mode, real.adb = 'png', ['adb-that-does-not-exist']
        with mock.patch.object(subprocess, 'run', side_effect=FileNotFoundError('no adb')):
            with self.assertRaises(SI.StopWalk) as ctx:
                real.tap(1, 2)
        self.assertIn('may or may not have arrived', ctx.exception.line)

    def test_stage_info_main_ends_with_exit_5_and_one_input(self):
        import sim_support as T
        dev = T.SimDevice(T.demo_stage())
        sent = []
        real_tap = dev.tap

        def tap(x, y):
            sent.append((x, y))
            raise SI.StopWalk(SI.EXIT_NOT_READY, 'STOP adb input tap failed (exit 1: device not found); the input MAY HAVE BEEN SENT: inspect the phone')
        dev.tap = tap
        out = Path(tempfile.mkdtemp(prefix='si98-'))
        self.addCleanup(lambda: __import__('shutil').rmtree(out, True))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = SI.main(['--out', str(out), '--stage', 'x', '--settle', '0'], device=dev, reader=T.FakeReader(()))
        self.assertEqual(code, SI.EXIT_NOT_READY, buf.getvalue()[-400:])
        self.assertLessEqual(len(sent) + len(getattr(dev, 'swiped', [])), 1)
        self.assertIn('may have been sent', buf.getvalue())

    @unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
    def test_the_entry_stops_with_exit_5_and_no_second_input(self):
        phone = E.stone_run()
        orig = phone.tap
        n = []

        def tap(x, y):
            n.append((x, y))
            orig(x, y)
            raise SI.StopWalk(SI.EXIT_NOT_READY, "STOP adb input tap failed (exit 1: error: device 'x' not found); the input MAY HAVE BEEN SENT: inspect the phone")
        phone.tap = tap
        phone.kind = 'png'
        r = W95.run(self, phone)
        self.assertEqual(r.code, SE.EXIT_NOT_READY, r.text)
        self.assertEqual(len(n), 1, 'the row tap was sent once and never again')
        self.assertTrue(any('may have been sent' in l for l in r.stop_lines), r.text)
        self.assertTrue(any('inspect the phone' in l for l in r.stop_lines))
        self.assertIn('INPUT UNCERTAIN tap', r.taps_log)


def E_FRAME(kind='team'):
    import sim_support as T
    return T.demo_stage().canvas('team' if kind == 'team' else 'info')


if __name__ == '__main__':
    unittest.main()
