'use strict';
// Work order 70: the combo policy of puzzle mode (puzzle-mode.js --combo-policy auto): 7+ is tried first, in two rungs, above the plan floor, then the
// old ladder runs as before. Board: the saved arena-1209 battle 1 wave 3 (phone/fixtures/puzzle-route/arena-1209-b1w3.json): the live plan had 1
// combo, 3 exist. The search runs on the work clock of work order 60 (a budget in ms is a fixed amount of work).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { runPuzzle } = require('./puzzle-mode');
const { withWorkClock } = require('./work-clock');

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

test('puzzle wave (arena-1209 battle 1 wave 3): the policy puts 7+ above the plan floor, steps down, says it is below the plan floor; a typed floor pins', async () => {
  const wave3 = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'puzzle-route', 'arena-1209-b1w3.json'), 'utf8'));
  const logs = [], real = console.log;
  await withWorkClock(async () => {
    process.env.ANDROID_SERIAL = 'fixture';
    const io = { capture: () => ({ w: 1080, h: 2340, off: 0 }), types: () => wave3.types };
    console.log = (...a) => logs.push(a.join(' '));
    try {
      const mask = '3,1;4,1;5,1;5,2;5,3';
      const auto = await runPuzzle(['--puzzle', mask, '--dry', '--combo-policy', 'auto', '--max-moves', '120'], io);
      assert.ok(auto.combos >= 3, 'the recorded live plan had 1 combo; 3 exist');
      assert.ok(auto.path.length - 1 <= 120);
      const pinned = logs.length;
      await assert.rejects(runPuzzle(['--puzzle', mask, '--dry', '--combo-policy', 'auto', '--first-combos', '5+', '--max-moves', '120', '--time-ms', '2000'], io), /No verified/);
      assert.ok(!logs.slice(pinned).some(l => /POLICY/.test(l)), 'a typed floor pins: no POLICY line');
      await assert.rejects(runPuzzle(['--puzzle', mask, '--dry', '--combo-policy', 'maybe'], io), /Invalid --combo-policy/);
    } finally { console.log = real; }
  });
  assert.ok(logs.some(l => /^\[TOS\] POLICY puzzle floors=7\+,5\+,4\+,3\+,1\+ /.test(l)), logs.join('\n'));
  assert.ok(logs.some(l => /^\[TOS\] POLICY puzzle result is below the plan floor 5\+: floor reached 3\+/.test(l)), logs.join('\n'));
  assert.ok(logs.some(l => /PUZZLE_FLOOR=3\+ tried=7\+,5\+,4\+,3\+ stepped_down=yes/.test(l)), logs.join('\n'));
  assert.ok(!logs.some(l => /ABORT|MISS|WARNING|INFEASIBLE/i.test(l)), 'no refusal word for turn.py');
});


(async () => {
  let failed = 0;
  for (const t of tests) {
    const started = Date.now();
    try { await t.fn(); console.log('PASS', t.name, `(${((Date.now() - started) / 1000).toFixed(1)} s)`); }
    catch (e) { failed++; console.log('FAIL', t.name, '\n', e && e.stack || e); }
  }
  console.log(failed ? `${failed} of ${tests.length} FAILED` : `All ${tests.length} puzzle policy tests passed`);
  process.exit(failed ? 1 : 0);
})();
