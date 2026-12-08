#!/usr/bin/env bash
# Source this file for the shared capture and device checks.
[[ ${BASH_SOURCE[0]} == "$0" && ( ${1:-} == --help || ${1:-} == -h ) ]] && { cat "$(dirname -- "$0")/help/phone.txt" "$(dirname -- "$0")/help/prep.txt"; exit 0; }
set -euo pipefail
: "${TOS_SERIAL:?Set TOS_SERIAL to the verified phone serial}"

die() { printf '%s\n' "$*" >&2; exit 1; }
repo_python() {
  local v="$1/../../../../.venv" p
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
  power=$(timeout 15 adb -s "$TOS_SERIAL" shell dumpsys power) || return $?
  [[ $power =~ mWakefulness=Awake([[:space:]]|$) ]] || die 'Phone is not awake. Do not unlock it.'
  focus=$(timeout 15 adb -s "$TOS_SERIAL" shell 'dumpsys window | grep mCurrentFocus') || return $?
  [[ $focus =~ [[:space:]]com\.madhead\.tos\.zh/ ]] || die 'Game is not in the foreground.'
}
snap_png() {
  unused "$1"
  device_ready || return $?
  (set -C; timeout 50 adb -s "$TOS_SERIAL" exec-out screencap -p > "$1") || return $?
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
