#!/usr/bin/env bash
tools=$(dirname -- "$0")
source "$tools/snap.sh"
[[ $# == 1 && -d $1 ]] || die 'Usage: enter.sh RUN_DIR'
unused "$1/w1.png"; unused "$1/w1.jpg"
bash "$tools/step.sh" "$1" p5 889 2234 'Enter the approved battle once'
sleep 14
snap_pair "$1/w1"
record "$1" 'w1.png | inspect the first wave'
