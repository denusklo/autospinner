/*
Status: COMPLETE
Purpose: Tests of remote-run.js (work order 135, issue #86): the whole way of a commit to a second machine and back, with a stand-in for ssh that runs the command on this machine in a folder
         that plays the home folder there. The main point: whatever goes wrong with the connection or the report, the call is INCOMPLETE (exit 3), never a pass, and nothing goes on there.
         No network, no phone. The test runner that "runs there" is a stub that writes a real report (per-test.js).
         Review 135 (M2, M3): missing local data there (a skip without a witness of the PC, a folder with fewer recordings, a layout that is not the one of the merge check) and fewer
         jobs than the commit holds are INCOMPLETE too; the jobs and the platform skips are counted on this side from git.
         Work order 151 (issue #128): the sign "the owner plays through this machine" and the bound of TCP connections. The home folder there is the folder of the scenario (HOME), and the
         number of connections comes from a file in it (REMOTE_RUN_TEST_TCP). On Windows the agent finds no process (no `ps`): there one test only reads the last line.
         Work order 156 (issue #133; review 151, N2): the ONE lock of that machine (the file of remote-android.js), a runner that has ended, and a `ps` without an answer. The tests
         that need `ps` print `SKIP name :: planned skip on Windows: reason` on the PC: they run in WSL and on the second machine.
Usage: node docs/shared-harness/test-remote-run.js
*/
'use strict';

const assert = require('assert');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const zlib = require('zlib');
const { spawn, spawnSync } = require('child_process');
const remote = require('./remote-run.js');

const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'remote-run-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const NODE = process.execPath;
process.env.REMOTE_TEST_OPTIONS = '1';   // this file and each program that it starts can use the options for tests
const tests = [];
const test = (name, fn, skip = '') => tests.push([name, fn, skip]);   // skip: why the test cannot run on this platform (it prints SKIP, never ok)
const WINDOWS = process.platform === 'win32';
const NO_PS = WINDOWS ? 'planned skip on Windows: the agent finds the processes of the run with `ps`, and Windows has no such `ps`; the test runs in WSL and on the second machine' : '';

/** Git's own bash (on a Windows PATH the first `bash` can be the one of WSL). */
function findBash() {
  if (process.platform !== 'win32') return 'bash';
  let dir = spawnSync('git', ['--exec-path'], { encoding: 'utf8' }).stdout.trim();
  for (; dir && path.dirname(dir) !== dir; dir = path.dirname(dir)) if (fs.existsSync(path.join(dir, 'bin', 'bash.exe'))) return path.join(dir, 'bin', 'bash.exe');
  return 'bash';
}
const BASH = findBash();

// ---- the stand-in for ssh: `ssh [-o X]... HOST COMMAND`. SSH_MODE: `cut` ends it in the middle of the run (the pipes close, as when a connection breaks), `deaf` keeps the connection but
// passes no sign of life on, `damage` changes one character of the report, `down` never connects.
const FAKE_SSH = path.join(SCRATCH, 'fake-ssh.js');
fs.writeFileSync(FAKE_SSH, `
const { spawn } = require('child_process');
const args = process.argv.slice(2);
while (args[0] === '-o') args.splice(0, 2);
const [host, ...command] = args;
const mode = process.env.SSH_MODE || '';
if (host !== 'second' || mode === 'down') { console.error('ssh: connect to host ' + host + ' port 22: Connection refused'); process.exit(255); }
const agent = command.join(' ').includes('node -e');
const child = spawn(${JSON.stringify(BASH)}, ['-c', command.join(' ')], { cwd: process.env.SSH_HOME, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, ...(process.platform === 'win32' ? {} : { PATH: process.env.SSH_HOME + '/bin:' + process.env.PATH }), HOME: process.env.SSH_HOME, USERPROFILE: process.env.SSH_HOME, REMOTE_RUN_TEST_TCP: process.env.SSH_HOME + '/tcp', REMOTE_RUN_TEST_NO_PS: process.env.REMOTE_RUN_TEST_NO_PS || '1' } });
child.stderr.on('data', chunk => process.stderr.write(chunk));   // not inherited: a program there never holds a pipe of this machine open
if (!(agent && mode === 'deaf')) process.stdin.pipe(child.stdin);
child.stdin.on('error', () => {});
child.stdout.on('data', chunk => {
  let text = chunk.toString('latin1');
  if (agent && mode === 'damage') text = text.replace(/"gz":"(.{40})(.)/, (all, head, c) => '"gz":"' + head + (c === 'A' ? 'B' : 'A'));
  process.stdout.write(Buffer.from(text, 'latin1'));
  if (agent && mode === 'cut' && text.includes('IN THE MIDDLE')) process.exit(255);
});
child.on('close', code => process.exit(code === null ? 255 : code));
`);

// ---- the stub of run-tests.js in the commit: STUB says what it does ---------------------------------------------------------------------
const STUB = `
const fs = require('fs');
const path = require('path');
const perTest = require('./per-test.js');
const argv = process.argv.slice(2);
const mode = process.env.STUB || 'pass';
const root = path.resolve(__dirname, '..', '..');
const before = perTest.gitState(root);
fs.writeFileSync(process.env.STUB_PID, String(process.pid));
console.log('STUB ARGS ' + argv.join(' '));
const missing = mode === 'missing' ? ['screenshots/run1/a.raw', 'screenshots/optional.png'] : [];
const exit = { fail: 1, slow: 3 }[mode] || 0;
// the modes of the review (M2, M3): skip = a test without its local data; thin = a folder with one recording there; worktree = another layout; fewer = one job of the commit is not
// planned; unnamed = a test and a file left out without a name in the list; named = the same two with their names in the list of the commit (STUB_LIST)
const second = mode === 'skip' ? [['A.two', 'skip', 'the recordings are not on this machine (set TOS_SHOTS)', []]] : ['unnamed', 'named'].includes(mode) ? [['A.two', 'platform-skip', 'made up', []]] : [['A.two', 'ok', '', []]];
const files = [{ file: 'test_a.py', base: 'test_a.py', code: exit === 1 ? 1 : 0, ms: 5, kind: 'unittest', tests: [['A.one', exit === 1 ? 'fail' : 'ok', '', missing], ...second], missing: [], folders: mode === 'thin' ? { 'screenshots/run1': 1 } : {} }];
if (mode !== 'fewer' && !['unnamed', 'named'].includes(mode)) files.push({ file: 'test-b.js', base: 'test-b.js', code: 0, ms: 5, kind: 'lines', tests: [['b', 'ok', '', []]], missing: [] });
const only = argv.includes('--only') ? argv[argv.indexOf('--only') + 1] : '';
const ran = files.filter(f => f.file.includes(only));
const left = ['unnamed', 'named'].includes(mode);
const report = () => perTest.buildReport({ before, after: perTest.gitState(root), layout: mode === 'worktree' ? 'worktree' : 'main folder', tier: argv[0].slice(2), filter: only, started: new Date().toISOString(), wallMs: 1000, jobs: 1,
  verdict: { code: exit, line: ['RUN_TESTS PASS (full)', 'RUN_TESTS FAIL (full)', '', 'RUN_TESTS INCOMPLETE: 1 files slow'][exit] }, planned: ran.map(f => f.file), notRun: left ? [{ file: 'test-b.js', why: 'platform', reason: 'made up' }] : [],
  platformSkips: { files: left ? 1 : 0, tests: left ? 1 : 0, steps: 0 }, results: ran, statusOf: () => 'PASS' });
if (mode === 'holder') {   // a process that outlives this one and keeps its output open
  const holder = require('child_process').spawn(process.execPath, ['-e', 'setTimeout(() => {}, 120000)'], { stdio: ['ignore', 'inherit', 'ignore'], detached: true });
  fs.writeFileSync(process.env.STUB_PID + '.holder', String(holder.pid));
}
if (mode === 'loop') {   // a test process that does not end at SIGTERM, as a test in a loop, with the command of a shard; and a child of the runner that is no test
  const loop = require('child_process').spawn(process.execPath, ['-e', 'process.on("SIGTERM", () => {}); setTimeout(() => {}, 120000)', 'docs/shared-harness/shard_unittest.py', 'a/test_loop.py', '0', '3'], { stdio: 'ignore' });
  require('child_process').spawn(process.execPath, ['-e', 'setTimeout(() => {}, 30000)', 'status'], { stdio: 'ignore' });
  fs.writeFileSync(process.env.STUB_PID + '.loop', String(loop.pid));
}
if (mode === 'orphan') {   // a process below another one that ends when the file "go" is there: then it is no process of the run any more. It counts in a file
  const count = 'let n = 0; setInterval(() => require("fs").writeFileSync(process.argv[1] + ".count", String(++n)), 50); setTimeout(() => {}, 120000);';
  const middle = 'const fs = require("fs"); const c = require("child_process").spawn(process.execPath, ["-e", process.argv[2], process.argv[1]], { stdio: "ignore", detached: true }); fs.writeFileSync(process.argv[1] + ".orphan", String(c.pid)); setInterval(() => { if (fs.existsSync(process.argv[1] + ".go")) process.exit(0); }, 20);';
  require('child_process').spawn(process.execPath, ['-e', middle, process.env.STUB_PID, count], { stdio: 'ignore' });
}
if (mode === 'left') {   // a test process that goes on with its work (a count in a file) and holds the output; the runner ends when the file "go" is there
  const left = require('child_process').spawn(process.execPath, ['-e', 'let n = 0; setInterval(() => require("fs").writeFileSync(process.argv[2], String(++n)), 50); setTimeout(() => {}, 120000)', 'test_left.py', process.env.STUB_PID + '.count'], { stdio: ['ignore', 'inherit', 'ignore'] });
  fs.writeFileSync(process.env.STUB_PID + '.left', String(left.pid));
  setInterval(() => { if (fs.existsSync(process.env.STUB_PID + '.go')) process.exit(0); }, 20);
}
if (['wait', 'holder', 'loop', 'left', 'orphan'].includes(mode)) { console.log('IN THE MIDDLE'); setTimeout(() => {}, 120000); }
else {
  if (mode === 'dirty') fs.writeFileSync(path.join(root, 'left-behind.txt'), 'x');
  if (mode !== 'silent') perTest.writeReport(argv[argv.indexOf('--json') + 1], report());
  console.log('STUB DONE');
  process.exitCode = mode === 'liar' ? 1 : exit;
}
`;

const run = (command, args, options = {}) => { const r = spawnSync(command, args, { encoding: 'utf8', ...options }); assert.strictEqual(r.status, 0, `${args.join(' ')}: ${r.stderr}`); return r.stdout.trim(); };
const git = (dir, ...args) => run('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args]);

let worlds = 0;
/** This machine (`here`: a repository with remote-run.js and one commit) and the second one (`home` with an empty clone), each scenario with its own pair.
 *  `list`: the entries of platform-skips.json of the commit; `tiers`: its test-tiers.json. */
function makeWorld(list = [], tiers = { slow: [], skip: [] }) {
  const dir = path.join(SCRATCH, `w${worlds++}`);
  const here = path.join(dir, 'here');
  const home = path.join(dir, 'home');
  const clone = path.join(home, 'code', 'clone');
  const shared = path.join(here, 'docs', 'shared-harness');
  fs.mkdirSync(shared, { recursive: true });
  fs.mkdirSync(clone, { recursive: true });
  fs.mkdirSync(path.join(here, 'phone', 'screenshots'), { recursive: true });   // the recordings of this machine (an empty folder: git does not see it)
  for (const name of ['remote-run.js', 'per-test.js', 'platform.js', 'tier-names.js', 'watch-job.js']) fs.copyFileSync(path.join(__dirname, name), path.join(shared, name));
  fs.writeFileSync(path.join(shared, 'platform-skips.json'), JSON.stringify({ skips: list }));
  fs.writeFileSync(path.join(shared, 'test-tiers.json'), JSON.stringify(tiers));
  for (const name of ['test_a.py', 'test-b.js']) fs.writeFileSync(path.join(here, name), '');   // the two test files of the commit: the stub "runs" them
  fs.writeFileSync(path.join(shared, 'run-tests.js'), STUB);
  git(here, 'init', '-q', '-b', 'master');
  git(here, 'add', '-A');
  git(here, 'commit', '-q', '-m', 'base');
  git(here, 'checkout', '-q', '-b', 'wo/t1');
  fs.writeFileSync(path.join(here, 'work.txt'), '1');
  git(here, 'add', '-A');
  git(here, 'commit', '-q', '-m', 'work');
  git(clone, 'init', '-q', '-b', 'master');
  fs.writeFileSync(path.join(home, 'tcp'), '44\n');   // the TCP connections of "that machine"
  const settings = path.join(dir, 'settings.json');
  fs.writeFileSync(settings, JSON.stringify({ host: 'second', repo: 'code/clone', ssh: [NODE, FAKE_SSH] }));
  const pidFile = path.join(dir, 'pid');
  const watch = path.join(dir, 'watch');
  const world = { dir, here, home, clone, settings, pidFile, watch, commit: git(here, 'rev-parse', 'HEAD'), sign: path.join(home, ...remote.SIGN), tcp: path.join(home, 'tcp'), lock: path.join(home, remote.SIGN[0], 'lock') };
  /** A stand-in for `ps` there (not on Windows): the real one; with the file `slow-ps` its answer comes a second late and `snaps` counts the lists; with `no-ps` it gives no answer;
   *  with `hang-ps` it does not end, and with `hang-once` one list does not. */
  world.standInPs = () => {
    const real = spawnSync('sh', ['-c', 'command -v ps'], { encoding: 'utf8' }).stdout.trim();
    fs.mkdirSync(path.join(home, 'bin'));
    fs.writeFileSync(path.join(home, 'bin', 'ps'), `#!/bin/sh\n[ ! -e "$HOME/no-ps" ] || exit 1\n[ ! -e "$HOME/hang-ps" ] || exec sleep 60\nif [ -e "$HOME/hang-once" ]; then rm "$HOME/hang-once"; exec sleep 60; fi\nout=$(${real} "$@") || exit 1\nif [ -e "$HOME/slow-ps" ]; then echo x >> "$HOME/snaps"; sleep 1; fi\nprintf '%s\\n' "$out"\n`, { mode: 0o755 });
  };
  /** One call of remote-run.js: {code, out}. */
  world.call = (args = [], env = {}) => new Promise(resolve => {
    const child = spawn(NODE, [path.join(shared, 'remote-run.js'), '--config', settings, '--beat', '0.3', '--wait', '0', ...args],
      { cwd: here, env: { ...process.env, WATCHDOG_DIR: watch, SSH_HOME: home, STUB_PID: pidFile, SSH_MODE: '', STUB: '', ...env } });
    let [out, err] = ['', ''];
    child.stdout.on('data', chunk => { out += chunk; });
    child.stderr.on('data', chunk => { err += chunk; });
    child.on('close', code => resolve({ code, out: err + out }));   // not in the order of their arrival: on a busy machine a line of stderr came behind the last line
  });
  /** The agent alone, as ssh starts it there (after a call, so that the commit is there): `asked` other numbers, `change` another text of it. Its lines come back when it ended. */
  world.agent = (env, asked, change = text => text) => new Promise(resolve => {
    const text = change(remote.agentText({ nonce: 'a'.repeat(16), commit: world.commit, tier: 'full', only: '', args: ['--full'], waitMin: 0, silenceSec: 600, lookMs: 10, oldMs: 10000, most: remote.MOST, ...asked }));
    const child = spawn(NODE, ['-e', text], { cwd: clone, stdio: ['pipe', 'pipe', 'inherit'],
      env: { ...process.env, ...(WINDOWS ? {} : { PATH: `${home}/bin:${process.env.PATH}` }), HOME: home, USERPROFILE: home, REMOTE_RUN_TEST_TCP: world.tcp, REMOTE_RUN_TEST_NO_PS: '1', STUB_PID: pidFile, ...env } });
    let out = '';
    child.stdout.on('data', chunk => { out += chunk; });
    child.on('close', () => resolve(out));
  });
  world.gitFiles = () => fs.readdirSync(path.join(clone, '.git')).filter(name => name.startsWith('remote-run'));
  world.reports = () => { const dirOf = path.join(watch, 'results'); return fs.existsSync(dirOf) ? fs.readdirSync(dirOf) : []; };
  return world;
}
const alive = pid => { try { process.kill(pid, 0); return true; } catch (error) { return error.code === 'EPERM'; } };
async function gone(pid, limitMs = 60000) { for (const end = Date.now() + limitMs; Date.now() < end;) { if (!alive(pid)) return true; await new Promise(resolve => setTimeout(resolve, 100)); } return !alive(pid); }
const lastLine = out => out.trim().split(/\r?\n/).pop();

test('a passing run: the commit arrives without a branch, the report comes back, exit 0 and the words `NOT the merge check`; the job file says it ended', async () => {
  const w = makeWorld();
  const { code, out } = await w.call(['HEAD', '--only', 'test_a', '--jobs', '3']);   // HEAD: the name is still the one of the branch (issue #140)
  assert.strictEqual(code, 0, out);
  assert.match(lastLine(out), new RegExp(`^REMOTE_RUN PASS \\(full, only test_a; 0 platform skips: 0 files, 0 tests, 0 steps\\) of ${w.commit.slice(0, 12)} on ${process.platform}: 1 jobs, 2 tests, 1 s\\. An early check, NOT the merge check$`));
  assert.match(out, /^STUB ARGS --full --only test_a --jobs 3 --json /m);
  assert.match(out, /^REMOTE_RUN TCP connections at most 44 on that machine \(44 at the start of the run\), the bound is 2000$/m);
  assert.strictEqual(git(w.clone, 'rev-parse', 'HEAD'), w.commit);
  assert.strictEqual(git(w.clone, 'branch', '--list', '--format=%(refname)').replace(/^\(.*\)$/m, ''), '', 'no branch there');
  assert.strictEqual(git(w.clone, 'for-each-ref', '--format=%(refname)'), 'refs/remote-run/t1');
  assert.deepStrictEqual(w.gitFiles(), [], 'no lock and no report stay there');
  const [name, ...more] = w.reports();
  assert.deepStrictEqual([more.length, name.startsWith(`${w.commit.slice(0, 12)}-full-`)], [0, true]);
  assert.strictEqual(JSON.parse(fs.readFileSync(path.join(w.watch, 'results', name), 'utf8')).commit, w.commit);
  const job = JSON.parse(fs.readFileSync(path.join(w.watch, 'jobs', 'remote-t1.json'), 'utf8'));
  assert.deepStrictEqual([job.status, job.exit, /REMOTE_RUN PASS/.test(job.last_line)], ['ended', 0, true]);
});

test('a failed test is exit 1, a slow file is INCOMPLETE; --changed sends the merge base, so an old master there does not matter', async () => {
  const w = makeWorld();
  const failed = await w.call([], { STUB: 'fail' });
  assert.deepStrictEqual([failed.code, /^REMOTE_RUN FAIL /.test(lastLine(failed.out))], [1, true], failed.out);
  const slow = await w.call(['--changed'], { STUB: 'slow' });
  assert.deepStrictEqual([slow.code, /^REMOTE_RUN INCOMPLETE: .*exit 3/.test(lastLine(slow.out))], [3, true], slow.out);
  assert.match(slow.out, new RegExp(`^STUB ARGS --changed ${git(w.here, 'rev-parse', 'master')} --json `, 'm'));
});

test('the connection breaks in the middle of the run: INCOMPLETE, no report, and the run there ends by itself; the next call works', async () => {
  const w = makeWorld();
  const { code, out } = await w.call(['--silence', '600'], { STUB: 'wait', SSH_MODE: 'cut' });   // 600 s: only the end of the connection can stop the run there, not the silence
  assert.strictEqual(code, 3, out);
  assert.match(lastLine(out), /^REMOTE_RUN INCOMPLETE: the connection ended before the result came \(ssh: exit 255\)\. Not a pass and not a failure: run again$/);
  assert.doesNotMatch(out, /REMOTE_RUN (PASS|FAIL)/);
  assert.deepStrictEqual(w.reports(), []);
  assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8'))), 'the runner there was ended (it would have waited two minutes)');
  for (let n = 0; n < 100 && w.gitFiles().length; n++) await new Promise(resolve => setTimeout(resolve, 100));
  assert.deepStrictEqual(w.gitFiles(), [], 'the lock is given back');
  assert.strictEqual((await w.call()).code, 0, 'the next call');
});

test('after a lost connection the lock comes back also when a process there still holds the output of the runner', async () => {
  const w = makeWorld();
  const { code, out } = await w.call(['--silence', '600'], { STUB: 'holder', SSH_MODE: 'cut' });
  const holder = Number(fs.readFileSync(`${w.pidFile}.holder`, 'utf8'));
  try {
    assert.strictEqual(code, 3, out);
    for (let n = 0; n < 300 && w.gitFiles().length; n++) await new Promise(resolve => setTimeout(resolve, 100));
    assert.deepStrictEqual(w.gitFiles(), []);
    assert.ok(alive(holder), 'the holder still lives: the agent did not wait for it');
  } finally { if (alive(holder)) process.kill(holder); }   // the process that this test started, by its ID, seen alive one line before
});

test('a connection that stays open but silent, and a run over the time limit, end the run there too: INCOMPLETE', async () => {
  const [deaf, late] = [makeWorld(), makeWorld()];
  const [a, b] = await Promise.all([deaf.call(['--silence', '3'], { STUB: 'wait', SSH_MODE: 'deaf' }), late.call(['--limit', '0.15'], { STUB: 'wait' })]);
  assert.strictEqual(a.code, 3, a.out);
  assert.match(lastLine(a.out), /^REMOTE_RUN INCOMPLETE: the connection ended before the result came/);
  assert.strictEqual(b.code, 3, b.out);
  assert.match(lastLine(b.out), /^REMOTE_RUN INCOMPLETE: no result within 0\.15 minutes/);
  for (const w of [deaf, late]) assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8'))));
});

test('a damaged report, no report, a tree that changed during the run and an exit code that does not fit are INCOMPLETE, also when the runner said PASS', async () => {
  const cases = [
    [{ SSH_MODE: 'damage' }, /the report is damaged/], [{ STUB: 'silent' }, /ended with exit 0 and wrote no report/], [{ STUB: 'dirty' }, /was not clean, or it changed during the run/],
    [{ STUB: 'liar' }, /exit 0 in the report, 1 of the program/], [{ SSH_MODE: 'down' }, /the commit could not be sent \(git push, exit 128\)/],
  ];
  const answers = await Promise.all(cases.map(([env]) => makeWorld().call([], env)));
  answers.forEach(({ code, out }, n) => {
    assert.strictEqual(code, 3, out);
    assert.match(lastLine(out), /^REMOTE_RUN INCOMPLETE: /);
    assert.match(lastLine(out), cases[n][1]);
  });
});

test('one tier at a time: a live lock is busy (nothing is checked out), the lock of an ended process is taken over; a clone that is not clean is refused', async () => {
  const w = makeWorld();
  const lock = path.join(w.clone, '.git', 'remote-run.lock');
  fs.writeFileSync(lock, JSON.stringify({ pid: process.pid, commit: 'c'.repeat(40), started: 'today' }));
  const busy = await w.call();
  assert.strictEqual(busy.code, 3, busy.out);
  assert.match(lastLine(busy.out), new RegExp(`the second machine refused: busy: process ${process.pid} holds the lock \\(commit cccccccccccc, since today\\)`));
  assert.strictEqual(spawnSync('git', ['-C', w.clone, 'rev-parse', '--verify', '--quiet', 'HEAD']).status, 1, 'the commit was not checked out under the run that holds the lock');
  assert.ok(fs.existsSync(lock), 'the lock of another process stays');
  const ended = spawnSync(NODE, ['-e', 'console.log(process.pid)'], { encoding: 'utf8' }).stdout.trim();
  fs.writeFileSync(lock, JSON.stringify({ pid: Number(ended), commit: 'c', started: 'yesterday' }));
  assert.strictEqual((await w.call()).code, 0);
  fs.writeFileSync(path.join(w.clone, 'somebody.txt'), 'x');
  const dirty = await w.call();
  assert.deepStrictEqual([dirty.code, /the clone is not clean .*somebody\.txt/.test(lastLine(dirty.out))], [3, true], dirty.out);
  assert.ok(fs.existsSync(path.join(w.clone, 'somebody.txt')), 'nothing there is cleaned up by force');
});

// ---- review 135, M2 and M3: missing local data there and fewer jobs than the commit holds, through the whole call ------------------------------
test('review 135 M2: a test that was skipped there for its local data is INCOMPLETE with the number and the name; the same skip in a report of the PC for this commit makes it count', async () => {
  const w = makeWorld();
  const out = path.join(w.dir, 'out');
  fs.mkdirSync(out);
  const first = await w.call(['--out', out], { STUB: 'skip' });   // the case of the review: 1 file, a skip with the reason "the recordings are not on this machine": it was PASS
  assert.strictEqual(first.code, 3, first.out);
  assert.match(lastLine(first.out), /^REMOTE_RUN INCOMPLETE: .*; 1 test\(s\) did not run there, without a name in docs\/shared-harness\/platform-skips\.json and without the same skip in a report of the PC for this commit: test_a\.py :: A\.two \(the recordings are not on this machine \(set TOS_SHOTS\)\)\. Not a pass and not a failure$/);
  assert.doesNotMatch(first.out, /REMOTE_RUN PASS/);
  const there = JSON.parse(fs.readFileSync(path.join(out, fs.readdirSync(out)[0]), 'utf8'));
  assert.strictEqual(there.remote, true, 'the saved report says that it came from the second machine: it is never its own witness, also when that machine runs Windows');
  fs.writeFileSync(path.join(out, 'pc.json'), JSON.stringify({ ...there, platform: 'win32', remote: undefined }));   // what the full check of the PC writes with RUN_TESTS_JSON
  const excused = await w.call(['--out', out], { STUB: 'skip' });
  assert.strictEqual(excused.code, 0, excused.out);
  assert.match(lastLine(excused.out), /^REMOTE_RUN PASS \(full; 0 platform skips: 0 files, 0 tests, 0 steps\) of \w{12} on \w+: 2 jobs, 3 tests, 1 skipped as on the PC, 1 s\. An early check, NOT the merge check$/);
});

test('review 135 M2: a folder with fewer recordings there than here, a run in another layout, and no recordings folder on this machine are INCOMPLETE, each with its name', async () => {
  const [thin, other, blind] = [makeWorld(), makeWorld(), makeWorld()];
  fs.mkdirSync(path.join(thin.here, 'phone', 'screenshots', 'run1'));
  for (const name of ['a.raw', 'b.png', 'notes.md']) fs.writeFileSync(path.join(thin.here, 'phone', 'screenshots', 'run1', name), 'x');   // two recordings here, the stub listed one there
  fs.rmSync(path.join(blind.here, 'phone'), { recursive: true });
  const [fewer, layout, none] = await Promise.all([thin.call([], { STUB: 'thin' }), other.call([], { STUB: 'worktree' }), blind.call()]);
  assert.strictEqual(fewer.code, 3, fewer.out);
  assert.match(fewer.out, /^FEWER THERE phone\/screenshots\/run1: 1 recording\(s\) there, 2 here$/m);
  assert.match(lastLine(fewer.out), /^REMOTE_RUN INCOMPLETE: .*; 1 folder\(s\) hold fewer recordings there than here .*: phone\/screenshots\/run1 \(1 there, 2 here\)\. Not a pass and not a failure$/);
  assert.strictEqual(layout.code, 3, layout.out);
  assert.match(lastLine(layout.out), /^REMOTE_RUN INCOMPLETE: .*; the run there was in a worktree: not comparable with the merge check/);
  assert.strictEqual(none.code, 3, none.out);   // review 135 L3: before, no folder here meant "no recording is old there"
  assert.match(lastLine(none.out), /^REMOTE_RUN INCOMPLETE: .*; the recordings of this machine were not found \(no phone\/screenshots beside the git folder\)/);
});

test('review 135 M3: this side counts the jobs of the commit from git: a job that was not planned there, and a file or a test left out without its name in the list, are INCOMPLETE', async () => {
  const runsOn = ['win32', ...['darwin', 'linux'].filter(p => p !== process.platform)].slice(0, 2);
  const entry = (file, test) => ({ file, test, runsOn, reason: 'made up for the test of the call' });
  const [fewer, fits] = await Promise.all([makeWorld().call([], { STUB: 'fewer' }), makeWorld([entry('test-b.js', '(whole file)'), entry('test_a.py', 'A.two')]).call([], { STUB: 'named' })]);
  assert.strictEqual(fewer.code, 3, fewer.out);
  assert.match(lastLine(fewer.out), /^REMOTE_RUN INCOMPLETE: \(full; 0 platform skips: 0 files, 0 tests, 0 steps\) of \w{12} on \w+: 1 jobs, 2 tests, 1 s; 1 of 2 job\(s\) that the commit holds were not planned there: test-b\.js\. Not a pass and not a failure$/);
  // a run that left a file and a test out, both named in the list of the commit for the platform of the report: a pass, and the last line carries the numbers, counted here
  if (process.platform === 'win32') {   // the "second machine" of this test is this PC: for win32 the list names nothing, so what the stub left out has no name (review 135, H1)
    assert.strictEqual(fits.code, 3, fits.out);
    assert.match(lastLine(fits.out), /2 file\(s\) or test\(s\) were left out there without their name in docs\/shared-harness\/platform-skips\.json of the commit: test-b\.js \(whole file\), test_a\.py :: A\.two/);
    return;
  }
  assert.strictEqual(fits.code, 0, fits.out);
  assert.match(lastLine(fits.out), /^REMOTE_RUN PASS \(full; 2 platform skips: 1 files, 1 tests, 0 steps\) of \w{12} on \w+: 1 jobs, 2 tests, 1 s\. An early check, NOT the merge check$/);
});

test('review 135 L3 and L5: no answer of `ps` there is a refusal; --changed against a ref that holds the commit itself is refused before anything is sent', async () => {
  const w = makeWorld();
  const blind = await w.call([], { REMOTE_RUN_TEST_NO_PS: 'no answer' });
  assert.strictEqual(blind.code, 3, blind.out);
  assert.match(lastLine(blind.out), /^REMOTE_RUN INCOMPLETE: the second machine refused: `ps` gave no answer there: a run of run-tests\.js that somebody started by hand could not be seen/);
  assert.deepStrictEqual(w.gitFiles(), [], 'the lock is given back');
  const same = await w.call(['--changed', 'wo/t1']);   // HEAD is wo/t1: the merge base is the commit
  assert.strictEqual(same.code, 2, same.out);
  assert.match(same.out, /REMOTE_RUN REFUSED --changed: wo\/t1 holds \w{12} itself, so no file is changed against it/);
  assert.doesNotMatch(same.out, /STUB ARGS/);
});

test('a pass there without a recording that THIS machine has is INCOMPLETE; a file that neither machine has does not matter', async () => {
  const w = makeWorld();
  const without = await w.call([], { STUB: 'missing' });
  assert.strictEqual(without.code, 0, without.out);
  fs.mkdirSync(path.join(w.here, 'phone', 'screenshots', 'run1'), { recursive: true });
  fs.writeFileSync(path.join(w.here, 'phone', 'screenshots', 'run1', 'a.raw'), 'x');
  const { code, out } = await w.call([], { STUB: 'missing' });
  assert.strictEqual(code, 3, out);
  assert.match(out, /^NOT FOUND THERE phone\/screenshots\/run1\/a\.raw: 1 look\(s\), first test_a\.py :: A\.one$/m);
  assert.match(lastLine(out), /; 1 recording\(s\) of this machine were not found there \(send them: remote-data\.js\): phone\/screenshots\/run1\/a\.raw\. Not a pass and not a failure$/);
});

// ---- work order 151: the owner plays through that machine, and the bound of TCP connections ----------------------------------------------------
const started = async w => { for (let n = 0; n < 600 && !fs.existsSync(w.pidFile); n++) await new Promise(resolve => setTimeout(resolve, 100)); return fs.existsSync(w.pidFile); };
test('work order 151: while the owner plays nothing is sent and nothing starts; the agent looks by itself; a sign that cannot be read is a sign', async () => {
  const w = makeWorld();
  fs.mkdirSync(path.dirname(w.sign), { recursive: true });
  fs.writeFileSync(w.sign, '2026-12-25 21:00:00\n');
  const { code, out } = await w.call();
  assert.strictEqual(code, 3, out);
  assert.strictEqual(lastLine(out), 'REMOTE_RUN INCOMPLETE: the second machine refused: the owner plays through this machine since 2026-12-25 21:00:00. Not a pass and not a failure: wait until the commander removes the sign, and do not try again in a loop');
  assert.doesNotMatch(out, /STUB ARGS|started there/);
  assert.strictEqual(git(w.clone, 'for-each-ref', '--format=%(refname)'), '', 'no byte of the commit went there');
  // the agent alone, started there by hand, so without the look of this side
  git(w.here, 'push', '-q', w.clone, 'HEAD:refs/remote-run/by-hand');
  const asked = { nonce: 'abcdef0123456789', commit: w.commit, tier: 'full', only: '', args: ['--full'], waitMin: 0, silenceSec: 600, lookMs: 50, most: remote.MOST };
  const agent = () => new Promise(resolve => {   // its input stays open: an end of the input is a lost connection
    const child = spawn(BASH, ['-c', remote.nodeThere({ repo: 'code/clone', path: [] }, remote.agentText(asked))], { cwd: w.home, stdio: ['pipe', 'pipe', 'inherit'], env: { ...process.env, HOME: w.home, USERPROFILE: w.home, REMOTE_RUN_TEST_TCP: w.tcp, REMOTE_RUN_TEST_NO_PS: '1', STUB_PID: w.pidFile, STUB: '' } });
    let out = '';
    child.stdout.on('data', chunk => { out += chunk; });
    child.on('close', () => resolve(out));
  });
  assert.match(await agent(), /^@@REMOTE-RUN abcdef0123456789 refused \{"why":"the owner plays through this machine since 2026-12-25 21:00:00"/m);
  fs.unlinkSync(w.sign);
  fs.mkdirSync(w.sign);
  assert.match(await agent(), /^@@REMOTE-RUN abcdef0123456789 refused \{"why":"the owner plays through this machine since an unknown time \(EISDIR\)"/m);
  assert.strictEqual(spawnSync('git', ['-C', w.clone, 'rev-parse', '--verify', '--quiet', 'HEAD']).status, 1, 'the commit was not checked out');
  assert.deepStrictEqual(w.gitFiles(), [], 'the lock is given back');
  fs.rmdirSync(w.sign);
  assert.strictEqual((await w.call()).code, 0, 'without the sign the next call works');
});

test('work order 151: the sign comes while a run is under way: the run ends itself, INCOMPLETE with these words, and the lock comes back', async () => {
  const w = makeWorld();
  const run = w.call(['--silence', '600'], { STUB: 'wait' });
  assert.ok(await started(w), 'the runner there started');
  fs.mkdirSync(path.dirname(w.sign), { recursive: true });
  fs.writeFileSync(w.sign, '2026-12-25 21:00:00\n');
  const { code, out } = await run;
  assert.strictEqual(code, 3, out);
  assert.match(lastLine(out), /^REMOTE_RUN INCOMPLETE: the second machine ended the run: the owner plays through this machine since 2026-12-25 21:00:00\. Not a pass and not a failure: wait until the commander removes the sign/);
  assert.doesNotMatch(out, /REMOTE_RUN (PASS|FAIL)/);
  assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8'))), 'the runner there was ended (it would have waited two minutes)');
  assert.deepStrictEqual([w.gitFiles(), w.reports()], [[], []], 'no lock, and no report');
});

test('work order 151: too many TCP connections there, or no number: no start; and a run under way ends itself with the number', async () => {
  const w = makeWorld();
  for (const [text, words] of [['2001\n', /refused: 2001 TCP connections on that machine before the start, the bound is 2000: another program holds them\. Run again in a minute\. /], ['many\n', /refused: the number of TCP connections there cannot be read /], ['', /refused: the number of TCP connections there cannot be read /]]) {
    fs.writeFileSync(w.tcp, text);
    const { code, out } = await w.call();
    assert.strictEqual(code, 3, out);
    assert.match(lastLine(out), words);
    assert.doesNotMatch(out, /STUB ARGS/);
    assert.strictEqual(spawnSync('git', ['-C', w.clone, 'rev-parse', '--verify', '--quiet', 'HEAD']).status, 1, 'the commit was not checked out');
  }
  fs.writeFileSync(w.tcp, '2000\n');   // the bound itself is not above the bound
  const run = w.call(['--silence', '600'], { STUB: 'wait' });
  assert.ok(await started(w), 'the runner there started');
  fs.writeFileSync(w.tcp, '2500\n');
  const { code, out } = await run;
  assert.strictEqual(code, 3, out);
  assert.match(lastLine(out), /^REMOTE_RUN INCOMPLETE: the second machine ended the run: 2500 TCP connections on that machine \(2000 at the start of the run\), the bound is 2000; the test files that ran: not known\. Not a pass and not a failure: run again$/);
  assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8'))));
  assert.deepStrictEqual(w.gitFiles(), []);
  // a run whose number does not come any more
  const blind = makeWorld();
  const second = blind.call(['--silence', '600'], { STUB: 'wait' });
  assert.ok(await started(blind));
  fs.unlinkSync(blind.tcp);
  assert.match(lastLine((await second).out), /^REMOTE_RUN INCOMPLETE: the second machine ended the run: the number of TCP connections there cannot be read\. /);
  assert.ok(await gone(Number(fs.readFileSync(blind.pidFile, 'utf8'))));
  assert.throws(() => remote.parse(['--most', String(remote.MOST + 1)]), remote.Refused, 'nobody can raise the bound');
  assert.deepStrictEqual([remote.parse([]).most, remote.parse([]).lookMs, remote.MOST, remote.SIGN], [2000, 10, 2000, ['.autospinner-android', 'owner-plays']]);
});

test('work order 151: a test process in a loop ends at once when the connections are too many, also when it does not end at SIGTERM; the line names its file', async () => {
  const w = makeWorld();
  const run = w.call(['--silence', '600'], { STUB: 'loop' });
  assert.ok(await started(w), 'the runner there started');
  await new Promise(resolve => setTimeout(resolve, 1500));   // the agent reads its process list beside the run
  const loop = Number(fs.readFileSync(`${w.pidFile}.loop`, 'utf8'));
  fs.writeFileSync(w.tcp, '2500\n');
  const { code, out } = await run;
  assert.strictEqual(code, 3, out);
  if (process.platform === 'win32') {   // no `ps` there: the agent finds no test process. The one of this test ends here, by its ID
    assert.match(lastLine(out), /the bound is 2000; the test files that ran: not known\. /);
    if (alive(loop)) process.kill(loop);
    return;
  }
  assert.match(lastLine(out), /the bound is 2000; the test files that ran: test_loop\.py\. Not a pass and not a failure: run again$/);
  assert.ok(await gone(loop, 5000) && await gone(Number(fs.readFileSync(w.pidFile, 'utf8')), 5000), 'the test process (it does not end at SIGTERM) and the runner have ended');
});

// ---- work order 156 (issue #133; review 151, N2): ONE test run at a time there, a runner that has ended, a `ps` without an answer -------------------------
const android = require('./remote-android.js');   // the other program that takes the lock of that machine, with the same function (test-remote-android.js)
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const until = async (fn, limitMs = 60000) => { for (const end = Date.now() + limitMs; Date.now() < end;) { if (fn()) return true; await sleep(50); } return Boolean(fn()); };
const endedPid = () => Number(spawnSync(NODE, ['-e', 'console.log(process.pid)'], { encoding: 'utf8' }).stdout);

test('work order 156: ONE test run at a time on that machine: while an Android run holds its lock no tier starts; a tier holds the same lock, in the form that remote-android.js reads', async () => {
  const w = makeWorld();
  fs.mkdirSync(path.dirname(w.lock), { recursive: true });
  assert.strictEqual(typeof remote.takeMachineLock(w.lock), 'function', 'this process is "the Android run"');
  const busy = await w.call();
  assert.strictEqual(busy.code, 3, busy.out);
  assert.match(lastLine(busy.out), new RegExp(`the second machine refused: busy: process ${process.pid} holds the lock of that machine \\(an Android run or a test tier: ONE test run at a time there\\)`));
  assert.doesNotMatch(busy.out, /STUB ARGS|started there/);
  assert.strictEqual(spawnSync('git', ['-C', w.clone, 'rev-parse', '--verify', '--quiet', 'HEAD']).status, 1, 'nothing was checked out');
  assert.deepStrictEqual([w.gitFiles(), fs.readFileSync(w.lock, 'utf8')], [[], String(process.pid)], 'the lock of the clone is given back, and the lock of the other run stays');
  fs.writeFileSync(w.lock, '');   // a file without a number is a run that starts now
  assert.match(lastLine((await w.call()).out), /busy: a process that starts now holds the lock of that machine/);
  fs.writeFileSync(w.lock, String(endedPid()));   // the lock of a run that has ended is taken
  const run = w.call(['--silence', '600'], { STUB: 'wait' });
  assert.ok(await started(w), 'the runner there started');
  const holder = Number(fs.readFileSync(w.lock, 'utf8'));
  assert.ok(holder > 0 && holder !== process.pid && alive(holder), 'the agent of the tier holds the lock, with its process ID as the whole text');
  assert.match(remote.takeMachineLock(w.lock).busy, new RegExp(`^process ${holder} holds the lock`), 'an Android run is busy while the tier runs');
  assert.strictEqual(android.holder(w.lock), `process ${holder}`, 'and the look of --owner-plays sees the run by this lock');
  fs.writeFileSync(w.sign, '2026-12-26 10:00:00\n');   // the end of this run: the sign
  assert.strictEqual((await run).code, 3);
  assert.deepStrictEqual([w.gitFiles(), fs.readdirSync(path.dirname(w.lock))], [[], ['owner-plays']], 'both locks are given back');
  fs.unlinkSync(w.sign);
  assert.strictEqual((await w.call()).code, 0, 'the next call works');
  assert.deepStrictEqual(fs.readdirSync(path.dirname(w.lock)), [], 'and leaves no lock');
});

test('work order 156: the lock of that machine: only the process ID as text; two processes that find the lock of an ended process at the same moment; only its own lock is given back', () => {
  const file = path.join(SCRATCH, 'machine', 'lock');
  const give = remote.takeMachineLock(file);   // it makes the folder
  assert.strictEqual(fs.readFileSync(file, 'utf8'), String(process.pid));
  assert.match(remote.takeMachineLock(file).busy, new RegExp(`^process ${process.pid} holds the lock of that machine`));
  give();
  assert.ok(!fs.existsSync(file));
  const ended = endedPid();
  fs.writeFileSync(file, String(ended));
  const rename = fs.renameSync;
  fs.renameSync = (from, to) => { fs.renameSync = rename; fs.writeFileSync(file, String(process.ppid)); return rename(from, to); };   // the other process (a live one) takes the lock between the look and the rename
  try { assert.match(remote.takeMachineLock(file).busy, new RegExp(`^process ${process.ppid} holds the lock of that machine`)); } finally { fs.renameSync = rename; }
  assert.deepStrictEqual([fs.readFileSync(file, 'utf8'), fs.readdirSync(path.dirname(file))], [String(process.ppid), ['lock']]);
  fs.writeFileSync(file, String(ended));
  const mine = remote.takeMachineLock(file);
  assert.strictEqual(fs.readFileSync(file, 'utf8'), String(process.pid), 'the lock of the ended process was taken');
  fs.writeFileSync(file, String(process.ppid));
  mine();
  assert.ok(fs.existsSync(file), 'a lock that another process holds now is not removed');
});

test('review 151 N2 (a): the runner has ended and a process of it still holds the output: too many connections make NOTHING stand still, also when a process list of the old runner comes late', async () => {
  const w = makeWorld();
  w.standInPs();
  fs.writeFileSync(path.join(w.home, 'slow-ps'), '');
  const run = w.call(['--silence', '600'], { STUB: 'left' });
  assert.ok(await started(w) && await until(() => fs.existsSync(`${w.pidFile}.left`)), 'the runner there started');
  const left = Number(fs.readFileSync(`${w.pidFile}.left`, 'utf8'));
  try {
    const snaps = () => { try { return fs.readFileSync(path.join(w.home, 'snaps'), 'utf8').length; } catch (_) { return 0; } };   // 2 characters for each process list
    const seen = snaps();
    assert.ok(await until(() => snaps() >= seen + 4), 'two more process lists were read: the last one has the process in it and is on its way to the agent');
    fs.writeFileSync(`${w.pidFile}.go`, '');   // the runner ends now. The list that was read a moment ago comes a second later
    assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8'))), 'the runner has ended');
    await sleep(1500);   // the late list is with the agent
    fs.writeFileSync(w.tcp, '2500\n');
    const { code, out } = await run;
    assert.strictEqual(code, 3, out);
    assert.match(lastLine(out), /^REMOTE_RUN INCOMPLETE: the second machine ended the run: 2500 TCP connections on that machine \(44 at the start of the run\), the bound is 2000; the test files that ran: not known\. /);
    const count = () => Number(fs.readFileSync(`${w.pidFile}.count`, 'utf8'));
    const before = count();
    assert.ok(await until(() => count() > before + 3, 10000), 'the process that is left goes on with its work: nothing made it stand still');
    assert.deepStrictEqual([w.gitFiles(), fs.existsSync(w.lock)], [[], false], 'both locks are given back');
  } finally { if (alive(left)) process.kill(left, 'SIGKILL'); }   // the process that this test started, by its ID
}, NO_PS);

test('review 151 N2 (b): `ps` gives no answer at the moment when the connections are too many: the last process list counts, and the test process in a loop is ended, not let go', async () => {
  const w = makeWorld();
  w.standInPs();
  const run = w.call(['--silence', '600'], { STUB: 'loop' });
  assert.ok(await started(w) && await until(() => fs.existsSync(`${w.pidFile}.loop`)), 'the runner there started');
  const loop = Number(fs.readFileSync(`${w.pidFile}.loop`, 'utf8'));
  try {
    await sleep(1500);   // the agent reads its process list beside the run
    fs.writeFileSync(path.join(w.home, 'no-ps'), '');
    await sleep(500);   // a list that was on its way is there
    fs.writeFileSync(w.tcp, '2500\n');
    const { code, out } = await run;
    assert.strictEqual(code, 3, out);
    assert.match(lastLine(out), /the bound is 2000; the test files that ran: test_loop\.py\. Not a pass and not a failure: run again$/);
    assert.ok(await gone(loop, 5000), 'the test process in a loop was ended by its process ID from the last list (it does not end at SIGTERM)');
    assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8')), 5000), 'and the runner');
  } finally { if (alive(loop)) process.kill(loop, 'SIGKILL'); }   // the process that this test started, by its ID
}, NO_PS);

test('issue 140 L1: a `ps` that hangs when the connections are too many is ended, and the test process in a loop with it; a list that hangs during the run is not the last one', async () => {
  const w = makeWorld();
  w.standInPs();
  for (const name of ['slow-ps', 'hang-once']) fs.writeFileSync(path.join(w.home, name), '');
  const run = w.call(['--silence', '600'], { STUB: 'loop' });
  assert.ok(await started(w) && await until(() => fs.existsSync(`${w.pidFile}.loop`)), 'the runner there started');
  const loop = Number(fs.readFileSync(`${w.pidFile}.loop`, 'utf8'));
  try {
    assert.ok(await until(() => fs.existsSync(path.join(w.home, 'snaps')), 30000), 'the first list hung, and another one came after it');
    await until(() => fs.readFileSync(path.join(w.home, 'snaps'), 'utf8').length >= 4, 30000);   // the first of these two is with the agent
    fs.writeFileSync(path.join(w.home, 'hang-ps'), '');
    fs.writeFileSync(w.tcp, '2500\n');
    const { code, out } = await run;
    assert.strictEqual(code, 3, out);
    assert.match(lastLine(out), /the bound is 2000; the test files that ran: test_loop\.py\. /);
    assert.ok(await gone(loop, 5000), 'the process in a loop was ended by its ID from the last list');
  } finally { if (alive(loop)) process.kill(loop, 'SIGKILL'); }   // the process that this test started, by its ID
}, NO_PS);

test('issue 140 L1: a process list that is too old gives no signal: its numbers can belong to other processes', async () => {
  const w = makeWorld();
  w.standInPs();
  assert.strictEqual((await w.call()).code, 0);
  fs.unlinkSync(w.pidFile);
  const run = w.agent({ STUB: 'loop' }, { oldMs: 300 });
  assert.ok(await started(w) && await until(() => fs.existsSync(`${w.pidFile}.loop`)), 'the runner there started');
  const loop = Number(fs.readFileSync(`${w.pidFile}.loop`, 'utf8'));
  try {
    await sleep(1500);
    fs.writeFileSync(path.join(w.home, 'no-ps'), '');
    await sleep(1500);
    fs.writeFileSync(w.tcp, '2500\n');
    assert.match(await run, / ended \{"why":"2500 TCP connections on that machine \(44 at the start of the run\), the bound is 2000; the test files that ran: not known"/);
    assert.ok(alive(loop), 'no signal went to a process of the old list');
    assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8')), 5000), 'the runner got its SIGTERM');
  } finally { if (alive(loop)) process.kill(loop, 'SIGKILL'); }
}, NO_PS);

test('issue 140 L2: a process of the last list that is not of the run any more at the end goes on with its work: it is not left standing still', async () => {
  const w = makeWorld();
  w.standInPs();
  fs.writeFileSync(path.join(w.home, 'slow-ps'), '');
  const run = w.call(['--silence', '600'], { STUB: 'orphan' });
  assert.ok(await started(w) && await until(() => fs.existsSync(`${w.pidFile}.orphan`)), 'the runner there started');
  const orphan = Number(fs.readFileSync(`${w.pidFile}.orphan`, 'utf8'));
  try {
    const snaps = () => { try { return fs.readFileSync(path.join(w.home, 'snaps'), 'utf8').length; } catch (_) { return 0; } };
    const seen = snaps();
    assert.ok(await until(() => snaps() > seen + 2), 'a list with the process in it is on its way');
    fs.writeFileSync(`${w.pidFile}.go`, '');   // its parent ends: it is no child of the run any more, but the list that comes in a second says so still
    await sleep(1500);
    fs.writeFileSync(w.tcp, '2500\n');
    assert.strictEqual((await run).code, 3);
    const count = () => Number(fs.readFileSync(`${w.pidFile}.count`, 'utf8'));
    const before = count();
    assert.ok(await until(() => count() > before + 3, 10000), 'it goes on with its work');
  } finally { if (alive(orphan)) process.kill(orphan, 'SIGKILL'); }
}, NO_PS);

test('issue 140 L2: the sign comes while a call waits for the lock of that machine: the call ends with it, and does not wait on', async () => {
  const w = makeWorld();
  fs.mkdirSync(path.dirname(w.lock), { recursive: true });
  fs.writeFileSync(w.lock, String(process.pid));
  const run = w.call(['--wait', '0.7', '--silence', '600']);
  assert.ok(await until(() => fs.existsSync(path.join(w.watch, 'jobs', 'remote-t1.log')) && /REMOTE_RUN waits: process/.test(fs.readFileSync(path.join(w.watch, 'jobs', 'remote-t1.log'), 'utf8'))), 'the call waits');
  fs.writeFileSync(w.sign, '2026-12-26 10:00:00\n');
  const { code, out } = await run;
  assert.strictEqual(code, 3, out);
  assert.match(lastLine(out), /the second machine refused: the owner plays through this machine since 2026-12-26 10:00:00\. /);
  assert.deepStrictEqual([w.gitFiles(), fs.readFileSync(w.lock, 'utf8')], [[], String(process.pid)], 'its lock of the clone is given back, the other lock stays');
});

test('issue 140 L2: an error in the look at the sign and at the connections ends the run, and the other side gets the reason', async () => {
  const w = makeWorld();
  assert.strictEqual((await w.call()).code, 0);
  fs.unlinkSync(w.pidFile);
  const run = w.agent({ STUB: 'wait' }, {}, text => text.replace('function connections() {', "function connections() {\n  if (fs.existsSync(path.join(os.homedir(), 'broken'))) throw new Error('made up');"));
  assert.ok(await started(w), 'the runner there started');
  fs.writeFileSync(path.join(w.home, 'broken'), '');
  assert.match(await run, / ended \{"why":"the watch there failed \(made up\)"/);
  assert.ok(await gone(Number(fs.readFileSync(w.pidFile, 'utf8'))), 'the runner has ended');
  assert.deepStrictEqual([w.gitFiles(), fs.existsSync(w.lock)], [[], false], 'both locks are given back');
});

test('issue 140 L4: a lock file without a number is a process that starts now for one minute, not for ever; both locks', () => {
  const file = path.join(SCRATCH, 'no-number', 'lock');
  for (const take of [remote.takeMachineLock, name => remote.takeLock(name, { commit: 'x', started: 'now' })]) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, '');
    assert.match(take(file).busy, /^a process that starts now holds the lock/);
    fs.utimesSync(file, new Date(), new Date(Date.now() - 61000));
    take(file)();   // the function that gives it back
    assert.deepStrictEqual(fs.readdirSync(path.dirname(file)), []);
  }
});

test('issue 140 L4: the number in a lock file belongs to another process now (it started after the file was written): the lock is taken over', () => {
  const file = path.join(SCRATCH, 'number', 'lock');
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const other = spawn(NODE, ['-e', 'setTimeout(() => {}, 60000)'], { stdio: 'ignore' });
  try {
    fs.writeFileSync(file, String(other.pid));
    assert.match(remote.takeMachineLock(file).busy, new RegExp(`^process ${other.pid} holds the lock`), 'the file is as old as the process');
    fs.utimesSync(file, new Date(), new Date(Date.now() - 3600000));
    remote.takeMachineLock(file)();
    assert.deepStrictEqual(fs.readdirSync(path.dirname(file)), []);
  } finally { other.kill(); }
}, NO_PS);

/** `text` without its comments, by the syntax: it reads the strings, the templates with code in them and the regular expressions. */
function bySyntax(text) {
  let [out, i] = ['', 0];
  const code = closing => {
    for (let depth = 0; i < text.length;) {
      const c = text[i];
      if (c === closing && !depth) return;
      depth += c === '{' ? 1 : c === '}' ? -1 : 0;
      if (text.startsWith('//', i)) { while (i < text.length && text[i] !== '\n') i++; continue; }
      if (text.startsWith('/*', i)) { i = text.indexOf('*/', i) + 2; continue; }
      const whole = c === "'" || c === '"' ? /(['"])(?:\\.|(?!\1)[^\\\n])*\1/y : c === '/' && /(^|[(,=:[!&|?{};+\-*%~^<>]|\breturn)\s*$/.test(out) ? /\/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n[])+\/[a-z]*/y : null;
      if (whole) { whole.lastIndex = i; const [all] = whole.exec(text); out += all; i += all.length; continue; }
      out += c;
      i++;
      if (c !== '`') continue;
      while (text[i] !== '`') {
        if (text[i] === '\\') { out += text.slice(i, i + 2); i += 2; } else if (text.startsWith('${', i)) { out += '${'; i += 2; code('}'); } else out += text[i++];
      }
      out += '`';
      i++;
    }
  };
  code('');
  return out;
}

test('issue 140 L9: the patterns that take the comments out of the programs for the second machine leave the same text as a way that reads the syntax', () => {
  const same = text => text.replace(/\s+/g, '');
  const between = file => { const source = fs.readFileSync(path.join(__dirname, file), 'utf8'); return source.slice(source.indexOf('// <agent>'), source.indexOf('// </agent>')); };
  for (const file of ['remote-run.js', 'remote-android.js']) {
    const [bare, right] = [remote.bare(between(file)), bySyntax(between(file))];
    assert.ok(right.length > 5000 && !/\/\*\*| \/\/ [a-zA-Z]/.test(right), file);
    assert.strictEqual(same(bare), same(right), file);
  }
  const trap = "const a = 'x   // no comment';\nconst b = 1;   // a comment\n";   // what the patterns cannot read: the reason for this test
  assert.notStrictEqual(same(remote.bare(trap)), same(bySyntax(trap)));
  assert.strictEqual(bySyntax(trap), "const a = 'x   // no comment';\nconst b = 1;   \n");
});

test('work order 156: the program for the second machine goes there without its comments and is still a program; a text that is too long for one command of ssh is refused', () => {
  const asked = { nonce: 'f'.repeat(16), commit: 'a'.repeat(40), tier: 'changed', only: 'x'.repeat(80), args: ['--changed', 'b'.repeat(40), '--only', 'x'.repeat(80), '--jobs', '10'], waitMin: 30, silenceSec: 60, lookMs: 10, oldMs: 10000, most: remote.MOST };
  const text = remote.agentText(asked);
  assert.doesNotMatch(text, /^\s*\/\/|^\s*\/\*\*| {3}\/\/ /m, 'no comment line, no comment block, no words behind three spaces');
  assert.doesNotThrow(() => new (require('vm').Script)(text));
  for (const word of ['takeMachineLock()', 'ownerPlays()', "'SIGSTOP'", "'SIGKILL'", "'SIGCONT'", 'function processTable(', 'if (!runs() || Date.now() - listed > a.oldMs) known = [];', 'rows ? below(child.pid, rows) : known']) assert.ok(text.includes(word), word);
  assert.ok(remote.nodeThere({ repo: 'code/clone', path: ['/opt/x/bin'] }, text).length <= 8000);
  assert.throws(() => remote.nodeThere({ repo: 'code/clone', path: [] }, crypto.randomBytes(8000).toString('hex')), remote.Refused);
  assert.throws(() => remote.nodeThere({ repo: 'code/clone', path: [] }, crypto.randomBytes(8000).toString('hex')), /too long for one command of ssh \(\d+ characters, 8000 at most\)/);
});
// ---- without a connection ------------------------------------------------------------------------------------------------------------
const NONCE = 'abcd';
const good = () => ({ schema: 2, commit: 'a'.repeat(40), clean: true, platform: 'darwin', layout: 'main folder', tier: 'full', filter: null, exit: 0, verdict: 'v', wallMs: 1, planned: ['a.py'], notRun: [], platformSkips: { files: 0, tests: 0, steps: 0 },
  files: [{ file: 'a.py', base: 'a.py', status: 'PASS', exit: 0, kind: 'unittest', tests: [], missing: [] }], complete: true });
const pack = (report, over = {}) => { const raw = Buffer.from(JSON.stringify(report)); return { exit: report.exit, bytes: raw.length, sha256: crypto.createHash('sha256').update(raw).digest('hex'), gz: zlib.gzipSync(raw).toString('base64'), ...over }; };
const ASKED = { commit: 'a'.repeat(40), tier: 'full', only: '', nonce: NONCE };

test('a report counts only when it belongs to this call and is whole', () => {
  assert.strictEqual(remote.openReport(pack(good()), ASKED).exit, 0);
  const file = good().files[0];
  for (const [over, message] of [
    [{ commit: 'b'.repeat(40) }, /commit b/], [{ clean: false }, /not clean/], [{ complete: false }, /end mark/], [{ schema: 1 }, /schema/], [{ schema: 3 }, /schema/], [{ tier: 'fast' }, /tier fast/], [{ filter: 'x' }, /filter x/],
    [{ planned: ['a.py', 'b.py'] }, /1 planned file\(s\) without exactly one result, first b\.py/], [{ files: [file, file] }, /without exactly one result/],
    [{ files: [{ ...file, exit: 1 }] }, /exit 0, but 1 file\(s\) failed/], [{ exit: 1 }, /exit 1, but 0 file\(s\) failed/],
  ]) assert.throws(() => remote.openReport(pack({ ...good(), ...over }), ASKED), message);
  for (const over of [{ bytes: 1 }, { sha256: '0'.repeat(64) }, { gz: 'AAAA' }, { gz: undefined }]) assert.throws(() => remote.openReport(pack(good(), over), ASKED), /damaged/);
  assert.throws(() => remote.openReport(pack(good(), { exit: 1 }), ASKED), /exit 0 in the report, 1 of the program/);
});

test('only a whole line with the number of this call is read as a line of the agent', () => {
  assert.deepStrictEqual(remote.agentLine(`${remote.MARK} ${NONCE} start {}`, NONCE), { kind: 'start', data: {} });
  for (const line of [`${remote.MARK} other start {}`, ` ${remote.MARK} ${NONCE} start {}`, `${remote.MARK} ${NONCE} result {"exit":0`, `${remote.MARK} ${NONCE} `, 'RUN_TESTS PASS (full)']) assert.strictEqual(remote.agentLine(line, NONCE), null, line);
});

const MINE = { jobs: ['a.py'], whole: [], steps: 0, entries: [], exact: true };
const DATA = { found: true, stale: [], thin: [], witness: null };
const found = (report, mine = MINE, data = DATA) => remote.gaps(report, mine, data);

test('the verdict: no report, another exit code, an empty run or a gap is never a pass', () => {
  assert.deepStrictEqual(remote.judge(good(), found(good()), ''), { code: 0, line: 'REMOTE_RUN PASS (full; 0 platform skips: 0 files, 0 tests, 0 steps) of aaaaaaaaaaaa on darwin: 1 jobs, 0 tests, 0 s. An early check, NOT the merge check' });
  const stale = { ...DATA, stale: [{ file: 'a', name: '', recording: 'r' }] };
  for (const [report, data, code] of [[null, DATA, 3], [{ ...good(), exit: 3 }, DATA, 3], [{ ...good(), exit: 2 }, DATA, 3], [{ ...good(), planned: [], files: [] }, DATA, 3], [good(), stale, 3], [{ ...good(), exit: 1 }, DATA, 1]]) {
    const verdict = remote.judge(report, report ? found(report, report.planned.length ? MINE : { ...MINE, jobs: [] }, data) : null, 'the reason');
    assert.strictEqual(verdict.code, code);
    assert.doesNotMatch(verdict.line, /REMOTE_RUN PASS/);
  }
  const failedToo = remote.judge({ ...good(), exit: 1 }, found({ ...good(), exit: 1 }, MINE, stale), '');
  assert.match(failedToo.line, /^REMOTE_RUN FAIL .*; v; and not complete: 1 recording\(s\) of this machine were not found there/, 'a failed run names its gaps too');
});

test('review 135 M2 and M3: every gap of a report that passed there, one sentence each (the cases of the review in memory)', () => {
  assert.deepStrictEqual(found(good()), { reasons: [], skips: { files: 0, tests: 0, steps: 0 }, excused: 0 });
  const file = (rows, over = {}) => ({ ...good().files[0], tests: rows, ...over });
  // the case of the review (M2): exit 0, one file, 4 tests, 3 of them skipped with "the recordings are not on this machine (set TOS_SHOTS)": it was `REMOTE_RUN PASS ... 3 did not run`
  const reason = 'the recordings are not on this machine (set TOS_SHOTS)';
  const skipped = { ...good(), files: [file([['one', 'ok', '', []], ['two', 'skip', reason, []], ['three', 'skip', reason, []], ['four', 'skip', reason, []]], { kind: 'lines' })] };
  const m2 = found(skipped);
  assert.strictEqual(m2.reasons.length, 1);
  assert.match(m2.reasons[0], /^3 test\(s\) did not run there, without a name in docs\/shared-harness\/platform-skips\.json and without the same skip in a report of the PC for this commit: a\.py :: two \(the recordings are not on this machine \(set TOS_SHOTS\)\), a\.py :: three/);
  assert.strictEqual(remote.judge(skipped, m2, '').code, 3);
  assert.strictEqual(found(skipped, MINE, { ...DATA, witness: new Set(['a.py :: two', 'a.py :: three']) }).reasons.length, 1, 'two of three have a witness: one is left');
  assert.deepStrictEqual([found(skipped, MINE, { ...DATA, witness: new Set(['a.py :: two', 'a.py :: three', 'a.py :: four']) })].map(f => [f.reasons, f.excused]), [[[], 3]]);
  const notRun = { ...good(), files: [file([['one', 'not-run', 'the run ended before this test', []]])] };
  assert.match(found(notRun).reasons.join(), /1 test\(s\) did not run there/);
  for (const [report, mine, data, message] of [
    [{ ...good(), layout: 'worktree' }, MINE, DATA, /^the run there was in a worktree: not comparable with the merge check/],
    [good(), MINE, { ...DATA, thin: [['screenshots/a', 3, 4], ['datasets/cells', 10, 12]] }, /^2 folder\(s\) hold fewer recordings there than here .*: phone\/screenshots\/a \(3 there, 4 here\), phone\/datasets\/cells \(10 there, 12 here\)$/],
    [good(), MINE, { ...DATA, found: false }, /^the recordings of this machine were not found/],
    [good(), { ...MINE, jobs: ['a.py', 'b.py#1/2', 'b.py#2/2'] }, DATA, /^2 of 3 job\(s\) that the commit holds were not planned there: b\.py#1\/2, b\.py#2\/2$/],
    [{ ...good(), planned: ['a.py', 'z.py'], files: [good().files[0], { ...good().files[0], file: 'z.py', base: 'z.py' }] }, MINE, DATA, /^1 job\(s\) ran there that the commit does not hold: z\.py$/],
    [good(), { problem: 'git ls-tree gave no answer' }, DATA, /^this machine cannot count the jobs of the commit \(git ls-tree gave no answer\)$/],
    [{ ...good(), notRun: [{ file: 'm.js', why: 'main folder', reason: 'needs the main folder' }] }, MINE, DATA, /^1 file\(s\) were left out there for another reason: m\.js \(needs the main folder\)$/],
    [{ ...good(), notRun: [{ file: 'h.js', why: 'platform', reason: 'r' }], platformSkips: { files: 1, tests: 0, steps: 0 } }, MINE, DATA, /^1 file\(s\) or test\(s\) were left out there without their name in docs\/shared-harness\/platform-skips\.json of the commit: h\.js \(whole file\)$/],
    [good(), { ...MINE, whole: ['h.js'], entries: [{ file: 'h.js', test: '(whole file)', runsOn: ['win32'], reason: 'r' }] }, DATA, /^1 file\(s\) that the list leaves out on darwin are not in the list of the run there: h\.js$/],
    [{ ...good(), platformSkips: { files: 0, tests: 0, steps: 1 } }, MINE, DATA, /^the platform skips of the report \(0 files, 0 tests, 1 steps\) are not the ones counted here \(0, 0, 0\)$/],
    [{ ...good(), platformSkips: undefined }, MINE, DATA, /^the platform skips of the report \(undefined files/],
  ]) {
    const gap = found(report, mine, data);
    assert.strictEqual(gap.reasons.length, 1, `${message}: ${gap.reasons.join(' | ')}`);
    assert.match(gap.reasons[0], message);
    assert.strictEqual(remote.judge(report, gap, '').code, 3);
  }
  const pc = found({ ...good(), platform: 'win32', files: [file([['one', 'platform-skip', 'r', []]])], platformSkips: { files: 0, tests: 1, steps: 0 } }, { ...MINE, entries: [{ file: 'a.py', test: 'one', runsOn: ['darwin'], reason: 'r' }] });
  assert.match(pc.reasons.join(), /left out there without their name/, 'review 135 H1: a report of Windows with a platform skip is never accepted, whatever the list says');
});

test('review 135 M3: the jobs of a tier are counted from git of this machine: the name rule, the tiers file and the list of the commit', () => {
  const tree = ['test_a.py', 'x/test-b.js', 'x/test_slow.py', 'x/test_gone.py.bak', 'x/build/test_out.py', 'x/test_skip.py', 'x/test_sharded.py', 'x/helper.py', 'verify.js', 'hooks/test-hooks.js'];
  const tiers = { slow: ['x/test_slow.py'], skip: ['x/test_skip.py'], shards: { 'x/test_sharded.py': 2 }, verifyShards: 2, smoke: ['test_a.py'] };
  const list = { skips: [{ file: 'hooks/test-hooks.js', test: '(whole file)', runsOn: ['win32'], reason: 'r' }, { file: '.codex/hooks/validate-harness.js', test: '(whole file)', runsOn: ['win32'], reason: 'r' }] };
  const text = args => {
    if (args[0] === 'ls-tree') return `${tree.join('\0')}\0`;
    if (args[0] === 'show' && args[1].endsWith('test-tiers.json')) return JSON.stringify(tiers);
    if (args[0] === 'show') return JSON.stringify(list);
    if (args[0] === 'diff') return 'x/test-b.js\0x/helper.py\0x/test_skip.py\0';
    throw new Error(`git ${args[0]} gave no answer`);
  };
  const at = (tier, platform, only = '') => remote.plannedHere(text, 'c'.repeat(40), { tier, only, platform, base: 'b'.repeat(40) });
  const full = at('full', 'darwin');
  assert.deepStrictEqual(full.jobs, ['test_a.py', 'x/test-b.js', 'x/test_slow.py', 'x/test_sharded.py#1/2', 'x/test_sharded.py#2/2', 'verify.js#1/2', 'verify.js#2/2']);
  assert.deepStrictEqual([full.whole, full.steps, full.exact], [['hooks/test-hooks.js'], 1, true]);
  const pc = at('full', 'win32');
  assert.deepStrictEqual([pc.jobs.includes('hooks/test-hooks.js'), pc.whole, pc.steps], [true, [], 0], 'on the PC the list leaves nothing out');
  assert.deepStrictEqual(at('fast', 'darwin').jobs, ['test_a.py', 'x/test-b.js', 'x/test_sharded.py#1/2', 'x/test_sharded.py#2/2', 'verify.js']);
  assert.deepStrictEqual(at('full', 'darwin', 'sharded.py#2').jobs, ['x/test_sharded.py#2/2']);
  const changed = at('changed', 'darwin');
  assert.deepStrictEqual([changed.jobs, changed.exact], [['test_a.py', 'x/test-b.js'], false], 'the smoke set and the changed test files; the rest is chosen there');
  assert.throws(() => remote.plannedHere(() => { throw new Error('git show gave no answer'); }, 'c'.repeat(40), { tier: 'full', only: '', platform: 'darwin' }), /gave no answer/);
});

test('review 135 M2: only a whole report of the PC for the same commit, tier and filter is a witness of a skip; with two of them a skip must be in both', () => {
  const dir = path.join(SCRATCH, 'witness');
  fs.mkdirSync(dir);
  const there = { ...good(), files: [{ ...good().files[0], tests: [['one', 'skip', 'r', []], ['two', 'skip', 'r', []], ['three', 'ok', '', []]] }] };
  assert.strictEqual(remote.witnessSkips(dir, there), null, 'an empty folder');
  assert.strictEqual(remote.witnessSkips(path.join(dir, 'none'), there), null);
  fs.writeFileSync(path.join(dir, 'there.json'), JSON.stringify(there));   // the report of the second machine itself is no witness
  fs.writeFileSync(path.join(dir, 'broken.json'), '{');
  assert.strictEqual(remote.witnessSkips(dir, there), null);
  fs.writeFileSync(path.join(dir, 'pc1.json'), JSON.stringify({ ...there, platform: 'win32' }));
  assert.deepStrictEqual([...remote.witnessSkips(dir, there)].sort(), ['a.py :: one', 'a.py :: two']);
  fs.writeFileSync(path.join(dir, 'pc2.json'), JSON.stringify({ ...there, platform: 'win32', files: [{ ...there.files[0], tests: [['one', 'skip', 'r', []], ['two', 'ok', '', []]] }] }));
  assert.deepStrictEqual([...remote.witnessSkips(dir, there)], ['a.py :: one']);
  assert.strictEqual(remote.witnessSkips(path.join(dir, 'pc1.json'), there), null, 'a file of --out is not a folder of reports');
  for (const name of ['pc1.json', 'pc2.json']) fs.unlinkSync(path.join(dir, name));
  const pc = { ...there, platform: 'win32' };
  for (const [name, over] of [['another commit', { commit: 'f'.repeat(40) }], ['a tree that was not clean', { clean: false }], ['a worktree', { layout: 'worktree' }], ['another tier', { tier: 'fast' }], ['another filter', { filter: 'a' }],
    ['no end mark', { complete: false }], ['an old schema', { schema: 1 }], ['a report that remote-run.js saved (a second machine with Windows)', { remote: true }]]) {
    fs.writeFileSync(path.join(dir, 'pc.json'), JSON.stringify({ ...pc, ...over }));
    assert.strictEqual(remote.witnessSkips(dir, there), null, `${name} is no witness`);
  }
});

test('two processes find the lock of an ended process at the same moment: the slower one gives the new lock back and is busy', () => {
  const file = path.join(SCRATCH, 'race.lock');
  const ended = Number(spawnSync(NODE, ['-e', 'console.log(process.pid)'], { encoding: 'utf8' }).stdout);
  const faster = JSON.stringify({ pid: process.ppid, commit: 'd'.repeat(40), started: 'now' });   // a live process: the one that started this test
  fs.writeFileSync(file, JSON.stringify({ pid: ended, commit: 'c', started: 'yesterday' }));
  const rename = fs.renameSync;
  fs.renameSync = (from, to) => { fs.renameSync = rename; fs.writeFileSync(file, faster); return rename(from, to); };   // the other process takes the lock between the look and the rename
  try { assert.match(remote.takeLock(file, { commit: 'x', started: 'now' }).busy, new RegExp(`process ${process.ppid} holds the lock`)); } finally { fs.renameSync = rename; }
  assert.strictEqual(fs.readFileSync(file, 'utf8'), faster);
  assert.deepStrictEqual(fs.readdirSync(SCRATCH).filter(name => name.startsWith('race.lock')), ['race.lock']);
  fs.writeFileSync(file, JSON.stringify({ pid: ended, commit: 'c', started: 'yesterday' }));
  const give = remote.takeLock(file, { commit: 'x', started: 'now' });
  assert.strictEqual(JSON.parse(fs.readFileSync(file, 'utf8')).pid, process.pid);
  give();
  assert.ok(!fs.existsSync(file));
});

test('a folder with fewer recordings there than here is named; one with the same number, or more there, is not', () => {
  const report = { files: [{ folders: { 'screenshots/a': 3, 'screenshots/b': 5 } }, { folders: { 'screenshots/a': 3, 'screenshots/c': 1 } }, {}] };
  assert.deepStrictEqual(remote.thinFolders(report, folder => ({ 'screenshots/a': 4, 'screenshots/b': 5, 'screenshots/c': 0 }[folder])), [['screenshots/a', 3, 4]]);
});

test('the list of recording types is the same in remote-run.js and py_report.py', () => {
  const [here, there] = ['remote-run.js', 'py_report.py'].map(name => fs.readFileSync(path.join(__dirname, name), 'utf8'));
  const names = [...new Set(/^RECORDINGS = \((.*)\)$/m.exec(there)[1].match(/\w+/g))].sort();
  const rule = new RegExp(/^const RECORDINGS = \/(.*)\/i;/m.exec(here)[1], 'i');
  for (const name of names) assert.ok(rule.test(`x.${name}`), name);
  assert.strictEqual(/^const RECORDINGS = \/(.*)\/i;/m.exec(here)[1].replace('jpe?g', 'jpeg|jpg').match(/\w+/g).length, names.length);
});

test('a run that somebody started by hand is seen by its command line; a shell that only names it is not', () => {
  const p = command => [{ pid: 7, ppid: 1, start: 'Fri', command }];
  for (const command of ['node docs/shared-harness/run-tests.js --full', '/opt/x/bin/node run-tests.js', 'C:\\n\\node.exe C:\\r\\run-tests.js --fast', 'node docs/shared-harness/py-report-ab.js --jobs 10 --out x']) assert.match(remote.runByHand(p(command)), /process 7, since Fri/, command);
  for (const command of ['zsh -c grep run-tests', 'node docs/shared-harness/test-run-tests.js', 'vim run-tests.js', 'node run-tests.json', 'node docs/shared-harness/test-py-report-ab.js']) assert.strictEqual(remote.runByHand(p(command)), '', command);
});

test('the settings: an address, a name or a folder only from the local file, and nothing in them can become a command there', () => {
  const file = path.join(SCRATCH, 's.json');
  const read = data => { fs.writeFileSync(file, typeof data === 'string' ? data : JSON.stringify(data)); return remote.readSettings(file); };
  const ok = { host: 'second', repo: 'code/clone/', path: ['/opt/x/bin'] };
  assert.deepStrictEqual(read(ok), { host: 'second', repo: 'code/clone', path: ['/opt/x/bin'], ssh: ['ssh'] });
  for (const bad of ['{', 'null', {}, { ...ok, host: '-oProxyCommand=x' }, { ...ok, host: 'a b' }, { ...ok, repo: '$(x)' }, { ...ok, repo: '-x' }, { ...ok, repo: "a'b" }, { ...ok, repo: 'a b' }, { ...ok, repo: 'a/../../b' }, { ...ok, path: '/x' }, { ...ok, path: ['/x;y'] }, { ...ok, ssh: [] }, { ...ok, ssh: ['a"b'] }]) {
    assert.throws(() => read(bad), remote.Refused, JSON.stringify(bad));
  }
  assert.throws(() => remote.readSettings(path.join(SCRATCH, 'none.json')), /no settings of the second machine/);
  assert.match(remote.settingsFile('', {}).replace(/\\/g, '/'), /\/\.git\/info\/remote-run\.json$/, 'inside the git folder: it cannot be tracked');
});

test('the command line and the name: wrong use is refused before anything is sent', async () => {
  assert.deepStrictEqual(remote.parse(['abc', '--changed', 'main', '--jobs', '4', '--limit', '2.5']), { ...remote.parse([]), commit: 'abc', tier: 'changed', ref: 'main', jobs: '4', limitMin: 2.5 });
  for (const bad of [['--only'], ['--jobs', 'x'], ['--nonsense'], ['a', 'b'], ['--out', '--full'], ['-x']]) assert.throws(() => remote.parse(bad), remote.Refused, bad.join(' '));
  delete process.env.REMOTE_TEST_OPTIONS;
  try { for (const flag of ['--beat', '--silence', '--look', '--most']) assert.throws(() => remote.parse([flag, '5']), /is an option for the tests of this program only/, `${flag}: issue #133`); } finally { process.env.REMOTE_TEST_OPTIONS = '1'; }
  assert.strictEqual(remote.nameOf({ commit: 'wo/135', name: '' }), '135');
  assert.strictEqual(remote.nameOf({ commit: 'refs/heads/wo/135b', name: '' }), '135b');
  assert.strictEqual(remote.nameOf({ commit: 'a'.repeat(40), name: '' }), 'run');
  for (const name of ['../x', 'a b', '-x', 'a..b', 'x.lock']) assert.throws(() => remote.nameOf({ commit: '', name }), remote.Refused, name);
  const w = makeWorld();
  const unknown = await w.call(['no-such-commit']);
  assert.deepStrictEqual([unknown.code, /REFUSED no-such-commit is not a commit/.test(unknown.out)], [2, true], unknown.out);
});

(async () => {
  let [failed, skipped] = [0, 0];
  for (const [name, fn, skip] of tests) {
    if (skip) { skipped++; console.log(`SKIP ${name} :: ${skip}`); continue; }
    const began = Date.now();
    try { await fn(); console.log(`ok   ${name}${process.env.TEST_TIMES ? ` (${Date.now() - began} ms)` : ''}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length - skipped} tests passed${skipped ? `, ${skipped} skipped` : ''}`);
  process.exit(failed ? 1 : 0);
})();
