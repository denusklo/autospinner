'use strict';
// Work order 74, solver level: the glass shield (加護) is ONE state and the WAVE decides what the plan does with it.
//   User, 2026-12-12: "the 2 shield are the same"; "it is definitely resolvable when match with 3"; "some times it depends on the enemy skill
//   on the result of the rune decision (should resolve or not? if yes resolve all or need to keep one at least? or no should not resolve?)".
//   --shield-rule=clear_all     every shielded rune dissolves in the FIRST batch
//   --shield-rule=keep_one      shielded runes may dissolve, at least one remains after the drag (keep:N = at least N)
//   --shield-rule=clear_none    no shielded rune is in any group of any batch
// The mark is per RUNE (the shield travels with the rune): a shielded Dark and a plain Dark differ. A board-file token `d+` is a shielded Dark.
// Boards: the eight shielded Dark runes of the relic run (relic-run/w6.board and w7.board, wave 4 bar 2 after the Pandora active; the shielded cells
// are the ones that state_kinds.py reads in fixtures/kinds-62/w6-board.png and w7-board.png), and boards with exactly one shielded rune.
// The CLI tests run `node phone/autospin.js --board FILE --dry` (no device, no clock assertion).
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const A = require('../algorithm.js');
const { Board, BoardSimulator, DoraSolver, SHIELD_BASE, isShielded, parseShieldRule } = A;

const L = 'wfgldh';
const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'shield74-'));

// ---------------------------------------------------------------------------------------------------------------- boards
const W6 = ['h l d+ d+ h d+', 'l h d+ d+ d+ l', 'h d+ h h h l', 'h l l l h h', 'h d+ h h l h'];                       // wave 4b, eight shielded Dark
const W7 = ['h* l d+ d+ h d+*', 'l* h d+ d+ d+ l*', 'h* d+ h h h l*', 'h* l l l h h*', 'h* d+ h h l h*'];               // the same with thorn columns 0 and 5
const ONE = ['h l d+ d h d', 'l h d d d l', 'h d h h h l', 'h l l l h h', 'h d h h l h'];                               // w6 with ONE shielded rune (2,0), the other seven Dark are plain
const text = rows => rows.join('\n') + '\n';

function cli(rows, extra = []) {
  const file = path.join(TMP, 'b' + Math.random().toString(16).slice(2) + '.txt');
  fs.writeFileSync(file, text(rows));
  const r = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', ...extra], { encoding: 'utf8', timeout: 150000 });
  return { out: r.stdout + r.stderr, code: r.status, lines: (r.stdout || '').split(/\r?\n/) };
}
const line = (res, key) => (res.lines.find(l => l.startsWith('[TOS] ' + key)) || '');
const resultOf = res => /^\[TOS\] SHIELD_RESULT=cleared (\d+) of (\d+) \(first batch (\d+)\); rule (\S+) (ok|MISS)/.exec(line(res, 'SHIELD_RESULT='));

// Independent check of a plan: replay the PATH on the board (shield values travel with the swaps), then look at what the dissolves take.
function replay(rows, res) {
  const g = rows.map(r => r.split(' ').map(t => {
    const type = L.indexOf(t[0]);
    return t.includes('+') ? SHIELD_BASE + type : type;
  }));
  const b = new Board(6, 5); b.fromArray(g);
  const pts = line(res, 'PATH=').split('=')[1].trim().split(' ').map(p => p.split(',').map(Number));
  for (let i = 1; i < pts.length; i++) b.swap(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  const total = b.grid.flat().filter(isShielded).length;
  const firstGroups = BoardSimulator.findComboGroups(b);
  const first = firstGroups.flatMap(g2 => g2.cells).filter(([x, y]) => isShielded(b.get(x, y))).length;
  const sim = BoardSimulator.resolve(b, { shieldRule: null });
  const left = sim.boardAfter.grid.flat().filter(isShielded).length;
  return { total, first, left, cleared: total - left };
}

// ---------------------------------------------------------------------------------------------------------------- the rule text
test('parseShieldRule: the four spellings, nothing else', () => {
  assert.deepStrictEqual(parseShieldRule('clear_all'), { mode: 'clear_all' });
  assert.deepStrictEqual(parseShieldRule('clear_none'), { mode: 'clear_none' });
  assert.deepStrictEqual(parseShieldRule('keep_one'), { mode: 'keep', keep: 1 });
  assert.deepStrictEqual(parseShieldRule('keep:3'), { mode: 'keep', keep: 3 });
  for (const bad of ['', 'keep', 'keep:0', 'keep:10', 'keep 2', 'clear', 'all', 'CLEAR_ALL', null, undefined]) assert.strictEqual(parseShieldRule(bad), null, String(bad));
});

// ---------------------------------------------------------------------------------------------------------------- the simulator
const grid = rows => rows.map(r => r.split(' ').map(t => t.includes('+') ? SHIELD_BASE + L.indexOf(t[0]) : L.indexOf(t)));
const FILL = ['f g l d h f', 'g l d h f g', 'l d h f g l', 'd h f g l d'];
const boardOf = rows => { const b = new Board(6, 5); b.fromArray(grid(rows)); return b; };

test('rule (simulator): a shielded rune dissolves when matched in three, like any rune (one state, no special blocking)', () => {
  const b = boardOf(['w+ w w f g l', ...FILL]);
  const groups = BoardSimulator.findComboGroups(b);
  assert.strictEqual(groups.length, 1);
  assert.strictEqual(groups[0].cells.length, 3);
  const sim = BoardSimulator.resolve(b, { shieldRule: { mode: 'clear_none' } });
  assert.strictEqual(sim.shieldCleared, 1);
  assert.strictEqual(sim.shieldFirstCleared, 1);
});

test('rule (simulator): the three rules judge the same drag differently (shielded runes in the first batch and in a cascade)', () => {
  // a first batch holds two of three shielded Water runes; the third dissolves only in a cascade
  const b = boardOf(['w+ w+ w f g l', 'g l d h f g', 'l d h f g l', 'd h f g l d', 'h f g l d h']);
  const clearAll = BoardSimulator.resolve(b, { shieldRule: { mode: 'clear_all' } });
  assert.strictEqual(clearAll.shieldTotalAll, 2);
  assert.strictEqual(clearAll.shieldFirstCleared, 2);
  assert.strictEqual(clearAll.shieldFirstOk, true);
  assert.strictEqual(clearAll.shieldViolated, false, 'clear_all is a demand of the first batch, not a violation');
  assert.strictEqual(BoardSimulator.resolve(b, { shieldRule: { mode: 'clear_none' } }).shieldViolated, true);
  assert.strictEqual(BoardSimulator.resolve(b, { shieldRule: { mode: 'keep', keep: 1 } }).shieldViolated, true, 'both dissolve: none remains');
  const keepOne = boardOf(['w+ w w f g l', 'g l d h f g', 'l d h f g l', 'd h f g l d', 'h f g l d h']);   // exactly one shielded rune, in a group
  assert.strictEqual(BoardSimulator.resolve(keepOne, { shieldRule: { mode: 'keep', keep: 1 } }).shieldViolated, true, 'exactly one shielded rune: it must stay, a group that takes it breaks keep_one');
  const stays = boardOf(['w+ f w w g l', 'g l d h f g', 'l d h f g l', 'd h f g l d', 'h f g l d h']);      // the group is the other three; the shielded one stays
  assert.strictEqual(BoardSimulator.resolve(stays, { shieldRule: { mode: 'keep', keep: 1 } }).shieldViolated, false);
  assert.strictEqual(BoardSimulator.resolve(stays, { shieldRule: { mode: 'clear_none' } }).shieldViolated, false);
  assert.strictEqual(BoardSimulator.resolve(stays, { shieldRule: { mode: 'clear_all' } }).shieldFirstOk, false);
});

test('rule (simulator): the rule is per RUNE: a shielded Dark in a group and a plain Dark in a group are told apart', () => {
  const plainGroup = boardOf(['d d d f g l', ...FILL]);                    // plain Dark group: clear_none is met
  assert.strictEqual(BoardSimulator.resolve(plainGroup, { shieldRule: { mode: 'clear_none' } }).shieldViolated, false);
  const shieldedGroup = boardOf(['d+ d d f g l', ...FILL]);               // the same group with one shielded Dark: clear_none is broken
  assert.strictEqual(BoardSimulator.resolve(shieldedGroup, { shieldRule: { mode: 'clear_none' } }).shieldViolated, true);
  const both = boardOf(['d+ d d f d d', ...FILL.map((r, i) => i === 0 ? 'g l h f g l' : r)]);   // shielded Dark in one group, plain Dark group beside it
  assert.strictEqual(BoardSimulator.resolve(both, { shieldRule: { mode: 'clear_all' } }).shieldFirstOk, true);
});

test('rule (simulator): without a rule the old floor stays (a colour keeps >= 1 shielded rune); the rule replaces it, it does not add to it', () => {
  const b = boardOf(['w+ w w f g l', ...FILL]);
  assert.strictEqual(BoardSimulator.resolve(b).shieldViolated, true, 'old floor: the only shielded Water dissolved');
  assert.strictEqual(BoardSimulator.resolve(b, { shieldRule: { mode: 'clear_all' } }).shieldViolated, false, 'clear_all: dissolving it is what the wave wants');
});

test('rule (DoraSolver): clear_all steers the beam: all shielded runes in the first batch; keep and clear_none are never violated by the answer', () => {
  const rows = ['w+ f w g g l', 'g w+ d h f g', 'l d w h g l', 'd h f g l d', 'h f g l d h'];
  const b = boardOf(rows);
  for (const [rule, ok] of [[{ mode: 'clear_all' }, s => s.shieldFirstOk], [{ mode: 'clear_none' }, s => s.shieldCleared === 0], [{ mode: 'keep', keep: 1 }, s => s.shieldTotalAll - s.shieldCleared >= 1]]) {
    BoardSimulator.shieldRule = rule;   // the process-wide setting that autospin.js makes (every resolve and every solver reads it)
    let sol;
    try { sol = new DoraSolver(b, { beamWidth: 300, maxPath: 12 }).solve(); } finally { BoardSimulator.shieldRule = null; }
    const after = b.clone();
    let [x, y] = [sol.startX, sol.startY];
    for (const p of sol.path.slice(1)) { after.swap(x, y, p.x, p.y); x = p.x; y = p.y; }
    assert.ok(sol.moves.length > 0, JSON.stringify(rule));
    assert.ok(ok(BoardSimulator.resolve(after, { shieldRule: rule })), JSON.stringify(rule) + ' is met by the plan');
  }
});

// ---------------------------------------------------------------------------------------------------------------- the CLI on the saved boards
test('CLI (relic run w6: eight shielded Dark): clear_all, keep_one, clear_none each give a plan that meets its rule (checked by an independent replay)', () => {
  const clearAll = cli(W6, ['--shield-rule=clear_all']);
  assert.strictEqual(clearAll.code, 0, clearAll.out);
  assert.strictEqual(line(clearAll, 'SHIELD_RULE='), '[TOS] SHIELD_RULE=clear_all (every shielded rune dissolves in the first batch; 8 shielded rune(s) on the board)');
  let m = resultOf(clearAll);
  assert.ok(m && m[4] === 'clear_all' && m[5] === 'ok' && m[1] === '8' && m[2] === '8' && m[3] === '8', line(clearAll, 'SHIELD_RESULT='));
  let r = replay(W6, clearAll);
  assert.deepStrictEqual([r.total, r.first, r.cleared], [8, 8, 8]);

  const keepOne = cli(W6, ['--shield-rule=keep_one']);
  assert.strictEqual(keepOne.code, 0, keepOne.out);
  m = resultOf(keepOne);
  assert.ok(m && m[4] === 'keep_one' && m[5] === 'ok' && Number(m[2]) === 8 && Number(m[1]) <= 7, line(keepOne, 'SHIELD_RESULT='));
  r = replay(W6, keepOne);
  assert.ok(r.left >= 1 && r.total === 8, 'at least one shielded rune remains: ' + JSON.stringify(r));
  assert.strictEqual(Number(m[1]), r.cleared, 'the line counts what the replay counts');

  const clearNone = cli(W6, ['--shield-rule=clear_none']);
  assert.strictEqual(clearNone.code, 0, clearNone.out);
  m = resultOf(clearNone);
  assert.ok(m && m[4] === 'clear_none' && m[5] === 'ok' && m[1] === '0' && m[3] === '0', line(clearNone, 'SHIELD_RESULT='));
  r = replay(W6, clearNone);
  assert.deepStrictEqual([r.cleared, r.first], [0, 0]);
});

test('CLI (relic run w7: the same eight shielded Dark with thorn columns): the three rules hold on the board with sealed columns', () => {
  for (const rule of ['clear_all', 'keep_one', 'clear_none']) {
    const res = cli(W7, ['--shield-rule=' + rule]);
    assert.strictEqual(res.code, 0, rule + ': ' + res.out.slice(-400));
    const m = resultOf(res);
    assert.ok(m && m[4] === rule && m[5] === 'ok', rule + ': ' + line(res, 'SHIELD_RESULT='));
    assert.ok(!/ABORT=/.test(res.out), rule + ': ' + res.out.slice(-300));
  }
});

test('CLI: the three rules give different plans on the same board (the state does not decide, the rule does)', () => {
  const paths = ['clear_all', 'keep_one', 'clear_none'].map(r => line(cli(W6, ['--shield-rule=' + r]), 'PATH='));
  assert.ok(paths.every(Boolean));
  assert.strictEqual(new Set(paths).size, 3, paths.join('\n'));
});

test('CLI (one shielded rune): keep_one leaves exactly that rune standing; clear_all dissolves it in the first batch; clear_none never takes it', () => {
  const keep = cli(ONE, ['--shield-rule=keep_one']);
  assert.strictEqual(keep.code, 0, keep.out);
  assert.match(line(keep, 'SHIELD_RESULT='), /cleared 0 of 1 \(first batch 0\); rule keep_one ok/);
  assert.deepStrictEqual(Object.values(replay(ONE, keep)), [1, 0, 1, 0], 'the one shielded rune is still on the board after every batch');
  const all = cli(ONE, ['--shield-rule=clear_all']);
  assert.match(line(all, 'SHIELD_RESULT='), /cleared 1 of 1 \(first batch 1\); rule clear_all ok/);
  assert.strictEqual(replay(ONE, all).first, 1);
  const none = cli(ONE, ['--shield-rule=clear_none']);
  assert.match(line(none, 'SHIELD_RESULT='), /cleared 0 of 1 \(first batch 0\); rule clear_none ok/);
  // keep:2 with one shielded rune cannot be met: stop before any search
  const impossible = cli(ONE, ['--shield-rule=keep:2']);
  assert.match(impossible.out, /\[TOS\] ABORT=shield-rule-keep-impossible keep 2 shielded runes, the board has 1/);
  assert.ok(!/PATH=/.test(impossible.out));
});

test('CLI: keep:N counts shielded runes (keep:3 of eight leaves at least three)', () => {
  const res = cli(W6, ['--shield-rule=keep:3']);
  assert.strictEqual(res.code, 0, res.out);
  const m = resultOf(res);
  assert.ok(m && m[4] === 'keep:3' && m[5] === 'ok' && Number(m[1]) <= 5, line(res, 'SHIELD_RESULT='));
  assert.ok(replay(W6, res).left >= 3);
});

test('CLI: no rule = the old floor, named as such in the result line (turn.py and drag.py do not accept it as a decision)', () => {
  const res = cli(W6, []);
  assert.strictEqual(res.code, 0, res.out);
  assert.match(line(res, 'SHIELD_RESULT='), /^\[TOS\] SHIELD_RESULT=cleared \d+ of 8 \(first batch \d+\); rule floor ok$/);   // drag.py wants every *_RESULT line to end in ok
  assert.match(line(res, 'SHIELD_FLOOR='), /^\[TOS\] SHIELD_FLOOR=Dark:\d+\/8 /);
  assert.strictEqual(line(res, 'SHIELD_RULE='), '');
});

test('CLI: the pre-search gate of --first-wave-have knows the rule (the old per-colour floor exists only without a rule)', () => {
  const allShielded = W6.map(r => r.replace(/d(?!\+)/g, 'd+'));   // every Dark of the board is shielded
  // clear_none: the shielded runes can never be in a group, so no group of Dark can dissolve: the gate says so before the search
  const none = cli(allShielded, ['--first-wave-have=d', '--shield-rule=clear_none']);
  assert.match(none.out, /FIRST_WAVE_HAVE_INFEASIBLE=Dark=0 dissolvable \(need 3\)/, none.out.slice(-300));
  // clear_all: they must dissolve, so a group of Dark is wanted: no floor, a plan that meets the rule
  const all = cli(allShielded, ['--first-wave-have=d', '--shield-rule=clear_all']);
  assert.ok(!/FIRST_WAVE_HAVE_INFEASIBLE/.test(all.out), all.out.slice(-300));
  assert.match(line(all, 'SHIELD_RESULT='), /rule clear_all ok/);
  // one shielded Dark among seven plain ones and clear_none: the seven plain runes are usable, the gate lets the search run
  const one = cli(ONE, ['--first-wave-have=d', '--shield-rule=clear_none']);
  assert.ok(!/FIRST_WAVE_HAVE_INFEASIBLE/.test(one.out), one.out.slice(-300));
});

test('CLI: an invalid rule is refused before the search', () => {
  for (const bad of ['all', 'keep', 'keep:0', 'keep:10', 'CLEAR_ALL']) {
    const res = cli(W6, ['--shield-rule=' + bad]);
    assert.match(res.out, /\[TOS\] ABORT=shield-rule-invalid/, bad);
    assert.ok(!/PATH=/.test(res.out), bad);
  }
});

test('CLI: a board without shielded runes plays as before whatever the rule says (result line 0 of 0)', () => {
  const plain = W6.map(r => r.replace(/\+/g, ''));
  const none = cli(plain, ['--workers', '1', '--max-path=12', '--beam=200']);
  const withRule = cli(plain, ['--workers', '1', '--max-path=12', '--beam=200', '--shield-rule=clear_all']);
  assert.strictEqual(line(none, 'PATH='), line(withRule, 'PATH='));
  assert.ok(!/SHIELD_RESULT/.test(none.out));
  assert.match(line(withRule, 'SHIELD_RESULT='), /cleared 0 of 0 \(first batch 0\); rule clear_all ok/);
});

test('CLI: the rule reaches the worker threads (one worker and the default pool give a plan that meets it)', () => {
  for (const workers of ['1', '4']) {
    const res = cli(W6, ['--shield-rule=clear_none', '--workers', workers]);
    assert.strictEqual(res.code, 0, res.out);
    assert.strictEqual(replay(W6, res).cleared, 0, 'workers ' + workers);
  }
});

let failed = 0;
for (const { name, fn } of tests) {
  try { fn(); console.log('ok   ' + name); }
  catch (e) { failed++; console.log('FAIL ' + name + '\n' + (e && e.stack || e)); }
}
fs.rmSync(TMP, { recursive: true, force: true });
console.log(failed ? `FAILED ${failed} of ${tests.length}` : `PASS ${tests.length}`);
process.exit(failed ? 1 : 0);
