// The question form of the ask_user tool: a pi-tui component (render + handleInput). Plain CommonJS and
// dependency-injected (`lib` = the pi-tui exports) so test-form.js can run the REAL render/key code with a
// fake terminal. Rules: render() and handleInput() never throw (a crash in render kills the whole pi session);
// an internal error shows an error line, and the next key ends the form with { error } so the caller falls back
// to the review page. Missing or malformed parameters are normalised once, at the top.
'use strict';

const fs = require('node:fs');
const logic = require('./logic.js');
const halfblock = require('./halfblock.js');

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
 * @param sheet optional async callback that builds the contact sheet PNG and opens it (key [a]); resolves with its path
 *
 * Terminals without image support (or ASK_USER_PICTURES=blocks) get the half-block fallback (halfblock.js): the crop on top, and in the
 * type and states steps a small picture beside EVERY option in a grid. Terminals with image support see no change.
 */
// The ONE place that picks the picture renderer: 'inline' (terminal image protocol), 'blocks' (half-block colours) or 'off' (text lines).
// Herdr draws kitty images, so it is NOT special. No image support gives blocks; ASK_USER_PICTURES=blocks|inline|off overrides.
function pictureMode(caps, env) {
  const forced = String((env || {}).ASK_USER_PICTURES || '').toLowerCase();
  if (forced === 'blocks' || forced === 'inline' || forced === 'off') return forced;
  return caps && caps.images ? 'inline' : 'blocks';
}

function makeForm(lib, tui, theme, done, p, options, open, sheet) {
  const prepared = p && typeof p === 'object' ? p : {};
  const choices = list(options);
  const question = typeof prepared.question === 'string' && prepared.question.trim() ? prepared.question : null;
  const free = Boolean(question);                       // a question text means a free-text answer, with or without options
  const bases = list(prepared.bases);
  const states = list(prepared.states).filter((x) => x !== 'elf_mark' && x !== 'shield');   // old spellings: the form shows Race rune and Glass shield (work order 74: shield and blessed are one state)
  const frozenLevels = list(prepared.frozen_levels).length ? list(prepared.frozen_levels) : logic.FROZEN_LEVELS;
  const races = list(prepared.races).length ? list(prepared.races) : logic.RACES;
  const handling = list(prepared.handling);
  const sections = free ? ['answer', 'confirm'] : ['base', 'states', 'handling', 'remarks', 'confirm'];
  const form = { states: [], remarks: '', answer: '', base: undefined, handling: undefined, new_state: '', extra: {} };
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
        else if (editing === 'new_state') message = holdMessage() || message;   // work order 86: say at once what will happen to a name that cannot train
        if (editing === 'remarks' || editing === 'answer') advance();
      } catch (e) { failure = e; }
      refresh();
    };
  } catch (e) {
    failure = e;
  }

  // Work order 86: what the answer will do before it is stored (logic.holdNote: the same rule as review_queue.state_hold).
  const holdMessage = () => {
    const why = logic.holdNote({ states, handling }, form);
    return why ? `${why}. The answer will be STORED but HELD: not trained, no state example, no rule of the gate.` : '';
  };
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
        let names = list(old.states);
        const oldExtra = old.extra && typeof old.extra === 'object' ? old.extra : {};
        if (frozenLevels.includes(oldExtra.frozen_level)) form.extra.frozen_level = oldExtra.frozen_level;
        if (races.includes(oldExtra.race)) form.extra.race = oldExtra.race;
        if (names.includes('elf_mark')) {                     // an old elf_mark label reads as race_mark with race 妖精類
          names = names.map((x) => (x === 'elf_mark' ? 'race_mark' : x)).filter((x, i, all) => all.indexOf(x) === i);
          if (!form.extra.race) form.extra.race = '妖精類';
        }
        if (names.includes('shield')) {                       // work order 74: an old shield label reads as blessed (the one state, a glass shield 加護)
          names = names.map((x) => (x === 'shield' ? 'blessed' : x)).filter((x, i, all) => all.indexOf(x) === i);
        }
        form.states = names.filter((x) => states.includes(x) && x !== 'new');
        const custom = names.filter((x) => !states.includes(x));
        if (custom.length && states.includes('new')) { form.states.push('new'); form.new_state = custom[0]; }
        if (form.states.length > 1) form.states = form.states.filter((x) => x !== 'normal');   // "normal" means no state
      }
    }
  } catch (_) { /* no usable saved answer: start empty */ }

  let image;
  let imageRows = -1;
  let imageData = null;
  let imageNote = '';
  let fb = false;                                          // no terminal image support: draw with half blocks
  let cropBuffer = null;
  let mode = 'off';                                        // picture renderer: inline | blocks | off
  const truecolor = halfblock.isTruecolor(lib.colorterm !== undefined ? lib.colorterm : process.env.COLORTERM);
  try {
    const caps = lib.getCapabilities && lib.getCapabilities();
    mode = pictureMode(caps, lib.env || process.env);
    fb = mode !== 'inline';
    if (!fb && prepared.crop) imageData = fs.readFileSync(prepared.crop).toString('base64');
    if (mode === 'blocks' && prepared.crop) cropBuffer = fs.readFileSync(prepared.crop);
  } catch (_) {
    imageNote = 'the crop image could not be read';
  }
  // Rows the terminal gives us: the form must fit, or its controls scroll out of sight (a 12-row pane shows ~12 lines).
  const terminalRows = () => {
    const rows = Number(tui && tui.terminal && tui.terminal.rows);
    return Number.isFinite(rows) && rows > 0 ? Math.floor(rows) : 30;
  };
  const FIXED_ROWS = (free ? 13 : 15) + (typeof prepared.judge_line === 'string' && prepared.judge_line ? 1 : 0);                     // rules, heading, paths, step overview, section title, scroll line, summary, prompt, hints, message
  const STATE_TEXT_ROWS = 5;                              // state title, description (wrapped), example caption
  const inStates = () => !free && sections[section] === 'states';
  let overflow = 0;                                        // rows the wrapped fixed lines take beyond FIXED_ROWS (set by draw)
  const budget = () => Math.max(0, terminalRows() - FIXED_ROWS - overflow - (inStates() ? STATE_TEXT_ROWS : 0));
  // Rows for the list, the crop and the example. In the states step the pictures come first (the crop of the questioned rune,
  // then the example of the option under the cursor) and the list is paged in what is left (at least 2 rows).
  const statesPlan = () => {
    let left = budget();
    const p = { list: 0, ex: 0, crop: 0 };
    const grow = (key, min, max) => { const give = Math.max(0, Math.min(max - p[key], left)); if (p[key] === 0 && give < min) return; p[key] += give; left -= give; };
    if (left >= 6) grow('crop', 4, 4);
    if (left >= 6) grow('ex', 4, 4);                       // the list keeps 2 rows: otherwise the example gives way (with a notice)
    p.list = 2; left = Math.max(0, left - 2);
    grow('list', 2, 5); grow('ex', 4, 8); grow('crop', 4, 8); grow('list', 2, 12); grow('crop', 4, 14);
    return p;
  };
  const listRows = () => (inStates() ? statesPlan().list : Math.max(3, Math.min(12, Math.floor(budget() / 2))));
  // In the states step the example of the state under the cursor shares the picture rows with the crop.
  const exampleRows = () => (inStates() ? statesPlan().ex : 0);
  const pictureRows = () => {
    if (inStates()) return statesPlan().crop;
    const rows = Math.min(14, budget() - listRows());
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
  const typeInfo = prepared.type_info && typeof prepared.type_info === 'object' ? prepared.type_info : {};
  const typeInfoOf = (base) => (typeInfo[base] && typeof typeInfo[base] === 'object' ? typeInfo[base] : {});
  const fileCache = {};
  const fileBuffer = (file) => {
    if (typeof file !== 'string' || !file) return null;
    if (!(file in fileCache)) {
      try { fileCache[file] = fs.readFileSync(file); } catch (_) { fileCache[file] = null; }
    }
    return fileCache[file];
  };
  const picCache = {};
  // A half-block picture of a PNG buffer, cached per size; null when it cannot be decoded.
  const halfPicture = (key, buffer, cols, rows) => {
    const id = `${key}|${cols}x${rows}|${truecolor}`;
    if (!(id in picCache)) {
      try { picCache[id] = buffer ? halfblock.render(buffer, cols, rows, truecolor) : null; } catch (_) { picCache[id] = null; }
    }
    return picCache[id];
  };
  let gridInfo = { k: 0, columns: 1 };                    // the grid of the last drawing (for the left and right keys)
  const PIC_W = 10;
  const PIC_H = 5;
  const TILE_MIN = 28;                                    // narrowest tile: picture, gap, text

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
  const detailOf = (state) => (state === 'frozen' ? form.extra.frozen_level : state === 'race_mark' ? form.extra.race : undefined);
  const tickedText = () => (form.states.length ? form.states.map((x) => (detailOf(x) ? `${x} (${detailOf(x)})` : x)).join(', ') + (form.states.includes('new') ? ` [${form.new_state || '?'}]` : '') : '');
  function stepValue(name) {
    if (name === 'answer') return form.answer || t('warning', '(missing)');
    if (name === 'base') return form.base ?? t('warning', '(missing)');
    if (name === 'states') return tickedText() || t('warning', '(missing)');
    if (name === 'handling') return form.handling ?? t('warning', '(missing)');
    if (name === 'remarks') return form.remarks || t('dim', '(none, optional)');
    const m = missing();
    const hold = m.length ? '' : logic.holdNote({ states, handling }, form);
    return m.length ? t('warning', `not ready, ${m.length} missing`) : hold ? t('warning', `ready to store, but ${hold.replace(/^held: /, 'HELD: ')}`) : 'ready to store';
  }

  // State rules: a question-mark rune (hidden) hides its type, so the type is unknown.
  function applyRules() {
    if (form.states.includes('hidden') && bases.includes('unknown') && form.base !== 'unknown') {
      form.base = 'unknown';
      message = 'Type set to unknown: a question-mark rune (hidden) hides its type.';
    }
  }
  // Another contact sheet request: build the picture sheet on demand and open it in the default viewer.
  function openSheet() {
    if (typeof sheet !== 'function') { message = 'The contact sheet is not available here.'; return; }
    message = 'Building the contact sheet (all types and states) ...';
    try {
      Promise.resolve(sheet()).then((file) => { message = file ? `Contact sheet opened in the viewer: ${file}` : 'The contact sheet could not be built.'; refresh(); },
        (e) => { message = `The contact sheet could not be built: ${String(e && e.message || e)}`; refresh(); });
    } catch (e) { message = `The contact sheet could not be built: ${String(e && e.message || e)}`; }
  }

  // The optional detail of a state: frozen has a level, race_mark a race. Only offered while the state is ticked.
  function choiceFor(state) {
    if (!form.states.includes(state)) return null;
    if (state === 'frozen') return { field: 'frozen_level', values: frozenLevels.filter((x) => x !== 'not sure'), label: 'frozen level' };
    if (state === 'race_mark') return { field: 'race', values: races.filter((x) => x !== 'not sure'), label: 'race' };
    return null;
  }
  function choiceLine(state) {
    const choice = choiceFor(state);
    if (!choice) return null;
    const now = form.extra[choice.field];
    return `optional ${choice.label}: ${choice.values.map((v, i) => `${i + 1} ${v}`).join(', ')}, 0 not sure (press the number again to clear)${now ? ` - chosen: ${now}` : ''}`;
  }

  function tryConfirm() {
    applyRules();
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
    if (data === 'a' && !free) { openSheet(); return refresh(); }   // a: one contact sheet with all types and states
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
    else if (lib.Key.left && lib.Key.right && (lib.matchesKey(data, lib.Key.left) || lib.matchesKey(data, lib.Key.right))) {
      // a picture grid fills column by column: left and right jump to the neighbouring column (one column = k entries)
      const jump = gridInfo.columns > 1 && (name === 'base' || name === 'states') ? gridInfo.k : 0;
      if (jump) cursor = lib.matchesKey(data, lib.Key.left) ? Math.max(0, cursor - jump) : Math.min(Math.max(0, items.length - 1), cursor + jump);
    } else if (name === 'states' && /^[0-9]$/.test(data) && choiceFor(items[cursor])) {
      // digits choose the optional detail of the state under the cursor (the same key again clears it)
      const choice = choiceFor(items[cursor]);
      const picked = data === '0' ? 'not sure' : choice.values[Number(data) - 1];
      if (picked !== undefined) {
        if (form.extra[choice.field] === picked) delete form.extra[choice.field]; else form.extra[choice.field] = picked;
      }
    } else if (name === 'states' && data === ' ' && items.length) {
      const state = items[cursor];
      if (form.states.includes(state)) form.states = form.states.filter((s) => s !== state);
      else if (state === 'normal') {                        // "normal" means no state: ticking it unticks the others
        if (form.states.length) message = '"normal" means no state: the other states were unticked.';
        form.states = ['normal'];
      } else {                                              // ticking another state unticks "normal"
        if (form.states.includes('normal')) message = '"normal" was unticked: it means no state.';
        form.states = [...form.states.filter((s) => s !== 'normal'), state];
      }
      if (!form.states.includes('frozen')) delete form.extra.frozen_level;
      if (!form.states.includes('race_mark')) delete form.extra.race;
      applyRules();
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
        if (name === 'base') applyRules();
      } else message = `No ${name} choices were provided; press Esc and use the review page.`;
    }
    clamp();
    return refresh();
  }

  // ---- half-block fallback helpers ---------------------------------------------------------------------------
  const padTo = (text, width, wide) => text + ' '.repeat(Math.max(0, width - wide(text)));
  // Greedy packing of whole segments into lines of at most w cells (a segment is never cut by this step).
  function pack(segments, w, wide) {
    const rows = [];
    let line = '';
    for (const seg of segments) {
      const next = line ? `${line}  ${seg}` : seg;
      if (line && wide(next) > w) { rows.push(line); line = seg; } else line = next;
    }
    if (line) rows.push(line);
    return rows;
  }

  // One tile of the picture grid: PIC_W x PIC_H cells of picture (or "no example yet"), then the text.
  function tileFor(name, index, textW, active) {
    const entry = listFor(name)[index];
    let buffer = null;
    let title;
    if (name === 'states') {
      const si = infoOf(entry);
      title = si.title || entry;
      buffer = fileBuffer(si.image);
    } else {
      const ti = typeInfoOf(entry);
      title = typeof ti.title === 'string' && ti.title ? ti.title : entry;
      buffer = fileBuffer(ti.image);
    }
    const mark = name === 'states' ? (form.states.includes(entry) ? '[x] ' : '[ ] ') : form[name] === entry ? '(*) ' : '( ) ';
    const picture = buffer ? halfPicture(`${name}:${entry}`, buffer, PIC_W, PIC_H) : null;
    const textLines = lib.wrapTextWithAnsi(`${active ? '> ' : '  '}${mark}${String(title)}`, Math.max(1, textW)).slice(0, picture ? PIC_H : PIC_H - 1)
      .map((x) => (active ? t('accent', bold(x)) : x));
    if (!picture) textLines.push(t('dim', '  no example yet'.slice(0, Math.max(1, textW))));   // the words stay in one piece beside the empty picture
    const rows = [];
    for (let p = 0; p < PIC_H; p++) {
      let left;
      if (picture) left = (p < picture.lines.length ? picture.lines[p] + ' '.repeat(Math.max(0, PIC_W - picture.cols)) : ' '.repeat(PIC_W));
      else left = t('dim', p === 0 ? '┌' + '─'.repeat(PIC_W - 2) + '┐' : p === PIC_H - 1 ? '└' + '─'.repeat(PIC_W - 2) + '┘' : '│' + ' '.repeat(PIC_W - 2) + '│');
      rows.push(`${left} ${textLines[p] || ''}`);
    }
    return rows;
  }

  // The picture grid fills column by column, page by page, so the up and down keys keep their meaning (one entry).
  function drawTiles(lines, name, w, k, measure) {
    if (measure) { lines.push(' '); return; }                 // the probe counts the position line only
    const items = listFor(name);
    const columns = Math.max(1, Math.min(6, Math.floor(w / TILE_MIN)));
    const colW = Math.floor(w / columns);
    const capacity = k * columns;
    gridInfo = { k, columns };
    const first = Math.floor(cursor / capacity) * capacity;
    const last = Math.min(items.length, first + capacity);
    {
      const tiles = new Map();
      const tile = (index) => {
        if (!tiles.has(index)) tiles.set(index, tileFor(name, index, colW - PIC_W - 2, index === cursor));
        return tiles.get(index);
      };
      for (let r = 0; r < k; r++) {
        for (let p = 0; p < PIC_H; p++) {
          let line = '';
          for (let c = 0; c < columns; c++) {
            const index = first + c * k + r;
            const cell = index < last ? tile(index)[p] : '';
            line += padTo(cell, colW, lib.visibleWidth);
          }
          lines.push(line);
        }
      }
    }
    if (items.length > capacity) {
      lines.push(t('dim', `${first + 1}–${last} of ${items.length}${first > 0 ? ', ↑ more above' : ''}${last < items.length ? ', ↓ more below' : ''}`));
    }
  }

  // Which rows the fallback gives to the crop and to the picture grid, from the rows left after everything else.
  function allocate(avail, gridded) {
    if (!gridded) return { crop: avail >= 4 ? Math.min(10, avail) : 0, k: 0 };
    if (avail < PIC_H) return { crop: 0, k: 0 };
    if (avail >= 20) return { crop: 10, k: Math.floor((avail - 10) / PIC_H) };
    let k = 2;
    let crop = avail - k * PIC_H;
    if (crop < 6) { k = 1; crop = Math.min(10, avail - PIC_H); }
    return { crop: crop >= 4 ? crop : 0, k };
  }

  function draw(width) {
    const w = Math.max(1, Math.floor(Number(width)) || 1);
    if (!fb) {                                              // wrapped fixed lines (narrow pane) take more rows than counted: give the overflow back
      let out;
      overflow = 0;
      for (let i = 0; i < 4; i++) {
        out = build(w, null);
        const extra = out.length - terminalRows();
        if (extra <= 0 || terminalRows() < 20) break;
        overflow += extra;
      }
      return out;
    }
    const gridded = !free && (sections[section] === 'base' || sections[section] === 'states') && w >= TILE_MIN;
    const probe = build(w, { measure: true, crop: 0, k: 0, gridded });          // everything except the picture rows
    const plan = allocate(terminalRows() - probe.length, gridded);
    return build(w, { measure: false, crop: w >= 8 ? plan.crop : 0, k: plan.k, gridded });
  }

  function build(w, lay) {
    const lines = [];
    const add = (text, prefix = ' ') => {
      const room = Math.max(1, w - lib.visibleWidth(prefix));
      for (const line of lib.wrapTextWithAnsi(String(text), room)) lines.push(prefix + line);
    };
    lines.push(t('accent', '─'.repeat(w)));
    const heading = question || `Which rune is this? (column ${prepared.col ?? '?'}, row ${prepared.row ?? '?'} of the board)`;
    add(bold(heading));
    const fit = (value, room) => { const file = String(value || '(none)'); return file.length > room ? '…' + file.slice(-(room - 1)) : file; };   // the end of a long path: it must not push the form over the pane
    if (!fb) add(t('muted', `frame: ${fit(prepared.frame || '(unknown)', Math.max(8, (w < 80 ? 1 : 2) * w - 7))}`));
    if (fb) {                                              // one short line: the pane has few rows
      add(t('muted', `crop:  ${fit(prepared.crop, Math.max(8, w - 36 - 18))}   [o] open   [pictures: ${mode}, ${terminalRows()} rows]`));
    } else {                                               // issue #72: a path of 92 characters or more took a fifth line of a 40-column pane
      const rest = `   [o] open in the default viewer   [pictures: ${mode}, ${terminalRows()} rows]`;
      add(t('muted', `crop:  ${fit(prepared.crop, Math.max(8, 3 * w - 7 - rest.length))}${rest}`));
    }
    let drawn = false;
    if (fb) {
      if (lay.crop >= 4 && cropBuffer) {
        const pic = halfPicture('crop', cropBuffer, Math.max(1, Math.min(lay.crop * 2, w - 1)), lay.crop);
        if (pic) { for (const line of pic.lines) lines.push(line); drawn = true; }
        else imageNote = 'the crop image could not be drawn';
      }
    } else {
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
      if (!drawn && imageData && !wantRows && !imageNote) imageNote = 'the pane is too short for a picture';
    }
    if (!drawn) add(t('warning', `(no inline image: ${imageNote || (mode === 'off' ? 'pictures are off (ASK_USER_PICTURES=off)' : fb && cropBuffer && !lay.measure ? 'the pane is too short for a picture' : 'this terminal shows none')}; open the crop with [o] or from the path above)`));
    const name = sections[section];
    const stepText = (sec, i) => `${i === section ? t('accent', '>') : ' '} ${i + 1} ${SHORT_TITLES[sec]}: ${stepValue(sec)}`;
    { for (const row of pack(sections.map(stepText), w, lib.visibleWidth)) add(row, ''); }   // progress at a glance, packed in few rows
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
      if (!free && !missed.length) {   // work order 86: tell the user what will happen to the answer before it is stored
        const hold = logic.holdNote({ states, handling }, form);
        if (hold) {
          add(t('warning', bold(hold.replace(/^held: /, 'HELD: '))));
          add(t('warning', 'The answer will be STORED with your words, but HELD: it is not trained, not shown as a state example and opens no rule of the gate. Tab back to the states to rename it (plain letters, digits, underscore) and pick a known handling.'));
        }
      }
      if (!free) add(`remarks: ${form.remarks || '-'}`);
      if (message) add(t('error', message));
      cancelLine();
      add(t('dim', 'Enter stores the answer, Tab goes back, Esc cancels (asks first)'));
    } else if (name === 'remarks') {
      if (typing) { showEditor(); typingHint(); } else {
        add(form.remarks || t('dim', '(no remark)'));
        add(t('dim', 'Enter continues, e = edit the remark, Tab moves on, Esc cancels (asks first)'));
      }
      if (message) add(t('error', message));
      cancelLine();
    } else {
      const items = listFor(name);
      if (!items.length) add(t('warning', `No ${name} choices were provided. Press Esc and answer on the review page.`));
      const tiled = fb && lay.gridded && (lay.measure || lay.k >= 1) && items.length;
      gridInfo = { k: 0, columns: 1 };
      if (tiled) drawTiles(lines, name, w, lay.k, lay.measure);
      else {
        const shown = fb && !lay.gridded ? Math.max(1, items.length) : listRows();
        const first = Math.max(0, Math.min(cursor - Math.floor(shown / 2), items.length - shown));
        const last = Math.min(items.length, first + shown);
        items.slice(first, first + shown).forEach((entry, offset) => {
          const index = first + offset;
          const mark = name === 'states' ? (form.states.includes(entry) ? '[x] ' : '[ ] ') : form[name] === entry ? '(*) ' : '( ) ';
          add((index === cursor ? t('accent', '> ') : '  ') + mark + entry, '');
        });
        if (items.length > shown) add(t('dim', `${first + 1}–${last} of ${items.length}${first > 0 ? ', ↑ more above' : ''}${last < items.length ? ', ↓ more below' : ''}`));
      }
      if (name === 'states') {
        add(`ticked: ${tickedText() || t('warning', '(none yet)')}`);
        if (!typing && items.length) {                      // the state under the cursor: title, description, example
          const state = items[cursor];
          const si = infoOf(state);
          const data = exampleData(state);
          if (fb) {                                         // the picture is in the grid: keep the detail to a title line and the description
            const caption = data ? (si.caption || 'example') : (si.caption || 'No example yet');
            add(t('accent', bold(`${si.title || state}${form.states.includes(state) ? ' [ticked]' : ''}`)) + t('dim', ` — ${caption}`));
            add(typeof si.hint === 'string' && si.hint ? si.hint : t('dim', '(no description)'));
            if (choiceLine(state)) add(t('accent', choiceLine(state)));
          } else {
            add(t('accent', bold(`${si.title || state}${form.states.includes(state) ? ' [ticked]' : ''}`)));
            add(typeof si.hint === 'string' && si.hint ? si.hint : t('dim', '(no description)'));
            const rows = data && mode === 'inline' ? exampleRows() : 0;
            let shownImage = false;
            if (rows) {
              try {
                const key = `${state}:${rows}`;
                if (!exampleImages[key]) exampleImages[key] = new lib.Image(data, 'image/png', { fallbackColor: (x) => t('muted', x) }, { maxWidthCells: 16, maxHeightCells: rows, filename: `${state}.png` });
                for (const line of exampleImages[key].render(w)) lines.push(line);
                shownImage = true;
              } catch (_) { /* a corrupt example: fall back to the text line */ }
            }
            if (!shownImage) add(t(data && !rows ? 'warning' : 'dim', data ? `${si.caption || 'example'}: ${rows || mode !== 'inline' ? '' : 'picture hidden: pane too short, '}press [o] to open the example picture` : (si.caption || 'No example yet')));
            else add(t('dim', `${si.caption || 'example'}   [o] opens it in the viewer, [c] the crop`));
            if (choiceLine(state)) add(t('accent', choiceLine(state)));
            add(t('dim', '"new" = a state that is NOT in this list: look through the whole list first'));
          }
        }
      }
      if (typing) { showEditor(); typingHint(); }
      if (message) add(t('error', message));
      cancelLine();
      if (!typing) {
        const more = typeof sheet === 'function' ? ', [a] sheet of all pictures' : '';
        const move = fb && lay.gridded && lay.k >= 1 && gridInfo.columns > 1 ? '↑↓ move, ←→ column' : '↑↓ move';
        add(t('dim', name === 'states' ? `${move}, Space toggles, Enter next, Tab sections${more}, Esc cancels (asks first)` : `${move}, Enter selects and continues, Tab sections${more}, Esc cancels (asks first)`));
      }
    }
    if (typeof prepared.judge_line === 'string' && prepared.judge_line) add(t('muted', prepared.judge_line));   // work order 79: which judge mode is in force, and why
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

/**
 * The confirm view of the ask_user tool (work order 76): ONE provisional answer of the judge model, with the picture of the rune.
 * Keys: c = correct (it becomes the user's answer and trains now), w = wrong (the normal form follows): both need Enter as a second step;
 * s = skip, o = open the crop, Esc = stop the session (nothing changes). `done` gets 'correct', 'wrong', 'skip', 'quit' or { error }.
 * Same rules as makeForm: render() and handleInput() never throw; the picture is inline when the terminal draws images, else half blocks.
 * @param p one item of `pane_answer.py pending` (key, base, states, handling, confidence, reason, model, uses, crop, frame, col, row)
 *          plus position { n, total } (optional)
 */
function makeConfirm(lib, tui, theme, done, p, open) {
  const item = p && typeof p === 'object' ? p : {};
  const t = (color, text) => { try { return theme.fg(color, text); } catch (_) { return text; } };
  const bold = (text) => { try { return theme.bold(text); } catch (_) { return text; } };
  const truecolor = halfblock.isTruecolor(lib.colorterm !== undefined ? lib.colorterm : process.env.COLORTERM);
  let finished = false;
  let failure = null;
  let chosen = null;                                  // 'correct' or 'wrong' after the key; Enter confirms it (a stray key settles nothing)
  let cache;
  let cacheWidth;
  let image;
  let buffer = null;
  let mode = 'off';
  let note = '';
  try {
    const caps = lib.getCapabilities && lib.getCapabilities();
    mode = pictureMode(caps, lib.env || process.env);
    if (item.crop) buffer = fs.readFileSync(item.crop);
  } catch (_) { note = 'the crop image could not be read'; }
  const terminalRows = () => {
    const rows = Number(tui && tui.terminal && tui.terminal.rows);
    return Number.isFinite(rows) && rows > 0 ? Math.floor(rows) : 30;
  };
  const finish = (value) => {
    if (finished) return;
    finished = true;
    try { done(value); } catch (_) { /* the caller is gone */ }
  };
  const refresh = () => { cache = undefined; try { tui.requestRender(); } catch (_) { /* a closing tui */ } };

  function draw(width) {
    const w = Math.max(1, Math.floor(Number(width)) || 1);
    const lines = [];
    const add = (text, prefix = ' ') => {
      for (const line of lib.wrapTextWithAnsi(String(text), Math.max(1, w - lib.visibleWidth(prefix)))) lines.push(prefix + line);
    };
    const position = item.position && item.position.total ? ` (${item.position.n} of ${item.position.total})` : '';
    lines.push(t('accent', '─'.repeat(w)));
    add(bold(`The judge model answered a rune question${position}: is it correct?`));
    add(t('muted', `column ${item.col ?? '?'}, row ${item.row ?? '?'}   frame: ${item.frame || '(unknown)'}   [pictures: ${mode}]`));
    const rows = Math.max(0, Math.min(12, terminalRows() - 14));
    let drawn = false;
    if (buffer && rows >= 4 && mode !== 'off') {
      try {
        if (mode === 'inline') {
          image = image || new lib.Image(buffer.toString('base64'), 'image/png', { fallbackColor: (x) => t('muted', x) }, { maxWidthCells: 22, maxHeightCells: rows, filename: 'crop.png' });
          for (const line of image.render(w)) lines.push(line);
        } else {
          const picture = halfblock.render(buffer, Math.max(1, Math.min(rows * 2, w - 1)), rows, truecolor);
          for (const line of picture.lines) lines.push(line);
        }
        drawn = true;
      } catch (_) { image = undefined; note = 'the crop image could not be drawn'; }
    }
    if (!drawn) add(t('warning', `(no picture: ${note || (mode === 'off' ? 'pictures are off' : 'the pane is too short')}; open the crop with [o]: ${item.crop || '(none)'})`));
    const states = Array.isArray(item.states) ? item.states.join(', ') : '-';
    add(bold(`${item.model || 'judge'} says: type ${item.base}; states ${states}; handling ${item.handling}`));
    add(`confidence ${Number(item.confidence).toFixed(2)}. ${item.reason || ''}`);
    add(t('dim', `Provisional: not your answer, it trains nothing until you confirm it. Moves that used it so far: ${item.uses ?? 0}.`));
    add(t('dim', `The judge was told: ${item.enemy_skill || 'only the pictures and the fixed rules (no enemy skill text)'}`));
    if (chosen) add(t('warning', bold(chosen === 'correct' ? 'Enter = YES, this is correct: it becomes your answer and trains now. Any other key goes back.' : 'Enter = YES, this is wrong: the judge answer stops and you answer next. Any other key goes back.')));
    else add(t('accent', 'c = correct (then Enter)   w = wrong (then Enter)   s = skip   o = open the crop   Esc = stop'));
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
      cache = [t('error', `ask_user confirm error: ${String(e && e.message || e)}`.slice(0, Math.max(1, w * 3))), t('dim', 'Press any key: the answers stay provisional (use the review page: http://127.0.0.1:8765/provisional).')];
    }
    cacheWidth = w;
    return cache;
  }

  return {
    render,
    handleInput(data) {
      try {
        if (failure) return finish({ error: String(failure && failure.message || failure) });
        const key = String(data);
        if (chosen) {                                    // the second step: Enter confirms, any other key goes back
          if (lib.matchesKey(key, lib.Key.enter)) finish(chosen);
          else { chosen = null; refresh(); }
          return undefined;
        }
        if (key === 'c') { chosen = 'correct'; refresh(); }
        else if (key === 'w') { chosen = 'wrong'; refresh(); }
        else if (key === 's') finish('skip');
        else if (key === 'o') { if (item.crop) open(item.crop); }
        else if (lib.matchesKey(key, lib.Key.escape)) finish('quit');
        return undefined;
      } catch (e) { failure = failure || e; refresh(); return undefined; }
    },
    invalidate() { cache = undefined; },
  };
}

module.exports = { VERSION: logic.VERSION, makeForm, makeConfirm, pictureMode };
