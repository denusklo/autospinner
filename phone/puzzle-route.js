'use strict';

const { Board, BoardSimulator } = require('../algorithm.js');

const WIDTH = 6;
const HEIGHT = 5;
const SIZE = WIDTH * HEIGHT;
const DEFAULT_TIME_MS = 10000;
const NEIGHBORS = Array.from({ length: SIZE }, (_, index) => {
  const x = index % WIDTH;
  const y = Math.floor(index / WIDTH);
  const result = [];
  if (x > 0) result.push(index - 1);
  if (x + 1 < WIDTH) result.push(index + 1);
  if (y > 0) result.push(index - WIDTH);
  if (y + 1 < HEIGHT) result.push(index + WIDTH);
  return result;
});

function validTypes(types) {
  if (!Array.isArray(types) || types.length !== SIZE) return false;
  for (const value of types) if (!Number.isInteger(value) || value < 0 || value > 5) return false;
  return true;
}

function validMask(mask) {
  if (!Array.isArray(mask) || mask.length === 0) return false;
  const unique = new Set(mask);
  return unique.size === mask.length
    && mask.every(index => Number.isInteger(index) && index >= 0 && index < SIZE);
}

function readCommonOptions(options) {
  if (options === null || typeof options !== 'object' || Array.isArray(options)) return null;
  const type = options.type === undefined ? null : options.type;
  const minCombos = options.minCombos === undefined ? 1 : options.minCombos;
  if (type !== null && (!Number.isInteger(type) || type < 0 || type > 5)) return null;
  if (!Number.isInteger(minCombos) || minCombos < 0) return null;
  return { type, minCombos };
}

function toBoard(flat) {
  const board = new Board(WIDTH, HEIGHT);
  const rows = [];
  for (let y = 0; y < HEIGHT; y++) rows.push(flat.slice(y * WIDTH, (y + 1) * WIDTH));
  board.fromArray(rows);
  return board;
}

function cellSetOf(group) {
  return new Set(group.cells.map(([x, y]) => y * WIDTH + x));
}

function groupEqualsMask(group, maskSet) {
  if (group.cells.length !== maskSet.size) return false;
  for (const [x, y] of group.cells) {
    if (!maskSet.has(y * WIDTH + x)) return false;
  }
  return true;
}

function maskBoundary(maskSet) {
  const boundary = new Set();
  for (const index of maskSet) {
    for (const next of NEIGHBORS[index]) {
      if (!maskSet.has(next)) boundary.add(next);
    }
  }
  return [...boundary];
}

function validMatchShape(maskSet) {
  const palette = [1, 2, 3, 4, 5];
  const flat = Array.from({ length: SIZE }, (_, index) => {
    const x = index % WIDTH;
    const y = Math.floor(index / WIDTH);
    return palette[(x + 2 * y) % palette.length];
  });
  for (const index of maskSet) flat[index] = 0;
  const groups = BoardSimulator.findComboGroups(toBoard(flat));
  return groups.some(group => group.type === 0 && groupEqualsMask(group, maskSet));
}

function inspect(flat, maskSet, boundary, requestedType, minCombos) {
  const foundGroups = BoardSimulator.findComboGroups(toBoard(flat));
  if (foundGroups.length < minCombos) return null;
  for (const group of foundGroups) {
    if (requestedType !== null && group.type !== requestedType) continue;
    if (!groupEqualsMask(group, maskSet)) continue;
    if (boundary.some(index => flat[index] === group.type)) continue;
    return { type: group.type, combos: foundGroups.length };
  }
  return null;
}

function validPath(path) {
  if (!Array.isArray(path) || path.length < 2) return false;
  for (const point of path) {
    if (point === null || typeof point !== 'object' || Array.isArray(point)) return false;
    if (!Number.isInteger(point.x) || !Number.isInteger(point.y)) return false;
    if (point.x < 0 || point.x >= WIDTH || point.y < 0 || point.y >= HEIGHT) return false;
  }
  for (let i = 1; i < path.length; i++) {
    const dx = Math.abs(path[i].x - path[i - 1].x);
    const dy = Math.abs(path[i].y - path[i - 1].y);
    if (dx + dy !== 1) return false;
  }
  return true;
}

function replay(types, path) {
  const flat = types.slice();
  for (let i = 1; i < path.length; i++) {
    const previous = path[i - 1].y * WIDTH + path[i - 1].x;
    const current = path[i].y * WIDTH + path[i].x;
    [flat[previous], flat[current]] = [flat[current], flat[previous]];
  }
  return flat;
}

function verifyPuzzle(types, mask, path, options = {}) {
  if (!validTypes(types) || !validMask(mask) || !validPath(path)) return null;
  const common = readCommonOptions(options);
  if (!common) return null;
  const maskSet = new Set(mask);
  if (!validMatchShape(maskSet)) return null;
  const boundary = maskBoundary(maskSet);
  return inspect(replay(types, path), maskSet, boundary, common.type, common.minCombos);
}

function stateKey(flat, position) {
  return String.fromCharCode(...flat, 64 + position);
}

function scoreState(flat, groups, mask, maskSet, boundary, type, minCombos) {
  let inside = 0;
  let outside = 0;
  let matchedInside = 0;
  for (const index of mask) {
    if (flat[index] === type) inside++;
  }
  for (const index of boundary) {
    if (flat[index] === type) outside++;
  }
  for (const group of groups) {
    if (group.type !== type) continue;
    for (const index of cellSetOf(group)) {
      if (maskSet.has(index)) matchedInside++;
    }
  }
  const usefulCombos = Math.min(groups.length, minCombos);
  return inside * 20 - outside * 5 + matchedInside * 3 + usefulCombos * 2 + Math.min(groups.length, 10) * 0.05;
}

// Greedy assignment, as in the two saved T searches. Each target gets a distinct rune.
const DIST = Array.from({ length: SIZE }, (_, a) => Array.from({ length: SIZE }, (_, b) =>
  Math.abs(a % WIDTH - b % WIDTH) + Math.abs(Math.floor(a / WIDTH) - Math.floor(b / WIDTH))));
const NEAREST = DIST.map(row => Array.from({ length: SIZE }, (_, i) => i).sort((a,b) => row[a] - row[b]));

function distanceCost(occupied, mask, boundary) {
  let remaining = occupied, cost = 0;
  for (const target of mask) {
    const rune = NEAREST[target].find(i => remaining & (1 << i));
    remaining ^= 1 << rune;
    cost += 10 * DIST[target][rune];
  }
  for (const i of boundary) if (occupied & (1 << i)) cost += 6;
  return cost;
}

// The number of combo groups on a board of 30 plain runes: the length of BoardSimulator.findComboGroups(toBoard(flat)), counted with bits (bit = cell index). The mixed score of searchType asks
// for it for each child.
const columnBits = accept => NEIGHBORS.reduce((bits, _, i) => (accept(i % WIDTH) ? bits | (1 << i) : bits), 0);
const NOT_FIRST_COLUMN = columnBits(x => x > 0), NOT_LAST_COLUMN = columnBits(x => x + 1 < WIDTH), ROW_STARTS = columnBits(x => x + 2 < WIDTH);
function comboCount(flat) {
  const ofType = [0, 0, 0, 0, 0, 0];
  for (let i = 0; i < SIZE; i++) ofType[flat[i]] |= 1 << i;
  let count = 0;
  for (const bits of ofType) {
    const row = bits & (bits >> 1) & (bits >> 2) & ROW_STARTS, column = bits & (bits >> WIDTH) & (bits >> 2 * WIDTH);   // the first cells of the runs of three
    let left = row | (row << 1) | (row << 2) | column | (column << WIDTH) | (column << 2 * WIDTH);                       // each cell that dissolves
    while (left) {   // take away one connected group
      let grown = left & -left, group = 0;
      while (grown !== group) { group = grown; grown |= (((group & NOT_LAST_COLUMN) << 1) | ((group & NOT_FIRST_COLUMN) >> 1) | (group << WIDTH) | (group >> WIDTH)) & left; }
      left &= ~group;
      count++;
    }
  }
  return count;
}

// TARGETED: true = the score is the distance of the runes to the shape. false = scoreState. A number N (work order 163, phone/shape-mode.js) = the distance, plus N points for each combo on
// the board up to MINCOMBOS. The searches of this file pass true or false only.
function searchType(types, mask, maskSet, boundary, type, minCombos, maxMoves, beam, targeted, deadline, sharedDeadline) {
  const initial = types.reduce((bits,t,i) => t === type ? bits | (1 << i) : bits, 0);
  const bitsOf = cells => cells.reduce((bits,i) => bits | (1 << i), 0);
  const maskBits = bitsOf(mask), boundaryBits = bitsOf(boundary);
  let states = Array.from({ length: SIZE }, (_, position) => ({
    flat: types, occupied: initial, position, path: [position],
  }));
  const seen = new Set();

  for (let move = 1; move <= maxMoves; move++) {
    const nextStates = [];
    for (const state of states) {
      if (performance.now() >= deadline) return null;
      for (const next of NEIGHBORS[state.position]) {
        if (state.path.length > 1 && next === state.path[state.path.length - 2]) continue;
        const flat = state.flat.slice();
        [flat[state.position], flat[next]] = [flat[next], flat[state.position]];
        let occupied = state.occupied;
        if ((flat[next] === type) !== (flat[state.position] === type)) occupied ^= (1 << next) | (1 << state.position);
        // Other colors do not affect a single required group. Keep them distinct for combo floors.
        const key = targeted && minCombos <= 1 ? occupied * SIZE + next : stateKey(flat, next);
        if (seen.has(key)) continue;
        seen.add(key);

        const path = state.path.concat(next);
        if ((occupied & maskBits) === maskBits && !(occupied & boundaryBits)) {
          const points = path.map(index => ({ x: index % WIDTH, y: Math.floor(index / WIDTH) }));
          const result = verifyPuzzle(types, mask, points, { type, minCombos });
          if (result && performance.now() < sharedDeadline) return { path: points, ...result };
        }
        if (move === maxMoves) continue;
        const score = typeof targeted === 'number' ? targeted * Math.min(comboCount(flat), minCombos) - distanceCost(occupied, mask, boundary) :
          targeted ? -distanceCost(occupied, mask, boundary) :
          scoreState(flat, BoardSimulator.findComboGroups(toBoard(flat)), mask, maskSet, boundary, type, minCombos);
        nextStates.push({ flat, occupied, position: next, path, score });
      }
    }
    if (performance.now() >= deadline) return null;
    nextStates.sort((a, b) => b.score - a.score);
    states = nextStates.slice(0, beam);
    if (states.length === 0) break;
  }
  return null;
}

function searchDeadline(options) {
  const ms = options?.timeLimitMs === undefined ? DEFAULT_TIME_MS : options.timeLimitMs;
  return Number.isSafeInteger(ms) && ms > 0 ? performance.now() + ms : 0;
}

function planPuzzle(types, mask, options = {}) {
  return planUntil(types, mask, options, searchDeadline(options));
}

function runeCounts(types) {
  if (!validTypes(types)) return null;
  const counts = Array(6).fill(0);
  for (const value of types) counts[value]++;
  return counts;
}

function planUntil(types, mask, options, deadline, sharedDeadline = deadline) {
  const counts = runeCounts(types);
  if (performance.now() >= deadline || !counts || !validMask(mask)) return null;
  const common = readCommonOptions(options);
  if (!common) return null;
  const maxMoves = options.maxMoves === undefined ? 30 : options.maxMoves;
  const beam = options.beam === undefined ? 700 : options.beam;
  if (!Number.isInteger(maxMoves) || maxMoves < 0) return null;
  if (!Number.isInteger(beam) || beam < 1) return null;
  if (maxMoves === 0) return null;

  const maskSet = new Set(mask);
  if (!validMatchShape(maskSet)) return null;
  const boundary = maskBoundary(maskSet);

  let candidates = common.type === null ? [0, 1, 2, 3, 4, 5] : [common.type];
  candidates = candidates.filter(type => {
    const extraCapacity = SIZE - maskSet.size - boundary.length;
    return counts[type] >= maskSet.size && counts[type] - maskSet.size <= extraCapacity;
  });
  candidates.sort((a, b) => {
    const insideA = mask.reduce((sum, index) => sum + (types[index] === a ? 1 : 0), 0);
    const insideB = mask.reduce((sum, index) => sum + (types[index] === b ? 1 : 0), 0);
    if (insideA !== insideB) return insideB - insideA;
    const edgeA = boundary.reduce((sum, index) => sum + (types[index] === a ? 1 : 0), 0);
    const edgeB = boundary.reduce((sum, index) => sum + (types[index] === b ? 1 : 0), 0);
    if (edgeA !== edgeB) return edgeA - edgeB;
    return a - b;
  });

  let best = null, attempts = candidates.length * 2;
  // Give both strategies time. An early finish leaves its unused time for later attempts.
  for (const type of candidates) {
    for (const targeted of (common.minCombos <= 1 ? [true, false] : [false, true])) {
      const now = performance.now();
      if (now >= deadline) return best;
      const until = now + (deadline - now) / attempts--;
      const limit = best ? best.path.length - 2 : maxMoves;
      const result = searchType(types, mask, maskSet, boundary, type, common.minCombos, limit, beam, targeted, until, sharedDeadline);
      if (result) best = result;
      if (best?.path.length === 2) return best;
    }
  }
  return best;
}

// Cross shields specify a shape but not a location. Try centers with the most
// matching runes first; the ordering alone is never evidence of a match.
function planCross(types, options = {}) {
  if (!validTypes(types) || !readCommonOptions(options)) return null;
  const deadline = searchDeadline(options);
  const candidates = [];
  for (let y = 1; y < HEIGHT - 1; y++) {
    for (let x = 1; x < WIDTH - 1; x++) {
      const center = y * WIDTH + x;
      const mask = [center - WIDTH, center - 1, center, center + 1, center + WIDTH];
      const counts = Array(6).fill(0);
      for (const i of mask) counts[types[i]]++;
      candidates.push({ mask, score: options.type == null ? Math.max(...counts) : counts[options.type] });
    }
  }
  candidates.sort((a, b) => b.score - a.score);
  let best = null;
  for (const [i, { mask }] of candidates.entries()) {
    const now = performance.now();
    if (now >= deadline) break;
    const until = now + (deadline - now) / (candidates.length - i);
    const opt = best ? { ...options, maxMoves: best.path.length - 2 } : options;
    const route = planUntil(types, mask, opt, until, deadline);
    if (route) best = { ...route, mask };
    if (best?.path.length === 2) break;
  }
  return best;
}

// ---------------------------------------------------------------------------------------------------------------------------------------------------------
// Work order 131 (issue #4): a shape together with the start and end cells of 起結有序 (GO and END), on a TYPED board. The route starts on START (the rune of
// that cell is the held rune), ends on END (the held rune is released there), and the board it leaves has a first-batch group that is exactly the shape
// (verifyPuzzle, unchanged). Nothing above this line changed: without start and end the old search runs as before.

function pinCell(cell) {
  return cell !== null && typeof cell === 'object' && Number.isInteger(cell.x) && Number.isInteger(cell.y) && cell.x >= 0 && cell.x < WIDTH && cell.y >= 0 && cell.y < HEIGHT
    ? cell.y * WIDTH + cell.x : null;
}

/**
 * What can be said by counting, before any search. The held rune is the rune of START and it ends on END, so:
 *   END inside the shape  -> the shape must have the colour of the start rune;
 *   END beside the shape  -> the shape cannot have the colour of the start rune (a rune of the shape colour beside the shape breaks the exact shape);
 *   a colour needs as many runes as the shape has cells, and the runes of that colour that are left over need a cell that is neither in the shape nor beside it
 *   (END is such a cell only for the start rune).
 * The second line and the room for the left-over runes rest on the rule of the planner that no rune of the shape colour lies beside the shape (inspect). The text of the game does not ask for it (issue #114).
 * Returns { types: the colours that pass (in the order 0 to 5), reasons: one sentence per colour that fails, underRule: is one of these a proof under that rule only, fatal: a sentence when no colour can pass
 * for a reason of the cells, unsupported: true when FATAL is no proof, only a case that is not built }.
 */
function pinnedFeasibility(types, mask, options = {}) {
  const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
  const common = readCommonOptions(options);
  const start = pinCell(options.start), end = pinCell(options.end);
  const counts = runeCounts(types);
  if (!counts || !validMask(mask) || !common || start === null || end === null) return { types: [], reasons: [], fatal: 'the board, the shape or the start and end cells are not valid' };
  const at = i => `${i % WIDTH},${Math.floor(i / WIDTH)}`;
  const maskSet = new Set(mask);
  if (!validMatchShape(maskSet)) return { types: [], reasons: [], fatal: 'the cells of the shape do not dissolve as one group (every cell must be in a line of three inside the shape)' };
  if (start === end) return { types: [], reasons: [], unsupported: true, fatal: `the start and the end are the same cell (${at(start)}): no such wave was recorded and no route is planned for it` };
  const moves = options.maxMoves === undefined ? 30 : options.maxMoves;
  if (DIST[start][end] > moves) return { types: [], reasons: [], fatal: `the end ${at(end)} is ${DIST[start][end]} moves from the start ${at(start)}, the route limit is ${moves}` };
  const boundary = maskBoundary(maskSet);
  const held = types[start];
  const endInShape = maskSet.has(end), endBeside = boundary.includes(end);
  const passed = [], reasons = [];
  let underRule = false;
  for (const type of common.type === null ? [0, 1, 2, 3, 4, 5] : [common.type]) {
    if (counts[type] < maskSet.size) { reasons.push(`${NAMES[type]}: the shape needs ${maskSet.size}, the board has ${counts[type]}`); continue; }
    if (endInShape && type !== held) { reasons.push(`${NAMES[type]}: the end ${at(end)} is inside the shape and the rune that ends there is the start rune (${NAMES[held]})`); continue; }
    if (endBeside && type === held) { reasons.push(`${NAMES[type]}: the end ${at(end)} is beside the shape and the start rune (${NAMES[held]}) ends there: the shape would not be exact`); underRule = true; continue; }
    const free = SIZE - maskSet.size - boundary.length - (!endInShape && !endBeside && type !== held ? 1 : 0);
    if (counts[type] - maskSet.size > free) { reasons.push(`${NAMES[type]}: ${counts[type] - maskSet.size} runes are left over and only ${free} cells are neither in the shape nor beside it`); underRule = true; continue; }
    passed.push(type);
  }
  return { types: passed, reasons, underRule, fatal: null };
}

function verifyPinned(types, mask, path, options = {}) {
  const start = pinCell(options.start), end = pinCell(options.end);
  if (start === null || end === null || !validPath(path)) return null;
  if (path[0].y * WIDTH + path[0].x !== start || path[path.length - 1].y * WIDTH + path[path.length - 1].x !== end) return null;
  return verifyPuzzle(types, mask, path, options);
}

// The beam of searchType with one seed (the start cell) and one place where a route may stop (the end cell). The score has one more term: when two states are
// equally near the shape, the one whose held rune is nearer to the end is kept (1 point per cell; a rune of the shape counts 10 to 20).
function searchPinned(types, mask, maskSet, boundary, type, minCombos, maxMoves, beam, targeted, deadline, sharedDeadline, start, end) {
  const initial = types.reduce((bits, t, i) => (t === type ? bits | (1 << i) : bits), 0);
  const bitsOf = cells => cells.reduce((bits, i) => bits | (1 << i), 0);
  const maskBits = bitsOf(mask), boundaryBits = bitsOf(boundary);
  let states = [{ flat: types, occupied: initial, position: start, path: [start] }];
  const seen = new Set();
  for (let move = 1; move <= maxMoves; move++) {
    const nextStates = [];
    for (const state of states) {
      if (performance.now() >= deadline) return null;
      for (const next of NEIGHBORS[state.position]) {
        if (state.path.length > 1 && next === state.path[state.path.length - 2]) continue;
        if (maxMoves - move < DIST[next][end]) continue;   // the end cannot be reached in the moves that are left
        const flat = state.flat.slice();
        [flat[state.position], flat[next]] = [flat[next], flat[state.position]];
        let occupied = state.occupied;
        if ((flat[next] === type) !== (flat[state.position] === type)) occupied ^= (1 << next) | (1 << state.position);
        const key = targeted && minCombos <= 1 ? occupied * SIZE + next : stateKey(flat, next);
        if (seen.has(key)) continue;
        seen.add(key);
        const path = state.path.concat(next);
        if (next === end && (occupied & maskBits) === maskBits && !(occupied & boundaryBits)) {
          const points = path.map(index => ({ x: index % WIDTH, y: Math.floor(index / WIDTH) }));
          const result = verifyPuzzle(types, mask, points, { type, minCombos });
          if (result && performance.now() < sharedDeadline) return { path: points, ...result };
        }
        if (move === maxMoves) continue;
        const score = (targeted ? -distanceCost(occupied, mask, boundary)
          : scoreState(flat, BoardSimulator.findComboGroups(toBoard(flat)), mask, maskSet, boundary, type, minCombos)) - DIST[next][end];
        nextStates.push({ flat, occupied, position: next, path, score });
      }
    }
    if (performance.now() >= deadline) return null;
    nextStates.sort((a, b) => b.score - a.score);
    states = nextStates.slice(0, beam);
    if (states.length === 0) break;
  }
  return null;
}

/**
 * planPuzzle with a pinned start and end: options.start and options.end are {x, y}. Returns { path, type, combos } or null (nothing found inside the time budget:
 * not a proof). A colour that pinnedFeasibility rules out is not searched.
 */
function planPinned(types, mask, options = {}) {
  const deadline = searchDeadline(options);
  const feasible = pinnedFeasibility(types, mask, options);
  const common = readCommonOptions(options);
  if (performance.now() >= deadline || feasible.fatal || feasible.types.length === 0 || !common) return null;
  const maxMoves = options.maxMoves === undefined ? 30 : options.maxMoves;
  const beam = options.beam === undefined ? 700 : options.beam;
  if (!Number.isInteger(maxMoves) || maxMoves < 1 || !Number.isInteger(beam) || beam < 1) return null;
  const start = pinCell(options.start), end = pinCell(options.end);
  const maskSet = new Set(mask);
  const boundary = maskBoundary(maskSet);
  const candidates = feasible.types.slice().sort((a, b) => {
    const inside = t => mask.reduce((sum, index) => sum + (types[index] === t ? 1 : 0), 0);
    const beside = t => boundary.reduce((sum, index) => sum + (types[index] === t ? 1 : 0), 0);
    return inside(b) - inside(a) || beside(a) - beside(b) || a - b;
  });
  let best = null, attempts = candidates.length * 2;
  for (const type of candidates) {
    for (const targeted of (common.minCombos <= 1 ? [true, false] : [false, true])) {
      const now = performance.now();
      if (now >= deadline) return best;
      const until = now + (deadline - now) / attempts--;
      const limit = best ? best.path.length - 2 : maxMoves;
      if (limit < 1) return best;
      const result = searchPinned(types, mask, maskSet, boundary, type, common.minCombos, limit, beam, targeted, until, deadline, start, end);
      if (result) best = result;
    }
  }
  return best;
}

module.exports = { planPuzzle, verifyPuzzle, planCross, runeCounts, planPinned, verifyPinned, pinnedFeasibility,
  searchType, maskBoundary, validMatchShape, comboCount };   // work order 163: phone/shape-mode.js and phone/bench-shape.js
