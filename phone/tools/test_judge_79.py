"""Work order 79: the judge follow-ups of the first emulator use.

1. The judge MODE comes from judge-policy.json per device class (emulator and fake: first; phone: after:90); the environment variable of the process that
   asks and the --judge option override it; the line says which mode is in force and why.
2. Every "is there an answer for this state" check reads through the ONE policy gate (a provisional judge answer counts exactly where judge-policy.json
   says so; on a real phone only a plain normal answer with the right colour counts).
3. The two Mediums of review 76 round 2 (M1: a rejected answer comes back for the same pixels; M2: a provisional answer takes a user rule away).

No model call, no phone: a FAKE judge stands in for pi, every store is a private temp folder.
"""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import judge
import judge_policy
import judge_store
import known_states as ks
import pane_answer
import review_queue as q
from test_judge import Store, FakeJudge, env, silent, reply, EMULATOR, FAKE, PHONE, MODEL, ORDINARY
from rune_data import cells

SCRIPTS = Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'
sys.path.insert(0, str(SCRIPTS))
import special_cells  # noqa: E402

MOVABLE = special_cells.MOVABLE_HANDLING


def policy_file(folder, **modes):
    """A copy of the shipped policy with other modes (a dict class -> mode, None removes the key)."""
    data = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))
    for klass, mode in modes.items():
        if mode is None:
            data['classes'][klass].pop('mode', None)
        else:
            data['classes'][klass]['mode'] = mode
    path = Path(folder) / 'policy.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


class ModeFromPolicy(unittest.TestCase):
    def mode(self, environment=None, **kwargs):
        return judge_policy.judge_mode(env=environment or {}, **kwargs)

    def test_the_shipped_policy_gives_emulator_and_fake_first_and_phone_after_90(self):
        policy = judge_policy.load()
        self.assertEqual({k: v.get('mode') for k, v in policy['classes'].items()}, {'fake': 'first', 'emulator': 'first', 'phone': 'after:90'})
        for klass, text in (('emulator', 'first'), ('fake', 'first'), ('phone', 'after:90')):
            info = self.mode(klass=klass)
            self.assertEqual((info['text'], info['source'], info['device_class']), (text, 'policy', klass))
            self.assertIn(f'Judge mode: {text} ({klass} class;', info['line'])
            self.assertIn('judge-policy.json', info['line'])

    def test_the_serial_that_gets_the_input_decides_the_class_and_no_serial_is_a_phone(self):
        self.assertEqual(self.mode()['device_class'], 'phone')
        self.assertEqual((self.mode()['text'], self.mode()['kind'], self.mode()['seconds']), ('after:90', 'after', 90.0))
        self.assertEqual(self.mode(serial='emulator-5554')['text'], 'first')
        self.assertEqual(self.mode({'TOS_SERIAL': 'emulator-5554'})['text'], 'first')
        self.assertEqual(self.mode({'TOS_SERIAL': 'emulator-5554'}, serial='R58M12ABCDE')['text'], 'after:90')      # the tool names another device: a phone
        self.assertEqual(self.mode({'TOS_SERIAL': 'R58M12ABCDE'}, serial='emulator-5554')['text'], 'after:90')
        self.assertEqual(self.mode({'ANDROID_SERIAL': 'emulator-5554'})['text'], 'after:90')                          # not read
        self.assertEqual(self.mode({'TOS_FAKE_SESSION': '1'})['text'], 'first')
        self.assertEqual(self.mode({'TOS_FAKE_SESSION': '1'}, serial='R58M12ABCDE')['device_class'], 'fake')

    def test_the_environment_of_the_process_overrides_the_policy_and_the_line_says_so(self):
        info = self.mode({'TOS_SERIAL': 'emulator-5554', 'ASK_USER_JUDGE': 'off'})
        self.assertEqual((info['text'], info['source']), ('off', 'environment'))
        self.assertIn('ASK_USER_JUDGE', info['line'])
        self.assertIn('overrides the policy of the emulator class (first)', info['line'])
        info = self.mode({'ASK_USER_JUDGE': 'first'})                      # a phone, the environment asks for first
        self.assertEqual((info['text'], info['source'], info['device_class']), ('first', 'environment', 'phone'))
        self.assertEqual(self.mode({'ASK_USER_JUDGE': 'after:30'})['text'], 'after:30')
        info = self.mode({'TOS_SERIAL': 'emulator-5554', 'ASK_USER_JUDGE': '  '})   # set but empty: not set, the policy decides
        self.assertEqual((info['text'], info['source']), ('first', 'policy'))

    def test_the_option_beats_the_environment_and_a_wrong_value_means_off_with_a_warning(self):
        info = self.mode({'TOS_SERIAL': 'emulator-5554', 'ASK_USER_JUDGE': 'first'}, flag='off')
        self.assertEqual((info['text'], info['source']), ('off', 'option'))
        for given in ({'ASK_USER_JUDGE': 'banana'}, {}):
            info = self.mode({'TOS_SERIAL': 'emulator-5554', **given}, flag='banana' if not given else None)
            self.assertEqual(info['text'], 'off', given)
            self.assertIn('must be off, first or after', info['warning'])
            self.assertIn('wrong value', info['line'])                    # no fall back to the policy

    def test_a_broken_policy_or_a_class_without_a_mode_is_off(self):
        with tempfile.TemporaryDirectory() as folder:
            info = self.mode(klass='emulator', path=policy_file(folder, emulator=None))
            self.assertEqual(info['text'], 'off')
            self.assertIn('gives class emulator no mode', info['line'])
            info = self.mode(klass='emulator', path=Path(folder) / 'missing.json')
            self.assertEqual(info['text'], 'off')
            self.assertIn('cannot be read', info['line'])
            for bad in ('sometimes', '', 5, 'after:0', 'after:x'):
                path = policy_file(folder, emulator='first')
                data = json.loads(path.read_text(encoding='utf-8'))
                data['classes']['emulator']['mode'] = bad
                path.write_text(json.dumps(data), encoding='utf-8')
                with self.assertRaises(judge_policy.PolicyError, msg=repr(bad)):
                    judge_policy.load(path)
                self.assertEqual(self.mode(klass='emulator', path=path)['text'], 'off', bad)    # fails closed
            info = self.mode(klass='phone', path=policy_file(folder, phone='after:45'))
            self.assertEqual((info['kind'], info['seconds'], info['text']), ('after', 45.0, 'after:45'))

    def test_the_mode_never_changes_what_counts(self):
        for mode in ('off', 'first', 'after:5'):
            with tempfile.TemporaryDirectory() as folder:
                loaded = judge_policy.load(policy_file(folder, phone=mode))
                self.assertEqual(loaded['classes']['phone']['states'], ['normal'])
                base = dict(model=MODEL, base='fire', states=['normal'], handling=ORDINARY, confidence=0.99)
                self.assertTrue(judge_policy.decide(base, loaded, 'phone')[0])
                self.assertFalse(judge_policy.decide(dict(base, states=['enhanced']), loaded, 'phone')[0])

    def test_the_policy_cli_prints_the_mode(self):
        out = io.StringIO()
        with env(TOS_SERIAL='emulator-5554'), contextlib.redirect_stdout(out):
            self.assertEqual(judge_policy.main(['--mode']), 0)
        data = json.loads(out.getvalue())
        self.assertEqual((data['text'], data['device_class']), ('first', 'emulator'))
        out = io.StringIO()
        with env(), contextlib.redirect_stdout(out):
            judge_policy.main(['--class', 'phone'])
        self.assertEqual(json.loads(out.getvalue())['mode'], 'after:90')


class ModeInTheTools(Store):
    def pane(self, *args, **environment):
        out = io.StringIO()
        with env(**environment):
            code = pane_answer.main(list(args), out)
        return code, json.loads(out.getvalue())

    def test_pane_answer_judge_mode_reads_the_policy_for_the_serial_given(self):
        code, info = self.pane('judge-mode', '--serial', 'emulator-5554')
        self.assertEqual((code, info['text'], info['device_class']), (0, 'first', 'emulator'))
        code, info = self.pane('judge-mode')
        self.assertEqual((info['text'], info['device_class']), ('after:90', 'phone'))
        code, info = self.pane('judge-mode', '--serial', 'R58M12ABCDE', TOS_SERIAL='emulator-5554')
        self.assertEqual((info['text'], info['device_class']), ('after:90', 'phone'))
        code, info = self.pane('judge-mode', '--serial', 'emulator-5554', ASK_USER_JUDGE='off')
        self.assertEqual((info['text'], info['source']), ('off', 'environment'))

    def test_the_judge_result_carries_the_mode_and_the_class_of_the_serial_that_was_given(self):
        key = self.ask(0, 0)
        runner = FakeJudge(default=reply('fire', confidence=0.95))
        with patch.object(judge, 'default_cache', lambda review: self.tmp / 'cache'):
            with env():                                      # nothing in the environment: the tool names the device
                result, _ = silent(pane_answer.judge, key, self.review, runner=runner, serial='emulator-5554')
                self.assertEqual((result['policy']['device_class'], result['policy']['counts']), ('emulator', True))
                self.assertEqual((result['mode']['text'], result['mode']['device_class']), ('first', 'emulator'))
            key2 = self.ask(1, 0)
            with env(TOS_SERIAL='emulator-5554'):            # the environment says emulator, the tool names a phone: a phone
                result, _ = silent(pane_answer.judge, key2, self.review, runner=runner, serial='R58M12ABCDE')
                self.assertEqual((result['policy']['device_class'], result['policy']['counts']), ('phone', False))   # grey tile: the reader sees no colour
                self.assertEqual(result['mode']['text'], 'after:90')

    def run_cli(self, *args, runner=None, **environment):
        out, err = io.StringIO(), io.StringIO()
        with env(**environment), contextlib.redirect_stderr(err), patch.object(judge, 'default_cache', lambda review: self.tmp / 'cache'):
            code = ask_user.main([str(self.run), '0,0', '--wait', '--timeout', '1', '--poll', '0.2', '--review', str(self.review), *args], out=out, judge_runner=runner)
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_the_command_line_takes_the_mode_from_the_policy_and_says_which_and_why(self):
        runner = FakeJudge(default=reply('fire', confidence=0.95))
        code, result, err = self.run_cli(runner=runner, TOS_SERIAL='emulator-5554')          # no ASK_USER_JUDGE: the policy of the emulator says first
        self.assertEqual((code, result['status']), (3, 'provisional'), err)
        self.assertIn('Judge mode: first (emulator class; judge-policy.json', err)
        self.assertIn('Judge mode: first', result['judge_mode'])
        self.assertEqual(len(runner.calls), 1)
        code, result, err = self.run_cli('--serial', 'R58M12ABCDE', runner=runner, TOS_SERIAL='emulator-5554')   # another device: a phone: after:90, the form first
        self.assertEqual((code, result['status']), (2, 'timeout'))
        self.assertIn('Judge mode: after:90 (phone class; judge-policy.json', err)
        self.assertNotIn('then the judge model answers', err)                                 # work order 79 round 2 (L4): 90 s do not fit in the 1 s timeout: the judge is not asked
        self.assertIn('Waiting for the user to answer', err)
        self.assertEqual(len(runner.calls), 1)                                                # no new model call
        code, result, err = self.run_cli(runner=runner)                                       # no serial: a phone
        self.assertIn('Judge mode: after:90 (phone class', err)
        code, result, err = self.run_cli(runner=runner, TOS_SERIAL='emulator-5554', ASK_USER_JUDGE='off')
        self.assertEqual((code, result['status']), (2, 'timeout'))
        self.assertIn('overrides the policy of the emulator class (first)', err)
        code, result, err = self.run_cli('--judge', 'off', runner=runner, TOS_SERIAL='emulator-5554')
        self.assertIn('the --judge option overrides', err)
        self.assertEqual(code, 2)
        self.assertEqual(len(runner.calls), 1)                                                # off: no new call

    def test_a_question_that_is_never_judged_says_so_in_the_line(self):
        runner = FakeJudge()
        out, err = io.StringIO(), io.StringIO()
        with env(TOS_SERIAL='emulator-5554'), contextlib.redirect_stderr(err):
            code = ask_user.main([str(self.run), '0,0', '--question', 'Which colour?', '--wait', '--timeout', '1', '--poll', '0.2', '--review', str(self.review)], out=out, judge_runner=runner)
        self.assertEqual((code, runner.calls), (2, []))
        self.assertIn('this question is never judged', err.getvalue())

    def test_the_serial_that_counts_is_the_one_given_to_judge_all(self):
        runner = FakeJudge(default=reply('fire', confidence=0.95))
        key = self.ask(0, 0)
        with patch.object(judge, 'default_cache', lambda review: self.tmp / 'cache'):
            with env():
                answers, _ = silent(ask_user.judge_all, self.review, [key], runner=runner, serial='emulator-5554')
                self.assertEqual(len(answers), 1)                    # the tool names the emulator: the answer counts
            key2 = self.ask(1, 0)
            with env(TOS_SERIAL='R58M12ABCDE'):                      # the process is set to a phone, the tool names another device: a phone
                answers, err = silent(ask_user.judge_all, self.review, [key2], runner=runner, serial='emulator-5554')
                self.assertIsNone(answers)
                self.assertIn('does not count on this device (phone', err)

    def test_the_tools_do_not_touch_a_device(self):
        text = (Path(__file__).resolve().parent / 'judge_policy.py').read_text(encoding='utf-8')
        for word in ('adb', 'subprocess', 'maatouch'):
            self.assertNotIn(word, text)


# ------------------------------------------------------------------------------------------------ point 2: the one gate
class OneGate(Store):
    """Every check "is there an answer for this state" reads through KnownStates / board_answers (the policy gate): a provisional answer counts on the
    emulator and the fake phone at or above the threshold of its model, never on a real phone."""

    CHECKS = [   # (name, state, base, handling, call)
        ('position_answered', ['position'], 'wood', ORDINARY, lambda review, serial: special_cells.position_answered(review, serial)),
        ('iced_answered', ['iced'], 'light', 'must clear', lambda review, serial: special_cells.iced_answered(review, serial)),
        ('frozen_answered', ['frozen'], 'fire', MOVABLE, lambda review, serial: special_cells.frozen_answered(review, serial)),
        ('blessed_answered', ['blessed'], 'heart', ORDINARY, lambda review, serial: special_cells.blessed_answered(review, serial)),
    ]

    def test_every_kind_check_opens_on_a_counting_provisional_answer_on_the_emulator_and_not_on_a_phone(self):
        for n, (name, states, base, handling, call) in enumerate(self.CHECKS):
            key = self.judged(n, 0, base, states, handling, confidence=0.9)
            for serial, environment, expect in (('emulator-5554', {}, True), (None, {'TOS_SERIAL': 'emulator-5554'}, True), (None, {'TOS_FAKE_SESSION': 'x'}, True),
                                                ('R58M12ABCDE', {'TOS_SERIAL': 'emulator-5554'}, False), (None, {}, False), (None, {'TOS_SERIAL': 'R58M12ABCDE'}, False)):
                with self.subTest(check=name, serial=serial, environment=environment):
                    with env(**environment):
                        ok, reason = silent(call, self.review, serial)[0]
                    self.assertEqual(ok, expect, (ok, reason))
            self.assertTrue(judge_store.uses(self.review, key))               # the use is logged

    def test_the_other_kind_answers_of_the_pre_touch_open_the_same_way(self):
        """sticky and shot (a touch stops the move), thorn (marks) and frozen / blessed through _kind_answer."""
        wanted = [('sticky', 'water', 'do not touch', 'do not touch'), ('shot', 'fire', 'do not touch', 'do not touch'), ('thorn', 'dark', 'do not touch', None),
                  ('frozen', 'fire', MOVABLE, MOVABLE), ('blessed', 'heart', ORDINARY, ORDINARY)]
        for n, (state, base, handling, expect) in enumerate(wanted):
            self.judged(n, 1, base, [state], handling, confidence=0.9)
        for state, base, handling, expect in wanted:
            with self.subTest(state=state):
                with env(TOS_SERIAL='emulator-5554'):
                    pre = special_cells.PreTouch(None, review=self.review)
                    got, _ = silent(pre._kind_answer, state, [(0, 0)], expect)
                self.assertEqual(got, handling)
                with env(TOS_SERIAL='R58M12ABCDE'):
                    pre = special_cells.PreTouch(None, review=self.review)
                    with self.assertRaises(special_cells.Refused):
                        silent(pre._kind_answer, state, [(0, 0)], expect)

    def test_a_low_confidence_another_model_unknown_and_a_wrong_answer_never_count(self):
        self.judged(0, 0, 'wood', ['position'], ORDINARY, confidence=0.80)
        with env(TOS_SERIAL='emulator-5554'):
            self.assertFalse(silent(special_cells.position_answered, self.review)[0][0])          # below 0.85
        self.judged(1, 0, 'wood', ['position'], ORDINARY, confidence=0.99, model='another/model')
        with env(TOS_SERIAL='emulator-5554'):
            self.assertFalse(silent(special_cells.position_answered, self.review)[0][0])
        key = self.judged(2, 0, 'wood', ['position'], ORDINARY, confidence=0.99)
        with env(TOS_SERIAL='emulator-5554'):
            self.assertTrue(silent(special_cells.position_answered, self.review)[0][0])
        judge_store.set_status(self.review, key, 'wrong')
        with env(TOS_SERIAL='emulator-5554'):
            self.assertFalse(silent(special_cells.position_answered, self.review)[0][0])

    def test_a_user_answer_for_the_state_wins_over_a_provisional_one_with_another_handling(self):
        self.user(0, 0, 'wood', 'position', 'do not touch')
        self.judged(1, 0, 'heart', ['position'], ORDINARY, confidence=0.97)
        with env(TOS_SERIAL='emulator-5554'):
            ok, reason = silent(special_cells.position_answered, self.review)[0]
        self.assertFalse(ok)
        self.assertIn('do not touch', reason)                       # the user's handling decides, the judge answer was dropped

    def test_the_user_answer_alone_opens_it_as_before_on_every_class(self):
        self.user(0, 0, 'wood', 'position', ORDINARY)
        for environment in ({}, EMULATOR, FAKE, PHONE):
            with env(**environment):
                self.assertEqual(silent(special_cells.position_answered, self.review)[0], (True, ''), environment)

    def test_the_turn_reads_the_gate_for_the_class_of_the_device_and_the_gap_of_the_tour_is_closed(self):
        """EMU-TOUR3: the counting provisional answer for position (0.85, wood) did not open `position_answer_missing`."""
        sys.path.insert(0, str(SCRIPTS))
        import board_answers
        import turn
        self.judged(0, 0, 'wood', ['position'], ORDINARY, confidence=0.85)
        self.judged(1, 0, 'light', ['position'], ORDINARY, confidence=0.85)
        with patch.object(board_answers, 'review_dir', lambda review=None: self.review):
            with env(TOS_SERIAL='emulator-5554'):
                silent(turn.require_answered, 'position', {(0, 4), (5, 4)})                       # does not stop
            with env(TOS_SERIAL='R58M12ABCDE'):
                with self.assertRaisesRegex(turn.Stop, 'position_answer_missing'):
                    silent(turn.require_answered, 'position', {(0, 4), (5, 4)})
            with env():
                with self.assertRaisesRegex(turn.Stop, 'position_answer_missing'):
                    silent(turn.require_answered, 'position', {(0, 4), (5, 4)})

    def test_the_gate_list_is_complete(self):
        """Every reader of an answer in the pre-touch path goes through KnownStates or board_answers.recent; none builds KnownStates with provisional=None."""
        for path in sorted(SCRIPTS.glob('*.py')) + sorted(Path(__file__).resolve().parent.glob('*.py')):
            if path.name.startswith('test_') or path.name in ('known_states.py',):
                continue
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('provisional=None', text.replace("provisional=None, provisional_out=None", ''), path.name)


# ------------------------------------------------------------------------------------------------ point 3: review 76 round 2, M1 and M2
class SecondCapture(Store):
    def second_frame(self):
        """Another capture of the same board: a small change in one other cell (another frame hash, so another item), the cell 0,0 has the same pixels."""
        run = self.tmp / 'run2'
        run.mkdir()
        board = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        tile = list(cells(board))[29]
        tile[40:100, 40:100] = np.clip(tile[40:100, 40:100].astype(int) + 10, 0, 255).astype(np.uint8)   # a small change: still the same board (work order 79 round 4)
        cv2.imwrite(str(run / 'ref.png'), board)
        return run


class WrongIsFinalForThePixels(SecondCapture):
    def test_a_rejected_answer_does_not_come_back_for_the_same_rune_in_a_new_item(self):
        runner = FakeJudge(default=reply('fire', confidence=0.97))
        cache = self.tmp / 'cache'
        key, result, record = self.provisional(runner)
        self.assertEqual(len(runner.calls), 1)
        pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[key]['time'])
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        self.assertNotEqual(keys[0], key)
        with patch.object(judge, 'default_cache', lambda review: cache):
            result = judge.provisional_answer(self.review, keys[0], MODEL, cache=cache, runner=runner, sheet_file=self.sheet)
        self.assertEqual(result['status'], 'rejected', result)
        self.assertIn('wrong for the same rune', result['reason'])
        self.assertEqual(len(runner.calls), 1)                                      # the cache gave the answer; nothing was stored
        self.assertNotIn(keys[0], judge_store.load(self.review))
        self.assertEqual(judge_store.usable(self.review, judge_policy.load(), 'emulator'), [])
        with self.assertRaises(judge_store.StoreError):
            judge_store.put(self.review, judge_store.make_record(keys[0], MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.97, reason='x')))

    def test_another_answer_for_the_same_pixels_is_not_blocked(self):
        key, _, _ = self.provisional(FakeJudge(default=reply('fire', confidence=0.97)))
        pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[key]['time'])
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        other = FakeJudge(default=reply('water', confidence=0.97))
        result = judge.provisional_answer(self.review, keys[0], MODEL, cache=self.tmp / 'cache2', runner=other, sheet_file=self.sheet)
        self.assertEqual((result['status'], result['answer']['base']), ('provisional', 'water'))

    def test_a_user_answer_for_the_same_rune_covers_it_and_the_judge_is_not_asked(self):
        self.user(0, 0, 'fire', 'normal')
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        runner = FakeJudge(default=reply('fire', confidence=0.97))
        result = judge.provisional_answer(self.review, keys[0], MODEL, cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet)
        self.assertEqual(result['status'], 'rejected')
        self.assertIn('answered the same rune on another capture of this board', result['reason'])
        self.assertEqual(runner.calls, [])                                           # no model call at all

    def test_a_different_rune_is_not_blocked(self):
        self.user(0, 0, 'fire', 'normal')
        runner = FakeJudge(default=reply('wood', confidence=0.97))
        key = self.ask(1, 0)
        result = judge.provisional_answer(self.review, key, MODEL, cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet)
        self.assertEqual(result['status'], 'provisional')


class ProvisionalNeverTakesAUserRuleAway(SecondCapture):
    def test_another_type_with_another_handling_for_the_same_state_is_dropped_with_a_line(self):
        self.user(0, 0, 'fire', 'sticky', 'do not touch')
        self.judged(1, 0, 'water', ['sticky'], ORDINARY, confidence=0.97)
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review)
            self.assertEqual(rules.kind_handling('sticky'), ('do not touch', ''))
            self.assertEqual(silent(special_cells.frozen_answered, self.review)[0][0], False)
        self.assertIn('dropped', err)
        self.assertTrue(any('dropped' in n for n in rules.provisional_notes))
        self.assertEqual(judge_store.uses(self.review), [])                              # not used, not logged

    def test_the_same_holds_for_unknown_and_for_frozen_through_the_pre_touch(self):
        self.user(0, 0, 'fire', 'frozen', MOVABLE)
        self.judged(1, 0, 'water', ['frozen'], 'unknown', confidence=0.97)
        with env(**EMULATOR):
            self.assertEqual(silent(special_cells.frozen_answered, self.review)[0], (True, ''))

    def test_a_provisional_answer_agreeing_with_the_user_is_kept_and_a_normal_rune_is_not_a_kind(self):
        self.user(0, 0, 'fire', 'sticky', 'do not touch')
        self.judged(1, 0, 'water', ['sticky'], 'do not touch', confidence=0.97)
        self.user(2, 0, 'fire', 'normal', 'unknown')
        self.judged(3, 0, 'water', ['normal'], ORDINARY, confidence=0.97)
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review)
        self.assertEqual(rules.kind_handling('sticky'), ('do not touch', ''))
        self.assertEqual(rules.lookup('water', 'normal').token, 'w')                      # the plain judge answer still counts for its own type
        self.assertNotIn('dropped', err)

    def test_two_provisional_answers_with_another_handling_for_one_state_keep_the_older(self):
        self.judged(0, 0, 'fire', ['sticky'], 'do not touch', confidence=0.97)
        self.judged(1, 0, 'water', ['sticky'], ORDINARY, confidence=0.97)
        with env(**EMULATOR):
            rules, err = silent(ks.KnownStates, self.review)
        self.assertEqual(rules.kind_handling('sticky'), ('do not touch', ''))
        self.assertIn('dropped', err)

    def test_board_answers_keep_the_users_answer_for_a_cell_over_a_provisional_one_of_an_older_capture(self):
        sys.path.insert(0, str(SCRIPTS))
        import board_answers
        self.judged(0, 0, 'fire', ['normal'], confidence=0.97)
        run2 = self.second_frame()                                                     # a newer capture of the unchanged cell: another item
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        with patch.object(judge_store, 'reconcile', lambda *a, **k: None):         # round 2: reconcile would settle the older record at once; here the READER must refuse it by itself
            q.human_label(self.review, keys[0], dict(base='water', state=['normal'], handling=ORDINARY))
        board = [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]
        similar = lambda live, saved, bottom=False: True
        for environment in (PHONE, EMULATOR):
            with env(**environment):
                found, err = silent(board_answers.recent, self.review, board=board, similar=similar)
            self.assertEqual([(a['colour'], a.get('provisional')) for a in found], [('Water', None)], environment)
        self.assertIn('dropped', err)                                                  # the emulator says so once
        with env(**PHONE):
            self.assertNotIn('dropped', silent(board_answers.recent, self.review, board=board, similar=similar)[1])


if __name__ == '__main__':
    unittest.main()
