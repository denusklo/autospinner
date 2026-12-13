'use strict';

// Work order 77: yellow position brackets (符石轉光) are information only and no puzzle outline (user, 2026-12-12).
// puzzle-outline.js: detectBrackets finds the cells with four yellow corner blocks; detectOutline(pixel, {brackets}) ignores the glow edges of
// such a cell but still finds (or refuses, never hides) a real outline next to it. The real archived outline frames come from
// phone/fixtures/puzzle-outline/archived-rgb.json (the same fixture as test-puzzle-outline.js).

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
const YELLOW = [175, 168, 13];       // the olive-yellow corner blocks of p01.png (emulator, game 2026.701)
const LIGHT_GOLD = [230, 190, 40];   // a Light rune body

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
    for (let column = 0; column < BOARD_COLUMNS; column++) points.push(...horizontalPoints(column, rowEdge));
  }
  for (let row = 0; row < BOARD_ROWS; row++) {
    for (let columnEdge = 0; columnEdge <= BOARD_COLUMNS; columnEdge++) points.push(...verticalPoints(columnEdge, row));
  }
  return points;
}

const fixtureData = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'puzzle-outline', 'archived-rgb.json'), 'utf8'));
const coordinates = sampleCoordinates();

function loadSamples(name) {
  const fixture = fixtureData.cases.find(item => item.name === name);
  const bytes = Buffer.from(fixture.rgb, 'base64');
  const samples = new Map();
  coordinates.forEach(([x, y], index) => samples.set(`${x},${y}`, [bytes[index * 3], bytes[index * 3 + 1], bytes[index * 3 + 2]]));
  return { fixture, samples };
}

const silverKeys = new Set(silverSamplePoints().map(([x, y]) => `${x},${y}`));   // work order 80: the silver rail is read at more pixels; the board behind it is dark here

function makePixel(samples, overrides = new Map()) {
  return (x, y) => {
    const key = `${x},${y}`;
    if (overrides.has(key)) return overrides.get(key);
    if (!samples.has(key)) {
      if (silverKeys.has(key)) return [30, 20, 10];
      throw new Error(`Unexpected pixel sample: ${key}`);
    }
    return samples.get(key);
  };
}

function setEdge(overrides, side, column, row, rgb = GOLD) {
  for (const [x, y] of side === 'H' ? horizontalPoints(column, row) : verticalPoints(column, row)) overrides.set(`${x},${y}`, rgb);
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

// A whole screen for detectBrackets: a function of (x, y) with optional painted corner blocks.
function screen(paint = []) {
  return (x, y) => {
    for (const { index, corners, rgb } of paint) {
      const column = index % BOARD_COLUMNS;
      const row = Math.floor(index / BOARD_COLUMNS);
      const lx = x - column * CELL_SIZE;
      const ly = y - (BOARD_TOP + row * CELL_SIZE);
      if (lx < 0 || lx >= CELL_SIZE || ly < 0 || ly >= CELL_SIZE) continue;
      const left = lx < 36;
      const right = lx >= CELL_SIZE - 36;
      const top = ly < 36;
      const bottom = ly >= CELL_SIZE - 36;
      const name = (top ? 't' : bottom ? 'b' : '') + (left ? 'l' : right ? 'r' : '');
      if (corners.includes(name) && name.length === 2) return rgb;
    }
    return [60, 40, 25];   // the brown board
  };
}

let checks = 0;

// ---- detectBrackets
{
  assert.deepStrictEqual([...detectBrackets(screen())], []);
  const four = detectBrackets(screen([{ index: 24, corners: ['tl', 'tr', 'bl', 'br'], rgb: YELLOW }, { index: 29, corners: ['tl', 'tr', 'bl', 'br'], rgb: YELLOW }]));
  assert.deepStrictEqual([...four].sort((a, b) => a - b), [24, 29]);   // the cells (0,4) and (5,4) of p01.png
  const three = detectBrackets(screen([{ index: 7, corners: ['tl', 'tr', 'bl'], rgb: YELLOW }]));
  assert.deepStrictEqual([...three], [7]);                          // a faded bottom corner is allowed
  const two = detectBrackets(screen([{ index: 7, corners: ['tl', 'tr'], rgb: YELLOW }]));
  assert.deepStrictEqual([...two], []);                              // two corners are no bracket
  const light = detectBrackets(screen([{ index: 14, corners: ['tl', 'tr'], rgb: LIGHT_GOLD }]));
  assert.deepStrictEqual([...light], []);
  assert.throws(() => detectBrackets(null), /function/);
  assert.throws(() => detectBrackets(() => null), /RGB array/);
  checks += 6;
}

// ---- the colour test: bracket yellow yes; board brown, gold outline, red, green, white, black no
{
  const yellows = [[175, 168, 13], [173, 167, 9], [168, 161, 44]];
  for (const rgb of yellows) {
    const overrides = screen([{ index: 0, corners: ['tl', 'tr', 'bl', 'br'], rgb }]);
    assert.strictEqual(detectBrackets(overrides).has(0), true, String(rgb));
  }
  for (const rgb of [[60, 40, 25], GOLD, [200, 30, 30], [30, 180, 40], [255, 255, 255], BLACK, [66, 50, 20]]) {
    const painted = screen([{ index: 0, corners: ['tl', 'tr', 'bl', 'br'], rgb }]);
    assert.strictEqual(detectBrackets(painted).has(0), false, String(rgb));
  }
  checks += 2;
}

// ---- detectOutline with brackets
const negative = loadSamples('negative-victory');
const positive = loadSamples('positive-boss-start');
const mask = positive.fixture.expected;

// the same answer as before when no bracket is given or the set is empty
assert.deepStrictEqual(detectOutline(makePixel(positive.samples)), mask);
assert.deepStrictEqual(detectOutline(makePixel(positive.samples), { brackets: new Set() }), mask);
assert.deepStrictEqual(detectOutline(makePixel(positive.samples), { brackets: null }), mask);
checks += 3;

const far = [...Array(30).keys()].filter(i => !mask.includes(i)
  && ![-1, 1, -BOARD_COLUMNS, BOARD_COLUMNS].some(d => mask.includes(i + d)));
const touching = [...Array(30).keys()].filter(i => !mask.includes(i)
  && [-1, 1, -BOARD_COLUMNS, BOARD_COLUMNS].some(d => mask.includes(i + d)));
assert(far.length > 0 && touching.length > 0);

{   // the real outline is still found with a bracket cell far from it, outside it and inside it
  assert.deepStrictEqual(detectOutline(makePixel(positive.samples), { brackets: new Set([far[0]]) }), mask);
  for (const cell of mask) assert.deepStrictEqual(detectOutline(makePixel(positive.samples), { brackets: new Set([cell]) }), mask);
  checks += 1 + mask.length;
}

{   // a bracket next to the real outline (the shared edge is owned by the bracket) does not hide it
  for (const cell of touching) {
    const result = detectOutline(makePixel(positive.samples), { brackets: new Set([cell]) });
    assert.deepStrictEqual(result, mask, `bracket cell ${cell}`);
    checks++;
  }
}

{   // real outline plus the glow lines of bracket cells elsewhere: the outline is the answer, the glow lines are ignored
  const overrides = new Map();
  paintCells(overrides, [far[0]]);
  assert.deepStrictEqual(detectOutline(makePixel(positive.samples, overrides), { brackets: new Set([far[0]]) }), mask);
  assert.throws(() => detectOutline(makePixel(positive.samples, overrides)), /ambiguous/);   // without the bracket knowledge it is the old refusal
  checks += 2;
}

{   // p01.png: two lone gold glow edges of two bracket cells: no outline
  const overrides = new Map();
  setEdge(overrides, 'V', 1, 4);   // the right side of the bracket cell (0,4)
  setEdge(overrides, 'V', 6, 4);   // the right edge of the board, the bracket cell (5,4)
  assert.throws(() => detectOutline(makePixel(negative.samples, overrides)), /ambiguous/);
  assert.strictEqual(detectOutline(makePixel(negative.samples, overrides), { allowMissing: true, brackets: new Set([24, 29]) }), null);
  assert.throws(() => detectOutline(makePixel(negative.samples, overrides), { brackets: new Set([24, 29]) }), /missing/);
  checks += 3;
}

{   // owned edges that close ONE loop of their own stay an outline (the stricter side); without the set the old answer is unchanged
  const overrides = new Map();
  paintCells(overrides, [0, 1]);
  assert.deepStrictEqual(detectOutline(makePixel(negative.samples, overrides), { brackets: new Set([0, 1]) }), [0, 1]);
  const single = new Map();
  paintCells(single, [29]);
  assert.deepStrictEqual(detectOutline(makePixel(negative.samples, single)), [29]);              // old behaviour without the set
  checks += 2;
}

{   // Round 2 (L2): one closed loop on bracket borders plus a stray glow edge of another bracket cell is uncertain (as on master), not "no outline"
  for (const [loop, stray, brackets] of [[[14], [24], [14, 24]], [[14, 15], [24], [14, 15, 24]], [[8], [29], [8, 29]]]) {
    const overrides = new Map();
    paintCells(overrides, loop);
    setEdge(overrides, 'V', stray[0] % BOARD_COLUMNS === 0 ? 1 : 5, Math.floor(stray[0] / BOARD_COLUMNS));   // a lone edge of the stray bracket cell
    assert.throws(() => detectOutline(makePixel(negative.samples, overrides), { allowMissing: true, brackets: new Set(brackets) }), /ambiguous/);
    assert.throws(() => detectOutline(makePixel(negative.samples, overrides), { allowMissing: true }), /ambiguous/);   // master's answer
    checks += 2;
  }
}

{   // a real outline whose loop is closed only with the help of an owned edge, and a partial outline stays refused
  const overrides = new Map();
  paintCells(overrides, [8, 9, 10]);
  assert.deepStrictEqual(detectOutline(makePixel(negative.samples, overrides), { brackets: new Set([9]) }), [8, 9, 10]);
  const broken = new Map(overrides);
  broken.set(`${horizontalPoints(2, 1)[0].join(',')}`, BLACK);   // one anchor of the top edge of cell 8 is not gold
  assert.throws(() => detectOutline(makePixel(negative.samples, broken), { brackets: new Set([9]) }), /partial|ambiguous|missing/);
  checks += 2;
}

{   // brackets given as an array work like a set
  assert.deepStrictEqual(detectOutline(makePixel(positive.samples), { brackets: [far[0]] }), mask);
  checks++;
}

console.log(`position-77: ${checks} checks passed`);
