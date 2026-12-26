/*
Status: COMPLETE
Purpose: One command for every harness and test check (replaces the command lists repeated in AGENTS.md, CLAUDE.md and the policy).
Usage: node docs/shared-harness/harness-check.js            harness validators, then every test file in the fast tier (about 40-60 s; ends with the 10 slowest files), stop at the first failure
       node docs/shared-harness/harness-check.js --full     the same, then the full tier (slow files and `verify.js --full`; about 3 minutes)
       node docs/shared-harness/harness-check.js --app      syntax checks of the application JS, then the fast tier only (no validators)
       node docs/shared-harness/harness-check.js --android  the phone app in android/ only: its Gradle unit tests and the debug APK (work order 121, issue #82)
       node docs/shared-harness/harness-check.js --preflight  verify repository root, print branch and status (no writes). It passes in the main folder and in a builder's copy (a linked
                                                              worktree of the main folder, work order 156); every other mode runs in the main folder only
Work order 109: a PASS of the test step still prints the `TEMP:` line of the runner and every `WARNING` line (also from the other steps); tests of this file: test-harness-check.js.
Option --android: a separate step. No other option runs it, so the fast tier, the full tier and the merge check need no Android SDK and no Gradle cache. It works in a builder worktree too, because it writes
ignored files below android/ only. It runs Gradle with --offline: the first build on a machine needs the internet (android/README.md). It needs JAVA_HOME (JDK 17). A run without a test result is a failure.
When no input changed, Gradle starts no test and the result files are the ones of an earlier run: the `ANDROID TESTS` line then says `no test ran now` (issue #105). The size of the APK says nothing about its
content: a build that changes an old APK leaves unused space in it, and only a clean build of the same sources gives the smallest one (786,971 against 406,775 bytes).
Run it for each change in android/ and at each merge that touches android/: node docs/shared-harness/watch-job.js NAME -- node docs/shared-harness/harness-check.js --android
Repository root (work order 135, issue #86): on the PC exactly the fixed root, as before. On another platform a second root is accepted only when a local, untracked file in that folder
declares it (platform.js, `rootState`; docs/shared-harness/SECOND-MACHINE.md). There the ONE step that platform-skips.json may name (platform.js, HARNESS_STEPS) is left out and printed, and the
last line says that the run is an early check, not the merge check.
Platform skips (review 135, H1 and M3): the list is read through platform.js `loadSkips` (read and checked in one function) BEFORE the first step; a list that cannot be read or holds a bad entry
is `HARNESS_CHECK FAIL`. An entry is compared with the script of a step (the 4th field of the step), never with its other arguments. On the PC no step is ever left out: the code that leaves one
out does not run on win32. The LAST line carries the numbers on every machine: `HARNESS_CHECK PASS (MODE; N platform skips: F files, T tests, S steps)` (MODE: fast, full, app, android);
F and T come from the last line of the test step (a test step without these numbers is a failure), S is what this run left out itself. On the PC all are 0.
RUN_TESTS_JSON=PATH in the environment: the test step writes the result of every single test there (run-tests.js --json).
Tests are discovered and run in parallel by docs/shared-harness/run-tests.js (tiers in test-tiers.json). Work order 99: a test class that starts after unittest.main() is an error in the validators here and at the start of every run-tests.js run (check_test_classes.py).
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { pythonCommand } = require('./run-tests.js');
const { rootState, loadSkips, skipsOf, skipCount, readSkipCount, HARNESS_STEPS, PC } = require('./platform.js');

const ROOT = path.resolve(__dirname, '..', '..');
const GIT = ['-c', 'safe.directory=C:/Projects/autospinner'];
const RUN_TESTS = 'docs/shared-harness/run-tests.js';

const VALIDATORS = [
  ['shared validator self-test', process.execPath, ['docs/shared-harness/validate-shared-harness.js', '--self-test']],
  ['shared validator', process.execPath, ['docs/shared-harness/validate-shared-harness.js']],
  ['codex harness validator', process.execPath, ['.codex/hooks/validate-harness.js'], '.codex/hooks/validate-harness.js'],   // the 4th field: the script that platform-skips.json may name
  ['test class order (work order 99: no test class after unittest.main())', pythonCommand(), ['-B', 'docs/shared-harness/check_test_classes.py', '--root', '.']],
  ['git diff --check', 'git', [...GIT, 'diff', '--check']]
];
const SYNTAX = ['algorithm.js', 'content.js', 'phone/autospin.js', 'phone/parallel.js']
  .map(file => [`syntax ${file}`, process.execPath, ['--check', file]]);
const FAST_TESTS = ['tests (fast tier)', process.execPath, [RUN_TESTS, '--fast']];
const FULL_TESTS = ['tests (full tier)', process.execPath, [RUN_TESTS, '--full']];

function run(command, args) {
  return spawnSync(command, args, { cwd: ROOT, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
}

function rootOk() {
  return rootState(ROOT).ok;
}

/**
 * Work order 156: the main folder of which `root` is a builder's copy, '' when it is none. AGENTS.md sends every builder into a linked worktree and tells him to run --preflight
 * first; before this, the preflight failed in each of them (`wrong repository root`), so the first command of every work order was a guard that everybody had to ignore.
 * A builder's copy is a linked worktree of the ONE fixed root of the PC, and git itself must say so: `root` is the top folder of a worktree whose common git folder is the `.git`
 * of a folder that rootState accepts WITHOUT a declaration, and `root` is not inside that folder. Another clone, a worktree of another repository, a folder inside a worktree and
 * a declared root of another machine stay refused. Only --preflight asks this: the steps of this file, the validators and the merge check still run in the main folder only.
 * `ask(args)`: git in `root`. `state`: rootState (tests only).
 */
function builderCopy(root, ask, state = rootState) {
  const same = folder => path.win32.normalize(String(folder)).toLowerCase().replace(/\\+$/, '');
  const said = ask(['rev-parse', '--path-format=absolute', '--show-toplevel', '--git-common-dir']);
  const [top, common, ...more] = said.status === 0 ? String(said.stdout).trim().split(/\r?\n/) : [];
  if (!top || !common || more.length || same(top) !== same(root) || path.win32.basename(same(common)) !== '.git') return '';
  const main = path.win32.dirname(path.win32.normalize(common));
  const there = state(main);
  if (!there.ok || there.declared || same(main) === same(root) || same(root).startsWith(`${same(main)}\\`)) return '';
  return main;
}

/** deps (tests only): {root, state: rootState, git(args) -> {status, stdout}}. */
function preflight(deps = {}) {
  const root = deps.root || ROOT;
  const ask = deps.git || (args => spawnSync('git', [...GIT, '-C', root, ...args], { encoding: 'utf8' }));
  const state = (deps.state || rootState)(root);
  const main = state.ok ? '' : builderCopy(root, ask, deps.state);
  if (!state.ok && !main) {
    console.error(`PREFLIGHT FAIL ${state.why}`);
    return 1;
  }
  const branch = ask(['branch', '--show-current']);
  const status = ask(['status', '--short']);
  const kind = state.declared ? ' (declared on this machine: early checks only)' : main ? ` (a builder's copy: a linked worktree of ${main}. Only this preflight passes here: the other modes of harness-check.js, the validators and the merge check run in the main folder)` : '';
  console.log(`root: ${root}${kind}\nbranch: ${(branch.stdout || '').trim()}\nstatus:\n${status.stdout || '(clean)'}`);
  return branch.status === 0 && status.status === 0 ? 0 : 1;
}

// Work order 109: the lines of a step that stay visible on a PASS. A test step prints its timing summary, the `TEMP:` line of the runner (what the tests left in their
// temp roots) and every `WARNING` line (a slow-tier file without a time, a temp root that could not be removed or was made again); any step prints its WARNING lines.
// Before this, a pass hid them (the commander could not read them at the merge of order 106).
const TEST_SUMMARY = /^(\d+ files,|SLOWEST|MACHINE:|SLOW \(machine busy\)|TEMP:|WARNING|EXTENDED |SKIPPED TESTS|PLATFORM SKIP|RECORDINGS:|JSON: |  (PASS|FAIL|TIME|SLOW|SKIP) )/;   // work order 135: what did not run is told on a PASS too
function summaryLines(label, lines) {
  return lines.filter(line => (/^tests/.test(label) ? TEST_SUMMARY.test(line) : /^WARNING/.test(line)));
}

// deps: { mode } the word for the last line. Tests only: { run, ok, state, platform, list } replace the process start, the root check (`state`: the answer of rootState), the platform and
// the file of the skip list (it goes through the same loadSkips), so that the output of a step can be faked.
function all(checks, deps = {}) {
  const platform = deps.platform || process.platform;
  const runStep = deps.run || run;
  const state = deps.state || (deps.ok ? { ok: deps.ok(), declared: false, why: `wrong repository root: ${ROOT}` } : rootState(ROOT));
  if (!state.ok) {
    console.error(`HARNESS_CHECK FAIL ${state.why}`);
    return 1;
  }
  if (state.declared) console.log(`ROOT ${ROOT}: declared on this machine (second machine, early checks only)`);
  let entries;
  try { entries = loadSkips(deps.list ? { file: deps.list } : {}); }   // read AND checked, before the first step (review 135, H1)
  catch (error) { console.error(`HARNESS_CHECK FAIL ${error.message}`); return 1; }
  const count = { files: 0, tests: 0, steps: 0 };
  for (const [label, command, args, script] of checks) {
    // Work order 135: the step that only works on the PC, by the exact name of its script. Never on the PC itself (skipsOf gives nothing there too).
    const reason = platform !== PC && HARNESS_STEPS.includes(script) ? skipsOf(entries, script, platform).whole : null;
    if (reason) { count.steps++; console.log(`PLATFORM SKIP ${label}: ${reason}`); continue; }
    const started = Date.now();
    const result = runStep(command, args);
    const lines = ((result.stdout || '') + (result.stderr || '')).trim().split(/\r?\n/).filter(line => !/^warning: .*CRLF/.test(line));
    // Work order 60: a test step also prints its timing summary (files, wall time, the 10 slowest files); work order 78 adds the machine load line and the SLOW (machine busy) notes.
    const summary = summaryLines(label, lines);
    const last = lines.pop() || '';
    console.log(`${result.status === 0 ? 'PASS' : 'FAIL'} ${label} (exit ${result.status}, ${((Date.now() - started) / 1000).toFixed(1)} s): ${last}`);
    if (summary.length) console.log(summary.join('\n'));
    if (result.status !== 0) {
      process.stderr.write((result.stdout || '') + (result.stderr || ''));
      return 1;
    }
    if (/^tests/.test(label)) {   // review 135, M3: what the test step left out goes into the last line of this run; a test step that does not say it is not a pass
      const verdict = [...lines, last].reverse().find(line => /^RUN_TESTS /.test(line)) || '';   // the line of the runner, also when a warning of the runtime came after it on stderr
      const told = readSkipCount(verdict);
      if (!told) { console.error(`HARNESS_CHECK FAIL ${label}: its last line gives no number of platform skips: ${verdict || last}`); return 1; }
      count.files += told.files;
      count.tests += told.tests;
    }
  }
  if (deps.last && !deps.last()) return 1;   // work order 121: a last condition after all steps, before the PASS line
  console.log(`HARNESS_CHECK PASS (${deps.mode || 'steps'}${state.declared ? ', second machine: an early check, NOT the merge check' : ''}; ${skipCount(count)})`);
  return 0;
}

// Work order 121: the Gradle step of the phone app. Java starts the wrapper directly (as gradlew does), so no shell is necessary for gradlew.bat.
function androidStep(env = process.env) {
  if (!env.JAVA_HOME) return null;   // the java on the PATH can be an old version: never a fallback
  const java = path.join(env.JAVA_HOME, 'bin', process.platform === 'win32' ? 'java.exe' : 'java');
  return ['android (Gradle unit tests and debug APK)', java, ['-classpath', 'android/gradle/wrapper/gradle-wrapper.jar', 'org.gradle.wrapper.GradleWrapperMain',
    '-p', 'android', '--offline', '--no-daemon', '--console=plain', 'testDebugUnitTest', 'assembleDebug']];
}

// The number of tests in the result files of Gradle. Gradle passes when a project has no test at all, so the step counts them.
function countAndroidTests(dir) {
  let names = [];
  try { names = fs.readdirSync(dir).filter(name => name.endsWith('.xml')); } catch (_) { return 0; }
  return names.reduce((sum, name) => {
    const suite = /<testsuite\b[^>]*?\stests="(\d+)"[^>]*?\sskipped="(\d+)"/.exec(fs.readFileSync(path.join(dir, name), 'utf8'));
    return sum + (suite ? Number(suite[1]) - Number(suite[2]) : 0);
  }, 0);
}

/** Issue #105: '' when Gradle ran the tests of the app in this run (`> Task :app:testDebugUnitTest` with no word after it, --console=plain), else what the line must say. */
function notNow(output) {
  const task = /^> Task :app:testDebugUnitTest(?: (\S+))?\s*$/m.exec(output);
  return task && !task[1] ? '' : ` in an EARLIER run: no test ran now (Gradle: ${task ? task[1] : 'it does not name the test task'})`;
}

// deps (tests only): { env, run, results }.
function android(deps = {}) {
  const step = androidStep(deps.env || process.env);
  if (!step) {
    console.error('HARNESS_CHECK FAIL android: JAVA_HOME is not set (JDK 17, see android/README.md)');
    return 1;
  }
  let output = '';
  const start = (command, args) => { const result = (deps.run || run)(command, args); output = String(result.stdout || ''); return result; };
  return all([step], { mode: 'android', run: start, ok: () => true, last: () => {
    const count = countAndroidTests(deps.results || path.join(ROOT, 'android', 'app', 'build', 'test-results', 'testDebugUnitTest'));
    if (count) console.log(`ANDROID TESTS: ${count} passed${notNow(output)}`);
    else console.error('HARNESS_CHECK FAIL android: Gradle ended without an error, but there is no test result');
    return count > 0;
  } });
}

if (require.main === module) {
  const argv = process.argv.slice(2);
  let code;
  if (argv.includes('--preflight')) code = preflight();
  else if (argv.includes('--android')) code = android();
  else if (argv.includes('--app')) code = all([...SYNTAX, FAST_TESTS], { mode: 'app' });
  else if (argv.includes('--full')) code = all([...VALIDATORS, ...SYNTAX, FULL_TESTS], { mode: 'full' });
  else code = all([...VALIDATORS, ...SYNTAX, FAST_TESTS], { mode: 'fast' });
  process.exit(code);
}
module.exports = { VALIDATORS, rootOk, all, preflight, builderCopy, android, androidStep, countAndroidTests, summaryLines, TEST_SUMMARY };
