'use strict';
// Work order 134 (issue #85): the plan must not depend on the number of CPUs or on which worker ends first.
// phone/parallel.js: the SPLIT (`workers`, --workers; default the constant 15) decides the plan; the THREADS (cores - 1, --threads) only the speed.
// What this file proves, with counts of work and no clock (every search here stops by work: no deadline, --search-ms=0):
//   1. the default split is 15 with 1, 2, 12, 16 and 64 logical CPUs (before: cores - 1);
//   2. the same board gives the SAME answer (path, score, work count) with 2, 6, 10 and 16 threads, by a faked CPU count and by setThreads:
//      the beam search, the exact rune search, the clear-all planner and the conversion candidates;
//   3. the conversion search: the walk rule (commitInOrder) commits what the sequential walk commits for 300 candidate lists with answers in a hostile
//      order (where the rule of before, the first ANSWER wins, picks another candidate), and the real pool equals the sequential function of algorithm.js;
//   4. the command line: `--threads 2|6|10|16` print the same lines but the times; a bad --threads value is refused;
//   5. NEGATIVE: another split (--workers) DOES give another search (the work count differs), so the equality above is not empty.
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const { Board, BoardSimulator, solveRearrangeConvertAware } = require('../algorithm.js');
const parallel = require('./parallel.js');

const AUTOSPIN = path.join(__dirname, 'autospin.js');
const LETTERS = 'wfgldh';
const THREADS = [2, 6, 10, 16];
const readBoard = file => {
  const rows = fs.readFileSync(file, 'utf8').split(/\r?\n/).map(r => r.trim()).filter(r => r && !r.startsWith('#')).map(r => r.split(/\s+/).map(t => LETTERS.indexOf(t[0])));
  const b = new Board(6, 5); b.fromArray(rows); return b;
};
const mk = rows => { const b = new Board(6, 5); b.fromArray(rows); return b; };
const W6A = () => readBoard(path.join(__dirname, 'fixtures', 'combo8', 'w6a.txt'));
const B2W4A = () => readBoard(path.join(__dirname, 'fixtures', 'combo8', 'b2w4a.txt'));

// The machine as the solver sees it: os.cpus() with N entries. parallel.js reads it at every call.
const realCpus = os.cpus;
function withCpus(n, fn) {
  os.cpus = () => Array.from({ length: n }, () => ({}));
  return Promise.resolve().then(fn).finally(() => { os.cpus = realCpus; });
}
const pathText = sol => sol.path.map(p => `${p.x},${p.y}`).join(' ');
const doraFacts = sol => ({ path: pathText(sol), score: sol.score, combos: sol.comboCount, first: sol.firstCombos, work: sol.workStates });
const dragFacts = r => ({ drags: r.drags.map(d => d.path.map(p => `${p.x},${p.y}`).join(' ')), board: r.board.grid.map(row => row.join('')).join('/') });

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

test('the default split is the constant 15 on every machine; the threads are cores - 1, at most the shards, at least 1', async () => {
  for (const cpus of [1, 2, 12, 16, 64]) await withCpus(cpus, () => assert.strictEqual(parallel.defaultWorkers(), 15, `cpus ${cpus}`));
  assert.strictEqual(parallel.DEFAULT_SPLIT, 15);
  await withCpus(1, () => assert.strictEqual(parallel.threadsFor(15), 1));
  await withCpus(2, () => assert.strictEqual(parallel.threadsFor(15), 1));
  await withCpus(12, () => assert.strictEqual(parallel.threadsFor(15), 11));
  await withCpus(16, () => assert.strictEqual(parallel.threadsFor(15), 15));
  await withCpus(64, () => { assert.strictEqual(parallel.threadsFor(15), 15); assert.strictEqual(parallel.threadsFor(4), 4); });
  parallel.setThreads(3);
  try { await withCpus(64, () => assert.strictEqual(parallel.threadsFor(15), 3)); await withCpus(2, () => assert.strictEqual(parallel.threadsFor(15), 3)); assert.strictEqual(parallel.threadsFor(2), 2); }
  finally { parallel.setThreads(null); }
  for (const bad of [0, -1, 1.5, NaN, '4']) assert.throws(() => parallel.setThreads(bad), /whole number/, String(bad));
  await withCpus(16, () => assert.strictEqual(parallel.threadsFor(15), 15, 'a refused value changes nothing'));
});

test('shards: the results come back in shard order, whichever shard ends first, and at most `threads` shards run at once', async () => {
  const payloads = Array.from({ length: 15 }, (_, i) => ({ i }));
  for (const threads of [1, 2, 6, 10, 16]) {
    let running = 0, most = 0;
    const ended = [];
    const run = p => new Promise(resolve => {
      running += 1; most = Math.max(most, running);
      setTimeout(() => { running -= 1; ended.push(p.i); resolve(`shard ${p.i}`); }, (15 - p.i) * 3);   // a later shard ends sooner
    });
    parallel.setThreads(threads);
    try { assert.deepStrictEqual(await parallel.runShards(payloads, run), payloads.map(p => `shard ${p.i}`), `threads ${threads}`); }
    finally { parallel.setThreads(null); }
    assert.strictEqual(most, Math.min(threads, 15), `threads ${threads}: at most that many at once`);
    if (threads > 1) assert.notDeepStrictEqual(ended, payloads.map(p => p.i), 'the shards did not end in shard order');
  }
});

test('beam search: the same answer and the same work count with 2, 6, 10 and 16 threads (a faked CPU count), and with 2 CPUs (1 thread)', async () => {
  const opts = { beamWidth: 900, maxPath: 30 };
  for (const make of [W6A, B2W4A]) {
    const seen = [];
    for (const threads of (make === W6A ? [1, ...THREADS] : THREADS)) seen.push(doraFacts(await withCpus(threads + 1, () => parallel.solveDoraParallel(make(), opts, parallel.defaultWorkers()))));
    for (const facts of seen.slice(1)) assert.deepStrictEqual(facts, seen[0]);
    assert.ok(seen[0].work > 10000 && seen[0].path.split(' ').length > 5, JSON.stringify(seen[0]));
  }
});

test('beam search with a work budget: the share of a shard comes from the split, so the stop point is the same with every thread count', async () => {
  const opts = { beamWidth: 900, maxPath: 30, maxStates: 20000 };
  const seen = [];
  for (const threads of THREADS) seen.push(doraFacts(await withCpus(threads + 1, () => parallel.solveDoraParallel(W6A(), opts, 15))));
  for (const facts of seen.slice(1)) assert.deepStrictEqual(facts, seen[0]);
  const free = doraFacts(await parallel.solveDoraParallel(W6A(), { beamWidth: 900, maxPath: 30 }, 15));
  assert.ok(seen[0].work < free.work, `the budget stopped the search: ${seen[0].work} of ${free.work}`);
});

test('NEGATIVE: another split is another search (the work count differs), and the split 1 is the sequential solver', async () => {
  const opts = { beamWidth: 900, maxPath: 30 };
  const a = doraFacts(await parallel.solveDoraParallel(W6A(), opts, 15));
  const b = doraFacts(await parallel.solveDoraParallel(W6A(), opts, 11));   // what a machine with 12 logical CPUs searched before this order
  assert.notStrictEqual(a.work, b.work, 'split 15 and split 11 do other work');
  const one = doraFacts(await parallel.solveDoraParallel(W6A(), opts, 1));
  assert.notStrictEqual(one.work, a.work);
});

test('exact rune search and clear-all planner: the same answer with 2, 6, 10 and 16 threads (setThreads)', async () => {
  const fire = mk([[1, 0, 2, 3, 4, 5], [0, 1, 2, 3, 4, 5], [1, 0, 3, 2, 5, 4], [0, 2, 1, 4, 3, 5], [2, 0, 4, 1, 5, 3]]);
  const exact = [], clear = [];
  try {
    for (const threads of THREADS) {
      parallel.setThreads(threads);
      const e = await parallel.solveExactRunesParallel(W6A(), { minFirstRunes: 9, exactFirstRunes: true, maxPath: 14, exactBeamWidth: 300, beamWidth: 300, maxStates: 400000 }, 15);
      exact.push({ reason: e.reason, work: e.workStates, path: e.solution ? pathText(e.solution) : null });
      const c = await parallel.solveClearAllParallel(fire, { clearTypes: [1], beamWidth: 300, maxPath: 40 }, 15);
      clear.push({ reason: c.reason, tried: c.targetsTried, work: c.workStates, path: c.solution ? pathText(c.solution) : null });
    }
  } finally { parallel.setThreads(null); }
  for (const facts of exact.slice(1)) assert.deepStrictEqual(facts, exact[0]);
  for (const facts of clear.slice(1)) assert.deepStrictEqual(facts, clear[0]);
  assert.ok(exact[0].work > 0 && clear[0].tried > 1, JSON.stringify([exact[0], clear[0]]));
});

// ---- the conversion candidates ----
// The rule of the walk alone (parallel.commitInOrder), against an independent sequential walk, with answers that arrive in a hostile order.
function lcg(seed) { let x = seed >>> 0; return () => { x = (Math.imul(x, 1664525) + 1013904223) >>> 0; return x / 4294967296; }; }
function makeList(rand) {
  const n = 1 + Math.floor(rand() * 14), want = 20;
  const list = [];
  for (let i = 0; i < n; i++) {
    const bound = 10 + Math.floor(rand() * 16);                       // 10..25; doomed below 20
    const cheap = rand() < 0.2 ? null : Math.min(bound, 6 + Math.floor(rand() * 16));
    const dear = Math.min(bound, (cheap ?? 6) + Math.floor(rand() * 6));
    list.push({ bound, doomed: bound < want, cheap, dear });
  }
  list.sort((x, y) => y.bound - x.bound);                              // as orderConversionCandidatesByBound
  return { list, want };
}
const value = (c, allowExpensive, want) => { const runes = allowExpensive ? c.dear : c.cheap; return runes === null ? { empty: true } : { runes, ok: runes >= want }; };
function walkState() {
  const st = { best: null, budget: 1, log: [] };
  st.record = r => { if (r.empty) return false; if (st.best === null || (r.ok && !st.best.ok) || (r.ok === st.best.ok && r.runes > st.best.runes)) st.best = r; return r.ok; };
  st.prunable = c => c.doomed && st.best !== null && st.best.runes >= c.bound;
  return st;
}
function sequential({ list, want }) {                                  // the loop of solveRearrangeConvertAware, on the model
  const st = walkState();
  for (let i = 0; i < list.length; i++) {
    const c = list[i];
    if (st.prunable(c)) continue;
    const allow = !c.doomed || st.budget > 0;
    if (c.doomed && st.budget > 0) st.budget -= 1;
    st.log.push(`${i}:${allow ? 'dear' : 'cheap'}`);
    if (st.record(value(c, allow, want))) break;
  }
  return { log: st.log, best: st.best };
}
function ordered({ list, want }, lanes, delay) {
  const st = walkState();
  return parallel.commitInOrder({
    count: list.length, lanes,
    doomed: i => list[i].doomed, prunable: i => st.prunable(list[i]),
    budgetLeft: () => st.budget > 0, spendBudget: () => { st.budget -= 1; },
    record: r => { st.log.push(r.tag); return st.record(r); },
    compute: (i, allow) => new Promise(resolve => setTimeout(() => resolve({ ...value(list[i], allow, want), tag: `${i}:${allow ? 'dear' : 'cheap'}` }), delay(i))),
  }).then(stats => ({ log: st.log, best: st.best && { runes: st.best.runes, ok: st.best.ok }, stats }));
}
function firstAnswerWins({ list, want }, delay) {                      // the rule of before this order, on the model: all at once, the first satisfying ANSWER wins
  const answers = list.map((c, i) => ({ i, at: delay(i), r: value(c, true, want) })).filter(a => a.r.ok).sort((x, y) => x.at - y.at);
  return answers.length ? answers[0].i : null;
}

test('the walk rule: 300 candidate lists, answers in a hostile order, 1 to 16 lanes: the commits are the commits of the sequential walk', async () => {
  const rand = lcg(134);
  const runs = [];
  let raced = 0, withPrune = 0, withCheap = 0;
  for (let n = 0; n < 300; n++) {
    const model = makeList(rand);
    const want = sequential(model);
    if (want.log.some(t => t.endsWith('cheap'))) withCheap += 1;
    if (want.log.length < model.list.length && !(want.best && want.best.ok)) withPrune += 1;
    const late = i => (model.list.length - i) * 2;                     // a later candidate answers sooner
    const jitter = lcg(n + 1); const noise = model.list.map(() => Math.floor(jitter() * 6));
    const first = model.list.findIndex((c, i) => value(c, true, model.want).ok && !c.doomed);
    if (first !== -1 && firstAnswerWins(model, late) !== first) raced += 1;
    for (const lanes of [1, 2, 6, 10, 16]) for (const delay of [late, i => noise[i]]) {
      runs.push(ordered(model, lanes, delay).then(got => {
        assert.deepStrictEqual(got.log, want.log, `list ${n} lanes ${lanes}`);
        assert.deepStrictEqual(got.best, want.best && { runes: want.best.runes, ok: want.best.ok }, `list ${n} lanes ${lanes}`);
        assert.strictEqual(got.stats.committed, want.log.length);
        assert.strictEqual(got.stats.satisfied, !!(want.best && want.best.ok));
      }));
    }
  }
  await Promise.all(runs);
  // The lists are not empty of the hard cases: the old rule would have picked another candidate, the prune rule and the cheap pass were used.
  assert.ok(raced >= 20, `lists where "the first answer wins" picks another candidate: ${raced}`);
  assert.ok(withPrune >= 20 && withCheap >= 20, `lists with a pruned candidate: ${withPrune}, with a cheap pass: ${withCheap}`);
});

test('the walk rule: no lanes is refused, an error of a lane ends the walk with that error, an empty list ends at once', async () => {
  const base = { count: 3, doomed: () => false, prunable: () => false, budgetLeft: () => true, spendBudget: () => {}, record: () => false };
  await assert.rejects(parallel.commitInOrder({ ...base, lanes: 0, compute: async () => ({}) }), /lanes must be at least 1/);
  await assert.rejects(parallel.commitInOrder({ ...base, lanes: 2, compute: async i => { if (i === 1) throw new Error('lane broke'); return {}; } }), /lane broke/);
  await assert.rejects(parallel.commitInOrder({ ...base, lanes: 2, compute: async () => undefined }), /gave no result/);
  assert.deepStrictEqual(await parallel.commitInOrder({ ...base, count: 0, lanes: 4, compute: async () => ({}) }), { committed: 0, computed: 0, satisfied: false });
});

test('the lanes: a worker that ends while it has no job fails the NEXT job of its lane at once; a worker that ends in a job fails that job (review 134 L1)', async () => {
  const { EventEmitter } = require('events');
  const made = [];
  const make = () => { const w = new EventEmitter(); w.posted = []; w.postMessage = m => w.posted.push(m); w.terminate = () => { w.terminated = true; }; made.push(w); return w; };
  const pool = parallel.lanePool(3, make);
  assert.strictEqual(made.length, 3);
  const first = pool.compute(0, { n: 1 });
  made[0].emit('message', 'answer 1');
  assert.strictEqual(await first, 'answer 1');
  made[1].emit('exit', 1);                                             // lane 1 is idle: nobody waits for it now
  await assert.rejects(pool.compute(1, { n: 2 }), /solver worker exited with code 1/);
  assert.deepStrictEqual(made[1].posted, [], 'nothing is posted to a worker that has ended');
  const busy = pool.compute(2, { n: 3 });
  made[2].emit('error', new Error('worker broke'));
  await assert.rejects(busy, /worker broke/);
  await assert.rejects(pool.compute(2, { n: 4 }), /worker broke/);
  const again = pool.compute(0, { n: 5 });                             // a healthy lane still works
  made[0].emit('message', 'answer 5');
  assert.strictEqual(await again, 'answer 5');
  made[0].emit('exit', 0);                                             // a clean exit is not an error
  pool.stop();
  assert.ok(made.every(w => w.terminated));
  made[0].emit('exit', 1);                                             // the exit that terminate() causes is not kept as an error
  assert.strictEqual(made[0].dead, undefined);
  // (the walk ends with the error of a lane: the test of commitInOrder above, 'lane broke')
});

// The real pool: two demands that the first four candidates (computed in the main thread) do not meet, each against the sequential function of algorithm.js.
const CONVERT_CASES = [
  ['a demand that no candidate meets (two stranded Fire runes: the prune rule and the one expensive grant)', [[0, 4, 2, 3, 4, 2], [3, 0, 0, 4, 5, 5], [4, 5, 5, 4, 5, 4], [4, 1, 0, 0, 3, 1], [3, 5, 0, 4, 2, 2]],
    { convertType: 2, convertCount: Infinity, minFirstRunes: 30, exactFirstRunes: true, rearrangeBeamWidth: 20, rearrangeMaxSteps: 10, conversionCandidates: 12 }],
  ['a demand without a rune count (first combos 9: no candidate is pruned, every one is computed)', [[4, 1, 0, 3, 2, 5], [1, 4, 0, 3, 2, 5], [0, 1, 4, 3, 2, 5], [3, 0, 1, 4, 2, 5], [2, 3, 0, 1, 4, 5]],
    { convertType: 2, convertCount: Infinity, minFirstCombos: 9, rearrangeBeamWidth: 20, rearrangeMaxSteps: 10, conversionCandidates: 8, coverageMaxAttempts: 200 }],
];
for (const [name, rows, options] of CONVERT_CASES) {
  test(`conversion candidates, ${name}: 2, 6, 10 and 16 threads give the answer of the sequential function`, async () => {
    const want = dragFacts(solveRearrangeConvertAware(mk(rows), options));
    assert.ok(want.drags.length > 0);
    try {
      for (const threads of THREADS) {
        parallel.setThreads(threads);
        const got = await parallel.solveRearrangeConvertAwareParallel(mk(rows), options, 15);
        assert.deepStrictEqual(dragFacts(got), want, `threads ${threads}`);
        assert.match(got.engine, /^ConvertAware\(\w+,candidates=\d+,workers=\d+\)$/);
        assert.ok(got.poolStats && got.poolStats.prefix === 4 && got.poolStats.threads <= threads, JSON.stringify(got.poolStats));   // the pool did walk the rest of the list
      }
    } finally { parallel.setThreads(null); }
  });
}

// ---- the command line ----
const TIMES = /\b(ms|SOLVE ms)=\d+/g;
const cli = args => spawnSync(process.execPath, [AUTOSPIN, '--dry', '--raw-board-log', '--work-log', '--search-ms=0', ...args], { encoding: 'utf8' });
const lines = r => (r.stdout + r.stderr).replace(TIMES, 'ms=N');

test('command line: --threads 2, 6, 10 and 16 print the same plan, the same work counts and WORKERS=15; only the times differ', async () => {
  const board = path.join(__dirname, 'fixtures', 'combo8', 'w6f2.txt');
  const base = cli(['--board', board, '--total-combos=8+', '--max-moves=32']);
  assert.strictEqual(base.status, 0, base.stdout + base.stderr);
  assert.match(base.stdout, /\[TOS\] WORKERS=15 /);
  assert.match(base.stdout, /\[TOS\] PATH=\d,\d /);
  assert.match(base.stdout, /\[TOS\] SEARCH_WORK states=\d+ of 4000000/);
  for (const threads of THREADS) {
    const r = cli(['--board', board, '--total-combos=8+', '--max-moves=32', `--threads=${threads}`]);
    assert.strictEqual(r.status, 0, r.stdout + r.stderr);
    assert.strictEqual(lines(r), lines(base), `threads ${threads}`);
  }
});

test('command line: a bad --threads value is refused before any search (no plan line)', async () => {
  const board = path.join(__dirname, 'fixtures', 'combo8', 'w6f2.txt');
  for (const bad of ['0', '-2', 'x', '1.5', '']) {
    const r = cli(['--board', board, `--threads=${bad}`]);
    assert.notStrictEqual(r.status, 0, `--threads=${bad}`);
    assert.match(r.stdout + r.stderr, /--threads must be a whole number from 1 to 9999/);
    assert.ok(!/\[TOS\] PATH=/.test(r.stdout), r.stdout);
  }
});

// A promise that never settles empties the event loop: Node then ends the process with exit 0 before the last line. That must not pass.
let finished = false;
process.on('exit', () => { if (!finished) { console.log('FAIL the test file ended before all tests ran (a promise of a test never settled)'); process.exitCode = 1; } });

(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    const t0 = Date.now();
    try { await fn(); console.log(`PASS ${name} (${((Date.now() - t0) / 1000).toFixed(1)} s)`); }
    catch (e) { failed += 1; console.log('FAIL ' + name + '\n' + (e && e.stack ? e.stack : e)); }
  }
  console.log(`${tests.length - failed}/${tests.length} passed`);
  finished = true;
  process.exit(failed ? 1 : 0);
})();
