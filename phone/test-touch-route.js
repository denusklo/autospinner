'use strict';
// Work order 88: the touch route (phone/touch-route.js, phone/touch-mode.js, --touch-route and --touch-probe of phone/autospin.js).
// Constructed and random boards only. Work is bounded (a fixed number of boards, the planner counts builds, no clock is read).
// What the game counts as a touch is NOT proven: these tests prove the arithmetic of the model, not the game.
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
// work order 106 (issue #74): every temporary file and folder of this test goes below one folder that is removed when the test ends
const SCRATCH = require('fs').mkdtempSync(require('path').join(os.tmpdir(), 'scratch-'));
process.on('exit', () => { try { require('fs').rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js is removed by the runner */ } });
// the tool under test (autospin.js, touch-mode.js: live code, unchanged) makes its run folders (twophase88-*, portrait93-*) in the temp folder: here that is SCRATCH
process.env.TEMP = process.env.TMP = process.env.TMPDIR = SCRATCH;
const path = require('path');
const { Board } = require('../algorithm.js');
const T = require('./touch-route.js');

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const P = (...xs) => xs.map(([x, y]) => ({ x, y }));
function prng(seed) { let s = seed; return () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; }; }
function randomRows(seed) { const r = prng(seed); return Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => Math.floor(r() * 6))); }
// a random orthogonal route of n moves that stays on the board (a stand-in for the solver's net route)
function randomRoute(seed, n) {
  const r = prng(seed);
  let x = Math.floor(r() * 6), y = Math.floor(r() * 5);
  const out = [{ x, y }];
  while (out.length <= n) {
    const d = [[1, 0], [-1, 0], [0, 1], [0, -1]][Math.floor(r() * 4)];
    if (x + d[0] < 0 || x + d[0] > 5 || y + d[1] < 0 || y + d[1] > 4) continue;
    x += d[0]; y += d[1]; out.push({ x, y });
  }
  return out;
}
const stepByStep = (rows, route) => {   // independent: the Board class of the solver, one swap per step
  const b = new Board(6, 5); b.fromArray(rows);
  for (let i = 1; i < route.length; i++) b.swap(route[i - 1].x, route[i - 1].y, route[i].x, route[i].y);
  return b.grid;
};
const anywhere = () => true;

// ---------------------------------------------------------------------------------------------------------------- counting
test('touch counts of a known route under both rules (and the start cell variants)', () => {
  // down the column 0 to row 2, back to row 1, down to row 2 again, then right into column 1 and down
  const route = P([0, 0], [0, 1], [0, 2], [0, 1], [0, 2], [1, 2], [1, 3]);
  assert.deepStrictEqual(T.countTouches(route, 'enter'), [4, 2, 0, 0, 0, 0]);
  assert.deepStrictEqual(T.countTouches(route, 'distinct'), [2, 2, 0, 0, 0, 0]);   // (0,1) (0,2) and (1,2) (1,3)
  const v = T.countVariants(route);
  assert.deepStrictEqual(v['enter+start'], [5, 2, 0, 0, 0, 0]);
  assert.deepStrictEqual(v['distinct+start'], [3, 2, 0, 0, 0, 0]);
  assert.strictEqual(T.colText([4, 2, 0, 0, 0, 0]), '0:4,1:2');
});

test('touch counts: the same cell entered again counts once under distinct, every time under enter', () => {
  const route = P([2, 0], [2, 1], [2, 0], [2, 1], [2, 0], [2, 1]);
  assert.strictEqual(T.countTouches(route, 'enter')[2], 5);
  assert.strictEqual(T.countTouches(route, 'distinct')[2], 2);
  assert.strictEqual(T.countTouches(route.slice(0, 1), 'enter')[2], 0, 'a route of one cell has no entry');
});

test('a route is checked for orthogonal steps and the board', () => {
  assert.strictEqual(T.checkSteps(P([0, 0], [0, 1], [1, 1])), null);
  assert.match(T.checkSteps(P([0, 0], [1, 1])), /not to an orthogonal neighbour/);
  assert.match(T.checkSteps(P([0, 0], [-1, 0])), /outside the board/);
});

// ---------------------------------------------------------------------------------------------------------------- the planner
test('3 columns x 34 touches: the padding fits the budget of 120 cells, every touch count is met, the release board is the net route board', () => {
  let planned = 0;
  for (let seed = 1; seed <= 12; seed++) {
    const rows = randomRows(seed), net = randomRoute(seed + 100, 10);
    const need = [34, 34, 0, 0, 34, 0];
    const res = T.planPad({ net, board: rows, need, rule: 'enter', budget: 120, canEnter: anywhere });
    assert.ok(res.ok, `seed ${seed}: ${res.requiredCells} cells are needed`);
    planned++;
    const counts = T.countTouches(res.route, 'enter');
    for (const c of [0, 1, 4]) assert.ok(counts[c] >= 34, `seed ${seed} column ${c}: ${counts[c]}`);
    assert.ok(res.route.length - 1 <= 120, `seed ${seed}: ${res.route.length - 1} cells`);
    assert.strictEqual(res.route.length, net.length + res.padLen);
    assert.deepStrictEqual(T.verifyRoute({ board: rows, net, route: res.route, insertAt: res.insertAt, padLen: res.padLen, canEnter: anywhere }), []);
    assert.deepStrictEqual(stepByStep(rows, res.route), stepByStep(rows, net), `seed ${seed}: the padding must undo itself`);
    assert.strictEqual(T.checkSteps(res.route), null);
  }
  assert.strictEqual(planned, 12);
});

test('the release board equals a step-by-step simulation of the whole route (not only of the net route)', () => {
  const rows = randomRows(7), net = randomRoute(8, 6);
  const res = T.planPad({ net, board: rows, need: [20, 0, 20, 0, 0, 0], rule: 'enter', budget: 120, canEnter: anywhere });
  assert.ok(res.ok);
  assert.deepStrictEqual(T.applyRoute(rows, res.route), stepByStep(rows, res.route));
  // the swaps cancel, so the board is the one of the net route; and a walk round a cycle would NOT cancel: show that the check can fail
  const loop = P([0, 0], [1, 0], [1, 1], [0, 1], [0, 0]);
  assert.notDeepStrictEqual(stepByStep(rows, loop), rows, 'a walk round a square turns the runes round');
  assert.ok(T.verifyRoute({ board: rows, net: P([0, 0], [1, 0]), route: loop.concat(P([1, 0]).slice(0)), insertAt: 0, padLen: loop.length - 1 }).length > 0);
});

test('an honest MISS: too many touches for the budget, the best padding is smaller and says how many cells the full need takes', () => {
  const rows = randomRows(3), net = randomRoute(4, 8);
  const res = T.planPad({ net, board: rows, need: [34, 34, 34, 34, 34, 34], rule: 'enter', budget: 120, canEnter: anywhere });
  assert.strictEqual(res.ok, false);
  assert.ok(res.requiredCells > 120, `required ${res.requiredCells}`);
  assert.ok(res.route.length - 1 <= 120);
  assert.ok(res.scale < 1);
  assert.deepStrictEqual(T.verifyRoute({ board: rows, net, route: res.route, insertAt: res.insertAt ?? 0, padLen: res.padLen }), []);
  const small = T.planPad({ net, board: rows, need: [34, 34, 0, 0, 34, 0], rule: 'enter', budget: 60, canEnter: anywhere });
  assert.strictEqual(small.ok, false);
  assert.ok(small.requiredCells > 60 && small.requiredCells < 140, `required ${small.requiredCells}`);
});

test('stop cells and animated cells are never entered by the padding (a cell the route may not enter cuts the line of its column)', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const rows = randomRows(seed + 20);
    const blocked = new Set(['1,2', '4,3', '0,4', '4,1']);
    const net = [{ x: 2, y: 0 }, { x: 2, y: 1 }, { x: 3, y: 1 }];   // does not touch a blocked cell
    const canEnter = (x, y) => !blocked.has(`${x},${y}`);
    const res = T.planPad({ net, board: rows, need: [30, 30, 0, 0, 30, 0], rule: 'enter', budget: 140, canEnter });
    assert.ok(res.ok, `seed ${seed} requires ${res.requiredCells}`);
    for (const p of res.route) assert.ok(!blocked.has(`${p.x},${p.y}`), `seed ${seed} entered ${p.x},${p.y}`);
    assert.deepStrictEqual(T.verifyRoute({ board: rows, net, route: res.route, insertAt: res.insertAt, padLen: res.padLen, canEnter }), []);
  }
});

test('a plain-rune rule: the padding does not enter a cell whose rune is not plain (the callback sees the board and the held rune)', () => {
  const rows = randomRows(9);
  rows[2][1] = 7;   // a shielded or special value of the solver board: not plain
  const canEnter = (x, y, b, held) => b[y][x] >= 0 && b[y][x] <= 5 && held >= 0 && held <= 5;
  const net = P([0, 0], [0, 1]);
  const res = T.planPad({ net, board: rows, need: [0, 20, 0, 0, 0, 0], rule: 'enter', budget: 120, canEnter });
  assert.ok(res.ok);
  assert.ok(res.route.every(p => !(p.x === 1 && p.y === 2)), 'the special rune is never touched');
  assert.deepStrictEqual(T.verifyRoute({ board: rows, net, route: res.route, insertAt: res.insertAt, padLen: res.padLen, canEnter }), []);
  // a special rune as the HELD rune: no padding at that point of the route
  const held = randomRows(9); held[0][0] = 7;
  const blocked = T.planPad({ net: P([0, 0], [0, 1]), board: held, need: [0, 20, 0, 0, 0, 0], rule: 'enter', budget: 120, canEnter });
  assert.strictEqual(blocked.ok, false, 'a special held rune is never dragged round by the padding');
  assert.strictEqual(blocked.padLen, 0);
});

test('rule distinct: at most 5 touches per column, so 34 is an honest MISS and 5 is met', () => {
  const rows = randomRows(11), net = randomRoute(12, 6);
  const no = T.planPad({ net, board: rows, need: [34, 0, 0, 0, 0, 0], rule: 'distinct', budget: 120, canEnter: anywhere });
  assert.strictEqual(no.ok, false);
  const yes = T.planPad({ net, board: rows, need: [5, 5, 0, 0, 5, 0], rule: 'distinct', budget: 120, canEnter: anywhere });
  assert.ok(yes.ok);
  const counts = T.countTouches(yes.route, 'distinct');
  assert.ok(counts[0] >= 5 && counts[1] >= 5 && counts[4] >= 5);
  assert.ok(T.countTouches(yes.route, 'enter')[0] >= counts[0], 'enter never counts less than distinct');
});

test('the net route may already touch a column: its touches are counted, so the padding is shorter', () => {
  const rows = randomRows(5);
  const down = P([0, 0], [0, 1], [0, 2], [0, 3], [0, 4]);
  const a = T.planPad({ net: down, board: rows, need: [4, 0, 0, 0, 0, 0], rule: 'enter', budget: 120, canEnter: anywhere });
  assert.ok(a.ok);
  assert.strictEqual(a.padLen, 0);
  assert.strictEqual(a.insertAt, null);
  assert.deepStrictEqual(a.route, down);
});

test('the planner is bounded: the number of walks it builds is reported and never above the limit', () => {
  const rows = randomRows(13), net = randomRoute(14, 25);
  const res = T.planPad({ net, board: rows, need: [10, 10, 10, 10, 10, 10], rule: 'enter', budget: 140, canEnter: anywhere });
  assert.ok(res.builds <= 400001, `${res.builds} builds`);
  assert.ok(res.builds > 0);
});

test('the order of the target columns: auto tries all, given keeps the order of --touch-cols', () => {
  const rows = randomRows(15), net = P([3, 2], [3, 3]);
  const given = T.planPad({ net, board: rows, need: [20, 20, 0, 0, 20, 0], rule: 'enter', budget: 140, canEnter: anywhere, order: 'given', given: [4, 0, 1] });
  assert.deepStrictEqual(given.order, [4, 0, 1]);
  const auto = T.planPad({ net, board: rows, need: [20, 20, 0, 0, 20, 0], rule: 'enter', budget: 140, canEnter: anywhere });
  assert.ok(auto.padLen <= given.padLen, 'auto is never longer than a fixed order');
});

// ---------------------------------------------------------------------------------------------------------------- the probe
test('the probe route touches ONE column exactly N times and enters no other column', () => {
  const types = randomRows(2).flat();
  for (const n of [1, 2, 7, 10, 20]) for (const col of [0, 3, 5]) {
    const res = T.planProbe({ types, col, n });
    assert.ok(res, `N ${n} column ${col}`);
    assert.strictEqual(res.walk.length - 1, n);
    const counts = T.countTouches(res.walk, 'enter');
    assert.strictEqual(counts[col], n);
    assert.strictEqual(counts.reduce((a, b) => a + b, 0), n, 'nothing outside the column');
    assert.strictEqual(T.checkSteps(res.walk), null);
    assert.ok(res.walk.every(p => p.x === col));
  }
});

test('the probe tells the four readings apart for N 10 (enter, enter+start, distinct, distinct+start) and the release board is the swap simulation', () => {
  const types = randomRows(4).flat();
  const res = T.planProbe({ types, col: 3, n: 10 });
  const v = T.countVariants(res.walk);
  const counts = Object.values(v).map(c => c[3]);
  assert.strictEqual(v.enter[3], 10);
  assert.strictEqual(v['enter+start'][3], 11);
  assert.ok(v.distinct[3] <= 5);
  assert.strictEqual(new Set(counts).size, 4, JSON.stringify(v));
  const rows = Array.from({ length: 5 }, (_, y) => types.slice(y * 6, y * 6 + 6));
  assert.deepStrictEqual(res.after, stepByStep(rows, res.walk));
});

test('the probe release board has the least first-batch gain that ANY walk of N cells in the column can give (all walks tried for N = 6)', () => {
  const { BoardSimulator } = require('../algorithm.js');
  const gainOf = (rows, walk, colour) => {
    const after = stepByStep(rows, walk);
    const b = new Board(6, 5); b.fromArray(after);
    const sim = BoardSimulator.resolve(b, {});
    return sim.groups.slice(0, sim.firstCombos).flatMap(g => g.cells).filter(([x, y]) => after[y][x] === 5 || after[y][x] === colour).length;
  };
  for (let seed = 30; seed < 36; seed++) {
    const rows = randomRows(seed), types = rows.flat();
    let best = Infinity;
    const rec = (walk) => {
      if (walk.length === 7) { best = Math.min(best, gainOf(rows, walk, 0)); return; }
      const y = walk[walk.length - 1].y;
      for (const d of [-1, 1]) if (y + d >= 0 && y + d < 5) rec(walk.concat({ x: 2, y: y + d }));
    };
    for (let s = 0; s < 5; s++) rec([{ x: 2, y: s }]);
    const res = T.planProbe({ types, col: 2, n: 6, members: { 2: 'w' } });
    assert.strictEqual(res.gainRunes, best, `seed ${seed}`);
    assert.strictEqual(gainOf(rows, res.walk, 0), res.gainRunes);
  }
});

// ---------------------------------------------------------------------------------------------------------------- arguments
test('arguments: touch counts, points with a gain, the rule, the budget; wrong values are refused', () => {
  const ok = T.parseTouchArgs(['--touch-route', '--touch-cols', '0:34,1:34,5:34', '--touch-budget=120', '--touch-budget-source=drag.py x']);
  assert.deepStrictEqual(ok.need, [34, 34, 0, 0, 0, 34]);
  assert.strictEqual(ok.rule, 'enter'); assert.strictEqual(ok.gain, 3); assert.strictEqual(ok.budget, 120);
  const pts = T.parseTouchArgs(['--touch-route', '--touch-points=0:100,5:100', '--touch-budget=120']);
  assert.deepStrictEqual(pts.need, [34, 0, 0, 0, 0, 34], '100 points at +3 per touch = 34 touches');
  const g5 = T.parseTouchArgs(['--touch-route', '--touch-points=0:100', '--touch-gain=5', '--touch-budget=120', '--touch-rule=distinct']);
  assert.deepStrictEqual(g5.need, [20, 0, 0, 0, 0, 0]); assert.strictEqual(g5.rule, 'distinct');
  assert.strictEqual(T.parseTouchArgs(['--dry']), null);
  assert.throws(() => T.parseTouchArgs(['--touch-cols=0:3']), /need --touch-route/);
  for (const bad of [['--touch-route', '--touch-cols=6:3', '--touch-budget=9'], ['--touch-route', '--touch-cols=0:3'],     ['--touch-route', '--touch-cols=0:3', '--touch-budget=9', '--touch-rule=x'], ['--touch-route', '--touch-cols=0:3', '--touch-points=0:9', '--touch-budget=9'],
    ['--touch-route', '--touch-cols=0:3,0:4', '--touch-budget=9'], ['--touch-probe=10'], ['--touch-probe=0', '--touch-probe-col=1'], ['--touch-probe=5', '--touch-cols=1:5,2:5']]) {
    assert.throws(() => T.parseTouchArgs(bad), Error, bad.join(' '));
  }
  const pr = T.parseTouchArgs(['--touch-probe=10', '--touch-probe-col=3']);
  assert.strictEqual(pr.mode, 'probe'); assert.strictEqual(pr.probe, 10); assert.strictEqual(pr.probeCol, 3);
});

test('emulator facts: default target is the attackers 0, 1, 5 to 100 points (34 touches), rule enter, caps 300 and 1000, only attackers may be targets', () => {
  const d = T.parseTouchArgs(['--touch-route', '--touch-steps=98']);
  assert.deepStrictEqual(d.need, [34, 34, 0, 0, 0, 34]);
  assert.strictEqual(d.rule, 'enter'); assert.strictEqual(d.budget, 98); assert.strictEqual(d.defaultTarget, true);
  assert.match(d.budgetSource, /--touch-steps/);
  assert.deepStrictEqual(d.caps, [300, 300, 300, 300, 300, 1000]);
  assert.deepStrictEqual(d.attackers, [0, 1, 5]);
  assert.throws(() => T.parseTouchArgs(['--touch-route', '--touch-cols=3:10', '--touch-steps=98']), /not an \[攻\] column/);
  assert.throws(() => T.parseTouchArgs(['--touch-route', '--touch-points=0:301', '--touch-steps=98']), /above the cap 300/);
  assert.deepStrictEqual(T.parseTouchArgs(['--touch-route', '--touch-points=5:900', '--touch-steps=98']).need[5], 300, '十香 may go above 300');
  assert.throws(() => T.parseTouchArgs(['--touch-route', '--touch-points=5:900', '--touch-cap=5:300', '--touch-steps=98']), /above the cap/);
  assert.throws(() => T.parseTouchArgs(['--touch-route', '--touch-steps=98', '--touch-budget=120']), /not both/);
  assert.throws(() => T.parseTouchArgs(['--touch-route']), /--touch-steps/);
  // a member that has points already needs fewer touches
  const have = T.parseTouchArgs(['--touch-route', '--touch-have=0:30,1:100', '--touch-steps=98']);
  assert.deepStrictEqual(have.need, [24, 0, 0, 0, 0, 34]);
  assert.strictEqual(T.parseTouchArgs(['--touch-route', '--touch-attackers=0,1,2', '--touch-cols=2:10', '--touch-steps=50']).need[2], 10);
});

test('a plan with no dissolving group is a MISS (hard condition), fewer groups than --touch-min-groups too', () => {
  const M = require('./touch-mode.js');
  const spec = T.parseTouchArgs(['--touch-route', '--touch-cols=0:2', '--touch-steps=50']);
  const net = P([0, 0], [0, 1]);
  const rows = randomRows(1);
  const res = T.planPad({ net, board: rows, need: spec.need, rule: 'enter', budget: 50, canEnter: anywhere });
  const run = (groups, extra = {}) => {
    const lines = [], real = console.log;
    console.log = l => lines.push(l);
    try { M.report({ spec: { ...spec, ...extra }, res, net, rows }, { afterSim: { groups, firstCombos: groups.length }, sol: { board: { grid: rows } } }); } finally { console.log = real; }
    return lines.join(String.fromCharCode(10));
  };
  assert.match(run([]), /TOUCH_RESULT=.*no group dissolves.* MISS$/m);
  const one = [{ cells: [[0, 0], [1, 0], [2, 0]] }];
  assert.match(run(one), /TOUCH_RESULT=.* ok$/m);
  assert.match(run(one, { minGroups: 3 }), /only 1 group\(s\) dissolve.* MISS$/m);
  assert.match(run(one), /TOUCH_GROUPS=1 group/);
  assert.match(run(one), /TOUCH_STEPS=budget 50/);
});

// ---------------------------------------------------------------------------------------------------------------- the command line
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'], LETTERS = 'wfgldh';
function cli(rows, ...args) {
  const file = path.join(fs.mkdtempSync(path.join(SCRATCH, 'touch88-')), 'board.txt');
  fs.writeFileSync(file, rows.map(r => r.map(t => LETTERS[t]).join(' ')).join('\n') + '\n');
  const r = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--raw-board-log', '--workers', '1', ...args], { encoding: 'utf8' });
  return { out: r.stdout + r.stderr, code: r.status };
}
function parseLog(out) {
  const rows = key => [0, 1, 2, 3, 4].map(i => new RegExp(`^\\[TOS\\] ${key}${i}=(.*)$`, 'm').exec(out)).map(m => m && m[1].split(',').map(n => NAMES.indexOf(n)));
  const pathM = out.match(/^\[TOS\] PATH=(.*)$/m);
  return { board: rows('BOARD_ROW'), after: rows('BOARD_AFTER_ROW'), path: pathM ? pathM[1].split(' ').map(c => ({ x: +c.split(',')[0], y: +c.split(',')[1] })) : null };
}
const BOARD = [[2, 3, 1, 4, 5, 3], [5, 1, 5, 4, 2, 2], [4, 2, 0, 5, 4, 5], [5, 3, 4, 3, 5, 3], [0, 0, 1, 3, 0, 4]];

test('autospin --touch-route: the log is a normal plan log, the counts agree with the route, the release board is the step-by-step simulation', () => {
  const r = cli(BOARD, '--touch-route', '--touch-cols', '0:34,1:34,5:34', '--touch-budget', '120', '--touch-budget-source', 'test');
  assert.strictEqual(r.code, 0, r.out);
  const log = parseLog(r.out);
  assert.ok(log.path && log.path.length - 1 <= 120, `${log.path && log.path.length - 1} cells`);
  assert.strictEqual(T.checkSteps(log.path), null);
  assert.deepStrictEqual(stepByStep(log.board, log.path), log.after, 'BOARD_AFTER_ROW is the swap simulation of PATH');
  const counts = T.countTouches(log.path, 'enter');
  const line = /TOUCH_COUNT=(\S+)/.exec(r.out)[1];
  assert.strictEqual(line, T.colText(counts));
  for (const c of [0, 1, 5]) assert.ok(counts[c] >= 34);
  assert.match(r.out, /TOUCH_POINTS=0:\d+,1:\d+,5:\d+/);
  assert.match(r.out, /TOUCH_RESULT=.* ok$/m);
  assert.match(r.out, /TOUCH_COUNT_OTHER_RULE=/);
  assert.match(r.out, /TOUCH_BUDGET=120 cells \(source: test\)/);
  assert.ok(r.out.trim().endsWith('[TOS] DRY_RUN=1 (no touch sent)'));
  assert.strictEqual((r.out.match(/\bpath=/gi) || []).length, 1, 'drag.py wants exactly one path= in the plan');
  assert.doesNotMatch(r.out, /MISS|ABORT/);
});

test('autospin --touch-route with only --touch-steps: the default target, steps and points per column, capped points', () => {
  const r = cli(BOARD, '--touch-route', '--touch-steps=125');
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /TOUCH_BUDGET=125 cells \(source: the operator, --touch-steps/);
  assert.match(r.out, /TOUCH_STEPS=budget 125 .*used \d+; steps per column 0:3\d,1:3\d,.*5:3\d/);
  assert.match(r.out, /TOUCH_POINTS=0:10\d,1:10\d,5:10\d /);
  assert.match(r.out, /TOUCH_RESULT=.* ok$/m);
  const log = parseLog(r.out);
  const counts = T.countTouches(log.path, 'enter');
  for (const c of [0, 1, 5]) assert.ok(counts[c] >= 34);
  const small = cli(BOARD, '--touch-route', '--touch-steps=98');
  assert.match(small.out, /TOUCH_RESULT=.* MISS$/m, 'about 100 steps do not carry 3 x 34 touches and the way across the board');
  assert.match(small.out, /TOUCH_POINTS=0:\d+,1:\d+,5:\d+/);
  const refused = cli(BOARD, '--touch-route', '--touch-cols=3:10', '--touch-steps=98');
  assert.notStrictEqual(refused.code, 0);
  assert.match(refused.out, /not an \[攻\] column/);
});

test('autospin --touch-route keeps the demands: --first-wave-no and a stop cell hold, the stop cell is never entered', () => {
  const r = cli(BOARD, '--touch-route', '--touch-points=0:100,1:100,5:100', '--touch-budget=130', '--first-wave-no=d', '--stop-cell=1,2', '--animated=4,3');
  assert.strictEqual(r.code, 0, r.out);
  const log = parseLog(r.out);
  for (const p of log.path) { assert.ok(!(p.x === 1 && p.y === 2), 'stop cell entered'); assert.ok(!(p.x === 4 && p.y === 3), 'animated cell entered'); }
  assert.match(r.out, /FIRST_WAVE_NO_RESULT=.* ok$/m);
  const cleared = /FIRST_WAVE_CLEARED=(.*)/.exec(r.out)[1].trim().split(' ').filter(Boolean).map(c => c.split(',').map(Number));
  for (const [x, y] of cleared) assert.notStrictEqual(log.after[y][x], 4, 'no Dark in the first batch');
  assert.match(r.out, /TOUCH_RESULT=.* ok$/m);
  assert.deepStrictEqual(stepByStep(log.board, log.path), log.after);
});

const BOARD2 = [[2, 2, 1, 4, 5, 3], [5, 1, 5, 4, 2, 2], [4, 2, 0, 5, 4, 5], [5, 3, 4, 3, 5, 3], [0, 0, 1, 3, 0, 4]];
test('autospin --touch-route keeps --clear-all and --first-wave-have (the solver checks them, the padding does not change the release board)', () => {
  for (const flag of ['--clear-all=w', '--first-wave-have=w,g']) {
    const r = cli(BOARD2, '--touch-route', '--touch-cols=0:34,1:34,5:34', '--touch-budget=130', flag);
    assert.strictEqual(r.code, 0, flag + r.out);
    assert.doesNotMatch(r.out, /ABORT|MISS/, flag);
    assert.match(r.out, /TOUCH_RESULT=.* ok$/m, flag);
    const log = parseLog(r.out);
    assert.deepStrictEqual(stepByStep(log.board, log.path), log.after, flag);
  }
});

test('priority: touches ends the plan when the demand needs more cells than the touches leave; demands solves again and gives up touches (both said)', () => {
  const t = cli(BOARD2, '--touch-route', '--touch-cols=0:34,1:34,5:34', '--touch-budget=105', '--clear-all=w', '--touch-priority=touches');
  assert.match(t.out, /TOUCH_GIVEN_UP=demands/);
  assert.match(t.out, /ABORT=clear-all/);
  const d = cli(BOARD2, '--touch-route', '--touch-cols=0:34,1:34,5:34', '--touch-budget=105', '--clear-all=w', '--touch-priority=demands');
  assert.match(d.out, /TOUCH_PRIORITY_STEP=/);
  assert.doesNotMatch(d.out, /ABORT/);
  assert.match(d.out, /TOUCH_GIVEN_UP=touches/);
  assert.match(d.out, /TOUCH_RESULT=.* MISS$/m);
  const log = parseLog(d.out);
  assert.deepStrictEqual(stepByStep(log.board, log.path), log.after);
});

test('autospin --touch-route: too many touches for the budget is an honest MISS (the gate refuses a MISS log)', () => {
  const r = cli(BOARD, '--touch-route', '--touch-cols=0:34,1:34,2:34,3:34,4:34', '--touch-attackers=0,1,2,3,4,5', '--touch-budget=120');
  assert.match(r.out, /TOUCH_RESULT=.* MISS$/m);
  assert.match(r.out, /TOUCH_NEEDS_CELLS=\d+/);
});

test('autospin --touch-route, rule distinct: 34 touches of a column is a MISS and says why', () => {
  const r = cli(BOARD, '--touch-route', '--touch-cols=0:34', '--touch-rule=distinct', '--touch-budget=120');
  assert.match(r.out, /TOUCH_RESULT=.* MISS$/m);
  assert.match(r.out, /rule distinct/);
});

test('autospin --touch-probe: a short route of one column, N touches, what to read is printed', () => {
  const r = cli(BOARD, '--touch-probe=10', '--touch-probe-col=3', '--touch-members=3:d');
  assert.strictEqual(r.code, 0, r.out);
  const log = parseLog(r.out);
  assert.strictEqual(log.path.length - 1, 10);
  assert.ok(log.path.every(p => p.x === 3));
  assert.deepStrictEqual(stepByStep(log.board, log.path), log.after);
  assert.match(r.out, /TOUCH_COUNT=3:10$/m);
  assert.match(r.out, /TOUCH_PROBE_READ=read the 心動值 of ALL six members/);
  assert.match(r.out, /TOUCH_PROBE_EXPECT=.*enter=30 enter\+start=33 distinct=\d+ distinct\+start=\d+/);
  assert.match(r.out, /TOUCH_RESULT=.* ok$/m);
});

test('autospin: the touch flags refuse the live modes, a stray touch flag and an ordinary run prints no TOUCH line', () => {
  const live = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--touch-route', '--touch-cols=0:3', '--touch-budget=50'], { encoding: 'utf8' });
  assert.notStrictEqual(live.status, 0);
  assert.match(live.stdout + live.stderr, /only with --dry/);
  const conflict = cli(BOARD, '--touch-route', '--touch-cols=0:3', '--touch-budget=50', '--convert=w:5');
  assert.notStrictEqual(conflict.code, 0);
  assert.match(conflict.out, /cannot be combined with a touch route/);
  const source = fs.readFileSync(path.join(__dirname, 'autospin.js'), 'utf8');
  assert.ok(!/^(?:const|let|var) .*require\('\.\/touch-/m.test(source), 'no top-level require of the touch modules: they load only when a touch flag is there');
  const stray = cli(BOARD, '--touch-cols=0:3');
  assert.notStrictEqual(stray.code, 0);
  assert.match(stray.out, /need --touch-route/);
  const plain = cli(BOARD, '--max-moves=10');
  assert.doesNotMatch(plain.out, /TOUCH_/);
});

// ---------------------------------------------------------------------------------------------------------------- item 7: the two-phase route
// phase 1 of the hand route that was proven on the phone (phone-heart/cmd/tp1.txt, 34 steps in column 5, then 41 solver steps from 5,2)
const TP1_PHASE1 = '5,0 5,1 5,2 5,3 5,4 5,3 5,2 5,1 5,0 5,1 5,2 5,3 5,4 5,3 5,2 5,1 5,0 5,1 5,2 5,3 5,4 5,3 5,2 5,1 5,0 5,1 5,2 5,3 5,4 5,3 5,2 5,1 5,0 5,1 5,2';
const TP1_FILE = path.join(process.env.TOS_SHOTS || 'C:\\Projects\\autospinner\\phone\\screenshots', 'phone-heart/cmd/tp1.txt');
const cellText = route => route.map(p => `${p.x},${p.y}`).join(' ');

test('farmRoute reproduces phase 1 of the phone-proven two-phase plan tp1 (34 steps in column 5, ends at 5,2 where the solver starts)', () => {
  const f = T.farmRoute({ 5: 34 });
  assert.strictEqual(cellText(f.path), TP1_PHASE1);
  assert.deepStrictEqual(f.pos, { x: 5, y: 2 });
  assert.strictEqual(f.path.length - 1, 34);
  assert.strictEqual(f.touches[5], 34);
});

test('the recorded plan tp1 itself (local data): phase 1 is its first 35 cells and phase 2 starts at the cell where phase 1 ends', () => {
  if (!fs.existsSync(TP1_FILE)) return 'the recording phone-heart/cmd/tp1.txt is not on this machine (set TOS_SHOTS)';   // work order 135: SKIP, never ok
  const tp1 = /^path=(.*)$/m.exec(fs.readFileSync(TP1_FILE, 'utf8'))[1].split(' ');
  assert.strictEqual(tp1.slice(0, 35).join(' '), TP1_PHASE1);
  assert.strictEqual(tp1[34], '5,2');
  assert.strictEqual(tp1.length - 1, 34 + 41);
});

test('farmRoute: columns in ascending order, the crossing counts, a column at the target gets no step, the route is a legal walk', () => {
  const f = T.farmRoute({ 5: 3, 0: 3, 1: 0 });
  assert.strictEqual(T.checkSteps(f.path), null);
  assert.strictEqual(f.path[0].x, 0); assert.strictEqual(f.path[0].y, 0);   // starts in the first column (0), at the top
  assert.ok(f.touches[0] >= 3 && f.touches[5] >= 3);
  assert.strictEqual(f.touches[1], 1, 'column 1 is only crossed (no farming step for a column that needs none)');
  assert.deepStrictEqual(T.farmRoute({}).path, []);
  assert.deepStrictEqual(T.farmRoute({ 3: 0 }).pos, null);
  // the touch counts of the walk agree with the counting function
  assert.deepStrictEqual(T.countTouches(f.path, 'enter'), f.touches);
});

test('two-phase arguments: steps = ceil((target - now) / gain), none for a column at or over the target; refusals', () => {
  const a = T.parseTouchArgs(['--touch-two-phase', '--touch-hearts', '0:200,1:200,5:100', '--touch-steps', '120']);
  assert.strictEqual(a.mode, 'two-phase'); assert.strictEqual(a.target, 200);
  assert.deepStrictEqual(a.need, [0, 0, 0, 0, 0, 34]); assert.deepStrictEqual(a.given, [0, 1, 5]); assert.strictEqual(a.budget, 120);
  const b = T.parseTouchArgs(['--touch-two-phase', '--touch-hearts=0:0,1:199,5:250', '--touch-target=250', '--touch-steps=120']);
  assert.deepStrictEqual(b.need, [84, 17, 0, 0, 0, 0]);   // 250/3 = 83.3 -> 84; 51/3 = 17; 十香 at 250 is at the target
  assert.deepStrictEqual(T.parseTouchArgs(['--touch-two-phase', '--touch-hearts=0:300', '--touch-steps=90']).need, [0, 0, 0, 0, 0, 0]);   // over the target: no step
  for (const bad of [['--touch-two-phase', '--touch-steps=90'], ['--touch-two-phase', '--touch-hearts=3:100', '--touch-steps=90'],          // no hearts; a column that gains nothing
    ['--touch-two-phase', '--touch-hearts=0:100', '--touch-target=301', '--touch-steps=90'],                                                // above the cap 300
    ['--touch-two-phase', '--touch-hearts=0:100'],                                                                                           // no budget
    ['--touch-two-phase', '--touch-hearts=0:100', '--touch-steps=90', '--touch-cols=0:5'], ['--touch-two-phase', '--touch-route', '--touch-hearts=0:1', '--touch-steps=9'],
    ['--touch-two-phase', '--touch-hearts=0:100', '--touch-steps=90', '--touch-count-first-batch']]) {
    assert.throws(() => T.parseTouchArgs(bad), Error, bad.join(' '));
  }
  assert.strictEqual(T.parseTouchArgs(['--touch-two-phase', '--touch-hearts=5:100', '--touch-target=1000', '--touch-steps=90']).need[5], 300);   // 十香: cap 1000
});

test('autospin --touch-two-phase: phase 1 farms only the column under the target, phase 2 is the solver from the held rune with all the other steps', () => {
  const r = cli(BOARD, '--touch-two-phase', '--touch-hearts', '0:200,1:200,5:100', '--touch-steps', '120', '--first-combos=3+');
  assert.strictEqual(r.code, 0, r.out);
  const log = parseLog(r.out);
  assert.deepStrictEqual(log.board, BOARD, 'BOARD_ROW is the ORIGINAL board');
  assert.strictEqual(cellText(log.path.slice(0, 35)), TP1_PHASE1);   // the same phase 1 as the phone-proven plan
  assert.ok(log.path.length - 1 <= 120 && log.path.length - 1 > 34 + 6);
  assert.strictEqual(T.checkSteps(log.path), null);
  assert.deepStrictEqual(stepByStep(log.board, log.path), log.after, 'the release board of the whole route is the solver board of phase 2');
  assert.match(r.out, /TOUCH_PHASE1=34 steps, farming 5:34 \(the route ends at 5,2\)/);
  assert.match(r.out, /TOUCH_PHASE2=\d+ steps from 5,2 \(the solver gets all the remaining 86 steps\)/);
  assert.match(r.out, /MAX_MOVES=86/);   // all the remaining steps go to the solver
  assert.match(r.out, /SOLVE .* start=5,2 /);
  assert.match(r.out, /columns at or over the target \(0,1\) get no farming step/);
  const counts = T.countTouches(log.path, 'enter');
  assert.ok(counts[5] >= 34);
  assert.match(r.out, /TOUCH_POINTS=0:\d+,1:\d+,5:\d+ /);
  assert.match(r.out, /TOUCH_RESULT=.* ok$/m);
  assert.doesNotMatch(r.out, /MISS|ABORT/);
  assert.strictEqual((r.out.match(/\bpath=/gi) || []).length, 1, 'drag.py wants exactly one path= in the plan');
  assert.ok(r.out.trim().endsWith('[TOS] DRY_RUN=1 (no touch sent)'));
});

test('two-phase: every column at or over the target means no phase 1 (the plain solver with the whole budget); the demand flags pass through', () => {
  const r = cli(BOARD, '--touch-two-phase', '--touch-hearts', '0:250,1:200,5:300', '--touch-steps', '60', '--first-wave-no=d', '--first-combos=2+');
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /TOUCH_PHASE1=0 steps, farming nothing/);
  assert.match(r.out, /MAX_MOVES=60/);
  assert.match(r.out, /FIRST_WAVE_NO_RESULT=.* ok$/m);   // the demand of the command line holds in phase 2
  const log = parseLog(r.out);
  assert.deepStrictEqual(stepByStep(log.board, log.path), log.after);
  assert.match(r.out, /TOUCH_RESULT=.* ok$/m);
});

test('two-phase: a farmed column that the target does not need stays out; the budget must leave 6 steps; stop cells on the farm route are refused', () => {
  const small = cli(BOARD, '--touch-two-phase', '--touch-hearts', '5:100', '--touch-steps', '38', '--first-combos=2+');
  assert.match(small.out, /ABORT=touch-two-phase phase 1 needs 34 of the 38 steps: 4 are left/);
  const blocked = cli(BOARD, '--touch-two-phase', '--touch-hearts', '5:100', '--touch-steps', '120', '--stop-cell=5,2');
  assert.match(blocked.out, /ABORT=touch-two-phase phase 1 would enter the stop or animated cell 5,2/);
  const anim = cli(BOARD, '--touch-two-phase', '--touch-hearts', '5:100', '--touch-steps', '120', '--animated=5,3');
  assert.match(anim.out, /ABORT=touch-two-phase phase 1 would enter the stop or animated cell 5,3/);
});

test('two-phase: refusals of the command line (plain board, raw log, no start)', () => {
  const noRaw = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', (() => { const f = path.join(fs.mkdtempSync(path.join(SCRATCH, 'touch88-')), 'b.txt'); fs.writeFileSync(f, BOARD.map(r => r.map(t => LETTERS[t]).join(' ')).join('\n') + '\n'); return f; })(), '--dry', '--touch-two-phase', '--touch-hearts=5:100', '--touch-steps=100'], { encoding: 'utf8' });
  assert.notStrictEqual(noRaw.status, 0); assert.match(noRaw.stdout + noRaw.stderr, /needs --raw-board-log/);
  const withStart = cli(BOARD, '--touch-two-phase', '--touch-hearts=5:100', '--touch-steps=100', '--start=1,1');
  assert.notStrictEqual(withStart.code, 0); assert.match(withStart.out, /no --start or --end/);
  const special = cli(BOARD.map(r => r.slice()), '--touch-two-phase', '--touch-hearts=5:100', '--touch-steps=100', '--first-combos=2+');   // plain: fine
  assert.strictEqual(special.code, 0, special.out);
});

// ---------------------------------------------------------------------------------------------------------------- work order 93, item 4: shields (issue #2)
// The boards are the real ones of 2026-12-15 and 2026-12-16 (phone/screenshots/gods-night/b: m144 BOSS bar 2 of 地獄級, m395 W2 of 贋造): the glass-shield cells are typed with --shield-cell.
const M144 = [[1, 3, 1, 2, 0, 0], [2, 5, 4, 2, 5, 4], [2, 4, 3, 4, 0, 4], [1, 4, 5, 1, 4, 0], [1, 3, 5, 3, 4, 2]];
const M144_SHIELDS = ['1,1', '2,1', '4,1', '5,1', '1,2', '3,2', '5,2', '1,3', '2,3', '4,3', '2,4', '4,4'];
const M395 = [[3, 4, 5, 1, 5, 3], [3, 2, 4, 2, 3, 2], [4, 4, 0, 5, 1, 5], [3, 5, 0, 0, 5, 2], [3, 0, 4, 2, 3, 0]];
const M395_SHIELDS = ['0,0', '5,0', '0,1', '4,1', '0,3', '0,4', '4,4'];
const shieldFlags = cells => cells.flatMap(c => ['--shield-cell', c]);
const withShield = out => {   // the board rows of the log with their `+` marks: {types, shields}
  const grab = key => [0, 1, 2, 3, 4].map(y => new RegExp(`^[[]TOS] ${key}${y}=(.*)$`, 'm').exec(out)[1].split(','));
  const split = rows => ({ types: rows.map(r => r.map(t => NAMES.indexOf(t.replace(/\+$/, '')))), shields: rows.flatMap((r, y) => r.map((t, x) => t.endsWith('+') ? `${x},${y}` : null)).filter(Boolean) });
  return { before: split(grab('BOARD_ROW')), after: split(grab('BOARD_AFTER_ROW')) };
};
const carry = (shields, route) => {   // the shield travels with the rune: where the shielded runes are after the route
  let at = new Set(shields);
  for (let i = 1; i < route.length; i++) {
    const a = `${route[i - 1].x},${route[i - 1].y}`, b = `${route[i].x},${route[i].y}`;
    const ha = at.has(a), hb = at.has(b);
    if (ha !== hb) { at.delete(ha ? a : b); at.add(ha ? b : a); }
  }
  return [...at].sort();
};

test('touch route: the held start rune is a glass rune (m395: 7 shielded runes, the route starts on 5,0): the padding is found with the shield rule clear_none', () => {
  const r = cli(M395, '--touch-route', '--touch-steps=60', '--touch-cols=1:34', '--shield-rule=clear_none', ...shieldFlags(M395_SHIELDS), '--start=5,0', '--first-combos=2+');
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /TOUCH_RESULT=1 column\(s\) 1:34\/34, \d+ of 60 cells, first batch \d+ combo\(s\) ok$/m);   // before: 1:2/34 ... MISS
  assert.match(r.out, /TOUCH_PADDING_SHIELD=/);
  assert.match(r.out, /SHIELD_RULE=clear_none/);
  assert.match(r.out, /SHIELD_RESULT=cleared 0 of 7 \(first batch 0\); rule clear_none ok/);
  assert.doesNotMatch(r.out, /MISS|ABORT/);
  const log = parseLog(r.out);
  assert.strictEqual(log.path[0].x === 5 && log.path[0].y === 0, true, 'the route starts on the glass rune');
  assert.deepStrictEqual(stepByStep(log.board, log.path), log.after, 'the padding returns every swap: the release board is the solver board');
  assert.ok(T.countTouches(log.path, 'enter')[1] >= 34);
});

test('touch route: a plan that cannot meet the touches still says MISS (the shield walk is no way round the budget)', () => {
  const r = cli(M395, '--touch-route', '--touch-steps=30', '--touch-cols=1:34', '--shield-rule=clear_none', ...shieldFlags(M395_SHIELDS), '--start=5,0', '--first-combos=2+');
  assert.match(r.out, /TOUCH_RESULT=.* MISS$/m);
});

test('two-phase with glass shields (m144: 12 shielded Heart and Dark runes, clear_none): the log carries SHIELD_RULE, SHIELD_CELLS of the original board, SHIELD_RESULT ok', () => {
  const r = cli(M144, '--touch-two-phase', '--touch-hearts', '0:100,1:100,5:0', '--touch-target', '100', '--touch-steps', '120', '--shield-rule=clear_none', ...shieldFlags(M144_SHIELDS), '--first-combos=3+');
  assert.strictEqual(r.code, 0, r.out);   // before: the verify step aborted or the lines were missing
  assert.doesNotMatch(r.out, /MISS|ABORT/);
  assert.match(r.out, /SHIELD_RULE=clear_none .*12 shielded rune/);
  assert.match(r.out, new RegExp(`SHIELD_CELLS=${M144_SHIELDS.join(' ')} [(]`));   // the cells of the ORIGINAL board (phase 1 moves them)
  assert.match(r.out, /SHIELD_RESULT=cleared 0 of 12 \(first batch 0\); rule clear_none ok$/m);
  assert.match(r.out, /TOUCH_SHIELD=12 glass-shield cell/);
  assert.match(r.out, /TOUCH_RESULT=.* ok$/m);
  const log = parseLog(r.out);
  const marks = withShield(r.out);
  assert.deepStrictEqual(marks.before.shields.sort(), M144_SHIELDS.slice().sort(), 'BOARD_ROW carries the + of the original shielded cells');
  assert.deepStrictEqual(marks.after.shields.sort(), carry(M144_SHIELDS, log.path), 'the + cells after the drag are where the shielded runes are after the WHOLE route (an independent walk)');
  assert.deepStrictEqual(stepByStep(M144, log.path), marks.after.types);
  const first = (/^\[TOS\] FIRST_WAVE_CLEARED=(.*)$/m.exec(r.out)[1] || '').split(' ').filter(Boolean);
  assert.deepStrictEqual(first.filter(c => marks.after.shields.includes(c)), [], 'no shielded rune is in the first batch');
  assert.strictEqual((r.out.match(/\bpath=/gi) || []).length, 1);
  assert.ok(r.out.trim().endsWith('[TOS] DRY_RUN=1 (no touch sent)'));
});

test('two-phase: --shield-rule without shield cells still writes SHIELD_RULE and SHIELD_RESULT (0 of 0); a bad --shield-cell is refused', () => {
  const r = cli(BOARD, '--touch-two-phase', '--touch-hearts', '5:100', '--touch-steps', '120', '--shield-rule=clear_none', '--first-combos=2+');
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /SHIELD_RULE=clear_none/);
  assert.match(r.out, /SHIELD_RESULT=cleared 0 of 0 \(first batch 0\); rule clear_none ok/);
  const bad = cli(BOARD, '--touch-two-phase', '--touch-hearts', '5:100', '--touch-steps', '120', '--shield-rule=clear_none', '--shield-cell', '9,9');
  assert.notStrictEqual(bad.code, 0);
  assert.match(bad.out, /--shield-cell/);
});

test('two-phase: a shielded rune on the farm route is only moved; clear_all is judged on the first batch of phase 2', () => {
  const r = cli(M144, '--touch-two-phase', '--touch-hearts', '0:100,1:100,5:0', '--touch-target', '100', '--touch-steps', '120', '--shield-rule=keep_one', ...shieldFlags(M144_SHIELDS), '--first-combos=3+');
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /SHIELD_RULE=keep_one/);
  assert.match(r.out, /SHIELD_RESULT=cleared \d+ of 12 \(first batch \d+\); rule keep_one ok$/m);
  const log = parseLog(r.out);
  assert.deepStrictEqual(withShield(r.out).after.shields.sort(), carry(M144_SHIELDS, log.path));
});

// ---------------------------------------------------------------------------------------------------------------- work order 93, item 3: a start on a portrait
test('start on a portrait: the start cell plays as the character rune (card colour, no shield), the route starts there, start and held rune stay out of the first batch', () => {
  const r = cli(M395, '--touch-route', '--touch-steps=60', '--touch-cols=1:34', '--shield-rule=clear_none', ...shieldFlags(M395_SHIELDS), '--start-portrait', '6', '--portrait-colour', 'd', '--first-combos=2+');
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /START_PORTRAIT=6 colour=Dark/);
  assert.match(r.out, /START_PORTRAIT_RESULT=.* ok$/m);
  assert.match(r.out, /BOARD_ROW0=Light\+,Dark,Heart,Fire,Heart,Dark$/m);   // 5,0 was a glass Light: now the plain Dark character rune
  assert.doesNotMatch(r.out, /SHIELD_CELLS=[^(]*5,0/);
  const log = parseLog(r.out);
  assert.deepStrictEqual(log.path[0], { x: 5, y: 0 });
  const first = (/^\[TOS\] FIRST_WAVE_CLEARED=(.*)$/m.exec(r.out)[1] || '').split(' ');
  assert.ok(!first.includes('5,0') && !first.includes(`${log.path[log.path.length - 1].x},${log.path[log.path.length - 1].y}`));
  assert.ok(T.countTouches(log.path, 'enter')[1] >= 34);
});

test('start on a portrait: refusals (no colour, bad slot, a typed --start, the two-phase route)', () => {
  assert.match(cli(M395, '--touch-route', '--touch-steps=60', '--start-portrait', '6').out, /--portrait-colour/);
  assert.match(cli(M395, '--touch-route', '--touch-steps=60', '--start-portrait', '9', '--portrait-colour', 'd').out, /--start-portrait N/);
  assert.match(cli(M395, '--touch-route', '--touch-steps=60', '--start-portrait', '6', '--portrait-colour', 'd', '--start=1,1').out, /no --start/);
  assert.match(cli(M144, '--touch-two-phase', '--touch-hearts', '5:100', '--touch-steps', '120', '--start-portrait', '6', '--portrait-colour', 'd').out, /--touch-route only/);
});

let failed = 0;
for (const { name, fn } of tests) {
  try { const left = fn(); console.log(typeof left === 'string' ? `SKIP ${name} :: ${left}` : 'ok   ' + name); } catch (error) { failed++; console.log('FAIL ' + name + '\n' + (error.stack || error)); }
}
console.log(`${tests.length - failed}/${tests.length} passed`);
process.exit(failed ? 1 : 0);
