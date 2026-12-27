"""Offline rune rule checks with a private queue, archive and portable dataset."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

import known_states as ks
import labelled
from feedback import record
from review_queue import ORDINARY, change, human_label, item, register, sheet
from rune_data import cells, digest


class RulesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.review = self.data / 'review'
        self.public = self.data / 'labelled'
        self.pre = self.data / 'pre.png'
        self.board = np.zeros((2340, 1080, 3), np.uint8)
        self.tiles = list(cells(self.board))
        for n, tile in enumerate(self.tiles):
            tile[:] = (23, 200-n, 10+n)
        self.tiles[-1][:] = self.tiles[0]  # Same pixels in two distinct positions.
        self.assertTrue(cv2.imwrite(str(self.pre), self.board))
        self.frame = digest(self.pre)

    def add(self, n, base, states, handling=ORDINARY, **extra):
        meta = dict(kind='cells', col=n % 6, row=n // 6, run='test', frame=self.frame,
                    files={'pre': str(self.pre)}, flags=[], **extra)
        key = record(self.review, self.tiles[n], meta)
        register(self.review, [key])
        row = human_label(self.review, key, dict(base=base, state=states, handling=handling))
        return key, row

    def rules(self):
        return ks.KnownStates(self.review)

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            status = ks.main(['--review', str(self.review), *args])
        return status, json.loads(out.getvalue())

    def test_exact_state_and_crop(self):
        colors = ['water', 'fire', 'wood', 'light', 'dark', 'heart']
        states = ['normal', 'enhanced', 'elf_mark', 'disaster_mark', ['enhanced', 'disaster_mark'], 'weathered']
        for n, (base, state) in enumerate(zip(colors, states)):
            self.add(n, base, state, 'do not touch' if n == 5 else ORDINARY)
        rules = self.rules()
        for n, token in enumerate(('w', 'f', 'g', 'l', 'd', 'h!')):
            ok, png = cv2.imencode('.png', self.tiles[n]); self.assertTrue(ok)
            self.assertEqual(rules.lookup_crop(png.tobytes(), disguise_ruled_out=True).token, token)
            state = 'disaster_mark;enhanced' if n == 4 else states[n]
            self.assertEqual(rules.lookup(colors[n], state).token, token)
        self.assertIsNone(rules.lookup('wood', 'elf_mark;iced').token)
        self.assertIsNone(rules.lookup('fire', 'elf_mark').token)
        key = next(iter(sheet(self.review)))
        self.assertEqual(self.cli('--crop', str(self.review / 'items' / key / 'crop.png'), '--disguise-ruled-out')[0], 0)
        self.tiles[0][0, 0, 0] ^= 1
        self.assertIsNone(rules.lookup_crop(cv2.imencode('.png', self.tiles[0])[1].tobytes(), disguise_ruled_out=True).token)

    def test_covered_needs_one_unconflicted_user_answer(self):
        self.add(0, 'water', 'shocked', 'do not touch')
        ok, png = cv2.imencode('.png', self.tiles[0]); self.assertTrue(ok)
        self.assertEqual(self.rules().covered(png.tobytes()), (True, ''))
        ok, other = cv2.imencode('.png', self.tiles[1]); self.assertTrue(ok)
        self.assertFalse(self.rules().covered(other.tobytes())[0])
        self.add(29, 'fire', 'shocked', 'do not touch')  # same pixels as cell 0, different label
        self.assertFalse(self.rules().covered(png.tobytes())[0])

    def test_unknown_and_unrepresented_conditions_stop(self):
        for n, (state, handling) in enumerate((('enhanced', 'unknown'), ('iced', 'must clear'),
                ('curse', 'must not clear'), ('normal', 'clear only if useful'), ('frozen', ORDINARY),
                (['elf_mark', 'iced'], ORDINARY))):
            self.add(n, 'fire', state, handling)
        self.add(6, 'unknown', 'fogged', 'do not touch')
        rules = self.rules()
        for state in ('enhanced', 'iced', 'curse', 'normal', 'frozen', 'elf_mark;iced'):
            self.assertIsNone(rules.lookup('fire', state).token)
        self.assertIsNone(rules.lookup('unknown', 'fogged').token)
        self.assertEqual(self.cli('--cell', 'fire', 'enhanced')[0], 1)

    def test_only_verified_recognition_answers(self):
        key, r = self.add(0, 'fire', 'enhanced')
        def update(**fields):
            change(self.review, lambda rows: rows.update({key: dict(r, **fields)}))
        for fields in (dict(source='visual'), dict(source='user-chat'), dict(who='agent'), dict(answer='decision')):
            update(**fields)
            self.assertIsNone(self.rules().lookup('fire', 'enhanced').token)
        update(source='outcome')
        self.assertTrue(labelled.publish_crop(self.public, item(self.review, key), self.review / 'items' / key / 'crop.png',
                        base='fire', state='enhanced', handling=ORDINARY, name='', source='outcome-verified', when=r['time']))
        self.assertIsNone(self.rules().lookup('fire', 'enhanced').token)
        update(evidence=str(self.data / 'wrong.png'))
        code, answer = self.cli('--cell', 'fire', 'enhanced')
        self.assertEqual(code, 1); self.assertIn('skipped alone', answer['reason'])   # work order 62: skipped alone, not an invalid store

    def test_correction_portable_only_and_tied_conflict(self):
        key, r = self.add(0, 'light', 'enhanced')
        self.assertTrue(labelled.persist(self.review, r, self.public))
        self.assertEqual(ks.KnownStates(self.data / 'absent').lookup('light', 'enhanced').token, 'l')
        other = dict(r, base='dark', state='weathered', label='dark:weathered', handling='do not touch')
        def save(when):
            change(self.review, lambda rows: rows.update({key: dict(other, time=when)}))
        save('2099-01-01T00:00:00+00:00')
        rules = self.rules()
        self.assertIsNone(rules.lookup('light', 'enhanced').token)
        self.assertEqual(rules.lookup('dark', 'weathered').token, 'd!')
        save(r['time'])
        for base, state in (('light', 'enhanced'), ('dark', 'weathered')):
            self.assertIsNone(self.rules().lookup(base, state).token)

    def test_disagreement_between_samples_has_no_winner(self):
        self.add(0, 'wood', 'elf_mark'); self.add(1, 'wood', 'elf_mark', 'do not touch')
        self.assertIsNone(self.rules().lookup('wood', 'elf_mark').token)
        self.add(29, 'dark', 'enhanced')  # Same pixels as the wood sample.
        rules = self.rules()
        for base, state in (('wood', 'elf_mark'), ('dark', 'enhanced')):
            self.assertIsNone(rules.lookup(base, state).token)
        self.assertIsNone(rules.lookup_crop(cv2.imencode('.png', self.tiles[0])[1].tobytes(), disguise_ruled_out=True).token)

    def test_unsupported_concealed_states_still_stop(self):
        for n, state in enumerate(('hidden', 'monochrome', 'disguised', 'fogged', 'hurricane')):
            self.add(n, 'fire', state, 'do not touch')
        rules = self.rules()
        for n, state in enumerate(('hidden', 'monochrome', 'disguised', 'fogged', 'hurricane')):
            self.assertIsNone(rules.lookup('fire', state).token)
            self.assertIsNone(rules.lookup_crop(cv2.imencode('.png', self.tiles[n])[1].tobytes(), disguise_ruled_out=True).token)

    def test_no_touch_token_must_cover_all_states(self):
        for n, states in enumerate(('shattered', ['frozen', 'weathered'], 'shocked', ['enhanced', 'thorn'])):
            with self.subTest(states=states):
                _, row = self.add(n, 'water', states, 'do not touch')
                code, result = self.cli('--cell', 'water', row['state'])
                self.assertEqual((code, result['token']), (1, None))
        _, safe = self.add(4, 'water', ['enhanced', 'weathered'], 'do not touch')
        self.assertEqual(self.rules().lookup('water', safe['state']).token, 'w!')

    def test_same_fire_pixels_require_independent_current_assurance(self):
        key, _ = self.add(0, 'fire', 'normal')  # No saved disguise label.
        path = self.review / 'items' / key / 'crop.png'
        png = path.read_bytes()
        rules = self.rules()
        self.assertIsNone(rules.lookup_crop(png).token)
        self.assertEqual(self.cli('--crop', str(path))[0], 1)
        self.assertIsNone(rules.lookup_crop(png, disguise_ruled_out='false').token)
        self.assertEqual(rules.lookup_crop(png, disguise_ruled_out=True).token, 'f')
        code, result = self.cli('--crop', str(path), '--disguise-ruled-out')
        self.assertEqual((code, result['token']), (0, 'f'))

    def test_legacy_chat_export_has_no_page_provenance(self):
        key, r = self.add(0, 'water', 'enhanced')
        chat = dict(r, source='user-chat')
        change(self.review, lambda rows: rows.update({key: chat}))
        crop = self.review / 'items' / key / 'crop.png'
        # The former exporter wrote exactly this source for both page and chat answers.
        self.assertTrue(labelled.publish_crop(self.public, item(self.review, key), crop,
                        base='water', state='enhanced', handling=ORDINARY, name='', source='user-verified', when=r['time']))
        for queue in (self.review, self.data / 'absent'):
            with self.subTest(queue=queue.name):
                self.assertIsNone(ks.KnownStates(queue).lookup('water', 'enhanced').token)
        self.assertFalse(labelled.persist(self.review, chat, self.public))
        # Changing the caller's copy of the source does not create a page answer.
        with self.assertRaises(ValueError):
            labelled.persist(self.review, r, self.public)
        fresh = human_label(self.review, key, dict(base='water', state='enhanced', handling=ORDINARY))
        self.assertEqual(self.rules().lookup('water', 'enhanced').token, 'w')
        self.assertTrue(labelled.persist(self.review, fresh, self.public))
        self.assertEqual(ks.KnownStates(self.data / 'absent').lookup('water', 'enhanced').token, 'w')

    def test_portable_copy_cannot_bypass_question_repair(self):
        from ask_user import ask
        summary, (key,) = ask(self.data, ['1,1'], image='pre.png', review=self.review)
        row = human_label(self.review, key, dict(base='fire', state='enhanced', handling=ORDINARY))
        self.assertTrue(labelled.persist(self.review, row, self.public))
        self.assertEqual(self.rules().lookup('fire', 'enhanced').token, 'f')
        Path(summary).write_text('Damaged question summary.', encoding='utf-8')
        rules = self.rules()
        self.assertIsNone(rules.lookup('fire', 'enhanced').token)
        self.assertIsNone(rules.lookup_crop((self.review / 'items' / key / 'crop.png').read_bytes(), disguise_ruled_out=True).token)

    def test_ambiguous_export_cannot_confirm_or_revive_a_stale_local_answer(self):
        key, row = self.add(0, 'water', 'enhanced')
        crop = self.review / 'items' / key / 'crop.png'
        self.assertTrue(labelled.publish_crop(self.public, item(self.review, key), crop, base='fire',
                        state='enhanced', handling=ORDINARY, name='', source='user-verified', when=row['time']))
        for stamp in (row['time'], '2000-01-01T00:00:00+00:00'):
            change(self.review, lambda rows: rows[key].update(time=stamp))
            rules = self.rules()
            self.assertIsNone(rules.lookup('water', 'enhanced').token)
            self.assertIsNone(rules.lookup('fire', 'enhanced').token)
        human_label(self.review, key, dict(base='water', state='enhanced', handling=ORDINARY))
        self.assertEqual(self.rules().lookup('water', 'enhanced').token, 'w')

    def test_matching_saved_page_allows_legacy_upgrade(self):
        key, row = self.add(0, 'wood', 'elf_mark')
        self.assertTrue(labelled.publish_crop(self.public, item(self.review, key), self.review / 'items' / key / 'crop.png',
                        base='wood', state='elf_mark', handling=ORDINARY, name='', source='user-verified', when=row['time']))
        self.assertIsNone(ks.KnownStates(self.data / 'absent').lookup('wood', 'elf_mark').token)
        self.assertEqual(self.rules().lookup('wood', 'elf_mark').token, 'g')
        self.assertTrue(labelled.persist(self.review, row, self.public))
        self.assertFalse(labelled.persist(self.review, row, self.public))
        self.assertEqual(ks.KnownStates(self.data / 'absent').lookup('wood', 'elf_mark').token, 'g')

    def test_duplicate_item_ids_cannot_publish_a_stale_or_tied_sample(self):
        key, first = self.add(0, 'water', 'normal')
        self.assertTrue(labelled.publish_crop(self.public, item(self.review, key), self.review / 'items' / key / 'crop.png',
                        base='water', state='normal', handling=ORDINARY, name='', source='user-verified', when=first['time']))
        legacy = (self.public / 'labels.csv').read_bytes()
        later_key, second = self.add(0, 'water', 'shattered', 'do not touch', collector='second pass')
        self.assertNotEqual(later_key, key)
        change(self.review, lambda rows: rows[later_key].update(time=first['time']))
        for candidate in (first, sheet(self.review)[later_key]):
            with self.assertRaisesRegex(ValueError, 'same time'):
                labelled.persist(self.review, candidate, self.public)
        change(self.review, lambda rows: rows[later_key].update(time=second['time']))
        self.assertFalse(labelled.persist(self.review, first, self.public))
        self.assertEqual((self.public / 'labels.csv').read_bytes(), legacy)
        self.assertIsNone(ks.KnownStates(self.data / 'absent').lookup('water', 'normal').token)
        self.assertTrue(labelled.persist(self.review, second, self.public))
        self.assertEqual(next(iter(labelled.catalogue(self.public).values()))['state'], 'shattered')
        rules = ks.KnownStates(self.data / 'absent')
        self.assertIsNone(rules.lookup('water', 'normal').token)
        self.assertIsNone(rules.lookup('water', 'shattered').token)

    def test_old_tie_does_not_block_newest_page_in_a_batch(self):
        key, _ = self.add(0, 'water', 'normal')
        second_key, _ = self.add(0, 'fire', 'normal', collector='second')
        self.add(0, 'dark', 'weathered', 'do not touch', collector='third')
        def tie_old(rows):
            for old in (key, second_key): rows[old]['time'] = '2000-01-01T00:00:00+00:00'
        change(self.review, tie_old)
        results = [labelled.persist(self.review, row, self.public) for row in sheet(self.review).values()]
        self.assertEqual(results, [False, False, True])
        self.assertEqual(ks.KnownStates(self.data / 'absent').lookup('dark', 'weathered').token, 'd!')

    def test_corrupt_evidence_never_supplies_rule(self):
        key, r = self.add(0, 'dark', 'enhanced')
        self.assertTrue(labelled.persist(self.review, r, self.public))
        self.pre.write_bytes(b'replaced')
        self.assertEqual(self.cli('--cell', 'dark', 'enhanced')[0], 1)
        portable = next((self.public / 'crops').iterdir()); portable.write_bytes(b'damaged')
        with self.assertRaises(ValueError):
            ks.KnownStates(self.data / 'absent')

    def other_frame(self, name, shade):
        """A second source frame (another file) and its cell tiles."""
        board = np.zeros((2340, 1080, 3), np.uint8)
        tiles = list(cells(board))
        for n, tile in enumerate(tiles):
            tile[:] = (shade, 90 + n, 200 - n)
        path = self.data / name
        self.assertTrue(cv2.imwrite(str(path), board))
        return path, tiles, digest(path)

    def add_on(self, path, tiles, frame, n, base, states, handling=ORDINARY):
        meta = dict(kind='cells', col=n % 6, row=n // 6, run='test', frame=frame, files={'pre': str(path)}, flags=[])
        key = record(self.review, tiles[n], meta)
        register(self.review, [key])
        return key, human_label(self.review, key, dict(base=base, state=states, handling=handling))

    def test_changed_or_missing_source_frame_skips_that_answer_alone(self):
        """Work order 62 (case f): the overwritten source frame of ONE answer must not make the whole store invalid."""
        path2, tiles2, frame2 = self.other_frame('pre2.png', 11)
        path3, tiles3, frame3 = self.other_frame('pre3.png', 12)
        good, _ = self.add(0, 'water', 'sticky', 'do not touch')
        bad, _ = self.add_on(path2, tiles2, frame2, 3, 'heart', 'sticky', 'do not touch')
        gone, _ = self.add_on(path3, tiles3, frame3, 4, 'fire', 'enhanced')
        path2.write_bytes(b'overwritten by a later capture')   # the changed frame
        path3.unlink()                                         # the missing frame
        rules = self.rules()
        self.assertEqual(sorted(k for k, _ in rules.skipped), sorted([bad, gone]))
        self.assertEqual(rules.lookup('water', 'sticky').handling, 'do not touch')   # the good answer is in use
        self.assertEqual(rules.lookup('water', 'sticky').reason, 'unknown or unsupported rule')
        self.assertIn(self.rules().covered(cv2.imencode('.png', self.tiles[0])[1].tobytes())[0], (True,))
        self.assertFalse(rules.covered(cv2.imencode('.png', tiles2[3])[1].tobytes())[0])   # the skipped one gives no rule
        lines = rules.skipped_lines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(line.startswith('warning: saved answer ') and 'skipped alone' in line for line in lines))

    def test_skipped_answer_blocks_an_older_answer_of_the_same_cell(self):
        """Strict: a newer answer that is skipped must not let the older answer of that cell come back."""
        key, r = self.add(0, 'water', 'enhanced')
        newer = dict(r, base='dark', label='dark:enhanced', time='2099-01-01T00:00:00+00:00')
        change(self.review, lambda rows: rows.update({key: newer}))
        self.assertEqual(self.rules().lookup('dark', 'enhanced').handling, ORDINARY)
        self.pre.write_bytes(b'replaced')
        rules = self.rules()
        self.assertEqual([k for k, _ in rules.skipped], [key])
        self.assertIsNone(rules.lookup('dark', 'enhanced').token)
        self.assertIsNone(rules.lookup('water', 'enhanced').token)

    def test_a_bad_time_skips_that_answer_alone(self):
        good, _ = self.add(0, 'water', 'sticky', 'do not touch')
        bad, row = self.add(3, 'heart', 'sticky', 'do not touch')
        change(self.review, lambda rows: rows.update({bad: dict(row, time='not a time')}))
        rules = self.rules()
        self.assertEqual([k for k, _ in rules.skipped], [bad])
        self.assertEqual(rules.kind_handling('sticky'), ('do not touch', ''))

    def test_audit_lists_skipped_answers(self):
        path2, tiles2, frame2 = self.other_frame('pre2.png', 11)
        self.add(0, 'water', 'sticky', 'do not touch')
        bad, _ = self.add_on(path2, tiles2, frame2, 3, 'heart', 'sticky', 'do not touch')
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ks.main(['--audit', '--review', str(self.review)]), 0)
        self.assertIn('0 of 2 saved answers skipped', out.getvalue())
        path2.write_bytes(b'overwritten')
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ks.main(['--audit', '--review', str(self.review)]), 1)
        text = out.getvalue()
        self.assertIn(bad[:12] + ' heart:sticky', text)
        self.assertIn('SKIPPED (Source frame changed.)', text)
        self.assertIn('1 of 2 saved answers skipped', text)

    def test_the_answer_for_a_state_names_the_kind_for_any_cell(self):
        """Work order 62: one answer of state S (any cell) gives the handling of S and its crop becomes an exemplar of S."""
        rules = self.rules()
        self.assertEqual(rules.kind_handling('sticky'), (None, 'no user answer for the state sticky'))
        self.add(0, 'water', 'sticky', 'do not touch'); self.add(1, 'heart', 'sticky', 'do not touch')
        self.add(2, 'dark', ['sticky', 'enhanced'], 'must not clear')   # a combination says nothing about sticky alone
        rules = self.rules()
        self.assertEqual(rules.kind_handling('sticky'), ('do not touch', ''))
        self.assertEqual(sorted(base for base, _ in rules.exemplars_with_base('sticky')), ['heart', 'water'])
        self.assertTrue(all(crop.shape == (180, 180, 3) for crop in rules.exemplars('sticky')))
        self.assertEqual(rules.exemplars('shot'), [])
        self.add(3, 'fire', 'sticky', 'must not clear')              # two handlings: no rule
        self.assertIn('different handling', self.rules().kind_handling('sticky')[1])

    def test_unknown_handling_and_conflicts_give_no_kind_rule(self):
        self.add(0, 'water', 'shot', 'unknown')
        self.assertEqual(self.rules().kind_handling('shot'), (None, 'the user answer for the state shot has no handling rule'))
        self.add(29, 'fire', 'sticky', 'do not touch')   # same pixels as cell 0 with another label: a conflict
        self.assertIn('conflicting', self.rules().kind_handling('shot')[1])
        self.assertEqual(self.rules().exemplars('shot'), [])


class HoldWithoutLearn(unittest.TestCase):
    """Review 62 L: reading the learn hold must not import learn (model code, onnxruntime, OCR)."""

    def test_known_states_does_not_import_learn_and_reads_the_hold_file(self):
        import subprocess
        import sys
        out = subprocess.run([sys.executable, '-c', 'import known_states, sys; print("learn" in sys.modules)'],
                             capture_output=True, text=True, cwd=str(Path(__file__).parent))
        self.assertEqual(out.stdout.strip(), 'False', out.stderr)
        from unittest.mock import patch
        line = {'id': 'a' * 64, 'who': 'user', 'time': '2026-12-10T10:00:00+00:00'}
        with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules):
            sys.modules.pop('learn', None)
            hold = Path(folder) / 'hold.json'
            with patch.object(ks, 'HOLD_FILE', hold):
                self.assertFalse(ks.is_held(line))                                  # no file: nothing is held
                hold.write_text(json.dumps({'items': {'a' * 64: {'answer_time': line['time'], 'reason': 't'}}}), encoding='utf-8')
                self.assertTrue(ks.is_held(line))
                self.assertFalse(ks.is_held(dict(line, time='2026-12-10T11:00:00+00:00')))   # a newer answer lifts the hold
                self.assertFalse(ks.is_held(dict(line, who='page')))
                hold.write_text('{ not json', encoding='utf-8')
                self.assertTrue(ks.is_held(line), 'an unreadable hold file fails closed')



class Folder(unittest.TestCase):
    def test_the_checks_read_the_copy_that_the_caller_names(self):
        """Issue #176: TOS_REVIEW, as board_answers.py; without it the folder of this checkout, as before. The tools that write have their own default (review_queue.REVIEW), and it does not move."""
        import os
        import subprocess
        import sys
        here = Path(ks.__file__).resolve().parents[2] / 'phone/datasets/review'
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / 'review'
            for given, read in (('', here), (str(copy), copy)):
                out = subprocess.run([sys.executable, '-B', '-c', 'import known_states, review_queue; print(known_states.REVIEW); print(review_queue.REVIEW); print(known_states.KnownStates().review)'],
                                     capture_output=True, text=True, cwd=str(Path(ks.__file__).parent), env={**os.environ, 'TOS_REVIEW': given})
                self.assertEqual([Path(line) for line in out.stdout.splitlines()], [read, here, read], out.stderr)


if __name__ == '__main__':
    unittest.main()
