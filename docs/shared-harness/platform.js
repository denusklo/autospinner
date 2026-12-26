/*
Status: COMPLETE
Purpose: What the harness does on a machine that is not the Windows PC (work order 135, issue #86):
  1. the NAMED list of the tests that run on some platforms only (platform-skips.json): read, checked, asked by run-tests.js, harness-check.js and the test files;
  2. the second repository root that ONE machine may declare for harness-check.js and validate-shared-harness.js (a local, untracked file on that machine);
  3. the table of the processes outside Windows (`ps`, read only): run-tests.js finds the descendants of its own child in it, remote-run.js a run that is active already.
   When `ps` gives no answer there, the table is null (not an empty table): remote-run.js refuses, because it cannot see a run that somebody started by hand.
How a machine is set up and what its result counts for: docs/shared-harness/SECOND-MACHINE.md.

1. platform-skips.json: {"note": text, "skips": [{"file", "test", "runsOn", "reason"}]}
   file    a test file of run-tests.js, or a validator script of harness-check.js: the path from the repository root with forward slashes
   test    the exact name of ONE test, or "(whole file)". Python: Class.method. JavaScript: the text that the file gives to its test() function
   runsOn  the platforms on which it runs (process.platform: win32, darwin, linux). On every other platform it is skipped, counted and printed with the reason
   reason  why it cannot run elsewhere (at least 20 characters)
   There are no patterns: a name is compared as a whole. The list is checked at the start of EVERY run of run-tests.js and of harness-check.js, on every platform: an entry whose
   file or name does not exist (a test was renamed) stops the run with exit 2, so a stale entry is found on the PC, not only on the other machine.
   NEVER ON WINDOWS (review 135, H1): the PC is the merge machine and leaves nothing out. Three locks, each alone is enough:
     a. the list check refuses every entry whose runsOn does not hold win32 (such an entry would leave a file, a test or a step out on the PC);
     b. loadSkips() is the ONE way to the list for a program that acts on it: it reads, checks and only then gives the entries out. run-tests.js, harness-check.js and
        platformSkip() use it; nothing else reads the file (compare-results.js reads the list of an old commit from git, to judge a report, and leaves nothing out);
     c. skipsOf(..., 'win32') gives nothing, whatever the entries say, and platformSkip() on win32 does not even read the list.
   An entry is matched by the exact name of its file, test or step. The only step of harness-check.js that an entry may name is HARNESS_STEPS (one script, as a whole).
   run-tests.js applies the list. A JavaScript test file with a named test asks platformSkip(__filename, name) in its test() function and prints `SKIP name :: reason`;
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
const PC = 'win32';   // the merge machine: it runs every file, every test and every step
const HARNESS_STEPS = ['.codex/hooks/validate-harness.js'];   // the ONE script of harness-check.js that an entry may name (it compares its folder with the fixed root of the PC)
const MIN_REASON = 20;

const slashes = file => file.split(path.sep).join('/');

/** The raw entries of the file. NOT exported: every user goes through loadSkips. Throws with one clear sentence when the file is missing or is not the expected JSON. */
function readList(file) {
  let data;
  try { data = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (error) { throw new Error(`${LIST_NAME}: cannot be read: ${error.message}`); }
  if (!data || !Array.isArray(data.skips)) throw new Error(`${LIST_NAME}: no "skips" list`);
  return data.skips;
}

/**
 * The ONE way to the list: read it, check it (skipProblems), and only then give the entries out. Throws with every problem in one text; there is no answer "empty list" for a
 * list that cannot be read or that holds a bad entry. options: {files: the test files of the repository (default: discover() of run-tests.js), file and read: tests only}.
 */
function loadSkips(options = {}) {
  const entries = readList(options.file || LIST_FILE);
  const files = options.files || require('./run-tests.js').discover();   // asked here, not at the top: run-tests.js loads this file
  const problems = skipProblems(entries, [...files, ...HARNESS_STEPS], options.read);
  if (problems.length) throw new Error(`${LIST_NAME}:\n  ${problems.join('\n  ')}`);
  return entries;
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
    else if (!runsOn.includes(PC)) bad(`runsOn must hold ${PC}: the PC is the merge machine and leaves nothing out (a test that cannot run there needs a change, not an entry)`);   // review 135, H1
    if (typeof reason !== 'string' || reason.trim().length < MIN_REASON) bad(`the reason needs at least ${MIN_REASON} characters`);
    if (typeof file !== 'string' || !files.has(file)) { bad('no such test file or validator'); return; }
    if (typeof test !== 'string' || !test) { bad('no test name'); return; }
    if (HARNESS_STEPS.includes(file) && test !== WHOLE_FILE) { bad(`a step of harness-check.js is left out as a whole: the test must be ${JSON.stringify(WHOLE_FILE)}`); return; }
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

/** What the list says about one file on this platform: {whole: reason or null, tests: Map(name -> reason)}. `file` is compared as a whole name. On the PC: nothing, in any case. */
function skipsOf(entries, file, platform = process.platform) {
  const out = { whole: null, tests: new Map() };
  if (platform === PC) return out;   // review 135, H1: no entry, also a wrong one that passed no check, leaves anything out on the merge machine
  for (const entry of entries) {
    if (entry.file !== file || entry.runsOn.includes(platform)) continue;
    if (entry.test === WHOLE_FILE) out.whole = entry.reason; else out.tests.set(entry.test, entry.reason);
  }
  return out;
}

/** The numbers for the last line of a run: {files, tests, steps} and their sum as text. `steps`: the steps of harness-check.js that the list leaves out on this platform. */
function stepsLeftOut(entries, platform = process.platform) {
  return HARNESS_STEPS.filter(step => skipsOf(entries, step, platform).whole);
}
const skipCount = ({ files, tests, steps }) => `${files + tests + steps} platform skips: ${files} files, ${tests} tests, ${steps} steps`;
const SKIP_COUNT = /; (\d+) platform skips: (\d+) files, (\d+) tests, (\d+) steps\)/;
/** The numbers of a last line that skipCount made, or null when the line holds none (or numbers that do not add up). */
function readSkipCount(line) {
  const m = SKIP_COUNT.exec(String(line));
  if (!m) return null;
  const [sum, files, tests, steps] = m.slice(1).map(Number);
  return sum === files + tests + steps ? { files, tests, steps } : null;
}

/** For the JavaScript test files: the reason when this test does not run on this platform, else null. On the PC the list is not read: every test runs. */
function platformSkip(filename, name, platform = process.platform, entries) {
  if (platform === PC) return null;
  return skipsOf(entries || loadSkips(), slashes(path.relative(REPO, filename)), platform).tests.get(name) || null;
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
/** Every process as {pid, ppid, start, command}. On Windows [] (`ps` does not know these options there). Elsewhere null when `ps` gives no answer: "no table" is not "no process"
 *  (review 135, L3). `start` is the text of `ps`: with it a number that another process got meanwhile is not mistaken for the process that was read.
 *  A `ps` that hangs is ended after 5 s and gave no answer (issue #140): the caller holds processes that stand still.
 *  This function travels as text to the second machine (remote-run.js): it uses nothing from outside except spawnSync. */
function processTable() {
  const done = spawnSync('ps', ['-A', '-o', 'pid=', '-o', 'ppid=', '-o', 'lstart=', '-o', 'command='], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, env: { ...process.env, LC_ALL: 'C' }, timeout: 5000 });
  if (done.status !== 0) return process.platform === 'win32' ? [] : null;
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

module.exports = { processTable, descendantsOf, loadSkips, skipProblems, skipsOf, platformSkip, stepsLeftOut, skipCount, readSkipCount, hasTest, WHOLE_FILE, LIST_FILE, LIST_NAME, PLATFORMS, PC, HARNESS_STEPS, rootState, DECLARATION };
