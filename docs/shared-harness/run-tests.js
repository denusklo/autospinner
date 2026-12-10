/*
Status: COMPLETE
Purpose: Discover every test file, run them in parallel with a per-file timeout, print a timing table, exit non-zero on any failure.
Usage: node docs/shared-harness/run-tests.js [--fast | --full] [--jobs N] [--timeout SEC] [--only SUBSTRING] [--list] [--record-timings]
  --fast  (default) every test file not listed as slow in test-tiers.json, plus `verify.js` without its heavy solver searches. Measured on the 8-core development machine (work order 60): about 40 s wall.
  --full  everything, including the slow files and `verify.js --full`.
  --jobs  parallel files (default: CPU count). --timeout: per-file limit in seconds (default 180: a hang guard, never a speed check; no file may run longer than 3 minutes).
Scheduling (work order 60): the longest files start first (longest-processing-time order from docs/shared-harness/test-timings.json,
seconds per file on an idle machine; unknown files count as 5 s). Without it the last alphabetical file (test_turn.py) started last and
set the wall time. --record-timings rewrites the file from this run (do it on an idle machine, after a green run).
Every run ends with the 10 slowest files. Worktree mode: in a builder worktree (no .venv, no local data) the main folder's venv is used and
TOS_SHOTS / TOS_CELLS_DATA default to the main folder's phone/screenshots and phone/datasets/cells (read only). The test processes run with
FREEZE_CACHE=strict: a stale subprocess cache FAILS with a clear message instead of starting the real solver (slow, and a wall-clock search
budget that fails under load). Regenerate with `node docs/shared-harness/regen-test-caches.js`.
Tier data: docs/shared-harness/test-tiers.json ({"slow": [relative paths], "skip": [files that match the name pattern but are not tests], "shards": {relative path of a unittest file: number of parallel shards}, "needsMainFolder": [files that cannot pass in a builder worktree]}). A file that is not listed is fast; keep each fast file under about 5 s.
Discovery: test_*.py, test-*.js under the repository (not .git, node_modules, .venv, phone/screenshots, *.bak*), plus verify.js.
*/
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn, spawnSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..', '..');
const SKIP_DIRS = new Set(['.git', 'node_modules', '.venv', 'screenshots', '__pycache__', 'portfolio-assets']);

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (!SKIP_DIRS.has(entry.name)) walk(path.join(dir, entry.name), out);
    } else if (/^test[_-].*\.(py|js)$/.test(entry.name) && !entry.name.includes('.bak')) {
      out.push(path.relative(ROOT, path.join(dir, entry.name)).replace(/\\/g, '/'));
    }
  }
  return out;
}

function discover() {
  return [...walk(ROOT), 'verify.js'].sort();
}

function loadTiers() {
  try { return JSON.parse(fs.readFileSync(path.join(__dirname, 'test-tiers.json'), 'utf8')); }
  catch (_) { return { slow: [], skip: [] }; }
}

// Repository venv when intact, else the python on PATH (python3 here can be an embedded build).
// A builder worktree has no .venv and no local data: use the main folder's venv, read-only (see worktree mode below).
function mainFolder() {
  const r = spawnSync('git', ['-C', ROOT, 'rev-parse', '--path-format=absolute', '--git-common-dir'], { encoding: 'utf8' });
  if (r.status !== 0) return ROOT;
  const main = path.dirname(path.resolve(r.stdout.trim()));
  const same = (a, b) => (process.platform === 'win32' ? a.toLowerCase() === b.toLowerCase() : a === b);   // drive letter and folder case do not matter on Windows
  return same(path.resolve(main), ROOT) ? ROOT : main;
}

function pythonCommand() {
  let venv = path.join(ROOT, '.venv');
  if (!fs.existsSync(path.join(venv, 'pyvenv.cfg'))) venv = path.join(mainFolder(), '.venv');
  const exe = path.join(venv, 'Scripts', 'python.exe');
  if (fs.existsSync(exe) && fs.existsSync(path.join(venv, 'pyvenv.cfg'))) return exe;
  return process.platform === 'win32' ? 'python' : 'python3';
}

const TIMINGS_FILE = path.join(__dirname, 'test-timings.json');

function loadTimings() {
  try { return JSON.parse(fs.readFileSync(TIMINGS_FILE, 'utf8')); } catch (_) { return {}; }
}

// Longest first: the files that take longest start first, so no long file starts late and sets the wall time.
function schedule(jobs, timings) {
  const weight = job => (typeof timings[job.file] === 'number' ? timings[job.file] : 5);
  return jobs.slice().sort((a, b) => weight(b) - weight(a) || a.file.localeCompare(b.file));
}

function plan(files, tiers, full) {
  const slow = new Set(tiers.slow || []);
  const skip = new Set(tiers.skip || []);
  // Files that only work in the main folder (their rule names the main folder's path, e.g. the hook tests). A builder worktree skips them
  // and says so; they run in the main folder after the merge.
  const main = new Set(mainFolder() === ROOT ? [] : tiers.needsMainFolder || []);
  for (const file of files) if (main.has(file)) console.log(`SKIP (needs the main folder, worktree run): ${file}`);
  const selected = files.filter(file => !skip.has(file) && !main.has(file) && (full || !slow.has(file)));
  const shards = tiers.shards || {};
  const jobs = [];
  for (const file of selected) {
    const count = Number(shards[file]) || 1;
    if (file.endsWith('.py') && count > 1) {   // one long unittest file runs as COUNT parallel shards (shard_unittest.py)
      for (let index = 0; index < count; index++) {
        jobs.push({ file: `${file}#${index + 1}/${count}`, command: pythonCommand(), args: ['-B', 'docs/shared-harness/shard_unittest.py', file, String(index), String(count)] });
      }
    } else if (file.endsWith('.py')) jobs.push({ file, command: pythonCommand(), args: ['-B', file] });
    else if (file === 'verify.js' && full && Number(tiers.verifyShards) > 1) {   // the slow blocks of verify.js run as parallel shards
      for (let index = 0; index < tiers.verifyShards; index++) jobs.push({ file: `verify.js#${index + 1}/${tiers.verifyShards}`, command: process.execPath, args: [file, '--full', `--shard=${index}/${tiers.verifyShards}`] });
    } else jobs.push({ file, command: process.execPath, args: file === 'verify.js' && full ? [file, '--full'] : [file] });
  }
  return jobs;
}

// Environment of every test process. Worktree mode: when the repository root is a builder worktree, saved evidence and the
// cell model are read (read-only) from the main folder unless TOS_SHOTS / TOS_CELLS_DATA are already set.
// BLAS/OpenMP/OpenCV thread pools are limited to 1 thread: the files already run in parallel, so 16 processes with 16 threads each only fight for the cores.
function testEnv() {
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: '1' };
  if (!env.FREEZE_CACHE) env.FREEZE_CACHE = 'strict';
  env.TOS_EVAL_SANDBOX = '1';   // tests never write the real review store (review_queue.store refuses it)
  for (const name of ['OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS']) if (!env[name]) env[name] = '1';
  const main = mainFolder();
  if (main !== ROOT) {
    if (!env.TOS_SHOTS) env.TOS_SHOTS = path.join(main, 'phone', 'screenshots');
    if (!env.TOS_CELLS_DATA) env.TOS_CELLS_DATA = path.join(main, 'phone', 'datasets', 'cells');
  }
  return env;
}

function runOne(job, timeoutMs) {
  return new Promise(resolve => {
    const started = Date.now();
    const child = spawn(job.command, job.args, { cwd: ROOT, env: testEnv() });
    let output = '';
    let timedOut = false;
    child.stdout.on('data', chunk => { output += chunk; });
    child.stderr.on('data', chunk => { output += chunk; });
    const timer = setTimeout(() => { timedOut = true; child.kill(); }, timeoutMs);
    child.on('error', error => { clearTimeout(timer); resolve({ ...job, code: 127, ms: Date.now() - started, output: String(error) }); });
    child.on('close', code => {
      clearTimeout(timer);
      resolve({ ...job, code: timedOut ? 124 : code, ms: Date.now() - started, output, timedOut });
    });
  });
}

async function runAll(jobs, concurrency, timeoutMs) {
  const results = [];
  let next = 0;
  async function worker() {
    while (next < jobs.length) {
      const job = jobs[next++];
      results.push(await runOne(job, timeoutMs));
    }
  }
  await Promise.all(Array.from({ length: Math.max(1, concurrency) }, worker));
  return results;
}

function table(results, wallMs) {
  const rows = results.slice().sort((a, b) => b.ms - a.ms);
  const line = r => `${r.code === 0 ? 'PASS' : r.timedOut ? 'TIME' : 'FAIL'} ${(r.ms / 1000).toFixed(1).padStart(6)} s  exit ${String(r.code).padEnd(3)} ${r.file}`;
  const failed = rows.filter(r => r.code !== 0);
  const sum = rows.reduce((s, r) => s + r.ms, 0);
  const lines = rows.map(line);
  lines.push(`${rows.length} files, ${failed.length} failed, wall ${(wallMs / 1000).toFixed(1)} s, sum ${(sum / 1000).toFixed(1)} s, sum/wall ${(sum / Math.max(1, wallMs)).toFixed(1)}`);
  lines.push('SLOWEST 10 FILES:');
  for (const r of rows.slice(0, 10)) lines.push('  ' + line(r));
  return lines.join('\n');
}

async function main() {
  const argv = process.argv.slice(2);
  const arg = name => { const i = argv.indexOf(name); return i >= 0 ? argv[i + 1] : undefined; };
  const full = argv.includes('--full');
  const files = discover();
  let jobs = plan(files, loadTiers(), full);
  if (arg('--only')) jobs = jobs.filter(job => job.file.includes(arg('--only')));
  if (argv.includes('--list')) { console.log(jobs.map(job => job.file).join('\n')); return 0; }
  const concurrency = Number(arg('--jobs')) || os.cpus().length;
  const timeoutSec = Number(arg('--timeout')) || 180;
  const started = Date.now();
  const results = await runAll(schedule(jobs, loadTimings()), concurrency, timeoutSec * 1000);
  console.log(table(results, Date.now() - started));
  const failed = results.filter(r => r.code !== 0);
  for (const r of failed) console.error(`\n--- ${r.file} (exit ${r.code}${r.timedOut ? ', timed out' : ''}) ---\n${r.output.split(/\r?\n/).slice(-25).join('\n')}`);
  if (argv.includes('--record-timings')) {
    // Only files that passed are recorded (a failing file can stop early and look fast); a full run replaces the whole table (no stale keys).
    const timings = Object.fromEntries(results.filter(r => r.code === 0).sort((a, b) => a.file.localeCompare(b.file)).map(r => [r.file, Math.round(r.ms / 100) / 10]));
    fs.writeFileSync(TIMINGS_FILE, JSON.stringify({ ...(full ? {} : loadTimings()), ...timings }, null, 1) + '\n');
    console.log(`timings of ${Object.keys(timings).length} passed files recorded in ${path.relative(ROOT, TIMINGS_FILE)}`);
  }
  console.log(failed.length ? `RUN_TESTS FAIL (${full ? 'full' : 'fast'})` : `RUN_TESTS PASS (${full ? 'full' : 'fast'})`);
  return failed.length ? 1 : 0;
}

if (require.main === module) main().then(code => process.exit(code), error => { console.error(error); process.exit(1); });
module.exports = { discover, plan, loadTiers, schedule, pythonCommand, testEnv };
