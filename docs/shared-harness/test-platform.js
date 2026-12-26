/*
Status: COMPLETE
Purpose: Tests of platform.js and platform-skips.json (work order 135, issue #86): the named skip list has no patterns and no stale entry, and a second repository root counts only when a
         local, untracked file in that folder declares it (never on Windows). Also the stand-in for `timeout` (posix-bin). Temporary folders; no phone, no network.
         Review 135 (H1): no entry can leave a file, a test or a step out on Windows; the list has one reader, which checks it. A part of a test that cannot run on a platform
         is a test of its own that prints `SKIP name :: reason` (L2), never `ok`.
Usage: node docs/shared-harness/test-platform.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const platform = require('./platform.js');
const { discover, plan: planLoud, loadTiers } = require('./run-tests.js');

const REPO = path.resolve(__dirname, '..', '..');
let walked = null;
const FILES = () => walked || (walked = discover());   // one walk of the repository for the whole file (on a busy Windows machine a walk takes seconds); loadSkips() makes its own once
const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'platform-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const tests = [];
const test = (name, fn) => tests.push([name, fn]);
class Skip extends Error {}   // thrown by a test that cannot run on WINDOWS (no entry of the list can say that): the line is `SKIP name :: reason`, and the runner counts it as a skipped test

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
  const entries = platform.loadSkips();
  assert.ok(entries.length > 0);
  assert.deepStrictEqual(platform.skipProblems(entries, [...FILES(), ...platform.HARNESS_STEPS]), []);
  for (const entry of entries) assert.ok(entry.runsOn.includes('win32'), `${entry.file} :: ${entry.test}: every test runs on the PC`);
});

// The three entries of the review (H1), against the real files: before the fix the check accepted them, and the PC left out a test file and two steps of harness-check.js with a PASS.
const REVIEW_H1 = [
  { file: 'docs/shared-harness/validate-shared-harness.js', test: platform.WHOLE_FILE, runsOn: ['darwin'], reason: 'made up by the review: a step that the PC would leave out' },
  { file: 'docs/shared-harness/check_test_classes.py', test: platform.WHOLE_FILE, runsOn: ['darwin', 'linux'], reason: 'made up by the review: a step that the PC would leave out' },
  { file: 'docs/shared-harness/test_privacy.py', test: platform.WHOLE_FILE, runsOn: ['darwin', 'linux'], reason: 'made up by the review: a test file that the PC would leave out' },
];

test('review 135 H1: an entry that would leave a file, a test or a step out on Windows is refused by the list check', () => {
  const found = platform.skipProblems(REVIEW_H1, [...FILES(), ...platform.HARNESS_STEPS]);
  assert.strictEqual(found.length, 5, found.join(' | '));
  for (const name of ['validate-shared-harness\\.js', 'check_test_classes\\.py', 'test_privacy\\.py']) assert.ok(found.some(text => new RegExp(`${name}\\): runsOn must hold win32: the PC is the merge machine and leaves nothing out`).test(text)), name);
  for (const name of ['validate-shared-harness\\.js', 'check_test_classes\\.py']) assert.ok(found.some(text => new RegExp(`${name}\\): no such test file or validator`).test(text)), `${name} is no step that an entry may name`);
  assert.deepStrictEqual(platform.HARNESS_STEPS, ['.codex/hooks/validate-harness.js'], 'the one step that needs the fixed root');
  for (const runsOn of [['darwin'], ['linux'], ['darwin', 'linux']]) assert.match(problems(entry({ runsOn })).join(), /runsOn must hold win32/, runsOn.join());
  assert.deepStrictEqual(problems(entry({ runsOn: ['win32', 'linux'] })), []);
  const step = { file: platform.HARNESS_STEPS[0], test: 'one test', runsOn: ['win32'], reason: 'a step has no single tests to name' };
  assert.match(platform.skipProblems([step], platform.HARNESS_STEPS, () => "test('one test')").join(), /a step of harness-check\.js is left out as a whole/);
});

test('review 135 H1: on Windows nothing is left out, also by entries that passed no check: no file, no test, no step, and the planner plans every file', () => {
  for (const item of REVIEW_H1) assert.deepStrictEqual(platform.skipsOf(REVIEW_H1, item.file, 'win32'), { whole: null, tests: new Map() }, item.file);
  assert.match(platform.skipsOf(REVIEW_H1, REVIEW_H1[0].file, 'linux').whole, /made up by the review/, 'the control: the same entries are live on a platform that is not the PC');
  const windowsOnly = [entry({ runsOn: ['darwin', 'linux'] }), entry({ file: JS, test: platform.WHOLE_FILE, runsOn: ['darwin'] })];   // entries that the check refuses
  assert.deepStrictEqual(platform.skipsOf(windowsOnly, PY, 'win32'), { whole: null, tests: new Map() });
  assert.strictEqual(platform.skipsOf(windowsOnly, JS, 'win32').whole, null);
  assert.match(platform.skipsOf(windowsOnly, JS, 'linux').whole, /drive letters/, 'the same entries do leave the file out elsewhere: the lock is the platform, not the entries');
  assert.deepStrictEqual(platform.stepsLeftOut([{ file: platform.HARNESS_STEPS[0], test: platform.WHOLE_FILE, runsOn: ['darwin'], reason: 'x' }], 'win32'), []);
  assert.strictEqual(platform.platformSkip(path.join(REPO, 'x', 'test_a.py'), 'Win.test_paths', 'win32', windowsOnly), null);
  // the planner of run-tests.js: before the fix test_privacy.py was not planned on win32 with these entries (it stood in notRun) and the last line stayed PASS
  const files = FILES();
  const tiers = loadTiers();
  const [left, without] = [[], []];
  const plan = (...args) => { const log = console.log; console.log = () => {}; try { return planLoud(...args); } finally { console.log = log; } };   // in a worktree the planner prints a line for each file that needs the main folder
  const jobs = plan(files, tiers, true, REVIEW_H1, left, 'win32');
  assert.ok(jobs.some(job => job.base === 'docs/shared-harness/test_privacy.py'), 'planned on the PC');
  assert.deepStrictEqual(left.filter(item => item.why === 'platform'), []);
  assert.deepStrictEqual(jobs.map(job => job.file), plan(files, tiers, true, [], without, 'win32').map(job => job.file), 'the same jobs as with an empty list');
  const elsewhere = [];   // the control: on a platform that an entry does not name, the planner does leave the file out and says so
  const onlyDarwin = [{ ...REVIEW_H1[2], runsOn: ['darwin'] }];
  assert.ok(!plan(files, tiers, true, onlyDarwin, elsewhere, 'linux').some(job => job.base === 'docs/shared-harness/test_privacy.py'));
  assert.deepStrictEqual(elsewhere.filter(item => item.why === 'platform').map(item => item.file), ['docs/shared-harness/test_privacy.py']);
});

test('review 135 H1: the list has ONE reader, and it checks: a made-up list with a skip on Windows is refused, never given out', () => {
  const file = path.join(SCRATCH, 'made-up.json');
  fs.writeFileSync(file, JSON.stringify({ skips: REVIEW_H1 }));
  assert.throws(() => platform.loadSkips({ file, files: FILES() }), error => /platform-skips\.json:\n/.test(error.message) && /runsOn must hold win32/.test(error.message) && /no such test file or validator/.test(error.message));
  fs.writeFileSync(file, JSON.stringify({ skips: [{ ...REVIEW_H1[2], runsOn: ['win32'] }] }));
  assert.strictEqual(platform.loadSkips({ file, files: FILES() }).length, 1, 'the same entry with win32 in runsOn is a good entry');
  assert.strictEqual(platform.readSkips, undefined, 'the raw reader is not exported: no program can use the list without the check');
  const users = ['run-tests.js', 'harness-check.js', 'py-report-ab.js', 'remote-run.js', 'compare-results.js', 'per-test.js', 'worktree.js', 'validate-shared-harness.js'];
  for (const name of users) {
    const source = fs.readFileSync(path.join(__dirname, name), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^[ \t]*\/\/.*$/gm, '');
    assert.doesNotMatch(source, /readSkips|readList|LIST_FILE|platform-skips\.json'\)/, `${name} does not read the list by itself`);
  }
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
    [entry({ runsOn: ['darwin'] }), /runsOn must hold win32/],                  // review 135 H1: it would be left out on the PC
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
  assert.throws(() => platform.loadSkips({ file }), /cannot be read/);
  fs.writeFileSync(file, '{"skips": [');
  assert.throws(() => platform.loadSkips({ file }), /cannot be read/);
  fs.writeFileSync(file, '{"skip": []}');
  assert.throws(() => platform.loadSkips({ file }), /no "skips" list/);
});

test('review 135 M3: the numbers of platform skips are written and read back in one form; a line without them, or with a sum that does not fit, gives nothing', () => {
  const line = `RUN_TESTS PASS (full, 2 tests skipped; ${platform.skipCount({ files: 1, tests: 3, steps: 1 })})`;
  assert.strictEqual(line, 'RUN_TESTS PASS (full, 2 tests skipped; 5 platform skips: 1 files, 3 tests, 1 steps)');
  assert.deepStrictEqual(platform.readSkipCount(line), { files: 1, tests: 3, steps: 1 });
  for (const bad of ['RUN_TESTS PASS (full)', 'RUN_TESTS PASS (full; 4 platform skips: 1 files, 3 tests, 1 steps)', 'RUN_TESTS PASS (full; platform skips: 1 files)', '']) assert.strictEqual(platform.readSkipCount(bad), null, bad);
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

// A test that runs on Windows only stands in platform-skips.json (the loop below asks the list): a plain SKIP on the second machine would make every remote run INCOMPLETE (review 135, M2).
test('on Windows the process table is empty (`ps` does not know the options there)', () => {
  assert.deepStrictEqual(platform.processTable(), []);
});

test('outside Windows the process table holds this process with its parent, its start and its command line; no answer of `ps` is null, not an empty table', () => {
  if (process.platform === 'win32') throw new Skip('planned skip on Windows: `ps` with these options is a program of the other platforms');
  const table = platform.processTable();
  const me = table.find(p => p.pid === process.pid);
  assert.ok(me && me.ppid === process.ppid && /\d{4}$/.test(me.start) && /node/.test(me.command), JSON.stringify(me));
  const saved = process.env.PATH;
  process.env.PATH = SCRATCH;   // no `ps` there
  try { assert.strictEqual(platform.processTable(), null, 'review 135 L3: "no table" is not "no process"'); } finally { process.env.PATH = saved; }
});

test('the stand-in for timeout keeps its mode and its line ends in git', () => {
  const shown = spawnSync('git', ['-C', REPO, 'ls-files', '-s', '--eol', '--', 'docs/shared-harness/posix-bin/timeout'], { encoding: 'utf8' }).stdout;
  assert.match(shown, /^100755 /, 'executable: Windows does not keep the mode in the folder, the index does');
  assert.match(shown, /i\/lf/);
});

const timeoutStandIn = (args, input) => spawnSync('perl', [path.join(__dirname, 'posix-bin', 'timeout'), ...args], { encoding: 'utf8', input });
const needPerl = () => { if (spawnSync('perl', ['-e', 'print 1'], { encoding: 'utf8' }).status !== 0) throw new Skip('no perl on this machine'); };

test('the stand-in for timeout: the exit code of the command, stdin goes through, 125 for wrong use', () => {
  needPerl();
  assert.strictEqual(timeoutStandIn(['60', process.execPath, '-e', 'process.exit(7)']).status, 7);
  assert.strictEqual(timeoutStandIn(['60', process.execPath, '-e', 'process.stdin.pipe(process.stdout)'], 'hello').stdout, 'hello');
  assert.strictEqual(timeoutStandIn([]).status, 125);
  assert.strictEqual(timeoutStandIn(['x', 'y']).status, 125);
});

// Review 135, L2: this part returned early on Windows and printed `ok`. It is a test of its own now, and on Windows it says SKIP.
test('the stand-in for timeout: 124 when the time runs out, 127 for a program that does not exist', () => {
  if (process.platform === 'win32') throw new Skip('planned skip on Windows: the signals of perl for Windows are not those of the machines that use the stand-in (it is never on the PATH of the PC)');
  needPerl();
  assert.strictEqual(timeoutStandIn(['0.5', process.execPath, '-e', 'setTimeout(() => {}, 60000)']).status, 124);
  assert.strictEqual(timeoutStandIn(['60', path.join(SCRATCH, 'no-such-program')]).status, 127);
});

let failed = 0;
for (const [name, fn] of tests) {
  const reason = platform.platformSkip(__filename, name);   // the tests of this file that the list names for this platform (never on Windows)
  if (reason) { console.log(`SKIP ${name} :: ${reason}`); continue; }
  try { fn(); console.log(`ok   ${name}`); }
  catch (error) { if (error instanceof Skip) console.log(`SKIP ${name} :: ${error.message}`); else { failed++; console.log(`FAIL ${name}\n${error.stack}`); } }
}
console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
process.exit(failed ? 1 : 0);
