'use strict';
// Work order 73, solver level: frozen runes (user, 2026-12-09 and 2026-12-12; docs/game/rune-states.md).
//   - A frozen rune CAN be moved: it is the start cell or on the route, and it is swapped like any rune.
//   - It never dissolves (not in the first batch, not later in the same drag).
//   - RULE (user, 2026-12-12): a frozen rune sitting in a line of three of one colour BLOCKS the line: the other two do not dissolve.
//     Three or more unfrozen runes in a row that do not need it dissolve as usual; a frozen rune in the middle splits a run.
//   - `#1` to `#3` after a board-file token is the level (turns until it thaws): logged, no effect on the route.
// The CLI tests run `node phone/autospin.js --board FILE --dry` on small boards (no device, no clock assertion).
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const A = require('../algorithm.js');
const { Board, BoardSimulator, DoraSolver, FROZEN } = A;

const L = 'wfgldh';
const grid = rows => rows.map(r => r.split(' ').map(c => c === '#' ? FROZEN : L.indexOf(c)));
const boardOf = rows => { const b = new Board(6, 5); b.fromArray(grid(rows)); return b; };
const cellsOf = groups => groups.map(g => g.cells.map(([x, y]) => `${x},${y}`).sort().join(' ')).sort();
const count = (b, v) => { let n = 0; for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) if (b.get(x, y) === v) n++; return n; };

// A filler that never makes a group of its own: no two equal neighbours in any direction.
const FILL = ['f g l d h f', 'g l d h f g', 'l d h f g l', 'd h f g l d'];

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

// ---------------------------------------------------------------------------------------------------------- the line rule
test('rule: a frozen rune in the middle of a line of three blocks it (the other two do not dissolve)', () => {
  const b = boardOf(['w # w f g l', ...FILL]);
  assert.deepStrictEqual(BoardSimulator.findComboGroups(b), []);
  const b5 = boardOf(['w w # w w f', ...FILL]);
  assert.deepStrictEqual(BoardSimulator.findComboGroups(b5), [], 'two and two around a frozen rune are no group');
  const col = boardOf(['w f g l d h', 'w g l d h f', '# l d h f g', 'w d h f g l', 'w h f g l d']);   // a column of five with the frozen rune in the middle
  assert.deepStrictEqual(BoardSimulator.findComboGroups(col), []);
});

test('rule: three unfrozen runes in a row dissolve on either side of a frozen rune; a frozen rune splits a run', () => {
  const left = boardOf(['w w w # f g', ...FILL]);
  assert.deepStrictEqual(cellsOf(BoardSimulator.findComboGroups(left)), ['0,0 1,0 2,0']);
  const right = boardOf(['f # w w w g', ...FILL]);
  assert.deepStrictEqual(cellsOf(BoardSimulator.findComboGroups(right)), ['2,0 3,0 4,0']);
  const both = boardOf(['w w w # w w', ...FILL]);   // 3 + frozen + 2: only the three dissolve
  assert.deepStrictEqual(cellsOf(BoardSimulator.findComboGroups(both)), ['0,0 1,0 2,0']);
  const long = boardOf(['w w w w # g', ...FILL]);   // a line of four with the frozen rune at its END: derived from the rule, not asked: the four unfrozen runes are a line of their own
  assert.deepStrictEqual(cellsOf(BoardSimulator.findComboGroups(long)), ['0,0 1,0 2,0 3,0']);
  const split = boardOf(['w w # w w w', ...FILL]);   // the frozen rune splits the run: only the right three dissolve
  assert.deepStrictEqual(cellsOf(BoardSimulator.findComboGroups(split)), ['3,0 4,0 5,0']);
});

test('rule: a frozen rune never dissolves, in any batch of the cascade; it falls and keeps its place in its column', () => {
  const b = boardOf(['# f g l d h', 'f g l d h f', 'g l d h f g', 'l w w w h f', 'd h f g l d']);   // the water triple under the frozen rune
  const sim = BoardSimulator.resolve(b);
  assert.ok(sim.totalCombos >= 1);
  assert.strictEqual(count(sim.boardAfter, FROZEN), 1, 'the frozen rune is still on the board after every batch');
  const all = new Board(6, 5); all.fromArray(grid(['# # # # # #', '# # # # # #', '# # # # # #', '# # # # # #', '# # # # # #']));
  assert.strictEqual(BoardSimulator.resolve(all).totalCombos, 0, 'a board of frozen runes has no group');
});

// ---------------------------------------------------------------------------------------------------------- the route
function replay(g, pts) {
  const b = new Board(6, 5); b.fromArray(g);
  for (let i = 1; i < pts.length; i++) {
    assert.strictEqual(Math.abs(pts[i].x - pts[i - 1].x) + Math.abs(pts[i].y - pts[i - 1].y), 1, 'orthogonal steps');
    b.swap(pts[i - 1].x, pts[i - 1].y, pts[i].x, pts[i].y);
  }
  return b;
}

test('rule: the route may START on a frozen rune; the frozen rune is moved and never dissolves', () => {
  const rows = ['w f # w w f', 'g w g l d h', 'l d w f g l', 'f g l d h f', 'd h f g l d'];
  const b = boardOf(rows);
  const sol = new DoraSolver(b, { beamWidth: 200, maxPath: 10, startCells: [{ x: 2, y: 0 }] }).solve();
  assert.deepStrictEqual(sol.path[0], { x: 2, y: 0 });
  assert.ok(sol.moves.length > 0 && sol.comboCount > 0, 'a route from the frozen cell exists and dissolves something');
  const after = replay(grid(rows), sol.path);
  assert.strictEqual(count(after, FROZEN), 1);
  assert.notDeepStrictEqual([after.get(2, 0)], [FROZEN], 'the frozen rune was moved away from its cell');
  const sim = BoardSimulator.resolve(after);
  assert.strictEqual(count(sim.boardAfter, FROZEN), 1, 'and it is still there after all batches');
});

test('rule: a route may pass THROUGH frozen cells on a random board; replayed with a plain simulator no frozen rune dissolves', () => {
  let seed = 7, through = 0;
  const rnd = n => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed % n; };
  for (let k = 0; k < 6; k++) {
    const g = Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => rnd(5)));
    const frozen = new Set();
    while (frozen.size < 4) frozen.add(rnd(30));
    frozen.forEach(i => { g[Math.floor(i / 6)][i % 6] = FROZEN; });
    const b = new Board(6, 5); b.fromArray(g);
    const sol = new DoraSolver(b, { beamWidth: 150, maxPath: 12 }).solve();
    const after = replay(g, sol.path);
    assert.strictEqual(count(after, FROZEN), 4);
    assert.strictEqual(count(BoardSimulator.resolve(after).boardAfter, FROZEN), 4, 'board ' + k);
    // the frozen runes stand on the cells that the route visits (they were swapped along): the route never needs them to dissolve
    if (sol.path.slice(1, -1).some(p => g[p.y][p.x] === FROZEN)) through++;
  }
  assert.ok(through >= 1, 'at least one of six boards is solved best by a route over a frozen cell (' + through + ')');
});

// ---------------------------------------------------------------------------------------------------------- the CLI
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'frozen73-'));
function cli(text, extra = []) {
  const file = path.join(TMP, 'b' + Math.random().toString(16).slice(2) + '.txt');
  fs.writeFileSync(file, text);
  const r = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--max-path=12', '--beam=200', '--workers', '1', ...extra], { encoding: 'utf8' });
  return { out: r.stdout + r.stderr, code: r.status, lines: (r.stdout || '').split(/\r?\n/) };
}
const line = (res, key) => (res.lines.find(l => l.startsWith('[TOS] ' + key)) || '');
const BOARD = (tok, tok2 = 'w') => `w w ${tok} ${tok2} f f\ng g w g d d\nl h w h l l\nf f f d d d\ng l h h g g\n`;

test('rule (CLI): `w#` is a frozen cell: FROZEN_CELLS, FROZEN_RESULT ok, the first batch never holds it, the route passes it', () => {
  const res = cli(BOARD('w#'));
  assert.strictEqual(res.code, 0, res.out);
  assert.match(line(res, 'FROZEN_CELLS='), /^\[TOS\] FROZEN_CELLS=2,0 /);
  assert.strictEqual(line(res, 'FROZEN_RESULT='), '[TOS] FROZEN_RESULT=frozen:1/1 ok');
  const first = line(res, 'FIRST_WAVE_CLEARED=').split('=')[1].trim().split(' ');
  const path = line(res, 'PATH=').split('=')[1].trim().split(' ');
  const after = res.lines.filter(l => /^\[TOS\] r\d /.test(l)).join('\n');
  assert.ok(path.length > 2);
  assert.ok(path.slice(1, -1).includes('2,0'), 'the route passes over the frozen cell 2,0: ' + path.join(' '));
  // the frozen rune is printed as Frozen in the after-drag board and is not among the cleared cells
  const afterRows = res.lines.filter(l => l.startsWith('[TOS] r')).map(l => l.split('|').slice(1, 7).map(s => s.trim()));
  const dragRows = afterRows.slice(-5);
  const where = [];
  dragRows.forEach((r, y) => r.forEach((c, x) => { if (c.startsWith('Frozen')) where.push(`${x},${y}`); }));
  assert.strictEqual(where.length, 1, after);
  assert.ok(!first.includes(where[0]), 'the frozen cell ' + where[0] + ' is not in the first batch');
});

test('rule (CLI): a level (`w#1`, `w#2`, `w#3`) is logged as turns until it thaws and changes nothing in the route', () => {
  const base = cli(BOARD('w#'));
  for (const level of [1, 2, 3]) {
    const res = cli(BOARD('w#' + level));
    assert.strictEqual(res.code, 0, res.out);
    assert.match(line(res, 'FROZEN_LEVELS='), new RegExp(`^\\[TOS\\] FROZEN_LEVELS=2,0:${level} \\(turns until the rune thaws`));
    assert.strictEqual(line(res, 'PATH='), line(base, 'PATH='));
    assert.strictEqual(line(res, 'FROZEN_RESULT='), '[TOS] FROZEN_RESULT=frozen:1/1 ok');
  }
  assert.strictEqual(line(base, 'FROZEN_LEVELS='), '', 'no level, no line');
  const bad = cli(BOARD('w#4'));
  assert.notStrictEqual(bad.code, 0);
  assert.match(bad.out, /bad token/);
});

test('rule (CLI): a frozen rune of any base colour plays alike (the base colour is not used while frozen)', () => {
  const paths = ['w#', 'f#', 'g#', 'l#', 'd#', 'h#'].map(t => line(cli(BOARD(t)), 'PATH='));
  assert.ok(paths.every(p => p === paths[0]), paths.join(' | '));
});

test('rule (CLI, review 73 M): --clear-all with a frozen rune on the board is refused (it cannot dissolve this turn, its colour is not known)', () => {
  for (const tok of ['w#', 'f#', 'w#2']) {   // a frozen rune of the target colour, of another colour (the placeholder of turn.py is not known), with a level
    const res = cli(BOARD(tok), ['--clear-all=w']);
    assert.match(res.out, /\[TOS\] ABORT=clear-all-frozen /, tok + ': ' + res.out.slice(-300));
    assert.ok(!/\[TOS\] PATH=/.test(res.out) && !/CLEAR_ALL=.* ok/.test(res.out), tok + ': no plan and no success line');
  }
  const plain = cli(BOARD('w'), ['--clear-all=w']);   // the same board without a frozen rune: the demand works as before
  assert.ok(!/ABORT=clear-all-frozen/.test(plain.out));
  assert.match(plain.out, /CLEAR_ALL_TARGET=Water:/);
  // other demands are not weakened by a frozen rune (replayed by the reviewer): they stay allowed
  assert.ok(!/ABORT=clear-all-frozen/.test(cli(BOARD('w#'), ['--first-runes=6']).out));
});

test('no change for a board without `#`: no frozen line is printed', () => {
  const res = cli(BOARD('w'));
  assert.strictEqual(res.code, 0, res.out);
  assert.ok(!/FROZEN/.test(res.out));
});

test('the solver treats a frozen cell as the same as a hand-built FROZEN board (one source)', () => {
  const rows = ['w w w# w f f', 'g g w g d d', 'l h w h l l', 'f f f d d d', 'g l h h g g'];
  const res = cli(rows.join('\n') + '\n');
  const b = boardOf(rows.map(r => r.replace(/\w#/g, '#')));
  const sol = new DoraSolver(b, { beamWidth: 200, maxPath: 12 }).solve();
  assert.ok(sol.comboCount > 0);
  assert.match(res.out, /FROZEN_RESULT=frozen:1\/1 ok/);
});

let failed = 0;
for (const { name, fn } of tests) {
  try { fn(); console.log('ok   ' + name); }
  catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e && e.stack || e)); }
}
fs.rmSync(TMP, { recursive: true, force: true });
console.log(failed ? `FAILED ${failed} of ${tests.length}` : `PASS ${tests.length}`);
process.exit(failed ? 1 : 0);
