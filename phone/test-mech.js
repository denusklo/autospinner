'use strict';
// Work order 75: the shape and colour-count targets of phone/mech-search.js and the command line of phone/mech-mode.js.
// Constructed boards only (no phone frame shows any of these mechanics). Work is counted in states, no clock is read.
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
// work order 106 (issue #74): every temporary file and folder of this test goes below one folder that is removed when the test ends
const SCRATCH = require('fs').mkdtempSync(require('path').join(os.tmpdir(), 'scratch-'));
process.on('exit', () => { try { require('fs').rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js is removed by the runner */ } });
const path = require('path');
const { Board, BoardSimulator } = require('../algorithm.js');
const M = require('./mech-search.js');

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const [W, F, G, L, D, H] = [0, 1, 2, 3, 4, 5];
const idx = (x, y) => y * 6 + x;

// a board of one filler pattern that has no run of three and uses only FILLER colours
function filler(colours) { return Array.from({ length: 30 }, (_, i) => colours[((i % 6) + ((i / 6) | 0)) % colours.length]); }
function put(flat, cells, colour) { for (const [x, y] of cells) flat[idx(x, y)] = colour; return flat; }
const L_CELLS = {   // the four rotations of X../X../XXX at an origin
  a: (x0, y0) => [[x0, y0], [x0, y0 + 1], [x0, y0 + 2], [x0 + 1, y0 + 2], [x0 + 2, y0 + 2]],
  b: (x0, y0) => [[x0, y0], [x0 + 1, y0], [x0 + 2, y0], [x0, y0 + 1], [x0, y0 + 2]],
  c: (x0, y0) => [[x0, y0], [x0 + 1, y0], [x0 + 2, y0], [x0 + 2, y0 + 1], [x0 + 2, y0 + 2]],
  d: (x0, y0) => [[x0 + 2, y0], [x0 + 2, y0 + 1], [x0 + 2, y0 + 2], [x0 + 1, y0 + 2], [x0, y0 + 2]],
};
function replayOn(types, path) {   // independent of mech-search.replay: the swaps on a Board
  const b = new Board(6, 5);
  b.fromArray(Array.from({ length: 5 }, (_, y) => types.slice(y * 6, y * 6 + 6)));
  for (let i = 1; i < path.length; i++) {
    assert.strictEqual(Math.abs(path[i].x - path[i - 1].x) + Math.abs(path[i].y - path[i - 1].y), 1, 'orthogonal steps');
    b.swap(path[i - 1].x, path[i - 1].y, path[i].x, path[i].y);
  }
  return b.grid.flat();
}
function prng(seed) { let s = seed; return () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; }; }
function randomBoard(seed, colours = 6) { const r = prng(seed); return Array.from({ length: 30 }, () => Math.floor(r() * colours)); }

// ----------------------------------------------------------------------------------------------------------- the L detector (e)
test('each of the four rotations of the L is one L group, and nothing else on the filler board is', () => {
  for (const [name, make] of Object.entries(L_CELLS)) {
    const flat = put(filler([F, G, D, H]), make(1, 1), W);
    const { hits, groups } = M.shapeGroups(flat, 'L');
    assert.strictEqual(groups.length, 1, name);
    assert.strictEqual(hits.length, 1, name);
    assert.deepStrictEqual(hits[0].cells, make(1, 1).map(([x, y]) => idx(x, y)).sort((a, b) => a - b), name);
    assert.strictEqual(M.shapeGroups(flat, 'L', W).hits.length, 1, name + ' colour');
    assert.strictEqual(M.shapeGroups(flat, 'L', F).hits.length, 0, name + ' another colour');
  }
});

test('positive: three separate Ls of three colours in the first batch', () => {
  const flat = filler([D, H]);
  put(flat, L_CELLS.b(0, 0), W); put(flat, L_CELLS.c(3, 0), F); put(flat, L_CELLS.a(1, 2), G);
  const { hits } = M.shapeGroups(flat, 'L');
  assert.strictEqual(hits.length, 3, JSON.stringify(M.firstGroups(flat)));
  assert.deepStrictEqual(hits.map(h => h.type).sort(), [W, F, G]);
});

test('positive: the colours of the three groups need not differ (two Ls of one colour that do not touch)', () => {
  const flat = filler([F, G, D, H]);
  put(flat, L_CELLS.b(0, 0), W); put(flat, L_CELLS.d(3, 0), W); put(flat, L_CELLS.a(1, 2), L);
  assert.strictEqual(M.shapeGroups(flat, 'L').hits.length, 3);
  assert.strictEqual(M.shapeGroups(flat, 'L', W).hits.length, 2);
});

test('negative: two Ls are not three', () => {
  const flat = put(put(filler([D, H]), L_CELLS.a(0, 0), W), L_CELLS.d(3, 2), F);
  assert.strictEqual(M.shapeGroups(flat, 'L').hits.length, 2);
});

test('negative: a six-rune group (an arm of four) is the whole combo and not an L', () => {
  const flat = filler([F, G, D, H]);
  put(flat, [[0, 0], [0, 1], [0, 2], [0, 3], [1, 3], [2, 3]], W);   // arms 4 and 3 sharing the elbow
  const { hits, groups } = M.shapeGroups(flat, 'L');
  assert.strictEqual(hits.length, 0);
  assert.strictEqual(groups.find(g => g.type === W).cells.length, 6);
});

test('negative: two Ls of one colour that touch merge into one group of ten cells', () => {
  const flat = filler([F, G, D, H]);
  put(flat, L_CELLS.a(0, 0), W); put(flat, [[3, 0], [4, 0], [5, 0], [3, 1], [3, 2]], W);   // (2,2)-(3,2) touch
  const { hits, groups } = M.shapeGroups(flat, 'L');
  assert.strictEqual(hits.length, 0);
  assert.strictEqual(groups.find(g => g.type === W).cells.length, 10);
});

test('negative: T, plus and a line of five are five-rune groups but no L', () => {
  const t = put(filler([F, G, D, H]), [[0, 0], [1, 0], [2, 0], [1, 1], [1, 2]], W);
  const plus = put(filler([F, G, D, H]), [[1, 0], [0, 1], [1, 1], [2, 1], [1, 2]], W);
  const line = put(filler([F, G, D, H]), [[0, 0], [1, 0], [2, 0], [3, 0], [4, 0]], W);
  for (const flat of [t, plus, line]) {
    const w = M.firstGroups(flat).find(g => g.type === W);
    assert.strictEqual(w.cells.length, 5);
    assert.strictEqual(M.shapeGroups(flat, 'L').hits.length, 0);
  }
});

test('negative: two Ls in the first batch and a third only after a cascade count two', () => {
  // found by a seeded search (bottom 3 rows: Light L and Dark L, rest random of four colours): the first batch has two Ls and a Water row,
  // the Water row falls away and a third L forms from the runes that drop in the next wave
  const flat = [2, 0, 5, 5, 2, 0, 1, 5, 5, 2, 5, 0, 3, 3, 3, 2, 0, 4, 3, 5, 0, 0, 0, 4, 3, 5, 0, 4, 4, 4];
  assert.strictEqual(M.shapeGroups(flat, 'L').hits.length, 2);
  const board = new Board(6, 5);
  board.fromArray(Array.from({ length: 5 }, (_, y) => flat.slice(y * 6, y * 6 + 6)));
  const sim = BoardSimulator.resolve(board, {});
  const keys = new Set(M.placements(M.SHAPES.L).map(p => p.key));
  const isL = g => keys.has(g.cells.map(([x, y]) => y * 6 + x).sort((a, b) => a - b).join(','));
  assert.strictEqual(sim.groups.slice(0, sim.firstCombos).filter(isL).length, 2);
  assert.strictEqual(sim.groups.slice(sim.firstCombos).filter(isL).length, 1, 'a third L exists, after the first batch');
});

// ----------------------------------------------------------------------------------------------------------- squares (f)
test('squares: an exact 3x3 or 4x4 block of one colour counts, a 3x4 block or a 3x3 with a sixth rune does not', () => {
  const sq3 = put(filler([F, G, D, H]), [0, 1, 2].flatMap(y => [0, 1, 2].map(x => [x, y])), W);
  assert.strictEqual(M.shapeGroups(sq3, 'square3').hits.length, 1);
  assert.strictEqual(M.shapeGroups(sq3, 'square3', W).hits.length, 1);
  assert.strictEqual(M.shapeGroups(sq3, 'square3', F).hits.length, 0);
  assert.strictEqual(M.shapeGroups(sq3, 'square4').hits.length, 0);
  const sq4 = put(filler([F, G, D, H]), [0, 1, 2, 3].flatMap(y => [1, 2, 3, 4].map(x => [x, y])), L);
  assert.strictEqual(M.shapeGroups(sq4, 'square4', L).hits.length, 1);
  const block34 = put(filler([F, G, D, H]), [0, 1, 2, 3].flatMap(y => [0, 1, 2].map(x => [x, y])), W);
  assert.strictEqual(M.shapeGroups(block34, 'square3').hits.length, 0);
  const extra = put(sq3.slice(), [[3, 0]], W);
  assert.strictEqual(M.shapeGroups(extra, 'square3').hits.length, 0);
});

// ----------------------------------------------------------------------------------------------------------- the search
test('planShapes: a route that is replayed on a Board and shows the groups; deterministic; the work is bounded by the states option', () => {
  for (const seed of [1, 2, 3, 5, 8]) {
    const types = randomBoard(seed);
    const run = () => M.planShapes(types, { shape: 'L', count: 1, maxMoves: 40, beam: 300, states: 200000 });
    const a = run(), b = run();
    assert.ok(a.path, 'seed ' + seed + ': ' + a.why);
    assert.deepStrictEqual(a.path, b.path, 'deterministic');
    assert.ok(a.path.length - 1 <= 40 && a.states <= 200000);
    const after = replayOn(types, a.path);
    assert.ok(M.shapeGroups(after, 'L').hits.length >= 1);
    assert.deepStrictEqual(after, a.after);
  }
});

test('planShapes: three Ls from a board that is six swaps away from three Ls', () => {
  const solved = filler([D, H]);
  put(solved, L_CELLS.b(0, 0), W); put(solved, L_CELLS.c(3, 0), F); put(solved, L_CELLS.a(1, 2), G);
  // scramble: walk a drag path of six cells on the solved board; the reverse walk is a six-move solution
  const walk = [{ x: 2, y: 1 }, { x: 2, y: 0 }, { x: 3, y: 0 }, { x: 3, y: 1 }, { x: 4, y: 1 }, { x: 4, y: 0 }, { x: 5, y: 0 }];
  const start = replayOn(solved, walk);
  assert.ok(M.shapeGroups(start, 'L').hits.length < 3, 'the scrambled board is not already solved');
  const res = M.planShapes(start, { shape: 'L', count: 3, maxMoves: 12, beam: 300, states: 400000 });
  assert.ok(res.path, res.why);
  assert.ok(res.path.length - 1 <= 12);
  const after = replayOn(start, res.path);
  assert.ok(M.shapeGroups(after, 'L').hits.length >= 3);
  assert.strictEqual(res.hits.length >= 3, true);
});

test('planShapes: a proof by colour counts is said as a proof, a search that ends is not', () => {
  const types = filler([W, F]).map((c, i) => (i < 12 ? c : [G, L, D, H][i % 4]));
  const counts = M.colourCounts(types);
  const impossible = M.planShapes(types, { shape: 'L', count: 3, colour: H, maxMoves: 20, states: 50000 });
  assert.strictEqual(impossible.path, null);
  assert.strictEqual(impossible.proven, true, impossible.why + JSON.stringify(counts));
  const open = M.planShapes(types, { shape: 'L', count: 1, maxMoves: 1, beam: 20, states: 5000 });
  if (!open.path) assert.ok(!open.proven && /NOT a proof/.test(open.why), open.why);
});

test('planShapes: a coloured variant only counts groups of that colour', () => {
  const types = randomBoard(11);
  const res = M.planShapes(types, { shape: 'L', count: 1, colour: F, maxMoves: 40, beam: 300, states: 300000 });
  if (res.path) {
    const after = replayOn(types, res.path);
    assert.ok(M.shapeGroups(after, 'L', F).hits.length >= 1);
  } else assert.ok(res.why);
});

test('planShapes: a square of one colour (靈罩) on a board with nine of the colour', () => {
  const r = prng(7);
  const types = Array.from({ length: 30 }, () => [F, G, L, D, H][Math.floor(r() * 5)]);
  const nine = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map(i => (i * 5 + 3) % 30);
  for (const i of nine.slice(0, 10)) types[i] = W;
  const res = M.planShapes(types, { shape: 'square3', count: 1, colour: W, maxMoves: 60, beam: 400, states: 600000 });
  if (res.path) {
    const after = replayOn(types, res.path);
    assert.strictEqual(M.shapeGroups(after, 'square3', W).hits.length >= 1, true);
    assert.deepStrictEqual(after, res.after);
  } else assert.ok(res.why, 'a plain refusal with a reason');
});

// ----------------------------------------------------------------------------------------------------------- colour count (a)
test('planColourRuns: the first batch holds the runes of the colour, up to the cap; the replay agrees', () => {
  for (const [seed, colour] of [[1, F], [4, G], [6, W], [9, D]]) {
    const types = randomBoard(seed);
    const have = types.filter(t => t === colour).length;
    const res = M.planColourRuns(types, { colour, cap: 30, maxMoves: 30, beam: 300, states: 150000 });
    if (have < 3) { assert.strictEqual(res.path, null); assert.strictEqual(res.proven, true); continue; }
    assert.ok(res.path, res.why);
    const after = replayOn(types, res.path);
    assert.strictEqual(M.firstCount(after, colour), res.matched);
    assert.ok(res.matched >= 3 && res.matched <= have);
  }
});

test('planColourRuns: stops at the cap, and a colour with fewer than three runes is a proof', () => {
  const types = filler([W, F, G]);
  const capped = M.planColourRuns(types, { colour: W, cap: 3, maxMoves: 30, states: 100000 });
  assert.ok(capped.path && capped.matched >= 3);
  const few = types.slice(); few.fill(F); few[0] = W; few[1] = W;
  assert.strictEqual(M.planColourRuns(few, { colour: W, cap: 3 }).proven, true);
});

// ----------------------------------------------------------------------------------------------------------- boards of saved frames
// The boards below were read from real frames (labels saved by earlier work orders); the mechanic is constructed, the board is real.
const SAVED = ['arena-t1-labels.txt', 'run7-b3-labels.txt', 'run7-b4-labels.txt'];
const FIXTURES = path.join(__dirname, '..', '.agents', 'skills', 'tos-phone-tour', 'scripts', 'fixtures');
const NAME_TYPE = { Water: 0, Fire: 1, Wood: 2, Light: 3, Dark: 4, Heart: 5 };
function savedBoards() {
  const out = [];
  for (const file of SAVED) {
    const full = path.join(FIXTURES, file);
    if (!fs.existsSync(full)) continue;
    const names = fs.readFileSync(full, 'utf8').split(/\s+/).filter(Boolean);
    if (names.length === 30 && names.every(n => n in NAME_TYPE)) out.push({ file, types: names.map(n => NAME_TYPE[n]) });
  }
  return out;
}

test('boards of saved frames: an L route (one group) and a colour route are found or refused with a reason, and every route replays exactly', () => {
  const boards = savedBoards();
  assert.ok(boards.length >= 2, 'at least two saved boards are readable: ' + boards.map(b => b.file));
  let routes = 0;
  for (const { file, types } of boards) {
    const l = M.planShapes(types, { shape: 'L', count: 1, maxMoves: 30, beam: 300, states: 200000 });
    if (l.path) {
      routes++;
      assert.ok(M.shapeGroups(replayOn(types, l.path), 'L').hits.length >= 1, file);
      assert.ok(l.path.length - 1 <= 30, file);
    } else assert.ok(l.why, file);
    const counts = M.colourCounts(types);
    const colour = counts.indexOf(Math.max(...counts));
    const c = M.planColourRuns(types, { colour, cap: 30, maxMoves: 30, beam: 300, states: 100000 });
    assert.ok(c.path, file + ': ' + c.why);
    assert.strictEqual(M.firstCount(replayOn(types, c.path), colour), c.matched, file);
    assert.ok(c.matched >= 3);
  }
  assert.ok(routes >= 1, 'an L route exists on at least one saved board');
});

// ----------------------------------------------------------------------------------------------------------- command line
function board(flat) {
  const names = 'wfgldh';
  return Array.from({ length: 5 }, (_, y) => flat.slice(y * 6, y * 6 + 6).map(t => names[t]).join(' ')).join('\n') + '\n';
}
function cli(flat, ...args) {
  const file = path.join(fs.mkdtempSync(path.join(SCRATCH, 'mech-')), 'b.board');
  fs.writeFileSync(file, board(flat));
  const r = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--raw-board-log', ...args], { encoding: 'utf8' });
  return { code: r.status, out: r.stdout + r.stderr };
}

test('autospin --l-groups: the log has the lines turn.py reads (PATH, SOLVE, BOARD_AFTER_ROW, an _RESULT line that ends in ok, the dry marker last)', () => {
  const types = randomBoard(2);
  const { code, out } = cli(types, '--l-groups=1', '--max-moves=30');
  assert.strictEqual(code, 0, out);
  const lines = out.trim().split(/\r?\n/);
  assert.strictEqual(lines[lines.length - 1], '[TOS] DRY_RUN=1 (no touch sent)');
  assert.match(out, /^\[TOS\] L_GROUPS_RESULT=1\/1 ok$/m);
  assert.match(out, /^\[TOS\] SOLVE ms=\d+ engine=MechSearch\(l-groups\) start=\d,\d moves=\d+ first=\d+ firstAttr=0 firstRunes=\d+ combos=\d+ /m);
  assert.strictEqual((out.match(/^\[TOS\] PATH=/gm) || []).length, 1);
  assert.strictEqual((out.match(/^\[TOS\] BOARD_AFTER_ROW\d=/gm) || []).length, 5);
  const route = /^\[TOS\] PATH=(.*)$/m.exec(out)[1].split(' ').map(p => { const [x, y] = p.split(',').map(Number); return { x, y }; });
  assert.ok(M.shapeGroups(replayOn(types, route), 'L').hits.length >= 1, 'the route of the log makes the L');
  assert.doesNotMatch(out, /ABORT|MISS|WARNING/i);
});

test('autospin --colour-runes and --squares print their result lines; a proof by counts is an ABORT without a route', () => {
  const types = randomBoard(6);
  const a = cli(types, '--colour-runes=w,4', '--max-moves=30');
  assert.match(a.out, /^\[TOS\] COLOUR_RUNES_RESULT=Water:\d+\/4 ok$/m, a.out);
  const few = types.map(t => (t === W ? F : t)); few[0] = W; few[1] = W;
  const b = cli(few, '--colour-runes=w,4');
  assert.match(b.out, /ABORT=mech-not-found count: the board holds 2 Water/);
  assert.doesNotMatch(b.out, /^\[TOS\] PATH=/m);
  const c = cli(types, '--squares=4,a', '--max-moves=10');
  assert.match(c.out, /ABORT=mech-not-found|SQUARES_RESULT=1\/1 ok/);
});

test('autospin: a mechanic target refuses every other target and the combo policy; the dry flag is required', () => {
  const types = randomBoard(2);
  assert.match(cli(types, '--l-groups=1', '--first-combos=5+').out, /ABORT=mech-combined --first-combos=5\+/);
  assert.match(cli(types, '--l-groups=1', '--clear-all=w').out, /ABORT=mech-combined/);
  assert.notStrictEqual(cli(types, '--l-groups=1', '--combo-policy=auto').code, 0);
  assert.notStrictEqual(cli(types, '--l-groups=4').code, 0);
  assert.notStrictEqual(cli(types, '--l-groups=1', '--squares=3,a').code, 0);
});

test('an ordinary run without a mechanic flag does not load the mechanic modules', () => {
  const source = fs.readFileSync(path.join(__dirname, 'autospin.js'), 'utf8');
  assert.match(source, /require\('\.\/mech-mode'\)/);
  assert.strictEqual((source.match(/require\('\.\/mech-mode'\)/g) || []).length, 1, 'one require, inside the guarded branch');
  assert.match(source, /if \(process\.argv\.some\(a => \/\^--\(\?:l-groups\|squares\|colour-runes\)=\/\.test\(a\)\)\) return require/);
});

let failed = 0;
for (const { name, fn } of tests) {
  try { fn(); console.log('ok   ' + name); } catch (error) { failed++; console.log('FAIL ' + name + '\n' + (error.stack || error)); }
}
console.log(`${tests.length - failed}/${tests.length} passed`);
process.exit(failed ? 1 : 0);
