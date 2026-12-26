"""Work order 145 round 2 (issue #123; review 145 round 1: M1 and the Low rows L1, L2, L3, L5, L6 and a pin for L4).

M1, the decision of the commander (the strict way): a provisional record of the JUDGE does not count, at rule b and in the store-wide cover (wherever
judge_store.usable decides, and in the verdict of the ask flow), while a record of the source `app` exists for THE SAME RUNE that the user did not withdraw
in the app and that names another type, other states or another handling. Whether the policy entry of the app is open or closed: the word of the user in
the app can open nothing while the entry is closed, but it can always STOP a judge answer that says something else. A record of the app that agrees stops
nothing. A judge record with no record of the app is as before (the three judge test files are not changed).
Round 3 (review 145 round 2, N1): a stopped judge record stays a WITNESS against the other records (test_judge_145_r3.py, test_judge_145_subset.py). One
expectation of this file changed for it: with the open entry, an answer of the app does not count while a judge answer that it stopped says something else
for its cell (`test_each_difference_...`).
The Low rows: a key that is two times in the policy file (L1), an open entry that still has the line `closed` (L2), "no device known" is not the phone for
the app (L3), no file of the bridge confirms (L4), two answers of one item never share a time stamp (L5), the text of a second withdraw (L6).
Temp review folders only: no phone, no model call (a fake judge), no service. The first two files: test_judge_145_app.py, test_judge_145_order.py.
"""
import ast
import contextlib
import io
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import cv2

import judge
import judge_policy
import judge_store
import known_states as ks
import learn
import pane_answer
import review_queue as q
from test_judge import FakeJudge, env, silent, reply, EMULATOR, FAKE, PHONE, MODEL, ORDINARY
from test_judge_79_phone import SecondCapture
from test_judge_145_app import App, SHIPPED, SESSION, board_answers

STICKY = dict(base='fire', states=('sticky',), handling='do not touch')
EVERY_DEVICE = (PHONE, EMULATOR, FAKE, {})


def not_run(source, name):
    """'' when the test file with the text SOURCE runs its test NAME; else why not: it is not there, it or its class has a decorator (a skip, an expected failure), or it or a setUp can skip it."""
    found = [(owner, part) for owner in ast.parse(source).body if isinstance(owner, ast.ClassDef) for part in owner.body if isinstance(part, ast.FunctionDef) and part.name == name]
    if len(found) != 1:
        return f'{name} is there {len(found)} times'
    owner, test = found[0]
    if owner.decorator_list or test.decorator_list:
        return f'{name} or its class has a decorator'
    text = ''.join(ast.get_source_segment(source, part) for part in owner.body if part is test or isinstance(part, ast.FunctionDef) and part.name in ('setUp', 'setUpClass'))
    return f'{name} or its setUp can skip it' if 'skip' in text.lower() else ''


class Stops(SecondCapture, App):
    """Item A: the question about a cell on the first capture (`self.run`). Item B: the question about THE SAME cell on a second capture of the unchanged
    board (another item; judge_store.same_rune is true). The judge answered A, the user answered B in the phone app."""

    def other_capture(self, name, cell=(0, 0), board='same', delta=40):
        """The item of CELL on another capture of the board (or on a new board), in the run folder NAME."""
        self.capture('ref.png', self.tmp / name, board, cell, delta)
        return self.ask_on('ref.png', f'{cell[0]},{cell[1]}', self.tmp / name)

    def app_on(self, key, cell=(0, 0), base='fire', states=('normal',), handling=ORDINARY, frame_name='f8'):
        judge_store.put(self.review, judge_store.make_app_record(key, dict(base=base, states=list(states), handling=handling), SESSION, frame_name, cell))
        return key

    def gate(self, policy=SHIPPED, environment=PHONE, cell=(0, 0)):
        """What the gate has for CELL with the policy file POLICY on a device of ENVIRONMENT: (the keys of judge_store.current, the cells of rule b
        (board_answers.recent, the real function), KnownStates.covered for the pixels of the cell on the first capture, the lines on stderr)."""
        with env(**environment), patch.object(judge_policy, 'POLICY_FILE', policy):
            (pairs, _), err = silent(judge_store.current, self.review)
            found, _ = silent(board_answers.recent, self.review, board=self.board(), similar=self.SIMILAR)
            rules, _ = silent(ks.KnownStates, self.review)
            with contextlib.redirect_stderr(io.StringIO()):
                covered = rules.covered(cv2.imencode('.png', self.tiles[6 * cell[1] + cell[0]])[1].tobytes())[0]
        return sorted(r['key'] for r, _ in pairs), sorted((a['col'], a['row'], a['colour'], a['state']) for a in found), covered, err

    def test_probe_p2_the_app_says_something_else_on_another_capture_and_the_judge_answer_stops_open_or_closed(self):
        """The probe P2 of review 145: judge `fire normal` 0.95 on item A, app `fire sticky / do not touch` on item B. Before round 2 the judge record kept
        counting: usable gave it, rule b gave (0,0,Fire,normal) and KnownStates.covered was True, with the shipped (closed) policy and with the open one."""
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)                               # item A (tile 0 is fire: the colour test of the phone passes)
        fire = [(0, 0, 'Fire', 'normal')]
        for policy in (SHIPPED, self.opened):                                                         # the control: with no record of the app the judge answer counts
            for environment in EVERY_DEVICE:
                self.assertEqual(self.gate(policy, environment)[:3], ([judged], fire, True), (policy.name, environment))
        other = self.other_capture('cap2')                                                            # item B
        self.assertNotEqual(other, judged)
        self.assertTrue(judge_store.same_rune(self.review, judged, other))
        self.app_on(other, **STICKY)
        for policy in (SHIPPED, self.opened):                                                         # BOTH states of the switch, each device class
            for environment in EVERY_DEVICE:
                keys, cells_, covered, err = self.gate(policy, environment)
                self.assertEqual((keys, cells_, covered), ([], [], False), (policy.name, environment))
                self.assertIn(f'PROVISIONAL judge answer {judged[:12]} (fire:normal) dropped: the user said something else about this rune in the phone app '
                              f'(item {other[:12]}: fire:sticky / do not touch, session folder {SESSION}, frame f8, cell 0,0; not confirmed on the PC yet)', err)
            for klass in judge_policy.CLASSES:
                ok, why = judge_store.decide(self.review, judge_store.load(self.review)[judged], judge_policy.load(policy), klass)
                self.assertFalse(ok, (policy.name, klass))
                self.assertTrue(why.startswith(judge_store.APP_STOPS), why)
                self.assertIn('the cell is asked again', why)
        records = judge_store.load(self.review)                                                       # nothing is settled: both wait for the confirm on the PC
        self.assertEqual((records[judged]['status'], records[other]['status']), ('provisional', 'provisional'))
        self.assertEqual(sorted(r['key'] for r in judge_store.pending(self.review)), sorted([judged, other]))
        self.assertEqual(judge_store.flagged(self.review), [])

    def test_each_difference_stops_the_judge_another_type_other_states_another_handling(self):
        type_, states, handling = (self.judged(0, 0, 'fire', ['normal'], confidence=0.95), self.judged(1, 0, 'light', ['normal'], confidence=0.95),
                                   self.judged(2, 0, 'wood', ['normal'], confidence=0.95))
        every = [(0, 0, 'Fire', 'normal'), (1, 0, 'Light', 'normal'), (2, 0, 'Wood', 'normal')]
        self.assertEqual(self.gate()[:2], (sorted([type_, states, handling]), every))                 # the control
        b_type = self.app_on(self.other_capture('cap-type', (0, 0)), (0, 0), 'water', ['normal'], ORDINARY)        # another TYPE
        self.assertEqual(self.gate()[:2], (sorted([states, handling]), every[1:]))
        b_states = self.app_on(self.other_capture('cap-states', (1, 0)), (1, 0), 'light', ['enhanced'], ORDINARY)   # other STATES
        self.assertEqual(self.gate()[:2], ([handling], every[2:]))
        self.app_on(self.other_capture('cap-handling', (2, 0)), (2, 0), 'wood', ['normal'], 'do not touch')        # only the HANDLING is another one
        self.assertEqual(self.gate()[:2], ([], []))
        for cell in ((0, 0), (1, 0), (2, 0)):
            self.assertFalse(self.gate(cell=cell)[2], cell)
        # With the OPEN entry on a phone. Round 2 said here: the answers of the app take the place of the judge answers. Review 145 round 2 (N1, N2) and
        # the decision of round 3: a stop never removes a witness. The judge answers that the app stopped still speak against the answers of the app for
        # their cells, as before review 145 (two answers for one cell: no answer). The cell is asked again.
        self.assertEqual(self.gate(self.opened)[:3], ([], [], False))
        silent(judge_store.mark_wrong, self.review, type_)                                            # the user on the PC: the judge answer for cell 0,0 is wrong
        keys, cells_, covered, _ = self.gate(self.opened)
        self.assertEqual((keys, cells_), ([b_type], [(0, 0, 'Water', 'normal')]))                     # now the answer of the app is the one answer for its cell
        self.assertFalse(covered)                                                                     # the store-wide cover: neither the judge nor the app
        for environment in (EMULATOR, FAKE):                                                          # the app counts on the phone only, and still stops the judge there
            self.assertEqual(self.gate(self.opened, environment)[:3], ([], [], False), environment)

    def test_an_answer_of_the_app_that_agrees_with_the_judge_changes_nothing(self):
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        other = self.app_on(self.other_capture('cap2'), (0, 0), 'fire', ['normal'], ORDINARY)        # the same type, states and handling for the same rune
        self.assertTrue(judge_store.same_rune(self.review, judged, other))
        self.assertIsNone(judge_store.app_against(self.review, judged, judge_store.load(self.review)[judged]))
        for environment in EVERY_DEVICE:                                                              # closed: the judge answer counts exactly as with no record of the app
            keys, cells_, covered, err = self.gate(SHIPPED, environment)
            self.assertEqual((keys, cells_, covered), ([judged], [(0, 0, 'Fire', 'normal')], True), environment)
            self.assertNotIn('dropped', err)
        keys, cells_, covered, err = self.gate(self.opened)                                           # open, on a phone: both count, and they say the same
        self.assertEqual((keys, cells_, covered), (sorted([judged, other]), [(0, 0, 'Fire', 'normal')] * 2, True))   # (rule b lists the two answers; they are one claim)
        self.assertNotIn('dropped', err)
        for klass in judge_policy.CLASSES:
            self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[judged], judge_policy.load(SHIPPED), klass), (True, ''))

    def test_only_a_withdraw_in_the_app_lifts_the_stop(self):
        fire = [(0, 0, 'Fire', 'normal')]
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        other = self.app_on(self.other_capture('cap2'), **STICKY)
        self.assertEqual(self.gate()[:3], ([], [], False))
        with self.assertRaises(judge_store.StoreError):                                               # another session cannot take it back: the stop stays
            judge_store.withdraw_app(self.review, other, 'bridge-runs/another-session')
        self.assertEqual(self.gate()[:3], ([], [], False))
        silent(judge_store.withdraw_app, self.review, other, SESSION)                                 # THE WITHDRAWN CASE
        record = judge_store.load(self.review)[other]
        self.assertEqual((record['status'], record['note']), ('wrong', judge_store.APP_NOTE))
        self.assertTrue(judge_store.withdrawn_in_app(record))
        for policy in (SHIPPED, self.opened):                                                         # the judge answer counts as it did before the user answered in the app
            keys, cells_, covered, err = self.gate(policy)
            self.assertEqual((keys, cells_, covered), ([judged], fire, True), policy.name)
            self.assertNotIn('dropped', err)
        self.assertEqual(judge_store.load(self.review)[judged]['status'], 'provisional')

    def test_a_wrong_verdict_on_the_pc_for_the_answer_of_the_app_does_not_make_the_judge_right(self):
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        other = self.app_on(self.other_capture('cap2'), **STICKY)
        pane_answer.confirm(other, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[other]['time'])
        record = judge_store.load(self.review)[other]
        self.assertEqual((record['status'], 'note' in record, judge_store.withdrawn_in_app(record)), ('wrong', False, False))
        self.assertEqual(judge_store.load(self.review)[judged]['status'], 'provisional')              # another answer: the sibling pass of `wrong` did not touch it
        for policy in (SHIPPED, self.opened):
            self.assertEqual(self.gate(policy)[:3], ([], [], False), policy.name)                     # stricter: the stop stays until the user answers on the PC
        ok, why = judge_store.decide(self.review, judge_store.load(self.review)[judged], judge_policy.load(SHIPPED), 'phone')
        self.assertFalse(ok)
        self.assertIn('called wrong on the PC', why)
        self.assertEqual([r['key'] for r in judge_store.pending(self.review)], [judged])              # the judge answer still waits for the confirm of the user
        with patch.object(learn, 'learn', return_value=dict(imported=[], refused={}, conflicts=[], fits=[], seconds=0.1)), \
                patch.object(learn, 'summary', return_value='ok'):
            pane_answer.confirm(judged, 'correct', self.review, self.tmp / 'data', True, judge_store.load(self.review)[judged]['time'], 'pane')
        self.assertEqual(q.sheet(self.review)[judged]['who'], 'user')                                 # and the confirm on the PC is the way out: the answer of the user
        self.assertEqual(self.gate()[1], [(0, 0, 'Fire', 'normal')])

    def test_the_withdraw_of_the_same_answer_on_another_capture_is_a_withdraw_too_and_its_text_does_not_say_pc(self):
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        first = self.app_on(self.other_capture('cap2'), **STICKY)
        second = self.app_on(self.other_capture('cap3', delta=25), **STICKY)                          # the user said the same on a third capture of the board
        self.assertEqual(len({judged, first, second}), 3)
        self.assertEqual(self.gate()[:3], ([], [], False))
        silent(judge_store.withdraw_app, self.review, first, SESSION)
        sibling = judge_store.load(self.review)[second]                                               # `wrong` is about the rune: the sibling pass stopped it too
        self.assertEqual(sibling['status'], 'wrong')
        self.assertTrue(sibling['note'].endswith('was called wrong ' + judge_store.APP_NOTE))
        self.assertTrue(judge_store.withdrawn_in_app(sibling))
        self.assertEqual(self.gate()[:3], ([judged], [(0, 0, 'Fire', 'normal')], True))               # no word of the user in the app is left: as before
        self.assertEqual(silent(judge_store.withdraw_app, self.review, second, SESSION)[0], [])       # review 145 L6: not "settled ... on the PC"
        with self.assertRaises(judge_store.StoreError) as refused:
            judge_store.withdraw_app(self.review, second, 'bridge-runs/another-session')
        self.assertIn('another session', str(refused.exception))

    def test_another_rune_is_not_stopped_and_equal_pixels_are(self):
        fire = [(0, 0, 'Fire', 'normal')]
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        self.app(1, 0, 'light', ['sticky'], 'do not touch')                                           # another CELL of the same capture
        self.app_on(self.other_capture('cap2', (2, 0)), (2, 0), 'wood', ['sticky'], 'do not touch')   # another cell on another capture
        self.assertEqual(self.gate()[:3], ([judged], fire, True))
        self.capture('ref.png', self.tmp / 'new-board', 'new', (5, 4))                                # a NEW board (each cell but 5,4 has other pixels) ...
        same_cell = self.app_on(self.ask_on('ref.png', '0,0', self.tmp / 'new-board'), **STICKY)      # ... and the user names ITS cell 0,0 otherwise: another rune
        self.assertFalse(judge_store.same_rune(self.review, judged, same_cell, unreadable=True))
        self.assertFalse(judge_store.same_input(self.review, judged, same_cell))
        self.assertEqual(self.gate()[:3], ([judged], fire, True))
        pixels = self.app_on(self.other_capture('new-board-2', (0, 0), board='new2'), **STICKY)       # a new board on which cell 0,0 has EXACTLY the pixels of item A
        self.assertFalse(judge_store.same_rune(self.review, judged, pixels, unreadable=True))
        self.assertTrue(judge_store.same_input(self.review, judged, pixels))
        keys, cells_, covered, err = self.gate()                                                      # stricter: the cover reads pixels, so the judge answer stops
        self.assertEqual((keys, cells_, covered), ([], [], False))
        self.assertIn(f'(item {pixels[:12]}: fire:sticky / do not touch', err)

    def test_a_capture_that_cannot_be_compared_stops_the_judge(self):
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        other_cell = self.app_on(self.other_capture('cap-b', (1, 0)), (1, 0), 'light', ['sticky'], 'do not touch')
        (self.tmp / 'cap-b' / 'ref.png').unlink()                                                     # another cell: no question of the same rune, readable or not
        self.assertEqual(self.gate()[:3], ([judged], [(0, 0, 'Fire', 'normal')], True))
        other = self.app_on(self.other_capture('cap2'), **STICKY)
        (self.tmp / 'cap2' / 'ref.png').unlink()                                                      # the capture of the answer of the app is gone
        self.assertFalse(judge_store.same_rune(self.review, judged, other))                           # nothing is SETTLED on a guess ...
        self.assertEqual(self.gate()[:3], ([], [], False))                                            # ... and the refusing side refuses
        self.assertEqual(judge_store.app_against(self.review, judged, judge_store.load(self.review)[judged])[0], other)
        self.assertNotEqual(other_cell, other)

    def test_the_verdict_of_the_ask_flow_says_what_the_gate_says(self):
        """The judge is asked about a rune that the user named in the app on another capture (it may agree). Its answer is stored for the confirm. When it says
        something else, the verdict says "does not count" with the reason: the form is not taken away for an answer that the gate refuses."""
        self.app(0, 0, **STICKY)                                                                      # the user in the app, first
        self.app(1, 0, 'light', ['normal'], ORDINARY)
        differs, agrees = self.other_capture('cap2', (0, 0)), self.other_capture('cap3', (1, 0))
        runner = FakeJudge({(0, 0): reply('fire', confidence=0.95), (1, 0): reply('light', confidence=0.95)})
        with env(**EMULATOR), patch.object(judge_policy, 'POLICY_FILE', SHIPPED):
            said = {key: judge.provisional_answer(self.review, key, MODEL, cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet) for key in (differs, agrees)}
        self.assertEqual(len(runner.calls), 2)
        self.assertEqual([said[key]['status'] for key in (differs, agrees)], ['provisional', 'provisional'])
        self.assertEqual((said[agrees]['policy']['counts'], said[agrees]['policy']['reason']), (True, ''))    # the control: the judge agrees with the app
        self.assertFalse(said[differs]['policy']['counts'])
        self.assertTrue(said[differs]['policy']['reason'].startswith(judge_store.APP_STOPS))
        self.assertEqual(silent(self.usable, 'emulator', SHIPPED)[0], [agrees])
        self.assertEqual(judge_store.load(self.review)[differs]['who'], 'judge:' + MODEL)               # stored, for the confirm on the PC


# ------------------------------------------------------------------------------------------------ the Low rows
class PolicyFile(App):
    def text(self, old, new):
        shipped = SHIPPED.read_text(encoding='utf-8')
        self.assertEqual(shipped.count(old), 1, old)
        path = self.tmp / f'policy-text-{len(list(self.tmp.glob("policy-text-*")))}.json'
        path.write_text(shipped.replace(old, new), encoding='utf-8')
        return path

    def test_l1_a_key_that_is_two_times_in_the_file_is_a_broken_policy(self):
        self.judged(2, 0, 'wood', ['normal'], confidence=0.95)                                       # a judge answer that counts on the phone
        self.app(0, 0)
        self.assertTrue(judge_policy.load(self.text('"open": false,', '"open": false,')))             # the control: the file itself
        phone = '"phone": {"use": true, '
        for name, path in (('open: false, then true', self.text('"open": false,', '"open": false, "open": true,')),
                           ('open: true, then false', self.text('"open": false,', '"open": true, "open": false,')),
                           ('sources two times', self.text('"sources": {', '"sources": {}, "sources": {')),
                           ('the switch of the judge two times', self.text(phone, phone + '"use": true, ')),
                           ('version two times', self.text('"version": 1,', '"version": 1, "version": 1,'))):
            with self.subTest(file=name):
                self.assertTrue(json.loads(path.read_text(encoding='utf-8')))                         # the JSON reader takes it without a word
                with self.assertRaises(judge_policy.PolicyError) as refused:
                    judge_policy.load(path)
                self.assertIn('two times in one object', str(refused.exception))
                with env(**PHONE):                                                                     # a broken policy: nothing counts, for the judge too
                    got, err = silent(judge_store.current, self.review, None, path)
                self.assertEqual(got[0], [])
                self.assertIn('not used', err)

    def test_l2_an_open_entry_that_still_has_the_line_closed_is_a_broken_policy(self):
        key = self.app(0, 0)
        only_open = self.text('"open": false,', '"open": true,')                                      # a hand edit of the one field, the line `closed` stays
        with self.assertRaises(judge_policy.PolicyError) as refused:
            judge_policy.load(only_open)
        self.assertIn('still has the line `closed`', str(refused.exception))
        self.assertIn('deletes that line', str(refused.exception))
        with env(**PHONE):
            self.assertEqual(silent(judge_store.current, self.review, None, only_open)[0][0], [])     # it opens nothing
            self.assertEqual([r['key'] for r, _ in judge_store.current(self.review, None, self.opened)[0]], [key])   # the control: open, the line deleted
        self.assertNotIn('closed', json.loads(self.opened.read_text(encoding='utf-8'))['sources']['app'])
        self.assertIn('closed', json.loads(self.policy(open=False).read_text(encoding='utf-8'))['sources']['app'])

    def test_l3_no_device_known_is_not_the_phone_for_an_answer_of_the_app(self):
        serial = PHONE['TOS_SERIAL']
        known = judge_policy.class_known
        for environment, given, expected in (({}, None, False), ({}, '', False), ({}, ' ', False), ({'TOS_SERIAL': ' '}, None, False),
                                             ({'TOS_FAKE_SESSION': '0'}, None, False), (PHONE, 'emulator-5554', False), (EMULATOR, serial, False),
                                             (PHONE, None, True), (EMULATOR, None, True), (FAKE, None, True), ({}, serial, True), ({}, 'emulator-5554', True),
                                             (PHONE, serial, True), (dict(FAKE, **PHONE), 'emulator-5554', True)):
            self.assertEqual(known(environment, given), expected, (environment, given))
        app = self.app(0, 0)
        judged = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)                               # the judge pairs are as before, in each line
        current = lambda environment, given=None: (lambda got: (sorted(r['key'] for r, _ in got[0]), got[1]))(
            judge_store.current(self.review, environment, self.opened, given))
        both = sorted([app, judged])
        self.assertEqual(current(PHONE), (both, 'phone'))                                             # a named device that is not an emulator
        self.assertEqual(current({}, serial), (both, 'phone'))
        self.assertEqual(current(PHONE, serial), (both, 'phone'))
        self.assertEqual(current({}), ([judged], 'phone'))                                            # nothing known: `phone` is the strict fallback of the judge only
        self.assertEqual(current({}, ''), ([judged], 'phone'))
        self.assertEqual(current(PHONE, 'emulator-5554'), ([judged], 'phone'))                        # two different serials
        self.assertEqual(current(EMULATOR, serial), ([judged], 'phone'))
        self.assertEqual(current({}, 'emulator-5554'), ([judged], 'emulator'))                        # the probe P4 of the review: the argument says emulator ...
        self.assertEqual(self.recent({})[0], [(2, 0, 'Wood', 'normal')])                              # ... and rule b (it reads TOS_SERIAL only) has no app answer now
        self.assertEqual(sorted(self.recent(PHONE)[0]), [(0, 0, 'Fire', 'normal'), (2, 0, 'Wood', 'normal')])

    def test_l4_no_file_of_the_bridge_confirms_or_writes_an_answer_of_the_user(self):
        """The confirm of a provisional answer is the act of the user on the PC (pane, page, terminal). The service of the phone app must never do it for him.

        Work order 165: ONE file has ONE call. editor_table.py is the measuring tool of work order 136, no part of the service. It works on a COPY of the answers, and its call writes an old record
        again with the status `provisional`: it confirms nothing. It refuses the real answers before it writes; the proof is a test, and this scan fails when that test is gone or is skipped."""
        bridge = Path(__file__).resolve().parents[2] / 'bridge'
        files = [path for path in bridge.glob('*.py') if not path.name.startswith('test_')]
        self.assertGreaterEqual(len(files), 2)
        writers = r'pane_answer\.(?:confirm|save)|human_label|settle_provisional|confirm_form|judge_store\.set_status'
        found = {path.name: re.findall(rf'(?:{writers})[^\n#]*', path.read_text(encoding='utf-8', errors='replace')) for path in files}
        tool = [line.strip() for line in found.pop('editor_table.py')]
        self.assertEqual({name: lines for name, lines in found.items() if lines}, {})
        self.assertEqual(tool, ["judge_store.set_status(answers.review, old, 'provisional')"])
        proof = (bridge / 'test_editor_table.py').read_text(encoding='utf-8')
        self.assertEqual(not_run(proof, 'test_the_tool_refuses_the_real_answers_before_it_writes'), '')

    def test_the_scan_sees_a_proof_that_does_not_run(self):
        """Issue #139 (review 165, L4): with `@unittest.skip` above the proof the scan passed."""
        source = 'class Copy(unittest.TestCase):\n    def setUp(self):\n        self.tmp = 1\n\n    def test_proof(self):\n        self.assertTrue(self.tmp)\n'
        self.assertEqual(not_run(source, 'test_proof'), '')
        for old, new in (('def test_proof', 'def proof'), ('    def test_proof', "    @unittest.skip('later')\n    def test_proof"), ('class Copy', '@unittest.skipIf(True, "x")\nclass Copy'),
                         ('    def test_proof', '    @unittest.expectedFailure\n    def test_proof'), ('self.tmp = 1', "self.skipTest('later')"), ('self.assertTrue(self.tmp)', "raise unittest.SkipTest('later')")):
            with self.subTest(new):
                self.assertNotEqual(not_run(source.replace(old, new), 'test_proof'), '')


class Stamp(App):
    def test_l5_two_answers_of_one_item_never_share_a_time_stamp(self):
        when = '2026-12-25T10:00:00+00:00'
        record = lambda key, cell, base, at=when: judge_store.make_app_record(key, dict(base=base, states=['normal'], handling=ORDINARY), SESSION, 'f7', cell, when=at)
        key = self.ask(0, 0)
        judge_store.put(self.review, record(key, '0,0', 'fire'))
        described = judge_store.describe(self.review, judge_store.load(self.review)[key])
        self.assertEqual(described['stamp'], when)                                                    # the user sees `fire` and this stamp in the confirm view
        with self.assertRaises(judge_store.StoreError) as refused:                                    # a coarse clock: another answer with the same stamp
            judge_store.put(self.review, record(key, '0,0', 'water'))
        self.assertIn('has the time stamp of the answer that it replaces', str(refused.exception))
        self.assertEqual(judge_store.load(self.review)[key]['base'], 'fire')
        judge_store.put(self.review, record(key, '0,0', 'fire'))                                      # the same answer again: nothing changes for a confirm
        judge_store.put(self.review, record(key, '0,0', 'water', '2026-12-25T10:00:01+00:00'))        # another stamp: taken
        with self.assertRaises(judge_store.StoreError) as refused:                                    # the stamp that the user saw confirms nothing now
            pane_answer.confirm(key, 'correct', self.review, self.tmp / 'data', False, when, 'pane')
        self.assertIn('The answer of the app changed', str(refused.exception))
        judged = self.ask(2, 0)                                                                       # a judge record with this stamp, replaced by the app
        judge_store.put(self.review, judge_store.make_record(judged, MODEL, dict(base='wood', states=['normal'], handling=ORDINARY, confidence=0.95), when=when))
        with self.assertRaises(judge_store.StoreError):
            judge_store.put(self.review, record(judged, '2,0', 'wood'))                               # the same answer, but another source: the views differ
        self.assertEqual(judge_store.load(self.review)[judged]['who'], 'judge:' + MODEL)
        fresh = judge_store.make_app_record(judged, dict(base='wood', states=['normal'], handling=ORDINARY), SESSION, 'f7', '2,0')
        self.assertNotEqual(fresh['time'], when)                                                      # without `when`: the clock of the PC
        judge_store.put(self.review, fresh)
        self.assertEqual(judge_store.load(self.review)[judged]['who'], 'app')


if __name__ == '__main__':
    unittest.main()
