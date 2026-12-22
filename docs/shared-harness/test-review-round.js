/*
Status: COMPLETE
Purpose: Tests of review-round.js (work order 109, issue #60): one test group per fault of the old fixloop.sh (a to f). The herdr calls are replaced by a FAKE pane
         (no real pane, no sleep, no clock: the fake advances its own time). Git is used on a temporary repository.
Usage: node docs/shared-harness/test-review-round.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const rr = require('./review-round.js');

const tests = [];
const test = (name, fn) => tests.push([name, fn]);
const PANE = 'w9:pR';
const MODEL = 'claude-opus-5-5';

// ---- fixtures ------------------------------------------------------------------------------------------------------------------------------
function tempDir(prefix) { return fs.mkdtempSync(path.join(os.tmpdir(), prefix)); }
const git = (dir, ...args) => {
  const r = spawnSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, `git ${args.join(' ')}: ${r.stderr}`);
  return r.stdout.trim();
};

// A temporary folder with a repository (one commit), a brief and a place for the findings.
// Work order 113 (review 109 round 2, L5): the repository is made ONCE (git init and a commit cost most of the 31 s of this file); every test gets a copy of it.
let TEMPLATE = null;
const TEMPLATE_HOLDER = tempDir('rr-template-');
process.on('exit', () => { try { fs.rmSync(TEMPLATE_HOLDER, { recursive: true, force: true }); } catch (_) { /* the temp root of run-tests.js is removed by the runner */ } });
function template() {
  if (TEMPLATE) return TEMPLATE;
  const wt = path.join(TEMPLATE_HOLDER, 'wt');
  fs.mkdirSync(wt);
  git(wt, 'init', '-q', '-b', 'master');
  fs.writeFileSync(path.join(wt, 'a.txt'), 'one\n');
  git(wt, 'add', '-A');
  git(wt, 'commit', '-q', '-m', 'base');
  TEMPLATE = wt;
  return wt;
}

function setup() {
  const dir = tempDir('rr-test-');
  const wt = path.join(dir, 'wt');
  fs.cpSync(template(), wt, { recursive: true });
  const brief = path.join(dir, 'BRIEF.md');
  fs.writeFileSync(brief, 'brief\n');
  const findings = path.join(dir, 'FINDINGS.md');
  return { dir, wt, brief, findings, head: git(wt, 'rev-parse', 'HEAD'), cleanup: () => fs.rmSync(dir, { recursive: true, force: true }) };
}

// pi draws the footer like this (footer.js, render(width)): STATS, padding, then `(provider) model • level`; without the provider when that is too wide; the right side is then CUT
// with no mark; a stats part that is too wide is cut with `...`. This is the rule that the reviewer of order 109 described; the tests build their footers with it.
function renderFooter(width, statsLeft, provider, model, level) {
  let left = statsLeft;
  if (left.length > width) left = `${left.slice(0, Math.max(0, width - 3))}...`;
  const bare = level ? `${model} • ${level === 'off' ? 'thinking off' : level}` : model;
  let right = bare;
  if (left.length + 2 + `(${provider}) ${bare}`.length <= width) right = `(${provider}) ${bare}`;
  if (left.length + 2 + right.length <= width) return left + ' '.repeat(width - left.length - right.length) + right;
  const available = width - left.length - 2;
  if (available <= 0) return left;
  const cut = right.slice(0, available);
  return left + ' '.repeat(Math.max(0, width - left.length - cut.length)) + cut;
}
const FRESH = percent => `${percent}%/1.0M (auto)`;
const USED = '↑22 ↓14k R365k W70k CH99.6% $2.164 7.3%/1.0M (auto)';

// The fake pane. It plays one reviewer: `agent get` says idle, then working for `workingPolls` polls after the brief, then idle again (the findings file is written when
// the work ends). `footerModel` is what the pane footer shows after `pane run`; `startsPi` false = the command never starts a pi session. `width` is the width of the pane.
// `pane get` answers like herdr: pane_id, workspace_id, cwd, and agent/agent_status when an agent runs there.
function fakeHerdr(env, options = {}) {
  const o = { workingPolls: 3, footerModel: MODEL, footerThinking: 'high', startsPi: true, findingsText: null, alwaysWorking: false, initialStatus: 'idle', initialAgent: null, blockedAfter: null, percent: '0.0',
    width: 200, workspace: 'w9', cwd: env.wt, callerWorkspace: 'w9', callerPane: 'w9:pC', paneGetFailures: 0, paneGetAlwaysFail: false, otherAgentName: null, unknownAfterBrief: false,
    recordOld: true, noSessionPath: false, foreground: 'shell', ...options };   // work order 113: recordOld = this script started the old session; foreground = what runs in an empty pane
  const fake = { calls: [], prompts: [], clock: 0, session: o.initialAgent ? 'old' : 'none', status: o.initialStatus, polls: 0, briefAt: null, sleeps: 0, paneGets: 0, runs: 0 };
  if (o.initialAgent && o.recordOld) fs.writeFileSync(path.join(path.dirname(env.findings), '.review-round-panes.json'), JSON.stringify({ [PANE.toLowerCase()]: { session: 'S-old', order: '99', round: 1, started: 'earlier' } }));
  const sessionPath = () => (o.noSessionPath ? undefined : { agent: 'pi', kind: 'path', value: fake.session === 'old' ? 'S-old' : `S-new-${fake.runs}` });
  const statusNow = () => {
    let status = fake.status;
    if (fake.briefAt !== null) {
      fake.polls++;
      if (o.unknownAfterBrief) status = 'unknown';
      else if (o.alwaysWorking) status = 'working';
      else if (o.blockedAfter !== null && fake.polls > o.blockedAfter) status = 'blocked';
      else if (fake.polls <= o.workingPolls) status = 'working';
      else {
        status = 'idle';
        if (o.findingsText !== null && !fs.existsSync(env.findings)) fs.writeFileSync(env.findings, o.findingsText);
      }
    }
    return status;
  };
  fake.deps = {
    env: { HERDR_WORKSPACE_ID: o.callerWorkspace, HERDR_PANE_ID: o.callerPane },
    now: () => fake.clock,
    sleep: ms => { fake.clock += ms; fake.sleeps++; },
    log: line => { fake.out.push(line); },
    warn: line => { fake.err.push(line); },
    herdr: args => {
      fake.calls.push(args);
      const [group, verb] = args;
      if (group === 'pane' && verb === 'get') {
        fake.paneGets++;
        if (o.paneGetAlwaysFail || fake.paneGets <= o.paneGetFailures) return { status: 1, stdout: '', stderr: 'timeout' };
        const pane = { pane_id: PANE, workspace_id: o.workspace, cwd: o.cwd, agent_status: 'unknown' };
        if (fake.session !== 'none') { pane.agent = o.otherAgentName && fake.session === 'old' ? o.otherAgentName : 'pi'; pane.agent_status = fake.briefAt === null ? fake.status : statusNow(); pane.agent_session = sessionPath(); }
        return { status: 0, stdout: JSON.stringify({ id: 'x', result: { pane } }), stderr: '' };
      }
      if (group === 'pane' && verb === 'process-info') {
        if (o.foreground === 'fail') return { status: 1, stdout: '', stderr: 'no process info' };
        const shell = { pid: 100, name: 'pwsh.exe', argv0: 'pwsh.exe' };
        const list = o.foreground === 'program' ? [{ pid: 200, name: 'vim.exe', argv0: 'vim.exe' }] : [shell];
        return { status: 0, stdout: JSON.stringify({ id: 'x', result: { process_info: { shell_pid: 100, foreground_process_group_id: list[0].pid, foreground_processes: list, pane_id: PANE } } }), stderr: '' };
      }
      if (group === 'agent' && verb === 'get') {
        if (fake.session === 'none') return { status: 1, stdout: JSON.stringify({ error: { code: 'agent_not_found' } }), stderr: '' };
        const status = statusNow();
        return { status: 0, stdout: JSON.stringify({ id: 'x', result: { agent: { agent: 'pi', agent_status: status, pane_id: PANE } } }), stderr: '' };
      }
      if (group === 'agent' && verb === 'prompt') {
        if (args[3] === '/quit') { fake.session = 'none'; return { status: 0, stdout: '', stderr: '' }; }
        fake.prompts.push(args[3]);
        fake.briefAt = fake.clock;
        return { status: 0, stdout: '', stderr: '' };
      }
      if (group === 'pane' && verb === 'run') {
        fake.started = args[3];
        if (o.startsPi) { fake.session = 'pi'; fake.runs++; }
        return { status: 0, stdout: '', stderr: '' };
      }
      if (group === 'agent' && verb === 'read') {
        const base = 'some output\n';
        if (fake.session !== 'pi' && fake.session !== 'old') return { status: 0, stdout: `${base}$ \n`, stderr: '' };
        const stats = fake.briefAt === null ? FRESH(o.percent) : USED;
        return { status: 0, stdout: `${base}C:\\somewhere (wo/x)\n${renderFooter(o.width, stats, 'anthropic', o.footerModel, o.footerThinking)}\n`, stderr: '' };
      }
      return { status: 2, stdout: '', stderr: `fake herdr: unknown call ${args.join(' ')}` };
    },
  };
  fake.out = [];
  fake.err = [];
  fake.text = () => [...fake.out, ...fake.err].join('\n');
  return fake;
}

function args(env, round, extra = {}) {
  const list = ['99', PANE, String(round)];
  const opts = { model: MODEL, brief: env.brief, findings: env.findings, worktree: env.wt, 'expect-commit': env.head, ...extra };
  for (const [key, value] of Object.entries(opts)) { if (value === null) continue; list.push(`--${key}`); if (value !== true) list.push(String(value)); }
  return list;
}

const ACCEPT = '| Severity | Place | Finding | Proof |\n|---|---|---|---|\n| Low | x | y | z |\n\nModel: claude-opus-5-5\n\nVERDICT: ACCEPT C0/H0/M0/L1\n';

// ---- (a) the LAST verdict line, never the first; a file without one is refused ------------------------------------------------------------
test('(a) parseVerdict reads the LAST verdict line; quotes, code spans and blockquotes of an old verdict do not count', () => {
  const text = 'Round 1 said:\nVERDICT: REJECT C0/H1/M0/L0\n\n> VERDICT: REJECT C9/H9/M9/L9\nand `VERDICT: REJECT C8/H8/M8/L8` in a code span\n\nAll fixed.\nVERDICT: ACCEPT C0/H0/M0/L2\n';
  const v = rr.parseVerdict(text);
  assert.ok(v.ok);
  assert.strictEqual(v.verdict, 'ACCEPT', 'the first match would have printed REJECT');
  assert.deepStrictEqual(v.counts, { critical: 0, high: 0, medium: 0, low: 2 });
  assert.strictEqual(v.matches, 2);
  assert.strictEqual(v.lineNo, 8);
  assert.strictEqual(v.line, 'VERDICT: ACCEPT C0/H0/M0/L2');
  assert.strictEqual(rr.parseVerdict('VERDICT: ACCEPT 0/0/1/0').counts.medium, 1);
  assert.strictEqual(rr.parseVerdict('**VERDICT: REJECT C0/H1/M0/L0**').verdict, 'REJECT');
  assert.strictEqual(rr.parseVerdict('VERDICT: ACCEPT').counts, null);
  assert.strictEqual(rr.parseVerdict('x\nVERDICT: REJECT C0/H0/M0/L0\nnote after\n').after, 1);
});

test('(a) parseVerdict refuses a file without a verdict line (only quotes, or the word in the middle of a sentence)', () => {
  for (const text of ['', 'no verdict here', '> VERDICT: ACCEPT C0/H0/M0/L0', 'the VERDICT: ACCEPT was given in round 1', 'VERDICT ACCEPT', 'VERDICT: MAYBE', ' `VERDICT: REJECT C1/H0/M0/L0`']) {
    const v = rr.parseVerdict(text);
    assert.strictEqual(v.ok, false, JSON.stringify(text));
    assert.match(v.reason, /no line that starts with `VERDICT: ACCEPT` or `VERDICT: REJECT`/);
  }
});

test('(a) end to end: a round 2 file that quotes the old REJECT and ends with ACCEPT prints ACCEPT as the last line, exit 0', async () => {
  const env = setup();
  try {
    fs.writeFileSync(env.findings, 'round 1\nVERDICT: REJECT C0/H1/M0/L0\n');
    const text = `Round 1 gave:\nVERDICT: REJECT C0/H1/M0/L0\nNow all fixed.\n\n${ACCEPT}`;
    const fake = fakeHerdr(env, { findingsText: text });
    const code = rr.run(args(env, 2), fake.deps);
    assert.strictEqual(code, 0, fake.text());
    assert.strictEqual(fake.out[fake.out.length - 1], 'VERDICT: ACCEPT C0/H0/M0/L1');
    assert.match(fake.text(), /NOTE: the file holds 2 verdict lines; the LAST one \(line 11\) is used/);
  } finally { env.cleanup(); }
});

test('(a) end to end: findings without a verdict line = exit 4 and no verdict printed; no findings file = exit 4; ACCEPT with a High is flagged', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { findingsText: '| table |\n> VERDICT: ACCEPT C0/H0/M0/L0\n' });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 4);
    assert.match(fake.text(), /REVIEW NO VERDICT: the findings file has no line that starts with/);
    assert.ok(!fake.out.some(line => /^VERDICT:/.test(line)));
    fs.rmSync(env.findings);
    fake = fakeHerdr(env, { findingsText: null });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 4);
    assert.match(fake.text(), /REVIEW NO FINDINGS: the reviewer in w9:pR stopped .* does not exist\. No verdict/);
    fake = fakeHerdr(env, { findingsText: 'VERDICT: ACCEPT C0/H1/M0/L0\n' });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0);
    assert.match(fake.text(), /WARNING: ACCEPT with a Critical or High finding/);
  } finally { env.cleanup(); }
});

// ---- (b) round 1 names no earlier file; round N names the kept copy ------------------------------------------------------------------------
test('(b) round 1: the prompt says nothing about an earlier file; round 1 refuses an old findings file', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.strictEqual(fake.prompts.length, 1);
    assert.doesNotMatch(fake.prompts[0], /-r\d|previous|earlier|round 0|FINDINGS-r/i);
    assert.match(fake.prompts[0], /review round 1 of work order 99/);
    assert.ok(fake.prompts[0].includes(env.brief) && fake.prompts[0].includes(env.findings));
    assert.match(fake.prompts[0], new RegExp(`commit ${env.head.slice(0, 12)}`));
    // an old file in round 1: refused, nothing moved, no herdr call
    fs.writeFileSync(env.findings, 'old\nVERDICT: REJECT C0/H1/M0/L0\n');
    const again = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), again.deps), 2);
    assert.match(again.text(), /round 1: a findings file already exists/);
    assert.strictEqual(again.calls.length, 0);
    assert.match(fs.readFileSync(env.findings, 'utf8'), /^old/);
  } finally { env.cleanup(); }
});

test('(b) round 2: the findings of round 1 are kept as NAME-r1.md and named in the prompt; the path is free for the reviewer', () => {
  const env = setup();
  try {
    fs.writeFileSync(env.findings, 'round 1 findings\nVERDICT: REJECT C0/H1/M0/L0\n');
    const kept = path.join(env.dir, 'FINDINGS-r1.md');
    assert.strictEqual(rr.keptPath(env.findings, 1), kept);
    const fake = fakeHerdr(env, { findingsText: ACCEPT });
    // the findings file must not exist when the brief goes out
    const real = fake.deps.herdr;
    let existedAtBrief = null;
    fake.deps.herdr = a => { if (a[0] === 'agent' && a[1] === 'prompt' && a[3] !== '/quit') existedAtBrief = fs.existsSync(env.findings); return real(a); };
    assert.strictEqual(rr.run(args(env, 2), fake.deps), 0, fake.text());
    assert.strictEqual(existedAtBrief, false);
    assert.match(fs.readFileSync(kept, 'utf8'), /^round 1 findings/);
    assert.ok(fake.prompts[0].includes(kept), 'the prompt names the kept copy of round 1');
    assert.match(fake.prompts[0], /review round 2 of work order 99/);
    assert.match(fake.prompts[0], /verify that each finding of that round is fixed/);
    assert.match(fake.text(), /round 2: the findings of round 1 are kept in /);
  } finally { env.cleanup(); }
});

test('(b) round 2 refuses without any findings of round 1, and refuses a kept copy that differs from the findings file; nothing is overwritten', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 2), fake.deps), 2);
    assert.match(fake.text(), /round 2 needs the findings of round 1: neither .* nor .* exists/);
    assert.strictEqual(fake.calls.length, 0);
    const kept = path.join(env.dir, 'FINDINGS-r1.md');
    fs.writeFileSync(kept, 'kept A\n');
    fs.writeFileSync(env.findings, 'different B\n');
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 2), fake.deps), 2);
    assert.match(fake.text(), /already exists and differs/);
    assert.strictEqual(fs.readFileSync(kept, 'utf8'), 'kept A\n');
    assert.strictEqual(fs.readFileSync(env.findings, 'utf8'), 'different B\n');
    assert.strictEqual(fake.calls.length, 0);
    // the same content in both: only the duplicate goes (nothing is lost); only the kept copy: round 2 starts from it
    fs.writeFileSync(env.findings, 'kept A\n');
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 2), fake.deps), 0, fake.text());
    assert.strictEqual(fs.readFileSync(kept, 'utf8'), 'kept A\n');
  } finally { env.cleanup(); }
});

// ---- (c) the wait has a stated limit and says STILL RUNNING, never an empty verdict ---------------------------------------------------------------
test('(c) a reviewer that is still working at the limit gives STILL RUNNING, exit 3 and no verdict line; the default limit is above the old 42 minutes', () => {
  const env = setup();
  try {
    assert.ok(rr.DEFAULTS.maxMinutes >= 60, 'the old script stopped after about 42 minutes');
    const fake = fakeHerdr(env, { alwaysWorking: true });
    const code = rr.run(args(env, 1, { 'max-minutes': 5, 'poll-seconds': 30 }), fake.deps);
    assert.strictEqual(code, 3);
    const last = fake.out[fake.out.length - 1];
    assert.match(last, /^STILL RUNNING: the reviewer in w9:pR is still working after 5 min \(limit 5 min\)\. NO VERDICT yet\. Wait on with: node docs\/shared-harness\/review-round\.js 99 w9:pR 1 --wait-only --model claude-opus-5-5/);
    assert.ok(!fake.out.some(line => /^VERDICT:/.test(line)), 'no verdict line, not even an empty one');
    assert.ok(fake.clock >= 5 * 60000 - 30000, `waited by the fake clock: ${fake.clock}`);
  } finally { env.cleanup(); }
});

test('(c) --wait-only waits for the pane that already reviews and reads the verdict; it starts nothing', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { findingsText: ACCEPT, initialAgent: 'pi', initialStatus: 'working', workingPolls: 4 });
    fake.briefAt = 0;   // the review is already running
    const code = rr.run(args(env, 1, { 'expect-commit': null, 'wait-only': true }), fake.deps);
    assert.strictEqual(code, 0, fake.text());
    assert.ok(!fake.calls.some(c => (c[0] === 'pane' && c[1] === 'run') || (c[0] === 'agent' && c[1] === 'prompt')), 'nothing was sent or started');
    assert.strictEqual(fake.out[fake.out.length - 1], 'VERDICT: ACCEPT C0/H0/M0/L1');
  } finally { env.cleanup(); }
});

test('(c) a blocked reviewer pane stops the wait with exit 5 and the last lines of the pane', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { alwaysWorking: false, blockedAfter: 1 });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 5);
    assert.match(fake.text(), /REVIEW BLOCKED: the reviewer in w9:pR waits for input/);
    assert.ok(!fake.out.some(line => /^VERDICT:/.test(line)));
  } finally { env.cleanup(); }
});

// ---- (d) the fixer pane is never touched; no start without the fix commit -------------------------------------------------------------------
test('(d) the run refuses to start when the branch head is not the expected commit: no herdr call, no file moved', () => {
  const env = setup();
  try {
    const old = env.head;
    fs.writeFileSync(path.join(env.wt, 'a.txt'), 'two\n');
    git(env.wt, 'commit', '-q', '-am', 'fix');   // the fix commit now exists, the caller still names the old one (or the reverse: the fixer stopped before it)
    fs.writeFileSync(env.findings, 'round 1\nVERDICT: REJECT C0/H1/M0/L0\n');
    let fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 2, { 'expect-commit': old }), fake.deps), 2);
    assert.match(fake.text(), /the head of the worktree is [0-9a-f]{12}, not the expected commit [0-9a-f]{12}: .*a fixer pane that stopped is not proof/);
    assert.strictEqual(fake.calls.length, 0, 'no pane was touched');
    assert.ok(fs.existsSync(env.findings) && !fs.existsSync(path.join(env.dir, 'FINDINGS-r1.md')), 'nothing was moved');
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 2, { 'expect-commit': 'deadbeefdeadbeef' }), fake.deps), 2);
    assert.match(fake.text(), /is not a commit of this worktree: the fix commit does not exist \(yet\)/);
    assert.strictEqual(fake.calls.length, 0);
    // the right commit runs
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 2, { 'expect-commit': git(env.wt, 'rev-parse', 'HEAD').slice(0, 10) }), fake.deps), 0, fake.text());
  } finally { env.cleanup(); }
});

test('(d) a changed tracked file in the worktree refuses the run (--allow-dirty overrides); an untracked file does not', () => {
  const env = setup();
  try {
    fs.writeFileSync(path.join(env.wt, 'untracked.txt'), 'x');
    let fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    fs.rmSync(env.findings);
    fs.writeFileSync(path.join(env.wt, 'a.txt'), 'changed\n');
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /changed tracked files that the commit does not hold/);
    assert.strictEqual(fake.calls.length, 0);
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1, { 'allow-dirty': true }), fake.deps), 0, fake.text());
  } finally { env.cleanup(); }
});

test('(d) every herdr call goes to the reviewer pane and only to it; the script has no fixer argument and one place that starts herdr', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { findingsText: ACCEPT, initialAgent: 'pi' });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.ok(fake.calls.length > 5);
    for (const call of fake.calls) assert.strictEqual(call[2], PANE, `a call to another pane: ${call.join(' ')}`);
    assert.deepStrictEqual([...new Set(fake.calls.map(c => `${c[0]} ${c[1]}`))].sort(), ['agent get', 'agent prompt', 'agent read', 'pane get', 'pane run']);
    const source = fs.readFileSync(path.join(__dirname, 'review-round.js'), 'utf8');
    const code = source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^[ \t]*\/\/.*$/gm, '');
    assert.strictEqual((code.match(/spawnSync\('herdr'/g) || []).length, 1, 'one function starts herdr');
    assert.doesNotMatch(code, /fixerPane|fixer-pane|--fix-pane|--fixer/i, 'no fixer pane exists in the code');
    assert.match(rr.parseArgs(['1', 'p', '1', '--fixer', 'w1:p1']).errors.join(), /unknown option --fixer/);
  } finally { env.cleanup(); }
});

test('(d) a reviewer pane that is WORKING is not started over (no /quit, no start)', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'working', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /the reviewer pane w9:pR is working: it is not started over/);
    assert.ok(!fake.calls.some(c => c[1] === 'prompt' || c[1] === 'run'));
  } finally { env.cleanup(); }
});

// ---- (e) a reviewer that fails to start gives no verdict, never the old one ---------------------------------------------------------------
test('(e) the pane does not start a session: exit 6, no verdict line; the old verdict of round 1 is not printed', () => {
  const env = setup();
  try {
    fs.writeFileSync(env.findings, 'round 1\nVERDICT: ACCEPT C0/H0/M0/L0\n');
    const fake = fakeHerdr(env, { startsPi: false, findingsText: ACCEPT });
    const code = rr.run(args(env, 2), fake.deps);
    assert.strictEqual(code, 6);
    assert.match(fake.text(), /the reviewer did not start: no footer of a pi session in the pane w9:pR within 90 s\. No verdict \(an earlier verdict is not read\)/);
    assert.ok(!/VERDICT: ACCEPT/.test(fake.text()), 'the old ACCEPT is not printed');
    assert.ok(!fake.calls.some(c => c[0] === 'agent' && c[1] === 'prompt' && c[3] !== '/quit'), 'the brief was not sent');
    assert.match(fs.readFileSync(path.join(env.dir, 'FINDINGS-r1.md'), 'utf8'), /ACCEPT/, 'the old file is kept, only moved');
    assert.ok(!fs.existsSync(env.findings));
  } finally { env.cleanup(); }
});

test('(e) a reviewer that takes the brief but never works and writes nothing: exit 6 after the start grace, no verdict', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { workingPolls: 0, findingsText: null });
    const code = rr.run(args(env, 1, { 'start-grace-seconds': 60, 'poll-seconds': 10 }), fake.deps);
    assert.strictEqual(code, 6);
    assert.match(fake.text(), /never started working within 60 s after the brief and wrote no findings file\. No verdict/);
    assert.ok(!fake.out.some(line => /^VERDICT:/.test(line)));
  } finally { env.cleanup(); }
});

test('(e) the old session of the pane is ended with /quit before the new one starts', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'idle', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    const kinds = fake.calls.filter(c => c[1] === 'prompt' || c[1] === 'run').map(c => (c[1] === 'run' ? 'run' : c[3] === '/quit' ? 'quit' : 'brief'));
    assert.deepStrictEqual(kinds, ['quit', 'run', 'brief']);
    assert.match(fake.started, /^pi --provider anthropic --model claude-opus-5-5 --thinking high$/);
  } finally { env.cleanup(); }
});

// ---- (f) the model is required, and verified in the pane footer -----------------------------------------------------------------------------
test('(f) without --model the run is refused before anything happens (no default model)', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { findingsText: ACCEPT });
    const list = args(env, 1, { model: null });
    assert.strictEqual(rr.run(list, fake.deps), 2);
    assert.match(fake.text(), /--model is required \(no default model: say which model reviews\)/);
    assert.strictEqual(fake.calls.length, 0);
    assert.strictEqual(rr.DEFAULTS.model, undefined, 'there is no default model in the code');
    assert.doesNotMatch(fs.readFileSync(path.join(__dirname, 'review-round.js'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, ''), /RV_MODEL|claude-opus|claude-sonnet/);
  } finally { env.cleanup(); }
});

test('(f) the model of the footer must be the asked model: another model = exit 6 and the brief is not sent; the right model is printed as verified', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { footerModel: 'claude-sonnet-5-5', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 6);
    assert.match(fake.text(), /the pane w9:pR runs model anthropic\/claude-sonnet-5-5, not the asked model claude-opus-5-5\. The brief was NOT sent/);
    assert.ok(!fake.calls.some(c => c[1] === 'prompt'));
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.match(fake.text(), /REVIEWER MODEL verified in the pane footer: anthropic\/claude-opus-5-5 • high, context 0\.0%\/1\.0M \(fresh session\)/);
    assert.match(fake.text(), /reviewer model \(pane footer\): anthropic\/claude-opus-5-5 • high/);
    // a session that is not fresh, and another thinking level, are refused too
    fs.rmSync(env.findings);
    fake = fakeHerdr(env, { percent: '7.5', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 6);
    assert.match(fake.text(), /the session is not fresh \(context 7\.5%/);
    fake = fakeHerdr(env, { footerThinking: 'low', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 6);
    assert.match(fake.text(), /shows thinking level low, not high/);
  } finally { env.cleanup(); }
});

test('(f) the footer parser reads provider, model, thinking and context from the real pi footer line', () => {
  const real = 'C:\\x (wo/y)\n↑138 ↓71k R9.2M W203k CH99.5% $2.440 20.5%/1.0M (auto)  (anthropic) claude-sonnet-5-5 • high\n· Claude cache 67/68·9.19M/9.39M 97.8%·write 0.20M\n';
  assert.deepStrictEqual({ ...rr.parseFooter(real), line: undefined }, { percent: 20.5, window: '1.0M', provider: 'anthropic', model: 'claude-sonnet-5-5', bullet: true, thinking: 'high', line: undefined });
  assert.strictEqual(rr.parseFooter('x 0.0%/200k (anthropic) some-model').thinking, null);
  assert.strictEqual(rr.parseFooter('$ ls\nfile\n'), null);
});

test('the footer at the end must still show the asked model (a /model change during the review gives exit 7)', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { findingsText: ACCEPT });
    const real = fake.deps.herdr;
    fake.deps.herdr = a => { const r = real(a); if (a[1] === 'read' && fake.polls >= 4) r.stdout = r.stdout.replace('claude-opus-5-5', 'claude-haiku-5'); return r; };
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 7);
    assert.match(fake.text(), /now runs model anthropic\/claude-haiku-5, not the asked model claude-opus-5-5/);
    assert.ok(!fake.out.some(line => /^VERDICT:/.test(line)));
  } finally { env.cleanup(); }
});

test('arguments: bad values are refused with a clear text and no herdr call; the tracked file holds no local user path', () => {
  const env = setup();
  try {
    for (const [extra, text] of [[{ 'max-minutes': 0 }, /--max-minutes is a number above 0/], [{ model: 'a b;rm' }, /--model may hold letters/], [{ 'expect-commit': 'zz' }, /--expect-commit is a commit hash/], [{ brief: path.join(env.dir, 'none.md') }, /--brief is not a file/]]) {
      const fake = fakeHerdr(env, {});
      assert.strictEqual(rr.run(args(env, 1, extra), fake.deps), 2);
      assert.match(fake.text(), text);
      assert.strictEqual(fake.calls.length, 0);
    }
    const bad = fakeHerdr(env, {});
    assert.strictEqual(rr.run(['99', 'w1:p1', '0', '--model', 'm'], bad.deps), 2);
    assert.match(bad.text(), /ROUND is a whole number from 1/);
    const source = fs.readFileSync(path.join(__dirname, 'review-round.js'), 'utf8');
    assert.doesNotMatch(source, /[A-Za-z]:\\Users\\|\/Users\/|\/home\/[a-z]/i, 'no local path with a user name');
    const user = os.userInfo().username;   // the name is taken at run time: it must not stand in a tracked file
    if (user && user.length > 2) assert.ok(!source.toLowerCase().includes(user.toLowerCase()), 'the local user name is not in review-round.js');
  } finally { env.cleanup(); }
});

// ---- review 109, M1: fixed pane checks before ANY input ---------------------------------------------------------------------------------------
const nothingSent = fake => !fake.calls.some(c => (c[0] === 'agent' && c[1] === 'prompt') || (c[0] === 'pane' && c[1] === 'run'));

test('M1: a pane of another workspace is refused; nothing is sent, no file moved', () => {
  const env = setup();
  try {
    fs.writeFileSync(env.findings, 'round 1\nVERDICT: REJECT C0/H1/M0/L0\n');
    const fake = fakeHerdr(env, { workspace: 'w3', initialAgent: 'pi', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 2), fake.deps), 2);
    assert.match(fake.text(), /the pane w9:pR is in the workspace w3, the caller is in w9\. Nothing was sent/);
    assert.ok(nothingSent(fake));
    assert.ok(fs.existsSync(env.findings) && !fs.existsSync(path.join(env.dir, 'FINDINGS-r1.md')), 'no file moved');
    const waiting = fakeHerdr(env, { workspace: 'w3', initialAgent: 'pi', initialStatus: 'working' });
    assert.strictEqual(rr.run(args(env, 2, { 'expect-commit': null, 'wait-only': true }), waiting.deps), 2, '--wait-only checks the workspace too');
    assert.match(waiting.text(), /--wait-only: the pane w9:pR is in the workspace w3/);
  } finally { env.cleanup(); }
});

test('M1: the caller\'s own pane is refused (also without the workspace variables)', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { callerPane: PANE, initialAgent: 'pi', initialStatus: 'done', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /w9:pR is YOUR OWN pane \(HERDR_PANE_ID\)\. Nothing was sent/);
    assert.strictEqual(fake.calls.length, 0);
    fake = fakeHerdr(env, { findingsText: ACCEPT });
    fake.deps.env = {};
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /HERDR_WORKSPACE_ID and HERDR_PANE_ID are not set/);
    assert.strictEqual(fake.calls.length, 0);
  } finally { env.cleanup(); }
});

test('M1: a blocked pane (an open dialog) gets no /quit and no command; neither do a pane in another state or an agent that is not pi', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'blocked', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /the pane w9:pR is blocked \(a dialog is open: text typed now would go into it\)\. Nothing was sent/);
    assert.ok(nothingSent(fake));
    fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'unknown', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /is in the state unknown, not idle or done/);
    assert.ok(nothingSent(fake));
    for (const name of ['claude', 'codex', 'agy']) {
      fake = fakeHerdr(env, { initialAgent: name, otherAgentName: name, initialStatus: 'idle', findingsText: ACCEPT });
      assert.strictEqual(rr.run(args(env, 1), fake.deps), 2, name);
      assert.match(fake.text(), new RegExp(`holds an agent that is not pi \\(${name}\\): its session is never ended or typed into\\. Nothing was sent`));
      assert.ok(nothingSent(fake), name);
    }
  } finally { env.cleanup(); }
});

test('M1: a failed read of the pane is a refusal, never "free": two failures then success go on; three failures stop; a working pane after one failure is still refused', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { paneGetAlwaysFail: true, initialAgent: 'pi', initialStatus: 'working', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /`herdr pane get w9:pR` failed 3 times \(timeout\): the pane is not used as a free pane\. Nothing was sent/);
    assert.strictEqual(fake.calls.filter(c => c[0] === 'pane' && c[1] === 'get').length, 3);
    assert.ok(nothingSent(fake));
    // the reviewer's case D: the first read fails, the pane really works: it is refused as working (the old script typed the pi line into it)
    fake = fakeHerdr(env, { paneGetFailures: 1, initialAgent: 'pi', initialStatus: 'working', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /the reviewer pane w9:pR is working: it is not started over/);
    assert.ok(nothingSent(fake));
    fake = fakeHerdr(env, { paneGetFailures: 2, findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, 'two failures are retried');
  } finally { env.cleanup(); }
});

test('M1: the cwd of the pane must be the --worktree or the repository main folder', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { cwd: path.dirname(env.dir), findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /the cwd of the pane w9:pR is .* not the repository main folder or the --worktree/);
    assert.ok(nothingSent(fake));
    fake = fakeHerdr(env, { cwd: env.wt.toUpperCase().replace(/\\/g, '/') + '/', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, 'case, slash direction and a trailing slash do not matter');
  } finally { env.cleanup(); }
});

test('M1: a pane that passes prints what was checked', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'done', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.match(fake.text(), /pane checks passed for w9:pR: not the caller's own pane \(w9:pC\); workspace w9 = the caller's workspace; agent pi, state done; the session was started by this script \(order 99, round 1, earlier\); cwd .* = --worktree/);
  } finally { env.cleanup(); }
});

// ---- review 109, M2: the footer in narrow panes -----------------------------------------------------------------------------------------------
const FABLE = 'claude-fable-5-2';
const judgeAt = (width, stats, ask = FABLE, level = 'high') => rr.judgeFooter(rr.parseFooter(renderFooter(width, stats, 'anthropic', FABLE, 'high')), ask, level);

test('M2: footers built by the real cutting rule at 100, 62, 44 and 40 columns, fresh and used session', () => {
  // fresh session (stats = the context part only)
  assert.strictEqual(judgeAt(100, FRESH('0.0')).state, 'ok');
  assert.strictEqual(judgeAt(62, FRESH('0.0')).state, 'ok');
  assert.strictEqual(judgeAt(44, FRESH('0.0')).state, 'ok', '(provider) is dropped first, the model and the level still fit');
  const f44 = rr.parseFooter(renderFooter(44, FRESH('0.0'), 'anthropic', FABLE, 'high'));
  assert.strictEqual(f44.provider, null, '(auto) is never read as the provider');
  assert.strictEqual(f44.model, FABLE);
  const f40 = renderFooter(40, FRESH('0.0'), 'anthropic', FABLE, 'high');
  assert.match(f40, /claude-fable-5-2 • hig$/, 'the level is cut with no mark');
  const j40 = judgeAt(40, FRESH('0.0'));
  assert.strictEqual(j40.state, 'unreadable');
  assert.match(j40.reason, /the thinking level is cut \(`hig`\)/);
  // used session (the stats text is about 51 characters)
  assert.strictEqual(judgeAt(100, USED).state, 'ok');
  const f62 = renderFooter(62, USED, 'anthropic', FABLE, 'high');
  assert.match(f62, /claude-fa$/);
  const j62 = judgeAt(62, USED);
  assert.deepStrictEqual([j62.state, /the model text is cut \(`claude-fa`\)/.test(j62.reason)], ['unreadable', true], 'a cut model is not another model');
  for (const width of [44, 40]) {
    const f = renderFooter(width, USED, 'anthropic', FABLE, 'high');
    assert.match(f, /\.\.\.$/, 'the stats part is cut with ...');
    assert.strictEqual(judgeAt(width, USED).state, 'unreadable', `${width} columns`);
  }
});

test('M2: another model is still a mismatch; the provider is checked only when drawn; a missing level is not readable unless --thinking off', () => {
  const other = rr.parseFooter(renderFooter(100, FRESH('0.0'), 'anthropic', 'claude-haiku-5', 'high'));
  assert.strictEqual(rr.judgeFooter(other, FABLE, 'high').state, 'mismatch');
  const full = rr.parseFooter(renderFooter(100, FRESH('0.0'), 'anthropic', FABLE, 'high'));
  assert.strictEqual(rr.judgeFooter(full, `anthropic/${FABLE}`, 'high').state, 'ok');
  assert.strictEqual(rr.judgeFooter(full, `openrouter/${FABLE}`, 'high').state, 'mismatch');
  const noProvider = rr.parseFooter(renderFooter(44, FRESH('0.0'), 'anthropic', FABLE, 'high'));
  assert.strictEqual(rr.judgeFooter(noProvider, `openrouter/${FABLE}`, 'high').state, 'ok', 'not drawn: not checked (the command line of the start names the provider)');
  assert.strictEqual(rr.judgeFooter(full, FABLE, 'low').state, 'mismatch');
  const noLevel = rr.parseFooter(`x 0.0%/1.0M (auto)  ${FABLE}`);
  assert.strictEqual(rr.judgeFooter(noLevel, FABLE, 'high').state, 'unreadable');
  assert.strictEqual(rr.judgeFooter(noLevel, FABLE, 'off').state, 'ok');
  assert.strictEqual(rr.judgeFooter(rr.parseFooter(renderFooter(100, FRESH('0.0'), 'anthropic', FABLE, 'off')), FABLE, 'off').state, 'ok', '`thinking off` is read as off');
  assert.strictEqual(rr.judgeFooter(null, FABLE, 'high').state, 'unreadable');
  assert.ok(rr.minPaneWidth(FABLE, 'high') >= 75);
});

test('M2: start at 40 columns: refused, brief withheld, the minimum width is named', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { width: 40, footerModel: FABLE, findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1, { model: FABLE }), fake.deps), 6);
    assert.match(fake.text(), /not readable enough to verify the model and the level \(the thinking level is cut \(`hig`\); line: .*\)\. The brief was NOT sent\. Make the pane at least \d+ columns wide and run again/);
    assert.ok(!fake.calls.some(c => c[1] === 'prompt' && c[3] !== '/quit'));
    assert.ok(!fake.out.some(line => /^VERDICT:/.test(line)));
  } finally { env.cleanup(); }
});

test('M2: whole runs at 100, 62 and 44 columns: 100 is verified (exit 0); 62 and 44 start (fresh footer is readable) and at the end print the verdict as NOT verified, exit 8', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { width: 100, footerModel: FABLE, findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1, { model: FABLE }), fake.deps), 0, fake.text());
    assert.match(fake.text(), /reviewer model \(pane footer\): anthropic\/claude-fable-5-2 • high/);
    for (const width of [62, 44]) {
      fs.rmSync(env.findings, { force: true });
      fake = fakeHerdr(env, { width, footerModel: FABLE, findingsText: ACCEPT });
      assert.strictEqual(rr.run(args(env, 1, { model: FABLE }), fake.deps), 8, `${width}: ${fake.text()}`);
      assert.match(fake.err.join('\n'), /reviewer model NOT verified at the end \(footer not readable: .*\)\. The result below is NOT checked against the asked model claude-fable-5-2; the pane must be at least \d+ columns wide for that\. Exit 8/);
      assert.match(fake.out.join('\n'), /reviewer model \(pane footer\): NOT VERIFIED/);
      assert.strictEqual(fake.out[fake.out.length - 1], 'VERDICT: ACCEPT C0/H0/M0/L1', 'the verdict line is still the last line');
      assert.ok(!/REVIEWER MODEL verified/.test(fake.err.join('')));
    }
    assert.match(fake.out.join('\n'), /REVIEWER MODEL verified in the pane footer: claude-fable-5-2 • high \(provider not drawn in this width\)/, 'at 44 columns the start said that the provider is not drawn');
  } finally { env.cleanup(); }
});

// ---- review 109 Low rows ---------------------------------------------------------------------------------------------------------------------------
test('L1: a pane that reports unknown three times in a row stops the wait (exit 4), not after the whole limit', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { unknownAfterBrief: true });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 4);
    assert.match(fake.text(), /reports state unknown 3 times in a row/);
    assert.ok(fake.clock < 10 * 60000, `stopped early: ${fake.clock}`);
  } finally { env.cleanup(); }
});

test('L2: --wait-only on a pane that was never seen working does not read an existing file as a result (an earlier round); --accept-existing does', () => {
  const env = setup();
  try {
    fs.writeFileSync(env.findings, 'round 1\nVERDICT: ACCEPT C0/H0/M0/L0\n');
    let fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'done' });
    assert.strictEqual(rr.run(args(env, 2, { 'expect-commit': null, 'wait-only': true }), fake.deps), 4);
    assert.match(fake.err.join('\n'), /REVIEW NOT READ: --wait-only did not see the pane w9:pR working, and .* exists \(written \d{4}-/);
    assert.ok(!fake.out.some(line => /^VERDICT:/.test(line)));
    fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'done' });
    assert.strictEqual(rr.run(args(env, 2, { 'expect-commit': null, 'wait-only': true, 'accept-existing': true }), fake.deps), 0);
    assert.strictEqual(fake.out[fake.out.length - 1], 'VERDICT: ACCEPT C0/H0/M0/L0');
  } finally { env.cleanup(); }
});

test('L3: the format line of a brief is not a verdict', () => {
  for (const text of ['VERDICT: ACCEPT|REJECT C<n>/H<n>/M<n>/L<n>', 'x\nVERDICT: REJECT C0/H1/M0/L0\nVERDICT: ACCEPT|REJECT C<n>/H<n>/M<n>/L<n>']) {
    const v = rr.parseVerdict(text);
    assert.ok(!v.ok || v.verdict === 'REJECT', JSON.stringify(v));
  }
  assert.strictEqual(rr.parseVerdict('VERDICT: ACCEPT|REJECT C<n>').ok, false);
  assert.strictEqual(rr.parseVerdict('VERDICT: ACCEPT C0/H0/M0/L1').verdict, 'ACCEPT');
  assert.strictEqual(rr.parseVerdict('**VERDICT: ACCEPT C0/H0/M0/L1**').verdict, 'ACCEPT');
  assert.strictEqual(rr.parseVerdict('VERDICT: ACCEPT').verdict, 'ACCEPT');
});

test('L4: the wait-on command quotes its paths with forward slashes (a path with a space stays one argument)', () => {
  const env = setup();
  try {
    const spaced = path.join(env.dir, 'a b');
    fs.mkdirSync(spaced);
    const brief = path.join(spaced, 'BRIEF.md');
    fs.writeFileSync(brief, 'x');
    const fake = fakeHerdr(env, { alwaysWorking: true });
    assert.strictEqual(rr.run(args(env, 1, { brief, 'max-minutes': 1 }), fake.deps), 3);
    const line = fake.out[fake.out.length - 1];
    assert.ok(line.includes(`--brief '${brief.replace(/\\/g, '/')}'`), line);
    assert.match(line, /--findings '[^'\\]+\/FINDINGS\.md' --worktree '[^'\\]+\/wt'/);
    assert.strictEqual(rr.shellQuote("it's"), "'it'\\''s'");
  } finally { env.cleanup(); }
});

test('L5: an untracked file of the worktree is named; the prompt does not say "no process by name pattern"', () => {
  const env = setup();
  try {
    fs.writeFileSync(path.join(env.wt, 'new_test.py'), 'x');
    const fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.match(fake.text(), /NOTE: 1 untracked file\(s\) in the worktree are NOT in the commit \(the reviewer can read them\): new_test\.py/);
    assert.doesNotMatch(fake.prompts[0], /Start no process by name pattern/);
    assert.match(fake.prompts[0], /Never end a process by image name or by a pattern/);
  } finally { env.cleanup(); }
});

// ---- work order 113 (issue #72, review 109 round 2): the role check, the shell check, the footer window --------------------------------------------
const recordFile = env => path.join(path.dirname(env.findings), '.review-round-panes.json');

test('L1: an idle pi session that this script did not start is refused and never ended (no record, another session, no session path)', () => {
  const env = setup();
  try {
    for (const [label, options] of [['no record', { recordOld: false }], ['no session path', { noSessionPath: true }]]) {
      const fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'idle', findingsText: ACCEPT, ...options });
      assert.strictEqual(rr.run(args(env, 1), fake.deps), 2, label);
      assert.match(fake.text(), /was not started by review-round\.js/, label);
      assert.match(fake.text(), /End it yourself \(\/quit in that pane\) so that the pane is empty/, label);
      assert.ok(nothingSent(fake), label);
      assert.ok(!fake.calls.some(c => c[0] === 'agent' && c[1] === 'prompt'), `${label}: no /quit`);
    }
    fs.writeFileSync(recordFile(env), JSON.stringify({ [PANE.toLowerCase()]: { session: 'S-other', order: '5', round: 1, started: 'x' } }));
    const fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'done', findingsText: ACCEPT, recordOld: false });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 2);
    assert.match(fake.text(), /the session differs from the recorded one/);
    assert.ok(nothingSent(fake));
    fs.writeFileSync(recordFile(env), '{not json');
    const broken = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'done', findingsText: ACCEPT, recordOld: false });
    assert.strictEqual(rr.run(args(env, 1), broken.deps), 2);
    assert.ok(nothingSent(broken));
  } finally { env.cleanup(); }
});

test('R2: a footer refusal (exit 6) still records the session that the script started, so the next run is not told "not started by review-round.js"', () => {
  const env = setup();
  try {
    for (const options of [{ footerModel: 'claude-sonnet-5-5' }, { percent: '7.5' }, { footerThinking: 'low' }]) {
      fs.rmSync(recordFile(env), { force: true });
      const fake = fakeHerdr(env, { findingsText: ACCEPT, ...options });
      assert.strictEqual(rr.run(args(env, 1), fake.deps), 6, fake.text());
      assert.ok(!fake.calls.some(c => c[0] === 'agent' && c[1] === 'prompt'), 'the brief is not sent');
      const record = JSON.parse(fs.readFileSync(recordFile(env), 'utf8'))[PANE.toLowerCase()];
      assert.ok(record && record.session, `the started session is recorded: ${JSON.stringify(options)}`);
      assert.strictEqual(record.order, '99');
    }
  } finally { env.cleanup(); }
});

test('L1: a session that this script started may be ended and replaced; the new session is recorded for the next run', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'idle', findingsText: ACCEPT });   // recordOld: true = the record of the earlier run
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.ok(fake.calls.some(c => c[0] === 'agent' && c[1] === 'prompt' && c[3] === '/quit'));
    const record = JSON.parse(fs.readFileSync(recordFile(env), 'utf8'))[PANE.toLowerCase()];
    assert.strictEqual(record.session, 'S-new-1');
    assert.strictEqual(record.order, '99');
    assert.strictEqual(record.round, 1);
    assert.strictEqual(record.model, MODEL);
    assert.strictEqual(record.thinking, 'high');
    assert.ok(!Number.isNaN(Date.parse(record.started)));
    assert.deepStrictEqual(rr.readPaneState(recordFile(env)), JSON.parse(fs.readFileSync(recordFile(env), 'utf8')));
  } finally { env.cleanup(); }
});

test('L1: an empty pane is the normal first use: nothing to end, the new session is recorded (also when herdr shows no session path: then the next run refuses)', () => {
  const env = setup();
  try {
    let fake = fakeHerdr(env, { findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.match(fake.text(), /no agent in the pane; the foreground process is the shell itself \(process-info\)/);
    assert.strictEqual(JSON.parse(fs.readFileSync(recordFile(env), 'utf8'))[PANE.toLowerCase()].session, 'S-new-1');
    fs.rmSync(recordFile(env));
    fs.rmSync(env.findings);
    fake = fakeHerdr(env, { findingsText: ACCEPT, noSessionPath: true });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 0, fake.text());
    assert.match(fake.text(), /NOTE: herdr shows no session path for the new session/);
    assert.strictEqual(JSON.parse(fs.readFileSync(recordFile(env), 'utf8'))[PANE.toLowerCase()].session, null);
  } finally { env.cleanup(); }
});

test('L1: a pane with no agent is a free shell only when the shell itself is in the foreground; a program or a failed read is a refusal', () => {
  const env = setup();
  try {
    for (const [foreground, text] of [['program', /a program runs in the foreground of the pane \(vim\.exe\)/], ['fail', /process-info w9:pR` failed/]]) {
      const fake = fakeHerdr(env, { foreground, findingsText: ACCEPT });
      assert.strictEqual(rr.run(args(env, 1), fake.deps), 2, foreground);
      assert.match(fake.text(), text, foreground);
      assert.ok(nothingSent(fake), foreground);
    }
    const lone = rr.shellNotIdle({ herdr: () => ({ status: 0, stdout: JSON.stringify({ result: { process_info: { shell_pid: 7, foreground_processes: [] } } }), stderr: '' }) }, PANE);
    assert.match(lone, /no shell and no foreground process/);
    const bad = rr.shellNotIdle({ herdr: () => ({ status: 0, stdout: 'not json', stderr: '' }) }, PANE);
    assert.match(bad, /unreadable reply/);
    assert.strictEqual(rr.shellNotIdle({ herdr: () => ({ status: 0, stdout: JSON.stringify({ result: { process_info: { shell_pid: 7, foreground_processes: [{ pid: '7' }] } } }), stderr: '' }) }, PANE), null);
  } finally { env.cleanup(); }
});

test('L1: --wait-only sends nothing and needs no record', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { initialAgent: 'pi', initialStatus: 'working', recordOld: false, findingsText: ACCEPT, workingPolls: 2 });
    const code = rr.run(args(env, 1, { 'expect-commit': null, 'accept-existing': true }).concat(['--wait-only']), fake.deps);
    assert.ok(!fake.calls.some(c => (c[0] === 'agent' && c[1] === 'prompt') || (c[0] === 'pane' && c[1] === 'run')), fake.text());
    assert.notStrictEqual(code, 2, fake.text());
  } finally { env.cleanup(); }
});

test('L2: the footer is read from the last 4 lines only: a quoted footer line higher up is never the footer', () => {
  const quote = '24.8%/1.0M (auto) (anthropic) claude-sonnet-5-5 • high';
  const filler = ['one', 'two', 'three', 'four', 'five'];
  const cut = renderFooter(44, USED, 'anthropic', FABLE, 'high');                  // too narrow: the stats part is cut with `...`, no model
  assert.strictEqual(rr.parseFooter([quote, ...filler, cut].join('\n')), null);
  assert.strictEqual(rr.parseFooter([...filler, cut].join('\n')), null);
  const real = renderFooter(120, USED, 'anthropic', FABLE, 'high');
  const shown = rr.parseFooter([quote, ...filler, real, 'extension line', ''].join('\n'));
  assert.strictEqual(shown.model, FABLE);                                           // a trailing line and blank lines do not hide the footer
  assert.strictEqual(rr.FOOTER_LINES, 4);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
