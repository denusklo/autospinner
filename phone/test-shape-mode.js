'use strict';
// Work order 163 (issue #129): phone/shape-mode.js, the target --shape-cells of the frame mode. No test looks at the wall clock: a budget is a number of states, and the time limit is tested with a clock of
// the test itself. The boards are typed fixtures; the frames are the tracked frames of fixtures/wo90/outline (recorder size). No test needs a recording.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const shape = require('./shape-mode');
const bench = require('./bench-shape');
const { comboCount, searchType, maskBoundary } = require('./puzzle-route');
const { Board, BoardSimulator } = require('../algorithm.js');

const SCRATCH = fs.mkdtempSync(path.join(os.tmpdir(), 'scratch-'));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js is removed by the runner */ } });
const FRAMES = path.join(__dirname, '..', '.agents', 'skills', 'tos-phone-tour', 'scripts', 'fixtures', 'wo90', 'outline');
const W = 6, H = 5, LETTERS = 'wfgldh', NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const [WATER, FIRE, WOOD, LIGHT, DARK, HEART] = [0, 1, 2, 3, 4, 5];
const { maskOf, typesOf, cellsText } = bench;

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

// ---- boards ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const arena = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'puzzle-route', 'arena-1209-b1w3.json'), 'utf8'));
const [dark1] = require('./fixtures/puzzle-route/dark-t.json');
const L = { types: arena.types, mask: maskOf('3,1;4,1;5,1;5,2;5,3'), type: WATER };         // arena-1209, battle 1 wave 3: an L; 6 Water, 6 Fire, 5 Wood, 5 Light, 4 Dark, 4 Heart
const T = { types: typesOf(dark1.rows.join('')), mask: dark1.mask, type: DARK };            // demo703, wave 7: a T
const optionOf = ({ mask }, type) => `--shape-cells=${mask.map(i => `${i % W},${Math.floor(i / W)}`).join('+')}:${type}`;

// ---- an own judge: no code of algorithm.js, puzzle-route.js or shape-mode.js --------------------------------------------------------------------------------------------------------------------
const beside = i => [i % W > 0 && i - 1, i % W < W - 1 && i + 1, i >= W && i - W, i < W * (H - 1) && i + W].filter(j => j !== false);
function groups(flat) {
  const inLine = new Set();
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) for (const [dx, dy] of [[1, 0], [0, 1]]) {
    const line = [0, 1, 2].map(k => [x + k * dx, y + k * dy]);
    if (line.every(([a, b]) => a < W && b < H && flat[b * W + a] !== null && flat[b * W + a] === flat[y * W + x])) line.forEach(([a, b]) => inLine.add(b * W + a));
  }
  const out = [];
  while (inLine.size) {
    const group = [], todo = [inLine.values().next().value];
    inLine.delete(todo[0]);
    while (todo.length) { const i = todo.pop(); group.push(i); for (const j of beside(i)) if (inLine.has(j) && flat[j] === flat[i]) { inLine.delete(j); todo.push(j); } }
    out.push(group.sort((a, b) => a - b));
  }
  return out;
}
function ownJudge(types, mask, route) {
  const flat = types.slice();
  for (let i = 1; i < route.length; i++) {
    const [p, q] = [route[i - 1], route[i]];
    assert.equal(Math.abs(p.x - q.x) + Math.abs(p.y - q.y), 1, `step ${i} goes to a cell beside`);
    [flat[p.y * W + p.x], flat[q.y * W + q.x]] = [flat[q.y * W + q.x], flat[p.y * W + p.x]];
  }
  const after = flat.slice(), type = flat[mask[0]], first = groups(flat);
  assert(first.some(g => g.join() === mask.join()), 'the shape clears as one group, exactly its cells');
  assert(mask.every(i => flat[i] === type), 'one type in the shape');
  assert(mask.every(i => beside(i).every(j => mask.includes(j) || flat[j] !== type)), 'no rune of the type beside the shape');
  let total = 0;
  for (let batch = first; batch.length; batch = groups(flat)) {
    total += batch.length;
    batch.flat().forEach(i => { flat[i] = null; });
    for (let x = 0; x < W; x++) { const column = [4, 3, 2, 1, 0].map(y => flat[y * W + x]).filter(t => t !== null); for (let y = 4; y >= 0; y--) flat[y * W + x] = column[4 - y] ?? null; }
  }
  return { type, first: first.length, total, moves: route.length - 1, after, cleared: first.flat().sort((a, b) => a - b) };
}
const facts = p => ({ type: p.type, first: p.first, total: p.total, moves: p.moves });
const same = (plan, { types, mask }) => { const own = ownJudge(types, mask, plan.path); assert.deepEqual(facts(plan), facts(own)); return own; };

// ---- the command ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const answer = (code, text) => ({ code, text, line: name => (new RegExp(`^\\[TOS\\] ${name}[= ](.*)$`, 'm').exec(text) || [])[1], lines: text.trim().split(/\r?\n/) });
/** The real program in a process of its own, as the tools start it. */
function command(args, input) {
  const run = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), ...args], { input, maxBuffer: 1 << 24 });
  return answer(run.status, String(run.stdout) + String(run.stderr));
}
const boardFile = text => { const file = path.join(fs.mkdtempSync(path.join(SCRATCH, 'b-')), 'b.board'); fs.writeFileSync(file, text); return file; };
const boardText = types => [0, 1, 2, 3, 4].map(y => types.slice(y * W, y * W + W).map(t => LETTERS[t]).join(' ')).join('\n') + '\n';
const program = (board, ...args) => command(['--board', boardFile(typeof board === 'string' ? board : boardText(board)), '--dry', '--raw-board-log', ...args]);
const frame = name => bench.native(bench.picture(path.join(FRAMES, `${name}.png`))).buf;
const framed = (name, ...args) => command(['--spin-frame', '--dry', '--raw-board-log', ...args], frame(name));
/** The same command in this process (quicker): shape-mode.js with a board of plain runes and a printer in the place of those of autospin.js. MORE: the clock of the test (now, started). */
async function typedAt(more, types, ...args) {
  const text = [], log = console.log;
  const io = { ...more, readBoard: () => [0, 1, 2, 3, 4].map(y => types.slice(y * W, y * W + W).map(type => ({ type }))), cellLabel: c => NAMES[c.type], logBoard: (_, rows, name) => rows.forEach((row, y) => console.log(`[TOS] ${name}${y}=${row.join(',')}`)) };
  console.log = line => { text.push(line); };
  try { await shape.run(['--board', 'x', '--dry', '--raw-board-log', ...args], io); return answer(0, text.join('\n')); } finally { console.log = log; }
}
const typed = (types, ...args) => typedAt({}, types, ...args);
const SMALL = ['--search-ms=0', '--search-states=20000', '--max-moves=60'];
/** No plan: no route in any form, exit 0, and the stop has the WORD. */
function stops(run, word, pattern) {
  assert.equal(run.code, 0, run.text);
  assert.match(run.text, new RegExp(`^\\[TOS\\] ABORT=${word} .*\\(no touch sent\\)$`, 'm'));
  assert.equal((run.text.match(/ABORT=/g) || []).length, 1, 'one stop');
  if (pattern) assert.match(run.line('ABORT'), pattern);
  assert.doesNotMatch(run.text, /^\[TOS\] (?:PATH|SOLVE|DRY_RUN|SHAPE_RESULT|BOARD_AFTER_ROW\d|FIRST_WAVE_CLEARED)\b/m);
}

// ---- the option ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
test('the value of the option: the cells in any order, the type or any', () => {
  assert.deepEqual(shape.shapeOf('5,3+3,1+4,1+5,1+5,2:h'), { mask: [9, 10, 11, 17, 23], type: HEART });
  assert.deepEqual(shape.shapeOf('0,0+1,0+2,0:a'), { mask: [0, 1, 2], type: null });
  assert.deepEqual([...LETTERS].map(l => shape.shapeOf(`0,0+0,1+0,2:${l}`).type), [0, 1, 2, 3, 4, 5]);
  assert.equal(shape.shapeOf('0,0+1,0+2,0+0,1+1,1+2,1+0,2+1,2+2,2:w').mask.length, 9);
});

test('cells that are no shape are refused with the reason: the format, the number, a cell in no line of three, two groups', () => {
  const why = text => shape.shapeOf(text).why;
  for (const bad of ['', '3,1', '3,1+4,1+5,1', '3,1+4,1+5,1:', '3,1+4,1+5,1:x', '3,1+4,1+5,1:hh', '3,1;4,1;5,1:h', '6,1+4,1+5,1:h', '3,5+4,1+5,1:h', '3,1+4,1+5,1:h ', '3,1+4,1+5,1+:h', ' 3,1+4,1+5,1:h', '3,1+4,1+5,1:H', undefined]) assert.match(why(bad), /is not a shape/, String(bad));
  assert.match(why('3,1+4,1+5,1+3,1:h'), /^3,1 is marked two times/);
  assert.match(why('3,1+4,1:h'), /^2 marked cells: a shape has 3 to 9/);
  assert.match(why('0,0+1,0+2,0+3,0+4,0+5,0+0,1+1,1+2,1+3,1:h'), /^10 marked cells/);
  assert.match(why('0,0+1,0+0,1+1,1+2,1:h'), /^0,0 1,0 are in no line of three marked cells/);     // a square of four and one more
  assert.match(why('0,0+1,0+2,0+3,1:h'), /^3,1 is in no line of three marked cells/);              // a corner is not beside
  assert.match(why('4,0+5,0+0,1:h'), /^4,0 5,0 0,1 are in no line/);                               // the end of a row and the start of the next one
  assert.match(why('0,0+1,0+2,0+0,4+1,4+2,4:h'), /more than one group/);
});

test('beside the shape: each option of the frame mode that is another target or rule is refused with its name', () => {
  // the names in the list of the frame mode of autospin.js, so an option that is added there later is asked here too
  const source = fs.readFileSync(path.join(__dirname, 'autospin.js'), 'utf8'), list = source.slice(source.indexOf('// This mode has no capture fallback'), source.indexOf("throw Error('Use --turn-frame only with --dry"));
  const names = new Set([...list.matchAll(/--([a-z][a-z-]+[a-z])/g)].map(m => m[1]).filter(n => n !== 'stop' && n !== 'no'));
  // two forms: --(?:one|two)= and --(?:(?:one|two)-cell|three)= (issue #207)
  for (const [, cells, one, other, two] of list.matchAll(/--\(\?:(?:\(\?:([a-z|-]+)\)(-cell)\|)?([a-z|-]+)\)(-cell)?=/g)) for (const [some, end] of [[cells, one], [other, two]]) for (const n of some?.split('|') ?? []) names.add(n + (end ?? ''));
  for (const n of ['first-runes', 'clear-all', 'shield-rule', 'l-groups', 'stop-cell', 'no-end-cell', 'enhanced-cell', 'lit-cells', 'one-touch', 'start', 'end', 'combo-policy', 'outline-ignored', 'total-combos', 'dissolve-later', 'beam', 'ladder', 'inspect-cells']) assert(names.has(n), `the list holds ${n}`);
  const accepted = [...shape.FLAGS, ...shape.VALUES].map(n => n.slice(2));
  const others = [...names].filter(n => !accepted.includes(n) && n !== 'cell');
  assert(others.length >= 28, others.join(' '));
  for (const name of others) for (const text of [`--${name}=1`, `--${name}`]) assert.deepEqual(shape.parse(['--spin-frame', '--dry', '--shape-cells=x', text]).refused, [text]);
  for (const text of ['--puzzle=auto', '--convert', '--rearrange', '--touch-route', '--workers=4', '--sealed=0', '--ignore-shield', '--legacy-live', '--min-total-combos=5', '--no-such-option', 'word']) assert.deepEqual(shape.parse(['--dry', text]).refused, [text]);
  assert.deepEqual(shape.parse(['--start', '0,1', '--clear-all', 'w', '--dry']).refused, ['--start 0,1', '--clear-all w']);
  assert.deepEqual(['--first-combos=4', '--first-combos=max', '--first-combos=11+', '--first-combos=0+', '--first-combos'].flatMap(o => shape.parse([o]).refused).length, 5, 'only a floor N+');
  assert.deepEqual(shape.parse(['--max-moves=30', '--max-moves=40']).refused, ['--max-moves=40'], 'an option two times');
  assert.deepEqual(shape.parse(['--spin-frame', '--board=x']).refused, ['--board with a frame']);
  assert.deepEqual(shape.parse(['--board=x', '--mark-cells=0,0:w']).refused, ['--mark-cells without a frame']);
  assert.deepEqual(shape.parse(['--spin-frame', '--dry', '--raw-board-log', '--no-final', '--work-log', '--mark-cells=0,0:w', '--max-moves=120', '--first-combos=4+', '--search-ms=2000', '--search-states=9']).refused, []);
});

// ---- counting ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
test('counting: too few runes, no room for the others, the most combos', () => {
  const by = shape.byCount(L.types, L.mask);
  assert.deepEqual(by.map(c => c.have), [6, 6, 5, 5, 4, 4]);
  assert.deepEqual(by.map(c => c.why), [null, null, null, null, 'the shape needs 5 Dark, the board has 4', 'the shape needs 5 Heart, the board has 4']);
  assert.deepEqual(by.slice(0, 4).map(c => c.most), [1 + 0 + 2 + 1 + 1 + 1 + 1, 7, 8, 8]);
  const column = maskOf('3,0;3,1;3,2;3,3;3,4');                                                    // 10 cells beside it, 15 others
  assert.equal(shape.byCount([...Array(20).fill(HEART), ...Array(10).fill(WATER)], column)[HEART].why, null);
  assert.equal(shape.byCount([...Array(21).fill(HEART), ...Array(9).fill(WATER)], column)[HEART].why, '16 Heart are left over, and only 15 cells are neither in the shape nor beside it');
});

test('any: most runes inside the shape first, then the fewest beside it, Heart last also when all its runes are inside', () => {
  const mask = maskOf('0,0;1,0;2,0'), types = typesOf('hhhwwl wwlggd ggdffl ffl dd wlgf hhl'.replace(/ /g, ''));
  assert.deepEqual(shape.anyOrder(types, mask, [WATER, FIRE, HEART]), [FIRE, WATER, HEART], 'no Water and no Fire inside; two Water beside');
  assert.deepEqual(shape.anyOrder(typesOf('wfh lgd fhw dlg hwf gld fwh lgd wfh dgl'.replace(/ /g, '')), mask, [HEART, FIRE, WATER]).at(-1), HEART);
});

// ---- the search ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const go = (b, options) => { const plans = []; const r = shape.search(b.types, b.mask, { candidates: [b.type], maxMoves: 120, budget: 60000, onPlan: (plan, by) => plans.push({ ...plan, ...by }), ...options }); return { ...r, plans }; };

test('the shape alone comes first, then more combos: each plan holds by an own replay and has more combos than the one before', () => {
  for (const [b, moves] of [[L, 20], [T, 21]]) {
    const r = go(b);
    assert.deepEqual([r.plans[0].floor, r.plans[0].beam, r.plans[0].moves], [1, shape.TARGETED, moves], 'the shape alone, targeted: the length that the ladder of puzzle-mode.js finds too');
    assert.deepEqual(r.alone.path, r.plans[0].path);
    assert(r.plans.length >= 2, `${r.plans.length} plans`);
    r.plans.forEach((plan, i) => { same(plan, b); assert.equal(plan.type, b.type); if (i) assert(plan.first > r.plans[i - 1].first && plan.first >= plan.floor && plan.states > r.plans[i - 1].states); });
    assert.deepEqual(r.best.path, r.plans.at(-1).path);
  }
});

test('the plan does not depend on the machine: another clock, the same plan; a budget is never passed, and a small one is the beginning of a big one', () => {
  const clocks = [() => 0, (n => () => (n += 7))(0), (n => () => (n += Math.floor(n / 3) + 1))(1)];
  const runs = clocks.map(now => go(L, { budget: 40000, now }));
  runs.forEach(r => { assert.deepEqual(r.plans, runs[0].plans); assert.deepEqual([r.states, r.over], [40000, 'states']); });
  const big = go(L, { budget: 70000 }), text = r => r.plans.map(p => `${p.states} ${cellsText(p.path.map(q => q.y * W + q.x))}`);
  assert.deepEqual(text(big).slice(0, runs[0].plans.length), text(runs[0]));
  assert(big.plans.every(p => p.states <= 70000) && big.states <= 70000);
  assert.deepEqual([go(L, { budget: 500 }).alone, go(L, { budget: 500 }).best], [null, null], '500 states: no plan, and none is made up');
});

test('the same plan on every machine: two routes that Windows on x64 and macOS on arm64 both give (work order 163), 60,000 states', () => {
  const text = path => path.map(p => `${p.x}${p.y}`).join(' ');
  assert.equal(text(go(L).best.path), '12 02 01 11 21 31 30 40 50 51 41 31 32 33 43 42 52 51 41 31 32 42 43 44 54 53');
  assert.equal(text(go(T).best.path), '02 12 22 21 20 10 11 21 31 30 20 10 11 12 13 23 22 32 31 41 40 50 51 52 42 32 33 23 22 32');
});

test('the time limit can only cut: the plan is one that the search without the limit passes, and the answer says that the time cut it', () => {
  const whole = go(L, { budget: 40000 });
  for (const after of [3000, 15000, 30000]) {   // a clock that gives one more millisecond for each look: the limit falls after about AFTER states
    let n = 0;
    const cut = go(L, { budget: 40000, limitMs: after, now: () => n++ });
    assert.equal(cut.over, 'time');
    assert(cut.states < 40000);
    assert.deepEqual(cut.plans, whole.plans.slice(0, cut.plans.length));
    assert.deepEqual(cut.best?.path, whole.plans.filter(p => p.states <= cut.states).at(-1)?.path);
  }
  assert.equal(go(L, { budget: 20000, limitMs: 1e9 }).over, 'states');
});

test('the shape alone has one combo and no rung has three: then two are looked for, with the states that are left (issue #155, L5)', () => {
  for (const [rows, cells, type, needed] of [['wgdlld/llhllh/ghgfdh/flhldg/lhhghf', '1,1;2,1;3,1;1,2;1,3;1,4', LIGHT, 63249], ['gwwffd/lflhhd/gghhhw/dllfhf/hlwdhg', '2,0;3,0;4,0;3,1;3,2;3,3', HEART, 63569]]) {
    const types = typesOf(rows.replace(/\//g, '')), mask = maskOf(cells), look = budget => shape.search(types, mask, { candidates: [type], maxMoves: 18, passes: [[shape.MIXED]], budget, now: () => 0 });
    const found = look(400000);
    assert.deepEqual([found.alone.first, found.best.first, found.over, found.all], [1, 2, null, false], rows);
    assert.deepEqual(shape.faults(types, mask, found.best, { type, demand: 2, maxMoves: 18 }), []);
    assert(found.states > needed);
    const before = look(needed + 1);   // the rungs for three combos use this budget: nothing is left, and the plan is the shape alone, as before
    assert.deepEqual([before.best.first, before.best.path], [1, found.alone.path]);
  }
});

test('the demand: a plan has at least so many combos in the first batch, or there is no plan; the shape alone is told', () => {
  const r = go(T, { demand: 4, budget: 60000 });
  assert(r.best.first >= 4);
  assert.equal(r.plans[1].floor, 4, 'the demand at once, no floor below it');
  const none = go(T, { demand: 6, budget: 20000 });
  assert.deepEqual([none.best, none.alone.moves], [null, 21]);
  assert.deepEqual(go(T, { demand: 1, budget: 60000 }).plans.map(p => p.floor).slice(0, 2), [1, 3], 'without a demand: 3+ after the shape alone');
});

test('the route limit cuts each rung', () => {
  const r = go(L, { maxMoves: 23 });
  assert(r.plans.length && r.plans.every(p => p.moves <= 23));
  assert.equal(go(L, { maxMoves: 10 }).alone, null);
});

test('the second pass: when the mixed beam has tried each rung, the targeted and the scored beam use the rest of the budget, and the plans of the first pass stay the first ones', () => {
  const one = go(L, { maxMoves: 22, budget: 400000, passes: [[shape.MIXED]] }), both = go(L, { maxMoves: 22, budget: 400000 });
  assert.deepEqual([one.over, one.all], [null, false], 'the first pass ends before the budget');
  assert(both.states > one.states * 1.5, `${one.states} and ${both.states} states`);
  const pass = one.plans.filter(p => p.floor !== 2);   // (issue #155, L5: the look for two combos comes after the last pass)
  assert.deepEqual(both.plans.slice(0, pass.length), pass);
  assert.deepEqual(shape.PASSES, [[shape.MIXED], [shape.TARGETED, shape.SCORED]]);
});

test('no floor above what the runes allow is searched: the search ends before its budget when the count is reached', () => {
  const types = typesOf('wwfhhh ggwlll ddfggf hlwdlh fdwgfd'.replace(/ /g, '')), mask = maskOf('0,0;1,0;2,0');
  const r = shape.search(types, mask, { candidates: [WATER], maxMoves: 60, budget: 400000 });
  const most = shape.byCount(types, mask)[WATER].most;
  assert(r.best && r.best.first <= most);
  if (r.best.first === most) assert.deepEqual([r.over, r.all], [null, true]);
});

test('the quick count of the groups is the count of BoardSimulator, on boards of 1 to 6 types', () => {
  let s = 163;
  const random = () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; };
  const seen = new Set();
  for (let k = 0; k < 6000; k++) {
    const kinds = 1 + k % 6, flat = Array.from({ length: 30 }, () => Math.floor(random() * kinds)), board = new Board(W, H);
    board.fromArray([0, 1, 2, 3, 4].map(y => flat.slice(y * W, y * W + W)));
    const groupsThere = BoardSimulator.findComboGroups(board).length;
    assert.equal(comboCount(flat), groupsThere, flat.join(''));
    seen.add(groupsThere);
  }
  assert(seen.size >= 5);
});

test('the searches that were there before get the same score: true and false of searchType, and a number only for the mixed beam', () => {
  const run = (targeted, floor) => { const end = { n: 0, valueOf() { return ++this.n >= 9000 ? -Infinity : Infinity; } }; return searchType(T.types, T.mask, new Set(T.mask), maskBoundary(new Set(T.mask)), DARK, floor, 30, 300, targeted, end, end)?.path ?? null; };
  assert.deepEqual(run(0, 1), run(true, 1), '0 points for a combo is the targeted beam');
  assert.notDeepEqual(run(true, 2), run(false, 2), 'the two beams are two beams');
});

// ---- the proof ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
test('the check of the result: a right plan has no fault, and each fault is named', () => {
  const good = go(T, { budget: 30000 }).best, ask = { type: DARK, demand: 1, maxMoves: 120 }, look = (plan, more = {}, mask = T.mask) => shape.faults(T.types, mask, { ...good, ...plan }, { ...ask, ...more }).join('; ');
  assert.equal(look({}), '');
  assert.equal(look({}, { type: null }), '');
  assert.match(look({}, {}, maskOf('2,0;3,0;4,0')), /no group of the first batch is exactly the marked cells/, 'three of the five cells');
  assert.match(look({}, {}, T.mask.map(i => i + 6)), /no group of the first batch is exactly the marked cells/, 'the shape one row lower');
  assert.match(look({ type: FIRE }), /the type is Fire, Dark was asked; no group/);
  assert.match(look({}, { type: LIGHT }), /the type is Dark, Light was asked/);
  assert.match(look({}, { demand: good.first + 1 }), /combos in the first batch, \d\+ was asked.*verifyPuzzle does not confirm/);
  assert.match(look({}, { maxMoves: good.moves - 1 }), /the route has \d+ moves, the limit is/);
  assert.match(look({ first: good.first + 1 }), /the plan says/);
  assert.match(look({ total: good.total + 1 }), /the plan says/);
  assert.match(look({ path: good.path.slice(0, -1) }), /no group|the plan says/);
  for (const path of [[], [good.path[0]], null, [good.path[0], good.path[2]], [{ x: 0, y: 0 }, { x: -1, y: 0 }], good.path.map((p, i) => (i === 3 ? { x: p.x, y: 9 } : p))]) assert.match(look({ path }), /no walk from cell to cell/);
});

test('the check of the result: a rune of the type beside the shape is a fault, also when the shape clears as one group', () => {
  const types = typesOf('fgdwgf hhlwwh hhfddg wwfhgf ldhgfh'.replace(/ /g, '')), mask = maskOf('0,1;1,1;2,1;1,2;1,3');   // story-1217: the upright Heart T of 2026-12-17, 16:37
  const route = bench.pathOf('3,3 2,3 2,4 1,4 1,3 2,3 2,2 2,1');
  const plan = { path: route, type: HEART, ...(({ sim }) => ({ first: sim.firstCombos, total: sim.totalCombos }))(shape.play(types, route)), moves: route.length - 1 };
  assert.match(shape.faults(types, mask, plan, { type: HEART, demand: 1, maxMoves: 30 }).join('; '), /^a rune of the type lies beside the shape: 0,2; verifyPuzzle does not confirm the plan$/);
});

test('a plan that fails its check is a stop and no plan', async () => {
  const bad = [{ x: 0, y: 0 }, { x: 1, y: 0 }], log = console.log, lines = [];
  const io = { readBoard: () => [0, 1, 2, 3, 4].map(y => T.types.slice(y * W, y * W + W).map(type => ({ type }))), cellLabel: c => NAMES[c.type], logBoard() {},
    search: () => ({ alone: null, best: { type: DARK, first: 1, total: 1, moves: 1, path: bad }, states: 1, ms: 0, over: null, all: false }) };
  console.log = text => lines.push(text);
  try { await shape.run(['--board', 'x', '--dry', optionOf(T, 'd')], io); } finally { console.log = log; }
  assert.match(lines.at(-1), /^\[TOS\] ABORT=shape-replay the plan failed its own replay: no group .*\(no touch sent\)$/);
  assert(!lines.some(l => /PATH=|DRY_RUN|SHAPE_RESULT|SOLVE/.test(l)));
});

// ---- the lines of a plan ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
/** What the tools read of a plan log, from the log alone: the board, the route and the named type give the shape, and each line says the same. */
function readPlan(run, mask) {
  assert.equal(run.code, 0, run.text);
  assert.equal(run.lines.at(-1), '[TOS] DRY_RUN=1 (no touch sent)');
  assert.doesNotMatch(run.text, /MISS|ABORT|WARNING|SETTLE_|did not settle|UNKNOWN_CELLS|INFEASIBLE|NOT_FOUND/i, 'the words that turn.py and drag.py refuse');
  assert.equal((run.text.match(/\bpath=/gi) || []).length, 1, 'one route for drag.py');
  run.lines.filter(l => /\b\w+_RESULT\b/.test(l)).forEach(l => assert.match(l, /(?:=|\s)ok\s*$/));
  const rows = name => [0, 1, 2, 3, 4].flatMap(y => run.line(`${name}${y}`).split(',').map(n => NAMES.indexOf(n)));
  const types = rows('BOARD_ROW'), route = run.line('PATH').split(' ').map(c => { const [x, y] = c.split(',').map(Number); return { x, y }; }), own = ownJudge(types, mask, route);
  assert.deepEqual(rows('BOARD_AFTER_ROW'), own.after);
  assert.deepEqual(run.line('FIRST_WAVE_CLEARED').split(' ').map(c => +c[2] * W + +c[0]).sort((a, b) => a - b), own.cleared);
  const solve = /^\[TOS\] SOLVE ms=\d+ .* moves=(\d+) first=(\d+) firstAttr=(\d+) firstRunes=(\d+) combos=(\d+) /m.exec(run.text);
  assert.deepEqual(solve.slice(1).map(Number), [own.moves, own.first, groups(own.after).filter(g => own.after[g[0]] !== HEART).length, own.cleared.length, own.total]);
  assert.equal(run.line('SHAPE_TYPE').split(' ')[0], NAMES[own.type]);
  assert.equal(run.line('SHAPE_RESULT'), `${NAMES[own.type]}@${mask.map(i => `${i % W},${Math.floor(i / W)}`).join('+')} first=${own.first} combos=${own.total} ok`);
  return own;
}

test('a typed board: the lines that the tools read, and they say what the route does; the same plan in this process', async () => {
  const run = program(L.types, optionOf(L, 'w'), '--work-log', ...SMALL), own = readPlan(run, L.mask);
  assert.equal(own.type, WATER);
  assert.match(run.line('SHAPE_TARGET'), /^3,1\+4,1\+5,1\+5,2\+5,3 type=Water first_combos=1\+ /);
  assert.match(run.line('SHAPE_BORDER'), /^typed /);
  assert.equal(run.line('SHAPE_TYPES'), undefined, 'one type was asked');
  assert.match(run.line('SHAPE_WORK'), /^states=20000 of 20000 ms=\d+ stopped_by=states /);
  assert.match(run.text, /^\[TOS\] MAX_MOVES=60 /m);
  assert.match(run.line('SEARCH_WORK'), /^states=20000 of 20000$/);
  const inside = await typed(L.types, optionOf(L, 'w'), ...SMALL);
  readPlan(inside, L.mask);
  assert.equal(inside.line('PATH'), run.line('PATH'));
});

test('any: the log names the type, the order with Heart last, and the types that counting rules out', async () => {
  const run = await typed(T.types, optionOf(T, 'a'), '--search-states=40000', '--search-ms=0', '--max-moves=60'), own = readPlan(run, T.mask);
  assert.match(run.line('SHAPE_TARGET'), /type=any/);
  assert.match(run.line('SHAPE_TYPES'), /^Fire,Water,Dark,Light |^(?:\w+,){3}\w+ .*not possible by count: Wood 3, Heart 3\)$/);
  assert.match(run.line('SHAPE_TYPE'), new RegExp(`^${NAMES[own.type]} asked=any$`));
});

test('the time limit (review 163, M1): 10 s for the fast search and 18 s for the default one, from the start of the program; the best plan so far is the answer; --search-ms=0 has no limit', async () => {
  // A clock of the test: half a millisecond more at each look, and the search looks one time for each state. So 10 s are 20,000 states, long before the budget ends.
  const from = start => { let t = start; return { started: 0, now: () => (t += 0.5) }; }, ask = (start, ...options) => typedAt(from(start), L.types, optionOf(L, 'w'), '--max-moves=60', ...options);
  const whole = go(L, { maxMoves: 60, budget: 40000 }), text = path => path.map(p => `${p.x},${p.y}`).join(' ');
  for (const [options, budget, limit] of [[['--search-ms=2000'], 200000, 10000], [[], 800000, 18000], [['--search-ms=60000'], 6000000, 18000]]) {
    const run = await ask(0, ...options), work = /^states=(\d+) of (\d+) ms=(\d+) stopped_by=time \(the time limit of (\d+) ms from the start of the program cut the search: /.exec(run.line('SHAPE_WORK'));
    assert(work, run.line('SHAPE_WORK'));
    const [states, of, ms, said] = work.slice(1).map(Number);
    assert.deepEqual([of, said], [budget, limit]);
    assert(Math.abs(states - limit / 0.5) < 5 && Math.abs(ms - limit) < 5, run.line('SHAPE_WORK'));
    assert.equal(run.line('PATH'), text(whole.plans.filter(p => p.states <= states).at(-1).path), 'the plan that the search had at that moment');
    readPlan(run, L.mask);
  }
  const late = await ask(6000, '--search-ms=2000');   // the program runs since 6 s when the search begins (a slow reading of the frame): 4 s are left, too few for the shape alone
  stops(late, 'shape-not-found', /was found in (?:79|80)\d\d states, stopped_by=time after 10000 ms: NOT a proof that none exists/);
  assert.match((await ask(1e9, '--search-ms=0', '--search-states=20000')).line('SHAPE_WORK'), /^states=20000 of 20000 ms=\d+ stopped_by=states /);
});

test('autospin.js hands the start of the program to the search: a program that runs since 1000 s when the board is read has no time left', () => {
  const file = path.join(SCRATCH, 'late-clock.js');   // the first look at the clock is the one of autospin.js at its start
  fs.writeFileSync(file, 'let looks = 0; globalThis.performance = { now: () => (looks++ ? 1e6 : 0) };\n');
  const run = spawnSync(process.execPath, ['-r', file, path.join(__dirname, 'autospin.js'), '--board', boardFile(boardText(L.types)), '--dry', '--raw-board-log', optionOf(L, 'w'), '--search-ms=2000'], { encoding: 'utf8' });
  assert.match(run.stdout, /^\[TOS\] SHAPE_WORK states=1 of 200000 ms=0 stopped_by=time /m, run.stdout + run.stderr);
});

test('the budget: --search-ms gives the states and a time limit, --search-states gives the number itself', async () => {
  assert.match((await typed(L.types, optionOf(L, 'w'), '--search-ms=60', '--max-moves=60')).line('SHAPE_WORK'), /^states=\d+ of 6000 /);
  const no = await typed(L.types, optionOf(L, 'w'), '--search-ms=20', '--max-moves=60');   // 2,000 states: too few for the shape
  stops(no, 'shape-not-found', /no route of at most 60 moves that makes the shape was found in \d+ states.*: NOT a proof that none exists/);
  assert.match(no.line('SHAPE_WORK'), /^states=\d+ of 2000 /);
});

// ---- the stops ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
test('stop shape-with-rule and shape-cells: before any reading, by name', async () => {
  stops(program(L.types, optionOf(L, 'w'), '--first-wave-no=f', '--combo-policy=auto'), 'shape-with-rule', /^shape-with-rule --first-wave-no=f --combo-policy=auto cannot be combined with --shape-cells/);
  stops(await typed(L.types, optionOf(L, 'w'), '--start', '0,0'), 'shape-with-rule', /--start 0,0 cannot/);
  stops(await typed(L.types, '--shape-cells=0,0+1,0+0,1+1,1+2,1:w'), 'shape-cells', /0,0 1,0 are in no line/);
  stops(await typed(L.types, '--shape-cells', '0,0+1,0+2,0'), 'shape-cells', /is not a shape/);
  stops(program(L.types, '--Shape_Cells=3,1+4,1+5,1:w'), 'shape-cells', /is not a shape/);   // a wrong spelling never becomes an ordinary plan
  for (const option of ['--shape=3,1+4,1+5,1:w', '--shape-cell=3,1+4,1+5,1:w']) stops(await typed(L.types, option), 'shape-cells', /is not a shape/);
  stops(await typed(L.types, optionOf(L, 'w'), optionOf(L, 'f')), 'shape-cells', /2 shapes: one shape at a time/);
});

test('stop shape-count: too few runes, and a demand that the runes cannot give; the words say what the proof covers', async () => {
  const few = await typed(L.types, optionOf(L, 'h'), ...SMALL);
  stops(few, 'shape-count', /^shape-count the shape needs 5 Heart, the board has 4 \(a proof by counting under the rule of the planner/);
  assert.equal(few.line('SHAPE_WORK'), undefined, 'no search');
  stops(await typed(L.types, optionOf(L, 'w'), '--first-combos=8+', ...SMALL), 'shape-count', /Water: at most 7 combos in the first batch with this shape, 8\+ was asked/);
  const most = await typed(L.types, optionOf(L, 'w'), '--first-combos=7+', '--search-ms=0', '--search-states=2000');   // review 163, L1: exactly what the runes allow is no proof: the search looks
  stops(most, 'shape-not-found', /with 7\+ combos in the first batch was found in 2000 states.*NOT a proof/);
  assert.match(most.line('SHAPE_WORK'), /^states=2000 of 2000 /);
  stops(await typed(typesOf('wfg ldh wfg ldh wfg ldh wfg ldh wfg ldh wfg ldh'.replace(/ /g, '').slice(0, 30)), '--shape-cells=0,0+1,0+2,0+3,0+4,0+5,0:a', ...SMALL), 'shape-count', /needs 6 Water, the board has 5; .*needs 6 Heart, the board has 5/);
});

test('stop shape-unread: a typed cell that is no plain rune, each one named', () => {
  const marks = ['*', '!', 'x', '^', '#', '+', 's'], rows = boardText(L.types).split('\n');   // each mark of a board file, on the first seven cells
  rows[0] = rows[0].split(' ').map((t, i) => t + marks[i]).join(' '); rows[1] = rows[1].replace(/^h/, `h${marks[6]}`);
  stops(program(rows.join('\n'), optionOf(L, 'w')), 'shape-unread', /^shape-unread 0,0:Dark\* 1,0:Heart\? 2,0:Heart\? 3,0:Water\^ 4,0:Light# 5,0:Dark\+ 0,1:Heart\?: /);
});

test('stop shape-not-found: a search that ends without a plan is no proof, and a demand is never lowered', async () => {
  stops(await typed(L.types, optionOf(L, 'w'), '--max-moves=10', '--search-ms=0', '--search-states=30000'), 'shape-not-found', /NOT a proof that none exists/);
  const run = await typed(L.types, optionOf(L, 'w'), '--first-combos=6+', ...SMALL);
  stops(run, 'shape-not-found', /that makes the shape with 6\+ combos in the first batch was found in 20000 states \(the shape was found with \d\): NOT a proof/);
});

test('without --dry, without a board, or with a number that is none: an error, no plan', async () => {
  const live = command(['--spin-frame', optionOf(L, 'w')], '');
  assert.deepEqual([live.code, live.text.trim()], [1, '[TOS] ERROR=--shape-cells runs only with --dry: spin.sh or turn.py send a route, this program does not (no touch sent)']);
  await assert.rejects(shape.run(['--dry', optionOf(L, 'w')], {}), /there is no live capture \(no touch sent\)$/);
  for (const bad of ['--max-moves=0', '--max-moves=x', '--search-ms=2s', '--search-ms=-1', '--search-states=0', '--search-states=1e5']) await assert.rejects(typed(L.types, optionOf(L, 'w'), bad), /must be a whole number, \d or more \(no touch sent\)$/, bad);
});

// ---- the frame ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const B3W2 = { mask: maskOf('1,1;2,1;3,1;1,2;1,3;1,4') };   // the silver border that the reader sees whole
test('a frame with the border round the marked cells: the board of the reader, and the plan makes the shape', () => {
  const run = framed('b3w2', optionOf(B3W2, 'l'), '--no-final', ...SMALL), own = readPlan(run, B3W2.mask);
  assert.equal(own.type, LIGHT);
  assert.equal(run.line('OUTLINE_SEEN'), `complete cells=${B3W2.mask.join(',')}`);
  assert.match(run.line('SHAPE_BORDER'), /^same /);
  const recorded = typesOf(fs.readFileSync(path.join(FRAMES, 'b3w2.board'), 'utf8'));
  assert.deepEqual([0, 1, 2, 3, 4].flatMap(y => run.line(`BOARD_ROW${y}`).split(',').map(n => NAMES.indexOf(n))), recorded);
});

test('stop shape-differs: a complete border round other cells than the marked ones', () => {
  const run = framed('b3w2', '--shape-cells=1,1+2,1+3,1+3,2+3,3+3,4:a', ...SMALL);
  stops(run, 'shape-differs', /^shape-differs the border on the frame is round 1,1\+2,1\+3,1\+1,2\+1,3\+1,4, the marked cells are 1,1\+2,1\+3,1\+3,2\+3,3\+3,4 /);
  stops(framed('b3w2', '--shape-cells=1,1+2,1+3,1:a', ...SMALL), 'shape-differs');
});

test('stop shape-unread on a frame, and the same frame with the correction of the tools gives a plan', () => {
  const cross = '--shape-cells=3,2+1,3+2,3+3,3+3,4:g';
  const run = framed('b10w1', cross, ...SMALL);
  stops(run, 'shape-unread', /^shape-unread 3,2:Badge\?Heart\/Light: /);
  assert.match(run.line('OUTLINE_SEEN'), /^uncertain/);
  const fixed = framed('b10w1', cross, '--mark-cells=3,2:h', ...SMALL);
  assert.equal(readPlan(fixed, maskOf('3,2;1,3;2,3;3,3;3,4')).type, WOOD);
  assert.match(fixed.line('SHAPE_BORDER'), /^uncertain /);
  assert.match(fixed.line('MARK_CELLS'), /^3,2:h /);
  assert.equal(fixed.line('BOARD_ROW2').split(',')[3], 'Heart');
  stops(framed('b10w1', cross, '--mark-cells=3,2:h@', ...SMALL), 'shape-unread', /^shape-unread 3,2:Heart\+: /);
});

test('without the option nothing of this file is loaded, and the border stops the frame as before', () => {
  const run = framed('b3w2', '--max-moves=30');
  assert.equal(run.text.trim(), `[TOS] ABORT=puzzle_outline cells=${B3W2.mask.join(',')}`);
  const source = fs.readFileSync(path.join(__dirname, 'autospin.js'), 'utf8');
  assert.equal((source.match(/require\('\.\/shape-mode'\)/g) || []).length, 1);
  assert.match(source, /if \(args\.some\(a => \/\^--shape\(\?!-groups=\)\/i\.test\(a\)\)\) return require\('\.\/shape-mode'\)\.run\(/);   // (--shape-groups=T,2 is a target of mech-mode.js, work order 177)
});

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log(`PASS ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error && error.stack || error}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} FAILED` : `All ${tests.length} tests of the shape target passed`);
  process.exitCode = failed ? 1 : 0;
})();
