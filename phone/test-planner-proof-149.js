'use strict';
// Issue #149: an empty list of the coverage planner (TargetPlanner) is a proof ("no board arrangement can meet the demand") only when the counts rule the demand out or when the planner looked at every
// possibility. autospin.js starts no wider search after a proof, so a false one is a false "No path". Three real ones: shielded runes (the planner lays plain runes only), "Clear ALL" of two types (it
// keeps the first 30 sets of lines of each type), and the shot rows of a recorded relic wave (no planner uses a cell that the finger cannot enter, but the runes in it clear).
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { Board, BoardSimulator, TargetPlanner, CELL_FLAGS, SHIELD_BASE, parseShieldRule } = require('../algorithm.js');
const { solveClearAllParallel, solveHaveParallel } = require('./parallel.js');

const LETTERS = 'wfgldh', [WATER, FIRE, WOOD, LIGHT, DARK, HEART] = [0, 1, 2, 3, 4, 5], PROOF = 'no-feasible-target', PART = 'no-target-in-part';
/** 'l+h/..' -> a board: a letter and, for a shielded rune, a plus. */
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => r.match(/[wfgldh]\+?/g).map(c => LETTERS.indexOf(c[0]) + (c[1] ? SHIELD_BASE : 0)))); return b; };
const under = (rule, fn) => { BoardSimulator.shieldRule = rule === null ? null : parseShieldRule(rule); try { return fn(); } finally { BoardSimulator.shieldRule = null; } };
/** The reason for "no plan": routes of one step from one cell, so nearly every target fails, and only the reason is looked at. */
const why = (b, options) => new TargetPlanner(b, { maxPath: 1, beamWidth: 1, maxTargets: 1, startCells: [{ x: 5, y: 4 }], ...options }).solve().reason;
const tests = [];
const test = (name, fn) => tests.push({ name, fn });

const SHIELDS = 'l+l+dhhl+/l+ghl+wg/wl+l+wwg/dwwl+fl+/dfhfhl+';   // the board of the owner's battle of 2026-12-26 with its 10 Light runes shielded
const CLEAR2 = 'wgwlfw/dwlhwh/whlghf/lwlghh/llwdhl';               // eight Light and eight Water (review 168B, O1)
const BAR2 = path.join(__dirname, 'fixtures', 'relic', 'bar2.board');   // relic wave 6: a touch in row 0 or 4 ends the move

let seed = 149;
const rand = n => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return Math.floor(seed / 0x7fffffff * n) % n; };
/** A random board made of lines, and a second one with the same runes: the runes that the finger can move are mixed. ONLY: these types stand in the lines and nowhere else. */
function pair({ only = [], shields = 0, sealed = [], fixed = 0 } = {}) {
  const grid = Array.from({ length: 5 }, () => Array(6).fill(-1)), flags = Array.from({ length: 5 }, () => Array(6).fill(0)), rest = [0, 1, 2, 3, 4, 5].filter(t => !only.includes(t));
  for (let n = 0, laid = 0; n < 60 && laid < 9; n++) {
    const across = rand(2) === 0, x = rand(across ? 4 : 6), y = rand(across ? 5 : 3), cells = [0, 1, 2].map(i => across ? [x + i, y] : [x, y + i]);
    if (cells.some(([a, b]) => grid[b][a] !== -1 || sealed.includes(a))) continue;
    const type = laid < only.length ? only[laid] : rand(6);
    for (const [a, b] of cells) grid[b][a] = type;
    laid++;
  }
  for (const row of grid) for (let x = 0; x < 6; x++) { if (row[x] === -1) row[x] = rest[rand(rest.length)]; if (rand(10) < shields) row[x] += SHIELD_BASE; }
  for (let n = 0; n < fixed; n++) flags[rand(5)][rand(6)] = rand(2) ? CELL_FLAGS.NO_SWAP | CELL_FLAGS.NO_PICKUP : CELL_FLAGS.TOUCH_ENDS;
  const made = new Board(6, 5), mixed = new Board(6, 5), free = [];
  made.fromArray(grid);
  for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) if (flags[y][x] === 0) free.push([x, y]);
  const runes = free.map(([x, y]) => grid[y][x]);
  for (let i = runes.length - 1; i > 0; i--) { const j = rand(i + 1); [runes[i], runes[j]] = [runes[j], runes[i]]; }
  mixed.fromArray(grid);
  free.forEach(([x, y], i) => mixed.set(x, y, runes[i]));
  return { made, mixed, options: { sealedColumns: sealed, flags } };
}

test('a demand that an arrangement of the same runes meets is never called impossible (900 random boards)', () => {
  const seen = { combos: 0, have: 0, clear: 0, part: 0 };
  for (let n = 0; n < 900; n++) {
    const rule = [null, 'keep_one', 'keep:3', 'clear_none', 'clear_all'][n % 5], only = [[], [LIGHT], [WATER, LIGHT], [FIRE, DARK]][rand(4)];
    const { made, mixed, options } = pair({ only, shields: [0, 1, 3, 5][rand(4)], sealed: [[], [], [0], [2], [0, 5]][rand(5)], fixed: [0, 0, 2, 6][rand(4)] });
    under(rule, () => {
      const sim = BoardSimulator.resolve(made, options);
      if (sim.shieldViolated || sim.firstCombos === 0) return;
      const asked = [];
      asked.push(['combos', { minFirstCombos: sim.firstCombos }], ['combos', { minFirstCombos: sim.firstCombos, exact: true }]);
      if (sim.firstAttrCombos > 0) asked.push(['combos', { minFirstCombos: sim.firstCombos, minFirstAttrCombos: sim.firstAttrCombos }]);
      asked.push(['have', { firstWaveHaveTypes: [0, 1, 2, 3, 4, 5].filter(t => sim.firstClearedByType[t] > 0) }]);
      const whole = only.filter(t => sim.firstClearedByType[t] > 0 && sim.firstClearedByType[t] === new TargetPlanner(made, { clearTypes: [t] }).clearTypeTotals[t]);
      if (whole.length > 0) asked.push(['clear', { clearTypes: whole }]);
      for (const [kind, demand] of asked) {
        const reason = why(mixed, { ...options, ...demand });
        assert.notStrictEqual(reason, PROOF, `${kind} ${JSON.stringify(demand)} rule ${rule} sealed ${options.sealedColumns} flags ${options.flags.map(r => r.join('')).join('|')} ${JSON.stringify(mixed.grid)}`);
        seen[kind]++;
        if (reason === PART) seen.part++;
      }
    });
  }
  assert.ok(seen.combos > 800 && seen.have > 300 && seen.clear > 100 && seen.part > 200, JSON.stringify(seen));   // enough of each kind, and enough of them with an empty list
});

test('what the counts rule out is a proof, with each shield rule', () => {
  const b = board(SHIELDS);   // plain: 6 Water, 3 Fire, 3 Wood, 3 Dark, 5 Heart: 2 + 1 + 1 + 1 + 1 combos; and 10 shielded Light
  const most = rule => under(rule, () => new TargetPlanner(b, {}).mostCombos());
  assert.deepStrictEqual([null, 'keep_one', 'keep:3', 'keep:9', 'clear_none', 'clear_all'].map(most), [9, 9, 8, 6, 6, 9]);   // 9, 9, 7, 1, 0 and 10 Light runes may clear
  for (const [rule, n] of [[null, 9], ['keep_one', 9], ['keep:3', 8], ['clear_none', 6], ['clear_all', 9]]) {
    assert.strictEqual(under(rule, () => why(b, { minFirstCombos: n + 1 })), PROOF, `${rule} ${n + 1}`);
    assert.notStrictEqual(under(rule, () => why(b, { minFirstCombos: n })), PROOF, `${rule} ${n}`);
  }
  assert.strictEqual(under('keep_one', () => why(b, { minFirstCombos: 7 })), PART);
  assert.strictEqual(under('keep_one', () => why(b, { minFirstCombos: 7, firstWaveNoTypes: [LIGHT] })), PROOF);   // Light may not clear in the first batch, and without it there are six combos
  assert.strictEqual(under('keep_one', () => why(b, { minFirstCombos: 5, sealedColumns: [0, 1, 2, 3] })), PROOF);   // ten cells hold three lines
  assert.strictEqual(why(b, { minFirstCombos: 10, convertType: LIGHT, convertCount: 5 }), PART);   // the finger makes more Light: no count holds
});

test('two demands of one call: combos with fewer non-Heart combos among them', () => {
  const b = board('hhhhhh/hhhhhh/wwwfff/gggddd/llldwf');   // 12 Hearts: four combos of them, and five others
  assert.strictEqual(why(b, { minFirstCombos: 8, minFirstAttrCombos: 4 }), PART);    // (before: a proof, because the planner lays non-Heart lines only)
  assert.strictEqual(why(b, { minFirstCombos: 10, minFirstAttrCombos: 4 }), PROOF);
  assert.strictEqual(why(b, { minFirstCombos: 6, minFirstAttrCombos: 6 }), PROOF);   // six non-Heart combos: the types allow five, and the planner looked at each of them
});

test('the drivers of the worker threads give the same reason', async () => {
  const quick = { maxPath: 1, beamWidth: 1 }, stops = Array.from({ length: 5 }, (_, y) => Array(6).fill(y < 4 ? CELL_FLAGS.TOUCH_ENDS : 0));
  assert.strictEqual((await solveClearAllParallel(board(CLEAR2), { clearTypes: [WATER, LIGHT], ...quick }, 2)).reason, PART);
  assert.strictEqual((await solveClearAllParallel(board(CLEAR2), { clearTypes: [WATER, LIGHT], sealedColumns: [0, 1, 2], ...quick }, 2)).reason, PROOF);   // 16 runes and 15 cells
  assert.strictEqual((await solveHaveParallel(board(CLEAR2), { firstWaveHaveTypes: [WATER, LIGHT, HEART], flags: stops, ...quick }, 2)).reason, PART);   // one row for the finger, and runes clear above it too
  assert.strictEqual((await solveHaveParallel(board(CLEAR2), { firstWaveHaveTypes: [WATER, LIGHT], sealedColumns: [0, 1, 2, 3, 4], ...quick }, 2)).reason, PROOF);   // one column holds one line
});

/** autospin.js on ROWS (or on a board file) with a fixed amount of work: no clock decides. */
function run(rows, ...options) {
  const file = rows.endsWith('.board') ? rows : path.join(os.tmpdir(), `proof-149-${process.pid}.txt`);
  if (file !== rows) fs.writeFileSync(file, rows.split('/').map(r => r.match(/[wfgldh]\+?/g).join(' ')).join('\n') + '\n');
  try { return spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--search-ms=0', '--search-states=400000', '--max-moves=120', ...options], { encoding: 'utf8' }).stdout; }
  finally { if (file !== rows) fs.unlinkSync(file); }
}

test('the real program finds a path on the three boards that it refused by a false proof', () => {
  const shield = run(SHIELDS, '--shield-rule=keep_one', '--first-combos=7+');
  assert.match(shield, /PLANNER=failed reason=no-target-in-part /);
  assert.match(shield, /SOLVE .* first=7 /);
  assert.match(shield, /SHIELD_RESULT=.*rule keep_one ok/);
  assert.match(run(CLEAR2, '--clear-all=l,w'), /CLEAR_ALL=Light:8\/8,Water:8\/8 ok/);
  const shot = run(BAR2, '--first-combos=6+');
  assert.match(shot, /SOLVE .* first=6 /);
  for (const out of [shield, shot]) { assert.match(out, /DRY_RUN=1/); assert.ok(!/ABORT=|NOT_FOUND/.test(out), out); }
});

test('an impossible demand is still refused at once, without a wider search', () => {
  for (const [rows, ...options] of [[SHIELDS, '--shield-rule=clear_none', '--first-combos=7+'], [SHIELDS, '--shield-rule=keep_one', '--first-combos=10+'], [BAR2, '--first-combos=9+']]) {
    const out = run(rows, ...options);
    assert.match(out, /NOT_FOUND by count: the planner shows that no board arrangement can meet the demand/);
    assert.ok(!/ESCALATE|LADDER_WORK/.test(out), out);
  }
});

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log('ok   ' + name); }
    catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e && e.stack || e)); }
  }
  console.log(failed ? `FAILED ${failed} of ${tests.length}` : `PASS ${tests.length}`);
  process.exit(failed ? 1 : 0);
})();
