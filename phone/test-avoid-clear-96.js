'use strict';
// Issue #96: a plan that clears a locked rune (--avoid-clear) is never better than a plan that clears none: in the ranking of a search that takes the most combos first (the ladder and the rungs of
// --total-combos=max), and in the combo policy, which starts with the plain search on such a board. The board is the recorded one of the issue: arena-t1/v2-now, all eight Wood runes locked.
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { Board, BoardSimulator, DoraSolver, planWorth } = require('../algorithm.js');
const { solveDoraParallel } = require('./parallel.js');

const LETTERS = 'wfgldh', WOOD = 2, LOCKED = 'gwdgdh/gfdglf/lghdgh/dhwfhg/fhwfgh';
const board = () => { const b = new Board(6, 5); b.fromArray(LOCKED.split('/').map(r => [...r].map(c => LETTERS.indexOf(c)))); return b; };
/** The locked runes that a plan clears in all batches: its path played on the board. */
function cleared(cells) {
  const b = board();
  for (let i = 1; i < cells.length; i++) b.swap(cells[i - 1].x, cells[i - 1].y, cells[i].x, cells[i].y);
  const sim = BoardSimulator.resolve(b, {});
  return { locked: sim.totalClearedByType[WOOD], combos: sim.totalCombos, first: sim.firstCombos };
}
const tests = [];
const test = (name, fn) => tests.push({ name, fn });

test('the worth of a plan: no number of combos makes a locked rune good', () => {
  assert.ok(planWorth(1, 0, 0, 0) > planWorth(15, 0, 30, 1) && planWorth(1, 0, 0, 1) > planWorth(15, 0, 30, 2));
  assert.strictEqual(planWorth(7, 0), 7);
});

test('a search that takes the most combos first: no locked rune, alone and with worker threads', async () => {
  const options = { beamWidth: 200, maxPath: 24, rankCombosFirst: true };
  const free = new DoraSolver(board(), options).solve();
  assert.ok(cleared(free.path).locked > 0 && free.worth === undefined, 'without the option: the most combos, and it needs Wood');
  for (const plan of [new DoraSolver(board(), { ...options, avoidClearTypes: [WOOD] }).solve(), await solveDoraParallel(board(), { ...options, avoidClearTypes: [WOOD] }, 3)]) {
    const said = cleared(plan.path);
    assert.deepStrictEqual([said.locked, said.combos], [0, plan.comboCount]);
    assert.ok(plan.comboCount >= 4 && plan.worth === plan.comboCount, `combos ${plan.comboCount}`);
  }
});

test('the combo policy on the board of the issue clears no locked rune, and its plan is not below the plain search', () => {
  const file = path.join(os.tmpdir(), `avoid-96-${process.pid}.txt`);
  fs.writeFileSync(file, LOCKED.split('/').map(r => [...r].join(' ')).join('\n') + '\n');
  const run = (...options) => spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--max-moves=120', '--search-ms=0', '--search-states=500000', '--avoid-clear=g', '--avoid-clear-penalty=99', ...options], { encoding: 'utf8' }).stdout;
  const plan = out => { assert.match(out, /DRY_RUN=1/); return cleared(/^\[TOS\] PATH=(.*)$/m.exec(out)[1].split(' ').map(c => ({ x: +c[0], y: +c[2] }))); };
  let policy, plain;
  try { policy = run('--combo-policy=auto'); plain = plan(run()); } finally { fs.unlinkSync(file); }
  const got = plan(policy);
  assert.match(policy, /AVOID_CLEAR_RESULT=Wood:0 locked_cleared=0 /);
  assert.match(policy, /POLICY step 1 target=constraints only result=met /);                              // the plain search first
  assert.match(policy, /POLICY step 2 .* result=short .*reason=the plan clears 3 locked rune\(s\), the best one so far 0/);   // 5+ in the first batch costs three locked runes
  assert.deepStrictEqual([got.locked, plain.locked], [0, 0]);
  assert.ok(got.combos > plain.combos || (got.combos === plain.combos && got.first > plain.first), JSON.stringify([got, plain]));
});

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log('ok   ' + name); }
    catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e && e.stack || e)); }
  }
  console.log(failed ? `FAILED ${failed} of ${tests.length}` : `PASS ${tests.length}`);
  process.exit(failed ? 1 : 0);
})();
