'use strict';
// Work order 88: the command line side of touch-route.js (the 心動值 touch route). Called by phone/autospin.js:
//   runTouch(args, dispatch)  from main(): checks the flags, sets the net route limit, runs the ordinary solve and handles the priority
//   probe(spec, cells, io)    after the board is detected: --touch-probe=N, a route that touches ONE column N times (dry only)
//   pad(...)                  after the solver found its (net) route: adds the padding walk; sol.path becomes the padded route
//   report(...)               after FIRST_WAVE_CLEARED: the TOUCH_* lines
// Everything here is dry: the route is sent by drag.py (turn.py / spin.sh do not know these flags).
// Lines of the log: PATH, BOARD_ROW, BOARD_AFTER_ROW, FIRST_WAVE_CLEARED, DRY_RUN are the usual ones (drag.py --plan-test takes them), plus
//   TOUCH_ROUTE, TOUCH_COUNT, TOUCH_POINTS, TOUCH_RESULT (ends in ok or MISS; a MISS log is refused by drag.py), TOUCH_UNPROVEN.
// Words in the TOUCH_* lines avoid ABORT and MISS where the result is ok, and the text "path=" (drag.py counts it).
const util = require('util');
const T = require('./touch-route');
const { BoardSimulator } = require('../algorithm.js');

const INCOMPATIBLE = [/^--convert(=|$)/, /^--rearrange/, /^--fire-route/, /^--drag-from/, /^--dissolve-later/, /^--puzzle/, /^--turn-frame$/, /^--spin-frame$/, /^--legacy-live$/];

function refuse(args) {
  if (!args.includes('--dry')) throw Error('--touch-route and --touch-probe run only with --dry (drag.py sends the route; turn.py and spin.sh do not know these flags)');
  const bad = args.filter(a => INCOMPATIBLE.some(r => r.test(a)));
  if (bad.length) throw Error(`${bad.join(' ')} cannot be combined with a touch route (the padding walk assumes plain swaps of a board that you give with --board)`);
  if (!args.some(a => a === '--board' || a.startsWith('--board='))) throw Error('--touch-route and --touch-probe need --board FILE (read the board from the full PNG as the guarded drag procedure says)');
}

// Which cells the padding may enter: a plain colour, no overlay, no flag, a plain rune on it, not a cell of --animated or --stop-cell
// (those carry TOUCH_ENDS in `flags`), not a sealed column (the thorn overlay is in the label).
function makeCanEnter(cells, flagOf, labelOf) {
  const plain = cells.map((row, y) => row.map((c, x) => T.NAMES.includes(labelOf(c)) && (flagOf(x, y) | 0) === 0));
  return (x, y, rows, held) => plain[y][x] && rows[y][x] >= 0 && rows[y][x] <= 5 && held >= 0 && held <= 5;
}

async function runTouch(args, dispatch) {
  const spec = T.parseTouchArgs(args);
  refuse(args);
  if (spec.mode === 'probe') return dispatch(args);
  const needTotal = spec.need.reduce((a, b) => a + b, 0);
  const userMax = T.valueOf(args, '--max-moves');
  const withMax = n => args.filter(a => !a.startsWith('--max-moves=')).concat(`--max-moves=${n}`);
  const mnet = userMax !== null ? Number(userMax) : Math.max(1, spec.budget - needTotal);
  const attempt = async (argv) => {
    const out = [], realLog = console.log, realArgv = process.argv;
    console.log = (...a) => { out.push(util.format(...a)); };
    process.argv = [realArgv[0], realArgv[1], ...argv];
    let error = null;
    try { await dispatch(argv); } catch (e) { error = e; }
    console.log = realLog; process.argv = realArgv;
    const text = out.join('\n');
    return { text, error, met: /\[TOS\] DRY_RUN=1/.test(text) && !/\[TOS\] ABORT=/.test(text) && !error };
  };
  const notes = [`[TOS] TOUCH_BUDGET=${spec.budget} cells (source: ${spec.budgetSource})`,
    `[TOS] TOUCH_PRIORITY=${spec.priority} (${spec.priority === 'touches' ? 'the net route of the solver is cut to the cells that the touches leave; a demand that it cannot meet there ends the plan' : 'a demand is met first: if the solver needs more cells for it, the touches may fall short'})`];
  let limit = mnet;
  let r = await attempt(withMax(limit));
  notes.push(`[TOS] TOUCH_NET_LIMIT=${mnet} cells for the solver (${userMax !== null ? 'from --max-moves' : `budget ${spec.budget} minus ${needTotal} touches wanted`})`);
  // The walk between the columns and back costs cells that are no touch of a target: when the padding is short, cut the net route by the cells that are missing (at most 5 more solves).
  for (let tries = 0; tries < 5 && userMax === null && r.met; tries++) {
    const need = /\[TOS\] TOUCH_NEEDS_CELLS=(\d+)/.exec(r.text);
    const over = need ? Number(need[1]) - spec.budget : 0;
    if (over <= 0 || limit - over < 1) break;
    limit -= over;
    notes.push(`[TOS] TOUCH_NET_LIMIT_STEP=the touches need ${over} cells more than the budget: second solve with a net route of up to ${limit} cells`);
    r = await attempt(withMax(limit));
  }
  if (!r.met && spec.priority === 'demands' && userMax === null && mnet < spec.budget) {
    notes.push(`[TOS] TOUCH_PRIORITY_STEP=no plan with a net route of up to ${mnet} cells; the demands come first: second solve with up to ${spec.budget} cells`);
    r = await attempt(withMax(spec.budget));
  }
  if (!r.met && !r.error && spec.priority === 'touches') {
    notes.push(`[TOS] TOUCH_GIVEN_UP=demands: the solver found no plan that meets them inside ${mnet} cells, so that ${needTotal} touches fit in the budget of ${spec.budget}; raise the step budget, lower the touches, or use --touch-priority=demands (then the touches may fall short)`);
  }
  console.log(notes.join('\n'));
  if (r.text) console.log(r.text);
  if (r.error) throw r.error;
}

// ---------------------------------------------------------------------------------------------------------------- the probe
function probe(spec, cells, io) {
  const out = line => console.log('[TOS] ' + line);
  const labels = cells.map(row => row.map(c => io.cellLabel(c)));
  const bad = [];
  labels.forEach((row, y) => row.forEach((l, x) => { if (!T.NAMES.includes(l)) bad.push(`${x},${y}:${l}`); }));
  if (bad.length) { out(`ABORT=touch-probe-cell ${bad.join(' ')}: the probe works on a board of plain runes (no touch sent)`); return; }
  const types = labels.flat().map(l => T.NAMES.indexOf(l));
  const blocked = new Set();
  cells.forEach((row, y) => row.forEach((c, x) => { if (((c.flags ?? 0) & io.CELL_FLAGS.TOUCH_ENDS) !== 0) blocked.add(y * 6 + x); }));
  const res = T.planProbe({ types, col: spec.probeCol, n: spec.probe, members: spec.members, canEnter: (x, y) => !blocked.has(y * 6 + x) });
  if (!res) { out(`ABORT=touch-probe-none no route touches column ${spec.probeCol} exactly ${spec.probe} times inside the column (no touch sent)`); return; }
  const rows = Array.from({ length: 5 }, (_, y) => types.slice(y * 6, y * 6 + 6));
  const path = res.walk;
  const variants = T.countVariants(path);
  const col = spec.probeCol, g = spec.gain;
  out(`TOUCH_PROBE=${T.memberText(col)} (unproven), N=${spec.probe} touches, ${path.length - 1} cells, nothing outside this column is entered`);
  out(`SOLVE ms=0 engine=TouchProbe start=${path[0].x},${path[0].y} moves=${path.length - 1} first=${res.firstCombos} firstAttr=0 firstRunes=${res.firstRunes} combos=${res.firstCombos} chains=0 weight=0`);
  out('PATH=' + path.map(p => `${p.x},${p.y}`).join(' '));
  io.logBoard('BOARD — AFTER DRAG, BEFORE DISSOLVE', res.after.map(r => r.map(t => T.NAMES[t])), 'BOARD_AFTER_ROW');
  out('FIRST_WAVE_CLEARED=' + res.first.map(([x, y]) => `${x},${y}`).join(' '));
  out(`TOUCH_ROUTE=probe: ${path.length - 1} cells, start row ${res.s}, end row ${res.e}, all in column ${col}, the run turns round between row ${res.a} and its neighbour`);
  out('TOUCH_COUNT=' + T.colText(variants.enter));
  out('TOUCH_POINTS=' + variants.enter.map((n, c) => n ? `${c}:${n * g}` : null).filter(Boolean).join(',') + ` (gain ${g} per touch, rule enter)`);
  const colour = spec.members && spec.members[col] ? spec.members[col] : null;
  out(`TOUCH_PROBE_READ=read the 心動值 of ALL six members before the move and again after the release. The member whose value changes shows which slot owns column ${col}. Its delta = touch gain + first-batch gain; the first batch here has ${res.firstRunes} rune(s), ${res.gainRunes} of them Heart${colour ? ` or colour ${colour}` : ' (member colour not given: --touch-members=' + col + ':LETTER)'}, so the first batch adds ${res.gainRunes * T.FIRST_BATCH_GAIN} point(s) by the team text`);
  const expect = Object.entries(variants).map(([k, c]) => `${k}=${c[col] * g}`).join(' ');
  out(`TOUCH_PROBE_EXPECT=touch points of column ${col} with gain ${g}: ${expect}`);
  const distinct = new Set(Object.values(variants).map(c => c[col]));
  out(distinct.size === Object.keys(variants).length
    ? 'TOUCH_PROBE_NOTE=the four readings give four different counts: one probe tells them apart when the gain per touch is 3'
    : `TOUCH_PROBE_NOTE=some readings give the same count (${Object.entries(variants).map(([k, c]) => `${k}:${c[col]}`).join(' ')}); they cannot be told apart by this probe: change N and run a second probe (the touch part of the gain must scale with N under enter and stay the same under distinct)`);
  out('TOUCH_PROBE_NEXT=if the delta is not touches x 3 for any reading, the gain per touch is not 3: run a second probe with another N (for example 20); under enter the touch part grows by 3 per extra touch');
  for (const l of T.assumptionLines(spec)) out(l);
  out(`TOUCH_RESULT=probe column ${col} ${spec.probe} touches, ${path.length - 1} cells, no other column entered ok`);
  out('DRY_RUN=1 (no touch sent)');
}

// ---------------------------------------------------------------------------------------------------------------- the padding
// ctx: { spec, sol, board (Board before the solve), cells, flagGrid, labelOf, simOptions }
function pad(ctx) {
  const { spec, sol, board, cells, flagGrid, labelOf } = ctx;
  const net = sol.path.map(p => ({ x: p.x, y: p.y }));
  const rows = board.grid.map(r => r.slice());
  // the solver's own board must be what the plain swaps give (no conversion, no special move rule is in play)
  const solverRows = sol.board.grid;
  const mine = T.applyRoute(rows, net);
  if (!mine.every((row, y) => row.every((v, x) => v === solverRows[y][x]))) return { abort: 'touch-net-mismatch the solver board is not the plain swap board of its own route: this board uses a move rule that the padding does not know' };
  const canEnter = makeCanEnter(cells, (x, y) => flagGrid[y][x], labelOf);
  const t0 = Date.now();
  const res = T.planPad({ net, board: rows, need: spec.need, rule: spec.rule, budget: spec.budget, canEnter, order: spec.order, given: spec.given });
  const problems = T.verifyRoute({ board: rows, net, route: res.route, insertAt: res.insertAt ?? 0, padLen: res.padLen, canEnter });
  if (problems.length) return { abort: 'touch-verify ' + problems.join('; ') };
  if (res.route.length - 1 > spec.budget && res.padLen > 0) return { abort: 'touch-verify the padded route is longer than the budget' };
  sol.path = res.route;
  return { spec, res, net, rows, ms: Date.now() - t0 };
}

function report(plan, ctx) {
  const { spec, res, net, rows } = plan;
  const { afterSim, sol } = ctx;
  const out = line => console.log('[TOS] ' + line);
  const route = res.route, cellsMoved = route.length - 1;
  const counts = T.countTouches(route, spec.rule);
  const alt = T.countTouches(route, spec.rule === 'enter' ? 'distinct' : 'enter');
  const target = c => spec.need[c] > 0;
  const shortCols = [];
  for (let c = 0; c < 6; c++) if (target(c) && counts[c] < spec.need[c]) shortCols.push(`${c}:${counts[c]}/${spec.need[c]}`);
  const crossing = Array(6).fill(0);
  for (const p of route.slice(1)) if (!target(p.x)) crossing[p.x]++;
  const wasted = crossing.reduce((a, b) => a + b, 0);
  out(`TOUCH_MODE=route rule=${spec.rule} gain=${spec.gain} order=${spec.order} priority=${spec.priority}; column k = team slot k+1; attackers (columns that gain 心動值): ${spec.attackers.join(',')}${spec.defaultTarget ? '; default target: the attackers to 100 points each' : ''}`);
  out(`TOUCH_ROUTE=${net.length - 1} net cells of the solver, ${res.padLen} cells of padding${res.insertAt === null ? '' : ` after net cell ${res.insertAt} (spine row ${res.spineRow}, columns in the order ${res.order.join(' ')})`}, ${cellsMoved} cells in all of ${spec.budget} allowed; the padding walks out and back over the same cells, so the release board is the solver's board`);
  out(`TOUCH_STEPS=budget ${spec.budget} (source: ${spec.budgetSource}), used ${cellsMoved}; steps per column ${T.colText(counts)}; crossing: ${wasted} step(s) enter a column that is no target (${T.colText(crossing)}), the padding crosses the board twice to come back (the price of an unchanged release board)`);
  out('TOUCH_COUNT=' + T.colText(counts) + ` (rule ${spec.rule}; the pick-up cell is not counted)`);
  out('TOUCH_COUNT_OTHER_RULE=' + T.colText(alt) + ` (the same route under rule ${spec.rule === 'enter' ? 'distinct' : 'enter'}: this is what is left if the game counts the other way)`);
  // predicted 心動值 of the attackers: what the member has now, plus the touches, never above the cap; the others gain nothing
  const points = [];
  for (let c = 0; c < 6; c++) {
    if (!spec.attackers.includes(c) || (counts[c] === 0 && !spec.given.includes(c))) continue;
    const raw = spec.have[c] + counts[c] * spec.gain;
    points.push(`${c}:${Math.min(raw, spec.caps[c])}`);
  }
  out('TOUCH_POINTS=' + (points.join(',') || 'none') + ` (predicted 心動值 from touches: start value + ${spec.gain} per step, at most the cap ${spec.caps.map((v, c) => c + ':' + v).join(',')}; members that are no attacker gain nothing)`);
  const first = afterSim.groups.slice(0, afterSim.firstCombos).flatMap(g => g.cells);
  if (spec.members) out('TOUCH_FIRST_BATCH_POINTS=' + Object.entries(T.firstBatchPoints(sol.board.grid, first, spec.members)).map(([c, p]) => `${c}:${p}`).join(',') + ` (+${T.FIRST_BATCH_GAIN} per first-batch rune of the member's colour or Heart; +${T.FIRST_BATCH_GAIN} more per rune of the member's race is NOT counted: the race is not on the board; a score only, the solver is not steered by it)`);
  out(`TOUCH_GROUPS=${afterSim.firstCombos} group(s) dissolve in the first batch: the dissolve phase is the window for the portrait taps (up to three: prefer several groups; --touch-min-groups N demands N, or add --first-combos=3+)`);
  for (const l of T.assumptionLines(spec)) out(l);
  const reasons = [];
  if (!res.ok) out('TOUCH_GIVEN_UP=touches: the route meets the demands of the command line (the net route is the one of the solver), the padding could not reach the wanted touches inside the budget');
  if (!res.ok && res.requiredCells) out(`TOUCH_NEEDS_CELLS=${res.requiredCells} (the full touches with this net route; the budget is ${spec.budget})`);
  if (!res.ok) reasons.push(`short of the wanted touches inside ${spec.budget} cells: ${shortCols.join(' ')} (the best padding found for ${Math.round(res.scale * 100)}% of the wanted touches is in PATH; raise the step budget, lower the touches or the net route)`);
  if (afterSim.firstCombos < 1) reasons.push('no group dissolves after the drag: a move that dissolves nothing cannot launch 攻略 (proven twice on the emulator), a hard condition');
  else if (afterSim.firstCombos < spec.minGroups) reasons.push(`only ${afterSim.firstCombos} group(s) dissolve, --touch-min-groups wants ${spec.minGroups}`);
  const wanted = spec.given.map(c => `${c}:${Math.min(counts[c], 9999)}/${spec.need[c]}`).join(' ');
  out(`TOUCH_RESULT=${spec.given.length} column(s) ${wanted}, ${cellsMoved} of ${spec.budget} cells, first batch ${afterSim.firstCombos} combo(s)${reasons.length ? '; ' + reasons.join('; ') + ' MISS' : ' ok'}`);
  return reasons.length === 0;
}

module.exports = { runTouch, probe, pad, report, makeCanEnter, refuse };
