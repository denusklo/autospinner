/*
Status: COMPLETE
Purpose: Regenerate the two solver caches of the test suites after a change of the solver code (phone/autospin.js, algorithm.js, parallel.js, puzzle-*.js)
         or of the shadow reader. run-tests.js sets FREEZE_CACHE=strict, so a stale cache FAILS a test ("cache miss ... regenerate") instead of
         starting the real solver (slow, and its search has a wall-clock budget that fails on a loaded machine).
Usage: node docs/shared-harness/regen-test-caches.js
Runs, one after the other (about 6 minutes on an idle machine):
  1. test_freeze_live.py with FREEZE_CACHE=update  -> fixtures/freeze-live/subprocess-cache.json (keeps the entries that hit, adds the misses)
  2. test_turn.py with TURN_CACHE_WRITE=1          -> fixtures/turn-node-cache.json
The keys do not contain the folder of the checkout and ignore line ends, so a cache made in a builder worktree is valid in the main folder.
The OCR cache (fixtures/ocr-cache.json) changes only with a screenshot, a crop or the model: `python ocr_cache.py --regenerate` (13 minutes).
In a builder worktree the main folder's .venv and local data are used (read only), as in run-tests.js.
*/
'use strict';

const path = require('path');
const { spawnSync } = require('child_process');
const { pythonCommand, testEnv } = require('./run-tests.js');

const ROOT = path.resolve(__dirname, '..', '..');
const SCRIPTS = '.agents/skills/tos-phone-tour/scripts';
const STEPS = [
  [`${SCRIPTS}/test_freeze_live.py`, { FREEZE_CACHE: 'update' }],
  [`${SCRIPTS}/test_turn.py`, { TURN_CACHE_WRITE: '1', FREEZE_CACHE: '' }],
];

let code = 0;
for (const [file, extra] of STEPS) {
  const started = Date.now();
  const result = spawnSync(pythonCommand(), ['-B', file], { cwd: ROOT, env: { ...testEnv(), ...extra }, stdio: ['ignore', 'inherit', 'inherit'] });
  console.log(`${result.status === 0 ? 'OK  ' : 'FAIL'} ${file} (${((Date.now() - started) / 1000).toFixed(0)} s)`);
  if (result.status !== 0) code = 1;
}
process.exit(code);
