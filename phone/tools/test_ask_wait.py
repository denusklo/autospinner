"""ask_user.py --wait and the wait subcommand, with a temporary review folder (no phone, no browser)."""
import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import review_queue as q


def make_run(root):
    run = root / 'run'
    run.mkdir()
    img = np.zeros((2340, 1080, 3), np.uint8)
    img[:, 180:360] = (90, 60, 30)
    assert cv2.imwrite(str(run / 'ref.png'), img)
    return run


class FakeClock:
    """Virtual time: sleeping advances the clock, so a wait with --timeout 30 costs no real seconds."""
    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds):
        self.now += seconds

    def monotonic(self):
        return self.now


def cli(argv, real=False):
    """Run ask_user.main in-process. The poll/timeout clock is virtual unless real=True
    (needed only when another thread answers while the wait is running)."""
    out, err = io.StringIO(), io.StringIO()
    clock = FakeClock()
    real_wait = ask_user.wait_for_answers

    def virtual_wait(review, keys, timeout=ask_user.DEFAULT_TIMEOUT, poll=ask_user.DEFAULT_POLL, **_):
        return real_wait(review, keys, timeout, poll, sleep=clock.sleep, clock=clock.monotonic)
    with contextlib.redirect_stderr(err), patch.object(ask_user, 'wait_for_answers', real_wait if real else virtual_wait):
        code = ask_user.main(argv, out=out)
    return code, out.getvalue(), err.getvalue()


FIELDS = dict(base='fire', state='normal', handling='unknown', remarks='first answer')


def label(review, key, form):
    """human_label that survives the short label-sheet lock another writer (the waiting CLI registering items) may hold."""
    for _ in range(200):
        try:
            return q.human_label(review, key, form)
        except FileExistsError:
            time.sleep(0.02)
    return q.human_label(review, key, form)


class Base(unittest.TestCase):
    def setUp(self):
        # Work order 79: the judge mode comes from the policy (a phone waits 90 s and then asks the judge model). A test never calls a model: the judge is off.
        patcher = patch.dict(os.environ, {'ASK_USER_JUDGE': 'off'})
        patcher.start()
        self.addCleanup(patcher.stop)
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        self.run = make_run(self.tmp)
        self.review = self.tmp / 'review'
        self.md, self.keys = ask_user.ask(self.run, ['0,0', '1,0'], review=self.review)

    def answer(self, key, **extra):
        return label(self.review, key, dict(FIELDS, **extra))

    def answer_all(self):
        self.answer(self.keys[0])
        self.answer(self.keys[1], base='water', state=['enhanced', 'shocked'], handling='must clear', remarks='second')

    def wait_args(self, *extra, timeout='5', poll='0.2'):
        return ['wait', self.md.name, '--review', str(self.review), '--timeout', timeout, '--poll', poll, *extra]


class Answers(Base):
    def test_answered_question_returns_label_states_handling_remarks(self):
        self.answer_all()
        code, out, err = cli(self.wait_args())
        self.assertEqual(code, 0, err)
        res = json.loads(out)
        self.assertEqual(res['status'], 'answered')
        self.assertEqual(res['question'], self.md.name)
        a, b = res['answers']
        self.assertEqual([a['id'], b['id']], self.keys)
        self.assertEqual((a['col'], a['row']), (0, 0))
        self.assertEqual((a['label'], a['base'], a['states'], a['handling'], a['remarks']),
                         ('fire:normal', 'fire', ['normal'], 'unknown', 'first answer'))
        self.assertEqual((b['label'], b['states'], b['handling'], b['remarks']),
                         ('water:enhanced;shocked', ['enhanced', 'shocked'], 'must clear', 'second'))
        self.assertEqual(a['who'], 'user')
        self.assertTrue(a['time'])

    def test_it_waits_until_every_item_is_answered(self):
        self.answer(self.keys[0])  # only the first one so far

        def later():
            time.sleep(0.3)
            self.answer(self.keys[1], base='dark')
        t = threading.Thread(target=later, daemon=True)
        t.start()
        start = time.monotonic()
        code, out, err = cli(self.wait_args(timeout='120'), real=True)
        t.join()
        self.assertEqual(code, 0, err)
        self.assertGreaterEqual(time.monotonic() - start, 0.25, 'it did not return before the last answer')
        self.assertEqual([x['base'] for x in json.loads(out)['answers']], ['fire', 'dark'])

    def test_timeout_exits_2_with_the_pending_items(self):
        self.answer(self.keys[0])
        code, out, err = cli(self.wait_args(timeout='0.6'))
        self.assertEqual(code, 2)
        res = json.loads(out)
        self.assertEqual(res['status'], 'timeout')
        self.assertEqual(res['answered'], [self.keys[0]])
        self.assertEqual(res['pending'], [self.keys[1]])
        self.assertIn('Report this and stop', err)

    def test_the_fake_clock_timeout_and_poll(self):
        now = [0.0]
        sleeps = []

        def sleep(s):
            sleeps.append(s)
            now[0] += s
        status, answers, pending = ask_user.wait_for_answers(self.review, self.keys, timeout=5, poll=2,
                                                             sleep=sleep, clock=lambda: now[0])
        self.assertEqual((status, answers, pending), ('timeout', [], self.keys))
        self.assertEqual(sleeps, [2, 2, 1.0], 'polls every 2 s and never sleeps past the timeout')

    def test_an_automatic_label_is_never_an_answer(self):
        stamp = '2026-12-07T10:00:00+00:00'
        cases = [dict(label='fire:normal', who='auto', source='auto', time=stamp),
                 dict(label='fire:normal', who='', source='user', time=stamp),
                 dict(label='fire:normal', who='user', source='user', time=''),
                 dict(label='fire:normal', who='user', source='chat', time=stamp),
                 dict(label='', who='user', source='user', time=stamp),
                 dict(label='fire:normal', who='model', source='user', time=stamp)]
        for case in cases:
            q.change(self.review, lambda rows, c=case: rows[self.keys[0]].update(c))
            self.answer(self.keys[1])
            code, out, _ = cli(self.wait_args(timeout='0.4'))
            self.assertEqual(code, 2, case)
            self.assertEqual(json.loads(out)['pending'], [self.keys[0]], case)

    def test_a_stale_answer_to_a_changed_prompt_is_not_an_answer(self):
        md, [key] = ask_user.ask(self.run, ['2,0'], review=self.review, question='Leave it open?')
        form = dict(answer='Yes', question_version=q.prompt_version('Leave it open?'), remarks='r')
        q.human_label(self.review, key, form)
        code, out, _ = cli(['wait', md.name, '--review', str(self.review), '--timeout', '3', '--poll', '0.2'])
        self.assertEqual(code, 0)
        res = json.loads(out)['answers'][0]
        self.assertEqual((res['answer'], res['question'], res['remarks'], res['label']), ('Yes', 'Leave it open?', 'r', ''))
        q.change(self.review, lambda rows: rows[key].update(evidence=q.prompt_version('Another question?')))
        code, out, _ = cli(['wait', md.name, '--review', str(self.review), '--timeout', '0.4', '--poll', '0.2'])
        self.assertEqual(code, 2, 'the answer belongs to another prompt')

    def test_waiting_never_writes_the_label_sheet(self):
        self.answer_all()
        before = (self.review / 'labels.csv').read_bytes()
        cli(self.wait_args())
        self.assertEqual((self.review / 'labels.csv').read_bytes(), before)
        self.assertFalse((self.review / 'labels.lock').exists())


class AskAndWait(Base):
    def test_ask_with_wait_prints_json_only_on_stdout(self):
        run = self.tmp / 'run2'
        run.mkdir()
        img = np.zeros((2340, 1080, 3), np.uint8)
        img[:, 540:720] = (30, 60, 90)
        cv2.imwrite(str(run / 'ref.png'), img)

        def answer_when_queued():
            end = time.time() + 20
            while time.time() < end:
                try:
                    keys = [k for k in q.sheet(self.review) if k not in self.keys]
                except (OSError, ValueError):
                    keys = []
                if len(keys) == 2:
                    time.sleep(0.2)
                    for k in keys:
                        label(self.review, k, dict(FIELDS, base='light', remarks='waited'))
                    return
                time.sleep(0.05)
        t = threading.Thread(target=answer_when_queued, daemon=True)
        t.start()
        code, out, err = cli([str(run), '3,0', '4,0', '--wait', '--review', str(self.review), '--timeout', '30',
                              '--poll', '0.2'], real=True)
        t.join()
        self.assertEqual(code, 0, err)
        res = json.loads(out)  # stdout is exactly one JSON document
        self.assertEqual([a['remarks'] for a in res['answers']], ['waited', 'waited'])
        self.assertIn('question-', err)
        self.assertIn('Waiting for the user', err)

    def test_ask_with_wait_times_out_with_exit_2(self):
        code, out, err = cli([str(self.run), '2,1', '--wait', '--review', str(self.review), '--timeout', '0.5',
                              '--poll', '0.2'])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)['status'], 'timeout')

    def test_without_wait_nothing_changes(self):
        code, out, err = cli([str(self.run), '4,1', '--review', str(self.review)])
        self.assertEqual(code, 0)
        self.assertTrue(out.strip().endswith('.md'))
        self.assertTrue(Path(out.strip()).is_file())
        self.assertEqual(err, '')
        # an existing question is not asked again; --timeout alone is a usage error
        code, out, err = cli([str(self.run), '4,1', '--timeout', '5', '--review', str(self.review)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['status'], 'error')


class Errors(Base):
    def error_of(self, argv):
        code, out, err = cli(argv)
        self.assertEqual(code, 1, (argv, out, err))
        res = json.loads(out)
        self.assertEqual(res['status'], 'error')
        self.assertIn('Error:', err)
        return res['error']

    def test_bad_options_exit_1_before_waiting(self):
        for opt, value in (('--timeout', '0'), ('--timeout', '-1'), ('--timeout', 'nan'), ('--timeout', 'inf'),
                           ('--timeout', '86401'), ('--timeout', 'abc'), ('--poll', '0.1'), ('--poll', '61'),
                           ('--poll', 'nan'), ('--poll', 'inf'), ('--poll', '-2')):
            self.error_of(self.wait_args(opt, value))
        self.error_of(['wait', self.md.name, '--review', str(self.review), '--bogus'])
        self.error_of(['wait', '--review', str(self.review)])
        for opt, value in (('--timeout', '0'), ('--poll', 'nan'), ('--poll', '0.01')):
            self.error_of([str(self.run), '2,2', '--wait', opt, value, '--review', str(self.review)])
        self.assertEqual(len(q.sheet(self.review)), 2, 'a refused option creates no question')

    def test_unknown_or_foreign_question(self):
        self.error_of(['wait', 'question-' + '0' * 24, '--review', str(self.review)])
        self.error_of(['wait', 'nonsense', '--review', str(self.review)])
        outside = self.tmp / ('question-' + '0' * 24 + '.md')
        outside.write_text(self.md.read_text(encoding='utf-8'), encoding='utf-8')
        self.assertIn('not in this review folder', self.error_of(['wait', str(outside), '--review', str(self.review)]))

    def test_the_question_can_be_named_four_ways(self):
        self.answer_all()
        stem = self.md.stem
        for ref in (str(self.md), self.md.name, stem, stem.split('-', 1)[1]):
            code, out, err = cli(['wait', ref, '--review', str(self.review), '--timeout', '3', '--poll', '0.2'])
            self.assertEqual(code, 0, (ref, err))

    def test_damaged_question_summary(self):
        self.answer_all()
        self.md.write_text(self.md.read_text(encoding='utf-8').replace(self.keys[0], 'f' * 64), encoding='utf-8')
        self.assertIn('Damaged question summary', self.error_of(self.wait_args()))
        self.md.write_text('# nothing here\n', encoding='utf-8')
        self.assertIn('Damaged question summary', self.error_of(self.wait_args()))

    def test_label_sheet_problems_are_errors_not_timeouts(self):
        self.answer_all()
        good = (self.review / 'labels.csv').read_bytes()
        (self.review / 'labels.csv').write_text('id,bogus\nx,y\n', encoding='utf-8')
        self.assertIn('inconsistent', self.error_of(self.wait_args()))
        (self.review / 'labels.csv').write_bytes(good + good.split(b'\n', 1)[1])  # duplicate rows
        self.assertIn('inconsistent', self.error_of(self.wait_args()))
        (self.review / 'labels.csv').write_bytes(good)
        code, out, err = cli(self.wait_args())
        self.assertEqual(code, 0, err)

    def test_an_item_that_changed_or_vanished_is_an_error(self):
        self.answer_all()
        item = self.review / 'items' / self.keys[0] / 'item.json'
        raw = item.read_bytes()
        item.write_bytes(raw.replace(b'"col": 0', b'"col": 3'))
        self.assertIn('evidence changed', self.error_of(self.wait_args()))
        item.unlink()
        self.assertIn('missing', self.error_of(self.wait_args()))
        item.write_bytes(raw)
        q.change(self.review, lambda rows: rows.pop(self.keys[1]))
        self.assertIn('not in the review queue', self.error_of(self.wait_args()))

    def test_a_saved_state_that_is_invalid_is_a_conflict(self):
        self.answer_all()
        q.change(self.review, lambda rows: rows[self.keys[0]].update(state='normal;normal'))
        self.assertIn('not usable', self.error_of(self.wait_args()))

    def test_an_unrepaired_question_summary_is_a_conflict(self):
        # a legacy ask-user item whose summary lost its prompt: the review page refuses it too
        md, [key] = ask_user.ask(self.run, ['5,4'], review=self.review)
        self.answer(key)
        md.write_text(md.read_text(encoding='utf-8').replace(key, key[::-1]), encoding='utf-8')
        code, out, err = cli(['wait', md.name, '--review', str(self.review), '--timeout', '1', '--poll', '0.2'])
        self.assertEqual(code, 1)


class Transient(Base):
    def test_a_transient_file_error_is_retried(self):
        self.answer_all()
        real = ask_user.sheet
        calls = []

        def flaky(review):
            calls.append(1)
            if len(calls) <= 2:
                raise PermissionError('being replaced')
            return real(review)
        with patch.object(ask_user, 'sheet', flaky):
            code, out, err = cli(self.wait_args(timeout='10'))
        self.assertEqual(code, 0, err)
        self.assertGreaterEqual(len(calls), 3)

    def test_a_persistent_file_error_is_an_error_not_a_timeout(self):
        # Medium (r1): the tool could not read the answer; that is not a user who did not answer.
        def broken(review):
            raise PermissionError('locked for good')
        with patch.object(ask_user, 'sheet', broken):
            code, out, err = cli(self.wait_args(timeout='0.5'))
        self.assertEqual(code, 1)
        res = json.loads(out)
        self.assertEqual(res['status'], 'error')
        self.assertIn('Cannot read the review data', res['error'])
        self.assertIn('PermissionError', res['error'])

    def test_an_early_error_is_forgotten_after_a_successful_read(self):
        real = ask_user.sheet
        calls = []

        def once(review):
            calls.append(1)
            if len(calls) == 1:
                raise PermissionError('once')
            return real(review)
        with patch.object(ask_user, 'sheet', once):
            code, out, err = cli(self.wait_args(timeout='0.8'))
        self.assertEqual(code, 2, 'an unanswered item, not an error')
        res = json.loads(out)
        self.assertEqual(res['status'], 'timeout')
        self.assertEqual(res['pending'], self.keys, 'item IDs only')
        self.assertTrue(all(len(x) == 64 and x == x.lower() for x in res['pending']))


class Consistency(Base):
    def conflict(self, expect):
        code, out, err = cli(self.wait_args(timeout='2'))
        self.assertEqual(code, 1, (out, err))
        res = json.loads(out)
        self.assertEqual(res['status'], 'error')
        self.assertIn(expect, res['error'])
        return res

    def update(self, key, **fields):
        q.change(self.review, lambda rows: rows[key].update(fields))

    def test_an_empty_or_foreign_evidence_citation_is_refused(self):
        # High (r1)
        self.answer_all()
        self.update(self.keys[0], evidence='')
        self.conflict('Cite the saved image')
        other = self.tmp / 'other.png'
        cv2.imwrite(str(other), np.zeros((20, 20, 3), np.uint8))
        self.update(self.keys[0], evidence=str(other))
        self.conflict('Cite the saved image')

    def test_a_missing_or_changed_review_crop_is_refused(self):
        self.answer_all()
        crop = self.review / 'items' / self.keys[0] / 'crop.png'
        raw = crop.read_bytes()
        crop.unlink()
        self.conflict('not usable')
        cv2.imwrite(str(crop), np.full((180, 180, 3), 7, np.uint8))
        self.conflict('pixels changed')
        crop.write_bytes(raw)
        code, out, err = cli(self.wait_args())
        self.assertEqual(code, 0, err)

    def test_inconsistent_recognition_fields_are_refused(self):
        # the reviewer's row: label water:enhanced, base fire, no states, invalid handling
        self.answer_all()
        self.update(self.keys[0], label='water:enhanced', base='fire', state='', handling='whatever')
        self.conflict('inconsistent')
        for fields in (dict(base='nonsense', label='nonsense:normal'),
                       dict(handling='not a rule'),
                       dict(label='fire:shocked'),
                       dict(who='auto'),
                       dict(time='2026-12-07T10:00:00'),  # no UTC offset
                       dict(state='')):
            self.answer(self.keys[0])
            self.update(self.keys[0], **fields)
            code, out, err = cli(self.wait_args(timeout='1'))
            self.assertIn(code, (1, 2), fields)  # 2 only where the row is simply not an answer (who='auto')
            if fields.get('who') != 'auto':
                self.assertEqual(code, 1, fields)
                self.assertEqual(json.loads(out)['status'], 'error')

    def test_a_decision_answer_must_be_consistent(self):
        md, [key] = ask_user.ask(self.run, ['2,0'], review=self.review, question='Leave it open?')
        form = dict(answer='Yes', question_version=q.prompt_version('Leave it open?'))
        q.human_label(self.review, key, form)
        self.update(key, label='fire:normal')
        code, out, _ = cli(['wait', md.name, '--review', str(self.review), '--timeout', '1', '--poll', '0.2'])
        self.assertEqual(code, 1)
        self.update(key, label='', answer='x' * 3001)
        code, out, _ = cli(['wait', md.name, '--review', str(self.review), '--timeout', '1', '--poll', '0.2'])
        self.assertEqual(code, 1)

    def test_a_superseded_answer_is_never_returned(self):
        # High (r1): ordinary and batch IDs for one cell; the later page answer changes the handling.
        md2, [batch] = ask_user.ask(self.run, ['0,0'], review=self.review, deferred=True)
        self.assertNotEqual(batch, self.keys[0])
        self.answer(self.keys[0], handling='must clear')
        self.answer(self.keys[1])
        time.sleep(0.01)
        q.human_label(self.review, batch, dict(FIELDS, handling='do not touch', remarks='changed my mind'))
        code, out, err = cli(self.wait_args(timeout='2'))
        self.assertEqual(code, 1, 'the old answer must not be returned')
        self.assertIn('supersedes', json.loads(out)['error'])
        # the question that holds the later answer returns it
        code, out, err = cli(['wait', md2.name, '--review', str(self.review), '--timeout', '3', '--poll', '0.2'])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)['answers'][0]['handling'], 'do not touch')

    def test_conflicting_answers_at_the_same_time_are_an_error(self):
        md2, [batch] = ask_user.ask(self.run, ['0,0'], review=self.review, deferred=True)
        self.answer(self.keys[0], handling='must clear')
        self.answer(self.keys[1])
        q.human_label(self.review, batch, dict(FIELDS, handling='do not touch'))
        stamp = '2026-12-07T10:00:00+00:00'
        for key in (self.keys[0], batch):
            self.update(key, time=stamp)
        for argv in (self.wait_args(timeout='2'),
                     ['wait', md2.name, '--review', str(self.review), '--timeout', '2', '--poll', '0.2']):
            code, out, err = cli(argv)
            self.assertEqual(code, 1, 'neither answer wins at the same time')
            self.assertIn('same time', json.loads(out)['error'])

    def test_a_question_that_changes_while_waiting_is_a_conflict(self):
        # High (r1): a legacy decision prompt is replaced between two polls.
        card = self.tmp / 'card'
        card.mkdir()
        cv2.imwrite(str(card / 'grid.png'), np.zeros((2340, 1080, 3), np.uint8))
        md, [key] = ask_user.ask(card, ['2,6'], card=True, review=self.review)
        first, second = 'Leave both missions open?', 'Dismantle the extra copy?'

        def set_prompt(text):
            md.write_text(md.read_text(encoding='utf-8').replace(q.CARD_PROMPT, text) if q.CARD_PROMPT in md.read_text(encoding='utf-8')
                          else md.read_text(encoding='utf-8').replace(first, text), encoding='utf-8')
        set_prompt(first)
        calls = []

        def sleep(seconds):
            calls.append(1)
            if len(calls) == 1:  # between the first and the second poll
                set_prompt(second)
                q.human_label(self.review, key, dict(answer='Yes', question_version=q.prompt_version(second)))
        now = [0.0]
        with self.assertRaises(ask_user.WaitError) as cm:
            ask_user.wait_for_answers(self.review, [key], timeout=5, poll=1,
                                      sleep=lambda s: (now.__setitem__(0, now[0] + s), sleep(s)),
                                      clock=lambda: now[0])
        self.assertIn('question changed', str(cm.exception))


class Encoding(Base):
    def test_json_is_ascii_whatever_the_code_page_of_the_pipe(self):
        # High (r1): a real subprocess with a pipe; Traditional Chinese remarks must survive.
        remarks = '\u8acb\u4e0d\u8981\u78b0 \u7e41\u9ad4\u4e2d\u6587 \u2014 caf\u00e9'
        self.answer(self.keys[0], remarks=remarks)
        self.answer(self.keys[1])
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONUTF8', 'PYTHONIOENCODING')}
        env['PYTHONUTF8'] = '0'
        proc = subprocess.run([sys.executable, '-B', str(Path(ask_user.__file__)), 'wait', self.md.name,
                               '--review', str(self.review), '--timeout', '10', '--poll', '0.2'],
                              capture_output=True, env=env, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode('ascii', 'replace'))
        text = proc.stdout.decode('ascii')  # strict: the whole document is ASCII
        self.assertEqual(json.loads(text)['answers'][0]['remarks'], remarks)
        saved = q.sheet(self.review)[self.keys[0]]['remarks']
        self.assertEqual(saved, remarks)
        # the timeout and the error documents are ASCII too
        proc = subprocess.run([sys.executable, '-B', str(Path(ask_user.__file__)), 'wait', 'question-' + '0' * 24,
                               '--review', str(self.review)], capture_output=True, env=env, timeout=120)
        self.assertEqual(proc.returncode, 1)
        proc.stdout.decode('ascii')

    def test_in_process_json_has_no_raw_non_ascii(self):
        self.answer(self.keys[0], remarks='\u7e41\u9ad4')
        self.answer(self.keys[1])
        code, out, err = cli(self.wait_args())
        self.assertEqual(code, 0)
        self.assertTrue(out.isascii())
        self.assertIn('\\u7e41', out)


if __name__ == '__main__':
    unittest.main(verbosity=1)
