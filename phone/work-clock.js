'use strict';
// Work order 60: a clock that counts work instead of time, for tests of searches that have a time budget.
// The search reads performance.now() at every state it expands, so one call is one unit of work. STEP_MS is how many
// "milliseconds" a call costs: 0.01 means 100 calls per ms, about what the solver does on the development machine, so the
// budgets of the production code (10 s per search) keep the same meaning. The result no longer depends on the speed or on the
// load of the machine: the same board and the same budget always give the same route.
const STEP_MS = 0.01;

function workClock(stepMs = STEP_MS) {
  let now = 0;
  return { now: () => (now += stepMs) };
}

// Run FN (sync or async) with performance.now replaced by a work clock, then restore it.
function withWorkClock(fn, stepMs = STEP_MS) {
  const saved = globalThis.performance;
  globalThis.performance = workClock(stepMs);
  let restored = false;
  const restore = () => { if (!restored) { restored = true; globalThis.performance = saved; } };
  try {
    const result = fn();
    if (result && typeof result.then === 'function') return result.finally(restore);
    restore();
    return result;
  } catch (error) {
    restore();
    throw error;
  }
}

module.exports = { workClock, withWorkClock, STEP_MS };
