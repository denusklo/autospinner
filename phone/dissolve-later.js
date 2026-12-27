'use strict';
/**
 * Work order 86 (A): "this rune must dissolve, but not in the first batch" (--dissolve-later c,r).
 *
 * Enemy skill (arena defenders, Light and Dark variants): a rune of the colour X is shocked at the start of the turn. If the shocked rune is
 * not dissolved, the team does no damage; and a first batch with a group of X sets the attack of the team to 0. So the shocked rune must
 * dissolve in a LATER batch (2 or more) while batch 1 holds no group of X. The rune of the marked cell never moves during the drag (the route
 * never enters the cell: a touch on a shocked rune ends the move), so the plan must make it fall (gravity) into a group of a later batch.
 *
 * Rules of the prediction (the same as BoardSimulator.resolve, which this module calls for every batch):
 *   - only the runes of the drag board count: NO skyfall is assumed (the new runes of the real game are unknown);
 *   - the marked rune is followed through the batches: batch n = the batch in which it dissolves, 0 = it never dissolves;
 *   - the plan is ok when every marked rune dissolves in batch 2 or later (and the other demands hold: the first-wave-no colours, the clear-all
 *     colours and so on are judged by the DoraSolver gates that this search reuses).
 *
 * The search is a depth-first search over the routes (iterative deepening on the route length, one rung per depth) with a transposition table
 * and a budget in states (the same on every machine; a deadline is the second guard). It is NOT a proof of impossibility when the budget ends.
 */
const { BoardSimulator, DoraSolver, CELL_FLAGS, applyDragSwap } = require('../algorithm.js');

/**
 * Follow marked runes through all batches of a board (no skyfall).
 * @param {Board} board    the board right after the drag (before any dissolve)
 * @param {{x:number,y:number}[]} marks  cells whose rune is followed (runes that the drag never moved)
 * @param {object} simOptions  sealedColumns, flags, twoMatch, noSolvableTypes (as BoardSimulator.resolve)
 * @returns {{batches:number, batchOf:number[], firstTypes:number[], groupsPerBatch:number[]}}
 *   batchOf[i] = the 1-based batch in which marks[i] dissolves (0 = never); firstTypes = colours of the groups of batch 1.
 */
function trackMarks(board, marks, simOptions = {}) {
  const work = board.clone();
  const W = work.width, H = work.height;
  const pos = marks.map(m => ({ x: m.x, y: m.y, alive: true }));
  const batchOf = marks.map(() => 0);
  const groupsPerBatch = [];
  let firstTypes = [];
  let batch = 0;
  for (;;) {
    const groups = BoardSimulator.findComboGroups(work, simOptions.sealedColumns ?? [], simOptions.flags ?? null, BoardSimulator.twosIn(batch + 1, simOptions.twoMatch), simOptions.noSolvableTypes ?? null);   // work order 168: the colours that clear in twos in THIS batch
    if (groups.length === 0) break;
    batch++;
    groupsPerBatch.push(groups.length);
    if (batch === 1) firstTypes = [...new Set(groups.map(g => g.type))];
    const gone = new Set();
    for (const g of groups) for (const [x, y] of g.cells) gone.add(y * W + x);
    pos.forEach((p, i) => {
      if (p.alive && gone.has(p.y * W + p.x)) { p.alive = false; batchOf[i] = batch; }
    });
    // gravity as in BoardSimulator.resolve: a surviving rune falls by the number of cleared cells below it in its column
    pos.forEach(p => {
      if (!p.alive) return;
      let below = 0;
      for (let y = p.y + 1; y < H; y++) if (gone.has(y * W + p.x)) below++;
      p.y += below;
    });
    for (const g of groups) for (const [x, y] of g.cells) work.set(x, y, -1);
    for (let x = 0; x < W; x++) {
      let writeY = H - 1;
      for (let y = H - 1; y >= 0; y--) {
        const v = work.get(x, y);
        if (v !== -1) {
          work.set(x, writeY, v);
          if (writeY !== y) work.set(x, y, -1);
          writeY--;
        }
      }
    }
  }
  return { batches: batch, batchOf, firstTypes, groupsPerBatch };
}

/** Plain colour count of the rune at a cell and on the board (for the stall check): {type, count, need} or null when the cell has no colour. */
function stallInfo(board, mark, { twoMatch = null, noSolvableTypes = null, FROZEN = 6, baseType = v => v } = {}) {
  const v = board.get(mark.x, mark.y);
  if (v < 0 || v === FROZEN) return { type: -1, count: 0, need: 3, why: 'frozen' };
  const type = baseType(v);
  const need = twoMatch && [...twoMatch].includes(type) ? 2 : 3;
  if (noSolvableTypes && [...noSolvableTypes].includes(type)) return { type, count: 0, need, why: 'blocked' };
  let count = 0;
  for (let y = 0; y < board.height; y++) for (let x = 0; x < board.width; x++) {
    const w = board.get(x, y);
    if (w >= 0 && w !== FROZEN && baseType(w) === type) count++;
  }
  return { type, count, need, why: count < need ? 'few' : null };
}

class DissolveLaterSearch {
  /**
   * @param {Board} board
   * @param {object} options  every DoraSolver option (its gates judge the other demands) plus
   *   marks [{x,y}] (cells whose rune must dissolve in batch 2 or later; the caller makes them NO_SWAP|NO_PICKUP),
   *   maxStates, deadline (ms epoch), keep (candidates kept per rung, default 24), startList [{x,y}]
   */
  constructor(board, options = {}) {
    this.board = board;
    this.options = options;
    this.engine = new DoraSolver(board, options);
    this.marks = options.marks ?? [];
    this.maxStates = options.maxStates ?? Infinity;
    this.deadline = options.deadline ?? Infinity;
    this.keep = options.keep ?? 24;
    this.startList = options.startList ?? null;
    this.stats = { states: 0, rungs: 0, stopped: null, candidates: 0 };
  }

  simOptions() {
    const E = this.engine;
    return { sealedColumns: E.sealedColumns, flags: E.flags, twoMatch: E.twoMatch, noSolvableTypes: E.noSolvableTypes };
  }

  /** Does a drag board meet the demand? {ok, batchOf, firstTypes}. Used by the search and by the final re-check of autospin.js. */
  check(board) {
    const t = trackMarks(board, this.marks, this.simOptions());
    const banned = this.engine.firstWaveNoTypes;
    const ok = t.batches > 0 && t.batchOf.every(b => b >= 2) && !banned.some(x => t.firstTypes.includes(x));
    return { ok, ...t };
  }

  /**
   * One rung: every route up to `depth` moves. Returns the best candidates (solution objects as DoraSolver.solve returns them, plus
   * `markBatches`), best first: more total combos, then fewer moves, then weight.
   */
  run(depth) {
    const E = this.engine, board = this.board.clone(), W = board.width, H = board.height;
    const flags = E.flags;
    const f = (x, y) => flags === null ? 0 : flags[y][x];
    const banned = E.firstWaveNoTypes;
    const simOptions = this.simOptions();
    const seen = new Map();          // grid + held cell -> the most moves left that were searched from it
    const cands = new Map();         // path text -> candidate
    const dirs = E.dirs;
    const startSet = E.startCells ? new Set(E.startCells.map(c => c.x + ',' + c.y)) : null;
    const pick = this.startList ? new Set(this.startList.map(c => c.x + ',' + c.y)) : null;
    const path = [];
    const moveNames = [];
    let stopped = null;
    this.stats.rungs++;

    const keyOf = (b, x, y) => {
      let s = '';
      for (let gy = 0; gy < H; gy++) { const row = b.grid[gy]; for (let gx = 0; gx < W; gx++) s += String.fromCharCode(48 + row[gx]); }
      return s + String.fromCharCode(48 + y * W + x);
    };

    const evaluate = () => {
      // 1. cheap: a static scan of the drag board. Batch 1 needs a group, no group of a banned colour, and no marked rune in it.
      const groups = BoardSimulator.findComboGroups(board, simOptions.sealedColumns, simOptions.flags, BoardSimulator.twosIn(1, simOptions.twoMatch), simOptions.noSolvableTypes);
      if (groups.length === 0) return;
      for (const g of groups) if (banned.includes(g.type)) return;
      // 2. the marked runes through all batches (no skyfall)
      const t = trackMarks(board, this.marks, simOptions);
      if (!t.batchOf.every(b => b >= 2)) return;
      // 3. the other gates of the solver (hazards, shields, clear-all, first-wave-have ...) and the weight
      const final = path[path.length - 1];
      if (E.endCells !== null && !E.endCells.some(e => final.x === e.x && final.y === e.y)) return;
      if (E.avoidEndCells !== null && E.avoidEndCells.has(final.x * 10 + final.y)) return;
      const { weight, sim } = E.calculateWeight(board);
      if (weight === -Infinity) return;
      const sd = E.steerFor(board, sim);
      if (!(sd.hazardOk && sd.shieldOk && sd.reserveOk && sd.curseOk && sd.clearAllOk && sd.firstWaveNoOk && sd.keepOk && sd.firstWaveHaveOk && sd.firstWaveHaveEnhancedOk)) return;
      const key = path.map(p => p.x + ',' + p.y).join(' ');
      if (cands.has(key)) return;
      cands.set(key, {
        startX: path[0].x, startY: path[0].y,
        path: path.map(p => ({ x: p.x, y: p.y })), moves: moveNames.slice(),
        score: weight, comboCount: sd.comboCount, firstCombos: sd.firstCombos, firstAttrCombos: sd.firstAttrCombos,
        firstRunes: sd.firstRunes, firstClearedByType: sd.firstClearedByType, firstEnhancedByType: sd.firstEnhancedByType, chains: sd.chains,
        board: board.clone(), markBatches: t.batchOf.slice(),
      });
      if (cands.size > this.keep * 8) trim();
    };
    const lastBatch = c => Math.max(...c.markBatches);
    const better = (a, b) => (b.comboCount - a.comboCount) || (lastBatch(a) - lastBatch(b)) || (a.moves.length - b.moves.length) || (b.score - a.score);
    const trim = () => {
      const all = [...cands.entries()].sort((a, b) => better(a[1], b[1])).slice(0, this.keep);
      cands.clear();
      for (const [k, v] of all) cands.set(k, v);
    };

    const dfs = (x, y, left, prev) => {
      if (stopped) return;
      if (path.length > 1) evaluate();
      if (left === 0) return;
      for (const dir of dirs) {
        if (prev && dir.dx === -prev.dx && dir.dy === -prev.dy) continue;
        const nx = x + dir.dx, ny = y + dir.dy;
        if (nx < 0 || nx >= W || ny < 0 || ny >= H) continue;
        if (f(nx, ny) & CELL_FLAGS.NO_SWAP) continue;
        if (this.stats.states >= this.maxStates) { stopped = 'states'; return; }
        if ((this.stats.states & 1023) === 0 && this.deadline !== Infinity && Date.now() > this.deadline) { stopped = 'time'; return; }
        applyDragSwap(board, x, y, nx, ny, path.length, E.convertType, E.convertCount);
        this.stats.states++;
        const key = keyOf(board, nx, ny);
        const before = seen.get(key);
        if (before === undefined || before < left - 1) {
          seen.set(key, left - 1);
          path.push({ x: nx, y: ny }); moveNames.push(dir.name);
          // a touch on a TOUCH_ENDS cell ends the move: the route may END there (an answer), never goes on
          if (f(nx, ny) & CELL_FLAGS.TOUCH_ENDS) evaluate(); else dfs(nx, ny, left - 1, dir);
          path.pop(); moveNames.pop();
        }
        board.swap(nx, ny, x, y);     // undo (the plain swap: conversions are refused by the caller)
        if (stopped) return;
      }
    };

    for (let sy = 0; sy < H && !stopped; sy++) for (let sx = 0; sx < W && !stopped; sx++) {
      if (f(sx, sy) & (CELL_FLAGS.NO_PICKUP | CELL_FLAGS.TOUCH_ENDS)) continue;
      if (startSet && !startSet.has(sx + ',' + sy)) continue;
      if (pick && !pick.has(sx + ',' + sy)) continue;
      path.length = 0; moveNames.length = 0;
      path.push({ x: sx, y: sy });
      dfs(sx, sy, depth, null);
    }
    if (stopped) this.stats.stopped = stopped;
    trim();
    const out = [...cands.values()].sort(better);
    this.stats.candidates += out.length;
    return out;
  }
}

module.exports = { DissolveLaterSearch, trackMarks, stallInfo };
