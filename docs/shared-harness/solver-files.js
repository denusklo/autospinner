/*
Status: COMPLETE
Purpose: The files whose change makes the solver caches of the tests stale (work order 99, part C). worktree.js merge asks it: when the merged change touches one of
         them, the merge check regenerates the caches (regen-test-caches.js) before the full check.
Usage: node docs/shared-harness/solver-files.js [--root DIR] [FILE ...]   print the list (repository-relative, sorted); with FILE: print which of them are on the list (exit 0 when one is)
What the caches key on (read from phone/autospin-cache.js and .agents/skills/tos-phone-tour/scripts/subprocess_cache.py, the code that makes the keys):
  - Node programs: the CONTENT of phone/autospin.js and of every repository file that it loads by a literal require('./x') (the require graph, also inside functions:
    algorithm.js, phone/parallel.js, phone/puzzle-*.js, phone/mech-*.js and whatever else the graph holds today);
  - Python programs: the content of phone/tools/shadow_board.py (the shadow reader) and of the files that it imports from its own folder (`import a`, `from a import b`),
    and, for layout.py, the whole folder .agents/skills/tos-phone-tour/layouts/ (the geometry decides where the cell crops are cut).
The list below is that closure computed on the tree that you give, plus a fixed floor (the files that AGENTS.md names, also when a require is missing today):
  algorithm.js, phone/autospin.js, phone/parallel.js, phone/puzzle-*.js, phone/mech-*.js, phone/tools/shadow_board.py.
A file that was deleted by the merge is on the list when its name matches the floor; a closure file that a merge removes needs a change of the file that required it,
and that file is on the list. Nothing here writes a file.
*/
'use strict';

const fs = require('fs');
const path = require('path');

const NODE_ENTRY = 'phone/autospin.js';
const PY_ENTRIES = ['phone/tools/shadow_board.py'];
const DATA_DIRS = ['.agents/skills/tos-phone-tour/layouts'];
const FLOOR = [/^algorithm\.js$/, /^phone\/autospin\.js$/, /^phone\/parallel\.js$/, /^phone\/puzzle-[^/]*$/, /^phone\/mech-[^/]*$/, /^phone\/tools\/shadow_board\.py$/];
const JS_REQUIRE = /require\(\s*['"](\.{1,2}\/[^'"]+)['"]\s*\)/g;
const PY_IMPORT = /^[ \t]*(?:from[ \t]+([A-Za-z_][\w.]*)[ \t]+import|import[ \t]+([A-Za-z_][\w.]*(?:[ \t]*,[ \t]*[A-Za-z_][\w.]*)*))/gm;

const rel = (root, file) => path.relative(root, file).split(path.sep).join('/');
const isFile = file => { try { return fs.statSync(file).isFile(); } catch (_) { return false; } };

function jsDeps(file) {
  const out = [];
  const text = fs.readFileSync(file, 'utf8');
  for (const m of text.matchAll(JS_REQUIRE)) {
    const base = path.resolve(path.dirname(file), m[1]);
    for (const candidate of [base, `${base}.js`, `${base}.json`, path.join(base, 'index.js')]) if (isFile(candidate)) { out.push(candidate); break; }
  }
  return out;
}

function pyDeps(file) {
  const out = [];
  const text = fs.readFileSync(file, 'utf8');
  for (const m of text.matchAll(PY_IMPORT)) {
    for (const name of m[1] ? [m[1]] : m[2].split(/[ \t]*,[ \t]*/)) {
      const candidate = path.join(path.dirname(file), `${name.replace(/\./g, '/')}.py`);
      if (isFile(candidate)) out.push(candidate);
    }
  }
  return out;
}

function closure(root, entry, deps) {
  const start = path.resolve(root, entry);
  const seen = new Set();
  const todo = isFile(start) ? [start] : [];
  while (todo.length) {
    const file = todo.pop();
    if (seen.has(file)) continue;
    seen.add(file);
    todo.push(...deps(file));
  }
  return [...seen];
}

function walk(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out); else out.push(full);
  }
  return out;
}

/** The solver and reader files of the tree at `root`: the closure of the programs that the caches key on, plus the floor that exists. */
function solverFiles(root) {
  const found = new Set();
  for (const file of closure(root, NODE_ENTRY, jsDeps)) found.add(rel(root, file));
  for (const entry of PY_ENTRIES) {
    const files = closure(root, entry, pyDeps);
    for (const file of files) found.add(rel(root, file));
    if (files.some(file => path.basename(file) === 'layout.py')) for (const dir of DATA_DIRS) for (const file of walk(path.join(root, dir))) found.add(rel(root, file));   // layout.py reads this folder
  }
  for (const dir of ['', 'phone']) {   // the floor: files by name, also when no require reaches them today
    const folder = path.join(root, dir);
    if (!fs.existsSync(folder)) continue;
    for (const entry of fs.readdirSync(folder, { withFileTypes: true })) if (entry.isFile() && FLOOR.some(pattern => pattern.test(dir ? `${dir}/${entry.name}` : entry.name))) found.add(dir ? `${dir}/${entry.name}` : entry.name);
  }
  if (isFile(path.join(root, 'phone/tools/shadow_board.py'))) found.add('phone/tools/shadow_board.py');
  return [...found].sort();
}

/** Which of the changed files (repository-relative, forward slashes) are solver or reader files: the list of the tree, or a deleted file that matches the floor. */
function touchedSolverFiles(root, changed) {
  const list = new Set(solverFiles(root));
  return changed.map(f => f.replace(/\\/g, '/')).filter(f => list.has(f) || FLOOR.some(pattern => pattern.test(f))).sort();
}

if (require.main === module) {
  const args = process.argv.slice(2);
  let root = path.resolve(__dirname, '..', '..');
  const at = args.indexOf('--root');
  if (at >= 0) { root = path.resolve(args[at + 1] || '.'); args.splice(at, 2); }
  if (args.length) {
    const hit = touchedSolverFiles(root, args);
    console.log(hit.join('\n'));
    process.exitCode = hit.length ? 0 : 1;
  } else console.log(solverFiles(root).join('\n'));
}

module.exports = { solverFiles, touchedSolverFiles, FLOOR };
