'use strict';
/*
Work order 163 (issue #129, part of #82): a shape shield as a target of the frame mode. Somebody marks the cells, the plan fills them and then adds combos.

  node phone/autospin.js --spin-frame --dry --raw-board-log --shape-cells=3,1+4,1+5,1+5,2+5,3:h < FRAME     (--turn-frame is the same, and --board FILE takes a typed board)

WHAT A PLAN PROMISES. When the finger lifts, the marked cells hold ONE type (w f g l d h, or a = any type), and they dissolve in the first batch as ONE group that is exactly these cells: no rune of
the type lies beside them (the rule `exact` of verifyPuzzle in puzzle-route.js; docs/game/puzzle-shield.md). The first batch has as many other combos as the search found. That is the best plan inside
a budget and not a proven maximum. NOT proven on the phone.

BESIDE IT are accepted: --max-moves=N, --first-combos=N+ (one demand: no plan has fewer combos in the first batch), --search-ms=N, --search-states=N, --mark-cells=... (the corrections of the tools, with
a frame), --raw-board-log, --no-final, --work-log. Each other option is refused with its name.

THE SEARCH (order 152 measured the parts, order 163 the score): searchType of puzzle-route.js, three rungs of beam and route length.
  1. The shape alone, with the targeted beam. The first verified route is the plan that stays when nothing better comes.
  2. More combos, upward: 3+, or one above the plan, or the demand at once. PASSES says which beams try a floor. A floor that is met raises the next one at the same rung. A floor that no type and no beam
     of the pass meets goes to the next rung, and after the last rung to the next pass. So the budget is used as long as a beam has not tried the floor.
  Any type: each floor tries the types in the order "most runes inside the shape, then fewest beside it, Heart last". A Heart shape gave no damage with a team without a Heart attacker, so Heart gets a
  floor only when no other type met it at that rung. The plan names its type.

THE BUDGET is a number of states, so the plan is the same on every run and on every machine. --search-ms=N stands for N x 100 states: 2000 (fast) = 200,000, 8000 (full, the default) = 800,000.
--search-states=N gives the number itself. A time limit stands beside it (search-limit.js: 10 s for 2000, 18 s for the default, from the start of the program; --search-ms=0: no time limit, and 800,000
states). It can only cut: the plan is then the best one so far, the log says stopped_by=time, and another run can find another plan. One state took 6 to 8 microseconds on a quiet PC (200,000 states: 1.2 to
1.5 s) and 15 to 60 on a full one: above 50 the limit cuts the fast search, above 22 the default one.

THE STOPS (ABORT=WORD, no plan):
  shape-with-rule   another target or rule beside the shape, with its name
  shape-cells       the marked cells are no shape: not 3 to 9 cells, a cell in no line of three marked cells, more than one group
  shape-differs     the frame shows a complete border, and it is round other cells than the marked ones
  shape-unread      a cell of the board is no plain rune, after the corrections of --mark-cells
  shape-count       too few runes, or no room for the others. The one stop that is a proof, under the rule `exact`
  shape-not-found   the search ended without a plan. NOT a proof
  shape-replay      the plan failed its own replay (a fault of this program, never seen)
THE LINES of a plan: SHAPE_TARGET, SHAPE_BORDER, SHAPE_TYPES, SHAPE_STEP, SHAPE_WORK, SHAPE_TYPE, then the usual lines (SOLVE, PATH, BOARD_AFTER_ROW, FIRST_WAVE_CLEARED), and SHAPE_RESULT=... ok.
*/
const util = require('node:util');
const { Board, BoardSimulator } = require('../algorithm.js');
const { verifyPuzzle, runeCounts, searchType, maskBoundary, validMatchShape } = require('./puzzle-route');
const { limitOf } = require('./search-limit');

const W = 6, H = 5, SIZE = W * H;
const LETTERS = 'wfgldh', NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'], HEART = 5;
const RUNGS = [[700, 30], [1200, 45], [2000, 60]];   // beam, route length (cut to --max-moves)
const TARGETED = true, SCORED = false, MIXED = 4;    // the argument `targeted` of searchType. MIXED: the distance of the runes to the shape, plus 4 points for each combo
const PASSES = [[MIXED], [TARGETED, SCORED]];
const FIRST_FLOOR = 3;                               // after the shape alone (1 or 2 combos by chance)
const DEFAULT_MS = 8000, STATES_PER_MS = 100;

const at = i => `${i % W},${Math.floor(i / W)}`;
const rowsOf = flat => Array.from({ length: H }, (_, y) => flat.slice(y * W, y * W + W));
const beside = i => [i % W > 0 && i - 1, i % W < W - 1 && i + 1, i >= W && i - W, i < SIZE - W && i + W].filter(j => j !== false);

// ---- the option -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
/** The value of --shape-cells: { mask (sorted cell indexes), type (null = any) }, or { why } when it is no shape that can dissolve as one group. */
function shapeOf(text) {
  const m = /^([0-5],[0-4](?:\+[0-5],[0-4])*):([wfgldha])$/.exec(text ?? '');
  if (!m) return { why: `${JSON.stringify(text ?? '')} is not a shape: give the cells as col,row+col,row (col 0 to 5, row 0 to 4), then a colon and the type (w f g l d h, or a = any), for example 3,1+4,1+5,1+5,2+5,3:h` };
  const cells = m[1].split('+').map(c => +c[2] * W + +c[0]), twice = cells.find((c, i) => cells.indexOf(c) !== i);
  if (twice !== undefined) return { why: `${at(twice)} is marked two times` };
  if (cells.length < 3 || cells.length > 9) return { why: `${cells.length} marked cells: a shape has 3 to 9` };
  const set = new Set(cells), inRow = (i, step) => [0, 1, 2].some(k => [0, 1, 2].every(n => { const j = i + (n - k) * step; return set.has(j) && (step === W || Math.floor(j / W) === Math.floor(i / W)); }));
  const lonely = cells.filter(i => !inRow(i, 1) && !inRow(i, W));
  if (lonely.length) return { why: `${lonely.map(at).join(' ')} ${lonely.length === 1 ? 'is' : 'are'} in no line of three marked cells: the marked cells do not dissolve as one group` };
  if (!validMatchShape(set)) return { why: 'the marked cells are more than one group: one shape at a time' };
  return { mask: cells.sort((a, b) => a - b), type: m[2] === 'a' ? null : LETTERS.indexOf(m[2]) };
}

const FLAGS = ['--dry', '--spin-frame', '--turn-frame', '--raw-board-log', '--no-final', '--work-log'];
const VALUES = ['--board', '--mark-cells', '--max-moves', '--first-combos', '--search-ms', '--search-states'];
/** The command line: { given: Map, shapes: the values of each option that begins with --shape (but for --shape-groups: T and + of mech-mode.js, another target), refused: the options that cannot stand beside the shape }. */
function parse(args) {
  const given = new Map(), shapes = [], refused = [];
  for (let i = 0; i < args.length; i++) {
    const text = args[i], cut = text.indexOf('='), key = cut > 0 ? text.slice(0, cut) : text;
    if (FLAGS.includes(text)) { given.set(text, true); continue; }
    const value = cut > 0 ? text.slice(cut + 1) : i + 1 < args.length && !args[i + 1].startsWith('--') ? args[++i] : null;
    if (/^--shape/i.test(key) && key !== '--shape-groups') shapes.push(key === '--shape-cells' ? value : null);
    else if (!VALUES.includes(key) || value === null || given.has(key) || (key === '--first-combos' && !/^(?:[1-9]|10)\+$/.test(value))) refused.push(cut > 0 || value === null ? text : `${text} ${value}`);
    else given.set(key, value);
  }
  const frame = given.has('--spin-frame') || given.has('--turn-frame');
  if (frame && given.has('--board')) refused.push('--board with a frame');
  if (!frame && given.has('--mark-cells')) refused.push('--mark-cells without a frame');
  return { given, shapes, refused, frame };
}

// ---- counting --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
/** What counting says before a search, one entry for each type: { type, have, why, most }. WHY: the reason why the type cannot make the shape (a proof under the rule `exact`), else null.
 *  MOST: no first batch with this shape has more combos (each combo takes three runes of one type, the shape takes exactly its cells). */
function byCount(types, mask) {
  const counts = runeCounts(types), size = mask.length, room = SIZE - size - maskBoundary(new Set(mask)).length;
  const others = type => counts.reduce((sum, n, t) => sum + (t === type ? 0 : Math.floor(n / 3)), 0);
  return counts.map((have, type) => ({
    type, have, most: 1 + Math.floor(Math.max(0, have - size) / 3) + others(type),
    why: have < size ? `the shape needs ${size} ${NAMES[type]}, the board has ${have}`
      : have - size > room ? `${have - size} ${NAMES[type]} are left over, and only ${room} cells are neither in the shape nor beside it` : null
  }));
}

/** The order in which `any` tries the types: most runes inside the shape first, then the fewest beside it, and Heart last. */
function anyOrder(types, mask, feasible) {
  const around = maskBoundary(new Set(mask)), count = (cells, type) => cells.filter(i => types[i] === type).length;
  return feasible.slice().sort((a, b) => (a === HEART) - (b === HEART) || count(mask, b) - count(mask, a) || count(around, a) - count(around, b) || a - b);
}

// ---- the search ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
/**
 * The budget and the time limit as ONE deadline. searchType compares its clock with the deadline one time for each state that it opens (and `performance.now() >= meter` asks valueOf). So each question
 * counts one state, and the answer is "over" when the budget is used or the time limit is reached. The clock decides nothing before the limit. STARTED: from when the limit counts (null: from here).
 */
class Meter {
  constructor(budget, limitMs, now, started) { const began = now(); Object.assign(this, { budget, limitMs, now, began, started: started ?? began, states: 0, over: null }); }
  ms() { return this.now() - this.began; }
  valueOf() {
    if (this.over === null) {
      this.states++;
      if (this.states >= this.budget) this.over = 'states';
      else if (this.limitMs > 0 && this.now() - this.started >= this.limitMs) this.over = 'time';
    }
    return this.over === null ? Infinity : -Infinity;
  }
}

/** The board after PATH and its combos in all batches (no skyfall), without code of the search: the swaps one by one on a Board, then BoardSimulator.resolve. */
function play(types, path) {
  const board = new Board(W, H);
  board.fromArray(rowsOf(types));
  for (let i = 1; i < path.length; i++) board.swap(path[i - 1].x, path[i - 1].y, path[i].x, path[i].y);
  return { after: board.grid.flat(), sim: BoardSimulator.resolve(board, { shieldRule: null }) };
}

/**
 * The search. CANDIDATES: the types in their order. DEMAND: no plan has fewer combos in the first batch. Returns { alone, best, states, ms, over, all }:
 *   alone  the first plan (the shape alone), also when it is below the demand;   best  the plan, or null;
 *   over   'states' or 'time' when the search was cut, else null: it tried every rung, or (all = true) no more combos are possible by count.
 * ONPLAN(plan, { floor, beam, width, states }) is called for each plan, each one better than the one before. A bigger budget only adds plans at the end.
 */
function search(types, mask, { candidates, demand = 1, maxMoves, budget, limitMs = 0, started = null, passes = PASSES, now = () => performance.now(), onPlan = () => {} }) {
  const set = new Set(mask), boundary = maskBoundary(set), meter = new Meter(budget, limitMs, now, started), most = byCount(types, mask).map(c => c.most);
  const rungs = RUNGS.map(([width, moves]) => [width, Math.min(moves, maxMoves)]);
  const attempt = (type, floor, [width, moves], beam) => {
    if (meter.over !== null || floor > most[type]) return null;
    const found = searchType(types, mask, set, boundary, type, floor, moves, width, beam, meter, meter);
    if (!found) return null;
    const { sim } = play(types, found.path), plan = { type, first: sim.firstCombos, total: sim.totalCombos, moves: found.path.length - 1, path: found.path };
    onPlan(plan, { floor, beam, width, states: meter.states });
    return plan;
  };
  const first = (floor, rung, beams) => { for (const type of candidates) for (const beam of beams) { const plan = attempt(type, floor, rung, beam); if (plan) return plan; } return null; };
  let alone = null, best = null;
  for (const rung of rungs) if ((alone = first(1, rung, [TARGETED]))) break;
  const ceiling = Math.max(...candidates.map(type => most[type]));
  let floor = demand;
  if (alone && alone.first >= demand) { best = alone; floor = Math.max(FIRST_FLOOR, alone.first + 1); }
  if (alone) for (const beams of passes) for (const rung of rungs) for (let plan; (plan = first(floor, rung, beams));) { best = plan; floor = plan.first + 1; }
  if (best !== null && best.first === 1 && floor === FIRST_FLOOR) {   // issue #155, L5: no rung has a plan with three combos, so one with two is looked for, with the states that are left
    floor = 2;
    for (const beams of passes) for (const rung of rungs) if (best.first === 1) { const plan = first(floor, rung, beams); if (plan) { best = plan; floor = plan.first + 1; } }
  }
  return { alone, best, states: meter.states, ms: meter.ms(), over: meter.over, all: best !== null && floor > ceiling };
}

// ---- the proof -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
/** Does the plan do what it says? [] when it does, else one sentence for each fault. Nothing here is code of the search: the own replay above, the first batch of BoardSimulator, and verifyPuzzle. */
function faults(types, mask, plan, { type = null, demand = 1, maxMoves }) {
  const { path } = plan, wrong = [];
  const steps = Array.isArray(path) && path.length > 1 && path.every(p => p && Number.isInteger(p.x) && Number.isInteger(p.y) && p.x >= 0 && p.x < W && p.y >= 0 && p.y < H)
    && path.every((p, i) => i === 0 || Math.abs(p.x - path[i - 1].x) + Math.abs(p.y - path[i - 1].y) === 1);
  if (!steps) return ['the route is no walk from cell to cell on the board'];
  if (path.length - 1 > maxMoves) wrong.push(`the route has ${path.length - 1} moves, the limit is ${maxMoves}`);
  if (type !== null && plan.type !== type) wrong.push(`the type is ${NAMES[plan.type]}, ${NAMES[type]} was asked`);
  const { after, sim } = play(types, path), groups = sim.groups.slice(0, sim.firstCombos).map(g => ({ type: g.type, cells: g.cells.map(([x, y]) => y * W + x).sort((a, b) => a - b).join() }));
  if (!groups.some(g => g.type === plan.type && g.cells === mask.join())) wrong.push('no group of the first batch is exactly the marked cells, of the type of the plan');
  const near = [...new Set(mask.flatMap(beside))].filter(i => !mask.includes(i) && after[i] === plan.type);
  if (near.length) wrong.push(`a rune of the type lies beside the shape: ${near.map(at).join(' ')}`);
  if (sim.firstCombos < demand) wrong.push(`${sim.firstCombos} combos in the first batch, ${demand}+ was asked`);
  if (plan.first !== sim.firstCombos || plan.total !== sim.totalCombos || plan.moves !== path.length - 1) wrong.push(`the plan says ${plan.first} / ${plan.total} / ${plan.moves}, the replay ${sim.firstCombos} / ${sim.totalCombos} / ${path.length - 1}`);
  const second = verifyPuzzle(types, mask, path, { type: plan.type, minCombos: demand });
  if (!second || second.combos !== sim.firstCombos) wrong.push('verifyPuzzle does not confirm the plan');
  return wrong;
}

// ---- the frame -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
/**
 * The frame on stdin through the reader of the frame mode itself, as the tools ask it (--turn-frame --inspect-cells --outline-ignored), with their corrections (MARKS).
 * { lines: what it says beside its answer, labels, unread: [index], border: { state: complete | uncertain | none, cells }, stop: a stop of another kind than an unread cell, or null }.
 */
async function readFrame(marks, solve) {
  const text = [], log = console.log, argv = process.argv;
  console.log = (...a) => { text.push(util.format(...a)); };
  process.argv = [argv[0], argv[1], '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb', '--outline-ignored', ...(marks === undefined ? [] : [`--mark-cells=${marks}`])];
  try { await solve(); } finally { console.log = log; process.argv = argv; }
  const lines = text.join('\n').split('\n'), line = name => { const hit = lines.find(l => l.startsWith(`[TOS] ${name}=`)); return hit === undefined ? null : hit.slice(name.length + 7); };
  const plain = line('ORDINARY_CELLS'), each = line('CELL_RGB'), seen = line('OUTLINE_SEEN'), stop = line('ABORT');
  const border = seen === null ? { state: 'none' } : /^complete cells=[\d,]+$/.test(seen) ? { state: 'complete', cells: seen.slice(15).split(',').map(Number).sort((a, b) => a - b) } : { state: 'uncertain' };
  const answer = { lines: lines.filter(l => !/^\[TOS\] (?:ORDINARY_CELLS|CELL_RGB|ABORT)=/.test(l)), border, stop: stop !== null && !stop.startsWith('unknown-or-special ') ? stop : null };
  if (answer.stop !== null) return answer;
  const cells = plain !== null ? plain.split(',').map(label => [label, '0']) : (each ?? '').split(',').map(entry => (/^(.*):[\d.]*:([01])$/.exec(entry) ?? []).slice(1));   // label, 1 = the reader is not sure
  const unread = unreadCells(cells.map(c => c[0]), cells.map(c => c[1] !== '0'));
  if (cells.length !== SIZE || cells.some(c => !c[0]) || (stop === null) !== (plain !== null) || (stop !== null && !unread.length)) throw Error('--shape-cells: the reader of the frame gave no clear answer for the 30 cells (no touch sent)');
  return { ...answer, labels: cells.map(c => c[0]), unread };
}
/** The cells that are no plain rune: another label than the name of a type, or a mark (MARKED). */
const unreadCells = (labels, marked) => labels.flatMap((label, i) => (marked[i] || !NAMES.includes(label) ? [i] : []));

// ---- the command ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const BORDER = {
  same: 'the border on the frame is round the marked cells', uncertain: 'the reader sees a border and not its cells: nothing on the frame proves the marked cells',
  none: 'the reader sees no border on the frame: nothing on it proves the marked cells', typed: 'a typed board has no border: nothing proves the marked cells'
};
const cellText = mask => mask.map(at).join('+');

/** RUN(args, io), called by autospin.js. io: solve (the ordinary solve on process.argv, used for its frame reader), readBoard(file), cellLabel(cell), logBoard, started (the start of the program on the clock
 *  performance.now()); a test can give its own search and its own clock (now). */
async function run(args, io) {
  const out = line => console.log('[TOS] ' + line), stop = (word, text) => { out(`ABORT=${word} ${text} (no touch sent)`); };
  const { given, shapes, refused, frame } = parse(args);
  if (!given.has('--dry')) throw Error('--shape-cells runs only with --dry: spin.sh or turn.py send a route, this program does not (no touch sent)');
  if (refused.length) return stop('shape-with-rule', `${refused.join(' ')} cannot be combined with --shape-cells; accepted beside it: ${[...FLAGS, ...VALUES].join(' ').replace('--first-combos', '--first-combos=N+')}`);
  const shape = shapes.length === 1 ? shapeOf(shapes[0]) : { why: `${shapes.length} shapes: one shape at a time` };
  if (shape.why) return stop('shape-cells', shape.why);
  if (!frame && !given.has('--board')) throw Error('--shape-cells plans a frame on stdin (--spin-frame or --turn-frame) or a typed board (--board FILE): there is no live capture (no touch sent)');
  const number = (key, def, min) => { const raw = given.get(key) ?? String(def); if (!/^\d{1,9}$/.test(raw) || +raw < min) throw Error(`${key} must be a whole number, ${min} or more (no touch sent)`); return +raw; };
  const maxMoves = number('--max-moves', 30, 1), ms = number('--search-ms', DEFAULT_MS, 0), budget = number('--search-states', (ms || DEFAULT_MS) * STATES_PER_MS, 1), limitMs = limitOf(ms);
  const { mask } = shape, demand = given.has('--first-combos') ? parseInt(given.get('--first-combos'), 10) : 1;

  let labels, unread, border = 'typed';
  if (frame) {
    const read = await readFrame(given.get('--mark-cells'), io.solve);
    read.lines.forEach(line => console.log(line));
    border = read.border.state === 'complete' ? 'same' : read.border.state;
    if (border === 'same' && read.border.cells.join() !== mask.join()) return stop('shape-differs', `the border on the frame is round ${cellText(read.border.cells)}, the marked cells are ${cellText(mask)}`);
    if (read.stop !== null) return out(`ABORT=${read.stop}`);
    ({ labels, unread } = read);
  } else {
    const cells = io.readBoard(given.get('--board')).flat();
    labels = cells.map(c => io.cellLabel(c));
    unread = unreadCells(labels, cells.map(c => (c.flags ?? 0) !== 0));
  }
  if (unread.length) return stop('shape-unread', `${unread.map(i => `${at(i)}:${labels[i]}${NAMES.includes(labels[i]) ? '?' : ''}`).join(' ')}: the shape is planned on 30 plain runes`);
  out('SEALED_COLS=[] (each cell is a plain rune)');
  io.logBoard('BOARD — DETECTED', rowsOf(labels), 'BOARD_ROW');

  const types = labels.map(label => NAMES.indexOf(label)), asked = shape.type === null ? 'any' : NAMES[shape.type];
  out(`MAX_MOVES=${maxMoves} (route limit in cells from the caller; the solver never returns a longer route)`);
  out(`SHAPE_TARGET=${cellText(mask)} type=${asked} first_combos=${demand}+ (the marked cells hold one type and dissolve in the first batch as one group, exactly these cells; then as many combos as the search finds)`);
  out(`SHAPE_BORDER=${border} (${BORDER[border]})`);
  const count = byCount(types, mask).filter(c => shape.type === null || c.type === shape.type), able = count.filter(c => c.why === null), enough = able.filter(c => c.most >= demand);
  if (!enough.length) {
    const why = able.length ? able.map(c => `${NAMES[c.type]}: at most ${c.most} combos in the first batch with this shape, ${demand}+ was asked`) : count.map(c => c.why);
    return stop('shape-count', `${why.join('; ')} (a proof by counting under the rule of the planner: exactly the marked cells, no rune of the type beside them. No search can change it)`);
  }
  const candidates = anyOrder(types, mask, enough.map(c => c.type));
  if (shape.type === null) out(`SHAPE_TYPES=${candidates.map(t => NAMES[t]).join(',')} (the order of the search${candidates.includes(HEART) && candidates.length > 1 ? ', Heart last' : ''}; not possible by count: ${count.filter(c => !enough.includes(c)).map(c => `${NAMES[c.type]} ${c.have}`).join(', ') || 'none'})`);

  let step = 0;
  const found = (io.search ?? search)(types, mask, { candidates, demand, maxMoves, budget, limitMs, started: io.started, now: io.now,
    onPlan: (p, by) => out(`SHAPE_STEP=${++step} ${by.floor === 1 ? 'the shape alone' : `${by.floor}+`}: ${NAMES[p.type]} first=${p.first} combos=${p.total} moves=${p.moves} beam=${by.width} states=${by.states}`) });
  const cut = found.over === 'time' ? `stopped_by=time (the time limit of ${limitMs} ms from the start of the program cut the search: another run can find another plan)`
    : found.over === 'states' ? 'stopped_by=states (the same plan on every machine)' : `finished=${found.all ? 'most_by_count' : 'all_rungs'} (the same plan on every machine)`;
  out(`SHAPE_WORK states=${found.states} of ${budget} ms=${Math.round(found.ms)} ${cut}`);
  const plan = found.best;
  if (!plan) {
    const wanted = demand > 1 ? ` with ${demand}+ combos in the first batch` : '';
    return stop('shape-not-found', `no route of at most ${maxMoves} moves that makes the shape${wanted} was found in ${found.states} states${found.over === 'time' ? `, stopped_by=time after ${limitMs} ms` : ''}${demand > 1 && found.alone ? ` (the shape was found with ${found.alone.first})` : ''}: NOT a proof that none exists`);
  }
  const wrong = faults(types, mask, plan, { type: shape.type, demand, maxMoves });
  if (wrong.length) return stop('shape-replay', `the plan failed its own replay: ${wrong.join('; ')}`);

  const { after, sim } = play(types, plan.path), start = plan.path[0];
  out(`SHAPE_TYPE=${NAMES[plan.type]} asked=${asked}${shape.type === null && plan.type === HEART ? ' (a Heart shape gave no damage with a team without a Heart attacker)' : ''}`);
  out(`SOLVE ms=${Math.round(found.ms)} engine=ShapeSearch start=${start.x},${start.y} moves=${plan.moves} first=${sim.firstCombos} firstAttr=${sim.firstAttrCombos} firstRunes=${sim.firstRunes} combos=${sim.totalCombos} chains=${sim.chains} weight=0`);
  out('PATH=' + plan.path.map(p => `${p.x},${p.y}`).join(' '));
  if (given.has('--work-log')) out(`SEARCH_WORK states=${found.states} of ${budget}`);
  io.logBoard('BOARD — AFTER DRAG, BEFORE DISSOLVE', rowsOf(after.map(t => NAMES[t])), 'BOARD_AFTER_ROW');
  out('FIRST_WAVE_CLEARED=' + sim.groups.slice(0, sim.firstCombos).flatMap(g => g.cells).map(([x, y]) => `${x},${y}`).join(' '));
  out(`SHAPE_RESULT=${NAMES[plan.type]}@${cellText(mask)} first=${sim.firstCombos} combos=${sim.totalCombos} ok`);
  out('DRY_RUN=1 (no touch sent)');
}

module.exports = { run, search, faults, play, shapeOf, parse, byCount, anyOrder, readFrame, RUNGS, PASSES, TARGETED, SCORED, MIXED, FLAGS, VALUES, STATES_PER_MS };
