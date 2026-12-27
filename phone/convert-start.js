'use strict';
/*
Work order 131 (issue #5): the touch-conversion rule of the forced team P2 (leader and ally 公主 ‧ 夜刀神十香, [X] members), as far as the recorded moves show it,
and a planner that plans with it: `node phone/autospin.js --board B --dry --convert start:10 --convert-link usb`.

THE RULE (team skill text: 「移動符石時：將觸碰的符石添加為[種族]符石；將觸碰的符石轉化為強化符石；將觸碰的首 10 粒符石轉化為起手的種類符石」), stated only as far as the
recordings agree (phone/fixtures/convert-start/recorded.json, table in docs/game/preset-teams.md; `node phone/convert-start.js --replay-recorded`):
  R1  The rune that the finger picks up (the start rune) keeps its colour. It is not counted. (Whether it gets the badge too is not decided by the recordings: one move, s2 c1,
      needs 1 rune that fell in and dissolved without a badge on it and 3 with; no plan depends on it.)
  R2  Each of the first 10 MOVES turns the rune of the cell that the finger enters into the colour of the start rune, at the touch, before the swap.
      The count is by move: a move that enters a rune that an earlier move already turned counts as one of the 10.
  R3  Moves 11 and later turn nothing.
  R4  Every rune that the finger enters (any move) becomes an enhanced race rune (the eye badge). It plays as its colour.
Marks in the board file (issue #114): `b` is a rune with the eye badge (`db` = Dark). It plays as its colour: the recorded routes start on such runes and enter them. `e` is an enhanced rune WITHOUT that
badge. No recorded route enters one, so the planned route never does; it clears as its colour.
What the recordings do NOT show, so the planner says `cannot` (an ABORT line with its own reason, never a plan):
  - a start rune of Water, Fire or Heart (the recorded starts are Wood, Light and Dark);
  - a count other than 10; a board cell that is not a plain rune (frozen, glass shield, shocked, locked, a cell where a touch ends the move, a sealed column, ...);
  - a drag over Wi-Fi: one of the three recorded Wi-Fi moves (sun-play c1, drag exit 3) does not give the board of the model with the planned route
    (it does when the finger did not touch one corner cell after the 10 converting moves; the executed route was not recorded). The five USB moves agree.
  - a diagonal step (the planner makes none; the replay refuses one).
NOT modelled: the damage. The bonus of the team skill (「消除符石數量 ≥ 10：隊伍成員攻擊力 10 倍；增加 10 連擊」) is TEXT ONLY: the planner asks for 10 or more runes in the
FIRST batch (the reading that holds whichever batch the game counts) and prints the count. The move time (+10 s by the text) is the caller's: --max-moves.

The search is the DoraSolver of algorithm.js with its existing options convertType / convertCount (the first N moves turn the entered rune, the held rune never), once per
start colour, start cells = the cells of that colour. Nothing in algorithm.js or in the ordinary solve of autospin.js changes. Every plan is replayed here by code that does
not use the solver (replayRoute: one swap per move; cascade: runs of three, connected groups, gravity, no skyfall) and must give the solver's board and counts, else ABORT=convert-replay.
Work is bounded by states (--search-states), never by a clock: the same board and options give the same plan on any machine.
*/
const { Board, DoraSolver, BoardSimulator, CELL_FLAGS } = require('../algorithm.js');

const W = 6, H = 5, SIZE = W * H;
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const LETTERS = 'wfgldh';
const RULE = Object.freeze({
  count: 10,                                 // the only count that was recorded
  provenStartTypes: Object.freeze([2, 3, 4]), // Wood, Light, Dark: the start colours of the recorded moves that the model reproduces (test-convert-start.js derives the same set from the fixture)
  provenLink: 'usb',
});
const DEFAULT_STATES = 1500000;
const LADDER = [[200, 30], [600, 45], [1200, 60]];   // beam, route length (cut to --max-moves)
const idx = p => p.y * W + p.x;
const cellText = i => `${i % W},${Math.floor(i / W)}`;

function checkTypes(types) {
  if (!Array.isArray(types) || types.length !== SIZE || !types.every(t => Number.isInteger(t) && t >= 0 && t <= 5)) throw Error('convert-start: a board is 30 plain runes (0 to 5)');
}

function checkPath(path, diagonalOk = false) {
  if (!Array.isArray(path) || path.length < 2) throw Error('convert-start: a route needs a start cell and at least one move');
  path.forEach((p, i) => {
    if (!p || !Number.isInteger(p.x) || !Number.isInteger(p.y) || p.x < 0 || p.x >= W || p.y < 0 || p.y >= H) throw Error(`convert-start: route cell ${i} is not on the board`);
    if (i === 0) return;
    const dx = Math.abs(p.x - path[i - 1].x), dy = Math.abs(p.y - path[i - 1].y);
    if (dx + dy !== 1 && !(diagonalOk && dx === 1 && dy === 1)) throw Error(`convert-start: move ${i} (${path[i - 1].x},${path[i - 1].y} to ${p.x},${p.y}) is not one orthogonal step: no recording shows what a diagonal or a jump converts`);
  });
}

/**
 * The model, on its own (no code of algorithm.js): play ROUTE on TYPES (30 plain runes, row by row) with rules R1 to R4.
 * Returns the board after the drag (before any rune dissolves) and where the touched and the converted runes are on it.
 * ANY (work order 173, phone/turn-runes.js): a cell may hold another value than a plain rune; the caller has made sure that no converting move enters one.
 */
function replayRoute(types, path, count = RULE.count, any = false) {
  if (!any) checkTypes(types);
  checkPath(path);
  const after = types.slice();
  const rune = Array.from({ length: SIZE }, (_, i) => i);   // the identity of a rune: its cell before the drag
  const touched = new Set(), converted = new Set(), reentries = [];
  let cur = idx(path[0]);
  const startType = types[cur];
  for (let move = 1; move < path.length; move++) {
    const next = idx(path[move]);
    if (move <= count) {   // R2: at the touch, before the swap; a rune that was turned before is entered again: the move still counts
      if (converted.has(rune[next])) reentries.push(move);
      after[next] = startType;
      converted.add(rune[next]);
    }
    touched.add(rune[next]);                                                       // R4
    [after[cur], after[next]] = [after[next], after[cur]];
    [rune[cur], rune[next]] = [rune[next], rune[cur]];
    cur = next;
  }
  const cellsOf = set => rune.map((r, i) => (set.has(r) ? i : -1)).filter(i => i >= 0);
  return { after, rune, startType, heldCell: cur, touchedCells: cellsOf(touched), convertedCells: cellsOf(converted), moves: path.length - 1, convertingMoves: Math.min(count, path.length - 1), reentries };
}

/** Runs of three or more in a row or a column; null cells and wildcards (type -1) never match. Returns the marked cell indexes. */
function marked(cells) {
  const out = new Set();
  const t = i => (cells[i] === null ? -9 - i : cells[i].t < 0 ? -9 - i : cells[i].t);
  for (let y = 0; y < H; y++) for (let x = 0; x + 2 < W; x++) { const i = y * W + x; if (t(i) === t(i + 1) && t(i) === t(i + 2)) { out.add(i); out.add(i + 1); out.add(i + 2); } }
  for (let x = 0; x < W; x++) for (let y = 0; y + 2 < H; y++) { const i = y * W + x; if (t(i) === t(i + W) && t(i) === t(i + 2 * W)) { out.add(i); out.add(i + W); out.add(i + 2 * W); } }
  return out;
}

/** Connected groups (4 neighbours, one colour) of the marked cells: one group is one combo. */
function groupsOf(cells, mark) {
  const seen = new Set(), groups = [];
  for (const first of mark) {
    if (seen.has(first)) continue;
    const group = [], todo = [first];
    seen.add(first);
    while (todo.length) {
      const i = todo.pop();
      group.push(i);
      const x = i % W, y = Math.floor(i / W);
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const nx = x + dx, ny = y + dy, n = ny * W + nx;
        if (nx < 0 || nx >= W || ny < 0 || ny >= H || seen.has(n) || !mark.has(n) || cells[n].t !== cells[i].t) continue;
        seen.add(n);
        todo.push(n);
      }
    }
    groups.push(group.sort((a, b) => a - b));
  }
  return groups;
}

/**
 * The batches of a board, on its own (no code of algorithm.js). CELLS: 30 entries {t, ...}. arrive(column, n): the n-th rune that falls into the column
 * (0 = the first, it lands lowest), or null for no skyfall (the cell stays empty). Returns the settled cells and one entry per batch.
 */
function settle(cells, arrive = null) {
  const board = cells.slice(), batches = [], arrived = Array(W).fill(0);
  for (let guard = 0; guard < 60; guard++) {
    const mark = marked(board);
    if (mark.size === 0) return { cells: board, batches, arrived };
    batches.push({ cells: [...mark].sort((a, b) => a - b), groups: groupsOf(board, mark) });
    for (const i of mark) board[i] = null;
    for (let x = 0; x < W; x++) {
      const column = [];
      for (let y = H - 1; y >= 0; y--) if (board[y * W + x] !== null) column.push(board[y * W + x]);
      while (arrive && column.length < H) column.push(arrive(x, arrived[x]++));
      for (let k = 0; k < H; k++) board[(H - 1 - k) * W + x] = k < column.length ? column[k] : null;
    }
  }
  throw Error('convert-start: the board did not settle in 60 batches');
}

/** Counts of the plan without skyfall, by the own cascade: first batch runes and groups, all groups, batches. */
function cascade(types) {
  const done = settle(types.map(t => ({ t })));
  const first = done.batches[0] || { cells: [], groups: [] };
  return { firstRunes: first.cells.length, firstGroups: first.groups.length, firstCells: first.cells, totalGroups: done.batches.reduce((n, b) => n + b.groups.length, 0), batches: done.batches.length,
    firstAttrGroups: first.groups.filter(g => types[g[0]] !== 5).length };
}

// ---------------------------------------------------------------------------------------------------------------------------------------------------------
// Replay of a RECORDED move: the board before (with the looks), the route, and the settled board that the next capture shows.
// A token is a colour letter and a look: `d` plain, `d*` enhanced race rune (eye badge), `de` enhanced rune without a badge (a rune that fell in).

function parseTokens(rows) {
  if (!Array.isArray(rows) || rows.length !== H) throw Error('convert-start: a recorded board has 5 rows');
  return rows.flatMap((row, y) => {
    const tokens = String(row).trim().split(/\s+/);
    if (tokens.length !== W) throw Error(`convert-start: row ${y} of a recorded board needs 6 tokens`);
    return tokens.map(token => {
      const m = /^([wfgldh])([*e]?)$/.exec(token);
      if (!m) throw Error(`convert-start: bad token "${token}" in a recorded board`);
      return { t: LETTERS.indexOf(m[1]), look: m[2] === '*' ? 'badge' : m[2] === 'e' ? 'enhanced' : 'plain' };
    });
  });
}
const parsePath = text => String(text).trim().split(/\s+/).map(s => { const [x, y] = s.split(',').map(Number); return { x, y }; });

/**
 * A model of the conversion for the comparison table. `count` moves convert; mode 'move' counts moves (the rule), 'distinct' counts each rune once;
 * heldCounts: the start rune is the first of the count; badgeHeld: the start rune gets the badge too.
 */
const MODELS = Object.freeze({
  rule: { count: 10, mode: 'move', text: 'the rule: moves 1 to 10 convert, counted by move; the start rune is not counted and keeps its look' },
  none: { count: 0, mode: 'move', text: 'no conversion (the ordinary solver)' },
  held_counts: { count: 10, mode: 'move', heldCounts: true, text: 'the start rune is the first of the 10 (9 moves convert)' },
  distinct: { count: 10, mode: 'distinct', text: '10 different runes convert (a rune that is entered again is not counted again)' },
  eleven: { count: 11, mode: 'move', text: 'moves 1 to 11 convert' },
  all: { count: 999, mode: 'move', text: 'every move converts' },
  held_badged: { count: 10, mode: 'move', badgeHeld: true, text: 'the rule, and the start rune gets the badge too' },
});

function dragRecorded(before, path, model, diagonalOk = false) {
  checkPath(path, diagonalOk);   // diagonalOk: only for the question "what if the finger cut one corner" of the replay table, never for a plan
  const cells = before.map((c, i) => ({ t: c.t, look: c.look, rune: i }));
  let cur = idx(path[0]), n = model.heldCounts ? 1 : 0;
  const startType = cells[cur].t, counted = new Set();
  if (model.badgeHeld) cells[cur].look = 'badge';
  for (let move = 1; move < path.length; move++) {
    const next = idx(path[move]), c = cells[next];
    let converts;
    if (model.mode === 'distinct') { if (!counted.has(c.rune)) { counted.add(c.rune); n++; c.counted = n <= model.count; } converts = c.counted === true; }
    else { n++; converts = n <= model.count; }
    if (converts) c.t = startType;
    c.look = 'badge';
    [cells[cur], cells[next]] = [cells[next], cells[cur]];
    cur = next;
  }
  return { cells, startType };
}

/**
 * Does the model give the recorded settled board? The runes that fall in are not known. A rune that fell in and is still on the settled board is read from it
 * (it has no badge: a badge on it is a miss). Runes that fell in and dissolved are searched: the fewest such runes (0 to maxExtra, colour, column and arrival number)
 * that make every one of the 30 cells equal, colour and look. Returns null (not reproduced) or { extras: [{column, arrival, type}], batches: [runes per batch] }.
 */
function explainRecorded(afterDrag, settled, maxExtra = 3) {
  // One try: `extras` (Map arrival key -> colour) are runes that fell in and dissolved. Returns { batches } when all 30 cells are equal, and always the arrival keys that were used.
  const attempt = extras => {
    const keys = [];
    const open = settle(afterDrag, (x, n) => { keys.push(x * 10 + n); return extras.has(x * 10 + n) ? { t: extras.get(x * 10 + n), look: 'plain' } : { t: -1, look: 'plain', key: x * 10 + n }; });
    const bound = new Map();
    for (let i = 0; i < SIZE; i++) {
      const c = open.cells[i];
      if (c.t >= 0) continue;
      if (settled[i].look === 'badge') return { keys, batches: null };   // a rune that fell in has no eye badge
      bound.set(c.key, settled[i]);
    }
    const done = settle(afterDrag, (x, n) => (extras.has(x * 10 + n) ? { t: extras.get(x * 10 + n), look: 'plain' }
      : bound.has(x * 10 + n) ? { t: bound.get(x * 10 + n).t, look: bound.get(x * 10 + n).look } : { t: -1, look: 'plain' }));
    for (let i = 0; i < SIZE; i++) if (done.cells[i] === null || done.cells[i].t !== settled[i].t || done.cells[i].look !== settled[i].look) return { keys, batches: null };
    return { keys, batches: done.batches.map(b => b.cells.length) };
  };
  // Breadth first by the number of such runes: a rune can only be one that really arrives (an arrival key of the try before it), so the search stays small.
  let level = [new Map()];
  const tried = new Set(['']);
  for (let n = 0; n <= maxExtra; n++) {
    const next = [];
    for (const extras of level) {
      const r = attempt(extras);
      if (r.batches) return { extras: [...extras].sort((p, q) => p[0] - q[0]).map(([key, t]) => ({ column: Math.floor(key / 10), arrival: key % 10, type: LETTERS[t] })), batches: r.batches };
      if (n === maxExtra) continue;
      for (const key of new Set(r.keys)) {
        if (extras.has(key)) continue;
        for (let t = 0; t < 6; t++) {
          const more = new Map(extras).set(key, t);
          const sign = [...more].sort((p, q) => p[0] - q[0]).map(([k, c]) => `${k}:${c}`).join(',');
          if (tried.has(sign)) continue;
          tried.add(sign);
          next.push(more);
        }
      }
    }
    level = next;
  }
  return null;
}

/** How many of the runes that the model keeps (no skyfall) sit where the recorded board has them, column by column from the bottom: [equal, kept]. */
function keptInPlace(afterDrag, settled) {
  const done = settle(afterDrag);
  let equal = 0, kept = 0;
  for (let x = 0; x < W; x++) for (let y = H - 1; y >= 0; y--) {
    const c = done.cells[y * W + x];
    if (c === null) continue;
    kept++;
    if (c.t === settled[y * W + x].t && c.look === settled[y * W + x].look) equal++;
  }
  return [equal, kept];
}

/**
 * One recorded move of the fixture against one model: { reproduced, extras, batches, kept: [equal, kept] } (reproduced = all 30 cells of the settled board).
 * skipMove N: the question "what if the finger did not touch the cell of move N" (a corner that the finger cut: the step before and after become one diagonal step).
 */
function replayRecorded(move, modelName = 'rule', maxExtra = 3, skipMove = null) {
  const model = MODELS[modelName];
  if (!model) throw Error(`convert-start: unknown model ${modelName}`);
  const before = parseTokens(move.before), settled = parseTokens(move.after);
  const route = parsePath(move.path);
  if (skipMove !== null) {
    const a = route[skipMove - 1], b = route[skipMove + 1];
    if (!a || !b || Math.abs(a.x - b.x) !== 1 || Math.abs(a.y - b.y) !== 1) return { reproduced: false, extras: null, batches: null, kept: null, notCorner: true };   // only a corner can be cut
    route.splice(skipMove, 1);
  }
  const { cells } = dragRecorded(before, route, model, skipMove !== null);
  const found = explainRecorded(cells, settled, maxExtra);
  return { reproduced: found !== null, extras: found ? found.extras : null, batches: found ? found.batches : null, kept: keptInPlace(cells, settled) };
}

// ---------------------------------------------------------------------------------------------------------------------------------------------------------
// The planner (called by phone/autospin.js when --convert start:N is on the command line).

const VALUE_FLAGS = ['--convert', '--convert-link', '--board', '--max-moves', '--search-states', '--first-runes', '--start', '--end'];
const PLAIN_FLAGS = ['--dry', '--raw-board-log'];

/**
 * True when the command line asks for THIS planner (team P2, its bonus and its badges): the start-type conversion together with `--convert-link`, how the drag is sent. `--convert=start:N` without the link is an
 * option of the ordinary solver (work order 173, phone/turn-runes.js), and the ordinary `--convert TYPE:N` is neither.
 */
function requested(args) {
  return require('./turn-runes').asked(args) && args.some(a => a === '--convert-link' || a.startsWith('--convert-link='));
}

function parseArgs(args) {
  const values = new Map();
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    const eq = a.indexOf('=');
    const key = a.startsWith('--') && eq > 0 ? a.slice(0, eq) : a;
    if (PLAIN_FLAGS.includes(a)) { values.set(a, true); continue; }
    if (!VALUE_FLAGS.includes(key)) return { refused: a };
    if (values.has(key)) return { refused: `${key} (given twice)` };
    const value = eq > 0 && a.startsWith('--') ? a.slice(eq + 1) : args[++i];
    if (value === undefined || value === '' || String(value).startsWith('--')) return { refused: `${key} (no value)` };
    values.set(key, String(value));
  }
  return { values };
}

const parseCell = text => { const m = /^([0-5]),([0-4])$/.exec(text); return m ? { x: +m[1], y: +m[2] } : null; };

/**
 * RUN(args, io): io.readBoard(file) gives the cells of autospin's board reader, io.cellLabel(cell) its label, io.logBoard its board printer.
 * Prints the plan in the line format of the ordinary solve, or one ABORT line (no plan).
 */
function run(args, io) {
  const out = line => console.log('[TOS] ' + line);
  const abort = (reason, text) => { out(`ABORT=${reason} ${text} (no touch sent)`); return null; };
  const parsed = parseArgs(args);
  if (parsed.refused) return abort('convert-start-combined', `${parsed.refused} cannot be combined with --convert start:N; accepted: ${[...PLAIN_FLAGS, ...VALUE_FLAGS].join(' ')}`);
  const v = parsed.values;
  if (!v.has('--dry')) return abort('convert-start-dry', '--convert start:N plans only with --dry: nothing here sends a touch');
  if (!v.has('--board')) return abort('convert-start-board', '--convert start:N plans a typed board only (--board FILE): no frame mode and no live capture passes this option');
  const spec = /^start:(\d{1,3})$/i.exec(v.get('--convert'));
  if (!spec) return abort('convert-start-count', `use --convert start:${RULE.count} (got "${v.get('--convert')}")`);
  if (Number(spec[1]) !== RULE.count) return abort('convert-start-count', `cannot plan a conversion of the first ${spec[1]} touched runes: only ${RULE.count} (team P2) was recorded`);
  const link = v.get('--convert-link');
  if (link !== RULE.provenLink) return abort('convert-link', `cannot plan for --convert-link ${link}: one of the three recorded Wi-Fi moves (sun-play c1, drag exit 3) does not give the board of the model with the planned route. Only usb is replay-proven`);
  const number = (flag, def, min, max) => {
    const raw = v.get(flag);
    if (raw === undefined) return def;
    if (!/^\d{1,9}$/.test(raw) || +raw < min || +raw > max) throw Error(`${flag} must be a whole number, ${min} to ${max}`);
    return +raw;
  };
  const maxMoves = number('--max-moves', 30, 1, 999);
  const budget = number('--search-states', DEFAULT_STATES, 1, 999999999);
  const runesRaw = v.get('--first-runes') ?? `${RULE.count}+`;
  const runesMatch = /^([1-9]|[12][0-9]|30)(\+?)$/.exec(runesRaw);
  if (!runesMatch) throw Error('--first-runes must be N (exactly) or N+ (at least), N 1 to 30');
  const minFirstRunes = +runesMatch[1], exactFirstRunes = runesMatch[2] === '';
  const pin = {};
  for (const flag of ['--start', '--end']) {
    if (!v.has(flag)) continue;
    pin[flag] = parseCell(v.get(flag));
    if (!pin[flag]) throw Error(`${flag} must be "col,row" with col 0-5 and row 0-4`);
  }

  const cells = io.readBoard(v.get('--board'));
  const labels = cells.map(row => row.map(c => io.cellLabel(c)));
  out(`CONVERT_RULE=start:${RULE.count} link=${link} (moves 1 to ${RULE.count} turn the entered rune into the colour of the start rune, counted by move; the start rune is not counted; every entered rune becomes an enhanced race rune; replay-proven on the recorded USB moves, NOT proven by a planned move on the phone)`);
  io.logBoard('BOARD — DETECTED', labels, 'BOARD_ROW');
  const notPlain = [], badges = [], untouched = [];   // (issue #114: the cells with the marks `b` and `e`)
  cells.forEach((row, y) => row.forEach((c, x) => {
    if (!NAMES.includes(labels[y][x]) || (c.flags ?? 0) !== 0 || c.thorn) notPlain.push(`${x},${y}:${labels[y][x]}${(c.flags ?? 0) !== 0 ? '(flag)' : ''}${c.thorn && NAMES.includes(labels[y][x]) ? '(thorn)' : ''}`);
    if (c.eyeBadge) badges.push(y * W + x);
    if (c.enhanced) untouched.push(y * W + x);
  }));
  if (notPlain.length) return abort('convert-start-cell', `cannot plan: ${notPlain.join(' ')} is not a plain rune, and no recording shows what a touch converts there`);
  const types = labels.flat().map(l => NAMES.indexOf(l));
  const flags = untouched.length === 0 ? null : Array.from({ length: H }, (_, y) => Array.from({ length: W }, (_, x) => (untouched.includes(y * W + x) ? CELL_FLAGS.NO_SWAP | CELL_FLAGS.NO_PICKUP : 0)));
  if (untouched.length) out(`CONVERT_UNTOUCHED=${untouched.map(cellText).join(' ')} (enhanced runes without the race badge: no recording shows a touch on one, so the route never enters them; they clear as their colour)`);
  const pinnedOn = ['--start', '--end'].filter(flag => pin[flag] && untouched.includes(idx(pin[flag])));
  if (pinnedOn.length) return abort('convert-start-cell', `cannot plan: ${pinnedOn.join(' and ')} is an enhanced rune without the race badge, and no recording shows a touch on one`);

  const startCellsOf = t => types.map((type, i) => (type === t && !untouched.includes(i) ? i : -1)).filter(i => i >= 0 && (!pin['--start'] || i === idx(pin['--start'])));
  if (pin['--start'] && !RULE.provenStartTypes.includes(types[idx(pin['--start'])])) {
    return abort('convert-start-type', `cannot plan a start on ${NAMES[types[idx(pin['--start'])]]} (${pin['--start'].x},${pin['--start'].y}): the recorded start colours are ${RULE.provenStartTypes.map(t => NAMES[t]).join(', ')}`);
  }
  const startTypes = RULE.provenStartTypes.filter(t => startCellsOf(t).length > 0);
  out(`CONVERT_START_TYPES=${RULE.provenStartTypes.map(t => `${NAMES[t]}:${types.filter(x => x === t).length}`).join(' ')} (start cells per colour that the recordings cover; a start on ${[0, 1, 2, 3, 4, 5].filter(t => !RULE.provenStartTypes.includes(t)).map(t => NAMES[t]).join(', ')} was never recorded and is not planned)`);
  if (startTypes.length === 0) return abort('convert-start-type', `cannot plan: the board has no ${RULE.provenStartTypes.map(t => NAMES[t]).join(', ')} rune to start on${pin['--start'] ? ' at the pinned start' : ''}; no other start colour was recorded`);
  if (v.has('--max-moves')) out(`MAX_MOVES=${maxMoves} (route limit in cells from the caller; the planner never returns a longer route)`);
  if (pin['--start'] || pin['--end']) out(`PIN=start:${pin['--start'] ? `${pin['--start'].x},${pin['--start'].y}` : 'any'} end:${pin['--end'] ? `${pin['--end'].x},${pin['--end'].y}` : 'any'}`);
  out(`CONVERT_TARGET=first-runes${exactFirstRunes ? '==' : '>='}${minFirstRunes}${v.has('--first-runes') ? '' : ' (default: the bonus line of the team skill asks for 10 or more runes; the FIRST batch is the count that holds whichever batch the game counts)'}`);

  const toBoard = () => { const b = new Board(W, H); b.fromArray(Array.from({ length: H }, (_, y) => types.slice(y * W, y * W + W))); return b; };
  const meets = s => s.moves.length > 0 && (exactFirstRunes ? s.firstRunes === minFirstRunes : s.firstRunes >= minFirstRunes);
  // Issue #114: "counted by move" rests on ONE recorded move. So a plan in which one of the first ten moves enters a turned rune again is taken only when there is no other: a rung whose best plan has such a
  // move is searched a second time, and there the finger does not come back to one of the last ten cells (fireRoute of the solver).
  const again = s => replayRoute(types, s.path).reentries.length > 0;
  const better = (a, b) => b === null || (a.again !== b.again ? !a.again : a.sol.score > b.sol.score || (a.sol.score === b.sol.score && (a.sol.comboCount > b.sol.comboCount || (a.sol.comboCount === b.sol.comboCount && a.sol.moves.length < b.sol.moves.length))));
  const t0 = Date.now();
  let left = budget, best = null, rungs = 0, stopped = null;
  const ladder = LADDER.map(([beam, moves]) => [beam, Math.min(moves, maxMoves)]).filter(([b, m], i, all) => all.findIndex(([b2, m2]) => b2 === b && m2 === m) === i);
  search: for (const [beam, moves, fireRoute] of ladder.flatMap(([b, m]) => [[b, m, 0], [b, m, RULE.count]])) {
    if (fireRoute > 0 && best === null) continue;
    for (const t of startTypes) {
      if (left <= 0) { stopped = 'states'; break search; }
      const solver = new DoraSolver(toBoard(), {
        beamWidth: beam, maxPath: moves, convertType: t, convertCount: RULE.count, minFirstRunes, exactFirstRunes, fireRoute, flags,
        startCells: startCellsOf(t).map(i => ({ x: i % W, y: Math.floor(i / W) })), endCells: pin['--end'] ? [pin['--end']] : null, maxStates: left, shieldRule: null,
      });
      const sol = solver.solve();
      left -= solver.stats.states;
      rungs++;
      const met = meets(sol);
      out(`ESCALATE beam=${beam} maxPath=${moves} start=${NAMES[t]}${fireRoute > 0 ? ' no_reentry=on' : ''} result=${met ? 'met' : 'short'} first_runes=${sol.firstRunes} states=${solver.stats.states}`);
      if (met && better({ sol, again: again(sol) }, best)) best = { sol, beam, moves, type: t, again: again(sol) };
    }
    if (best && !best.again) break;
  }
  out(`CONVERT_WORK states=${budget - left} of ${budget} rungs=${rungs}${stopped ? ' stopped_by=states' : ''} (a count of work; ${Date.now() - t0} ms is information only)`);
  if (!best) {
    out(`NOT_FOUND after ladder to beam=${ladder[ladder.length - 1][0]} maxPath=${ladder[ladder.length - 1][1]} (${stopped ? 'work budget used' : 'all rungs ran'}; not a proof that no route exists)`);
    return abort('first-runes', `cannot plan: no route of at most ${maxMoves} moves with ${exactFirstRunes ? 'exactly' : 'at least'} ${minFirstRunes} runes in the first batch was found${pin['--start'] || pin['--end'] ? ' with the pinned cells' : ''}`);
  }

  // The replay that does not use the solver: the route on the typed board, then the own cascade. A difference is a stop, never a plan.
  const { sol, type } = best;
  const model = replayRoute(types, sol.path);
  const own = cascade(model.after);
  const solverAfter = sol.board.grid.flat();
  const sim = BoardSimulator.resolve(sol.board.clone(), { shieldRule: null });
  const wrong = [];
  if (model.after.some((t, i) => t !== solverAfter[i])) wrong.push('the board after the drag differs from the solver board');
  if (model.startType !== type || !RULE.provenStartTypes.includes(model.startType)) wrong.push('the start colour is not the planned one');
  if (own.firstRunes !== sim.firstRunes || own.firstGroups !== sim.firstCombos || own.totalGroups !== sim.totalCombos) wrong.push(`the own cascade counts ${own.firstRunes} runes, ${own.firstGroups} groups, ${own.totalGroups} in all; the simulator ${sim.firstRunes}, ${sim.firstCombos}, ${sim.totalCombos}`);
  if (sol.firstRunes !== own.firstRunes || sol.comboCount !== own.totalGroups) wrong.push('the counts of the plan differ from the replay');
  if (!meets({ moves: sol.moves, firstRunes: own.firstRunes })) wrong.push('the first batch of the replay misses the target');
  if (model.moves > maxMoves) wrong.push(`the route has ${model.moves} moves, the limit is ${maxMoves}`);
  if (sol.path.some(p => untouched.includes(idx(p)))) wrong.push('the route enters an enhanced rune without the race badge');
  if (pin['--start'] && idx(sol.path[0]) !== idx(pin['--start'])) wrong.push('the route does not start on the pinned cell');
  if (pin['--end'] && model.heldCell !== idx(pin['--end'])) wrong.push('the route does not end on the pinned cell');
  if (wrong.length) return abort('convert-replay', `the plan failed its own replay: ${wrong.join('; ')}`);

  out(`SOLVE ms=${Date.now() - t0} engine=ConvertStart(DoraSolver,beam=${best.beam},maxPath=${best.moves},start=${NAMES[type]}) start=${sol.path[0].x},${sol.path[0].y} moves=${model.moves} first=${own.firstGroups} firstAttr=${own.firstAttrGroups} firstRunes=${own.firstRunes} combos=${own.totalGroups} chains=${own.batches} weight=${sol.score}`);
  out('PATH=' + sol.path.map(p => `${p.x},${p.y}`).join(' '));
  io.logBoard('BOARD — AFTER DRAG, BEFORE DISSOLVE', Array.from({ length: H }, (_, y) => model.after.slice(y * W, y * W + W).map(t => NAMES[t])), 'BOARD_AFTER_ROW');
  out(`CONVERT_START=${NAMES[type]} at ${sol.path[0].x},${sol.path[0].y} (the start rune ends on ${cellText(model.heldCell)}: it keeps its colour and is not one of the ${RULE.count})`);
  out(`CONVERT_CONVERTED=${model.convertedCells.map(cellText).join(' ')} (the cells that hold, after the drag, a rune that one of the first ${model.convertingMoves} moves turned into ${NAMES[type]})`);
  out(`CONVERT_TOUCHED=${model.touchedCells.map(cellText).join(' ')} (enhanced race runes after the drag: every rune that the finger entered; the start rune is not in this list)`);
  if (badges.length) out(`CONVERT_BADGES=${model.rune.map((r, i) => (badges.includes(r) || model.touchedCells.includes(i) ? i : -1)).filter(i => i >= 0).map(cellText).join(' ')} (every enhanced race rune after the drag: the touched ones, and those that had the badge before the move)`);
  out(`CONVERT_REENTRY=${model.reentries.length ? `moves ${model.reentries.join(',')} enter a rune that an earlier move already turned: each is one of the ${RULE.count} moves and turns no new rune (counted by move: the recorded USB move preset-run/s2 c2 shows it, the reading "10 different runes" does not give its board)` : 'none (no move of the first ' + model.convertingMoves + ' enters a rune that an earlier move turned)'}`);
  out('FIRST_WAVE_CLEARED=' + own.firstCells.map(cellText).join(' '));
  out(`CONVERT_BONUS=first batch ${own.firstRunes} runes: ${own.firstRunes >= 10 ? '10 or more' : 'fewer than 10'} (the team skill text gives ATK x10 and +10 combos for 10 or more runes cleared: TEXT ONLY, the damage is not modelled; runes that fall in are not known)`);
  out(`CONVERT_RESULT=start ${NAMES[type]} moves=${model.moves} converting=${model.convertingMoves} first_runes=${own.firstRunes} first_groups=${own.firstGroups} combos=${own.totalGroups} replay ok (own swap replay and own cascade, no skyfall)`);
  out('DRY_RUN=1 (no touch sent)');
  return { path: sol.path, after: model.after, type, own, model };
}

module.exports = { RULE, MODELS, replayRoute, cascade, settle, parseTokens, parsePath, dragRecorded, explainRecorded, keptInPlace, replayRecorded, requested, run, NAMES, LETTERS };

// `node phone/convert-start.js --replay-recorded [FILE|-] [--models] [--max-extra N]`: the table of the recorded moves (default file: the fixture; `-` = JSON on stdin).
if (require.main === module) {
  const argv = process.argv.slice(2);
  if (argv[0] !== '--replay-recorded') { console.error('Usage: node phone/convert-start.js --replay-recorded [FILE] [--models] [--max-extra N]'); process.exit(2); }
  const file = argv[1] === '-' ? 0 : argv[1] && !argv[1].startsWith('--') ? argv[1] : require('path').join(__dirname, 'fixtures', 'convert-start', 'recorded.json');   // `-`: the moves on stdin
  const maxExtra = argv.includes('--max-extra') ? Number(argv[argv.indexOf('--max-extra') + 1]) : 3;
  const data = JSON.parse(require('fs').readFileSync(file, 'utf8'));
  let bad = 0;
  for (const move of data.moves) {
    if (!move.after) { console.log(`CONVERT_REPLAY move=${move.name} link=${move.link} result=no-settled-board (${move.why_no_after || 'no capture of the settled board'})`); continue; }
    for (const name of argv.includes('--models') ? Object.keys(MODELS) : ['rule']) {
      const r = replayRecorded(move, name, maxExtra);
      const skyfall = r.reproduced ? ` fell_in_and_dissolved=${r.extras.length}${r.extras.length ? '(' + r.extras.map(e => `${e.type}@column${e.column}#${e.arrival}`).join(',') + ')' : ''} batches=${r.batches.join('+')}` : '';
      console.log(`CONVERT_REPLAY move=${move.name} link=${move.link} model=${name} result=${r.reproduced ? 'reproduced cells=30/30' : 'NOT-reproduced'} kept_in_place=${r.kept[0]}/${r.kept[1]}${skyfall}`);
      if (name === 'rule' && r.reproduced !== (move.expect === 'reproduced')) bad++;
    }
  }
  process.exit(bad ? 1 : 0);
}
