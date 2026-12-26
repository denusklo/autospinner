'use strict';
// Work order 93, item 5 (issue #8): the dim end of the pulse of the yellow position brackets (地獄級 W1: brackets at 0,4 and 5,4).
// The two bottom corner blocks fade while the two top blocks stay; before, detectBrackets saw no bracket at 5,4 (and none at 0,4 on the dimmest captures), the olive glow lines became
// gold edges that no bracket owned and the reader stopped with `puzzle_outline_uncertain` on a board that has no outline.
// Recorded frames of the main folder (phone/screenshots/gods-night/b, read only; the frame tests are skipped when they are not there) and constructed pixels.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { detectOutline, detectBrackets } = require('./puzzle-outline.js');

const SHOTS = process.env.TOS_SHOTS || 'C:\\Projects\\autospinner\\phone\\screenshots';
const B = path.join(SHOTS, 'gods-night', 'b');
const W = 540, H = 1170, CELL = 180, TOP = 1240;
const tests = [];
const test = (name, fn) => tests.push({ name, fn });

function rawPixel(file) {   // a 540x1170 RGB raw frame as the 1080x2340 pixels of the reader (nearest, as special_cells.inspect)
  const data = fs.readFileSync(file);
  assert.strictEqual(data.length, W * H * 3);
  return (x, y) => { const i = ((y >> 1) * W + (x >> 1)) * 3; return [data[i], data[i + 1], data[i + 2]]; };
}
const have = fs.existsSync(path.join(B, 'cd130.ref.raw'));
const NO_DATA = 'the recordings are not on this machine (set TOS_SHOTS)';   // work order 135: a test that gives back a text did not run (or not as a whole): SKIP, never ok
const cellIndex = (x, y) => y * 6 + x;

test('dim end of the pulse: both W1 bracket cells are found on every recorded W1 capture (before: 2 of 8 captures gave both)', () => {
  if (!have) return NO_DATA;
  const files = ['cd90', 'cd110', 'cd130', 'cd150', 'cd170', 'cd190', 'cd210'].map(n => `${n}.ref.raw`).concat(['drag-gate-1797320399235565500.raw']);   // the last: the dim live capture of m90
  for (const f of files) {
    assert.deepStrictEqual([...detectBrackets(rawPixel(path.join(B, f)))].sort((a, b) => a - b), [cellIndex(0, 4), cellIndex(5, 4)], f);
  }
});

test('no bracket on the other recorded boards (frost, burn, grid, buoy, glass shields, GO and END)', () => {
  if (!have) return NO_DATA;
  const gone = [];
  for (const f of ['cd373.ref.raw', 'cd375.ref.raw', 'cd390.ref.raw', 'cd391.ref.raw', 'cd368.ref.raw', 'cd392.ref.raw', 'cd396.ref.raw', 'cd399.ref.raw', 'cd355.ref.raw', 'cd400.ref.raw']) {
    if (!fs.existsSync(path.join(B, f))) { gone.push(f); continue; }
    assert.deepStrictEqual([...detectBrackets(rawPixel(path.join(B, f)))], [], f);
  }
  if (gone.length) return `${gone.length} of the recordings are not on this machine: ${gone.join(', ')}`;
});

test('with the brackets owned the dim W1 board has no outline (no refusal), and an unowned lone glow line would not be called a bracket', () => {
  if (!have) return NO_DATA;
  const pixel = rawPixel(path.join(B, 'drag-gate-1797320399235565500.raw'));
  assert.strictEqual(detectOutline(pixel, { allowMissing: true, brackets: detectBrackets(pixel) }), null);
});

// constructed cell: the olive block (175,168,13) on chosen corners, the rest dark
const OLIVE = [175, 168, 13], DARK = [20, 16, 12];
function cellPixel(blocks) {   // blocks: share of each corner patch that is olive, [tl, tr, bl, br]
  const last = CELL - 4 - 24;
  return (x, y) => {
    const cx = x - 2 * CELL, cy = y - (TOP + 2 * CELL);
    if (cx < 0 || cy < 0 || cx >= CELL || cy >= CELL) return DARK;
    const corner = [[4, 4], [last, 4], [4, last], [last, last]].findIndex(([ox, oy]) => cx >= ox && cx < ox + 24 && cy >= oy && cy < oy + 24);
    if (corner < 0) return DARK;
    const [ox, oy] = [[4, 4], [last, 4], [4, last], [last, last]][corner];
    const share = blocks[corner];
    return (cx - ox) < Math.round(24 * share) ? OLIVE : DARK;   // a vertical band of the wanted width
  };
}
test('constructed corners: three corner blocks (as before) or both top blocks with the bottom ones partly faded are a bracket; the top blocks alone, one top block or thin lines are not', () => {
  const at = blocks => detectBrackets(cellPixel(blocks)).has(cellIndex(2, 2));
  assert.strictEqual(at([0.9, 0.9, 0.9, 0.0]), true);     // the old rule: 3 of 4
  assert.strictEqual(at([0.9, 0.9, 0.15, 0.2]), true);    // dim end: tops 0.9, bottoms 0.35 together
  assert.strictEqual(at([0.7, 0.7, 0.1, 0.1]), false);    // the bottoms are gone: not enough
  assert.strictEqual(at([0.9, 0.3, 0.5, 0.5]), false);    // one top block only
  assert.strictEqual(at([0.2, 0.2, 0.2, 0.2]), false);    // thin glow lines along the border: every corner a fifth full
  assert.strictEqual(at([0.0, 0.0, 0.0, 0.0]), false);
});

let failed = 0;
for (const { name, fn } of tests) {
  try { const left = fn(); console.log(left ? `SKIP ${name} :: ${left}` : 'ok   ' + name); } catch (error) { failed++; console.log('FAIL ' + name + '\n' + (error.stack || error)); }
}
console.log(`${tests.length - failed}/${tests.length} passed`);
process.exit(failed ? 1 : 0);
