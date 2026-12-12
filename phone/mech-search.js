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
// Search: a deterministic beam. Work is counted in generated states (opts.states), never in time. A solution is only returned after an
// exact replay of the route (verify*), so a heuristic cannot return a plan that misses its target.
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
const square = k => Array.from({ length: k * k }, (_, i) => [i % k, (i / k) | 0]);
const SHAPES = {
  L: rotations(L_BASE),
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
function configurations(types, rots, count, colourFilter, limit) {
  const counts = colourCounts(types);
  const size = rots[0].length;
  const places = placements(rots);
  const colours = colourFilter === null ? [0, 1, 2, 3, 4, 5] : [colourFilter];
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
    let best = null;
    const assign = [];
    const go = k => {
      if (k === count) {
        const perColour = new Map();
        for (let j = 0; j < count; j++) perColour.set(assign[j], [...(perColour.get(assign[j]) ?? []), j]);
        let cost = 0;
        for (const [ci, js] of perColour) {
          if (counts[colours[ci]] < size * js.length) return;
          for (let a = 0; a < js.length; a++) for (let b = a + 1; b < js.length; b++) if (adjacent(places[chosen[js[a]]].cells, places[chosen[js[b]]].cells)) return;
          cost += js.length === 1 ? single[chosen[js[0]]][ci] : assignCost(have[ci], js.flatMap(j => places[chosen[j]].cells), []);
        }
        if (best === null || cost < best.cost) best = { cost, colours: assign.map(ci => colours[ci]) };
        return;
      }
      for (let ci = 0; ci < colours.length; ci++) {
        if (!Number.isFinite(single[chosen[k]][ci])) continue;
        assign[k] = ci; go(k + 1);
      }
    };
    go(0);
    if (best) out.push({ placements: chosen.map(i => places[i]), colours: best.colours, cost: best.cost, order: chosen.slice() });
  }
  out.sort((a, b) => a.cost - b.cost || (a.order < b.order ? -1 : a.order > b.order ? 1 : 0));
  return out.slice(0, limit);
}

function targetKey(flat, pos) { return String.fromCharCode(...flat, 64 + pos); }

// One beam search towards ONE configuration. Returns {path, states} or {path: null, states}.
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

// planShapes(types, {shape: 'L'|'square3'|'square4', count, colour: 0..5|null, maxMoves, beam, states, configs})
// -> {path, hits, groups, states, config} or {path: null, why, states}. `hits` are the matching first-batch groups of the replayed route.
function planShapes(types, opt) {
  const o = { count: 1, colour: null, maxMoves: 30, beam: 300, states: 600000, configs: 60, ...opt };
  if (!(o.shape in SHAPES)) throw Error('unknown shape ' + o.shape);
  const rots = SHAPES[o.shape];
  const counts = colourCounts(types);
  const size = rots[0].length;
  const colours = o.colour === null ? [0, 1, 2, 3, 4, 5] : [o.colour];
  const possible = colours.reduce((n, c) => n + Math.floor(counts[c] / size), 0);
  if (possible < o.count) return { path: null, why: `count: the board holds ${counts.map((n, c) => `${NAMES[c]} ${n}`).join(', ')}: at most ${possible} group(s) of ${size} runes of ${o.colour === null ? 'any colour' : NAMES[o.colour]} can form (a proof by colour counts)`, states: 0, proven: true };
  // the board may already meet the target without a move: no (a drag is at least one swap; a zero-move plan is not a drag)
  const configs = configurations(types, rots, o.count, o.colour, o.configs);
  if (!configs.length) return { path: null, why: 'no configuration of ' + o.count + ' separate group(s) fits the colour counts', states: 0, proven: true };
  let total = 0;
  // one configuration gets what a beam needs to reach the full route length (beam x 3 children x moves); more configurations are tried as far as the budget goes
  const share = Math.min(o.states, Math.max(1000, o.beam * 3 * o.maxMoves));
  const accept = flat => shapeGroups(flat, o.shape, o.colour).hits.length >= o.count;
  let best = null;
  for (const [i, config] of configs.entries()) {
    const limit = best ? best.path.length - 2 : o.maxMoves;
    if (limit < 1) break;
    const found = beamToConfiguration(types, config, { maxMoves: limit, beam: o.beam, states: Math.min(share, o.states - total), accept });
    total += found.states;
    if (found.path) { best = { path: found.path, config: i }; break; }   // the first configuration in rank order that gives an exact route
    if (total >= o.states) break;
  }
  if (!best) return { path: null, why: `no exact route within ${o.maxMoves} moves and ${o.states} states (${configs.length} configurations tried; NOT a proof)`, states: total };
  const flat = replay(types, best.path);
  const { hits, groups } = shapeGroups(flat, o.shape, o.colour);
  return { path: best.path, hits, groups, states: total, config: best.config, after: flat };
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

module.exports = { SHAPES, placements, firstGroups, shapeGroups, firstCount, planShapes, planColourRuns, replay, colourCounts, LETTERS, NAMES, WIDTH, HEIGHT, SIZE };
