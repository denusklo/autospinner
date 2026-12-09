'use strict';

const assert = require('assert');
const { Board, BoardSimulator } = require('../algorithm.js');
const { planPuzzle, verifyPuzzle, planCross } = require('./puzzle-route.js');
const darkTs = require('./fixtures/puzzle-route/dark-t.json');
const { withWorkClock } = require('./test-clock.js');   // work order 60: searches run on a work clock, not on the wall clock

const WIDTH = 6;
const MASK = [16, 22, 26, 27, 28];
const tests = [];

function test(name, operation) {
  tests.push({ name, operation });
}

function baseBoard() {
  const palette = [0, 1, 2, 4, 5];
  return Array.from({ length: 30 }, (_, index) => {
    const x = index % WIDTH;
    const y = Math.floor(index / WIDTH);
    return palette[(x + 2 * y) % palette.length];
  });
}

function exactBoard() {
  const types = baseBoard();
  for (const index of MASK) types[index] = 3;
  types[0] = types[1];
  return types;
}

function replay(types, route) {
  const board = new Board();
  board.fromArray(Array.from({ length: 5 }, (_, y) => types.slice(y * WIDTH, (y + 1) * WIDTH)));
  for (let i = 1; i < route.length; i++) {
    board.swap(route[i - 1].x, route[i - 1].y, route[i].x, route[i].y);
  }
  return board;
}

function sortedCells(group) {
  return group.cells.map(([x, y]) => y * WIDTH + x).sort((a, b) => a - b);
}

function maskBoundary(mask) {
  const selected = new Set(mask);
  const result = new Set();
  for (const index of mask) {
    const x = index % WIDTH;
    const y = Math.floor(index / WIDTH);
    const points = [[x - 1, y], [x + 1, y], [x, y - 1], [x, y + 1]];
    for (const [nextX, nextY] of points) {
      if (nextX < 0 || nextX >= 6 || nextY < 0 || nextY >= 5) continue;
      const next = nextY * WIDTH + nextX;
      if (!selected.has(next)) result.add(next);
    }
  }
  return [...result];
}

function readRecordedBoard() {
  // The Episode 8 capture is private; only the observed rune grid belongs in this regression.
  return [...'FDGDDWFLWWDWLDWLLGWLGDWLFWHLHF'].map(c => 'WFGLDH'.indexOf(c));
}

test('verify accepts an exact shield', () => {
  const result = verifyPuzzle(exactBoard(), MASK, [{ x: 0, y: 0 }, { x: 1, y: 0 }], { type: 3 });
  assert.deepStrictEqual(result, { type: 3, combos: 1 });
});

test('planner makes a nonzero drag', () => {
  const result = planPuzzle(exactBoard(), MASK, { type: 3, maxMoves: 1, beam: 20 });
  assert(result);
  assert.strictEqual(result.path.length, 2);
  assert.deepStrictEqual(verifyPuzzle(exactBoard(), MASK, result.path, { type: 3 }), {
    type: 3,
    combos: 1,
  });
});

test('verify rejects a group at the wrong location', () => {
  const types = baseBoard();
  for (const index of [0, 6, 12, 13, 14]) types[index] = 3;
  const route = [{ x: 4, y: 4 }, { x: 5, y: 4 }, { x: 4, y: 4 }];
  assert.strictEqual(verifyPuzzle(types, MASK, route, { type: 3 }), null);
});

test('verify rejects an adjacent extra cell', () => {
  const types = exactBoard();
  types[15] = 3;
  const route = [{ x: 0, y: 0 }, { x: 1, y: 0 }];
  const board = replay(types, route);
  const groups = BoardSimulator.findComboGroups(board);
  assert(groups.some(group => group.type === 3 && JSON.stringify(sortedCells(group)) === JSON.stringify(MASK)));
  assert.strictEqual(verifyPuzzle(types, MASK, route, { type: 3 }), null);
});

test('planner reports no solution for an insufficient type', () => {
  const types = baseBoard();
  types[0] = 3;
  types[1] = 3;
  assert.strictEqual(planPuzzle(types, MASK, { type: 3, maxMoves: 10, beam: 50 }), null);
});

test('verify rejects invalid input and invalid routes', () => {
  const types = exactBoard();
  assert.strictEqual(verifyPuzzle(types.slice(1), MASK, [{ x: 0, y: 0 }, { x: 1, y: 0 }]), null);
  assert.strictEqual(verifyPuzzle(types, [16, 16], [{ x: 0, y: 0 }, { x: 1, y: 0 }]), null);
  assert.strictEqual(verifyPuzzle(types, MASK, [{ x: 0, y: 0 }]), null);
  assert.strictEqual(verifyPuzzle(types, MASK, [{ x: 0, y: 0 }, { x: 1, y: 1 }]), null);
  assert.strictEqual(verifyPuzzle(types, MASK, [{ x: 0, y: 0 }, { x: 1, y: 0 }], { type: 9 }), null);
  assert.strictEqual(planPuzzle(types, MASK, { maxMoves: -1 }), null);
  assert.strictEqual(planPuzzle(types, MASK, { beam: 0 }), null);
});

test('verify enforces type and combo requirements', () => {
  const types = exactBoard();
  const route = [{ x: 0, y: 0 }, { x: 1, y: 0 }];
  assert.strictEqual(verifyPuzzle(types, MASK, route, { type: 0 }), null);
  assert.strictEqual(verifyPuzzle(types, MASK, route, { type: 3, minCombos: 2 }), null);
});

test('recorded boss board reaches the exact shield and five combos', () => {
  const types = readRecordedBoard();
  const result = planPuzzle(types, MASK, { minCombos: 5, maxMoves: 40, beam: 700 });
  assert(result);
  assert.strictEqual(result.type, 3);
  assert(result.path.length > 1 && result.path.length - 1 <= 40);
  assert(result.combos >= 5);
  assert.deepStrictEqual(verifyPuzzle(types, MASK, result.path, { minCombos: 5 }), {
    type: result.type,
    combos: result.combos,
  });

  const board = replay(types, result.path);
  const groups = BoardSimulator.findComboGroups(board);
  const shield = groups.find(group => group.type === result.type && JSON.stringify(sortedCells(group)) === JSON.stringify(MASK));
  assert(shield);
  assert.strictEqual(groups.length, result.combos);
  for (const index of maskBoundary(MASK)) {
    assert.notStrictEqual(board.grid[Math.floor(index / WIDTH)][index % WIDTH], result.type);
  }
});

for (const {run, rows, mask, knownMoves} of darkTs) {
  test(`saved Dark T: ${run}`, () => {
    const types = [...rows.join('')].map(c => 'wfgldh'.indexOf(c));
    const options = { type: 4, minCombos: 1, maxMoves: knownMoves, beam: 700 };
    const route = planPuzzle(types, mask, options);
    assert(route && route.path.length - 1 <= knownMoves);
    assert.deepStrictEqual(verifyPuzzle(types, mask, route.path, options), {type: 4, combos: route.combos});
    assert.strictEqual(planPuzzle(types, mask, {...options, maxMoves: 1}), null);
    console.log(`  ${route.path.length - 1} moves, ${route.combos} first-batch combos`);
  });
}

test('keep the shorter verified route, not the first strategy to succeed', () => {
  // With beam 30, the distance search finds 14 moves and the group search finds 11.
  const types = [...'dllfgdwgddfffffddwdwllwfgwfgfl'].map(c => 'wfgldh'.indexOf(c));
  const mask = darkTs[0].mask;
  const route = planPuzzle(types, mask, {type: 4, maxMoves: 24, beam: 30});
  assert(route && route.path.length - 1 <= 11);
  assert(verifyPuzzle(types, mask, route.path, {type: 4}));
});

test('a replay that finishes at the slice boundary can use the shared budget', () => {
  const {rows,mask} = darkTs[0];
  const types = [...rows.join('')].map(c => 'wfgldh'.indexOf(c));
  const clock = globalThis.performance;
  let ticks = 0;
  try {
    globalThis.performance = {now: () => ++ticks};
    const r = planPuzzle(types, mask, {type:4, timeLimitMs:21330, beam:700, maxMoves:30});
    assert(r && r.path.length - 1 <= 21 && verifyPuzzle(types,mask,r.path,{type:4}));
  } finally { globalThis.performance = clock; }
});

test('searches share a deadline across strategies, colors and cross centers', () => {
  const {rows, mask} = darkTs[0];
  const types = [...rows.join('')].map(c => 'wfgldh'.indexOf(c));
  const clock = globalThis.performance;
  try {
    for (const search of [opt => planPuzzle(types, mask, opt), opt => planCross(types, opt)]) {
      let ticks = 0;
      globalThis.performance = {now: () => ++ticks};
      assert.strictEqual(search({timeLimitMs: 100, minCombos: 10}), null);
      assert(ticks > 1 && ticks <= 110, `Shared time budget: ${ticks} ticks`);
      assert.strictEqual(search({timeLimitMs: 0}), null);
    }
  } finally { globalThis.performance = clock; }
});

let failures = 0;
for (const { name, operation } of tests) {
  try {
    withWorkClock(operation);
    console.log(`PASS ${name}`);
  } catch (error) {
    failures++;
    console.error(`FAIL ${name}`);
    console.error(error.stack || error);
  }
}

if (failures > 0) {
  console.error(`${failures} test(s) failed`);
  process.exitCode = 1;
} else {
  console.log(`PASS ${tests.length} tests`);
}
