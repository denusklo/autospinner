/*
Status: COMPLETE
Purpose: The two rules that say which files are test files and which jobs a test file gives (review of work order 135, M3; issue #86). One place for them, without a folder walk and
         without a process, so that two programs count the same thing:
           run-tests.js   finds the test files of the checkout with them (walk, discover) and makes the jobs (plan);
           remote-run.js  counts on THIS machine, from `git ls-tree` of a commit, the jobs that a run on the second machine must hold. The number does not come from the report there.
         test-run-tests.js holds both against discover() and plan() of the real repository.
Nothing here reads or writes a file.
*/
'use strict';

// Folders that hold no test files. build, .gradle: outputs of the Gradle project in android/ (work order 121).
const SKIP_DIRS = new Set(['.git', 'node_modules', '.venv', 'screenshots', '__pycache__', 'portfolio-assets', 'build', '.gradle']);

/** The name of a test file (not its folder): test_*.py, test-*.js; a backup copy is none. */
const isTestName = name => /^test[_-].*\.(py|js)$/.test(name) && !name.includes('.bak');

/** A repository path with forward slashes: is it a test file that discover() of run-tests.js finds? verify.js in the root is one. */
function isTestPath(file) {
  const parts = String(file).split('/');
  const name = parts.pop();
  return file === 'verify.js' || (!parts.some(dir => SKIP_DIRS.has(dir)) && isTestName(name));
}

/** The names of the jobs of one file: the shards of a unittest file (test-tiers.json "shards"), the shards of verify.js in the full tier ("verifyShards"), else the file itself. */
function jobNames(file, tiers, full) {
  const count = file === 'verify.js' ? (full && Number(tiers.verifyShards) > 1 ? Number(tiers.verifyShards) : 1) : file.endsWith('.py') ? Number((tiers.shards || {})[file]) || 1 : 1;
  return count > 1 ? Array.from({ length: count }, (_, index) => `${file}#${index + 1}/${count}`) : [file];
}

module.exports = { SKIP_DIRS, isTestName, isTestPath, jobNames };
