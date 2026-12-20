"""Tests of scratch.py (work order 106, issue #74): the folders that a test module makes with tempfile.mkdtemp() are removed at its end,
and only those. No phone, no network."""
import io
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import scratch


class ScratchTests(unittest.TestCase):
    def test_the_folders_made_while_it_runs_are_removed_and_nothing_else(self):
        bystander = Path(tempfile.mkdtemp(prefix='scratch-test-bystander-'))
        (bystander / 'keep.txt').write_text('keep')
        state = scratch.Scratch()
        try:
            before = tempfile.mkdtemp(prefix='scratch-test-before-')   # made before start: not ours
            state.start()
            one = Path(tempfile.mkdtemp(prefix='scratch-test-one-'))
            two = Path(tempfile.mkdtemp(prefix='scratch-test-two-', dir=bystander))
            (one / 'sub').mkdir()
            (one / 'sub' / 'f.png').write_bytes(b'x' * 100)
            self.assertTrue(state.stop())
            self.assertFalse(one.exists())
            self.assertFalse(two.exists(), 'a folder made with dir= is also removed')
            self.assertEqual((bystander / 'keep.txt').read_text(), 'keep', 'the folder that holds `two` is not ours')
            self.assertTrue(Path(before).exists(), 'a folder made before start is not touched')
            self.assertEqual(tempfile.mkdtemp.__module__, 'tempfile', 'mkdtemp is the original again')
        finally:
            state.stop()
            shutil.rmtree(bystander, ignore_errors=True)
            shutil.rmtree(before, ignore_errors=True)

    def test_a_held_file_is_retried_and_never_raises(self):
        folder = Path(tempfile.mkdtemp(prefix='scratch-test-held-'))
        held = open(folder / 'model.npz', 'wb')
        threading.Thread(target=lambda: (time.sleep(0.5), held.close())).start()
        try:
            self.assertTrue(scratch.remove_tree(folder, attempts=40, delay=0.1))
            held.close()
            held2 = open(Path(tempfile.mkdtemp(prefix='scratch-test-held2-')) / 'f.bin', 'wb')
            stuck = Path(held2.name).parent
            with patch('sys.stderr', new=io.StringIO()) as err:
                gone = scratch.remove_tree(stuck, attempts=2, delay=0.01)
            if os.name == 'nt':
                self.assertFalse(gone)
                self.assertIn('could not remove', err.getvalue())
            held2.close()
            shutil.rmtree(stuck, ignore_errors=True)
        finally:
            held.close()
            shutil.rmtree(folder, ignore_errors=True)

    def test_children_mode_redirects_the_temp_environment_and_restores_it(self):
        old = {name: os.environ.get(name) for name in ('TEMP', 'TMP', 'TMPDIR')}
        state = scratch.Scratch(children=True)
        state.start()
        try:
            seen = {name: os.environ.get(name) for name in ('TEMP', 'TMP', 'TMPDIR')}
            self.assertEqual(len(set(seen.values())), 1)
            folder = Path(seen['TEMP'])
            self.assertTrue(folder.is_dir())
            (folder / 'child-made').mkdir()
        finally:
            state.stop()
        self.assertFalse(folder.exists())
        self.assertEqual({name: os.environ.get(name) for name in ('TEMP', 'TMP', 'TMPDIR')}, old)

    def test_module_fixtures_pair(self):
        up, down = scratch.module_fixtures()
        up()
        try:
            folder = Path(tempfile.mkdtemp(prefix='scratch-test-pair-'))
        finally:
            down()
        self.assertFalse(folder.exists())


if __name__ == '__main__':
    unittest.main()
