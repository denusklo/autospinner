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
  'RUN_TESTS PASS (fast)',
].join('\n');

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
  assert.match(text, /^PASS tests \(fast tier\) \(exit 0, [\d.]+ s\): RUN_TESTS PASS \(fast\)$/m);
  assert.match(text, /^TEMP: tests left 2 entries .*TEMP LEFT BEHIND: run-tests-abc123$/m);
  assert.match(text, /^WARNING 1 slow-tier file\(s\) without a recorded time/m);
  assert.match(text, /^WARNING temp root run-tests-abc123 of a\.py is still there/m);
  assert.match(text, /^EXTENDED big\.py: /m);
  assert.match(text, /^MACHINE: 12 %/m);
  assert.doesNotMatch(text, /some other line of no interest/);
  assert.match(text, /^HARNESS_CHECK PASS$/m);
});

test('a PASS of another step prints its WARNING lines only; a step without a warning prints one line', async () => {
  const run = () => ({ status: 0, stdout: 'TEMP: not a test step\nWARNING a validator warns\nOK done', stderr: '' });
  const { code, printed } = await capture(() => check.all([['shared validator', 'node', ['v']]], { run, ok: () => true }));
  assert.strictEqual(code, 0);
  assert.ok(printed.includes('WARNING a validator warns'));
  assert.ok(!printed.some(line => line.startsWith('TEMP:')), 'the TEMP line is a line of the test runner');
  const quiet = await capture(() => check.all([['shared validator', 'node', ['v']]], { run: () => ({ status: 0, stdout: 'OK done', stderr: '' }), ok: () => true }));
  assert.deepStrictEqual(quiet.printed.filter(line => !line.startsWith('PASS ') && line !== 'HARNESS_CHECK PASS'), []);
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

test('work order 135: in a declared root the run says that it is an early check; a step that platform-skips.json names for this platform is told and not started', async () => {
  const steps = [['shared validator', 'node', ['v.js']], ['codex harness validator', 'node', ['.codex/hooks/validate-harness.js']]];
  const started = [];
  const run = (command, args) => { started.push(args[0]); return { status: 0, stdout: 'fine', stderr: '' }; };
  const second = await capture(() => check.all(steps, { run, state: { ok: true, declared: true, why: '' }, platform: 'darwin' }));
  assert.strictEqual(second.code, 0);
  assert.deepStrictEqual(started, ['v.js']);
  assert.match(second.printed.join('\n'), /^ROOT .*declared on this machine \(second machine, early checks only\)$/m);
  assert.match(second.printed.join('\n'), /^PLATFORM SKIP codex harness validator: .*fixed root/m);
  assert.strictEqual(second.printed[second.printed.length - 1], 'HARNESS_CHECK PASS (second machine: an early check, NOT the merge check)');
  started.length = 0;
  const pc = await capture(() => check.all(steps, { run, state: { ok: true, declared: false, why: '' }, platform: 'win32' }));
  assert.deepStrictEqual([started, pc.printed[pc.printed.length - 1]], [['v.js', '.codex/hooks/validate-harness.js'], 'HARNESS_CHECK PASS'], 'on the PC every step runs and the last line is the one of before');
  started.length = 0;
  const refused = await capture(() => check.all(steps, { run, state: { ok: false, declared: false, why: 'wrong repository root: X (this machine has not declared it)' } }));
  assert.deepStrictEqual([refused.code, started], [1, []]);
  assert.match(refused.errors.join(''), /^HARNESS_CHECK FAIL wrong repository root: X \(this machine has not declared it\)/);
});

test('work order 135: a PASS of the test step still tells what did not run', async () => {
  const lines = ['SKIPPED TESTS: 2 of 9 tests in 1 file(s) did not run (a pass does not cover them), by reason:', 'SKIPPED TESTS   2 x no frames: a.py (2)', 'PLATFORM SKIP: 0 file(s) and 1 test(s) do not run on darwin', 'PLATFORM SKIP   a.js :: b: c',
    'RECORDINGS: 1 test(s) that ran', 'JSON: r.json', '  SKIP    0.1 s  exit 0   b.py'];
  const { printed } = await capture(() => check.all([['tests (full tier)', 'node', ['x']]], { run: () => ({ status: 0, stdout: [...lines, 'RUN_TESTS PASS (full, 3 tests did not run)'].join('\n'), stderr: '' }), ok: () => true }));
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
  const run = (command, args) => { calls.push([command, args]); return { status: 0, stdout: 'WARNING: a text of Gradle\nBUILD SUCCESSFUL in 9s', stderr: '' }; };
  const { code, printed } = await capture(() => withResults({ 'TEST-a.xml': suite(3, 1), 'TEST-b.xml': suite(2, 0), 'other.txt': suite(9, 0) }, results => check.android({ env: { JAVA_HOME: 'jdk' }, run, results })));
  assert.strictEqual(code, 0);
  assert.strictEqual(calls.length, 1);
  const [command, args] = calls[0];
  assert.match(command.replace(/\\/g, '/'), /^jdk\/bin\/java(\.exe)?$/);
  for (const word of ['--offline', '--no-daemon', 'testDebugUnitTest', 'assembleDebug']) assert.ok(args.includes(word), word);
  assert.ok(fs.existsSync(path.join(__dirname, '..', '..', args[args.indexOf('-classpath') + 1])), 'the wrapper is in the repository');
  assert.match(printed.join('\n'), /^ANDROID TESTS: 4 passed$/m);
  assert.strictEqual(printed[printed.length - 1], 'HARNESS_CHECK PASS');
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
    assert.ok(!result.printed.includes('HARNESS_CHECK PASS'), name);
  }
});

test('work order 121: no other option starts Gradle (the merge check needs no internet and no Android SDK)', () => {
  const source = fs.readFileSync(path.join(__dirname, 'harness-check.js'), 'utf8');
  const main = source.slice(source.indexOf('if (require.main === module)'));
  assert.strictEqual(main.split('android()').length - 1, 1);
  assert.match(main, /--android'\)\) code = android\(\);/);
  assert.doesNotMatch(JSON.stringify(check.VALIDATORS), /gradle/i);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
