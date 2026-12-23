"""Work order 117 (issue #25): a saved decision that the user did not give is withdrawn and never counts. Everything runs in a temporary copy; no device."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import judge_store
import labelled
import learn
import pane_answer
import review_queue as q
from test_learn import Base

QUESTION = 'I need to leave the editor. May I tap the button?'


class Withdraw(Base):
    def setUp(self):
        super().setUp()
        self.key = pane_answer.prepare(self.pre, question=QUESTION, review=self.review)['key']
        self.other, _ = self.ask(3, 'water', 'locked')                         # a real rune answer of the user in the same sheet
        pane_answer.save(dict(key=self.key, answer='Yes, tap it', remarks='entered by mistake'), self.review, self.data, run_learn=False)
        self.saved = q.sheet(self.review)

    def run_tool(self, key=None, when=None, reason='entered by the commander, not the user'):
        out = io.StringIO()
        code = pane_answer.main(['withdraw', '--key', key or self.key, '--time', when or self.saved[key or self.key]['time'], '--reason', reason,
                                 '--review', str(self.review), '--datasets', str(self.data)], out)
        return code, json.loads(out.getvalue())

    def counts(self):
        """Every reader that can count a decision as the user's."""
        row, meta = q.sheet(self.review)[self.key], q.item(self.review, self.key)
        shown = pane_answer.describe(self.review, self.key, '', self.pre)['existing_answer']
        return q.answered(row, q.QuestionIndex(self.review).prompt(self.key, meta)), judge_store.user_answered(row), shown is not None

    def test_the_row_counts_before_and_never_after(self):
        self.assertEqual(self.counts(), (True, True, True))
        code, result = self.run_tool()
        self.assertEqual((code, result['status'], result['who']), (0, 'withdrawn', 'withdrawn'))
        self.assertEqual(self.counts(), (False, False, False))
        self.assertNotIn(self.key, [k for k, _, _ in learn.user_answers(self.review)])

    def test_the_words_stay_the_other_rows_stay_and_the_old_sheet_is_kept(self):
        before = (self.review / 'labels.csv').read_bytes()
        self.run_tool()
        rows = q.sheet(self.review)
        old, new = self.saved[self.key], rows[self.key]
        self.assertEqual({k for k in old if old[k] != new[k]}, {'who', 'remarks'})
        self.assertTrue(new['remarks'].startswith('entered by mistake | WITHDRAWN 20'))
        self.assertIn('entered by the commander', new['remarks'])
        self.assertEqual({k: r for k, r in rows.items() if k != self.key}, {k: r for k, r in self.saved.items() if k != self.key})
        [backup] = self.review.glob('labels.csv.bak.*')
        self.assertEqual(backup.read_bytes(), before)
        self.assertFalse((self.review / 'labels.lock').exists())

    def refused(self, words, **kwargs):
        before = (self.review / 'labels.csv').read_bytes()
        code, result = self.run_tool(**kwargs)
        self.assertEqual((code, result['status']), (1, 'error'))
        self.assertIn(words, result['error'])
        self.assertEqual((self.review / 'labels.csv').read_bytes(), before)

    def test_wrong_calls_change_nothing(self):
        self.refused('another time', when='2026-12-15T04:06:48+00:00')       # a newer answer is never withdrawn by an old command
        self.refused('Only a free-text decision', key=self.other)             # a rune answer can be trained: learn-hold.json
        self.refused('Give a reason', reason='  ')
        self.assertEqual(list(self.review.glob('labels.csv.bak.*')), [])
        self.run_tool()
        self.refused('no user decision')                                      # twice

    def test_an_eval_run_cannot_withdraw_in_the_real_store(self):
        with patch.dict('os.environ', {q.SANDBOX_ENV: '1'}), patch.object(q, 'real_stores', return_value={self.review.resolve()}):
            self.refused('is not written')

    def test_a_withdrawn_row_does_not_stop_the_learning_of_the_others(self):
        self.run_tool()
        result = learn.learn(self.review, None, datasets=self.data)
        self.assertEqual((result['imported'], result['refused']), ([self.other], {}))
        self.assertEqual(len(labelled.catalogue(self.public)), 1)

    def test_a_real_answer_of_the_user_replaces_the_withdrawn_row(self):
        self.run_tool()
        with contextlib.redirect_stderr(io.StringIO()):
            pane_answer.save(dict(key=self.key, answer='No'), self.review, self.data, run_learn=False)
        self.assertEqual(self.counts(), (True, True, True))
        self.assertEqual(q.sheet(self.review)[self.key]['answer'], 'No')


if __name__ == '__main__':
    unittest.main()
