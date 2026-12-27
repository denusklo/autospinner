/*
Status: COMPLETE
Purpose: runs a long command as a WATCHED background job (work order 94, issue #29). The pane watchdog (docs/shared-harness/watchdog/) tells the commander when the job ended:
         `job NAME ended: exit N, last line ...`. On 2026-12-16 the full check after the merges of orders 90, 91 and 92 ended unseen.
Usage:   node docs/shared-harness/watch-job.js NAME -- COMMAND [ARGS...]
         NAME: letters, digits, dot, dash, underscore (at most 64). The command is started without a shell (give `node`, `python`, `git` and their arguments).
State:   DIR/jobs/NAME.json {name, command, cwd, wrapper_pid, started, beat, status: running|ended, exit, signal, last_line, ended} (epoch seconds), DIR/jobs/NAME.log (all output).
         A write of the state that fails (another process has the file open: the rename fails on Windows) never ends the wrapper (work order 156): see writeState.
         DIR is $WATCHDOG_DIR (default C:/tmp/watchdog, the watchdog's own folder). The file is rewritten every WATCH_JOB_BEAT_S seconds (default 20) as a heartbeat: the watchdog
         reports a running job whose heartbeat stopped (the wrapper was killed).
Output:  the command's output goes through unchanged (stdout and stderr); the exit code of this wrapper is the exit code of the command (127: it could not start; 128+n: a signal).
         Start it with `&` or in a pane of its own: the commander is told when it ends, whoever looks at it.
Notice:  at its start (not in the job's log) the wrapper reads DIR/heartbeat.json of the watchdog (work order 113, issue #29). No file, a file of a watchdog that ended, or a beat older
         than WATCHDOG_STALE_S (default 120) gives one line on stderr: `WATCHDOG NOT RUNNING ...`. The job starts anyway; nobody would be told when it ends, so look at the job yourself
         or start the watchdog (`bash docs/shared-harness/watchdog/watchdog.sh &` from the commander pane).
Nothing here touches the phone.
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');

const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

function jobsDir(env = process.env) {
  return path.join(env.WATCHDOG_DIR || 'C:/tmp/watchdog', 'jobs');
}

const nap = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);

/**
 * Write a state file atomically (a temporary file, then a rename): the watchdog never reads half a file.
 * It NEVER throws (work order 156, issue #133): on Windows the rename fails (EPERM, EBUSY, EACCES) while another process has the file open, and the watchdog and the commander
 * read it at any moment. The wrapper died of this two times on 2026-12-25, in the middle of its job. Now the rename is tried again for `waitMs`. After that a heartbeat is left out
 * (the next one writes again), and the LAST state of a job (`last`) is written into the file itself: the end of a job is not lost.
 * Returns '' when the state is in the file, else why it is not. `rename`: tests only.
 */
function writeState(file, state, { waitMs = 300, last = false, rename = fs.renameSync } = {}) {
  const temporary = `${file}.${process.pid}.tmp`;
  const text = JSON.stringify(state);
  let why = '';
  try {
    fs.writeFileSync(temporary, text);
    for (const end = Date.now() + waitMs; ;) {
      try { rename(temporary, file); return ''; } catch (error) { why = `${error.code || 'error'}: ${error.message}`; }
      if (Date.now() >= end) break;
      nap(25);
    }
  } catch (error) { why = `${error.code || 'error'}: ${error.message}`; }
  try { fs.unlinkSync(temporary); } catch (_) { /* it was never written */ }
  if (last) try { fs.writeFileSync(file, text); return ''; } catch (error) { why = `${error.code || 'error'}: ${error.message}`; }
  return why;
}

/** Work order 113: a line of text when the watchdog does not run (no heartbeat, ended, or stale), else null. `now` is in epoch seconds. */
function watchdogNotice(env = process.env, now = Date.now() / 1000) {
  const dir = path.dirname(jobsDir(env));
  const limit = Number(env.WATCHDOG_STALE_S || 120);
  let beat;
  try {
    beat = JSON.parse(fs.readFileSync(path.join(dir, 'heartbeat.json'), 'utf8'));
  } catch (_) {
    return `WATCHDOG NOT RUNNING: no heartbeat in ${dir}; nobody will be told when this job ends. Start it from the commander pane: bash docs/shared-harness/watchdog/watchdog.sh &`;
  }
  if (!beat || typeof beat.beat !== 'number') return `WATCHDOG NOT RUNNING: the heartbeat file in ${dir} is not readable; nobody will be told when this job ends.`;
  if (beat.ended) return `WATCHDOG NOT RUNNING: it stopped (${beat.ended}); nobody will be told when this job ends. Start it from the commander pane: bash docs/shared-harness/watchdog/watchdog.sh &`;
  const age = Math.round(now - beat.beat);
  if (age > limit) return `WATCHDOG NOT RUNNING: its last poll was ${age} s ago (limit ${limit} s); it was killed or hangs, so nobody will be told when this job ends. Check: python docs/shared-harness/watchdog/watchdog.py --status`;
  return null;
}

const ANSI = /\x1b\[[0-9;?]*[A-Za-z]/g;

/** Runs the command; resolves with the final state. `spawnFn` and `now` are replaceable for tests. */
function runJob(name, command, options = {}) {
  const env = options.env || process.env;
  const dir = jobsDir(env);
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, `${name}.json`);
  const log = fs.createWriteStream(path.join(dir, `${name}.log`), { flags: 'a' });
  // A log that cannot be written (a full disk, a folder with that name) is told ONE time and never ends the wrapper: the job goes on (issue #140). The stream takes nothing after its error.
  log.on('error', error => (options.warn || console.error)(`WATCH_JOB WARNING: the log ${log.path} cannot be written (${error.code || error.message}); the job goes on, its output is only on the screen`));
  const now = options.now || (() => Date.now() / 1000);
  const beatMs = Number(env.WATCH_JOB_BEAT_S || 20) * 1000;
  const state = {
    name, command: command.join(' ').slice(0, 400), cwd: process.cwd(), wrapper_pid: process.pid, started: Math.round(now()), beat: Math.round(now()),
    status: 'running', exit: null, signal: null, last_line: '', ended: null,
  };
  let told = false;
  /** The state into its file. A write that fails is told ONE time on stderr (not in the log of the job) and never ends the wrapper: the job goes on, and its exit code stays. */
  const save = (last = false) => {
    const why = writeState(file, state, { last, waitMs: (options.waitMs || [300, 3000])[last ? 1 : 0], rename: options.rename });   // waitMs: tests only
    if (why && (last || !told)) (options.warn || console.error)(`WATCH_JOB WARNING: the state file ${file} could not be written (${why}); ${last ? 'the END of this job is NOT in it: the watchdog cannot report it' : 'this heartbeat is left out, the job goes on'}`);
    if (why) told = true;
  };
  save();
  return new Promise((resolve) => {
    let child;
    let pending = '';
    const finish = (code, signal, extra = '') => {
      if (state.status === 'ended') return;   // the first end counts: after `error` (127, it could not start) `close` can come with -2, before the log is closed (issue #176)
      clearInterval(timer);
      if (pending.trim()) state.last_line = pending.replace(ANSI, '').trim();
      if (extra) state.last_line = extra;
      state.status = 'ended';
      state.exit = code;
      state.signal = signal || null;
      state.ended = Math.round(now());
      state.beat = state.ended;
      save(true);
      log.end(() => resolve(state));
    };
    const take = (chunk, out) => {
      out.write(chunk);
      log.write(chunk);
      pending += chunk.toString('utf8');
      const lines = pending.split(/\r?\n/);
      pending = lines.pop();
      for (const line of lines) if (line.replace(ANSI, '').trim()) state.last_line = line.replace(ANSI, '').trim();
    };
    const timer = setInterval(() => {
      state.beat = Math.round(now());
      if (pending.trim()) state.last_line = pending.replace(ANSI, '').trim();
      save();
    }, beatMs);
    timer.unref?.();
    try {
      child = (options.spawn || spawn)(command[0], command.slice(1), { stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true });
    } catch (error) {
      finish(127, null, `could not start: ${error.message}`);
      return;
    }
    child.on('error', (error) => finish(127, null, `could not start: ${error.message}`));
    child.stdout.on('data', (chunk) => take(chunk, process.stdout));
    child.stderr.on('data', (chunk) => take(chunk, process.stderr));
    child.on('close', (code, signal) => finish(code === null ? 128 : code, signal));
  });
}

async function main(argv) {
  const split = argv.indexOf('--');
  const name = argv[0];
  if (split < 1 || !NAME.test(name || '') || split === argv.length - 1 || split !== 1) {
    console.error('usage: node docs/shared-harness/watch-job.js NAME -- COMMAND [ARGS...]   (NAME: letters, digits, dot, dash, underscore)');
    return 2;
  }
  const notice = watchdogNotice();
  if (notice) console.error(notice);
  const state = await runJob(name, argv.slice(split + 1));
  return state.exit === null ? 1 : state.exit;
}

if (require.main === module) main(process.argv.slice(2)).then((code) => process.exit(code));

module.exports = { runJob, jobsDir, watchdogNotice, writeState, NAME };
