'use strict';
// Issue #170 (黏腐之軌): --one-touch: the second touch of a rune ends the move, so the route enters no cell two times, the start included. Recorded boards, the real program with a fixed number of states, no clock.
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { Board, BoardSimulator } = require('../algorithm.js');

const LETTERS = 'wfgldh';
const FOUR = ['lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl', 'ghddgf/hdgdwg/ghglhh/wwhlhl/lhdggh', 'dhlwfw/hwdhdl/hgdwgf/fhwgfg/wgfwhl', 'gwlfgf/fdlffw/fldhld/wfwwgh/lwdhgw'];
const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'one-touch-170-'));
/** The output of the program for the board ROWS. */
function run(rows, ...options) {
  const file = path.join(dir, rows.replace(/\//g, '') + '.txt');
  if (!fs.existsSync(file)) fs.writeFileSync(file, rows.split('/').map(r => [...r].join(' ')).join('\n') + '\n');
  const done = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--workers=2', '--search-ms=0', ...options, '--search-states=150000'], { encoding: 'utf8' });
  return done.stdout + done.stderr;
}
/** The path of TEXT as cells, and the first cell that it enters a second time (undefined: none). */
function walked(text) {
  const line = /^\[TOS\] PATH=(.*)$/m.exec(text);
  assert.ok(line, text.slice(-700));
  const cells = line[1].split(' ');
  return { cells, twice: cells.find((c, i) => cells.indexOf(c) < i) };
}
/** The combos of the first batch and of all batches, played here. */
function combos(rows, cells) {
  const board = new Board(6, 5), way = cells.map(c => [+c[0], +c[2]]);
  board.fromArray(rows.split('/').map(r => [...r].map(c => LETTERS.indexOf(c))));
  for (let i = 1; i < way.length; i++) board.swap(...way[i - 1], ...way[i]);
  const sim = BoardSimulator.resolve(board, {});
  return [sim.firstCombos, sim.totalCombos];
}

test('the route enters no cell two times, it says so, and it still makes good combos; without the option the same boards get routes that would be cut', () => {
  let cut = 0;
  const most = [];
  for (const rows of FOUR.slice(0, 3)) {
    const text = run(rows, '--one-touch', '--combo-policy=auto', '--search-states=700000'), { cells, twice } = walked(text), [first, all] = combos(rows, cells);
    assert.strictEqual(twice, undefined, cells.join(' '));
    assert.ok(cells.length <= 30 && all >= 4, `${rows}: ${first} ${all}`);
    most.push(first);
    assert.match(text, /^\[TOS\] ONE_TOUCH=on /m);
    assert.match(text, new RegExp(`^\\[TOS\\] ONE_TOUCH_RESULT=${cells.length - 1} moves, no cell two times ok$`, 'm'));
    assert.doesNotMatch(text, /ABORT|MISS/);
    const plain = run(rows, '--combo-policy=auto');
    cut += walked(plain).twice !== undefined;
    assert.doesNotMatch(plain, /ONE_TOUCH/);
  }
  assert.ok(cut === 3 && Math.max(...most) >= 5, `${cut} of 3, first batch ${most}`);
});

test('every search knows it: beside each rule of a wave the route enters no cell two times', () => {
  const [one, two] = FOUR, engines = new Set();
  let met = 0;
  for (const [rows, options, engine] of [[one, ['--first-combos=5+']], [two, ['--first-combos=max']], [one, ['--first-wave-have=w,l,h'], /HaveSearch/], [two, ['--first-runes=15']], [one, ['--clear-all=f']], [two, ['--first-wave-no=g', '--first-wave-have=h']],
    [one, ['--keep=l', '--combo-policy=auto']], [two, ['--convert=start:5']], [one, ['--2-match=h', '--total-combos=6+']], [two, ['--start=0,0', '--end=5,4']], [one, ['--type-runes=l,6', '--combo-policy=auto']]]) {
    const text = run(rows, '--one-touch', ...options);
    if (/ABORT=/.test(text)) { assert.doesNotMatch(text, /ABORT=one-touch/, options.join(' ')); assert.doesNotMatch(text, /^\[TOS\] DRY_RUN/m); continue; }   // (a rule that no such route meets inside the work budget)
    const { cells, twice } = walked(text);
    assert.strictEqual(twice, undefined, `${options.join(' ')}: ${cells.join(' ')}`);
    if (engine) assert.match(text, engine);
    engines.add(/ engine=(\w+)/.exec(text)[1]);
    met++;
  }
  assert.ok(met >= 9 && engines.size >= 3, `${met} of 11 met, by ${[...engines]}`);
  assert.match(run(one, '--one-touch', '--clear-all=f'), /CLEAR_ALL=Fire:3\/3 ok/);
});

test('its routes are short, so the beams of the ladder are wide: six combos in the first batch, which 1,000 routes side by side do not find', () => {
  const text = run(FOUR[0], '--one-touch', '--first-combos=6+', '--search-states=400000'), { cells, twice } = walked(text);
  assert.match(text, /^\[TOS\] ESCALATE beam=1000 maxPath=30 result=short .*\n\[TOS\] ESCALATE beam=4000 maxPath=30 result=met first=6 /m);
  assert.deepStrictEqual([twice, combos(FOUR[0], cells)[0]], [undefined, 6]);
  assert.match(run(FOUR[0], '--first-combos=9+', '--search-states=30000'), /beam\/maxPath 300\/60 -> 600\/90 /);   // without the option: the ladder of before
});

test('what does not go beside it is refused: a rearrangement, a rune that must clear later, a touch route, the mechanic targets', () => {
  const [one] = FOUR, why = (...options) => { const text = run(one, '--one-touch', ...options); assert.doesNotMatch(text, /DRY_RUN=1|^\[TOS\] PATH=/m, options.join(' ')); return text; };
  assert.match(why('--rearrange'), /ABORT=rearrange-conflict --fire-route/);
  assert.match(why('--dissolve-later=0,0', '--first-wave-no=l'), /not supported .*--fire-route|--fire-route/);
  assert.match(why('--touch-route', '--touch-steps=40'), /--one-touch cannot be combined with a touch route/);
  assert.match(why('--l-groups=1'), /ABORT=mech-combined (?!.*one-touch)/);   // (it is not in the list of what goes beside them)
  // a stage plan and turn.py write a value behind each option
  const lines = value => run(one, value, '--first-combos=3+').split('\n').filter(line => /ONE_TOUCH|PATH=/.test(line));
  assert.deepStrictEqual(lines('--one-touch=yes'), lines('--one-touch'));
  assert.strictEqual(lines('--one-touch').length, 3);
  // the two frame modes take it: what stops here is the picture that did not come
  for (const mode of ['--spin-frame', '--turn-frame']) {
    const done = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), mode, '--dry', '--one-touch'], { encoding: 'utf8', input: '' });
    assert.match(done.stderr, /Incomplete turn frame/, mode);
  }
});

let finished = false;
process.on('exit', () => { fs.rmSync(dir, { recursive: true, force: true }); if (!finished) { console.log('FAIL the test file ended before all tests ran'); process.exitCode = 1; } });
let failed = 0;
for (const { name, fn } of tests) {
  const began = Date.now();
  try { fn(); console.log(`ok   ${name}${process.env.TEST_TIMES ? ` (${Date.now() - began} ms)` : ''}`); } catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e.stack || e)); }
}
console.log(`${tests.length - failed} of ${tests.length} passed`);
finished = true;
process.exitCode = failed ? 1 : 0;
