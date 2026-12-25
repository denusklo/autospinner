"""Tests of py_report.py (work order 135, issue #86): a test file runs as `python FILE` runs it, and the report holds the result of every single test, the names that
platform-skips.json took out, and the recordings that a test looked for in vain. Small made-up test files in a temporary folder; no phone, no recordings.
Run: python docs/shared-harness/test_py_report.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import py_report  # noqa: E402

LIMIT = 300   # seconds: ends a hang only

EVERY_KIND = '''
import os, unittest

class Kinds(unittest.TestCase):
    def test_ok(self): pass
    def test_fail(self): self.assertEqual(1, 2, 'one is not two')
    def test_error(self): raise ValueError('broken')
    def test_skip(self): self.skipTest('the recording a is not on this machine')
    @unittest.skip('switched off')
    def test_skip_by_mark(self): pass
    @unittest.expectedFailure
    def test_known_bug(self): self.fail('known')
    @unittest.expectedFailure
    def test_bug_is_gone(self): pass
    def test_part_skipped(self):
        for n in range(3):
            with self.subTest(n=n):
                if n == 1: self.skipTest('part 1 needs a recording')
    def test_part_fails(self):
        for n in range(3):
            with self.subTest(n=n): self.assertNotEqual(n, 1)
    def test_inner_suite(self):
        class Inner(unittest.TestCase):
            def test_inside(self): self.fail('not a test of this file')
        result = unittest.TextTestRunner(stream=open(os.devnull, 'w')).run(unittest.defaultTestLoader.loadTestsFromTestCase(Inner))
        self.assertEqual(len(result.failures), 1)

@unittest.skipUnless(False, 'the whole class needs recordings')
class NoData(unittest.TestCase):
    def test_a(self): pass
    def test_b(self): pass

class SetUpSkips(unittest.TestCase):
    @classmethod
    def setUpClass(cls): raise unittest.SkipTest('no archive')
    def test_c(self): pass
    def test_d(self): pass

class SetUpBreaks(unittest.TestCase):
    @classmethod
    def setUpClass(cls): raise RuntimeError('no set-up')
    def test_e(self): pass

if __name__ == '__main__':
    unittest.main()
'''

AS_A_SCRIPT = '''
import os, pickle, sys, unittest

class Thing:
    pass

class Same(unittest.TestCase):
    def test_the_program_looks_like_a_direct_run(self):
        self.assertEqual(__name__, '__main__')
        self.assertEqual(sys.argv, [ARGV])
        self.assertEqual(os.path.realpath(sys.path[0]), os.path.dirname(os.path.realpath(__file__)))
        self.assertTrue(os.path.isabs(__file__))
        self.assertIsInstance(pickle.loads(pickle.dumps(Thing())), Thing)      # __main__ is this file, as in a direct run
        self.assertEqual([name for name in os.environ if name.startswith('RUN_TESTS_')], [])

if __name__ == '__main__':
    unittest.main()
'''


class Rig(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(holder.cleanup)
        self.dir = Path(os.path.realpath(holder.name))

    def run_file(self, source, *, skips=None, direct=False, env=None, name='test_made_up.py'):
        """(exit code, output, report or None) of one made-up file, through py_report.py or directly."""
        file = self.dir / name
        file.write_text(source.replace('ARGV', repr(str(file))), encoding='utf-8')
        report = self.dir / 'report.json'
        report.unlink(missing_ok=True)
        environ = {k: v for k, v in os.environ.items() if not k.startswith(('RUN_TESTS_', 'TOS_'))}
        environ.update(env or {})
        command = [sys.executable, '-B', str(file)]
        if not direct:
            environ.update(RUN_TESTS_REPORT=str(report), RUN_TESTS_SKIPS=json.dumps(skips or {}))
            command.insert(2, str(HERE / 'py_report.py'))
        done = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', env=environ, cwd=self.dir, timeout=LIMIT)
        return done.returncode, done.stdout + done.stderr, json.loads(report.read_text(encoding='utf-8')) if report.exists() else None


class Results(Rig):
    def test_every_kind_of_result_and_the_same_run_as_without_the_report(self):
        code, output, report = self.run_file(EVERY_KIND)
        plain, plain_output, none = self.run_file(EVERY_KIND, direct=True)
        self.assertIsNone(none)
        self.assertEqual(code, plain)
        self.assertEqual(code, 1)
        summary = [line for line in plain_output.splitlines() if line.startswith(('Ran ', 'FAILED'))]
        self.assertEqual(summary[0].split(' in ')[0], [line for line in output.splitlines() if line.startswith('Ran ')][0].split(' in ')[0])
        self.assertEqual(summary[1], next(line for line in output.splitlines() if line.startswith('FAILED')))
        self.assertEqual(report['kind'], 'unittest')
        rows = {name: (status, detail) for name, status, detail, _ in report['tests']}
        self.assertEqual({name: status for name, (status, _) in rows.items()}, {
            'Kinds.test_ok': 'ok', 'Kinds.test_fail': 'fail', 'Kinds.test_error': 'error', 'Kinds.test_skip': 'skip', 'Kinds.test_skip_by_mark': 'skip', 'Kinds.test_known_bug': 'xfail',
            'Kinds.test_bug_is_gone': 'xpass', 'Kinds.test_part_skipped': 'skip', 'Kinds.test_part_fails': 'fail', 'Kinds.test_inner_suite': 'ok', 'NoData.test_a': 'skip', 'NoData.test_b': 'skip',
            'SetUpSkips.test_c': 'skip', 'SetUpSkips.test_d': 'skip', 'SetUpBreaks.test_e': 'error'})
        self.assertEqual(len(report['tests']), len(rows), 'one row for each test, and none for the suite inside a test')
        self.assertEqual(rows['Kinds.test_skip'][1], 'the recording a is not on this machine')
        self.assertEqual(rows['Kinds.test_part_skipped'][1], 'part 1 needs a recording')
        self.assertEqual(rows['SetUpSkips.test_d'][1], 'no archive')
        self.assertIn('no set-up', rows['SetUpBreaks.test_e'][1])
        self.assertIn('one is not two', rows['Kinds.test_fail'][1])

    def test_the_file_sees_what_a_direct_run_sees(self):
        code, output, report = self.run_file(AS_A_SCRIPT)
        self.assertEqual(code, 0, output)
        self.assertEqual([row[1] for row in report['tests']], ['ok'])
        self.assertEqual(self.run_file(AS_A_SCRIPT, direct=True)[0], 0, 'the same file passes without py_report.py')

    def test_a_named_test_is_left_out_and_every_other_test_runs(self):
        code, output, report = self.run_file(EVERY_KIND.replace("self.assertEqual(1, 2, 'one is not two')", "open('ran.txt', 'w').close()"), skips={'Kinds.test_fail': 'drive paths', 'Kinds.test_nothing': 'no such test'})
        rows = {name: (status, detail) for name, status, detail, _ in report['tests']}
        self.assertEqual(rows['Kinds.test_fail'], ('platform-skip', 'drive paths'))
        self.assertFalse((self.dir / 'ran.txt').exists(), 'the named test did not run')
        self.assertEqual(rows['Kinds.test_ok'][0], 'ok')
        self.assertNotIn('Kinds.test_nothing', rows, 'a name without a test is not reported: the runner then fails (run-tests.js)')
        self.assertEqual(code, 1)

    def test_the_exit_code_is_the_one_of_the_file(self):
        strict = 'import atexit, os\natexit.register(lambda: os._exit(70))\nimport unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\nunittest.main()\n'
        code, _, report = self.run_file(strict)   # as strict_cache.py: the tests pass, the process ends with 70
        self.assertEqual((code, report['tests']), (70, [['A.test_a', 'ok', '', []]]))
        code, output, report = self.run_file("print('PASS: a plain script')\nimport sys\nsys.exit(3)\n")
        self.assertEqual((code, report['kind'], report['tests']), (3, 'script', []))
        self.assertIn('PASS: a plain script', output)
        code, output, report = self.run_file("raise RuntimeError('at import')\n")
        self.assertEqual((code, report['kind']), (1, 'script'))
        self.assertIn('RuntimeError: at import', output)


LOOKS = '''
import os, tempfile, unittest
from pathlib import Path
SHOTS = Path(os.environ['TOS_SHOTS'])
HAVE = (SHOTS / 'at-import' / 'a.png').exists()

class Looks(unittest.TestCase):
    @classmethod
    def setUpClass(cls): os.path.isdir(SHOTS / 'set-up')
    def test_silent(self):
        if not (SHOTS / 'run1' / 'a.raw').is_file(): return        # the hole that the report shows: a pass without the recording
    def test_open(self):
        try: open(SHOTS / 'run1' / 'b.raw', 'rb')
        except OSError: pass
    def test_there(self): self.assertEqual((SHOTS / 'here' / 'c.raw').read_bytes(), b'c')
    def test_second_place(self):
        for root in (Path('phone/screenshots'), SHOTS):             # not in the first folder, but in the second
            if (root / 'here' / 'c.raw').is_file(): return
        self.fail()
    def test_windows_path(self): Path(r'C:\\Projects\\x\\phone\\screenshots\\run2\\d.png').exists()
    def test_a_made_up_repository_in_the_temp_folder(self):
        with tempfile.TemporaryDirectory() as tmp: (Path(tmp) / 'phone' / 'screenshots' / 'z.png').exists()
    def test_other_files(self): Path('no-recording.txt').exists()
    def test_folder(self): self.assertEqual(len(list((SHOTS / 'here').glob('*.raw'))), 2)
    def test_skip(self):
        if not (SHOTS / 'run1' / 'a.raw').is_file(): self.skipTest('no run1')

if __name__ == '__main__':
    unittest.main()
'''


class Recordings(Rig):
    def test_looks_in_vain_are_told_for_the_test_that_made_them(self):
        shots = self.dir / 'main' / 'phone' / 'screenshots'
        (shots / 'here').mkdir(parents=True)
        (shots / 'here' / 'c.raw').write_bytes(b'c')
        (shots / 'here' / 'd.raw').write_bytes(b'd')
        (shots / 'here' / 'notes.md').write_bytes(b'not a recording')
        temp = self.dir / 'temp'
        temp.mkdir()
        code, output, report = self.run_file(LOOKS, env={'TOS_SHOTS': str(shots), 'TMPDIR': str(temp), 'TEMP': str(temp), 'TMP': str(temp)})
        self.assertEqual(code, 0, output)
        missing = {name.split('.')[1]: found for name, _, _, found in report['tests']}
        self.assertEqual(missing, {
            'test_silent': ['screenshots/run1/a.raw'], 'test_open': ['screenshots/run1/b.raw'], 'test_there': [], 'test_second_place': [], 'test_windows_path': ['screenshots/run2/d.png'],
            'test_a_made_up_repository_in_the_temp_folder': [], 'test_other_files': [], 'test_folder': [], 'test_skip': ['screenshots/run1/a.raw']})
        self.assertEqual(report['missing'], ['screenshots/at-import/a.png', 'screenshots/set-up'], 'looks outside of a test belong to the file')
        self.assertEqual(report['folders'], {'screenshots/here': 2})

    def test_a_path_is_named_by_its_part_below_phone(self):
        with patch.dict(os.environ, {'TOS_SHOTS': str(self.dir / 'Shots'), 'TOS_CELLS_DATA': '', 'TMPDIR': str(self.dir / 'tmp')}):
            looks = py_report.Looks()
        for path, name in ((self.dir / 'Shots' / 'Run A' / 'x.png', 'screenshots/Run A/x.png'), ('phone/datasets/cells/ACTIVE', 'datasets/cells/ACTIVE'), (r'D:\x\phone\screenshots\a\b.png', 'screenshots/a/b.png'),
                           (b'/x/phone/screenshots', 'screenshots'), ('/x/phone/screenshots/a/cache/1f.raw', None), ('/x/phone/screenshots/a/cache', None),
                           ('/x/phone/screenshots/a/cached.raw', 'screenshots/a/cached.raw'), ('/x/telephone/screenshots/a', None), ('/x/phone/fixtures/a', None), (7, None), (None, None),
                           (self.dir / 'tmp' / 'phone' / 'screenshots' / 'a', None)):
            self.assertEqual(looks.recording(path), name, path)


class NoReport(Rig):
    def test_without_the_environment_nothing_is_changed(self):
        before = (unittest.TestCase.run, unittest.TextTestRunner.run, os.stat, open)
        with patch.dict(os.environ):
            for name in ('RUN_TESTS_REPORT', 'RUN_TESTS_SKIPS'):
                os.environ.pop(name, None)
            self.assertIsNone(py_report.install())
        self.assertEqual(before, (unittest.TestCase.run, unittest.TextTestRunner.run, os.stat, open))


if __name__ == '__main__':
    unittest.main()
