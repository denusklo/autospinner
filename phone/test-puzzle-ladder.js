'use strict';
// Work order 59 (review round 1): short puzzle dispatch checks of the beam ladder, route limit and pin. Fast tier (no long search:
// the limits make every search end at once). The long ladder runs are in test-puzzle-mode.js (slow tier).
const assert = require('node:assert/strict');
const {runPuzzle} = require('./puzzle-mode');
const darkTs = require('./fixtures/puzzle-route/dark-t.json');
const {withWorkClock} = require('./test-clock');   // work order 60: the time budgets of the search count work, not wall time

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

  // limit 1: no route exists; the ladder ran (three rungs) and says so; no refusal word in its lines
  await capture(() => assert.rejects(runPuzzle([...args, '--max-moves', '1', '--time-ms', '10000'], io), /No verified/));
  const rungs = logs.filter(l => /^\[TOS\] ESCALATE /.test(l));
  assert.equal(rungs.length, 3, logs.join('|'));
  assert(logs.some(l => /^\[TOS\] NOT_FOUND after ladder to beam=2000 maxPath=1 \(work budget used\)/.test(l)), logs.join('|'));
  assert(!logs.some(l => /ABORT|MISS|WARNING|INFEASIBLE/i.test(l)));

  // explicit --beam / --max-path pin: no ESCALATE line, and the message says it is not a proof
  await capture(() => assert.rejects(runPuzzle([...args, '--beam', '700', '--max-path', '1'], io), /No verified/));
  assert(!logs.some(l => /ESCALATE/.test(l)), logs.join('|'));
  assert(logs.some(l => /^\[TOS\] NOT_FOUND with pinned beam=700 maxPath=1 /.test(l)), logs.join('|'));
  console.log('Puzzle ladder dispatch checks passed');
}).catch(e => { console.error(e); process.exitCode = 1; });
