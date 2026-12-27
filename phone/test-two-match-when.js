'use strict';
// Work order 168 (2消): the colours that the team clears in twos (--2-match), in every batch, in the first batch only, or in every batch but the first (--2-match-when=all|first|later).
// BoardSimulator.twosIn is the one place that says which colours count by two in a batch. Here: that rule; the simulator against a slow count written in other words; each bound and each search
// that counts runs of ONE batch; the worker threads; the lines and the refusals of autospin.js. The plans on real boards are counted a second time in Python (test_wo168_twos.py).
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { Board, BoardSimulator, DoraSolver, HaveSearch, ExactRunesSearch, TargetPlanner, RearrangeCoveragePlanner, computeMaxFirstRunesBound, computeMaxFirstCombosBound, computeMaxTotalCombosBound, solveMaxFirstCombos, betterFirstBatch } = require('../algorithm.js');
const { solveDoraParallel, solveClearAllParallel, solveMaxFirstCombosParallel } = require('./parallel.js');
const { trackMarks } = require('./dissolve-later.js');

const LETTERS = 'wfgldh', H = 5, D = 4, KINDS = ['all', 'first', 'later'];
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => [...r].map(c => c === '.' ? -1 : LETTERS.indexOf(c)))); return b; };
const under = (when, fn) => { const old = BoardSimulator.twoMatchWhen; BoardSimulator.twoMatchWhen = when; try { return fn(); } finally { BoardSimulator.twoMatchWhen = old; } };
const each = fn => KINDS.map(when => under(when, () => fn(when)));
const tests = [];
const test = (name, fn) => tests.push({ name, fn });

// The same rule in other words, on strings: the longest line through a rune, then a flood of the runes that clear. TWOS(batch) = the letters that clear in twos in it.
function slow(rows, twos) {
  let g = rows.split('/').map(r => [...r]);
  const out = [];
  for (let batch = 1; ; batch++) {
    const at = (x, y) => (g[y] || [])[x], two = twos(batch);
    const run = (x, y, dx, dy) => { let n = 0; while (at(x + dx * (n + 1), y + dy * (n + 1)) === at(x, y)) n++; return n; };
    const gone = [];
    for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) {
      if (at(x, y) !== '.' && Math.max(run(x, y, 1, 0) + run(x, y, -1, 0), run(x, y, 0, 1) + run(x, y, 0, -1)) + 1 >= (two.includes(at(x, y)) ? 2 : 3)) gone.push(y * 6 + x);
    }
    if (!gone.length) return out;
    const left = new Set(gone);
    let groups = 0;
    while (left.size) {
      groups++;
      const todo = [left.values().next().value];
      left.delete(todo[0]);
      while (todo.length) {
        const c = todo.pop(), x = c % 6, y = (c - x) / 6;
        for (const [u, v] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) if (left.has(v * 6 + u) && u >= 0 && u < 6 && at(u, v) === at(x, y)) { left.delete(v * 6 + u); todo.push(v * 6 + u); }
      }
    }
    out.push([groups, gone.length]);
    for (const c of gone) g[(c - c % 6) / 6][c % 6] = '.';
    for (let x = 0; x < 6; x++) {
      const stay = g.map(r => r[x]).filter(c => c !== '.');
      for (let y = 0; y < 5; y++) g[y][x] = stay[y - (5 - stay.length)] || '.';
    }
  }
}
const sizes = sim => { const out = []; let i = 0; if (sim.chains) out.push([sim.firstCombos, sim.firstRunes]); i = sim.firstCombos; const rest = sim.groups.slice(i); return { first: out[0] || [0, 0], later: [rest.length, rest.reduce((n, g) => n + g.cells.length, 0)], chains: sim.chains }; };

test('twosIn: which colours clear in twos, by batch and kind; no colour stays no colour', () => {
  assert.strictEqual(BoardSimulator.twoMatchWhen, 'all');   // the default of a new process: every caller of before
  const said = each(() => [1, 2, 3].map(batch => BoardSimulator.twosIn(batch, [H])));
  assert.deepStrictEqual(said, [[[H], [H], [H]], [[H], null, null], [null, [H], [H]]]);
  assert.deepStrictEqual(each(() => [BoardSimulator.twosIn(1, null), BoardSimulator.twosIn(2, undefined)]), [[null, null], [null, null], [null, null]]);
});

test('resolve on boards counted by hand', () => {
  const counts = rows => each(() => { const s = BoardSimulator.resolve(board(rows), { twoMatch: [H] }); return [s.firstCombos, s.totalCombos, s.chains]; });
  // a pair of Hearts on the board that the finger leaves: a combo of the first batch, for `all` and `first`
  assert.deepStrictEqual(counts('....../....../....../....../hhwfgl'), [[1, 1, 1], [1, 1, 1], [0, 0, 0]]);
  // three Woods clear, then the two Hearts lie side by side: a combo of a later batch, for `all` and `later`
  assert.deepStrictEqual(counts('....../h...../g...../g...../ghwfld'), [[1, 2, 2], [1, 1, 1], [1, 2, 2]]);
  // both at once: the pair at the right clears first for `first`; for `later` it waits for the batch of the Woods
  assert.deepStrictEqual(counts('....../h...../g...../g...../ghwfhh'), [[2, 3, 2], [2, 2, 1], [1, 3, 2]]);
  // without 2消 the kind changes nothing
  assert.deepStrictEqual(each(() => { const s = BoardSimulator.resolve(board('....../h...../g...../g...../ghwfhh'), {}); return [s.firstCombos, s.totalCombos]; }), [[1, 1], [1, 1], [1, 1]]);
});

test('resolve against a slow count on random boards, for each kind', () => {
  let seed = 168, later = 0, differ = 0;
  const rand = n => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return Math.floor(seed / 0x7fffffff * n) % n; };
  for (let n = 0; n < 250; n++) {
    const rows = Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => LETTERS[rand(6)]).join('')).join('/');
    const two = [...LETTERS].filter(() => rand(3) === 0).join('');
    const all = each(when => {
      const sim = BoardSimulator.resolve(board(rows), { twoMatch: [...two].map(c => LETTERS.indexOf(c)) });
      const want = slow(rows, batch => when === 'all' || (when === 'first') === (batch === 1) ? two : '');
      const got = sizes(sim);
      assert.deepStrictEqual([got.first, got.later, got.chains], [want[0] || [0, 0], want.slice(1).reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0]), want.length], `${rows} ${two} ${when}`);
      later += want.length > 1;
      return sim.totalCombos;
    });
    differ += new Set(all).size > 1;
  }
  assert.ok(later > 150 && differ > 100, `${later} boards with a second batch, ${differ} with other counts by kind`);
});

test('the bounds: the first batch counts by two for `all` and `first`, the whole move for each kind', () => {
  const b = board('hhhhww/ffffgg/llllll/dddddd/ggwwff');   // 4 Hearts, 4 Water, 6 Fire, 4 Wood, 6 Light, 6 Dark
  assert.deepStrictEqual(each(() => computeMaxFirstCombosBound(b, { twoMatch: [H, 0] })), [2 + 2 + 2 + 1 + 2 + 2, 11, 1 + 1 + 2 + 1 + 2 + 2]);
  assert.deepStrictEqual(each(() => computeMaxFirstCombosBound(b, {})), [9, 9, 9]);
  assert.deepStrictEqual(each(() => computeMaxTotalCombosBound(b, { twoMatch: [H, 0] }).bound), [11, 11, 11]);
  const two = board('hhffff/ffwwww/wwgggg/ggllll/lldddd');   // 2 Hearts, 4 Dark
  const options = { twoMatch: [H], minFirstRunes: 30 };
  assert.deepStrictEqual(each(() => computeMaxFirstRunesBound(two, options)), [30, 30, 28]);
  assert.deepStrictEqual(each(() => ExactRunesSearch.impossible(two, options) !== null), [false, false, true]);   // two Hearts can clear in the first batch, or not
  assert.deepStrictEqual(each(() => ExactRunesSearch.impossible(two, { twoMatch: [H], minFirstRunes: 2, exactFirstRunes: true }) !== null), [false, false, true]);
  // the bound is a bound: no random board has more combos than it says
  let seed = 5;
  const rand = n => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return Math.floor(seed / 0x7fffffff * n) % n; };
  for (let n = 0; n < 400; n++) {
    const r = new Board(6, 5); r.fromArray(Array.from({ length: 5 }, () => Array.from({ length: 6 }, () => rand(6))));
    each(() => {
      const twoMatch = [rand(6), rand(6)], sim = BoardSimulator.resolve(r, { twoMatch });
      assert.ok(sim.firstCombos <= computeMaxFirstCombosBound(r, { twoMatch }) && sim.totalCombos <= computeMaxTotalCombosBound(r, { twoMatch }).bound && sim.firstRunes <= computeMaxFirstRunesBound(r, { twoMatch }));
    });
  }
});

test('the planners of the first batch: lines of two only when the first batch clears in twos', () => {
  const b = board('hwfgld/wfgldw/fgldwf/gldwfg/ldwfgh');   // two Hearts, far from each other
  const options = { twoMatch: [H], firstWaveHaveTypes: [H], maxPath: 24, haveBeamWidth: 300, maxStates: 120000 };
  assert.deepStrictEqual(each(() => new TargetPlanner(b, options).haveSets(H).length), [25 + 24, 25 + 24, 20 + 18]);   // 49 places for a line of two, 38 for a line of three
  assert.deepStrictEqual(each(() => new RearrangeCoveragePlanner(b, options).minRunOf(H)), [2, 2, 3]);
  each(when => {
    const found = new HaveSearch(b, options).solve();
    const sim = found === null ? null : BoardSimulator.resolve(found.board, { twoMatch: [H] });
    assert.strictEqual(sim !== null && sim.firstClearedByType[H] === 2, when !== 'later', when);
  });
  // with a third Heart in the far corner the search for `later` must bring all three into one line (with lines of two it looks at the pair and finds nothing)
  const far = board('hhfgld/wfgldw/fgldwf/gldwfg/ldwfgh');
  const cleared = each(() => { const found = new HaveSearch(far, { twoMatch: [H], firstWaveHaveTypes: [H], maxPath: 16, haveBeamWidth: 40, maxStates: 120000 }).solve(); return found === null ? null : BoardSimulator.resolve(found.board, { twoMatch: [H] }).firstClearedByType[H]; });
  assert.deepStrictEqual(cleared, [2, 2, 3]);
});

test('no target of threes is no proof when a colour clears in twos in the first batch', () => {
  // Found with the board of the owner's battle of 2026-12-26: `at least 10 in the first batch` with Heart and Water in twos ended after half a second with `NOT_FOUND by count: ... no board
  // arrangement can meet the demand`, because the planner lays lines of three (9 at most on this board). The next rung of the ladder finds 10.
  const b = board('lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl'), why = (n, more = {}) => new TargetPlanner(b, { minFirstCombos: n, twoMatch: [H, 0], ...more }).solve().reason;
  assert.deepStrictEqual(each(() => why(10)), ['no-target-of-threes', 'no-target-of-threes', 'no-feasible-target']);
  assert.deepStrictEqual(each(() => why(12)), ['no-feasible-target', 'no-feasible-target', 'no-feasible-target']);   // 11 by the colour counts, by twos: this one is a proof
  assert.deepStrictEqual(each(() => why(10, { twoMatch: null })), ['no-feasible-target', 'no-feasible-target', 'no-feasible-target']);
  assert.deepStrictEqual(each(() => why(10, { firstWaveNoTypes: [H, 0] })), ['no-feasible-target', 'no-feasible-target', 'no-feasible-target']);   // the two colours may not clear in the first batch
  const narrow = [0, 1, 2, 3, 4], all = (types, more = {}) => new TargetPlanner(b, { clearTypes: types, twoMatch: [H], sealedColumns: narrow, maxPath: 10, ...more }).solve().reason;   // five Hearts, and one column in which runes clear
  assert.deepStrictEqual(each(() => all([H])), each(() => all([H], { twoMatch: null })));   // a line of five fits: the same targets
  assert.deepStrictEqual(each(() => all([3])), ['no-feasible-target', 'no-feasible-target', 'no-feasible-target']);   // ten Lights and one column: Light needs three, so this is a proof
  assert.deepStrictEqual(each(() => all([3], { twoMatch: [3] })), ['no-target-of-threes', 'no-target-of-threes', 'no-feasible-target']);
});

test('the clear-all driver of the worker threads gives the same reason', async () => {
  // Review 168B, L3: autospin.js asks solveClearAllParallel and not TargetPlanner.solve, and nothing looked at its reason. Ten Lights and one column in which runes clear: no line of threes fits.
  const b = board('lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl'), options = { clearTypes: [3], sealedColumns: [0, 1, 2, 3, 4], maxPath: 10 };
  for (const [when, twoMatch, reason] of [['all', [3], 'no-target-of-threes'], ['first', [3], 'no-target-of-threes'], ['later', [3], 'no-feasible-target'], ['all', [H], 'no-feasible-target'], ['all', null, 'no-feasible-target']]) {
    const old = BoardSimulator.twoMatchWhen;
    BoardSimulator.twoMatchWhen = when;
    try { assert.strictEqual((await solveClearAllParallel(b, { ...options, twoMatch }, 2)).reason, reason, `${when} ${twoMatch}`); } finally { BoardSimulator.twoMatchWhen = old; }
  }
});

test('ExactRunesSearch counts the first batch, and its answer is the count of the simulator', () => {
  const b = board('hwfgld/wfgldw/fgldwf/gldwfg/hdwfgl');
  each(when => {
    const search = new ExactRunesSearch(b, { twoMatch: [H], minFirstRunes: 5, exactFirstRunes: true, maxPath: 10, exactBeamWidth: 80, maxStates: 60000 });
    const sol = search.solve();
    if (sol === null) return assert.strictEqual(when, 'later');
    const sim = BoardSimulator.resolve(sol.board, { twoMatch: [H] });
    assert.deepStrictEqual([sim.firstRunes, sol.firstRunes, sol.comboCount], [5, 5, sim.totalCombos], when);
    if (when !== 'later') assert.strictEqual(sim.firstClearedByType[H], 2, 'five runes: a line of three and a pair of Hearts');
    return undefined;
  });
});

test('--dissolve-later follows a rune through the batches of its kind', () => {
  const b = board('....../h...../g...../g...../ghwfld');   // the Hearts meet after the Woods are gone
  assert.deepStrictEqual(each(() => trackMarks(b, [{ x: 0, y: 1 }], { twoMatch: [H] }).batchOf[0]), [2, 0, 2]);
  const pair = board('....../....../....../....../hhwfgl');
  assert.deepStrictEqual(each(() => trackMarks(pair, [{ x: 0, y: 4 }], { twoMatch: [H] }).batchOf[0]), [1, 1, 0]);
});

test('the worker threads count as this thread does', async () => {
  const b = board('lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl');   // the board of the owner's battle of 2026-12-26
  const seen = {};
  for (const when of KINDS) {
    const old = BoardSimulator.twoMatchWhen;
    BoardSimulator.twoMatchWhen = when;
    try {
      const options = { twoMatch: [H, 0], minFirstCombos: 5, beamWidth: 200, maxPath: 30 };
      const sol = await solveDoraParallel(b, options, 3), one = new DoraSolver(b, options).solve();
      for (const s of [sol, one]) {
        const sim = BoardSimulator.resolve(s.board, { twoMatch: [H, 0] });
        assert.deepStrictEqual([s.firstCombos, s.comboCount, s.chains], [sim.firstCombos, sim.totalCombos, sim.chains], when);
      }
      seen[when] = [sol.firstCombos, sol.comboCount];
    } finally { BoardSimulator.twoMatchWhen = old; }
  }
  assert.strictEqual(BoardSimulator.twoMatchWhen, 'all');
  assert.ok(seen.first[0] >= 5 && seen.all[0] >= 5, JSON.stringify(seen));
});

test('issue #151: the most combos of the first batch: a second search aims at the limit by threes, and the better plan stays', async () => {
  // A recorded board on which the one search, aimed at the limit by twos (9), ended with 5 combos; before order 168 it aimed at the limit by threes and found 8.
  const b = board('ghddgf/hdgdwg/ghglhh/wwhlhl/lhdggh'), options = { twoMatch: [H], plannerBeamWidth: 1, plannerMaxPath: 1 };
  for (const most of [await solveMaxFirstCombosParallel(b, options, 15), solveMaxFirstCombos(b, options)]) {
    assert.deepStrictEqual([most.achieved, most.bound], [8, 9]);
    assert.strictEqual(BoardSimulator.resolve(most.solution.board, { twoMatch: [H] }).firstCombos, 8);
  }
  // a plan with more combos never takes the place of one that keeps a demand which it breaks itself
  const plan = rows => { const p = board(rows), sim = BoardSimulator.resolve(p, {}); return { board: p, firstCombos: sim.firstCombos }; };
  const two = plan('wwwfgl/fffgld/gldwfg/ldwfgl/dwfgld'), one = plan('wwwfgl/ffgfld/gldwfg/ldwfgl/dwfgld'), better = options => betterFirstBatch(board('wwwfgl/ffgfld/gldwfg/ldwfgl/dwfgld'), options, two, one);
  assert.deepStrictEqual([two.firstCombos, one.firstCombos], [2, 1]);
  assert.deepStrictEqual([better({}), better({ firstWaveNoTypes: [1] }), better({ keepTypes: [1] }), better({ firstWaveNoTypes: [0] })], [true, false, false, true]);   // (the last one: both break it)
});

test('issue #151: the wide rungs also run after a missed "at least N" when a type clears in twos, and not without one', () => {
  const file = path.join(os.tmpdir(), `two-wide-${process.pid}.txt`);
  fs.writeFileSync(file, 'l l d h h l\nl g h l w g\nw l l w w g\nd w w l f l\nd f h f h l\n');
  try {
    const wide = (...options) => /WIDE_WORK states=0 of 40000 .*stopped_by=states/.test(spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--workers=2', '--search-ms=0', '--search-states=40000', '--max-moves=120', ...options], { encoding: 'utf8' }).stdout);   // (a budget that the ladder uses up: only the start of the wide rungs is looked at)
    assert.deepStrictEqual([wide('--2-match=h', '--first-combos=10+'), wide('--2-match=h', '--first-combos=10'), wide('--first-combos=9+'), wide('--2-match=h', '--2-match-when=later', '--first-combos=9+')], [true, true, false, false]);
  } finally { fs.unlinkSync(file); }
});

test('autospin.js: the lines of each kind, the default, and what it refuses', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'two-match-'));
  try {
    const file = path.join(dir, 'board.txt');
    fs.writeFileSync(file, 'l l d h h l\nl g h l w g\nw l l w w g\nd w w l f l\nd f h f h l\n');
    const run = (...options) => spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--workers=2', '--search-ms=0', ...(options.some(o => o.startsWith('--search-states=')) ? [] : ['--search-states=60000']), ...options], { encoding: 'utf8' }).stdout;
    const lines = text => text.split(/\r?\n/).filter(l => /TWO_MATCH|ABORT=/.test(l));
    assert.deepStrictEqual(lines(run('--2-match=h')), ['[TOS] TWO_MATCH=Heart (dissolve at a run of 2)']);   // as before this order
    assert.deepStrictEqual(lines(run('--2-match=h', '--2-match-when=all')), ['[TOS] TWO_MATCH=Heart (dissolve at a run of 2)']);
    assert.deepStrictEqual(lines(run('--2-match=h', '--2-match-when=first')), ['[TOS] TWO_MATCH=Heart (dissolve at a run of 2 in the first batch, at 3 after it)', '[TOS] TWO_MATCH_WHEN=first']);
    assert.deepStrictEqual(lines(run('--2-match=h', '--2-match-when=later')), ['[TOS] TWO_MATCH=Heart (dissolve at a run of 2 after the first batch, at 3 in it)', '[TOS] TWO_MATCH_WHEN=later']);
    for (const wrong of [['--2-match-when=first'], ['--2-match=h', '--2-match-when=second'], ['--2-match=h', '--2-match-when='], ['--2-match-when=all']]) assert.match(run(...wrong), /ABORT=two-match-when /, wrong.join(' '));
    // a target that lines of three cannot make: the ladder goes on and finds it; for `later` it is a proof
    const ten = when => run('--2-match=h,w', `--2-match-when=${when}`, '--first-combos=10+', '--max-moves=120', '--search-states=1500000');
    for (const when of ['all', 'first']) { const text = ten(when); assert.match(text, /PLANNER=failed reason=no-target-of-threes /, when); assert.match(text, /\[TOS\] SOLVE [^\n]* first=1[0-9] /, when); assert.match(text, /\[TOS\] DRY_RUN=1/, when); }
    assert.match(ten('later'), /NOT_FOUND by count: the planner shows/);
    // the demands of the first batch: one Dark pair is enough only when the first batch clears in twos
    const few = (...options) => (run('--first-wave-have=f,h,l', ...options).match(/ABORT=first-wave-have-too-few [^:]*/) || [''])[0];
    fs.writeFileSync(file, 'l l d h h l\nl g h l w g\nw l l w w g\nd w w l d l\nd f h f h l\n');
    assert.deepStrictEqual([few(), few('--2-match=f'), few('--2-match=f', '--2-match-when=first'), few('--2-match=f', '--2-match-when=later')],
      ['ABORT=first-wave-have-too-few need 3 Fire, board has 2', '', '', 'ABORT=first-wave-have-too-few need 3 Fire, board has 2']);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e.stack || e)); }
  }
  console.log(`${tests.length - failed} of ${tests.length} passed`);
  process.exitCode = failed ? 1 : 0;
})();
