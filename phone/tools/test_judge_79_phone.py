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
        yy, xx = np.mgrid[:180, :180]
        disc = np.hypot(yy - 90, xx - 90) <= 62                     # a plain rune: a coloured disc on a dark ground (a solid cell would look like a mark)
        for n, tile in enumerate(cells(board)):
            hsv = np.zeros((180, 180, 3), np.uint8)
            hsv[..., 0] = HUES[cls.ORDER[n % 6]]
            hsv[..., 1] = 200
            hsv[..., 2] = 150 + n
            colour = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
            tile[:] = 40
            tile[disc] = colour[disc]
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
    """Captures of the board of `Coloured` (work order 79 round 4). SAME board = the other cells differ only a little (inside the tolerance of the
    unchanged-board test of work order 57), the cell in question gets other pixels. NEW board = every other cell changed, the cell in question keeps its
    pixels EXACTLY (equal pixels of the cell on another board are another rune)."""

    def capture(self, name, folder=None, board='same', cell=(0, 0), delta=40):
        folder = folder or self.run
        folder.mkdir(parents=True, exist_ok=True)
        image = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        tiles = list(cells(image))
        mine = tiles[6 * cell[1] + cell[0]]
        if board == 'same':
            other = tiles[29 if cell != (5, 4) else 28]
            other[40:100, 40:100] = np.clip(other[40:100, 40:100].astype(int) + 10, 0, 255).astype(np.uint8)
            mine[40:100, 40:100] = np.clip(mine[40:100, 40:100].astype(int) + delta, 0, 255).astype(np.uint8)
        else:
            keep = mine.copy()
            for tile in tiles:
                tile[:] = np.roll(tile, 1 if board == 'new' else 2, axis=2)    # 'new' and 'new2' are two different new boards
            mine[:] = keep
        cv2.imwrite(str(folder / name), image)
        return name

    def second_frame(self, name='run2', board='same'):
        """A new run folder with `ref.png`: another capture of the board (or a new board)."""
        run = self.tmp / name
        self.capture('ref.png', run, board)
        return run

    def ask_on(self, name, cell='0,0', folder=None, **kw):
        _, keys = ask_user.ask(folder or self.run, [cell], image=name, review=self.review, **kw)
        return keys[0]

    def board(self):
        return [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]

    def user_answers(self, key, how):
        if how == 'text':
            meta = q.item(self.review, key)
            q.human_label(self.review, key, dict(answer='Yes, frozen', question_version=q.prompt_version(q.QuestionIndex(self.review).prompt(key, meta))))
        else:
            base, states, handling = {'sticky': ('fire', ['sticky'], 'do not touch'), 'frozen': ('fire', ['frozen'], MOVABLE),
                                      'enhanced': ('fire', ['enhanced'], 'do not touch'), 'held': ('fire', ['frozen'], MOVABLE),
                                      'normal': ('fire', ['normal'], ORDINARY), 'water': ('water', ['normal'], ORDINARY)}[how]
            q.human_label(self.review, key, dict(base=base, state=states, handling=handling))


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

    def test_wrong_for_one_record_stops_the_sibling_record_with_the_same_rune_and_flags_its_uses(self):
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

    def test_a_provisional_record_is_left_out_when_a_wrong_record_for_the_same_rune_exists(self):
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

    def test_the_user_answering_another_capture_settles_the_sibling_record_with_another_answer(self):
        key1 = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        run2 = self.second_frame()
        _, keys = ask_user.ask(run2, ['0,0'], review=self.review)
        q.human_label(self.review, keys[0], dict(base='fire', state=['frozen'], handling=MOVABLE))
        self.assertEqual(judge_store.load(self.review)[key1]['status'], 'wrong')


class Identity(SecondCapture):
    """Work order 79 round 4: ONE identity rule (judge_store.same_rune): the same cell AND the same board (the unchanged-board test of work order 57,
    the cell itself left out). Not the run folder, not the time, not equal pixels of the cell. The pixel test is the real one of turn.py."""

    def setUp(self):
        super().setUp()
        import turn
        self.similar = lambda live, saved, bottom=False: turn.answer_pixels(live, saved, bottom)

    def recent(self, board=None, **environment):
        import board_answers
        with env(**(environment or PHONE)):
            return silent(board_answers.recent, self.review, board=board or self.board(), similar=self.similar)

    def live(self, name):
        """The 30 cells (90x90) of the saved capture NAME: what the turn sees when the board on the phone is that one."""
        return [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in cells(cv2.imread(str(self.run / name)))]

    def judge_on(self, name, base='fire', folder=None, cell='0,0', states=('normal',), confidence=0.95):
        key = self.ask_on(name, cell, folder)
        judge_store.put(self.review, judge_store.make_record(key, MODEL, dict(base=base, states=list(states), handling=ORDINARY, confidence=confidence, reason='t')))
        return key

    # ---- the rule itself
    def test_two_captures_of_one_board_with_other_pixels_are_the_same_rune_in_any_run_folder(self):
        first = self.ask_on(self.capture('a.png', delta=0))
        for folder in (self.run, self.tmp / 'other-run'):
            second = self.ask_on(self.capture('b.png', folder, delta=45), folder=folder)
            self.assertNotEqual(q.item(self.review, first)['crop_hash'], q.item(self.review, second)['crop_hash'])
            self.assertTrue(judge_store.same_rune(self.review, first, second))
            self.assertTrue(judge_store.same_rune(self.review, second, first))

    def test_a_new_board_in_the_same_run_folder_is_another_rune_even_with_equal_pixels_in_the_cell(self):
        first = self.ask_on(self.capture('a.png', delta=0))
        second = self.ask_on(self.capture('new.png', board='new'))
        self.assertEqual(q.item(self.review, first)['crop_hash'], q.item(self.review, second)['crop_hash'])          # equal pixels of the cell
        self.assertFalse(judge_store.same_rune(self.review, first, second))
        self.assertFalse(judge_store.same_rune(self.review, second, first))
        self.assertTrue(judge_store.same_rune(self.review, first, first))

    def test_another_cell_of_the_same_board_is_another_rune(self):
        first = self.ask_on(self.capture('a.png', delta=0), '0,0')
        second = self.ask_on('a.png', '1,0')
        self.assertFalse(judge_store.same_rune(self.review, first, second))

    def test_a_frame_that_cannot_be_read_refuses_and_settles_nothing(self):
        first = self.ask_on(self.capture('a.png'))
        second = self.ask_on(self.capture('b.png', delta=45))
        (self.run / 'b.png').unlink()
        self.assertFalse(judge_store.same_rune(self.review, first, second))                       # the settling side: no guess
        self.assertTrue(judge_store.same_rune(self.review, first, second, unreadable=True))       # the refusing side
        self.user_answers(first, 'sticky')
        self.assertIn('the user decides', judge_store.pixel_block(self.review, second))          # the judge stays out

    # ---- cases a to d of the review: a NEW board must stay apart
    def test_confirming_one_answer_does_not_settle_the_answers_of_other_boards(self):
        keys = []
        for n, (base, board) in enumerate((('fire', 'same'), ('water', 'new'), ('fire', 'new2'))):    # three different boards, one rune each at 0,0
            name = self.capture(f'board{n}.png', board=board, delta=0)
            keys.append(self.judge_on(name, base))
            judge_store.log_use(self.review, judge_store.load(self.review)[keys[-1]], 'phone', 'a move', dict(run='RUN-X', turn=f'turn-{n}'))
        pane_answer.confirm(keys[0], 'correct', self.review, self.tmp / 'data', False, judge_store.load(self.review)[keys[0]]['time'], 'terminal')
        records = judge_store.load(self.review)
        self.assertEqual(records[keys[0]]['status'], 'confirmed')
        self.assertEqual((records[keys[1]]['status'], records[keys[2]]['status']), ('provisional', 'provisional'))        # untouched
        self.assertEqual(judge_store.flagged(self.review), [])
        self.assertEqual(sorted(r['key'] for r in judge_store.pending(self.review)), sorted(keys[1:]))

    def test_a_form_answer_on_another_board_does_not_confirm_or_flag_an_older_answer(self):
        old = self.judge_on(self.capture('a.png'), 'fire')
        judge_store.log_use(self.review, judge_store.load(self.review)[old], 'phone', 'a move', dict(run='RUN-X', turn='turn-3'))
        for n, how in enumerate(('normal', 'water')):                       # the same colour, another colour
            new = self.ask_on(self.capture(f'new{n}.png', board='new'))
            self.user_answers(new, how)
            self.assertEqual(judge_store.load(self.review)[old]['status'], 'provisional', how)
        self.assertEqual(judge_store.flagged(self.review), [])

    def test_wrong_for_the_record_of_another_board_does_not_stop_this_one(self):
        old = self.judge_on(self.capture('a.png'), 'fire')
        new = self.judge_on(self.capture('new.png', board='new'), 'fire')
        pane_answer.confirm(new, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[new]['time'])
        self.assertEqual((judge_store.load(self.review)[old]['status'], judge_store.load(self.review)[new]['status']), ('provisional', 'wrong'))
        self.assertTrue(any(r['key'] == old for r, _ in judge_store.usable(self.review, judge_policy.load(), 'phone')))

    def test_the_judge_is_not_refused_at_a_position_after_a_user_row_on_another_board(self):
        first = self.ask_on(self.capture('a.png'))
        self.user_answers(first, 'sticky')
        new = self.ask_on(self.capture('new.png', board='new'))
        self.assertEqual(judge_store.pixel_block(self.review, new), '')
        runner = FakeJudge(default=reply('fire', confidence=0.95))
        result = judge.provisional_answer(self.review, new, MODEL, cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet)
        self.assertEqual(result['status'], 'provisional')
        self.assertEqual(len(runner.calls), 1)
        found, err = self.recent(self.live('new.png'))                      # the reader keeps the answer of the new board
        self.assertEqual([a['provisional'] is not None for a in found if (a['col'], a['row']) == (0, 0)], [True])

    # ---- the rule where it must hold: the same board
    def test_user_first_then_the_judge_on_another_capture_is_refused_for_every_kind_of_user_row(self):
        for n, how in enumerate(('sticky', 'frozen', 'enhanced', 'held', 'text')):
            with self.subTest(user=how):
                self.review = self.tmp / f'review{n}'
                self.keys = {}
                extra = dict(question='Is it frozen?') if how == 'text' else {}
                first = self.ask_on(self.capture(f'a{n}.png', delta=0), **extra)
                self.user_answers(first, how)
                second = self.ask_on(self.capture(f'b{n}.png', delta=20 + n))
                runner = FakeJudge(default=reply('fire', confidence=0.95))
                with patch.object(ks, 'is_held', lambda line: how == 'held'):
                    result = judge.provisional_answer(self.review, second, MODEL, cache=self.tmp / f'cache{n}', runner=runner, sheet_file=self.sheet)
                    self.assertEqual(result['status'], 'rejected', result)           # the ask side: no model call, the form stays
                    self.assertIn('the user decides', result['reason'])
                    self.assertEqual(runner.calls, [])
                    with self.assertRaises(judge_store.StoreError):
                        judge_store.put(self.review, judge_store.make_record(second, MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='x')))
                    with patch.object(judge_store, 'pixel_block', lambda *a, **k: ''):     # a record stored before the rule: the READER refuses it too
                        judge_store.put(self.review, judge_store.make_record(second, MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='x')))
                    found, err = self.recent()
                    self.assertEqual([a for a in found if a['provisional']], [], err)
                    self.assertIn('dropped', err)
                self.assertEqual(judge_store.uses(self.review), [])

    def test_a_record_judged_again_after_the_user_answer_does_not_count(self):
        first = self.judge_on(self.capture('a.png', delta=0))
        second = self.ask_on(self.capture('b.png', delta=45))
        self.user_answers(second, 'frozen')                                                 # the user answers the second capture: the first record is settled
        self.assertEqual(judge_store.load(self.review)[first]['status'], 'wrong')
        with patch.object(judge_store, 'pixel_block', lambda *a, **k: ''):                  # the same frame judged again: put refuses a settled item
            with self.assertRaises(judge_store.StoreError):
                judge_store.put(self.review, judge_store.make_record(first, MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='again')))
        self.assertEqual([a for a in self.recent()[0] if a['provisional']], [])

    def test_wrong_without_an_own_answer_stops_the_older_record_of_the_same_board(self):
        first = self.judge_on(self.capture('a.png', delta=0))
        second = self.judge_on(self.capture('b.png', delta=45))
        self.assertNotEqual(q.item(self.review, first)['crop_hash'], q.item(self.review, second)['crop_hash'])
        for key in (first, second):
            judge_store.log_use(self.review, judge_store.load(self.review)[key], 'phone', 'a move', dict(run='RUN-X', turn=f'turn-{key[:4]}'))
        pane_answer.confirm(second, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[second]['time'])
        records = judge_store.load(self.review)
        self.assertEqual((records[first]['status'], records[second]['status']), ('wrong', 'wrong'))
        self.assertEqual(sorted(f['key'] for f in judge_store.flagged(self.review)), sorted([first, second]))
        self.assertEqual(judge_store.pending(self.review), [])
        self.assertEqual([a for a in self.recent()[0] if a['provisional']], [])

    def test_a_wrong_record_of_the_same_board_keeps_the_same_answer_out_at_the_ask_side_and_in_usable(self):
        first = self.judge_on(self.capture('a.png', delta=0))
        judge_store.set_status(self.review, first, 'wrong')
        second = self.ask_on(self.capture('b.png', delta=45))
        record = judge_store.make_record(second, MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='again'))
        self.assertIn('wrong for the same rune', judge_store.pixel_block(self.review, second, record))             # the ask side
        with patch.object(judge_store, 'pixel_block', lambda *a, **k: ''):
            judge_store.put(self.review, record)
        self.assertEqual(judge_store.usable(self.review, judge_policy.load(), 'phone'), [])                         # the reader side
        other = judge_store.make_record(second, MODEL, dict(base='water', states=['normal'], handling=ORDINARY, confidence=0.95, reason='x'))
        self.assertEqual(judge_store.pixel_block(self.review, second, other), '')                                  # another answer is allowed

    def test_a_use_is_flagged_once_and_the_own_record_is_settled_first(self):
        first = self.judge_on(self.capture('a.png', delta=0))
        second = self.judge_on(self.capture('b.png', delta=45))
        for key in (first, second):
            judge_store.log_use(self.review, judge_store.load(self.review)[key], 'phone', 'a move', dict(run='RUN-X', turn=f'turn-{key[:4]}'))
        self.user_answers(second, 'frozen')
        self.assertEqual(sorted(f['key'] for f in judge_store.flagged(self.review)), sorted([first, second]))          # 2 uses: 2 lines, not 3
        judge_store.mark_wrong(self.review, first)                                                                     # again: nothing new is flagged
        judge_store.mark_wrong(self.review, second)
        self.assertEqual(len(judge_store.flagged(self.review)), 2)

    def test_the_same_answer_on_the_same_board_confirms_the_other_record_and_it_leaves_pending(self):
        first = self.judge_on(self.capture('a.png', delta=0))
        second = self.ask_on(self.capture('b.png', delta=45))
        q.human_label(self.review, second, dict(base='fire', state=['normal'], handling=ORDINARY))
        self.assertEqual(judge_store.load(self.review)[first]['status'], 'confirmed')
        self.assertEqual(judge_store.pending(self.review), [])

    def test_a_card_item_at_the_grid_position_does_not_drop_a_judge_answer(self):
        key = self.judge_on(self.capture('a.png'))
        rows = [('card-key', dict(who='user', source='user', label='Some Card', answer='', time='2026-01-01T00:00:00+00:00'))]
        real = q.item

        def item(review, k):
            return dict(kind='portraits', col=0, row=0, files={}, frame='x') if k == 'card-key' else real(review, k)
        with patch.object(q, 'item', item), patch.object(judge_store, 'user_row', lambda *a, **k: None):
            kept = judge_store.provisional_entries(self.review, rows, judge_store.usable(self.review, judge_policy.load(), 'phone'))
        self.assertEqual([k for k, _ in kept], [key])


class RealBoardCases:   # a mixin: the cases of review 79 round 4 M1 and round 5 M1 on real captures of one board
    """Review 79 round 4 M1 and round 5 M1: REAL phone captures of one board (fixtures/judge-boards, cropped to the board). The same rune on another capture
    must stop the judge and be settled by the user's verdict, although the pulsing or glowing runes fail the plain pixel test. Subclasses name the board."""

    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'judge-boards'
    NAMES = ()      # the captures of ONE board (fixtures)
    PLAIN = '0,0'   # a plain rune
    PULSE = '1,4'   # a cell that carries a mark or a pulsing rune on these captures

    def setUp(self):
        super().setUp()
        import shutil
        self.real = self.tmp / 'real-run'
        self.real.mkdir()
        for name in self.NAMES:
            shutil.copyfile(self.FIXTURES / name, self.real / name)

    def ask_real(self, name, cell, **kw):
        _, keys = ask_user.ask(self.real, [cell], image=name, review=self.review, **kw)
        return keys[0]

    def judge_real(self, name, cell=None, base='wood'):
        cell = cell or self.PLAIN
        key = self.ask_real(name, cell)
        judge_store.put(self.review, judge_store.make_record(key, MODEL, dict(base=base, states=['normal'], handling=ORDINARY, confidence=0.95, reason='t')))
        return key

    def answer(self, key, how):
        meta = q.item(self.review, key)
        if how == 'text':
            q.human_label(self.review, key, dict(answer='No. Do not use it.', question_version=q.prompt_version(q.QuestionIndex(self.review).prompt(key, meta))))
        else:
            base, states, handling = {'sticky': ('heart', ['sticky'], 'do not touch'), 'unknown': ('wood', ['normal'], 'unknown'),
                                      'normal-dnt': ('wood', ['normal'], 'do not touch'), 'held': ('wood', ['normal'], 'unknown')}[how]
            q.human_label(self.review, key, dict(base=base, state=states, handling=handling))

    def test_the_real_captures_are_one_board_and_the_pulsing_runes_do_not_matter(self):
        keys = [self.ask_real(n, self.PLAIN) for n in self.NAMES]
        for a in keys:
            for b in keys:
                self.assertTrue(judge_store.same_rune(self.review, a, b), (a[:6], b[:6]))
        sticky = [self.ask_real(n, self.PULSE) for n in (self.NAMES[0], self.NAMES[1])]
        self.assertTrue(judge_store.same_rune(self.review, sticky[0], sticky[1]))                  # the pulsing cell itself too (it is left out)
        self.assertFalse(judge_store.same_rune(self.review, keys[0], sticky[0]))                   # another cell

    def test_a_cell_of_a_new_board_is_not_the_same_rune_as_the_real_capture(self):
        old = self.ask_real(self.NAMES[0], self.PLAIN)
        board = cv2.imread(str(self.real / self.NAMES[0]))
        x, y = map(int, self.PLAIN.split(','))
        rows, cols = slice(620 + 90 * y, 710 + 90 * y), slice(90 * x, 90 * x + 90)
        keep = board[rows, cols].copy()
        board[:] = np.roll(board, 1, axis=2)
        board[rows, cols] = keep                                                                # another board, the pixels of the cell are equal
        cv2.imwrite(str(self.real / 'new-board.png'), board)
        new = self.ask_real('new-board.png', self.PLAIN)
        self.assertFalse(judge_store.same_rune(self.review, old, new))

    def test_case_a_the_user_answered_the_pulsing_cell_then_the_judge_on_the_next_capture_is_refused(self):
        first = self.ask_real(self.NAMES[0], self.PULSE)
        self.answer(first, 'sticky')
        second = self.ask_real(self.NAMES[1], self.PULSE)
        runner = FakeJudge(default=reply('heart', confidence=0.95))
        result = judge.provisional_answer(self.review, second, MODEL, cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet)
        self.assertEqual(result['status'], 'rejected', result)
        self.assertEqual(runner.calls, [])

    def test_case_b_a_plain_cell_with_a_user_row_that_withholds_the_permission(self):
        for n, how in enumerate(('unknown', 'normal-dnt', 'held', 'text')):
            with self.subTest(user=how):
                self.review = self.tmp / f'review{n}'
                extra = dict(question='Is it usable?') if how == 'text' else {}
                first = self.ask_real(self.NAMES[0], self.PLAIN, **extra)
                self.answer(first, how)
                second = self.ask_real(self.NAMES[1], self.PLAIN)
                runner = FakeJudge(default=reply('wood', confidence=0.95))
                with patch.object(ks, 'is_held', lambda line: how == 'held'):
                    result = judge.provisional_answer(self.review, second, MODEL, cache=self.tmp / f'cache{n}', runner=runner, sheet_file=self.sheet)
                self.assertEqual(result['status'], 'rejected', (how, result))
                self.assertEqual(runner.calls, [])

    def test_case_c_wrong_for_the_newer_record_stops_the_older_one_and_flags_both_uses(self):
        older = self.judge_real(self.NAMES[0])
        newer = self.judge_real(self.NAMES[1])
        for key in (older, newer):
            judge_store.log_use(self.review, judge_store.load(self.review)[key], 'phone', 'a move', dict(run='RUN-X', turn=f'turn-{key[:4]}'))
        pane_answer.confirm(newer, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[newer]['time'])
        records = judge_store.load(self.review)
        self.assertEqual((records[older]['status'], records[newer]['status']), ('wrong', 'wrong'))
        self.assertEqual(sorted(f['key'] for f in judge_store.flagged(self.review)), sorted([older, newer]))
        self.assertEqual(judge_store.pending(self.review), [])

    def test_case_d_the_user_answers_the_next_capture_and_the_older_judge_record_is_settled(self):
        older = self.judge_real(self.NAMES[0])
        judge_store.log_use(self.review, judge_store.load(self.review)[older], 'phone', 'a move', dict(run='RUN-X', turn='turn-1'))
        newer = self.ask_real(self.NAMES[1], self.PLAIN)
        self.answer(newer, 'sticky')
        self.assertEqual(judge_store.load(self.review)[older]['status'], 'wrong')
        self.assertEqual([f['key'] for f in judge_store.flagged(self.review)], [older])


class RealRelic(RealBoardCases, Coloured):
    """relic-run 138, 139, w2ref-up (2026-12-10): two pulsing sticky runes at 1,4 and 2,3."""
    NAMES = ('relic-138.png', 'relic-139.png', 'relic-w2ref-up.png')
    PLAIN, PULSE = '0,0', '1,4'

    def test_the_skip_is_what_the_marks_of_the_turn_name_and_the_floor_holds(self):
        skipped = judge_store.skipped_cells(self.FIXTURES / 'relic-138.png')
        self.assertTrue({(1, 4), (2, 3)} <= skipped)                                   # the two sticky runes (state_kinds)
        with patch.object(judge_store, 'skipped_cells', lambda path: frozenset((x, y) for y in range(5) for x in range(6) if (x + y) % 3)):   # 20 cells skipped, 10 left
            with self.assertRaises(ValueError):
                judge_store.same_board_frames(self.FIXTURES / 'relic-138.png', self.FIXTURES / 'relic-139.png', (0, 0))
        real = judge_store.skipped_cells
        with patch.object(judge_store, 'skipped_cells', lambda path: real(path) | {(0, 0), (1, 0)}):      # the first cells are skipped: another one is compared
            self.assertTrue(judge_store.same_board_frames(self.FIXTURES / 'relic-138.png', self.FIXTURES / 'relic-139.png', (2, 0)))
            self.assertFalse(judge_store.same_board_frames(self.FIXTURES / 'relic-138.png', self.FIXTURES / 'lock-v1.png', (2, 0)))


class RealLock(RealBoardCases, Coloured):
    """arena-t1 r-v1 and v2-now: one board, 8 locked Wood runes with the green lock glow (5 of them fail the pixel test, state_kinds names none)."""
    NAMES = ('lock-v1.png', 'lock-v2.png')
    PLAIN, PULSE = '1,0', '2,1'

    def test_the_locked_runes_are_in_the_skip_of_the_turn(self):
        self.assertGreaterEqual(len(judge_store.skipped_cells(self.FIXTURES / 'lock-v1.png')), 8)


class RealGoEnd(RealBoardCases, Coloured):
    """sat-1212 096, 097, 098 (the phone session of 2026-12-12): one board with GO at 5,2 and END at 1,3, whose sparks spill into the neighbours."""
    NAMES = ('goend-096.png', 'goend-097.png', 'goend-098.png')
    PLAIN, PULSE = '5,1', '1,2'

    def test_go_end_and_their_neighbours_are_in_the_skip(self):
        skipped = judge_store.skipped_cells(self.FIXTURES / 'goend-097.png')
        self.assertTrue({(5, 2), (1, 3), (5, 1), (4, 2), (1, 2), (0, 3), (2, 3), (1, 4)} <= skipped)


class CacheRule(SecondCapture):
    """Review 79 round 4 M2 (review 76 round 2 M1 restored): the judge cache is keyed by the crop pixels, so an input that the user rejected or answered
    is not answered by the judge again, on any board. Refusing side only; nothing is settled by equal pixels."""

    def other_cell_changed_completely(self, name='cap2'):
        """The helper of review 76: one OTHER cell differs completely (another board for the identity rule), the cell 0,0 has the same pixels."""
        run = self.tmp / name
        run.mkdir()
        board = cv2.imdecode(np.frombuffer(self.PNG, np.uint8), cv2.IMREAD_COLOR)
        list(cells(board))[29][:] = (200, 10, 10)
        cv2.imwrite(str(run / 'ref.png'), board)
        return run

    def test_a_rejected_answer_does_not_come_back_from_the_cache_on_a_changed_board(self):
        runner = FakeJudge(default=reply('fire', confidence=0.97))
        cache = self.tmp / 'cache'
        key, result, record = self.provisional(runner)
        pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[key]['time'])
        for name, run in (('one other cell', self.other_cell_changed_completely()), ('whole new board', self.second_frame('whole', board='new'))):
            with self.subTest(board=name):
                _, keys = ask_user.ask(run, ['0,0'], review=self.review)
                self.assertFalse(judge_store.same_rune(self.review, key, keys[0]))            # another board for the identity rule
                result = judge.provisional_answer(self.review, keys[0], MODEL, cache=cache, runner=runner, sheet_file=self.sheet)
                self.assertEqual(result['status'], 'rejected', result)
                self.assertIn('wrong for the same rune or the same pixels', result['reason'])
                self.assertEqual(len(runner.calls), 1)                                         # the cache answered, nothing was stored
                self.assertNotIn(keys[0], judge_store.load(self.review))
                with env(**PHONE):
                    answers, err = silent(ask_user.judge_all, self.review, keys, runner=runner, cache=cache)
                self.assertIsNone(answers)

    def test_a_stored_record_for_the_rejected_pixels_is_not_usable_on_the_phone(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        judge_store.set_status(self.review, key, 'wrong')
        run = self.other_cell_changed_completely()
        _, keys = ask_user.ask(run, ['0,0'], review=self.review)
        with patch.object(judge_store, 'pixel_block', lambda *a, **k: ''):                    # a record stored before the rule
            judge_store.put(self.review, judge_store.make_record(keys[0], MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='again')))
        self.assertEqual(judge_store.usable(self.review, judge_policy.load(), 'phone'), [])
        self.assertEqual(judge_store.usable(self.review, judge_policy.load(), 'emulator'), [])
        # another answer for the same pixels is allowed
        judge_store.put(self.review, judge_store.make_record(keys[0], MODEL, dict(base='water', states=['normal'], handling=ORDINARY, confidence=0.95, reason='x')))
        self.assertEqual(len(judge_store.usable(self.review, judge_policy.load(), 'emulator')), 1)

    def test_the_user_answered_these_pixels_as_sticky_then_the_judge_is_refused_on_a_changed_board_and_the_reader_drops_it(self):
        first = self.ask(0, 0)
        q.human_label(self.review, first, dict(base='fire', state=['sticky'], handling='do not touch'))
        run = self.other_cell_changed_completely()
        _, keys = ask_user.ask(run, ['0,0'], review=self.review)
        self.assertFalse(judge_store.same_rune(self.review, first, keys[0]))
        self.assertIn('answered the same pixels', judge_store.pixel_block(self.review, keys[0]))
        runner = FakeJudge(default=reply('fire', confidence=0.95))
        result = judge.provisional_answer(self.review, keys[0], MODEL, cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet)
        self.assertEqual((result['status'], runner.calls), ('rejected', []))
        with patch.object(judge_store, 'pixel_block', lambda *a, **k: ''):
            judge_store.put(self.review, judge_store.make_record(keys[0], MODEL, dict(base='fire', states=['normal'], handling=ORDINARY, confidence=0.95, reason='x')))
        import board_answers
        with env(**PHONE):
            found, err = silent(board_answers.recent, self.review, board=self.board(), similar=lambda live, saved, bottom=False: True)
        self.assertEqual([a for a in found if a['provisional']], [], err)
        self.assertIn('dropped', err)

    def test_other_pixels_on_a_new_board_are_not_refused(self):
        first = self.ask(0, 0)
        q.human_label(self.review, first, dict(base='fire', state=['sticky'], handling='do not touch'))
        run = self.second_frame('whole', board='new')
        board = cv2.imread(str(run / 'ref.png'))
        list(cells(board))[0][40:100, 40:100] = 90                                          # the cell has other pixels on the new board
        cv2.imwrite(str(run / 'ref.png'), board)
        _, keys = ask_user.ask(run, ['0,0'], review=self.review)
        self.assertNotEqual(q.item(self.review, first)['crop_hash'], q.item(self.review, keys[0])['crop_hash'])
        self.assertEqual(judge_store.pixel_block(self.review, keys[0]), '')


class FramesThatChanged(SecondCapture):
    """Review 79 round 4 L1, L2, L4."""

    def test_a_second_frame_that_is_no_picture_refuses_in_both_orders(self):
        first = self.ask_on(self.capture('a.png'))
        second = self.ask_on(self.capture('b.png', delta=45))
        for broken, label in ((b'not a picture', 'bytes'), (None, 'small')):
            with self.subTest(frame=label):
                path = self.run / 'b.png'
                if broken is None:
                    cv2.imwrite(str(path), np.zeros((100, 100, 3), np.uint8))
                else:
                    path.write_bytes(broken)
                for a, b in ((first, second), (second, first)):
                    self.assertFalse(judge_store.same_rune(self.review, a, b))
                    self.assertTrue(judge_store.same_rune(self.review, a, b, unreadable=True))
                self.capture('b.png', delta=45)

    def test_a_capture_written_over_the_same_file_name_is_not_taken_for_the_frame_of_the_question(self):
        old = self.ask_on(self.capture('ref2.png', delta=0))
        new = self.ask_on(self.capture('ref3.png', delta=45))
        self.assertTrue(judge_store.same_rune(self.review, old, new))
        self.capture('ref2.png', board='new')                                               # the file of the old question now shows another board
        self.assertFalse(judge_store.same_rune(self.review, old, new))                      # nothing is settled on it
        self.assertTrue(judge_store.same_rune(self.review, old, new, unreadable=True))      # and the judge stays out

    def test_the_cell_in_question_may_differ_completely_on_the_other_capture(self):
        first = self.ask_on(self.capture('a.png', delta=0))
        board = cv2.imread(str(self.run / 'a.png'))
        list(cells(board))[0][:] = (30, 200, 30)                                            # the answered cell changed completely
        cv2.imwrite(str(self.run / 'b.png'), board)
        second = self.ask_on('b.png')
        self.assertTrue(judge_store.same_rune(self.review, first, second))                  # the cell itself is left out of the board test
        board = cv2.imread(str(self.run / 'a.png'))
        list(cells(board))[7][:] = (30, 200, 30)                                            # ANOTHER cell changed completely: another board
        cv2.imwrite(str(self.run / 'c.png'), board)
        third = self.ask_on('c.png')
        self.assertFalse(judge_store.same_rune(self.review, first, third))


class SkipFromPictureReadersOnly(Coloured):
    """Review 79 round 6 M1: the same-board test must read pixels only. It once called turn.mark_info, whose answer checks read the judge store, which
    calls the board test again (181 s for one read, 60 false use lines). The skip is built from marks.analyse and state_kinds.recognise alone."""

    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'judge-boards'
    BOARDS = ('relic-138.png', 'lock-v1.png', 'goend-097.png', 'brackets-w1.png', 'brackets-p01.png', 'iced-fz01.png', 'iced-p0.png')

    def test_the_skip_covers_what_turn_mark_info_skips_on_the_saved_frames(self):
        import turn
        for name in self.BOARDS:
            with self.subTest(frame=name):
                image = cv2.imread(str(self.FIXTURES / name))
                with patch.object(turn, 'require_answered', lambda state, cells: None):      # the answers are not the question here: only WHERE the marks are
                    try:
                        marked = turn.mark_info(image)
                    except turn.Stop as stop:
                        self.skipTest(f'mark_info stops on {name}: {stop}')
                wanted = set(marked['exempt']) | set(marked['plain']) | set(marked['soft'])
                self.assertTrue(wanted <= judge_store.skipped_cells(self.FIXTURES / name), (name, sorted(wanted - judge_store.skipped_cells(self.FIXTURES / name))))
        self.assertTrue({(0, 4), (5, 4)} <= judge_store.skipped_cells(self.FIXTURES / 'brackets-w1.png'))     # the position brackets
        self.assertTrue({(4, 0), (1, 1)} <= judge_store.skipped_cells(self.FIXTURES / 'iced-fz01.png'))       # the iced runes

    def second_capture(self, src, dst, cell):
        """Another capture of the same board: a patch of the cell (a skipped cell: bracket or iced) gets other pixels."""
        image = cv2.imread(str(self.FIXTURES / src))
        x, y = cell
        patch_ = image[620 + 90 * y + 30:620 + 90 * y + 60, 90 * x + 30:90 * x + 60]
        patch_[:] = np.clip(patch_.astype(int) + 25, 0, 255).astype(np.uint8)
        cv2.imwrite(str(dst), image)

    def test_the_board_test_never_reads_an_answer_or_the_judge_store(self):
        import special_cells
        import turn

        def boom(*a, **k):
            raise AssertionError('the board test read an answer store')
        run = self.tmp / 'run-b'
        run.mkdir()
        import shutil
        for name in ('brackets-p01.png', 'iced-fz01.png', 'iced-p0.png'):
            shutil.copyfile(self.FIXTURES / name, run / name)
        self.second_capture('brackets-p01.png', run / 'brackets-p01b.png', (0, 4))
        keys = {}
        for name in ('brackets-p01.png', 'brackets-p01b.png'):
            _, k = ask_user.ask(run, ['0,4'], image=name, review=self.review)
            keys[name] = k[0]
        judge_store._SKIPS.clear()
        judge_store._BOARDS.clear()
        with patch.object(judge_store, 'current', boom), patch.object(ks, 'KnownStates', boom), patch.object(special_cells, 'PreTouch', boom),                 patch.object(turn, 'mark_info', boom), patch.object(turn, 'require_answered', boom),                 patch.object(special_cells, 'position_answered', boom), patch.object(special_cells, 'iced_answered', boom):
            self.assertTrue(judge_store.same_board_frames(run / 'brackets-p01.png', run / 'brackets-p01b.png', (0, 4)))
            self.assertTrue(judge_store.same_rune(self.review, keys['brackets-p01.png'], keys['brackets-p01b.png']))
            self.assertFalse(judge_store.same_board_frames(run / 'iced-fz01.png', run / 'iced-p0.png', (0, 0)))   # two different iced boards

    def loop_case(self, name_a, name_b, cell, answer, same_board):
        import marks
        run = self.tmp / f'run-{name_a}-{name_b}'
        run.mkdir()
        import shutil
        shutil.copyfile(self.FIXTURES / name_a, run / name_a)
        if same_board:
            self.second_capture(name_a, run / name_b, tuple(map(int, cell.split(','))))
        else:
            shutil.copyfile(self.FIXTURES / name_b, run / name_b)
        first = ask_user.ask(run, [cell], image=name_a, review=self.review)[1][0]
        second = ask_user.ask(run, [cell], image=name_b, review=self.review)[1][0]
        judge_store.put(self.review, judge_store.make_record(first, MODEL, answer))
        judge_store.set_status(self.review, first, 'wrong')
        with patch.object(judge_store, 'pixel_block', lambda *a, **k: ''):                      # a record stored before the rule
            judge_store.put(self.review, judge_store.make_record(second, MODEL, answer))
        real = marks.analyse
        out = {}
        for klass in ('emulator', 'phone'):
            calls = []
            judge_store._SKIPS.clear()
            judge_store._BOARDS.clear()
            with patch.object(marks, 'analyse', lambda frame: calls.append(1) or real(frame)), env(**(EMULATOR if klass == 'emulator' else PHONE)):
                usable, err = silent(judge_store.current, self.review)
            self.assertLessEqual(len(calls), 2, (klass, len(calls)))                              # once per frame, no recursion
            self.assertEqual(judge_store.uses(self.review), [], klass)                           # a read of the store is no move: no use line
            self.assertNotIn('PROVISIONAL judge answer used', err)
            out[klass] = usable[0]
        return out

    def test_a_wrong_and_a_provisional_record_on_bracket_frames_finish_without_recursion_and_without_use_lines(self):
        answer = dict(base='wood', states=['position'], handling=ORDINARY, confidence=0.95, reason='t')
        out = self.loop_case('brackets-p01.png', 'brackets-p01b.png', '0,4', answer, same_board=True)
        self.assertEqual(out['emulator'], [])                                                   # the same rune, rejected: nothing counts
        self.assertEqual(out['phone'], [])

    def test_the_same_on_two_different_bracket_boards(self):
        answer = dict(base='wood', states=['position'], handling=ORDINARY, confidence=0.95, reason='t')
        out = self.loop_case('brackets-w1.png', 'brackets-p01.png', '0,4', answer, same_board=False)
        self.assertEqual(len(out['emulator']), 1)                                               # another board: the answer is not covered by the verdict
        self.assertEqual(out['phone'], [])                                                      # position never counts on a phone

    def test_the_same_with_iced_frames(self):
        answer = dict(base='light', states=['iced'], handling='must clear', confidence=0.95, reason='t')
        same = self.loop_case('iced-fz01.png', 'iced-fz01b.png', '4,0', answer, same_board=True)
        self.assertEqual(same['emulator'], [])
        self.review = self.tmp / 'review-other'
        other = self.loop_case('iced-fz01.png', 'iced-p0.png', '4,0', answer, same_board=False)
        self.assertEqual(len(other['emulator']), 1)


if __name__ == '__main__':
    unittest.main()
