'use strict';
// Work order 170 (issue #158, "Clear a colour: most"): --prefer: a WISH: among the plans that meet every demand, one that clears many runes of the named types and still makes good combos.
// Here: the worth of a plan; a search with the wish against the same search without it; the worker threads; and autospin.js: no wave loses its plan to the wish, a wish that cannot help changes nothing, the
// numbers of PREFER_RESULT are those of a count of its own, and what cannot stand beside it. The same count in Python stands before the touch (plan_replay.prefers, test_wo170_keep.py).
const assert = require('assert');
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const threads = require('worker_threads'), started = [];
threads.Worker = class extends threads.Worker { constructor(file, options) { super(file, options); started.push(options.workerData); } };
const { Board, BoardSimulator, DoraSolver, TargetPlanner, HaveSearch, planWorth, wishedOf } = require('../algorithm.js');
const parallel = require('./parallel.js');

const LETTERS = 'wfgldh', [WATER, FIRE, WOOD, LIGHT, DARK, HEART] = [0, 1, 2, 3, 4, 5];
const OWNER = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl', ARENA = 'wwldwd/wfhdgw/fdhhwg/fwdfdl/hfgwdw', THIRD = 'dldgfh/gldgfl/dhhlhf/wlwgdf/dwwgld';   // the owner's battle of 2026-12-26, an arena battle of 2026-12-17, a stage of 2026-12-25
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => [...r].map(c => LETTERS.indexOf(c)))); return b; };
const tests = [];
const test = (name, fn) => tests.push({ name, fn });
/** FN() with the wish WISH ({types, first} or null), as the worth rungs of autospin.js set it. */
function wishing(wish, fn) { BoardSimulator.prefer = wish; try { return fn(); } finally { BoardSimulator.prefer = null; } }

/** What each batch clears, in other words than the simulator: [{ groups, letters }]. */
function played(rows, twos = () => '') {
  const g = rows.split('/').map(r => [...r]), out = [];
  for (let batch = 1; ; batch++) {
    const gone = new Set(), two = twos(batch), get = (x, y) => (y >= 0 && y < 5 && x >= 0 && x < 6 ? g[y][x] : '#');
    for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) for (const [dx, dy] of [[1, 0], [0, 1]]) {
      const c = get(x, y), n = two.includes(c) ? 2 : 3, line = Array.from({ length: n }, (_, k) => [x + k * dx, y + k * dy]);
      if (c !== ' ' && line.every(([u, v]) => get(u, v) === c)) for (const [u, v] of line) gone.add(v * 6 + u);
    }
    if (!gone.size) return out;
    const left = new Set(gone);
    let groups = 0;
    while (left.size) { groups++; const todo = [[...left][0]]; left.delete(todo[0]); while (todo.length) { const i = todo.pop(); for (const j of [i % 6 < 5 ? i + 1 : -1, i % 6 ? i - 1 : -1, i + 6, i - 6]) if (left.has(j) && g[Math.floor(j / 6)][j % 6] === g[Math.floor(i / 6)][i % 6]) { left.delete(j); todo.push(j); } } }
    out.push({ groups, letters: [...gone].map(i => g[Math.floor(i / 6)][i % 6]).sort().join('') });
    for (let x = 0; x < 6; x++) { const stay = [0, 1, 2, 3, 4].filter(y => !gone.has(y * 6 + x) && g[y][x] !== ' ').map(y => g[y][x]); for (let y = 0; y < 5; y++) g[y][x] = stay[y - 5 + stay.length] ?? ' '; }
  }
}
function moved(rows, cells) {
  const g = rows.split('/').map(r => [...r]);
  for (let i = 1; i < cells.length; i++) { const a = cells[i - 1], b = cells[i]; [g[a.y][a.x], g[b.y][b.x]] = [g[b.y][b.x], g[a.y][a.x]]; }
  return g.map(r => r.join('')).join('/');
}
const cleared = (batches, types) => batches.map(b => [...b.letters].filter(c => types.some(t => LETTERS[t] === c)).length);
const sum = list => list.reduce((n, v) => n + v, 0);

test('the worth of a plan: its combos, and the price of each wished rune that clears', () => {
  const price = BoardSimulator.preferPrice;
  assert.ok(price > 0);
  assert.deepStrictEqual([planWorth(6, 0), planWorth(6, 0, 5), planWorth(6, 0.1, 5)], [6, Math.round((6 + 5 * price) * 50) / 50, Math.round((6 + 5 * price - 0.1 * BoardSimulator.keepPrice) * 50) / 50]);
  // three Woods clear, then three Hearts: the whole move, or the first batch only
  const b = new Board(6, 5);
  b.fromArray('....../h...../g...../g...../ghhwfl'.split('/').map(r => [...r].map(c => LETTERS.indexOf(c))));
  const sim = BoardSimulator.resolve(b, {});
  assert.deepStrictEqual([[HEART], [WOOD], [HEART, WOOD], [WATER]].map(types => [wishedOf(sim, { types, first: false }), wishedOf(sim, { types, first: true })]), [[3, 0], [3, 3], [6, 3], [0, 0]]);
  assert.strictEqual(wishedOf(sim, null), 0);
});

test('a search with the wish clears more of the wished runes and keeps the demands, and costs few combos', () => {
  const all = { without: [0, 0], with: [0, 0], there: 0 };
  for (const [rows, types] of [[OWNER, [DARK, HEART]], [OWNER, [WATER]], [ARENA, [HEART, WOOD]], [ARENA, [FIRE]], [THIRD, [LIGHT, DARK]], [THIRD, [WATER, WOOD]]]) for (const rankCombosFirst of [false, true]) {
    const options = { beamWidth: 200, maxPath: 24, minFirstCombos: 3, rankCombosFirst };
    for (const [name, wish] of [['without', null], ['with', { types, first: false }]]) {
      const plan = wishing(wish, () => new DoraSolver(board(rows), options).solve()), batches = played(moved(rows, plan.path));
      assert.ok(batches[0].groups >= 3, `${rows} ${types} ${name}`);
      assert.strictEqual(plan.comboCount, sum(batches.map(b => b.groups)));
      all[name][0] += sum(cleared(batches, types)); all[name][1] += plan.comboCount;
      if (wish !== null) assert.strictEqual(plan.worth, planWorth(plan.comboCount, 0, sum(cleared(batches, types))));
      else assert.strictEqual(plan.worth, undefined);
    }
    all.there += [...rows].filter(c => types.some(t => LETTERS[t] === c)).length;
  }
  const share = name => all[name][0] / all.there;
  assert.ok(share('with') > share('without') + 0.08, `${share('without')} without the wish, ${share('with')} with it`);
  assert.ok(all.with[1] >= all.without[1] - 12, `${all.without[1]} combos in 12 plans without the wish, ${all.with[1]} with it`);
});

test('only the first batch counts for a wish under the green grid', () => {
  const run = first => wishing({ types: [LIGHT], first }, () => new DoraSolver(board(OWNER), { beamWidth: 200, maxPath: 24, rankCombosFirst: true }).solve());
  const plan = run(true), batches = played(moved(OWNER, plan.path));
  assert.strictEqual(plan.worth, planWorth(batches[0].groups, 0, cleared(batches, [LIGHT])[0]));
  assert.ok(plan.worth >= planWorth(played(moved(OWNER, run(false).path))[0].groups, 0, cleared(played(moved(OWNER, run(false).path)), [LIGHT])[0]));
});

test('the planner and the must-clear search know the wish, and the worker threads get it', async () => {
  const wish = { types: [FIRE], first: false }, b = board(OWNER);
  const routed = wishing(wish, () => new TargetPlanner(b, { clearTypes: [HEART], beamWidth: 60, maxPath: 30 }).solve().solution);
  assert.strictEqual(routed.worth, planWorth(routed.comboCount, 0, sum(cleared(played(moved(OWNER, routed.path)), [FIRE]))));
  const have = types => new HaveSearch(b, { firstWaveHaveTypes: [WATER, HEART], maxPath: 14, haveBeamWidth: 200, extraSteps: 6 }).solve();
  const fires = plan => sum(cleared(played(moved(OWNER, plan.path)), [FIRE]));
  assert.ok(fires(wishing(wish, have)) >= fires(have()));
  BoardSimulator.prefer = wish;
  try {
    for (const [name, options] of [['solveDoraParallel', { minFirstCombos: 3, beamWidth: 200, maxPath: 14 }], ['solveClearAllParallel', { clearTypes: [HEART], beamWidth: 60, maxPath: 30 }]]) {
      started.length = 0;
      const r = await parallel[name](b, options, 3), plan = r.solution === undefined ? r : r.solution;
      assert.ok(started.length > 0 && started.every(d => assert.deepStrictEqual([d.prefer, d.preferPrice], [wish, BoardSimulator.preferPrice]) === undefined), name);
      assert.strictEqual(plan.worth, planWorth(plan.comboCount, 0, fires(plan)), name);
    }
  } finally { BoardSimulator.prefer = null; parallel.setThreads(null); }
});

// ---- the program -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'prefer-170-'));
let files = 0;
function commandOf(rows, options) {
  const file = path.join(dir, `board${files++}.txt`);
  fs.writeFileSync(file, rows.split('/').map(r => (r.includes(' ') ? r : [...r].join(' '))).join('\n') + '\n');
  return [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--workers=2', '--search-ms=0', ...(options.some(o => o.startsWith('--search-states=')) ? [] : ['--search-states=45000']), ...options];
}
const run = (rows, ...options) => spawnSync(process.execPath, commandOf(rows, options), { encoding: 'utf8' }).stdout;
async function runs(rows, lists) {   // four at a time
  const out = [];
  let next = 0;
  const lane = async () => { while (next < lists.length) { const i = next++; out[i] = await new Promise(done => { let text = ''; const p = spawn(process.execPath, commandOf(rows, lists[i])); p.stdout.on('data', d => { text += d; }); p.on('close', () => done(text)); }); } };
  await Promise.all([lane(), lane(), lane(), lane()]);
  return out;
}
const lines = (text, words) => text.split(/\r?\n/).filter(l => words.test(l));
const field = (text, name) => (new RegExp(`^\\[TOS\\] ${name}=(.*)$`, 'm').exec(text) || [])[1];
const pathOf = text => field(text, 'PATH').split(' ').map(c => ({ x: +c[0], y: +c[2] }));

test('autospin.js: with the wish a wave has a plan when it has one without it, and the numbers of the line are true', async () => {
  const waves = [[], ['--combo-policy=auto', '--search-states=120000'], ['--first-combos=5+'], ['--first-combos=4'], ['--total-combos=max'], ['--clear-all=h', '--search-states=120000'], ['--first-wave-have=w,f,h'],
    ['--keep=h'], ['--2-match=d'], ['--first-combos=max'], ['--first-combos=9+'], ['--start=0,0', '--end=5,4']];
  const texts = await runs(OWNER, waves.flatMap(w => [w, ['--prefer=l,d', ...w]]));
  for (const [n, wave] of waves.entries()) {
    const [without, text] = [texts[2 * n], texts[2 * n + 1]], what = wave.join(' ') || 'alone', has = t => /^\[TOS\] DRY_RUN=1/m.test(t);
    assert.strictEqual(has(text), has(without), `${what}: a plan`);
    assert.match(text, /^\[TOS\] PREFER=Light,Dark \(a wish: many runes of these types should clear in the whole move; one of them is worth 1 combo, and no plan is refused for it\)$/m);
    assert.deepStrictEqual(lines(without, /PREFER|WORTH/), wave.some(o => o.startsWith('--keep')) ? lines(without, /WORTH/) : [], `${what}: without the option no line speaks of it`);
    if (!has(text)) continue;
    const twos = () => (wave.includes('--2-match=d') ? 'd' : ''), batches = played(moved(OWNER, pathOf(text)), twos), found = cleared(batches, [LIGHT, DARK]);
    assert.strictEqual(field(text, 'PREFER_RESULT'), `l,d ${sum(found)} of 13 (first batch ${found[0] ?? 0}) ok`, what);
    assert.deepStrictEqual(lines(text, /ABORT|MISS|INFEASIBLE|WARNING/i), [], `${what}: turn.py refuses a log with these words`);
    if (wave.includes('--keep=h')) assert.strictEqual(sum(cleared(batches, [HEART])), 0);
    if (wave.includes('--first-combos=max')) assert.strictEqual(field(text, 'PATH'), field(without, 'PATH'));   // `try most` looks for one number only: the wish has no say, the line reports
  }
  // the plan that stands after the rungs is worth at least as much as the one before them
  const work = /WORTH_WORK .* worth=([\d.]+) before=([\d.]+)/.exec(texts[1]), old = played(moved(OWNER, pathOf(texts[0])));
  assert.ok(+work[1] >= +work[2], work[0]);
  assert.strictEqual(+work[2], planWorth(sum(old.map(b => b.groups)), 0, sum(cleared(old, [LIGHT, DARK]))), 'the plan before the rungs is the one of the search without the wish');
  const wishes = [...texts[3].matchAll(/POLICY step (\d+) .* result=met first=\d+ combos=(\d+) moves=\d+ wished=(\d+) /g)].map(m => [m[1], planWorth(+m[2], 0, +m[3])]), chosen = /POLICY chosen step (\d+) /.exec(texts[3])[1];
  assert.strictEqual(wishes.find(s => s[0] === chosen)[1], Math.max(...wishes.map(s => s[1])), JSON.stringify(wishes));
  // the combo policy looks for the first batch first (5+): the step of the wish keeps that floor, and never asks for more than the plan so far has
  assert.match(texts[3], /POLICY step 2 target=worth-rungs=only first-combos=5\+ result=met first=[5-9] /);
  const start = (await runs(OWNER, [['--prefer=l,d', '--combo-policy=auto', '--search-states=120000', '--start=0,0', '--end=5,4']]))[0], had = +/POLICY step 1 .* first=(\d+) /.exec(start)[1];
  assert.ok(start.includes(`target=worth-rungs=only first-combos=${Math.min(had, 5)}+ `), start);
});

test('autospin.js: a wish that cannot help changes no plan', async () => {
  const few = 'lldhhl/lghlwg/wllwwg/dwwlfl/dlhfhl';   // 2 Fire: no path clears them
  for (const wave of [['--combo-policy=auto', '--search-states=120000'], ['--first-combos=5+'], []]) {
    const [without, text] = await runs(few, [wave, ['--prefer=f', ...wave]]);
    assert.strictEqual(field(text, 'PATH'), field(without, 'PATH'), wave.join(' '));
    assert.strictEqual(field(text, 'PREFER_RESULT'), 'f 0 of 2 (first batch 0) ok');
    assert.match(text, /PREFER_ROOM=0 of the wished runes and 8 combos /);
  }
});

test('autospin.js: only the first batch, all six types, and what cannot stand beside the wish', () => {
  const text = run(OWNER, '--prefer=l', '--prefer-when=first', '--first-combos=3+'), found = cleared(played(moved(OWNER, pathOf(text))), [LIGHT]);
  assert.strictEqual(field(text, 'PREFER_RESULT'), `l ${found[0]} of 10 (first batch ${found[0]}) ok`);
  assert.match(field(text, 'PREFER'), /should clear in the first batch;/);
  assert.match(run(OWNER, '--prefer=w,f,g,l,d,h'), /PREFER_RESULT=w,f,g,l,d,h \d+ of 30 /);
  const stop = (...options) => (/ABORT=\S+ \S+|ERROR=\S+/.exec(spawnSync(process.execPath, [...commandOf(OWNER, []).slice(0, 4), '--prefer=l', ...options], { encoding: 'utf8' }).stdout) || [''])[0];
  assert.deepStrictEqual([stop('--keep=l'), stop('--rearrange'), stop('--l-groups=1'), stop('--shape-cells=3,1+4,1+5,1:w')], ['ABORT=keep-conflict Light', 'ABORT=prefer-unsupported --prefer', 'ABORT=mech-combined --prefer=l', 'ABORT=shape-with-rule --prefer=l']);
  for (const wrong of [['--prefer'], ['--prefer='], ['--prefer=x'], ['--prefer=l', '--prefer-when=later'], ['--prefer-when=first'], ['--prefer=l', '--worth-rungs=on']]) assert.deepStrictEqual(lines(run(OWNER, ...wrong), /SOLVE|PATH=/), [], wrong.join(' '));
  for (const [option, says] of [['--prefer=f,w', 'Incomplete turn frame'], ['--prefer=fire', 'Incomplete turn frame'], ['--prefer-when=first', 'Incomplete turn frame'], ['--prefer=x', 'ordinary solver targets'], ['--prefer=f,most', 'ordinary solver targets']]) {
    assert.ok(spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--spin-frame', '--dry', option], { encoding: 'utf8', input: '' }).stderr.includes(says), option);
  }
});

let finished = false;   // (a promise that never settles ends Node with exit 0 before the last line)
process.on('exit', () => { fs.rmSync(dir, { recursive: true, force: true }); if (!finished) { console.log('FAIL the test file ended before all tests ran'); process.exitCode = 1; } });
(async () => {
  let failed = 0;
  for (const { name, fn } of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e.stack || e)); }
  }
  console.log(`${tests.length - failed} of ${tests.length} passed`);
  finished = true;
  process.exitCode = failed ? 1 : 0;
})();
