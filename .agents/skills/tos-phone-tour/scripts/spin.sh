#!/usr/bin/env bash
[[ ${1:-} == --help || ${1:-} == -h ]] && { cat "$(dirname -- "${BASH_SOURCE[0]}")/help/spin.txt"; exit 0; }
tools=$(dirname -- "$0")
source "$tools/snap.sh"
[[ $# -ge 2 ]] || die 'Usage: spin.sh RUN_DIR NAME [options]'
d=$1; name=$2; shift 2
export LC_ALL=C
shopt -u nocasematch
[[ $name =~ ^[a-z0-9][a-z0-9_-]{0,31}$ ]] || die 'Invalid spin name. Use 1 to 32 lowercase letters, digits, underscores, or hyphens. Start with a letter or digit.'
[[ -d $d ]] || die 'Use an existing run directory.'

# Work order 118 (review 90): no option may hold a control character. The options go into actions.log, and a line feed (also the UTF-8 forms U+0085, U+2028 and U+2029) would forge a line there.
# Checked by byte, because [[:cntrl:]] matches the bytes of a Chinese name under LC_ALL=C.
for arg in "$@"; do
  case $arg in
    *[$'\001'-$'\037'$'\177']*|*$'\302'[$'\200'-$'\237']*|*$'\342\200'[$'\250'$'\251']*) die 'An option holds a control character. Type the command again.' ;;
  esac
done
options=()
defender=''   # the value of --defender
typed=''   # one mark `seen[KEY]` per option typed so far. A string, not an associative array: macOS has bash 3.2, which has none (work order 135, issue #86)
has() { [[ $typed == *"seen[$1]"* ]]; }
target='(0?[1-9]|[1-9][0-9])[+]?'
letters='[wfgldh](,[wfgldh])*'
color='(water|fire|wood|light|dark|heart)'
while (( $# )); do
  arg=$1; shift
  key=${arg%%=*}
  case $key in
    --no-final|--dry|--team-incomplete-ok|--arena|--use-team-ignores|--sticky|--one-touch) [[ $arg == "$key" ]] || die "Unsupported spin option: $arg"; pattern='' ;;   # work order 127: --sticky (the enemy text says STICKY positions: the cells with the glow haze are read from the capture, each plays as its ring colour, the route never enters one)   # work order 90: --arena (an arena battle: the defender list and READ_DEFENDER apply; work order 118: seen on the capture too, so the option is not necessary), --use-team-ignores (the PROVEN ignores of --team, as turn.py)
    --defender) pattern='^[^=]{1,240}$' ;;   # review 90 round 1: [[:cntrl:]] matches the bytes of a Chinese name under LC_ALL=C   # work order 90: the defender the operator read: a name or key of defender_list.py list, or unlisted
    --team) pattern='^[a-z0-9][a-z0-9-]{0,47}$' ;;   # work order 87: the team profile (teams/ID.json): route limit cap, default flags, move time default; one TEAM line
    --first-combos) pattern="^($target|max)$" ;;
    --first-attr-combos|--first-runes) pattern="^${target}$" ;;
    --overlay) pattern='^grid$' ;;   # work order 164: the enemy text of the wave names 結界地型 (the green grid): only the first batch clears. The tool sees the grid by itself; this is for a board on which it does not
    --total-combos) pattern="^(0?[1-9]|[1-9][0-9])[+]$|^max$" ;;   # work order 70: combos of ALL waves of the drag, not the first batch
    --combo-policy) pattern='^(auto|off)$' ;;
    --first-wave-no|--first-wave-have|--first-wave-have-enhanced|--clear-all) pattern="^($letters|$color(,$color)*)$" ;;
    --convert) pattern='^start:[1-9][0-9]?$' ;;   # work order 173: the first N touched runes turn into the type of the START rune (轉化), before the first batch
    --keep) pattern="^($letters|$color(,$color)*)$" ;;   # work order 170: the types that clear in NO batch of the move
    --prefer) pattern="^($letters|$color(,$color)*)$" ;;   # work order 170: a wish: many runes of these types should clear, and still good combos
    --type-runes) pattern='^[wfgldh],([1-9]|[12][0-9]|30)$' ;;   # work order 179: at least N runes of one type clear in the whole move (≥N 粒 X 符石盾)
    --equal-groups) pattern='^[wfgldh](,[wfgldh]){1,5}$' ;;   # work order 179: the first batch has the same number of groups of each type (連擊相等盾)
    --most-combos) pattern='^([1-9]|1[0-9]|20)$' ;;   # work order 179: at most N combos in the whole move (≤N 連擊盾)
    --2-match) pattern="^($letters|$color(,$color)*)$" ;;   # work order 168: 2消, the colours that the team clears in twos
    --2-match-when) pattern='^(all|first|later)$' ;;   # work order 168: in every batch (without the option), in the first batch only, or in each batch but the first
    --shield-rule) pattern='^(clear_all|keep_one|keep:[1-9]|clear_none)$' ;;   # work order 74: the decision of the wave for the glass-shield (加護) runes
    --stop-rows) pattern='^[0-4](,[0-4]){0,4}$' ;;
    --stop-cell|--enhanced-cell) pattern='^[0-5],[0-4](\+[0-5],[0-4]){0,29}$' ;;
    --no-end-cell) pattern='^[0-5],[0-4](\+[0-5],[0-4]){0,29}$' ;;   # work order 105 (issue #73): the route may not END on these cells (with --stop-cell: never entered)
    --shocked-series) pattern='^[^,[:space:]]+(,[^,[:space:]]+){3,7}$' ;;   # work order 101: 4 to 8 capture files of THIS board (drag.py --capture-ref), comma list: the shocked runes and their colour are read from the series
    --dissolve-later) pattern='^[0-5],[0-4](\+[0-5],[0-4]){0,5}$' ;;   # work order 86: the shocked rune(s) of this move must dissolve in batch 2 or later (use with --first-wave-no X)
    --start|--end) pattern='^[0-5],[0-4]$' ;;
    --beam) pattern='^[0-9]{2,4}$' ;;
    --move-time-ms) pattern='^[1-9][0-9]{3,4}$' ;;
    --max-path) pattern='^[0-9]{1,2}$' ;;
    --max-moves) pattern='^([1-9]|[1-9][0-9]|1[0-2][0-9])$' ;;   # work order 89: a cap of the route in cells (never above the room of the move time); it pins no search
    --shock-bases) pattern="^${letters}$" ;;
    --l-groups) pattern='^[1-3](,[wfgldh])?$' ;;           # work order 75: first-batch L groups (phone/mech-search.js); alone, see docs/game/mechanics-plan.md
    --shape-groups) pattern='^[T+],[1-3](,[wfgldh])?$' ;;   # work order 177: the same for the shapes T and + (an L is --l-groups)
    --squares) pattern='^[34],[wfgldha]$' ;;
    --colour-runes) pattern='^[wfgldh],([1-9]|[12][0-9]|30)$' ;;
    *) die "Unsupported spin option: $arg" ;;
  esac
  ! has "$key" || die "Duplicate option: $key. Use each option once. For rune types, use one comma list, e.g. --first-wave-no=w,f."
  typed+="seen[$key]"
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
  if [[ $key == --defender ]]; then defender=$value; fi
  options+=("$key=$value")
done
if has --first-runes && { has --first-combos || has --first-attr-combos; }; then
  die 'Cannot combine --first-runes with --first-combos or --first-attr-combos. Select the required target.'
fi
if has --2-match-when && ! has --2-match; then die 'Use --2-match-when with --2-match (the colours that clear in twos).'; fi
# Work order 75: a mechanic target (--l-groups, --shape-groups, --squares, --colour-runes) is solved alone: one of them, and no other target or search option.
mech=0; for k in --l-groups --shape-groups --squares --colour-runes; do if has "$k"; then mech=$((mech+1)); fi; done
if (( mech > 1 )); then die 'Use one of --l-groups, --shape-groups, --squares, --colour-runes.'; fi
if (( mech == 1 )); then
  for k in --first-combos --first-attr-combos --first-runes --total-combos --combo-policy --first-wave-no --first-wave-have --first-wave-have-enhanced --clear-all --convert --keep --prefer --type-runes --equal-groups --most-combos --2-match --2-match-when --stop-rows --stop-cell --no-end-cell --enhanced-cell --dissolve-later --start --end --beam --max-path --shock-bases --team --shocked-series --sticky --one-touch; do
    ! has "$k" || die "A mechanic target is solved alone: remove $k."
  done
fi
# Work order 70: the combo policy (autospin.js --combo-policy=auto) picks the best target of its table for an ordinary wave, inside the work
# budget and the route limit. An explicit target (--first-combos, --first-attr-combos, --first-runes, --total-combos), --beam or --max-path pins
# the search as before; --combo-policy=off turns the policy off. The policy is added only when nothing pins the search.
if [[ ! $typed == *'seen[--combo-policy]'* && ! $typed == *'seen[--first-combos]'* && ! $typed == *'seen[--first-attr-combos]'* &&
      ! $typed == *'seen[--first-runes]'* && ! $typed == *'seen[--total-combos]'* && ! $typed == *'seen[--beam]'* && ! $typed == *'seen[--max-path]'* && $mech -eq 0 ]]; then
  options+=("--combo-policy=auto")
fi
unused "$d/$name.log"; unused "$d/$name.png"; unused "$d/$name.jpg"
unused "$d/$name.ref.raw"
device_ready
py=$(repo_python "$tools")
record "$d" "$name | guarded spin ${options[*]} | $name.log"
rc=0
"$py" -B "$tools/spin_one.py" "$d" "$name" "${options[@]}" || rc=$?
record "$d" "$name | guarded spin exit $rc | do not retry automatically" || true
grep -E 'POLICY |SOLVE ms|ABORT=|MAX_MOVES=|ESCALATE |LADDER_WORK|WIDE_|TOTAL_RUNG|TOTAL_WORK|NOT_FOUND' "$d/$name.log" || true
if (( rc != 0 )); then exit "$rc"; fi
# snap_pair can call exit. Keep its status separate from the executor result.
if (nap 9 && snap_pair "$d/$name"); then
  record "$d" "$name.png | captured after guarded spin" || true
else
  snap_rc=$?
  msg="$name | follow-up capture failed (exit $snap_rc) | executor exit $rc | do not repeat the move"
  printf '%s\n' "$msg" >&2 || true
  record "$d" "$msg" || true
fi
# Work order 56: ONE STATUS line read by code from a fresh native frame, so the model need not open a picture on an ordinary
# turn. It only reads (no touch), and it never changes the exit code. Failure to read it prints a STATUS line of `?`.
# Work order 63: TOS_WAVE=N[/TOTAL] names the wave of this move; wave=n/total is then printed while wave_changed=no (work order 118: wave= is only a number, wave_changed= is the one wave signal).
wave_args=()
[[ ${TOS_WAVE:-} =~ ^[0-9]{1,2}(/[0-9]{1,2})?$ ]] && wave_args=(--wave "$TOS_WAVE")
# Work order 90: --run keeps the wave state in the run folder (wave_change.py) and adds wave_seen=; an arena battle (--arena, --defender, or the arena mark that status.py sees on the frame: work order 118)
# adds the entry of the defender list, or READ_DEFENDER, above the STATUS line. The STATUS line is always the LAST line.
arena_args=()
if has --arena || has --defender; then arena_args=(--arena); fi
if has --defender; then arena_args+=(--named "$defender"); fi   # issue #115: the name is known while the wave is the same: no READ_DEFENDER for it. It is no read (--defender of status.py would be one)
status_out=$("$py" -B "$tools/status.py" --capture --ref "$d/$name.ref.raw" --plan-log "$d/$name.log" --run "$d" ${arena_args[@]+"${arena_args[@]}"} ${wave_args[@]+"${wave_args[@]}"} 2>/dev/null) || true
status=$(printf '%s\n' "$status_out" | grep '^STATUS' | tail -n 1) || true
printf '%s\n' "$status_out" | grep -v '^STATUS' || true
[[ $status == STATUS* ]] || status='STATUS wave_changed=unsure hp=? enemy_hp=? enemy_cd=? board=? screen=? changed=? combos_seen=? error=status_unreadable'
printf '%s\n' "$status"
record "$d" "$name | $status" || true
exit "$rc"
