#!/usr/bin/env bash
# Source this file for the shared capture and device checks.
set -euo pipefail
: "${TOS_SERIAL:?Set TOS_SERIAL to the verified phone serial}"

die() { printf '%s\n' "$*" >&2; exit 1; }
run_name() {
  [[ -d $1 && $2 =~ ^[A-Za-z0-9_-][A-Za-z0-9_.-]*$ ]] || die 'Use an existing run directory and a simple capture name.'
}
unused() { [[ ! -e $1 ]] || die "File already exists: $1"; }
device_ready() {
  local power focus
  power=$(timeout 15 adb -s "$TOS_SERIAL" shell dumpsys power)
  [[ $power =~ mWakefulness=Awake([[:space:]]|$) ]] || die 'Phone is not awake. Do not unlock it.'
  focus=$(timeout 15 adb -s "$TOS_SERIAL" shell 'dumpsys window | grep mCurrentFocus')
  [[ $focus =~ [[:space:]]com\.madhead\.tos\.zh/ ]] || die 'Game is not in the foreground.'
}
snap_png() {
  unused "$1"
  device_ready
  (set -C; timeout 50 adb -s "$TOS_SERIAL" exec-out screencap -p > "$1")
  [[ -s $1 ]] || die "Empty capture: $1"
}
snap_pair() {
  unused "$1.jpg"
  snap_png "$1.png"
  ffmpeg -nostdin -loglevel error -y -i "$1.png" -vf scale=450:-1 -frames:v 1 "$1.jpg"
}
record() { printf '%s | %s\n' "$(date -Iseconds)" "$2" >> "$1/actions.log"; }

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  [[ $# == 2 ]] || die 'Usage: snap.sh RUN_DIR NAME'
  run_name "$1" "$2"
  snap_png "$1/$2.png"
fi
