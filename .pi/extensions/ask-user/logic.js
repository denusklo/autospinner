// Pure logic of the ask_user tool (no pi, no TUI): parameter checks, command lines, answer mapping, result text.
// Tested by test-logic.js. CommonJS so that both pi (jiti) and plain node load it.
'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

// Shared by index.ts, logic.js and form.js: after /reload, pi may keep an older logic.js or form.js in its module cache.
// index.ts loads both fresh and compares this number with its own; a difference means "restart pi".
const VERSION = 8;

const FROZEN_LEVELS = ['level 1', 'level 2', 'level 3', 'not sure'];
const RACES = ['神族', '魔族', '人類', '獸類', '龍類', '妖精類', '機械族', 'not sure'];
const SCRIPT = 'phone/tools/pane_answer.py';
const SHEET_SCRIPT = 'phone/tools/state_examples.py';
const CELL = /^[0-5],[0-4]$/;
const MAX_OPTIONS = 8;
const MAX_TEXT = 3000;
const SERIAL = /^[A-Za-z0-9][A-Za-z0-9._:\-]{0,63}$/;   // a device serial (R58M12ABCDE, emulator-5554, 192.168.1.5:5555)

/** Validate the tool parameters. Returns { ok: true, kind, cell } or { ok: false, error }. */
function validateParams(params, cwd, exists = fs.existsSync) {
  const p = params || {};
  if (typeof p.cell === 'string' && p.cell.trim().toLowerCase() === 'confirm') return { ok: true, kind: 'confirm' };   // work order 76: no frame needed
  if (p.enemy_skill !== undefined && (typeof p.enemy_skill !== 'string' || p.enemy_skill.length > MAX_TEXT)) return { ok: false, error: `enemy_skill must be text of at most ${MAX_TEXT} characters.` };
  const enemySkill = typeof p.enemy_skill === 'string' ? p.enemy_skill.trim() : '';
  // Work order 79: the serial of the device that gets the input decides the device class (emulator, fake, phone) and so the judge mode. None = a phone.
  if (p.serial !== undefined && (typeof p.serial !== 'string' || (p.serial.trim() !== '' && !SERIAL.test(p.serial.trim())))) return { ok: false, error: 'serial must be a device serial such as emulator-5554 (letters, digits, . _ : -).' };
  const serial = typeof p.serial === 'string' ? p.serial.trim() : '';
  if (typeof p.frame !== 'string' || !p.frame.trim()) return { ok: false, error: 'frame must be the path of a saved PNG.' };
  const frame = path.resolve(cwd, p.frame.replace(/^@/, ''));
  if (path.extname(frame).toLowerCase() !== '.png') return { ok: false, error: 'frame must be a .png file.' };
  if (!exists(frame)) return { ok: false, error: `frame not found: ${frame}` };
  const cell = typeof p.cell === 'string' ? p.cell.trim().toLowerCase() : '';
  const question = typeof p.question === 'string' ? p.question.trim() : '';
  if (question.length > MAX_TEXT) return { ok: false, error: `question is longer than ${MAX_TEXT} characters.` };
  let options = [];
  if (p.options !== undefined) {
    if (!Array.isArray(p.options) || p.options.some((o) => typeof o !== 'string' || !o.trim() || o.length > 200)) {
      return { ok: false, error: 'options must be a list of non-empty strings (200 characters at most).' };
    }
    options = p.options.map((o) => o.trim());
    if (options.length > MAX_OPTIONS) return { ok: false, error: `give at most ${MAX_OPTIONS} options.` };
    if (new Set(options).size !== options.length) return { ok: false, error: 'options must be distinct.' };
  }
  if (cell === 'decision') {
    if (!question) return { ok: false, error: 'a decision needs a question text.' };
    return { ok: true, kind: 'decision', frame, question, options, enemySkill, ...(serial ? { serial } : {}) };
  }
  if (!CELL.test(cell)) return { ok: false, error: "cell must be 'col,row' (col 0-5, row 0-4) or 'decision'." };
  if (options.length && !question) return { ok: false, error: 'options need a question text. A rune question without one uses the fixed type, state and handling lists.' };
  return { ok: true, kind: question ? 'cell-question' : 'rune', frame, cell, question, options, enemySkill, ...(serial ? { serial } : {}) };
}

/** Command line (after the python executable) of `pane_answer.py prepare`. */
function prepareArgs(v, extra = []) {
  const base = [SCRIPT, 'prepare', v.frame];
  const tail = v.kind === 'decision' ? ['--decision', '--question', v.question] : ['--cell', v.cell, ...(v.question ? ['--question', v.question] : [])];
  return [...base, ...tail, ...extra];
}

function saveArgs(payloadFile, extra = []) {
  return [SCRIPT, 'save', '--payload', payloadFile, ...extra];
}

/** Command line (after the python executable) that builds the contact sheet PNG of all types and states. */
function sheetArgs(file, review) {
  return [SHEET_SCRIPT, '--sheet', file, ...(review ? ['--review', review] : [])];
}

/** Map what the user entered in the pane to the JSON payload of `pane_answer.py save`. */
function buildPayload(prepared, form) {
  const key = prepared.key;
  const remarks = String(form.remarks || '').trim();
  if (remarks.length > 1500) throw new Error('Keep remarks under 1,500 characters.');
  if (prepared.question) {
    const answer = String(form.answer || '').trim();
    if (!answer) throw new Error('Give an answer to the question.');
    if (answer.length > MAX_TEXT) throw new Error(`Keep the answer under ${MAX_TEXT} characters.`);
    return { key, answer, remarks };
  }
  if (prepared.kind === 'portraits') return { key, name: String(form.name || '').trim(), remarks };
  if (!prepared.bases.includes(form.base)) throw new Error('Choose a rune type.');
  if (!prepared.handling.includes(form.handling)) throw new Error('Choose a handling rule.');
  let states = prepared.states.filter((s) => (form.states || []).includes(s)); // keep the review order, drop unknowns
  if (!states.length) throw new Error('Select at least one rune state (normal if nothing special).');
  if (states.length > 1) states = states.filter((s) => s !== 'normal');         // "normal" means no state
  // A question-mark rune (hidden) hides its type: the type is unknown. Black and white (monochrome) keeps the chosen type.
  const base = states.includes('hidden') && prepared.bases.includes('unknown') ? 'unknown' : form.base;
  const payload = { key, base, states, handling: form.handling, remarks };
  // Optional details (stored with the answer, never part of the training class): frozen level and race.
  const wanted = form.extra && typeof form.extra === 'object' ? form.extra : {};
  const extra = {};
  if (states.includes('frozen') && wanted.frozen_level !== undefined) {
    if (!FROZEN_LEVELS.includes(wanted.frozen_level)) throw new Error('Choose level 1, 2, 3 or not sure for frozen.');
    extra.frozen_level = wanted.frozen_level;
  }
  if (states.includes('race_mark') && wanted.race !== undefined) {
    if (!RACES.includes(wanted.race)) throw new Error('Choose one of the listed races or not sure.');
    extra.race = wanted.race;
  }
  if (Object.keys(extra).length) payload.extra = extra;
  if (states.includes('new')) {
    const name = String(form.new_state || '').trim();
    if (!name || name.includes(';')) throw new Error('Give the new state a name without a semicolon.');
    if (prepared.states.includes(name)) throw new Error(`"${name}" is already in the state list: tick it there instead of using "new".`);
    payload.new_state = name;
  }
  return payload;
}

/**
 * Work order 86 (review 84, Medium): what will happen to the answer BEFORE it is stored. The same rule as phone/tools/review_queue.py state_hold: a state of the list is known; a NEW
 * state name (typed under `new`) trains only when it is a plain identifier (letters, digits, underscore) AND the handling is a known one (not `unknown`). Otherwise the answer is
 * stored but HELD: not trained, not shown as a state example, opens no rule of the gate. Returns '' when nothing is held, else the reason (starts with `held:`).
 * @param {{states?: string[], handling?: string[]}} prepared  the lists of the question
 * @param {{states?: string[], new_state?: string, handling?: string}} form  what the user entered
 */
function holdNote(prepared, form) {
  const ticked = Array.isArray(form && form.states) ? form.states : [];
  if (!ticked.includes('new')) return '';
  const name = String((form && form.new_state) || '').trim();
  if (!name || name.includes(';')) return '';                  // buildPayload refuses these with its own words
  const known = Array.isArray(prepared && prepared.states) ? prepared.states : [];
  if (known.includes(name)) return '';
  if (!/^[A-Za-z0-9_]+$/.test(name)) return `held: needs a state name (letters, digits and underscore only, not ${JSON.stringify(name.slice(0, 60))})`;
  if (!form.handling || form.handling === 'unknown') return `held: the new state '${name}' needs a known handling (not unknown)`;
  return '';
}

/** Text the agent receives after a stored answer. */
function resultText(saved) {
  const a = saved.answer;
  const lines = [];
  if (a.question) lines.push(`User answered the question: ${a.answer}`);
  else if (a.kind === 'portraits') lines.push(`User named the card: ${a.label}`);
  else lines.push(`User answered: type=${a.base}; states=${(a.states || []).join(', ') || '-'}; handling=${a.handling}`);
  if (a.remarks) lines.push(`Remarks: ${a.remarks}`);
  for (const note of Array.isArray(saved.notes) ? saved.notes : []) lines.push(`Note: ${note}.`);
  lines.push(`Stored as a user answer (review item ${a.id.slice(0, 12)}).`);
  if (saved.hold) lines.push(`HELD, not trained: ${saved.hold}. The answer is stored with the user's words; it is no training class, no state example and no rule of the gate until a valid answer replaces it.`);
  if (saved.learn_error) lines.push(`Answer stored; learning failed: ${saved.learn_error}`);
  if (saved.after_error) lines.push(`Answer stored; a later step failed: ${saved.after_error}`);
  if (saved.learn) lines.push(`Learning: ${saved.learn.summary.split('\n').join(' | ')}`);
  return lines.join('\n');
}

/** One line for the user in the pane after a submit: what was stored and what the classifier did. */
function receiptText(saved) {
  const a = (saved && saved.answer) || {};
  const what = a.question ? `answer "${String(a.answer).slice(0, 60)}"`
    : a.kind === 'portraits' ? `card name "${a.label}"`
      : `type=${a.base}; states=${(a.states || []).join(',') || '-'}; handling=${a.handling}`;
  const parts = [`Stored ${what} (item ${String(a.id || '').slice(0, 12)})`];
  if (saved && saved.replaced) parts.push('replaced the earlier answer');
  if (saved && saved.hold_lifted) parts.push('learn hold lifted');
  if (saved && saved.hold) parts.push(`HELD, not trained (${String(saved.hold).replace(/^held: /, '')})`);
  const learn = saved && saved.learn;
  if (!learn) parts.push(saved && saved.learn_error ? `classifier: learn step failed (${String(saved.learn_error).slice(0, 80)})` : 'classifier: learn step did not run');
  else if (a.question) parts.push('classifier: a decision is not training data');
  else {
    const fits = Array.isArray(learn.fits) ? learn.fits : [];
    const fit = fits.map((f) => (f.running ? `${f.kind} refit still running` : f.error ? `${f.kind}: no new model` : f.promoted ? `${f.kind} refitted and promoted` : `${f.kind} refitted, not promoted`));
    const note = [];
    if (learn.imported) note.push(`${learn.imported} imported`);
    if (learn.refused && Object.keys(learn.refused).length) note.push('answer refused');
    if (Array.isArray(learn.conflicts) && learn.conflicts.length) note.push('CONFLICT, not trained on');
    parts.push('classifier: ' + [...note, ...(fit.length ? fit : ['not refitted'])].join(', '));
  }
  return parts.join('; ') + '.';
}

/**
 * Save the form values and report. The save is the point of no return: whatever fails AFTER a successful save (the
 * receipt, the notification) says "answer stored; receipt failed", never "not stored" (a stale module after /reload
 * once made receiptText fail while the answer was stored and trained).
 * deps: { run(args) -> saved json (throws when the save fails), notify(text, level), receipt?, result? }.
 */
async function storeAnswer(deps, prepared, form, extra, sandbox, sandboxNote) {
  const note = sandboxNote ? `${sandboxNote}
` : '';
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'ask-user-'));
  let saved;
  try {
    const file = path.join(directory, 'payload.json');
    fs.writeFileSync(file, JSON.stringify(buildPayload(prepared, form)), 'utf8');
    saved = await deps.run(saveArgs(file, extra));
  } catch (error) {
    const message = `Error: the answer was not stored: ${error && error.message ? error.message : error}`;
    return { content: [{ type: 'text', text: message }], details: { error: message }, isError: true };
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
  const details = sandbox ? { ...saved, sandbox: sandbox.datasets } : saved;
  let text;
  try { text = (deps.result || resultText)(saved); } catch (_) { text = 'Answer stored (the details could not be read).'; }
  try {
    const receipt = (deps.receipt || receiptText)(saved);
    deps.notify(receipt, 'info');                                   // a one-line receipt in the pane
    text = `${text}
${receipt}`;
  } catch (error) {
    text = `${text}
Answer stored; receipt failed: ${error && error.message ? error.message : error}`;
    return { content: [{ type: 'text', text: `${note}${text}` }], details: { ...details, receiptError: String(error && error.message || error) } };
  }
  return { content: [{ type: 'text', text: `${note}${text}` }], details };
}

// ---- Judge (work order 76) -------------------------------------------------------------------------------------------------
// A judge model answers a rune question first; the user confirms later. ASK_USER_JUDGE = off | first | after:SECONDS (default off).
// A judge answer is PROVISIONAL: stored apart from the user's answers (judge_store.py), never trains, never an exemplar.

/** Parse ASK_USER_JUDGE. Returns { kind: 'off' | 'first' | 'after', seconds, warning? }. A value that is not valid means off (no judge) with a warning. */
function judgeMode(text) {
  const value = String(text === undefined || text === null ? '' : text).trim().toLowerCase();
  if (value === '' || value === 'off') return { kind: 'off', seconds: 0 };
  if (value === 'first') return { kind: 'first', seconds: 0 };
  const match = /^after:(\d+(?:\.\d+)?)$/.exec(value);
  if (match && Number(match[1]) > 0 && Number(match[1]) <= 86400) return { kind: 'after', seconds: Number(match[1]) };
  return { kind: 'off', seconds: 0, warning: `ASK_USER_JUDGE must be off, first or after:SECONDS (above 0, at most 86400), not "${value}": the judge stays off.` };
}

/** True when the judge may answer this question: a plain rune question (no free text), never a decision, a card or a cell question with a text. */
function judgeable(checked, prepared) {
  return Boolean(checked && checked.kind === 'rune' && prepared && prepared.kind === 'cells' && !prepared.question);
}

/** Command line of `pane_answer.py judge`. options.serial: the device that gets the input (it decides whether the answer counts). */
function judgeArgs(key, extra = [], options = {}) {
  const args = [SCRIPT, 'judge', '--key', key, ...extra];
  if (options.model) args.push('--model', options.model);
  if (options.serial) args.push('--serial', options.serial);
  if (options.enemySkill) args.push('--enemy-skill', options.enemySkill);
  return args;
}

/** Command line of `pane_answer.py judge-mode` (work order 79): the judge mode in force for the device that gets the input. judge_policy.py decides it:
 *  the environment variable ASK_USER_JUDGE of the pi PROCESS (the python child inherits it) overrides the policy file per device class. */
function modeArgs(serial) {
  return [SCRIPT, 'judge-mode', ...(serial ? ['--serial', serial] : [])];
}

/** The answer of `judge-mode` as judgeMode() returns it, plus the line for the footer. A broken answer means off (the user answers). */
function modeFromInfo(info) {
  if (!info || typeof info !== 'object' || typeof info.text !== 'string') return { kind: 'off', seconds: 0, line: 'Judge mode: off (the mode could not be read: the user answers)', source: 'error', warning: 'the judge mode could not be read' };
  const mode = judgeMode(info.text);
  const line = typeof info.line === 'string' && info.line ? info.line : `Judge mode: ${mode.kind}`;
  return { ...mode, line, source: info.source || '', deviceClass: info.device_class || '', ...(info.warning && !mode.warning ? { warning: String(info.warning) } : {}) };
}

/** The line at the bottom of the form: which judge mode is in force and why (work order 79). Empty for a question that is never judged. */
function footerLine(mode, judged, afterWrong) {
  if (afterWrong) return 'Judge mode: off for this question (you called the judge answer wrong: you answer now)';
  if (!judged) return '';
  const when = mode.kind === 'first' ? ' The judge answers first; you see this form only when its answer does not count on this device.'
    : mode.kind === 'after' ? ` The judge answers when nobody touches this form for ${mode.seconds} s.` : '';
  return `${mode.line}.${when}`;
}

function pendingArgs(extra = []) {
  return [SCRIPT, 'pending', ...extra];
}

/** Command line of `pane_answer.py confirm`. STAMP is the time of the judge record that the user saw (a changed record is refused); the
 *  channel `pane` says that the user confirmed in the pi pane. */
function confirmArgs(key, verdict, extra = [], stamp = '') {
  if (!['correct', 'wrong', 'skip'].includes(verdict)) throw new Error('verdict must be correct, wrong or skip');
  if (verdict !== 'skip' && !stamp) throw new Error('a verdict needs the stamp of the judge answer that the user saw');
  return [SCRIPT, 'confirm', '--key', key, '--verdict', verdict, ...(verdict === 'skip' ? [] : ['--stamp', stamp]), ...(verdict === 'correct' ? ['--channel', 'pane'] : []), ...extra];
}

/**
 * An idle timer for after:N. start() arms it; touch() (any key of the user) or stop() disarms it for good: a user who types is there, so the
 * judge never takes the question from a half-filled form. fire() runs once, only when no key came in `ms` milliseconds.
 */
function idleTimer(ms, fire, timers = { setTimeout, clearTimeout }) {
  let handle = null;
  let stopped = false;
  const stop = () => { stopped = true; if (handle !== null) { timers.clearTimeout(handle); handle = null; } };
  return {
    start() { if (!stopped && ms > 0 && handle === null) handle = timers.setTimeout(() => { handle = null; if (!stopped) { stopped = true; fire(); } }, ms); },
    touch: stop,
    stop,
    get armed() { return handle !== null; },
  };
}

/** The component with a key watcher: every key press goes to idle.touch() before the component sees it. */
function watchKeys(component, idle) {
  return { ...component, handleInput(data) { idle.touch(); return component.handleInput(data); } };
}

/** What the agent reads after a judge answer. It says plainly that this is NOT a user answer. */
function judgeText(result, mode) {
  const a = result.answer || {};
  const policy = result.policy || {};
  const modeInfo = mode || result.mode;
  const lines = [
    `PROVISIONAL answer of the judge model ${result.model} (NOT a user answer, NOT confirmed by the user): type=${a.base}; states=${(a.states || []).join(', ') || '-'}; handling=${a.handling}; confidence ${Number(a.confidence).toFixed(2)}.`,
    `Reason: ${a.reason}`,
    `The judge was told: ${result.enemy_skill || (result.answer && result.answer.enemy_skill) || 'only the pictures and the fixed rules (no enemy skill text)'}`,
    `Stored as provisional (review item ${String(result.key).slice(0, 12)}). It does not train the classifier. The user confirms it later (ask_user with cell 'confirm'). Do not tell the user that they answered.`,
  ];
  if (modeInfo && modeInfo.line) lines.push(`${modeInfo.line}.`);
  // Work order 148 round 2 (review 148, M3): `counts` is the verdict of judge_store.decide, which asks the mark guard too. It is a verdict about the picture of THIS
  // question: at the turn the guard compares the live cell with that picture again (and asks the reader), so the sentence does not promise more.
  if (policy.counts) lines.push(`Policy (device class ${policy.device_class}): it counts like a user answer in the pre-touch checks, for the picture of this question (the policy and the mark guard said yes; the turn compares the live cell with that picture again and stops when it differs). Every use is printed and logged.`);
  else lines.push(`Policy (device class ${policy.device_class || 'unknown'}): it does NOT count (${policy.reason || 'no reason given'}). The pre-touch checks still refuse the cell: wait for the user's answer, or stop.`);
  return lines.join('\n');
}

/**
 * The flow of one rune question with a judge. deps: { showForm(afterMs | null) -> the form values, null (cancel), { error } or { timeout: true },
 * judge() -> the result of `pane_answer.py judge` (a thrown error counts as an error), note?(text) }.
 *  off: the form, as before.  first: the judge answers at once; a usable answer returns without a form, anything else shows the form.
 *  after:N: the form for N seconds; when nobody answered, the judge; a judge unknown (or error) shows the form again, without a timer.
 * Returns { type: 'judge', judge } or { type: 'form', form }.
 */
async function askFlow(deps, mode, canJudge) {
  const on = Boolean(canJudge) && mode && mode.kind !== 'off';
  const ask = async () => {
    try {
      const result = await deps.judge();
      // Only an answer that COUNTS on this device class ends the question without the user (work order 76 round 2). A stored answer that does
      // not count (a real phone, a low confidence) is listed for the user to confirm, and the question stays with the user.
      if (result && result.status === 'provisional' && result.policy && result.policy.counts === true) return result;
      if (result && result.status === 'provisional') {
        if (deps.note) deps.note(`judge: answer stored for you to confirm, but it does not count on this device (${result.policy && result.policy.device_class}: ${result.policy && result.policy.reason}): the question stays with the user`);
        return null;
      }
      if (deps.note) deps.note(`judge: ${result && result.status}${result && result.reason ? ` (${result.reason})` : ''}: the question stays with the user`);
    } catch (error) {
      if (deps.note) deps.note(`judge failed: ${error && error.message ? error.message : error}: the question stays with the user`);
    }
    return null;
  };
  if (on && mode.kind === 'first') {
    const judge = await ask();
    if (judge) return { type: 'judge', judge };
  }
  let afterMs = on && mode.kind === 'after' ? mode.seconds * 1000 : null;
  for (;;) {
    const form = await deps.showForm(afterMs);
    if (on && form && form.timeout === true) {      // nobody answered in time: the judge, once; then the form without a timer
      const judge = await ask();
      if (judge) return { type: 'judge', judge };
      afterMs = null;
      continue;
    }
    return { type: 'form', form };
  }
}

/** One line for the agent after a confirm session: what the user settled. entries: [{ key, verdict, text }]. */
function confirmSummary(entries, total) {
  if (!total) return 'No provisional judge answers wait for the user.';
  const lines = entries.map((e) => `- ${String(e.key).slice(0, 12)}: ${e.text}`);
  const left = total - entries.length;
  return [`Confirm session: ${entries.length} of ${total} provisional answer(s) handled.`, ...lines, ...(left > 0 ? [`${left} not handled (skipped or cancelled): they stay provisional.`] : [])].join('\n');
}

/** Text when no pane UI exists (pi -p, JSON or RPC mode): the question is queued for the review page. */
function fallbackText(prepared) {
  return [
    'No interactive UI in this pi mode, so the question was queued for the review page instead.',
    'Open http://127.0.0.1:8765 (start it with: python phone/tools/review_ui.py) and answer item ' + prepared.key.slice(0, 12) + '.',
    `Then run: phone/tools/ask_user.py wait ${path.basename(prepared.summary)} --timeout 900`,
    'Do not continue the task without the answer.',
  ].join('\n');
}

function pythonPath(cwd, exists = fs.existsSync) {
  const venv = path.join(cwd, '.venv', 'Scripts', 'python.exe');
  if (exists(venv) && exists(path.join(cwd, '.venv', 'pyvenv.cfg'))) return venv;
  return process.platform === 'win32' ? 'python' : 'python3';
}

/** Command that opens a file in the default viewer. */
function openCommand(file, platform = process.platform) {
  if (platform === 'win32') return ['cmd', ['/c', 'start', '', file]];
  if (platform === 'darwin') return ['open', [file]];
  return ['xdg-open', [file]];
}

module.exports = { holdNote, idleTimer, watchKeys, judgeMode, modeArgs, modeFromInfo, footerLine, judgeable, judgeArgs, pendingArgs, confirmArgs, judgeText, askFlow, confirmSummary, FROZEN_LEVELS, RACES, VERSION, SCRIPT, SHEET_SCRIPT, sheetArgs, storeAnswer, MAX_OPTIONS, MAX_TEXT, validateParams, prepareArgs, saveArgs, buildPayload, resultText, receiptText, fallbackText, pythonPath, openCommand };
