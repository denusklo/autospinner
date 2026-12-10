// Pure logic of the ask_user tool (no pi, no TUI): parameter checks, command lines, answer mapping, result text.
// Tested by test-logic.js. CommonJS so that both pi (jiti) and plain node load it.
'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

// Shared by index.ts, logic.js and form.js: after /reload, pi may keep an older logic.js or form.js in its module cache.
// index.ts loads both fresh and compares this number with its own; a difference means "restart pi".
const VERSION = 5;

const FROZEN_LEVELS = ['level 1', 'level 2', 'level 3', 'not sure'];
const RACES = ['神族', '魔族', '人類', '獸類', '龍類', '妖精類', '機械族', 'not sure'];
const SCRIPT = 'phone/tools/pane_answer.py';
const SHEET_SCRIPT = 'phone/tools/state_examples.py';
const CELL = /^[0-5],[0-4]$/;
const MAX_OPTIONS = 8;
const MAX_TEXT = 3000;

/** Validate the tool parameters. Returns { ok: true, kind, cell } or { ok: false, error }. */
function validateParams(params, cwd, exists = fs.existsSync) {
  const p = params || {};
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
    return { ok: true, kind: 'decision', frame, question, options };
  }
  if (!CELL.test(cell)) return { ok: false, error: "cell must be 'col,row' (col 0-5, row 0-4) or 'decision'." };
  if (options.length && !question) return { ok: false, error: 'options need a question text. A rune question without one uses the fixed type, state and handling lists.' };
  return { ok: true, kind: question ? 'cell-question' : 'rune', frame, cell, question, options };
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

module.exports = { FROZEN_LEVELS, RACES, VERSION, SCRIPT, SHEET_SCRIPT, sheetArgs, storeAnswer, MAX_OPTIONS, MAX_TEXT, validateParams, prepareArgs, saveArgs, buildPayload, resultText, receiptText, fallbackText, pythonPath, openCommand };
