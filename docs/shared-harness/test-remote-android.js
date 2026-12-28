/*
Status: COMPLETE
Purpose: Tests of remote-android.js (work orders 146 and 151, issues #124 and #128). The main point: only a whole result of THIS run of THIS commit is a PASS. Everything else is FAIL or
         INCOMPLETE. The second point: a run never takes the second machine away from the owner who plays through it (the sign, the bound of connections, the limit).
         The verdict is tested with made-up results. The whole way of a commit is tested with a stand-in for ssh, which runs the command in a folder of this machine that plays the
         home folder there, and with a stand-in for the Gradle wrapper in the commit. The number of TCP connections comes from a file (a stand-in for sysctl). No network, no Gradle, no phone.
         Two tests cannot run on Windows and print `SKIP name :: reason` there: that the agent ends the Gradle processes after a lost connection, and where a loop is (they read `ps`).
         The tests make the 20 s of the look of `--owner-plays` shorter (--quiet), and then the program never says "free": its "free" is tested with made-up answers.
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
process.env.REMOTE_ANDROID_TEST_ROOT = String(process.pid);   // the stand-in for `ps` shows the test runs of this process only: the machine can have real ones
process.env.REMOTE_ANDROID_TEST_MARK = path.basename(SCRATCH);   // and a process of this file whose parent has ended (it is no descendant any more) has this word in its command line
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
process.env.REMOTE_TEST_OPTIONS = '1';   // this file and each program that it starts can use the options for tests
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
  const data = { why: '2104 TCP connections on that machine (44 at the start of the run), the bound is 2000', ask: true, asked: 1, seconds: 31.4, tcp: { start: 44, most: 2104 }, marks: [[93, 'the run stands still', 2104]], gz: zip(DUMP) };
  const { code, line } = judge(remote.endedThere(data, PLAN));
  assert.deepStrictEqual([code, line], [3, 'REMOTE_ANDROID INCOMPLETE (tests, second machine) of aaaaaaaaaaaa: the second machine ended the run after 31 s: 2104 TCP connections on that machine (44 at the start of the run), the bound is 2000; the test that ran: p.ATest :: two. Planned: 3 tests. Not a pass and not a failure']);
  assert.deepStrictEqual(remote.endedThere(data, PLAN).ended, { why: data.why, seconds: 31.4, tcp: data.tcp, marks: data.marks, tests: ['p.ATest :: two'], stack: remote.testsInDump(DUMP, PLAN).stack });
  for (const [change, words] of [[{ gz: zip('') }, /; the test that ran is not known$/], [{ gz: 'no gzip' }, /; the test that ran is not known$/], [{ gz: undefined, asked: null }, /; the test that ran is not known$/], [{ gz: zip(''), asked: 0 }, /; no test ran at that time$/],
    [{ gz: zip(DUMP), asked: -1 }, /; the test that ran: p\.ATest :: two$/], [{ gz: zip(''), asked: -1 }, /; the connections came from a process of the run that is no test process \(the build, or a program that it started\)$/], [{ ask: false }, /the bound is 2000$/]])
    assert.match(remote.endedThere({ ...data, ...change }, PLAN).problem, words);
  assert.deepStrictEqual(remote.endedThere({ ...data, marks: undefined }, PLAN).ended.marks, [], 'an answer of an older agent');
});

test('what --owner-plays says: exit 0 only for the state that was asked for, a sign that two ways of reading agree on, and with the sign only after 20 s in a row without a test run', () => {
  const ON = { since: '2026-12-25 21:00:00', shell: 'there', copy: null, looked: 20.4, quiet: 20.4, seen: [], lock: 'seen', connections: 45 };
  const OFF = { ...ON, since: '', shell: 'none', looked: 0, quiet: 0 };
  const says = (asked, change = {}, sign = ON) => { const { code, line } = remote.judgeSign(asked, { sign: { ...sign, ...change } }); return [code, line]; };
  assert.deepStrictEqual(says('on'), [0, 'OWNER_PLAYS ON since 2026-12-25 21:00:00: no test run was there for 20 s in a row, and no Android test run starts. 45 TCP connections']);
  assert.deepStrictEqual(says('off', { seen: [['1 test tier(s) of run-tests.js: process 4242', 0]] }, OFF), [0, 'OWNER_PLAYS OFF: test runs can start there. There now: 1 test tier(s) of run-tests.js: process 4242. 45 TCP connections']);
  assert.deepStrictEqual([says('status')[0], says('status', {}, OFF)[0]], [0, 0]);
  assert.deepStrictEqual([says('on', {}, OFF)[0], says('off')[0]], [3, 3], 'the other state than the one that was asked for');
  // a run that ended by itself during the look, and 20 s without anything behind it: free, and the line says what was there
  assert.deepStrictEqual(says('on', { looked: 23.1, quiet: 20.2, seen: [['an Android run (process 7)', 20.2]] }), [0, 'OWNER_PLAYS ON since 2026-12-25 21:00:00: no test run was there for 20 s in a row (before: an Android run (process 7) (not seen in the last 20 s)), and no Android test run starts. 45 TCP connections']);
  for (const asked of ['on', 'status']) for (const [change, words] of [
    [{ looked: 45, quiet: 0.2, seen: [['an Android run (process 7)', 0.2]] }, /, but NOT FREE\. Seen in a look of 45 s: an Android run \(process 7\)\. 45 TCP connections\. This command ends nothing there/],
    [{ looked: 45, quiet: 19.9, seen: [['2 test tier(s) of run-tests.js: process 8, 9', 19.9]] }, /, but NOT FREE\. Seen in a look of 45 s: 2 test tier\(s\) of run-tests\.js: process 8, 9 \(not seen in the last 19 s\)\. /],
    [{ looked: 45, quiet: 0, seen: [['the process list gave no answer, so nobody knows what runs', 0]] }, /, but NOT FREE\. Seen in a look of 45 s: the process list gave no answer/],
    [{ looked: 19.9, quiet: 19.9 }, /, but NOT KNOWN if the machine is free: the look had 19 s without a test run, and 20 s are necessary\. 45 TCP connections$/],
    [{ looked: 1, quiet: 1 }, /, but NOT KNOWN if the machine is free: the look had 1 s /],
    [{ quiet: undefined }, /, but NOT KNOWN if the machine is free/],
  ]) {
    const [code, line] = says(asked, change);
    assert.strictEqual(code, 3, line);
    assert.match(line, /^OWNER_PLAYS ON since 2026-12-25 21:00:00, but NOT /);
    assert.match(line, words);
  }
  // the second way to read the sign: without it, or when it says another thing, nothing is known
  for (const [change, sign, words] of [[{ shell: 'none' }, ON, /the file: since 2026-12-25 21:00:00; a shell: none\)$/], [{ shell: '' }, ON, /a shell: no answer\)$/], [{ shell: 'there' }, OFF, /the file: none; a shell: there\)$/], [{ shell: 'yes' }, OFF, /a shell: yes\)$/]]) for (const asked of ['on', 'off', 'status']) {
    const [code, line] = says(asked, change, sign);
    assert.strictEqual(code, 3, line);
    assert.match(line, /^OWNER_PLAYS NOT KNOWN: two ways to read the sign at ~\/\.autospinner-android\/owner-plays do not agree \(/);
    assert.match(line, words);
  }
  assert.match(says('on', { connections: null })[1], /an unknown number of TCP connections$/);
  assert.match(says('status', { copy: '2026-12-25 20:00:00' }, OFF)[1], /45 TCP connections\. A copy of the sign is in the folder of the tools of this call \(since 2026-12-25 20:00:00\): calls with these settings are refused$/);
  // what the look could see, and what not
  const notes = change => remote.judgeSign('status', { sign: { ...ON, ...change } }).notes;
  assert.deepStrictEqual(notes({}), [
    'LOOKED AT there: the sign at its one place (~/.autospinner-android/owner-plays), read in two ways (the file, and a shell); the process list: Gradle, test tiers of run-tests.js, calls of remote-android.js and remote-run.js, checkouts of git; the ONE lock of the test runs there; the lock of remote-run.js in its clone',
    'NOT SEEN: a test run that starts after this look with a program that does not look at the sign (a test that somebody starts by hand there, a remote-run.js from before work order 156); a program with another name',
  ]);
  assert.match(notes({ lock: 'no setting' })[0], /; NOT the lock of remote-run\.js \(the settings of this call name no clone, "repo"\)$/);
  assert.match(notes({ lock: 'no clone' })[0], /; NOT the lock of remote-run\.js \("repo" of the settings is no clone there\)$/);
  assert.match(notes({ copy: '' })[0], /\(the file, and a shell\), and its copy in the folder of the tools of this call \(none\); /);
  assert.match(notes({ seen: [['the process list gave no answer, so nobody knows what runs', 3]] })[0], /; NOT the whole time the process list \(no answer\); /);
  assert.deepStrictEqual(remote.judgeSign('on', { problem: 'the connection ended' }), { code: 3, line: 'OWNER_PLAYS NOT KNOWN: the connection ended', notes: [] });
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

test('one lock (issue #140, L4): the program for a run has the lock functions of remote-run.js, whole, and no way of its own; what they do is tested in test-remote-run.js', () => {
  const tier = require('./remote-run.js');
  const text = remote.commandThere({ android: 'a' }, { nonce: 'n'.repeat(16), commit: COMMIT, build: false, waitMin: 10, limitMin: 5, silenceSec: 60, lookMs: 10, most: 2000 });
  const agent = zlib.gunzipSync(Buffer.from(/from\("([^"]+)"/.exec(text)[1], 'base64')).toString();
  for (const part of [tier.holds, tier.takeFile, tier.takeMachineLock]) assert.ok(agent.includes(tier.bare(`${part}\n`)), part.name);
  assert.deepStrictEqual([agent.split('takeMachineLock(').length, agent.split("'wx'").length], [3, 2], 'one definition and one call; one place that makes a lock file');
});

test('wrong settings and arguments are refused', () => {
  const file = path.join(SCRATCH, 'settings-x.json');
  for (const [data, words] of [['', /no settings of the second machine/], ['null', /"host" must be/], ['{"host": "-oProxyCommand=x"}', /"host" must be/], ['{"host": "a", "android": "../x"}', /"android" must be/], ['{"host": "a", "android": "x; y"}', /"android" must be/], ['{"host": "a", "ssh": []}', /"ssh" must be/]]) {
    fs.writeFileSync(file, data);
    assert.throws(() => remote.readSettings(file), words, data);
  }
  fs.writeFileSync(file, '{"host": "a", "repo": "for/another/program"}');
  assert.deepStrictEqual([remote.readSettings(file).host, remote.readSettings(file).android], ['a', '.autospinner-android']);
  for (const argv of [['--jobs', '3'], ['a', 'b'], ['--wait'], ['--wait', 'x'], ['--config', '--build'], ['--owner-plays'], ['--owner-plays', 'yes'], ['--owner-plays', 'on', 'wo/x'], ['--build', '--owner-plays', 'off'], ['--most', String(remote.MOST + 1)], ['--quiet']])
    assert.throws(() => remote.parse(argv), remote.Refused, argv.join(' '));
  delete process.env.REMOTE_TEST_OPTIONS;
  try { for (const flag of ['--beat', '--silence', '--look', '--most', '--quiet']) assert.throws(() => remote.parse([flag, '5']), /is an option for the tests of this program only/, `${flag}: issue #133`); assert.strictEqual(remote.parse(['--wait', '3', '--limit', '4']).limitMin, 4); } finally { process.env.REMOTE_TEST_OPTIONS = '1'; }
  const usual = remote.parse([]);
  assert.deepStrictEqual([usual.limitMin, usual.waitMin, usual.most, usual.lookMs, usual.quietSec, usual.sign], [5, 10, 2000, 10, 20, ''], 'work order 151: the usual limits of a call');
  assert.deepStrictEqual([remote.MOST, remote.QUIET, remote.SIGN], [2000, 20, ['.autospinner-android', 'owner-plays']], 'the bound, the time of a look, and the ONE place of the sign: constants of the program, no setting');
  fs.writeFileSync(file, '{"host": "a", "android": "other/tools", "repo": "~/code/clone"}');
  assert.deepStrictEqual([remote.readSettings(file).android, remote.readSettings(file).repo], ['other/tools', '~/code/clone']);
  for (const repo of ['"x; y"', '"../x"', '"-x"', '7', 'null']) { fs.writeFileSync(file, `{"host": "a", "repo": ${repo}}`); assert.strictEqual(remote.readSettings(file).repo, '', `${repo}: the key of another program, so no refusal, and no look at its lock`); }
});

test('the program for the second machine goes there whole: below the 8,192 characters at which the ssh of Git cuts a command, without its comments, and it can be read', () => {
  const textOf = command => zlib.gunzipSync(Buffer.from(/from\("([^"]+)"/.exec(command)[1], 'base64')).toString();
  const command = remote.commandThere({ android: `a/${'long/'.repeat(20)}folder` }, { nonce: 'n'.repeat(16), commit: COMMIT, build: true, waitMin: 10, limitMin: 5, silenceSec: 60, lookMs: 10, most: 2000 });
  assert.ok(command.length < 7700, `${command.length} characters: near the refusal at 8,000`);   // the next larger change: brotli in place of gzip takes about 800 off
  const text = textOf(command);
  assert.doesNotThrow(() => new vm.Script(text));
  for (const word of ['/**', '   // ', '\n// ', 'async function sign(']) assert.ok(!text.includes(word), word);
  assert.ok(text.includes('async function endFamily(child, known)') && text.includes("process.kill(p.pid, signal)"));
  // the look of --owner-plays: its own part of the program, and the last word that tells it from a run in the process list there
  const look = remote.commandThere({ android: 'a' }, { nonce: 'n'.repeat(16), sign: 'on', waitSec: 45, quietSec: 20, repo: 'clone' });
  assert.doesNotThrow(() => new vm.Script(textOf(look)));
  assert.ok(look.endsWith("' owner-plays") && !command.endsWith('owner-plays') && textOf(look).includes('async function sign(') && !textOf(look).includes('async function agent('));
  for (const signal of ['SIGSTOP', 'SIGKILL', 'SIGTERM', 'SIGQUIT', 'SIGCONT', '.kill(p.pid']) assert.ok(!textOf(look).includes(signal) && text.includes(signal), `${signal}: the look sends no signal that changes a process`);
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
const THERE2 = path.join(HOME, 'other', 'tools');   // a second folder of the tools there, which the settings of another caller name (review 151, M1)
const CLONE = path.join(HOME, 'clone');   // the clone of remote-run.js there
const HERE = path.join(SCRATCH, 'here');   // the worktree of the program, on the branch wo/t1
const SIDE = path.join(SCRATCH, 'side');   // another worktree of the same repository, on the branch wo/t2
const WATCH = path.join(SCRATCH, 'watch');
const SETTINGS = path.join(SCRATCH, 'settings.json');
const SETTINGS2 = path.join(SCRATCH, 'settings-2.json');
const PIDS = path.join(SCRATCH, 'pids');
const PAGE = fs.readFileSync(path.join(__dirname, 'SECOND-MACHINE-ANDROID.md'), 'utf8').replace(/\r\n/g, '\n');
const COUNT = path.join(HOME, 'connections');   // what the stand-in for sysctl says. Without the file: 44
const BLIND = path.join(HOME, 'blind');   // while it is there, sysctl gives no answer
const SLOW = path.join(HOME, 'slow-ps');   // while it is there, ps takes 0.3 s: as long as on a busy machine, and long enough to see what a loop does in that time
const DEAF = path.join(HOME, 'no-ps');   // while it is there, ps gives no answer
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
  const child = spawn(${JSON.stringify(findBash())}, ['-c', args.join(' ')], { cwd: ${JSON.stringify(HOME)}, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, HOME: ${JSON.stringify(HOME)}, USERPROFILE: ${JSON.stringify(HOME)}, LOOK: /owner-plays$/.test(args.join(' ')) ? '1' : '' } });
  if (!(agent && mode === 'deaf')) process.stdin.pipe(child.stdin);
  child.stdin.on('error', () => {});
  child.stderr.on('data', chunk => process.stderr.write(chunk));
  child.stdout.on('data', chunk => { process.stdout.write(chunk); if (agent && mode === 'cut' && chunk.includes('IN THE MIDDLE')) process.exit(255); });
  child.on('close', code => process.exit(code === null ? 255 : code));
}
`;
// The stand-in for Gradle in the commit. STUB: what goes wrong; it says "BUILD SUCCESSFUL" also then. `wait` has a child in a session of its own, as Gradle has. `exit1` writes every result
// and ends with exit 1. `gaps` ends with exit 0, but one test is skipped, one has no result and one is unknown. `long` and `over` wait longer. `blind` too, and the number of connections cannot be read.
// The child of `wait` and `long` has the name of the process of Gradle that builds: a look at the process list takes it for a Gradle, as the real one.
// `loop` has a child with the name of the test process of Gradle, which answers SIGQUIT with a thread dump, as a JVM. A child of this one lets the number of connections go up. `mute` is a loop
// that does not answer. In `outer` the loop is a child of the build itself, not of the test process. `deaf` is `loop`, and `ps` gives no answer any more when the connections come to 500.
// The last process of `loop`, `mute`, `deaf`, `outer` and `long` does not end at SIGTERM.
// The file has the name of the main class of the real wrapper: this is how a look at the process list knows a Gradle.
const STUB = `
const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const mode = process.env.STUB;
const root = path.resolve(__dirname, '..');
console.log('STUB ARGS ' + JSON.stringify(process.argv.slice(2)) + ' in ' + root + path.sep + 'android');
// Longer than the test waits, so only the agent can end it in time. On Windows the agent finds no process of the run: there the stand-in ends by itself, some time after the agent has decided
const life = process.platform === 'win32' ? { long: 60000, blind: 8000, loop: 6000, over: 5000 }[mode] || 2000 : 300000;
if (process.platform === 'win32') setInterval(() => { if (fs.existsSync(${JSON.stringify(path.join(HOME, ...remote.SIGN))})) setTimeout(() => process.exit(0), 1500); }, 200).unref();
if (mode === 'blind') fs.writeFileSync(${JSON.stringify(BLIND)}, '');
if (mode === 'loop' || mode === 'mute' || mode === 'deaf') {   // the process of the tests starts after the first process list of the agent, as in a real run (issue #133: the list is read again)
  setTimeout(() => spawn(process.execPath, [path.join(__dirname, 'worker.js'), 'worker.org.gradle.process.internal.worker.GradleWorkerMain'], { stdio: ['ignore', 'inherit', 'inherit'] }), 1000);
  setTimeout(() => {}, life);
} else if (mode === 'orphan') {   // a process below another one, which makes the connections too many and ends: the last list of the agent has the process, and it is of the run no more
  const work = 'setInterval(() => require("fs").appendFileSync(process.argv[1], "."), 50); setTimeout(() => process.exit(0), 120000)';
  const middle = 'const fs = require("fs"); const [, pids, count, work] = process.argv; const child = require("child_process").spawn(process.execPath, ["-e", work, pids + ".work"], { detached: true, stdio: "ignore" }); fs.writeFileSync(pids, JSON.stringify([process.pid, child.pid])); setTimeout(() => { fs.writeFileSync(count, "600"); process.exit(0); }, 2000)';
  spawn(process.execPath, ['-e', middle, ${JSON.stringify(PIDS)}, ${JSON.stringify(COUNT)}, work], { stdio: 'ignore' });
  setTimeout(() => {}, life);
} else if (mode === 'outer') {
  const child = spawn(process.execPath, [path.join(__dirname, 'worker.js'), 'grow', '300'], { stdio: 'ignore' });   // 15,000 connections a second, as a real loop
  fs.writeFileSync(${JSON.stringify(PIDS)}, JSON.stringify([process.pid, child.pid]));
  setTimeout(() => {}, life);
} else if (['wait', 'long', 'over', 'blind'].includes(mode)) {
  const daemon = spawn(process.execPath, ['-e', (mode === 'long' ? 'process.on("SIGTERM", () => {}); ' : '') + 'setTimeout(() => {}, ' + (process.platform === 'win32' ? 2000 : life) + ')', 'org.gradle.launcher.daemon.bootstrap.GradleDaemon', process.env.REMOTE_ANDROID_TEST_MARK], { detached: true, stdio: 'ignore' });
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
if (process.argv[2] === 'grow') {   // after 1 s, so that the process list of the agent has this process; then 200 times a second more connections (the number in 20 ms comes with the call). A loop of the tests is slow here (1,000 a second)
  process.on('SIGTERM', () => {});
  let n = 100;
  const put = () => { try { fs.writeFileSync(${JSON.stringify(`${COUNT}.new`)}, n + '\\n'); fs.renameSync(${JSON.stringify(`${COUNT}.new`)}, ${JSON.stringify(COUNT)}); } catch (_) { /* Windows: somebody reads the file */ } };   // never an empty file
  const every = process.platform === 'win32' ? 20 : 5;   // Windows: a new file is slow there, and the agent finds no process: this one ends by itself after 5 s
  const grow = () => setInterval(() => { n += Number(process.argv[3]) * every / 20; put(); if (process.env.STUB === 'deaf' && n >= 500) fs.writeFileSync(${JSON.stringify(path.join(HOME, 'no-ps'))}, ''); }, every);
  setTimeout(() => { grow(); if (process.platform === 'win32') setTimeout(() => process.exit(0), 5000); }, 1000);
} else {
  const child = require('child_process').spawn(process.execPath, [__filename, 'grow', '20'], { stdio: 'ignore' }).on('exit', () => process.exit(0));
  fs.writeFileSync(${JSON.stringify(PIDS)}, JSON.stringify([process.ppid, process.pid, child.pid]));
  if (process.platform !== 'win32') process.on('SIGQUIT', () => { if (process.env.STUB !== 'mute') console.log(${JSON.stringify(DUMP)}); });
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
  for (const name of ['remote-android.js', 'watch-job.js', 'remote-run.js', 'per-test.js', 'tier-names.js', 'platform.js']) write(path.join(shared, name), fs.readFileSync(path.join(__dirname, name)));
  write(path.join(HERE, 'android', 'gradlew'), `exec "${slashes(process.execPath)}" "$(dirname "$0")/GradleWrapperMain.js" "$@"\n`);
  write(path.join(HERE, 'android', 'GradleWrapperMain.js'), STUB);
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
  // `ps`: this file itself can run in a test tier, so the tiers of this machine are left out. For a look of `--owner-plays` (LOOK, set by the stand-in for ssh) more is left out: the machine
  // can have real test runs (a Gradle, a call of remote-run.js: this file runs there through one), so of the lines that a look takes for a test run, only those of the processes that
  // this test file started are shown: its descendants, and what has the name of its scratch folder in the command line ([G]: the line of awk itself is none of them). On Windows there is no usable ps: one line, and no process of the run is in it
  const mine = `if [ -z "$LOOK" ]; then /bin/ps "$@" | grep -vE "(run-tests|py-report-ab)[.]js"; else /bin/ps "$@" | awk -v root="$REMOTE_ANDROID_TEST_ROOT" -v mark="$REMOTE_ANDROID_TEST_MARK" '{ line[NR] = $0; pid[NR] = $1; parent[$1] = $2 } `
    + 'END { for (i = 1; i <= NR; i++) { p = pid[i]; n = 0; if (line[i] ~ /(run-tests|py-report-ab)[.]js|[G]radle|[g]radlew|[g]unzipSync|git /) { while (p > 1 && p != root && n++ < 64) p = parent[p]; if ((p != root || pid[i] == root) && !index(line[i], mark)) continue }; print line[i] } }\'; fi';
  for (const tools of [THERE, THERE2]) {
    write(path.join(tools, 'gradle', KNOWN_GRADLE), '');
    write(path.join(tools, 'jdk', 'release'), 'JAVA_VERSION="17.0.9"\n');
    write(path.join(tools, 'env.sh'), `A="${slashes(tools)}"\nexport JAVA_HOME="$A/jdk" GRADLE_USER_HOME="$A/gradle" PATH="$PWD/bin:$PATH"\nNODE="${slashes(process.execPath)}"\n${ownerLines()}\n`);
    write(path.join(tools, 'bin', 'sysctl'), '#!/bin/sh\n[ ! -e "$HOME/blind" ] && { cat "$HOME/connections" 2>/dev/null || echo 44; }\n');
    write(path.join(tools, 'bin', 'ps'), `#!/bin/sh\n[ ! -e "$HOME/no-ps" ] || exit 1\n[ ! -e "$HOME/slow-ps" ] || sleep 0.3\ncat "$HOME/ps" 2>/dev/null\n${WINDOWS ? 'echo "1 0 Fri Dec 25 21:00:00 2026 /sbin/launchd"' : mine}\n`);
    for (const name of ['sysctl', 'ps']) fs.chmodSync(path.join(tools, 'bin', name), 0o755);
    fs.mkdirSync(path.join(tools, 'runs'));
    git(tools, 'init', '-q', '--bare', 'repo.git');
  }
  fs.mkdirSync(CLONE);
  git(CLONE, 'init', '-q');
  write(path.join(SCRATCH, 'fake-ssh.js'), FAKE_SSH);
  const ssh = [process.execPath, path.join(SCRATCH, 'fake-ssh.js')];
  write(SETTINGS, JSON.stringify({ host: 'second', repo: 'clone', ssh }));
  write(SETTINGS2, JSON.stringify({ host: 'second', android: 'other/tools', ssh }));
}
/** The program of HERE, started in the folder `from`: {out: its output until now, end: a promise of {code, out}}. A look at the machine there every 0.3 s: on Windows each one starts three programs. */
function start(args = [], env = {}, from = HERE, settings = SETTINGS) {
  const child = spawn(process.execPath, [path.join(HERE, 'docs', 'shared-harness', 'remote-android.js'), ...args, '--config', settings, '--beat', '0.3', '--look', WINDOWS ? '300' : '50'], { cwd: from, env: { ...process.env, WATCHDOG_DIR: WATCH, SSH_MODE: '', STUB: '', ...env } });
  const run = { out: '', child };
  for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => { run.out += chunk; });
  run.end = new Promise(resolve => child.on('close', code => resolve({ code, out: run.out })));
  return run;
}
const call = (...args) => start(...args).end;
/** `--owner-plays WHAT`: [exit code, last line (with N for the seconds of a short look), output]. `quiet`: the seconds without a test run that end the look; below the 20 of the program it never says "free". `wait`: the minutes that the
 *  look goes on at most while something is there (25 s at most). */
const sign = async (what, { quiet = 0.1, wait = 10, settings = SETTINGS } = {}) => { const { code, out } = await call(['--owner-plays', what, '--quiet', String(quiet), '--wait', String(wait)], {}, HERE, settings); return [code, lastLine(out).replace(/the look had \d+ s /, 'the look had N s '), out.trim()]; };
const SHORT = ', but NOT KNOWN if the machine is free: the look had N s without a test run, and 20 s are necessary. 44 TCP connections';   // what `on` says after a short look (N: 0 or 1)
const byHand = () => { makeWorld(); git(HERE, 'push', '-q', path.join(THERE, 'repo.git'), '+HEAD:refs/remote-android/by-hand'); };   // the commit goes there without a call
/** The agent alone, started there by hand, so without the look of the program on this side: its last answer as {kind, data}, and `out`. The commit must be there. */
const agentSays = (change, android = '.autospinner-android', env = {}, edit = text => text) => new Promise(resolve => {
  const asked = { nonce: 'abcdef0123456789', commit: git(HERE, 'rev-parse', 'HEAD'), build: false, waitMin: 0, limitMin: 5, silenceSec: 600, lookMs: 300, most: 500, ...change };
  const command = here().commandThere({ android }, asked).replace(/from\("([^"]+)"/, (all, text) => `from("${zlib.gzipSync(edit(zlib.gunzipSync(Buffer.from(text, 'base64')).toString())).toString('base64')}"`);   // edit: a change of the program, for a moment that no stand-in can hit
  const child = spawn(findBash(), ['-c', command], { cwd: HOME, env: { ...process.env, HOME, USERPROFILE: HOME, STUB: '', ...env }, stdio: ['pipe', 'pipe', 'inherit'] });
  let out = '';
  child.stdout.on('data', chunk => { out += chunk; });
  child.on('close', () => { const [, kind, data] = /^@@REMOTE-ANDROID abcdef0123456789 (\w+) (.*)$/m.exec(out.trim().split(/\r?\n/).filter(line => line.startsWith('@@')).pop() || '') || []; resolve({ kind, data: data && JSON.parse(data), out }); });
});
/** The functions of the program of HERE: its repository is the made-up one. */
const here = () => require(path.join(HERE, 'docs', 'shared-harness', 'remote-android.js'));
const jobOf = name => { try { return JSON.parse(fs.readFileSync(path.join(WATCH, 'jobs', `remote-android-${name}.json`), 'utf8')); } catch (_) { return null; } };
const reportOf = out => JSON.parse(fs.readFileSync(/^REPORT: (.*)$/m.exec(out)[1].trim(), 'utf8'));
const left = (tools = THERE) => [...fs.readdirSync(path.join(tools, 'runs')), ...(fs.existsSync(path.join(tools, 'lock')) ? ['lock'] : [])];
/** A process of this test file that is NOT of a run and has the name of the test process of Gradle (review 151, L3). `works()`: it lives and is not stopped: it still writes. */
function bystander() {
  const file = path.join(SCRATCH, `bystander-${Date.now()}`);
  const child = spawn(process.execPath, ['-e', `setInterval(() => require('fs').appendFileSync(${JSON.stringify(file)}, '.'), 50)`, 'worker.org.gradle.process.internal.worker.GradleWorkerMain'], { stdio: 'ignore' });
  const size = () => { try { return fs.statSync(file).size; } catch (_) { return 0; } };
  return { works: async () => { const before = size(); return alive(child.pid) && await until(() => size() > before, 20); }, end: () => child.kill('SIGKILL') };   // our own child, by its handle; also when it stands still
}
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
  await incomplete(['--wait', '0.01', '--limit', '0.02'], { SSH_MODE: 'mute' }, /: no start there within 0\.03 minutes \(--wait and --limit\)\. /);   // review 151, L6: not "no result within the limit"
  await incomplete(['--limit', '0.02'], { SSH_MODE: 'stuck' }, /: no result within 0\.02 minutes \(--limit\)\. /);   // after the start the time of --wait does not count any more
});

const SIGN = path.join(HOME, ...remote.SIGN);   // the ONE place of the sign there
const COPY = path.join(THERE2, remote.SIGN[1]);   // its copy in the second folder of the tools
const refs = (tools = THERE) => git(path.join(tools, 'repo.git'), 'for-each-ref', '--format=%(refname) %(objectname)');
const OFF = 'OWNER_PLAYS OFF: test runs can start there. 44 TCP connections';
const NOTES = remote.judgeSign('status', { sign: { since: '', shell: 'none', copy: null, looked: 0, quiet: 0, seen: [], lock: 'seen', connections: 44 } }).notes;
test('the owner plays: the sign is made, seen and removed from this side. While it is there a call sends nothing and starts nothing, and an older copy of the program does not start either', async () => {
  makeWorld();
  assert.deepStrictEqual(await sign('status'), [0, OFF, [...NOTES, OFF].join('\n')], 'the two lines in front: what the look saw, and what it cannot see');
  try {
    const [code, line, said] = await sign('on');
    assert.strictEqual(code, 3, 'a look that is shorter than the 20 s of the program never says "free"');
    assert.match(line, new RegExp(`^OWNER_PLAYS ON since \\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d:\\d\\d${SHORT.replace(/[.()]/g, '\\$&')}$`));
    assert.deepStrictEqual(said.trim().split(/\r?\n/).slice(0, 2), NOTES);
    fs.writeFileSync(SIGN, '2026-12-25 21:00:00\nby hand\n');
    assert.strictEqual((await sign('on'))[1], `OWNER_PLAYS ON since 2026-12-25 21:00:00${SHORT}`, 'a second `on` keeps the first time');
    const before = refs();
    const { out } = await incomplete([git(HERE, 'commit-tree', 'HEAD^{tree}', '-p', 'HEAD', '-m', 'a commit that was never there')], {}, /: the second machine refused: the owner plays through this machine since 2026-12-25 21:00:00\. /, { head: false });
    assert.doesNotMatch(out, /started there|STUB ARGS/);
    assert.strictEqual(refs(), before, 'no byte of the commit went there');
    const older = env => spawnSync(findBash(), ['-c', 'cd .autospinner-android && . ./env.sh && echo STARTED'], { cwd: HOME, env: { ...process.env, HOME, ...env }, encoding: 'utf8' });
    assert.deepStrictEqual([older({}).status, older({}).stdout, older({}).stderr.split('\n')[0]], [3, '', 'the owner plays through this machine since 2026-12-25 21:00:00']);
    assert.strictEqual(older({ OWNER_PLAYS: 'asked' }).stdout.trim(), 'STARTED', 'this program looks by itself, and `--owner-plays off` must come through');
    assert.deepStrictEqual((await sign('off')).slice(0, 2), [0, OFF]);
    assert.deepStrictEqual([fs.existsSync(SIGN), older({}).stdout.trim()], [false, 'STARTED']);
    assert.match((await call(['--owner-plays', 'on'], { SSH_MODE: 'down' })).out, /^OWNER_PLAYS NOT KNOWN: the connection ended before the result came \(ssh: exit 255\)$/m);
  } finally { fs.rmSync(SIGN, { force: true }); }
});

test('ONE place for the sign (review 151, M1): a caller whose settings name another folder of the tools sees it. He sends nothing and starts nothing, by hand too, and his older program does not start', async () => {
  makeWorld();
  git(HERE, 'push', '-q', path.join(THERE2, 'repo.git'), 'HEAD:refs/remote-android/by-hand');
  const other = (args, env = {}) => call(['--direct', ...args], env, HERE, SETTINGS2);   // without the sign such a call passes, in its own folder: a later test starts one
  try {
    const since = '2026-12-25 21:00:00';
    fs.writeFileSync(SIGN, since);   // as `--owner-plays on` with the usual settings makes it (the test before this one): at its one place, and nothing in the other folder
    const before = refs(THERE2);
    const { code, out } = await other([git(HERE, 'commit-tree', 'HEAD^{tree}', '-p', 'HEAD', '-m', 'a commit that was never in the other folder')]);
    assert.strictEqual(code, 3, out);
    assert.ok(lastLine(out).includes(`: the second machine refused: the owner plays through this machine since ${since}. Planned: 4 tests.`), out);
    assert.doesNotMatch(out, /started there|STUB ARGS/);
    assert.strictEqual(refs(THERE2), before, 'no byte of the commit went into the other folder');
    const { kind, data, out: said } = await agentSays({}, 'other/tools');
    assert.deepStrictEqual([kind, data.why, said.includes('STUB ARGS')], ['refused', `the owner plays through this machine since ${since}`, false], 'the agent in the other folder, started by hand');
    const older = spawnSync(findBash(), ['-c', 'cd other/tools && . ./env.sh && echo STARTED'], { cwd: HOME, env: { ...process.env, HOME }, encoding: 'utf8' });
    assert.deepStrictEqual([older.status, older.stdout, older.stderr.split('\n')[0]], [3, '', `the owner plays through this machine since ${since}`], 'the lines of env.sh name the one place, not the folder of the file');
    assert.deepStrictEqual((await sign('status', { settings: SETTINGS2 })).slice(0, 2), [3, `OWNER_PLAYS ON since ${since}${SHORT}`], 'the look with the other settings reads the same file');
    // `on` with the other settings: the one place keeps its time, and a copy comes into that folder. `off` with the usual settings does not know the copy: it stays a sign for calls with the other settings
    assert.strictEqual((await sign('on', { settings: SETTINGS2 }))[1], `OWNER_PLAYS ON since ${since}${SHORT}`);
    assert.deepStrictEqual([fs.existsSync(SIGN), fs.existsSync(COPY)], [true, true]);
    assert.deepStrictEqual((await sign('off')).slice(0, 2), [0, OFF]);
    assert.deepStrictEqual([fs.existsSync(SIGN), fs.existsSync(COPY)], [false, true]);
    const copied = await agentSays({}, 'other/tools');
    assert.deepStrictEqual([copied.kind, copied.data.why, copied.out.includes('STUB ARGS')], ['refused', `the owner plays through this machine since ${fs.readFileSync(COPY, 'utf8')} (the copy in the folder of the tools of this call)`, false]);
    const [state, line, text] = await sign('status', { settings: SETTINGS2 });
    assert.deepStrictEqual([state, line], [0, `OWNER_PLAYS OFF: test runs can start there. 44 TCP connections. A copy of the sign is in the folder of the tools of this call (since ${fs.readFileSync(COPY, 'utf8')}): calls with these settings are refused`]);
    assert.match(text, /, and its copy in the folder of the tools of this call \(there\); .*; NOT the lock of remote-run\.js \(the settings of this call name no clone, "repo"\)$/m);
    assert.strictEqual((await sign('off', { settings: SETTINGS2 }))[1], OFF);
    assert.deepStrictEqual([fs.existsSync(SIGN), fs.existsSync(COPY)], [false, false]);
  } finally { for (const file of [SIGN, COPY]) fs.rmSync(file, { force: true }); }
});

test('the look of --owner-plays (review 151, M2): a test tier, a Gradle, a call of remote-run.js that waits, a checkout and the lock of remote-run.js are NOT FREE with exit 3, each by its name; no process list is not "free"', async () => {
  makeWorld();
  const lock = path.join(CLONE, '.git', 'remote-run.lock');
  const blind = path.join(HOME, 'no-ps');
  const row = (pid, command) => `${pid} 1 Fri Dec 25 21:00:00 2026 ${command}\n`;
  const table = row(4343, '/x/jdk/bin/java -Xmx1536m org.gradle.launcher.daemon.bootstrap.GradleDaemon 8.13') + row(4344, '/x/jdk/bin/java worker.org.gradle.process.internal.worker.GradleWorkerMain')
    + row(4242, 'node docs/shared-harness/run-tests.js --full') + row(4444, 'node -e eval(require("zlib").gunzipSync(Buffer.from("H4sIAAAA", "base64")).toString())') + row(4545, '/usr/bin/git checkout --quiet --detach 0123456789abcdef');
  const each = '2 Gradle process(es): process 4343, 4344; 1 test tier(s) of run-tests.js: process 4242; 1 call(s) of remote-android.js or remote-run.js: process 4444; 1 checkout(s) of git: process 4545';
  // the lock file of remote-run.js: JSON with the process. Half a file is a process that starts; the lock of a process that has ended is no run
  const file = path.join(SCRATCH, 'a-lock');
  for (const [text, who] of [[JSON.stringify({ pid: process.pid, commit: 'c'.repeat(40), started: 'now' }), `process ${process.pid}`], [String(process.pid), `process ${process.pid}`], ['{"pid": ', 'process (it starts now)'], ['', 'process (it starts now)'],
    [JSON.stringify({ pid: spawnSync(process.execPath, ['-e', '']).pid }), '']]) { fs.writeFileSync(file, text); assert.strictEqual(remote.holder(file), who, text); }
  assert.strictEqual(remote.holder(path.join(SCRATCH, 'no-lock')), '');
  try {
    fs.writeFileSync(SIGN, '2026-12-25 21:00:00\n');
    fs.writeFileSync(TABLE, table);
    fs.writeFileSync(lock, JSON.stringify({ pid: process.pid, commit: 'c'.repeat(40), started: 'now' }));
    const [code, line] = await sign('on', { wait: 0.01 });
    assert.deepStrictEqual([code, line.replace(/a look of \d+ s/, 'a look of N s')], [3, `OWNER_PLAYS ON since 2026-12-25 21:00:00, but NOT FREE. Seen in a look of N s: a run of remote-run.js (process ${process.pid} has its lock); ${each}. 44 TCP connections. This command ends nothing there: a run of remote-android.js ends itself, for all else wait, then look again (--owner-plays status)`]);
    // another look of this kind is no test run, a program that only names git is none, and the lock of a process that has ended is none
    fs.writeFileSync(TABLE, row(4646, 'node -e eval(require("zlib").gunzipSync(Buffer.from("H4sIAAAA", "base64")).toString()) owner-plays') + row(4747, 'vim .git/config checkout'));
    fs.writeFileSync(lock, JSON.stringify({ pid: spawnSync(process.execPath, ['-e', '']).pid }));
    assert.strictEqual((await sign('status'))[1], `OWNER_PLAYS ON since 2026-12-25 21:00:00${SHORT}`);
    fs.writeFileSync(TABLE, row(4444, 'node -e eval(require("zlib").gunzipSync(Buffer.from("H4sIAAAA", "base64")).toString())'));   // only the call that waits for its lock or checks its commit out: no tier and no lock yet
    fs.writeFileSync(blind, '');
    assert.match((await sign('status', { wait: 0.01 }))[1], /, but NOT FREE\. Seen in a look of \d+ s: the process list gave no answer, so nobody knows what runs\. /);
    fs.unlinkSync(blind);
    assert.match((await sign('on', { wait: 0.01 }))[1], /, but NOT FREE\. Seen in a look of \d+ s: 1 call\(s\) of remote-android\.js or remote-run\.js: process 4444\. /);
    // without the sign there is one look, and what is there is named
    fs.unlinkSync(SIGN);
    fs.writeFileSync(TABLE, table);
    assert.deepStrictEqual((await sign('status')).slice(0, 2), [0, `OWNER_PLAYS OFF: test runs can start there. There now: ${each}. 44 TCP connections`]);
  } finally { for (const name of [SIGN, TABLE, lock, blind]) fs.rmSync(name, { force: true }); }
});

test('a test run that starts a second after the sign is seen: the look is not one moment (review 151, M2)', async () => {
  makeWorld();
  try {
    const look = sign('on', { quiet: 3 });
    assert.ok(await until(() => fs.existsSync(SIGN)), 'the sign is there, so the first look is over or under way');
    await pause(700);
    fs.writeFileSync(TABLE, '4242 1 Fri Dec 25 21:00:00 2026 node docs/shared-harness/run-tests.js --full\n');   // a tier of a program that does not look at the sign
    await pause(1500);
    fs.unlinkSync(TABLE);
    const [code, line] = await look;
    assert.strictEqual(code, 3, line);
    assert.match(line, /^OWNER_PLAYS ON since [\d :-]+, but NOT FREE\. Seen in a look of \d+ s: 1 test tier\(s\) of run-tests\.js: process 4242 \(not seen in the last \d+ s\)\. 44 TCP connections\. /);
  } finally { for (const file of [SIGN, TABLE]) fs.rmSync(file, { force: true }); }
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

test('the sign comes while a run is under way, in ANOTHER folder of the tools (review 151, M1): the run ends itself, INCOMPLETE with these words, and `--owner-plays on` of the usual settings comes back only after it', async () => {
  makeWorld();
  fs.rmSync(PIDS, { force: true });
  const run = start(['--direct'], { STUB: 'long' }, HERE, SETTINGS2);
  try {
    assert.ok(await until(() => fs.existsSync(PIDS)), run.out);
    const [code, line] = await sign('on');
    // work order 156: the lock is ONE file of the machine, so the look sees the lock of a run of the other folder too, and the run in the process list of the machine. On Windows the stand-in for ps has no process: there the stand-in for Gradle ends by itself
    if (WINDOWS) await until(() => !left(THERE2).length);
    assert.deepStrictEqual([code, left(THERE2)], [3, []], line);
    if (!WINDOWS) {
      for (const words of [/^OWNER_PLAYS ON since [\d :-]+, but NOT FREE\. Seen in a look of \d+ s: /, / [12] Gradle process\(es\): process [\d, ]+( \(not seen in the last \d+ s\))?[.;] /, / \d call\(s\) of remote-android\.js or remote-run\.js: process [\d, ]+( \(not seen in the last \d+ s\))?[.;] /]) assert.match(line, words);
      assert.match(line, /: a test run \(process \d+ has the lock of that machine: an Android run, or a tier of remote-run\.js\)( \(not seen in the last \d+ s\))?[.;] /, 'the run of the other folder holds the ONE lock of the machine');
      assert.doesNotMatch(line, /an older program/);
      assert.ok(!JSON.parse(fs.readFileSync(PIDS, 'utf8')).some(alive), 'also the process that does not end at SIGTERM');
    }
  } catch (error) { run.child.kill(); throw error; } finally { fs.rmSync(SIGN, { force: true }); }   // without its caller the run there ends as after a lost connection
  const { code, out } = await run.end;
  assert.strictEqual(code, 3, out);
  assert.match(lastLine(out), /^REMOTE_ANDROID INCOMPLETE .*: the second machine ended the run after \d+ s: the owner plays through this machine since [\d :-]+\. Planned: 4 tests\. Not a pass and not a failure$/);
  assert.strictEqual(reportOf(out).ended.why.slice(0, 36), 'the owner plays through this machine');
});

test('the sign comes while a run of the usual folder is under way: `--owner-plays on` names the run, and it comes back only after the end of the run', async () => {
  makeWorld();
  fs.rmSync(PIDS, { force: true });
  const run = start(['--direct'], { STUB: 'long' });
  try {
    assert.ok(await until(() => fs.existsSync(PIDS)), run.out);
    const [code, line] = await sign('on');
    assert.deepStrictEqual([code, left()], [3, []], line);
    assert.match(line, /^OWNER_PLAYS ON since [\d :-]+, but NOT FREE\. Seen in a look of \d+ s: a test run \(process \d+ has the lock of that machine: an Android run, or a tier of remote-run\.js\)( \(not seen in the last \d+ s\))?[.;] /, `the run was there, and it is gone for the short time of this test: ${line}`);
  } catch (error) { run.child.kill(); throw error; } finally { fs.rmSync(SIGN, { force: true }); }
  assert.strictEqual((await run.end).code, 3);
});

const looped = new Map();
/** One call with a process that opens connections without an end. In the test process: `loop` answers the question what it does, `mute` does not. `outer`: in a child of the build itself.
 *  The tests below share the calls. `beside`: did a process with the name of the test process, which is not of the run, go on with its work? */
function loopRun(mode) {
  if (!looped.has(mode)) looped.set(mode, (async () => {
    makeWorld();
    const other = bystander();
    fs.writeFileSync(SLOW, '');
    try {
      const { out, report } = await incomplete(['--most', '500'], { STUB: mode }, /: the second machine ended the run after \d+ s: \d+ TCP connections on that machine \(44 at the start of the run\), the bound is 500; /);
      const pids = JSON.parse(fs.readFileSync(PIDS, 'utf8'));
      assert.deepStrictEqual(left(), []);
      const gone = await until(() => !pids.some(alive));   // on Windows the stand-in ends by itself
      assert.ok(gone, `${mode}: processes still alive after end: ${pids.filter(alive).join(', ')}`);
      const count = Number(fs.readFileSync(COUNT, 'utf8'));
      const decided = Number(/: (\d+) TCP connections on that machine/.exec(lastLine(out))[1]);   // the number at the decision
      return { out, report, pids, count, decided, beside: await other.works() };
    } finally { other.end(); for (const file of [COUNT, `${COUNT}.new`, SLOW, DEAF]) fs.rmSync(file, { force: true }); }
  })());
  return looped.get(mode);
}
function lateStepError(message) {
  const error = new Error(message);
  error.lateFirstStep = true;
  return error;
}
/** Run `loopRun(mode)` and check every non-timing condition first on each attempt.
 *  Only when all non-timing conditions pass and the first step of the end came late, measure again with a fresh run (three measurements at most). */
async function checkLoopTiming(mode, checkNonTiming, checkTiming, maxTries = 3, runFn = null) {
  const fetchRun = runFn || (attempt => (attempt === 1 ? loopRun(mode) : (looped.delete(mode), loopRun(mode))));
  for (let attempt = 1; attempt <= maxTries; attempt++) {
    const run = await fetchRun(attempt);
    checkNonTiming(run);
    try {
      checkTiming(run);
      return run;
    } catch (error) {
      if (!error.lateFirstStep || attempt === maxTries) throw error;
      console.log(`note ${mode}: first step of the end came late (try ${attempt}/${maxTries}), measuring again: ${error.message}`);
    }
  }
}
test('too many TCP connections on that machine: the run ends itself, INCOMPLETE with the number, the bound and the test that ran; the stack is in the output', async () => {
  const { out, report } = await loopRun('loop');
  assert.match(lastLine(out), WINDOWS ? /the bound is 500; no test ran at that time\. / : /the bound is 500; the test that ran: p\.ATest :: two\. /);
  assert.ok(report.ended.tcp.most > 500 && report.ended.tcp.start === 44, JSON.stringify(report.ended.tcp));
  assert.doesNotMatch(out, /Full thread dump/, 'only the thread of the test');
  if (!WINDOWS) for (const line of ['STACK "Time-limited test" #7 daemon prio=5 runnable', 'STACK \tat p.ATest.two(ATest.kt:8)']) assert.ok(out.split(/\r?\n/).includes(line), line);
  // what the agent did from its decision on, with the number of connections at each step: in the output and in the report
  const steps = report.ended.marks.map(([, text]) => text);
  assert.deepStrictEqual(steps, WINDOWS ? ['the run stands still', 'the tests ended without an answer', 'all processes of the run ended'] : ['the run stands still', 'the tests were asked', 'the tests said what ran, and ended', 'all processes of the run ended']);
  assert.match(out, /^THE END there, from the decision: \+\d+ ms the run stands still \(\d+ connections\); .*; \+\d+ ms all processes of the run ended \(\d+ connections\)$/m);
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
  const loopSteps = {
    loop: ['the run stands still', 'the tests were asked', 'the tests said what ran, and ended', 'all processes of the run ended'],
    mute: ['the run stands still', 'the tests were asked', 'the tests ended without an answer', 'all processes of the run ended'],
    deaf: ['the run stands still', 'the tests were asked', 'the tests said what ran, and ended', 'all processes of the run ended'],
  };
  for (const mode of ['loop', 'mute', 'deaf']) {
    await checkLoopTiming(mode, ({ out, pids, count, beside, report }) => {
      const marks = JSON.stringify(report.ended.marks);
      for (const pid of pids) assert.ok(!alive(pid), `${mode}: process ${pid} there has ended`);
      // and it goes on only up to 1.4 x 500 = 700: nobody waits 5 s for an answer
      assert.ok(count < 900, `${mode}, ${count} connections at the end: ${marks}`);
      assert.ok(beside, `${mode}: a process with the name of the test process that is not of the run goes on (review 151, L3)`);
      assert.deepStrictEqual(report.ended.marks.map(([, text]) => text), loopSteps[mode]);
      if (mode === 'mute') {
        assert.match(lastLine(out), /; the test that ran is not known\. /);
        assert.ok(report.ended.marks[1][2] >= 700 && report.ended.marks[1][2] === report.ended.marks[2][2], `the tests stood still again at 700 connections, and nothing came after it: ${marks}`);
      } else if (mode === 'deaf') {
        // `ps` gives no answer from the decision on: the agent uses its last process list, so the run ends all the same, and nothing of it stays there and stands still
        assert.match(lastLine(out), /the bound is 500; the test that ran: p\.ATest :: two\. /);
        assert.deepStrictEqual(report.ended.marks.map(([, text, number]) => [text, number === null]), loopSteps.deaf.map(text => [text, false]));
      }
    }, ({ decided, report: r }) => {
      // The loop of the stand-in opens 1,000 connections a second, 5 at a time. It stands still at the decision: the 0.3 s of `ps` add nothing (300 if the loop went on)
      if (mode !== 'deaf' && r.ended.marks[0][2] > decided + 100) {
        throw lateStepError(`${mode}: ${decided} connections at the decision, and the run stood still while the agent read the process list: ${JSON.stringify(r.ended.marks)}`);
      }
    });
  }
}, WINDOWS ? 'planned skip on Windows: the agent finds the processes of the run with `ps`; on Windows the stand-in ends by itself, so the test would show nothing. It runs in WSL and on the second machine' : '');

test('a loop that is not in the test process (review 151, L5): the build itself stands still at the decision, and all processes of the run end at once, without the 8 s that a build has else', async () => {
  await checkLoopTiming('outer', ({ out, pids, count, beside, report }) => {
    assert.match(lastLine(out), /the bound is 500; the connections came from a process of the run that is no test process \(the build, or a program that it started\)\. /);
    for (const pid of pids) assert.ok(!alive(pid), `process ${pid} there has ended`);
    assert.deepStrictEqual(report.ended.marks.map(([, text]) => text), ['the run stands still', 'the loop is not in the tests', 'all processes of the run ended']);
    // and the last process does not end at SIGTERM: with the 8 s for it this would be 120,000
    assert.ok(count < 20000 && beside, `${count} connections; a process that is not of the run goes on: ${beside}`);
  }, ({ decided, report: r }) => {
    // 15,000 connections a second here, 75 at a time. The build stood still at the decision: the 0.3 s of `ps` add nothing (4,500 if the loop went on)
    if (r.ended.marks[0][2] > decided + 900) {
      throw lateStepError(`${decided} connections at the decision: ${JSON.stringify(r.ended.marks)}`);
    }
  });
  // The connections of ANOTHER program go up (review 151, L4): the run ends too, but nobody takes the build for the loop: it ends as a build ends else, and the line does not name it
  fs.rmSync(PIDS, { force: true });
  const run = start(['--direct', '--most', '500'], { STUB: 'wait' });
  assert.ok(await until(() => fs.existsSync(PIDS)), run.out);
  const outside = spawn(process.execPath, [path.join(HERE, 'android', 'worker.js'), 'grow', '300'], { stdio: 'ignore' });   // not a process of the run
  try {
    const other = await run.end;
    assert.strictEqual(other.code, 3, other.out);
    assert.match(lastLine(other.out), /: \d+ TCP connections on that machine \(44 at the start of the run\), the bound is 500; no test ran at that time\. Planned: 4 tests\. /);
    assert.deepStrictEqual(reportOf(other.out).ended.marks.map(([, text]) => text), ['the run stands still', 'the tests ended without an answer', 'all processes of the run ended']);
    assert.ok(alive(outside.pid), 'the other program is not touched');
  } finally { outside.kill('SIGKILL'); for (const file of [COUNT, `${COUNT}.new`]) fs.rmSync(file, { force: true }); }   // our own child, by its handle
}, WINDOWS ? 'planned skip on Windows: the agent finds the processes of the run with `ps`; on Windows it finds none, so it cannot tell where the loop is. It runs in WSL and on the second machine' : '');

const NO_PS = WINDOWS ? 'planned skip on Windows: the agent finds the processes of the run with `ps`. It runs in WSL and on the second machine' : '';
/** The end of a test that made the number of connections or stopped the stand-in for ps, and left a process of the run: it ends here by its ID. */
const clean = pid => { for (const file of [COUNT, DEAF, PIDS, `${PIDS}.work`]) fs.rmSync(file, { force: true }); if (pid && alive(pid)) process.kill(pid, 'SIGKILL'); };

test('issue 197 (M1): a late first step and a missing step in the same attempt fail at once without a retry', async () => {
  const expected = ['the run stands still', 'the loop is not in the tests', 'all processes of the run ended'];
  const checkNonTiming = r => assert.deepStrictEqual(r.report.ended.marks.map(([, text]) => text), expected);
  const checkTiming = r => {
    if (r.report.ended.marks[0][2] > r.decided + 900) throw lateStepError(`late: ${r.report.ended.marks[0][2]} > ${r.decided + 900}`);
  };
  let calls = 0;
  await assert.rejects(
    checkLoopTiming('outer', checkNonTiming, checkTiming, 3, async () => {
      calls++;
      if (calls === 1) return { decided: 500, report: { ended: { marks: [[100, 'the run stands still', 1401], [200, 'all processes of the run ended', 1401]] } } };
      return { decided: 500, report: { ended: { marks: [[100, 'the run stands still', 500], [150, 'the loop is not in the tests', 500], [200, 'all processes of the run ended', 500]] } } };
    }),
    err => !err.lateFirstStep && err.code === 'ERR_ASSERTION',
  );
  assert.strictEqual(calls, 1, 'must fail on attempt 1 without retrying');
  // Control: when all non-timing checks pass and only the first step is late, it measures again and passes on attempt 2.
  let retries = 0;
  await checkLoopTiming('outer', checkNonTiming, checkTiming, 3, async () => {
    retries++;
    const first = retries === 1 ? 1401 : 500;
    return { decided: 500, report: { ended: { marks: [[100, 'the run stands still', first], [150, 'the loop is not in the tests', first], [200, 'all processes of the run ended', first]] } } };
  });
  assert.strictEqual(retries, 2, 'must retry once and pass on attempt 2');
});

test('issue 133 (review 151, N4 b): a process of the last list that is of the run no more at the decision goes on with its work: it is not left standing still', async () => {
  byHand();
  clean();
  let orphan = 0;
  try {
    const { kind, data, out } = await agentSays({ lookMs: 50 }, undefined, { STUB: 'orphan' });
    [, orphan] = JSON.parse(fs.readFileSync(PIDS, 'utf8'));
    assert.deepStrictEqual([kind, data.why], ['ended', '600 TCP connections on that machine (44 at the start of the run), the bound is 500'], out);
    const size = () => { try { return fs.statSync(`${PIDS}.work`).size; } catch (_) { return 0; } };
    const before = size();
    assert.ok(await until(() => size() > before + 3, 10), 'it writes on');
  } finally { clean(orphan); }
}, NO_PS);

test('issue 133 (review 151, N4 c): without a number of connections nobody lets the tests go on to ask them: no number is not "below the bound"', async () => {
  byHand();
  clean();
  let pids = [];
  try {
    const { kind, data, out } = await agentSays({ lookMs: 50 }, undefined, { STUB: 'loop' }, text => text.replace('function connections() {', 'let blind = false;\nfunction connections() {\n  if (blind) return null;')
      .replace("mark('the run stands still');", "mark('the run stands still'); blind = true;"));   // from the decision on
    pids = JSON.parse(fs.readFileSync(PIDS, 'utf8'));
    assert.deepStrictEqual([kind, data.marks.map(([, text]) => text)], ['ended', ['the run stands still', 'the tests ended without an answer', 'all processes of the run ended']], out);
    assert.ok(await until(() => !pids.some(alive), 10), 'the run has ended');
  } finally { clean(); }
}, NO_PS);

test('issue 140, L1: a process list that is older than 10 s gives no signal: its numbers can belong to other processes', async () => {
  byHand();
  clean();
  let [build, daemon] = [0, 0];
  try {
    const end = agentSays({ lookMs: 50 }, undefined, { STUB: 'wait' }, text => text.replace('Date.now() - listed < 10000', 'Date.now() - listed < 300'));
    assert.ok(await until(() => fs.existsSync(PIDS)));
    [build, daemon] = JSON.parse(fs.readFileSync(PIDS, 'utf8'));
    await pause(1500);   // the agent has a list with both
    fs.writeFileSync(DEAF, '');
    await pause(1500);
    fs.writeFileSync(COUNT, '600\n');
    assert.strictEqual((await end).kind, 'ended');
    assert.ok(await until(() => !alive(build), 10), 'our own child ends, through its handle');
    assert.ok(alive(daemon), 'no signal went to a number of the old list');
  } finally { clean(daemon); }
}, NO_PS);

test('while another call holds the lock there: INCOMPLETE with its process, and nothing starts', async () => {
  makeWorld();
  const lock = path.join(THERE, 'lock');
  fs.writeFileSync(lock, String(process.pid));
  await incomplete(['--wait', '0'], {}, new RegExp(`the second machine refused: busy: process ${process.pid} holds the lock of that machine \\(an Android run or a test tier: ONE test run at a time there\\)`));
  assert.deepStrictEqual(left(), ['lock'], 'no worktree was made, and the lock of the other call stays');
  fs.unlinkSync(lock);
});

test('work order 156: the lock is ONE file of that machine, whatever folder of the tools a caller names, and a tier of remote-run.js holds it in the same form', async () => {
  makeWorld();
  const lock = path.join(HOME, remote.SIGN[0], 'lock');   // the one place: beside the sign
  const tier = require('./remote-run.js').takeMachineLock(lock);   // the lock function of remote-run.js itself: this process is "the tier"
  try {
    assert.strictEqual(fs.readFileSync(lock, 'utf8'), String(process.pid));
    const other = await start(['--direct', '--wait', '0'], {}, HERE, SETTINGS2).end;   // a caller with another folder of the tools
    assert.strictEqual(other.code, 3, other.out);
    assert.match(lastLine(other.out), new RegExp(`the second machine refused: busy: process ${process.pid} holds the lock of that machine`));
    assert.doesNotMatch(other.out, /STUB ARGS|started there/);
    assert.deepStrictEqual([left(THERE2), fs.existsSync(path.join(THERE2, 'lock')), fs.readFileSync(lock, 'utf8')], [[], false, String(process.pid)], 'no worktree, no lock of its own in the other folder, and the lock of the tier stays');
  } finally { tier(); }
  assert.ok(!fs.existsSync(lock), 'the tier gives its lock back');
  const free = await start(['--direct'], {}, HERE, SETTINGS2).end;
  assert.strictEqual(free.code, 0, free.out);
  assert.deepStrictEqual([left(THERE2), left()], [[], []], 'after the run of the other folder no lock is left at the one place');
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
