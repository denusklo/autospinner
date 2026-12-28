// TOS Auto Spinner - Rune Movement Algorithm

/**
 * Per-cell constraint flags for real-game board effects.
 * Passed as a 5x6 bitmask grid `flags[y][x]`; flags are POSITIONAL — they
 * stay with the cell, not the rune (matches the sealed-column observation;
 * per-rune travelling effects use a different mechanism — see FROZEN below).
 * Combine freely: e.g. a frozen rune = NO_PICKUP | NO_SWAP.
 */
const CELL_FLAGS = {
  NO_DISSOLVE: 1, // cell never joins a match group (sealed column/tile)
  NO_PICKUP: 2,   // rune cannot be grabbed as the held rune
  NO_SWAP: 4,     // cell cannot be entered/displaced by a drag path
  // Work order 61: a touch ends the move (an enemy shot row, a sticky rune). The route may END on such a cell
  // (the last step enters it and the swap counts) and may never pass through one; it cannot START on one.
  TOUCH_ENDS: 8,
  // Work order 173 (轉化): no recording says what a turning touch does to the rune of this cell (a frozen, locked, shielded, enhanced, set or marked one). While the moves turn the runes (convertType START_TYPE,
  // the first convertCount moves) the route never enters it, and it never starts there. After them it is a cell as every other one. No other search reads the flag.
  NO_TURN: 16,
};

/**
 * Frozen rune (ice mechanic): a PER-RUNE travelling effect,
 * unlike the positional CELL_FLAGS above. In-game an ICED rune is fully
 * normal and dissolvable, but if it survives a spin round it FREEZES for 3
 * rounds. A frozen rune moves, swaps, and falls like any other rune (the ice
 * shell travels WITH it) but never joins a match group until the freeze
 * expires (between turns — so within one solve it simply never dissolves).
 * Modeled as a 7th rune value on the board grid: excluded from run scans,
 * pair potential, and color-count bounds. Its base element is irrelevant
 * while frozen. (The dissolvable iced pre-state needs no special value — it
 * plays as its base element.) Only BoardSimulator / DoraSolver /
 * TargetPlanner understand this value — never feed frozen boards to the
 * legacy solvers (MatchFinder etc.), which would match 6s as a color.
 */
const FROZEN = 6;

// Attribute rune types (屬性珠): every element except Heart. Used by the
// first-wave attribute-combo target (首消N屬) for steering/qualification.
const ATTR_TYPES = [0, 1, 2, 3, 4];

/**
 * Shielded rune (corrected 2026-07-10): a
 * PER-RUNE travelling status, same family as FROZEN above (travels WITH the
 * dragged rune, so it needs the same in-band board-value trick — a plain
 * positional Set can't follow a rune through a drag path). UNLIKE frozen,
 * a shielded rune matches and dissolves completely normally (joins runs with
 * plain runes of the same color, counts toward clear-type demands, etc.) —
 * the ONLY special rule is at the WHOLE-BOARD level: if a color still has
 * >=1 shielded rune before this move, it must still have >=1 AFTER every
 * cascade wave resolves (User-stated: "if board has zero shield rune, the
 * card cannot attack"). Modeled as SHIELD_BASE + baseType (values 7..12 for
 * the 6 rune types) so the value travels through Board.swap/set/clone
 * exactly like FROZEN does, with no extra per-call wiring needed anywhere
 * that only moves values around. Anywhere board values are inspected for
 * their MATCHABLE type (run scans, pair potential, clear-type totals),
 * convert through `baseType()` first; anywhere the raw distinction matters
 * (is this specific cell shielded right now), use `isShielded()`.
 */
const SHIELD_BASE = 7;

/**
 * Cursed rune (corrected: originally modeled
 * POSITIONALLY like the fire-hazard mechanic — WRONG, per live User
 * correction: "the curse badge will follow the rune unlike fire-hazard
 * mechanic"). Same PER-RUNE travelling family as shield/FROZEN above, so it
 * needs the same in-band board-value trick. UNLIKE shield (a per-COLOR count
 * floor), a cursed rune's rule is a hard per-INSTANCE "never": it matches
 * and dissolves completely normally (joins runs with plain runes of the
 * same color), but a board where a cursed cell's rune actually gets swept
 * into ANY wave's dissolving group is simply forbidden as an answer — same
 * "matches normally, reject the outcome" posture as the ORIGINAL
 * hazardPositions fix, just tracked by RUNE IDENTITY (this
 * board value) instead of a fixed board COORDINATE, since the User confirmed
 * this effect travels with the dragged rune through swaps/gravity, a plain
 * position Set cannot follow that.
 */
const CURSE_BASE = 13;
/**
 * Enhanced rune (work order 61, white sparkle, 強化符石): a PER-RUNE travelling mark, same in-band family as shield and curse:
 * ENHANCED_BASE + type (values 19..24). It matches and dissolves exactly like its base colour; the only extra is that
 * BoardSimulator.resolve counts the enhanced runes that dissolve in the first batch (firstEnhancedByType), for enemy
 * skills like 3233 ("the first batch must hold the five enhanced colours"). Only used when that demand is on; a rune
 * cannot be enhanced AND shielded or cursed in this model (autospin.js refuses that board).
 */
const ENHANCED_BASE = 19;
const TYPE_OF_TABLE = [0, 1, 2, 3, 4, 5, FROZEN, 0, 1, 2, 3, 4, 5, 0, 1, 2, 3, 4, 5, 0, 1, 2, 3, 4, 5];
function baseType(v) { return v >= 0 ? TYPE_OF_TABLE[v] : v; }
function isShielded(v) { return v >= SHIELD_BASE && v < CURSE_BASE; }
function isCursed(v) { return v >= CURSE_BASE && v < ENHANCED_BASE; }
function isEnhanced(v) { return v >= ENHANCED_BASE; }

// Reusable scratch buffers for BoardSimulator.findComboGroups (hot path:
// millions of calls per solve; per-call allocation made GC ~46% of solver
// CPU). Safe because the function never re-enters and JS isolates are
// single-threaded (each worker thread is its own isolate with its own copy).
let comboBlocked = new Uint8Array(30);
let comboMarked = new Uint8Array(30);
let comboVisited = new Uint8Array(30);
const comboStack = [];

/**
 * Fire-route constraint (AutoDora spec §4.4, "--fire-route"): every cell the
 * finger LEAVES catches fire; the fire lasts `fireLen` moves, and a move that
 * re-enters a still-burning cell is forbidden. As the finger advances the
 * oldest fired cell is released. `path` includes the CURRENT cell as its last
 * element, so the burning window is the `fireLen` cells immediately BEFORE it
 * (the current cell you're standing on is not a re-entry target). Returns true
 * if moving to (nx,ny) is blocked. fireLen<=0 disables the constraint.
 * (Subsumes the no-immediate-backtrack rule for fireLen>=1.)
 */
/**
 * Compact board-state key (internal dedup/cache use only): one char per cell
 * (rune values -1..6 → char codes 49..56), ~half the bytes of the old
 * `grid.join(';')` key so Map/Set hashing and key retention cost less. The
 * mapping is bijective per board size, so dedup/cache semantics are
 * unchanged. Callers append one held-cell char (33 + cell index) for
 * board+cell keys; those live in separate Sets/Maps from bare grid keys,
 * so the two key kinds never collide.
 */
const keyScratch = [];
function gridKeyOf(board) {
  const g = board.grid, h = board.height, w = board.width;
  keyScratch.length = w * h;
  let i = 0;
  for (let y = 0; y < h; y++) {
    const row = g[y];
    for (let x = 0; x < w; x++) keyScratch[i++] = row[x] + 50;
  }
  return String.fromCharCode.apply(String, keyScratch);
}

function fireBlocked(path, nx, ny, fireLen) {
  if (fireLen <= 0) return false;
  const end = path.length - 1; // current cell index — excluded (you're on it)
  for (let i = end - 1; i >= 0 && i >= end - fireLen; i--) {
    if (path[i].x === nx && path[i].y === ny) return true;
  }
  return false;
}

// Touch-conversion card skill: perform one drag step from (x,y) to (nx,ny)
// on `board` (mutated in place), converting the touched destination cell to
// `convertType` first if this move's 1-indexed touch number is within
// `convertCount`. `touchIndex` = the caller's current path length BEFORE
// appending this move (path starts at length 1 with just the start cell, so
// the first move is touch #1). No-op swap (plain Board.swap) when
// convertType is null or convertCount is 0.
function applyDragSwap(board, x, y, nx, ny, touchIndex, convertType, convertCount) {
  if (convertType !== null && touchIndex <= convertCount) {
    board.set(nx, ny, convertType === START_TYPE ? baseType(board.get(x, y)) : convertType);
  }
  board.swap(x, y, nx, ny);
}

// Work order 173 (轉化: "the first N touched runes turn into the type of the START rune"): the convertType of a search in which the START rune names the type. The start rune is the rune in the finger for the whole
// drag, and it never turns itself: so its type is the one of the rune in the cell of the finger, and a state (board, cell of the finger) says everything, as in the other searches.
const START_TYPE = 'start';

/** Work order 173: how many runes of type T are on BOARD (a frozen one has no type). */
const runesOf = (board, t) => board.grid.reduce((n, row) => n + row.reduce((m, v) => m + (v >= 0 && v !== FROZEN && baseType(v) === t ? 1 : 0), 0), 0);

function firstWaveNoOk(sim, types) {
  for (const t of types ?? []) {
    if ((sim.firstClearedByType[t] ?? 0) > 0) return false;
  }
  return true;
}

// --keep (work order 170): no rune of the listed types clears in ANY batch of the move, and the move clears something (a move that clears nothing keeps every rune, and it is no
// plan). SIM: BoardSimulator.resolve of the board that the drag leaves. New runes that fall from above are not in it: nobody knows them before the move.
function keepOk(sim, types) {
  if (types.length === 0) return true;
  for (const t of types) if (sim.totalClearedByType[t] > 0) return false;
  return sim.totalCombos > 0;
}

// ---- Work order 179 (issue #183): three demands of an enemy's shield, beside every other rule of the wave ----
// DEMANDS (BoardSimulator.demands): null, or an object with one or more of
//   runes: {type, least, first}  「消除 ≥N 粒 X 符石」 (--type-runes): LEAST runes of the type or more clear. All groups and all batches count together: the words of the game do not say 首批
//   equal: [types]               「同時首批消除相同組數的 … 符石」 (--equal-groups): the first batch has the same number of groups of each type, one at least
//   most: {combos, first}        「達成 ≤N 連擊 (Combo)」 (--most-combos): so many combos at most, and a move that clears nothing is no plan
// FIRST: the green grid, where only the first batch clears.
const LATE = 20;          // a plan whose runes of `runes` need a later batch is worth so many combos less: it never beats one that has them in the first batch, which is certain
const LATER_RUNE = 0.6;   // and a rune of a later batch steers the beam by this share of one of the first batch

/** How many groups of each of TYPES are in the first batch of SIM (BoardSimulator.resolve). */
function groupsEach(sim, types) {
  const out = types.map(() => 0);
  for (let i = 0; i < sim.firstCombos; i++) { const at = types.indexOf(sim.groups[i].type); if (at >= 0) out[at]++; }
  return out;
}
/** The runes that count for `runes`, and the combos that count for `most`. */
const typedRunes = (sim, runes) => (runes.first ? sim.firstClearedByType : sim.totalClearedByType)[runes.type];
const countedCombos = (sim, most) => most.first ? sim.firstCombos : sim.totalCombos;

/** Does a move with the simulation SIM (of the board that the drag leaves) meet the DEMANDS? New runes that fall in are not in it: for `most` they are a risk (playFalls), for the other two they take nothing away. */
function demandsOk(sim, demands) {
  if (demands === null) return true;
  const {runes, equal, most} = demands;
  if (runes && typedRunes(sim, runes) < runes.least) return false;
  if (equal) { const n = groupsEach(sim, equal); if (n[0] === 0 || n.some(k => k !== n[0])) return false; }
  return !most || (sim.totalCombos > 0 && countedCombos(sim, most) <= most.combos);
}
/** A plan that has the runes of `runes` only together with a later batch. */
const needsLater = (sim, demands) => demands !== null && !!demands.runes && sim.firstClearedByType[demands.runes.type] < demands.runes.least;
/** The runes that fall in can break `most`: the number of combos, or 0 when they cannot (no such demand, or the green grid). */
const fallLimit = demands => demands !== null && demands.most && !demands.most.first ? demands.most.combos : 0;

// ---- Work order 170, part 2 (天降): the runes that fall in from above, beside --keep ----
// The game picks them at random, so this is a chance and never a promise. After EACH batch the runes above fall, new runes fill the empty cells, and what stands in a line now is the next batch (so the
// recorded boards of phone/convert-start.js settled too). A pair of kept Fires beside a cell that gets a new rune clears with ONE new Fire, a single one needs two.
const FALL_SEED = 170;                    // one seed: the same board gives the same answer on every machine, and two plans are compared with the same runes
const FALL_STEER = 0.25;                  // the share of the risk that steers the beam. The whole of it decides between plans only: in the beam it would cost the numbers of combos that the wave asks for
const WISH_PAIRS = 1;                     // --prefer: what two wished runes side by side are worth to the beam (a group that clears needs them first). They rank no plan
const SEARCH_FALLS = 200, POOL = 32;      // the last choice of a search: its best plans, each with so many played falls (2.5 microseconds for one)
function fallRandom(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

/**
 * Plays FALLS falls (default 400) of the board that the drag leaves, each one to its last batch.
 * OPTIONS: sealedColumns, flags, twoMatch, noSolvableTypes as BoardSimulator.resolve; falls; seed; chances: six weights, how often each type falls (default BoardSimulator.fallChances: all equal);
 * most (work order 179): a number of combos.
 * @returns {{falls:number, stay:number, lost:number, own:number, holds:number}} stay: the falls in which every rune of KEEPTYPES that is on BOARD now stays; lost: how many of these runes clear, in all falls
 *   together; own: the falls in which they all stay and new runes of these types clear by themselves (three new ones in a line: no path can stop that); holds: the falls with MOST combos or fewer, those of the
 *   board and the new ones together
 */
function playFalls(board, keepTypes, options = {}) {
  const W = board.width, H = board.height, N = W * H, falls = options.falls ?? 400, random = fallRandom(options.seed ?? FALL_SEED);
  const chances = options.chances ?? BoardSimulator.fallChances, sum = chances.reduce((n, c) => n + c, 0), upTo = chances.map((_, t) => chances.slice(0, t + 1).reduce((n, c) => n + c, 0) / sum);
  const newRune = () => { const r = random(); let t = 0; while (t < 5 && r >= upTo[t]) t++; return t; };
  const most = options.most ?? 0, stack = [];
  const dead = new Uint8Array(N), start = new Int8Array(N), kept = new Uint8Array(FROZEN + 1);
  for (const t of keepTypes) kept[t] = 1;
  for (let i = 0; i < N; i++) {
    const x = i % W, y = (i - x) / W;
    start[i] = baseType(board.grid[y][x]);
    if ((options.sealedColumns ?? []).includes(x) || (options.flags && (options.flags[y][x] & CELL_FLAGS.NO_DISSOLVE) !== 0)) dead[i] = 1;
  }
  const needs = [1, 2].map(batch => { const twos = BoardSimulator.twosIn(batch, options.twoMatch) ?? []; return [0, 1, 2, 3, 4, 5].map(t => (options.noSolvableTypes ?? []).includes(t) ? 99 : [...twos].includes(t) ? 2 : 3); });
  const cell = new Int8Array(N), now = new Uint8Array(N), gone = new Uint8Array(N);   // the type of a cell (-1: empty, FROZEN: it never clears), if its rune is one of now, if it clears in this batch
  const lines = need => {
    let any = false;
    gone.fill(0);
    for (let pass = 0; pass < 2; pass++) {
      const step = pass === 0 ? 1 : W, length = pass === 0 ? W : H, count = pass === 0 ? H : W;
      for (let k = 0; k < count; k++) {
        const base = pass === 0 ? k * W : k;
        let a = 0;
        while (a < length) {
          const i = base + a * step, t = cell[i];
          if (t < 0 || t === FROZEN || dead[i] === 1) { a++; continue; }
          let b = a + 1;
          while (b < length && cell[base + b * step] === t && dead[base + b * step] === 0) b++;
          if (b - a >= need[t]) { any = true; for (let j = a; j < b; j++) gone[base + j * step] = 1; }
          a = b;
        }
      }
    }
    return any;
  };
  const parts = () => {   // the combos of the batch: the runes of one type in GONE that touch are one
    let count = 0;
    for (let i = 0; i < N; i++) {
      if (gone[i] !== 1) continue;
      count++; gone[i] = 2; stack.push(i);
      while (stack.length > 0) {
        const j = stack.pop(), x = j % W, t = cell[j];
        if (x + 1 < W && gone[j + 1] === 1 && cell[j + 1] === t) { gone[j + 1] = 2; stack.push(j + 1); }
        if (x > 0 && gone[j - 1] === 1 && cell[j - 1] === t) { gone[j - 1] = 2; stack.push(j - 1); }
        if (j + W < N && gone[j + W] === 1 && cell[j + W] === t) { gone[j + W] = 2; stack.push(j + W); }
        if (j >= W && gone[j - W] === 1 && cell[j - W] === t) { gone[j - W] = 2; stack.push(j - W); }
      }
    }
    for (let i = 0; i < N; i++) if (gone[i] === 2) gone[i] = 1;
    return count;
  };
  const out = {falls, stay: 0, lost: 0, own: 0, holds: 0};
  for (let n = 0; n < falls; n++) {
    cell.set(start); now.fill(1);
    let lost = 0, own = false, combos = 0;
    for (let batch = 1; batch <= 100 && lines(needs[batch === 1 ? 0 : 1]); batch++) {   // (100: a guard; a fall has 3 batches on the average)
      if (most > 0) combos += parts();
      for (let i = 0; i < N; i++) if (gone[i] === 1) { if (kept[cell[i]] === 1) { if (now[i] === 1) lost++; else own = true; } cell[i] = -1; }
      for (let x = 0; x < W; x++) {
        let to = H - 1;
        for (let y = H - 1; y >= 0; y--) { const i = y * W + x; if (cell[i] === -1) continue; const j = to * W + x; if (j !== i) { cell[j] = cell[i]; now[j] = now[i]; cell[i] = -1; } to--; }
        for (; to >= 0; to--) { cell[to * W + x] = newRune(); now[to * W + x] = 0; }
      }
    }
    if (lost === 0) { out.stay++; if (own) out.own++; }
    if (combos <= most) out.holds++;
    out.lost += lost;
  }
  return out;
}

/** The lines in which a kept type clears after the first batch, for fallSign: [{type, chance: the chance of m new runes of the type for m = 0 to 3, lines: [[cell index]]}]. */
function keptLines(board, keepTypes, {sealedColumns = [], flags = null, twoMatch = null, noSolvableTypes = []}) {
  const W = board.width, H = board.height, chances = BoardSimulator.fallChances, sum = chances.reduce((n, c) => n + c, 0), twos = [...(BoardSimulator.twosIn(2, twoMatch) ?? [])];
  const open = i => !sealedColumns.includes(i % W) && (flags === null || (flags[Math.floor(i / W)][i % W] & CELL_FLAGS.NO_DISSOLVE) === 0);
  return keepTypes.filter(t => !noSolvableTypes.includes(t)).map(type => {
    const need = twos.includes(type) ? 2 : 3, p = chances[type] / sum, lines = [];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) for (const [dx, dy] of [[1, 0], [0, 1]]) {
      if (x + dx * (need - 1) >= W || y + dy * (need - 1) >= H) continue;
      const line = Array.from({length: need}, (_, k) => (y + k * dy) * W + x + k * dx);
      if (line.every(open)) lines.push(line);
    }
    return {type, chance: [1, p, p * p, p * p * p], lines};
  });
}

/**
 * A cheap sign of the same risk, for each state of a search: AFTER is the board after the known batches (empty cells on top). The chance that new runes alone complete a line that holds a kept rune, as if
 * the lines had nothing to do with each other and nothing cleared after them. Against 400 played falls on the final boards of 12 searches the correlation is 0.81 to 0.98.
 */
function fallSign(after, lines) {
  const g = after.grid, W = after.width;
  let safe = 1;
  for (const {type, chance, lines: all} of lines) {
    next: for (const line of all) {
      let empty = 0, own = false;
      for (const i of line) {
        const x = i % W, v = g[(i - x) / W][x];
        if (v === -1) empty++;
        else if (baseType(v) === type) own = true;
        else continue next;
      }
      if (own) safe *= 1 - chance[empty];
    }
  }
  return 1 - safe;
}

/** Work order 179: the lines that new runes can complete after the known batches, for overSign: [{chance: for each type the chance that ONE new rune is of it, 0 when the type needs lines of another length, lines:
 * [[cell index]]}], the lines of three first, and those of two for the types that clear in twos after the first batch. */
function openLines(board, {sealedColumns = [], flags = null, twoMatch = null, noSolvableTypes = []}) {
  const W = board.width, H = board.height, chances = BoardSimulator.fallChances, sum = chances.reduce((n, c) => n + c, 0), twos = [...(BoardSimulator.twosIn(2, twoMatch) ?? [])];
  const open = i => !sealedColumns.includes(i % W) && (flags === null || (flags[Math.floor(i / W)][i % W] & CELL_FLAGS.NO_DISSOLVE) === 0);
  const linesOf = need => {
    const out = [];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) for (const [dx, dy] of [[1, 0], [0, 1]]) {
      if (x + dx * (need - 1) >= W || y + dy * (need - 1) >= H) continue;
      const line = Array.from({length: need}, (_, k) => (y + k * dy) * W + x + k * dx);
      if (line.every(open)) out.push(line);
    }
    return out;
  };
  const chance = need => chances.map((c, t) => noSolvableTypes.includes(t) || twos.includes(t) !== (need === 2) ? 0 : c / sum);
  return [3, 2].filter(need => need === 3 || twos.length > 0).map(need => ({chance: chance(need), lines: linesOf(need)}));
}

/**
 * A cheap sign of the chance that new runes bring more than SPARE combos, for each state of a search beside `most`: AFTER is the board after the known batches (empty cells on top), LINES: openLines. The number of
 * lines that new runes complete there, on the average, says the chance of one more combo; the numbers for two and more are fitted. Against 1500 played falls on the final boards of 118 searches with 1 to 7 combos
 * the correlation is 0.92 for one combo more, 0.88 for two and 0.84 for three.
 */
function overSign(after, lines, spare) {
  const g = after.grid, W = after.width;
  let sum = 0;
  for (const {chance, lines: all} of lines) {
    next: for (const line of all) {
      let empty = 0, type = -1;
      for (const i of line) {
        const x = i % W, v = g[(i - x) / W][x];
        if (v === -1) empty++;
        else if (v === FROZEN || (type !== -1 && baseType(v) !== type)) continue next;
        else type = baseType(v);
      }
      if (empty === 0) continue;
      if (type !== -1) sum += chance[type] ** empty;
      else for (const c of chance) sum += c ** empty;
    }
  }
  const one = 1 - Math.exp(-1.1 * sum);
  return spare <= 0 ? one : one * Math.min(0.6, 0.17 + 0.4 * sum) * 0.4 ** (spare - 1);
}

/**
 * What a plan is worth beside its demands, in combos: its combos, less keepPrice for the risk that a kept rune clears by what falls in (RISK: a share from 0 to 1), plus preferPrice for each rune of the
 * preferred types that clears (WISHED: how many; --prefer). In steps of 0.02, so that a difference that says nothing does not decide against a shorter route. Without --keep and --prefer: the combos.
 * Issue #96: less 100 for each locked rune that clears (LOCKED: how many; --avoid-clear), which is more than the combos of any plan: a plan that clears one is never better than a plan that clears none.
 * Work order 179: less mostPrice for the risk that new runes bring more combos than --most-combos allows (OVER: a share from 0 to 1), and less LATE when the runes of --type-runes need a later batch (LATER).
 */
const planWorth = (combos, risk, wished = 0, locked = 0, over = 0, later = false) =>
  Math.round((combos - BoardSimulator.keepPrice * risk - BoardSimulator.mostPrice * over + BoardSimulator.preferPrice * wished - 100 * locked - (later ? LATE : 0)) * 50) / 50;

/** Work order 170 (--prefer): how many runes of the wished types a plan clears, by the simulation SIM of its board: in the whole move, or in the first batch only (WISH.first: the green grid). */
const wishedOf = (sim, wish) => wish === null ? 0 : wish.types.reduce((n, t) => n + (wish.first ? sim.firstClearedByType : sim.totalClearedByType)[t], 0);
/** The combos that count beside them: of the whole move, or of the first batch when nothing clears after it. */
const combosFor = (sim, wish) => wish !== null && wish.first ? sim.firstCombos : sim.totalCombos;

// --first-wave-have: the mirror image of firstWaveNoOk — every listed
// type must clear AT LEAST ONE rune in wave 1 (not necessarily all of it,
// unlike clearTypes/). Callers are expected to pass an already-feasible
// list (autospin.js drops types with too few runes on the board before
// calling the solver, per the CLEAR_ALL_INFEASIBLE-style interactive prompt).
function firstWaveHaveOk(sim, types) {
  for (const t of types ?? []) {
    if ((sim.firstClearedByType[t] ?? 0) === 0) return false;
  }
  return true;
}

// --first-wave-have-enhanced (work order 61): every listed colour must have at least one ENHANCED rune that dissolves in
// wave 1. The simulation must have been run with trackEnhanced.
function firstWaveHaveEnhancedOk(sim, types) {
  for (const t of types ?? []) {
    if ((sim.firstEnhancedByType[t] ?? 0) === 0) return false;
  }
  return true;
}

/**
 * Represents the game board state
 */
class Board {
  constructor(width = 6, height = 5) {
    this.width = width;
    this.height = height;
    this.grid = [];
  }

  /**
   * Initialize board from array
   * @param {Array<Array<number>>} grid - 2D array where numbers represent rune types
   * Rune types: 0=Water, 1=Fire, 2=Wood, 3=Light, 4=Dark, 5=Heart
   */
  fromArray(grid) {
    this.grid = grid.map(row => [...row]);
  }

  /**
   * Get rune at position
   */
  get(x, y) {
    if (x < 0 || x >= this.width || y < 0 || y >= this.height) {
      return -1;
    }
    return this.grid[y][x];
  }

  /**
   * Set rune at position
   */
  set(x, y, value) {
    if (x >= 0 && x < this.width && y >= 0 && y < this.height) {
      this.grid[y][x] = value;
    }
  }

  /**
   * Swap two positions
   */
  swap(x1, y1, x2, y2) {
    const temp = this.get(x1, y1);
    this.set(x1, y1, this.get(x2, y2));
    this.set(x2, y2, temp);
  }

  /**
   * Clone the board
   */
  clone() {
    const newBoard = new Board(this.width, this.height);
    newBoard.fromArray(this.grid);
    return newBoard;
  }

  /**
   * Print board to console (for debugging)
   */
  print() {
    const symbols = ['💧', '🔥', '🌿', '💡', '🌙', '❤️'];
    console.log('Board:');
    for (let y = 0; y < this.height; y++) {
      let row = '';
      for (let x = 0; x < this.width; x++) {
        const rune = this.get(x, y);
        row += symbols[rune] || '?';
      }
      console.log(row);
    }
  }
}

/**
 * Find matches on the board
 */
class MatchFinder {
  constructor(board) {
    this.board = board;
  }

  /**
   * Find all matches of 3 or more
   * @returns {Array<Object>} Array of match objects with {type, positions}
   */
  findMatches() {
    const matches = [];
    const matched = new Set();

    // Check horizontal matches
    for (let y = 0; y < this.board.height; y++) {
      for (let x = 0; x < this.board.width - 2; x++) {
        const type = this.board.get(x, y);
        if (type === -1) continue;

        let count = 1;
        let positions = [[x, y]];

        for (let dx = 1; x + dx < this.board.width; dx++) {
          if (this.board.get(x + dx, y) === type) {
            count++;
            positions.push([x + dx, y]);
          } else {
            break;
          }
        }

        if (count >= 3) {
          matches.push({type, positions, direction: 'horizontal'});
          positions.forEach(pos => matched.add(`${pos[0]},${pos[1]}`));
        }
      }
    }

    // Check vertical matches
    for (let x = 0; x < this.board.width; x++) {
      for (let y = 0; y < this.board.height - 2; y++) {
        const type = this.board.get(x, y);
        if (type === -1) continue;

        let count = 1;
        let positions = [[x, y]];

        for (let dy = 1; y + dy < this.board.height; dy++) {
          if (this.board.get(x, y + dy) === type) {
            count++;
            positions.push([x, y + dy]);
          } else {
            break;
          }
        }

        if (count >= 3) {
          matches.push({type, positions, direction: 'vertical'});
          positions.forEach(pos => matched.add(`${pos[0]},${pos[1]}`));
        }
      }
    }

    return matches;
  }

  /**
   * Calculate score for current board state
   */
  calculateScore() {
    const matches = this.findMatches();
    let score = 0;

    for (const match of matches) {
      // Basic scoring: more runes = higher score
      score += match.positions.length * 10;

      // Bonus for longer matches
      if (match.positions.length >= 4) {
        score += 20;
      }
      if (match.positions.length >= 5) {
        score += 50;
      }
    }

    // Bonus for number of combos
    score += matches.length * 25;

    return {score, comboCount: matches.length, matches};
  }
}

/**
 * Path finder for rune movement
 */
class PathFinder {
  constructor(board, startX, startY) {
    this.board = board;
    this.startX = startX;
    this.startY = startY;
  }

  /**
   * Generate a movement path
   * @param {Array<string>} directions - Array of directions ('up', 'down', 'left', 'right')
   * @returns {Object} Final board state and path
   */
  generatePath(directions) {
    const board = this.board.clone();
    const path = [{x: this.startX, y: this.startY}];
    let currentX = this.startX;
    let currentY = this.startY;

    for (const dir of directions) {
      let nextX = currentX;
      let nextY = currentY;

      switch (dir) {
        case 'up':
          nextY = Math.max(0, currentY - 1);
          break;
        case 'down':
          nextY = Math.min(board.height - 1, currentY + 1);
          break;
        case 'left':
          nextX = Math.max(0, currentX - 1);
          break;
        case 'right':
          nextX = Math.min(board.width - 1, currentX + 1);
          break;
      }

      // Swap positions on the board
      board.swap(currentX, currentY, nextX, nextY);

      currentX = nextX;
      currentY = nextY;
      path.push({x: currentX, y: currentY});
    }

    return {board, path};
  }

  /**
   * Find best path using simple heuristic search
   * @param {number} maxMoves - Maximum number of moves
   * @returns {Object} Best path and resulting score
   */
  findBestPath(maxMoves = 20) {
    let bestScore = 0;
    let bestPath = [];
    let bestBoard = null;

    // Simple random search (can be improved with better algorithms)
    const directions = ['up', 'down', 'left', 'right'];
    const attempts = 100;

    for (let attempt = 0; attempt < attempts; attempt++) {
      const moves = [];
      for (let i = 0; i < maxMoves; i++) {
        moves.push(directions[Math.floor(Math.random() * directions.length)]);
      }

      const result = this.generatePath(moves);
      const matcher = new MatchFinder(result.board);
      const scoreData = matcher.calculateScore();

      if (scoreData.score > bestScore) {
        bestScore = scoreData.score;
        bestPath = result.path;
        bestBoard = result.board;
      }
    }

    return {
      path: bestPath,
      score: bestScore,
      board: bestBoard
    };
  }
}

/**
 * Maximizes combos by finding optimal board arrangement
 */
class ComboMaximizer {
  constructor(board) {
    this.board = board;
  }

  /**
   * Count runes by type
   * @returns {Array<number>} Count for each rune type (0-5)
   */
  countRunes() {
    const counts = [0, 0, 0, 0, 0, 0];
    for (let y = 0; y < this.board.height; y++) {
      for (let x = 0; x < this.board.width; x++) {
        const rune = this.board.get(x, y);
        if (rune >= 0 && rune < 6) {
          counts[rune]++;
        }
      }
    }
    return counts;
  }

  /**
   * Generate optimal target board using greedy placement
   * @returns {Board} Target board with maximized combos
   */
  generateTargetBoard() {
    const counts = this.countRunes();
    const targetBoard = new Board(this.board.width, this.board.height);

    // Initialize with -1 (empty)
    targetBoard.grid = Array(this.board.height).fill(0).map(() => Array(this.board.width).fill(-1));

    // Sort rune types by count (descending) to place most abundant runes first
    const runeTypes = counts.map((count, type) => ({type, count}))
                            .filter(r => r.count > 0)
                            .sort((a, b) => b.count - a.count);

    let placementsMade = [];

    // Try to place runes in combos (prioritize longer combos)
    for (const {type, count} of runeTypes) {
      let remaining = count;

      // Try to place 5-combos horizontally
      while (remaining >= 5) {
        const pos = this.findEmptyRow(targetBoard, 5);
        if (pos) {
          for (let i = 0; i < 5; i++) {
            targetBoard.set(pos.x + i, pos.y, type);
          }
          placementsMade.push({type, size: 5, orientation: 'horizontal'});
          remaining -= 5;
        } else {
          break;
        }
      }

      // Try to place 4-combos horizontally
      while (remaining >= 4) {
        const pos = this.findEmptyRow(targetBoard, 4);
        if (pos) {
          for (let i = 0; i < 4; i++) {
            targetBoard.set(pos.x + i, pos.y, type);
          }
          placementsMade.push({type, size: 4, orientation: 'horizontal'});
          remaining -= 4;
        } else {
          break;
        }
      }

      // Try to place 3-combos horizontally
      while (remaining >= 3) {
        const pos = this.findEmptyRow(targetBoard, 3);
        if (pos) {
          for (let i = 0; i < 3; i++) {
            targetBoard.set(pos.x + i, pos.y, type);
          }
          placementsMade.push({type, size: 3, orientation: 'horizontal'});
          remaining -= 3;
        } else {
          break;
        }
      }

      // Place remaining runes in available spots (try to group them)
      if (remaining > 0) {
        const emptyPositions = this.findAllEmptyPositions(targetBoard);
        for (let i = 0; i < Math.min(remaining, emptyPositions.length); i++) {
          const pos = emptyPositions[i];
          targetBoard.set(pos.x, pos.y, type);
        }
      }
    }

    return targetBoard;
  }

  /**
   * Find an empty horizontal row segment of specified length
   */
  findEmptyRow(board, length) {
    for (let y = 0; y < board.height; y++) {
      for (let x = 0; x <= board.width - length; x++) {
        let allEmpty = true;
        for (let i = 0; i < length; i++) {
          if (board.get(x + i, y) !== -1) {
            allEmpty = false;
            break;
          }
        }
        if (allEmpty) {
          return {x, y};
        }
      }
    }
    return null;
  }

  /**
   * Find all empty positions on the board
   */
  findAllEmptyPositions(board) {
    const positions = [];
    for (let y = 0; y < board.height; y++) {
      for (let x = 0; x < board.width; x++) {
        if (board.get(x, y) === -1) {
          positions.push({x, y});
        }
      }
    }
    return positions;
  }
}

/**
 * Beam Search Solver for finding optimal paths
 */
class BeamSearchSolver {
  constructor(board, beamWidth = 10, maxMoves = 25, verbose = true) {
    this.board = board;
    this.beamWidth = beamWidth; // Number of best candidates to keep
    this.maxMoves = maxMoves;
    this.verbose = verbose; // Whether to log progress
  }

  /**
   * Calculate heuristic: how close is current board to target board
   * Lower is better (distance to target)
   */
  calculateDistanceToTarget(currentBoard, targetBoard) {
    let distance = 0;
    const width = currentBoard.width;
    const height = currentBoard.height;

    // Count runes in correct positions
    let correctPositions = 0;
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        if (currentBoard.get(x, y) === targetBoard.get(x, y)) {
          correctPositions++;
        }
      }
    }

    // Higher correct positions = lower distance
    distance = (width * height) - correctPositions;
    return distance;
  }

  /**
   * Find path to target board using beam search
   * @param {Board} targetBoard - The target board configuration (optional)
   * @param {number} startX - Starting position X
   * @param {number} startY - Starting position Y
   * @returns {Object} Best path found and resulting score
   */
  findPathToTarget(targetBoard, startX, startY) {
    const directions = ['up', 'down', 'left', 'right'];

    // State: {board, path, currentX, currentY, score, distance}
    let beam = [{
      board: this.board.clone(),
      path: [{x: startX, y: startY}],
      currentX: startX,
      currentY: startY,
      moves: []
    }];

    let bestResult = null;
    let bestScore = -Infinity;
    let noImprovementCount = 0;

    for (let moveCount = 0; moveCount < this.maxMoves; moveCount++) {
      const candidates = [];
      const seenStates = new Set(); // Deduplicate board states

      // Progress logging every 5 moves
      if (this.verbose && moveCount % 5 === 0 && moveCount > 0) {
        console.log(`Move ${moveCount}/${this.maxMoves}: Best score so far: ${bestScore} (${bestResult?.comboCount || 0} combos)`);
      }

      // Generate all possible next states
      for (const state of beam) {
        for (const dir of directions) {
          const newState = this.makeMove(state, dir);
          if (newState) {
            // Create hash of board state to avoid duplicates
            const stateHash = this.hashBoard(newState.board);
            if (seenStates.has(stateHash)) {
              continue; // Skip duplicate states
            }
            seenStates.add(stateHash);

            // Calculate fitness: combination of score and distance to target
            const matcher = new MatchFinder(newState.board);
            const scoreData = matcher.calculateScore();

            let distance = 0;
            if (targetBoard) {
              distance = this.calculateDistanceToTarget(newState.board, targetBoard);
            }

            // Fitness = score - (distance penalty)
            // Higher score is better, lower distance is better
            newState.score = scoreData.score;
            newState.distance = distance;
            newState.fitness = targetBoard ? scoreData.score - (distance * 1.5) : scoreData.score;
            newState.comboCount = scoreData.comboCount;

            candidates.push(newState);

            // Track best result so far
            if (scoreData.score > bestScore) {
              bestScore = scoreData.score;
              noImprovementCount = 0;
              bestResult = {
                path: newState.path,
                moves: newState.moves,
                score: scoreData.score,
                comboCount: scoreData.comboCount,
                board: newState.board
              };
            }
          }
        }
      }

      if (candidates.length === 0) break;

      // Keep only top beamWidth candidates
      candidates.sort((a, b) => b.fitness - a.fitness);
      beam = candidates.slice(0, this.beamWidth);

      // Early termination if no improvement for several iterations
      noImprovementCount++;
      if (noImprovementCount > 10 && bestScore > 0) {
        if (this.verbose) {
          console.log(`Early termination at move ${moveCount} (no improvement for 10 iterations)`);
        }
        break;
      }
    }

    return bestResult || {path: [{x: startX, y: startY}], moves: [], score: 0, comboCount: 0};
  }

  /**
   * Create a hash of the board state for deduplication
   */
  hashBoard(board) {
    let hash = '';
    for (let y = 0; y < board.height; y++) {
      for (let x = 0; x < board.width; x++) {
        hash += board.get(x, y);
      }
    }
    return hash;
  }

  /**
   * Make a move in a given direction
   */
  makeMove(state, direction) {
    const {board, path, currentX, currentY, moves} = state;
    let nextX = currentX;
    let nextY = currentY;

    switch (direction) {
      case 'up':
        nextY = currentY - 1;
        break;
      case 'down':
        nextY = currentY + 1;
        break;
      case 'left':
        nextX = currentX - 1;
        break;
      case 'right':
        nextX = currentX + 1;
        break;
    }

    // Check bounds
    if (nextX < 0 || nextX >= board.width || nextY < 0 || nextY >= board.height) {
      return null;
    }

    // Create new state
    const newBoard = board.clone();
    newBoard.swap(currentX, currentY, nextX, nextY);

    return {
      board: newBoard,
      path: [...path, {x: nextX, y: nextY}],
      currentX: nextX,
      currentY: nextY,
      moves: [...moves, direction]
    };
  }

  /**
   * Find best path from all starting positions
   * @param {Board} targetBoard - Optional target board to aim for
   * @returns {Object} Best solution found
   */
  solve(targetBoard = null) {
    let bestOverall = {score: 0, path: [], startX: 0, startY: 0};

    // If no target provided, just maximize score
    if (!targetBoard) {
      // Try a subset of starting positions (not all to save time)
      const positions = this.getSampledStartPositions();

      for (const {x, y} of positions) {
        const result = this.findPathToTarget(null, x, y);
        if (result.score > bestOverall.score) {
          bestOverall = {
            score: result.score,
            path: result.path,
            moves: result.moves,
            comboCount: result.comboCount,
            startX: x,
            startY: y,
            board: result.board
          };
        }
      }
    } else {
      // Try all starting positions when we have a target
      const totalPositions = this.board.width * this.board.height;
      let positionsTried = 0;

      for (let y = 0; y < this.board.height; y++) {
        for (let x = 0; x < this.board.width; x++) {
          positionsTried++;
          if (this.verbose) {
            console.log(`Trying start position (${x}, ${y}) [${positionsTried}/${totalPositions}]...`);
          }

          const result = this.findPathToTarget(targetBoard, x, y);
          if (result.score > bestOverall.score) {
            if (this.verbose) {
              console.log(`  ✓ New best! Score: ${result.score}, Combos: ${result.comboCount}`);
            }
            bestOverall = {
              score: result.score,
              path: result.path,
              moves: result.moves,
              comboCount: result.comboCount,
              startX: x,
              startY: y,
              board: result.board
            };
          } else if (this.verbose) {
            console.log(`  Score: ${result.score}`);
          }
        }
      }
    }

    return bestOverall;
  }

  /**
   * Get sampled starting positions (to reduce computation)
   */
  getSampledStartPositions() {
    const positions = [];
    const width = this.board.width;
    const height = this.board.height;

    // Sample corners, center, and a few random positions
    positions.push({x: 0, y: 0}); // Top-left
    positions.push({x: width - 1, y: 0}); // Top-right
    positions.push({x: 0, y: height - 1}); // Bottom-left
    positions.push({x: width - 1, y: height - 1}); // Bottom-right
    positions.push({x: Math.floor(width / 2), y: Math.floor(height / 2)}); // Center

    // Add some random positions
    for (let i = 0; i < 10; i++) {
      positions.push({
        x: Math.floor(Math.random() * width),
        y: Math.floor(Math.random() * height)
      });
    }

    return positions;
  }
}

/**
 * Unlimited-time intensive solver using parallel beam search
 */
class UnlimitedSolver {
  constructor(board) {
    this.board = board;
  }

  /**
   * Run exhaustive search with no time limit
   * Uses iterative deepening and multiple beam widths
   */
  async solve(targetBoard = null, onProgress = null) {
    console.log('=== UNLIMITED SEARCH MODE ===');
    console.log('This will run until no better solution is found');
    console.log('Press Ctrl+C in console to stop early');

    let globalBest = {score: 0, path: [], startX: 0, startY: 0};
    let iterationCount = 0;
    let noImprovementIterations = 0;
    const maxNoImprovement = 5; // Stop after 5 full iterations with no improvement

    // Phase 1: Wide beam search with increasing depth
    const beamWidths = [50, 100, 150];
    const moveLimits = [30, 50, 70, 100];

    for (const beamWidth of beamWidths) {
      for (const maxMoves of moveLimits) {
        iterationCount++;
        console.log(`\n--- Iteration ${iterationCount}: Beam=${beamWidth}, Moves=${maxMoves} ---`);

        const result = await this.runParallelSearch(targetBoard, beamWidth, maxMoves, onProgress);

        if (result.score > globalBest.score) {
          globalBest = result;
          noImprovementIterations = 0;
          console.log(`🎯 NEW GLOBAL BEST! Score: ${result.score}, Combos: ${result.comboCount}`);
        } else {
          noImprovementIterations++;
          console.log(`No improvement (${result.score} <= ${globalBest.score})`);
        }

        // Update UI if callback provided
        if (onProgress) {
          onProgress({
            iteration: iterationCount,
            bestScore: globalBest.score,
            bestCombos: globalBest.comboCount,
            currentBeam: beamWidth,
            currentMoves: maxMoves
          });
        }
      }
    }

    // Phase 2: Targeted search from best positions
    console.log('\n--- Phase 2: Refinement ---');
    console.log('Focusing on most promising starting positions...');

    // Try the best starting position with extreme parameters
    const ultraSolver = new BeamSearchSolver(this.board, 200, 150, false); // Silent for now
    const ultraResult = ultraSolver.solve(targetBoard);

    if (ultraResult.score > globalBest.score) {
      globalBest = ultraResult;
      console.log(`🎯 ULTRA SEARCH IMPROVED! Score: ${ultraResult.score}, Combos: ${ultraResult.comboCount}`);
    }

    console.log('\n=== SEARCH COMPLETE ===');
    console.log(`Final Best Score: ${globalBest.score}`);
    console.log(`Final Best Combos: ${globalBest.comboCount}`);
    console.log(`Iterations Run: ${iterationCount}`);
    console.log('========================\n');

    return globalBest;
  }

  /**
   * Run beam search from all starting positions in parallel (simulated)
   */
  async runParallelSearch(targetBoard, beamWidth, maxMoves, onProgress) {
    const positions = this.getAllStartPositions();
    let best = {score: 0, path: [], startX: 0, startY: 0};

    // Process positions in batches to avoid blocking UI too long
    const batchSize = 5;
    for (let i = 0; i < positions.length; i += batchSize) {
      const batch = positions.slice(i, Math.min(i + batchSize, positions.length));

      // Process batch
      for (const pos of batch) {
        const solver = new BeamSearchSolver(this.board, beamWidth, maxMoves, false); // Silent mode
        const result = solver.findPathToTarget(targetBoard, pos.x, pos.y);

        if (result.score > best.score) {
          best = {
            ...result,
            startX: pos.x,
            startY: pos.y
          };
        }
      }

      // Yield to browser to keep UI responsive
      await this.sleep(10);

      if (onProgress && i % 10 === 0) {
        onProgress({
          positionsChecked: i,
          totalPositions: positions.length,
          bestScore: best.score
        });
      }
    }

    return best;
  }

  /**
   * Get all possible starting positions
   */
  getAllStartPositions() {
    const positions = [];
    for (let y = 0; y < this.board.height; y++) {
      for (let x = 0; x < this.board.width; x++) {
        positions.push({x, y});
      }
    }
    return positions;
  }

  /**
   * Sleep helper for async operation
   */
  sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
  }
}

/**
 * Main solver class
 */
class RuneSolver {
  constructor(boardState) {
    this.board = new Board();
    this.board.fromArray(boardState);
  }

  /**
   * Find the best move
   * @returns {Object} Best starting position and path
   */
  solve() {
    let bestOverall = {score: 0, path: [], startX: 0, startY: 0};

    // Try starting from each position
    for (let y = 0; y < this.board.height; y++) {
      for (let x = 0; x < this.board.width; x++) {
        const pathFinder = new PathFinder(this.board, x, y);
        const result = pathFinder.findBestPath(30);

        if (result.score > bestOverall.score) {
          bestOverall = {
            score: result.score,
            path: result.path,
            startX: x,
            startY: y,
            board: result.board
          };
        }
      }
    }

    return bestOverall;
  }
}

/**
 * Exact forward model of the puzzle (per docs/autodora-algorithm-spec.md §2 Steps 3-4).
 * Unlike MatchFinder, this: (a) never double-counts runs of 4+, (b) merges
 * L/T-shaped connected matches into one combo via flood fill, (c) simulates
 * clear -> gravity -> cascade chains. No skyfall: cleared cells stay empty
 * (spec §7 states skyfall is animation-only for solving).
 * Rune encoding is this project's (0=Water..5=Heart), NOT the spec's (docs/autodora-algorithm-spec.md swaps Water and Fire).
 */
class BoardSimulator {
  /** Work order 168: the colours of TWOMATCH that clear at a run of two in batch number BATCH (1 = the first batch of the drag), or null (see BoardSimulator.twoMatchWhen). */
  static twosIn(batch, twoMatch) {
    const when = BoardSimulator.twoMatchWhen;
    return when === 'all' || (when === 'first') === (batch === 1) ? twoMatch ?? null : null;
  }

  /**
   * Find combo groups on a static board.
   * @param {number[]} sealedColumns columns whose runes can be dragged but
   * never dissolve (real-game special mode); sealed
   *   cells break runs and never join groups.
   * @param {number[][]|null} flags per-cell CELL_FLAGS bitmask grid; cells
   *   with NO_DISSOLVE behave like sealed cells. Composes with sealedColumns.
   * @param {Iterable<number>|null} twoMatch rune types that dissolve at a run of
   *   TWO instead of three (boss mechanic, `--2-match`). Everything else needs 3.
   * @param {Iterable<number>|null} noSolvableTypes rune types that never dissolve,
   *   even when aligned in a valid run.
   * @returns {Array<{type: number, cells: Array<[number, number]>}>}
   */
  static findComboGroups(board, sealedColumns = [], flags = null, twoMatch = null, noSolvableTypes = null) {
    // HOT PATH: called for every beam child and every cascade wave (millions
    // of times per solve). Internals use flat Uint8Arrays and bitmasks
    // instead of Sets/nested bool arrays/closures — the results (group
    // discovery order, cell order within groups) are bit-identical to the
    // original implementation (guarded by verify.js U1-U3/S/TM checks and a
    // fixed-board diff at the 2026-07-09 rewrite).
    const w = board.width, h = board.height, g = board.grid;
    let sealedMask = 0;
    for (const c of sealedColumns) sealedMask |= 1 << c;
    let twoMask = 0;
    if (twoMatch) for (const t of twoMatch) twoMask |= 1 << t;
    let noSolveMask = 0;
    if (noSolvableTypes) for (const t of noSolvableTypes) noSolveMask |= 1 << t;
    const n = w * h;
    // Module-level scratch reused across calls (this function never calls
    // itself and each JS isolate is single-threaded, so no reentrancy): GC
    // churn from per-call buffers was ~46% of solver CPU before this.
    if (comboBlocked.length < n) {
      comboBlocked = new Uint8Array(n); comboMarked = new Uint8Array(n); comboVisited = new Uint8Array(n);
    }
    const blocked = comboBlocked, marked = comboMarked, visited = comboVisited;
    blocked.fill(0, 0, n); marked.fill(0, 0, n); visited.fill(0, 0, n);
    for (let y = 0; y < h; y++) {
      const frow = flags === null ? null : flags[y];
      for (let x = 0; x < w; x++) {
        if (((sealedMask >>> x) & 1) === 1 || (frow !== null && (frow[x] & CELL_FLAGS.NO_DISSOLVE) !== 0)) {
          blocked[y * w + x] = 1;
        }
      }
    }

    // Row scan: mark maximal runs meeting the type's threshold (advance past
    // each run — no double count)
    for (let y = 0; y < h; y++) {
      const row = g[y], base = y * w;
      let x = 0;
      while (x < w) {
        const type = baseType(row[x]);
        if (type === -1 || type === FROZEN || ((noSolveMask >>> type) & 1) === 1 || blocked[base + x] === 1) { x++; continue; }
        let end = x + 1;
        while (end < w && blocked[base + end] === 0 && baseType(row[end]) === type) end++;
        if (end - x >= (((twoMask >>> type) & 1) === 1 ? 2 : 3)) {
          for (let i = x; i < end; i++) marked[base + i] = 1;
        }
        x = end;
      }
    }

    // Column scan
    for (let x = 0; x < w; x++) {
      if (((sealedMask >>> x) & 1) === 1) continue;
      let y = 0;
      while (y < h) {
        const type = baseType(g[y][x]);
        if (type === -1 || type === FROZEN || ((noSolveMask >>> type) & 1) === 1 || blocked[y * w + x] === 1) { y++; continue; }
        let end = y + 1;
        while (end < h && blocked[end * w + x] === 0 && baseType(g[end][x]) === type) end++;
        if (end - y >= (((twoMask >>> type) & 1) === 1 ? 2 : 3)) {
          for (let i = y; i < end; i++) marked[i * w + x] = 1;
        }
        y = end;
      }
    }

    // Flood fill (explicit stack) merging orthogonally-connected same-color
    // marked cells. Neighbor order (+x, -x, +y, -y) matches the original.
    const groups = [];
    const stack = comboStack;
    stack.length = 0;
    for (let y0 = 0; y0 < h; y0++) {
      for (let x0 = 0; x0 < w; x0++) {
        const i0 = y0 * w + x0;
        if (marked[i0] === 0 || visited[i0] === 1) continue;
        const type = baseType(g[y0][x0]);
        const cells = [];
        stack.length = 0;
        stack.push(i0);
        visited[i0] = 1;
        while (stack.length > 0) {
          const ci = stack.pop();
          const cx = ci % w, cy = (ci - cx) / w;
          cells.push([cx, cy]);
          if (cx + 1 < w && visited[ci + 1] === 0 && marked[ci + 1] === 1 && baseType(g[cy][cx + 1]) === type) {
            visited[ci + 1] = 1; stack.push(ci + 1);
          }
          if (cx - 1 >= 0 && visited[ci - 1] === 0 && marked[ci - 1] === 1 && baseType(g[cy][cx - 1]) === type) {
            visited[ci - 1] = 1; stack.push(ci - 1);
          }
          if (cy + 1 < h && visited[ci + w] === 0 && marked[ci + w] === 1 && baseType(g[cy + 1][cx]) === type) {
            visited[ci + w] = 1; stack.push(ci + w);
          }
          if (cy - 1 >= 0 && visited[ci - w] === 0 && marked[ci - w] === 1 && baseType(g[cy - 1][cx]) === type) {
            visited[ci - w] = 1; stack.push(ci - w);
          }
        }
        groups.push({type, cells});
      }
    }
    return groups;
  }

  /**
   * Clear matches, apply gravity, repeat until stable (spec §2 Step 4).
   * Mutates a clone; the input board is untouched.
   * @param {Iterable<number>|null} options.hazardPositions x*10+y packed
   *   positions that must NEVER appear in any dissolving group, in ANY
   * cascade wave — matched using NORMAL (unmodified) run rules, not
   *   a structural exclusion; see hazardViolated below.
   * @returns {{totalCombos, firstCombos, firstRunes, firstClearedByType, chains, groups, boardAfter, hazardViolated, shieldViolated, shieldRemaining, shieldTotal}}
   *   firstRunes = total orbs dissolved in the FIRST wave (some bosses, e.g.
   *   楊玉環 "NUM N", require clearing >= N runes in the first batch to deal
   *   damage — distinct from combo COUNT). firstClearedByType[t] = orbs of
   *   type t dissolved in the first wave (clear-all-of-type demands).
   *   hazardViolated = true if any wave's dissolve touched a hazardPositions
   *   cell — the caller must treat this board as an invalid/forbidden
   *   outcome, not merely a suboptimal one.
   *   shieldViolated = true if, for some type t, the board started with
   *   shieldTotal[t] > 0 and ended with shieldRemaining[t] === 0 across all
   * cascade waves — a shielded rune CAN dissolve normally, it's only
   *   forbidden to reduce a color's shield count to zero (User-stated: "if
   *   board has zero shield rune, the card cannot attack").
   *   reserveViolated = true if, for some type t in options.reserveTypes, its
   *   on-board count dropped below its OWN min-run threshold (2 for a
   *   twoMatch type, else 3) across all cascade waves combined — i.e. this
   *   wave didn't just clear some of type t, it left too few to ever form
   * another whole combo of it. Used by `--first-wave-have`: when a
   *   co-listed type can't be achieved this round (too few on the board),
   *   the achievable types must not be drained past their own combo floor,
   *   so a future spin can still form a fresh combo of them once the
   *   deficient type is replenished by skyfall.
   */
  static resolve(board, options = {}) {
    const sealedColumns = options.sealedColumns ?? [];
    const flags = options.flags ?? null;
    const twoMatch = options.twoMatch ?? null;
    const noSolvableTypes = options.noSolvableTypes ?? null;
    // Positional "never dissolve here" hazard cells (fixed 2026-07-10).
    // UNLIKE sealedColumns/CELL_FLAGS.NO_DISSOLVE, this is
    // NOT a structural match-finding exclusion: the User confirmed live that
    // the real game does NOT break a run at a hazard cell — a run of 4
    // touching one hazard cell dissolves ALL 4, hazard cell included, same
    // as normal match-3 rules. The old NO_DISSOLVE modeling was WRONG here:
    // it silently "trimmed" a 4-run to a 3-run excluding the hazard cell,
    // which the solver treated as a perfectly good, hazard-safe outcome —
    // while the real game actually sweeps the hazard cell into the SAME
    // dissolve. So matching runs NORMALLY (hazard cells fully eligible,
    // exactly like the real engine) and instead flagging the RESULT as
    // invalid whenever any group in ANY wave touches a hazard position is
    // the only model consistent with what was observed live.
    // Accepts EITHER a pre-packed Set (what DoraSolver/TargetPlanner hold
    // internally) OR a plain array of {x,y} (what autospin.js builds from
    // recognition and passes to both solver constructors AND direct
    // resolve() diagnostic calls) — normalize here so callers don't need to
    // track which form a given call site expects.
    const hazardPositions = options.hazardPositions
      ? (options.hazardPositions instanceof Set ? options.hazardPositions
        : new Set(options.hazardPositions.map(p => p.x * 10 + p.y)))
      : null;
    const work = board.clone();
    let totalCombos = 0, firstCombos = 0, firstAttrCombos = 0, firstRunes = 0, chains = 0;
    const firstClearedByType = Array(6).fill(0);
    // Work order 61: enhanced runes (ENHANCED_BASE + type) that dissolve in the FIRST batch, per colour. Only counted when
    // options.trackEnhanced is set (the enhanced demand is on): the plain search pays nothing for it.
    const trackEnhanced = options.trackEnhanced ?? false;
    const firstEnhancedByType = Array(6).fill(0);
    const allGroups = [];
    let hazardViolated = false;
    // Curse mechanic (corrected): a PER-RUNE "never dissolve" —
    // checked the same place/way as shield's decrement below (BEFORE the
    // cell is cleared to -1), since a cursed rune can travel through
    // gravity/cascades to a different cell than where it started.
    let curseViolated = false;
    // Shield mechanic (corrected): count per-type shielded
    // runes present at the start, decrement as they're actually swept into a
    // dissolving group (checked BEFORE the cell is cleared to -1, below).
    const shieldTotal = Array(6).fill(0);
    for (let y = 0; y < work.height; y++) {
      for (let x = 0; x < work.width; x++) {
        const v = work.get(x, y);
        if (isShielded(v)) shieldTotal[baseType(v)]++;
      }
    }
    const shieldRemaining = shieldTotal.slice();
    // Work order 74: the decision of the wave for the glass-shield (加護) runes (BoardSimulator.shieldRule, set by autospin.js from
    // --shield-rule; options.shieldRule overrides it). null = the old floor (a colour keeps >= 1 shielded rune). Counts of the
    // shielded runes that dissolve: in the first batch and in all batches.
    const shieldRule = options.shieldRule !== undefined ? options.shieldRule : BoardSimulator.shieldRule;
    let shieldFirstCleared = 0, shieldCleared = 0;
    // Reserve-floor types (--first-wave-have's partial-infeasibility
    // fallback): track total cleared per type across ALL waves (not just
    // wave 1 — a type drained via later cascades is just as unavailable next
    // round), compared against its own min-run threshold at the end.
    const reserveTypes = options.reserveTypes ?? null;
    const firstTwos = BoardSimulator.twosIn(1, twoMatch), laterTwos = BoardSimulator.twosIn(2, twoMatch);   // work order 168
    const twoMatchSet = firstTwos ? new Set(firstTwos) : null;   // (the reserve floor below is for the FIRST batch of the next turn)
    const minRunOf = t => twoMatchSet && twoMatchSet.has(t) ? 2 : 3;
    const reserveTotal = Array(6).fill(0);
    if (reserveTypes) {
      for (let y = 0; y < work.height; y++) {
        for (let x = 0; x < work.width; x++) {
          const bt = baseType(work.get(x, y));
          if (bt >= 0 && bt < FROZEN) reserveTotal[bt]++;
        }
      }
    }
    const totalClearedByType = Array(6).fill(0);

    while (true) {
      const groups = BoardSimulator.findComboGroups(work, sealedColumns, flags, chains === 0 ? firstTwos : laterTwos, noSolvableTypes);
      if (groups.length === 0) break;
      chains++;
      if (chains === 1) {
        firstCombos = groups.length;
        // Attribute combos = wave-1 groups of any NON-Heart type (首消N屬:
        // 屬性珠 are all runes except Heart; repeats of one attribute count).
        firstAttrCombos = groups.reduce((n, g) => n + (g.type !== 5 ? 1 : 0), 0);
        firstRunes = groups.reduce((s, g) => s + g.cells.length, 0);
        for (const g of groups) firstClearedByType[g.type] += g.cells.length;
        if (trackEnhanced) {
          for (const g of groups) for (const [x, y] of g.cells) if (isEnhanced(work.get(x, y))) firstEnhancedByType[g.type]++;
        }
      }
      totalCombos += groups.length;
      allGroups.push(...groups);
      for (const g of groups) totalClearedByType[g.type] += g.cells.length;

      if (hazardPositions && !hazardViolated) {
        outer: for (const g of groups) {
          for (const [x, y] of g.cells) {
            if (hazardPositions.has(x * 10 + y)) { hazardViolated = true; break outer; }
          }
        }
      }

      for (const g of groups) {
        for (const [x, y] of g.cells) {
          const v = work.get(x, y);
          if (isShielded(v)) { shieldRemaining[baseType(v)]--; shieldCleared++; if (chains === 1) shieldFirstCleared++; }
          if (isCursed(v)) curseViolated = true;
          work.set(x, y, -1);
        }
      }

      // Gravity: per column, compact non-empty cells to the bottom
      for (let x = 0; x < work.width; x++) {
        let writeY = work.height - 1;
        for (let y = work.height - 1; y >= 0; y--) {
          const v = work.get(x, y);
          if (v !== -1) {
            work.set(x, writeY, v);
            if (writeY !== y) work.set(x, y, -1);
            writeY--;
          }
        }
      }
    }

    const shieldTotalAll = shieldTotal.reduce((a, b) => a + b, 0);
    // clear_all is a DEMAND of the first batch (steered like clear-all, see DoraSolver.steerFor), not a violation: every beam state
    // before the last step would be -Infinity and the search would have no gradient. clear_none and keep N are violations.
    const shieldViolated = shieldRule
      ? (shieldRule.mode === 'clear_none' ? shieldCleared > 0
        : shieldRule.mode === 'keep' ? shieldTotalAll > 0 && shieldTotalAll - shieldCleared < shieldRule.keep
        : false)
      : shieldTotal.some((n, t) => n > 0 && shieldRemaining[t] < 1);
    const shieldFirstOk = shieldTotalAll === 0 || shieldFirstCleared === shieldTotalAll;
    const reserveViolated = reserveTypes
      ? [...reserveTypes].some(t => (reserveTotal[t] - totalClearedByType[t]) < minRunOf(t))
      : false;
    return {totalCombos, firstCombos, firstAttrCombos, firstRunes, firstClearedByType, firstEnhancedByType, totalClearedByType, chains, groups: allGroups, boardAfter: work, hazardViolated, shieldViolated, shieldRemaining, shieldTotal, shieldTotalAll, shieldCleared, shieldFirstCleared, shieldFirstOk, reserveViolated, curseViolated};
  }
}

/**
 * Work order 74: what the plan must do with the glass-shield (加護) runes of one wave. The state is ONE state; a shielded rune always dissolves
 * when it is matched in three, like any rune (user, 2026-12-12). Whether the plan SHOULD dissolve them comes from the enemy skill of the wave:
 *   {mode: 'clear_all'}          every shielded rune dissolves in the FIRST batch (a demand, steered like --clear-all);
 *   {mode: 'keep', keep: N}      shielded runes may dissolve but at least N must remain after the whole drag (keep_one = N 1);
 *   {mode: 'clear_none'}         no shielded rune is in any group of any batch.
 * null (no rule) is the old floor: every colour keeps at least one shielded rune. The rule is per RUNE (the shield travels with the rune,
 * board value SHIELD_BASE + type), so a shielded Dark and a plain Dark differ. It is a process-wide setting (autospin.js sets it before
 * any solver is built; parallel.js hands it to its workers); BoardSimulator.resolve(board, {shieldRule}) overrides it for one call.
 */
BoardSimulator.shieldRule = null;

/**
 * Work order 168 (2消): in which batches the colours of `twoMatch` clear at a run of TWO: 'all' (every batch: as before this order), 'first' (the first
 * batch only) or 'later' (every batch but the first). A process-wide setting as shieldRule: autospin.js sets it at each solve (--2-match-when), before any
 * solver is built, and parallel.js hands it to its workers. Whoever counts runs asks BoardSimulator.twosIn(batch, twoMatch), never `twoMatch` itself.
 */
BoardSimulator.twoMatchWhen = 'all';

/**
 * Work order 170 (--keep): the colours that may clear in NO batch of the move. A process-wide setting as the two above: autospin.js sets it at each solve, before any solver is built, and
 * parallel.js hands it to its workers. The simulator plays such a rune as every other one (in the game it clears when it stands in a line); each search asks keepOk or steerFor's `keepOk`,
 * and the counts of what is possible leave these colours out. `options.keepTypes` of a search overrides it (tests).
 */
BoardSimulator.keepTypes = [];

/**
 * Work order 170, part 2 (天降), two more settings of the process beside keepTypes. keepPrice: how many combos a plan may lose for a kept rune that surely stays (see planWorth; measured, the table is in the
 * report of the order). fallChances: how often each type falls in (Water, Fire, Wood, Light, Dark, Heart): all equal, because nobody knows it; a team can have a 天降 of its own (--fall-chances).
 */
BoardSimulator.keepPrice = 5;

/**
 * Work order 170 (--prefer, issue #158): the wish to clear many runes of some types: null, or {types, first} (first: only the first batch counts). A wish and no rule: no plan is refused for it. It steers a
 * search and ranks its plans while it is set: autospin.js plans without it first, so no wave loses its path to the wish. preferPrice: what one such rune is worth, in combos (measured: the report).
 */
BoardSimulator.prefer = null;
BoardSimulator.preferPrice = 1;
BoardSimulator.fallChances = [1, 1, 1, 1, 1, 1];

/**
 * Work order 179 (issue #183): the demands of an enemy's shield that this wave has beside the others (see demandsOk), or null. A process-wide setting as keepTypes: autospin.js sets it at each solve, parallel.js hands
 * it to its workers, each search asks demandsOk or steerFor's `demandsOk`, and `options.demands` of a search overrides it (tests). mostPrice: how many combos a plan may lose for a surely held `most` (planWorth;
 * measured: the table is in docs/game/enemy-skills.md).
 */
BoardSimulator.demands = null;
BoardSimulator.mostPrice = 20;

/** `clear_all`, `keep_one`, `keep:N`, `clear_none` -> the rule object, or null for an invalid text. */
function parseShieldRule(text) {
  if (text === 'clear_all') return {mode: 'clear_all'};
  if (text === 'clear_none') return {mode: 'clear_none'};
  if (text === 'keep_one') return {mode: 'keep', keep: 1};
  const m = /^keep:([1-9])$/.exec(text ?? '');
  return m ? {mode: 'keep', keep: Number(m[1])} : null;
}

/**
 * Beam-search solver ported from docs/autodora-algorithm-spec.md (DoraHeart V2),
 * adapted to this project: rune encoding 0=Water..5=Heart,
 * board grid[y][x] 6 wide x 5 high, 4-directional by default (8-dir is spec
 * default but diagonal drags are UNVERIFIED on the louisalflame simulator —
 * enable via moveMode: 8 only after a real-browser test).
 *
 * Spec-published constants used as-is: comboBonus x4 (spec §2 Step 5), final
 * tiebreak order weight desc -> combos desc -> path length asc (spec §2 Step 8),
 * no-immediate-backtrack rule (spec §1), defaults maxPath=30 / beamWidth=450
 * (spec §7). Constants in TUNABLE were NOT published (spec §9) — tune via A/B
 * on fixed boards, never by feel.
 */
class DoraSolver {
  constructor(board, options = {}) {
    this.board = board;
    this.beamWidth = options.beamWidth ?? 450;
    this.maxPath = options.maxPath ?? 30;
    this.moveMode = options.moveMode ?? 4;
    this.verbose = options.verbose ?? false;
    // Columns that cannot dissolve (draggable-through only); the beam search
    // then implicitly parks scarce runes there and pulls useful ones out.
    this.sealedColumns = options.sealedColumns ?? [];
    // Per-cell CELL_FLAGS bitmask grid (positional; composes with sealedColumns)
    this.flags = options.flags ?? null;
    // Cells whose FIRST-WAVE clearing is heavily rewarded (e.g. electric runes,
    // they interrupt drags and block attacking until dissolved). First
    // wave only — after gravity their coordinates no longer identify them.
    this.priorityCells = options.priorityCells ?? [];
    // Target for FIRST-wave combos (before cascades). When > 0 the beam is
    // steered toward it and the best solution reaching it is returned, even
    // if a higher-weight solution with fewer first-wave combos exists.
    this.minFirstCombos = options.minFirstCombos ?? 0;
    // When true the target is EXACT: solutions must have firstCombos === N
    // (overshoot is penalized in steering and disqualified), for combo-shield
    // style mechanics where extra combos are harmful.
    this.exactFirstCombos = options.exactFirstCombos ?? false;
    // Target for FIRST-wave ATTRIBUTE combos (首消N屬, boss "首批消除N組
    // 屬性符石"): wave-1 combo groups of any NON-Heart type. Repeats of one
    // attribute count (3 Light groups = 3); Heart groups are simply not
    // counted — they are neither forbidden nor rewarded by this target.
    // Optional target (same tier as minFirstCombos), steered the same way.
    this.minFirstAttrCombos = options.minFirstAttrCombos ?? 0;
    // When true firstAttrCombos must equal the target exactly — overshoot is
    // penalized in steering and disqualified (combo-shield style).
    this.exactFirstAttrCombos = options.exactFirstAttrCombos ?? false;
    // Minimum FIRST-WAVE RUNE count (orbs dissolved in wave 1). Some bosses
    // (楊玉環 "NUM N") require >= N runes cleared first batch to deal damage.
    // Steered like minFirstCombos; overshoot is fine (more runes = still ok).
    this.minFirstRunes = options.minFirstRunes ?? 0;
    // When true, firstRunes must equal the target exactly — overshoot is
    // penalized in steering and disqualified.
    this.exactFirstRunes = options.exactFirstRunes ?? false;
    // Work order 112 (issue #7): target for the TOTAL combos of the whole drag (every batch of the runes that are on the board; no skyfall,
    // see BoardSimulator). minTotalCombos N = at least N, with exactTotalCombos exactly N (overshoot by a cascade of the plan's own runes
    // is penalized in steering and disqualified). Steered like minFirstCombos: a reward per combo up to N, adjacent pairs as partial
    // progress while below N. 0 = off: every earlier call is unchanged.
    this.minTotalCombos = options.minTotalCombos ?? 0;
    this.exactTotalCombos = options.exactTotalCombos ?? false;
    // steerFirstCombos K: steer the beam toward K first-batch combos (reward per first-batch combo up to K, adjacent pairs while below K) WITHOUT
    // making K a demand. A plan with many groups in the first batch is the way to a high total (measured on the recorded 巴風特 boards: the total
    // target alone steers worse than this). Qualification stays with minTotalCombos. 0 = off.
    this.steerFirstCombos = options.steerFirstCombos ?? 0;
    // Optional start/end pinning (phone --start/--end). Coordinates are {x,y}
    // = {column, row}. startCells: the drag may only BEGIN from one of these
    // cells (default null = every pickable cell is seeded). endCells: the
    // held rune must OCCUPY ANY ONE of these cells at the END of the returned
    // path (default null = any) — a pure eligibility filter, not a bias, so
    // when multiple end cells are given the solver naturally picks whichever
    // qualifying one scores best under the SAME weight/steer scoring already
    // used for everything else (2026-07-10, User-requested: "multiple end
    // point to input and can end at any of it, outcome with best combo").
    // Both are orthogonal to every scoring/steering knob — they only restrict
    // which cells seed the beam and which states are eligible to be the final
    // answer, so they compose with sealedColumns/flags/first-wave targets/
    // priority cells unchanged. If no end cell is ever reached within maxPath
    // the solver returns the degenerate empty solution (moves=0), and the
    // caller aborts (phone: [TOS] ABORT=start-end). Accepts either
    // options.endCells (array) or the legacy options.endCell (single {x,y})
    // for backward compatibility.
    this.startCells = options.startCells ?? null;
    this.endCells = options.endCells ?? (options.endCell ? [options.endCell] : null);
    // Forbidden END positions (2026-07-12, User-stated new "briar" board
    // overlay): the held rune must NOT occupy any of these cells at the end
    // of the returned path. Positional (stays with the CELL, not the rune —
    // unlike shield/curse), and orthogonal to endCells: a cell may be both
    // allowed by endCells and separately forbidden here (avoidEndCells wins,
    // same as any other "forbidden" gate in this constructor). Touching or
    // dragging THROUGH a briar cell is fine (User-confirmed) — this only
    // restricts which states are ELIGIBLE as the final answer, exactly like
    // endCells, just inverted. Packed x*10+y Set, same convention as
    // hazardPositions.
    this.avoidEndCells = options.avoidEndCells
      ? new Set(options.avoidEndCells.map(p => p.x * 10 + p.y)) : null;
    // Fire-route trail length (see fireBlocked). 0 = off. When >0 the drag may
    // not re-enter any of the last `fireRoute` cells it left (self-avoiding
    // within a sliding window). Orthogonal to scoring; composes with everything.
    this.fireRoute = options.fireRoute ?? 0;
    // Touch-conversion card skill (2026-07-10, User-requested): the first
    // `convertCount` runes the finger TOUCHES while dragging (i.e. every
    // move's destination cell, in move order — NOT the start cell, which
    // holds the picked-up rune) turn into `convertType` as they're touched,
    // BEFORE the swap displaces them. The picked-up rune itself is never
    // converted (it's never the swap's "destination" side), so it always
    // rides unconverted to wherever the drag ends — matching the User's
    // worked example ("first picked rune is wood, first 5 touched become
    // water, the picked wood rune stays wood"). convertCount may be
    // Infinity (CLI "max"/"all") for the whole path. Implemented as a
    // stateful per-move effect (applyDragSwap below) rather than a post-hoc
    // position mask, so REVISITED cells are handled correctly for free: a
    // cell touched a 2nd time within the budget converts again (still ends
    // up convertType either way); count is by MOVE, not by distinct cell.
    // Orthogonal to scoring — bakes directly into the board every step sees,
    // so ordinary weight/combo steering already routes around it optimally
    // with no extra steering code needed. UNVERIFIED interaction: touching a
    // frozen/shielded/cursed rune strips its status (converts to a plain
    // convertType orb) — no live confirmation yet that this matches the
    // real game.
    this.convertType = options.convertType ?? null;
    this.convertCount = options.convertCount ?? 0;
    // Work order 173 (轉化): the first convertCount moves turn the entered rune into the type of the START rune (START_TYPE). Read by mayTurn, steerFor and roomOf.
    this._turns = this.convertType === START_TYPE && this.convertCount > 0;
    // Want-group target (2026-07-10, User-requested): an OPTIONAL steering
    // target (best-effort, NOT a mandatory demand like clearTypes — never
    // aborts, never gates bestHardOnly) for "somewhere across EVERY cascade
    // wave, a match group of EXACTLY `wantGroupSize` cells of type
    // `wantGroupType` dissolves". Unlike minFirstCombos (wave-1 only), this
    // checks `sim.groups` (BoardSimulator.resolve already returns every
    // wave's groups, not just wave 1) — no BoardSimulator change needed. No
    // dedicated constructive planner yet (User confirmed best-effort is
    // fine) — steered the same way as other optional targets: a flat reward
    // when met, plus pairPotential(board, [wantGroupType]) as a cheap
    // (imprecise — it rewards ANY adjacency of the type, not specifically
    // clustering toward exactly N) partial-progress nudge while unmet.
    this.wantGroupType = options.wantGroupType ?? null;
    this.wantGroupSize = options.wantGroupSize ?? 0;
    // Rune types that dissolve at a run of 2 instead of 3 (boss `--2-match`).
    // Threaded into every BoardSimulator.resolve so scoring/combos reflect it.
    this.twoMatch = options.twoMatch ?? null;
    // Rune types that never dissolve at all, even when aligned.
    this.noSolvableTypes = [...new Set(options.noSolvableTypes ?? [])];
    // Locked runes (千變靈狐 lock: each locked rune cleared costs 20% team attack): SOFT avoidance. Every rune of
    // these types cleared in ANY wave subtracts avoidClearPenalty from the weight (default 6 = more than the
    // 5 points a combo is worth, so a 3-rune group is never worth it). Not a hard ban: a plan may still clear one
    // when that is the only way to a required target. The caller reports sim.totalClearedByType.
    this.avoidClearTypes = [...new Set(options.avoidClearTypes ?? [])];
    this.avoidClearPenalty = options.avoidClearPenalty ?? 6;
    // Rune types forbidden from dissolving in the FIRST wave. They may still
    // dissolve after gravity/cascades; only the opening dissolve is blocked.
    this.firstWaveNoTypes = [...new Set(options.firstWaveNoTypes ?? [])];
    // Work order 170 (--keep): rune types that may clear in NO batch: a mandatory demand of the whole move (steered, and a state that breaks it is never an answer).
    this.keepTypes = options.keepTypes ?? BoardSimulator.keepTypes;
    this._noProgress = [...this.noSolvableTypes, ...this.keepTypes];   // two of them side by side are no progress toward a combo (pairPotential)
    // Part 2 of it (天降): the plans are ranked by their worth (planWorth) with fallSign as the risk, and the last choice is made with played falls (leastRisk). null: no kept type, nothing of this.
    this._keptLines = this.keepTypes.length > 0 ? keptLines(board, this.keepTypes, this) : null;
    // Work order 179: the demands of an enemy's shield (steered, and a state that breaks one is never an answer). With `runes` or `most` a plan has a worth, and that ranks the plans in both orders; the last choice
    // beside `most` is made with played falls, as beside --keep.
    this.demands = options.demands !== undefined ? options.demands : BoardSimulator.demands;
    this._most = fallLimit(this.demands);
    this._openLines = this._most > 0 ? openLines(board, this) : null;
    this._valued = this.demands !== null && !!(this.demands.runes || this._most > 0);
    this._falls = this._keptLines !== null || this._most > 0;
    // Work order 170 (--prefer): the wish of this search, or null.
    this.prefer = options.prefer !== undefined ? options.prefer : BoardSimulator.prefer;
    // Rune types that must EACH clear at least one rune in the FIRST wave
    // (`--first-wave-have`) — mirror image of firstWaveNoTypes. Callers
    // (autospin.js) are expected to have already dropped any type that's
    // provably infeasible this round (too few on the board), same pattern as
    // clearTypes' CLEAR_ALL_INFEASIBLE prompt.
    this.firstWaveHaveTypes = [...new Set(options.firstWaveHaveTypes ?? [])];
    // Work order 61: colours that must each clear at least one ENHANCED rune (ENHANCED_BASE + type on the board) in the first
    // wave (`--first-wave-have-enhanced`, enemy skill 3233). Steered and qualified like firstWaveHaveTypes. The board must carry
    // the enhanced identity of its runes; a colour with no enhanced rune on the board can never be met (the caller says so).
    this.firstWaveHaveEnhancedTypes = [...new Set(options.firstWaveHaveEnhancedTypes ?? [])];
    // Types that must not be drained below their own min-run threshold
    // across ANY wave (partial-infeasibility fallback: when a sibling
    // --first-wave-have type can't be achieved this round, the achievable
    // ones must keep enough on the board for a future combo, not just be
    // freely consumed). Threaded straight into BoardSimulator.resolve.
    this.reserveTypes = [...new Set(options.reserveTypes ?? [])];
    // POSITIONAL cells that must never dissolve, in ANY wave (fixed
    // 2026-07-10) — see BoardSimulator.resolve's hazardPositions doc.
    // UNLIKE sealedColumns/flags, this does NOT exclude the cell from
    // matching; a violating board is simply forbidden as a final answer
    // (calculateWeight forces weight=-Infinity and solve() never lets it
    // become best/bestQualified/bestHardOnly — see qualifies() below).
    this.hazardPositions = options.hazardPositions
      ? new Set(options.hazardPositions.map(p => p.x * 10 + p.y)) : null;
    // Parallel-driver hooks (phone/parallel.js; browser-pure, both inert by
    // default). emitFrontier: run only maxPath steps, then return the live
    // beam as plain serializable states plus best/bestQualified found so far
    // — instead of a single pick. seedBeam: resume a search from such states
    // (the normal per-cell seeding is skipped; the constructor board must
    // still be the ORIGINAL board so clearTypeTotals stay correct). Running
    // prefix (emitFrontier) then resume (seedBeam) with the same beamWidth
    // and split maxPath reproduces a direct solve EXACTLY (verify.js PW).
    this.seedBeam = options.seedBeam ?? null;
    this.emitFrontier = options.emitFrontier ?? false;
    // Work order 59: search budget and plan ranking for the escalation ladder in phone/autospin.js.
    // maxStates: stop expanding when this many child states were scored (a count of work, same on every machine);
    // deadline: Date.now() value after which no further step starts (second guard, not used by tests).
    // rankCombosFirst: among states that qualify, prefer more total combos, then a shorter route, then weight
    // (default: weight, then combos, then a shorter route, which is the order of every earlier run).
    this.maxStates = options.maxStates ?? Infinity;
    this.deadline = options.deadline ?? Infinity;
    this.rankCombosFirst = options.rankCombosFirst ?? false;
    this.stats = {states: 0, stopped: null};
    // First-wave CLEAR-ALL demand (boss "首批消除所有X符石"): every rune of
    // each listed type must dissolve in the FIRST wave. Required count per
    // type = its total count on the input board (drags conserve runes), so
    // this is STRICT about sealed columns / NO_DISSOLVE cells: runes there
    // cannot dissolve, hence the solver must drag required runes OUT of them
    // (steered via the trapped-rune penalty), and parking a required rune
    // INTO one can never satisfy the demand. Composes with every other knob;
    // e.g. clearTypes: [5] = all Hearts, [5, 0] = all Hearts and all Waters.
    this.clearTypes = [...new Set(options.clearTypes ?? [])];
    // Work order 173: the types whose runes no turning move may take away: a kept rune stays on the board as what it is, and a rune that must clear clears as what it is. Both are the word of the owner about the
    // runes that he sees before the move. A start rune of the same type changes nothing of them.
    this._stay = this._turns ? [...this.keepTypes, ...this.clearTypes] : [];
    this.clearTypeTotals = Array(6).fill(0);
    if (this.clearTypes.length > 0) {
      for (let y = 0; y < board.height; y++) {
        for (let x = 0; x < board.width; x++) {
          const v = board.get(x, y);
          // Shielded runes ARE owed here (baseType) — they dissolve normally
          // only true FROZEN runes never dissolve and stay un-owed.
          const bt = baseType(v);
          if (bt >= 0 && bt < FROZEN) this.clearTypeTotals[bt]++;
        }
      }
    }
    // Work order 74: shield rule clear_all = every shielded rune dissolves in the first batch. A demand like clearTypes (steered by
    // pairs of the shielded colours, qualified by steerFor's clearAllOk). The colours are those of the shielded runes on the input board.
    const shieldRule = options.shieldRule !== undefined ? options.shieldRule : BoardSimulator.shieldRule;
    this.shieldClearAll = false;
    this.shieldTypes = [];
    if (shieldRule && shieldRule.mode === 'clear_all') {
      const types = new Set();
      for (let y = 0; y < board.height; y++) for (let x = 0; x < board.width; x++) { const v = board.get(x, y); if (isShielded(v)) types.add(baseType(v)); }
      this.shieldTypes = [...types];
      this.shieldClearAll = types.size > 0;
    }
    // TUNABLE (spec §9: exact values unpublished). colorWeights indexed by
    // PROJECT encoding: [Water, Fire, Wood, Light, Dark, Heart].
    this.tunable = Object.assign({
      colorWeights: [1, 1, 1, 1, 1, 1],
      comboBonus: 4,      // spec-published
      bigGroupBonus: 1,   // per orb beyond 3 in a combo group
      chainBonus: 2,      // per cascade wave beyond the first
      firstComboSteer: 8, // beam-steering bonus per first-wave combo up to minFirstCombos
      pairSteer: 0.5,     // partial-progress bonus per adjacent same-color pair
                          // (only while below the minFirstCombos target)
      priorityClearBonus: 25, // per priorityCell cleared in the first wave —
                          // dominates ordinary combo trade-offs ("highest priority")
      turnRoomSteer: 15,   // work order 173: per combo that the type counts of the board allow (roomOf): the turned runes decide them, and only they do
    }, options.tunable || {});
    // Precomputed once for the per-child steering helpers (pairPotential /
    // trappedRequiredCount run on every beam expansion): flat grid marking
    // cells that can never dissolve (sealed column or NO_DISSOLVE flag).
    this._nd = new Uint8Array(board.width * board.height);
    for (let y = 0; y < board.height; y++) {
      for (let x = 0; x < board.width; x++) {
        if (this.sealedColumns.includes(x)
            || (this.flags !== null && (this.flags[y][x] & CELL_FLAGS.NO_DISSOLVE) !== 0)) {
          this._nd[y * board.width + x] = 1;
        }
      }
    }
  }

  static get DIRS8() {
    return [
      {dx: 0, dy: -1, name: 'up'},
      {dx: 1, dy: -1, name: 'up-right'},
      {dx: 1, dy: 0, name: 'right'},
      {dx: 1, dy: 1, name: 'down-right'},
      {dx: 0, dy: 1, name: 'down'},
      {dx: -1, dy: 1, name: 'down-left'},
      {dx: -1, dy: 0, name: 'left'},
      {dx: -1, dy: -1, name: 'up-left'},
    ];
  }

  get dirs() {
    const all = DoraSolver.DIRS8;
    return this.moveMode === 8 ? all : all.filter(d => d.dx === 0 || d.dy === 0);
  }

  /**
   * Partial progress toward first-wave groups: adjacent same-color pairs in
   * the dissolvable area. Lets the beam see "almost-groups" as progress so
   * setup-heavy paths survive pruning (only used below the first-combo target).
   * @param {number[]|null} types restrict to these rune types (clearTypes
   *   steering); null = all types.
   */
  pairPotential(board, types = null) {
    const w = board.width, h = board.height, g = board.grid, nd = this._nd;
    let pairs = 0;
    for (let y = 0; y < h; y++) {
      const row = g[y], base = y * w;
      for (let x = 0; x < w; x++) {
        if (nd[base + x] === 1) continue;
        const t = baseType(row[x]);
        if (t === -1 || t === FROZEN) continue; // frozen pairs can never become a group
        if (this._noProgress.includes(t)) continue;
        if (types !== null && !types.includes(t)) continue;
        if (x + 1 < w && nd[base + x + 1] === 0 && baseType(row[x + 1]) === t) pairs++;
        if (y + 1 < h && nd[base + w + x] === 0 && baseType(g[y + 1][x]) === t) pairs++;
      }
    }
    return pairs;
  }

  /**
   * Work order 173 (轉化): may move number MOVE of a route enter a cell with the flags FLAG and the rune ENTERED, with the start rune HELD in the finger? Always when nothing turns any more. While the moves turn the
   * entered rune: not a cell with NO_TURN (nobody knows what turns there), and not a rune of a type that has to stay what it is (`_stay`), unless the start rune has this type.
   */
  mayTurn(move, held, entered, flag) {
    if (!this._turns || move > this.convertCount) return true;
    return (flag & CELL_FLAGS.NO_TURN) === 0 && (!this._stay.includes(baseType(entered)) || baseType(entered) === baseType(held));
  }

  /** Work order 173: the combos that the type counts of BOARD allow in the whole move (3 runes of a type for one, 2 with 2消), without the types that clear in no batch. Turned runes change it, a swap does not. */
  roomOf(board) {
    const counts = [0, 0, 0, 0, 0, 0, 0];
    for (const row of board.grid) for (const v of row) if (v >= 0) counts[baseType(v)]++;
    let room = 0;
    for (let t = 0; t < 6; t++) if (!this._noProgress.includes(t)) room += Math.floor(counts[t] / (this.twoMatch !== null && this.twoMatch.includes(t) ? 2 : 3));
    return room;
  }

  /**
   * Adjacent same-colour pairs in the dissolvable area of the listed colours in which at least one rune is enhanced
   * (partial progress of the enhanced first-wave demand).
   */
  enhancedPairPotential(board, types) {
    const w = board.width, h = board.height, g = board.grid, nd = this._nd;
    let pairs = 0;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (nd[y * w + x] === 1) continue;
        const v = g[y][x], t = baseType(v);
        if (t === -1 || t === FROZEN || !types.includes(t)) continue;
        if (x + 1 < w && nd[y * w + x + 1] === 0 && baseType(g[y][x + 1]) === t && (isEnhanced(v) || isEnhanced(g[y][x + 1]))) pairs++;
        if (y + 1 < h && nd[(y + 1) * w + x] === 0 && baseType(g[y + 1][x]) === t && (isEnhanced(v) || isEnhanced(g[y + 1][x]))) pairs++;
      }
    }
    return pairs;
  }

  /**
   * clearTypes runes currently sitting in undissolvable cells (sealed columns
   * / NO_DISSOLVE). Each one provably blocks the clear-all demand until it is
   * dragged out, so steering penalizes them — a dense gradient toward
   * extracting required runes from thorn-fenced columns.
   */
  trappedRequiredCount(board) {
    const w = board.width, nd = this._nd;
    let n = 0;
    for (let y = 0; y < board.height; y++) {
      const row = board.grid[y], base = y * w;
      for (let x = 0; x < w; x++) {
        if (nd[base + x] === 1 && this.clearTypes.includes(baseType(row[x]))) n++;
      }
    }
    return n;
  }

  /**
   * Spec §2 Step 5 (calculateWeight), on the fully-resolved cascade result.
   */
  calculateWeight(board) {
    const sim = BoardSimulator.resolve(board, {sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch, noSolvableTypes: this.noSolvableTypes, hazardPositions: this.hazardPositions, reserveTypes: this.reserveTypes.length > 0 ? this.reserveTypes : null, trackEnhanced: this.firstWaveHaveEnhancedTypes.length > 0});
    // A hazard violation is not merely suboptimal — it's forbidden.
    // -Infinity keeps it out of the beam naturally (never wins a searchScore
    // comparison) AND out of best/bestQualified/bestHardOnly (see solve()'s
    // explicit `!sim.hazardViolated` gate below — weight alone isn't enough
    // if EVERY reachable state happens to violate it).
    // Same treatment for a shield violation: reducing a color's
    // shielded-rune count to zero is forbidden, not merely suboptimal.
    // Same again for a reserve violation: draining a --first-wave-have
    // sibling type below its own combo floor is forbidden, not suboptimal.
    // Same again for a curse violation: a cursed rune dissolving,
    // in ANY wave, is forbidden, not suboptimal.
    if (sim.hazardViolated || sim.shieldViolated || sim.reserveViolated || sim.curseViolated) return {weight: -Infinity, sim};
    const t = this.tunable;
    let weight = 0;
    for (const g of sim.groups) {
      weight += t.colorWeights[g.type] ?? 1;
      weight += Math.max(0, g.cells.length - 3) * t.bigGroupBonus;
    }
    weight += sim.totalCombos * t.comboBonus;
    weight += Math.max(0, sim.chains - 1) * t.chainBonus;
    const locked = this.avoidClearTypes.reduce((n, at) => n + sim.totalClearedByType[at], 0);
    weight -= locked * this.avoidClearPenalty;
    if (this.priorityCells.length > 0) {
      const firstWave = new Set();
      for (const g of sim.groups.slice(0, sim.firstCombos)) {
        for (const [x, y] of g.cells) firstWave.add(x * 10 + y);
      }
      for (const pc of this.priorityCells) {
        if (firstWave.has(pc.x * 10 + pc.y)) weight += t.priorityClearBonus;
      }
    }
    if (this._keptLines === null && this.prefer === null && this.avoidClearTypes.length === 0 && !this._valued) return {weight, sim};
    // Work order 170: beside --keep and --prefer a plan has a worth (planWorth). A wished rune counts in the weight as well: there a combo is worth 5 points. (Issue #96: and beside --avoid-clear.)
    const wished = wishedOf(sim, this.prefer);
    weight += wished * BoardSimulator.preferPrice * (t.comboBonus + 1);
    const over = this._most > 0 ? sim.totalCombos > this._most ? 1 : overSign(sim.boardAfter, this._openLines, this._most - sim.totalCombos) : 0;   // work order 179
    return {weight, sim, locked, worth: planWorth(combosFor(sim, this.prefer), this._keptLines === null ? 0 : fallSign(sim.boardAfter, this._keptLines), wished, locked, over, needsLater(sim, this.demands))};
  }

  /**
   * Work order 170, part 2 (天降): the last choice among the best plans CHILDREN of a search beside --keep: the falls are played for each of them, and the plan that is worth the most is taken (then the
   * shorter route, then the first one).
   */
  leastRisk(children) {
    let best = null;
    for (const child of children.sort((a, b) => b.worth - a.worth || a.moves.length - b.moves.length).slice(0, POOL)) {
      const played = playFalls(child.board, this.keepTypes, {falls: SEARCH_FALLS, sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch, noSolvableTypes: this.noSolvableTypes, most: this._most});
      const worth = planWorth(this.prefer !== null && this.prefer.first ? child.firstCombos : child.comboCount, 1 - played.stay / played.falls, child.wished, child.locked, this._most > 0 ? 1 - played.holds / played.falls : 0, child.later);
      if (best === null || worth > best.worth || (worth === best.worth && child.moves.length < best.moves.length)) best = {...child, worth};
    }
    return best;
  }

  /**
   * Steering + soft-qualification for one already-resolved candidate board
   * (extracted 2026-07-10, from solve's beam-expansion loop as a
   * PURE mechanical move — same formulas, same `this.` field reads, zero
   * behavior change; verify.js's full suite re-passing after the extraction
   * is the proof). Exists as its own method so RearrangeSolver (a permutation
   * search, not a drag-path search) can construct a plain DoraSolver purely
   * as a SCORING ENGINE — `new DoraSolver(board, options).steerFor(candidate,
   * sim)` — and get byte-identical demand semantics (minFirstCombos,
   * minFirstAttrCombos, wantGroup, minFirstRunes, clearTypes,
   * firstWaveNoTypes, firstWaveHaveTypes) without duplicating this logic.
   * @param {Board} board candidate board (post-move/post-swap)
   * @param {object} sim BoardSimulator.resolve(board) result — caller
   *   already has this from calculateWeight(board)
   * @returns {{steer, clearAllOk, firstWaveNoOk, wantGroupOk, keepOk, demandsOk, firstWaveHaveOk,
   *   hazardOk, shieldOk, reserveOk, curseOk, comboCount, firstCombos,
   *   firstAttrCombos, firstRunes, firstClearedByType, chains}}
   */
  steerFor(board, sim) {
    // Steer the beam toward the first-combo target (no effect when 0);
    // below the target, adjacent pairs count as partial progress
    let steer = this._turns ? this.roomOf(board) * this.tunable.turnRoomSteer : 0;
    if (this.minFirstCombos > 0) {
      steer += Math.min(sim.firstCombos, this.minFirstCombos) * this.tunable.firstComboSteer;
      if (this.exactFirstCombos) {
        steer -= Math.max(0, sim.firstCombos - this.minFirstCombos) * this.tunable.firstComboSteer;
      }
      if (sim.firstCombos < this.minFirstCombos) {
        steer += this.pairPotential(board) * this.tunable.pairSteer;
      }
    }
    if (this.steerFirstCombos > 0) {
      steer += Math.min(sim.firstCombos, this.steerFirstCombos) * this.tunable.firstComboSteer;
      if (sim.firstCombos < this.steerFirstCombos) steer += this.pairPotential(board) * this.tunable.pairSteer;
    }
    // Work order 112: steer toward the TOTAL-combo target (all batches of the drag). Same shape as the first-combo target above.
    if (this.minTotalCombos > 0) {
      steer += Math.min(sim.totalCombos, this.minTotalCombos) * this.tunable.firstComboSteer;
      if (this.exactTotalCombos) {
        steer -= Math.max(0, sim.totalCombos - this.minTotalCombos) * this.tunable.firstComboSteer;
      }
      if (sim.totalCombos < this.minTotalCombos) {
        steer += this.pairPotential(board) * this.tunable.pairSteer;
      }
    }
    // Steer toward the first-wave ATTRIBUTE-combo target (首消N屬):
    // identical shape to minFirstCombos, but only non-Heart groups
    // count and partial progress only looks at non-Heart pairs.
    if (this.minFirstAttrCombos > 0) {
      steer += Math.min(sim.firstAttrCombos, this.minFirstAttrCombos) * this.tunable.firstComboSteer;
      if (this.exactFirstAttrCombos) {
        steer -= Math.max(0, sim.firstAttrCombos - this.minFirstAttrCombos) * this.tunable.firstComboSteer;
      }
      if (sim.firstAttrCombos < this.minFirstAttrCombos) {
        steer += this.pairPotential(board, ATTR_TYPES) * this.tunable.pairSteer;
      }
    }
    // Steer toward the want-group target: a match group of EXACTLY
    // wantGroupSize cells of wantGroupType, dissolving in ANY wave
    // (checked against sim.groups, which already spans every
    // cascade wave — no wave-1 restriction like the targets above).
    // Best-effort: a flat reward when met, else a cheap adjacency
    // nudge (not size-aware — pairPotential doesn't know "exactly
    // N", just "more same-color adjacency of this type").
    let wantGroupOk = this.wantGroupType === null;
    if (this.wantGroupType !== null) {
      wantGroupOk = sim.groups.some(g => g.type === this.wantGroupType && g.cells.length === this.wantGroupSize);
      if (wantGroupOk) {
        steer += this.tunable.firstComboSteer;
      } else {
        steer += this.pairPotential(board, [this.wantGroupType]) * this.tunable.pairSteer;
      }
    }
    // Steer toward a first-wave RUNE-count target (楊玉環 NUM). Reward
    // runes up to the target; below it, pairs are partial progress.
    // In exact mode overshoot is penalized just as hard as shortfall.
    if (this.minFirstRunes > 0) {
      steer += Math.min(sim.firstRunes, this.minFirstRunes) * this.tunable.firstComboSteer;
      if (this.exactFirstRunes) {
        steer -= Math.max(0, sim.firstRunes - this.minFirstRunes) * this.tunable.firstComboSteer;
      }
      if (sim.firstRunes < this.minFirstRunes) {
        steer += this.pairPotential(board) * this.tunable.pairSteer;
      }
    }
    // Steer toward the clear-all demand: reward each required-type rune
    // dissolved in wave 1, penalize required runes still trapped in
    // undissolvable cells (must be dragged out first), and count
    // required-color adjacent pairs as partial progress while unmet.
    let clearAllOk = true;
    if (this.clearTypes.length > 0) {
      let cleared = 0;
      for (const t of this.clearTypes) {
        cleared += sim.firstClearedByType[t];
        if (sim.firstClearedByType[t] < (this._turns ? runesOf(board, t) : this.clearTypeTotals[t])) clearAllOk = false;   // (work order 173: with turned runes, every one that is of the type when the finger lifts)
      }
      steer += cleared * this.tunable.firstComboSteer;
      steer -= this.trappedRequiredCount(board) * this.tunable.firstComboSteer;
      if (!clearAllOk) {
        steer += this.pairPotential(board, this.clearTypes) * this.tunable.pairSteer;
      }
    }
    // Work order 74: the shield rule clear_all, a per-rune demand: every shielded rune dissolves in the first batch.
    if (this.shieldClearAll) {
      steer += sim.shieldFirstCleared * this.tunable.firstComboSteer;
      if (!sim.shieldFirstOk) {
        clearAllOk = false;
        steer += this.pairPotential(board, this.shieldTypes) * this.tunable.pairSteer;
      }
    }
    const firstWaveNoClear = this.firstWaveNoTypes.reduce((n, t) => n + sim.firstClearedByType[t], 0);
    const firstWaveNoOk = firstWaveNoClear === 0;
    if (this.firstWaveNoTypes.length > 0) {
      steer -= firstWaveNoClear * this.tunable.firstComboSteer * 2;
    }
    // Work order 170 (--keep): the same for the whole move. Each kept rune that clears, in whichever batch, costs more than the combo that it is part of brings.
    const keepOkLocal = keepOk(sim, this.keepTypes);
    if (!keepOkLocal) steer -= this.keepTypes.reduce((n, t) => n + sim.totalClearedByType[t], 0) * this.tunable.firstComboSteer * 2;
    // Work order 179: the demands of an enemy's shield.
    if (this.demands !== null) steer += this.steerForDemands(board, sim);
    // Work order 170 (--prefer): the runes that clear are in the weight; here the way to them.
    if (this.prefer !== null) steer += this.pairPotential(board, this.prefer.types) * WISH_PAIRS;
    // Steer toward the --first-wave-have demand: reward each listed
    // type's FIRST rune cleared in wave 1 (only the first — once a
    // type is satisfied, more of it is no better for THIS demand),
    // and count adjacent pairs of still-unsatisfied types as partial
    // progress, same shape as clearAllOk's steering above.
    let haveCount = 0;
    for (const t of this.firstWaveHaveTypes) {
      if (sim.firstClearedByType[t] > 0) { haveCount++; steer += this.tunable.firstComboSteer; }
    }
    const firstWaveHaveOkLocal = haveCount === this.firstWaveHaveTypes.length;
    if (this.firstWaveHaveTypes.length > 0 && !firstWaveHaveOkLocal) {
      const unmet = this.firstWaveHaveTypes.filter(t => sim.firstClearedByType[t] === 0);
      steer += this.pairPotential(board, unmet) * this.tunable.pairSteer;
    }
    // Work order 61: the same for the ENHANCED runes of the listed colours (first wave). Partial progress: adjacent pairs of the
    // colour in which one rune is enhanced.
    let firstWaveHaveEnhancedOkLocal = true;
    if (this.firstWaveHaveEnhancedTypes.length > 0) {
      let have = 0;
      for (const t of this.firstWaveHaveEnhancedTypes) {
        if (sim.firstEnhancedByType[t] > 0) { have++; steer += this.tunable.firstComboSteer; }
      }
      firstWaveHaveEnhancedOkLocal = have === this.firstWaveHaveEnhancedTypes.length;
      if (!firstWaveHaveEnhancedOkLocal) {
        const unmet = this.firstWaveHaveEnhancedTypes.filter(t => sim.firstEnhancedByType[t] === 0);
        steer += this.enhancedPairPotential(board, unmet) * this.tunable.pairSteer * 2;
      }
    }
    return {
      steer, clearAllOk, firstWaveNoOk, wantGroupOk, keepOk: keepOkLocal, demandsOk: demandsOk(sim, this.demands),
      firstWaveHaveOk: firstWaveHaveOkLocal,
      firstWaveHaveEnhancedOk: firstWaveHaveEnhancedOkLocal,
      hazardOk: !sim.hazardViolated,
      shieldOk: !sim.shieldViolated,
      reserveOk: !sim.reserveViolated,
      curseOk: !sim.curseViolated,
      comboCount: sim.totalCombos, firstCombos: sim.firstCombos,
      firstAttrCombos: sim.firstAttrCombos,
      firstRunes: sim.firstRunes, firstClearedByType: sim.firstClearedByType,
      firstEnhancedByType: sim.firstEnhancedByType,
      chains: sim.chains,
    };
  }

  /**
   * Work order 179: the way to the demands of an enemy's shield. `runes`: each rune of the type up to the number, and one of the first batch counts more. `equal`: each group that is missing or too many, against the
   * number of groups that the first batch comes nearest to. `most`: each combo above the number, as an exact total does it.
   */
  steerForDemands(board, sim) {
    const {runes, equal, most} = this.demands, {firstComboSteer, pairSteer} = this.tunable;
    let steer = 0;
    if (runes) {
      const all = Math.min(runes.least, typedRunes(sim, runes)), first = Math.min(all, sim.firstClearedByType[runes.type]);
      steer += (first + (all - first) * LATER_RUNE) * firstComboSteer;
      if (first < runes.least) steer += this.pairPotential(board, [runes.type]) * pairSteer;
    }
    if (equal) {
      const n = groupsEach(sim, equal), off = level => n.reduce((sum, k) => sum + Math.abs(k - level), 0);
      let level = 1;
      for (let l = 2; l <= Math.max(...n); l++) if (off(l) <= off(level)) level = l;
      steer -= off(level) * firstComboSteer;
      const few = equal.filter((_, i) => n[i] < level);
      if (few.length > 0) steer += this.pairPotential(board, few) * pairSteer;
    }
    if (most) steer -= Math.max(0, countedCombos(sim, most) - most.combos) * firstComboSteer;
    return steer;
  }

  /**
   * Beam search: seed every cell -> expand (no immediate backtrack) -> score
   * -> sort -> prune to beamWidth -> repeat maxPath times (spec §2 Steps 1-7).
   * @returns best solution, interface-compatible with content.js consumers:
   *   {startX, startY, path, moves, score, comboCount, firstCombos, chains, board}
   */
  solve() {
    const f = (x, y) => this.flags === null ? 0 : this.flags[y][x];
    const startSet = this.startCells ? new Set(this.startCells.map(c => c.x + ',' + c.y)) : null;
    let beam = [];
    if (this.seedBeam) {
      // Resume from serialized frontier states (see constructor note). Fields
      // are exactly what expansion reads: board/x/y/start/path/moves/prevDir.
      for (const s of this.seedBeam) {
        const b = new Board(this.board.width, this.board.height);
        b.fromArray(s.grid);
        beam.push({
          board: b, x: s.x, y: s.y, startX: s.startX, startY: s.startY,
          path: s.path.map(p => ({x: p.x, y: p.y})), moves: [...s.moves],
          prevDir: s.prevDir ? {dx: s.prevDir.dx, dy: s.prevDir.dy, name: s.prevDir.name} : null,
          weight: -Infinity,
        });
      }
    } else {
      for (let y = 0; y < this.board.height; y++) {
        for (let x = 0; x < this.board.width; x++) {
          if (f(x, y) & (CELL_FLAGS.NO_PICKUP | CELL_FLAGS.TOUCH_ENDS)) continue;   // a touch on a TOUCH_ENDS cell ends the move before it begins
          if (this._turns && (f(x, y) & CELL_FLAGS.NO_TURN)) continue;   // work order 173: the type of the start rune decides everything, so it is a plain rune
          if (startSet && !startSet.has(x + ',' + y)) continue;
          beam.push({
            board: this.board, x, y, startX: x, startY: y,
            path: [{x, y}], moves: [], prevDir: null, weight: -Infinity,
          });
        }
      }
    }

    let best = null, bestQualified = null, bestHardOnly = null;
    const better = (a, b) => {
      if (b === null) return true;
      // Work order 170: beside --keep the worth decides in both orders. A wish alone (--prefer) is in the weight already; in the order of the combos the worth stands in their place.
      const byWorth = this._keptLines !== null || this._valued || (this.rankCombosFirst && a.worth !== undefined);
      if (byWorth && a.worth !== b.worth) return a.worth > b.worth;
      if (this.rankCombosFirst) {
        if (!byWorth && a.comboCount !== b.comboCount) return a.comboCount > b.comboCount;
        if (this._turns && a.firstCombos !== b.firstCombos) return a.firstCombos > b.firstCombos;   // (work order 173: as the combo policy ranks its steps. The route is longer then)
        if (a.moves.length !== b.moves.length) return a.moves.length < b.moves.length;
        return a.weight > b.weight;
      }
      if (a.weight !== b.weight) return a.weight > b.weight;
      if (a.comboCount !== b.comboCount) return a.comboCount > b.comboCount;
      return a.moves.length < b.moves.length;
    };

    // Weight, steering, and qualification are functions of the child BOARD
    // alone (never the path or held cell), and ~40% of expansions revisit a
    // board already scored (measured on a live clear-all run) — cache the
    // whole score bundle by grid key across steps. Bounded: wiped when huge
    // (only near-limitless sequential runs ever hit the cap).
    const scoreCache = new Map();

    // Work order 170, part 2: the best plans so far beside --keep, one for each board that a drag leaves, for the last choice (leastRisk).
    let pool = new Map(), poolFloor = -Infinity;
    const keepPlan = (key, child) => {
      if (child.worth <= poolFloor || pool.get(key)?.moves.length <= child.moves.length) return;
      pool.set(key, child);
      if (pool.size < POOL * 8) return;
      pool = new Map([...pool].sort(([, a], [, b]) => b.worth - a.worth || a.moves.length - b.moves.length).slice(0, POOL * 2));
      poolFloor = [...pool.values()].at(-1).worth;
    };

    for (let step = 0; step < this.maxPath; step++) {
      // Work order 59: budget guards, checked between steps only (a step is never cut in the middle).
      if (this.stats.states >= this.maxStates) { this.stats.stopped = 'states'; break; }
      if (this.deadline !== Infinity && Date.now() > this.deadline) { this.stats.stopped = 'time'; break; }
      const children = [];
      // Dedup BEFORE scoring: two same-step states with the same board and
      // held cell have identical futures AND identical scores (the weight
      // and every steering term are functions of the board alone), so the
      // first occurrence is exactly what a post-scoring dedup would keep —
      // and the expensive BoardSimulator.resolve for every duplicate is
      // skipped entirely (the single biggest cost in the search).
      const seen = new Set();
      for (const s of beam) {
        for (const dir of this.dirs) {
          if (s.prevDir && dir.dx === -s.prevDir.dx && dir.dy === -s.prevDir.dy) continue;
          const nx = s.x + dir.dx, ny = s.y + dir.dy;
          if (nx < 0 || nx >= this.board.width || ny < 0 || ny >= this.board.height) continue;
          if (f(nx, ny) & CELL_FLAGS.NO_SWAP) continue;
          if (fireBlocked(s.path, nx, ny, this.fireRoute)) continue;
          if (this._turns && !this.mayTurn(s.path.length, s.board.get(s.x, s.y), s.board.get(nx, ny), f(nx, ny))) continue;   // work order 173

          const childBoard = s.board.clone();
          applyDragSwap(childBoard, s.x, s.y, nx, ny, s.path.length, this.convertType, this.convertCount);
          const gridKey = gridKeyOf(childBoard);
          const cellKey = gridKey + String.fromCharCode(33 + ny * this.board.width + nx);
          if (seen.has(cellKey)) continue;
          seen.add(cellKey);
          let sc = scoreCache.get(gridKey);
          if (sc === undefined) {
            const {weight, sim, worth, locked} = this.calculateWeight(childBoard);
            const steered = this.steerFor(childBoard, sim);
            sc = {weight, ...steered};
            if (worth !== undefined) {
              sc.worth = worth; sc.wished = wishedOf(sim, this.prefer); sc.locked = locked; sc.later = needsLater(sim, this.demands);
              if (this._falls) sc.steer += (worth - planWorth(combosFor(sim, this.prefer), 0, sc.wished, locked, 0, sc.later)) * (this.tunable.comboBonus + 1) * FALL_STEER;   // the risk
            }
            if (scoreCache.size >= 1000000) scoreCache.clear();
            scoreCache.set(gridKey, sc);
          }
          const child = {
            board: childBoard, x: nx, y: ny,
            startX: s.startX, startY: s.startY,
            path: [...s.path, {x: nx, y: ny}],
            moves: [...s.moves, dir.name],
            prevDir: dir, weight: sc.weight, searchScore: sc.weight + sc.steer,
            comboCount: sc.comboCount, firstCombos: sc.firstCombos,
            firstAttrCombos: sc.firstAttrCombos,
            firstRunes: sc.firstRunes, firstClearedByType: sc.firstClearedByType,
            firstEnhancedByType: sc.firstEnhancedByType,
            chains: sc.chains,
          };
          if (sc.worth !== undefined) { child.worth = sc.worth; child.wished = sc.wished; child.locked = sc.locked; child.later = sc.later; }
          // Work order 61: entering a TOUCH_ENDS cell ends the move there. The child is still an answer (the swap counts), but it
          // is never expanded: the route may end on such a cell and may not pass through it.
          if ((f(nx, ny) & CELL_FLAGS.TOUCH_ENDS) === 0) children.push(child);
          this.stats.states++;
          // endCells gate: a state is only eligible as the final answer when
          // the held rune sits on ANY ONE of endCells (children still expand
          // freely, so a path may pass through and come back). null = no
          // constraint. Multiple end cells are not weighted/preferred among
          // themselves — better() below picks the best-scoring one naturally.
          const endOk = (this.endCells === null || this.endCells.some(e => nx === e.x && ny === e.y))
            && (this.avoidEndCells === null || !this.avoidEndCells.has(nx * 10 + ny));
          // hazardOk/shieldOk/reserveOk/curseOk gate EVERY tier
          // unconditionally: a hazard, shield, reserve-
          // floor, or curse violation is forbidden, not merely undesirable,
          // so it must never become best/bestQualified/bestHardOnly even
          // when no other demand is active. Weight alone (-Infinity in
          // calculateWeight) isn't sufficient — if EVERY reachable state
          // happened to violate it, `better()` would still pick one of them
          // without this gate.
          const constraintsOk = sc.hazardOk && sc.shieldOk && sc.reserveOk && sc.curseOk;
          if (constraintsOk && endOk && better(child, best)) best = child;
          const qualifies = (this.minFirstCombos === 0 || (this.exactFirstCombos
              ? sc.firstCombos === this.minFirstCombos
              : sc.firstCombos >= this.minFirstCombos))
            && (this.minTotalCombos === 0 || (this.exactTotalCombos
              ? sc.comboCount === this.minTotalCombos
              : sc.comboCount >= this.minTotalCombos))
            && (this.minFirstAttrCombos === 0 || (this.exactFirstAttrCombos
              ? sc.firstAttrCombos === this.minFirstAttrCombos
              : sc.firstAttrCombos >= this.minFirstAttrCombos))
            && (this.minFirstRunes === 0 || (this.exactFirstRunes
              ? sc.firstRunes === this.minFirstRunes
              : sc.firstRunes >= this.minFirstRunes))
            && sc.clearAllOk
            && sc.firstWaveNoOk
            && sc.keepOk
            && sc.demandsOk
            && sc.firstWaveHaveOk
            && sc.firstWaveHaveEnhancedOk
            && sc.wantGroupOk;
          if ((this.minFirstCombos > 0 || this.minTotalCombos > 0 || this.minFirstAttrCombos > 0 || this.minFirstRunes > 0
                || this.clearTypes.length > 0 || this.shieldClearAll || this.firstWaveNoTypes.length > 0 || this.keepTypes.length > 0 || this.demands !== null || this.firstWaveHaveTypes.length > 0 || this.firstWaveHaveEnhancedTypes.length > 0 || this.wantGroupType !== null)
              && qualifies && constraintsOk && endOk) {
            if (better(child, bestQualified)) bestQualified = child;
            if (this._falls) keepPlan(gridKey, child);
          }
          // clearTypes, firstWaveNoTypes, and firstWaveHaveTypes are all
          // MANDATORY demands, unlike minFirstCombos/minFirstRunes which are
          // optional targets. Track the best hard-demand-satisfying state on
          // its own so an unreachable combo/rune target (e.g. --first-combos
          // max asking for more combos than compose with clearing every
          // required rune) can't make the final pick silently drop a
          // mandatory demand and fall all the way to the fully-unconstrained
          // `best`.
          if ((this.clearTypes.length > 0 || this.shieldClearAll || this.firstWaveNoTypes.length > 0 || this.keepTypes.length > 0 || this.demands !== null || this.firstWaveHaveTypes.length > 0 || this.firstWaveHaveEnhancedTypes.length > 0)
              && sc.clearAllOk && sc.firstWaveNoOk && sc.keepOk && sc.demandsOk && sc.firstWaveHaveOk && sc.firstWaveHaveEnhancedOk && constraintsOk && endOk && better(child, bestHardOnly)) {
            bestHardOnly = child;
          }
        }
      }
      if (children.length === 0) break;
      // children are already unique (deduped at generation, above); a stable
      // sort keeps first-occurrence order on ties, same as the old
      // insertion-ordered Map dedup.
      children.sort((a, b) => b.searchScore - a.searchScore);
      beam = children.slice(0, this.beamWidth);
      if (this.verbose && step % 5 === 4) {
        console.log(`[DoraSolver] step ${step + 1}/${this.maxPath} best weight=${best.weight} combos=${best.comboCount}`);
      }
    }

    if (pool.size > 0) bestQualified = this.leastRisk([...pool.values()]);   // work order 170, part 2

    if (this.emitFrontier) {
      // Parallel-prefix mode: hand the live beam (as plain states a worker's
      // seedBeam can resume) plus the answers found during the prefix to the
      // driver, which merges them with the workers' picks.
      return {
        states: this.stats.states,
        frontier: beam.map(s => ({
          grid: s.board.grid.map(row => [...row]),
          x: s.x, y: s.y, startX: s.startX, startY: s.startY,
          path: s.path, moves: s.moves,
          prevDir: s.prevDir ? {dx: s.prevDir.dx, dy: s.prevDir.dy, name: s.prevDir.name} : null,
          searchScore: s.searchScore ?? -Infinity,
        })),
        best: best === null ? null : this._solution(best),
        bestQualified: bestQualified === null ? null : this._solution(bestQualified),
        bestHardOnly: bestHardOnly === null ? null : this._solution(bestHardOnly),
      };
    }

    // Prefer the solution meeting every demand; if the optional combo/rune
    // target is unreachable jointly with a MANDATORY clear-all demand, prefer
    // a solution that still satisfies clear-all over the fully-unconstrained
    // best (which may violate it) — see bestClearAllOnly comment above.
    const pick = bestQualified ?? bestHardOnly ?? best;
    if (pick === null) {
      return {startX: 0, startY: 0, path: [{x: 0, y: 0}], moves: [], score: 0, comboCount: 0, firstCombos: 0, firstAttrCombos: 0, firstRunes: 0, firstClearedByType: Array(6).fill(0), chains: 0, board: this.board.clone()};
    }
    return this._solution(pick);
  }

  _solution(pick) {
    return {
      startX: pick.startX, startY: pick.startY,
      path: pick.path, moves: pick.moves,
      score: pick.weight, comboCount: pick.comboCount,
      firstCombos: pick.firstCombos, firstAttrCombos: pick.firstAttrCombos,
      firstRunes: pick.firstRunes,
      firstClearedByType: pick.firstClearedByType, firstEnhancedByType: pick.firstEnhancedByType, chains: pick.chains,
      board: pick.board, ...(pick.worth === undefined ? {} : {worth: pick.worth}),
    };
  }
}

/**
 * Two-phase first-wave-combo planner. DoraSolver's beam
 * search finds first-wave targets only when the setup is shallow; this class
 * trades total-weight optimization for a NEAR-GUARANTEE on first-wave combos:
 *
 *  Phase 1 (planTargets): enumerate concrete placements of N disjoint triples
 *  in the dissolvable area with a color assignment that respects movable rune
 *  counts and keeps same-color groups non-adjacent. If none exists the demand
 *  is PROVABLY infeasible (reason 'no-feasible-target') when the counts rule it
 *  out or when the planner looked at every possibility (issue #149: noTarget).
 *
 *  Phase 2 (routeToTarget): beam-search a drag path that realizes a target
 *  arrangement, scored by cells-already-correct plus a distance potential —
 *  a dense objective that climbs steadily, unlike combo counts which only
 *  materialize at the end. Each routed result is verified with
 *  BoardSimulator before being accepted (accidental merges are rejected).
 */
const KEPT_LINE = 300;   // work order 170: what a kept rune that stands in a line costs a route (a matched cell is worth 1000). 60 boards, three kept sets: 0 finds 345 of 540 plans, 100 to 300 find 356
class TargetPlanner {
  constructor(board, options = {}) {
    this.board = board;
    this.sealedColumns = options.sealedColumns ?? [];
    this.flags = options.flags ?? null;
    this.target = options.minFirstCombos ?? 5;
    // Combo floor for the CLEAR-ALL path: 0 unless the caller explicitly asked
    // for first-wave combos. Distinct from `this.target` (which defaults to 5
    // for the combo-count planner) so a clear-all-only request isn't silently
    // gated to >=5 combos and told "routing-failed".
    this.clearAllComboFloor = options.minFirstCombos ?? 0;
    this.exact = options.exact ?? false; // require firstCombos === target, not >=
    // First-wave ATTRIBUTE-combo demand (首消N屬, non-Heart groups). When set,
    // planTargets' color assignment simply excludes Heart, so every
    // constructed combo counts toward the demand; routed results are also
    // verified against sim.firstAttrCombos (cascade-formed Heart groups don't
    // count but don't hurt either, except in exactAttr mode).
    this.attrTarget = options.minFirstAttrCombos ?? 0;
    this.exactAttr = options.exactFirstAttrCombos ?? false;
    this.maxPath = options.maxPath ?? 60;
    this.beamWidth = options.beamWidth ?? 300;
    this.maxTargets = options.maxTargets ?? 8;
    // Work order 59: same budget guards as DoraSolver (states = child states scored while routing, all targets together).
    this.maxStates = options.maxStates ?? Infinity;
    this.deadline = options.deadline ?? Infinity;
    this.stats = {states: 0, stopped: null};
    this.complete = false;   // issue #149: did the last plan...Targets call look at every possibility? Only then is an empty list a proof (noTarget)
    this.verbose = options.verbose ?? false;
    // Start/end pinning (same semantics as DoraSolver). Threaded into
    // routeToTarget's beam. NOTE: a hard endCell rarely coexists with "all
    // target cells matched" (completing the last group usually parks the held
    // rune on a target cell, not on an arbitrary endCell), so an end-pinned
    // planner request will often report routing-failed — DoraSolver's steering
    // is the primary engine for start/end. startCells alone routes fine.
    this.startCells = options.startCells ?? null;
    this.endCells = options.endCells ?? (options.endCell ? [options.endCell] : null);
    // Forbidden END positions (see DoraSolver's constructor comment) —
    // same "briar" mechanic, same packed-Set convention as hazardPositions.
    this.avoidEndCells = options.avoidEndCells
      ? new Set(options.avoidEndCells.map(p => p.x * 10 + p.y)) : null;
    this.fireRoute = options.fireRoute ?? 0; // see fireBlocked
    // Touch-conversion (see DoraSolver's constructor comment) — same
    // semantics, applied via the same applyDragSwap helper in routeToTarget.
    this.convertType = options.convertType ?? null;
    this.convertCount = options.convertCount ?? 0;
    this.twoMatch = options.twoMatch ?? null; // types dissolving at run of 2
    this.noSolvableTypes = [...new Set(options.noSolvableTypes ?? [])];
    this.firstWaveNoTypes = [...new Set(options.firstWaveNoTypes ?? [])];
    // Work order 170 (--keep): no line of these types is laid, a route ends only on a board that keeps them, and each plan is verified with the simulator.
    this.keepTypes = options.keepTypes ?? BoardSimulator.keepTypes;
    this.prefer = options.prefer !== undefined ? options.prefer : BoardSimulator.prefer;   // (--prefer: it lays no line; it only ranks the routed plans)
    this.demands = options.demands !== undefined ? options.demands : BoardSimulator.demands;   // work order 179: no line is laid for them; a route ends only on a board that meets them, and each plan is verified
    this.valued = this.keepTypes.length > 0 || this.prefer !== null || fallLimit(this.demands) > 0 || !!this.demands?.runes;   // the plans have a worth that is not their number of combos
    // --first-wave-have and its reserve-floor fallback — VERIFICATION-
    // ONLY here (same reasoning as firstWaveNoTypes/hazardPositions): a
    // routed target that doesn't satisfy the demand, or that drains a
    // reserve-floor type too far, is rejected rather than steered around.
    this.firstWaveHaveTypes = [...new Set(options.firstWaveHaveTypes ?? [])];
    this.reserveTypes = [...new Set(options.reserveTypes ?? [])];
    // POSITIONAL never-dissolve hazard cells — VERIFICATION-ONLY here,
    // same reasoning as clearTypes just below: a routed target that happens
    // to sweep a hazard cell into a dissolve is rejected, never constructed.
    this.hazardPositions = options.hazardPositions
      ? new Set(options.hazardPositions.map(p => p.x * 10 + p.y)) : null;
    // Clear-all-of-type demand, VERIFICATION-ONLY here: phase 1 targets
    // first-wave combo count, not required-type coverage, so routed targets
    // violating clearTypes are rejected rather than constructed. DoraSolver's
    // clearTypes steering is the primary engine for clear-all demands; this
    // filter just keeps a planner fallback from returning a violating path.
    this.clearTypes = [...new Set(options.clearTypes ?? [])];
    this.clearTypeTotals = Array(6).fill(0);
    if (this.clearTypes.length > 0) {
      for (let y = 0; y < board.height; y++) {
        for (let x = 0; x < board.width; x++) {
          const v = board.get(x, y);
          const bt = baseType(v); // shielded runes ARE owed; frozen never are
          if (bt >= 0 && bt < FROZEN) this.clearTypeTotals[bt]++;
        }
      }
    }
  }

  flag(x, y) { return this.flags === null ? 0 : this.flags[y][x]; }
  dissolvable(x, y) {
    return !this.sealedColumns.includes(x) && (this.flag(x, y) & CELL_FLAGS.NO_DISSOLVE) === 0;
  }
  // Work order 61: the planner never enters a TOUCH_ENDS cell (stricter than DoraSolver, which may END a route on one).
  movable(x, y) { return (this.flag(x, y) & (CELL_FLAGS.NO_SWAP | CELL_FLAGS.TOUCH_ENDS)) === 0; }

  static shapesAdjacent(a, b) {
    for (const [ax, ay] of a.cells) {
      for (const [bx, by] of b.cells) {
        if (Math.abs(ax - bx) + Math.abs(ay - by) === 1) return true;
      }
    }
    return false;
  }

  /**
   * Work order 168 (2消): the reason when no target was laid. planTargets and coverageSets lay lines of THREE or more. For a colour that clears in twos in the first batch there are more
   * targets than those, so an empty list proves nothing: 'no-target-of-threes', and the caller goes on to its wider searches. It is a proof ('no-feasible-target') without such a colour
   * (COLOURS: the ones that the demand is about; null: every colour), or when the colour counts, by twos, rule the number of combos out.
   * Work order 170 (--keep): never a proof ('no-target-beside-kept'). planTargets looks at 8000 sets of places at most and the two cartesian products at 30, and with fewer colours to lay such a cut list
   * is empty more often (issue #149). What the counts rule out is said before any search (autospin.js).
   * Issue #149: a proof is only what the counts say (mostCombos) or an empty list for which the planner looked at every possibility. Else 'no-target-in-part', and the caller goes on to its wider searches:
   * planTargets lays plain runes only, and no planner uses a cell that the finger cannot enter, but a shielded rune clears too, and so does a rune in such a cell.
   */
  noTarget(colours = null) {
    if (this.keepTypes.length > 0) return 'no-target-beside-kept';
    if (colours === null && this.target > this.mostCombos()) return 'no-feasible-target';
    const twos = (BoardSimulator.twosIn(1, this.twoMatch) ?? []).filter(t => (colours === null || colours.includes(t)) && !this.firstWaveNoTypes.includes(t));
    return twos.length > 0 ? 'no-target-of-threes' : this.complete ? 'no-feasible-target' : 'no-target-in-part';
  }

  /** The reason when planHaveTargets laid no line (lines of two are laid there): never a proof with --keep (work order 170, see noTarget). */
  noLine() { return this.keepTypes.length > 0 ? 'no-target-beside-kept' : this.complete ? 'no-feasible-target' : 'no-target-in-part'; }

  /** Issue #149: is there a cell in which a rune clears and that the finger cannot enter (an electric rune, a cell where a touch ends the move)? No planner lays a line through it. */
  clearsInPlace() { return this.board.grid.some((row, y) => row.some((_, x) => this.dissolvable(x, y) && !this.movable(x, y))); }

  /**
   * Issue #149: the most combos that the first batch can have by count, whatever planTargets looks at. Each combo takes a line of its type, 3 runes (2 for a type that clears in twos). Every rune that can clear
   * counts: also one in a cell that the finger cannot enter, and a shielded one as far as the rule of the wave lets it. So a demand above it is impossible, by any search.
   */
  mostCombos() {
    if (this.convertType !== null) return Infinity;   // (the finger changes the types)
    const rule = BoardSimulator.shieldRule, twos = BoardSimulator.twosIn(1, this.twoMatch) ?? [], plain = Array(6).fill(0), shielded = Array(6).fill(0);
    let cells = 0;
    for (let y = 0; y < this.board.height; y++) {
      for (let x = 0; x < this.board.width; x++) {
        const v = this.board.get(x, y);
        if (this.dissolvable(x, y)) cells++;
        if (v >= 0 && v !== FROZEN && !isCursed(v)) (isShielded(v) ? shielded : plain)[baseType(v)]++;
      }
    }
    const spare = shielded.reduce((n, c) => n + c, 0) - (rule !== null && rule.mode === 'keep' ? rule.keep : 0);   // so many shielded runes may clear, of all types together
    const clears = c => rule === null ? Math.max(0, c - 1) : rule.mode === 'clear_none' ? 0 : Math.min(c, Math.max(0, spare));
    const bound = [0, 1, 2, 3, 4, 5].filter(t => !this.firstWaveNoTypes.includes(t) && !this.noSolvableTypes.includes(t))
      .reduce((n, t) => n + Math.floor((plain[t] + clears(shielded[t])) / (twos.includes(t) ? 2 : 3)), 0);
    return Math.min(bound, Math.floor(cells / (twos.length > 0 ? 2 : 3)));
  }

  /** Phase 1. Returns up to maxTargets targets (arrays of {x,y,type}), sorted
   * easiest-to-route first (most cells already correct). */
  planTargets() {
    const w = this.board.width, h = this.board.height, N = this.target;
    const usable = (x, y) => this.dissolvable(x, y) && this.movable(x, y);
    const shapes = [];
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (x + 2 < w && usable(x, y) && usable(x + 1, y) && usable(x + 2, y)) {
          shapes.push({cells: [[x, y], [x + 1, y], [x + 2, y]]});
        }
        if (y + 2 < h && usable(x, y) && usable(x, y + 1) && usable(x, y + 2)) {
          shapes.push({cells: [[x, y], [x, y + 1], [x, y + 2]]});
        }
      }
    }
    const counts = Array(6).fill(0);
    let shields = false;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const v = this.board.get(x, y);
        if (this.movable(x, y) && v >= 0 && v < FROZEN) counts[v]++;
        if (isShielded(v)) shields = true;
      }
    }
    // Issue #149: what the sets below leave out. A shielded rune that may clear, a line through a cell that the finger cannot enter, the types after a conversion, and a combo of Hearts when fewer
    // non-Heart combos than combos are asked. An empty list says nothing about these.
    this.complete = !(shields && BoardSimulator.shieldRule?.mode !== 'clear_none') && !this.clearsInPlace() && this.convertType === null && (this.attrTarget === 0 || this.attrTarget >= N);
    const laid = c => !this.firstWaveNoTypes.includes(c) && !this.noSolvableTypes.includes(c) && !this.keepTypes.includes(c) && !(this.attrTarget > 0 && c === 5);
    if (counts.reduce((n, c, t) => n + (laid(t) ? Math.floor(c / 3) : 0), 0) < N) return [];   // too few runes for N lines: the list is empty, and the 8000 sets below would only cost seconds

    // Color a chosen shape set: per shape prefer colors already overlapping its
    // cells (cheap routing), respecting counts and same-color non-adjacency.
    const assignColors = (set) => {
      const remaining = counts.slice();
      const assignment = new Array(set.length).fill(-1);
      const rec = (i) => {
        if (i === set.length) return true;
        const options = [];
        for (let c = 0; c < 6; c++) {
          if (!laid(c)) continue; // (首消N屬: construct non-Heart combos only)
          if (remaining[c] < 3) continue;
          let clash = false;
          for (let j = 0; j < i; j++) {
            if (assignment[j] === c && TargetPlanner.shapesAdjacent(set[i], set[j])) { clash = true; break; }
          }
          if (clash) continue;
          const overlap = set[i].cells.filter(([x, y]) => this.board.get(x, y) === c).length;
          options.push({c, overlap});
        }
        options.sort((a, b) => b.overlap - a.overlap || remaining[b.c] - remaining[a.c]);
        for (const {c} of options) {
          assignment[i] = c; remaining[c] -= 3;
          if (rec(i + 1)) return true;
          assignment[i] = -1; remaining[c] += 3;
        }
        return false;
      };
      if (!rec(0)) return null;
      return set.map((s, i) => s.cells.map(([x, y]) => ({x, y, type: assignment[i]})));
    };

    // Enumerate disjoint N-subsets of shapes (capped), color each.
    const results = [];
    let setsTried = 0;
    const chosen = [], used = new Set();
    const dfs = (start) => {
      if (results.length >= this.maxTargets * 6 || setsTried > 8000) return;
      if (chosen.length === N) {
        setsTried++;
        const t = assignColors(chosen);
        if (t) results.push(t);
        return;
      }
      for (let i = start; i < shapes.length; i++) {
        if (shapes.length - i < N - chosen.length) break;
        if (shapes[i].cells.some(([x, y]) => used.has(x * 10 + y))) continue;
        chosen.push(shapes[i]);
        shapes[i].cells.forEach(([x, y]) => used.add(x * 10 + y));
        dfs(i + 1);
        chosen.pop();
        shapes[i].cells.forEach(([x, y]) => used.delete(x * 10 + y));
        if (results.length >= this.maxTargets * 6 || setsTried > 8000) return;
      }
    };
    dfs(0);
    if (setsTried > 8000) this.complete = false;

    const overlapOf = t => t.flat().filter(c => this.board.get(c.x, c.y) === c.type).length;
    results.sort((a, b) => overlapOf(b) - overlapOf(a));
    return results.slice(0, this.maxTargets);
  }

  /** Work order 170, part 2: what a routed plan is worth beside --keep, with played falls (planWorth). Without the option its combos, as before. */
  worthOf(board, sim) {
    const most = fallLimit(this.demands), later = needsLater(sim, this.demands);
    if (this.keepTypes.length === 0 && most === 0) return this.prefer === null && !later ? sim.totalCombos : planWorth(combosFor(sim, this.prefer), 0, wishedOf(sim, this.prefer), 0, 0, later);
    const played = playFalls(board, this.keepTypes, {falls: SEARCH_FALLS, sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch, noSolvableTypes: this.noSolvableTypes, most});
    return planWorth(combosFor(sim, this.prefer), 1 - played.stay / played.falls, wishedOf(sim, this.prefer), 0, most > 0 ? 1 - played.holds / played.falls : 0, later);
  }

  /** Work orders 170 and 179: does the board that the drag leaves keep the runes of --keep, and does it meet the demands of the shield? Without both always true, and nothing is simulated. */
  keeps(board) {
    if (this.keepTypes.length === 0 && this.demands === null) return true;
    const sim = BoardSimulator.resolve(board, {sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch, noSolvableTypes: this.noSolvableTypes});
    return keepOk(sim, this.keepTypes) && demandsOk(sim, this.demands);
  }

  /** Phase 2: find a drag path after which every target cell holds its color.
   * @param groups array of groups, each an array of {x,y,type}. Scoring is
   * group-aware: completing a group is a large score cliff (the beam builds
   * one group at a time and refuses to break finished ones), and the distance
   * potential uses a greedy ONE-TO-ONE assignment of spare runes to unmatched
   * cells — at high N runes compete for slots, and per-cell nearest-rune
   * potentials double-count the same rune and mislead the search. */
  routeToTarget(groups) {
    const w = this.board.width, h = this.board.height;
    const flat = groups.flat();
    const total = flat.length;
    const wantAt = new Map(flat.map(c => [c.x * 10 + c.y, c.type]));

    const statsOf = (board) => {
      let matched = 0, completed = 0;
      for (const g of groups) {
        let m = 0;
        for (const c of g) if (board.get(c.x, c.y) === c.type) m++;
        matched += m;
        if (m === g.length) completed++;
      }
      return {matched, completed};
    };
    const potentialOf = (board) => {
      const unmatched = [];
      for (const c of flat) if (board.get(c.x, c.y) !== c.type) unmatched.push(c);
      if (unmatched.length === 0) return 0;
      const spares = [];
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const t = board.get(x, y);
          if (wantAt.get(x * 10 + y) === t) continue; // serving its own cell
          spares.push({x, y, t});
        }
      }
      const pairs = [];
      for (let i = 0; i < unmatched.length; i++) {
        for (let j = 0; j < spares.length; j++) {
          if (spares[j].t !== unmatched[i].type) continue;
          pairs.push({i, j, d: Math.abs(spares[j].x - unmatched[i].x) + Math.abs(spares[j].y - unmatched[i].y)});
        }
      }
      pairs.sort((a, b) => a.d - b.d);
      const cellDone = new Array(unmatched.length).fill(false);
      const runeDone = new Array(spares.length).fill(false);
      let p = 0, assigned = 0;
      for (const pr of pairs) {
        if (cellDone[pr.i] || runeDone[pr.j]) continue;
        cellDone[pr.i] = true; runeDone[pr.j] = true;
        p += pr.d;
        if (++assigned === unmatched.length) break;
      }
      p += (unmatched.length - assigned) * 50;
      return p;
    };
    // Work order 170 (--keep): kept runes that stand in a line now. A route that completes the target with such a line is no answer (`keeps`), and at that moment the held rune is a part of the target, so
    // the beam must come there without one: each of them costs a part of a matched cell. Without --keep nothing is counted.
    const keptInLine = board => this.keepTypes.length === 0 ? 0 : BoardSimulator.findComboGroups(board, this.sealedColumns, this.flags, BoardSimulator.twosIn(1, this.twoMatch), this.noSolvableTypes)
      .reduce((n, g) => n + (this.keepTypes.includes(g.type) ? g.cells.length : 0), 0);
    const scoreOf = s => s.completed * 20000 + s.matched * 1000 - s.potential - s.path.length * 0.5 - s.lost * KEPT_LINE;

    const startSet = this.startCells ? new Set(this.startCells.map(c => c.x + ',' + c.y)) : null;
    const atEnd = (x, y) => (this.endCells === null || this.endCells.some(e => x === e.x && y === e.y))
      && (this.avoidEndCells === null || !this.avoidEndCells.has(x * 10 + y));
    let beam = [];
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (!this.movable(x, y) || (this.flag(x, y) & CELL_FLAGS.NO_PICKUP)) continue;
        if (startSet && !startSet.has(x + ',' + y)) continue;
        const st = statsOf(this.board);
        beam.push({
          board: this.board, x, y, startX: x, startY: y,
          path: [{x, y}], moves: [], prevDir: null,
          matched: st.matched, completed: st.completed, potential: potentialOf(this.board), lost: keptInLine(this.board),
        });
      }
    }

    const dirs = DoraSolver.DIRS8.filter(d => d.dx === 0 || d.dy === 0);
    for (let step = 0; step < this.maxPath; step++) {
      if (this.stats.states >= this.maxStates) { this.stats.stopped = 'states'; return null; }
      if (this.deadline !== Infinity && Date.now() > this.deadline) { this.stats.stopped = 'time'; return null; }
      const children = [];
      for (const s of beam) {
        for (const dir of dirs) {
          if (s.prevDir && dir.dx === -s.prevDir.dx && dir.dy === -s.prevDir.dy) continue;
          const nx = s.x + dir.dx, ny = s.y + dir.dy;
          if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
          if (!this.movable(nx, ny)) continue;
          if (fireBlocked(s.path, nx, ny, this.fireRoute)) continue;
          const childBoard = s.board.clone();
          applyDragSwap(childBoard, s.x, s.y, nx, ny, s.path.length, this.convertType, this.convertCount);
          const st = statsOf(childBoard);
          const child = {
            board: childBoard, x: nx, y: ny,
            startX: s.startX, startY: s.startY,
            path: [...s.path, {x: nx, y: ny}],
            moves: [...s.moves, dir.name],
            prevDir: dir,
            matched: st.matched, completed: st.completed, potential: potentialOf(childBoard), lost: keptInLine(childBoard),
          };
          if (child.matched === total && atEnd(child.x, child.y) && this.keeps(child.board)) {
            return {
              startX: child.startX, startY: child.startY,
              path: child.path, moves: child.moves, board: child.board,
            };
          }
          children.push(child);
          this.stats.states++;
        }
      }
      if (children.length === 0) break;
      const seen = new Map();
      for (const c of children) {
        const key = gridKeyOf(c.board) + String.fromCharCode(33 + c.y * w + c.x);
        const prev = seen.get(key);
        if (prev === undefined || scoreOf(c) > scoreOf(prev)) seen.set(key, c);
      }
      const unique = [...seen.values()];
      unique.sort((a, b) => scoreOf(b) - scoreOf(a));
      beam = unique.slice(0, this.beamWidth);
    }
    return null;
  }

  /**
   * @returns {{solution: object|null, reason: string, targetsTried: number}}
   * reason: 'ok' | 'no-feasible-target' (provably impossible under the caps)
   *         | 'no-target-in-part', 'no-target-of-threes', 'no-target-beside-kept' (no target was laid, and that proves nothing: noTarget)
   *         | 'routing-failed' (targets exist; no drag path found — try a
   *           wider beamWidth / longer maxPath)
   */
  // ---- clear-all-of-type via coverage lines ----
  // DoraSolver's beam can't gather every rune of a scattered scarce type into
  // one dissolving group (C=4,5 MUST be a single group), so it MISSes clear-all
  // (measured: 3/5 even at beam 16000, no pins). The fix is CONSTRUCTIVE but
  // MINIMAL: build a target that only places the required runes into dissolving
  // straight lines (NO extra combo triples — augmenting the target makes it too
  // big for routeToTarget to realize AND land on the end pin), route each
  // placement, and keep the routed board with the most (incidental) combos.
  // Coverage-only targets route reliably WITH the end pin; augmented ones don't.

  /** All straight-line placements of `len` usable cells of `type` (h and v). */
  linePlacements(type, len) {
    if (this.noSolvableTypes.includes(type)) return [];
    const w = this.board.width, h = this.board.height;
    const usable = (x, y) => this.dissolvable(x, y) && this.movable(x, y);
    const out = [];
    if (len <= w) for (let y = 0; y < h; y++) for (let x = 0; x <= w - len; x++) {
      const cells = []; let ok = true;
      for (let i = 0; i < len && ok; i++) { if (!usable(x + i, y)) ok = false; else cells.push({x: x + i, y, type}); }
      if (ok) out.push(cells);
    }
    if (len <= h) for (let x = 0; x < w; x++) for (let y = 0; y <= h - len; y++) {
      const cells = []; let ok = true;
      for (let i = 0; i < len && ok; i++) { if (!usable(x, y + i)) ok = false; else cells.push({x, y: y + i, type}); }
      if (ok) out.push(cells);
    }
    return out;
  }

  /** Partition C (>=3) into line-lengths each in [3,6] (greedy 3s, remainder folded). */
  static partitionCount(C) {
    if (C <= 6) return [C];
    const parts = []; let rem = C;
    while (rem > 6) { parts.push(3); rem -= 3; }
    if (rem < 3) parts[parts.length - 1] += rem; else parts.push(rem);
    return parts;
  }

  /** Coverage placements for one type: each is a list of disjoint dissolving
   * lines whose cells together cover the type's full count. Capped. */
  coverageSets(type, budget = 30) {
    const parts = TargetPlanner.partitionCount(this.clearTypeTotals[type]);
    const results = [];
    const dfs = (i, chosen, used) => {
      if (results.length >= budget) return;
      if (i === parts.length) { results.push(chosen.map(g => g.slice())); return; }
      for (const line of this.linePlacements(type, parts[i])) {
        if (line.some(c => used.has(c.x + ',' + c.y))) continue;
        line.forEach(c => used.add(c.x + ',' + c.y));
        dfs(i + 1, [...chosen, line], used);
        line.forEach(c => used.delete(c.x + ',' + c.y));
        if (results.length >= budget) return;
      }
    };
    dfs(0, [], new Set());
    return results;
  }

  /** Coverage-only candidate targets for the clear-all demand (cartesian across
   * types, hard-capped). Each target = array of dissolving line-groups. */
  planClearAllTargets() {
    this.complete = true;
    if (this.clearTypes.some(t => this.firstWaveNoTypes.includes(t) || this.noSolvableTypes.includes(t) || this.keepTypes.includes(t))) return [];
    // Issue #149: the first 30 sets of lines of each type, in ONE way to share its runes among lines. All of them begin in the top row, so with two types often no pair fits; and six runes ask for a whole free
    // row. So an empty list is a proof only when there are more runes to clear than cells in which a rune clears.
    this.complete = this.clearTypes.reduce((n, t) => n + this.clearTypeTotals[t], 0) > this.board.grid.reduce((n, row, y) => n + row.filter((_, x) => this.dissolvable(x, y)).length, 0);
    const perType = this.clearTypes.map(t => this.coverageSets(t, 30));
    if (perType.some(list => list.length === 0)) return [];
    let combos = [[]];
    for (const list of perType) {
      const next = [];
      for (const acc of combos) {
        const cells = new Set(acc.flat().map(c => c.x + ',' + c.y));
        for (const cov of list) {
          if (cov.flat().some(c => cells.has(c.x + ',' + c.y))) continue;
          next.push([...acc, ...cov]);
          if (next.length >= 30) break;
        }
        if (next.length >= 30) break;
      }
      combos = next;
      if (combos.length === 0) return [];
    }
    return combos;
  }

  /** Route many coverage placements; keep the one that clears everything (and
   * meets any first-combo target) with the MOST total combos.
   * @param {Array|null} targetsOverride route only these targets instead of
   *   planning them here — used by phone/parallel.js to shard the (mutually
   *   independent) placements across worker threads. */
  solveClearAll(targetsOverride = null) {
    const targets = targetsOverride ?? this.planClearAllTargets();
    if (targets.length === 0) return {solution: null, reason: this.noTarget(this.clearTypes), targetsTried: 0};
    let best = null, bestCombos = -Infinity, tried = 0;
    const budget = Math.max(this.maxTargets, 30);
    for (const target of targets) {
      if (tried >= budget) break;
      tried++;
      const route = this.routeToTarget(target);
      if (route === null) continue;
      const sim = BoardSimulator.resolve(route.board, {sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch, noSolvableTypes: this.noSolvableTypes, hazardPositions: this.hazardPositions, reserveTypes: this.reserveTypes.length > 0 ? this.reserveTypes : null});
      if (sim.hazardViolated || sim.shieldViolated || sim.reserveViolated || sim.curseViolated) continue;
      if (!firstWaveHaveOk(sim, this.firstWaveHaveTypes)) continue;
      if (!firstWaveNoOk(sim, this.firstWaveNoTypes) || !keepOk(sim, this.keepTypes) || !demandsOk(sim, this.demands)) continue;
      if (this.clearTypes.some(t => sim.firstClearedByType[t] < this.clearTypeTotals[t])) continue;
      if (this.clearAllComboFloor > 0 && (this.exact ? sim.firstCombos !== this.clearAllComboFloor : sim.firstCombos < this.clearAllComboFloor)) continue;
      if (this.attrTarget > 0 && (this.exactAttr ? sim.firstAttrCombos !== this.attrTarget : sim.firstAttrCombos < this.attrTarget)) continue;
      const worth = this.worthOf(route.board, sim);
      if (worth > bestCombos) {
        bestCombos = worth;
        best = {
          startX: route.startX, startY: route.startY,
          path: route.path, moves: route.moves, board: route.board,
          score: sim.totalCombos * 4, comboCount: sim.totalCombos,
          firstCombos: sim.firstCombos, firstAttrCombos: sim.firstAttrCombos,
          firstRunes: sim.firstRunes,
          firstClearedByType: sim.firstClearedByType, chains: sim.chains, ...(this.valued ? {worth} : {}),
        };
        if (this.verbose) console.log(`[TargetPlanner] clear-all target #${tried}: combos=${sim.totalCombos}`);
      }
    }
    return best ? {solution: best, reason: 'ok', targetsTried: tried, workStates: this.stats.states}
                : {solution: null, reason: 'routing-failed', targetsTried: tried, workStates: this.stats.states};
  }

  // ---- first-wave-have via minimal coverage ----
  // Requiring N DIFFERENT types to each dissolve at least once in wave 1 is
  // a much tighter simultaneous target than DoraSolver's greedy beam steering
  // reliably finds (measured live: 5 types, only 2/5 achieved at beam 6400 —
  // a genuine local optimum, not a bug). Unlike clear-all (which must cover
  // a type's FULL count via coverageSets' partitioned multi-line dfs), "have"
  // only needs ONE min-run line per type — so this reuses `linePlacements`
  // directly with no partitioning, then the SAME cartesian-product-across-
  // types + routeToTarget machinery as planClearAllTargets/solveClearAll.

  /** Single min-run-length line placements of `type` — candidates for "at
   * least one dissolve", as opposed to coverageSets' full-count
   * partition (clear-all). */
  haveSets(type) {
    const twos = BoardSimulator.twosIn(1, this.twoMatch);   // work order 168: a line of the first batch
    const minRun = twos && [...twos].includes(type) ? 2 : 3;
    return this.linePlacements(type, minRun);
  }

  /** Coverage-only candidate targets for the --first-wave-have demand: ONE
   * min-run dissolving line per listed type (cartesian across types, hard-
   * capped), never overlapping. Mirrors planClearAllTargets exactly, just
   * with haveSets (single line) instead of coverageSets (partitioned full
   * coverage) per type. */
  planHaveTargets() {
    this.complete = true;
    if (this.firstWaveHaveTypes.some(t => this.firstWaveNoTypes.includes(t) || this.noSolvableTypes.includes(t) || this.keepTypes.includes(t))) return [];
    this.complete = !this.clearsInPlace();   // (issue #149)
    const perType = this.firstWaveHaveTypes.map(t => this.haveSets(t));
    if (perType.some(list => list.length === 0)) return [];
    let combos = [[]];
    for (const list of perType) {
      const next = [];
      for (const acc of combos) {
        const cells = new Set(acc.flat().map(c => c.x + ',' + c.y));
        for (const line of list) {
          if (line.some(c => cells.has(c.x + ',' + c.y))) continue;
          next.push([...acc, line]);
          if (next.length >= 30) break;
        }
        if (next.length >= 30) { this.complete = false; break; }
      }
      combos = next;
      if (combos.length === 0) return [];
    }
    return combos;
  }

  /** Route many have-coverage placements; keep the one that satisfies every
   * listed type (and the reserve floor / every other flag) with the MOST
   * total combos. Same shape as solveClearAll(targetsOverride).
   * @param {Array|null} targetsOverride route only these targets instead of
   *   planning them here — used by phone/parallel.js to shard placements
   *   across worker threads. */
  solveHave(targetsOverride = null) {
    const targets = targetsOverride ?? this.planHaveTargets();
    if (targets.length === 0) return {solution: null, reason: this.noLine(), targetsTried: 0};
    let best = null, bestCombos = -Infinity, tried = 0;
    const budget = Math.max(this.maxTargets, 30);
    for (const target of targets) {
      if (tried >= budget) break;
      tried++;
      const route = this.routeToTarget(target);
      if (route === null) continue;
      const sim = BoardSimulator.resolve(route.board, {sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch, noSolvableTypes: this.noSolvableTypes, hazardPositions: this.hazardPositions, reserveTypes: this.reserveTypes.length > 0 ? this.reserveTypes : null});
      if (sim.hazardViolated || sim.shieldViolated || sim.reserveViolated || sim.curseViolated) continue;
      if (!firstWaveHaveOk(sim, this.firstWaveHaveTypes)) continue;
      if (!firstWaveNoOk(sim, this.firstWaveNoTypes) || !keepOk(sim, this.keepTypes) || !demandsOk(sim, this.demands)) continue;
      if (this.clearAllComboFloor > 0 && (this.exact ? sim.firstCombos !== this.clearAllComboFloor : sim.firstCombos < this.clearAllComboFloor)) continue;
      if (this.attrTarget > 0 && (this.exactAttr ? sim.firstAttrCombos !== this.attrTarget : sim.firstAttrCombos < this.attrTarget)) continue;
      const worth = this.worthOf(route.board, sim);
      if (worth > bestCombos) {
        bestCombos = worth;
        best = {
          startX: route.startX, startY: route.startY,
          path: route.path, moves: route.moves, board: route.board,
          score: sim.totalCombos * 4, comboCount: sim.totalCombos,
          firstCombos: sim.firstCombos, firstAttrCombos: sim.firstAttrCombos,
          firstRunes: sim.firstRunes,
          firstClearedByType: sim.firstClearedByType, chains: sim.chains, ...(this.valued ? {worth} : {}),
        };
        if (this.verbose) console.log(`[TargetPlanner] have target #${tried}: combos=${sim.totalCombos}`);
      }
    }
    return best ? {solution: best, reason: 'ok', targetsTried: tried, workStates: this.stats.states}
                : {solution: null, reason: 'routing-failed', targetsTried: tried, workStates: this.stats.states};
  }

  solve() {
    // Clear-all needs constructive coverage (beam search MISSes scattered scarce
    // types); route many coverage placements and keep the highest-combo one.
    if (this.clearTypes.length > 0) return this.solveClearAll();
    // first-wave-have across several DIFFERENT types is a much tighter
    // simultaneous target than DoraSolver's greedy steering reliably finds
    // — same constructive-coverage escape hatch as clear-all.
    if (this.firstWaveHaveTypes.length > 0) return this.solveHave();
    const targets = this.planTargets();
    if (targets.length === 0) return {solution: null, reason: this.noTarget(), targetsTried: 0};
    let tried = 0;
    for (const target of targets) {
      tried++;
      const route = this.routeToTarget(target);
      if (route === null) continue;
      const sim = BoardSimulator.resolve(route.board, {sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch, noSolvableTypes: this.noSolvableTypes, hazardPositions: this.hazardPositions, reserveTypes: this.reserveTypes.length > 0 ? this.reserveTypes : null});
      if (sim.hazardViolated || sim.shieldViolated || sim.reserveViolated || sim.curseViolated) continue;
      if (!firstWaveHaveOk(sim, this.firstWaveHaveTypes)) continue;
      // reject accidental merges/extras (exact) or shortfalls (both modes)
      if (this.exact ? sim.firstCombos !== this.target : sim.firstCombos < this.target) continue;
      if (this.attrTarget > 0 && (this.exactAttr ? sim.firstAttrCombos !== this.attrTarget : sim.firstAttrCombos < this.attrTarget)) continue;
      if (!firstWaveNoOk(sim, this.firstWaveNoTypes) || !keepOk(sim, this.keepTypes) || !demandsOk(sim, this.demands)) continue;
      // reject routes that violate a clear-all-of-type demand
      if (this.clearTypes.some(t => sim.firstClearedByType[t] < this.clearTypeTotals[t])) continue;
      if (this.verbose) console.log(`[TargetPlanner] target #${tried} routed in ${route.moves.length} moves, first=${sim.firstCombos}`);
      return {
        solution: {
          startX: route.startX, startY: route.startY,
          path: route.path, moves: route.moves, board: route.board,
          score: sim.totalCombos * 4, comboCount: sim.totalCombos,
          firstCombos: sim.firstCombos, firstAttrCombos: sim.firstAttrCombos,
          firstRunes: sim.firstRunes,
          firstClearedByType: sim.firstClearedByType, chains: sim.chains,
        },
        reason: 'ok', targetsTried: tried, workStates: this.stats.states,
      };
    }
    return {solution: null, reason: 'routing-failed', targetsTried: tried, workStates: this.stats.states};
  }
}

/**
 * 排珠 rearrangement mode (2026-07-10, User-requested + User-confirmed
 * design). A card skill: runes can be dragged to ANY position and released
 * WITHOUT triggering a dissolve — only when the stage's timer expires does a
 * normal full cascade resolve run. User-confirmed model: multiple SEPARATE
 * drags are allowed before time runs out (not one continuous drag), no
 * gravity happens between releases (the board is frozen except for the
 * drags themselves), the drag budget is effectively unlimited, and at
 * time-up the resolve is a FULL cascade (same as BoardSimulator.resolve()
 * everywhere else) — so the existing demand flags (--clear-all,
 * --want-group, --first-combos, etc.) should compose with this mode using
 * their EXISTING meaning, just solved by choosing the best PERMUTATION of
 * the existing runes instead of searching a single drag path.
 *
 * Why this reframes the problem entirely: adjacent-cell TRANSPOSITIONS
 * (direct swaps, which is this project's drag model — see Board.swap) on
 * any CONNECTED graph generate the full symmetric group on that graph's
 * nodes (a standard result, and NOT the same as the classic sliding
 * 15-puzzle's single-blank model, which has a real parity obstruction —
 * there is no such obstruction here because every move is a genuine pairwise
 * swap, not a slide into one hole). So with "unlimited" multi-drag budget
 * and no intervening gravity/dissolve, ANY permutation of the runes within
 * one connected region of "swappable" cells is achievable via SOME finite
 * sequence of real drags. The solving problem is therefore NOT "find the
 * best drag path" (DoraSolver's job) but "find the best ARRANGEMENT of the
 * existing runes" — then, separately, decompose that arrangement into an
 * actual executable sequence of drags (decomposeRearrangement below).
 *
 * Movability: a cell can participate in ANY swap unless CELL_FLAGS.NO_SWAP
 * is set on it (hurricane/locked cells). NO_PICKUP does NOT reduce
 * reachability here (unlike single-drag solving): a NO_PICKUP cell's rune
 * can still be relocated by a DIFFERENT drag that swaps something else INTO
 * it, displacing it out — NO_PICKUP only restricts which cell a PHYSICAL
 * drag may START from, and decomposeRearrangement never needs to start a
 * drag on a NO_PICKUP cell to relocate its contents (see BFS donor search:
 * a NO_PICKUP cell is only ever the DESTINATION of the final swap in a
 * chain, never required to be the drag's start). Sealed columns do NOT
 * restrict movability at all (only dissolve, which BoardSimulator.resolve
 * already models) — a rune can be dragged into or out of a sealed column
 * freely under this mode, same as ordinary dragging.
 *
 * Runes are STRICTLY confined to their own connected component of
 * swappable cells — there is no path a drag could ever take between two
 * disconnected regions, so cross-component rearrangement is impossible by
 * construction, not a search limitation.
 */
// Connected components of swappable cells (4-directional grid adjacency,
// restricted to non-NO_SWAP cells). Extracted as a module function (
// style pure refactor — RearrangeSolver.movableComponents() now delegates
// here unchanged) so RearrangeCoveragePlanner can reuse it without
// needing a RearrangeSolver instance.
function computeMovableComponents(board, flags) {
  const w = board.width, h = board.height;
  const movable = (x, y) => flags === null ? true : (flags[y][x] & CELL_FLAGS.NO_SWAP) === 0;
  const seen = new Set();
  const components = [];
  for (let y0 = 0; y0 < h; y0++) {
    for (let x0 = 0; x0 < w; x0++) {
      if (!movable(x0, y0) || seen.has(y0 * w + x0)) continue;
      const comp = [];
      const queue = [{x: x0, y: y0}];
      seen.add(y0 * w + x0);
      while (queue.length > 0) {
        const {x, y} = queue.shift();
        comp.push({x, y});
        for (const [dx, dy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
          const nx = x + dx, ny = y + dy;
          if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
          const key = ny * w + nx;
          if (seen.has(key) || !movable(nx, ny)) continue;
          seen.add(key);
          queue.push({x: nx, y: ny});
        }
      }
      components.push(comp);
    }
  }
  return components;
}

class RearrangeSolver {
  constructor(board, options = {}) {
    this.board = board;
    // A plain DoraSolver, constructed with the SAME options, is used purely
    // as a SCORING ENGINE (calculateWeight/steerFor) — never .solve()d. This
    // reuses its constructor's setup (clearTypeTotals, _nd, tunable
    // defaults) and its steering logic byte-for-byte with zero duplication;
    // see steerFor's doc comment for why this is safe.
    this.scorer = new DoraSolver(board, options);
    this.flags = options.flags ?? null;
    this.sealedColumns = options.sealedColumns ?? [];
    this.beamWidth = options.rearrangeBeamWidth ?? 60;
    this.maxSteps = options.rearrangeMaxSteps ?? 40;
    this.verbose = options.verbose ?? false;
  }

  flag(x, y) { return this.flags === null ? 0 : this.flags[y][x]; }
  movable(x, y) { return (this.flag(x, y) & CELL_FLAGS.NO_SWAP) === 0; }

  /** Connected components of swappable cells (4-directional grid adjacency,
   * restricted to movable() cells). Each component is an array of {x,y};
   * components of size <2 have nothing to rearrange and are skipped by
   * solve(). @returns {Array<Array<{x,y}>>} */
  movableComponents() {
    return computeMovableComponents(this.board, this.flags);
  }

  /** Score one candidate board via the shared DoraSolver scoring engine.
   * @returns {{searchScore, weight, comboCount, ...steerFor fields, constraintsOk}} */
  scoreBoard(board) {
    const {weight, sim} = this.scorer.calculateWeight(board);
    const steered = this.scorer.steerFor(board, sim);
    const constraintsOk = steered.hazardOk && steered.shieldOk && steered.reserveOk && steered.curseOk;
    return {weight, searchScore: weight + steered.steer, constraintsOk, ...steered};
  }

  /**
   * Beam search over SWAP moves (not drag-path moves): each step tries
   * swapping every pair of cells within one connected movable component,
   * keeps the top beamWidth boards by searchScore, repeats maxSteps times.
   * Mirrors DoraSolver.solve()'s best/bestQualified/bestHardOnly tiering
   * (same qualifies/constraintsOk shape) so the SAME demand flags behave
   * identically in meaning, just searched via permutations instead of paths.
   * @returns {{board, score, comboCount, firstCombos, firstAttrCombos,
   *   firstRunes, firstClearedByType, chains, movableCells}} same solution
   *   shape as DoraSolver's _solution() minus path/moves/startX/startY
   *   (there is no single drag path — see decomposeRearrangement).
   */
  solve() {
    const components = this.movableComponents().filter(c => c.length >= 2);
    let board = this.board.clone();
    const movableCells = components.flat();
    const opts = this.scorer;

    const better = (a, b) => {
      if (b === null) return true;
      if (a.weight !== b.weight) return a.weight > b.weight;
      return a.comboCount > b.comboCount;
    };
    const hasOptionalTarget = opts.minFirstCombos > 0 || opts.minFirstAttrCombos > 0
      || opts.minFirstRunes > 0 || opts.wantGroupType !== null;
    const hasHardDemand = opts.clearTypes.length > 0 || opts.firstWaveNoTypes.length > 0 || opts.firstWaveHaveTypes.length > 0 || this.scorer.shieldClearAll === true;

    for (const comp of components) {
      let beam = [board];
      let best = null, bestQualified = null, bestHardOnly = null;
      const consider = b => {
        const sc = this.scoreBoard(b);
        if (!sc.constraintsOk) return null;
        const cand = {board: b, weight: sc.weight, searchScore: sc.searchScore, comboCount: sc.comboCount,
          firstCombos: sc.firstCombos, firstAttrCombos: sc.firstAttrCombos, firstRunes: sc.firstRunes,
          firstClearedByType: sc.firstClearedByType, chains: sc.chains};
        if (better(cand, best)) best = cand;
        const qualifies = (opts.minFirstCombos === 0 || (opts.exactFirstCombos
            ? sc.firstCombos === opts.minFirstCombos : sc.firstCombos >= opts.minFirstCombos))
          && (opts.minFirstAttrCombos === 0 || (opts.exactFirstAttrCombos
            ? sc.firstAttrCombos === opts.minFirstAttrCombos : sc.firstAttrCombos >= opts.minFirstAttrCombos))
          && (opts.minFirstRunes === 0 || (opts.exactFirstRunes
            ? sc.firstRunes === opts.minFirstRunes : sc.firstRunes >= opts.minFirstRunes))
          && sc.clearAllOk && sc.firstWaveNoOk && sc.firstWaveHaveOk && sc.wantGroupOk;
        if ((hasOptionalTarget || hasHardDemand) && qualifies && better(cand, bestQualified)) bestQualified = cand;
        if (hasHardDemand && sc.clearAllOk && sc.firstWaveNoOk && sc.firstWaveHaveOk && better(cand, bestHardOnly)) bestHardOnly = cand;
        return cand;
      };
      consider(board); // the current (no-op) arrangement is always a valid candidate

      for (let step = 0; step < this.maxSteps; step++) {
        const children = [];
        const seen = new Set();
        for (const b of beam) {
          for (let i = 0; i < comp.length; i++) {
            for (let j = i + 1; j < comp.length; j++) {
              const a = comp[i], c = comp[j];
              if (b.get(a.x, a.y) === b.get(c.x, c.y)) continue; // no-op swap
              const child = b.clone();
              child.swap(a.x, a.y, c.x, c.y);
              const key = gridKeyOf(child);
              if (seen.has(key)) continue;
              seen.add(key);
              const cand = consider(child);
              if (cand) children.push(cand);
            }
          }
        }
        if (children.length === 0) break;
        children.sort((x, y) => y.searchScore - x.searchScore);
        beam = children.slice(0, this.beamWidth).map(c => c.board);
        if (this.verbose && step % 5 === 4) {
          console.log(`[RearrangeSolver] component(${comp.length} cells) step ${step + 1}/${this.maxSteps} best weight=${best ? best.weight : 'n/a'}`);
        }
      }
      const pick = bestQualified ?? bestHardOnly ?? best;
      if (pick) board = pick.board;
    }

    const finalSc = this.scoreBoard(board);
    return {
      board, score: finalSc.weight, comboCount: finalSc.comboCount,
      firstCombos: finalSc.firstCombos, firstAttrCombos: finalSc.firstAttrCombos,
      firstRunes: finalSc.firstRunes, firstClearedByType: finalSc.firstClearedByType,
      chains: finalSc.chains, movableCells,
    };
  }
}

/**
 * Enumerate CANDIDATE first-drag paths under --convert (2026-07-11 —
 * supersedes the earlier findSafeFirstDrag, which had a real math error: it
 * assumed a drag whose left-behind cells all have TARGET===convertType is
 * automatically zero-disruption, but that's false. Rigorous check: forcing
 * a cell to convertType DESTROYS whatever original value it held (the
 * `board.set` in applyDragSwap overwrites it BEFORE the swap can preserve
 * it — this happens even at the drag's own DESTINATION cell, not just
 * intermediates, which the earlier proof missed). A destroyed value only causes
 * zero net disruption if it exactly matches what's being conjured
 * (convertType) in aggregate across the whole path — a condition strong
 * enough that it's rarely satisfiable by construction, so proving safety
 * in closed form isn't the productive approach.
 *
 * Instead (per direct User steer: "why not find the best path that
 * fulfills --first-runes N" — search for it, verify it, don't just reason
 * about it): this returns several PLAUSIBLE candidate first drags (using
 * the target-alignment heuristic as a filter, not a guarantee), and
 * decomposeRearrangement tries each one for REAL — running the complete
 * decomposition and checking how many cells actually end up matching the
 * target — keeping whichever candidate empirically performs best. A
 * candidate here is a signal worth trying, not a proof.
 * @returns {Array<Array<{x,y}>>} up to `limit` candidate paths (each in
 *   "destination -> ... -> donor" BFS order, same convention as before)
 */
function enumerateCandidateFirstDrags(originalBoard, targetBoard, movableCells, convertType, limit = 12) {
  const w = originalBoard.width, h = originalBoard.height;
  const cellKey = (x, y) => y * w + x;
  const movableSet = new Set(movableCells.map(c => cellKey(c.x, c.y)));
  const candidates = [];

  for (const L of movableCells) {
    if (candidates.length >= limit) break;
    const needed = targetBoard.get(L.x, L.y);
    if (originalBoard.get(L.x, L.y) === needed) continue; // already correct, nothing to fix here
    const visited = new Set([cellKey(L.x, L.y)]);
    let frontier = [{x: L.x, y: L.y, path: [{x: L.x, y: L.y}]}];
    let found = false;
    while (frontier.length > 0 && !found) {
      const next = [];
      for (const node of frontier) {
        if (!(node.x === L.x && node.y === L.y) && originalBoard.get(node.x, node.y) === needed) {
          candidates.push(node.path);
          found = true;
          break;
        }
        for (const [dx, dy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
          const nx = node.x + dx, ny = node.y + dy;
          if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
          const key = cellKey(nx, ny);
          if (visited.has(key) || !movableSet.has(key)) continue;
          // Heuristic filter, NOT a safety guarantee (see doc above):
          // prefer routing through cells whose own target is already
          // convertType, since those are AT LEAST individually correct
          // afterward even though their ORIGINAL value is still lost.
          if (targetBoard.get(nx, ny) !== convertType) continue;
          visited.add(key);
          next.push({x: nx, y: ny, path: [...node.path, {x: nx, y: ny}]});
        }
      }
      frontier = next;
    }
  }
  return candidates;
}

/**
 * Decompose a target rearrangement into an executable SEQUENCE of separate
 * drags (排珠, RearrangeSolver's companion).
 *
 * Algorithm: prune cells in LEAF ORDER of a spanning tree over the movable
 * region (one tree per connected component). Removing a LEAF from a tree
 * never disconnects the rest of it — this is what guarantees termination
 * and correctness where a naive "lock in scan order" approach can strand a
 * cell whose donor becomes unreachable once the shrinking search graph
 * disconnects (caught live in this project's own testing before shipping:
 * a fixed row-major scan order locked cells whose donors later became
 * unreachable, leaving the replayed board with 10+ mismatched cells).
 *
 * INVARIANT (why every donor search below is guaranteed to succeed): at
 * every point, {board values among not-yet-pruned cells} as a MULTISET
 * equals {target values among not-yet-pruned cells}. True initially
 * (RearrangeSolver only performs swaps within a component, which conserves
 * the multiset) and preserved by induction — fixing a leaf L moves values
 * around ONLY among cells that remain not-yet-pruned (the donor's path),
 * then L (now matching its target) is removed from both sides equally.
 * So the needed value for the CURRENT leaf always exists among not-yet-
 * pruned cells, and since that set stays connected (leaf-pruning invariant)
 * a BFS search from the leaf is GUARANTEED to reach it.
 *
 * The BFS donor search itself uses the FULL grid-adjacency graph (not
 * restricted to tree edges) among not-yet-pruned cells, for shorter/more
 * natural drag paths than tree-only routing would give — the spanning tree
 * is used ONLY to decide a safe PROCESSING ORDER, not to constrain paths.
 *
 * --convert composition (2026-07-10, User-requested + User-confirmed
 * design): the touch-conversion card skill can be layered on top —
 * "only the FIRST drag converts, and the touched-rune count can be
 * infinite (--convert TYPE:max)". Only the first PHYSICAL drag actually
 * generated (not the first leaf processed — some leaves already match
 * their target and need no drag at all) applies `applyDragSwap`'s
 * conversion semantics to its own path: the picked-up rune (path[0], never
 * a swap DESTINATION) still always rides unconverted to the end, exactly
 * like single-drag mode. Because this happens strictly AFTER
 * RearrangeSolver already chose the target board, it is a pure EXECUTION
 * side-effect on top of an already-fixed plan — same "bonus, not a
 * requirement" model as single-drag --convert composing with --clear-all
 * the search never needs to know about it.
 *
 * Consequence for the leaf-pruning invariant above: forcing some of the
 * first drag's LEFT-BEHIND cells to convertType is a genuine rune-TYPE
 * change, which the multiset-conservation proof above assumed never
 * happens — so after the first drag, a LATER leaf's exact needed value may
 * no longer exist anywhere among not-yet-pruned cells (converted away).
 * bfsFindDonor returning null is therefore a real, expected outcome once
 * conversion is active (not "never happens" as in the no-convert case) —
 * handled by skipping that leaf's fix entirely (best-effort: it keeps
 * whatever value conversion left it with) rather than crashing.
 *
 * INTERNAL helper — not exported directly. `forcedFirstPath`, when
 * given, is executed as drag #1 with conversion applied (used by the
 * public `decomposeRearrangement` below to try several candidate first
 * drags and keep whichever performs best); when null, ordinary leaf-
 * pruning picks drag #1 naturally and conversion still applies to IT
 * (mandatory in the real game — never skipped, just not specially aimed).
 *
 * @param {Board} originalBoard the board before any drags
 * @param {Board} targetBoard RearrangeSolver's chosen final arrangement
 * @param {Array<{x,y}>} movableCells cells eligible to participate (same
 *   list RearrangeSolver.solve() returns — everything outside this set is
 *   assumed identical between originalBoard/targetBoard and is left alone)
 * @param {number|null} convertType rune type the first drag's touched
 *   (left-behind) cells convert to; null = no conversion (default)
 * @param {number} convertCount how many of the first drag's touches
 *   convert (1-indexed by touch order); may be Infinity for the whole drag
 * @param {Array<{x,y}>|null} forcedFirstPath optional candidate first-drag
 *   path (destination -> ... -> donor order) to try in place of ordinary
 *   leaf-pruning's own choice; null = no forcing
 * @returns {{drags: Array<{startX, startY, path: Array<{x,y}>, moves:
 *   string[]}>, board: Board}} `board` is the ACTUAL final board — equal to
 *   targetBoard when convertType is null, but DIFFERENT from it once
 *   conversion is active.
 */
function decomposeRearrangementOnce(originalBoard, targetBoard, movableCells, convertType, convertCount, forcedFirstPath) {
  const board = originalBoard.clone();
  const drags = [];
  const w = originalBoard.width, h = originalBoard.height;
  const cellKey = (x, y) => y * w + x;
  const dirName = (dx, dy) => dx === 1 ? 'right' : dx === -1 ? 'left' : dy === 1 ? 'down' : 'up';
  const movableSet = new Set(movableCells.map(c => cellKey(c.x, c.y)));
  const cellOf = new Map(movableCells.map(c => [cellKey(c.x, c.y), c]));

  // Spanning tree(s) via BFS from an arbitrary root per connected component
  // (a component here can only be entered from within — grid-adjacency
  // restricted to movableSet — so BFS naturally stays inside one component).
  // Built BEFORE any drags (including the pre-pass below) so `pruned`/
  // `degree` bookkeeping starts from one consistent structure and every
  // "this cell is done" event — whether from the pre-pass or the main
  // loop — goes through the SAME pruneCell() and stays correctly reflected.
  const treeAdj = new Map(movableCells.map(c => [cellKey(c.x, c.y), new Set()]));
  const seenForTree = new Set();
  for (const root of movableCells) {
    const rk = cellKey(root.x, root.y);
    if (seenForTree.has(rk)) continue;
    seenForTree.add(rk);
    const queue = [root];
    while (queue.length > 0) {
      const cur = queue.shift();
      const ck = cellKey(cur.x, cur.y);
      for (const [dx, dy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
        const nx = cur.x + dx, ny = cur.y + dy;
        if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
        const nk = cellKey(nx, ny);
        if (!movableSet.has(nk) || seenForTree.has(nk)) continue;
        seenForTree.add(nk);
        treeAdj.get(ck).add(nk);
        treeAdj.get(nk).add(ck);
        queue.push({x: nx, y: ny});
      }
    }
  }

  const pruned = new Set();
  const degree = new Map([...treeAdj].map(([k, nbrs]) => [k, nbrs.size]));
  const leaves = [];

  // Mark a cell DONE: remove it from further consideration (never a donor,
  // never an intermediate, never re-visited) and correctly propagate the
  // removal to the spanning tree's degree bookkeeping — this is the exact
  // step a bug omitted for the pre-pass's cells, letting a LATER
  // drag route straight through an already-fixed cell and destroy it. Both
  // the pre-pass and the main loop below call this SAME function so the
  // invariant ("not-yet-pruned cells' multiset === target's multiset over
  // not-yet-pruned cells") is maintained identically regardless of WHICH
  // mechanism fixed a given cell.
  const pruneCell = key => {
    pruned.add(key);
    for (const nk of treeAdj.get(key)) {
      if (pruned.has(nk)) continue;
      degree.set(nk, degree.get(nk) - 1);
      if (degree.get(nk) <= 1) leaves.push(nk);
    }
  };

  // if the caller (decomposeRearrangement's multi-candidate search)
  // supplied a specific FIRST drag to try, execute it here with conversion
  // applied, then pruneCell() every cell on its path (all of them end up
  // EXACTLY matching their target: donor+intermediates become
  // convertType, which is what their heuristic selection required; the
  // destination receives the donor's original value, which is what it
  // needed) — so none of them are revisited by the main loop below. If no
  // forcedFirstPath is given (either convertType is null, or the caller
  // is trying the "no forced choice" baseline candidate), this is a
  // no-op and the main loop's own first drag applies conversion instead
  // (see the `applyConvert` fallback below — conversion is mandatory in
  // the real game, never skipped, just possibly less carefully aimed).
  if (forcedFirstPath) {
    const dragPath = [...forcedFirstPath].reverse(); // forcedFirstPath: L -> ... -> donor; reverse so index0 = donor
    let cur = dragPath[0];
    const moves = [];
    for (let i = 1; i < dragPath.length; i++) {
      const nxt = dragPath[i];
      applyDragSwap(board, cur.x, cur.y, nxt.x, nxt.y, i, convertType, convertCount);
      moves.push(dirName(nxt.x - cur.x, nxt.y - cur.y));
      cur = nxt;
    }
    drags.push({startX: dragPath[0].x, startY: dragPath[0].y, path: dragPath, moves});
    for (const p of dragPath) pruneCell(cellKey(p.x, p.y));
  }

  const bfsFindDonor = (from, neededValue) => {
    const visited = new Set([cellKey(from.x, from.y)]);
    let frontier = [{x: from.x, y: from.y, path: [{x: from.x, y: from.y}]}];
    while (frontier.length > 0) {
      const next = [];
      for (const node of frontier) {
        if (!(node.x === from.x && node.y === from.y) && board.get(node.x, node.y) === neededValue) {
          return node.path;
        }
        for (const [dx, dy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
          const nx = node.x + dx, ny = node.y + dy;
          if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
          const key = cellKey(nx, ny);
          if (visited.has(key) || pruned.has(key) || !movableSet.has(key)) continue;
          visited.add(key);
          next.push({x: nx, y: ny, path: [...node.path, {x: nx, y: ny}]});
        }
      }
      frontier = next;
    }
    // Without conversion this is provably unreachable (invariant above);
    // WITH conversion (convertType !== null) it's a real, expected outcome
    // once the pre-pass drag converted away the last supply of a value —
    // the caller treats null as "skip this leaf, best-effort".
    return null;
  };

  for (const [k, d] of degree) { if (d <= 1 && !pruned.has(k)) leaves.push(k); }
  while (leaves.length > 0) {
    const lk = leaves.pop();
    if (pruned.has(lk)) continue;
    const leaf = cellOf.get(lk);
    if (board.get(leaf.x, leaf.y) !== targetBoard.get(leaf.x, leaf.y)) {
      const needed = targetBoard.get(leaf.x, leaf.y);
      const path = bfsFindDonor(leaf, needed);
      if (path !== null) {
        // path runs leaf -> ... -> donor; reverse so index0 = donor (drag
        // start) and the drag ends AT the leaf, delivering donor's value
        // there via the same swap-chain semantics used everywhere else.
        // FALLBACK conversion: conversion is MANDATORY in the real game
        // (not skippable) — if no forcedFirstPath was supplied or it
        // didn't fully resolve here (drags.length still 0), this loop's
        // own first constructed drag must still apply it, exactly like
        // the original behavior, accepting whatever disruption
        // follows (the caller tries several forced candidates
        // specifically to avoid landing here with a bad outcome, but this
        // fallback always exists as the floor).
        const applyConvert = convertType !== null && drags.length === 0;
        const dragPath = [...path].reverse();
        let cur = dragPath[0];
        const moves = [];
        for (let i = 1; i < dragPath.length; i++) {
          const nxt = dragPath[i];
          if (applyConvert) applyDragSwap(board, cur.x, cur.y, nxt.x, nxt.y, i, convertType, convertCount);
          else board.swap(cur.x, cur.y, nxt.x, nxt.y);
          moves.push(dirName(nxt.x - cur.x, nxt.y - cur.y));
          cur = nxt;
        }
        drags.push({startX: dragPath[0].x, startY: dragPath[0].y, path: dragPath, moves});
      }
    }
    pruneCell(lk);
  }
  return {drags, board};
}

/**
 * Decompose a target rearrangement into an executable SEQUENCE of separate
 * drags (排珠, RearrangeSolver's companion) — public entry point.
 *
 * --convert composition (2026-07-11, User-requested + User-steered:
 * "why don't make it like, what is the best path of first-convert-N that
 * will make the board fulfill {demand}... is it not possible? or too much
 * combination?"): when convertType is active, an EARLIER version of this
 * tried to derive a "provably safe" first drag in closed form — that
 * had a genuine math error (see enumerateCandidateFirstDrags' doc: forcing
 * a cell to convertType destroys its original value even at the drag's
 * OWN destination, which the earlier proof missed) and made results WORSE
 * on live testing, not better. Direct search-and-verify, per the
 * User's own suggestion, replaced it: try several PLAUSIBLE candidate
 * first drags (`enumerateCandidateFirstDrags`, capped at `limit`) PLUS the
 * "no forced choice" baseline (ordinary leaf-pruning picks drag #1
 * naturally), run the COMPLETE decomposition for each, and keep whichever
 * candidate leaves the FEWEST cells mismatched against the target board —
 * a demand-agnostic proxy (this function doesn't know or care whether the
 * caller wants --first-runes/--clear-all/anything else; fewer mismatches
 * is strictly better for ANY of them) computed by direct comparison, not
 * reasoned about abstractly. This is NOT exhaustive (bounded by `limit`
 * candidates, each individually O(cells) to decompose — fast, ~30 cells
 * max, so trying a dozen costs nothing noticeable) and is NOT guaranteed
 * to find a zero-disruption drag if none exists among the candidates
 * tried — but it can never do WORSE than the baseline (that
 * baseline is always one of the candidates), and empirically recovers the
 * full target whenever a workable first drag exists among the ones tried.
 *
 * @param {Board} originalBoard the board before any drags
 * @param {Board} targetBoard RearrangeSolver's chosen final arrangement
 * @param {Array<{x,y}>} movableCells cells eligible to participate
 * @param {number|null} convertType rune type the first drag's touched
 *   (left-behind) cells convert to; null = no conversion (default)
 * @param {number} convertCount how many of the first drag's touches
 *   convert (1-indexed by touch order); may be Infinity for the whole drag
 * @returns {{drags: Array<{startX, startY, path: Array<{x,y}>, moves:
 *   string[]}>, board: Board}} `board` is the ACTUAL final board — equal to
 *   targetBoard when convertType is null, but DIFFERENT from it once
 *   conversion is active. Callers doing any post-decomposition demand
 *   check (--clear-all, --want-group, etc.) must use THIS board, never
 *   targetBoard, or they'd be checking an arrangement that no longer
 * exists after real conversion happened.
 */
function decomposeRearrangement(originalBoard, targetBoard, movableCells, convertType = null, convertCount = 0) {
  if (convertType === null || convertCount <= 0) {
    return decomposeRearrangementOnce(originalBoard, targetBoard, movableCells, convertType, convertCount, null);
  }
  // limit = 12: each decomposeRearrangementOnce call is O(cells^2) worst
  // case (leaf-pruning's own donor search, per leaf), so trying
  // movableCells.length (up to 30) candidates costs O(cells^3) per
  // decomposeRearrangement call — cheap for ONE call, but compounds badly
  // across a test suite exercising this path repeatedly (measured live:
  // raising this to movableCells.length blew verify.js's runtime from
  // seconds to 4+ minutes with ZERO correctness benefit — the earlier
  // solveRearrangeConvertAware now supersedes this function as the
  // GUARANTEED-correct path for anything that truly needs the exact
  // target; this internal search stays a cheap best-effort fallback).
  const candidatePaths = enumerateCandidateFirstDrags(originalBoard, targetBoard, movableCells, convertType, 12);
  const attempts = [null, ...candidatePaths]; // null = "no forced first drag" baseline, always tried
  let best = null, bestMismatches = Infinity;
  for (const candidate of attempts) {
    const attempt = decomposeRearrangementOnce(originalBoard, targetBoard, movableCells, convertType, convertCount, candidate);
    let mismatches = 0;
    for (let y = 0; y < targetBoard.height; y++) {
      for (let x = 0; x < targetBoard.width; x++) {
        if (attempt.board.get(x, y) !== targetBoard.get(x, y)) mismatches++;
      }
    }
    if (mismatches < bestMismatches) { bestMismatches = mismatches; best = attempt; }
    if (mismatches === 0) break; // perfect match — can't do better
  }
  return best;
}

/**
 * Constructive full/partial-coverage planner for 排珠 rearrangement mode
 * (2026-07-11, User-requested: "TargetPlanner works for RearrangeSolver
 * also... so we can achieve --first-runes 30"). Unlike TargetPlanner (single-
 * drag mode), this planner does NOT need to approximately ROUTE toward a
 * target — decomposeRearrangement can realize ANY constructed permutation of
 * a movable component's runes EXACTLY (the leaf-pruning guarantee), so the
 * only real work is CONSTRUCTION: given the runes actually present in a
 * connected movable component, tile as much of it as possible into valid
 * same-color runs (>=minRun per color), then verify the assembled candidate
 * board with an independent BoardSimulator.resolve() against every active
 * demand — same "construct plausible candidates, verify independently,
 * reject if it doesn't hold up" discipline as every other planner in this
 * codebase (TargetPlanner's routeToTarget verification).
 *
 * Escalation trigger (phone/autospin.js): invoked ONLY when RearrangeSolver's
 * own beam search over swaps misses an active demand (minFirstCombos/
 * minFirstAttrCombos/minFirstRunes threshold, clearTypes, firstWaveHaveTypes)
 * — mirrors the existing single-drag escalation pattern (DoraSolver misses
 * -> TargetPlanner escalates).
 *
 * KNOWN LIMITATIONS (v1, documented rather than silently over-claimed):
 * - Single DETERMINISTIC construction attempt per call, not an exhaustive
 *   search over many candidate tilings — `tileComponent`'s backtracking DOES
 *   explore alternatives internally (bounded by `maxAttempts`) to maximize
 *   coverage, but the overall planner does not retry with different
 *   heuristics/orderings if the one candidate it builds fails verification.
 * - Per-component construction is INDEPENDENT: a clearTypes/firstWaveHave
 *   demand whose runes are split across multiple disconnected movable
 *   components (a NO_SWAP wall) is verified GLOBALLY (correctly rejected if
 *   truly unsatisfiable) but not jointly OPTIMIZED across components — each
 *   component just greedily maximizes its own coverage, biased to prioritize
 *   clearTypes/firstWaveHaveTypes colors first when choosing what to place.
 * - exactFirstRunes with a target BELOW the full board size is not
 *   specifically aimed for (the tiler maximizes coverage, which can overshoot
 *   a below-maximum exact target) — fails safe (verification correctly
 *   rejects overshoot) but won't succeed in that specific case in v1. At the
 *   board's own cell count (e.g. --first-runes 30 on a 30-cell board) there
 *   is no overshoot possible, so this gap doesn't affect the motivating case.
 * - `reason: 'coverage-search-missed'` means the ONE constructed candidate
 *   didn't verify — NOT a proof of infeasibility (unlike TargetPlanner's
 *   'no-feasible-target', which IS a proof). Don't conflate the two in UX
 *   copy; see phone/autospin.js's escalation-failure log wording.
 * - priorityCells (DoraSolver's first-wave-priority weight bonus, used for
 *   electric/iced runes) is not threaded through --rearrange at all yet (a
 * pre-existing gap, not new to this planner) — not addressed here.
 */
class RearrangeCoveragePlanner {
  constructor(board, options = {}) {
    this.board = board;
    this.sealedColumns = options.sealedColumns ?? [];
    this.flags = options.flags ?? null;
    this.twoMatch = options.twoMatch ?? null;
    this.noSolvableTypes = [...new Set(options.noSolvableTypes ?? [])];
    this.firstWaveNoTypes = [...new Set(options.firstWaveNoTypes ?? [])];
    this.firstWaveHaveTypes = [...new Set(options.firstWaveHaveTypes ?? [])];
    this.reserveTypes = [...new Set(options.reserveTypes ?? [])];
    this.clearTypes = [...new Set(options.clearTypes ?? [])];
    this.hazardPositions = options.hazardPositions
      ? new Set(options.hazardPositions.map(p => p.x * 10 + p.y)) : null;
    this.wantGroupType = options.wantGroupType ?? null;
    this.wantGroupSize = options.wantGroupSize ?? 0;
    this.minFirstRunes = options.minFirstRunes ?? 0;
    this.exactFirstRunes = options.exactFirstRunes ?? false;
    // Default raised 50000->300000 after live testing: an uneven
    // color distribution (5,6,6,6,4,3 across 30 cells) needed up to ~730K
    // attempts on an unlucky restart, but as few as ~24K on a lucky one —
    // search speed is ~1us/attempt (measured), so 300000 stays well under
    // a second even in the worst observed case, while catching meaningfully
    // harder boards than the original budget could.
    this.maxAttempts = options.coverageMaxAttempts ?? 300000;
    this.verbose = options.verbose ?? false;

    this.clearTypeTotals = Array(6).fill(0);
    if (this.clearTypes.length > 0) {
      for (let y = 0; y < board.height; y++) {
        for (let x = 0; x < board.width; x++) {
          const bt = baseType(board.get(x, y));
          if (bt >= 0 && bt < FROZEN) this.clearTypeTotals[bt]++;
        }
      }
    }
  }

  flag(x, y) { return this.flags === null ? 0 : this.flags[y][x]; }
  dissolvable(x, y) { return !this.sealedColumns.includes(x) && (this.flag(x, y) & CELL_FLAGS.NO_DISSOLVE) === 0; }
  minRunOf(t) { const twos = BoardSimulator.twosIn(1, this.twoMatch); return twos && [...twos].includes(t) ? 2 : 3; }   // work order 168: this planner tiles the FIRST batch

  /** Priority order for trying colors at each cell: clearTypes first (need
   * FULL consumption, so use them eagerly), then firstWaveHaveTypes (need
   * >=1 placed), then everything else — the "rest" bucket is shuffled per
   * `seed` (Fisher-Yates over a seeded LCG, so restarts in solve() get
   * genuinely different orderings without touching Math.random, keeping
   * the whole planner deterministic given a seed). Heuristic ordering, not
   * a guarantee — see class doc's KNOWN LIMITATIONS. */
  colorTryOrder(seed = 0) {
    const priority = [...this.clearTypes, ...this.firstWaveHaveTypes.filter(t => !this.clearTypes.includes(t))];
    const rest = [0, 1, 2, 3, 4, 5].filter(t => !priority.includes(t));
    let s = seed + 1;
    const rand = () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; };
    for (let i = rest.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1));
      [rest[i], rest[j]] = [rest[j], rest[i]];
    }
    return [...priority, ...rest];
  }

  /**
   * Backtracking tiler for ONE connected movable component. The FIRST
   * uncovered cell in row-major scan order can only be covered by a shape
   * where it is that shape's OWN row-major-earliest cell (any shape using
   * earlier cells would need them still uncovered, contradicting "first
   * uncovered") — so only two DIRECTIONS need trying per cell (rightward,
   * downward), each tried at two LENGTHS per usable color: the color's own
   * minRun, and however much of that color's remaining supply the eligible
   * strip can hold (so a count that isn't a multiple of minRun, e.g. 5
   * remaining with minRun=3, can still be fully consumed by one 5-run
   * instead of stranding a leftover 2).
   * Depth-first with an early exit once `target` cells are covered, and a
   * hard `maxAttempts` DFS-call budget as a safety valve on boards where no
   * good tiling is quickly reachable. `dirOrder`/`colorOrder` let `solve()`
   * run several DIFFERENTLY-ORDERED restarts (see solve()'s doc) — a fixed
   * "always try rightward before downward" order can exhaustively fail
   * every row-based tiling attempt (burning the whole attempts budget on
   * dead ends) before ever trying a column-based one that would succeed
   * immediately; e.g. 5-per-color on a 5-tall board tiles trivially as one
   * color per COLUMN, but a right-first search may never reach it in
   * budget. Caught live in this project's own pre-ship testing.
   * @returns {{covered: Map<cellKey, type>|null, coveredCount: number,
   *   attempts: number}} cellKey = x*10+y (matches this file's existing
   *   hazardPositions/curse convention); a covered value of -1 means "left
   *   as original, not part of any planned run".
   */
  tileComponent(dissolvableCells, availCounts, dirOrder = [[1, 0], [0, 1]], colorOrder = null) {
    const w = this.board.width, h = this.board.height;
    const eligible = new Set(dissolvableCells.map(c => c.x * 10 + c.y));
    const remaining = availCounts.slice();
    const covered = new Map();
    const sorted = [...dissolvableCells].sort((a, b) => a.y - b.y || a.x - b.x);
    if (colorOrder === null) colorOrder = this.colorTryOrder();
    const target = Math.min(this.minFirstRunes || Infinity, dissolvableCells.length);
    let attempts = 0;
    let best = null, bestCount = -1;

    const inEligible = (x, y) => eligible.has(x * 10 + y) && !covered.has(x * 10 + y);
    const usableColor = t => !this.firstWaveNoTypes.includes(t) && !this.noSolvableTypes.includes(t);
    const firstUncovered = () => sorted.find(c => !covered.has(c.x * 10 + c.y)) ?? null;
    const coveredCountNow = () => { let n = 0; for (const v of covered.values()) if (v !== -1) n++; return n; };
    const recordIfBest = () => {
      const n = coveredCountNow();
      if (n > bestCount) { bestCount = n; best = new Map(covered); }
      return n;
    };

    const dfs = () => {
      attempts++;
      if (attempts > this.maxAttempts) return;
      const cell = firstUncovered();
      if (cell === null) { recordIfBest(); return; }
      if (recordIfBest() >= target) return;
      for (const dir of dirOrder) {
        // Full eligible strip from `cell` in this direction (not capped at
        // 3) — needed so a color can be placed as a run LONGER than its own
        // minRun when that's what actually consumes its remaining supply
        // cleanly (see the two-length-candidate loop below).
        const strip = [];
        for (let k = 0; ; k++) {
          const nx = cell.x + dir[0] * k, ny = cell.y + dir[1] * k;
          if (nx < 0 || nx >= w || ny < 0 || ny >= h || !inEligible(nx, ny)) break;
          strip.push({x: nx, y: ny});
        }
        for (const t of colorOrder) {
          if (!usableColor(t)) continue;
          const need = this.minRunOf(t);
          if (strip.length < need || remaining[t] < need) continue;
          // Two length candidates: the type's OWN minRun (current behavior),
          // and "consume everything this color has left" (fixes the common
          // case of a remaining count that ISN'T a multiple of minRun — a
          // board with exactly 5 of a color and minRun=3 could only place
          // ONE 3-run and strand 2 leftover cells forever; a single 5-run
          // uses all 5 cleanly, since any run length >=minRun is a valid
          // dissolving group). Set dedups when they're equal.
          const maxLen = Math.min(strip.length, remaining[t]);
          // maxLen FIRST: for full-coverage tiling, consuming ALL
          // remaining supply of a color in one run is almost always better
          // than the minimum-length run — trying `need` first commits to a
          // short run and recurses deep into that choice (leaving an
          // unusable remainder for THIS color) before ever backtracking to
          // try the clean maxLen alternative, which can exhaust the whole
          // attempts budget on the worse option first.
          for (const len of new Set([maxLen, need])) {
            const shape = strip.slice(0, len);
            shape.forEach(p => covered.set(p.x * 10 + p.y, t));
            remaining[t] -= len;
            dfs();
            shape.forEach(p => covered.delete(p.x * 10 + p.y));
            remaining[t] += len;
            if (attempts > this.maxAttempts || bestCount >= target) return;
          }
        }
      }
      covered.set(cell.x * 10 + cell.y, -1);
      dfs();
      covered.delete(cell.x * 10 + cell.y);
    };

    dfs();
    return {covered: best, coveredCount: Math.max(bestCount, 0), attempts};
  }

  /**
   * Construct one candidate board covering every movable component, then
   * verify it independently via BoardSimulator.resolve against every active
   * demand.
   * @returns {{solution: {board, score, comboCount, firstCombos,
   *   firstAttrCombos, firstRunes, firstClearedByType, chains,
   *   movableCells}|null, reason: 'ok'|'coverage-search-missed',
   *   attempts: number}}
   */
  solve() {
    const components = computeMovableComponents(this.board, this.flags);
    const candidate = this.board.clone();
    const movableCells = components.flat();
    let totalAttempts = 0;

    // Direction/color-order restarts: a single fixed exploration
    // order can exhaustively fail every tiling reachable in that order
    // (burning the whole attempts budget) before ever trying an order that
    // succeeds immediately — e.g. always-rightward-first search can miss a
    // trivial one-color-per-COLUMN tiling. Each restart gets an even slice
    // of maxAttempts (so total work stays bounded); stops early the moment
    // any restart reaches full target coverage.
    const RESTART_DIR_ORDERS = [[[1, 0], [0, 1]], [[0, 1], [1, 0]]];
    const RESTART_SEEDS = [0, 1, 2, 3, 4, 5];
    const restarts = [];
    for (const dirOrder of RESTART_DIR_ORDERS) for (const seed of RESTART_SEEDS) restarts.push({dirOrder, seed});
    const perRestartBudget = Math.max(1000, Math.floor(this.maxAttempts / restarts.length));

    for (const comp of components) {
      if (comp.length < 3) continue; // can't form any run here regardless
      const dissolvableCells = comp.filter(c => this.dissolvable(c.x, c.y));
      const availCounts = Array(6).fill(0);
      for (const c of comp) {
        const bt = baseType(this.board.get(c.x, c.y));
        if (bt >= 0 && bt < FROZEN) availCounts[bt]++;
      }
      const target = Math.min(this.minFirstRunes || Infinity, dissolvableCells.length);
      const savedMaxAttempts = this.maxAttempts;
      this.maxAttempts = perRestartBudget;
      let covered = null, bestCoveredCount = -1, componentAttempts = 0;
      for (const {dirOrder, seed} of restarts) {
        const colorOrder = this.colorTryOrder(seed);
        const attempt = this.tileComponent(dissolvableCells, availCounts, dirOrder, colorOrder);
        componentAttempts += attempt.attempts;
        if (attempt.coveredCount > bestCoveredCount) { bestCoveredCount = attempt.coveredCount; covered = attempt.covered; }
        if (bestCoveredCount >= target) break;
      }
      this.maxAttempts = savedMaxAttempts;
      const attempts = componentAttempts;
      totalAttempts += attempts;
      if (!covered) continue; // nothing placeable in this component; leave as-is

      const leftoverCounts = availCounts.slice();
      const assignedCells = new Set();
      for (const [key, t] of covered) {
        if (t === -1) continue;
        const x = Math.floor(key / 10), y = key % 10;
        candidate.set(x, y, t);
        assignedCells.add(key);
        leftoverCounts[t]--;
      }
      // Greedy geometric anti-adjacency leftover fill (a round-robin
      // fill was tried first and FAILED live in this project's own testing:
      // a firstWaveNoTypes color, being 100% excluded from deliberate
      // placement, ends up as the OVERWHELMING majority of the leftover
      // pool once other leftover types run out, and round-robin naturally
      // goes monotone at the tail — worse, `comp`'s array order comes from
      // BFS traversal, not row-major, so "adjacent in the array" doesn't
      // even mean "adjacent on the board", making interleaving by array
      // position meaningless as an anti-adjacency defense in the first
      // place). Fixed by checking REAL board (x,y) adjacency: process
      // leftover cells in row-major order, and for each one pick any pool
      // type that would NOT complete a run of length >= that type's own
      // minRun with cells already placed (deliberately-tiled OR earlier-
      // filled-leftover) immediately left/right/up/down of it.
      const leftoverCells = comp.filter(c => !assignedCells.has(c.x * 10 + c.y))
        .sort((a, b) => a.y - b.y || a.x - b.x);
      const pool = [];
      for (let t = 0; t < 6; t++) for (let n = 0; n < leftoverCounts[t]; n++) pool.push(t);
      const w2 = this.board.width, h2 = this.board.height;
      const runLenFrom = (x, y, dx, dy, t) => {
        let n = 0, cx = x - dx, cy = y - dy;
        while (cx >= 0 && cx < w2 && cy >= 0 && cy < h2 && candidate.get(cx, cy) === t) { n++; cx -= dx; cy -= dy; }
        return n;
      };
      for (const c of leftoverCells) {
        let chosenIdx = 0; // fallback if no safe choice exists (rare)
        for (let i = 0; i < pool.length; i++) {
          const t = pool[i];
          const need = this.minRunOf(t);
          const horiz = 1 + runLenFrom(c.x, c.y, 1, 0, t) + runLenFrom(c.x, c.y, -1, 0, t);
          const vert = 1 + runLenFrom(c.x, c.y, 0, 1, t) + runLenFrom(c.x, c.y, 0, -1, t);
          if (horiz < need && vert < need) { chosenIdx = i; break; }
        }
        const t = pool.splice(chosenIdx, 1)[0];
        candidate.set(c.x, c.y, t);
      }
    }

    const sim = BoardSimulator.resolve(candidate, {
      sealedColumns: this.sealedColumns, flags: this.flags, twoMatch: this.twoMatch,
      noSolvableTypes: this.noSolvableTypes, hazardPositions: this.hazardPositions,
      reserveTypes: this.reserveTypes.length > 0 ? this.reserveTypes : null,
    });
    const ok = !sim.hazardViolated && !sim.shieldViolated && !sim.reserveViolated && !sim.curseViolated
      && this.clearTypes.every(t => sim.firstClearedByType[t] >= this.clearTypeTotals[t])
      && this.firstWaveNoTypes.every(t => sim.firstClearedByType[t] === 0)
      && this.firstWaveHaveTypes.every(t => sim.firstClearedByType[t] > 0)
      && (this.minFirstRunes === 0 || (this.exactFirstRunes ? sim.firstRunes === this.minFirstRunes : sim.firstRunes >= this.minFirstRunes));

    if (!ok) return {solution: null, reason: 'coverage-search-missed', attempts: totalAttempts};
    return {
      solution: {
        board: candidate, score: sim.totalCombos * 4, comboCount: sim.totalCombos,
        firstCombos: sim.firstCombos, firstAttrCombos: sim.firstAttrCombos,
        firstRunes: sim.firstRunes, firstClearedByType: sim.firstClearedByType,
        chains: sim.chains, movableCells,
      },
      reason: 'ok', attempts: totalAttempts,
    };
  }
}

/**
 * Generate candidate FIRST-DRAG conversion corridors for --rearrange +
 * --convert (2026-07-11, User-requested: "guarantee perfection —
 * teach the solver to build a target that already accounts for the forced
 * conversion from the start", explicitly accepted as bigger than,
 * correctness prioritized over speed for v1).
 *
 * Each candidate is a straight-line path [p0 (donor/start), p1, ..., pm
 * (destination)] — DONOR-FIRST order (the natural order to generate one;
 * note this is the OPPOSITE of decomposeRearrangementOnce's internal
 * "destination->donor" BFS convention — reverse before use there).
 * Diversity over exhaustiveness: for each potential start cell and each of
 * 4 directions, tries several representative lengths (not every possible
 * length), capped at `maxCandidates` total — each candidate requires a
 * FULL fresh solve to evaluate (solveRearrangeConvertAware), so candidate
 * COUNT directly drives wall time; this is the knob to tune once
 * correctness is confirmed (User-confirmed: optimize speed after it works).
 */
function enumerateConversionCandidates(board, movableCells, maxCandidates = 24) {
  const w = board.width, h = board.height;
  const cellKey = (x, y) => y * w + x;
  const movableSet = new Set(movableCells.map(c => cellKey(c.x, c.y)));
  const candidates = [];
  const LENGTHS = [1, 2, 3, 5, 8, 13, Infinity];
  const DIRS = [[1, 0], [-1, 0], [0, 1], [0, -1]];
  for (const start of movableCells) {
    for (const dir of DIRS) {
      let maxLen = 0, cx = start.x, cy = start.y;
      while (true) {
        const nx = cx + dir[0], ny = cy + dir[1];
        if (nx < 0 || nx >= w || ny < 0 || ny >= h || !movableSet.has(cellKey(nx, ny))) break;
        maxLen++; cx = nx; cy = ny;
      }
      if (maxLen === 0) continue;
      const triedLens = new Set();
      for (const L of LENGTHS) {
        const len = L === Infinity ? maxLen : Math.min(L, maxLen);
        if (len < 1 || triedLens.has(len)) continue;
        triedLens.add(len);
        const path = [{x: start.x, y: start.y}];
        let px = start.x, py = start.y;
        for (let i = 0; i < len; i++) { px += dir[0]; py += dir[1]; path.push({x: px, y: py}); }
        candidates.push(path);
        if (candidates.length >= maxCandidates) return candidates;
      }
    }
  }
  return candidates;
}

/**
 * Construct the board that results from applying a conversion candidate's
 * FORCED FIRST DRAG — i.e. what the board looks like immediately
 * after drag #1, before any further (unrestricted, freely re-plannable)
 * drags. Matches applyDragSwap's real mechanics exactly: every cell in the
 * path EXCEPT THE LAST becomes convertType — the drag's own donor/start
 * cell IS forced too, a detail the original (flawed) proof missed,
 * — and the LAST cell (destination) receives the donor's ORIGINAL
 * value, carried through unconverted.
 * @param {Array<{x,y}>} path donor-first order, as enumerateConversionCandidates returns
 */
function buildConvertedBoard(originalBoard, path, convertType) {
  const board = originalBoard.clone();
  const donorValue = originalBoard.get(path[0].x, path[0].y);
  for (let i = 0; i < path.length - 1; i++) board.set(path[i].x, path[i].y, convertType);
  board.set(path[path.length - 1].x, path[path.length - 1].y, donorValue);
  return board;
}

/**
 * UPPER bound on how many runes ANY single first wave can dissolve on any
 * rearrangement of `board` (speed pass for solveRearrangeConvertAware —
 * the firstRunes sibling of computeMaxFirstCombosBound). Two independent
 * caps, both deliberately OVERESTIMATE-safe (the bound may exceed what is
 * actually reachable, but must never undercut it — pruning correctness
 * depends only on that direction):
 *   - color cap: a color whose dissolvable-rune count is below its minimum
 *     run length (3, or 2 for twoMatch types) can never dissolve AT ALL, so
 *     it contributes 0; otherwise it contributes its full count (geometry
 *     ignored — overestimate-safe). Excluded from counts entirely: FROZEN
 *     and cursed runes (never dissolve, per-rune), noSolvableTypes, and
 *     firstWaveNoTypes (may not dissolve in wave 1 — which is exactly the
 *     wave firstRunes measures).
 *   - position cap: cells where dissolution can never HAPPEN (sealed
 *     columns, NO_DISSOLVE flags, hazardPositions) don't count as
 *     dissolution room, no matter what rune is rearranged into them.
 * The shield survivor-floor is deliberately NOT modeled (it could
 * only LOWER the true maximum — ignoring it keeps the bound an
 * overestimate, just a slightly looser one).
 */
function computeMaxFirstRunesBound(board, options = {}) {
  const sealedColumns = options.sealedColumns ?? [];
  const flags = options.flags ?? null;
  const twoMatch = BoardSimulator.twosIn(1, options.twoMatch);   // work order 168: the first batch
  const firstWaveNoTypes = options.firstWaveNoTypes ?? [];
  const noSolvableTypes = options.noSolvableTypes ?? [];
  const hazardKeys = options.hazardPositions ? new Set(options.hazardPositions.map(p => p.x * 10 + p.y)) : null;
  const flag = (x, y) => flags === null ? 0 : flags[y][x];
  const counts = Array(6).fill(0);
  let resolvableCells = 0;
  for (let y = 0; y < board.height; y++) {
    for (let x = 0; x < board.width; x++) {
      const v = board.get(x, y);
      const t = baseType(v);
      if (v >= 0 && v !== FROZEN && !isCursed(v)
          && !noSolvableTypes.includes(t) && !firstWaveNoTypes.includes(t)) counts[t]++;
      if (!sealedColumns.includes(x) && (flag(x, y) & CELL_FLAGS.NO_DISSOLVE) === 0
          && (hazardKeys === null || !hazardKeys.has(x * 10 + y))) resolvableCells++;
    }
  }
  const colorBound = counts.reduce((s, c, t) =>
    s + (c >= ((twoMatch && twoMatch.includes(t)) ? 2 : 3) ? c : 0), 0);
  return Math.min(colorBound, resolvableCells);
}

/**
 * Order conversion candidates for solveRearrangeConvertAware's loop:
 * compute each candidate's post-conversion firstRunes bound (cheap — a
 * board clone + one 30-cell count, vs the FULL RearrangeSolver +
 * RearrangeCoveragePlanner solve the loop pays per candidate) and sort
 * best-bound-first. Two payoffs, both pure speed (result quality can only
 * improve — see the skip proof in solveRearrangeConvertAware's loop):
 * satisfiable demands hit their early-exit sooner (the corridor that
 * repairs a stranded minority color is exactly the one with the highest
 * bound), and unsatisfiable ones let the loop's bound-vs-best skip prune
 * nearly every candidate without solving it.
 * @returns {Array<{path, bound}>} sorted by bound descending
 */
function orderConversionCandidatesByBound(board, candidatePaths, options) {
  return candidatePaths
    .map(path => ({path, bound: computeMaxFirstRunesBound(buildConvertedBoard(board, path, options.convertType), options)}))
    .sort((a, b) => b.bound - a.bound);
}

/**
 * Convert-AWARE joint solver for --rearrange + --convert (2026-07-11
 * — supersedes the earlier "choose target, then patch first-drag around it"
 * approach, which exhaustive testing PROVED has a real ceiling: since a
 * target chosen ignorant of conversion may structurally have no
 * compatible first drag at all, no amount of first-drag cleverness can
 * always recover it).
 *
 * Reframing (User-proposed direction, directly implemented): drags AFTER
 * the first are completely unrestricted (the earlier full-permutation
 * guarantee) — so conversion isn't a disruption to route around, it's
 * simply part of the STARTING POSITION for target selection. For each
 * candidate first-drag corridor (enumerateConversionCandidates), build the
 * board that results from applying it for real (buildConvertedBoard), and
 * run a COMPLETELY FRESH solve (RearrangeSolver, escalating to
 * RearrangeCoveragePlanner exactly like the ordinary no-convert path) for
 * the requested demand STARTING FROM that post-conversion board. Whichever
 * conversion candidate's fresh solve best satisfies the demand is kept.
 *
 * GUARANTEE: the kept result is EXACTLY realizable with zero further risk
 * — the chosen first drag is executed for real (converting exactly what
 * buildConvertedBoard simulated), and everything after it is a NORMAL,
 * conversion-free decomposeRearrangement call, so the ORIGINAL leaf-
 * pruning proof applies without any of the earlier caveats (no later drag
 * can ever be starved of a value that conversion consumed, because the
 * "available supply" for phase 2 IS exactly the post-conversion board by
 * construction, not an aspiration about it).
 *
 * COST (speed pass, 2026-07-12 — the pass the original
 * correctness-first version explicitly deferred): a full solve (cheap
 * RearrangeSolver pass, sometimes an expensive RearrangeCoveragePlanner
 * escalation, measured up to ~36s/candidate live on beam 160/steps 60)
 * still runs per candidate TRIED, but candidates are now bound-ordered
 * (orderConversionCandidatesByBound) and bound-pruned (see the loop) when
 * a minFirstRunes demand is present, so satisfiable demands early-exit on
 * one of the first candidates and infeasible ones skip nearly the whole
 * list. Without a minFirstRunes demand nothing is pruned (the bound says
 * nothing about combo-count demands) — only the ordering applies.
 *
 * @param {Board} board the ORIGINAL board (before any drags)
 * @param {object} options same shape RearrangeSolver/RearrangeCoveragePlanner
 *   accept (sealedColumns, flags, twoMatch, clearTypes, minFirstRunes,
 *   exactFirstRunes, etc.) PLUS `convertType`/`convertCount` (required —
 *   this function assumes conversion IS active; callers should use the
 *   ordinary RearrangeSolver+decomposeRearrangement path when it isn't)
 *   and optional `conversionCandidates` (candidate count, default 24).
 * @returns {{drags: Array<{startX,startY,path,moves}>, board: Board,
 *   engine: string, movableCells: Array<{x,y}>}}
 */
function solveRearrangeConvertAware(board, options = {}) {
  const movableCells = computeMovableComponents(board, options.flags ?? null).flat();
  const convertType = options.convertType;
  const convertCount = options.convertCount ?? Infinity;
  const maxCandidates = options.conversionCandidates ?? 24;
  const candidates = orderConversionCandidatesByBound(board,
    enumerateConversionCandidates(board, movableCells, maxCandidates), options);

  const clearTotals = t => board.grid.reduce((n, row) => n + row.filter(v => v >= 0 && v !== FROZEN && baseType(v) === t).length, 0);
  const demandMissed = sim =>
    ((options.minFirstCombos ?? 0) > 0 && (options.exactFirstCombos ? sim.firstCombos !== options.minFirstCombos : sim.firstCombos < options.minFirstCombos)) ||
    ((options.minFirstAttrCombos ?? 0) > 0 && (options.exactFirstAttrCombos ? sim.firstAttrCombos !== options.minFirstAttrCombos : sim.firstAttrCombos < options.minFirstAttrCombos)) ||
    ((options.minFirstRunes ?? 0) > 0 && (options.exactFirstRunes ? sim.firstRunes !== options.minFirstRunes : sim.firstRunes < options.minFirstRunes)) ||
    (options.clearTypes ?? []).some(t => sim.firstClearedByType[t] < clearTotals(t)) ||
    (options.firstWaveHaveTypes ?? []).some(t => sim.firstClearedByType[t] === 0);

  // speed pass (2026-07-12, live-profiled): on the User's real 370s
  // ABORT board, the per-candidate cost split was RearrangeSolver ~31-35s
  // (the caller's rearrangeBeamWidth/rearrangeMaxSteps apply INSIDE every
  // candidate solve) vs RearrangeCoveragePlanner ~0.4s — and on the
  // success board it was the PLANNER, not the beam, that produced the
  // winning full-clear. So for rune-count demands (minFirstRunes > 0):
  //   1. planner runs FIRST per candidate (cheap, and its solutions are
  //      exactly realizable) — if it satisfies the demand, the expensive
  //      beam never runs at all;
  //   2. a candidate whose bound proves the demand unreachable ("doomed")
  //      gets the expensive beam only while expensiveBudget lasts (one
  //      full-quality best-effort baseline for the ABORT report), then
  //      only the cheap planner;
  //   3. the original absolute skip: doomed AND provably can't beat the
  //      incumbent best-effort (sim.firstRunes <= bound always, and ties
  //      don't replace `best`) → skip entirely. Never fires before a
  //      first candidate is held, so a best-effort result always exists.
  // Demands WITHOUT minFirstRunes keep the original RS-first order and
  // never prune (the bound says nothing about combo-count demands).
  let best = null, bestSim = null, bestPath = null, bestEngine = null;
  const minRunes = options.minFirstRunes ?? 0;
  let expensiveBudget = 1;
  for (const {path, bound} of candidates) {
    const doomed = minRunes > 0 && bound < minRunes;
    if (doomed && bestSim !== null && bestSim.firstRunes >= bound) continue;
    const convertedBoard = buildConvertedBoard(board, path, convertType);
    let candidateResult = null, candidateEngine = null, sim = null;

    if (minRunes > 0) { // planner-first fast path
      const planned = new RearrangeCoveragePlanner(convertedBoard, options).solve();
      if (planned.solution) {
        candidateResult = planned.solution; candidateEngine = 'RearrangeCoveragePlanner';
        sim = BoardSimulator.resolve(planned.solution.board.clone(), options);
      }
    }

    if ((sim === null || demandMissed(sim)) && (!doomed || expensiveBudget > 0)) {
      if (doomed) expensiveBudget--;
      const rsResult = new RearrangeSolver(convertedBoard, options).solve();
      let rsSim = BoardSimulator.resolve(rsResult.board.clone(), options);
      if (minRunes === 0 && demandMissed(rsSim)) {
        // original order for non-rune-count demands: planner only as escalation
        const planned = new RearrangeCoveragePlanner(convertedBoard, options).solve();
        if (planned.solution) {
          const plannerSim = BoardSimulator.resolve(planned.solution.board.clone(), options);
          if (!demandMissed(plannerSim) || plannerSim.firstRunes > rsSim.firstRunes) {
            candidateResult = planned.solution; candidateEngine = 'RearrangeCoveragePlanner'; sim = plannerSim;
            rsSim = null;
          }
        }
      }
      if (rsSim !== null && (sim === null || !demandMissed(rsSim) || (demandMissed(sim) && rsSim.firstRunes > sim.firstRunes))) {
        candidateResult = rsResult; candidateEngine = 'RearrangeSolver'; sim = rsSim;
      }
    }
    if (sim === null) continue; // doomed, budget spent, planner found nothing

    const stillMissed = demandMissed(sim);
    const better = bestSim === null
      || (!stillMissed && demandMissed(bestSim))
      || (stillMissed === demandMissed(bestSim) && sim.firstRunes > bestSim.firstRunes);
    if (better) { best = candidateResult; bestSim = sim; bestPath = path; bestEngine = candidateEngine; }
    if (!stillMissed) break; // fully satisfied — stop searching
  }

  if (best === null) {
    // No candidates generated (degenerate board) — fall back to the
    // ordinary no-forced-conversion path.
    const result = new RearrangeSolver(board, options).solve();
    const decomposed = decomposeRearrangement(board, result.board, movableCells, convertType, convertCount);
    return {drags: decomposed.drags, board: decomposed.board, engine: 'RearrangeSolver(no-candidates)', movableCells};
  }

  // Phase 1: the ACTUAL first drag, with real conversion applied — matches
  // buildConvertedBoard's simulation exactly (same applyDragSwap mechanics).
  const convertedBoard = buildConvertedBoard(board, bestPath, convertType);
  let cur = bestPath[0];
  const moves1 = [];
  const dirName = (dx, dy) => dx === 1 ? 'right' : dx === -1 ? 'left' : dy === 1 ? 'down' : 'up';
  const phase1Board = board.clone();
  for (let i = 1; i < bestPath.length; i++) {
    const nxt = bestPath[i];
    applyDragSwap(phase1Board, cur.x, cur.y, nxt.x, nxt.y, i, convertType, convertCount);
    moves1.push(dirName(nxt.x - cur.x, nxt.y - cur.y));
    cur = nxt;
  }
  const phase1Drag = {startX: bestPath[0].x, startY: bestPath[0].y, path: bestPath, moves: moves1};

  // Phase 2: realize `best.board` from convertedBoard with NO further
  // conversion — guaranteed exact, per this function's doc comment.
  const phase2 = decomposeRearrangement(convertedBoard, best.board, movableCells, null, 0);

  return {
    drags: [phase1Drag, ...phase2.drags],
    board: phase2.board,
    engine: `ConvertAware(${bestEngine},candidates=${candidates.length})`,
    movableCells,
  };
}

/**
 * Find the MAXIMUM achievable first-wave combo count on a board:
 * upper-bound it from movable rune counts and resolvable-cell geometry, take
 * the DoraSolver result as the baseline, then let TargetPlanner construct
 * each higher N from the bound downward. Returns the best solution found —
 * never null (worst case: the plain DoraSolver solution).
 * @returns {{solution: object, achieved: number, bound: number}}
 */
/**
 * Upper bound on achievable first-wave combos from movable rune counts and
 * resolvable-cell geometry. Shared with phone/parallel.js's
 * solveMaxFirstCombosParallel so the two never drift out of sync.
 */
function computeMaxFirstCombosBound(board, options = {}) {
  const sealedColumns = options.sealedColumns ?? [];
  const flags = options.flags ?? null;
  const firstWaveNoTypes = options.firstWaveNoTypes ?? [];
  const noSolvableTypes = options.noSolvableTypes ?? [];
  const flag = (x, y) => flags === null ? 0 : flags[y][x];
  const counts = Array(6).fill(0);
  let resolvableCells = 0;
  for (let y = 0; y < board.height; y++) {
    for (let x = 0; x < board.width; x++) {
      const v = board.get(x, y);
      if ((flag(x, y) & CELL_FLAGS.NO_SWAP) === 0 && v >= 0 && v < FROZEN && !noSolvableTypes.includes(v)) counts[v]++;
      if (!sealedColumns.includes(x) && v !== FROZEN && !noSolvableTypes.includes(v)
          && (flag(x, y) & (CELL_FLAGS.NO_DISSOLVE | CELL_FLAGS.NO_SWAP)) === 0) resolvableCells++;
    }
  }
  // Work order 168: a colour that clears in twos in the first batch gives a combo for two runes (before, the bound was too low with --2-match: it counted threes).
  const twos = BoardSimulator.twosIn(1, options.twoMatch) ?? [];
  const keepTypes = options.keepTypes ?? BoardSimulator.keepTypes;   // work order 170: a kept colour gives no combo
  const colorBound = counts.reduce((s, c, t) => s + (firstWaveNoTypes.includes(t) || keepTypes.includes(t) ? 0 : Math.floor(c / (twos.includes(t) ? 2 : 3))), 0);
  return Math.min(colorBound, Math.floor(resolvableCells / (twos.length > 0 ? 2 : 3)));
}

/**
 * Work order 112 (issue #7): an UPPER bound on the TOTAL combos of one drag (all batches, no skyfall), from the colour counts alone.
 * A drag only moves runes (nothing is added without skyfall), and every combo takes at least `min-run` runes of ONE colour (3, or 2 for the
 * colours of `twoMatch`), so a colour with c runes gives at most floor(c / minRun) combos in all batches together. A colour in `noSolvableTypes`
 * and a frozen rune give none. Sealed columns, flags and hazards are NOT used: they can only lower the true maximum, so the bound stays valid.
 * Not valid with a rune conversion (--convert changes colours): the caller does not ask then.
 * Work order 168: a colour of `twoMatch` counts by two for each value of twoMatchWhen, because a combo of it can take two runes in some batch; so the bound stays an upper bound (for 'later' the
 * first batch needs one run of three, so the true maximum can be one lower).
 * @returns {{bound:number, counts:number[], perColour:number[]}} bound = sum over the colours; counts = runes per colour (Water, Fire, Wood, Light, Dark, Heart)
 */
function computeMaxTotalCombosBound(board, options = {}) {
  const twoMatch = options.twoMatch ?? null;
  const noSolvableTypes = options.noSolvableTypes ?? [];
  const counts = Array(6).fill(0);
  for (let y = 0; y < board.height; y++) {
    for (let x = 0; x < board.width; x++) {
      const t = baseType(board.get(x, y));
      if (t >= 0 && t < FROZEN) counts[t]++;
    }
  }
  const perColour = counts.map((c, t) => noSolvableTypes.includes(t) ? 0 : Math.floor(c / (twoMatch !== null && twoMatch.includes(t) ? 2 : 3)));
  return {bound: perColour.reduce((n, c) => n + c, 0), counts, perColour};
}

/** Has plan A of --first-combos=max more combos in the first batch than plan B, and does it keep the hard demands of the wave when B does? (A search returns a plan that breaks one only when it finds no other.) */
function betterFirstBatch(board, options, a, b) {
  const total = t => board.grid.flat().filter(v => v >= 0 && v !== FROZEN && baseType(v) === t).length, rule = BoardSimulator.shieldRule;
  const holds = s => {
    const sim = BoardSimulator.resolve(s.board, options);
    return (options.clearTypes ?? []).every(t => sim.firstClearedByType[t] >= total(t)) && firstWaveNoOk(sim, options.firstWaveNoTypes) && firstWaveHaveOk(sim, options.firstWaveHaveTypes)
      && keepOk(sim, options.keepTypes ?? BoardSimulator.keepTypes) && demandsOk(sim, options.demands !== undefined ? options.demands : BoardSimulator.demands) && (rule?.mode !== 'clear_all' || sim.shieldFirstOk);
  };
  return a.firstCombos > b.firstCombos && (holds(a) || !holds(b));
}

function solveMaxFirstCombos(board, options = {}) {
  const sealedColumns = options.sealedColumns ?? [];
  const flags = options.flags ?? null;
  const startCells = options.startCells ?? null;
  const endCells = options.endCells ?? (options.endCell ? [options.endCell] : null);
  const avoidEndCells = options.avoidEndCells ?? null;
  const fireRoute = options.fireRoute ?? 0;
  const twoMatch = options.twoMatch ?? null;
  const clearTypes = options.clearTypes ?? [];
  const firstWaveNoTypes = options.firstWaveNoTypes ?? [];
  const firstWaveHaveTypes = options.firstWaveHaveTypes ?? [];
  const reserveTypes = options.reserveTypes ?? [];
  const noSolvableTypes = options.noSolvableTypes ?? [];
  const hazardPositions = options.hazardPositions ?? null;
  const minFirstAttrCombos = options.minFirstAttrCombos ?? 0;
  const exactFirstAttrCombos = options.exactFirstAttrCombos ?? false;
  const convertType = options.convertType ?? null;
  const convertCount = options.convertCount ?? 0;
  const wantGroupType = options.wantGroupType ?? null;
  const wantGroupSize = options.wantGroupSize ?? 0;
  const bound = options.turnRoom ?? computeMaxFirstCombosBound(board, options);   // (work order 173: with turned runes the caller has counted them)

  const aimAt = combos => new DoraSolver(board, {
    beamWidth: options.beamWidth ?? 200, maxPath: options.maxPath ?? 30,
    sealedColumns, flags, minFirstCombos: combos, minFirstAttrCombos, exactFirstAttrCombos,
    priorityCells: options.priorityCells ?? [], startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes, reserveTypes, noSolvableTypes, hazardPositions, convertType, convertCount, wantGroupType, wantGroupSize,
  }).solve();
  const dora = aimAt(bound);
  let best = dora, achieved = dora.firstCombos;
  // Issue #151: with 2消 the limit counts by two, and a search that aims at a number out of its reach can end below the one that aims at the limit by threes. So that one runs too, and the better plan stays.
  const threes = computeMaxFirstCombosBound(board, {...options, twoMatch: null});
  if (options.turnRoom === undefined && threes < bound && achieved < bound) {
    const second = aimAt(threes);
    if (betterFirstBatch(board, options, second, best)) { best = second; achieved = second.firstCombos; }
  }

  for (let n = bound; options.turnRoom === undefined && n > achieved; n--) {   // (the planner lays its lines with the runes of now: not with turned ones)
    const res = new TargetPlanner(board, {
      sealedColumns, flags, minFirstCombos: n, minFirstAttrCombos, exactFirstAttrCombos,
      beamWidth: options.plannerBeamWidth ?? 300,
      maxPath: options.plannerMaxPath ?? 60,
      startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes, reserveTypes, noSolvableTypes, hazardPositions, convertType, convertCount,
    }).solve();
    if (res.solution) { best = res.solution; achieved = n; break; }
  }
  return {solution: best, achieved, bound};
}

/**
 * Targeted search for --first-wave-have with THREE OR MORE colours (work order 47,
 * backlog A2b). DoraSolver's weight beam and TargetPlanner's tiling often miss
 * a five-colour shield although every colour has >=3 runes on the board. This
 * beam scores a state by what is still missing: per required colour without a
 * line (3 cells, 2 for twoMatch types) in the dissolvable area, 20 + the
 * cheapest sum of grid distances to bring that many runes of the colour onto
 * one line. A state with score 0 is replayed with the full BoardSimulator
 * (every required colour must dissolve in the first batch, and every other
 * constraint must hold); among valid states the search prefers fewer avoided
 * clears, more combos, then fewer moves, and keeps going `extraSteps` steps
 * after the first valid state to find better ones.
 * Constraints respected (same fields as DoraSolver): sealedColumns, flags
 * (NO_DISSOLVE / NO_PICKUP / NO_SWAP), startCells, endCells, avoidEndCells,
 * fireRoute, convert, hazard/shield/reserve/curse gates, firstWaveNo, clearTypes,
 * avoidClearTypes, maxPath (move limit).
 * Work order 179: also for --first-wave-have-enhanced with three types or more. Each rune of a group stands in a line of three (or two), so a group with an enhanced rune is a line with one.
 */
class HaveSearch {
  constructor(board, options = {}) {
    this.board = board;
    this.engine = new DoraSolver(board, options);
    this.enhanced = new Set(this.engine.firstWaveHaveEnhancedTypes);
    this.need = [...new Set([...this.engine.firstWaveHaveTypes, ...this.enhanced])];
    this.beamWidth = options.haveBeamWidth ?? 4000;
    this.maxPath = options.maxPath ?? 30;
    this.extraSteps = options.extraSteps ?? 6;
    // The budget counts work (child states generated), never time: a time budget aborts under machine load.
    // Natural bound: beam x moves x steps; options.maxStates can only lower it. The check is made at the start of a step, so one
    // step can overshoot by up to beam x moves; on a large board this cap can end the search before maxPath steps (deterministic,
    // but not the same as "no limit") (review 47).
    this.maxStates = Math.min(options.maxStates ?? Infinity, 4 * this.beamWidth * this.maxPath);
    // Work order 59: optional second guard for the escalation ladder (Date.now() value). Checked at every step and every 64 beam
    // states, so one wide step cannot run far past it. Default none: the plain search is bounded by work only.
    this.deadline = options.deadline ?? Infinity;
    this.W = board.width; this.H = board.height;
  }

  solve() {
    const t0 = Date.now();
    const E = this.engine, W = this.W, H = this.H, N = W * H;
    const flags = E.flags;
    const usable = new Uint8Array(N);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const sealed = E.sealedColumns.includes(x) || (flags !== null && (flags[y][x] & CELL_FLAGS.NO_DISSOLVE) !== 0);
      usable[y * W + x] = sealed ? 0 : 1;
    }
    const mkLines = len => {
      const L = [];
      for (let y = 0; y < H; y++) for (let x = 0; x + len <= W; x++) {
        const l = []; for (let k = 0; k < len; k++) l.push(y * W + x + k); L.push(l);
      }
      for (let x = 0; x < W; x++) for (let y = 0; y + len <= H; y++) {
        const l = []; for (let k = 0; k < len; k++) l.push((y + k) * W + x); L.push(l);
      }
      return L.filter(l => l.every(i => usable[i]));
    };
    const twoSet = new Set(BoardSimulator.twosIn(1, E.twoMatch) ?? []);   // work order 168: the lines of this search are lines of the first batch
    const lines = {2: mkLines(2), 3: mkLines(3)}, lineMasks = {2: lines[2].map(l => l.reduce((bits, i) => bits | (1 << i), 0)), 3: lines[3].map(l => l.reduce((bits, i) => bits | (1 << i), 0))};
    const lenOf = t => twoSet.has(t) ? 2 : 3;
    const nb = [];
    const endsAt = new Uint8Array(N);   // work order 61: a touch on this cell ends the move (the route may end here, never pass)
    for (let i = 0; i < N; i++) {
      const x = i % W, y = (i / W) | 0, l = [];
      if (flags !== null && (flags[y][x] & CELL_FLAGS.TOUCH_ENDS) !== 0) endsAt[i] = 1;
      for (const d of E.dirs) {
        const nx = x + d.dx, ny = y + d.dy;
        if (nx < 0 || nx >= W || ny < 0 || ny >= H) continue;
        if (flags !== null && (flags[ny][nx] & CELL_FLAGS.NO_SWAP) !== 0) continue;
        l.push({n: ny * W + nx, d});
      }
      nb.push(l);
    }
    const dist = (a, b) => Math.abs(a % W - b % W) + Math.abs(((a / W) | 0) - ((b / W) | 0));
    // type of a cell for the heuristic: -1 if it cannot take part (cursed, frozen)
    const tyOf = v => (v < 0 || isCursed(v) || v === FROZEN) ? -1 : baseType(v);
    const need = this.need, enhanced = this.enhanced;
    // This is the inside of the search: up to two types of each child are scored here (work order 179: without a Set and a closure for each line the search is more than two times as fast, with the same numbers).
    const far = Uint8Array.from({length: N * N}, (_, i) => dist((i / N) | 0, i % N)), cells = new Int8Array(N), bright = new Int8Array(N);
    /** 0 when a line of type T stands (with an enhanced rune in it, for a type that needs one); else 20 and the steps of the cheapest line: the nearest rune for each cell, the first one of equal ones. */
    const colourScore = (f, t) => {
      const len = lenOf(t), shines = enhanced.has(t);
      let count = 0, lit = 0, all = 0, light = 0;   // ALL, LIGHT: the cells of the type, and those with an enhanced rune, as bits
      for (let i = 0; i < N; i++) if (tyOf(f[i]) === t) { cells[count++] = i; all |= 1 << i; if (shines && isEnhanced(f[i])) { bright[lit++] = i; light |= 1 << i; } }
      const masks = lineMasks[len];
      for (const mask of masks) if ((all & mask) === mask && (!shines || (light & mask) !== 0)) return 0;
      if (count < len || (shines && lit === 0)) return 20 + 99;
      let best = 99;
      for (const l of lines[len]) for (let k = shines ? 0 : -1; k < (shines ? len : 0); k++) {   // K: the cell of the line that gets an enhanced rune
        let used = 0, s = 0;
        if (k >= 0) {
          let b = 99, bi = 0;
          for (let j = 0; j < lit; j++) { const d = far[bright[j] * N + l[k]]; if (d < b) { b = d; bi = bright[j]; } }
          used = 1 << bi; s = b;
        }
        for (let m = 0; m < len && s < best; m++) {
          if (m === k) continue;
          let b = 99, bi = 0;
          for (let j = 0; j < count; j++) { const c = cells[j]; if ((used & (1 << c)) !== 0) continue; const d = far[c * N + l[m]]; if (d < b) { b = d; bi = c; } }
          used |= 1 << bi; s += b;
        }
        if (s < best) best = s;
      }
      return 20 + best;
    };
    // A swap changes two cells only, so only the colours of those cells (and the convert colour) are scored again.
    const childScores = (parent, f, touched) => {
      const cc = parent.slice();
      for (let i = 0; i < need.length; i++) if (touched.has(need[i])) cc[i] = colourScore(f, need[i]);
      return cc;
    };
    const endList = E.endCells ? E.endCells.map(e => e.y * W + e.x) : null;
    const endDist = pos => endList === null ? 0 : Math.min(...endList.map(e => dist(e, pos)));
    const startSet = E.startCells ? new Set(E.startCells.map(c => c.x + ',' + c.y)) : null;
    const toBoard = f => {
      const b = new Board(W, H);
      b.fromArray(Array.from({length: H}, (_, y) => Array.from(f.slice(y * W, y * W + W))));
      return b;
    };

    let beam = [];
    const startF = Int8Array.from(this.board.grid.flat());
    const startCC = need.map(t => colourScore(startF, t));
    for (let p = 0; p < N; p++) {
      const x = p % W, y = (p / W) | 0;
      if (flags !== null && (flags[y][x] & (CELL_FLAGS.NO_PICKUP | CELL_FLAGS.TOUCH_ENDS | (E._turns ? CELL_FLAGS.NO_TURN : 0))) !== 0) continue;
      if (startSet && !startSet.has(x + ',' + y)) continue;
      beam.push({f: startF, pos: p, path: [p], dirs: [], prev: -1, sc: 0, cc: startCC});
    }
    const rank = c => [c.avoided, -(c.worth ?? c.combos), c.path.length];
    const betterC = (a, b) => {
      if (b === null) return true;
      const ra = rank(a), rb = rank(b);
      for (let i = 0; i < 3; i++) if (ra[i] !== rb[i]) return ra[i] < rb[i];
      return false;
    };
    let best = null, firstFoundStep = -1;
    const seen = new Set(), signs = new Uint16Array(N + 2);
    let evaluated = 0, states = 0, ticks = 0, timedOut = false;
    for (let step = 1; step <= this.maxPath; step++) {
      if (firstFoundStep >= 0 && step > firstFoundStep + this.extraSteps) break;
      if (states >= this.maxStates) break;
      if (this.deadline !== Infinity && Date.now() > this.deadline) { timedOut = true; break; }
      const next = [];
      for (const s of beam) {
        if (this.deadline !== Infinity && (++ticks & 63) === 0 && Date.now() > this.deadline) { timedOut = true; break; }
        for (const {n, d} of nb[s.pos]) {
          if (n === s.prev) continue;
          if (E.fireRoute > 0) {
            let blocked = false;
            const end = s.path.length - 1;
            for (let i = end - 1; i >= 0 && i >= end - E.fireRoute; i--) if (s.path[i] === n) { blocked = true; break; }
            if (blocked) continue;
          }
          const f = s.f.slice();
          const touched = new Set([tyOf(s.f[s.pos]), tyOf(s.f[n])]);
          const turning = E._turns && s.path.length <= E.convertCount;   // work order 173: the entered rune takes the type of the start rune, which is the one in the finger
          if (turning && !E.mayTurn(s.path.length, s.f[s.pos], s.f[n], flags === null ? 0 : flags[(n / W) | 0][n % W])) continue;
          if (turning) f[n] = baseType(s.f[s.pos]);
          else if (E.convertType !== null && !E._turns && s.path.length <= E.convertCount) { f[n] = E.convertType; touched.add(E.convertType); }
          const tmp = f[s.pos]; f[s.pos] = f[n]; f[n] = tmp;
          for (let i = 0; i < N; i++) signs[i] = f[i] + 40;
          signs[N] = 100 + n; signs[N + 1] = turning ? 200 + s.path.length : 200;   // (the same board a few moves later has fewer runes to turn: another state)
          const key = String.fromCharCode.apply(String, signs);
          if (seen.has(key)) continue;
          seen.add(key);
          states++;
          const path = s.path.concat(n);
          const cc = childScores(s.cc, f, touched);
          let sc0 = 0; for (const v of cc) sc0 += v;
          let sc = sc0 + path.length * 0.05 + endDist(n) * 0.1;
          if (sc0 === 0) {
            evaluated++;
            const b = toBoard(f);
            const {weight, sim, worth} = E.calculateWeight(b);
            const st = E.steerFor(b, sim);
            const endOk = (E.endCells === null || E.endCells.some(e => e.x === n % W && e.y === ((n / W) | 0)))
              && (E.avoidEndCells === null || !E.avoidEndCells.has((n % W) * 10 + ((n / W) | 0)));
            const ok = weight !== -Infinity && st.hazardOk && st.shieldOk && st.reserveOk && st.curseOk
              && st.firstWaveHaveOk && st.firstWaveHaveEnhancedOk && st.firstWaveNoOk && st.keepOk && st.demandsOk && st.clearAllOk;
            if (ok) {
              sc -= 0.5 * sim.totalCombos;
              if (endOk) {
                let avoided = 0;
                for (const at of E.avoidClearTypes) avoided += sim.totalClearedByType[at];
                const cand = {path, dirs: s.dirs.concat(d.name), combos: sim.totalCombos, worth, avoided, weight, st, f};
                if (betterC(cand, best)) best = cand;
                if (firstFoundStep < 0) firstFoundStep = step;
              }
            } else sc += 1;
          }
          if (endsAt[n] === 0) next.push({f, pos: n, path, dirs: s.dirs.concat(d.name), prev: s.pos, sc, cc});   // a TOUCH_ENDS cell is an answer, never expanded
        }
      }
      if (timedOut || next.length === 0) break;
      next.sort((a, b) => a.sc - b.sc);
      beam = next.slice(0, this.beamWidth);
    }
    this.stats = {ms: Date.now() - t0, evaluated, states, stopped: timedOut ? 'time' : null};
    if (best === null) return null;
    const p = best.path;
    return {
      startX: p[0] % W, startY: (p[0] / W) | 0,
      path: p.map(i => ({x: i % W, y: (i / W) | 0})), moves: best.dirs,
      score: best.weight, comboCount: best.st.comboCount, firstCombos: best.st.firstCombos,
      firstAttrCombos: best.st.firstAttrCombos, firstRunes: best.st.firstRunes,
      firstClearedByType: best.st.firstClearedByType, chains: best.st.chains,
      board: toBoard(best.f),
    };
  }
}

/**
 * Work order 61: targeted search for an EXACT first-batch rune count (`--first-runes N`), of the kind the commander solved by
 * hand for relic wave 6 bar 2 (23 runes, shot rows 0 and 4, relic-run/s23.py). The ordinary beam scores a state by its total
 * weight (combos, cascades), so a state that is one rune short of N is not preferred and the beam never closes on N. This search
 * scores a state by ONE number, the distance of its first-batch rune count to N (overshoot costs double), and runs one beam
 * per start cell. A state that sits on a TOUCH_ENDS cell is an answer candidate and is never expanded (the touch ends the move,
 * the swap counts): that last step is how 23 became reachable when 22 was the maximum for routes that never enter a shot row.
 *
 * Every candidate is judged by the full simulator (DoraSolver.calculateWeight / steerFor), so every other demand (hazard,
 * shield, curse, clear-all, first-wave-no/have, end cells, ...) holds for the answer. The work is counted in child states
 * (options.maxStates) with an optional deadline, as in HaveSearch. The answer with the fewest moves wins; ties by weight.
 *
 * @returns {object|null} a solution in the shape of DoraSolver.solve(), or null (stats.reason says why).
 */
class ExactRunesSearch {
  constructor(board, options = {}) {
    this.board = board;
    this.engine = new DoraSolver(board, options);
    this.target = options.minFirstRunes ?? 0;
    this.exact = options.exactFirstRunes ?? false;
    this.beamWidth = options.exactBeamWidth ?? 400;
    this.maxPath = options.maxPath ?? 60;
    this.maxStates = options.maxStates ?? Infinity;
    this.deadline = options.deadline ?? Infinity;
    this.startList = options.exactStarts ?? null;   // optional {x,y} list: only these start cells (the parallel driver shards by start)
    this.stats = {states: 0, starts: 0, stopped: null, reason: null};
  }

  /** Distance of a first-batch rune count to the target (0 = met); overshoot of an exact target counts double. */
  distance(n) {
    if (n <= this.target) return this.target - n;
    return this.exact ? 2 * (n - this.target) : 0;
  }

  /** The start cells of this search: every pickable cell that is not a TOUCH_ENDS cell, cut to startCells / exactStarts. */
  startCellList() {
    const E = this.engine, W = this.board.width, H = this.board.height;
    const f = (x, y) => E.flags === null ? 0 : E.flags[y][x];
    const startSet = E.startCells ? new Set(E.startCells.map(c => c.x + ',' + c.y)) : null;
    const pick = this.startList ? new Set(this.startList.map(c => c.x + ',' + c.y)) : null;
    const starts = [];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      if (f(x, y) & (CELL_FLAGS.NO_PICKUP | CELL_FLAGS.TOUCH_ENDS | (E._turns ? CELL_FLAGS.NO_TURN : 0))) continue;
      if (startSet && !startSet.has(x + ',' + y)) continue;
      if (pick && !pick.has(x + ',' + y)) continue;
      starts.push({x, y});
    }
    return starts;
  }

  solve() {
    const E = this.engine, board = this.board, W = board.width, H = board.height;
    const f = (x, y) => E.flags === null ? 0 : E.flags[y][x];
    const starts = this.startCellList();
    let best = null;
    const bestOf = (a, b) => b === null || a.len < b.len || (a.len === b.len && a.weight > b.weight);
    const pathOf = node => { const p = []; for (let n = node; n !== null; n = n.parent) p.push({x: n.x, y: n.y}); return p.reverse(); };
    const movesOf = node => { const m = []; for (let n = node; n.parent !== null; n = n.parent) m.push(n.dir.name); return m.reverse(); };
    // The beam is ranked by the first-batch rune count alone, which needs ONE scan of the static board (no cascades). The full
    // simulation (all waves, every other demand) runs only for a state whose count meets the target.
    const scoreCache = new Map();
    const firstTwos = BoardSimulator.twosIn(1, E.twoMatch);   // work order 168
    const score = (childBoard, gridKey) => {
      let sc = scoreCache.get(gridKey);
      if (sc === undefined) {
        let n = 0, lost = 0;
        for (const g of BoardSimulator.findComboGroups(childBoard, E.sealedColumns, E.flags, firstTwos, E.noSolvableTypes)) { if (E.keepTypes.includes(g.type)) lost += g.cells.length; else n += g.cells.length; }
        sc = {n, dist: this.distance(n) + lost, full: null, pairs: -1};   // work order 170: a kept rune (--keep) in the first batch is no answer, and it does not count toward N
        if (scoreCache.size >= 500000) scoreCache.clear();
        scoreCache.set(gridKey, sc);
      }
      return sc;
    };
    let startsLeft = starts.length;
    for (const st of starts) {
      if (this.stats.states >= this.maxStates) { this.stats.stopped = 'states'; break; }
      if (this.deadline !== Infinity && Date.now() > this.deadline) { this.stats.stopped = 'time'; break; }
      // Every start gets an equal share of the work that is left, so that one start cannot use the whole budget.
      const share = Math.ceil((this.maxStates - this.stats.states) / startsLeft--);
      const limit = this.stats.states + share;
      this.stats.starts++;
      let beam = [{board, x: st.x, y: st.y, parent: null, dir: null, len: 0}];
      const seen = new Set([gridKeyOf(board) + String.fromCharCode(33 + st.y * W + st.x)]);
      const depth = best === null ? this.maxPath : Math.min(this.maxPath, best.len - 1);
      for (let step = 0; step < depth && beam.length > 0; step++) {
        if (this.stats.states >= this.maxStates) { this.stats.stopped = 'states'; break; }
        if (this.stats.states >= limit) break;   // this start used its share
        if (this.deadline !== Infinity && Date.now() > this.deadline) { this.stats.stopped = 'time'; break; }
        if (best !== null && step + 1 >= best.len) break;
        const next = [];
        for (const s of beam) {
          let pathCache = null;
          for (const dir of E.dirs) {
            if (s.dir && dir.dx === -s.dir.dx && dir.dy === -s.dir.dy) continue;
            const nx = s.x + dir.dx, ny = s.y + dir.dy;
            if (nx < 0 || nx >= W || ny < 0 || ny >= H) continue;
            if (f(nx, ny) & CELL_FLAGS.NO_SWAP) continue;
            if (E.fireRoute > 0) {
              if (pathCache === null) pathCache = pathOf(s);
              if (fireBlocked(pathCache, nx, ny, E.fireRoute)) continue;
            }
            if (E._turns && !E.mayTurn(s.len + 1, s.board.get(s.x, s.y), s.board.get(nx, ny), f(nx, ny))) continue;   // work order 173
            const childBoard = s.board.clone();
            applyDragSwap(childBoard, s.x, s.y, nx, ny, s.len + 1, E.convertType, E.convertCount);
            const gridKey = gridKeyOf(childBoard);
            const cellKey = gridKey + String.fromCharCode(33 + ny * W + nx) + (E._turns && s.len < E.convertCount ? String.fromCharCode(200 + s.len) : '');   // (work order 173: how many runes turned is a part of the state)
            if (seen.has(cellKey)) continue;
            seen.add(cellKey);
            this.stats.states++;
            const sc = score(childBoard, gridKey);
            const node = {board: childBoard, x: nx, y: ny, parent: s, dir, len: s.len + 1, rank: 0};
            if (sc.dist === 0) {
              if (sc.full === null) {
                const {weight, sim} = E.calculateWeight(childBoard);
                sc.full = weight === -Infinity ? {weight} : {weight, sd: E.steerFor(childBoard, sim)};
              }
            }
            if (sc.dist === 0 && sc.full.sd) {
              const sd = sc.full.sd;
              const endOk = (E.endCells === null || E.endCells.some(e => nx === e.x && ny === e.y))
                && (E.avoidEndCells === null || !E.avoidEndCells.has(nx * 10 + ny));
              if (endOk && sd.hazardOk && sd.shieldOk && sd.reserveOk && sd.curseOk && sd.clearAllOk && sd.firstWaveNoOk && sd.keepOk && sd.demandsOk
                  && sd.firstWaveHaveOk && sd.firstWaveHaveEnhancedOk && sd.wantGroupOk
                  && (E.minFirstCombos === 0 || (E.exactFirstCombos ? sd.firstCombos === E.minFirstCombos : sd.firstCombos >= E.minFirstCombos))
                  && (E.minFirstAttrCombos === 0 || (E.exactFirstAttrCombos ? sd.firstAttrCombos === E.minFirstAttrCombos : sd.firstAttrCombos >= E.minFirstAttrCombos))) {
                const cand = {node, len: node.len, weight: sc.full.weight, sd};
                if (bestOf(cand, best)) best = cand;
              }
            }
            if ((f(nx, ny) & CELL_FLAGS.TOUCH_ENDS) !== 0) continue;   // the touch ends the move: an answer, never expanded
            if (sc.pairs < 0) sc.pairs = E.pairPotential(childBoard);
            node.rank = sc.dist * 1000 - sc.pairs + (sc.full !== null && !sc.full.sd ? 5000 : 0);
            next.push(node);
          }
        }
        next.sort((a, b) => a.rank - b.rank);
        beam = next.length > this.beamWidth ? next.slice(0, this.beamWidth) : next;
      }
    }
    if (best === null) { this.stats.reason = this.stats.stopped ? 'budget' : 'none'; return null; }
    const node = best.node, sd = best.sd, path = pathOf(node);
    return {
      startX: path[0].x, startY: path[0].y,
      path, moves: movesOf(node),
      score: best.weight, comboCount: sd.comboCount, firstCombos: sd.firstCombos,
      firstAttrCombos: sd.firstAttrCombos, firstRunes: sd.firstRunes,
      firstClearedByType: sd.firstClearedByType, chains: sd.chains,
      board: node.board,
    };
  }

  /**
   * A proof that the target cannot be met, by counting only (cheap, no search), or null when none is found. A move only
   * permutes the runes, so the first batch can only hold runes of colours that have at least one full group on the board;
   * runes that sit fixed and dead (a cell that cannot be entered and cannot dissolve) are not counted.
   * Returns a short plain sentence.
   */
  static impossible(board, options = {}) {
    const N = options.minFirstRunes ?? 0;
    if (N <= 0 || (options.convertType ?? null) !== null) return null;   // a conversion changes the colour counts: no proof by counting
    const exact = options.exactFirstRunes ?? false;
    const sealed = options.sealedColumns ?? [];
    const flags = options.flags ?? null;
    const twoMatch = new Set(BoardSimulator.twosIn(1, options.twoMatch) ?? []);   // work order 168: the first batch
    const noSolve = new Set(options.noSolvableTypes ?? []);
    const noFirst = new Set([...(options.firstWaveNoTypes ?? []), ...(options.keepTypes ?? BoardSimulator.keepTypes)]);   // work order 170: a kept colour clears in no batch
    const hazard = options.hazardPositions ? new Set(options.hazardPositions.map(p => p.x * 10 + p.y)) : null;   // a plan that dissolves one is refused
    // Frozen and cursed runes travel with a swap: with a cell that cannot dissolve on the board, a move can put such a rune into the dead
    // cell and a normal rune into a live one, so the cell count below is not a bound. No proof then (a strict refusal, not a case to handle).
    // A hazard cell (a dissolve there is refused) is such a cell as well.
    // Issue #161, L3: a rune of an excluded colour (kept, not in the first batch, no-entry sign) can go into the dead cell in the same way, and a counted one out of it. The colour counts are a proof there too, and of
    // the cells every one that is not dead counts (LIVE), not only those with a counted rune in them now.
    let badRune = false, deadCell = false, excluded = false, live = 0;
    for (let y = 0; y < board.height; y++) for (let x = 0; x < board.width; x++) {
      const v = board.get(x, y), fl0 = flags === null ? 0 : flags[y][x];
      if (v === FROZEN || isCursed(v)) badRune = true;
      else if (v >= 0 && (noSolve.has(baseType(v)) || noFirst.has(baseType(v)))) excluded = true;
      if (sealed.includes(x) || (fl0 & CELL_FLAGS.NO_DISSOLVE) !== 0 || (hazard !== null && hazard.has(x * 10 + y))) deadCell = true;   // a hazard cell is dead too (review 61)
      else live++;
    }
    if (badRune && deadCell) return null;
    const counts = Array(6).fill(0);
    let dissolvable = 0;
    for (let y = 0; y < board.height; y++) for (let x = 0; x < board.width; x++) {
      const v = board.get(x, y);
      const fl = flags === null ? 0 : flags[y][x];
      if (v < 0 || v === FROZEN || isCursed(v)) continue;
      const t = baseType(v);
      if (noSolve.has(t) || noFirst.has(t)) continue;
      const canDissolveHere = !sealed.includes(x) && (fl & CELL_FLAGS.NO_DISSOLVE) === 0;
      // A rune in a cell that cannot be entered (NO_SWAP) and cannot dissolve (sealed column or NO_DISSOLVE) is fixed and dead:
      // it never clears and never moves out, so it does not count towards the colour.
      if ((fl & CELL_FLAGS.NO_SWAP) !== 0 && !canDissolveHere) continue;
      counts[t]++;
      if (canDissolveHere && (hazard === null || !hazard.has(x * 10 + y))) dissolvable++;
    }
    if (excluded && deadCell) dissolvable = live;
    const minRun = t => twoMatch.has(t) ? 2 : 3;
    const usable = counts.reduce((s, c, t) => s + (c >= minRun(t) ? c : 0), 0);
    const cap = Math.min(usable, dissolvable);
    if (cap < N) {
      return `at most ${cap} runes can clear in the first batch (${usable} runes sit in colours with a full group, ${dissolvable} cells can dissolve): ${N} is not reachable`;
    }
    const smallest = Math.min(...[0, 1, 2, 3, 4, 5].map(minRun));
    if (exact && N < smallest) return `a group needs ${smallest} runes, so exactly ${N} is not possible`;
    return null;
  }
}

// Export for use in content script
if (typeof module !== 'undefined' && module.exports) {
  module.exports = {Board, MatchFinder, PathFinder, RuneSolver, ComboMaximizer, BeamSearchSolver, UnlimitedSolver, BoardSimulator, DoraSolver, HaveSearch, ExactRunesSearch, TargetPlanner, RearrangeSolver, RearrangeCoveragePlanner, decomposeRearrangement, solveRearrangeConvertAware, computeMovableComponents, enumerateConversionCandidates, buildConvertedBoard, orderConversionCandidatesByBound, computeMaxFirstRunesBound, solveMaxFirstCombos, computeMaxFirstCombosBound, betterFirstBatch, computeMaxTotalCombosBound, START_TYPE, runesOf, CELL_FLAGS, FROZEN, SHIELD_BASE, CURSE_BASE, ENHANCED_BASE, baseType, isEnhanced, isShielded, parseShieldRule, keepOk, playFalls, fallSign, keptLines, planWorth, FALL_SEED, wishedOf, applyDragSwap, demandsOk, groupsEach, needsLater, fallLimit, openLines, overSign};
}
