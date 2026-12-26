/*
Status: COMPLETE
Purpose: The result of every SINGLE test of a run of run-tests.js (work order 135, issue #86): collected per file, summed up in lines (what did not run and why), written as JSON.
A file that passes can hold tests that did not run (a recording that is not on the machine). Without this a PASS hides them, and two machines cannot be compared.

One test is a row [name, status, detail, missing]:
  status   ok, fail, error, skip, xfail, xpass, platform-skip (platform-skips.json), not-run
  detail   the reason of a skip or the last line of a failure
  missing  recordings below phone/ that the test looked for and that are not on this machine (see py_report.py)
Where the rows come from:
  Python   py_report.py runs the file and writes a report into the temp root of the child (REPORT_NAME); the kind is `unittest`
  others   the output: a line that starts with ok, not ok, PASS, FAIL or SKIP is one row (kind `lines`); a time at its end, (1.6 s), is cut off.
           A skip is printed as `SKIP name :: reason`. A plain Python script gives its PASS lines and the missing recordings of its report
The JSON (schema 2: review 135 added `platformSkips` and `environment`; a report of schema 1 is no report any more) is described at buildReport. The files with more than one shard keep one entry per shard (the split is the same on every machine).
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const crypto = require('crypto');
const os = require('os');

const SCHEMA = 2;
const REPORT_NAME = 'run-tests-report.json';   // in the temp root of the child: not counted as a leak
const LINE = /^(ok|not ok|PASS|FAIL|SKIP)\b[\s:-]*(\S.*)$/;
const LINE_STATUS = { ok: 'ok', PASS: 'ok', 'not ok': 'fail', FAIL: 'fail', SKIP: 'skip' };
const TIME_AT_END = /\s*[([]\d+(?:\.\d+)? ?m?s[)\]]\s*$/;
const DID_NOT_RUN = new Set(['skip', 'platform-skip', 'not-run']);
const MAX_NAME = 400;

function rowsFromOutput(output) {
  const rows = [];
  for (const line of String(output).split(/\r?\n/)) {
    const m = LINE.exec(line);
    if (!m) continue;
    let name = m[2];
    let detail = '';
    if (m[1] === 'SKIP' && name.includes(' :: ')) { const at = name.lastIndexOf(' :: '); detail = name.slice(at + 4); name = name.slice(0, at); }
    rows.push([name.replace(TIME_AT_END, '').slice(0, MAX_NAME), LINE_STATUS[m[1]], detail, []]);
  }
  return rows;
}

/** The rows of one child that has ended: {kind, tests, missing, folders}. `reportFile`: the report of py_report.py (may be absent). */
function collect(reportFile, output) {
  let data = null;
  try { data = JSON.parse(fs.readFileSync(reportFile, 'utf8')); } catch (_) { /* not a Python file, or it ended before the report */ }
  if (data && data.kind === 'unittest') return { kind: 'unittest', tests: data.tests, missing: data.missing, folders: data.folders };
  return { kind: 'lines', tests: rowsFromOutput(output), missing: data ? data.missing : [], folders: data ? data.folders : {} };
}

/** Turns the skipped rows that platform-skips.json names into `platform-skip` rows and returns the names that no row reported as skipped. */
function applyPlatformRows(results, skipsOfFile) {
  const open = new Map();
  for (const r of results) {
    const { tests } = skipsOfFile(r.base);
    if (tests.size && !open.has(r.base)) open.set(r.base, new Map(tests));
    for (const row of r.tests || []) {
      if (!tests.has(row[0]) || !['skip', 'platform-skip'].includes(row[1])) continue;
      row[1] = 'platform-skip';
      row[2] = tests.get(row[0]);
      open.get(r.base).delete(row[0]);
    }
  }
  return [...open].flatMap(([file, names]) => [...names.keys()].map(name => ({ file, name })));
}

/** Every test of the file was left out: the file is not a pass (statusOf in run-tests.js shows SKIP). */
const allSkipped = r => r.code === 0 && Boolean((r.tests || []).length) && r.tests.every(row => DID_NOT_RUN.has(row[1]));
const skippedRows = r => (r.tests || []).filter(row => row[1] === 'skip' || row[1] === 'not-run');
const shorten = (text, max) => (text.length > max ? `${text.slice(0, max - 3)}...` : text);

/** The lines after the table: what did not run, by reason, and the names that platform-skips.json took out. Nothing was skipped: no line. */
function skipLines(results, skippedFiles, platform = process.platform) {
  const lines = [];
  const groups = new Map();   // reason -> Map(file -> count)
  let total = 0;
  let skipped = 0;
  for (const r of results) {
    total += (r.tests || []).length;
    for (const row of skippedRows(r)) {
      skipped++;
      const reason = row[2] || (row[1] === 'not-run' ? 'did not run' : 'no reason given');
      if (!groups.has(reason)) groups.set(reason, new Map());
      const files = groups.get(reason);
      files.set(r.base, (files.get(r.base) || 0) + 1);
    }
  }
  if (skipped) {
    const files = new Set(results.filter(r => skippedRows(r).length).map(r => r.base));
    lines.push(`SKIPPED TESTS: ${skipped} of ${total} tests in ${files.size} file(s) did not run (a pass does not cover them), by reason:`);
    const count = group => [...group.values()].reduce((a, b) => a + b, 0);
    for (const [reason, group] of [...groups].sort((a, b) => count(b[1]) - count(a[1]) || a[0].localeCompare(b[0]))) {
      lines.push(shorten(`SKIPPED TESTS   ${count(group)} x ${shorten(reason, 200)}: ${[...group].map(([file, n]) => `${path.posix.basename(file)} (${n})`).join(', ')}`, 600));
    }
  }
  const whole = skippedFiles.filter(s => s.why === 'platform');
  const named = results.flatMap(r => (r.tests || []).filter(row => row[1] === 'platform-skip').map(row => ({ file: r.base, name: row[0], reason: row[2] })));
  if (whole.length || named.length) {
    lines.push(`PLATFORM SKIP: ${whole.length} file(s) and ${named.length} test(s) do not run on ${platform}, by name (docs/shared-harness/platform-skips.json):`);
    for (const s of whole) lines.push(`PLATFORM SKIP   ${s.file} (whole file): ${s.reason}`);
    for (const s of named) lines.push(`PLATFORM SKIP   ${s.file} :: ${s.name}: ${s.reason}`);
  }
  return lines;
}

/** Tests that passed (or files that looked) without a recording that is not on this machine: [{file, name, missing}]. A row of a skipped test is not here: it says so itself. */
function looksForMissing(files) {
  const out = [];
  for (const f of files) {
    for (const [name, status, , missing] of f.tests) if (!DID_NOT_RUN.has(status) && missing && missing.length) out.push({ file: f.file, name, missing });
    if (f.missing && f.missing.length) out.push({ file: f.file, name: '', missing: f.missing });
  }
  return out;
}

/** One line about looksForMissing, or ''. Some code looks for a file that is optional, so this machine alone cannot tell a hole: remote-run.js and compare-results.js can. */
function recordingsLine(results) {
  const looks = looksForMissing(results.map(r => ({ file: r.base, tests: r.tests || [], missing: r.missing || [] })));
  if (!looks.length) return '';
  const passed = looks.filter(l => l.name).length;
  return `RECORDINGS: ${passed} test(s) that ran and ${new Set(looks.map(l => l.file)).size} file(s) in all looked in vain for ${new Set(looks.flatMap(l => l.missing)).size} recording(s) that are not on this machine (the JSON of --json names them; some are optional files)`;
}

// ---- JSON ------------------------------------------------------------------------------------------------------------------------
/** The commit and the state of the working tree: {commit, dirty: [lines of git status]}. commit '' when git gives no answer. */
function gitState(root) {
  const git = args => spawnSync('git', ['-C', root, ...args], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  const head = git(['rev-parse', 'HEAD']);
  const status = git(['status', '--porcelain', '--untracked-files=all']);
  if (head.status !== 0 || status.status !== 0) return { commit: '', dirty: ['git gave no answer'] };
  return { commit: head.stdout.trim(), dirty: status.stdout.split(/\r?\n/).filter(Boolean) };
}

/**
 * The machine as far as it can change a result (review 135, L4): {python, system, libraries}. `python`: the version of the interpreter of the tests; `libraries`: the number of the
 * installed distributions and the SHA-256 of their sorted `name==version` lines; `system`: kind, release and architecture. A part that cannot be read is '' (the proof then refuses the report).
 * The equality proof prints them and asks that they are equal inside the row and equal to the present machine (compare-results.js).
 */
const LIBRARIES = "import json, sys\nfrom importlib import metadata\nrows = sorted({f'{d.metadata[\"Name\"]}=={d.version}'.lower() for d in metadata.distributions() if d.metadata[\"Name\"]})\nprint(json.dumps({'python': sys.version.split()[0], 'rows': rows}))";
function environmentOf(python, run = spawnSync) {
  const out = { python: '', system: `${os.type()} ${os.release()} ${os.arch()}`, libraries: '' };
  try {
    const done = run(python, ['-B', '-c', LIBRARIES], { encoding: 'utf8', windowsHide: true, maxBuffer: 16 * 1024 * 1024 });
    const data = done.status === 0 ? JSON.parse(done.stdout) : null;
    if (data && Array.isArray(data.rows) && data.rows.length) Object.assign(out, { python: String(data.python), libraries: `${data.rows.length} ${crypto.createHash('sha256').update(data.rows.join('\n')).digest('hex').slice(0, 16)}` });
  } catch (_) { /* '' says it */ }
  return out;
}
/** One text for the comparison of two machines states and for a line; '' when a part is not known. */
const environmentText = r => (r && r.environment && r.environment.python && r.environment.libraries && r.environment.system && r.node
  ? `node ${r.node}, python ${r.environment.python}, ${r.environment.system}, libraries ${r.environment.libraries}` : '');

/**
 * The JSON of a run. `before` and `after`: gitState at the start and at the end; a tree that is not clean at both, or another commit at the end, gives clean: false.
 * {schema, commit, clean, platform, layout: main folder|worktree, node, environment, tier: full|fast|changed, filter (the text of --only, or null), started (ISO), wallMs, jobs, exit, verdict,
 *  planned: [job names], notRun: [{file, why: platform|main folder, reason}], platformSkips: {files, tests, steps}, files: [{file, base, status, exit, ms, kind, tests: [rows], missing, folders}], complete: true}
 *  layout: in a worktree the local data stand outside the checkout, so some tests skip or read something else than in the main folder, where the merge check runs
 *  platformSkips: the numbers of the last line (run-tests.js): whole files and single tests that platform-skips.json left out of this run, steps of harness-check.js that it leaves out here
 *  folders: the folders below phone/ that the file listed, with the number of recordings in them (py_report.py)
 */
function buildReport({ before, after, layout, tier, filter, started, wallMs, jobs, verdict, planned, notRun, results, statusOf, platformSkips, environment }) {
  return {
    schema: SCHEMA, commit: before.commit, clean: Boolean(before.commit) && before.commit === after.commit && !before.dirty.length && !after.dirty.length,
    platform: process.platform, layout, node: process.version, environment: environment || { python: '', system: '', libraries: '' }, tier, filter: filter || null, started, wallMs, jobs, exit: verdict.code, verdict: verdict.line, planned, notRun,
    platformSkips: platformSkips || { files: 0, tests: 0, steps: 0 },
    files: results.map(r => ({ file: r.file, base: r.base || r.file, status: statusOf(r), exit: r.code, ms: r.ms, kind: r.kind || 'lines', tests: r.tests || [], missing: r.missing || [], folders: r.folders || {} })),
    complete: true,
  };
}

const stamp = date => date.toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
const reportName = ({ commit, tier, platform, started }) => `${(commit || 'no-commit').slice(0, 12)}-${tier}-${platform}-${stamp(new Date(started))}.json`;

/** `target` is a file, or a folder that exists: then the name is made from the commit, the tier, the platform and the time (a second report of the same second gets `-2`). A file that
 *  exists is never written over. Returns the path. */
function writeReport(target, report) {
  const folder = fs.existsSync(target) && fs.statSync(target).isDirectory();
  for (let n = 1; ; n++) {
    const file = folder ? path.join(target, reportName(report).replace(/\.json$/, n > 1 ? `-${n}.json` : '.json')) : target;
    try { fs.writeFileSync(file, JSON.stringify(report), { flag: 'wx' }); return file; }
    catch (error) { if (!folder || error.code !== 'EEXIST' || n >= 100) throw error; }
  }
}

/** A sentence when the target cannot take a report (asked before a long run), else ''. */
function targetProblem(target) {
  if (fs.existsSync(target)) return fs.statSync(target).isDirectory() ? '' : `${target} exists already (a report is never written over)`;
  return fs.existsSync(path.dirname(path.resolve(target))) ? '' : `the folder of ${target} does not exist`;
}

module.exports = { SCHEMA, REPORT_NAME, rowsFromOutput, collect, applyPlatformRows, allSkipped, skipLines, looksForMissing, recordingsLine, gitState, buildReport, reportName, writeReport, targetProblem, DID_NOT_RUN, environmentOf, environmentText };
