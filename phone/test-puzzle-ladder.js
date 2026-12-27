'use strict';
// Work order 59 (review round 1): short puzzle dispatch checks of the beam ladder, route limit and pin. Fast tier (no long search:
// the limits make every search end at once). The long ladder runs are in test-puzzle-mode.js (slow tier).
const assert = require('node:assert/strict');
const {runPuzzle} = require('./puzzle-mode');
const darkTs = require('./fixtures/puzzle-route/dark-t.json');
const {withWorkClock} = require('./work-clock');   // work order 60: the time budgets of the search count work, not wall time

withWorkClock(async () => {
  process.env.ANDROID_SERIAL = 'fixture';
  const {rows, mask} = darkTs[0];
  const types = [...rows.join('')].map(c => 'wfgldh'.indexOf(c));
  const io = {capture: () => ({w: 1080, h: 2340, off: 0}), types: () => types, drag: () => { throw Error('no touch'); }};
  const args = ['--puzzle', mask.map(i => `${i % 6},${Math.floor(i / 6)}`).join(';'), '--dry', '--puzzle-type', 'dark', '--first-combos', '1+'];
  const realLog = console.log, logs = [];
  const capture = async fn => { logs.length = 0; console.log = (...a) => logs.push(a.join(' ')); try { return await fn(); } finally { console.log = realLog; } };

  // route limit: printed, every rung and the route obey it
  const r = await capture(() => runPuzzle([...args, '--max-moves', '40', '--time-ms', '10000'], io));
  assert(logs.some(l => /^\[TOS\] MAX_MOVES=40 /.test(l)), logs.join('|'));
  assert(logs.filter(l => /ESCALATE/.test(l)).every(l => +l.match(/maxPath=(\d+)/)[1] <= 40), logs.join('|'));
  assert(r.path.length - 1 <= 40);
  // issue #97: the first rung that the log names searches for its time. (Before: `beam=700 ... time_share_ms=9999.99 result=short` stood here first, a rung that had ended without a search.)
  assert.deepEqual(logs.filter(l => /ESCALATE/.test(l)), ['[TOS] ESCALATE beam=1200 maxPath=40 result=met floor=1+ time_share_ms=4999'], logs.join('|'));

  // limit 1: no route exists; the ladder ran (two rungs) and says so; no refusal word in its lines
  await capture(() => assert.rejects(runPuzzle([...args, '--max-moves', '1', '--time-ms', '10000'], io), /No verified/));
  const rungs = logs.filter(l => /^\[TOS\] ESCALATE /.test(l));
  assert.deepEqual(rungs.map(l => +/beam=(\d+)/.exec(l)[1]), [1200, 2000], logs.join('|'));
  assert(logs.some(l => /^\[TOS\] NOT_FOUND after ladder to beam=2000 maxPath=1 \(work budget used\)/.test(l)), logs.join('|'));
  assert(!logs.some(l => /ABORT|MISS|WARNING|INFEASIBLE/i.test(l)));

  // issue #97: which rungs a floor has, and that each one searches. One state is one read of the clock, and 1 ms of the work clock is 100 reads
  const clock = globalThis.performance, now = clock.now.bind(clock);
  let reads = 0;
  clock.now = () => { reads++; return now(); };
  const rungsOf = async (...options) => {   // [floor, beam, result, the share of its time that the rung used]
    const seen = [];
    let before = reads;
    console.log = l => { const m = /ESCALATE beam=(\d+) .* result=(\w+) floor=(\d+)\+ time_share_ms=(\d+)$/.exec(l); if (m) { seen.push([+m[3], +m[1], m[2], (reads - before) / (100 * m[4])]); before = reads; } };
    try { await runPuzzle([...args.slice(0, -2), ...options], io); } catch (e) { if (!/No verified/.test(e.message)) throw e; } finally { console.log = realLog; }
    return seen;
  };
  const little = await rungsOf('--max-moves', '120', '--time-ms', '2000'), enough = await rungsOf('--max-moves', '12', '--first-combos', '5+', '--time-ms', '2600');
  assert.deepEqual(little.map(r => r.slice(0, 3)), [[5, 700, 'short'], [4, 700, 'short'], [3, 700, 'met']], 'a floor with little time (500 ms) begins with the narrow rung');
  assert.deepEqual(enough.map(r => r.slice(0, 3)), [[5, 1200, 'short'], [5, 2000, 'short']], 'a floor with 2500 ms or more has the two wide ones');
  assert(little.slice(0, 2).every(r => r[3] > 0.7) && enough.every(r => r[3] > 0.1), JSON.stringify([little, enough]));   // (short routes: the beams of `enough` end by themselves)

  // explicit --beam / --max-path pin: no ESCALATE line, and the message says it is not a proof
  await capture(() => assert.rejects(runPuzzle([...args, '--beam', '700', '--max-path', '1'], io), /No verified/));
  assert(!logs.some(l => /ESCALATE/.test(l)), logs.join('|'));
  assert(logs.some(l => /^\[TOS\] NOT_FOUND with pinned beam=700 maxPath=1 /.test(l)), logs.join('|'));
  console.log('Puzzle ladder dispatch checks passed');
}).catch(e => { console.error(e); process.exitCode = 1; });
