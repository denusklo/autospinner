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
function setup() {
  const dir = tempDir('rr-test-');
  const wt = path.join(dir, 'wt');
  fs.mkdirSync(wt);
  git(wt, 'init', '-q', '-b', 'master');
  fs.writeFileSync(path.join(wt, 'a.txt'), 'one\n');
  git(wt, 'add', '-A');
  git(wt, 'commit', '-q', '-m', 'base');
  const brief = path.join(dir, 'BRIEF.md');
  fs.writeFileSync(brief, 'brief\n');
  const findings = path.join(dir, 'FINDINGS.md');
  return { dir, wt, brief, findings, head: git(wt, 'rev-parse', 'HEAD'), cleanup: () => fs.rmSync(dir, { recursive: true, force: true }) };
}

// The fake pane. It plays one reviewer: `agent get` says idle, then working for `workingPolls` polls after the brief, then idle again (the findings file is written when
// the work ends). `footerModel` is what the pane footer shows after `pane run`; `startsPi` false = the command never starts a pi session.
function fakeHerdr(env, options = {}) {
  const o = { workingPolls: 3, footerModel: MODEL, footerThinking: 'high', startsPi: true, findingsText: null, alwaysWorking: false, initialStatus: 'idle', initialAgent: null, blockedAfter: null, percent: '0.0', ...options };
  const fake = { calls: [], prompts: [], clock: 0, session: o.initialAgent ? 'old' : 'none', status: o.initialStatus, polls: 0, briefAt: null, sleeps: 0 };
  fake.deps = {
    now: () => fake.clock,
    sleep: ms => { fake.clock += ms; fake.sleeps++; },
    log: line => { fake.out.push(line); },
    warn: line => { fake.err.push(line); },
    herdr: args => {
      fake.calls.push(args);
      const [group, verb] = args;
      if (group === 'agent' && verb === 'get') {
        if (fake.session === 'none') return { status: 1, stdout: '', stderr: 'no agent in this pane' };
        let status = fake.status;
        if (fake.briefAt !== null) {
          fake.polls++;
          if (o.alwaysWorking) status = 'working';
          else if (o.blockedAfter !== null && fake.polls > o.blockedAfter) status = 'blocked';
          else if (fake.polls <= o.workingPolls) status = 'working';
          else {
            status = 'idle';
            if (o.findingsText !== null && !fs.existsSync(env.findings)) fs.writeFileSync(env.findings, o.findingsText);
          }
        }
        return { status: 0, stdout: JSON.stringify({ id: 'x', result: { agent: { agent: fake.session === 'old' || fake.session === 'pi' ? 'pi' : 'shell', agent_status: status, pane_id: PANE } } }), stderr: '' };
      }
      if (group === 'agent' && verb === 'prompt') {
        if (args[3] === '/quit') { fake.session = 'none'; return { status: 0, stdout: '', stderr: '' }; }
        fake.prompts.push(args[3]);
        fake.briefAt = fake.clock;
        return { status: 0, stdout: '', stderr: '' };
      }
      if (group === 'pane' && verb === 'run') {
        fake.started = args[3];
        if (o.startsPi) fake.session = 'pi';
        return { status: 0, stdout: '', stderr: '' };
      }
      if (group === 'agent' && verb === 'read') {
        const base = 'some output\n';
        if (fake.session !== 'pi' && fake.session !== 'old') return { status: 0, stdout: `${base}$ \n`, stdout2: '', stderr: '' };
        const percent = fake.briefAt === null ? o.percent : '12.5';
        return { status: 0, stdout: `${base}C:\\somewhere (wo/x)\n↑1 ↓2 R3 W4 CH50% $0.100 ${percent}%/1.0M (auto)  (anthropic) ${o.footerModel}${o.footerThinking ? ` • ${o.footerThinking}` : ''}\n`, stderr: '' };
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
    assert.deepStrictEqual([...new Set(fake.calls.map(c => `${c[0]} ${c[1]}`))].sort(), ['agent get', 'agent prompt', 'agent read', 'pane run']);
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
    assert.match(fake.text(), /is not fresh \(context 7\.5%/);
    fake = fakeHerdr(env, { footerThinking: 'low', findingsText: ACCEPT });
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 6);
    assert.match(fake.text(), /shows thinking level low, not high/);
  } finally { env.cleanup(); }
});

test('(f) the footer parser reads provider, model, thinking and context from the real pi footer line', () => {
  const real = 'C:\\x (wo/y)\n↑138 ↓71k R9.2M W203k CH99.5% $2.440 20.5%/1.0M (auto)  (anthropic) claude-sonnet-5-5 • high\n· Claude cache 67/68·9.19M/9.39M 97.8%·write 0.20M\n';
  assert.deepStrictEqual({ ...rr.parseFooter(real), line: undefined }, { percent: 20.5, window: '1.0M', provider: 'anthropic', model: 'claude-sonnet-5-5', thinking: 'high', line: undefined });
  assert.strictEqual(rr.parseFooter('x 0.0%/200k (anthropic) some-model').thinking, null);
  assert.strictEqual(rr.parseFooter('$ ls\nfile\n'), null);
  assert.ok(rr.sameModel({ provider: 'anthropic', model: 'm' }, 'anthropic/m') && rr.sameModel({ provider: 'anthropic', model: 'm' }, 'm') && !rr.sameModel({ provider: 'anthropic', model: 'm' }, 'n'));
});

test('the footer at the end must still show the asked model (a /model change during the review gives exit 7)', () => {
  const env = setup();
  try {
    const fake = fakeHerdr(env, { findingsText: ACCEPT });
    const real = fake.deps.herdr;
    fake.deps.herdr = a => { const r = real(a); if (a[1] === 'read' && fake.polls >= 4) r.stdout = r.stdout.replace('claude-opus-5-5', 'claude-haiku-5'); return r; };
    assert.strictEqual(rr.run(args(env, 1), fake.deps), 7);
    assert.match(fake.text(), /now shows anthropic\/claude-haiku-5, not claude-opus-5-5/);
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

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
