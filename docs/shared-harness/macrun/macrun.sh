#!/bin/bash
# Status: COMPLETE
# Purpose: replays, tables, experiments and mutations of an order on the second machine (the Mac mini), with the recordings there (issue #147). The owner, 2026-12-26: no heavy work on
#          his PC. Test tiers and Android tests go there with remote-run.js and remote-android.js. This program runs any other command of a builder or a reviewer, in the background.
# Usage (Git Bash, in the worktree of the order):
#   macrun.sh prep ORDER [COMMIT]          a working copy of COMMIT there (default: HEAD of the folder you stand in); call it again for a new commit (it discards changes there)
#   macrun.sh put  ORDER FILE...           copies your scratch files or folders into its folder .scratch/
#   macrun.sh run  ORDER NAME 'COMMAND' [MINUTES]   starts COMMAND there in the background (limit: 20 minutes, else MINUTES). It returns at once
#   macrun.sh wait ORDER NAME [SECONDS]    waits up to SECONDS (100) for its end, prints the last 40 lines. Exit 0: COMMAND ended with 0. 1: with another code, or the guard ended it. 9: it still runs
#   macrun.sh stop ORDER NAME              ends it
#   macrun.sh get  ORDER PATH DEST         copies a file or folder of that working copy to DEST here
#   macrun.sh sh   ORDER 'COMMAND'         a SHORT command there (ls, tail, grep): it does not wait for a slot, and no guard looks at it
#   macrun.sh drop ORDER                   removes that working copy and the results of its jobs
#   macrun.sh jobs                         what runs and what waits there
#   macrun.sh first 'NAME !NAME'           (the commander) NEW jobs of an order with NAME in its name start in front of the others; !NAME: in front of all, with 3 more slots. '' ends it
#   macrun.sh hold 'NAME,NAME' MINUTES     (the commander) WAITING jobs of the other orders stand back until the jobs of these orders have started, MINUTES at most. macrun.sh release ends it
# In COMMAND: the current folder is the working copy. $PY is the Python there, node is on the PATH. TOS_SHOTS (the recordings) and TOS_CELLS_DATA (the models) are set, and TOS_REVIEW is YOUR OWN
#   copy of the saved answers: prep makes it new, and fix_store.py gives its pictures the names that they have there. C:\Projects\autospinner\phone\screenshots\X is $TOS_SHOTS/X there.
# Recordings: they are as new as the last `node docs/shared-harness/remote-data.js send`. Call it before a run that needs a new recording (`check` says what is missing).
# Side by side: 8 commands of all callers run at a time, the others wait in the order of their calls (sup.py). They do not take the ONE lock of the test runs (header of remote-run.js): that lock is
#   there because two test runs together can come above the bound of 2,000 TCP connections, and a replay opens none. A command that does is stopped for a while by its guard as soon as the machine
#   has more than 1,200 to 1,600, so before a test run ends at its bound.
# Never end a process there by its name: use `stop`.
# Settings: the local file of remote-run.js (host, repo, path). No address, host name or user name is in this file. The folder there is `replay` beside the clone (another one: MACRUN_FOLDER).
# Tests: test_macrun.py (stand-ins for ssh and scp, no network).
set -e
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
usage() { sed -n '/^# Usage/,/^# Never/p' "$HERE/macrun.sh" >&2; exit 2; }
good() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ && "$1" != *..* ]] || { echo "macrun: bad name '$1': letters, digits, dot, dash, underscore" >&2; exit 2; }; }
native() { if command -v cygpath > /dev/null; then cygpath -m "$1"; else echo "$1"; fi; }

what=$1; o=$2; shift 2 2> /dev/null || shift $#
case $what in
  prep|put|run|wait|stop|get|sh|drop) good "$o" ;;
  jobs|first|hold|release) ;;
  *) usage ;;
esac
settings=$(node -e 'const r = require(process.argv[1]); try { const s = r.readSettings(r.settingsFile("")); console.log(s.host + " " + s.repo.replace(/^~\//, "") + " " + s.path.join(":")); }
  catch (e) { console.error("macrun: " + e.message); process.exit(2); }' "$(native "$HERE/../remote-run.js")") || exit 2
read -r H REPO MORE <<< "$settings"
W=${MACRUN_FOLDER:-$(dirname "$REPO")/replay}
there() {   # the ssh of Git for Windows cuts a command at 8,192 characters: half a command must never start there
  [ ${#1} -lt 7900 ] || { echo 'macrun: the command is too long for one call. Put it into a script: macrun.sh put' >&2; exit 2; }
  ssh -o BatchMode=yes -o ConnectTimeout=10 "$H" "set -o pipefail; $1"
}
copy() { scp -q -o BatchMode=yes -o ConnectTimeout=10 "$@"; }
ENVV="export PATH=$MORE:\$PATH PY=\$HOME/$REPO/.venv/bin/python TOS_SHOTS=\$HOME/$REPO/phone/screenshots TOS_CELLS_DATA=\$HOME/$REPO/phone/datasets/cells TOS_REVIEW=\$HOME/$W/$o.data/review PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1"
JOB="\$HOME/$W/$o.data/job-$1"

case $what in
prep)
  c=$(git rev-parse --verify --quiet "${1:-HEAD}^{commit}") || { echo "macrun: ${1:-HEAD} is no commit here" >&2; exit 2; }
  GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=10' git push -q -f "$H:$REPO" "$c:refs/replay/$o" || { echo 'macrun: the commit could not be sent' >&2; exit 1; }
  there "mkdir -p $W/$o.data && cd $REPO && { [ -d \$HOME/$W/$o ] || git worktree add -q --detach \$HOME/$W/$o $c; } && cd \$HOME/$W/$o && git reset -q --hard && git checkout -q --detach $c && mkdir -p .scratch phone && rm -rf ../$o.data/review && cp -R \$HOME/$REPO/phone/datasets/review ../$o.data/review && git log --oneline -1 | cut -c1-90"
  copy "$HERE/fix_store.py" "$H:$W/$o/.scratch/"
  there "cd $W/$o && $ENVV && \$PY -B .scratch/fix_store.py 2>&1 | tail -3" ;;
put) [ $# -gt 0 ] || usage; copy -r "$@" "$H:$W/$o/.scratch/" && echo "copied $# into $o/.scratch" ;;
run)
  good "$1"; [ -n "$2" ] && [[ "${3:-20}" =~ ^[0-9]+(\.[0-9]+)?$ ]] || usage
  copy "$HERE/sup.py" "$H:$W/$o.data/sup-$1.py" || { echo "macrun: no working copy of $o there: macrun.sh prep $o" >&2; exit 1; }   # its own copy for each job: another version of this program can run beside it
  there "cd $W/$o || exit 1; j=$JOB; if [ -d \$j ] && [ ! -f \$j/exit ]; then echo '$1 runs already'; exit 1; fi; rm -rf \$j; mkdir -p \$j; $ENVV; nohup \$PY \$HOME/$W/$o.data/sup-$1.py \$j ${3:-20} \"\$(echo $(printf '%s' "$2" | base64 | tr -d '\r\n') | base64 -d)\" > \$j/log 2>&1 < /dev/null & echo started $o/$1" ;;
wait) good "$1"; there "j=$JOB; [ -d \$j ] || { echo '[macrun] there is no job $1 of $o'; exit 2; }; i=0; while [ ! -f \$j/exit ] && [ \$i -lt ${2:-100} ]; do sleep 1; i=\$((i+1)); done; tail -40 \$j/log; if [ -f \$j/exit ]; then [ \$(cat \$j/exit) = 0 ] && exit 0; exit 1; fi; echo '[macrun] it still runs'; exit 9" ;;
stop) good "$1"; there "touch $JOB/stop && echo asked" ;;
jobs) there "cd $W && find . -maxdepth 2 -type d -name 'job-*' | sort | while read -r j; do [ -f \$j/exit ] || echo \"\${j#./}: \$(tail -1 \$j/log | cut -c1-140)\"; done; uptime" ;;
get) [ $# = 2 ] || usage; copy -r "$H:$W/$o/$1" "$2" && echo "copied to $2" ;;
sh) [ -n "$1" ] || usage; there "cd $W/$o && $ENVV && { $1
}" ;;
drop) there "cd $REPO && git worktree remove --force \$HOME/$W/$o && rm -rf \$HOME/$W/$o.data && git update-ref -d refs/replay/$o && echo removed" ;;
first) [[ "$o" =~ ^[A-Za-z0-9._!\ -]*$ ]] || usage; there "mkdir -p $W && echo '$o' > $W/.first && echo \"first: \$(cat $W/.first)\"" ;;
hold) [[ "$o" =~ ^[A-Za-z0-9._,-]+$ && "$1" =~ ^[0-9]+$ ]] || usage; copy "$HERE/hold.py" "$H:$W/hold.py"; there "cd $W; $ENVV; nohup \$PY hold.py '$o' $1 >> .hold.log 2>&1 < /dev/null & echo asked" ;;
release) there "touch $W/.held/release && echo asked" ;;
esac
