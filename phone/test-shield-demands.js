'use strict';
// Work order 179 (issue #183): three demands of an enemy's shield in the ordinary search: --type-runes (≥N 粒 X 符石盾), --equal-groups (連擊相等盾) and --most-combos (≤N 連擊盾).
// Each search that can answer is asked two times for the same board: without the demand its plan breaks it (else the case would prove nothing), with it the plan meets it. The judge is a count of its own
// (`played`: strings, other words than BoardSimulator), and for the runes that fall in a play of its own. Then: the worker threads, what cannot go together, what counting proves, and the lines of autospin.js.
// The same count in Python stands before the touch (shield_counts.py, test_wo179_shields.py).
const assert = require('assert');
const { spawnSync } = require('child_process');
const path = require('path');
// Each worker that parallel.js starts from here on, with the data that it got, and what it answered (at the same place of the two lists, whoever is ready first). The class is changed before parallel.js takes it.
const threads = require('worker_threads'), started = [], answered = [];
threads.Worker = class extends threads.Worker { constructor(file, options) { super(file, options); const n = started.push(options.workerData) - 1; this.on('message', m => { answered[n] = m; }); } };
const { Board, BoardSimulator, DoraSolver, HaveSearch, ExactRunesSearch, TargetPlanner, solveMaxFirstCombos, ENHANCED_BASE, demandsOk, needsLater, fallLimit, openLines, overSign, playFalls, planWorth, FALL_SEED } = require('../algorithm.js');
const parallel = require('./parallel.js');
const shield = require('./shield-demands.js');

const LETTERS = 'wfgldh', [WATER, FIRE, WOOD, LIGHT, DARK, HEART] = [0, 1, 2, 3, 4, 5];
const ARENA = 'ghddgf/hdgdwg/ghglhh/wwhlhl/lhdggh', OWNER = 'dldgfh/gldgfl/dhhlhf/wlwgdf/dwwgld';   // a board of an arena battle (2026-12-09) and one of the owner's battles (2026-12-25)
const ENHANCED = 'gfwglw/flfhfw/dlwfdl/hfgwhw/hwhhfd';   // an arena board of 2026-12-15
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => [...r].map(c => (c === '.' ? -1 : LETTERS.indexOf(c))))); return b; };
const rowsOf = b => b.grid.map(row => row.map(v => LETTERS[v] ?? '.').join('')).join('/');
const tests = [];
const test = (name, fn) => tests.push({ name, fn });
/** FN() with the demands DEMANDS (and other settings of the process MORE), as autospin.js sets them for one solve. */
async function asking(demands, fn, more = {}) {
  Object.assign(BoardSimulator, { demands, ...more });
  try { return await fn(); } finally { Object.assign(BoardSimulator, { demands: null, twoMatchWhen: 'all', keepTypes: [], mostPrice: 20 }); parallel.setThreads(null); }
}

// The rule in other words, on strings: a rune clears when the line through it has three of its letter (two for a letter of TWOS), runes of one letter that touch are one group, then the runes above fall.
// FALL(): the letter of a new rune, or no new runes. For each batch: its groups as [letter, number of runes].
function played(rows, { twos = '', fall = null } = {}) {
  const g = rows.split('/').map(r => [...r]), out = [];
  for (;;) {
    const at = (x, y) => (g[y] || [])[x] || '.', run = (x, y, dx, dy) => { let n = 0; while (at(x + dx * (n + 1), y + dy * (n + 1)) === at(x, y)) n++; return n; }, left = new Set();
    for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) if (at(x, y) !== '.' && 1 + Math.max(run(x, y, 1, 0) + run(x, y, -1, 0), run(x, y, 0, 1) + run(x, y, 0, -1)) >= (twos.includes(at(x, y)) ? 2 : 3)) left.add(`${x},${y}`);
    if (left.size === 0) return out;
    const gone = [...left], batch = [];
    while (left.size) {
      const todo = [[...left][0]], letter = at(+todo[0][0], +todo[0][2]);
      left.delete(todo[0]);
      for (let i = 0; i < todo.length; i++) { const x = +todo[i][0], y = +todo[i][2]; for (const [u, v] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) if (left.has(`${u},${v}`) && at(u, v) === letter) { left.delete(`${u},${v}`); todo.push(`${u},${v}`); } }
      batch.push([letter, todo.length]);
    }
    out.push(batch);
    for (const c of gone) g[+c[2]][+c[0]] = '.';
    for (let x = 0; x < 6; x++) { const stay = g.map(r => r[x]).filter(c => c !== '.'); for (let y = 0; y < 5; y++) g[y][x] = y >= 5 - stay.length ? stay[y - (5 - stay.length)] : fall ? fall() : '.'; }
  }
}
function moved(rows, cells) {   // the board after the swaps of a route: made here, not taken from the search
  const g = rows.split('/').map(r => [...r]);
  for (let i = 1; i < cells.length; i++) { const a = cells[i - 1], b = cells[i]; assert.strictEqual(Math.abs(a.x - b.x) + Math.abs(a.y - b.y), 1); [g[a.y][a.x], g[b.y][b.x]] = [g[b.y][b.x], g[a.y][a.x]]; }
  return g.map(r => r.join('')).join('/');
}
const runes = (batches, letter) => batches.map(b => b.filter(([c]) => c === letter).reduce((n, [, k]) => n + k, 0));   // of each batch
const groups = (batch, letters) => [...letters].map(c => batch.filter(([l]) => l === c).length);
/** Does the plan (its route, played here) meet the DEMANDS? And its numbers are those of this count. */
function meets(rows, plan, demands, options = {}) {
  const after = moved(rows, plan.path), batches = played(after, options), first = batches[0] ?? [];
  assert.strictEqual(after, rowsOf(plan.board), 'the route leaves the board of the plan');
  assert.deepStrictEqual([plan.firstCombos, plan.comboCount], [first.length, batches.reduce((n, b) => n + b.length, 0)], 'the combos of the plan');
  const { runes: typed, equal, most } = demands, each = equal ? groups(first, equal.map(t => LETTERS[t])) : null;
  const n = typed ? runes(batches, LETTERS[typed.type]) : null;
  return (!typed || (typed.first ? n[0] ?? 0 : n.reduce((a, b) => a + b, 0)) >= typed.least) && (!equal || (each[0] > 0 && each.every(k => k === each[0])))
    && (!most || (batches.length > 0 && (most.first ? first.length : plan.comboCount) <= most.combos));
}

const sim = rows => BoardSimulator.resolve(board(rows), {});
test('demandsOk: N runes of one type, in all groups and all batches, or in the first batch', () => {
  // 2026-12-14, arena b3 m1: seven Hearts in two groups (4 and 3) killed the enemy with the shield of six
  const two = sim('....../h...../h...../h...../hhhh..');
  assert.deepStrictEqual(runes(played('hhhh../....../hhh.../wfgldw/wfgldw'), 'h'), [7]);
  assert.strictEqual(demandsOk(sim('hhhh../....../hhh.../wfgldw/wfgldw'), { runes: { type: HEART, least: 7 } }), true);
  assert.strictEqual(demandsOk(sim('hhhh../....../hhh.../wfgldw/wfgldw'), { runes: { type: HEART, least: 8 } }), false);
  assert.deepStrictEqual([two.firstCombos, demandsOk(two, { runes: { type: HEART, least: 7 } })], [1, true]);
  // three Woods clear, then three Hearts lie side by side: the second batch counts, but not for the first one
  const later = sim('....../h...../g...../g...../ghhwfl');
  assert.deepStrictEqual([demandsOk(later, { runes: { type: HEART, least: 3 } }), demandsOk(later, { runes: { type: HEART, least: 3, first: true } }), needsLater(later, { runes: { type: HEART, least: 3 } })], [true, false, true]);
  assert.strictEqual(needsLater(two, { runes: { type: HEART, least: 7 } }), false);
  assert.strictEqual(demandsOk(later, null), true);
});
test('demandsOk: the same number of groups of each type in the first batch, one at least', () => {
  const ok = (rows, types) => demandsOk(sim(rows), { equal: types });
  assert.strictEqual(ok('wwwfff/....../....../....../......', [WATER, FIRE]), true);
  assert.strictEqual(ok('wwwfff/....../www.../....../......', [WATER, FIRE]), false);   // two and one
  assert.strictEqual(ok('wwwfff/....../wwwfff/....../......', [WATER, FIRE]), true);
  assert.strictEqual(ok('wwwfff/....../ggg.../....../......', [WATER, FIRE]), true);    // another type says nothing
  assert.strictEqual(ok('ggg.../....../....../....../......', [WATER, FIRE]), false);   // none of both is no equal number
  assert.strictEqual(ok('wwwfff/....../hhh.../....../......', [WATER, FIRE, HEART]), true);
  assert.strictEqual(ok('....../w...../g...../g...../gwwfff', [WATER, FIRE]), false);   // Water clears after the Woods: that is another batch
});
test('demandsOk: at most N combos in the whole move, and a move that clears nothing is no plan', () => {
  const two = '....../h...../g...../g...../ghhwfl';   // two combos, one after the other
  assert.deepStrictEqual([1, 2, 3].map(n => demandsOk(sim(two), { most: { combos: n } })), [false, true, true]);
  assert.strictEqual(demandsOk(sim(two), { most: { combos: 1, first: true } }), true);
  assert.strictEqual(demandsOk(sim('wfgldh/....../....../....../......'), { most: { combos: 3 } }), false);
  assert.deepStrictEqual([fallLimit(null), fallLimit({ equal: [0, 1] }), fallLimit({ most: { combos: 4 } }), fallLimit({ most: { combos: 4, first: true } })], [0, 0, 4, 0]);
});

test('playFalls: in how many falls the number of combos holds, against a play of its own', () => {
  let seed = 4711;
  const own = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return LETTERS[Math.floor(seed / 65536) % 6]; };
  for (const [rows, most, options] of [['fldgfl/gldhgw/gwwwld/ldwfgl/hfgldh', 1, {}], ['wfgldw/fgldww/gldwfg/ldwfgl/hhhfgl', 1, {}], ['wwwfff/gldhgl/dhgldh/gldhgl/dhgldh', 2, {}], ['wwffgg/hhlldd/ghldgh/ldghld/ghldgh', 14, { twos: 'wfgldh' }]]) {
    const falls = 3000, got = playFalls(board(rows), [], { falls, most, twoMatch: options.twos ? [0, 1, 2, 3, 4, 5] : null });
    let holds = 0;
    for (let n = 0; n < falls; n++) if (played(rows, { ...options, fall: own }).reduce((a, b) => a + b.length, 0) <= most) holds++;
    assert.ok(Math.abs(got.holds - holds) < 0.04 * falls, `${rows}: ${got.holds} and ${holds} of ${falls}`);
    assert.ok(got.holds > 0.03 * falls && got.holds < 0.97 * falls, 'the case can tell something');
  }
  assert.strictEqual(playFalls(board('wwwfgl/dhgldh/gldhgl/dhgldh/gldhgl'), [], { falls: 200, most: 30 }).holds, 200);
  assert.strictEqual(playFalls(board('wwwfff/dhgldh/gldhgl/dhgldh/gldhgl'), [], { falls: 200, most: 1 }).holds, 0);   // two combos are on the board
  // a kept type beside it: the two counts of one play
  const both = playFalls(board('wwwfgl/ffgldh/gldhgl/dhgldh/gldhgl'), [FIRE], { falls: 400, most: 1 }), alone = playFalls(board('wwwfgl/ffgldh/gldhgl/dhgldh/gldhgl'), [FIRE], { falls: 400 });
  assert.deepStrictEqual([both.stay, both.lost, both.own], [alone.stay, alone.lost, alone.own]);
  assert.ok(both.holds < 400);
});
test('overSign: the cheap sign of that risk stands in the order of the played falls', () => {
  const lines = openLines(board(ARENA), {}), after = rows => sim(rows).boardAfter;
  assert.strictEqual(overSign(board('wfgldh/fgldhw/gldhwf/ldhwfg/dhwfgl'), lines, 0), 0);   // no empty cell: nothing falls in
  // the boards that short searches for exactly N combos leave: the sign against 1000 played falls, for one combo more and for two
  const plans = [ARENA, OWNER].flatMap(rows => [1, 2, 3, 4, 5, 6].map(n => new DoraSolver(board(rows), { beamWidth: 40, maxPath: 18, minTotalCombos: n, exactTotalCombos: true, demands: null }).solve()));
  for (const spare of [0, 1]) {
    const signs = plans.map(p => overSign(sim(rowsOf(p.board)).boardAfter, lines, spare)), real = plans.map(p => 1 - playFalls(p.board, [], { falls: 1000, most: p.comboCount + spare }).holds / 1000);
    const mean = v => v.reduce((a, b) => a + b, 0) / v.length, dot = (u, v) => u.reduce((n, a, i) => n + (a - mean(u)) * (v[i] - mean(v)), 0), fit = dot(signs, real) / Math.sqrt(dot(signs, signs) * dot(real, real));
    assert.ok(fit > 0.8 && Math.abs(mean(signs) - mean(real)) < 0.1, `${fit}: ${signs.map(s => s.toFixed(2))} and ${real.map(s => s.toFixed(2))}`);
  }
  const boards = plans.map(p => rowsOf(p.board)), signs = boards.map(r => overSign(after(r), lines, 0));
  for (const r of boards) { const s = [0, 1, 2, 3].map(spare => overSign(after(r), lines, spare)); assert.ok(s[0] > s[1] && s[1] > s[2] && s[2] > s[3] && s[3] > 0, `${s}`); }
  // 2消 after the first batch: a pair beside an empty cell is a combo with one new rune, so the risk is larger; a type that never clears brings none
  const twos = openLines(board(ARENA), { twoMatch: [0, 1, 2, 3, 4, 5] }), dead = openLines(board(ARENA), { noSolvableTypes: [0, 1, 2, 3, 4, 5] });
  assert.ok(overSign(after(boards[0]), twos, 0) > signs[0] + 0.1);
  assert.strictEqual(overSign(after(boards[0]), dead, 0), 0);
});
test('planWorth: a sure number of combos, and runes that need a later batch', () => {
  assert.strictEqual(planWorth(4, 0, 0, 0, 0.5), 4 - 0.5 * BoardSimulator.mostPrice);
  assert.ok(planWorth(3, 0, 0, 0, 0, false) > planWorth(10, 0, 0, 0, 0, true), 'a plan with the runes in the first batch comes first');
});

const CASES = [
  ['eight Woods or more', { runes: { type: WOOD, least: 8 } }], ['two types with as many groups', { equal: [LIGHT, HEART] }], ['four types with as many groups', { equal: [WATER, WOOD, LIGHT, DARK] }],
  ['one combo', { most: { combos: 1 } }], ['two combos at most', { most: { combos: 2 } }], ['all three', { runes: { type: HEART, least: 6 }, equal: [WOOD, HEART], most: { combos: 4 } }],
];
test('DoraSolver: each demand alone and all three together', async () => {
  for (const [name, demands] of CASES) {
    const options = { beamWidth: 250, maxPath: 28 }, free = new DoraSolver(board(ARENA), options).solve(), plan = await asking(demands, () => new DoraSolver(board(ARENA), options).solve());
    assert.strictEqual(meets(ARENA, free, demands), false, `${name}: the plan without the demand breaks it`);
    assert.strictEqual(meets(ARENA, plan, demands), true, `${name}: the plan with it`);
  }
});
test('DoraSolver: with no demand nothing of the plan changes', () => {
  for (const rows of [ARENA, OWNER]) for (const rankCombosFirst of [false, true]) {
    const one = new DoraSolver(board(rows), { beamWidth: 100, maxPath: 20, rankCombosFirst }).solve(), two = new DoraSolver(board(rows), { beamWidth: 100, maxPath: 20, rankCombosFirst, demands: null }).solve();
    assert.deepStrictEqual([one.path, one.score, one.worth], [two.path, two.score, undefined]);
  }
});
test('at most N combos: the plan is the one of a small risk, and the price of the risk decides', async () => {
  const risk = async price => { const p = await asking({ most: { combos: 3 } }, () => new DoraSolver(board(OWNER), { beamWidth: 300, maxPath: 24 }).solve(), { mostPrice: price }); return [p.comboCount, playFalls(p.board, [], { falls: 2000, most: 3, seed: 9 }).holds / 2000]; };
  const [free, cheap, dear] = [await risk(0), await risk(5), await risk(60)];
  assert.strictEqual(free[0], 3);
  assert.ok(free[1] < dear[1] - 0.1 && cheap[1] <= dear[1] + 0.02 && dear[1] > 0.95, `${free} ${cheap} ${dear}`);
});
test('many runes of one type: a plan that has them in the first batch comes before one with more combos', async () => {
  const demands = { runes: { type: HEART, least: 6 } }, solve = rankCombosFirst => asking(demands, () => new DoraSolver(board(ARENA), { beamWidth: 250, maxPath: 28, rankCombosFirst }).solve());
  for (const plan of [await solve(false), await solve(true)]) assert.ok(runes(played(moved(ARENA, plan.path)), 'h')[0] >= 6, plan.path.length);
  const first = await asking({ runes: { type: HEART, least: 6, first: true } }, () => new DoraSolver(board(ARENA), { beamWidth: 250, maxPath: 28 }).solve());
  assert.ok(meets(ARENA, first, { runes: { type: HEART, least: 6, first: true } }));
});
test('the worker threads have the demands, and their merged plan meets them', async () => {
  for (const [name, demands] of [['six Hearts or more', { runes: { type: HEART, least: 6 } }], ...CASES.slice(1)]) {   // (eight Woods need a wider beam than a shard has here)
    started.length = 0;
    const plan = await asking(demands, () => parallel.solveDoraParallel(board(ARENA), { beamWidth: 240, maxPath: 26 }, 3), { mostPrice: 13 });
    assert.ok(started.length > 0 && started.every(d => d.demands === demands && d.mostPrice === 13), name);
    assert.strictEqual(meets(ARENA, plan, demands), true, name);
  }
});
test('issue #205, L5: the merge of the worker threads takes the plan that is worth the most, not the one with the most points', async () => {
  let other = 0;
  for (const [rows, combos] of [[ARENA, 3], [OWNER, 3], [ARENA, 4], [OWNER, 4]]) {
    started.length = answered.length = 0;
    const plan = await asking({ most: { combos } }, () => parallel.solveDoraParallel(board(rows), { beamWidth: 240, maxPath: 26 }, 3)), found = answered.filter(s => s.comboCount > 0 && s.comboCount <= combos);
    assert.ok(found.length > 1 && found.every(s => s.worth <= plan.worth), `${rows} ${combos}: ${found.map(s => s.worth)}, taken ${plan.worth}`);
    other += found.sort((a, b) => b.score - a.score || b.comboCount - a.comboCount || a.moves.length - b.moves.length)[0].worth < plan.worth;   // (the plan that the merge takes without the worth)
  }
  assert.ok(other > 0, 'the points name the same plan in each case: this proves nothing');
});
test('HaveSearch: equal groups of five types, and an enhanced rune of each type', async () => {
  const FIVE = 'wfgldh/hldgfw/wfghld/fglhwd/dwlgfh', equal = [WATER, FIRE, WOOD, LIGHT, DARK];
  const plan = await asking({ equal }, () => new HaveSearch(board(FIVE), { firstWaveHaveTypes: equal, maxPath: 40 }).solve());
  assert.ok(plan && meets(FIVE, plan, { equal }));
  // one enhanced rune of each of three types, far from the others: a search that only looks for a line of the type ends without it
  const bright = board(FIVE), marks = [[0, 0], [1, 0], [5, 3]];   // Water, Fire, Dark
  for (const [x, y] of marks) bright.set(x, y, ENHANCED_BASE + bright.get(x, y));
  const lit = new HaveSearch(bright, { firstWaveHaveEnhancedTypes: [WATER, FIRE, DARK], maxPath: 40 }).solve();
  assert.ok(lit, 'a plan');
  let at = marks.map(([x, y]) => `${x},${y}`);
  for (let i = 1; i < lit.path.length; i++) { const a = `${lit.path[i - 1].x},${lit.path[i - 1].y}`, b = `${lit.path[i].x},${lit.path[i].y}`; at = at.map(c => (c === a ? b : c === b ? a : c)); }
  const after = moved(FIVE, lit.path), cells = BoardSimulator.findComboGroups(board(after)).flatMap(g => g.cells.map(c => c.join(',')));
  assert.ok(at.every(c => cells.includes(c)), `${at} in ${cells.join(' ')}`);
  // the search follows the way to a line WITH an enhanced rune: on these two recorded boards a narrow beam ends without a path when each line of the type is as good
  for (const [rows, some] of [['wdhfhw/fhhldl/whlhdl/wfwlhg/ggdglw', [[0, 1], [0, 4], [1, 0], [1, 4], [2, 4], [4, 4], [5, 0], [5, 4]]], ['fghldf/dwlghd/gdflgw/fgwglf/wdwldh', [[1, 3], [1, 4], [2, 2], [3, 0], [3, 1], [4, 3], [5, 0], [5, 2]]]]) {
    const b = board(rows);
    for (const [x, y] of some) b.set(x, y, ENHANCED_BASE + b.get(x, y));
    assert.ok(new HaveSearch(b, { firstWaveHaveEnhancedTypes: equal, haveBeamWidth: 300, maxPath: 40 }).solve(), rows);
  }
});
test('ExactRunesSearch, TargetPlanner and the search for the most first-batch combos obey the demands too', async () => {
  const equal = { equal: [WOOD, HEART] };
  const exact = await asking(equal, () => new ExactRunesSearch(board(ARENA), { minFirstRunes: 13, exactFirstRunes: true, exactBeamWidth: 150, maxPath: 30, maxStates: 300000 }).solve());
  assert.ok(exact && meets(ARENA, exact, equal) && exact.firstRunes === 13);
  const laid = await asking(equal, () => new TargetPlanner(board(ARENA), { minFirstCombos: 0, firstWaveHaveTypes: [WOOD, HEART], maxPath: 40 }).solve());
  assert.ok(laid.solution && meets(ARENA, laid.solution, equal), laid.reason);
  const many = await asking(equal, () => solveMaxFirstCombos(board(ARENA), { beamWidth: 200, maxPath: 30 }));
  assert.ok(meets(ARENA, many.solution, equal));
  const all = { runes: { type: HEART, least: 9 } }, clear = await asking(all, () => new TargetPlanner(board(ARENA), { minFirstCombos: 0, clearTypes: [HEART], maxPath: 60 }).solve());
  assert.ok(clear.solution && meets(ARENA, clear.solution, all), clear.reason);
});

test('shield-demands.js: the words of the options', () => {
  assert.strictEqual(shield.parse(['--dry', '--keep=w']), null);
  assert.deepStrictEqual(shield.parse(['--type-runes=h,6', '--equal-groups=w,h', '--most-combos=4']), { runes: { type: HEART, least: 6, first: false }, equal: [WATER, HEART], most: { combos: 4, first: false } });
  assert.deepStrictEqual(shield.parse(['--type-runes', 'w,12,first', '--most-combos=20,first']), { runes: { type: WATER, least: 12, first: true }, most: { combos: 20, first: true } });
  for (const bad of ['--type-runes=x,6', '--type-runes=w', '--type-runes=w,0', '--type-runes=w,31', '--equal-groups=w', '--equal-groups=w,w', '--equal-groups=', '--most-combos=0', '--most-combos=4+', '--most-combos=31']) assert.throws(() => shield.parse([bad]), /--(type-runes|equal-groups|most-combos)/, bad);
  assert.throws(() => shield.parse(['--most-combos=4', '--most-combos=5']), /once/);
});
test('shield-demands.js: what cannot go together, and what counting proves', () => {
  const rules = { keep: [], no: [], dead: [], have: [], floors: [['--first-combos', 0], ['--total-combos', 0]], max: [], unsupported: [] }, count = t => [6, 2, 9, 3, 0, 4][t], need = () => 3;
  const says = (demands, more = {}, c = count, n = need) => shield.impossible(demands, { ...rules, ...more }, c, n);
  assert.strictEqual(says({ runes: { type: WATER, least: 6 }, equal: [WATER, HEART], most: { combos: 2 } }), null);
  assert.match(says({ runes: { type: WATER, least: 7 } }).abort, /^type-runes-count 7 Water runes must clear, and 6 can at most$/);
  assert.match(says({ runes: { type: FIRE, least: 1 } }).proof, /^at most 0 Fire runes/);   // two runes make no group
  assert.strictEqual(says({ runes: { type: FIRE, least: 2 } }, {}, count, () => 2), null);   // but with 2消
  assert.strictEqual(says({ runes: { type: WATER, least: 20 } }, {}, () => null), null);   // the conversion of a card: nobody counts
  assert.match(says({ equal: [WATER, FIRE, DARK] }).abort, /^equal-groups-too-few need 3 Fire, board has 2; need 3 Dark, board has 0$/);
  assert.match(says({ runes: { type: WATER, least: 3 } }, { keep: [WATER] }).abort, /^demand-conflict Water cannot be both --type-runes and --keep$/);
  assert.match(says({ equal: [WATER, HEART] }, { no: [HEART] }).abort, /^demand-conflict Heart cannot be both --equal-groups and --first-wave-no$/);
  assert.strictEqual(says({ runes: { type: WATER, least: 3 } }, { no: [WATER] }), null);   // a later batch can clear them
  assert.match(says({ runes: { type: WATER, least: 3, first: true } }, { no: [WATER] }).abort, /--first-wave-no$/);   // but not under the green grid
  assert.match(says({ most: { combos: 4 } }, { floors: [['--first-combos', 5]] }).abort, /^most-combos-count --first-combos asks for 5 combos, and at most 4 may come$/);
  assert.strictEqual(says({ most: { combos: 4 } }, { floors: [['--first-combos', 4], ['--total-combos', 3]] }), null);
  assert.match(says({ most: { combos: 4 } }, { max: ['--total-combos'] }).abort, /^most-combos-count --total-combos=max, and at most 4 may come$/);
  assert.match(says({ equal: [WATER, HEART], most: { combos: 2 } }, { have: [WOOD, WATER] }).abort, /^most-combos-count 3 types must clear in the first batch \(Wood,Water,Heart\), and at most 2/);
  assert.match(says({ most: { combos: 2 } }, { unsupported: ['--rearrange'] }).abort, /^demand-unsupported --most-combos cannot go with --rearrange$/);
});

function autospin(rows, ...options) {
  const file = path.join(__dirname, `.shield-${process.pid}.txt`);
  require('fs').writeFileSync(file, rows.split('/').map(r => [...r].join(' ')).join('\n') + '\n');
  try {
    const run = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--raw-board-log', ...options, '--search-ms=0', '--search-states=400000', '--threads=2'], { encoding: 'utf8', cwd: path.join(__dirname, '..') });
    return run.stdout + run.stderr;
  } finally { require('fs').unlinkSync(file); }
}
const path_ = text => /^\[TOS\] PATH=(.*)$/m.exec(text)[1].split(' ').map(c => { const [x, y] = c.split(',').map(Number); return { x, y }; });
test('autospin.js: the lines of a plan, with the combo policy and with a number of combos', () => {
  const all = autospin(ARENA, '--combo-policy=auto', '--max-moves=57', '--type-runes=h,6', '--equal-groups=g,h', '--most-combos=4'), batches = played(moved(ARENA, path_(all)));
  assert.match(all, /^\[TOS\] POLICY auto kind=most /m);
  assert.match(all, /^\[TOS\] DRY_RUN=1/m);
  const hearts = runes(batches, 'h'), [wood, heart] = groups(batches[0], 'gh'), n = batches.reduce((a, b) => a + b.length, 0);
  assert.ok(all.includes(`[TOS] TYPE_RUNES_RESULT=Heart ${hearts.reduce((a, b) => a + b, 0)} of 6 at least (first batch ${hearts[0]}) ok\n`), all);
  assert.ok(wood === heart && wood > 0 && all.includes(`[TOS] EQUAL_GROUPS_RESULT=Wood:${wood},Heart:${heart} ok\n`));
  assert.ok(n <= 4 && all.includes(`[TOS] MOST_COMBOS_RESULT=${n} of 4 at most ok\n`));
  assert.match(all, /^\[TOS\] MOST_COMBOS_RISK=4 holds in \d+% of 400 falls \(combos \d\)/m);
  assert.ok(!/MOST_CHOICE/.test(all));
  const five = autospin(ARENA, '--first-combos=5+', '--type-runes=h,6');
  assert.match(five, /^\[TOS\] TYPE_RUNES_RESULT=Heart \d+ of 6 at least \(first batch \d+\) ok$/m);
  assert.ok(Number(/ first=(\d+) /.exec(five)[1]) >= 5);
  // the green grid: the first batch alone, and no risk of new runes
  const grid = autospin(ARENA, '--first-combos=3+', '--most-combos=3,first', '--type-runes=h,6,first');
  assert.match(grid, /^\[TOS\] MOST_COMBOS_RESULT=3 of 3 at most ok$/m);
  assert.ok(!/MOST_COMBOS_RISK/.test(grid) && /^\[TOS\] DRY_RUN=1/m.test(grid));
});
test('issue #205, M2: a number of combos at least beside --most-combos: the ladder asks for exactly that number. And the chance on the bar comes from other falls than those that chose the plan, rounded down', () => {
  const seen = [];
  for (const [rows, most] of [[ARENA, 5], [OWNER, 6]]) {   // (the work of the fast speed: before, neither had a path)
    const text = autospin(rows, `--most-combos=${most}`, '--total-combos=5+', '--combo-policy=auto', '--max-moves=57', '--search-states=150000'), after = moved(rows, path_(text));
    assert.match(text, /^\[TOS\] DRY_RUN=1/m, `${rows} ${most}`);
    assert.strictEqual(played(after).reduce((n, batch) => n + batch.length, 0), 5, `${rows} ${most}`);
    const [chose, bar] = [FALL_SEED, FALL_SEED + 1].map(seed => playFalls(board(after), [], { falls: 400, most, seed }).holds);
    assert.strictEqual(Number(/^\[TOS\] MOST_COMBOS_RISK=\d holds in (\d+)% of 400 falls/m.exec(text)[1]), Math.floor(bar / 4), `${rows} ${most}`);
    seen.push([chose, bar]);
  }
  assert.ok(seen.some(([chose, bar]) => Math.floor(chose / 4) !== Math.floor(bar / 4)) && seen.some(([, bar]) => bar % 4 >= 2), `these plans prove nothing about the chance: ${JSON.stringify(seen)}`);
  // a plan of the first search stays: more than the lower number, when there is room
  const wide = autospin(OWNER, '--most-combos=10', '--total-combos=5+', '--max-moves=57', '--search-states=150000');
  assert.ok(!/LADDER first search/.test(wide) && played(moved(OWNER, path_(wide))).reduce((n, batch) => n + batch.length, 0) > 5, wide.slice(-900));
});
test('issue #205, M1: beside --most-combos the wish of --prefer counts in the combo policy too', () => {
  const text = autospin(ARENA, '--most-combos=5', '--prefer=h', '--combo-policy=auto', '--max-moves=57'), batches = played(moved(ARENA, path_(text)));
  assert.deepStrictEqual([runes(batches, 'h').reduce((a, b) => a + b, 0), batches.reduce((n, batch) => n + batch.length, 0) <= 5], [9, true]);   // (before: 3 of 9)
  assert.ok(Number(/^\[TOS\] MOST_COMBOS_RISK=5 holds in (\d+)%/m.exec(text)[1]) >= 95);
});
test('issue #205, L5: a hard demand gets nine tenths of the work in the first step of the combo policy', () => {
  assert.match(autospin(ENHANCED, '--type-runes=h,6', '--combo-policy=auto', '--max-moves=8'), /^\[TOS\] LADDER first search did not reach the floor \(type-runes\).* work budget 360000 states/m);
});
test('issue #205, L2: the wide beams run for one or two enhanced types too, and not beside three types, as before', () => {
  const lines = (types, cells) => (autospin(ENHANCED, `--first-wave-have-enhanced=${types}`, `--enhanced-cell=${cells}`, '--total-combos=9+', '--max-moves=6').match(/^\[TOS\] WIDE_RUNG beam=6000 /gm) ?? []).length;
  assert.deepStrictEqual([lines('l,d', '0,2+1,2+4,0'), lines('l', '1,2'), lines('w,l,d', '0,2+1,2+4,0+2,0')], [1, 1, 0]);
});
test('issue #42: five enhanced types on a board on which every rune is enhanced (五屬強化盾, 2026-12-28: the version of that day found no path)', () => {
  const rows = 'dhlwdh/gglhdf/lhhfwl/hdwhwg/wdfwll', every = [0, 1, 2, 3, 4].flatMap(y => [0, 1, 2, 3, 4, 5].map(x => `${x},${y}`)).join('+');
  const text = autospin(rows, '--first-wave-have-enhanced=w,f,g,l,d', `--enhanced-cell=${every}`, '--max-moves=120'), first = played(moved(rows, path_(text)))[0];
  assert.match(text, /^\[TOS\] FIRST_WAVE_HAVE_ENHANCED_RESULT=Water:\d,Fire:3,Wood:3,Light:\d,Dark:\d ok$/m);
  assert.ok(groups(first, 'wfgld').every(n => n > 0), JSON.stringify(first));
});
test('autospin.js: two enhanced types that the beams miss: the ladder asks HaveSearch too', () => {   // (the beams alone end without a path after 1,000,000 states)
  const text = autospin(ENHANCED, '--first-wave-have-enhanced=l,d', '--enhanced-cell=0,2+1,2+4,0', '--max-moves=120');
  assert.match(text, /^\[TOS\] FIRST_WAVE_HAVE_ENHANCED_RESULT=Light:1,Dark:1 ok$/m);
  assert.match(text, /^\[TOS\] SOLVE .* engine=HaveSearch\(/m);
});
test('autospin.js: a proof by counting comes before any search, and a rule that cannot go beside it has its words', () => {
  for (const [options, abort, proof] of [
    [['--type-runes=f,6'], 'type-runes-count 6 Fire runes must clear, and 1 can at most', true], [['--equal-groups=f,h'], 'equal-groups-too-few need 3 Fire, board has 1', true],
    [['--first-combos=5+', '--most-combos=4'], 'most-combos-count --first-combos asks for 5 combos, and at most 4 may come', true], [['--total-combos=max', '--most-combos=4'], 'most-combos-count --total-combos=max, and at most 4 may come', true],
    [['--first-combos=max', '--most-combos=4'], 'most-combos-count --first-combos=max, and at most 4 may come', true], [['--keep=h', '--type-runes=h,6'], 'demand-conflict Heart cannot be both --type-runes and --keep', false],
    [['--first-wave-have=w,l', '--equal-groups=g,h', '--most-combos=3'], 'most-combos-count 4 types must clear in the first batch (Water,Light,Wood,Heart), and at most 3 combo(s) may come', true],
    [['--dissolve-later=5,0', '--most-combos=3'], 'demand-unsupported --most-combos cannot go with --dissolve-later', false],
  ]) {
    const text = autospin(ARENA, ...options);
    assert.ok(text.includes(`[TOS] ABORT=${abort} (no touch sent)`), `${options}: ${text.slice(-600)}`);
    assert.strictEqual(/^\[TOS\] NOT_FOUND by count: /m.test(text), proof, `${options}`);
    assert.ok(!/^\[TOS\] (?:SOLVE|PATH)/m.test(text), `${options}: no search`);
  }
  assert.match(autospin(ARENA, '--equal-groups=h'), /ERROR=--equal-groups: two types or more/);
  // with turned runes one type can grow, so one Fire is no proof any more
  assert.ok(!/NOT_FOUND by count/.test(autospin(ARENA, '--convert=start:5', '--type-runes=f,6')));
});

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    const began = Date.now();
    try { await fn(); console.log(`ok   ${name} (${Date.now() - began} ms)`); } catch (e) { failed++; console.log(`FAIL ${name}\n     ${e.stack}`); }
  }
  console.log(`${tests.length - failed}/${tests.length} passed`);
  process.exitCode = failed ? 1 : 0;
})();
