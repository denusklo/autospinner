'use strict';
// Work order 88: a touch route for the 心動值 teams (team skill of the DATE A LIVE collab, team 1-29).
//
// The team skill says: 「每觸碰[該]成員直行時，該成員的心動值 +3」 (column k of the board = team slot k+1; slot 6 = the helper) and
// 「心動值 100 or more: 攻略 deals 100兆 that ignores enemy skills」. The ordinary solver only looks for combos. This module plans a route
// that makes MANY touches of chosen columns in ONE move, and keeps the combo plan of the solver intact.
//
// Why a module beside autospin.js (and not a branch of the solver): the solver stays the one place that knows every demand
// (--first-wave-no, --clear-all, --stop-cell, shields ...). This module takes the route that the solver found (the NET route) and
// adds a PADDING walk to it. A swap is its own inverse: a closed walk on a TREE of cells (a vertical line per chosen column, joined by one
// row, the SPINE) goes out and comes back over the same edges, so every swap is undone and the release board is exactly the board of the net
// route. So every demand that the solver checked still holds (FIRST_WAVE_CLEARED, every *_RESULT line, BOARD_AFTER_ROW are the solver's own),
// and the padding only adds touches. (A walk around a cycle of cells would turn the runes round: the padding never does that; verifyRoute checks it.)
//
// WHAT COUNTS AS A TOUCH IS NOT PROVEN (the text: "each time a rune in that member's column is touched"). Two rules are modelled:
//   enter     every cell that the held rune ENTERS in column k (each swap) is one touch of column k, also when the same cell is entered again
//   distinct  every board CELL of column k counts once, however often it is entered (at most 5 per column)
// The pick-up cell (the first cell of the route) is not an entry under either rule; countVariants() also gives the counts when it is
// counted, because the probe (--touch-probe) must tell these cases apart on the phone. Nothing here is phone-proven.
const { Board, BoardSimulator } = require('../algorithm.js');

const COLS = 6, ROWS = 5;
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const LETTERS = ['w', 'f', 'g', 'l', 'd', 'h'];
const GAIN_DEFAULT = 3;          // +3 per step into a cell of the member's column (team text; proven on the emulator, EMU-HEART-REPORT.md, not yet on the phone)
const CAP_DEFAULT = [300, 300, 300, 300, 300, 1000];   // 心動值 cap per member: 300; the ally in column 5 is 十香 in the user's team: 1000 (emulator report)
const ATTACKERS_DEFAULT = [0, 1, 5];                   // only the [攻] members gain 心動值: 四糸乃 x2 (columns 0, 1) and the ally 十香 (column 5); 琴里, 令音, 士道 gain nothing
const DEFAULT_POINTS = '0:100,1:100,5:100';            // the default target: the three attackers to 100 each (one 攻略 hit each)
const FIRST_BATCH_GAIN = 8;      // +8 per first-batch rune of the member's colour or Heart, and +8 more per rune of the member's race (emulator report); race is not visible on the board
const PERMUTE_MAX = 6;           // all orders of up to 6 target columns are tried (720); more cannot happen on a board of 6 columns
const BUILD_LIMIT = 400000;      // most padding walks that one planning builds (bounded search; 31 insertion points x 5 spine rows x 720 orders = 111600)

// ---------------------------------------------------------------------------------------------------------------- arguments
function valueOf(args, name) {
  for (let i = 0; i < args.length; i++) {
    if (args[i].startsWith(name + '=')) return args[i].slice(name.length + 1);
    if (args[i] === name) return i + 1 < args.length ? args[i + 1] : '';
  }
  return null;
}

function parseCellList(raw, flag) {
  return String(raw).split('+').filter(Boolean).map(s => {
    const m = /^([0-5]),([0-4])$/.exec(s.trim());
    if (!m) throw Error(`${flag}: expected col,row cells joined by +, got "${raw}"`);
    return { x: +m[1], y: +m[2] };
  });
}

function parseColMap(raw, flag, valueRe, what) {
  const out = {};
  for (const part of String(raw).split(',')) {
    const m = /^([0-5]):(.+)$/.exec(part.trim());
    if (!m || !valueRe.test(m[2])) throw Error(`${flag}: expected COLUMN:${what} pairs joined by commas (column 0 to 5), got "${raw}"`);
    if (m[1] in out) throw Error(`${flag}: column ${m[1]} is given twice`);
    out[m[1]] = m[2];
  }
  return out;
}

// parseTouchArgs(args): the touch flags of one command line. Returns null when no touch flag is there.
function parseTouchArgs(args) {
  const route = args.includes('--touch-route');
  const two = args.includes('--touch-two-phase');
  const probeRaw = valueOf(args, '--touch-probe');
  if (!route && !two && probeRaw === null) {
    if (args.some(a => a.startsWith('--touch-'))) throw Error('The --touch-* flags need --touch-route, --touch-two-phase or --touch-probe=N');
    return null;
  }
  if ([route, two, probeRaw !== null].filter(Boolean).length > 1) throw Error('Use one of --touch-route, --touch-two-phase and --touch-probe');
  const rule = valueOf(args, '--touch-rule') ?? 'enter';
  if (!['enter', 'distinct'].includes(rule)) throw Error('--touch-rule is enter or distinct');
  const gainRaw = valueOf(args, '--touch-gain');
  const gain = gainRaw === null ? GAIN_DEFAULT : Number(gainRaw);
  if (!Number.isInteger(gain) || gain < 1 || gain > 100) throw Error('--touch-gain must be a whole number 1 to 100 (points per touch; the team text says 3)');
  const order = valueOf(args, '--touch-order') ?? 'auto';
  if (!['auto', 'given'].includes(order)) throw Error('--touch-order is auto or given');
  const priority = valueOf(args, '--touch-priority') ?? 'touches';
  if (!['touches', 'demands'].includes(priority)) throw Error('--touch-priority is touches or demands');
  const colsRaw = valueOf(args, '--touch-cols'), pointsRaw = valueOf(args, '--touch-points');
  if (colsRaw !== null && pointsRaw !== null) throw Error('Use --touch-cols or --touch-points, not both');
  const capRaw = valueOf(args, '--touch-cap'), haveRaw = valueOf(args, '--touch-have'), attRaw = valueOf(args, '--touch-attackers');
  const caps = CAP_DEFAULT.slice();
  if (capRaw !== null) for (const [c, v] of Object.entries(parseColMap(capRaw, '--touch-cap', /^[1-9][0-9]{1,3}$/, 'CAP'))) caps[+c] = +v;
  const have = Array(COLS).fill(0);
  if (haveRaw !== null) for (const [c, v] of Object.entries(parseColMap(haveRaw, '--touch-have', /^[0-9]{1,4}$/, 'POINTS NOW'))) have[+c] = +v;
  let attackers = ATTACKERS_DEFAULT.slice();
  if (attRaw !== null) {
    attackers = attRaw.split(',').map(Number);
    if (!attackers.length || !attackers.every(c => Number.isInteger(c) && c >= 0 && c <= 5)) throw Error('--touch-attackers: column numbers 0 to 5 joined by commas (the [攻] members)');
  }
  const need = Array(COLS).fill(0), given = [], wantedPoints = Array(COLS).fill(0);
  let defaultTarget = false;
  if (colsRaw !== null) {
    const m = parseColMap(colsRaw, '--touch-cols', /^[1-9][0-9]{0,2}$/, 'TOUCHES');
    for (const [c, v] of Object.entries(m)) { need[+c] = +v; given.push(+c); wantedPoints[+c] = have[+c] + +v * gain; }
  } else {
    // points (default for --touch-route: the attackers to 100 each); a member that has `have` points already needs fewer touches
    defaultTarget = pointsRaw === null && route;
    if (pointsRaw !== null || route) {
      const m = parseColMap(pointsRaw ?? DEFAULT_POINTS, '--touch-points', /^[1-9][0-9]{0,3}$/, 'POINTS');
      for (const [c, v] of Object.entries(m)) { need[+c] = Math.max(0, Math.ceil((+v - have[+c]) / gain)); given.push(+c); wantedPoints[+c] = +v; }
    }
  }
  if (route) {
    for (const c of given) {
      if (!attackers.includes(c)) throw Error(`column ${c} is not an [攻] column (${attackers.join(',')}): that member gains no 心動值 (emulator report). Change --touch-attackers if your team differs`);
      if (wantedPoints[c] > caps[c]) throw Error(`column ${c}: ${wantedPoints[c]} points are above the cap ${caps[c]} (--touch-cap ${c}:N changes the cap)`);
    }
  }
  const membersRaw = valueOf(args, '--touch-members');
  const members = membersRaw === null ? null : parseColMap(membersRaw, '--touch-members', /^[wfgldh]$/, 'COLOUR-LETTER (w f g l d h)');
  const animatedRaw = valueOf(args, '--animated');
  const animated = animatedRaw === null ? [] : parseCellList(animatedRaw, '--animated');
  const minGroupsRaw = valueOf(args, '--touch-min-groups');
  const minGroups = minGroupsRaw === null ? 1 : Number(minGroupsRaw);
  if (!Number.isInteger(minGroups) || minGroups < 1 || minGroups > 9) throw Error('--touch-min-groups is a whole number 1 to 9 (at least 1: a move that dissolves nothing cannot launch 攻略)');
  const t = { mode: route ? 'route' : two ? 'two-phase' : 'probe', rule, gain, order, priority, need, given, members, animated, budget: null, budgetSource: null, probe: null, caps, have, attackers, wantedPoints, defaultTarget, minGroups };
  const parseBudget = () => {
    const b = valueOf(args, '--touch-budget'), st = valueOf(args, '--touch-steps');
    if (b !== null && st !== null) throw Error('Use --touch-steps (steps that the operator measured) or --touch-budget, not both');
    const raw = st ?? b;
    if (raw === null || !/^[1-9][0-9]{0,2}$/.test(raw)) throw Error('--touch-route needs --touch-steps=N (the steps that the move allows: measure it on the phone) or --touch-budget=CELLS (the route limit of drag.py: run touch_budget.py, do not invent it)');
    t.budget = +raw;
    t.budgetSource = st !== null ? 'the operator, --touch-steps (steps measured on the phone)' : (valueOf(args, '--touch-budget-source') || 'not named (the caller gave --touch-budget only)');
  };
  if (two) {
    // Two-phase route (work order 88, item 7): phase 1 farms ONLY the attacker columns that are under the target, phase 2 is the solver with all the remaining steps.
    if (colsRaw !== null || pointsRaw !== null) throw Error('--touch-two-phase takes --touch-hearts (the hearts now) and --touch-target, not --touch-cols or --touch-points');
    if (args.includes('--touch-count-first-batch')) throw Error('--touch-count-first-batch is not built: the first-batch gain depends on the route of phase 2, which is found after phase 1. Use a lower --touch-target');
    const heartsRaw = valueOf(args, '--touch-hearts');
    if (heartsRaw === null) throw Error('--touch-two-phase needs --touch-hearts COLUMN:NOW,... (the 心動值 that each [攻] column has now, for example 0:200,1:200,5:100)');
    const hearts = parseColMap(heartsRaw, '--touch-hearts', /^[0-9]{1,4}$/, 'HEARTS NOW');
    const targetRaw = valueOf(args, '--touch-target');
    const target = targetRaw === null ? 200 : Number(targetRaw);
    if (!Number.isInteger(target) || target < 1 || target > 1000) throw Error('--touch-target is a whole number of points, 1 to 1000 (default 200)');
    t.hearts = Array(COLS).fill(0); t.target = target; t.need = Array(COLS).fill(0); t.given = [];
    for (const [col, v] of Object.entries(hearts)) {
      const k = +col;
      if (!attackers.includes(k)) throw Error(`column ${k} is not an [攻] column (${attackers.join(',')}): that member gains no 心動值. Change --touch-attackers if your team differs`);
      if (target > caps[k]) throw Error(`column ${k}: the target ${target} is above the cap ${caps[k]} (--touch-cap ${k}:N changes the cap)`);
      t.hearts[k] = +v; t.given.push(k);
      t.need[k] = Math.max(0, Math.ceil((target - +v) / gain));   // steps into the column: 0 when the column is at or over the target
    }
    t.have = t.hearts; t.wantedPoints = t.given.reduce((a, k) => { a[k] = target; return a; }, Array(COLS).fill(0));
    parseBudget();
    return t;
  }
  if (route) {
    if (!given.length) throw Error('--touch-route needs a target: --touch-cols (for example 0:34,1:34,5:34) or --touch-points (for example 0:100,1:100,5:100)');
    parseBudget();
  } else {
    if (!/^[1-9][0-9]?$/.test(probeRaw)) throw Error('--touch-probe=N needs a whole number of touches, 1 to 99');
    t.probe = +probeRaw;
    const pc = valueOf(args, '--touch-probe-col');
    let col = pc === null ? null : Number(pc);
    if (col === null && given.length === 1) col = given[0];
    if (col === null && given.length > 1) throw Error('--touch-probe touches ONE column: give --touch-probe-col=K or one column in --touch-cols');
    if (!Number.isInteger(col) || col < 0 || col > 5) throw Error('--touch-probe needs the column: --touch-probe-col=K (0 to 5)');
    if (given.length === 1 && given[0] !== col) throw Error('--touch-probe-col and --touch-cols name different columns');
    t.probeCol = col;
    if (given.length === 1 && need[col] !== t.probe && colsRaw !== null) throw Error(`--touch-cols ${col}:${need[col]} differs from --touch-probe=${t.probe}`);
  }
  return t;
}

// ---------------------------------------------------------------------------------------------------------------- counting
class Tally {
  constructor(rule) { this.rule = rule; this.counts = Array(COLS).fill(0); this.seen = rule === 'distinct' ? new Set() : null; }
  add(x, y) {
    if (this.rule === 'enter') { this.counts[x]++; return; }
    const key = y * COLS + x;
    if (!this.seen.has(key)) { this.seen.add(key); this.counts[x]++; }
  }
  clone() { const t = new Tally(this.rule); t.counts = this.counts.slice(); if (this.seen) t.seen = new Set(this.seen); return t; }
}

const cellOf = p => Array.isArray(p) ? { x: p[0], y: p[1] } : p;

// countTouches(path, rule, {countStart}): touches per column of a route (cells {x,y}). Entries are the cells after the first one.
function countTouches(path, rule = 'enter', { countStart = false } = {}) {
  const t = new Tally(rule);
  const p = path.map(cellOf);
  if (countStart && p.length) t.add(p[0].x, p[0].y);
  for (let i = 1; i < p.length; i++) t.add(p[i].x, p[i].y);
  return t.counts;
}

// The four readings that the probe has to tell apart.
function countVariants(path) {
  return {
    'enter': countTouches(path, 'enter'),
    'enter+start': countTouches(path, 'enter', { countStart: true }),
    'distinct': countTouches(path, 'distinct'),
    'distinct+start': countTouches(path, 'distinct', { countStart: true }),
  };
}

const colText = counts => counts.map((n, c) => n > 0 ? `${c}:${n}` : null).filter(Boolean).join(',') || 'none';

// ---------------------------------------------------------------------------------------------------------------- board helpers
function toBoard(rows) { const b = new Board(COLS, ROWS); b.fromArray(rows.map(r => r.slice())); return b; }

// The board (array of rows) after the swaps of PATH, one swap per step. Independent of the solver and of the padding code.
function applyRoute(rows, path) {
  const g = rows.map(r => r.slice());
  const p = path.map(cellOf);
  for (let i = 1; i < p.length; i++) {
    const a = p[i - 1], b = p[i];
    const t = g[a.y][a.x]; g[a.y][a.x] = g[b.y][b.x]; g[b.y][b.x] = t;
  }
  return g;
}

function boardsAlong(rows, path) {   // the board after 0, 1, ... n moves
  const p = path.map(cellOf), out = [rows.map(r => r.slice())];
  let g = rows.map(r => r.slice());
  for (let i = 1; i < p.length; i++) {
    const a = p[i - 1], b = p[i];
    const t = g[a.y][a.x]; g[a.y][a.x] = g[b.y][b.x]; g[b.y][b.x] = t;
    out.push(g.map(r => r.slice()));
  }
  return out;
}

const sameGrid = (a, b) => a.every((row, y) => row.every((v, x) => v === b[y][x]));
const inBoard = (x, y) => x >= 0 && x < COLS && y >= 0 && y < ROWS;

function checkSteps(path) {
  const p = path.map(cellOf);
  for (let i = 0; i < p.length; i++) if (!inBoard(p[i].x, p[i].y)) return `cell ${p[i].x},${p[i].y} is outside the board`;
  for (let i = 1; i < p.length; i++) if (Math.abs(p[i].x - p[i - 1].x) + Math.abs(p[i].y - p[i - 1].y) !== 1) return `step ${i} (${p[i - 1].x},${p[i - 1].y} to ${p[i].x},${p[i].y}) is not to an orthogonal neighbour`;
  return null;
}

// ---------------------------------------------------------------------------------------------------------------- the padding walk
// buildPad: a closed walk from START on the comb tree {spine row r} + {the vertical line of each column that it uses}.
//   1. from START go along START's column to the spine row;  2. for each column of ORDER: along the spine to it, then up and down its line
//   until the column has its touches, then back to the spine;  3. back along the spine and START's column to START.
// OK(x,y) says whether a cell may be entered. BASE is the Tally of the net route. Returns the cells entered (excluding START) or null.
function buildPad({ start, order, spineRow, need, rule, base, ok, maxLen }) {
  const walk = [];
  let x = start.x, y = start.y;
  const tally = base.clone();
  let failed = false;
  const step = (nx, ny) => {
    if (failed) return;
    if (!ok(nx, ny) || walk.length >= maxLen) { failed = true; return; }
    walk.push({ x: nx, y: ny }); tally.add(nx, ny); x = nx; y = ny;
  };
  const vertical = to => { while (!failed && y !== to) step(x, y + Math.sign(to - y)); };
  const horizontal = to => { while (!failed && x !== to) step(x + Math.sign(to - x), y); };
  vertical(spineRow);
  for (const k of order) {
    if (failed) return null;
    if (tally.counts[k] >= need[k]) continue;
    horizontal(k);
    if (failed) return null;
    if (tally.counts[k] >= need[k]) continue;
    // the line of column k through the spine row (cells that may be entered)
    let lo = spineRow, hi = spineRow;
    while (lo > 0 && ok(k, lo - 1)) lo--;
    while (hi < ROWS - 1 && ok(k, hi + 1)) hi++;
    if (lo === hi) {
      // no cell above or below may be entered: run between the cell and a neighbour on the spine row (every second move enters column k; enter rule only)
      if (rule !== 'enter') return null;
      const nb = [k + 1, k - 1].find(c => c >= 0 && c < COLS && ok(c, spineRow));
      if (nb === undefined) return null;
      let guard = 0;
      while (!failed && tally.counts[k] < need[k]) {
        step(nb, spineRow); step(k, spineRow);
        if (++guard > maxLen) return null;
      }
      continue;
    }
    let dir = (spineRow - lo) >= (hi - spineRow) ? -1 : 1;   // towards the longer side first: fewer turns
    if (rule === 'enter') {
      // go on while the touches so far plus the way back to the spine are not enough; the way back counts as touches too
      let guard = 0;
      while (!failed && tally.counts[k] + Math.abs(y - spineRow) < need[k]) {
        if (y + dir < lo || y + dir > hi) dir = -dir;
        step(x, y + dir);
        if (++guard > 4 * maxLen) return null;
      }
    } else {
      // distinct: every cell of the line once; the way back adds nothing
      const ends = dir < 0 ? [lo, hi] : [hi, lo];
      for (const e of ends) {
        if (tally.counts[k] >= need[k]) break;
        while (!failed && y !== e && tally.counts[k] < need[k]) step(x, y + Math.sign(e - y));
      }
      if (tally.counts[k] < need[k]) return null;   // every cell of the line is entered and the column is still short: the rule allows no more
    }
    vertical(spineRow);
  }
  horizontal(start.x);
  vertical(start.y);
  if (failed) return null;
  for (let c = 0; c < COLS; c++) if (tally.counts[c] < need[c]) return null;
  return { walk, counts: tally.counts };
}

function permutations(items, limit) {
  if (items.length <= 1) return [items.slice()];
  const out = [];
  const rec = (rest, acc) => {
    if (out.length >= limit) return;
    if (!rest.length) { out.push(acc); return; }
    for (let i = 0; i < rest.length; i++) rec(rest.slice(0, i).concat(rest.slice(i + 1)), acc.concat(rest[i]));
  };
  rec(items, []);
  return out;
}

// planPad: the best padding for NET (the cells of the net route) on BOARD (rows of rune values).
//   canEnter(x, y, boardRows) says whether a cell may be entered when the board is BOARDROWS.
// Returns { ok, route, insertAt, spineRow, order, padLen, counts, builds } (ok false: best effort for a scaled-down need, `scale` < 1).
function planPad({ net, board, need, rule, budget, canEnter, order: orderMode = 'auto', given = [] }) {
  const netCells = net.map(cellOf);
  const n = netCells.length - 1;
  const base = new Tally(rule);
  for (let i = 1; i < netCells.length; i++) base.add(netCells[i].x, netCells[i].y);
  const boards = boardsAlong(board, netCells);
  const room = budget - n;
  const targets = [];
  for (let c = 0; c < COLS; c++) if (need[c] > 0) targets.push(c);
  const tryNeed = (needNow, roomNow = room) => {
    const open = targets.filter(c => base.counts[c] < needNow[c]);
    if (!open.length) return { done: true, counts: base.counts.slice(), route: netCells.slice(), padLen: 0, insertAt: null, spineRow: null, order: [], waste: 0, builds: 0 };
    if (roomNow < 2) return null;
    const orders = orderMode === 'given' ? [given.filter(c => open.includes(c))] : permutations(open, 720);
    let best = null, builds = 0;
    for (let i = 0; i <= n; i++) {
      const here = netCells[i], b = boards[i];
      const heldPlain = b[here.y][here.x];
      const ok = (cx, cy) => inBoard(cx, cy) && canEnter(cx, cy, b, heldPlain);
      if (!canEnter(here.x, here.y, b, heldPlain)) continue;   // the held rune itself must be a plain one
      for (let r = 0; r < ROWS; r++) {
        for (const order of orders) {
          if (builds++ > BUILD_LIMIT) return best && { ...best, builds };
          const res = buildPad({ start: here, order, spineRow: r, need: needNow, rule, base, ok, maxLen: roomNow });
          if (!res) continue;
          const len = res.walk.length;
          const waste = len - res.walk.filter(c => needNow[c.x] > 0).length;
          if (!best || len < best.padLen || (len === best.padLen && waste < best.waste)) {
            best = { padLen: len, waste, insertAt: i, spineRow: r, order, walk: res.walk, counts: res.counts };
          }
        }
      }
    }
    if (!best) return null;
    const route = netCells.slice(0, best.insertAt + 1).concat(best.walk, netCells.slice(best.insertAt + 1));
    return { ...best, route, builds };
  };
  let res = tryNeed(need);
  if (res) return { ok: true, scale: 1, need, ...res };
  // how many cells the full need would take (a longer limit, same search): the caller can cut the net route by the difference
  const big = tryNeed(need, 999 - n);
  const requiredCells = big ? n + big.padLen : null;
  // not possible inside the budget: the best plan for a smaller need (8 halvings of the interval), so that the log says how far it goes
  let lo = 0, hi = 1, bestRes = null, bestNeed = null;
  for (let k = 0; k < 8; k++) {
    const mid = (lo + hi) / 2;
    const scaled = need.map(v => v > 0 ? Math.max(1, Math.floor(v * mid)) : 0);
    const r = tryNeed(scaled);
    if (r) { lo = mid; bestRes = r; bestNeed = scaled; } else hi = mid;
  }
  if (bestRes) return { ok: false, scale: lo, need: bestNeed, requiredCells, ...bestRes };
  const counts = base.counts.slice();
  return { ok: false, scale: 0, need, requiredCells, counts, route: netCells.slice(), padLen: 0, insertAt: null, spineRow: null, order: [], waste: 0, builds: 0 };
}

// verifyRoute: the independent check of a padded route. Returns a list of problems (empty = fine).
//   board: rows before the move; net: the solver's route; route: the padded route; padStart/padEnd: the index range of the padding in ROUTE
function verifyRoute({ board, net, route, insertAt, padLen, canEnter }) {
  const problems = [];
  const step = checkSteps(route);
  if (step) problems.push(step);
  const a = applyRoute(board, net), b = applyRoute(board, route);
  if (!sameGrid(a, b)) problems.push('the release board of the padded route differs from the release board of the net route');
  if (route.length !== net.length + padLen) problems.push('route length is not net length plus padding');
  const r = route.map(cellOf), nn = net.map(cellOf);
  for (let i = 0; i <= insertAt; i++) if (r[i].x !== nn[i].x || r[i].y !== nn[i].y) problems.push(`the net route changed at index ${i}`);
  for (let i = insertAt + 1; i < nn.length; i++) if (r[i + padLen].x !== nn[i].x || r[i + padLen].y !== nn[i].y) problems.push(`the net route changed at index ${i}`);
  if (canEnter && padLen > 0) {
    const bs = boardsAlong(board, route);
    for (let i = insertAt + 1; i <= insertAt + padLen; i++) {
      if (!canEnter(r[i].x, r[i].y, bs[i - 1], bs[i - 1][r[i - 1].y][r[i - 1].x])) problems.push(`the padding enters ${r[i].x},${r[i].y} that must not be entered`);
    }
  }
  return problems;
}

// ---------------------------------------------------------------------------------------------------------------- phase 1 of the two-phase route
// farmRoute(needs): a zig-zag inside the listed columns, the columns in ascending order. NEEDS is {column: steps into that column}. The route starts at the top cell of the
// first column and runs down and up its column until it has made the steps (a step into the column while crossing counts too); to go on to the next column it goes up to row 0
// and along row 0. This is the hand route that was proven on the phone (phone-heart/cmd/tp1.txt: 34 steps in column 5). Returns { path, touches, pos } ({x, y} cells).
function farmRoute(needs) {
  const cols = Object.keys(needs).map(Number).filter(c => needs[c] > 0).sort((a, b) => a - b);
  const path = [], touches = Array(COLS).fill(0);
  if (!cols.length) return { path, touches, pos: null };
  let pos = null;
  const go = (x, y) => { path.push({ x, y }); pos = { x, y }; };
  for (const col of cols) {
    if (pos === null) go(col, 0);
    else {
      while (pos.y !== 0) { go(pos.x, pos.y - 1); touches[pos.x]++; }                      // up inside the current column
      while (pos.x !== col) { go(pos.x + (col > pos.x ? 1 : -1), 0); touches[pos.x]++; }   // along row 0
    }
    let dir = 1;
    while (touches[col] < needs[col]) {
      const ny = pos.y + dir;
      if (ny < 0 || ny >= ROWS) { dir = -dir; continue; }
      go(col, ny); touches[col]++;
    }
  }
  return { path, touches, pos };
}

// ---------------------------------------------------------------------------------------------------------------- the probe
// planProbe: a route that touches ONE column exactly N times (rule enter) and no other column at all. The release board is chosen so that
// as little as possible dissolves in the first batch (the first batch adds +8 per rune of the member's colour or Heart and would hide the touch gain).
function planProbe({ types, col, n, members = null, canEnter = () => true }) {
  const rows = Array.from({ length: ROWS }, (_, y) => types.slice(y * COLS, y * COLS + COLS));
  const cands = [];
  const seenWalks = new Set();
  // the family of walks inside the column: straight from row s to row a, K times a to a neighbour and back, straight from a to row e
  for (let s = 0; s < ROWS; s++) for (let a = 0; a < ROWS; a++) for (let e = 0; e < ROWS; e++) for (const dir of [1, -1]) {
    const rest = n - Math.abs(s - a) - Math.abs(a - e);
    if (rest < 0 || rest % 2 !== 0) continue;
    const k = rest / 2, nb = a + dir;
    if (k > 0 && (nb < 0 || nb >= ROWS)) continue;
    const walk = [{ x: col, y: s }];
    for (let y = s; y !== a;) { y += Math.sign(a - y); walk.push({ x: col, y }); }
    for (let i = 0; i < k; i++) { walk.push({ x: col, y: nb }); walk.push({ x: col, y: a }); }
    for (let y = a; y !== e;) { y += Math.sign(e - y); walk.push({ x: col, y }); }
    const key = walk.map(p => p.y).join('');
    if (walk.length - 1 !== n || seenWalks.has(key)) continue;
    seenWalks.add(key);
    if (walk.some(p => !canEnter(p.x, p.y))) continue;
    const after = applyRoute(rows, walk);
    const sim = BoardSimulator.resolve(toBoard(after), {});
    const first = sim.groups.slice(0, sim.firstCombos).flatMap(g => g.cells);
    const memberType = members && members[col] !== undefined ? LETTERS.indexOf(members[col]) : null;
    const gainRunes = first.filter(([x, y]) => after[y][x] === 5 || (memberType !== null && after[y][x] === memberType)).length;
    const variants = new Set(Object.values(countVariants(walk)).map(c => c[col])).size;
    cands.push({ walk, after, first, firstRunes: first.length, gainRunes, firstCombos: sim.firstCombos, s, e, a, variants, key });
  }
  if (!cands.length) return null;
  // least first-batch gain first (it would hide the touch gain), then the walk that tells most readings apart, then a fixed order
  cands.sort((p, q) => p.gainRunes - q.gainRunes || p.firstRunes - q.firstRunes || q.variants - p.variants || (p.key < q.key ? -1 : p.key > q.key ? 1 : 0));
  return cands[0];
}

// ---------------------------------------------------------------------------------------------------------------- log lines
const memberText = col => `column ${col} = team slot ${col + 1}${col === 5 ? ' (the helper)' : col === 0 ? ' (the leader)' : ''}`;
const WARN = 'UNPROVEN';   // a word that the gate does not refuse

function assumptionLines(t) {
  return [
    `TOUCH_${WARN}=on the real phone: what counts as a touch (rule ${t.rule}), the gain per touch (${t.gain}) and column k = team slot k+1. The emulator proved rule enter, +3 per step into a cell of the column, the pick-up cell not counted, a cell entered again counted (EMU-HEART-REPORT.md); not yet the phone. Probe: --touch-probe`,
    'TOUCH_LAUNCH=after the release tap the glowing portrait of each member with 100 or more (proven on the emulator: during the dissolve; a tap before the move opens the skill dialog); one tap = one hit, the member goes back to 0, the others keep theirs',
  ];
}

function firstBatchPoints(after, firstCells, members) {
  const out = {};
  for (const [col, letter] of Object.entries(members || {})) {
    const t = LETTERS.indexOf(letter);
    out[col] = FIRST_BATCH_GAIN * firstCells.filter(([x, y]) => after[y][x] === 5 || after[y][x] === t).length;
  }
  return out;
}

module.exports = {
  CAP_DEFAULT, ATTACKERS_DEFAULT, DEFAULT_POINTS, COLS, ROWS, NAMES, LETTERS, GAIN_DEFAULT, FIRST_BATCH_GAIN, parseTouchArgs, countTouches, countVariants, colText, Tally,
  farmRoute, applyRoute, boardsAlong, checkSteps, buildPad, planPad, verifyRoute, planProbe, memberText, assumptionLines, firstBatchPoints, parseCellList, valueOf,
};
