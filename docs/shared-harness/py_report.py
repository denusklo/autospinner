"""Status: COMPLETE
Purpose: Run ONE Python test file as `python FILE` runs it and write the result of every single test to a report (work order 135, issue #86). run-tests.js starts every
Python test file through this program; shard_unittest.py calls install() for its shards. So a run can say which tests did NOT run, and two machines can be compared test by test.
Usage: python -B docs/shared-harness/py_report.py FILE [ARGS...]     (by hand it is the same as python FILE: without RUN_TESTS_REPORT nothing is written)
Environment, read once and then removed, so that no process that a test starts sees it:
  RUN_TESTS_REPORT  the path of the report
  RUN_TESTS_SKIPS   JSON {"Class.method": reason}: the names of platform-skips.json for this file on this platform. They do not run; every other test does
Report: {"kind": "unittest" or "script", "tests": [[name, status, detail, missing], ...], "missing": [...], "folders": {folder: recordings}}
  name     Class.method
  status   ok, fail, error, skip, xfail, xpass, platform-skip, not-run (its class or module set-up failed, or the run stopped before it)
  detail   the reason of a skip, or the last line of a failure
  missing  the recordings (paths below phone/, for example screenshots/RUN/a.raw) that the test looked for and that are NOT on this machine. A test that passes after such a
           look did not test what it tests on the PC; the reader of the report decides (some code looks for a file that is optional). The list of the file holds the looks
           outside of a test (module level, setUpClass). Seen: os.stat (so Path.exists, is_file, is_dir), os.path.exists and its kin, open, and the listing of a folder. NOT
           seen: a file that a library opens by itself (cv2.imread) and everything in a child process.
  folders  the folders below phone/ that the file listed (glob, iterdir, os.walk) with the number of recordings directly in them (RECORDINGS below; a folder without one is not here): a
           test that reads "every capture of this folder" passes on a copy that lacks some of them, so the number must be equal on two machines. Reports, logs and notes in the same
           tree change every hour and are not counted.
A suite that a test runs itself (a test of the test tools) is not part of the report. The exit code, the output and the order of the tests are those of `python FILE`.
"""
import builtins
import io
import json
import os
import re
import sys
import types
import unittest

MAX_MISSING = 20      # per test: enough to see the folder; the count is not the point
MAX_DETAIL = 300
RECORDINGS = ('.png', '.jpg', '.jpeg', '.webp', '.raw', '.mp4', '.mkv', '.h264', '.npz', '.npy', '.plan', '.taptest', '.board')
DATA = re.compile(r'(?:^|[\\/])phone[\\/]+(screenshots|datasets)(?:[\\/]+(.*))?$', re.I | re.S)


class Looks:
    """Which recordings the code looked for since the last take(): found somewhere, or not at all."""
    def __init__(self):
        self.found, self.lost, self.folders = set(), set(), {}
        self.entries = os.listdir   # the real one
        temp = os.environ.get('TMPDIR') or os.environ.get('TEMP')   # not tempfile.gettempdir(): it would fix the folder before the test can
        self.temp = tuple(_plain(folder) + '/' for folder in (temp, os.path.realpath(temp))) if temp else ()
        self.roots = [(_plain(os.environ[name]) + '/', below) for name, below in (('TOS_SHOTS', 'screenshots'), ('TOS_CELLS_DATA', 'datasets/cells')) if os.environ.get(name)]

    def recording(self, path):
        """The path below phone/ of a recording, or None. A copy below the temp folder (a made-up repository of a test) is not a recording, and neither is a file in a folder `cache`:
        the fake phone writes converted frames there, under names that hold the path of the checkout and so differ on every machine."""
        name = self.below_phone(path)
        return None if name is None or '/cache/' in f'{name}/' else name

    def below_phone(self, path):
        if isinstance(path, int):
            return None
        try:
            text = os.fsdecode(path)
        except TypeError:
            return None
        plain = _plain(text)
        for root, below in self.roots:
            if (plain + '/').startswith(root):
                return f'{below}/{text[len(root):]}'.replace('\\', '/').rstrip('/')   # the spelling of the caller, not the lower case of the comparison
        match = DATA.search(text)
        if not match or plain.startswith(self.temp):
            return None
        return '/'.join([match[1].lower(), *(part for part in re.split(r'[\\/]+', match[2] or '') if part)])

    def note(self, path, there):
        name = self.recording(path)
        if name is not None:
            (self.found if there else self.lost).add(name)

    def listed(self, path):
        name = self.recording(path)
        if name is not None:
            count = sum(entry.lower().endswith(RECORDINGS) for entry in map(os.fsdecode, self.entries(path)))
            if count:
                self.folders[name] = count

    def take(self):
        lost = sorted(self.lost - self.found)
        self.found, self.lost = set(), set()
        return lost[:MAX_MISSING]


def _plain(path):
    """One spelling for the comparison of two paths: forward slashes, no slash at the end, lower case on Windows."""
    text = str(path).replace('\\', '/').rstrip('/')
    return text.lower() if os.name == 'nt' else text


class Probe:
    """Stands in for a function whose first argument is a path. An object, not a function: a function that a class keeps as an attribute would become a method.
    `exists`: given for a function that answers False instead of raising (then a folder that `isfile` denies is still there). `lists`: the function lists a folder."""
    def __init__(self, real, looks, exists=None, lists=False):
        self.real, self.looks, self.exists, self.lists = real, looks, exists, lists
        self.__name__ = getattr(real, '__name__', 'probe')
        self.__doc__ = getattr(real, '__doc__', None)

    def __call__(self, *args, **kw):
        path = args[0] if args else kw.get('path', kw.get('file', '.'))
        try:
            value = self.real(*args, **kw)
        except (FileNotFoundError, NotADirectoryError):
            self.looks.note(path, False)
            raise
        self.looks.note(path, self.exists is None or bool(value) or self.exists(path))
        if self.lists:
            self.looks.listed(path)
        return value


def watch(looks):
    """Put the probes in. The sets of `os` that name what a function supports get the probe too (shutil asks them)."""
    for name in ('stat', 'scandir', 'listdir'):
        real = getattr(os, name)
        probe = Probe(real, looks, lists=name != 'stat')
        for supported in (os.supports_fd, os.supports_dir_fd, os.supports_follow_symlinks):
            if real in supported:
                supported.add(probe)
        setattr(os, name, probe)
    if os.name == 'nt':   # C functions there that do not call os.stat
        exists = os.path.exists
        for name in ('exists', 'isfile', 'isdir', 'lexists'):
            setattr(os.path, name, Probe(getattr(os.path, name), looks, exists))
    builtins.open = io.open = Probe(io.open, looks)


def test_name(case):
    return f'{type(case).__qualname__}.{getattr(case, "_testMethodName", "?")}'


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def last_line(text):
    lines = [line for line in str(text).strip().splitlines() if line.strip()]
    return (lines[-1] if lines else '')[:MAX_DETAIL]


class Recorder:
    LISTS = ('failures', 'errors', 'skipped', 'expectedFailures', 'unexpectedSuccesses')

    def __init__(self, report, skips):
        self.report, self.skips = report, skips
        self.looks = Looks()
        self.tests, self.missing = [], []
        self.in_run = self.in_test = False
        self.kind = 'script'

    # ---- one test
    def counts(self, result):
        return [len(getattr(result, name, [])) for name in self.LISTS]

    def outcome(self, result, before):
        new = {name: list(getattr(result, name, []))[start:] for name, start in zip(self.LISTS, before)}
        for name, status in (('errors', 'error'), ('failures', 'fail')):
            if new[name]:
                return status, last_line(new[name][0][1])
        if new['unexpectedSuccesses']:
            return 'xpass', ''
        if new['expectedFailures']:
            return 'xfail', ''
        if new['skipped']:   # also a skip inside a subTest: a part of the test did not run
            return 'skip', '; '.join(dict.fromkeys(str(reason) for _, reason in new['skipped']))[:MAX_DETAIL]
        return 'ok', ''

    def run_test(self, real, case, result):
        if self.in_test or not self.in_run or result is None:   # a suite inside a test, or a call by hand
            return real(case, result)
        name = test_name(case)
        self.missing.extend(self.looks.take())   # what the set-up of the class or the module looked for
        if name in self.skips:
            reason = self.skips[name]
            result.startTest(case)
            result.addSkip(case, f'platform-skips.json: {reason}')
            result.stopTest(case)
            self.tests.append([name, 'platform-skip', reason, []])
            return result
        before = self.counts(result)
        status, detail = 'not-run', 'the run was stopped inside this test'
        self.in_test = True
        try:
            value = real(case, result)
            status, detail = self.outcome(result, before)
            return value
        finally:
            self.in_test = False
            self.tests.append([name, status, detail, self.looks.take()])

    # ---- one run of a suite
    def run_suite(self, real, runner, suite):
        if self.in_run:
            return real(runner, suite)
        self.kind = 'unittest'
        planned = [test_name(case) for case in flatten(suite)]
        start = len(self.tests)
        result = None
        self.in_run = True
        try:
            result = real(runner, suite)
            return result
        finally:
            self.in_run = False
            self.missing.extend(self.looks.take())
            self.add_the_rest(planned, start, result)
            self.write()

    def add_the_rest(self, planned, start, result):
        """The planned tests without a result of their own: a class or module set-up raised (unittest reports it once, under a name of its own), or the run stopped."""
        left = list(planned)
        for name, *_ in self.tests[start:]:
            if name in left:
                left.remove(name)
        holders = {}   # 'setUpClass (__main__.Replay)' -> (status, text)
        for attribute, status in (('errors', 'error'), ('skipped', 'skip')):
            for case, text in getattr(result, attribute, []) if result is not None else []:
                if not isinstance(case, unittest.TestCase):
                    holders[str(case)] = (status, last_line(text))
        for name in left:
            cls = name.rsplit('.', 1)[0]
            found = next((value for key, value in holders.items() if key.startswith('setUpClass (') and key.endswith(f'.{cls})')), None) \
                or next((value for key, value in holders.items() if key.startswith('setUpModule (')), None)
            status, detail = found or ('not-run', 'the run ended before this test')
            self.tests.append([name, status, detail, []])
        for key, (status, detail) in holders.items():   # a tear-down that failed belongs to no planned test
            if status == 'error' and key.startswith('tearDown'):
                self.tests.append([key, status, detail, []])

    def write(self):
        if not self.report:
            return
        self.missing.extend(self.looks.take())
        data = dict(kind=self.kind, tests=self.tests, missing=sorted(set(self.missing)), folders=self.looks.folders)
        real_open = builtins.open.real if isinstance(builtins.open, Probe) else builtins.open
        with real_open(self.report, 'w', encoding='utf-8') as out:
            json.dump(data, out)


def install():
    """Read and remove the environment, put the probes and the two hooks into unittest. Returns the recorder (None when no report is wanted: then nothing is changed)."""
    report = os.environ.pop('RUN_TESTS_REPORT', '')
    skips = json.loads(os.environ.pop('RUN_TESTS_SKIPS', '') or '{}')
    if not report and not skips:
        return None
    recorder = Recorder(report, skips)
    watch(recorder.looks)
    run_case, run_suite = unittest.TestCase.run, unittest.TextTestRunner.run
    unittest.TestCase.run = lambda case, result=None: recorder.run_test(run_case, case, result)
    unittest.TextTestRunner.run = lambda runner, suite: recorder.run_suite(run_suite, runner, suite)
    return recorder


def main(argv):
    if len(argv) < 2 or argv[1] in ('-h', '--help'):
        print(__doc__)
        return 2
    recorder = install()
    file = os.path.abspath(argv[1])
    sys.argv = argv[1:]
    sys.path[0] = os.path.dirname(file if os.name == 'nt' else os.path.realpath(file))   # as `python FILE`
    module = types.ModuleType('__main__')
    module.__file__ = file
    module.__cached__ = None
    module.__builtins__ = builtins
    sys.modules['py_report_main'] = sys.modules['__main__']   # this module stays alive under another name: the hooks live in it
    sys.modules['__main__'] = module
    with io.open_code(file) as source:
        code = compile(source.read(), file, 'exec', dont_inherit=True)
    try:
        exec(code, module.__dict__)
    finally:
        if recorder is not None and recorder.kind == 'script':
            recorder.write()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
