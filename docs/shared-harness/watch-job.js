/*
Status: COMPLETE
Purpose: runs a long command as a WATCHED background job (work order 94, issue #29). The pane watchdog (docs/shared-harness/watchdog/) tells the commander when the job ended:
         `job NAME ended: exit N, last line ...`. On 2026-12-16 the full check after the merges of orders 90, 91 and 92 ended unseen.
Usage:   node docs/shared-harness/watch-job.js NAME -- COMMAND [ARGS...]
         NAME: letters, digits, dot, dash, underscore (at most 64). The command is started without a shell (give `node`, `python`, `git` and their arguments).
State:   DIR/jobs/NAME.json {name, command, cwd, wrapper_pid, started, beat, status: running|ended, exit, signal, last_line, ended} (epoch seconds), DIR/jobs/NAME.log (all output).
         DIR is $WATCHDOG_DIR (default C:/tmp/watchdog, the watchdog's own folder). The file is rewritten every WATCH_JOB_BEAT_S seconds (default 20) as a heartbeat: the watchdog
         reports a running job whose heartbeat stopped (the wrapper was killed).
Output:  the command's output goes through unchanged (stdout and stderr); the exit code of this wrapper is the exit code of the command (127: it could not start; 128+n: a signal).
         Start it with `&` or in a pane of its own: the commander is told when it ends, whoever looks at it.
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

/** Write a state file atomically (a temporary file, then a rename): the watchdog never reads half a file. */
function writeState(file, state) {
  const temporary = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(temporary, JSON.stringify(state));
  fs.renameSync(temporary, file);
}

const ANSI = /\x1b\[[0-9;?]*[A-Za-z]/g;

/** Runs the command; resolves with the final state. `spawnFn` and `now` are replaceable for tests. */
function runJob(name, command, options = {}) {
  const env = options.env || process.env;
  const dir = jobsDir(env);
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, `${name}.json`);
  const log = fs.createWriteStream(path.join(dir, `${name}.log`), { flags: 'a' });
  const now = options.now || (() => Date.now() / 1000);
  const beatMs = Number(env.WATCH_JOB_BEAT_S || 20) * 1000;
  const state = {
    name, command: command.join(' ').slice(0, 400), cwd: process.cwd(), wrapper_pid: process.pid, started: Math.round(now()), beat: Math.round(now()),
    status: 'running', exit: null, signal: null, last_line: '', ended: null,
  };
  writeState(file, state);
  return new Promise((resolve) => {
    let child;
    let pending = '';
    const finish = (code, signal, extra = '') => {
      clearInterval(timer);
      if (pending.trim()) state.last_line = pending.replace(ANSI, '').trim();
      if (extra) state.last_line = extra;
      state.status = 'ended';
      state.exit = code;
      state.signal = signal || null;
      state.ended = Math.round(now());
      state.beat = state.ended;
      writeState(file, state);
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
      writeState(file, state);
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
  const state = await runJob(name, argv.slice(split + 1));
  return state.exit === null ? 1 : state.exit;
}

if (require.main === module) main(process.argv.slice(2)).then((code) => process.exit(code));

module.exports = { runJob, jobsDir, NAME };
