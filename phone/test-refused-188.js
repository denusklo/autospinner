'use strict';
// What the program refuses BEFORE any search, with its reason: a number that the runes of the board cannot make, and two rules that cannot go together. Recorded boards, the real program with a fixed number of
// states, no clock. The number in the name of a test is its GitHub issue. (The counts beside --keep: test-keep-170.js. The ones of the five shields: test-shield-demands.js.)
const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { Board, BoardSimulator } = require('../algorithm.js');

const LETTERS = 'wfgldh';
const OWNER = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl';   // recorded: 6 Water, 3 Fire, 3 Wood, 10 Light, 3 Dark, 5 Hearts
const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'refused-188-'));
const boards = new Map();
/** The output of the program for the board ROWS. */
function run(rows, ...options) {
  if (!boards.has(rows)) { boards.set(rows, path.join(dir, `board${boards.size}.txt`)); fs.writeFileSync(boards.get(rows), rows.split('/').map(r => [...r].join(' ')).join('\n') + '\n'); }
  const done = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', boards.get(rows), '--dry', '--workers=2', '--search-ms=0', ...options, '--search-states=60000'], { encoding: 'utf8' });
  return done.stdout + done.stderr;
}
const lines = (text, wanted) => text.split('\n').filter(line => wanted.test(line));
/** The lines that say why, of a call that must end before any search. */
function refused(rows, ...options) {
  const text = run(rows, ...options);
  assert.deepStrictEqual(lines(text, /SOLVE|PATH=|LADDER|ESCALATE|PLANNER|DRY_RUN/), [], options.join(' ') + '\n' + text.slice(0, 600));
  return lines(text, /ABORT=|NOT_FOUND|ERROR=/);
}
/** The first batch of the path in TEXT, played here: the number of its combos, and their types as letters. */
function first(rows, text) {
  const board = new Board(6, 5), cells = /^\[TOS\] PATH=(.*)$/m.exec(text)[1].split(' ').map(c => [+c[0], +c[2]]);
  board.fromArray(rows.split('/').map(r => [...r].map(c => LETTERS.indexOf(c))));
  for (let i = 1; i < cells.length; i++) board.swap(...cells[i - 1], ...cells[i]);
  const sim = BoardSimulator.resolve(board, {});
  return [sim.firstCombos, [...new Set(sim.groups.slice(0, sim.firstCombos).map(g => LETTERS[g.type]))].sort().join('')];
}

test('#188: a number of combos that the types outside --first-wave-no cannot make is a proof by count', () => {
  // without Light: 2 Water, 1 Fire, 1 Wood, 1 Dark and 1 Heart combo
  assert.deepStrictEqual(refused(OWNER, '--first-wave-no=l', '--first-combos=7+'), [
    '[TOS] NOT_FOUND by count: the colour counts allow at most 6 combos in the first batch with no Light in it (Water:6 Fire:3 Wood:3 Dark:3 Heart:5): 7 is out of reach on this board (a wider search cannot change this)',
    '[TOS] ABORT=keep-count at most 6 combo(s) in the first batch with no Light in it, required >=7 (no touch sent)']);   // (these words are read by bridge/phone_texts.py: "With these rules only 6 combos in the 1st batch are possible at most.")
  assert.match(refused(OWNER, '--first-wave-no=l,w', '--first-combos=5')[1], /ABORT=keep-count at most 4 combo\(s\) in the first batch with no Light,Water in it, required exactly 5 /);
  assert.match(refused(OWNER, '--first-wave-no=l,w', '--first-min-combos=5')[1], /at most 4 combo\(s\) .* required >=5 /);
  assert.match(refused(OWNER, '--first-wave-no=l', '--no-solvable=w', '--first-combos=5+')[1], /at most 4 combo\(s\) in the first batch with no Light in it/);   // a rune under a no-entry sign clears in no batch
  assert.match(refused(OWNER, '--first-wave-no=w,f,g,l,d,h', '--first-combos=1+')[0], /at most 0 combos in the first batch with no Water,Fire,Wood,Light,Dark,Heart in it \(no type is left\)/);
  assert.match(refused(OWNER, '--first-wave-no=l', '--2-match=h', '--first-combos=8+')[1], /at most 7 combo\(s\)/);   // 5 Hearts are two combos of a team that clears them in twos
  assert.match(refused(OWNER, '--first-wave-no=l', '--2-match=h', '--2-match-when=later', '--first-combos=7+')[1], /at most 6 combo\(s\)/);   // but one in the first batch
});

test('#188: a number that the counts allow is searched as before, and the combo policy tries its own numbers as before', () => {
  const text = run(OWNER, '--first-wave-no=l,w', '--first-combos=3+');
  assert.deepStrictEqual(lines(text, /ABORT|by count/), [], text.slice(-900));
  const [combos, types] = first(OWNER, text);
  assert.ok(combos >= 3 && !/[lw]/.test(types), `${combos} ${types}`);
  assert.deepStrictEqual(lines(run(OWNER, '--first-wave-no=l,w,f,g', '--first-combos=2+'), /by count/), []);   // one Dark combo and one of Hearts: the counts allow two
  // Four combos are possible at most, and the climb of the policy tries 5+: the step costs its share of the work as before, so the step after it has what it had, and the plan is the one of before
  const policy = run(OWNER, '--first-wave-no=l,w', '--combo-policy=auto', '--search-states=200000');
  const five = lines(policy, /POLICY step \d+ target=first-combos=5\+ result=short/);
  assert.strictEqual(five.length, 1, policy.slice(0, 1500));
  assert.ok(Number(/ states=(\d+) /.exec(five[0])[1]) > 1000, five[0]);
  assert.doesNotMatch(policy, /keep-count|the colour counts allow/);
  // the conversion of a card changes the types: nobody counts
  assert.doesNotMatch(run(OWNER, '--first-wave-no=l', '--convert=water:6', '--first-combos=7+'), /by count|keep-count/);
});

test('#201: a number of runes and a number of combos are two targets of the first batch: the pair is refused, as by spin.sh and the service', () => {
  for (const [option, name] of [['--first-combos=5+', '--first-combos'], ['--first-combos=max', '--first-combos'], ['--first-min-combos=5', '--first-combos'], ['--first-attr-combos=3', '--first-attr-combos']]) {
    const says = [`[TOS] ABORT=first-runes-combined --first-runes does not go with ${name}: two targets of the first batch, select the required one (no touch sent)`];
    assert.deepStrictEqual(refused(OWNER, '--first-runes=12', option), says);
    assert.deepStrictEqual(refused(OWNER, option, '--first-runes=12+'), says);
  }
  for (const alone of ['--first-runes=9+', '--first-combos=3+', '--first-attr-combos=2+']) assert.match(run(OWNER, alone), /DRY_RUN=1/, alone);   // each one alone has its path
});

test('#195, L7: the name of an option in capital letters is refused: nobody would read the rule', () => {
  for (const name of ['--SHAPE-GROUPS=T,1', '--L-GROUPS=1', '--Keep=f', '--First-combos=5+']) for (const more of [[], ['--combo-policy=auto']]) {
    assert.deepStrictEqual(refused(OWNER, name, ...more), [`[TOS] ERROR=${name}: no option has this name, all of them have small letters only`]);
  }
  assert.match(run(OWNER, '--shape-groups=T,1'), /ABORT=mech-combined T shape: --workers=2 /);   // in small letters it is read
});

test('#191, L3: every shielded rune must clear in the first batch, and one of them has a type that must not: said at once', () => {
  const shielded = OWNER.replace('lldhhl', 'l+l+dh+hl').split('/').map(row => row.match(/[a-z]\+?/g).join(' ')).join('\n') + '\n', file = path.join(dir, 'shielded.txt');   // two Light runes and a Heart
  fs.writeFileSync(file, shielded);
  boards.set('shielded', file);
  const says = types => [`[TOS] ABORT=first-wave-no-conflict ${types} cannot be both --shield-rule=clear_all (every shielded rune must clear in the first batch) and --first-wave-no (no touch sent)`];
  assert.deepStrictEqual(refused('shielded', '--shield-rule=clear_all', '--first-wave-no=l'), says('Light'));
  assert.deepStrictEqual(refused('shielded', '--shield-rule=clear_all', '--first-wave-no=h,f,l'), says('Light,Heart'));
  assert.deepStrictEqual(refused('shielded', '--shield-rule=clear_all', '--first-wave-no=h', '--combo-policy=auto'), says('Heart'));   // no other number of combos can change it
  assert.match(refused('shielded', '--shield-rule=clear_all', '--first-wave-no=l', '--keep=l')[0], /^\[TOS\] ABORT=keep-conflict Light cannot be both --keep and --shield-rule=clear_all /);   // kept in every batch: the words of before
  // no conflict: a type without a shielded rune, and each other rule of the shields
  for (const [rule, no] of [['clear_all', 'f'], ['keep_one', 'l'], ['clear_none', 'l,h'], ['keep:2', 'l']]) assert.doesNotMatch(run('shielded', `--shield-rule=${rule}`, `--first-wave-no=${no}`), /conflict/, `${rule} ${no}`);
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
