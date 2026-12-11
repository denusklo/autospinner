'use strict';
// Work order 70: puzzle mode on a board that is given as types (solver_bench.py, for a recorded board whose frame the colour reader does not
// accept at half resolution). stdin JSON {types: [30 numbers], mask: "c,r;c,r;..", flags: ["--first-combos", "5+", "--max-moves", "120"]}.
// Runs phone/puzzle-mode.js on the work clock of work order 60 (a budget in ms is a fixed amount of work) and prints its [TOS] lines
// and, on stderr, the work clock at the end (as work-clock-preload.js does for the command line).
const fs = require('fs');
const { runPuzzle } = require('./puzzle-mode');
const { workClock } = require('./work-clock');

const { types, mask, flags } = JSON.parse(fs.readFileSync(0, 'utf8'));
const clock = workClock();
globalThis.performance = clock;
process.env.ANDROID_SERIAL = 'bench';
runPuzzle(['--puzzle', mask, '--dry', ...flags], { capture: () => ({ w: 1080, h: 2340, off: 0 }), types: () => types })
  .catch(e => { console.log('[TOS] ERROR=' + e.message); })
  .finally(() => process.stderr.write(`[BENCH] work_clock_ms=${Math.round(clock.now())}\n`));
