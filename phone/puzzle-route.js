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
        const score = targeted ? -distanceCost(occupied, mask, boundary) :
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

module.exports = { planPuzzle, verifyPuzzle, planCross, runeCounts };
