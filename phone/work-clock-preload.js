'use strict';
// Work order 70: `node -r ./phone/work-clock-preload.js phone/autospin.js --puzzle ...` runs the puzzle search on the work clock of
// work order 60 (phone/work-clock.js): one performance.now() read = 0.01 "ms", so a time budget is a fixed amount of work and the same
// board always gives the same route, on any machine and under any load. On exit the clock is printed on stderr (the work done).
const { workClock } = require('./work-clock');
const clock = workClock();
globalThis.performance = clock;
process.on('exit', () => { process.stderr.write(`[BENCH] work_clock_ms=${Math.round(clock.now())}\n`); });
