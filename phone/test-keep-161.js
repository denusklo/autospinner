'use strict';
// Issue #161: the open findings of the review of work order 170 (--keep and --prefer), one test for each. Recorded boards, the real program with a fixed number of states, no clock. The rules of the two
// options themselves are in test-keep-170.js and test-prefer-170.js. `(L1)` to `(L9)` are the rows of the issue.
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { Board, BoardSimulator, DoraSolver, ExactRunesSearch, FALL_SEED, playFalls, fallSign, keptLines, planWorth } = require('../algorithm.js');

const LETTERS = 'wfgldh', [WATER, FIRE, WOOD, LIGHT, DARK, HEART] = [0, 1, 2, 3, 4, 5];
const FIVE_KEPT = 'hwggff/dgllfg/flffwd/fdhhfh/lgwfgf';   // recorded: 3 Dark that lie far apart
const FULL = 'ghgwwg/hlgghf/hdhfww/whhdhw/lddfdf', EARLY = 'ghddgf/hdgdwg/ghglhh/wwhlhl/lhdggh', SECOND = 'dhlwfw/hwdhdl/hgdwgf/fhwgfg/wgfwhl', OWNER = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl';   // recorded
const THORN = 'wlwggf/wfglfg/wlwllf/wwlfgf/wwglgg';   // 9 Water, 5 of them in the first column
const board = rows => { const b = new Board(6, 5); b.fromArray(rows.split('/').map(r => [...r].map(c => LETTERS.indexOf(c)))); return b; };
const tests = [];
const test = (name, fn) => tests.push({ name, fn });

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'keep-161-'));
let files = 0;
/** The output of the program for the board ROWS (or a board of tokens with a space between them). BEFORE: options of Node itself. */
function run(rows, options, before = []) {
  const file = path.join(dir, `board${files++}.txt`);
  fs.writeFileSync(file, rows.split('/').map(r => (r.includes(' ') ? r : [...r].join(' '))).join('\n') + '\n');
  return spawnSync(process.execPath, [...before, path.join(__dirname, 'autospin.js'), '--board', file, '--dry', '--workers=2', '--search-ms=0', ...options], { encoding: 'utf8' }).stdout;
}
const POLICY = ['--combo-policy=auto', '--search-states=200000'];
/** The steps of the combo policy in the output TEXT: [{ n, target, met, first, combos, moves, stays, wished }], and the number of the one that it took. */
function policy(text) {
  const steps = [...text.matchAll(/^\[TOS\] POLICY step (\d+) target=(.*?) result=(met|short)(?: first=(\d+) combos=(\d+) moves=(\d+))?(?: stays=(\d+)%)?(?: wished=(\d+))?/gm)]
    .map(m => ({ n: +m[1], target: m[2], met: m[3] === 'met', first: +m[4], combos: +m[5], moves: +m[6], stays: +m[7], wished: +m[8] }));
  return { steps, chosen: Number((/POLICY chosen step (\d+) of /.exec(text) || [])[1]), kind: /POLICY auto kind=(\S+) start=(\S+) /.exec(text).slice(1).join(' ') };
}
const pathOf = text => /^\[TOS\] PATH=(.*)$/m.exec(text)[1].split(' ').map(c => ({ x: +c[0], y: +c[2] }));
const moved = (rows, cells) => { const b = board(rows); for (let i = 1; i < cells.length; i++) b.swap(cells[i - 1].x, cells[i - 1].y, cells[i].x, cells[i].y); return b; };

test('a first step that finds no plan beside kept types is followed by one that asks for one combo (L1)', () => {
  const text = run(FIVE_KEPT, ['--keep=w,f,g,l,h', '--combo-policy=auto', '--search-states=340000']), { steps, chosen, kind } = policy(text);
  assert.strictEqual(kind, 'keep base');
  assert.deepStrictEqual(steps.map(s => [s.target, s.met]), [['constraints only', false], ['first-combos=1+', true]]);   // before: "no path" after the first one
  assert.strictEqual(chosen, 2);
  const sim = BoardSimulator.resolve(moved(FIVE_KEPT, pathOf(text)), {});
  assert.deepStrictEqual([sim.totalCombos, sim.totalClearedByType], [1, [0, 0, 0, 0, 3, 0]]);   // three Darks, and nothing else
  // a proof needs no second step
  assert.deepStrictEqual(policy(run(EARLY, ['--keep=l', '--clear-all=f', ...POLICY])).steps.map(s => s.target), ['constraints only']);   // one Fire on the board
});

test('a plan with as many combos as the counts allow is not the end while more of them fit into the first batch (L2)', () => {
  const text = run(FULL, ['--keep=w', ...POLICY]), { steps, chosen } = policy(text), last = steps[chosen - 1];
  assert.match(text, /^\[TOS\] KEEP_ROOM=first:5 all:5 /m);
  assert.ok(steps[0].first < 5 && steps[0].combos === 5, JSON.stringify(steps));   // before: this plan
  assert.deepStrictEqual([last.first, last.combos, last.stays >= 95], [5, 5, true], JSON.stringify(steps));
  assert.ok(steps.slice(1).every(s => /^worth-rungs=only first-combos=[45]\+ total-combos=5\+$/.test(s.target)), JSON.stringify(steps));
  assert.strictEqual(BoardSimulator.resolve(moved(FULL, pathOf(text)), {}).firstCombos, 5);
});

test('the policy knows the kind `keep` and what the counts allow: no step runs when nothing can be better (L5)', () => {
  const { steps, chosen, kind } = policy(run(EARLY, ['--keep=g,d,h', ...POLICY]));
  assert.strictEqual(kind, 'keep base');   // (a plain wave starts with the floor 5+)
  assert.deepStrictEqual([steps.length, chosen, steps[0].target, steps[0].first, steps[0].combos, steps[0].stays], [1, 1, 'constraints only', 2, 2, 100]);   // the counts allow two combos, and both are in the first batch
});

test('the count of --first-runes is no proof when a kept rune can go into a thorn column and a counted one out of it (L3)', () => {
  const b = board(THORN), kept = { keepTypes: [FIRE, WOOD, LIGHT], sealedColumns: [0] }, at = (n, more = {}) => ExactRunesSearch.impossible(b, { minFirstRunes: n, ...kept, ...more });
  // the route of the review: six Waters clear in the first batch, and four stood in a column that clears
  const after = moved(THORN, '0,1 1,1 1,2 0,2 0,1 1,1 2,1'.split(' ').map(c => ({ x: +c[0], y: +c[2] })));
  assert.strictEqual(BoardSimulator.resolve(after, { sealedColumns: [0] }).firstRunes, 6);
  assert.deepStrictEqual([at(6), at(9)], [null, null]);   // before: "at most 4 runes can clear"
  assert.match(at(10), /^at most 9 runes can clear in the first batch \(9 runes sit in colours with a full group, 25 cells can dissolve\)/);   // the colour counts are a proof here too
  assert.strictEqual(at(9, { keepTypes: [], firstWaveNoTypes: [FIRE, WOOD, LIGHT] }), null);
  assert.strictEqual(at(9, { keepTypes: [], noSolvableTypes: [FIRE, WOOD, LIGHT] }), null);
  assert.match(at(6, { sealedColumns: [0, 1, 2, 3, 4] }), /^at most 5 runes .* 5 cells can dissolve/);   // no more runes than cells that clear
  assert.match(at(26, { keepTypes: [] }), /^at most 25 runes /);   // nothing is excluded: as before
  // and the program: the ladder runs and finds all nine
  const text = run(THORN, ['--sealed=0', '--keep=f,g,l', '--first-runes=9', '--search-states=120000', '--worth-rungs=off']);
  assert.doesNotMatch(text, /by count|ABORT/);
  assert.match(text, /^\[TOS\] SOLVE .* firstRunes=9 /m);
});

test('a kept rune that is shocked is no first aim of the search, and the slow turns of a live spin keep its cell (L5)', () => {
  const hook = path.join(dir, 'aims.js');   // each worker thread says which cells it got as a first aim
  fs.writeFileSync(hook, "const t = require('worker_threads'); t.Worker = class extends t.Worker { constructor(file, o) { console.log('AIMS ' + JSON.stringify(o.workerData.options.priorityCells)); super(file, o); } };\n");
  const marked = OWNER.split('/').map(r => [...r].join(' ')).join('/').replace(/^l l/, 'l^ l'), aims = keep => [...new Set([...run(marked, [`--keep=${keep}`, '--search-states=30000'], ['-r', hook]).matchAll(/^AIMS (.*)$/gm)].map(m => m[1]))];
  assert.deepStrictEqual([aims('l'), aims('d')], [['[]'], ['[{"x":0,"y":0}]']]);
  // (a source check: a live spin needs a phone) the copy is taken before the first cell is dropped
  const source = fs.readFileSync(path.join(__dirname, 'autospin.js'), 'utf8');
  assert.ok(source.indexOf('const slowCells = [...priorityCells];') > 0 && source.indexOf('const slowCells = [...priorityCells];') < source.indexOf('priorityCells.splice('));
  assert.ok(source.includes('const dwellCells = [...slowCells, ...hazardDwellCells];'));
});

test('the policy compares its steps by the risk, and by the wish: a plan with fewer combos or a longer route can be the better one (L9)', () => {
  const byCombos = steps => steps.filter(s => s.met).sort((a, b) => b.combos - a.combos || b.first - a.first || a.moves - b.moves)[0].n;
  const risk = policy(run(EARLY, ['--keep=w', ...POLICY])), taken = risk.steps[risk.chosen - 1], worth = s => planWorth(s.combos, 1 - s.stays / 100);
  assert.strictEqual(byCombos(risk.steps), 1, 'the first step has the most combos of the shorter routes');
  assert.ok(risk.chosen > 1 && worth(taken) > worth(risk.steps[0]) + 0.5 && taken.stays > risk.steps[0].stays + 10, JSON.stringify(risk.steps));
  const wish = policy(run(EARLY, ['--prefer=w,g', '--combo-policy=auto', '--search-states=120000'])), best = wish.steps[wish.chosen - 1];
  assert.strictEqual(byCombos(wish.steps), 1);
  assert.ok(wish.chosen > 1 && best.combos === wish.steps[0].combos && best.wished > wish.steps[0].wished, JSON.stringify(wish.steps));
});

test('beside kept types the policy has a step of nothing but the worth rungs, and it brings the better plan (L9)', () => {
  const { steps, chosen } = policy(run(SECOND, ['--keep=f', ...POLICY]));
  assert.deepStrictEqual([steps[1].target, chosen], ['worth-rungs=only', 2]);
  assert.ok(steps[1].combos > steps[0].combos, JSON.stringify(steps));
});

test('the last choice of a search beside kept types is made with played falls (L9)', () => {
  let differ = 0;
  for (const [rows, keep] of [[OWNER, LIGHT], [EARLY, WATER], [SECOND, FIRE]]) {
    BoardSimulator.keepTypes = [keep];
    try {
      const plan = new DoraSolver(board(rows), { beamWidth: 60, maxPath: 20, minFirstCombos: 2, rankCombosFirst: true }).solve(), played = playFalls(plan.board, [keep], { falls: 200 });
      assert.strictEqual(plan.worth, planWorth(plan.comboCount, 1 - played.stay / 200), rows);
      if (plan.worth !== planWorth(plan.comboCount, fallSign(BoardSimulator.resolve(plan.board, {}).boardAfter, keptLines(board(rows), [keep], {})))) differ++;   // (what the beam steers by is another number)
    } finally { BoardSimulator.keepTypes = []; }
  }
  assert.ok(differ > 0);
});

test('the share of the line is rounded down, and its falls are not those that chose the plan (L7, L9)', () => {
  const seen = [];
  for (const [rows, keep] of [[OWNER, LIGHT], [EARLY, WATER], [SECOND, FIRE], [FULL, HEART]]) {
    const text = run(rows, [`--keep=${LETTERS[keep]}`, '--search-states=30000', '--worth-rungs=off', '--work-log']), left = moved(rows, pathOf(text));
    const [line, choice] = [FALL_SEED + 1, FALL_SEED].map(seed => playFalls(left, [keep], { falls: 400, seed }).stay);
    assert.strictEqual(Number(/KEEP_RISK=\w stays in (\d+)% of 400 falls/.exec(text)[1]), Math.floor(line / 4), rows);
    assert.strictEqual(Number(/KEEP_CHOICE=(\d+)% /.exec(text)[1]), Math.floor(choice / 4), rows);
    seen.push([line, choice]);
  }
  assert.ok(seen.some(([line]) => line % 4 > 0) && seen.some(([line, choice]) => Math.floor(line / 4) !== Math.floor(choice / 4)), JSON.stringify(seen));
  // the policy compares its steps by the falls of the choice; its answer has the line for the phone alone
  const text = run(FULL, ['--keep=w', ...POLICY]), { steps, chosen } = policy(text), left = moved(FULL, pathOf(text)), share = seed => Math.floor(playFalls(left, [WATER], { falls: 400, seed }).stay / 4);
  assert.deepStrictEqual([steps[chosen - 1].stays, Number(/KEEP_RISK=w stays in (\d+)% /.exec(text)[1])], [share(FALL_SEED), share(FALL_SEED + 1)]);
  assert.notStrictEqual(share(FALL_SEED), share(FALL_SEED + 1));
  assert.doesNotMatch(text, /KEEP_CHOICE/);
});

let finished = false;
process.on('exit', () => { fs.rmSync(dir, { recursive: true, force: true }); if (!finished) { console.log('FAIL the test file ended before all tests ran'); process.exitCode = 1; } });
let failed = 0;
for (const { name, fn } of tests) {
  const began = Date.now();
  try { fn(); console.log(`ok   ${name}${process.env.TEST_TIMES ? ` (${Date.now() - began} ms)` : ''}`); } catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e.stack || e)); }
}
console.log(`${tests.length - failed} of ${tests.length} passed`);
finished = true;
process.exitCode = failed ? 1 : 0;
