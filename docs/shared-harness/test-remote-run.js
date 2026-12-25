/*
Status: COMPLETE
Purpose: Tests of remote-run.js (work order 135, issue #86): the whole way of a commit to a second machine and back, with a stand-in for ssh that runs the command on this machine in a folder
         that plays the home folder there. The main point: whatever goes wrong with the connection or the report, the call is INCOMPLETE (exit 3), never a pass, and nothing goes on there.
         No network, no phone. The test runner that "runs there" is a stub that writes a real report (per-test.js).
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
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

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
const child = spawn(${JSON.stringify(BASH)}, ['-c', command.join(' ')], { cwd: process.env.SSH_HOME, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, REMOTE_RUN_TEST_NO_PS: '1' } });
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
const files = [{ file: 'a.py', base: 'a.py', code: exit === 1 ? 1 : 0, ms: 5, kind: 'unittest', tests: [['A.one', exit === 1 ? 'fail' : 'ok', '', missing], ['A.two', 'skip', 'no data', []]], missing: [] }];
const report = () => perTest.buildReport({ before, after: perTest.gitState(root), layout: 'main folder', tier: argv[0].slice(2), filter: argv.includes('--only') ? argv[argv.indexOf('--only') + 1] : '', started: new Date().toISOString(), wallMs: 1000, jobs: 1,
  verdict: { code: exit, line: ['RUN_TESTS PASS (full)', 'RUN_TESTS FAIL (full)', '', 'RUN_TESTS INCOMPLETE: 1 files slow'][exit] }, planned: ['a.py'], notRun: [], results: files, statusOf: () => 'PASS' });
if (mode === 'holder') {   // a process that outlives this one and keeps its output open
  const holder = require('child_process').spawn(process.execPath, ['-e', 'setTimeout(() => {}, 120000)'], { stdio: ['ignore', 'inherit', 'ignore'], detached: true });
  fs.writeFileSync(process.env.STUB_PID + '.holder', String(holder.pid));
}
if (mode === 'wait' || mode === 'holder') { console.log('IN THE MIDDLE'); setTimeout(() => {}, 120000); }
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
/** This machine (`here`: a repository with remote-run.js and one commit) and the second one (`home` with an empty clone), each scenario with its own pair. */
function makeWorld() {
  const dir = path.join(SCRATCH, `w${worlds++}`);
  const here = path.join(dir, 'here');
  const home = path.join(dir, 'home');
  const clone = path.join(home, 'code', 'clone');
  const shared = path.join(here, 'docs', 'shared-harness');
  fs.mkdirSync(shared, { recursive: true });
  fs.mkdirSync(clone, { recursive: true });
  for (const name of ['remote-run.js', 'per-test.js', 'platform.js', 'platform-skips.json', 'watch-job.js']) fs.copyFileSync(path.join(__dirname, name), path.join(shared, name));
  fs.writeFileSync(path.join(shared, 'run-tests.js'), STUB);
  git(here, 'init', '-q', '-b', 'master');
  git(here, 'add', '-A');
  git(here, 'commit', '-q', '-m', 'base');
  git(here, 'checkout', '-q', '-b', 'wo/t1');
  fs.writeFileSync(path.join(here, 'work.txt'), '1');
  git(here, 'add', '-A');
  git(here, 'commit', '-q', '-m', 'work');
  git(clone, 'init', '-q', '-b', 'master');
  const settings = path.join(dir, 'settings.json');
  fs.writeFileSync(settings, JSON.stringify({ host: 'second', repo: 'code/clone', ssh: [NODE, FAKE_SSH] }));
  const pidFile = path.join(dir, 'pid');
  const watch = path.join(dir, 'watch');
  const world = { dir, here, clone, settings, pidFile, watch, commit: git(here, 'rev-parse', 'HEAD') };
  /** One call of remote-run.js: {code, out}. */
  world.call = (args = [], env = {}) => new Promise(resolve => {
    const child = spawn(NODE, [path.join(shared, 'remote-run.js'), ...args, '--config', settings, '--beat', '0.3', '--wait', '0'],
      { cwd: here, env: { ...process.env, WATCHDOG_DIR: watch, SSH_HOME: home, STUB_PID: pidFile, SSH_MODE: '', STUB: '', ...env } });
    let out = '';
    child.stdout.on('data', chunk => { out += chunk; });
    child.stderr.on('data', chunk => { out += chunk; });
    child.on('close', code => resolve({ code, out }));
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
  const { code, out } = await w.call(['--only', 'a', '--jobs', '3']);
  assert.strictEqual(code, 0, out);
  assert.match(lastLine(out), new RegExp(`^REMOTE_RUN PASS full tier \\(only a\\) of ${w.commit.slice(0, 12)} on ${process.platform}: 1 files, 2 tests, 1 did not run, 1 s\\. An early check, NOT the merge check$`));
  assert.match(out, /^STUB ARGS --full --only a --jobs 3 --json /m);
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

test('a pass there without a recording that THIS machine has is INCOMPLETE; a file that neither machine has does not matter', async () => {
  const w = makeWorld();
  const without = await w.call([], { STUB: 'missing' });
  assert.strictEqual(without.code, 0, without.out);
  fs.mkdirSync(path.join(w.here, 'phone', 'screenshots', 'run1'), { recursive: true });
  fs.writeFileSync(path.join(w.here, 'phone', 'screenshots', 'run1', 'a.raw'), 'x');
  const { code, out } = await w.call([], { STUB: 'missing' });
  assert.strictEqual(code, 3, out);
  assert.match(out, /^NOT FOUND THERE phone\/screenshots\/run1\/a\.raw: 1 look\(s\), first a\.py :: A\.one$/m);
  assert.match(lastLine(out), /1 recording\(s\) of this machine were not found there: send them \(remote-data\.js\), then run again$/);
});

// ---- without a connection ------------------------------------------------------------------------------------------------------------
const NONCE = 'abcd';
const good = () => ({ schema: 1, commit: 'a'.repeat(40), clean: true, platform: 'darwin', tier: 'full', filter: null, exit: 0, verdict: 'v', wallMs: 1, planned: ['a.py'], notRun: [], files: [{ file: 'a.py', base: 'a.py', status: 'PASS', exit: 0, kind: 'unittest', tests: [], missing: [] }], complete: true });
const pack = (report, over = {}) => { const raw = Buffer.from(JSON.stringify(report)); return { exit: report.exit, bytes: raw.length, sha256: crypto.createHash('sha256').update(raw).digest('hex'), gz: zlib.gzipSync(raw).toString('base64'), ...over }; };
const ASKED = { commit: 'a'.repeat(40), tier: 'full', only: '', nonce: NONCE };

test('a report counts only when it belongs to this call and is whole', () => {
  assert.strictEqual(remote.openReport(pack(good()), ASKED).exit, 0);
  const file = good().files[0];
  for (const [over, message] of [
    [{ commit: 'b'.repeat(40) }, /commit b/], [{ clean: false }, /not clean/], [{ complete: false }, /end mark/], [{ schema: 2 }, /schema/], [{ tier: 'fast' }, /tier fast/], [{ filter: 'x' }, /filter x/],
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

test('the verdict: no report, another exit code or an empty run is never a pass', () => {
  assert.deepStrictEqual(remote.judge(good(), [], '').code, 0);
  for (const [report, stale, code] of [[null, [], 3], [{ ...good(), exit: 3 }, [], 3], [{ ...good(), exit: 2 }, [], 3], [{ ...good(), planned: [], files: [] }, [], 3], [good(), [{ file: 'a', name: '', recording: 'r' }], 3], [{ ...good(), exit: 1 }, [], 1]]) {
    const verdict = remote.judge(report, stale, 'the reason');
    assert.strictEqual(verdict.code, code);
    assert.doesNotMatch(verdict.line, /PASS f/);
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
  for (const command of ['node docs/shared-harness/run-tests.js --full', '/opt/x/bin/node run-tests.js', 'C:\\n\\node.exe C:\\r\\run-tests.js --fast']) assert.match(remote.runByHand(p(command)), /process 7, since Fri/, command);
  for (const command of ['zsh -c grep run-tests', 'node docs/shared-harness/test-run-tests.js', 'vim run-tests.js', 'node run-tests.json']) assert.strictEqual(remote.runByHand(p(command)), '', command);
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
  assert.strictEqual(remote.nameOf({ commit: 'wo/135', name: '' }), '135');
  assert.strictEqual(remote.nameOf({ commit: 'refs/heads/wo/135b', name: '' }), '135b');
  assert.strictEqual(remote.nameOf({ commit: 'a'.repeat(40), name: '' }), 'run');
  for (const name of ['../x', 'a b', '-x', 'a..b', 'x.lock']) assert.throws(() => remote.nameOf({ commit: '', name }), remote.Refused, name);
  const w = makeWorld();
  const unknown = await w.call(['no-such-commit']);
  assert.deepStrictEqual([unknown.code, /REFUSED no-such-commit is not a commit/.test(unknown.out)], [2, true], unknown.out);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    const began = Date.now();
    try { await fn(); console.log(`ok   ${name}${process.env.TEST_TIMES ? ` (${Date.now() - began} ms)` : ''}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
