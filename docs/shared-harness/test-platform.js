/*
Status: COMPLETE
Purpose: Tests of platform.js and platform-skips.json (work order 135, issue #86): the named skip list has no patterns and no stale entry, and a second repository root counts only when a
         local, untracked file in that folder declares it (never on Windows). Also the stand-in for `timeout` (posix-bin). Temporary folders; no phone, no network.
Usage: node docs/shared-harness/test-platform.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const platform = require('./platform.js');
const { discover } = require('./run-tests.js');

const REPO = path.resolve(__dirname, '..', '..');
const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'platform-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

// ---- the list ----------------------------------------------------------------------------------------------------------------------
const PY = 'x/test_a.py';
const JS = 'x/test-b.js';
const SOURCES = {
  [PY]: 'class Win(unittest.TestCase):\n    def test_paths(self):\n        pass\n    def test_paths_more(self):\n        pass\n',
  [JS]: "test('drive paths: C:\\\\ and D:', () => {});\ntest(\"a 'quoted' name\", () => {});\n",
};
const entry = (over = {}) => ({ file: PY, test: 'Win.test_paths', runsOn: ['win32'], reason: 'drive letters are known on Windows only', ...over });
const problems = (...entries) => platform.skipProblems(entries, [PY, JS], file => SOURCES[file]);

test('the tracked list is valid: every entry names a file and a test that exist, on every platform', () => {
  const entries = platform.readSkips();
  assert.ok(entries.length > 0);
  assert.deepStrictEqual(platform.skipProblems(entries, [...discover(), ...platform.HARNESS_STEPS]), []);
});

test('an entry needs an existing file, one exact test name, some platforms and a reason', () => {
  assert.deepStrictEqual(problems(entry(), entry({ test: 'Win.test_paths_more' }), entry({ file: JS, test: "a 'quoted' name" })), []);
  for (const [bad, message] of [
    [entry({ file: 'x/test_gone.py' }), /no such test file/],
    [entry({ test: 'Win.test_path' }), /no test with the exact name/],         // the start of a name is not a name
    [entry({ test: 'Win.test_*' }), /no test with the exact name/],
    [entry({ test: '.*' }), /no test with the exact name/],
    [entry({ test: 'test_paths' }), /no test with the exact name/],
    [entry({ test: 'Other.test_paths' }), /no test with the exact name/],
    [entry({ file: JS, test: 'drive paths' }), /no test with the exact name/],  // a part of a JavaScript name
    [entry({ test: '' }), /no test name/],
    [entry({ reason: 'windows' }), /at least 20 characters/],
    [entry({ runsOn: [] }), /runsOn must name/],
    [entry({ runsOn: ['windows'] }), /runsOn must name/],
    [entry({ runsOn: ['win32', 'darwin', 'linux'] }), /runsOn must name/],      // runs everywhere: no skip
    [{ ...entry(), platforms: ['win32'] }, /keys must be exactly/],
    ['x', /keys must be exactly/],
  ]) {
    const found = problems(bad);
    assert.strictEqual(found.length, 1, `${JSON.stringify(bad)}: ${found.join(' | ')}`);
    assert.match(found[0], message);
  }
  assert.match(problems(entry(), entry()).join(), /there twice/);
  assert.match(problems(entry(), entry({ test: platform.WHOLE_FILE })).join(), /the whole file is on the list too/);
});

test('a missing or broken list is an error, never an empty list', () => {
  const file = path.join(SCRATCH, 'list.json');
  assert.throws(() => platform.readSkips(file), /cannot be read/);
  fs.writeFileSync(file, '{"skips": [');
  assert.throws(() => platform.readSkips(file), /cannot be read/);
  fs.writeFileSync(file, '{"skip": []}');
  assert.throws(() => platform.readSkips(file), /no "skips" list/);
});

test('an entry counts on the other platforms only, for exactly its name', () => {
  const entries = [entry(), entry({ file: JS, test: platform.WHOLE_FILE, runsOn: ['win32', 'linux'] })];
  assert.deepStrictEqual(platform.skipsOf(entries, PY, 'win32'), { whole: null, tests: new Map() });
  assert.deepStrictEqual([...platform.skipsOf(entries, PY, 'darwin').tests.keys()], ['Win.test_paths']);
  assert.strictEqual(platform.skipsOf(entries, JS, 'linux').whole, null);
  assert.match(platform.skipsOf(entries, JS, 'darwin').whole, /drive letters/);
  const file = path.join(REPO, 'x', 'test_a.py');
  assert.match(platform.platformSkip(file, 'Win.test_paths', 'darwin', entries), /drive letters/);
  assert.strictEqual(platform.platformSkip(file, 'Win.test_paths_more', 'darwin', entries), null);
  assert.strictEqual(platform.platformSkip(file, 'Win.test_paths', 'win32', entries), null);
});

// ---- the second root ---------------------------------------------------------------------------------------------------------------
let folders = 0;
function makeRoot(declaration) {
  const root = path.join(SCRATCH, `root${folders++}`);
  fs.mkdirSync(path.join(root, 'docs', 'shared-harness'), { recursive: true });
  if (declaration !== undefined) fs.writeFileSync(path.join(root, ...platform.DECLARATION.split('/')), declaration === true ? `${root}\n` : declaration);
  return root;
}
const other = (root, over = {}) => platform.rootState(root, { platform: 'darwin', tracked: () => false, ...over });

test('the fixed root of the PC is accepted as before (any case); every other folder on Windows is refused, declared or not', () => {
  for (const root of ['C:\\Projects\\autospinner', 'c:\\projects\\AUTOSPINNER']) assert.deepStrictEqual(platform.rootState(root), { ok: true, declared: false, why: '' });
  for (const root of ['C:\\Projects\\autospinner-wt\\wo1', 'C:\\Projects', 'D:\\Projects\\autospinner']) {
    const state = platform.rootState(root, { platform: 'win32' });
    assert.deepStrictEqual(state, { ok: false, declared: false, why: `wrong repository root: ${root}` });
  }
  const declared = makeRoot(true);
  assert.strictEqual(platform.rootState(declared, { platform: 'win32', tracked: () => false }).ok, false, 'a declaration is not read on the PC');
});

test('on another platform a root counts only when its own local file names exactly this folder and git does not track the file', () => {
  const good = makeRoot(true);
  assert.deepStrictEqual(other(good), { ok: true, declared: true, why: '' });
  const refused = (state, message) => { assert.strictEqual(state.ok, false); assert.strictEqual(state.declared, false); assert.match(state.why, message); assert.match(state.why, /^wrong repository root: /); };
  refused(other(makeRoot()), /has not declared it/);
  refused(other(makeRoot(`${good}\n`)), /names another folder/);          // a folder that was copied with its declaration
  refused(other(makeRoot(`${path.dirname(good)}\n`)), /names another folder/);
  refused(other(makeRoot('')), /must hold one line/);
  refused(other(makeRoot(`${good}\n${good}\n`)), /must hold one line/);
  refused(other(good, { tracked: () => true }), /is tracked by git/);
  refused(other(good, { tracked: () => null }), /git gave no answer/);
  const folder = makeRoot();
  fs.mkdirSync(path.join(folder, ...platform.DECLARATION.split('/')));
  refused(other(folder), /not a plain file/);
});

test('the real check of git: an ignored declaration counts, a tracked one is refused, a folder without git is refused', () => {
  const git = (root, ...args) => { const r = spawnSync('git', ['-C', root, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' }); assert.strictEqual(r.status, 0, r.stderr); };
  const real = root => platform.rootState(root, { platform: 'darwin' });
  const root = makeRoot(true);
  assert.match(real(root).why, /git gave no answer/);
  git(root, 'init', '-q');
  fs.copyFileSync(path.join(__dirname, '.gitignore'), path.join(root, 'docs', 'shared-harness', '.gitignore'));
  git(root, 'add', '-A');
  assert.strictEqual(real(root).ok, true, 'docs/shared-harness/.gitignore keeps the declaration out of git');
  git(root, 'add', '-f', platform.DECLARATION);
  assert.match(real(root).why, /is tracked by git/);
});

test('no declaration is tracked in this repository', () => {
  assert.strictEqual(spawnSync('git', ['-C', REPO, 'ls-files', '--', platform.DECLARATION], { encoding: 'utf8' }).stdout, '');
});

// ---- processes and the stand-in for timeout ----------------------------------------------------------------------------------------
test('descendants are found through every level, without the process itself, and a loop in the table ends', () => {
  const p = (pid, ppid) => ({ pid, ppid, start: 's', command: 'c' });
  const table = [p(1, 0), p(10, 1), p(11, 10), p(12, 11), p(13, 10), p(20, 1), p(30, 31), p(31, 30)];
  assert.deepStrictEqual(platform.descendantsOf(10, table).map(x => x.pid).sort(), [11, 12, 13]);
  assert.deepStrictEqual(platform.descendantsOf(20, table), []);
  assert.deepStrictEqual(platform.descendantsOf(30, table).map(x => x.pid), [31]);
});

test('the process table holds this process with its parent, its start and its command line (outside Windows; there it is empty)', () => {
  const table = platform.processTable();
  if (process.platform === 'win32') { assert.deepStrictEqual(table, []); return; }
  const me = table.find(p => p.pid === process.pid);
  assert.ok(me && me.ppid === process.ppid && /\d{4}$/.test(me.start) && /node/.test(me.command), JSON.stringify(me));
});

test('the stand-in for timeout keeps its mode and its line ends in git', () => {
  const shown = spawnSync('git', ['-C', REPO, 'ls-files', '-s', '--eol', '--', 'docs/shared-harness/posix-bin/timeout'], { encoding: 'utf8' }).stdout;
  assert.match(shown, /^100755 /, 'executable: Windows does not keep the mode in the folder, the index does');
  assert.match(shown, /i\/lf/);
});

test('the stand-in for timeout: 124 when the time runs out, else the exit code of the command; stdin goes through', () => {
  const perl = spawnSync('perl', ['-e', 'print 1'], { encoding: 'utf8' });
  if (perl.status !== 0) { console.log('SKIP the stand-in for timeout runs :: no perl on this machine'); return; }
  const run = (args, input) => spawnSync('perl', [path.join(__dirname, 'posix-bin', 'timeout'), ...args], { encoding: 'utf8', input });
  assert.strictEqual(run(['60', process.execPath, '-e', 'process.exit(7)']).status, 7);
  assert.strictEqual(run(['60', process.execPath, '-e', 'process.stdin.pipe(process.stdout)'], 'hello').stdout, 'hello');
  assert.strictEqual(run([]).status, 125);
  assert.strictEqual(run(['x', 'y']).status, 125);
  if (process.platform === 'win32') return;   // the signals of perl for Windows are not those of the machines that use the stand-in
  assert.strictEqual(run(['0.5', process.execPath, '-e', 'setTimeout(() => {}, 60000)']).status, 124);
  assert.strictEqual(run(['60', path.join(SCRATCH, 'no-such-program')]).status, 127);
});

let failed = 0;
for (const [name, fn] of tests) {
  try { fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
}
console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
process.exit(failed ? 1 : 0);
