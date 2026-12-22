#!/usr/bin/env bash
# Status: COMPLETE
# Start script of the pane watchdog (work order 86, E; work order 94: the pane id is optional). It tells the commander pane when a worker pane stops working, has changed its
# screen and sits idle (a question or a result), sits inside one command too long, waited 10 minutes for an answer, or when a background job (watch-job.js) ended.
# The logic is in watchdog.py next to this file.
# usage:   watchdog.sh [COMMANDER_PANE] [watchdog.py options]        e.g. watchdog.sh &      (started from the commander pane: $HERDR_PANE_ID is the commander)
#          The watchdog follows the SESSION of the commander, not the pane id (README.md, "The commander").
# stop:    touch /c/tmp/watchdog/STOP      (this script removes the file at the start)
# check:   watchdog.sh --status   (exit 0 alive, 1 stale heartbeat, 2 not running; reads DIR/heartbeat.json)
# install: see README.md in this folder (copy both files to /c/tmp/watchdog, stop the old script, start this one).
# env:     WATCHDOG_DIR (state, log; default /c/tmp/watchdog), WATCHDOG_PYTHON (default python), HERDR_BIN (default herdr), HERDR_PANE_ID (set by herdr in every pane), WATCHDOG_RESTART_WAIT_S (seconds before a restart after a crash, default 5).
ME=${1:-}
case "$ME" in
  ''|-*) ME='' ;;          # no pane id: watchdog.py uses $HERDR_PANE_ID
  *) shift ;;
esac
D=${WATCHDOG_DIR:-/c/tmp/watchdog}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$D"
# One-shot options (a status, a registration, one poll, help) run once and give their own exit code: no restart.
for arg in "$@"; do
  case "$arg" in
    --status|--register|--once|-h|--help)
      if [ -n "$ME" ]; then
        exec "${WATCHDOG_PYTHON:-python}" "$HERE/watchdog.py" "$ME" --dir "$D" "$@"
      fi
      exec "${WATCHDOG_PYTHON:-python}" "$HERE/watchdog.py" --dir "$D" "$@" ;;
  esac
done
# A start removes an old STOP file only here, AFTER the one-shot options: `--status` (a read-only check) must not cancel a stop that waits for the end of a long poll.
rm -f "$D/STOP"
# Work order 113 (issue #29, the watchdog died once without a message): watchdog.py ends with code 0 only on a STOP file. After any other end (a crash, a kill that bash
# can see) it is started again after 5 s, and the restart is written to log.txt. Five ends in a row that each lasted less than 30 s stop the loop (a crash that repeats).
# A kill of this bash itself is not seen from here: `watchdog.py --status` (the heartbeat) is the check from outside.
# Review 113 round 1: a restart passes --no-register: it must not write commander.json again (a new commander may have registered since the first start); the first start registers.
FAST=0
RESTART=''
while :; do
  START=$(date +%s)
  if [ -n "$ME" ]; then
    "${WATCHDOG_PYTHON:-python}" "$HERE/watchdog.py" "$ME" --dir "$D" $RESTART "$@"
  else
    "${WATCHDOG_PYTHON:-python}" "$HERE/watchdog.py" --dir "$D" $RESTART "$@"
  fi
  CODE=$?
  [ "$CODE" -eq 0 ] && exit 0
  [ -e "$D/STOP" ] && exit "$CODE"
  RAN=$(( $(date +%s) - START ))
  if [ "$RAN" -lt 30 ]; then FAST=$((FAST + 1)); else FAST=0; fi
  if [ "$FAST" -ge 5 ]; then
    echo "$(date '+%F %T') watchdog.sh: watchdog.py ended with code $CODE five times in a row within 30 s each: not started again" >> "$D/log.txt"
    exit "$CODE"
  fi
  echo "$(date '+%F %T') watchdog.sh: watchdog.py ended with code $CODE after $RAN s (no STOP file): starting it again in 5 s" >> "$D/log.txt"
  RESTART='--no-register'
  sleep "${WATCHDOG_RESTART_WAIT_S:-5}"
done
