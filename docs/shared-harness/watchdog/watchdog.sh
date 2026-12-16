#!/usr/bin/env bash
# Status: COMPLETE
# Start script of the pane watchdog (work order 86, E; work order 94: the pane id is optional). It tells the commander pane when a worker pane stops working, has changed its
# screen and sits idle (a question or a result), sits inside one command too long, waited 10 minutes for an answer, or when a background job (watch-job.js) ended.
# The logic is in watchdog.py next to this file.
# usage:   watchdog.sh [COMMANDER_PANE] [watchdog.py options]        e.g. watchdog.sh &      (started from the commander pane: $HERDR_PANE_ID is the commander)
#          The watchdog follows the SESSION of the commander, not the pane id (README.md, "The commander").
# stop:    touch /c/tmp/watchdog/STOP      (this script removes the file at the start)
# install: see README.md in this folder (copy both files to /c/tmp/watchdog, stop the old script, start this one).
# env:     WATCHDOG_DIR (state, log; default /c/tmp/watchdog), WATCHDOG_PYTHON (default python), HERDR_BIN (default herdr), HERDR_PANE_ID (set by herdr in every pane).
ME=${1:-}
case "$ME" in
  ''|-*) ME='' ;;          # no pane id: watchdog.py uses $HERDR_PANE_ID
  *) shift ;;
esac
D=${WATCHDOG_DIR:-/c/tmp/watchdog}
HERE=$(cd "$(dirname "$0")" && pwd)
rm -f "$D/STOP"
mkdir -p "$D"
if [ -n "$ME" ]; then
  exec "${WATCHDOG_PYTHON:-python}" "$HERE/watchdog.py" "$ME" --dir "$D" "$@"
fi
exec "${WATCHDOG_PYTHON:-python}" "$HERE/watchdog.py" --dir "$D" "$@"
