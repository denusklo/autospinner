'use strict';
// Work order 152 (issue #129): phone/bench-shape.js, the measurement of the shape search. No test looks at the wall clock: a budget is a number of states.
// The boards are the typed fixtures of phone/fixtures/puzzle-route; the pictures are the tracked frames of fixtures/wo90/outline (the arena boards of 2026-12-15). One test needs the recordings of the
// main folder and says SKIP without them.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const bench = require('./bench-shape');
const { runPuzzle } = require('./puzzle-mode');
const { planPuzzle } = require('./puzzle-route');

const W = 6, H = 5, LETTERS = 'wfgldh';
const FRAMES = path.join(__dirname, '..', '.agents', 'skills', 'tos-phone-tour', 'scripts', 'fixtures', 'wo90', 'outline');
const arena = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'puzzle-route', 'arena-1209-b1w3.json'), 'utf8'));
const [dark] = require('./fixtures/puzzle-route/dark-t.json');
const b1w3 = { types: arena.types, mask: bench.maskOf('3,1;4,1;5,1;5,2;5,3') };   // L, Water
const darkT = { types: bench.typesOf(dark.rows.join('')), mask: dark.mask };      // T, Dark
const WATER = 0, FIRE = 1, WOOD = 2, LIGHT = 3, DARK = 4, HEART = 5;

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const quiet = fn => { const log = console.log, lines = []; console.log = text => lines.push(String(text)); return Promise.resolve().then(fn).then(result => ({ result, lines })).finally(() => { console.log = log; }); };

// ---- an own judge of a plan: no code of puzzle-route.js, algorithm.js or bench-shape.js ---------------------------------------------------------------------------------------------------------
const beside = i => [i % W > 0 && i - 1, i % W < W - 1 && i + 1, i >= W && i - W, i < W * (H - 1) && i + W].filter(j => j !== false);
function groups(flat) {
  const inLine = new Set();
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) for (const [dx, dy] of [[1, 0], [0, 1]]) {
    const line = [0, 1, 2].map(k => [x + k * dx, y + k * dy]);
    if (line.every(([a, b]) => a < W && b < H && flat[b * W + a] !== null && flat[b * W + a] === flat[y * W + x])) line.forEach(([a, b]) => inLine.add(b * W + a));
  }
  const out = [];
  while (inLine.size) {
    const first = inLine.values().next().value, group = [], todo = [first];
    inLine.delete(first);
    while (todo.length) { const i = todo.pop(); group.push(i); for (const j of beside(i)) if (inLine.has(j) && flat[j] === flat[i]) { inLine.delete(j); todo.push(j); } }
    out.push(group.sort((a, b) => a - b));
  }
  return out;
}
function ownJudge(types, mask, route) {
  const flat = types.slice();
  for (let i = 1; i < route.length; i++) {
    const [p, q] = [route[i - 1], route[i]];
    assert.equal(Math.abs(p.x - q.x) + Math.abs(p.y - q.y), 1, `step ${i} goes to a cell beside`);
    [flat[p.y * W + p.x], flat[q.y * W + q.x]] = [flat[q.y * W + q.x], flat[p.y * W + p.x]];
  }
  const type = flat[mask[0]], first = groups(flat);
  assert(first.some(g => g.join() === mask.slice().sort((a, b) => a - b).join()), 'the shape clears as one group, exactly its cells');
  assert(mask.every(i => flat[i] === type), 'one type in the shape');
  assert(mask.every(i => beside(i).every(j => mask.includes(j) || flat[j] !== type)), 'no rune of the type beside the shape');
  let total = 0;
  for (let batch = first; batch.length; batch = groups(flat)) {
    total += batch.length;
    batch.flat().forEach(i => { flat[i] = null; });
    for (let x = 0; x < W; x++) {
      const column = [4, 3, 2, 1, 0].map(y => flat[y * W + x]).filter(t => t !== null);
      for (let y = 4; y >= 0; y--) flat[y * W + x] = column[4 - y] ?? null;
    }
  }
  return { type, first: first.length, total, moves: route.length - 1 };
}
const facts = plan => ({ type: plan.type, first: plan.first, total: plan.total, moves: plan.moves });

// ---- the search in the order of the design ----------------------------------------------------------------------------------------------------------------------------------------------------
test('the shape comes first, then more combos: every plan holds by an own replay, and each one is better than the one before', () => {
  for (const [{ types, mask }, type, alone] of [[b1w3, WATER, 20], [darkT, DARK, 21]]) {
    const r = bench.stepUp(types, mask, { candidates: [type], budget: 60000 });
    assert.equal(r.events[0], r.alone);
    assert.equal(r.alone.moves, alone, 'the shape alone: the length that the ladder of today finds too');
    assert(r.events.length >= 2, 'more combos after the shape alone');
    r.events.forEach((e, i) => {
      assert.deepEqual(facts(e), ownJudge(types, mask, e.path), `plan ${i}`);
      assert.equal(e.type, type);
      if (i) assert(e.first > r.events[i - 1].first && e.states > r.events[i - 1].states, 'more first-batch combos, later');
    });
    assert.deepEqual(facts(r.best), facts(r.events[r.events.length - 1]));
  }
});

test('a budget is a number of states: the same plans again, a small budget is the beginning of a big one, and none is passed', () => {
  const run = budget => bench.stepUp(b1w3.types, b1w3.mask, { candidates: [WATER], budget });
  const plain = r => r.events.map(e => [e.states, e.path.map(p => `${p.x},${p.y}`).join(' ')]);
  const small = run(20000), big = run(70000);
  assert.deepEqual(plain(run(20000)), plain(small));
  assert.deepEqual(plain(big).slice(0, small.events.length), plain(small));
  assert(big.events.length > small.events.length, 'the bigger budget finds more here');
  for (const [r, budget] of [[small, 20000], [big, 70000]]) { assert(r.states <= budget); assert(r.events.every(e => e.states <= budget)); assert.equal(r.end, 'budget'); }
  assert.equal(run(500).best, null, '500 states: no plan, and no plan is made up');
  assert.equal(bench.bestAt(big.events, small.events[small.events.length - 1].states).first, small.best.first);
  assert.equal(bench.bestAt(big.events, 100), null);
});

test('the beams are those of puzzle-route.js: the shape alone is the plan of planPuzzle at the small rung', () => {
  const r = bench.stepUp(darkT.types, darkT.mask, { candidates: [DARK], budget: 15000 });
  const plan = bench.withStates(() => planPuzzle(darkT.types, darkT.mask, { type: DARK, beam: 700, maxMoves: 30, timeLimitMs: 60000 }));   // both beams: the second one only takes over with a shorter route
  assert.equal(plan.path.length - 1, r.alone.moves);
  assert.deepEqual(plan.path, r.alone.path);
});

test('the route limit cuts every rung', () => {
  const r = bench.stepUp(b1w3.types, b1w3.mask, { candidates: [WATER], limit: 23, budget: 90000 });
  assert(r.events.length && r.events.every(e => e.moves <= 23));
  assert.equal(bench.stepUp(b1w3.types, b1w3.mask, { candidates: [WATER], limit: 10, budget: 90000 }).best, null);
});

test('counting before a search: enough runes, room for the others, a shape that clears; Any takes Heart last', () => {
  const { feasible, refused, counts } = bench.byCount(darkT.types, darkT.mask);
  assert.deepEqual(counts, [6, 7, 3, 5, 6, 3]);
  assert.deepEqual(feasible, [WATER, FIRE, LIGHT, DARK]);
  assert.deepEqual(refused, [[WOOD, 'needs 5, the board has 3'], [HEART, 'needs 5, the board has 3']]);
  const square = bench.byCount(darkT.types, bench.maskOf('0,0;1,0;0,1;1,1;2,1'));   // a square of 4 and one more: 0,0 and 1,0 are in no line of three
  assert.deepEqual(square.feasible, []);
  assert(square.refused.every(([, why]) => why === 'the cells do not clear as one group'));
  const many = [...Array(20).fill(HEART), ...Array(10).fill(WATER)];   // column 3: 10 cells beside it, 15 others: Heart has 15 too many (just room), 21 would not fit
  assert.deepEqual(bench.byCount(many, bench.maskOf('3,0;3,1;3,2;3,3;3,4')).feasible, [WATER, HEART]);
  assert.match(bench.byCount([...many.slice(1), HEART], bench.maskOf('3,0;3,1;3,2;3,3;3,4')).refused.map(([t, why]) => `${t} ${why}`).join('|'), /1 needs 5, the board has 0/);
  const over = [...Array(21).fill(HEART), ...Array(9).fill(WATER)];
  assert.deepEqual(bench.byCount(over, bench.maskOf('3,0;3,1;3,2;3,3;3,4')).refused.find(([t]) => t === HEART), [HEART, '16 runes are left over, only 15 cells are away from the shape']);
  const hearts = bench.maskOf('0,0;1,0;2,0');
  const board = bench.typesOf('hhh wwl wwl ggd ggd ffl ffl ddw lgf hhl'.replace(/ /g, ''));   // Heart stands in the shape already
  const order = bench.anyOrder(board, hearts, [WATER, FIRE, WOOD, LIGHT, HEART]);
  assert.equal(order[order.length - 1], HEART);
  assert.deepEqual(order.slice().sort(), [WATER, FIRE, WOOD, LIGHT, HEART]);
});

// ---- the order of today -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
test('the ladder of today is the real puzzle mode: the same lines and the same plan, and nothing of the process is changed after it', async () => {
  const before = [globalThis.performance, console.log, process.env.ANDROID_SERIAL];
  const r = await bench.stepDown(darkT.types, darkT.mask, { type: DARK, seconds: 1.5, us: 20 });
  assert.deepEqual([globalThis.performance, console.log, process.env.ANDROID_SERIAL], before);
  process.env.ANDROID_SERIAL = 'fixture';
  let direct;
  try {
    direct = await quiet(() => bench.withStates(() => runPuzzle(['--puzzle', '2,0;3,0;4,0;3,1;3,2', '--dry', '--max-moves', '120', '--time-ms', '1500', '--puzzle-type', 'dark'],
      { capture: () => ({ w: 1080, h: 2340, off: 0 }), types: () => darkT.types }).catch(error => error), 0.02));
  } finally { if (before[2] === undefined) delete process.env.ANDROID_SERIAL; else process.env.ANDROID_SERIAL = before[2]; }
  const rungs = direct.lines.filter(l => /ESCALATE/.test(l));
  assert.equal(r.rungs.length, rungs.length);
  r.rungs.forEach((rung, i) => assert.match(rungs[i], new RegExp(`beam=${rung.beam} .*result=${rung.met ? 'met' : 'short'} floor=${rung.floor}\\+`)));
  if (direct.result instanceof Error) { assert.equal(r.plan, null); assert.equal(r.reason, direct.result.message); } else { assert.deepEqual(r.plan.path, direct.result.path); assert.deepEqual(facts(r.plan), ownJudge(darkT.types, darkT.mask, r.plan.path)); }
  assert(r.states <= 1.5e6 / 20 + 60, `1.5 s of 20 microseconds: ${r.states} states`);
  assert.equal(r.rungs[0].floor, 5, 'it starts at 5+');
});

test('a budget that no floor can use gives no plan and the reason of the tool', async () => {
  const r = await bench.stepDown(darkT.types, darkT.mask, { type: DARK, seconds: 0.2, us: 20 });
  assert.equal(r.plan, null);
  assert.match(r.reason, /No verified exact first-batch puzzle route within budget/);
});

// ---- pictures --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
function makePng(w, h, channels, pixel, filters = [0, 1, 2, 3, 4]) {   // a PNG with every filter type
  const stride = w * channels, raw = Buffer.alloc((stride + 1) * h), value = (x, y, c) => (x < 0 || y < 0 ? 0 : pixel(x, y)[c]);
  for (let y = 0; y < h; y++) {
    const filter = filters[y % filters.length];
    raw[y * (stride + 1)] = filter;
    for (let x = 0; x < w; x++) for (let c = 0; c < channels; c++) {
      const a = value(x - 1, y, c), b = value(x, y - 1, c), d = value(x - 1, y - 1, c), p = a + b - d;
      const near = [a, b, d].reduce((best, v) => (Math.abs(p - v) < Math.abs(p - best) ? v : best));
      raw[y * (stride + 1) + 1 + x * channels + c] = value(x, y, c) - [0, a, b, (a + b) >> 1, near][filter];
    }
  }
  const chunk = (kind, data) => { const out = Buffer.alloc(12 + data.length); out.writeUInt32BE(data.length, 0); out.write(kind, 4, 'latin1'); data.copy(out, 8); return out; };
  const head = Buffer.alloc(13);
  head.writeUInt32BE(w, 0); head.writeUInt32BE(h, 4); head[8] = 8; head[9] = channels === 4 ? 6 : 2;
  const packed = zlib.deflateSync(raw);
  return Buffer.concat([Buffer.from('\x89PNG\r\n\x1a\n', 'latin1'), chunk('IHDR', head), chunk('IDAT', packed.subarray(0, 40)), chunk('IDAT', packed.subarray(40)), chunk('IEND', Buffer.alloc(0))]);
}

test('a PNG is read pixel for pixel, and another kind of file is refused', () => {
  const pixel = (x, y) => [(x * 37 + y * 11) & 255, (x * y * 5) & 255, (255 - x * 3 + y) & 255, 255];
  for (const channels of [3, 4]) {
    const data = makePng(23, 17, channels, pixel), image = bench.png(data);
    assert.deepEqual([image.w, image.h, image.buf.length], [23, 17, 23 * 17 * 4]);
    for (let y = 0; y < 17; y++) for (let x = 0; x < 23; x++) assert.deepEqual([...image.buf.subarray((y * 23 + x) * 4, (y * 23 + x) * 4 + 4)], pixel(x, y), `${channels} channels, ${x},${y}`);
    const deep = Buffer.from(data); deep[24] = 16;
    assert.throws(() => bench.png(deep), /another kind/);
    const laced = Buffer.from(data); laced[28] = 1;
    assert.throws(() => bench.png(laced), /another kind/);
    assert.throws(() => bench.png(data.subarray(0, 60)));   // cut off
  }
  assert.throws(() => bench.png(Buffer.alloc(100)), /not a PNG/);
});

test('the frame of the recorder is made larger pixel for pixel, a native picture is made smaller by the average of 2x2', () => {
  const buf = Buffer.alloc(540 * 1170 * 4, 255);
  for (let i = 0; i < 540 * 1170; i++) { buf[i * 4] = i & 255; buf[i * 4 + 1] = (i >> 8) & 255; buf[i * 4 + 2] = (i * 7) & 255; }
  const large = bench.native({ w: 540, h: 1170, buf });
  assert.deepEqual([large.w, large.h, large.buf.length], [1080, 2340, 1080 * 2340 * 4]);
  for (const [x, y] of [[0, 0], [1, 1], [2, 0], [0, 2], [1079, 2339], [541, 1240], [777, 2000]]) {
    const i = (y * 1080 + x) * 4, j = ((y >> 1) * 540 + (x >> 1)) * 4;
    assert.deepEqual([...large.buf.subarray(i, i + 4)], [...buf.subarray(j, j + 4)], `${x},${y}`);
  }
  assert.equal(Buffer.compare(bench.half(large).buf, buf), 0, 'smaller again: the same pixels');
  const four = Buffer.alloc(1080 * 2340 * 4, 255);
  [[0, 0, 10], [1, 0, 11], [0, 1, 12], [1, 1, 13]].forEach(([x, y, v]) => { four[(y * 1080 + x) * 4] = v; });
  assert.equal(bench.half({ w: 1080, h: 2340, buf: four }).buf[0], 12, '46 / 4 = 11.5 goes up');
  assert.equal(bench.native(large), large);
  assert.throws(() => bench.native({ w: 900, h: 1950, buf }), /900x1950/);
});

test('the border reader on tracked frames of the recorder size: complete with its cells, uncertain, none', () => {
  const read = name => bench.borderOf(bench.native(bench.picture(path.join(FRAMES, `${name}.png`))));
  const complete = read('b3w2');
  assert.deepEqual([complete.state, bench.cellsText(complete.cells)], ['complete', '1,1;2,1;3,1;1,2;1,3;1,4']);
  const partial = read('b8w1');
  assert.deepEqual([partial.state, partial.cells], ['uncertain', null]);
  assert.match(partial.why, /ambiguous/);
  assert.deepEqual(bench.borderOf({ w: 1080, h: 2340, buf: Buffer.alloc(1080 * 2340 * 4) }), { state: 'none', cells: null, why: '' });
});

test('the cell reader on a tracked frame: 29 sure badges, and the cell under the border that is not sure', () => {
  const r = bench.cellsOf(bench.readerLines(bench.native(bench.picture(path.join(FRAMES, 'b10w1.png')))));
  assert.deepEqual([r.plain.length, r.badge.length, r.other.length], [0, 29, 0]);
  assert.deepEqual(r.unsure.map(i => [i, r.labels[i]]), [[15, 'Badge?Heart/Light']]);
  assert.match(r.stop, /^unknown-or-special 3,2:Badge\?/);
});

test('the lines of the cell reader: each cell has one kind, an unknown cell is never plain, and a list that is not whole is refused', () => {
  const cells = Array(30).fill('Water:1.2.3:0');
  const lines = (list, more = '') => `[TOS] OUTLINE_SEEN=complete cells=1\n${more}[TOS] CELL_RGB=${list.join(',')}\n[TOS] ABORT=unknown-or-special 1,0:x\n`;
  const with4 = cells.slice(); with4[1] = 'Badge?Heart/Light:9.9.9:1'; with4[2] = 'Dark+*:9.9.9:0'; with4[3] = 'Fire:9.9.9:1'; with4[4] = 'Wood:9.9.9:0';
  const r = bench.cellsOf(lines(with4, '[TOS] BADGE_CELLS=4,0:g 5,0:w (kind race_badge: words)\n'));
  assert.deepEqual([r.unsure, r.other, r.badge, r.plain.length], [[1], [2, 3], [4, 5], 25]);
  assert.deepEqual([r.labels[2], r.labels[3], r.stop], ['Dark+*', 'Fire?', 'unknown-or-special 1,0:x']);
  const plain = bench.cellsOf(`[TOS] ORDINARY_CELLS=${Array(30).fill('Heart').join(',')}\n`);
  assert.deepEqual([plain.plain.length, plain.stop], [30, null]);
  assert.throws(() => bench.cellsOf(lines(cells.slice(1))), /29 cells/);
  assert.throws(() => bench.cellsOf('[TOS] ABORT=puzzle_outline cells=1\n'), /0 cells/);
});

// ---- the command line ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
test('the options: what is not known is refused', () => {
  const o = bench.options(['--board', 'b1w3,w9', '--seconds', '2,8', '--us', '25', '--beams', 'S', '--part', '1/4', '--type', 'any', '--json']);
  assert.deepEqual([o.board, o.seconds, o.us, o.beams, o.part, o.type, o.json, o.limit], [['b1w3', 'w9'], [2, 8], 25, ['S'], [1, 4], 'any', true, 120]);
  for (const bad of [['--us'], ['--us', '0'], ['--us', '1e3'], ['--type', 'x'], ['--type', 'wf'], ['--beams', 'X'], ['--beams', 'T,T'], ['--part', '4/4'], ['--seconds', '2,'], ['--file', 'x'], ['--board', '--json'], ['--limit', '201']]) {
    assert.throws(() => bench.options(bad), Error, bad.join(' '));
  }
});

test('the bench writes no file and reaches no device: its text has no such call', () => {
  const text = fs.readFileSync(path.join(__dirname, 'bench-shape.js'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  assert(!/writeFile|appendFile|createWriteStream|openSync|mkdir|rmSync|unlink|rename|copyFile|\badb\b|createServer|\.connect\(|https?:/.test(text));
  assert.deepEqual([...text.matchAll(/spawnSync\(([^,]+),/g)].map(m => m[1]), ['process.execPath', "'git'"]);
  assert(!/8765/.test(text));
});

test('the recorded boards: each recorded shape plan, played again, makes its shape (needs the recordings of the main folder)', () => {
  const shots = process.env.TOS_SHOTS || '';
  const missing = bench.BOARDS.flatMap(b => [b.frame, b.picture, b.plan, b.rows].filter(Boolean).map(f => path.join(shots, b.dir, f))).filter(f => !shots || !fs.existsSync(f));
  if (missing.length) { console.log(`SKIP the recordings are not here (${missing.length} files)`); return; }
  const seen = {};
  for (const spec of bench.BOARDS.filter(b => b.typed || b.name === 't.board')) {
    const b = bench.loadBoard(spec, shots);
    const own = ownJudge(b.types, b.mask, b.route);
    assert.deepEqual(facts(bench.judge(b.types, b.mask, b.route)), own, b.name);
    assert.equal(own.type, b.wanted, b.name);
    seen[b.name] = [own.first, own.total, own.moves].join('/');
  }
  assert.deepEqual(seen, { 'dark-t1': '2/2/21', 'dark-t2': '2/2/28', 't.board': '5/6/38' });
});

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log(`PASS ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error && error.stack || error}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} FAILED` : `All ${tests.length} tests of the shape bench passed`);
  process.exitCode = failed ? 1 : 0;
})();
