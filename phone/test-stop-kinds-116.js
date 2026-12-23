'use strict';
// Work order 116 (issue #14): `autospin.js --check` on a board with fog ends with the reason (before: `board did not settle within 30s`, because the names under the moving cloud flickered).
// The source runs in this process with captureRaw replaced by constructed frames; no device access (any child process throws). Run: node phone/test-stop-kinds-116.js
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const Module = require('module');

const FILE = path.join(__dirname, 'autospin.js');
const COLOURS = [[68, 146, 202], [213, 36, 16], [30, 178, 39], [194, 144, 11], [180, 33, 208], [229, 92, 168]];

/** A 1080x2340 frame of plain runes (the signature colours; a flat Heart cell also looks like the curse badge, `Heart&`) with grey clouds on FOG [[x, y]]; SEED moves the cloud. */
function frame(fog, seed, scale = 1) {
  const w = 1080, h = 2340, buf = Buffer.alloc(w * h * 4);
  for (let y = 1240; y < 2140; y++) for (let x = 0; x < w; x++) {
    const cx = Math.floor(x / 180), cy = Math.floor((y - 1240) / 180), i = (y * w + x) * 4;
    const grey = 120 + ((x * 7 + y * 13 + seed * 31) % 70);
    const rgb = fog.some(([a, b]) => a === cx && b === cy) ? [grey, grey, grey] : COLOURS[(cx + cy) % 6].map(v => v * scale);
    buf[i] = rgb[0]; buf[i + 1] = rgb[1]; buf[i + 2] = rgb[2]; buf[i + 3] = 255;
  }
  return { buf, w, h, off: 0 };
}

function load(frames) {
  let source = fs.readFileSync(FILE, 'utf8');
  const swap = (a, b) => { assert.strictEqual(source.split(a).length, 2, a); source = source.replace(a, () => b); };
  swap('function captureRaw() {', 'function captureRaw() { return module.nextFrame();\n');
  source = source.slice(0, source.lastIndexOf('main().catch(')) + '\nmodule.exports = { main, readBoardFromScreen, cellLabel, cellUnknown, stopKindReport };';
  swap('function writeCheckHtml(', 'function writeCheckHtml() {}\nfunction unusedWriteCheckHtml(');   // the report page needs a screenshot of the device
  source = source.replace(/require\('child_process'\)/g, "new Proxy({}, { get: () => () => { throw Error('no device access in this test'); } })");
  const m = new Module(FILE);
  m.filename = FILE;
  m.paths = Module._nodeModulePaths(__dirname);
  let n = 0;
  m.nextFrame = () => frames(n++);
  m._compile(source, FILE);
  return { ...m.exports, captures: () => n };
}

async function run(args, frames) {
  const lines = [], log = console.log, argv = process.argv;
  const reader = load(frames);
  console.log = line => lines.push(String(line));
  process.argv = [argv[0], FILE, ...args];
  try { await reader.main(); } finally { console.log = log; process.argv = argv; }
  return { text: lines.join('\n'), captures: reader.captures() };
}

const tests = [
  ['--check on a fogged board settles on two captures and ends with the reason, without a plan', async () => {
    const { text, captures } = await run(['--check', '--raw-board-log'], n => frame([[1, 0], [1, 1], [1, 2], [4, 3]], n));
    assert.strictEqual(captures, 2);
    assert.match(text, /^\[TOS\] FOG_CELLS=1,0 1,1 1,2 4,3 \(/m);
    assert.match(text, /^\[TOS\] ABORT=unknown-or-special 1,0:Fog$/m);
    assert.match(text, /^\[TOS\] BOARD_ROW0=Water,Fog,Wood,Light,Dark,Heart&?$/m);
    assert.doesNotMatch(text, /PATH=/);
  }],
  ['--check on a plain board is as before', async () => {
    const { text } = await run(['--check', '--raw-board-log'], n => frame([], n));
    assert.match(text, /^\[TOS\] BOARD_ROW0=Water,Fire,Wood,Light,Dark,Heart&?$/m);
    assert.doesNotMatch(text, /ABORT|FOG_CELLS/);
  }],
  ['a dark board is not settled: every cell is unknown, so the wait goes on until the dialog or the fade is gone', async () => {
    const reader = load(n => frame([], n, 0.5));
    const cells = reader.readBoardFromScreen(true, frame([], 0, 0.5)).flat();
    assert.ok(cells.every(c => reader.cellLabel(c) === 'Dim' && reader.cellUnknown(c)));
    const { text, captures } = await run(['--check', '--raw-board-log'], n => frame([], n, n < 2 ? 0.5 : 1));
    assert.strictEqual(captures, 4);
    assert.match(text, /^\[TOS\] BOARD_ROW0=Water,Fire,Wood,Light,Dark,Heart&?$/m);
  }],
];

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (error) { failed++; console.log('FAIL ' + name + '\n' + (error.stack || error)); }
  }
  console.log(`${tests.length - failed}/${tests.length} passed`);
  process.exit(failed ? 1 : 0);
})();
