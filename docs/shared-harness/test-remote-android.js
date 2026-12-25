/*
Status: COMPLETE
Purpose: Tests of remote-android.js (work order 146, issue #124). The main point: only a whole result of THIS run of THIS commit is a PASS. Everything else is FAIL or INCOMPLETE.
         The verdict is tested with made-up results. The whole way of a commit is tested with a stand-in for ssh, which runs the command in a folder of this machine that plays the
         home folder there, and with a stand-in for the Gradle wrapper in the commit. No network, no Gradle, no phone.
         NOT tested on Windows: that the agent ends the Gradle processes after a lost connection (it reads `ps`). There the stand-in ends by itself; elsewhere only the agent can end it.
Usage: node docs/shared-harness/test-remote-android.js [TEXT]      TEXT: only the tests with this text in their name
*/
'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const remote = require('./remote-android.js');
const { androidStep } = require('./harness-check.js');

const ROOT = path.resolve(__dirname, '..', '..');
const WINDOWS = process.platform === 'win32';
const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'remote-android-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const tests = [];
const test = (name, fn) => tests.push([name, fn]);
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const lastLine = out => out.trim().split(/\r?\n/).pop();

// ---- the verdict -----------------------------------------------------------------------------------------------------------------
const COMMIT = 'a'.repeat(40);
const LIVE = `${remote.SKIPPED_ON_THE_PC_TOO[0]} :: plays`;
const PLAN = ['p.ATest :: one', 'p.ATest :: two', LIVE];
const STARTED = Date.parse('2026-12-25T10:00:00.000Z');
/** A result file of Gradle: suite('p.ATest', {one: '', two: '<skipped/>'}). */
function suite(name, cases, { count = Object.keys(cases).length, at = '2026-12-25T10:00:05.123Z' } = {}) {
  const rows = Object.entries(cases).map(([test, body]) => `  <testcase name="${test}" classname="${name}" time="0.5"${body ? `>\n    ${body}\n  </testcase>` : '/>'}`);
  return `<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="${name}" tests="${count}" skipped="0" failures="0" errors="0" timestamp="${at}" time="1.0">\n  <properties/>\n${rows.join('\n')}\n  <system-out><![CDATA[]]></system-out>\n</testsuite>\n`;
}
const FAILURE = '<failure message="java.lang.AssertionError: expected:&lt;1&gt; but was:&lt;2&gt;" type="java.lang.AssertionError">trace</failure>';
const live = suite(remote.SKIPPED_ON_THE_PC_TOO[0], { plays: '<skipped/>' });
const good = (change = {}) => ({ exit: 0, folder: 'runs/x', commit: COMMIT, dirty: [], jdk: '17.0.12', own: [], started: STARTED, seconds: 44, load: [], apk: null, xml: { 'app/a.xml': suite('p.ATest', { one: '', two: '' }), 'app/l.xml': live }, ...change });
const judge = (answer, { build = false, plan = PLAN, output = '' } = {}) => remote.judge({ commit: COMMIT, build, plan }, answer, output);
const wrong = (task, last) => `> Task ${task} FAILED\n\nFAILURE: Build failed with an exception.\n\n* What went wrong:\nExecution failed for task '${task}'.\n> A worker had a problem\n   > ${last}\n\n* Try:\n> Run with --scan\n`;

test('PASS: every planned test has its result; the line names the second machine, the count and that this is no merge check', () => {
  const { code, line, tests: rows } = judge(good());
  assert.strictEqual(code, 0);
  assert.strictEqual(line, 'REMOTE_ANDROID PASS (tests, second machine) of aaaaaaaaaaaa: 2 of 3 planned tests passed, 1 skipped as on the PC, 44 s. An early check, NOT the merge check');
  assert.deepStrictEqual(rows.map(t => [t.key, t.status, t.seconds]), [['p.ATest :: one', 'passed', 0.5], ['p.ATest :: two', 'passed', 0.5], [LIVE, 'skipped', 0.5]]);
  assert.match(judge(good({ apk: { bytes: 5, sha256: 'x' } }), { build: true }).line, /^REMOTE_ANDROID PASS \(tests and debug APK, second machine\)/);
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
    [good(a({ one: '', two: '<skipped/>' })), /1 tests were skipped there and run on the PC: p\.ATest :: two/],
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
  assert.match(judge(good(), { plan: [LIVE] }).line, /INCOMPLETE.*does not find in the commit/);
  assert.match(judge(good({ xml: { l: live } }), { plan: [LIVE] }).line, /INCOMPLETE.*: no test passed\./, 'as in harness-check.js: a run without a test is no pass');
  for (const apk of [null, undefined, { bytes: 0 }]) assert.match(judge(good({ apk }), { build: true }).line, /INCOMPLETE \(tests and debug APK, second machine\).*there is no debug APK/);
});

test('a failed test is FAIL, whatever Gradle said; not on another commit or in a changed tree', () => {
  const xml = { 'app/a.xml': suite('p.ATest', { one: '', two: FAILURE }), 'app/l.xml': live };
  for (const exit of [1, 0]) {
    const { code, line, tests: rows } = judge(good({ xml, exit }));
    assert.deepStrictEqual([code, line], [1, 'REMOTE_ANDROID FAIL (tests, second machine) of aaaaaaaaaaaa: 1 of 3 planned tests failed: p.ATest :: two']);
    assert.strictEqual(rows[1].message, 'java.lang.AssertionError: expected:<1> but was:<2>');
  }
  assert.match(judge(good({ xml: { a: xml['app/a.xml'] }, exit: 1 })).line, /FAIL .*: p\.ATest :: two; and not complete: 1 planned tests have no result/);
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

test('the real test sources of this commit: every @Test has a name, and the class that may skip is one of them', () => {
  const plan = remote.plannedTests('HEAD');
  const lines = spawnSync('git', ['-C', ROOT, 'grep', '-hE', '^[[:space:]]*@Test([^[:alnum:]_]|$)', 'HEAD', '--', 'android/*/src/test*'], { encoding: 'utf8' }).stdout.split('\n').filter(Boolean).length;
  assert.strictEqual(plan.length, lines);
  assert.ok(plan.length >= 259, 'the number on master when this test was written');
  for (const name of remote.SKIPPED_ON_THE_PC_TOO) assert.ok(plan.some(key => key.startsWith(`${name} :: `)), name);
});

// ---- the parts -------------------------------------------------------------------------------------------------------------------
test('the wrapper gets the options and tasks of harness-check.js --android, and the JDK is the one of android/README.md', () => {
  const step = androidStep({ JAVA_HOME: 'jdk' })[2];
  assert.deepStrictEqual(remote.gradleArgs(true), step.slice(step.indexOf('org.gradle.wrapper.GradleWrapperMain') + 1));
  assert.deepStrictEqual(remote.gradleArgs(false), remote.gradleArgs(true).filter(word => word !== 'assembleDebug'));
  assert.match(fs.readFileSync(path.join(ROOT, 'android', 'README.md'), 'utf8'), /^\| JDK \| 17 \|/m);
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
  for (const argv of [['--jobs', '3'], ['a', 'b'], ['--wait'], ['--wait', 'x'], ['--config', '--build']]) assert.throws(() => remote.parse(argv), remote.Refused, argv.join(' '));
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
const HERE = path.join(SCRATCH, 'here');
const WATCH = path.join(SCRATCH, 'watch');
const SETTINGS = path.join(SCRATCH, 'settings.json');
const PIDS = path.join(SCRATCH, 'pids');

// `ssh [-o X]... HOST COMMAND`. SSH_MODE: `down` never connects. `cut` ends in the middle of the tests (its pipes close, as when a connection breaks). `deaf` passes no sign of life on.
// `damaged` and `mute` start nothing there: one gives half a result, the other no answer until its input ends.
const FAKE_SSH = `
const { spawn } = require('child_process');
const args = process.argv.slice(2);
while (args[0] === '-o') args.splice(0, 2);
const mode = process.env.SSH_MODE;
if (args.shift() !== 'second' || mode === 'down') { console.error('ssh: Connection refused'); process.exit(255); }
const agent = /from\\("([^"]+)"/.exec(args.join(' '));   // the program of the call; the command of git has none
if (agent && mode === 'damaged') {
  const [, nonce] = /"nonce":"(\\w+)"/.exec(require('zlib').gunzipSync(Buffer.from(agent[1], 'base64')).toString());
  console.log('@@REMOTE-ANDROID ' + nonce + ' result {"gz":"H4sIAAAA"}');
} else if (agent && mode === 'mute') process.stdin.on('end', () => process.exit(0)).resume();
else {
  const child = spawn(${JSON.stringify(findBash())}, ['-c', args.join(' ')], { cwd: ${JSON.stringify(HOME)}, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, HOME: ${JSON.stringify(HOME)} } });
  if (!(agent && mode === 'deaf')) process.stdin.pipe(child.stdin);
  child.stdin.on('error', () => {});
  child.stderr.on('data', chunk => process.stderr.write(chunk));
  child.stdout.on('data', chunk => { process.stdout.write(chunk); if (agent && mode === 'cut' && chunk.includes('IN THE MIDDLE')) process.exit(255); });
  child.on('close', code => process.exit(code === null ? 255 : code));
}
`;
// The stand-in for Gradle in the commit. STUB: what goes wrong. `wait` has a child in a session of its own, as Gradle has.
const STUB = `
const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const mode = process.env.STUB;
const root = path.resolve(__dirname, '..');
console.log('STUB ARGS ' + JSON.stringify(process.argv.slice(2)) + ' in ' + root + path.sep + 'android');
const life = process.platform === 'win32' ? 2000 : 300000;   // elsewhere: longer than the test waits, so only the agent can end it in time
if (mode === 'wait') {
  const daemon = spawn(process.execPath, ['-e', 'setTimeout(() => {}, ' + life + ')'], { detached: true, stdio: 'ignore' });
  fs.writeFileSync(${JSON.stringify(PIDS)}, JSON.stringify([process.pid, daemon.pid]));
  console.log('@@REMOTE-ANDROID 0123456789abcdef result {"gz":"the result of another call"}');
  console.log('IN THE MIDDLE');
  setTimeout(() => {}, life);
} else {
  const folder = path.join(root, 'android', 'app', 'build', 'test-results', 'testDebugUnitTest');
  fs.mkdirSync(folder, { recursive: true });
  fs.writeFileSync(path.join(folder, 'TEST-a.xml'), '<testsuite name="p.ATest" tests="1" timestamp="' + new Date().toISOString() + '" hostname="secret-host"><testcase name="one" classname="p.ATest" time="0.1"/></testsuite>');
  if (process.argv.includes('assembleDebug')) { const out = path.join(root, 'android/app/build/outputs/apk/debug'); fs.mkdirSync(out, { recursive: true }); fs.writeFileSync(path.join(out, 'app-debug.apk'), 'apk'); }
  if (mode === 'changed') { fs.writeFileSync(path.join(root, 'left.txt'), 'x'); spawnSync('git', ['-C', root, 'checkout', '--quiet', '--detach', 'HEAD~1']); }
  console.log('BUILD SUCCESSFUL');
}
`;
const write = (file, text) => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); };
const git = (dir, ...args) => { const r = spawnSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' }); assert.strictEqual(r.status, 0, `${args.join(' ')}: ${r.stderr}`); return r.stdout.trim(); };
const slashes = file => file.split(path.sep).join('/');

/** This machine (HERE, two commits on the branch wo/t1) and the folder of the tools there. One pair for all tests below; the first of them makes it. */
function makeWorld() {
  if (fs.existsSync(HERE)) return;
  const shared = path.join(HERE, 'docs', 'shared-harness');
  for (const name of ['remote-android.js', 'watch-job.js']) write(path.join(shared, name), fs.readFileSync(path.join(__dirname, name)));
  write(path.join(HERE, 'android', 'gradlew'), `exec "${slashes(process.execPath)}" "$(dirname "$0")/stub.js" "$@"\n`);
  write(path.join(HERE, 'android', 'stub.js'), STUB);
  write(path.join(HERE, 'android', '.gitignore'), 'build/\n');
  write(path.join(HERE, 'android', 'app', 'src', 'test', 'kotlin', 'ATest.kt'), 'package p\nimport org.junit.Test\nclass ATest { @Test fun one() {} }\n');
  git(HERE, 'init', '-q', '-b', 'wo/t1');
  for (const n of [1, 2]) { write(path.join(HERE, 'work.txt'), String(n)); git(HERE, 'add', '-A'); git(HERE, 'commit', '-q', '-m', `work ${n}`); }
  write(path.join(THERE, 'jdk', 'release'), 'JAVA_VERSION="17.0.9"\n');
  write(path.join(THERE, 'env.sh'), `export JAVA_HOME="${slashes(path.join(THERE, 'jdk'))}" GRADLE_USER_HOME="${slashes(path.join(THERE, 'gradle'))}"\nNODE="${slashes(process.execPath)}"\n`);
  fs.mkdirSync(path.join(THERE, 'runs'));
  git(THERE, 'init', '-q', '--bare', 'repo.git');
  write(path.join(SCRATCH, 'fake-ssh.js'), FAKE_SSH);
  write(SETTINGS, JSON.stringify({ host: 'second', ssh: [process.execPath, path.join(SCRATCH, 'fake-ssh.js')] }));
}
/** One call: {code, out}. */
const call = (args = [], env = {}) => new Promise(resolve => {
  const child = spawn(process.execPath, [path.join(HERE, 'docs', 'shared-harness', 'remote-android.js'), ...args, '--config', SETTINGS, '--beat', '0.3'], { cwd: HERE, env: { ...process.env, WATCHDOG_DIR: WATCH, SSH_MODE: '', STUB: '', ...env } });
  let out = '';
  for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => { out += chunk; });
  child.on('close', code => resolve({ code, out }));
});
const left = () => [...fs.readdirSync(path.join(THERE, 'runs')), ...(fs.existsSync(path.join(THERE, 'lock')) ? ['lock'] : [])];
const alive = pid => { try { process.kill(pid, 0); return true; } catch (error) { return error.code === 'EPERM'; } };
async function until(fn, seconds = 120) { for (const end = Date.now() + seconds * 1000; Date.now() < end && !fn();) await pause(100); return fn(); }

test('a whole call: a watched job, the commit without GitHub and without a branch there, the results here, nothing left there', async () => {
  makeWorld();
  const commit = git(HERE, 'rev-parse', 'HEAD');
  const { code, out } = await call(['HEAD', '--build']);
  assert.strictEqual(code, 0, out);
  assert.match(lastLine(out), new RegExp(`^REMOTE_ANDROID PASS \\(tests and debug APK, second machine\\) of ${commit.slice(0, 12)}: 1 of 1 planned tests passed, 0 skipped as on the PC, \\d+ s\\. An early check, NOT the merge check$`));
  assert.ok(out.includes(`STUB ARGS ${JSON.stringify(remote.gradleArgs(true))}`), out);
  if (!WINDOWS) assert.match(out, / in android$/m, 'the output has paths of the repository, without the folder there');
  assert.strictEqual(git(path.join(THERE, 'repo.git'), 'for-each-ref', '--format=%(refname) %(objectname)'), `refs/remote-android/t1 ${commit}`);
  assert.deepStrictEqual(left(), []);
  const job = JSON.parse(fs.readFileSync(path.join(WATCH, 'jobs', 'remote-android-t1.json'), 'utf8'));
  assert.deepStrictEqual([job.status, job.exit, job.last_line === lastLine(out)], ['ended', 0, true]);
  const text = fs.readFileSync(/^REPORT: (.*)$/m.exec(out)[1].trim(), 'utf8');
  const report = JSON.parse(text);
  assert.deepStrictEqual([report.code, report.commit, report.apk.bytes, report.tests], [0, commit, 3, [{ key: 'p.ATest :: one', className: 'p.ATest', seconds: 0.1, status: 'passed', message: '' }]]);
  assert.ok(!(text + out).includes('secret-host'), 'the host name in the result files of Gradle stays there');
});

/** A call without a result that counts: exit 3 and its reason in the last line. Returns the report. */
async function incomplete(args, env, words) {
  const { code, out } = await call(['--direct', ...args], env);
  assert.strictEqual(code, 3, out);
  assert.match(lastLine(out), /^REMOTE_ANDROID INCOMPLETE \(tests, second machine\) of [0-9a-f]{12}: .*Planned: 1 tests\. Not a pass and not a failure$/);
  assert.match(lastLine(out), words);
  assert.doesNotMatch(out, /REMOTE_ANDROID (PASS|FAIL)/);
  return JSON.parse(fs.readFileSync(/^REPORT: (.*)$/m.exec(out)[1].trim(), 'utf8'));
}

test('a tree that changed there and another commit there: INCOMPLETE after "BUILD SUCCESSFUL", and the changed tree stays for a look', async () => {
  makeWorld();
  const settings = path.join(THERE, 'gradle', 'gradle.properties');
  write(settings, 'org.gradle.caching=true\n');
  const report = await incomplete([], { STUB: 'changed' }, /the tree there was at another commit/);
  fs.unlinkSync(settings);
  assert.deepStrictEqual([report.exit, report.commit, report.dirty, report.own], [0, git(HERE, 'rev-parse', 'HEAD~1'), ['?? left.txt'], ['gradle.properties']]);
  assert.deepStrictEqual(left(), [path.basename(report.folder)]);
  git(path.join(THERE, 'repo.git'), 'worktree', 'remove', '--force', path.join(THERE, report.folder));
});

test('no connection, a damaged result and a call over its limit are INCOMPLETE', async () => {
  makeWorld();
  await incomplete([], { SSH_MODE: 'down' }, /the commit could not be sent \(git push, exit 128/);
  await incomplete([], { SSH_MODE: 'damaged' }, /the result is damaged/);
  await incomplete(['--limit', '0.02'], { SSH_MODE: 'mute' }, /no result within 0\.02 minutes/);
});

test('a connection that breaks in the middle of the tests, and one that is silent: INCOMPLETE, and the run there ends with all its processes', async () => {
  makeWorld();
  for (const [args, mode] of [[['--silence', '600'], 'cut'], [['--silence', '1', '--limit', '1'], 'deaf']]) {
    fs.rmSync(PIDS, { force: true });
    await incomplete(args, { STUB: 'wait', SSH_MODE: mode }, /the connection ended before the result came \(ssh: exit (255|1)\)/);
    if (fs.existsSync(PIDS)) for (const pid of JSON.parse(fs.readFileSync(PIDS, 'utf8'))) assert.ok(await until(() => !alive(pid)), `process ${pid} there has ended`);
    assert.ok(await until(() => !left().length), `lock and worktree are gone: ${left()}`);
  }
});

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
  let failed = 0;
  const wanted = tests.filter(([name]) => name.includes(process.argv[2] || ''));
  for (const [name, fn] of wanted) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  const good = wanted.length > 0 && !failed;
  console.log(`REMOTE_ANDROID_TEST ${good ? 'PASS' : 'FAIL'} ${wanted.length - failed}/${wanted.length}${wanted.length < tests.length ? ` (of ${tests.length})` : ''}`);
  process.exitCode = good ? 0 : 1;
})();
