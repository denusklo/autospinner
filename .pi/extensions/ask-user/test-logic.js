// Offline tests of the ask_user extension logic (no pi, no TUI, no phone). Run: node .pi/extensions/ask-user/test-logic.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const logic = require('./logic.js');

const cwd = path.resolve(__dirname, '..', '..', '..');
const present = (p) => true;
const absent = (p) => false;
let count = 0;
function test(name, fn) {
  fn();
  count += 1;
  console.log('PASS ' + name);
}

const prepared = {
  key: 'a'.repeat(64), kind: 'cells', question: null, summary: path.join(cwd, 'phone/datasets/review/questions/question-0123456789abcdef01234567.md'),
  bases: ['water', 'fire', 'wood', 'light', 'dark', 'heart', 'unknown'],
  states: ['normal', 'enhanced', 'frozen', 'hidden', 'monochrome', 'new'],
  handling: ['normal (no special rule)', 'clear only if useful', 'must clear', 'must not clear', 'do not touch', 'unknown'],
};

test('a rune question needs an existing png and col,row inside the board', () => {
  assert.deepEqual(logic.validateParams({ frame: 'x.png', cell: '2,1' }, cwd, present).kind, 'rune');
  assert.match(logic.validateParams({ frame: 'x.png', cell: '2,1' }, cwd, absent).error, /not found/);
  assert.match(logic.validateParams({ frame: 'x.jpg', cell: '2,1' }, cwd, present).error, /\.png/);
  for (const cell of ['6,1', '2,5', '2', 'a,b', '', undefined, '1,1,1']) {
    assert.match(logic.validateParams({ frame: 'x.png', cell }, cwd, present).error, /cell must be/, String(cell));
  }
  assert.match(logic.validateParams({ cell: '1,1' }, cwd, present).error, /frame/);
  assert.match(logic.validateParams(undefined, cwd, present).error, /frame/);
});

test('a decision needs a question; options are limited and only for decisions', () => {
  assert.match(logic.validateParams({ frame: 'x.png', cell: 'decision' }, cwd, present).error, /question/);
  const ok = logic.validateParams({ frame: 'x.png', cell: ' Decision ', question: ' Go? ', options: ['yes', 'no'] }, cwd, present);
  assert.deepEqual([ok.kind, ok.question, ok.options], ['decision', 'Go?', ['yes', 'no']]);
  assert.match(logic.validateParams({ frame: 'x.png', cell: 'decision', question: 'q', options: ['a', 'a'] }, cwd, present).error, /distinct/);
  assert.match(logic.validateParams({ frame: 'x.png', cell: 'decision', question: 'q', options: Array(9).fill(0).map((_, i) => 'o' + i) }, cwd, present).error, /at most/);
  assert.match(logic.validateParams({ frame: 'x.png', cell: 'decision', question: 'q', options: [''] }, cwd, present).error, /options/);
  assert.match(logic.validateParams({ frame: 'x.png', cell: '1,1', options: ['a'] }, cwd, present).error, /options need a question/);
  const cq = logic.validateParams({ frame: 'x.png', cell: '2,0', question: 'What?', options: ['a', 'b'] }, cwd, present);
  assert.deepEqual([cq.ok, cq.kind, cq.options], [true, 'cell-question', ['a', 'b']]);
  assert.deepEqual(logic.validateParams({ frame: 'x.png', cell: '2,0', question: 'What?' }, cwd, present).options, []);
  assert.match(logic.validateParams({ frame: 'x.png', cell: 'decision', question: 'q'.repeat(3001) }, cwd, present).error, /longer/);
});

test('command lines call only pane_answer.py', () => {
  const rune = logic.validateParams({ frame: 'f.png', cell: '2,1' }, cwd, present);
  assert.deepEqual(logic.prepareArgs(rune).slice(0, 2), [logic.SCRIPT, 'prepare']);
  assert.deepEqual(logic.prepareArgs(rune).slice(3), ['--cell', '2,1']);
  const decision = logic.validateParams({ frame: 'f.png', cell: 'decision', question: 'Continue?' }, cwd, present);
  assert.deepEqual(logic.prepareArgs(decision).slice(3), ['--decision', '--question', 'Continue?']);
  assert.deepEqual(logic.saveArgs('p.json', ['--review', 'r']), [logic.SCRIPT, 'save', '--payload', 'p.json', '--review', 'r']);
});

test('answer mapping keeps the review order of states and checks every field', () => {
  const form = { base: 'fire', states: ['enhanced', 'normal'], handling: 'must clear', remarks: ' glows ' };
  assert.deepEqual(logic.buildPayload(prepared, form), { key: prepared.key, base: 'fire', states: ['enhanced'], handling: 'must clear', remarks: 'glows' });
  assert.throws(() => logic.buildPayload(prepared, { ...form, base: 'metal' }), /rune type/);
  assert.throws(() => logic.buildPayload(prepared, { ...form, handling: 'whatever' }), /handling/);
  assert.throws(() => logic.buildPayload(prepared, { ...form, states: [] }), /at least one/);
  assert.throws(() => logic.buildPayload(prepared, { ...form, states: ['bogus'] }), /at least one/);
  assert.throws(() => logic.buildPayload(prepared, { ...form, remarks: 'x'.repeat(1501) }), /1,500/);
});

test('the custom state needs a name without a semicolon', () => {
  const form = { base: 'water', states: ['normal', 'new'], handling: 'unknown' };
  assert.throws(() => logic.buildPayload(prepared, form), /new state/);
  assert.throws(() => logic.buildPayload(prepared, { ...form, new_state: 'a;b' }), /semicolon/);
  assert.equal(logic.buildPayload(prepared, { ...form, new_state: 'mist' }).new_state, 'mist');
});

test('a decision maps to a free-text answer, a card to a name', () => {
  const decision = { ...prepared, question: 'Retry the drag?' };
  assert.deepEqual(logic.buildPayload(decision, { answer: ' no ', remarks: '' }), { key: prepared.key, answer: 'no', remarks: '' });
  assert.throws(() => logic.buildPayload(decision, { answer: '  ' }), /answer/);
  assert.throws(() => logic.buildPayload(decision, { answer: 'x'.repeat(3001) }), /3000/);
  assert.deepEqual(logic.buildPayload({ ...prepared, kind: 'portraits' }, { name: ' Card A ' }), { key: prepared.key, name: 'Card A', remarks: '' });
});

test('result text reports the stored answer and the learning outcome', () => {
  const saved = {
    answer: { id: prepared.key, kind: 'cells', base: 'fire', states: ['normal'], handling: 'must clear', remarks: 'ok', question: null, answer: '', label: 'fire:normal' },
    learn: { summary: 'imported 1 answer(s)\ncells: promoted model v2' },
  };
  const text = logic.resultText(saved);
  assert.match(text, /type=fire; states=normal; handling=must clear/);
  assert.match(text, /Stored as a user answer/);
  assert.match(text, /Learning: imported 1 answer\(s\) \| cells: promoted model v2/);
  assert.match(logic.resultText({ answer: { ...saved.answer, question: 'Q', answer: 'yes' } }), /answered the question: yes/);
});

test('without a UI the question is queued for the review page (fallback)', () => {
  const text = logic.fallbackText(prepared);
  assert.match(text, /No interactive UI/);
  assert.match(text, /review_ui\.py/);
  assert.match(text, /ask_user\.py wait question-0123456789abcdef01234567\.md/);
  assert.match(text, /Do not continue/);
});

test('the receipt is one line: what was stored, a replaced answer, a lifted hold and the classifier outcome', () => {
  const answer = { id: 'a'.repeat(64), kind: 'cells', question: null, base: 'heart', states: ['normal'], handling: 'must clear', answer: '' };
  const promoted = logic.receiptText({ answer, replaced: { label: 'light:go' }, hold_lifted: true, learn: { imported: 1, refused: {}, conflicts: [], fits: [{ kind: 'cells', promoted: true }] } });
  assert.equal(promoted.split('\n').length, 1);
  assert.match(promoted, /Stored type=heart; states=normal; handling=must clear \(item aaaaaaaaaaaa\)/);
  assert.match(promoted, /replaced the earlier answer/);
  assert.match(promoted, /learn hold lifted/);
  assert.match(promoted, /1 imported, cells refitted and promoted/);
  assert.match(logic.receiptText({ answer, learn: { imported: 0, refused: {}, conflicts: [], fits: [{ kind: 'cells', promoted: false }] } }), /cells refitted, not promoted/);
  assert.match(logic.receiptText({ answer, learn: { imported: 1, refused: {}, conflicts: [], fits: [{ kind: 'cells', running: true }] } }), /refit still running/);
  assert.match(logic.receiptText({ answer, learn: { imported: 0, refused: {}, conflicts: [{}], fits: [] } }), /CONFLICT.*not refitted/);
  assert.match(logic.receiptText({ answer: { ...answer, question: 'q', answer: 'yes' }, learn: { fits: [] } }), /Stored answer "yes".*not training data/);
  assert.match(logic.receiptText({ answer }), /learn step did not run/);
  assert.match(logic.receiptText({ answer, learn_error: 'ValueError: model store missing' }), /learn step failed \(ValueError: model store missing\)/);   // review 50
  assert.doesNotThrow(() => logic.receiptText(undefined));
});

test('a new state that is already in the list is refused with a hint', () => {
  const form = { base: 'water', states: ['new'], new_state: 'frozen', handling: 'unknown' };
  assert.throws(() => logic.buildPayload(prepared, form), /already in the state list/);
  assert.equal(logic.buildPayload(prepared, { ...form, new_state: 'mine' }).new_state, 'mine');
});

test('python and viewer commands', () => {
  assert.match(logic.pythonPath('C:/x', (p) => p.endsWith('python.exe') || p.endsWith('pyvenv.cfg')), /\.venv/);
  assert.match(logic.pythonPath('C:/x', absent), /^python3?$/);
  assert.deepEqual(logic.openCommand('c.png', 'win32'), ['cmd', ['/c', 'start', '', 'c.png']]);
  assert.equal(logic.openCommand('c.png', 'linux')[0], 'xdg-open');
});

test('the extension sends no phone input and reads no device', () => {
  const sources = ['index.ts', 'logic.js', 'form.js'].map((f) => fs.readFileSync(path.join(__dirname, f), 'utf8')).join('\n');
  for (const forbidden of [/\badb\b/i, /maatouch/i, /drag\.py/, /spin\.sh/, /step\.sh/, /enter\.sh/, /turn\.py/, /input tap/, /autospin/]) {
    assert.doesNotMatch(sources, forbidden, String(forbidden));
  }
  assert.match(sources, /pane_answer\.py/);
});

test('the answer is stored through review_queue.human_label with source user (one code path)', () => {
  const backend = fs.readFileSync(path.join(cwd, 'phone/tools/pane_answer.py'), 'utf8');
  assert.match(backend, /q\.human_label\(review, key, form\)/);
  assert.doesNotMatch(backend, /labels\.csv|csv\.writer|open\(.+'w'/, 'no second writer of the label sheet');
});

test('"normal" is dropped with another state; hidden forces the type unknown; monochrome keeps the type', () => {
  const base = { handling: 'unknown', remarks: '' };
  assert.deepEqual(logic.buildPayload(prepared, { ...base, base: 'heart', states: ['normal', 'go'].filter((x) => prepared.states.includes(x) || x === 'normal').concat('enhanced') }).states, ['enhanced']);
  assert.deepEqual(logic.buildPayload(prepared, { ...base, base: 'heart', states: ['normal'] }).states, ['normal']);
  const hidden = logic.buildPayload(prepared, { ...base, base: 'fire', states: ['hidden'] });
  assert.equal(hidden.base, 'unknown');
  assert.equal(logic.buildPayload(prepared, { ...base, base: 'fire', states: ['monochrome'] }).base, 'fire');
  assert.equal(logic.buildPayload(prepared, { ...base, base: 'fire', states: ['hidden', 'monochrome'] }).base, 'unknown');
  const text = logic.resultText({ answer: { id: 'a'.repeat(64), kind: 'cells', base: 'unknown', states: ['hidden'], handling: 'unknown', question: null, answer: '' }, notes: ['type set to unknown (was fire): a question-mark rune hides its type'] });
  assert.match(text, /Note: type set to unknown/);
});

test('contact sheet command line calls only state_examples.py', () => {
  assert.deepEqual(logic.sheetArgs('C:/t/sheet.png'), ['phone/tools/state_examples.py', '--sheet', 'C:/t/sheet.png']);
  assert.deepEqual(logic.sheetArgs('C:/t/sheet.png', 'C:/r'), ['phone/tools/state_examples.py', '--sheet', 'C:/t/sheet.png', '--review', 'C:/r']);
});

test('the shared version number is the same in logic.js and form.js, and index.ts names it', () => {
  const form = require('./form.js');
  assert.equal(typeof logic.VERSION, 'number');
  assert.equal(form.VERSION, logic.VERSION);
  const index = fs.readFileSync(path.join(__dirname, 'index.ts'), 'utf8');
  assert.match(index, new RegExp(`EXPECTED_VERSION = ${logic.VERSION};`), 'index.ts must expect the same version');
});

(async () => {
  const lateSaved = { status: 'stored', learn_error: 'ValueError: model store missing', answer: { id: 'c'.repeat(64), kind: 'cells', base: 'fire', states: ['normal'], handling: 'unknown', remarks: '', question: null, answer: '' } };
  const late = await logic.storeAnswer({ run: async () => lateSaved, notify: () => {} }, prepared, { base: 'fire', states: ['normal'], handling: 'unknown', remarks: '' }, [], undefined, '');
  assert.equal(late.isError, undefined);
  assert.match(late.content[0].text, /Answer stored; learning failed: ValueError: model store missing/);
  assert.doesNotMatch(late.content[0].text, /not stored/);
  count += 1; console.log('PASS a learn failure reported by the backend is "answer stored; learning failed"');
  const saved = { status: 'stored', answer: { id: 'b'.repeat(64), kind: 'cells', base: 'fire', states: ['normal'], handling: 'must clear', remarks: '', question: null, answer: '' }, learn: null };
  const form = { base: 'fire', states: ['normal'], handling: 'must clear', remarks: '' };
  const notices = [];
  const ok = await logic.storeAnswer({ run: async () => saved, notify: (t, l) => notices.push([t, l]) }, prepared, form, [], undefined, '');
  assert.equal(ok.isError, undefined);
  assert.match(ok.content[0].text, /User answered: type=fire/);
  assert.equal(notices.length, 1);
  count += 1; console.log('PASS a stored answer gives the result text and one receipt');

  // THE DEFECT: the answer is stored, then the receipt fails (stale logic.js after /reload) -> never "not stored"
  const stale = await logic.storeAnswer({ run: async () => saved, notify: () => {}, receipt: () => { throw new TypeError('_logic.default.receiptText is not a function'); } }, prepared, form, [], undefined, '');
  assert.equal(stale.isError, undefined);
  assert.match(stale.content[0].text, /Answer stored; receipt failed: _logic\.default\.receiptText is not a function/);
  assert.doesNotMatch(stale.content[0].text, /not stored/);
  assert.match(stale.content[0].text, /User answered/);
  const noisy = await logic.storeAnswer({ run: async () => saved, notify: () => { throw new Error('pane closed'); } }, prepared, form, [], undefined, '');
  assert.match(noisy.content[0].text, /Answer stored; receipt failed: pane closed/);
  assert.equal(noisy.isError, undefined);
  const odd = await logic.storeAnswer({ run: async () => ({ status: 'stored' }), notify: () => {} }, prepared, form, [], undefined, '');
  assert.match(odd.content[0].text, /Answer stored/);
  assert.doesNotMatch(odd.content[0].text, /not stored/);
  count += 1; console.log('PASS a failure after the save reports "answer stored; receipt failed", never "not stored"');

  // a failed save, or a payload the rules refuse, is "not stored" and an error
  const bad = await logic.storeAnswer({ run: async () => { throw new Error('disk full'); }, notify: () => { throw new Error('never called'); } }, prepared, form, [], undefined, '');
  assert.equal(bad.isError, true);
  assert.match(bad.content[0].text, /the answer was not stored: disk full/);
  const refused = await logic.storeAnswer({ run: async () => { throw new Error('never called'); }, notify: () => {} }, prepared, { ...form, base: 'metal' }, [], undefined, '');
  assert.equal(refused.isError, true);
  assert.match(refused.content[0].text, /not stored: Choose a rune type/);
  const boxed = await logic.storeAnswer({ run: async () => saved, notify: () => {} }, prepared, form, ['--review', 'x'], { datasets: 'D', review: 'R' }, 'TEST SANDBOX');
  assert.match(boxed.content[0].text, /^TEST SANDBOX\n/);
  assert.equal(boxed.details.sandbox, 'D');
  count += 1; console.log('PASS a failed save or a refused payload is "not stored"');
  console.log(`ASK_USER_LOGIC PASS ${count}`);
})().catch((e) => { console.error(e); process.exit(1); });
