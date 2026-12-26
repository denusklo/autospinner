/*
Status: COMPLETE
Purpose: Does py_report.py change the result of a Python test file? (review of work order 135, M4; issue #86). Since order 135 every Python test file runs through py_report.py, which puts
         probes on os.stat, os.listdir, os.scandir and open, and on Windows also on os.path.exists, isfile, isdir and lexists. This program runs every Python job of the full tier TWICE on
         the machine where it is started, one run after the other: directly, as before order 135 (`python -B FILE`; a shard without the report variables, so py_report.install changes
         nothing), and through the layer, as run-tests.js runs it. Both runs get the same environment (runOne of run-tests.js). A job is DIFFERENT when the exit code differs, when the
         summary lines of unittest differ (`Ran N tests`, `OK`, `FAILED (...)`, without the time), or when the report of the layer holds fewer tests than `Ran N` says.
         A job of which one run reached its time limit (a busy machine) has NO COMPARISON: it is not a difference and it did not run; the summary asks for it again.
         The Windows branch of the probes runs only on the PC, so the run that counts for the merge is the one on the PC.
Usage: node docs/shared-harness/py-report-ab.js [--jobs N] [--only SUBSTRING] [--out FILE]      every Python job (about twice the time of the Python part of the full tier):
                                                                                                node docs/shared-harness/watch-job.js py-report-ab -- node docs/shared-harness/py-report-ab.js
       node docs/shared-harness/py-report-ab.js --plan [--budget SEC] [--jobs N]                print the slices: each stays under SEC seconds (default 150) by the recorded times
       node docs/shared-harness/py-report-ab.js --slice I [--budget SEC] [--jobs N] --out FILE  run slice I and append its result (one JSON line) to FILE
       node docs/shared-harness/py-report-ab.js --summary FILE                                  the verdict over the lines of FILE: every Python job of the tier must be in them
  --jobs N    files at the same time (default 2). The two runs of one file never run at the same time.
  A slice is planned from test-timings.json (a file without a time counts as 5 s): the files in the order of their names, as many as fit. A file whose two runs alone take longer than
  the budget is in no slice: --plan names it (LONG) and --summary asks for it; only the full command or `--only NAME` runs it.
  Every line of FILE holds the commit, the state of the tree and the platform: --summary refuses lines of two commits, of a tree that was not clean, or of two platforms.
Last line: `PY_REPORT_AB PASS|FAIL|INCOMPLETE ...`. Exit codes: 0 no job differs and every Python job ran; 1 a job differs; 2 wrong use; 3 INCOMPLETE (jobs that did not run, lines that
do not belong together). A test that fails in both runs in the same way is not a difference: this program compares, the tier judges.
Tests: test-py-report-ab.js. No phone, no network.
*/
'use strict';

const fs = require('fs');
const path = require('path');
const runner = require('./run-tests.js');
const perTest = require('./per-test.js');
const { loadSkips } = require('./platform.js');

const ROOT = path.resolve(__dirname, '..', '..');
const DEFAULT_BUDGET = 150;
const UNKNOWN_SEC = 5;

/** The Python jobs of the full tier, in the order of their names. A single test that platform-skips.json names for this platform is NOT left out here (the direct run cannot leave it
 *  out): both runs hold it, and it fails in both in the same way. A whole file of the list is left out, as in the tier. */
function pythonJobs(files = runner.discover(), tiers = runner.loadTiers(), entries = loadSkips({ files })) {
  return runner.plan(files, tiers, true, entries, []).filter(job => job.base.endsWith('.py')).sort((a, b) => a.file.localeCompare(b.file));
}

/** The slices: {slices: [[job names]], long: [job names]}. The estimated time of a slice: the sum of both runs of its files, divided by the files that run at the same time. */
function slices(names, timings, budgetSec, parallel) {
  const cost = name => 2 * (typeof timings[name] === 'number' ? timings[name] : UNKNOWN_SEC);
  const out = { slices: [], long: [] };
  let now = [];
  let sum = 0;
  for (const name of names) {
    if (cost(name) > budgetSec) { out.long.push(name); continue; }
    const next = sum + cost(name);
    if (now.length && Math.max(next / Math.max(1, parallel), ...[...now, name].map(cost)) > budgetSec) { out.slices.push(now); now = []; sum = 0; }
    now.push(name);
    sum += cost(name);
  }
  if (now.length) out.slices.push(now);
  return out;
}

/** The lines of unittest that must be equal in both runs, without the time. */
const summary = output => String(output).split(/\r?\n/).filter(line => /^(Ran \d+ tests?|OK\b|FAILED \(|NO TESTS|STRICT CACHE)/.test(line)).map(line => line.replace(/ in [\d.]+s$/, '').replace(/First: .*/, ''));

/** '' when both runs of one job are equal, else the sentence. `direct`, `layer`: results of runOne. */
function difference(direct, layer) {
  const [x, y] = [summary(direct.output), summary(layer.output)];
  if (direct.code !== layer.code || x.join(' | ') !== y.join(' | ')) return `directly exit ${direct.code} [${x.join(' | ')}]; through py_report.py exit ${layer.code} [${y.join(' | ')}]`;
  const ran = /^Ran (\d+)/.exec(y.filter(line => /^Ran/.test(line)).pop() || '');
  if (layer.kind === 'unittest' && ran && Number(ran[1]) > layer.tests.length) return `unittest ran ${ran[1]} tests, the report of py_report.py holds ${layer.tests.length}`;
  if (layer.code === 0 && layer.kind === 'unittest' && ran && Number(ran[1]) > 0 && !layer.tests.length) return 'the report of py_report.py is empty';
  return '';
}

/** Both runs of every job, the two runs of one job one after the other: [{file, different, tests, ms}]. deps (tests only): {runOne}. */
async function compareJobs(jobs, parallel, deps = {}) {
  const runOne = deps.runOne || runner.runOne;
  const timings = runner.loadTimings();
  const out = [];
  let next = 0;
  const worker = async () => {
    while (next < jobs.length) {
      const job = jobs[next++];
      const limit = runner.fileLimitSec(job.file, timings, 0) * 1000;
      const sharded = job.args.some(arg => /shard_unittest\.py$/.test(arg));
      const direct = await runOne({ ...job, direct: true, args: sharded ? job.args : ['-B', job.base] }, limit, { priority: runner.priorityLevel() });
      const layer = await runOne(job, limit, { priority: runner.priorityLevel() });
      const none = direct.timedOut || layer.timedOut ? `a run reached its time limit (directly: ${direct.timedOut ? 'yes' : 'no'}, through py_report.py: ${layer.timedOut ? 'yes' : 'no'})` : '';
      const different = none ? '' : difference(direct, layer);
      out.push({ file: job.file, different, ...(none ? { noComparison: none } : {}), tests: (layer.tests || []).length, ms: direct.ms + layer.ms });
      console.log(`${none ? 'NO COMPARISON' : different ? 'DIFFERENT' : 'same     '} ${job.file}${none || different ? `: ${none || different}` : ` (exit ${layer.code}, ${(layer.tests || []).length} tests)`}`);
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, parallel) }, worker));
  return out.sort((a, b) => a.file.localeCompare(b.file));
}

/** The verdict over result lines: {code, line}. `lines`: [{commit, clean, platform, files: [{file, different}]}]; `wanted`: the names of all Python jobs. */
function verdict(lines, wanted) {
  const no = text => ({ code: 3, line: `PY_REPORT_AB INCOMPLETE: ${text}` });
  if (!lines.length) return no('no result line');
  for (const key of ['commit', 'platform']) { const values = [...new Set(lines.map(line => String(line[key])))]; if (values.length > 1) return no(`the lines hold ${values.length} values of ${key}: ${values.join(', ').slice(0, 120)}`); }
  if (!lines[0].commit) return no('the lines name no commit');
  if (lines.some(line => line.clean !== true)) return no('a line comes from a tree that was not clean, or that changed during the run');
  const seen = new Map();
  for (const line of lines) for (const f of line.files || []) if (!f.noComparison) seen.set(f.file, [...(seen.get(f.file) || []), f.different]);   // a run that reached its time limit compared nothing: the job is still open
  const what = `on ${lines[0].platform}, commit ${String(lines[0].commit).slice(0, 12)}`;
  const bad = [...seen].filter(([, results]) => results.some(Boolean));
  if (bad.length) return { code: 1, line: `PY_REPORT_AB FAIL: ${bad.length} of ${seen.size} Python job(s) differ ${what}, first ${bad[0][0]}: ${bad[0][1].find(Boolean)}` };
  const open = wanted.filter(name => !seen.has(name));
  if (open.length) return no(`${open.length} of ${wanted.length} Python job(s) did not run ${what}, first ${open[0]}; 0 of the ${seen.size} that ran differ`);
  return { code: 0, line: `PY_REPORT_AB PASS: ${wanted.length} Python jobs, each run directly and through py_report.py ${what}: 0 different` };
}

function readLines(file) {
  return fs.readFileSync(file, 'utf8').split(/\r?\n/).filter(line => line.trim()).map((line, n) => { try { return JSON.parse(line); } catch (_) { throw new Error(`${file}: line ${n + 1} is no JSON`); } });
}

async function main(argv) {
  const arg = name => { const i = argv.indexOf(name); return i >= 0 ? argv[i + 1] : undefined; };
  const number = (name, standard) => { const value = arg(name); if (value === undefined) return standard; if (!/^\d+$/.test(value) || Number(value) < 1) throw new Error(`${name} needs a number from 1`); return Number(value); };
  const known = ['--jobs', '--only', '--out', '--plan', '--budget', '--slice', '--summary'];
  const stray = argv.find((word, n) => word.startsWith('-') ? !known.includes(word) : !known.includes(argv[n - 1]) || argv[n - 1] === '--plan');
  if (stray !== undefined) throw new Error(`unknown argument ${stray}`);
  const parallel = number('--jobs', 2);
  const budget = number('--budget', DEFAULT_BUDGET);
  const all = pythonJobs();
  const names = all.map(job => job.file);
  if (argv.includes('--summary')) {
    if (!arg('--summary')) throw new Error('--summary needs the file');
    const result = verdict(readLines(arg('--summary')), names);
    console.log(result.line);
    return result.code;
  }
  const split = slices(names, runner.loadTimings(), budget, parallel);
  if (argv.includes('--plan')) {
    split.slices.forEach((slice, n) => console.log(`slice ${n + 1}/${split.slices.length}: ${slice.length} job(s): ${slice.join(', ')}`));
    for (const name of split.long) console.log(`LONG (its two runs alone take longer than ${budget} s by the recorded time; in no slice): ${name}`);
    console.log(`${names.length} Python jobs: ${split.slices.length} slice(s) under ${budget} s at --jobs ${parallel}, ${split.long.length} LONG job(s)`);
    return 0;
  }
  let jobs = all;
  let label = 'all';
  if (argv.includes('--slice')) {
    const index = number('--slice', 0);
    if (index < 1 || index > split.slices.length) throw new Error(`--slice needs a number from 1 to ${split.slices.length} (--plan)`);
    if (!arg('--out')) throw new Error('--slice needs --out FILE (the summary reads it)');
    jobs = all.filter(job => split.slices[index - 1].includes(job.file));
    label = `slice ${index}/${split.slices.length}`;
  }
  if (arg('--only')) { jobs = jobs.filter(job => job.file.includes(arg('--only'))); label += `, only ${arg('--only')}`; }
  if (!jobs.length) throw new Error('no Python job is selected');
  runner.setPriority(process.pid, runner.priorityLevel());
  runner.resetTempState();
  runner.installInterruptCleanup();
  const before = perTest.gitState(ROOT);
  const started = Date.now();
  const files = await compareJobs(jobs, parallel);
  await runner.retryPending();
  const after = perTest.gitState(ROOT);
  const line = { commit: before.commit, clean: Boolean(before.commit) && before.commit === after.commit && !before.dirty.length && !after.dirty.length, platform: process.platform, label, files, seconds: Math.round((Date.now() - started) / 1000) };
  if (arg('--out')) fs.appendFileSync(arg('--out'), `${JSON.stringify(line)}\n`);
  const bad = files.filter(f => f.different);
  const open = files.filter(f => f.noComparison);
  console.log(`${label}: ${files.length} Python job(s), each run directly and through py_report.py on ${process.platform}: ${bad.length} different, ${open.length} without a comparison (time limit); ${line.seconds} s${line.clean ? '' : '; the tree was NOT clean: these lines do not count for --summary'}`);
  if (argv.includes('--slice') || arg('--only')) {
    console.log(bad.length ? `PY_REPORT_AB FAIL: ${bad.length} job(s) of this part differ` : `PY_REPORT_AB PART (${label}): 0 different${open.length ? `, ${open.length} job(s) without a comparison: run them again (--only NAME)` : ''}; the verdict over all jobs: --summary ${arg('--out') || 'FILE'}`);
    return bad.length ? 1 : open.length ? 3 : 0;
  }
  const result = verdict([line], names);
  console.log(result.line);
  return result.code;
}

if (require.main === module) {
  const argv = process.argv.slice(2);
  if (argv.includes('--help') || argv.includes('-h')) console.log(fs.readFileSync(__filename, 'utf8').split('*/')[0].slice(3).trim());
  else main(argv).then(code => process.exit(code), error => { console.error(`PY_REPORT_AB ERROR: ${error.message}`); process.exit(2); });
}
module.exports = { pythonJobs, slices, summary, difference, compareJobs, verdict, DEFAULT_BUDGET };
