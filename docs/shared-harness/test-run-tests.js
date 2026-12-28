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

function tempDir(prefix) { return fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), prefix))); }   // the real path: the runner gives a child the real path of its temp folder (macOS: /var is a link)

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

// Work order 109 (issue #72, review 106): a test ends only a process that it STARTED and that it has not seen dead. A number that the test has seen dead may belong to another
// process now (Windows gives numbers away at once), so `endStarted` skips it. A child of the test is ended through its handle (child.kill()), never through its number.
const seenDead = new Set();
async function waitDead(pid, limitMs) {
  const ok = await waitUntil(() => !alive(pid), limitMs);
  if (ok) seenDead.add(pid);
  return ok;
}
function endStarted(pid, send = number => process.kill(number)) {
  if (!pid || seenDead.has(pid) || !alive(pid)) return false;
  try { send(pid); } catch (_) { /* gone */ }
  return true;
}
const endChild = child => { try { child.kill(); } catch (_) { /* gone */ } };   // by the handle that Node holds

test('work order 109 (issue 72, review 106): a number that the test has seen dead is never sent a kill; a live process that the test started is ended', async () => {
  const sent = [];
  const send = number => { sent.push(number); };
  const quick = require('child_process').spawn(NODE, ['-e', 'process.exit(0)'], { stdio: 'ignore' });
  const quickPid = quick.pid;
  assert.ok(await waitDead(quickPid), 'the short process ended');
  assert.strictEqual(endStarted(quickPid, send), false, 'seen dead: no kill, even if the number lives again');
  assert.deepStrictEqual(sent, []);
  const sleeper = require('child_process').spawn(NODE, ['-e', 'setTimeout(() => {}, 120000)'], { stdio: 'ignore' });
  try {
    assert.strictEqual(endStarted(sleeper.pid, send), true);
    assert.deepStrictEqual(sent, [sleeper.pid]);
  } finally { endChild(sleeper); }
  assert.strictEqual(endStarted(null, send), false);
  const source = fs.readFileSync(__filename, 'utf8');
  assert.doesNotMatch(source.replace(/\/\/.*$/gm, ''), /if \(\w+ && alive\(\w+\)\) \{ try \{ process\.kill/, 'no test sends a kill to a number without the seen-dead check');
  assert.doesNotMatch(source.replace(/\/\/.*$/gm, ''), /for \(const pid of \[[^\]]*\]\) if \(pid && alive\(pid\)\)/);
});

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
    assert.ok(await waitDead(childPid), 'the hanging child is gone');
    assert.ok(await waitDead(grandchildPid), 'its grandchild is gone');
    assert.ok(alive(bystander.pid), 'the unrelated process of the same image name is still alive');
    // The runner says what it did, in its output line and in the result.
    assert.match(result.killNote, /process tree of its own child/);
    assert.match(result.killNote, /no process was ended by (image )?name/);
    assert.match(result.output, /RUN_TESTS: ended the process (tree|group) of its own child/);
    assert.ok(printed.some(line => /^TIMEOUT hang-tree: .*its own child/.test(line)), printed.join('|'));
    assert.match(runner.table([result], 1000, {}), /\[timeout: ended the process tree of its own child/);
  } finally {
    // Only processes that this test started, by their own process ID.
    endChild(bystander);   // our own child: by its handle
    for (const pid of [grandchildPid, childPid]) endStarted(pid);   // not the ones that the test has seen dead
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
    endStarted(grandchildPid);   // the PID that this test started (seen alive above), nothing else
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

// ---- Work order 109 (issue #72): killTree wording and fallback, load-scaled limit, recreated roots, solver limit of the replay ---------------------------------------
function fakeChild(over = {}) {
  const calls = { kill: 0, destroyed: 0, taskkill: 0 };
  const stream = { destroy() { calls.destroyed++; } };
  const child = { pid: 424242, exitCode: null, signalCode: null, stdout: stream, stderr: stream, kill() { calls.kill++; return true; }, ...over };
  return { child, calls };
}
const taskkillGives = (calls, status, effect) => pid => { calls.taskkill++; assert.strictEqual(pid, 424242); if (effect) effect(); return { status }; };

test('work order 109: taskkill exit 128 is worded as what it says, and a child that still runs is ended once more through its handle', () => {
  const { child, calls } = fakeChild();
  const note = runner.killTree(child, { platform: 'win32', taskkill: taskkillGives(calls, 128) });
  assert.strictEqual(calls.taskkill, 1);
  assert.strictEqual(calls.kill, 1, 'the fallback: child.kill() works through the handle of Node, not through the number');
  assert.ok(calls.destroyed >= 2, 'the pipes are closed so that the result comes');
  assert.match(note, /taskkill \/PID 424242 \/T \/F gave exit 128 \(a process of the tree had already ended; taskkill also says this when it ended the tree itself\)/);
  assert.match(note, /ended once more through its process handle \(child\.kill\(\)\)/);
  assert.match(note, /no process was ended by image name/);
  assert.doesNotMatch(note, /ended in the same moment as the limit/, 'the old false sentence (a hung child read like a near miss)');
  assert.doesNotMatch(note, /no such process/);
});

test('work order 109: exit 128 when the child itself ended meanwhile sends no second kill; a failed fallback is told', () => {
  const a = fakeChild();
  const note = runner.killTree(a.child, { platform: 'win32', taskkill: taskkillGives(a.calls, 128, () => { a.child.exitCode = 1; }) });
  assert.strictEqual(a.calls.kill, 0, 'the child ended: nothing to end');
  assert.match(note, /the child had ended/);
  const b = fakeChild({ kill() { throw new Error('denied'); } });
  assert.match(runner.killTree(b.child, { platform: 'win32', taskkill: taskkillGives(b.calls, 128) }), /could not be ended through its process handle/);
});

test('work order 109: the other taskkill results keep their words; a child that has ended gets no taskkill at all', () => {
  const ok = fakeChild();
  assert.match(runner.killTree(ok.child, { platform: 'win32', taskkill: taskkillGives(ok.calls, 0) }), /^ended the process tree of its own child \(PID 424242 and its descendants, taskkill \/PID 424242 \/T \/F\)/);
  assert.strictEqual(ok.calls.kill, 0);
  const bad = fakeChild();
  assert.match(runner.killTree(bad.child, { platform: 'win32', taskkill: taskkillGives(bad.calls, 1) }), /failed \(exit 1\); ended only its own child PID 424242 through its process handle/);
  assert.strictEqual(bad.calls.kill, 1);
  const boom = fakeChild();
  assert.match(runner.killTree(boom.child, { platform: 'win32', taskkill: () => { throw new Error('no taskkill'); } }), /taskkill could not run \(no taskkill\); ended only its own child PID 424242 through its process handle/);
  assert.strictEqual(boom.calls.kill, 1);
  const done = fakeChild({ exitCode: 0 });
  const note = runner.killTree(done.child, { platform: 'win32', taskkill: taskkillGives(done.calls, 0) });
  assert.strictEqual(done.calls.taskkill, 0, 'never a taskkill on the number of a child that has ended');
  assert.strictEqual(done.calls.kill, 0);
  assert.match(note, /NO kill was sent to that number/);
});

test('work order 109: loadFactor steps (x1 below 90 %, x2 from 90 %, x3 from 95 %; the default runner load of about 87 % raises nothing) and the measure between two CPU samples', () => {
  assert.deepStrictEqual([0, 0.5, 0.8, 0.87, 0.89, 0.9, 0.94, 0.95, 1].map(runner.loadFactor), [1, 1, 1, 1, 1, 2, 2, 3, 3]);
  assert.strictEqual(runner.busyBetween({ busy: 100, all: 200 }, { busy: 190, all: 300 }), 0.9);
  assert.strictEqual(runner.busyBetween({ busy: 5, all: 5 }, { busy: 5, all: 5 }), 0, 'no time passed: no division by zero');
});

// The child waits for a file that busyOf creates at the moment of the limit: no clock decides the result, only the order of events.
const waitForGo = go => `const fs=require('fs');const t=setInterval(()=>{if(fs.existsSync(${JSON.stringify(go)})){clearInterval(t);process.exit(0)}},50);setTimeout(()=>process.exit(9),90000)`;

test('work order 109: a limit that comes on a busy machine is raised once; on an idle machine the file is ended; a hang is ended after the one raise', async () => {
  const dir = tempDir('rt-load-');
  try {
    const go = path.join(dir, 'go');
    const printed = [];
    let calls = 0;
    const raised = await quiet2(printed, () => runner.runOne({ file: 'loaded.js', command: NODE, args: ['-e', waitForGo(go)] }, 2000, { priority: 0, busyOf: () => { calls++; fs.writeFileSync(go, '1'); return 0.95; } }));
    assert.strictEqual(raised.code, 0, raised.output);
    assert.ok(!raised.timedOut && !raised.killNote);
    assert.strictEqual(calls, 1);
    assert.ok(printed.some(line => /^EXTENDED loaded\.js: the machine was 95 % busy during the run; the limit of 2 s is raised to 6 s \(once\)$/.test(line)), printed.join('|'));
    fs.rmSync(go, { force: true });
    const idle = [];
    const ended = await quiet2(idle, () => runner.runOne({ file: 'idle.js', command: NODE, args: ['-e', waitForGo(go)] }, 2000, { priority: 0, busyOf: () => 0.2 }));
    assert.ok(ended.timedOut && ended.code === 124);
    assert.ok(!idle.some(line => /^EXTENDED/.test(line)));
    assert.ok(idle.some(line => /^TIMEOUT idle\.js: no result after 2 s; /.test(line) && !/raised once/.test(line)), idle.join('|'));
    const hang = [];
    let hangCalls = 0;
    const stuck = await quiet2(hang, () => runner.runOne({ file: 'hang.js', command: NODE, args: ['-e', waitForGo(go)] }, 2000, { priority: 0, busyOf: () => { hangCalls++; return 0.99; } }));
    assert.ok(stuck.timedOut && stuck.code === 124, 'a real hang is ended after ONE raise (x3), not raised again');
    assert.strictEqual(hang.filter(line => /^EXTENDED/.test(line)).length, 1);
    assert.ok(hang.some(line => /^TIMEOUT hang\.js: no result after 6 s \(limit raised once for a busy machine\); /.test(line)), hang.join('|'));
    assert.ok(hangCalls <= 2);
    assert.strictEqual(runner.statusOf(stuck), 'TIME');
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

test('work order 109: a failure at the solver limit of the replay rig is retried alone; an assertion failure is not', () => {
  const mk = (output, code = 1) => ({ code, output });
  assert.ok(runner.retryable(mk('FAIL: ... the solver hit the wall-clock guard of the replay (machine dependent), not its work budget')));
  assert.ok(runner.retryable(mk('stopped: solver_timeout after 120 s')));
  assert.ok(!runner.retryable(mk('AssertionError: DEFENDER LOOSER')));
});

test('work order 109 (issue 72, review 106): a root that a late process made again after its removal is found at the end of the run, removed, named in the line and warned', () => withBase(async base => {
  // the child starts a detached process that waits until the root is gone and then makes it again (a fit that outlives its test)
  const late = `const { spawn } = require('child_process');`
    + ` const code = "const fs=require('fs');const r=process.argv[1];let n=0;const t=setInterval(()=>{if(!fs.existsSync(r)){clearInterval(t);fs.mkdirSync(require('path').join(r,'cells','models'),{recursive:true});process.exit(0)}if(++n>1200)process.exit(0)},50)";`
    + ` spawn(process.execPath, ['-e', code, process.env.TEMP], { stdio: 'ignore', detached: true }).unref(); console.log('STARTED');`;
  const result = await runner.runOne({ file: 'late.py', command: NODE, args: ['-e', late] }, 120000, { priority: 0, tempBase: base });
  assert.match(result.output, /STARTED/);
  assert.strictEqual(result.temp.removed, true, 'the runner removed the root at the end of the file');
  const stranger = path.join(base, 'run-tests-stranger');   // looks like a root, is not in the list of the run
  fs.mkdirSync(stranger);
  assert.ok(await waitUntil(() => fs.existsSync(result.temp.root), 30000), 'the late process made the root again');
  assert.ok(await waitUntil(() => fs.existsSync(path.join(result.temp.root, 'cells', 'models')), 30000));
  const printed = [];
  const found = await quiet2(printed, () => runner.recheckRoots());
  assert.deepStrictEqual(found.map(item => item.root), [result.temp.root]);
  assert.strictEqual(fs.existsSync(result.temp.root), false, 'removed again');
  assert.ok(fs.existsSync(stranger), 'a folder that is not in the list of the run is never touched');
  assert.ok(printed.some(line => line.startsWith(`WARNING temp root ${path.basename(result.temp.root)} of late.py was made again after the runner had removed it`) && /removed again now/.test(line)), printed.join('|'));
  assert.match(runner.tempLine(), new RegExp(`RECREATED AFTER THE REMOVAL by a late process: ${path.basename(result.temp.root)} of late\\.py; TEMP LEFT BEHIND: 0$`));
  assert.deepStrictEqual(await quiet2([], () => runner.recheckRoots()), [], 'a second look finds nothing');
}));

test('work order 109: a recreated root that cannot be removed is kept in the pending list (TEMP LEFT BEHIND) and a clean run says nothing about late roots', () => withBase(async base => {
  const root = path.join(base, runner.TEMP_PREFIX + 'abc999');
  fs.mkdirSync(root);
  runner.tempState.log.push({ file: 'x.py', root, base, top: 0, total: 0, bytes: 0 });
  const realRm = fs.promises.rm;
  fs.promises.rm = async () => { throw new Error('held'); };   // a holder that never lets go
  let found;
  try { found = await quiet(() => runner.recheckRoots(undefined, { tries: 2, delayMs: 5 })); } finally { fs.promises.rm = realRm; }
  assert.strictEqual(found.length, 1);
  assert.strictEqual(runner.tempState.pending.length, 1);
  assert.match(runner.tempLine(), /RECREATED AFTER THE REMOVAL by a late process: run-tests-abc999 of x\.py; TEMP LEFT BEHIND: run-tests-abc999$/);
  runner.resetTempState();
  assert.match(runner.tempLine(), /^TEMP: tests left 0 entries .*removed by the runner; TEMP LEFT BEHIND: 0$/);
  assert.doesNotMatch(runner.tempLine(), /RECREATED/);
}));

test('part D: the runner stops with exit 2 and names file and line when a test class starts after unittest.main()', () => {
  const dir = tempDir('rt-classes-');
  const shared = path.join(dir, 'docs', 'shared-harness');
  fs.mkdirSync(shared, { recursive: true });
  for (const name of ['run-tests.js', 'check_test_classes.py', 'platform.js', 'per-test.js', 'tier-names.js']) fs.copyFileSync(path.join(__dirname, name), path.join(shared, name));
  fs.writeFileSync(path.join(shared, 'platform-skips.json'), '{"skips": []}');   // work order 135: the list of this repository names files that the copy does not have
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

// ---- Work order 106 (issue #74): every test child gets its own temp root; the runner removes it ----------------------------------------------------
const quiet = async fn => { const log = console.log; console.log = () => {}; try { return await fn(); } finally { console.log = log; } };
const quiet2 = async (printed, fn) => { const log = console.log; console.log = (...args) => { printed.push(args.join(' ')); }; try { return await fn(); } finally { console.log = log; } };   // captures what the runner prints
const entriesOf = dir => fs.readdirSync(dir);
// The tests below use a base folder of their own (options.tempBase), so that "nothing is left" is checked in a folder that no other program writes to.
const withBase = async fn => {
  const base = tempDir('rt-base-');
  runner.resetTempState();
  try { return await fn(base); } finally {
    runner.resetTempState();
    for (let n = 0; n < 40 && fs.existsSync(base); n++) {   // review 106: a holder that is still ending must not leave the base folder behind when a test fails
      try { fs.rmSync(base, { recursive: true, force: true }); } catch (_) { await new Promise(resolve => setTimeout(resolve, 250)); }
    }
  }
};
const LEAK = "const fs=require('fs'),path=require('path'),os=require('os');"
  + "const d=fs.mkdtempSync(path.join(os.tmpdir(),'leak-'));fs.mkdirSync(path.join(d,'sub'));fs.writeFileSync(path.join(d,'sub','a.txt'),'hello');fs.writeFileSync(path.join(os.tmpdir(),'loose.png'),'xyz');"
  + "console.log(JSON.stringify({TEMP:process.env.TEMP,TMP:process.env.TMP,TMPDIR:process.env.TMPDIR,tmpdir:os.tmpdir()}))";

test('work order 106: a child that leaves a folder and a file in its temp root: both gone after the run, and reported in the count', () => withBase(async base => {
  const result = await runner.runOne({ file: 'leaky.js', command: NODE, args: ['-e', LEAK] }, 120000, { priority: 0, tempBase: base });
  assert.strictEqual(result.code, 0, result.output);
  const seen = JSON.parse(result.output.trim().split(/\r?\n/).pop());
  assert.strictEqual(seen.TEMP, seen.TMP);
  assert.strictEqual(seen.TEMP, seen.TMPDIR);
  assert.strictEqual(path.dirname(path.resolve(seen.TEMP)), path.resolve(base), 'the root is a new folder under the base (the real temp folder of the runner in a real run)');
  assert.ok(path.basename(seen.TEMP).startsWith(runner.TEMP_PREFIX));
  assert.strictEqual(path.resolve(seen.tmpdir), path.resolve(seen.TEMP), 'os.tmpdir() of the child is its root');
  assert.deepStrictEqual(entriesOf(base), [], 'the base folder holds nothing after the run: the root with its folder and file is gone');
  assert.strictEqual(fs.existsSync(seen.TEMP), false);
  assert.deepStrictEqual({ top: result.temp.top, total: result.temp.total, removed: result.temp.removed }, { top: 2, total: 4, removed: true });   // leak-x, loose.png; plus sub and a.txt
  assert.ok(result.temp.bytes >= 8);
  const line = runner.tempLine();
  assert.match(line, /^TEMP: tests left 2 entries \(4 files and folders, [\d.]+ KB\) in their temp roots, removed by the runner; 1 file\(s\) leak: leaky\.js 2 \(4 files and folders/);
  assert.match(line, /TEMP LEFT BEHIND: 0$/);
  assert.strictEqual(runner.tempState.pending.length, 0);
}));

test('work order 106: two parallel children get two different roots; a child that leaves nothing is reported as 0 and the line says 0 left', () => withBase(async base => {
  const print = "console.log(process.env.TEMP)";
  const results = await runner.runAll([{ file: 'a', command: NODE, args: ['-e', print] }, { file: 'b', command: NODE, args: ['-e', print] }], 2, () => 120, { priority: 0, tempBase: base });
  const roots = results.map(r => r.output.trim());
  assert.notStrictEqual(roots[0], roots[1]);
  assert.deepStrictEqual(entriesOf(base), []);
  assert.deepStrictEqual(results.map(r => r.temp.top), [0, 0]);
  assert.match(runner.tempLine(), /^TEMP: tests left 0 entries \(0 files and folders, 0\.0 KB\) in their temp roots, removed by the runner; TEMP LEFT BEHIND: 0$/);
}));

test('work order 106: a child that times out and leaves files: its temp root is gone after the tree is ended', () => withBase(async base => {
  const hang = "const fs=require('fs'),path=require('path'),os=require('os');fs.mkdirSync(path.join(os.tmpdir(),'held'));fs.writeFileSync(path.join(os.tmpdir(),'held','f.bin'),'x');setTimeout(()=>{},120000)";
  const result = await quiet(() => runner.runOne({ file: 'hang-temp.js', command: NODE, args: ['-e', hang] }, 8000, { priority: 0, tempBase: base }));
  assert.ok(result.timedOut);
  assert.ok(result.temp.top >= 1, 'the child had written into its root before the limit (if not, the limit came on a busy machine before node started: run again); ' + JSON.stringify(result.temp));
  assert.deepStrictEqual(entriesOf(base), [], 'the root of the child that timed out is gone');
  assert.strictEqual(result.temp.removed, true);
  assert.strictEqual(runner.tempState.pending.length, 0);
}));

test('work order 106: a folder outside the temp root is never touched (also through a link inside the root); the runner refuses every path that is not its own root', () => withBase(async base => {
  const outside = path.join(base, 'important-neighbour');
  fs.mkdirSync(outside);
  fs.writeFileSync(path.join(outside, 'keep.txt'), 'keep');
  const bystander = path.join(base, 'run-tests-not-mine');   // looks like a root but the run did not make it
  fs.mkdirSync(bystander);
  fs.writeFileSync(path.join(bystander, 'keep.txt'), 'keep');
  // the child puts a link to the outside folder into its root (a junction on Windows: needs no right; a symlink elsewhere)
  const link = `const fs=require('fs'),path=require('path'),os=require('os');try{fs.symlinkSync(${JSON.stringify(outside)},path.join(os.tmpdir(),'link-out'),'junction');console.log('LINKED')}catch(e){console.log('NOLINK '+e.code)}`;
  const result = await runner.runOne({ file: 'link.js', command: NODE, args: ['-e', link] }, 120000, { priority: 0, tempBase: base });
  assert.match(result.output, /LINKED/, result.output);
  assert.deepStrictEqual(entriesOf(base).sort(), ['important-neighbour', 'run-tests-not-mine']);
  assert.strictEqual(fs.readFileSync(path.join(outside, 'keep.txt'), 'utf8'), 'keep', 'the target of the link is intact');
  assert.strictEqual(fs.readFileSync(path.join(bystander, 'keep.txt'), 'utf8'), 'keep');
  // the guard: not the base itself, not a neighbour, not a folder of another base, not the parent, not a root of another base with the right name
  const other = tempDir('rt-other-');
  const foreign = fs.mkdtempSync(path.join(other, runner.TEMP_PREFIX));
  try {
    for (const target of [base, outside, bystander + path.sep + '..', path.dirname(base), foreign, path.join(base, 'run-tests-')]) {
      assert.strictEqual(runner.isOwnRoot(target, base), false, target);
    }
    assert.strictEqual(runner.isOwnRoot(bystander, base), true, 'the shape alone is not enough: only a root in the list of the run is removed (see the next check)');
    assert.strictEqual(await runner.removeRoot(base, base), false);
    assert.strictEqual(await runner.removeRoot(outside, base), false);
    assert.strictEqual(await runner.removeRoot(foreign, base), false);
    assert.ok(fs.existsSync(foreign) && fs.existsSync(outside));
    // the run removes the roots that it made, by the list: the neighbour with the right shape is not in the list; main() never builds a path by pattern
    const source = fs.readFileSync(path.join(__dirname, 'run-tests.js'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^[ \t]*\/\/.*$/gm, '');
    assert.doesNotMatch(source, /readdirSync\(\s*(os\.tmpdir\(\)|base)\b/, 'the runner never lists the temp folder to find things to delete');
    assert.doesNotMatch(source, /startsWith\(TEMP_PREFIX\)\)\s*\)?\s*(fs\.)?(rm|unlink)/);
  } finally { fs.rmSync(other, { recursive: true, force: true }); }
}));

// A detached descendant outlives the child and holds a folder DEPTH levels below the root as its working folder: on Windows that blocks the removal.
function holderScript(depth) {
  return `const { spawn } = require('child_process'); const fs = require('fs'); const path = require('path');`
    + ` let dir = process.env.TEMP; for (let i = 0; i < ${depth}; i++) { dir = path.join(dir, 'd' + i); fs.mkdirSync(dir); }`
    + ` fs.writeFileSync(path.join(dir, 'f.txt'), 'x');`
    + ` const g = spawn(process.execPath, ['-e', 'setTimeout(()=>{},120000)'], { cwd: dir, stdio: 'ignore', detached: true });`
    + ` console.log('GRANDCHILD ' + g.pid); g.unref();`;
}
// Counts the calls of fs.promises.rm (and their options) while fn runs.
async function countingRm(fn) {
  const real = fs.promises.rm;
  const calls = [];
  fs.promises.rm = (target, opts) => { calls.push({ target, opts }); return real(target, opts); };
  try { return { value: await fn(), calls }; } finally { fs.promises.rm = real; }
}

test('work order 106: a root that cannot be removed is named, tried again at the end, never forced by a pattern', () => withBase(async base => {
  const printed = [];
  const result = await quiet2(printed, () => runner.runOne({ file: 'holder.js', command: NODE, args: ['-e', holderScript(0)] }, 120000, { priority: 0, tempBase: base, remove: { tries: 3, delayMs: 20 } }));
  const grandchild = Number((/GRANDCHILD (\d+)/.exec(result.output) || [])[1]);
  assert.ok(grandchild > 0, result.output);
  try {
    if (process.platform === 'win32') {
      assert.strictEqual(result.temp.removed, false, 'the folder is the working folder of a running process');
      assert.strictEqual(result.temp.tries, 3, 'bounded: exactly the injected number of tries');
      assert.strictEqual(runner.tempState.pending.length, 1);
      assert.ok(printed.some(line => line.startsWith(`WARNING temp root ${path.basename(result.temp.root)} of holder.js could not be removed`)), printed.join('|'));
      assert.match(runner.tempLine(), new RegExp(`except the roots named at the end.*TEMP LEFT BEHIND: ${path.basename(result.temp.root)}$`));
      assert.strictEqual((await runner.retryPending(undefined, { tries: 2, delayMs: 10 })).length, 1, 'still held: still reported');
    }
  } finally {
    endStarted(grandchild);   // the PID that this test started
  }
  assert.ok(await waitDead(grandchild));
  assert.deepStrictEqual(await runner.retryPending(), [], 'one more bounded round after the holder has ended removes the root');
  assert.deepStrictEqual(entriesOf(base), []);
  assert.match(runner.tempLine(), /TEMP LEFT BEHIND: 0$/);
}));

test('review 106 High: a holder THREE folders down costs a bounded number of tries, each rm call without retries of its own (no nested waits)', () => withBase(async base => {
  const { value: result, calls } = await countingRm(() => quiet2([], () => runner.runOne({ file: 'deep.js', command: NODE, args: ['-e', holderScript(3)] }, 120000, { priority: 0, tempBase: base, remove: { tries: 3, delayMs: 10 } })));
  const grandchild = Number((/GRANDCHILD (\d+)/.exec(result.output) || [])[1]);
  assert.ok(grandchild > 0, result.output);
  try {
    const mine = calls.filter(c => c.target === result.temp.root);
    assert.ok(mine.length >= 1 && mine.length <= 3, `rm calls: ${mine.length}`);
    for (const c of mine) assert.strictEqual(c.opts.maxRetries, 0, 'rm itself never retries: its retries nest per folder level (134 s one level down, more than 600 s two down)');
    assert.strictEqual(runner.RM_OPTIONS.maxRetries, 0);
    if (process.platform === 'win32') {
      assert.strictEqual(result.temp.removed, false, 'a working folder three levels down blocks the removal');
      assert.strictEqual(mine.length, 3, 'exactly the injected number of tries, whatever the depth');
      assert.strictEqual(result.temp.tries, 3);
      const stats = { tries: 0 };
      const again = await countingRm(() => runner.removeRoot(result.temp.root, base, { tries: 2, delayMs: 10, stats }));
      assert.strictEqual(again.value, false);
      assert.strictEqual(again.calls.length, 2);
      assert.strictEqual(stats.tries, 2, 'the end round is bounded the same way');
    }
  } finally {
    endStarted(grandchild);
  }
  assert.ok(await waitDead(grandchild));
  assert.deepStrictEqual(await runner.retryPending(), []);
  assert.deepStrictEqual(entriesOf(base), []);
}));

test('review 106 High: the default is 3 tries 300 ms apart, rm without own retries; the sync removal (interrupt, exit hook) is bounded the same way', () => {
  assert.strictEqual(runner.REMOVE_TRIES, 3);
  const source = fs.readFileSync(path.join(__dirname, 'run-tests.js'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^[ \t]*\/\/.*$/gm, '');
  assert.match(source, /REMOVE_DELAY_MS = 300/);
  assert.doesNotMatch(source, /RM_OPTIONS = \{[^}]*maxRetries: [1-9]/);
  assert.doesNotMatch(source, /retryDelay/);
});

test('review 106: a timeout ends the tree FIRST, so that a descendant that holds the root does not block its removal', () => withBase(async base => {
  const hang = `const { spawn } = require('child_process'); const fs = require('fs');`
    + ` const g = spawn(process.execPath, ['-e', 'setTimeout(()=>{},120000)'], { cwd: process.env.TEMP, stdio: 'ignore', detached: true });`
    + ` fs.writeFileSync(require('path').join(process.env.TEMP, 'pid.txt'), String(g.pid)); setTimeout(() => {}, 120000);`;
  const result = await quiet(() => runner.runOne({ file: 'hang-hold.js', command: NODE, args: ['-e', hang] }, 8000, { priority: 0, tempBase: base }));
  assert.ok(result.timedOut);
  let pid = 0;
  try {
    assert.ok(result.temp.top >= 1, 'the child had started its grandchild before the limit (else the limit came on a busy machine first: run again)');
    assert.strictEqual(result.temp.removed, true, 'tree ended first (taskkill /T reaches the detached grandchild by its parent), then the root went');
    assert.deepStrictEqual(entriesOf(base), []);
  } finally { /* the grandchild is gone with the tree; nothing of ours is left to end */ }
  assert.strictEqual(pid, 0);
}));

test('review 106: a spawn that fails ends with exit 127 and removes its root; a relative temp base gives the child an absolute TEMP', () => withBase(async base => {
  const bad = await runner.runOne({ file: 'nope', command: path.join(base, 'no-such-program'), args: [] }, 20000, { priority: 0, tempBase: base });
  assert.strictEqual(bad.code, 127);
  assert.deepStrictEqual(entriesOf(base), []);
  const relative = path.relative(process.cwd(), base);
  const result = await runner.runOne({ file: 'rel', command: NODE, args: ['-e', 'console.log(process.env.TEMP)'] }, 120000, { priority: 0, tempBase: relative });
  assert.ok(path.isAbsolute(result.output.trim()), result.output);
  assert.deepStrictEqual(entriesOf(base), []);
}));

test('review 106: measureTree never enters a link (a junction back to the root does not make a loop)', () => {
  const dir = tempDir('rt-loop-');
  try {
    fs.mkdirSync(path.join(dir, 'a'));
    fs.writeFileSync(path.join(dir, 'a', 'f.txt'), 'x');
    try { fs.symlinkSync(dir, path.join(dir, 'a', 'loop'), 'junction'); } catch (error) { return; }   // no right to make a link: nothing to prove here
    const stats = runner.measureTree(dir);
    assert.deepStrictEqual({ top: stats.top, total: stats.total }, { top: 1, total: 3 });   // a, a/f.txt, a/loop (one entry, not entered)
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

test('work order 106: the line names the ten largest leaking files by entries; a retry run counts with its file', () => {
  const log = [];
  for (let i = 1; i <= 12; i++) log.push({ file: `f${i}.py`, root: `r${i}`, top: i, total: i * 10, bytes: i * 1048576 });
  log.push({ file: 'f12.py', root: 'r12b', top: 1, total: 5, bytes: 100 });   // second run of f12.py (retry)
  log.push({ file: 'clean.py', root: 'rc', top: 0, total: 0, bytes: 0 });
  const line = runner.tempLine(log, []);
  assert.match(line, /^TEMP: tests left 79 entries \(\d+ files and folders, 78\.0 MB\) in their temp roots/);
  assert.match(line, /12 file\(s\) leak, ten largest: f12\.py 13 \(125 files and folders, 12\.0 MB\); f11\.py 11 /);
  assert.ok(!line.includes('f2.py') && !line.includes('f1.py') && !line.includes('clean.py'));
  assert.match(runner.tempLine([], [{ root: path.join('x', 'run-tests-abc123') }, { root: path.join('x', 'run-tests-def456') }]), /TEMP LEFT BEHIND: run-tests-abc123, run-tests-def456$/);
});

test('work order 106: an interrupted runner ends its own children AND their descendants by PID and removes their roots (exit hook); an unrelated process survives', async () => {
  const base = tempDir('rt-int-');
  const bystander = require('child_process').spawn(NODE, ['-e', 'setTimeout(() => {}, 120000)'], { stdio: 'ignore' });
  const pidFile = path.join(base, 'child.pid');
  const gpidFile = path.join(base, 'grandchild.pid');
  const rootFile = path.join(base, 'root.txt');
  const childFile = path.join(base, 'child.js');
  // the child starts a DETACHED grandchild: a detached process does not end with the runner by itself (no job object), only killTree by PID reaches it
  fs.writeFileSync(childFile, `const fs = require('fs'); const { spawn } = require('child_process');`
    + ` const g = spawn(process.execPath, ['-e', 'setTimeout(() => {}, 120000)'], { stdio: 'ignore', detached: true });`
    + ` fs.writeFileSync(${JSON.stringify(gpidFile)}, String(g.pid)); fs.writeFileSync(${JSON.stringify(pidFile)}, String(process.pid));`
    + ` fs.writeFileSync(require('path').join(process.env.TEMP, 'x.bin'), '1'); setTimeout(() => {}, 120000);`);
  const driver = `const runner = require(${JSON.stringify(path.join(__dirname, 'run-tests.js'))}); const fs = require('fs');`
    + ` runner.installInterruptCleanup();`
    + ` const base = fs.mkdtempSync(require('path').join(${JSON.stringify(base)}, 'tb-'));`
    + ` runner.runOne({ file: 'int', command: process.execPath, args: [${JSON.stringify(childFile)}] }, 600000, { priority: 0, tempBase: base });`
    + ` const t = setInterval(() => { if (fs.existsSync(${JSON.stringify(gpidFile)}) && fs.existsSync(${JSON.stringify(pidFile)}) && fs.readdirSync(base).length) { fs.writeFileSync(${JSON.stringify(rootFile)}, base + '|' + fs.readdirSync(base)[0]); clearInterval(t); process.exit(0); } }, 100);`;
  let childPid = null;
  let grandchildPid = null;
  try {
    const r = spawnSync(NODE, ['-e', driver], { encoding: 'utf8', timeout: 90000 });
    assert.strictEqual(r.status, 0, r.stdout + r.stderr);
    const [tb, name] = fs.readFileSync(rootFile, 'utf8').split('|');
    childPid = Number(fs.readFileSync(pidFile, 'utf8'));
    grandchildPid = Number(fs.readFileSync(gpidFile, 'utf8'));
    assert.ok(childPid > 0 && grandchildPid > 0);
    assert.ok(await waitDead(childPid), 'the child of the interrupted runner was ended by its PID');
    assert.ok(await waitDead(grandchildPid), 'its detached grandchild was ended with the tree (only killTree reaches it)');
    assert.ok(await waitUntil(() => !fs.existsSync(path.join(tb, name))), 'its temp root was removed by the exit hook');
    assert.ok(alive(bystander.pid), 'the unrelated process of the same image name survives');
  } finally {
    endChild(bystander);
    for (const pid of [childPid, grandchildPid]) endStarted(pid);
    for (let n = 0; n < 20 && fs.existsSync(base); n++) { try { fs.rmSync(base, { recursive: true, force: true }); } catch (_) { await new Promise(resolve => setTimeout(resolve, 250)); } }
  }
});

test('work order 106: main() wires the temp roots: the env of every child, one temp line after the table, one more try before it, no kept roots', () => {
  const source = fs.readFileSync(path.join(__dirname, 'run-tests.js'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^[ \t]*\/\/.*$/gm, '');
  assert.match(source, /const env = testEnv\(root\);/);
  assert.match(source, /spawn\(spawnJob\.command, spawnJob\.args, \{ cwd: ROOT, env, detached/);
  assert.match(source, /env\.TEMP = tempRoot; env\.TMP = tempRoot; env\.TMPDIR = tempRoot/);
  assert.match(source, /await retryPending\(\);[\s\S]*warnStuck\(item, 'is still there after the end of the run'\);\s*console\.log\(tempLine\(\)\)/);
  const env = runner.testEnv('X:\\somewhere\\run-tests-abc');
  assert.deepStrictEqual([env.TEMP, env.TMP, env.TMPDIR], Array(3).fill('X:\\somewhere\\run-tests-abc'));
  const plain = runner.testEnv();
  assert.strictEqual(plain.TEMP, process.env.TEMP, 'without a root the environment is unchanged (regen-test-caches.js)');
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

test('issue 77: a helper that two test files load selects both, also when one of them (or both) changed; a new helper of changed tests is no unknown dependency', () => {
  const dir = makeRepo();
  put(dir, 'cases.js', 'module.exports = [];\n');
  put(dir, 'list.js', "module.exports = () => require('./cases.js');\n");
  put(dir, 'test-one.js', "require('./cases');\n");
  put(dir, 'test-two.js', "require('./list.js')();\n");
  put(dir, 'test_three.py', 'from tools_py import (\n    first,   # a comment, with a comma\n    case_table,\n)\n');
  put(dir, 'tools_py/case_table.py', 'X = 1\n');
  put(dir, 'test_four.py', "import importlib\nmodule = importlib.import_module('test_three')\n");
  put(dir, 'test_five.py', "table = __import__('case_table')\n");
  const tests = [...TESTS, 'test-one.js', 'test-two.js', 'test_three.py', 'test_four.py', 'test_five.py'];
  const select = changed => runner.selectChanged(dir, tests, changed, {});
  const names = changed => select(changed).selected.map(s => s.file).sort();
  assert.deepStrictEqual(names(['cases.js']), ['test-one.js', 'test-two.js'], 'directly and through a list module');
  for (const changed of [['cases.js', 'test-one.js'], ['cases.js', 'test-two.js'], ['cases.js', 'test-one.js', 'test-two.js']]) {
    const result = select(changed);
    assert.deepStrictEqual(result.unknown, [], changed.join(' '));
    assert.deepStrictEqual(result.selected.map(s => s.file).sort(), ['test-one.js', 'test-two.js'], changed.join(' '));
    for (const s of result.selected) assert.match(s.why, changed.includes(s.file) ? /^the test file itself changed$/ : /^cases\.js changed \(/);
  }
  assert.deepStrictEqual(names(['tools_py/case_table.py']), ['test_five.py', 'test_four.py', 'test_three.py'], 'an import over several lines, import_module of a test module, __import__');
  // a file that really nobody reaches still selects everything, also next to a changed test
  assert.strictEqual(select(['test-one.js', 'odd/loaded-by-computed-name.json']).selected.length, tests.length);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('issue 77: a helper named like a test file is followed when one file loads it, also when another file named it first; a name alone is still not followed', () => {
  const dir = makeRepo();
  put(dir, 'deep-table.js', 'module.exports = 1;\n');
  put(dir, 'test-shared.js', "module.exports = require('./deep-table');\n");
  put(dir, 'uses-shared.js', "require('./test-shared');\n");
  put(dir, 'test-user.js', "const names = ['test-shared.js'];\nrequire('./uses-shared');\n");   // the name comes first, the load one step later
  put(dir, 'test-names.js', "const names = ['test-shared.js'];\n");
  const tests = [...TESTS, 'test-shared.js', 'test-user.js', 'test-names.js'];
  const result = runner.selectChanged(dir, tests, ['deep-table.js'], {});
  assert.deepStrictEqual(result.selected.map(s => s.file).sort(), ['test-shared.js', 'test-user.js']);
  assert.deepStrictEqual(result.unknown, []);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('work order 121: a file under android/ that no test reaches is named in one line and selects nothing; one that a test reads selects that test', () => {
  const dir = makeRepo();
  put(dir, 'test-golden.js', "require('fs').readFileSync('android/app/src/test/golden.txt');\n");
  const tests = [...TESTS, 'test-golden.js'];
  const select = changed => runner.selectChanged(dir, tests, changed, {});
  const alone = select(['android/app/build.gradle.kts', 'android/README.md']);
  assert.deepStrictEqual(alone.selected, []);
  assert.deepStrictEqual(alone.unknown, []);
  assert.deepStrictEqual(alone.android, ['android/app/build.gradle.kts']);
  const golden = select(['android/app/src/test/golden.txt']);
  assert.deepStrictEqual(golden.selected.map(s => s.file), ['test-golden.js']);
  assert.deepStrictEqual(golden.android, ['android/app/src/test/golden.txt']);
  assert.deepStrictEqual(select(['tools/android/x.bin']).unknown, ['tools/android/x.bin'], 'only the top-level folder');
  assert.strictEqual(select(['android/a.kt', 'odd/loaded-by-computed-name.json']).selected.length, tests.length, 'another unknown file still selects everything');
  const printed = [];
  const log = console.log;
  console.log = text => { printed.push(text); };
  try { runner.printChanged(['android/a.kt', 'android/b.kt'], 'master', select(['android/a.kt', 'android/b.kt']), tests.length); } finally { console.log = log; }
  const lines = printed.filter(line => line.startsWith('ANDROID:'));
  assert.strictEqual(lines.length, 1);
  assert.match(lines[0], /^ANDROID: 2 changed file\(s\) .*harness-check\.js --android$/);
  assert.ok(!printed.some(line => /UNKNOWN DEPENDENCY/.test(line)));
  fs.rmSync(dir, { recursive: true, force: true });
});

test('work order 121: the discovery does not enter the output folders of Gradle', () => {
  const source = fs.readFileSync(path.join(__dirname, 'tier-names.js'), 'utf8');   // review 135: the list of the folders moved there, one place for run-tests.js and remote-run.js
  const line = source.split(/\r?\n/).find(text => text.startsWith('const SKIP_DIRS'));
  for (const name of ['build', '.gradle']) assert.ok(line.includes(`'${name}'`), name);
  assert.match(fs.readFileSync(path.join(__dirname, 'run-tests.js'), 'utf8'), /if \(!SKIP_DIRS\.has\(entry\.name\)\) walk\(/, 'the walk of the runner uses that list');
  const hidden = spawnSync('git', ['-C', path.join(__dirname, '..', '..'), 'ls-files', '*/build/*', '*/.gradle/*'], { encoding: 'utf8' });
  assert.strictEqual(hidden.status, 0, hidden.stderr);
  assert.strictEqual(hidden.stdout, '', 'no tracked file is in a folder that the discovery skips');
});

test('issue 105: a scratch copy (an untracked folder whose name starts with a dot) is not searched; a dot folder with a tracked file is, with its new files; without git every folder is', () => {
  const dir = tempDir('rt-scratch-');
  const plain = tempDir('rt-scratch-');
  try {
    git(dir, 'init', '-q', '-b', 'master');
    for (const file of ['.tool/hooks/test-old.js', 'docs/.inner/test_b.py', 'docs/test_a.py']) put(dir, file, '\n');
    git(dir, 'add', '-A');
    for (const file of ['.tool/hooks/test-new.js', '.tool/.deep/test-x.js', '.scratch/docs/test_a.py', 'docs/.old/test_a.py', 'docs/test_new.py']) put(dir, file, '\n');
    const left = [];
    assert.deepStrictEqual(runner.discover(dir, left), ['.tool/hooks/test-new.js', '.tool/hooks/test-old.js', 'docs/.inner/test_b.py', 'docs/test_a.py', 'docs/test_new.py', 'verify.js']);
    assert.deepStrictEqual(left.sort(), ['.scratch', '.tool/.deep', 'docs/.old']);
    put(plain, '.scratch/test_a.py', '\n');
    left.length = 0;
    assert.deepStrictEqual([runner.discover(plain, left), left], [['.scratch/test_a.py', 'verify.js'], []], 'no answer of git: nothing is left out');
  } finally { for (const folder of [dir, plain]) fs.rmSync(folder, { recursive: true, force: true }); }
});

test('issue 105: --only and --changed do not run or read an old copy of a test in a scratch folder, and the run names the folder', () => {
  const dir = tempDir('rt-scratch-');
  const shared = path.join(dir, 'docs', 'shared-harness');
  const run = (...args) => { const r = spawnSync(NODE, [path.join(shared, 'run-tests.js'), ...args], { cwd: dir, encoding: 'utf8' }); return { code: r.status, out: r.stdout, err: r.stderr }; };
  try {
    git(dir, 'init', '-q', '-b', 'master');
    for (const name of ['run-tests.js', 'check_test_classes.py', 'platform.js', 'per-test.js', 'tier-names.js']) { fs.mkdirSync(shared, { recursive: true }); fs.copyFileSync(path.join(__dirname, name), path.join(shared, name)); }
    put(dir, 'docs/shared-harness/platform-skips.json', '{"skips": []}');
    put(dir, 'test-mine.js', "console.log('ok   the test of now');\n");
    put(dir, 'test-other.js', "console.log('ok   another test');\n");
    git(dir, 'add', '-A');
    git(dir, 'commit', '-q', '-m', 'base');
    put(dir, 'test-mine.js', "console.log('FAIL the test of now');\nprocess.exit(1);\n");
    put(dir, '.scratch/test-mine.js', "console.log('ok   an old copy that passes');\n");
    put(dir, '.scratch/table.json', '{}\n');
    const only = run('--only', 'test-mine.js', '--jobs', '1');
    assert.strictEqual(only.code, 1, only.out + only.err);
    assert.match(only.out, /^NOT SEARCHED \(untracked, and the name starts with a dot\): \.scratch$/m);
    assert.match(only.out, /^1 files, 1 failed/m);
    const list = run('--list');
    assert.deepStrictEqual([list.code, list.out.trim().split(/\r?\n/), list.err.trim()], [0, ['test-mine.js', 'test-other.js', 'verify.js'], 'NOT SEARCHED (untracked, and the name starts with a dot): .scratch'], 'the names stay alone on the standard output');
    const changed = run('--changed', 'master', '--list');
    assert.strictEqual(changed.code, 0, changed.err);
    assert.match(changed.out, /^CHANGED against master: 1 file\(s\)\n  test-mine\.js$/m);
    assert.match(changed.out, /^RUN 1 of 3 test files:$/m);
    assert.doesNotMatch(changed.out, /UNKNOWN DEPENDENCY|\.scratch\//);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

// ---- Issue #176: the saved answers on a machine that is not the PC -------------------------------------------------------------------
const sha256 = data => require('crypto').createHash('sha256').update(data).digest('hex');
const without = (...names) => { const env = { ...process.env }; for (const name of names) delete env[name]; return env; };   // this file can itself run in a tier that has set them

test('issue 176: a run on another machine gets its own copy of the saved answers with the names of that machine; the answers stay as they are; the copy goes at the end', () => withBase(async base => {
  const main = path.join(base, 'main'), store = 'phone/datasets/review', shots = path.join(main, 'phone', 'screenshots');
  const text = JSON.stringify({ cell: '1,2', files: { frame: 'C:\\Projects\\autospinner\\phone\\screenshots\\run1\\a.png' } });
  put(main, `${store}/items/${sha256(text)}/item.json`, text);
  put(main, `${store}/labels.csv`, `id,evidence,answer\n${sha256(text)},C:\\Projects\\autospinner\\phone\\screenshots\\run1\\a.png,Fire\n`);
  const env = without('TOS_REVIEW', 'TOS_SHOTS', 'TOS_CELLS_DATA');
  const all = () => fs.readdirSync(main, { recursive: true, withFileTypes: true }).filter(e => e.isFile()).map(e => [path.join(e.parentPath, e.name), fs.readFileSync(path.join(e.parentPath, e.name), 'utf8')]);
  const before = all();

  const got = runner.savedAnswers({ platform: 'darwin', root: main, main, env, base });
  assert.ok(got && got.review, JSON.stringify(got));
  const [item] = fs.readdirSync(path.join(got.review, 'items'));
  const now = fs.readFileSync(path.join(got.review, 'items', item, 'item.json'), 'utf8');
  assert.deepStrictEqual([JSON.parse(now).files.frame, sha256(now)], [`${shots}/run1/a.png`, item]);
  assert.match(fs.readFileSync(path.join(got.review, 'labels.csv'), 'utf8'), new RegExp(`^${item},.*Fire$`, 'm'));
  assert.match(got.line, /^SAVED ANSWERS: every test reads a copy for this machine: 1 items and 0 question sheets .*, 1 answers/);
  assert.deepStrictEqual(all(), before, 'the answers themselves are only read');
  assert.strictEqual(path.dirname(path.dirname(path.dirname(got.review))), base, 'below a temp root of the run');
  assert.deepStrictEqual(runner.interruptCleanup(), []);
  assert.deepStrictEqual(fs.readdirSync(base), ['main'], 'the hook at the exit removes the copy');

  for (const [why, options] of Object.entries({ 'the PC': { platform: 'win32' }, 'a worktree': { root: path.join(base, 'tree') }, 'the caller gives a store': { env: { ...env, TOS_REVIEW: 'x' } }, 'no answers': { root: base, main: base } })) {
    assert.strictEqual(runner.savedAnswers({ platform: 'darwin', root: main, main, env, base, ...options }), null, why);
  }
  put(main, `${store}/labels.csv`, 'a sheet of another kind\n1\n');
  assert.match(runner.savedAnswers({ platform: 'darwin', root: main, main, env, base }).problem, /^the copy of the saved answers did not get the names of this machine \(fix_store\.py: KeyError/);
}));

test('issue 176: main() gives the copy to every test on another machine and stops when it cannot be made; on the PC every test reads what it read before', () => {
  const dir = tempDir('rt-answers-'), shared = path.join(dir, 'docs', 'shared-harness'), pc = process.platform === 'win32';
  const run = () => { const r = spawnSync(NODE, [path.join(shared, 'run-tests.js'), '--only', 'test-mine.js', '--jobs', '1'], { cwd: dir, encoding: 'utf8', env: without('TOS_REVIEW') }); return { code: r.status, out: r.stdout + r.stderr }; };
  try {
    git(dir, 'init', '-q', '-b', 'master');
    fs.mkdirSync(shared, { recursive: true });
    for (const name of ['run-tests.js', 'check_test_classes.py', 'platform.js', 'per-test.js', 'tier-names.js']) fs.copyFileSync(path.join(__dirname, name), path.join(shared, name));
    put(dir, 'docs/shared-harness/platform-skips.json', '{"skips": []}');
    put(dir, 'docs/shared-harness/macrun/fix_store.py', "import os\nopen(os.path.join(os.environ['TOS_REVIEW'], 'marker'), 'w').write('repaired')\nprint('saved answers: a stand-in')\n");
    put(dir, 'phone/datasets/review/labels.csv', 'id\n');
    put(dir, 'test-mine.js', "const review = process.env.TOS_REVIEW || '';\nconsole.log(`ok   reads [${review}] ${review && require('fs').readFileSync(review + '/marker', 'utf8')}`);\nprocess.exit(review ? 1 : 0);\n");
    git(dir, 'add', '-A');
    git(dir, 'commit', '-q', '-m', 'base');
    const first = run(), read = /reads \[(.*?)\] ?(\w*)/.exec(first.out);   // the runner prints the output of a file that failed, so on another machine the test ends with 1
    if (pc) assert.deepStrictEqual([first.code, /SAVED ANSWERS/.test(first.out)], [0, false], first.out);
    else {
      assert.match(first.out, /^SAVED ANSWERS: every test reads a copy for this machine: a stand-in$/m);
      assert.strictEqual(read && read[2], 'repaired', first.out);
      assert.ok(!read[1].startsWith(dir) && !fs.existsSync(read[1]), 'the copy is gone after the run');
    }
    put(dir, 'docs/shared-harness/macrun/fix_store.py', "raise SystemExit('no answers today')\n");
    const second = run();
    assert.strictEqual(second.code, pc ? 0 : 2, second.out);
    if (!pc) assert.match(second.out, /^RUN_TESTS ERROR: the copy of the saved answers did not get the names of this machine \(fix_store\.py: no answers today\)$/m);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

test('review M1: the runner, the tiers file and the CPU wrapper are global triggers', () => {
  const dir = makeRepo();
  for (const file of ['docs/shared-harness/run-tests.js', 'docs/shared-harness/test-tiers.json', 'docs/shared-harness/cpu_run.py', 'requirements.txt', 'docs/shared-harness/py_report.py',
    'docs/shared-harness/per-test.js', 'docs/shared-harness/platform.js', 'docs/shared-harness/platform-skips.json']) {
    assert.ok(runner.GLOBAL_TRIGGERS.includes(file), file);
    assert.deepStrictEqual(picked(dir, [file]), TESTS.slice().sort(), file);
  }
  fs.rmSync(dir, { recursive: true, force: true });
});

test('review M2: SLOW is INCOMPLETE (exit 3) in --full, never PASS; --fast and --changed pass and name the file; failures stay FAIL', () => {
  const ok = { file: 'a.py', code: 0 };
  const slow = { file: 'b.py', code: 0, slow: true };
  const bad = { file: 'c.py', code: 1 };
  const none = '; 0 platform skips: 0 files, 0 tests, 0 steps)';   // review 135, M3: the last line carries the platform skips on every machine
  assert.deepStrictEqual(runner.finalVerdict([ok], { full: true, changedMode: false }), { code: 0, line: `RUN_TESTS PASS (full${none}` });
  const incomplete = runner.finalVerdict([ok, slow], { full: true, changedMode: false });
  assert.strictEqual(incomplete.code, 3);
  assert.match(incomplete.line, /^RUN_TESTS INCOMPLETE: 1 files slow, machine busy: run again \(b\.py\)$/);
  assert.doesNotMatch(incomplete.line, /PASS/);
  const fast = runner.finalVerdict([ok, slow], { full: false, changedMode: false });
  assert.strictEqual(fast.code, 0);
  assert.strictEqual(fast.line, `RUN_TESTS PASS (fast, 1 SLOW (machine busy): b.py${none}`);
  const changed = runner.finalVerdict([ok, slow], { full: true, changedMode: true, changedNote: ', changed mode: 2 of 9 files, NOT the merge check' });
  assert.strictEqual(changed.code, 0);
  assert.match(changed.line, /SLOW \(machine busy\): b\.py/);
  const failed = runner.finalVerdict([ok, slow, bad], { full: true, changedMode: false });
  assert.strictEqual(failed.code, 1);
  assert.strictEqual(failed.line, `RUN_TESTS FAIL (full, 1 SLOW: b.py${none}`);
});

test('review 135 M3: the name rule and the job names that remote-run.js counts with are the ones of discover() and plan()', () => {
  const names = require('./tier-names.js');
  const files = runner.discover();
  for (const file of files) assert.ok(names.isTestPath(file), file);
  const repo = path.join(__dirname, '..', '..');
  const tracked = spawnSync('git', ['-C', repo, 'ls-files', '-z'], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 }).stdout.split('\0').filter(Boolean);
  assert.ok(tracked.length > 100);
  for (const file of tracked.filter(names.isTestPath)) assert.ok(files.includes(file) || !fs.existsSync(path.join(repo, file)), `${file}: a tracked test file by the rule that discover() does not find`);
  for (const [file, yes] of [['verify.js', true], ['a/verify.js', false], ['a/test_x.py', true], ['test-x.js', true], ['a/test_x.py.bak', false], ['a/test_x.bak.py', false], ['a/build/test_x.py', false], ['phone/screenshots/r/test_x.py', false], ['a/testx.py', false], ['a/test_x.txt', false]]) {
    assert.strictEqual(names.isTestPath(file), yes, file);
  }
  const tiers = runner.loadTiers();
  const log = console.log;
  console.log = () => {};   // in a worktree the planner prints a line for each file that needs the main folder
  try {
    for (const full of [true, false]) {
      const jobs = runner.plan(files, tiers, full, [], [], 'win32');
      const bases = [...new Set(jobs.map(job => job.base))];
      assert.deepStrictEqual(bases.flatMap(file => names.jobNames(file, tiers, full)), jobs.map(job => job.file), `full ${full}`);
    }
  } finally { console.log = log; }
  assert.deepStrictEqual(names.jobNames('a.py', { shards: { 'a.py': 3 } }, true), ['a.py#1/3', 'a.py#2/3', 'a.py#3/3']);
  assert.deepStrictEqual([names.jobNames('verify.js', { verifyShards: 2 }, true), names.jobNames('verify.js', { verifyShards: 2 }, false), names.jobNames('a.js', { shards: { 'a.js': 3 } }, true)], [['verify.js#1/2', 'verify.js#2/2'], ['verify.js'], ['a.js']]);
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
