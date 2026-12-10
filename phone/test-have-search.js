'use strict';
// Work order 47 (backlog A2b): five-colour --first-wave-have search (HaveSearch in algorithm.js, used by phone/autospin.js).
// The two boards are the saved misses of arena battle 5 wave 5 (phone/fixtures/have-c2-board.txt, have-c3-board.txt).
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');
const { Board, BoardSimulator, HaveSearch, CELL_FLAGS } = require('../algorithm.js');

const AUTOSPIN = path.join(__dirname, 'autospin.js');
const FIX = path.join(__dirname, 'fixtures');
const LETTERS = 'wfgldh';
const ALL5 = [0, 1, 2, 3, 4];

function run(args) {
  return new Promise(resolve => {
    const t0 = Date.now();
    const p = spawn(process.execPath, [AUTOSPIN, '--dry', ...args], { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '';
    p.stdout.on('data', d => { out += d; });
    p.stderr.on('data', d => { out += d; });
    p.on('close', code => resolve({ code, out, ms: Date.now() - t0 }));
  });
}

function readLetters(file) {
  return fs.readFileSync(file, 'utf8').trim().split(/\r?\n/).map(r => r.trim().split(/\s+/).map(t => LETTERS.indexOf(t[0])));
}

// Independent replay of a PATH= line: apply the drag, resolve, return the simulator result.
function replay(grid, pathText, opts = {}) {
  const b = new Board(6, 5);
  b.fromArray(grid);
  const pts = pathText.trim().split(/\s+/).map(s => s.split(',').map(Number));
  for (let i = 1; i < pts.length; i++) {
    assert.strictEqual(Math.abs(pts[i][0] - pts[i - 1][0]) + Math.abs(pts[i][1] - pts[i - 1][1]), 1, 'steps are orthogonal');
    b.swap(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  }
  return { pts, sim: BoardSimulator.resolve(b, opts) };
}

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const field = (out, re) => { const m = out.match(re); assert.ok(m, 'missing ' + re + '\n' + out.slice(-800)); return m[1]; };

for (const name of ['c2', 'c3']) {
  test(`saved board ${name}: five colours dissolve in the first batch, work bound`, async () => {
    const file = path.join(FIX, `have-${name}-board.txt`);
    const r = await run(['--board', file, '--first-wave-have=w,f,g,l,d']);
    assert.strictEqual(r.code, 0, r.out);
    assert.match(r.out, /engine=HaveSearch\(/);
    // Deterministic work bound (states generated), not a clock: measured about 230000, natural cap 480000;
    // 350000 fails on a slowdown in work that the natural cap would still allow (review 47).
    assert.ok(Number(field(r.out, /HAVE_SEARCH_STATES=(\d+)/)) <= 350000, 'states');
    assert.match(r.out, /FIRST_WAVE_HAVE_RESULT=.* ok/);
    const { pts, sim } = replay(readLetters(file), field(r.out, /\[TOS\] PATH=(.*)/));
    assert.ok(pts.length - 1 <= 30, 'move limit');
    for (const t of ALL5) assert.ok(sim.firstClearedByType[t] > 0, 'colour ' + t + ' dissolves in the first batch');
    console.log(`    ${name}: ${field(r.out, /(SOLVE ms=\d+ [^\n]*)/)}`);
  });
}

test('too few runes: one line, exit code 4, no search', async () => {
  const rows = readLetters(path.join(FIX, 'have-c3-board.txt'));
  let keep = 2;
  const text = rows.map(r => r.map(t => {
    if (t === 2 && keep-- <= 0) return 'w';   // leave 2 Wood
    return LETTERS[t];
  }).join(' ')).join('\n');
  const f = path.join(os.tmpdir(), `have-few-${process.pid}.txt`);
  fs.writeFileSync(f, text);
  const r = await run(['--board', f, '--first-wave-have=w,f,g,l,d']);
  fs.unlinkSync(f);
  assert.strictEqual(r.code, 4, r.out);
  const lines = r.out.split(/\r?\n/).filter(l => /first-wave-have-too-few/.test(l));
  assert.strictEqual(lines.length, 1);
  assert.match(lines[0], /need 3 Wood, board has 2: play a setup turn/);
  assert.ok(!/SOLVE /.test(r.out), 'no search ran');
  assert.ok(!/HAVE_SEARCH_STATES/.test(r.out), 'no search ran');
});

test('sealed column 5: plan keeps every colour dissolving', async () => {
  const text = fs.readFileSync(path.join(FIX, 'have-c3-board.txt'), 'utf8').trim().split(/\r?\n/)
    .map(l => l.trim().replace(/(\S)$/, '$1*')).join('\n');
  const f = path.join(os.tmpdir(), `have-sealed-${process.pid}.txt`);
  fs.writeFileSync(f, text);
  const r = await run(['--board', f, '--first-wave-have=w,f,g,l,d']);
  fs.unlinkSync(f);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /SEALED_COLS=\[5\]/);
  assert.match(r.out, /engine=HaveSearch\(/);
  const { sim } = replay(readLetters(path.join(FIX, 'have-c3-board.txt')), field(r.out, /\[TOS\] PATH=(.*)/), { sealedColumns: [5] });
  for (const t of ALL5) assert.ok(sim.firstClearedByType[t] > 0, 'colour ' + t);
  assert.ok(sim.groups.every(g => g.cells.every(([x]) => x !== 5)), 'nothing dissolves in the sealed column');
});

test('one and two colours do not use HaveSearch', async () => {
  const f = path.join(FIX, 'have-c3-board.txt');
  const [one, two] = await Promise.all([
    run(['--board', f, '--first-wave-have=w']),
    run(['--board', f, '--first-wave-have=w,f']),
  ]);
  for (const r of [one, two]) {
    assert.strictEqual(r.code, 0, r.out);
    assert.ok(!/HaveSearch/.test(r.out), r.out);
    assert.match(r.out, /engine=DoraSolver|engine=TargetPlanner/);
    assert.match(r.out, /FIRST_WAVE_HAVE_RESULT=.* ok/);
  }
});

// Direct class tests: constraints (start, end, move limit, hash cell, first-wave-no).
function mkBoard(file) { const b = new Board(6, 5); b.fromArray(readLetters(file)); return b; }

test('HaveSearch honours --start, --end and the move limit', () => {
  const board = mkBoard(path.join(FIX, 'have-c3-board.txt'));
  const base = { firstWaveHaveTypes: ALL5, maxPath: 36, haveBeamWidth: 3000 };
  const s1 = new HaveSearch(board, { ...base, startCells: [{ x: 1, y: 4 }], endCells: [{ x: 4, y: 3 }] }).solve();
  assert.ok(s1, 'plan with start 1,4 and end 4,3');
  assert.deepStrictEqual([s1.startX, s1.startY], [1, 4]);
  assert.deepStrictEqual(s1.path[s1.path.length - 1], { x: 4, y: 3 });
  const s2 = new HaveSearch(board, { ...base, maxPath: 12 }).solve();
  assert.strictEqual(s2, null, 'no plan within 12 moves');
  const s3 = new HaveSearch(board, { ...base, startCells: [{ x: 1, y: 4 }], avoidEndCells: [{ x: 4, y: 3 }] }).solve();
  assert.ok(s3 && !(s3.path[s3.path.length - 1].x === 4 && s3.path[s3.path.length - 1].y === 3), 'avoid end cell');
});

test('HaveSearch: hash cell (NO_PICKUP|NO_SWAP) is never entered', () => {
  const board = mkBoard(path.join(FIX, 'have-c2-board.txt'));
  const flags = Array.from({ length: 5 }, () => Array(6).fill(0));
  flags[2][1] = CELL_FLAGS.NO_PICKUP | CELL_FLAGS.NO_SWAP;
  const sol = new HaveSearch(board, { firstWaveHaveTypes: ALL5, flags, maxPath: 36, haveBeamWidth: 4000 }).solve();
  assert.ok(sol, 'a plan exists with the hash cell');
  assert.ok(!sol.path.some(p => p.x === 1 && p.y === 2), 'path avoids the hash cell');
});

test('HaveSearch: first-wave-no colour stays out of the first batch', () => {
  const board = mkBoard(path.join(FIX, 'have-c3-board.txt'));
  const sol = new HaveSearch(board, { firstWaveHaveTypes: [0, 1, 3], firstWaveNoTypes: [5], maxPath: 30, haveBeamWidth: 4000 }).solve();
  assert.ok(sol, 'a plan exists');
  assert.strictEqual(sol.firstClearedByType[5], 0, 'Heart does not dissolve first');
});

test('CLI: avoid-clear, first-wave-no and end cell hold (3 colours)', async () => {
  const f = path.join(FIX, 'have-c3-board.txt');
  const [a, b, c] = await Promise.all([
    run(['--board', f, '--first-wave-have=w,f,l', '--avoid-clear=d']),
    run(['--board', f, '--first-wave-have=w,f,l', '--first-wave-no=h']),
    run(['--board', f, '--first-wave-have=w,f,l', '--end=5,0']),
  ]);
  for (const r of [a, b, c]) { assert.strictEqual(r.code, 0, r.out); assert.match(r.out, /engine=HaveSearch\(/); }
  assert.ok(replay(readLetters(f), field(a.out, /\[TOS\] PATH=(.*)/)).sim.firstClearedByType[4] === 0, 'Dark not cleared');
  assert.ok(replay(readLetters(f), field(b.out, /\[TOS\] PATH=(.*)/)).sim.firstClearedByType[5] === 0, 'Heart not cleared');
  const pts = replay(readLetters(f), field(c.out, /\[TOS\] PATH=(.*)/)).pts;
  assert.deepStrictEqual(pts[pts.length - 1], [5, 0]);
});

test('CLI: a combo target sends the run to the old solver (strict refusal of HaveSearch)', async () => {
  const r = await run(['--board', path.join(FIX, 'have-c3-board.txt'), '--first-wave-have=w,f,l', '--first-combos', '4', '--workers', '2']);
  assert.strictEqual(r.code, 0, r.out);
  assert.ok(!/HaveSearch/.test(r.out), r.out);
});

test('CLI: --convert does not trigger the too-few abort', async () => {
  const rows = fs.readFileSync(path.join(FIX, 'have-c3-board.txt'), 'utf8').trim().split('\n');
  const f = path.join(os.tmpdir(), `have-conv-${process.pid}.txt`);
  let keep = 2;
  fs.writeFileSync(f, rows.map(r => r.trim().split(/\s+/).map(t => (t === 'g' && keep-- <= 0 ? 'w' : t)).join(' ')).join(String.fromCharCode(10)));
  const r = await run(['--board', f, '--first-wave-have=w,f,g,l,d', '--convert=g:5', '--max-path=6']);
  fs.unlinkSync(f);
  assert.ok(!/too-few/.test(r.out), r.out);
});

(async () => {
  let failed = 0;
  const outcome = new Map();
  const runOne = async t => { try { await t.fn(); } catch (e) { outcome.set(t, e); } };
  // Phase 1: the three single-thread solves in parallel (they have a time limit); phase 2: tests that start the
  // multi-worker ordinary solver or must answer fast; phase 3: direct class tests.
  const phase1 = tests.filter(t => /^saved board|^sealed/.test(t.name));
  const phase2 = tests.filter(t => /^too few|^one and two|^CLI/.test(t.name));
  const phase3 = tests.filter(t => /^HaveSearch/.test(t.name));
  await Promise.all(phase1.map(runOne));
  await Promise.all(phase2.map(runOne));
  for (const t of phase3) await runOne(t);
  for (const t of tests) {
    if (outcome.has(t)) { failed++; console.log(`not ok - ${t.name}
${outcome.get(t).stack}`); } else console.log(`ok - ${t.name}`);
  }
  console.log(failed ? `FAIL ${failed}/${tests.length}` : `PASS ${tests.length}`);
  process.exit(failed ? 1 : 0);
})();
