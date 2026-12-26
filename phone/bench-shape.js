'use strict';
/*
Work order 152 (issue #129, PZ-0 of the puzzle-cells design): what the shape search does on the recorded boards. A measurement, no product code: no tool, no service and no solver file calls it.
It reads recordings and prints rows. It writes no file, it starts no adb, and it opens no port. Since work order 163 table 1 is the search of the product (phone/shape-mode.js, --shape-cells).

  node phone/bench-shape.js boards [--board A,B]                  the boards: the runes of each type, the shape, and the recorded plan played again
  node phone/bench-shape.js new    [--board A,B] [--type T]       table 1: the shape first, then more combos (search of shape-mode.js), for Any and for each type that has enough runes
  node phone/bench-shape.js old    [--board A,B] [--type T]       table 2: the order of today (puzzle-mode.js: the ladder that steps down) on the same number of states
  node phone/bench-shape.js floors [--board A,B] [--type T]       each floor alone with each beam: the raw numbers behind table 1
  node phone/bench-shape.js border [--board A,B | --sweep DIR]    table 3: the border reader on the native picture and on the frame of the recorder size
  node phone/bench-shape.js cells  [--board A,B | --sweep DIR]    table 4: what the cell reader says about the 30 cells (autospin.js --turn-frame --outline-ignored)
  node phone/bench-shape.js keep   [--board A,B] [--states N,M]   table 5: the glass-shield rules of the ordinary solver on boards with shielded runes (keep_one, keep:3, clear_none against no rule)
  node phone/bench-shape.js named  [--board A,B] [--states N]     table 6: one plain rune that must stay on the board: what the options of today do with it
  node phone/bench-shape.js mode   [--board A,B] [--type T]       table 7 (work order 163): the frame of each board through the frame mode of the tools (autospin.js --spin-frame --dry). Without --type: as the
                                                                  tools start it today, with no word about the shape. With --type T: with --shape-cells=CELLS:T (T: a, w, f, g, l, d, h, or `wants`)
  node phone/bench-shape.js rate                                  how long one state takes on this machine now
Options: --seconds 2,8 (the budgets), --us 10 (how many microseconds one state stands for), --limit 120 (route limit in cells), --beams M4/T,S (the beams of the floors, a / between two passes; default: PASSES of shape-mode.js), --part I/N (every
Nth case, for runs under 3 minutes), --shots DIR (the recordings; default: TOS_SHOTS, else phone/screenshots of the main folder), --name REGEX (the files of a sweep), --json (each row also as a JSON line on stderr).

What a number means:
  state     one state that a beam opens: one read of performance.now() in puzzle-route.js. A budget is a number of states, so a plan does not depend on the machine or on its load.
  work ms   states / 100: the work clock of work order 60 (0.01 ms for each read), the unit of bench-70/report-final.md.
  ms        real time of this run. The load beside it is the share of all logical CPUs that was busy during that time, this process included. The process has below-normal priority.
  states of tables 5 and 6: the work budget of autospin.js (--search-states, no time limit), another unit: child states that its 15 workers score. The time limit of the tools (8 s) is not used, because
            the plan would then depend on the load.
  budget    N seconds stand for N / (--us) states: with 10 the work clock of order 60, so 2 s = 200,000 states. `rate` measures what one state costs on this machine.
  first     the combos of the first batch. total: the combos of all batches, without skyfall (BoardSimulator.resolve). Every plan is replayed by verifyPuzzle and by resolve.
The beams are the code of puzzle-route.js itself (searchType). T: the targeted beam (its score is the distance of the runes to the shape). S: the scored beam (its score counts the runes in the shape and
the combos). Both have been there since the first puzzle order; the ladder of puzzle-mode.js tries S before T for each floor above the shape alone. M4: the mixed beam of work order 163 (the score of T plus
4 points for each combo; M6: 6 points, and so on).
*/
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const zlib = require('node:zlib');
const { spawnSync } = require('node:child_process');
const { Board, BoardSimulator, DoraSolver, SHIELD_BASE, CURSE_BASE } = require('../algorithm.js');
const { detectOutline, detectBrackets } = require('./puzzle-outline');
const { runPuzzle } = require('./puzzle-mode');
const { verifyPuzzle, runeCounts, searchType, maskBoundary, validMatchShape } = require('./puzzle-route');
const shape = require('./shape-mode');
const { STEP_MS } = require('./work-clock');

const LETTERS = 'wfgldh', NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const { RUNGS, anyOrder } = shape;   // beam, route length; the order in which Any looks at the types
/** The argument `targeted` of searchType for the name of a beam (T, S, M4), and the name for it. */
const targetOf = beam => (beam === 'T' ? shape.TARGETED : beam === 'S' ? shape.SCORED : Number(beam.slice(1)));
const beamOf = target => (target === shape.TARGETED ? 'T' : target === shape.SCORED ? 'S' : `M${target}`);
const beamName = beam => ({ T: 'targeted', S: 'scored' })[beam] ?? `mixed ${beam}`;
const PASSES = shape.PASSES.map(beams => beams.map(beamOf));

// ---- the clock ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const wall = globalThis.performance;
/** Runs FN(clock) with performance.now() = the number of reads so far, times STEP. Puts the real clock back. */
function withStates(fn, step = 1) {
  const clock = { states: 0, now() { this.states++; return this.states * step; } };
  const back = () => { globalThis.performance = wall; };
  globalThis.performance = clock;
  let result;
  try { result = fn(clock); } catch (error) { back(); throw error; }
  if (result && typeof result.then === 'function') return result.finally(back);
  back();
  return result;
}

function cpuTimes() {
  return os.cpus().reduce(([busy, idle], { times: t }) => [busy + t.user + t.nice + t.sys + t.irq, idle + t.idle], [0, 0]);
}
/** Starts a stop watch. The function that it returns gives { ms, load }: the time since the start and the share of all logical CPUs that was busy in it (null for a time under 50 ms). */
function stopWatch() {
  const started = wall.now(), before = cpuTimes();
  return () => {
    const ms = wall.now() - started, now = cpuTimes(), busy = now[0] - before[0], idle = now[1] - before[1];
    return { ms: Math.round(ms), load: ms < 50 || busy + idle <= 0 ? null : Math.round(100 * busy / (busy + idle)) };
  };
}

// ---- boards ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const at = index => `${index % 6},${Math.floor(index / 6)}`;
const cellsText = mask => mask.map(at).join(';');
const maskOf = text => text.trim().split(/[;\s]+/).map(cell => { const m = /^([0-5]),([0-4])$/.exec(cell); if (!m) throw Error(`not a cell: ${cell}`); return +m[2] * 6 + +m[1]; }).sort((a, b) => a - b);
const typesOf = text => { const types = [...text.replace(/#.*$/gm, '').replace(/[\s*]/g, '')].map(c => LETTERS.indexOf(c)); if (types.length !== 30 || types.includes(-1)) throw Error('not a board of 30 runes'); return types; };
const pathOf = text => text.trim().split(/\s+/).map(cell => { const [x, y] = cell.split(',').map(Number); return { x, y }; });

/** The types that can make the shape by counting (byCount of shape-mode.js), and for each other type the reason: { counts, feasible, refused }. */
function byCount(types, mask) {
  const counts = runeCounts(types), each = validMatchShape(new Set(mask)) ? shape.byCount(types, mask) : NAMES.map((_, type) => ({ type, why: 'the cells do not clear as one group' }));
  return { counts, feasible: each.filter(c => c.why === null).map(c => c.type), refused: each.filter(c => c.why !== null).map(c => [c.type, c.why]) };
}

function replayed(types, route) {
  const flat = types.slice(), index = p => p.y * 6 + p.x;
  for (let i = 1; i < route.length; i++) { const a = index(route[i - 1]), b = index(route[i]); [flat[a], flat[b]] = [flat[b], flat[a]]; }
  return flat;
}
/** The combos of the plan, from the board and the route alone: { type, first, total, moves }, or null when the route does not make the shape. */
function judge(types, mask, route, type = null) {
  const shape = verifyPuzzle(types, mask, route, { type });
  if (!shape) return null;
  const board = new Board(6, 5), flat = replayed(types, route);
  board.fromArray([0, 1, 2, 3, 4].map(y => flat.slice(y * 6, y * 6 + 6)));
  const sim = BoardSimulator.resolve(board, {});
  if (sim.firstCombos !== shape.combos) throw Error(`two counts of the first batch: ${sim.firstCombos} and ${shape.combos}`);
  return { type: shape.type, first: sim.firstCombos, total: sim.totalCombos, moves: route.length - 1 };
}
/** Why JUDGE says null: the shape clears as one group, but a rune of its type lies beside it (the planner refuses this, the game text does not: open point U3 of the design), or there is no such group. */
function whyNot(types, mask, route) {
  const flat = replayed(types, route), board = new Board(6, 5), type = flat[mask[0]];
  board.fromArray([0, 1, 2, 3, 4].map(y => flat.slice(y * 6, y * 6 + 6)));
  const group = BoardSimulator.findComboGroups(board).some(g => g.type === type && g.cells.length === mask.length && g.cells.every(([x, y]) => mask.includes(y * 6 + x)));
  const near = maskBoundary(new Set(mask)).filter(i => flat[i] === type);
  return group && near.length ? `${NAMES[type]}: the shape clears as one group, and a ${NAMES[type]} rune lies beside it at ${cellsText(near)} (${route.length - 1} moves): the planner does not take this` : 'the route does not make the shape';
}

// ---- table 1: the shape first, then more combos ----------------------------------------------------------------------------------------------------------------------------------------------
/**
 * The search of the product (search in shape-mode.js) with a stop watch. CANDIDATES: the types in their order. PASSES: for each pass the names of the beams that a floor tries. BUDGET: states.
 * Returns { alone, best, events, states, end }: `alone` = the first plan, `events` = each better plan with the states and the ms at which it came. A bigger budget only adds events at the end.
 */
function stepUp(types, mask, { candidates, passes = PASSES, limit = 120, budget, demand = 1 }) {
  const watch = stopWatch(), events = [];
  const r = shape.search(types, mask, { candidates, demand, maxMoves: limit, budget, passes: passes.map(beams => beams.map(targetOf)), onPlan: (plan, by) => events.push({ ...plan, states: by.states, ...watch(), beam: beamOf(by.beam), rung: by.width }) });
  return { alone: events[0] ?? null, best: r.best && events[events.length - 1], events, states: r.states, end: r.over === 'states' ? 'budget' : r.all ? 'most by count' : 'all rungs', ...watch() };
}
const bestAt = (events, budget) => events.filter(e => e.states <= budget).pop() ?? null;

// ---- table 2: the order of today -------------------------------------------------------------------------------------------------------------------------------------------------------------
/** The real puzzle mode with a time budget, on a clock where one state takes US microseconds. Returns { plan, states, rungs, ms, load, reason }: `rungs` = the ESCALATE lines (floor, beam, route limit, states of each). */
async function stepDown(types, mask, { type = null, limit = 120, seconds, us }) {
  const args = ['--puzzle', cellsText(mask), '--dry', '--max-moves', String(limit), '--time-ms', String(Math.round(seconds * 1000)), ...(type === null ? [] : ['--puzzle-type', NAMES[type].toLowerCase()])];
  const lines = [], log = console.log, watch = stopWatch(), serial = process.env.ANDROID_SERIAL;
  let states = 0;
  process.env.ANDROID_SERIAL = 'bench';   // puzzle mode asks for a name before it captures; the capture is a stub here, as in bench-puzzle.js
  try {
    return await withStates(async clock => {
      const marks = [];
      console.log = text => { lines.push(String(text)); if (/ESCALATE/.test(text)) marks.push(clock.states); };
      let plan = null, reason = '';
      try { plan = await runPuzzle(args, { capture: () => ({ w: 1080, h: 2340, off: 0 }), types: () => types }); } catch (error) { reason = error.message; } finally { console.log = log; }
      states = clock.states;
      const rungs = lines.filter(l => /ESCALATE/.test(l)).map((l, i) => { const m = /beam=(\d+) maxPath=(\d+) result=(\w+) floor=(\d+)\+/.exec(l); return { beam: +m[1], moves: +m[2], met: m[3] === 'met', floor: +m[4], states: marks[i] - (marks[i - 1] ?? 0) }; });
      return { plan: plan ? { ...judge(types, mask, plan.path, type), path: plan.path } : null, states, rungs, reason, ...watch() };
    }, us / 1000);
  } finally {
    if (serial === undefined) delete process.env.ANDROID_SERIAL; else process.env.ANDROID_SERIAL = serial;
  }
}

// ---- pictures --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
/** { w, h, buf } (RGBA) of an 8 bit RGB or RGBA PNG without interlacing. */
function png(data) {
  if (data.length < 45 || data.toString('latin1', 0, 8) !== '\x89PNG\r\n\x1a\n') throw Error('not a PNG');
  const w = data.readUInt32BE(16), h = data.readUInt32BE(20), n = data[25] === 6 ? 4 : 3, parts = [];
  if (data[24] !== 8 || ![2, 6].includes(data[25]) || data[28] !== 0) throw Error('a PNG of another kind than 8 bit RGB or RGBA');
  for (let p = 8; p + 12 <= data.length;) {
    const size = data.readUInt32BE(p), kind = data.toString('latin1', p + 4, p + 8);
    if (kind === 'IDAT') parts.push(data.subarray(p + 8, p + 8 + size));
    p += 12 + size;
  }
  const raw = zlib.inflateSync(Buffer.concat(parts)), stride = w * n, buf = Buffer.alloc(w * h * 4, 255);
  if (raw.length !== (stride + 1) * h) throw Error('incomplete PNG');
  let above = new Uint8Array(stride), line = new Uint8Array(stride);
  for (let y = 0, s = 0; y < h; y++) {
    const filter = raw[s++];
    for (let i = 0; i < stride; i++) {
      const left = i >= n ? line[i - n] : 0, up = above[i], corner = i >= n ? above[i - n] : 0;
      let add = 0;
      if (filter === 1) add = left;
      else if (filter === 2) add = up;
      else if (filter === 3) add = (left + up) >> 1;
      else if (filter === 4) { const p = left + up - corner, a = Math.abs(p - left), b = Math.abs(p - up), c = Math.abs(p - corner); add = a <= b && a <= c ? left : b <= c ? up : corner; }
      line[i] = raw[s++] + add;
    }
    for (let x = 0, o = y * w * 4, i = 0; x < w; x++, o += 4, i += n) { buf[o] = line[i]; buf[o + 1] = line[i + 1]; buf[o + 2] = line[i + 2]; }
    [above, line] = [line, above];
  }
  return { w, h, buf };
}
/** The picture of a file: a PNG, or the raw 540x1170 RGB bytes of the recorder. */
function picture(file) {
  const data = fs.readFileSync(file);
  if (!/\.raw$/i.test(file)) return png(data);
  if (data.length !== 540 * 1170 * 3) throw Error('not a frame of the recorder');
  const buf = Buffer.alloc(540 * 1170 * 4, 255);
  for (let i = 0, o = 0; i < data.length; i += 3, o += 4) { buf[o] = data[i]; buf[o + 1] = data[i + 1]; buf[o + 2] = data[i + 2]; }
  return { w: 540, h: 1170, buf };
}
/** What the tools and the service give to the reader: a 540x1170 frame made larger, each pixel four times (cv2.INTER_NEAREST, special_cells.inspect and turn.frame_input). */
function native(image) {
  if (image.w === 1080 && image.h === 2340) return image;
  if (image.w !== 540 || image.h !== 1170) throw Error(`a picture of ${image.w}x${image.h}`);
  const small = Uint32Array.from({ length: 540 * 1170 }, (_, i) => image.buf.readUInt32LE(i * 4)), large = new Uint32Array(1080 * 2340);   // one number for each pixel
  for (let y = 0; y < 2340; y++) for (let x = 0; x < 1080; x++) large[y * 1080 + x] = small[(y >> 1) * 540 + (x >> 1)];
  return { w: 1080, h: 2340, buf: Buffer.from(large.buffer) };
}
/** A native picture made smaller by the average of 2x2 pixels (drag.fast_png). It stands for the recorder where no frame of the recorder is on file. */
function half(image) {
  const buf = Buffer.alloc(540 * 1170 * 4, 255), row = 1080 * 4;
  for (let y = 0; y < 1170; y++) for (let x = 0; x < 540; x++) for (let c = 0; c < 3; c++) {
    const i = 2 * y * row + 8 * x + c;
    buf[(y * 540 + x) * 4 + c] = (image.buf[i] + image.buf[i + 4] + image.buf[i + row] + image.buf[i + row + 4] + 2) >> 2;
  }
  return { w: 540, h: 1170, buf };
}
/** What the border reader of the frame mode says about a 1080x2340 picture: { state: complete | uncertain | none, cells, why }. */
function borderOf(image) {
  const pixel = (x, y) => { const i = (y * image.w + x) * 4; return [image.buf[i], image.buf[i + 1], image.buf[i + 2]]; };
  try {
    const cells = detectOutline(pixel, { allowMissing: true, brackets: detectBrackets(pixel) });
    return cells === null ? { state: 'none', cells: null, why: '' } : { state: 'complete', cells, why: '' };
  } catch (error) {
    return { state: 'uncertain', cells: null, why: error.message };
  }
}
/** The lines of the real cell reader on a 1080x2340 picture, as special_cells.inspect starts it while a border does not stop it. FIX: the corrections of the tools (--mark-cells). */
function readerLines(image, fix) {
  const run = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb', '--outline-ignored', ...fixOf(fix)], { input: image.buf, maxBuffer: 1 << 24 });
  if (run.status !== 0) throw Error(`the cell reader ended with ${run.status}: ${String(run.stderr).slice(0, 200)}`);
  return String(run.stdout);
}
/** { labels, plain, badge, unsure, other, stop }: the label of each cell; the indexes of the cells that read as a plain rune without a badge, as an enhanced rune with a sure badge, as a badge that is not sure, as
 *  something else; and the reason why the frame mode stops (null: it plays the board). */
function cellsOf(text) {
  const line = name => (new RegExp(`^\\[TOS\\] ${name}=(.*)$`, 'm').exec(text) || [])[1];
  const rgb = line('CELL_RGB'), ordinary = line('ORDINARY_CELLS');
  const labels = rgb ? rgb.split(',').map(entry => { const m = /^(.*):[\d.]*:([01])$/.exec(entry); return m[1] + (m[2] === '1' && !m[1].startsWith('Badge?') ? '?' : ''); }) : ordinary ? ordinary.split(',') : [];
  if (labels.length !== 30) throw Error(`the cell reader named ${labels.length} cells: ${text.trim().slice(0, 200)}`);
  const badges = new Set((line('BADGE_CELLS') || '').split(' (')[0].split(' ').filter(Boolean).map(entry => maskOf(entry.split(':')[0])[0]));
  const kind = labels.map((label, i) => (NAMES.includes(label) ? badges.has(i) ? 'badge' : 'plain' : label.startsWith('Badge?') ? 'unsure' : 'other'));
  const pick = name => labels.flatMap((_, i) => (kind[i] === name ? [i] : []));
  return { labels, plain: pick('plain'), badge: pick('badge'), unsure: pick('unsure'), other: pick('other'), stop: line('ABORT') ?? null };
}

// ---- tables 5 and 6: runes that must stay on the board ------------------------------------------------------------------------------------------------------------------------------------------
// The ordinary solver (autospin.js --board --dry with the options that spin.sh gives it) in a process of its own. Its board file exists in the memory of that process only.
const SHELL = "const fs=require('fs'),read=fs.readFileSync,{file,board,args}=JSON.parse(read(0,'utf8'));fs.readFileSync=(name,...more)=>name==='bench-board'?board:read(name,...more);process.argv=[process.execPath,file,...args];require(file);";
/** ROWS: five rows of tokens as in a board file (`d+` = a shielded Dark). Returns { plan: { first, total, moves, route } or null, states, why, rule, ms, load }. */
function ordinary(rows, args) {
  const watch = stopWatch();
  const input = JSON.stringify({ file: path.join(__dirname, 'autospin.js'), board: rows.join('\n'), args: ['--board', 'bench-board', '--dry', '--raw-board-log', '--work-log', ...args] });
  const run = spawnSync(process.execPath, ['-e', SHELL], { input, encoding: 'utf8', maxBuffer: 1 << 24 });
  return { ...logOf(run.stdout + run.stderr, run.status), ...watch() };
}
/** What a solver log says: { plan: { first, total, moves, route } or null, states, why, rule }. A log with an ABORT or without its last line has no plan. */
function logOf(text, status) {
  const find = pattern => pattern.exec(text);
  const solve = find(/^\[TOS\] SOLVE ms=\d+ .* moves=(\d+) first=(\d+) .* combos=(\d+)/m), route = find(/^\[TOS\] PATH=(.+)$/m), stop = find(/^\[TOS\] ((?:ABORT|ERROR)=.{0,120})/m);
  const plan = solve && route && !stop && /^\[TOS\] DRY_RUN=1/m.test(text) ? { first: +solve[2], total: +solve[3], moves: +solve[1], route: pathOf(route[1]) } : null;
  return { plan, states: +(find(/^\[TOS\] SEARCH_WORK states=(\d+)/m) || [])[1] || null, why: plan ? '' : stop ? stop[1] : `no plan (exit ${status})`, rule: (find(/^\[TOS\] SHIELD_RESULT=(.*)$/m) || [])[1] ?? '' };
}
const fixOf = fix => (fix ? [`--mark-cells=${fix}`] : []);
/** The frame mode on a 1080x2340 picture, as spin_one.py starts it: what the log says (logOf), and the log itself. */
function frameMode(image, args) {
  const watch = stopWatch();
  const run = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', ...args], { input: image.buf, maxBuffer: 1 << 24 });
  const text = String(run.stdout) + String(run.stderr);
  return { ...logOf(text, run.status), text, ...watch() };
}
/** What is on the board after the move, without skyfall: { shields, left, stays, first, total }. NAMED: the index of a cell; `stays` says if ITS rune (which the drag can move) is in no group of any batch. */
function staying(rows, route, named = null) {
  const tokens = rows.flatMap(row => row.trim().split(/\s+/)), flat = tokens.map((token, i) => (i === named ? CURSE_BASE : token.includes('+') ? SHIELD_BASE : 0) + LETTERS.indexOf(token[0]));
  const board = new Board(6, 5), after = replayed(flat, route);
  board.fromArray([0, 1, 2, 3, 4].map(y => after.slice(y * 6, y * 6 + 6)));
  const sim = BoardSimulator.resolve(board, { shieldRule: null });
  return { shields: sim.shieldTotalAll, left: sim.shieldTotalAll - sim.shieldCleared, stays: named === null ? null : !sim.curseViolated, first: sim.firstCombos, total: sim.totalCombos };
}
/** The five rows of a plan log (its BOARD_ROW lines) as tokens of a board file. */
function rowsOf(log) {
  const rows = [0, 1, 2, 3, 4].map(y => (new RegExp(`BOARD_ROW${y}=(.*)$`, 'm').exec(log) || [])[1]);
  if (rows.includes(undefined)) throw Error('the log has no board');
  return rows.map(row => row.trim().split(',').map(name => { const m = /^(\w+)(\+?)$/.exec(name), type = m ? NAMES.indexOf(m[1]) : -1; if (type < 0) throw Error(`the log has the cell ${name}`); return LETTERS[type] + m[2]; }).join(' '));
}
const SHIELDED = [   // recorded boards with glass shields (加護), as the tools read them on that day
  { name: 'yz-w1f', log: 'yz-1217/w1f.log', note: 'shielded Fire, played with keep_one' },
  { name: 'yz-b3', log: 'yz-1217/b3.plan', note: 'shielded Wood and Dark, played with keep_one' },
  { name: 's4-m1', log: 'preset-run/s4/b/m1.log', note: 'shielded Light, played with clear_none' },
  { name: 'gods-m311', log: 'gods-night/b/m311.plan', note: 'shielded Water, played with clear_all' },
  { name: 'gods-m144d', log: 'gods-night/b/m144d.plan', note: 'shielded Heart and Dark, played with clear_none' }
];
const PLAIN_BOARDS = ['b1w3', 'dark-t1', 'x1', 'b3w2', 'b7w1'];

// ---- the recorded boards ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
// frame: the planning capture (recorder size). picture: a native picture of the same board. plan: the file with the recorded route. cells: the shape, where no file of the run has it as PUZZLE_MASK.
// wants: the type of the recorded plan, or the type that the enemy text asks for. typed: the fixture with the rows and the mask. more: not in the list of the order; tables 1 and 2 have Any and `wants` only.
// fix: the correction that the tools hand to the solver (turn.mark_info: the reader is not sure of a Heart under a gold border, its symbol names it).
const DARK_T = require('./fixtures/puzzle-route/dark-t.json');
const TEAM = 'the team ignored the shape';
const BOARDS = [
  { name: 'b1w3', dir: 'arena-1209', frame: 'b1w3-ref.png', picture: 't3after.png', plan: 'b1w3.plan', wants: 'w', note: 'L, played' },
  { name: 'b2w3', dir: 'arena-1209', frame: 'b2w3-ref.png', picture: 'u2after.png', plan: 'b2w3.plan', wants: 'f', note: 'T on its side, played' },
  { name: 'b3w3', dir: 'arena-1209', frame: 'b3w3-ref.png', picture: 'v2after.png', plan: 'b3w3.plan', wants: 'g', note: 'T on its side, played' },
  { name: 'w9', dir: 'relic-run', frame: 'w9ref.png', picture: '196.png', plan: 'w9plan.log', rows: 'w9.board', wants: 'd', note: 'L, played with 5 combos' },
  { name: 'dark-t1', dir: 'demo703-20261206-125309', frame: 't-ref.raw', picture: 'w7-check.png', plan: 't-plan.txt', typed: DARK_T[0], wants: 'd', note: 'T, played' },
  { name: 'dark-t2', dir: 'probe204-20261204-2159', frame: 't-ref.raw', picture: '03.png', plan: 't-plan.txt', typed: DARK_T[1], wants: 'd', note: 'T, played' },
  { name: 't.board', dir: 'story-1217', picture: 'w2c.png', plan: 'n1.path.txt', rows: 't.board', cells: '1,1;2,1;3,1;2,2;2,3', wants: 'g', note: 'T without a border, played (the file of 17:56)' },
  { name: 'T-light', dir: 'story-1217', picture: 'q4.png', plan: 't.path.txt', cells: '1,0;2,0;3,0;2,1;2,2', wants: 'l', note: 'T without a border, played (t.board of 16:34, read again from the picture)' },
  { name: 'T-heart', dir: 'story-1217', picture: 'q5.png', plan: 't2.path.txt', cells: '0,1;1,1;2,1;1,2;1,3', wants: 'h', note: 'T without a border, played (t.board of 16:37, read again from the picture)' },
  { name: 'x1', dir: 'story-1217', frame: 'x1.ref.png', picture: 'p6b.png', plan: 'x1.plan', wants: 'l', note: 'cross without a border, played' },
  { name: 'b3w2', dir: 'arena-1215', frame: 'cmd/b3w2.ref.raw', picture: 'b3/w2-ref.png', rows: 'cmd/b3w2.board', wants: 'l', note: `loose text, ${TEAM}` },
  { name: 'b4w2', dir: 'arena-1215', frame: 'cmd/b4w2.ref.raw', picture: 'b4/w2-ref.png', rows: 'cmd/b4w2.board', wants: 'l', note: `loose text, ${TEAM}` },
  { name: 'b6w1', dir: 'arena-1215', frame: 'cmd/b6w1.ref.raw', picture: 'b6/w1-ref.png', rows: 'cmd/b6w1.board', wants: 'g', note: `strict text, ${TEAM}` },
  { name: 'b7w1', dir: 'arena-1215', frame: 'cmd/b7w1.ref.raw', picture: 'b7/w1-ref.png', rows: 'cmd/b7w1.board', wants: 'g', note: `strict text, ${TEAM}` },
  { name: 'b8w1', dir: 'arena-1215', frame: 'cmd/b8w1.ref.raw', picture: 'b8/w1-ref.png', rows: 'cmd/b8w1.board', wants: 'g', note: `strict text, ${TEAM}` },
  { name: 'b9w1', dir: 'arena-1215', frame: 'cmd/b9w1.ref.raw', picture: 'b9/w1-ref.png', rows: 'cmd/b9w1.board', wants: 'g', note: `strict text, ${TEAM}` },
  { name: 'b10w1', dir: 'arena-1215', frame: 'cmd/b10w1.ref.raw', picture: 'b10/w1-ref.png', rows: 'cmd/b10w1.board', wants: 'g', fix: '3,2:h', note: `strict text, ${TEAM}` },
  // Not in the list of the order: plates whose shape was played too (one move each, and the wave ended).
  { name: 'dec-b2w4', dir: 'arena-dec07-0052/b2', frame: 't4-ref.png', plan: 't4-plan.txt', wants: 'd', more: true, note: 'cross, played' },
  { name: 'dec-b3w4', dir: 'arena-dec07-0052/b3', frame: 't4-ref.png', plan: 't4-plan.txt', wants: 'd', more: true, note: 'row of 6, played' },
  { name: 'dec-b4w4', dir: 'arena-dec07-0052/b4', frame: 't4-ref.png', plan: 't4-plan.txt', wants: 'l', more: true, note: 'L, played' },
  { name: 'dec-b5w4', dir: 'arena-dec07-0052/b5', frame: 't4-ref.png', plan: 't4-plan.txt', wants: 'h', more: true, note: 'T upside down, played' },
  { name: 'sat-b1w3', dir: 'sat-1212/b1', frame: 'w3-ref.raw', picture: 'w3-full.png', plan: 'w3-plan.txt', wants: 'h', more: true, note: 'L, played with 5 combos' },
  { name: 'sat-b2w4', dir: 'sat-1212/b2', frame: 'w4-ref.raw', picture: 'w4-full.png', plan: 'w4-plan.txt', wants: 'd', more: true, note: 'two rows of 3, played with 4 combos' },
  { name: 'sat-b4w5', dir: 'sat-1212/b4', frame: 'w5-ref.raw', picture: 'w5-full.png', plan: 'w5-plan.txt', wants: 'w', more: true, note: 'row of 6, played with 4 combos' },
  { name: 'enota4', dir: 'enota4-20261203-001504', picture: 'pz.png', plan: 'pz5-water.log', wants: 'w', more: true, note: 'T on its side, played with 5 combos' },
  // Work order 163: the other three recorded boards that stop only because ONE badge under the gold border is not sure.
  { name: '16-b2w4', dir: 'arena-1216/b2', frame: 'w4.ref.raw', picture: 'w4b.png', fix: '5,3:h', more: true, note: `gold border, ${TEAM}` },
  { name: '17-b1w5', dir: 'arena-1217/b1', frame: 'w5.ref.raw', picture: 'w5c.png', fix: '2,0:h', more: true, note: `gold border, ${TEAM}` },
  { name: '14-c1w5', dir: 'arena-1214/cmd', frame: 'c1w5c.ref.raw', cells: '1,2;1,3;2,3;3,3;1,4', fix: '1,2:h', more: true, note: `gold border (the cells from a native picture two minutes before), ${TEAM}` },
  { name: '360-3', dir: 'sat-1212/relic', frame: 'b2t1.ref.raw', picture: '360-3.png', rows: 'w6b2.board', marks: { start: '2,0', end: '0,4' }, note: `with GO and END, ${TEAM}: a refusal is the right answer` }
];

function mainFolder() {
  const git = spawnSync('git', ['-C', __dirname, 'rev-parse', '--path-format=absolute', '--git-common-dir'], { encoding: 'utf8' });
  return git.status === 0 ? path.dirname(path.resolve(git.stdout.trim())) : path.resolve(__dirname, '..');
}
const shotsOf = given => given || process.env.TOS_SHOTS || path.join(mainFolder(), 'phone', 'screenshots');

/** { ...SPEC, types, mask, route, wanted } from the recorded files. The shape: the cells of the plan, else the typed cells, else the complete border of the native picture. The runes: the board file or the typed
 *  fixture, else the cell reader on the planning capture. */
function loadBoard(spec, shots) {
  const file = name => path.join(shots, spec.dir, name), text = name => fs.readFileSync(file(name), 'utf8');
  const plan = spec.plan ? text(spec.plan) : '', cells = /PUZZLE_MASK=([\d,;]+)/.exec(plan), route = /(?:^|\s|\])(?:PATH|path)=(\d,\d(?: \d,\d)+)/m.exec(plan);
  let types, mask;
  if (spec.typed) types = typesOf(spec.typed.rows.join('')); else if (spec.rows) types = typesOf(text(spec.rows));
  else { const read = cellsOf(readerLines(native(picture(file(spec.frame ?? spec.picture))), spec.fix)); if (read.unsure.length || read.other.length) throw Error(`${spec.name}: the reader has no plain rune at ${cellsText([...read.unsure, ...read.other])}`); types = read.labels.map(l => NAMES.indexOf(l)); }
  if (spec.typed) mask = spec.typed.mask.slice(); else if (cells) mask = maskOf(cells[1]); else if (spec.cells) mask = maskOf(spec.cells);
  else { const border = borderOf(native(picture(file(spec.picture)))); if (border.state !== 'complete') throw Error(`${spec.name}: no complete border on the native picture (${border.state})`); mask = border.cells; }
  return { ...spec, types, mask, route: route ? pathOf(route[1]) : null, wanted: spec.wants ? LETTERS.indexOf(spec.wants) : null, file };
}

// ---- the commands --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const planText = plan => (plan ? `${plan.first} / ${plan.total} / ${plan.moves}` : 'none');
const planOf = (plan, type) => planText(plan) + (plan && type === null ? `, ${NAMES[plan.type]}` : '');   // Any: with the type that the plan took
const typeText = plan => (plan ? NAMES[plan.type] : '');
const timeText = r => `${r.ms}${r.load === null ? '' : ` (${r.load} %)`}`;

function cases(boards, opt) {   // one case for each board and type: null = Any
  const out = boards.flatMap(board => {
    const { feasible } = byCount(board.types, board.mask);
    if (board.marks) return [{ board, type: null, candidates: [], refused: `GO ${board.marks.start} and END ${board.marks.end}: not planned (kind F of the design)` }];
    const types = opt.type === undefined ? [null, ...[0, 1, 2, 3, 4, 5].filter(t => t === board.wanted || (feasible.includes(t) && !board.more))] : opt.type === 'any' ? [null] : opt.type === 'wants' ? [board.wanted] : [LETTERS.indexOf(opt.type)];
    return types.map(type => {
      const candidates = type === null ? anyOrder(board.types, board.mask, feasible) : feasible.filter(t => t === type);
      const refused = candidates.length ? '' : type === null ? 'no type has enough runes' : byCount(board.types, board.mask).refused.find(([t]) => t === type)[1];
      return { board, type, candidates, refused };
    });
  });
  return opt.part ? out.filter((_, i) => i % opt.part[1] === opt.part[0]) : out;
}
const caseText = ({ board, type }) => [board.name, type === null ? 'Any' : NAMES[type] + (type === board.wanted ? ' *' : ''), type === null ? '' : `${runeCounts(board.types)[type]} of ${board.mask.length}`];

const COMMANDS = {
  boards(boards, opt, row) {
    row.head('board', 'what it is', 'shape', 'runes W F G L D H', 'can make the shape by counting', 'recorded plan: type, first / total / moves');
    for (const board of boards) {
      const { counts, feasible } = byCount(board.types, board.mask), plan = board.route && judge(board.types, board.mask, board.route);
      row(board.name, `${board.dir}: ${board.note}`, cellsText(board.mask), counts.join(' '), feasible.map(t => NAMES[t] + (t === board.wanted ? ' *' : '')).join(', ') + (board.wanted !== null && !feasible.includes(board.wanted) ? ` (${NAMES[board.wanted]} * cannot)` : ''),
        plan ? `${typeText(plan)}, ${planText(plan)}` : board.route ? whyNot(board.types, board.mask, board.route) : '');
    }
  },
  new(boards, opt, row) {
    const budgets = opt.seconds.map(s => Math.round(s * 1e6 / opt.us));
    row.head('board', 'type', 'runes', 'shape alone: states', 'work ms', 'ms (load)', 'moves', ...opt.seconds.map(s => `${s} s: first / total / moves`), 'first-batch combos at thousand states', 'states used', 'ms (load)');
    for (const c of cases(boards, opt)) {
      if (c.refused) { row(...caseText(c), `refused: ${c.refused}`); continue; }
      const r = stepUp(c.board.types, c.board.mask, { candidates: c.candidates, passes: opt.passes, limit: opt.limit, budget: Math.max(...budgets) });
      const a = r.alone;
      row(...caseText(c), ...(a ? [a.states, Math.round(a.states * STEP_MS), timeText(a), a.moves] : ['none', '', '', '']),
        ...budgets.map(b => planOf(bestAt(r.events, b), c.type)), r.events.map(e => `${e.first} at ${Math.round(e.states / 1000)}`).join(', '), r.end === 'budget' ? `${r.states} (budget)` : r.states, timeText(r));
      row.data({ board: c.board.name, type: c.type === null ? 'any' : LETTERS[c.type], beams: opt.passes.join(' / '), limit: opt.limit, alone: a, events: r.events, states: r.states, end: r.end, ms: r.ms, load: r.load });
    }
  },
  async old(boards, opt, row) {
    row.head('board', 'type', 'runes', ...opt.seconds.flatMap(s => [`${s} s: first / total / moves`, 'states, ms (load)']));
    for (const c of cases(boards, opt)) {
      if (c.refused) { row(...caseText(c), `refused: ${c.refused}`); continue; }
      const out = [];
      for (const seconds of opt.seconds) {
        const r = await stepDown(c.board.types, c.board.mask, { type: c.type, limit: opt.limit, seconds, us: opt.us });
        out.push(planOf(r.plan, c.type), `${r.states}, ${timeText(r)}`);
        row.data({ board: c.board.name, type: c.type === null ? 'any' : LETTERS[c.type], seconds, limit: opt.limit, plan: r.plan, states: r.states, rungs: r.rungs, reason: r.reason, ms: r.ms, load: r.load });
      }
      row(...caseText(c), ...out);
    }
  },
  floors(boards, opt, row) {
    row.head('board', 'type', 'floor', 'beam', 'found: first / total / moves', 'rung', 'states', 'ms (load)');
    for (const c of cases(boards, { ...opt, part: undefined }).filter(x => x.type !== null && !x.refused).filter((_, i) => !opt.part || i % opt.part[1] === opt.part[0])) {
      const { types, mask } = c.board, set = new Set(mask), boundary = maskBoundary(set);
      for (const floor of [1, 3, 4, 5, 6, 7]) for (const beam of new Set(opt.passes.flat())) {
        let states = 0, found = null, rung = 0;
        const watch = stopWatch();
        for (const [width, moves] of RUNGS) {
          rung = width;
          found = withStates(clock => { const r = searchType(types, mask, set, boundary, c.type, floor, Math.min(moves, opt.limit), width, targetOf(beam), Infinity, Infinity); states += clock.states; return r; });
          if (found) break;
        }
        const plan = found && judge(types, mask, found.path, c.type), time = watch();
        row(c.board.name, NAMES[c.type] + (c.type === c.board.wanted ? ' *' : ''), floor === 1 ? 'shape alone' : `${floor}+`, beamName(beam), planText(plan), plan ? rung : '', states, timeText(time));
        row.data({ board: c.board.name, type: LETTERS[c.type], floor, beam, plan, rung: plan ? rung : null, states, ...time });
      }
    }
  },
  border(boards, opt, row) {
    const say = b => (b === null ? '' : b.state === 'complete' ? `complete ${cellsText(b.cells)}` : b.state);
    const same = (a, b) => (a === null || b === null ? '' : a.state !== b.state ? 'NO' : a.state !== 'complete' ? `both ${a.state}` : cellsText(a.cells) === cellsText(b.cells) ? 'yes' : 'NO, other cells');
    if (opt.sweep) return sweep(opt, row, ['picture', 'size', 'native', 'made smaller (2x2)', 'recorder', 'the same'], file => {
      const image = picture(file);
      if (!(image.w === 1080 && image.h === 2340) && !(image.w === 540 && image.h === 1170)) return null;
      const big = image.w === 1080 ? borderOf(image) : null, small = borderOf(native(image.w === 1080 ? half(image) : image));
      if ((big === null || big.state === 'none') && small.state === 'none') return { none: true };
      return { cells: [image.w === 1080 ? 'native' : 'recorder', say(big), image.w === 1080 ? say(small) : '', image.w === 1080 ? '' : say(small), same(big, small)], key: `${big ? big.state : '-'} > ${small.state}` };
    });
    row.head('board', 'the shape', 'native picture', 'the native picture made smaller (2x2)', 'frame of the recorder', 'native and recorder size the same', 'the reader gives the shape at the recorder size');
    for (const b of boards) {
      const image = b.picture ? native(picture(b.file(b.picture))) : null, big = image && borderOf(image), small = image && borderOf(native(half(image))), frame = b.frame ? borderOf(native(picture(b.file(b.frame)))) : null;
      const seen = frame ?? small;
      row(b.name, cellsText(b.mask), say(big), say(small), say(frame), same(big, seen), seen.state === 'complete' ? (cellsText(seen.cells) === cellsText(b.mask) ? 'yes' : 'OTHER CELLS') : `no (${seen.state}${seen.why ? `: ${seen.why}` : ''})`);
      row.data({ board: b.name, native: big, small, recorder: frame });
    }
  },
  cells(boards, opt, row) {
    const list = (r, cells) => cells.map(i => `${at(i)} ${r.labels[i]}`).join(', ');
    if (opt.sweep) return sweep(opt, row, ['frame', 'border', 'plain', 'enhanced with a sure badge', 'badge not sure', 'other', 'which'], file => {
      const frame = picture(file);
      if (frame.w !== 540 || frame.h !== 1170) return null;   // only frames of the recorder size: what the service gets
      const image = native(frame), border = borderOf(image);
      if (border.state === 'none') return { none: true };
      const r = cellsOf(readerLines(image));
      return { cells: [border.state === 'complete' ? `complete ${cellsText(border.cells)}` : 'uncertain', r.plain.length, r.badge.length, r.unsure.length, r.other.length, list(r, [...r.unsure, ...r.other])],
        key: `${border.state}, ${r.stop === null ? 'the frame mode reads the board' : 'the frame mode stops'}`, data: { border: border.state, labels: r.labels } };
    });
    row.head('board', 'size', 'plain', 'enhanced with a sure badge', 'badge not sure', 'other', 'under the border: plain, sure badge, not sure, other', 'which cells are no plain rune', 'the frame mode');
    for (const b of boards) for (const [size, name] of [['recorder', b.frame], ['native', b.picture]]) {
      if (!name) continue;
      const r = cellsOf(readerLines(native(picture(b.file(name))))), inside = cells => cells.filter(i => b.mask.includes(i)).length;
      row(b.name, size, r.plain.length, r.badge.length, r.unsure.length, r.other.length, [r.plain, r.badge, r.unsure, r.other].map(inside).join(', '), list(r, [...r.unsure, ...r.other]), r.stop === null ? 'reads the board' : `stops: ${r.stop.split(':')[0]}`);
      row.data({ board: b.name, size, labels: r.labels, stop: r.stop });
    }
  },
  keep(boards, opt, row) {
    row.head('board', 'shielded runes', 'rule', ...opt.states.flatMap(s => [`${s} states: first / total / moves`, 'shielded runes left', 'ms (load)']));
    let number = 0;
    for (const { name, log, note } of SHIELDED.filter(b => !opt.board || opt.board.includes(b.name))) {
      const rows = rowsOf(fs.readFileSync(path.join(opt.shots, log), 'utf8')), shields = (rows.join('').match(/\+/g) || []).length;
      const rules = [['no rule (the runes without their shield)', rows.map(r => r.replace(/\+/g, '')), []], ['no --shield-rule (the old floor)', rows, []], ...['keep_one', ...(shields > 3 ? ['keep:3'] : []), 'clear_none'].map(rule => [rule, rows, [`--shield-rule=${rule}`]])];
      for (const [rule, board, args] of rules) {
        if (opt.part && number++ % opt.part[1] !== opt.part[0]) continue;
        const out = [], data = {};
        for (const states of opt.states) {
          const r = ordinary(board, ['--combo-policy=auto', `--max-moves=${opt.limit}`, '--search-ms=0', `--search-states=${states}`, ...args]), kept = r.plan && staying(rows, r.plan.route);
          if (kept && (kept.first !== r.plan.first || kept.total !== r.plan.total)) throw Error(`${name} ${rule}: the replay counts ${kept.first} / ${kept.total}, the solver ${r.plan.first} / ${r.plan.total}`);
          out.push(r.plan ? planText(r.plan) : r.why, kept ? `${kept.left} of ${kept.shields}` : '', timeText(r));
          data[states] = { plan: r.plan, left: kept?.left ?? null, rule: r.rule, why: r.why, states: r.states, ms: r.ms, load: r.load };
        }
        row(name, `${shields}: ${note}`, rule, ...out);
        row.data({ board: name, shields, rule, runs: data });
      }
    }
  },
  named(boards, opt, row) {
    row.head('board', 'the named rune', 'options', 'first / total / moves', 'the named rune is still there', 'ms (load)');
    for (const b of boards) {
      const rows = [0, 1, 2, 3, 4].map(y => b.types.slice(y * 6, y * 6 + 6).map(t => LETTERS[t]).join(' ')), states = opt.states[0];
      const run = (board, args) => ordinary(board, ['--combo-policy=auto', `--max-moves=${opt.limit}`, '--search-ms=0', `--search-states=${states}`, ...args]);
      const free = run(rows, []), cell = b.types.findIndex((_, i) => !staying(rows, free.plan.route, i).stays), at0 = at(cell);   // the first rune that the plan without a rule clears
      const shielded = rows.map((r, y) => (y === Math.floor(cell / 6) ? r.split(' ').map((t, x) => (x === cell % 6 ? `${t}+` : t)).join(' ') : r));
      for (const [words, r] of [['no option', free], [`--stop-cell and --no-end-cell (the finger never enters the cell)`, run(rows, [`--stop-cell=${at0}`, `--no-end-cell=${at0}`])],
        ['the rune typed as a shielded one, --shield-rule=clear_none', run(shielded, ['--shield-rule=clear_none'])]]) {
        row(b.name, `${NAMES[b.types[cell]]} at ${at0}`, words, r.plan ? planText(r.plan) : r.why, r.plan ? (staying(rows, r.plan.route, cell).stays ? 'yes' : 'NO') : '', timeText(r));
        row.data({ board: b.name, cell: at0, options: words, budget: states, plan: r.plan, stays: r.plan && staying(rows, r.plan.route, cell).stays, why: r.why, states: r.states, ms: r.ms, load: r.load });
      }
    }
  },
  mode(boards, opt, row) {
    row.head('board', 'the frame', 'options', 'what the frame mode does: first / total / moves, or the stop', 'the plan makes the shape', 'the runes are those of the recorded board', 'ms (load)');
    for (const b of boards) {
      const small = b.frame ? picture(b.file(b.frame)) : half(picture(b.file(b.picture))), type = opt.type === 'any' || (opt.type === 'wants' && b.wanted === null) ? 'a' : opt.type === 'wants' ? LETTERS[b.wanted] : opt.type;
      const args = [...(type === undefined ? ['--combo-policy=auto'] : [`--shape-cells=${b.mask.map(at).join('+')}:${type}`, ...fixOf(b.fix)]), `--max-moves=${opt.limit}`, `--search-ms=${opt.seconds[0] * 1000}`];
      const r = frameMode(native(small), args), rows = r.plan && rowsOf(r.text).map(line => line.split(' ').map(t => LETTERS.indexOf(t)));
      const plan = r.plan && judge(rows.flat(), b.mask, r.plan.route);
      row(b.name, b.frame ? 'recorder' : 'native, made smaller', args.join(' '), r.plan ? planText(r.plan) : r.why, r.plan ? (plan ? `yes, ${NAMES[plan.type]}` : 'NO') : '', r.plan ? (rows.flat().join() === b.types.join() ? 'yes' : 'NO') : '', timeText(r));
      row.data({ board: b.name, args, plan: r.plan, shape: plan, why: r.why, ms: r.ms, load: r.load, log: r.text.split('\n').filter(l => /SHAPE_|OUTLINE_|ABORT|ERROR/.test(l)) });
    }
  },
  rate(boards, opt, row) {
    const fixtures = [[DARK_T[0], 4], [{ rows: ['dhhwld', 'hglgwg', 'fwfwdf', 'gwlwlh', 'lgffdf'], mask: [9, 10, 11, 17, 23] }, 0]];
    row.head('beam', 'floor', 'rung', 'states', 'ms (load)', 'microseconds for each state');
    for (let round = 0; round < opt.rounds; round++) for (const [{ rows, mask }, type] of fixtures) for (const [targeted, floor] of [[true, 1], [true, 7], [false, 7]]) for (const [width, moves] of RUNGS) {
      const types = typesOf(rows.join('')), set = new Set(mask), watch = stopWatch();
      const states = withStates(clock => { searchType(types, mask, set, maskBoundary(set), type, floor, moves, width, targeted, Infinity, Infinity); return clock.states; }), time = watch();
      row(targeted ? 'targeted' : 'scored', floor === 1 ? 'shape alone' : `${floor}+`, `${width} x ${moves}`, states, timeText(time), (time.ms * 1000 / states).toFixed(1));
      row.data({ targeted, floor, width, states, ...time });
    }
  }
};

/** LOOK(file) for each picture below opt.sweep (a folder of the recordings): the rows with a border, and at the end the counts of all. */
function sweep(opt, row, head, look) {
  const files = [], walk = dir => fs.readdirSync(dir, { withFileTypes: true }).forEach(e => { const file = path.join(dir, e.name); if (e.isDirectory()) walk(file); else if (opt.name.test(e.name)) files.push(file); });
  opt.sweep.forEach(dir => walk(path.join(opt.shots, dir)));
  files.sort();
  const mine = files.filter((_, i) => !opt.part || i % opt.part[1] === opt.part[0]), counts = {};
  row.head(...head);
  for (const file of mine) {
    let r;
    try { r = look(file); } catch (error) { r = { key: `not read: ${error.message.slice(0, 60)}` }; }
    if (r === null) continue;
    const key = r.none ? 'no border' : r.key;
    counts[key] = (counts[key] || 0) + 1;
    const name = path.relative(opt.shots, file).replace(/\\/g, '/');
    if (r.cells) { row(name, ...r.cells); row.data({ file: name, cells: r.cells, ...r.data }); }
  }
  row.note(`${mine.length} of ${files.length} files: ${Object.entries(counts).map(([key, n]) => `${n} ${key}`).join('; ')}`);
  row.data({ files: mine.length, counts });
}

function options(argv) {
  const opt = { seconds: [2, 8], us: 1000 * STEP_MS, limit: 120, passes: PASSES, rounds: 3, name: /\.ref\.raw$/i, states: [300000, 1200000] };
  const number = (key, value, min, max) => { if (!/^\d+(\.\d+)?$/.test(value) || +value < min || +value > max) throw Error(`${key}: a number from ${min} to ${max}`); return +value; };
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key === '--json') { opt.json = true; continue; }
    const value = argv[++i];
    if (value === undefined || value.startsWith('--')) throw Error(`no value for ${key}`);
    if (key === '--board') opt.board = value.split(',');
    else if (key === '--type') { if (!['any', 'wants'].includes(value) && !(value.length === 1 && LETTERS.includes(value))) throw Error('--type: any, wants, w, f, g, l, d or h'); opt.type = value; }
    else if (key === '--seconds') opt.seconds = value.split(',').map(v => number(key, v, 0.1, 60));
    else if (key === '--states') opt.states = value.split(',').map(v => Math.floor(number(key, v, 1000, 1e8)));
    else if (key === '--us') opt.us = number(key, value, 1, 1000);
    else if (key === '--limit') opt.limit = Math.floor(number(key, value, 1, 200));
    else if (key === '--rounds') opt.rounds = Math.floor(number(key, value, 1, 50));
    else if (key === '--beams') { opt.passes = value.split('/').map(pass => pass.split(',')); if (opt.passes.some(beams => !beams.every(b => /^(T|S|M\d{1,2})$/.test(b)) || new Set(beams).size !== beams.length)) throw Error('--beams: T, S and M1 to M99, each one time in a pass, a / between two passes'); }
    else if (key === '--part') { const m = /^(\d+)\/(\d+)$/.exec(value); if (!m || +m[1] >= +m[2]) throw Error('--part: I/N with I from 0 to N - 1'); opt.part = [+m[1], +m[2]]; }
    else if (key === '--sweep') opt.sweep = value.split(',');
    else if (key === '--name') opt.name = new RegExp(value, 'i');
    else if (key === '--shots') opt.shots = value;
    else throw Error(`unknown option ${key}`);
  }
  return opt;
}

/** ROW(...cells) prints a line of a Markdown table on stdout; with --json ROW.data(object) prints the same result as a JSON line on stderr, so one run gives both. */
function printer(json, print = text => process.stdout.write(`${text}\n`), printData = text => process.stderr.write(`${text}\n`)) {
  const line = cells => print(`| ${cells.map(c => String(c ?? '')).join(' | ')} |`);
  let width = 0;
  const row = (...cells) => { row.count++; line([...cells, ...Array(Math.max(0, width - cells.length)).fill('')]); };
  row.count = 0;
  row.head = (...cells) => { width = cells.length; line(cells); line(cells.map(() => '---')); };
  row.data = object => { if (json) printData(JSON.stringify(object)); };
  row.note = text => print(`\n${text}`);
  return row;
}

async function main(argv) {
  const command = COMMANDS[argv[0]];
  if (!command) throw Error(`use one of: ${Object.keys(COMMANDS).join(', ')} (the head of phone/bench-shape.js has the options)`);
  const opt = options(argv.slice(1));
  try { os.setPriority(os.constants.priority.PRIORITY_BELOW_NORMAL); } catch { /* macOS: a process that has a lower priority already cannot set it */ }
  opt.shots = shotsOf(opt.shots);
  const row = printer(opt.json);
  if (argv[0] === 'keep') { const names = SHIELDED.map(b => b.name), other = (opt.board ?? []).filter(n => !names.includes(n)); if (other.length) throw Error(`no board ${other.join(', ')}; there are: ${names.join(', ')}`); await command([], opt, row); row.note(`complete: ${row.count} rows`); return; }
  const wanted = opt.board ?? (argv[0] === 'named' ? PLAIN_BOARDS : BOARDS.map(b => b.name)), unknown = wanted.filter(name => !BOARDS.some(b => b.name === name));
  if (unknown.length) throw Error(`no board ${unknown.join(', ')}; there are: ${BOARDS.map(b => b.name).join(', ')}`);
  const boards = argv[0] === 'rate' || opt.sweep ? [] : BOARDS.filter(b => wanted.includes(b.name)).map(b => loadBoard(b, opt.shots));
  await command(boards, opt, row);
  row.note(`complete: ${row.count} rows`);   // a run that was cut has no such line
}

if (require.main === module) main(process.argv.slice(2)).catch(error => { console.error(`bench-shape: ${error.message}`); process.exitCode = 1; });
module.exports = { BOARDS, COMMANDS, RUNGS, SHIELDED, anyOrder, bestAt, borderOf, byCount, cellsOf, cellsText, half, judge, loadBoard, maskOf, native, options, ordinary, pathOf, picture, png, printer, readerLines, rowsOf, staying, stepDown, stepUp, typesOf, whyNot, withStates };
