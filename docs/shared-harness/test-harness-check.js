/*
Status: COMPLETE
Purpose: Tests of harness-check.js (work order 109): a PASS of a step still prints the `TEMP:` line and every `WARNING` line of the runner. The steps are faked (no process starts).
         Work order 121: the --android step (Gradle offline, its own option, a run without a test result is a failure). No Gradle starts here.
Usage: node docs/shared-harness/test-harness-check.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const check = require('./harness-check.js');
const runner = require('./run-tests.js');

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

const RUNNER_OUTPUT = [
  'WARNING 1 slow-tier file(s) without a recorded time (default limit 180 s; record it in test-timings.json): phone/test-new.js',
  'EXTENDED big.py: the machine was 95 % busy during the run; the limit of 120 s is raised to 360 s (once)',
  'PASS    1.2 s  exit 0   a.py',
  '2 files, 0 failed, wall 1.3 s, sum 2.0 s, sum/wall 1.5',
  'SLOWEST 10 FILES:',
  '  PASS    1.2 s  exit 0   a.py',
  'MACHINE: 12 % of 16 logical CPUs busy over the run (all programs), jobs 2, priority below normal, wall 1.3 s',
  'WARNING temp root run-tests-abc123 of a.py is still there after the end of the run: a process still holds something below it',
  'TEMP: tests left 2 entries (4 files and folders, 0.0 KB) in their temp roots, removed by the runner; 1 file(s) leak: a.py 2 (4 files and folders, 0.0 KB); TEMP LEFT BEHIND: run-tests-abc123',
  'some other line of no interest',
  'RUN_TESTS PASS (fast; 0 platform skips: 0 files, 0 tests, 0 steps)',
].join('\n');
const NO_SKIPS = '0 platform skips: 0 files, 0 tests, 0 steps';

async function capture(fn) {
  const printed = [];
  const log = console.log;
  const write = process.stderr.write;
  const errors = [];
  console.log = (...args) => { printed.push(args.join(' ')); };
  process.stderr.write = chunk => { errors.push(String(chunk)); return true; };
  try { return { code: await fn(), printed, errors }; } finally { console.log = log; process.stderr.write = write; }
}

test('a PASS of the test step prints the TEMP line and every WARNING line of the runner', async () => {
  const run = () => ({ status: 0, stdout: RUNNER_OUTPUT, stderr: '' });
  const { code, printed } = await capture(() => check.all([['tests (fast tier)', 'node', ['x']]], { run, ok: () => true }));
  assert.strictEqual(code, 0);
  const text = printed.join('\n');
  assert.match(text, /^PASS tests \(fast tier\) \(exit 0, [\d.]+ s\): RUN_TESTS PASS \(fast; 0 platform skips: 0 files, 0 tests, 0 steps\)$/m);
  assert.match(text, /^TEMP: tests left 2 entries .*TEMP LEFT BEHIND: run-tests-abc123$/m);
  assert.match(text, /^WARNING 1 slow-tier file\(s\) without a recorded time/m);
  assert.match(text, /^WARNING temp root run-tests-abc123 of a\.py is still there/m);
  assert.match(text, /^EXTENDED big\.py: /m);
  assert.match(text, /^MACHINE: 12 %/m);
  assert.doesNotMatch(text, /some other line of no interest/);
  assert.strictEqual(printed[printed.length - 1], `HARNESS_CHECK PASS (steps; ${NO_SKIPS})`);
});

test('a PASS of another step prints its WARNING lines only; a step without a warning prints one line', async () => {
  const run = () => ({ status: 0, stdout: 'TEMP: not a test step\nWARNING a validator warns\nOK done', stderr: '' });
  const { code, printed } = await capture(() => check.all([['shared validator', 'node', ['v']]], { run, ok: () => true }));
  assert.strictEqual(code, 0);
  assert.ok(printed.includes('WARNING a validator warns'));
  assert.ok(!printed.some(line => line.startsWith('TEMP:')), 'the TEMP line is a line of the test runner');
  const quiet = await capture(() => check.all([['shared validator', 'node', ['v']]], { run: () => ({ status: 0, stdout: 'OK done', stderr: '' }), ok: () => true }));
  assert.deepStrictEqual(quiet.printed.filter(line => !line.startsWith('PASS ') && line !== `HARNESS_CHECK PASS (steps; ${NO_SKIPS})`), []);
});

test('a failing step stops the run, prints its whole output on stderr and no later step starts', async () => {
  const started = [];
  const run = (command, args) => { started.push(args[0]); return args[0] === 'bad' ? { status: 1, stdout: 'WARNING w\nboom', stderr: 'trace' } : { status: 0, stdout: 'fine', stderr: '' }; };
  const { code, printed, errors } = await capture(() => check.all([['one', 'node', ['ok']], ['two', 'node', ['bad']], ['three', 'node', ['never']]], { run, ok: () => true }));
  assert.strictEqual(code, 1);
  assert.deepStrictEqual(started, ['ok', 'bad']);
  assert.match(printed.join('\n'), /^FAIL two \(exit 1,/m);
  assert.match(errors.join(''), /boom[\s\S]*trace/);
});

test('the wrong repository root is refused before any step starts', async () => {
  let started = 0;
  const { code, errors } = await capture(() => check.all([['one', 'node', ['x']]], { run: () => { started++; return { status: 0, stdout: '', stderr: '' }; }, ok: () => false }));
  assert.strictEqual(code, 1);
  assert.strictEqual(started, 0);
  assert.match(errors.join(''), /HARNESS_CHECK FAIL wrong repository root/);
});

test('the filter matches the lines that run-tests.js really prints (the temp line and the warnings)', () => {
  runner.resetTempState();
  const line = runner.tempLine();
  assert.ok(check.TEST_SUMMARY.test(line), line);
  const source = require('fs').readFileSync(require('path').join(__dirname, 'run-tests.js'), 'utf8');
  for (const text of ['console.log(`WARNING ${gaps.length} slow-tier file', 'console.log(`WARNING temp root ${path.basename(item.root)} of ${item.file} was made again']) assert.ok(source.includes(text), text);
  assert.ok(check.TEST_SUMMARY.test('WARNING temp root run-tests-x of f.py could not be removed'));
  assert.deepStrictEqual(check.summaryLines('tests (full tier)', ['x', 'TEMP: t', 'WARNING w']), ['TEMP: t', 'WARNING w']);
  assert.deepStrictEqual(check.summaryLines('git diff --check', ['x', 'TEMP: t', 'WARNING w']), ['WARNING w']);
});

const CODEX = '.codex/hooks/validate-harness.js';
const STEPS = [['shared validator', 'node', ['v.js'], 'v.js'], ['codex harness validator', 'node', [CODEX], CODEX]];
function madeUpList(skips) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'harness-check-list-'));
  const file = path.join(dir, 'list.json');
  fs.writeFileSync(file, JSON.stringify({ skips }));
  return { file, remove: () => fs.rmSync(dir, { recursive: true, force: true }) };
}

test('work order 135: in a declared root the run says that it is an early check; the step that platform-skips.json names for this platform is told, counted and not started', async () => {
  const steps = STEPS;
  const started = [];
  const run = (command, args) => { started.push(args[0]); return { status: 0, stdout: 'fine', stderr: '' }; };
  const second = await capture(() => check.all(steps, { mode: 'full', run, state: { ok: true, declared: true, why: '' }, platform: 'darwin' }));
  assert.strictEqual(second.code, 0);
  assert.deepStrictEqual(started, ['v.js']);
  assert.match(second.printed.join('\n'), /^ROOT .*declared on this machine \(second machine, early checks only\)$/m);
  assert.match(second.printed.join('\n'), /^PLATFORM SKIP codex harness validator: .*fixed root/m);
  assert.strictEqual(second.printed[second.printed.length - 1], 'HARNESS_CHECK PASS (full, second machine: an early check, NOT the merge check; 1 platform skips: 0 files, 0 tests, 1 steps)');
  started.length = 0;
  const pc = await capture(() => check.all(steps, { mode: 'full', run, state: { ok: true, declared: false, why: '' }, platform: 'win32' }));
  assert.deepStrictEqual([started, pc.printed[pc.printed.length - 1]], [['v.js', CODEX], `HARNESS_CHECK PASS (full; ${NO_SKIPS})`], 'on the PC every step runs and the last line says that nothing was left out');
  assert.doesNotMatch(pc.printed.join('\n'), /PLATFORM SKIP/);
  started.length = 0;
  const refused = await capture(() => check.all(steps, { run, state: { ok: false, declared: false, why: 'wrong repository root: X (this machine has not declared it)' } }));
  assert.deepStrictEqual([refused.code, started], [1, []]);
  assert.match(refused.errors.join(''), /^HARNESS_CHECK FAIL wrong repository root: X \(this machine has not declared it\)/);
});

test('review 135 H1: a made-up list that would leave something out on Windows is REFUSED before the first step, on the PC and elsewhere: a refusal, not a skip', async () => {
  // the three entries of the review: two steps of harness-check.js and one test file, each left out on win32
  const list = madeUpList([
    { file: 'docs/shared-harness/validate-shared-harness.js', test: '(whole file)', runsOn: ['darwin'], reason: 'made up by the review: a step that the PC would leave out' },
    { file: 'docs/shared-harness/check_test_classes.py', test: '(whole file)', runsOn: ['darwin', 'linux'], reason: 'made up by the review: a step that the PC would leave out' },
    { file: 'docs/shared-harness/test_privacy.py', test: '(whole file)', runsOn: ['darwin', 'linux'], reason: 'made up by the review: a test file that the PC would leave out' },
  ]);
  const steps = [['shared validator', 'node', ['docs/shared-harness/validate-shared-harness.js'], 'docs/shared-harness/validate-shared-harness.js'],
    ['test class order', 'python', ['-B', 'docs/shared-harness/check_test_classes.py', '--root', '.'], 'docs/shared-harness/check_test_classes.py'], ...STEPS];
  try {
    for (const platform of ['win32', 'darwin']) {
      const started = [];
      const errors = [];
      const saved = console.error;
      console.error = text => { errors.push(String(text)); };
      let result;
      try { result = await capture(() => check.all(steps, { run: (command, args) => { started.push(args); return { status: 0, stdout: 'fine', stderr: '' }; }, state: { ok: true, declared: platform !== 'win32', why: '' }, platform, list: list.file })); } finally { console.error = saved; }
      assert.strictEqual(result.code, 1, platform);
      assert.deepStrictEqual(started, [], `${platform}: no step starts with a list that is refused`);
      assert.match(errors.join('\n'), /^HARNESS_CHECK FAIL docs\/shared-harness\/platform-skips\.json:/, platform);
      assert.match(errors.join('\n'), /test_privacy\.py\): runsOn must hold win32/, platform);
      assert.doesNotMatch(result.printed.join('\n'), /PLATFORM SKIP|HARNESS_CHECK PASS/, platform);
    }
  } finally { list.remove(); }
});

test('review 135 H1: an entry is compared with the script of a step only, never with its other arguments; and no step is left out on win32 with any list', async () => {
  const good = madeUpList([{ file: CODEX, test: '(whole file)', runsOn: ['win32'], reason: 'it compares its folder with the fixed root of the PC' }]);
  // the name of the script stands among the arguments of two other steps (as the path of run-tests.js stood among the arguments of the test step): they must run
  const steps = [['a step that only names it', 'node', ['other.js', CODEX], 'other.js'], ['a step without a script', 'git', ['diff', CODEX]], ['codex harness validator', 'node', [CODEX], CODEX]];
  try {
    for (const [platform, runs, last] of [['darwin', [['other.js', CODEX], ['diff', CODEX]], '1 platform skips: 0 files, 0 tests, 1 steps'], ['win32', [['other.js', CODEX], ['diff', CODEX], [CODEX]], NO_SKIPS]]) {
      const started = [];
      const { code, printed } = await capture(() => check.all(steps, { run: (command, args) => { started.push(args); return { status: 0, stdout: 'fine', stderr: '' }; }, ok: () => true, platform, list: good.file }));
      assert.strictEqual(code, 0, platform);
      assert.deepStrictEqual(started, runs, platform);
      assert.strictEqual(printed[printed.length - 1], `HARNESS_CHECK PASS (steps; ${last})`, platform);
    }
  } finally { good.remove(); }
});

test('review 135 M3: the last line adds up what the test step left out and the steps of this run; a test step that gives no numbers is a failure, not a pass', async () => {
  const output = last => ({ status: 0, stdout: `x\n${last}`, stderr: '' });
  const run = (command, args) => (args[0] === 'tests' ? output('RUN_TESTS PASS (full, 2 tests skipped; 5 platform skips: 1 files, 3 tests, 1 steps)') : output('fine'));
  const steps = [...STEPS, ['tests (full tier)', 'node', ['tests']]];
  const second = await capture(() => check.all(steps, { mode: 'full', run, state: { ok: true, declared: true, why: '' }, platform: 'darwin' }));
  assert.strictEqual(second.printed[second.printed.length - 1], 'HARNESS_CHECK PASS (full, second machine: an early check, NOT the merge check; 5 platform skips: 1 files, 3 tests, 1 steps)', 'the step is counted once: by this run, not from the line of the runner');
  const warned = await capture(() => check.all([['tests (full tier)', 'node', ['tests']]], { run: () => ({ status: 0, stdout: 'x\nRUN_TESTS PASS (full; 2 platform skips: 1 files, 1 tests, 0 steps)\n', stderr: '(node:1) Warning: a warning of the runtime after the last line\n' }), ok: () => true, platform: 'darwin' }));
  assert.strictEqual(warned.printed[warned.printed.length - 1], 'HARNESS_CHECK PASS (steps; 2 platform skips: 1 files, 1 tests, 0 steps)', 'the line of the runner is found also when stderr has a line after it');
  for (const last of ['RUN_TESTS PASS (full)', 'RUN_TESTS PASS (full; 9 platform skips: 1 files, 3 tests, 1 steps)', '', 'all tests fine; 2 platform skips: 1 files, 1 tests, 0 steps)']) {   // the old line, a sum that does not fit, no line, a line that is not the one of the runner
    const errors = [];
    const saved = console.error;
    console.error = text => { errors.push(String(text)); };
    let result;
    try { result = await capture(() => check.all([['tests (full tier)', 'node', ['tests']]], { run: () => output(last), ok: () => true })); } finally { console.error = saved; }
    assert.strictEqual(result.code, 1, last);
    assert.match(errors.join('\n'), /^HARNESS_CHECK FAIL tests \(full tier\): its last line gives no number of platform skips/, last);
    assert.ok(!result.printed.some(line => line.startsWith('HARNESS_CHECK PASS')), last);
  }
});

test('work order 135: a PASS of the test step still tells what did not run', async () => {
  const lines = ['SKIPPED TESTS: 2 of 9 tests in 1 file(s) did not run (a pass does not cover them), by reason:', 'SKIPPED TESTS   2 x no frames: a.py (2)', 'PLATFORM SKIP: 0 file(s) and 1 test(s) do not run on darwin', 'PLATFORM SKIP   a.js :: b: c',
    'RECORDINGS: 1 test(s) that ran', 'JSON: r.json', '  SKIP    0.1 s  exit 0   b.py'];
  const { printed } = await capture(() => check.all([['tests (full tier)', 'node', ['x']]], { run: () => ({ status: 0, stdout: [...lines, 'RUN_TESTS PASS (full, 2 tests skipped; 1 platform skips: 0 files, 1 tests, 0 steps)'].join('\n'), stderr: '' }), ok: () => true }));
  for (const line of lines) assert.ok(printed.join('\n').split('\n').includes(line), line);
});

function withResults(files, fn) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'harness-check-'));
  try {
    for (const [name, text] of Object.entries(files)) fs.writeFileSync(path.join(dir, name), text);
    return fn(dir);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
}
const suite = (tests, skipped) => `<?xml version="1.0"?>\n<testsuite name="a.B" tests="${tests}" skipped="${skipped}" failures="0" errors="0">\n</testsuite>\n`;

test('work order 121: --android runs the wrapper with the JDK of JAVA_HOME, offline and without a daemon', async () => {
  const calls = [];
  const run = (command, args) => { calls.push([command, args]); return { status: 0, stdout: 'WARNING: a text of Gradle\n> Task :app:testDebugUnitTest\nBUILD SUCCESSFUL in 9s', stderr: '' }; };
  const { code, printed } = await capture(() => withResults({ 'TEST-a.xml': suite(3, 1), 'TEST-b.xml': suite(2, 0), 'other.txt': suite(9, 0) }, results => check.android({ env: { JAVA_HOME: 'jdk' }, run, results })));
  assert.strictEqual(code, 0);
  assert.strictEqual(calls.length, 1);
  const [command, args] = calls[0];
  assert.match(command.replace(/\\/g, '/'), /^jdk\/bin\/java(\.exe)?$/);
  for (const word of ['--offline', '--no-daemon', 'testDebugUnitTest', 'assembleDebug']) assert.ok(args.includes(word), word);
  assert.ok(fs.existsSync(path.join(__dirname, '..', '..', args[args.indexOf('-classpath') + 1])), 'the wrapper is in the repository');
  assert.match(printed.join('\n'), /^ANDROID TESTS: 4 passed$/m);
  assert.strictEqual(printed[printed.length - 1], `HARNESS_CHECK PASS (android; ${NO_SKIPS})`);
});

test('issue 105: --android says when Gradle started no test, because the result files are then of an earlier run', async () => {
  for (const [task, line] of [
    ['> Task :app:testDebugUnitTest', 'ANDROID TESTS: 3 passed'],
    ['> Task :app:testDebugUnitTest UP-TO-DATE', 'ANDROID TESTS: 3 passed in an EARLIER run: no test ran now (Gradle: UP-TO-DATE)'],
    ['> Task :app:testDebugUnitTest FROM-CACHE', 'ANDROID TESTS: 3 passed in an EARLIER run: no test ran now (Gradle: FROM-CACHE)'],
    ['> Task :other:testDebugUnitTest', 'ANDROID TESTS: 3 passed in an EARLIER run: no test ran now (Gradle: it does not name the test task)'],   // the result files are the ones of the app
  ]) {
    const stdout = ['> Task :recorder:testDebugUnitTest NO-SOURCE', '> Task :app:compileDebugUnitTestKotlin UP-TO-DATE', task, '> Task :app:packageDebug', 'BUILD SUCCESSFUL in 9s'].join('\r\n');
    const { code, printed } = await capture(() => withResults({ 'TEST-a.xml': suite(3, 0) }, results => check.android({ env: { JAVA_HOME: 'jdk' }, run: () => ({ status: 0, stdout, stderr: '' }), results })));
    assert.deepStrictEqual([code, printed.find(text => text.startsWith('ANDROID TESTS'))], [0, line], task);
  }
});

test('work order 121: --android is red without a test result, after a Gradle error and without JAVA_HOME', async () => {
  const good = () => ({ status: 0, stdout: 'BUILD SUCCESSFUL in 9s', stderr: '' });
  const env = { JAVA_HOME: 'jdk' };
  const never = () => { throw new Error('nothing may start'); };
  for (const [name, action, message] of [
    ['no result file', () => withResults({}, results => check.android({ env, run: good, results })), /no test result/],
    ['no result folder', () => check.android({ env, run: good, results: path.join(__dirname, 'no-such-folder') }), /no test result/],
    ['all tests skipped', () => withResults({ 'TEST-a.xml': suite(2, 2) }, results => check.android({ env, run: good, results })), /no test result/],
    ['Gradle error', () => withResults({ 'TEST-a.xml': suite(2, 0) }, results => check.android({ env, run: () => ({ status: 1, stdout: 'BUILD FAILED', stderr: '' }), results })), /BUILD FAILED/],
    ['no JAVA_HOME', () => check.android({ env: {}, run: never }), /JAVA_HOME is not set/],
  ]) {
    const errors = [];
    const saved = console.error;
    console.error = text => { errors.push(text); };
    let result;
    try { result = await capture(action); } finally { console.error = saved; }
    assert.strictEqual(result.code, 1, name);
    assert.match([...errors, ...result.errors].join('\n'), message, name);
    assert.ok(!result.printed.some(line => line.startsWith('HARNESS_CHECK PASS')), name);
  }
});

test('work order 121: no other option starts Gradle (the merge check needs no internet and no Android SDK)', () => {
  const source = fs.readFileSync(path.join(__dirname, 'harness-check.js'), 'utf8');
  const main = source.slice(source.indexOf('if (require.main === module)'));
  assert.strictEqual(main.split('android()').length - 1, 1);
  assert.match(main, /--android'\)\) code = android\(\);/);
  assert.doesNotMatch(JSON.stringify(check.VALIDATORS), /gradle/i);
});

// ---- work order 156: --preflight in a builder's copy (a linked worktree of the main folder) ------------------------------------------------------
const MAIN = 'C:\\Projects\\autospinner';
const COPY = 'C:\\Projects\\autospinner-wt\\wo1';
const gitSays = (top, common, status = 0) => args => (args[0] === 'rev-parse' ? { status, stdout: `${top}\n${common}\n` } : args[0] === 'branch' ? { status: 0, stdout: 'wo/wo1\n' } : { status: 0, stdout: '' });

test('work order 156: --preflight passes in a linked worktree of the main folder and says what it is; in the main folder nothing changes', async () => {
  const copy = await capture(() => check.preflight({ root: COPY, git: gitSays('C:/Projects/autospinner-wt/wo1', 'C:/Projects/autospinner/.git') }));
  assert.strictEqual(copy.code, 0, copy.errors.join(''));
  assert.match(copy.printed.join('\n'), /^root: C:\\Projects\\autospinner-wt\\wo1 \(a builder's copy: a linked worktree of C:\\Projects\\autospinner\. Only this preflight passes here: the other modes of harness-check\.js, the validators and the merge check run in the main folder\)\nbranch: wo\/wo1\nstatus:\n\(clean\)$/);
  const main = await capture(() => check.preflight({ root: MAIN, git: gitSays('C:/Projects/autospinner', 'C:/Projects/autospinner/.git') }));
  assert.deepStrictEqual([main.code, main.printed.join('\n')], [0, 'root: C:\\Projects\\autospinner\nbranch: wo/wo1\nstatus:\n(clean)']);
  assert.strictEqual(check.builderCopy(COPY.toUpperCase(), gitSays('c:/projects/autospinner-wt/WO1/', 'C:/PROJECTS/autospinner/.git')), MAIN.replace('Projects', 'PROJECTS'), 'the case of a Windows path and a slash at the end do not matter');
});

test('work order 156: --preflight still refuses every other folder: another clone, a worktree of another repository, a folder inside a worktree or inside the main folder, a declared root, git without an answer', async () => {
  const declared = folder => (folder === 'C:\\Projects\\autospinner' ? { ok: true, declared: true, why: '' } : { ok: false, declared: false, why: `wrong repository root: ${folder}` });
  for (const [name, root, git, state] of [
    ['another clone of the repository', 'C:\\Elsewhere\\autospinner', gitSays('C:/Elsewhere/autospinner', 'C:/Elsewhere/autospinner/.git')],
    ['a worktree of another repository', COPY, gitSays('C:/Projects/autospinner-wt/wo1', 'C:/Projects/other/.git')],
    ['a folder inside a worktree (git names another top folder)', `${COPY}\\docs`, gitSays('C:/Projects/autospinner-wt/wo1', 'C:/Projects/autospinner/.git')],
    ['a worktree inside the main folder', `${MAIN}\\phone\\screenshots\\wt`, gitSays('C:/Projects/autospinner/phone/screenshots/wt', 'C:/Projects/autospinner/.git')],
    ['a common folder that is no .git (a bare repository)', COPY, gitSays('C:/Projects/autospinner-wt/wo1', 'C:/Projects/autospinner')],
    ['git gives no answer', COPY, gitSays('C:/Projects/autospinner-wt/wo1', 'C:/Projects/autospinner/.git', 128)],
    ['git says more than two lines', COPY, gitSays('C:/Projects/autospinner-wt/wo1', 'C:/Projects/autospinner/.git\nmore')],
    ['a main folder that is only declared (another machine)', COPY, gitSays('C:/Projects/autospinner-wt/wo1', 'C:/Projects/autospinner/.git'), declared],
  ]) {
    const { code, printed, errors } = await capture(() => check.preflight({ root, git, state }));
    assert.deepStrictEqual([code, printed.join('')], [1, ''], name);
    assert.match(errors.join(''), /^PREFLIGHT FAIL wrong repository root: /, name);
  }
  // the checks themselves do not use the new rule: a builder's copy is still refused by every other mode
  let started = 0;
  const steps = await capture(() => check.all([['one', 'node', ['x']]], { run: () => { started++; return { status: 0, stdout: '', stderr: '' }; }, state: { ok: false, declared: false, why: `wrong repository root: ${COPY}` } }));
  assert.deepStrictEqual([steps.code, started], [1, 0]);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
