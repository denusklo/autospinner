# Touch route for the 心動值 teams (work order 88)

**Status:** built and replay-tested. **Nothing here is proven on the phone.** What the game counts as a touch, the gain per touch and the column-to-slot map are assumptions until the probe has run (see "First live use").

## Why

The team skill of the DATE A LIVE collab (team 1-29, `phone/screenshots/gods/TEAM-1-29.md`) says: 「每觸碰[該]成員直行時，該成員的心動值 +3」, 「每首批消除 1 粒[該]成員屬性符石或[心]，該成員的心動值 +8」, and at 心動值 100 or more a member's 攻略 deals 100兆 that ignores enemy skills. The ordinary solver only looks for combos, so it never makes the many touches that the video team makes with one long drag (140 to 180 points per member in one move; `phone/screenshots/arena-task/GODS-VIDEO-REPORT.md`, ADDENDUM).

## How the planner works

`phone/touch-route.js` (planner) and `phone/touch-mode.js` (command line side) are called by `phone/autospin.js` when a `--touch-route` or `--touch-probe` flag is there. They are a module beside the solver because the solver stays the one place that knows every demand.

1. The solver finds its normal route (the **net route**) with every demand of the command line (`--first-wave-no`, `--clear-all`, `--stop-cell`, shields, the combo policy). The net route may use at most `budget - touches wanted` cells (`TOUCH_NET_LIMIT`). With `--touch-priority=demands`, a second solve may use the whole budget when the first found no plan.
2. A **padding walk** is inserted at the net cell where it is cheapest. The walk goes out and back over the same cells on a tree of cells (a vertical line in each chosen column, joined by one row, the spine). A swap is its own inverse, so every swap of the walk is undone, and the release board is exactly the board of the net route. So `BOARD_AFTER_ROW`, `FIRST_WAVE_CLEARED` and every `*_RESULT` line are the solver's own, and no demand can be broken by the padding. A walk round a cycle of cells would turn the runes round: the planner never makes one, and `verifyRoute` checks the swaps one by one.
3. Cells that the padding may enter: plain colours with no overlay, no flag, no special rune on them, not in `--stop-cell` or `--animated`, not in a sealed column. The held rune must be plain too. A column whose line is cut by a blocked cell is served by a shorter line (or, when no cell above or below is free, by a run between the cell and its neighbour on the spine row).
4. Search bound: at most 400,000 padding walks per planning (31 insertion points x 5 spine rows x 720 column orders = 111,600 at most). The log prints no wall-clock value.

Not done (said): the solver is not steered to Hearts or member colours in the first batch (+8 each). `--touch-members 0:w,1:w` only prints the score (`TOUCH_FIRST_BATCH_POINTS`). To ask for them, add the existing demand `--first-wave-have=h,w` (at least one Heart and one Water rune in the first batch): the solver then keeps it, and the padding cannot break it.

## Flags (all dry, `--board FILE` only, plain runes)

| Flag | Meaning |
|---|---|
| `--touch-route` | the mode |
| `--touch-cols 0:34,1:34,4:34` or `--touch-points 0:100,...` | touches per column; points / gain, rounded up |
| `--touch-gain 3` | points per touch (team text) |
| `--touch-rule enter` or `distinct` | `enter`: every cell that the held rune enters in column k is one touch, also when the same cell is entered again. `distinct`: every cell counts once (5 per column at most). The pick-up cell counts under neither. |
| `--touch-budget N`, `--touch-budget-source TEXT` | route limit in cells. Take it from `touch_budget.py` (it uses `route_limit.py`); do not invent it |
| `--touch-priority touches` or `demands` | which one is given up when both cannot be met (see the log: `TOUCH_GIVEN_UP`, or `TOUCH_RESULT ... MISS`) |
| `--touch-order auto` or `given` | try all orders of the target columns, or keep the given one |
| `--touch-members 0:w,1:w` | colour letters per column, for the first-batch score |
| `--animated c,r+c,r` | cells that the route never enters (the solver treats them as `--stop-cell` and must not end on them) |
| `--touch-probe=N --touch-probe-col K` | the probe (below) |

Log lines: the usual `PATH`, `BOARD_ROW`, `BOARD_AFTER_ROW`, `FIRST_WAVE_CLEARED`, `DRY_RUN`, plus `TOUCH_ROUTE`, `TOUCH_COUNT`, `TOUCH_COUNT_OTHER_RULE` (the same route under the other rule), `TOUCH_POINTS`, `TOUCH_UNPROVEN`, `TOUCH_RESULT` (ends in `ok` or `MISS`; `drag.py` refuses `MISS`), and `TOUCH_NEEDS_CELLS` when the budget is too small.

## Budget and timing (`touch_budget.py`, no device)

`python .agents/skills/tos-phone-tour/scripts/touch_budget.py --profile fast-hold [--plan PLAN]` prints, for each profile, the worst-case route limit (`route_limit.max_moves`) and the exact limit for a route that runs up and down one column, then the flags for autospin. Move time: 5 s base (`route_limit.DEFAULT_MOVE_TIME_MS`). No bonus is written in the leader skill or the team skill of team 1-29, so none is assumed. The source of the video's 14 to 18 s moves is **unknown** and is not used.

| Profile (5 s) | worst case | column run (exact) |
|---|---|---|
| fast-hold (USB) | 120 cells | 141 cells |
| wifi-hold | 48 cells | 59 cells |
| conservative | 23 cells | 29 cells |

3 columns x 34 touches (102 touches) fit USB fast-hold only. Over Wi-Fi a touch route cannot reach 100 points for one member.

## First live use (needs approval of the stage and the stamina)

1. USB, `TOS_DRAG_PROFILE=fast-hold`. Run `touch_budget.py` and keep its `TOUCH_BUDGET_FLAGS` line.
2. **Probe first.** Capture the reference (`drag.py --capture-ref`), read the board, write the board file. Photograph the six 心動值 numbers. Run `--touch-probe=10 --touch-probe-col K --touch-members K:LETTER`, then `drag.py --plan-test`, then the guarded drag. Read the six numbers again. The member whose number changed shows which slot owns column K. Its change = touch gain + first-batch gain (the log says how much the first batch adds). Compare with `TOUCH_PROBE_EXPECT`: it names the four readings (enter, enter+start, distinct, distinct+start). If no reading fits, run a second probe with N=20 and read the difference.
3. Set `--touch-rule` and `--touch-gain` from the result. Plan the real route with `--touch-points` and the budget flags. Never send a log with `MISS`.
4. After the move, read the six numbers. Whether a tap launches the 攻略 hit, and whether a move that clears nothing still allows it, is **not known**.

## Team profile hook (work order 87, not edited here)

A profile in `.agents/skills/tos-phone-tour/teams/*.json` could carry `touch_gain` (3 from the text, measured value after the probe), `points_needed` (100 for the 攻略 hit, 200 and 300 for the later steps), `column_of_slot` (default: column k = slot k+1), the touch rule, and the `touch_budget` flags. The stage plan would then turn them into `--touch-points`.
