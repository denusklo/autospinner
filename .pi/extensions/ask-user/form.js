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

const SHORT_TITLES = { answer: 'Answer', base: 'Type', states: 'States', handling: 'Handling', remarks: 'Remarks', confirm: 'Confirm' };
// What the user sees while a text editor is open (the key hints of the lists do not apply then).
const TYPING = {
  new_state: ['Type the name of the new state (a state that is not in the list):', 'Typing: Enter = keep the name, Esc = stop typing (an empty name unticks "new")'],
  remarks: ['Type a remark (optional):', 'Typing: Enter = keep and continue, Tab = keep and move on, Esc = stop typing'],
  answer: ['Type your answer:', 'Typing: Enter = keep the answer, Esc = stop typing'],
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
  let confirmCancel = false;                              // Esc was pressed: the next Esc really cancels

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
        if (editing === 'new_state' && !form.new_state) untickNew();
        if (editing === 'remarks' || editing === 'answer') advance();
      } catch (e) { failure = e; }
      refresh();
    };
  } catch (e) {
    failure = e;
  }

  function untickNew() {
    form.states = form.states.filter((x) => x !== 'new');
    message = 'No name given: "new" was unticked. Tick it again to type a name.';
  }
  // A correction: the saved answer is the starting point (the same as the review page does).
  try {
    const old = prepared.existing_answer && typeof prepared.existing_answer === 'object' ? prepared.existing_answer : null;
    if (old) {
      form.remarks = typeof old.remarks === 'string' ? old.remarks : '';
      if (free) form.answer = typeof old.answer === 'string' ? old.answer : '';
      else {
        if (bases.includes(old.base)) form.base = old.base;
        if (handling.includes(old.handling)) form.handling = old.handling;
        const names = list(old.states);
        form.states = names.filter((x) => states.includes(x) && x !== 'new');
        const custom = names.filter((x) => !states.includes(x));
        if (custom.length && states.includes('new')) { form.states.push('new'); form.new_state = custom[0]; }
      }
    }
  } catch (_) { /* no usable saved answer: start empty */ }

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
  const FIXED_ROWS = free ? 16 : 22;                      // rules, heading, paths, step overview, section title, scroll line, summary, prompt, hints, message
  const STATE_TEXT_ROWS = 6;                              // state title, description (wrapped), example caption
  const inStates = () => !free && sections[section] === 'states';
  const budget = () => Math.max(0, terminalRows() - FIXED_ROWS - (inStates() ? STATE_TEXT_ROWS : 0));
  const listRows = () => Math.max(3, Math.min(12, Math.floor(budget() / 2)));
  // In the states step the example of the state under the cursor shares the picture rows with the crop.
  const exampleRows = () => {
    if (!inStates()) return 0;
    const rows = Math.min(8, budget() - listRows() - 4);
    return rows >= 4 ? rows : 0;
  };
  const pictureRows = () => {
    const rows = Math.min(14, budget() - listRows() - exampleRows());
    return rows >= 4 ? rows : 0;                           // too small a pane: no picture, controls first
  };

  // State descriptions and example pictures: the same source as the review page (phone/tools/state_examples.py).
  const stateInfo = prepared.state_info && typeof prepared.state_info === 'object' ? prepared.state_info : {};
  const infoOf = (state) => (stateInfo[state] && typeof stateInfo[state] === 'object' ? stateInfo[state] : {});
  const exampleCache = {};
  const exampleData = (state) => {
    if (!(state in exampleCache)) {
      exampleCache[state] = null;
      try {
        const file = infoOf(state).image;
        if (typeof file === 'string' && file) exampleCache[state] = fs.readFileSync(file).toString('base64');
      } catch (_) { /* no readable example */ }
    }
    return exampleCache[state];
  };
  const exampleImages = {};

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
    const chosen = listFor(sections[section]).indexOf(form[sections[section]]);   // a chosen type/handling: start on it
    cursor = (sections[section] === 'base' || sections[section] === 'handling') && chosen > 0 ? chosen : 0;
    message = '';
    if (sections[section] === 'remarks') {          // the remark editor opens at once; Esc leaves it, Tab moves on
      typing = true;
      editing = 'remarks';
      editor.setText(form.remarks);
    }
  };
  const advance = () => enter(Math.min(sections.length - 1, section + 1));

  // Plain words for each field that is still missing (the same rules as logic.buildPayload).
  function missing() {
    if (free) return form.answer.trim() ? [] : ['no answer given yet'];
    const out = [];
    if (!bases.includes(form.base)) out.push('the rune type is not chosen');
    if (!form.states.length) out.push('no rune state is ticked (tick "normal" if nothing special)');
    else if (form.states.includes('new')) {
      const name = form.new_state.trim();
      if (!name) out.push('the new state has no name');
      else if (name.includes(';') || states.includes(name)) out.push(`the new state name "${name}" is not allowed (no semicolon; not a listed state)`);
    }
    if (!handling.includes(form.handling)) out.push('the handling rule is not chosen');
    return out;
  }
  const tickedText = () => (form.states.length ? form.states.join(', ') + (form.states.includes('new') ? ` [${form.new_state || '?'}]` : '') : '');
  function stepValue(name) {
    if (name === 'answer') return form.answer || t('warning', '(missing)');
    if (name === 'base') return form.base ?? t('warning', '(missing)');
    if (name === 'states') return tickedText() || t('warning', '(missing)');
    if (name === 'handling') return form.handling ?? t('warning', '(missing)');
    if (name === 'remarks') return form.remarks || t('dim', '(none, optional)');
    const m = missing();
    return m.length ? t('warning', `not ready, ${m.length} missing`) : 'ready to store';
  }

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
        const was = editing;
        typing = false;
        editor.setText('');
        if (was === 'new_state' && !form.new_state) untickNew();
        return refresh();
      }
      editor.handleInput(data);
      return refresh();
    }
    if (confirmCancel) {                                   // a cancel needs a second Esc; any other key goes on
      if (lib.matchesKey(data, lib.Key.escape)) return finish(null);
      confirmCancel = false;
      return refresh();
    }
    if (data === 'o' || data === 'c') {                    // o: the example of the state under the cursor (states step), else the crop; c: always the crop
      const state = inStates() ? states[cursor] : undefined;
      const example = data === 'o' && state ? infoOf(state).image : undefined;
      const target = typeof example === 'string' && example ? example : prepared.crop;
      if (target) open(target);
      return undefined;
    }
    if (lib.matchesKey(data, lib.Key.escape)) { confirmCancel = true; return refresh(); }
    if (lib.matchesKey(data, lib.Key.tab)) { enter(section + 1); return refresh(); }
    if (lib.matchesKey(data, lib.Key.shift('tab'))) { enter(section - 1); return refresh(); }
    const name = sections[section];
    if (name === 'confirm') {
      if (lib.matchesKey(data, lib.Key.enter)) tryConfirm();
      return undefined;
    }
    if (name === 'remarks') {
      if (lib.matchesKey(data, lib.Key.enter)) advance();
      else if (data === 'e') { typing = true; editing = 'remarks'; editor.setText(form.remarks); }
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
    sections.forEach((sec, i) => add(`${i === section ? t('accent', '>') : ' '} ${i + 1} ${SHORT_TITLES[sec]}: ${stepValue(sec)}`, ''));   // progress at a glance
    add(t('accent', bold(`${section + 1}/${sections.length} ${SECTION_TITLES[name]}`)));
    const showEditor = () => {
      add(t('accent', bold((TYPING[editing] || TYPING.answer)[0])));
      for (const line of editor.render(Math.max(1, w - 2))) lines.push(` ${line}`);
    };
    const typingHint = () => add(t('accent', (TYPING[editing] || TYPING.answer)[1]));
    const cancelLine = () => { if (confirmCancel) add(t('warning', bold('Press Esc again to cancel the question, any other key to go on.'))); };
    if (name === 'confirm') {
      const missed = missing();
      if (missed.length) {
        add(t('warning', 'Still missing:'));
        missed.forEach((m) => add(`- ${m}`, ' '));
      } else add('Everything is filled in.');
      if (!free) add(`remarks: ${form.remarks || '-'}`);
      if (message) add(t('error', message));
      cancelLine();
      add(t('dim', 'Enter stores the answer, Tab goes back, Esc cancels (asks first)'));
    } else if (name === 'remarks') {
      if (typing) { showEditor(); typingHint(); } else {
        add(form.remarks || t('dim', '(no remark)'));
        add(t('dim', 'Enter continues, e = edit the remark, Tab moves on, Esc cancels (asks first)'));
      }
      cancelLine();
    } else {
      const items = listFor(name);
      if (!items.length) add(t('warning', `No ${name} choices were provided. Press Esc and answer on the review page.`));
      const shown = listRows();
      const first = Math.max(0, Math.min(cursor - Math.floor(shown / 2), items.length - shown));
      const last = Math.min(items.length, first + shown);
      items.slice(first, first + shown).forEach((entry, offset) => {
        const index = first + offset;
        const mark = name === 'states' ? (form.states.includes(entry) ? '[x] ' : '[ ] ') : form[name] === entry ? '(*) ' : '( ) ';
        add((index === cursor ? t('accent', '> ') : '  ') + mark + entry, '');
      });
      if (items.length > shown) add(t('dim', `${first + 1}–${last} of ${items.length}${first > 0 ? ', ↑ more above' : ''}${last < items.length ? ', ↓ more below' : ''}`));
      if (name === 'states') {
        add(`ticked: ${tickedText() || t('warning', '(none yet)')}`);
        if (!typing && items.length) {                      // the state under the cursor: title, description, example
          const state = items[cursor];
          const si = infoOf(state);
          add(t('accent', bold(`${si.title || state}${form.states.includes(state) ? ' [ticked]' : ''}`)));
          add(typeof si.hint === 'string' && si.hint ? si.hint : t('dim', '(no description)'));
          const data = exampleData(state);
          const rows = data && lib.getCapabilities && (lib.getCapabilities() || {}).images ? exampleRows() : 0;
          let shown = false;
          if (rows) {
            try {
              const key = `${state}:${rows}`;
              if (!exampleImages[key]) exampleImages[key] = new lib.Image(data, 'image/png', { fallbackColor: (x) => t('muted', x) }, { maxWidthCells: 16, maxHeightCells: rows, filename: `${state}.png` });
              for (const line of exampleImages[key].render(w)) lines.push(line);
              shown = true;
            } catch (_) { /* a corrupt example: fall back to the text line */ }
          }
          if (!shown) add(t('dim', data ? `${si.caption || 'example'}: press [o] to open the example picture` : (si.caption || 'No example yet')));
          else add(t('dim', `${si.caption || 'example'}   [o] opens it in the viewer, [c] the crop`));
        }
        if (!typing) add(t('dim', '"new" = a state that is NOT in this list: look through the whole list first'));
      }
      if (typing) { showEditor(); typingHint(); }
      if (message) add(t('error', message));
      cancelLine();
      if (!typing) add(t('dim', name === 'states' ? '↑↓ move, Space toggles, Enter next, Tab sections, Esc cancels (asks first)' : '↑↓ move, Enter selects and continues, Tab sections, Esc cancels (asks first)'));
    }
    lines.push(t('accent', '─'.repeat(w)));
    return lines;
  }

  enter(0);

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
