'use strict';
// Work order 59: the solver does not give up at the default search limit. A missed floor (first-combos, clear-all,
// first-wave-have/-no, first-runes, start/end) is retried by itself up a ladder of beam and maxPath inside one work budget.
// Counts of work (states), not clocks: every run here passes --search-ms 0 (no time cap) unless the test is about the cap.
// Board: arena battle 5 wave 4 of 2026-12-09 (phone/fixtures/ladder-fa5-board.txt); the user played 4+ because the default
// search said "infeasible" for 5+ and a wider search finds it.
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');
const { Board, BoardSimulator, DoraSolver, TargetPlanner } = require('../algorithm.js');

const AUTOSPIN = path.join(__dirname, 'autospin.js');
const FA5 = path.join(__dirname, 'fixtures', 'ladder-fa5-board.txt');
const LETTERS = 'wfgldh';

// Route limits in cells that turn.py / spin.sh compute for the default move time (5000 ms) and each touch profile
// (route_limit.max_moves, worst case: a turn on every cell, 150 ms spare; test_ladder.py checks these two numbers against the Python code).
const LIMIT_CONSERVATIVE = 23, LIMIT_FAST_HOLD = 120;

function run(args) {
  return new Promise(resolve => {
    const p = spawn(process.execPath, [AUTOSPIN, '--dry', ...args], { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '';
    p.stdout.on('data', d => { out += d; });
    p.stderr.on('data', d => { out += d; });
    p.on('close', code => resolve({ code, out }));
  });
}
const readLetters = file => fs.readFileSync(file, 'utf8').trim().split(/\r?\n/).map(r => r.trim().split(/\s+/).map(t => LETTERS.indexOf(t[0])));
const lines = (out, re) => out.split(/\r?\n/).filter(l => re.test(l));
const field = (out, re) => { const m = out.match(re); assert.ok(m, 'missing ' + re + '\n' + out.slice(-1200)); return m[1]; };

// Independent replay of a PATH= line: apply the drag, resolve, return the simulator result.
function replay(grid, pathText) {
  const b = new Board(6, 5);
  b.fromArray(grid);
  const pts = pathText.trim().split(/\s+/).map(s => s.split(',').map(Number));
  for (let i = 1; i < pts.length; i++) {
    assert.strictEqual(Math.abs(pts[i][0] - pts[i - 1][0]) + Math.abs(pts[i][1] - pts[i - 1][1]), 1, 'steps are orthogonal');
    b.swap(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  }
  return { pts, sim: BoardSimulator.resolve(b, {}) };
}

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const NOCAP = ['--search-ms=0'];

test('fa5 wave 4: 5+ with clear-all Fire is found without --beam or --max-path (the default search said infeasible)', async () => {
  const r = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  const esc = lines(r.out, /\] ESCALATE /);
  assert.ok(esc.length >= 1 && /result=met/.test(esc[esc.length - 1]), r.out);
  assert.match(r.out, /CLEAR_ALL=Fire:4\/4 ok/);
  assert.ok(!/ABORT=/.test(r.out), r.out);
  assert.match(r.out, /\[TOS\] DRY_RUN=1/);
  assert.ok(Number(field(r.out, /SOLVE [^\n]* first=(\d+)/)) >= 5);
  const { pts, sim } = replay(readLetters(FA5), field(r.out, /\[TOS\] PATH=(.*)/));
  assert.ok(sim.firstCombos >= 5, 'first-wave combos by an independent replay: ' + sim.firstCombos);
  assert.ok(sim.firstClearedByType[1] >= 4, 'all four Fire runes dissolve in the first batch');
  // work bound: a count of states, not a clock
  assert.ok(Number(field(r.out, /LADDER_WORK states=(\d+)/)) <= 4000000, 'default work budget');
  assert.ok(pts.length - 1 >= 1);
});

test('the ladder stops at the first plan that meets the floor (6+: several rungs, nothing after the success)', async () => {
  const r = await run(['--board', FA5, '--clear-all=f', '--first-combos=6+', ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  const esc = lines(r.out, /\] ESCALATE /);
  assert.ok(esc.length >= 2, 'the first rung does not reach 6+ here: ' + esc.join('\n'));
  esc.slice(0, -1).forEach(l => assert.match(l, /result=short/));
  assert.match(esc[esc.length - 1], /result=met/);
  assert.ok(r.out.indexOf(esc[esc.length - 1]) < r.out.indexOf('LADDER_WORK'), 'the work line follows the last rung');
  assert.match(r.out, /LADDER_WORK states=\d+ of 4000000 ms=\d+ result=found/);
  assert.ok(!/NOT_FOUND/.test(r.out));
  assert.ok(Number(field(r.out, /SOLVE [^\n]* first=(\d+)/)) >= 6);
  // the rungs are the ladder, in order
  const rungs = esc.map(l => l.match(/beam=(\d+) maxPath=(\d+)/).slice(1).map(Number));
  for (let i = 1; i < rungs.length; i++) assert.ok(rungs[i][0] >= rungs[i - 1][0], 'the beam never shrinks: ' + JSON.stringify(rungs));
});

test('a floor that the first search already meets runs no ladder and prints no ESCALATE line', async () => {
  for (const flags of [['--clear-all=f', '--first-combos=4+'], ['--first-combos=3+'], []]) {
    const r = await run(['--board', FA5, ...flags, ...NOCAP]);
    assert.strictEqual(r.code, 0, r.out);
    assert.ok(!/ESCALATE|LADDER|NOT_FOUND/.test(r.out), flags.join(' ') + '\n' + r.out);
  }
});

test('route limit, conservative (23 moves): never a longer route; says NOT_FOUND after the ladder', async () => {
  const r = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', `--max-moves=${LIMIT_CONSERVATIVE}`, '--search-states=1500000', ...NOCAP]);
  assert.match(r.out, new RegExp(`MAX_MOVES=${LIMIT_CONSERVATIVE} `));
  for (const l of [...lines(r.out, /\] ESCALATE /), ...lines(r.out, /\] SOLVE /)]) {
    if (/ moves=/.test(l)) assert.ok(Number(field(l, / moves=(\d+)/)) <= LIMIT_CONSERVATIVE, l);
  }
  for (const l of lines(r.out, /\] ESCALATE /)) assert.ok(Number(field(l, /maxPath=(\d+)/)) <= LIMIT_CONSERVATIVE, l);
  const pathLine = field(r.out, /\[TOS\] PATH=(.*)/);
  assert.ok(pathLine.trim().split(/\s+/).length - 1 <= LIMIT_CONSERVATIVE);
  // 5+ needs 50+ moves on this board: it is not found inside the limit; the message says the ladder ran and that the route limit stopped it
  assert.match(r.out, new RegExp(String.raw`NOT_FOUND after ladder to beam=\d+ maxPath=${LIMIT_CONSERVATIVE} \((work budget used|all rungs ran, budget left)\); route limit ${LIMIT_CONSERVATIVE} moves from --max-moves`));
  assert.match(r.out, /LADDER_WORK states=\d+ of 1500000 .* result=not-found/);
  assert.ok(!/NOT_FOUND by count|NOT_FOUND with pinned/.test(r.out));
  assert.match(r.out, /ABORT=first-combos/);
});

test('route limit, fast-hold (120 moves): the ladder may use the long route', async () => {
  const r = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', `--max-moves=${LIMIT_FAST_HOLD}`, ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, new RegExp(`MAX_MOVES=${LIMIT_FAST_HOLD} `));
  const moves = Number(field(r.out, /SOLVE [^\n]* moves=(\d+)/));
  assert.ok(moves > LIMIT_CONSERVATIVE && moves <= LIMIT_FAST_HOLD, 'moves ' + moves);
  assert.ok(Number(field(r.out, /SOLVE [^\n]* first=(\d+)/)) >= 5);
});

test('route limit also cuts a floor that has no ladder (default search, no demand)', async () => {
  const r = await run(['--board', FA5, '--max-moves=10', ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  assert.ok(Number(field(r.out, /SOLVE [^\n]* moves=(\d+)/)) <= 10);
  const bad = await run(['--board', FA5, '--max-moves=0']);
  assert.notStrictEqual(bad.code, 0);
  assert.match(bad.out, /--max-moves must be a whole number/);
});

test('explicit --beam / --max-path pin the search: no ladder', async () => {
  // beam 300 alone pins: the old behaviour (planner failed, abort), with a message that says it is not a proof
  const a = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', '--beam=300', ...NOCAP]);
  assert.ok(!/ESCALATE|LADDER_WORK|LADDER first/.test(a.out), a.out);
  assert.match(a.out, /NOT_FOUND with pinned beam=300 maxPath=60 \(.*no ladder ran, so this is not a proof/);
  assert.ok(!/NOT_FOUND after ladder/.test(a.out));
  assert.match(a.out, /ABORT=first-combos first=3 required=>=5/);
  // the commander's pinned replay still works and prints no ladder line
  const b = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', '--beam=600', '--max-path=90', ...NOCAP]);
  assert.strictEqual(b.code, 0, b.out);
  assert.ok(!/ESCALATE|LADDER_WORK|LADDER first|NOT_FOUND/.test(b.out), b.out);
  assert.ok(Number(field(b.out, /SOLVE [^\n]* first=(\d+)/)) >= 5);
  // --max-path alone pins too (and a pinned search may be told to stay short)
  const c = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', '--max-path=20', ...NOCAP]);
  assert.ok(!/ESCALATE|LADDER_WORK|LADDER first/.test(c.out), c.out);
  assert.match(c.out, /NOT_FOUND with pinned/);
});

test('work budget in states: the ladder stops when it is used, and says so', async () => {
  const r = await run(['--board', FA5, '--clear-all=f', '--first-combos=7+', '--search-states=700000', ...NOCAP]);
  assert.match(r.out, /LADDER_WORK states=(\d+) of 700000 ms=\d+ stopped_by=states result=not-found/);
  const used = Number(field(r.out, /LADDER_WORK states=(\d+)/));
  // The budget is checked between steps; the overshoot is at most one rung of one search.
  assert.ok(used <= 700000 * 1.6, 'states used ' + used);
  assert.match(r.out, /NOT_FOUND after ladder to beam=\d+ maxPath=\d+ \(work budget used\)/);
  const tiny = await run(['--board', FA5, '--clear-all=f', '--first-combos=7+', '--search-states=1', ...NOCAP]);
  assert.ok(!/ESCALATE/.test(tiny.out), 'no rung starts without budget');
  assert.match(tiny.out, /stopped_by=states/);
});

test('a demand that no arrangement can meet by count says so at once: no ladder, not "after ladder"', async () => {
  // five of every colour: at most one group of each colour, so seven separate combos cannot exist
  const rows = [];
  const flat = [...'wfgldh'.repeat(5)];
  let seed = 7;
  for (let i = flat.length - 1; i > 0; i--) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; const j = seed % (i + 1); [flat[i], flat[j]] = [flat[j], flat[i]]; }
  for (let y = 0; y < 5; y++) rows.push(flat.slice(y * 6, y * 6 + 6).join(' '));
  const f = path.join(os.tmpdir(), `ladder-count-${process.pid}.txt`);
  fs.writeFileSync(f, rows.join('\n'));
  const r = await run(['--board', f, '--first-combos=7+', ...NOCAP]);
  fs.unlinkSync(f);
  assert.ok(!/ESCALATE|LADDER/.test(r.out), r.out);
  assert.match(r.out, /NOT_FOUND by count: .*no-feasible-target/);
  assert.ok(!/NOT_FOUND after ladder/.test(r.out));
});

test('ladder lines never contain a word that turn.py reads as a refusal (ABORT, MISS, WARNING, INFEASIBLE, SETTLE_)', async () => {
  for (const flags of [['--clear-all=f', '--first-combos=6+'], ['--clear-all=f', '--first-combos=5+', '--max-moves=25', '--search-states=600000'], ['--clear-all=f', '--first-combos=5+', '--beam=300']]) {
    const r = await run(['--board', FA5, ...flags, ...NOCAP]);
    const ours = lines(r.out, /^\[TOS\] (LADDER|ESCALATE|NOT_FOUND|MAX_MOVES)/);
    assert.ok(ours.length >= 1, flags.join(' '));
    for (const l of ours) assert.ok(!/ABORT|MISS|WARNING|SETTLE_|did not settle|UNKNOWN_CELLS|INFEASIBLE/i.test(l), l);
  }
});

test('--ladder (stage plan): beam and max-path are the first search only, the ladder still runs and respects --max-moves', async () => {
  const flags = ['--board', FA5, '--clear-all=f', '--first-combos=5+', '--beam=800', '--max-path=16', '--max-moves=16', ...NOCAP, '--search-states=1500000'];
  const pinned = await run(flags);
  assert.match(pinned.out, /LADDER=off/);
  assert.ok(!/ESCALATE|LADDER_WORK/.test(pinned.out), pinned.out);
  const r = await run([...flags, '--ladder']);
  assert.match(r.out, /LADDER=on first search beam=800 maxPath=16/);
  const esc = lines(r.out, /\] ESCALATE /);
  assert.ok(esc.length >= 1, r.out);
  for (const l of esc) {
    assert.ok(Number(field(l, /beam=(\d+)/)) > 800, 'a rung that is not wider than the first search is skipped: ' + l);
    assert.ok(Number(field(l, /maxPath=(\d+)/)) <= 16, l);
  }
  assert.ok(Number(field(r.out, /SOLVE [^\n]* moves=(\d+)/)) <= 16);
  assert.match(r.out, /NOT_FOUND after ladder to beam=2000 maxPath=16 .*route limit 16 moves/);
  // with room (--max-moves 131) the same plan flags reach the floor
  const ok = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', '--beam=800', '--max-path=16', '--max-moves=131', '--ladder', ...NOCAP]);
  assert.strictEqual(ok.code, 0, ok.out);
  assert.ok(Number(field(ok.out, /SOLVE [^\n]* first=(\d+)/)) >= 5);
});

test('HaveSearch honours a deadline between steps (time cap of the ladder)', () => {
  const { HaveSearch } = require('../algorithm.js');
  const board = new Board(6, 5); board.fromArray(readLetters(path.join(__dirname, 'fixtures', 'have-c2-board.txt')));
  const mk = deadline => new HaveSearch(board, { haveBeamWidth: 4000, maxPath: 30, firstWaveHaveTypes: [0, 1, 2, 3, 4], deadline });
  const late = mk(Date.now() - 1);
  assert.strictEqual(late.solve(), null);
  assert.strictEqual(late.stats.stopped, 'time');
  assert.strictEqual(late.stats.states, 0);
  const free = mk(undefined);
  free.solve();
  assert.strictEqual(free.stats.stopped, null);
  assert.ok(free.stats.states > 1000);
});

test('DoraSolver counts its states, stops at maxStates between steps, and ranks combos first on request', () => {
  const grid = readLetters(FA5);
  const board = new Board(6, 5); board.fromArray(grid);
  const base = { beamWidth: 60, maxPath: 30, minFirstCombos: 4 };
  const plain = new DoraSolver(board, base);
  const a = plain.solve();
  assert.ok(plain.stats.states > 0 && plain.stats.stopped === null);
  const half = Math.floor(plain.stats.states / 2);
  const capped = new DoraSolver(board, { ...base, maxStates: half });
  capped.solve();
  assert.strictEqual(capped.stats.stopped, 'states');
  assert.ok(capped.stats.states >= half && capped.stats.states < half + 60 * 4, 'stops at the step end: ' + capped.stats.states);
  // Same beam, same states: the combo-first pick has at least as many total combos, and with equal combos not more moves.
  const ranked = new DoraSolver(board, { ...base, rankCombosFirst: true });
  const b = ranked.solve();
  assert.strictEqual(ranked.stats.states, plain.stats.states, 'ranking does not change which states are searched');
  assert.ok(b.firstCombos >= 4 && a.firstCombos >= 4);
  assert.ok(b.comboCount >= a.comboCount, `combos ${b.comboCount} >= ${a.comboCount}`);
  if (b.comboCount === a.comboCount) assert.ok(b.moves.length <= a.moves.length);
  // a deadline in the past stops before the first step
  const late = new DoraSolver(board, { ...base, deadline: Date.now() - 1 });
  late.solve();
  assert.strictEqual(late.stats.stopped, 'time');
});

test('TargetPlanner counts its routing states and stops at maxStates', () => {
  const board = new Board(6, 5); board.fromArray(readLetters(FA5));
  const open = new TargetPlanner(board, { minFirstCombos: 4, beamWidth: 60, maxPath: 30 });
  open.solve();
  assert.ok(open.stats.states > 0);
  const capped = new TargetPlanner(board, { minFirstCombos: 5, beamWidth: 100, maxPath: 40, maxStates: 3000 });
  const res = capped.solve();
  assert.strictEqual(capped.stats.stopped, 'states');
  assert.ok(capped.stats.states >= 3000 && capped.stats.states < 3000 + 100 * 4);
  assert.strictEqual(res.workStates, capped.stats.states);
});

(async () => {
  let failed = 0, next = 0;
  // Work order 60: the tests start their own solver processes and share no state, so three run at a time (the file took 80 s one by one).
  // The in-process tests have no await: they finish at once when their turn comes.
  const worker = async () => {
    while (next < tests.length) {
      const t = tests[next++];
      const t0 = Date.now();
      try { await t.fn(); console.log(`ok   ${t.name} (${((Date.now() - t0) / 1000).toFixed(1)} s)`); }
      catch (e) { failed++; console.log(`FAIL ${t.name}\n${e.stack}`); }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  console.log(failed ? `${failed} FAILED` : `all ${tests.length} ladder tests passed`);
  process.exit(failed ? 1 : 0);
})();
