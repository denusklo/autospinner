/*
Status: COMPLETE
Purpose: One command for every harness and test check (replaces the command lists repeated in AGENTS.md, CLAUDE.md and the policy).
Usage: node docs/shared-harness/harness-check.js            harness validators, then every test file in the fast tier (about 40-60 s; ends with the 10 slowest files), stop at the first failure
       node docs/shared-harness/harness-check.js --full     the same, then the full tier (slow files and `verify.js --full`; about 3 minutes)
       node docs/shared-harness/harness-check.js --app      syntax checks of the application JS, then the fast tier only (no validators)
       node docs/shared-harness/harness-check.js --preflight  verify repository root, print branch and status (no writes)
Work order 109: a PASS of the test step still prints the `TEMP:` line of the runner and every `WARNING` line (also from the other steps); tests of this file: test-harness-check.js.
Tests are discovered and run in parallel by docs/shared-harness/run-tests.js (tiers in test-tiers.json). Work order 99: a test class that starts after unittest.main() is an error in the validators here and at the start of every run-tests.js run (check_test_classes.py).
*/
'use strict';

const path = require('path');
const { spawnSync } = require('child_process');
const { pythonCommand } = require('./run-tests.js');

const ROOT = path.resolve(__dirname, '..', '..');
const EXPECTED_ROOT = path.win32.normalize('C:\\Projects\\autospinner').toLowerCase();
const GIT = ['-c', 'safe.directory=C:/Projects/autospinner'];
const RUN_TESTS = 'docs/shared-harness/run-tests.js';

const VALIDATORS = [
  ['shared validator self-test', process.execPath, ['docs/shared-harness/validate-shared-harness.js', '--self-test']],
  ['shared validator', process.execPath, ['docs/shared-harness/validate-shared-harness.js']],
  ['codex harness validator', process.execPath, ['.codex/hooks/validate-harness.js']],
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
  return path.win32.normalize(ROOT).toLowerCase() === EXPECTED_ROOT;
}

function preflight() {
  if (!rootOk()) {
    console.error(`PREFLIGHT FAIL wrong repository root: ${ROOT}`);
    return 1;
  }
  const branch = run('git', [...GIT, 'branch', '--show-current']);
  const status = run('git', [...GIT, 'status', '--short']);
  console.log(`root: ${ROOT}\nbranch: ${(branch.stdout || '').trim()}\nstatus:\n${status.stdout || '(clean)'}`);
  return branch.status === 0 && status.status === 0 ? 0 : 1;
}

// Work order 109: the lines of a step that stay visible on a PASS. A test step prints its timing summary, the `TEMP:` line of the runner (what the tests left in their
// temp roots) and every `WARNING` line (a slow-tier file without a time, a temp root that could not be removed or was made again); any step prints its WARNING lines.
// Before this, a pass hid them (the commander could not read them at the merge of order 106).
const TEST_SUMMARY = /^(\d+ files,|SLOWEST|MACHINE:|SLOW \(machine busy\)|TEMP:|WARNING|EXTENDED |  (PASS|FAIL|TIME|SLOW) )/;
function summaryLines(label, lines) {
  return lines.filter(line => (/^tests/.test(label) ? TEST_SUMMARY.test(line) : /^WARNING/.test(line)));
}

// deps (tests only): { run, ok } replace the process start and the root check, so that the output of a step can be faked.
function all(checks, deps = {}) {
  const runStep = deps.run || run;
  if (!(deps.ok ? deps.ok() : rootOk())) {
    console.error(`HARNESS_CHECK FAIL wrong repository root: ${ROOT}`);
    return 1;
  }
  for (const [label, command, args] of checks) {
    const started = Date.now();
    const result = runStep(command, args);
    const lines = ((result.stdout || '') + (result.stderr || '')).trim().split(/\r?\n/).filter(line => !/^warning: .*CRLF/.test(line));
    // Work order 60: a test step also prints its timing summary (files, wall time, the 10 slowest files); work order 78 adds the machine load line and the SLOW (machine busy) notes.
    const summary = summaryLines(label, lines);
    console.log(`${result.status === 0 ? 'PASS' : 'FAIL'} ${label} (exit ${result.status}, ${((Date.now() - started) / 1000).toFixed(1)} s): ${lines.pop() || ''}`);
    if (summary.length) console.log(summary.join('\n'));
    if (result.status !== 0) {
      process.stderr.write((result.stdout || '') + (result.stderr || ''));
      return 1;
    }
  }
  console.log('HARNESS_CHECK PASS');
  return 0;
}

if (require.main === module) {
  const argv = process.argv.slice(2);
  let code;
  if (argv.includes('--preflight')) code = preflight();
  else if (argv.includes('--app')) code = all([...SYNTAX, FAST_TESTS]);
  else if (argv.includes('--full')) code = all([...VALIDATORS, ...SYNTAX, FULL_TESTS]);
  else code = all([...VALIDATORS, ...SYNTAX, FAST_TESTS]);
  process.exit(code);
}
module.exports = { VALIDATORS, rootOk, all, summaryLines, TEST_SUMMARY };
