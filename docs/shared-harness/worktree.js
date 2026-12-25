/*
Status: COMPLETE
Purpose: Builder worktrees (AGENTS.md "Builders work in a separate copy"): create, check, merge and remove one worktree per work order.
Usage: node docs/shared-harness/worktree.js create ORDER   git worktree add <main>-wt/ORDER -b wo/ORDER master
       node docs/shared-harness/worktree.js check ORDER    fail (exit 1) on any junction or symlink inside the worktree
       node docs/shared-harness/worktree.js merge ORDER [--fixes N]   commander only: refuse a dirty main folder, merge wo/ORDER with --no-ff, then run harness-check.js --full as the watched job merge-ORDER (watch-job.js, work order 94)
                                                       Work order 99: when the merged change touches a solver or reader file (solver-files.js: the require graph of phone/autospin.js, the shadow reader and its imports, the floor of AGENTS.md),
                                                       the same watched job runs regen-test-caches.js FIRST (merge-check.js --regen), prints which cache files changed and tells the commander to commit them. It never commits them.
                                                       --fixes N adds the line `Fixes #N` to the merge commit message (the order's GitHub issue; the push closes it)
       node docs/shared-harness/worktree.js remove ORDER   run check, then `git worktree remove` (never forced; git itself refuses a dirty worktree)
Options: --repo PATH (any path inside the repository; default: this script's repository), --base BRANCH (default master),
         --ignore-untracked (merge: untracked files in the main folder do not count as dirty).
ORDER is letters, digits, dot, dash or underscore, e.g. 49 or 49b. Worktree: <main folder>-wt/ORDER; branch wo/ORDER.
Exit codes: 0 done, 1 a check or the harness failed, 2 refused (bad input, dirty folder, conflict).
Nothing here touches the phone. A merge conflict is aborted (git merge --abort) and leaves the main folder as it was.
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { touchedSolverFiles } = require('./solver-files.js');
const { DECLARATION } = require('./platform.js');

class Refused extends Error {}

function git(cwd, args, options = {}) {
  const safe = ['-c', `safe.directory=${cwd.replace(/\\/g, '/')}`];
  const result = spawnSync('git', [...safe, '-C', cwd, ...args], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (result.error) throw new Refused(`git could not run: ${result.error.message}`);
  if (result.status !== 0 && !options.allowFail) {
    throw new Refused(`git ${args.join(' ')} failed (exit ${result.status}): ${(result.stderr || result.stdout || '').trim()}`);
  }
  return result;
}

function checkOrder(order) {
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(order || '')) throw new Refused(`bad ORDER ${JSON.stringify(order)}: use letters, digits, dot, dash, underscore`);
  if (order.endsWith('.') || order.includes('..') || order.endsWith('.lock')) throw new Refused(`bad ORDER ${JSON.stringify(order)}`);
  return order;
}

/** The main working folder: the first entry of `git worktree list`. */
function mainFolder(repo) {
  const out = git(repo, ['worktree', 'list', '--porcelain']).stdout;
  const first = /^worktree (.+)$/m.exec(out);
  if (!first) throw new Refused('cannot find the main folder of this repository');
  return path.resolve(first[1].trim());
}

function locate(repo, order) {
  checkOrder(order);
  const main = mainFolder(repo);
  return { main, dir: path.join(`${main}-wt`, order), branch: `wo/${order}` };
}

/** Every junction or symlink below dir (not following it). The `.git` entry of a worktree is a plain file and is skipped. */
function findLinks(dir) {
  const found = [];
  (function walk(current) {
    for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
      const full = path.join(current, entry.name);
      if (current === dir && entry.name === '.git') continue;
      const info = fs.lstatSync(full);
      if (info.isSymbolicLink()) found.push(full);   // Node reports a Windows junction as a symbolic link
      else if (info.isDirectory()) walk(full);
    }
  })(dir);
  return found;
}

function create(repo, order, base) {
  const { main, dir, branch } = locate(repo, order);
  if (fs.existsSync(dir)) throw new Refused(`${dir} already exists`);
  if (git(main, ['rev-parse', '--verify', '--quiet', `refs/heads/${base}`], { allowFail: true }).status !== 0) throw new Refused(`base branch ${base} does not exist`);
  fs.mkdirSync(path.dirname(dir), { recursive: true });
  git(main, ['worktree', 'add', dir, '-b', branch, base]);
  console.log(`created ${dir} on ${branch} (from ${base}). No junctions or symlinks into the main folder; Python: <main>\\.venv\\Scripts\\python.exe`);
  return 0;
}

function check(repo, order) {
  const { dir } = locate(repo, order);
  if (!fs.existsSync(dir)) throw new Refused(`${dir} does not exist`);
  const links = findLinks(dir);
  if (links.length) {
    console.error(`FAIL ${links.length} junction(s) or symlink(s) inside ${dir}:\n  ${links.join('\n  ')}`);
    return 1;
  }
  console.log(`PASS no junction or symlink inside ${dir}`);
  return 0;
}

function merge(repo, order, base, ignoreUntracked, fixes) {
  const { main, dir, branch } = locate(repo, order);
  if (fs.existsSync(path.join(main, DECLARATION))) throw new Refused(`${main} is declared as a second machine (${DECLARATION}): its checks are early checks. The merge and its full check run on the PC`);   // work order 135
  if (git(main, ['rev-parse', '--verify', '--quiet', `refs/heads/${branch}`], { allowFail: true }).status !== 0) throw new Refused(`branch ${branch} does not exist`);
  const status = git(main, ['status', '--porcelain', ignoreUntracked ? '--untracked-files=no' : '--untracked-files=normal']).stdout.trim();
  if (status) throw new Refused(`the main folder is dirty; nothing merged:\n${status}`);
  const current = git(main, ['branch', '--show-current']).stdout.trim();
  if (current !== base) throw new Refused(`the main folder is on ${JSON.stringify(current)}, not ${base}; nothing merged`);
  const links = fs.existsSync(dir) ? findLinks(dir) : [];   // before the status: outside Windows git lists a link as an untracked file, and the message must name the link (work order 135)
  if (links.length) throw new Refused(`the worktree ${dir} holds ${links.length} junction(s) or symlink(s); nothing merged:\n  ${links.join('\n  ')}`);
  if (fs.existsSync(dir) && git(dir, ['status', '--porcelain']).stdout.trim()) throw new Refused(`the worktree ${dir} has uncommitted changes; the builder must commit first`);
  const message = ['-m', `Merge ${branch}`, ...(fixes ? ['-m', `Fixes #${fixes}`] : [])];
  const before = git(main, ['rev-parse', 'HEAD']).stdout.trim();
  const done = git(main, ['merge', '--no-ff', ...message, branch], { allowFail: true });
  if (done.status !== 0) {
    git(main, ['merge', '--abort'], { allowFail: true });
    throw new Refused(`merge of ${branch} failed and was aborted:\n${(done.stdout + done.stderr).trim()}`);
  }
  console.log(`merged ${branch} into ${base} with --no-ff`);
  const harness = path.join(main, 'docs', 'shared-harness', 'harness-check.js');
  if (!fs.existsSync(harness)) throw new Refused(`merged, but ${harness} is missing: run the full check by hand`);
  // Work order 94 (issue #29): the full check runs as a WATCHED job (watch-job.js): the pane watchdog tells the commander `job merge-ORDER ended: exit N, last line ...`.
  // After the merges of orders 90, 91 and 92 the check ended unseen.
  const watch = path.join(__dirname, 'watch-job.js');
  if (!fs.existsSync(watch)) throw new Refused(`merged, but ${watch} is missing: run the full check by hand`);
  // Work order 99 (part C): a merge that changes a solver or reader file makes the cached solver output stale (strict mode: 6 test files fail on a stale key).
  // The regeneration runs in the same watched job, before the full check; the caches are NOT committed (the commander does that).
  const touched = touchedSolverFiles(main, git(main, ['diff', '--name-only', '--no-renames', before, 'HEAD']).stdout.split(/\r?\n/).filter(Boolean));
  const command = touched.length
    ? [process.execPath, path.join(__dirname, 'merge-check.js'), '--main', main, '--regen']
    : [process.execPath, harness, '--full'];
  if (touched.length) console.log(`the merge touches ${touched.length} solver or reader file(s) (${touched.slice(0, 5).join(', ')}${touched.length > 5 ? ', ...' : ''}): regen-test-caches.js runs first, inside the watched job merge-${order}; the changed cache files are NOT committed: the commander commits them. The regeneration runs real searches on all cores at normal priority (7 minutes or more): do not merge a solver or reader change while the operator plays a battle`);
  const result = spawnSync(process.execPath, [watch, `merge-${order}`, '--', ...command], { cwd: main, stdio: 'inherit' });
  if (result.status !== 0) {
    console.error(`${touched.length ? 'regen-test-caches.js and ' : ''}harness-check.js --full FAILED (exit ${result.status}) after the merge; the merge commit stays: fix forward or revert it by hand`);
    return 1;
  }
  console.log(`${touched.length ? 'regen-test-caches.js ran (commit the changed cache files that it listed) and ' : ''}harness-check.js --full passed`);
  return 0;
}

function remove(repo, order) {
  const { main, dir } = locate(repo, order);
  if (!fs.existsSync(dir)) throw new Refused(`${dir} does not exist`);
  if (check(repo, order) !== 0) {
    console.error('remove stopped: take the links out first (delete the link itself, never its target).');
    return 1;
  }
  git(main, ['worktree', 'remove', dir]);   // no force: git refuses a dirty or locked worktree
  console.log(`removed ${dir} (the branch wo/${order} is kept; delete it with git branch -d once merged)`);
  return 0;
}

function main(argv) {
  const args = [...argv];
  const take = name => {
    const i = args.indexOf(name);
    if (i < 0) return null;
    const [, value] = args.splice(i, 2);
    if (!value || value.startsWith('--')) throw new Refused(`${name} needs a value`);
    return value;
  };
  const flag = name => { const i = args.indexOf(name); if (i < 0) return false; args.splice(i, 1); return true; };
  try {
    const repo = path.resolve(take('--repo') || path.join(__dirname, '..', '..'));
    const base = take('--base') || 'master';
    const ignoreUntracked = flag('--ignore-untracked');
    const fixes = take('--fixes');
    if (fixes !== null && !/^[1-9][0-9]{0,8}$/.test(fixes)) throw new Refused('--fixes needs an issue number (digits only)');
    const [command, order, ...extra] = args;
    if (extra.length || !['create', 'check', 'merge', 'remove'].includes(command)) throw new Refused('usage: worktree.js create|check|merge|remove ORDER [--repo PATH] [--base BRANCH] [--ignore-untracked] [--fixes N]');
    if (fixes !== null && command !== 'merge') throw new Refused('--fixes is for merge only');
    if (command === 'create') return create(repo, order, base);
    if (command === 'check') return check(repo, order);
    if (command === 'merge') return merge(repo, order, base, ignoreUntracked, fixes);
    return remove(repo, order);
  } catch (error) {
    if (!(error instanceof Refused)) throw error;
    console.error(`REFUSED ${error.message}`);
    return 2;
  }
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));
module.exports = { main, findLinks, mainFolder, locate };
