"""Work order 66 (backlog C2): with TOS_EVAL_SANDBOX set, no tool writes into the user's real review store. No phone."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ask_user
import feedback
import labelled
import learn
import pane_answer
import retrain
import review_queue as q

MARK = {q.SANDBOX_ENV: '1'}


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.main = Path(self.tmp.name) / 'main'
        self.wt = Path(self.tmp.name) / 'main-wt' / 'x'
        (self.main / '.git' / 'worktrees' / 'x').mkdir(parents=True)
        self.wt.mkdir(parents=True)
        (self.wt / '.git').write_text(f'gitdir: {self.main.as_posix()}/.git/worktrees/x\n', encoding='utf-8')
        self.real = self.main / 'phone/datasets/review'
        self.mine = self.wt / 'phone/datasets/review'
        for target in (patch.object(q, 'REPO', self.wt), patch.object(q, 'REVIEW', self.mine)):
            target.start()
            self.addCleanup(target.stop)

    def test_the_marker_refuses_the_real_store_of_the_checkout_and_of_the_main_folder(self):
        with patch.dict(os.environ, MARK):
            for bad in (None, self.mine, self.real, self.real / 'items', self.real / '..' / 'review'):
                with self.subTest(bad), self.assertRaisesRegex(q.SandboxRefused, 'TOS_EVAL_SANDBOX'):
                    q.store(bad)
            own = Path(self.tmp.name) / 'own-review'
            self.assertEqual(q.store(own), own)

    def test_without_the_marker_or_with_zero_nothing_changes(self):
        for value in (None, '', '0'):
            with patch.dict(os.environ, MARK):
                if value is None:
                    os.environ.pop(q.SANDBOX_ENV)
                else:
                    os.environ[q.SANDBOX_ENV] = value
                self.assertEqual(q.store(self.real), self.real)
                self.assertEqual(q.store(), self.mine)

    def test_every_writer_refuses_before_it_writes_anything(self):
        with patch.dict(os.environ, MARK):
            for real in (self.mine, self.real):
                with self.subTest(real):
                    with self.assertRaises(q.SandboxRefused):
                        q.register(real, ['a' * 64])
                    with self.assertRaises(q.SandboxRefused):
                        q.change(real, lambda rows: None)
                    with self.assertRaises(q.SandboxRefused):
                        feedback.record(real, None, {})
                    with self.assertRaises(q.SandboxRefused):
                        ask_user.ask(Path(self.tmp.name), ['0,0'], review=real)
                    with self.assertRaises(q.SandboxRefused):
                        pane_answer.save({'key': 'a' * 64}, review=real)
            self.assertFalse(self.mine.exists() or self.real.exists(), 'a refused write must not even make the folder')

    def test_an_own_folder_still_works_in_a_sandbox_run(self):
        own = Path(self.tmp.name) / 'own-review'
        with patch.dict(os.environ, MARK):
            self.assertEqual(q.register(own, ['b' * 64]), 1)
        self.assertIn('b' * 64, q.sheet(own))

    def test_labelled_data_and_the_model_store_are_guarded_too(self):
        # review 66 M1: an own --review with the default --datasets must not write the real labelled data or models
        own = Path(self.tmp.name) / 'own-datasets'
        with patch.dict(os.environ, MARK):
            for data in (self.wt / 'phone/datasets', self.main / 'phone/datasets', self.mine.parent):
                for call in (lambda: q.guard_data(data / 'labelled'),
                             lambda: learn.learn(review=Path(self.tmp.name) / 'own-review', datasets=data),
                             lambda: pane_answer.save({'key': 'a' * 64}, review=Path(self.tmp.name) / 'own-review', datasets=data),
                             lambda: labelled.put(data / 'labelled', {}, b''),
                             lambda: learn.withdraw_rows(data / 'labelled', {'x'}),
                             lambda: retrain.set_active(data / 'models', 'v1'),
                             lambda: retrain.publish(data / 'models', 'cells', [], None, {}, None),
                             lambda: retrain.extra_save(data / 'models', [], None)):
                    with self.subTest(data=str(data)), self.assertRaises(q.SandboxRefused):
                        call()
            with patch.dict(os.environ, {'TOS_CELLS_DATA': str(Path(self.tmp.name) / 'elsewhere/cells')}):
                with self.assertRaises(q.SandboxRefused):
                    q.guard_data(Path(self.tmp.name) / 'elsewhere/labelled')   # the folder that TOS_CELLS_DATA names counts as real
            self.assertEqual(q.guard_data(own / 'labelled'), own / 'labelled')   # an own folder is fine
        with patch.dict(os.environ):
            os.environ.pop(q.SANDBOX_ENV, None)
            self.assertEqual(q.guard_data(self.wt / 'phone/datasets/labelled'), self.wt / 'phone/datasets/labelled')   # no marker: unchanged
        self.assertFalse((self.wt / 'phone/datasets').exists() or (self.main / 'phone/datasets').exists())

    def test_the_labelled_command_refuses_the_real_store(self):
        import subprocess, sys
        env = dict(os.environ, **MARK)
        own_store = Path(labelled.__file__).resolve().parents[2] / 'phone/datasets/review'   # the child's own checkout
        out = subprocess.run([sys.executable, str(Path(labelled.__file__)), 'save', '--id', 'a' * 64, '--review', str(own_store)],
                             capture_output=True, text=True, env=env, cwd=str(Path(labelled.__file__).parent))
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('TOS_EVAL_SANDBOX', out.stderr)


if __name__ == '__main__':
    unittest.main()
