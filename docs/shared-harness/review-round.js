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
                  --accept-existing   with --wait-only: read the findings file also when the pane was never seen working (it may hold an EARLIER round: you decide)
Pane checks (review 109, fixed, no allow list): before ANY input the run reads `herdr pane get` (three tries; a failure is a refusal, never "free") and refuses unless the pane is in
         the caller's workspace (HERDR_WORKSPACE_ID), is not the caller's own pane (HERDR_PANE_ID), holds no agent or a pi agent that is idle or done (not working, not blocked: a
         blocked pane has an open dialog; an agent that is not pi is never touched), and has the repository main folder or --worktree as its cwd. It prints what it checked.
Role check (work order 113, issue #72, review 109 round 2 L1): the pane must be EMPTY or hold a pi session that THIS script started. The script writes one record for each reviewer
         it starts (pane, session path from `pane get`, order, round, time) into `.review-round-panes.json` next to the findings file. A pi session that is idle or done but has no
         record with the same session path is refused: it may be the phone operator between two tasks, a builder, or a second reviewer (end it yourself with /quit, then the pane is
         empty). A pane with no agent must be a shell at its prompt: `herdr pane process-info` must show that the foreground process is the shell itself; a program in the
         foreground (it would get the `pi ...` line as input) or a failed read is a refusal. A first use therefore needs a pane that was emptied by hand.
Footer (review 109, M2): the model and the level must be in the footer in FULL. pi cuts the right side of the footer in a narrow pane with no mark: a cut text is `not readable`.
         At the start that refuses (the brief is withheld; the text says the minimum pane width). At the end a footer that is not readable prints the verdict line with `reviewer
         model NOT verified at the end` and exits 8. `(auto)` is never read as a provider. Use a reviewer pane of 100 columns or more.
Rounds:  round 1 says nothing about an earlier file. Round N (N above 1) names the KEPT copy of round N-1: the findings file of the previous round is moved to NAME-r<N-1>.md
         beside it (it is never overwritten or deleted: a different copy that is already there refuses the run). Round 1 refuses when a findings file already exists. Round N refuses
         when neither the findings file nor the kept copy of round N-1 exists. The findings path is free of old content before the reviewer starts, so an old verdict can never be printed.
Verdict: the LAST line that starts with `VERDICT: ACCEPT` or `VERDICT: REJECT` (quotes of an old verdict inside the text come earlier or start with `>`, a backtick or text, and do not count).
         A file without such a line is refused (exit 4). ACCEPT with a Critical or High count above 0 is flagged.
Exit:    0 a verdict was printed (the LAST line of the output is the verdict line)   2 refused before anything started (arguments, commit, files, pane busy)
         3 STILL RUNNING at the limit (no verdict)   4 the reviewer stopped without a findings file or without a verdict line   5 the reviewer pane is blocked (it waits for input)
         6 the reviewer did not start, or the model in the footer is not the model that was asked for (or not readable)   7 the footer at the end shows another model than asked
         8 a verdict line was printed but the model could NOT be verified at the end (footer not readable)
Herdr:   every call goes through herdr() (one function); tests replace it with a fake (test-review-round.js). Calls: `pane get`, `agent get`, `agent read`, `agent prompt` and `pane run`,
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
  env: process.env,
});

// ---- verdict ---------------------------------------------------------------------------------------------------------------------------------
// A verdict line starts the line (bold markers allowed). Blockquotes, code spans and text before the word do not count.
// After the word only a space, bold markers or the end of the line (the format line `ACCEPT|REJECT C<n>/...` of a brief is not a verdict: round 1 review, L3).
const VERDICT_LINE = /^\s*(?:\*\*)?VERDICT:\s*(ACCEPT|REJECT)(?=\s|\*|$)(.*?)(?:\*\*)?\s*$/;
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
// pi draws:  STATS  (padding)  [(provider) ]MODEL[ • LEVEL]    with STATS = `... 20.5%/1.0M (auto)`. `(auto)` is the auto-compaction mark, NEVER a provider. In a narrow pane pi
// drops `(provider)` first and then CUTS the right side with no mark (`claude-fa`, `• hig`); a stats part that is too wide is cut with `...`. A cut text is "not readable",
// never a different model: judgeFooter() accepts only the full model text and the full level. A level of `off` is drawn `• thinking off`.
const FOOTER_CONTEXT = /(?:^|\s)(\d+(?:\.\d+)?)%\/([\d.]+[KMkm])(?=\s|$)/;

// Only the last FOOTER_LINES non-empty lines are looked at (review 109 round 2, L2): the footer is at the bottom, and a line of the reviewer's own text that quotes a footer
// (a review of this script) must not be read as the footer when the real footer is cut.
const FOOTER_LINES = 4;
function parseFooter(screen) {
  const all = String(screen).split(/\r?\n/);
  const lines = all.filter(line => line.trim()).slice(-FOOTER_LINES);
  for (let i = lines.length - 1; i >= 0; i--) {
    const clean = lines[i].replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '').trimEnd();
    const m = FOOTER_CONTEXT.exec(clean);
    if (!m) continue;
    let tail = clean.slice(m.index + m[0].length).replace(/^\s*\(auto\)/, '').trim();
    let provider = null;
    const pm = /^\(([\w.-]+)\)\s+(.*)$/.exec(tail);
    if (pm && pm[1] !== 'auto') { provider = pm[1]; tail = pm[2]; }
    const mm = /^([^\s(]\S*)(.*)$/.exec(tail);
    const model = mm ? mm[1] : null;
    const bm = mm ? /^\s*[•·](.*)$/.exec(mm[2]) : null;
    const level = bm ? bm[1].trim().replace(/^thinking\b\s*/, '') : null;
    return { percent: Number(m[1]), window: m[2], provider, model, bullet: Boolean(bm), thinking: level, line: lines[i].trim() };
  }
  return null;
}

// { state: 'ok' | 'unreadable' | 'mismatch', reason }. The model must be the full asked text; a proper prefix of it is a cut (unreadable); anything else is another model.
// The level must be shown in full when a level was asked (a model without levels shows none: ask --thinking off for it). The provider is checked only when it is drawn.
function judgeFooter(footer, askedModel, askedThinking) {
  if (!footer || !footer.model) return { state: 'unreadable', reason: 'the footer shows no model text (the pane is too narrow, or no pi session is drawn)' };
  const bare = askedModel.split('/').pop();
  const askedProvider = askedModel.includes('/') ? askedModel.slice(0, askedModel.lastIndexOf('/')) : null;
  if (footer.model !== bare) {
    if (bare.startsWith(footer.model)) return { state: 'unreadable', reason: `the model text is cut (\`${footer.model}\`)` };
    return { state: 'mismatch', reason: `runs model ${footer.provider ? `${footer.provider}/` : ''}${footer.model}, not the asked model ${askedModel}` };
  }
  if (askedProvider && footer.provider && footer.provider !== askedProvider) return { state: 'mismatch', reason: `runs provider ${footer.provider}, not ${askedProvider}` };
  if (!footer.bullet) {
    if (askedThinking === 'off') return { state: 'ok', reason: 'no level drawn (a model without levels)' };
    return { state: 'unreadable', reason: `no thinking level is drawn (cut, or a model without levels: then ask --thinking off); ${askedThinking} cannot be verified` };
  }
  const level = footer.thinking;
  if (level === askedThinking) return { state: 'ok', reason: '' };
  if (level === '' || askedThinking.startsWith(level) || 'thinking'.startsWith(level)) return { state: 'unreadable', reason: `the thinking level is cut (\`${level}\`)` };
  return { state: 'mismatch', reason: `shows thinking level ${level}, not ${askedThinking}` };
}

// About the narrowest pane in which a USED session still shows the full model and level (the stats text of a used session is about 55 characters; pi drops (provider) first).
function minPaneWidth(model, thinking) {
  return 55 + 2 + model.split('/').pop().length + 3 + thinking.length + 2;
}

function describeFooter(footer) {
  return `${footer.provider ? `${footer.provider}/` : ''}${footer.model}${footer.bullet ? ` • ${footer.thinking}` : ''}`;
}

// ---- arguments ---------------------------------------------------------------------------------------------------------------------------------
const VALUE_OPTIONS = ['model', 'brief', 'findings', 'worktree', 'expect-commit', 'thinking', 'provider', 'report', 'max-minutes', 'start-grace-seconds', 'poll-seconds'];
const FLAG_OPTIONS = ['wait-only', 'allow-dirty', 'accept-existing'];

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
  parts.push('Rate by real-world impact. Never end a process by image name or by a pattern; do not change files other than the findings file.');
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

// `pane get` answers for every pane (also one with no agent): { pane_id, workspace_id, agent?, agent_status, cwd }. Three tries; a failure is a refusal, never "free".
function paneInfo(deps, pane) {
  let error = 'no answer';
  for (let attempt = 1; attempt <= 3; attempt++) {
    const done = deps.herdr(['pane', 'get', pane]);
    if (done.status === 0) {
      try {
        const info = JSON.parse(done.stdout).result.pane;
        if (info && info.pane_id) return { ok: true, pane: info };
        error = 'the reply holds no pane';
      } catch (e) { error = `unreadable reply: ${e.message}`; }
    } else error = (done.stderr || done.stdout).trim().slice(0, 200) || `exit ${done.status}`;
    if (attempt < 3) deps.sleep(1000);
  }
  return { ok: false, error };
}

const normPath = p => String(p || '').replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();

// The main folder of the repository of a worktree (the parent of the common git dir); null when git cannot say.
function mainFolderOf(worktree) {
  const done = git(worktree, ['rev-parse', '--path-format=absolute', '--git-common-dir']);
  return done.status === 0 && done.stdout ? path.dirname(path.resolve(done.stdout)) : null;
}

// ---- the record of the panes that this script started (work order 113, review 109 round 2 L1) ----------------------------------------------------
const STATE_NAME = '.review-round-panes.json';
const stateFileOf = findings => path.join(path.dirname(findings), STATE_NAME);
const paneKey = pane => String(pane).toLowerCase();

function readPaneState(file) {
  try {
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    return data && typeof data === 'object' && !Array.isArray(data) ? data : {};
  } catch (_) { return {}; }
}

function writePaneState(file, pane, record) {
  const data = readPaneState(file);
  data[paneKey(pane)] = record;
  const part = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(part, `${JSON.stringify(data, null, 1)}\n`);
  fs.renameSync(part, file);
}

const sessionOf = info => (info && info.agent_session && info.agent_session.value ? String(info.agent_session.value) : null);

// A pane with no agent is "a plain shell at its prompt" only when herdr says that the foreground process IS the shell. Returns null (ok) or a reason.
function shellNotIdle(deps, pane) {
  const done = deps.herdr(['pane', 'process-info', '--pane', pane]);
  if (done.status !== 0) return `\`herdr pane process-info ${pane}\` failed (${(done.stderr || done.stdout).trim().slice(0, 120) || `exit ${done.status}`}): the pane is not taken as a free shell`;
  let info;
  try { info = JSON.parse(done.stdout).result.process_info; } catch (error) { return `\`pane process-info\` gave an unreadable reply (${error.message})`; }
  const running = info && Array.isArray(info.foreground_processes) ? info.foreground_processes : null;
  if (!running || !running.length || info.shell_pid === undefined || info.shell_pid === null) return '`pane process-info` shows no shell and no foreground process: the pane is not taken as a free shell';
  const other = running.filter(p => String(p.pid) !== String(info.shell_pid));
  if (other.length) return `a program runs in the foreground of the pane (${other.slice(0, 3).map(p => p.name || p.argv0 || p.pid).join(', ')}): the \`pi\` line would go into its input`;
  return null;
}

// Fixed checks before ANY input to a pane (review 109, M1). Returns { error, lines }. `input` false (--wait-only): only the identity checks, nothing is sent.
function checkPane(deps, pane, { worktree, input, stateFile }) {
  const env = deps.env || process.env;
  const lines = [];
  const myWorkspace = env.HERDR_WORKSPACE_ID;
  const myPane = env.HERDR_PANE_ID;
  if (!myWorkspace || !myPane) return { error: 'HERDR_WORKSPACE_ID and HERDR_PANE_ID are not set: run this from a pane of Herdr, so that the workspace and your own pane can be checked. Nothing was sent' };
  if (String(pane).toLowerCase() === String(myPane).toLowerCase()) return { error: `${pane} is YOUR OWN pane (HERDR_PANE_ID). Nothing was sent` };
  lines.push(`not the caller's own pane (${myPane})`);
  const got = paneInfo(deps, pane);
  if (!got.ok) return { error: `\`herdr pane get ${pane}\` failed 3 times (${got.error}): the pane is not used as a free pane. Nothing was sent` };
  const info = got.pane;
  if (String(info.pane_id).toLowerCase() !== String(pane).toLowerCase()) return { error: `herdr answered for the pane ${info.pane_id}, not ${pane}. Nothing was sent` };
  if (info.workspace_id !== myWorkspace) return { error: `the pane ${pane} is in the workspace ${info.workspace_id}, the caller is in ${myWorkspace}. Nothing was sent` };
  lines.push(`workspace ${info.workspace_id} = the caller's workspace`);
  if (!input) return { lines, info };
  if (info.agent && info.agent !== 'pi') return { error: `the pane ${pane} holds an agent that is not pi (${info.agent}): its session is never ended or typed into. Nothing was sent` };
  if (info.agent === 'pi') {
    if (info.agent_status === 'working') return { error: `the reviewer pane ${pane} is working: it is not started over (end it yourself, or use --wait-only to wait for it). Nothing was sent` };
    if (info.agent_status === 'blocked') return { error: `the pane ${pane} is blocked (a dialog is open: text typed now would go into it). Nothing was sent` };
    if (info.agent_status !== 'idle' && info.agent_status !== 'done') return { error: `the pi session in the pane ${pane} is in the state ${info.agent_status}, not idle or done. Nothing was sent` };
    lines.push(`agent pi, state ${info.agent_status}`);
    // work order 113: only a session that this script started may be ended and used again (not the operator, a builder or another reviewer in the same folder)
    const record = stateFile ? readPaneState(stateFile)[paneKey(pane)] : null;
    const session = sessionOf(info);
    if (!record || !record.session || !session || record.session !== session) {
      return { error: `the pi session in the pane ${pane} was not started by review-round.js (${!session ? 'herdr shows no session path for it' : !record ? `no record of this pane in ${stateFile}` : 'the session differs from the recorded one'}): it may be the phone operator, a builder or another reviewer. It is never ended by this script. End it yourself (/quit in that pane) so that the pane is empty, then run again. Nothing was sent` };
    }
    lines.push(`the session was started by this script (order ${record.order}, round ${record.round}, ${record.started})`);
  } else {
    const busy = shellNotIdle(deps, pane);
    if (busy) return { error: `the pane ${pane} holds no agent, and ${busy}. Nothing was sent` };
    lines.push('no agent in the pane; the foreground process is the shell itself (process-info)');
  }
  const allowed = [worktree, mainFolderOf(worktree)].filter(Boolean).map(normPath);
  if (!allowed.includes(normPath(info.cwd))) return { error: `the cwd of the pane ${pane} is ${info.cwd}, not the repository main folder or the --worktree (${allowed.join(' or ')}): pi would not load the project instructions there, and the pane may belong to something else. Nothing was sent` };
  lines.push(`cwd ${info.cwd} = ${normPath(info.cwd) === normPath(worktree) ? '--worktree' : 'the repository main folder'}`);
  return { lines, info };
}

function shellQuote(p) { return `'${String(p).replace(/\\/g, '/').replace(/'/g, "'\\''")}'`; }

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
    // 3. the pane: fixed checks before ANY input (workspace, own pane, agent, state, cwd; a failed read is a refusal)
    const checked = checkPane(deps, pane, { worktree, input: true, stateFile: stateFileOf(findings) });
    if (checked.error) return refuse(checked.error);
    deps.log(`pane checks passed for ${pane}: ${checked.lines.join('; ')}`);
    const before = checked.info;
    // 4. the findings path is made free of old content (kept copy), so that no old verdict can be read
    applyRoundFiles(plan);
    kept = plan.kept;
    if (kept) deps.log(`round ${round}: the findings of round ${round - 1} are kept in ${kept}; ${findings} is free for the new reviewer`);
    const untracked = git(worktree, ['status', '--porcelain', '--untracked-files=normal']).stdout.split('\n').filter(line => line.startsWith('??'));
    if (untracked.length) deps.log(`NOTE: ${untracked.length} untracked file(s) in the worktree are NOT in the commit (the reviewer can read them): ${untracked.slice(0, 5).map(line => line.slice(3)).join(', ')}`);
    // 5. a fresh session with the asked model
    if (before.agent === 'pi') {
      deps.herdr(['agent', 'prompt', pane, '/quit']);
      let ended = false;
      for (let i = 0; i < 10 && !ended; i++) {
        deps.sleep(2000);
        const now = paneInfo(deps, pane);
        ended = now.ok && !now.pane.agent;
      }
      if (!ended) return refuse(`the old session of the pane ${pane} did not end after /quit (or the pane could not be read): the new session is not started into it`, 6);
    }
    const command = `pi --provider ${provider} --model ${model} --thinking ${thinking}`;
    deps.log(`starting the reviewer in ${pane}: ${command}`);
    const started = deps.herdr(['pane', 'run', pane, command]);
    if (started.status !== 0) return refuse(`herdr could not run the command in the pane ${pane}: ${(started.stderr || started.stdout).trim().slice(0, 200)}`, 6);
    let footer = null;
    let judged = null;
    const startDeadline = deps.now() + 90000;
    while (deps.now() < startDeadline) {
      deps.sleep(3000);
      footer = parseFooter(screen(deps, pane, 30));
      judged = judgeFooter(footer, model, thinking);
      if (judged.state === 'ok' && footer.percent === 0) break;
      judged = judged.state === 'ok' ? { state: 'stale', reason: `the session is not fresh (context ${footer.percent}%, not 0.0%)` } : judged;
    }
    if (!footer) return refuse(`the reviewer did not start: no footer of a pi session in the pane ${pane} within 90 s. No verdict (an earlier verdict is not read)`, 6);
    // a footer means that the script's own pi session runs: record it BEFORE the footer verdicts, so that a refusal below (exit 6) leaves a known session (review 113 round 1, Low)
    const fresh = paneInfo(deps, pane);
    const newSession = fresh.ok ? sessionOf(fresh.pane) : null;
    if (!newSession) deps.log(`NOTE: herdr shows no session path for the new session in ${pane}: it is recorded without one, so the next run refuses this pane until you end its session yourself`);
    writePaneState(stateFileOf(findings), pane, { session: newSession, order, round, started: new Date().toISOString(), model, thinking });
    if (judged.state === 'unreadable') return refuse(`the footer of the pane ${pane} is not readable enough to verify the model and the level (${judged.reason}; line: ${footer.line}). The brief was NOT sent. Make the pane at least ${minPaneWidth(model, thinking)} columns wide and run again`, 6);
    if (judged.state === 'mismatch') return refuse(`the pane ${pane} ${judged.reason}. The brief was NOT sent`, 6);
    if (judged.state === 'stale') return refuse(`the pane ${pane}: ${judged.reason}. The brief was NOT sent`, 6);
    deps.log(`REVIEWER MODEL verified in the pane footer: ${describeFooter(footer)}${footer.provider ? '' : ' (provider not drawn in this width)'}, context ${footer.percent.toFixed(1)}%/${footer.window} (fresh session)`);
    const sent = deps.herdr(['agent', 'prompt', pane, buildPrompt({ order, round, brief, findings, worktree, commit, kept, report: o.report ? path.resolve(o.report) : null })]);
    if (sent.status !== 0) return refuse(`herdr could not send the brief to ${pane}: ${(sent.stderr || sent.stdout).trim().slice(0, 200)}`, 6);
    deps.log(`brief sent (round ${round}, commit ${commit.slice(0, 12)}); waiting: limit ${maxMs / 60000} min, poll ${pollMs / 1000} s`);
  } else {
    const checked = checkPane(deps, pane, { worktree, input: false });
    if (checked.error) return refuse(`--wait-only: ${checked.error}`);
    deps.log(`pane checks passed for ${pane} (nothing is sent in --wait-only): ${checked.lines.join('; ')}`);
    const footer = parseFooter(screen(deps, pane, 30));
    const judged = judgeFooter(footer, model, thinking);
    if (judged.state !== 'ok') return refuse(`--wait-only: the pane ${pane} ${judged.state === 'mismatch' ? judged.reason : `is not readable enough to verify the model (${judged.reason}); make it at least ${minPaneWidth(model, thinking)} columns wide`}`, 6);
    deps.log(`--wait-only: waiting for the session in ${pane} (model ${describeFooter(footer)})`);
  }

  // ---- wait ----
  const started = deps.now();
  const limit = started + maxMs;
  let seenWorking = false;
  let calm = 0;
  let lost = 0;
  let unknownRuns = 0;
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
      if (state.status !== 'unknown') unknownRuns = 0;
      if (state.status === 'blocked') {
        deps.warn(`REVIEW BLOCKED: the reviewer in ${pane} waits for input. Last lines of the pane:\n${tail(screen(deps, pane, 30), 8)}`);
        return 5;
      }
      if (state.status === 'working') { seenWorking = true; calm = 0; }
      else if (state.status === 'unknown') {
        unknownRuns++;   // review 109 L1: its own counter (the reset above used to clear it every time)
        if (unknownRuns >= 3) return refuse(`the pane ${pane} reports state unknown 3 times in a row`, 4);
      } else {
        calm++;
        const fileThere = fs.existsSync(findings);
        if ((seenWorking || fileThere || waitOnly) && calm >= 2) break;   // waitOnly: judged below (L2)
        if (!seenWorking && !fileThere && !waitOnly && deps.now() - started > graceMs) {
          return refuse(`the reviewer in ${pane} never started working within ${graceMs / 1000} s after the brief and wrote no findings file. No verdict`, 6);
        }
      }
    }
    if (deps.now() >= limit) {
      const minutes = Math.round((deps.now() - started) / 60000);
      deps.log(`STILL RUNNING: the reviewer in ${pane} is still ${last} after ${minutes} min (limit ${maxMs / 60000} min). NO VERDICT yet. Wait on with: node docs/shared-harness/review-round.js ${order} ${pane} ${round} --wait-only --model ${model} --brief ${shellQuote(brief)} --findings ${shellQuote(findings)} --worktree ${shellQuote(worktree)} --max-minutes ${DEFAULTS.maxMinutes}`);
      return 3;
    }
    deps.sleep(pollMs);
  }

  // ---- read the verdict ----
  const finalFooter = parseFooter(screen(deps, pane, 30));
  const finalJudged = judgeFooter(finalFooter, model, thinking);
  if (finalJudged.state === 'mismatch') return refuse(`the footer of the pane ${pane} now ${finalJudged.reason}: the review may be from another model. No verdict printed`, 7);
  // L2: --wait-only reads the file as it stands; a pane that was never seen working may only hold the result of an EARLIER round
  if (waitOnly && !seenWorking && fs.existsSync(findings) && !parsed.flags.has('accept-existing')) {
    const when = new Date(fs.statSync(findings).mtimeMs).toISOString();
    deps.warn(`REVIEW NOT READ: --wait-only did not see the pane ${pane} working, and ${findings} exists (written ${when}). It may be the result of an earlier round. Read the file yourself; if it is this round's result, run again with --accept-existing`);
    return 4;
  }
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
  deps.log(`reviewer model (pane footer): ${finalJudged.state === 'ok' ? describeFooter(finalFooter) : `NOT VERIFIED (${finalJudged.reason})`}`);
  if (verdict.matches > 1) deps.log(`NOTE: the file holds ${verdict.matches} verdict lines; the LAST one (line ${verdict.lineNo}) is used`);
  if (verdict.after) deps.log(`NOTE: ${verdict.after} non-empty line(s) follow the verdict line`);
  if (!verdict.counts) deps.log('NOTE: the verdict line has no counts C<n>/H<n>/M<n>/L<n>');
  if (verdict.verdict === 'ACCEPT' && verdict.counts && (verdict.counts.critical > 0 || verdict.counts.high > 0)) deps.log('WARNING: ACCEPT with a Critical or High finding: read the findings before you merge');
  if (finalJudged.state !== 'ok') {
    // M2: a footer that is cut says nothing about the model: the verdict is printed, but never as verified
    deps.warn(`reviewer model NOT verified at the end (footer not readable: ${finalJudged.reason}). The result below is NOT checked against the asked model ${model}; the pane must be at least ${minPaneWidth(model, thinking)} columns wide for that. Exit 8`);
    deps.log(verdict.line);
    return 8;
  }
  deps.log(verdict.line);   // the LAST line of the output
  return 0;
}

if (require.main === module) process.exit(run(process.argv.slice(2)));

module.exports = { run, parseVerdict, parseFooter, stateFileOf, readPaneState, shellNotIdle, FOOTER_LINES, judgeFooter, minPaneWidth, checkPane, paneInfo, shellQuote, parseArgs, usageErrors, keptPath, planRoundFiles, applyRoundFiles, buildPrompt, checkCommit, realHerdr, DEFAULTS, VERDICT_LINE };
