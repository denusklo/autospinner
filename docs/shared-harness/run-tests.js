/*
Status: COMPLETE
Purpose: Discover every test file, run them in parallel with a per-file timeout, print a timing table, exit non-zero on any failure.
Usage: node docs/shared-harness/run-tests.js [--fast | --full | --changed [REF]] [--jobs N] [--timeout SEC] [--only SUBSTRING] [--skipped-on PLATFORM] [--json PATH] [--list] [--cpu] [--normal-priority] [--record-timings] [--help]
  --fast     (default) every test file not listed as slow in test-tiers.json, plus `verify.js` without its heavy solver searches. About 40 s wall on the 8-core development machine (work order 60).
  --full     everything, including the slow files and `verify.js --full`. This is the check before a merge (harness-check.js --full uses it).
  --changed [REF]  day-to-day run (work order 78): only the test files whose dependency closure contains a file changed against REF (default master: committed changes since the
             merge base, working-tree changes and untracked files), plus the smoke set (test-tiers.json "smoke"). The closure follows require/import, every quoted file name or
             folder a file mentions (fixtures, boards, JSON, scripts started as subprocesses) and the files of a folder that is read as a whole. The closure of a test file that itself changed is walked too
             (work order 128, issue #77): a changed or new helper that only changed tests load selects those tests, not the full tier. It is a static, over-careful guess:
             when in doubt a file is run: a changed file (not a .md file) that no test closure reaches selects the FULL tier and prints UNKNOWN DEPENDENCY. It prints the changed files, every file it runs with the reason, and every file it skips. It includes the slow files (add --fast to leave them out).
             NOT the merge check: run --full once at the end of a work order.
  --jobs N   parallel files. Default: logical CPUs minus 2 (at least 1), so the machine stays usable. Env RUN_TESTS_JOBS also sets it; --jobs wins.
  --timeout SEC  one fixed limit for every file. Default: a limit from the measured time of the file (see Timeouts).
  --cpu      measure the CPU seconds of each file and of the child processes it starts (cpu_run.py; Windows job object) and print the 15 files with the most CPU.
  --normal-priority  do not lower the priority (env RUN_TESTS_PRIORITY=normal does the same). Default: the runner and every test process start with below-normal priority
             (Windows priority class, `nice` elsewhere): the tests still use every free core, but the emulator, the terminal and the user's programs get the CPU first.
  --list  print the files that would run. --only SUBSTRING  run only files with that text in the name. --record-timings  rewrite test-timings.json from this run (idle machine, green run).
Timeouts (work order 78): a file may run 6 times its measured time plus 60 s (at least 120 s, at most 900 s); a file without a measured time gets 180 s. A lower priority makes files slower
on a busy machine, so a timeout is not a verdict: the file runs once more alone after the other files. It passes: `SLOW (machine busy)` (a warning, the run stays green). It times out
again: `TIME` (a real failure, a hang). In --full (the merge check) a SLOW file makes the run INCOMPLETE (last line `RUN_TESTS INCOMPLETE: n files slow, machine busy: run again`, exit 3, never PASS); --fast and --changed pass and name the SLOW files in the last line. A file that exits with an error is `FAIL` and is not run again, except when its output says that a time limit inside the test ran out (TimeoutExpired, "timed out"): that one gets the same second run alone.
Scheduling (work order 60): the longest files start first (longest-processing-time order from docs/shared-harness/test-timings.json,
seconds per file on an idle machine; unknown files count as 5 s). Without it the last alphabetical file (test_turn.py) started last and
set the wall time. --record-timings rewrites the file from this run (do it on an idle machine, after a green run).
Timeout cleanup (work order 99, issue #69): on a timeout the runner ends the process tree of ITS OWN child only: the child that it started and that child's descendants, by process ID (Windows: `taskkill /PID n /T /F`; elsewhere the child leads its own process group: the group and every descendant of the child, found by the parent IDs that `ps` shows, are ended by process ID: work order 135). It prints one `TIMEOUT file: ...` line that says so. When the child has already ended at the limit (a descendant may hold the output pipe), it sends NO kill to that number (it may belong to another process now), closes its ends of the pipes and says so. It never ends a process by image name or by a pattern, and neither should an agent: a hung test waits for its own time limit (AGENTS.md, "Builders work in a separate copy").
Test classes (work order 99): before any run the runner checks every test_*.py file with docs/shared-harness/check_test_classes.py. A test class that starts after the module-level call of unittest.main() never runs: the run stops with exit 2, `RUN_TESTS ERROR: ...` and the file and line.
Gap warning (work order 102, issue #71): a job of the slow tier (test-tiers.json "slow", with its shards) that has no recorded time in test-timings.json is named in one `WARNING` line before the run (not a failure): it would get the 180 s default limit, which a busy machine can exceed. Record the time by hand (a run alone, `--only FILE --jobs 1`).
Temp roots (work order 106, issue #74): every test child (every file, every shard, every retry run) gets its OWN temp root: a new folder `run-tests-XXXXXX` under the temp folder of the runner, and TEMP, TMP and TMPDIR of the child point to it. Why per child and not per run: a leak is attributed to its file, the disk never holds the leaks of the whole run at once (the root goes when its file ends), and parallel files cannot touch each other's folders. The runner removes the root when the child has ended: after a pass, a failure, a timeout (after killTree: the process tree of its own child has ended first) and when the run is interrupted (SIGINT, SIGTERM, SIGHUP: it ends the process trees of its own children by PID, then removes the roots; a last 'exit' hook removes what is left). It removes ONLY the roots it created itself (it keeps the list; a path is never built by a pattern, never a folder that is not a direct `run-tests-` child of the temp folder). The removal is BOUNDED (review 106): `rm` itself never retries (maxRetries 0, its retries nest per folder level) and the runner makes 3 tries 300 ms apart per root, so a held root costs about 1 s however deep the held file lies. A root that cannot be removed (a process still holds something below it) gets a `WARNING temp root NAME of FILE ...` line at once, is kept in a list, gets one more bounded round at the end of the run (a second WARNING if it stays), and is named in the last temp line. After a HARD end of the runner itself (taskkill of the runner, a crash without the exit hook) the roots of the running children stay in the temp folder with no record: remove such `run-tests-XXXXXX` folders by their exact name, only when no run is active. Before the removal it counts the entries (top level, and all files and folders) and the bytes. The run prints ONE line: `TEMP: tests left N entries (M files and folders, S MB) in their temp roots, removed by the runner; ten largest: file n (size), ...; TEMP LEFT BEHIND: 0` (or the names of the roots that could not be removed). A leaking test is seen by that line. Env RUN_TESTS_KEEP_TEMP is not offered: the roots always go.
Work order 109 (issue #72): (1) a root that a late process makes AGAIN after its removal is found at the end of the run (exact paths of the run, one bounded removal): a `WARNING temp root ... was made again` line, and the temp line says `RECREATED AFTER THE REMOVAL by a late process: ...`. (2) The limit of a file scales with the load: when the limit comes and the machine was 90 % busy or more during the run of the file (all programs), the limit is raised ONCE (x2 at 90 %, x3 at 95 %; review 109 L7: the runner's own default load is about 87 %), with an `EXTENDED file: ...` line; a recorded time cannot do that (it only lowers a limit). A file that runs out of the raised limit is still retried alone. (3) A failure whose output holds `solver_timeout` or `wall-clock guard of the replay` (the replay rig reached the solver limit of turn.py under load) is retried alone like a TimeoutExpired. (4) killTree: exit 128 of taskkill is worded as what it says (a process of the tree had already ended; it is also the answer when taskkill ended the tree) and the child is ended once more through its handle (child.kill()) when it still runs.
Every run ends with the 10 slowest files and one line about the machine load. Worktree mode: in a builder worktree (no .venv, no local data) the main folder's venv is used and
TOS_SHOTS / TOS_CELLS_DATA default to the main folder's phone/screenshots and phone/datasets/cells (read only). On a machine that is not the PC a run in the main folder reads its own copy
of the saved answers, with the names of that machine (issue #176, `SAVED ANSWERS` line, savedAnswers below). The test processes run with
FREEZE_CACHE=strict: a stale subprocess cache FAILS with a clear message instead of starting the real solver (slow, and a wall-clock search
budget that fails under load). Regenerate with `node docs/shared-harness/regen-test-caches.js`.
Single tests (work order 135, issue #86): every Python file runs through py_report.py, which writes the result of each test; the lines of a JavaScript file are read from its output (per-test.js).
  - `SKIPPED TESTS` lines after the table: how many tests did NOT run, by reason, on every machine (a missing recording is a skip with a count, never a silent pass). A file whose tests were all
    skipped shows SKIP, not PASS, and the last line gives the number. The exit code does not change.
  - platform-skips.json names the tests that cannot run on this platform (platform.js: exact names, a reason, no patterns). They are left out, counted and printed (`PLATFORM SKIP`). The list is
    read and checked by ONE function (platform.js, loadSkips) at the start of every run, on every platform: an entry without its file or test, or an entry that would leave anything out on
    Windows, stops the run (exit 2); a name that its file did not report as skipped is a failure. On Windows (the merge machine) no file and no test is ever left out (review 135, H1).
  - The LAST line carries the platform skips on every machine (review 135, M3): `RUN_TESTS PASS (full; N platform skips: F files, T tests, S steps)`: F whole files and T single tests that
    this run left out by the list, S steps of harness-check.js that the list leaves out on this platform (this program runs no step). On Windows all are 0. Tests that were skipped for
    another reason (a recording that is not here) stand before it: `, K tests skipped`.
  - The run knows by itself what it planned: a planned job without exactly one result, or a planned test of a Python file that has no result although its file ended with exit 0
    (`not-run`), makes the run `RUN_TESTS INCOMPLETE` (exit 3), never PASS.
  - `RECORDINGS` line: how many tests ran although they looked in vain for a recording (py_report.py, `missing`); the JSON names them. Some code looks for an optional file, so this is a number to
    compare, not a failure: remote-run.js and compare-results.js judge it.
  --json PATH (or env RUN_TESTS_JSON, which harness-check.js passes on): the result of every test, the commit and the state of the working tree as JSON. PATH is a new file, or a folder
    (then the name is made from the commit, the tier, the platform and the time). compare-results.js compares two of them; remote-run.js brings one from the second machine.
  --skipped-on PLATFORM (win32, darwin, linux): only the files that hold a test which platform-skips.json leaves out on that platform (what the second machine cannot show). The last line
    says that this is a PART of the tier.
Tier data: docs/shared-harness/test-tiers.json ({"slow": [relative paths], "skip": [files that match the name pattern but are not tests], "shards": {relative path of a unittest file: number of parallel shards}, "needsMainFolder": [files that cannot pass in a builder worktree], "smoke": [files that --changed always runs]}). A file that is not listed is fast; keep each fast file under about 5 s.
Discovery: test_*.py, test-*.js under the repository (not .git, node_modules, .venv, phone/screenshots, build, .gradle, *.bak*), plus verify.js.
A folder whose name starts with a dot is entered only when git tracks a file in it (issue #105): a scratch copy of the tree (`.scratch`) has test files with the names of the real ones. The
`NOT SEARCHED` line names the folders that are left out; `--changed` does not see their files either. `git add` of one file makes such a folder count.
The phone app (work order 121, issue #82): the Gradle tests of android/ are in NO tier here (they need the Android SDK and a filled Gradle cache). Run them with `node docs/shared-harness/harness-check.js --android`.
In --changed a changed file under android/ that no test file reaches does not select the full tier; one `ANDROID: ...` line names the number of these files and the command.
Tests of the runner itself: node docs/shared-harness/test-run-tests.js
*/
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const platformList = require('./platform.js');
const perTest = require('./per-test.js');
const { SKIP_DIRS, isTestName, isTestPath, jobNames } = require('./tier-names.js');   // review 135, M3: the name rule and the job names, shared with remote-run.js

const ROOT = path.resolve(__dirname, '..', '..');

function walk(dir, out, how) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const name = path.relative(how.root, path.join(dir, entry.name)).replace(/\\/g, '/');
    if (entry.isDirectory()) {
      if (how.known && entry.name.startsWith('.') && !SKIP_DIRS.has(entry.name) && !how.known.has(name)) { how.left.push(name); continue; }
      if (!SKIP_DIRS.has(entry.name)) walk(path.join(dir, entry.name), out, how);
    } else if (isTestName(entry.name)) {
      out.push(name);
    }
  }
  return out;
}

// Issue #105: the folders whose name starts with a dot and that hold a tracked file (.agents, .codex, .pi). Another one is a scratch copy of a builder or of a reviewer: its test files have the names
// of the real ones, and `--only NAME` ran the old copy too. null: git has no answer (then every folder is entered, as before).
function trackedDotFolders(root) {
  const files = gitLines(root, ['ls-files']);
  return files && new Set(files.flatMap(file => file.split('/').slice(0, -1).map((name, index, all) => (name.startsWith('.') ? all.slice(0, index + 1).join('/') : ''))).filter(Boolean));
}

/** The test files of the checkout. `left` collects the folders that are not entered: untracked, and the name starts with a dot. */
function discover(root = ROOT, left = []) {
  return [...walk(root, [], { root, left, known: trackedDotFolders(root) }), 'verify.js'].sort();
}

function loadTiers() {
  try { return JSON.parse(fs.readFileSync(path.join(__dirname, 'test-tiers.json'), 'utf8')); }
  catch (_) { return { slow: [], skip: [] }; }
}

// Repository venv when intact, else the python on PATH (python3 here can be an embedded build).
// A builder worktree has no .venv and no local data: use the main folder's venv, read-only (see worktree mode below).
// The answer does not change during a run, and `plan` asks once for each Python file (a git process each time: 168 of them before work order 135).
let mainMemo = '';
function mainFolder() {
  if (!mainMemo) mainMemo = findMainFolder();
  return mainMemo;
}
function findMainFolder() {
  const r = spawnSync('git', ['-C', ROOT, 'rev-parse', '--path-format=absolute', '--git-common-dir'], { encoding: 'utf8' });
  if (r.status !== 0) return ROOT;
  const main = path.dirname(path.resolve(r.stdout.trim()));
  const same = (a, b) => (process.platform === 'win32' ? a.toLowerCase() === b.toLowerCase() : a === b);   // drive letter and folder case do not matter on Windows
  return same(path.resolve(main), ROOT) ? ROOT : main;
}

function pythonCommand() {
  let venv = path.join(ROOT, '.venv');
  if (!fs.existsSync(path.join(venv, 'pyvenv.cfg'))) venv = path.join(mainFolder(), '.venv');
  for (const exe of [path.join(venv, 'Scripts', 'python.exe'), path.join(venv, 'bin', 'python')]) {   // Windows, elsewhere
    if (fs.existsSync(exe) && fs.existsSync(path.join(venv, 'pyvenv.cfg'))) return exe;
  }
  return process.platform === 'win32' ? 'python' : 'python3';
}

const TIMINGS_FILE = path.join(__dirname, 'test-timings.json');

function loadTimings() {
  try { return JSON.parse(fs.readFileSync(TIMINGS_FILE, 'utf8')); } catch (_) { return {}; }
}

// Longest first: the files that take longest start first, so no long file starts late and sets the wall time.
function schedule(jobs, timings) {
  const weight = job => (typeof timings[job.file] === 'number' ? timings[job.file] : 5);
  return jobs.slice().sort((a, b) => weight(b) - weight(a) || a.file.localeCompare(b.file));
}

// `entries`: platform-skips.json. `notRun` (work order 135) collects the files that this run leaves out as a whole: {file, why, reason}. `platformName`: tests only.
// On win32 no file is left out by the list, whatever the entries say (platform.js, skipsOf).
function plan(files, tiers, full, entries = [], notRun = [], platformName = process.platform) {
  const slow = new Set(tiers.slow || []);
  const skip = new Set(tiers.skip || []);
  // Files that only work in the main folder (their rule names the main folder's path, e.g. the hook tests). A builder worktree skips them
  // and says so; they run in the main folder after the merge.
  const main = new Set(mainFolder() === ROOT ? [] : tiers.needsMainFolder || []);
  const platform = new Map(files.map(file => [file, platformList.skipsOf(entries, file, platformName).whole]).filter(([, reason]) => reason));
  for (const file of files) {
    if (skip.has(file) || (!full && slow.has(file))) continue;
    if (platform.has(file)) notRun.push({ file, why: 'platform', reason: platform.get(file) });
    else if (main.has(file)) {
      console.log(`SKIP (needs the main folder, worktree run): ${file}`);
      notRun.push({ file, why: 'main folder', reason: 'needs the main folder (test-tiers.json)' });
    }
  }
  const selected = files.filter(file => !skip.has(file) && !main.has(file) && !platform.has(file) && (full || !slow.has(file)));
  const shards = tiers.shards || {};
  const jobs = [];
  for (const file of selected) {
    const count = Number(shards[file]) || 1;
    if (file.endsWith('.py') && count > 1) {   // one long unittest file runs as COUNT parallel shards (shard_unittest.py)
      for (let index = 0; index < count; index++) {
        jobs.push({ file: `${file}#${index + 1}/${count}`, base: file, command: pythonCommand(), args: ['-B', 'docs/shared-harness/shard_unittest.py', file, String(index), String(count)] });
      }
    } else if (file.endsWith('.py')) jobs.push({ file, base: file, command: pythonCommand(), args: ['-B', 'docs/shared-harness/py_report.py', file] });
    else if (file === 'verify.js' && full && Number(tiers.verifyShards) > 1) {   // the slow blocks of verify.js run as parallel shards
      for (let index = 0; index < tiers.verifyShards; index++) jobs.push({ file: `verify.js#${index + 1}/${tiers.verifyShards}`, base: file, command: process.execPath, args: [file, '--full', `--shard=${index}/${tiers.verifyShards}`] });
    } else jobs.push({ file, base: file, command: process.execPath, args: file === 'verify.js' && full ? [file, '--full'] : [file] });
  }
  return jobs;
}

// Environment of every test process. Worktree mode: when the repository root is a builder worktree, saved evidence and the
// cell model are read (read-only) from the main folder unless TOS_SHOTS / TOS_CELLS_DATA are already set.
// BLAS/OpenMP/OpenCV thread pools are limited to 1 thread: the files already run in parallel, so 16 processes with 16 threads each only fight for the cores.
function testEnv(tempRoot) {
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: '1' };
  if (tempRoot) { env.TEMP = tempRoot; env.TMP = tempRoot; env.TMPDIR = tempRoot; }   // work order 106: the temp root of this child
  for (const name of ['RUN_TESTS_JSON', 'RUN_TESTS_REPORT', 'RUN_TESTS_SKIPS']) delete env[name];   // work order 135: they belong to one runner and one child, not to what a test starts
  if (!env.FREEZE_CACHE) env.FREEZE_CACHE = 'strict';
  // Work order 135, outside Windows: some tests start `python` by name, so the interpreter of the run comes first on the PATH. The shell tools of the phone skill call the GNU program
  // `timeout`, which macOS does not have: the stand-in stands at the END of the PATH, so that a real one wins.
  if (process.platform !== 'win32') env.PATH = [...(path.isAbsolute(pythonCommand()) ? [path.dirname(pythonCommand())] : []), env.PATH || '', path.join(__dirname, 'posix-bin')].join(path.delimiter);
  env.TOS_EVAL_SANDBOX = '1';   // tests never write the real review store (review_queue.store refuses it)
  for (const name of ['OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS']) if (!env[name]) env[name] = '1';
  const main = mainFolder();
  if (process.platform !== 'win32' && !env.TOS_SHOTS) env.TOS_SHOTS = path.join(main, 'phone', 'screenshots');   // work order 135: the default of several test files is the path of the PC
  if (main !== ROOT) {
    if (!env.TOS_SHOTS) env.TOS_SHOTS = path.join(main, 'phone', 'screenshots');
    if (!env.TOS_CELLS_DATA) env.TOS_CELLS_DATA = path.join(main, 'phone', 'datasets', 'cells');
  }
  return env;
}

// ---- Issue #176: the saved answers on a machine that is not the PC ---------------------------------------------------------------
// An answer counts only with its evidence, and its evidence has the paths of the PC. So in the clone on the second machine no such answer counted, and 57 tests were red there in every run
// for that one reason. Now a run in the main folder of such a machine makes its OWN copy with the names of that machine (macrun/fix_store.py, as macrun.sh prep does), below a temp root of
// the run, and every test reads it (TOS_REVIEW). The folder itself is only read, and nothing is sent back. Nothing happens on the PC, in a worktree, without saved answers, or when the
// caller gives TOS_REVIEW. Returns null, {problem} or {review, line}. The hook at the exit removes the root (interruptCleanup). options: tests only.
function savedAnswers(options = {}) {
  const { platform = process.platform, root = ROOT, main = mainFolder(), env = process.env, base = realBase(os.tmpdir()) } = options;
  const from = path.join(main, 'phone', 'datasets', 'review');
  if (platform === 'win32' || main !== root || env.TOS_REVIEW || !fs.existsSync(path.join(from, 'labels.csv'))) return null;
  const own = makeTempRoot(base);
  tempState.active.add({ root: own, base });
  const review = path.join(own, 'answers.data', 'review');   // fix_store.py takes only a folder `review` below a folder `*.data`: never the store itself
  fs.cpSync(from, review, { recursive: true });
  const done = spawnSync(pythonCommand(), ['-B', 'docs/shared-harness/macrun/fix_store.py'], { cwd: ROOT, encoding: 'utf8', env: { ...env, PYTHONUTF8: '1', TOS_REVIEW: review,
    TOS_SHOTS: env.TOS_SHOTS || path.join(main, 'phone', 'screenshots'), TOS_CELLS_DATA: env.TOS_CELLS_DATA || path.join(main, 'phone', 'datasets', 'cells') } });
  if (done.status !== 0) return { problem: `the copy of the saved answers did not get the names of this machine (fix_store.py: ${String(done.stderr || done.error).trim().split('\n').pop()})` };
  return { review, line: `SAVED ANSWERS: every test reads a copy for this machine: ${done.stdout.trim().replace(/^saved answers: /, '')}` };
}

// ---- Work order 78: priority, job count, per-file limits -------------------------------------------------------------------------
// Priority: the runner lowers its own priority first, so every process it starts (and every process those start: the Python launcher of a
// venv starts the real interpreter) inherits it; each child also gets the level explicitly. Env RUN_TESTS_PRIORITY=normal or --normal-priority: off.
function priorityLevel(env = process.env, argv = process.argv.slice(2)) {
  if (argv.includes('--normal-priority') || String(env.RUN_TESTS_PRIORITY || '').toLowerCase() === 'normal') return null;
  return os.constants.priority.PRIORITY_BELOW_NORMAL;
}

function setPriority(pid, level) {
  if (level === null || level === undefined) return false;
  try { os.setPriority(pid, level); return true; } catch (_) { return false; }
}

// Default jobs: logical CPUs minus 2 (at least 1). RUN_TESTS_JOBS and --jobs override.
function defaultJobs(cpus = os.cpus().length, env = process.env, argJobs) {
  const wanted = Number(argJobs) || Number(env.RUN_TESTS_JOBS);
  return wanted > 0 ? Math.floor(wanted) : Math.max(1, cpus - 2);
}

// Per-file limit (seconds) from the measured time of the file: 6 x time + 60 s, at least 120 s, at most 900 s; no measure: 180 s. A fixed --timeout wins.
const UNKNOWN_LIMIT_SEC = 180;
function fileLimitSec(file, timings, fixedSec) {
  if (fixedSec > 0) return fixedSec;
  const t = timings[file];
  if (typeof t !== 'number') return UNKNOWN_LIMIT_SEC;
  return Math.min(900, Math.max(120, Math.round(6 * t + 60)));
}

// Work order 102 (issue #71): slow-tier jobs without a recorded time. A file without a time gets the default limit, and the first
// busy-machine run of a long file then ends INCOMPLETE. The gap is named so that the next order records the time. Returns the job names.
function missingTimings(jobs, tiers, timings) {
  const slow = new Set(tiers.slow || []);
  return jobs.filter(job => slow.has(job.base) && typeof timings[job.file] !== 'number').map(job => job.file);
}


// ---- Work order 106 (issue #74): a temp root for every test child, removed by the runner ------------------------------------------------------
const TEMP_PREFIX = 'run-tests-';
const CPU_REPORT_NAME = 'run-tests-cpu-report.json';   // written by cpu_run.py into the root of the child: not counted as a leak
// The files at the top of a root that no test left: the two reports of the runner, and `.ses`, the 51-byte session file that onnxruntime writes on macOS in every process that loads it.
const NOT_A_LEAK = new Set([CPU_REPORT_NAME, perTest.REPORT_NAME, '.ses']);
// State of the run: roots that exist now (the interrupt handler ends their children and removes them), roots that could not be removed, one record per ended child.
const tempState = { active: new Set(), pending: [], log: [], late: [] };

function resetTempState() { tempState.active.clear(); tempState.pending.length = 0; tempState.log.length = 0; tempState.late.length = 0; }

function makeTempRoot(base = os.tmpdir()) {
  return fs.mkdtempSync(path.join(base, TEMP_PREFIX));
}

// Work order 135: outside Windows the temp folder can be a link (macOS: /var is a link to /private/var). A test that compares a path of its own with a resolved one then sees two spellings
// of one folder, so the child gets the real path.
const realBase = base => (process.platform === 'win32' ? path.resolve(base) : fs.realpathSync(path.resolve(base)));

// The only path that this code ever removes: a folder that makeTempRoot made (it is in the list of the run) and that is a direct child of its base with the prefix.
// Never a path from a pattern, never the temp folder itself.
function isOwnRoot(root, base) {
  const full = path.resolve(root);
  return path.dirname(full) === path.resolve(base) && path.basename(full).startsWith(TEMP_PREFIX) && path.basename(full).length > TEMP_PREFIX.length;
}

// Entries below a root, without following a link (a symlink or junction counts as one entry and is never entered).
function measureTree(root) {
  const stats = { top: 0, total: 0, bytes: 0 };
  const walkDir = (dir, depth) => {
    let entries = [];
    try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    for (const entry of entries) {
      if (depth === 0 && NOT_A_LEAK.has(entry.name)) continue;
      if (depth === 0) stats.top++;
      stats.total++;
      const full = path.join(dir, entry.name);
      if (entry.isDirectory() && !entry.isSymbolicLink()) walkDir(full, depth + 1);
      else { try { stats.bytes += fs.lstatSync(full).size; } catch (_) { /* gone */ } }
    }
  };
  walkDir(root, 0);
  return stats;
}

// The removal is BOUNDED (review 106, High): `rm` with maxRetries > 0 retries at EVERY folder level, so the wait grew about 6 times with each folder between the root and
// a held file (134 s one level down, more than 600 s two levels down, silent). Here `rm` itself never retries (maxRetries 0) and this code makes REMOVE_TRIES tries,
// REMOVE_DELAY_MS apart: the longest wait for one root is about (REMOVE_TRIES - 1) x REMOVE_DELAY_MS plus the time of the calls, whatever the depth. `rm` does not follow
// links: a link inside the root is removed, its target stays. options: { tries, delayMs, stats } (tests inject the numbers and read stats.tries).
const REMOVE_TRIES = 3;
const REMOVE_DELAY_MS = 300;
const RM_OPTIONS = { recursive: true, force: true, maxRetries: 0 };
const sleepSync = ms => { try { Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms); } catch (_) { /* no wait */ } };
async function removeRoot(root, base, options = {}) {
  if (!isOwnRoot(root, base)) return false;
  const tries = options.tries || REMOVE_TRIES;
  const delayMs = options.delayMs === undefined ? REMOVE_DELAY_MS : options.delayMs;
  for (let n = 1; n <= tries; n++) {
    if (options.stats) options.stats.tries = n;
    try { await fs.promises.rm(root, RM_OPTIONS); } catch (_) { /* judged by the check below */ }
    if (!fs.existsSync(root)) return true;
    if (n < tries) await new Promise(resolve => setTimeout(resolve, delayMs));
  }
  return false;
}
function removeRootSync(root, base, options = {}) {
  if (!isOwnRoot(root, base)) return false;
  const tries = options.tries || REMOVE_TRIES;
  const delayMs = options.delayMs === undefined ? REMOVE_DELAY_MS : options.delayMs;
  for (let n = 1; n <= tries; n++) {
    if (options.stats) options.stats.tries = n;
    try { fs.rmSync(root, RM_OPTIONS); } catch (_) { /* judged by the check below */ }
    if (!fs.existsSync(root)) return true;
    if (n < tries) sleepSync(delayMs);
  }
  return false;
}

// One more bounded round for the roots that could not be removed (once per call; never by a pattern: only the recorded roots). Returns the roots that are still there.
async function retryPending(pending = tempState.pending, options = {}) {
  const still = [];
  for (const item of pending.splice(0)) if (fs.existsSync(item.root) && !(await removeRoot(item.root, item.base, options))) still.push(item);
  pending.push(...still);
  return still;
}

// Work order 109 (issue #72, review 106): the end check of recreated roots. A process of a test that outlives the removal can make its root again (an empty
// `cells/models` folder, a log file). At the end of the run every root of the run (exact paths from the list of the run, never a pattern) is looked at once more:
// one that exists again gets one bounded removal, a WARNING line, an entry in tempState.late (the temp line names it) and, when it stays, in the pending list
// (TEMP LEFT BEHIND). It cannot see a process that writes after the runner has ended; the cure for that is in the test (wait for its own background process).
async function recheckRoots(log = tempState.log, options = {}) {
  const found = [];
  for (const entry of log) {
    if (!entry.base || !fs.existsSync(entry.root)) continue;
    if (tempState.pending.some(item => item.root === entry.root)) continue;   // already named as stuck
    const item = { root: entry.root, base: entry.base, file: entry.file };
    const gone = await removeRoot(entry.root, entry.base, options);
    tempState.late.push(item);
    found.push(item);
    if (!gone) tempState.pending.push(item);
    console.log(`WARNING temp root ${path.basename(item.root)} of ${item.file} was made again after the runner had removed it (a process of the test outlived the test and wrote into it); ${gone ? 'removed again now' : 'it could not be removed: remove it by this exact name when no run is active'}`);
  }
  return found;
}

// A root that stays gets a WARNING line of its own (the temp line only counts): the name, the file, and what to do.
function warnStuck(item, when) {
  console.log(`WARNING temp root ${path.basename(item.root)} of ${item.file} ${when}: a process still holds something below it (a descendant of the test that outlived it). The runner does not wait longer and never removes it by a pattern; remove it by this exact name when no run is active.`);
}

function formatBytes(bytes) { return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${(bytes / 1024).toFixed(1)} KB`; }

// The one temp line of the run: what the tests left in their roots (before the removal), the ten files with most entries, and what could not be removed.
function tempLine(log = tempState.log, stuck = tempState.pending, late = tempState.late) {
  const per = new Map();
  for (const r of log) {
    const p = per.get(r.file) || { file: r.file, top: 0, total: 0, bytes: 0 };
    p.top += r.top; p.total += r.total; p.bytes += r.bytes;
    per.set(r.file, p);
  }
  const all = [...per.values()];
  const sum = all.reduce((a, p) => ({ top: a.top + p.top, total: a.total + p.total, bytes: a.bytes + p.bytes }), { top: 0, total: 0, bytes: 0 });
  const leaking = all.filter(p => p.top > 0).sort((a, b) => b.total - a.total || b.bytes - a.bytes || a.file.localeCompare(b.file));
  const largest = leaking.slice(0, 10).map(p => `${p.file} ${p.top} (${p.total} files and folders, ${formatBytes(p.bytes)})`).join('; ');
  const behind = stuck.length ? stuck.map(s => path.basename(s.root)).join(', ') : '0';
  return `TEMP: tests left ${sum.top} entries (${sum.total} files and folders, ${formatBytes(sum.bytes)}) in their temp roots, ${stuck.length ? 'removed by the runner except the roots named at the end' : 'removed by the runner'}${leaking.length ? `; ${leaking.length} file(s) leak${leaking.length > 10 ? ', ten largest' : ''}: ${largest}` : ''}${late.length ? `; RECREATED AFTER THE REMOVAL by a late process: ${late.map(item => `${path.basename(item.root)} of ${item.file}`).join(', ')}` : ''}; TEMP LEFT BEHIND: ${behind}`;
}

// Interrupt (SIGINT, SIGTERM, SIGHUP) and the 'exit' hook: end the process trees of the children this runner started (by PID, killTree), then remove their roots.
// Returns the roots that could not be removed. Safe to call twice (the second call finds nothing).
function interruptCleanup() {
  for (const item of tempState.active) if (item.child) { try { killTree(item.child); } catch (_) { /* gone */ } }
  for (const item of [...tempState.active]) { removeRootSync(item.root, item.base); if (fs.existsSync(item.root)) tempState.pending.push(item); tempState.active.delete(item); }
  for (const item of tempState.pending.splice(0)) if (fs.existsSync(item.root) && !removeRootSync(item.root, item.base)) tempState.pending.push(item);
  return tempState.pending.map(item => item.root);
}

let signalsInstalled = false;
function installInterruptCleanup() {
  if (signalsInstalled) return;
  signalsInstalled = true;
  for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
    process.on(sig, () => {
      const stuck = interruptCleanup();
      console.log(`RUN_TESTS INTERRUPTED (${sig}): the process trees of the own children ended by PID, their temp roots removed; TEMP LEFT BEHIND: ${stuck.length ? stuck.map(r => path.basename(r)).join(', ') : '0'}`);
      process.exit(sig === 'SIGINT' ? 130 : 143);
    });
  }
  process.on('exit', interruptCleanup);   // last resort (an error, process.exit): the children of the run must not outlive it with their roots
}

// ---- running ---------------------------------------------------------------------------------------------------------------------
function cpuWrap(job, reportFile) {
  const wrapper = path.join(__dirname, 'cpu_run.py');
  return { ...job, command: pythonCommand(), args: ['-B', wrapper, reportFile, '--', job.command, ...job.args] };
}

// ---- Work order 109 (issue #72): the limit of a file scales with the load of the machine ------------------------------------------------------
// Five files (taps_88, ladder, test-worktree.js and two shards) ran out of their limit under a heavy load although they need 7 to 60 s alone: at below-normal priority
// a file can get a few percent of the CPU. A recorded time cannot help (it would lower the limit). So when the limit of a file comes and the machine was busy during
// its run, the limit is extended ONCE: x2 at 90 % busy or more, x3 at 95 % or more (all programs, from the CPU times of the machine between the start of the file and the limit).
// Why these steps (review 109, L7): with the default jobs (CPUs minus 2) the runner's own tests can make about 87 % busy, so a step below 90 % would raise limits with no other program
// at work; the heavy loads that this is for were 98 %. Cost: a hang is ended later, only on a busy machine: at most x3 for the first run and x3 for the run alone (limit at most 900 s:
// about 90 minutes in the worst case, before this about 30). A file that passes after a raise is PASS with an `EXTENDED` line (not SLOW): read that line, harness-check.js prints it.
// A file that runs out of the extended limit is still not a verdict (it runs once more alone).
const LOAD_STEPS = [[0.95, 3], [0.9, 2]];
function loadFactor(busy) {
  for (const [from, factor] of LOAD_STEPS) if (busy >= from) return factor;
  return 1;
}
function busyBetween(before, after) {
  return (after.busy - before.busy) / Math.max(1, after.all - before.all);
}

function runOne(job, timeoutMs, options = {}) {
  return new Promise(resolve => {
    const started = Date.now();
    // Work order 106: this child's own temp root (TEMP, TMP, TMPDIR), made under the temp folder of the runner (options.tempBase: tests of the runner).
    let base = String(options.tempBase || os.tmpdir());
    let root;
    try { base = realBase(base); root = makeTempRoot(base); } catch (error) { resolve({ ...job, code: 127, ms: Date.now() - started, output: `RUN_TESTS: cannot make a temp root under ${base}: ${error.message}` }); return; }
    const item = { root, base, file: job.file, child: null };
    tempState.active.add(item);
    // Ends the life of the root: counts what the child left, removes it (after the child and its tree have ended), records a root that stays.
    const closeRoot = async () => {
      const stats = measureTree(root);
      tempState.log.push({ file: job.file, root, base, ...stats });
      const removal = { tries: 0 };
      const gone = await removeRoot(root, base, { ...options.remove, stats: removal });
      tempState.active.delete(item);
      if (!gone) { tempState.pending.push({ root, base, file: job.file }); warnStuck({ root, file: job.file }, 'could not be removed (it is tried once more at the end of the run)'); }
      return { ...stats, removed: gone, root, tries: removal.tries };
    };
    let reportFile = null;
    let spawnJob = job;
    if (options.cpu) {
      reportFile = path.join(root, CPU_REPORT_NAME);
      spawnJob = cpuWrap(job, reportFile);
    }
    // Outside Windows the child leads its own process group, so that a timeout can end the group (its descendants) by the group ID, never by name.
    const env = testEnv(root);
    // job.direct (py-report-ab.js): the file runs as before work order 135, without a report and without the probes (py_report.install does nothing when it gets neither variable)
    const isPython = !job.direct && (job.args || []).some(arg => /(^|[\\/])(py_report|shard_unittest)\.py$/.test(arg));
    const report = path.join(root, perTest.REPORT_NAME);
    if (isPython) {   // work order 135: py_report.py and shard_unittest.py read these two and remove them before the test starts
      env.RUN_TESTS_REPORT = report;
      env.RUN_TESTS_SKIPS = JSON.stringify(Object.fromEntries(job.skips || []));
    }
    const child = spawn(spawnJob.command, spawnJob.args, { cwd: ROOT, env, detached: process.platform !== 'win32' });
    item.child = child;
    setPriority(child.pid, options.priority);
    let output = '';
    let timedOut = false;
    let killNote = '';
    child.stdout.on('data', chunk => { output += chunk; });
    child.stderr.on('data', chunk => { output += chunk; });
    const loadStart = machineTimes();
    let extended = 0;
    const onLimit = () => {
      // Work order 109: a busy machine extends the limit once (see loadFactor). options.busyOf (tests) replaces the measurement.
      const busy = options.busyOf ? options.busyOf() : busyBetween(loadStart, machineTimes());
      const factor = extended ? 1 : loadFactor(busy);
      if (factor > 1) {
        extended = timeoutMs * (factor - 1);
        console.log(`EXTENDED ${job.file}: the machine was ${(busy * 100).toFixed(0)} % busy during the run; the limit of ${Math.round(timeoutMs / 1000)} s is raised to ${Math.round(timeoutMs * factor / 1000)} s (once)`);
        timer = setTimeout(onLimit, extended);
        return;
      }
      timedOut = true;
      killNote = killTree(child);
      console.log(`TIMEOUT ${job.file}: no result after ${Math.round((timeoutMs + extended) / 1000)} s${extended ? ' (limit raised once for a busy machine)' : ''}; ${killNote}`);
    };
    let timer = setTimeout(onLimit, timeoutMs);
    const cpuSeconds = () => {
      if (!reportFile) return undefined;
      try { return JSON.parse(fs.readFileSync(reportFile, 'utf8')).cpu; } catch (_) { return undefined; }   // the file is part of the root: removed with it
    };
    let settled = false;
    child.on('error', error => {
      // 'error' also comes when a kill of a RUNNING child fails: then the child lives and may hold its root; wait for 'close'. Only a child that never started ends here.
      if (child.pid !== undefined && child.exitCode === null && child.signalCode === null) { output += `\nRUN_TESTS: error event of a running child: ${error.message}\n`; return; }
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      closeRoot().then(temp => resolve({ ...job, code: 127, ms: Date.now() - started, output: String(error), temp }));
    });
    child.on('close', code => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (killNote) output += `\nRUN_TESTS: ${killNote}\n`;
      const cpu = cpuSeconds();
      if (isPython && code === 0 && !timedOut && !fs.existsSync(report)) {   // work order 135: py_report.py writes a report at every normal end, so this file ended in the middle (os._exit)
        code = 1;
        output += '\nRUN_TESTS: exit 0, but the file ended before its report was written: not a pass\n';
      }
      const single = perTest.collect(isPython ? report : '', output);   // before the root goes
      closeRoot().then(temp => resolve({ ...job, code: timedOut ? 124 : code, ms: Date.now() - started, output, timedOut, killNote, cpu, temp, ...single }));
    });
  });
}

// A killed wrapper or launcher must not leave its children running (they would keep the CPU and the next run would be slow).
// Work order 99 (issue #69): only the process tree of THIS child, by process ID. Never by image name or pattern: on 2026-12-20 a kill of every process with the
// image name of the JavaScript runtime ended every agent session on the machine. Returns the sentence that goes into the output.
// deps (tests only): { platform, taskkill(pid) } so that the Windows branch runs on any machine against a fake child and a fake taskkill (work order 109).
function killTree(child, deps = {}) {
  const pid = child.pid;
  const platform = deps.platform || process.platform;
  const closePipes = () => { for (const stream of [child.stdout, child.stderr]) { try { stream.destroy(); } catch (_) { /* gone */ } } };
  // Review 99, Medium: when the child has already ended, its number may belong to another process now (Node closed its handle at the exit). Never run taskkill or
  // a group kill on it. What can still hold the run is a descendant that keeps the output pipe open: close our ends of both pipes, so that the result comes.
  if (child.exitCode !== null || child.signalCode !== null) {
    closePipes();
    return `its own child PID ${pid} had already ended when the limit came (exit ${child.exitCode === null ? child.signalCode : child.exitCode}); a descendant that keeps the output pipe open may still run; NO kill was sent to that number (it may belong to another process now), the pipes were closed so that the result comes; no process was ended by image name`;
  }
  if (platform === 'win32') {
    try {
      const done = deps.taskkill ? deps.taskkill(pid) : spawnSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
      if (done.status === 0) return `ended the process tree of its own child (PID ${pid} and its descendants, taskkill /PID ${pid} /T /F); no process was ended by image name`;
      if (done.status === 128) {
        // Review 99 round 2 (issue #72): exit 128 does NOT mean that the child had ended. taskkill also gives 128 when ONE DESCENDANT ended while it went through the tree;
        // the root was alive and was ended by it. A test that starts short-lived subprocesses gets this most of the time. So the text says only what 128 says, and the
        // child is ended through the handle that Node holds (child.kill(): not through the number, so it cannot reach another process) when it still runs.
        let again = 'the child had ended';
        if (child.exitCode === null && child.signalCode === null) {
          try { child.kill(); again = 'the child was ended once more through its process handle (child.kill())'; } catch (_) { again = 'the child could not be ended through its process handle'; }
        }
        closePipes();   // a descendant that survived may hold the output pipe: close our ends so that the result comes
        return `taskkill /PID ${pid} /T /F gave exit 128 (a process of the tree had already ended; taskkill also says this when it ended the tree itself); ${again}; a descendant may still run; the pipes were closed so that the result comes; no process was ended by image name`;
      }
      try { child.kill(); } catch (_) { /* gone */ }
      return `taskkill /PID ${pid} /T /F failed (exit ${done.status}); ended only its own child PID ${pid} through its process handle, descendants may remain; no process was ended by image name`;
    } catch (error) {
      try { child.kill(); } catch (_) { /* gone */ }
      return `taskkill could not run (${error.message}); ended only its own child PID ${pid} through its process handle; no process was ended by image name`;
    }
  }
  // Work order 135: a descendant that was started detached leads a group of its own, so the end of the child's group does not reach it (Windows finds it by its parent ID). The table is
  // read while the child still runs: once a parent has ended, its children belong to init and the link is gone. Not reached: a process that starts between the reading and the end.
  const tree = platformList.descendantsOf(pid, platformList.processTable() || []);   // no table: the group of the child is still ended below
  let group = true;
  try { process.kill(-pid, 'SIGKILL'); }   // the child leads its own process group (spawn detached): the group ID is the child's PID
  catch (_) { group = false; try { child.kill('SIGKILL'); } catch (_) { /* gone */ } }
  // What is left of the tree has a group of its own: ended by its process ID, when that number still is the process that was read (the same start time).
  const now = tree.length ? platformList.processTable() || [] : [];
  const left = tree.filter(p => now.some(q => q.pid === p.pid && q.start === p.start));
  for (const p of left) { try { process.kill(p.pid, 'SIGKILL'); } catch (_) { /* gone */ } }
  return `ended the process tree of its own child (PID ${pid}, ${group ? 'its process group' : 'its process group could not be ended'}, ${left.length} descendant(s) outside the group), by process ID; no process was ended by name`;
}

async function runAll(jobs, concurrency, limitOf, options = {}) {
  const results = [];
  let next = 0;
  async function worker() {
    while (next < jobs.length) {
      const job = jobs[next++];
      results.push(await runOne(job, limitOf(job) * 1000, options));
    }
  }
  await Promise.all(Array.from({ length: Math.max(1, concurrency) }, worker));
  return results;
}

// A timed-out file is not yet a verdict (work order 78): it runs once more, alone. Passes: SLOW (machine busy), green. Times out again: TIME (hang, red).
// The same holds for a file that failed because a time limit INSIDE the test ran out (Python TimeoutExpired, "timed out"): a lower priority on a
// saturated machine can starve a child process of the test for minutes. Any other failure (assertion, error) is never retried.
const OWN_TIMEOUT = /TimeoutExpired|timed out|TimeoutError|ETIMEDOUT|deadline exceeded|solver_timeout|wall-clock guard of the replay/i;   // work order 109: also the solver limit of the replay rig (turn.py --solver-seconds), which a starved process reaches
function retryable(result) {
  return result.code !== 0 && (result.timedOut || OWN_TIMEOUT.test(String(result.output).split('\n').slice(-60).join('\n')));
}

async function retryTimeouts(results, limitOf, options = {}) {
  for (let index = 0; index < results.length; index++) {
    const first = results[index];
    if (!retryable(first)) continue;
    const again = await runOne(first, limitOf(first) * 1000, options);
    results[index] = again.code === 0
      ? { ...again, slow: true, firstMs: first.ms, firstTimedOut: first.timedOut, firstKillNote: first.killNote }
      : { ...again, firstMs: first.ms, firstTimedOut: first.timedOut, firstKillNote: first.killNote };
  }
  return results;
}

// Work order 99, part D: a test class below the module-level unittest.main() never runs (reviews found whole files that were green and tested nothing).
// check_test_classes.py reads every test_*.py file with `ast`; this returns the text of the findings, or '' when there are none.
function checkTestClasses() {
  const script = path.join(__dirname, 'check_test_classes.py');
  const done = spawnSync(pythonCommand(), ['-B', script, '--root', ROOT], { encoding: 'utf8', windowsHide: true, maxBuffer: 16 * 1024 * 1024 });
  if (done.status === 0) return '';
  if (done.status === 1) return `a test class starts after unittest.main() (it never runs); move the class above the main block:\n${String(done.stdout).trim()}`;
  return `check_test_classes.py could not run (exit ${done.status}): ${String(done.stderr || done.error || '').trim().slice(-400)}`;
}

function machineTimes() {
  return os.cpus().reduce((a, c) => {
    const t = c.times;
    a.busy += t.user + t.sys + t.irq;
    a.all += t.user + t.sys + t.irq + t.idle + t.nice;
    return a;
  }, { busy: 0, all: 0 });
}

function statusOf(r) {
  return r.slow ? 'SLOW' : r.code === 0 ? (perTest.allSkipped(r) ? 'SKIP' : 'PASS') : r.timedOut ? 'TIME' : 'FAIL';   // SKIP (work order 135): no test of the file ran; not a failure and not a pass
}

function table(results, wallMs, extra = {}) {
  const rows = results.slice().sort((a, b) => b.ms - a.ms);
  const line = r => `${statusOf(r)} ${(r.ms / 1000).toFixed(1).padStart(6)} s  exit ${String(r.code).padEnd(3)} ${r.file}${r.slow ? `  (SLOW (machine busy): ${r.firstTimedOut ? 'timed out' : 'a time limit inside the test ran out'} after ${(r.firstMs / 1000).toFixed(0)} s, passed alone)` : ''}${r.killNote || r.firstKillNote ? `  [timeout: ${r.killNote || r.firstKillNote}]` : ''}`;
  const failed = rows.filter(r => r.code !== 0);
  const sum = rows.reduce((s, r) => s + r.ms, 0);
  const lines = rows.map(r => `${line(r)}${typeof r.cpu === 'number' ? `  cpu ${r.cpu.toFixed(1)} s` : ''}`);
  lines.push(`${rows.length} files, ${failed.length} failed, wall ${(wallMs / 1000).toFixed(1)} s, sum ${(sum / 1000).toFixed(1)} s, sum/wall ${(sum / Math.max(1, wallMs)).toFixed(1)}`);
  lines.push('SLOWEST 10 FILES:');
  for (const r of rows.slice(0, 10)) lines.push('  ' + line(r));
  const withCpu = rows.filter(r => typeof r.cpu === 'number');
  if (withCpu.length) {
    const total = withCpu.reduce((s, r) => s + r.cpu, 0);
    lines.push(`CPU: ${total.toFixed(0)} s in total over ${withCpu.length} files (wall ${(wallMs / 1000).toFixed(1)} s); MOST CPU, 15 FILES:`);
    for (const r of withCpu.slice().sort((a, b) => b.cpu - a.cpu).slice(0, 15)) lines.push(`  cpu ${r.cpu.toFixed(1).padStart(6)} s  wall ${(r.ms / 1000).toFixed(1).padStart(6)} s  ${r.file}`);
  }
  const slow = rows.filter(r => r.slow);
  if (slow.length) lines.push(`SLOW (machine busy): ${slow.length} file(s) timed out in the parallel run and passed alone. Not a failure; the machine was busy.`);
  if (extra.load) lines.push(extra.load);
  return lines.join('\n');
}

function loadLine(before, after, wallMs, jobs, priority) {
  const cpus = os.cpus().length;
  const busy = (after.busy - before.busy) / Math.max(1, after.all - before.all);
  return `MACHINE: ${(busy * 100).toFixed(0)} % of ${cpus} logical CPUs busy over the run (all programs), jobs ${jobs}, priority ${priority === null ? 'normal' : 'below normal'}, wall ${(wallMs / 1000).toFixed(1)} s`;
}

// ---- --changed: which test files can see a changed file (work order 78) -----------------------------------------------------------
const CODE_FILE = /\.(js|mjs|cjs|py|sh)$/;
const TEST_FILE = /(^|\/)(test[_-][^/]*\.(py|js)|verify\.js)$/;
const QUOTED = /(["'`])((?:\\.|(?!\1)[^\\\r\n]){1,240})\1/g;
// A change here can change every test file (the runner sets the environment of every test, test-tiers.json decides what runs and how it is sharded).
const GLOBAL_TRIGGERS = ['requirements.txt', 'docs/shared-harness/shard_unittest.py', 'docs/shared-harness/run-tests.js', 'docs/shared-harness/test-tiers.json', 'docs/shared-harness/cpu_run.py',
  'docs/shared-harness/py_report.py', 'docs/shared-harness/per-test.js', 'docs/shared-harness/platform.js', 'docs/shared-harness/platform-skips.json', 'docs/shared-harness/tier-names.js'];
const ANDROID_ONLY = /^android\//;   // work order 121: the Gradle project; its own tests run with harness-check.js --android, not in these tiers
const INERT = /\.md$/i;   // prose: a changed file of this kind that no test reaches selects nothing; any other unreached file selects the full tier

// Comments and docstrings only talk about files, they do not read them: a name in prose must not make an edge (it would link unrelated tests).
function stripProse(text, file) {
  if (file.endsWith('.py')) return text.replace(/^[ \t]*[rRuUbB]?("{3}|'{3})[\s\S]*?\1/gm, '').replace(/^[ \t]*#.*$/gm, '');
  if (/\.(js|mjs|cjs)$/.test(file)) return text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^[ \t]*\/\/.*$/gm, '');
  return text;
}

function gitLines(root, args) {
  const r = spawnSync('git', ['-C', root, ...args], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  return r.status === 0 ? r.stdout.split(/\r?\n/).filter(Boolean) : null;
}

// Files changed against REF: committed since the merge base, working tree and index, untracked. No rename detection: old and new path both count.
function changedFiles(root, ref = 'master') {
  const base = (gitLines(root, ['merge-base', ref, 'HEAD']) || [])[0] || ref;
  const diff = gitLines(root, ['diff', '--name-only', '--no-renames', base]);
  if (diff === null) throw new Error(`git diff against ${ref} failed (is "${ref}" a known ref?)`);
  const untracked = gitLines(root, ['ls-files', '--others', '--exclude-standard']) || [];
  return [...new Set([...diff, ...untracked])].map(f => f.replace(/\\/g, '/')).sort();
}

function repoFiles(root) {
  const tracked = gitLines(root, ['ls-files']) || [];
  const untracked = gitLines(root, ['ls-files', '--others', '--exclude-standard']) || [];
  return [...new Set([...tracked, ...untracked])].map(f => f.replace(/\\/g, '/'));
}

// Static graph. nodes: repository files (plus changed files that no longer exist). Edges of a code file (never of a data file):
//  - require('./x') / import ... from './x': the exact file (x, x.js, x.json, x/index.js);
//  - a Python import (import a.b / from a.b import c, d, also over several lines in brackets; import_module('a.b') and __import__('a.b')): any code file
//    whose path ends with a/b.py, a/b/__init__.py, c.py or d.py (a submodule);
//  - every quoted piece of text that names a file (has an extension, ${...} parts dropped): the file at that path under the file's folder or any
//    parent folder, and every repository file with that base name; the base name match is the careful part (a path built from pieces still matches);
//  - a quoted piece of text that names a folder (a plain word: beside the file; a path with a slash: under the file's folder or any parent folder):
//    every file below that folder for a test; for a library only the data files directly in it (not a folder that contains the file itself).
function buildGraph(root, files, extraPaths = []) {
  const all = [...new Set([...files, ...extraPaths])];
  const set = new Set(all);
  const byBase = new Map();
  const dirs = new Set();
  for (const f of all) {
    const b = f.slice(f.lastIndexOf('/') + 1);
    if (!byBase.has(b)) byBase.set(b, []);
    byBase.get(b).push(f);
    for (let i = f.indexOf('/'); i >= 0; i = f.indexOf('/', i + 1)) dirs.add(f.slice(0, i));
  }
  const underDir = new Map();
  const below = dir => {
    if (!underDir.has(dir)) underDir.set(dir, all.filter(f => f.startsWith(dir + '/')));
    return underDir.get(dir);
  };
  const edgeCache = new Map();
  const byStem = new Map();
  for (const f of all) {
    const dot = f.lastIndexOf('.');
    const key = dot > f.lastIndexOf('/') ? f.slice(0, dot) : f;
    if (!byStem.has(key)) byStem.set(key, []);
    byStem.get(key).push(f);
  }
  const norm = (dir, rel) => path.posix.normalize(dir ? `${dir}/${rel}` : rel);

  function edges(file) {
    if (edgeCache.has(file)) return edgeCache.get(file);
    const out = new Map();   // target -> 'load' (require / import) or 'name' (a mentioned file or folder)
    edgeCache.set(file, out);
    if (!CODE_FILE.test(file) || !fs.existsSync(path.join(root, file))) return out;
    let text = '';
    try { text = fs.readFileSync(path.join(root, file), 'utf8'); } catch (_) { return out; }
    text = stripProse(text, file);
    const dir = path.posix.dirname(file) === '.' ? '' : path.posix.dirname(file);
    const ancestors = [];
    for (let d = dir; ; d = d.includes('/') ? d.slice(0, d.lastIndexOf('/')) : '') { ancestors.push(d); if (d === '') break; }
    const isTest = TEST_FILE.test(file);
    const own = new Set(ancestors.filter(Boolean));   // folders that contain this file: never "read as a whole" by name
    const add = (target, kind) => {
      if (out.get(target) !== 'load') out.set(target, kind);
      if (kind === 'name' && !CODE_FILE.test(target)) {   // the data files of the same stem in the same folder (a sheet .png and its .json)
        const dot = target.lastIndexOf('.');
        for (const sibling of byStem.get(dot > target.lastIndexOf('/') ? target.slice(0, dot) : target) || []) if (sibling !== target && !CODE_FILE.test(sibling) && !out.has(sibling)) out.set(sibling, 'name');
      }
    };
    const addFileAt = (rel, kind = 'name') => { const p = norm('', rel); if (set.has(p)) add(p, kind); };
    if (/\.(js|mjs|cjs)$/.test(file)) {
      for (const m of text.matchAll(/(?:require\(\s*|from\s+|import\s+|import\(\s*)['"](\.{1,2}\/[^'"]*|\.{1,2})['"]/g)) {
        const base = norm(dir, m[1]);
        for (const cand of [base, base + '.js', base + '.json', base + '.mjs', base + '/index.js']) addFileAt(cand, 'load');
      }
    }
    if (file.endsWith('.py')) {
      const addModule = name => {
        const tail = name.replace(/\./g, '/');
        for (const cand of all) if (cand.endsWith('.py') && (cand === `${tail}.py` || cand.endsWith(`/${tail}.py`) || cand.endsWith(`/${tail}/__init__.py`))) add(cand, 'load');
      };
      for (const m of text.matchAll(/^[ \t]*(?:from[ \t]+([A-Za-z_][\w.]*)[ \t]+import[ \t]+(\([^)]*\)|[^\r\n#]+)|import[ \t]+([A-Za-z_][\w.]*(?:[ \t]*,[ \t]*[A-Za-z_][\w.]*)*))/gm)) {
        const names = [];
        if (m[1]) {
          names.push(m[1]);
          for (const n of m[2].replace(/#[^\r\n]*/g, '').replace(/[()]/g, '').split(',')) { const w = n.trim().split(/\s+as\s+/)[0].trim(); if (/^[A-Za-z_]\w*$/.test(w)) names.push(`${m[1]}.${w}`); }
        } else for (const n of m[3].split(',')) names.push(n.trim());
        for (const name of names) addModule(name);
      }
      for (const m of text.matchAll(/\b(?:import_module|__import__)\(\s*(["'])([A-Za-z_][\w.]*)\1/g)) addModule(m[2]);   // work order 128 (issue #77)
    }
    for (const m of text.matchAll(QUOTED)) {
      const pieces = m[2].split(/\$\{[^}]*\}|\{[^}]*\}|%[sd]/);
      for (let piece of pieces) {
        piece = piece.trim().replace(/\\\\/g, '/').replace(/\\/g, '/');
        if (!piece || /\s/.test(piece) || /^[./]*$/.test(piece) || piece.length > 200) continue;
        const last = piece.slice(piece.lastIndexOf('/') + 1);
        if (/\.[A-Za-z0-9]{1,8}$/.test(last) && last.length > 3) {
          for (const d of ancestors) addFileAt(norm(d, piece.replace(/^\.\//, '')));
          for (const f of byBase.get(last) || []) add(f, 'name');
        } else if (/^[\w./-]+$/.test(piece) && piece.length > 1) {
          const rel = piece.replace(/^(\.\.?\/)+/, '').replace(/\/+$/, '');
          if (!rel) continue;
          for (const d of rel.includes('/') ? ancestors : [dir]) {   // a plain word is looked up beside the file only; a path with a slash from every parent folder up to the root
            const cand = norm(d, rel);
            if (dirs.has(cand) && !own.has(cand)) for (const f of below(cand)) if (isTest || (!CODE_FILE.test(f) && !f.slice(cand.length + 1).includes('/'))) add(f, 'name');   // a test may read the whole tree and run or scan code; a library that names a folder (often only to build paths) reads the data files directly in it
          }
        }
      }
    }
    out.delete(file);
    return out;
  }
  return { edges };
}

// For each test file: the first changed file its closure reaches (breadth first, so the shortest chain), or none.
// A changed file (not prose) that NO test closure reaches is an unknown dependency (a path built from pieces, a data file read by a computed name):
// then every test file is selected and `unknown` lists the files (work order 78 round 2, review M1).
// Work order 128 (issue #77): the closure of a test file that itself changed is walked too. Before, its helpers were never `reached`, so a new helper that only changed tests
// load was an UNKNOWN DEPENDENCY and started the full tier. A helper with the name of a test file is read as soon as ONE file of the chain loads it, also when another file
// of the chain mentioned it by name first.
function selectChanged(root, testFiles, changed, options = {}) {
  const changedSet = new Set(changed);
  const files = options.files || repoFiles(root);
  const graph = buildGraph(root, files, changed);
  const smoke = new Set(options.smoke || []);
  const globalHit = changed.find(f => GLOBAL_TRIGGERS.includes(f));
  const selected = [];
  const skipped = [];
  const reached = new Set();
  const whyOf = new Map();
  for (const test of testFiles) {
    if (globalHit) { selected.push({ file: test, why: `${globalHit} changed (can change every test file)` }); continue; }
    let why = changedSet.has(test) ? 'the test file itself changed' : null;
    const parent = new Map([[test, null]]);
    const queued = new Set([test]);
    const queue = [test];
    while (queue.length) {
      const node = queue.shift();
      for (const [next, kind] of graph.edges(node)) {
        if (!parent.has(next)) {
          parent.set(next, node);
          if (changedSet.has(next)) {
            reached.add(next);
            if (!why) {
              const chain = [];
              for (let n = next; n; n = parent.get(n)) chain.unshift(path.posix.basename(n));
              why = `${next} changed (${chain.join(' -> ')})`;
            }
          }
        }
        if (!queued.has(next) && (kind === 'load' || !TEST_FILE.test(next))) { queued.add(next); queue.push(next); }   // a test file that is only mentioned by name (ocr_cache.py hashes them) is not read further
      }
    }
    if (changedSet.has(test)) reached.add(test);
    if (!why && smoke.has(test)) why = 'smoke set (always runs)';
    if (why) selected.push({ file: test, why }); else skipped.push({ file: test, why: 'no changed file in its dependency closure' });
  }
  const unreached = globalHit ? [] : changed.filter(f => !reached.has(f) && !INERT.test(f));
  const unknown = unreached.filter(f => !ANDROID_ONLY.test(f));
  if (unknown.length && testFiles.length) {
    const why = `UNKNOWN DEPENDENCY: ${unknown.slice(0, 3).join(', ')}${unknown.length > 3 ? ` and ${unknown.length - 3} more` : ''} (no test closure reaches it: full tier)`;
    for (const x of skipped) selected.push({ file: x.file, why });
    skipped.length = 0;
  }
  return { selected, skipped, unknown, android: changed.filter(f => ANDROID_ONLY.test(f) && !INERT.test(f)) };
}

function printChanged(changed, ref, result, total) {
  console.log(`CHANGED against ${ref}: ${changed.length} file(s)${changed.length ? '\n  ' + changed.slice(0, 40).join('\n  ') + (changed.length > 40 ? `\n  ... ${changed.length - 40} more` : '') : ''}`);
  for (const file of result.unknown || []) console.log(`UNKNOWN DEPENDENCY: ${file} (full tier)`);
  if ((result.android || []).length) console.log(`ANDROID: ${result.android.length} changed file(s) under android/; the Gradle tests are not in these tiers: run node docs/shared-harness/harness-check.js --android`);
  console.log(`RUN ${result.selected.length} of ${total} test files:`);
  for (const s of result.selected) console.log(`  run  ${s.file}: ${s.why}`);
  console.log(`SKIPPED ${result.skipped.length} test files (${result.skipped.length ? result.skipped[0].why : 'none'}):`);
  for (const s of result.skipped) console.log(`  skip ${s.file}`);
}

// The last line and the exit code (work order 78 round 2, review M2). A file that passed only on the second run (SLOW, machine busy) did not prove its
// test in the normal run: in the merge check (--full, not --changed) that is INCOMPLETE (exit 3), never PASS. --fast and --changed pass and name the files.
// Review 135 (M3): the last line carries the platform skips on every machine, and the run is INCOMPLETE when it holds less than it planned.
//   planned: the names of the jobs that this run planned (main gives them; without the list the results are taken as they are: unit tests of this function)
//   skips: {files, steps}: whole files that the list left out of this run, steps of harness-check.js that the list leaves out on this platform. The single tests are counted from the rows.
function finalVerdict(results, { full, changedMode, changedNote = '', planned = null, skips = {} }) {
  const tier = full ? 'full' : 'fast';
  const failed = results.filter(r => r.code !== 0);
  const slow = results.filter(r => r.slow);
  const names = slow.map(r => r.file).join(', ');
  const rows = status => results.flatMap(r => (r.tests || []).filter(row => row[1] === status).map(row => `${r.file} :: ${row[0]}`));
  const skipped = rows('skip').length;
  changedNote += skipped ? `, ${skipped} test${skipped === 1 ? '' : 's'} skipped` : '';   // named in the SKIPPED TESTS lines
  const count = `; ${platformList.skipCount({ files: skips.files || 0, tests: rows('platform-skip').length, steps: skips.steps || 0 })})`;
  if (failed.length) return { code: 1, line: `RUN_TESTS FAIL (${tier}${changedNote}${slow.length ? `, ${slow.length} SLOW: ${names}` : ''}${count}` };
  const lacking = (planned || []).filter(name => results.filter(r => r.file === name).length !== 1);
  if (lacking.length) return { code: 3, line: `RUN_TESTS INCOMPLETE: ${lacking.length} of ${planned.length} planned job(s) without exactly one result, first ${lacking[0]}: not a pass` };
  const lost = rows('not-run');
  if (lost.length) return { code: 3, line: `RUN_TESTS INCOMPLETE: ${lost.length} planned test(s) have no result although their file ended with exit 0, first ${lost[0]}: not a pass` };
  if (slow.length && full && !changedMode) {
    return { code: 3, line: `RUN_TESTS INCOMPLETE: ${slow.length} files slow, machine busy: run again (${names})` };
  }
  return { code: 0, line: `RUN_TESTS PASS (${tier}${changedNote}${slow.length ? `, ${slow.length} SLOW (machine busy): ${names}` : ''}${count}` };
}

async function main() {
  const argv = process.argv.slice(2);
  if (argv.includes('--help') || argv.includes('-h')) {
    const text = fs.readFileSync(__filename, 'utf8');
    console.log(text.slice(text.indexOf('/*') + 3, text.indexOf('*/')).trim());
    return 0;
  }
  const arg = name => { const i = argv.indexOf(name); return i >= 0 ? argv[i + 1] : undefined; };
  const order = checkTestClasses();
  if (order) { console.error(`RUN_TESTS ERROR: ${order}`); return 2; }
  const changedMode = argv.includes('--changed');
  const full = argv.includes('--full') || (changedMode && !argv.includes('--fast'));
  const scratch = [];
  const files = discover(ROOT, scratch);
  if (scratch.length) (argv.includes('--list') ? console.error : console.log)(`NOT SEARCHED (untracked, and the name starts with a dot): ${scratch.join(', ')}`);
  const tiers = loadTiers();
  let entries;
  try { entries = platformList.loadSkips({ files }); } catch (error) { console.error(`RUN_TESTS ERROR: ${error.message}`); return 2; }   // read AND checked: the one way to the list
  const target = arg('--json') || process.env.RUN_TESTS_JSON || '';
  const targetProblem = target ? perTest.targetProblem(target) : '';
  if (targetProblem) { console.error(`RUN_TESTS ERROR: --json: ${targetProblem}`); return 2; }
  const notRun = [];
  let jobs = plan(files, tiers, full, entries, notRun);
  for (const job of jobs) job.skips = [...platformList.skipsOf(entries, job.base).tests];
  let changedNote = '';
  if (changedMode) {
    const next = arg('--changed');
    const ref = next && !next.startsWith('--') ? next : 'master';
    let changed;
    try { changed = changedFiles(ROOT, ref).filter(file => !scratch.some(folder => file.startsWith(`${folder}/`))); } catch (error) { console.error(`RUN_TESTS ERROR: ${error.message}`); return 2; }
    const left = new Set(notRun.map(s => s.file));   // work order 135: a file that this machine leaves out is judged too, so that the run can say when the change needs it
    const bases = [...new Set(jobs.map(job => job.base)), ...left];
    const result = selectChanged(ROOT, bases, changed, { smoke: tiers.smoke || [] });
    const keep = new Set(result.selected.map(s => s.file));
    result.selected = result.selected.filter(s => !left.has(s.file));
    result.skipped = result.skipped.filter(s => !left.has(s.file));
    printChanged(changed, ref, result, bases.length - left.size);
    jobs = jobs.filter(job => keep.has(job.base));
    notRun.splice(0, notRun.length, ...notRun.filter(s => keep.has(s.file)));
    changedNote = `, changed mode: ${result.selected.length} of ${bases.length - left.size} files, NOT the merge check`;
  }
  if (arg('--only')) {
    jobs = jobs.filter(job => job.file.includes(arg('--only')));
    notRun.splice(0, notRun.length, ...notRun.filter(s => s.file.includes(arg('--only'))));
  }
  const other = arg('--skipped-on');
  if (argv.includes('--skipped-on')) {
    if (!platformList.PLATFORMS.includes(other)) { console.error(`RUN_TESTS ERROR: --skipped-on needs one of ${platformList.PLATFORMS.join(', ')}`); return 2; }
    const named = file => entries.some(entry => entry.file === file && !entry.runsOn.includes(other));
    jobs = jobs.filter(job => named(job.base));
    notRun.splice(0, notRun.length, ...notRun.filter(s => named(s.file)));
    changedNote += `, only the files of --skipped-on ${other}: a PART of the tier`;   // review 135, L4
  }
  if (argv.includes('--list')) { console.log(jobs.map(job => job.file).join('\n')); return 0; }
  const concurrency = defaultJobs(os.cpus().length, process.env, arg('--jobs'));
  const fixed = Number(arg('--timeout')) || 0;
  const timings = loadTimings();
  const gaps = missingTimings(jobs, tiers, timings);
  if (gaps.length) console.log(`WARNING ${gaps.length} slow-tier file(s) without a recorded time (default limit ${UNKNOWN_LIMIT_SEC} s; record it in test-timings.json): ${gaps.join(', ')}`);
  const limitOf = job => fileLimitSec(job.file, timings, fixed);
  const priority = priorityLevel(process.env, argv);
  setPriority(process.pid, priority);   // children inherit it, including the ones that a Python launcher starts
  const options = { priority, cpu: argv.includes('--cpu') };
  resetTempState();
  installInterruptCleanup();
  const answers = savedAnswers();   // issue #176
  if (answers && answers.problem) { console.error(`RUN_TESTS ERROR: ${answers.problem}`); return 2; }
  if (answers) { process.env.TOS_REVIEW = answers.review; console.log(answers.line); }   // testEnv gives it to every child
  const git = target ? perTest.gitState(ROOT) : null;
  const started = Date.now();
  const before = machineTimes();
  const results = await runAll(schedule(jobs, timings), concurrency, limitOf, options);
  await retryTimeouts(results, limitOf, options);
  const wall = Date.now() - started;
  const silent = perTest.applyPlatformRows(results, file => platformList.skipsOf(entries, file)).filter(({ file }) => results.every(r => r.base !== file || r.code === 0));
  if (silent.length && !arg('--only')) {   // a file that failed is red already; with --only a shard can be missing
    const text = silent.map(({ file, name }) => `${file} :: ${name}: named in ${platformList.LIST_NAME} for this platform, but the file did not report it as skipped`).join('\n');
    results.push({ file: platformList.LIST_NAME, base: platformList.LIST_NAME, code: 1, ms: 0, output: text, kind: 'lines', tests: [], missing: [] });
  }
  console.log(table(results, wall, { load: loadLine(before, machineTimes(), wall, concurrency, priority) }));
  for (const line of [...perTest.skipLines(results, notRun), perTest.recordingsLine(results)].filter(Boolean)) console.log(line);
  if (tempState.pending.length) await new Promise(resolve => setTimeout(resolve, 1500));   // a root with a file that was still open: one more try at the end
  await retryPending();
  await recheckRoots();   // work order 109: a root that a late process made again
  for (const item of tempState.pending) warnStuck(item, 'is still there after the end of the run');
  console.log(tempLine());
  const failed = results.filter(r => r.code !== 0);
  for (const r of failed) console.error(`\n--- ${r.file} (exit ${r.code}${r.timedOut ? ', timed out twice: the file hangs or the machine is stuck' : ''}) ---\n${r.output.split(/\r?\n/).slice(-25).join('\n')}`);
  if (argv.includes('--record-timings')) {
    // Only files that passed are recorded (a failing file can stop early and look fast); a full run replaces the whole table (no stale keys).
    // A file that needed the retry is not recorded (its time is a busy-machine time).
    const timingsNow = Object.fromEntries(results.filter(r => statusOf(r) === 'PASS').sort((a, b) => a.file.localeCompare(b.file)).map(r => [r.file, Math.round(r.ms / 100) / 10]));
    fs.writeFileSync(TIMINGS_FILE, JSON.stringify({ ...(full && !changedMode ? {} : loadTimings()), ...timingsNow }, null, 1) + '\n');
    console.log(`timings of ${Object.keys(timingsNow).length} passed files recorded in ${path.relative(ROOT, TIMINGS_FILE)}`);
  }
  const skips = { files: notRun.filter(s => s.why === 'platform').length, steps: platformList.stepsLeftOut(entries).length };
  const planned = jobs.map(job => job.file);
  const verdict = finalVerdict(results, { full, changedMode, changedNote, planned, skips });
  if (target) {
    const report = perTest.buildReport({
      platformSkips: { ...skips, tests: results.reduce((sum, r) => sum + (r.tests || []).filter(row => row[1] === 'platform-skip').length, 0) }, environment: perTest.environmentOf(pythonCommand()),
      before: git, after: perTest.gitState(ROOT), layout: mainFolder() === ROOT ? 'main folder' : 'worktree', tier: changedMode ? 'changed' : full ? 'full' : 'fast', filter: arg('--only') || (other ? `--skipped-on ${other}` : ''),
      started: new Date(started).toISOString(), wallMs: wall, jobs: concurrency, verdict, planned, notRun, results, statusOf,
    });
    try { console.log(`JSON: ${perTest.writeReport(target, report)}`); }
    catch (error) { console.error(`RUN_TESTS ERROR: --json: ${error.message}`); console.log(verdict.line); return verdict.code || 2; }
  }
  console.log(verdict.line);
  return verdict.code;
}

if (require.main === module) main().then(code => process.exit(code), error => { console.error(error); process.exit(1); });
module.exports = {
  isTestPath, jobNames, discover, plan, loadTiers, loadTimings, schedule, pythonCommand, testEnv, savedAnswers, runOne, runAll, retryTimeouts, table, statusOf,
  priorityLevel, setPriority, defaultJobs, REMOVE_TRIES, RM_OPTIONS, tempState, resetTempState, interruptCleanup, installInterruptCleanup, makeTempRoot, isOwnRoot, measureTree, removeRoot, retryPending, recheckRoots, tempLine, TEMP_PREFIX, retryable, fileLimitSec, missingTimings, killTree, loadFactor, busyBetween, LOAD_STEPS, checkTestClasses, changedFiles, buildGraph, selectChanged, printChanged, repoFiles, GLOBAL_TRIGGERS, finalVerdict,
};
