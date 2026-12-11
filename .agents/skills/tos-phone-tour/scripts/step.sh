#!/usr/bin/env bash
[[ ${1:-} == --help || ${1:-} == -h ]] && { cat "$(dirname -- "${BASH_SOURCE[0]}")/help/phone.txt" "$(dirname -- "${BASH_SOURCE[0]}")/help/prep.txt"; exit 0; }
tools=$(cd -- "$(dirname -- "$0")" && pwd)
source "$tools/snap.sh"
usage='Usage: step.sh RUN_DIR N X Y LABEL [--scan-warnings]'
[[ $# == 5 || ( $# == 6 && $6 == --scan-warnings ) ]] || die "$usage"
d=$1; n=$2; x=$3; y=$4; label=$5
[[ $d != -* && $n != -* && -n ${label//[[:space:]]/} && $label != -* && ! $label =~ [[:space:]]-- ]] || die "$usage"
run_name "$d" "$n"
[[ $x =~ ^[0-9]+$ && $y =~ ^[0-9]+$ ]] || die 'Use nonnegative pixel coordinates.'
unused "$d/$n-after.png"; unused "$d/$n-after.jpg"
snap_pair "$d/$n-before"
device_ready
record "$d" "$n-before.png | tap $x,$y | $label"
timeout 15 "${ADB[@]}" -s "$TOS_SERIAL" shell input tap "$x" "$y"
nap 1.5
(snap_png "$d/$n-after.png") || {
  rc=$?
  if [[ ${6:-} == --scan-warnings ]]; then printf 'WARNINGS=unknown\n' || :; fi
  exit "$rc"
}
record "$d" "$n-after.png | captured after tap"
if [[ ${6:-} == --scan-warnings ]]; then
  # Advisory only. Read the saved PNG, not the phone. Preserve the status of the tap and capture.
  warnings='WARNINGS=unknown'
  if py=$(repo_python "$tools" 2>/dev/null) && result=$(timeout 60 "$py" -B "$tools/screen.py" "$d/$n-after.png" --warnings-only 2>/dev/null); then
    result=${result%$'\r'}
    if [[ $result == WARNINGS=\[*\] && $result != *$'\n'* ]]; then warnings=$result; fi
  fi
  printf '%s\n' "$warnings" || :
fi
preview "$d/$n-after"
printf 'Inspect %s before the next action.\n' "$d/$n-after.jpg"
