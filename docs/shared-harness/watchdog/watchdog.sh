#!/usr/bin/env bash
# Status: COMPLETE
# Start script of the pane watchdog (work order 86, E). It tells the commander pane when a worker pane stops working, has changed its screen and sits
# idle (a question or a result), or sits inside one command too long. The logic is in watchdog.py next to this file.
# usage:   watchdog.sh COMMANDER_PANE [watchdog.py options]        e.g. watchdog.sh w1:pS &
# stop:    touch /c/tmp/watchdog/STOP      (this script removes the file at the start)
# install: see README.md in this folder (copy both files to /c/tmp/watchdog, stop the old script, start this one).
# env:     WATCHDOG_DIR (state, log; default /c/tmp/watchdog), WATCHDOG_PYTHON (default python), HERDR_BIN (default herdr).
ME=${1:?usage: watchdog.sh COMMANDER_PANE [options]}
shift
D=${WATCHDOG_DIR:-/c/tmp/watchdog}
HERE=$(cd "$(dirname "$0")" && pwd)
rm -f "$D/STOP"
mkdir -p "$D"
exec "${WATCHDOG_PYTHON:-python}" "$HERE/watchdog.py" "$ME" --dir "$D" "$@"
