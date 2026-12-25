/*
Status: COMPLETE
Purpose: What the harness does on a machine that is not the Windows PC (work order 135, issue #86):
  1. the NAMED list of the tests that run on some platforms only (platform-skips.json): read, checked, asked by run-tests.js, harness-check.js and the test files;
  2. the second repository root that ONE machine may declare for harness-check.js and validate-shared-harness.js (a local, untracked file on that machine);
  3. the table of the processes outside Windows (`ps`, read only): run-tests.js finds the descendants of its own child in it, remote-run.js a run that is active already.
How a machine is set up and what its result counts for: docs/shared-harness/SECOND-MACHINE.md.

1. platform-skips.json: {"note": text, "skips": [{"file", "test", "runsOn", "reason"}]}
   file    a test file of run-tests.js, or a validator script of harness-check.js: the path from the repository root with forward slashes
   test    the exact name of ONE test, or "(whole file)". Python: Class.method. JavaScript: the text that the file gives to its test() function
   runsOn  the platforms on which it runs (process.platform: win32, darwin, linux). On every other platform it is skipped, counted and printed with the reason
   reason  why it cannot run elsewhere (at least 20 characters)
   There are no patterns: a name is compared as a whole. The list is checked at the start of EVERY run of run-tests.js, on every platform: an entry whose file or name does not
   exist (a test was renamed) stops the run with exit 2, so a stale entry is found on the PC, not only on the other machine.
   run-tests.js applies the list. A JavaScript test file with a named test asks platformSkip(__filename, name) in its test() function and prints `SKIP name: reason`;
   the runner fails when a name of the list was not reported as skipped (a skip is never silent, and a stale skip is an error).

2. The declared root: the repository root of the PC is fixed (REPOSITORY-POLICY.md section 3). On another platform (never on Windows) a second root is accepted only when the file
   docs/shared-harness/harness-root.local of THAT folder holds the absolute path of that folder (one line). Git ignores the file; a tracked declaration is refused. Every other
   folder is refused as before. A run in a declared root is an early check, never the merge check; harness-check.js says so in its last line and worktree.js refuses to merge there.
Nothing here writes a file.
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const REPO = path.resolve(__dirname, '..', '..');
const LIST_FILE = path.join(__dirname, 'platform-skips.json');
const LIST_NAME = 'docs/shared-harness/platform-skips.json';
const WHOLE_FILE = '(whole file)';
const PLATFORMS = ['win32', 'darwin', 'linux'];
const KEYS = ['file', 'reason', 'runsOn', 'test'];
const HARNESS_STEPS = ['.codex/hooks/validate-harness.js', 'docs/shared-harness/validate-shared-harness.js', 'docs/shared-harness/check_test_classes.py'];   // the scripts of harness-check.js that an entry may name
const MIN_REASON = 20;

const slashes = file => file.split(path.sep).join('/');

/** The entries of the list. Throws with one clear sentence when the file is missing or is not the expected JSON. */
function readSkips(file = LIST_FILE) {
  let data;
  try { data = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (error) { throw new Error(`${LIST_NAME}: cannot be read: ${error.message}`); }
  if (!data || !Array.isArray(data.skips)) throw new Error(`${LIST_NAME}: no "skips" list`);
  return data.skips;
}

/** Does the source text hold this test? Python: the class and the method. JavaScript: the name as one quoted text. */
function hasTest(file, source, name) {
  if (file.endsWith('.py')) {
    const m = /^([A-Za-z_]\w*)\.(test\w*)$/.exec(name);
    return Boolean(m) && new RegExp(`^class ${m[1]}\\b`, 'm').test(source) && new RegExp(`^[ \\t]+(?:async[ \\t]+)?def ${m[2]}\\(`, 'm').test(source);
  }
  return ["'", '"', '`'].some(quote => source.includes(quote + name + quote) || source.includes(quote + name.split(quote).join(`\\${quote}`) + quote));
}

/** The problems of the list, as sentences ([] = good). `known`: the files that an entry may name. `read(file)`: the text of a repository file. */
function skipProblems(entries, known, read = file => fs.readFileSync(path.join(REPO, file), 'utf8')) {
  const problems = [];
  const files = new Set(known);
  const seen = new Set();
  entries.forEach((entry, index) => {
    const where = `entry ${index + 1}${entry && entry.file ? ` (${entry.file})` : ''}`;
    const bad = text => problems.push(`${where}: ${text}`);
    if (!entry || typeof entry !== 'object' || Object.keys(entry).sort().join() !== KEYS.join()) { bad(`the keys must be exactly ${KEYS.join(', ')}`); return; }
    const { file, test, runsOn, reason } = entry;
    if (!Array.isArray(runsOn) || !runsOn.length || runsOn.some(p => !PLATFORMS.includes(p)) || new Set(runsOn).size !== runsOn.length || runsOn.length === PLATFORMS.length) bad(`runsOn must name some, not all, of ${PLATFORMS.join(', ')}`);
    if (typeof reason !== 'string' || reason.trim().length < MIN_REASON) bad(`the reason needs at least ${MIN_REASON} characters`);
    if (typeof file !== 'string' || !files.has(file)) { bad('no such test file or validator'); return; }
    if (typeof test !== 'string' || !test) { bad('no test name'); return; }
    const key = JSON.stringify([file, test]);
    if (seen.has(key)) bad(`${JSON.stringify(test)} is there twice`);
    seen.add(key);
    if (test !== WHOLE_FILE) {
      if (entries.some(other => other && other.file === file && other.test === WHOLE_FILE)) bad('the whole file is on the list too');
      let source = '';
      try { source = read(file); } catch (error) { bad(`cannot be read: ${error.message}`); return; }
      if (!hasTest(file, source, test)) bad(`the file has no test with the exact name ${JSON.stringify(test)}`);
    }
  });
  return problems;
}

/** What the list says about one file on this platform: {whole: reason or null, tests: Map(name -> reason)}. */
function skipsOf(entries, file, platform = process.platform) {
  const out = { whole: null, tests: new Map() };
  for (const entry of entries) {
    if (entry.file !== file || entry.runsOn.includes(platform)) continue;
    if (entry.test === WHOLE_FILE) out.whole = entry.reason; else out.tests.set(entry.test, entry.reason);
  }
  return out;
}

/** For the JavaScript test files: the reason when this test does not run on this platform, else null. */
function platformSkip(filename, name, platform = process.platform, entries = readSkips()) {
  return skipsOf(entries, slashes(path.relative(REPO, filename)), platform).tests.get(name) || null;
}

// ---- the second root -------------------------------------------------------------------------------------------------------------
const FIXED_ROOT = path.win32.normalize('C:\\Projects\\autospinner').toLowerCase();
const DECLARATION = 'docs/shared-harness/harness-root.local';

/** true: git tracks the declaration; false: it does not; null: git cannot say. */
function trackedByGit(root) {
  const done = spawnSync('git', ['-C', root, 'ls-files', '--', DECLARATION], { encoding: 'utf8' });
  return done.status === 0 ? done.stdout.trim() !== '' : null;
}

/** {ok, declared, why}. deps (tests only): {platform, tracked(root)}. */
function rootState(root, deps = {}) {
  if (path.win32.normalize(root).toLowerCase() === FIXED_ROOT) return { ok: true, declared: false, why: '' };
  const no = why => ({ ok: false, declared: false, why: `wrong repository root: ${root}${why}` });
  if ((deps.platform || process.platform) === 'win32') return no('');   // the PC has one root; a declaration is not read there
  const file = path.join(root, ...DECLARATION.split('/'));
  let info;
  try { info = fs.lstatSync(file); } catch (_) { return no(` (this machine has not declared it: no ${DECLARATION})`); }
  if (!info.isFile()) return no(` (${DECLARATION} is not a plain file)`);
  const lines = fs.readFileSync(file, 'utf8').split(/\r?\n/).filter(line => line.trim());
  if (lines.length !== 1) return no(` (${DECLARATION} must hold one line, the absolute path of this folder)`);
  let real;
  try { real = fs.realpathSync(root); } catch (error) { return no(` (${error.message})`); }
  if (lines[0] !== real) return no(` (${DECLARATION} names another folder: ${lines[0]})`);
  const tracked = (deps.tracked || trackedByGit)(root);
  if (tracked !== false) return no(` (${DECLARATION} ${tracked ? 'is tracked by git: a declaration is local to one machine' : 'cannot be checked: git gave no answer'})`);
  return { ok: true, declared: true, why: '' };
}

// ---- processes outside Windows ---------------------------------------------------------------------------------------------------
/** Every process as {pid, ppid, start, command}; [] where `ps` does not know these options (Windows). `start` is the text of `ps`: with it a number that another process got
 *  meanwhile is not mistaken for the process that was read. */
function processTable() {
  const done = spawnSync('ps', ['-A', '-o', 'pid=', '-o', 'ppid=', '-o', 'lstart=', '-o', 'command='], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, env: { ...process.env, LC_ALL: 'C' } });
  if (done.status !== 0) return [];
  return done.stdout.split('\n').map(line => /^\s*(\d+)\s+(\d+)\s+(\w{3}\s+\w{3}\s+\d+\s+[\d:]+\s+\d{4})\s*(.*)$/.exec(line)).filter(Boolean)
    .map(m => ({ pid: Number(m[1]), ppid: Number(m[2]), start: m[3], command: m[4] }));
}

/** The children of `pid`, their children and so on, by the parent IDs of the table (without `pid` itself). */
function descendantsOf(pid, table) {
  const out = [];
  const seen = new Set([pid]);
  for (let level = [pid]; level.length;) {
    const next = table.filter(p => level.includes(p.ppid) && !seen.has(p.pid));
    for (const p of next) seen.add(p.pid);
    out.push(...next);
    level = next.map(p => p.pid);
  }
  return out;
}

module.exports = { processTable, descendantsOf, readSkips, skipProblems, skipsOf, platformSkip, hasTest, WHOLE_FILE, LIST_FILE, LIST_NAME, PLATFORMS, HARNESS_STEPS, rootState, DECLARATION };
