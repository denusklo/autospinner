'use strict';
// The bench of the shapes of five runes (bench-groups.js, issues #155 and #193): its own replay against the simulator of the solver, its line, the comparison of two files, and one short run of the program.
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { Board, BoardSimulator } = require('../algorithm.js');
const { shapeGroups, replay } = require('./mech-search.js');
const { judge, line, compare } = require('./bench-groups.js');

const LETTERS = 'wfgldh', tests = [];
const test = (name, fn) => tests.push({ name, fn });
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bench-groups-test-'));
function prng(seed) { let s = seed; return n => { s = (s * 1103515245 + 12345) & 0x7fffffff; return Math.floor((s / 0x7fffffff) * n) % n; }; }

test('the own replay counts what the simulator of the solver counts, and the shapes and corners too', () => {
  const dice = prng(155), seen = { L: 0, T: 0, '+': 0 };
  for (let n = 0; n < 1500; n++) {
    const types = Array.from({ length: 30 }, () => dice(n % 3 + 2)), way = [{ x: dice(6), y: dice(5) }];   // (few types: many groups)
    while (way.length < 12) { const last = way.at(-1), [x, y] = [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([a, b]) => [last.x + a, last.y + b])[dice(4)]; if (x >= 0 && x < 6 && y >= 0 && y < 5) way.push({ x, y }); }
    const rows = types.map(t => LETTERS[t]).join('').match(/.{6}/g).join('/'), after = replay(types, way), board = new Board(6, 5);
    board.fromArray(Array.from({ length: 5 }, (_, y) => after.slice(y * 6, y * 6 + 6)));
    const combos = BoardSimulator.resolve(board, {}).firstCombos, corners = way.filter((p, i) => i > 1 && (p.x - way[i - 1].x !== way[i - 1].x - way[i - 2].x || p.y - way[i - 1].y !== way[i - 1].y - way[i - 2].y)).length;
    for (const shape of ['L', 'T', '+']) {
      const shapes = shapeGroups(after, shape).hits.length;
      assert.deepStrictEqual(judge(rows, way.map(p => `${p.x},${p.y}`).join(' '), shape), { shapes, combos, corners, moves: 11 }, `${rows} ${shape}`);
      seen[shape] += shapes;
    }
  }
  assert.ok(Math.min(...Object.values(seen)) >= 3, JSON.stringify(seen));
  assert.throws(() => judge('wwwwww/ffffff/gggggg/llllll/dddddd', '0,0 1,1', 'L'), /not one cell/);
});

test('one line for a set of boards, and the comparison of two files', () => {
  const row = (board, more) => ({ board, shape: 'T', count: 2, path: '0,0 1,0', seconds: 1, cut: false, shapes: 2, combos: 5, corners: 30, moves: 40, ...more });
  const before = [row('a'), row('b', { corners: 20 }), row('c', { path: null, why: 'ABORT=x' })], now = [row('a', { corners: 24, path: '0,0 0,1', combos: 6 }), row('b', { corners: 22, path: '1,0 1,1', combos: 4, shapes: 1, cut: true }), row('c')];
  assert.strictEqual(line(before), 'T x2: a path on 2 of 3, combos in the first batch 5.00, corners 25.0, steps 40.0, seconds 1 (1 at most)');
  assert.match(line(now), /cut by the time 1, WRONG 1$/);
  const files = [before, now].map((rows, i) => { const file = path.join(dir, `${i}.jsonl`); fs.writeFileSync(file, rows.map(r => JSON.stringify(r)).join('\n') + '\n'); return file; });
  assert.deepStrictEqual(compare(...files), ['T x2: 3 boards, a path before on 2, now on 3; the same path 0; combos 5.00 before, 5.00 now (fewer on 1); corners 25.0 before, 23.0 now (more on 1); too few shapes 1']);
});

test('a short run of the program, and an unknown option', () => {
  const out = path.join(dir, 'run.jsonl'), bench = (...args) => spawnSync(process.execPath, [path.join(__dirname, 'bench-groups.js'), ...args], { encoding: 'utf8' });
  const done = bench('--boards=2', '--shapes=L,+', '--counts=1', '--states=60000', `--out=${out}`), rows = fs.readFileSync(out, 'utf8').trim().split('\n').map(l => JSON.parse(l));
  assert.match(done.stdout, /^L x1: a path on 2 of 2, combos in the first batch [\d.]+, corners [\d.]+, steps [\d.]+, seconds .*\n\+ x1: a path on 2 of 2, /, done.stderr);
  assert.ok(rows.length === 4 && rows.every(r => r.shapes >= 1 && r.combos >= 3 && !r.cut));
  assert.match(bench('--state=5').stderr, /unknown option --state=5/);
});

let finished = false;
process.on('exit', () => { fs.rmSync(dir, { recursive: true, force: true }); if (!finished) { console.log('FAIL the test file ended before all tests ran'); process.exitCode = 1; } });
let failed = 0;
for (const { name, fn } of tests) { try { fn(); console.log(`ok   ${name}`); } catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e.stack || e)); } }
console.log(`${tests.length - failed} of ${tests.length} passed`);
finished = true;
process.exitCode = failed ? 1 : 0;
