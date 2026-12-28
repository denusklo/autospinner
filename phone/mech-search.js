'use strict';
// Work order 75: first-batch SHAPE and COLOUR-COUNT targets that the ordinary solver has no flag for. Built from text and constructed
// boards only (no phone has met this code): every target is inert unless a stage plan names it (turn.py passes --l-groups, --squares
// or --colour-runes only for a wave whose plan has the field `mechanics`; docs/game/mechanics-plan.md, sections a, e, f).
//
// Rule texts the targets come from (quoted from the wiki records named in mechanics-plan.md; the fandom wiki answers 403 to curl, so the quotes are those
// of the plan file):
//  e  ES7281 L字盾【≥3組】: 「以【L】形首批消除 ≥3 組 5 粒符石 ⇒ 才能對敵人造成傷害 ⇒ 否則敵人承受傷害變為 1」. Example of one group: `X../X../XXX`.
//     "Each group is one color; the colors need not differ. Cascades and bonus combos do not count." So: a combo group of the FIRST batch (the
//     connected cells of one colour that BoardSimulator.findComboGroups merges, the model of the whole solver) whose cell set is exactly
//     an L of five runes (two arms of 3 sharing the elbow cell, 4 rotations). A group of six (an arm of 4) is NOT an L (the group is the combo).
//  f  靈罩: 「以指定【正方 3×3】或【正方 4×4】形首批消除 ≥1 組 9 粒 / 16 粒指定種類符石，增加 1 重『靈罩』(上限 99 重)」: a first-batch group whose
//     cell set is exactly a 3x3 (4x4) square of the specified colour.
//  a  冰炎印記 等: 「每回合所有<colour>符石 ⇒ 添加…印記」「每消除 1 粒…印記符石 ⇒ 敵人減少 1 層…之氣」: every rune of the paired colour is marked each
//     turn, so the marked runes of a turn are the runes of that colour and the target is the count of that colour in the FIRST batch (寒: only first-batch runes can be cleared).
//
// Search: a deterministic beam. Work is counted in generated states (opts.states). A time limit (opts.late, only --l-groups has one) can only cut. A solution is only returned after an
// exact replay of the route (verify*), so a heuristic cannot return a plan that misses its target.
// Work order 163, points 9 and 9b (the first L shield on the phone, 2026-12-26: a move with 3 combos did 107 million damage, a move with 5 or 6 did 37 to 65 billion): moreCombos is a second phase after
// planShapes. The first route with the groups stays; then a quick beam looks for more combos in the first batch beside the groups. Each of its plans has the groups that were asked for.
const { Board, BoardSimulator } = require('../algorithm.js');

const WIDTH = 6, HEIGHT = 5, SIZE = 30;
const LETTERS = 'wfgldh';
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];

const NEIGHBORS = Array.from({ length: SIZE }, (_, i) => {
  const x = i % WIDTH, y = (i / WIDTH) | 0, out = [];
  if (x > 0) out.push(i - 1);
  if (x + 1 < WIDTH) out.push(i + 1);
  if (y > 0) out.push(i - WIDTH);
  if (y + 1 < HEIGHT) out.push(i + WIDTH);
  return out;
});
const DIST = Array.from({ length: SIZE }, (_, a) => Array.from({ length: SIZE }, (_, b) =>
  Math.abs(a % WIDTH - b % WIDTH) + Math.abs(((a / WIDTH) | 0) - ((b / WIDTH) | 0))));
const NEAREST = DIST.map(row => Array.from({ length: SIZE }, (_, i) => i).sort((a, b) => row[a] - row[b] || a - b));

// ---------------------------------------------------------------------------------------------------------------- shapes
function normalise(cells) {   // [[x, y]] -> sorted key at the origin
  const minX = Math.min(...cells.map(c => c[0])), minY = Math.min(...cells.map(c => c[1]));
  return cells.map(([x, y]) => `${x - minX},${y - minY}`).sort().join(' ');
}
function rotations(cells) {
  const seen = new Map();
  let cur = cells;
  for (let r = 0; r < 4; r++) {
    seen.set(normalise(cur), cur.map(([x, y]) => [x - Math.min(...cur.map(c => c[0])), y - Math.min(...cur.map(c => c[1]))]));
    cur = cur.map(([x, y]) => [-y, x]);
  }
  return [...seen.values()];
}
const L_BASE = [[0, 0], [0, 1], [0, 2], [1, 2], [2, 2]];   // X.. / X.. / XXX
const T_BASE = [[0, 0], [1, 0], [2, 0], [1, 1], [1, 2]];   // XXX / .X. / .X.
const PLUS_BASE = [[1, 0], [0, 1], [1, 1], [2, 1], [1, 2]];   // .X. / XXX / .X.
const square = k => Array.from({ length: k * k }, (_, i) => [i % k, (i / k) | 0]);
const SHAPES = {
  L: rotations(L_BASE),
  T: rotations(T_BASE),       // four directions
  '+': rotations(PLUS_BASE),  // one
  square3: [square(3)],
  square4: [square(4)],
};

// All placements of the shape rotations on the board: [{cells: [index...], key}], in a fixed order.
function placements(rots) {
  const out = [];
  for (const rot of rots) {
    const w = Math.max(...rot.map(c => c[0])) + 1, h = Math.max(...rot.map(c => c[1])) + 1;
    for (let y0 = 0; y0 + h <= HEIGHT; y0++) for (let x0 = 0; x0 + w <= WIDTH; x0++) {
      const cells = rot.map(([x, y]) => (y0 + y) * WIDTH + x0 + x).sort((a, b) => a - b);
      out.push({ cells, key: cells.join(',') });
    }
  }
  return out;
}

function toBoard(flat) {
  const board = new Board(WIDTH, HEIGHT);
  board.fromArray(Array.from({ length: HEIGHT }, (_, y) => Array.from(flat.slice(y * WIDTH, (y + 1) * WIDTH))));
  return board;
}
function replay(types, path) {   // path: [{x, y}], the drag swaps the touched rune along it
  const flat = Array.from(types);
  for (let i = 1; i < path.length; i++) {
    const a = path[i - 1].y * WIDTH + path[i - 1].x, b = path[i].y * WIDTH + path[i].x;
    const t = flat[a]; flat[a] = flat[b]; flat[b] = t;
  }
  return flat;
}

// First-batch groups of a flat board: [{type, cells: [index...]}] (the combos of the first batch; cascades are not looked at).
function firstGroups(flat) {
  return BoardSimulator.findComboGroups(toBoard(flat)).map(g => ({ type: g.type, cells: g.cells.map(([x, y]) => y * WIDTH + x).sort((a, b) => a - b) }));
}

// The groups of the first batch whose cell set is exactly one placement of SHAPE (SHAPES key), optionally of one colour.
function shapeGroups(flat, shape, colour = null) {
  const keys = new Set(placements(SHAPES[shape]).map(p => p.key));
  const groups = firstGroups(flat);
  const hits = groups.filter(g => (colour === null || g.type === colour) && keys.has(g.cells.join(',')));
  return { hits, groups };
}

// Issue #155, L4 (the owner: Heart comes last, because a Heart group does not attack in most teams): how many of COUNT groups of the shape must be Heart ones with the groups HITS. The option `hearts` of the
// searches below is the most of them that a plan may need; without it each type counts alike.
const HEART = 5;
const heartsNeeded = (hits, count) => Math.max(0, count - hits.filter(h => h.type !== HEART).length);
const holds = (flat, o) => { const { hits } = shapeGroups(flat, o.shape, o.colour); return hits.length >= o.count && heartsNeeded(hits, o.count) <= o.hearts; };

function firstCount(flat, colour) {   // runes of COLOUR in the first batch
  let n = 0;
  for (const g of firstGroups(flat)) if (g.type === colour) n += g.cells.length;
  return n;
}

// ---------------------------------------------------------------------------------------------------------------- shape search
function colourCounts(types) { const c = Array(6).fill(0); for (const t of types) c[t]++; return c; }
function adjacent(a, b) { return a.some(i => NEIGHBORS[i].some(j => b.includes(j))); }

// cost of putting the runes of one colour on TARGETS: greedy nearest rune per target (as puzzle-route.js distanceCost); BOUNDARY runes of the colour cost a little
function assignCost(have, targets, boundary) {
  let remaining = have, cost = 0;
  for (const t of targets) {
    const rune = NEAREST[t].find(i => remaining & (1 << i));
    if (rune === undefined) return 1e6;
    remaining ^= 1 << rune;
    cost += 10 * DIST[t][rune];
  }
  for (const i of boundary) if (have & (1 << i)) cost += 6;
  return cost;
}

// Candidate configurations: COUNT disjoint placements, each with a colour; two placements of one colour must not touch (their groups would merge)
// and the board must hold enough runes of the colour. Ranked by the greedy cost on the start board, ties by the placement order (deterministic).
// HEARTS: the most placements that can be Heart ones. EACH: how many colourings of one set of placements count, the cheapest first (COLOURINGS).
function configurations(types, rots, count, colourFilter, limit, hearts = Infinity, each = 1) {
  const counts = colourCounts(types);
  const size = rots[0].length;
  const places = placements(rots);
  const colours = (colourFilter === null ? [0, 1, 2, 3, 4, 5] : [colourFilter]).filter(c => c !== HEART || hearts > 0);
  const have = colours.map(c => types.reduce((bits, t, i) => t === c ? bits | (1 << i) : bits, 0));
  const bits = p => p.cells.reduce((b, i) => b | (1 << i), 0);
  const pbits = places.map(bits);
  const single = places.map(p => colours.map((c, ci) => counts[c] >= size ? assignCost(have[ci], p.cells, []) : Infinity));
  const out = [];
  const pick = [];
  const leaves = [];
  const rec = (from, used) => {
    if (pick.length === count) {
      leaves.push({ pick: pick.slice(), lower: pick.reduce((s, i) => s + Math.min(...single[i]), 0) });
      return;
    }
    for (let i = from; i < places.length; i++) {
      if (pbits[i] & used) continue;
      pick.push(i); rec(i + 1, used | pbits[i]); pick.pop();
    }
  };
  rec(0, 0);
  leaves.sort((a, b) => a.lower - b.lower || (a.pick < b.pick ? -1 : a.pick > b.pick ? 1 : 0));
  // the colours of the best-looking placement sets (brute force over the colour of each placement, at most 6^3)
  for (const { pick: chosen } of leaves.slice(0, Math.max(limit * 12, 200))) {
    const found = [], assign = [];
    const go = k => {
      if (k === count) {
        if (assign.filter(ci => colours[ci] === HEART).length > hearts) return;
        const perColour = new Map();
        for (let j = 0; j < count; j++) perColour.set(assign[j], [...(perColour.get(assign[j]) ?? []), j]);
        let cost = 0;
        for (const [ci, js] of perColour) {
          if (counts[colours[ci]] < size * js.length) return;
          for (let a = 0; a < js.length; a++) for (let b = a + 1; b < js.length; b++) if (adjacent(places[chosen[js[a]]].cells, places[chosen[js[b]]].cells)) return;
          cost += js.length === 1 ? single[chosen[js[0]]][ci] : assignCost(have[ci], js.flatMap(j => places[chosen[j]].cells), []);
        }
        found.push({ cost, colours: assign.map(ci => colours[ci]) });
        return;
      }
      for (let ci = 0; ci < colours.length; ci++) {
        if (!Number.isFinite(single[chosen[k]][ci])) continue;
        assign[k] = ci; go(k + 1);
      }
    };
    go(0);
    for (const one of found.sort((a, b) => a.cost - b.cost).slice(0, each)) out.push({ placements: chosen.map(i => places[i]), colours: one.colours, cost: one.cost, order: chosen.slice() });   // (of equal ones the first: the sort is stable)
  }
  out.sort((a, b) => a.cost - b.cost || (a.order < b.order ? -1 : a.order > b.order ? 1 : 0));
  return out.slice(0, limit);
}

// The + has 12 places, and only 8 sets of three of them that do not overlap, so with one colouring for each set the search ends long before its budget. L and T have 48 places: one is enough.
const COLOURINGS = { '+': 12 };

function targetKey(flat, pos) { return String.fromCharCode(...flat, 64 + pos); }

// One beam search towards ONE configuration. Returns {path, states} or {path: null, states}, with late: true when the time limit (o.late) cut it.
function beamToConfiguration(types, config, o) {
  const perColour = new Map();
  config.placements.forEach((p, i) => perColour.set(config.colours[i], [...(perColour.get(config.colours[i]) ?? []), ...p.cells]));
  const spec = [...perColour].map(([colour, cells]) => {
    const boundary = new Set();
    for (const i of cells) for (const j of NEIGHBORS[i]) if (!cells.includes(j)) boundary.add(j);
    return { colour, cells: cells.sort((a, b) => a - b), boundary: [...boundary] };
  });
  const bitsOf = (flat, c) => flat.reduce((b, t, i) => t === c ? b | (1 << i) : b, 0);
  const cost = flat => spec.reduce((s, sp) => s + assignCost(bitsOf(flat, sp.colour), sp.cells, sp.boundary), 0);
  const satisfied = flat => spec.every(sp => sp.cells.every(i => flat[i] === sp.colour));
  let states = Array.from({ length: SIZE }, (_, pos) => ({ flat: Array.from(types), pos, path: [pos], score: 0 }));
  const seen = new Set();
  let used = 0;
  for (let move = 1; move <= o.maxMoves; move++) {
    if (o.late()) return { path: null, states: used, late: true };
    const next = [];
    for (const s of states) {
      for (const n of NEIGHBORS[s.pos]) {
        if (s.path.length > 1 && n === s.path[s.path.length - 2]) continue;
        if (used >= o.states) return { path: null, states: used, exhausted: true };
        used++;
        const flat = s.flat.slice();
        const t = flat[s.pos]; flat[s.pos] = flat[n]; flat[n] = t;
        const key = targetKey(flat, n);
        if (seen.has(key)) continue;
        seen.add(key);
        const path = s.path.concat(n);
        if (satisfied(flat) && o.accept(flat)) return { path: path.map(i => ({ x: i % WIDTH, y: (i / WIDTH) | 0 })), states: used };
        if (move < o.maxMoves) next.push({ flat, pos: n, path, score: -cost(flat) });
      }
    }
    next.sort((a, b) => b.score - a.score);
    states = next.slice(0, o.beam);
    if (!states.length) break;
  }
  return { path: null, states: used };
}

// planShapes(types, {shape: a name of SHAPES, count, colour: 0..5|null, hearts, maxMoves, beam, states, configs, late})
// -> {path, hits, groups, states, config} or {path: null, why, states, late}. `hits` are the matching first-batch groups of the replayed route. late(): the time limit is reached (it can only cut).
function planShapes(types, opt) {
  const o = { count: 1, colour: null, maxMoves: 30, beam: 300, states: 600000, configs: 60, hearts: Infinity, late: () => false, ...opt };
  if (!(o.shape in SHAPES)) throw Error('unknown shape ' + o.shape);
  const rots = SHAPES[o.shape];
  const counts = colourCounts(types);
  const size = rots[0].length;
  const colours = o.colour === null ? [0, 1, 2, 3, 4, 5] : [o.colour];
  const possible = colours.reduce((n, c) => n + Math.min(Math.floor(counts[c] / size), c === HEART ? o.hearts : Infinity), 0);
  if (possible < o.count) return { path: null, why: `count: the board holds ${counts.map((n, c) => `${NAMES[c]} ${n}`).join(', ')}: at most ${possible} group(s) of ${size} runes of ${o.colour === null ? 'any colour' : NAMES[o.colour]} can form (a proof by colour counts)`, states: 0, proven: true };
  // the board may already meet the target without a move: no (a drag is at least one swap; a zero-move plan is not a drag)
  const configs = configurations(types, rots, o.count, o.colour, o.configs, o.hearts, o.each ?? COLOURINGS[o.shape]);
  if (!configs.length) return { path: null, why: 'no configuration of ' + o.count + ' separate group(s) fits the colour counts', states: 0, proven: true };
  let total = 0;
  // one configuration gets what a beam needs to reach the full route length (beam x 3 children x moves); more configurations are tried as far as the budget goes
  const share = Math.min(o.states, Math.max(1000, o.beam * 3 * o.maxMoves));
  const accept = flat => holds(flat, o);
  let best = null, late = false;
  for (const [i, config] of configs.entries()) {
    const limit = best ? best.path.length - 2 : o.maxMoves;
    if (limit < 1) break;
    const found = beamToConfiguration(types, config, { maxMoves: limit, beam: o.beam, states: Math.min(share, o.states - total), accept, late: o.late });
    total += found.states;
    if (found.path) { best = { path: found.path, config: i }; break; }   // the first configuration in rank order that gives an exact route
    if (found.late) { late = true; break; }
    if (total >= o.states) break;
  }
  if (!best) return { path: null, why: `no exact route within ${o.maxMoves} moves and ${late ? total : o.states} states (${late ? 'the time limit cut the search' : `${configs.length} configurations tried`}; NOT a proof)`, states: total, late };
  const flat = replay(types, best.path);
  const { hits, groups } = shapeGroups(flat, o.shape, o.colour);
  return { path: best.path, hits, groups, states: total, config: best.config, after: flat };
}

// ---------------------------------------------------------------------------------------------------------------- more combos beside the groups
// The beam of the second phase. It does what beamToConfiguration does (the same children, the same order, the same key: board and finger), with two differences: the score has COMBO_POINTS for each combo on
// the board, and it does not end at the first route: it keeps the best plan on its way (the most first-batch combos, then the fewest moves). It is quick because a swap changes two colours only: a child
// takes the bit masks, the cost and the combo count of the other colours from its parent. test-mech.js compares it with a plain version of itself.
// 30 points for a combo (one step of a rune is 10): measured on 10 boards of the first L shield and 19 random ones with 12 million states, mean of the first-batch combos: 4 points 5.55, 8: 5.69, 14: 6.00,
// 30: 6.21, 50: 6.28, 80: 5.93. Not 50: 5 combos come later (3 million states: 27 boards, with 30 points all 29) and the routes are longer.
const COMBO_POINTS = 30;
const RINGS = DIST.map(row => Array.from({ length: WIDTH + HEIGHT - 1 }, (_, d) => row.reduce((bits, far, i) => (far === d ? bits | (1 << i) : bits), 0)));   // RINGS[cell][d]: the cells at distance d
const bitsWhere = test => NEIGHBORS.reduce((bits, _, i) => (test(i % WIDTH) ? bits | (1 << i) : bits), 0);
const NOT_FIRST_COLUMN = bitsWhere(x => x > 0), NOT_LAST_COLUMN = bitsWhere(x => x + 1 < WIDTH), ROW_STARTS = bitsWhere(x => x + 2 < WIDTH);
function combosOf(bits) {   // the combo groups of one colour (BITS: its cells)
  const row = bits & (bits >> 1) & (bits >> 2) & ROW_STARTS, column = bits & (bits >> WIDTH) & (bits >> 2 * WIDTH);
  let left = row | (row << 1) | (row << 2) | column | (column << WIDTH) | (column << 2 * WIDTH), count = 0;
  while (left) {
    let grown = left & -left, group = 0;
    while (grown !== group) { group = grown; grown |= (((group & NOT_LAST_COLUMN) << 1) | ((group & NOT_FIRST_COLUMN) >> 1) | (group << WIDTH) | (group >> WIDTH)) & left; }
    left &= ~group;
    count++;
  }
  return count;
}
const countBits = v => { v -= (v >>> 1) & 0x55555555; v = (v & 0x33333333) + ((v >>> 2) & 0x33333333); return (((v + (v >>> 4)) & 0x0f0f0f0f) * 0x01010101) >>> 24; };
const HASH = (() => { let s = 163; return Array.from({ length: 2 }, () => Int32Array.from({ length: SIZE * 7 }, () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return s; })); })();   // [cell * 7 + colour], colour 6 = the finger

/**
 * One beam towards one configuration. O: {beam, moves, first, length: the combos and the moves of the plan that must be beaten, most: no plan of this configuration has more combos,
 * proven(path): are the groups there?, late(): the time limit is reached}. Returns {path: [index, ...] or null, first, states, late}. The answer depends on the input alone (but for late).
 * Issue #193: with O.corners (the corners of that plan) a plan with as many combos must have fewer corners (or as many, and fewer moves), no route has more, and each corner costs O.price points in the score.
 */
function beamBeside(types, config, o) {
  const cellsOf = new Map();
  config.placements.forEach((p, i) => cellsOf.set(config.colours[i], [...(cellsOf.get(config.colours[i]) ?? []), ...p.cells]));
  const mask = cells => cells.reduce((bits, i) => bits | (1 << i), 0), colours = [...cellsOf.keys()], S = colours.length, slot = [0, 1, 2, 3, 4, 5].map(c => colours.indexOf(c));
  const targets = colours.map(c => cellsOf.get(c).sort((a, b) => a - b)), wanted = targets.map(mask), around = targets.map((cells, k) => mask(cells.flatMap(i => NEIGHBORS[i])) & ~wanted[k]);
  const costOf = (k, have) => {   // as assignCost: the nearest rune for each target cell, 10 for each step; 6 for each rune of the colour beside the groups
    let left = have, cost = 6 * countBits(have & around[k]);
    for (const t of targets[k]) for (let d = 0, rings = RINGS[t]; ; d++) { const near = rings[d] & left; if (near) { left ^= near & -near; cost += 10 * d; break; } }
    return cost;
  };
  const B = Math.max(o.beam, SIZE), C = B * 4, make = (n, Kind = Int32Array) => new Kind(n);
  let now = { flat: make(B * SIZE, Uint8Array), bits: make(B * 6), cost: make(B * S), combos: make(B * 6, Uint8Array), a: make(B), b: make(B), at: make(B, Int8Array), before: make(B, Int8Array), node: make(B), turns: make(B) };
  let then = { flat: make(B * SIZE, Uint8Array), bits: make(B * 6), cost: make(B * S), combos: make(B * 6, Uint8Array), a: make(B), b: make(B), at: make(B, Int8Array), before: make(B, Int8Array), node: make(B), turns: make(B) };
  const child = { from: make(C), to: make(C, Int8Array), score: make(C), a: make(C), b: make(C), costH: make(C), costT: make(C), combosH: make(C, Uint8Array), combosT: make(C, Uint8Array), turns: make(C) }, order = make(C);
  const parentOf = make(B * (o.moves + 1)), cellOf = make(B * (o.moves + 1), Int8Array);   // the kept states of all moves: the route is read backwards from here
  const price = o.price ?? 0, straight = o.corners !== undefined;   // issue #193
  const buckets = make(4096 + price * (o.corners ?? 0)), TOP = 10 * COMBO_POINTS;   // a score is at most TOP (10 combos) and at least -1500 (15 target cells x 90, 25 runes beside them x 6), less the price of the corners
  const slots = 1 << Math.ceil(Math.log2(B * 3 * o.moves * 2)), seenA = make(slots), seenB = make(slots), used = make(slots, Uint8Array);
  let nodes = 0, count = SIZE, states = 0, best = null, first = o.first, length = o.length, corners = o.corners;
  for (let p = 0; p < SIZE; p++) {
    now.flat.set(types, p * SIZE);
    types.forEach((t, i) => { now.bits[p * 6 + t] |= 1 << i; now.a[p] ^= HASH[0][i * 7 + t]; now.b[p] ^= HASH[1][i * 7 + t]; });
    for (let c = 0; c < 6; c++) now.combos[p * 6 + c] = combosOf(now.bits[p * 6 + c]);
    for (let k = 0; k < S; k++) now.cost[p * S + k] = costOf(k, now.bits[p * 6 + colours[k]]);
    [now.at[p], now.before[p], now.node[p], parentOf[nodes], cellOf[nodes]] = [p, -1, nodes, -1, p];
    nodes++;
  }
  const routeTo = (node, last) => { const path = [last]; for (let i = node; i >= 0; i = parentOf[i]) path.push(cellOf[i]); return path.reverse(); };
  for (let move = 1; move <= o.moves && count > 0; move++) {
    if (o.late()) return { path: best, first, states, late: true };
    let made = 0;
    for (let s = 0; s < count; s++) {
      const p = now.at[s], held = now.flat[s * SIZE + p];
      let score = -price * now.turns[s];
      for (let c = 0; c < 6; c++) score += COMBO_POINTS * now.combos[s * 6 + c];
      for (let k = 0; k < S; k++) score -= now.cost[s * S + k];
      for (const n of NEIGHBORS[p]) {
        if (n === now.before[s]) continue;
        const turns = now.turns[s] + (now.before[s] >= 0 && n - p !== p - now.before[s] ? 1 : 0);   // the corners of the route to this child
        if (straight && turns > corners) continue;
        states++;
        const other = now.flat[s * SIZE + n], swap = (1 << p) | (1 << n), same = held === other;
        let a = now.a[s], b = now.b[s];
        if (!same) { a ^= HASH[0][p * 7 + held] ^ HASH[0][p * 7 + other] ^ HASH[0][n * 7 + held] ^ HASH[0][n * 7 + other]; b ^= HASH[1][p * 7 + held] ^ HASH[1][p * 7 + other] ^ HASH[1][n * 7 + held] ^ HASH[1][n * 7 + other]; }
        const keyA = a ^ HASH[0][n * 7 + 6], keyB = b ^ HASH[1][n * 7 + 6];
        let q = (keyA ^ (keyB >>> 7)) & (slots - 1);
        while (used[q] && (seenA[q] !== keyA || seenB[q] !== keyB)) q = (q + 1) & (slots - 1);
        if (used[q]) continue;
        used[q] = 1; seenA[q] = keyA; seenB[q] = keyB;
        const bitsH = now.bits[s * 6 + held] ^ (same ? 0 : swap), bitsT = now.bits[s * 6 + other] ^ (same ? 0 : swap), kH = slot[held], kT = slot[other];
        const costH = kH < 0 ? 0 : same ? now.cost[s * S + kH] : costOf(kH, bitsH), costT = kT < 0 ? 0 : same ? now.cost[s * S + kT] : costOf(kT, bitsT);
        const combosH = same ? now.combos[s * 6 + held] : combosOf(bitsH), combosT = same ? now.combos[s * 6 + other] : combosOf(bitsT);
        let value = score - price * (turns - now.turns[s]);
        if (!same) value += COMBO_POINTS * (combosH - now.combos[s * 6 + held] + combosT - now.combos[s * 6 + other]) - (kH < 0 ? 0 : costH - now.cost[s * S + kH]) - (kT < 0 ? 0 : costT - now.cost[s * S + kT]);
        let stands = true;   // the runes of the configuration are in their cells
        for (let k = 0; k < S && stands; k++) { const c = colours[k]; stands = ((c === held ? bitsH : c === other ? bitsT : now.bits[s * 6 + c]) & wanted[k]) === wanted[k]; }
        if (stands) {
          let combos = combosH + (same ? 0 : combosT);
          for (let c = 0; c < 6; c++) if (c !== held && c !== other) combos += now.combos[s * 6 + c];
          if (combos > first || (combos === first && (straight && turns !== corners ? turns < corners : move < length))) {
            const path = routeTo(now.node[s], n);
            if (o.proven(path)) { [best, first, length, corners] = [path, combos, move, turns]; if (combos >= o.most) return { path: best, first, states, late: false }; }
          }
        }
        child.from[made] = s; child.to[made] = n; child.score[made] = value; child.a[made] = a; child.b[made] = b;
        child.costH[made] = costH; child.costT[made] = costT; child.combosH[made] = combosH; child.combosT[made] = combosT; child.turns[made] = turns;
        made++;
      }
    }
    if (move === o.moves) break;
    // the best children first, equal ones in the order in which they were made (as the stable sort of beamToConfiguration)
    buckets.fill(0);
    for (let c = 0; c < made; c++) buckets[TOP - child.score[c]]++;
    for (let v = 0, sum = 0; v < buckets.length; v++) { const n = buckets[v]; buckets[v] = sum; sum += n; }
    for (let c = 0; c < made; c++) order[buckets[TOP - child.score[c]]++] = c;
    count = Math.min(made, o.beam);
    for (let r = 0; r < count; r++) {
      const c = order[r], s = child.from[c], n = child.to[c], p = now.at[s], held = now.flat[s * SIZE + p], other = now.flat[s * SIZE + n];
      for (let i = 0; i < SIZE; i++) then.flat[r * SIZE + i] = now.flat[s * SIZE + i];
      for (let i = 0; i < 6; i++) { then.bits[r * 6 + i] = now.bits[s * 6 + i]; then.combos[r * 6 + i] = now.combos[s * 6 + i]; }
      for (let k = 0; k < S; k++) then.cost[r * S + k] = now.cost[s * S + k];
      if (held !== other) {
        const swap = (1 << p) | (1 << n);
        then.flat[r * SIZE + p] = other; then.flat[r * SIZE + n] = held;
        then.bits[r * 6 + held] ^= swap; then.bits[r * 6 + other] ^= swap;
        then.combos[r * 6 + held] = child.combosH[c]; then.combos[r * 6 + other] = child.combosT[c];
        if (slot[held] >= 0) then.cost[r * S + slot[held]] = child.costH[c];
        if (slot[other] >= 0) then.cost[r * S + slot[other]] = child.costT[c];
      }
      then.a[r] = child.a[c]; then.b[r] = child.b[c]; then.at[r] = n; then.before[r] = p; then.node[r] = nodes; then.turns[r] = child.turns[c];
      parentOf[nodes] = now.node[s]; cellOf[nodes] = n; nodes++;
    }
    [now, then] = [then, now];
  }
  return { path: best, first, states, late: false };
}

/**
 * The second phase of --l-groups and --shape-groups. FOUND: the plan of planShapes, or null when it found none. OPT: the options of planShapes, with STATES = the budget of this phase (a configuration that has begun ends),
 * late() = the time limit is reached (it can only cut) and onPlan(plan, {beam, states}). Each rung is a beam and a route length; it tries the configurations in their rank order, but not those whose runes
 * allow no more combos than the best plan has. Returns {best, states, over: 'states' | 'time' | null}: BEST is FOUND, or a plan {path, after, hits, groups} with at least COUNT groups that has more first-batch
 * combos, or as many combos and fewer moves. (A group above COUNT, which the first route can have by chance, is not kept: the shield does not ask for it, and the combos decide the damage.)
 */
const MORE_RUNGS = [[100, 60], [300, 60], [300, 999], [1000, 60], [1000, 999]];
function moreCombos(types, found, opt) {
  const o = { count: 1, colour: null, maxMoves: 30, states: 12000000, configs: 60, hearts: Infinity, rungs: MORE_RUNGS, late: () => false, onPlan: () => {}, ...opt };
  if (o.late()) return { best: found, states: 0, over: 'time' };
  const counts = colourCounts(types), size = SHAPES[o.shape][0].length, configs = configurations(types, SHAPES[o.shape], o.count, o.colour, o.configs, o.hearts, o.each ?? COLOURINGS[o.shape]);
  // no first batch with the groups of a configuration has more combos: each other combo takes three runes of one colour that no group holds
  const most = configs.map(c => o.count + counts.reduce((sum, n, colour) => sum + Math.floor(Math.max(0, n - size * c.colours.filter(x => x === colour).length) / 3), 0));
  const walk = path => path.map(i => ({ x: i % WIDTH, y: (i / WIDTH) | 0 }));
  const rungs = o.rungs.map(([beam, length]) => [beam, Math.min(length, o.maxMoves)]).filter(([beam, length], i, all) => all.findIndex(([b, l]) => b === beam && l === length) === i);   // a short route limit makes two rungs the same search
  let best = found, used = 0;
  for (const [beam, moves] of rungs) for (const [i, config] of configs.entries()) {
    const first = best ? best.groups.length : 0;
    if (most[i] <= first) continue;
    if (used >= o.states) return { best, states: used, over: 'states' };
    const r = beamBeside(types, config, { beam, moves, first, length: best ? best.path.length - 1 : 0, most: most[i], late: o.late,
      proven: path => holds(replay(types, walk(path)), o) });
    used += r.states;
    if (r.path) {
      const path = walk(r.path), after = replay(types, path);
      best = { path, after, ...shapeGroups(after, o.shape, o.colour) };
      o.onPlan(best, { beam, states: used });
    }
    if (r.late) return { best, states: used, over: 'time' };
  }
  return { best, states: used, over: null };
}

// ---------------------------------------------------------------------------------------------------------------- fewer corners
// Issue #193 (the owner, 2026-12-27): the finger can lose a corner of the route (2 of 2,229 recorded ones), then one rune lies in another place, and a shape needs each of its five. So of the plans with the same
// shapes and the same number of combos the one with the fewest corners is the best. One wide beam looks for it, with the shapes of PLAN in their places, after the number of combos is settled: it can only
// take corners away. Measured on 60 recorded boards, L, T and + with 1 to 3 groups, 57 steps at most: 533 plans had 32.2 corners and have 26.7, with the same shapes and no combo less. It takes 1.1 million states.
const CORNER_BEAM = 10000, CORNER_PRICE = 10, CORNER_MORE = 20;   // (a route with fewer corners can be so many steps longer than the plan. Measured with a limit of 120 steps: more room brings no corner less)
const cornersOf = path => path.filter((p, i) => i > 1 && (p.x - path[i - 1].x !== path[i - 1].x - path[i - 2].x || p.y - path[i - 1].y !== path[i - 1].y - path[i - 2].y)).length;
/** {best, states, over: 'time' | null}: PLAN {path, after, hits, groups}, or one with its shapes, as many first-batch combos (or more) and fewer corners (or as many, and fewer moves). OPT: shape, colour, maxMoves, late. */
function fewerCorners(types, plan, opt) {
  const o = { colour: null, maxMoves: 30, late: () => false, ...opt, count: plan.hits.length }, walk = path => path.map(i => ({ x: i % WIDTH, y: (i / WIDTH) | 0 }));
  const own = { placements: plan.hits.map(h => ({ cells: h.cells })), colours: plan.hits.map(h => h.type) };   // its shapes, in their places
  const r = beamBeside(types, own, { beam: CORNER_BEAM, price: CORNER_PRICE, moves: Math.min(o.maxMoves, plan.path.length - 1 + CORNER_MORE), first: plan.groups.length, length: plan.path.length - 1, corners: cornersOf(plan.path), most: Infinity, late: o.late,
    proven: path => holds(replay(types, walk(path)), { ...o, hearts: heartsNeeded(plan.hits, o.count) }) });
  const path = r.path && walk(r.path), after = r.path && replay(types, path);
  return { best: r.path ? { path, after, ...shapeGroups(after, o.shape, o.colour) } : plan, states: r.states, over: r.late ? 'time' : null };
}

// ---------------------------------------------------------------------------------------------------------------- colour count
// Maximise the runes of COLOUR in the first batch, stop at CAP. Beam over the drag; the score of a state is what the board would clear if the finger
// were lifted there (the first batch only), plus a little for runes of the colour that touch (so that the beam gathers them).
function planColourRuns(types, opt) {
  const o = { cap: 30, maxMoves: 30, beam: 400, states: 400000, floor: 3, ...opt };
  const colour = o.colour;
  const counts = colourCounts(types);
  const cap = Math.min(o.cap, counts[colour]);
  if (counts[colour] < 3) return { path: null, why: `count: the board holds ${counts[colour]} ${NAMES[colour]} rune(s), a group needs 3 (a proof by colour counts)`, states: 0, proven: true };
  const score = flat => {
    const matched = firstCount(flat, colour);
    let pairs = 0, gaps = 0;
    for (let i = 0; i < SIZE; i++) {
      if (flat[i] !== colour) continue;
      const x = i % WIDTH, y = (i / WIDTH) | 0;
      if (x + 1 < WIDTH && flat[i + 1] === colour) pairs++;
      if (y + 1 < HEIGHT && flat[i + WIDTH] === colour) pairs++;
      if (x + 2 < WIDTH && flat[i + 2] === colour && flat[i + 1] !== colour) gaps++;
      if (y + 2 < HEIGHT && flat[i + 2 * WIDTH] === colour && flat[i + WIDTH] !== colour) gaps++;
    }
    return { matched, value: Math.min(matched, cap) * 100 + pairs * 6 + gaps * 3 };
  };
  let states = Array.from({ length: SIZE }, (_, pos) => ({ flat: Array.from(types), pos, path: [pos], value: 0, matched: 0 }));
  const seen = new Set();
  let used = 0, best = null;
  for (let move = 1; move <= o.maxMoves; move++) {
    const next = [];
    for (const s of states) {
      for (const n of NEIGHBORS[s.pos]) {
        if (s.path.length > 1 && n === s.path[s.path.length - 2]) continue;
        if (used >= o.states) { states = []; break; }
        used++;
        const flat = s.flat.slice();
        const t = flat[s.pos]; flat[s.pos] = flat[n]; flat[n] = t;
        const key = targetKey(flat, n);
        if (seen.has(key)) continue;
        seen.add(key);
        const sc = score(flat);
        const path = s.path.concat(n);
        // the best route: the most runes of the colour (up to CAP), then the shorter route
        if (sc.matched >= o.floor && (best === null || Math.min(sc.matched, cap) > Math.min(best.matched, cap))) best = { matched: sc.matched, path };
        if (best && best.matched >= cap) { states = []; break; }
        if (move < o.maxMoves) next.push({ flat, pos: n, path, value: sc.value, matched: sc.matched });
      }
      if (!states.length) break;
    }
    if (!states.length) break;
    next.sort((a, b) => b.value - a.value);
    states = next.slice(0, o.beam);
    if (!states.length) break;
  }
  if (!best) return { path: null, why: `no route with at least ${o.floor} ${NAMES[colour]} runes in the first batch within ${o.maxMoves} moves and ${o.states} states (NOT a proof)`, states: used };
  const path = best.path.map(i => ({ x: i % WIDTH, y: (i / WIDTH) | 0 }));
  const after = replay(types, path);
  return { path, matched: firstCount(after, colour), cap, states: used, after };
}

module.exports = { SHAPES, HEART, heartsNeeded, holds, placements, firstGroups, shapeGroups, firstCount, planShapes, moreCombos, fewerCorners, cornersOf, configurations, beamBeside, COMBO_POINTS, planColourRuns, replay, colourCounts, LETTERS, NAMES, WIDTH, HEIGHT, SIZE };
