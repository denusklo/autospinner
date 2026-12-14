"""Work order 86 (D): a free-text state name must not become a training class (review 84, Medium).

The rule (review_queue.state_hold): a state that is in review_queue.STATES is known. A NEW state name (typed under `new`) is trainable only when it is a plain identifier
(letters, digits, underscore) AND its handling is one of the known handlings (not `unknown`). Every other new name is HELD: the answer is stored (the user's words stay in
the review sheet), but it is not trained, not shown as a state example, opens no rule of the gate, is not imported, and learn.py lists it with the reason.
Everything runs in a temporary datasets folder with a synthetic model (the harness of test_learn.py). No device.
"""
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import known_states as ks
import labelled
import learn
import pane_answer
import review_queue as q
import state_examples
from review_queue import ORDINARY, human_label, sheet
from test_learn import Base

FREE_TEXT = ['can you check yourself?', 'sticky.', 'same as sticky', 'sticky. when drag touched, it will stop. can suggest new name for this states']


class Rule(unittest.TestCase):
    def test_known_states_and_plain_identifiers_with_a_known_handling_pass(self):
        for state, handling in (('normal', ORDINARY), ('locked', 'unknown'), ('sticky;blessed', 'do not touch'), ('purify_mark', ORDINARY), ('Mark_2', 'must clear'),
                                ('x', 'clear only if useful'), ('fogged', 'unknown'), ('shield', ORDINARY), ('elf_mark', 'unknown'), ('', 'unknown')):
            self.assertIsNone(q.state_hold(state, handling), (state, handling))

    def test_a_new_name_that_is_no_identifier_is_held_with_the_words_of_the_form(self):
        for name in FREE_TEXT + ['a:b', 'a b', '妲己', 'a-b', 'sticky!', 'x y;z']:
            reason = q.state_hold(name, ORDINARY)
            self.assertTrue(reason and reason.startswith('held: needs a state name'), (name, reason))

    def test_a_malformed_state_list_is_not_held_it_is_refused_as_before(self):
        for name in ('x' * 90, ' lead', 'a;b;a', 'curse;;briar'):
            self.assertIsNone(q.state_hold(name, ORDINARY), name)
            with self.assertRaises(ValueError):
                q.state_names(name)

    def test_a_new_identifier_with_the_handling_unknown_is_held(self):
        reason = q.state_hold('purify_mark', 'unknown')
        self.assertEqual(reason, "held: the new state 'purify_mark' needs a known handling (not unknown)")
        self.assertEqual(q.state_hold('locked;purify_mark', 'unknown'), reason)             # one new name in a combination is enough
        self.assertIsNone(q.state_hold('locked;sticky', 'unknown'))                          # known states: unchanged
        self.assertNotIn('unknown', q.TRAINABLE_HANDLING)
        self.assertEqual(set(q.TRAINABLE_HANDLING) | {'unknown'}, set(q.HANDLING))


class Stored(Base):
    """The answer is stored, held, listed; nothing trains, shows or opens."""

    def free_text(self, n=2, name='can you check yourself?', handling=ORDINARY):
        info = dict(kind='cells', col=n % 6, row=n // 6, run='test', frame=self.frame, files={'pre': str(self.pre)}, flags=[])
        from feedback import record
        key = record(self.review, self.tiles[n], info)
        q.register(self.review, [key])
        return key, human_label(self.review, key, dict(base='light', state=['new'], new_state=name, handling=handling))

    def test_the_words_are_stored_and_nothing_is_trained(self):
        key, answer = self.free_text()
        row = sheet(self.review)[key]
        self.assertEqual((row['who'], row['source'], row['state'], row['label']), ('user', 'user', 'can you check yourself?', 'light:can you check yourself?'))
        before = self.version()
        result = self.learn(key)
        self.assertEqual(self.version(), before, 'no new model')
        [fit] = result['fits']
        [a] = fit['answers']
        self.assertEqual(a['status'], 'held')
        self.assertIn('held: needs a state name', a['reason'])
        self.assertIn('stored, never trained', a['reason'])
        self.assertEqual(result['imported'], [key], 'stored: imported into the portable catalogue as before')
        self.assertIn(key, result['held'])
        text = learn.summary(result)
        self.assertIn('HELD ' + key[:12], text)
        self.assertIn('needs a state name', text)
        [stored] = labelled.catalogue(self.public).values()
        self.assertEqual(stored['state'], 'can you check yourself?', 'the user words stay in the portable catalogue')
        self.assertEqual(list(labelled.training(self.public, 'cells')), [], 'but the fit never gets the row')

    def test_a_valid_identifier_with_a_known_handling_still_trains(self):
        key, _ = self.free_text(name='purify_mark', handling='clear only if useful')
        result = self.learn(key)
        [a] = result['fits'][0]['answers']
        self.assertEqual((a['status'], a['label']), ('trained', 'light:purify_mark'))
        self.assertNotIn(key, result['held'])

    def test_the_same_identifier_with_the_handling_unknown_is_held(self):
        key, _ = self.free_text(name='purify_mark', handling='unknown')
        result = self.learn(key)
        [a] = result['fits'][0]['answers']
        self.assertEqual(a['status'], 'held')
        self.assertIn("needs a known handling", a['reason'])

    def test_a_newer_valid_answer_lifts_the_hold_by_itself(self):
        key, _ = self.free_text(name='sticky.')
        self.assertIn(key, learn.state_holds(self.review))
        human_label(self.review, key, dict(base='wood', state='locked', handling=ORDINARY))
        self.assertEqual(learn.state_holds(self.review), {})
        [a] = self.learn(key)['fits'][0]['answers']
        self.assertEqual(a['status'], 'trained')

    def test_learn_status_lists_every_held_answer_with_its_reason(self):
        k1, _ = self.free_text(2, 'sticky.')
        k2, _ = self.free_text(3, 'purify_mark', 'unknown')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            learn.main(['status', '--review', str(self.review), '--datasets', str(self.data)])
        text = out.getvalue()
        self.assertIn('HELD answers: 2', text)
        self.assertIn(f'HELD {k1[:12]}', text)
        self.assertIn('needs a state name', text)
        self.assertIn(f'HELD {k2[:12]}', text)
        self.assertIn('needs a known handling', text)

    def test_the_hold_file_and_the_state_rule_are_listed_together(self):
        k1, _ = self.free_text(2, 'sticky.')
        k2, _ = self.ask(3, 'water', 'locked')
        hold = {k2: dict(answer_time=sheet(self.review)[k2]['time'], reason='the commander held it')}
        with patch.object(learn, 'load_hold', return_value=hold):
            lines = learn.hold_report(self.review)
        self.assertEqual(len(lines), 2)
        self.assertTrue(any('the commander held it' in l for l in lines) and any('needs a state name' in l for l in lines))

    def test_a_held_answer_is_no_state_example_and_opens_no_rule_of_the_gate(self):
        key, _ = self.free_text(2, 'sticky.')
        examples, _ = state_examples.pick(self.review, {}, list(q.ordered(self.review, sheet(self.review))), sheet(self.review))
        self.assertNotIn('new', examples, 'a free-text state is not offered as the example of `new`')
        known = ks.KnownStates(self.review, self.public, provisional=None)
        crop = (self.review / 'items' / key / 'crop.png').read_bytes()
        self.assertEqual(known.covered(crop)[0], False)
        rule = known.lookup('light', 'sticky.')
        self.assertIn('no user answer', rule.reason)           # the held answer opened no rule
        self.assertEqual(known.kind_handling('sticky.')[0], None)

    def test_a_row_that_is_already_in_the_catalogue_is_not_trained_and_not_removed(self):
        """The three free-text rows of the committed dataset stay (no row is changed or deleted); training skips them."""
        key, _ = self.free_text(2, 'same as sticky')
        self.assertTrue(labelled.persist(self.review, sheet(self.review)[key], self.public))   # a stored row, as the three free-text rows of the committed dataset
        csv_before = (self.public / 'labels.csv').read_bytes()
        rows = list(labelled.catalogue(self.public).values())
        self.assertEqual([r['state'] for r in rows], ['same as sticky'])
        self.assertEqual(list(labelled.training(self.public, 'cells')), [], 'held: not yielded to the fit')
        result = self.learn(key)
        self.assertEqual((self.public / 'labels.csv').read_bytes(), csv_before, 'nothing withdrawn, nothing rewritten')
        self.assertEqual(result['withdrawn'], 0)
        self.assertEqual(self.version(), 'v1')
        self.assertTrue(all(a['status'] == 'held' for a in result['fits'][0]['answers']))

    def test_a_non_user_new_class_is_still_refused_not_held(self):
        # the rule is about the NAME; the refusal of a non-user source is another rule and is unchanged
        key, _ = self.ask(2, 'wood', 'locked')
        self.learn(key, fit=False)
        self.assertIsNone(learn.state_hold_reason(sheet(self.review)[key]))

    def test_the_answer_record_for_the_agent_says_held_also_for_an_answer_of_the_review_page(self):
        import ask_user
        key, _ = self.free_text(2, 'sticky.')
        row = sheet(self.review)[key]
        record = ask_user.answer_record(key, q.item(self.review, key), row, None)
        self.assertIn('held: needs a state name', record['hold'])
        ok_key, _ = self.ask(3, 'water', 'locked')
        self.assertNotIn('hold', ask_user.answer_record(ok_key, q.item(self.review, ok_key), sheet(self.review)[ok_key], None))

    def test_pane_answer_save_says_held_before_the_pane_shows_the_receipt(self):
        info = dict(kind='cells', col=2, row=0, run='test', frame=self.frame, files={'pre': str(self.pre)}, flags=[])
        from feedback import record
        key = record(self.review, self.tiles[2], info)
        q.register(self.review, [key])
        saved = pane_answer.save(dict(key=key, base='light', states=['new'], new_state='can you check yourself?', handling=ORDINARY, remarks=''),
                                 review=self.review, datasets=self.data, run_learn=False)
        self.assertEqual(saved['status'], 'stored')
        self.assertIn('held: needs a state name', saved['hold'])
        ok = pane_answer.save(dict(key=key, base='light', states=['locked'], handling=ORDINARY, remarks=''), review=self.review, datasets=self.data, run_learn=False)
        self.assertNotIn('hold', ok)


if __name__ == '__main__':
    unittest.main()
