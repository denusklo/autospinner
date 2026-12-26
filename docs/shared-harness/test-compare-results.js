/*
Status: COMPLETE
Purpose: Tests of compare-results.js (work order 135, issue #86): `equal` means every single test, the only allowed difference is a name that platform-skips.json of the commit holds for that
         platform, and the proof needs a passed full run of BOTH machines for each of the three NEWEST commits of the branch (review 135, M1: no commit is passed over), on one
         state of each machine (L4). Reports are made up; one small git repository; no phone, no network.
Usage: node docs/shared-harness/test-compare-results.js
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const results = require('./compare-results.js');

const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'compare-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

const SHA = 'a'.repeat(40);
const row = (name, status = 'ok', missing = []) => [name, status, '', missing];
const file = (name, rows, over = {}) => ({ file: name, base: name.split('#')[0], status: 'PASS', exit: 0, ms: 1, kind: 'unittest', tests: rows, missing: [], folders: {}, ...over });
function report(platform, files, over = {}) {
  return { schema: 2, commit: SHA, clean: true, platform, layout: 'main folder', node: 'v22', environment: { python: '3.12.1', system: 'System 1 x64', libraries: '40 0123456789abcdef' }, tier: 'full', filter: null, started: '2026-12-25T00:00:00.000Z', wallMs: 1000, jobs: 5, exit: 0, verdict: 'RUN_TESTS PASS (full)', planned: files.map(f => f.file), notRun: [], files, complete: true, ...over };
}
const LIST = [{ file: 'w.py', test: 'W.test_paths', runsOn: ['win32'], reason: 'x' }, { file: 'hooks.js', test: '(whole file)', runsOn: ['win32'], reason: 'x' }];
const pc = (files, over) => report('win32', files, over);
const mac = (files, over) => report('darwin', files, over);
const differences = (a, b, list = LIST) => results.compare(a, b, list).differences;

test('equal: the same tests with the same status; the order of the files and of the tests does not matter, the times and the reasons do not', () => {
  const a = pc([file('a.py#1/2', [row('A.x'), row('A.y', 'skip')]), file('b.js', [row('one'), row('two')], { kind: 'lines' })]);
  const b = mac([file('b.js', [row('two'), row('one')], { kind: 'lines', ms: 99 }), file('a.py#1/2', [['A.y', 'skip', 'another reason', []], row('A.x')])]);
  assert.deepStrictEqual(results.compare(a, b, LIST), { differences: [], named: [], tests: 4, bothSkipped: 1 });
});

test('every kind of difference is found, one line each', () => {
  const base = [row('A.x'), row('A.y')];
  for (const [other, message, over] of [
    [[row('A.x'), row('A.y', 'skip')], /A\.y: ok on win32, skip on darwin/],
    [[row('A.x'), row('A.y', 'fail')], /A\.y: ok on win32, fail on darwin/],
    [[row('A.x')], /A\.y: ok on win32, no result on darwin/],                     // a test that is gone there
    [[...base, row('A.z')], /A\.z: no result on win32, ok on darwin/],
    [[...base, row('A.x')], /A\.x: ok on win32, ok \+ ok on darwin/],              // the same name twice
    [[row('A.x'), row('A.y', 'ok', ['screenshots/r/a.raw'])], /A\.y: ok on both, but it looked in vain for nothing on win32 and screenshots\/r\/a\.raw on darwin/],
    [base, /outside of the tests it looked in vain for nothing on win32 and screenshots\/q on darwin/, { missing: ['screenshots/q'] }],
    [base, /listed phone\/screenshots\/r with no recordings on win32 and 7 on darwin/, { folders: { 'screenshots/r': 7 } }],
    [base, /exit 0 on win32, 70 on darwin/, { exit: 70 }],                         // strict cache: every test passed, the file did not
    [base, /read in two ways/, { kind: 'lines' }],
  ]) {
    const found = differences(pc([file('a.py', base)]), mac([file('a.py', other, over)]));
    assert.strictEqual(found.length, 1, `${message}: ${found.join(' | ')}`);
    assert.match(found[0], message);
    assert.match(found[0], /^a\.py: /);
  }
  assert.match(differences(pc([file('a.py', base), file('b.py', [])]), mac([file('a.py', base)])).join(), /^b\.py: no result on darwin$/);
  assert.match(differences(pc([file('a.py', base)]), mac([file('a.py', base), file('b.py', [])])).join(), /^b\.py: no result on win32$/);
});

test('a folder that both listed with another number of recordings is a difference', () => {
  const at = n => [file('a.py', [row('A.x')], { folders: { 'screenshots/r': n } })];
  assert.deepStrictEqual(differences(pc(at(7)), mac(at(7))), []);
  assert.match(differences(pc(at(7)), mac(at(5))).join(), /listed phone\/screenshots\/r with 7 recordings on win32 and 5 on darwin/);
});

test('a named skip is allowed only when the list of the commit names it for that platform; the word in the report is not enough', () => {
  const a = pc([file('w.py', [row('W.test_paths'), row('W.other')]), file('hooks.js', [row('h')], { kind: 'lines' })]);
  const b = mac([file('w.py', [row('W.test_paths', 'platform-skip'), row('W.other')])], { notRun: [{ file: 'hooks.js', why: 'platform', reason: 'r' }] });
  const sum = results.compare(a, b, LIST);
  assert.deepStrictEqual([sum.differences, sum.named.sort()], [[], ['hooks.js (whole file) on darwin', 'w.py :: W.test_paths on darwin']]);
  const without = differences(a, b, []);   // the same reports, a list without these names
  assert.strictEqual(without.length, 2, without.join(' | '));
  assert.match(without.join('\n'), /hooks\.js: no result on darwin \(r\)/);
  assert.match(without.join('\n'), /W\.test_paths: left out on darwin, but docs\/shared-harness\/platform-skips\.json does not name it/);
  const wrongSide = differences(pc([file('w.py', [row('W.test_paths', 'platform-skip')])]), mac([file('w.py', [row('W.test_paths')])]));
  assert.match(wrongSide.join(), /left out on win32, but/, 'the entry says that the test runs on Windows');
  assert.match(differences(a, mac([file('w.py', [row('W.test_paths', 'platform-skip'), row('W.other', 'skip')])], { notRun: [] })).join(), /W\.other: ok on win32, skip on darwin/, 'only the named test, not its file');
});

test('issue 140, L7: a test that the PC skips with the words `planned skip on Windows:` and that passed on the other machine is a named skip; other words, a failure there or the other way round are differences', () => {
  const planned = ['b', 'skip', 'planned skip on Windows: no such `ps`', []];
  const one = rows => [file('t.js', [row('a'), ...rows], { kind: 'lines' })];
  const sum = results.compare(pc(one([planned])), mac(one([row('b')])), LIST);
  assert.deepStrictEqual([sum.differences, sum.named, sum.tests, sum.bothSkipped], [[], ['t.js :: b on win32 (planned)'], 2, 0]);
  assert.deepStrictEqual(results.compare(mac(one([row('b')])), pc(one([planned])), LIST).named, ['t.js :: b on win32 (planned)'], 'the order of the two reports does not matter');
  for (const [here, there, words] of [
    [['b', 'skip', 'no recordings on this machine', []], row('b'), /b: skip on win32, ok on darwin/],
    [planned, row('b', 'fail'), /b: skip on win32, fail on darwin/],
    [planned, row('b', 'ok', ['screenshots/x.raw']), /b: skip on win32, ok on darwin/],
    [row('b'), planned, /b: ok on win32, skip on darwin/],
  ]) assert.match(differences(pc(one([here])), mac(one([there]))).join(), words);
  assert.match(differences(pc(one([planned])), mac(one([]))).join(), /b: skip on win32, no result on darwin/);
});

test('reports that cannot be compared are an error, never `equal`', () => {
  const files = [file('a.py', [row('A.x')])];
  for (const [b, message] of [
    [mac(files, { commit: 'b'.repeat(40) }), /another commit/], [mac(files, { tier: 'fast' }), /another tier/], [mac(files, { filter: 'a' }), /another filter/], [mac(files, { clean: false }), /not clean/],
  ]) assert.throws(() => results.compare(pc(files), b, LIST), error => error instanceof results.NotComparable && message.test(error.message));
  assert.throws(() => results.compare(pc(files, { commit: '' }), mac(files, { commit: '' }), LIST), /no commit/);
  const at = path.join(SCRATCH, 'bad.json');
  for (const [text, message] of [
    ['{', /is no report/], ['{"schema": 2}', /no complete report/], [JSON.stringify(mac(files, { complete: undefined })), /no complete report/], [JSON.stringify(mac(files, { schema: 1 })), /no complete report/],
    [JSON.stringify(mac(files, { planned: ['a.py', 'b.py'] })), /1 planned file\(s\) without exactly one result, first b\.py/],
  ]) { fs.writeFileSync(at, text); assert.throws(() => results.readReport(at), message); }
  assert.throws(() => results.readReport(path.join(SCRATCH, 'none.json')), results.NotComparable);
});

// ---- the command line and the proof, on a small repository ---------------------------------------------------------------------------
const REPO = path.join(SCRATCH, 'repo');
const git = (...args) => { const r = spawnSync('git', ['-C', REPO, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' }); assert.strictEqual(r.status, 0, r.stderr); return r.stdout.trim(); };
const commits = [];
function setUpRepo() {
  fs.mkdirSync(path.join(REPO, 'docs', 'shared-harness'), { recursive: true });
  git('init', '-q', '-b', 'master');
  fs.writeFileSync(path.join(REPO, 'docs', 'shared-harness', 'platform-skips.json'), JSON.stringify({ skips: LIST }));
  for (let n = 0; n < 5; n++) { fs.writeFileSync(path.join(REPO, 'n.txt'), String(n)); git('add', '-A'); git('commit', '-q', '-m', `c${n}`); commits.push(git('rev-parse', 'HEAD')); }
  git('checkout', '-q', '-b', 'side', commits[3]);
  fs.writeFileSync(path.join(REPO, 'side.txt'), 's'); git('add', '-A'); git('commit', '-q', '-m', 'side'); commits.side = git('rev-parse', 'HEAD');
  git('checkout', '-q', 'master');
}
const quietly = fn => { const said = []; const [log, err] = [console.log, console.error]; console.log = console.error = text => { said.push(String(text)); }; try { return { code: fn(), said: said.join('\n') }; } finally { console.log = log; console.error = err; } };
let folders = 0;
/** A folder of reports: [[commit index or name, platform, options]...]; options: rows, over, name. */
function folderOf(list) {
  const dir = path.join(SCRATCH, `proof${folders++}`);
  fs.mkdirSync(dir);
  list.forEach(([commit, platform, { rows = [row('A.x')], over = {} } = {}], n) => fs.writeFileSync(path.join(dir, `${String(n).padStart(2, '0')}.json`), JSON.stringify(report(platform, [file('a.py', rows)], { commit: commits[commit], ...over }))));
  return dir;
}
const MACHINE = 'node v22, python 3.12.1, System 1 x64, libraries 40 0123456789abcdef';   // environmentText of the made-up reports: this machine "is" the one of the reports
const prove = (list, present = () => MACHINE) => quietly(() => results.main(['--proof', folderOf(list), '--repo', REPO], { present }));
const both = (...ids) => ids.flatMap(id => [[id, 'win32'], [id, 'darwin']]);
const short = id => commits[id].slice(0, 12);

test('the proof holds when each of the three NEWEST commits of the branch has a passed full run of both machines and all are equal', () => {
  const { code, said } = prove(both(2, 3, 4));
  assert.strictEqual(code, 0, said);
  assert.strictEqual(said.match(/^EQUAL /gm).length, 3);
  assert.match(said, new RegExp(`^EQUALITY_PROOF PASS: the 3 newest commits of master \\(newest ${short(4)}, 0 commits ahead of the row\\) each have a full run of both machines that passed, and all are equal apart from the named skips\\. The commander and the user decide what follows$`, 'm'));
  assert.match(said, /^MACHINE win32: node v22, python 3\.12\.1, System 1 x64, libraries 40 0123456789abcdef \(first in 0\d\.json\)$/m);
  assert.match(said, /^MACHINE darwin: /m);
});

test('review 135 M1 (the case of the review): the two newest commits failed on the second machine and have no report of the PC; three older commits are green on both: the proof FAILS and names them', () => {
  // before the fix: the row was "the newest commits that have a report of the PC" = 2, 1, 0; result `ok: true`, three EQUAL lines, nothing about 4 and 3
  const failed = { over: { exit: 1, verdict: 'RUN_TESTS FAIL (full)' } };
  const { code, said } = prove([...both(0, 1, 2), [3, 'darwin', failed], [4, 'darwin', failed]]);
  assert.strictEqual(code, 1, said);
  for (const id of [4, 3]) assert.match(said, new RegExp(`^BREAKS THE ROW ${short(id)}: the PC: no report; a merge check without RUN_TESTS_JSON writes none; \\d+\\.json: exit 1 \\(RUN_TESTS FAIL \\(full\\)\\)$`, 'm'));
  assert.match(said, new RegExp(`^EQUAL ${short(2)}: `, 'm'), 'the third commit of the row');
  assert.strictEqual(said.match(/^EQUAL /gm).length, 1, 'commits 1 and 0 are not in the row');
  assert.strictEqual(said.match(/^NOT COUNTED .* commit\(s\) behind the newest commit of master, the row is the 3 newest$/gm).length, 4);
  assert.match(said, /^EQUALITY_PROOF FAIL: the merge check stays on the PC$/m);
  assert.doesNotMatch(said, /EQUALITY_PROOF PASS/);
});

test('the row is the three newest commits: a commit without a report of one machine, a failed run or one difference breaks the proof; an older commit cannot fill the gap', () => {
  const bad = { rows: [row('A.x', 'skip')] };
  for (const [name, list, message] of [
    ['reports for two older commits only', both(1, 2), new RegExp(`^BREAKS THE ROW ${short(4)}: the PC: no report; a merge check without RUN_TESTS_JSON writes none; the second machine: no report$`, 'm')],
    ['a newer commit without any report (the row moved)', both(1, 2, 3), new RegExp(`^BREAKS THE ROW ${short(4)}: the PC: no report`, 'm')],
    ['a difference in the newest', [...both(2, 3), [4, 'win32'], [4, 'darwin', bad]], /^BREAKS THE ROW .*1 difference\(s\), first a\.py: A\.x: ok on win32, skip on darwin/m],
    ['no run of the second machine for one in the row', [...both(2, 4), [3, 'win32']], new RegExp(`^BREAKS THE ROW ${short(3)}: the second machine: no report$`, 'm')],
    ['no run of the PC for one in the row (a merge check that wrote no report)', [...both(2, 4), [3, 'darwin']], new RegExp(`^BREAKS THE ROW ${short(3)}: the PC: no report; a merge check without RUN_TESTS_JSON writes none$`, 'm')],
    ['a report of the PC that does not count (the tree was not clean)', [...both(2, 4), [3, 'darwin'], [3, 'win32', { over: { clean: false } }]], new RegExp(`^BREAKS THE ROW ${short(3)}: the PC: no report \\(1 report\\(s\\) of this commit were not counted\\)`, 'm')],
    ['a failed run there', [...both(2, 3), [4, 'win32'], [4, 'darwin', { over: { exit: 1, verdict: 'RUN_TESTS FAIL (full)' } }]], /^BREAKS THE ROW .*exit 1 \(RUN_TESTS FAIL/m],
    ['a slow run here', [...both(2, 3), [4, 'win32', { over: { exit: 3, verdict: 'RUN_TESTS INCOMPLETE' } }], [4, 'darwin']], /^BREAKS THE ROW .*exit 3/m],
    ['a second run there that differs', [...both(2, 3, 4), [3, 'darwin', bad]], /^BREAKS THE ROW .*difference/m],
    ['a report of the second machine that remote-run.js saved from a Windows machine is not a report of the PC', [...both(2, 4), [3, 'darwin'], [3, 'win32', { over: { remote: true } }]], new RegExp(`^BREAKS THE ROW ${short(3)}: the PC: no report`, 'm')],
  ]) {
    const { code, said } = prove(list);
    assert.strictEqual(code, 1, `${name}: ${said}`);
    assert.match(said, message, name);
    assert.match(said, /^EQUALITY_PROOF FAIL: the merge check stays on the PC$/m);
  }
});

test('review 135 L4: the machines of the row: another Python, system or library set inside the row, a report without them, or a present machine that differs, end the proof', () => {
  const other = { over: { environment: { python: '3.13.0', system: 'System 1 x64', libraries: '40 0123456789abcdef' } } };
  const none = { over: { environment: { python: '', system: 'System 1 x64', libraries: '' } } };
  for (const [name, list, present, message] of [
    ['another Python on the second machine for one commit', [...both(2, 3), [4, 'win32'], [4, 'darwin', other]], undefined, /^MACHINE CHANGED on darwin inside the row \(2 states\)/m],
    ['another Python on the PC for one commit', [...both(2, 3), [4, 'darwin'], [4, 'win32', other]], undefined, /^MACHINE CHANGED on win32 inside the row \(2 states\)/m],
    ['a report that does not say where it ran', [...both(2, 3), [4, 'win32'], [4, 'darwin', none]], undefined, /^BREAKS THE ROW .*the report does not say on which node, Python, system and libraries it ran/m],
    ['this machine is not the one of the reports any more', both(2, 3, 4), () => MACHINE.replace('3.12.1', '3.12.9'), new RegExp(`^MACHINE CHANGED on ${process.platform}: this machine is now node v22, python 3\\.12\\.9`, 'm')],
    ['this machine cannot be read', both(2, 3, 4), () => '', new RegExp(`^MACHINE CHANGED on ${process.platform}: this machine is now not readable`, 'm')],
  ]) {
    if (/this machine/.test(name) && !['win32', 'darwin'].includes(process.platform)) continue;   // the made-up reports come from these two
    const { code, said } = prove(list, present);
    assert.strictEqual(code, 1, `${name}: ${said}`);
    assert.match(said, message, name);
    assert.match(said, /^EQUALITY_PROOF FAIL: the merge check stays on the PC$/m);
  }
});

test('reports that prove nothing are named and not counted: other tiers, a tree that was not clean, a branch, a broken file', () => {
  const dir = folderOf([...both(2, 3, 4), [3, 'win32', { over: { tier: 'changed' } }], [3, 'win32', { over: { filter: 'a' } }], [3, 'win32', { over: { clean: false } }], [3, 'win32', { over: { layout: 'worktree' } }], ['side', 'win32']]);
  fs.writeFileSync(path.join(dir, 'broken.json'), '{');
  const { code, said } = quietly(() => results.main(['--proof', dir, '--repo', REPO], { present: () => MACHINE }));
  assert.strictEqual(code, 0, said);
  assert.strictEqual(said.match(/^NOT COUNTED /gm).length, 6, said);
  assert.match(said, /full tier, not in a main folder$/m);
  assert.match(said, /is not on the line of master/);
});

test('command line: 0 equal, 1 different, 2 not comparable or wrong use; the skip list comes from the commit in git', () => {
  const at = (name, r) => { const f = path.join(SCRATCH, name); fs.writeFileSync(f, JSON.stringify(r)); return f; };
  const [a, b, c] = [at('a.json', pc([file('w.py', [row('W.test_paths')])], { commit: commits[4] })), at('b.json', mac([file('w.py', [row('W.test_paths', 'platform-skip')])], { commit: commits[4] })), at('c.json', mac([file('w.py', [row('W.test_paths', 'fail')])], { commit: commits[4] }))];
  const run = (...args) => quietly(() => results.main([...args, '--repo', REPO]));
  const same = run(a, b);
  assert.deepStrictEqual([same.code, /^NAMED SKIP w\.py :: W\.test_paths on darwin$/m.test(same.said), /^RESULTS EQUAL /m.test(same.said)], [0, true, true], same.said);
  const other = run(a, c);
  assert.deepStrictEqual([other.code, /^RESULTS DIFFERENT: 1 difference/m.test(other.said)], [1, true], other.said);
  assert.strictEqual(run(a).code, 2);
  assert.strictEqual(run(a, b, c).code, 2);
  assert.strictEqual(run(at('d.json', pc([])), at('e.json', mac([]))).code, 2, 'a commit that git does not know has no skip list');
  assert.strictEqual(run('--proof', SCRATCH, '--base', 'no-such-branch').code, 2);
});

setUpRepo();
let failed = 0;
for (const [name, fn] of tests) {
  try { fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
}
console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
process.exit(failed ? 1 : 0);
