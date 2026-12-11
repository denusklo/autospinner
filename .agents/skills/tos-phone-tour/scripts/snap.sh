#!/usr/bin/env bash
# Source this file for the shared capture and device checks.
[[ ${BASH_SOURCE[0]} == "$0" && ( ${1:-} == --help || ${1:-} == -h ) ]] && { cat "$(dirname -- "$0")/help/phone.txt" "$(dirname -- "$0")/help/prep.txt"; exit 0; }
set -euo pipefail
# Work order 69: with TOS_FAKE_SESSION set every adb call goes to the fake phone (fake_adb.py), never to a real adb, and the waits that
# only give a real phone time to react (nap) are skipped. ADB is the argv prefix of the adb program (a bash array).
fake_on() { local v=${TOS_FAKE_SESSION:-}; v=${v//[[:space:]]/}; [[ -n $v && $v != 0 ]]; }   # the same rule as adb_seam.py and fake_guard.js: trimmed, empty and 0 are off
ADB=(adb)
if fake_on; then
  tools_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
  if [[ -n ${TOS_FAKE_PYTHON:-} ]]; then fake_py=$TOS_FAKE_PYTHON; else fake_py=$(command -v python3 || command -v python) || { printf '%s\n' 'No Python for the fake phone.' >&2; exit 1; }; fi
  ADB=("$fake_py" "$tools_dir/fake_adb.py")
  [[ -z ${TOS_SERIAL:-} || $TOS_SERIAL == FAKE0001 ]] || printf 'FAKE SESSION: TOS_SERIAL=%s is ignored; the fake phone FAKE0001 is used. No real device can be reached.\n' "$TOS_SERIAL" >&2
  export TOS_SERIAL=FAKE0001 ANDROID_SERIAL=FAKE0001 TOS_EVAL_SANDBOX=${TOS_EVAL_SANDBOX:-1}
  if [[ -z ${TOS_FAKE_CMD:-} ]]; then   # one command of the operator (a script that this one runs does not count again)
    export TOS_FAKE_CMD=$(basename -- "$0")
    "${ADB[@]}" fake-note "$TOS_FAKE_CMD" >/dev/null 2>&1 || true
    # Review 69 M1: EVERY command says it in its first and its last line (stderr), so that a recorded picture is never read as live.
    printf 'FAKE PHONE: recorded battle %s, not a real phone. A drag shows the recorded result whatever route is sent.\n' "$TOS_FAKE_SESSION" >&2
    trap 'printf "FAKE PHONE: nothing above happened on a real device (%s).\n" "$TOS_FAKE_SESSION" >&2' EXIT
  fi
fi
nap() { fake_on || sleep "$1"; }
: "${TOS_SERIAL:?Set TOS_SERIAL to the verified phone serial}"

die() { printf '%s\n' "$*" >&2; exit 1; }
repo_python() {
  local v="$1/../../../../.venv" p
  if fake_on && [[ -n ${TOS_FAKE_PYTHON:-} ]]; then printf '%s\n' "$TOS_FAKE_PYTHON"; return 0; fi   # work order 69: the Python that started the fake session
  for p in "$v/Scripts/python.exe" "$v/bin/python"; do
    if [[ -x $p ]]; then printf '%s\n' "$p"; return 0; fi
  done
  die 'OCR requires the repository .venv Python.'
}
run_name() {
  [[ -d $1 && $2 =~ ^[A-Za-z0-9_-][A-Za-z0-9_.-]*$ ]] || die 'Use an existing run directory and a simple capture name.'
}
unused() { [[ ! -e $1 ]] || die "File already exists: $1"; }
device_ready() {
  local power focus
  power=$(timeout 15 "${ADB[@]}" -s "$TOS_SERIAL" shell dumpsys power) || return $?
  [[ $power =~ mWakefulness=Awake([[:space:]]|$) ]] || die 'Phone is not awake. Do not unlock it.'
  focus=$(timeout 15 "${ADB[@]}" -s "$TOS_SERIAL" shell 'dumpsys window | grep mCurrentFocus') || return $?
  [[ $focus =~ [[:space:]]com\.madhead\.tos\.zh/ ]] || die 'Game is not in the foreground.'
}
snap_png() {
  unused "$1"
  device_ready || return $?
  (set -C; timeout 50 "${ADB[@]}" -s "$TOS_SERIAL" exec-out screencap -p > "$1") || return $?
  [[ -s $1 ]] || die "Empty capture: $1"
}
preview() { ffmpeg -nostdin -loglevel error -n -i "$1.png" -vf scale=450:-1 -frames:v 1 "$1.jpg"; }
snap_pair() {
  unused "$1.jpg"
  snap_png "$1.png" || return $?
  preview "$1"
}
record() { printf '%s | %s\n' "$(date -Iseconds)" "$2" >> "$1/actions.log"; }

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  [[ $# == 2 ]] || die 'Usage: snap.sh RUN_DIR NAME'
  run_name "$1" "$2"
  snap_png "$1/$2.png"
fi
