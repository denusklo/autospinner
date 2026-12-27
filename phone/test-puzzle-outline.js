'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { detectOutline, detectBrackets, silverSamplePoints } = require('./puzzle-outline.js');

const BOARD_COLUMNS = 6;
const BOARD_ROWS = 5;
const CELL_SIZE = 180;
const BOARD_TOP = 1240;
const EDGE_ANCHORS = [40, 60, 120, 140];
const GOLD = [107, 93, 41];
const BLACK = [0, 0, 0];

function horizontalPoints(column, rowEdge) {
  const x = column * CELL_SIZE;
  const y = BOARD_TOP + rowEdge * CELL_SIZE;
  const points = [];
  for (const anchor of EDGE_ANCHORS) {
    points.push([x + anchor, y - 6]);
    if (rowEdge < BOARD_ROWS) points.push([x + anchor, y + 10]);
  }
  return points;
}

function verticalPoints(columnEdge, row) {
  const x = columnEdge * CELL_SIZE;
  const y = BOARD_TOP + row * CELL_SIZE;
  const offsets = columnEdge === 0 ? [6] : (columnEdge === BOARD_COLUMNS ? [-6] : [-6, 6]);
  const points = [];
  for (const anchor of EDGE_ANCHORS) {
    for (const offset of offsets) points.push([x + offset, y + anchor]);
  }
  return points;
}

function sampleCoordinates() {
  const points = [];
  for (let rowEdge = 0; rowEdge <= BOARD_ROWS; rowEdge++) {
    for (let column = 0; column < BOARD_COLUMNS; column++) {
      points.push(...horizontalPoints(column, rowEdge));
    }
  }
  for (let row = 0; row < BOARD_ROWS; row++) {
    for (let columnEdge = 0; columnEdge <= BOARD_COLUMNS; columnEdge++) {
      points.push(...verticalPoints(columnEdge, row));
    }
  }
  return points;
}

const fixturePath = path.join(__dirname, 'fixtures', 'puzzle-outline', 'archived-rgb.json');
const fixtureData = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
const coordinates = sampleCoordinates();
assert.strictEqual(new Set(coordinates.map(([x, y]) => `${x},${y}`)).size, coordinates.length);
assert(coordinates.every(([x, y]) => x >= 0 && x < 1080 && y >= 1234 && y <= 2134));

function loadFixture(name) {
  const fixture = fixtureData.cases.find(item => item.name === name);
  assert(fixture, `Missing fixture: ${name}`);
  const bytes = Buffer.from(fixture.rgb, 'base64');
  assert.strictEqual(bytes.length, coordinates.length * 3, `Bad fixture length: ${name}`);
  const samples = new Map();
  coordinates.forEach(([x, y], index) => {
    samples.set(`${x},${y}`, [bytes[index * 3], bytes[index * 3 + 1], bytes[index * 3 + 2]]);
  });
  return { fixture, samples };
}

// Work order 80: the silver rail is read at 21 pixels across each edge line (silverOutline in puzzle-outline.js). The gold fixture has no pixels there; the board
// behind a rail is dark, so these samples are the dark board unless a test paints a rail.
const DARK = [30, 20, 10];
const SILVER = [181, 182, 164];
const silverCoordinates = silverSamplePoints;
const silverKeys = new Set(silverCoordinates().map(([x, y]) => `${x},${y}`));

function makePixel(samples, overrides = new Map()) {
  return (x, y) => {
    const key = `${x},${y}`;
    if (overrides.has(key)) return overrides.get(key);
    if (!samples.has(key)) {
      if (silverKeys.has(key)) return DARK;
      throw new Error(`Unexpected pixel sample: ${key}`);
    }
    return samples.get(key);
  };
}

function setPoints(overrides, points, rgb) {
  for (const [x, y] of points) overrides.set(`${x},${y}`, rgb);
}

function setEdge(overrides, side, column, row, rgb = GOLD) {
  setPoints(overrides, side === 'H' ? horizontalPoints(column, row) : verticalPoints(column, row), rgb);
}

function paintCells(overrides, indices) {
  const cells = new Set(indices);
  for (const index of cells) {
    const column = index % BOARD_COLUMNS;
    const row = Math.floor(index / BOARD_COLUMNS);
    if (!cells.has(index - BOARD_COLUMNS)) setEdge(overrides, 'H', column, row);
    if (!cells.has(index + BOARD_COLUMNS)) setEdge(overrides, 'H', column, row + 1);
    if (column === 0 || !cells.has(index - 1)) setEdge(overrides, 'V', column, row);
    if (column === BOARD_COLUMNS - 1 || !cells.has(index + 1)) setEdge(overrides, 'V', column + 1, row);
  }
}

let checks = 0;
for (const name of ['positive-boss-start', 'positive-wave2-boss']) {
  const { fixture, samples } = loadFixture(name);
  assert.deepStrictEqual(detectOutline(makePixel(samples)), fixture.expected);
  checks++;
}

for (const name of ['negative-wave2-start', 'negative-wave1', 'negative-victory']) {
  const { samples } = loadFixture(name);
  assert.throws(() => detectOutline(makePixel(samples)), /Puzzle outline/);
  checks++;
}

{
  const { samples } = loadFixture('negative-victory');
  const overrides = new Map();
  paintCells(overrides, [0, 1]);
  assert.deepStrictEqual(detectOutline(makePixel(samples, overrides)), [0, 1]);
  checks++;
}

{
  const { samples } = loadFixture('negative-victory');
  const overrides = new Map();
  paintCells(overrides, [5]);
  assert.deepStrictEqual(detectOutline(makePixel(samples, overrides)), [5]);
  checks++;
}

{
  const { samples } = loadFixture('positive-boss-start');
  const overrides = new Map();
  const point = horizontalPoints(4, 2)[0];
  overrides.set(`${point[0]},${point[1]}`, BLACK);
  assert.throws(() => detectOutline(makePixel(samples, overrides)), /partial|missing|ambiguous/);
  checks++;
}

{
  const { samples } = loadFixture('negative-victory');
  const overrides = new Map();
  paintCells(overrides, [0]);
  paintCells(overrides, [29]);
  assert.throws(() => detectOutline(makePixel(samples, overrides)), /ambiguous/);
  checks++;
}

{
  const { samples } = loadFixture('negative-victory');
  const overrides = new Map();
  paintCells(overrides, [0]);
  setEdge(overrides, 'V', 1, 0, BLACK);
  assert.throws(() => detectOutline(makePixel(samples, overrides)), /partial|missing|ambiguous/);
  checks++;
}

// ---- issue #132: weak gold edges (the recorder size) ---------------------------------------------------------------------------------------------------------
// A weak edge has two points of the lighter gold that the recorder size gives (recorded: 171,137,111). It closes a gap of a border, and it starts none.
{
  const { samples } = loadFixture('negative-victory');
  const LIGHT = [171, 137, 111];
  const mask = [15, 19, 20, 21, 27], border = [['H', 3, 2], ['H', 1, 3], ['H', 2, 3], ['H', 1, 4], ['H', 2, 4], ['H', 3, 5], ['V', 3, 2], ['V', 4, 2], ['V', 1, 3], ['V', 4, 3], ['V', 3, 4], ['V', 4, 4]];
  const weaken = (overrides, [side, a, b], rgb = LIGHT, points = 2) => setPoints(overrides, (side === 'H' ? horizontalPoints(a, b) : verticalPoints(a, b)).slice(0, points), rgb);
  const read = (weak, options = {}, more = () => {}, rgb = LIGHT, points = 2) => {
    const overrides = new Map();
    paintCells(overrides, mask);
    for (const edge of weak) weaken(overrides, edge, rgb, points);
    more(overrides);
    return detectOutline(makePixel(samples, overrides), options);
  };
  for (const [weak, gaps] of [[[], undefined], [[4], 1], [[0, 3], 2], [[0, 2, 4, 9], 4]]) {   // up to four gaps: the cells of the whole border, and the number of the gaps for a caller that wants none
    const cells = read(weak.map(i => border[i]));
    assert.deepStrictEqual([[...cells], cells.gaps], [mask, gaps]);
    checks++;
  }
  // what stays refused: a fifth gap, a point that is dark, a third point that is not gold, a position bracket on the board, a stray gold edge beside the border
  assert.throws(() => read([0, 2, 4, 6, 9].map(i => border[i])), /partial|ambiguous/);
  assert.throws(() => read([border[4]], {}, () => {}, [40, 30, 20], 1), /partial|ambiguous/);
  assert.throws(() => read([border[4]], {}, () => {}, LIGHT, 3), /partial|ambiguous/);
  assert.throws(() => read([border[4]], { brackets: new Set([0]) }), /partial|ambiguous/);
  assert.throws(() => read([border[4]], {}, overrides => setEdge(overrides, 'H', 5, 0)), /ambiguous/);
  // no new stop: a board with weak edges only has no border, also when they would close one
  const whole = new Map();
  paintCells(whole, mask);
  border.forEach(edge => weaken(whole, edge, LIGHT, edge[0] === 'H' && edge[2] === 5 ? 1 : 2));
  assert.strictEqual(detectOutline(makePixel(samples, whole), { allowMissing: true }), null);
  // a few strong edges are no border: here six of the twelve, the others weak
  const half = new Map();
  paintCells(half, [7]);
  for (const edge of [['H', 1, 1], ['H', 1, 2], ['V', 1, 1]]) weaken(half, edge);
  assert.throws(() => detectOutline(makePixel(samples, half)), /partial|ambiguous/);
  // two ways to close the border: refused
  const two = new Map();
  paintCells(two, mask);
  weaken(two, ['V', 4, 3]);
  for (const edge of [['H', 4, 3], ['H', 4, 4], ['V', 5, 3]]) { setEdge(two, ...edge); weaken(two, edge); }   // the cell 4,3 could belong to the shape too
  assert.throws(() => detectOutline(makePixel(samples, two)), /partial|ambiguous/);
  checks += 8;
}

// Representative C and T outlines. Rotations change the required mask, not the rune rules.
for (const shape of [['###', '#..', '###'], ['###', '.#.', '.#.']]) {
  const { samples } = loadFixture('negative-victory');
  let points = shape.flatMap((row, y) => [...row].flatMap((c, x) => c === '#' ? [[x, y]] : []));
  for (let turn = 0; turn < 4; turn++) {
    for (let y = 0; y <= BOARD_ROWS - 3; y++) {
      for (let x = 0; x <= BOARD_COLUMNS - 3; x++) {
        const mask = points.map(([dx, dy]) => (y + dy) * BOARD_COLUMNS + x + dx).sort((a, b) => a - b);
        const overrides = new Map();
        paintCells(overrides, mask);
        assert.deepStrictEqual(detectOutline(makePixel(samples, overrides)), mask);
        checks++;
      }
    }
    points = points.map(([x, y]) => [2 - y, x]);
  }
}

assert.throws(() => detectOutline(() => null), /RGB array/);
checks++;

// ---- work order 80: the SILVER rail of the arena plates -----------------------------------------------------------------------------------------------------
// Real captures (silver-rgb.json: the pixels that the silver test reads, cut by make_silver_fixtures.py from recorded 1080x2340 frames): eight puzzle plates with the mask
// that the live operator read by hand and typed (--puzzle manual), among them two with a Pandora skull over the rail in a corner and three that touch the bottom or the
// borders of the board; and three frames without a puzzle (a plain wave, iced runes, the stage editor) that give no outline.
{
  const silverData = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'puzzle-outline', 'silver-rgb.json'), 'utf8'));
  const points = silverCoordinates();
  assert.strictEqual(silverData.points, points.length);
  assert.strictEqual(new Set(points.map(([x, y]) => `${x},${y}`)).size, points.length);
  for (const item of silverData.cases) {
    const bytes = Buffer.from(item.rgb, 'base64');
    assert.strictEqual(bytes.length, points.length * 3, item.name);
    const samples = new Map();
    points.forEach(([x, y], index) => samples.set(`${x},${y}`, [bytes[index * 3], bytes[index * 3 + 1], bytes[index * 3 + 2]]));
    const pixel = (x, y) => {
      const key = `${x},${y}`;
      if (samples.has(key)) return samples.get(key);
      if (silverKeys.has(key)) throw new Error(`silver sample missing: ${key}`);
      return DARK;   // the gold test samples (and the brackets) are not in the silver fixture: they are dark here, as on the recorded rail (no gold)
    };
    assert.deepStrictEqual(detectOutline(pixel, { allowMissing: true }), item.expected, item.name);
    checks++;
    if (item.expected) {
      assert.deepStrictEqual(detectOutline(pixel), item.expected, item.name);   // not allowMissing: the same answer
      checks++;
    } else {
      assert.throws(() => detectOutline(pixel), /Puzzle outline is missing/, item.name);
      checks++;
    }
  }
}

// Synthetic silver rails: six silver pixels across the edge line at each of the four anchors (a rail is 5 to 7).
function silverEdge(overrides, kind, a, b, rgb = SILVER) {
  for (const anchor of EDGE_ANCHORS) {
    for (let k = -3; k < 3; k++) {
      const x = kind === 'H' ? a * CELL_SIZE + anchor : a * CELL_SIZE + k;
      const y = kind === 'H' ? BOARD_TOP + b * CELL_SIZE + k : BOARD_TOP + b * CELL_SIZE + anchor;
      if (x >= 0 && x < 1080) overrides.set(`${x},${y}`, rgb);
    }
  }
}

function paintSilver(overrides, indices, skip = () => false) {
  const cells = new Set(indices);
  for (const index of cells) {
    const column = index % BOARD_COLUMNS;
    const row = Math.floor(index / BOARD_COLUMNS);
    if (!cells.has(index - BOARD_COLUMNS) && !skip('H', column, row)) silverEdge(overrides, 'H', column, row);
    if (row < BOARD_ROWS - 1 && !cells.has(index + BOARD_COLUMNS) && !skip('H', column, row + 1)) silverEdge(overrides, 'H', column, row + 1);
    if ((column === 0 || !cells.has(index - 1)) && !skip('V', column, row)) silverEdge(overrides, 'V', column, row);
    if ((column === BOARD_COLUMNS - 1 || !cells.has(index + 1)) && !skip('V', column + 1, row)) silverEdge(overrides, 'V', column + 1, row);
  }
}

{
  const { samples } = loadFixture('negative-victory');
  // shapes of 5 to 6 cells, inside the board, at the border and at the bottom (the lower border is the board frame and is never painted)
  const shapes = [[7, 8, 9, 13, 19], [0, 1, 2, 3, 4, 5], [24, 25, 26, 27, 28, 29], [29, 28, 27, 22, 21], [0, 6, 12, 18, 24], [5, 11, 17, 23, 29], [14, 15, 16, 20, 26]];
  for (const mask of shapes) {
    const overrides = new Map();
    paintSilver(overrides, mask);
    assert.deepStrictEqual(detectOutline(makePixel(samples, overrides)), [...mask].sort((a, b) => a - b), `silver ${mask}`);
    checks++;
  }
}

{
  // gold has priority: a gold outline is read as before even when silver pixels are near
  const { samples } = loadFixture('negative-victory');
  const overrides = new Map();
  paintCells(overrides, [0, 1]);
  paintSilver(overrides, [13, 14, 19, 20, 25]);
  assert.deepStrictEqual(detectOutline(makePixel(samples, overrides)), [0, 1]);
  checks++;
}

{
  // fewer than six silver edges are no outline (stray UI frames), however they lie; six or more must close one loop
  const { samples } = loadFixture('negative-victory');
  for (const count of [1, 3, 5]) {
    const overrides = new Map();
    for (let i = 0; i < count; i++) silverEdge(overrides, 'H', i, 2);
    assert.strictEqual(detectOutline(makePixel(samples, overrides), { allowMissing: true }), null, `stray ${count}`);
    assert.throws(() => detectOutline(makePixel(samples, overrides)), /Puzzle outline is missing/);
    checks += 2;
  }
  const overrides = new Map();
  for (let i = 0; i < 6; i++) silverEdge(overrides, 'H', i, 2);
  assert.throws(() => detectOutline(makePixel(samples, overrides), { allowMissing: true }), /partial|ambiguous/);   // six edges in a line close no loop
  checks++;
}

{
  // a partial rail is refused (never a shorter shape, never no shield): one edge of the loop missing above the bottom, two plates at once
  const { samples } = loadFixture('negative-victory');
  const mask = [7, 8, 9, 13, 14];
  let overrides = new Map();
  paintSilver(overrides, mask, (kind, a, b) => kind === 'V' && a === 1 && b === 1);   // the left edge of cell 7
  assert.throws(() => detectOutline(makePixel(samples, overrides)), /partial|ambiguous|missing/);
  overrides = new Map();
  paintSilver(overrides, [0, 1, 2, 6, 7]);
  paintSilver(overrides, [22, 23, 28, 29, 17]);
  assert.throws(() => detectOutline(makePixel(samples, overrides)), /ambiguous/);
  checks += 2;
}

{
  // a gap of one edge that a Pandora skull covers is closed from the weak evidence of the edge (two anchors with the rail, the others covered)
  const { samples } = loadFixture('negative-victory');
  const mask = [14, 15, 16, 20, 21];
  const overrides = new Map();
  paintSilver(overrides, mask, (kind, a, b) => kind === 'H' && a === 4 && b === 3);
  for (const anchor of [EDGE_ANCHORS[0], EDGE_ANCHORS[3]]) {       // anchors 40 and 140 show the rail, 60 and 120 are under the skull: 6 2 2 6
    for (let k = -3; k < 3; k++) overrides.set(`${4 * CELL_SIZE + anchor},${BOARD_TOP + 3 * CELL_SIZE + k}`, SILVER);
  }
  for (const anchor of [EDGE_ANCHORS[1], EDGE_ANCHORS[2]]) {
    for (const k of [0, 1]) overrides.set(`${4 * CELL_SIZE + anchor},${BOARD_TOP + 3 * CELL_SIZE + k}`, SILVER);
  }
  assert.deepStrictEqual(detectOutline(makePixel(samples, overrides)), [...mask].sort((a, b) => a - b));
  checks++;
  // the same weak edge alone (no loop to close) proves nothing
  const lone = new Map();
  for (const anchor of [EDGE_ANCHORS[0], EDGE_ANCHORS[3]]) for (let k = -3; k < 3; k++) lone.set(`${4 * CELL_SIZE + anchor},${BOARD_TOP + 3 * CELL_SIZE + k}`, SILVER);
  assert.strictEqual(detectOutline(makePixel(samples, lone), { allowMissing: true }), null);
  checks++;
}

{
  // bracket cells own the silver edges on their border: lone bracket glow is no outline, and a real rail next to a bracket cell is still found
  const { samples } = loadFixture('negative-victory');
  const overrides = new Map();
  for (let i = 0; i < 6; i++) silverEdge(overrides, 'H', i, 2);
  const owned = new Set([12, 13, 14, 15, 16, 17]);   // row 2 holds bracket cells: all six edges on its top border are owned
  assert.strictEqual(detectOutline(makePixel(samples, overrides), { allowMissing: true, brackets: owned }), null);
  const mask = [8, 9, 14, 15, 20];
  const real = new Map();
  paintSilver(real, mask);
  assert.deepStrictEqual(detectOutline(makePixel(samples, real), { brackets: new Set([8]) }), [...mask].sort((a, b) => a - b));
  checks += 2;
}

assert.strictEqual(typeof detectBrackets, 'function');

console.log(`puzzle-outline: ${checks} checks passed`);
