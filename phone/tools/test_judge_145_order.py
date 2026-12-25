"""Work order 145 (issue #123), second file (the first is test_judge_145_app.py: the record, the policy entry, what counts, the scope).

Here: real captures of one board with the real pixel test of rule b; the order of the sources (the app replaces the judge, the user wins over both, `wrong` and
`confirmed` are final); withdraw_app; the confirm on the PC (the remark names the app, the session folder, the frame and the cell; the views say "app"), and
that a record of the app never reaches learn, labelled or an exemplar before that confirm. Temp review folders only: no phone, no model call, no service.
The entry of the app ships CLOSED. The tests here run with a temp copy of the policy in which it is open (App.setUp), because the order of the sources, the
uses and the trace of a withdraw can only be seen where an answer counts. The closed state is pinned in the first file.
"""
import io
import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import judge
import judge_store
import known_states as ks
import labelled
import learn
import pane_answer
import review_queue as q
import review_ui as ui
from test_judge import FakeJudge, Tty, env, silent, reply, EMULATOR, FAKE, PHONE, MODEL, ORDINARY
from test_judge_79_phone import SecondCapture
from test_judge_145_app import App, SESSION, FRAME, board_answers, special_cells
from rune_data import cells, frame


class RealBoard(App):
    """Real phone captures of ONE board (fixtures/judge-boards: relic-run 138 and 139, 2026-12-10) with the real pixel test of rule b (turn.answer_pixels):
    the answer of the app counts for its cell while the board is unchanged, and not on another board (its saved crop has the same pixels there)."""

    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'judge-boards'

    def test_the_answer_counts_on_another_capture_of_its_board_and_not_on_a_new_board(self):
        import turn
        real = self.tmp / 'real-run'
        real.mkdir()
        for name in ('relic-138.png', 'relic-139.png'):
            shutil.copyfile(self.FIXTURES / name, real / name)
        _, keys = ask_user.ask(real, ['0,0'], image='relic-138.png', review=self.review)
        judge_store.put(self.review, judge_store.make_app_record(keys[0], dict(base='wood', states=['normal'], handling=ORDINARY), SESSION, 'relic-138', '0,0'))
        similar = lambda live, saved, bottom=False: turn.answer_pixels(live, saved, bottom)

        skip = set(judge_store.skipped_cells(real / 'relic-138.png')) | set(judge_store.skipped_cells(real / 'relic-139.png'))   # the two pulsing sticky runes
        self.assertNotIn((0, 0), skip)
        self.assertLessEqual(len(skip), 6)

        def rule_b(path):
            board = [cv2.resize(c, (90, 90), interpolation=cv2.INTER_AREA) for c in cells(frame(Path(path), True))]
            with env(**PHONE):
                found, _ = silent(board_answers.recent, self.review, board=board, similar=similar, skip=skip)
                said, _ = silent(board_answers.match, found, board[0], 0, 0, 'Wood', lambda cell, small: turn.answer_pixels(cell, small, False))
            return [(a['col'], a['row'], a['colour'], a['provisional']['who']) for a in found], said
        for name in ('relic-138.png', 'relic-139.png'):                                               # the frame of the answer, and the next capture of the board
            found, said = rule_b(real / name)
            self.assertEqual(found, [(0, 0, 'Wood', 'app')], name)
            self.assertIn('app (the answer of the user in the phone app', said[0])
        board = cv2.imread(str(real / 'relic-138.png'))
        keep = board[620:710, 0:90].copy()
        board[:] = np.roll(board, 1, axis=2)
        board[620:710, 0:90] = keep                                                                  # a NEW board; the pixels of the answered cell are equal
        cv2.imwrite(str(real / 'new-board.png'), board)
        self.assertEqual(rule_b(real / 'new-board.png'), ([], None))
        with env(**PHONE):                                                                           # and the store-wide reader has nothing for these pixels, on any board
            rules, _ = silent(ks.KnownStates, self.review)
        crop = (self.review / 'items' / keys[0] / 'crop.png').read_bytes()
        self.assertEqual(rules.covered(crop)[0], False)


# ------------------------------------------------------------------------------------------------ the order of the sources
class Order(SecondCapture, App):
    def test_the_app_replaces_a_judge_record_and_the_judge_never_replaces_the_app(self):
        key = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        self.assertEqual(judge_store.load(self.review)[key]['who'], 'judge:' + MODEL)
        self.assertEqual(self.app(0, 0, 'water', ['normal']), key)                                   # the same item: the word of the user in the app replaces the reading
        record = judge_store.load(self.review)[key]
        self.assertEqual((record['who'], record['base'], 'model' in record, 'confidence' in record), ('app', 'water', False, False))
        with self.assertRaises(judge_store.StoreError) as refused:
            self.judged(0, 0, 'fire', ['normal'], confidence=0.99)
        self.assertIn('the user answered this item in the phone app', str(refused.exception))
        self.assertIn('phone app', judge_store.pixel_block(self.review, key))
        runner = FakeJudge(default=reply('fire', confidence=0.99))                                    # the judge is not even asked (no model call)
        result = judge.provisional_answer(self.review, key, MODEL, cache=self.tmp / 'cache', runner=runner, sheet_file=self.sheet)
        self.assertEqual((result['status'], runner.calls), ('rejected', []))
        self.assertEqual(judge_store.load(self.review)[key]['who'], 'app')
        self.assertEqual(self.app(0, 0, 'fire', ['enhanced']), key)                                   # a newer answer of the app replaces the older one
        self.assertEqual(judge_store.load(self.review)[key]['states'], ['enhanced'])
        self.assertEqual(len(judge_store.load(self.review)), 1)

    def test_the_moves_that_used_a_replaced_answer_are_not_lost(self):
        """The use log is kept by item. When the app replaces a record that moves used: another answer flags those moves at once; the same answer keeps them, and
        they are flagged when the answer of the app is called wrong later. The uses of the replaced record are not counted as uses of the new one."""
        def use(key, turn):
            with env(**PHONE, TOS_JUDGE_RUN='RUN-6', TOS_JUDGE_TURN=turn):
                silent(judge_store.log_use, self.review, judge_store.load(self.review)[key], 'phone', 'a move')
        differs = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        use(differs, 'turn-1')
        _, err = silent(self.app, 0, 0, 'water', ['normal'])                                           # the user says another colour in the app
        self.assertIn('1 move(s) used the judge answer', err)
        line, = judge_store.flagged(self.review)
        self.assertEqual({k: line.get(k) for k in ('key', 'turn', 'judge_answer', 'judge_model', 'judge_confidence', 'note', 'app_answer', 'user_answer')},
                         dict(key=differs, turn='turn-1', judge_answer='fire:normal', judge_model=MODEL, judge_confidence=0.95, note=judge_store.REPLACED_NOTE,
                              app_answer='water:normal', user_answer=None))
        self.assertEqual(judge_store.describe(self.review, judge_store.load(self.review)[differs])['uses'], 0)   # no move used the answer of the app
        use(differs, 'turn-2')
        self.assertEqual(judge_store.describe(self.review, judge_store.load(self.review)[differs])['uses'], 1)
        silent(self.app, 0, 0, 'dark', ['normal'])                                                     # the user changes the answer again: the move of turn-2 is flagged
        self.assertEqual([(f['turn'], f.get('source'), f.get('answer'), f.get('app_answer')) for f in judge_store.flagged(self.review)][1:], [('turn-2', 'app', 'water:normal', 'dark:normal')])
        self.assertEqual(judge_store.describe(self.review, judge_store.load(self.review)[differs])['uses'], 0)
        same = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)
        use(same, 'turn-3')
        self.assertEqual(silent(self.app, 2, 0, 'wood', ['normal'])[1], '')                            # the same answer: nothing to flag
        self.assertEqual(len(judge_store.flagged(self.review)), 2)
        use(same, 'turn-4')
        self.assertEqual(judge_store.describe(self.review, judge_store.load(self.review)[same])['uses'], 1)   # turn-4 only: turn-3 used the judge answer
        silent(pane_answer.confirm, same, 'wrong', self.review, self.tmp / 'data', False, self.stamp(same))    # the user calls it wrong on the PC: both moves used that claim
        late = judge_store.flagged(self.review)[2:]
        self.assertEqual([(f['turn'], f.get('source'), f.get('replaced_by'), f.get('judge_answer'), f.get('judge_model'), f.get('answer')) for f in late],
                         [('turn-3', None, 'app', 'wood:normal', MODEL, None), ('turn-4', 'app', None, None, None, 'wood:normal')])

    def test_wrong_and_confirmed_are_final_for_both_sources(self):
        judged = self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        pane_answer.confirm(judged, 'wrong', self.review, self.tmp / 'data', False, self.stamp(judged))
        with self.assertRaises(judge_store.StoreError) as refused:                                    # the user called the judge wrong on the PC: the item is the user's
            self.app(0, 0, 'water', ['normal'])
        self.assertIn('already settled the judge answer of this item (wrong)', str(refused.exception))
        withdrawn = self.app(1, 0, 'light', ['normal'])
        judge_store.withdraw_app(self.review, withdrawn, SESSION)
        for again in (lambda: self.app(1, 0, 'light', ['normal']), lambda: self.app(1, 0, 'dark', ['normal']), lambda: self.judged(1, 0, 'light', ['normal'])):
            with self.assertRaises(judge_store.StoreError) as refused:
                again()
            self.assertIn('already settled the app answer of this item (wrong)', str(refused.exception))
        confirmed = self.app(2, 0, 'wood', ['normal'])
        judge_store.set_status(self.review, confirmed, 'confirmed')
        with self.assertRaises(judge_store.StoreError):
            self.app(2, 0, 'wood', ['enhanced'])
        self.assertEqual([judge_store.load(self.review)[k]['status'] for k in (judged, withdrawn, confirmed)], ['wrong', 'wrong', 'confirmed'])

    def test_a_withdrawn_answer_does_not_come_back_for_the_same_rune_or_the_same_pixels(self):
        key = self.app(0, 0, 'fire', ['normal'])
        judge_store.withdraw_app(self.review, key, SESSION)
        same = self.ask_on('ref.png', folder=self.second_frame('cap2'))                                # another capture of the same board (the cell has other pixels)
        new = self.ask_on('ref.png', folder=self.second_frame('cap3', board='new'))                    # a NEW board, the cell has the same pixels
        self.assertEqual(len({key, same, new}), 3)
        record = lambda item, base: judge_store.make_app_record(item, dict(base=base, states=['normal'], handling=ORDINARY), SESSION, 'f8', '0,0')
        for item in (same, new):
            with self.assertRaises(judge_store.StoreError) as refused:
                judge_store.put(self.review, record(item, 'fire'))
            self.assertIn('a rejected answer does not come back', str(refused.exception))
            judge_store._locked(self.review, lambda rows: rows.__setitem__(item, record(item, 'fire')))   # written past put(): the reader refuses it by itself
            self.assertEqual(self.usable(), [], item)
            judge_store._locked(self.review, lambda rows: rows.pop(item))
        judge_store.put(self.review, record(same, 'water'))                                           # ANOTHER answer for the rune is a new word of the user: taken
        self.assertEqual(self.usable(), [same])

    def test_a_user_answer_for_the_same_rune_or_the_same_pixels_wins_before_and_after(self):
        first = self.ask(0, 0)
        q.human_label(self.review, first, dict(base='fire', state=['sticky'], handling='do not touch'))   # the user answered this rune on the PC
        same = self.ask_on('ref.png', folder=self.second_frame('cap2'))                                # another capture of the same board
        with self.assertRaises(judge_store.StoreError) as refused:
            judge_store.put(self.review, judge_store.make_app_record(same, dict(base='fire', states=['normal'], handling=ORDINARY), SESSION, FRAME, '0,0'))
        self.assertIn('the user answered the same rune on another capture of this board', str(refused.exception))
        self.assertIn('the answer of the app is not taken', str(refused.exception))
        new = self.ask_on('ref.png', folder=self.second_frame('cap3', board='new'))                    # a NEW board, the cell has the same pixels
        with self.assertRaises(judge_store.StoreError) as refused:
            judge_store.put(self.review, judge_store.make_app_record(new, dict(base='fire', states=['normal'], handling=ORDINARY), SESSION, FRAME, '0,0'))
        self.assertIn('the user answered the same pixels', str(refused.exception))
        # after: the app answered first, then the user answers on the PC
        agree, differ = self.app(1, 0, 'light', ['normal']), self.app(2, 0, 'wood', ['normal'])
        with env(**PHONE, TOS_JUDGE_RUN='RUN-3', TOS_JUDGE_TURN='turn-4'):
            silent(judge_store.log_use, self.review, judge_store.load(self.review)[differ], 'phone', 'it names Wood/normal for cell 2,0')
        q.human_label(self.review, agree, dict(base='light', state=['normal'], handling=ORDINARY))
        silent(q.human_label, self.review, differ, dict(base='heart', state=['normal'], handling=ORDINARY))
        records = judge_store.load(self.review)
        self.assertEqual((records[agree]['status'], records[differ]['status']), ('confirmed', 'wrong'))
        flagged, = judge_store.flagged(self.review)
        self.assertEqual({k: flagged.get(k) for k in ('key', 'source', 'answer', 'run', 'turn', 'session', 'cell')},
                         dict(key=differ, source='app', answer='wood:normal', run='RUN-3', turn='turn-4', session=SESSION, cell='2,0'))
        self.assertEqual(flagged['user_answer']['base'], 'heart')
        self.assertFalse(any(k.startswith('judge_') for k in flagged))
        self.assertEqual(judge_store.pending(self.review), [])

    def test_the_user_answers_another_capture_of_the_board_and_the_reader_drops_the_app_answer(self):
        key = self.app(0, 0, 'fire', ['normal'])
        self.assertEqual(self.recent()[0], [(0, 0, 'Fire', 'normal')])
        other = self.ask_on('ref.png', folder=self.second_frame('cap2'))
        with patch.object(judge_store, 'reconcile', lambda *a, **k: None):                             # the record stays open: the reader must drop it by itself
            q.human_label(self.review, other, dict(base='fire', state=['frozen'], handling=special_cells.MOVABLE_HANDLING))
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')
        cells_, found, err = self.recent()
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertIn(f'PROVISIONAL app answer {key[:12]} (fire:normal) dropped', err)
        silent(q.human_label, self.review, other, dict(base='fire', state=['frozen'], handling=special_cells.MOVABLE_HANDLING))   # with reconcile: the record is settled
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'wrong')


# ------------------------------------------------------------------------------------------------ withdraw in the app
class Withdraw(App):
    def test_withdraw_sets_wrong_with_the_note_and_flags_the_uses(self):
        key = self.app(0, 0, 'fire', ['normal'])
        _, found, _ = self.recent()
        with env(**PHONE, TOS_JUDGE_RUN='RUN-8', TOS_JUDGE_TURN='plan-1'):
            silent(board_answers.match, found, self.board()[0], 0, 0, 'Fire', self.SIMILAR)             # a plan used it
        hits, err = silent(judge_store.withdraw_app, self.review, key, SESSION)
        record = judge_store.load(self.review)[key]
        self.assertEqual((record['status'], record['note']), ('wrong', 'by the user in the app'))
        self.assertEqual(judge_store.APP_NOTE, 'by the user in the app')
        self.assertTrue(record['status_time'])
        self.assertEqual([(h['run'], h['turn']) for h in hits], [('RUN-8', 'plan-1')])
        flagged, = judge_store.flagged(self.review)
        self.assertEqual((flagged['key'], flagged['source'], flagged['note'], flagged['turn'], flagged['user_answer']), (key, 'app', 'by the user in the app', 'plan-1', None))
        self.assertEqual(self.usable(), [])
        self.assertEqual(self.recent()[0], [])                                                         # the cell is open again: no answer for it
        self.assertEqual(judge_store.pending(self.review), [])
        self.assertEqual(silent(judge_store.withdraw_app, self.review, key, SESSION)[0], [])           # a second withdraw of the same answer: nothing more
        self.assertEqual(len(judge_store.flagged(self.review)), 1)
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')                               # no answer was written for the user

    def test_withdraw_refuses_what_is_not_an_open_answer_of_that_session(self):
        key = self.app(0, 0, 'fire', ['normal'])
        with self.assertRaises(judge_store.StoreError) as refused:
            judge_store.withdraw_app(self.review, key, 'bridge-runs/another-session')
        self.assertIn('another session', str(refused.exception))
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'provisional')
        judged = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)                               # a judge record is never touched by the app
        for missing in (judged, self.ask(3, 0), 'no-such-item'):
            with self.assertRaises(judge_store.StoreError) as refused:
                judge_store.withdraw_app(self.review, missing, SESSION)
            self.assertIn('no answer of the app for this item', str(refused.exception))
        self.assertEqual(judge_store.load(self.review)[judged]['status'], 'provisional')
        pane_answer.confirm(key, 'wrong', self.review, self.tmp / 'data', False, judge_store.load(self.review)[key]['time'])   # settled on the PC first
        with self.assertRaises(judge_store.StoreError) as refused:
            judge_store.withdraw_app(self.review, key, SESSION)
        self.assertIn('already settled the answer of the app for this item on the PC (wrong)', str(refused.exception))
        self.assertNotIn('note', judge_store.load(self.review)[key])                                  # the verdict of the PC is not renamed to a withdraw
        done = self.app(1, 0, 'light', ['normal'])
        with patch.object(learn, 'learn', return_value=dict(imported=[], refused={}, conflicts=[], fits=[], seconds=0.1)), patch.object(learn, 'summary', return_value='ok'):
            pane_answer.confirm(done, 'correct', self.review, self.tmp / 'data', True, judge_store.load(self.review)[done]['time'], 'pane')
        with self.assertRaises(judge_store.StoreError) as refused:
            judge_store.withdraw_app(self.review, done, SESSION)
        self.assertIn('(confirmed)', str(refused.exception))
        self.assertEqual(q.sheet(self.review)[done]['who'], 'user')                                    # the confirmed answer stays the answer of the user


# ------------------------------------------------------------------------------------------------ the confirm on the PC, and learning
class Confirm(App):
    def test_before_the_confirm_it_never_reaches_learn_labelled_or_an_exemplar(self):
        import state_examples
        key = self.app(0, 0, 'fire', ['normal'])
        glow = self.app(1, 0, 'light', ['enhanced'])
        _, found, _ = self.recent()
        with env(**PHONE):
            silent(board_answers.match, found, self.board()[0], 0, 0, 'Fire', self.SIMILAR)             # also after a move used it
        for item in (key, glow):
            self.assertEqual(q.sheet(self.review)[item].get('who') or '', '')                          # the item exists, nobody answered it in the sheet
        sheet = (self.review / 'labels.csv').read_text(encoding='utf-8')
        self.assertNotIn(',app,', sheet)
        self.assertNotIn('phone app', sheet)
        self.assertEqual(list(learn.user_answers(self.review)), [])
        self.assertEqual(learn.find_conflicts(self.review)[0], set())
        result = learn.learn(self.review, key, datasets=self.tmp / 'datasets', fit=False)
        self.assertEqual((result['imported'], result['fits']), ([], []))
        self.assertEqual(learn.learn(self.review, None, datasets=self.tmp / 'datasets', fit=False)['imported'], [])
        for item in (key, glow):
            self.assertFalse(labelled.persist(self.review, q.sheet(self.review)[item], self.tmp / 'labelled'))
        self.assertFalse((self.tmp / 'labelled').exists())
        self.assertNotEqual(state_examples.describe(self.review)['normal']['caption'], 'Local user example: normal')
        for environment in (PHONE, EMULATOR, FAKE, {}):
            with env(**environment):
                rules, _ = silent(ks.KnownStates, self.review)
                self.assertEqual(rules.exemplars('normal') + rules.exemplars('enhanced'), [], environment)
                self.assertEqual(rules.exemplars_with_base('enhanced') + rules.exemplars_with_base('normal'), [], environment)
                self.assertEqual(rules._crops, {}, environment)
        tools = Path(__file__).resolve().parent                                                        # by construction: no trainer opens the provisional store
        for name in ('learn.py', 'labelled.py', 'retrain.py', 'state_examples.py', 'feedback.py', 'build_portrait_dataset.py', 'train_cell_classifier.py'):
            text = (tools / name).read_text(encoding='utf-8')
            self.assertNotIn('judge_store', text, name)
            self.assertNotIn('provisional.jsonl', text, name)

    def test_correct_makes_it_the_answer_of_the_user_and_the_remark_names_the_app_the_session_the_frame_and_the_cell(self):
        key = self.app(4, 2, 'dark', ['enhanced'], session='bridge-runs/20261225-s9', frame_name='f12')
        listed = pane_answer.pending(self.review)['items']
        self.assertEqual([(i['key'], i['source'], i['origin'], i['col'], i['row'], i['label']) for i in listed],
                         [(key, 'app', 'session folder bridge-runs/20261225-s9, frame f12, cell 4,2', 4, 2, 'dark:enhanced')])
        stamp = listed[0]['stamp']
        with self.assertRaises(ValueError):                                                            # correct needs the channel of the PC where the user confirmed
            pane_answer.confirm(key, 'correct', self.review, self.tmp / 'data', False, stamp)
        with self.assertRaises(ValueError):
            pane_answer.confirm(key, 'correct', self.review, self.tmp / 'data', False, stamp, 'app')    # the app is no confirm channel
        with self.assertRaises(judge_store.StoreError) as refused:
            pane_answer.confirm(key, 'correct', self.review, self.tmp / 'data', False, '2026-01-01T00:00:00+00:00', 'pane')
        self.assertIn('The answer of the app changed', str(refused.exception))
        self.assertEqual(pane_answer.confirm(key, 'skip', self.review, self.tmp / 'data', False)['status'], 'skipped')
        self.assertEqual(q.sheet(self.review)[key].get('who') or '', '')
        with patch.object(learn, 'learn', return_value=dict(imported=[], refused={}, conflicts=[], fits=[], seconds=0.1)) as trained, \
                patch.object(learn, 'summary', return_value='ok'):
            out = pane_answer.confirm(key, 'correct', self.review, self.tmp / 'data', True, stamp, 'pane')
        self.assertEqual((out['status'], out['confirmed'], out['source']), ('stored', key, 'app'))
        row = q.sheet(self.review)[key]
        self.assertEqual((row['who'], row['source'], row['label'], row['handling']), ('user', 'user', 'dark:enhanced', ORDINARY))
        self.assertEqual(row['remarks'], 'confirmed by the user in the pane: answer of the user in the phone app '
                                         '(session folder bridge-runs/20261225-s9, frame f12, cell 4,2)')
        self.assertNotIn('judge', row['remarks'])
        trained.assert_called_once()                                                                   # it trains now, through the normal path, and only now
        self.assertEqual(trained.call_args.args[:2], (self.review, key))
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'confirmed')
        self.assertEqual([k for k, _, _ in learn.user_answers(self.review)], [key])
        self.assertEqual(judge_store.pending(self.review), [])

    def test_wrong_on_the_pc_stops_it_and_the_views_say_app_for_such_a_record(self):
        app = self.app(0, 0, 'fire', ['normal'])
        judged = self.judged(2, 0, 'wood', ['normal'], confidence=0.95)
        described = {d['key']: d for d in pane_answer.pending(self.review)['items']}
        self.assertEqual((described[app]['source'], described[judged]['source']), ('app', 'judge'))
        # the pane view of the pi tool (not changed here) prints model, confidence, reason and enemy_skill of each item: for the app they name the app
        self.assertTrue(described[app]['model'].startswith('The phone app (YOUR answer in the app, not a judge model)'))
        self.assertNotIn('confidence', described[app])
        self.assertIn(f'you gave it in the phone app (session folder {SESSION}, frame {FRAME}, cell 0,0)', described[app]['reason'])
        self.assertIn('no judge was asked', described[app]['enemy_skill'])
        self.assertEqual((described[judged]['model'], described[judged]['confidence'], described[judged]['enemy_skill']), (MODEL, 0.95, ''))   # a judge item: as it was
        json.dumps(described)                                                                           # the pane gets it as JSON
        # the terminal view
        out = io.StringIO()
        code = ask_user.main(['confirm', '--review', str(self.review), '--datasets', str(self.tmp / 'd'), '--plain', '--cols', '8'], out=out, stdin=Tty('s\ns\n'))
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn('2 provisional answer(s): 1 of the judge model, 1 of the phone app', text)
        self.assertIn('app says (your answer in the phone app, not a judge): type fire; states normal; handling normal (no special rule)', text)
        self.assertIn(f'session folder {SESSION}, frame {FRAME}, cell 0,0; moves that used it so far: 0', text)
        self.assertIn(f'judge {MODEL} says: type wood; states normal', text)
        self.assertEqual(text.count('the judge was told:'), 1)                                        # only under the judge answer
        self.assertEqual(text.count('confidence'), 1)
        out = io.StringIO()
        ask_user.main(['confirm', '--review', str(self.review), '--datasets', str(self.tmp / 'd'), '--plain', '--cols', '8'], out=out, stdin=io.StringIO('c\nq\n'))
        self.assertIn('Correct makes the answer of the app YOUR confirmed answer (it trains then): it needs a real terminal', out.getvalue())   # not a terminal: refused
        self.assertEqual(q.sheet(self.review)[app].get('who') or '', '')
        # the review page
        page = ui.provisional_page(self.review, 'tok')
        self.assertIn('App (your answer in the phone app, not a judge model): type <b>fire</b>', page)
        self.assertIn(f'Session folder {SESSION}, frame {FRAME}, cell 0,0.', page)
        self.assertIn(f'Judge {MODEL}: type <b>wood</b>', page)
        self.assertEqual(page.count('The judge was told:'), 1)
        self.assertEqual(ui.provisional_link(self.review), '<a href="/provisional">Answers to confirm (2: 1 judge, 1 app)</a>')
        self.assertIn('<b>You answered this question in the phone app</b> (app answer: provisional', ui.provisional_banner(self.review, app))
        self.assertIn(f'<b>The judge model {MODEL} answered this question</b>', ui.provisional_banner(self.review, judged))
        with self.assertRaises(judge_store.StoreError):
            ui.settle_provisional(self.review, dict(id=app, verdict='wrong', stamp='2026-01-01T00:00:00+00:00'))
        with env(**PHONE, TOS_JUDGE_RUN='RUN-2', TOS_JUDGE_TURN='turn-6'):
            silent(judge_store.log_use, self.review, judge_store.load(self.review)[app], 'phone', 'it names Fire/normal for cell 0,0')
        self.assertEqual(silent(ui.settle_provisional, self.review, dict(id=app, verdict='wrong', stamp=described[app]['stamp']))[0], f'/?id={app}&view=unanswered')
        record = judge_store.load(self.review)[app]
        self.assertEqual(record['status'], 'wrong')
        self.assertNotIn('note', record)                                                              # the note is for a withdraw in the app only
        self.assertEqual([(f['key'], f['source'], f['turn']) for f in judge_store.flagged(self.review)], [(app, 'app', 'turn-6')])
        self.assertEqual(self.usable(), [judged])
        self.assertEqual(ui.provisional_link(self.review), '<a href="/provisional">Judge answers to confirm (1)</a>')   # only the judge answer waits: the text of before
        # correct on the page: the remark names the page and the app
        other = self.app(1, 0, 'light', ['normal'])
        ui.settle_provisional(self.review, dict(id=other, verdict='correct', stamp=judge_store.load(self.review)[other]['time']))
        self.assertEqual(q.sheet(self.review)[other]['remarks'],
                         f'confirmed by the user in the page: answer of the user in the phone app (session folder {SESSION}, frame {FRAME}, cell 1,0)')


if __name__ == '__main__':
    unittest.main()
