/*
Status: COMPLETE
Purpose: Discover every test file, run them in parallel with a per-file timeout, print a timing table, exit non-zero on any failure.
Usage: node docs/shared-harness/run-tests.js [--fast | --full] [--jobs N] [--timeout SEC] [--only SUBSTRING] [--list]
  --fast  (default) every test file not listed as slow in test-tiers.json, plus `verify.js` without its heavy solver searches. Target: whole tier under 30 s wall.
  --full  everything, including the slow files and `verify.js --full`.
  --jobs  parallel files (default: CPU count). --timeout: per-file limit in seconds (default 60 fast, 900 full).
Tier data: docs/shared-harness/test-tiers.json ({"slow": [relative paths], "skip": [files that match the name pattern but are not tests]}). A file that is not listed is fast; keep each fast file under about 5 s.
Discovery: test_*.py, test-*.js under the repository (not .git, node_modules, .venv, phone/screenshots, *.bak*), plus verify.js.
*/
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');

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
function pythonCommand() {
  const venv = path.join(ROOT, '.venv');
  const exe = path.join(venv, 'Scripts', 'python.exe');
  if (fs.existsSync(exe) && fs.existsSync(path.join(venv, 'pyvenv.cfg'))) return exe;
  return process.platform === 'win32' ? 'python' : 'python3';
}

function plan(files, tiers, full) {
  const slow = new Set(tiers.slow || []);
  const skip = new Set(tiers.skip || []);
  const selected = files.filter(file => !skip.has(file) && (full || !slow.has(file)));
  return selected.map(file => {
    if (file.endsWith('.py')) return { file, command: pythonCommand(), args: ['-B', file] };
    return { file, command: process.execPath, args: file === 'verify.js' && full ? [file, '--full'] : [file] };
  });
}

function runOne(job, timeoutMs) {
  return new Promise(resolve => {
    const started = Date.now();
    const child = spawn(job.command, job.args, { cwd: ROOT, env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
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
  const lines = rows.map(r => `${r.code === 0 ? 'PASS' : r.timedOut ? 'TIME' : 'FAIL'} ${(r.ms / 1000).toFixed(1).padStart(6)} s  exit ${String(r.code).padEnd(3)} ${r.file}`);
  const failed = rows.filter(r => r.code !== 0);
  lines.push(`${rows.length} files, ${failed.length} failed, wall ${(wallMs / 1000).toFixed(1)} s, sum ${(rows.reduce((s, r) => s + r.ms, 0) / 1000).toFixed(1)} s`);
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
  const timeoutSec = Number(arg('--timeout')) || (full ? 900 : 60);
  const started = Date.now();
  const results = await runAll(jobs, concurrency, timeoutSec * 1000);
  console.log(table(results, Date.now() - started));
  const failed = results.filter(r => r.code !== 0);
  for (const r of failed) console.error(`\n--- ${r.file} (exit ${r.code}${r.timedOut ? ', timed out' : ''}) ---\n${r.output.split(/\r?\n/).slice(-25).join('\n')}`);
  console.log(failed.length ? `RUN_TESTS FAIL (${full ? 'full' : 'fast'})` : `RUN_TESTS PASS (${full ? 'full' : 'fast'})`);
  return failed.length ? 1 : 0;
}

if (require.main === module) main().then(code => process.exit(code), error => { console.error(error); process.exit(1); });
module.exports = { discover, plan, loadTiers };
