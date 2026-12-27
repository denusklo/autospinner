'use strict';
// Work order 75: the command line side of mech-search.js, called by phone/autospin.js after the board is detected (dry only, like --puzzle).
//   --l-groups=N[,c]       first batch: at least N groups, each exactly an L of five runes (ES7279/7280/7281; ,c = the colour variants ES7284..7296). Work order 163, points 9 and 9b: then more combos in
//                          the first batch beside them (moreCombos of mech-search.js): the leader skills of the game start at 5 combos. The first route stays when nothing better comes.
//   --squares=K,c|a        first batch: at least one group that is exactly a KxK square (K 3 or 4) of colour c (a = any colour): 靈罩 earns a layer
//   --colour-runes=c,N     first batch: as many runes of colour c as possible, up to N (the marked runes of an 氣 aura are all runes of that colour)
// Allowed with them: --dry, --turn-frame, --raw-board-log, --mark-cells (plain colours under a known mark), --max-moves, --route-room, --search-states, --ladder, --work-log, and with --l-groups --search-ms.
// The budget is a number of states, so the plan is the same on every machine. --l-groups: the first phase (the groups) has 600,000 states at most, as before. The second one (the combos) has its own budget of
// quick states: 3,000 x --search-ms, 12 million at most (2000 = fast: 6 million, 2 to 5 s on the PC of the owner; 8000, the default: 12 million, 4 to 10 s). --search-states=N: N for each phase (600,000 at most for the first).
// One time limit stands beside both phases together (search-limit.js: 10 s for --search-ms=2000, 18 s for the default, from the start of the program; 0 = none). The first phase has half of it at most, because
// the second one also finds a plan where the first one found none, and it is quicker: on a board of the battle the first phase had no route after 600,000 states (1.6 s), the second one a plan after 0.1 s.
// The limit can only cut: the best plan so far is the answer.
// Anything else is refused (ABORT=mech-combined): no other shield rule is solved together with these targets here.
const mech = require('./mech-search');
const { limitOf } = require('./search-limit');
const { Board, BoardSimulator } = require('../algorithm.js');

const OPTION = /^--(l-groups|squares|colour-runes)=([a-z0-9,]+)$/;
const ALLOWED = [/^--dry$/, /^--turn-frame$/, /^--spin-frame$/, /^--raw-board-log$/, /^--work-log$/, /^--ladder$/, /^--(?:max-moves|route-room|search-states)=\d{1,9}$/,
  /^--mark-cells=/, /^--board$/, /^--no-final$/];
const FIRST_STATES = 600000, MORE_STATES = 12000000, STATES_PER_MS = 3000, TIME = /^--search-ms=\d{1,9}$/, DEFAULT_MS = 8000, FIRST_PART = 0.5;
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];

function parseTarget(args) {
  const found = args.map(a => OPTION.exec(a)).filter(Boolean);
  if (found.length !== 1) throw Error('Use exactly one of --l-groups, --squares, --colour-runes');
  const [, kind, raw] = found[0];
  const colour = c => { const i = mech.LETTERS.indexOf(c); if (c.length !== 1 || i < 0) throw Error(`Unknown colour letter "${c}" (w f g l d h)`); return i; };
  if (kind === 'l-groups') {
    const m = /^([1-3])(?:,([wfgldh]))?$/.exec(raw);
    if (!m) throw Error('--l-groups=N[,colour] with N 1 to 3');
    return { kind, shape: 'L', count: +m[1], colour: m[2] ? colour(m[2]) : null };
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
  if (!args.includes('--dry')) throw Error('The mechanic targets (--l-groups, --squares, --colour-runes) run only with --dry (turn.py or spin.sh send the route)');
  for (const a of args) {
    if (OPTION.test(a) || ALLOWED.some(r => r.test(a)) || !a.startsWith('--') || (TIME.test(a) && args.some(b => b.startsWith('--l-groups=')))) continue;
    out(`ABORT=mech-combined ${a} cannot be combined with a mechanic target; only ${ALLOWED.map(r => r.source).join(' ')} are accepted (no touch sent)`);
    return;
  }
  const target = parseTarget(args);
  const labels = cells.map(row => row.map(c => io.cellLabel(c)));
  const bad = [];
  labels.forEach((row, y) => row.forEach((l, x) => { if (!NAMES.includes(l)) bad.push(`${x},${y}:${l}`); }));
  if (bad.length) { out(`ABORT=mech-unknown-cell ${bad.join(' ')}: the mechanic targets work on plain runes only (no touch sent)`); return; }
  const types = labels.flat().map(l => NAMES.indexOf(l));
  const maxMoves = num(args, '--max-moves', 30);
  const budget = Math.min(num(args, '--search-states', FIRST_STATES), target.kind === 'l-groups' ? FIRST_STATES : Infinity);
  out(`MAX_MOVES=${maxMoves} (route limit in cells from the caller; the solver never returns a longer route)`);
  const colourText = target.colour === null ? 'any' : NAMES[target.colour];
  if (target.kind === 'colour-runes') out(`MECH_TARGET=colour-runes colour=${colourText} cap=${target.cap} (first batch only; the runes of the aura colour are the marked runes)`);
  else if (target.kind === 'squares') out(`MECH_TARGET=squares shape=${target.shape} colour=${colourText} groups=1 (a first-batch group that is exactly the square)`);
  else out(`MECH_TARGET=l-groups shape=L groups=${target.count} colour=${colourText} (a first-batch group that is exactly two arms of 3 runes sharing the elbow; 4 rotations)`);
  const searchMs = num(args, '--search-ms', DEFAULT_MS), limitMs = target.kind === 'l-groups' ? limitOf(searchMs) : 0, now = io.now ?? (() => performance.now()), started = io.started ?? now();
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
  if (target.kind === 'l-groups' && !result.proven) {
    result = more(types, target, result, { maxMoves, states: num(args, '--search-states', Math.min(MORE_STATES, (searchMs || DEFAULT_MS) * STATES_PER_MS)), used, limitMs, late, now }, out);
  }
  if (!result.path) { out(`ABORT=mech-not-found ${result.why} (no touch sent)`); return; }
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
    out(`${target.kind === 'squares' ? 'SQUARES' : 'L_GROUPS'}=${hits.map(h => NAMES[h.type] + '@' + h.cells.map(i => `${i % 6},${(i / 6) | 0}`).join('+')).join(' ')}`);
    out(`${target.kind === 'squares' ? 'SQUARES' : 'L_GROUPS'}_RESULT=${hits.length}/${target.count} ${hits.length >= target.count ? 'ok' : 'short'}`);
  }
  out('DRY_RUN=1 (no touch sent)');
}

// Work order 163, points 9 and 9b: the second phase of --l-groups. RESULT: the answer of the first phase, with its route or without one. Returns it, or a plan with at least as many groups and more combos in
// the first batch. The plan is proven here by code that is not the search: the swaps on a Board, and the first batch of BoardSimulator.
function more(types, target, result, { maxMoves, states, used, limitMs, late, now }, out) {
  const began = now(), first = result.path ? result : null;
  const line = (words, p, n) => { const sim = played(types, p.path); out(`L_GROUPS_STEP=${++step} ${words}: groups=${p.hits.length} first=${sim.firstCombos} combos=${sim.totalCombos} moves=${p.path.length - 1} states=${n}`); };
  let step = 0;
  if (first) line('the first route with the groups', first, used);
  const { best, states: more, over } = mech.moreCombos(types, first, { shape: target.shape, count: target.count, colour: target.colour, maxMoves, states, late,
    onPlan: (p, by) => line(`beam ${by.beam}`, p, by.states) });
  const cut = over === 'time' ? 'the search for more combos' : result.late ? 'the search for the groups, which has half of it' : null;
  out(`L_GROUPS_WORK states=${more} of ${states} ms=${Math.round(now() - began)} ${cut ? `stopped_by=time (the time limit of ${limitMs} ms from the start of the program cut ${cut}: another run can find another plan)`
    : `${over === 'states' ? 'stopped_by=states' : 'finished=all_rungs'} (the same plan on every machine)`}`);
  if (!best) return { ...result, why: `${result.why}, and then ${more} states of the search that also counts the combos (${over === 'time' ? 'cut by the time limit' : over === 'states' ? 'its work budget is used' : 'all its rungs ended: more time changes nothing'})` };   // (issue #155, L3)
  const sim = played(types, best.path), batch = sim.groups.slice(0, sim.firstCombos).map(g => g.cells.map(([x, y]) => y * 6 + x).sort((a, b) => a - b).join());
  if (best.path.length - 1 > maxMoves || best.hits.length < target.count || !best.hits.every(h => batch.includes(h.cells.join())) || sim.firstCombos < (first ? first.groups.length : 0)) throw Error('--l-groups: the plan of the second phase failed its own replay (no touch sent)');
  return best;
}
function played(types, path) {
  const board = new Board(6, 5);
  board.fromArray(Array.from({ length: 5 }, (_, y) => types.slice(y * 6, y * 6 + 6)));
  for (let i = 1; i < path.length; i++) board.swap(path[i - 1].x, path[i - 1].y, path[i].x, path[i].y);
  return BoardSimulator.resolve(board, { shieldRule: null });
}

module.exports = { run, parseTarget };
