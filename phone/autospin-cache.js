'use strict';
/*
Status: COMPLETE
Purpose: Test support (work order 78). Runs `node phone/autospin.js ...` for the offline solver tests and caches the output, so that a full test run does
not search the same boards again and again (the solver searches were about half of all CPU seconds of a full run).
Used by phone/test-ladder.js, test-relic-61.js, test-combo-policy.js and test-have-search.js (their `run` function).
How it stays honest (the same idea as subprocess_cache.py of the Python tests): the key is a hash of every argument, of the CONTENT of every file argument
(a board file, also `--board=FILE`; line ends do not count), of the content of autospin.js and of every repository file it loads (the require graph,
also the requires inside functions: algorithm.js, parallel.js, puzzle-*.js, mech-mode.js, ...) and of the major version of Node. A changed solver,
dependency or board misses the cache.
Work order 134 (issue #85): the CPU count is NOT part of the key any more. The solver splits its search into a fixed number of shards (15, or --workers N)
and the CPU count decides only how many run at once (phone/parallel.js, phone/test-split-134.js), so the output is the same on every machine. The Node
version counts by its MAJOR number only: the exact version made every call miss on a machine with another patch level, and the outputs of Node 22.19 on
Windows x64 and of Node 22.23 on macOS arm64 were compared entry by entry and are equal (report of work order 134).
A call with a positive wall-clock cap (--search-ms=N, N above 0) tests the cap itself and is never cached. A call WITHOUT --search-ms uses the default cap of the tool
(8000 ms, wall clock) and IS cached: its result is then the one of the machine that recorded it (stable, never flaky).
Another major version of Node misses every call (loud), never a silent old answer.
The cache sees only literal relative require() calls: a closure file with a computed require() is refused (a strict error), because the key could not cover what it loads.
FREEZE_CACHE (the same variable as the Python caches):
  (unset)  no cache: every call starts the real solver (what `node phone/test-ladder.js` does by hand).
  strict   (run-tests.js sets it) a hit is served, a miss FAILS the test with the line to regenerate (a real search would be slow and has a budget).
  update   (regen-test-caches.js) a hit is served, a miss starts the real solver and is recorded; entries that were not used are dropped.
The cache of a test file is phone/fixtures/autospin-cache/NAME.json (NAME = the test file). Regenerate: node docs/shared-harness/regen-test-caches.js
*/
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const AUTOSPIN = path.join(__dirname, 'autospin.js');
const REQUIRE = /require\(\s*['"](\.{1,2}\/[^'"]+)['"]\s*\)/g;
const REGEN = 'node docs/shared-harness/regen-test-caches.js';

const mode = () => process.env.FREEZE_CACHE || '';
const callerName = () => path.basename((require.main && require.main.filename) || 'test', '.js');
const cacheFile = () => path.join(__dirname, 'fixtures', 'autospin-cache', `${callerName()}.json`);

function contentBytes(file) {
  const data = fs.readFileSync(file);
  return data.includes(0) ? data : Buffer.from(data.toString('latin1').replace(/\r\n/g, '\n'), 'latin1');   // text: line ends do not count; binary: as is
}
const digestOf = file => crypto.createHash('sha256').update(contentBytes(file)).digest('hex');
const label = file => path.relative(ROOT, file).split(path.sep).join('/');

const digests = new Map();   // (path, mtime, size) -> digest: a file that changed is read again
function fileDigest(file) {
  const st = fs.statSync(file);
  const k = `${file}|${st.mtimeMs}|${st.size}`;
  if (!digests.has(k)) digests.set(k, digestOf(file));
  return digests.get(k);
}

const COMPUTED_REQUIRE = /(^|[^.\w])require\(\s*[^'"\s)]/;
function requireClosure(entry) {
  const seen = new Set();
  const todo = [path.resolve(entry)];
  while (todo.length) {
    const file = todo.pop();
    if (seen.has(file)) continue;
    seen.add(file);
    const text = fs.readFileSync(file, 'utf8');
    for (const line of text.split(/\r?\n/)) {
      if (COMPUTED_REQUIRE.test(line) && !/^\s*(\/\/|\*|\/\*)/.test(line)) throw new Error(`autospin cache: ${label(file)} has a computed require(): the cache key cannot cover what it loads. Use a literal require('./x') or do not cache this program.`);
    }
    for (const m of text.matchAll(REQUIRE)) {
      const base = path.resolve(path.dirname(file), m[1]);
      for (const candidate of [base, `${base}.js`, `${base}.json`, path.join(base, 'index.js')]) {
        if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) { todo.push(candidate); break; }
      }
    }
  }
  return [...seen].sort();
}

function closureDigest(entry = AUTOSPIN) {
  const h = crypto.createHash('sha256');
  for (const file of requireClosure(entry)) h.update(`${label(file)}=${fileDigest(file)};`);
  return h.digest('hex');
}

const isFile = text => {
  if (typeof text !== 'string' || text.length < 4 || /[\r\n]/.test(text)) return false;
  try { return fs.statSync(text).isFile(); } catch (_) { return false; }
};

function part(arg) {
  const text = String(arg);
  if (isFile(text)) return { key: `F${fileDigest(path.resolve(text))}`, shown: label(path.resolve(text)) };
  const m = /^(--?[\w-]+)=(.+)$/.exec(text);
  if (m && isFile(m[2])) return { key: `E${m[1]}=${fileDigest(path.resolve(m[2]))}`, shown: `${m[1]}=${label(path.resolve(m[2]))}` };
  return { key: `A${text}`, shown: text };
}

const nodeMajor = (version = process.version) => /^v\d+/.exec(version)[0];

function keyOf(args) {
  const h = crypto.createHash('sha256');
  h.update(`v3;node=${nodeMajor()};${closureDigest()};`);
  const shown = [];
  for (const arg of args) {
    const p = part(arg);
    h.update(`${p.key.length}:${p.key};`);
    shown.push(p.shown);
  }
  return { key: h.digest('hex'), shown: shown.join(' ') };
}

let loaded = null;
const used = new Map();
let dirty = false;
function entries() {
  if (!loaded) {
    try { loaded = JSON.parse(fs.readFileSync(cacheFile(), 'utf8')).entries || {}; } catch (_) { loaded = {}; }
    if (mode() === 'update') process.on('exit', code => { if (code === 0) save(); });   // a failed run saw only part of the calls: it must not drop the others
  }
  return loaded;
}

function save() {
  if (!dirty && used.size === Object.keys(loaded).length) return;   // nothing new, nothing dropped
  const out = {};
  for (const [key, value] of [...used.entries()].sort((a, b) => a[1].args.localeCompare(b[1].args) || a[0].localeCompare(b[0]))) out[key] = value;
  fs.mkdirSync(path.dirname(cacheFile()), { recursive: true });
  fs.writeFileSync(cacheFile(), `${JSON.stringify({ note: `output of node phone/autospin.js ... (work order 78); regenerate with ${REGEN}`, entries: out }, null, 1)}\n`);
}

function runReal(args) {
  return new Promise(resolve => {
    const p = spawn(process.execPath, [AUTOSPIN, ...args], { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '';
    p.stdout.on('data', d => { out += d; });
    p.stderr.on('data', d => { out += d; });
    p.on('close', code => resolve({ code, out }));
  });
}

// A call with a positive wall-clock cap (--search-ms=1500) tests the cap itself: it always runs for real.
function wallClockCapped(args) {
  for (let i = 0; i < args.length; i++) {
    const m = /^--search-ms(?:=(.*))?$/.exec(String(args[i]));
    if (m) { const value = Number(m[1] !== undefined ? m[1] : args[i + 1]); if (value > 0) return true; }
  }
  return false;
}

/** Same result as the plain spawn of the tests: Promise of { code, out } (stdout and stderr together). args: everything after autospin.js. */
async function runAutospin(args) {
  const m = mode();
  if ((m !== 'strict' && m !== 'update') || wallClockCapped(args)) return runReal(args);
  const { key, shown } = keyOf(args);
  const hit = entries()[key];
  if (hit) { used.set(key, hit); return { code: hit.code, out: hit.out }; }
  if (m === 'strict') {
    throw new Error(`autospin cache miss (FREEZE_CACHE=strict) for: ${shown}\nThe solver code, a board file or the major version of Node changed. Regenerate: ${REGEN}`);
  }
  const result = await runReal(args);
  used.set(key, { args: shown, code: result.code, out: result.out });
  dirty = true;
  return result;
}

module.exports = { runAutospin, keyOf, closureDigest, requireClosure, cacheFile, nodeMajor, contentBytes };
