'use strict';
// Work order 86 (A): --dissolve-later x,y with --first-wave-no X (the shocked-rune defenders of the arena, 2026-12-14).
// Real boards: arena-1214 battle 1 wave 4 (波羅斯, shocked Light 5,0) and battle 2 wave 2 (琳叩斯, shocked Dark 3,4), read by the commander from the
// frames (phone/fixtures/dissolve-later/*.board) with the route that WON on the phone (*.route). Counts of work only: no clock is asserted
// (--search-ms=0 turns the wall-clock cap of the solver off; the work budget is the default 4 million states).
// The result of the solver is checked by a SECOND, independent simulation: the marked rune is cursed in a copy of the board, and
// BoardSimulator.resolve reports curseViolated when a cursed rune dissolves in any batch (the batch itself comes from the groups of batch 1).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { Board, BoardSimulator, CELL_FLAGS, CURSE_BASE } = require('../algorithm.js');
const { trackMarks, stallInfo, DissolveLaterSearch } = require('./dissolve-later.js');

const AUTOSPIN = path.join(__dirname, 'autospin.js');
const FIX = path.join(__dirname, 'fixtures', 'dissolve-later');
const LETTERS = 'wfgldh';
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];

const run = args => new Promise(resolve => {
  const p = spawn(process.execPath, [AUTOSPIN, '--dry', '--search-ms=0', ...args], { stdio: ['ignore', 'pipe', 'pipe'] });
  let out = '';
  p.stdout.on('data', d => { out += d; });
  p.stderr.on('data', d => { out += d; });
  p.on('close', code => resolve({ code, out }));
});
const field = (out, re) => { const m = out.match(re); assert.ok(m, 'missing ' + re + '\n' + out.slice(-1800)); return m[1]; };

function readGrid(file) {
  return fs.readFileSync(file, 'utf8').split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('#'))
    .map(r => r.split(/\s+/).map(t => LETTERS.indexOf(t[0])));
}
const cellsOf = text => text.trim().split(/\s+/).map(s => s.split(',').map(Number));
function dragBoard(grid, pts) {
  const b = new Board(6, 5); b.fromArray(grid);
  for (let i = 1; i < pts.length; i++) b.swap(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  return b;
}
/** The independent judgement: the marked rune is cursed on the drag board; the first batch is the first `firstCombos` groups of the full resolve. */
function independent(grid, pts, mark, banned) {
  const b = dragBoard(grid, pts);
  const [mx, my] = mark;
  const plain = BoardSimulator.resolve(b.clone(), {});
  const firstCells = plain.groups.slice(0, plain.firstCombos).flatMap(g => g.cells.map(([x, y]) => x + ',' + y));
  const c = b.clone(); c.set(mx, my, CURSE_BASE + b.get(mx, my));
  const cursed = BoardSimulator.resolve(c, {});
  return {
    dissolves: cursed.curseViolated,
    notInFirst: !firstCells.includes(mx + ',' + my),
    bannedFirst: banned.some(t => plain.firstClearedByType[t] > 0),
    firstCombos: plain.firstCombos, combos: plain.totalCombos,
  };
}

const CASES = [
  { name: 'b1w4c (波羅斯, shocked Light 5,0)', board: 'b1w4c', mark: [5, 0], banned: 3, letter: 'l' },
  { name: 'b2w2 (琳叩斯, shocked Dark 3,4)', board: 'b2w2', mark: [3, 4], banned: 4, letter: 'd' },
];

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

for (const c of CASES) {
  const file = path.join(FIX, c.board + '.board');
  const grid = readGrid(file);
  const route = cellsOf(fs.readFileSync(path.join(FIX, c.board + '.route'), 'utf8'));

  test(`${c.name}: the route that won on the phone scores ok in the simulation (replay)`, () => {
    const marks = [{ x: c.mark[0], y: c.mark[1] }];
    assert.ok(!route.some(p => p[0] === c.mark[0] && p[1] === c.mark[1]), 'the winning route never enters the marked cell');
    const t = trackMarks(dragBoard(grid, route), marks, {});
    assert.ok(t.batchOf[0] >= 2, 'marked rune dissolves in batch ' + t.batchOf[0]);
    assert.ok(!t.firstTypes.includes(c.banned), 'batch 1 colours ' + t.firstTypes);
    const ind = independent(grid, route, c.mark, [c.banned]);
    assert.deepStrictEqual([ind.dissolves, ind.notInFirst, ind.bannedFirst], [true, true, false]);
  });

  test(`${c.name}: the flag finds its own route that passes the simulation and the independent check`, async () => {
    const r = await run(['--board', file, '--dissolve-later', c.mark.join(','), '--first-wave-no', c.letter, '--max-moves', '10']);   // the winning routes had 9 and 10 moves
    assert.strictEqual(r.code, 0, r.out);
    assert.match(r.out, new RegExp(`DISSOLVE_LATER_CELLS=${c.mark.join(',')} `));
    assert.match(r.out, new RegExp(`DISSOLVE_LATER_RESULT=${c.mark.join(',')}:batch[2-9] of \\d+ batches, batch 1 colours [A-Za-z+]+ \\(no skyfall assumed\\) ok`));
    assert.match(r.out, new RegExp(`FIRST_WAVE_NO_RESULT=${NAMES[c.banned]}:0 ok`));
    assert.ok(!/ABORT=|MISS/.test(r.out), r.out);
    assert.match(r.out, /engine=DissolveLaterSearch\(moves<=\d+\)/);
    const pts = cellsOf(field(r.out, /\[TOS\] PATH=(.*)/));
    assert.ok(!pts.some(p => p[0] === c.mark[0] && p[1] === c.mark[1]), 'the route never enters the marked cell');
    const ind = independent(grid, pts, c.mark, [c.banned]);
    assert.deepStrictEqual([ind.dissolves, ind.notInFirst, ind.bannedFirst], [true, true, false], 'independent simulation');
    assert.strictEqual(ind.combos, Number(field(r.out, /SOLVE [^\n]* combos=(\d+)/)));
    // the search is not worse than the hand route that won (total combos of the same simulation): the extra rungs exist for this
    const won = independent(grid, route, c.mark, [c.banned]).combos;
    assert.ok(ind.combos >= won, `found ${ind.combos} combos, the winning route had ${won}`);
    assert.ok(Number(field(r.out, /DISSOLVE_LATER_WORK states=(\d+)/)) <= 4000000, 'inside the default work budget');
  });
}

test('a plan with the marked rune in the first batch, or never dissolving, is judged MISS (the plain stall move of battle 1 wave 4)', () => {
  const grid = readGrid(path.join(FIX, 'b1w4c.board'));
  const mark = { x: 5, y: 0 };
  // a board in which the marked rune sits in a first-batch group: batch 1
  const g2 = grid.map(r => r.slice());
  g2[0][3] = 3; g2[0][4] = 3;   // Light, Light, Light in row 0 with the marked 5,0
  const first = trackMarks(dragBoard(g2, cellsOf('0,4 0,3')), [mark], {});
  assert.strictEqual(first.batchOf[0], 1);
  // a marked rune that is alone of its colour never dissolves
  const lone = grid.map(r => r.map(v => (v === 3 ? 0 : v)));
  lone[0][5] = 3;
  assert.strictEqual(trackMarks(dragBoard(lone, cellsOf('0,4 0,3')), [mark], {}).batchOf[0], 0);
  // the judgement of the search: ok needs batch >= 2 AND no banned colour in batch 1
  const search = new DissolveLaterSearch(dragBoard(grid, []), { marks: [mark], firstWaveNoTypes: [3], flags: Array.from({ length: 5 }, (_, y) => Array.from({ length: 6 }, (_, x) => (x === 5 && y === 0 ? CELL_FLAGS.NO_SWAP | CELL_FLAGS.NO_PICKUP : 0))) });
  assert.strictEqual(search.check(dragBoard(g2, cellsOf('0,4 0,3'))).ok, false);
});

test('stall: fewer than 3 runes of the marked colour: a line the operator can act on, no plan, ABORT (battle 1 wave 4 first board: 2 Light)', async () => {
  const stall = path.join(FIX, 'b1w4-stall.board');
  const r = await run(['--board', stall, '--dissolve-later', '5,0', '--first-wave-no', 'l']);
  assert.match(r.out, /DISSOLVE_LATER_STALL=5,0 Light:2\/3 \(the board has 2 Light runes and a group needs 3: the marked rune cannot dissolve this turn\)/);
  assert.match(r.out, /DISSOLVE_LATER_RESULT=5,0:stall MISS/);
  assert.match(r.out, /ABORT=dissolve-later-stall no damage is possible this turn: play a STALL move instead \(run again without --dissolve-later, keep --first-wave-no/);
  assert.ok(!/\[TOS\] SOLVE |PATH=|DRY_RUN=1/.test(r.out), 'no plan is printed');
  // the stall move itself: the same board without the flag, first batch without Light
  const move = await run(['--board', stall, '--first-wave-no', 'l', '--stop-cell', '5,0']);
  assert.match(move.out, /FIRST_WAVE_NO_RESULT=Light:0 ok/);
  assert.match(move.out, /DRY_RUN=1/);
});

test('no route inside the route limit: NOT_FOUND, result MISS, ABORT (never a plan that misses)', async () => {
  const r = await run(['--board', path.join(FIX, 'b1w4c.board'), '--dissolve-later', '5,0', '--first-wave-no', 'l', '--max-moves', '3']);
  assert.match(r.out, /NOT_FOUND no route of at most 3 moves dissolves 5,0 in batch 2 or later with no Light in batch 1 \(every rung ran: none exists inside this route length\)/);
  assert.match(r.out, /DISSOLVE_LATER_RESULT=5,0:none MISS/);
  assert.match(r.out, /ABORT=dissolve-later no route found \(no touch sent/);
  assert.ok(!/DRY_RUN=1|PATH=/.test(r.out), r.out);
  // a budget that ends the search is said, and is not called a proof
  const cut = await run(['--board', path.join(FIX, 'b1w4c.board'), '--dissolve-later', '5,0', '--first-wave-no', 'l', '--search-states=2000']);
  assert.match(cut.out, /stopped_by=states/);
  assert.match(cut.out, /ABORT=dissolve-later no route found/);
  assert.match(cut.out, /the states limit of the search was reached: not a proof/);
});

test('a route limit is kept: --max-moves 8 gives a plan of at most 8 moves', async () => {
  const r = await run(['--board', path.join(FIX, 'b1w4c.board'), '--dissolve-later', '5,0', '--first-wave-no', 'l', '--max-moves', '8']);
  assert.strictEqual(r.code, 0, r.out);
  assert.ok(Number(field(r.out, /SOLVE [^\n]* moves=(\d+)/)) <= 8);
  assert.match(r.out, /DISSOLVE_LATER_RESULT=5,0:batch[2-9] .* ok/);
});

test('other demands still hold on top: --first-combos 2+ and --first-wave-no both met, or reported', async () => {
  const r = await run(['--board', path.join(FIX, 'b2w2.board'), '--dissolve-later', '3,4', '--first-wave-no', 'd', '--first-combos', '3+']);
  assert.strictEqual(r.code, 0, r.out);
  assert.ok(Number(field(r.out, /SOLVE [^\n]* first=(\d+)/)) >= 3, r.out);
  assert.match(r.out, /DISSOLVE_LATER_RESULT=3,4:batch[2-9] .* ok/);
  assert.match(r.out, /FIRST_WAVE_NO_RESULT=Dark:0 ok/);
});

test('--combo-policy=auto: its own kind, one step, the same plan result', async () => {
  const r = await run(['--board', path.join(FIX, 'b2w2.board'), '--dissolve-later', '3,4', '--first-wave-no', 'd', '--combo-policy=auto']);
  assert.strictEqual(r.code, 0, r.out);
  assert.match(r.out, /POLICY auto kind=dissolve-later/);
  assert.match(r.out, /POLICY step 1 target=constraints only result=met/);
  assert.match(r.out, /DISSOLVE_LATER_RESULT=3,4:batch[2-9] .* ok/);
});

test('conflicts and bad input: unsupported modes abort, a bad cell is an error, a priority mark on the cell is dropped', async () => {
  const board = path.join(FIX, 'b2w2.board');
  const rearr = await run(['--board', board, '--dissolve-later', '3,4', '--rearrange']);
  assert.match(rearr.out, /ABORT=dissolve-later-unsupported --rearrange cannot be combined with --dissolve-later/);
  const bad = await run(['--board', board, '--dissolve-later', '6,4']);
  assert.match(bad.out, /--dissolve-later must be "col,row" with col 0-5 and row 0-4/);
  assert.notStrictEqual(bad.code, 0);
  // an electric mark on the cell (a first-batch priority of the old mechanic) must not pull the rune into batch 1
  const marked = fs.readFileSync(board, 'utf8').split('\n').map((l, i, a) => l).join('\n');
  const tmp = path.join(require('os').tmpdir(), 'wo86-priority-' + process.pid + '.board');
  const rows = marked.split(/\r?\n/).filter(l => l && !l.startsWith('#')).map(l => l.split(' '));
  rows[4][3] = rows[4][3] + '^';
  fs.writeFileSync(tmp, rows.map(r => r.join(' ')).join('\n') + '\n');
  try {
    const r = await run(['--board', tmp, '--dissolve-later', '3,4', '--first-wave-no', 'd']);
    assert.match(r.out, /DISSOLVE_LATER_PRIORITY=3,4 had a first-batch priority/);
    assert.match(r.out, /DISSOLVE_LATER_RESULT=3,4:batch[2-9] .* ok/);
  } finally { fs.rmSync(tmp, { force: true }); }
});

test('review 86 round 2 (Medium): the colour of the marked rune must be in --first-wave-no, else ABORT (a plan could dissolve it in batch 1 and still say ok)', async () => {
  // the board of the review: a plan without the ban puts Light in batch 1
  const tmp = path.join(require('os').tmpdir(), 'wo86-ban-' + process.pid + '.board');
  fs.writeFileSync(tmp, ['l l l w f l', 'h d f g g g', 'w f h d w l', 'f w d h f l', 'd h w f h d'].join('\n') + '\n');
  try {
    const bad = await run(['--board', tmp, '--dissolve-later', '5,0', '--max-moves', '6']);
    assert.match(bad.out, /ABORT=dissolve-later-colour the marked rune at 5,0 is Light and its colour is not in --first-wave-no/);
    assert.match(bad.out, /Add --first-wave-no=l/);
    assert.ok(!/DRY_RUN=1|PATH=|DISSOLVE_LATER_RESULT/.test(bad.out), bad.out);
    const wrong = await run(['--board', tmp, '--dissolve-later', '5,0', '--first-wave-no', 'd', '--max-moves', '6']);   // another colour banned: still refused
    assert.match(wrong.out, /ABORT=dissolve-later-colour/);
    const ok = await run(['--board', tmp, '--dissolve-later', '5,0', '--first-wave-no', 'l', '--max-moves', '6']);
    assert.ok(!/ABORT=dissolve-later-colour/.test(ok.out), ok.out);
    if (/DRY_RUN=1/.test(ok.out)) assert.match(ok.out, /FIRST_WAVE_NO_RESULT=Light:0 ok/);
  } finally { fs.rmSync(tmp, { force: true }); }
});

test('the stall and no-route lines name --stop-cell, and a tie in combos takes the EARLIER batch of the marked rune', async () => {
  const stall = await run(['--board', path.join(FIX, 'b1w4-stall.board'), '--dissolve-later', '5,0', '--first-wave-no', 'l']);
  assert.match(stall.out, /add --stop-cell 5,0 --no-end-cell 5,0 so that the route does not cross or end on the shocked rune/);
  const none = await run(['--board', path.join(FIX, 'b1w4c.board'), '--dissolve-later', '5,0', '--first-wave-no', 'l', '--max-moves', '3']);
  assert.match(none.out, /with --stop-cell 5,0/);
  // b1w4c: 5 combos are possible with the marked rune in batch 2 (the hand route) and in batch 3: the plan takes batch 2
  const r = await run(['--board', path.join(FIX, 'b1w4c.board'), '--dissolve-later', '5,0', '--first-wave-no', 'l', '--max-moves', '10']);
  assert.match(r.out, /SOLVE [^\n]* combos=5 /);
  assert.match(r.out, /DISSOLVE_LATER_RESULT=5,0:batch2 of 2 batches/);
});

test('stallInfo: counts the colour of the marked cell; frozen and blocked colours cannot dissolve', () => {
  const grid = readGrid(path.join(FIX, 'b1w4-stall.board'));
  const b = new Board(6, 5); b.fromArray(grid);
  const info = stallInfo(b, { x: 5, y: 0 }, { FROZEN: 6, baseType: v => v });
  assert.deepStrictEqual([info.type, info.count, info.need, info.why], [3, 2, 3, 'few']);
  assert.strictEqual(stallInfo(b, { x: 0, y: 0 }, { FROZEN: 6, baseType: v => v }).why, null);
  assert.strictEqual(stallInfo(b, { x: 5, y: 0 }, { FROZEN: 6, baseType: v => v, noSolvableTypes: [3] }).why, 'blocked');
  assert.strictEqual(stallInfo(b, { x: 5, y: 0 }, { FROZEN: 6, baseType: v => v, twoMatch: [3] }).why, null);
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
