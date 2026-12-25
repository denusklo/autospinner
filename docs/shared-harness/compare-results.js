/*
Status: COMPLETE
Purpose: Are the results of the two machines EQUAL, test by test? (work order 135, issue #86). It compares two reports of `run-tests.js --json` for one commit, and it judges the
         equality proof: the condition for anybody to propose that a run on the second machine counts as the merge check (SECOND-MACHINE.md, "What the result counts for").
         This program changes no rule. A PASS of the proof is evidence for the commander and the user, who decide.
Usage: node docs/shared-harness/compare-results.js PC.json OTHER.json                 compare two reports
       node docs/shared-harness/compare-results.js --proof FOLDER [--base BRANCH]     the proof over the reports in FOLDER (default branch master)
Equal means: the same files ran, each file ended the same way (passed or not), and every single test has the same status on both machines. A test that looked in vain for a recording on
one machine only (`missing`, see py_report.py) is a difference, also when it passed on both; so is a folder that a file listed with another number of recordings. The only difference that is allowed is a test that platform-skips.json names FOR THAT PLATFORM in
that commit (read from git, not from the report): it is counted and printed. A test that both machines skipped is equal and is counted: neither machine showed anything about it.
Not comparable (exit 2, never `equal`): another commit, tier or filter; a tree that was not clean; a report without its end mark; a file that is no report.
The proof: take the full runs of the PC in its main folder on the first-parent line of the branch, newest first. The LAST THREE commits that have one must each have a full run of the second machine too, all
those runs passed (exit 0) and all are equal. A commit in this row without a report of the second machine, with a failed run or with one difference breaks the row: there is no way to leave it
out except to delete its report. Reports of other commits (branches) are named and not counted.
Exit codes: 0 equal / proof holds; 1 a difference / the proof does not hold; 2 not comparable or wrong use.
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { SCHEMA } = require('./per-test.js');
const { skipsOf, LIST_NAME } = require('./platform.js');

const ROOT = path.resolve(__dirname, '..', '..');
const PC = 'win32';
const ROW = 3;   // commits in a row

class NotComparable extends Error {}

function gitAt(repo) {
  return args => spawnSync('git', ['-C', repo, ...args], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
}

/** platform-skips.json as it was in the commit. */
function listAt(git, commit) {
  const done = git(['show', `${commit}:${LIST_NAME}`]);
  if (done.status !== 0) throw new NotComparable(`git cannot show ${LIST_NAME} of ${commit}`);
  return JSON.parse(done.stdout).skips;
}

function readReport(file) {
  let r;
  try { r = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (error) { throw new NotComparable(`${file} is no report (${error.message})`); }
  if (!r || r.schema !== SCHEMA || r.complete !== true || !Array.isArray(r.files) || !Array.isArray(r.planned) || !Array.isArray(r.notRun)) throw new NotComparable(`${file} is no complete report of run-tests.js --json (schema ${SCHEMA})`);
  const lacking = r.planned.filter(name => r.files.filter(f => f.file === name).length !== 1);
  if (lacking.length) throw new NotComparable(`${file}: ${lacking.length} planned file(s) without exactly one result, first ${lacking[0]}`);
  return r;
}

/** {differences: [text], named: [text], tests, bothSkipped}. `entries`: platform-skips.json of the commit. Throws NotComparable. */
function compare(a, b, entries) {
  for (const [what, one, two] of [['commit', a.commit, b.commit], ['tier', a.tier, b.tier], ['filter', a.filter, b.filter]]) if (one !== two) throw new NotComparable(`another ${what}: ${one} and ${two}`);
  if (!a.commit) throw new NotComparable('no commit in the reports');
  for (const r of [a, b]) if (r.clean !== true) throw new NotComparable(`the working tree on ${r.platform} was not clean, or it changed during the run`);
  const out = { differences: [], named: [], tests: 0, bothSkipped: 0 };
  const sides = [a, b];
  const byFile = sides.map(r => new Map(r.files.map(f => [f.file, f])));
  const say = (file, text) => out.differences.push(`${file}: ${text}`);
  for (const file of new Set(sides.flatMap(r => r.files.map(f => f.file)))) {
    const [x, y] = byFile.map(m => m.get(file));
    if (!x || !y) {
      const absent = x ? b : a;
      const reason = skipsOf(entries, (x || y).base, absent.platform).whole;
      if (reason) out.named.push(`${(x || y).base} (whole file) on ${absent.platform}`);
      else say(file, `no result on ${absent.platform}${(absent.notRun.find(n => n.file === (x || y).base) || { reason: '' }).reason ? ` (${absent.notRun.find(n => n.file === (x || y).base).reason})` : ''}`);
      continue;
    }
    if ((x.exit === 0) !== (y.exit === 0)) say(file, `exit ${x.exit} on ${a.platform}, ${y.exit} on ${b.platform}`);
    if (x.kind !== y.kind) say(file, `the results were read in two ways (${x.kind}, ${y.kind})`);
    const rows = [x, y].map(f => {
      const names = new Map();
      for (const [name, status, , missing] of f.tests) names.set(name, [...(names.get(name) || []), { status, missing: [...(missing || [])].sort().join(', ') }]);
      return names;
    });
    for (const name of new Set(rows.flatMap(names => [...names.keys()]))) {
      const [p, q] = rows.map(names => names.get(name) || []);
      out.tests += Math.max(p.length, q.length);
      const off = [[p, a], [q, b]].find(([list]) => list.some(row => row.status === 'platform-skip'));
      if (off) {   // the list of the commit decides, not the word in the report
        if (skipsOf(entries, x.base, off[1].platform).tests.has(name)) out.named.push(`${x.base} :: ${name} on ${off[1].platform}`);
        else say(file, `${name}: left out on ${off[1].platform}, but ${LIST_NAME} does not name it`);
        continue;
      }
      const text = list => (list.length ? list.map(row => row.status).sort().join(' + ') : 'no result');
      if (text(p) !== text(q)) say(file, `${name}: ${text(p)} on ${a.platform}, ${text(q)} on ${b.platform}`);
      else if (p.map(row => row.missing).sort().join('; ') !== q.map(row => row.missing).sort().join('; ')) {
        const only = [p, q].map(list => list.map(row => row.missing).filter(Boolean).join('; ') || 'nothing');
        say(file, `${name}: ${text(p)} on both, but it looked in vain for ${only[0]} on ${a.platform} and ${only[1]} on ${b.platform}`);
      } else out.bothSkipped += p.filter(row => row.status === 'skip' || row.status === 'not-run').length;
    }
    const [m, n] = [x, y].map(f => [...(f.missing || [])].sort().join(', '));
    if (m !== n) say(file, `outside of the tests it looked in vain for ${m || 'nothing'} on ${a.platform} and ${n || 'nothing'} on ${b.platform}`);
    const [f, g] = [x, y].map(one => one.folders || {});
    for (const folder of new Set([...Object.keys(f), ...Object.keys(g)])) if (f[folder] !== g[folder]) say(file, `it listed phone/${folder} with ${f[folder] ?? 'no'} recordings on ${a.platform} and ${g[folder] ?? 'no'} on ${b.platform}`);
  }
  return out;
}

/** The proof over a folder: {ok, lines}. */
function proof(folder, branch, git) {
  const lines = [];
  const reports = [];
  for (const name of fs.readdirSync(folder).filter(n => n.endsWith('.json')).sort()) {
    let r;
    try { r = readReport(path.join(folder, name)); } catch (error) { if (!(error instanceof NotComparable)) throw error; lines.push(`NOT COUNTED ${error.message}`); continue; }
    if (r.tier !== 'full' || r.filter || r.clean !== true || r.layout !== 'main folder') {
      lines.push(`NOT COUNTED ${name}: ${r.tier} tier${r.filter ? `, only ${r.filter}` : ''}${r.clean === true ? '' : ', the tree was not clean'}${r.layout === 'main folder' ? '' : ', not in a main folder'}`);
      continue;
    }
    reports.push({ name, r });
  }
  const list = git(['rev-list', '--first-parent', branch]);
  if (list.status !== 0) throw new NotComparable(`git does not know the branch ${branch}`);
  const line = list.stdout.split(/\r?\n/).filter(Boolean);
  for (const { name, r } of reports) if (!line.includes(r.commit)) lines.push(`NOT COUNTED ${name}: ${r.commit.slice(0, 12)} is not on the line of ${branch}`);
  const row = line.filter(commit => reports.some(({ r }) => r.commit === commit && r.platform === PC)).slice(0, ROW);
  let ok = row.length === ROW;
  if (!ok) lines.push(`ONLY ${row.length} commit(s) of ${branch} have a full run of the PC here; the proof needs the last ${ROW}`);
  for (const commit of row) {
    const of = pc => reports.filter(({ r }) => r.commit === commit && (r.platform === PC) === pc);
    const [mine, other] = [of(true), of(false)];
    const bad = [];
    if (!other.length) bad.push('no full run of the second machine');
    for (const { name, r } of [...mine, ...other]) if (r.exit !== 0) bad.push(`${name}: exit ${r.exit} (${r.verdict})`);
    let sum = null;
    const entries = bad.length ? [] : listAt(git, commit);
    for (const x of bad.length ? [] : mine) for (const y of other) {
      sum = compare(x.r, y.r, entries);
      if (sum.differences.length) bad.push(`${x.name} and ${y.name}: ${sum.differences.length} difference(s), first ${sum.differences[0]}`);
    }
    if (bad.length) ok = false;
    lines.push(bad.length ? `BREAKS THE ROW ${commit.slice(0, 12)}: ${bad.join('; ')}` : `EQUAL ${commit.slice(0, 12)}: ${sum.tests} tests, ${sum.named.length} named skip(s), ${sum.bothSkipped} skipped on both; ${mine.length} run(s) of the PC, ${other.length} of the second machine`);
  }
  return { ok, lines };
}

function main(argv) {
  const args = [...argv];
  const take = name => { const i = args.indexOf(name); if (i < 0) return null; const [, value] = args.splice(i, 2); if (!value || value.startsWith('--')) throw new NotComparable(`${name} needs a value`); return value; };
  try {
    const repo = take('--repo') || ROOT;   // tests: another repository
    const branch = take('--base') || 'master';
    const folder = take('--proof');
    const git = gitAt(repo);
    if (folder !== null) {
      if (args.length) throw new NotComparable(`unknown argument ${args[0]}`);
      const { ok, lines } = proof(folder, branch, git);
      for (const line of lines) console.log(line);
      console.log(ok ? `EQUALITY_PROOF PASS: the last ${ROW} full runs of ${branch} in a row are equal on both machines apart from the named skips. The commander and the user decide what follows` : 'EQUALITY_PROOF FAIL: the merge check stays on the PC');
      return ok ? 0 : 1;
    }
    if (args.length !== 2 || args.some(a => a.startsWith('--'))) throw new NotComparable('usage: compare-results.js PC.json OTHER.json | --proof FOLDER [--base BRANCH]');
    const [a, b] = args.map(readReport);
    const result = compare(a, b, listAt(git, a.commit));
    for (const text of result.differences) console.log(`DIFFERENT ${text}`);
    for (const text of result.named) console.log(`NAMED SKIP ${text}`);
    if (a.platform === b.platform) console.log(`NOTE both reports come from ${a.platform}`);
    if (a.layout !== b.layout) console.log(`NOTE one run was in a ${a.layout}, the other in a ${b.layout}: some tests read other data there`);
    const what = `${a.commit.slice(0, 12)}, ${a.tier} tier${a.filter ? `, only ${a.filter}` : ''}: ${result.tests} tests, ${result.named.length} named skip(s), ${result.bothSkipped} skipped on both`;
    console.log(result.differences.length ? `RESULTS DIFFERENT: ${result.differences.length} difference(s); ${what}` : `RESULTS EQUAL ${what}`);
    return result.differences.length ? 1 : 0;
  } catch (error) {
    if (!(error instanceof NotComparable)) throw error;
    console.error(`NOT COMPARABLE ${error.message}`);
    return 2;
  }
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));
module.exports = { compare, proof, readReport, main, NotComparable, ROW };
