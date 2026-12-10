'use strict';
// Work order 61, solver level (no CLI, no clock): cells where a touch ends the move (CELL_FLAGS.TOUCH_ENDS), the exact first-runes search
// (ExactRunesSearch) and the enhanced rune identity (ENHANCED_BASE, firstEnhancedByType, firstWaveHaveEnhancedTypes).
// Boards: relic 多重分裂 of 2026-12-10 (phone/fixtures/relic: bar2.board, w2.board, w3.board). Work is counted in states.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const A = require('../algorithm.js');
const { Board, BoardSimulator, DoraSolver, HaveSearch, ExactRunesSearch, TargetPlanner, CELL_FLAGS, ENHANCED_BASE, FROZEN, SHIELD_BASE, CURSE_BASE, baseType, isEnhanced } = A;

const FIX = path.join(__dirname, 'fixtures', 'relic');
const LETTERS = 'wfgldh';

// Board file reader of this test: letter + suffixes s (touch ends the move) and e (enhanced), as phone/autospin.js readBoardFromFile.
function readBoard(file, enhancedOn = true) {
  const rows = fs.readFileSync(file, 'utf8').split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('#'));
  const grid = [], flags = [];
  for (const row of rows) {
    const g = [], f = [];
    for (const tok of row.split(/\s+/)) {
      let core = tok, fl = 0, enh = false;
      while (/[se]$/.test(core)) { if (core.endsWith('s')) fl |= CELL_FLAGS.TOUCH_ENDS; else enh = true; core = core.slice(0, -1); }
      g.push(LETTERS.indexOf(core) + (enh && enhancedOn ? ENHANCED_BASE : 0));
      f.push(fl);
    }
    grid.push(g); flags.push(f);
  }
  const board = new Board(6, 5);
  board.fromArray(grid);
  return { board, flags, grid };
}

// Independent replay: apply the drag swaps to a plain copy and resolve with the plain simulator.
function replay(grid, pts) {
  const b = new Board(6, 5);
  b.fromArray(grid);
  for (let i = 1; i < pts.length; i++) {
    assert.strictEqual(Math.abs(pts[i].x - pts[i - 1].x) + Math.abs(pts[i].y - pts[i - 1].y), 1, 'orthogonal steps');
    b.swap(pts[i - 1].x, pts[i - 1].y, pts[i].x, pts[i].y);
  }
  return { board: b, sim: BoardSimulator.resolve(b, { trackEnhanced: true }) };
}

// The rule of the flag: the route never starts on, and never passes through, a TOUCH_ENDS cell; it may end on one.
function assertTouchRule(flags, pts, label) {
  const ends = p => (flags[p.y][p.x] & CELL_FLAGS.TOUCH_ENDS) !== 0;
  assert.ok(!ends(pts[0]), label + ': starts on a TOUCH_ENDS cell');
  for (let i = 1; i < pts.length - 1; i++) assert.ok(!ends(pts[i]), `${label}: passes through ${pts[i].x},${pts[i].y} at step ${i}`);
}

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

// ---------------------------------------------------------------------------------------------------------------- touch ends
test('bar 2: the exact search reaches exactly 23 runes; the last step enters a shot cell (22 is the most without it)', () => {
  const { board, flags, grid } = readBoard(path.join(FIX, 'bar2.board'));
  const plain = grid.map(r => r.slice());
  // Start 4,1 is the commander's start; beam 1500 found 48 moves (relic-run/s23.py). One start cell keeps the test short: 150k states.
  const search = new ExactRunesSearch(board, { minFirstRunes: 23, exactFirstRunes: true, flags, exactBeamWidth: 1500, maxPath: 60, exactStarts: [{ x: 4, y: 1 }] });
  const sol = search.solve();
  assert.ok(sol, 'a route was found: ' + JSON.stringify(search.stats));
  assert.strictEqual(sol.firstRunes, 23);
  assertTouchRule(flags, sol.path, 'exact');
  const last = sol.path[sol.path.length - 1];
  assert.ok(last.y === 0 || last.y === 4, 'the last step enters a shot cell: ' + last.x + ',' + last.y);
  assert.ok(sol.path.slice(0, -1).every(p => p.y >= 1 && p.y <= 3), 'the route inside rows 1 to 3');
  const { sim } = replay(plain, sol.path);
  assert.strictEqual(sim.firstRunes, 23, 'independent replay');
  assert.ok(search.stats.states <= 300000, 'work: ' + search.stats.states);
  // Without the last-step rule (the shot rows may never be entered) the same search cannot reach 23 in the same work.
  const strict = flags.map(r => r.map(v => v ? CELL_FLAGS.NO_SWAP : 0));
  const s2 = new ExactRunesSearch(board, { minFirstRunes: 23, exactFirstRunes: true, flags: strict, exactBeamWidth: 1500, maxPath: 60, exactStarts: [{ x: 4, y: 1 }] });
  assert.strictEqual(s2.solve(), null);
});

test('the exact search is judged by the full simulator: a plan never violates another demand', () => {
  const { board, flags } = readBoard(path.join(FIX, 'bar2.board'));
  // 23 runes and no Dark in the first batch is impossible here? Either way the answer must hold both, or be null.
  const s = new ExactRunesSearch(board, { minFirstRunes: 23, exactFirstRunes: true, flags, firstWaveNoTypes: [4], exactBeamWidth: 300, maxPath: 40, exactStarts: [{ x: 4, y: 1 }], maxStates: 60000 });
  const sol = s.solve();
  if (sol !== null) {
    assert.strictEqual(sol.firstRunes, 23);
    assert.strictEqual(sol.firstClearedByType[4], 0);
  }
  assert.ok(s.stats.states <= 60000 + 4 * 300, 'the budget is a count of states: ' + s.stats.states);
});

test('the work budget of the exact search is a count of states and it stops by itself', () => {
  const { board, flags } = readBoard(path.join(FIX, 'bar2.board'));
  const s = new ExactRunesSearch(board, { minFirstRunes: 23, exactFirstRunes: true, flags, exactBeamWidth: 800, maxPath: 60, maxStates: 20000 });
  assert.strictEqual(s.solve(), null);
  assert.strictEqual(s.stats.stopped, 'states');
  assert.ok(s.stats.states >= 20000 && s.stats.states < 20000 + 2000, String(s.stats.states));
});

test('counting proof: impossible() names the reason, and says nothing when the count is possible', () => {
  const { board } = readBoard(path.join(FIX, 'bar2.board'));
  assert.strictEqual(ExactRunesSearch.impossible(board, { minFirstRunes: 23, exactFirstRunes: true }), null);
  // Wood has one rune only, so 29 runes sit in colours with a full group
  assert.match(ExactRunesSearch.impossible(board, { minFirstRunes: 30, exactFirstRunes: true }), /at most 29 runes can clear in the first batch \(29 runes sit in colours with a full group, 30 cells can dissolve\)/);
  assert.match(ExactRunesSearch.impossible(board, { minFirstRunes: 31, exactFirstRunes: false }), /at most 29 runes/);
  // two runes can never form a group (three needed) unless a colour is a 2-match colour
  assert.match(ExactRunesSearch.impossible(board, { minFirstRunes: 2, exactFirstRunes: true }), /a group needs 3 runes/);
  assert.strictEqual(ExactRunesSearch.impossible(board, { minFirstRunes: 2, exactFirstRunes: true, twoMatch: [0, 1, 2, 3, 4, 5] }), null);
  // colours that may not clear in the first batch do not count
  assert.match(ExactRunesSearch.impossible(board, { minFirstRunes: 20, exactFirstRunes: true, firstWaveNoTypes: [0, 1, 2, 3] }), /at most \d+ runes can clear/);
  // fixed and dead runes (a cell that cannot be entered and cannot dissolve) do not count: Dark has 7 runes, 5 of them fixed and dead
  const dead = Array.from({ length: 5 }, () => Array(6).fill(0));
  let nd = 0;
  for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) if (board.get(x, y) === 4 && nd < 5) { dead[y][x] = CELL_FLAGS.NO_SWAP | CELL_FLAGS.NO_DISSOLVE; nd++; }
  assert.strictEqual(nd, 5);
  assert.match(ExactRunesSearch.impossible(board, { minFirstRunes: 23, exactFirstRunes: true, flags: dead }), /at most 22 runes can clear/);
  assert.strictEqual(ExactRunesSearch.impossible(board, { minFirstRunes: 22, exactFirstRunes: true, flags: dead }), null);
  // a colour that may not clear in the first batch, a sealed column, a conversion
  assert.match(ExactRunesSearch.impossible(board, { minFirstRunes: 23, exactFirstRunes: true, sealedColumns: [0, 1, 2] }), /at most 18 runes|at most/);
  assert.strictEqual(ExactRunesSearch.impossible(board, { minFirstRunes: 31, exactFirstRunes: true, convertType: 0 }), null, 'a conversion changes the counts');
});

test('review 61 L: no proof by counting when a frozen or cursed rune can be moved into a cell that cannot dissolve', () => {
  // f# wx w w w w / w f f f f f / w g g g g g / l l l l l l / d d d d d d   (# frozen, x NO_DISSOLVE): 29 runes clear after ONE move
  const L = 'wfgld';
  const rows = ['f w w w w w', 'w f f f f f', 'w g g g g g', 'l l l l l l', 'd d d d d d'];
  const grid = rows.map(r => r.split(' ').map(c => L.indexOf(c)));
  grid[0][0] = FROZEN;
  const flags = Array.from({ length: 5 }, () => Array(6).fill(0));
  flags[0][1] = CELL_FLAGS.NO_DISSOLVE;
  const b = new Board(6, 5); b.fromArray(grid);
  assert.strictEqual(ExactRunesSearch.impossible(b, { minFirstRunes: 29, exactFirstRunes: true, flags }), null);
  const sol = new DoraSolver(b, { beamWidth: 100, maxPath: 6, flags, minFirstRunes: 29, exactFirstRunes: true }).solve();
  assert.strictEqual(sol.firstRunes, 29, 'the solver reaches 29, so a proof of "at most 28" would be false');
  // without the frozen rune the proof stands
  const g2 = grid.map(r => r.slice()); g2[0][0] = 1;
  const b2 = new Board(6, 5); b2.fromArray(g2);
  assert.match(ExactRunesSearch.impossible(b2, { minFirstRunes: 30, exactFirstRunes: true, flags }), /at most/);
});

test('review 61 L: a hazard cell is a dead cell for the counting proof of a board with a frozen rune', () => {
  const L = 'wfgld';
  const rows = ['f w w w w w', 'w f f f f f', 'w g g g g g', 'l l l l l l', 'd d d d d d'];
  const grid = rows.map(r => r.split(' ').map(c => L.indexOf(c)));
  grid[0][0] = FROZEN;
  const b = new Board(6, 5); b.fromArray(grid);
  const hazard = [{ x: 1, y: 0 }];
  assert.strictEqual(ExactRunesSearch.impossible(b, { minFirstRunes: 29, exactFirstRunes: true, hazardPositions: hazard }), null);
  const sol = new DoraSolver(b, { beamWidth: 100, maxPath: 6, hazardPositions: hazard, minFirstRunes: 29, exactFirstRunes: true }).solve();
  assert.strictEqual(sol.firstRunes, 29, 'the solver reaches 29 with the hazard cell, so "at most 28" would be false');
  const g2 = grid.map(r => r.slice()); g2[0][0] = 1;            // no frozen rune: the proof stands
  const b2 = new Board(6, 5); b2.fromArray(g2);
  assert.match(ExactRunesSearch.impossible(b2, { minFirstRunes: 30, exactFirstRunes: true, hazardPositions: hazard }), /at most/);
});

test('TOUCH_ENDS invariants on 30 random boards: DoraSolver, HaveSearch and ExactRunesSearch never start on or pass through the cell', () => {
  let seed = 61;
  const rnd = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
  let ended = 0;
  for (let n = 0; n < 30; n++) {
    const grid = Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => Math.floor(rnd() * 6)));
    const flags = Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => (rnd() < 0.25 ? CELL_FLAGS.TOUCH_ENDS : 0)));
    const board = new Board(6, 5); board.fromArray(grid);
    const dora = new DoraSolver(board, { beamWidth: 40, maxPath: 14, flags }).solve();
    if (dora.moves.length > 0) { assertTouchRule(flags, dora.path, 'dora #' + n); if (flags[dora.path[dora.path.length - 1].y][dora.path[dora.path.length - 1].x]) ended++; }
    const ex = new ExactRunesSearch(board, { minFirstRunes: 6, exactFirstRunes: false, flags, exactBeamWidth: 30, maxPath: 10, maxStates: 8000 }).solve();
    if (ex) assertTouchRule(flags, ex.path, 'exact #' + n);
    const hs = new HaveSearch(board, { firstWaveHaveTypes: [0, 1, 2], flags, haveBeamWidth: 60, maxPath: 12 }).solve();
    if (hs) assertTouchRule(flags, hs.path, 'have #' + n);
  }
  assert.ok(ended >= 1, 'at least once the best route ends on such a cell (the rule is used, not only obeyed)');
});

test('a board where every cell but one is TOUCH_ENDS: the solver has no route and says so (empty solution)', () => {
  const { board } = readBoard(path.join(FIX, 'bar2.board'));
  const flags = Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => CELL_FLAGS.TOUCH_ENDS));
  flags[2][2] = 0;
  const sol = new DoraSolver(board, { beamWidth: 20, maxPath: 8, flags }).solve();
  // the only start is (2,2); every neighbour is a terminal cell: a one-move route at most
  assert.ok(sol.moves.length <= 1, String(sol.moves.length));
  if (sol.moves.length === 1) assert.deepStrictEqual([sol.startX, sol.startY], [2, 2]);
});

test('the planner treats a TOUCH_ENDS cell as untouchable (stricter than DoraSolver)', () => {
  const { board, flags } = readBoard(path.join(FIX, 'bar2.board'));
  const planner = new TargetPlanner(board, { flags, minFirstCombos: 4, beamWidth: 200, maxPath: 30 });
  assert.strictEqual(planner.movable(2, 0), false);
  assert.strictEqual(planner.movable(2, 2), true);
  const r = planner.solve();
  if (r.solution) assert.ok(r.solution.path.every(p => p.y >= 1 && p.y <= 3));
});

// -------------------------------------------------------------------------------------------------------------------- enhanced
test('enhanced encoding: base colour, shield and curse stay what they were', () => {
  for (let t = 0; t < 6; t++) {
    assert.strictEqual(baseType(ENHANCED_BASE + t), t);
    assert.ok(isEnhanced(ENHANCED_BASE + t));
    assert.ok(!isEnhanced(t) && !isEnhanced(SHIELD_BASE + t) && !isEnhanced(CURSE_BASE + t));
    assert.strictEqual(baseType(SHIELD_BASE + t), t);
    assert.strictEqual(baseType(CURSE_BASE + t), t);
  }
  assert.strictEqual(baseType(FROZEN), FROZEN);
  assert.strictEqual(baseType(-1), -1);
});

test('enhanced runes match as their colour and are counted per colour in the first batch (and only when asked)', () => {
  const { board, grid } = readBoard(path.join(FIX, 'w3.board'));
  const on = BoardSimulator.resolve(board, { trackEnhanced: true });
  assert.deepStrictEqual(on.firstEnhancedByType.slice(0, 5), [3, 3, 3, 3, 3]);
  assert.strictEqual(on.firstEnhancedByType[5], 0);
  const off = BoardSimulator.resolve(board, {});
  assert.deepStrictEqual(off.firstEnhancedByType, [0, 0, 0, 0, 0, 0], 'not counted without trackEnhanced');
  // the same board without the mark gives the same dissolve: the mark changes nothing about matching
  const { board: plain } = readBoard(path.join(FIX, 'w3.board'), false);
  const p = BoardSimulator.resolve(plain, {});
  assert.strictEqual(p.firstRunes, on.firstRunes);
  assert.strictEqual(p.totalCombos, on.totalCombos);
  assert.ok(grid.flat().some(v => v >= ENHANCED_BASE));
});

test('the mark travels with the rune through a drag swap', () => {
  const b = new Board(6, 5);
  b.fromArray([[ENHANCED_BASE + 0, 1, 2, 3, 4, 5], [1, 2, 3, 4, 5, 0], [2, 3, 4, 5, 0, 1], [3, 4, 5, 0, 1, 2], [4, 5, 0, 1, 2, 3]]);
  b.swap(0, 0, 1, 0);
  assert.strictEqual(b.get(1, 0), ENHANCED_BASE + 0);
  assert.strictEqual(b.get(0, 0), 1);
});

test('DoraSolver finds a route that clears an enhanced rune of each demanded colour in the first batch (w3 board)', () => {
  const { board, grid } = readBoard(path.join(FIX, 'w3.board'));
  const sol = new DoraSolver(board, { beamWidth: 80, maxPath: 30, firstWaveHaveEnhancedTypes: [0, 1, 2, 3, 4] }).solve();
  assert.ok(sol.moves.length > 0);
  const { sim } = replay(grid, sol.path);
  for (let t = 0; t < 5; t++) assert.ok(sim.firstEnhancedByType[t] > 0, 'colour ' + t);
});

test('a lone enhanced rune must be brought into a group: the demand steers the route (independent replay)', () => {
  // Three Water runes only (one enhanced, far apart); nothing else can match, so the first batch holds Water only if the route builds a line.
  const g = [
    [0, 1, 2, 3, 4, 5],
    [1, 2, 3, 4, 5, 1],
    [2, 3, 4, 5, 1, 0],
    [3, 4, 5, 1, 2, 3],
    [4, 5, 1, 2, 3, 0],
  ];
  g[0][0] = ENHANCED_BASE + 0;
  const b = new Board(6, 5); b.fromArray(g);
  const sol = new DoraSolver(b, { beamWidth: 300, maxPath: 40, firstWaveHaveEnhancedTypes: [0] }).solve();
  const { sim } = replay(g, sol.path);
  assert.ok(sim.firstEnhancedByType[0] > 0, 'the enhanced Water rune dissolves in the first batch: ' + sol.path.length + ' cells');
});

test('a demanded colour with no enhanced rune is never met (the caller says so before any search)', () => {
  const { board } = readBoard(path.join(FIX, 'w3.board'), false);   // no enhanced mark on the board at all
  const sol = new DoraSolver(board, { beamWidth: 30, maxPath: 10, firstWaveHaveEnhancedTypes: [2] }).solve();
  const sim = BoardSimulator.resolve(sol.board, { trackEnhanced: true });
  assert.strictEqual(sim.firstEnhancedByType[2], 0);
});

test('the enhanced demand composes with a TOUCH_ENDS cell (the route does not pass through it)', () => {
  const { board, grid } = readBoard(path.join(FIX, 'w3.board'));
  const flags = Array.from({ length: 5 }, (_, y) => Array.from({ length: 6 }, (_, x) => (x === 3 ? CELL_FLAGS.TOUCH_ENDS : 0)));
  const sol = new DoraSolver(board, { beamWidth: 80, maxPath: 24, flags, firstWaveHaveEnhancedTypes: [0, 1, 2, 3, 4] }).solve();
  if (sol.moves.length > 0) assertTouchRule(flags, sol.path, 'w3 with a stop column');
  const { sim } = replay(grid, sol.path);
  for (let t = 0; t < 5; t++) assert.ok(sim.firstEnhancedByType[t] > 0, 'colour ' + t);
});

let failed = 0;
for (const { name, fn } of tests) {
  try { fn(); console.log('ok   ' + name); }
  catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e && e.stack || e)); }
}
console.log(failed ? `FAILED ${failed} of ${tests.length}` : `PASS ${tests.length}`);
process.exit(failed ? 1 : 0);
