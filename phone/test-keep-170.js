'use strict';
// Work order 170 (issue #157, "Never clear"): --keep: no rune of the named types clears in ANY batch of the move, and the move clears something.
// Each search that can answer is asked two times for the same board: without the option it clears runes of the type (else the case would prove nothing), with it the plan keeps every one of them. The
// judge is a count of its own (`played`: strings, other words than BoardSimulator). Then: the worker threads, the counts of what is possible, what is no proof, and the lines of autospin.js.
// The same count in Python stands before the touch (plan_replay.keeps, test_wo170_keep.py).
const assert = require('assert');
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
// Each worker that parallel.js starts from here on, with the data that it got (as test-two-match-workers.js). The class is changed before parallel.js takes it.
const threads = require('worker_threads'), started = [];
threads.Worker = class extends threads.Worker { constructor(file, options) { super(file, options); started.push(options.workerData); } };
const { Board, BoardSimulator, DoraSolver, HaveSearch, ExactRunesSearch, TargetPlanner, solveMaxFirstCombos, computeMaxFirstCombosBound, CELL_FLAGS, SHIELD_BASE, parseShieldRule, keepOk } = require('../algorithm.js');
const parallel = require('./parallel.js');
const { DissolveLaterSearch } = require('./dissolve-later.js');

const LETTERS = 'wfgldh', [WATER, FIRE, WOOD, LIGHT, DARK, HEART] = [0, 1, 2, 3, 4, 5];
const OWNER = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl', ARENA = 'wwldwd/wfhdgw/fdhhwg/fwdfdl/hfgwdw';   // the board of the owner's battle of 2026-12-26 (10 Light), and one of an arena battle (2026-12-17)
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => [...r].map(c => c === '.' ? -1 : LETTERS.indexOf(c)))); return b; };
const rowsOf = b => b.grid.map(row => row.map(v => LETTERS[v]).join('')).join('/');
const tests = [];
const test = (name, fn) => tests.push({ name, fn });
/** FN() with the kept types TYPES and the kind WHEN of 2消, as autospin.js sets them for one solve. */
async function keeping(types, fn, when = 'all') {
  Object.assign(BoardSimulator, { keepTypes: types, twoMatchWhen: when });
  try { return await fn(); } finally { Object.assign(BoardSimulator, { keepTypes: [], twoMatchWhen: 'all' }); parallel.setThreads(null); }
}

// The rule in other words, on strings: the longest line through a rune, then the runes above fall. For each batch the letters that clear and the number of groups. TWOS(batch): the letters that clear in twos in it.
function played(rows, twos = () => '') {
  const g = rows.split('/').map(r => [...r]), out = [];
  for (let batch = 1; ; batch++) {
    const at = (x, y) => (g[y] || [])[x] || '.', two = twos(batch), gone = [];
    const run = (x, y, dx, dy) => { let n = 0; while (at(x + dx * (n + 1), y + dy * (n + 1)) === at(x, y)) n++; return n; };
    for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) if (at(x, y) !== '.' && Math.max(run(x, y, 1, 0) + run(x, y, -1, 0), run(x, y, 0, 1) + run(x, y, 0, -1)) + 1 >= (two.includes(at(x, y)) ? 2 : 3)) gone.push(`${x},${y}`);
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
/** The board after the swaps of PATH, as rows: made here, not taken from the search. */
function moved(rows, cells) {
  const g = rows.split('/').map(r => [...r]);
  for (let i = 1; i < cells.length; i++) { const a = cells[i - 1], b = cells[i]; assert.strictEqual(Math.abs(a.x - b.x) + Math.abs(a.y - b.y), 1); [g[a.y][a.x], g[b.y][b.x]] = [g[b.y][b.x], g[a.y][a.x]]; }
  return g.map(r => r.join('')).join('/');
}
const count = (batches, type) => batches.map(b => [...b.letters].filter(c => c === LETTERS[type]).length);
/** The batches of a plan, played from the board and the route, and held against what the plan says. */
function judged(rows, plan, twos) {
  const after = moved(rows, plan.path), batches = played(after, twos);
  assert.strictEqual(after, rowsOf(plan.board), 'the route leaves the board of the plan');
  assert.deepStrictEqual([plan.firstCombos, plan.comboCount], [batches.length ? batches[0].groups : 0, batches.reduce((n, b) => n + b.groups, 0)], 'the combos of the plan');
  return batches;
}

test('keepOk: every batch counts, not only the first one, and a move that clears nothing is no plan', () => {
  const sim = rows => BoardSimulator.resolve(board(rows), {});
  assert.strictEqual(keepOk(sim('....../....../....../....../gggwfl'), [HEART]), true);
  assert.strictEqual(keepOk(sim('....../....../....../....../gggwfl'), [WOOD]), false);
  // three Woods clear, then three Hearts lie side by side: the second batch
  const second = sim('....../h...../g...../g...../ghhwfl');
  assert.deepStrictEqual([second.firstClearedByType[HEART], second.totalClearedByType[HEART], keepOk(second, [HEART]), keepOk(second, [LIGHT])], [0, 3, false, true]);
  assert.strictEqual(keepOk(sim('....../....../....../....../wfgldh'), [HEART]), false);
  assert.strictEqual(keepOk(sim('....../....../....../....../wfgldh'), []), true);   // without the option nothing is asked
  assert.deepStrictEqual(played('....../h...../g...../g...../ghhwfl'), [{ groups: 1, letters: 'ggg' }, { groups: 1, letters: 'hhh' }]);   // (the judge of this file says the same)
});

// ---- each search that can answer --------------------------------------------------------------------------------------------------------------------------------------------------------------------
const mark = [{ x: 5, y: 0 }], still = Array.from({ length: 5 }, (_, y) => Array.from({ length: 6 }, (_, x) => (x === 5 && y === 0 ? CELL_FLAGS.NO_SWAP | CELL_FLAGS.NO_PICKUP : 0)));
const first = (batches, n) => batches.length > 0 && batches[0].groups >= n;
// SEARCH(rows): one plan. DEMAND(batches): what the search was asked for, besides --keep. LATER: without the option the type clears only after the first batch (a search that looks at the first batch alone is seen here).
const CASES = [
  { name: 'DoraSolver', rows: OWNER, keep: LIGHT, search: b => new DoraSolver(b, { beamWidth: 40, maxPath: 14, minFirstCombos: 3 }).solve(), demand: b => first(b, 3) },
  { name: 'DoraSolver, the type clears in a later batch', rows: ARENA, keep: DARK, later: true, search: b => new DoraSolver(b, { beamWidth: 40, maxPath: 12, minFirstCombos: 3 }).solve(), demand: b => first(b, 3) },
  { name: 'DoraSolver, more combos first', rows: OWNER, keep: LIGHT, search: b => new DoraSolver(b, { beamWidth: 40, maxPath: 14, rankCombosFirst: true }).solve() },
  { name: 'DoraSolver beside a floor that it does not reach', rows: OWNER, keep: LIGHT, search: b => new DoraSolver(b, { beamWidth: 40, maxPath: 14, minFirstCombos: 7 }).solve() },
  { name: 'DoraSolver, a total', rows: OWNER, keep: LIGHT, search: b => new DoraSolver(b, { beamWidth: 40, maxPath: 14, minTotalCombos: 3 }).solve(), demand: b => b.reduce((n, x) => n + x.groups, 0) >= 3 },
  { name: 'HaveSearch', rows: OWNER, keep: LIGHT, search: b => new HaveSearch(b, { firstWaveHaveTypes: [WATER, FIRE], maxPath: 14, haveBeamWidth: 200 }).solve(), demand: b => count(b, WATER)[0] > 0 && count(b, FIRE)[0] > 0 },
  { name: 'ExactRunesSearch', rows: OWNER, keep: LIGHT, search: b => new ExactRunesSearch(b, { minFirstRunes: 9, exactFirstRunes: true, maxPath: 10, exactBeamWidth: 30, maxStates: 30000 }).solve(), demand: b => b[0].letters.length === 9 },
  { name: 'TargetPlanner, must clear', rows: OWNER, keep: LIGHT, search: b => new TargetPlanner(b, { firstWaveHaveTypes: [WATER, HEART], beamWidth: 60, maxPath: 30 }).solve().solution, demand: b => count(b, WATER)[0] > 0 && count(b, HEART)[0] > 0 },
  { name: 'TargetPlanner, clear ALL', rows: OWNER, keep: LIGHT, search: b => new TargetPlanner(b, { clearTypes: [HEART], beamWidth: 100, maxPath: 40 }).solve().solution, demand: b => count(b, HEART)[0] === 5 },
  { name: 'TargetPlanner, combos', rows: ARENA, keep: FIRE, search: b => new TargetPlanner(b, { minFirstCombos: 4, beamWidth: 60, maxPath: 40 }).solve().solution, demand: b => first(b, 4) },
  { name: 'solveMaxFirstCombos', rows: OWNER, keep: LIGHT, search: b => solveMaxFirstCombos(b, { beamWidth: 40, maxPath: 14, plannerBeamWidth: 20, plannerMaxPath: 16 }).solution },
  { name: 'DissolveLaterSearch', rows: OWNER, keep: WATER, later: true, search: b => new DissolveLaterSearch(b, { marks: mark, firstWaveNoTypes: [LIGHT], flags: still, maxStates: 300000 }).run(8)[0] }
];
for (const { name, rows, keep, later = false, search, demand = () => true } of CASES) {
  test(`${name}: with --keep no batch clears ${LETTERS[keep]}`, async () => {
    const without = judged(rows, search(board(rows)));
    assert.ok(count(without, keep).some(n => n > 0) && (!later || count(without, keep)[0] === 0), `without the option the plan clears ${LETTERS[keep]}: ${JSON.stringify(without)}`);
    const plan = await keeping([keep], () => search(board(rows)));
    assert.ok(plan, 'a plan');
    const batches = judged(rows, plan);
    assert.deepStrictEqual([count(batches, keep).filter(n => n > 0), batches.length > 0, demand(batches)], [[], true, true], JSON.stringify(batches));
  });
}

test('a pair of a kept type is a clear when the team clears it in twos, in the batches of its kind', async () => {
  const options = { beamWidth: 40, maxPath: 14, minFirstCombos: 3, twoMatch: [HEART] };
  for (const [when, two] of [['all', () => 'h'], ['first', n => n === 1 ? 'h' : ''], ['later', n => n === 1 ? '' : 'h']]) {
    const plan = await keeping([HEART], () => new DoraSolver(board(OWNER), options).solve(), when);
    const batches = judged(OWNER, plan, two);
    assert.deepStrictEqual([count(batches, HEART).filter(n => n > 0), first(batches, 1)], [[], true], when);
  }
});

test('the worker threads get the kept types: each parallel search keeps them, and each worker was told', async () => {
  const SEARCHES = [
    ['solveDoraParallel', { minFirstCombos: 3, beamWidth: 200, maxPath: 14 }, OWNER, LIGHT], ['solveDoraParallel', { minFirstCombos: 3, beamWidth: 200, maxPath: 12 }, ARENA, DARK],
    ['solveExactRunesParallel', { minFirstRunes: 9, exactFirstRunes: true, maxPath: 10, exactBeamWidth: 30, maxStates: 30000 }, OWNER, LIGHT], ['solveHaveParallel', { firstWaveHaveTypes: [WATER, HEART], beamWidth: 60, maxPath: 30 }, OWNER, LIGHT],
    ['solveClearAllParallel', { clearTypes: [HEART], beamWidth: 100, maxPath: 40 }, OWNER, LIGHT], ['solveMaxFirstCombosParallel', { beamWidth: 200, maxPath: 14, plannerBeamWidth: 10, plannerMaxPath: 5 }, OWNER, LIGHT]
  ];
  for (const [name, options, rows, keep] of SEARCHES) {
    const ask = async () => { started.length = 0; parallel.setThreads(3); const r = await parallel[name](board(rows), options, 3); return r.solution === undefined ? r : r.solution; };
    const plan = await keeping([keep], ask), what = `${name} ${LETTERS[keep]}`;
    assert.ok(started.length > 0, what);
    for (const data of started) assert.deepStrictEqual(data.keepTypes, [keep], what);
    assert.ok(plan, `${what}: a plan`);
    assert.deepStrictEqual(count(judged(rows, plan), keep).filter(n => n > 0), [], what);
  }
});

test('the counts of what is possible leave the kept types out', async () => {
  const b = board('hhhhww/ffffgg/llllll/dddddd/ggwwff');   // 4 Hearts, 4 Water, 6 Fire, 4 Wood, 6 Light, 6 Dark: 1 + 1 + 2 + 1 + 2 + 2 combos
  assert.strictEqual(computeMaxFirstCombosBound(b, {}), 9);
  assert.deepStrictEqual(await keeping([LIGHT, HEART], () => [computeMaxFirstCombosBound(b, {}), ExactRunesSearch.impossible(b, { minFirstRunes: 21 }) !== null, ExactRunesSearch.impossible(b, { minFirstRunes: 20 })]), [6, true, null]);   // 4 + 6 + 4 + 6 runes are not kept
  // and no count is a limit that a plan goes above: random boards, played by the simulator
  let seed = 170;
  const rand = n => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return Math.floor(seed / 0x7fffffff * n) % n; };
  for (let n = 0; n < 200; n++) {
    const r = new Board(6, 5), keep = [rand(6)];
    r.fromArray(Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => rand(4) + (rand(3) ? 0 : 2))));
    const sim = BoardSimulator.resolve(r, {});
    if (keepOk(sim, keep)) assert.ok(sim.firstCombos <= await keeping(keep, () => computeMaxFirstCombosBound(r, {})));
  }
});

test('an empty list of the planner is no proof beside --keep (issue #149)', async () => {
  const b = board(OWNER), narrow = [0, 1, 2, 3, 4];   // one column in which runes clear: no place for two lines
  const reason = (options, solve = 'solve') => new TargetPlanner(b, { maxPath: 6, beamWidth: 4, ...options })[solve]().reason;
  const asked = [{ minFirstCombos: 2, sealedColumns: narrow }, { clearTypes: [LIGHT], sealedColumns: narrow }, { firstWaveHaveTypes: [WATER, HEART], sealedColumns: narrow }];
  assert.deepStrictEqual(asked.map(o => reason(o)), ['no-feasible-target', 'no-feasible-target', 'no-feasible-target']);   // as before
  assert.deepStrictEqual(await keeping([DARK], () => asked.map(o => reason(o))), ['no-target-beside-kept', 'no-target-beside-kept', 'no-target-beside-kept']);
  const driver = async name => (await parallel[name](b, { ...asked[name === 'solveHaveParallel' ? 2 : 1], maxPath: 6, beamWidth: 4 }, 2)).reason;
  assert.deepStrictEqual(await keeping([DARK], async () => [await driver('solveClearAllParallel'), await driver('solveHaveParallel')]), ['no-target-beside-kept', 'no-target-beside-kept']);
  assert.deepStrictEqual([await driver('solveClearAllParallel'), await driver('solveHaveParallel')], ['no-feasible-target', 'no-feasible-target']);
});

test('a shield rule and --keep hold together', async () => {
  // four shielded runes on the owner's board: two Water, one Fire, one Heart. clear_none: none of them clears; and no Light clears
  const b = board(OWNER), shielded = [[0, 2], [4, 1], [4, 3], [3, 0]];
  for (const [x, y] of shielded) b.set(x, y, SHIELD_BASE + b.get(x, y));
  BoardSimulator.shieldRule = parseShieldRule('clear_none');
  try {
    const plan = await keeping([LIGHT], () => new DoraSolver(b, { beamWidth: 60, maxPath: 16, minFirstCombos: 2 }).solve()), sim = BoardSimulator.resolve(plan.board, {});
    assert.deepStrictEqual([sim.shieldTotalAll, sim.shieldCleared, sim.totalClearedByType[LIGHT], sim.firstCombos >= 2], [4, 0, 0, true]);
  } finally { BoardSimulator.shieldRule = null; }
});

// ---- the program -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'keep-170-'));
let files = 0;
function commandOf(rows, options) {
  const file = path.join(dir, `board${files++}.txt`);
  fs.writeFileSync(file, rows.split('/').map(r => (r.includes(' ') ? r : [...r].join(' '))).join('\n') + '\n');
  return [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--workers=2', '--search-ms=0', ...(options.some(o => o.startsWith('--search-states=')) ? [] : ['--search-states=60000']), ...options];
}
const run = (rows, ...options) => spawnSync(process.execPath, commandOf(rows, options), { encoding: 'utf8' }).stdout;
/** The outputs of the program for each list of LISTS, four at a time. */
async function runs(rows, lists) {
  const out = [];
  let next = 0;
  const lane = async () => { while (next < lists.length) { const i = next++; out[i] = await new Promise(done => { let text = ''; const p = spawn(process.execPath, commandOf(rows, lists[i])); p.stdout.on('data', d => { text += d; }); p.on('close', () => done(text)); }); } };
  await Promise.all([lane(), lane(), lane(), lane()]);
  return out;
}
const lines = (text, words) => text.split(/\r?\n/).filter(l => words.test(l));
const pathOf = text => /^\[TOS\] PATH=(.*)$/m.exec(text)[1].split(' ').map(c => ({ x: +c[0], y: +c[2] }));

test('autospin.js: the lines of a plan, the combo policy, and the numbers of combos', async () => {
  const asked = [[[], () => true], [['--combo-policy=auto', '--search-states=200000'], () => true], [['--first-combos=3+'], b => first(b, 3)], [['--total-combos=4+'], b => b.reduce((n, x) => n + x.groups, 0) >= 4],
    [['--total-combos=max'], () => true], [['--first-combos=max'], () => true], [['--first-runes=9'], b => b[0].letters.length === 9], [['--first-attr-combos=3+'], b => b[0].groups >= 3], [['--clear-all=h', '--search-states=200000'], b => count(b, HEART)[0] === 5],
    [['--first-wave-have=w,f,h'], b => [WATER, FIRE, HEART].every(t => count(b, t)[0] > 0)], [['--first-wave-no=h'], b => count(b, HEART)[0] === 0]];
  const texts = await runs(OWNER, asked.map(([options]) => ['--keep=l', ...options]));
  for (const [n, [options, demand]] of asked.entries()) {
    const text = texts[n], what = options.join(' ') || 'alone';
    assert.match(text, /^\[TOS\] KEEP=Light \(no rune of these types clears in any batch of this move; the runes that fall in from above are not known\)$/m, what);
    assert.match(text, /^\[TOS\] KEEP_RESULT=kept l ok$/m, what);
    assert.match(text, /^\[TOS\] DRY_RUN=1/m, what);
    assert.deepStrictEqual(lines(text, /ABORT|MISS|INFEASIBLE|WARNING/i), [], `${what}: turn.py refuses a log with these words`);
    const batches = played(moved(OWNER, pathOf(text)));
    assert.deepStrictEqual([count(batches, LIGHT).filter(n => n > 0), batches.length > 0, demand(batches)], [[], true, true], what);
  }
  assert.deepStrictEqual(lines(run(OWNER), /KEEP/), []);   // without the option no line speaks of it
});

test('autospin.js: all six types are answered at once, and a set that leaves too few runes is a proof by count', () => {
  const at = (rows, ...options) => { const text = run(rows, ...options); assert.deepStrictEqual(lines(text, /SOLVE|PATH=|LADDER|PLANNER|DRY_RUN/), [], options.join(' ')); return lines(text, /ABORT=|NOT_FOUND/); };
  const all = ['[TOS] ABORT=keep-all all six types are kept (--keep), so no rune can clear in this move (no touch sent)'];
  assert.deepStrictEqual(at(OWNER, '--keep=w,f,g,l,d,h'), all);
  assert.deepStrictEqual(at(OWNER, '--keep=water,fire,wood,light,dark,heart', '--clear-all=h', '--first-combos=5+'), all);   // before every other rule
  assert.deepStrictEqual(at(OWNER, '--keep=w,f,g,l,d,h', '--combo-policy=auto').length, 1);   // (the policy asks one time: no other number of combos can change it)
  const few = 'lldhhl/lghlwg/wllwwg/dwwlfl/dlhfhl';   // 2 Fire, 3 Dark, 3 Wood
  assert.deepStrictEqual(at(few, '--keep=w,g,l,d,h'), ['[TOS] ABORT=keep-too-few beside the kept Water,Wood,Light,Dark,Heart no type has runes enough for a combo of the first batch: Fire:2 (a combo takes 3 runes of one type) (no touch sent)']);
  assert.match(run(few, '--keep=w,g,l,d,h', '--2-match=f'), /KEEP_RESULT=kept w,g,l,d,h ok/);   // two Fires are a combo of this team
  assert.match(at(few, '--keep=w,g,l,d,h', '--2-match=f', '--2-match-when=later')[0], /ABORT=keep-too-few .* Fire:2 /);   // not in the first batch, and without a first batch no other comes
  assert.match(at(OWNER, '--keep=w,g,l,h', '--first-wave-no=d,f')[0], /ABORT=keep-too-few .*: no type is left /);
  // numbers of combos: beside the kept Light the board has 6 Water, 3 Fire, 3 Wood, 3 Dark and 5 Hearts
  const six = at(OWNER, '--keep=l', '--first-combos=7+');
  assert.deepStrictEqual(six, ['[TOS] NOT_FOUND by count: beside the kept Light the colour counts allow at most 6 combos in the first batch (Water:6 Fire:3 Wood:3 Dark:3 Heart:5): 7 is out of reach on this board (a wider search cannot change this)',
    '[TOS] ABORT=keep-count at most 6 combo(s) in the first batch beside the kept Light, required >=7 (no touch sent)']);
  assert.match(at(OWNER, '--keep=l', '--first-combos=6+', '--first-wave-no=w')[1], /ABORT=keep-count at most 4 combo\(s\) in the first batch /);
  assert.match(at(OWNER, '--keep=l', '--total-combos=7')[1], /ABORT=keep-count at most 6 combo\(s\) in all batches beside the kept Light, required exactly 7 /);
  assert.match(at(OWNER, '--keep=l,h', '--first-attr-combos=6+')[0], /ABORT=first-attr-combos-infeasible only 5 attribute/);
  assert.match(run(OWNER, '--keep=l', '--first-runes=20'), /NOT_FOUND by count: at most 20 runes|SOLVE /);
  assert.match(run(OWNER, '--keep=l,w', '--first-runes=15+'), /NOT_FOUND by count: at most 14 runes can clear in the first batch/);
});

test('autospin.js: a search that finds nothing is a miss of the rule and no proof', () => {
  const text = run(OWNER, '--keep=w,g,l,d,h', '--max-moves=1');   // three Fires, and one step brings them into no line
  assert.deepStrictEqual(lines(text, /KEEP_RESULT|ABORT/), ['[TOS] KEEP_RESULT=kept w,g,l,d,h MISS', '[TOS] ABORT=keep Water=3,Light=3 would clear in this move (no touch sent; the escalation ladder already ran: see NOT_FOUND above)']);
  const quiet = 'wfgldh/fgldhw/gldhwf/ldhwfg/dhwfgl';   // five of each type, no two side by side, and no step makes a line
  assert.deepStrictEqual(lines(run(quiet, '--keep=w,g', '--max-moves=1'), /KEEP_RESULT|ABORT/), ['[TOS] KEEP_RESULT=kept w,g MISS', '[TOS] ABORT=keep nothing clears in this move (no touch sent; the escalation ladder already ran: see NOT_FOUND above)']);
  assert.match(text, /LADDER first search did not reach the floor \(keep\)/);
  assert.match(text, /NOT_FOUND after ladder/);
  assert.doesNotMatch(text, /by count|provably/);
  assert.match(run(OWNER, '--keep=w,g,l,d,h', '--max-moves=1', '--combo-policy=auto'), /POLICY no step produced a plan/);
});

test('autospin.js: what cannot stand beside --keep', () => {
  const stop = (rows, ...options) => { const found = lines(run(rows, ...options), /ABORT=/); assert.strictEqual(found.length, 1, options.join(' ')); return found[0]; };
  for (const [options, words] of [
    [['--clear-all=l,h'], 'keep-conflict Light cannot be both --keep and --clear-all'], [['--first-wave-have=w,l'], 'keep-conflict Light cannot be both --keep and --first-wave-have'],
    [['--first-wave-have=w,f,l'], 'keep-conflict Light cannot be both --keep and --first-wave-have'], [['--first-wave-have-enhanced=l'], 'keep-conflict Light cannot be both --keep and --first-wave-have-enhanced'],
    [['--want-group=l:4'], 'keep-conflict Light cannot be both --keep and --want-group'], [['--dissolve-later=0,0', '--first-wave-no=l'], 'keep-conflict Light cannot be both --keep and --dissolve-later'],
    [['--rearrange'], 'keep-unsupported ']]) assert.ok(stop(OWNER, '--keep=l', ...options).startsWith(`[TOS] ABORT=${words}`), options.join(' '));
  const alone = (...options) => (spawnSync(process.execPath, [...commandOf(OWNER, []).slice(0, 4), '--keep=l', ...options], { encoding: 'utf8' }).stdout.match(/ABORT=\S+ \S+/) || [''])[0];
  assert.deepStrictEqual([alone('--l-groups=1'), alone('--shape-cells=3,1+4,1+5,1:w')], ['ABORT=mech-combined --keep=l', 'ABORT=shape-with-rule --keep=l']);   // these two take a few options only
  const glass = 'l+ l d h h l/l g h l w g/w l l w w g/d w w l f l/d f h f h l';
  assert.ok(stop(glass, '--keep=l', '--shield-rule=clear_all').startsWith('[TOS] ABORT=keep-conflict Light cannot be both --keep and --shield-rule=clear_all '));
  for (const rule of ['clear_none', 'keep_one']) assert.match(run(glass, '--keep=l', `--shield-rule=${rule}`), /KEEP_RESULT=kept l ok/, rule);
  // no value, and the frame modes: the option goes on to the picture (there is none here), a wrong one does not
  for (const wrong of ['--keep', '--keep=', '--keep=x']) assert.strictEqual(lines(run(OWNER, wrong), /SOLVE|PATH=/).length, 0, wrong);
  for (const mode of ['--spin-frame', '--turn-frame']) for (const [option, says] of [['--keep=f,w', 'Incomplete turn frame'], ['--keep=fire', 'Incomplete turn frame'], ['--keep=x', 'ordinary solver targets'], ['--keep=f,first', 'ordinary solver targets']]) {
    assert.ok(spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), mode, '--dry', option], { encoding: 'utf8', input: '' }).stderr.includes(says), `${mode} ${option}`);
  }
});

let finished = false;   // (a promise that never settles ends Node with exit 0 before the last line)
process.on('exit', () => { fs.rmSync(dir, { recursive: true, force: true }); if (!finished) { console.log('FAIL the test file ended before all tests ran'); process.exitCode = 1; } });
(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e.stack || e)); }
  }
  console.log(`${tests.length - failed} of ${tests.length} passed`);
  finished = true;
  process.exitCode = failed ? 1 : 0;
})();
