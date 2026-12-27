'use strict';
// Work order 61, through the command line (--dry, --board): cells where a touch ends the move, the exact first-runes search inside the
// ladder, and the enhanced demand. Boards: phone/fixtures/relic (bar2, w2, w3 of the relic 多重分裂 run, 2026-12-10).
// Counts of work, never a clock: the work budget is the default 4 million states (--search-ms 0 turns the time cap off).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { Board, BoardSimulator } = require('../algorithm.js');

const AUTOSPIN = path.join(__dirname, 'autospin.js');
const FIX = path.join(__dirname, 'fixtures', 'relic');
const LETTERS = 'wfgldh';

// Work order 78: the offline solver searches are cached (phone/autospin-cache.js; FREEZE_CACHE=strict in run-tests.js).
const { runAutospin } = require('./autospin-cache');
const run = args => runAutospin(['--dry', ...args]);
const field = (out, re) => { const m = out.match(re); assert.ok(m, 'missing ' + re + '\n' + out.slice(-1500)); return m[1]; };
const lines = (out, re) => out.split(/\r?\n/).filter(l => re.test(l));

function plainGrid(file) {
  return fs.readFileSync(file, 'utf8').split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('#'))
    .map(r => r.split(/\s+/).map(t => LETTERS.indexOf(t[0])));
}
function replay(grid, pathText) {
  const b = new Board(6, 5); b.fromArray(grid);
  const pts = pathText.trim().split(/\s+/).map(s => s.split(',').map(Number));
  for (let i = 1; i < pts.length; i++) b.swap(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  return { pts, sim: BoardSimulator.resolve(b, {}) };
}

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const NOCAP = ['--search-ms=0'];

test('bar 2: 23 runes exactly, found by the solver itself (ExactRunesSearch in the ladder), route ends on a shot cell', async () => {
  const r = await run(['--board', path.join(FIX, 'bar2.board'), '--first-runes', '23', '--max-moves', '120', ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /TOUCH_ENDS_CELLS=0,0 1,0 2,0 3,0 4,0 5,0 0,4 1,4 2,4 3,4 4,4 5,4 /);
  const esc = lines(r.out, /\] ESCALATE /);
  assert.ok(esc.length >= 1 && /result=met/.test(esc[esc.length - 1]) && /ExactRunesSearch/.test(esc[esc.length - 1]), r.out);
  assert.strictEqual(Number(field(r.out, /SOLVE [^\n]* firstRunes=(\d+)/)), 23);
  assert.ok(!/ABORT=/.test(r.out), r.out);
  assert.ok(Number(field(r.out, /LADDER_WORK states=(\d+)/)) <= 4000000, 'default work budget');
  const grid = plainGrid(path.join(FIX, 'bar2.board'));
  const { pts, sim } = replay(grid, field(r.out, /\[TOS\] PATH=(.*)/));
  assert.strictEqual(sim.firstRunes, 23, 'independent replay');
  assert.ok(pts.slice(0, -1).every(p => p[1] >= 1 && p[1] <= 3), 'the route stays in rows 1 to 3 until its last step');
  assert.ok([0, 4].includes(pts[pts.length - 1][1]), 'the last step enters a shot row');
  assert.match(r.out, /TOUCH_ENDS_LAST=\d,[04] /);
  assert.ok(pts.length - 1 <= 120);
});

test('review 61 M: a plain --first-runes plan that a beam rung finds is the plan master played (the exact search runs only after the beam rungs)', async () => {
  // plain board, --first-runes 20: the first search misses, rung 300/60 meets it (master: 42 moves, 7 combos). The exact rung must not run.
  const r = await run(['--board', path.join(FIX, 'plain-b10.board'), '--first-runes', '20', '--workers', '1', '--search-states=600000', ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  const esc = lines(r.out, /\] ESCALATE /);
  assert.strictEqual(esc.length, 1, r.out);
  assert.match(esc[0], /beam=300 maxPath=60 result=met first=6 combos=7 moves=42 engine=DoraSolver\(beam=300,maxPath=60\)/);
  assert.ok(!/ExactRunesSearch/.test(r.out));
  assert.match(r.out, /SOLVE [^\n]* moves=42 first=6 [^\n]* firstRunes=20 combos=7/);
});

test('rung order: with TOUCH_ENDS cells the exact rung goes first; on a plain board the beam rungs run first and a miss names its engine', async () => {
  const bar = await run(['--board', path.join(FIX, 'bar2.board'), '--first-runes', '23', '--max-moves', '120', ...NOCAP]);
  const first = lines(bar.out, /\] ESCALATE /)[0];
  assert.match(first, /engine=ExactRunesSearch/, bar.out);
  const r = await run(['--board', path.join(FIX, 'plain-b10.board'), '--first-runes', '27', '--search-states=1200000', ...NOCAP]);
  const esc = lines(r.out, /\] ESCALATE /);
  // The beam is sharded per worker, so on few workers a beam rung may meet 27 and the ladder ends there (review 61 L):
  // the test must not depend on the machine. Either the exact rung comes after the four beam rungs, or a beam rung met the target.
  const exact = esc.findIndex(l => /engine=ExactRunesSearch/.test(l));
  const beam = exact < 0 ? esc : esc.slice(0, exact);
  assert.ok(beam.length >= 1 && beam.every(l => /engine=DoraSolver/.test(l)), esc.join('\n'));
  if (exact >= 0) {
    assert.strictEqual(exact, 4, esc.join('\n'));
    assert.match(esc[exact], /result=short no-plan engine=ExactRunesSearch/);
  } else {
    assert.match(esc[esc.length - 1], /result=met/, esc.join('\n'));
  }
});

test('bar 2 typed on the command line (--stop-rows 0,4) is the same as the s suffix in the board file', async () => {
  const plain = path.join(require('os').tmpdir(), 'wo61-bar2-plain.board');
  fs.writeFileSync(plain, fs.readFileSync(path.join(FIX, 'bar2.board'), 'utf8').replace(/ s\b|(?<=[a-z])s\b/g, ''));
  assert.ok(!/s/.test(fs.readFileSync(plain, 'utf8').replace(/#.*/g, '')), 'no s left in the plain file');
  const a = await run(['--board', plain, '--stop-rows', '0,4', '--first-runes', '23', '--max-moves', '120', ...NOCAP]);
  assert.strictEqual(a.code, 0, a.out);
  assert.match(a.out, /CELL_FLAGS_ROWS=888888\|000000\|000000\|000000\|888888/);
  assert.strictEqual(Number(field(a.out, /SOLVE [^\n]* firstRunes=(\d+)/)), 23);
  fs.unlinkSync(plain);
});

test('the route limit holds for the exact search: --max-moves 30 cannot reach 23 here and says so with the limit', async () => {
  const r = await run(['--board', path.join(FIX, 'bar2.board'), '--first-runes', '23', '--max-moves', '30', ...NOCAP]);
  assert.match(r.out, /NOT_FOUND after ladder/);
  assert.match(r.out, /route limit 30 moves from --max-moves/);
  assert.match(r.out, /ABORT=first-runes/);
  const moves = lines(r.out, /\] SOLVE /).map(l => Number(l.match(/ moves=(\d+)/)[1]));
  assert.ok(moves.every(m => m <= 30), r.out);
});

test('a pinned beam is not a proof: --beam switches the ladder off (and the exact search with it)', async () => {
  const r = await run(['--board', path.join(FIX, 'bar2.board'), '--first-runes', '23', '--beam', '200', ...NOCAP]);
  assert.match(r.out, /NOT_FOUND with pinned beam/);
  assert.ok(!/ExactRunesSearch/.test(r.out));
});

test('a count that colours rule out is reported at once, in plain words, without a search', async () => {
  const r = await run(['--board', path.join(FIX, 'bar2.board'), '--first-runes', '30', ...NOCAP]);
  assert.match(r.out, /NOT_FOUND by count: at most 29 runes can clear in the first batch/);
  assert.match(r.out, /ABORT=first-runes[^\n]*cannot be met: at most 29 runes/);
  assert.ok(!/ESCALATE/.test(r.out), 'no search ran');
});

test('relic wave 2: sticky runes (suffix s): the route may end on one and never passes through', async () => {
  const f = path.join(FIX, 'w2.board');
  const r = await run(['--board', f, '--max-moves', '40', ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /TOUCH_ENDS_CELLS=2,3 1,4 /);
  assert.match(r.out, /CELL_FLAGS_ROWS=000000\|000000\|000000\|008000\|080000/);
  const { pts } = replay(plainGrid(f), field(r.out, /\[TOS\] PATH=(.*)/));
  const sticky = new Set(['2,3', '1,4']);
  assert.ok(!sticky.has(pts[0].join(',')));
  assert.ok(pts.slice(1, -1).every(p => !sticky.has(p.join(','))));
});

test('a start on a cell where a touch ends the move is refused (nothing is sent)', async () => {
  const r = await run(['--board', path.join(FIX, 'w2.board'), '--start', '2,3']);
  assert.match(r.out, /ABORT=start-unpickable start=2,3/);
});

test('relic wave 3: the five enhanced colours clear in the first batch (board marks e), plain behaviour without the demand', async () => {
  const f = path.join(FIX, 'w3.board');
  const r = await run(['--board', f, '--first-wave-have-enhanced=w,f,g,l,d', '--max-moves', '120', ...NOCAP]);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /ENHANCED_CELLS=0,0:Water 1,0:Water 2,0:Water 0,1:Fire/);
  assert.match(r.out, /FIRST_WAVE_HAVE_ENHANCED_TARGET=Water:3 enhanced of 6,Fire:3 enhanced of 6,Wood:3 enhanced of 6,Light:3 enhanced of 6,Dark:3 enhanced of 5/);
  assert.match(r.out, /FIRST_WAVE_HAVE_ENHANCED_RESULT=Water:3,Fire:3,Wood:3,Light:3,Dark:3 ok/);
  assert.ok(!/ABORT=/.test(r.out), r.out);
  // the same board without the demand: no enhanced line at all (the board is encoded as before)
  const plain = await run(['--board', f, '--max-moves', '120', ...NOCAP]);
  assert.ok(!/ENHANCED/.test(plain.out), plain.out);
});

test('the enhanced demand names what is missing: no enhanced Wood marked, no enhanced rune at all', async () => {
  const noWood = path.join(require('os').tmpdir(), 'wo61-w3-nowood.board');
  fs.writeFileSync(noWood, fs.readFileSync(path.join(FIX, 'w3.board'), 'utf8').replace(/ge\b/g, 'g'));
  const r = await run(['--board', noWood, '--first-wave-have-enhanced=w,f,g,l,d', ...NOCAP]);
  assert.match(r.out, /ABORT=first-wave-have-enhanced-impossible no enhanced Wood rune is marked on the board \(the reader sees enhanced Water, Fire, Light, Dark and Heart; mark an enhanced Wood rune with --enhanced-cell x,y\)/);
  // ... and --enhanced-cell supplies it (several cells with +)
  const ok = await run(['--board', noWood, '--first-wave-have-enhanced=w,f,g,l,d', '--enhanced-cell=0,2+1,2+2,2', '--max-moves', '120', ...NOCAP]);
  assert.match(ok.out, /FIRST_WAVE_HAVE_ENHANCED_RESULT=[^\n]* ok/, ok.out);
  fs.unlinkSync(noWood);
});

test('unsupported combinations are refused in words (nothing is sent)', async () => {
  const f = path.join(FIX, 'w3.board');
  for (const extra of [['--first-combos', 'max'], ['--rearrange'], ['--convert', 'wood:3']]) {
    const r = await run(['--board', f, '--first-wave-have-enhanced=w', ...extra, ...NOCAP]);
    assert.match(r.out, /ABORT=first-wave-have-enhanced-unsupported not supported together with /, extra.join(' ') + '\n' + r.out);
  }
  const clash = await run(['--board', f, '--first-wave-have-enhanced=w', '--first-wave-no=w']);
  assert.match(clash.out, /ABORT=first-wave-have-enhanced-conflict/);
});

test('review 59 M2: NOT_FOUND names the max-path of the stage plan when that is the cap (--route-room), the move time otherwise', async () => {
  const FA5 = path.join(__dirname, 'fixtures', 'ladder-fa5-board.txt');
  const plan = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', '--beam=800', '--max-path=16', '--max-moves=16', '--route-room=120', '--ladder', ...NOCAP]);
  assert.match(plan.out, /NOT_FOUND after ladder/);
  assert.match(plan.out, /route limit 16 moves = the max-path of the stage plan \(the move time and the touch profile would allow 120\)/);
  assert.ok(!/from --max-moves \(move time/.test(plan.out), plan.out);
  const time = await run(['--board', FA5, '--clear-all=f', '--first-combos=5+', '--max-moves=16', ...NOCAP]);
  assert.match(time.out, /route limit 16 moves from --max-moves \(move time and touch profile\)/);
  const bad = await run(['--board', FA5, '--route-room=0']);
  assert.match(bad.out, /--route-room must be a whole number of cells/);
});

test('review 61 L, issue #149: an empty list of the planner with TOUCH_ENDS cells is no proof, and the wider searches run (they find 6 combos here)', async () => {
  const bar2 = ['--board', path.join(FIX, 'bar2.board'), '--max-moves', '60', '--search-states=300000', ...NOCAP];
  const r = await run([...bar2, '--first-combos', '8+']);
  assert.match(r.out, /PLANNER=failed reason=no-target-in-part /);
  assert.match(r.out, /ESCALATE [\s\S]*NOT_FOUND after ladder/);
  assert.ok(!/NOT_FOUND by count/.test(r.out) && !/wider search cannot change this/.test(r.out), r.out);
  const six = await run([...bar2, '--first-combos', '6+']);   // (before: refused without a search)
  assert.match(six.out, /SOLVE .* first=6 /);
  assert.ok(!/ABORT=/.test(six.out), six.out);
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
