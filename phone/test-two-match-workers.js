'use strict';
// Order 163, round 2: 2消 (work order 168: the colours that clear in twos, in every batch, in the first one only, or in each but the first) in the worker threads of phone/parallel.js (work order 134).
// BoardSimulator.twoMatchWhen is a setting of the PROCESS, and a worker thread has its own copy of algorithm.js. A worker that does not get the setting counts by twos in every batch, and no error
// comes: the plan is another one, or its combos are wrong. So here, for each function of parallel.js that starts workers, and for each of the three kinds:
//   1. each worker gets the setting (and the shield rule, the other setting of the process);
//   2. one plan with 1 worker (no thread: this process searches), with 2 workers and with the default number (for the beam also in 2 threads);
//   3. the counts that come with the plan are those of BoardSimulator in this thread.
// `workers` is the split of the search: it can decide the plan of a beam that throws states away (work order 134, phone/test-split-134.js). So the beams here are wide enough to keep every state.
// At the end: --shape-cells and --l-groups count by three, so they refuse 2消 by its name.
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

// Each worker that parallel.js starts from here on, with the data that it got. The class is changed before parallel.js takes it.
const threads = require('worker_threads'), started = [];
threads.Worker = class extends threads.Worker { constructor(file, options) { super(file, options); started.push(options.workerData); } };
const { Board, BoardSimulator, parseShieldRule, solveRearrangeConvertAware } = require('../algorithm.js');
const parallel = require('./parallel.js');

const LETTERS = 'wfgldh', KINDS = ['all', 'first', 'later'], [WATER, FIRE, WOOD, LIGHT, DARK, HEART] = [0, 1, 2, 3, 4, 5];
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => [...r].map(c => LETTERS.indexOf(c)))); return b; };
const rowsOf = b => b.grid.map(row => row.map(type => LETTERS[type]).join('')).join('/');
const route = cells => cells.map(c => `${c.x},${c.y}`).join(' ');
const tests = [];
const test = (name, fn) => tests.push({ name, fn });

// ---- the functions that start workers --------------------------------------------------------------------------------------------------------------------------------------------------------------
const OWNER = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl', ARENA = 'wwldwd/wfhdgw/fdhhwg/fwdfdl/hfgwdw';   // the board of the owner's battle of 2026-12-26, and one of an arena battle (2026-12-17)
const SPLIT = 'wdgldg/lwwdhh/dhhdhd/dfwwlf/lhwdgg';   // the first board of CONVERT_CASES in test-split-134.js: the 30 runes that the demand wants cannot all clear in threes (2 Fire)
const row = (y, ...columns) => columns.map(x => ({ x, y }));
const convert = { convertType: WOOD, convertCount: Infinity, minFirstRunes: 30, exactFirstRunes: true, rearrangeBeamWidth: 6, rearrangeMaxSteps: 4, coverageMaxAttempts: 60 };
// WORK: what the workers of the function do. TWOS: the colours that clear in twos. LANES: the default number of workers also with so many threads. SEEN: the kinds in which a worker that counts by twos in every batch gives another answer (the default: both).
const CASES = [
  { name: 'solveDoraParallel', work: 'dora', rows: OWNER, twos: [HEART, WATER], options: { minFirstCombos: 4, beamWidth: 30000, maxPath: 6 }, lanes: [2] },
  { name: 'solveExactRunesParallel', work: 'exact', rows: ARENA, twos: [HEART, WATER], options: { minFirstRunes: 10, exactFirstRunes: true, maxPath: 8, exactBeamWidth: 4000, startCells: row(2, 1, 2, 3, 4) } },
  { name: 'solveClearAllParallel', work: 'clear-all', rows: ARENA, twos: [HEART, WATER], options: { clearTypes: [FIRE], beamWidth: 100, maxPath: 18, startCells: row(1, 1, 4) } },
  { name: 'solveHaveParallel', work: 'have', rows: ARENA, twos: [HEART, WATER, LIGHT, DARK], options: { firstWaveHaveTypes: [WATER, DARK], beamWidth: 60, maxPath: 14, startCells: row(2, 2, 3) } },
  { name: 'solveMaxFirstCombosParallel', work: 'dora', rows: OWNER, twos: [HEART, WATER], options: { beamWidth: 30000, maxPath: 5, plannerBeamWidth: 10, plannerMaxPath: 5 } },
  // The conversion search asks for the first batch only, so `first` and `all` give one answer; there only the data of the workers can show the fault.
  { name: 'solveRearrangeConvertAwareParallel', work: 'rearrange-convert-worker', rows: SPLIT, twos: [HEART], options: { ...convert, conversionCandidates: 8 }, seen: ['later'] },
  { name: 'solveRearrangeConvertAwareParallel', work: 'rearrange-convert-worker', rows: SPLIT, twos: [FIRE, HEART], options: { ...convert, conversionCandidates: 12 }, kinds: ['later'], seen: ['later'] }
];
/** What an answer says, in one form for the six functions. The conversion search brings several drags and no counts: its caller counts the last board. */
function said(answer) {
  if (answer.drags) return { route: answer.drags.map(d => route(d.path)).join(' | '), board: rowsOf(answer.board), counts: null };
  const plan = answer.solution === undefined ? answer : answer.solution;
  return { route: route(plan.path), board: rowsOf(plan.board), counts: [plan.firstCombos, plan.comboCount, plan.chains, plan.firstRunes, plan.firstClearedByType] };
}
function counted(rows, twoMatch) {
  const sim = BoardSimulator.resolve(board(rows), { twoMatch });
  return [sim.firstCombos, sim.totalCombos, sim.chains, sim.firstRunes, sim.firstClearedByType];
}
/** FN() under the kind WHEN and with a shield rule that changes nothing here (no rune of these boards has a shield): it is the other setting that a worker must get. */
async function under(when, fn) {
  const rule = BoardSimulator.shieldRule;
  Object.assign(BoardSimulator, { twoMatchWhen: when, shieldRule: parseShieldRule('keep_one') });
  try { return await fn(); } finally { parallel.setThreads(null); Object.assign(BoardSimulator, { twoMatchWhen: 'all', shieldRule: rule }); }
}

for (const { name, work, rows, twos, options, lanes = [], kinds = KINDS, seen = ['first', 'later'] } of CASES) {
  const settings = [[1, null], [2, null], [undefined, null], ...lanes.map(n => [undefined, n])];   // [workers, threads]; undefined and null: the default
  const ask = async (workers, threads = null) => { started.length = 0; parallel.setThreads(threads); return said(await parallel[name](board(rows), { ...options, twoMatch: twos }, workers)); };
  test(`${name}, ${twos.map(t => LETTERS[t]).join('')} in twos, ${kinds.join(' ')}: one plan with 1, 2 and the default number of workers, and the counts of this thread`, async () => {
    const plan = {}, all = async when => JSON.stringify(await under(when, async () => { const { route: r, board: b } = await ask(1); return [r, counted(b, twos)]; }));
    for (const when of kinds) {
      plan[when] = await all(when);
      await under(when, async () => {
        let first = null;
        for (const [workers, atOnce] of settings) {
          const answer = await ask(workers, atOnce), what = `${when}, workers ${workers ?? 'default'}, threads ${atOnce ?? 'default'}`;
          assert.strictEqual(started.length > 0, workers !== 1, `${what}: ${started.length} workers started`);
          for (const data of started) assert.deepStrictEqual([data.mode, data.twoMatchWhen, data.shieldRule], [work, when, BoardSimulator.shieldRule], `${what}: what a worker got`);
          if (answer.counts) assert.deepStrictEqual(answer.counts, counted(answer.board, twos), `${what}: the counts of the plan against BoardSimulator in this thread`);
          first ??= answer;
          assert.deepStrictEqual(answer, first, `${what}: the plan of 1 worker`);
        }
      });
    }
    plan.all ??= await all('all');
    for (const when of seen) assert.notStrictEqual(plan[when], plan.all, `${when}: a worker that counts by twos in every batch must be seen here`);
  });
}

test('review 163, step 3 of the merge: the conversion pool against the sequential function, a demand of 30 runes, Fire and Heart in twos, `later`', async () => {
  // Without twoMatchWhen in its workers the pool said that the demand is met (30 runes by twos) and gave another board. test-split-134.js and test-two-match-when.js passed all the same.
  const options = { convertType: WOOD, convertCount: Infinity, minFirstRunes: 30, exactFirstRunes: true, rearrangeBeamWidth: 20, rearrangeMaxSteps: 10, conversionCandidates: 12, twoMatch: [FIRE, HEART] };
  await under('later', async () => {
    const want = said(solveRearrangeConvertAware(board(SPLIT), options)), pool = await parallel.solveRearrangeConvertAwareParallel(board(SPLIT), options);
    assert.deepStrictEqual(said(pool), want);
    assert.deepStrictEqual([pool.poolStats.prefix, pool.poolStats.committed, pool.poolStats.satisfied], [4, 8, false], 'the pool looked at the eight candidates after the first four, and none meets the demand');
    assert.ok(counted(want.board, [FIRE, HEART])[3] < 30);
  });
});

test('parallel.js is the one file that starts a worker, and each place hands the settings over', () => {
  // For the next place: BoardSimulator.shieldRule, BoardSimulator.twoMatchWhen and BoardSimulator.keepTypes (work order 170) belong into its workerData, and nothing but the numbers of a plan says so when one is not there.
  const places = fs.readdirSync(__dirname).filter(file => file.endsWith('.js') && !file.startsWith('test-')).flatMap(file => fs.readFileSync(path.join(__dirname, file), 'utf8').split('new Worker(').slice(1).map(text => [file, text.slice(0, 600)]));
  assert.deepStrictEqual(places.map(([file]) => file), ['parallel.js', 'parallel.js'], 'the shards (runWorker) and the lanes of the conversion search');
  for (const [, text] of places) for (const name of ['shieldRule', 'twoMatchWhen', 'keepTypes', 'keepPrice', 'fallChances', 'prefer', 'preferPrice', 'demands', 'mostPrice']) assert.ok(text.includes(`${name}: BoardSimulator.${name}`), `${name} is not in: new Worker(${text}`);
});

// ---- the targets that count by three ---------------------------------------------------------------------------------------------------------------------------------------------------------------
/** The real program on a typed board, as somebody starts it: { code, stop (its ABORT line), plan (is there one?) }. */
function program(rows, ...options) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'two-match-'));
  try {
    fs.writeFileSync(path.join(dir, 'board.txt'), rows.split('/').map(r => [...r].join(' ')).join('\n') + '\n');
    const run = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', path.join(dir, 'board.txt'), '--dry', '--raw-board-log', ...options], { encoding: 'utf8' }), text = run.stdout + run.stderr;
    return { code: run.status, stop: (text.match(/^\[TOS\] ABORT=.*$/gm) || []).join('\n'), plan: /^\[TOS\] (?:PATH|SOLVE|DRY_RUN)\b/m.test(text) };
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
}
const refused = (rows, options, words) => {
  const run = program(rows, ...options);
  assert.deepStrictEqual([run.code, run.plan], [0, false], run.stop);
  assert.ok(run.stop.startsWith(`[TOS] ABORT=${words}`) && run.stop.endsWith('(no touch sent)') && !run.stop.includes('\n'), run.stop);
  return run.stop;
};

test('--shape-cells refuses 2消 by its name: the marked cells and the combos beside them are counted by three', () => {
  const rows = 'dhhwld/hglgwg/fwfwdf/gwlwlh/lgffdf', shape = ['--shape-cells=3,1+4,1+5,1+5,2+5,3:w', '--max-moves=60', '--search-ms=0', '--search-states=20000'];
  assert.strictEqual(program(rows, ...shape).plan, true, 'without 2消 there is a plan');
  const line = refused(rows, [...shape, '--2-match=h'], 'shape-with-rule --2-match=h cannot be combined with --shape-cells; accepted beside it: ');
  assert.ok(!line.split('accepted beside it: ')[1].includes('2-match'), line);
  for (const when of KINDS) refused(rows, [...shape, '--2-match=h,w', `--2-match-when=${when}`], `shape-with-rule --2-match=h,w --2-match-when=${when} cannot be combined with --shape-cells; `);
});

test('--l-groups refuses 2消 by its name: the L groups and the combos beside them are counted by three', () => {
  const rows = 'dglhhf/gglddw/wgldlf/dwhglf/dfhgfd', groups = ['--l-groups=1', '--search-states=30000'];
  assert.strictEqual(program(rows, ...groups).plan, true, 'without 2消 there is a plan');
  const line = refused(rows, [...groups, '--2-match=h'], 'mech-combined --2-match=h cannot be combined with a mechanic target; only ');
  assert.ok(!line.split('; only ')[1].includes('2-match'), line);
  for (const when of KINDS) refused(rows, [...groups, '--2-match=h,w', `--2-match-when=${when}`], 'mech-combined --2-match=h,w cannot be combined with a mechanic target; ');
});

// A promise that never settles empties the event loop, and Node ends with exit 0 before the last line: that must not pass (as in test-split-134.js).
let finished = false;
process.on('exit', () => { if (!finished) { console.log('FAIL the test file ended before all tests ran'); process.exitCode = 1; } });
(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e.stack || e)); }
  }
  console.log(`${tests.length - failed} of ${tests.length} passed`);
  finished = true;
  process.exitCode = failed ? 1 : 0;
})();
