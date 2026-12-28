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

// ---- issue #184: the glow of locked runes on the wood is no border ---------------------------------------------------------------------------------------------------------------------------
// locked-rgb.json: every pixel that detectOutline reads (the points of the gold test and of the silver test; `shines` reads some of these), cut from recorded pictures: boards with locked runes that stopped with
// `puzzle_outline_uncertain`; a board with sticky runes that did too (issue #207: the slime lights the wood as well); a board with locked runes on which every cell has a gold border (the game asks for a column);
// borders of shapes without such a rune. Made by:
//   node phone/test-puzzle-outline.js --make THE-FOLDER-OF-THE-RECORDINGS
const lockedPath = path.join(__dirname, 'fixtures', 'puzzle-outline', 'locked-rgb.json');
const lockedPoints = [...new Map([...coordinates, ...silverCoordinates()].map(point => [point.join(), point])).values()];
if (process.argv[2] === '--make') {
  const { picture, native, half } = require('./bench-shape.js'), { deflateSync } = require('node:zlib');
  const twenty = '4,0 5,0 0,1 4,1 5,1 0,2 2,2 3,2 4,2 5,2 0,3 2,3 3,3 4,3 5,3 0,4 2,4 3,4 4,4 5,4', all = Array.from({ length: 30 }, (_, i) => `${i % 6},${Math.floor(i / 6)}`).join(' ');
  const cases = [   // name, picture, as the phone sends it (true) or at the size of the recorder, the locked cells, the cells of the border (null: none, 'stops': the reader cannot say it)
    ['20 locked, two edges on the left border', 'op-20261227/5/h5.png', false, twenty, null],
    ['20 locked, whole picture of the phone', 'op-20261227/5/h8.png', true, twenty, null],
    ['30 locked, an edge between two runes', 'celestial-go-20261204-0904/start.png', false, all, null],
    ['30 locked, an edge between two runes and one below the board', 'op-20261227/5/entry-5.png', false, all, null],
    ['8 locked, the last look before a touch', 'arena-t1/drag-gate-1796749924821050100.raw', false, '0,0 3,0 0,1 3,1 1,2 4,2 5,3 4,4', null],
    ['6 sticky, the planning picture of a move', 'op-20261228/7/go2.ref.raw', false, '3,0 5,0 4,1 2,3 3,3 1,4', null],
    ['a border round every cell, over locked runes', 'op-20261227/5/g1-before.png', false, all, 'stops'],
    ['gold, seven cells', 'arena-1214/cmd/c3w3.ref.raw', false, '', [4, 8, 9, 10, 14, 15, 16]],
    ['gold, down to the lower border', 'arena-1215/b7/w1a.ref.raw', false, '', [4, 10, 16, 22, 28]],
    ['silver', 'arena-1209/b2w3-ref.png', false, '', [10, 14, 15, 16, 22]],
  ].map(([name, file, whole, locked, expected]) => {
    const seen = picture(path.join(process.argv[3], file)), image = whole || seen.w === 540 ? native(seen) : native(half(seen));
    return { name, picture: file, locked, expected, rgb: deflateSync(Buffer.from(lockedPoints.flatMap(([x, y]) => [0, 1, 2].map(c => image.buf[(y * 1080 + x) * 4 + c]))), { level: 9 }).toString('base64') };
  });
  fs.writeFileSync(lockedPath, JSON.stringify({ points: lockedPoints.length, cases }, null, 1) + '\n');
}
{
  const data = JSON.parse(fs.readFileSync(lockedPath, 'utf8')), cellsOf = text => text.split(' ').filter(Boolean).map(cell => Number(cell[0]) + 6 * Number(cell[2]));
  assert.strictEqual(data.points, lockedPoints.length);
  const boards = data.cases.map(item => {
    const rgb = require('node:zlib').inflateSync(Buffer.from(item.rgb, 'base64'));
    return { ...item, locked: cellsOf(item.locked), colours: new Map(lockedPoints.map((point, i) => [point.join(), [...rgb.subarray(i * 3, i * 3 + 3)]])) };
  });
  const look = (board, more) => detectOutline((x, y) => board.colours.get(`${x},${y}`), { allowMissing: true, ...more });
  const lights = boards.filter(board => board.locked.length > 0 && board.expected === null), borders = boards.filter(board => board.locked.length === 0);
  assert.deepStrictEqual([lights.length, borders.length], [6, 3]);
  for (const board of lights) {
    assert.throws(() => look(board), /partial|ambiguous/, board.name);                        // the fault, and what stays when nobody names the locked runes
    assert.strictEqual(look(board, { locked: board.locked }), null, board.name);
    assert.strictEqual(look(board, { locked: new Set(board.locked) }), null, board.name);
    checks += 3;
  }
  // The neighbour case: the same light beside cells that are not named as locked is an edge as before.
  const first = lights[0];
  assert.throws(() => look(first, { locked: first.locked.filter(cell => cell !== 6) }), /partial|ambiguous/);
  checks++;
  // The program knows them by the two options that the tools give for locked runes (turn.mark_info): the cells of --mark-cells that have a type of --avoid-clear. And the sticky ones by --lit-cells alone. (The picture has these points alone, so the cells
  // are dark: the reader comes to them, and stops there.)
  const screenOf = board => { const out = Buffer.alloc(1080 * 2340 * 4); for (const [point, rgb] of board.colours) { const [x, y] = point.split(',').map(Number); Buffer.from(rgb).copy(out, (y * 1080 + x) * 4); } return out; };
  const slimy = lights.find(board => board.name.includes('sticky')), named = '--lit-cells=' + slimy.locked.map(cell => `${cell % 6},${Math.floor(cell / 6)}`).join('+');
  const cells = letter => '--mark-cells=' + first.locked.map(cell => `${cell % 6},${Math.floor(cell / 6)}:${cell === 6 ? letter : 'g'}`).join('+');
  for (const [board, options, says] of [[first, ['--avoid-clear=l,g', cells('l')], /ABORT=unknown-or-special/], [first, [cells('l')], /ABORT=puzzle_outline_uncertain/], [first, ['--avoid-clear=g', cells('l')], /ABORT=puzzle_outline_uncertain/],
    [first, ['--avoid-clear=l,g', cells('l@')], /ABORT=puzzle_outline_uncertain/], [slimy, [named], /ABORT=unknown-or-special/], [slimy, [named.replace('lit', 'stop').replace('cells', 'cell')], /ABORT=puzzle_outline_uncertain/]]) {
    const run = require('child_process').spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', ...options], { input: screenOf(board), encoding: 'utf8' });
    assert.match(run.stdout, says, options.join(' ') + run.stderr);
    checks++;
  }
  // A real border still stops: over locked runes, as it was recorded ...
  const frame = boards.find(board => board.expected === 'stops');
  assert.throws(() => look(frame, { locked: frame.locked }), /partial|ambiguous/);
  checks++;
  // ... and below the light of each recorded board. A light only adds, so the picture with it is not brighter than the sum of the two pictures.
  const kinds = { cells: 0, stops: 0 };
  for (const border of borders) {
    assert.deepStrictEqual(look(border), border.expected, border.name);                       // a board without a locked rune: as before
    assert.deepStrictEqual(look(border, { locked: [] }), border.expected, border.name);
    checks += 2;
    for (const light of lights) {
      const both = { colours: new Map([...border.colours].map(([point, colour]) => [point, colour.map((value, c) => Math.min(255, value + light.colours.get(point)[c]))])) };
      let seen;
      try { seen = look(both, { locked: light.locked }); } catch (error) { assert.match(error.message, /partial|ambiguous/); seen = 'stops'; }
      assert.notStrictEqual(seen, null, `${border.name} below ${light.name}`);
      if (seen !== 'stops') assert.deepStrictEqual(seen, border.expected, `${border.name} below ${light.name}`);
      kinds[seen === 'stops' ? 'stops' : 'cells']++;
      checks++;
    }
  }
  assert.deepStrictEqual(kinds, { cells: 4, stops: 14 });   // (the silver border, and the lower part of the one down to the frame of the board: the gold test does not find the edges that are not beside a locked rune)
  checks++;
}

assert.strictEqual(typeof detectBrackets, 'function');

console.log(`puzzle-outline: ${checks} checks passed`);
