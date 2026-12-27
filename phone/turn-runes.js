'use strict';
/*
Work order 173 (issue #167, 轉化): "the first N touched runes turn into the type of the start rune", an option of the ordinary solver: autospin.js --convert=start:N (N 1 to 99), in the frame modes and with a
typed board, beside the other rules of a wave. The search is the one of algorithm.js (convertType START_TYPE: which start rune and which route is its choice). Here is what stands around it: what cannot go
beside the option, which runes a turning touch may enter, what counting proves, and the last look at the plan by code that is not the search (replayRoute of convert-start.js).

THE RULE (the owner, 2026-12-27, and the recorded moves of order 131):
  1. The rune that the finger picks up (the start rune) keeps its type, and it does not count.
  2. Each of the first N MOVES turns the rune that the finger enters into the type of the start rune, at the touch. It counts by move: a rune that is entered again counts again.
  3. Later moves turn nothing. All of this is over before the first batch clears.
No recording shows what a turning touch does to a rune that is not plain: a frozen, locked, shielded, enhanced or marked one, or one that the owner set. So the first N moves never enter such a cell, and the
route never starts there. After them it is a cell as every other one. A rune with the eye badge is plain here: the recorded routes start on such runes and turn them.
Two more things that the turned runes do not take away: a rune of a type that must stay (--keep), and one of a type that must clear (--clear-all), unless the start rune is of the same type.
*/
const { START_TYPE, CELL_FLAGS, FROZEN } = require('../algorithm.js');
const { replayRoute } = require('./convert-start');

const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const cellText = (x, y) => `${x},${y}`;

/** N of the value of --convert (`start:N`), or null for the other form (`TYPE:N`, a card skill with ONE type). A wrong number is an error. */
function parse(value) {
  const m = /^start(?::(.*))?$/i.exec(String(value ?? '').trim());
  if (m === null) return null;
  if (!/^[1-9][0-9]?$/.test(m[1] ?? '')) throw new Error(`--convert=start:N: N is the number of touched runes that turn, 1 to 99 (got "${value}")`);
  return Number(m[1]);
}
/** The same for a whole command line: does it ask for turned runes? (The combo policy asks this.) */
const asked = args => args.some((a, i) => /^--convert=start(?::|$)/i.test(a) || (a === '--convert' && /^start(?::|$)/i.test(String(args[i + 1] ?? ''))));

/**
 * The cells that a turning touch may not enter: [{x, y, why}]. CELLS: the cells of autospin's reader, FLAGS: their flags, LABEL: the name of a cell, NAMED: the cells that the caller names (--no-turn-cell: the
 * tools see marks on the picture that the reader of one frame does not).
 */
function unturnable(cells, flags, label, named) {
  const out = [];
  cells.forEach((row, y) => row.forEach((c, x) => {
    const badge = !!(c.badge || c.eyeBadge);
    const why = label(c) !== NAMES[c.type] || c.thorn || flags[y][x] !== 0 ? 'mark' : c.marked ? 'mark' : c.enhanced && !badge ? 'enhanced' : named.some(p => p.x === x && p.y === y) ? 'named' : null;
    if (why) out.push({ x, y, why });
  }));
  return out;
}

/**
 * What counting says, before any search. Only ONE type can grow, the one of the start rune, by N runes at most; each turned rune is one less of another type.
 * BOARD: the values of the solver. FLAGS: its flags, with NO_TURN. START: the cell of a pinned start, or null. STAY: the types whose runes no turning touch takes away.
 */
function counting(board, flags, n, { start = null, stay = [], baseType }) {
  const all = Array(6).fill(0), free = Array(6).fill(0), starts = Array(6).fill(0);   // the runes of each type; those that a turning touch may enter; those on which the route may start
  board.grid.forEach((row, y) => row.forEach((v, x) => {
    if (v < 0 || v === FROZEN) return;
    const t = baseType(v), f = flags[y][x];
    all[t]++;
    if ((f & (CELL_FLAGS.NO_TURN | CELL_FLAGS.NO_SWAP)) === 0) free[t]++;
    if ((f & (CELL_FLAGS.NO_TURN | CELL_FLAGS.NO_PICKUP | CELL_FLAGS.TOUCH_ENDS)) === 0 && (start === null || (start.x === x && start.y === y))) starts[t]++;
  }));
  /** The most combos that the numbers allow. NEED(t): the runes of a combo of type t, or Infinity when the type gives none. */
  const most = need => {
    let best = 0;
    for (let s = 0; s < 6; s++) {
      if (starts[s] === 0) continue;
      let left = [0];   // left[k]: the most combos of the other types after k of their runes have turned
      for (let t = 0; t < 6; t++) {
        if (t === s) continue;
        const can = stay.includes(t) ? 0 : free[t], next = Array(Math.min(n, left.length - 1 + can) + 1).fill(-1);
        left.forEach((combos, k) => { for (let j = 0; j <= can && k + j <= n; j++) next[k + j] = Math.max(next[k + j], combos + Math.floor((all[t] - j) / need(t))); });
        left = next;
      }
      left.forEach((combos, k) => { best = Math.max(best, combos + Math.floor((all[s] + k) / need(s))); });
    }
    return best;
  };
  /** SHORT: types with fewer runes than one combo needs, [{t, n, need}]. Those that no start rune can help: one type alone can grow, when the route can start on it and N is enough. */
  const stillShort = short => (short.length === 1 && starts[short[0].t] > 0 && short[0].n + n >= short[0].need ? [] : short);
  return { all, free, starts, most, stillShort };
}

/** The last look at a plan, by code that is not the search: the route on the board of before, with the rule above. Returns {problem: a text or null, model: what replayRoute says}. */
function replayed(board, sol, n, flags, stay, baseType) {
  const values = board.grid.flat(), after = sol.board.grid.flat();
  let model;
  try { model = replayRoute(values, sol.path, n, true); } catch (e) { return { problem: e.message, model: null }; }
  const start = sol.path[0], turning = sol.path.slice(0, n + 1), bad = turning.filter(p => (flags[p.y][p.x] & CELL_FLAGS.NO_TURN) !== 0);
  const wrong = after.map((v, i) => (v === model.after[i] ? null : cellText(i % 6, Math.floor(i / 6)))).filter(Boolean);
  const count = (list, t) => list.filter(v => v >= 0 && v !== FROZEN && baseType(v) === t).length, lost = stay.filter(t => count(model.after, t) < count(values, t));
  const problem = bad.length ? `the turning moves enter ${bad.map(p => cellText(p.x, p.y)).join(' ')}, and no recording shows what turns there`
    : wrong.length ? `the replay of the route leaves another board than the search at ${wrong.join(' ')}`
    : lost.length ? `a turned rune takes ${lost.map(t => NAMES[t]).join(',')} away that has to stay or to clear`
    : !(model.startType >= 0 && model.startType <= 5) ? `the start rune at ${cellText(start.x, start.y)} is not plain` : null;
  return { problem, model };
}

module.exports = { START_TYPE, parse, asked, unturnable, counting, replayed };
