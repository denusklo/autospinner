"""Status: COMPLETE
Purpose: tests of cmpbad.py (issue #147) with made-up reports of remote-run.js. No network.
Usage: python docs/shared-harness/test_cmpbad.py"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cmpbad  # noqa: E402


def report(folder, commit, time, files, age=0):
    """One report; `files`: {file: [(test, status, reason)]}, or a status for a file without single tests."""
    path = Path(folder) / f'{commit}-full-darwin-{time}.json'
    rows = [{'file': name, 'base': name.split('#')[0], 'status': tests if isinstance(tests, str) else 'FAIL' if any(row[1] in ('fail', 'error') for row in tests) else 'PASS',
             'tests': [] if isinstance(tests, str) else [[*row, []] for row in tests]} for name, tests in files.items()]
    path.write_text(json.dumps({'files': rows}), encoding='utf-8')
    os.utime(path, (1_700_000_000 - age, 1_700_000_000 - age))
    return path


class NewFailures(unittest.TestCase):
    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cmpbad, 'RESULTS', self.folder), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cmpbad.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        report(self.folder, 'aaaaaaaaaaaa', '1', {'x/test_a.py': [('A.old', 'fail', 'local data'), ('A.good', 'ok', '')], 'test-b.js': 'FAIL'})

    def test_only_a_failure_that_no_other_commit_had_is_new(self):
        report(self.folder, 'bbbbbbbbbbbb', '2', {
            'x/test_a.py#1/2': [('A.old', 'fail', 'local data'), ('A.good', 'error', 'boom'), ('A.lost', 'not-run', ''), ('A.away', 'platform-skip', 'x'), ('A.rest', 'skip', 'x')],
            'y/test_a.py': [('A.old', 'fail', 'another file with this name')], 'test-b.js': 'FAIL', 'test-c.js': 'TIME', 'test-d.js': 'SLOW'})
        code, out, _ = self.run_it('bbbb')
        self.assertEqual(code, 1)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], 'bbbbbbbbbbbb-full-darwin-2.json: 5 files, 6 tests, 6 failed; compared with 1 reports of other commits')
        self.assertEqual(lines[1], 'NEVER FAILED THERE BEFORE: 4')
        self.assertEqual(lines[2:], ['  test-c.js :: (the whole file: TIME) (file never ran in another report) | ', '  x/test_a.py :: A.good | boom', '  x/test_a.py :: A.lost | ',
                                     '  y/test_a.py :: A.old (file never ran in another report) | another file with this name'])

    def test_the_newest_report_of_the_commit_counts_and_its_older_ones_are_no_witness(self):
        report(self.folder, 'bbbbbbbbbbbb', '2', {'x/test_a.py': [('A.good', 'fail', 'boom')]}, age=100)
        newest = report(self.folder, 'bbbbbbbbbbbb', '3', {'x/test_a.py': [('A.good', 'fail', 'boom')]})
        for given in ('bbbbbbbbbbbb', str(newest)):
            code, out, _ = self.run_it(given)
            self.assertEqual((code, out.splitlines()[0].split(':')[0]), (1, newest.name))
            self.assertIn('A.good | boom', out)

    def test_no_new_failure_is_exit_0_and_no_report_is_exit_2(self):
        report(self.folder, 'bbbbbbbbbbbb', '2', {'x/test_a.py': [('A.old', 'fail', 'local data')]})
        code, out, _ = self.run_it('bbbb')
        self.assertEqual((code, out.splitlines()[1]), (0, 'NEVER FAILED THERE BEFORE: 0'))
        code, out, err = self.run_it('cccc')
        self.assertEqual((code, out), (2, ''))
        self.assertIn('no report of a full tier of cccc', err)
        self.assertEqual(self.run_it()[0], 2)


if __name__ == '__main__':
    unittest.main()
