"""Tests of check_test_classes.py (work order 99, part D): a test class that starts after the call of unittest.main() is an error.

No device, no network. Run: python docs/shared-harness/test_check_test_classes.py
"""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_test_classes as chk  # noqa: E402

ROOT = HERE.parents[1]
CHECKER = HERE / 'check_test_classes.py'


def src(*lines):
    return '\n'.join(lines) + '\n'


AFTER = src(
    'import unittest',
    '',
    'class A(unittest.TestCase):',
    '    def test_a(self):',
    '        pass',
    '',
    "if __name__ == '__main__':",
    '    unittest.main()',
    '',
    'class B(unittest.TestCase):',
    '    def test_b(self):',
    '        pass',
)

BEFORE = src(
    'import unittest',
    '',
    'class A(unittest.TestCase):',
    '    def test_a(self):',
    '        pass',
    '',
    'class B(unittest.TestCase):',
    '    def test_b(self):',
    '        pass',
    '',
    "if __name__ == '__main__':",
    '    unittest.main()',
)


class Findings(unittest.TestCase):
    def test_a_class_after_main_is_an_error_with_its_line(self):
        found = chk.check_source(AFTER)
        self.assertEqual(len(found), 1)
        line, message = found[0]
        self.assertEqual(line, 10)
        self.assertIn('class B', message)
        self.assertIn('unittest.main() at line 8', message)

    def test_a_class_before_main_is_fine(self):
        self.assertEqual(chk.check_source(BEFORE), [])

    def test_main_in_a_string_a_comment_or_a_docstring_is_no_call(self):
        text = src(
            '"""Run it with unittest.main() at the end."""',
            'import unittest',
            "NOTE = 'unittest.main()'",
            '# unittest.main()',
            'class A(unittest.TestCase):',
            '    def test_a(self):',
            '        pass',
            '',
            "TEXT = '''",
            'unittest.main()',
            "'''",
            '',
            'class B(unittest.TestCase):',
            '    def test_b(self):',
            '        pass',
        )
        self.assertEqual(chk.check_source(text), [])

    def test_no_main_at_all_is_fine(self):
        text = src('import unittest', '', 'class A(unittest.TestCase):', '    def test_a(self):', '        pass')
        self.assertEqual(chk.check_source(text), [])

    def test_other_spellings_of_main_count(self):
        aliased = AFTER.replace('import unittest', 'import unittest as ut').replace('unittest.TestCase', 'ut.TestCase').replace('unittest.main()', 'ut.main()')
        self.assertEqual([line for line, _ in chk.check_source(aliased)], [10])
        direct = AFTER.replace('import unittest', 'import unittest\nfrom unittest import main').replace('    unittest.main()', '    main()')
        self.assertEqual([line for line, _ in chk.check_source(direct)], [11])

    def test_an_alias_by_assignment_counts(self):
        text = AFTER.replace("if __name__ == '__main__':\n    unittest.main()", "run = unittest.main\nif __name__ == '__main__':\n    run()")
        self.assertEqual([line for line, _ in chk.check_source(text)], [11])

    def test_main_inside_a_function_is_not_the_end_of_the_file(self):
        text = src(
            'import unittest',
            '',
            'def run():',
            '    unittest.main()',
            '',
            'class A(unittest.TestCase):',
            '    def test_a(self):',
            '        pass',
            '',
            'run()',
        )
        self.assertEqual(chk.check_source(text), [])

    def test_a_helper_class_after_main_is_not_a_test_class(self):
        text = AFTER.replace('class B(unittest.TestCase):\n    def test_b(self):', 'class Helper:\n    def run(self):')
        self.assertEqual(chk.check_source(text), [])

    def test_a_test_class_is_found_by_name_or_by_method_too(self):
        by_name = AFTER.replace('class B(unittest.TestCase):', 'class TestB(Base):')
        self.assertEqual([line for line, _ in chk.check_source(by_name)], [10])
        by_method = AFTER.replace('class B(unittest.TestCase):', 'class B(Base):')
        self.assertEqual([line for line, _ in chk.check_source(by_method)], [10])

    def test_a_file_that_cannot_be_parsed_is_a_finding(self):
        found = chk.check_source('def broken(:\n')
        self.assertEqual(len(found), 1)
        self.assertIn('cannot parse', found[0][1])


class CommandLine(unittest.TestCase):
    """The command line, run in this process (the machine can be busy: one real subprocess below)."""

    def run_main(self, *args):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = chk.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes_and_the_line_with_file_and_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'test_bad.py'
            good = Path(tmp) / 'test_good.py'
            bad.write_text(AFTER, encoding='utf-8')
            good.write_text(BEFORE, encoding='utf-8')
            code, out, _ = self.run_main(str(bad), str(good))
            self.assertEqual(code, 1, out)
            self.assertIn(f'{bad}:10: test class B starts after unittest.main() at line 8', out)
            self.assertIn('TEST_CLASS_ORDER FAIL: 1 finding(s) in 2 file(s)', out)
            code, out, _ = self.run_main(str(good))
            self.assertEqual((code, out.strip().split(':')[0]), (0, 'TEST_CLASS_ORDER PASS'))
            self.assertEqual(self.run_main('--bogus')[0], 2)

    def test_the_root_scan_skips_screenshots_and_venv_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'phone' / 'screenshots').mkdir(parents=True)
            (Path(tmp) / '.venv').mkdir()
            (Path(tmp) / 'pkg').mkdir()
            (Path(tmp) / 'phone' / 'screenshots' / 'test_x.py').write_text(AFTER, encoding='utf-8')
            (Path(tmp) / '.venv' / 'test_y.py').write_text(AFTER, encoding='utf-8')
            (Path(tmp) / 'pkg' / 'test_ok.py').write_text(BEFORE, encoding='utf-8')
            code, out, _ = self.run_main('--root', tmp)
            self.assertEqual(code, 0, out)
            self.assertIn('1 file(s)', out)
            (Path(tmp) / 'pkg' / 'test_late.py').write_text(AFTER, encoding='utf-8')
            self.assertEqual(self.run_main('--root', tmp)[0], 1)

    def test_a_scratch_copy_is_not_read_but_a_tracked_dot_folder_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('.scratch', '.tool', 'pkg'):
                (Path(tmp) / name).mkdir()
            (Path(tmp) / '.scratch' / 'test_x.py').write_text(AFTER, encoding='utf-8')
            (Path(tmp) / '.tool' / 'test_ok.py').write_text(BEFORE, encoding='utf-8')
            (Path(tmp) / 'pkg' / 'test_ok.py').write_text(BEFORE, encoding='utf-8')
            self.assertEqual(self.run_main('--root', tmp)[0], 1, 'no repository: every folder is read')
            for command in (['init', '-q'], ['add', '.tool', 'pkg']):
                subprocess.run(['git', '-C', tmp, *command], check=True, capture_output=True)
            code, out, _ = self.run_main('--root', tmp)
            self.assertEqual((code, '2 file(s)' in out), (0, True), out)
            (Path(tmp) / '.tool' / 'test_late.py').write_text(AFTER, encoding='utf-8')
            self.assertEqual(self.run_main('--root', tmp)[0], 1, 'a new file in a tracked dot folder is read')

    def test_this_repository_has_no_test_class_after_main(self):
        code, out, _ = self.run_main('--root', str(ROOT))
        self.assertEqual(code, 0, out)

    def test_the_script_runs_as_a_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'test_bad.py'
            bad.write_text(AFTER, encoding='utf-8')
            run = subprocess.run([sys.executable, '-B', str(CHECKER), str(bad)], capture_output=True, encoding='utf-8')
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            self.assertIn('never runs', run.stdout)


if __name__ == '__main__':
    unittest.main()
