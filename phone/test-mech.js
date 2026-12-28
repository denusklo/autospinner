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
const { createHash } = require('crypto');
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

// ----------------------------------------------------------------------------------------------------------- the T and the + (work order 177, issue #180)
// The shapes as they are drawn here, by hand: no code of mech-search.js.
const DRAWN = { T: ['XXX/.X./.X.', '.X./.X./XXX', 'X../XXX/X..', '..X/XXX/..X'], '+': ['.X./XXX/.X.'], L: ['XXX/X../X..', 'XXX/..X/..X', 'X../X../XXX', '..X/..X/XXX'] };
const drawn = (text, x0, y0) => text.split('/').flatMap((row, y) => [...row].flatMap((c, x) => (c === 'X' ? [[x0 + x, y0 + y]] : [])));
const at = (cells, shape) => DRAWN[shape].findIndex(text => [0, 1, 2].some(y => [0, 1, 2, 3].some(x => drawn(text, x, y).map(([a, b]) => idx(a, b)).sort((p, q) => p - q).join() === cells.join())));   // the direction, or -1

test('T and +: each direction at each place is one group of its shape and of no other one; the T has four directions and 48 places, the + one and 12', () => {
  for (const [shape, texts] of Object.entries(DRAWN)) {
    let places = 0;
    texts.forEach((text, n) => {
      for (let y0 = 0; y0 < 3; y0++) for (let x0 = 0; x0 < 4; x0++) {
        const flat = put(filler([F, G, D, H]), drawn(text, x0, y0), W);
        places++;
        for (const other of Object.keys(DRAWN)) assert.strictEqual(M.shapeGroups(flat, other).hits.length, other === shape ? 1 : 0, `${text} at ${x0},${y0} as ${other}`);
        assert.deepStrictEqual([M.shapeGroups(flat, shape, W).hits.length, M.shapeGroups(flat, shape, F).hits.length, at(M.shapeGroups(flat, shape).hits[0].cells, shape)], [1, 0, n]);
      }
    });
    assert.strictEqual(M.placements(M.SHAPES[shape]).length, places);
  }
});

test('T and +: a sixth rune of the type that clears with the five takes the shape away, one that does not clear leaves it (as for L)', () => {
  const six = (shape, x, y, more) => M.shapeGroups(put(filler([F, G, D, H]), [...drawn(DRAWN[shape][0], x, y), ...more], W), shape).hits.length;
  assert.deepStrictEqual([six('T', 1, 1, [[4, 1]]), six('T', 1, 1, [[2, 4]]), six('T', 1, 1, [[2, 0]])], [0, 0, 0]);   // an arm of three more, a stem of three, a stem on both sides
  assert.deepStrictEqual([six('+', 1, 1, [[4, 2]]), six('+', 1, 1, [[2, 4]]), six('+', 1, 1, [[2, 0]])], [0, 0, 0]);
  assert.deepStrictEqual([six('T', 1, 1, [[1, 2]]), six('+', 1, 1, [[1, 1]])], [1, 1]);   // the rune beside it stands in no line of three
  const two = put(put(filler([F, G, D, H]), drawn(DRAWN['+'][0], 0, 0), W), drawn(DRAWN['+'][0], 2, 1), W);   // two + that touch are one group of ten
  assert.deepStrictEqual([M.shapeGroups(two, '+').hits.length, M.firstGroups(two).find(g => g.type === W).cells.length], [0, 10]);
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

// ----------------------------------------------------------------------------------------------------------- more combos beside the L groups (work order 163, points 9 and 9b)
// Two boards of the first L shield on the phone (L字限盾 ≥3 組 with 結界地型, 2026-12-26): the first one, and the one that stayed at 4 combos for a long time.
const typed = text => text.replace(/ /g, '').split('').map(c => M.LETTERS.indexOf(c));
const FIRST_L = typed('dglhhf gglddw wgldlf dwhglf dfhgfd'), HARD_L = typed('hllfgf hlfhdd hhffwh ggldfh fldfdg');
const FIRST_ROUTE = { shape: 'L', count: 3, colour: null, maxMoves: 120, beam: 100, states: 240000 };   // the first rung of mech-mode.js
/** The first batch by an own count on the replayed board: runs of three in rows and columns, joined into groups of one colour. Returns [[index, ...], ...]. */
function ownGroups(flat) {
  const hit = new Set(), out = [];
  for (let i = 0; i < 30; i++) for (const [step, room] of [[1, i % 6 <= 3], [6, i < 18]]) if (room && flat[i] === flat[i + step] && flat[i] === flat[i + 2 * step]) [0, 1, 2].forEach(k => hit.add(i + k * step));
  while (hit.size) {
    const group = [], todo = [hit.values().next().value];
    hit.delete(todo[0]);
    while (todo.length) { const i = todo.pop(); group.push(i); for (const j of [i % 6 > 0 && i - 1, i % 6 < 5 && i + 1, i - 6, i + 6]) if (hit.has(j) && flat[j] === flat[i]) { hit.delete(j); todo.push(j); } }
    out.push(group.sort((a, b) => a - b));
  }
  return out;
}
const isL = cells => Object.values(L_CELLS).some(make => { const at = (x, y) => make(x, y).map(([a, b]) => idx(a, b)).sort((p, q) => p - q).join(); for (let y = 0; y < 3; y++) for (let x = 0; x < 4; x++) if (at(x, y) === cells.join()) return true; return false; });

// A plain version of the beam of the second phase: arrays, a string key, and the whole score of each child from the start.
const near = i => [i % 6 > 0 && i - 1, i % 6 < 5 && i + 1, i >= 6 && i - 6, i < 24 && i + 6].filter(j => j !== false), far = (a, b) => Math.abs(a % 6 - b % 6) + Math.abs(((a / 6) | 0) - ((b / 6) | 0));
function plainBeam(types, config, o) {
  const spec = new Map();
  config.placements.forEach((p, i) => spec.set(config.colours[i], [...(spec.get(config.colours[i]) ?? []), ...p.cells]));
  const parts = [...spec].map(([c, cells]) => ({ c, cells: cells.slice().sort((a, b) => a - b), around: [...new Set(cells.flatMap(near))].filter(i => !cells.includes(i)) }));
  const score = f => M.COMBO_POINTS * ownGroups(f).length - parts.reduce((sum, { c, cells, around }) => {
    const left = new Set(f.flatMap((t, i) => (t === c ? [i] : [])));
    return sum + 6 * around.filter(i => f[i] === c).length + cells.reduce((n, t) => { const rune = [...left].sort((a, b) => far(t, a) - far(t, b) || a - b)[0]; left.delete(rune); return n + 10 * far(t, rune); }, 0);
  }, 0);
  const bends = path => path.filter((q, i) => i > 1 && q - path[i - 1] !== path[i - 1] - path[i - 2]).length;   // the corners of a route (issue #193)
  let states = Array.from({ length: 30 }, (_, p) => ({ f: types.slice(), path: [p] })), best = null, first = o.first, length = o.length, corners = o.corners, n = 0;
  const seen = new Set();
  for (let move = 1; move <= o.moves; move++) {
    const next = [];
    for (const s of states) for (const q of near(s.path[s.path.length - 1])) {
      const p = s.path[s.path.length - 1];
      if (q === s.path[s.path.length - 2] || bends(s.path.concat(q)) > corners) continue;
      n++;
      const f = s.f.slice(), path = s.path.concat(q);
      [f[p], f[q]] = [f[q], f[p]];
      if (seen.has(f.join('') + q)) continue;
      seen.add(f.join('') + q);
      const combos = ownGroups(f).length;
      const better = combos > first || (combos === first && (corners !== undefined && bends(path) !== corners ? bends(path) < corners : move < length));
      if (parts.every(({ c, cells }) => cells.every(i => f[i] === c)) && better && o.proven(path)) [best, first, length, corners] = [path, combos, move, corners && bends(path)];
      next.push({ f, path, score: score(f) - (o.price ?? 0) * bends(path) });
    }
    states = next.sort((a, b) => b.score - a.score).slice(0, o.beam);
  }
  return { path: best, first, states: n };
}

test('the quick beam of the second phase gives what a plain version of it gives: the route, the combos and the number of states', () => {
  let plans = 0;
  for (const [types, count, k, more] of [[FIRST_L, 3, 0], [HARD_L, 3, 0], [FIRST_L, 2, 3], [HARD_L, 1, 7], [HARD_L, 3, 0, { corners: 26, price: 10 }], [FIRST_L, 2, 3, { corners: 30, price: 4 }], [HARD_L, 1, 7, { corners: 22, price: 10 }]]) {   // (issue #193: with the corners)
    const config = M.configurations(types, M.SHAPES.L, count, null, 60)[k];
    const o = { beam: 40, moves: 45, first: 0, length: 0, most: 99, late: () => false, proven: path => ownGroups(replayOn(types, path.map(i => ({ x: i % 6, y: (i / 6) | 0 })))).filter(isL).length >= count, ...more };
    const quick = M.beamBeside(types, config, o), plain = plainBeam(types, config, o);
    assert.deepStrictEqual([quick.path, quick.first, quick.states], [plain.path, plain.first, plain.states], `${count} groups, configuration ${k}`);
    if (quick.path) plans++;
  }
  assert.ok(plans >= 4, `${plans} of the seven searches have a plan`);
});

const beyond = (types, first, states, more = {}) => { const seen = []; const r = M.moreCombos(types, first, { ...FIRST_ROUTE, states, onPlan: (p, by) => seen.push({ ...p, states: by.states }), ...more }); return { ...r, seen }; };

test('moreCombos: the first route stays the first, and each later plan has the L groups and more first-batch combos, or as many combos and fewer moves', () => {
  const start = M.planShapes(FIRST_L, FIRST_ROUTE), first = M.planShapes(HARD_L, FIRST_ROUTE);
  assert.deepStrictEqual([start, first].map(p => [p.path.length - 1, p.states, p.groups.length]), [[44, 9899, 3], [20, 4538, 4]], 'the first phase finds what it found before');
  const a = beyond(HARD_L, first, 500000), plans = [first, ...a.seen];
  plans.forEach((p, i) => {
    const after = replayOn(HARD_L, p.path), own = ownGroups(after);
    assert.deepStrictEqual(after, p.after);
    assert.ok(own.filter(isL).length >= 3, `plan ${i}: ${own.filter(isL).length} L groups`);
    assert.strictEqual(own.length, p.groups.length);
    if (i) { const o = plans[i - 1]; assert.ok(own.length > o.groups.length || (own.length === o.groups.length && p.path.length < o.path.length), `plan ${i} is better than the one before`); }
  });
  assert.strictEqual(a.best.path, a.seen[a.seen.length - 1].path);
  assert.ok(plans.some((p, i) => i && p.groups.length > plans[i - 1].groups.length) && plans.some((p, i) => i && p.groups.length === plans[i - 1].groups.length), 'both kinds of a better plan came');
  const one = 100 * 3 * 60;   // the most states of one configuration in the first rung: a configuration that has begun ends
  assert.ok(a.over === 'states' && a.states >= 500000 && a.states <= 500000 + one, `${a.states} states of 500,000`);
  const text = r => r.seen.map(p => p.states + ' ' + JSON.stringify(p.path)), b = beyond(HARD_L, first, 250000);   // counted in states: the same plans again, and a small budget is the beginning of a big one
  assert.deepStrictEqual(text(beyond(HARD_L, first, 500000)), text(a));
  assert.ok(b.seen.length < a.seen.length && b.states < a.states);
  assert.deepStrictEqual(text(b), text(a).slice(0, b.seen.length));
  const none = beyond(HARD_L, first, 0);
  assert.deepStrictEqual([none.best, none.states, none.over], [first, 0, 'states'], 'no state left: the first route');
});

test('moreCombos: the board of the battle that stayed at 4 combos for a long time gets 7, inside the budget of the fast speed (6 million states)', () => {
  const first = M.planShapes(HARD_L, FIRST_ROUTE), r = beyond(HARD_L, first, 6000000), own = ownGroups(replayOn(HARD_L, r.best.path));
  assert.ok(own.length >= 7 && own.filter(isL).length >= 3 && r.best.path.length - 1 <= 120 && r.states < 6000000, `${own.length} combos, ${r.best.path.length - 1} moves, ${r.states} states`);
});

test('moreCombos: a short route limit makes two rungs equal, and the same search does not run two times', () => {
  const first = M.planShapes(HARD_L, FIRST_ROUTE), run = rungs => beyond(HARD_L, first, 1e9, { maxMoves: 24, rungs });
  const one = run([[60, 60]]), two = run([[60, 60], [60, 999]]);
  assert.deepStrictEqual([two.states, two.over, two.seen], [one.states, null, one.seen]);
  assert.ok(one.states > 50000);
});

test('moreCombos: a board where the first phase finds nothing can still get a plan, and the route limit holds', () => {
  const r = beyond(HARD_L, null, 500000, { maxMoves: 50 });
  assert.ok(r.seen.length >= 2 && r.best.groups.length >= 4, `${r.seen.length} plans`);
  r.seen.forEach(p => assert.ok(p.path.length - 1 <= 50 && ownGroups(replayOn(HARD_L, p.path)).filter(isL).length >= 3));
  assert.deepStrictEqual([beyond(HARD_L, null, 200000, { maxMoves: 5 }).best], [null]);
});

test('moreCombos: the time limit can only cut, and the plan before the cut stays', () => {
  const first = M.planShapes(HARD_L, FIRST_ROUTE), whole = beyond(HARD_L, first, 500000);
  let looks = 0;
  const r = beyond(HARD_L, first, 500000, { late: () => ++looks > 1000 });   // one look for each move of a beam: after about 240,000 states
  assert.strictEqual(r.over, 'time');
  assert.ok(r.states < whole.states && r.seen.length >= 1);
  assert.deepStrictEqual(r.seen, whole.seen.slice(0, r.seen.length));
  assert.strictEqual(beyond(HARD_L, first, 500000, { late: () => true }).best, first);
});

test('moreCombos: each plan has the L groups that were asked for: one, two, three, and of the asked colour', () => {
  for (const [count, colour] of [[1, null], [2, null], [3, null], [1, F]]) {
    const o = { count, colour, maxMoves: 60 }, first = M.planShapes(HARD_L, { ...FIRST_ROUTE, ...o }), r = beyond(HARD_L, first, 250000, o);
    const right = p => { const after = replayOn(HARD_L, p.path); return ownGroups(after).filter(g => isL(g) && (colour === null || after[g[0]] === colour)).length; };
    assert.ok(r.seen.length >= 1 && r.best.groups.length > first.groups.length, `${count} asked`);
    r.seen.forEach(p => assert.ok(right(p) >= count, `${right(p)} of ${count}`));
  }
});

test('T and +: both phases find 1, 2 and 3 groups, of any type and of one type; each plan of the way has them by an own count, and each direction of the T comes', () => {
  const directions = new Set(), few = { maxMoves: 120, beam: 100, states: 240000 };
  for (const types of [FIRST_L, HARD_L, ...[21, 22, 23, 24].map(seed => randomBoard(seed))]) for (const [shape, count, one] of [['T', 1], ['T', 2], ['T', 3], ['+', 1], ['+', 2], ['+', 3], ['T', 1, true], ['+', 1, true]]) {
    const counts = M.colourCounts(types), colour = one ? counts.indexOf(Math.max(...counts)) : null, o = { ...few, shape, count, colour }, first = M.planShapes(types, o), seen = [];
    if (counts.reduce((n, c, t) => n + (colour === null || t === colour ? Math.floor(c / 5) : 0), 0) < count) { assert.strictEqual(first.proven, true); continue; }
    const r = M.moreCombos(types, first.path ? first : null, { ...o, states: 200000, onPlan: p => seen.push(p) });
    assert.ok(r.best, `${shape} x${count}: no path`);
    for (const p of [...(first.path ? [first] : []), ...seen]) {
      const after = replayOn(types, p.path), hits = ownGroups(after).filter(g => at(g, shape) >= 0 && (colour === null || after[g[0]] === colour));
      assert.ok(hits.length >= count, `${shape} x${count}: ${hits.length}`);
      if (shape === 'T') hits.forEach(g => directions.add(at(g, 'T')));
    }
    assert.strictEqual(r.best.groups.length, ownGroups(replayOn(types, r.best.path)).length);
  }
  assert.deepStrictEqual([...directions].sort(), [0, 1, 2, 3]);
});

test('the + has few places: each set of them is tried with more than one colouring, and L and T with one as before', () => {
  const tried = shape => Number(/\((\d+) configurations tried/.exec(M.planShapes(FIRST_L, { shape, count: 3, colour: null, maxMoves: 1, beam: 20, states: 5000 }).why)[1]);
  assert.deepStrictEqual([tried('+') > 8, tried('L'), tried('T')], [true, 60, 60]);   // 8 sets of three + that do not overlap
  const sets = M.configurations(FIRST_L, M.SHAPES['+'], 3, null, 60, Infinity, 12), key = c => c.placements.map(p => p.key).join('/') + ' ' + c.colours.join();
  assert.ok(new Set(sets.map(key)).size === sets.length && sets.every((c, i) => i === 0 || c.cost >= sets[i - 1].cost));
  assert.deepStrictEqual(M.configurations(FIRST_L, M.SHAPES.L, 2, null, 60), M.configurations(FIRST_L, M.SHAPES.L, 2, null, 60, Infinity, 1));
});

test('a board holds the shapes with at most so many Heart ones: a Heart shape does not stand for one of another type', () => {
  const heart = put(filler([F, G, D]), L_CELLS.a(1, 1), H), water = put(filler([F, G, D]), L_CELLS.a(1, 1), W), both = put(put(filler([F, G]), L_CELLS.a(0, 0), W), L_CELLS.d(3, 2), H);
  const holds = (flat, count, hearts, colour = null) => M.holds(flat, { shape: 'L', count, colour, hearts });
  assert.deepStrictEqual([holds(heart, 1, 0), holds(heart, 1, 1), holds(heart, 1, Infinity), holds(water, 1, 0)], [false, true, true, true]);
  assert.deepStrictEqual([holds(both, 1, 0), holds(both, 2, 0), holds(both, 2, 1), holds(both, 3, Infinity)], [true, false, true, false]);
  assert.strictEqual(holds(heart, 1, Infinity, H), true);   // the type that he marked
});

// The plans of --l-groups=N before Heart came last (05d340b3): random boards, 60 steps, 60,000 states, no time limit. [seed, N, combos of the first batch, all combos, steps, hash of the route]
const BEFORE_HEART = [
  [1,1,'4 4 14 d6c7abcc37'], [1,2,'5 5 54 19a0283d15'], [1,3,'4 4 45 4f4585f122'], [3,1,'5 5 24 3c41e9d2bb'], [3,2,'4 4 32 795ef46cdf'], [4,1,'6 6 22 ff67889d08'],
  [4,2,'6 6 53 e4513c5d89'], [5,1,'7 7 54 af311c1aa3'], [5,2,'6 6 41 d96dcab431'], [5,3,'4 5 22 2f6acd6035'], [6,1,'6 6 30 84faf36601'], [6,2,'4 4 10 eede398acf'],
  [6,3,'4 4 37 d9c8be96e7'], [7,1,'6 6 50 5f06636fb2'], [8,1,'6 6 27 1bc7527086'], [9,1,'6 6 30 a082e44491'], [9,2,'5 5 30 a4b1fea050'], [9,3,'5 5 41 d2e1cf10aa'],
  [10,1,'7 7 31 bd8899f926'], [10,2,'4 4 46 b2cde6f8d8'], [11,1,'7 7 56 0fb77a9481'], [11,2,'5 5 53 f0e7587d35'], [12,1,'5 6 14 5e8cfdd11c']];
const NEEDED_HEART = [   // the same, and the plan had fewer than N groups of the other types
  [2,1,'5 5 41 e5b04c5f8d'], [2,2,'3 5 39 f2d84a5315'], [2,3,'3 3 47 57c20aafb4'], [3,3,'4 4 59 bc7c725c63'], [7,2,'5 5 57 3a7b3ad825'], [7,3,'4 4 39 5420ea3aa9'],
  [8,2,'4 4 27 d4f5dfbdb8'], [8,3,'4 4 31 31b7dadd6b'], [12,2,'4 4 21 345e8aba6a'], [12,3,'3 3 32 5ef24bb6f0']];
const NO_CORNERS = { fewerCorners: (types, plan) => ({ best: plan, states: 0, over: null }) };   // (the search of issue #193 comes after these ones, and here it does nothing)
const heartless = (lines, name = 'L_GROUPS=') => lineOf(lines, name).slice(name.length).split(' ').filter(g => !g.startsWith('Heart@')).length;
const planOf = lines => { const s = /moves=(\d+) first=(\d+) .* combos=(\d+)/.exec(lineOf(lines, 'SOLVE')); return `${s[2]} ${s[3]} ${s[1]} ${createHash('sha256').update(lineOf(lines, 'PATH=').slice(5)).digest('hex').slice(0, 10)}`; };
const small = n => [`--l-groups=${n}`, '--max-moves=60', '--search-ms=0', '--search-states=60000'];

test('Heart comes last (issue #155, L4): each L plan that needs no Heart L is the one of before, and one that needs it gives way to a plan with as many L and fewer Heart ones', () => {
  for (const [seed, n, was] of BEFORE_HEART) { const lines = mode(randomBoard(seed), small(n), {}, NO_CORNERS); assert.deepStrictEqual([planOf(lines), lineOf(lines, 'L_GROUPS_HEART')], [was, ''], `board ${seed}, ${n}`); }
  let other = 0, kept = 0;
  for (const [seed, n, was] of NEEDED_HEART) {
    const types = randomBoard(seed), lines = mode(types, small(n), {}, NO_CORNERS), heart = lineOf(lines, 'L_GROUPS_HEART='), others = M.colourCounts(types).slice(0, 5).reduce((sum, c) => sum + Math.floor(c / 5), 0);
    if (planOf(lines) === was) { kept++; assert.match(heart, others < n ? /the other types have runes for \d at most$/ : /no path with fewer came$/); continue; }
    other++;
    assert.match(heart, /^L_GROUPS_HEART=\d of \d groups, in the place of [123] of \d \(first=\d for \d\)$/);
    assert.ok(heartless(lines) >= Math.min(n, others) && lineOf(lines, 'L_GROUPS_RESULT').endsWith(' ok'), `board ${seed}, ${n}: ${lineOf(lines, 'L_GROUPS=')}`);
    const route = lineOf(lines, 'PATH=').slice(5).split(' ').map(p => { const [x, y] = p.split(',').map(Number); return { x, y }; }), after = replayOn(types, route), mine = ownGroups(after).filter(isL);
    assert.ok(mine.length >= n && mine.filter(g => after[g[0]] !== H).length === heartless(lines));
  }
  assert.ok(other >= 5 && kept >= 2, `${other} other plans, ${kept} kept`);
});

test('Heart comes last: a marked Heart is what he wants; the time limit is one for both searches, and a second search that it cuts leaves the first plan; never fewer groups', () => {
  const [seed, n, was] = NEEDED_HEART.find(([s, k]) => planOf(mode(randomBoard(s), small(k), {}, NO_CORNERS)) !== NEEDED_HEART.find(x => x[0] === s && x[1] === k)[2]), types = randomBoard(seed);
  const marked = [2, 7, 8, 9].map(s => randomBoard(s)).find(b => M.colourCounts(b)[H] >= 5), h = mode(marked, ['--l-groups=1,h', '--max-moves=60', '--search-ms=0', '--search-states=60000'], {}, NO_CORNERS);
  assert.deepStrictEqual([lineOf(h, 'L_GROUPS_HEART'), h.filter(l => l.startsWith('L_GROUPS_WORK')).length, lineOf(h, 'L_GROUPS=').includes('Heart@')], ['', 2, true]);   // (one for the combos, one for the corners)
  // the second search gets the options of the first one, the groups that its plan has, and what is left of the time
  const asked = [], real = M.moreCombos, spy = { moreCombos: (t, found, o) => { asked.push([o.count, o.hearts, o.states, o.late()]); return real(t, found, o); } };
  mode(types, small(n), {}, spy);
  assert.deepStrictEqual(asked, [[n, Infinity, 60000, false], [n, asked[1][1], 60000, false]]);
  assert.ok(asked[1][1] < n);
  let calls = 0;
  const cut = mode(types, [`--l-groups=${n}`, '--max-moves=60', '--search-ms=2000', '--search-states=60000'], { started: 0, now: () => (calls === 2 ? 1e6 : 0) }, { moreCombos: (t, found, o) => { calls++; return real(t, found, o); } });
  assert.strictEqual(planOf(cut), was);
  assert.match(cut.filter(l => l.startsWith('L_GROUPS_WORK'))[1], /^L_GROUPS_WORK states=0 of 60000 ms=\d+ stopped_by=time \(the time limit of 10000 ms from the start of the program cut the search for fewer Heart groups: /);
  assert.match(lineOf(cut, 'L_GROUPS_HEART='), /the time cut the second search, so the first plan stays$/);
  calls = 0;   // also when it had found one already
  const late = mode(types, [`--l-groups=${n}`, '--max-moves=60', '--search-ms=2000', '--search-states=60000'], {}, { ...NO_CORNERS, moreCombos: (t, found, o) => (++calls === 2 ? { ...real(t, found, o), over: 'time' } : real(t, found, o)) });
  assert.deepStrictEqual([planOf(late), calls, late.some(l => l.includes('fewer Heart groups, beam'))], [was, 2, true]);
  for (const [groups, needed] of [[[W, H], 1], [[W, F], 0], [[H, H], 2], [[W, F, H], 0], [[W, H, H], 1]]) assert.strictEqual(M.heartsNeeded(groups.map(type => ({ type })), 2), needed);
  // two are asked, and by chance three came, two of them Heart: the second search asks for three, first without Heart and then with one
  const solved = filler([D, F]), walk = [{ x: 2, y: 1 }, { x: 2, y: 0 }, { x: 3, y: 0 }, { x: 3, y: 1 }];
  put(solved, L_CELLS.b(0, 0), W); put(solved, L_CELLS.c(3, 0), H); put(solved, L_CELLS.a(1, 2), H);
  const start = replayOn(solved, walk), path = walk.slice().reverse(), plan = { path, after: solved, states: 5, ...M.shapeGroups(solved, 'L') }, more = [];
  assert.deepStrictEqual([replayOn(start, path), plan.hits.length], [solved, 3]);
  const lines = mode(start, small(2), {}, { ...NO_CORNERS, planShapes: () => plan, moreCombos: (t, found, o) => { more.push([o.count, o.hearts]); return { best: found, states: 0, over: null }; } });
  assert.deepStrictEqual(more, [[2, Infinity], [3, 0], [3, 1]]);
  assert.deepStrictEqual([lineOf(lines, 'L_GROUPS_HEART='), lineOf(lines, 'PATH=')], ['L_GROUPS_HEART=2 of 3 groups: no path with fewer came', 'PATH=' + path.map(p => `${p.x},${p.y}`).join(' ')]);
});

test('Heart comes last for T and + too (issue #195, L3): a plan that needs a Heart shape gives way to one with as many shapes of the other types; a marked type has one search', () => {
  for (const [shape, n, seed] of [['T', 1, 2], ['T', 2, 8], ['+', 1, 8], ['+', 2, 12]]) {
    const types = randomBoard(seed), limits = ['--max-moves=60', '--search-ms=0', '--search-states=60000'], lines = mode(types, [`--shape-groups=${shape},${n}`, ...limits], {}, NO_CORNERS), what = `${shape} x${n} on board ${seed}`;
    assert.match(lineOf(lines, 'SHAPE_GROUPS_HEART='), new RegExp(`^SHAPE_GROUPS_HEART=0 of ${n} groups, in the place of 1 of ${n} \\(first=\\d for \\d\\)$`), what);
    const route = lineOf(lines, 'PATH=').slice(5).split(' ').map(p => { const [x, y] = p.split(',').map(Number); return { x, y }; }), after = replayOn(types, route);
    assert.ok(ownGroups(after).filter(g => at(g, shape) >= 0 && after[g[0]] !== H).length >= n, what);
    assert.strictEqual(heartless(lines, 'SHAPE_GROUPS='), n, what);
    assert.strictEqual(lineOf(mode(types, [`--shape-groups=${shape},1,h`, ...limits], {}, NO_CORNERS), 'SHAPE_GROUPS_HEART'), '', what);   // he marked Heart
  }
});

// ----------------------------------------------------------------------------------------------------------- fewer corners (issue #193)
const cornersOn = path => { let n = 0; for (let i = 2; i < path.length; i++) if ((path[i].x === path[i - 1].x) !== (path[i - 1].x === path[i - 2].x) || path[i].x - path[i - 2].x === 0 && path[i].y === path[i - 2].y) n++; return n; };   // (a step back would be a corner too)
test('fewerCorners: the same shapes in the same places and as many combos, with fewer corners inside the route limit; the plan stays when no better one comes', () => {
  assert.deepStrictEqual([[[0, 0]], [[0, 0], [1, 0]], [[0, 0], [1, 0], [2, 0]], [[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 0], [1, 1], [2, 1], [3, 1], [3, 0]]].map(p => M.cornersOf(p.map(([x, y]) => ({ x, y })))), [0, 0, 0, 1, 3]);
  let before = 0, now = 0, better = 0, plans = 0, longer = 0;
  for (const [types, shape, count] of [[HARD_L, 'L', 3], [FIRST_L, 'L', 2], ...[21, 22, 23].flatMap(seed => [[randomBoard(seed), 'L', 1], [randomBoard(seed), 'T', 2], [randomBoard(seed), '+', 1]])]) {
    const o = { shape, count, colour: null, maxMoves: 57 }, first = M.planShapes(types, { ...o, beam: 100, states: 240000 }), plan = M.moreCombos(types, first.path ? first : null, { ...o, states: 200000 }).best;
    if (!plan) continue;
    const { best, states, over } = M.fewerCorners(types, plan, { shape, maxMoves: 57 }), after = replayOn(types, best.path), own = ownGroups(after).map(g => g.join()), was = ownGroups(replayOn(types, plan.path));
    assert.ok(plan.hits.every(h => own.includes(h.cells.join()) && after[h.cells[0]] === h.type), `${shape} x${count}: another shape`);
    assert.ok(own.length >= was.length && best.path.length - 1 <= 57 && states > 0 && over === null, `${shape} x${count}: ${own.length} combos of ${was.length}`);
    assert.deepStrictEqual([best.after, best.groups.length, best.hits.length >= plan.hits.length, M.cornersOf(best.path)], [after, own.length, true, cornersOn(best.path)]);
    assert.ok(best === plan || cornersOn(best.path) < cornersOn(plan.path) || own.length > was.length || best.path.length < plan.path.length);
    [before, now, better, plans] = [before + cornersOn(plan.path), now + cornersOn(best.path), better + (best !== plan), plans + 1];
    assert.strictEqual(M.fewerCorners(types, best, { shape, maxMoves: 57, late: () => true }).best, best);   // the time is over: the plan stays
    longer += best.path.length > plan.path.length;   // a route with fewer corners can be a longer one, and never one above the limit
    assert.ok(M.fewerCorners(types, plan, { shape, maxMoves: plan.path.length - 1 }).best.path.length <= plan.path.length);
  }
  assert.ok(plans >= 9 && better >= 7 && longer >= 1 && now < 0.68 * before, `${plans} plans, ${longer} longer, ${better} with fewer corners: ${before} corners, now ${now}`);   // (287 and 183; with no price for a corner 210)
  // a route without a corner stays: nothing is better
  const solved = put(filler([F, G, D, H]), L_CELLS.a(1, 1), W), one = replayOn(solved, [{ x: 3, y: 4 }, { x: 3, y: 3 }]), plan = { path: [{ x: 3, y: 3 }, { x: 3, y: 4 }], after: solved, ...M.shapeGroups(solved, 'L') };
  assert.deepStrictEqual([M.shapeGroups(one, 'L').hits.length, plan.hits.length], [0, 1]);
  assert.strictEqual(M.fewerCorners(one, plan, { shape: 'L', maxMoves: 57 }).best, plan);
});

test('--l-groups and --shape-groups end with the search for fewer corners: its step, its work and the number of corners are in the log, and the route is the one with them', () => {
  for (const option of ['--l-groups=3', '--shape-groups=T,1']) {
    const lines = mode(HARD_L, [option, '--max-moves=57', '--search-ms=0', '--search-states=200000']), name = option.startsWith('--l') ? 'L_GROUPS' : 'SHAPE_GROUPS', old = mode(HARD_L, [option, '--max-moves=57', '--search-ms=0', '--search-states=200000'], {}, NO_CORNERS);
    const route = l => lineOf(l, 'PATH=').slice(5).split(' ').map(p => { const [x, y] = p.split(',').map(Number); return { x, y }; }), said = new RegExp(`^${name}_CORNERS=(\\d+) \\(before the search for fewer: (\\d+)\\)$`).exec(lineOf(lines, name + '_CORNERS'));
    assert.deepStrictEqual(said.slice(1).map(Number), [cornersOn(route(lines)), cornersOn(route(old))]);
    assert.ok(+said[1] < +said[2], said[0]);
    assert.match(lines.filter(l => l.startsWith(name + '_STEP=')).pop(), new RegExp(`^${name}_STEP=\\d+ fewer corners: groups=\\d first=\\d+ combos=\\d+ moves=${route(lines).length - 1} states=\\d+$`));
    assert.match(lines.filter(l => l.startsWith(name + '_WORK')).pop(), new RegExp(`^${name}_WORK states=\\d+ ms=\\d+ finished=all_rungs \\(the same plan on every machine\\)$`));
    const groups = l => ownGroups(replayOn(HARD_L, route(l))).length;
    assert.ok(groups(lines) >= groups(old));
  }
  // the time limit cuts it: the plan of the searches before it stays, and the log says so
  let looks = 0;
  const real = M.fewerCorners, cut = mode(HARD_L, ['--l-groups=3', '--max-moves=57', '--search-ms=2000', '--search-states=200000'], { started: 0, now: () => looks }, { fewerCorners: (types, plan, o) => { looks = 1e6; return real(types, plan, o); } });
  assert.match(cut.filter(l => l.startsWith('L_GROUPS_WORK')).pop(), /stopped_by=time \(the time limit of 10000 ms from the start of the program cut the search for fewer corners: another run can find another plan\)$/);
  assert.strictEqual(lineOf(cut, 'PATH='), lineOf(mode(HARD_L, ['--l-groups=3', '--max-moves=57', '--search-ms=0', '--search-states=200000'], {}, NO_CORNERS), 'PATH='));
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

test('autospin --l-groups=3 on a board of the first L shield of the phone: the three groups and more combos beside them; the lines name each step and the work', () => {
  const { code, out } = cli(HARD_L, '--l-groups=3', '--max-moves=120', '--search-states=300000', '--search-ms=0');   // (issue #155, L9: no time limit, so a pause of the machine does not end it)
  assert.strictEqual(code, 0, out);
  const steps = [...out.matchAll(/^\[TOS\] L_GROUPS_STEP=(\d+) .*: groups=(\d) first=(\d+) combos=(\d+) moves=(\d+) states=(\d+)$/gm)].map(m => m.slice(1).map(Number)), last = steps[steps.length - 1];
  assert.deepStrictEqual(steps[0], [1, 3, 4, 4, 20, 4538]);
  assert.ok(steps.length >= 2 && steps.every((s, i) => s[0] === i + 1 && s[1] >= 3) && last[2] >= 5, 'the leader skills of the game start at 5 combos');
  const route = /^\[TOS\] PATH=(.*)$/m.exec(out)[1].split(' ').map(p => { const [x, y] = p.split(',').map(Number); return { x, y }; }), own = ownGroups(replayOn(HARD_L, route));
  assert.deepStrictEqual([own.filter(isL).length, own.length, route.length - 1], [last[1], last[2], last[4]]);
  assert.match(out, /^\[TOS\] L_GROUPS_RESULT=3\/3 ok$/m);
  assert.match(out, new RegExp(`^\\[TOS\\] SOLVE ms=\\d+ engine=MechSearch\\(l-groups\\) .* first=${own.length} `, 'm'));
  assert.match(out, /^\[TOS\] L_GROUPS_WORK states=\d+ of 300000 ms=\d+ stopped_by=states \(the same plan on every machine\)$/m);
  assert.doesNotMatch(out, /ABORT|MISS|WARNING/i);
});

/** mech-mode.js in this process on TYPES: its lines. IO: the clock of the test (now, started). FAKE: functions in the place of those of mech-search.js. */
function mode(types, args, io = {}, fake = {}) {
  const lines = [], log = console.log, real = Object.fromEntries(Object.keys(fake).map(name => [name, M[name]])), cells = [0, 1, 2, 3, 4].map(y => types.slice(y * 6, y * 6 + 6).map(type => ({ type })));
  Object.assign(M, fake);
  console.log = text => lines.push(text.replace('[TOS] ', ''));
  try { require('./mech-mode.js').run(['--board', 'x', '--dry', ...args], cells, { cellLabel: c => M.NAMES[c.type], logBoard() {}, ...io }); return lines; } finally { Object.assign(M, real); console.log = log; }
}
const lineOf = (lines, name) => lines.filter(l => l.startsWith(name)).join('\n');
/** A clock of the test: STEP ms more at each look. The search looks one time for each move of a beam (about 240 states with beam 100). */
const ticking = (step, start = 0) => { const clock = { at: start, started: 0, now: () => (clock.at += step) }; return clock; };

test('the time limit of --l-groups (review 163, M1): 10 s for the fast search and 18 s for the default one, from the start of the program; the best plan so far is the answer', () => {
  const first = M.planShapes(HARD_L, FIRST_ROUTE), whole = beyond(HARD_L, first, 600000);
  for (const [options, budget, limit] of [[['--search-ms=2000'], 6000000, 10000], [[], 12000000, 18000], [['--search-ms=60000'], 12000000, 18000]]) {
    const clock = ticking(10), lines = mode(HARD_L, ['--l-groups=3', '--max-moves=120', ...options], clock), work = lineOf(lines, 'L_GROUPS_WORK');
    const [, states, of] = /^L_GROUPS_WORK states=(\d+) of (\d+) ms=\d+ stopped_by=time \(the time limit of \d+ ms from the start of the program cut the search for more combos: /.exec(work) ?? [0, NaN, NaN];
    assert.strictEqual(+of, budget, work);
    assert.ok(work.includes(` ${limit} ms from the start`) && clock.at >= limit && clock.at < limit + 100, `${work} | the clock stands at ${clock.at}`);
    const best = whole.seen.filter(p => p.states <= +states).pop();
    assert.strictEqual(lineOf(lines, 'PATH='), 'PATH=' + best.path.map(p => `${p.x},${p.y}`).join(' '), 'the plan that the search had at that moment');
    assert.strictEqual(lineOf(lines, 'L_GROUPS_RESULT'), 'L_GROUPS_RESULT=3/3 ok');
    assert.ok(best.groups.length > first.groups.length);
  }
  const free = mode(HARD_L, ['--l-groups=3', '--max-moves=120', '--search-ms=0', '--search-states=100000'], ticking(1e6));
  assert.match(lineOf(free, 'L_GROUPS_WORK'), /^L_GROUPS_WORK states=\d+ of 100000 ms=\d+ stopped_by=states /, 'no limit');
});

test('the first phase lies inside the time limit and has half of it: a board of the battle where it finds nothing gets its plan from the second phase also on a slow PC', () => {
  const types = [...'hfddhlhhdwdhfglflgdwlgfdhwglwd'].map(c => M.LETTERS.indexOf(c)), clock = ticking(10), lines = mode(types, ['--l-groups=3', '--max-moves=120', '--search-ms=2000'], clock);
  assert.match(lineOf(lines, 'ESCALATE'), /^ESCALATE beam=100 maxPath=120 result=short states=\d+ stopped_by=time$/, 'one rung, and the time cut it');
  assert.match(lineOf(lines, 'L_GROUPS_STEP=1 '), /^L_GROUPS_STEP=1 beam 100: groups=3 /);
  assert.match(lineOf(lines, 'L_GROUPS_WORK'), /stopped_by=time /);
  assert.strictEqual(lineOf(lines, 'L_GROUPS_RESULT'), 'L_GROUPS_RESULT=3/3 ok');
  assert.ok(clock.at >= 10000 && clock.at < 10100, String(clock.at));
  // the time cut the first phase and not the second one: the log says that another run can find another plan
  const cut = mode(types, ['--l-groups=3', '--max-moves=120', '--search-ms=2000', '--search-states=20000'], ticking(1, 4990));   // 10 ms are left for the first phase, then 5 s for the second one
  assert.match(lineOf(cut, 'L_GROUPS_WORK'), /^L_GROUPS_WORK states=2\d{4} of 20000 ms=\d+ stopped_by=time \(the time limit of 10000 ms from the start of the program cut the search for the groups, /);
  // no time at all: no plan, no search, and the words say that it is no proof
  const none = mode(types, ['--l-groups=3', '--max-moves=120'], { started: 0, now: () => 1e6 });
  assert.match(lineOf(none, 'L_GROUPS_WORK'), /^L_GROUPS_WORK states=0 of 12000000 ms=0 stopped_by=time /);
  assert.match(lineOf(none, 'ABORT'), /^ABORT=mech-not-found no exact route within 120 moves and 0 states \(the time limit cut the search; NOT a proof\), and then 0 states of the search that also counts the combos \(cut by the time limit\) \(no touch sent\)$/);
  const twelve = HARD_L.map((t, i) => (i % 5 < 2 ? W : t === W ? F : t)), squares = mode(twelve, ['--squares=3,w', '--max-moves=20', '--search-states=3000'], { started: 0, now: () => 1e6 });   // twelve Water: the search begins
  assert.match(lineOf(squares, 'ESCALATE'), /^ESCALATE beam=100 maxPath=20 result=(?:met|short) states=[1-9]\d*(?:$|\n)/, '--squares has no time limit, as before');
});

test('a miss of --l-groups names the work of both phases, and if more time can change it (issue #155, L3)', () => {
  const said = (...options) => { const lines = mode(HARD_L, ['--l-groups=3', ...options]), work = /^L_GROUPS_WORK states=(\d+) /.exec(lineOf(lines, 'L_GROUPS_WORK'))[1]; return [work, lineOf(lines, 'ABORT')]; };
  const [all, ended] = said('--max-moves=6', '--search-ms=0'), [few, used] = said('--max-moves=6', '--search-ms=0', '--search-states=3000');
  assert.match(ended, new RegExp(`^ABORT=mech-not-found no exact route within 6 moves and 360000 states \\(\\d+ configurations tried; NOT a proof\\), and then ${all} states of the search that also counts the combos \\(all its rungs ended: more time changes nothing\\) \\(no touch sent\\)$`));
  assert.match(used, new RegExp(`, and then ${few} states of the search that also counts the combos \\(its work budget is used\\) `));
  assert.ok(+all > +few && +few >= 3000, `${all} ${few}`);
});

test('the time limits fit the callers: the app waits for two searches in one plan call, turn.py for one', () => {
  const { limitOf } = require('./search-limit.js'), read = file => fs.readFileSync(path.join(__dirname, '..', ...file.split('/')), 'utf8'), number = (file, pattern) => Number(pattern.exec(read(file))[1].replace(/_/g, ''));
  assert.deepStrictEqual([0, 1000, 2000, 8000, 999999].map(limitOf), [0, 5000, 10000, 18000, 18000]);
  assert.match(read('bridge/core.py'), /^SPEEDS = \{'full': \(\(\), None\), 'fast': \(\('--search-ms=2000',\), \(\)\)\}/m, 'the searches that the service starts: fast, and the default one when it gave no plan');
  const app = number('android/app/src/main/kotlin/dev/autospinner/client/net/Bridge.kt', /^class Limits\(.*\bplan: Int = ([\d_]+)/m), turn = 1000 * number('.agents/skills/tos-phone-tour/scripts/turn.py', /'--solver-seconds', type=int, default=(\d+)/);
  assert.ok(limitOf(2000) + limitOf(8000) + 10000 <= app, `10 s of ${app} ms are left for the rest of a plan call (4.0 s at most in 102 recorded ones)`);
  assert.ok(limitOf(8000) + 1500 <= turn, `turn.py ends the program after ${turn} ms`);
});

test('autospin.js hands the start of the program to --l-groups: a program that runs since 1000 s when the board is read has no time left', () => {
  const file = path.join(SCRATCH, 'late-clock.js'), rows = path.join(SCRATCH, 'late.board');   // the first look at the clock is the one of autospin.js at its start
  fs.writeFileSync(file, 'let looks = 0; globalThis.performance = { now: () => (looks++ ? 1e6 : 0) };\n');
  fs.writeFileSync(rows, board(HARD_L));
  const run = spawnSync(process.execPath, ['-r', file, path.join(__dirname, 'autospin.js'), '--board', rows, '--dry', '--raw-board-log', '--l-groups=3'], { encoding: 'utf8' });
  assert.match(run.stdout, /^\[TOS\] L_GROUPS_WORK states=0 of 12000000 ms=0 stopped_by=time /m, run.stdout + run.stderr);
});

test('the budgets of the two phases (review 163, L1): the first one never has more than 600,000 states, the second one 6 million for the fast search and 12 million for the default one', () => {
  const budgets = (...args) => {
    const asked = [], lines = mode(HARD_L, ['--l-groups=3', ...args], {}, { planShapes: (_, o) => { asked.push(o.states); return { path: null, why: 'nothing', states: o.states }; }, moreCombos: (_, found, o) => { asked.push(o.states); return { best: found, states: 0, over: null }; } });
    assert.deepStrictEqual(lines.filter(l => l.startsWith('ESCALATE')).map(l => Number(/states=(\d+)/.exec(l)[1])), asked.slice(0, 2));
    assert.match(lineOf(lines, 'L_GROUPS_WORK'), new RegExp(`^L_GROUPS_WORK states=0 of ${asked[2]} `));
    return asked;
  };
  assert.deepStrictEqual(budgets('--search-ms=2000'), [240000, 360000, 6000000]);
  assert.deepStrictEqual(budgets(), [240000, 360000, 12000000]);
  assert.deepStrictEqual(budgets('--search-ms=60000'), [240000, 360000, 12000000]);
  assert.deepStrictEqual(budgets('--search-states=2000000'), [240000, 360000, 2000000]);
  assert.deepStrictEqual(budgets('--search-states=5000'), [2000, 3000, 5000]);
});

test('a plan of the second phase that is not what it says is an error and no plan: the groups, the combos and the route limit are replayed', () => {
  const mode = require('./mech-mode.js'), good = M.planShapes(HARD_L, FIRST_ROUTE), real = M.moreCombos, log = console.log;
  const go = (change, limit = 120) => {
    const lines = [], cells = [0, 1, 2, 3, 4].map(y => HARD_L.slice(y * 6, y * 6 + 6).map(type => ({ type })));
    M.moreCombos = (types, first) => ({ best: change(first), states: 1, over: null });
    console.log = text => lines.push(text);
    try { mode.run(['--board', 'x', '--dry', '--l-groups=3', `--max-moves=${limit}`], cells, { cellLabel: c => M.NAMES[c.type], logBoard() {} }); return lines; } finally { M.moreCombos = real; console.log = log; }
  };
  assert.ok(go(first => first).some(l => /L_GROUPS_RESULT=3\/3 ok/.test(l)));
  assert.throws(() => go(first => ({ ...first, path: first.path.slice(0, 9) })), /failed its own replay/, 'a route that does not make the groups');
  assert.throws(() => go(first => ({ ...first, hits: first.hits.slice(0, 2) })), /failed its own replay/, 'two groups');
  assert.throws(() => go(first => ({ ...first, hits: first.hits.map(h => ({ ...h, cells: h.cells.map(i => (i + 6) % 30) })) })), /failed its own replay/, 'groups in other cells');
  assert.throws(() => go(first => ({ ...first, path: [...first.path, ...Array.from({ length: 102 }, (_, k) => first.path[first.path.length - 2 + (k % 2)])] })), /failed its own replay/, 'a route over the limit');
  assert.strictEqual(good.hits.length, 3);
});

test('autospin --shape-groups: the same lines with the name of the shape, and each refusal names it; L is no value of it, and no other spelling is one', () => {
  for (const [value, count, shape, colour] of [['T,2', 2, 'T', 'any'], ['+,1', 1, '+', 'any'], ['T,1,g', 1, 'T', 'Wood']]) {
    const { code, out } = cli(HARD_L.map((t, i) => (i % 7 === 0 ? G : t)), `--shape-groups=${value}`, '--max-moves=120', '--search-states=100000', '--search-ms=0');
    assert.strictEqual(code, 0, out);
    assert.match(out, new RegExp(`^\\[TOS\\] MECH_TARGET=shape-groups shape=\\${shape} groups=${count} colour=${colour} `.replace('\\T', 'T'), 'm'));
    assert.match(out, new RegExp(`^\\[TOS\\] SHAPE_GROUPS_RESULT=\\d/${count} ok$`, 'm'));
    assert.match(out, /^\[TOS\] SHAPE_GROUPS_WORK states=\d+ of 100000 ms=\d+ (?:stopped_by=states|finished=all_rungs) \(the same plan on every machine\)$/m);
    assert.match(out, /^\[TOS\] SOLVE ms=\d+ engine=MechSearch\(shape-groups\) /m);
    assert.doesNotMatch(out, /ABORT|MISS|WARNING|L_GROUPS=/i);
    const board0 = [...out.matchAll(/^\[TOS\] BOARD_ROW\d=(.*)$/gm)].flatMap(m => m[1].split(',')).map(name => NAME_TYPE[name]), route = /^\[TOS\] PATH=(.*)$/m.exec(out)[1].split(' ').map(p => { const [x, y] = p.split(',').map(Number); return { x, y }; });
    const after = replayOn(board0, route), hits = ownGroups(after).filter(g => at(g, shape) >= 0 && (colour === 'any' || after[g[0]] === G)).map(g => M.NAMES[after[g[0]]] + '@' + g.map(i => `${i % 6},${(i / 6) | 0}`).join('+'));
    assert.deepStrictEqual(/^\[TOS\] SHAPE_GROUPS=(.*)$/m.exec(out)[1].split(' ').sort(), hits.sort());
    assert.ok(hits.length >= count);
  }
  const types = randomBoard(2), said = (...args) => cli(types, ...args).out;
  assert.match(said('--shape-groups=+,1', '--start=0,0'), /ABORT=mech-combined \+ shape: --start=0,0 cannot/);
  assert.match(said('--shape-groups=T,1', '--first-combos=5+'), /ABORT=mech-combined T shape: --first-combos=5\+ cannot/);
  assert.match(said('--shape-groups=T,3', '--max-moves=2', '--search-ms=0'), /ABORT=mech-not-found T shape: no exact route within 2 moves and /);
  assert.match(cli(types.map(t => (t === W ? F : t)), '--shape-groups=+,1,w').out, /ABORT=mech-not-found \+ shape: count: the board holds Water 0, .*: at most 0 group\(s\) of 5 runes of Water can form/);
  for (const wrong of ['L,1', 'T', 'T,4', 'T,0', '+,1,x', 't,1', '1,T', 'T,1,w,f']) assert.match(said(`--shape-groups=${wrong}`), /ABORT=mech-combined --shape-groups|ERROR=--shape-groups=SHAPE,N/, wrong);
  assert.notStrictEqual(cli(types, '--shape-groups=T,1', '--l-groups=1').code, 0);
  assert.notStrictEqual(cli(types, '--shape-groups=T,1', '--combo-policy=auto').code, 0);
  const marked = mode(types, ['--shape-groups=T,1'], { cellLabel: () => 'Water+' });
  assert.match(lineOf(marked, 'ABORT'), /^ABORT=mech-unknown-cell T shape: 0,0:Water\+ 1,0:Water\+ /);
});

test('autospin --l-groups takes --search-ms as the time limit of the second phase; the other mechanic targets refuse it as before', () => {
  const types = randomBoard(2);
  assert.match(cli(types, '--l-groups=1', '--search-ms=2000', '--search-states=30000').out, /^\[TOS\] L_GROUPS_RESULT=\d\/1 ok$/m);
  assert.match(cli(types, '--squares=3,a', '--search-ms=2000').out, /ABORT=mech-combined --search-ms=2000/);
  assert.match(cli(types, '--l-groups=1', '--search-ms=2s').out, /ABORT=mech-combined --search-ms=2s/);
});

test('autospin --colour-runes and --squares print their result lines; a proof by counts is an ABORT without a route', () => {
  const types = randomBoard(6);
  const a = cli(types, '--colour-runes=w,4', '--max-moves=30');
  assert.match(a.out, /^\[TOS\] COLOUR_RUNES_RESULT=Water:\d+\/4 ok$/m, a.out);
  assert.doesNotMatch(a.out, /_STEP=|_WORK /, 'the second phase belongs to --l-groups only');
  const few = types.map(t => (t === W ? F : t)); few[0] = W; few[1] = W;
  const b = cli(few, '--colour-runes=w,4');
  assert.match(b.out, /ABORT=mech-not-found count: the board holds 2 Water/);
  assert.doesNotMatch(b.out, /^\[TOS\] PATH=/m);
  const c = cli(types, '--squares=4,a', '--max-moves=10');
  const twelve = types.map((t, i) => (i % 5 < 2 ? W : t === W ? F : t)), d = cli(twelve, '--squares=3,w', '--max-moves=30', '--search-states=60000');   // twelve Water: a 3x3 square is possible
  assert.match(d.out, /^\[TOS\] SQUARES_RESULT=1\/1 ok$/m);
  assert.doesNotMatch(d.out, /_STEP=|_WORK /);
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
  assert.match(source, /if \(process\.argv\.some\(a => \/\^--\(\?:l-groups\|shape-groups\|squares\|colour-runes\)=\/\.test\(a\)\)\) return require/);
});

let failed = 0;
for (const { name, fn } of tests) {
  try { fn(); console.log('ok   ' + name); } catch (error) { failed++; console.log('FAIL ' + name + '\n' + (error.stack || error)); }
}
console.log(`${tests.length - failed}/${tests.length} passed`);
process.exit(failed ? 1 : 0);
