'use strict';
// Work order 131 (issue #5): the touch-conversion rule of the forced team P2 (phone/convert-start.js) and its planner (`autospin.js --convert start:10`).
// The recorded moves are a typed fixture (phone/fixtures/convert-start/recorded.json; replay131.py reads the same boards from the recordings with the real
// reader and compares, when the recordings are on the machine). No test here needs a recording, a clock or a device. Work is bounded by counts.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { Board, BoardSimulator } = require('../algorithm.js');
const C = require('./convert-start.js');

const W = 6, H = 5;
const recorded = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'convert-start', 'recorded.json'), 'utf8'));
const settledMoves = recorded.moves.filter(m => m.after);
const move = name => recorded.moves.find(m => m.name === name);
const SCRATCH = fs.mkdtempSync(path.join(os.tmpdir(), 'scratch-convert-'));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js is removed by the runner */ } });
let boardNumber = 0;
const boardFile = rows => { const file = path.join(SCRATCH, `b${boardNumber++}.board`); fs.writeFileSync(file, rows.join('\n') + '\n'); return file; };
const plain = rows => rows.map(r => r.replace(/[*e]/g, ''));
const autospin = (...args) => spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), ...args], { encoding: 'utf8' });
const plan = (rows, ...extra) => autospin('--board', boardFile(rows), '--dry', '--raw-board-log', '--convert', 'start:10', '--convert-link', 'usb', ...extra);
function prng(seed) { let s = seed; return () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; }; }

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

test('table: the rule gives the recorded settled board, all 30 cells, on the four USB moves and on two of the three Wi-Fi moves', () => {
  const rows = settledMoves.map(m => ({ m, r: C.replayRecorded(m, 'rule') }));
  for (const { m, r } of rows) assert.equal(r.reproduced ? 'reproduced' : 'not-reproduced', m.expect, m.name);
  const usb = rows.filter(x => x.m.link === 'usb');
  assert.equal(usb.length, 4);
  for (const { m, r } of usb) {
    assert.equal(m.drag_exit, 0, m.name);
    assert(r.reproduced && r.extras.length <= 1, `${m.name}: at most one rune that fell in and dissolved (${r.extras && r.extras.length})`);
  }
  assert.deepEqual(rows.filter(x => x.r.reproduced).map(x => x.m.name), ['preset-run/s2/t1', 'preset-run/s2/c1', 'preset-run/s2/c2', 'preset-run/s2/c3', 'sun-play/a1', 'sun-play/c2']);
  assert.equal(C.replayRecorded(move('sun-play/c2'), 'rule').extras.length, 3, 'the weak row: three runes that fell in and dissolved');
  assert.equal(C.replayRecorded(move('sun-play/c2'), 'rule', 2).reproduced, false, 'and not with two');
  assert.deepEqual(recorded.moves.filter(m => !m.after).map(m => m.name), ['preset-run/s2/h1', 'sun-play/c3'], 'two moves ended the wave: no settled board');
});

test('issue #114: a settled board proves the first ten moves, not the whole route: a corner that is cut after move 10 can give the same board', () => {
  const cut = name => { const m = move(name), moves = m.path.split(' ').length - 1; return Array.from({ length: moves - 1 }, (_, i) => i + 1).filter(i => C.replayRecorded(m, 'rule', 1, i).reproduced); };
  assert.deepEqual(['t1', 'c1', 'c2', 'c3'].map(n => cut(`preset-run/s2/${n}`)), [[15, 24, 25, 26, 27, 32, 35, 38], [13], [], []]);
  assert.deepEqual(cut('sun-play/a1'), [12, 17, 18, 19, 20, 24, 29, 30]);
});

test('negative: a conversion that the model cannot reproduce (the recorded Wi-Fi move sun-play c1) is reported as NOT reproduced, with the one reading that would fit', () => {
  const m = move('sun-play/c1');
  assert.equal(m.link, 'wifi'); assert.equal(m.drag_exit, 3);
  const r = C.replayRecorded(m, 'rule');
  assert.equal(r.reproduced, false);
  assert.deepEqual(r.kept, [19, 21], 'the model keeps 21 runes, 19 are where the recording has them: one column differs');
  for (const name of Object.keys(C.MODELS)) assert.equal(C.replayRecorded(m, name, 2).reproduced, false, `no reading of the rule gives this board with the planned route (${name})`);
  // the route with ONE cell not touched: only the corner 3,0 of move 11 (a move after the ten converting moves) gives the recorded board, with no rune that fell in and dissolved
  const moves = m.path.split(' ').length - 1, hits = [];
  for (let i = 1; i < moves; i++) { const q = C.replayRecorded(m, 'rule', 1, i); if (q.reproduced) hits.push({ move: i, cell: m.path.split(' ')[i], fell: q.extras.length }); }
  assert.deepEqual(hits, [{ move: 11, cell: '3,0', fell: 0 }]);
  assert.deepEqual(m.reproduced_when_one_cell_is_not_touched, hits, 'the fixture holds the same answer (replay131.py --corners)');
  for (const name of ['distinct', 'held_counts', 'eleven', 'none']) assert.equal(C.replayRecorded(m, name, 1, 11).reproduced, false, `and only the rule fits that route (${name})`);
});

test('negative: one changed cell of a recorded board is not explained away by runes that fall in', () => {
  const m = move('preset-run/s2/c2');
  assert.equal(C.replayRecorded(m, 'rule').reproduced, true);
  const flip = (row, col, token) => { const after = m.after.map(r => r.split(' ')); after[row][col] = token; return { ...m, after: after.map(r => r.join(' ')) }; };
  assert.equal(m.after[4].split(' ')[2], 'h*');
  assert.equal(C.replayRecorded(flip(4, 2, 'h'), 'rule').reproduced, false, 'a touched rune without its badge');
  assert.equal(C.replayRecorded(flip(4, 2, 'd*'), 'rule').reproduced, false, 'a rune of move 11 that would have been converted');
  assert.equal(C.replayRecorded(flip(3, 0, 'g'), 'rule').reproduced, false, 'an old badge that is gone');
  assert.equal(C.replayRecorded(flip(0, 0, 'f*'), 'rule').reproduced, false, 'a badge on a rune that the finger never entered');
});

test('the other readings of the rule fail on recorded USB moves: only "moves 1 to 10, counted by move, start rune not counted" gives all four', () => {
  // Here with up to 2 runes that fell in and dissolved (bounded work); the table with up to 3 is `node phone/convert-start.js --replay-recorded --models`: the same rows fail.
  const usb = settledMoves.filter(m => m.link === 'usb');
  const failed = name => usb.filter(m => !C.replayRecorded(m, name, 2).reproduced).map(m => m.name.split('/').pop());
  assert.deepEqual(failed('rule'), []);
  assert.deepEqual(failed('none'), ['t1', 'c1', 'c2', 'c3'], 'no conversion: the ordinary solver model fails on every move');
  assert.deepEqual(failed('held_counts'), ['t1', 'c1', 'c3'], 'the start rune as the first of the ten');
  assert.deepEqual(failed('distinct'), ['c2'], 'ten different runes: the move that enters converted runes again in its first ten moves');
  assert.deepEqual(failed('eleven'), ['t1', 'c1', 'c2', 'c3']);
  assert.deepEqual(failed('all'), ['t1', 'c1', 'c2', 'c3']);
  // the badge of the start rune is NOT decided: with the badge the move c1 needs three runes that fell in and dissolved, without it one
  assert.deepEqual(failed('held_badged'), ['c1']);
  assert.deepEqual([C.replayRecorded(move('preset-run/s2/c1'), 'rule').extras.length, C.replayRecorded(move('preset-run/s2/c1'), 'held_badged', 3).extras.length], [1, 3]);
});

test('the start colours that the planner accepts are the start colours of the recorded moves that the rule reproduces, and of no other move', () => {
  const starts = new Set();
  for (const m of recorded.moves) {
    const start = C.parsePath(m.path)[0], type = C.parseTokens(m.before)[start.y * W + start.x].t;
    if (m.expect === 'reproduced' || m.name === recorded.video.move) starts.add(type);
  }
  assert.deepEqual([...starts].sort(), [...C.RULE.provenStartTypes].sort());
  assert.deepEqual(C.RULE.provenStartTypes.map(t => C.NAMES[t]), ['Wood', 'Light', 'Dark']);
  assert.equal(C.RULE.count, 10);
});

test('the screen recording of h1: the runes of the route turn Dark with the badge one after the other while the finger moves (the reader on single frames)', () => {
  const m = move(recorded.video.move), route = C.parsePath(m.path), before = C.parseTokens(m.before);
  assert.equal(route.length - 1, 10, 'exactly ten moves');
  const token = c => 'wfgldh'[c.t] + (c.look === 'badge' ? '*' : c.look === 'enhanced' ? 'e' : '');
  assert.equal(recorded.video.states[0].route, route.map(p => token(before[p.y * W + p.x])).join(' '), 'the first frame is the board before the move');
  let last = 0;
  for (const state of recorded.video.states) {
    const tokens = state.route.split(' ');
    const k = tokens.lastIndexOf('d*') + 1;
    assert(tokens.slice(0, k).every(t => t === 'd*' || t === '?'), `frame ${state.frame}: the cells before the last converted rune are converted or covered: ${state.route}`);
    assert(k >= last, `frame ${state.frame}: the converted part of the route never shrinks`);
    last = k;
    // the model after k - 1 moves: route cells 0 to k - 2 hold converted runes (start colour, touched), the held rune is on cell k - 1
    if (k >= 2) {
      const partial = C.replayRoute(before.map(c => c.t), route.slice(0, k));
      for (let i = 0; i < k - 1; i++) {
        const at = route[i].y * W + route[i].x;
        assert.equal(partial.after[at], 4, 'Dark');
        assert(partial.touchedCells.includes(at) && partial.convertedCells.includes(at));
      }
    }
  }
  assert(last >= 8, `the last frame before the runes dissolve shows 8 or more of the 11 route cells as Dark with the badge (${last})`);
});

test('replayRoute: counted by move, the start rune keeps its colour, move 11 converts nothing, a diagonal is refused', () => {
  const rows = ['d w f g l h', 'w f g l h d', 'f g l h d w', 'g l h d w f', 'l h d w f g'];
  const types = rows.flatMap(r => r.split(' ').map(c => 'wfgldh'.indexOf(c)));
  const P = text => C.parsePath(text);
  // a straight snake of 12 moves from 0,0: the first ten entered runes become Dark, the eleventh and twelfth keep their colour
  const snake = P('0,0 1,0 2,0 3,0 4,0 5,0 5,1 4,1 3,1 2,1 1,1 0,1 0,2');
  const r = C.replayRoute(types, snake);
  assert.equal(r.startType, 4); assert.equal(r.moves, 12); assert.equal(r.convertingMoves, 10);
  for (let i = 0; i < 10; i++) assert.equal(r.after[snake[i].y * W + snake[i].x], 4, `route cell ${i} holds a converted rune`);
  assert.equal(r.after[snake[10].y * W + snake[10].x], types[snake[11].y * W + snake[11].x], 'the rune of move 11 keeps its colour (it moved one cell back)');
  assert.equal(r.after[snake[11].y * W + snake[11].x], types[snake[12].y * W + snake[12].x], 'the rune of move 12 too');
  assert.equal(r.after[snake[12].y * W + snake[12].x], 4, 'the start rune is on the last cell, with its own colour');
  assert.equal(r.heldCell, 12);
  assert.equal(r.convertedCells.length, 10); assert.equal(r.touchedCells.length, 12);
  assert(!r.touchedCells.includes(r.heldCell), 'the start rune is not a touched rune');
  // counted by MOVE: a route that goes back and forth enters converted runes again; those moves use up the count
  const back = P('0,0 1,0 0,0 1,0 0,0 1,0 0,0 1,0 0,0 1,0 0,0 0,1 0,2');
  const b = C.replayRoute(types, back);
  assert.equal(b.convertedCells.length, 1, 'ten moves entered the same rune: one converted rune');
  assert.deepEqual(b.reentries, [2, 3, 4, 5, 6, 7, 8, 9, 10], 'moves 2 to 10 enter the rune that move 1 turned');
  assert.deepEqual(r.reentries, [], 'the snake enters no rune twice');
  assert.equal(b.after[0 * W + 1], 4);
  assert.equal(b.after[0], types[W], 'move 11 (0,1) is not converted: the Water rune of 0,1 sits on 0,0 with its colour');
  assert.equal(C.replayRoute(types, P('0,0 1,0 2,0')).convertedCells.length, 2, 'a short route converts what it enters');
  assert.throws(() => C.replayRoute(types, P('0,0 1,1')), /not one orthogonal step/);
  assert.throws(() => C.replayRoute(types, P('0,0 2,0')), /not one orthogonal step/);
  assert.throws(() => C.replayRoute(types, P('0,0')), /at least one move/);
  assert.throws(() => C.replayRoute(types.slice(1), snake), /30 plain runes/);
});

test('the own cascade (runs of three, connected groups, gravity, no skyfall) counts what the simulator of the solver counts, on 300 random boards', () => {
  const rnd = prng(131);
  for (let n = 0; n < 300; n++) {
    const colours = 3 + (n % 4);
    const types = Array.from({ length: 30 }, () => Math.floor(rnd() * colours));
    const board = new Board(W, H);
    board.fromArray(Array.from({ length: H }, (_, y) => types.slice(y * W, y * W + W)));
    const sim = BoardSimulator.resolve(board, {});
    const own = C.cascade(types);
    assert.deepEqual([own.firstRunes, own.firstGroups, own.totalGroups, own.batches], [sim.firstRunes, sim.firstCombos, sim.totalCombos, sim.chains], `board ${n}`);
  }
});

test('the planner on the nine recorded boards: a start on Wood, Light or Dark, ten or more runes in the first batch, and the printed board is the replay of the printed route', () => {
  for (const m of recorded.moves) {
    const rows = plain(m.before);
    const done = plan(rows, '--max-moves', '30');
    assert.equal(done.status, 0, done.stdout + done.stderr);
    const text = done.stdout;
    assert.match(text, /\[TOS\] DRY_RUN=1 \(no touch sent\)/, m.name + '\n' + text);
    assert.doesNotMatch(text, /ABORT=/);
    const route = C.parsePath(/\[TOS\] PATH=([0-9, ]+)/.exec(text)[1]);
    const types = rows.flatMap(r => r.split(' ').map(c => 'wfgldh'.indexOf(c)));
    const startType = types[route[0].y * W + route[0].x];
    assert(C.RULE.provenStartTypes.includes(startType), `${m.name}: start on ${C.NAMES[startType]}`);
    assert(route.length - 1 <= 30);
    // an own replay in this file: swaps and the first ten conversions, then the simulator of the solver (another implementation than the planner's own cascade)
    const flat = types.slice(), rune = types.map((_, i) => i), entered = [];
    for (let i = 1; i < route.length; i++) {
      const a = route[i - 1].y * W + route[i - 1].x, b = route[i].y * W + route[i].x;
      assert.equal(Math.abs(route[i].x - route[i - 1].x) + Math.abs(route[i].y - route[i - 1].y), 1);
      if (i <= 10) flat[b] = startType;
      entered.push(rune[b]);
      [flat[a], flat[b]] = [flat[b], flat[a]];
      [rune[a], rune[b]] = [rune[b], rune[a]];
    }
    const printed = [0, 1, 2, 3, 4].flatMap(y => new RegExp(`\\[TOS\\] BOARD_AFTER_ROW${y}=(.*)`).exec(text)[1].split(',').map(name => C.NAMES.indexOf(name)));
    assert.deepEqual(printed, flat, `${m.name}: BOARD_AFTER is the replay of PATH`);
    const board = new Board(W, H);
    board.fromArray(Array.from({ length: H }, (_, y) => flat.slice(y * W, y * W + W)));
    const sim = BoardSimulator.resolve(board, {});
    assert(sim.firstRunes >= 10, `${m.name}: ${sim.firstRunes} runes in the first batch`);
    const solve = /\[TOS\] SOLVE ms=\d+ engine=(\S+) start=(\d),(\d) moves=(\d+) first=(\d+) firstAttr=(\d+) firstRunes=(\d+) combos=(\d+) chains=(\d+) weight=(-?\d+)/.exec(text);
    assert(solve, text);
    assert.deepEqual([+solve[4], +solve[5], +solve[7], +solve[8]], [route.length - 1, sim.firstCombos, sim.firstRunes, sim.totalCombos], m.name);
    assert.match(text, new RegExp(`\\[TOS\\] CONVERT_START=${C.NAMES[startType]} at ${route[0].x},${route[0].y} `));
    assert.match(text, /\[TOS\] CONVERT_BONUS=first batch \d+ runes: 10 or more .*TEXT ONLY/);
    const again = entered.slice(0, 10).map((id, i, all) => (all.indexOf(id) < i ? i + 1 : 0)).filter(Boolean);
    assert.match(text, again.length ? new RegExp(`\\[TOS\\] CONVERT_REENTRY=moves ${again.join(',')} enter a rune`) : /\[TOS\] CONVERT_REENTRY=none /, `${m.name}: the re-entries of the first ten moves are named`);
    assert.match(text, /\[TOS\] CONVERT_RESULT=start \w+ moves=\d+ converting=10 first_runes=\d+ first_groups=\d+ combos=\d+ replay ok/);
    const converted = /\[TOS\] CONVERT_CONVERTED=([0-9, ]+) /.exec(text)[1].trim().split(' ');
    for (const c of converted) { const [x, y] = c.split(',').map(Number); assert.equal(flat[y * W + x], startType, `${m.name}: converted cell ${c} has the start colour`); }
    assert.equal(converted.length, new Set(entered.slice(0, 10)).size, `${m.name}: one converted cell for every rune that the first ten moves entered`);
  }
});

test('the same board and options give the same plan; --start and --end pin the route; --first-runes changes the target', () => {
  const rows = plain(move('preset-run/s2/c2').before);
  const a = plan(rows, '--max-moves', '25'), b = plan(rows, '--max-moves', '25');
  const strip = text => text.replace(/ms=\d+/g, 'ms=').replace(/\d+ ms is information only/g, '');
  assert.equal(strip(a.stdout), strip(b.stdout));
  assert.match(a.stdout, /\[TOS\] MAX_MOVES=25 /);
  assert(+/moves=(\d+) first=/.exec(a.stdout)[1] <= 25);
  // 3,4 is the Dark rune that the recorded move c2 started on; 5,0 is a Light rune
  const pinned = plan(rows, '--start', '3,4', '--end', '0,0');
  assert.match(pinned.stdout, /\[TOS\] PIN=start:3,4 end:0,0/);
  const route = /\[TOS\] PATH=([0-9, ]+)/.exec(pinned.stdout)[1].trim().split(' ');
  assert.equal(route[0], '3,4'); assert.equal(route[route.length - 1], '0,0');
  assert.match(pinned.stdout, /\[TOS\] CONVERT_START=Dark at 3,4 \(the start rune ends on 0,0/);
  const more = plan(rows, '--first-runes', '12+');
  assert.match(more.stdout, /\[TOS\] CONVERT_TARGET=first-runes>=12/);
  assert(+/firstRunes=(\d+)/.exec(more.stdout)[1] >= 12, more.stdout);
});

test('cannot, each with its own reason and no plan: what the recordings do not cover', () => {
  const rows = plain(move('preset-run/s2/c2').before);   // f g w l d l / g h d g w f / w h h l w d / g l w f l w / f h f d g f
  const refuses = (done, pattern) => { assert.match(done.stdout, pattern, done.stdout + done.stderr); assert.doesNotMatch(done.stdout, /DRY_RUN|\[TOS\] PATH=|SOLVE /, 'no plan'); assert.match(done.stdout, /\(no touch sent\)/); };
  const base = file => ['--board', file, '--dry', '--raw-board-log'];
  const file = boardFile(rows);
  assert.match(autospin(...base(file), '--convert', 'start:10', '--search-ms=0', '--search-states=60000').stdout, /CONVERT_RESULT=start:10 .* ok\r?\n/);   // work order 173: without the link it is an option of the ordinary solver
  refuses(autospin(...base(file), '--convert', 'start:10', '--convert-link', 'wifi'), /ABORT=convert-link cannot plan for --convert-link wifi: one of the three recorded Wi-Fi moves \(sun-play c1, drag exit 3\) does not give the board of the model/);
  refuses(autospin(...base(file), '--convert=start:5', '--convert-link=usb'), /ABORT=convert-start-count cannot plan a conversion of the first 5 touched runes: only 10 \(team P2\) was recorded/);
  refuses(autospin(...base(file), '--convert', 'start:max', '--convert-link', 'usb'), /ABORT=convert-start-count use --convert start:10/);
  refuses(plan(rows, '--start', '2,0'), /ABORT=convert-start-type cannot plan a start on Water \(2,0\): the recorded start colours are Wood, Light, Dark/);
  refuses(plan(rows, '--start', '0,0'), /ABORT=convert-start-type cannot plan a start on Fire \(0,0\)/);
  refuses(plan(rows, '--start', '1,1'), /ABORT=convert-start-type cannot plan a start on Heart \(1,1\)/);
  refuses(plan(['w f h w f h', 'f h w f h w', 'h w f h w f', 'w f h w f h', 'f h w f h w']), /ABORT=convert-start-type cannot plan: the board has no Wood, Light, Dark rune to start on/);
  for (const [token, label] of [['d#', 'Dark#'], ['d+', 'Dark\\+'], ['d^', 'Dark\\^'], ['d!', 'Dark\\(flag\\)'], ['ds', 'Dark\\(flag\\)'], ['d*', 'Dark\\*']]) {
    const marked = rows.slice(); marked[0] = `f g w l ${token} l`;
    refuses(plan(marked), new RegExp(`ABORT=convert-start-cell cannot plan: 4,0:${label}\\S* is not a plain rune, and no recording shows what a touch converts there`));
  }
  for (const extra of [['--first-combos=5+'], ['--rearrange'], ['--clear-all', 'heart'], ['--touch-route'], ['--combo-policy=auto'], ['--beam', '800'], ['--legacy-live'], ['--convert-link', 'usb']]) {
    refuses(plan(rows, ...extra), /ABORT=convert-start-combined \S+( \(given twice\))? cannot be combined with --convert start:N; accepted: --dry --raw-board-log --convert --convert-link --board --max-moves --search-states --first-runes --start --end/);
  }
  refuses(autospin('--board', file, '--convert', 'start:10', '--convert-link', 'usb'), /ABORT=convert-start-dry /);
  refuses(autospin('--dry', '--convert', 'start:10', '--convert-link', 'usb'), /ABORT=convert-start-board /);
  refuses(autospin('--turn-frame', '--dry', '--convert=start:10', '--convert-link=usb'), /ABORT=convert-start-combined --turn-frame /);
  // a target that no route meets: the ladder runs inside the work budget and ends with its own reason, never with a weaker plan
  const none = plan(rows, '--max-moves', '4');
  refuses(none, /ABORT=first-runes cannot plan: no route of at most 4 moves with at least 10 runes in the first batch was found/);
  assert.match(none.stdout, /\[TOS\] NOT_FOUND after ladder to beam=\d+ maxPath=4 \(all rungs ran; not a proof that no route exists\)/);
  const exact = plan(rows, '--first-runes', '30');
  refuses(exact, /ABORT=first-runes cannot plan: no route of at most 30 moves with exactly 30 runes in the first batch was found/);
  const small = plan(rows, '--search-states', '5');
  assert.match(small.stdout, /\[TOS\] CONVERT_WORK states=\d+ of 5 rungs=1 stopped_by=states/, small.stdout);
});

test('issue #114: a plan in which one of the first ten moves enters a turned rune again is taken only when there is no other', () => {
  // Three random boards on which the planner of before took such a plan (the reading "counted by move" rests on one recorded move).
  let again = 0;
  for (const rows of [['f f h h w h', 'f l g l f d', 'l h l l d w', 'h g d l d l', 'w d g f g f'], ['f g f f g d', 'l f g d d g', 'g f l w f d', 'h l d w h w', 'd f f h f h'], ['f f d w g d', 'f d l h g d', 'l d h f w g', 'f g g w h d', 'g h g d d w']]) {
    const { stdout } = plan(rows, '--max-moves', '30');
    assert.match(stdout, /\[TOS\] CONVERT_REENTRY=none /, stdout);
    again += /\[TOS\] ESCALATE beam=200 maxPath=30 start=\w+ no_reentry=on result=met /.test(stdout);
    const route = C.parsePath(/\[TOS\] PATH=([0-9, ]+)/.exec(stdout)[1]).slice(0, 11).map(p => `${p.x},${p.y}`);
    assert.equal(new Set(route).size, 11, 'the first ten moves enter ten other cells');
    assert(+/firstRunes=(\d+)/.exec(stdout)[1] >= 10);
  }
  assert.equal(again, 1, 'on the last one no start colour has another plan, and the rung is searched a second time');
  // when the second search gives nothing, the plan stays, and the line names its moves
  const { DoraSolver } = require('../algorithm.js'), real = DoraSolver.prototype.solve, log = console.log, lines = [];
  const rows = ['f f d w g d', 'f d l h g d', 'l d h f w g', 'f g g w h d', 'g h g d d w'];
  DoraSolver.prototype.solve = function () { const sol = real.call(this); return this.fireRoute > 0 ? { ...sol, moves: [] } : sol; };
  console.log = (...a) => lines.push(a.join(' '));
  let result;
  try { result = C.run(['--board', 'typed', '--dry', '--convert', 'start:10', '--convert-link', 'usb', '--search-states', '60000'], { readBoard: () => rows.map(r => r.split(' ').map(c => ({ type: 'wfgldh'.indexOf(c), flags: 0 }))), cellLabel: c => C.NAMES[c.type], logBoard: () => {} }); }
  finally { console.log = log; DoraSolver.prototype.solve = real; }
  assert(result && result.model.reentries.length > 0, lines.join('\n'));
  assert(lines.some(l => l.startsWith(`[TOS] CONVERT_REENTRY=moves ${result.model.reentries.join(',')} enter a rune`)));
});

test('issue #114: the marks of a real board: `b` plays as its colour, the route never enters a rune with `e`', () => {
  const m = move('preset-run/s2/c3'), rows = m.before.map(r => r.replace(/\*/g, 'b'));   // in a board file `*` is a thorn, so the badge has the letter b
  assert.match(rows[0], /^f d de /);
  const { stdout } = plan(rows, '--max-moves', '30');
  assert.match(stdout, /\[TOS\] CONVERT_UNTOUCHED=2,0 /, stdout);
  assert.match(stdout, /\[TOS\] DRY_RUN=1/);
  const cells = /\[TOS\] PATH=([0-9, ]+)/.exec(stdout)[1].trim().split(' ');
  assert(!cells.includes('2,0'), 'no recording shows a touch on such a rune');
  // the badges after the drag, by a replay of its own: the runes that had one, and every rune that the finger entered
  const badge = rows.flatMap(r => r.split(' ').map(t => t.endsWith('b'))), at = c => +c[2] * W + +c[0];
  for (let i = 1; i < cells.length; i++) { const a = at(cells[i - 1]), b = at(cells[i]); badge[b] = true; [badge[a], badge[b]] = [badge[b], badge[a]]; }
  assert.equal(/\[TOS\] CONVERT_BADGES=([0-9, ]+) \(/.exec(stdout)[1], badge.map((yes, i) => (yes ? `${i % W},${Math.floor(i / W)}` : '')).filter(Boolean).join(' '));
  const same = plan(rows.map(r => r.replace('de', 'd')), '--start', '2,0'), refused = plan(rows, '--start', '2,0');
  assert.match(same.stdout, /DRY_RUN=1/);
  assert.match(refused.stdout, /ABORT=convert-start-cell cannot plan: --start is an enhanced rune without the race badge/);
  assert.doesNotMatch(plan(plain(m.before)).stdout, /CONVERT_BADGES|CONVERT_UNTOUCHED/, 'a board without marks has no such line');
  // another mode takes the letter b as the plain colour
  assert.match(autospin('--board', boardFile(rows.map(r => r.replace('de', 'd'))), '--dry', '--raw-board-log', '--workers', '1', '--search-ms=0').stdout, /BOARD_ROW1=Wood,Wood,Fire,Fire,Light,Fire\n[\s\S]*DRY_RUN=1/);
});

test('the replay gate: a solver answer that is not the replay of its own route is refused (ABORT=convert-replay) and never printed as a plan', () => {
  // The planner in this process, with the solver's answer changed on its way back (the solver itself is not changed: DoraSolver.prototype.solve is wrapped and restored).
  const { DoraSolver } = require('../algorithm.js');
  const rows = plain(move('preset-run/s2/c2').before);
  const io = { readBoard: () => rows.map(r => r.split(' ').map(c => ({ type: 'wfgldh'.indexOf(c), flags: 0 }))), cellLabel: c => C.NAMES[c.type], logBoard: () => {} };
  const real = DoraSolver.prototype.solve;
  const runWith = tamper => {
    const lines = [], log = console.log;
    DoraSolver.prototype.solve = function () { return tamper(real.call(this)); };
    console.log = (...a) => lines.push(a.join(' '));
    try { return { result: C.run(['--board', 'typed', '--dry', '--convert', 'start:10', '--convert-link', 'usb', '--max-moves', '20'], io), text: lines.join('\n') }; }
    finally { console.log = log; DoraSolver.prototype.solve = real; }
  };
  const control = runWith(s => s);
  assert(control.result && /\[TOS\] DRY_RUN=1/.test(control.text), control.text);
  const refused = (tamper, pattern) => {
    const { result, text } = runWith(tamper);
    assert.equal(result, null);
    assert.match(text, pattern, text);
    assert.doesNotMatch(text, /DRY_RUN|\[TOS\] PATH=|\[TOS\] SOLVE /, 'no plan line');
  };
  // one cell of the solver board is another colour than the route gives
  refused(s => { s.board.set(0, 0, (s.board.get(0, 0) + 1) % 6); return s; }, /ABORT=convert-replay the plan failed its own replay: the board after the drag differs from the solver board/);
  // the solver claims one rune more in the first batch than its board has
  refused(s => ({ ...s, firstRunes: s.firstRunes + 1 }), /ABORT=convert-replay .*the counts of the plan differ from the replay/);
  // the route lost its last move: the board is not the board of that route
  refused(s => ({ ...s, path: s.path.slice(0, -1), moves: s.moves.slice(0, -1) }), /ABORT=convert-replay .*the board after the drag differs from the solver board/);
  // the route starts one cell away, on a rune of another colour: the start colour is not the planned one
  refused(s => {
    const first = s.path[0], second = s.path[1];
    const other = [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([dx, dy]) => ({ x: second.x + dx, y: second.y + dy }))
      .find(p => p.x >= 0 && p.x < 6 && p.y >= 0 && p.y < 5 && (p.x !== first.x || p.y !== first.y) && rows[p.y].split(' ')[p.x] !== rows[first.y].split(' ')[first.x]);
    return other ? { ...s, path: [other, ...s.path.slice(1)] } : { ...s, firstRunes: s.firstRunes + 1 };
  }, /ABORT=convert-replay /);
  assert.equal(DoraSolver.prototype.solve, real, 'the solver is restored');
});

test('the ordinary --convert TYPE:N is not this mode', () => {
  assert.equal(C.requested(['--board', 'b', '--convert', 'start:10', '--convert-link', 'usb']), true);
  assert.equal(C.requested(['--convert=start:10', '--convert-link=wifi']), true);
  assert.equal(C.requested(['--convert=START:10', '--convert-link=usb']), true);
  assert.equal(C.requested(['--convert=start:10']), false);   // work order 173: this planner is the one of team P2, and only with the link. Else the ordinary solver takes the option (phone/turn-runes.js)
  assert.equal(C.requested(['--convert', 'wood:5', '--convert-link', 'usb']), false);
  assert.equal(C.requested(['--convert', 'wood:5']), false);
  assert.equal(C.requested(['--convert=dark:max', '--start', '1,1']), false);
  assert.equal(C.requested(['--start', '1,1', '--first-combos=5+']), false);
  const done = autospin('--board', boardFile(plain(move('preset-run/s2/c2').before)), '--dry', '--raw-board-log', '--convert', 'dark:10', '--workers', '1', '--search-ms=0');
  assert.match(done.stdout, /\[TOS\] CONVERT_TARGET=Dark count=10 \(first N runes touched while dragging, excluding the picked-up rune\)/);
  assert.doesNotMatch(done.stdout, /CONVERT_RULE|CONVERT_RESULT/);
  assert.match(done.stdout, /\[TOS\] DRY_RUN=1/);
});

let failed = 0;
for (const { name, fn } of tests) {
  const t0 = Date.now();
  try { fn(); console.log(`ok   ${name}${process.env.TEST_TIMES ? ` (${Date.now() - t0} ms)` : ''}`); } catch (error) { failed++; console.log(`FAIL ${name}\n     ${error && error.stack ? error.stack.split('\n').slice(0, 5).join('\n     ') : error}`); }
}
console.log(failed ? `FAIL ${failed} of ${tests.length}` : `PASS ${tests.length}`);
process.exitCode = failed ? 1 : 0;
