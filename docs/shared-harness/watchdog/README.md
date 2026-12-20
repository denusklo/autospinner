# Pane watchdog (work order 86, E)

Tells the commander pane when a worker pane (a pi agent in Herdr) needs a look. Tracked copy of the live script `C:\tmp\watchdog\watchdog.sh`; the logic moved to `watchdog.py` so that it can be tested without herdr.

It reports (one prompt to the commander per poll):

1. a pane that **stopped working** between two polls (re-checked after the settle time, 10 s since work order 96);
2. **new:** a pane that is **idle now** and whose visible text (hash of the last 20 lines, colours and trailing blanks ignored) is not the text of the last report, **once per change**. This closes the blind spot of 2026-12-14: a pane that worked for less than one poll interval and stopped with a question was never seen as `working`, so nothing was reported (35 minutes lost). A pane seen for the first time only sets the baseline (no report). A text that still moves after the settle time (10 s) waits for the next poll;
3. a pane **inside one command** for 20 minutes or more (`Elapsed Nm`), once per 20-minute step (unchanged).

4. **work order 94 (c):** a pane that was reported as idle with a changed screen and still shows the **same screen 10 minutes later** (nobody acted: on 2026-12-16 a ready plan waited 90 minutes): the report is **repeated once** (`--repeat-min 10`, 0 = never). A reply, a prompt or any work changes the screen or starts work and ends the waiting;
5. **work order 94 (b):** a **background job that ended**: `job NAME ended: exit N, last line "..."` (see "Background jobs"), once; and a job whose heartbeat stopped for 3 minutes (the wrapper was killed), once.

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

## Install (the commander)

```bash
cp docs/shared-harness/watchdog/watchdog.sh docs/shared-harness/watchdog/watchdog.py /c/tmp/watchdog/
touch /c/tmp/watchdog/STOP        # stops the old script (it checks the file every 40 s); wait about a minute
bash /c/tmp/watchdog/watchdog.sh &     # from the commander pane ($HERDR_PANE_ID is the commander); the script removes STOP at its start
```

A pane id as the first argument still works (`watchdog.sh w1:pS &`): it is registered as the commander.

Run it from the repository instead with `bash docs/shared-harness/watchdog/watchdog.sh w1:pS &` (state and log still go to `/c/tmp/watchdog`; `WATCHDOG_DIR` changes that). Options go after the pane id (if any): `--interval 10 --settle 10 --lines 20 --long-min 20 --repeat-min 10 --prefix w1: --once --register`. `WATCHDOG_PYTHON` picks the Python (default `python`), `HERDR_BIN` the herdr binary. Files: `commander.json`, `ALERT.txt` (only while the commander is not reachable), `jobs/`, `state.json` (per pane: last state, hash of the last reported text, long-command step), `log.txt` (every message), `debug.txt` (state changes). The old per-pane files in `state/` are not read.

Noise: the text rule reports every change of the idle screen once. If a pane draws something that changes by itself while idle (a clock), raise `--settle`, or lower `--lines` so that only the end of the screen counts.

## Test

`python docs/shared-harness/watchdog/test_watchdog.py` and `test_watchdog_94.py` (the commander, the alert, the repeat, the jobs); `node docs/shared-harness/test-watch-job.js` (a fake Herdr: scripted pane lists, status and screen text; the sleeps are counted, not slept; the start script runs once with a fake `herdr`). Replay-proven only: not run against a live herdr.

## Defaults (work order 96, issue #61)

Poll 10 s, settle 10 s (before: 40 and 20): a stop reached the commander after 20 to 60 s on 2026-12-16 and the user called the time between stops expensive. The operator also sends a direct notice at every stop (LESSONS 19 of the tour skill), so the watchdog is the second way. The settle time of 10 s is the one that matters for false alarms: a pane that pauses more than 10 s between two tool calls shows as idle once, and the second look decides. Count the false alarms in `log.txt` over one session (lines `idle ... changed` that the next poll shows as working) and raise `--settle` if the count is more than a few per hour. Not measured yet: the proof that closes issue #61 is one session log with the delay between each stop and the commander's first action.
