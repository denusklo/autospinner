# Pane watchdog (work order 86, E)

Tells the commander pane when a worker pane (a pi agent in Herdr) needs a look. Tracked copy of the live script `C:\tmp\watchdog\watchdog.sh`; the logic moved to `watchdog.py` so that it can be tested without herdr.

It reports (one prompt to the commander per poll):

1. a pane that **stopped working** between two polls (re-checked after the settle time, 10 s since work order 96);
2. **new:** a pane that is **idle now** and whose visible text (hash of the last 20 lines, colours and trailing blanks ignored) is not the text of the last report, **once per change**. This closes the blind spot of 2026-12-14: a pane that worked for less than one poll interval and stopped with a question was never seen as `working`, so nothing was reported (35 minutes lost). A pane seen for the first time only sets the baseline (no report). A text that still moves after the settle time (10 s) waits for the next poll;
3. a pane **inside one command** for 20 minutes or more (`Elapsed Nm`), once per 20-minute step (unchanged).

4. **work order 94 (c):** a pane that was reported as idle with a changed screen and still shows the **same screen 10 minutes later** (nobody acted: on 2026-12-16 a ready plan waited 90 minutes): the report is **repeated once** (`--repeat-min 10`, 0 = never). A reply, a prompt or any work changes the screen or starts work and ends the waiting;
5. **work order 94 (b):** a **background job that ended**: `job NAME ended: exit N, last line "..."` (see "Background jobs"), once; and a job whose heartbeat stopped for 3 minutes (the wrapper was killed), once;
6. **issue #29:** a **background job that runs too long**: `job NAME has run for 60 min and has not ended`, once per 60-minute step (`--job-min 60`, 0 = never). The longest usual jobs end within 45 minutes.

It never reports the commander's own pane, and only looks at `pi` agents whose pane id starts with `w1:`.

## The commander (work order 94, issue #29)

The watchdog used to be started with the pane id of the commander. On 2026-12-16 the pane was restarted under a new id and 75 prompts failed; nobody was told. Now:

- It follows the **session**, not the pane id. Herdr gives the session of every pi pane: `herdr agent list` (and `herdr agent get PANE`) shows `agent_session.value`, the path of the session file. At the start the watchdog reads the session of the commander pane (the argument, else `$HERDR_PANE_ID`: the pane that starts it) and writes `DIR/commander.json` `{pane, session}`. At every poll it finds the pane that runs that session. A new pane id is followed (`the commander pane is now ...` in `log.txt`); a new session in the same pane (a `/new`) is adopted.
- **Every start registers the pane that starts it** (the argument, else `$HERDR_PANE_ID`): an old `commander.json` never wins, and a running watchdog follows the new file. Start it only from the commander pane (a start from another pane makes that pane the commander).
- A commander that starts in a new pane **and** a new session runs `python docs/shared-harness/watchdog/watchdog.py --register` (no argument: its own `$HERDR_PANE_ID`). The running watchdog reads the file at every poll and follows.
- When the commander **cannot be reached** 3 polls in a row (no pane runs the session, or `herdr agent prompt` fails), the watchdog tells the user: the file `DIR/ALERT.txt` (what failed, the pending report, what to do) and a **herdr notification** (`herdr notification show`, sound `request`; herdr offers nothing else that reaches the user without a pane). Again every 30 failed polls. `ALERT.txt` goes when a prompt arrives. The reports stay pending meanwhile (a failed prompt does not use up a report).
- Only `agent list`, `agent get`, `agent prompt`, `pane list`, `pane read` and `notification show` are used. Replay-proven with a fake herdr, not run against a live herdr: the first live use is the check that `agent list` shows `agent_session` for the commander pane in your herdr version (it did on 2026-12-16, herdr 0.9.4-preview).

## When the commander cannot be reached: what the user does (work order 99, issue #69)

How you know (3 failed polls in a row; with the poll of 10 s that is about 30 s):

1. A **herdr notification** `WATCHDOG: the commander is not reachable` (top right, sound `request`).
2. The file `C:\tmp\watchdog\ALERT.txt` (`DIR/ALERT.txt`): the time, what failed, the pending report and the command to run. The same text is in `log.txt`. Both repeat after 30 more failed polls. The file is deleted when a prompt reaches the commander again (`the commander is reachable again` in `log.txt`).

What to do:

1. Look at the panes (`herdr agent list`, or the herdr window). When several panes are dead or sit at a shell prompt, an agent probably ended every session on the machine (2026-12-20: a kill by image name). On 2026-12-20 committed work and the uncommitted work in the worktrees survived.
2. **Restart the panes.** In each pane start pi again in the same folder and resume the old session: `pi --resume` (a list of sessions) or `pi --session PART-OF-THE-ID`. The sessions resume with their history. Start the commander pane first.
3. **A new commander session registers:** in the commander pane run `python docs/shared-harness/watchdog/watchdog.py --register` (no argument: it reads `$HERDR_PANE_ID`). The running watchdog reads `commander.json` at every poll and follows. Check `log.txt` for `the commander pane is now ...` and `the commander is reachable again`.
4. The watchdog is a Python process. A kill of the JavaScript runtime does not end it (it survived on 2026-12-20). If it is gone (no new lines in `debug.txt`), start it again from the commander pane: `bash docs/shared-harness/watchdog/watchdog.sh &` (see Install).
5. Ask the commander for the state of every worker (a worker that was inside a command lost that command; read its last lines before you resend a task).

Seen on 2026-12-20 (read from `C:\tmp\watchdog\log.txt` and `debug.txt`): the kill came at about 13:01. `debug.txt` counts 15 failed polls from 13:02:12 to 13:18:04 (`no pane runs the commander session`; poll 60 s at that time). At the third failed poll, 13:04:14, `log.txt` holds the alert text (the code writes `ALERT.txt` in the same step) and `debug.txt` holds no line `no herdr notification`, so the notification command worked. No second alert came (the repeat is after 30 more polls). The panes were restarted at about 13:19, the commander was reachable again at 13:19:45 and `ALERT.txt` was removed by design, so the file itself is not there to read any more. Whether the user saw the notification is not in any log.

## Background jobs (work order 94, issue #29)

```bash
node docs/shared-harness/watch-job.js NAME -- node docs/shared-harness/harness-check.js --full &
```

`watch-job.js` runs the command without a shell, passes its output through, writes `DIR/jobs/NAME.json` (`status` running or ended, `exit`, `last_line`, a heartbeat every 20 s) and `DIR/jobs/NAME.log`, and exits with the exit code of the command. The watchdog reports `job NAME ended: exit N, last line "..."` once per run (NAME and its start time). `worktree.js merge` runs the full check of the merge this way (`merge-ORDER`): after the merges of orders 90, 91 and 92 that check ended unseen.

## The watchdog itself (work order 113, issue #29)

Issue #29 asked for two things: the watchdog tells the commander about a background job that ended or runs too long, and it does not die without a message.

| Part | State |
|---|---|
| A job that ended: `job NAME ended: exit N, last line "..."`, once per run | built in order 94, live: 35 `job ... ended` reports in `log.txt` (2026-12-17 to 2026-12-23) |
| A job whose wrapper was killed (no heartbeat for 3 min): `job NAME lost` | built in order 94, live: 3 reports. The test with a fake long job: `Jobs` and `Heartbeat.test_a_long_job_that_keeps_beating_is_quiet_and_one_that_stops_is_told` |
| A job that runs too long: 60 minutes and no end, again at 120 | built for issue #29 on 2026-12-27, with a test (a fake job of 130 minutes) |
| The commander is followed by its session; the user is told when it cannot be reached | built in orders 94 and 99, live (2026-12-20) |
| A poll that raises an error does not end the watchdog | order 113: the error is written to `log.txt` (`the watchdog's poll failed ...`) and to the heartbeat, the loop goes on |
| The end of the loop is written down | order 113: `the watchdog stopped: <reason>` in `log.txt` (STOP file, `--once`, an error that Python can see) |
| A restart after a crash | order 113: `watchdog.sh` starts `watchdog.py` again after 5 s when it ended with a code other than 0 and no STOP file exists, and writes the restart to `log.txt`. Five ends in a row that lasted less than 30 s each stop the loop (a crash that repeats), with a log line |
| A heartbeat, and a check from outside | order 113: every poll writes `DIR/heartbeat.json` (`pid`, `started`, `beat`, `polls`, `errors`, `last_error`, `ended`). `python watchdog.py --status [--max-age 120]` (also `watchdog.sh --status`, which does not touch a STOP file) prints one line and exits 0 alive, 1 stale (the last poll is older than the limit, default 120 s because a poll waits the settle time for each pane that changed: killed or hung; check the pid before a new start, or two watchdogs report twice) or FAILING (3 polls in a row raised an error: it polls but sees nothing; read `log.txt`), 2 no file or ended on purpose |
| What a restart does to the commander | review 113: the restart of `watchdog.sh` after a crash passes `--no-register` to `watchdog.py`. With a `commander.json` that exists and has a pane, it keeps that file (a new commander may have written it with `--register`; the pane that first started the script must not win again) and prints one line. With no file or an unreadable one it registers as at a first start. The first start of `watchdog.sh` and a manual start of `watchdog.py` register the pane that starts them, as before (without `--no-register`) |
| A job started while the watchdog does not run | order 113: `watch-job.js` prints `WATCHDOG NOT RUNNING ...` on stderr at its start when the heartbeat is missing, ended or older than `WATCHDOG_STALE_S` (default 120 s). The job still starts |

What no code can do: a process that was killed cannot write a message, and a `bash` that was killed cannot restart anything. The only thing that notices a kill is a check from outside. Today that is (1) `--status` that the commander runs at the start of a session and before a long job (`docs/shared-harness/MANUAL-CHECKS.md` names it), and (2) the notice of `watch-job.js`. A scheduled check (a task of the operating system that runs `--status` every few minutes and shows a herdr notification) is NOT built: it is a change of the machine setup and needs the owner's word.

**Shown live on 2026-12-27** with the real `python` and the real herdr, in a folder of its own (`WATCHDOG_DIR`); only the prompts were written into a file and not sent. Another pane was registered as the commander, and the `python` child was ended by its process ID. `log.txt`: `watchdog.py ended with code 1 after 85 s (no STOP file): starting it again in 5 s`. The new child kept the registered commander, `--status` gave exit 0, and a job that ended in between was reported 38 s after the crash. The installed watchdog of that week had run for 95 hours without a failed poll. Its log has 255 reports of an ended job and 14 of a lost one.

## Install (the commander)

```bash
cp docs/shared-harness/watchdog/watchdog.sh docs/shared-harness/watchdog/watchdog.py /c/tmp/watchdog/
touch /c/tmp/watchdog/STOP        # stops the old script (it checks the file every 40 s); wait about a minute
bash /c/tmp/watchdog/watchdog.sh &     # from the commander pane ($HERDR_PANE_ID is the commander); the script removes STOP at its start
```

A pane id as the first argument still works (`watchdog.sh w1:pS &`): it is registered as the commander.

Run it from the repository instead with `bash docs/shared-harness/watchdog/watchdog.sh w1:pS &` (state and log still go to `/c/tmp/watchdog`; `WATCHDOG_DIR` changes that). Options go after the pane id (if any): `--interval 10 --settle 10 --lines 20 --long-min 20 --repeat-min 10 --job-min 60 --prefix w1: --once --register`. `WATCHDOG_PYTHON` picks the Python (default `python`), `HERDR_BIN` the herdr binary. Files: `commander.json`, `ALERT.txt` (only while the commander is not reachable), `jobs/`, `state.json` (per pane: last state, hash of the last reported text, long-command step), `log.txt` (every message), `debug.txt` (state changes). The old per-pane files in `state/` are not read.

Noise: the text rule reports every change of the idle screen once. If a pane draws something that changes by itself while idle (a clock), raise `--settle`, or lower `--lines` so that only the end of the screen counts.

## Test

`python docs/shared-harness/watchdog/test_watchdog.py`, `test_watchdog_94.py` (the commander, the alert, the repeat, the jobs, the heartbeat, `--status`, the restart loop of `watchdog.sh` with a fake `python`) and `test_log_stats.py` (the numbers below); `node docs/shared-harness/test-watch-job.js` (a fake Herdr: scripted pane lists, status and screen text; the sleeps are counted, not slept; the start script runs once with a fake `herdr`). Replay-proven only: not run against a live herdr.

## Defaults (work order 96, issue #61)

Poll 10 s, settle 10 s (before: 40 and 20): a stop reached the commander after 20 to 60 s on 2026-12-16 and the user called the time between stops expensive. The operator also sends a direct notice at every stop (LESSONS 19 of the tour skill), so the watchdog is the second way. The settle time of 10 s is the one that matters for false alarms: a pane that pauses more than 10 s between two tool calls shows as idle once, and the second look decides. Count the false alarms in `log.txt` over one session (lines `idle ... changed` that the next poll shows as working) and raise `--settle` if the count is more than a few per hour. Measured in order 113 (issue #61), with `log_stats.py` on the real `log.txt` and `debug.txt` (2026-12-12 to 2026-12-23) and the session file of the commander (2026-12-20 to 2026-12-23):

```bash
python docs/shared-harness/watchdog/log_stats.py --since 2026-12-17          # the defaults 10 s / 10 s were installed on 2026-12-17
python docs/shared-harness/watchdog/log_stats.py --since 2026-12-20 --session SESSION_FILE   # SESSION_FILE = `session` in commander.json
```

| Question | Result |
|---|---|
| Reports from 2026-12-17 | 261: 132 stopped, 47 idle with a changed screen, 2 inside one command, 42 repeats, 35 jobs ended, 3 jobs lost |
| False alarms (a stop report, and the pane works again within 20 s: about one poll plus one settle) | 1 in 160 judged reports since 2026-12-17 (`pB`, 2026-12-17 13:33: a pause of 11 s, just over the settle time). 0 since 2026-12-20. So the settle time of 10 s is long enough: a change is needed only at more than a few per hour. Before 2026-12-17 (poll 40 s, settle 20 s) there was 0 too, but the report came 20 to 60 s later |
| Reports that nobody answered for 10 minutes (the repeat) | 42 in 6 days, mostly panes that sat idle after a result. The repeat exists for them |
| Delay between a report and the commander's first answer (the WATCHDOG message in the session file to the next assistant entry) | 130 messages 2026-12-20 to 2026-12-23: median 4.1 s, 90th percentile 10.6 s, longest 41.7 s, 3 above 30 s. The time that a message waits while the commander is inside a command is not in it (pi takes the message when the command ends) |
| Wait from a report to the next `idle -> working` of the pane | median 2024 s since 2026-12-17: NOT a reaction time. A pane that finished a task is idle until the next task |

Not measured: the delay from a stop to the report is the poll (10 s) plus the settle (10 s), 20 s at most; the time that a message waits behind a long command of the commander is in pi's queue, not in these files. Issue #61 is closed by these numbers and by the rules of LESSONS 19 (the direct notice, the retries). The false-alarm count is a proxy (a pane that resumed fast); read the lines that `log_stats.py --json` lists.
