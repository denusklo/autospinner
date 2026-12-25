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

// ---- work order 86: a free-text state name is held, and the user is told before it is stored -----------------------------------------
test('holdNote: a new state name that is no plain identifier, or a new name with the handling unknown, is HELD; known states and good names are not', () => {
  const p = { states: ['normal', 'locked', 'new'], handling: ['normal (no special rule)', 'must clear', 'unknown'] };
  const note = (states, name, handling) => logic.holdNote(p, { states, new_state: name, handling });
  assert.equal(note(['locked'], '', 'unknown'), '', 'a state of the list is known whatever the handling');
  assert.equal(note(['new'], 'purify_mark', 'must clear'), '');
  assert.equal(note(['new'], 'Mark_2', 'normal (no special rule)'), '');
  assert.match(note(['new'], 'can you check yourself?', 'must clear'), /^held: needs a state name \(letters, digits and underscore only/);
  assert.match(note(['new'], 'sticky.', 'must clear'), /^held: needs a state name/);
  assert.match(note(['new'], 'same as sticky', 'normal (no special rule)'), /^held: needs a state name/);
  assert.match(note(['new'], '\u5983\u5df1', 'must clear'), /^held: needs a state name/);
  assert.equal(note(['new'], 'purify_mark', 'unknown'), "held: the new state 'purify_mark' needs a known handling (not unknown)");
  assert.match(note(['locked', 'new'], 'purify_mark', undefined), /needs a known handling/);
  assert.equal(note(['new'], '', 'must clear'), '', 'no name: buildPayload refuses it with its own words');
  assert.equal(note(['new'], 'a;b', 'must clear'), '', 'a semicolon: buildPayload refuses it');
  assert.equal(note(['new'], 'locked', 'unknown'), '', 'a name that is in the list is refused by buildPayload, not held');
  assert.equal(logic.holdNote(p, { states: ['normal'], handling: 'unknown' }), '');
  assert.equal(logic.holdNote(p, undefined), '');
});

test('the receipt and the text for the agent say HELD, not trained, when the save says so', () => {
  const saved = { status: 'stored', hold: "held: needs a state name (letters, digits and underscore only, not 'sticky.')",
    answer: { id: 'a'.repeat(64), kind: 'cells', base: 'light', states: ['sticky.'], handling: 'normal (no special rule)', remarks: '', question: null, answer: '' },
    learn: { summary: 'imported 0 answer(s)', imported: 0, refused: {}, conflicts: [], fits: [] } };
  assert.match(logic.receiptText(saved), /HELD, not trained \(needs a state name/);
  assert.match(logic.resultText(saved), /HELD, not trained: held: needs a state name[\s\S]*no training class, no state example and no rule of the gate/);
  const plain = { ...saved, hold: undefined };
  assert.doesNotMatch(logic.receiptText(plain), /HELD/);
  assert.doesNotMatch(logic.resultText(plain), /HELD/);
});

test('the shared version number is the same in logic.js and form.js, and index.ts names it', () => {
  const form = require('./form.js');
  assert.equal(typeof logic.VERSION, 'number');
  assert.equal(form.VERSION, logic.VERSION);
  const index = fs.readFileSync(path.join(__dirname, 'index.ts'), 'utf8');
  assert.match(index, new RegExp(`EXPECTED_VERSION = ${logic.VERSION};`), 'index.ts must expect the same version');
});

// ---- work order 76: the judge --------------------------------------------------------------------------------------------
test('ASK_USER_JUDGE: off, first, after:N; a bad value means off with a warning', () => {
  assert.deepEqual(logic.judgeMode(undefined), { kind: 'off', seconds: 0 });
  assert.deepEqual(logic.judgeMode(''), { kind: 'off', seconds: 0 });
  assert.deepEqual(logic.judgeMode(' OFF '), { kind: 'off', seconds: 0 });
  assert.deepEqual(logic.judgeMode('first'), { kind: 'first', seconds: 0 });
  assert.deepEqual(logic.judgeMode('after:90'), { kind: 'after', seconds: 90 });
  assert.deepEqual(logic.judgeMode('after:0.5'), { kind: 'after', seconds: 0.5 });
  for (const bad of ['after:0', 'after:', 'after:-3', 'after:90000', 'after:x', 'on', 'always', 'after', 'first:5']) {
    const mode = logic.judgeMode(bad);
    assert.equal(mode.kind, 'off', bad);
    assert.match(mode.warning, /the judge stays off/, bad);
  }
});

// ---- work order 79: the mode comes from the policy of the device class ---------------------------------------------------------
test('the tool passes the serial of the device that gets the input; it is checked and given to the mode and to the judge', () => {
  const ok = logic.validateParams({ frame: 'x.png', cell: '2,1', serial: ' emulator-5554 ' }, cwd, present);
  assert.equal(ok.ok, true);
  assert.equal(ok.serial, 'emulator-5554');
  assert.equal('serial' in logic.validateParams({ frame: 'x.png', cell: '2,1' }, cwd, present), false, 'no serial = a phone: the key is absent');
  assert.equal('serial' in logic.validateParams({ frame: 'x.png', cell: '2,1', serial: '  ' }, cwd, present), false);
  assert.equal(logic.validateParams({ frame: 'x.png', cell: 'decision', question: 'q', serial: 'R58M12ABCDE' }, cwd, present).serial, 'R58M12ABCDE');
  for (const bad of ['emulator 5554', '-s emulator-5554', 'emulator-5554; rm', 'x'.repeat(65), 5, ['a'], '../x']) {
    assert.match(logic.validateParams({ frame: 'x.png', cell: '2,1', serial: bad }, cwd, present).error, /serial must be/, String(bad));
  }
  assert.deepEqual(logic.modeArgs('emulator-5554'), ['phone/tools/pane_answer.py', 'judge-mode', '--serial', 'emulator-5554']);
  assert.deepEqual(logic.modeArgs(undefined), ['phone/tools/pane_answer.py', 'judge-mode']);
  assert.deepEqual(logic.modeArgs(''), ['phone/tools/pane_answer.py', 'judge-mode']);
  assert.deepEqual(logic.judgeArgs('k', [], { serial: 'emulator-5554' }), ['phone/tools/pane_answer.py', 'judge', '--key', 'k', '--serial', 'emulator-5554']);
  assert.equal(logic.judgeArgs('k', [], {}).includes('--serial'), false);
});

test('the mode that python resolved is read as the mode of the flow, with its line; a broken answer means off', () => {
  const first = logic.modeFromInfo({ kind: 'first', seconds: 0, text: 'first', source: 'policy', device_class: 'emulator', warning: '', line: 'Judge mode: first (emulator class; judge-policy.json sets it for the emulator class)' });
  assert.equal(first.kind, 'first');
  assert.match(first.line, /^Judge mode: first \(emulator class;/);
  assert.equal(logic.modeFromInfo({ text: 'after:45', line: 'x', source: 'environment' }).seconds, 45);
  assert.equal(logic.modeFromInfo({ text: 'off', line: 'Judge mode: off (phone class; policy)', source: 'policy' }).kind, 'off');
  for (const broken of [undefined, null, 'first', {}, { text: 5 }]) {
    const mode = logic.modeFromInfo(broken);
    assert.equal(mode.kind, 'off', String(broken));
    assert.match(mode.line, /could not be read/);
  }
  assert.equal(logic.modeFromInfo({ text: 'banana', line: 'x' }).kind, 'off');                   // a value that is not a mode is off
});

test('the footer of the form says which mode is in force and why; a question that is never judged has none', () => {
  const first = logic.modeFromInfo({ text: 'first', line: 'Judge mode: first (emulator class; judge-policy.json sets it for the emulator class)' });
  assert.match(logic.footerLine(first, true, false), /Judge mode: first \(emulator class; judge-policy.json sets it/);
  assert.match(logic.footerLine(first, true, false), /you see this form only when its answer does not count/);
  const after = logic.modeFromInfo({ text: 'after:30', line: 'Judge mode: after:30 (phone class; the environment variable ASK_USER_JUDGE of this process overrides the policy of the phone class (off))' });
  assert.match(logic.footerLine(after, true, false), /answers when nobody touches this form for 30 s/);
  assert.match(logic.footerLine(logic.modeFromInfo({ text: 'off', line: 'Judge mode: off (phone class; policy)' }), true, false), /^Judge mode: off \(phone class; policy\)\.$/);
  assert.equal(logic.footerLine(first, false, false), '');
  assert.match(logic.footerLine(first, true, true), /off for this question \(you called the judge answer wrong/);
});

test('the text for the operator names the mode in force next to the policy verdict', () => {
  const result = { model: 'anthropic/claude-opus-5-5', key: 'k'.repeat(64), answer: { base: 'wood', states: ['position'], handling: 'normal (no special rule)', confidence: 0.85, reason: 'brackets' }, policy: { counts: true, device_class: 'emulator' } };
  const mode = logic.modeFromInfo({ text: 'first', line: 'Judge mode: first (emulator class; judge-policy.json sets it for the emulator class)' });
  const text = logic.judgeText(result, mode);
  assert.match(text, /PROVISIONAL answer of the judge model/);
  assert.match(text, /Judge mode: first \(emulator class;/);
  assert.match(text, /it counts like a user answer in the pre-touch checks/);
  assert.doesNotMatch(logic.judgeText(result), /Judge mode:/, 'without a mode the text is as before');
});

test('index.ts resolves the mode through python for the serial, never from the shell, and passes the serial on', () => {
  const index = fs.readFileSync(path.join(__dirname, 'index.ts'), 'utf8');
  assert.match(index, /logic\.modeFromInfo\(await python\(ctx\.cwd, logic\.modeArgs\(checked\.serial\), signal\)\)/);
  assert.match(index, /serial: checked\.serial \}\), signal\);/, 'the judge call gets the serial');
  assert.match(index, /prepared\.judge_line = logic\.footerLine\(mode, canJudge, judgeOff\)/);
  assert.match(index, /serial: Type\.Optional\(Type\.String/, 'the tool has the parameter serial');
  assert.doesNotMatch(index, /const mode = judgeOff \? .*logic\.judgeMode\(process\.env\.ASK_USER_JUDGE\)/, 'the mode is no longer read from the environment alone');
  const form = fs.readFileSync(path.join(__dirname, 'form.js'), 'utf8');
  assert.match(form, /prepared\.judge_line/);
});

test('only a plain rune question is judged; a decision, a card or a cell question with a text never is', () => {
  const rune = logic.validateParams({ frame: 'x.png', cell: '2,1' }, cwd, present);
  assert.equal(logic.judgeable(rune, prepared), true);
  assert.equal(logic.judgeable(logic.validateParams({ frame: 'x.png', cell: 'decision', question: 'Which?' }, cwd, present), prepared), false);
  assert.equal(logic.judgeable(logic.validateParams({ frame: 'x.png', cell: '2,1', question: 'Is it frozen?' }, cwd, present), { ...prepared, question: 'Is it frozen?' }), false);
  assert.equal(logic.judgeable(rune, { ...prepared, kind: 'portraits' }), false);
  assert.equal(logic.judgeable(rune, { ...prepared, question: 'text' }), false);
  assert.equal(logic.judgeable(undefined, prepared), false);
});

test("cell 'confirm' needs no frame; the enemy skill text is checked and passed on", () => {
  assert.deepEqual(logic.validateParams({ cell: 'confirm' }, cwd, absent), { ok: true, kind: 'confirm' });
  assert.deepEqual(logic.validateParams({ cell: ' Confirm ' }, cwd, absent), { ok: true, kind: 'confirm' });
  assert.equal(logic.validateParams({ frame: 'x.png', cell: '2,1', enemy_skill: '  Dark runes are blocked  ' }, cwd, present).enemySkill, 'Dark runes are blocked');
  assert.equal(logic.validateParams({ frame: 'x.png', cell: '2,1' }, cwd, present).enemySkill, '');
  assert.match(logic.validateParams({ frame: 'x.png', cell: '2,1', enemy_skill: 5 }, cwd, present).error, /enemy_skill/);
  assert.match(logic.validateParams({ frame: 'x.png', cell: '2,1', enemy_skill: 'x'.repeat(3001) }, cwd, present).error, /enemy_skill/);
});

test('command lines of judge, pending and confirm call only pane_answer.py', () => {
  const key = 'a'.repeat(64);
  assert.deepEqual(logic.judgeArgs(key), ['phone/tools/pane_answer.py', 'judge', '--key', key]);
  assert.deepEqual(logic.judgeArgs(key, ['--review', 'R'], { model: 'anthropic/claude-opus-5-5', enemySkill: 'text' }),
    ['phone/tools/pane_answer.py', 'judge', '--key', key, '--review', 'R', '--model', 'anthropic/claude-opus-5-5', '--enemy-skill', 'text']);
  assert.deepEqual(logic.pendingArgs(['--review', 'R']), ['phone/tools/pane_answer.py', 'pending', '--review', 'R']);
  const stamp = '2026-12-12T10:00:00+00:00';
  assert.deepEqual(logic.confirmArgs(key, 'correct', [], stamp), ['phone/tools/pane_answer.py', 'confirm', '--key', key, '--verdict', 'correct', '--stamp', stamp, '--channel', 'pane']);
  assert.deepEqual(logic.confirmArgs(key, 'wrong', ['--review', 'R'], stamp), ['phone/tools/pane_answer.py', 'confirm', '--key', key, '--verdict', 'wrong', '--stamp', stamp, '--review', 'R']);
  assert.deepEqual(logic.confirmArgs(key, 'skip'), ['phone/tools/pane_answer.py', 'confirm', '--key', key, '--verdict', 'skip']);
  assert.throws(() => logic.confirmArgs(key, 'yes'), /verdict/);
  assert.throws(() => logic.confirmArgs(key, 'correct'), /stamp/);       // a verdict is about the answer that the user saw
  assert.throws(() => logic.confirmArgs(key, 'wrong', [], ''), /stamp/);
});

test('the text for the agent says that a judge answer is provisional and what the policy says', () => {
  const answer = { base: 'fire', states: ['normal'], handling: 'normal (no special rule)', confidence: 0.93, reason: 'A plain red rune.' };
  const counts = logic.judgeText({ key: 'b'.repeat(64), model: 'anthropic/claude-opus-5-5', answer, policy: { device_class: 'emulator', counts: true, reason: '' } });
  assert.match(counts, /^PROVISIONAL answer of the judge model anthropic\/claude-opus-5-5 \(NOT a user answer/);
  assert.match(counts, /confidence 0\.93/);
  assert.match(counts, /does not train the classifier/);
  assert.match(counts, /Do not tell the user that they answered/);
  assert.match(counts, /device class emulator\): it counts like a user answer/);
  const no = logic.judgeText({ key: 'b'.repeat(64), model: 'm', answer, policy: { device_class: 'phone', counts: false, reason: 'the judge policy does not let provisional answers count on a phone' } });
  assert.match(no, /it does NOT count \(the judge policy does not let provisional answers count on a phone\)/);
  assert.match(no, /still refuse the cell: wait for the user's answer, or stop/);
  assert.doesNotMatch(no, /counts like a user answer/);
});

test('confirmSummary lists what was settled and what stays provisional', () => {
  assert.equal(logic.confirmSummary([], 0), 'No provisional judge answers wait for the user.');
  const text = logic.confirmSummary([{ key: 'c'.repeat(64), verdict: 'correct', text: 'correct: now the answer' }], 3);
  assert.match(text, /1 of 3 provisional answer\(s\) handled/);
  assert.match(text, /- cccccccccccc: correct: now the answer/);
  assert.match(text, /2 not handled .* stay provisional/);
});

test('index.ts parses (types stripped) and the extension asks for the judge only through logic.askFlow', () => {
  const index = fs.readFileSync(path.join(__dirname, 'index.ts'), 'utf8');
  assert.match(index, /logic\.askFlow\(/);
  assert.match(index, /logic\.judgeMode\(process\.env\.ASK_USER_JUDGE\)/);
  assert.match(index, /confirmFlow\(/);
  const mod = require('node:module');
  if (typeof mod.stripTypeScriptTypes === 'function') {
    const out = mod.stripTypeScriptTypes(index);
    const file = path.join(require('node:os').tmpdir(), `ask-user-index-${process.pid}.mjs`);
    fs.writeFileSync(file, out);
    try { require('node:child_process').execFileSync(process.execPath, ['--check', file], { stdio: 'pipe' }); } finally { fs.rmSync(file, { force: true }); }
  }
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
  // ---- work order 76: askFlow (the mode switch) with fake deps -------------------------------------------------------------
  const provisional = { status: 'provisional', key: 'd'.repeat(64), model: 'm', answer: { base: 'fire', states: ['normal'], handling: 'normal (no special rule)', confidence: 0.9, reason: 'r' }, policy: { device_class: 'emulator', counts: true } };
  const notCounting = { ...provisional, policy: { device_class: 'phone', counts: false, reason: 'the judge policy does not let provisional answers count on a phone (the user must answer)' } };
  const flowDeps = (over = {}) => {
    const calls = { form: [], judge: 0, notes: [] };
    return { calls, deps: {
      showForm: async (ms) => { calls.form.push(ms); return over.forms ? over.forms.shift() : { base: 'fire' }; },
      judge: async () => { calls.judge += 1; if (over.judgeThrows) throw new Error('pi is gone'); return over.judge || provisional; },
      note: (t) => calls.notes.push(t),
    } };
  };
  {
    const { calls, deps } = flowDeps();
    const r = await logic.askFlow(deps, { kind: 'off', seconds: 0 }, true);
    assert.equal(r.type, 'form'); assert.deepEqual(calls.form, [null]); assert.equal(calls.judge, 0);
    count += 1; console.log('PASS mode off: the form, no judge');
  }
  {
    const { calls, deps } = flowDeps();
    const r = await logic.askFlow(deps, { kind: 'first', seconds: 0 }, true);
    assert.equal(r.type, 'judge'); assert.equal(r.judge.status, 'provisional'); assert.equal(calls.form.length, 0); assert.equal(calls.judge, 1);
    assert.equal(logic.judgeText({ ...r.judge, enemy_skill: 'Dark runes are blocked' }).includes('The judge was told: Dark runes are blocked'), true);
    count += 1; console.log('PASS mode first: the judge answers at once, no form is shown');
  }
  {
    const { calls, deps } = flowDeps({ judge: { status: 'unknown', reason: 'the picture does not decide it' } });
    const r = await logic.askFlow(deps, { kind: 'first', seconds: 0 }, true);
    assert.equal(r.type, 'form'); assert.deepEqual(calls.form, [null]); assert.equal(calls.judge, 1);
    assert.match(calls.notes[0], /judge: unknown .*stays with the user/);
    count += 1; console.log('PASS mode first: a judge unknown shows the form (the user decides, as today)');
  }
  {
    const { calls, deps } = flowDeps({ judgeThrows: true });
    const r = await logic.askFlow(deps, { kind: 'first', seconds: 0 }, true);
    assert.equal(r.type, 'form'); assert.match(calls.notes[0], /judge failed: pi is gone/);
    count += 1; console.log('PASS mode first: a failing judge never loses the question');
  }
  {
    const { calls, deps } = flowDeps({ forms: [{ base: 'water' }] });
    const r = await logic.askFlow(deps, { kind: 'after', seconds: 30 }, true);
    assert.equal(r.type, 'form'); assert.equal(r.form.base, 'water'); assert.deepEqual(calls.form, [30000]); assert.equal(calls.judge, 0);
    count += 1; console.log('PASS mode after:N: the user answers in time, the judge is not asked');
  }
  {
    const { calls, deps } = flowDeps({ forms: [{ timeout: true }] });
    const r = await logic.askFlow(deps, { kind: 'after', seconds: 30 }, true);
    assert.equal(r.type, 'judge'); assert.deepEqual(calls.form, [30000]); assert.equal(calls.judge, 1);
    count += 1; console.log('PASS mode after:N: nobody answered in N seconds, the judge answers');
  }
  {
    const { calls, deps } = flowDeps({ forms: [{ timeout: true }, { base: 'light' }], judge: { status: 'unknown', reason: 'x' } });
    const r = await logic.askFlow(deps, { kind: 'after', seconds: 5 }, true);
    assert.equal(r.type, 'form'); assert.equal(r.form.base, 'light');
    assert.deepEqual(calls.form, [5000, null]);   // after the judge said unknown the form is shown again WITHOUT a timer
    assert.equal(calls.judge, 1);
    count += 1; console.log('PASS mode after:N: a judge unknown after the timeout shows the form again, without a timer');
  }
  {
    for (const mode of [{ kind: 'first', seconds: 0 }, { kind: 'after', seconds: 1 }]) {
      const { calls, deps } = flowDeps({ forms: [{ base: 'light' }] });
      const r = await logic.askFlow(deps, mode, false);   // not judgeable (a decision, a card, a text question)
      assert.equal(calls.judge, 0, mode.kind);
      assert.equal(r.type, 'form');
      assert.deepEqual(calls.form.slice(0, 1), [null]);
    }
    count += 1; console.log('PASS a question that may not be judged never reaches the judge, and never gets a timer');
  }
  {
    // work order 76 round 2: an answer that does NOT count on this device never ends the question (real phone, low confidence)
    for (const mode of [{ kind: 'first', seconds: 0 }, { kind: 'after', seconds: 5 }]) {
      const forms = mode.kind === 'after' ? [{ timeout: true }, { base: 'light' }] : [{ base: 'light' }];
      const { calls, deps } = flowDeps({ judge: notCounting, forms });
      const r = await logic.askFlow(deps, mode, true);
      assert.equal(r.type, 'form', mode.kind);
      assert.equal(r.form.base, 'light');
      assert.match(calls.notes[0], /stored for you to confirm, but it does not count on this device \(phone: .*the question stays with the user/);
      assert.equal(calls.judge, 1);
    }
    const noPolicy = flowDeps({ judge: { status: 'provisional' } });                 // no policy verdict at all: it does not count
    assert.equal((await logic.askFlow(noPolicy.deps, { kind: 'first', seconds: 0 }, true)).type, 'form');
    count += 1; console.log('PASS an answer that does not count on this device never ends the question');
    const { deps: skipped } = flowDeps({ judge: { status: 'skipped', reason: 'only a plain rune question is judged' } });
    assert.equal((await logic.askFlow(skipped, { kind: 'first', seconds: 0 }, true)).type, 'form');
    count += 1; console.log('PASS only the status provisional ends the flow without the user');
  }
  {
    // work order 148 round 2 (review 148, M3): an answer that the MARK GUARD refuses does not count (judge_store.decide asks the guard): the flow never says "it counts",
    // mode first shows the form, mode after:90 brings it back (without a timer), and the text for the agent names the guard
    const refused = { status: 'provisional', key: 'c'.repeat(64), model: 'anthropic/claude-opus-5-5',
      answer: { base: 'water', states: ['normal'], handling: 'normal (no special rule)', confidence: 0.95, reason: 'A plain blue rune.' },
      policy: { device_class: 'phone', counts: false, reason: 'mark guard: the picture is not a clean normal water rune: against the nearest of 12 clean runes that the user confirmed it has 623 strong pixels' } };
    for (const mode of [{ kind: 'first', seconds: 0 }, { kind: 'after', seconds: 90 }]) {
      const forms = mode.kind === 'after' ? [{ timeout: true }, { base: 'water', states: ['weathered'] }] : [{ base: 'water', states: ['weathered'] }];
      const { calls, deps } = flowDeps({ judge: refused, forms });
      const r = await logic.askFlow(deps, mode, true);
      assert.equal(r.type, 'form', mode.kind);                                     // the user is asked: the answer of the form is the result
      assert.deepEqual(r.form.states, ['weathered']);
      assert.deepEqual(calls.form, mode.kind === 'after' ? [90000, null] : [null]);   // after:90: the form came back, without a timer
      assert.equal(calls.judge, 1);
      assert.match(calls.notes[0], /it does not count on this device \(phone: mark guard: the picture is not a clean normal water rune.*the question stays with the user/);
    }
    const text = logic.judgeText(refused);
    assert.match(text, /it does NOT count \(mark guard: the picture is not a clean normal water rune/);
    assert.doesNotMatch(text, /counts like a user answer/);
    const yes = logic.judgeText({ ...refused, policy: { device_class: 'phone', counts: true, reason: '' } });
    assert.match(yes, /it counts like a user answer in the pre-touch checks, for the picture of this question \(the policy and the mark guard said yes; the turn compares the live cell/);
    count += 1; console.log('PASS an answer that the mark guard refuses never ends the question (modes first and after:90), and the text names the guard');
  }

  // ---- work order 76 round 2: the idle timer of after:N ------------------------------------------------------------------------
  {
    const clock = { now: 0, jobs: [] };
    const timers = {
      setTimeout: (fn, ms) => { const job = { at: clock.now + ms, fn, live: true }; clock.jobs.push(job); return job; },
      clearTimeout: (job) => { job.live = false; },
    };
    const advance = (to) => { clock.now = to; for (const job of clock.jobs) if (job.live && job.at <= to) { job.live = false; job.fn(); } };
    // no key: it fires once at N
    let fired = 0;
    const idle = logic.idleTimer(30000, () => { fired += 1; }, timers);
    idle.start();
    assert.equal(idle.armed, true);
    advance(29999); assert.equal(fired, 0);
    advance(30000); assert.equal(fired, 1);
    advance(90000); assert.equal(fired, 1, 'once');
    // a key at N-1 s: it never fires, not at N and not later
    clock.now = 0; clock.jobs.length = 0; fired = 0;
    const typing = logic.idleTimer(30000, () => { fired += 1; }, timers);
    const seen = [];
    const component = logic.watchKeys({ render: () => ['x'], handleInput: (d) => { seen.push(d); return 'handled'; }, invalidate() {} }, typing);
    typing.start();
    advance(29000);
    assert.equal(component.handleInput('a'), 'handled');                  // the key still reaches the form
    assert.deepEqual(seen, ['a']);
    assert.equal(typing.armed, false);
    advance(30000); advance(120000);
    assert.equal(fired, 0, 'a user who typed is never interrupted');
    assert.deepEqual(component.render(80), ['x']);
    // stop() (the form ended) and a zero or missing time never arm it
    clock.jobs.length = 0;
    const stopped = logic.idleTimer(5000, () => { fired += 1; }, timers);
    stopped.start(); stopped.stop(); stopped.start(); advance(99999);
    assert.equal(fired, 0);
    assert.equal(logic.idleTimer(0, () => { fired += 1; }, timers).start(), undefined);
    assert.equal(clock.jobs.filter((j) => j.live).length, 0);
    count += 1; console.log('PASS after:N is an idle timer: a key before N stops it for good, the form still gets the key');
  }
  {
    const index = fs.readFileSync(path.join(__dirname, 'index.ts'), 'utf8');
    assert.match(index, /logic\.idleTimer\(afterMs \?\? 0, \(\) => done\(\{ timeout: true \}\)\)/);
    assert.match(index, /return logic\.watchKeys\(component, idle\)/);
    assert.match(index, /, signal, sandbox, true\);/, 'the normal form after wrong runs with the judge off');
    assert.match(index, /logic\.confirmArgs\(item\.key, verdict, extra, item\.stamp\)/);
    count += 1; console.log('PASS index.ts wires the idle timer, the judge-off form after wrong and the stamp');
  }
  console.log(`ASK_USER_LOGIC PASS ${count}`);
})().catch((e) => { console.error(e); process.exit(1); });
