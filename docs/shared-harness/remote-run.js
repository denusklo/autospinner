/*
Status: COMPLETE
Purpose: Run the tests of ONE commit on the second machine (the Mac mini) and bring the result of every single test back (work order 135, issue #86).
         The result is an EARLY check (docs/shared-harness/SECOND-MACHINE.md, "What the result counts for"): it never replaces the merge check on the PC.
Usage: node docs/shared-harness/remote-run.js [COMMIT] [--full | --fast | --changed [REF]] [--only SUBSTRING] [--jobs N] [--name NAME] [--out PATH] [--wait MIN] [--limit MIN] [--config FILE]
  COMMIT    default HEAD. Only what is committed runs: uncommitted files of this folder are counted in a NOTE.
  tier      default --full. --changed uses the merge base of REF (default master of THIS repository) and COMMIT, so an old master there does not matter.
  --name    the name of the watched job (`remote-NAME`) and of the ref there. Default: ORDER of the branch wo/ORDER that is given as COMMIT or checked out, else `run`.
  --out     a new file or a folder for the report (default: the folder `results` beside the job files of watch-job.js; the name is made from the commit, tier, platform and time).
  --wait    minutes to wait while another run is active there (default 30): the second machine runs ONE tier at a time. --limit: minutes for the whole call (default 45).
It starts itself as a watched job (watch-job.js), so the watchdog tells the commander when it ended. --direct leaves that out.
Local settings (this machine only, never tracked): JSON in <git common dir>/info/remote-run.json, or --config FILE, or env REMOTE_RUN_CONFIG:
  {"host": "SSH_ALIAS", "repo": "path/of/the/clone", "path": ["/folder/with/node"]}
  host is an entry of the ssh configuration of the user; repo counts from the home folder there. An address, a host name or a user name belongs in this file only.
The clone there belongs to this tool: every run moves its HEAD (detached). It holds the local test data and the .venv, so its layout is that of the main folder on the PC, where the merge check
runs. (A worktree beside it is another layout: the saved answers of phone/datasets/review and some recordings are not found there, and tests skip or read something else.)
What happens:
  1. `git push` of the commit straight to the clone over ssh, to the private ref refs/remote-run/NAME: no branch, no GitHub, nothing that a later push there could take along.
  2. The agent (the text between <agent> and </agent> below) is sent with the call and runs there: it waits for its turn (a lock file in the git folder, and `ps` for a run-tests.js that
     somebody started by hand), refuses a clone that is not clean, checks the commit out, starts `run-tests.js ... --json`, passes the output on and sends the report with its length, its
     SHA-256 and the one-time number of this call.
  3. Here the report is checked: number, hash, commit, clean tree, tier, one result for each planned file, the same exit code from the program and in the report. Then the recordings: a test
     that looked in vain for a recording that THIS machine has did not test what it tests here (the copy there is old: remote-data.js). A folder that the tests listed and that holds fewer
     recordings there is a NOTE: the sweeps over that folder saw fewer cases.
A lost connection is INCOMPLETE, never a pass: a sign of life goes to the agent every 10 s. When its input ends or stays silent for 60 s, the agent ends its own run (SIGTERM to the runner
that it started: the runner ends its own children by process ID and removes their temp folders), so nothing keeps the second machine busy.
Exit codes: 0 every test that ran passed; 1 a test failed; 2 refused here (wrong use, no settings, unknown commit); 3 INCOMPLETE: no valid result (connection, limit, busy, a damaged or
  foreign report, slow files, old recordings). The last line says which: `REMOTE_RUN PASS|FAIL|INCOMPLETE`.
Tests: test-remote-run.js (a stand-in for ssh, no network).
*/
'use strict';

// <agent> This text runs on BOTH machines: here as a part of this file, there as the program that comes with the call. It uses nothing from outside except processTable (sent along).
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');
const { spawn, spawnSync } = require('child_process');
const MARK = '@@REMOTE-RUN';

const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

/** The lock of the clone. Returns a function that gives it back, or {busy: text}. A lock whose process has ended is taken away: renamed first, and given back when the renamed file is no
 *  longer the one that was read (another process was faster and holds the lock now). */
function takeLock(file, note) {
  for (let n = 0; n < 5; n++) {
    try {
      fs.writeFileSync(file, JSON.stringify({ pid: process.pid, ...note }), { flag: 'wx' });
      return () => { try { if (JSON.parse(fs.readFileSync(file, 'utf8')).pid === process.pid) fs.unlinkSync(file); } catch (_) { /* gone */ } };
    } catch (error) { if (error.code !== 'EEXIST') throw error; }
    let held = null;
    try { held = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (_) { /* being written, or gone */ }
    if (held && Number(held.pid) > 0) {
      let lives = true;
      try { process.kill(held.pid, 0); } catch (error) { lives = error.code === 'EPERM'; }   // signal 0 only asks
      if (lives) return { busy: `process ${held.pid} holds the lock (commit ${String(held.commit).slice(0, 12)}, since ${held.started})` };
      const old = `${file}.${process.pid}.old`;
      try {
        fs.renameSync(file, old);
        if (JSON.parse(fs.readFileSync(old, 'utf8')).pid !== held.pid) fs.linkSync(old, file);
      } catch (_) { /* another process was faster */ }
      try { fs.unlinkSync(old); } catch (_) { /* nothing was renamed */ }
    } else spawnSync(process.execPath, ['-e', 'setTimeout(() => {}, 200)']);
  }
  return { busy: 'the lock file cannot be read' };
}

/** A run-tests.js that somebody started without this tool: it knows no lock. '' when there is none. */
function runByHand(table) {
  const other = table.find(p => /(^|[\\/\s])node(\.exe)?\s(.*[\\/\s])?run-tests\.js(\s|$)/.test(p.command));
  return other ? `run-tests.js runs already (process ${other.pid}, since ${other.start})` : '';
}

async function agent(a, table) {
  const say = (kind, data) => new Promise(resolve => process.stdout.write(`${MARK} ${a.nonce} ${kind} ${JSON.stringify(data)}\n`, resolve));
  const refuse = async why => { await say('refused', { why }); return 1; };
  const git = args => spawnSync('git', args, { encoding: 'utf8', maxBuffer: 1 << 26 });
  let heard = Date.now();
  let lost = '';
  let stop = () => {};
  const lose = why => { if (!lost) { lost = why; stop(); } };
  process.stdin.on('data', () => { heard = Date.now(); });
  for (const event of ['end', 'error', 'close']) process.stdin.on(event, () => lose('the connection ended'));
  process.stdout.on('error', () => lose('the output cannot be sent'));
  const watch = setInterval(() => { if (Date.now() - heard > a.silenceSec * 1000) lose(`no sign of life for ${a.silenceSec} s`); }, 1000);
  const release = [];
  try {
    const folder = git(['rev-parse', '--absolute-git-dir']);
    if (folder.status !== 0) return await refuse('"repo" of the settings is no git repository there');
    for (let told = 0, until = Date.now() + a.waitMin * 60000; ;) {   // one tier at a time
      const lock = takeLock(path.join(folder.stdout.trim(), 'remote-run.lock'), { commit: a.commit, started: new Date().toISOString() });
      const hand = typeof lock === 'function' && !process.env.REMOTE_RUN_TEST_NO_PS ? runByHand(table()) : '';   // the variable: test-remote-run.js, which can itself run inside a tier
      if (typeof lock === 'function') { if (hand) lock(); else { release.push(lock); break; } }
      if (lost) return 1;
      if (Date.now() >= until) return await refuse(`busy: ${hand || lock.busy}`);
      if (Date.now() - told > 60000) { told = Date.now(); await say('waiting', { why: hand || lock.busy }); }
      await pause(Math.min(5000, Math.max(200, until - Date.now())));
    }
    const dirt = () => { const done = git(['status', '--porcelain', '--untracked-files=all']); return done.status === 0 ? done.stdout.trim().split('\n').slice(0, 5).join('; ') : 'git gave no answer'; };
    if (dirt()) return await refuse(`the clone is not clean (a run left files, or somebody worked in it): ${dirt()}`);
    const out = git(['checkout', '--quiet', '--detach', a.commit]);
    if (out.status !== 0 || git(['rev-parse', 'HEAD']).stdout.trim() !== a.commit || dirt()) return await refuse(`the commit cannot be checked out: ${out.stderr.trim().split('\n').pop() || dirt()}`);
    if (lost) return 1;
    const file = path.join(folder.stdout.trim(), `remote-run-${a.nonce}.json`);
    release.push(() => { try { fs.unlinkSync(file); } catch (_) { /* never written */ } });
    await say('start', { platform: process.platform, node: process.version });
    const child = spawn(process.execPath, ['docs/shared-harness/run-tests.js', ...a.args, '--json', file], { stdio: ['ignore', 'pipe', 'pipe'] });
    for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => process.stdout.write(chunk));
    let done;
    const ended = new Promise(resolve => { done = resolve; });
    child.on('error', () => done(null));
    child.on('close', code => done(code));
    child.on('exit', code => { if (lost) done(code); });   // nobody listens any more: do not wait for the output (a process that holds the pipe would keep the lock)
    stop = () => {   // our own child, through its handle. SIGTERM: run-tests.js ends its children by process ID and removes their temp folders
      if (child.exitCode !== null || child.signalCode !== null) { done(child.exitCode); return; }
      child.kill('SIGTERM');
      setTimeout(() => child.kill('SIGKILL'), 30000).unref();
    };
    if (lost) stop();
    const exit = await ended;
    if (lost) return 1;   // nobody listens any more
    let raw;
    try { raw = fs.readFileSync(file); } catch (_) { return await refuse(`run-tests.js ended with exit ${exit} and wrote no report`); }
    await say('result', { exit, bytes: raw.length, sha256: crypto.createHash('sha256').update(raw).digest('hex'), gz: zlib.gzipSync(raw).toString('base64') });
    return 0;
  } finally {
    clearInterval(watch);
    for (const give of release.reverse()) give();
  }
}
// </agent>

const perTest = require('./per-test.js');
const { processTable } = require('./platform.js');

const ROOT = path.resolve(__dirname, '..', '..');
const SSH_OPTIONS = ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=4'];
const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$/;
const FOLDER = /^(?!-)[A-Za-z0-9_./~+-]+$/;   // no space, no quote: the text goes into a command line there
const HOST = /^[A-Za-z0-9_][A-Za-z0-9_.@-]*$/;
const SHA = /^[0-9a-f]{40}$/;

class Refused extends Error {}
const git = (args, options = {}) => spawnSync('git', ['-C', ROOT, ...args], { encoding: 'utf8', ...options });

// ---- settings --------------------------------------------------------------------------------------------------------------------
function settingsFile(given, env = process.env) {
  if (given || env.REMOTE_RUN_CONFIG) return path.resolve(given || env.REMOTE_RUN_CONFIG);
  const common = git(['rev-parse', '--path-format=absolute', '--git-common-dir']);
  if (common.status !== 0) throw new Refused('git does not know this folder');
  return path.join(common.stdout.trim(), 'info', 'remote-run.json');
}

function readSettings(file) {
  let data;
  try { data = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (error) { throw new Refused(`no settings of the second machine in ${file} (${error.code || error.message}); see docs/shared-harness/SECOND-MACHINE.md`); }
  const text = (key, rule, words) => { if (!data || typeof data[key] !== 'string' || !rule.test(data[key]) || data[key].split('/').includes('..')) throw new Refused(`${file}: "${key}" ${words}`); };
  text('host', HOST, 'must be an entry of the ssh configuration');
  text('repo', FOLDER, 'must be the folder of the clone there (letters, digits and _ . / ~ + - only)');
  const list = data.path === undefined ? [] : data.path;
  if (!Array.isArray(list) || list.some(p => typeof p !== 'string' || !FOLDER.test(p))) throw new Refused(`${file}: "path" must be a list of folders`);
  const ssh = data.ssh === undefined ? ['ssh'] : data.ssh;   // the ssh program with options of its own (the tests put a stand-in here)
  if (!Array.isArray(ssh) || !ssh.length || ssh.some(p => typeof p !== 'string' || /["\r\n]/.test(p))) throw new Refused(`${file}: "ssh" must be a program and its options`);
  return { host: data.host, repo: data.repo.replace(/\/+$/, ''), path: list, ssh };
}

const sshCall = (settings, command) => [settings.ssh[0], [...settings.ssh.slice(1), ...SSH_OPTIONS, settings.host, command]];

/** The command line that runs a program text with the node of the second machine, in the clone. The text travels compressed: a command line on Windows has at most 32,767 characters. */
function nodeThere(settings, text) {
  const code = zlib.gzipSync(text).toString('base64');
  return `cd ${settings.repo} && ${settings.path.length ? `PATH=${settings.path.join(':')}:$PATH && export PATH && ` : ''}exec node -e 'eval(require("zlib").gunzipSync(Buffer.from("${code}", "base64")).toString())'`;
}

function agentText(asked) {
  const source = fs.readFileSync(__filename, 'utf8');
  return `${source.slice(source.indexOf('// <agent>'), source.indexOf('// </agent>'))}\n${processTable.toString()}\nagent(${JSON.stringify(asked)}, processTable).then(code => process.exit(code), error => { console.error(error); process.exit(1); });`;
}

// ---- the answer ------------------------------------------------------------------------------------------------------------------
/** The line of the agent for this call, or null. A line of another call (another number) and normal output are not ours. */
function agentLine(line, nonce) {
  const head = `${MARK} ${nonce} `;
  if (!line.startsWith(head)) return null;
  const m = /^(\w+) (.*)$/.exec(line.slice(head.length));
  try { return m ? { kind: m[1], data: JSON.parse(m[2]) } : null; } catch (_) { return null; }
}

/** The report of the `result` line when it is whole and belongs to this call; else throws with the reason. */
function openReport(result, asked) {
  let raw;
  try { raw = zlib.gunzipSync(Buffer.from(String(result.gz), 'base64')); } catch (error) { throw new Error(`the report is damaged (${error.message})`); }
  if (raw.length !== result.bytes || crypto.createHash('sha256').update(raw).digest('hex') !== result.sha256) throw new Error('the report is damaged (length or SHA-256)');
  const report = JSON.parse(raw.toString('utf8'));
  const no = text => { throw new Error(`the report is not the one of this call: ${text}`); };
  if (report.schema !== perTest.SCHEMA || report.complete !== true) no('schema or end mark');
  if (report.commit !== asked.commit) no(`commit ${report.commit}`);
  if (report.clean !== true) no('the clone was not clean, or it changed during the run');
  if (report.tier !== asked.tier || report.filter !== (asked.only || null)) no(`tier ${report.tier}, filter ${report.filter}`);
  if (report.exit !== result.exit) no(`exit ${report.exit} in the report, ${result.exit} of the program`);
  const names = report.files.map(f => f.file);
  const lacking = report.planned.filter(name => names.filter(n => n === name).length !== 1);
  if (lacking.length) no(`${lacking.length} planned file(s) without exactly one result, first ${lacking[0]}`);
  if (report.files.some(f => f.exit !== 0) !== (report.exit === 1)) no(`exit ${report.exit}, but ${report.files.filter(f => f.exit !== 0).length} file(s) failed`);
  return report;
}

/** Recordings that a test there looked for in vain and that this machine has: [{file, name, recording}]. `folder`: phone/ of the main folder here. */
function staleRecordings(report, folder, exists = fs.existsSync) {
  const known = new Map();
  const here = recording => { if (!known.has(recording)) known.set(recording, exists(path.join(folder, recording))); return known.get(recording); };
  const looks = f => [...f.tests.map(([name, , , missing]) => ({ name, missing })), { name: '', missing: f.missing }];
  return report.files.flatMap(f => looks(f).flatMap(({ name, missing }) => (missing || []).filter(here).map(recording => ({ file: f.file, name, recording }))));
}

/** Folders that the tests there listed and that hold more recordings here: [[folder, there, here]]. `count(folder)`: the recordings directly in the folder of this machine. */
function thinFolders(report, count) {
  const there = new Map();
  for (const f of report.files) for (const [folder, n] of Object.entries(f.folders || {})) there.set(folder, n);
  return [...there].map(([folder, n]) => [folder, n, count(folder)]).filter(([, n, here]) => here > n);
}
const RECORDINGS = /\.(png|jpe?g|webp|raw|mp4|mkv|h264|npz|npy|plan|taptest|board)$/i;   // the same list as in py_report.py

/** The verdict: {code, line}. `problem`: why there is no valid report. */
function judge(report, stale, problem) {
  if (!report) return { code: 3, line: `REMOTE_RUN INCOMPLETE: ${problem}. Not a pass and not a failure: run again` };
  const tests = report.files.flatMap(f => f.tests);
  const left = tests.filter(row => perTest.DID_NOT_RUN.has(row[1])).length;
  const what = `${report.tier} tier${report.filter ? ` (only ${report.filter})` : ''} of ${report.commit.slice(0, 12)} on ${report.platform}: ${report.planned.length} files, ${tests.length} tests, ${left} did not run, ${(report.wallMs / 1000).toFixed(0)} s`;
  if (report.exit === 1) return { code: 1, line: `REMOTE_RUN FAIL ${what}; ${report.verdict}` };
  if (report.exit !== 0) return { code: 3, line: `REMOTE_RUN INCOMPLETE: ${what}; exit ${report.exit}, ${report.verdict}` };
  if (!report.planned.length) return { code: 3, line: `REMOTE_RUN INCOMPLETE: ${what}: nothing ran` };
  if (stale.length) return { code: 3, line: `REMOTE_RUN INCOMPLETE: ${what}; ${new Set(stale.map(s => s.recording)).size} recording(s) of this machine were not found there: send them (remote-data.js), then run again` };
  return { code: 0, line: `REMOTE_RUN PASS ${what}. An early check, NOT the merge check` };
}

// ---- the call --------------------------------------------------------------------------------------------------------------------
/** One call over ssh. Resolves with {report or null, problem}. The sign of life goes out every beatSec; after limitMin the input is closed, so that the agent ends its run. */
function callAgent(settings, asked, options) {
  return new Promise(resolve => {
    const [program, args] = sshCall(settings, nodeThere(settings, agentText(asked)));
    const child = spawn(program, args, { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
    const began = Date.now();
    const seconds = () => Math.round((Date.now() - began) / 1000);
    let result = null;
    let refused = '';
    let late = false;
    let rest = '';
    const take = line => {
      const mine = agentLine(line, asked.nonce);
      if (!mine) { console.log(line); return; }
      if (mine.kind === 'result') result = mine.data;
      else if (mine.kind === 'refused') refused = String(mine.data.why);
      else if (mine.kind === 'waiting') console.log(`REMOTE_RUN waits: ${mine.data.why}`);
      else if (mine.kind === 'start') console.log(`REMOTE_RUN started there after ${seconds()} s (${mine.data.platform}, node ${mine.data.node}); connection: process ${child.pid} here`);
    };
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', chunk => { rest += chunk; const lines = rest.split(/\r?\n/); rest = lines.pop(); lines.forEach(take); });
    child.stderr.on('data', chunk => process.stderr.write(chunk));
    child.stdin.on('error', () => { /* the end of ssh tells */ });
    const beat = setInterval(() => { try { child.stdin.write('.\n'); } catch (_) { /* the end of ssh tells */ } }, options.beatSec * 1000);
    const minute = setInterval(() => console.log(`REMOTE_RUN no result yet after ${seconds()} s`), 60000);
    const limit = setTimeout(() => {
      late = true;
      clearInterval(beat);
      child.stdin.end();
      setTimeout(() => child.kill(), 40000).unref();   // our own ssh, through its handle
    }, options.limitMin * 60000);
    let done = false;
    const finish = code => {
      if (done) return;
      done = true;
      clearInterval(beat); clearInterval(minute); clearTimeout(limit);
      if (rest) take(rest);
      const none = problem => resolve({ report: null, problem });
      if (late) return none(`no result within ${options.limitMin} minutes (--limit); the run there was told to stop`);
      if (refused) return none(`the second machine refused: ${refused}`);
      if (!result) return none(`the connection ended before the result came (ssh: ${code})`);
      try { return resolve({ report: openReport(result, asked), problem: '' }); } catch (error) { return none(error.message); }
    };
    child.on('error', error => finish(error.message));
    child.on('close', (code, signal) => finish(signal || `exit ${code}`));
  });
}

function parse(argv) {
  const o = { commit: '', tier: 'full', ref: 'master', only: '', jobs: '', name: '', out: '', config: '', waitMin: 30, limitMin: 45, beatSec: 10, silenceSec: 60, direct: false };
  const args = [...argv];
  const value = flag => { const v = args.shift(); if (v === undefined || v.startsWith('--')) throw new Refused(`${flag} needs a value`); return v; };
  const number = flag => { const v = value(flag); if (!/^\d+(\.\d+)?$/.test(v)) throw new Refused(`${flag} needs a number`); return Number(v); };
  while (args.length) {
    const arg = args.shift();
    if (arg === '--full') o.tier = 'full';
    else if (arg === '--fast') o.tier = 'fast';
    else if (arg === '--changed') { o.tier = 'changed'; if (args.length && !args[0].startsWith('--')) o.ref = args.shift(); }
    else if (arg === '--only') o.only = value(arg);
    else if (arg === '--jobs') o.jobs = String(number(arg));
    else if (arg === '--name') o.name = value(arg);
    else if (arg === '--out') o.out = value(arg);
    else if (arg === '--config') o.config = value(arg);
    else if (arg === '--wait') o.waitMin = number(arg);
    else if (arg === '--limit') o.limitMin = number(arg);
    else if (arg === '--beat') o.beatSec = number(arg);         // tests only
    else if (arg === '--silence') o.silenceSec = number(arg);   // tests only
    else if (arg === '--direct') o.direct = true;
    else if (arg.startsWith('-') || o.commit) throw new Refused(`unknown argument ${arg}`);
    else o.commit = arg;
  }
  return o;
}

/** The name of the job and of the ref: --name, else ORDER of the branch wo/ORDER (given as COMMIT or checked out here), else `run`. */
function nameOf(o) {
  const branch = o.commit.replace(/^refs\/heads\//, '') || git(['branch', '--show-current']).stdout.trim();
  const name = o.name || (/^wo\/(.+)$/.exec(branch) || [])[1] || 'run';
  if (!NAME.test(name) || name.includes('..') || name.endsWith('.lock') || name.endsWith('.')) throw new Refused(`bad name ${JSON.stringify(name)}: letters, digits, dot, dash, underscore`);
  return name;
}

function resultsFolder(env = process.env) {
  const folder = path.join(path.dirname(require('./watch-job.js').jobsDir(env)), 'results');
  fs.mkdirSync(folder, { recursive: true });
  return folder;
}

async function main(argv) {
  const o = parse(argv);
  const settings = readSettings(settingsFile(o.config));
  const found = git(['rev-parse', '--verify', '--quiet', `${o.commit || 'HEAD'}^{commit}`]);
  const commit = found.stdout.trim();
  if (found.status !== 0 || !SHA.test(commit)) throw new Refused(`${o.commit || 'HEAD'} is not a commit of this repository`);
  const name = nameOf(o);
  const target = o.out || resultsFolder();
  const problem = perTest.targetProblem(target);
  if (problem) throw new Refused(`--out: ${problem}`);
  let tier = [`--${o.tier}`];
  if (o.tier === 'changed') {
    const base = git(['merge-base', o.ref, commit]);
    if (base.status !== 0 || !SHA.test(base.stdout.trim())) throw new Refused(`no merge base of ${o.ref} and ${commit}`);
    tier = ['--changed', base.stdout.trim()];
  }
  if (!o.direct) {   // the watched job: the same call again, inside watch-job.js
    return spawnSync(process.execPath, [path.join(__dirname, 'watch-job.js'), `remote-${name}`, '--', process.execPath, __filename, ...argv, '--direct'], { stdio: 'inherit' }).status ?? 3;
  }
  const dirty = perTest.gitState(ROOT).dirty.length;
  console.log(`REMOTE_RUN ${o.tier} tier of ${commit} (${name})${dirty ? `; NOTE: ${dirty} uncommitted file(s) of this folder are not part of it` : ''}`);
  const quoted = [...settings.ssh, ...SSH_OPTIONS].map(word => `"${word.replace(/\\/g, '/')}"`).join(' ');
  const sent = git(['push', '--quiet', `${settings.host}:${settings.repo}`, `+${commit}:refs/remote-run/${name}`], { env: { ...process.env, GIT_SSH_COMMAND: quoted, GIT_SSH_VARIANT: 'ssh', GIT_TERMINAL_PROMPT: '0' } });
  let answer = { report: null, problem: `the commit could not be sent (git push, exit ${sent.status}): ${String(sent.stderr).trim().split(/\r?\n/).pop()}` };
  if (sent.status === 0) {
    const args = [...tier, ...(o.only ? ['--only', o.only] : []), ...(o.jobs ? ['--jobs', o.jobs] : [])];
    answer = await callAgent(settings, { nonce: crypto.randomBytes(8).toString('hex'), commit, tier: o.tier, only: o.only, args, waitMin: o.waitMin, silenceSec: o.silenceSec }, o);
  }
  let stale = [];
  if (answer.report) {
    const common = git(['rev-parse', '--path-format=absolute', '--git-common-dir']).stdout.trim();
    const phone = path.join(path.dirname(common), 'phone');
    stale = staleRecordings(answer.report, phone);
    if (answer.report.layout !== 'main folder') console.log('NOTE "repo" of the settings is a worktree there: some tests skip or read other data than in a clone that holds the local data');
    const thin = thinFolders(answer.report, folder => { try { return fs.readdirSync(path.join(phone, folder)).filter(name => RECORDINGS.test(name)).length; } catch (_) { return 0; } });
    if (thin.length) console.log(`NOTE the copy there is old: ${thin.length} folder(s) that the tests listed hold fewer recordings than here, first phone/${thin[0][0]} (${thin[0][1]} there, ${thin[0][2]} here); see remote-data.js check`);
    for (const recording of [...new Set(stale.map(s => s.recording))].slice(0, 20)) {
      const users = stale.filter(s => s.recording === recording);
      console.log(`NOT FOUND THERE phone/${recording}: ${users.length} look(s), first ${users[0].file}${users[0].name ? ` :: ${users[0].name}` : ' (outside of a test)'}`);
    }
    try { console.log(`REPORT: ${perTest.writeReport(target, answer.report)}`); } catch (error) { answer = { report: null, problem: `the report cannot be saved here (${error.message})` }; }
  }
  const verdict = judge(answer.report, stale, answer.problem);
  console.log(verdict.line);
  return verdict.code;
}

if (require.main === module) {
  const argv = process.argv.slice(2);
  const help = argv.includes('--help') || argv.includes('-h');
  if (help) console.log(fs.readFileSync(__filename, 'utf8').split('*/')[0].slice(3).trim());
  else {
    main(argv).then(code => process.exit(code), error => {
      if (!(error instanceof Refused)) { console.error(error); process.exit(3); }
      console.error(`REMOTE_RUN REFUSED ${error.message}`);
      process.exit(2);
    });
  }
}
module.exports = { agentLine, openReport, staleRecordings, thinFolders, judge, settingsFile, readSettings, sshCall, nodeThere, takeLock, runByHand, parse, nameOf, Refused, MARK };
