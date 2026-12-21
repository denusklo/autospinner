"""Offline tests of learn.py (answer -> imported -> candidate fit -> promote/rollback, conflicts) and its callers.
Everything runs in a temporary datasets folder with a synthetic model and benchmark. No device, no network."""
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ask_user
import known_states as ks
import labelled
import learn
import pane_answer
import retrain
import review_queue as q
import review_ui as ui
import state_examples
from feedback import record
from model_store import active
from review_queue import ORDINARY, human_label, register, sheet
from rune_data import cells, digest
from train_cell_classifier import features

TIMEOUT = 60
REAL_POPEN = subprocess.Popen   # work order 109: the real class, before any test patches it
CHILD_WAIT = 120.0              # seconds a test waits for a process that it started (a background fit) before it ends that process through its own handle


def remove_tree(path, attempts=40, delay=0.25):
    """Remove a test folder; a file that is still held does not fail the test (work order 106, issue #74).
    On Windows a virus scanner or the search indexer can hold a file that was just written (model.npz) for a moment: rmtree then raises
    PermissionError (WinError 32) although the test itself closed every file (a handle probe over the whole file found none open).
    The removal is tried again for up to attempts x delay seconds; a folder that stays is named on stderr and left to the temp root of the
    runner (run-tests.js removes that root and names it when it cannot). Returns True when the folder is gone."""
    path = Path(path)
    for _ in range(attempts):
        try:
            shutil.rmtree(path)
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(delay)
        else:
            return True
    shutil.rmtree(path, ignore_errors=True)   # remove what can be removed
    if path.exists():
        print(f'WARNING test_learn: could not remove {path} (a file is still held by another program); left for the temp root of the runner', file=sys.stderr)
    return not path.exists()


def wait_for_children(procs, limit=CHILD_WAIT):
    """Work order 109 (issue #72, review 106): wait for every process that the test started (the background fit of learn.py) BEFORE the temp folder is removed.
    pane_answer.save(..., run_learn=True) starts `learn.py _fit` with a 5 s wait; on a busy machine the fit needs longer and keeps running after the test: the cleanup then
    removed the folder under it (WinError 32 on model.npz) and the fit made `<folder>/cells/models` again afterwards. A process that is still running after `limit` seconds is
    ended through its own Popen handle (never by a number or a name) and named on stderr. Returns the processes that had to be ended."""
    ended = []
    for proc in procs:
        try:
            proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            ended.append(proc)
            try:
                proc.kill()
                proc.wait(timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                pass
            print(f'WARNING test_learn: a process of the test ran longer than {limit:g} s and was ended through its handle', file=sys.stderr)
    return ended


def finish_children(procs, limit=None):
    """The cleanup of a test: wait_for_children, and a process that had to be ended is a FAILURE of the test (review 109, L8): the warning on stderr of a passing test is
    hidden by the runner. The text holds `timed out`, so run-tests.js runs the file once more alone (SLOW) and a real hang fails twice."""
    limit = CHILD_WAIT if limit is None else limit
    ended = wait_for_children(procs, limit)
    if ended:
        raise subprocess.TimeoutExpired([str(getattr(proc, 'args', 'a process of the test')) for proc in ended], limit)


class cv2_image:
    """Context manager: the decoded image of a PNG file."""
    def __init__(self, path): self.path = path
    def __enter__(self):
        self.im = cv2.imread(str(self.path)); assert self.im is not None
        return self.im
    def __exit__(self, *exc): return False


class Base(unittest.TestCase):
    """A temporary datasets folder: review queue, portable labels and a two-class model with a frozen benchmark."""

    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.data)   # cleanups run last in, first out: the wait below is registered after this line, so it runs BEFORE the removal
        self.assertTrue(self.data.is_dir())
        # work order 109: every process that a test starts through subprocess.Popen (the background fit of learn.py) is remembered and waited for before the folder goes
        self.started = []
        started = self.started

        class Tracked(REAL_POPEN):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                started.append(self)
        tracking = patch.object(subprocess, 'Popen', Tracked)
        tracking.start()
        self.addCleanup(tracking.stop)
        self.addCleanup(lambda: finish_children(self.started))
        # pane_answer.prepare keeps its example crops in <temp folder>/ask-user-states-<hash of the review path> (live behaviour, unchanged);
        # a test that asked made one such folder per test in the real temp folder (5,000 of them). Here the temp folder is the test folder.
        gettemp = patch.object(tempfile, 'gettempdir', return_value=str(self.data))
        gettemp.start()
        self.addCleanup(gettemp.stop)
        self.review, self.public = self.data / 'review', self.data / 'labelled'
        self.board = np.zeros((2340, 1080, 3), np.uint8)
        self.tiles = list(cells(self.board))
        for n, tile in enumerate(self.tiles):
            tile[:] = (23, 200 - 3 * n, 10 + 5 * n)
        self.tiles[0][:] = (200, 30, 30)              # two clearly different benchmark classes
        self.tiles[1][:] = (30, 30, 200)
        self.tiles[29][:] = self.tiles[28]            # identical pixels at two positions
        self.pre = self.data / 'pre.png'
        self.assertTrue(cv2.imwrite(str(self.pre), self.board))
        self.frame = digest(self.pre)
        self.make_model()

    def make_model(self):
        store = self.data / 'cells' / 'models'
        store.mkdir(parents=True)
        x = np.stack([features(self.tiles[0]), features(self.tiles[1])])
        names = ('water:normal', 'heart:normal')
        base = [dict(run='base', frame='b%d' % n, crop_hash='base%d' % n, label=names[n]) for n in range(2)]
        held = [dict(run='hold', frame='h%d' % n, crop_hash='held%d' % n, label=names[n]) for n in range(2)]
        (store / 'holdout.json').write_bytes(retrain.blob(held))
        np.save(store / 'holdout.npy', x)
        pin = self.data / 'pin.json'
        pin.write_bytes(retrain.blob({'cells': retrain.split_pin(held, x)}))
        patcher = patch.object(retrain, 'PIN', pin)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.metrics = retrain.score('cells', base, x, held, x)
        retrain.publish(store, 'cells', base, x, self.metrics, None)
        self.base_rows = base

    def ask(self, n, base, states='normal', handling=ORDINARY, **meta):
        info = dict(kind='cells', col=n % 6, row=n // 6, run='test', frame=self.frame, files={'pre': str(self.pre)}, flags=[], **meta)
        key = record(self.review, self.tiles[n], info)
        register(self.review, [key])
        return key, human_label(self.review, key, dict(base=base, state=states, handling=handling))

    def learn(self, key=None, **kw):
        return learn.learn(self.review, key, datasets=self.data, background=False, **kw)

    def version(self):
        return active(self.data / 'cells').name


class Pipeline(Base):
    def test_answer_is_imported_fitted_and_promoted(self):
        key, _ = self.ask(2, 'water')
        result = self.learn(key)
        self.assertEqual((len(result['imported']), result['refused'], result['conflicts']), (1, {}, []))
        [row] = labelled.catalogue(self.public).values()
        self.assertEqual((row['type'], row['state'], row['source']), ('water', 'normal', labelled.RUNE_PAGE))
        [fit] = result['fits']
        self.assertTrue(fit['promoted'])
        self.assertEqual((fit['before'][0], fit['after'][0]), ('v1', 'v2'))
        self.assertEqual(self.version(), 'v2')
        rows = json.loads((active(self.data / 'cells') / 'rows.json').read_bytes())
        self.assertEqual((len(rows), rows[-1]['label']), (3, 'water:normal'))
        self.assertIn('promoted; model v1', learn.summary(result))
        # the same answer again changes nothing
        again = self.learn(key)
        self.assertEqual((len(again['imported']), again['unchanged']), (0, 1))
        self.assertEqual(self.version(), 'v2')

    def test_a_regression_on_the_frozen_benchmark_is_not_promoted_and_rolls_back(self):
        key, _ = self.ask(2, 'water')
        worse = {k: list(v) for k, v in self.metrics.items()}
        worse['class/heart:normal'][0] = 0
        with patch.object(retrain, 'score', side_effect=[self.metrics, worse]):
            result = self.learn(key)
        [fit] = result['fits']
        self.assertFalse(fit['promoted'])
        self.assertEqual(self.version(), 'v1')
        self.assertFalse((self.data / 'cells/models/v2').exists())
        self.assertEqual(len(labelled.catalogue(self.public)), 1)   # the portable crop is kept, the model is not changed
        self.assertIn('candidate NOT promoted', learn.summary(result))
        self.assertIn('regressions', fit['log'])
        # an explicit rollback after a later promotion restores the earlier model
        self.learn(key)
        self.assertEqual(self.version(), 'v2')
        retrain.set_active(self.data / 'cells/models', 'v1')
        self.assertEqual(self.version(), 'v1')

    def test_a_correction_of_the_same_sample_replaces_the_earlier_answer(self):
        key, first = self.ask(2, 'water')
        self.learn(key)
        q.change(self.review, lambda rows: rows[key].update(time='2026-12-01T00:00:00+00:00'))  # make the first answer older
        key2 = key
        human_label(self.review, key2, dict(base='heart', state='normal', handling=ORDINARY))
        result = self.learn(key)
        self.assertEqual(result['conflicts'], [])
        [row] = labelled.catalogue(self.public).values()
        self.assertEqual(row['type'], 'heart')
        self.assertEqual(self.version(), 'v3')

    def test_a_decision_answer_is_not_training_data(self):
        out = Path(self.data / 'frame2.png')
        out.write_bytes(self.pre.read_bytes())
        summary, [dkey] = ask_user.ask(self.data, ['0,0'], image='frame2.png', question='Retry the move?', review=self.review)
        human_label(self.review, dkey, dict(answer='no', question_version=q.prompt_version('Retry the move?')))
        result = self.learn(dkey)
        self.assertEqual((result['imported'], result['fits']), ([], []))
        self.assertFalse(labelled.catalogue(self.public))


class Conflicts(Base):
    def test_identical_pixels_with_different_answers_are_never_trained_on(self):
        a, _ = self.ask(28, 'water')
        b, _ = self.ask(29, 'fire')              # same pixels, different cell, different answer
        ok, _ = self.ask(3, 'heart')
        result = self.learn()
        self.assertEqual(len(result['conflicts']), 1)
        self.assertEqual(sorted(result['conflicts'][0]['answers']), ['fire:normal', 'water:normal'])
        self.assertEqual(set(result['refused']), {a, b})
        self.assertEqual(result['imported'], [ok])
        self.assertEqual([r['type'] for r in labelled.catalogue(self.public).values()], ['heart'])
        rows = json.loads((active(self.data / 'cells') / 'rows.json').read_bytes())
        self.assertEqual([r['label'] for r in rows if r.get('review_id') in (a, b)], [])
        text = learn.summary(result)
        self.assertIn('CONFLICT', text)
        self.assertIn('not trained on', text)

    def test_identical_pixels_with_the_same_answer_are_fine(self):
        self.ask(28, 'water')
        self.ask(29, 'water')
        result = self.learn()
        self.assertEqual((result['conflicts'], result['refused']), ([], {}))
        self.assertEqual(len(result['imported']), 2)

    def test_an_earlier_import_does_not_survive_a_new_conflict_in_training(self):
        a, _ = self.ask(28, 'water')
        self.learn()
        self.assertEqual(len(labelled.catalogue(self.public)), 1)
        b, _ = self.ask(29, 'fire')
        result = self.learn()
        self.assertEqual(len(result['conflicts']), 1)
        rows = list(labelled.training(self.public, 'cells', skip=retrain.EXCLUDE_PIXELS))
        self.assertEqual(rows, [])                  # the catalogue row for the conflicting pixels is skipped for training


class Held(Base):
    def hold(self, key, reason='probably a slip'):
        row = sheet(self.review)[key]
        path = self.data / 'hold.json'
        path.write_text(json.dumps({'items': {key: {'answer_time': row['time'], 'reason': reason}}}), encoding='utf-8')
        patcher = patch.object(learn, 'HOLD_FILE', path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_held_answer_is_not_imported_or_trained_and_is_listed(self):
        key, _ = self.ask(2, 'water')
        ok, _ = self.ask(3, 'heart')
        self.hold(key)
        result = self.learn()
        self.assertEqual(list(result['held']), [key])
        self.assertEqual(result['imported'], [ok])
        self.assertEqual([r['type'] for r in labelled.catalogue(self.public).values()], ['heart'])
        rows = json.loads((active(self.data / 'cells') / 'rows.json').read_bytes())
        self.assertNotIn(key, [r.get('review_id') for r in rows])
        text = learn.summary(result)
        self.assertIn('HELD ' + key[:12], text)
        self.assertIn('probably a slip', text)

    def test_an_answer_imported_before_the_hold_is_withdrawn_from_the_catalogue(self):
        key, _ = self.ask(2, 'water')
        self.learn()
        self.assertEqual(len(labelled.catalogue(self.public)), 1)
        crop = next((self.public / 'crops').iterdir())
        self.hold(key)
        result = self.learn()
        self.assertEqual((result['withdrawn'], len(labelled.catalogue(self.public))), (1, 0))
        self.assertFalse(crop.exists())
        labelled.catalogue(self.public)          # the catalogue stays valid

    def rows(self):
        return json.loads((active(self.data / 'cells') / 'rows.json').read_bytes())

    def test_a_hold_added_after_training_rolls_back_and_refits_by_itself(self):
        key, _ = self.ask(2, 'water')
        ok, _ = self.ask(3, 'heart')
        self.learn()
        self.assertEqual(self.version(), 'v2')
        sample = labelled.sample_key(q.item(self.review, key))
        self.assertIn(sample, [r.get('sample') for r in self.rows()])      # trained before the hold
        self.hold(key)
        result = self.learn()                                                # no manual retrain.py rollback
        [fit] = result['fits']
        self.assertEqual(fit['rolled_back'], {'from': 'v2', 'to': 'v1'})
        self.assertEqual((fit['before'][0], fit['after'][0]), ('v2', 'v3'))
        self.assertTrue(fit['promoted'])
        self.assertEqual(self.version(), 'v3')
        samples = [r.get('sample') for r in self.rows()]
        self.assertNotIn(sample, samples)
        self.assertIn(labelled.sample_key(q.item(self.review, ok)), samples)                                               # the other answer is trained again
        self.assertIn('restored v1 and refitted', learn.summary(result))
        again = self.learn()
        self.assertIsNone(again['fits'][0]['rolled_back'])                   # a clean model is left alone
        self.assertEqual(self.version(), 'v3')

    def test_a_hold_added_after_training_with_no_other_answer_restores_the_clean_model(self):
        key, _ = self.ask(2, 'water')
        self.learn()
        self.hold(key)
        [fit] = self.learn()['fits']
        self.assertEqual((fit['rolled_back'], self.version()), ({'from': 'v2', 'to': 'v1'}, 'v1'))
        self.assertNotIn(labelled.sample_key(q.item(self.review, key)), [r.get('sample') for r in self.rows()])

    def test_no_clean_version_is_an_error_not_a_silent_keep(self):
        key, _ = self.ask(2, 'water')
        self.learn()
        self.hold(key)
        rows = self.rows()
        with patch.object(learn, 'rows_of', side_effect=lambda f: [dict(r, review_id=key) for r in rows[:1]]):
            [fit] = self.learn()['fits']
        self.assertIn('no clean version', fit['error'])
        self.assertEqual(self.version(), 'v2')

    def test_a_corrected_answer_lifts_the_hold(self):
        key, _ = self.ask(2, 'water')
        self.hold(key)
        self.assertEqual(list(self.learn()['held']), [key])
        human_label(self.review, key, dict(base='heart', state='normal', handling=ORDINARY))   # the user's correction: a newer time
        result = self.learn()
        self.assertEqual((result['held'], result['imported']), ({}, [key]))
        [row] = labelled.catalogue(self.public).values()
        self.assertEqual(row['type'], 'heart')

    def test_a_pane_correction_re_asks_one_item_of_a_multi_cell_question_and_lifts_the_hold(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        _, [first, key] = ask_user.ask(run, ['1,0', '2,0'], image='ref.png', review=self.review)   # a multi-cell question
        human_label(self.review, first, dict(base='heart', state='normal', handling=ORDINARY))
        human_label(self.review, key, dict(base='light', state='go', handling=ORDINARY))           # the slip
        self.hold(key)
        with self.assertRaisesRegex(ValueError, 'Restore the original question summary'):
            ask_user.ask(run, ['2,0'], image='ref.png', review=self.review)                         # the old CLI behaviour is unchanged
        prepared = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)             # the pane tool can re-ask it
        self.assertEqual(prepared['key'], key)
        self.assertEqual((prepared['existing_answer']['base'], prepared['existing_answer']['states']), ('light', ['go']))
        self.assertEqual(list(self.learn()['held']), [key])
        saved = pane_answer.save(dict(key=key, base='heart', states=['normal'], handling=ORDINARY, remarks='slip'),
                                 self.review, self.data, run_learn=False)
        self.assertEqual(saved['replaced']['label'], 'light:go')
        self.assertTrue(saved['hold_lifted'])
        row = sheet(self.review)[key]
        self.assertEqual((row['source'], row['who'], row['base'], row['state'], row['remarks']), ('user', 'user', 'heart', 'normal', 'slip'))
        self.assertEqual(sheet(self.review)[first]['base'], 'heart')                                # the other item is untouched
        result = self.learn()
        self.assertEqual(result['held'], {})
        self.assertIn(key, result['imported'])
        again = pane_answer.save(dict(key=key, base='heart', states=['normal'], handling=ORDINARY), self.review, self.data, run_learn=False)
        self.assertFalse(again['hold_lifted'])                                                     # no hold left to lift

    def test_unanswered_questions_are_never_trained_on(self):
        info = dict(kind='cells', col=4, row=0, run='test', frame=self.frame, files={'pre': str(self.pre)}, flags=['ask-user'])
        key = record(self.review, self.tiles[4], info)
        register(self.review, [key])                 # asked, never answered
        result = self.learn()
        self.assertEqual((result['imported'], result['fits'], result['held']), ([], [], {}))
        self.assertFalse(labelled.catalogue(self.public))
        self.assertEqual(self.version(), 'v1')

    def test_retrain_fit_run_directly_and_labelled_save_honour_the_hold_and_conflicts(self):
        key, _ = self.ask(2, 'water')
        a, _ = self.ask(28, 'water')
        b, _ = self.ask(29, 'fire')               # conflict with a
        self.hold(key)
        retrain.EXCLUDE.clear(); retrain.EXCLUDE_PIXELS.clear()      # a fresh process: no exclusions set by learn
        self.assertFalse(labelled.persist(self.review, sheet(self.review)[key], self.public))
        retrain.fit('cells', self.data / 'cells', self.review)       # what `retrain.py fit` runs
        self.assertEqual(list(labelled.catalogue(self.public).values()), [])
        rows = json.loads((active(self.data / 'cells') / 'rows.json').read_bytes())
        self.assertEqual([r for r in rows if r.get('review_id') in (key, a, b)], [])

    def test_the_tracked_hold_file_is_valid(self):
        hold = learn.load_hold()
        for key, entry in hold.items():
            self.assertRegex(key, r'^[0-9a-f]{64}$')
            self.assertTrue(entry['reason'] and entry['answer_time'])


class Visibility(Base):
    def test_known_states_sees_the_answer_at_once(self):
        key, _ = self.ask(5, 'fire')
        ok, png = cv2.imencode('.png', self.tiles[5])
        found = ks.KnownStates(self.review).lookup_crop(png.tobytes(), disguise_ruled_out=True)   # no learn step has run
        self.assertEqual(found.token, 'f')
        human_label(self.review, key, dict(base='water', state='normal', handling=ORDINARY))
        found = ks.KnownStates(self.review).lookup_crop(png.tobytes(), disguise_ruled_out=True)
        self.assertEqual(found.token, 'w')           # a corrected answer is visible at once too


class Callers(Base):
    def test_budget_waits_then_reports_a_running_background_fit(self):
        class Slow:
            def wait(self, timeout=None):
                raise subprocess.TimeoutExpired('learn', timeout)
        with patch.object(learn.subprocess, 'Popen', return_value=Slow()):
            fits, running = learn.run_fits_with_budget(['cells'], self.review, self.data, 0.01)
        self.assertTrue(running)
        self.assertTrue(fits[0]['running'])
        self.assertIn('keeps running', fits[0]['note'])
        self.assertIn('keeps running', learn.summary(dict(imported=[], unchanged=0, refused={}, conflicts=[], fits=fits)))

    def test_background_fit_result_is_read_when_it_finishes_in_time(self):
        def fake_popen(cmd, **kw):
            out = Path(cmd[cmd.index('--out') + 1])
            out.write_text(json.dumps(dict(kind='cells', before=['v1', [2, 2]], after=['v2', [2, 2]], promoted=True, error=None, seconds=0.1, log='')))
            class Done:
                def wait(self, timeout=None): return 0
            return Done()
        self.review.mkdir(exist_ok=True)
        with patch.object(learn.subprocess, 'Popen', side_effect=fake_popen):
            fits, running = learn.run_fits_with_budget(['cells'], self.review, self.data, 5)
        self.assertFalse(running)
        self.assertTrue(fits[0]['promoted'])

    def test_pane_answer_prepare_and_save_use_the_review_page_code_path(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        prepared = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)
        self.assertEqual((prepared['kind'], prepared['col'], prepared['row'], prepared['question']), ('cells', 2, 0, None))
        self.assertTrue(Path(prepared['crop']).is_file())
        self.assertEqual(prepared['states'], list(q.STATES))          # the same lists as review_queue
        self.assertEqual(prepared['handling'], list(q.HANDLING))
        saved = pane_answer.save(dict(key=prepared['key'], base='wood', states=['enhanced', 'normal'], handling='must clear', remarks='pane'),
                                 self.review, self.data, run_learn=False)
        row = sheet(self.review)[prepared['key']]
        self.assertEqual((row['source'], row['who'], row['base'], row['state'], row['remarks']), ('user', 'user', 'wood', 'enhanced', 'pane'))       # 'normal' means no state: dropped
        self.assertEqual(saved['answer']['states'], ['enhanced'])
        self.assertEqual(len(saved['notes']), 1)
        self.assertTrue(q.answered(row, None))
        again = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)
        self.assertEqual(again['existing_answer']['base'], 'wood')
        with self.assertRaisesRegex(ValueError, 'rune type|Choose'):
            pane_answer.save(dict(key=prepared['key'], base='metal', states=['normal'], handling='unknown'), self.review, self.data, run_learn=False)
        with self.assertRaisesRegex(ValueError, 'PNG'):
            pane_answer.prepare(self.data / 'x.txt', cell='1,1', review=self.review)

    def test_pane_answer_hidden_means_unknown_type_and_monochrome_keeps_the_type(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        a = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)['key']
        b = pane_answer.prepare(run / 'ref.png', cell='3,0', review=self.review)['key']
        self.assertIn('monochrome', q.STATES)
        saved = pane_answer.save(dict(key=a, base='fire', states=['hidden'], handling='unknown'), self.review, self.data, run_learn=False)
        self.assertEqual((saved['answer']['base'], sheet(self.review)[a]['label']), ('unknown', 'unknown:hidden'))
        self.assertIn('unknown', saved['notes'][0])
        saved = pane_answer.save(dict(key=b, base='fire', states=['monochrome'], handling='unknown'), self.review, self.data, run_learn=False)
        self.assertEqual((saved['answer']['base'], sheet(self.review)[b]['label'], saved['notes']), ('fire', 'fire:monochrome', []))

    def test_normal_is_dropped_when_another_state_is_ticked(self):
        self.assertEqual(pane_answer.normalise('heart', ['normal', 'go'])[:2], ('heart', ['go']))
        self.assertEqual(pane_answer.normalise('heart', ['normal'])[:2], ('heart', ['normal']))
        self.assertEqual(q.selected_states(['normal', 'go'], ''), 'go')
        self.assertEqual(q.selected_states('normal', ''), 'normal')

    def test_hidden_has_no_example_and_monochrome_has_the_old_hidden_picture(self):
        info = state_examples.describe(self.review, self.data / 'out')
        self.assertIsNone(info['hidden']['image'])
        self.assertEqual(info['hidden']['caption'], 'No example yet')
        self.assertNotIn('gray substitute', info['hidden']['hint'])
        self.assertTrue(info['monochrome']['image'])
        self.assertIn('黑白符石', info['monochrome']['title'])
        self.assertFalse((state_examples.ARCHIVED_EXAMPLES / 'hidden.png').exists())

    def test_type_pictures_and_the_contact_sheet_come_from_the_labelled_data(self):
        key, _ = self.ask(2, 'water')
        self.learn(key)
        pictures = state_examples.type_examples(self.review, self.data / 'types')
        self.assertTrue(Path(pictures['water']).is_file())
        self.assertEqual([b for b in pictures if pictures[b] is None], ['fire', 'wood', 'light', 'dark', 'heart'])
        out = state_examples.live_sheet(self.data / 'sheet.png', self.review, self.data / 'work')
        with cv2_image(out) as im:
            self.assertGreater(im.shape[0], 300)
        self.assertEqual(sorted(pane_answer.type_info(self.review) or {}), sorted(state_examples.TYPE_TITLES))
        sheet = state_examples.archive_sheet(self.data / 'archive.png')
        self.assertTrue(Path(sheet).stat().st_size > 1000)

    def test_optional_frozen_level_and_race_are_stored_with_the_answer_and_validated(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        a = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)
        self.assertEqual((a['frozen_levels'], a['races'][:2]), (list(q.FROZEN_LEVELS), ['神族', '魔族']))
        saved = pane_answer.save(dict(key=a['key'], base='water', states=['frozen', 'race_mark'], handling='do not touch',
                                      extra=dict(frozen_level='level 3', race='妖精類')), self.review, self.data, run_learn=False)
        row = sheet(self.review)[a['key']]
        self.assertEqual((row['label'], row['state']), ('water:frozen;race_mark', 'frozen;race_mark'))   # the class stays one label
        self.assertEqual(saved['answer']['extra'], dict(frozen_level='level 3', race='妖精類'))
        again = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)
        self.assertEqual(again['existing_answer']['extra']['race'], '妖精類')
        for bad in (dict(frozen_level='level 4'), dict(race='x'), dict(colour='red'), 'x'):
            with self.assertRaises(ValueError):
                pane_answer.save(dict(key=a['key'], base='water', states=['frozen', 'race_mark'], handling='unknown', extra=bad), self.review, self.data, run_learn=False)
        for states, extra in ((['locked'], dict(frozen_level='level 1')), (['frozen'], dict(race='人類'))):
            with self.assertRaises(ValueError):
                pane_answer.save(dict(key=a['key'], base='water', states=states, handling='unknown', extra=extra), self.review, self.data, run_learn=False)
        pane_answer.save(dict(key=a['key'], base='water', states=['frozen'], handling='unknown'), self.review, self.data, run_learn=False)
        self.assertEqual(sheet(self.review)[a['key']]['extra'], '')                     # no detail chosen: nothing stored

    def test_old_elf_mark_labels_stay_valid_and_read_as_race_mark_with_race_elf(self):
        self.assertEqual(q.legacy_view(['elf_mark', 'locked'], {}), (['race_mark', 'locked'], {'race': '妖精類'}))
        self.assertEqual(q.legacy_view(['race_mark'], {'race': '神族'}), (['race_mark'], {'race': '神族'}))
        self.assertEqual(q.legacy_view(['elf_mark'], {'race': '人類'})[1], {'race': '人類'})   # an explicit choice wins
        key, row = self.ask(2, 'wood', states='elf_mark')                                      # the review page still saves the old name
        self.assertEqual(row['label'], 'wood:elf_mark')
        self.assertEqual(q.clean_extra(['elf_mark'], {'race': '龍類'}), '{"race": "龍類"}')
        self.assertIn('elf_mark', q.STATES)

    def test_state_texts_from_the_user_answers_about_the_pictures(self):
        info = state_examples.describe(self.review, self.data / 'out2')
        self.assertEqual(info['hurricane']['caption'], 'example also carries thorn')
        self.assertIn('States can stack', info['hurricane']['hint'])
        self.assertIn('the dark faded ring is briar', info['briar']['caption'])
        self.assertIn('race rune', info['briar']['hint'])
        self.assertIn('cell inside the outlined shape; the shape is read from the whole board', info['puzzle_outline']['hint'])
        self.assertIn('CANNOT be dissolved', info['frozen']['hint'])
        self.assertIn('3 levels', info['frozen']['hint'])
        self.assertIn('CAN be dissolved', info['iced']['hint'])
        self.assertTrue(info['race_mark']['image'] and info['race_mark']['title'].startswith('Race rune'))
        self.assertIsNone(info['elf_mark']['image'])

    def test_a_failure_after_the_save_never_makes_the_answer_look_not_stored(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        key = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)['key']
        payload = dict(key=key, base='water', states=['normal'], handling=ORDINARY)
        with patch.object(learn, 'learn', side_effect=ValueError('model store missing')):
            out = pane_answer.save(payload, self.review, self.data)
        self.assertEqual(out['status'], 'stored')
        self.assertIn('model store missing', out['learn_error'])
        self.assertEqual(sheet(self.review)[key]['label'], 'water:normal')
        with patch.object(ask_user, 'answer_record', side_effect=OSError('disk')):
            out = pane_answer.save(payload, self.review, self.data, run_learn=False)
        self.assertEqual((out['status'], out['answer']['base'], out['answer']['states']), ('stored', 'water', ['normal']))
        self.assertIn('disk', out['after_error'])
        # through the command line: still exit 0 and JSON 'stored'
        import io, json as js
        file = self.data / 'payload.json'
        file.write_text(js.dumps(payload), encoding='utf-8')
        buf = io.StringIO()
        with patch.object(learn, 'learn', side_effect=RuntimeError('boom')):
            code = pane_answer.main(['save', '--payload', str(file), '--review', str(self.review), '--datasets', str(self.data)], out=buf)
        self.assertEqual((code, js.loads(buf.getvalue())['status']), (0, 'stored'))

    def test_review_page_path_forces_type_unknown_for_hidden_and_monochrome_is_not_a_benchmark_variant(self):
        key, row = self.ask(2, 'water', states='hidden')
        self.assertEqual((row['base'], row['label']), ('unknown', 'unknown:hidden'))
        import rune_data, shadow_board
        self.assertNotIn('monochrome', rune_data.VARIANTS)
        self.assertTrue(shadow_board.novel('monochrome'))                    # a model saying monochrome never agrees with a plain reference
        with self.assertRaises(ValueError):
            rune_data.explicit('water:monochrome')

    def test_one_off_normalisation_of_saved_normal_plus_state(self):
        import normalise_states
        key, _ = self.ask(2, 'heart')
        def legacy(rows):
            rows[key].update(state='normal;go', label='heart:normal;go')
        q.change(self.review, legacy)
        self.assertEqual(len(self.learn(key)['imported']), 1)          # the legacy answer is in the portable sheet too
        [pub] = labelled.catalogue(self.public).values()
        self.assertEqual(pub['state'], 'normal;go')
        row = sheet(self.review)[key]
        self.assertEqual(row['label'], 'heart:normal;go')
        self.assertEqual(len(normalise_states.review_rows(self.review, False)), 1)
        self.assertEqual(sheet(self.review)[key]['label'], 'heart:normal;go')       # a dry run changes nothing
        self.assertEqual(normalise_states.review_rows(self.review, True)[0][1:], ('heart:normal;go', 'heart:go'))
        row = sheet(self.review)[key]
        self.assertEqual((row['state'], row['label'], row['base'], row['handling']), ('go', 'heart:go', 'heart', ORDINARY))
        self.assertEqual(normalise_states.review_rows(self.review, True), [])      # a second run changes nothing
        self.assertEqual(len(normalise_states.labelled_rows(self.public, False)), 1)
        self.assertEqual(normalise_states.labelled_rows(self.public, True)[0][1:], ('heart:normal;go', 'heart:go'))
        [pub] = labelled.catalogue(self.public).values()
        self.assertEqual((pub['state'], pub['type'], pub['handling']), ('go', 'heart', ORDINARY))
        self.assertEqual(normalise_states.labelled_rows(self.public, True), [])

    def test_pane_answer_decision_and_learn(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        decision = pane_answer.prepare(run / 'ref.png', question='Retry the drag?', review=self.review)
        self.assertEqual(decision['question'], 'Retry the drag?')
        saved = pane_answer.save(dict(key=decision['key'], answer='  no, wait  '), self.review, self.data)
        self.assertEqual(saved['answer']['answer'], 'no, wait')
        self.assertEqual(saved['learn']['imported'], 0)                # a decision is not a training label
        with self.assertRaisesRegex(ValueError, 'decision needs'):
            pane_answer.prepare(run / 'ref.png', question='  ', review=self.review)
        rune = pane_answer.prepare(run / 'ref.png', cell='4,0', review=self.review)
        out = pane_answer.save(dict(key=rune['key'], base='water', states=['normal'], handling=ORDINARY), self.review, self.data)
        self.assertEqual(out['learn']['imported'], 1)                  # the rune answer reaches the classifier

    def test_state_examples_are_one_shared_source_for_the_review_page_and_the_pane_form(self):
        info = state_examples.describe(self.review, self.data / 'examples')
        self.assertEqual(list(info), list(q.STATES))
        for state, row in info.items():                                  # the review page's own texts
            self.assertEqual(row['hint'], ui.STATE_HINTS[state])
            self.assertEqual(row['title'], ui.STATE_TITLES.get(state, state.replace('_', ' ').capitalize()))
        self.assertTrue(Path(info['locked']['image']).is_file())          # saved example in fixtures/review-states
        self.assertEqual(Path(info['locked']['image']).read_bytes(), (state_examples.ARCHIVED_EXAMPLES / 'locked.png').read_bytes())
        self.assertIsNone(info['new']['image'])                           # no example for 'new'
        self.assertEqual(info['new']['caption'], 'No example yet')
        self.assertIs(ui.STATE_HINTS, state_examples.STATE_HINTS)         # not a copy
        # a user-verified local example (a review answer) wins over the saved example, as on the review page
        key, _ = self.ask(2, 'water', states='locked')
        examples, issues = state_examples.pick(self.review, {}, [(key, q.item(self.review, key))], sheet(self.review))
        self.assertEqual(examples['locked'][:2], ('local', key))
        self.assertEqual(examples['normal'][0], 'archive')
        info = state_examples.describe(self.review, self.data / 'examples')
        self.assertEqual(Path(info['locked']['image']).read_bytes(), (self.review / 'items' / key / 'crop.png').read_bytes())
        self.assertEqual(info['locked']['caption'], 'Local user example: locked')
        self.assertIn('/image/%s/crop' % key, ui.page(self.review, key, 'token'))   # the page shows the same example

    def test_pane_prepare_carries_the_state_info_for_runes_only(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        rune = pane_answer.prepare(run / 'ref.png', cell='2,0', review=self.review)
        self.assertEqual(list(rune['state_info']), list(q.STATES))
        self.assertTrue(Path(rune['state_info']['normal']['image']).is_file())
        decision = pane_answer.prepare(run / 'ref.png', question='Retry?', review=self.review)
        self.assertIsNone(decision['state_info'])
        with patch.object(pane_answer.state_examples, 'describe', side_effect=OSError('x')):
            self.assertIsNone(pane_answer.prepare(run / 'ref.png', cell='3,0', review=self.review)['state_info'])   # never fails the question

    def test_the_review_page_runs_the_learn_step_after_a_save(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        _, [key] = ask_user.ask(run, ['1,0'], review=self.review)
        calls = []
        http = ui.server(0, self.review, run, learn=lambda review, k: calls.append((Path(review), k)))
        thread = Thread(target=lambda: http.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()
        host = f'127.0.0.1:{http.server_port}'
        def request(method, path, body=None, headers=None):
            c = HTTPConnection('127.0.0.1', http.server_port, timeout=TIMEOUT)
            try:
                c.request(method, path, body, headers or {})
                r = c.getresponse()
                return r.status, r.read()
            finally:
                c.close()
        try:
            status, html = request('GET', '/?id=' + key)
            token = re.search(rb'name="token" value="([0-9a-f]+)"', html)[1].decode()
            body = f'token={token}&id={key}&base=fire&state=normal&handling=unknown&remarks='
            status, _ = request('POST', '/save', body, {'Content-Type': 'application/x-www-form-urlencoded', 'Host': host, 'Origin': 'http://' + host})
            self.assertEqual(status, 303)
            self.assertEqual(calls, [(self.review, key)])
            self.assertEqual(sheet(self.review)[key]['source'], 'user')
        finally:
            http.shutdown()
            thread.join()
            http.server_close()

    def test_a_failing_learn_step_never_fails_the_save(self):
        run = self.data / 'run'
        run.mkdir()
        (run / 'ref.png').write_bytes(self.pre.read_bytes())
        _, [key] = ask_user.ask(run, ['1,0'], review=self.review)
        def boom(review, k): raise RuntimeError('model store missing')
        http = ui.server(0, self.review, run, learn=boom)
        thread = Thread(target=lambda: http.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()
        host = f'127.0.0.1:{http.server_port}'
        try:
            c = HTTPConnection('127.0.0.1', http.server_port, timeout=TIMEOUT)
            c.request('GET', '/?id=' + key); token = re.search(rb'name="token" value="([0-9a-f]+)"', c.getresponse().read())[1].decode(); c.close()
            c = HTTPConnection('127.0.0.1', http.server_port, timeout=TIMEOUT)
            c.request('POST', '/save', f'token={token}&id={key}&base=fire&state=normal&handling=unknown&remarks=',
                      {'Content-Type': 'application/x-www-form-urlencoded', 'Host': host, 'Origin': 'http://' + host})
            self.assertEqual(c.getresponse().status, 303)
            c.close()
            self.assertEqual(sheet(self.review)[key]['base'], 'fire')
        finally:
            http.shutdown()
            thread.join()
            http.server_close()


class NewClasses(Base):
    """A user answer for a state the frozen benchmark does not know trains the model (work order 45)."""

    def predict(self, n):
        folder = active(self.data / 'cells')
        rows = json.loads((folder / 'rows.json').read_bytes())
        with np.load(folder / 'model.npz', allow_pickle=False) as model:
            x = model['x']
        return rows[int(np.argmin(np.linalg.norm(x - features(self.tiles[n]), axis=1)))]['label']

    def test_a_user_answer_with_a_new_state_trains_and_is_predicted(self):
        key, _ = self.ask(2, 'wood', 'locked')
        result = self.learn(key)
        [fit] = result['fits']
        self.assertTrue(fit['promoted'])
        [a] = fit['answers']
        self.assertEqual((a['status'], a['label'], a['exemplars_before'], a['exemplars_after']), ('trained', 'wood:locked', 0, 1))
        self.assertEqual(self.predict(2), 'wood:locked')
        text = learn.summary(result)
        self.assertIn("trained (class wood:locked, exemplars 0 -> 1)", text)
        self.assertNotIn('no new training data', text)
        # the benchmark of the known classes is the same as before
        scores = json.loads((active(self.data / 'cells') / 'scores.json').read_bytes())['metrics']
        self.assertEqual(scores, {k: list(v) for k, v in self.metrics.items()})
        self.assertEqual(self.predict(0), 'water:normal')
        self.assertEqual(self.predict(1), 'heart:normal')

    def test_a_multi_state_answer_is_one_class_of_its_own(self):
        key, _ = self.ask(2, 'wood', ['locked', 'disaster_mark'])
        result = self.learn(key)
        self.assertEqual([a['label'] for a in result['fits'][0]['answers']], ['wood:locked;disaster_mark'])
        self.assertEqual(self.predict(2), 'wood:locked;disaster_mark')
        folder = active(self.data / 'cells')
        with np.load(folder / 'model.npz', allow_pickle=False) as model:
            self.assertEqual((str(model['base'][-1]), str(model['variant'][-1])), ('wood', 'locked;disaster_mark'))

    def test_a_non_user_label_of_a_new_class_is_refused(self):
        key, _ = self.ask(2, 'wood', 'locked')
        self.learn(key, fit=False)
        rows = [(k, dict(r, source='outcome-verified'), v) for k, r, v in labelled.training(self.public, 'cells')]
        self.assertEqual(rows[0][1]['label'], 'wood:locked')
        with patch.object(retrain, 'candidates', return_value=iter(rows)), retrain.locked(self.data / 'cells'):
            self.assertFalse(retrain.fit('cells', self.data / 'cells', self.review))
        [o] = retrain.OUTCOMES.values()
        self.assertEqual(o['status'], 'refused')
        self.assertIn('not a user answer', o['reason'])
        self.assertEqual(self.version(), 'v1')

    def test_a_class_name_that_cannot_be_a_label_is_not_trainable_with_the_reason(self):
        info = dict(kind='cells', col=2, row=0, run='test', frame=self.frame, files={'pre': str(self.pre)}, flags=[])
        key = record(self.review, self.tiles[2], info)
        register(self.review, [key])
        human_label(self.review, key, dict(base='wood', state=['new'], new_state='a:b', handling=ORDINARY))
        result = self.learn(key)
        [a] = result['fits'][0]['answers']
        self.assertEqual(a['status'], 'held')   # work order 86: `a:b` is no plain identifier: held (stored, never trained), with the reason
        self.assertIn('held: needs a state name', a['reason'])
        text = learn.summary(result)
        self.assertIn('HELD', text)
        self.assertNotIn('no new training data', text)
        self.assertEqual(self.version(), 'v1')

    def test_a_known_class_answer_still_reports_exemplar_counts(self):
        key, _ = self.ask(2, 'water')
        [a] = self.learn(key)['fits'][0]['answers']
        self.assertEqual((a['status'], a['exemplars_before'], a['exemplars_after']), ('trained', 1, 2))
        again = self.learn(key)
        self.assertEqual(again['fits'][0]['answers'][0]['status'], 'already trained')

    def test_a_new_class_with_enough_samples_gets_its_own_holdout(self):
        keys = [self.ask(n, 'wood', 'locked')[0] for n in (2, 3, 4, 5)]
        result = self.learn()
        answers = {a['id']: a for a in result['fits'][0]['answers']}
        self.assertEqual(sorted(a['status'] for a in answers.values()), ['held', 'trained', 'trained', 'trained'])
        held = [a for a in answers.values() if a['status'] == 'held']
        self.assertIn('holdout of new class', held[0]['reason'])
        store = self.data / 'cells/models'
        extra = json.loads((store / 'extra-holdout.json').read_bytes())
        self.assertEqual(len(extra), 1)
        rows = json.loads((active(self.data / 'cells') / 'rows.json').read_bytes())
        self.assertEqual(sum(r['label'] == 'wood:locked' for r in rows), 3)
        self.assertNotIn(extra[0]['crop_hash'], [r['crop_hash'] for r in rows])
        # the next fit does not train the held-out crop and the protected class stays predicted
        again = self.learn()
        self.assertEqual(sorted(a['status'] for a in again['fits'][0]['answers']), ['already trained'] * 3 + ['held'])
        self.assertEqual(len(keys), 4)

    def test_consumers_treat_a_new_variant_as_special(self):
        import shadow_board as sb
        self.assertTrue(sb.special('locked;disaster_mark') and sb.special('locked') and sb.special('shocked'))
        self.assertFalse(sb.special('normal') or sb.special('enhanced'))
        self.assertTrue(sb.novel('locked') and not sb.novel('shocked'))
        import sys
        scripts = Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'
        sys.path.insert(0, str(scripts))
        self.addCleanup(sys.path.remove, str(scripts))
        import freeze_live
        row = ' | '.join(['wood:locked;disaster_mark 0.900'] * 6)
        cells_ = freeze_live.parse_shadow('\n'.join([row] * 5))
        self.assertTrue(all(c[0] == '?' for r in cells_ for c in r))

    def test_shadow_board_never_agrees_a_new_variant_with_a_plain_reference(self):
        import shadow_board as sb
        model = self.data / 'shadow-model.npz'
        np.savez_compressed(model, version=1, x=np.stack([features(t) for t in self.tiles[:1]]), base=np.array(['wood']),
                            variant=np.array(['locked']), frame_hash=np.array(['z']))
        log = self.data / 'log.txt'
        log.write_text('\n'.join(f'[TOS] BOARD_ROW{r}=' + ','.join(['Wood'] * 6) for r in range(5)), encoding='utf-8')
        out = self.data / 'shadow'
        out.mkdir()
        with patch.object(sb, 'rune_path', return_value=model):
            obs = sb.observe(self.pre, log=log, data=out)
        s = obs['comparisons']['recognizer']
        self.assertEqual((s['agree'], len(s['disagreements'])), (0, 30))
        self.assertTrue(all(c['special'] for c in obs['cells']))


class HeldFile(unittest.TestCase):
    """Work order 106: the cleanup of a test folder survives a file that another program still holds."""

    def test_a_held_file_is_retried_then_removed_and_never_raises(self):
        folder = Path(tempfile.mkdtemp())
        (folder / 'models').mkdir()
        held = open(folder / 'models' / 'model.npz', 'wb')
        try:
            Thread(target=lambda: (time.sleep(0.6), held.close())).start()
            self.assertTrue(remove_tree(folder, attempts=40, delay=0.1))   # on Windows the first tries fail with WinError 32
        finally:
            held.close()
            shutil.rmtree(folder, ignore_errors=True)
        self.assertFalse(folder.exists())

    def test_a_file_that_stays_held_is_reported_not_raised(self):
        folder = Path(tempfile.mkdtemp())
        held = open(folder / 'model.npz', 'wb')
        try:
            with patch.object(sys, 'stderr', new=__import__('io').StringIO()) as err:
                gone = remove_tree(folder, attempts=3, delay=0.01)
            if sys.platform == 'win32':
                self.assertFalse(gone)
                self.assertIn('could not remove', err.getvalue())
            else:
                self.assertTrue(gone)   # a held file can be unlinked here
        finally:
            held.close()
            shutil.rmtree(folder, ignore_errors=True)
        self.assertFalse(folder.exists())

    def test_the_learn_base_removes_its_folder_through_remove_tree(self):
        calls = []
        real = remove_tree

        class Probe(Base):
            def test_probe(self):
                calls.append(self.data)
                (self.data / 'marker.txt').write_text('x')

        def spy(path, *args, **kwargs):
            calls.append(('removed', Path(path)))
            return real(path, *args, **kwargs)
        with patch.object(sys.modules[__name__], 'remove_tree', spy):
            result = unittest.TextTestRunner(stream=__import__('io').StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Probe))
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        folder = calls[0]
        self.assertIn(('removed', folder), calls)
        self.assertFalse(folder.exists())


class BackgroundFit(unittest.TestCase):
    """Work order 109 (issue #72, review 106 Low 1): a test waits for the processes that it started before its temp folder is removed."""

    def test_a_process_that_the_test_started_is_waited_for_before_the_folder_is_removed(self):
        # stands for the background fit of learn.py: it needs a moment, then makes a folder below the test folder (the fit made `cells/models` again after the cleanup)
        script = 'import sys, time; time.sleep(1.5); import os; os.makedirs(os.path.join(sys.argv[1], "cells", "models2"), exist_ok=True)'
        seen = []
        outer = []

        class Probe(Base):
            def test_probe(self):
                outer.append(self)
                self.assertTrue(issubclass(subprocess.Popen, REAL_POPEN) and subprocess.Popen is not REAL_POPEN, 'Popen is tracked while a test of the base runs')
                subprocess.Popen([sys.executable, '-B', '-c', script, str(self.data)])   # the test ends while this runs

        real = remove_tree

        def spy(path, *args, **kwargs):
            probe = outer[0]
            seen.append(([proc.poll() for proc in probe.started], (Path(path) / 'cells' / 'models2').exists()))
            return real(path, *args, **kwargs)
        with patch.object(sys.modules[__name__], 'remove_tree', spy):
            result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Probe))
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(len(seen), 1)
        codes, made = seen[0]
        self.assertEqual(len(codes), 1)
        self.assertEqual(codes, [0], 'the process had ended (exit 0) when the folder was removed: the cleanup waited for it')
        self.assertTrue(made, 'its folder was made before the removal, so the removal did not run under it and nothing was made again after it')
        self.assertFalse(outer[0].data.exists())
        self.assertIs(subprocess.Popen, REAL_POPEN, 'the patch is undone after the test')

    def test_a_process_that_runs_out_of_the_limit_is_ended_through_its_own_handle_and_named(self):
        proc = REAL_POPEN([sys.executable, '-B', '-c', 'import time; time.sleep(120)'])
        try:
            with patch.object(sys, 'stderr', new=io.StringIO()) as err:
                ended = wait_for_children([proc], limit=0.2)
            self.assertEqual(ended, [proc])
            self.assertIsNotNone(proc.poll(), 'ended through proc.kill(), the handle that this test holds')
            self.assertIn('ended through its handle', err.getvalue())
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_a_process_that_had_to_be_ended_fails_the_cleanup_as_a_timeout(self):
        proc = REAL_POPEN([sys.executable, '-B', '-c', 'import time; time.sleep(120)'])
        try:
            with patch.object(sys, 'stderr', new=io.StringIO()):
                with self.assertRaises(subprocess.TimeoutExpired) as caught:
                    finish_children([proc], limit=0.2)
            self.assertIn('timed out', str(caught.exception))
            self.assertIsNotNone(proc.poll())
            finish_children([REAL_POPEN([sys.executable, '-B', '-c', 'pass'])])   # a process that ends in time: no error
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_a_process_that_ended_in_time_is_not_reported(self):
        proc = REAL_POPEN([sys.executable, '-B', '-c', 'pass'])
        self.assertEqual(wait_for_children([proc]), [])
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(wait_for_children([]), [])


if __name__ == '__main__':
    unittest.main()
