#!/usr/bin/env bash
[[ ${1:-} == --help || ${1:-} == -h ]] && { cat "$(dirname -- "${BASH_SOURCE[0]}")/help/phone.txt" "$(dirname -- "${BASH_SOURCE[0]}")/help/prep.txt"; exit 0; }
tools=$(dirname -- "$0")
source "$tools/snap.sh"
# Review 69 M1: a battle entry is never replayed. The recorded battle is already running; no tap is sent.
if fake_on; then die 'FAKE PHONE: enter.sh does not run in a fake session (a battle entry is never replayed; the recorded battle is already running). No tap was sent.'; fi
[[ $# == 1 && -d $1 ]] || die 'Usage: enter.sh RUN_DIR'
unused "$1/w1.png"; unused "$1/w1.jpg"
bash "$tools/step.sh" "$1" p5 889 2234 'Enter the approved battle once'
nap 14
snap_pair "$1/w1"
record "$1" 'w1.png | inspect the first wave'
