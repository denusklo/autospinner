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

test('the beams are those of puzzle-route.js: the same routes as planPuzzle of the file itself', () => {
  const real = (board, type, minCombos) => bench.withStates(() => planPuzzle(board.types, board.mask, { type, minCombos, beam: 700, maxMoves: 30, timeLimitMs: 60000 })).path;   // both beams: the later one only takes over with a shorter route
  assert.deepEqual(bench.stepUp(darkT.types, darkT.mask, { candidates: [DARK], budget: 15000 }).alone.path, real(darkT, DARK, 1), 'targeted, the shape alone');
  const b2w3 = { types: bench.typesOf('hhfwwl glfgff hwgfdl fwlgwg hfldfh'), mask: bench.maskOf('4,1;2,2;3,2;4,2;4,3') };   // arena-1209 battle 2 wave 3
  const scored = bench.stepUp(b2w3.types, b2w3.mask, { candidates: [WATER], passes: [['S']], budget: 40000 });
  assert.deepEqual(scored.events.map(e => [e.first, e.moves, e.beam]), [[2, 17, 'T'], [3, 22, 'S'], [4, 28, 'S']]);
  assert.deepEqual(scored.best.path, real(b2w3, WATER, 4), 'scored, 4+ (the targeted beam finds nothing at this rung)');
});

test('the mixed beam of work order 163: it is another beam than the two of order 152, its plans hold too, and it is better here', () => {
  const run = beams => bench.stepUp(b1w3.types, b1w3.mask, { candidates: [WATER], passes: [beams], budget: 95000 });
  const mixed = run(['M4']), plain = run(['T', 'S']);
  assert.deepEqual([mixed.best.first, plain.best.first], [4, 3], '95,000 states');
  mixed.events.slice(1).forEach(e => { assert.equal(e.beam, 'M4'); assert.deepEqual(facts(e), ownJudge(b1w3.types, b1w3.mask, e.path)); });
  plain.events.slice(1).forEach(e => assert(['T', 'S'].includes(e.beam)));
});

test('why a recorded route is not taken: a rune of the type beside the shape, or no shape', () => {
  const types = bench.typesOf('fgdwgf hhlwwh hhfddg wwfhgf ldhgfh'), mask = bench.maskOf('0,1;1,1;2,1;1,2;1,3');   // story-1217: the upright Heart T of 2026-12-17, 16:37
  const route = bench.pathOf('3,3 2,3 2,4 1,4 1,3 2,3 2,2 2,1');
  assert.equal(bench.judge(types, mask, route), null);
  assert.match(bench.whyNot(types, mask, route), /^Heart: the shape clears as one group, and a Heart rune lies beside it at 0,2 \(7 moves\)/);
  assert.equal(bench.whyNot(types, mask, route.slice(0, 5)), 'the route does not make the shape');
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
  assert.deepEqual(refused, [[WOOD, 'the shape needs 5 Wood, the board has 3'], [HEART, 'the shape needs 5 Heart, the board has 3']]);
  const square = bench.byCount(darkT.types, bench.maskOf('0,0;1,0;0,1;1,1;2,1'));   // a square of 4 and one more: 0,0 and 1,0 are in no line of three
  assert.deepEqual(square.feasible, []);
  assert(square.refused.every(([, why]) => why === 'the cells do not clear as one group'));
  const many = [...Array(20).fill(HEART), ...Array(10).fill(WATER)];   // column 3: 10 cells beside it, 15 others: Heart has 15 too many (just room), 21 would not fit
  assert.deepEqual(bench.byCount(many, bench.maskOf('3,0;3,1;3,2;3,3;3,4')).feasible, [WATER, HEART]);
  assert.match(bench.byCount([...many.slice(1), HEART], bench.maskOf('3,0;3,1;3,2;3,3;3,4')).refused.map(([t, why]) => `${t} ${why}`).join('|'), /1 the shape needs 5 Fire, the board has 0/);
  const over = [...Array(21).fill(HEART), ...Array(9).fill(WATER)];
  assert.deepEqual(bench.byCount(over, bench.maskOf('3,0;3,1;3,2;3,3;3,4')).refused.find(([t]) => t === HEART), [HEART, '16 Heart are left over, and only 15 cells are neither in the shape nor beside it']);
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

test('issue #131: the ladder of table 2 gets its whole budget and the whole route limit: a weaker ladder would make the comparison unfair', async () => {
  const run = (limit, us) => bench.stepDown(b1w3.types, b1w3.mask, { type: WATER, seconds: 10, us, limit });
  const none = await run(19, 50);   // the shape alone needs 20 moves here, so no floor has a plan: 200,000 states, two rungs for each floor, 25,000 states for each one
  assert.equal(none.plan, null);
  assert(none.states >= 0.95 * 200000 && none.states <= 200000 + 60, `${none.states} states`);
  assert.deepEqual(none.rungs.map(r => [r.floor, r.beam, r.moves, r.states > 23000]), [5, 4, 3, 1].flatMap(floor => [[floor, 1200, 19, true], [floor, 2000, 19, true]]));   // (issue #97: also the first one searches)
  assert.deepEqual((await run(120, 100)).rungs.slice(0, 2).map(r => [r.floor, r.beam, r.moves]), [[5, 1200, 45], [5, 2000, 60]]);
});

test('issue #131: the two ladders have the same rungs: a change of the one in puzzle-mode.js needs a word about the other', () => {
  assert.deepEqual(bench.RUNGS, require('./puzzle-mode').PUZZLE_LADDER);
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
  const frame = name => bench.native(bench.picture(path.join(FRAMES, `${name}.png`)));
  // b6w1 to b10w1 (issue #132): the GOLD border of the strict shield. Some of its edges are weak at this size. The cells are the ones of the native picture of the same board.
  for (const [name, gaps, cells] of [['b3w2', undefined, '1,1;2,1;3,1;1,2;1,3;1,4'], ['b7w1', undefined, '4,0;4,1;4,2;4,3;4,4'], ['b6w1', 1, '3,2;1,3;2,3;3,3;3,4'], ['b8w1', 3, '0,2;0,3;1,3;2,3;0,4'],
    ['b9w1', 2, '1,2;1,3;2,3;3,3;1,4'], ['b10w1', 2, '3,2;1,3;2,3;3,3;3,4']]) {
    const border = bench.borderOf(frame(name));
    assert.deepEqual([border.state, bench.cellsText(border.cells || []), (border.cells || []).gaps], ['complete', cells, gaps], name);
  }
  const broken = frame('b8w1');
  for (let y = 1590; y < 1620; y++) broken.buf.fill(0, (y * 1080 + 20) * 4, (y * 1080 + 160) * 4);   // the upper edge of the cell 0,2 is gone
  const partial = bench.borderOf(broken);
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

// ---- runes that must stay on the board ---------------------------------------------------------------------------------------------------------------------------------------------------------
// An own judge that follows each rune: ROWS are tokens of a board file. Returns the names (`c,r` of the start cell) of the runes that are on the board after the move and all its batches.
function ownStaying(rows, route) {
  const board = rows.flatMap(r => r.split(' ')).map((token, i) => ({ type: LETTERS.indexOf(token[0]), shield: token.endsWith('+'), from: `${i % W},${Math.floor(i / W)}` }));
  for (let i = 1; i < route.length; i++) { const a = route[i - 1].y * W + route[i - 1].x, b = route[i].y * W + route[i].x; [board[a], board[b]] = [board[b], board[a]]; }
  let combos = 0;
  for (;;) {
    const found = groups(board.map(r => r && r.type));
    if (!found.length) return { left: board.filter(Boolean), combos };
    combos += found.length;
    found.flat().forEach(i => { board[i] = null; });
    for (let x = 0; x < W; x++) { const column = [4, 3, 2, 1, 0].map(y => board[y * W + x]).filter(Boolean); for (let y = 4; y >= 0; y--) board[y * W + x] = column[4 - y] ?? null; }
  }
}
// yz-1217, wave 1, third move of 2026-12-17 (played with --shield-rule=keep_one): five shielded Fire runes, three of them clear
const W1C = {
  rows: ['h g d g w f+', 'l d h l w f+', 'w h l w f+ d', 'g g h w w g', 'f+ f+ w l w g'],
  route: bench.pathOf('5,2 4,2 3,2 2,2 2,3 3,3 3,4 4,4 4,3 5,3 5,4 4,4 3,4 2,4 2,3 2,2 1,2 0,2 0,1 0,0 1,0 1,1 0,1 0,2 0,3 1,3 1,2 1,1 0,1 0,0')
};

test('which runes stay: the count of the shielded runes and the fate of one named rune, against a judge that follows each rune', () => {
  const played = bench.staying(W1C.rows, W1C.route), own = ownStaying(W1C.rows, W1C.route);
  assert.deepEqual([played.shields, played.left, played.first, played.total], [5, 2, 7, 8], 'the log of that move: cleared 3 of 5, first 7, combos 8');
  assert.deepEqual([own.left.filter(r => r.shield).length, own.combos], [2, 8]);
  const there = new Set(own.left.map(r => r.from));
  let gone = 0;
  for (let cell = 0; cell < 30; cell++) { const stays = bench.staying(W1C.rows, W1C.route, cell).stays; assert.equal(stays, there.has(`${cell % 6},${Math.floor(cell / 6)}`), `the rune of ${cell % 6},${Math.floor(cell / 6)}`); if (!stays) gone++; }
  assert(gone >= 18 && gone < 30, 'some clear and some stay');
});

test('the board of a plan log: shields stay, another mark is refused', () => {
  const log = rows => rows.map((r, y) => `[TOS] BOARD_ROW${y}=${r}`).join('\n');
  const plain = Array(5).fill('Water,Fire+,Wood,Light,Dark+,Heart');
  assert.deepEqual(bench.rowsOf(log(plain)), Array(5).fill('w f+ g l d+ h'));
  assert.throws(() => bench.rowsOf(log([...plain.slice(1), 'Water^,Fire,Wood,Light,Dark,Heart'])), /Water\^/);
  assert.throws(() => bench.rowsOf(log(plain.slice(1))), /no board/);
});

test('the ordinary solver with a board that is no file: the rule of the shields holds in its plan, and a refusal is no plan', () => {
  const small = ['--search-ms=0', '--search-states=4000', '--workers=2', '--max-moves=30'];
  const free = bench.ordinary(W1C.rows.map(r => r.replace(/\+/g, '')), small), keep = bench.ordinary(W1C.rows, [...small, '--shield-rule=clear_none']);
  assert(free.plan && keep.plan, `${free.why} ${keep.why}`);
  assert.equal(ownStaying(W1C.rows, keep.plan.route).left.filter(r => r.shield).length, 5, 'clear_none: all five are still there');
  assert.equal(ownStaying(W1C.rows, free.plan.route).combos, free.plan.total);
  assert.match(keep.rule, /^cleared 0 of 5 .* clear_none ok/);
  const refused = bench.ordinary(W1C.rows, [...small, '--shield-rule=keep:9']);
  assert.equal(refused.plan, null);
  assert.match(refused.why, /^ABORT=shield-rule-keep-impossible/);
  assert(!fs.existsSync('bench-board') && !fs.existsSync(path.join(__dirname, 'bench-board')));
});

// ---- the command line ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
test('the options: what is not known is refused', () => {
  const o = bench.options(['--board', 'b1w3,w9', '--seconds', '2,8', '--us', '25', '--beams', 'S/T,M4', '--part', '1/4', '--type', 'any', '--json']);
  assert.deepEqual([o.board, o.seconds, o.us, o.passes, o.part, o.type, o.json, o.limit], [['b1w3', 'w9'], [2, 8], 25, [['S'], ['T', 'M4']], [1, 4], 'any', true, 120]);
  for (const bad of [['--us'], ['--us', '0'], ['--us', '1e3'], ['--type', 'x'], ['--type', 'wf'], ['--beams', 'X'], ['--beams', 'T,T'], ['--beams', 'T/'], ['--beams', 'M'], ['--beams', 'M4x'], ['--part', '4/4'], ['--seconds', '2,'], ['--file', 'x'], ['--board', '--json'], ['--limit', '201']]) {
    assert.throws(() => bench.options(bad), Error, bad.join(' '));
  }
});

test('the output: a table on one side, the same results as JSON lines on the other', () => {
  const table = [], data = [];
  const row = bench.printer(true, text => table.push(text), text => data.push(text));
  row.head('a', 'b', 'c');
  row('x', null);
  row.data({ x: 1 });
  row.note('words');
  assert.deepEqual([table, data], [['| a | b | c |', '| --- | --- | --- |', '| x |  |  |', '\nwords'], ['{"x":1}']]);
  bench.printer(false, () => {}, text => data.push(text)).data({ x: 2 });
  assert.equal(data.length, 1);
});

test('the bench writes no file and reaches no device: its text has no such call', () => {
  const text = fs.readFileSync(path.join(__dirname, 'bench-shape.js'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  assert(!/writeFile|appendFile|createWriteStream|openSync|mkdir|rmSync|unlink|rename|copyFile|\badb\b|createServer|\.connect\(|https?:/.test(text));
  assert.deepEqual([...text.matchAll(/spawnSync\(([^,]+),/g)].map(m => m[1]).sort(), ["'git'", 'process.execPath', 'process.execPath', 'process.execPath']);
  assert.equal([...text.matchAll(/'--dry'/g)].length, 4, 'each start of the solver or of the reader is dry');
  assert(!/8765/.test(text));
});

test('the recorded boards: each recorded shape plan, played again, makes its shape (needs the recordings of the main folder)', () => {
  const shots = process.env.TOS_SHOTS || '';
  const missing = bench.BOARDS.flatMap(b => [b.frame, b.picture, b.plan, b.rows].filter(Boolean).map(f => path.join(shots, b.dir, f))).filter(f => !shots || !fs.existsSync(f));
  if (missing.length) return `the recordings are not here (${missing.length} files)`;   // (issue #131: a test that returns a text is skipped, and the last line counts it)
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
  let failed = 0, skipped = 0;
  for (const { name, fn } of tests) {
    try { const why = await fn(); if (why) skipped++; console.log(why ? `SKIP ${name}: ${why}` : `PASS ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error && error.stack || error}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} FAILED` : `${tests.length - skipped} tests of the shape bench passed, ${skipped} skipped`);
  process.exitCode = failed ? 1 : 0;
})();
