'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { detectOutline } = require('./puzzle-outline.js');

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

function makePixel(samples, overrides = new Map()) {
  return (x, y) => {
    const key = `${x},${y}`;
    if (overrides.has(key)) return overrides.get(key);
    if (!samples.has(key)) throw new Error(`Unexpected pixel sample: ${key}`);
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

console.log(`puzzle-outline: ${checks} checks passed`);
