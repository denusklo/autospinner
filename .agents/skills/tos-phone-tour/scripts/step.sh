#!/usr/bin/env bash
source "$(dirname -- "$0")/snap.sh"
[[ $# == 5 ]] || die 'Usage: step.sh RUN_DIR N X Y LABEL'
d=$1; n=$2; x=$3; y=$4; label=$5
run_name "$d" "$n"
[[ $x =~ ^[0-9]+$ && $y =~ ^[0-9]+$ ]] || die 'Use nonnegative pixel coordinates.'
unused "$d/$n-after.png"; unused "$d/$n-after.jpg"
snap_pair "$d/$n-before"
device_ready
record "$d" "$n-before.png | tap $x,$y | $label"
timeout 15 adb -s "$TOS_SERIAL" shell input tap "$x" "$y"
sleep 1.5
snap_pair "$d/$n-after"
record "$d" "$n-after.png | captured after tap"
printf 'Inspect %s before the next action.\n' "$d/$n-after.jpg"
