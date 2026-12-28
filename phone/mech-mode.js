'use strict';
// Work order 75: the command line side of mech-search.js, called by phone/autospin.js after the board is detected (dry only, like --puzzle).
//   --l-groups=N[,c]       first batch: at least N groups, each exactly an L of five runes (ES7279/7280/7281; ,c = the colour variants ES7284..7296). Work order 163, points 9 and 9b: then more combos in
//                          the first batch beside them (moreCombos of mech-search.js): the leader skills of the game start at 5 combos. The first route stays when nothing better comes.
//                          With no type a Heart group comes last (issue #155, L4): when the plan needs one, a second search looks for as many groups with fewer Heart ones (`withoutHeart`).
//                          At the end the plan gives way to one with the same groups, as many combos and fewer corners in its route (issue #193, `straighter`).
//   --shape-groups=S,N[,c] the same for another shape of five (work order 177, issue #180): S = T (three in a line and two more from the middle one, in each of the four directions) or + (T字限盾, 十字限盾).
//                          The same searches, checks and budgets. L is not one of its shapes: it has its option.
//   --squares=K,c|a        first batch: at least one group that is exactly a KxK square (K 3 or 4) of colour c (a = any colour): 靈罩 earns a layer
//   --colour-runes=c,N     first batch: as many runes of colour c as possible, up to N (the marked runes of an 氣 aura are all runes of that colour)
// Allowed with them: --dry, --turn-frame, --raw-board-log, --mark-cells (plain colours under a known mark), --max-moves, --route-room, --search-states, --ladder, --work-log, and with the shapes of five --search-ms.
// The budget is a number of states, so the plan is the same on every machine. --l-groups and --shape-groups: the first phase (the groups) has 600,000 states at most, as before. The second one (the combos) has its own budget of
// quick states: 3,000 x --search-ms, 12 million at most (2000 = fast: 6 million, 2 to 5 s on the PC of the owner; 8000, the default: 12 million, 4 to 10 s). --search-states=N: N for each phase (600,000 at most for the first).
// One time limit stands beside both phases together (search-limit.js: 10 s for --search-ms=2000, 18 s for the default, from the start of the program; 0 = none). The first phase has half of it at most, because
// the second one also finds a plan where the first one found none, and it is quicker: on a board of the battle the first phase had no route after 600,000 states (1.6 s), the second one a plan after 0.1 s.
// The limit can only cut: the best plan so far is the answer.
// Anything else is refused (ABORT=mech-combined): no other shield rule is solved together with these targets here.
const mech = require('./mech-search');
const { limitOf } = require('./search-limit');
const { Board, BoardSimulator } = require('../algorithm.js');

const OPTION = /^--(l-groups|shape-groups|squares|colour-runes)=([a-zT0-9,+]+)$/;
const PREFIX = { 'l-groups': 'L_GROUPS', 'shape-groups': 'SHAPE_GROUPS', squares: 'SQUARES' };   // how the lines of a target begin
const FIVES = ['l-groups', 'shape-groups'];   // the shapes of five: the kinds with the second phase and the time limit
const ALLOWED = [/^--dry$/, /^--turn-frame$/, /^--spin-frame$/, /^--raw-board-log$/, /^--work-log$/, /^--ladder$/, /^--(?:max-moves|route-room|search-states)=\d{1,9}$/,
  /^--mark-cells=/, /^--board$/, /^--no-final$/];
const FIRST_STATES = 600000, MORE_STATES = 12000000, STATES_PER_MS = 3000, TIME = /^--search-ms=\d{1,9}$/, DEFAULT_MS = 8000, FIRST_PART = 0.5;
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];

function parseTarget(args) {
  const found = args.map(a => OPTION.exec(a)).filter(Boolean);
  if (found.length !== 1) throw Error('Use exactly one of --l-groups, --shape-groups, --squares, --colour-runes');
  const [, kind, raw] = found[0];
  const colour = c => { const i = mech.LETTERS.indexOf(c); if (c.length !== 1 || i < 0) throw Error(`Unknown colour letter "${c}" (w f g l d h)`); return i; };
  if (kind === 'l-groups') {
    const m = /^([1-3])(?:,([wfgldh]))?$/.exec(raw);
    if (!m) throw Error('--l-groups=N[,colour] with N 1 to 3');
    return { kind, shape: 'L', count: +m[1], colour: m[2] ? colour(m[2]) : null };
  }
  if (kind === 'shape-groups') {
    const m = /^([T+]),([1-3])(?:,([wfgldh]))?$/.exec(raw);
    if (!m) throw Error('--shape-groups=SHAPE,N[,colour] with the shape T or +, and N 1 to 3 (an L is --l-groups)');
    return { kind, shape: m[1], count: +m[2], colour: m[3] ? colour(m[3]) : null };
  }
  if (kind === 'squares') {
    const m = /^([34]),([wfgldha])$/.exec(raw);
    if (!m) throw Error('--squares=K,colour with K 3 or 4 and a colour letter, or a for any colour');
    return { kind, shape: 'square' + m[1], count: 1, colour: m[2] === 'a' ? null : colour(m[2]) };
  }
  const m = /^([wfgldh]),([1-9]|[12][0-9]|30)$/.exec(raw);
  if (!m) throw Error('--colour-runes=colour,N with N 1 to 30');
  return { kind, colour: colour(m[1]), cap: +m[2] };
}

function num(args, name, def) {
  const hit = args.find(a => a.startsWith(name + '='));
  return hit ? Number(hit.slice(name.length + 1)) : def;
}

// RUN(args, cells, io): cells are the detected cells of autospin (each {type, ...}), io.cellLabel / io.logBoard / io.TYPE_NAMES its helpers, io.started the start of the program on the clock performance.now()
// (a test can give a clock of its own: io.now).
function run(args, cells, io) {
  const out = line => console.log('[TOS] ' + line);
  if (!args.includes('--dry')) throw Error('The mechanic targets (--l-groups, --shape-groups, --squares, --colour-runes) run only with --dry (turn.py or spin.sh send the route)');
  const other = /^--shape-groups=([T+])/m.exec(args.join('\n')), of = other ? `${other[1]} shape: ` : '';   // a refusal names the shape, for the words of the phone (bridge/phone_texts.py); those of an L are as before
  for (const a of args) {
    if (OPTION.test(a) || ALLOWED.some(r => r.test(a)) || !a.startsWith('--') || (TIME.test(a) && args.some(b => /^--(?:l|shape)-groups=/.test(b)))) continue;
    out(`ABORT=mech-combined ${of}${a} cannot be combined with a mechanic target; only ${ALLOWED.map(r => r.source).join(' ')} are accepted (no touch sent)`);
    return;
  }
  const target = parseTarget(args);
  const labels = cells.map(row => row.map(c => io.cellLabel(c)));
  const bad = [];
  labels.forEach((row, y) => row.forEach((l, x) => { if (!NAMES.includes(l)) bad.push(`${x},${y}:${l}`); }));
  if (bad.length) { out(`ABORT=mech-unknown-cell ${of}${bad.join(' ')}: the mechanic targets work on plain runes only (no touch sent)`); return; }
  const types = labels.flat().map(l => NAMES.indexOf(l));
  const maxMoves = num(args, '--max-moves', 30);
  const five = FIVES.includes(target.kind), budget = Math.min(num(args, '--search-states', FIRST_STATES), five ? FIRST_STATES : Infinity);
  out(`MAX_MOVES=${maxMoves} (route limit in cells from the caller; the solver never returns a longer route)`);
  const colourText = target.colour === null ? 'any' : NAMES[target.colour];
  if (target.kind === 'colour-runes') out(`MECH_TARGET=colour-runes colour=${colourText} cap=${target.cap} (first batch only; the runes of the aura colour are the marked runes)`);
  else if (target.kind === 'squares') out(`MECH_TARGET=squares shape=${target.shape} colour=${colourText} groups=1 (a first-batch group that is exactly the square)`);
  else if (target.kind === 'shape-groups') out(`MECH_TARGET=shape-groups shape=${target.shape} groups=${target.count} colour=${colourText} (a first-batch group that is exactly ${target.shape === 'T' ? 'three runes in a line and two more from the middle one; 4 directions' : 'one rune and its four neighbours'})`);
  else out(`MECH_TARGET=l-groups shape=L groups=${target.count} colour=${colourText} (a first-batch group that is exactly two arms of 3 runes sharing the elbow; 4 rotations)`);
  const searchMs = num(args, '--search-ms', DEFAULT_MS), limitMs = five ? limitOf(searchMs) : 0, now = io.now ?? (() => performance.now()), started = io.started ?? now();
  const late = (part = 1) => limitMs > 0 && now() - started >= limitMs * part;
  const t0 = Date.now();
  // ladder: a first search, then a wider one inside the same work budget (counted in states; the time limit of --l-groups can cut it)
  const rungs = [[100, Math.floor(budget * 0.4)], [300, budget - Math.floor(budget * 0.4)]];
  let result = null, used = 0, reached = rungs[0];
  for (const [beam, states] of rungs) {
    reached = [beam, states];
    result = target.kind === 'colour-runes'
      ? mech.planColourRuns(types, { colour: target.colour, cap: target.cap, maxMoves, beam: beam + 100, states })
      : mech.planShapes(types, { shape: target.shape, count: target.count, colour: target.colour, maxMoves, beam, states, late: () => late(FIRST_PART) });
    used += result.states;
    out(`ESCALATE beam=${beam} maxPath=${maxMoves} result=${result.path ? 'met' : 'short'} states=${result.states}${result.late ? ' stopped_by=time' : ''}`);
    if (result.path || result.proven || result.late) break;
  }
  if (five && !result.proven) {
    const room = { maxMoves, states: num(args, '--search-states', Math.min(MORE_STATES, (searchMs || DEFAULT_MS) * STATES_PER_MS)), used, limitMs, late, now, step: 0 };
    result = more(types, target, result, room, out);
    if (result.path) result = straighter(types, target, withoutHeart(types, target, result, room, out), room, out);
  }
  if (!result.path) { out(`ABORT=mech-not-found ${of}${result.why} (no touch sent)`); return; }
  const path = result.path;
  const board = new Board(6, 5);
  board.fromArray(Array.from({ length: 5 }, (_, y) => result.after.slice(y * 6, y * 6 + 6)));
  const sim = BoardSimulator.resolve(board, {});
  out(`SOLVE ms=${Date.now() - t0} engine=MechSearch(${target.kind}) start=${path[0].x},${path[0].y} moves=${path.length - 1} first=${sim.firstCombos} firstAttr=0 firstRunes=${sim.firstRunes} combos=${sim.totalCombos} chains=${sim.chains} weight=0`);
  out('PATH=' + path.map(p => `${p.x},${p.y}`).join(' '));
  const afterRows = Array.from({ length: 5 }, (_, y) => result.after.slice(y * 6, y * 6 + 6).map(t => NAMES[t]));
  io.logBoard('BOARD — AFTER DRAG, BEFORE DISSOLVE', afterRows, 'BOARD_AFTER_ROW');
  const first = sim.groups.slice(0, sim.firstCombos).flatMap(g => g.cells);
  out('FIRST_WAVE_CLEARED=' + first.map(([x, y]) => `${x},${y}`).join(' '));
  if (target.kind === 'colour-runes') {
    const n = mech.firstCount(result.after, target.colour);
    out(`COLOUR_RUNES=${colourText}:${n} cap=${target.cap}`);
    if (n < target.cap) out(`COLOUR_RUNES_NOTE=${n} of the cap ${target.cap}: the best route found inside the work budget (not a proof that no route clears more)`);
    out(`COLOUR_RUNES_RESULT=${colourText}:${n}/${target.cap} ok`);
  } else {
    const { hits } = mech.shapeGroups(result.after, target.shape, target.colour);
    out(`${PREFIX[target.kind]}=${hits.map(h => NAMES[h.type] + '@' + h.cells.map(i => `${i % 6},${(i / 6) | 0}`).join('+')).join(' ')}`);
    out(`${PREFIX[target.kind]}_RESULT=${hits.length}/${target.count} ${hits.length >= target.count ? 'ok' : 'short'}`);
  }
  out('DRY_RUN=1 (no touch sent)');
}

// Work order 163, points 9 and 9b: the second phase of --l-groups and --shape-groups. RESULT: the answer of the first phase, with its route or without one. Returns it, or a plan with at least as many groups and
// more combos in the first batch. The plan is proven here by code that is not the search: the swaps on a Board, and the first batch of BoardSimulator. HEARTS: the most groups that can be Heart ones (`withoutHeart`).
function more(types, target, result, room, out, hearts = Infinity) {
  const { maxMoves, states, used, late, now } = room, began = now(), first = result.path ? result : null, name = PREFIX[target.kind], less = hearts < Infinity;
  const line = (words, p, n) => stepLine(types, target, room, out, words, p, n);
  if (first) line('the first route with the groups', first, used);
  const { best, states: more, over } = mech.moreCombos(types, first, { shape: target.shape, count: target.count, colour: target.colour, hearts, maxMoves, states, late,
    onPlan: (p, by) => line(`${less ? 'fewer Heart groups, ' : ''}beam ${by.beam}`, p, by.states) });
  room.over = over;
  const cut = over === 'time' ? `the search for ${less ? 'fewer Heart groups' : 'more combos'}` : result.late ? 'the search for the groups, which has half of it' : null;
  workLine(target, room, out, `${more} of ${states}`, began, over, cut);
  if (!best) return { ...result, why: `${result.why}, and then ${more} states of the search that also counts the combos (${over === 'time' ? 'cut by the time limit' : over === 'states' ? 'its work budget is used' : 'all its rungs ended: more time changes nothing'})` };   // (issue #155, L3)
  checkPlan(types, target, best, maxMoves, target.count, hearts, first ? first.groups.length : 0);
  return best;
}
/** One line of the log for the plan P that a search found after N states. */
function stepLine(types, target, room, out, words, p, n) {
  const sim = played(types, p.path);
  out(`${PREFIX[target.kind]}_STEP=${++room.step} ${words}: groups=${p.hits.length} first=${sim.firstCombos} combos=${sim.totalCombos} moves=${p.path.length - 1} states=${n}`);
}
/** One line of the log for the work of a search that began at BEGAN: STATES, and what ended it: OVER, and with CUT the time limit, in the middle of this search. */
function workLine(target, room, out, states, began, over, cut) {
  out(`${PREFIX[target.kind]}_WORK states=${states} ms=${Math.round(room.now() - began)} ${cut ? `stopped_by=time (the time limit of ${room.limitMs} ms from the start of the program cut ${cut}: another run can find another plan)`
    : `${over === 'states' ? 'stopped_by=states' : 'finished=all_rungs'} (the same plan on every machine)`}`);
}
/** An Error when PLAN, played here, is longer than MAX_MOVES, does not have COUNT groups with at most HEARTS that must be Heart ones, or has fewer than LEAST combos in the first batch. */
function checkPlan(types, target, plan, maxMoves, count, hearts, least) {
  const sim = played(types, plan.path), batch = sim.groups.slice(0, sim.firstCombos).map(g => g.cells.map(([x, y]) => y * 6 + x).sort((a, b) => a - b).join());
  if (plan.path.length - 1 > maxMoves || plan.hits.length < count || !plan.hits.every(h => batch.includes(h.cells.join())) || mech.heartsNeeded(plan.hits, count) > hearts || sim.firstCombos < least) throw Error(`--${target.kind}: the plan of the second phase failed its own replay (no touch sent)`);
}
// Issue #155, L4 (the owner agreed: the PC uses Heart last): PLAN has the groups that are asked for, but not without a Heart one, and nobody asked for a type. A second search looks for as many groups with fewer
// Heart ones; never for fewer groups. It has the budget of the second phase, and what is left of the ONE time limit. PLAN stays when it finds none, and when the time cuts it (also behind a plan: that one can have few
// combos, and another run another plan); and each plan that needs no Heart group stays as it is. The number of runes says how few Heart groups are possible: below it nobody looks.
function withoutHeart(types, target, plan, room, out) {
  const has = p => p.hits.filter(h => h.type === mech.HEART).length;
  if (target.colour !== null || mech.heartsNeeded(plan.hits, target.count) === 0) return plan;
  const name = PREFIX[target.kind], count = plan.hits.length, counts = mech.colourCounts(types), size = plan.hits[0].cells.length;
  const others = counts.reduce((n, c, type) => n + (type === mech.HEART ? 0 : Math.floor(c / size)), 0), least = Math.max(0, count - others);
  if (least >= has(plan)) { out(`${name}_HEART=${has(plan)} of ${count} groups: the other types have runes for ${others} at most`); return plan; }
  for (let hearts = least; hearts < has(plan); hearts++) {
    const found = more(types, { ...target, count }, { path: null }, room, out, hearts);
    if (room.over === 'time') { out(`${name}_HEART=${has(plan)} of ${count} groups: the time cut the second search, so the first plan stays`); return plan; }
    if (!found.path) continue;
    out(`${name}_HEART=${has(found)} of ${found.hits.length} groups, in the place of ${has(plan)} of ${count} (first=${found.groups.length} for ${plan.groups.length})`);
    return found;
  }
  out(`${name}_HEART=${has(plan)} of ${count} groups: no path with fewer came`);
  return plan;
}
// Issue #193: the last search. When the groups and the number of combos are settled, one wide beam looks for a route with fewer corners to the same groups in the same places (mech.fewerCorners): the finger can lose a
// corner, and then a group is broken. It takes no combo away. PLAN stays when nothing better comes; the time limit can only cut.
function straighter(types, target, plan, room, out) {
  const began = room.now(), count = plan.hits.length, corners = mech.cornersOf(plan.path), { best, states, over } = mech.fewerCorners(types, plan, { shape: target.shape, colour: target.colour, maxMoves: room.maxMoves, late: room.late });
  if (best !== plan) {
    checkPlan(types, target, best, room.maxMoves, count, mech.heartsNeeded(plan.hits, count), plan.groups.length);
    stepLine(types, target, room, out, mech.cornersOf(best.path) < corners ? 'fewer corners' : 'as many corners, fewer moves', best, states);
  }
  workLine(target, room, out, states, began, over, over === 'time' && 'the search for fewer corners');
  out(`${PREFIX[target.kind]}_CORNERS=${mech.cornersOf(best.path)} (before the search for fewer: ${corners})`);
  return best;
}
function played(types, path) {
  const board = new Board(6, 5);
  board.fromArray(Array.from({ length: 5 }, (_, y) => types.slice(y * 6, y * 6 + 6)));
  for (let i = 1; i < path.length; i++) board.swap(path[i - 1].x, path[i - 1].y, path[i].x, path[i].y);
  return BoardSimulator.resolve(board, { shieldRule: null });
}

module.exports = { run, parseTarget };
