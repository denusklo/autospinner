// Tests the REAL render() and key handling of the ask_user form (form.js) with a fake TUI and theme, at several
// widths, for malformed parameters. A throw in render kills the whole pi session, so none may escape.
// Runs against a small fake pi-tui and, when pi's own pi-tui is installed, against the real one too.
// Run: node .pi/extensions/ask-user/test-form.js
'use strict';
const assert = require('node:assert/strict');
const { execSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { makeForm } = require('./form.js');

const KEYS = { esc: '\x1b', enter: '\r', down: '\x1b[B', up: '\x1b[A', tab: '\t', shiftTab: '\x1b[Z', space: ' ' };
const WIDTHS = [0, 1, 2, 5, 12, 40, 80, 200];

// ---- fake pi-tui -------------------------------------------------------------------------------------------
const fakeLib = (images) => ({
  Key: { escape: 'esc', enter: 'enter', tab: 'tab', up: 'up', down: 'down', shift: (k) => 'shift+' + k },
  matchesKey: (data, key) => ({ esc: KEYS.esc, enter: KEYS.enter, tab: KEYS.tab, up: KEYS.up, down: KEYS.down, 'shift+tab': KEYS.shiftTab }[key] === data),
  visibleWidth: (s) => String(s).replace(/\x1b\[[0-9;]*m/g, '').length,
  wrapTextWithAnsi: (text, width) => {
    const out = [];
    for (const raw of String(text).split('\n')) {
      let rest = raw;
      do { out.push(rest.slice(0, Math.max(1, width))); rest = rest.slice(Math.max(1, width)); } while (rest.length);
    }
    return out;
  },
  getCapabilities: () => ({ images: images ? 'kitty' : null }),
  Image: class { constructor(data) { this.rows = data.length ? ['<image>'] : []; } render() { return this.rows; } },
  Editor: class {
    constructor() { this.text = ''; this.onSubmit = null; }
    getText() { return this.text; }
    setText(t) { this.text = t; }
    handleInput(d) { if (d === KEYS.enter) this.onSubmit(this.text); else if (d.length === 1 && d >= ' ') this.text += d; }
    render(w) { return ['> ' + this.text.slice(0, Math.max(1, w - 4))]; }
  },
});
const theme = { fg: (_c, s) => s, bold: (s) => s };
const tui = { requestRender() {}, terminal: { rows: 40, columns: 100 } };

const PREPARED = {
  key: 'a'.repeat(64), kind: 'cells', col: 2, row: 0, question: null, frame: 'C:/x/frame.png', crop: 'C:/x/crop.png', summary: 'C:/x/q.md',
  bases: ['water', 'fire', 'wood', 'light', 'dark', 'heart', 'unknown'], states: ['normal', 'enhanced', 'new'],
  handling: ['normal (no special rule)', 'must clear', 'unknown'],
};
const crop = path.join(os.tmpdir(), 'ask-user-test-crop.png');
fs.writeFileSync(crop, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64'));
const corrupt = path.join(os.tmpdir(), 'ask-user-test-corrupt.png');
fs.writeFileSync(corrupt, Buffer.from('89504e470d0a1a0a', 'hex'));   // a signature and nothing else

let count = 0;
function suite(name, lib) {
  const open = (list) => (f) => list.push(f);
  function make(prepared, options, tag = {}) {
    const result = { value: undefined, calls: 0, opened: [] };
    const comp = makeForm({ ...lib, ...tag }, tui, theme, (v) => { result.value = v; result.calls += 1; }, prepared, options, open(result.opened));
    result.comp = comp;
    result.send = (...keys) => keys.forEach((k) => comp.handleInput(KEYS[k] ?? k));
    return result;
  }
  function renders(r, label) {
    for (const w of WIDTHS) {
      const lines = r.comp.render(w);
      assert.ok(Array.isArray(lines) && lines.length > 0, `${name} ${label} width ${w}: lines`);
      assert.ok(lines.every((l) => typeof l === 'string'), `${name} ${label} width ${w}: strings`);
    }
  }
  function test(label, fn) { fn(); count += 1; console.log(`PASS [${name}] ${label}`); }

  test('rune question without options: every section renders at every width and the keys fill the form', () => {
    const r = make({ ...PREPARED, crop }, undefined);
    renders(r, 'base');
    r.send('down', 'enter'); renders(r, 'states');       // fire
    r.send('space', 'enter'); renders(r, 'handling');    // normal
    r.send('enter'); renders(r, 'remarks');              // first handling; the remark editor opens
    for (const ch of 'glows') r.send(ch);
    r.send('enter'); renders(r, 'confirm');
    r.send('enter');
    assert.equal(r.calls, 1);
    assert.equal(r.value.error, undefined, 'form error: ' + r.value.error);
    assert.deepEqual([r.value.base, r.value.states, r.value.handling, r.value.remarks], ['fire', ['normal'], 'normal (no special rule)', 'glows']);
  });

  test('THE CRASH: a rune cell with a question text and NO options renders and takes a typed answer', () => {
    const r = make({ ...PREPARED, question: 'What is under the GO tag?', crop }, undefined);
    renders(r, 'answer');
    const text = r.comp.render(80).join('\n');
    assert.match(text, /What is under the GO tag/);
    assert.match(text, /Type an answer/);
    r.send('enter');                                      // the only entry is the typing entry
    for (const ch of 'heart') r.send(ch);
    r.send('enter'); renders(r, 'confirm');
    r.send('enter');
    assert.equal(r.value.answer, 'heart');
  });

  test('a decision with options: choose one, or type another answer', () => {
    const r = make({ ...PREPARED, kind: 'cells', question: 'Retry?', crop }, ['yes', 'no']);
    renders(r, 'options');
    r.send('down', 'enter', 'enter');
    assert.equal(r.value.answer, 'no');
    const t = make({ ...PREPARED, question: 'Retry?', crop }, ['yes', 'no']);
    t.send('down', 'down', 'enter');
    for (const ch of 'maybe') t.send(ch);
    t.send('enter', 'enter');
    assert.equal(t.value.answer, 'maybe');
  });

  test('a decision without options, an empty list and a non-list all behave the same', () => {
    for (const options of [undefined, null, [], 'yes', 7, { a: 1 }, [1, 2], [null]]) {
      const r = make({ ...PREPARED, question: 'Go?', crop }, options);
      renders(r, 'no options ' + JSON.stringify(options));
      assert.match(r.comp.render(60).join('\n'), /Type an answer/);
    }
  });

  test('long question, long options and long remarks wrap and never overflow the lines or throw', () => {
    const long = 'word '.repeat(600);
    const r = make({ ...PREPARED, question: long, crop }, [long, 'x'.repeat(500)]);
    renders(r, 'long');
    for (const w of [20, 40, 80]) assert.ok(r.comp.render(w).length < 3000);
    r.send('enter'); renders(r, 'long confirm');
  });

  test('a missing or unreadable crop shows the path and the viewer hint instead of an image', () => {
    for (const bad of ['C:/does/not/exist.png', '', undefined, null]) {
      const r = make({ ...PREPARED, crop: bad }, undefined, {});
      renders(r, 'missing crop ' + bad);
      assert.match(r.comp.render(80).join('\n'), /no inline image|image/);
    }
    const r = make({ ...PREPARED, crop }, undefined);
    r.send('o');
    assert.deepEqual(r.opened, [crop]);                                  // [o] opens the crop in the viewer
    assert.equal(make({ ...PREPARED, crop: '' }, undefined).opened.length, 0);
  });

  test('the form fits the pane: a short terminal drops the picture, a tall one gets one capped in height', () => {
    if (!lib.getCapabilities().images) return;          // only meaningful where the terminal draws images
    const heights = [];
    const spy = { ...lib, Image: class { constructor(d, m, th, o) { heights.push(o.maxHeightCells); } render() { return ['<image>']; } } };
    const make2 = (rows) => makeForm(spy, { requestRender() {}, terminal: { rows, columns: 100 } }, theme, () => {}, { ...PREPARED, crop }, undefined, () => {});
    const short = make2(12);
    assert.match(short.render(80).join(String.fromCharCode(10)), /too short|no inline image/);
    assert.deepEqual(heights, []);                                      // no picture at 12 rows
    const tall = make2(53);
    tall.render(80);
    assert.ok(heights.length === 1 && heights[0] >= 4 && heights[0] <= 14, JSON.stringify(heights));
    const medium = make2(26);
    medium.render(80);
    assert.ok(heights[1] === undefined || heights[1] <= 14);
    for (const rows of [0, -5, NaN, undefined, 1000]) assert.doesNotThrow(() => make2(rows).render(80));
  });

  test('a corrupt crop image degrades to the path line and the form still works', () => {
    const r = make({ ...PREPARED, crop: corrupt }, undefined);
    renders(r, 'corrupt crop');
    assert.match(r.comp.render(80).join(String.fromCharCode(10)), /crop:/);
    r.send('down', 'enter');
    assert.match(r.comp.render(80).join(String.fromCharCode(10)), /Rune states/);
  });

  test('malformed prepared data never throws: empty object, null, missing lists, odd types', () => {
    for (const prepared of [{}, null, undefined, 'x', 5, { bases: 'water' }, { bases: [], states: null, handling: {} }, { ...PREPARED, bases: [1, 2] }, { ...PREPARED, col: undefined, row: undefined }]) {
      const r = make(prepared, undefined);
      renders(r, JSON.stringify(prepared));
      for (const k of ['down', 'enter', 'down', 'space', 'enter', 'enter', 'enter', 'tab', 'shiftTab', 'up', 'x', '\x00', '', 'o']) r.send(k);
      renders(r, 'after keys ' + JSON.stringify(prepared));
    }
  });

  test('confirm refuses an incomplete form with a message and keeps the form open', () => {
    const r = make({ ...PREPARED, crop }, undefined);
    r.send('tab', 'tab', 'tab', 'tab');                    // to the confirm section
    r.send('enter');
    assert.equal(r.calls, 0);
    assert.match(r.comp.render(80).join('\n'), /rune type|Choose/i);
  });

  test('Esc needs a confirmation: a first Esc only asks, any other key goes on, a second Esc cancels', () => {
    const r = make({ ...PREPARED, crop }, undefined);
    r.send('esc');
    assert.equal(r.calls, 0);
    assert.match(r.comp.render(80).join('\n'), /Press Esc again to cancel the question, any other key to go on/);
    r.send('x');                                          // any other key: go on, the key is not used
    assert.equal(r.calls, 0);
    assert.doesNotMatch(r.comp.render(80).join('\n'), /Press Esc again/);
    r.send('down', 'esc', 'down');                        // a key after the question goes on, too
    assert.equal(r.calls, 0);
    r.send('esc', 'esc');
    assert.equal(r.value, null);
    const t = make({ ...PREPARED, question: 'q', crop }, undefined);
    t.send('enter', 'a', 'esc');                          // typing: Esc only stops typing
    assert.equal(t.calls, 0);
    assert.doesNotMatch(t.comp.render(80).join('\n'), /Press Esc again/);
    t.send('esc');                                        // now Esc asks
    assert.equal(t.calls, 0);
    t.send('esc');
    assert.equal(t.value, null);
  });

  test('typing a new state shows a label and its own key hints, not the list hints', () => {
    const r = make({ ...PREPARED, crop, states: ['normal', 'locked', 'new'] }, undefined);
    r.send('down', 'enter', 'down', 'down', 'space');       // type, then on the states list: tick 'new'
    const text = r.comp.render(100).join('\n');
    assert.match(text, /Type the name of the new state/);
    assert.match(text, /Enter = keep/);
    assert.match(text, /Esc = stop typing/);
    assert.doesNotMatch(text, /Space toggles/);
    for (const ch of 'mine') r.send(ch);
    r.send('enter');
    const after = r.comp.render(100).join('\n');
    assert.doesNotMatch(after, /Type the name of the new state/);
    assert.match(after, /Space toggles/);
    assert.match(after, /ticked: new \[mine\]/);
  });

  test('remarks and free-text answers also switch to a typing hint', () => {
    const q = make({ ...PREPARED, question: 'q', crop }, undefined);
    q.send('enter');
    assert.match(q.comp.render(100).join('\n'), /Type your answer[\s\S]*Typing: Enter = keep the answer, Esc = stop typing/);
    const r = make({ ...PREPARED, crop }, undefined);
    r.send('tab', 'tab', 'tab');                          // the remark editor opens by itself
    const text = r.comp.render(100).join('\n');
    assert.match(text, /Type a remark/);
    assert.match(text, /Typing: Enter = keep and continue/);
    assert.doesNotMatch(text, /↑↓ move/);
  });

  test('an empty name for "new" (Enter or Esc) unticks new with a message', () => {
    for (const leave of ['enter', 'esc']) {
      const r = make({ ...PREPARED, crop, states: ['normal', 'locked', 'new'] }, undefined);
      r.send('down', 'enter', 'down', 'down', 'space', leave);
      const text = r.comp.render(100).join('\n');
      assert.match(text, /"new" was unticked/, leave);
      assert.match(text, /ticked: \(none yet\)/, leave);
    }
  });

  test('a long states list shows its position, a more-marker and an always visible ticked summary', () => {
    const many = Array.from({ length: 26 }, (_, i) => (i === 25 ? 'new' : `state${i}`));
    many[0] = 'normal'; many[5] = 'locked';
    const r = make({ ...PREPARED, crop, states: many }, undefined);
    r.send('down', 'enter');                              // the states list
    let text = r.comp.render(100).join('\n');
    assert.match(text, /1–\d+ of 26, ↓ more below/);
    assert.doesNotMatch(text, /↑ more above/);
    r.send('down', 'down', 'down', 'down', 'down', 'space');          // tick 'locked'
    for (let i = 0; i < 20; i++) r.send('down');
    text = r.comp.render(100).join('\n');
    assert.match(text, /\d+–26 of 26, ↑ more above/);
    assert.match(text, /ticked: locked/);                 // still visible although 'locked' scrolled out
    assert.ok(!text.includes('[x] locked'), 'locked is out of view');
  });

  test('the step overview shows all steps with their values; confirm lists what is missing in plain words', () => {
    const r = make({ ...PREPARED, crop }, undefined);
    let text = r.comp.render(100).join('\n');
    for (const label of ['1 Type:', '2 States:', '3 Handling:', '4 Remarks:', '5 Confirm:']) assert.ok(text.includes(label), label);
    assert.match(text, /1 Type: \(missing\)/);
    r.send('down', 'enter', 'space', 'enter');            // fire, normal
    text = r.comp.render(100).join('\n');
    assert.match(text, /1 Type: fire/);
    assert.match(text, /2 States: normal/);
    assert.match(text, /3 Handling: \(missing\)/);
    r.send('tab', 'tab');                                 // handling skipped: to confirm via remarks
    text = r.comp.render(100).join('\n');
    assert.match(text, /Still missing:/);
    assert.match(text, /the handling rule is not chosen/);
    r.send('enter');
    assert.equal(r.calls, 0);
    const empty = make({ ...PREPARED, crop }, undefined);
    empty.send('tab', 'tab', 'tab', 'tab');
    const t2 = empty.comp.render(100).join('\n');
    assert.match(t2, /the rune type is not chosen/);
    assert.match(t2, /no rune state is ticked/);
    assert.match(t2, /the handling rule is not chosen/);
    const free = make({ ...PREPARED, question: 'q', crop }, undefined);
    assert.match(free.comp.render(100).join('\n'), /1 Answer: \(missing\)/);
    free.send('tab');
    assert.match(free.comp.render(100).join('\n'), /no answer given yet/);
  });

  test('a correction starts from the saved answer (type, states incl. a custom state, handling, remarks)', () => {
    const existing = { base: 'wood', states: ['locked', 'my_state'], handling: 'must clear', remarks: 'was wrong', answer: '' };
    const r = make({ ...PREPARED, crop, states: ['normal', 'locked', 'new'], existing_answer: existing }, undefined);
    const text = r.comp.render(100).join('\n');
    assert.match(text, /1 Type: wood/);
    assert.match(text, /2 States: locked, new \[my_state\]/);
    assert.match(text, /3 Handling: must clear/);
    assert.match(text, /4 Remarks: was wrong/);
    r.send('tab', 'tab', 'tab', 'tab');
    r.send('enter');
    assert.equal(r.calls, 1);
    assert.deepEqual([r.value.base, r.value.states, r.value.handling, r.value.new_state, r.value.remarks], ['wood', ['locked', 'new'], 'must clear', 'my_state', 'was wrong']);
    const f = make({ ...PREPARED, question: 'q', crop, existing_answer: { answer: 'heart' } }, undefined);
    assert.match(f.comp.render(100).join('\n'), /1 Answer: heart/);
    for (const bad of [{ base: 'metal', states: 'x', handling: 7 }, 'x', 5, []]) assert.doesNotThrow(() => make({ ...PREPARED, crop, existing_answer: bad }, undefined).comp.render(80));
  });

  test('the states step shows title, description and example of the state under the cursor; o opens it, c the crop', () => {
    const info = {
      normal: { title: 'Normal', hint: 'Plain color symbol.', caption: 'Verified: normal', image: crop },
      locked: { title: 'Locked', hint: 'The rune has a lock shimmer.', caption: 'No example yet', image: null },
      new: { title: 'New', hint: 'A visible mark is not on this list.', caption: 'No example yet', image: null },
    };
    const heights = [];
    const spy = { ...lib, Image: class { constructor(d, m, th, o) { this.o = o; heights.push([o.filename, o.maxHeightCells]); } render() { return ['<state-image ' + this.o.filename + '>']; } } };
    const tall = { requestRender() {}, terminal: { rows: 53, columns: 100 } };
    const opened = [];
    const comp = makeForm(spy, tall, theme, () => {}, { ...PREPARED, crop, states: ['normal', 'locked', 'new'], state_info: info }, undefined, (f) => opened.push(f));
    const send = (...keys) => keys.forEach((k) => comp.handleInput(KEYS[k] ?? k));
    send('down', 'enter');                                  // the states step, cursor on 'normal'
    let text = comp.render(100).join('\n');
    assert.match(text, /Normal/);
    assert.match(text, /Plain color symbol\./);
    assert.match(text, /Verified: normal/);
    if (lib.getCapabilities().images) {
      assert.match(text, /<state-image normal\.png>/);
      assert.ok(heights.some(([name, rows]) => name === 'normal.png' && rows >= 4 && rows <= 8), JSON.stringify(heights));
    }
    send('o'); send('c');
    assert.deepEqual(opened, [crop, crop]);                 // 'normal' example is the crop file here; c opens the crop
    send('down');
    text = comp.render(100).join('\n');
    assert.match(text, /Locked/);
    assert.match(text, /lock shimmer/);
    assert.match(text, /No example yet/);
    assert.doesNotMatch(text, /<state-image locked/);
    opened.length = 0;
    send('o');                                              // no example: o falls back to the crop
    assert.deepEqual(opened, [crop]);
    send('space');
    assert.match(comp.render(100).join('\n'), /Locked \[ticked\]/);
    send('down', 'space');                                  // typing the new state: the description gives way to the editor
    const typingText = comp.render(100).join('\n');
    assert.match(typingText, /Type the name of the new state/);
    assert.doesNotMatch(typingText, /A visible mark is not on this list/);
  });

  test('malformed state_info never throws and the states step still works', () => {
    for (const bad of [null, 'x', 5, [], { normal: null }, { normal: { image: 7, hint: 3, title: {} } }, { normal: { image: 'C:/no/such.png', hint: 'h' } }, { normal: { image: corrupt, hint: 'h' } }]) {
      const r = make({ ...PREPARED, crop, state_info: bad }, undefined);
      r.send('down', 'enter', 'down', 'space', 'o', 'c');
      renders(r, 'state_info ' + JSON.stringify(bad));
      assert.match(r.comp.render(80).join('\n'), /Rune states/);
    }
  });

  test('done is called once even if keys keep arriving', () => {
    const r = make({ ...PREPARED, crop }, undefined);
    r.send('esc', 'esc', 'enter');
    assert.equal(r.calls, 1);
  });

  test('an internal error shows an error line, never throws, and the next key hands over to the review page', () => {
    const boom = { ...lib, Editor: class { constructor() { throw new Error('editor exploded'); } } };
    const r = make({ ...PREPARED, crop }, undefined, boom);
    const lines = r.comp.render(80);
    assert.match(lines.join('\n'), /form error: editor exploded/);
    assert.match(lines.join('\n'), /review page/);
    r.send('x');
    assert.deepEqual(r.value, { error: 'editor exploded' });
    assert.equal(r.calls, 1);
    const bad = make({ ...PREPARED, crop }, undefined, { wrapTextWithAnsi: () => { throw new Error('wrap failed'); } });
    for (const w of WIDTHS) assert.doesNotThrow(() => bad.comp.render(w));
    assert.match(bad.comp.render(80).join('\n'), /wrap failed/);
    const angry = makeForm(lib, tui, { fg: () => { throw new Error('theme'); }, bold: () => { throw new Error('theme'); } }, () => {}, { ...PREPARED, crop }, undefined, () => {});
    for (const w of WIDTHS) assert.doesNotThrow(() => angry.render(w));
  });

  test('a failing done callback or a throwing open callback do not escape', () => {
    const r = makeForm(lib, tui, theme, () => { throw new Error('gone'); }, { ...PREPARED, crop }, undefined, () => { throw new Error('no viewer'); });
    assert.doesNotThrow(() => r.handleInput('o'));
    assert.doesNotThrow(() => r.handleInput(KEYS.esc));
  });
}

async function realLib() {
  const candidates = [process.env.PI_TUI_DIST];
  try {
    const root = execSync('npm root -g', { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    candidates.push(path.join(root, '@earendil-works/pi-coding-agent/node_modules/@earendil-works/pi-tui/dist/index.js'));
  } catch (_) { /* no npm */ }
  for (const file of candidates.filter(Boolean)) {
    if (fs.existsSync(file)) return import(pathToFileURL(file).href);
  }
  return null;
}

(async () => {
  suite('fake pi-tui, no images', fakeLib(false));
  suite('fake pi-tui, images', fakeLib(true));
  const real = await realLib();
  if (real) {
    process.env.PI_IMAGE_PROTOCOL = 'kitty';
    suite('real pi-tui', { ...real, getCapabilities: real.getCapabilities });
  } else {
    console.log('SKIP real pi-tui not found (set PI_TUI_DIST to its dist/index.js)');
  }
  console.log(`ASK_USER_FORM PASS ${count}`);
})().catch((e) => { console.error(e); process.exit(1); });
