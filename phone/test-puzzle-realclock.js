'use strict';
// Review 60 L2 (work order 66): the puzzle search budget on the REAL clock. The other puzzle tests run on the work clock
// (work-clock.js: a budget counts work). Here a small budget meets the wall clock once: the answer is a verified route or the
// honest "no route within budget"; never a wrong route, never a hang. No assertion on elapsed time (it depends on the machine).
const assert = require('node:assert/strict');
const {runPuzzle} = require('./puzzle-mode');
const {verifyPuzzle} = require('./puzzle-route');
const darkTs = require('./fixtures/puzzle-route/dark-t.json');

(async () => {
  process.env.ANDROID_SERIAL = 'fixture';
  const {rows, mask} = darkTs[0];
  const types = [...rows.join('')].map(c => 'wfgldh'.indexOf(c));
  const io = {capture: () => ({w: 1080, h: 2340, off: 0}), types: () => types, drag: () => { throw Error('no touch in a dry run'); }};
  const args = ['--puzzle', mask.map(i => `${i % 6},${Math.floor(i / 6)}`).join(';'), '--dry', '--puzzle-type', 'dark', '--first-combos', '1+', '--time-ms', '2000'];
  const realLog = console.log; console.log = () => {};
  let outcome;
  try { outcome = await runPuzzle(args, io); } catch (error) { outcome = error; } finally { console.log = realLog; }
  if (outcome instanceof Error) {
    assert.match(outcome.message, /No verified exact first-batch puzzle route within budget/);
    console.log('PASS real clock: no route within 2000 ms (an honest refusal)');
  } else {
    assert.deepEqual(verifyPuzzle(types, mask, outcome.path, {type: 4}), {type: 4, combos: outcome.combos});
    console.log(`PASS real clock: a verified route of ${outcome.path.length - 1} moves within 2000 ms`);
  }
})().catch(error => { console.error(error); process.exit(1); });
