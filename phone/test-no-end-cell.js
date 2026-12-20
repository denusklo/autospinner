'use strict';
// Work order 105 (issue #73): --no-end-cell, a route may not END on a given cell (with --stop-cell on the same cell: the cell is never entered).
// CLI level on a board file (phone/fixtures/shocked/m3.board: the board of pot-1217 m3, shocked Heart 0,1 and shocked Light 4,2). Every run is sequential (--workers 1) and
// bounded by the work budget of the solver, no wall-clock assertion. Replay only: the phone was not used.
const assert = require('assert');
const path = require('path');
const { spawnSync } = require('child_process');

const AUTOSPIN = path.join(__dirname, 'autospin.js');
const BOARD = path.join(__dirname, 'fixtures', 'shocked', 'm3.board');
const SHOCKED = ['0,1', '4,2'];

function run(args, board = BOARD) {
  const r = spawnSync('node', [AUTOSPIN, '--board', board, '--dry', '--raw-board-log', '--workers', '1', ...args], { encoding: 'utf8', timeout: 150000 });
  assert.strictEqual(r.status, 0, r.stderr);
  const out = r.stdout;
  const route = (out.match(/^\[TOS\] PATH=(.*)$/m) || [null, ''])[1].split(' ').filter(Boolean);
  const abort = (out.match(/^\[TOS\] (ABORT=\S+)/m) || [])[1] || null;
  return { out, route, abort };
}

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

test('control: without the option the plan on m3 ENDS on the shocked Light 4,2 (the gap of issue #73), and never starts on or passes a stop cell', () => {
  const r = run(['--first-combos=3+', '--max-moves=32']);
  assert.strictEqual(r.abort, null);
  assert.strictEqual(r.route[r.route.length - 1], '4,2');
  assert.ok(r.out.includes('TOUCH_ENDS_LAST=4,2'));
  assert.ok(!r.out.includes('NO_END_CELLS='), 'no option, no new log line');
  assert.ok(r.out.includes('the route may END on one (the swap counts)'), 'the old text is unchanged without the option');
  assert.ok(!SHOCKED.some(c => r.route.slice(0, -1).includes(c)));
});

test('--no-end-cell: a plan is found and no shocked cell is entered (not at the start, not on the way, not at the end)', () => {
  const r = run(['--first-combos=3+', '--max-moves=32', '--no-end-cell=0,1+4,2']);
  assert.strictEqual(r.abort, null);
  assert.ok(r.route.length > 1);
  for (const c of SHOCKED) assert.ok(!r.route.includes(c), `the route enters ${c}: ${r.route.join(' ')}`);
  assert.ok(r.out.includes('NO_END_CELLS=0,1 4,2'));
  assert.ok(!r.out.includes('TOUCH_ENDS_LAST='));
  assert.ok(r.out.includes('SOLVE '), 'a plan');
  const combos = Number(/\bcombos=(\d+)/.exec(r.out)[1]);
  assert.ok(combos >= 3, 'the demand --first-combos=3+ is met: first=' + /\bfirst=(\d+)/.exec(r.out)[1]);
});

test('--no-end-cell alone (no --stop-cell) forbids only the end: the cell may be passed', () => {
  // m3 without stop flags; the cell 4,2 may be crossed but the route may not END on it
  const plain = require('fs').readFileSync(BOARD, 'utf8').replace(/s\b/g, '');
  const file = path.join(require('os').tmpdir(), `wo105-m3-${process.pid}.board`);
  require('fs').writeFileSync(file, plain);
  try {
    const r = run(['--first-combos=3+', '--max-moves=32', '--no-end-cell=4,2'], file);
    assert.strictEqual(r.abort, null);
    assert.notStrictEqual(r.route[r.route.length - 1], '4,2');
    assert.ok(r.out.includes('NO_END_CELLS=4,2'));
  } finally { require('fs').unlinkSync(file); }
});

test('--end on a --no-end-cell cell is refused at once, with its own reason', () => {
  const r = run(['--first-combos=3+', '--no-end-cell=4,2', '--end', '4,2']);
  assert.strictEqual(r.abort, 'ABORT=no-end-cell-end');
  assert.ok(!/^\[TOS\] PATH=/m.test(r.out), 'no plan is printed');
});

test('no route that avoids the end: the stop says so plainly (own reason, bounded search)', () => {
  const all = [];
  for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) all.push(`${x},${y}`);
  const r = run(['--no-end-cell=' + all.join('+'), '--first-combos=3+', '--beam', '60', '--max-path', '8']);
  assert.strictEqual(r.abort, 'ABORT=no-end-cell-route', r.out.slice(-600));
  assert.ok(r.out.includes('no touch sent'));
});

test('--rearrange: a --no-end-cell cell is not touched at all', () => {
  const r = run(['--rearrange', '--no-end-cell=0,1+4,2']);
  assert.ok(r.out.includes('NO_END_REARRANGE=0,1 4,2'), r.out.slice(-800));
});

let failed = 0;
for (const t of tests) {
  try { t.fn(); console.log('ok   ' + t.name); } catch (e) { failed++; console.log('FAIL ' + t.name + '\n     ' + String(e.message).split('\n')[0]); }
}
console.log(failed ? `${failed} of ${tests.length} FAILED` : `PASS ${tests.length}`);
process.exit(failed ? 1 : 0);
