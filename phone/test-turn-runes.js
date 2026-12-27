'use strict';
// Work order 173 (issue #167, 轉化): --convert=start:N: the first N touched runes turn into the type of the START rune. The judge of this file plays the route on strings (`dragged`, `played`): no code of
// algorithm.js. First the recorded moves of order 131, then each search that can answer, the cells that no turning touch enters, the runes that must stay or clear, what counting proves, the worker threads, and
// the lines of autospin.js. The same count in Python stands before the touch (plan_replay.turned, test_wo173_turned.py).
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const A = require('../algorithm.js');
const { Board, BoardSimulator, DoraSolver, HaveSearch, ExactRunesSearch, solveMaxFirstCombos, applyDragSwap, CELL_FLAGS, START_TYPE, baseType } = A;
const parallel = require('./parallel.js');
const C = require('./convert-start.js');
const T = require('./turn-runes.js');

const LETTERS = 'wfgldh', NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const ONE = 'hddfwd/wllwhg/gdwlhg/hldwdd/hghggl', TWO = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl';   // two boards of the owner's battles (2026-12-25 and 26)
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => [...r].map(c => LETTERS.indexOf(c)))); return b; };
const rowsOf = b => b.grid.map(row => row.map(v => LETTERS[v] ?? '#').join('')).join('/');
const flagsAt = (cells, flag) => Array.from({ length: 5 }, (_, y) => Array.from({ length: 6 }, (_, x) => (cells.some(c => c === `${x},${y}`) ? flag : 0)));
const cellsOf = (rows, letter) => rows.split('/').flatMap((r, y) => [...r].map((c, x) => (c === letter ? { x, y } : null))).filter(Boolean);
const tests = [], test = (name, fn) => tests.push({ name, fn });

/** The rule in other words, on strings: the rune in the finger changes places with each rune that it meets, and the first N of these runes become what the start rune is. */
function dragged(rows, route, n) {
  const g = rows.split('/').map(r => [...r]), kind = g[route[0].y][route[0].x];
  route.slice(1).forEach((to, i) => {
    const from = route[i];
    assert.strictEqual(Math.abs(to.x - from.x) + Math.abs(to.y - from.y), 1, 'a jump');
    g[from.y][from.x] = i < n ? kind : g[to.y][to.x];
    g[to.y][to.x] = kind;
  });
  return g.map(r => r.join('')).join('/');
}
/** The batches of a board: [{groups, letters}] (as in test-keep-170.js, in other words than BoardSimulator). TWOS(batch): the letters that clear in twos in it. */
function played(rows, twos = () => '') {
  const g = rows.split('/').map(r => [...r]), out = [];
  for (let batch = 1; ; batch++) {
    const at = (x, y) => (g[y] || [])[x] || '.', two = twos(batch), gone = [];
    const run = (x, y, dx, dy) => { let n = 0; while (at(x + dx * (n + 1), y + dy * (n + 1)) === at(x, y)) n++; return n; };
    for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) if (!'.#'.includes(at(x, y)) && Math.max(run(x, y, 1, 0) + run(x, y, -1, 0), run(x, y, 0, 1) + run(x, y, 0, -1)) + 1 >= (two.includes(at(x, y)) ? 2 : 3)) gone.push(`${x},${y}`);
    if (!gone.length) return out;
    const left = new Set(gone), letters = gone.map(c => g[+c[2]][+c[0]]).sort().join('');
    let groups = 0;
    while (left.size) {
      groups++;
      const todo = [[...left][0]];
      left.delete(todo[0]);
      while (todo.length) { const c = todo.pop(), x = +c[0], y = +c[2]; for (const [u, v] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) if (left.has(`${u},${v}`) && at(u, v) === at(x, y)) { left.delete(`${u},${v}`); todo.push(`${u},${v}`); } }
    }
    out.push({ groups, letters });
    for (const c of gone) g[+c[2]][+c[0]] = '.';
    for (let x = 0; x < 6; x++) { const stay = g.map(r => r[x]).filter(c => c !== '.'); for (let y = 0; y < 5; y++) g[y][x] = stay[y - (5 - stay.length)] || '.'; }
  }
}
/** The batches of a plan with N turned runes, played from the board and the route, and held against what the plan says. */
function judged(rows, plan, n, twos) {
  assert(plan !== null && plan.moves.length > 0, 'a plan');
  const after = dragged(rows, plan.path, n), batches = played(after, twos);
  assert.strictEqual(after, rowsOf(plan.board), 'the route leaves the board of the plan');
  assert.deepStrictEqual([plan.firstCombos, plan.comboCount], [batches.length ? batches[0].groups : 0, batches.reduce((k, b) => k + b.groups, 0)], 'the combos of the plan');
  return { after, batches };
}
const count = (text, letter) => [...text].filter(c => c === letter).length;

// ---- the rule ----
test('the recorded moves: the searches turn the runes as the settled boards of order 131 show it (10 moves), and with 9 or 11 the finger leaves another board', () => {
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'convert-start', 'recorded.json'), 'utf8'));
  let settled = 0;
  for (const move of data.moves) {
    const before = C.parseTokens(move.before), route = C.parsePath(move.path), rows = Array.from({ length: 5 }, (_, y) => before.slice(6 * y, 6 * y + 6).map(c => LETTERS[c.t]).join('')).join('/');
    const drag = n => { const b = board(rows); for (let i = 1; i < route.length; i++) applyDragSwap(b, route[i - 1].x, route[i - 1].y, route[i].x, route[i].y, i, START_TYPE, n); return rowsOf(b); };
    const model = C.dragRecorded(before, route, C.MODELS.rule).cells;
    assert.strictEqual(drag(10), Array.from({ length: 5 }, (_, y) => model.slice(6 * y, 6 * y + 6).map(c => LETTERS[c.t]).join('')).join('/'), move.name);
    assert.strictEqual(drag(10), dragged(rows, route, 10), move.name);
    if (move.after && move.expect === 'reproduced') { assert.strictEqual(C.replayRecorded(move).reproduced, true, move.name); settled++; }   // the settled board of the next capture, 30 of 30 cells
    if (move.name === 'preset-run/s2/c1' || move.name === 'preset-run/s2/c3') assert(new Set([drag(9), drag(10), drag(11)]).size === 3, move.name);
  }
  assert.strictEqual(settled, 6);   // four over USB and two over Wi-Fi
});

test('each number from 1 to more than the route has, and each of the six types as the start rune: the plan is what the rule gives, and the start rune names the type', () => {
  for (const [rows, numbers] of [[ONE, [1, 2, 3, 5, 10, 99]], [TWO, [4, 7]]]) for (const n of numbers) for (let t = 0; t < 6; t++) {
    const starts = cellsOf(rows, LETTERS[t]);
    if (!starts.length) continue;
    const plan = new DoraSolver(board(rows), { beamWidth: 24, maxPath: 14, convertType: START_TYPE, convertCount: n, startCells: starts }).solve();
    const { after } = judged(rows, plan, n);
    assert.strictEqual(rows.split('/')[plan.startY][plan.startX], LETTERS[t]);
    assert(count(after, LETTERS[t]) >= count(rows, LETTERS[t]), 'only the type of the start rune can grow');
    for (const c of LETTERS) if (c !== LETTERS[t]) assert(count(after, c) <= count(rows, c));
  }
});

// ---- each search that can answer ----
const beam = { beamWidth: 60, maxPath: 24, convertType: START_TYPE };
test('the search for three and more colours, the one for a number of runes and "try most" turn the runes in the same way', () => {
  for (const n of [2, 5, 10]) {
    const have = new HaveSearch(board(TWO), { ...beam, convertCount: n, haveBeamWidth: 1500, firstWaveHaveTypes: [0, 3, 4] }).solve();
    const first = judged(TWO, have, n).batches[0].letters;
    assert(['w', 'l', 'd'].every(c => first.includes(c)), `must clear: ${first}`);
    const runes = new ExactRunesSearch(board(TWO), { ...beam, convertCount: n, exactBeamWidth: 60, minFirstRunes: 9, exactFirstRunes: true, maxStates: 60000 }).solve();
    assert.strictEqual(judged(TWO, runes, n).batches[0].letters.length, 9);
    const most = solveMaxFirstCombos(board(TWO), { ...beam, convertCount: n, turnRoom: 10 });
    assert.strictEqual(judged(TWO, most.solution, n).batches[0].groups, most.achieved);
  }
});

test('the floors and the rules of a wave hold with turned runes: at least N, exactly N, must clear, never 1st, 2消', () => {
  const plan = (options, n = 5) => new DoraSolver(board(ONE), { ...beam, beamWidth: 200, maxPath: 30, convertCount: n, ...options }).solve();
  assert(judged(ONE, plan({ minFirstCombos: 5 }), 5).batches[0].groups >= 5);
  assert.strictEqual(judged(ONE, plan({ minFirstCombos: 3, exactFirstCombos: true }), 5).batches[0].groups, 3);
  assert(judged(ONE, plan({ firstWaveHaveTypes: [5] }), 5).batches[0].letters.includes('h'));
  assert(!judged(ONE, plan({ firstWaveNoTypes: [4] }), 5).batches[0].letters.includes('d'));
  const twos = judged(ONE, plan({ twoMatch: [5, 2] }), 5, () => 'hg');
  assert(twos.batches.reduce((k, b) => k + b.groups, 0) >= 8);
});

// ---- the cells that no turning touch enters ----
test('no turning move enters a cell with NO_TURN and no route starts there; after the turning moves the cell is one as every other', () => {
  const still = ['1,1', '2,1', '3,1', '4,1', '1,3', '2,3', '3,3', '4,3', '2,2'];
  let entered = 0;
  for (const n of [1, 3, 5]) for (const Search of [DoraSolver, HaveSearch]) {
    const options = { ...beam, beamWidth: 120, haveBeamWidth: 600, maxPath: 30, convertCount: n, flags: flagsAt(still, CELL_FLAGS.NO_TURN), firstWaveHaveTypes: Search === HaveSearch ? [3, 4, 5] : [] };
    const plan = new Search(board(ONE), options).solve();
    judged(ONE, plan, n);
    const at = plan.path.map(p => still.includes(`${p.x},${p.y}`));
    assert(!at.slice(0, n + 1).includes(true), `N=${n}: ${plan.path.slice(0, n + 1).map(p => `${p.x},${p.y}`).join(' ')}`);
    entered += at.slice(n + 1).filter(Boolean).length;
  }
  assert(entered > 0, 'a cell with a mark is entered when nothing turns any more');
  // a route that must start on such a cell is none, for each search. (Without turned runes the flag says nothing: the same start gives a plan)
  const pinned = { ...beam, convertCount: 2, startCells: [{ x: 1, y: 1 }], flags: flagsAt(['1,1'], CELL_FLAGS.NO_TURN), firstWaveHaveTypes: [3, 4, 5], minFirstRunes: 9, exactBeamWidth: 60, maxStates: 60000, haveBeamWidth: 600 };
  assert.deepStrictEqual([new DoraSolver(board(ONE), pinned).solve().moves.length, new HaveSearch(board(ONE), pinned).solve(), new ExactRunesSearch(board(ONE), pinned).solve()], [0, null, null]);
  assert(new DoraSolver(board(ONE), { ...pinned, convertType: null, convertCount: 0 }).solve().moves.length > 0);
});

// ---- the runes that must stay, and those that must all clear ----
test('Never clear: no kept rune clears in any batch, none turns into another type, and one that comes into being does not clear either', () => {
  for (const kept of [[5], [4, 2]]) for (const n of [2, 5]) {
    const plan = new DoraSolver(board(ONE), { ...beam, beamWidth: 300, maxPath: 30, convertCount: n, keepTypes: kept }).solve();
    const { after, batches } = judged(ONE, plan, n);
    assert(batches.length > 0);
    for (const t of kept) {
      assert(!batches.some(b => b.letters.includes(LETTERS[t])), `${NAMES[t]} clears`);
      assert(count(after, LETTERS[t]) >= count(ONE, LETTERS[t]), `a ${NAMES[t]} turned into another type`);
    }
  }
  // the start rune is a kept one: the turned runes are of a type that must not clear
  const plan = new DoraSolver(board(ONE), { ...beam, beamWidth: 300, maxPath: 30, convertCount: 3, keepTypes: [5], startCells: cellsOf(ONE, 'h') }).solve();
  const { after, batches } = judged(ONE, plan, 3);
  assert(count(after, 'h') > count(ONE, 'h') && !batches.some(b => b.letters.includes('h')));
});

test('Clear a colour, every rune: none turns into another type, and when the start rune is of this type the turned runes must clear too', () => {
  let grew = 0;
  for (const [rows, letter] of [[ONE, 'h'], [TWO, 'g'], [TWO, 'd']]) for (const n of [2, 5]) for (const start of [null, letter]) {
    const plan = new DoraSolver(board(rows), { ...beam, beamWidth: 500, maxPath: 40, convertCount: n, clearTypes: [LETTERS.indexOf(letter)], startCells: start ? cellsOf(rows, start) : null }).solve();
    const { after, batches } = judged(rows, plan, n);
    if (count(batches[0].letters, letter) !== count(after, letter)) continue;   // a small beam finds not each one; what it says is judged below by its own gate
    assert(count(after, letter) >= count(rows, letter));
    if (count(after, letter) > count(rows, letter)) grew++;
  }
  assert(grew > 0);
  const solver = new DoraSolver(board('hhhwfg/wfglld/lgwfdf/dlfwgl/fdwgld'), { convertType: START_TYPE, convertCount: 1, clearTypes: [5] });
  const after = board('hhhwfg/wfglld/lgwfdf/dlfhgl/fdwgld'), sim = BoardSimulator.resolve(after, {});   // one more Heart than before, alone at 3,3
  assert.strictEqual(sim.firstClearedByType[5], 3);
  assert.strictEqual(solver.steerFor(after, sim).clearAllOk, false);   // three Hearts were there, and three clear: the fourth one is a rune that must clear too
  assert.strictEqual(new DoraSolver(board('hhhwfg/wfglld/lgwfdf/dlfwgl/fdwgld'), { clearTypes: [5] }).steerFor(after, sim).clearAllOk, true);   // (without turned runes the numbers of before count, as ever)
});

// ---- what counting proves ----
test('the most combos that the type counts allow: as a program says that tries each way to turn the runes', () => {
  const need = () => 3, every = (counts, left, from, seen) => {   // each way to take LEFT runes away from the other types
    seen(counts);
    if (left > 0) for (let t = from; t < 6; t++) if (counts[t] > 0) { counts[t]--; every(counts, left - 1, t, seen); counts[t]++; }
  };
  const flat = flagsAt([], 0);
  for (const rows of [ONE, TWO, 'wwwwww/wwwwww/wwwwww/wwwwww/wwwwwf', 'wfgldh/wfgldh/wfgldh/wfgldh/wfgldh']) for (const n of [1, 2, 3, 5]) {
    const counts = [...LETTERS].map(c => count(rows, c));
    let best = 0;
    for (let s = 0; s < 6; s++) if (counts[s] > 0) { const rest = counts.slice(); rest[s] = 0; every(rest, n, 0, c => { const turned = 30 - counts[s] - c.reduce((a, b) => a + b, 0); best = Math.max(best, c.reduce((a, k) => a + Math.floor(k / 3), 0) + Math.floor((counts[s] + turned) / 3)); }); }
    assert.strictEqual(T.counting(board(rows), flat, n, { baseType }).most(need), best, `${rows} N=${n}`);
  }
  const five = T.counting(board('wfgldh/wfgldh/wfgldh/wfgldh/wfgldh'), flat, 5, { baseType });
  assert.deepStrictEqual([five.most(need), five.most(t => (t === 5 ? Infinity : 3)), T.counting(board('wfgldh/wfgldh/wfgldh/wfgldh/wfgldh'), flat, 5, { baseType, stay: [0, 1, 2, 3, 4] }).most(need)], [8, 7, 7]);
});

test('a type with too few runes: one of them can grow, when the route can start on it and N is enough. Two of them, or a type without a plain rune, never', () => {
  const at = (rows, n, still = []) => T.counting(board(rows), flagsAt(still, CELL_FLAGS.NO_TURN), n, { baseType });
  const rows = 'hwfgld/fgldwf/gldwfg/ldwfgl/dwfhgl';   // two Hearts
  const short = [{ t: 5, n: 2, need: 3 }];
  assert.deepStrictEqual(at(rows, 1).stillShort(short), []);
  assert.deepStrictEqual(at(rows, 1, ['0,0', '3,4']).stillShort(short), short);   // both of them have a mark
  assert.deepStrictEqual(at(rows, 1).stillShort([{ t: 5, n: 1, need: 3 }]), [{ t: 5, n: 1, need: 3 }]);
  assert.deepStrictEqual(at(rows, 9).stillShort([...short, { t: 0, n: 2, need: 3 }]).length, 2);
});

test('the last look at a plan, by code that is not the search: another board, a rune with a mark, a kept rune that turns away, and a route with a jump are named', () => {
  const flat = flagsAt([], 0), n = 5, plan = new DoraSolver(board(ONE), { ...beam, convertCount: n, startCells: cellsOf(ONE, 'l') }).solve();
  const said = (sol = plan, number = n, flags = flat, stay = []) => T.replayed(board(ONE), sol, number, flags, stay, baseType).problem;
  assert.strictEqual(said(), null);
  assert.match(said(plan, n - 1), /^the replay of the route leaves another board than the search at \d,\d/);   // the search turned one more than it says
  const other = plan.board.clone();
  other.set(3, 3, (other.get(3, 3) + 1) % 6);
  assert.strictEqual(said({ ...plan, board: other }), 'the replay of the route leaves another board than the search at 3,3');
  const third = plan.path[2], sixth = plan.path[6];
  assert.strictEqual(said(plan, n, flagsAt([`${third.x},${third.y}`], CELL_FLAGS.NO_TURN)), `the turning moves enter ${third.x},${third.y}, and no recording shows what turns there`);
  if (!plan.path.slice(0, 6).some(c => c.x === sixth.x && c.y === sixth.y)) assert.strictEqual(said(plan, n, flagsAt([`${sixth.x},${sixth.y}`], CELL_FLAGS.NO_TURN)), null);   // the sixth move turns nothing
  // review 173, L3: the LAST move that turns a rune is one of them. (A cell that the route did not enter before, else an earlier move is named)
  const last = plan.path.findIndex((c, i) => i >= 3 && !plan.path.slice(0, i).some(p => p.x === c.x && p.y === c.y)), lastCell = `${plan.path[last].x},${plan.path[last].y}`;
  assert.strictEqual(said(plan, last, flagsAt([lastCell], CELL_FLAGS.NO_TURN)), `the turning moves enter ${lastCell}, and no recording shows what turns there`);
  assert.doesNotMatch(String(said(plan, last - 1, flagsAt([lastCell], CELL_FLAGS.NO_TURN))), /the turning moves enter/);
  const gone = [...LETTERS].findIndex((c, t) => t !== 3 && plan.path.slice(1, 6).some(p => ONE.split('/')[p.y][p.x] === c));
  assert.strictEqual(said(plan, n, flat, [gone]), `a turned rune takes ${NAMES[gone]} away that has to stay or to clear`);
  assert.strictEqual(said(plan, n, flat, [3]), null);
  assert.match(said({ ...plan, path: [plan.path[0], ...plan.path.slice(2)] }), /not one orthogonal step/);
});

// ---- review 173, L3 ----
test('a rune that turn.py read under a mark (--mark-cells) turns not, as each other rune that is not plain', () => {
  const cell = more => ({ type: 0, ...more }), rows = Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => cell()));
  Object.assign(rows[1][2], { marked: true });
  Object.assign(rows[2][3], { enhanced: true });
  Object.assign(rows[2][4], { enhanced: true, badge: true });   // the eye badge: the recorded routes turn such runes
  Object.assign(rows[3][0], { thorn: true });
  const flags = flagsAt(['5,4'], CELL_FLAGS.NO_CLEAR);
  assert.deepStrictEqual(T.unturnable(rows, flags, c => NAMES[c.type], [{ x: 0, y: 0 }]).map(c => `${c.x},${c.y} ${c.why}`), ['0,0 named', '2,1 mark', '3,2 enhanced', '0,3 mark', '5,4 mark']);
});

test('the search for three colours: how many runes have turned is a part of the state, so a route can use the turning moves up on runes of its own type', () => {
  // Four Hearts in a square, and a mark on each other rune. The finger must go round in the square until nothing turns any more: after four moves the same board and the same cell come again, with other moves left
  let found = 0;
  for (const rows of ['hhwwfl/hhlwfl/wdldfg/dfggdg/ggfdff', 'hhlldw/hhfldw/dgwgwf/gdgfdf/ffggff', 'hhddlg/hhwdlf/lgwgwf/gfgfgd/ffgdgg']) {
    const still = [...'wfgld'].flatMap(c => cellsOf(rows, c)).map(c => `${c.x},${c.y}`);
    const options = { ...beam, convertCount: 7, haveBeamWidth: 2000, maxPath: 24, flags: flagsAt(still, CELL_FLAGS.NO_TURN), firstWaveHaveTypes: [0, 3, 4] };
    const plan = new HaveSearch(board(rows), options).solve();
    if (plan === null) continue;
    found++;
    const first = judged(rows, plan, 7).batches[0].letters;
    assert(['w', 'l', 'd'].every(c => first.includes(c)), first);
    assert(plan.path.slice(0, 8).every(p => p.x < 2 && p.y < 2), 'the first seven moves stay in the square');
  }
  assert(found >= 2, `${found} of 3 boards have a path`);
});

// ---- the worker threads ----
test('the plan is the same with one thread and with three, and the workers count the turned runes from the first move of the route', async () => {
  const options = { beamWidth: 200, maxPath: 20, convertType: START_TYPE, convertCount: 6, minFirstCombos: 4, rankCombosFirst: true };
  const plans = [];
  for (const n of [1, 3]) { parallel.setThreads(n); plans.push(await parallel.solveDoraParallel(board(ONE), options, 6)); }
  parallel.setThreads(null);
  assert.deepStrictEqual(plans[0].path, plans[1].path);
  assert(judged(ONE, plans[0], 6).batches[0].groups >= 4);
  // every rune of a type must clear: the driver judges the plans of the workers by the runes that are of the type when the finger lifts (and one that turned into it is one of them)
  for (const [rows, letter] of [[TWO, 'g'], [TWO, 'd'], [ONE, 'h'], [ONE, 'g'], [ONE, 'l'], [TWO, 'h']]) for (const starts of [null, cellsOf(rows, letter)]) {
    const all = await parallel.solveDoraParallel(board(rows), { ...options, minFirstCombos: 0, maxPath: 30, beamWidth: 300, clearTypes: [LETTERS.indexOf(letter)], startCells: starts }, 6);
    const { after, batches } = judged(rows, all, 6);
    assert.strictEqual(count(batches[0].letters, letter), count(after, letter), `${rows} ${letter} ${starts ? 'from a rune of it' : ''}`);
  }
  const said = (cleared, rows, more) => parallel.qualifies({ moves: ['right'], path: [{ x: 0, y: 0 }, { x: 1, y: 0 }], firstClearedByType: [0, 0, 0, 0, 0, cleared], firstCombos: 1, comboCount: 1, board: board(rows) }, { clearTypes: [5], ...more }, [0, 0, 0, 0, 0, 3]);
  const FOUR = 'hhhwfg/wfglld/lgwfdf/dlfhgl/fdwgld', turning = { convertType: START_TYPE, convertCount: 5 };   // three Hearts were on the board, and one more came into being
  assert.deepStrictEqual([said(3, FOUR, turning), said(4, FOUR, turning), said(3, FOUR, {}), said(2, FOUR, {})], [false, true, true, false]);
  const exact = await parallel.solveExactRunesParallel(board(TWO), { ...options, minFirstCombos: 0, minFirstRunes: 12, exactFirstRunes: true, exactBeamWidth: 60, maxStates: 60000 }, 4);
  assert.strictEqual(judged(TWO, exact.solution, 6).batches[0].letters.length, 12);
});

// ---- autospin.js ----
const folder = fs.mkdtempSync(path.join(process.env.TEMP || os.tmpdir(), 'turn-runes-'));
const file = rows => { const f = path.join(folder, `${rows.replace(/[^a-z]/g, '').slice(0, 40)}-${fs.readdirSync(folder).length}.txt`); fs.writeFileSync(f, rows.split('/').map(r => (r.includes(' ') ? r : [...r].join(' '))).join('\n') + '\n'); return f; };
const autospin = (rows, ...args) => {
  const states = args.some(a => a.startsWith('--search-states=')) ? [] : ['--search-states=60000'];   // (autospin.js takes the first one of an option)
  const r = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file(rows), '--dry', '--raw-board-log', '--search-ms=0', ...states, '--max-moves=40', '--workers=2', ...args], { encoding: 'utf8' });
  return r.stdout + r.stderr;
};
const route = text => /^\[TOS\] PATH=(.*)$/m.exec(text)[1].split(' ').map(c => ({ x: +c[0], y: +c[2] }));
const afterRows = text => [...text.matchAll(/^\[TOS\] BOARD_AFTER_ROW\d=(.*)$/gm)].map(m => m[1].split(',').map(n => LETTERS[NAMES.indexOf(n)] ?? '#').join('')).join('/');

test('autospin.js: the lines of a plan with turned runes, and the board that the finger leaves', () => {
  const text = autospin(ONE, '--convert=start:4', '--first-combos=4+');
  assert.match(text, /^\[TOS\] CONVERT_TARGET=start:4 \(the first 4 moves turn the rune/m);
  assert.match(text, /^\[TOS\] CONVERT_ROOM=first:\d+ all:\d+ /m);
  assert.match(text, /^\[TOS\] CONVERT_RESULT=start:4 (Water|Fire|Wood|Light|Dark|Heart) from \d,\d: 4 of \d+ moves turn a rune, .* ok$/m);
  assert.match(text, /DRY_RUN=1/);
  assert.doesNotMatch(text, /ABORT|MISS|WARNING|INFEASIBLE/);   // turn.parse_plan refuses a log with one of these words
  assert.strictEqual(afterRows(text), dragged(ONE, route(text), 4));
  const one = autospin(ONE, '--convert', 'start:1');
  assert.match(one, /CONVERT_RESULT=start:1 \w+ from \d,\d: 1 of \d+ moves turn a rune, and the turned runes lie on \d,\d when the finger lifts ok/);
});

test('autospin.js: the combo policy climbs with turned runes, and asks for no more than the type counts allow', () => {
  const text = autospin(ONE, '--convert=start:5', '--combo-policy=auto', '--search-states=500000');   // (the climb needs 100,000 states behind the first step)
  assert.match(text, /POLICY auto kind=turned/);
  assert.match(text, /POLICY chosen step/);
  assert.strictEqual(afterRows(text), dragged(ONE, route(text), 5));
  // review 173, L3: each step of the climb asks for one more in the first batch AND for as many combos in all as the best plan so far
  const steps = [...text.matchAll(/POLICY step (\d+) target=(.*?) result=(\w+)(?: first=(\d+) combos=(\d+))?/g)].map(m => ({ target: m[2], met: m[3] === 'met', combos: Number(m[5]) }));
  assert(steps.length >= 2, text);
  steps.slice(1).forEach((step, i) => assert.match(step.target, new RegExp(`^first-combos=\\d+\\+ total-combos=${Math.max(...steps.slice(0, i + 1).filter(s => s.met).map(s => s.combos))}\\+$`), text));
  assert.match(autospin(ONE, '--convert=wood:5', '--combo-policy=auto'), /POLICY off: --convert=wood:5 pins the search/);   // a card skill with ONE type, as ever
});

test('autospin.js: the wish for many runes of a type (--prefer) is looked for with turned runes too, and its room counts the runes that can turn', () => {
  // Review 173 (beside H1): the policy took the combos that the counts allow for the most that a plan can be worth, and a plan with some wished runes was above that at once. So no step looked for them
  for (const [rows, letter, n, room, states] of [[ONE, 'f', 5, 6, 1000000], [TWO, 'f', 10, 13, 420000]]) {
    const text = autospin(rows, `--convert=start:${n}`, `--prefer=${letter}`, '--combo-policy=auto', `--search-states=${states}`);
    assert.strictEqual(cellsOf(rows, letter).length + n, room);
    assert.match(text, new RegExp(`^\\[TOS\\] PREFER_ROOM=${room} of the wished runes and \\d+ combos `, 'm'));
    assert.match(text, /POLICY step 2 target=worth-rungs=only first-combos=[1-5]\+ /);   // (at least what the first plan has, up to 5: the wish takes no combo of the first batch away below that)
    if (states === 1000000) assert(Number(/POLICY step 1 .* left=(\d+)/.exec(text)[1]) > 500000, 'the first step leaves more than the half of the work for the wish (it gets 300,000 states at least, so a small budget does not show it)');
    const [, cleared, there] = /^\[TOS\] PREFER_RESULT=\w (\d+) of (\d+) \(/m.exec(text).map(Number), after = dragged(rows, route(text), n);
    assert.deepStrictEqual([cleared, there], [count(played(after).map(b => b.letters).join(''), letter), count(after, letter)], text);
    const plain = Number(/POLICY step 1 .* wished=(\d+) /.exec(text)[1]);
    assert(cleared > plain, `${rows} ${letter} ${n}: ${cleared} runes clear, and the plan without the wish clears ${plain}`);
  }
  assert.match(autospin(ONE, '--convert=start:5', '--prefer=d', '--keep=d'), /ABORT=keep-conflict/);
  assert.match(autospin(ONE, '--convert=start:5', '--prefer=f', '--no-turn-cell=' + cellsOf(ONE, 'f').map(c => `${c.x},${c.y}`).join('+')), /PREFER_ROOM=1 of the wished runes/);   // no route can start on the one Fire: it cannot grow
});

test('autospin.js: "as many as possible" in the first batch (--first-combos=max) climbs the rungs of the ladder with turned runes', () => {
  for (const [rows, more] of [[ONE, []], [TWO, ['--first-wave-have=w,l']]]) {
    const text = autospin(rows, '--convert=start:5', '--first-combos=max', '--search-states=250000', ...more), first = played(dragged(rows, route(text), 5))[0].groups;
    const [, end, start] = /^\[TOS\] MOST_WORK states=\d+ of 250000 ms=\d+(?: stopped_by=states)? first=(\d+) start_first=(\d+)$/m.exec(text).map(Number);
    assert.strictEqual(end, first);
    assert(first >= 6 && first > start, `${rows}: ${first} combos, and the short search alone has ${start}`);   // (3 to 5 before)
    for (const [, aim, got, result] of text.matchAll(/MOST_RUNG beam=\d+ maxPath=40 aim=(\d+)\+ first=(\d+) .* result=(\w+) /g)) assert.strictEqual(result === 'better', Number(got) >= Number(aim));
    if (more.length) assert.match(text, /FIRST_WAVE_HAVE_RESULT=Water:\d+,Light:\d+ ok/);
    const works = [...text.matchAll(/MOST_RUNG .* states=(\d+)$/gm)].map(m => Number(m[1])), work = Number(/MOST_WORK states=(\d+) /.exec(text)[1]);
    assert(works.length >= 2 && work >= works.reduce((a, b) => a + b, 0) && work - works.at(-1) < 250000, `the work of the rungs counts, and no rung starts behind the budget: ${works} in ${work}`);
  }
  // review 173, L3: a plan that breaks a rule of the wave is no step up, whatever its combos are. The first rung finds none that clears each Dark and each Heart, and the second one does
  const hard = autospin(ONE, '--convert=start:5', '--first-combos=max', '--clear-all=d,h', '--search-states=350000'), after = dragged(ONE, route(hard), 5), cleared = played(after)[0].letters;
  assert.match(hard, /MOST_RUNG beam=600 maxPath=40 aim=1\+ first=[1-9]\d* .* result=short /);
  assert.deepStrictEqual([count(cleared, 'd'), count(cleared, 'h')], [count(after, 'd'), count(after, 'h')]);
  const room = autospin(ONE, '--convert=start:1', '--no-solvable=w,f,g,l,d', '--first-combos=max');   // only Heart can clear: seven at most, so two combos. The short search has them, and no rung asks for a third
  assert.match(room, /CONVERT_ROOM=first:2 /);
  assert.match(room, /MOST_WORK states=0 of 60000 .* first=2 start_first=2$/m);
  assert.doesNotMatch(room, /MOST_RUNG/);
  assert.doesNotMatch(autospin(ONE, '--convert=start:5', '--first-combos=max', '--beam=100'), /MOST_RUNG/);   // a pinned search stays the one search
  assert.doesNotMatch(autospin(ONE, '--first-combos=max'), /MOST_/);   // and without turned runes the mode is the one of before
});

test('autospin.js: a rune with a mark, an enhanced rune and a cell that the caller names are not turned; a rune with the eye badge is', () => {
  const rows = 'h d d f w d/w le l w hb g/g d w l h g/h l# d+ w d d/h g h g g l';
  const text = autospin(rows, '--convert=start:6', '--no-turn-cell=0,0+5,4', '--shield-rule=keep_one');
  assert.match(text, /^\[TOS\] NO_TURN_CELLS=0,0 1,1 1,3 2,3 5,4 \(/m);
  const p = route(text).slice(0, 7).map(c => `${c.x},${c.y}`);
  assert(!p.some(c => ['0,0', '1,1', '1,3', '2,3', '5,4'].includes(c)), p.join(' '));
  assert.match(text, /CONVERT_RESULT=start:6 .* ok/);
  assert.match(autospin(ONE, '--convert=start:3', '--no-turn-cell=2,2', '--start=2,2'), /ABORT=convert-start-marked the route must start on 2,2, and the rune there has a mark/);
  const every = Array.from({ length: 30 }, (_, i) => `${i % 6},${Math.floor(i / 6)}`).join('+');
  assert.match(autospin(ONE, '--convert=start:3', `--no-turn-cell=${every}`), /ABORT=convert-no-start no plain rune is there to start on/);
});

test('autospin.js: what cannot be is said by count, and nothing is searched', () => {
  assert.match(autospin('wwwwww/ffffff/gggggg/llllll/dddddd', '--convert=start:3', '--first-combos=11+'), /ABORT=convert-count at most 10 combo\(s\) in the first batch with 3 turned runes at most, required >=11/);
  assert.match(autospin('hwfgld/fgldwf/gldwfg/ldwfgl/dwfwgl', '--convert=start:1', '--clear-all=h'), /CLEAR_ALL_INFEASIBLE=Heart=1/);   // one Heart and one turned rune: two
  assert.doesNotMatch(autospin('hwfgld/fgldwf/gldwfg/ldwfgl/dwfhgl', '--convert=start:1', '--clear-all=h', '--search-states=400000'), /INFEASIBLE/);   // two and one: three
  assert.match(autospin('hwfgld/fgldwf/gldwfg/ldwfgl/dwfwgl', '--convert=start:1', '--first-wave-have=w,f,h'), /ABORT=first-wave-have-too-few need 3 Heart, board has 1/);
  assert.match(autospin(ONE, '--convert=start:3', '--keep=w,f,g,l,d,h'), /ABORT=keep-all/);
});

test('autospin.js: what does not go beside the option is refused by its name, and a number out of 1 to 99 is an error', () => {
  for (const [args, said] of [[['--rearrange'], /ABORT=convert-combined --convert=start:N does not go with --rearrange/], [['--dissolve-later=0,0', '--first-wave-no=h'], /ABORT=convert-combined .*--dissolve-later/],
    [['--first-wave-have-enhanced=w'], /ABORT=convert-combined .*--first-wave-have-enhanced/], [['--touch-route', '--touch-steps', '60'], /ERROR=--convert=start:5 cannot be combined with a touch route/]]) {
    assert.match(autospin(ONE, '--convert=start:5', ...args), said);
  }
  for (const [args, said] of [[['--l-groups=1'], /ABORT=mech-combined --convert=start:5/], [['--shape-cells=0,0+1,0+2,0:a'], /ABORT=shape-with-rule --convert=start:5/]]) {   // (two modes with a list of their own)
    assert.match(spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file(ONE), '--dry', '--raw-board-log', '--convert=start:5', ...args], { encoding: 'utf8' }).stdout, said);
  }
  for (const bad of ['start:0', 'start:100', 'start:max', 'start', 'start:5:1']) assert.match(autospin(ONE, `--convert=${bad}`), /ERROR=--convert=start:N: N is the number of touched runes that turn, 1 to 99/, bad);
});

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (e) { failed++; console.log(`FAIL ${name}\n     ${String(e && e.stack || e).split('\n').slice(0, 6).join('\n     ')}`); }
  }
  fs.rmSync(folder, { recursive: true, force: true });
  console.log(`${tests.length - failed} of ${tests.length} passed`);
  process.exit(failed ? 1 : 0);
})();
