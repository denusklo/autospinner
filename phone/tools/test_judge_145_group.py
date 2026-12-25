"""Work order 145 round 3 (issue #123; review 145 round 2, N1): THE GROUP of a stopped record. A stop never removes a witness: each record that a stopped
record can meet in a reader leaves the list with it (judge_store.stopped, _meets), and each record that THAT record can meet, until no more is found.

Pinned here, one test for each way to meet: the whole group (the same cell position on another board, then the same states with another handling: a record
that leaves the list lets no third record count), the same pixels at another cell position, the same capture and cell with the same answer, an answer of
the app while no device is known (the filter of review 145 L3: no answer, still a witness), and the ONE reading that a stop gives back: the kind `normal`
of a user answer, which no caller asks.
Temp review folders only: no phone, no model call, no service. The cases of the review: test_judge_145_r3.py. The subset proof: test_judge_145_subset.py.
"""
from pathlib import Path
import re
import unittest

import cv2
import numpy as np

import judge_policy
import judge_store
from rune_data import cells
from test_judge import PHONE, ORDINARY
from test_judge_79_phone import MOVABLE
from test_judge_145_app import SHIPPED
from test_judge_145_r3 import Board, ALWAYS

SPECIAL_CELLS = Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts/special_cells.py'


class Group(Board):
    def test_the_whole_group_goes_a_record_that_leaves_the_list_lets_no_third_record_count(self):
        """R (cell 0,0, stopped by the app), X (cell 0,0 of a NEW board, `water frozen / do not touch`: rule b can take it together with R), Y (cell 1,0,
        `light frozen / may be moved`, newer than X: KnownStates drops it against X, the older one). If only R and X left the list, Y would count: the kind
        `frozen` would be `may be moved` and cell 1,0 covered, which they were not at e2561de. Z (cell 2,0) meets none of them and stays."""
        stopped = self.judge_on(self.ask(0, 0), 'fire')
        position = self.judge_on(self.again((0, 0), 'new'), 'water', ['frozen'], 'do not touch')
        kind = self.judge_on(self.ask(1, 0), 'light', ['frozen'], MOVABLE)
        alone = self.judge_on(self.ask(2, 0), 'wood')
        self.assertFalse(judge_store.same_rune(self.review, stopped, position, unreadable=True) or judge_store.same_input(self.review, stopped, position))
        keys, _, covered, rules, _ = self.gate(cell=(1, 0))                                               # as at e2561de: all four in the list, Y dropped by the reader
        self.assertEqual((keys, self.kind(rules, 'frozen'), covered), (sorted([stopped, position, kind, alone]), 'do not touch', False))
        self.app_on(self.again(), (0, 0), 'fire', ['sticky'], 'do not touch')
        keys, cells_, covered, rules, err = self.gate(cell=(1, 0))
        self.assertEqual((keys, cells_, self.kind(rules, 'frozen'), covered), ([alone], [(2, 0, 'Wood', 'normal')], None, False))
        self.assertTrue(self.gate(cell=(2, 0))[2])
        why = judge_store.stopped(self.review, judge_policy.load(SHIPPED), 'emulator')
        self.assertEqual(set(why), {stopped, position, kind})
        self.assertTrue(why[stopped].startswith(judge_store.APP_STOPS))
        self.assertTrue(why[position].startswith(f'{judge_store.WITNESS_STOPS} (item {stopped[:12]}: fire:normal / {ORDINARY}; the same cell position)'), why[position])
        self.assertTrue(why[kind].startswith(f'{judge_store.WITNESS_STOPS} (item {position[:12]}: water:frozen / do not touch; the same states with another handling)'), why[kind])
        self.assertEqual(err.count('dropped: '), 3)

    def test_an_answer_of_the_app_with_no_device_known_is_no_answer_and_still_a_witness(self):
        """Review 145 round 2, check 2: "1 is from the L3 filter (open policy, no serial: the app answer is gone, so a judge answer has no second answer
        against it)". The answer of the app is for cell 0,0 of ANOTHER board (not the same rune, not the same pixels: it does not stop the judge record). With a
        pixel test that every capture passes (the 10-minute window has none at all) rule b took the two together at e2561de and gave no answer."""
        judged = self.judge_on(self.ask(0, 0), 'fire')
        said = self.app_on(self.again((0, 0), 'new'), (0, 0), 'water')
        self.assertIsNone(judge_store.app_against(self.review, judged, judge_store.load(self.review)[judged]))
        keys, cells_, _, _, err = self.gate(self.opened, PHONE, ALWAYS)                                    # a named phone: both are in the list, as at e2561de
        self.assertEqual((keys, cells_), (sorted([judged, said]), []))
        self.assertNotIn('dropped', err)
        for environment in ({}, dict(PHONE, TOS_SERIAL=' ')):
            keys, cells_, covered, _, err = self.gate(self.opened, environment, ALWAYS)
            self.assertEqual((keys, cells_, covered), ([], [], False), environment)
            self.assertIn(f'PROVISIONAL app answer {said[:12]} (water:normal) dropped: {judge_store.NO_DEVICE}', err)
            self.assertIn(f'PROVISIONAL judge answer {judged[:12]} (fire:normal) dropped: {judge_store.WITNESS_STOPS} (item {said[:12]}', err)
        self.assertEqual(self.gate(SHIPPED, {}, ALWAYS)[:3], ([judged], [(0, 0, 'Fire', 'normal')], True))   # closed entry: the app was never in a list
        policy = judge_policy.load(self.opened)
        self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[judged], policy, 'phone'), (True, ''))   # the caller names the class
        ok, why = judge_store.decide(self.review, judge_store.load(self.review)[judged], policy, 'phone', app_known=False)
        self.assertFalse(ok)
        self.assertTrue(why.startswith(judge_store.WITNESS_STOPS), why)

    def test_the_same_pixels_at_another_cell_position_are_in_the_group(self):
        """KnownStates keeps ONE type and state set for a pixel hash, the older one. R (cell 0,0, `fire normal`, older) and X (cell 3,0 of a capture on which
        that cell has exactly the pixels of R, `water normal`): X is dropped against R, and `water normal` has no rule. The app stops R. If X stayed in the
        list it would be the answer for these pixels: a rule for `water normal` that was not there at e2561de."""
        stopped = self.judge_on(self.ask(0, 0), 'fire')
        image = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        tiles = list(cells(image))
        tiles[3][:] = tiles[0]
        (self.tmp / 'twin').mkdir()
        cv2.imwrite(str(self.tmp / 'twin' / 'ref.png'), image)
        twin = self.judge_on(self.ask_on('ref.png', '3,0', self.tmp / 'twin'), 'water')
        self.assertTrue(judge_store.same_input(self.review, stopped, twin))
        self.assertFalse(judge_store.same_rune(self.review, stopped, twin, unreadable=True))
        keys, _, covered, rules, _ = self.gate()
        self.assertEqual((keys, covered, self.token(rules, 'fire'), self.token(rules, 'water')), (sorted([stopped, twin]), True, 'f', None))
        self.capture('ref.png', self.tmp / 'other-pixels', 'same', (0, 0), 40)                           # the same rune as R with OTHER pixels: the app stops R only
        said = self.app_on(self.ask_on('ref.png', '0,0', self.tmp / 'other-pixels'), (0, 0), 'fire', ['sticky'], 'do not touch')
        self.assertFalse(judge_store.same_input(self.review, said, twin))
        self.assertIsNone(judge_store.app_against(self.review, twin, judge_store.load(self.review)[twin]))
        keys, _, covered, rules, err = self.gate()
        self.assertEqual((keys, covered, self.token(rules, 'fire'), self.token(rules, 'water')), ([], False, None, None))
        self.assertIn(f'PROVISIONAL judge answer {twin[:12]} (water:normal) dropped: {judge_store.WITNESS_STOPS} (item {stopped[:12]}: fire:normal / {ORDINARY}; the same pixels)', err)

    def test_the_same_capture_and_cell_with_the_same_answer_are_in_the_group(self):
        """Two items of ONE frame and cell (the frame file is in two folders), the same judge answer for both. The frame file of the first one is gone: its
        answer has no evidence, and KnownStates then blocks the sample, so the second answer covers nothing (e2561de). The app names cell 0,0 of ANOTHER
        board otherwise: it stops only the first record (a capture that cannot be compared stops). If the second one stayed in the list, nothing would block
        it any more and its pixels would be covered."""
        first = self.judge_on(self.ask(0, 0), 'fire')
        (self.tmp / 'copy').mkdir()
        (self.tmp / 'copy' / 'ref.png').write_bytes(self.PNG)
        second = self.judge_on(self.ask_on('ref.png', '0,0', self.tmp / 'copy'), 'fire')
        self.assertNotEqual(first, second)
        self.frame.unlink()
        keys, _, covered, _, _ = self.gate()
        self.assertEqual((keys, covered), (sorted([first, second]), False))
        self.app_on(self.again((0, 0), 'new'), (0, 0), 'water')
        records = judge_store.load(self.review)
        self.assertEqual((bool(judge_store.app_against(self.review, first, records[first])), judge_store.app_against(self.review, second, records[second])), (True, None))
        keys, _, covered, _, err = self.gate()
        self.assertEqual((keys, covered), ([], False))
        self.assertIn(f'PROVISIONAL judge answer {second[:12]} (fire:normal) dropped: {judge_store.WITNESS_STOPS} (item {first[:12]}: fire:normal / {ORDINARY}; the same capture and cell)', err)

    def test_the_kind_normal_of_a_user_answer_is_the_one_reading_that_a_stop_gives_back_and_no_caller_asks_it(self):
        """The one difference of the subset proof (opens_more, NO_CALLER). The user answered `light normal / do not touch`. A judge answer
        `fire normal / may be moved` is in the list: KnownStates has no disagreement check for the state `normal`, so kind_handling('normal') gave no
        rule at e2561de (two handlings). The app stops the judge answer: the kind is the handling of the USER answer. Nothing else changes: lookup and
        covered of the user answer are the same with and without the judge answer."""
        self.user(1, 0, 'light', 'normal', 'do not touch')
        judged = self.judge_on(self.ask(0, 0), 'fire', ['normal'], MOVABLE)
        keys, _, covered, rules, _ = self.gate(cell=(1, 0))
        self.assertEqual((keys, self.kind(rules, 'normal'), covered, rules.lookup('light', 'normal').handling), ([judged], None, True, 'do not touch'))
        self.app_on(self.again(), (0, 0), 'fire', ['normal'], ORDINARY)
        keys, _, covered, rules, _ = self.gate(cell=(1, 0))
        self.assertEqual((keys, self.kind(rules, 'normal'), covered, rules.lookup('light', 'normal').handling), ([], 'do not touch', True, 'do not touch'))
        asked = set(re.findall(r"""_kind_answer\('(\w+)'|_user_kind_handling\('(\w+)'|state == '(\w+)'|kind_handling\('(\w+)'""", SPECIAL_CELLS.read_text(encoding='utf-8')))
        self.assertNotIn('normal', {name for names in asked for name in names})                          # no caller names the kind `normal`


if __name__ == '__main__':
    unittest.main()
