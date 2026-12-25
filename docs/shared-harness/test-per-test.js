/*
Status: COMPLETE
Purpose: Tests of per-test.js and of its place in run-tests.js (work order 135, issue #86): what did not run is counted and named, a file without one test that ran is no PASS, a name of
         platform-skips.json that nobody reported is a failure, and the JSON holds enough to be judged on another machine. Made-up test files; no phone, no network.
Usage: node docs/shared-harness/test-per-test.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const perTest = require('./per-test.js');
const runner = require('./run-tests.js');

const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'per-test-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const tests = [];
const test = (name, fn) => tests.push([name, fn]);
const row = (name, status = 'ok', detail = '', missing = []) => [name, status, detail, missing];
const result = (base, rows, over = {}) => ({ file: base, base, code: 0, ms: 5, output: '', kind: 'unittest', tests: rows, missing: [], ...over });

test('the output lines of the test files give one row each: name, status, reason of a skip; a time at the end is cut off', () => {
  const output = ['ok   one (1.6 s)', 'not ok - two', 'PASS three (12 ms)', 'FAIL four', 'Error: x', '  ok   indented', 'okay no line', 'SKIP a: b :: the recording is not here', 'SKIP five', 'PASS: six', 'all 5 tests passed', 'ok - seven (of 7)'].join('\r\n');
  assert.deepStrictEqual(perTest.rowsFromOutput(output), [row('one'), row('two', 'fail'), row('three'), row('four', 'fail'), row('a: b', 'skip', 'the recording is not here'), row('five', 'skip'), row('six'), row('seven (of 7)')]);
});

test('the report of a Python file wins over its output; without one the output lines count and the looks of a plain script stay', () => {
  const file = path.join(SCRATCH, 'r.json');
  assert.deepStrictEqual(perTest.collect(path.join(SCRATCH, 'none.json'), 'PASS a'), { kind: 'lines', tests: [row('a')], missing: [], folders: {} });
  fs.writeFileSync(file, JSON.stringify({ kind: 'unittest', tests: [row('A.test_a')], missing: ['screenshots/x'], folders: { 'screenshots/y': 3 } }));
  assert.deepStrictEqual(perTest.collect(file, 'PASS a'), { kind: 'unittest', tests: [row('A.test_a')], missing: ['screenshots/x'], folders: { 'screenshots/y': 3 } });
  fs.writeFileSync(file, JSON.stringify({ kind: 'script', tests: [], missing: ['screenshots/x'], folders: {} }));
  assert.deepStrictEqual(perTest.collect(file, 'PASS a'), { kind: 'lines', tests: [row('a')], missing: ['screenshots/x'], folders: {} });
  fs.writeFileSync(file, '{"kind": "unit');
  assert.strictEqual(perTest.collect(file, '').tests.length, 0, 'half a report is no report');
});

test('skipped tests are counted by reason with their files; no line when every test ran', () => {
  assert.deepStrictEqual(perTest.skipLines([result('a.py', [row('A.a')])], []), []);
  const lines = perTest.skipLines([
    result('x/a.py', [row('A.a'), row('A.b', 'skip', 'no frames'), row('A.c', 'skip', 'no frames')]),
    result('b.py', [row('B.a', 'skip', 'no frames'), row('B.b', 'skip', 'no bash'), row('B.c', 'not-run', 'the run ended before this test')]),
  ], []);
  assert.deepStrictEqual(lines, [
    'SKIPPED TESTS: 5 of 6 tests in 2 file(s) did not run (a pass does not cover them), by reason:',
    'SKIPPED TESTS   3 x no frames: a.py (2), b.py (1)',
    'SKIPPED TESTS   1 x no bash: b.py (1)',
    'SKIPPED TESTS   1 x the run ended before this test: b.py (1)',
  ]);
});

test('the names of platform-skips.json are printed one by one with the reason, apart from the other skips', () => {
  const results = [result('p.js', [row('drive paths', 'skip', 'x'), row('fine')], { kind: 'lines' })];
  const open = perTest.applyPlatformRows(results, file => ({ tests: new Map(file === 'p.js' ? [['drive paths', 'Windows only: drive paths']] : []) }));
  assert.deepStrictEqual(open, []);
  assert.deepStrictEqual(perTest.skipLines(results, [{ file: 'h.js', why: 'platform', reason: 'the fixed root' }, { file: 'm.js', why: 'main folder', reason: 'other' }], 'darwin'), [
    'PLATFORM SKIP: 1 file(s) and 1 test(s) do not run on darwin, by name (docs/shared-harness/platform-skips.json):',
    'PLATFORM SKIP   h.js (whole file): the fixed root',
    'PLATFORM SKIP   p.js :: drive paths: Windows only: drive paths',
  ]);
});

test('one line tells how many tests ran without a recording that they looked for; a skipped test is not in it', () => {
  assert.strictEqual(perTest.recordingsLine([result('a.py', [row('A.a')]), result('b.py', [row('B.a', 'skip', 'no x', ['screenshots/x'])])]), '');
  const line = perTest.recordingsLine([result('a.py', [row('A.a', 'ok', '', ['screenshots/x', 'screenshots/y']), row('A.b', 'fail', '', ['screenshots/x'])]), result('b.py', [row('B.a')], { missing: ['datasets/z'] })]);
  assert.match(line, /^RECORDINGS: 2 test\(s\) that ran and 2 file\(s\) in all looked in vain for 3 recording\(s\)/);
});

test('a name of the list that the file did not report as skipped comes back: it ran, or it is gone; a name in another shard is found', () => {
  const list = file => ({ tests: new Map(file === 's.py' ? [['A.a', 'r'], ['A.b', 'r'], ['A.c', 'r']] : []) });
  const results = [result('s.py', [row('A.a', 'platform-skip')], { file: 's.py#1/2' }), result('s.py', [row('A.b', 'skip', 'own reason'), row('A.c')], { file: 's.py#2/2' }), result('t.py', [row('A.a')])];
  assert.deepStrictEqual(perTest.applyPlatformRows(results, list), [{ file: 's.py', name: 'A.c' }]);
  assert.strictEqual(results[2].tests[0][1], 'ok');
});

test('a file without one test that ran shows SKIP; the last line gives the number of tests that did not run; the exit code stays', () => {
  const none = result('a.py', [row('A.a', 'skip', 'no data'), row('A.b', 'platform-skip', 'paths')]);
  const some = result('b.py', [row('B.a', 'skip', 'no data'), row('B.b')]);
  assert.strictEqual(runner.statusOf(none), 'SKIP');
  assert.strictEqual(runner.statusOf(some), 'PASS');
  assert.strictEqual(runner.statusOf(result('c.py', [])), 'PASS', 'a file that names no tests');
  assert.strictEqual(runner.statusOf({ ...none, code: 1 }), 'FAIL');
  assert.match(runner.table([none, some], 1000, {}), /^SKIP +0\.0 s {2}exit 0 +a\.py$/m);
  assert.deepStrictEqual(runner.finalVerdict([none, some], { full: true, changedMode: false }), { code: 0, line: 'RUN_TESTS PASS (full, 3 tests did not run)' });
  assert.deepStrictEqual(runner.finalVerdict([result('c.py', [row('C.a')])], { full: true, changedMode: false }), { code: 0, line: 'RUN_TESTS PASS (full)' });
});

// ---- through the runner: a small repository with a copy of the runner ----------------------------------------------------------------
const LIST = { skips: [] };
function makeRepo(files, list = LIST) {
  const dir = fs.mkdtempSync(path.join(SCRATCH, 'repo-'));
  const shared = path.join(dir, 'docs', 'shared-harness');
  fs.mkdirSync(shared, { recursive: true });
  for (const name of ['run-tests.js', 'per-test.js', 'platform.js', 'py_report.py', 'shard_unittest.py', 'check_test_classes.py']) fs.copyFileSync(path.join(__dirname, name), path.join(shared, name));
  fs.writeFileSync(path.join(shared, 'platform-skips.json'), JSON.stringify(list));
  fs.writeFileSync(path.join(dir, 'verify.js'), "console.log('PASS verify');\n");
  fs.writeFileSync(path.join(dir, '.gitignore'), '__pycache__/\n*.json.out\n');
  for (const [name, text] of Object.entries(files)) fs.writeFileSync(path.join(dir, name), text);
  const git = (...args) => { const r = spawnSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' }); assert.strictEqual(r.status, 0, r.stderr); return r.stdout.trim(); };
  git('init', '-q', '-b', 'master');
  git('add', '-A');
  git('commit', '-q', '-m', 'base');
  const run = (...args) => { const r = spawnSync(process.execPath, [path.join(shared, 'run-tests.js'), '--full', '--jobs', '4', ...args], { cwd: dir, encoding: 'utf8', env: { ...process.env, RUN_TESTS_JSON: '' } }); return { code: r.status, out: r.stdout + r.stderr }; };
  return { dir, git, run };
}
const elsewhere = ['win32', 'darwin', 'linux'].filter(p => p !== process.platform);   // the entry leaves the test out on the machine that runs this test
const PYTHON = "import unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\n    def test_b(self): self.skipTest('no recording')\n    def test_c(self): raise RuntimeError('ran on the wrong platform')\nif __name__ == '__main__':\n    unittest.main()\n";
const ONLY = (file, name) => ({ file, test: name, runsOn: elsewhere, reason: 'made up for the test of the runner' });

test('a whole run: named and other skips, the JSON with commit and clean tree, the pass that names what did not run', () => {
  const repo = makeRepo({ 'test_a.py': PYTHON, 'test-b.js': "console.log('ok   b');\n", 'test-c.js': "throw new Error('ran on the wrong platform');\n" }, { skips: [ONLY('test_a.py', 'A.test_c'), ONLY('test-c.js', '(whole file)')] });
  const target = path.join(repo.dir, 'r.json.out');
  const { code, out } = repo.run('--json', target);
  assert.strictEqual(code, 0, out);
  assert.match(out, /^SKIPPED TESTS {3}1 x no recording: test_a\.py \(1\)$/m);
  assert.match(out, /^PLATFORM SKIP {3}test-c\.js \(whole file\): made up/m);
  assert.match(out, /^PLATFORM SKIP {3}test_a\.py :: A\.test_c: made up/m);
  assert.match(out, /^RUN_TESTS PASS \(full, 2 tests did not run\)$/m);
  const report = JSON.parse(fs.readFileSync(target, 'utf8'));
  assert.deepStrictEqual([report.schema, report.complete, report.clean, report.layout, report.tier, report.filter, report.exit, report.platform], [1, true, true, 'main folder', 'full', null, 0, process.platform]);
  assert.strictEqual(report.commit, repo.git('rev-parse', 'HEAD'));
  assert.deepStrictEqual(report.planned.sort(), ['test-b.js', 'test_a.py', 'verify.js']);
  assert.deepStrictEqual(report.notRun, [{ file: 'test-c.js', why: 'platform', reason: 'made up for the test of the runner' }]);
  assert.deepStrictEqual(report.files.find(f => f.file === 'test_a.py').tests.map(r => r.slice(0, 2)), [['A.test_a', 'ok'], ['A.test_b', 'skip'], ['A.test_c', 'platform-skip']]);
  // a second report never replaces the first; a folder gets a name of its own
  assert.deepStrictEqual([repo.run('--json', target)].map(r => [r.code, /exists already/.test(r.out), /files,/.test(r.out)]), [[2, true, false]], 'refused before the run');
  fs.writeFileSync(path.join(repo.dir, 'new.txt'), 'x');   // an untracked file: the tree is not the commit
  const again = repo.run('--only', 'test-b', '--json', SCRATCH);
  const file = /^JSON: (.+)$/m.exec(again.out)[1].trim();
  assert.match(path.basename(file), new RegExp(`^${report.commit.slice(0, 12)}-full-${process.platform}-\\d{8}-\\d{6}\\.json$`));
  const second = JSON.parse(fs.readFileSync(file, 'utf8'));
  assert.deepStrictEqual([second.clean, second.filter, second.files.length], [false, 'test-b', 1]);
  const names = [1, 2, 3].map(() => path.basename(perTest.writeReport(SCRATCH, { ...second, commit: 'b'.repeat(40) })));   // three reports of one second
  assert.deepStrictEqual(names.map(name => name.replace(/^b{12}-full-\w+-\d{8}-\d{6}/, '')), ['.json', '-2.json', '-3.json']);
});

test('a name of the list that its file does not report as skipped makes the run fail; a stale entry stops it before the first test, on every platform', () => {
  const deaf = makeRepo({ 'test-b.js': "console.log('ok   ' + 'one');\nconst names = ['one'];\n" }, { skips: [ONLY('test-b.js', 'one')] });   // it never asks platformSkip
  const ran = deaf.run();
  assert.strictEqual(ran.code, 1, ran.out);
  assert.match(ran.out, /test-b\.js :: one: named in docs\/shared-harness\/platform-skips\.json for this platform, but the file did not report it as skipped/);
  for (const [skip, message] of [[ONLY('test-gone.js', 'one'), /no such test file/], [{ ...ONLY('test-b.js', 'two'), runsOn: [process.platform] }, /no test with the exact name "two"/]]) {
    fs.writeFileSync(path.join(deaf.dir, 'docs', 'shared-harness', 'platform-skips.json'), JSON.stringify({ skips: [skip] }));
    const stopped = deaf.run();
    assert.strictEqual(stopped.code, 2, stopped.out);
    assert.match(stopped.out, /^RUN_TESTS ERROR: docs\/shared-harness\/platform-skips\.json:/m);
    assert.match(stopped.out, message);
    assert.doesNotMatch(stopped.out, /files,/, 'no test ran');
  }
});

test('a Python file that ends with 0 in the middle of its tests is no pass', () => {
  const repo = makeRepo({ 'test_a.py': "import os, unittest\nclass A(unittest.TestCase):\n    def test_a(self): os._exit(0)\n    def test_b(self): self.fail('never reached')\nif __name__ == '__main__':\n    unittest.main()\n" });
  const { code, out } = repo.run();
  assert.strictEqual(code, 1, out);
  assert.match(out, /exit 0, but the file ended before its report was written: not a pass/);
});

test('--skipped-on runs exactly the files that another platform leaves out, as a whole or in part; an unknown platform is refused', () => {
  const skip = (file, name) => ({ ...ONLY(file, name), runsOn: [process.platform] });
  const repo = makeRepo({ 'test_a.py': PYTHON.replace("raise RuntimeError('ran on the wrong platform')", 'pass'), 'test-b.js': "console.log('ok   b');\n", 'test-c.js': "console.log('ok   c');\n" }, { skips: [skip('test_a.py', 'A.test_c'), skip('test-c.js', '(whole file)')] });
  assert.deepStrictEqual(repo.run('--skipped-on', elsewhere[0], '--list').out.trim().split(/\r?\n/).sort(), ['test-c.js', 'test_a.py']);
  assert.strictEqual(repo.run('--skipped-on', process.platform, '--list').out.trim(), '');
  assert.strictEqual(repo.run('--skipped-on', 'mac').code, 2);
});

test('the environment of the runner does not reach what a test starts; the temp root of a child is a real path outside Windows', () => {
  const before = { ...process.env };
  try {
    Object.assign(process.env, { RUN_TESTS_JSON: 'a', RUN_TESTS_REPORT: 'b', RUN_TESTS_SKIPS: 'c' });
    const env = runner.testEnv(path.join(SCRATCH, 'root'));
    for (const name of ['RUN_TESTS_JSON', 'RUN_TESTS_REPORT', 'RUN_TESTS_SKIPS']) assert.ok(!(name in env), name);
    assert.strictEqual((env.PATH || env.Path || '').includes('posix-bin'), process.platform !== 'win32');
  } finally { for (const name of ['RUN_TESTS_JSON', 'RUN_TESTS_REPORT', 'RUN_TESTS_SKIPS']) if (name in before) process.env[name] = before[name]; else delete process.env[name]; }
  if (process.platform === 'win32') return;   // the temp folder is not a link there, and the path stays as it is
  const real = path.join(SCRATCH, 'real');
  const link = path.join(SCRATCH, 'link');
  fs.mkdirSync(real);
  fs.symlinkSync(real, link);
  return runner.runOne({ file: 'p.js', command: process.execPath, args: ['-e', 'console.log(process.env.TMPDIR)'] }, 120000, { priority: 0, tempBase: link }).then(r => {
    assert.strictEqual(path.dirname(r.output.trim()), real);
    assert.deepStrictEqual(fs.readdirSync(real), []);
  });
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
