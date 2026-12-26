"""Work order 145 (issue #123, ED-1 of the editor design): the source `app` in the provisional answer store.

A record with who 'app' is the word of the user about ONE cell of ONE frame, given in the phone app. Pinned here: the record (no model, no confidence), the
policy entry `sources.app` with the approval of the owner and its switch `open` (the entry ships CLOSED, a decision of the commander of 2026-12-25 after the
table of work order 136: a closed entry counts nothing on any device class; each test below that says "counts" runs with a temp copy of the policy in
which `open` is true), what counts (class phone, one state of normal / enhanced, the ordinary handling, a colour; no
colour test of the reader), the SCOPE (rule b of the turn reads it for its cell and its board; KnownStates never does), the order of the sources (the app
replaces the judge, the user wins over both, `wrong` and `confirmed` are final), withdraw_app, the confirm (the remark names the app, the session folder, the
frame and the cell) and that such a record never reaches learn, labelled or an exemplar before the confirm.
This file: the record, the policy entry, what counts and what never does, the scope. The second file, test_judge_145_order.py: real boards, the order of the
sources, withdraw, the confirm and learning. (Two files so that each stays a fast test file.)
No phone, no model call, no service: temp review folders only. The judge tests (test_judge*.py) are not changed by this order.
"""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import judge_policy
import judge_store
import known_states as ks
import pane_answer
import review_queue as q
import learn
from test_judge import env, silent, EMULATOR, FAKE, PHONE, MODEL, ORDINARY
from test_judge_79_phone import Coloured

SCRIPTS = Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'
sys.path.insert(0, str(SCRIPTS))
import board_answers  # noqa: E402
import special_cells  # noqa: E402

SHIPPED = judge_policy.POLICY_FILE     # the policy file of the repository: the entry of the app is CLOSED in it
SESSION = 'bridge-runs/20261225-s1'    # a made-up session folder
FRAME = 'f7'
ALWAYS = staticmethod(lambda live, saved, bottom=False: True)


class App(Coloured):
    """The board of `Coloured`: column c of each row has the colour ORDER[c] (fire, light, wood, water, dark, heart), which the reader of a crop can name."""

    SIMILAR = ALWAYS

    def setUp(self):
        super().setUp()
        self.opened = self.policy()                                    # the shipped policy with `open: true`, nothing else changed
        opened = patch.object(judge_policy, 'POLICY_FILE', self.opened)   # the policy of every reader in these tests, unless a test names another file
        opened.start()
        self.addCleanup(opened.stop)

    def app(self, col, row, base='fire', states=('normal',), handling=ORDINARY, session=SESSION, frame_name=FRAME):
        key = self.keys.get((col, row)) or self.ask(col, row)
        judge_store.put(self.review, judge_store.make_app_record(key, dict(base=base, states=list(states), handling=handling), session, frame_name, (col, row)))
        return key

    def forced(self, col, row, **change):
        """An app record written past put() (a line that another writer or an older version left): the readers must refuse it by themselves."""
        key = self.keys.get((col, row)) or self.ask(col, row)
        record = dict(judge_store.make_app_record(key, dict(base='fire', states=['normal'], handling=ORDINARY), SESSION, FRAME, (col, row)), **change)
        judge_store._locked(self.review, lambda rows: rows.__setitem__(key, record))
        return key

    def board(self):
        return [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]

    def recent(self, environment=None, policy=None):
        """Rule b of the turn, the real function: the answers of this board, on a device of ENVIRONMENT (default: a real phone), with the policy file POLICY."""
        with env(**(PHONE if environment is None else environment)), patch.object(judge_policy, 'POLICY_FILE', policy or self.opened):
            found, err = silent(board_answers.recent, self.review, board=self.board(), similar=self.SIMILAR)
        return [(a['col'], a['row'], a['colour'], a['state']) for a in found], found, err

    def usable(self, klass='phone', policy=None):
        return [r['key'] for r, _ in judge_store.usable(self.review, judge_policy.load(policy), klass)]

    def policy(self, **sources):
        """A copy of the shipped policy in which the entry of the app is OPEN, with another `sources` value (`sources=None`: without the key) or other fields
        of the entry (`open=False`: closed again). An open entry has no line `closed` (review 145 L2: the order that opens the entry deletes it)."""
        data = json.loads(SHIPPED.read_text(encoding='utf-8'))
        data['sources']['app']['open'] = True
        if sources.get('sources', 1) is None:
            data.pop('sources')
        elif 'sources' in sources:
            data['sources'] = sources['sources']
        else:
            data['sources']['app'].update(sources)
            if data['sources']['app']['open'] is True and 'closed' not in sources:
                data['sources']['app'].pop('closed', None)
        path = self.tmp / f'policy-{len(list(self.tmp.glob("policy-*")))}.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return path


# ------------------------------------------------------------------------------------------------ the record and the policy entry
class Record(App):
    def test_the_record_of_the_app_has_no_model_and_no_confidence_and_is_validated(self):
        key = self.app(0, 0, 'fire', ['normal'])
        raw = json.loads((self.review / judge_store.STORE).read_text(encoding='utf-8').splitlines()[0])
        self.assertEqual({k: raw[k] for k in ('who', 'status', 'session', 'session_frame', 'cell', 'base', 'states', 'handling')},
                         dict(who='app', status='provisional', session=SESSION, session_frame=FRAME, cell='0,0', base='fire', states=['normal'], handling=ORDINARY))
        self.assertEqual(set(raw), {'key', 'who', 'time', 'base', 'states', 'handling', 'status', 'session', 'session_frame', 'cell'})   # no model, no confidence, no reason
        self.assertTrue(judge_store.is_app(judge_store.load(self.review)[key]))
        good = judge_store.make_app_record(self.ask(1, 0), dict(base='light', states=['enhanced'], handling=ORDINARY), SESSION, FRAME, '1,0')
        judge_store.put(self.review, good)                                                             # the control: this record is valid
        for change in (dict(model=MODEL), dict(confidence=0.99), dict(model=MODEL, confidence=0.99), dict(session=''), dict(session=None), dict(session=' x'),
                       dict(session='a\nb'), dict(session='x' * 301), dict(session_frame=''), dict(cell='6,0'), dict(cell='1,5'), dict(cell=None), dict(cell='1;0'),
                       dict(cell='0,0'),                                                             # a valid cell, but not the cell of this item
                       dict(time='2026-12-25T10:00:00'), dict(status='done'), dict(base='metal'), dict(handling='x'), dict(states=['normal', 'enhanced']),
                       dict(who='app:1'), dict(who='App'), dict(who='user')):
            with self.assertRaises(ValueError, msg=str(change)):
                judge_store.put(self.review, dict(good, **change))
        missing = {k: v for k, v in good.items() if k != 'session'}
        with self.assertRaises(ValueError):
            judge_store.put(self.review, missing)
        for cell in ('9,9', (6, 0), (True, 0), 'x', None, (0, 0, 0)):
            with self.assertRaises(judge_store.StoreError, msg=str(cell)):
                judge_store.make_app_record(key, dict(base='fire', states=['normal'], handling=ORDINARY), SESSION, FRAME, cell)
        with self.assertRaises(judge_store.StoreError):
            judge_store.make_app_record(key, dict(base='fire', states=['glowing'], handling=ORDINARY), SESSION, FRAME, '0,0')
        _, keys = ask_user.ask(self.run, ['2,0'], question='free text', review=self.review)
        with self.assertRaises(ValueError):                                                              # a free-text question takes no record of the app
            judge_store.put(self.review, judge_store.make_app_record(keys[0], dict(base='wood', states=['normal'], handling=ORDINARY), SESSION, FRAME, '2,0'))
        with (self.review / judge_store.STORE).open('a', encoding='utf-8') as out:                      # a line written by hand with both sources: skipped alone
            out.write(json.dumps(dict(good, key=self.ask(3, 0), cell='3,0', model=MODEL, confidence=0.99)) + '\n')
        skipped = []
        self.assertEqual(sorted(judge_store.load(self.review, skipped)), sorted([key, good['key']]))
        self.assertEqual(len(skipped), 1)
        self.assertIn('no model and no confidence', skipped[0])

    def test_the_shipped_entry_is_exactly_what_the_owner_approved(self):
        data = json.loads(SHIPPED.read_text(encoding='utf-8'))
        closed = data['sources']['app'].pop('closed')
        self.assertEqual(data['sources'], {'app': {'open': False,                                      # CLOSED: the decision of the commander, 2026-12-25
                                                    'classes': ['phone'], 'states': ['normal', 'enhanced'], 'handling': 'normal (no special rule)',
                                                    'scope': 'cell and board of the answer',
                                                    'approval': {'date': '2026-12-25', 'text': 'editor: all recommended'}}})   # the words of the owner, as he gave them
        for words in ('2026-12-25', 'work order 136', 'counts for NOTHING at the gate on any device class', 'A later order sets open to true'):
            self.assertIn(words, closed)
        self.assertNotIn('\n', closed)
        self.assertEqual(data['classes'], {'fake': {'use': True, 'mode': 'first'}, 'emulator': {'use': True, 'mode': 'first'},        # the judge part is as it was
                                           'phone': {'use': True, 'states': ['normal'], 'mode': 'after:90', 'reader_colour': True}})
        self.assertEqual(data['models'], {'anthropic/claude-opus-5-5': 0.85, 'anthropic/claude-fable-5-2': 0.85})
        self.assertEqual(set(data), {'version', 'note', 'models', 'classes', 'sources'})
        shipped = judge_policy.load(SHIPPED)
        for klass in judge_policy.CLASSES + ('tablet',):                                               # the shipped entry: nothing counts, on any device class
            for states in (['normal'], ['enhanced']):
                ok, why = judge_policy.decide(dict(who='app', base='fire', states=states, handling=ORDINARY), shipped, klass)
                self.assertFalse(ok, (klass, states))
                self.assertIn('the source app is closed in the judge policy (2026-12-25', why)
                self.assertIn('counts nothing at the gate, on any device class', why)
        self.assertEqual(judge_policy.SOURCE_STATES, ('normal', 'enhanced'))
        self.assertEqual(set(judge_policy.SOURCE_STATES), set(board_answers.OK_STATES))                 # the states that rule b reads, nothing wider
        self.assertEqual(data['sources']['app']['handling'], ORDINARY)
        answer = dict(who='app', base='fire', states=['normal'], handling=ORDINARY)
        policy = judge_policy.load(self.opened)                                                        # the same file with open: true and without the line `closed`: what a later order ships
        self.assertEqual(policy['sources']['app']['open'], True)
        self.assertNotIn('closed', policy['sources']['app'])
        self.assertEqual({k: v for k, v in policy['sources']['app'].items() if k != 'open'}, {k: v for k, v in shipped['sources']['app'].items() if k not in ('open', 'closed')})
        self.assertEqual(judge_policy.decide(answer, policy, 'phone'), (True, ''))
        self.assertEqual(judge_policy.decide(dict(answer, states=['enhanced']), policy, 'phone'), (True, ''))
        for klass in ('emulator', 'fake', 'tablet'):
            ok, why = judge_policy.decide(answer, policy, klass)
            self.assertFalse(ok, klass)
            self.assertIn('only on the device class phone', why)

    def test_an_entry_that_is_wider_than_the_code_or_has_no_approval_is_a_broken_policy(self):
        shipped = json.loads(SHIPPED.read_text(encoding='utf-8'))['sources']['app']
        good = dict({k: v for k, v in shipped.items() if k != 'closed'}, open=True)
        self.assertTrue(judge_policy.load(self.policy(sources={'app': good})))                         # the control: open, the line `closed` removed
        self.assertTrue(judge_policy.load(self.policy(sources={'app': shipped})))                      # closed, as shipped
        self.assertEqual(judge_policy.load(self.policy(sources={})).get('sources'), {})               # no source: valid, and nothing of the app counts
        self.assertNotIn('sources', judge_policy.load(self.policy(sources=None)))
        without = lambda name: {k: v for k, v in good.items() if k != name}
        for bad in ({'app': dict(good, states=['normal', 'sticky'])}, {'app': dict(good, states=['iced'])}, {'app': dict(good, states=[])},
                    {'app': dict(good, states=['normal', 'normal'])}, {'app': dict(good, states='normal')},
                    {'app': dict(good, handling='do not touch')}, {'app': dict(good, handling='unknown')}, {'app': dict(good, handling='')},
                    {'app': dict(good, scope='every board')}, {'app': dict(good, scope='')},
                    {'app': dict(good, classes=[])}, {'app': dict(good, classes=['tablet'])}, {'app': dict(good, classes='phone')}, {'app': dict(good, classes=['phone', 'phone'])},
                    {'app': without('approval')}, {'app': dict(good, approval='editor: all recommended')}, {'app': dict(good, approval={'date': '2026-12-25'})},
                    {'app': dict(good, approval={'date': '2026-12-25', 'text': ' '})}, {'app': dict(good, approval={'date': '25.12.2026', 'text': 'x'})},
                    {'app': dict(good, approval={'date': '2026-13-01', 'text': 'x'})}, {'app': dict(good, approval={'date': '2026-12-25', 'text': 'x', 'by': 'y'})},
                    {'app': without('scope')}, {'app': without('handling')}, {'app': without('states')}, {'app': without('classes')},
                    {'app': dict(good, use=True)}, {'app': dict(good, models={MODEL: 0.1})}, {'app': dict(good, reader_colour=False)},
                    {'app': without('open')}, {'app': dict(good, open='true')}, {'app': dict(good, open=1)}, {'app': dict(good, open=0)}, {'app': dict(good, open=None)},
                    {'app': dict(good, open='yes')}, {'app': dict(good, open=[True])},                # the switch is true or false, nothing else
                    {'app': {k: v for k, v in shipped.items() if k != 'closed'}},                     # closed without the line that says why
                    {'app': dict(shipped, closed='')}, {'app': dict(shipped, closed=' ')}, {'app': dict(shipped, closed=136)}, {'app': dict(shipped, closed='two\nlines')},
                    {'app': dict(shipped, open=True)},                                                # review 145 L2: open, with the line `closed` still there: the file says two things
                    {'app': dict(good, closed='one line')},
                    {'app': good, 'page': good}, {'web': good}, {'app': None}, ['app'], 'app'):
            with self.subTest(sources=bad):
                with self.assertRaises(judge_policy.PolicyError):
                    judge_policy.load(self.policy(sources=bad))
        # a broken entry fails closed for everything, as each broken policy does: the judge answers stop counting too
        self.judged(2, 0, 'wood', ['normal'], confidence=0.95)                                       # tile 2 is wood: this judge answer counts on the phone
        self.app(0, 0)
        broken = self.policy(sources={'app': dict(good, states=['normal', 'sticky'])})
        with env(**PHONE):
            self.assertEqual(len(judge_store.current(self.review)[0]), 2)
            got, err = silent(judge_store.current, self.review, None, broken)
        self.assertEqual(got[0], [])
        self.assertIn('not used', err)


# ------------------------------------------------------------------------------------------------ what counts, and what never does
class Counts(App):
    def test_the_shipped_entry_is_closed_an_answer_of_the_app_counts_nothing_at_the_gate_on_any_device_class(self):
        key = self.app(0, 0, 'fire', ['normal'])                                                     # tile 0 is fire
        glow = self.app(1, 1, 'light', ['enhanced'])
        judged = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)                               # a judge answer that counts on every class (tile 2 is wood)
        wood = (2, 0, 'Wood', 'normal')
        self.assertEqual(sorted(self.recent()[0]), [(0, 0, 'Fire', 'normal'), (1, 1, 'Light', 'enhanced'), wood])   # the control: the same store, `open: true`
        self.assertEqual(sorted(self.usable()), sorted([key, glow, judged]))
        for environment in (PHONE, {}, EMULATOR, FAKE):                                                # the shipped file: rule b gets the judge answer only
            cells_, found, err = self.recent(environment, SHIPPED)
            self.assertEqual(cells_, [wood], environment)
            self.assertEqual([a['provisional']['who'] for a in found], ['judge:' + MODEL])
            with env(**environment), patch.object(judge_policy, 'POLICY_FILE', SHIPPED):
                pairs, klass = judge_store.current(self.review)
                self.assertEqual([r['key'] for r, _ in pairs], [judged], environment)
                rules, _ = silent(ks.KnownStates, self.review)
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual([rules.covered(cv2.imencode('.png', self.tiles[n])[1].tobytes())[0] for n in (0, 7, 2)], [False, False, True], environment)
        shipped = judge_policy.load(SHIPPED)
        for klass in judge_policy.CLASSES:
            self.assertEqual(self.usable(klass, SHIPPED), [judged], klass)
            for item in (key, glow):
                ok, why = judge_store.decide(self.review, judge_store.load(self.review)[item], shipped, klass)
                self.assertFalse(ok, klass)
                self.assertIn('the source app is closed in the judge policy', why)
        self.assertEqual({u['key'] for u in judge_store.uses(self.review)}, {judged})                 # no use of an answer of the app
        again = self.policy(open=False)                                                               # a temp file that is closed again: the same
        self.assertEqual(self.usable('phone', again), [judged])
        self.assertEqual(self.recent(PHONE, again)[0], [wood])
        # closed means: stored for the confirm on the PC only. The confirm does not read the switch.
        self.assertEqual([r['key'] for r in judge_store.pending(self.review)], [key, glow, judged])
        with patch.object(judge_policy, 'POLICY_FILE', SHIPPED), patch.object(learn, 'learn', return_value=dict(imported=[], refused={}, conflicts=[], fits=[], seconds=0.1)), \
                patch.object(learn, 'summary', return_value='ok'):
            out = pane_answer.confirm(key, 'correct', self.review, self.tmp / 'data', True, judge_store.load(self.review)[key]['time'], 'pane')
        self.assertEqual((out['status'], out['source']), ('stored', 'app'))
        self.assertEqual(q.sheet(self.review)[key]['who'], 'user')
        self.assertIn('answer of the user in the phone app', q.sheet(self.review)[key]['remarks'])

    def test_rule_b_reads_it_for_its_cell_on_a_real_phone_and_every_use_is_one_line(self):
        key = self.app(0, 0, 'fire', ['normal'])                                                     # tile 0 is fire
        other = self.app(1, 1, 'light', ['enhanced'])                                                # tile 7 is light
        for environment in (EMULATOR, FAKE):                                                          # the entry names the class phone only
            self.assertEqual(self.recent(environment)[0], [], environment)
        self.assertEqual(self.recent({})[0], [])                                                       # review 145 L3: no device known is not "the phone" for the app
        cells_, found, err = self.recent(PHONE)                                                        # a named device that is not an emulator (the service names one too)
        self.assertEqual(sorted(cells_), [(0, 0, 'Fire', 'normal'), (1, 1, 'Light', 'enhanced')], err)
        self.assertEqual({a['provisional']['who'] for a in found}, {'app'})
        self.assertEqual({a['device_class'] for a in found}, {'phone'})
        board = self.board()
        with env(**PHONE, TOS_JUDGE_RUN='RUN-5', TOS_JUDGE_TURN='turn-2'):
            said, err = silent(board_answers.match, found, board[0], 0, 0, 'Fire', self.SIMILAR)       # turn.ordinary: the colour that the reader gave
            self.assertEqual(said[1], 'Fire')
            self.assertIn('app (the answer of the user in the phone app; no judge model)', said[0])
            self.assertIn('not confirmed by the user', said[0])
            self.assertNotIn('claude', said[0])
            line, = [x for x in err.splitlines() if 'PROVISIONAL' in x]
            self.assertTrue(line.startswith('PROVISIONAL app answer used (phone): item ' + key[:12]), line)
            self.assertIn(f'given by the user in the phone app (session folder {SESSION}, frame {FRAME}, cell 0,0), NOT confirmed by the user on the PC', line)
            self.assertNotIn('judge', line)
            self.assertIsNone(board_answers.match(found, board[0], 0, 0, 'Water', self.SIMILAR))       # another colour than the reader gave: rule b says no
            self.assertIsNone(board_answers.match(found, board[1], 1, 0, 'Light', self.SIMILAR))       # another cell: no answer
            self.assertIsNone(board_answers.match(found, board[0], 0, 0, 'Fire', lambda live, saved: False))   # the pixel test of the saved crop decides
            glow, _ = silent(board_answers.match, found, board[7], 1, 1, None, self.SIMILAR, states=('enhanced',))   # turn.enhanced_marks: a cell read as X^
            self.assertEqual(glow[1], 'Light')
            self.assertIsNone(board_answers.match(found, board[0], 0, 0, None, self.SIMILAR, states=('enhanced',)))   # the answer normal is no enhanced mark
        use, glow_use = judge_store.uses(self.review)
        self.assertEqual({k: use.get(k) for k in ('key', 'source', 'device_class', 'run', 'turn', 'answer', 'session', 'session_frame', 'cell')},
                         dict(key=key, source='app', device_class='phone', run='RUN-5', turn='turn-2', answer='fire:normal', session=SESSION, session_frame=FRAME, cell='0,0'))
        self.assertNotIn('model', use)
        self.assertNotIn('confidence', use)
        self.assertEqual(glow_use['key'], other)
        self.assertEqual(judge_store.describe(self.review, judge_store.load(self.review)[key])['uses'], 1)

    def test_it_has_no_colour_test_of_the_reader_because_rule_b_compares_the_colour_itself(self):
        key = self.app(0, 0, 'water', ['normal'])                                                    # tile 0 is fire: the user tapped another colour
        record = judge_store.load(self.review)[key]
        self.assertEqual(judge_store.decide(self.review, record, judge_policy.load(), 'phone'), (True, ''))
        cells_, found, _ = self.recent()
        self.assertEqual(cells_, [(0, 0, 'Water', 'normal')])
        board = self.board()
        self.assertIsNone(board_answers.match(found, board[0], 0, 0, 'Fire', self.SIMILAR))           # the reader gave Fire: the answer opens nothing
        self.assertEqual(judge_store.uses(self.review), [])
        judged = self.judged(1, 0, 'water', ['normal'], confidence=0.99)                              # the control: a JUDGE answer with a colour the reader does not see
        ok, why = judge_store.decide(self.review, judge_store.load(self.review)[judged], judge_policy.load(), 'phone')
        self.assertFalse(ok)
        self.assertIn('the judge says water but the reader sees light', why)                          # the judge rule is as it was

    def test_a_state_outside_the_entry_counts_nothing(self):
        policy = judge_policy.load()
        self.assertEqual(self.usable(), [])
        base = self.app(0, 0, 'fire', ['enhanced'])                                                  # the control: the same record with a state of the entry counts
        self.assertEqual(self.usable(), [base])
        others = [s for s in q.STATES if s not in ('normal', 'enhanced', 'new')]
        self.assertGreaterEqual(len(others), 20)
        for state in others + [('enhanced', 'sticky'), ('enhanced', 'iced'), ('normal', 'frozen')]:
            states = [state] if isinstance(state, str) else list(state)
            with self.subTest(states=states):
                key = self.forced(1, 0, **dict(zip(('base', 'states', 'handling'), judge_store.clean_answer('light', states, ORDINARY))))
                record = judge_store.load(self.review)[key]
                ok, why = judge_store.decide(self.review, record, policy, 'phone')
                self.assertFalse(ok)
                if record['base'] != 'unknown':                                                       # (hidden turns the type to unknown: refused one check earlier)
                    self.assertIn('is not one state of the list', why)
                if states[0] in ('sticky', 'iced', 'hidden', 'enhanced', 'normal'):                    # the reader of the store, for five of them (each read costs time)
                    self.assertEqual(self.usable(), [base])
        self.assertEqual(self.recent()[0], [(0, 0, 'Fire', 'enhanced')])                               # through the real reader: only the control
        narrow = self.policy(states=['normal'])                                                       # the owner can narrow the list: enhanced then counts nothing
        self.assertEqual(self.usable(policy=narrow), [])
        self.assertEqual(self.recent(policy=narrow)[0], [])
        self.assertIn(base, [r['key'] for r in judge_store.pending(self.review)])                      # stored for the confirmation of the user all the same

    def test_a_handling_that_is_not_normal_or_no_colour_counts_nothing(self):
        policy = judge_policy.load()
        control = self.app(0, 0, 'fire', ['normal'])
        self.assertEqual(self.usable(), [control])
        for handling in [h for h in q.HANDLING if h != ORDINARY]:
            with self.subTest(handling=handling):
                key = self.app(1, 0, 'light', ['normal'], handling)                                   # the store takes it (for the confirm), the policy refuses it
                ok, why = judge_store.decide(self.review, judge_store.load(self.review)[key], policy, 'phone')
                self.assertFalse(ok)
                self.assertIn('counts only with the handling "normal (no special rule)"', why)
                self.assertEqual(self.usable(), [control])
        key = self.app(1, 0, 'unknown', ['normal'])
        ok, why = judge_store.decide(self.review, judge_store.load(self.review)[key], policy, 'phone')
        self.assertFalse(ok)
        self.assertIn('six colours', why)
        self.assertEqual(self.recent()[0], [(0, 0, 'Fire', 'normal')])

    def test_an_item_with_a_user_answer_counts_nothing(self):
        key = self.app(0, 0, 'fire', ['normal'])
        self.assertEqual(self.recent()[0], [(0, 0, 'Fire', 'normal')])                                 # the control
        with patch.object(judge_store, 'reconcile', lambda *a, **k: None):                             # the record stays open: the READERS must leave it out
            q.human_label(self.review, key, dict(base='water', state=['normal'], handling=ORDINARY))
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')
        self.assertEqual(self.usable(), [])
        cells_, found, _ = self.recent()
        self.assertEqual(cells_, [(0, 0, 'Water', 'normal')])                                        # the answer of the user, and only it
        self.assertEqual([a['provisional'] for a in found], [None])
        self.assertEqual(judge_store.pending(self.review), [])
        with self.assertRaises(judge_store.StoreError) as refused:                                    # and the store takes no record of the app for it
            self.app(0, 0, 'fire', ['normal'])
        self.assertIn('the user has answered this item', str(refused.exception))

    def test_without_the_policy_entry_it_counts_nothing(self):
        key = self.app(0, 0, 'fire', ['normal'])
        judged = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)                               # a judge answer that counts on the phone (tile 2 is wood)
        self.assertEqual(sorted(self.recent()[0]), [(0, 0, 'Fire', 'normal'), (2, 0, 'Wood', 'normal')])   # the control: the shipped policy
        for name, path in (('no key', self.policy(sources=None)), ('no entry', self.policy(sources={})), ('another class', self.policy(classes=['emulator']))):
            with self.subTest(policy=name):
                self.assertEqual(self.usable(policy=path), [judged])                                  # the judge answer counts as before; the app answer does not
                self.assertEqual(self.recent(policy=path)[0], [(2, 0, 'Wood', 'normal')])
                ok, why = judge_store.decide(self.review, judge_store.load(self.review)[key], judge_policy.load(path), 'phone')
                self.assertFalse(ok)
                self.assertIn('no entry for the source app' if name != 'another class' else 'only on the device class emulator', why)
        self.assertEqual(sorted(self.recent(EMULATOR, self.policy(classes=['emulator']))[0]),                 # the entry decides the class, not the code
                         [(0, 0, 'Fire', 'normal'), (2, 0, 'Wood', 'normal')])
        off = json.loads(self.opened.read_text(encoding='utf-8'))                                      # the judge switched off on the phone: the (open) app entry is its own switch
        off['classes']['phone'] = dict(use=False, mode='off')
        path = self.tmp / 'judge-off.json'
        path.write_text(json.dumps(off), encoding='utf-8')
        self.assertEqual(self.usable(policy=path), [key])
        self.assertIn(key, [r['key'] for r in judge_store.pending(self.review)])

    def test_after_wrong_or_confirmed_it_counts_nothing(self):
        pc, withdrawn, confirmed, control = self.app(0, 0), self.app(1, 0, 'light'), self.app(2, 0, 'wood'), self.app(3, 0, 'water')
        self.assertEqual(sorted(self.usable()), sorted([pc, withdrawn, confirmed, control]))
        pane_answer.confirm(pc, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[pc]['time'])
        judge_store.withdraw_app(self.review, withdrawn, SESSION)
        judge_store.set_status(self.review, confirmed, 'confirmed')
        self.assertEqual(self.usable(), [control])
        self.assertEqual(self.recent()[0], [(3, 0, 'Water', 'normal')])
        self.assertEqual([r['key'] for r in judge_store.pending(self.review)], [control])


# ------------------------------------------------------------------------------------------------ the scope: the cell and the board of the answer
class Scope(App):
    def known(self, **kw):
        with env(**PHONE):
            return silent(ks.KnownStates, self.review, context=dict(run='RUN-9', turn='turn-9'), **kw)

    def test_known_states_never_reads_it_no_pixels_of_another_board_no_kind_no_handling(self):
        key = self.app(0, 0, 'fire', ['normal'])
        glow = self.app(1, 0, 'light', ['enhanced'])
        judged = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)                               # the control: a judge answer IS read store-wide (as before)
        self.assertEqual(sorted(self.usable()), sorted([key, glow, judged]))                          # all three pass the policy
        rules, err = self.known()
        png = lambda n: cv2.imencode('.png', self.tiles[n])[1].tobytes()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(rules.covered(png(2)), (True, ''))                                       # the judge answer covers its pixels
            self.assertEqual(rules.covered(png(0))[0], False)                                         # the answers of the app cover nothing
            self.assertEqual(rules.covered(png(1))[0], False)
            self.assertIsNone(rules.lookup('fire', 'normal').token)
            self.assertIsNone(rules.lookup('light', 'enhanced').token)
            self.assertEqual(rules.lookup('wood', 'normal').token, 'g')
            self.assertEqual(rules.kind_handling('enhanced')[0], None)                                # no kind, no handling from the app
            self.assertEqual(rules.lookup_crop(png(0), disguise_ruled_out=True).token, None)
        self.assertEqual(rules.exemplars('normal') + rules.exemplars('enhanced') + rules.exemplars_with_base('enhanced'), [])
        self.assertEqual([r['key'] for r in rules._prov_crops.values()], [judged])
        self.assertFalse(any('app' in note for note in rules.provisional_notes))
        self.assertEqual({u['key'] for u in judge_store.uses(self.review)}, {judged})                 # no use of an app answer was logged
        given, _ = self.known(provisional=judge_store.usable(self.review, judge_policy.load(), 'phone'))   # the pairs handed over by a caller: the same
        self.assertEqual(given.covered(png(0))[0], False)
        self.assertEqual([r['key'] for r in given._prov_crops.values()], [judged])
        folder = self.run / 'turn-1'                                                                  # the pre-touch of drag.py: a flagged cell needs a cover
        folder.mkdir()
        (folder / 'ref.png').write_bytes(self.PNG)
        with env(**PHONE):
            pre = special_cells.PreTouch(folder / 'ref.png', review=self.review)
            full = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
            with contextlib.redirect_stderr(io.StringIO()):
                pre._require(full, [(2, 0, 'Wood^')])                                                 # the control: the judge answer covers its cell
                with self.assertRaises(special_cells.Refused) as refused:
                    pre._require(full, [(1, 0, 'Light^')])                                            # the cell with the app answer `enhanced`: refused, no touch
        self.assertIn('1,0:Light^', str(refused.exception))

    def test_only_a_caller_without_portable_gets_a_board_scoped_pair(self):
        self.app(0, 0, 'fire', ['normal'])
        judged = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)
        pairs = judge_store.usable(self.review, judge_policy.load(), 'phone')
        scopes = {row['id']: (row['_scope'], row['who'], row['source']) for _, row in pairs}
        self.assertEqual(sorted(scopes.values()), [('board', 'app', 'app'), ('store', 'judge:' + MODEL, 'judge')])
        entries = list(q.sheet(self.review).items())
        self.assertEqual(len(judge_store.provisional_entries(self.review, entries, pairs)), 2)       # rule b: both
        for portable in ({}, (), [], {'some-sample': {}}):                                             # the store-wide reader, also with an empty catalogue
            kept = judge_store.provisional_entries(self.review, entries, pairs, portable)
            self.assertEqual([k for k, _ in kept], [judged], portable)
        record, row = next(pair for pair in pairs if pair[1]['who'] == 'app')
        for label, pair in (('no scope mark', (record, {k: v for k, v in row.items() if k != '_scope'})),
                            ('a stored record without the view', (judge_store.load(self.review)[row['id']], dict(row, _scope='store', who='', source='', _provisional=None))),
                            ('only the row says app', ({}, dict(row, _scope='store', _provisional=None))),
                            ('only the view says app', ({}, dict(row, _scope='store', who='', source='')))):
            with self.subTest(pair=label):                                                             # each sign of the app keeps the pair out, alone
                self.assertTrue(judge_store.board_scoped(*pair))
                self.assertEqual(judge_store.provisional_entries(self.review, entries, [pair], {}), [])
        self.assertFalse(judge_store.board_scoped(*next(pair for pair in pairs if pair[1]['who'] != 'app')))

    def test_the_two_readers_call_it_as_the_scope_rule_expects_and_no_other_file_reads_the_pairs(self):
        """The scope rests on HOW the two readers call provisional_entries (they are not files of work order 145). A changed call line or a new reader fails here."""
        root = Path(__file__).resolve().parents[2]
        calls, boards = {}, {}
        for folder in (root / 'phone' / 'tools', SCRIPTS, root / 'bridge', root / '.agents' / 'skills' / 'tos-backpack', root / '.agents' / 'skills' / 'tos-team-glossary',
                       root / 'phone'):
            for path in (folder.glob('*.py') if folder == root / 'phone' else folder.rglob('*.py')):
                if path.name.startswith('test_') or path.name == 'judge_store.py':
                    continue
                text = path.read_text(encoding='utf-8', errors='replace')
                found = re.findall(r'provisional_entries\(([^\n]*?)\)|judge_store\.(usable|current)\(', text)
                if found:
                    calls[path.name] = sorted(args or name for args, name in found)
                asked = re.findall(r'board_answers\.recent\(([^\n]*)', text)
                if asked:
                    boards[path.name] = ['board=' in line for line in asked]
        self.assertEqual(calls, {'board_answers.py': ['current', 'review, entries, provisional'],                 # rule b: no portable
                                 'known_states.py': ['current', 'review, entries, provisional, portable']})       # the store-wide reader: portable
        # "The board of the answer": rule b has an older branch for a caller WITHOUT a board (an answer of the last 10 minutes, tied to the cell and the pixels of
        # its crop only). No tool calls it so: each call of board_answers.recent gives the live board, so the unchanged-board test always runs.
        # editor_table.py (work order 136) is the ONE measuring tool of the bridge: it asks with the board too, and only in a COPY of the answers. It refuses the real ones before it writes
        # (work order 165: bridge/test_editor_table.py, Copy.test_the_tool_refuses_the_real_answers_before_it_writes; test_judge_145_r2.py fails when that proof is gone).
        self.assertEqual(boards, {'turn.py': [True, True], 'seam.py': [True], 'editor_table.py': [True]})


if __name__ == '__main__':
    unittest.main()
