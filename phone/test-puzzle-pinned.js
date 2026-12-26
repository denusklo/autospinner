'use strict';
// Work order 131 (issue #4): a shape together with the start and end cells of 起結有序 (GO and END) on a TYPED board:
// phone/puzzle-route.js (planPinned, verifyPinned, pinnedFeasibility) and the options --board --start --end of phone/puzzle-mode.js.
// The searches run on the work clock of work order 60 (a time budget is a fixed amount of work: the same result on any machine, no wall-clock assertion).
// The one recorded board with both marks and a shape is a typed fixture (phone/fixtures/puzzle-route/relic-bar2-goend.json); no test needs a recording.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { BoardSimulator, Board } = require('../algorithm.js');
const route = require('./puzzle-route');
const { planPuzzle, verifyPuzzle, planPinned, verifyPinned, pinnedFeasibility } = route;
let search = planPinned;   // the search that puzzle-mode.js gets: a test puts another one in its place (the last check of the mode)
route.planPinned = (...args) => search(...args);
const { runPuzzle } = require('./puzzle-mode');
const { withWorkClock } = require('./work-clock');

const W = 6, H = 5;
const LETTERS = 'wfgldh';
const typesOf = rows => rows.flatMap(r => r.split(' ').map(c => LETTERS.indexOf(c)));
const cell = text => { const [x, y] = text.split(',').map(Number); return { x, y }; };
const maskOf = text => text.split(';').map(s => cell(s).y * W + cell(s).x).sort((a, b) => a - b);
const relic = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'puzzle-route', 'relic-bar2-goend.json'), 'utf8'));
const relicTypes = typesOf(relic.rows), relicMask = maskOf(relic.mask);

// An own check of a plan (no code of puzzle-route.js or algorithm.js): play the route swap by swap, then: the route starts and ends on the pins, every step is
// orthogonal, the shape cells hold one colour, no cell beside the shape holds it, and every shape cell is in a line of three inside the shape.
function ownCheck(types, mask, route, start, end) {
  const flat = types.slice();
  assert.deepEqual(route[0], start, 'the route starts on the start cell');
  assert.deepEqual(route[route.length - 1], end, 'the route ends on the end cell');
  for (let i = 1; i < route.length; i++) {
    assert.equal(Math.abs(route[i].x - route[i - 1].x) + Math.abs(route[i].y - route[i - 1].y), 1, `step ${i} is orthogonal`);
    const a = route[i - 1].y * W + route[i - 1].x, b = route[i].y * W + route[i].x;
    [flat[a], flat[b]] = [flat[b], flat[a]];
  }
  const colour = flat[mask[0]], inMask = new Set(mask);
  for (const i of mask) assert.equal(flat[i], colour, 'one colour in the shape');
  for (const i of mask) {
    const x = i % W, y = Math.floor(i / W);
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const nx = x + dx, ny = y + dy;
      if (nx < 0 || nx >= W || ny < 0 || ny >= H || inMask.has(ny * W + nx)) continue;
      assert.notEqual(flat[ny * W + nx], colour, `no rune of the shape colour beside the shape (${nx},${ny})`);
    }
    const line = (dx, dy) => [-2, -1, 0].some(o => [0, 1, 2].every(k => { const cx = x + (o + k) * dx, cy = y + (o + k) * dy; return cx >= 0 && cx < W && cy >= 0 && cy < H && inMask.has(cy * W + cx); }));
    assert(line(1, 0) || line(0, 1), `shape cell ${x},${y} is in a line of three of the shape`);
  }
  return flat;
}

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const quiet = async fn => { const logs = [], real = console.log; console.log = (...a) => logs.push(a.join(' ')); try { return { result: await fn(), logs }; } catch (error) { return { error, logs }; } finally { console.log = real; } };
const io = { capture() { throw Error('a typed board never captures'); }, types() { throw Error('a typed board never reads cells'); }, board: () => relicTypes };
const pinArgs = (extra = []) => ['--puzzle', relic.mask, '--board', 'typed', '--start', relic.start, '--end', relic.end, '--dry', ...extra];

test('the recorded board with a shape and both marks: counting leaves three colours, and a plan runs from GO to END and makes the exact shape', async () => {
  const feasible = pinnedFeasibility(relicTypes, relicMask, { start: cell(relic.start), end: cell(relic.end) });
  assert.equal(feasible.fatal, null);
  assert.deepEqual(feasible.types, [0, 2, 5], 'Water, Wood and Heart have five or more runes; Fire, Light, Dark have four');
  assert.equal(feasible.reasons.length, 3);
  const { result, logs, error } = await quiet(() => runPuzzle(pinArgs(['--max-moves', '30', '--time-ms', '8000']), io));
  assert.equal(error, undefined, error && error.message);
  ownCheck(relicTypes, relicMask, result.path, cell(relic.start), cell(relic.end));
  assert(result.path.length - 1 <= 30);
  assert(verifyPinned(relicTypes, relicMask, result.path, { start: cell(relic.start), end: cell(relic.end) }));
  assert(logs.some(l => /^\[TOS\] PUZZLE_PIN=start:2,0 end:0,4 /.test(l)), logs.join('|'));
  assert(logs.some(l => /^\[TOS\] PUZZLE_MASK=3,0;3,1;3,2;3,3;3,4 source=manual/.test(l)));
  assert(logs.some(l => /^\[TOS\] PUZZLE_FLOOR=/.test(l)) && logs.some(l => /^\[TOS\] PUZZLE_PLAN=\w+ first=\d+ moves=\d+ path=2,0 .* 0,4$/.test(l)), logs.join('|'));
  assert(logs.some(l => l === '[TOS] DRY_RUN=1 (no touch sent)'));
});

test('negative, a proof by counting: END inside the shape and the start rune has too few runes of its colour', async () => {
  // END 3,2 is a cell of the shape (column 3). The rune that ends there is the start rune (Dark at 2,0): the shape must be Dark, the board has 4 Dark.
  const feasible = pinnedFeasibility(relicTypes, relicMask, { start: cell('2,0'), end: cell('3,2') });
  assert.deepEqual(feasible.types, []);
  assert(feasible.reasons.some(r => /^Dark: the shape needs 5, the board has 4$/.test(r)), feasible.reasons.join('|'));
  assert(feasible.reasons.some(r => /^Water: the end 3,2 is inside the shape and the rune that ends there is the start rune \(Dark\)$/.test(r)));
  assert.equal(planPinned(relicTypes, relicMask, { start: cell('2,0'), end: cell('3,2'), timeLimitMs: 2000 }), null, 'no search result either');
  const { error, logs } = await quiet(() => runPuzzle(['--puzzle', relic.mask, '--board', 'typed', '--start', '2,0', '--end', '3,2', '--dry'], io));
  assert(error && /^Cannot plan the shape together with the start and end cells: .*Dark: the shape needs 5, the board has 4.*\(no touch\)$/.test(error.message), error && error.message);
  assert(logs.some(l => /^\[TOS\] PUZZLE_CANNOT=by-count .*\(a proof by counting: no search can change it\)$/.test(l)), logs.join('|'));
  assert(!logs.some(l => /ESCALATE|PUZZLE_PLAN|DRY_RUN/.test(l)), 'no search ran and no plan was printed');
});

test('negative, a proof by counting: END beside the shape when only the colour of the start rune has enough runes', async () => {
  // A board where only Water can fill a row of three at 1,1 2,1 3,1 and the start rune is Water; the end 0,1 touches the shape.
  const rows = ['f g l d h f', 'w g l d h g', 'l d h f g l', 'd h f g l d', 'w w f g l d'];
  const types = typesOf(rows), mask = maskOf('1,1;2,1;3,1');
  const counts = Array(6).fill(0); for (const t of types) counts[t]++;
  assert.equal(counts[0], 3);
  const feasible = pinnedFeasibility(types, mask, { start: cell('0,1'), end: cell('0,0'), type: 0 });
  assert.deepEqual(feasible.types, [0], 'an end that is not beside the shape passes the count');
  const beside = pinnedFeasibility(types, mask, { start: cell('0,4'), end: cell('0,1'), type: 0 });
  assert.deepEqual(beside.types, []);
  assert(/^Water: the end 0,1 is beside the shape and the start rune \(Water\) ends there/.test(beside.reasons[0]), beside.reasons.join('|'));
  const { error, logs } = await quiet(() => runPuzzle(['--puzzle', '1,1;2,1;3,1', '--puzzle-type', 'water', '--board', 'typed', '--start', '0,4', '--end', '0,1', '--dry'], { ...io, board: () => types }));
  assert(error && /^Cannot plan the shape together with the start and end cells: Water: the end 0,1 is beside the shape/.test(error.message), error && error.message);
  assert(logs.some(l => /^\[TOS\] PUZZLE_CANNOT=by-count .*\(a proof by counting under the rule of this planner: no rune of the shape colour lies beside the shape\./.test(l)), logs.join('|'));
});

test('issue #114: that rule is the planner\'s own: a route exists that the text of the game allows, and the words say so', async () => {
  // Review 131, L4 (0 Water, 1 Fire): a Fire rune beside the shape that stands in no line of three does not dissolve, and the first batch is exactly the shape.
  const types = [...'000100001000101100001100000000'].map(Number), mask = maskOf('2,2;3,2;4,2'), flat = types.slice();
  const cells = '3,2 2,2 2,1 3,1 4,1 4,2 3,2 2,2 2,3'.split(' ').map(cell);
  for (let i = 1; i < cells.length; i++) { const a = cells[i - 1].y * W + cells[i - 1].x, b = cells[i].y * W + cells[i].x; [flat[a], flat[b]] = [flat[b], flat[a]]; }
  const board = new Board(W, H);
  board.fromArray(Array.from({ length: H }, (_, y) => flat.slice(y * W, y * W + W)));
  const fire = BoardSimulator.findComboGroups(board).filter(g => g.type === 1).map(g => g.cells.map(([x, y]) => y * W + x).sort((a, b) => a - b));
  assert.deepEqual(fire, [mask], 'the one Fire group of the first batch is the shape');
  const feasible = pinnedFeasibility(types, mask, { start: cells[0], end: cells[8], type: 1 });
  assert.deepEqual([feasible.types, feasible.underRule], [[], true]);
  const { logs } = await quiet(() => runPuzzle(['--puzzle', '2,2;3,2;4,2', '--puzzle-type', 'fire', '--board', 'typed', '--start', '3,2', '--end', '2,3', '--dry'], { ...io, board: () => types }));
  assert(logs.some(l => /^\[TOS\] PUZZLE_CANNOT=by-count Fire: the end 2,3 is beside the shape .*under the rule of this planner.*but the text of the game does not ask for that rule\)$/.test(l)), logs.join('|'));
});

test('issue #114: the last check of the mode: a plan of the search that leaves a pin is not printed', async () => {
  const free = planPuzzle(relicTypes, relicMask, { minCombos: 1, timeLimitMs: 3000 });
  assert(free && verifyPuzzle(relicTypes, relicMask, free.path, {}), 'a route that makes the shape');
  search = () => free;
  try {
    const { error, logs } = await quiet(() => runPuzzle(pinArgs(['--first-combos', '1+']), io));
    assert(error && /no verified route within budget/.test(error.message), error ? error.message : logs.join('|'));
    assert(!logs.some(l => /PUZZLE_PLAN|DRY_RUN/.test(l)), logs.join('|'));
    const { result } = await quiet(() => runPuzzle(['--puzzle', relic.mask, '--board', 'typed', '--start', ...[free.path[0], free.path[free.path.length - 1]].flatMap((p, i) => [...(i ? ['--end'] : []), `${p.x},${p.y}`]), '--dry', '--first-combos', '1+'], io));
    assert.deepEqual(result.path, free.path, 'the same plan is good for its own two cells');
  } finally { search = planPinned; }
});

test('issue #114: the search with both marks is bounded by work: on a machine where each state takes 0.7 s it gives the same plan', async () => {
  const args = pinArgs(['--first-combos', '1+', '--max-moves', '30']), was = globalThis.performance;
  const normal = await quiet(() => runPuzzle(args, io));
  let now = 0;
  globalThis.performance = { now: () => (now += 700) };
  let slow;
  try { slow = await quiet(() => runPuzzle(args, io)); assert.equal(globalThis.performance.now(), now, 'the clock of the process is back'); } finally { globalThis.performance = was; }
  assert(normal.result && slow.result, slow.logs.join('|'));
  assert.deepEqual(slow.logs, normal.logs);
});

test('negative: the same cell for start and end, an end beyond the route limit, a shape that cannot dissolve as one group', async () => {
  assert.match(pinnedFeasibility(relicTypes, relicMask, { start: cell('2,0'), end: cell('2,0') }).fatal, /the start and the end are the same cell \(2,0\)/);
  assert.match(pinnedFeasibility(relicTypes, relicMask, { start: cell('2,0'), end: cell('0,4'), maxMoves: 5 }).fatal, /the end 0,4 is 6 moves from the start 2,0, the route limit is 5/);
  assert.match(pinnedFeasibility(relicTypes, maskOf('0,0;1,0'), { start: cell('2,0'), end: cell('0,4') }).fatal, /do not dissolve as one group/);
  const same = await quiet(() => runPuzzle(['--puzzle', relic.mask, '--board', 'typed', '--start', '2,0', '--end', '2,0', '--dry'], io));
  assert(same.error && same.logs.some(l => /^\[TOS\] PUZZLE_CANNOT=unsupported the start and the end are the same cell \(2,0\).*\(not a proof: /.test(l)), same.logs.join('|'));   // (issue #114: a loop can exist)
  const { error, logs } = await quiet(() => runPuzzle(pinArgs(['--max-moves', '5']), io));
  assert(error && /the end 0,4 is 6 moves from the start 2,0, the route limit is 5 \(no touch\)$/.test(error.message), error && error.message);
  assert(logs.some(l => /^\[TOS\] PUZZLE_CANNOT=by-count /.test(l)));
});

test('negative, no proof: a route limit that counting allows and the search cannot meet ends with PUZZLE_CANNOT=not-found in bounded work', async () => {
  const { error, logs } = await quiet(() => runPuzzle(pinArgs(['--max-moves', '8', '--time-ms', '4000']), io));
  assert(error && /^Cannot plan the shape together with the start and end cells: no verified route within budget \(no touch\)$/.test(error.message), error && error.message);
  assert(logs.some(l => /^\[TOS\] NOT_FOUND after ladder to beam=\d+ maxPath=8 /.test(l)), logs.join('|'));
  assert(logs.some(l => /^\[TOS\] PUZZLE_CANNOT=not-found no route of at most 8 moves from the start 2,0 to the end 0,4 .* inside the budget of 4000 ms = 400000 states \(NOT a proof/.test(l)), logs.join('|'));
  assert(!logs.some(l => /PUZZLE_PLAN|DRY_RUN/.test(l)), 'no plan is printed, also not a plan that breaks one of the two rules');
});

test('a plan that makes the shape but misses a pin is not accepted (verifyPinned), and the free search of the same board still finds its plan', () => {
  const free = planPuzzle(relicTypes, relicMask, { minCombos: 1, timeLimitMs: 3000 });
  assert(free && verifyPuzzle(relicTypes, relicMask, free.path, {}));
  const first = free.path[0], last = free.path[free.path.length - 1];
  assert.equal(verifyPinned(relicTypes, relicMask, free.path, { start: { x: (first.x + 1) % 6, y: first.y }, end: last }), null, 'another start cell');
  assert.equal(verifyPinned(relicTypes, relicMask, free.path, { start: first, end: { x: last.x, y: (last.y + 1) % 5 } }), null, 'another end cell');
  assert(verifyPinned(relicTypes, relicMask, free.path, { start: first, end: last }), 'its own start and end');
  assert.equal(verifyPinned(relicTypes, relicMask, free.path, { start: first }), null, 'a missing pin');
});

test('random boards: every pinned plan passes the own check; a colour that counting rules out is never the colour of a plan', () => {
  let s = 20261224; const rnd = () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; };
  const masks = ['3,0;3,1;3,2;3,3;3,4', '1,1;2,1;3,1', '1,2;2,2;3,2;3,3;3,4', '0,2;1,2;2,2;2,1;2,0', '2,3;3,3;4,3'];
  let plans = 0, byCount = 0, none = 0;
  for (let n = 0; n < 15; n++) {
    const types = Array.from({ length: 30 }, () => Math.floor(rnd() * 6));
    const mask = maskOf(masks[n % masks.length]);
    const start = { x: Math.floor(rnd() * 6), y: Math.floor(rnd() * 5) };
    let end; do { end = { x: Math.floor(rnd() * 6), y: Math.floor(rnd() * 5) }; } while (end.x === start.x && end.y === start.y);
    const feasible = pinnedFeasibility(types, mask, { start, end, maxMoves: 30 });
    const plan = planPinned(types, mask, { start, end, maxMoves: 30, beam: 700, minCombos: 1, timeLimitMs: 1500 });
    if (feasible.fatal || feasible.types.length === 0) { byCount++; assert.equal(plan, null, `board ${n}: no plan when counting rules every colour out`); continue; }
    if (!plan) { none++; continue; }
    plans++;
    const after = ownCheck(types, mask, plan.path, start, end);
    assert(feasible.types.includes(after[mask[0]]), `board ${n}: the shape colour passed the count`);
    assert.equal(after[mask[0]], plan.type);
    assert(plan.path.length - 1 <= 30);
  }
  assert(plans >= 8, `at least 8 of 15 random boards get a plan inside 30 moves (got ${plans}, ${byCount} ruled out by counting, ${none} not found)`);
});

test('options: the typed board and the two cells come together; cross and an outline without a capture are refused; the old refusal of --board alone stays', async () => {
  const rejects = async (args, pattern) => { const { error } = await quiet(() => runPuzzle(args, io)); assert(error && pattern.test(error.message), `${args.join(' ')} -> ${error && error.message}`); };
  await rejects(['--puzzle', relic.mask, '--dry', '--board', 'typed'], /^Unsupported puzzle option: --board without --start and --end/);
  await rejects(['--puzzle', relic.mask, '--dry', '--start', '2,0'], /^Unsupported puzzle option: --start without --board and --end/);
  await rejects(['--puzzle', relic.mask, '--dry', '--board', 'typed', '--end', '0,4'], /^Unsupported puzzle option: --board without --start/);
  await rejects(['--puzzle', 'cross', '--dry', '--board', 'typed', '--start', '2,0', '--end', '0,4'], /^Unsupported puzzle option: --start and --end with --puzzle cross/);
  await rejects(['--puzzle', 'auto', '--dry', '--board', 'typed', '--start', '2,0', '--end', '0,4'], /^A typed board has no outline/);
  await rejects(['--puzzle', relic.mask, '--dry', '--board', 'typed', '--start', '6,0', '--end', '0,4'], /^Invalid --start/);
  await rejects(['--puzzle', relic.mask, '--board', 'typed', '--start', '2,0', '--end', '0,4'], /requires --dry/);
});

test('the command line: the typed board file through autospin.js gives the plan lines; a token that is not a plain rune is refused', () => {
  const scratch = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'scratch-pinned-'));
  try {
    const board = path.join(scratch, 'relic.board');
    fs.writeFileSync(board, relic.rows.join('\n') + '\n');
    const run = (file, extra = []) => spawnSync(process.execPath, ['-r', path.join(__dirname, 'work-clock-preload.js'), path.join(__dirname, 'autospin.js'), '--puzzle', relic.mask, '--board', file, '--start', relic.start, '--end', relic.end, '--dry', ...extra],
      { encoding: 'utf8', env: { ...process.env, ANDROID_SERIAL: '' } });
    const flags = ['--max-moves', '30', '--first-combos', '1+', '--time-ms', '4000'];
    const a = run(board, flags), b = run(board, flags);
    assert.equal(a.status, 0, a.stdout + a.stderr);
    assert.equal(a.stdout, b.stdout, 'the same board and options give the same plan (work clock)');
    const plan = /\[TOS\] PUZZLE_PLAN=(\w+) first=(\d+) moves=(\d+) path=([0-9, ]+)/.exec(a.stdout);
    assert(plan, a.stdout);
    ownCheck(relicTypes, relicMask, plan[4].trim().split(' ').map(cell), cell(relic.start), cell(relic.end));
    assert.match(a.stdout, /\[TOS\] PUZZLE_PIN=start:2,0 end:0,4 /);
    const marked = path.join(scratch, 'marked.board');
    fs.writeFileSync(marked, relic.rows.join('\n').replace('g h d f h h', 'g h d# f h h') + '\n');
    const refused = run(marked);
    assert.equal(refused.status, 1);
    assert.match(refused.stderr, /\[TOS\] ERROR=Uncertain or modified puzzle cell 2,0 in the typed board \(plain runes only; no touch\)/);
    assert.doesNotMatch(refused.stdout, /PUZZLE_PLAN/);
  } finally {
    fs.rmSync(scratch, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
});

withWorkClock(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n     ${error && error.stack ? error.stack.split('\n').slice(0, 4).join('\n     ') : error}`); }
  }
  console.log(failed ? `FAIL ${failed} of ${tests.length}` : `PASS ${tests.length}`);
  process.exitCode = failed ? 1 : 0;
});
