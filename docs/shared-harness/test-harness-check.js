/*
Status: COMPLETE
Purpose: Tests of harness-check.js (work order 109): a PASS of a step still prints the `TEMP:` line and every `WARNING` line of the runner. The steps are faked (no process starts).
Usage: node docs/shared-harness/test-harness-check.js
*/
'use strict';

const assert = require('assert');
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

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
