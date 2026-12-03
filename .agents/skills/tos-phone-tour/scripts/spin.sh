#!/usr/bin/env bash
tools=$(dirname -- "$0")
source "$tools/snap.sh"
[[ $# -ge 2 ]] || die 'Usage: spin.sh RUN_DIR NAME [options]'
d=$1; name=$2; shift 2
export LC_ALL=C
shopt -u nocasematch
[[ $name =~ ^[a-z0-9][a-z0-9_-]{0,31}$ ]] || die 'Invalid spin name. Use 1 to 32 lowercase letters, digits, underscores, or hyphens. Start with a letter or digit.'
[[ -d $d ]] || die 'Use an existing run directory.'

options=()
declare -A seen=()
target='(0?[1-9]|[1-9][0-9])[+]?'
letters='[wfgldh](,[wfgldh])*'
color='(water|fire|wood|light|dark|heart)'
while (( $# )); do
  arg=$1; shift
  key=${arg%%=*}
  case $key in
    --no-final|--dry) [[ $arg == "$key" ]] || die "Unsupported spin option: $arg"; pattern='' ;;
    --first-combos) pattern="^($target|max)$" ;;
    --first-attr-combos|--first-runes) pattern="^${target}$" ;;
    --first-wave-no|--first-wave-have|--clear-all) pattern="^($letters|$color(,$color)*)$" ;;
    --start|--end) pattern='^[0-5],[0-4]$' ;;
    --beam) pattern='^[0-9]{2,4}$' ;;
    --max-path) pattern='^[0-9]{1,2}$' ;;
    --shock-bases) pattern="^${letters}$" ;;
    *) die "Unsupported spin option: $arg" ;;
  esac
  [[ ! ${seen[$key]+x} ]] || die "Duplicate option: $key. Use each option once. For rune types, use one comma list, e.g. --first-wave-no=w,f."
  seen[$key]=1
  if [[ -z $pattern ]]; then
    options+=("$key"); continue
  fi
  if [[ $arg == *=* ]]; then
    value=${arg#*=}
  else
    (( $# )) || die "Missing value for $key."
    value=$1; shift
  fi
  [[ $value =~ $pattern ]] || die "Invalid value for $key."
  options+=("$key=$value")
done
if [[ ${seen[--first-runes]+x} && ( ${seen[--first-combos]+x} || ${seen[--first-attr-combos]+x} ) ]]; then
  die 'Cannot combine --first-runes with --first-combos or --first-attr-combos. Select the required target.'
fi
unused "$d/$name.log"; unused "$d/$name.png"; unused "$d/$name.jpg"
root=$(cd -- "$tools/../../../.." && pwd)
export ANDROID_SERIAL="$TOS_SERIAL"
device_ready
record "$d" "$name | autospin ${options[*]} --step-ms 12 | $name.log"
rc=0
(set -C; timeout 180 node "$root/phone/autospin.js" "${options[@]}" --step-ms 12 > "$d/$name.log" 2>&1) || rc=$?
record "$d" "$name | solver exit $rc | do not retry automatically"
grep -E 'SOLVE ms|SPIN=done|ABORT=' "$d/$name.log" || true
if (( rc == 0 )); then
  failure=''
  if grep -Fq 'ABORT' "$d/$name.log"; then
    failure='Solver log contains ABORT.'
  elif [[ ! ${seen[--dry]+x} ]] && ! grep -Eq '^\[TOS\] SPIN=done([[:space:]]|$)' "$d/$name.log"; then
    failure='Live solver log lacks SPIN=done.'
  fi
  if [[ -n $failure ]]; then
    rc=1
    printf '%s Do not retry.\n' "$failure" >&2
    record "$d" "$name | $failure Do not retry."
  fi
fi
sleep 9
snap_pair "$d/$name"
record "$d" "$name.png | captured after solver"
exit "$rc"
