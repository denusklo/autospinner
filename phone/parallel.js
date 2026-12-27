'use strict';
/**
 * Parallel solve driver — Node worker_threads sharding for the two slow
 * engines (DoraSolver beam search and TargetPlanner clear-all routing).
 * Node-ONLY: algorithm.js stays browser-pure; all threading lives here.
 *
 * DoraSolver sharding (solveDoraParallel): a wide beam is data-parallel per
 * step, but per-step synchronization would ship the whole beam between
 * threads 100 times. Instead: run a short PREFIX in-process with the full
 * beam (DoraSolver emitFrontier), split the resulting frontier round-robin
 * by score rank across K workers, and let each worker finish the remaining
 * steps independently at beamWidth/K (DoraSolver seedBeam). Total expansion
 * work stays ~= the sequential run, wall time ~= 1/K. This shards even a
 * pinned --start (1 seed cell), which start-cell partitioning cannot.
 * The result is a PARTITIONED beam, not the sequential beam: each shard
 * prunes locally, so the pick can differ slightly from the single-threaded
 * answer in either direction (verify.js PW proves prefix+resume itself is
 * exact; the partitioning is the only source of divergence).
 *
 * Clear-all sharding (solveClearAllParallel): coverage targets are mutually
 * independent routing problems — planned once in-process (cheap), routed in
 * parallel via TargetPlanner.solveClearAll(targetsOverride). Merge keeps the
 * serial tie-break: most total combos, then earliest-planned target.
 */

const { Worker, isMainThread, parentPort, workerData } = require('worker_threads');
const os = require('os');
const { Board, BoardSimulator, DoraSolver, TargetPlanner, RearrangeSolver, RearrangeCoveragePlanner, decomposeRearrangement, solveRearrangeConvertAware, computeMovableComponents, enumerateConversionCandidates, buildConvertedBoard, orderConversionCandidatesByBound, applyDragSwap, solveMaxFirstCombos, computeMaxFirstCombosBound, betterFirstBatch, FROZEN, SHIELD_BASE, CURSE_BASE, baseType, ExactRunesSearch, keepOk, demandsOk, START_TYPE, runesOf } = require('../algorithm.js');

// Work order 74: the shield rule (BoardSimulator.shieldRule) is a process-wide setting. A worker is a new isolate with its own copy of
// algorithm.js, so the driver hands the rule over in workerData and the worker sets it before it builds any solver.
if (!isMainThread && workerData && workerData.shieldRule !== undefined) BoardSimulator.shieldRule = workerData.shieldRule;
if (!isMainThread && workerData && workerData.twoMatchWhen !== undefined) BoardSimulator.twoMatchWhen = workerData.twoMatchWhen;   // work order 168 (2消): the same for the batches in which two runes are enough
if (!isMainThread && workerData && workerData.keepTypes !== undefined) BoardSimulator.keepTypes = workerData.keepTypes;   // work order 170 (--keep): the same for the colours that may clear in no batch
if (!isMainThread && workerData && workerData.keepPrice !== undefined) { BoardSimulator.keepPrice = workerData.keepPrice; BoardSimulator.fallChances = workerData.fallChances; }   // and for the runes that fall in (part 2)
if (!isMainThread && workerData && workerData.prefer !== undefined) { BoardSimulator.prefer = workerData.prefer; BoardSimulator.preferPrice = workerData.preferPrice; }   // work order 170 (--prefer): and for the wish
if (!isMainThread && workerData && workerData.demands !== undefined) { BoardSimulator.demands = workerData.demands; BoardSimulator.mostPrice = workerData.mostPrice; }   // work order 179: and for the demands of an enemy's shield

/**
 * Work order 134 (issue #85): the SPLIT and the THREADS are two numbers.
 *
 * The split (the `workers` argument of every function here, `--workers N` of autospin.js) is LOGICAL: it says into how many shards the
 * frontier, the targets or the start cells are dealt, how wide the beam of a shard is and which share of the work budget a shard gets.
 * It decides the plan, so it must not come from the machine. Its default is the constant DEFAULT_SPLIT = 15: the value that
 * `cores - 1` gave on the development machine (16 logical CPUs), so the split of that machine is the split of before: a search that
 * stops by work gives there the plan of before (107 of 107 cached solver outputs are equal, work counts too). One search can answer
 * otherwise there than before: the conversion search, see solveRearrangeConvertAwareParallel. Before this order the default was
 * `os.cpus().length - 1`: a machine with 12 logical CPUs split into 11 shards and gave ANOTHER plan for the same board.
 *
 * The threads (how many shards run at the same time) come from the machine: `cores - 1`, at most the number of shards, at least 1;
 * `--threads N` of autospin.js (setThreads) overrides it. Every shard runs in a worker of its own and the results are merged in shard
 * order, so the thread count and the order in which the workers end change the speed only, never the plan.
 * What still depends on the machine: a wall-clock limit (`deadline`, --search-ms above 0). A search that stops by time holds what a
 * slower or busier machine reached; a search that stops by work (maxStates, --search-ms=0) is the same everywhere.
 * Under a time limit the thread count is part of the machine too (review 134, L5): every shard gets the SAME absolute deadline, and
 * with fewer threads than shards the shards run in waves, so a shard of a later wave has less of the time, or none (a shard that
 * starts after the deadline stops at its first step and gives no route). On a machine with 16 logical CPUs all 15 shards start at
 * once; with 12, 4 of 15 start late.
 */
const DEFAULT_SPLIT = 15;
function defaultWorkers() {
  return DEFAULT_SPLIT;
}
let threadLimit = null;   // null: from the machine
/** Threads for the shards of this process: a positive whole number, or null for the machine default (cores - 1). Speed only. */
function setThreads(n) {
  if (n === null || n === undefined) { threadLimit = null; return; }
  if (!Number.isSafeInteger(n) || n < 1) throw new Error(`threads must be a whole number of at least 1, got ${n}`);
  threadLimit = n;
}
function threadsFor(shards) {
  const machine = threadLimit ?? Math.max(1, os.cpus().length - 1);
  return Math.max(1, Math.min(shards, machine));
}

// Strictly better under DoraSolver's tie-break (weight desc, combos desc,
// moves asc). b may be null. Merging keeps the EARLIER candidate on full
// ties, matching the sequential search's first-found-wins behavior.
function betterSol(a, b) {
  if (b === null) return true;
  if ((BoardSimulator.keepTypes.length > 0 || BoardSimulator.demands !== null) && a.worth !== undefined && b.worth !== undefined && a.worth !== b.worth) return a.worth > b.worth;   // work orders 170 and 179: beside --keep and the demands of a shield, as `better` of DoraSolver.solve (a wish alone is in the weight)
  if (a.score !== b.score) return a.score > b.score;
  if (a.comboCount !== b.comboCount) return a.comboCount > b.comboCount;
  return a.moves.length < b.moves.length;
}
const mergePick = (a, b) => (b !== null && b !== undefined && betterSol(b, a ?? null) ? b : (a ?? null));
// Work order 59: ranking for the escalation ladder (option rankCombosFirst): more total combos, then a shorter route, then weight.
// TURNED (work order 173): and before the route more combos in the first batch.
function betterCombosFirst(a, b, turned = false) {
  if (b === null) return true;
  if (a.worth !== undefined && b.worth !== undefined && a.worth !== b.worth) return a.worth > b.worth;   // work order 170, as above
  if (a.comboCount !== b.comboCount) return a.comboCount > b.comboCount;
  if (turned && a.firstCombos !== b.firstCombos) return a.firstCombos > b.firstCombos;
  if (a.moves.length !== b.moves.length) return a.moves.length < b.moves.length;
  return a.score > b.score;
}

/** How many runes of type T a clear-all wants: all that were on the board; with turned runes (work order 173) all that are of this type when the finger lifts. */
const owed = (sol, options, totals, t) => (options.convertType === START_TYPE ? runesOf(sol.board, t) : totals[t]);

/** Does a finished solution meet every hard demand in `options`? Mirrors the
 * `qualifies` conjunction inside DoraSolver.solve (workers already gate their
 * own picks; this re-derives the flag across the worker boundary). */
function qualifies(sol, options, clearTypeTotals) {
  if (sol.moves.length === 0) return false;
  const last = sol.path[sol.path.length - 1];
  const endCells = options.endCells ?? (options.endCell ? [options.endCell] : null);
  if (endCells && !endCells.some(e => last.x === e.x && last.y === e.y)) return false;
  if (options.avoidEndCells && options.avoidEndCells.some(e => last.x === e.x && last.y === e.y)) return false;
  const minC = options.minFirstCombos ?? 0, minR = options.minFirstRunes ?? 0;
  const minAC = options.minFirstAttrCombos ?? 0;
  if (minC > 0 && (options.exactFirstCombos ? sol.firstCombos !== minC : sol.firstCombos < minC)) return false;
  if (minAC > 0 && (options.exactFirstAttrCombos ? sol.firstAttrCombos !== minAC : sol.firstAttrCombos < minAC)) return false;
  const minT = options.minTotalCombos ?? 0;   // work order 112: the total-combo demand
  if (minT > 0 && (options.exactTotalCombos ? sol.comboCount !== minT : sol.comboCount < minT)) return false;
  if (minR > 0 && (options.exactFirstRunes ? sol.firstRunes !== minR : sol.firstRunes < minR)) return false;
  for (const t of options.clearTypes ?? []) {
    if (sol.firstClearedByType[t] < owed(sol, options, clearTypeTotals, t)) return false;
  }
  for (const t of options.firstWaveNoTypes ?? []) {
    if ((sol.firstClearedByType[t] ?? 0) > 0) return false;
  }
  for (const t of options.firstWaveHaveTypes ?? []) {
    if ((sol.firstClearedByType[t] ?? 0) === 0) return false;
  }
  // Work order 61: the enhanced demand (the solution carries firstEnhancedByType).
  for (const t of options.firstWaveHaveEnhancedTypes ?? []) {
    if (((sol.firstEnhancedByType ?? [])[t] ?? 0) === 0) return false;
  }
  if (!shieldClearAllOk(sol, options) || !keptOk(sol, options) || !demandsMet(sol, options)) return false;
  const wantType = options.wantGroupType ?? null;
  if (wantType !== null) {
    // Best-effort target — sol.firstClearedByType only
    // covers wave 1, but "any wave" needs the full group list, which isn't
    // in the _solution() shape returned across the worker boundary. Cheap
    // to re-derive: one resolve() call per worker result, not per beam step.
    const sim = BoardSimulator.resolve(sol.board, {
      sealedColumns: options.sealedColumns, flags: options.flags, twoMatch: options.twoMatch,
      noSolvableTypes: options.noSolvableTypes, hazardPositions: options.hazardPositions,
      reserveTypes: (options.reserveTypes ?? []).length > 0 ? options.reserveTypes : null,
    });
    if (!sim.groups.some(g => g.type === wantType && g.cells.length === (options.wantGroupSize ?? 0))) return false;
  }
  return true;
}

// Work order 74: the shield rule clear_all (every shielded rune in the first batch) is a hard demand. The solution carries its final
// board; one resolve() per worker result gives the count (the worker already gates its own picks, this is the driver's re-derivation).
function shieldClearAllOk(sol, options) {
  const rule = BoardSimulator.shieldRule;
  if (!rule || rule.mode !== 'clear_all') return true;
  const sim = BoardSimulator.resolve(sol.board, {
    sealedColumns: options.sealedColumns, flags: options.flags, twoMatch: options.twoMatch,
    noSolvableTypes: options.noSolvableTypes, hazardPositions: options.hazardPositions,
  });
  return sim.shieldFirstOk;
}

// Work order 170 (--keep): no rune of a kept colour clears in any batch. Derived again from the final board of the solution, as the rule above.
function keptOk(sol, options) {
  const types = options.keepTypes ?? BoardSimulator.keepTypes;
  return types.length === 0 || keepOk(BoardSimulator.resolve(sol.board, { sealedColumns: options.sealedColumns, flags: options.flags, twoMatch: options.twoMatch, noSolvableTypes: options.noSolvableTypes }), types);
}

// Work order 179: the demands of an enemy's shield, derived again in the same way.
function demandsMet(sol, options) {
  const demands = options.demands !== undefined ? options.demands : BoardSimulator.demands;
  return demands === null || demandsOk(BoardSimulator.resolve(sol.board, { sealedColumns: options.sealedColumns, flags: options.flags, twoMatch: options.twoMatch, noSolvableTypes: options.noSolvableTypes }), demands);
}

function hasDemands(options) {
  return (options.minFirstCombos ?? 0) > 0 || (options.minTotalCombos ?? 0) > 0 || (options.minFirstAttrCombos ?? 0) > 0
    || (options.minFirstRunes ?? 0) > 0
    || (options.clearTypes ?? []).length > 0 || (options.firstWaveNoTypes ?? []).length > 0
    || (options.firstWaveHaveTypes ?? []).length > 0 || (options.firstWaveHaveEnhancedTypes ?? []).length > 0 || (options.wantGroupType ?? null) !== null
    || (options.keepTypes ?? BoardSimulator.keepTypes).length > 0 || (options.demands !== undefined ? options.demands : BoardSimulator.demands) !== null
    || (BoardSimulator.shieldRule && BoardSimulator.shieldRule.mode === 'clear_all');
}

// clearTypes and firstWaveHaveTypes are MANDATORY demands, unlike
// minFirstCombos/minFirstRunes which are optional targets — mirrors
// DoraSolver.solve's sc.clearAllOk/sc.firstWaveHaveOk so a worker's final
// pick can be classified into the bestClearAllOnly tier when it satisfies
// the mandatory demands but missed an unreachable combo/rune target.
function hardDemandsSatisfied(sol, options, clearTypeTotals) {
  for (const t of options.firstWaveNoTypes ?? []) {
    if ((sol.firstClearedByType[t] ?? 0) > 0) return false;
  }
  for (const t of options.firstWaveHaveTypes ?? []) {
    if ((sol.firstClearedByType[t] ?? 0) === 0) return false;
  }
  for (const t of options.firstWaveHaveEnhancedTypes ?? []) {
    if (((sol.firstEnhancedByType ?? [])[t] ?? 0) === 0) return false;
  }
  const clearTypes = options.clearTypes ?? [];
  for (const t of clearTypes ?? []) {
    if (sol.firstClearedByType[t] < owed(sol, options, clearTypeTotals, t)) return false;
  }
  if (!shieldClearAllOk(sol, options) || !keptOk(sol, options) || !demandsMet(sol, options)) return false;
  return true;
}

function reviveBoard(sol) {
  if (sol && sol.board && !(sol.board instanceof Board)) {
    const b = new Board();
    b.fromArray(sol.board);
    sol.board = b;
  }
  return sol;
}

// Driver-managed keys must not leak into worker DoraSolver options.
function plainOptions(options) {
  const o = { ...options };
  delete o.seedBeam;
  delete o.emitFrontier;
  delete o.verbose;
  return o;
}

function runWorker(payload) {
  return new Promise((resolve, reject) => {
    // Bigger young generation: the beam allocates hard (children/paths/key
    // strings) and default scavenger sizing cost ~15% (measured with
    // --max-semi-space-size=64; workers only expose the resourceLimits knob).
    const w = new Worker(__filename, { workerData: { ...payload, shieldRule: BoardSimulator.shieldRule, twoMatchWhen: BoardSimulator.twoMatchWhen, keepTypes: BoardSimulator.keepTypes, keepPrice: BoardSimulator.keepPrice, fallChances: BoardSimulator.fallChances, prefer: BoardSimulator.prefer, preferPrice: BoardSimulator.preferPrice, demands: BoardSimulator.demands, mostPrice: BoardSimulator.mostPrice }, resourceLimits: { maxYoungGenerationSizeMb: 128 } });
    w.once('message', resolve);
    w.once('error', reject);
    w.once('exit', code => { if (code !== 0) reject(new Error(`solver worker exited with code ${code}`)); });
  });
}

/**
 * Work order 134: run one fresh worker per payload, at most threadsFor(payloads.length) at the same time, and give the results in
 * PAYLOAD order (not in the order in which the workers end). A shard never shares a worker with another shard, so its result does not
 * depend on the thread that ran it. `run` (tests only) replaces the worker start.
 */
async function runShards(payloads, run = runWorker) {
  const results = new Array(payloads.length);
  let next = 0;
  const lane = async () => {
    while (next < payloads.length) {
      const i = next++;
      results[i] = await run(payloads[i]);
    }
  };
  await Promise.all(Array.from({ length: threadsFor(payloads.length) }, lane));
  return results;
}

/**
 * Drop-in parallel replacement for `new DoraSolver(board, options).solve()`.
 * Same options, same result shape; async. workers<=1 falls back to the exact
 * sequential solve.
 */
async function solveDoraParallel(board, options = {}, workers = defaultWorkers()) {
  const opts = plainOptions(options);
  const beamWidth = opts.beamWidth ?? 450;
  const maxPath = opts.maxPath ?? 30;
  // Work order 59: work counted in states (workStates on the result); maxStates and deadline stop the search between steps.
  const rank = opts.rankCombosFirst ? (a, b) => betterCombosFirst(a, b, opts.convertType === START_TYPE) : betterSol;
  const mergePick = (a, b) => (b !== null && b !== undefined && rank(b, a ?? null) ? b : (a ?? null));
  if (workers <= 1 || maxPath <= 4) {
    const solver = new DoraSolver(board, opts);
    const r = solver.solve();
    r.workStates = solver.stats.states;
    return r;
  }
  let work = 0;

  // Prefix in-process until the frontier is wide enough to shard (a pinned
  // start seeds only ~3 states at step 1). Prefix steps cost little: the
  // frontier is far below beamWidth this early.
  let steps = Math.min(3, maxPath - 1);
  let pre = new DoraSolver(board, { ...opts, maxPath: steps, emitFrontier: true }).solve();
  work += pre.states;
  let frontier = pre.frontier;
  let best = pre.best, bestQualified = pre.bestQualified, bestHardOnly = pre.bestHardOnly ?? pre.bestClearAllOnly;
  while (frontier.length > 0 && frontier.length < workers * 4 && steps < maxPath - 1) {
    const more = new DoraSolver(board, { ...opts, maxPath: 1, emitFrontier: true, seedBeam: frontier }).solve();
    work += more.states;
    steps += 1;
    frontier = more.frontier;
    best = mergePick(best, more.best);
    bestQualified = mergePick(bestQualified, more.bestQualified);
    bestHardOnly = mergePick(bestHardOnly, more.bestHardOnly ?? more.bestClearAllOnly);
  }

  // Same fallback priority as DoraSolver.solve(): a solution meeting every
  // demand, else one still satisfying the MANDATORY clear-all demand,
  // else the fully-unconstrained best.
  const finalize = () => {
    const pick = bestQualified ?? bestHardOnly ?? best;
    if (pick === null) {
      return { startX: 0, startY: 0, path: [{ x: 0, y: 0 }], moves: [], score: 0, comboCount: 0, firstCombos: 0, firstAttrCombos: 0, firstRunes: 0, firstClearedByType: Array(6).fill(0), chains: 0, board: board.clone(), workStates: work };
    }
    const out = reviveBoard(pick);
    out.workStates = work;
    return out;
  };

  const remaining = maxPath - steps;
  if (frontier.length === 0 || remaining <= 0) return finalize();

  // Round-robin by score rank so every shard spans the score spectrum.
  frontier.sort((a, b) => b.searchScore - a.searchScore);
  const K = Math.min(workers, frontier.length);
  const shards = Array.from({ length: K }, () => []);
  frontier.forEach((s, i) => shards[i % K].push(s));

  const clearTypeTotals = Array(6).fill(0);
  for (let y = 0; y < board.height; y++) {
    for (let x = 0; x < board.width; x++) {
      const v = board.get(x, y);
      // Shielded/cursed runes ARE owed here — both dissolve
      // normally; only true FROZEN runes never dissolve and stay un-owed.
      const bt = baseType(v);
      if (bt >= 0 && bt < FROZEN) clearTypeTotals[bt]++;
    }
  }

  const perBeam = Math.max(32, Math.ceil(beamWidth / K));
  const perMax = Number.isFinite(opts.maxStates ?? Infinity) ? Math.max(1, Math.ceil(Math.max(0, opts.maxStates - work) / K)) : Infinity;
  const results = await runShards(shards.map(shard => ({
    mode: 'dora',
    boardGrid: board.grid,
    options: { ...opts, beamWidth: perBeam, maxPath: remaining, maxStates: perMax },
    seedBeam: shard,
  })));
  for (const r of results) work += (r && r.workStates) || 0;

  const demands = hasDemands(opts);
  for (const r of results) {
    if (!r || r.moves.length === 0) continue;
    const sol = reviveBoard(r);
    if (demands && qualifies(sol, opts, clearTypeTotals)) bestQualified = mergePick(bestQualified, sol);
    else if (((opts.clearTypes ?? []).length > 0 || (opts.firstWaveNoTypes ?? []).length > 0 || (opts.firstWaveHaveTypes ?? []).length > 0 || (opts.firstWaveHaveEnhancedTypes ?? []).length > 0 || (opts.keepTypes ?? BoardSimulator.keepTypes).length > 0 || (opts.demands !== undefined ? opts.demands : BoardSimulator.demands) !== null)
        && hardDemandsSatisfied(sol, opts, clearTypeTotals)) {
      bestHardOnly = mergePick(bestHardOnly, sol);
    } else best = mergePick(best, sol);
  }
  return finalize();
}

// Shared demand-check for the rearrange-convert-aware candidate loop —
// duplicated intentionally (not imported from algorithm.js, which stays
// browser-pure and has no worker-boundary concerns) but kept byte-identical
// to solveRearrangeConvertAware's own `demandMissed` closure so master and
// worker never drift.
function rearrangeConvertDemandMissed(sim, opts, clearTotals) {
  return ((opts.minFirstCombos ?? 0) > 0 && (opts.exactFirstCombos ? sim.firstCombos !== opts.minFirstCombos : sim.firstCombos < opts.minFirstCombos)) ||
    ((opts.minFirstAttrCombos ?? 0) > 0 && (opts.exactFirstAttrCombos ? sim.firstAttrCombos !== opts.minFirstAttrCombos : sim.firstAttrCombos < opts.minFirstAttrCombos)) ||
    ((opts.minFirstRunes ?? 0) > 0 && (opts.exactFirstRunes ? sim.firstRunes !== opts.minFirstRunes : sim.firstRunes < opts.minFirstRunes)) ||
    (opts.clearTypes ?? []).some(t => sim.firstClearedByType[t] < clearTotals[t]) ||
    (opts.firstWaveHaveTypes ?? []).some(t => sim.firstClearedByType[t] === 0);
}

// Evaluate ONE conversion candidate end-to-end — shared by the in-process
// sequential prefix AND the worker-side message handler (same module,
// loaded fresh in both the main thread and every worker), so the two never
// drift out of sync the way hand-duplicated copies would.
//
// shape, mirroring solveRearrangeConvertAware's loop exactly: for
// rune-count demands the cheap RearrangeCoveragePlanner runs FIRST (its
// solutions are exactly realizable, and live profiling put it at ~0.4s vs
// ~31-35s for a beam-160 RearrangeSolver pass); the expensive beam runs
// only when the planner missed AND the master granted `allowExpensive`
// (withheld for bound-doomed candidates once the best-effort budget is
// spent). Returns `{path, empty: true}` when nothing was produced.
function evaluateRearrangeConvertCandidate(board, opts, clearTotals, path, allowExpensive = true) {
  const convertedBoard = buildConvertedBoard(board, path, opts.convertType);
  const minRunes = opts.minFirstRunes ?? 0;
  const missed = s => rearrangeConvertDemandMissed(s, opts, clearTotals);
  let candidateBoard = null, engine = null, sim = null;

  if (minRunes > 0) { // planner-first fast path
    const planned = new RearrangeCoveragePlanner(convertedBoard, opts).solve();
    if (planned.solution) {
      candidateBoard = planned.solution.board; engine = 'RearrangeCoveragePlanner';
      sim = BoardSimulator.resolve(planned.solution.board.clone(), opts);
    }
  }

  if ((sim === null || missed(sim)) && allowExpensive) {
    const rsResult = new RearrangeSolver(convertedBoard, opts).solve();
    let rsSim = BoardSimulator.resolve(rsResult.board.clone(), opts);
    if (minRunes === 0 && missed(rsSim)) {
      // original order for non-rune-count demands: planner only as escalation
      const planned = new RearrangeCoveragePlanner(convertedBoard, opts).solve();
      if (planned.solution) {
        const plannerSim = BoardSimulator.resolve(planned.solution.board.clone(), opts);
        if (!missed(plannerSim) || plannerSim.firstRunes > rsSim.firstRunes) {
          candidateBoard = planned.solution.board; engine = 'RearrangeCoveragePlanner'; sim = plannerSim;
          rsSim = null;
        }
      }
    }
    if (rsSim !== null && (sim === null || !missed(rsSim) || (missed(sim) && rsSim.firstRunes > sim.firstRunes))) {
      candidateBoard = rsResult.board; engine = 'RearrangeSolver'; sim = rsSim;
    }
  }
  if (sim === null) return { path, empty: true };
  return {
    path, board: candidateBoard.grid, engine,
    sim: { firstCombos: sim.firstCombos, firstAttrCombos: sim.firstAttrCombos, firstRunes: sim.firstRunes, firstClearedByType: sim.firstClearedByType },
  };
}

/**
 * Parallel replacement for `solveRearrangeConvertAware`. Each
 * candidate first-drag corridor already runs a fully independent fresh
 * solve in the sequential version, so distributing candidates across
 * workers changes wall time only, never the answer's quality relative to
 * trying the same candidate SET.
 *
 * TWO earlier designs were measured LIVE and both were slower than
 * sequential:
 *   1. Batches-of-`workers` rounds, `Promise.all` per batch: paid a full
 *      worker-spawn round on every batch instead of once.
 *   2. One-shot STATIC pre-sharding (candidates split into K fixed groups
 *      before knowing which would succeed): the `Promise.all` barrier
 *      waited for the SLOWEST shard to exhaust its whole list even when an
 *      early candidate in a DIFFERENT shard already succeeded.
 *   3. A "fix" for #2 — a rolling pool where K workers each pull ONE
 *      candidate at a time from a shared cursor, spawning a FRESH worker
 *      per candidate — was ALSO slower, including on the exhaustive
 *      (every-candidate-needed) case that should be parallelism's best
 *      case. Root cause, isolated directly: a brand-new worker's first
 *      `RearrangeSolver`/`BoardSimulator` call pays real cold-JIT/module-
 *      load tax (measured ~1.3s of pure warmup on a candidate whose actual
 *      work was ~80ms) — `solveDoraParallel`/`solveClearAllParallel` never
 *      pay this because they spawn K workers ONCE and feed each MANY
 *      items, amortizing warmup across a whole shard; spawning fresh per
 *      candidate pays the full tax on every single one.
 *
 * Fix: a PERSISTENT worker pool — long-lived workers spawned ONCE (as many
 * as threadsFor(min(workers, candidates left)) gives), each staying alive
 * for the whole call. The master hands out candidates one at a time via
 * `postMessage`; each worker computes and replies, then receives the next
 * candidate (reusing its now-JIT-warm state). Warmup is amortized across a
 * whole call (no per-candidate cold-start tax).
 *
 * THE RULE SINCE WORK ORDER 134 (issue #85), which replaces the rule of
 * 2026-07-11 ("the moment ANY result satisfies the demand, stop and
 * terminate every worker"): that rule was a race. The candidate whose
 * worker ANSWERED first won, and the prune rule and the one expensive
 * grant were decided with whatever results had landed, so the answer
 * could change with the machine, its load and the thread count.
 * Now the workers only compute AHEAD and the candidates are COMMITTED in
 * list order (commitInOrder below): the first satisfying candidate IN LIST
 * ORDER ends the search, and the answer is the one of the sequential
 * solveRearrangeConvertAware on every machine and with every thread count.
 * What that costs and changes:
 *   - A satisfying candidate must wait for every candidate before it in
 *     the list (one of them may run the expensive beam), so a call can
 *     take longer than under the old rule; it is never slower than the
 *     sequential function plus the pool start. The speed numbers of
 *     2026-07-11 (in phone/autospin.js) were measured with the old rule.
 *   - On the development machine the answer can differ from the answer of
 *     before this order, for a board where a later candidate answered
 *     before an earlier satisfying one (measured wall times and the boards
 *     that were compared: the report of work order 134, round 2).
 *   - The early stop is still there: when the committed candidate
 *     satisfies the demand, every worker is terminated and results of
 *     later candidates are dropped.
 *
 * @returns same shape as `solveRearrangeConvertAware`
 */
function solveRearrangeConvertAwareParallel(board, options = {}, workers = defaultWorkers()) {
  const opts = plainOptions(options);
  if (workers <= 1) return Promise.resolve(solveRearrangeConvertAware(board, opts));

  const movableCells = computeMovableComponents(board, opts.flags ?? null).flat();
  const convertType = opts.convertType;
  const convertCount = opts.convertCount ?? Infinity;
  const maxCandidates = opts.conversionCandidates ?? 24;
  // Bound-ordered + bound-pruned exactly like the sequential function
  // — same skip proof applies (see solveRearrangeConvertAware's loop): a
  // skipped candidate can neither satisfy a minFirstRunes demand nor beat
  // the incumbent best-effort, so parallel and sequential stay
  // answer-quality-equivalent, just faster.
  const candidates = orderConversionCandidatesByBound(board,
    enumerateConversionCandidates(board, movableCells, maxCandidates), opts);

  if (candidates.length === 0) {
    // Same degenerate fallback as the sequential function (no candidates
    // generated — e.g. every movable cell is isolated).
    const result = new RearrangeSolver(board, opts).solve();
    const decomposed = decomposeRearrangement(board, result.board, movableCells, convertType, convertCount);
    return Promise.resolve({ drags: decomposed.drags, board: decomposed.board, engine: 'RearrangeSolver(no-candidates)', movableCells });
  }

  const clearTotals = Array(6).fill(0);
  for (const row of board.grid) for (const v of row) {
    const bt = baseType(v);
    if (bt >= 0 && bt < FROZEN) clearTotals[bt]++;
  }
  const demandMissed = sim => rearrangeConvertDemandMissed(sim, opts, clearTotals);

  let best = null, bestSim = null, bestPath = null, bestEngine = null;
  const record = r => {
    if (r.empty) return false; // doomed candidate, beam budget withheld, planner found nothing
    const stillMissed = demandMissed(r.sim);
    const better = bestSim === null
      || (!stillMissed && demandMissed(bestSim))
      || (stillMissed === demandMissed(bestSim) && r.sim.firstRunes > bestSim.firstRunes);
    if (better) { best = r; bestSim = r.sim; bestPath = r.path; bestEngine = r.engine; }
    return !stillMissed;
  };

  // Small in-process SEQUENTIAL prefix before fanning out (measured live,
  // 2026-07-11): candidates near the front of the list frequently already
  // satisfy the demand on real boards — when that happens, sequential
  // solving needs exactly ONE candidate, but a worker pool with K>1 workers
  // ALWAYS pays for K candidates running concurrently before any of them
  // can report back (there's no way to know in advance which candidate
  // will succeed, so all K initial dispatches happen before any result is
  // known). Paying for a small, bounded sequential prefix first is cheap
  // insurance against that common case; only once the prefix is exhausted
  // WITHOUT success do we know this is a genuinely hard/exhaustive board,
  // which is exactly the case where fanning out actually pays off.
  // bound prune + expensive-beam budget, shared shape with the
  // sequential loop (see solveRearrangeConvertAware's loop comment for the
  // safety proof). bestSim is read FRESH on every call (it tightens as
  // results land), so later candidates prune more aggressively than earlier
  // ones — including mid-flight in the worker dispatch loop below.
  const minRunes = opts.minFirstRunes ?? 0;
  const doomed = c => minRunes > 0 && c.bound < minRunes;
  const prunable = c => doomed(c) && bestSim !== null && bestSim.firstRunes >= c.bound;
  let expensiveBudget = 1;
  const grantExpensive = c => {
    if (!doomed(c)) return true;
    if (expensiveBudget > 0) { expensiveBudget--; return true; }
    return false;
  };

  const PREFIX = Math.min(4, candidates.length);
  let prefixTried = 0;
  for (; prefixTried < PREFIX; prefixTried++) {
    const c = candidates[prefixTried];
    if (prunable(c)) continue;
    const r = evaluateRearrangeConvertCandidate(board, opts, clearTotals, c.path, grantExpensive(c));
    if (record(r)) { prefixTried += 1; break; }
  }
  const remaining = candidates.slice(prefixTried);
  if ((bestSim !== null && !demandMissed(bestSim)) || remaining.length === 0) {
    return Promise.resolve(finishRearrangeConvertAware(board, opts, movableCells, convertType, convertCount, best, bestPath, bestEngine, 1, candidates.length));
  }

  // Work order 134 (issue #85): the rest of the list is walked by commitInOrder (below): the workers compute ahead, the candidates are
  // committed in list order, so the answer is the one of the sequential function on every machine and with every thread count.
  const K = Math.min(workers, remaining.length);   // the split: only the label of the engine line (work order 134)
  const threads = threadsFor(K);
  const pool = lanePool(threads, () => new Worker(__filename, {
    workerData: { mode: 'rearrange-convert-worker', boardGrid: board.grid, options: opts, shieldRule: BoardSimulator.shieldRule, twoMatchWhen: BoardSimulator.twoMatchWhen, keepTypes: BoardSimulator.keepTypes, keepPrice: BoardSimulator.keepPrice, fallChances: BoardSimulator.fallChances, prefer: BoardSimulator.prefer, preferPrice: BoardSimulator.preferPrice, demands: BoardSimulator.demands, mostPrice: BoardSimulator.mostPrice },
    resourceLimits: { maxYoungGenerationSizeMb: 128 },
  }));
  const stop = pool.stop;
  return commitInOrder({
    count: remaining.length,
    lanes: threads,
    doomed: i => doomed(remaining[i]),
    prunable: i => prunable(remaining[i]),
    budgetLeft: () => expensiveBudget > 0,
    spendBudget: () => { expensiveBudget -= 1; },
    record,
    compute: (i, allowExpensive, lane) => pool.compute(lane, { path: remaining[i].path, allowExpensive }),
  }).then(stats => {
    stop();
    const out = finishRearrangeConvertAware(board, opts, movableCells, convertType, convertCount, best, bestPath, bestEngine, K, candidates.length);
    out.poolStats = { ...stats, threads, prefix: prefixTried };   // for the tests: how much of the list the pool walked
    return out;
  }, err => { stop(); throw err; });
}

/**
 * Work order 134: COUNT persistent workers (lanes) that answer one message at a time. compute(lane, message) gives a Promise of the
 * answer of that lane's worker; stop() terminates all of them. An error or a non-zero exit of a worker fails its job. Review 134 L1:
 * a worker can end while it has NO job (an idle lane that waits for a commit); its end is kept, so the next job for that lane fails
 * at once instead of waiting for an answer that never comes. makeWorker() gives an object with on(), postMessage() and terminate().
 */
function lanePool(count, makeWorker) {
  const workers = [];
  let stopped = false;
  for (let n = 0; n < count; n++) {
    const w = makeWorker();
    const died = err => { if (stopped) return; w.dead = err; const done = w.jobDone; w.jobDone = null; if (done) done.reject(err); };
    w.on('message', r => { const done = w.jobDone; w.jobDone = null; if (done) done.resolve(r); });
    w.on('error', died);
    w.on('exit', code => { if (code !== 0) died(new Error(`solver worker exited with code ${code}`)); });
    workers.push(w);
  }
  return {
    compute: (lane, message) => new Promise((resolve, reject) => {
      const w = workers[lane];
      if (w.dead) { reject(w.dead); return; }
      w.jobDone = { resolve, reject };
      w.postMessage(message);
    }),
    stop: () => { stopped = true; for (const w of workers) { w.jobDone = null; w.terminate(); } },
  };
}

/**
 * Work order 134 (issue #85): walk a candidate list with several lanes so that the answer is the one of the SEQUENTIAL walk, whatever
 * the number of lanes and whichever lane answers first. Before this order the first worker that REPORTED a satisfying candidate won,
 * and the prune rule and the one expensive grant were decided with whatever results had landed at dispatch time: a race.
 * The rule: candidates are COMMITTED in list order; the lanes only compute ahead.
 *   - A candidate that is not doomed is a pure function of its index (allowExpensive is always true): any idle lane may compute it
 *     ahead; its result waits until every earlier candidate is committed.
 *   - A doomed candidate depends on the committed state (the prune rule and the one expensive grant). While the grant is unspent it
 *     is dispatched only when every earlier candidate is committed: then the decision is the sequential one. After the grant is spent
 *     it is computed ahead with allowExpensive = false, unless it is prunable already (the committed best never gets worse, so
 *     prunable now means prunable at its turn), and the prune rule is asked again at its commit.
 *   - The first COMMITTED candidate for which record() returns true ends the walk; results of later candidates are dropped.
 * spec: count; lanes (at least 1); doomed(i), prunable(i) (read the committed state); budgetLeft(), spendBudget() (the expensive grant);
 * record(result) -> true when the demand is met; compute(i, allowExpensive, lane) -> Promise of the result.
 * Resolves with {committed, computed, satisfied}: candidates recorded, candidates computed, whether record() returned true.
 */
function commitInOrder(spec) {
  const { count, lanes, doomed, prunable, budgetLeft, spendBudget, record, compute } = spec;
  if (!Number.isSafeInteger(lanes) || lanes < 1) return Promise.reject(new Error(`commitInOrder: lanes must be at least 1, got ${lanes}`));
  const SKIP = { skipped: true };
  return new Promise((resolve, reject) => {
    const results = new Array(count);          // by candidate index: a result, or SKIP
    const granted = new Array(count).fill(false);
    const idle = Array.from({ length: lanes }, (_, n) => lanes - 1 - n);
    let commit = 0, dispatch = 0, done = false, committed = 0, computed = 0, satisfied = false;
    const end = () => { if (!done) { done = true; resolve({ committed, computed, satisfied }); } };
    // Commit every result that is next in list order. Returns true when the walk has ended.
    const advance = () => {
      while (commit < count && results[commit] !== undefined) {
        const i = commit, r = results[i];
        commit += 1;
        if (r === SKIP) continue;
        if (!granted[i] && doomed(i) && prunable(i)) continue;   // computed ahead, pruned at its turn: the sequential walk skips it
        committed += 1;
        if (record(r)) { satisfied = true; return true; }
      }
      return commit >= count;
    };
    // The next candidate an idle lane may compute now, or null (nothing left, or the next one must wait for the commits before it).
    const nextJob = () => {
      while (dispatch < count) {
        const i = dispatch;
        if (!doomed(i)) { dispatch += 1; return { i, allowExpensive: true }; }
        if (budgetLeft()) {
          if (commit < i) return null;                     // the grant is decided at this candidate's turn
          dispatch += 1;
          if (prunable(i)) { results[i] = SKIP; continue; }
          spendBudget(); granted[i] = true;
          return { i, allowExpensive: true };
        }
        dispatch += 1;
        if (prunable(i)) { results[i] = SKIP; continue; }
        return { i, allowExpensive: false };
      }
      return null;
    };
    const pump = () => {
      for (;;) {
        if (done) return;
        if (advance()) { end(); return; }
        if (idle.length === 0) return;
        const before = dispatch;
        const job = nextJob();
        if (job === null) { if (dispatch === before) return; continue; }   // only SKIP marks were written: commit them, then look again
        const lane = idle.pop();
        computed += 1;
        Promise.resolve().then(() => compute(job.i, job.allowExpensive, lane)).then(r => {
          if (done) return;
          if (r === undefined) throw new Error(`commitInOrder: candidate ${job.i} gave no result`);
          results[job.i] = r;
          idle.push(lane);
          pump();
        }).catch(err => { if (!done) { done = true; reject(err); } });
      }
    };
    pump();
  });
}

// Shared phase1/phase2 finisher for solveRearrangeConvertAwareParallel — the
// winning candidate's real first drag plus a conversion-free
// decomposeRearrangement, identical to the sequential function's tail.
function finishRearrangeConvertAware(board, opts, movableCells, convertType, convertCount, best, bestPath, bestEngine, K, candidateCount) {
  if (best === null) {
    // Work order 134: no candidate gave a board (every one was empty). The same fallback as the sequential function; before, this
    // case ended with a TypeError.
    const result = new RearrangeSolver(board, opts).solve();
    const decomposed = decomposeRearrangement(board, result.board, movableCells, convertType, convertCount);
    return { drags: decomposed.drags, board: decomposed.board, engine: 'RearrangeSolver(no-candidates)', movableCells };
  }
  const bestBoard = new Board();
  bestBoard.fromArray(best.board);

  // Phase 1: the ACTUAL first drag, with real conversion applied — same
  // mechanics as the sequential function, run once here (cheap; not worth
  // sharding — measured ~2ms).
  const convertedBoard = buildConvertedBoard(board, bestPath, convertType);
  let cur = bestPath[0];
  const moves1 = [];
  const dirName = (dx, dy) => dx === 1 ? 'right' : dx === -1 ? 'left' : dy === 1 ? 'down' : 'up';
  for (let i = 1; i < bestPath.length; i++) {
    const nxt = bestPath[i];
    moves1.push(dirName(nxt.x - cur.x, nxt.y - cur.y));
    cur = nxt;
  }
  const phase1Drag = { startX: bestPath[0].x, startY: bestPath[0].y, path: bestPath, moves: moves1 };

  // Phase 2: realize the winning candidate's board from convertedBoard with
  // NO further conversion — guaranteed exact, same as the sequential path.
  const phase2 = decomposeRearrangement(convertedBoard, bestBoard, movableCells, null, 0);

  return {
    drags: [phase1Drag, ...phase2.drags],
    board: phase2.board,
    engine: `ConvertAware(${bestEngine},candidates=${candidateCount},workers=${K})`,
    movableCells,
  };
}

/**
 * Parallel TargetPlanner.solveClearAll: plans coverage targets ONCE (pure
 * routes them at an ESCALATING beam width, stopping at the first success.
 *
 * Why escalate instead of using a fixed width: showed single/no-pin (or
 * end-only) clear-all cases route reliably at beam 300. But a HARD dual
 * start+end pin can need far more width to route at all — measured live
 * (2026-07-09): 2000 and 4000 both routing-failed, 8000 succeeded, on a case
 * that is genuinely solvable (5/5 hearts) but was silently reported as a
 * MISS by an earlier fixed cap of 2000. A flat low cap trades correctness
 * for speed on hard-but-solvable cases; a flat high cap (inheriting the
 * caller's full --beam, e.g. 16000+) wastes tens of seconds on cases that
 * are either easy (would've routed at 300) or truly impossible (routing
 * width can never fix a structural infeasibility). Escalating gets both:
 * fast on easy/impossible cases, correct on hard-but-solvable ones.
 *
 * `reason: 'no-feasible-target'` (not enough board geometry to even
 * construct a coverage placement) is beam-INDEPENDENT — checked once,
 * before any routing attempt, since escalating the beam can never fix it.
 * Same {solution, reason, targetsTried} shape as
 * TargetPlanner.solve()/solveClearAll(); targetsTried sums across all
 * escalation steps actually attempted.
 */
async function solveClearAllParallel(board, plannerOptions = {}, workers = defaultWorkers()) {
  const opts = plainOptions(plannerOptions);
  const planner = new TargetPlanner(board, opts);
  const targets = planner.planClearAllTargets();
  if (targets.length === 0) return { solution: null, reason: planner.noTarget(planner.clearTypes), targetsTried: 0 };   // (work order 168: no proof when a colour clears in twos)
  const budget = Math.max(planner.maxTargets, 30);
  const capped = targets.slice(0, budget);

  const ceiling = opts.beamWidth ?? 300;
  // Work order 59: minBeam skips the lower escalation steps a caller (the ladder in autospin.js) already ran.
  const steps = [...new Set([300, 2000, 8000, 20000].filter(b => b < ceiling && b >= (opts.minBeam ?? 0))), ceiling];

  let tried = 0, work = 0;
  const maxStates = opts.maxStates ?? Infinity;
  for (const beam of steps) {
    if (work >= maxStates) break;
    const stepOpts = { ...opts, beamWidth: beam, maxStates: Number.isFinite(maxStates) ? maxStates - work : Infinity };
    if (workers <= 1) {
      const res = new TargetPlanner(board, stepOpts).solveClearAll(capped);
      tried += res.targetsTried;
      work += res.workStates;
      if (res.solution) return { solution: res.solution, reason: 'ok', targetsTried: tried, workStates: work };
      continue;
    }
    const K = Math.min(workers, capped.length);
    const shards = Array.from({ length: K }, () => []);
    capped.forEach((t, i) => shards[i % K].push({ index: i, target: t }));
    if (Number.isFinite(stepOpts.maxStates)) stepOpts.maxStates = Math.max(1, Math.ceil(stepOpts.maxStates / K));
    const results = await runShards(shards.map(shard => ({
      mode: 'clear-all', boardGrid: board.grid, options: stepOpts, targets: shard,
    })));
    let best = null, bestCombos = -Infinity, bestIndex = Infinity;
    for (const r of results) {
      tried += r.tried;
      work += r.states || 0;
      if (!r.solution) continue;
      const worth = r.solution.worth ?? r.solution.comboCount;   // (work order 170: a worth only beside --keep)
      if (worth > bestCombos || (worth === bestCombos && r.index < bestIndex)) {
        best = reviveBoard(r.solution); bestCombos = worth; bestIndex = r.index;
      }
    }
    if (best) return { solution: best, reason: 'ok', targetsTried: tried, workStates: work };
  }
  return { solution: null, reason: 'routing-failed', targetsTried: tried, workStates: work };
}

/**
 * Work order 61: parallel ExactRunesSearch (`--first-runes N` exact, or N+ when the ordinary beam missed). The start cells are the
 * independent units: they are dealt round-robin to the workers; every worker runs the search on its own start cells with its own
 * share of the work budget. The merge keeps the answer with the fewest moves (ties: the higher weight, then the earlier start).
 * workers <= 1 runs in-process. Returns the solution or null; {solution, workStates, reason}.
 */
async function solveExactRunesParallel(board, options = {}, workers = defaultWorkers()) {
  const opts = plainOptions(options);
  const probe = new ExactRunesSearch(board, opts);
  const starts = probe.startCellList();
  if (starts.length === 0) return { solution: null, workStates: 0, reason: 'no-start' };
  const maxStates = opts.maxStates ?? Infinity;
  if (workers <= 1 || starts.length <= 1) {
    const search = new ExactRunesSearch(board, opts);
    const solution = search.solve();
    return { solution, workStates: search.stats.states, reason: solution ? 'ok' : search.stats.reason, stopped: search.stats.stopped };
  }
  const K = Math.min(workers, starts.length);
  const shards = Array.from({ length: K }, () => []);
  starts.forEach((s, i) => shards[i % K].push(s));
  const perMax = Number.isFinite(maxStates) ? Math.max(1, Math.ceil(maxStates / K)) : Infinity;
  const results = await runShards(shards.map(shard => ({
    mode: 'exact', boardGrid: board.grid, options: { ...opts, maxStates: perMax, exactStarts: shard },
  })));
  let best = null, work = 0, stopped = null;
  for (const r of results) {
    work += r.workStates || 0;
    if (r.stopped) stopped = r.stopped;
    if (!r.solution) continue;
    const sol = reviveBoard(r.solution);
    if (best === null || sol.moves.length < best.moves.length || (sol.moves.length === best.moves.length && sol.score > best.score)) best = sol;
  }
  return { solution: best, workStates: work, reason: best ? 'ok' : (stopped ? 'budget' : 'none'), stopped };
}

/**
 * Parallel TargetPlanner.solveHave: same escalating-beam structure
 * as solveClearAllParallel, but for --first-wave-have's minimal-coverage
 * targets (ONE min-run line per demanded type, not full-count clearance).
 * Requiring several DIFFERENT types to each dissolve simultaneously in wave
 * 1 is a much tighter target than DoraSolver's beam steering reliably finds
 * (measured live: 5 types, only 2/5 achieved at beam 6400 — a genuine local
 * optimum) — this constructs the coverage directly instead of hoping the
 * beam stumbles onto it.
 */
async function solveHaveParallel(board, plannerOptions = {}, workers = defaultWorkers()) {
  const opts = plainOptions(plannerOptions);
  const planner = new TargetPlanner(board, opts);
  const targets = planner.planHaveTargets();
  if (targets.length === 0) return { solution: null, reason: planner.noLine(), targetsTried: 0 };
  const budget = Math.max(planner.maxTargets, 30);
  const capped = targets.slice(0, budget);

  const ceiling = opts.beamWidth ?? 300;
  // Work order 59: minBeam skips the lower escalation steps a caller (the ladder in autospin.js) already ran.
  const steps = [...new Set([300, 2000, 8000, 20000].filter(b => b < ceiling && b >= (opts.minBeam ?? 0))), ceiling];

  let tried = 0, work = 0;
  const maxStates = opts.maxStates ?? Infinity;
  for (const beam of steps) {
    if (work >= maxStates) break;
    const stepOpts = { ...opts, beamWidth: beam, maxStates: Number.isFinite(maxStates) ? maxStates - work : Infinity };
    if (workers <= 1) {
      const res = new TargetPlanner(board, stepOpts).solveHave(capped);
      tried += res.targetsTried;
      work += res.workStates;
      if (res.solution) return { solution: res.solution, reason: 'ok', targetsTried: tried, workStates: work };
      continue;
    }
    const K = Math.min(workers, capped.length);
    const shards = Array.from({ length: K }, () => []);
    capped.forEach((t, i) => shards[i % K].push({ index: i, target: t }));
    if (Number.isFinite(stepOpts.maxStates)) stepOpts.maxStates = Math.max(1, Math.ceil(stepOpts.maxStates / K));
    const results = await runShards(shards.map(shard => ({
      mode: 'have', boardGrid: board.grid, options: stepOpts, targets: shard,
    })));
    let best = null, bestCombos = -Infinity, bestIndex = Infinity;
    for (const r of results) {
      tried += r.tried;
      work += r.states || 0;
      if (!r.solution) continue;
      const worth = r.solution.worth ?? r.solution.comboCount;   // (work order 170: a worth only beside --keep)
      if (worth > bestCombos || (worth === bestCombos && r.index < bestIndex)) {
        best = reviveBoard(r.solution); bestCombos = worth; bestIndex = r.index;
      }
    }
    if (best) return { solution: best, reason: 'ok', targetsTried: tried, workStates: work };
  }
  return { solution: null, reason: 'routing-failed', targetsTried: tried, workStates: work };
}

/**
 * Parallel replacement for algorithm.js's solveMaxFirstCombos (--first-combos
 * max). Mirrors its bound -> DoraSolver -> TargetPlanner-descent structure
 * exactly (computeMaxFirstCombosBound is the SHARED bound calc, so the two
 * never drift), but runs the DoraSolver step via solveDoraParallel and each
 * TargetPlanner descent step via solveClearAllParallel when clearTypes is
 * set. The combo-count-only planner path (no clearTypes) stays sequential —
 * TargetPlanner.solve() early-returns on the first routed target and is
 * already fast (~0.24-0.5s), so sharding it would add worker-spawn
 * overhead for no benefit.
 */
async function solveMaxFirstCombosParallel(board, options = {}, workers = defaultWorkers()) {
  const opts = plainOptions(options);
  if (workers <= 1) return solveMaxFirstCombos(board, opts);

  const sealedColumns = opts.sealedColumns ?? [];
  const flags = opts.flags ?? null;
  const startCells = opts.startCells ?? null;
  const endCells = opts.endCells ?? (opts.endCell ? [opts.endCell] : null);
  const avoidEndCells = opts.avoidEndCells ?? null;
  const fireRoute = opts.fireRoute ?? 0;
  const twoMatch = opts.twoMatch ?? null;
  const clearTypes = opts.clearTypes ?? [];
  const firstWaveNoTypes = opts.firstWaveNoTypes ?? [];
  const firstWaveHaveTypes = opts.firstWaveHaveTypes ?? [];
  const reserveTypes = opts.reserveTypes ?? [];
  const noSolvableTypes = opts.noSolvableTypes ?? [];
  const hazardPositions = opts.hazardPositions ?? null;
  const minFirstAttrCombos = opts.minFirstAttrCombos ?? 0;
  const exactFirstAttrCombos = opts.exactFirstAttrCombos ?? false;
  const convertType = opts.convertType ?? null;
  const convertCount = opts.convertCount ?? 0;
  const wantGroupType = opts.wantGroupType ?? null;
  const wantGroupSize = opts.wantGroupSize ?? 0;
  const bound = opts.turnRoom ?? computeMaxFirstCombosBound(board, opts);   // (work order 173, as solveMaxFirstCombos)

  const aimAt = combos => solveDoraParallel(board, {
    beamWidth: opts.beamWidth ?? 200, maxPath: opts.maxPath ?? 30,
    sealedColumns, flags, minFirstCombos: combos, minFirstAttrCombos, exactFirstAttrCombos,
    priorityCells: opts.priorityCells ?? [], startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes, reserveTypes, noSolvableTypes, hazardPositions, convertType, convertCount, wantGroupType, wantGroupSize,
  }, workers);
  const dora = await aimAt(bound);
  let best = dora, achieved = dora.firstCombos;
  // Issue #151, as solveMaxFirstCombos: with 2消 a second search aims at the limit by threes.
  const threes = computeMaxFirstCombosBound(board, { ...opts, twoMatch: null });
  if (opts.turnRoom === undefined && threes < bound && achieved < bound) {
    const second = await aimAt(threes);
    if (betterFirstBatch(board, opts, second, best)) { best = second; achieved = second.firstCombos; }
  }

  for (let n = bound; opts.turnRoom === undefined && n > achieved; n--) {
    const plannerOpts = {
      sealedColumns, flags, minFirstCombos: n, minFirstAttrCombos, exactFirstAttrCombos, convertType, convertCount,
      beamWidth: opts.plannerBeamWidth ?? 300,
      maxPath: opts.plannerMaxPath ?? 60,
      startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes, reserveTypes, noSolvableTypes, hazardPositions,
    };
    const res = clearTypes.length > 0
      ? await solveClearAllParallel(board, plannerOpts, workers)
      : firstWaveHaveTypes.length > 0
        ? await solveHaveParallel(board, plannerOpts, workers)
        : new TargetPlanner(board, plannerOpts).solve();
    if (res.solution) { best = res.solution; achieved = n; break; }
  }
  return { solution: best, achieved, bound };
}

// ---------- worker side ----------
if (!isMainThread && workerData && (workerData.mode === 'dora' || workerData.mode === 'clear-all' || workerData.mode === 'have' || workerData.mode === 'exact')) {
  const board = new Board();
  board.fromArray(workerData.boardGrid);
  if (workerData.mode === 'exact') {
    const search = new ExactRunesSearch(board, workerData.options);
    const sol = search.solve();
    if (sol) sol.board = sol.board.grid;
    parentPort.postMessage({ solution: sol, workStates: search.stats.states, stopped: search.stats.stopped });
  } else if (workerData.mode === 'dora') {
    const solver = new DoraSolver(board, { ...workerData.options, seedBeam: workerData.seedBeam });
    const sol = solver.solve();
    sol.workStates = solver.stats.states;
    sol.board = sol.board.grid; // Board instances don't structured-clone
    parentPort.postMessage(sol);
  } else {
    // Route this shard's coverage targets; report the shard's best plus the
    // planned index of that target so the master can keep the serial order
    // preference on combo ties. 'clear-all' (full-count coverage) and
    // 'have' (one-line-per-type coverage) share this shard loop —
    // only which TargetPlanner method routes each target differs.
    let best = null, bestCombos = -Infinity, bestIndex = Infinity, tried = 0;
    const planner = new TargetPlanner(board, workerData.options);
    for (const { index, target } of workerData.targets) {
      const res = workerData.mode === 'have' ? planner.solveHave([target]) : planner.solveClearAll([target]);
      tried += 1;
      if (!res.solution) continue;
      const worth = res.solution.worth ?? res.solution.comboCount;
      if (worth > bestCombos
          || (worth === bestCombos && index < bestIndex)) {
        best = res.solution;
        bestCombos = worth;
        bestIndex = index;
      }
    }
    if (best) best.board = best.board.grid;
    parentPort.postMessage({ solution: best, tried, index: bestIndex, states: planner.stats.states });
  }
}

if (!isMainThread && workerData && workerData.mode === 'rearrange-convert-worker') {
  // Persistent worker for solveRearrangeConvertAwareParallel: board/opts/
  // clearTotals setup happens ONCE per worker lifetime (not once per
  // candidate) — the master feeds this worker candidates one at a time via
  // postMessage, reusing this already-JIT-warm worker across all of them,
  // which is the whole point of this design (see the master function's
  // doc comment for why a fresh-worker-per-candidate design was slower).
  const board = new Board();
  board.fromArray(workerData.boardGrid);
  const opts = workerData.options;
  const clearTotals = Array(6).fill(0);
  for (const row of board.grid) for (const v of row) {
    const bt = baseType(v);
    if (bt >= 0 && bt < FROZEN) clearTotals[bt]++;
  }
  parentPort.on('message', msg => {
    parentPort.postMessage(evaluateRearrangeConvertCandidate(board, opts, clearTotals, msg.path, msg.allowExpensive ?? true));
  });
}

module.exports = { solveDoraParallel, solveExactRunesParallel, solveClearAllParallel, solveHaveParallel, solveMaxFirstCombosParallel, solveRearrangeConvertAwareParallel, defaultWorkers, setThreads, threadsFor, DEFAULT_SPLIT, commitInOrder, runShards, lanePool, qualifies };   // (qualifies: for the tests)
