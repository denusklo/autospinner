"""Work order 145 round 3 (issue #123; review 145 round 2: the Medium N1, and the Low rows N2 and N4).

N1, the decision of the commander (the strict way): A STOP NEVER REMOVES A WITNESS. A judge record that the app stops can never be an ANSWER, but the
readers also used it to find answers that DISAGREE (rule b: two answers for one cell give no answer; KnownStates: of two provisional answers that disagree
the older one stays). At the head of round 2 a stopped record was left out of the list, so it no longer spoke against another judge record, and that
record counted although it did not count before review 145 (head e2561de): a stop made the gate accept MORE.
Pinned here: the cases of the review (T1, T2, the phone with a second state, the open entry N2), the way out, the lines (N4), the verdict of the ask
flow, the probe "T1-base".
test_judge_145_group.py: the whole group (a record that leaves the list lets no third record count), each way in which two records can meet, an answer
of the app with no device known (the filter of L3). test_judge_145_subset.py: made stores, THE SUBSET (the cells that open are a part of the cells that
open with the list of e2561de) and "no record of the app: equal". (Three files so that each stays a fast test file.)
Temp review folders only: no phone, no model call (a fake judge), no service. Rule b runs with the REAL pixel test of turn.py unless a test says otherwise.
"""
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2

import judge
import judge_policy
import judge_store
import known_states as ks
import pane_answer
from test_judge import FakeJudge, env, silent, reply, EMULATOR, FAKE, PHONE, MODEL, ORDINARY
from test_judge_79_phone import SecondCapture, MOVABLE
from test_judge_145_app import App, SHIPPED, SESSION, board_answers
import turn   # test_judge_145_app put the scripts folder on the path

ALWAYS = lambda live, saved, bottom=False: True                                       # each capture passes as the board (the tests of round 1 and 2)
REAL = lambda live, saved, bottom=False: turn.answer_pixels(live, saved, bottom)      # the pixel test of rule b (turn.py), as judge_store.same_board_frames calls it
ORDER = ('fire', 'light', 'wood', 'water', 'dark', 'heart')                           # the colour of column c on the board of test_judge_79_phone.Coloured


def open_policy(path, phone_states=None, open_=True):
    """A copy of the shipped policy at PATH: the entry of the app OPEN (without its line `closed`), and/or the phone class with PHONE_STATES."""
    data = json.loads(SHIPPED.read_text(encoding='utf-8'))
    if open_:
        data['sources']['app']['open'] = True
        data['sources']['app'].pop('closed')
    if phone_states:
        data['classes']['phone']['states'] = list(phone_states)
    Path(path).write_text(json.dumps(data), encoding='utf-8')
    return Path(path)


# ------------------------------------------------------------------------------------------------ the cases of the review
class Board(SecondCapture, App):
    """Item A: the question about a cell on the first capture. More items of THE SAME cell come from other captures of the unchanged board (the cell keeps
    its pixels, another cell changes: each capture passes the real pixel test of rule b against the live board), or from a new board."""

    def setUp(self):
        super().setUp()
        self.captures = 0

    def again(self, cell=(0, 0), board='same'):
        """The item of CELL on one more capture: of the unchanged board (another cell has other pixels), or of a NEW board (`new`: each other cell changed)."""
        self.captures += 1
        folder = self.tmp / f'cap{self.captures}'
        if board == 'same':
            other = [(5, 4), (4, 4), (3, 4), (5, 3), (4, 3), (3, 3)][self.captures % 6]
            self.capture('ref.png', folder, 'same', other, 3 + self.captures % 7)
        else:
            self.capture('ref.png', folder, 'new' if board == 'new' else 'new2', (5, 4))
        return self.ask_on('ref.png', f'{cell[0]},{cell[1]}', folder)

    def judge_on(self, key, base='fire', states=('normal',), handling=ORDINARY, confidence=0.95):
        judge_store.put(self.review, judge_store.make_record(key, MODEL, dict(base=base, states=list(states), handling=handling, confidence=confidence, reason='sample')))
        return key

    def app_on(self, key, cell=(0, 0), base='fire', states=('normal',), handling=ORDINARY):
        judge_store.put(self.review, judge_store.make_app_record(key, dict(base=base, states=list(states), handling=handling), SESSION, 'f8', cell))
        return key

    def gate(self, policy=SHIPPED, environment=EMULATOR, similar=REAL, cell=(0, 0), store_wide=True):
        """What the gate has with the policy file POLICY on a device of ENVIRONMENT: (the keys of judge_store.current, the answers of rule b for the live
        board A with the REAL pixel test of turn.py, KnownStates.covered for the pixels of CELL on board A, the KnownStates object, the lines on stderr).
        STORE_WIDE false: rule b only (covered and the object are None)."""
        with env(**environment), patch.object(judge_policy, 'POLICY_FILE', policy):
            (pairs, _), err = silent(judge_store.current, self.review)
            found, _ = silent(board_answers.recent, self.review, board=self.board(), similar=similar)
            rules = covered = None
            if store_wide:
                rules, _ = silent(ks.KnownStates, self.review)
                with contextlib.redirect_stderr(io.StringIO()):
                    covered = rules.covered(cv2.imencode('.png', self.tiles[6 * cell[1] + cell[0]])[1].tobytes())[0]
        return sorted(r['key'] for r, _ in pairs), sorted((a['col'], a['row'], a['colour'], a['state']) for a in found), covered, rules, err

    def kind(self, rules, state):
        with contextlib.redirect_stderr(io.StringIO()):
            return rules.kind_handling(state)[0]

    def token(self, rules, base, state='normal'):
        with contextlib.redirect_stderr(io.StringIO()):
            return rules.lookup(base, state).token


class Witness(Board):
    def test_t1_a_stopped_judge_answer_still_speaks_against_the_other_judge_answer_for_the_cell(self):
        """T1 of review 145 round 2 (classes emulator and fake, the shipped policy, the real pixel test): judge `fire normal` on capture 1 and judge
        `fire enhanced` (or `water normal`) on capture 3 of one board: rule b gives nothing for the cell (two answers). Then the app says `fire normal` (or
        `fire enhanced`) on capture 2. At the head of round 2 the judge answer that the app did NOT stop then counted alone: a stop
        opened the cell. Each case has its own store."""
        for number, (third, app) in enumerate(((('fire', 'enhanced'), ('fire', 'normal')), (('fire', 'enhanced'), ('fire', 'enhanced')),
                                               (('water', 'normal'), ('fire', 'normal')))):
            with self.subTest(third=third, app=app):
                self.review, self.keys = self.tmp / f'review-{number}', {}
                first = self.judge_on(self.ask(0, 0), 'fire')
                between = self.again()
                other = self.judge_on(self.again(), third[0], [third[1]])
                self.assertTrue(judge_store.same_rune(self.review, first, other) and judge_store.same_rune(self.review, first, between))
                keys, cells_, _, _, err = self.gate(store_wide=False)                                     # before the answer of the app: two answers, no answer
                self.assertEqual((keys, cells_, err), (sorted([first, other]), [], ''))
                self.app_on(between, (0, 0), app[0], [app[1]])
                mine, against = (first, other) if app == ('fire', 'normal') else (other, first)           # the app agrees with MINE and stops AGAINST
                for environment in (EMULATOR, FAKE):
                    keys, cells_, covered, _, err = self.gate(SHIPPED, environment, store_wide=environment is FAKE)
                    self.assertEqual((keys, cells_), ([], []), environment)                               # the stopped one is no answer, and it is still a witness
                    self.assertIn(f'PROVISIONAL judge answer {against[:12]} ({against == first and "fire:normal" or ":".join(third)}) dropped: '
                                  f'{judge_store.APP_STOPS} (item {between[:12]}', err)
                    self.assertIn(f'PROVISIONAL judge answer {mine[:12]} ({mine == first and "fire:normal" or ":".join(third)}) dropped: '
                                  f'{judge_store.WITNESS_STOPS} (item {against[:12]}', err)
                    self.assertIn('the same cell position', err)
                self.assertIs(covered, False)
                self.assertEqual(set(judge_store.stopped(self.review, judge_policy.load(SHIPPED), 'emulator')), {first, other})
                self.assertEqual({r['status'] for r in judge_store.load(self.review).values()}, {'provisional'})   # nothing is settled: each record waits
                self.assertEqual(len(judge_store.pending(self.review)), 3)

    def test_t1_on_the_phone_only_a_normal_answer_is_in_the_list_so_the_other_one_was_never_a_witness_there(self):
        first = self.judge_on(self.ask(0, 0), 'fire')
        between = self.again()
        other = self.judge_on(self.again(), 'fire', ['enhanced'])                                        # not in the list of the phone, at e2561de and now
        fire = [(0, 0, 'Fire', 'normal')]
        self.assertEqual(self.gate(SHIPPED, PHONE)[:3], ([first], fire, True))
        self.app_on(between, (0, 0), 'fire')                                                             # agrees with the one record of the list
        keys, cells_, covered, _, err = self.gate(SHIPPED, PHONE)
        self.assertEqual((keys, cells_, covered), ([first], fire, True))                                  # as at e2561de
        self.assertNotIn('dropped', err)
        self.assertEqual(self.gate(SHIPPED, EMULATOR)[:3], ([], [], False))                               # the emulator has both in its list: T1
        self.assertNotEqual(other, first)

    def test_t1_on_a_phone_with_a_second_state_in_the_policy(self):
        """Review 145 round 2: "with a temp policy that gives the phone a second state, T1 opens the cell on the phone too". Not with a witness."""
        two_states = open_policy(self.tmp / 'two-states.json', ('normal', 'enhanced'), open_=False)
        first = self.judge_on(self.ask(0, 0), 'fire')
        between = self.again()
        other = self.judge_on(self.again(), 'fire', ['enhanced'])
        keys, cells_, _, _, _ = self.gate(two_states, PHONE)
        self.assertEqual((keys, cells_), (sorted([first, other]), []))                                    # two answers for the cell: no answer
        self.app_on(between, (0, 0), 'fire', ['enhanced'])
        keys, cells_, covered, _, err = self.gate(two_states, PHONE)
        self.assertEqual((keys, cells_, covered), ([], [], False))
        self.assertIn(judge_store.WITNESS_STOPS, err)

    def test_t2_a_stopped_judge_answer_still_holds_the_kind_of_its_state(self):
        """T2 of the review: an older judge record `fire sticky / do not touch` for cell 0,0 and a newer one `light sticky / may be moved` for cell 1,0.
        KnownStates keeps the older one: the kind `sticky` is `do not touch`, and cell 1,0 is not covered. Then the app says `fire normal` about cell 0,0 on
        another capture. At the head of round 2 the kind became `may be moved` and cell 1,0 was covered."""
        older = self.judge_on(self.ask(0, 0), 'fire', ['sticky'], 'do not touch')
        newer = self.judge_on(self.ask(1, 0), 'light', ['sticky'], MOVABLE)
        self.assertLess(judge_store.load(self.review)[older]['time'], judge_store.load(self.review)[newer]['time'])
        keys, _, covered, rules, _ = self.gate(cell=(1, 0))
        self.assertEqual((keys, self.kind(rules, 'sticky'), covered), (sorted([older, newer]), 'do not touch', False))
        self.app_on(self.again(), (0, 0), 'fire')
        for environment in (EMULATOR, FAKE):
            keys, _, covered, rules, err = self.gate(SHIPPED, environment, cell=(1, 0))
            self.assertEqual((keys, self.kind(rules, 'sticky'), covered), ([], None, False), environment)   # no rule: the cell is asked, nothing opens
            self.assertIn(f'dropped: {judge_store.WITNESS_STOPS} (item {older[:12]}: fire:sticky / do not touch; the same states with another handling)', err)
            self.assertFalse(self.gate(SHIPPED, environment, cell=(0, 0))[2])

    def test_n2_with_the_open_entry_the_answer_of_the_app_and_the_judge_answer_that_it_stops_give_no_answer_as_before(self):
        """N2 of the review: open entry, a named phone, judge `fire normal` on capture 1, app `fire enhanced` on capture 2. At e2561de rule b had two answers
        for the cell and gave none. At the head of round 2 the answer of the app counted alone. A stop never removes a witness: none again."""
        judged = self.judge_on(self.ask(0, 0), 'fire')
        self.assertEqual(self.gate(self.opened, PHONE)[:3], ([judged], [(0, 0, 'Fire', 'normal')], True))
        said = self.app_on(self.again(), (0, 0), 'fire', ['enhanced'])
        keys, cells_, covered, _, err = self.gate(self.opened, PHONE)
        self.assertEqual((keys, cells_, covered), ([], [], False))
        self.assertIn(f'PROVISIONAL app answer {said[:12]} (fire:enhanced) dropped: {judge_store.WITNESS_STOPS} (item {judged[:12]}', err)
        agrees = self.app_on(self.again((1, 0)), (1, 0), 'light')                                        # the control: an answer of the app that meets no stopped record counts
        self.assertEqual(self.gate(self.opened, PHONE)[:2], ([agrees], [(1, 0, 'Light', 'normal')]))
        silent(judge_store.withdraw_app, self.review, said, SESSION)                                     # Clear in the app: the judge answer counts as before
        self.assertEqual(self.gate(self.opened, PHONE)[:3], (sorted([judged, agrees]), [(0, 0, 'Fire', 'normal'), (1, 0, 'Light', 'normal')], True))

    def test_the_way_out_a_verdict_on_the_pc_for_the_stopped_answer_and_the_text_that_says_so(self):
        first = self.judge_on(self.ask(0, 0), 'fire')
        between = self.again()
        other = self.judge_on(self.again(), 'fire', ['enhanced'])
        self.app_on(between, (0, 0), 'fire')                                                             # stops `fire enhanced`; `fire normal` agrees with the app
        self.assertEqual(self.gate()[:3], ([], [], False))
        policy = judge_policy.load(SHIPPED)
        records = judge_store.load(self.review)
        for klass in ('emulator', 'fake'):                                                               # the verdict of the ask flow says what the gate says
            ok, why = judge_store.decide(self.review, records[other], policy, klass)
            self.assertFalse(ok)
            self.assertTrue(why.startswith(judge_store.APP_STOPS), why)
            self.assertTrue(why.endswith('the cell is asked again; ' + judge_store.LIFT), why)           # review 145 N4: the line says the way out
            ok, why = judge_store.decide(self.review, records[first], policy, klass)
            self.assertFalse(ok)
            self.assertTrue(why.startswith(judge_store.WITNESS_STOPS), why)
            self.assertIn('to lift it, settle the answers that wait on the PC (pane_answer.py pending) or answer the question', why)
        self.assertEqual(judge_store.decide(self.review, records[first], policy, 'phone'), (True, ''))    # the phone never had `enhanced` in its list
        pane_answer.confirm(other, 'wrong', self.review, self.tmp / 'data', False, records[other]['time'])   # the user on the PC: the stopped answer is wrong
        fire = [(0, 0, 'Fire', 'normal')]
        keys, cells_, covered, _, err = self.gate()                                                       # it is in no list now, as at e2561de after this verdict
        self.assertEqual((keys, cells_, covered), ([first], fire, True))
        self.assertNotIn('dropped', err)

    def test_the_line_after_a_wrong_on_the_pc_for_the_answer_of_the_app_does_not_call_it_the_word_of_the_user(self):
        judged = self.judge_on(self.ask(0, 0), 'fire')
        said = self.app_on(self.again(), (0, 0), 'fire', ['sticky'], 'do not touch')
        ok, why = judge_store.decide(self.review, judge_store.load(self.review)[judged], judge_policy.load(SHIPPED), 'emulator')
        self.assertIn('does not count against the word of the user, the cell is asked again; to lift it, confirm the judge answer on the PC or answer the question', why)
        pane_answer.confirm(said, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[said]['time'])
        ok, why = judge_store.decide(self.review, judge_store.load(self.review)[judged], judge_policy.load(SHIPPED), 'emulator')
        self.assertFalse(ok)
        self.assertIn('called wrong on the PC', why)
        self.assertNotIn('the word of the user', why)
        self.assertIn('a `wrong` for the answer of the app does not make the judge right, the cell is asked again; ' + judge_store.LIFT, why)

    def test_the_verdict_of_the_ask_flow_for_a_judge_answer_that_a_stopped_one_speaks_against(self):
        """The judge is asked about a third capture of a rune. Its answer agrees with the app, but a judge answer that the app stopped says something else
        about the cell: the verdict says "does not count", so the form stays with the user (the gate refuses the cell)."""
        self.judge_on(self.ask(0, 0), 'fire', ['enhanced'])
        self.app_on(self.again(), (0, 0), 'fire')
        third = self.again()
        with env(**EMULATOR), patch.object(judge_policy, 'POLICY_FILE', SHIPPED):
            said = judge.provisional_answer(self.review, third, MODEL, cache=self.tmp / 'cache', runner=FakeJudge(default=reply('fire', confidence=0.95)), sheet_file=self.sheet)
        self.assertEqual((said['status'], said['policy']['counts']), ('provisional', False))
        self.assertTrue(said['policy']['reason'].startswith(judge_store.WITNESS_STOPS), said['policy']['reason'])
        self.assertEqual(self.gate()[:3], ([], [], False))

    def test_an_answer_of_the_app_for_the_item_of_the_judge_record_replaces_it_as_at_e2561de(self):
        """The probe "T1-base" of the review ("not new in kind"): the app answers THE ITEM of a judge record. That record is replaced (work order 145: the word
        of the user for this capture takes its place) and is in no store any more, at e2561de and now: it is no witness. This test pins that, so that a
        change of it is a decision. The other judge record counts only when it says what the user said in the app."""
        first = self.judge_on(self.ask(0, 0), 'fire')
        other = self.judge_on(self.again(), 'fire', ['enhanced'])
        self.assertEqual(self.gate()[:2], (sorted([first, other]), []))
        silent(self.app_on, first, (0, 0), 'fire', ['enhanced'])                                         # replaces `fire normal`; agrees with the other record
        self.assertEqual(self.gate()[:2], ([other], [(0, 0, 'Fire', 'enhanced')]))
        self.app_on(first, (0, 0), 'fire', ['normal'])                                                   # the user corrects the answer in the app: now it stops the other record
        self.assertEqual(self.gate()[:3], ([], [], False))


if __name__ == '__main__':
    unittest.main()
