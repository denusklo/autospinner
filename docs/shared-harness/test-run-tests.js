/*
Status: COMPLETE
Purpose: Tests of run-tests.js (work order 78): job default, priority of the child processes, per-file limits, timeout classes
(SLOW (machine busy) against TIME against FAIL), and the --changed selection on a temporary repository. No phone, no network.
Usage: node docs/shared-harness/test-run-tests.js
Work order 99 adds: the timeout cleanup of the own process tree (issue #69) and the check for a test class after unittest.main().
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const runner = require('./run-tests.js');

const BELOW = os.constants.priority.PRIORITY_BELOW_NORMAL;
const NODE = process.execPath;
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('default jobs: logical CPUs minus 2, at least 1; env and --jobs override', () => {
  assert.strictEqual(runner.defaultJobs(16, {}), 14);
  assert.strictEqual(runner.defaultJobs(8, {}), 6);
  assert.strictEqual(runner.defaultJobs(3, {}), 1);
  assert.strictEqual(runner.defaultJobs(2, {}), 1);
  assert.strictEqual(runner.defaultJobs(1, {}), 1);
  assert.strictEqual(runner.defaultJobs(16, { RUN_TESTS_JOBS: '5' }), 5);
  assert.strictEqual(runner.defaultJobs(16, { RUN_TESTS_JOBS: '5' }, '3'), 3);
  assert.strictEqual(runner.defaultJobs(16, { RUN_TESTS_JOBS: 'x' }), 14);
});

test('priority level: below normal by default, off with the env switch or the flag', () => {
  assert.strictEqual(runner.priorityLevel({}, []), BELOW);
  assert.strictEqual(runner.priorityLevel({ RUN_TESTS_PRIORITY: 'normal' }, []), null);
  assert.strictEqual(runner.priorityLevel({ RUN_TESTS_PRIORITY: 'NORMAL' }, []), null);
  assert.strictEqual(runner.priorityLevel({}, ['--normal-priority']), null);
  assert.strictEqual(runner.priorityLevel({ RUN_TESTS_PRIORITY: 'other' }, []), BELOW);
});

const PRINT_PRIORITY = "setTimeout(() => console.log('P=' + require('os').getPriority()), 400)";
const PRINT_GRANDCHILD_PRIORITY = "const { execFileSync } = require('child_process'); setTimeout(() => console.log('G=' + execFileSync(process.execPath, ['-e', 'setTimeout(()=>console.log(require(\"os\").getPriority()),200)']).toString().trim()), 400)";

test('priority flag reaches the child process and its own children', async () => {
  const low = await runner.runOne({ file: 'p', command: NODE, args: ['-e', PRINT_PRIORITY] }, 120000, { priority: BELOW });
  assert.strictEqual(low.code, 0);
  assert.match(low.output, new RegExp(`P=${BELOW}\\b`));
  const lowGrand = await runner.runOne({ file: 'g', command: NODE, args: ['-e', PRINT_GRANDCHILD_PRIORITY] }, 120000, { priority: BELOW });
  assert.match(lowGrand.output, new RegExp(`G=${BELOW}\\b`), lowGrand.output);
});

test('without the flag the child keeps the priority of the runner', async () => {
  const mine = os.getPriority(process.pid);
  const normal = await runner.runOne({ file: 'p', command: NODE, args: ['-e', PRINT_PRIORITY] }, 120000, { priority: null });
  assert.match(normal.output, new RegExp(`P=${mine}\\b`));
});

test('a failure caused by a time limit inside the test is retried; other failures are not', () => {
  const mk = (code, output, extra = {}) => ({ code, output, ...extra });
  assert.ok(runner.retryable(mk(1, 'Traceback...' + String.fromCharCode(10) + 'subprocess.TimeoutExpired: Command timed out after 120 seconds')));
  assert.ok(runner.retryable(mk(124, 'x', { timedOut: true })));
  assert.ok(!runner.retryable(mk(1, 'AssertionError: 3 != 4')));
  assert.ok(!runner.retryable(mk(0, 'timed out (a passing file)')));
});

test('per-file limit follows the measured time; a fixed limit wins', () => {
  const timings = { fast: 0.2, mid: 10, long: 96.5, huge: 500 };
  assert.strictEqual(runner.fileLimitSec('unknown', timings, 0), 180);
  assert.strictEqual(runner.fileLimitSec('fast', timings, 0), 120);
  assert.strictEqual(runner.fileLimitSec('mid', timings, 0), 120);
  assert.strictEqual(runner.fileLimitSec('long', timings, 0), 639);
  assert.strictEqual(runner.fileLimitSec('huge', timings, 0), 900);
  assert.strictEqual(runner.fileLimitSec('fast', timings, 7), 7);
});

test('work order 102: a slow-tier job without a recorded time is named; recorded, fast and unknown-tier jobs are not', () => {
  const tiers = { slow: ['slow.py', 'sharded.py'], shards: { 'sharded.py': 2 } };
  const jobs = [
    { file: 'slow.py', base: 'slow.py' }, { file: 'timed.py', base: 'timed.py' }, { file: 'quick.py', base: 'quick.py' },
    { file: 'sharded.py#1/2', base: 'sharded.py' }, { file: 'sharded.py#2/2', base: 'sharded.py' },
  ];
  const timings = { 'sharded.py#1/2': 40, 'timed.py': 3 };
  assert.deepStrictEqual(runner.missingTimings(jobs, tiers, timings), ['slow.py', 'sharded.py#2/2']);
  assert.deepStrictEqual(runner.missingTimings(jobs, tiers, { ...timings, 'slow.py': 9, 'sharded.py#2/2': 0.3 }), []);
  const source = fs.readFileSync(path.join(__dirname, 'run-tests.js'), 'utf8');
  assert.match(source, /console\.log\(`WARNING \$\{gaps\.length\} slow-tier file/);
});

function tempDir(prefix) { return fs.mkdtempSync(path.join(os.tmpdir(), prefix)); }

test('timeout classes: busy machine = SLOW (green), real hang = TIME, error exit = FAIL', async () => {
  const dir = tempDir('rt-timeout-');
  const marker = path.join(dir, 'marker');
  const slowOnce = `const fs=require('fs');if(fs.existsSync(${JSON.stringify(marker)}))process.exit(0);fs.writeFileSync(${JSON.stringify(marker)},'1');setTimeout(()=>{},30000)`;
  const jobs = [
    { file: 'busy', command: NODE, args: ['-e', slowOnce] },
    { file: 'hang', command: NODE, args: ['-e', 'setTimeout(()=>{},30000)'] },
    { file: 'broken', command: NODE, args: ['-e', 'process.exit(3)'] },
    { file: 'fine', command: NODE, args: ['-e', 'process.exit(0)'] },
  ];
  // Normal priority here (the classes are tested, not the priority) so that a busy machine does not starve node's start-up.
  // Only the two files that must time out have a short limit; node start-up on a busy machine must not decide the other results.
  const limitOf = job => (job.file === 'hang' ? 3 : job.file === 'busy' ? 8 : 120);
  const results = await runner.runAll(jobs, 4, limitOf, { priority: 0 });
  assert.ok(results.find(r => r.file === 'busy').timedOut, 'first run of the busy file times out');
  await runner.retryTimeouts(results, limitOf, { priority: 0 });
  const by = Object.fromEntries(results.map(r => [r.file, r]));
  assert.strictEqual(runner.statusOf(by.busy), 'SLOW');
  assert.strictEqual(by.busy.code, 0);
  assert.strictEqual(runner.statusOf(by.hang), 'TIME');
  assert.notStrictEqual(by.hang.code, 0);
  assert.strictEqual(runner.statusOf(by.broken), 'FAIL');
  assert.strictEqual(by.broken.code, 3);
  assert.ok(!by.broken.timedOut && !by.broken.firstMs, 'an error exit is never retried');
  assert.strictEqual(runner.statusOf(by.fine), 'PASS');
  const text = runner.table(results, 5000, {});
  assert.match(text, /SLOW .*busy.*SLOW \(machine busy\)/);
  assert.match(text, /TIME .*hang/);
  assert.match(text, /FAIL .*broken/);
  assert.match(text, /SLOW \(machine busy\): 1 file\(s\)/);
  fs.rmSync(dir, { recursive: true, force: true });
});

// ---- Work order 99 (issue #69): a timeout ends the process tree of the runner's own child, never a process by image name ----------------------
const alive = pid => { try { process.kill(pid, 0); return true; } catch (error) { return error.code === 'EPERM'; } };
async function waitUntil(condition, limitMs = 15000) {   // waits for a state, not for a time: the loop ends as soon as the condition is true
  const end = Date.now() + limitMs;
  while (Date.now() < end) { if (condition()) return true; await new Promise(resolve => setTimeout(resolve, 100)); }
  return condition();
}

test('issue 69: a timeout ends the hanging child AND its grandchild by process ID; an unrelated process of the same image survives', async () => {
  const dir = tempDir('rt-kill-');
  const pidFile = path.join(dir, 'grandchild.pid');
  // detached: libuv puts a plain child in a job object of its parent that ends it when the parent dies; a Python child or a detached one is not (it is what leaks).
  const grandchild = "setTimeout(() => {}, 120000)";
  const hang = `const fs = require('fs'); const { spawn } = require('child_process');`
    + ` const g = spawn(process.execPath, ['-e', ${JSON.stringify(grandchild)}], { stdio: 'ignore', detached: true });`
    + ` fs.writeFileSync(${JSON.stringify(pidFile)}, String(g.pid)); setTimeout(() => {}, 120000);`;
  // An unrelated process with the SAME image name as the hanging child, started by this test and not by the runner.
  const bystander = require('child_process').spawn(NODE, ['-e', 'setTimeout(() => {}, 120000)'], { stdio: 'ignore' });
  let childPid = null;
  let grandchildPid = null;
  try {
    assert.ok(bystander.pid, 'the bystander started');
    const printed = [];
    const log = console.log;
    console.log = (...args) => { printed.push(args.join(' ')); };   // the runner prints a TIMEOUT line: catch it
    let result;
    try { result = await runner.runOne({ file: 'hang-tree', command: NODE, args: ['-e', hang] }, 15000, { priority: 0 }); } finally { console.log = log; }
    assert.ok(result.timedOut, 'the file timed out');
    assert.ok(fs.existsSync(pidFile), 'the child started its grandchild before the limit; if not, the limit timed out on a busy machine: run again (the retry rule treats this text as a time limit inside the test)');
    grandchildPid = Number(fs.readFileSync(pidFile, 'utf8'));
    childPid = Number((/PID (\d+)/.exec(result.killNote) || [])[1]);
    assert.ok(grandchildPid > 0 && childPid > 0 && childPid !== grandchildPid, `pids ${childPid} ${grandchildPid}`);
    assert.ok(await waitUntil(() => !alive(childPid)), 'the hanging child is gone');
    assert.ok(await waitUntil(() => !alive(grandchildPid)), 'its grandchild is gone');
    assert.ok(alive(bystander.pid), 'the unrelated process of the same image name is still alive');
    // The runner says what it did, in its output line and in the result.
    assert.match(result.killNote, /process tree of its own child/);
    assert.match(result.killNote, /no process was ended by (image )?name/);
    assert.match(result.output, /RUN_TESTS: ended the process (tree|group) of its own child/);
    assert.ok(printed.some(line => /^TIMEOUT hang-tree: .*its own child/.test(line)), printed.join('|'));
    assert.match(runner.table([result], 1000, {}), /\[timeout: ended the process tree of its own child/);
  } finally {
    // Only processes that this test started, by their own process ID.
    for (const pid of [bystander.pid, grandchildPid, childPid]) if (pid && alive(pid)) { try { process.kill(pid); } catch (_) { /* gone */ } }
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('review 99: a child that has ended is never killed by its number; a detached descendant that holds the pipe does not hold the result', async () => {
  const dir = tempDir('rt-stale-');
  const pidFile = path.join(dir, 'grandchild.pid');
  // the child starts a detached grandchild that keeps stdout open (inherit) for 60 s, writes its PID and EXITS at once: close never comes by itself
  const script = `const fs = require('fs'); const { spawn } = require('child_process');`
    + ` const g = spawn(process.execPath, ['-e', 'setTimeout(() => {}, 60000)'], { stdio: ['ignore', 'inherit', 'inherit'], detached: true });`
    + ` fs.writeFileSync(${JSON.stringify(pidFile)}, String(g.pid)); g.unref(); process.exit(0);`;
  let grandchildPid = null;
  try {
    const log = console.log;
    const printed = [];
    console.log = (...args) => { printed.push(args.join(' ')); };
    let result;
    try { result = await runner.runOne({ file: 'stale-pid', command: NODE, args: ['-e', script] }, 10000, { priority: 0 }); } finally { console.log = log; }
    assert.ok(fs.existsSync(pidFile), 'the child did not start its grandchild before the limit (the limit timed out on a busy machine: run again)');
    grandchildPid = Number(fs.readFileSync(pidFile, 'utf8'));
    assert.ok(alive(grandchildPid), 'the result came while the descendant still lives: the run did not wait for it (and did not kill it by the number of the dead child)');
    assert.ok(result.timedOut && result.code === 124);
    assert.match(result.killNote, /had already ended/);
    assert.match(result.killNote, /NO kill was sent to that number/);
    assert.doesNotMatch(result.killNote, /ended the process tree/);
    assert.ok(printed.some(line => /^TIMEOUT stale-pid: .*NO kill was sent/.test(line)), printed.join('|'));
  } finally {
    if (grandchildPid && alive(grandchildPid)) { try { process.kill(grandchildPid); } catch (_) { /* gone */ } }   // the PID that this test started, nothing else
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('issue 69: the runner and its tests never end a process by image name or by a pattern', () => {
  const source = fs.readFileSync(path.join(__dirname, 'run-tests.js'), 'utf8');
  const code = source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^[ \t]*\/\/.*$/gm, '');
  assert.doesNotMatch(code, /\/IM\b/i, 'no taskkill /IM');
  assert.doesNotMatch(code, /\b(pkill|killall)\b/i);
  assert.doesNotMatch(code, /Stop-Process/i);
  assert.doesNotMatch(code, /\bwmic\b/i);
  assert.match(code, /'\/PID'/, 'taskkill takes a process ID');
});

test('part D: the runner stops with exit 2 and names file and line when a test class starts after unittest.main()', () => {
  const dir = tempDir('rt-classes-');
  const shared = path.join(dir, 'docs', 'shared-harness');
  fs.mkdirSync(shared, { recursive: true });
  for (const name of ['run-tests.js', 'check_test_classes.py']) fs.copyFileSync(path.join(__dirname, name), path.join(shared, name));
  const late = 'import unittest\n\nclass A(unittest.TestCase):\n    def test_a(self):\n        pass\n\nif __name__ == "__main__":\n    unittest.main()\n\nclass B(unittest.TestCase):\n    def test_b(self):\n        pass\n';
  const ok = 'import unittest\n\nclass A(unittest.TestCase):\n    def test_a(self):\n        pass\n\nif __name__ == "__main__":\n    unittest.main()\n';
  try {
    fs.writeFileSync(path.join(dir, 'test_late.py'), late);
    const bad = spawnSync(NODE, [path.join(shared, 'run-tests.js'), '--list'], { cwd: dir, encoding: 'utf8' });
    assert.strictEqual(bad.status, 2, bad.stdout + bad.stderr);
    assert.match(bad.stderr, /^RUN_TESTS ERROR: .*never runs/m);
    assert.match(bad.stderr, /test_late\.py:10: test class B starts after unittest\.main\(\) at line 8/);
    fs.writeFileSync(path.join(dir, 'test_late.py'), ok);
    const good = spawnSync(NODE, [path.join(shared, 'run-tests.js'), '--list'], { cwd: dir, encoding: 'utf8' });
    assert.strictEqual(good.status, 0, good.stdout + good.stderr);
    assert.match(good.stdout, /test_late\.py/);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
  assert.strictEqual(runner.checkTestClasses(), '', 'this repository has no such class');
});

// ---- --changed on a temporary repository --------------------------------------------------------------------------------------------
function git(dir, ...args) {
  const r = spawnSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, `git ${args.join(' ')}: ${r.stderr}`);
  return r.stdout;
}
function put(dir, rel, text) {
  const file = path.join(dir, rel);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
}

function makeRepo() {
  const dir = tempDir('rt-changed-');
  git(dir, 'init', '-q', '-b', 'master');
  put(dir, 'lib/lib.js', 'module.exports = 1;\n');
  put(dir, 'lib/deep.js', 'module.exports = 2;\n');
  put(dir, 'lib/mid.js', "module.exports = require('./deep');\n");
  put(dir, 'test-a.js', "const lib = require('./lib/lib');\n");
  put(dir, 'test-b.js', "const fs = require('fs'); const path = require('path');\nfs.readFileSync(path.join(__dirname, 'fixtures', 'b.txt'));\n");
  put(dir, 'fixtures/b.txt', 'b\n');
  put(dir, 'test-c.js', "// uses lib.js? no: only a comment.\n/* also deep.js in a block comment */\nconsole.log('c');\n");
  put(dir, 'test_d.py', 'import helper\nfrom pkg.mod import thing\n');
  put(dir, 'helper.py', 'X = 1\n');
  put(dir, 'pkg/mod.py', 'thing = 1\n');
  put(dir, 'test-e.js', "require('child_process').spawnSync('node', ['tools/run.js']);\n");
  put(dir, 'tools/run.js', "console.log('run');\n");
  put(dir, 'test-f.js', "require('fs').readdirSync(require('path').join(__dirname, 'data'));\n");
  put(dir, 'data/one.txt', '1\n');
  put(dir, 'test-g.js', "require('./lib/mid');\n");
  put(dir, 'test_h.py', '"""Docstring: talks about "helper.py" and "fixtures/b.txt"."""' + String.fromCharCode(10) + '# comment: "tools/run.js"' + String.fromCharCode(10) + 'X = 1' + String.fromCharCode(10));
  put(dir, 'test-i.js', "require('fs').readFileSync(require('path').join(__dirname, 'sheet.png'));\n");
  put(dir, 'sheet.png', 'png\n');
  put(dir, 'sheet.json', '{}\n');
  put(dir, 'odd/loaded-by-computed-name.json', '{}\n');
  put(dir, 'docs/readme.md', 'text\n');
  put(dir, 'requirements.txt', 'numpy\n');
  git(dir, 'add', '-A');
  git(dir, 'commit', '-q', '-m', 'base');
  return dir;
}

const TESTS = ['test-a.js', 'test-b.js', 'test-c.js', 'test_d.py', 'test-e.js', 'test-f.js', 'test-g.js', 'test_h.py', 'test-i.js'];
const picked = (dir, changed, options = {}) => runner.selectChanged(dir, TESTS, changed, options).selected.map(s => s.file).sort();

test('changedFiles: committed since the merge base, working tree, untracked, deleted', () => {
  const dir = makeRepo();
  git(dir, 'checkout', '-q', '-b', 'work');
  put(dir, 'lib/lib.js', 'module.exports = 11;\n');
  git(dir, 'commit', '-q', '-am', 'change lib');
  put(dir, 'helper.py', 'X = 2\n');                  // working tree
  put(dir, 'data/two.txt', '2\n');                    // untracked
  fs.rmSync(path.join(dir, 'fixtures/b.txt'));        // deleted
  assert.deepStrictEqual(runner.changedFiles(dir, 'master'), ['data/two.txt', 'fixtures/b.txt', 'helper.py', 'lib/lib.js']);
  assert.deepStrictEqual(runner.changedFiles(dir, 'HEAD'), ['data/two.txt', 'fixtures/b.txt', 'helper.py']);
  assert.throws(() => runner.changedFiles(dir, 'no-such-ref'), /no-such-ref/);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('selection: require, transitive require, python import, fixture, folder, subprocess script', () => {
  const dir = makeRepo();
  assert.deepStrictEqual(picked(dir, ['lib/lib.js']), ['test-a.js']);
  assert.deepStrictEqual(picked(dir, ['lib/deep.js']), ['test-g.js']);          // test-g -> mid -> deep
  assert.deepStrictEqual(picked(dir, ['helper.py']), ['test_d.py']);
  assert.deepStrictEqual(picked(dir, ['pkg/mod.py']), ['test_d.py']);
  assert.deepStrictEqual(picked(dir, ['fixtures/b.txt']), ['test-b.js']);
  assert.deepStrictEqual(picked(dir, ['tools/run.js']), ['test-e.js']);
  assert.deepStrictEqual(picked(dir, ['data/new-file.txt']), ['test-f.js']);   // a folder read as a whole: a new file in it counts
  assert.deepStrictEqual(picked(dir, ['test-c.js']), ['test-c.js']);           // the test file itself
  fs.rmSync(dir, { recursive: true, force: true });
});

test('selection: names in comments are no dependency; unrelated and doc files select nothing', () => {
  const dir = makeRepo();
  assert.ok(!picked(dir, ['lib/lib.js']).includes('test-c.js'));
  assert.ok(!picked(dir, ['lib/deep.js']).includes('test-c.js'));
  assert.deepStrictEqual(picked(dir, ['docs/readme.md']), []);
  assert.deepStrictEqual(picked(dir, []), []);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('selection: a deleted file still selects the tests that mentioned it', () => {
  const dir = makeRepo();
  git(dir, 'checkout', '-q', '-b', 'work');
  fs.rmSync(path.join(dir, 'fixtures/b.txt'));
  fs.rmSync(path.join(dir, 'lib/lib.js'));
  const changed = runner.changedFiles(dir, 'master');
  assert.deepStrictEqual(picked(dir, changed), ['test-a.js', 'test-b.js']);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('selection: smoke set always runs, a global trigger selects everything, reasons are printed', () => {
  const dir = makeRepo();
  assert.deepStrictEqual(picked(dir, ['docs/readme.md'], { smoke: ['test-c.js'] }), ['test-c.js']);
  assert.deepStrictEqual(picked(dir, ['requirements.txt']), TESTS.slice().sort());
  const result = runner.selectChanged(dir, TESTS, ['lib/deep.js'], {});
  const g = result.selected.find(s => s.file === 'test-g.js');
  assert.match(g.why, /lib\/deep\.js changed \(test-g\.js -> mid\.js -> deep\.js\)/);
  assert.ok(result.skipped.every(s => /no changed file/.test(s.why)));
  assert.strictEqual(result.selected.length + result.skipped.length, TESTS.length);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('review M1: a changed file that no test reaches selects the FULL tier; prose does not; a sibling data file counts', () => {
  const dir = makeRepo();
  const all = TESTS.slice().sort();
  assert.deepStrictEqual(picked(dir, ['odd/loaded-by-computed-name.json']), all);
  const result = runner.selectChanged(dir, TESTS, ['odd/loaded-by-computed-name.json'], {});
  assert.deepStrictEqual(result.unknown, ['odd/loaded-by-computed-name.json']);
  assert.ok(result.selected.every(s => /UNKNOWN DEPENDENCY: odd\/loaded-by-computed-name\.json/.test(s.why)));
  assert.strictEqual(result.skipped.length, 0);
  assert.deepStrictEqual(picked(dir, ['docs/readme.md']), []);
  assert.deepStrictEqual(runner.selectChanged(dir, TESTS, ['docs/readme.md'], {}).unknown, []);
  // test-i.js names sheet.png; sheet.json (same stem, other suffix) is read by the same code in real life (growth_digits)
  assert.deepStrictEqual(picked(dir, ['sheet.json']), ['test-i.js']);
  assert.deepStrictEqual(picked(dir, ['sheet.png']), ['test-i.js']);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('review M1: the runner, the tiers file and the CPU wrapper are global triggers', () => {
  const dir = makeRepo();
  for (const file of ['docs/shared-harness/run-tests.js', 'docs/shared-harness/test-tiers.json', 'docs/shared-harness/cpu_run.py', 'requirements.txt']) {
    assert.ok(runner.GLOBAL_TRIGGERS.includes(file), file);
    assert.deepStrictEqual(picked(dir, [file]), TESTS.slice().sort(), file);
  }
  fs.rmSync(dir, { recursive: true, force: true });
});

test('review M2: SLOW is INCOMPLETE (exit 3) in --full, never PASS; --fast and --changed pass and name the file; failures stay FAIL', () => {
  const ok = { file: 'a.py', code: 0 };
  const slow = { file: 'b.py', code: 0, slow: true };
  const bad = { file: 'c.py', code: 1 };
  assert.deepStrictEqual(runner.finalVerdict([ok], { full: true, changedMode: false }), { code: 0, line: 'RUN_TESTS PASS (full)' });
  const incomplete = runner.finalVerdict([ok, slow], { full: true, changedMode: false });
  assert.strictEqual(incomplete.code, 3);
  assert.match(incomplete.line, /^RUN_TESTS INCOMPLETE: 1 files slow, machine busy: run again \(b\.py\)$/);
  assert.doesNotMatch(incomplete.line, /PASS/);
  const fast = runner.finalVerdict([ok, slow], { full: false, changedMode: false });
  assert.strictEqual(fast.code, 0);
  assert.match(fast.line, /^RUN_TESTS PASS \(fast, 1 SLOW \(machine busy\): b\.py\)$/);
  const changed = runner.finalVerdict([ok, slow], { full: true, changedMode: true, changedNote: ', changed mode: 2 of 9 files, NOT the merge check' });
  assert.strictEqual(changed.code, 0);
  assert.match(changed.line, /SLOW \(machine busy\): b\.py/);
  const failed = runner.finalVerdict([ok, slow, bad], { full: true, changedMode: false });
  assert.strictEqual(failed.code, 1);
  assert.match(failed.line, /^RUN_TESTS FAIL \(full\), 1 SLOW: b\.py$/);
});

test('review L: a bad ref gives one clear line and exit 2, no stack trace', () => {
  const r = spawnSync(NODE, [path.join(__dirname, 'run-tests.js'), '--changed', 'no-such-ref-78', '--list'], { encoding: 'utf8' });
  assert.strictEqual(r.status, 2);
  assert.match(r.stderr, /^RUN_TESTS ERROR: .*no-such-ref-78/m);
  assert.doesNotMatch(r.stderr, /\n\s+at /);
});

test('command line: --help and --changed --list work on this repository', () => {
  const help = spawnSync(NODE, [path.join(__dirname, 'run-tests.js'), '--help'], { encoding: 'utf8' });
  assert.strictEqual(help.status, 0);
  assert.match(help.stdout, /--changed \[REF\]/);
  assert.match(help.stdout, /RUN_TESTS_PRIORITY=normal/);
  const list = spawnSync(NODE, [path.join(__dirname, 'run-tests.js'), '--changed', 'HEAD', '--list'], { encoding: 'utf8' });
  assert.strictEqual(list.status, 0, list.stderr);
  assert.match(list.stdout, /CHANGED against HEAD/);
  assert.match(list.stdout, /SKIPPED \d+ test files/);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
