"""Work order 60 round 2 (review M1, M2): a strict cache miss fails the FILE, and the OCR cache knows which model made it. Offline."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import ocr_cache
import strict_cache

HERE = Path(__file__).resolve().parent
CHILD = '''
import sys
sys.path.insert(0, %r)
import subprocess_cache
subprocess_cache.install()
import subprocess
try:
    subprocess.run(['node', '-e', 'console.log("no cache entry for this command, work order 60")'], capture_output=True)
except Exception:
    pass            # production code that turns every error into a result
except BaseException:
    pass            # even a handler that catches everything
print('child finished its tests normally')
'''


class StrictMiss(unittest.TestCase):
    def setUp(self):
        self.addCleanup(strict_cache.MISSES.clear)
        patcher = patch.dict(os.environ, {'FREEZE_CACHE': 'strict'})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_miss_is_not_an_exception(self):
        with self.assertRaises(strict_cache.StrictCacheMiss):
            try:
                strict_cache.miss('x')
            except Exception:                        # must not be caught here
                self.fail('StrictCacheMiss was caught by except Exception')
        self.assertEqual(len(strict_cache.MISSES), 1)
        self.assertIn('regen-test-caches.js', strict_cache.MISSES[0])

    def test_the_ocr_cache_refuses_a_miss_and_never_starts_the_model(self):
        class Model:
            def __init__(self, *a, **k): raise AssertionError('the real model was started')
        engine = ocr_cache.CachedEngine(Model, (), {})
        with self.assertRaises(strict_cache.StrictCacheMiss):
            engine(np.zeros((8, 8, 3), np.uint8))

    def run_child(self, strict):
        env = {**os.environ, 'FREEZE_CACHE': 'strict' if strict else ''}
        return subprocess.run([sys.executable, '-B', '-c', CHILD % str(HERE)], capture_output=True, text=True, env=env, timeout=120)

    def test_a_swallowed_miss_still_fails_the_file(self):
        done = self.run_child(strict=True)
        self.assertIn('child finished its tests normally', done.stdout)   # the code under test did swallow it
        self.assertEqual(done.returncode, 70, done.stderr)
        self.assertIn('STRICT CACHE', done.stderr)
        self.assertIn('regen-test-caches.js', done.stderr)

    def test_without_strict_mode_nothing_is_recorded(self):
        done = self.run_child(strict=False)
        self.assertEqual(done.returncode, 0, done.stderr)


class KeysAreTheSameOnEveryPlatform(unittest.TestCase):
    """Work order 134 (issue #85)."""

    def test_the_command_of_a_key_has_no_root_and_no_separator_of_the_machine(self):
        windows = strict_cache.portable(['node', r'C:\Projects\repo\phone\autospin.js', '--turn-frame', r'--x=a\b'], r'C:\Projects\repo', sep='\\')
        mac = strict_cache.portable(['node', '/srv/code/repo/phone/autospin.js', '--turn-frame', r'--x=a\b'], '/srv/code/repo', sep='/')
        self.assertEqual(windows, mac)
        self.assertEqual(windows, ['node', '<root>/phone/autospin.js', '--turn-frame', r'--x=a\b'])   # a part outside the root keeps its backslash
        self.assertNotEqual(strict_cache.portable(['node', r'C:\Projects\repo\phone\other.js'], r'C:\Projects\repo', sep='\\'), windows[:2])

    def test_line_ends_of_any_text_file_do_not_count_and_binary_bytes_do(self):
        import subprocess_cache
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'a.board').write_bytes(b'w f g\r\nl d h\r\n')      # a suffix that the old list of text suffixes did not know
            (tmp / 'b.board').write_bytes(b'w f g\nl d h\n')
            (tmp / 'c.board').write_bytes(b'w f g\nl d w\n')
            (tmp / 'a.raw').write_bytes(b'\x00\x01\r\n\x02')
            (tmp / 'b.raw').write_bytes(b'\x00\x01\n\x02')
            key = lambda name: subprocess_cache.key(['node', str(tmp / name)], None)
            self.assertEqual(key('a.board'), key('b.board'))
            self.assertNotEqual(key('a.board'), key('c.board'))
            self.assertNotEqual(key('a.raw'), key('b.raw'))               # a file with a NUL byte is binary: every byte counts
            self.assertEqual(subprocess_cache.content_bytes(tmp / 'a.raw'), b'\x00\x01\r\n\x02')


class OcrCacheKnowsItsModel(unittest.TestCase):
    def test_the_recorded_model_is_the_installed_one(self):
        self.assertIsNone(ocr_cache.stale_reason(), 'regenerate: python ocr_cache.py --regenerate')

    def test_a_changed_model_or_version_is_stale(self):
        now = ocr_cache.current_meta()
        self.assertTrue(now['models'] and all(len(h) == 64 for h in now['models'].values()))
        for change in ({'onnxruntime': '0.0'}, {'models': {**now['models'], 'x.onnx': '0' * 64}},
                       {'models': {k: '0' * 64 for k in now['models']}}):
            with patch.object(ocr_cache, 'current_meta', return_value={**now, **change}):
                self.assertIn('was recorded with', ocr_cache.stale_reason())
        with patch.dict(ocr_cache._load(), clear=False) as cache:
            cache.pop(ocr_cache.META_KEY)
            self.assertIn('no __meta__', ocr_cache.stale_reason())


if __name__ == '__main__':
    unittest.main()
