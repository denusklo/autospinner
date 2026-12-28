"""Status: COMPLETE
Purpose: tests of macrun.sh, sup.py, hold.py and fix_store.py (issue #147). No network: the stand-ins for ssh and scp use a folder of this machine that plays the home folder of the second machine.
The way of one command is tested on every platform. sup.py and hold.py need process groups, signals and `ps`, which Windows does not have: there a stand-in runs the command, and the tests of the
guard, of the slots and of hold.py skip with the words `planned skip on Windows:` (they run in WSL and on the second machine).
Usage: python docs/shared-harness/macrun/test_macrun.py"""
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import fix_store  # noqa: E402

WINDOWS = sys.platform == 'win32'
NO_GROUPS = 'planned skip on Windows: it has no process groups, no SIGSTOP and no `ps` with these options; the test runs in WSL and on the second machine'
OLD = 'C:\\Projects\\autospinner\\phone\\screenshots\\'

SSH = '''#!/bin/bash
while [ "$1" = -o ]; do shift 2; done
[ "$1" = second ] || { echo "ssh: Could not resolve hostname $1" >&2; exit 255; }
shift
cd "$THERE" && HOME="$THERE" exec bash -c "$*"
'''
SCP = '''#!/bin/bash
many=; names=()
while [ $# -gt 0 ]; do case $1 in -o) shift ;; -q) ;; -r) many=-R ;; second:*) names+=("$THERE/${1#second:}") ;; *) names+=("$1") ;; esac; shift; done
exec cp $many "${names[@]}"
'''
# The Python of the clone. On Windows it runs the command itself in the place of sup.py
PYTHON = '''#!/bin/bash
case "$WINDOWS_STAND_IN $1" in
  "1 "*.data/sup-*.py) echo "[macrun] starts"; bash -c "$4"; echo -n $? > "$2/exit" ;;
  *) exec "$REAL_PYTHON" "$@" ;;
esac
'''


def bash():
    """Git's own bash (on a Windows PATH the first one can be the one of WSL)."""
    if not WINDOWS:
        return 'bash'
    folder = Path(subprocess.run(['git', '--exec-path'], capture_output=True, text=True, check=True).stdout.strip())
    return str(next(p / 'bin' / 'bash.exe' for p in folder.parents if (p / 'bin' / 'bash.exe').exists()))


def git(folder, *args):
    return subprocess.run(['git', '-C', str(folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'core.autocrlf=false', *args], capture_output=True, text=True, check=True).stdout.strip()


def write(path, text, program=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))
    if program:
        path.chmod(0o755)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class World:
    """`here`: the worktree of an order on the PC. `there`: the home folder of the second machine with its clone, its recordings and its saved answers."""

    def __init__(self):
        self.folder = tempfile.TemporaryDirectory(prefix='macrun-')   # its cleanup also removes the read-only files of git
        self.dir = Path(self.folder.name).resolve()
        self.here, self.there, programs = self.dir / 'here', self.dir / 'there', self.dir / 'bin'
        self.clone = self.there / 'code/me/clone'
        shared = self.here / 'docs/shared-harness'
        for name in ('macrun.sh', 'sup.py', 'hold.py', 'fix_store.py'):
            write(shared / 'macrun' / name, (HERE / name).read_text(encoding='utf-8'))
        for name in ('remote-run.js', 'per-test.js', 'platform.js', 'tier-names.js'):
            write(shared / name, (HERE.parent / name).read_text(encoding='utf-8'))
        write(self.here / 'phone/tools/review_queue.py', (ROOT / 'phone/tools/review_queue.py').read_text(encoding='utf-8'))
        write(self.here / 'phone/datasets/labelled/labels.csv', 'the tracked catalogue\n')
        write(self.here / 'work.txt', 'first\n')
        git(self.here.parent, 'init', '-q', '-b', 'master', str(self.here))
        git(self.here, 'add', '-A')
        git(self.here, 'commit', '-q', '-m', 'the first commit')
        self.clone.mkdir(parents=True)
        git(self.clone, 'init', '-q', '-b', 'master')
        write(programs / 'ssh', SSH, True)
        write(programs / 'scp', SCP, True)
        write(programs / 'sysctl', '#!/bin/bash\necho 90\n', True)
        write(programs / 'uptime', '#!/bin/bash\necho "up 7 days"\n', True)   # Git for Windows has none
        write(self.clone / '.venv/bin/python', PYTHON, True)
        write(self.clone / 'phone/screenshots/run1/a.png', 'a picture')
        self.make_store(self.clone / 'phone/datasets/review')
        write(self.dir / 'settings.json', json.dumps({'host': 'second', 'repo': 'code/me/clone', 'path': ['/opt/no-such-folder/bin']}))
        self.env = {**os.environ, 'STAND_INS': programs.as_posix(), 'THERE': self.there.as_posix(), 'REMOTE_RUN_CONFIG': str(self.dir / 'settings.json'), 'REAL_PYTHON': Path(sys.executable).as_posix(),
                    'WINDOWS_STAND_IN': '1' if WINDOWS else '', 'MACRUN_FOLDER': '', 'MACRUN_TEST': json.dumps({'connections': str(programs / 'sysctl')})}
        for name in ('TOS_SHOTS', 'TOS_CELLS_DATA', 'TOS_REVIEW'):
            self.env.pop(name, None)

    @staticmethod
    def make_store(store):
        """One item with a picture of the PC, one answer about it, one question sheet."""
        raw = json.dumps({'files': {'frame': OLD + 'run1\\a.png'}, 'cell': '1,2'}, sort_keys=True).encode()
        item = digest(raw)
        write(store / 'items' / item / 'item.json', raw.decode())
        write(store / 'labels.csv', f'id,evidence,answer\n{item},{OLD}run1\\a.png,Fire\n')
        write(store / 'questions/question-old.md', f'- 1,2: [crop](../items/{item}/crop.png) | [highlighted screen](http://127.0.0.1:8765/?id={item}). What is it?\n')
        write(store / 'log.jsonl', json.dumps({'id': item}) + '\n')
        write(store / 'labels-quarantine.csv', f'{item},a reason\n')
        return item

    def call(self, *args, **env):
        # the stand-ins come first on the PATH inside of bash: the bash.exe of Git puts its own folders, with a real ssh, in front of the PATH that it gets
        start = 'PATH="$(if command -v cygpath > /dev/null; then cygpath -u "$STAND_INS"; else echo "$STAND_INS"; fi):$PATH" exec bash "$0" "$@"'
        done = subprocess.run([bash(), '-c', start, (self.here / 'docs/shared-harness/macrun/macrun.sh').as_posix(), *args], cwd=self.here, env={**self.env, **env}, capture_output=True, text=True, encoding='utf-8')
        return done.returncode, (done.stdout + done.stderr).strip()

    def remove(self):
        self.folder.cleanup()


class TheWay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = World()
        cls.addClassCleanup(cls.world.remove)

    def check(self, code, pattern, answer):
        self.assertEqual(answer[0], code, answer[1])
        self.assertRegex(answer[1], pattern)

    def test_a_command_there_and_back(self):
        w = self.world
        self.check(0, r'the first commit\n(.*\n)*saved answers: 1 items and 1 question sheets with the names of this machine, 1 answers', w.call('prep', 'wo1'))
        write(w.dir / 'look.sh', 'cat work.txt; echo "$TOS_SHOTS|$TOS_CELLS_DATA|$TOS_REVIEW"; echo "quotes: \'$1\'"; echo a table > table.txt\n')
        self.check(0, r'^copied 1 into wo1/\.scratch$', w.call('put', 'wo1', (w.dir / 'look.sh').as_posix()))
        self.check(0, r'^started wo1/table$', w.call('run', 'wo1', 'table', 'bash .scratch/look.sh "a b" && echo "it\'s done; $((1 + 1))"'))
        code, out = w.call('wait', 'wo1', 'table')
        self.assertEqual(code, 0, out)
        there = w.env['THERE']
        for line in ('first', f'{there}/code/me/clone/phone/screenshots|{there}/code/me/clone/phone/datasets/cells|{there}/code/me/replay/wo1.data/review', "quotes: 'a b'", "it's done; 2"):
            self.assertIn(line, out.splitlines())
        self.check(0, '^copied to ', w.call('get', 'wo1', 'table.txt', (w.dir / 'back.txt').as_posix()))
        self.assertEqual((w.dir / 'back.txt').read_text().strip(), 'a table')
        # a new commit: the changes there go, the scratch files stay
        write(w.here / 'work.txt', 'second\n')
        git(w.here, 'commit', '-q', '-am', 'the second commit')
        self.check(0, 'the second commit', w.call('prep', 'wo1', 'HEAD'))
        self.check(0, r'^second\nlook\.sh$', w.call('sh', 'wo1', 'cat work.txt; ls .scratch | grep look'))
        self.check(0, 'removed', w.call('drop', 'wo1'))
        self.assertEqual([p.name for p in (w.there / 'code/me/replay').iterdir() if p.name.startswith('wo1')], [])
        self.assertEqual(git(w.clone, 'for-each-ref'), '', 'no branch and no ref stay there')

    def test_the_exit_codes_of_wait(self):
        w = self.world
        w.call('prep', 'wo2')
        w.call('run', 'wo2', 'bad', 'echo before; exit 3')
        self.check(1, 'before', w.call('wait', 'wo2', 'bad'))
        w.call('run', 'wo2', 'long', 'for n in $(seq 1 300); do [ -f go ] && break; sleep 0.2; done; echo went')   # it ends by itself when this test fails before that
        self.check(9, r'\[macrun\] it still runs$', w.call('wait', 'wo2', 'long', '0'))
        self.check(0, r'wo2\.data/job-long: ', w.call('jobs'))
        self.check(1, r'^long runs already$', w.call('run', 'wo2', 'long', 'true'))
        w.call('sh', 'wo2', 'touch go')
        self.check(0, 'went', w.call('wait', 'wo2', 'long'))
        self.check(2, 'there is no job other of wo2', w.call('wait', 'wo2', 'other'))
        self.assertNotIn('wo2.data', w.call('jobs')[1], 'a job that ended is no job that runs')

    def test_wrong_use_is_refused_and_starts_nothing(self):
        w = self.world
        self.check(1, 'no working copy of never there: macrun.sh prep never', w.call('run', 'never', 'x', 'true'))
        self.check(2, 'no-such-commit is no commit here', w.call('prep', 'wo3', 'no-such-commit'))
        for args in (('prep', '../x'), ('prep', 'a..b'), ('run', 'wo3', 'a b', 'true'), ('drop', ''), ('wait', 'wo3', '-x')):
            self.check(2, 'bad name', w.call(*args))
        for args in ((), ('kill', 'wo3'), ('run', 'wo3', 'x'), ('run', 'wo3', 'x', 'true', 'soon'), ('first', '$(x)'), ('hold', 'wo1', 'x')):
            self.check(2, 'macrun.sh prep ORDER', w.call(*args))
        self.check(2, 'macrun: no settings of the second machine', w.call('jobs', REMOTE_RUN_CONFIG=str(w.dir / 'none.json')))
        self.assertFalse(list(w.there.glob('code/me/replay/*3*')))
        w.call('prep', 'wo5')
        self.check(2, 'too long for one call. Put it into a script', w.call('run', 'wo5', 'x', 'true ' + 'x' * 8000))
        self.assertFalse((w.there / 'code/me/replay/wo5.data/job-x').exists())

    def test_the_answers_of_the_owner_are_only_copied(self):
        w = self.world
        store = w.clone / 'phone/datasets/review'
        before = {p: p.read_bytes() for p in store.rglob('*') if p.is_file()}
        w.call('prep', 'wo4')
        self.assertEqual({p: p.read_bytes() for p in store.rglob('*') if p.is_file()}, before)
        copy = w.there / 'code/me/replay/wo4.data/review'
        folder, = (copy / 'items').iterdir()
        meta = json.loads((folder / 'item.json').read_text())
        self.assertTrue(meta['files']['frame'].endswith('/code/me/clone/phone/screenshots/run1/a.png'), meta)
        self.assertEqual(folder.name, digest((folder / 'item.json').read_bytes()), 'an item has the hash of its text as its name')
        self.assertIn(f'{folder.name},{meta["files"]["frame"]},Fire', (copy / 'labels.csv').read_text())
        question, = (copy / 'questions').iterdir()
        self.assertIn(f'../items/{folder.name}/crop.png', question.read_text())
        self.assertNotEqual(question.name, 'question-old.md')
        self.assertEqual(json.loads((copy / 'log.jsonl').read_text())['id'], folder.name)
        self.assertEqual((copy / 'labels-quarantine.csv').read_text(), f'{folder.name},a reason\n')
        self.assertEqual((copy.parent / 'labelled/labels.csv').read_text().strip(), 'the tracked catalogue')
        if not WINDOWS:   # issue #176: beside the copy as beside the answers on the PC, also when the copy is made again
            self.assertEqual(os.readlink(copy.parent / 'cells'), f'{w.there}/code/me/clone/phone/datasets/cells')
            self.assertEqual(w.call('prep', 'wo4')[0], 0)
        done = subprocess.run([sys.executable, str(HERE / 'fix_store.py')], cwd=w.here, env={**w.env, 'TOS_REVIEW': str(store), 'TOS_SHOTS': 'x'}, capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('is not the copy of macrun.sh prep', done.stderr)
        self.assertEqual({p: p.read_bytes() for p in store.rglob('*') if p.is_file()}, before, 'another store is never touched')

    def test_only_a_recording_of_the_pc_gets_another_name(self):
        for name, new in ((OLD + 'run\\b.png', '/s/run/b.png'), ('c:/projects/autospinner/phone/screenshots/run/b.png', '/s/run/b.png'), ('D:\\other\\b.png', 'D:\\other\\b.png'), ('', ''), (None, None), (7, 7)):
            self.assertEqual(fix_store.moved(name, '/s'), new)


@unittest.skipIf(WINDOWS, NO_GROUPS)
class TheGuardAndTheSlots(unittest.TestCase):
    """sup.py itself, as macrun.sh starts it, with small numbers and a file for the number of the connections."""
    NUMBERS = {'slots': 1, 'most': 2000, 'soft': 1200, 'low': 800, 'still': 60, 'rest': 0.2}

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='macrun-')
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.running = []
        self.addCleanup(self.end_all)
        write(self.base / 'sysctl', f'#!/bin/sh\ncat "{self.base}/tcp"\n', True)
        self.tcp(90)

    def end_all(self):
        for child in self.running:
            if child.poll() is None:
                child.terminate()   # our own child, by its handle
            child.wait()

    def tcp(self, number):
        write(self.base / 'tcp.new', f'{number}\n')
        os.replace(self.base / 'tcp.new', self.base / 'tcp')

    def start(self, name, command, minutes='5', **numbers):
        """One job: (its folder, its sup.py)."""
        job = self.base / 'wo9.data' / f'job-{name}' if '/' not in name else self.base / f'{name.split("/")[0]}.data' / f'job-{name.split("/")[1]}'
        job.mkdir(parents=True)
        program = job.parent / 'sup.py'
        shutil.copyfile(HERE / 'sup.py', program)
        env = {**os.environ, 'HOME': str(self.base), 'MACRUN_TEST': json.dumps({**self.NUMBERS, 'connections': str(self.base / 'sysctl'), **numbers})}
        with (job / 'log').open('w') as log:
            child = subprocess.Popen([sys.executable, '-B', str(program), str(job), minutes, command], env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        self.running.append(child)
        return job, child

    def until(self, what, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            if what():
                return True
            time.sleep(0.05)
        return bool(what())

    def end_of(self, job):
        self.assertTrue(self.until((job / 'exit').exists), (job / 'log').read_text())
        time.sleep(0.1)
        return (job / 'exit').read_text(), (job / 'log').read_text()

    def test_the_exit_code_and_the_slot(self):
        job, _ = self.start('a', 'echo hello; exit 4')
        code, log = self.end_of(job)
        self.assertEqual((code, 'hello' in log), ('4', True), log)
        self.assertEqual([p.name for name in ('.slots', '.queue') for p in (self.base / name).iterdir()], [])

    def test_the_time_limit_ends_the_whole_group(self):
        job, _ = self.start('a', f'sleep 300 & echo $! > {self.base}/pid; wait', '0.02')
        code, log = self.end_of(job)
        self.assertEqual(code, '137')
        self.assertIn('ENDED BY THE GUARD: its time limit', log)
        pid = int((self.base / 'pid').read_text())
        self.assertTrue(self.until(lambda: not alive(pid), 10), 'the child of the command has ended too')

    def test_the_stop_file_ends_a_command_and_a_job_that_waits(self):
        first, _ = self.start('a', 'sleep 300')
        self.assertTrue(self.until(lambda: 'starts' in (first / 'log').read_text()))
        second, _ = self.start('b', f'touch {self.base}/never')
        self.assertTrue(self.until(lambda: 'waits for its turn' in (second / 'log').read_text()))
        (second / 'stop').touch()
        self.assertEqual(self.end_of(second)[0], '143')
        (first / 'stop').touch()
        self.assertEqual(self.end_of(first)[0], '137')
        self.assertFalse((self.base / 'never').exists())

    def test_too_many_connections_stop_the_command_for_a_while(self):
        count = self.base / 'count'
        job, _ = self.start('a', f'for n in $(seq 1 60); do echo $n >> {count}; sleep 0.05; done')
        self.assertTrue(self.until(count.exists))
        self.tcp(1201)
        self.assertTrue(self.until(lambda: 'PAUSED: 1201 TCP connections' in (job / 'log').read_text()))
        time.sleep(0.3)
        size = count.stat().st_size
        self.tcp(900)   # below the bound, but not low enough
        time.sleep(0.6)
        self.assertEqual(count.stat().st_size, size, 'it stands still')
        self.tcp(100)
        code, log = self.end_of(job)
        self.assertEqual((code, len(count.read_text().split())), ('0', 60), log)
        self.assertIn('goes on after', log)

    def test_the_sign_of_the_owner_stops_a_command_and_starts_none(self):
        first, _ = self.start('a', f'while [ ! -f {self.base}/go ]; do echo . >> {self.base}/count; sleep 0.05; done', slots=2)
        self.assertTrue(self.until((self.base / 'count').exists))
        sign = self.base / '.autospinner-android/owner-plays'
        write(sign, 'now')
        self.assertTrue(self.until(lambda: 'PAUSED: the owner wants this machine alone' in (first / 'log').read_text()))
        second, _ = self.start('b', 'echo b', slots=2)
        self.assertTrue(self.until(lambda: 'waits' in (second / 'log').read_text()), 'a slot is free, but nothing starts')
        size = (self.base / 'count').stat().st_size
        time.sleep(1.5)
        self.assertEqual((size, (second / 'exit').exists()), ((self.base / 'count').stat().st_size, False))
        sign.unlink()
        (self.base / 'go').touch()
        self.assertEqual((self.end_of(first)[0], self.end_of(second)[0]), ('0', '0'))

    def test_connections_that_stay_too_many_or_have_no_number_end_the_command(self):
        job, _ = self.start('a', 'sleep 300', still=0.3)
        self.assertTrue(self.until(lambda: 'starts' in (job / 'log').read_text()))
        self.tcp(2001)
        code, log = self.end_of(job)
        self.assertEqual(code, '137')
        self.assertIn('ENDED BY THE GUARD: 2001 TCP connections, the bound is 2000', log)
        self.tcp('many')
        code, log = self.end_of(self.start('b', 'sleep 300')[0])
        self.assertEqual(code, '137')
        self.assertIn('the number of TCP connections cannot be read', log)

    def test_one_slot_and_the_orders_in_front(self):
        """Four jobs for one slot: never two at a time. The first one runs. Then `!`, then the order of `macrun.sh first`, then the usual one, although it came before them."""
        done = self.base / 'done'
        command = f'echo + >> {done}; while [ ! -f {self.base}/go ]; do sleep 0.05; done; echo NAME >> {done}'
        write(self.base / '.first', 'x2 !x3')
        jobs = []
        for name in ('x0/j', 'x1/j', 'x2/j', 'x3/j'):
            job, _ = self.start(name, command.replace('NAME', name[:2]))
            jobs.append(job)
            word = 'starts' if name == 'x0/j' else 'waits for its turn'
            if name != 'x3/j':   # 3 more slots: it does not wait
                self.assertTrue(self.until(lambda: word in (job / 'log').read_text()), name)
        self.assertTrue(self.until(lambda: done.exists() and done.read_text().split() == ['+', '+']), 'the job in front of all has a slot of its own')
        (self.base / 'go').touch()
        for job in jobs:
            self.assertEqual(self.end_of(job)[0], '0')
        order = [word for word in done.read_text().split() if word != '+']
        self.assertEqual(sorted(order[:2]), ['x0', 'x3'])
        self.assertEqual(order[2:], ['x2', 'x1'])

    def test_what_an_ended_job_left_is_taken_away(self):
        ended = subprocess.run([sys.executable, '-c', 'import os; print(os.getpid())'], capture_output=True, text=True).stdout.strip()
        write(self.base / '.slots/0', ended)
        write(self.base / f'.queue/0-1.000-{ended}', '')
        write(self.base / '.queue/0-half', '')
        self.assertEqual(self.end_of(self.start('a', 'true')[0])[0], '0')
        self.assertEqual(list((self.base / '.queue').iterdir()), [])

    def test_hold_lets_the_jobs_of_an_order_start_first(self):
        first, _ = self.start('x0/j', f'while [ ! -f {self.base}/go ]; do sleep 0.05; done')
        self.assertTrue(self.until(lambda: 'starts' in (first / 'log').read_text()))
        done = self.base / 'done'
        jobs = [self.start(f'{name}/j', f'echo {name} >> {done}')[0] for name in ('x1', 'x2')]
        for job in jobs:
            self.assertTrue(self.until(lambda: 'waits' in (job / 'log').read_text()))
        shutil.copyfile(HERE / 'hold.py', self.base / 'hold.py')
        with (self.base / 'hold.log').open('w') as log:
            hold = subprocess.Popen([sys.executable, '-B', str(self.base / 'hold.py'), 'x2,x7', '5'], env={**os.environ, 'MACRUN_HOLD_EVERY': '0.2'}, stdout=log, stderr=log)
        self.running.append(hold)
        self.assertTrue(self.until(lambda: "held {'x1': 1}" in (self.base / 'hold.log').read_text()), (self.base / 'hold.log').read_text())
        (self.base / 'go').touch()
        for job in jobs:
            self.assertEqual(self.end_of(job)[0], '0')
        self.assertEqual(done.read_text().split(), ['x2', 'x1'])
        self.assertEqual(hold.wait(30), 0)
        self.assertIn('gave back 1', (self.base / 'hold.log').read_text())

    def test_release_and_sigterm_give_the_waiting_jobs_back(self):
        first, _ = self.start('x0/j', 'sleep 300')
        self.assertTrue(self.until(lambda: 'starts' in (first / 'log').read_text()))
        for name in ('x1/j', 'x2/j'):
            job, _ = self.start(name, 'true')
            self.assertTrue(self.until(lambda: 'waits' in (job / 'log').read_text()))
        shutil.copyfile(HERE / 'hold.py', self.base / 'hold.py')
        for end in ('release', 'sigterm'):
            hold = subprocess.Popen([sys.executable, '-B', str(self.base / 'hold.py'), 'x2', '5'], env={**os.environ, 'MACRUN_HOLD_EVERY': '0.2'}, stdout=subprocess.DEVNULL)
            self.running.append(hold)
            self.assertTrue(self.until(lambda: len(list((self.base / '.held').glob('*'))) == 1 if (self.base / '.held').exists() else False))
            self.assertEqual(len(list((self.base / '.queue').iterdir())), 1)
            (self.base / '.held/release').touch() if end == 'release' else hold.send_signal(signal.SIGTERM)
            hold.wait(30)
            self.assertEqual((len(list((self.base / '.queue').iterdir())), list((self.base / '.held').iterdir())), (2, []), end)


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


if __name__ == '__main__':
    unittest.main()
