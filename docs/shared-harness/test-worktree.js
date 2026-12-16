/*
Status: COMPLETE
Purpose: Tests of worktree.js in a temporary repository (create, check, merge, remove). No phone, no network.
Usage: node docs/shared-harness/test-worktree.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const SCRIPT = path.join(__dirname, 'worktree.js');
const EMPTY_CONFIG = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'wt-cfg-')), 'gitconfig');
fs.writeFileSync(EMPTY_CONFIG, '');
const WATCH_DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'wt-watch-'));   // work order 94: the merge check runs as a watched job; its state goes here, not to the real watchdog folder
const ENV = { ...process.env, WATCHDOG_DIR: WATCH_DIR, GIT_AUTHOR_NAME: 't', GIT_AUTHOR_EMAIL: 't@t', GIT_COMMITTER_NAME: 't', GIT_COMMITTER_EMAIL: 't@t', GIT_CONFIG_GLOBAL: EMPTY_CONFIG, GIT_CONFIG_NOSYSTEM: '1' };

function git(cwd, ...args) {
  const r = spawnSync('git', ['-c', 'core.autocrlf=false', '-C', cwd, ...args], { encoding: 'utf8', env: ENV });
  assert.strictEqual(r.status, 0, `git ${args.join(' ')}: ${r.stderr}`);
  return r.stdout;
}

function tool(repo, ...args) {
  const r = spawnSync(process.execPath, [SCRIPT, ...args, '--repo', repo], { encoding: 'utf8', env: ENV });
  return { code: r.status, out: (r.stdout || '') + (r.stderr || '') };
}

function makeRepo() {
  const holder = fs.mkdtempSync(path.join(os.tmpdir(), 'wt-test-'));
  const main = path.join(holder, 'main');
  fs.mkdirSync(path.join(main, 'docs', 'shared-harness'), { recursive: true });
  git(main, 'init', '-q', '-b', 'master');
  fs.writeFileSync(path.join(main, 'a.txt'), 'one\n');
  // a stand-in for harness-check.js: records that it ran, fails when the file `harness-fail` exists
  fs.writeFileSync(path.join(main, 'docs', 'shared-harness', 'harness-check.js'),
    "const fs=require('fs');fs.writeFileSync('harness-ran.txt',process.argv.slice(2).join(' '));process.exit(fs.existsSync('harness-fail')?1:0);\n");
  fs.writeFileSync(path.join(main, '.gitignore'), 'harness-ran.txt\nharness-fail\n');
  git(main, 'add', '-A');
  git(main, 'commit', '-q', '-m', 'init');
  return { holder, main, wt: order => path.join(`${main}-wt`, order) };
}

function commitIn(dir, file, text) {
  fs.writeFileSync(path.join(dir, file), text);
  git(dir, 'add', '-A');
  git(dir, 'commit', '-q', '-m', `edit ${file}`);
}

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('create makes the worktree and branch; a second create and bad names are refused', () => {
  const r = makeRepo();
  const out = tool(r.main, 'create', '49');
  assert.strictEqual(out.code, 0, out.out);
  assert.ok(fs.existsSync(path.join(r.wt('49'), 'a.txt')));
  assert.strictEqual(git(r.wt('49'), 'branch', '--show-current').trim(), 'wo/49');
  assert.strictEqual(tool(r.main, 'create', '49').code, 2);
  for (const bad of ['', '../x', 'a b', '-x', 'a..b']) assert.strictEqual(tool(r.main, 'create', bad).code, 2, bad);
  assert.strictEqual(tool(r.main, 'create', '50', '--base', 'nope').code, 2);
  assert.strictEqual(tool(r.wt('49'), 'check', '49').code, 0, 'works from inside a worktree too (finds the main folder)');
});

test('check passes a clean worktree and fails on a junction, a directory symlink and a file symlink', () => {
  const r = makeRepo();
  tool(r.main, 'create', '1');
  assert.strictEqual(tool(r.main, 'check', '1').code, 0);
  const target = path.join(r.holder, 'target');
  fs.mkdirSync(target);
  fs.writeFileSync(path.join(target, 'f.txt'), 'x');
  fs.mkdirSync(path.join(r.wt('1'), 'sub'));
  const link = path.join(r.wt('1'), 'sub', 'junction');
  fs.symlinkSync(target, link, 'junction');   // a junction on Windows, a symlink elsewhere; needs no privilege
  let out = tool(r.main, 'check', '1');
  assert.strictEqual(out.code, 1, out.out);
  assert.ok(out.out.includes('junction'), out.out);
  fs.rmSync(link, { recursive: true });       // removes the link, never the target
  assert.ok(fs.existsSync(path.join(target, 'f.txt')), 'the target must survive');
  assert.strictEqual(tool(r.main, 'check', '1').code, 0);
  try { fs.symlinkSync(path.join(target, 'f.txt'), path.join(r.wt('1'), 'flink'), 'file'); } catch (_) { return; }   // may need privilege
  assert.strictEqual(tool(r.main, 'check', '1').code, 1);
});

test('merge refuses a dirty main folder (tracked or untracked)', () => {
  const r = makeRepo();
  tool(r.main, 'create', '2');
  commitIn(r.wt('2'), 'b.txt', 'b\n');
  fs.writeFileSync(path.join(r.main, 'a.txt'), 'changed\n');
  let out = tool(r.main, 'merge', '2');
  assert.strictEqual(out.code, 2, out.out);
  assert.ok(out.out.includes('dirty'));
  git(r.main, 'checkout', '-q', 'a.txt');
  fs.writeFileSync(path.join(r.main, 'new.txt'), 'u\n');
  assert.strictEqual(tool(r.main, 'merge', '2').code, 2);
  assert.strictEqual(tool(r.main, 'merge', '2', '--ignore-untracked').code, 0);
  assert.ok(fs.existsSync(path.join(r.main, 'harness-ran.txt')));
});

test('merge refuses a worktree that holds a link; an option without a value is refused (review 49)', () => {
  const r = makeRepo();
  tool(r.main, 'create', '8');
  commitIn(r.wt('8'), 'b.txt', 'b\n');
  const target = path.join(r.holder, 'target8');
  fs.mkdirSync(target);
  const link = path.join(r.wt('8'), 'junction');
  fs.symlinkSync(target, link, 'junction');
  const out = tool(r.main, 'merge', '8');
  assert.strictEqual(out.code, 2, out.out);
  assert.ok(out.out.includes('junction'), out.out);
  assert.ok(!fs.existsSync(path.join(r.main, 'b.txt')), 'nothing merged');
  fs.rmSync(link, { recursive: true });
  assert.strictEqual(tool(r.main, 'check', '8', '--base').code, 2, '--base without a value');
  assert.strictEqual(tool(r.main, 'merge', '8').code, 0);
});

test('merge refuses an uncommitted worktree and a main folder on another branch', () => {
  const r = makeRepo();
  tool(r.main, 'create', '7');
  commitIn(r.wt('7'), 'b.txt', 'b');
  fs.writeFileSync(path.join(r.wt('7'), 'b.txt'), 'edited');
  assert.strictEqual(tool(r.main, 'merge', '7').code, 2);
  git(r.wt('7'), 'checkout', '-q', 'b.txt');
  git(r.main, 'checkout', '-q', '-b', 'other');
  assert.strictEqual(tool(r.main, 'merge', '7').code, 2);
  assert.ok(!fs.existsSync(path.join(r.main, 'b.txt')));
  assert.strictEqual(tool(r.main, 'merge', '9').code, 2, 'unknown branch');
});

test('merge makes a --no-ff merge commit and then runs harness-check.js --full', () => {
  const r = makeRepo();
  tool(r.main, 'create', '3');
  commitIn(r.wt('3'), 'b.txt', 'b\n');
  const out = tool(r.main, 'merge', '3');
  assert.strictEqual(out.code, 0, out.out);
  assert.strictEqual(git(r.main, 'rev-list', '--parents', '-n', '1', 'HEAD').trim().split(' ').length, 3, 'a merge commit with two parents');
  assert.ok(fs.existsSync(path.join(r.main, 'b.txt')));
  assert.strictEqual(fs.readFileSync(path.join(r.main, 'harness-ran.txt'), 'utf8'), '--full');
});

test('merge --fixes N adds the line Fixes #N to the merge commit message; a bad value is refused (work order 91)', () => {
  const r = makeRepo();
  tool(r.main, 'create', '31');
  commitIn(r.wt('31'), 'b.txt', 'b\n');
  assert.strictEqual(tool(r.main, 'merge', '31', '--fixes', 'x1').code, 2, 'not a number');
  assert.strictEqual(tool(r.main, 'merge', '31', '--fixes', '0').code, 2, 'zero');
  assert.strictEqual(tool(r.main, 'check', '31', '--fixes', '5').code, 2, 'merge only');
  assert.ok(!fs.existsSync(path.join(r.main, 'b.txt')), 'nothing merged yet');
  const out = tool(r.main, 'merge', '31', '--fixes', '91');
  assert.strictEqual(out.code, 0, out.out);
  const message = git(r.main, 'log', '-1', '--format=%B').trim().split('\n').map(line => line.trim()).filter(Boolean);
  assert.deepStrictEqual(message, ['Merge wo/31', 'Fixes #91']);
});

test('merge without --fixes keeps the one-line message', () => {
  const r = makeRepo();
  tool(r.main, 'create', '32');
  commitIn(r.wt('32'), 'c.txt', 'c\n');
  assert.strictEqual(tool(r.main, 'merge', '32').code, 0);
  assert.deepStrictEqual(git(r.main, 'log', '-1', '--format=%B').trim().split('\n').map(line => line.trim()).filter(Boolean), ['Merge wo/32']);
});

test('a failing harness check makes the exit code 1 and keeps the merge', () => {
  const r = makeRepo();
  tool(r.main, 'create', '4');
  commitIn(r.wt('4'), 'b.txt', 'b\n');
  fs.writeFileSync(path.join(r.main, 'harness-fail'), '1');
  const out = tool(r.main, 'merge', '4');
  assert.strictEqual(out.code, 1, out.out);
  assert.ok(fs.existsSync(path.join(r.main, 'b.txt')));
});

test('a merge conflict is aborted and leaves the main folder clean', () => {
  const r = makeRepo();
  tool(r.main, 'create', '5');
  commitIn(r.wt('5'), 'a.txt', 'branch\n');
  commitIn(r.main, 'a.txt', 'master\n');
  const head = git(r.main, 'rev-parse', 'HEAD');
  const out = tool(r.main, 'merge', '5');
  assert.strictEqual(out.code, 2, out.out);
  assert.strictEqual(git(r.main, 'rev-parse', 'HEAD'), head);
  assert.strictEqual(git(r.main, 'status', '--porcelain').trim(), '');
  assert.ok(!fs.existsSync(path.join(r.main, 'harness-ran.txt')), 'no harness run after a failed merge');
});

test('remove runs check first and never forces: a link or a dirty worktree blocks it', () => {
  const r = makeRepo();
  tool(r.main, 'create', '6');
  const target = path.join(r.holder, 'target');
  fs.mkdirSync(target);
  const link = path.join(r.wt('6'), 'junction');
  fs.symlinkSync(target, link, 'junction');
  assert.strictEqual(tool(r.main, 'remove', '6').code, 1);
  assert.ok(fs.existsSync(r.wt('6')), 'worktree kept while a link is inside');
  fs.rmSync(link, { recursive: true });
  fs.writeFileSync(path.join(r.wt('6'), 'untracked.txt'), 'x');   // git refuses to remove a worktree with untracked files
  const dirty = tool(r.main, 'remove', '6');
  assert.strictEqual(dirty.code, 2, dirty.out);
  assert.ok(fs.existsSync(r.wt('6')), 'a dirty worktree is not removed');
  fs.unlinkSync(path.join(r.wt('6'), 'untracked.txt'));
  const done = tool(r.main, 'remove', '6');
  assert.strictEqual(done.code, 0, done.out);
  assert.ok(!fs.existsSync(r.wt('6')));
  assert.ok(git(r.main, 'branch', '--list', 'wo/6').includes('wo/6'), 'the branch is kept');
});

test('merge runs the full check as the watched job merge-ORDER (work order 94, issue 29)', () => {
  const r = makeRepo();
  tool(r.main, 'create', '94');
  commitIn(r.wt('94'), 'b.txt', 'b\n');
  const out = tool(r.main, 'merge', '94');
  assert.strictEqual(out.code, 0, out.out);
  assert.strictEqual(fs.readFileSync(path.join(r.main, 'harness-ran.txt'), 'utf8'), '--full');
  const job = JSON.parse(fs.readFileSync(path.join(WATCH_DIR, 'jobs', 'merge-94.json'), 'utf8'));
  assert.strictEqual(job.status, 'ended');
  assert.strictEqual(job.exit, 0);
  assert.ok(job.command.includes('harness-check.js --full'), job.command);
  assert.ok(out.out.includes('harness-check.js --full passed'));
});

test('a failing check through the watched job: exit 1, the job state says exit 1 (the watchdog reports it)', () => {
  const r = makeRepo();
  tool(r.main, 'create', '95');
  commitIn(r.wt('95'), 'b.txt', 'b\n');
  fs.writeFileSync(path.join(r.main, 'harness-fail'), '1');
  const out = tool(r.main, 'merge', '95');
  assert.strictEqual(out.code, 1, out.out);
  const job = JSON.parse(fs.readFileSync(path.join(WATCH_DIR, 'jobs', 'merge-95.json'), 'utf8'));
  assert.strictEqual(job.exit, 1);
  assert.ok(out.out.includes('FAILED (exit 1)'));
});

test('the merge check does not run the harness directly any more', () => {
  const source = fs.readFileSync(SCRIPT, 'utf8');
  assert.ok(source.includes('watch-job.js'));
  assert.ok(!/spawnSync\(process\.execPath, \[harness,/.test(source));
});

test('the script never passes a force option to git', () => {
  const source = fs.readFileSync(SCRIPT, 'utf8');
  assert.ok(!/['"`]--force['"`]|['"`]-f['"`]/.test(source));
});

let failed = 0;
for (const [name, fn] of tests) {
  try { fn(); console.log(`PASS ${name}`); } catch (error) { failed += 1; console.error(`FAIL ${name}\n${error.stack}`); }
}
console.log(`${tests.length - failed}/${tests.length} passed`);
process.exit(failed ? 1 : 0);
