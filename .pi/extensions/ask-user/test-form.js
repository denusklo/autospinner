// Tests the REAL render() and key handling of the ask_user form (form.js) with a fake TUI and theme, at several
// widths, for malformed parameters. A throw in render kills the whole pi session, so none may escape.
// Runs against a small fake pi-tui and, when pi's own pi-tui is installed, against the real one too.
// Run: node .pi/extensions/ask-user/test-form.js
'use strict';
const assert = require('node:assert/strict');
const { execSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
// work order 106 (issue #74): every temporary file of this test goes below one folder that is removed when the test ends. The test works INSIDE that
// folder (process.chdir) and gives the form RELATIVE crop paths: the form prints the crop path and a path of 92 or more characters made the 40x30 pane one
// line too high (review 106, Medium), so the result must not depend on the length of TEMP (the runner adds a root of 17 characters).
const SCRATCH = require('fs').mkdtempSync(require('path').join(os.tmpdir(), 'scratch-'));
process.chdir(SCRATCH);
process.on('exit', () => { try { process.chdir(os.tmpdir()); require('fs').rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js is removed by the runner */ } });
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const zlib = require('node:zlib');
const { makeForm, makeConfirm } = require('./form.js');
const halfblock = require('./halfblock.js');

const KEYS = { esc: '\x1b', enter: '\r', down: '\x1b[B', up: '\x1b[A', tab: '\t', shiftTab: '\x1b[Z', space: ' ', left: '\x1b[D', right: '\x1b[C' };
const WIDTHS = [0, 1, 2, 5, 12, 40, 80, 200];

// ---- fake pi-tui -------------------------------------------------------------------------------------------
const fakeLib = (images) => ({
  Key: { escape: 'esc', enter: 'enter', tab: 'tab', up: 'up', down: 'down', left: 'left', right: 'right', shift: (k) => 'shift+' + k },
  matchesKey: (data, key) => ({ esc: KEYS.esc, enter: KEYS.enter, tab: KEYS.tab, up: KEYS.up, down: KEYS.down, left: KEYS.left, right: KEYS.right, 'shift+tab': KEYS.shiftTab }[key] === data),
  visibleWidth: (s) => String(s).replace(/\x1b\[[0-9;]*m/g, '').length,
  wrapTextWithAnsi: (text, width) => {
    const out = [];
    for (const raw of String(text).split('\n')) {
      let rest = raw;
      do { out.push(rest.slice(0, Math.max(1, width))); rest = rest.slice(Math.max(1, width)); } while (rest.length);
    }
    return out;
  },
  env: {},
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
const crop = 'ask-user-test-crop.png';
fs.writeFileSync(crop, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64'));
const corrupt = 'ask-user-test-corrupt.png';
fs.writeFileSync(corrupt, Buffer.from('89504e470d0a1a0a', 'hex'));   // a signature and nothing else

// A PNG for the tests (the decoder ignores CRCs): RGBA pixels (array or function), or a palette / grey variant.
function makePng(w, h, pixels, opts = {}) {
  const chunk = (type, data) => { const len = Buffer.alloc(4); len.writeUInt32BE(data.length); return Buffer.concat([len, Buffer.from(type, 'latin1'), data, Buffer.alloc(4)]); };
  const head = Buffer.alloc(13);
  head.writeUInt32BE(w, 0); head.writeUInt32BE(h, 4); head[8] = 8;
  let raw;
  let extra = [];
  if (opts.palette) {
    head[9] = 3;
    extra = [chunk('PLTE', Buffer.from(opts.palette.flat()))];
    raw = Buffer.from([0, ...opts.indices]);
  } else if (opts.grey) {
    head[9] = 0;
    const v = opts.grey;
    raw = Buffer.from([opts.filter || 0, ...v.map((x, i) => (opts.filter === 1 ? (x - (v[i - 1] || 0)) & 255 : x))]);
  } else {
    head[9] = 6;
    const rows = [];
    for (let y = 0; y < h; y++) {
      const row = [0];
      for (let x = 0; x < w; x++) row.push(...(typeof pixels === 'function' ? pixels(x, y) : pixels[y * w + x]));
      rows.push(Buffer.from(row));
    }
    raw = Buffer.concat(rows);
  }
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk('IHDR', head), ...extra, chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}
// A coloured test picture on disk (a gradient, so that scaling has something to average), returns its path.
function colourPng(name, r, g, b, size = 32) {
  const file = `ask-user-test-${name}.png`;
  fs.writeFileSync(file, makePng(size, size, (x, y) => [(r + x * 3) & 255, (g + y * 3) & 255, b & 255, 255]));
  return file;
}

const NL = String.fromCharCode(10);
let count = 0;
const pending = [];
function suite(name, lib) {
  const noImagesAtTop = () => !lib.getCapabilities().images;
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
  function test(label, fn) {
    const result = fn();
    const finish = () => { count += 1; console.log(`PASS [${name}] ${label}`); };
    if (result && typeof result.then === 'function') pending.push(result.then(finish));   // an async test: awaited at the end
    else finish();
  }

  // ---- work order 79: the footer says which judge mode is in force and why --------------------------------------------------------
  test('the form shows the judge mode line at the bottom at every width, and without it nothing changes', () => {
    const line = 'Judge mode: first (emulator class; judge-policy.json sets it for the emulator class).';
    const withLine = make({ ...PREPARED, crop, judge_line: line }, []);
    renders(withLine, 'judge line');
    const lines = withLine.comp.render(100);
    const joined = lines.join(NL);
    assert.match(joined, /Judge mode: first \(emulator class; judge-policy\.json sets it for the emulator class\)/);
    const last = lines.length - 1;
    assert.match(lines[last - 1], /Judge mode: first/, 'the line is the last line before the closing rule');
    const plain = make({ ...PREPARED, crop }, []);
    assert.doesNotMatch(plain.comp.render(100).join(NL), /Judge mode/);
    assert.ok(withLine.comp.render(100).length <= 40, 'the line takes a row from the picture, never from the controls (the pane has 40 rows)');
    for (const bad of [42, null, '', {}, ['x']]) renders(make({ ...PREPARED, crop, judge_line: bad }, []), 'bad judge line');
    withLine.send('esc');
    assert.match(withLine.comp.render(100).join(NL), /Judge mode: first/);
  });

  // ---- work order 76: the confirm view of a provisional judge answer ----------------------------------------------------------
  const PENDING = { key: 'a'.repeat(64), col: 3, row: 1, frame: 'C:/x/frame.png', crop, model: 'anthropic/claude-opus-5-5', base: 'fire', states: ['normal'],
    handling: 'normal (no special rule)', confidence: 0.93, reason: 'A plain red rune.', uses: 2, position: { n: 1, total: 3 } };
  function confirmView(item, tag = {}) {
    const result = { value: undefined, calls: 0, opened: [] };
    const comp = makeConfirm({ ...lib, ...tag }, tui, theme, (v) => { result.value = v; result.calls += 1; }, item, open(result.opened));
    result.comp = comp;
    result.send = (...keys) => keys.forEach((k) => comp.handleInput(KEYS[k] ?? k));
    return result;
  }
  test('confirm view: the judge answer, its confidence and the word provisional are drawn at every width; no throw', () => {
    const r = confirmView(PENDING);
    for (const w of WIDTHS) {
      const lines = r.comp.render(w);
      assert.ok(Array.isArray(lines) && lines.length > 0 && lines.every((l) => typeof l === 'string'), `width ${w}`);
    }
    const text = r.comp.render(100).join('\n');
    assert.match(text, /anthropic\/claude-opus-5-5 says: type fire; states normal; handling normal \(no special rule\)/);
    assert.match(text, /confidence 0\.93/);
    assert.match(text, /Provisional: not your answer/);
    assert.match(text, /Moves that used it so far: 2/);
    assert.match(text, /\(1 of 3\)/);
    assert.match(text, /column 3, row 1/);
    assert.equal(r.calls, 0);
  });
  test('confirm view: c and w need Enter as a second step; s and Esc end at once; o opens the crop; other keys change nothing', () => {
    for (const [key, verdict] of [['c', 'correct'], ['w', 'wrong']]) {
      const r = confirmView(PENDING);
      r.send('x', 'enter', 'down');
      assert.equal(r.calls, 0, 'other keys do nothing');
      r.send(key);
      assert.equal(r.calls, 0, 'one key settles nothing');
      assert.match(r.comp.render(100).join('\n'), /Enter = YES/);
      r.send('x');                                                  // any other key goes back
      assert.equal(r.calls, 0);
      assert.doesNotMatch(r.comp.render(100).join('\n'), /Enter = YES/);
      r.send(key, 'enter');
      assert.equal(r.value, verdict);
      r.send('c', 'enter', 'w', 'enter');
      assert.equal(r.calls, 1, 'only the first verdict counts');
    }
    const r2 = confirmView(PENDING);                                  // c, then Esc, then Enter: back, and Enter alone does nothing
    r2.send('c', 'esc', 'enter');
    assert.equal(r2.calls, 0);
    for (const [key, verdict] of [['s', 'skip'], ['esc', 'quit']]) {
      const r = confirmView(PENDING);
      r.send(key);
      assert.equal(r.value, verdict);
    }
    assert.match(confirmView({ ...PENDING, enemy_skill: 'Water runes are blocked' }).comp.render(100).join('\n'), /The judge was told: Water runes are blocked/);
    assert.match(confirmView(PENDING).comp.render(100).join('\n'), /The judge was told: only the pictures and the fixed rules/);
    const r = confirmView(PENDING);
    r.send('o');
    assert.deepEqual(r.opened, [crop]);
    assert.equal(r.calls, 0);
  });
  test('confirm view: a missing or corrupt crop, or an empty item, never throws', () => {
    for (const item of [{ ...PENDING, crop: 'does-not-exist.png' }, { ...PENDING, crop: corrupt }, {}, null, undefined, { ...PENDING, states: 'x', confidence: 'a' }]) {
      const r = confirmView(item);
      for (const w of WIDTHS) assert.ok(r.comp.render(w).length > 0);
      r.send('o', 'c', 'enter');
      assert.equal(r.value, 'correct');
    }
  });
  test('confirm view: pictures as half blocks without image support and as an image with it', () => {
    const r = confirmView(PENDING, { env: { ASK_USER_PICTURES: 'blocks' } });
    assert.ok(r.comp.render(80).join('\n').includes('▀') || r.comp.render(80).join('\n').includes('pictures: blocks'));
    const inline = confirmView(PENDING, { env: { ASK_USER_PICTURES: 'inline' } });
    assert.match(inline.comp.render(80).join('\n'), /<image>|pictures: inline/);
    const none = confirmView(PENDING, { env: { ASK_USER_PICTURES: 'off' } });
    assert.match(none.comp.render(80).join('\n'), /no picture: pictures are off/);
  });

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

  // ---- work order 86: the form says what will happen to a new state name BEFORE it is stored ----------------------------------------------
  const typeNewState = (r, name, handlingDowns = 0) => {
    r.send('down', 'enter', 'down', 'down', 'space');         // type fire, then tick 'new' on the states list
    for (const ch of name) r.send(ch);
    r.send('enter');
    r.send('tab');                                            // to the handling list
    for (let i = 0; i < handlingDowns; i++) r.send('down');
    r.send('enter', 'tab');                                   // choose it, pass the remark, land on the confirm step
  };

  test('work order 86: a free-text new state is announced HELD when the name is kept and again on the confirm step, and is still stored', () => {
    const r = make({ ...PREPARED, crop, states: ['normal', 'locked', 'new'] }, undefined);
    r.send('down', 'enter', 'down', 'down', 'space');
    for (const ch of 'can you check') r.send(ch);
    r.send('enter');
    const states = r.comp.render(100).join('\n');
    assert.match(states, /held: needs a state name/);
    assert.match(states, /STORED but HELD/);
    r.send('tab', 'enter', 'tab');
    const confirm = r.comp.render(260).join('\n');   // wide: the fake terminal cuts lines at the width, not at words
    assert.match(confirm, /HELD: needs a state name/);
    assert.match(confirm, /STORED with your words, but HELD/);
    assert.match(confirm, /not trained, not shown as a state example and opens no rule of the gate/);
    r.send('enter');                                          // Enter still stores: the user's words are kept
    assert.equal(r.value.error, undefined);
    assert.deepEqual([r.value.states, r.value.new_state], [['new'], 'can you check']);
  });

  test('work order 86: a new identifier with a known handling says nothing; with the handling unknown it says HELD', () => {
    const good = make({ ...PREPARED, crop, states: ['normal', 'locked', 'new'] }, undefined);
    typeNewState(good, 'purify_mark', 1);                     // handling 'must clear'
    const ok = good.comp.render(100).join('\n');
    assert.match(ok, /Everything is filled in/);
    assert.doesNotMatch(ok, /HELD/);
    assert.doesNotMatch(ok, /held:/);
    const bad = make({ ...PREPARED, crop, states: ['normal', 'locked', 'new'] }, undefined);
    typeNewState(bad, 'purify_mark', 2);                      // handling 'unknown'
    const held = bad.comp.render(100).join('\n');
    assert.match(held, /HELD: the new state 'purify_mark' needs a known handling \(not unknown\)/);
  });

  test('work order 86: a state of the list with the handling unknown is not held', () => {
    const r = make({ ...PREPARED, crop, states: ['normal', 'locked', 'new'] }, undefined);
    r.send('down', 'enter', 'down', 'space');                 // type, then tick `locked`
    r.send('tab', 'down', 'down', 'enter', 'tab');            // handling `unknown`, remark, confirm
    const text = r.comp.render(100).join('\n');
    assert.match(text, /Everything is filled in/);
    assert.doesNotMatch(text, /HELD/);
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

  // ---- work order 53: pictures stay visible on panes of 30+ rows, also for a second form ------------------------------
  if (!noImagesAtTop()) {
    const SI = {};
    const ids = Array.from({ length: 27 }, (_, i) => 's' + i);
    ids.forEach((id) => { SI[id] = { title: id, hint: 'Hint of ' + id, caption: 'cap', image: crop }; });
    const prep = { ...PREPARED, crop, states: ids, state_info: SI };
    const spyLib = (log) => ({ ...lib, Image: class { constructor(d, m, th, o) { this.o = o; log.push(o.filename); } render() { return Array.from({ length: this.o.maxHeightCells }, () => '<img ' + this.o.filename + '>'); } } });
    const statesView = (rows, log) => {
      const comp = makeForm(spyLib(log), { requestRender() {}, terminal: { rows, columns: 100 } }, theme, () => {}, prep, undefined, () => {});
      comp.handleInput(KEYS.enter);
      return comp.render(100);
    };
    test('states step on a pane of 30..60 rows shows the crop AND the example of the cursor state, within the pane height', () => {
      for (const rows of [30, 32, 36, 42, 50, 53, 60]) {
        const view = statesView(rows, []).join(NL);
        assert.match(view, /<img crop.png>/, `crop at ${rows}`);
        assert.match(view, /<img s0.png>/, `example at ${rows}`);
        assert.match(view, new RegExp(`pictures: inline, ${rows} rows`));
        assert.ok(view.split(NL).length <= rows, `height at ${rows}: ${view.split(NL).length}`);
      }
    });
    test('narrow panes: the whole form (pictures included) never takes more lines than the pane, all steps', () => {
      for (const columns of [40, 60, 80, 100]) {
        for (const rows of [30, 36, 42, 53]) {
          const comp = makeForm(spyLib([]), { requestRender() {}, terminal: { rows, columns } }, theme, () => {}, prep, undefined, () => {});
          for (let step = 0; step < 4; step++) {
            const view = comp.render(columns);
            assert.ok(view.length <= rows, `step ${step} at ${columns}x${rows}: ${view.length} lines`);
            if (step === 1) assert.match(view.join(NL), columns >= 60 ? /<img crop.png>/ : /<img crop.png>|too short/, `crop or notice at ${columns}x${rows}`);
            comp.handleInput(KEYS.enter);
            if (step === 1) comp.handleInput(KEYS.space);
          }
        }
      }
    });
    test('narrow panes: the long paths of a real run do not push the form over the pane (issue #72)', () => {
      const folder = 'long-folder-of-a-run/'.repeat(8);   // 168 characters; the live paths below phone/screenshots have 100 and more
      fs.mkdirSync(folder, { recursive: true });
      fs.copyFileSync(prep.crop, folder + 'crop.png');
      const long = { ...prep, crop: folder + 'crop.png', frame: folder + 'frame.png' };
      for (const columns of [40, 60, 80, 100]) {
        for (const rows of [30, 36, 42, 53]) {
          const comp = makeForm(spyLib([]), { requestRender() {}, terminal: { rows, columns } }, theme, () => {}, long, undefined, () => {});
          for (let step = 0; step < 4; step++) {
            const view = comp.render(columns);
            assert.ok(view.length <= rows, `step ${step} at ${columns}x${rows}: ${view.length} lines`);
            assert.match(view.join('').replace(/\s+/g, ''), /run\/crop\.png\[o\]open/, 'the end of the path stays');
            comp.handleInput(KEYS.enter);
            if (step === 1) comp.handleInput(KEYS.space);
          }
        }
      }
    });
    test('ASK_USER_PICTURES=off says the pictures are off, not that the terminal shows none', () => {
      const comp = makeForm({ ...spyLib([]), env: { ASK_USER_PICTURES: 'off' } }, { requestRender() {}, terminal: { rows: 40, columns: 100 } }, theme, () => {}, prep, undefined, () => {});
      assert.match(comp.render(100).join(NL), /pictures are off \(ASK_USER_PICTURES=off\)/);
    });
    test('a pane too short for the example says so instead of showing nothing', () => {
      const view = statesView(20, []).join(NL);
      assert.match(view, /picture hidden: pane too short/);
    });
    test('a second form in the same session draws pictures again', () => {
      for (let i = 0; i < 3; i++) {
        const log = [];
        const view = statesView(42, log).join(NL);
        assert.match(view, /<img s0.png>/);
        assert.ok(log.includes('crop.png') && log.includes('s0.png'), `round ${i}`);
      }
    });
  }

  // ---- work order 50: pictures without terminal image support (half blocks), state rules, contact sheet ----------
  const noImages = !lib.getCapabilities().images;
  const STATE_IDS = ['normal', 'enhanced', 'frozen', 'fogged', 'shocked', 'locked', 'weathered', 'bubble', 'shattered', 'briar', 'thorn', 'blessed', 'curse', 'iced', 'hurricane', 'burning', 'edge_no_clear', 'no_solvable', 'hidden', 'monochrome', 'disguised', 'race_mark', 'disaster_mark', 'go', 'end', 'puzzle_outline', 'new'];
  const TYPE_IDS = ['water', 'fire', 'wood', 'light', 'dark', 'heart', 'unknown'];
  const withPictures = () => {
    const state_info = {};
    STATE_IDS.forEach((id, i) => {
      const hasExample = i % 4 !== 3;                                // every fourth state has no example
      state_info[id] = { title: `${id}`, hint: `Hint of ${id}.`, caption: hasExample ? `Saved example: ${id}` : 'No example yet', image: hasExample ? colourPng(`state-${id}`, 40 + i * 7, 200 - i * 5, 90) : null };
    });
    const type_info = {};
    TYPE_IDS.forEach((id, i) => { type_info[id] = { title: id.toUpperCase(), image: id === 'unknown' ? null : colourPng(`type-${id}`, 30 * i, 100, 255 - 30 * i) }; });
    return { ...PREPARED, crop: colourPng('crop-big', 200, 80, 40, 180), states: STATE_IDS, state_info, type_info };
  };
  const SOLID = '\u2580';
  const picRows = (lines) => lines.filter((l) => l.includes(SOLID)).length;
  const makeAt = (rows, columns, prepared, tag = { colorterm: 'truecolor' }, openList = []) => {
    const result = { value: undefined, calls: 0, opened: openList, sheets: 0 };
    result.comp = makeForm({ ...lib, ...tag }, { requestRender() {}, terminal: { rows, columns } }, theme, (v) => { result.value = v; result.calls += 1; }, prepared, undefined, (f) => openList.push(f), () => { result.sheets += 1; return Promise.resolve('C:/tmp/sheet.png'); });
    result.send = (...keys) => keys.forEach((k) => result.comp.handleInput(KEYS[k] ?? k));
    return result;
  };

  test('half-block renderer: a known PNG gives the expected cells, escape codes and 256-colour index', () => {
    const png = makePng(2, 2, [[255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 255], [255, 255, 255, 255]]);
    const grid = halfblock.halfBlockGrid(png, 2, 1);
    assert.deepEqual([grid.cols, grid.rows], [2, 1]);
    assert.deepEqual(grid.cells[0].map((c) => [c.top, c.bottom]), [[[255, 0, 0], [0, 0, 255]], [[0, 255, 0], [255, 255, 255]]]);
    assert.deepEqual(halfblock.toAnsi(grid, true), ['\x1b[38;2;255;0;0m\x1b[48;2;0;0;255m\u2580\x1b[38;2;0;255;0m\x1b[48;2;255;255;255m\u2580\x1b[0m']);
    assert.deepEqual(halfblock.toAnsi(grid, false), ['\x1b[38;5;196m\x1b[48;5;21m\u2580\x1b[38;5;46m\x1b[48;5;231m\u2580\x1b[0m']);
    assert.equal(halfblock.color256([128, 128, 128]), 244);
    assert.ok(halfblock.isTruecolor('truecolor') && halfblock.isTruecolor('24bit') && !halfblock.isTruecolor('') && !halfblock.isTruecolor(undefined));
    // a larger picture keeps its aspect ratio and fits the box; a transparent pixel is blended over a dark background
    const big = halfblock.halfBlockGrid(makePng(8, 4, () => [10, 20, 30, 255]), 4, 4);
    assert.deepEqual([big.cols, big.rows], [4, 1]);
    const alpha = halfblock.halfBlockGrid(makePng(1, 2, [[255, 255, 255, 0], [255, 255, 255, 255]]), 1, 1);
    assert.deepEqual(alpha.cells[0][0].top, [18, 18, 22]);
    assert.deepEqual(alpha.cells[0][0].bottom, [255, 255, 255]);
    assert.throws(() => halfblock.halfBlockGrid(Buffer.from('not a png at all, really not'), 4, 4));
    assert.throws(() => halfblock.halfBlockGrid(fs.readFileSync(corrupt), 4, 4));
    // the real colour-type, filter and bit-depth paths: a palette PNG and a grey PNG with a Sub filter
    const pal = halfblock.decodePng(makePng(2, 1, null, { palette: [[1, 2, 3], [200, 100, 50]], indices: [0, 1] }));
    assert.deepEqual(Array.from(pal.rgb), [1, 2, 3, 200, 100, 50]);
    const grey = halfblock.decodePng(makePng(3, 1, null, { grey: [10, 20, 30], filter: 1 }));
    assert.deepEqual(Array.from(grey.rgb), [10, 10, 10, 20, 20, 20, 30, 30, 30]);
  });

  if (noImages) {
    test('no image support: the crop is drawn on top with half blocks (about 20 x 10 cells on a tall pane)', () => {
      const r = makeAt(50, 160, withPictures());
      const lines = r.comp.render(160);
      assert.ok(lines.length <= 50, `rows ${lines.length}`);
      assert.equal(picRows(lines.filter((l) => !l.includes('[x]') && !l.includes('[ ]') && !l.includes('( )') && !l.includes('(*)'))) >= 10, true);
      const top = lines.filter((l) => l.startsWith('\x1b[38;2;')).slice(0, 10);
      assert.equal(top.length, 10, 'ten crop rows');
      assert.equal((top[0].match(/\u2580/g) || []).length, 20, 'twenty cells wide');
      assert.doesNotMatch(lines.join('\n'), /no inline image/);
    });

    test('rune type step: a small picture beside every type, "no example yet" without one', () => {
      const r = makeAt(30, 100, withPictures());
      const lines = r.comp.render(100);
      const text = lines.join('\n');
      assert.ok(lines.length <= 30, `rows ${lines.length}`);
      for (const id of ['WATER', 'FIRE', 'WOOD', 'LIGHT', 'DARK', 'HEART']) assert.ok(text.includes(id), id);
      assert.match(text, /1–6 of 7, ↓ more below/);           // the seventh (unknown, no picture) is on the next page
      assert.ok(picRows(lines) >= 6 + 5, 'crop plus the type tiles are pictures');
      r.send('down', 'down', 'down', 'down', 'down', 'down');
      const page2 = r.comp.render(100).join(String.fromCharCode(10));
      assert.match(page2, /\( \) UNKNOWN/);
      assert.match(page2, /no example/);
      assert.match(page2, /7–7 of 7, ↑ more above/);
      r.send('up', 'up', 'up', 'up', 'up', 'up');
      r.send('down', 'enter');                               // fire
      assert.match(r.comp.render(100).join('\n'), /1 Type: fire/);
    });

    for (const [rows, columns] of [[30, 100], [50, 160], [24, 80], [40, 100]]) {
      test(`states step at ${columns} x ${rows}: it fits the pane, shows a picture beside the options and scrolls`, () => {
        const r = makeAt(rows, columns, withPictures());
        r.send('down', 'enter');                             // the states step
        const lines = r.comp.render(columns);
        const text = lines.join('\n');
        assert.ok(lines.length <= rows, `rendered rows ${lines.length} > ${rows}`);
        assert.ok(lines.every((l) => lib.visibleWidth(l) <= columns), 'no line is wider than the pane');
        assert.match(text, /Rune states/);
        assert.match(text, /\[ \] normal/);
        const tilePics = lines.filter((l) => (l.match(/\u2580/g) || []).length >= 10).length;
        assert.ok(tilePics >= 5, 'at least one row of pictures');
        if (rows >= 30) assert.match(text, /no example yet/);   // the fourth state has no example (a 24-row pane shows two tiles only)
        assert.match(text, /normal.*Saved example: normal/);
        assert.match(text, /Hint of normal/);
        assert.match(text, /ticked: \(none yet\)/);
        if (columns >= 160) {
          assert.ok(Math.max(...lines.map((l) => (l.match(/\u2580/g) || []).length)) >= 30, 'several columns of pictures side by side');
          assert.ok(Number((text.match(/1–(\d+) of 27/) || [])[1]) >= 20, 'a wide, tall pane shows most of the states at once');
        }
        // scrolling: walk the whole list; every state shows up with its mark, the position text is right, nothing overflows
        const seen = new Set();
        for (let i = 0; i < STATE_IDS.length; i++) {
          const view = r.comp.render(columns);
          assert.ok(view.length <= rows, `rows at entry ${i}: ${view.length}`);
          for (const id of STATE_IDS) if (view.join('\n').includes(`${id}`)) seen.add(id);
          r.send('down');
        }
        assert.equal(seen.size, STATE_IDS.length, 'every state was visible at some point');
      });
    }

    test('states without an example say "no example yet"; with none at all every tile says it and the form works', () => {
      const prepared = withPictures();
      for (const id of STATE_IDS) { prepared.state_info[id].image = null; prepared.state_info[id].caption = 'No example yet'; }
      const r = makeAt(40, 100, prepared);
      r.send('down', 'enter');
      const text = r.comp.render(100).join('\n');
      assert.ok((text.match(/no example/g) || []).length >= 3);
      r.send('space', 'enter');                               // tick normal, go to handling
      assert.match(r.comp.render(100).join('\n'), /2 States: normal/);
      const unreadable = withPictures();
      unreadable.state_info.normal.image = 'C:/no/such/file.png';
      const u = makeAt(40, 100, unreadable);
      u.send('down', 'enter');
      assert.doesNotThrow(() => u.comp.render(100));
      assert.match(u.comp.render(100).join('\n'), /no example/);
    });

    test('256-colour fallback when COLORTERM does not say truecolor; truecolor codes when it does', () => {
      const a = makeAt(40, 100, withPictures(), { colorterm: '' }).comp.render(100).join('\n');
      assert.match(a, /\x1b\[38;5;\d+m/);
      assert.doesNotMatch(a, /\x1b\[38;2;/);
      const b = makeAt(40, 100, withPictures(), { colorterm: '24bit' }).comp.render(100).join('\n');
      assert.match(b, /\x1b\[38;2;\d+;\d+;\d+m/);
    });

    test('keys: up and down move one entry, left and right jump a column, keys keep their meaning', () => {
      const r = makeAt(50, 100, withPictures());
      r.send('down', 'enter');
      r.render = () => r.comp.render(100);
      r.render();
      r.send('down');
      assert.match(r.render().join('\n'), /> \[ \] enhanced/);
      r.send('right');                                       // one column further: k entries
      const text = r.render().join('\n');
      assert.doesNotMatch(text, /> \[ \] enhanced/);
      assert.match(text, /> \[ \] \w+/);
      r.send('left');
      assert.match(r.render().join('\n'), /> \[ \] enhanced/);
      r.send('space');
      assert.match(r.render().join('\n'), /> \[x\] enhanced/);
    });

    test('a very narrow or very short pane falls back to the plain list and never throws', () => {
      for (const [rows, columns] of [[12, 100], [30, 27], [30, 20], [8, 60], [100, 300], [30, 5]]) {
        const r = makeAt(rows, columns, withPictures());
        for (const keys of [[], ['down', 'enter'], ['down', 'down', 'enter'], ['tab']]) {
          r.send(...keys);
          assert.doesNotThrow(() => r.comp.render(columns), `${columns}x${rows}`);
          const lines = r.comp.render(columns);
          assert.ok(lines.every((l) => typeof l === 'string'));
        }
      }
      const narrow = makeAt(30, 20, withPictures());
      narrow.send('down', 'enter');
      assert.match(narrow.comp.render(20).join('\n'), /Rune/);
    });
  } else {
    test('with terminal image support nothing changes: no half blocks, the image path is used, the old layout', () => {
      const r = makeAt(40, 100, withPictures());
      r.send('down', 'enter');
      const text = r.comp.render(100).join('\n');
      assert.doesNotMatch(text, /\u2580/);
      assert.match(text, /frame: /);
      assert.match(text, /Hint of normal/);
    });
  }

  test('"normal" means no state: ticking another state unticks it and the reverse; payload and form agree', () => {
    const r = make({ ...PREPARED, crop, states: ['normal', 'enhanced', 'go', 'new'] }, undefined);
    r.send('down', 'enter');                                // states, cursor on normal
    r.send('space');
    assert.match(r.comp.render(100).join('\n'), /ticked: normal/);
    r.send('down', 'space');                                // enhanced: normal goes
    let text = r.comp.render(100).join('\n');
    assert.match(text, /ticked: enhanced(?!,)/);
    assert.match(text, /"normal" was unticked/);
    r.send('down', 'space');                                // go as well
    assert.match(r.comp.render(100).join('\n'), /ticked: enhanced, go/);
    r.send('up', 'up', 'space');                            // ticking normal again clears the others
    text = r.comp.render(100).join('\n');
    assert.match(text, /ticked: normal(?!,)/);
    assert.match(text, /the other states were unticked/);
    const old = make({ ...PREPARED, crop, states: ['normal', 'go'], existing_answer: { base: 'heart', states: ['normal', 'go'], handling: 'unknown' } }, undefined);
    assert.match(old.comp.render(100).join('\n'), /2 States: go(?!,)/);
  });

  test('ticking "hidden" sets the type to unknown and says why; "monochrome" keeps the chosen type', () => {
    const prepared = { ...PREPARED, crop, states: ['normal', 'hidden', 'monochrome', 'new'] };
    const r = make(prepared, undefined);
    r.send('down', 'enter');                                // base fire
    r.send('down', 'space');                                // hidden
    const text = r.comp.render(100).join('\n');
    assert.match(text, /1 Type: unknown/);
    assert.match(text, /question-mark rune \(hidden\) hides its type/);
    const m = make(prepared, undefined);
    m.send('down', 'enter', 'down', 'down', 'space');       // fire, monochrome
    assert.match(m.comp.render(100).join('\n'), /1 Type: fire/);
    assert.doesNotMatch(m.comp.render(100).join('\n'), /hides its type/);
    // choosing another type afterwards cannot undo it
    r.send('tab', 'tab');                                   // wraps around to the type step
    r.send('shiftTab');
    assert.match(r.comp.render(100).join('\n'), /Rune type|States|Handling|Remarks|Confirm/);
  });

  test('key [a] asks for the contact sheet once per press and reports the result; without a callback it says so', async () => {
    const r = makeAt(40, 100, withPictures());
    r.send('a');
    assert.equal(r.sheets, 1);
    assert.match(r.comp.render(100).join('\n'), /Building the contact sheet|Contact sheet opened/);
    await new Promise((resolve) => setTimeout(resolve, 5));
    assert.match(r.comp.render(100).join('\n'), /Contact sheet opened in the viewer: C:\/tmp\/sheet\.png/);
    assert.match(r.comp.render(100).join('\n'), /\[a\] sheet of all pictures/);
    const none = make({ ...PREPARED, crop }, undefined);
    none.send('a');
    assert.match(none.comp.render(100).join('\n'), /not available/);
    const failing = makeForm(lib, tui, theme, () => {}, { ...PREPARED, crop }, undefined, () => {}, () => Promise.reject(new Error('python missing')));
    failing.handleInput('a');
    await new Promise((resolve) => setTimeout(resolve, 5));
    assert.match(failing.render(100).join('\n'), /could not be built: python missing/);
    const throwing = makeForm(lib, tui, theme, () => {}, { ...PREPARED, crop }, undefined, () => {}, () => { throw new Error('boom'); });
    assert.doesNotThrow(() => throwing.handleInput('a'));
    const asked = make({ ...PREPARED, question: 'q', crop }, undefined);   // a free-text question has no contact sheet
    asked.send('a');
    assert.doesNotMatch(asked.comp.render(100).join('\n'), /contact sheet/i);
  });

  test('optional frozen level and race: digits choose them for the state under the cursor, shown, stored, cleared on untick', () => {
    const prepared = { ...PREPARED, crop, states: ['normal', 'frozen', 'race_mark', 'locked', 'new'] };
    const r = make(prepared, undefined);
    r.send('down', 'enter', 'down', 'space');                      // frozen ticked, cursor on it
    let text = r.comp.render(100).join(NL);
    assert.match(text, /optional frozen level: 1 level 1, 2 level 2, 3 level 3, 0 not sure/);
    r.send('3');
    assert.match(r.comp.render(100).join(NL), /chosen: level 3/);
    assert.match(r.comp.render(100).join(NL), /ticked: frozen \(level 3\)/);
    r.send('3');                                                   // the same key again clears it
    assert.doesNotMatch(r.comp.render(100).join(NL), /chosen: level/);
    r.send('2', 'down', 'space', '6');                             // level 2; race_mark ticked, race 6 = 妖精類
    text = r.comp.render(100).join(NL);
    assert.match(text, /optional race: 1 神族, 2 魔族, 3 人類, 4 獸類, 5 龍類, 6 妖精類, 7 機械族, 0 not sure/);
    assert.match(text, /ticked: frozen \(level 2\), race_mark \(妖精類\)/);
    r.send('down', '5');                                           // on locked: digits do nothing
    assert.match(r.comp.render(100).join(NL), /frozen \(level 2\), race_mark \(妖精類\)/);
    r.send('up', '0');                                             // race: not sure
    assert.match(r.comp.render(100).join(NL), /race_mark \(not sure\)/);
    const filled = make(prepared, undefined);
    filled.send('down', 'enter', 'down', 'space', '1', 'tab', 'tab', 'tab', 'tab');
    filled.send('enter');
    assert.equal(filled.calls, 0);                                 // handling missing: stays open
    const logic = require('./logic.js');
    const payload = logic.buildPayload({ ...prepared, bases: PREPARED.bases, handling: PREPARED.handling }, { base: 'water', states: ['frozen', 'race_mark'], handling: 'unknown', remarks: '', extra: { frozen_level: 'level 1', race: '龍類' } });
    assert.deepEqual(payload.extra, { frozen_level: 'level 1', race: '龍類' });
    const none = logic.buildPayload({ ...prepared, bases: PREPARED.bases, handling: PREPARED.handling }, { base: 'water', states: ['locked'], handling: 'unknown', remarks: '', extra: { frozen_level: 'level 1', race: '龍類' } });
    assert.equal(none.extra, undefined);                           // details of a state that is not ticked are dropped
    assert.throws(() => logic.buildPayload({ ...prepared, bases: PREPARED.bases, handling: PREPARED.handling }, { base: 'water', states: ['frozen'], handling: 'unknown', extra: { frozen_level: 'level 9' } }), /level/);
    const untick = make(prepared, undefined);
    untick.send('down', 'enter', 'down', 'space', '2', 'space');
    assert.doesNotMatch(untick.comp.render(100).join(NL), /level 2/);
  });

  test('an old elf_mark answer opens as race_mark with race 妖精類; elf_mark is not offered; no choice means no extra', () => {
    const prepared = { ...PREPARED, crop, states: ['normal', 'elf_mark', 'race_mark', 'new'] };
    const r = make({ ...prepared, existing_answer: { base: 'wood', states: ['elf_mark'], handling: 'unknown', extra: {} } }, undefined);
    const text = r.comp.render(100).join(NL);
    assert.match(text, /2 States: race_mark \(妖精類\)/);
    r.send('tab', 'tab');                                          // to the states list: no elf_mark entry
    r.send('shiftTab', 'shiftTab');
    assert.doesNotMatch(r.comp.render(100).join(NL), /elf_mark/);
    const saved = make({ ...prepared, existing_answer: { base: 'wood', states: ['race_mark'], handling: 'must clear', extra: { race: '神族' } } }, undefined);
    assert.match(saved.comp.render(100).join(NL), /2 States: race_mark \(神族\)/);
    saved.send('tab', 'tab', 'tab', 'tab', 'enter');
    assert.equal(saved.calls, 1);
    assert.deepEqual(saved.value.extra, { race: '神族' });
    const plain = make({ ...prepared, existing_answer: { base: 'wood', states: ['normal'], handling: 'must clear' } }, undefined);
    plain.send('tab', 'tab', 'tab', 'tab', 'enter');
    assert.equal(require('./logic.js').buildPayload({ ...prepared, bases: PREPARED.bases, handling: PREPARED.handling }, plain.value).extra, undefined);
  });

  test('work order 74: an old shield answer opens as blessed (one state, a glass shield); shield is not offered', () => {
    const prepared = { ...PREPARED, crop, states: ['normal', 'shield', 'blessed', 'new'] };
    const r = make({ ...prepared, existing_answer: { base: 'dark', states: ['shield'], handling: 'normal (no special rule)', extra: {} } }, undefined);
    assert.match(r.comp.render(100).join(NL), /2 States: blessed/);
    r.send('tab', 'tab');                                          // to the states list: no shield entry
    r.send('shiftTab', 'shiftTab');
    assert.doesNotMatch(r.comp.render(100).join(NL), /shield/);
    const both = make({ ...prepared, existing_answer: { base: 'dark', states: ['shield', 'blessed'], handling: 'normal (no special rule)', extra: {} } }, undefined);
    assert.match(both.comp.render(100).join(NL), /2 States: blessed(?!;)/);   // the two names are one state: no repeat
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

// Work order 113 (the TEMP leak of 2026-12-21: 77 files, 242 KB in every run): `npm` turns on the Node compile cache and writes it to <TEMP>/node-compile-cache, which no test
// removes. The cache is of no use for one call, so it is switched off for this child (NODE_DISABLE_COMPILE_CACHE, Node 22.8 and later). The test below runs npm with a private TEMP.
const NPM_ENV = { ...process.env, NODE_DISABLE_COMPILE_CACHE: '1' };

async function realLib() {
  const candidates = [process.env.PI_TUI_DIST];
  try {
    const root = execSync('npm root -g', { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], env: NPM_ENV }).trim();
    candidates.push(path.join(root, '@earendil-works/pi-coding-agent/node_modules/@earendil-works/pi-tui/dist/index.js'));
  } catch (_) { /* no npm */ }
  try {   // work order 135: a pi that its own installer manages (the Mac mini) is not below the global folder of npm
    const own = path.join(os.homedir(), '.pi', 'agent', 'install');
    candidates.push(path.join(own, 'releases', fs.readFileSync(path.join(own, 'current-version'), 'utf8').trim(), 'node_modules/@earendil-works/pi-tui/dist/index.js'));
  } catch (_) { /* no such installation */ }
  for (const file of candidates.filter(Boolean)) {
    if (fs.existsSync(file)) return import(pathToFileURL(file).href);
  }
  return null;
}

(() => {
  const { pictureMode } = require('./form.js');
  const kitty = { images: 'kitty' };
  assert.equal(pictureMode(kitty, { TERM_PROGRAM: 'herdr', HERDR_ENV: '1' }), 'inline');   // Herdr draws kitty images
  assert.equal(pictureMode(kitty, {}), 'inline');
  assert.equal(pictureMode({ images: null }, {}), 'blocks');
  assert.equal(pictureMode(kitty, { ASK_USER_PICTURES: 'blocks' }), 'blocks');
  assert.equal(pictureMode({ images: null }, { ASK_USER_PICTURES: 'inline' }), 'inline');
  assert.equal(pictureMode(kitty, { ASK_USER_PICTURES: 'off' }), 'off');
  count++;
})();

(() => {
  const own = fs.mkdtempSync(path.join(SCRATCH, 'npm-temp-'));
  let found = '';
  try {
    found = execSync('npm root -g', { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], env: { ...NPM_ENV, TEMP: own, TMP: own, TMPDIR: own } }).trim();
  } catch (_) { /* no npm: nothing to leak, and realLib does not use it either */ }
  assert.equal(NPM_ENV.NODE_DISABLE_COMPILE_CACHE, '1');
  assert.deepEqual(fs.readdirSync(own), [], `npm wrote into its TEMP${found ? '' : ' (npm not found)'}: ${fs.readdirSync(own).join(', ')}`);   // the leak was the folder node-compile-cache
  count++;
})();

(async () => {
  suite('fake pi-tui, no images', fakeLib(false));
  suite('fake pi-tui, images', fakeLib(true));
  const real = await realLib();
  if (real) {
    process.env.PI_IMAGE_PROTOCOL = 'kitty';
    suite('real pi-tui', { ...real, env: {}, getCapabilities: real.getCapabilities });
  } else {
    console.log('SKIP real pi-tui not found (set PI_TUI_DIST to its dist/index.js)');
  }
  await Promise.all(pending);
  console.log(`ASK_USER_FORM PASS ${count}`);
})().catch((e) => { console.error(e); process.exit(1); });
