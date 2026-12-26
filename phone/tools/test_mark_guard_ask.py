"""Work order 148 round 2 (issue #125; review 148, M3 and L5): the ask flow knows the mark guard, and a record of the phone app meets the guard with real pictures.

M3. The ask flow ends a question without the user only for a judge answer that COUNTS (ask_user.judge_all, the pi extension .pi/extensions/ask-user/logic.js: both read
`policy.counts` of judge.verdict, which is judge_store.decide). After round 1 decide did not know the guard: for a weathered rune with a judge `normal` that is true in colour
the flow said "it counts", mode `first` showed no form, mode `after:90` took the form away, and the gate then refused the cell. Now decide asks the guard
(mark_guard.counts): such an answer does not count, the reason names the guard, and the question stays with the user.
  AskFlow    ask_user.finish with the real ask_user.judge_all (a fake judge model, a virtual clock) in the modes `first` (emulator) and `after:90` (phone); the result of
             pane_answer.judge (what the pi extension reads); decide against the two readers of the gate, record by record.
  AppRecord  L5: the older judge tests run with the guard out (test_judge.Store.GUARD). Here a record of the source `app` (work order 145) on recorded rune pictures,
             with the entry of the app OPEN in a temp copy of the policy, and the real guard.
The board `Board` and the fixtures come from test_mark_guard.py. No phone, no model call, no service, no recordings.
"""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import ask_user
import judge
import judge_policy
import judge_store
import mark_guard
import pane_answer
import review_queue as q
from test_judge import Clock, FakeJudge, env, reply, silent, EMULATOR, FAKE, PHONE, MODEL, ORDINARY
from test_mark_guard import Board, MARKED, NO_FLAG, OPEN, OUTLINED, PLAIN, dotted, board_answers, turn

TRUE = {(col, row): colour for col, row, colour in MARKED + PLAIN + OUTLINED}


class AskFlow(Board):
    def model(self):
        """The fake judge model: for each asked cell the true colour, the state normal, confidence 0.95 (the answer that the policy of every device class lets count)."""
        return FakeJudge(replies={cell: reply(colour, ['normal'], confidence=0.95) for cell, colour in TRUE.items()})

    def flow(self, col, row, mode, environment, answer_at=None, timeout=300.0):
        """ask_user.finish for one cell with the real ask_user.judge_all, on a virtual clock. ANSWER_AT: the second at which the user answers the form.
        Returns (exit code, the printed result, the clock, stderr, the calls of the judge model)."""
        summary, keys = ask_user.ask(self.run, [f'{col},{row}'], review=self.review)
        self.keys[(col, row)] = keys[0]
        clock, runner, real = Clock(), self.model(), ask_user.wait_for_answers

        def virtual(review, keys_, timeout_=ask_user.DEFAULT_TIMEOUT, poll=ask_user.DEFAULT_POLL, **_):
            def sleep(seconds):
                clock.sleep(seconds)
                if answer_at is not None and clock.now >= answer_at and not q.sheet(review)[keys[0]].get('who'):
                    q.human_label(review, keys[0], dict(base=TRUE[(col, row)], state=['weathered'], handling='do not touch'))
            return real(review, keys_, timeout_, poll, sleep=sleep, clock=clock.monotonic)
        out, err = io.StringIO(), io.StringIO()
        with env(**environment), contextlib.redirect_stderr(err), patch.object(ask_user, 'wait_for_answers', virtual):
            code = ask_user.finish(self.review, summary, keys, timeout, 2.0, out, mode, lambda: ask_user.judge_all(self.review, keys, MODEL, '', runner, self.tmp / 'cache'))
        return code, (json.loads(out.getvalue()) if out.getvalue() else None), clock.now, err.getvalue(), runner.calls

    # --- the weathered rune: the judge says `normal` with the true colour, the policy says yes, the guard says no -----------------------------------------
    def test_mode_first_shows_the_form_for_an_answer_that_the_guard_refuses(self):
        code, result, now, err, calls = self.flow(1, 0, ('first', 0), EMULATOR, timeout=30)          # nobody answers the form: the wait goes on to its end
        self.assertEqual((code, result['status'], len(calls)), (2, 'timeout', 1), err)
        self.assertGreaterEqual(now, 30)
        self.assertIn('the answer is stored for the user to confirm, but it does not count on this device (emulator: mark guard: the picture is not a clean normal water rune', err)
        self.assertIn('the wait goes on with the user', err)
        self.assertIn(self.keys[(1, 0)], [record['key'] for record in judge_store.pending(self.review)])          # stored, listed for the user
        code, result, now, err, calls = self.flow(4, 0, ('first', 0), EMULATOR, answer_at=10)        # the user answers the form: his answer is the result
        self.assertEqual((code, result['status']), (0, 'answered'), err)
        self.assertEqual((result['answers'][0]['who'], result['answers'][0]['states']), ('user', ['weathered']))
        self.assertIn('does not count on this device (emulator: mark guard', err)

    def test_mode_after_90_brings_the_form_back_for_an_answer_that_the_guard_refuses(self):
        code, result, now, err, calls = self.flow(1, 0, ('after', 90), PHONE, answer_at=120, timeout=900)
        self.assertEqual((code, result['status'], len(calls)), (0, 'answered', 1), err)             # the judge was asked once, after 90 s; then the user answered
        self.assertTrue(120 <= now < 126, now)
        self.assertEqual(result['answers'][0]['who'], 'user')
        self.assertIn('Waiting 90 s for the user; then the judge model answers (provisional).', err)
        self.assertIn('does not count on this device (phone: mark guard: the picture is not a clean normal water rune', err)
        code, result, now, err, calls = self.flow(4, 0, ('after', 90), PHONE, timeout=200)           # nobody answers: a timeout, never "provisional"
        self.assertEqual((code, result['status'], len(calls)), (2, 'timeout', 1), err)
        self.assertTrue(200 <= now < 206, now)

    def test_a_plain_rune_still_ends_the_question_in_both_modes(self):
        code, result, now, err, calls = self.flow(2, 0, ('first', 0), EMULATOR)
        self.assertEqual((code, result['status'], now), (3, 'provisional', 0.0), err)
        self.assertTrue(result['answers'][0]['policy']['counts'])
        self.assertIn('the mark guard', result['note'])
        code, result, now, err, calls = self.flow(2, 1, ('after', 90), PHONE, timeout=900)
        self.assertEqual((code, result['status']), (3, 'provisional'), err)
        self.assertTrue(90 <= now < 96, now)
        self.assertEqual(result['answers'][0]['policy'], dict(device_class='phone', counts=True, reason=''))

    def test_without_the_guard_in_decide_the_flow_says_that_the_weathered_answer_counts(self):
        """The twin (the state after round 1): decide without the guard. Mode first ends with "provisional" and no form; mode after:90 takes the form away."""
        with patch.object(mark_guard, 'counts', lambda review, record, listed=(): OPEN):
            code, result, now, err, _ = self.flow(1, 0, ('first', 0), EMULATOR, timeout=30)
            self.assertEqual((code, result['status'], now), (3, 'provisional', 0.0), err)
            self.assertTrue(result['answers'][0]['policy']['counts'])
            code, result, now, err, _ = self.flow(4, 0, ('after', 90), PHONE, answer_at=120, timeout=900)
            self.assertEqual((code, result['status']), (3, 'provisional'), err)
        found, _ = self.recent()                                                                  # and the gate refuses both cells all the same
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertEqual(sorted(found.guard), [(1, 0), (4, 0)])

    def test_the_result_of_the_pane_tool_says_that_the_answer_does_not_count(self):
        """pane_answer.judge is what the pi extension calls; its askFlow ends the question only for `policy.counts === true` (test-logic.js has the flow)."""
        for environment, klass in ((EMULATOR, 'emulator'), (PHONE, 'phone')):
            for (col, row), counts in (((1, 0), False), ((0, 3), False), ((2, 0), True)):
                key = self.keys.get((col, row)) or self.ask(col, row)
                with env(**environment):
                    result, _ = silent(pane_answer.judge, key, self.review, MODEL, cache=self.tmp / 'cache', runner=self.model())
                self.assertEqual((result['status'], result['policy']['device_class'], result['policy']['counts']), ('provisional', klass, counts), (col, row))
                self.assertEqual(result['policy']['reason'].startswith('mark guard: the picture is not a clean normal water rune'), not counts, result['policy']['reason'])
                with env(**environment):
                    self.assertEqual(judge.verdict(self.review, key, judge_store.load(self.review)[key])['counts'], counts)

    # --- decide and the gate ----------------------------------------------------------------------------------------------------------------------
    def test_decide_says_what_the_two_readers_of_the_gate_do_record_by_record(self):
        for col, row, colour in MARKED + PLAIN + OUTLINED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        policy = judge_policy.load()
        records = judge_store.load(self.review)
        for environment, klass in ((PHONE, 'phone'), (EMULATOR, 'emulator'), (FAKE, 'fake')):
            found, _ = self.recent(**environment)
            rules, _ = self.rules(**environment)
            opened = {(a['col'], a['row']) for a in found if a['provisional']}
            self.assertEqual(opened, {(col, row) for col, row, _ in PLAIN}, klass)
            for col, row, colour in MARKED + PLAIN + OUTLINED:
                ok, why = judge_store.decide(self.review, records[self.keys[(col, row)]], policy, klass)
                self.assertEqual(ok, (col, row) in opened, (klass, col, row, why))
                self.assertEqual(ok, silent(rules.covered, self.png(col, row))[0][0], (klass, col, row))
                self.assertEqual(why.startswith('mark guard: '), not ok)
            listed = [record['key'] for record, _ in judge_store.usable(self.review, policy, klass)]
            self.assertEqual(len(listed), len(MARKED + PLAIN + OUTLINED))        # usable() still lists the refused records: the readers need them as witnesses (M2)

    def test_an_answer_for_a_rune_with_a_refused_record_on_another_capture_does_not_count(self):
        """The witness rule of rule b, seen from the store: the plain Water 2,0 has a clean record on the first capture and a record on a second capture where the rune
        has a faint outline (refused). The cell takes no provisional answer; decide says so for the clean record too."""
        key = self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        policy = judge_policy.load()
        self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[key], policy, 'phone'), OPEN)
        other = self.judged_on(self.second_capture(change={(2, 0): dotted(self.SMALL[2], 32)}), 2, 0, 'water')
        records = judge_store.load(self.review)
        for klass, environment in (('phone', PHONE), ('emulator', EMULATOR)):
            ok, why = judge_store.decide(self.review, records[key], policy, klass)
            self.assertFalse(ok, klass)
            self.assertTrue(why.startswith(f'mark guard: another provisional answer about this rune (item {other[:12]}) was refused, and a cell with a refused answer takes no '
                                           f'provisional answer at all: the picture is not a clean normal water rune'), why)
            self.assertFalse(judge_store.decide(self.review, records[other], policy, klass)[0])
            self.assertEqual([a for a in self.recent(**environment)[0] if a['provisional']], [])
        self.judged_on(self.second_capture('run3', mark=2), 2, 1, 'light')                          # a clean record for ANOTHER rune changes nothing
        self.assertFalse(judge_store.decide(self.review, records[key], policy, 'phone')[0])
        key = self.judged(2, 1, 'light', ['normal'], confidence=0.95)
        self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[key], policy, 'phone'), OPEN)

    def test_a_guard_that_cannot_run_does_not_count(self):
        key = self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        record, policy = judge_store.load(self.review)[key], judge_policy.load()
        self.judged_on(self.second_capture(), 2, 0, 'water')                                        # a second listed record for the rune, so that same_rune is asked
        self.assertEqual(judge_store.decide(self.review, record, policy, 'phone'), OPEN)
        for broken in (patch.object(mark_guard, 'counts', side_effect=RuntimeError('boom')), patch.object(mark_guard, 'Clean', side_effect=OSError('gone')),
                       patch.object(judge_store, 'same_rune', side_effect=ValueError('no frame'))):
            with broken:
                ok, why = judge_store.decide(self.review, record, policy, 'phone')
            self.assertFalse(ok)
            self.assertIn('mark guard: it cannot run', why)
        with patch.object(mark_guard, 'verdict', side_effect=RuntimeError('boom')):
            self.assertEqual(judge_store.decide(self.review, record, policy, 'phone')[1][:25], 'mark guard: it cannot run')

    def test_an_answer_that_the_policy_refuses_does_not_reach_the_guard(self):
        key = self.judged(2, 0, 'water', ['normal'], confidence=0.50)                               # below the threshold
        with patch.object(mark_guard, 'counts', side_effect=AssertionError('the guard was asked')):
            ok, why = judge_store.decide(self.review, judge_store.load(self.review)[key], judge_policy.load(), 'phone')
        self.assertFalse(ok)
        self.assertIn('below the threshold', why)


class AppRecord(Board):
    """Review 148, L5: a record of the source `app` (work order 145) with recorded rune pictures and the real guard. The entry of the app ships closed; here a temp
    copy of the policy has it open. The guard does not ask who wrote the record."""

    SESSION, FRAME = 'bridge-runs/20261225-s1', 'f7'    # a made-up session folder and frame name, as in test_judge_145_app.py

    def setUp(self):
        super().setUp()
        data = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))
        data['sources']['app']['open'] = True
        data['sources']['app'].pop('closed', None)
        path = self.tmp / 'policy-open.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        opened = patch.object(judge_policy, 'POLICY_FILE', path)
        opened.start()
        self.addCleanup(opened.stop)

    def app(self, col, row, base, states=('normal',)):
        key = self.keys.get((col, row)) or self.ask(col, row)
        judge_store.put(self.review, judge_store.make_app_record(key, dict(base=base, states=list(states), handling=ORDINARY), self.SESSION, self.FRAME, (col, row)))
        return key

    def test_the_guard_refuses_a_marked_rune_and_opens_a_plain_one_for_a_record_of_the_app(self):
        weathered, plain, outline = self.app(1, 0, 'water'), self.app(2, 0, 'water'), self.app(0, 3, 'water')
        called_enhanced = self.app(2, 1, 'light', ['enhanced'])                                     # a plain picture, called enhanced: the user has no clean enhanced Light
        found, err = self.recent()                                                                  # a named real phone: the only class on which the app counts
        self.assertEqual(sorted((a['col'], a['row'], a['provisional']['who']) for a in found if a['provisional']), [(2, 0, 'app')])
        self.assertEqual(sorted(found.guard), [(0, 3), (1, 0), (2, 1)])
        self.assertIn('weak pixels in one edge line', found.guard[(0, 3)])
        self.assertIn('the user has confirmed no clean enhanced light rune', found.guard[(2, 1)])
        self.assertEqual(err.count('REFUSED: mark guard'), 3)
        said, _ = silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG)
        self.assertIn('named Water/normal for this cell', said[0])
        self.assertIsNone(board_answers.match(found, self.SMALL[1], 1, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG))
        policy, records = judge_policy.load(), judge_store.load(self.review)
        self.assertEqual(judge_store.decide(self.review, records[plain], policy, 'phone'), OPEN)
        for key in (weathered, outline, called_enhanced):
            ok, why = judge_store.decide(self.review, records[key], policy, 'phone')
            self.assertFalse(ok)
            self.assertTrue(why.startswith('mark guard: '), why)
        rules, _ = self.rules()                                                                     # the scope of the app is one cell of one board: the store-wide reader never has it
        self.assertEqual((rules._prov_crops, rules.guard_refused), ({}, {}))
        self.assertFalse(rules.covered(self.png(2, 0))[0])

    def test_without_the_guard_the_same_records_open_the_marked_runes(self):
        self.app(1, 0, 'water'), self.app(0, 3, 'water')
        with patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN):
            found, _ = self.recent()
        self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), [(0, 3), (1, 0)])


if __name__ == '__main__':
    unittest.main()
