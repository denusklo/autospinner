# Battle playbook

Code is the source for limits, exit codes and timings: `scripts/spin.sh`, `turn.py`, `drag.py`, `freeze_live.py`, `touch_profile.py`, `stage_plan.py` and their `test_*.py` files. Run a script with `--help` or read its constants instead of looking for them here. This file keeps only the rules the code cannot enforce.

## Prepare one battle

1. Match the stage, difficulty, cost and enemy skills to the live preview and the wiki. Confirm the user's stamina approval.
2. Inspect the current team. Do not change teams without explicit approval. Choose the official helper.
3. On 戰鬥準備 open 關卡資訊 and inspect each wave's enemies (HP, attack, defense, CD, skills) against the wiki.
4. Read stamina with `screen.py`. Before 確定 scan the preparation screen (rules in the [phone tour skill](../SKILL.md#required-ocr-checks)). Capture the first wave after approved entry.

Use a new run folder per battle. Live scripts require `TOS_SERIAL`; offline tests and OCR on saved images do not touch the phone. `prep.sh` taps once per call; inspect each result and stop if a control moved. `enter.sh` taps once and **spends stamina** without reading the stage title: compare stage, difficulty, cost and the visible 確定 with the approval first. `spin.sh RUN_DIR NAME [options]` plays one approved ordinary turn through a dry solver run and the guarded executor. Exit 3 means uncertain: never repeat the move.

OCR (`ocr.py --expect`) reads a name or label. Never connect an OCR exit code to a tap command. No OCR measurement establishes tap safety.

### Compare each captured battle board (shadow only)

Run `phone/tools/shadow_board.py` on every saved battle board; inspect the image first, since the tool cannot tell a board from a dialog or a moving board. It sends no input. Give comparison references only for the **same board before the move**, from a capture log, not a solver plan. The classifier never decides a move. If readings disagree, inspect the full PNG and keep the crop for labeling. If the board or an effect is uncertain, stop. Never turn predictions into solver input or bypass a drag guard.

**Ask when unsure:** stop if a rune or overlay is uncertain or a new state appears; use `phone/tools/ask_user.py RUN CELL... --image FRAME.png`, wait for the user, and add a scoped rule here for each user-confirmed new state before planning around it. Review disagreements after each session with `phone/tools/feedback.py`, `review_ui.py` and `retrain.py` (`--help`); see [Rune states](#rune-states-and-saved-rules).

## Play a stage plan

Before entry find or write a [stage plan](../plans/SCHEMA.md) for the exact stage and difficulty and validate it with `stage_plan.py`. Inspect each preview against the plan, including both boss bars and random enemies. Record approval, stage, cost, team, helper and turn limits in the run log. Do not enter on a mismatch. For the arena, specialize the template from this tower's preview, never from its color or a previous defender.

`turn.py --plan PLAN` omits `--wave` for automatic identification on a fresh settled frame; it needs a reviewed scene in the [plan evidence directory](../plans/SCHEMA.md#wave-evidence-optional) or a verified `--wave-ref`. Or select the verified starting wave yourself with `--wave N --wave-ref PNG`. Do not supply solver flags with a plan; to shorten a route, lower `max-path` in a plan copy and validate it. Name private references `PLANID-wN.png` for `--wave-refs DIR` and use only references whose stage, enemies, phase, party and skills you verified. Never name a capture by presumed turn count.

After a confirmed drag the loop can select only the immediately following wave, and only with an exact counter or two agreeing signals (artwork, skill icon, enemy name). On uncertainty stop for manual identification. A transient warning always stops play. The turn limit and the no-resend history do not reset at a wave change. On a stop inspect the fresh screen and the log, resume an identified ordinary wave with its own `--wave N` and reference, and never reuse a stale route.

`agent`, `puzzle-dry` and the PvE freeze modes return a handoff, not a drag. For 後有追兵 W7 follow [puzzle-shield](../../../../docs/game/puzzle-shield.md) on a fresh frame and verify the exact isolated Dark T. For 進入桃山的契機 W7 inspect skill 204 and use the freeze procedure only under the applicable approval. A plan gives no timing claim and no authority to clear a dialog.

## Fast turn loop

Use `turn.py` only inside an approved battle on a researched ordinary wave. Do not start it on a shield that needs a special route, a skill, a hidden rune type or 潘朵拉盒子. It never enters or leaves a stage. No OCR reading, model prediction or earlier turn grants approval.

At wave setup identify the stage, difficulty, enemy and phase, save one native fast PNG with `drag.py --capture-ref`, verify the wave on it, and keep it for the whole invocation (never a resized screenshot). Choose flags for **this wave only**. Phases that look identical cannot be told apart; handle an ambiguous phase outside the loop. Example: `turn.py RUN_DIR --wave-ref PNG --first-combos 5+ --first-wave-no l --max-turns 4 --min-hp-percent 60`. Enemy CD readings are advisory unless you set both `--stop-cd` and `--enemy-count`.

The loop sends a route at most once per board layout. After touch-down even an uncertain drag counts as an attempt. Use one controller at a time and keep the same `RUN_DIR`. On exit `2` read the JSON `reason`. `turns.jsonl` and `actions.log` hold the evidence; a missing record does not mean no touch occurred. A retry dialog (`重試`), level-up panel or summoner reward panel is a handoff; the loop never taps or claims them. **Never resend the move or the release after an uncertain drag.** Do not loosen checks or add a mask to continue.

On handoff inspect a fresh screen, the stopped turn and the approval. Special turns follow [Plan from a full PNG](#plan-from-a-full-png). Never withdraw or tap a dialog to clear a refusal. If the wave changes, inspect it and choose a verified reference and flags for that wave.

## Freeze probe

Some enemy skills show information only after the move starts: weathering (185, 204), question-mark runes (285) and the required first-batch combo count (703). `scripts/freeze_live.py` touches a start cell, steps one cell, holds, pauses the game process, reads the frozen screen, plans from the held cell, resumes and finishes the route. Modes `weather`, `reveal`, `orbs`; `--help` lists the options. The user authorized the process pause for PvE on the user's rooted phone; a normal battle approval also needs the stage approval.

**PvE only.** The tool refuses unless the idle frame shows the PvE coin icon (the arena shows a trophy and score). Do not use it in the arena or in any battle against other players.

Choose `--start` and `--step` as two neighbouring cells that are not weathered, locked or sealed; in weather and orbs modes their runes must have different colors. After `--` only offline solver options are allowed. Never retry a probe on the same turn. On exit `3` inspect the screen and never resend. `scripts/freeze_probe.py --archive` audits saved evidence without a device.

In orbs mode the agent counts the white 光球 on the frozen frame (`RUN_DIR/frozen.png`) and writes 3, 4 or 5 to the answer file named in the log; no valid answer releases in place. `phone/tools/orb_count.py` is a counter that refuses when unsure. `--orb-detector shadow` (default) only logs it next to the agent answer; `auto` may select the count only when confident, and a contradicting agent answer releases in place. Compare the shadow records over many turns before trusting `auto`. Wi-Fi ADB needs `--fresh-limit` (8 for Wi-Fi) because one screencap takes several seconds; confirm the serial is the right phone first.

### Demo mode

`--demo` (weather and orbs) proves a skill several times on one stage entry without killing the enemy. All probe safety rules stay. Only the route differs: the best route is saved but not sent (weather sends only a short contact route to a new mark), and the finger is released in place. Evidence goes to `RUN/demo-ID-*`.

## Allowed spin options

`spin.sh` validates every option before device access (`scripts/spin.sh` is the list); each option may be used once, and it refuses `--board`, `--check`, `--confirm` and `--rounds`. For a board file use [Plan from a full PNG](#plan-from-a-full-png). Do not combine `--first-runes` with `--first-combos` or `--first-attr-combos`.

## Match the skill to the solver setting

`X` means the specified rune type. Pandora needs at least five total combos for the large multiplier. Cascades count for the leader, not for first-batch conditions.

| Enemy skill | Setting or action |
|---|---|
| 反首消X符石盾 / 連擊零化【X】 | `--first-wave-no X` prevents a first-batch match of X. |
| 三屬盾 / 五屬盾 | `--first-wave-have=w,f,g` or `=w,f,g,l,d`: match those colors in the same first batch. |
| 累積 N X 符石盾 | `--clear-all X` each turn; drop `--first-combos` while the shield prevents damage. With fewer than three X runes play for combos to refill the board. Inspect the remaining count after each turn. |
| 固定 N 連擊盾 / ≥N Combo | `--first-combos N` for exactly N; `N+` for at least N. |
| Enemy skill 581 | On the enemy attack turn fewer than seven **total** combos costs 100% HP. This is not a first-batch shield. |
| 首消全X盾 | `--clear-all X` clears every X in the first batch. |
| 十字盾 | `--puzzle cross --dry`. A Heart cross satisfies the cross shield. |
| 十字盾【≥1組X】 | `--puzzle cross --puzzle-type X --dry` with the required color. |
| 拼圖盾 + 首殺盾 | `--puzzle auto --dry` for the fixed outline. Compare the detected mask with the screenshot, then plan with the verified mask, color and `--first-combos 5+`. |
| 泡沫符石 (6951) | Mark each bubble `x!` in the board file; use the [bubble check](#bubble-runes) before a guarded drag. |
| 電擊 N 顆 | Board file with `^` on each shocked cell; avoid them on the route and clear them with a match. |
| 碎裂 | Board file with `x!` on each shattered cell; do not touch or dissolve them; expect fewer first-batch combos. |
| 始終盾 / 指定起點終點 | `--start c,r --end c,r` with the visible cells. |

Rune state **Iced** (skill 491, wave 3 of 瘋拆禮物夜, user-confirmed 2026-12-04): on the first turn all 30 runes can match, so use base colors in the dry plan and clear as many iced runes as possible; each iced rune left cannot match for the next three turns. Do not apply the first-turn rule to a later turn without examining the new board. The purple skull at `(5,0)` is the Pandora team's 災害 position mark: a marked rune counts as its normal color and the skull does not prevent contact or a match. If ice or another effect is also present, apply that rule separately.

## Touch profiles and calibration

`TOS_DRAG_PROFILE` (default `conservative`; `fast`; `custom:STEPS:MS:DWELL`) is read by `touch_profile.py`. `fast` is a calibration candidate, not a measured safe speed. No profile changes solver targets, route limit, scene checks or release policy. `drag.py --route-timing PLAN` compares scheduled delays offline; they are not measured turn times. Never change a profile to retry an uncertain drag. Do not reconnect or resend after a MaaTouch fault. Direct Node input is deprecated (`--legacy-live`, manual use only).

**Live calibration is for the commander only:**

1. Get approval for the exact stage, stamina budget and recording (use ordinary waves on a cheap stage; stop before hidden runes, a timed mechanic or a special wave).
2. Fix the sample size before entry (for example 10 scorable turns per profile), starting with `conservative`, with the same device, transport, route limits and combo targets. Include straight moves, turns and reversals.
3. Save the starting board, dry log, gate result, post-drag frames and a video that shows the release before any dissolve. Read the 30 colors independently from the release frame and compare with `drag.py --route-timing PLAN --observed-board ROWS.txt`; also compare corner motion on video, because equal colors can hide a missed swap.
4. An unreadable release or swap is **unscorable**, not a pass. Do not compare new skyfall runes with the predicted swap layout. Never repeat an uncertain move to obtain a sample.
5. Stop a profile on a missed swap, mismatch or uncertain send. Choose the fastest profile only after a full sample with zero misses and no unresolved outcomes; otherwise keep `conservative`. This does not authorize a live trial or a new default.

## Plan from a full PNG

1. **Before planning** capture the gate reference with `drag.py --capture-ref REF.png` (a new path in the run folder; no touch). Inspect it and plan from that board. Do not replace it after planning. Read cells and effects from it; stop if any cell is unclear.
2. The puzzle reader needs 1080x2340: derive a separate planning image with `ffmpeg -n -i REF -vf scale=1080:2340:flags=neighbor -frames:v 1 OUT.png`. Never use the enlarged image, a separate screencap or a preview JPG as the gate reference. If you need a full screencap to read an outline, check all cells, overlays and the outline against the gate reference; stop if you cannot establish a match.
3. Fixed outline: `node phone/autospin.js --puzzle auto --puzzle-image PNG --dry` and compare `PUZZLE_MASK` with the outline. For a specific color and five combos add `--puzzle-type COLOR --first-combos 5+`; for a cross use `--puzzle cross`. Puzzle and cross modes stay `--dry`.
4. Uncertain puzzle cell: see [Non-gold outlines](#non-gold-outlines-and-uncertain-puzzle-cells). Ordinary board: inspect a zoomed crop of each uncertain cell, transcribe base type and overlays from the PNG, and run `node phone/autospin.js --board BOARD --dry` with the shield settings. Do not guess a base type.
5. Save the complete solver output as `PLAN`. For a `[TOS]` log require `[TOS] DRY_RUN=1` on the last nonblank line, all `*_RESULT` lines `ok`, and no `MISS` or `ABORT` anywhere. Do not extract the path to bypass a refusal. Inspect the start, path, shield condition and combo count (`drag.py --plan-test PLAN` checks the log without input).
6. **Before every send, visually compare a fresh screen with the planning reference and the complete dry plan:** all 30 rune types, overlays, start, route and masked cells with their neighbors. If any detail differs or cannot be read, stop. Neither the pixel gate nor a shadow prediction establishes identity. For the approved turn only, run `drag.py RUN_DIR FAST_REF PLAN`. If a guard refuses, stop. Never withdraw from an arena battle to clear a refusal.
7. Send the accepted path once. Read the screen check; a large visual change does not prove a swap. Continuous animation can prevent confirmation: do not enlarge the mask or repeat the drag. `drag.py` exits `0` changed board stable (inspect the result; not proof every move reached the game), `1` stopped before touch-down, `3` touch-down attempted but inconclusive (inspect the phone and `actions.log`; never resend the drag or the release).

The gate compares unmasked cell pixels with fixed thresholds (`drag.py` constants) and never uses a rune classifier. **Known gap:** adjacent animated cells can hide a swap and a corner mark can change too few pixels. A passing gate cannot replace the visual check before every send. If you cannot distinguish the runes or effects, plan manually or wait a turn. Do not add masks to clear a refusal. Passing an archived pair never establishes the current board or authorizes a drag.

Offline checks (no ADB): `drag.py --gate-test`, `--plan-test`, and `test_tolerant_gate.py`, `test_guards.py`.

## Animated cells

Start with no mask. Ordinary lock shimmer needs none; the archived 黃金之日 精英級 shocked Heart at `1,1` does.

1. Identify each animation visually and verify its base, effect and solver representation. If you cannot establish the board state, stop.
2. Name each animated cell in the board file (zero-based `column,row`, for example `# 1,1 shocked Heart`). `drag.py` does not read the board file; compare it with the explicit list yourself.
3. List at most six cells, check the boundaries to neighbouring effects, and keep the path off every listed cell including start and end. Use the same quoted list with `--plan-test`, `--gate-test` and `drag.py RUN_DIR FAST_REF PLAN --animated "1,1"`. The gate skips the listed positions, not their neighbors. If the gate refuses, stop.

## Bubble runes

A bubble prevents dissolution, conversion and explosion of its rune. A clear directly above, below, left or right frees it; a diagonal does not. While any bubble remains, team attack is zero.

1. Mark each bubble `x!` in the `--board` file.
2. Run `--dry` with several `--beam` and `--max-path` settings and read `FIRST_WAVE_CLEARED`.
3. Require, for **each** bubble, at least one of its four direct neighbors in that list. Discard the route otherwise.
4. Use one guarded drag for the accepted route.

## Non-gold outlines and uncertain puzzle cells

- **Outline error:** a thin dotted outline made `--puzzle auto --dry` report `Puzzle outline border is partial or ambiguous`. Read the mask from the current PNG and give it manually (`--puzzle 'c,r;c,r;...'` with the same `--puzzle-image`); do not reuse an example mask for another outline. Stop if the frame is unclear.
- **Cell error:** image mode refuses an "uncertain or modified" cell (for example an enhanced rune). Transcribe the base types of all 30 cells in row order from the PNG. Stop if a type, or an overlay's effect on the route, is unclear.
- **No route found:** if `planPuzzle` finds none, extend a base route with random adjacent moves and accept only a route that `verifyPuzzle` in `phone/puzzle-route.js` confirms. Check the first-batch combo count before a guarded drag.

## Arena (競技場)

Use **挑戰競技場**, not 晉階試煉, for the 競技場戰鬥 task. **Never withdraw** (a withdrawal uses a ticket and gives no score or task credit). Preparation (戰鬥準備) spends no ticket; one entry costs one ticket; stop at zero tickets or an unclear cost and never buy a refill. Tickets reset at noon. Inspect each defender's skills (the tower color does not tell them) and read each wave against the shield table; do not use 刷新 (cost unverified). Choose an approved helper; no mercenary and no team change. After a result read the remaining tickets and the task bar; stop if the counter did not advance. 戰力點: zero HP costs 30% of the points, zero points loses; there is no stone revival or 龍刻. Rank uses remaining points, turns, highest combo, last-turn damage and clear time.

## Team and stage rules

- Before entry check title, difficulty, cost, NEW/CLEAR and backpack space. A first-clear reward is not a repeat reward. A relic (遺跡特許) coin fee applies on entry; stamina approval does not authorize it. A 神木之芽 is not a Magic Stone.
- **潘朵拉盒子** is a turn-start 龍脈儀 team ability, not a portrait skill or 龍刻脈動. Inspect the gauge before use. For three turns the outer columns cannot dissolve or explode and each real combo adds six counted combos; use `--sealed 0,5` only while it is active. An Elf mark alone is not enhancement. Five total combos give the leader pair its large multiplier. A damage estimate alone does not establish a clear.
- Locked runes move and match; do not mark them `!`. Inspect each active-skill portrait after a reset; saved CD readings are not readiness.

## Rune states and saved rules

If a rune, card or effect is uncertain, stop input and ask. Only the user's answer on the review page counts (not chat, a model, an outcome, or an answer to an older prompt). Do not edit `review/labels.csv` or transcribe chat. Manual agent labels need `source=visual`, an explicit `base:variant` and an evidence file. Models are advisory and never authorize a tap.

- **Briar** (fixed to the tile): the route may cross but not end on it. **Thorn** is the black fence. **Shocked** is one state. **Iced** is the matchable first turn of skill 491; **Frozen** is the later ice shell. **Burning** marks the fire trail. `edgeNoClear` and `noSolvable` are different effects. **Shield** and **Curse** travel with the rune. A **Hurricane** covers a column. A question mark hides the base; a disguised rune imitates another color and needs independent evidence.
- Handling rules: normal, clear only if useful, must clear, must not clear, do not touch, unknown. When the user confirms a **new state**, add a scoped rule here (name, appearance, cells, handling, evidence) before planning around it.
- `phone/tools/known_states.py` reads saved answers and does not recognize new marks. `--crop` alone always stops; add `--disguise-ruled-out` only with independent evidence for **this cell** (whole 180x180 cell, never masked or resized). With evidence for the base and **all** states use `--cell BASE STATES`. Exit 1 or a null token means stop. Conflicts (equal-time answers, identical pixels with different labels, conflicting handling) mean stop.
- An enhanced rune, Elf emblem or Pandora skull keeps its base color. `do not touch` (`!`) forbids pickup and swap but permits matches; use it only for ordinary states and weathering. Shattered, shocked and frozen cells and combinations such as `frozen;weathered` stop. Never turn `must clear` into ordinary handling.

## Phone and tool hazards

- Before every action batch require `mWakefulness=Awake` and the game in the foreground. A sleeping phone can return a black image, all `Wood!` or "did not settle". Never unlock the secure lock screen; ask the user.
- A full PNG over Wi-Fi can take about 30 seconds; use the small JPG for navigation only. If the fast reference or gate capture fails, stop; do not substitute a resized screencap or a preview JPG.
- In Git Bash use `MSYS_NO_PATHCONV=1` for `adb pull` with `/sdcard/...` paths. Avoid escaped Windows paths in `node -e`.
- Enhanced (sparkling) runes can stop the board from settling. Use the last complete settle rows or read all 30 cells from a full PNG. If any cell is unclear, stop; then `--board BOARD --dry`, inspect the plan, and use the guarded drag for the approved turn.
- On animated boards `--check` or settle can take more than 60 seconds. Use `timeout`; inspect the log and a new screen before any further action.
- At the level-up screen (level 400 to 401) 返回選單 does not respond; stamina above the cap does not rise. Read the actual stamina before the next budget decision.
