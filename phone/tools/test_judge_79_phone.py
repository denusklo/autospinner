"""Work order 79, addendum (user approval 2026-12-12, "can we make judge online for real phone also?"): the judge on the REAL phone.

Pinned here: the shipped policy (phone: use true, states ["normal"], mode after:90, reader_colour true; emulator and fake unchanged), what counts on the
phone (state exactly normal, handling normal, a listed model at or above its threshold, the judge colour = the colour that the reader sees), what never
counts (every other state, a wrong colour, a cell without a colour), and the trace of every use (printed, logged, STATUS, judge.py pending / flagged).
No model call, no phone: a FAKE judge, private temp stores.
"""
import contextlib
import io
import json
from pathlib import Path
import sys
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

HUES = dict(fire=2, light=25, wood=60, water=105, dark=140, heart=165)   # OpenCV hue of a plain, saturated rune colour


class Coloured(Store):
    """A 6 x 5 frame whose cells are saturated colours that the reader can name: column c has the colour HUES[c]; every cell differs in brightness."""

    ORDER = list(HUES)

    @classmethod
    def setUpClass(cls):
        board = np.zeros((2340, 1080, 3), np.uint8)
        for n, tile in enumerate(cells(board)):
            hsv = np.zeros((180, 180, 3), np.uint8)
            hsv[..., 0] = HUES[cls.ORDER[n % 6]]
            hsv[..., 1] = 200
            hsv[..., 2] = 150 + n
            tile[:] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        cls.TILES = [t.copy() for t in cells(board)]
        cls.PNG = cv2.imencode('.png', board)[1].tobytes()

    def covered(self, col, row, **environment):
        with env(**environment):
            rules, err = silent(ks.KnownStates, self.review, context=dict(run='RUN-9', turn='turn-9'))
            png = cv2.imencode('.png', self.tiles[6 * row + col])[1].tobytes()
            return rules.covered(png)[0]

    def decide(self, key, klass='phone'):
        return judge_store.decide(self.review, judge_store.load(self.review)[key], judge_policy.load(), klass)


class PhonePolicy(Coloured):
    def test_the_shipped_policy_pins_exactly_this(self):
        data = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))
        self.assertEqual(data['classes'], {'fake': {'use': True, 'mode': 'first'}, 'emulator': {'use': True, 'mode': 'first'},
                                           'phone': {'use': True, 'states': ['normal'], 'mode': 'after:90', 'reader_colour': True}})
        self.assertEqual(data['models'], {'anthropic/claude-opus-5-5': 0.85, 'anthropic/claude-fable-5-2': 0.85})
        self.assertIn('can we make judge online for real phone also?', data['note'])
        self.assertEqual(judge_policy.judge_mode(env={}, klass='phone')['text'], 'after:90')

    def test_a_plain_rune_with_the_right_colour_counts_on_the_phone_and_with_no_serial(self):
        self.judged(0, 0, 'fire', ['normal'], confidence=0.85)           # tile 0 is fire; 0.85 is the threshold
        self.judged(1, 0, 'light', ['normal'], confidence=0.97)
        for environment in (PHONE, {}, EMULATOR, FAKE):
            self.assertTrue(self.covered(0, 0, **environment), environment)
            self.assertTrue(self.covered(1, 0, **environment), environment)
        with env(**PHONE):
            rules, _ = silent(ks.KnownStates, self.review)
            self.assertEqual(rules.lookup('fire', 'normal').token, 'f')

    def test_another_colour_than_the_reader_sees_does_not_count_and_the_form_stays(self):
        key = self.judged(0, 0, 'water', ['normal'], confidence=0.99)     # tile 0 is fire
        ok, why = self.decide(key)
        self.assertFalse(ok)
        self.assertIn('the judge says water but the reader sees fire', why)
        self.assertFalse(self.covered(0, 0, **PHONE))
        self.assertTrue(self.covered(0, 0, **EMULATOR))                    # the emulator has no colour check (unchanged)
        with env(**PHONE):
            self.assertEqual(judge_store.current(self.review)[0], [])
            result, _ = silent(pane_answer.judge, self.ask(2, 0), self.review, runner=FakeJudge(default=reply('wood', confidence=0.99)), serial='R58M12ABCDE')
            self.assertTrue(result['policy']['counts'])                    # tile 2 is wood: right
            result, _ = silent(pane_answer.judge, self.ask(3, 0), self.review, runner=FakeJudge(default=reply('fire', confidence=0.99)), serial='R58M12ABCDE')
            self.assertFalse(result['policy']['counts'])                   # tile 3 is water: the pi tool shows the form
            self.assertIn('the judge says fire but the reader sees water', result['policy']['reason'])

    def test_a_cell_without_a_readable_colour_does_not_count_on_the_phone(self):
        board = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        list(cells(board))[0][:] = (128, 128, 128)                          # grey: no saturated pixel
        run = self.tmp / 'grey'
        run.mkdir()
        cv2.imwrite(str(run / 'ref.png'), board)
        _, keys = ask_user.ask(run, ['0,0'], review=self.review)
        judge_store.put(self.review, judge_store.make_record(keys[0], MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.99, reason='x')))
        ok, why = self.decide(keys[0])
        self.assertFalse(ok)
        self.assertIn('no clear colour', why)
        self.assertTrue(self.decide(keys[0], 'emulator')[0])

    def test_every_other_state_waits_for_the_user_on_the_phone(self):
        others = [state for state in q.STATES if state not in ('normal', 'new')]
        self.assertIn('enhanced', others)
        self.assertGreaterEqual(len(others), 12)
        self.assertLessEqual(len(others), 30)
        spots = {}
        for n, state in enumerate(others):
            spots[state] = (n % 6, n // 6)
            self.judged(*spots[state], 'fire', [state], ORDINARY, confidence=0.99)
        for state, (col, row) in spots.items():
            with self.subTest(state=state):
                self.assertFalse(self.covered(col, row, **PHONE))
                self.assertFalse(self.covered(col, row))                    # no serial = a phone
                ok, why = self.decide(self.keys[(col, row)])
                self.assertFalse(ok, why)
                self.assertIn(self.keys[(col, row)], [r['key'] for r in judge_store.pending(self.review)])   # stored for the user's confirmation
        self.assertEqual(judge_store.uses(self.review), [])
        key = self.judged(0, 4, 'fire', ['sticky', 'enhanced'], ORDINARY, confidence=0.99)      # states that are not exactly normal (cell 0,4: nobody used it above)
        self.assertFalse(self.decide(key)[0])

    def test_the_other_checks_of_a_plain_answer_on_the_phone(self):
        for n, (kw, expect) in enumerate((
                (dict(confidence=0.84), False),                               # below the threshold
                (dict(confidence=0.85), True),
                (dict(model='other/model', confidence=0.99), False),          # a model that is not listed
                (dict(handling='do not touch', confidence=0.99), False),      # a plain rune is played as normal
                (dict(handling='unknown', confidence=0.99), False),
                (dict(base='unknown', confidence=0.99), False))):             # no rune colour
            args = dict(kw)
            base = args.pop('base', 'fire')
            key = self.judged(0, 0, base, ['normal'], **args)            # the same cell again: a new answer replaces the old one
            with self.subTest(case=kw):
                self.assertEqual(self.decide(key)[0], expect)
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.99, status='wrong')   # the user called it wrong: never counts
        self.assertFalse(self.covered(0, 0, **PHONE))

    def test_every_use_on_the_phone_is_printed_logged_listed_and_flagged(self):
        import status
        import turn
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.97)
        folder = self.run / 'turn-loop-abc'                                       # turn.py: the output folder of the turn holds the reference frame
        folder.mkdir()
        (folder / 'ref.png').write_bytes(self.PNG)
        with env(**PHONE, TOS_JUDGE_RUN=str(self.run), TOS_JUDGE_TURN='turn-loop-abc'):
            pre = special_cells.PreTouch(folder / 'ref.png', review=self.review)
            rules, err = silent(pre._rules)
            _, err = silent(rules.covered, cv2.imencode('.png', self.tiles[0])[1].tobytes())
            self.assertIn('PROVISIONAL judge answer used (phone)', err)
            self.assertTrue(any('PROVISIONAL judge answer' in n and '(phone)' in n for n in pre.notes), pre.notes)     # drag.py writes pre.notes to actions.log
            use, = judge_store.uses(self.review, key)
            self.assertEqual((use['device_class'], use['run'], use['turn']), ('phone', str(folder), 'ref.png'))        # the pre-touch of drag.py names the reference frame
            import board_answers
            with patch.object(board_answers, 'review_dir', lambda review=None: self.review):
                self.assertEqual(turn.judge_uses_this_turn(), 1)
                judge_store.log_use(self.review, judge_store.load(self.review)[key], 'phone', 'rule b of the same turn')   # board_answers.match: run and turn from the environment
                self.assertEqual(turn.judge_uses_this_turn(), 2)
        with env(**PHONE):
            self.assertEqual(turn.judge_uses_this_turn(), 0)                    # no run in the environment: not a turn of turn.py
        self.assertIn('judge_used=1', status.line(status.UNKNOWN, judge=1))
        self.assertNotIn('judge_used', status.line(status.UNKNOWN))
        self.assertNotIn('judge_used', status.line(status.UNKNOWN, judge=0))
        described = [judge_store.describe(self.review, r) for r in judge_store.pending(self.review)]
        self.assertEqual([(d['key'], d['uses']) for d in described], [(key, 2)])        # judge.py pending: the answer and the number of moves that used it
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            judge.main(['pending', '--review', str(self.review)])
        self.assertEqual(json.loads(out.getvalue())[0]['uses'], 2)
        pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[key]['time'])
        self.assertEqual([(f['key'], f['turn'], f['device_class']) for f in judge_store.flagged(self.review)], [(key, 'ref.png', 'phone'), (key, 'turn-loop-abc', 'phone')])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            judge.main(['flagged', '--review', str(self.review)])
        self.assertEqual(sorted(f['turn'] for f in json.loads(out.getvalue())), ['ref.png', 'turn-loop-abc'])                # judge.py flagged: the move to look at

    def test_board_answers_of_the_turn_count_a_plain_judge_answer_on_the_phone(self):
        import board_answers
        self.judged(0, 0, 'fire', ['normal'], confidence=0.9)
        self.judged(1, 0, 'water', ['normal'], confidence=0.9)                # tile 1 is light: the colour check refuses it
        board = [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]
        similar = lambda live, saved, bottom=False: True
        with env(**PHONE):
            found, err = silent(board_answers.recent, self.review, board=board, similar=similar)
        self.assertEqual([(a['col'], a['row'], a['colour'], a['device_class']) for a in found], [(0, 0, 'Fire', 'phone')])
        said, err = silent(board_answers.match, found, board[0], 0, 0, 'Fire', similar)
        self.assertIn('PROVISIONAL judge answer', said[0])

    def test_the_ask_flow_on_the_phone_counts_only_the_right_colour(self):
        keys = [self.ask(0, 0), self.ask(1, 0)]
        with patch.object(judge, 'default_cache', lambda review: self.tmp / 'cache'), env(**PHONE):
            got, err = silent(ask_user.judge_all, self.review, keys[:1], runner=FakeJudge(default=reply('fire', confidence=0.9)))
            self.assertEqual([(a['base'], a['policy']['counts'], a['policy']['device_class']) for a in got], [('fire', True, 'phone')])
            got, err = silent(ask_user.judge_all, self.review, keys[1:], runner=FakeJudge(default=reply('fire', confidence=0.99)))      # tile 1 is light
            self.assertIsNone(got)
            self.assertIn('the judge says fire but the reader sees light', err)
            self.assertIn(keys[1], [r['key'] for r in judge_store.pending(self.review)])

    def test_a_decision_a_card_and_a_text_question_still_wait_for_the_user_on_the_phone(self):
        out, err = io.StringIO(), io.StringIO()
        runner = FakeJudge()
        with env(**PHONE), contextlib.redirect_stderr(err):
            code = ask_user.main([str(self.run), '0,0', '--question', 'Which colour?', '--wait', '--timeout', '1', '--poll', '0.2', '--review', str(self.review)],
                                 out=out, judge_runner=runner)
        self.assertEqual((code, runner.calls), (2, []))

    def test_the_emulator_and_the_fake_phone_are_unchanged(self):
        n = 0
        for state, handling in (('enhanced', ORDINARY), ('sticky', 'do not touch'), ('iced', 'must clear'), ('position', ORDINARY)):
            self.judged(n, 2, 'fire', [state], handling, confidence=0.9)
            for environment in (EMULATOR, FAKE):
                self.assertTrue(self.covered(n, 2, **environment), (state, environment))
            n += 1
        self.judged(0, 3, 'water', ['normal'], confidence=0.9)               # a colour the reader does not see: counts on emulator and fake (no colour check there)
        for environment in (EMULATOR, FAKE):
            self.assertTrue(self.covered(0, 3, **environment))

    def test_the_colour_reader_agrees_with_marks_on_real_frames(self):
        import cell_colour
        import marks
        import test_kinds_62 as K
        agree = 0
        for name in ('w2', 'w4', 'w6', 'w7', 'w8', 'w9', 'w11'):
            frame = K.frame_of(name)
            if frame.shape != (1170, 540, 3):
                continue
            board = frame[620:620 + 450]
            for y in range(5):
                for x in range(6):
                    seen = cell_colour.colour_of(board[90 * y:90 * (y + 1), 90 * x:90 * (x + 1)])
                    base = marks.base_colour(frame, x, y)
                    if seen and base:
                        self.assertEqual(seen, base.lower(), (name, x, y))
                        agree += 1
        self.assertGreater(agree, 100)
        self.assertIsNone(cell_colour.colour_of(None))
        self.assertIsNone(cell_colour.colour_of(np.zeros((90, 90), np.uint8)))
        self.assertIsNone(cell_colour.colour_of(np.zeros((90, 60, 3), np.uint8)))
        self.assertIsNone(cell_colour.colour_of(np.full((90, 90, 3), 128, np.uint8)))


class SecondCapture(Coloured):
    def second_frame(self, name='run2'):
        """Another capture of the unchanged board: one other cell differs (another frame hash, so another item); cell 0,0 has the same pixels."""
        run = self.tmp / name
        run.mkdir()
        board = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        list(cells(board))[29][:] = (200, 10, 10) if name == 'run2' else (10, 200, 10) if name.startswith('cap') else (10, 10, 200)
        cv2.imwrite(str(run / 'ref.png'), board)
        return run

    def board(self):
        return [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]


class Round2(SecondCapture):
    """Review 79 round 1, M1 and M2: the user's verdict settles the RUNE, not one capture of it. Phone class, strict refusals."""

    SIMILAR = staticmethod(lambda live, saved, bottom=False: True)

    def recent(self, **environment):
        import board_answers
        with env(**(environment or PHONE)):
            return silent(board_answers.recent, self.review, board=self.board(), similar=self.SIMILAR)

    def test_a_later_user_answer_of_any_kind_for_the_same_rune_beats_the_older_judge_answer(self):
        answers = (('fire', ['frozen'], MOVABLE), ('fire', ['sticky'], 'do not touch'), ('fire', ['enhanced'], 'do not touch'),
                   ('unknown', ['hidden'], 'unknown'), ('fire', ['normal'], 'unknown'), ('water', ['normal'], ORDINARY))
        for n, (base, states, handling) in enumerate(answers):
            with self.subTest(answer=(base, states, handling)):
                review = self.review = self.tmp / f'review{n}'
                self.keys = {}
                self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
                found, _ = self.recent()
                self.assertEqual([(a['colour'], a['provisional'] is not None) for a in found], [('Fire', True)])      # before: the judge answer counts
                run2 = self.second_frame(f'cap{n}')
                _, keys = ask_user.ask(run2, ['0,0'], review=review)
                with patch.object(judge_store, 'reconcile', lambda *a, **k: None):   # the older record stays provisional: the READER must refuse it by itself
                    q.human_label(review, keys[0], dict(base=base, state=states, handling=handling))
                self.assertEqual(judge_store.load(review)[self.keys[(0, 0)]]['status'], 'provisional')
                found, err = self.recent()
                self.assertEqual([a for a in found if a['provisional']], [], err)                                    # after: no provisional answer, rule b has none
                if (base, states, handling) != ('water', ['normal'], ORDINARY):
                    self.assertEqual(found, [])                                                                       # nothing at all: the turn stops as before
                self.assertIn('dropped', err)
                with env(**PHONE):
                    self.assertEqual(judge_store.provisional_entries(review, list(q.sheet(review).items()), judge_store.current(review)[0]), [])

    def test_a_held_user_answer_on_the_second_capture_also_blocks_the_judge_answer(self):
        self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        with patch.object(judge_store, 'reconcile', lambda *a, **k: None):
            q.human_label(self.review, keys[0], dict(base='fire', state=['frozen'], handling=MOVABLE))
        with patch.object(ks, 'is_held', lambda line: True):
            found, err = self.recent()
            self.assertEqual(found, [])
            self.assertFalse(self.covered(0, 0, **PHONE))
        self.assertEqual(judge_store.uses(self.review), [])

    def test_the_time_decides_an_old_user_answer_for_another_cell_does_not_remove_it(self):
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['3,3'], review=self.review)                     # another cell: says nothing about 0,0
        q.human_label(self.review, keys[0], dict(base='water', state=['normal'], handling=ORDINARY))
        self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        found, _ = self.recent()
        self.assertEqual([(a['col'], a['row']) for a in found if a['provisional']], [(0, 0)])
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)                     # the same cell, answered NOW (later than the judge): it decides
        q.human_label(self.review, keys[0], dict(base='fire', state=['normal'], handling=ORDINARY))
        found, _ = self.recent()
        self.assertEqual([a['provisional'] for a in found if (a['col'], a['row']) == (0, 0)], [None])

    def test_wrong_for_one_record_stops_the_sibling_record_with_the_same_pixels_and_flags_its_uses(self):
        key1 = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        key2 = keys[0]
        judge_store.put(self.review, judge_store.make_record(key2, MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='again')))
        self.assertEqual(len(judge_store.usable(self.review, judge_policy.load(), 'phone')), 2)           # both count before the verdict
        for key in (key1, key2):
            judge_store.log_use(self.review, judge_store.load(self.review)[key], 'phone', 'a move of the test', dict(run='RUN-X', turn=f'turn-{key[:4]}'))
        pane_answer.confirm(key2, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[key2]['time'])
        records = judge_store.load(self.review)
        self.assertEqual((records[key1]['status'], records[key2]['status']), ('wrong', 'wrong'))
        self.assertEqual(sorted(f['key'] for f in judge_store.flagged(self.review)), sorted([key1, key2]))        # the uses of BOTH are listed
        found, _ = self.recent()
        self.assertEqual(found, [])
        self.assertFalse(self.covered(0, 0, **PHONE))
        self.assertFalse(self.covered(0, 0, **EMULATOR))
        self.assertEqual(judge_store.pending(self.review), [])

    def test_a_provisional_record_is_left_out_when_a_wrong_record_with_the_same_pixels_and_answer_exists(self):
        key1 = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        judge_store.put(self.review, judge_store.make_record(keys[0], MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='again')))
        judge_store.set_status(self.review, keys[0], 'wrong')                          # only the status of one record (no sibling pass)
        self.assertEqual(judge_store.usable(self.review, judge_policy.load(), 'phone'), [])
        self.assertEqual(judge_store.load(self.review)[key1]['status'], 'provisional')
        self.assertFalse(self.covered(0, 0, **PHONE))

    def test_a_sibling_with_another_answer_stays(self):
        key1 = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        judge_store.put(self.review, judge_store.make_record(keys[0], MODEL, dict(base='fire', states=['enhanced'], handling=ORDINARY, confidence=0.95, reason='x')))
        pane_answer.confirm(keys[0], 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[keys[0]]['time'])
        self.assertEqual(judge_store.load(self.review)[key1]['status'], 'provisional')

    def test_the_user_answering_another_item_settles_the_sibling_record_with_another_answer(self):
        key1 = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        q.human_label(self.review, keys[0], dict(base='fire', state=['frozen'], handling=MOVABLE))
        self.assertEqual(judge_store.load(self.review)[key1]['status'], 'wrong')


if __name__ == '__main__':
    unittest.main()
