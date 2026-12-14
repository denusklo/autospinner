# Pane watchdog (work order 86, E)

Tells the commander pane when a worker pane (a pi agent in Herdr) needs a look. Tracked copy of the live script `C:\tmp\watchdog\watchdog.sh`; the logic moved to `watchdog.py` so that it can be tested without herdr.

It reports (one prompt to the commander per poll):

1. a pane that **stopped working** between two polls (re-checked after 20 s, as before);
2. **new:** a pane that is **idle now** and whose visible text (hash of the last 20 lines, colours and trailing blanks ignored) is not the text of the last report, **once per change**. This closes the blind spot of 2026-12-14: a pane that worked for less than one poll interval and stopped with a question was never seen as `working`, so nothing was reported (35 minutes lost). A pane seen for the first time only sets the baseline (no report). A text that still moves after the 20 s settle time waits for the next poll;
3. a pane **inside one command** for 20 minutes or more (`Elapsed Nm`), once per 20-minute step (unchanged).

It never reports the commander's own pane, and only looks at `pi` agents whose pane id starts with `w1:`.

## Install (the commander)

```bash
cp docs/shared-harness/watchdog/watchdog.sh docs/shared-harness/watchdog/watchdog.py /c/tmp/watchdog/
touch /c/tmp/watchdog/STOP        # stops the old script (it checks the file every 40 s); wait about a minute
bash /c/tmp/watchdog/watchdog.sh w1:pS &     # your own pane id; the script removes STOP at its start
```

Run it from the repository instead with `bash docs/shared-harness/watchdog/watchdog.sh w1:pS &` (state and log still go to `/c/tmp/watchdog`; `WATCHDOG_DIR` changes that). Options go after the pane id: `--interval 40 --settle 20 --lines 20 --long-min 20 --prefix w1: --once`. `WATCHDOG_PYTHON` picks the Python (default `python`), `HERDR_BIN` the herdr binary. Files: `state.json` (per pane: last state, hash of the last reported text, long-command step), `log.txt` (every message), `debug.txt` (state changes). The old per-pane files in `state/` are not read.

Noise: the text rule reports every change of the idle screen once. If a pane draws something that changes by itself while idle (a clock), raise `--settle`, or lower `--lines` so that only the end of the screen counts.

## Test

`python docs/shared-harness/watchdog/test_watchdog.py` (a fake Herdr: scripted pane lists, status and screen text; the sleeps are counted, not slept; the start script runs once with a fake `herdr`). Replay-proven only: not run against a live herdr.
