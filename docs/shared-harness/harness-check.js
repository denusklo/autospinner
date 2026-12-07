/*
Status: COMPLETE
Purpose: One command that runs every harness check (replaces the command lists that were repeated in AGENTS.md, CLAUDE.md, CODEX-RUNBOOK.md and the policy).
Usage: node docs/shared-harness/harness-check.js            run all five checks, stop at the first failure
       node docs/shared-harness/harness-check.js --preflight  verify repository root, print branch and status (no writes)
       node docs/shared-harness/harness-check.js --app        node --check on application JS, recognition signature checks, doc link tests, then node verify.js (about 65 s)
*/
'use strict';

const path = require('path');
const { spawnSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..', '..');
const EXPECTED_ROOT = path.win32.normalize('C:\\Projects\\autospinner').toLowerCase();
const GIT = ['-c', 'safe.directory=C:/Projects/autospinner'];

// python3 on this machine can be an embedded build without the full stdlib; prefer python.
const PYTHON = spawnSync('python', ['--version']).status === 0 ? 'python' : 'python3';

const CHECKS = [
  ['shared validator self-test', process.execPath, ['docs/shared-harness/validate-shared-harness.js', '--self-test']],
  ['shared validator', process.execPath, ['docs/shared-harness/validate-shared-harness.js']],
  ['codex harness validator', process.execPath, ['.codex/hooks/validate-harness.js']],
  ['hook tests', process.execPath, ['.codex/hooks/test-hooks.js']],
  ['skill and game doc links', PYTHON, ['.agents/skills/tos-phone-tour/scripts/test_skill_docs.py']],
  ['git diff --check', 'git', [...GIT, 'diff', '--check']]
];

function run(command, args) {
  return spawnSync(command, args, { cwd: ROOT, encoding: 'utf8' });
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

const APP_CHECKS = [
  ['syntax algorithm.js', process.execPath, ['--check', 'algorithm.js']],
  ['syntax content.js', process.execPath, ['--check', 'content.js']],
  ['syntax phone/autospin.js', process.execPath, ['--check', 'phone/autospin.js']],
  ['syntax phone/parallel.js', process.execPath, ['--check', 'phone/parallel.js']],
  ['phone/test-signatures.js', process.execPath, ['phone/test-signatures.js']],
  ['skill and game doc links', PYTHON, ['.agents/skills/tos-phone-tour/scripts/test_skill_docs.py']],
  ['verify.js', process.execPath, ['verify.js']]
];

function all(checks = CHECKS) {
  if (!rootOk()) {
    console.error(`HARNESS_CHECK FAIL wrong repository root: ${ROOT}`);
    return 1;
  }
  for (const [label, command, args] of checks) {
    const result = run(command, args);
    const lastLine = ((result.stdout || '') + (result.stderr || '')).trim().split(/\r?\n/).filter(line => !/^warning: .*CRLF/.test(line)).pop() || '';
    console.log(`${result.status === 0 ? 'PASS' : 'FAIL'} ${label} (exit ${result.status}): ${lastLine}`);
    if (result.status !== 0) {
      process.stderr.write((result.stdout || '') + (result.stderr || ''));
      return 1;
    }
  }
  console.log('HARNESS_CHECK PASS');
  return 0;
}

if (require.main === module) process.exit(process.argv.includes('--preflight') ? preflight() : all(process.argv.includes('--app') ? APP_CHECKS : CHECKS));
module.exports = { CHECKS, rootOk };
