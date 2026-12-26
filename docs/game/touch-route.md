# Touch route for the 心動值 teams (work order 88)

**Status:** built and replay-tested. **Proven on the emulator, not on the phone** (`phone/screenshots/arena-task/EMU-HEART-REPORT.md`, custom stage, lent All Max cards):
- The touch rule is `enter`: +3 for every step INTO a cell of the member's column. The pick-up cell does not count; a cell entered again counts. The ally column (5) counts for the ally.
- First batch: +8 per rune of the member's colour or Heart, and +8 more per rune of the member's race. Cap 300 per member (十香: 1000). 心動值 carries over turns.
- Only the [攻] members gain: in the user team columns 0 and 1 (四糸乃 x2) and 5 (the ally 十香). 琴里, 令音 and 士道 gain nothing.
- 攻略 is launched by a tap on the glowing portrait (100 or more) AFTER the release, during the dissolve; it resets that member to 0. With NO group dissolving the tap does nothing (proven twice): the route must end with at least one group, and several groups give a longer window for up to three taps.
- The move timer is 5 s; the emulator drag made about 95 to 100 steps in 5 s (a zig-zag in columns 0 and 1 gave about +145 to each).
The real phone has not run any of it: the probe (below) is still the first live step. Rule `distinct` stays an option (`--touch-rule distinct`).

## Why

The team skill of the DATE A LIVE collab (team 1-29, `phone/screenshots/gods/TEAM-1-29.md`) says: 「每觸碰[該]成員直行時，該成員的心動值 +3」, 「每首批消除 1 粒[該]成員屬性符石或[心]，該成員的心動值 +8」, and at 心動值 100 or more a member's 攻略 deals 100兆 that ignores enemy skills. The ordinary solver only looks for combos, so it never makes the many touches that the video team makes with one long drag (140 to 180 points per member in one move; `phone/screenshots/arena-task/GODS-VIDEO-REPORT.md`, ADDENDUM).

## How the planner works

`phone/touch-route.js` (planner) and `phone/touch-mode.js` (command line side) are called by `phone/autospin.js` when a `--touch-route` or `--touch-probe` flag is there. They are a module beside the solver because the solver stays the one place that knows every demand.

1. The solver finds its normal route (the **net route**) with every demand of the command line (`--first-wave-no`, `--clear-all`, `--stop-cell`, shields, the combo policy). The net route may use at most `budget - touches wanted` cells (`TOUCH_NET_LIMIT`). With `--touch-priority=demands`, a second solve may use the whole budget when the first found no plan.
2. A **padding walk** is inserted at the net cell where it is cheapest. The walk goes out and back over the same cells on a tree of cells (a vertical line in each chosen column, joined by one row, the spine). A swap is its own inverse, so every swap of the walk is undone, and the release board is exactly the board of the net route. So `BOARD_AFTER_ROW`, `FIRST_WAVE_CLEARED` and every `*_RESULT` line are the solver's own, and no demand can be broken by the padding. The price: the walk crosses the board twice to come back (3 steps each way from column 1 to column 5, about 11 steps in all that enter columns 2 to 4 and the target columns on the way). A route that crosses once would end far from the net route and scramble the board: it is not built. A walk round a cycle of cells would turn the runes round: the planner never makes one, and `verifyRoute` checks the swaps one by one.
3. Cells that the padding may enter: plain colours with no overlay, no flag, no special rune on them, not in `--stop-cell` or `--animated`, not in a sealed column. The held rune must be plain too. A column whose line is cut by a blocked cell is served by a shorter line (or, when no cell above or below is free, by a run between the cell and its neighbour on the spine row).
4. Search bound: at most 400,000 padding walks per planning (31 insertion points x 5 spine rows x 720 column orders = 111,600 at most). The log prints no wall-clock value.

Not done (said): the solver is not steered to Hearts or member colours in the first batch (+8 each). `--touch-members 0:w,1:w` only prints the score (`TOUCH_FIRST_BATCH_POINTS`). To ask for them, add the existing demand `--first-wave-have=h,w` (at least one Heart and one Water rune in the first batch): the solver then keeps it, and the padding cannot break it.

## Flags (all dry, `--board FILE` only, plain runes)

| Flag | Meaning |
|---|---|
| `--touch-route` | the mode |
| `--touch-cols 0:34,1:34,5:34` or `--touch-points 0:100,...` | touches per column; points / gain, rounded up. **Default (neither given): `--touch-points 0:100,1:100,5:100`**, the three attackers to 100 each (34 touches each) |
| `--touch-gain 3` | points per touch |
| `--touch-have 0:30,...` | the 心動值 that a member has now (carry-over); with `--touch-points` fewer touches are planned |
| `--touch-cap 5:1000` | cap per member; default 300, column 5 (十香 as ally) 1000. A target above the cap is refused |
| `--touch-attackers 0,1,5` | the [攻] columns; a target column outside this list is refused (that member gains nothing) |
| `--touch-rule enter` (default) or `distinct` | `enter`: every cell that the held rune enters in column k is one touch, also when the same cell is entered again (proven on the emulator). `distinct`: every cell counts once (5 per column at most). The pick-up cell counts under neither |
| `--touch-steps N` | the steps that the move allows: the operator measures N on the phone (emulator: about 95 to 100). It is the budget |
| `--touch-budget N`, `--touch-budget-source TEXT` | the same as a number from `touch_budget.py` (it uses `route_limit.py`); give `--touch-steps` or `--touch-budget`, not both |
| `--touch-min-groups N` | at least N groups must dissolve (default 1: with no group the plan is a MISS) |
| `--touch-priority touches` or `demands` | which one is given up when both cannot be met (see the log: `TOUCH_GIVEN_UP`, or `TOUCH_RESULT ... MISS`) |
| `--touch-order auto` or `given` | try all orders of the target columns, or keep the given one |
| `--touch-members 0:w,1:w` | colour letters per column, for the first-batch score (race runes are not on the board and are not counted) |
| `--animated c,r+c,r` | cells that the route never enters (the solver treats them as `--stop-cell` and must not end on them) |
| `--touch-probe=N --touch-probe-col K` | the probe (below) |

Log lines: the usual `PATH`, `BOARD_ROW`, `BOARD_AFTER_ROW`, `FIRST_WAVE_CLEARED`, `DRY_RUN`, plus `TOUCH_ROUTE`, `TOUCH_STEPS` (budget, steps used, steps per column, the steps that cross columns that are no target), `TOUCH_COUNT`, `TOUCH_COUNT_OTHER_RULE` (the same route under the other rule), `TOUCH_POINTS` (start value + 3 per step, capped, attackers only), `TOUCH_GROUPS`, `TOUCH_LAUNCH`, `TOUCH_UNPROVEN`, `TOUCH_RESULT` (ends in `ok` or `MISS`; `drag.py` refuses `MISS`), and `TOUCH_NEEDS_CELLS` when the budget is too small.

## Budget and timing (`touch_budget.py`, no device)

`python .agents/skills/tos-phone-tour/scripts/touch_budget.py --profile fast-hold [--plan PLAN]` prints, for each profile, the worst-case route limit (`route_limit.max_moves`) and the exact limit for a route that runs up and down one column, then the flags for autospin. Move time: 5 s base (`route_limit.DEFAULT_MOVE_TIME_MS`). No bonus is written in the leader skill or the team skill of team 1-29, so none is assumed. The source of the video's 14 to 18 s moves is **unknown** and is not used.

| Profile (5 s) | worst case | column run (exact) |
|---|---|---|
| fast-hold (USB) | 120 cells | 141 cells |
| wifi-hold | 48 cells | 59 cells |
| conservative | 23 cells | 29 cells |

3 columns x 34 touches (102 touches) plus the way across the board need about 114 steps: USB fast-hold fits (120). The emulator's 95 to 100 steps give about 87 to 90 points for each of the three (MISS for 100 each: the log says so); the first batch adds 8 per own-colour or Heart rune, so ask `--touch-points 0:80,...` only when the first batch is known to give the rest. Over Wi-Fi a touch route cannot reach 100 points for one member.

## First live use (needs approval of the stage and the stamina)

1. USB, `TOS_DRAG_PROFILE=fast-hold`. Measure N, the steps that one move allows (the emulator made 95 to 100): run `touch_budget.py` for the number of the profile, or count the steps of a probe drag. Pass it as `--touch-steps N`.
2. **Probe first** (the emulator proved the rule; the phone has not run it). Capture the reference (`drag.py --capture-ref`), read the board, write the board file. Photograph the six 心動值 numbers while a rune is held (they show only then). Run `--touch-probe=10 --touch-probe-col K --touch-members K:LETTER`, then `drag.py --plan-test`, then the guarded drag. Read the numbers again. Expected: +30 for the member of column K (rule enter, gain 3, start cell not counted). If not, the log names the other readings.
3. Plan the real route: `--touch-route --touch-steps N` (default target: columns 0, 1, 5 to 100 each; add `--touch-have` with the numbers you read). Never send a log with `MISS`. The route ends with at least one dissolving group (hard condition); prefer several (`--first-combos=3+`).
4. After the release tap the glowing portrait of each member with 100 or more, during the dissolve (up to three taps, one hit each; the member goes back to 0). A tap before the move opens the skill dialog.

## Team profile hook (work order 87, not edited here)

A profile in `.agents/skills/tos-phone-tour/teams/*.json` can carry the facts of the engine, and the stage plan turns them into flags:

| Field | Value for team 1-29 + 十香 | Flag |
|---|---|---|
| `touch_gain` | 3 | `--touch-gain` |
| `points_needed` | 100 for each attacker (one 攻略 hit; 200 and 300 are later steps) | `--touch-points 0:100,1:100,5:100` (the default) |
| `column_of_slot` | slot k is column k-1 (slot 6 = the ally, column 5) | the column numbers |
| `attackers` | [0, 1, 5] | `--touch-attackers` |
| `touch_cap` | 300 each, column 5: 1000 | `--touch-cap` |
| `touch_rule` | `enter` | `--touch-rule` |
| `touch_steps` | measured on the phone (the emulator: 95 to 100) | `--touch-steps` |

## Two-phase route (work order 88, item 7)

Phone-proven by hand on the free custom stage (`phone-heart/cmd/tp1.txt`: 34 farming steps in column 5, then 41 solver steps: 「1st Batch: 4 Combo」, hearts 200/200/100 to 300/300/332, 2.9 s). Command:
`node phone/autospin.js --board B --dry --raw-board-log --touch-two-phase --touch-hearts 0:200,1:200,5:100 --touch-target 200 --touch-steps 120 [solver demand flags]`.
- `--touch-hearts` is the 心動值 that each [攻] column has NOW; `--touch-target` is the wanted value (default 200; at most the cap: 300, column 5: 1000).
- Phase 1 farms ONLY the columns under the target, with the fewest steps: steps = ceil((target - now) / 3) (a zig-zag in the column, ascending columns, along row 0 to the next one: the hand route of tp1). A column at or over the target gets no step. The first-batch gain is NOT counted (`--touch-count-first-batch` is refused: it depends on phase 2).
- Phase 2 is the normal solver on the board after phase 1, started at the held rune, with ALL the remaining steps (`--max-moves = budget - phase 1`), total combos first (`--total-combos=max` unless the command line names a combo target); the usual demand flags pass through.
- The log has the ORIGINAL board in `BOARD_ROW`, the whole route in `PATH`, the solver's `BOARD_AFTER_ROW`/`FIRST_WAVE_CLEARED`, and `TOUCH_TWO_PHASE`, `TOUCH_PHASE1` (steps, hearts predicted after phase 1), `TOUCH_PHASE2` (the solver line), `TOUCH_ROUTE`, `TOUCH_COUNT`, `TOUCH_POINTS`, `TOUCH_RESULT` (MISS when a column stays under the target or no group dissolves). `drag.py --plan-test` accepts it.
- Strict refusals: a board with a special rune, `--start`/`--end`, a stop or animated cell on the farm route, fewer than 6 steps left for the solver, no `--raw-board-log`.
- The step budget is checked by `drag.py` (a route above the move time with the packet margin is refused): 120 cells are phone-proven (4.4 s); about 127 is the limit on USB fast-hold.

## Taps after the release (work order 88, items 5 and 6)

`drag.py RUN_DIR REF PLAN --launch-slots 1,2,6` sends the drag and then one tap per named portrait in the same MaaTouch stream (USB, host schedule only: refused over Wi-Fi and on the device schedule; a late tap is dropped; a touch plan or a plan with taps longer than the move time is refused; after the taps the portrait row must be visible, else exit 3). The measured rule (emulator, "Window test with in-stream taps" in EMU-HEART-REPORT.md): `u 0`, wait 60 ms (`--tap-delay-ms`), then per portrait `d <n> x y 50`, 30 ms (`--tap-hold-ms`), `u <n>`, the next DOWN 250 ms after this DOWN (`--tap-gap-ms`, 100 to 350; 110 ms fired only 1 of 3 in a second emulator take), then 300 ms before the stream is closed. **Never more than one contact down at the same time** (simultaneous contacts left a pointer stuck in the Android InputDispatcher and blocked all input until a reboot): there is no simultaneous mode, the stream is checked before the first touch, and after the taps `dumpsys input` is read: a touching pointer is exit code 4 (`STUCK POINTER`, stop, REBOOT the phone), a state that is not positively empty (`TouchStates: <no displays touched>` on the phone) is `POINTER STATE UNKNOWN` on stderr (one plain read-only tap test); a drag that took the whole move time sends no tap (exit code 5, `MOVE TOO LONG`). Window (emulator numbers, parameters): the last tap must start within 600 ms and a plan of 1 or 2 groups gets at most 2 taps; 3 taps (up to 6) need a plan of 3 or more groups (last start within 1000 ms): `--tap-window-ms`, `--tap-short-max`, `--tap-cascade-groups`, `--tap-window-cascade-ms`. `--launch-min-groups 2`. Guards, dry mode (`drag.py --tap-test PLAN --launch-slots 1,2,6`) and the operator recipe are in `drag.py --help` (section TAPS AFTER THE RELEASE). Portrait geometry: `layouts/CURRENT/geometry.json` "portraits" (slot k = column k-1; slot 6 = the ally; tap y 1090). Not phone-proven: first live use on a free custom stage or the emulator, never on the real stage.

## Work order 89: repeat runs of the 心動值 stages (facts of the two clears of 2026-12-15)

- **Plans:** `plans/diva-hell.json` (為歌姬獻上喝采 地獄級) and `plans/gods-rift-nightmare.json` (record; the stage ended) carry the plan field `engine` (entry checks, base touch flags, 悸動 floor, stop rules, hand-off rules, what never to do, the recipe after the clear) and the wave field `heart` (variants, bars with the hits needed, moves with casts, hearts, launch slots and flags, hand reasons). `stage_plan.py` checks them against the team profile `teams/1-29.json` (block `engine`: attackers, touch rule, launch rule, proven actives). The casts are INSTRUCTIONS for the operator: the tools never tap a skill portrait or a selection prompt.
- **Gate rules that this work order opened or named** (each with its evidence and first-live-use check in `REPORT.md`, section WO89): the state `position` reaches the gate (the answer of 2026-12-12 was blocked by an open free-text question of the same cell); position cells are known marks in the badge rule; `drag.py --shocked "c,r ..."` (up to 12, picture test, route enters none); GO/END on a badge board; the 血浴地型 overlay is a named state (still refused); `LAUNCH launched=n/m still_charged=[...]` after a move with taps (a picture test of the portraits, never a retry; `LAUNCH unsure` when the picture does not decide: look at the phone); `--max-moves N` on `spin.sh` and `turn.py`.
- **After a clear (operator recipe, game buttons only):** read every screen before the next tap: new-card page tap (540,300); SKILL LV UP, 刷新個人紀錄, 成就達成 tap (540,1800) each; 戰鬥結算 read (零石通關, coins, Exp, loot), then 返回選單 (90,2160); the stage list; back arrow (105,290) twice; a 獲得任務獎賞 dialog: 確定; a mission page: close with X (980,95), claim nothing. **Never press BACK first** (it was missed twice: the result screens decide the next tap) and never 離開戰鬥.
- **The operator loop:** `heart_run.py PLAN --show` (the operator sheet of the stage), `--replay RUN_DIR --moves 1.1=90,...` (dry mode: the plan must reproduce the recorded plans of the clear; 13 of 13 moves of 地獄級 and the 10 plain moves of 諸神 reproduce), `--gauge FRAME` (the 悸動 number: 50 at the start of 地獄級, 55 after the first Heart batch) and `--play RUN_DIR --prep-frame FRAME [--start N]` (PRINT-ONLY: it checks the team, reads the gauge before each cast, prints the cast as an instruction, checks the board that the cast makes and prints the planner and drag commands; `--send` is refused, the send path was never run and was removed in round 3 of the review; a touch-route or hand move stops). The commander sends by hand. Not run on a phone yet.

## Work order 93: glass shields (加護) in the touch planners (issue #2)

- **A shielded rune may be MOVED under every shield rule.** The rule is about dissolving (`clear_none`: "no shielded rune is in any group of any batch", `rune-states.md`); a swap dissolves nothing, and the solver itself moves shielded runes. The padding is a closed walk that returns every swap, so the release board and every `*_RESULT` line stay the solver's own.
- **Padding:** the held rune may be a shielded one (m395, m399: the route started on a glass rune and the padding found nothing: `1:3/34 ... MISS`). First try: the walk uses cells without a shielded rune. When that does not reach the touches, a second try may also enter cells with a shielded rune; the better plan stands and `TOUCH_PADDING_SHIELD=` says which. Replay on the m395 board: before 1:2/34 MISS, now 1:34/34 in 56 of 60 cells, `SHIELD_RESULT=cleared 0 of 7 ... clear_none ok`. A plan that cannot meet the touches still says MISS.
- **Two-phase:** `--shield-rule` and `--shield-cell C,R` (repeatable) work with `--touch-two-phase`. Phase 1 only swaps, so it moves the shields; phase 2 gets the moved cells; the plan log lists `SHIELD_CELLS`, the `+` of `BOARD_ROW` and `SHIELD_CELL_OVERRIDE` for the ORIGINAL board (the board that `drag.py` checks), `BOARD_AFTER_ROW` and `SHIELD_RESULT` come from phase 2, and the verify step compares the `+` cells after the whole route with an independent walk. Replay on the m144 board (12 shielded runes, clear_none): `SHIELD_RESULT=cleared 0 of 12 (first batch 0); rule clear_none ok`.
- **Not proven on the phone:** a touch route with shields has not been sent as a move with this log. First live use: read `TOUCH_PADDING_SHIELD`, compare the board after the release with `BOARD_AFTER_ROW`.

## Work order 93: start on a portrait (起動浮標, item 3)

`--start-portrait N --portrait-colour L` of `--touch-route` and `drag.py --start-portrait N` (see `help/drag.txt`, section START ON A PORTRAIT). The planner changes the board before the solve (the top cell of column N-1 becomes a plain rune of the card colour, without shield or badge), pins the start there, and writes `START_PORTRAIT=` and `START_PORTRAIT_RESULT=` (MISS when the start cell or the cell where the held rune lands is in the first batch: `drag.py` refuses a MISS plan). Two-phase and the probe do not take it. `cr396.mp4`, frame by frame: from the first touch frame the board lights up (it is dimmed before), the card face of the member lies on the start cell and the rune that was there is nowhere on the board; the face travels with the finger and every rune it passes moves into the cell it leaves. What happens to the displaced rune is NOT proven. Evidence sends: m392 (slot 4) and m396 (slot 6).
