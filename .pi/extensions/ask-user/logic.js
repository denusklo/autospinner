// Pure logic of the ask_user tool (no pi, no TUI): parameter checks, command lines, answer mapping, result text.
// Tested by test-logic.js. CommonJS so that both pi (jiti) and plain node load it.
'use strict';

const fs = require('node:fs');
const path = require('node:path');

const SCRIPT = 'phone/tools/pane_answer.py';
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
  const states = prepared.states.filter((s) => (form.states || []).includes(s)); // keep the review order, drop unknowns
  if (!states.length) throw new Error('Select at least one rune state (normal if nothing special).');
  const payload = { key, base: form.base, states, handling: form.handling, remarks };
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
  lines.push(`Stored as a user answer (review item ${a.id.slice(0, 12)}).`);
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
  if (!learn) parts.push('classifier: learn step did not run');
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

module.exports = { SCRIPT, MAX_OPTIONS, MAX_TEXT, validateParams, prepareArgs, saveArgs, buildPayload, resultText, receiptText, fallbackText, pythonPath, openCommand };
