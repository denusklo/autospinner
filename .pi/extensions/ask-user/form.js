// The question form of the ask_user tool: a pi-tui component (render + handleInput). Plain CommonJS and
// dependency-injected (`lib` = the pi-tui exports) so test-form.js can run the REAL render/key code with a
// fake terminal. Rules: render() and handleInput() never throw (a crash in render kills the whole pi session);
// an internal error shows an error line, and the next key ends the form with { error } so the caller falls back
// to the review page. Missing or malformed parameters are normalised once, at the top.
'use strict';

const fs = require('node:fs');
const logic = require('./logic.js');

const SECTION_TITLES = {
  answer: 'Your answer', base: 'Rune type', states: 'Rune states (space toggles)', handling: 'Handling',
  remarks: 'Remarks (optional)', confirm: 'Confirm',
};

const list = (value) => (Array.isArray(value) ? value.filter((x) => typeof x === 'string') : []);

/**
 * @param lib   pi-tui exports: Editor, Image, getCapabilities, Key, matchesKey, visibleWidth, wrapTextWithAnsi
 * @param tui   object with requestRender()
 * @param theme object with fg(color, text), bold(text)
 * @param done  called once with the form values, null (cancel) or { error } (internal failure)
 * @param p     prepared question from pane_answer.py (anything may be missing)
 * @param options answer options for a free-text question (may be undefined)
 * @param open  callback that opens a file in the default viewer
 */
function makeForm(lib, tui, theme, done, p, options, open) {
  const prepared = p && typeof p === 'object' ? p : {};
  const choices = list(options);
  const question = typeof prepared.question === 'string' && prepared.question.trim() ? prepared.question : null;
  const free = Boolean(question);                       // a question text means a free-text answer, with or without options
  const bases = list(prepared.bases);
  const states = list(prepared.states);
  const handling = list(prepared.handling);
  const sections = free ? ['answer', 'confirm'] : ['base', 'states', 'handling', 'remarks', 'confirm'];
  const form = { states: [], remarks: '', answer: '', base: undefined, handling: undefined, new_state: '' };
  let section = 0;
  let cursor = 0;
  let typing = false;
  let editing = 'remarks';
  let cache;
  let cacheWidth;
  let message = '';
  let failure = null;
  let finished = false;

  const finish = (value) => {
    if (finished) return;
    finished = true;
    try { done(value); } catch (_) { /* the caller is gone: nothing left to do */ }
  };
  const refresh = () => {
    cache = undefined;
    try { tui.requestRender(); } catch (_) { /* a closing tui */ }
  };
  const t = (color, text) => { try { return theme.fg(color, text); } catch (_) { return text; } };
  const bold = (text) => { try { return theme.bold(text); } catch (_) { return text; } };

  let editor;
  try {
    const editorTheme = {
      borderColor: (s) => t('accent', s),
      selectList: {
        selectedPrefix: (x) => t('accent', x), selectedText: (x) => t('accent', x), description: (x) => t('muted', x),
        scrollInfo: (x) => t('dim', x), noMatch: (x) => t('warning', x),
      },
    };
    editor = new lib.Editor(tui, editorTheme);
    editor.onSubmit = (value) => {
      try {
        form[editing] = String(value || '').trim();
        typing = false;
        editor.setText('');
        if (editing === 'remarks' || editing === 'answer') advance();
      } catch (e) { failure = e; }
      refresh();
    };
  } catch (e) {
    failure = e;
  }

  let image;
  let imageRows = -1;
  let imageData = null;
  let imageNote = '';
  try {
    const caps = lib.getCapabilities && lib.getCapabilities();
    if (caps && caps.images && prepared.crop) imageData = fs.readFileSync(prepared.crop).toString('base64');
  } catch (_) {
    imageNote = 'the crop image could not be read';
  }
  // Rows the terminal gives us: the form must fit, or its controls scroll out of sight (a 12-row pane shows ~12 lines).
  const terminalRows = () => {
    const rows = Number(tui && tui.terminal && tui.terminal.rows);
    return Number.isFinite(rows) && rows > 0 ? Math.floor(rows) : 30;
  };
  const FIXED_ROWS = 12;                                  // rules, heading, paths, section title, hints, message
  const budget = () => Math.max(0, terminalRows() - FIXED_ROWS);
  const listRows = () => Math.max(3, Math.min(12, Math.floor(budget() / 2)));
  const pictureRows = () => {
    const rows = Math.min(14, budget() - listRows());
    return rows >= 4 ? rows : 0;                           // too small a pane: no picture, controls first
  };

  const listFor = (name) => {
    if (name === 'base') return bases;
    if (name === 'states') return states;
    if (name === 'handling') return handling;
    if (name === 'answer') return [...choices, 'Type an answer...'];
    return [];
  };
  const clamp = () => { cursor = Math.max(0, Math.min(cursor, Math.max(0, listFor(sections[section]).length - 1))); };
  const enter = (index) => {
    section = ((index % sections.length) + sections.length) % sections.length;
    cursor = 0;
    message = '';
    if (sections[section] === 'remarks') {          // the remark editor opens at once; Esc leaves it, Tab moves on
      typing = true;
      editing = 'remarks';
      editor.setText(form.remarks);
    }
  };
  const advance = () => enter(Math.min(sections.length - 1, section + 1));

  function tryConfirm() {
    try {
      logic.buildPayload({ ...prepared, question, bases, states, handling }, form);
      finish(form);
    } catch (e) {
      message = e.message;
      refresh();
    }
  }

  function input(data) {
    if (failure) return finish({ error: String(failure && failure.message || failure) });   // after an internal error any key leaves
    if (typing) {
      if (editing === 'remarks' && (lib.matchesKey(data, lib.Key.tab) || lib.matchesKey(data, lib.Key.shift('tab')))) {
        form.remarks = String(editor.getText ? editor.getText() : form.remarks).trim() || form.remarks;   // Tab keeps the remark and moves on
        typing = false;
        enter(section + (lib.matchesKey(data, lib.Key.tab) ? 1 : -1));
        return refresh();
      }
      if (lib.matchesKey(data, lib.Key.escape)) {
        typing = false;
        editor.setText('');
        return refresh();
      }
      editor.handleInput(data);
      return refresh();
    }
    if (data === 'o') {
      if (prepared.crop) open(prepared.crop);
      return undefined;
    }
    if (lib.matchesKey(data, lib.Key.escape)) return finish(null);
    if (lib.matchesKey(data, lib.Key.tab)) { enter(section + 1); return refresh(); }
    if (lib.matchesKey(data, lib.Key.shift('tab'))) { enter(section - 1); return refresh(); }
    const name = sections[section];
    if (name === 'confirm') {
      if (lib.matchesKey(data, lib.Key.enter)) tryConfirm();
      return undefined;
    }
    if (name === 'remarks') {
      if (lib.matchesKey(data, lib.Key.enter)) advance();
      return refresh();
    }
    const items = listFor(name);
    if (lib.matchesKey(data, lib.Key.up)) cursor = Math.max(0, cursor - 1);
    else if (lib.matchesKey(data, lib.Key.down)) cursor = Math.min(Math.max(0, items.length - 1), cursor + 1);
    else if (name === 'states' && data === ' ' && items.length) {
      const state = items[cursor];
      form.states = form.states.includes(state) ? form.states.filter((s) => s !== state) : [...form.states, state];
      if (state === 'new' && form.states.includes('new')) {
        typing = true;
        editing = 'new_state';
        editor.setText(form.new_state);
      }
    } else if (lib.matchesKey(data, lib.Key.enter)) {
      if (name === 'answer') {
        if (cursor < choices.length) {
          form.answer = choices[cursor];
          advance();
        } else {          // the last entry is always "Type an answer..." (the only entry without options)
          typing = true;
          editing = 'answer';
          editor.setText('');
        }
      } else if (name === 'states') advance();
      else if (items.length) {
        form[name] = items[cursor];
        advance();
      } else message = `No ${name} choices were provided; press Esc and use the review page.`;
    }
    clamp();
    return refresh();
  }

  function draw(width) {
    const w = Math.max(1, Math.floor(Number(width)) || 1);
    const lines = [];
    const add = (text, prefix = ' ') => {
      const room = Math.max(1, w - lib.visibleWidth(prefix));
      for (const line of lib.wrapTextWithAnsi(String(text), room)) lines.push(prefix + line);
    };
    lines.push(t('accent', '─'.repeat(w)));
    const heading = question || `Which rune is this? (column ${prepared.col ?? '?'}, row ${prepared.row ?? '?'} of the board)`;
    add(bold(heading));
    add(t('muted', `frame: ${prepared.frame || '(unknown)'}`));
    add(t('muted', `crop:  ${prepared.crop || '(none)'}   [o] open in the default viewer`));
    let drawn = false;
    const wantRows = imageData ? pictureRows() : 0;
    if (wantRows !== imageRows) {                          // (re)build the picture for the rows we have
      imageRows = wantRows;
      image = undefined;
      if (wantRows) {
        try {
          image = new lib.Image(imageData, 'image/png', { fallbackColor: (x) => t('muted', x) }, { maxWidthCells: free ? 34 : 22, maxHeightCells: wantRows, filename: 'crop.png' });
        } catch (_) { imageNote = 'the crop image could not be drawn'; }
      }
    }
    if (image) {
      try {
        const rows = image.render(w);
        for (const line of rows) lines.push(line);
        drawn = true;
      } catch (e) {
        image = undefined;   // a corrupt image must not take the form down
        imageNote = 'the crop image could not be drawn';
      }
    }
    if (!drawn) {
      if (imageData && !wantRows && !imageNote) imageNote = 'the pane is too short for a picture';
      add(t('warning', `(no inline image: ${imageNote || 'this terminal shows none'}; open the crop with [o] or from the path above)`));
    }
    lines.push('');
    const name = sections[section];
    add(t('accent', bold(`${section + 1}/${sections.length} ${SECTION_TITLES[name]}`)));
    if (name === 'confirm') {
      if (free) add(`answer: ${form.answer || t('warning', '(none)')}`);
      else {
        add(`type: ${form.base ?? t('warning', '(none)')}`);
        add(`states: ${form.states.length ? form.states.join(', ') + (form.states.includes('new') ? ` [${form.new_state || '?'}]` : '') : t('warning', '(none)')}`);
        add(`handling: ${form.handling ?? t('warning', '(none)')}`);
        add(`remarks: ${form.remarks || '-'}`);
      }
      if (message) add(t('error', message));
      add(t('dim', 'Enter stores the answer, Tab goes back, Esc cancels'));
    } else if (name === 'remarks') {
      if (typing) for (const line of editor.render(Math.max(1, w - 2))) lines.push(` ${line}`);
      else add(form.remarks || t('dim', '(no remark)'));
      add(t('dim', 'Enter stores the remark and continues, Esc stops typing, Tab moves on'));
    } else {
      const items = listFor(name);
      if (!items.length) add(t('warning', `No ${name} choices were provided. Press Esc and answer on the review page.`));
      const shown = listRows();
      const first = Math.max(0, Math.min(cursor - Math.floor(shown / 2), items.length - shown));
      items.slice(first, first + shown).forEach((entry, offset) => {
        const index = first + offset;
        const mark = name === 'states' ? (form.states.includes(entry) ? '[x] ' : '[ ] ') : form[name] === entry ? '(*) ' : '( ) ';
        add((index === cursor ? t('accent', '> ') : '  ') + mark + entry, '');
      });
      if (typing) for (const line of editor.render(Math.max(1, w - 2))) lines.push(` ${line}`);
      if (message) add(t('error', message));
      add(t('dim', name === 'states' ? '↑↓ move, Space toggles, Enter next, Tab sections, Esc cancels' : '↑↓ move, Enter selects and continues, Tab sections, Esc cancels'));
    }
    lines.push(t('accent', '─'.repeat(w)));
    return lines;
  }

  function render(width) {
    const w = Math.max(1, Math.floor(Number(width)) || 1);
    if (cache && cacheWidth === w) return cache;
    try {
      if (failure) throw failure;
      cache = draw(w);
    } catch (e) {
      failure = failure || e;
      cache = [
        t('error', `ask_user form error: ${String(e && e.message || e)}`.slice(0, Math.max(1, w * 3))),
        t('dim', 'Press any key: the question stays queued for the review page (http://127.0.0.1:8765).'),
      ];
    }
    cacheWidth = w;
    return cache;
  }

  return {
    render,
    handleInput(data) { try { input(String(data)); } catch (e) { failure = failure || e; refresh(); } },
    invalidate() { cache = undefined; },
  };
}

module.exports = { makeForm };
