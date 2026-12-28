/*
Status: COMPLETE
Purpose: Tests of watch-job.js (work order 94): the state file of a watched job, the exit code, a command that cannot start, the heartbeat, the name rules. No phone, no network.
Usage: node docs/shared-harness/test-watch-job.js
*/
'use strict';

const assert = require('assert');
const { EventEmitter } = require('events');
const fs = require('fs');
const os = require('os');
// work order 106 (issue #74): every temporary file and folder of this test goes below one folder that is removed when the test ends
const SCRATCH = require('fs').mkdtempSync(require('path').join(os.tmpdir(), 'scratch-'));
process.on('exit', () => { try { require('fs').rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js is removed by the runner */ } });
const path = require('path');
const { spawnSync } = require('child_process');
const { runJob, jobsDir, watchdogNotice, writeState, NAME } = require('./watch-job.js');

const SCRIPT = path.join(__dirname, 'watch-job.js');
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

function tmpEnv(extra = {}) {
  const dir = fs.mkdtempSync(path.join(SCRATCH, 'wj-test-'));
  return { dir, env: { ...process.env, WATCHDOG_DIR: dir, ...extra } };
}

function cli(env, ...args) {
  return spawnSync(process.execPath, [SCRIPT, ...args], { encoding: 'utf8', env });
}

const state = (dir, name) => JSON.parse(fs.readFileSync(path.join(dir, 'jobs', `${name}.json`), 'utf8'));

test('a command that succeeds: exit 0, the state says ended, the output passes through', () => {
  const { dir, env } = tmpEnv();
  const r = cli(env, 'ok-job', '--', process.execPath, '-e', "console.log('first');console.log('PASS all');");
  assert.strictEqual(r.status, 0, r.stderr);
  assert.ok(r.stdout.includes('PASS all'));
  const s = state(dir, 'ok-job');
  assert.strictEqual(s.status, 'ended');
  assert.strictEqual(s.exit, 0);
  assert.strictEqual(s.last_line, 'PASS all');
  assert.ok(s.started > 0 && s.ended >= s.started);
  assert.ok(fs.readFileSync(path.join(dir, 'jobs', 'ok-job.log'), 'utf8').includes('first'));
});

test('the exit code of the command is the exit code of the wrapper, and the last line comes from stderr too', () => {
  const { dir, env } = tmpEnv();
  const r = cli(env, 'bad-job', '--', process.execPath, '-e', "console.log('start');console.error('FAIL test_turn.py');process.exit(3);");
  assert.strictEqual(r.status, 3);
  const s = state(dir, 'bad-job');
  assert.strictEqual(s.exit, 3);
  assert.strictEqual(s.last_line, 'FAIL test_turn.py');
});

test('an unfinished last line (no newline) is the last line', () => {
  const { dir, env } = tmpEnv();
  cli(env, 'cut', '--', process.execPath, '-e', "process.stdout.write('no newline at the end');");
  assert.strictEqual(state(dir, 'cut').last_line, 'no newline at the end');
});

test('colour codes are not part of the last line', () => {
  const { dir, env } = tmpEnv();
  cli(env, 'colour', '--', process.execPath, '-e', "console.log('\\x1b[31mred\\x1b[0m text');");
  assert.strictEqual(state(dir, 'colour').last_line, 'red text');
});

test('a command that cannot start: exit 127 and a state that says why', () => {
  const { dir, env } = tmpEnv();
  const r = cli(env, 'nope', '--', 'definitely-not-a-command-94');
  assert.strictEqual(r.status, 127);
  const s = state(dir, 'nope');
  assert.strictEqual(s.status, 'ended');
  assert.strictEqual(s.exit, 127);
  assert.ok(s.last_line.startsWith('could not start'), s.last_line);
});

test('usage errors exit 2 and write no state', () => {
  const { dir, env } = tmpEnv();
  for (const args of [[], ['only-name'], ['name', 'cmd'], ['name', '--'], ['bad name', '--', 'node'], ['../x', '--', 'node'], ['a', 'b', '--', 'node']]) {
    assert.strictEqual(cli(env, ...args).status, 2, JSON.stringify(args));
  }
  assert.ok(!fs.existsSync(path.join(dir, 'jobs')), 'no state for a refused call');
});

test('the name rule', () => {
  for (const ok of ['merge-92', 'a', 'full.check_2']) assert.ok(NAME.test(ok), ok);
  for (const bad of ['', '-x', '.x', 'a b', 'a/b', 'a'.repeat(65)]) assert.ok(!NAME.test(bad), bad);
});

test('a fake child: running state while it runs, a heartbeat, ended state with the signal', async () => {
  const { dir, env } = tmpEnv({ WATCH_JOB_BEAT_S: '0.01' });
  const child = new EventEmitter();
  child.stdout = new EventEmitter();
  child.stderr = new EventEmitter();
  let tick = 1000;
  const done = runJob('fake', ['x', 'y'], { env, now: () => tick++, spawn: () => child });
  const first = state(dir, 'fake');
  assert.strictEqual(first.status, 'running');
  assert.strictEqual(first.command, 'x y');
  assert.strictEqual(first.exit, null);
  const seen = first.beat;
  for (let i = 0; i < 200 && state(dir, 'fake').beat === seen; i += 1) await new Promise(r => setTimeout(r, 10));   // until the heartbeat rewrote the file (a condition, not a time)
  assert.ok(state(dir, 'fake').beat > seen, 'the heartbeat rewrote the state');
  assert.strictEqual(state(dir, 'fake').status, 'running');
  child.stdout.emit('data', Buffer.from('line one\nline two\n'));
  child.emit('close', null, 'SIGTERM');
  const final = await done;
  assert.strictEqual(final.status, 'ended');
  assert.strictEqual(final.signal, 'SIGTERM');
  assert.strictEqual(final.exit, 128);
  assert.strictEqual(final.last_line, 'line two');
  assert.strictEqual(state(dir, 'fake').status, 'ended');
});

test('issue 176: a child that cannot start tells it two times (`error`, then `close` with -2): the first one counts, also when the log is still open', async () => {
  const { dir, env } = tmpEnv();
  const child = Object.assign(new EventEmitter(), { stdout: new EventEmitter(), stderr: new EventEmitter() });
  const done = runJob('late', ['x'], { env, spawn: () => child });
  child.emit('error', new Error('spawn x ENOENT'));
  child.emit('close', -2, null);
  const final = await done;
  assert.deepStrictEqual([final.exit, final.last_line, state(dir, 'late').exit], [127, 'could not start: spawn x ENOENT', 127]);
});

test('the state file is written whole (no temporary file stays)', () => {
  const { dir, env } = tmpEnv();
  cli(env, 'clean', '--', process.execPath, '-e', '0');
  assert.deepStrictEqual(fs.readdirSync(path.join(dir, 'jobs')).sort(), ['clean.json', 'clean.log']);
  assert.ok(jobsDir({ WATCHDOG_DIR: 'X' }).replace(/\\/g, '/').endsWith('X/jobs'));
});

// work order 113 (issue #29): a job that starts while the watchdog does not run says so on stderr
const beatFile = (dir, data) => fs.writeFileSync(path.join(dir, 'heartbeat.json'), JSON.stringify(data));

test('watchdogNotice: no file, unreadable, ended, stale and fresh', () => {
  const { dir, env } = tmpEnv();
  assert.ok(/WATCHDOG NOT RUNNING: no heartbeat/.test(watchdogNotice(env, 1000)));
  fs.writeFileSync(path.join(dir, 'heartbeat.json'), '{not json');
  assert.ok(/WATCHDOG NOT RUNNING: no heartbeat/.test(watchdogNotice(env, 1000)));
  beatFile(dir, { pid: 1 });
  assert.ok(/not readable/.test(watchdogNotice(env, 1000)));
  beatFile(dir, { beat: 990, ended: 'the STOP file' });
  assert.ok(/it stopped \(the STOP file\)/.test(watchdogNotice(env, 1000)));
  beatFile(dir, { beat: 800, ended: null });
  const stale = watchdogNotice(env, 1000);
  assert.ok(/last poll was 200 s ago \(limit 120 s\)/.test(stale), stale);
  assert.ok(/watchdog\.py --status/.test(stale));
  beatFile(dir, { beat: 900, ended: null });
  assert.strictEqual(watchdogNotice(env, 1000), null);                                   // 100 s: alive
  assert.ok(/limit 50 s/.test(watchdogNotice({ ...env, WATCHDOG_STALE_S: '50' }, 1000)));
});

test('a job without a watchdog: one notice on stderr, not in the job log, and the job still runs', () => {
  const { dir, env } = tmpEnv();
  const r = cli(env, 'nodog', '--', process.execPath, '-e', "console.log('PASS body')");
  assert.strictEqual(r.status, 0);
  assert.strictEqual(r.stderr.split('WATCHDOG NOT RUNNING').length - 1, 1, r.stderr);
  assert.ok(r.stdout.includes('PASS body'));
  assert.ok(!fs.readFileSync(path.join(dir, 'jobs', 'nodog.log'), 'utf8').includes('WATCHDOG'));
  assert.strictEqual(state(dir, 'nodog').exit, 0);
});

test('a job with a fresh heartbeat of the watchdog prints no notice', () => {
  const { dir, env } = tmpEnv();
  beatFile(dir, { beat: Math.round(Date.now() / 1000), ended: null });
  const r = cli(env, 'withdog', '--', process.execPath, '-e', '0');
  assert.strictEqual(r.status, 0);
  assert.ok(!r.stderr.includes('WATCHDOG'), r.stderr);
});

// work order 156 (issue #133): the wrapper died two times on 2026-12-25 when the rename of its state file failed. On Windows a rename fails while another process has the file open.
const denied = () => { throw Object.assign(new Error('EPERM: operation not permitted, rename'), { code: 'EPERM' }); };
const jobFiles = dir => fs.readdirSync(path.join(dir, 'jobs')).sort();

test('work order 156: a rename of the state file that fails never ends the wrapper: the heartbeat is left out with ONE warning, the job goes on, and its end is in the file', async () => {
  const { dir, env } = tmpEnv({ WATCH_JOB_BEAT_S: '0.01' });
  const child = new EventEmitter();
  child.stdout = new EventEmitter();
  child.stderr = new EventEmitter();
  const warnings = [];
  let [held, tries] = [false, 0];   // held: another process has the file open
  const rename = (from, to) => { tries += 1; if (held) denied(); fs.renameSync(from, to); };
  const done = runJob('held', ['x'], { env, spawn: () => child, rename, waitMs: [40, 80], warn: line => warnings.push(line) });
  assert.strictEqual(state(dir, 'held').status, 'running');
  held = true;
  const from = tries;
  for (let i = 0; i < 1000 && (tries < from + 6 || !warnings.length); i += 1) await new Promise(r => setTimeout(r, 10));   // until some heartbeats met the rename that fails (a condition, not a time)
  assert.ok(tries >= from + 6, 'the heartbeat tried the rename again and again');
  assert.match(warnings[0], /^WATCH_JOB WARNING: the state file .*held\.json could not be written \(EPERM: .*\); this heartbeat is left out, the job goes on$/);
  assert.deepStrictEqual([state(dir, 'held').status, jobFiles(dir)], ['running', ['held.json', 'held.log']], 'the file still holds a whole state, and no temporary file stays');
  child.stdout.emit('data', Buffer.from('the last line\n'));
  child.emit('close', 3, null);   // the job ends while the file is still held
  const final = await done;
  assert.deepStrictEqual([final.status, final.exit, final.last_line], ['ended', 3, 'the last line']);
  const saved = state(dir, 'held');
  assert.deepStrictEqual([saved.status, saved.exit, saved.last_line], ['ended', 3, 'the last line'], 'the end of the job is in the file (written into the file itself)');
  assert.deepStrictEqual([warnings.length, jobFiles(dir)], [1, ['held.json', 'held.log']], 'one warning for the whole job');
});

test('issue 140: a log that cannot be written never ends the wrapper: ONE warning, the job goes on, and its end is in the state file', async () => {
  const { dir, env } = tmpEnv();
  fs.mkdirSync(path.join(dir, 'jobs', 'no-log.log'), { recursive: true });   // a folder stands at the place of the log
  const said = [];
  const child = new EventEmitter();
  child.stdout = new EventEmitter();
  child.stderr = new EventEmitter();
  const run = runJob('no-log', ['x'], { env, spawn: () => child, warn: text => said.push(text) });
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  await wait(300);
  for (const word of ['one\n', 'two\n']) { child.stdout.emit('data', Buffer.from(word)); await wait(50); }
  child.emit('close', 0, null);
  assert.strictEqual((await run).exit, 0);
  for (let n = 0; n < 100 && !said.length; n++) await wait(50);   // the error of the log comes at its opening, on Windows at the first write: without a listener it ends this process
  const s = state(dir, 'no-log');
  assert.deepStrictEqual([s.status, s.exit, s.last_line], ['ended', 0, 'two']);
  assert.strictEqual(said.length, 1, said.join(' | '));
  assert.match(said[0], /^WATCH_JOB WARNING: the log .*no-log\.log cannot be written \(E[A-Z]+\); the job goes on/);
});

test('work order 156: writeState never throws: a rename that works at the second try, one that never works, a folder that is gone', () => {
  const { dir } = tmpEnv();
  const file = path.join(dir, 'state.json');
  assert.strictEqual(writeState(file, { n: 1 }), '');
  let fails = 2;
  const twice = (from, to) => { if (fails-- > 0) denied(); fs.renameSync(from, to); };
  assert.strictEqual(writeState(file, { n: 2 }, { rename: twice }), '');
  assert.deepStrictEqual([JSON.parse(fs.readFileSync(file, 'utf8')), fails], [{ n: 2 }, -1], 'the third try wrote it');
  assert.match(writeState(file, { n: 3 }, { rename: denied, waitMs: 60 }), /^EPERM: /);
  assert.deepStrictEqual([JSON.parse(fs.readFileSync(file, 'utf8')), fs.readdirSync(dir)], [{ n: 2 }, ['state.json']], 'a heartbeat that could not be written leaves the old whole state, and no temporary file');
  assert.strictEqual(writeState(file, { n: 4 }, { rename: denied, waitMs: 60, last: true }), '');
  assert.deepStrictEqual([JSON.parse(fs.readFileSync(file, 'utf8')), fs.readdirSync(dir)], [{ n: 4 }, ['state.json']], 'the last state goes into the file itself');
  const gone = path.join(dir, 'no-such-folder', 'state.json');
  for (const last of [false, true]) assert.match(writeState(gone, { n: 5 }, { waitMs: 0, last }), /^ENOENT: /);
});

test('work order 156: the whole wrapper with a state file that can never be written: the job runs, its exit code stays, and the warning says that the end is not in the file', () => {
  const { dir, env } = tmpEnv();
  fs.mkdirSync(path.join(dir, 'jobs', 'blocked.json'), { recursive: true });   // a folder where the state file belongs: no rename and no write can put a file there
  const r = cli(env, 'blocked', '--', process.execPath, '-e', "console.log('it ran'); process.exit(4)");
  assert.strictEqual(r.status, 4, r.stderr);
  assert.ok(r.stdout.includes('it ran'));
  assert.match(r.stderr, /^WATCH_JOB WARNING: the state file .*blocked\.json could not be written \(\w+: .*\); this heartbeat is left out, the job goes on$/m);
  assert.match(r.stderr, /^WATCH_JOB WARNING: the state file .*blocked\.json could not be written \(\w+: .*\); the END of this job is NOT in it: the watchdog cannot report it$/m);
  assert.doesNotMatch(r.stderr, /at .*watch-job\.js:\d+/, 'no stack of an exception');
  assert.deepStrictEqual(jobFiles(dir), ['blocked.json', 'blocked.log']);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`PASS ${name}`); } catch (error) { failed += 1; console.error(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(`${tests.length - failed}/${tests.length} passed`);
  process.exit(failed ? 1 : 0);
})();
