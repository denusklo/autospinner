#!/usr/bin/env bash
[[ ${1:-} == --help || ${1:-} == -h ]] && { cat "$(dirname -- "${BASH_SOURCE[0]}")/help/phone.txt" "$(dirname -- "${BASH_SOURCE[0]}")/help/prep.txt"; exit 0; }
tools=$(dirname -- "$0")
source "$tools/snap.sh"
[[ $# == 1 && -d $1 ]] || die 'Usage: prep.sh RUN_DIR'
# One call per inspected screen. Never continue across an incomplete step.
next_tap() {
  local d=$1 n=$2
  shift 2
  if [[ ! -e $d/$n-after.jpg ]]; then
    exec bash "$tools/step.sh" "$d" "$n" "$@"
  fi
  [[ -s $d/$n-after.jpg ]] || die "Incomplete capture: $d/$n-after.jpg"
}
next_tap "$1" p1 525 483 'Select the verified stage'
next_tap "$1" p2 962 558 'Open the ally slot'
next_tap "$1" p3 512 260 'Inspect the first official helper'
next_tap "$1" p4 678 1392 'Select the verified helper'
printf 'Preparation steps already recorded. Inspect the final preview.\n'
