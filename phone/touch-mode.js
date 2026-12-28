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
const fs = require('fs');
const os = require('os');
const path = require('path');
const util = require('util');
const T = require('./touch-route');
const { BoardSimulator, isShielded } = require('../algorithm.js');

const INCOMPATIBLE = [/^--convert(=|$)/, /^--rearrange/, /^--fire-route/, /^--one-touch$/, /^--drag-from/, /^--dissolve-later/, /^--puzzle/, /^--turn-frame$/, /^--spin-frame$/, /^--legacy-live$/];

function refuse(args) {
  if (!args.includes('--dry')) throw Error('--touch-route and --touch-probe run only with --dry (drag.py sends the route; turn.py and spin.sh do not know these flags)');
  const bad = args.filter(a => INCOMPATIBLE.some(r => r.test(a)));
  if (bad.length) throw Error(`${bad.join(' ')} cannot be combined with a touch route (the padding walk assumes plain swaps of a board that you give with --board)`);
  if (!args.some(a => a === '--board' || a.startsWith('--board='))) throw Error('--touch-route and --touch-probe need --board FILE (read the board from the full PNG as the guarded drag procedure says)');
}

// Which cells the padding may enter: a plain colour, no overlay, no flag, a plain rune on it, not a cell of --animated or --stop-cell
// (those carry TOUCH_ENDS in `flags`), not a sealed column (the thorn overlay is in the label).
// Work order 93 (item 4, issue #2): a glass shield (加護) is a property of the RUNE (it travels with it; the label of the cell carries a `+`). The padding is a closed walk that
// swaps runes out and back, so it dissolves nothing and breaks no shield rule (docs/game/rune-states.md: clear_none says "no shielded rune is in any group of any batch": a rune that is
// only MOVED is in no group; the solver itself moves shielded runes). So the HELD rune may be a shielded one (m395, m399: the route starts on a glass rune and the old test refused every
// padding), and with shield 'move' the walk may also enter a cell that holds a shielded rune. With shield 'avoid' (the first try) it walks on cells without a shielded rune only.
function makeCanEnter(cells, flagOf, labelOf, { shield = 'avoid' } = {}) {
  const bare = c => labelOf(c).replace(/\+$/, '');   // the shield mark is no overlay of the cell (it is per rune: the board value says it)
  const plain = cells.map((row, y) => row.map((c, x) => T.NAMES.includes(bare(c)) && (flagOf(x, y) | 0) === 0));
  const runeOk = v => v >= 0 && v <= 5;
  return (x, y, rows, held) => {
    if (!plain[y][x]) return false;
    const v = rows[y][x];
    if (!(runeOk(v) || (shield === 'move' && isShielded(v)))) return false;
    return runeOk(held) || isShielded(held);   // the held rune is carried and comes back
  };
}

// Work order 93 (item 3): a move that starts on a PORTRAIT (起動浮標, 千變萬化的贋造魔女 W2). The user: "use 角色符石 (drag from that 角色), and the rune dragged follows the card type (if drag
// from a water type card, the rune will be water)". `--start-portrait N` (slot 1 to 6) `--portrait-colour L` (the card type: w f g l d h; the team profile files carry no attribute of a
// slot, so the operator names it) plans a route that starts on the TOP cell of column N-1 and treats that cell as the character rune: a plain rune of colour L (its own colour, shield
// and badge are gone). What the game does with the displaced rune is NOT proven (cr396.mp4 shows the card face on the cell from the first touch frame and no spare rune anywhere), so the
// plan keeps BOTH the start cell and the cell where the held rune lands out of every first-batch group (START_PORTRAIT_RESULT ends in MISS otherwise and drag.py refuses the plan).
function takePortrait(args) {
  const slotRaw = T.valueOf(args, '--start-portrait'), colourRaw = T.valueOf(args, '--portrait-colour');
  if (slotRaw === null && colourRaw === null) return null;
  const slot = Number(slotRaw);
  if (slotRaw === null || !Number.isInteger(slot) || slot < 1 || slot > 6) throw Error('--start-portrait N: the team slot 1 to 6 whose portrait the finger goes down on');
  const colour = colourRaw === null ? -1 : T.LETTERS.indexOf(String(colourRaw).toLowerCase());
  if (colour < 0 || String(colourRaw).length !== 1) throw Error('--start-portrait needs --portrait-colour L: the card type of that member, one of w f g l d h (the rune that is dragged follows the card type)');
  const rest = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i], name = a.split('=')[0];
    if (name === '--start-portrait' || name === '--portrait-colour') { if (!a.includes('=')) i++; continue; }
    rest.push(a);
  }
  if (rest.some(a => a === '--start' || a.startsWith('--start='))) throw Error('--start-portrait starts on the top cell of the column of that slot: no --start');
  return { slot, colour, cell: { x: slot - 1, y: 0 }, rest };
}

function portraitBoard(args, portrait) {
  const file = T.valueOf(args, '--board');
  const lines = fs.readFileSync(file, 'utf8').split(/\r?\n/);
  let row = 0;
  const out = lines.map(line => {
    const t = line.trim();
    if (!t || t.startsWith('#')) return line;
    const tokens = t.split(/[\s,]+/).filter(Boolean);
    if (row++ === 0) tokens[portrait.cell.x] = T.LETTERS[portrait.colour];
    return tokens.join(' ');
  });
  const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'portrait93-')), 'board.txt');
  fs.writeFileSync(tmp, out.join('\n'));
  return tmp;
}

function withoutCell(args, cell) {   // the --shield-cell of the replaced cell goes (the character rune has no shield); the others stay
  const out = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    let raw = null;
    if (a.startsWith('--shield-cell=')) raw = a.slice('--shield-cell='.length);
    else if (a === '--shield-cell' && i + 1 < args.length) raw = args[i + 1];
    if (raw !== null && raw === `${cell.x},${cell.y}`) { if (a === '--shield-cell') i++; continue; }
    out.push(a);
  }
  return out;
}

async function runPortrait(args, spec, portrait, dispatch) {
  if (spec.mode !== 'route') throw Error('--start-portrait works with --touch-route only (the two-phase route starts at the held rune and the probe needs no start)');
  const board = portraitBoard(args, portrait);
  const argv = withoutCell(portrait.rest, portrait.cell);
  const i = argv.findIndex(a => a === '--board' || a.startsWith('--board='));
  if (argv[i] === '--board') argv[i + 1] = board; else argv[i] = `--board=${board}`;
  argv.push(`--start=${portrait.cell.x},${portrait.cell.y}`);
  const captured = [];
  const realLog = console.log;
  console.log = (...a) => { captured.push(util.format(...a)); };
  let error = null;
  try { await runTouchPlain(argv, dispatch); } catch (e) { error = e; }
  console.log = realLog;
  const text = captured.join('\n');
  if (error) { console.log(text); throw error; }
  const lines = text.split('\n');
  const pathLine = lines.find(l => /^\[TOS\] PATH=/.test(l));
  const firstLine = lines.find(l => /^\[TOS\] FIRST_WAVE_CLEARED=/.test(l));
  const note = [];
  if (pathLine && firstLine !== undefined) {
    const cells = pathLine.slice('[TOS] PATH='.length).split(' ');
    const end = cells[cells.length - 1], start = `${portrait.cell.x},${portrait.cell.y}`;
    const first = new Set(firstLine.slice('[TOS] FIRST_WAVE_CLEARED='.length).split(' ').filter(Boolean));
    const bad = [start, end].filter((c, k, all) => all.indexOf(c) === k && first.has(c));
    note.push(`[TOS] START_PORTRAIT=${portrait.slot} colour=${T.NAMES[portrait.colour]} (the card type): the finger goes down on the portrait of slot ${portrait.slot} and straight down into cell ${start}; that cell plays as the character rune, a plain ${T.NAMES[portrait.colour]} rune (its own colour, shield and badge are gone); BOARD_ROW has that colour there. What the game does with the displaced rune is NOT proven`);
    note.push(`[TOS] START_PORTRAIT_RESULT=the start cell ${start} and the cell where the held rune lands ${end} are in no first-batch group (not proven what the game does with the displaced rune) ${bad.length ? 'MISS: ' + bad.join(' ') + ' in the first batch' : 'ok'}`);
  } else {
    note.push('[TOS] START_PORTRAIT_RESULT=the plan has no PATH or FIRST_WAVE_CLEARED line to check MISS');
  }
  const dry = lines.findIndex(l => /^\[TOS\] DRY_RUN=1/.test(l));
  if (dry >= 0) lines.splice(dry, 0, ...note); else lines.push(...note);
  console.log(lines.join('\n'));
}

async function runTouch(args, dispatch) {
  const spec = T.parseTouchArgs(args);
  const portrait = takePortrait(args);
  if (portrait) {
    refuse(portrait.rest);
    return runPortrait(args, spec, portrait, dispatch);
  }
  return runTouchPlain(args, dispatch, spec);
}

async function runTouchPlain(args, dispatch, specGiven) {
  const spec = specGiven || T.parseTouchArgs(args);
  refuse(args);
  if (spec.mode === 'probe') return dispatch(args);
  if (spec.mode === 'two-phase') return runTwoPhase(args, spec, dispatch);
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


// ---------------------------------------------------------------------------------------------------------------- the two-phase route (item 7)
const FLAG_BOOLEANS = new Set(['--touch-route', '--touch-two-phase', '--touch-count-first-batch', '--dry', '--raw-board-log']);
// the arguments for the solver of phase 2: every --touch-* flag, --board, --max-moves, --start and --animated removed (with the value of a flag given as two words)
function solverArgs(args) {
  const out = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i], name = a.split('=')[0];
    const strip = name.startsWith('--touch-') || ['--board', '--max-moves', '--start', '--animated', '--shield-cell'].includes(name);   // --shield-cell: phase 2 gets the cells after phase 1 (shieldCellsOf, moveMarks)
    if (!strip) { out.push(a); continue; }
    if (!a.includes('=') && !FLAG_BOOLEANS.has(name) && i + 1 < args.length) i++;
  }
  return out;
}

// Work order 93 (item 4, issue #2): the glass-shield (加護) cells of the command line (--shield-cell C,R, repeatable, also as --shield-cell=C,R) and where they are after a route:
// the shield travels WITH the rune, so a swap moves it. The two-phase planner passes the moved cells to the solver of phase 2 and checks the result against its BOARD_AFTER_ROW `+` marks.
function shieldCellsOf(args) {
  const out = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    let raw = null;
    if (a.startsWith('--shield-cell=')) raw = a.slice('--shield-cell='.length);
    else if (a === '--shield-cell' && i + 1 < args.length) raw = args[++i];
    if (raw === null) continue;
    const m = /^([0-5]),([0-4])$/.exec(raw);
    if (!m) throw Error(`--shield-cell: expected col,row (e.g. 5,0), got "${raw}"`);
    if (!out.some(c => c.x === +m[1] && c.y === +m[2])) out.push({ x: +m[1], y: +m[2] });
  }
  return out;
}

function moveMarks(marks, route) {
  let at = new Set(marks.map(c => `${c.x},${c.y}`));
  for (let i = 1; i < route.length; i++) {
    const a = `${route[i - 1].x},${route[i - 1].y}`, b = `${route[i].x},${route[i].y}`;
    const hasA = at.has(a), hasB = at.has(b);
    if (hasA !== hasB) { if (hasA) { at.delete(a); at.add(b); } else { at.delete(b); at.add(a); } }
  }
  return [...at].map(t => ({ x: +t.split(',')[0], y: +t.split(',')[1] })).sort((p, q) => p.y - q.y || p.x - q.x);
}
const cellsText = cs => cs.map(c => `${c.x},${c.y}`).join(' ');

function stopCellsOf(args) {
  const cells = [];
  const take = (flag) => { const v = T.valueOf(args, flag); if (v !== null) cells.push(...T.parseCellList(v, flag)); };
  take('--stop-cell'); take('--animated');
  const rows = T.valueOf(args, '--stop-rows');
  if (rows !== null) for (const r of String(rows).split(',')) for (let x = 0; x < 6; x++) cells.push({ x, y: +r });
  return cells;
}

function readPlainBoard(file) {
  const lines = fs.readFileSync(file, 'utf8').split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('#'));
  if (lines.length !== 5) throw Error(`board file needs 5 rows, got ${lines.length}`);
  return lines.map((line, y) => {
    const tokens = line.split(/[\s,]+/).filter(Boolean);
    if (tokens.length !== 6) throw Error(`row ${y} needs 6 cells, got ${tokens.length}`);
    return tokens.map((tok, x) => {
      const i = T.LETTERS.indexOf(tok.toLowerCase());
      if (tok.length !== 1 || i < 0) throw Error(`--touch-two-phase works on a board of plain runes: cell ${x},${y} is "${tok}"`);
      return i;
    });
  });
}

async function captureRun(dispatch, argv) {
  const out = [], realLog = console.log, realArgv = process.argv;
  console.log = (...a) => { out.push(util.format(...a)); };
  process.argv = [realArgv[0], realArgv[1], ...argv];
  let error = null;
  try { await dispatch(argv); } catch (e) { error = e; }
  console.log = realLog; process.argv = realArgv;
  const text = out.join('\n');
  return { text, error, met: /\[TOS\] DRY_RUN=1/.test(text) && !/\[TOS\] ABORT=/.test(text) && !error };
}

async function runTwoPhase(args, spec, dispatch) {
  if (!args.includes('--raw-board-log')) throw Error('--touch-two-phase needs --raw-board-log (the plan log with BOARD_ROW lines that drag.py reads)');
  if (T.valueOf(args, '--start') !== null || T.valueOf(args, '--end') !== null) throw Error('--touch-two-phase starts phase 2 at the held rune: no --start or --end');
  const file = T.valueOf(args, '--board');
  const rows = readPlainBoard(file);
  const notes = [];
  const out = line => notes.push('[TOS] ' + line);
  // phase 1: only the columns under the target, the fewest steps
  const needs = {};
  for (const k of spec.given) if (spec.need[k] > 0) needs[k] = spec.need[k];
  const farm = T.farmRoute(needs);
  const n1 = farm.path.length ? farm.path.length - 1 : 0;
  const stops = stopCellsOf(args);
  const hit = farm.path.find(p => stops.some(q => q.x === p.x && q.y === p.y));
  if (hit) { console.log(`[TOS] ABORT=touch-two-phase phase 1 would enter the stop or animated cell ${hit.x},${hit.y} (a farmed column or the row across is blocked): plan by hand (no touch sent)`); return; }
  const rest = spec.budget - n1;
  const skipped = spec.given.filter(k => !needs[k]);
  out(`TOUCH_BUDGET=${spec.budget} steps (source: ${spec.budgetSource})`);
  out(`TOUCH_TWO_PHASE=target ${spec.target} points, hearts now ${spec.given.map(k => `${k}:${spec.hearts[k]}`).join(',')}, gain ${spec.gain} per step; the first-batch gain is NOT counted; columns at or over the target (${skipped.join(',') || 'none'}) get no farming step`);
  out(`TOUCH_PHASE1=${n1} steps, farming ${Object.keys(needs).map(k => `${k}:${needs[k]}`).join(',') || 'nothing'}${farm.pos ? ` (the route ends at ${farm.pos.x},${farm.pos.y})` : ''}; steps into each column ${T.colText(farm.touches)}; predicted hearts after phase 1 ${spec.given.map(k => `${k}:${Math.min(spec.hearts[k] + spec.gain * farm.touches[k], spec.caps[k])}`).join(',')}`);
  if (rest < 6) { console.log(notes.join('\n')); console.log(`[TOS] ABORT=touch-two-phase phase 1 needs ${n1} of the ${spec.budget} steps: ${rest} are left for the solver, at least 6 are needed (no touch sent)`); return; }
  // phase 2: the solver from the board after phase 1, from the held rune, with ALL the remaining steps
  const shields0 = shieldCellsOf(args);
  const shields1 = moveMarks(shields0, farm.path);
  if (shields0.length) out(`TOUCH_SHIELD=${shields0.length} glass-shield cell(s) ${cellsText(shields0)}; phase 1 only swaps runes (nothing dissolves) and moves them to ${cellsText(shields1) || 'none'}; the solver of phase 2 plans from there with the shield rule of the command line, and this log lists the cells of the ORIGINAL board`);
  const rows1 = T.applyRoute(rows, farm.path);
  const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'twophase88-')), 'board.txt');
  fs.writeFileSync(tmp, rows1.map(r => r.map(t => T.LETTERS[t]).join(' ')).join('\n') + '\n');
  const argv = solverArgs(args).concat(['--dry', '--raw-board-log', '--board', tmp, `--max-moves=${rest}`]);
  for (const c of shields1) argv.push(`--shield-cell=${c.x},${c.y}`);
  if (farm.pos) argv.push(`--start=${farm.pos.x},${farm.pos.y}`);
  const stopList = T.valueOf(args, '--animated');
  if (stopList !== null) argv.push(`--stop-cell=${stopList}`);
  if (!argv.some(a => /^--(?:total-combos|first-combos|combo-policy|first-attr-combos|first-runes|first-min-combos)/.test(a))) argv.push('--total-combos=max');   // the solver's own ladder: total combos first
  const r = await captureRun(dispatch, argv);
  if (!r.met) {
    console.log(notes.join('\n'));
    out(`TOUCH_PHASE2=the solver found no plan with ${rest} steps from ${farm.pos ? `${farm.pos.x},${farm.pos.y}` : 'a free start'} on the board after phase 1`);
    console.log(notes[notes.length - 1]);
    console.log(r.text);
    if (r.error) throw r.error;
    return;
  }
  const lines = r.text.split('\n');
  const pathIdx = lines.findIndex(l => /^\[TOS\] PATH=/.test(l));
  const p2 = lines[pathIdx].slice('[TOS] PATH='.length).split(' ').map(q => ({ x: +q.split(',')[0], y: +q.split(',')[1] }));
  if (farm.pos && (p2[0].x !== farm.pos.x || p2[0].y !== farm.pos.y)) { console.log(`[TOS] ABORT=touch-two-phase the solver did not start at the held rune ${farm.pos.x},${farm.pos.y} (no touch sent)`); return; }
  const full = farm.path.length ? farm.path.concat(p2.slice(1)) : p2;
  // checks: orthogonal steps, inside the budget, and the release board of the whole route is the board that the solver printed for phase 2
  const afterRows = [0, 1, 2, 3, 4].map(y => { const l = lines.find(q => q.startsWith(`[TOS] BOARD_AFTER_ROW${y}=`)); return l.split('=')[1].split(',').map(n => T.NAMES.indexOf(n.replace(/\+$/, ''))); });
  const afterShields = [0, 1, 2, 3, 4].flatMap(y => { const l = lines.find(q => q.startsWith(`[TOS] BOARD_AFTER_ROW${y}=`)); return l.split('=')[1].split(',').map((n, x) => (n.endsWith('+') ? { x, y } : null)).filter(Boolean); });
  const shieldsAfter = moveMarks(shields0, full);
  const problem = T.checkSteps(full) || (full.length - 1 > spec.budget ? 'the route is longer than the budget' : null)
    || (JSON.stringify(T.applyRoute(rows, full)) !== JSON.stringify(afterRows) ? 'the release board of the whole route is not the board of phase 2' : null)
    || (cellsText(shieldsAfter) !== cellsText(afterShields) ? `the shielded runes after the whole route (${cellsText(shieldsAfter) || 'none'}) are not the \`+\` cells of the board of phase 2 (${cellsText(afterShields) || 'none'})` : null);
  if (problem) { console.log(`[TOS] ABORT=touch-two-phase-verify ${problem} (no touch sent)`); return; }
  const counts = T.countTouches(full, 'enter');
  const solve = lines.find(l => /^\[TOS\] SOLVE /.test(l));
  const first = Number((/ first=(\d+)/.exec(solve || '') || [])[1] || 0);
  out(`TOUCH_PHASE2=${p2.length - 1} steps from ${farm.pos ? `${farm.pos.x},${farm.pos.y}` : p2[0].x + ',' + p2[0].y} (the solver gets all the remaining ${rest} steps): ${(solve || '').replace('[TOS] ', '')}`);
  out(`TOUCH_ROUTE=${full.length - 1} steps in all of ${spec.budget} allowed (phase 1 ${n1}, phase 2 ${p2.length - 1})`);
  out('TOUCH_COUNT=' + T.colText(counts) + ' (rule enter; the pick-up cell is not counted; phase 1 and phase 2 together)');
  const points = spec.given.map(k => `${k}:${Math.min(spec.hearts[k] + spec.gain * counts[k], spec.caps[k])}`);
  out('TOUCH_POINTS=' + points.join(',') + ` (predicted 心動值 after the route: hearts now + ${spec.gain} per step, capped; no first-batch gain counted)`);
  out(`TOUCH_GROUPS=${first} group(s) dissolve in the first batch: the window for the portrait taps (3 or more groups for 3 taps)`);
  for (const l of T.assumptionLines(spec)) out(l);
  const short = spec.given.filter(k => Math.min(spec.hearts[k] + spec.gain * counts[k], spec.caps[k]) < spec.target);
  const reasons = [];
  if (short.length) reasons.push(`columns ${short.join(',')} stay under the target ${spec.target} after the route`);
  if (first < 1) reasons.push('no group dissolves after the drag: a move that dissolves nothing cannot launch 攻略 (hard condition)');
  else if (first < spec.minGroups) reasons.push(`only ${first} group(s) dissolve, --touch-min-groups wants ${spec.minGroups}`);
  out(`TOUCH_RESULT=target ${spec.target} for column(s) ${spec.given.join(',')}, ${full.length - 1} of ${spec.budget} steps, first batch ${first} group(s)${reasons.length ? '; ' + reasons.join('; ') + ' MISS' : ' ok'}`);
  // the log: the solver's text, with the ORIGINAL board in the BOARD_ROW lines and the whole route in PATH
  const outLines = lines.map((l, i) => {
    const m = /^\[TOS\] BOARD_ROW(\d)=/.exec(l);
    if (m) return `[TOS] BOARD_ROW${m[1]}=` + rows[+m[1]].map((t, x) => T.NAMES[t] + (shields0.some(c => c.x === x && c.y === +m[1]) ? '+' : '')).join(',');
    if (shields0.length && /^\[TOS\] SHIELD_CELL_OVERRIDE=/.test(l)) return null;   // the cells of phase 2 are not the cells of the board that drag.py checks
    const sc = /^\[TOS\] SHIELD_CELLS=\S.*?( \(.*)$/.exec(l);
    if (sc && shields0.length) return `[TOS] SHIELD_CELLS=${cellsText(shields0)}${sc[1]}`;
    if (i === pathIdx) return '[TOS] PATH=' + full.map(q => `${q.x},${q.y}`).join(' ');
    return l;
  });
  for (let i = outLines.length - 1; i >= 0; i--) if (outLines[i] === null) outLines.splice(i, 1);
  for (const c of shields0.slice().reverse()) outLines.splice(outLines.findIndex(l => /^\[TOS\] BOARD_ROW0=/.test(l)), 0, `[TOS] SHIELD_CELL_OVERRIDE=(${c.x},${c.y}) marked shielded (the original board; phase 1 moves it, see TOUCH_SHIELD)`);
  const dry = outLines.map((l, i) => /^\[TOS\] DRY_RUN=1/.test(l) ? i : -1).filter(i => i >= 0).pop();
  outLines.splice(dry, 0, ...notes.map(l => l));
  console.log(outLines.join('\n'));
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
  for (const p of io.noEndCells ?? []) blocked.add(p.y * 6 + p.x);   // work order 105: a --no-end-cell cell is never entered by the probe (the probe has no solver end rule: stricter)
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
  let canEnter = makeCanEnter(cells, (x, y) => flagGrid[y][x], labelOf, { shield: 'avoid' });
  const t0 = Date.now();
  const plan = enter => T.planPad({ net, board: rows, need: spec.need, rule: spec.rule, budget: spec.budget, canEnter: enter, order: spec.order, given: spec.given });
  let res = plan(canEnter);
  // Work order 93: shielded runes on the board. The first try walks on cells without a shielded rune; when that does not reach the wanted touches, the second try may also move
  // shielded runes (see makeCanEnter); the better one stands and the log says which.
  const shielded = rows.flat().some(isShielded);
  let shieldWalk = shielded ? 'avoid' : null;
  if (shielded && !res.ok) {
    const moving = makeCanEnter(cells, (x, y) => flagGrid[y][x], labelOf, { shield: 'move' });
    const second = plan(moving);
    if (second.ok || second.scale > res.scale) { res = second; canEnter = moving; shieldWalk = 'move'; }
  }
  const problems = T.verifyRoute({ board: rows, net, route: res.route, insertAt: res.insertAt ?? 0, padLen: res.padLen, canEnter });
  if (problems.length) return { abort: 'touch-verify ' + problems.join('; ') };
  if (res.route.length - 1 > spec.budget && res.padLen > 0) return { abort: 'touch-verify the padded route is longer than the budget' };
  sol.path = res.route;
  return { spec, res, net, rows, ms: Date.now() - t0, shieldWalk };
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
  if (plan.shieldWalk) out(`TOUCH_PADDING_SHIELD=${plan.shieldWalk === 'avoid' ? 'the padding walks on cells without a shielded rune (the held rune may be a shielded one: it is carried out and back)' : 'the padding also moves shielded runes (the first try without them did not reach the touches); a rune that is only moved dissolves nothing, the walk returns it, SHIELD_RESULT is the solver own'}`);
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
