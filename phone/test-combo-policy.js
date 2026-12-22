'use strict';
// Work order 70: the combo policy (autospin.js --combo-policy=auto) and --total-combos, on recorded boards.
// Boards: phone/fixtures/policy/*.board, taken from the plan logs of the recorded sessions (arena-1209, arena-t1) with the constraints of their
// waves: plain, colour shield (first-wave-have d,l), clear-all Fire, exact first-batch count 6, and a board where only a low floor exists
// (first batch 4 at most). Counts of work (states), never a clock: every run passes --search-ms=0 and a states budget. The puzzle policy is in
// test-puzzle-policy.js (own file: the puzzle search is the slowest part).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { Board, BoardSimulator } = require('../algorithm.js');

const AUTOSPIN = path.join(__dirname, 'autospin.js');
const FIX = path.join(__dirname, 'fixtures', 'policy');
const LETTERS = 'wfgldh';
const FAST_HOLD = 120, CONSERVATIVE = 23;
const BUDGET = ['--search-ms=0', '--search-states=2500000', '--workers=4'];

const board = name => path.join(FIX, name + '.board');
const letters = name => fs.readFileSync(board(name), 'utf8').split(/\r?\n/).filter(l => l.trim() && !l.startsWith('#'))
  .map(r => r.trim().split(/\s+/).map(t => LETTERS.indexOf(t[0])));

// Work order 78: the offline solver searches are cached (phone/autospin-cache.js; FREEZE_CACHE=strict in run-tests.js).
const { runAutospin } = require('./autospin-cache');
const run = args => runAutospin(['--dry', '--raw-board-log', '--work-log', ...args]);
const lines = (out, re) => out.split(/\r?\n/).filter(l => re.test(l));
const solve = out => {
  const m = out.match(/\[TOS\] SOLVE ms=\d+ .* moves=(\d+) first=(\d+) .* combos=(\d+)/);
  assert.ok(m, 'no SOLVE line\n' + out.slice(-1500));
  return { moves: +m[1], first: +m[2], combos: +m[3] };
};
// A fresh simulation of the route on the recorded board (not the search's own bookkeeping).
function replay(name, out) {
  const b = new Board(6, 5);
  b.fromArray(letters(name));
  const pts = out.match(/\[TOS\] PATH=(.*)/)[1].trim().split(/\s+/).map(s => s.split(',').map(Number));
  for (let i = 1; i < pts.length; i++) b.swap(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  return { pts, sim: BoardSimulator.resolve(b, {}) };
}
const policy = out => lines(out, /^\[TOS\] POLICY /);

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

// What the recorded live plan of each board had (first batch, total, moves): the policy must not give less.
const LIVE = { 'plain-t3': { first: 5, total: 8 }, 'shield-x7': { first: 5, total: 7 }, 'clearall-s7': { first: 5, total: 7 }, 'shield-w1a': { first: 5, total: 8 } };

test('plain board: the policy starts at 5+, climbs, keeps the best plan; no regression against the live plan; independent replay agrees', async () => {
  const r = await run(['--board', board('plain-t3'), '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, ...BUDGET]);
  assert.strictEqual(r.code, 0, r.out);
  const p = policy(r.out);
  assert.match(p[0], /^\[TOS\] POLICY auto kind=plain start=5 climb=yes total=yes floor ceiling=9\+ /, p[0]);
  assert.match(p[1], /^\[TOS\] POLICY step 1 target=first-combos=5\+ result=met /, p[1]);
  const steps = p.filter(l => /^\[TOS\] POLICY step /.test(l));
  assert.ok(steps.length >= 3, 'the climb has at least the 5+ step, one higher floor and the total step: ' + p.join('\n'));
  assert.match(steps[steps.length - 1], /target=total-combos=max first-combos=\d+\+ /, 'the last step is the total finisher and keeps the first batch that the climb reached (review 70 round 2)');
  // floors rise by one above the first batch of the best plan so far
  const floors = steps.map(l => l.match(/target=first-combos=(\d+)\+/)).filter(Boolean).map(m => +m[1]);
  assert.ok(floors.every((f, i) => i === 0 || f > floors[i - 1]), 'floors rise: ' + floors);
  const s = solve(r.out);
  assert.ok(s.first >= LIVE['plain-t3'].first && s.combos >= LIVE['plain-t3'].total, 'not below the live plan: ' + JSON.stringify(s));
  assert.ok(s.combos >= 7, 'a plain wave reaches 7 or more combos with 120 cells: ' + JSON.stringify(s));
  assert.ok(s.moves <= FAST_HOLD);
  const chosen = p.find(l => / chosen step /.test(l));
  assert.ok(chosen && chosen.includes(`first=${s.first} combos=${s.combos} moves=${s.moves} `), chosen);
  const { sim, pts } = replay('plain-t3', r.out);
  assert.strictEqual(sim.firstCombos, s.first);
  assert.strictEqual(sim.totalCombos, s.combos);
  assert.strictEqual(pts.length - 1, s.moves);
  assert.match(r.out, /\[TOS\] DRY_RUN=1 \(no touch sent\)\s*$/, 'DRY_RUN is the last line (turn.py parse_plan)');
  assert.ok(!/ABORT|MISS|WARNING|INFEASIBLE/i.test(p.join('\n')), 'POLICY lines look like no refusal to turn.py');
  assert.match(r.out, /SEARCH_WORK states=\d+ of 2500000/);
  assert.strictEqual(steps.filter(l => /target=total-combos=max/.test(l)).length, 1, 'without a plan floor there is one total step');
});

test('colour shield (first-wave-have d,l): its own constraints first, the climb keeps them, replay agrees', async () => {
  const r = await run(['--board', board('shield-x7'), '--first-wave-have=d,l', '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, ...BUDGET]);
  assert.strictEqual(r.code, 0, r.out);
  const p = policy(r.out);
  assert.match(p[0], /kind=colour-shield start=base /, p[0]);
  assert.match(p[1], /step 1 target=constraints only result=met /, p[1]);   // the plan of the old default first, then the typed floor (review 70 round 1, M2)
  assert.match(p[2], /step 2 target=first-combos=5\+ /, p[2]);
  const s = solve(r.out);
  assert.ok(s.first >= LIVE['shield-x7'].first && s.combos >= LIVE['shield-x7'].total, JSON.stringify(s));
  const { sim } = replay('shield-x7', r.out);
  assert.strictEqual(sim.firstCombos, s.first);
  assert.strictEqual(sim.totalCombos, s.combos);
  assert.ok(sim.firstClearedByType[4] > 0 && sim.firstClearedByType[3] > 0, 'Dark and Light clear in the first batch');
  assert.match(r.out, /FIRST_WAVE_HAVE_RESULT=.* ok/);
});

test('review 70 M2: colour shield wave relic-run w1a (first-wave-have d): the policy is not below what ONE typed 5+ finds in the same budget', async () => {
  const typed = await run(['--board', board('shield-w1a'), '--first-wave-have=d', '--first-combos=5+', `--max-moves=${FAST_HOLD}`, '--search-ms=0', '--search-states=4000000', '--workers=8']);
  assert.strictEqual(typed.code, 0, typed.out);
  const t = solve(typed.out);
  assert.ok(t.first >= 5 && t.combos >= 8, 'the typed floor finds the live plan or better: ' + JSON.stringify(t));
  const r = await run(['--board', board('shield-w1a'), '--first-wave-have=d', '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, '--search-ms=0', '--search-states=4000000', '--workers=8']);
  assert.strictEqual(r.code, 0, r.out);
  const p = policy(r.out);
  assert.match(p[1], /step 1 target=constraints only result=met /, p.join('\n'));
  assert.match(p[2], /step 2 target=first-combos=5\+ result=met /, p.join('\n'));
  const s = solve(r.out);
  assert.ok(s.first >= t.first && s.combos >= t.combos, `policy ${JSON.stringify(s)} against one typed 5+ ${JSON.stringify(t)}`);
  assert.ok(s.first >= LIVE['shield-w1a'].first && s.combos >= LIVE['shield-w1a'].total, JSON.stringify(s));
  const { sim } = replay('shield-w1a', r.out);
  assert.strictEqual(sim.firstCombos, s.first);
  assert.strictEqual(sim.totalCombos, s.combos);
  assert.ok(sim.firstClearedByType[4] > 0, 'Dark clears in the first batch');
});

test('clear-all Fire: the climb keeps every Fire rune in the first batch', async () => {
  const r = await run(['--board', board('clearall-s7'), '--clear-all=f', '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, ...BUDGET]);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(policy(r.out)[0], /kind=clear-all start=base /);
  const s = solve(r.out);
  assert.ok(s.first >= LIVE['clearall-s7'].first && s.combos >= LIVE['clearall-s7'].total, JSON.stringify(s));
  const { sim } = replay('clearall-s7', r.out);
  const fire = letters('clearall-s7').flat().filter(t => t === 1).length;
  assert.strictEqual(sim.firstClearedByType[1], fire, 'all ' + fire + ' Fire runes dissolve in the first batch');
  assert.strictEqual(sim.firstCombos, s.first);
  assert.strictEqual(sim.totalCombos, s.combos);
  assert.match(r.out, /CLEAR_ALL=Fire:\d+\/\d+ ok/);
});

test('a board where only a low floor exists (clear-all Fire inside 23 cells: first batch 3 at most): the policy keeps what its own constraints give, the 5+ floor is short, nothing below the plan floor is hidden', async () => {
  const r = await run(['--board', board('clearall-s7'), '--clear-all=f', '--combo-policy=auto', '--min-total-combos=9', `--max-moves=${CONSERVATIVE}`, '--search-ms=0', '--search-states=1500000', '--workers=4']);
  assert.strictEqual(r.code, 0, r.out);
  const p = policy(r.out);
  assert.match(p[0], /floor ceiling=6\+ plan floor=9 /, 'the plan floor is a total floor: it does not raise the first-batch ceiling (review 70 M3): ' + p[0]);
  assert.match(p[1], /step 1 target=constraints only result=met /, p[1]);
  assert.match(p[2], /step 2 target=first-combos=5\+ result=short /, p[2]);   // 5+ is not reachable with every Fire rune cleared inside 23 cells
  const steps = p.filter(l => /^\[TOS\] POLICY step /.test(l));
  const asked = steps.map(l => l.match(/target=first-combos=(\d+)\+/)).filter(Boolean).map(m => +m[1]);
  assert.strictEqual(new Set(asked).size, asked.length, 'a floor that was not met is not asked again: ' + asked);
  assert.ok(asked.every(f => f <= 6 || f === 5), 'no floor above the ceiling of 23 cells: ' + asked);
  assert.ok(steps.some(l => /target=first-combos=5\+ result=short /.test(l)), 'the 5+ floor is not reachable in 23 cells with every Fire rune cleared:\n' + p.join('\n'));
  const s = solve(r.out);
  assert.ok(s.moves <= CONSERVATIVE && s.first <= 4, JSON.stringify(s));
  // review 70 round 2, M1: below the plan floor, one more total step WITHOUT the first-batch floor (the first one keeps it); the better plan stays
  const totals = steps.filter(l => /target=total-combos=max/.test(l));
  assert.strictEqual(totals.length, 2, p.join('\n'));
  assert.match(totals[0], /target=total-combos=max first-combos=\d+\+ /);
  assert.match(totals[1], /target=total-combos=max result=/);
  assert.ok(!/first-combos/.test(totals[1].split('result=')[0]), totals[1]);
  assert.ok(p.some(l => /^\[TOS\] POLICY result is below the plan floor 9 total combos: combos=\d+ /.test(l)), p.join('\n'));
  assert.ok(p.some(l => / chosen step /.test(l)));
  const { sim } = replay('clearall-s7', r.out);
  assert.strictEqual(sim.firstClearedByType[1], letters('clearall-s7').flat().filter(t => t === 1).length);
  assert.ok(!/ABORT|MISS|WARNING|INFEASIBLE/i.test(p.join('\n')), p.join('\n'));
});

test('review 70 L3: with the wall cap of the tool the policy ends in time and prints the best plan so far (generous limit, no exact time)', async () => {
  const started = Date.now();
  const r = await run(['--board', board('plain-t3'), '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, '--search-ms=1500', '--workers=4']);
  const seconds = (Date.now() - started) / 1000;
  assert.strictEqual(r.code, 0, r.out);
  assert.ok(seconds < 30, 'the cap is checked between steps: ' + seconds + ' s');
  const s = solve(r.out);
  assert.ok(s.first >= 5 && s.combos >= 5, JSON.stringify(s));
  assert.ok(policy(r.out).some(l => / chosen step /.test(l)));
  assert.match(r.out, /\[TOS\] DRY_RUN=1 \(no touch sent\)\s*$/);
});

test('the ceiling follows the route limit: 6+ with 23 cells, 8+ with 40, 9+ with 120', async () => {
  for (const [limit, ceiling] of [[CONSERVATIVE, 6], [40, 8], [FAST_HOLD, 9]]) {
    // a tiny budget: only the header line matters here
    const r = await run(['--board', board('plain-t3'), '--combo-policy=auto', `--max-moves=${limit}`, '--search-ms=0', '--search-states=1', '--workers=2']);
    assert.match(policy(r.out)[0], new RegExp(`floor ceiling=${ceiling}\\+ `), policy(r.out)[0]);
    const s = solve(r.out);
    assert.ok(s.moves <= limit, `route limit ${limit}: ${s.moves}`);
  }
});

test('explicit targets and pins win: the output is the old output, with one POLICY off line', async () => {
  for (const pin of [['--first-combos=5+'], ['--total-combos=7+'], ['--beam=200'], ['--max-path=30'], ['--first-attr-combos=2+']]) {
    const plain = await run(['--board', board('plain-t3'), ...pin, ...BUDGET]);
    const pol = await run(['--board', board('plain-t3'), ...pin, '--combo-policy=auto', ...BUDGET]);
    assert.strictEqual(pol.code, plain.code, pin.join(' '));
    assert.deepStrictEqual(lines(pol.out, /^\[TOS\] PATH=/), lines(plain.out, /^\[TOS\] PATH=/), 'same route with ' + pin.join(' '));
    const p = policy(pol.out);
    assert.strictEqual(p.length, 1, p.join('\n'));
    assert.match(p[0], /^\[TOS\] POLICY off: .* pins the search$/, p[0]);
  }
  const off = await run(['--board', board('plain-t3'), '--combo-policy=off', ...BUDGET]);
  assert.deepStrictEqual(policy(off.out), ['[TOS] POLICY off (--combo-policy=off)']);
  // the exact-count wave of the recorded session: the typed count is an explicit target
  const exact = await run(['--board', board('exact-u1'), '--first-combos=6', '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, ...BUDGET]);
  assert.strictEqual(exact.code, 0, exact.out);
  assert.strictEqual(solve(exact.out).first, 6);
  assert.strictEqual(policy(exact.out).length, 1);
  assert.strictEqual(replay('exact-u1', exact.out).sim.firstCombos, 6);
  // --combo-policy needs auto or off, once
  const bad = await run(['--board', board('plain-t3'), '--combo-policy=on']);
  assert.match(bad.out, /ABORT=combo-policy/);
  // an unknown mode of the solver: the policy plans dry runs only (a live spin never reaches it)
});

test('the work budget is respected: states used stay inside the budget plus the overshoot of one step; a budget of 1 still gives a plan', async () => {
  const r = await run(['--board', board('clearall-s7'), '--clear-all=f', '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, '--search-ms=0', '--search-states=600000', '--workers=4']);
  const used = +r.out.match(/SEARCH_WORK states=(\d+) of 600000/)[1];
  assert.ok(used <= 600000 * 1.8, `used ${used} of 600000`);
  const steps = policy(r.out).filter(l => /^\[TOS\] POLICY step /.test(l));
  assert.ok(steps.length >= 1);
  steps.forEach(l => assert.ok(+l.match(/left=(\d+)/)[1] >= 0));
  const tiny = await run(['--board', board('plain-t3'), '--combo-policy=auto', `--max-moves=${FAST_HOLD}`, '--search-ms=0', '--search-states=1', '--workers=2']);
  assert.strictEqual(tiny.code, 0, tiny.out);
  assert.ok(solve(tiny.out).first >= 5, 'the first search already meets 5+ without the ladder');
  assert.match(tiny.out, /\[TOS\] DRY_RUN=1/);
});

test('--total-combos N+ is a floor with the ladder, max spends the budget on wider rungs and never gives less than the first search', async () => {
  const base = await run(['--board', board('plain-t3'), '--search-ms=0', '--workers=4', `--max-moves=${FAST_HOLD}`]);
  const max = await run(['--board', board('plain-t3'), '--total-combos=max', ...BUDGET, `--max-moves=${FAST_HOLD}`]);
  assert.ok(solve(max.out).combos >= solve(base.out).combos, 'max total is not below the plain search');
  assert.ok(lines(max.out, /^\[TOS\] TOTAL_RUNG beam=/).length >= 1);
  assert.match(max.out, /TOTAL_WORK states=\d+ of 2500000 ms=\d+ .*combos=\d+ start_combos=\d+/);
  const { sim } = replay('plain-t3', max.out);
  assert.strictEqual(sim.totalCombos, solve(max.out).combos);
  const floor = await run(['--board', board('plain-t3'), '--total-combos=7+', ...BUDGET, `--max-moves=${FAST_HOLD}`]);
  assert.ok(solve(floor.out).combos >= 7, floor.out.slice(-800));
  const impossible = await run(['--board', board('plain-t3'), '--total-combos=30+', '--search-ms=0', '--search-states=400000', '--workers=2']);
  // work order 112: 30 combos is ruled out by the colour counts (a proof, at once: no search); a count that the colours allow (8) but no route of 6 moves reaches is the search's own abort
  assert.match(impossible.out, /ABORT=total-combos-infeasible at most \d+ combo\(s\) on this board, required >=30/);
  assert.ok(!/ESCALATE|LADDER_WORK/.test(impossible.out), impossible.out);
  const short = await run(['--board', board('plain-t3'), '--total-combos=8+', '--search-ms=0', '--search-states=400000', '--workers=2', '--max-moves=6']);
  assert.match(short.out, /ABORT=total-combos combos=\d+ required>=8/);
  const bad = await run(['--board', board('plain-t3'), '--total-combos=abc']);
  assert.match(bad.out, /ABORT=total-combos use --total-combos N\+/);
});

(async () => {
  let failed = 0;
  for (const t of tests) {
    const started = Date.now();
    try { await t.fn(); console.log('PASS', t.name, `(${((Date.now() - started) / 1000).toFixed(1)} s)`); }
    catch (e) { failed++; console.log('FAIL', t.name, '\n', e && e.stack || e); }
  }
  console.log(failed ? `${failed} of ${tests.length} FAILED` : `All ${tests.length} combo policy tests passed`);
  process.exit(failed ? 1 : 0);
})();
