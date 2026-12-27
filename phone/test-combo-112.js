'use strict';
// Work order 112 (issue #7): 8 or more combos inside the route limit, and the exact combo count.
// Boards: six recorded boards of the arena session of 2026-12-15 (phone/fixtures/combo8/, rune letters only):
//   w6a w6c w6e w6f2 = the last wave of battle 5 (the >=8 combo shield; the tool found 6 or 7 and the operator played three stall moves),
//   b1w4a b2w4a      = wave 4 of battles 1 and 2 (the exact 6 combo shield; on b2w4a the tool said first=3 and played a plain move).
// Counts of work (states), not clocks: every run here passes --search-ms=0 (no time cap). The solver runs are cached (phone/autospin-cache.js).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { Board, BoardSimulator, DoraSolver, computeMaxTotalCombosBound } = require('../algorithm.js');
const { runAutospin } = require('./autospin-cache');

const FIX = name => path.join(__dirname, 'fixtures', 'combo8', name + '.txt');
const LETTERS = 'wfgldh';
const LIMIT = '--max-moves=32';   // the route limit of the arena session (move time 1500 ms profile): all the recorded runs say MAX_MOVES=32
const NOCAP = '--search-ms=0';
const run = args => runAutospin(['--dry', ...args]);
const readLetters = file => fs.readFileSync(file, 'utf8').split(/\r?\n/).map(r => r.trim()).filter(r => r && !r.startsWith('#')).map(r => r.split(/\s+/).map(t => LETTERS.indexOf(t[0])));
const field = (out, re) => { const m = out.match(re); assert.ok(m, 'missing ' + re + '\n' + out.slice(-1500)); return m[1]; };
const board = name => { const b = new Board(6, 5); b.fromArray(readLetters(FIX(name))); return b; };

// Independent replay of a PATH= line on the ORIGINAL board: the swaps one by one, then every batch (no skyfall).
function replay(name, out) {
  const b = board(name);
  const pts = field(out, /\[TOS\] PATH=(.*)/).trim().split(/\s+/).map(s => s.split(',').map(Number));
  for (let i = 1; i < pts.length; i++) {
    assert.strictEqual(Math.abs(pts[i][0] - pts[i - 1][0]) + Math.abs(pts[i][1] - pts[i - 1][1]), 1, 'steps are orthogonal');
    b.swap(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  }
  return { moves: pts.length - 1, sim: BoardSimulator.resolve(b, {}) };
}

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

// ---- 8 or more combos (--total-combos 8+) ----
for (const [name, wide] of [['w6a', true], ['w6c', true], ['w6e', true], ['w6f2', false]]) {
  test(`${name}: --total-combos=8+ finds 8 combos inside 32 moves${wide ? ' (the ladder of work order 59 stops at 7: a wide rung finds it)' : ' (the ladder finds it; no wide rung runs and the plan is the plan of before)'}`, async () => {
    const r = await run(['--board', FIX(name), '--total-combos=8+', LIMIT, NOCAP]);
    assert.strictEqual(r.code, 0, r.out);
    assert.match(r.out, /\[TOS\] DRY_RUN=1/);
    assert.ok(!/ABORT=/.test(r.out), r.out);
    const { moves, sim } = replay(name, r.out);
    assert.ok(sim.totalCombos >= 8, 'total combos by an independent replay: ' + sim.totalCombos);
    assert.ok(moves <= 32, 'inside the route limit: ' + moves);
    assert.strictEqual(Number(field(r.out, /SOLVE [^\n]* combos=(\d+)/)), sim.totalCombos);
    const wideLines = r.out.split(/\r?\n/).filter(l => /\] WIDE_RUNG /.test(l));
    if (wide) {
      assert.ok(/result=not-found/.test(field(r.out, /(\] LADDER_WORK [^\n]*)/)), 'the ladder alone misses: ' + r.out);
      assert.ok(wideLines.length >= 1 && /result=met/.test(wideLines[wideLines.length - 1]), r.out);
      wideLines.slice(0, -1).forEach(l => assert.match(l, /result=short/));
      assert.match(r.out, /engine=DoraSolver\(beam=\d+,maxPath=32,wide\) after ladder/);
      assert.match(r.out, /\] WIDE_WORK states=\d+ of 4000000 ms=\d+ result=found/);
      assert.ok(Number(field(r.out, /WIDE_WORK states=(\d+)/)) < 4000000, 'bounded by the work budget');
    } else {
      assert.strictEqual(wideLines.length, 0, 'a plan of the ladder is never replaced by a wide rung');
      assert.match(r.out, /\] LADDER_WORK states=\d+ of 4000000 ms=\d+ result=found/);
      assert.match(r.out, /engine=DoraSolver\(beam=1200,maxPath=32\) after ladder/);
    }
  });
}

// ---- an exact total (--total-combos N) ----
for (const name of ['w6a', 'w6c', 'w6e', 'w6f2']) {
  test(`${name}: --total-combos=6 gives EXACTLY 6 combos in all batches (independent replay),`, async () => {
    const r = await run(['--board', FIX(name), '--total-combos=6', LIMIT, NOCAP]);
    assert.strictEqual(r.code, 0, r.out);
    assert.ok(!/ABORT=/.test(r.out), r.out);
    assert.match(r.out, /\] TOTAL_COMBOS_TARGET=6 \(exactly; the colour counts allow at most \d+ combos in all batches: Water:\d+ /);
    const { moves, sim } = replay(name, r.out);
    assert.strictEqual(sim.totalCombos, 6, 'exactly 6 in all batches: ' + sim.totalCombos);
    assert.ok(moves <= 32);
    assert.match(r.out, /\] TOTAL_COMBOS_RESULT=6\/6 replay first=\d+ later=\d+ in \d+ batch\(es\) \(runes on the board only; skyfall not counted[^\n]* ok/);
    assert.strictEqual(Number(field(r.out, /SOLVE [^\n]* combos=(\d+)/)), 6);
  });
}

test('an exact count that the longest route would overshoot: --total-combos=4 stops at 4 where the plain search goes to 7', async () => {
  const exact = await run(['--board', FIX('w6a'), '--total-combos=4', LIMIT, NOCAP]);
  const floor = await run(['--board', FIX('w6a'), '--total-combos=4+', LIMIT, NOCAP]);
  assert.strictEqual(exact.code, 0, exact.out);
  assert.strictEqual(floor.code, 0, floor.out);
  assert.strictEqual(replay('w6a', exact.out).sim.totalCombos, 4);
  assert.ok(replay('w6a', floor.out).sim.totalCombos >= 6, 'the floor keeps the best plan of the search (more than 4): ' + floor.out.slice(-600));
  assert.match(exact.out, /TOTAL_COMBOS_RESULT=4\/4 replay .* ok/);
});

// ---- the exact 6 combo shield ----
for (const name of ['w6a', 'w6c', 'w6e', 'w6f2', 'b1w4a', 'b2w4a']) {
  test(`${name}: --first-combos=6 --total-combos=6 = 6 combos in the first batch and NO combo after it (a cascade of the plan's own runes would break an exact shield)`, async () => {
    const r = await run(['--board', FIX(name), '--first-combos=6', '--total-combos=6', LIMIT, NOCAP]);
    assert.strictEqual(r.code, 0, r.out);
    assert.ok(!/ABORT=/.test(r.out), r.out);
    const { moves, sim } = replay(name, r.out);
    assert.strictEqual(sim.firstCombos, 6, 'first batch');
    assert.strictEqual(sim.totalCombos, 6, 'no combo after the first batch');
    assert.strictEqual(sim.chains, 1, 'one batch only');
    assert.ok(moves <= 32);
    assert.match(r.out, /TOTAL_COMBOS_RESULT=6\/6 replay first=6 later=0 in 1 batch\(es\)/);
  });
}

test('the old exact first-batch flag alone can overshoot by its own cascade (w6a: first=6, total=7): the reason for --total-combos N', async () => {
  const r = await run(['--board', FIX('w6a'), '--first-combos=6', LIMIT, NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  const { sim } = replay('w6a', r.out);
  assert.strictEqual(sim.firstCombos, 6);
  assert.ok(sim.totalCombos > 6, 'a cascade follows: ' + sim.totalCombos);
});

test('b2w4a: --first-combos=6 (the board where the tool said first=3 and a stall move was played) finds exactly 6 in the first batch after the ladder missed', async () => {
  const r = await run(['--board', FIX('b2w4a'), '--first-combos=6', LIMIT, NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /\] LADDER_WORK states=\d+ of 4000000 ms=\d+ result=not-found/);
  assert.match(r.out, /\] WIDE_RUNG beam=6000 maxPath=32 result=met first=6 /);
  assert.ok(!/ABORT=/.test(r.out), r.out);
  const { sim, moves } = replay('b2w4a', r.out);
  assert.strictEqual(sim.firstCombos, 6);
  assert.ok(moves <= 32);
});

test('b2w4a: a wide rung that the time cap cut and that still met the demand says stopped_by=time (issue #78), and the plan is the same', async () => {
  // Nothing waits for the cap here: the clock of the solver jumps over it when the rung has printed its line.
  const late = `const log = console.log, now = Date.now; let ahead = 0; Date.now = () => now() + ahead;
    console.log = (...a) => { log(...a); if (/WIDE_RUNG .*result=met/.test(a[0])) ahead = 36e5; }; require(${JSON.stringify(path.join(__dirname, 'autospin.js'))});`;
  const args = ['--dry', '--board', FIX('b2w4a'), '--first-combos=6', LIMIT];
  const cut = spawnSync(process.execPath, ['-e', late, 'autospin', ...args, '--search-ms=600000'], { encoding: 'utf8' });
  assert.strictEqual(cut.status, 0, cut.stdout + cut.stderr);
  assert.match(cut.stdout, /\] WIDE_RUNG beam=6000 maxPath=32 result=met first=6 /);
  assert.match(cut.stdout, /\] WIDE_WORK states=\d+ of 4000000 ms=\d+ stopped_by=time result=found/);
  const r = await run([...args.slice(1), NOCAP]);
  assert.match(r.out, /\] WIDE_WORK states=\d+ of 4000000 ms=\d+ result=found/);
  assert.strictEqual(field(cut.stdout, /\[TOS\] PATH=(.*)/).trim(), field(r.out, /\[TOS\] PATH=(.*)/).trim());
});

test('b1w4a: --first-combos=6 is found by the first search: no ladder and no wide rung (a plan that exists today is the same)', async () => {
  const r = await run(['--board', FIX('b1w4a'), '--first-combos=6', LIMIT, NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  assert.ok(!/LADDER|WIDE_|ESCALATE/.test(r.out), r.out);
  assert.strictEqual(replay('b1w4a', r.out).sim.firstCombos, 6);
});

// ---- the demand is impossible: its own reason, at once ----
test('negative: 9 combos on a board whose colour counts allow 8 = ABORT=total-combos-infeasible at once (no search, no touch)', async () => {
  for (const flag of ['--total-combos=9+', '--total-combos=9']) {
    const r = await run(['--board', FIX('w6a'), flag, LIMIT, NOCAP]);
    assert.match(r.out, /\] NOT_FOUND by count: the colour counts allow at most 8 combos in all batches \(Water:6 Fire:2 Wood:7 Light:5 Dark:3 Heart:7;/);
    assert.match(r.out, /\] ABORT=total-combos-infeasible at most 8 combo\(s\) on this board, required (>=|exactly )9 \(no touch sent\)/);
    assert.ok(!/ESCALATE|LADDER|WIDE_|SOLVE |DRY_RUN/.test(r.out), 'no search ran: ' + r.out);
  }
});

test('negative: a count that the colours allow but no route of 3 moves reaches: the search says so, bounded by the work budget (not a proof)', async () => {
  const r = await run(['--board', FIX('w6a'), '--total-combos=8+', '--max-moves=3', NOCAP]);
  assert.match(r.out, /\] LADDER_WORK states=\d+ of 4000000 ms=\d+ result=not-found/);
  assert.match(r.out, /\] WIDE_WORK states=\d+ of 4000000 ms=\d+ result=not-found/);
  assert.match(r.out, /\] NOT_FOUND after ladder and wide rungs to beam=20000 maxPath=3 .*route limit 3 moves/);
  assert.match(r.out, /\] ABORT=total-combos combos=\d+ required>=8 \(no touch sent/);
  assert.ok(Number(field(r.out, /WIDE_WORK states=(\d+)/)) <= 4000000);
});

test('negative: an exact count that no route of 3 moves gives is an abort with the exact word', async () => {
  const r = await run(['--board', FIX('w6a'), '--total-combos=8', '--max-moves=3', NOCAP]);
  assert.match(r.out, /\] ABORT=total-combos combos=\d+ required=exactly 8 \(no touch sent/);
  assert.ok(!/TOTAL_COMBOS_RESULT/.test(r.out) || !/ok$/m.test(field(r.out, /(\] TOTAL_COMBOS_RESULT=[^\n]*)/)));
});

test('the flag syntax: N+, N, max are valid; 0, 100, N++ and words are refused with the usage line', async () => {
  for (const bad of ['--total-combos=0', '--total-combos=100', '--total-combos=8++', '--total-combos=many']) {
    const r = await run(['--board', FIX('w6a'), bad, LIMIT, NOCAP]);
    assert.match(r.out, /\] ABORT=total-combos use --total-combos N\+ \(at least N combos in all waves\), --total-combos N \(exactly N\) or --total-combos max \(no touch sent\)/, bad + '\n' + r.out);
  }
});

// ---- in-process checks ----
test('computeMaxTotalCombosBound: runes per colour / 3 (2 for --2-match colours), frozen runes and a no-solvable colour give none', () => {
  const b = board('w6a');
  const bound = computeMaxTotalCombosBound(b, {});
  assert.deepStrictEqual(bound.counts, [6, 2, 7, 5, 3, 7]);
  assert.strictEqual(bound.bound, 2 + 0 + 2 + 1 + 1 + 2);
  assert.strictEqual(computeMaxTotalCombosBound(b, { twoMatch: [1] }).bound, 2 + 1 + 2 + 1 + 1 + 2);
  assert.strictEqual(computeMaxTotalCombosBound(b, { noSolvableTypes: [5] }).bound, 2 + 0 + 2 + 1 + 1);
  const f = board('w6a'); f.set(0, 0, 6);   // FROZEN
  assert.strictEqual(computeMaxTotalCombosBound(f, {}).counts[0], 5);
});

test('the bound holds: no recorded plan has more combos than the colour counts allow (all six boards, the best plans of this file)', async () => {
  for (const name of ['w6a', 'w6c', 'w6e', 'w6f2']) {
    const r = await run(['--board', FIX(name), '--total-combos=8+', LIMIT, NOCAP]);
    assert.ok(replay(name, r.out).sim.totalCombos <= computeMaxTotalCombosBound(board(name), {}).bound);
  }
});

test('DoraSolver: the new options at their off values change nothing (same path, same score, same work); exact total qualifies only N', () => {
  const b = board('w6a');
  const base = { beamWidth: 300, maxPath: 24, rankCombosFirst: true };
  const plain = new DoraSolver(b, base), p = plain.solve();
  const off = new DoraSolver(b, { ...base, minTotalCombos: 0, exactTotalCombos: false, steerFirstCombos: 0 }), o = off.solve();
  assert.deepStrictEqual(o.path, p.path);
  assert.strictEqual(o.score, p.score);
  assert.strictEqual(off.stats.states, plain.stats.states);
  const ex = new DoraSolver(b, { ...base, minTotalCombos: 3, exactTotalCombos: true }), e = ex.solve();
  assert.strictEqual(e.comboCount, 3);
  assert.strictEqual(BoardSimulator.resolve(e.board.clone(), {}).totalCombos, 3);
  const fl = new DoraSolver(b, { ...base, minTotalCombos: 3 }), f = fl.solve();
  assert.ok(f.comboCount >= 3);
});

(async () => {
  let failed = 0, next = 0;
  // The tests start their own solver processes and share no state: three run at a time.
  const worker = async () => {
    while (next < tests.length) {
      const t = tests[next++];
      const t0 = Date.now();
      try { await t.fn(); console.log(`ok   ${t.name} (${((Date.now() - t0) / 1000).toFixed(1)} s)`); }
      catch (e) { failed++; console.log(`FAIL ${t.name}\n${e.stack}`); }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  console.log(failed ? `${failed} FAILED` : `all ${tests.length} combo tests passed`);
  process.exit(failed ? 1 : 0);
})();
