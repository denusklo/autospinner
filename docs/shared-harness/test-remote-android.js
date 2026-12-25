/*
Status: COMPLETE
Purpose: Tests of remote-android.js (work orders 146 and 151, issues #124 and #128). The main point: only a whole result of THIS run of THIS commit is a PASS. Everything else is FAIL or
         INCOMPLETE. The second point: a run never takes the second machine away from the owner who plays through it (the sign, the bound of connections, the limit).
         The verdict is tested with made-up results. The whole way of a commit is tested with a stand-in for ssh, which runs the command in a folder of this machine that plays the
         home folder there, and with a stand-in for the Gradle wrapper in the commit. The number of TCP connections comes from a file (a stand-in for sysctl). No network, no Gradle, no phone.
         One test cannot run on Windows and prints `SKIP name :: reason` there: that the agent ends the Gradle processes after a lost connection (it reads `ps`).
Usage: node docs/shared-harness/test-remote-android.js [TEXT]      TEXT: only the tests with this text in their name
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const vm = require('vm');
const zlib = require('zlib');
const { spawn, spawnSync } = require('child_process');
const remote = require('./remote-android.js');
const runner = require('./run-tests.js');
const { androidStep } = require('./harness-check.js');

const ROOT = path.resolve(__dirname, '..', '..');
const WINDOWS = process.platform === 'win32';
const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'remote-android-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const tests = [];
/** `skip`: why the test cannot run on this machine ('' when it can). */
const test = (name, fn, skip = '') => tests.push([name, fn, skip]);
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const lastLine = out => out.trim().split(/\r?\n/).pop();

// ---- the verdict -----------------------------------------------------------------------------------------------------------------
const COMMIT = 'a'.repeat(40);
const LIVE = 'p.LiveTest :: plays';
const PLAN = ['p.ATest :: one', 'p.ATest :: two', LIVE];
const PERMITTED = new Map([[LIVE, 'it needs a service that does not run here']]);
const STARTED = Date.parse('2026-12-25T10:00:00.000Z');
/** A result file of Gradle: suite('p.ATest', {one: '', two: '<skipped/>'}). */
function suite(name, cases, { count = Object.keys(cases).length, at = '2026-12-25T10:00:05.123Z' } = {}) {
  const rows = Object.entries(cases).map(([test, body]) => `  <testcase name="${test}" classname="${name}" time="0.5"${body ? `>\n    ${body}\n  </testcase>` : '/>'}`);
  return `<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="${name}" tests="${count}" skipped="0" failures="0" errors="0" timestamp="${at}" time="1.0">\n  <properties/>\n${rows.join('\n')}\n  <system-out><![CDATA[]]></system-out>\n</testsuite>\n`;
}
const FAILURE = '<failure message="java.lang.AssertionError: expected:&lt;1&gt; but was:&lt;2&gt;" type="java.lang.AssertionError">trace</failure>';
const live = suite('p.LiveTest', { plays: '<skipped/>' });
const good = (change = {}) => ({ exit: 0, folder: 'runs/x', commit: COMMIT, dirty: [], jdk: '17.0.12', own: [], started: STARTED, seconds: 44, load: [], apk: null, xml: { 'app/a.xml': suite('p.ATest', { one: '', two: '' }), 'app/l.xml': live }, ...change });
const judge = (answer, { build = false, plan = PLAN, output = '', skips = PERMITTED, uncommitted = 0 } = {}) => remote.judge({ commit: COMMIT, build, plan, skips, uncommitted }, answer, output);
const wrong = (task, last) => `> Task ${task} FAILED\n\nFAILURE: Build failed with an exception.\n\n* What went wrong:\nExecution failed for task '${task}'.\n> A worker had a problem\n   > ${last}\n\n* Try:\n> Run with --scan\n`;

test('PASS: every planned test has its result; the line names the second machine, the count and that this is no merge check', () => {
  const { code, line, tests: rows } = judge(good());
  assert.strictEqual(code, 0);
  assert.strictEqual(line, 'REMOTE_ANDROID PASS (tests, second machine) of aaaaaaaaaaaa: 2 of 3 planned tests passed, 1 skipped, each on the list of permitted skips, 44 s. An early check, NOT the merge check');
  assert.deepStrictEqual(rows.map(t => [t.key, t.status, t.seconds]), [['p.ATest :: one', 'passed', 0.5], ['p.ATest :: two', 'passed', 0.5], [LIVE, 'skipped', 0.5]]);
  assert.match(judge(good({ apk: { bytes: 5, sha256: 'x' } }), { build: true }).line, /^REMOTE_ANDROID PASS \(tests and debug APK, second machine\)/);
  assert.match(judge(good({ xml: { a: good().xml['app/a.xml'] } }), { plan: PLAN.slice(0, 2), skips: new Map(), uncommitted: 3 }).line, / of aaaaaaaaaaaa \(3 uncommitted file\(s\) NOT in it\): 2 of 2 planned tests passed, 0 skipped, 44 s\. /);
});

test('the list excuses one thing: a skip of the test with this whole name. Not another test of the same class, not a longer name, not a failure, not a lost result', () => {
  const xml = (name, cases) => good({ xml: { ...good().xml, 'app/l.xml': suite(name, cases) } });
  for (const [name, cases, plan, words] of [
    ['p.LiveTest', { plays: '<skipped/>', new: '<skipped/>' }, [...PLAN, 'p.LiveTest :: new'], /: 1 tests were skipped there and are NOT on the list of permitted skips \(docs\/shared-harness\/android-skips\.json\): p\.LiveTest :: new\. Planned: 4 tests/],
    ['p.LiveTest2', { plays: '<skipped/>' }, ['p.ATest :: one', 'p.ATest :: two', 'p.LiveTest2 :: plays'], /NOT on the list .*: p\.LiveTest2 :: plays\./],
    ['p.LiveTest', { 'plays again': '<skipped/>' }, ['p.ATest :: one', 'p.ATest :: two', 'p.LiveTest :: plays again'], /NOT on the list .*: p\.LiveTest :: plays again\./],
  ]) {
    const { code, line } = judge(xml(name, cases), { plan });
    assert.strictEqual(code, 3, line);
    assert.match(line, words);
  }
  assert.match(judge(good(), { skips: new Map() }).line, /^REMOTE_ANDROID INCOMPLETE .*: 1 tests were skipped there and are NOT on the list .*: p\.LiveTest :: plays\./);
  assert.match(judge(xml('p.LiveTest', { plays: FAILURE })).line, /^REMOTE_ANDROID FAIL .*: 1 of 3 planned tests failed: p\.LiveTest :: plays$/);
  assert.match(judge(good({ xml: { a: good().xml['app/a.xml'] } })).line, /^REMOTE_ANDROID INCOMPLETE .*: 1 planned tests have no result: p\.LiveTest :: plays\./);
  assert.match(judge(good({ xml: { a: suite('p.ATest', { one: '', two: FAILURE }), l: suite('p.LiveTest', { plays: '<skipped/>', new: '<skipped/>' }) }, exit: 1 }), { plan: [...PLAN, 'p.LiveTest :: new'] }).line, /FAIL .*: p\.ATest :: two; and not complete: 1 tests were skipped there and are NOT on the list .*: p\.LiveTest :: new$/);
});

test('never PASS: each gap of a result is INCOMPLETE and has its own words, also when Gradle said "successful" (exit 0)', () => {
  const a = cases => ({ xml: { 'app/a.xml': suite('p.ATest', cases), 'app/l.xml': live } });
  const cases = [
    [{ problem: 'the connection ended before the result came (ssh: exit 255)' }, /: the connection ended before the result came \(ssh: exit 255\)\. Planned: 3 tests\. Not a pass and not a failure$/],
    [good({ commit: 'b'.repeat(40) }), /at another commit \(b{40}\)/],
    [good({ commit: undefined }), /at another commit \(none\)/],
    [good({ dirty: ['?? left.txt'] }), /has changes, so it is not the commit \(\?\? left\.txt\); it stays there for a look \(runs\/x /],
    [good({ dirty: undefined }), /has changes, so it is not the commit \(git gave no answer\)/],
    [good(a({ one: '' })), /: 1 planned tests have no result: p\.ATest :: two\. Planned: 3 tests/],
    [good({ xml: {} }), /: 3 planned tests have no result: .*; no test passed/],
    [good({ xml: undefined }), /: 3 planned tests have no result/],
    [good(a({ one: '', two: '', three: '' })), /1 results are for tests that this side does not find in the commit, or are there two times: p\.ATest :: three/],
    [good({ xml: { ...good().xml, 'recorder/a.xml': suite('p.ATest', { one: '' }) } }), /or are there two times: p\.ATest :: one/],
    [good(a({ one: '', two: '<skipped/>' })), /1 tests were skipped there and are NOT on the list of permitted skips \(.*\): p\.ATest :: two/],
    [good({ xml: { 'app/a.xml': suite('p.ATest', { one: '', two: '' }, { count: 3 }), 'app/l.xml': live } }), /the result file app\/a\.xml is not whole/],
    [good({ xml: { 'app/a.xml': good().xml['app/a.xml'].slice(0, -20), 'app/l.xml': live } }), /the result file app\/a\.xml is not whole/],
    [good({ xml: { 'app/a.xml': suite('p.ATest', { one: '', two: '' }, { at: '2026-12-25T09:59:59.999Z' }), 'app/l.xml': live } }), /the result file app\/a\.xml is not of this run/],
    [good({ xml: { 'app/a.xml': suite('p.ATest', { one: '', two: '' }, { at: 'soon' }), 'app/l.xml': live } }), /is not of this run/],
    [good({ started: undefined }), /is not of this run/],
    [good({ jdk: '21.0.1' }), /the JDK there is 21\.0\.1, android\/README\.md says 17/],
    [good({ jdk: '' }), /the JDK there is not known/],
    [good({ own: ['init.d'] }), /Gradle there has settings of its own that the PC does not have \(init\.d\)/],
    [good({ own: undefined }), /Gradle there has settings of its own that the PC does not have \(not known\)/],
    [good({ exit: null }), /Gradle ended with a signal \(no reason in its output\), 2 of 3 planned tests passed/],
    [good({ exit: undefined }), /Gradle ended with a signal/],
    [good({ exit: 1 }), /Gradle ended with exit 1 \(no reason in its output\)/],
  ];
  for (const [answer, words] of cases) {
    const { code, line } = judge(answer);
    assert.strictEqual(code, 3, line);
    assert.match(line, /^REMOTE_ANDROID INCOMPLETE \(tests, second machine\) of aaaaaaaaaaaa: /);
    assert.match(line, words);
  }
  const gap = judge(good(a({ one: '', three: '', four: '' })));
  assert.deepStrictEqual([gap.lacking, gap.other], [['p.ATest :: two'], ['p.ATest :: three', 'p.ATest :: four']], 'all names, not only the three of the line');
  assert.deepStrictEqual(judge({ problem: 'x' }).lacking, PLAN);
  assert.match(judge(good(), { plan: [LIVE] }).line, /INCOMPLETE.*does not find in the commit/);
  assert.match(judge(good({ xml: { l: live } }), { plan: [LIVE] }).line, /INCOMPLETE.*: no test passed\./, 'as in harness-check.js: a run without a test is no pass');
  for (const apk of [null, undefined, { bytes: 0 }]) assert.match(judge(good({ apk }), { build: true }).line, /INCOMPLETE \(tests and debug APK, second machine\).*there is no debug APK/);
});

test('a failed test is FAIL, whatever Gradle said; not on another commit or in a changed tree', () => {
  const xml = { 'app/a.xml': suite('p.ATest', { one: '', two: FAILURE }), 'app/l.xml': live };
  assert.strictEqual(judge(good({ xml: { ...xml, 'app/a.xml': xml['app/a.xml'].replace(/failure/g, 'error') } })).code, 1, 'the other word of JUnit for it');
  for (const exit of [1, 0]) {
    const { code, line, tests: rows } = judge(good({ xml, exit }));
    assert.deepStrictEqual([code, line], [1, 'REMOTE_ANDROID FAIL (tests, second machine) of aaaaaaaaaaaa: 1 of 3 planned tests failed: p.ATest :: two']);
    assert.strictEqual(rows[1].message, 'java.lang.AssertionError: expected:<1> but was:<2>');
  }
  assert.match(judge(good({ xml: { a: xml['app/a.xml'] }, exit: 1 })).line, /FAIL .*: p\.ATest :: two; and not complete: 1 planned tests have no result/);
  // work order 151: a check that failed because of a loop can stand in front of the text of the loop
  const loop = 'A loop: more than 60 connections to the fake service in one test.';
  const hidden = xml['app/a.xml'].replace('trace', `java.lang.AssertionError: x\n\tat p.ATest.two(ATest.kt:8)\n\tSuppressed: java.lang.AssertionError: ${loop}\n\t\tat p.FakeService.close(FakeService.kt:5)\n`);
  assert.strictEqual(judge(good({ xml: { ...xml, 'app/a.xml': hidden } })).tests[1].message, `${loop} (java.lang.AssertionError: expected:<1> but was:<2>)`);
  assert.match(fs.readFileSync(path.join(ROOT, 'android/app/src/test/kotlin/dev/autospinner/client/net/FakeService.kt'), 'utf8'), /AssertionError\("A loop: more than /);
  assert.strictEqual(judge(good({ xml, exit: 1, commit: 'b'.repeat(40) })).code, 3);
  assert.strictEqual(judge(good({ xml, exit: 1, dirty: [' M x'] })).code, 3);
});

test('a commit that does not build is FAIL with the task; an ended test process, a missing library and an error without a task are INCOMPLETE', () => {
  const none = good({ exit: 1, xml: {} });
  const compile = judge(none, { output: wrong(':app:compileDebugKotlin', 'Compilation error. See log for more details') });
  assert.deepStrictEqual([compile.code, compile.line], [1, 'REMOTE_ANDROID FAIL (tests, second machine) of aaaaaaaaaaaa: Gradle ended with exit 1 in :app:compileDebugKotlin (Compilation error. See log for more details), 0 of 3 planned tests passed']);
  assert.strictEqual(judge(good({ exit: 1 }), { build: true, output: wrong(':app:minifyDebugWithR8', 'Compilation failed to complete') }).code, 1, 'all tests passed, but there is no APK');
  const no = [
    [wrong(':app:testDebugUnitTest', "Process 'Gradle Test Executor 1' finished with non-zero exit value 137"), /exit 1 in :app:testDebugUnitTest \(Process 'Gradle Test Executor 1' finished/],
    [wrong(':app:compileDebugUnitTestKotlin', 'No cached version of junit:junit:4.13.1 available for offline mode.'), /\(No cached version of junit:junit:4\.13\.1 available for offline mode\.\)/],
    ['* What went wrong:\nA problem occurred configuring root project.\n> Could not start\n\n', /exit 1 \(Could not start\)/],
  ];
  for (const [output, words] of no) { const { code, line } = judge(none, { output }); assert.strictEqual(code, 3, line); assert.match(line, words); }
  assert.strictEqual(judge(good({ exit: null, xml: {} }), { output: wrong(':app:compileDebugKotlin', 'x') }).code, 3, 'a signal ended Gradle');
});

const DUMP = ['2026-12-25 21:21:57', 'Full thread dump OpenJDK 64-Bit Server VM (17.0.21 mixed mode, sharing):', '', '"Test worker" #1 prio=5 waiting on condition', '   java.lang.Thread.State: WAITING (parking)',
  '\tat java.util.concurrent.FutureTask.get(java.base@17.0.21/FutureTask.java:203)', '\tat org.junit.runners.ParentRunner.run(ParentRunner.java:413)', '', '"Time-limited test" #7 daemon prio=5 runnable',
  '\tat p.Bridge.post$default(Bridge.kt:160)', '\tat p.ATest.two$lambda$1(ATest.kt:9)', '\tat p.ATest.two(ATest.kt:8)', '\tat java.lang.Thread.run(java.base@17.0.21/Thread.java:840)', '', '"bridge" #8 daemon',
  '\tat p.FakeService.serve(FakeService.kt:124)', '', 'JNI global refs: 15, weak refs: 0', '', 'Heap', ' garbage-first heap   total 264192K', ''].join('\n');
test('a thread dump of the test process: the planned test on a stack and the lines of its thread; no name is made up', () => {
  const { tests: ran, stack } = remote.testsInDump(DUMP, PLAN);
  assert.deepStrictEqual(ran, ['p.ATest :: two']);
  assert.deepStrictEqual([stack[0], stack.length], ['"Time-limited test" #7 daemon prio=5 runnable', 5]);
  const odd = 'a (b) - c, "d"';
  assert.deepStrictEqual(remote.testsInDump(DUMP.replace('p.ATest.two(ATest', `p.q.CTest$Inner.${odd}(ATest`), [...PLAN, `p.q.CTest$Inner :: ${odd}`]).tests, [`p.q.CTest$Inner :: ${odd}`]);
  assert.deepStrictEqual(remote.testsInDump(`${DUMP}\n"worker" #9\n\tat p.LiveTest.plays(LiveTest.kt:4)\n`, PLAN).tests, ['p.ATest :: two', LIVE], 'a thread of an earlier test can still be there: both');
  for (const text of ['', DUMP.replace('ATest.two(', 'ATest.twofold('), DUMP.replace(/\tat /g, '\t- '), DUMP.replace('p.ATest.two(', 'x.p.ATest.two(')]) assert.deepStrictEqual(remote.testsInDump(text, PLAN), { tests: [], stack: [] }, text);
});

test('a run that ended before its time: INCOMPLETE with the reason, and with the test that ran only when the test process was asked and said it', () => {
  const zip = text => zlib.gzipSync(text).toString('base64');
  const data = { why: '3104 TCP connections on that machine, the bound is 3000', ask: true, asked: 1, seconds: 31.4, tcp: { start: 44, most: 3104 }, gz: zip(DUMP) };
  const { code, line } = judge(remote.endedThere(data, PLAN));
  assert.deepStrictEqual([code, line], [3, 'REMOTE_ANDROID INCOMPLETE (tests, second machine) of aaaaaaaaaaaa: the second machine ended the run after 31 s: 3104 TCP connections on that machine, the bound is 3000; the test that ran: p.ATest :: two. Planned: 3 tests. Not a pass and not a failure']);
  assert.deepStrictEqual(remote.endedThere(data, PLAN).ended, { why: data.why, seconds: 31.4, tcp: data.tcp, tests: ['p.ATest :: two'], stack: remote.testsInDump(DUMP, PLAN).stack });
  for (const [change, words] of [[{ gz: zip('') }, /; the test that ran is not known$/], [{ gz: 'no gzip' }, /; the test that ran is not known$/], [{ gz: undefined, asked: null }, /; the test that ran is not known$/], [{ gz: zip(''), asked: 0 }, /; no test ran at that time$/], [{ ask: false }, /the bound is 3000$/]])
    assert.match(remote.endedThere({ ...data, ...change }, PLAN).problem, words);
});

test('what --owner-plays says: exit 0 only for the state that was asked for, and with the sign only for a machine without a test run', () => {
  const says = (asked, change = {}) => { const { code, line } = remote.judgeSign(asked, { sign: { since: '2026-12-25 21:00:00', run: '', tiers: 0, connections: 45, ...change } }); return [code, line]; };
  assert.deepStrictEqual(says('on'), [0, 'OWNER_PLAYS ON since 2026-12-25 21:00:00: no test run is there, and no Android test run starts. 45 TCP connections']);
  assert.deepStrictEqual(says('off', { since: '', tiers: 1 }), [0, 'OWNER_PLAYS OFF: test runs can start there. There now: 1 test tier(s) of run-tests.js, 45 TCP connections']);
  assert.deepStrictEqual([says('status')[0], says('status', { since: '' })[0]], [0, 0]);
  assert.deepStrictEqual([says('on', { since: '' })[0], says('off')[0]], [3, 3], 'the other state than the one that was asked for');
  for (const asked of ['on', 'status']) for (const [change, words] of [[{ run: 'process 7' }, /There now: an Android run \(process 7\), 45/], [{ tiers: 2 }, /There now: 2 test tier\(s\)/], [{ tiers: null }, /There now: an unknown number of test tiers/]]) {
    const [code, line] = says(asked, change);
    assert.strictEqual(code, 3, line);
    assert.match(line, /^OWNER_PLAYS ON since 2026-12-25 21:00:00, but NOT FREE\. /);
    assert.match(line, words);
  }
  assert.deepStrictEqual(remote.judgeSign('on', { problem: 'the connection ended' }), { code: 3, line: 'OWNER_PLAYS NOT KNOWN: the connection ended' });
});

test('the names in a result file are read as text, and what a test printed is not read as a result', () => {
  const xml = suite('p.ATest', { 'a &lt;b&gt; &amp; &quot;c&quot; &#28779;': '', 'x > y': '' }).replace('<![CDATA[]]>', '<![CDATA[<testcase name="three" classname="p.ATest" time="0"/></testsuite>]]>');
  assert.deepStrictEqual(remote.readResults({ f: xml }, STARTED).map(t => t.key), ['p.ATest :: a <b> & "c" \u706b', 'p.ATest :: x > y']);
});

// ---- the planned tests -----------------------------------------------------------------------------------------------------------
test('the planned tests of a Kotlin file: names in backticks, classes in classes, texts with code in them; comments do not count', () => {
  const source = [
    'package a.b', 'import org.junit.Test', '/* @Test fun old() {} */', 'internal object Glass { val x = "{" }', 'class First(private val f: () -> Int = { 1 }) {', '    // @Test fun off() {}',
    '    @Test', '    fun `one, "two" - it\'s {odd}`() { val c = \'"\'; val s = "}" }', '    @Test(timeout = 5) @Suppress("x") fun plain() = go("@Test fun no() {")', '    fun helper() {}',
    '    @org.junit.Test fun <T> third() { val t = "a [${list.joinToString(",") { "\\"$it\\"" }}] {" }', '    class Inner {', '        @Test fun deep() { val raw = """ { "a": "${x("}")}" """" }', '    }', '    @Test fun last() { X::class }', '}', 'class Second { @Test fun only() {} }',
  ].join('\r\n');
  assert.deepStrictEqual(remote.testsOf(source, 'F.kt'), ['a.b.First :: one, "two" - it\'s {odd}', 'a.b.First :: plain', 'a.b.First :: third', 'a.b.First$Inner :: deep', 'a.b.First :: last', 'a.b.Second :: only']);
  assert.deepStrictEqual(remote.testsOf('package a\nimport org.junit.Assert.assertEquals\nclass Rig { fun x() {} }', 'Rig.kt'), []);
});

test('a test that cannot be named is refused: the number of planned tests is never a guess', () => {
  const head = 'package a\nimport org.junit.Test\n';
  for (const body of ['@Test fun free() {}', 'class A { @Test fun x() {} } @Test fun free() {}', 'class A { @Test }', 'class A { @Test @Test fun x() {} }', 'class A { @Test fun x() { }', 'class A { @Test public void x() {} }', 'class A { fun x() {} }'])
    assert.throws(() => remote.testsOf(head + body, 'A.kt'), error => error instanceof remote.Refused && /the tests of A\.kt cannot be counted here/.test(error.message), body);
  assert.throws(() => remote.testsOf('class A { @Test fun x() {} }', 'A.kt'), /cannot be counted/, 'no package');
  const one = 'package a\nclass A { @Test fun x() {} }';
  assert.deepStrictEqual(remote.planOf({ 'app/A.kt': one, 'app/Rig.kt': 'package a\nclass Rig' }), ['a.A :: x']);
  assert.throws(() => remote.planOf({ 'app/A.kt': one, 'recorder/A.kt': one }), /two tests of the commit have the same name: a\.A :: x/);
  assert.throws(() => remote.planOf({}), /the commit has no Android test/);
});

test('the list of permitted skips: a test and a reason for each; an entry that is not whole, is there two times or has no test in the commit is refused', () => {
  const read = skips => remote.readSkips(JSON.stringify({ skips }), PLAN, 'of X', 'Do Y');
  const why = 'it needs a service that does not run here';
  assert.deepStrictEqual([...read([{ test: LIVE, reason: why }])], [[LIVE, why]]);
  assert.deepStrictEqual([...read([])], []);
  assert.throws(() => read([{ test: LIVE, reason: why }, { test: 'p.LiveTest :: gone', reason: why }, { test: 'p.LiveTest', reason: why }]),
    error => error instanceof remote.Refused && error.message === 'the list of permitted skips of X (docs/shared-harness/android-skips.json): 2 of its entries have no test in the commit: p.LiveTest :: gone, p.LiveTest. Do Y');
  for (const [skips, words] of [[[{ test: LIVE }], /a "reason" of 20 characters/], [[{ test: LIVE, reason: 'flaky' }], /a "reason" of 20 characters/], [[{ reason: why }], /needs a "test"/], [[null], /needs a "test"/], [[LIVE], /needs a "test"/],
    [[{ test: LIVE, reason: why }, { test: LIVE, reason: why }], /p\.LiveTest :: plays is there two times/], [undefined, /no list "skips"/], [{ [LIVE]: why }, /no list "skips"/]]) assert.throws(() => read(skips), words, JSON.stringify(skips));
  for (const text of ['', 'null', '{"skips": [']) assert.throws(() => remote.readSkips(text, PLAN, 'of X', ''), remote.Refused, text);
});

test('the real test sources and the real list of this commit: every @Test has a name, and every permitted skip is one of them', () => {
  const plan = remote.plannedTests('HEAD');
  // the first folder is there by its whole name, so that `run-tests.js --changed` runs this file for a change of the Kotlin tests
  const lines = spawnSync('git', ['-C', ROOT, 'grep', '-hE', '@(org[.]junit[.])?Test([^[:alnum:]_]|$)', 'HEAD', '--', 'android/app/src/test/kotlin', 'android/*/src/test*'], { encoding: 'utf8' }).stdout.split('\n');
  const code = lines.map(line => line.replace(/"(\\.|[^"\\])*"|\/\/.*/g, '')).filter(line => !/^\s*\/?\*/.test(line)).join('\n');   // without texts and comments; more than one @Test can be in a line
  assert.strictEqual(plan.length, code.match(/@(org\.junit\.)?Test\b/g).length);
  assert.strictEqual(remote.permittedSkips('HEAD', plan).list, 'of the commit');
});

test('a change of the Kotlin tests or of the list selects this file in `run-tests.js --changed`', () => {
  const me = 'docs/shared-harness/test-remote-android.js';
  for (const changed of ['android/app/src/test/kotlin/dev/autospinner/client/net/JsonTest.kt', remote.SKIPS]) assert.deepStrictEqual(runner.selectChanged(ROOT, [me], [changed]).selected.map(s => s.file), [me], changed);
});

// ---- the parts -------------------------------------------------------------------------------------------------------------------
const KNOWN_GRADLE = path.join('wrapper', 'dists', 'gradle-8.13-bin', '5xuhj0ry160q40clulazy9h7d', 'gradle-8.13-bin.zip.ok');   // what the real wrapper made on the second machine
/** The wrapper settings of this repository, with the address of that version. */
const wrapperSettings = () => fs.readFileSync(path.join(ROOT, 'android', 'gradle', 'wrapper', 'gradle-wrapper.properties'), 'utf8').replace(/gradle-[\d.]+-bin/, 'gradle-8.13-bin');
test('the wrapper gets the options and tasks of harness-check.js --android, and the JDK is the one of android/README.md', () => {
  const step = androidStep({ JAVA_HOME: 'jdk' })[2];
  assert.deepStrictEqual(remote.gradleArgs(true), step.slice(step.indexOf('org.gradle.wrapper.GradleWrapperMain') + 1));
  assert.deepStrictEqual(remote.gradleArgs(false), remote.gradleArgs(true).filter(word => word !== 'assembleDebug'));
  assert.match(fs.readFileSync(path.join(ROOT, 'android', 'README.md'), 'utf8'), /^\| JDK \| 17 \|/m);
});

test('the Gradle version of the commit must be there: another version, another address, a download that did not end and other places are not', () => {
  const [tree, store, known] = [path.join(SCRATCH, 'tree'), path.join(SCRATCH, 'store'), wrapperSettings()];
  const missing = text => { write(path.join(tree, 'android', 'gradle', 'wrapper', 'gradle-wrapper.properties'), text); return remote.gradleMissing(tree, store); };
  assert.strictEqual(remote.gradleMissing(tree, store), 'no address of a version', 'a commit without the settings of the wrapper');
  write(path.join(store, KNOWN_GRADLE.replace(/ok$/, 'part')), '');
  assert.strictEqual(missing(known), 'gradle-8.13-bin.zip');
  write(path.join(store, KNOWN_GRADLE), '');
  for (const text of [known, known.replace(/\r?\n/g, '\n'), known.replace(/\r?\n/g, '\r\n')]) assert.strictEqual(missing(text), '');
  for (const [from, to] of [['gradle-8.13-bin', 'gradle-8.14-bin'], ['services.gradle.org', 'example.com'], ['distributionPath=wrapper/dists', 'distributionPath=other'], ['distributionBase=GRADLE_USER_HOME', 'distributionBase=PROJECT'], ['zipStoreBase=GRADLE_USER_HOME', ''], ['zipStorePath=wrapper/dists', 'zipStorePath=other'], ['distributionUrl=', 'distributionUrl =']]) {
    assert.ok(known.includes(from), from);
    assert.notStrictEqual(missing(known.replace(from, to)), '', to);
  }
  assert.strictEqual(missing(`${known}\ndistributionUrl=https\\://services.gradle.org/distributions/gradle-9.0-bin.zip\n`), 'gradle-9.0-bin.zip', 'the last line counts, as for the wrapper');
});

test('the processes that end with a run: the child and all its descendants, no other process', () => {
  const table = [[1, 0], [10, 1], [11, 10], [12, 11], [13, 11], [20, 1], [21, 20]].map(([pid, ppid]) => ({ pid, ppid, start: 's', command: 'c' }));
  assert.deepStrictEqual(remote.familyOf(10, table).map(p => p.pid), [10, 11, 12, 13]);
  assert.deepStrictEqual(remote.familyOf(99, table), []);
});

test('one lock: a second call is told who has it, and the lock of a process that has ended is taken', () => {
  const file = path.join(SCRATCH, 'lock');
  assert.strictEqual(remote.takeLock(file), '');
  assert.strictEqual(remote.takeLock(file), `process ${process.pid} holds the lock`);
  const ended = spawnSync(process.execPath, ['-e', '']).pid;
  fs.writeFileSync(file, String(ended));
  assert.strictEqual(remote.takeLock(file), '');
  assert.strictEqual(fs.readFileSync(file, 'utf8'), String(process.pid));
});

test('wrong settings and arguments are refused', () => {
  const file = path.join(SCRATCH, 'settings-x.json');
  for (const [data, words] of [['', /no settings of the second machine/], ['null', /"host" must be/], ['{"host": "-oProxyCommand=x"}', /"host" must be/], ['{"host": "a", "android": "../x"}', /"android" must be/], ['{"host": "a", "android": "x; y"}', /"android" must be/], ['{"host": "a", "ssh": []}', /"ssh" must be/]]) {
    fs.writeFileSync(file, data);
    assert.throws(() => remote.readSettings(file), words, data);
  }
  fs.writeFileSync(file, '{"host": "a", "repo": "for/another/program"}');
  assert.deepStrictEqual([remote.readSettings(file).host, remote.readSettings(file).android], ['a', '.autospinner-android']);
  for (const argv of [['--jobs', '3'], ['a', 'b'], ['--wait'], ['--wait', 'x'], ['--config', '--build'], ['--owner-plays'], ['--owner-plays', 'yes'], ['--owner-plays', 'on', 'wo/x'], ['--build', '--owner-plays', 'off'], ['--most', String(remote.MOST + 1)]])
    assert.throws(() => remote.parse(argv), remote.Refused, argv.join(' '));
  const usual = remote.parse([]);
  assert.deepStrictEqual([usual.limitMin, usual.waitMin, usual.most, usual.lookMs, usual.sign], [5, 10, 3000, 50, ''], 'work order 151: the usual limits of a call');
});

test('the program for the second machine goes there whole: below the 8,192 characters at which the ssh of Git cuts a command, without its comments, and it can be read', () => {
  const command = remote.commandThere({ android: `a/${'long/'.repeat(20)}folder` }, { nonce: 'n'.repeat(16), commit: COMMIT, build: true, waitMin: 10, limitMin: 5, silenceSec: 60, lookMs: 50, most: 3000 });
  assert.ok(command.length < 7500, `${command.length} characters: near the refusal at 8,000`);
  const text = zlib.gunzipSync(Buffer.from(/from\("([^"]+)"/.exec(command)[1], 'base64')).toString();
  assert.doesNotThrow(() => new vm.Script(text));
  for (const word of ['/**', '   // ']) assert.ok(!text.includes(word), word);
  assert.ok(text.includes('async function endFamily(child)') && text.includes("process.kill(p.pid, signal)"));
  assert.throws(() => remote.commandThere({ android: Array.from({ length: 700 }, (_, n) => `f${n}`).join('/') }, { nonce: 'n' }), /too long for one command of ssh/);
});

// ---- the whole way ---------------------------------------------------------------------------------------------------------------
/** Git's own bash (the first `bash` on a Windows PATH can be the one of WSL). */
function findBash() {
  if (!WINDOWS) return 'bash';
  for (let dir = spawnSync('git', ['--exec-path'], { encoding: 'utf8' }).stdout.trim(); dir && path.dirname(dir) !== dir; dir = path.dirname(dir)) if (fs.existsSync(path.join(dir, 'bin', 'bash.exe'))) return path.join(dir, 'bin', 'bash.exe');
  return 'bash';
}
const HOME = path.join(SCRATCH, 'home');
const THERE = path.join(HOME, '.autospinner-android');
const HERE = path.join(SCRATCH, 'here');   // the worktree of the program, on the branch wo/t1
const SIDE = path.join(SCRATCH, 'side');   // another worktree of the same repository, on the branch wo/t2
const WATCH = path.join(SCRATCH, 'watch');
const SETTINGS = path.join(SCRATCH, 'settings.json');
const PIDS = path.join(SCRATCH, 'pids');
const PAGE = fs.readFileSync(path.join(__dirname, 'SECOND-MACHINE-ANDROID.md'), 'utf8').replace(/\r\n/g, '\n');
const COUNT = path.join(HOME, 'connections');   // what the stand-in for sysctl says. Without the file: 44
const BLIND = path.join(HOME, 'blind');   // while it is there, sysctl gives no answer
const TABLE = path.join(HOME, 'ps');   // more lines for the stand-in for ps

// `ssh [-o X]... HOST COMMAND`. SSH_MODE: `down` never connects. `cut` ends in the middle of the tests (its pipes close, as when a connection breaks). `deaf` passes no sign of life on.
// `damaged`, `mute` and `stuck` start nothing there: half a result, no answer until the input ends, and a run that starts and never says a word again.
const FAKE_SSH = `
const { spawn } = require('child_process');
const args = process.argv.slice(2);
while (args[0] === '-o') args.splice(0, 2);
const mode = process.env.SSH_MODE;
if (args.shift() !== 'second' || mode === 'down') { console.error('ssh: Connection refused'); process.exit(255); }
const agent = /from\\("([^"]+)"/.exec(args.join(' '));   // the program of the call; the command of git has none
if (agent && ['damaged', 'mute', 'stuck'].includes(mode)) {
  const [, nonce] = /"nonce":"(\\w+)"/.exec(require('zlib').gunzipSync(Buffer.from(agent[1], 'base64')).toString());
  if (mode !== 'mute') console.log('@@REMOTE-ANDROID ' + nonce + (mode === 'stuck' ? ' start {}' : ' result {"gz":"H4sIAAAA"}'));
  if (mode !== 'damaged') process.stdin.on('end', () => process.exit(0)).resume();
} else {
  const child = spawn(${JSON.stringify(findBash())}, ['-c', args.join(' ')], { cwd: ${JSON.stringify(HOME)}, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, HOME: ${JSON.stringify(HOME)} } });
  if (!(agent && mode === 'deaf')) process.stdin.pipe(child.stdin);
  child.stdin.on('error', () => {});
  child.stderr.on('data', chunk => process.stderr.write(chunk));
  child.stdout.on('data', chunk => { process.stdout.write(chunk); if (agent && mode === 'cut' && chunk.includes('IN THE MIDDLE')) process.exit(255); });
  child.on('close', code => process.exit(code === null ? 255 : code));
}
`;
// The stand-in for Gradle in the commit. STUB: what goes wrong; it says "BUILD SUCCESSFUL" also then. `wait` has a child in a session of its own, as Gradle has. `exit1` writes every result
// and ends with exit 1. `gaps` ends with exit 0, but one test is skipped, one has no result and one is unknown. `long` and `over` wait longer. `blind` too, and the number of connections cannot be read.
// `loop` has a child with the name of the test process of Gradle, which answers SIGQUIT with a thread dump, as a JVM. A child of this one lets the number of connections go up. `mute` is a loop
// that does not answer. The last process of `loop`, `mute` and `long` does not end at SIGTERM.
const STUB = `
const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const mode = process.env.STUB;
const root = path.resolve(__dirname, '..');
console.log('STUB ARGS ' + JSON.stringify(process.argv.slice(2)) + ' in ' + root + path.sep + 'android');
// Longer than the test waits, so only the agent can end it in time. On Windows the agent finds no process of the run: there the stand-in ends by itself, some time after the agent has decided
const life = process.platform === 'win32' ? { long: 60000, blind: 8000, loop: 6000, over: 5000 }[mode] || 2000 : 300000;
if (process.platform === 'win32') setInterval(() => { if (fs.existsSync(${JSON.stringify(path.join(THERE, remote.SIGN))})) setTimeout(() => process.exit(0), 1500); }, 200).unref();
if (mode === 'blind') fs.writeFileSync(${JSON.stringify(BLIND)}, '');
if (mode === 'loop' || mode === 'mute') {
  spawn(process.execPath, [path.join(__dirname, 'worker.js'), 'worker.org.gradle.process.internal.worker.GradleWorkerMain'], { stdio: ['ignore', 'inherit', 'inherit'] });
  setTimeout(() => {}, life);
} else if (['wait', 'long', 'over', 'blind'].includes(mode)) {
  const daemon = spawn(process.execPath, ['-e', (mode === 'long' ? 'process.on("SIGTERM", () => {}); ' : '') + 'setTimeout(() => {}, ' + (process.platform === 'win32' ? 2000 : life) + ')'], { detached: true, stdio: 'ignore' });
  fs.writeFileSync(${JSON.stringify(PIDS)}, JSON.stringify([process.pid, daemon.pid]));
  console.log('@@REMOTE-ANDROID 0123456789abcdef result {"gz":"the result of another call"}');
  console.log('IN THE MIDDLE');
  setTimeout(() => {}, life);
} else {
  const results = (part, name, cases) => {
    const folder = path.join(root, 'android', part, 'build', 'test-results', 'testDebugUnitTest');
    const rows = Object.entries(cases).map(([test, body]) => '<testcase name="' + test + '" classname="' + name + '" time="0.1">' + body + '</testcase>');
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(path.join(folder, 'TEST-' + name + '.xml'), '<testsuite name="' + name + '" tests="' + rows.length + '" timestamp="' + new Date().toISOString() + '" hostname="secret-host">' + rows.join('') + '</testsuite>');
  };
  results('app', 'p.ATest', mode === 'gaps' ? { one: '', two: '<skipped/>', more: '' } : { one: '', two: '', rests: '<skipped/>' });
  results('recorder', 'p.BTest', { other: '' });
  if (process.argv.includes('assembleDebug')) { const out = path.join(root, 'android/app/build/outputs/apk/debug'); fs.mkdirSync(out, { recursive: true }); fs.writeFileSync(path.join(out, 'app-debug.apk'), 'apk'); }
  if (mode === 'changed') { fs.writeFileSync(path.join(root, 'left.txt'), 'x'); spawnSync('git', ['-C', root, 'checkout', '--quiet', '--detach', 'HEAD~1']); }
  console.log('BUILD SUCCESSFUL');
  if (mode === 'exit1') process.exitCode = 1;
}
`;
const WORKER = `
const fs = require('fs');
if (process.argv[2] === 'grow') {
  process.on('SIGTERM', () => {});
  let n = 100;
  const grow = setInterval(() => { n += 100; fs.writeFileSync(${JSON.stringify(COUNT)}, n + '\\n'); if (process.platform === 'win32' && n > 6000) clearInterval(grow); }, 20);
} else {
  const child = require('child_process').spawn(process.execPath, [__filename, 'grow'], { stdio: 'ignore' }).on('exit', () => process.exit(0));
  fs.writeFileSync(${JSON.stringify(PIDS)}, JSON.stringify([process.ppid, process.pid, child.pid]));
  if (process.platform !== 'win32') process.on('SIGQUIT', () => { if (process.env.STUB === 'loop') console.log(${JSON.stringify(DUMP)}); });
}
`;
const write = (file, text) => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); };
const git = (dir, ...args) => { const r = spawnSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' }); assert.strictEqual(r.status, 0, `${args.join(' ')}: ${r.stderr}`); return r.stdout.trim(); };
const slashes = file => file.split(path.sep).join('/');

/** The lines of env.sh that stop each older copy of the program while the owner plays, as the page gives them (section 5: a text that a shell writes, so `\\$` is `$`). */
const ownerLines = () => /^# While the owner plays.*\nif .*; fi$/m.exec(PAGE)[0].replace(/\\\$/g, '$');

/** This machine and the folder of the tools there. One pair for all tests below; the first of them makes it. HEAD~2 is a commit from before the list of permitted skips, the list of HEAD~1 is
 *  stale, the one of HEAD is right. Uncommitted: an edited list in HERE (it must never count), two files in SIDE. */
function makeWorld() {
  if (fs.existsSync(HERE)) return;
  const shared = path.join(HERE, 'docs', 'shared-harness');
  for (const name of ['remote-android.js', 'watch-job.js']) write(path.join(shared, name), fs.readFileSync(path.join(__dirname, name)));
  write(path.join(HERE, 'android', 'gradlew'), `exec "${slashes(process.execPath)}" "$(dirname "$0")/stub.js" "$@"\n`);
  write(path.join(HERE, 'android', 'stub.js'), STUB);
  write(path.join(HERE, 'android', 'worker.js'), WORKER);
  write(path.join(HERE, 'android', '.gitignore'), 'build/\n');
  write(path.join(HERE, 'android', 'gradle', 'wrapper', 'gradle-wrapper.properties'), wrapperSettings());
  write(path.join(HERE, 'android', 'app', 'src', 'test', 'kotlin', 'ATest.kt'), 'package p\nimport org.junit.Test\nclass ATest {\n    @Test fun one() {}\n    @Test fun two() {}\n    @Test fun rests() {}\n}\n');
  write(path.join(HERE, 'android', 'recorder', 'src', 'test', 'kotlin', 'BTest.kt'), 'package p\nimport org.junit.Test\nclass BTest { @Test fun other() {} }\n');
  const permit = (...names) => write(path.join(HERE, remote.SKIPS), JSON.stringify({ skips: names.map(name => ({ test: `p.ATest :: ${name}`, reason: 'it needs a service that does not run here' })) }));
  git(HERE, 'init', '-q', '-b', 'wo/t1');
  for (const change of [() => {}, () => permit('rests', 'gone'), () => permit('rests')]) { change(); git(HERE, 'add', '-A'); git(HERE, 'commit', '-q', '--allow-empty', '-m', 'work'); }
  git(HERE, 'worktree', 'add', '-q', '-b', 'wo/t2', SIDE);
  git(SIDE, 'commit', '-q', '--allow-empty', '-m', 'work on the other branch');
  permit('rests', 'two');
  for (const name of ['new-1.txt', 'new-2.txt']) write(path.join(SIDE, name), 'x');
  write(path.join(THERE, 'gradle', KNOWN_GRADLE), '');
  write(path.join(THERE, 'jdk', 'release'), 'JAVA_VERSION="17.0.9"\n');
  write(path.join(THERE, 'env.sh'), `A="${slashes(THERE)}"\nexport JAVA_HOME="$A/jdk" GRADLE_USER_HOME="$A/gradle" PATH="$PWD/bin:$PATH"\nNODE="${slashes(process.execPath)}"\n${ownerLines()}\n`);
  write(path.join(THERE, 'bin', 'sysctl'), '#!/bin/sh\n[ ! -e "$HOME/blind" ] && { cat "$HOME/connections" 2>/dev/null || echo 44; }\n');
  // `ps`: this file itself can run in a test tier, so the tiers of this machine are left out. On Windows there is no usable ps: one line, and no process of the run is in it
  write(path.join(THERE, 'bin', 'ps'), `#!/bin/sh\ncat "$HOME/ps" 2>/dev/null\n${WINDOWS ? 'echo "1 0 Fri Dec 25 21:00:00 2026 /sbin/launchd"' : '/bin/ps "$@" | grep -vE "(run-tests|py-report-ab)[.]js"'}\n`);
  for (const name of ['sysctl', 'ps']) fs.chmodSync(path.join(THERE, 'bin', name), 0o755);
  fs.mkdirSync(path.join(THERE, 'runs'));
  git(THERE, 'init', '-q', '--bare', 'repo.git');
  write(path.join(SCRATCH, 'fake-ssh.js'), FAKE_SSH);
  write(SETTINGS, JSON.stringify({ host: 'second', ssh: [process.execPath, path.join(SCRATCH, 'fake-ssh.js')] }));
}
/** The program of HERE, started in the folder `from`: {out: its output until now, end: a promise of {code, out}}. A look at the machine there every 0.3 s: on Windows each one starts three programs. */
function start(args = [], env = {}, from = HERE) {
  const child = spawn(process.execPath, [path.join(HERE, 'docs', 'shared-harness', 'remote-android.js'), ...args, '--config', SETTINGS, '--beat', '0.3', '--look', WINDOWS ? '300' : '50'], { cwd: from, env: { ...process.env, WATCHDOG_DIR: WATCH, SSH_MODE: '', STUB: '', ...env } });
  const run = { out: '', child };
  for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => { run.out += chunk; });
  run.end = new Promise(resolve => child.on('close', code => resolve({ code, out: run.out })));
  return run;
}
const call = (...args) => start(...args).end;
/** `--owner-plays WHAT`: [exit code, output]. */
const sign = async what => { const { code, out } = await call(['--owner-plays', what]); return [code, out.trim()]; };
/** The agent alone, started there by hand, so without the look of the program on this side: its last answer as {kind, data}, and `out`. The commit must be there. */
const agentSays = change => new Promise(resolve => {
  const asked = { nonce: 'abcdef0123456789', commit: git(HERE, 'rev-parse', 'HEAD'), build: false, waitMin: 0, limitMin: 5, silenceSec: 600, lookMs: 300, most: 500, ...change };
  const child = spawn(findBash(), ['-c', here().commandThere({ android: '.autospinner-android' }, asked)], { cwd: HOME, env: { ...process.env, HOME, STUB: '' }, stdio: ['pipe', 'pipe', 'inherit'] });
  let out = '';
  child.stdout.on('data', chunk => { out += chunk; });
  child.on('close', () => { const [, kind, data] = /^@@REMOTE-ANDROID abcdef0123456789 (\w+) (.*)$/m.exec(out.trim().split(/\r?\n/).filter(line => line.startsWith('@@')).pop() || '') || []; resolve({ kind, data: data && JSON.parse(data), out }); });
});
/** The functions of the program of HERE: its repository is the made-up one. */
const here = () => require(path.join(HERE, 'docs', 'shared-harness', 'remote-android.js'));
const jobOf = name => { try { return JSON.parse(fs.readFileSync(path.join(WATCH, 'jobs', `remote-android-${name}.json`), 'utf8')); } catch (_) { return null; } };
const reportOf = out => JSON.parse(fs.readFileSync(/^REPORT: (.*)$/m.exec(out)[1].trim(), 'utf8'));
const left = () => [...fs.readdirSync(path.join(THERE, 'runs')), ...(fs.existsSync(path.join(THERE, 'lock')) ? ['lock'] : [])];
const alive = pid => { try { process.kill(pid, 0); return true; } catch (error) { return error.code === 'EPERM'; } };
async function until(fn, seconds = 120) { for (const end = Date.now() + seconds * 1000; Date.now() < end && !fn();) await pause(100); return fn(); }

test('a whole call from another worktree than the one of the program: a watched job, the HEAD of the caller without GitHub and without a branch there, the results here, nothing left there', async () => {
  makeWorld();
  const commit = git(SIDE, 'rev-parse', 'HEAD');
  const { code, out } = await call(['--build'], {}, SIDE);
  assert.strictEqual(code, 0, out);
  assert.match(lastLine(out), new RegExp(`^REMOTE_ANDROID PASS \\(tests and debug APK, second machine\\) of ${commit.slice(0, 12)} \\(2 uncommitted file\\(s\\) NOT in it\\): 3 of 4 planned tests passed, 1 skipped, each on the list of permitted skips, \\d+ s\\. An early check, NOT the merge check$`));
  assert.ok(out.split(/\r?\n/).includes(`REMOTE_ANDROID ${commit} (t2) (2 uncommitted file(s) NOT in it): 4 tests planned, 1 of them on the list of permitted skips of the commit; and the debug APK`), out);
  assert.match(out, /^SKIPPED p\.ATest :: rests: it needs a service that does not run here$/m);
  assert.ok(out.includes(`STUB ARGS ${JSON.stringify(remote.gradleArgs(true))}`), out);
  if (!WINDOWS) assert.match(out, / in android$/m, 'the output has paths of the repository, without the folder there');
  assert.strictEqual(git(path.join(THERE, 'repo.git'), 'for-each-ref', '--format=%(refname) %(objectname)'), `refs/remote-android/t2 ${commit}`);
  assert.deepStrictEqual(left(), []);
  const job = jobOf('t2');
  assert.deepStrictEqual([job.status, job.exit, job.last_line === lastLine(out)], ['ended', 0, true]);
  const report = reportOf(out);
  assert.deepStrictEqual([report.code, report.commit, report.apk.bytes, report.asked.plan, report.lacking, report.other], [0, commit, 3, 4, [], []]);
  assert.deepStrictEqual(report.tests.map(t => `${t.status} ${t.key}`), ['passed p.ATest :: one', 'passed p.ATest :: two', 'skipped p.ATest :: rests', 'passed p.BTest :: other']);
  assert.deepStrictEqual(report.tests[0], { key: 'p.ATest :: one', className: 'p.ATest', seconds: 0.1, status: 'passed', message: '' });
  assert.ok(!(JSON.stringify(report) + out).includes('secret-host'), 'the host name in the result files of Gradle stays there');
});

test('the caller: HEAD and the number of uncommitted files are those of the worktree where the call starts, for a named branch those of the worktree that has it', () => {
  makeWorld();
  for (const [from, folder] of [[SIDE, SIDE], [path.join(SIDE, 'android'), SIDE], [HERE, HERE], [os.homedir(), HERE], [ROOT, HERE]]) assert.strictEqual(path.resolve(here().callersFolder(from)), folder, from);
  const [t1, t2] = [HERE, SIDE].map(folder => git(folder, 'rev-parse', 'HEAD'));
  const trial = git(HERE, 'commit-tree', `${t2}^{tree}`, '-p', t2, '-m', 'a trial commit: it can hold the uncommitted files');
  for (const [name, commit, folder, number] of [['wo/t2', t2, HERE, 2], ['refs/heads/wo/t2', t2, HERE, 2], ['wo/t1', t1, SIDE, 1], ['', t1, HERE, 1], [t2, t2, SIDE, 2], [trial, trial, SIDE, 0], [t1, t1, SIDE, 0]])
    assert.strictEqual(here().uncommittedFiles(name, commit, folder), number, `${name || 'HEAD'} from ${path.basename(folder)}`);
  git(HERE, 'worktree', 'add', '-q', '-b', 'wo/t3', path.join(SCRATCH, 'gone'));
  fs.rmSync(path.join(SCRATCH, 'gone'), { recursive: true, force: true });
  assert.strictEqual(here().uncommittedFiles('wo/t3', t1, HERE), 'an unknown number of');
});

/** A call without a result that counts: exit 3 and its reason in the last line. Returns the output and the report. */
async function incomplete(args, env, words, { direct = true, head = true } = {}) {
  const { code, out } = await call([...(direct ? ['--direct'] : []), ...args], env);
  assert.strictEqual(code, 3, out);
  const note = head ? ' \\(1 uncommitted file\\(s\\) NOT in it\\)' : '';   // HEAD of HERE; a commit without a branch has no number
  assert.match(lastLine(out), new RegExp(`^REMOTE_ANDROID INCOMPLETE \\(tests, second machine\\) of [0-9a-f]{12}${note}: .*Planned: 4 tests\\. Not a pass and not a failure$`));
  assert.match(lastLine(out), words);
  assert.doesNotMatch(out, /REMOTE_ANDROID (PASS|FAIL)/);
  return { out, report: reportOf(out) };
}

test('Gradle ends with exit 1 after it wrote every result: INCOMPLETE with exit 3, also as a watched job (the usual call)', async () => {
  makeWorld();
  for (const direct of [true, false]) {
    const { report } = await incomplete([], { STUB: 'exit1' }, /: Gradle ended with exit 1 \(no reason in its output\), 3 of 4 planned tests passed\. /, { direct });
    assert.deepStrictEqual([report.code, report.exit, report.lacking], [3, 1, []]);
  }
  assert.deepStrictEqual([jobOf('t1').status, jobOf('t1').exit], ['ended', 3]);
});

test('a skipped test that is not on the list, one without a result and an unknown one: INCOMPLETE after exit 0, each by its name in the output and in the report', async () => {
  makeWorld();
  const { out, report } = await incomplete([], { STUB: 'gaps' }, /: 1 planned tests have no result: p\.ATest :: rests; 1 results are for tests .*: p\.ATest :: more; 1 tests were skipped there and are NOT on the list of permitted skips \(docs\/shared-harness\/android-skips\.json\): p\.ATest :: two\. /);
  for (const line of ['SKIPPED p.ATest :: two: NOT on the list of permitted skips', 'NO RESULT p.ATest :: rests', 'NOT PLANNED p.ATest :: more']) assert.ok(out.split(/\r?\n/).includes(line), line);
  assert.deepStrictEqual([report.exit, report.lacking, report.other], [0, ['p.ATest :: rests'], ['p.ATest :: more']]);
});

test('the list of the commit counts, for a commit without one the list of HEAD beside the program; a stale entry is refused with its name: exit 2, and no job starts', async () => {
  makeWorld();
  const plan = here().plannedTests('HEAD');
  for (const [commit, list] of [['HEAD', 'of the commit'], ['HEAD~2', 'beside this program (the commit has none)']]) {
    const found = here().permittedSkips(commit, plan);
    assert.deepStrictEqual([found.list, ...found.skips.keys()], [list, 'p.ATest :: rests'], 'the edited list that nobody committed does not count');
  }
  assert.throws(() => here().permittedSkips('HEAD~2', ['p.ATest :: one']), error => error.message === 'the list of permitted skips beside this program (the commit has none) (docs/shared-harness/android-skips.json): 1 of its entries have no test in the commit: p.ATest :: rests. The commit is older than the list: merge master into its branch');
  const { code, out } = await call(['HEAD~1']);
  assert.deepStrictEqual([code, out.trim()], [2, 'REMOTE_ANDROID REFUSED the list of permitted skips of the commit (docs/shared-harness/android-skips.json): 1 of its entries have no test in the commit: p.ATest :: gone. Correct the list']);
  assert.strictEqual(jobOf('HEAD-1'), null);
});

test('a commit with a Gradle version that is not there is refused before the wrapper starts: nothing is downloaded', async () => {
  makeWorld();
  const version = path.join(THERE, 'gradle', KNOWN_GRADLE);
  fs.renameSync(version, `${version}.x`);
  try {
    const { out } = await incomplete([], {}, /: the second machine refused: the Gradle version of the commit \(gradle-8\.13-bin\.zip\) is not installed there, and the wrapper would download it: SECOND-MACHINE-ANDROID\.md, section 6\. /);
    assert.doesNotMatch(out, /STUB ARGS/);
    assert.deepStrictEqual(left(), []);
  } finally { fs.renameSync(`${version}.x`, version); }
});

test('a tree that changed there and another commit there: INCOMPLETE after "BUILD SUCCESSFUL", and the changed tree stays for a look', async () => {
  makeWorld();
  const settings = path.join(THERE, 'gradle', 'gradle.properties');
  write(settings, 'org.gradle.caching=true\n');
  const { report } = await incomplete([], { STUB: 'changed' }, /the tree there was at another commit/);
  fs.unlinkSync(settings);
  assert.deepStrictEqual([report.exit, report.commit, report.dirty, report.own], [0, git(HERE, 'rev-parse', 'HEAD~1'), ['?? left.txt'], ['gradle.properties']]);
  assert.deepStrictEqual(left(), [path.basename(report.folder)]);
  git(path.join(THERE, 'repo.git'), 'worktree', 'remove', '--force', path.join(THERE, report.folder));
});

test('no connection, a damaged result and a call over its limit are INCOMPLETE', async () => {
  makeWorld();
  await incomplete([], { SSH_MODE: 'down' }, /the commit could not be sent \(git push, exit 128/);
  await incomplete([], { SSH_MODE: 'damaged' }, /the result is damaged/);
  await incomplete(['--wait', '0', '--limit', '0.02'], { SSH_MODE: 'mute' }, /no result within 0\.02 minutes/);
  await incomplete(['--limit', '0.02'], { SSH_MODE: 'stuck' }, /no result within 0\.02 minutes/);   // after the start the time of --wait does not count any more
});

const SIGN = path.join(THERE, remote.SIGN);
const refs = () => git(path.join(THERE, 'repo.git'), 'for-each-ref', '--format=%(refname) %(objectname)');
test('the owner plays: the sign is made, seen and removed from this side. While it is there a call sends nothing and starts nothing, and an older copy of the program does not start either', async () => {
  makeWorld();
  assert.deepStrictEqual(await sign('status'), [0, 'OWNER_PLAYS OFF: test runs can start there. 44 TCP connections']);
  const [code, line] = await sign('on');
  assert.strictEqual(code, 0, line);
  assert.match(line, /^OWNER_PLAYS ON since \d{4}-\d\d-\d\d \d\d:\d\d:\d\d: no test run is there, and no Android test run starts\. 44 TCP connections$/);
  fs.writeFileSync(SIGN, '2026-12-25 21:00:00\nby hand\n');
  assert.match((await sign('on'))[1], /^OWNER_PLAYS ON since 2026-12-25 21:00:00: /, 'a second `on` keeps the first time');
  const before = refs();
  const { out } = await incomplete([git(HERE, 'commit-tree', 'HEAD^{tree}', '-p', 'HEAD', '-m', 'a commit that was never there')], {}, /: the second machine refused: the owner plays through this machine since 2026-12-25 21:00:00\. /, { head: false });
  assert.doesNotMatch(out, /started there|STUB ARGS/);
  assert.strictEqual(refs(), before, 'no byte of the commit went there');
  const older = env => spawnSync(findBash(), ['-c', 'cd .autospinner-android && . ./env.sh && echo STARTED'], { cwd: HOME, env: { ...process.env, HOME, ...env }, encoding: 'utf8' });
  assert.deepStrictEqual([older({}).status, older({}).stdout, older({}).stderr.split('\n')[0]], [3, '', 'the owner plays through this machine since 2026-12-25 21:00:00']);
  assert.strictEqual(older({ OWNER_PLAYS: 'asked' }).stdout.trim(), 'STARTED', 'this program looks by itself, and `--owner-plays off` must come through');
  assert.deepStrictEqual(await sign('off'), [0, 'OWNER_PLAYS OFF: test runs can start there. 44 TCP connections']);
  assert.deepStrictEqual([fs.existsSync(SIGN), older({}).stdout.trim()], [false, 'STARTED']);
  assert.match((await call(['--owner-plays', 'on'], { SSH_MODE: 'down' })).out, /^OWNER_PLAYS NOT KNOWN: the connection ended before the result came \(ssh: exit 255\)$/m);
});

test('the agent looks at the sign by itself: before the start, and while it waits for another call. A sign that cannot be read is a sign', async () => {
  makeWorld();
  git(HERE, 'push', '-q', path.join(THERE, 'repo.git'), 'HEAD:refs/remote-android/by-hand');
  const lock = path.join(THERE, 'lock');
  try {
    fs.mkdirSync(SIGN);
    let { kind, data, out } = await agentSays();
    assert.deepStrictEqual([kind, data.why], ['refused', 'the owner plays through this machine since an unknown time (EISDIR)'], out);
    fs.rmdirSync(SIGN);
    fs.writeFileSync(lock, String(process.pid));
    const waits = agentSays({ waitMin: 5 });
    await pause(1500);
    fs.writeFileSync(SIGN, '');
    ({ kind, data, out } = await waits);
    assert.deepStrictEqual([kind, data.why, out.includes('STUB ARGS')], ['refused', 'the owner plays through this machine since an unknown time', false], out);
    assert.deepStrictEqual(left(), ['lock'], 'the lock of the other call stays');
  } finally { for (const file of [SIGN, lock]) fs.rmSync(file, { recursive: true, force: true }); }
});

test('the sign comes while a run is under way: the run ends itself, INCOMPLETE with these words, and `--owner-plays on` says that the machine is free only after it', async () => {
  makeWorld();
  fs.rmSync(PIDS, { force: true });
  const run = start(['--direct'], { STUB: 'long' });
  try {
    assert.ok(await until(() => fs.existsSync(PIDS)), run.out);
    const [code, line] = await sign('on');
    assert.deepStrictEqual([code, left()], [0, []], line);
    if (!WINDOWS) assert.ok(await until(() => !JSON.parse(fs.readFileSync(PIDS, 'utf8')).some(alive), 20), 'also the process that does not end at SIGTERM');
  } catch (error) { run.child.kill(); throw error; } finally { fs.rmSync(SIGN, { force: true }); }   // without its caller the run there ends as after a lost connection
  const { code, out } = await run.end;
  assert.strictEqual(code, 3, out);
  assert.match(lastLine(out), /^REMOTE_ANDROID INCOMPLETE .*: the second machine ended the run after \d+ s: the owner plays through this machine since [\d :-]+\. Planned: 4 tests\. Not a pass and not a failure$/);
  assert.strictEqual(reportOf(out).ended.why.slice(0, 36), 'the owner plays through this machine');
  const java = path.join(THERE, 'jdk', 'bin', 'java');
  fs.writeFileSync(TABLE, `4242 1 Fri Dec 25 21:00:00 2026 node docs/shared-harness/run-tests.js --full\n4343 1 Fri Dec 25 21:00:00 2026 ${java} -Xmx1536m org.gradle.launcher.daemon.bootstrap.GradleDaemon 8.13\n`);
  const both = 'There now: an Android run (process 4343, without its lock) and 1 test tier(s) of run-tests.js, 44 TCP connections';
  try { assert.deepStrictEqual(await sign('status'), [0, `OWNER_PLAYS OFF: test runs can start there. ${both}`], 'a Gradle whose agent was ended from outside, and a test tier'); } finally { fs.unlinkSync(TABLE); }
});

const looped = new Map();
/** One call whose test process opens connections without an end: `loop` answers the question what it does, `mute` does not. The two tests below share the calls. */
function loopRun(mode) {
  if (!looped.has(mode)) looped.set(mode, (async () => {
    makeWorld();
    const { out, report } = await incomplete(['--most', '500'], { STUB: mode }, /: the second machine ended the run after \d+ s: \d+ TCP connections on that machine, the bound is 500; /);
    const pids = JSON.parse(fs.readFileSync(PIDS, 'utf8'));
    assert.deepStrictEqual(left(), []);
    await until(() => !pids.some(alive));   // on Windows the stand-in ends by itself
    const count = Number(fs.readFileSync(COUNT, 'utf8'));
    fs.unlinkSync(COUNT);
    return { out, report, pids, count };
  })());
  return looped.get(mode);
}
test('too many TCP connections on that machine: the run ends itself, INCOMPLETE with the number, the bound and the test that ran; the stack is in the output', async () => {
  const { out, report } = await loopRun('loop');
  assert.match(lastLine(out), WINDOWS ? /the bound is 500; no test ran at that time\. / : /the bound is 500; the test that ran: p\.ATest :: two\. /);
  assert.ok(report.ended.tcp.most > 500 && report.ended.tcp.start === 44, JSON.stringify(report.ended.tcp));
  assert.doesNotMatch(out, /Full thread dump/, 'only the thread of the test');
  if (!WINDOWS) for (const line of ['STACK "Time-limited test" #7 daemon prio=5 runnable', 'STACK \tat p.ATest.two(ATest.kt:8)']) assert.ok(out.split(/\r?\n/).includes(line), line);
});

test('no start with too many connections there or without their number, and a run ends when the number does not come any more', async () => {
  makeWorld();
  git(HERE, 'push', '-q', path.join(THERE, 'repo.git'), 'HEAD:refs/remote-android/by-hand');
  try {
    fs.writeFileSync(COUNT, '501\n');
    let { kind, data, out } = await agentSays();
    assert.deepStrictEqual([kind, data.why, out.includes('STUB ARGS')], ['refused', '501 TCP connections on that machine before the start, the bound is 500: another program holds them. Run again in a minute', false], out);
    fs.writeFileSync(COUNT, 'many\n');
    ({ kind, data, out } = await agentSays());
    assert.deepStrictEqual([kind, data.why, out.includes('STUB ARGS')], ['refused', 'the number of TCP connections there cannot be read', false], out);
    fs.unlinkSync(COUNT);
    await incomplete([], { STUB: 'blind' }, /: the second machine ended the run after \d+ s: the number of TCP connections there cannot be read\. /);
  } finally { for (const file of [COUNT, BLIND]) fs.rmSync(file, { force: true }); }
});

test('a run over its limit: the agent ends it by itself, also when nobody on this side does', async () => {
  makeWorld();
  await incomplete(['--limit', '0.03'], { STUB: 'over' }, /: the second machine ended the run after \d+ s: a run has 0\.03 minutes \(--limit\); no test ran at that time\. /);
  assert.deepStrictEqual(left(), []);
});

const lost = new Map();
/** One call that loses its connection in the middle of the tests (`cut`), or that gives no sign of life there (`deaf`): the process IDs of the run there. The two tests below share the calls. */
function lostRun(mode) {
  if (!lost.has(mode)) lost.set(mode, (async () => {
    makeWorld();
    fs.rmSync(PIDS, { force: true });
    await incomplete(mode === 'cut' ? ['--silence', '600'] : ['--silence', '1', '--limit', '3'], { STUB: 'wait', SSH_MODE: mode }, /the connection ended before the result came \(ssh: exit (255|1)\)/);
    const pids = fs.existsSync(PIDS) ? JSON.parse(fs.readFileSync(PIDS, 'utf8')) : [];
    assert.ok(pids.length === 2 || mode === 'deaf', 'the run had started');   // a silent call can end before that on a slow machine
    return pids;
  })());
  return lost.get(mode);
}

test('a connection that breaks in the middle of the tests, and one that is silent: INCOMPLETE, and the lock and the worktree there go', async () => {
  for (const mode of ['cut', 'deaf']) {
    await lostRun(mode);
    assert.ok(await until(() => !left().length), `lock and worktree are gone: ${left()}`);
  }
});

test('after such an end no process of the run is left there, and a loop that gives no answer ends as soon as many connections are there', async () => {
  for (const mode of ['cut', 'deaf']) for (const pid of await lostRun(mode)) assert.ok(await until(() => !alive(pid)), `${mode}: process ${pid} there has ended`);
  for (const mode of ['loop', 'mute']) {
    const { pids, count } = await loopRun(mode);
    for (const pid of pids) assert.ok(!alive(pid), `${mode}: process ${pid} there has ended`);
    assert.ok(count < 15000, `${mode}, ${count} connections: nobody waits 5 s for the answer (25,000) or 8 s for the end (40,000)`);
  }
  assert.match(lastLine((await loopRun('mute')).out), /; the test that ran is not known\. /);
}, WINDOWS ? 'the agent finds the processes of the run with `ps`; on Windows the stand-in ends by itself, so the test would show nothing' : '');

test('while another call holds the lock there: INCOMPLETE with its process, and nothing starts', async () => {
  makeWorld();
  const lock = path.join(THERE, 'lock');
  fs.writeFileSync(lock, String(process.pid));
  await incomplete(['--wait', '0'], {}, new RegExp(`the second machine refused: busy: process ${process.pid} holds the lock`));
  assert.deepStrictEqual(left(), ['lock'], 'no worktree was made, and the lock of the other call stays');
  fs.unlinkSync(lock);
});

test('an unknown commit is refused here: exit 2, and no job starts', async () => {
  makeWorld();
  const { code, out } = await call(['no-such-branch']);
  assert.deepStrictEqual([code, out.trim()], [2, 'REMOTE_ANDROID REFUSED no-such-branch is not a commit of this repository']);
});

(async () => {
  let [passed, failed] = [0, 0];
  const wanted = tests.filter(([name]) => name.includes(process.argv[2] || ''));
  for (const [name, fn, skip] of wanted) {
    if (skip) { console.log(`SKIP ${name} :: ${skip}`); continue; }
    try { await fn(); passed++; console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  const good = passed > 0 && !failed;
  const skipped = wanted.length - passed - failed;
  console.log(`REMOTE_ANDROID_TEST ${good ? 'PASS' : 'FAIL'} ${passed}/${wanted.length}${skipped ? `, ${skipped} skipped` : ''}${wanted.length < tests.length ? ` (of ${tests.length})` : ''}`);
  process.exitCode = good ? 0 : 1;
})();
