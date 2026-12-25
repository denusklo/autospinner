/*
Status: COMPLETE
Purpose: Tests of py-report-ab.js (review of work order 135, M4; issue #86): the comparison "directly against through py_report.py" finds a file that the layer changes, the direct run
         is really without the layer (also for a shard), the slices stay under their budget, and a summary is INCOMPLETE as long as one Python job did not run. Made-up test files in a
         small repository with a copy of the runner; no phone, no network.
Usage: node docs/shared-harness/test-py-report-ab.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const ab = require('./py-report-ab.js');

const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'py-report-ab-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('the slices: the files in the order of their names, each slice under the budget by the recorded times; a file that is too long alone is in no slice and is named', () => {
  const timings = { 'a.py': 10, 'b.py': 30, 'c.py': 30, 'd.py#1/2': 80, 'e.py': 2 };
  const names = ['a.py', 'b.py', 'c.py', 'd.py#1/2', 'd.py#2/2', 'e.py', 'f.py'];   // d.py#2/2 and f.py have no time: 5 s each
  const one = ab.slices(names, timings, 150, 1);   // one file at a time: the sum of both runs
  assert.deepStrictEqual(one, { slices: [['a.py', 'b.py', 'c.py', 'd.py#2/2'], ['e.py', 'f.py']], long: ['d.py#1/2'] });   // 20 + 60 + 60 + 10 = 150 s, then the next file would be over
  const two = ab.slices(names, timings, 150, 2);   // two files at the same time: half the sum, but never under the longest file
  assert.deepStrictEqual(two, { slices: [['a.py', 'b.py', 'c.py', 'd.py#2/2', 'e.py', 'f.py']], long: ['d.py#1/2'] });
  assert.deepStrictEqual(ab.slices(names, timings, 60, 2), { slices: [['a.py', 'b.py'], ['c.py', 'd.py#2/2', 'e.py', 'f.py']], long: ['d.py#1/2'] });
  for (const [budget, parallel] of [[150, 1], [150, 2], [60, 2], [25, 3]]) {
    const { slices, long } = ab.slices(names, timings, budget, parallel);
    assert.deepStrictEqual([...slices.flat(), ...long].sort(), [...names].sort(), 'every job is in exactly one slice or is named as long');
    const cost = name => 2 * (timings[name] === undefined ? 5 : timings[name]);
    for (const slice of slices) assert.ok(Math.max(slice.reduce((sum, name) => sum + cost(name), 0) / parallel, ...slice.map(cost)) <= budget, `${budget} s, ${parallel}: ${slice.join()}`);
  }
});

const run = (code, output, over = {}) => ({ code, output, kind: 'unittest', tests: [], ...over });
const OK3 = '...\n----\nRan 3 tests in 0.012s\n\nOK (skipped=1)\n';
const rows = n => Array.from({ length: n }, (_, i) => [`A.test_${i}`, 'ok', '', []]);

test('a job is different when the exit code, the summary lines of unittest or the number of tests in the report do not fit; the time of a run is no difference', () => {
  assert.strictEqual(ab.difference(run(0, OK3, { kind: 'lines' }), run(0, OK3.replace('0.012s', '9.5s'), { tests: rows(3) })), '');
  assert.strictEqual(ab.difference(run(1, 'Ran 3 tests in 1s\n\nFAILED (failures=1)\n', { kind: 'lines' }), run(1, 'Ran 3 tests in 2s\n\nFAILED (failures=1)\n', { tests: rows(3) })), '', 'a test that fails in both runs in the same way');
  assert.strictEqual(ab.difference(run(0, 'PASS all\n', { kind: 'lines' }), run(0, 'PASS all\n', { kind: 'lines' })), '', 'a plain script without unittest');
  for (const [direct, layer, message] of [
    [run(0, OK3), run(1, OK3.replace('OK (skipped=1)', 'FAILED (errors=1)'), { tests: rows(3) }), /^directly exit 0 \[Ran 3 tests \| OK \(skipped=1\)\]; through py_report\.py exit 1 \[Ran 3 tests \| FAILED \(errors=1\)\]$/],
    [run(0, OK3), run(0, OK3.replace('Ran 3', 'Ran 2'), { tests: rows(2) }), /directly exit 0 \[Ran 3 tests .*through py_report\.py exit 0 \[Ran 2 tests/],
    [run(0, OK3), run(0, OK3.replace('skipped=1', 'skipped=2'), { tests: rows(3) }), /OK \(skipped=1\).*OK \(skipped=2\)/],
    [run(0, OK3), run(70, OK3, { tests: rows(3) }), /directly exit 0 .* through py_report\.py exit 70/],
    [run(0, OK3), run(0, OK3, { tests: rows(2) }), /^unittest ran 3 tests, the report of py_report\.py holds 2$/],
    [run(0, OK3), run(0, OK3, { tests: [] }), /^unittest ran 3 tests, the report of py_report\.py holds 0$/],
  ]) assert.match(ab.difference(direct, layer), message);
});

const line = (files, over = {}) => ({ commit: 'a'.repeat(40), clean: true, platform: 'win32', files: files.map(file => (typeof file === 'string' ? { file, different: '' } : file)), ...over });

test('the verdict over the result lines: PASS only when every Python job ran and none differs; a job that did not run, two commits, two platforms or a tree that was not clean are INCOMPLETE', () => {
  const wanted = ['a.py', 'b.py#1/2', 'b.py#2/2'];
  assert.deepStrictEqual(ab.verdict([line(['a.py']), line(['b.py#1/2', 'b.py#2/2'])], wanted), { code: 0, line: 'PY_REPORT_AB PASS: 3 Python jobs, each run directly and through py_report.py on win32, commit aaaaaaaaaaaa: 0 different' });
  assert.strictEqual(ab.verdict([line(['a.py', 'b.py#1/2', { file: 'b.py#2/2', different: '', noComparison: 'a run reached its time limit' }]), line(['b.py#2/2'])], wanted).code, 0, 'a job without a comparison counts when a later run compared it');
  for (const [lines, code, message] of [
    [[], 3, /^PY_REPORT_AB INCOMPLETE: no result line$/],
    [[line(['a.py']), line(['b.py#1/2'])], 3, /^PY_REPORT_AB INCOMPLETE: 1 of 3 Python job\(s\) did not run on win32, commit aaaaaaaaaaaa, first b\.py#2\/2; 0 of the 2 that ran differ$/],
    [[line(wanted), line(['a.py'], { commit: 'b'.repeat(40) })], 3, /the lines hold 2 values of commit/],
    [[line(wanted), line(['a.py'], { platform: 'darwin' })], 3, /the lines hold 2 values of platform/],
    [[line(wanted, { clean: false })], 3, /a tree that was not clean/],
    [[line(wanted, { commit: '' })], 3, /name no commit/],
    [[line(['a.py', { file: 'b.py#1/2', different: 'directly exit 0 [x]; through py_report.py exit 1 [y]' }])], 1, /^PY_REPORT_AB FAIL: 1 of 2 Python job\(s\) differ on win32, commit aaaaaaaaaaaa, first b\.py#1\/2: directly exit 0/],
    [[line(wanted), line([{ file: 'a.py', different: 'x' }])], 1, /^PY_REPORT_AB FAIL: 1 of 3/],   // a second run of a job that differs is not covered by the first
    [[line(['a.py', 'b.py#1/2', { file: 'b.py#2/2', different: '', noComparison: 'a run reached its time limit' }])], 3, /^PY_REPORT_AB INCOMPLETE: 1 of 3 Python job\(s\) did not run on win32, commit aaaaaaaaaaaa, first b\.py#2\/2/],   // a time limit compared nothing
  ]) {
    const verdict = ab.verdict(lines, wanted);
    assert.strictEqual(verdict.code, code, verdict.line);
    assert.match(verdict.line, message);
    assert.doesNotMatch(verdict.line, /PASS/);
  }
});

test('both runs of a job go through the runner one after the other: the direct one is marked and starts the file itself, a shard keeps its command; a time limit is no comparison', async () => {
  const calls = [];
  let active = 0;
  const runOne = async job => { calls.push(job); assert.strictEqual(++active, 1, 'never two runs at the same time with one worker'); await new Promise(resolve => setTimeout(resolve, 5)); active--; return { ...run(0, OK3, { tests: rows(3) }), timedOut: job.file === 'slow.py' && !job.direct, ms: 5 }; };
  const jobs = [{ file: 'a.py', base: 'a.py', command: 'python', args: ['-B', 'docs/shared-harness/py_report.py', 'a.py'] }, { file: 'b.py#1/2', base: 'b.py', command: 'python', args: ['-B', 'docs/shared-harness/shard_unittest.py', 'b.py', '0', '2'] },
    { file: 'slow.py', base: 'slow.py', command: 'python', args: ['-B', 'docs/shared-harness/py_report.py', 'slow.py'] }];
  const log = console.log;
  console.log = () => {};
  let out;
  try { out = await ab.compareJobs(jobs, 1, { runOne }); } finally { console.log = log; }
  assert.deepStrictEqual(calls.map(job => [job.file, Boolean(job.direct), job.args.join(' ')]), [
    ['a.py', true, '-B a.py'], ['a.py', false, '-B docs/shared-harness/py_report.py a.py'],
    ['b.py#1/2', true, '-B docs/shared-harness/shard_unittest.py b.py 0 2'], ['b.py#1/2', false, '-B docs/shared-harness/shard_unittest.py b.py 0 2'],
    ['slow.py', true, '-B slow.py'], ['slow.py', false, '-B docs/shared-harness/py_report.py slow.py'],
  ]);
  assert.deepStrictEqual(out.map(f => [f.file, f.different, f.noComparison, f.tests]), [['a.py', '', undefined, 3], ['b.py#1/2', '', undefined, 3], ['slow.py', '', 'a run reached its time limit (directly: no, through py_report.py: yes)', 3]]);
});

// ---- the real program on a small repository ---------------------------------------------------------------------------------------------
// test_probe.py and test_shard.py pass only WITHOUT the layer: they look at os.stat, which py_report.py replaces. So they show two things: the direct run (also of a shard) is really
// without the layer, and a file that the layer changes is found.
const PLAIN = "import unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\n    def test_b(self): self.skipTest('no recording')\nif __name__ == '__main__':\n    unittest.main()\n";
const PROBE = "import os, unittest\nclass P(unittest.TestCase):\n    def test_a(self): self.assertEqual(type(os.stat).__name__, 'builtin_function_or_method')\n    def test_b(self): self.assertEqual(type(os.stat).__name__, 'builtin_function_or_method')\nif __name__ == '__main__':\n    unittest.main()\n";
function makeRepo() {
  const dir = fs.mkdtempSync(path.join(SCRATCH, 'repo-'));
  const shared = path.join(dir, 'docs', 'shared-harness');
  fs.mkdirSync(shared, { recursive: true });
  for (const name of ['py-report-ab.js', 'run-tests.js', 'per-test.js', 'platform.js', 'tier-names.js', 'py_report.py', 'shard_unittest.py']) fs.copyFileSync(path.join(__dirname, name), path.join(shared, name));
  fs.writeFileSync(path.join(shared, 'platform-skips.json'), '{"skips": []}');
  fs.writeFileSync(path.join(shared, 'test-tiers.json'), JSON.stringify({ slow: [], skip: [], shards: { 'test_shard.py': 2 } }));
  fs.writeFileSync(path.join(shared, 'test-timings.json'), JSON.stringify({ 'test_plain.py': 1, 'test_probe.py': 1, 'test_shard.py#1/2': 1, 'test_shard.py#2/2': 100 }));
  fs.writeFileSync(path.join(dir, 'verify.js'), "console.log('PASS verify');\n");
  fs.writeFileSync(path.join(dir, '.gitignore'), '__pycache__/\n*.out\n');
  for (const [name, text] of Object.entries({ 'test_plain.py': PLAIN, 'test_probe.py': PROBE, 'test_shard.py': PROBE.replace('class P', 'class S'), 'test-other.js': "console.log('ok   js');\n" })) fs.writeFileSync(path.join(dir, name), text);
  const git = (...args) => { const r = spawnSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' }); assert.strictEqual(r.status, 0, r.stderr); return r.stdout.trim(); };
  git('init', '-q', '-b', 'master');
  git('add', '-A');
  git('commit', '-q', '-m', 'base');
  const run = (...args) => { const r = spawnSync(process.execPath, [path.join(shared, 'py-report-ab.js'), ...args], { cwd: dir, encoding: 'utf8', env: { ...process.env, RUN_TESTS_JSON: '' } }); return { code: r.status, out: r.stdout + r.stderr }; };
  return { dir, git, run };
}
const last = out => out.trim().split(/\r?\n/).pop();

test('the real program: a file that the layer changes is DIFFERENT (exit 1), also as a shard; the direct run is without the layer; a part alone is no verdict, and the summary asks for every job', () => {
  const repo = makeRepo();
  const plan = repo.run('--plan', '--budget', '150');
  assert.strictEqual(plan.code, 0, plan.out);
  assert.match(plan.out, /^slice 1\/1: 3 job\(s\): test_plain\.py, test_probe\.py, test_shard\.py#1\/2$/m);
  assert.match(plan.out, /^LONG \(its two runs alone take longer than 150 s by the recorded time; in no slice\): test_shard\.py#2\/2$/m);
  assert.match(last(plan.out), /^4 Python jobs: 1 slice\(s\) under 150 s at --jobs 2, 1 LONG job\(s\)$/, 'the JavaScript files are not in it');
  const all = repo.run();
  assert.strictEqual(all.code, 1, all.out);
  assert.match(all.out, /^same {6}test_plain\.py \(exit 0, 2 tests\)$/m);
  for (const name of ['test_probe\\.py', 'test_shard\\.py#1\\/2', 'test_shard\\.py#2\\/2']) assert.match(all.out, new RegExp(`^DIFFERENT ${name}: directly exit 0 \\[Ran \\d tests? \\| OK\\]; through py_report\\.py exit 1 \\[Ran \\d tests? \\| FAILED \\(failures=\\d\\)\\]$`, 'm'), name);
  assert.match(last(all.out), /^PY_REPORT_AB FAIL: 3 of 4 Python job\(s\) differ on \w+, commit \w{12}, first test_probe\.py: directly exit 0/);
  const out = path.join(repo.dir, 'lines.out');
  const part = repo.run('--only', 'test_plain', '--out', out);
  assert.strictEqual(part.code, 0, part.out);
  assert.match(last(part.out), /^PY_REPORT_AB PART \(all, only test_plain\): 0 different; the verdict over all jobs: --summary /);
  const summary = repo.run('--summary', out);
  assert.strictEqual(summary.code, 3, summary.out);
  assert.match(last(summary.out), /^PY_REPORT_AB INCOMPLETE: 3 of 4 Python job\(s\) did not run on \w+, commit \w{12}, first test_probe\.py; 0 of the 1 that ran differ$/);
  for (const bad of [['--slice', '1'], ['--slice', '2', '--out', out], ['--nonsense'], ['stray'], ['--jobs', '0'], ['--summary', path.join(repo.dir, 'none.out')]]) assert.notStrictEqual(repo.run(...bad).code, 0, bad.join(' '));
  assert.strictEqual(fs.readFileSync(out, 'utf8').trim().split(/\r?\n/).length, 1, 'a refused call writes no line');
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
