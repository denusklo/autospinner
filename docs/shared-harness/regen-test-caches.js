/*
Status: COMPLETE
Purpose: Regenerate the solver caches of the test suites after a change of the solver code (phone/autospin.js, algorithm.js, parallel.js, puzzle-*.js)
         or of the shadow reader. run-tests.js sets FREEZE_CACHE=strict, so a stale cache FAILS a test ("cache miss ... regenerate") instead of
         starting the real solver (slow, and its search has a wall-clock budget that fails on a loaded machine).
Usage: node docs/shared-harness/regen-test-caches.js
Runs, one after the other (about 7 minutes for steps 1 to 3 on an idle machine; step 4 searches every board again, all cores):
  1. test_freeze_live.py with FREEZE_CACHE=update  -> fixtures/freeze-live/subprocess-cache.json (keeps the entries that hit, adds the misses)
  2. test_turn.py with TURN_CACHE_WRITE=1          -> fixtures/turn-node-cache.json
  3. test_ladder_frame.py and test_replay_52.py with FREEZE_CACHE=update (work order 78, each with its own file under fixtures/); run unsharded: a shard would keep only its own entries
  4. phone/test-ladder.js, test-relic-61.js, test-combo-policy.js, test-have-search.js, test-combo-112.js with FREEZE_CACHE=update (work order 78) -> phone/fixtures/autospin-cache/NAME.json
     (phone/autospin-cache.js: the output of every offline 'node phone/autospin.js --dry' call; a call with a positive --search-ms is never cached)
The keys do not contain the folder of the checkout and ignore line ends, so a cache made in a builder worktree is valid in the main folder.
The OCR cache (fixtures/ocr-cache.json) changes only with a screenshot, a crop or the model: `python ocr_cache.py --regenerate` (13 minutes).
Rule after a merge: when master or your branch changes a file of the solver closure, run this script on the merged tree and commit the cache files BEFORE the --full check and the merge.
Work order 99: `worktree.js merge` runs this script itself (before the full check, in the same watched job) when the merge touches a file of `solver-files.js`; it lists the changed cache files and does NOT commit them: the commander commits them.
Two branches that both regenerate conflict in the cache JSON: take either side, then run this script again.
The script runs at normal priority (its searches have wall-clock budgets that fail when starved); REGEN_PRIORITY=low lowers it.
In a builder worktree the main folder's .venv and local data are used (read only), as in run-tests.js.
*/
'use strict';

const path = require('path');
const { spawnSync } = require('child_process');
const { pythonCommand, testEnv, setPriority } = require('./run-tests.js');
const os = require('os');

const ROOT = path.resolve(__dirname, '..', '..');
const SCRIPTS = '.agents/skills/tos-phone-tour/scripts';
const NODE_TESTS = ['phone/test-ladder.js', 'phone/test-relic-61.js', 'phone/test-combo-policy.js', 'phone/test-have-search.js', 'phone/test-combo-112.js'];
const STEPS = [
  [`${SCRIPTS}/test_freeze_live.py`, { FREEZE_CACHE: 'update' }],
  [`${SCRIPTS}/test_turn.py`, { TURN_CACHE_WRITE: '1', FREEZE_CACHE: '' }],
  [`${SCRIPTS}/test_ladder_frame.py`, { FREEZE_CACHE: 'update' }],   // work order 78: fixtures/ladder-frame-subprocess-cache.json
  [`${SCRIPTS}/test_replay_52.py`, { FREEZE_CACHE: 'update' }],     // work order 78: fixtures/replay-52-subprocess-cache.json
];

// Work order 78 round 2: the regeneration is the heaviest job of the harness (real searches, all cores). It runs at NORMAL priority on purpose: some of
// its real searches have a wall-clock budget (test_turn.py, the --search-ms=1500 test of test-combo-policy.js) and fail when the process is starved
// (tried: test_turn.py took 1,475 s and failed at below-normal priority on a busy machine). Opt in with REGEN_PRIORITY=low when the machine is free enough.
if (String(process.env.REGEN_PRIORITY || '').toLowerCase() === 'low') setPriority(process.pid, os.constants.priority.PRIORITY_BELOW_NORMAL);

let code = 0;
const steps = [...STEPS.map(([file, extra]) => [pythonCommand(), ['-B', file], file, extra]), ...NODE_TESTS.map(file => [process.execPath, [file], file, { FREEZE_CACHE: 'update' }])];
for (const [command, args, file, extra] of steps) {
  const started = Date.now();
  const result = spawnSync(command, args, { cwd: ROOT, env: { ...testEnv(), ...extra }, stdio: ['ignore', 'inherit', 'inherit'] });
  console.log(`${result.status === 0 ? 'OK  ' : 'FAIL'} ${file} (${((Date.now() - started) / 1000).toFixed(0)} s)`);
  if (result.status !== 0) code = 1;
}
// Work order 100 (issue #62): the `args` label of an autospin cache entry shows the temp folder of this machine, with the local user name. The key
// does not use the label, so the name can be replaced (docs/shared-harness/test_privacy.py fails on any other user name).
const fs = require('fs');
const cacheDir = path.join(ROOT, 'phone', 'fixtures', 'autospin-cache');
for (const name of fs.existsSync(cacheDir) ? fs.readdirSync(cacheDir) : []) {
  if (!name.endsWith('.json')) continue;
  const file = path.join(cacheDir, name);
  const text = fs.readFileSync(file, 'utf8');
  const fixed = text.replace(/(Users[\\/]+)[^\\/\s"']+/g, '$1user1');
  if (fixed !== text) { fs.writeFileSync(file, fixed); console.log(`SCRUB ${path.relative(ROOT, file)}: local user name replaced`); }
}
process.exit(code);
