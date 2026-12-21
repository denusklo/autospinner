/*
Status: COMPLETE
Purpose: starts ONE fresh independent reviewer session in a Herdr pane, sends it the brief, waits for its findings file and prints the verdict (work order 109, issue #60).
         Replaces the commander's local script fixloop.sh (not tracked). It never sends anything to a fixer pane: it knows no fixer pane. Nothing here touches the phone.
Usage:   node docs/shared-harness/review-round.js ORDER REVIEWER-PANE ROUND --model MODEL --brief PATH --findings PATH --worktree PATH --expect-commit SHA [options]
           ORDER           work order name or number (letters, digits, dot, dash, underscore), as in the brief
           REVIEWER-PANE   the Herdr pane of the reviewer (for example w1:pM); it must not be working
           ROUND           1 for the first review of the order, N for the review after fix round N-1
           --model MODEL   REQUIRED, no default (a silent default model made reviews of the wrong strength). Verified in the footer of the pane before the brief is sent.
           --brief PATH    the review brief (must exist)
           --findings PATH the file that the reviewer must write (an absolute path); its last line is `VERDICT: ACCEPT|REJECT C<n>/H<n>/M<n>/L<n>`
           --worktree PATH the git worktree of the branch under review
           --expect-commit SHA  the commit that the review is about (the fix commit). The run REFUSES to start when the head of the worktree is not this commit (a fixer that
                           stopped on a network error looks like a fixer that finished: only a commit proves the fix) or when a tracked file is changed (--allow-dirty overrides).
         options: --thinking LEVEL (default high)  --provider NAME (default anthropic)  --report PATH (REPORT.md named in the prompt)
                  --max-minutes N     the limit of the wait for the review (default 90). At the limit: `STILL RUNNING`, exit 3, never an empty verdict.
                  --start-grace-seconds N (default 180)  the reviewer must start working within this time, else exit 6
                  --poll-seconds N (default 15)
                  --wait-only         do not start anything: wait for the pane that is already reviewing (after a `STILL RUNNING`), then read the verdict
                  --allow-dirty       do not refuse a worktree with changed tracked files
Rounds:  round 1 says nothing about an earlier file. Round N (N above 1) names the KEPT copy of round N-1: the findings file of the previous round is moved to NAME-r<N-1>.md
         beside it (it is never overwritten or deleted: a different copy that is already there refuses the run). Round 1 refuses when a findings file already exists. Round N refuses
         when neither the findings file nor the kept copy of round N-1 exists. The findings path is free of old content before the reviewer starts, so an old verdict can never be printed.
Verdict: the LAST line that starts with `VERDICT: ACCEPT` or `VERDICT: REJECT` (quotes of an old verdict inside the text come earlier or start with `>`, a backtick or text, and do not count).
         A file without such a line is refused (exit 4). ACCEPT with a Critical or High count above 0 is flagged.
Exit:    0 a verdict was printed (the LAST line of the output is the verdict line)   2 refused before anything started (arguments, commit, files, pane busy)
         3 STILL RUNNING at the limit (no verdict)   4 the reviewer stopped without a findings file or without a verdict line   5 the reviewer pane is blocked (it waits for input)
         6 the reviewer did not start, or the model in the footer is not the model that was asked for   7 the footer at the end shows another model than at the start
Herdr:   every call goes through herdr() (one function); tests replace it with a fake (test-review-round.js). Calls: `agent get`, `agent read`, `agent prompt` and `pane run`,
         always with the reviewer pane. A reviewer session that is idle is ended with `/quit` first (a working one refuses the run).
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const DEFAULTS = { maxMinutes: 90, startGraceSeconds: 180, pollSeconds: 15, thinking: 'high', provider: 'anthropic' };

// ---- the one place that starts herdr ----------------------------------------------------------------------------------------------------------
function realHerdr(args) {
  const done = spawnSync('herdr', args, { encoding: 'utf8', timeout: 60000, windowsHide: true, maxBuffer: 16 * 1024 * 1024 });
  return { status: done.status, stdout: done.stdout || '', stderr: `${done.stderr || ''}${done.error ? done.error.message : ''}` };
}

const realDeps = () => ({
  herdr: realHerdr,
  sleep: ms => { Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms); },
  now: () => Date.now(),
  log: line => console.log(line),
  warn: line => console.error(line),
});

// ---- verdict ---------------------------------------------------------------------------------------------------------------------------------
// A verdict line starts the line (bold markers allowed). Blockquotes, code spans and text before the word do not count.
const VERDICT_LINE = /^\s*(?:\*\*)?VERDICT:\s*(ACCEPT|REJECT)\b(.*?)(?:\*\*)?\s*$/;
const COUNTS = /^\s*C?(\d+)\/H?(\d+)\/M?(\d+)\/L?(\d+)\b/;

function parseVerdict(text) {
  const lines = String(text).split(/\r?\n/);
  const matches = [];
  lines.forEach((line, index) => { const m = VERDICT_LINE.exec(line); if (m) matches.push({ index, verdict: m[1], rest: m[2].trim(), line: line.trim() }); });
  if (!matches.length) return { ok: false, reason: 'the findings file has no line that starts with `VERDICT: ACCEPT` or `VERDICT: REJECT`' };
  const last = matches[matches.length - 1];
  const counts = COUNTS.exec(last.rest);
  const result = {
    ok: true, verdict: last.verdict, line: last.line, lineNo: last.index + 1, total: lines.length, matches: matches.length, rest: last.rest,
    counts: counts ? { critical: +counts[1], high: +counts[2], medium: +counts[3], low: +counts[4] } : null,
    after: lines.slice(last.index + 1).filter(line => line.trim()).length,
  };
  return result;
}

// ---- footer of the pi pane -----------------------------------------------------------------------------------------------------------------
// `... 20.5%/1.0M (auto)  (anthropic) claude-sonnet-5-5 • high` : context use / window, then (provider) model, then the thinking level when the model has one.
const FOOTER = /(\d+(?:\.\d+)?)%\/([\d.]+[KMkm])\b.*?\(([\w.-]+)\)\s+([^\s(]\S*)(?:\s+[•·]\s+(\w+))?\s*$/;

function parseFooter(screen) {
  const lines = String(screen).split(/\r?\n/);
  for (let i = lines.length - 1; i >= 0; i--) {
    const m = FOOTER.exec(lines[i].replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '').trimEnd());
    if (m) return { percent: Number(m[1]), window: m[2], provider: m[3], model: m[4], thinking: m[5] || null, line: lines[i].trim() };
  }
  return null;
}

function sameModel(footer, asked) {
  return footer.model === asked || `${footer.provider}/${footer.model}` === asked;
}

// ---- arguments ---------------------------------------------------------------------------------------------------------------------------------
const VALUE_OPTIONS = ['model', 'brief', 'findings', 'worktree', 'expect-commit', 'thinking', 'provider', 'report', 'max-minutes', 'start-grace-seconds', 'poll-seconds'];
const FLAG_OPTIONS = ['wait-only', 'allow-dirty'];

function parseArgs(argv) {
  const out = { positional: [], opts: {}, flags: new Set(), errors: [] };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (!arg.startsWith('--')) { out.positional.push(arg); continue; }
    const eq = arg.indexOf('=');
    const name = arg.slice(2, eq < 0 ? undefined : eq);
    if (FLAG_OPTIONS.includes(name)) { out.flags.add(name); continue; }
    if (!VALUE_OPTIONS.includes(name)) { out.errors.push(`unknown option --${name}`); continue; }
    const value = eq >= 0 ? arg.slice(eq + 1) : argv[++i];
    if (value === undefined || (eq < 0 && String(value).startsWith('--'))) { out.errors.push(`--${name} needs a value`); if (value !== undefined) i--; continue; }
    out.opts[name] = value;
  }
  return out;
}

function usageErrors(parsed, options) {
  const errors = [...parsed.errors];
  const [order, pane, round, ...extra] = parsed.positional;
  if (!order || !pane || !round) errors.push('needs ORDER REVIEWER-PANE ROUND');
  if (extra.length) errors.push(`unexpected argument: ${extra.join(' ')}`);
  if (order && !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(order)) errors.push('ORDER may hold letters, digits, dot, dash and underscore only');
  if (pane && !/^[A-Za-z0-9][A-Za-z0-9:._-]*$/.test(pane)) errors.push('REVIEWER-PANE is not a pane id (for example w1:pM)');
  if (round && !/^[1-9]\d{0,2}$/.test(round)) errors.push('ROUND is a whole number from 1');
  if (!parsed.opts.model) errors.push('--model is required (no default model: say which model reviews)');
  for (const name of ['model', 'provider', 'thinking']) {   // these go into the command line of the pane: plain tokens only
    if (parsed.opts[name] !== undefined && !/^[A-Za-z0-9][\w./:-]*$/.test(parsed.opts[name])) errors.push(`--${name} may hold letters, digits and . _ / : - only`);
  }
  const waitOnly = parsed.flags.has('wait-only');
  for (const name of ['brief', 'findings', 'worktree']) if (!parsed.opts[name]) errors.push(`--${name} is required`);
  if (!waitOnly && !parsed.opts['expect-commit']) errors.push('--expect-commit is required (the review starts only on the fix commit)');
  if (parsed.opts['expect-commit'] && !/^[0-9a-f]{7,40}$/i.test(parsed.opts['expect-commit'])) errors.push('--expect-commit is a commit hash (7 to 40 hex digits)');
  for (const name of ['max-minutes', 'start-grace-seconds', 'poll-seconds']) {
    if (parsed.opts[name] !== undefined && !(Number(parsed.opts[name]) > 0)) errors.push(`--${name} is a number above 0`);
  }
  void options;
  return errors;
}

// ---- git -----------------------------------------------------------------------------------------------------------------------------------------
function git(worktree, args) {
  const done = spawnSync('git', ['-c', `safe.directory=${worktree.replace(/\\/g, '/')}`, '-C', worktree, ...args], { encoding: 'utf8', windowsHide: true });
  return { status: done.status, stdout: (done.stdout || '').trim(), stderr: (done.stderr || '').trim() };
}

// Returns an error text or null. The head of the worktree must be the expected commit, with no changed tracked file.
function checkCommit(worktree, expect, allowDirty) {
  if (!fs.existsSync(worktree) || !fs.statSync(worktree).isDirectory()) return `--worktree is not a folder: ${worktree}`;
  const head = git(worktree, ['rev-parse', 'HEAD']);
  if (head.status !== 0) return `--worktree is not a git worktree (${head.stderr})`;
  const want = git(worktree, ['rev-parse', '--verify', `${expect}^{commit}`]);
  if (want.status !== 0) return `--expect-commit ${expect} is not a commit of this worktree: the fix commit does not exist (yet)`;
  if (head.stdout !== want.stdout) {
    return `the head of the worktree is ${head.stdout.slice(0, 12)}, not the expected commit ${want.stdout.slice(0, 12)}: the review would be about other code (a fixer pane that stopped is not proof that the fix is committed). Nothing was started`;
  }
  if (!allowDirty) {
    const dirty = git(worktree, ['status', '--porcelain', '--untracked-files=no']);
    if (dirty.status !== 0) return `git status failed: ${dirty.stderr}`;
    if (dirty.stdout) return `the worktree has changed tracked files that the commit does not hold (the reviewer reads the files, not the commit):\n${dirty.stdout.split('\n').slice(0, 6).join('\n')}\n(--allow-dirty overrides)`;
  }
  return null;
}

// ---- round files ---------------------------------------------------------------------------------------------------------------------------------
function keptPath(findings, round) {
  const ext = path.extname(findings);
  return `${findings.slice(0, findings.length - ext.length)}-r${round}${ext}`;
}

// Plans how the findings path is made free for the new reviewer; changes nothing. Returns { error } or { kept, action } (action: 'none', 'move' or 'drop-duplicate').
function planRoundFiles(findings, round) {
  const exists = fs.existsSync(findings);
  if (round === 1) {
    if (exists) return { error: `round 1: a findings file already exists (${findings}). A first review starts clean: move it away yourself, then run again. Nothing was started` };
    return { kept: null, action: 'none' };
  }
  const kept = keptPath(findings, round - 1);
  if (exists) {
    if (!fs.existsSync(kept)) return { kept, action: 'move', findings };
    if (fs.readFileSync(findings).equals(fs.readFileSync(kept))) return { kept, action: 'drop-duplicate', findings };   // the same content is already kept: only the duplicate goes
    return { error: `round ${round}: ${kept} already exists and differs from ${findings}. Both are kept; decide which one is the findings of round ${round - 1}, then run again. Nothing was started` };
  }
  if (!fs.existsSync(kept)) return { error: `round ${round} needs the findings of round ${round - 1}: neither ${findings} nor ${kept} exists. Nothing was started` };
  return { kept, action: 'none' };
}

// Does what planRoundFiles planned (a move, never an overwrite; a duplicate is dropped only when the kept copy holds the same bytes).
function applyRoundFiles(plan) {
  if (plan.action === 'move') fs.renameSync(plan.findings, plan.kept);
  else if (plan.action === 'drop-duplicate') fs.rmSync(plan.findings);
}

function buildPrompt({ order, round, brief, findings, worktree, commit, kept, report }) {
  const parts = [
    `You are an independent read-only reviewer (fresh session). Read ${brief} and follow it.`,
    `This is review round ${round} of work order ${order}. The code under review is commit ${commit.slice(0, 12)} of the branch in the worktree ${worktree}.`,
  ];
  if (round > 1) {
    parts.push(`Also read ${kept} (the findings of round ${round - 1})${report ? ` and the latest 'Work order ${order}' sections of ${report}` : ''}, and verify that each finding of that round is fixed.`);
  }
  parts.push(`Write your findings to exactly ${findings}: a table (Severity, Place, Finding, Proof), your model name, and as the LAST line \`VERDICT: ACCEPT|REJECT C<n>/H<n>/M<n>/L<n>\`.`);
  parts.push('Rate by real-world impact. Start no process by name pattern; do not change files other than the findings file.');
  return parts.join(' ');
}

// ---- herdr helpers -----------------------------------------------------------------------------------------------------------------------------
function agentState(deps, pane) {
  const done = deps.herdr(['agent', 'get', pane]);
  if (done.status !== 0) return { ok: false, status: null, error: (done.stderr || done.stdout).trim().slice(0, 200) };
  try {
    const agent = JSON.parse(done.stdout).result.agent;
    return { ok: true, status: agent.agent_status, agent: agent.agent };
  } catch (error) { return { ok: false, status: null, error: `unreadable reply: ${error.message}` }; }
}

function screen(deps, pane, lines = 40) {
  const done = deps.herdr(['agent', 'read', pane, '--source', 'visible', '--lines', String(lines)]);
  return done.status === 0 ? done.stdout : '';
}

const tail = (text, n) => String(text).split(/\r?\n/).filter(line => line.trim()).slice(-n).join('\n');

// ---- the run -------------------------------------------------------------------------------------------------------------------------------------
function run(argv, deps = realDeps()) {
  const parsed = parseArgs(argv);
  const errors = usageErrors(parsed);
  const refuse = (text, code = 2) => { deps.warn(`REVIEW ROUND REFUSED: ${text}`); return code; };
  if (errors.length) return refuse(`${errors.join('; ')}\nUsage: node docs/shared-harness/review-round.js ORDER REVIEWER-PANE ROUND --model MODEL --brief PATH --findings PATH --worktree PATH --expect-commit SHA [options] (see the header of the file)`);
  const [order, pane, roundText] = parsed.positional;
  const round = Number(roundText);
  const o = parsed.opts;
  const waitOnly = parsed.flags.has('wait-only');
  const model = o.model;
  const thinking = o.thinking || DEFAULTS.thinking;
  const provider = o.provider || DEFAULTS.provider;
  const maxMs = Number(o['max-minutes'] || DEFAULTS.maxMinutes) * 60000;
  const graceMs = Number(o['start-grace-seconds'] || DEFAULTS.startGraceSeconds) * 1000;
  const pollMs = Number(o['poll-seconds'] || DEFAULTS.pollSeconds) * 1000;
  const findings = path.resolve(o.findings);
  const worktree = path.resolve(o.worktree);
  const brief = path.resolve(o.brief);
  if (!fs.existsSync(brief) || !fs.statSync(brief).isFile()) return refuse(`--brief is not a file: ${brief}`);
  if (!fs.existsSync(path.dirname(findings))) return refuse(`the folder of --findings does not exist: ${path.dirname(findings)}`);

  let commit = null;
  let kept = null;
  if (!waitOnly) {
    // 1. the commit, before anything else: nothing is moved and no pane is touched when the branch head is not the expected commit
    const bad = checkCommit(worktree, o['expect-commit'], parsed.flags.has('allow-dirty'));
    if (bad) return refuse(bad);
    commit = git(worktree, ['rev-parse', 'HEAD']).stdout;
    // 2. the files, checked without a change (a refusal here touches nothing)
    const plan = planRoundFiles(findings, round);
    if (plan.error) return refuse(plan.error);
    // 3. the pane must be free
    const before = agentState(deps, pane);
    if (before.ok && before.status === 'working') return refuse(`the reviewer pane ${pane} is working: it is not started over (end it yourself, or use --wait-only to wait for it)`);
    // 4. the findings path is made free of old content (kept copy), so that no old verdict can be read
    applyRoundFiles(plan);
    kept = plan.kept;
    if (kept) deps.log(`round ${round}: the findings of round ${round - 1} are kept in ${kept}; ${findings} is free for the new reviewer`);
    // 5. a fresh session with the asked model
    if (before.ok && before.agent && before.status && before.status !== 'unknown') {
      deps.herdr(['agent', 'prompt', pane, '/quit']);
      let ended = false;
      for (let i = 0; i < 10 && !ended; i++) {
        deps.sleep(2000);
        const now = agentState(deps, pane);
        ended = !now.ok || !now.agent || now.agent !== 'pi' || now.status === 'unknown';
      }
      if (!ended) return refuse(`the old session of the pane ${pane} did not end after /quit: the new session is not started into it`, 6);
    }
    const command = `pi --provider ${provider} --model ${model} --thinking ${thinking}`;
    deps.log(`starting the reviewer in ${pane}: ${command}`);
    const started = deps.herdr(['pane', 'run', pane, command]);
    if (started.status !== 0) return refuse(`herdr could not run the command in the pane ${pane}: ${(started.stderr || started.stdout).trim().slice(0, 200)}`, 6);
    let footer = null;
    const startDeadline = deps.now() + 90000;
    while (deps.now() < startDeadline) {
      deps.sleep(3000);
      footer = parseFooter(screen(deps, pane, 30));
      if (footer) break;
    }
    if (!footer) return refuse(`the reviewer did not start: no footer of a pi session in the pane ${pane} within 90 s. No verdict (an earlier verdict is not read)`, 6);
    if (!sameModel(footer, model)) return refuse(`the pane ${pane} runs model ${footer.provider}/${footer.model}, not the asked model ${model}. The brief was NOT sent`, 6);
    if (footer.percent !== 0) return refuse(`the session in the pane ${pane} is not fresh (context ${footer.percent}%, not 0.0%). The brief was NOT sent`, 6);
    if (footer.thinking && footer.thinking !== thinking) return refuse(`the pane ${pane} shows thinking level ${footer.thinking}, not ${thinking}. The brief was NOT sent`, 6);
    deps.log(`REVIEWER MODEL verified in the pane footer: ${footer.provider}/${footer.model}${footer.thinking ? ` • ${footer.thinking}` : ''}, context ${footer.percent.toFixed(1)}%/${footer.window} (fresh session)`);
    const sent = deps.herdr(['agent', 'prompt', pane, buildPrompt({ order, round, brief, findings, worktree, commit, kept, report: o.report ? path.resolve(o.report) : null })]);
    if (sent.status !== 0) return refuse(`herdr could not send the brief to ${pane}: ${(sent.stderr || sent.stdout).trim().slice(0, 200)}`, 6);
    deps.log(`brief sent (round ${round}, commit ${commit.slice(0, 12)}); waiting: limit ${maxMs / 60000} min, poll ${pollMs / 1000} s`);
  } else {
    const footer = parseFooter(screen(deps, pane, 30));
    if (!footer) return refuse(`--wait-only: the pane ${pane} shows no pi session`, 6);
    if (!sameModel(footer, model)) return refuse(`--wait-only: the pane ${pane} runs model ${footer.provider}/${footer.model}, not ${model}`, 6);
    deps.log(`--wait-only: waiting for the session in ${pane} (model ${footer.provider}/${footer.model}${footer.thinking ? ` • ${footer.thinking}` : ''})`);
  }

  // ---- wait ----
  const started = deps.now();
  const limit = started + maxMs;
  let seenWorking = false;
  let calm = 0;
  let lost = 0;
  let last = 'no state read';
  while (true) {
    const state = agentState(deps, pane);
    if (!state.ok) {
      lost++;
      last = `state unreadable (${state.error})`;
      if (lost >= 3) return refuse(`the state of the pane ${pane} could not be read 3 times in a row (${state.error})`, 4);
    } else {
      lost = 0;
      last = state.status;
      if (state.status === 'blocked') {
        deps.warn(`REVIEW BLOCKED: the reviewer in ${pane} waits for input. Last lines of the pane:\n${tail(screen(deps, pane, 30), 8)}`);
        return 5;
      }
      if (state.status === 'working') { seenWorking = true; calm = 0; }
      else if (state.status === 'unknown') {
        lost++;
        if (lost >= 3) return refuse(`the pane ${pane} reports state unknown 3 times in a row`, 4);
      } else {
        calm++;
        const fileThere = fs.existsSync(findings);
        if ((seenWorking || fileThere || waitOnly) && calm >= 2) break;
        if (!seenWorking && !fileThere && !waitOnly && deps.now() - started > graceMs) {
          return refuse(`the reviewer in ${pane} never started working within ${graceMs / 1000} s after the brief and wrote no findings file. No verdict`, 6);
        }
      }
    }
    if (deps.now() >= limit) {
      const minutes = Math.round((deps.now() - started) / 60000);
      deps.log(`STILL RUNNING: the reviewer in ${pane} is still ${last} after ${minutes} min (limit ${maxMs / 60000} min). NO VERDICT yet. Wait on with: node docs/shared-harness/review-round.js ${order} ${pane} ${round} --wait-only --model ${model} --brief ${brief} --findings ${findings} --worktree ${worktree} --max-minutes ${DEFAULTS.maxMinutes}`);
      return 3;
    }
    deps.sleep(pollMs);
  }

  // ---- read the verdict ----
  const finalFooter = parseFooter(screen(deps, pane, 30));
  if (finalFooter && !sameModel(finalFooter, model)) return refuse(`the footer of the pane ${pane} now shows ${finalFooter.provider}/${finalFooter.model}, not ${model}: the review may be from another model. No verdict printed`, 7);
  if (!fs.existsSync(findings)) {
    deps.warn(`REVIEW NO FINDINGS: the reviewer in ${pane} stopped (state ${last}) and ${findings} does not exist. No verdict. Last lines of the pane:\n${tail(screen(deps, pane, 30), 8)}`);
    return 4;
  }
  const verdict = parseVerdict(fs.readFileSync(findings, 'utf8'));
  if (!verdict.ok) {
    deps.warn(`REVIEW NO VERDICT: ${verdict.reason} (${findings}). The file is not read as a result.`);
    return 4;
  }
  deps.log(`findings: ${findings} (${verdict.total} lines)`);
  deps.log(`reviewer model (pane footer): ${finalFooter ? `${finalFooter.provider}/${finalFooter.model}${finalFooter.thinking ? ` • ${finalFooter.thinking}` : ''}` : 'not readable'}`);
  if (verdict.matches > 1) deps.log(`NOTE: the file holds ${verdict.matches} verdict lines; the LAST one (line ${verdict.lineNo}) is used`);
  if (verdict.after) deps.log(`NOTE: ${verdict.after} non-empty line(s) follow the verdict line`);
  if (!verdict.counts) deps.log('NOTE: the verdict line has no counts C<n>/H<n>/M<n>/L<n>');
  if (verdict.verdict === 'ACCEPT' && verdict.counts && (verdict.counts.critical > 0 || verdict.counts.high > 0)) deps.log('WARNING: ACCEPT with a Critical or High finding: read the findings before you merge');
  deps.log(verdict.line);   // the LAST line of the output
  return 0;
}

if (require.main === module) process.exit(run(process.argv.slice(2)));

module.exports = { run, parseVerdict, parseFooter, parseArgs, usageErrors, keptPath, planRoundFiles, applyRoundFiles, buildPrompt, checkCommit, sameModel, realHerdr, DEFAULTS, VERDICT_LINE, FOOTER };
