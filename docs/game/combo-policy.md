# Combo policy: how many combos the solver should aim for (work order 70)

The leader of the team needs 5 or more total combos. More combos give more damage. This page has the default policy for the operator and for `turn.py`, the data behind it, and what the data does not show.

The policy is the solver flag `--combo-policy=auto`. `spin.sh` and `turn.py` pass it by default for an ordinary wave. A typed target wins (see "How to use it"). The benchmark is `solver_bench.py` (`solver_bench.py --help`). The full tables are in `phone/screenshots/skill-task-20261203/REPORT.md`, section "Work order 70".

## The policy in one table

| Wave kind | First target | Then | Ceiling and budget | Plan that is printed |
|---|---|---|---|---|
| plain (no colour or shield option) | `--first-combos=5+` (about 17 000 states) | if 5+ is not met: 4+, then 3+. If met: climb, the next floor is one above the best first batch found. Stop at the first floor that is not met. | floor ceiling 9+ with 60 or more cells, 8+ with 40 or more, 6+ with fewer (23 cells = conservative profile). | most total combos, then most first-batch combos, then fewest moves |
| colour shield (`--first-wave-have`, `--first-wave-no`) | its own options alone (40 % of the budget: the plan of the old default) | then the climb from `--first-combos=5+` with 90 % of what is left after the quarter for the total step (review 70: a 5+ step with 30 % was too short for the recorded relic wave 1). A floor that is not met ends the climb | same | same |
| clear-all (`--clear-all`) | same as colour shield | same | same | same |
| start/end (`--start`, `--end`) | same as colour shield | same | same (no recorded board: unproven for this kind) | same |
| locked runes (`--avoid-clear`, issue #96) | its own options alone (40 %): the plain search, which counts the penalty | as colour shield. A step whose plan clears more locked runes than the best plan so far counts as not met | same | fewest locked runes that clear, then as the others. |
| kept rune types (`--keep`, work order 170) | its own options alone (40 %). No plan: 1+ with all that is left (issue #161) | then 5+, or the highest floor that the colour counts allow beside the kept types (`KEEP_ROOM`). A floor that is not met is followed by the lower ones (4+, 3+, 2+) that are above the plan. If met: climb | the counts are the ceiling too. A plan with as many combos as they allow ends the climb; then worth rungs look for as many combos with more of them in the first batch (issue #161) | most combos less the risk that new runes (天降) clear a kept one (the falls of the search, `stays=` of each step; `planWorth` in `algorithm.js`), then as the others. Of two plans that are both worth the most: more in the first batch. `KEEP_RISK` of the answer counts other falls |
| wished rune types (`--prefer`, work order 170) | the first target of the kind of the wave, as above: the wish has no say in it, so no wave loses its plan to it | one step of worth rungs (beams 200, 600, 1200, 2000, steered by the wish; with a wish it keeps the floor 5+ of the first batch, or what the first plan has of it), then the climb as above. `--keep` has this step too | no step runs when the counts allow hardly a better plan | most combos plus a price for each wished rune that clears (`planWorth`) |
| shields that count runes or groups (`--type-runes`, `--equal-groups`, `--first-wave-have-enhanced` with three types or more; work order 179) | its own options alone (90 %: on a hard board a path is worth more than what is left for the climb) | as colour shield | same | as the others; a plan whose runes need a later batch comes last |
| few combos (`--most-combos`, work order 179) | its own options alone (40 %). No plan: once more with all that is left | one step of worth rungs for a smaller risk, and for the wished runes of `--prefer`. No climb: more combos are what the shield forbids | the number itself; with a wish, what the counts allow | most combos less the risk that new runes make too many (`holds=` of each step; `mostPrice` in `algorithm.js`) |
| puzzle (`--puzzle`, not `spin.sh`) | `--combo-policy auto`: 7+ above the plan floor (two rungs of 3 s of work clock), then the old steps 5+, 4+, 3+, shape only | a floor that is not met steps down | the old ladder (20 s of work clock) runs as before, so the extra floor takes no time from the plan floors | the first floor that is met |
| exact count (`--first-combos=N`) | the typed count is an explicit target: the policy is off | add `--total-combos=max` to keep the count and add total combos | the work budget of the ladder | the plan of the solver |

All kinds with the climb end with one more step, `--total-combos=max`. It gets a quarter of the work budget that the climb cannot use. A plan from this step replaces the best plan only if it has more total combos.

Budget: one work budget for all steps: 4 000 000 scored states and 8 s of search (the numbers of the ladder of work order 59). The first step may use 30 % of it. A climb step may use 50 % of what is left, but never the last quarter. A floor that was not met is not asked again, and no higher floor is tried. The plan floor `min_total_combos` is a total floor: it does not raise the first-batch ceiling. The route limit (`--max-moves`) holds for every step. Every step is a normal solve with its own flags, so all checks (colours, clear-all, start/end, cells that must not be touched) are the same as for a typed target.

## Total combos or first-batch combos

- A plain wave has no shield: use total combos. The leader (Pandora) and the damage count total combos. The policy ranks the plans by total combos, then by first-batch combos.
- A first-batch condition belongs to an enemy shield (`固定 N 連擊盾`, `首消`, a colour shield). Type it: `--first-combos N+`, `--first-wave-have`, `--clear-all`. A typed floor pins the policy off, and the solver does what it did before.
- The total step keeps the first batch that the climb reached (`--first-combos=N+` with `--total-combos=max`). It can therefore give fewer total combos than the old unconstrained `total` target: in the 8 s runs of round 2, 19 of 74 boards at 23 cells lost total combos against the version without that floor (1 gained), and the boards under 6 total combos rose from 7 to 12; at 120 cells 9 of 78 lost (mean first batch 5.3 to 6.4, mean total 7.49 to 7.42). Against the old `total` target the policy has fewer total combos on 6 plain boards at 120 cells and on 14 at 23 cells, for a first batch that is about 1 higher. When a plan floor (`min_total_combos`) is set and the result is still below it, the policy runs one more total step WITHOUT the first-batch floor and keeps the better plan (round 3).
- With the default, the first batch can be 1 to 3 combos when the total is higher (the policy ranks total first). Type `--first-combos N+` if an enemy shield is present, and always for a shield that shows only after the move. "Never below the old default" holds for the total count only: on two boards (`n7`, `e1`) the first batch was one lower at the same total.
- A total count: `--total-combos N+` (at least N combos in all waves of the drag) or `--total-combos max`. The count is the count of the board after the drag, without new runes that fall in.
- A plan floor `min_total_combos` stays a check after the solve (`total_combos_below_minimum:N<M`). The policy has no floor of its own. It never plays below a floor that you typed or that the plan holds. When the result is below the plan floor, the log has a `POLICY result is below the plan floor` line and `turn.py` stops as before.

## Exact counts and 8 or more combos (work order 112, issue #7)

Flags of `phone/autospin.js` (dry runs; `spin.sh` and `turn.py` still accept only `--total-combos N+|max`: not wired, see the report of order 112).

| Flag | Meaning | How the plan is judged |
|---|---|---|
| `--total-combos N+` | at least N combos in ALL batches of the drag | as before (the ladder of order 59 and 70 first). A miss is searched again by two WIDE rungs: beam 6000, then 20000, steered toward N combos in the first batch. Lines `WIDE_RUNG`, `WIDE_WORK`. A plan that the ladder finds is never replaced |
| `--total-combos N` | EXACTLY N combos in all batches | the board after the drag is followed through every batch of the runes that are on it (no skyfall). A cascade of the plan's own runes counts: a plan that reaches N only with one, or goes past N with one, is not exact. `TOTAL_COMBOS_RESULT` re-derives the count from the ORIGINAL board and the route (swap by swap) and aborts on any difference |
| `--first-combos N` (exact, as before) | exactly N combos in the FIRST batch | as before. If the ladder misses it, the same two wide rungs run (recorded board: arena 2026-12-15 battle 2 wave 4, the ladder said first=3, a wide rung gives 6) |
| `--first-combos N+` with `--2-match` (issue #151) | at least N combos in the FIRST batch | a miss of the ladder is searched again by the same two wide rungs. Without a type that clears in twos in the first batch: the ladder only, as before |
| `--first-combos N --total-combos N` | N in the first batch and no combo after it | the strictest exact shield: only skyfall can add to N |

What is proven and what is not. The first batch is decided at the release, before any rune lands, so an exact FIRST-batch count does not depend on skyfall. The batches after it depend on what falls, and nobody knows that. So `--total-combos N` is exact for the runes on the board, not proven against skyfall; with `--first-combos N` as well the plan has no own cascade (`later=0`, one batch), which is the most that a tool can say. It is replay-proven on six recorded boards, NOT proven on the phone.

When the demand cannot be met the tool says why, in bounded time. If the colour counts rule it out (a colour with c runes gives at most floor(c/3) combos, 2 for `--2-match`; a drag adds no rune), the answer is at once `NOT_FOUND by count` and `ABORT=total-combos-infeasible` (no search). Otherwise the search ends at the work budget (4 million states) and the wall time (8 s for the ladder, 5 s more for the wide rungs when `--search-ms` is not typed; `--search-ms N` is the whole wall time) with `NOT_FOUND after ladder and wide rungs ...` and `ABORT=total-combos`. That is not a proof: a longer route can have it (on random boards 8 combos needed 47 to 49 moves where 32 gave 7).

## How to use it

- `spin.sh RUN NAME [options]`: the flag is added if you type none of `--first-combos`, `--first-attr-combos`, `--first-runes`, `--total-combos`, `--beam`, `--max-path`, `--combo-policy`. Type `--combo-policy=off` for the old search.
- `turn.py`: same rule. A stage plan with `first-combos` in its defaults (all shipped plans except the arena template) pins the policy off. A plan with `beam` and `max-path` only does not pin it (they are the first search).
- Log lines: `POLICY auto kind=plain start=5 ...`, one `POLICY step N target=... result=met|short first= combos= moves= states= left=` for each step, `POLICY chosen step N of M ...`. When no step gives a plan, the output of the last step follows as it would without the policy.

## Data

Boards: 86 boards from the 10 recorded sessions (arena-1209, arena-t1, relic-run, arena-task run7 to run13). A board is one frame with one set of wave options. Turns on the same board count once. 27 turns have no board in the plan log (the reader refused a special cell). 3 turns have no plan log. 52 boards are plain, 17 colour shield, 16 clear-all, 1 exact count, 0 start/end. Four puzzle waves are counted apart.

Work: fixed budget of 4 000 000 states, no time cap, 8 workers. The numbers are the same on every run. Seconds are only a note. The route limit is 120 cells (fast-hold, USB, 5 s move time) or 23 cells (conservative).

What was played live and what the solver gives now (first-batch combos, best plan of all targets):

| | live (76 boards with a valid plan) | now, 120 cells | now, 23 cells |
|---|---|---|---|
| first batch | 5: 33 boards, 6: 17, 7: 10, 2 to 4: 15, 1: 1 | 7: 32, 8: 31, 9: 8, 5 to 6: 7 | 6: 36, 5: 20, 7: 12, 2 to 4: 8 |
| total | 6: 25, 7: 30, 8: 13 (and 8 lower) | 7: 28, 8: 39, 9: 10, 6: 1 | 6: 26, 7: 35, 8: 6, 9: 2 (and 17 lower) |

The live plan had 7+ in 10 of 76 boards. Now 7+ exists in 71 of 86 boards inside 120 cells and in 12 of 86 inside 23 cells. 8+ exists in 39 boards inside 120 cells and in none inside 23 cells. 9+ exists in 8 boards inside 120 cells. In 56 of the 76 boards with a live plan, a plan with 2 or more first-batch combos more than the live plan exists inside 120 cells. 71 of 86 boards have a plan with one more first-batch combo, or two more total combos, than the live run (the names are in table 5 of the report; the live runs asked for 5+ or 6+ and the ladder stops at the first plan that meets the floor, so the higher plan was never searched).

Reach and cost of a floor (median states when the floor is found / when it is not found):

| Kind | Limit | 5+ | 6+ | 7+ | 8+ | 9+ |
|---|---|---|---|---|---|---|
| plain (52) | 120 | 52 found, 17 000 | 52, 17 000 | 52, 393 000 | 28 found, 630 000 / 17 000 | 5 of 28, 1 280 000 / 17 000 |
| plain (52) | 23 | 52, 13 000 | 40, 13 000 / 1 770 000 | 10 of 40, 179 000 / 1 750 000 | 0 of 10 / 1 750 000 | not tried |
| colour shield (17) | 120 | 9 of 17 (for the other 8 the colours alone have no plan), 17 000 | 8 of 9, 275 000 / 17 000 | 6 of 8, 552 000 / 4 000 000 | 3 of 6, 985 000 / 4 000 000 | 1 of 3, 384 000 / 2 950 000 |
| colour shield (17) | 23 | 8 of 17, 13 000 | 3 of 8, 13 000 / 1 750 000 | 1 of 3, 13 000 / 4 000 000 | 0 of 1 / 4 000 000 | - |
| clear-all (16) | 120 | 14 of 16, 376 000 | 14 of 14, 633 000 | 12 of 14, 815 000 / 4 000 000 | 7 of 12, 1 310 000 / 4 000 000 | 2 of 7, 1 340 000 / 4 000 000 |
| clear-all (16) | 23 | 7 of 16, 13 000 / 3 970 000 | 3 of 7, 334 000 / 3 710 000 | 1 of 3, 101 000 / 3 730 000 | 0 of 1 / 1 150 000 | - |

How to read it: a floor that is found costs little up to 6+ and about 400 000 to 1 300 000 states for 7+ and 8+. A floor that is not found costs 17 000 states when a count proves it (plain boards, 120 cells) and up to the whole budget when only the search can say it (colour shield, clear-all, and every floor in 23 cells). That is why the climb starts low, goes up by the first batch it has, and stops at the first floor that is not met. It is also why the last quarter of the budget is kept for the total step.

Route length: median 27 moves for 5+, 49 for 7+, 63 for 8+, 81 for 9+ (120 cells). Median 21 moves in 23 cells.

Other targets: `--first-combos=max` is weaker than a floor. It gives fewer first-batch combos than the live plan in 80 of 133 plans. Against a 5+ floor on the same board it gives fewer in 85 of 131 cases, as many in 30 and more in 16 (it has no ladder). The policy does not use it. `--total-combos=max` (the last step) gives more total combos than the best floor plan in 11 of 78 boards inside 120 cells (+1 or +2) and in 32 of 74 inside 23 cells, and fewer in 13 and 4 (the policy keeps the better plan). It costs about 950 000 states in 120 cells and 200 000 in 23 cells.

Constraints: 1238 solver runs (all targets and both limits), 975 with a plan. In all 975 the constraints of the wave hold (colours, clear-all, start/end, exact count, and a fresh replay of the first-batch and total combos by `BoardSimulator`).

Puzzle waves (the old ladder 5+, 4+, 3+, shape only against the new floors; live gave 1 combo each time on the first three): `b1w3` 3 combos, 25 moves (1 combo inside 23 cells), `b2w3` 4 combos in 19 moves, 5+ in 28 moves (120 cells only), `b3w3` 5 combos in 27 moves (4 inside 23 cells), `w9plan` 5 combos in 16 moves, 7+ in 30 moves (not inside 23 cells). With `--combo-policy auto` 7+ is tried first (two rungs) and the ladder with the plan floor 5+ follows unchanged. A puzzle search that does not meet the plan floor prints `POLICY puzzle result is below the plan floor`.

### The policy itself (`--combo-policy=auto`, no typed target)

Two ways to run it, both on the 86 boards (round 2 of review 70: the first version of this page gave only the first way, which is not what the tool runs live):

- **With the work budget only** (4 000 000 states, no time cap, 8 workers). Repeatable.
- **With the 8 s wall cap and 15 workers, as `spin.sh` and `turn.py` run it** (work order 134: the split is 15 on every machine, see [platforms.md](platforms.md); before, the tools and the bench used `cores - 1`, which was 15 on the development machine) (`solver_bench.py run --targets autocap`, one run at a time on an idle machine). It depends on the machine and its load.

| Run | Limit | Boards with a plan | Live route fits the limit | Better than live | Same | Worse | No plan | Median states (max) | Median moves | Median first / total |
|---|---|---|---|---|---|---|---|---|---|---|
| work budget only | 120 cells | 78 of 86 | 76 | 67 | 9 | 0 | 8 | 3 040 000 (4 000 000) | 49 | 7 / 8 |
| work budget only | 23 cells | 75 of 86 | 13 | 6 | 5 | 2 | 11 | 566 000 (3 531 000) | 20 | 6 / 6 |
| **8 s cap (live)** | 120 cells | 78 of 86 | 76 | 59 | 17 | 0 | 8 | 959 000 (4 000 000) | 40 | **6 / 7** |
| **8 s cap (live)** | 23 cells | 74 of 86 | 13 | 7 | 6 | 0 | 12 | 554 000 (2 294 000) | 20 | 6 / 6 |

"Better" means more total combos, or as many total combos and more first-batch combos. Use the 8 s rows for what the operator gets: median 6 first-batch and 7 total combos (not 7 and 8), and 59 of 76 boards better than live. The 8 and 11 to 12 boards with no plan are boards where the colours or the clear-all rule alone have no plan inside the limit; the policy then prints the output of the last step as before. The constraints hold in all 1127 plans of all runs. Worse than live in the uncapped run: `run10:e1` and `run10:e2` (23 cells; 7 total combos against 8, 8 against 9: the live plan had 5 first-batch and 8 or 9 total combos and was not found inside the share of its step). Against the best plan of all other targets the capped policy has as many total combos or more in 42 of 52 plain boards (against the old `total` target alone: fewer on 6 plain boards at 120 cells and on 14 at 23 cells, see the total step above), 7 of 11 colour shield boards and 8 of 14 clear-all boards (120 cells).

What the 8 s cap costs (the policy has less time than the budget): the 7+ and 8+ climb steps and the total step are the first to be cut, so the first batch is one lower and the total one lower in the median than with the whole budget. The best plan so far is printed. The cap is checked between steps, so a run can end about 0.4 s after 8 s (8.4 s worst case seen by the reviewer; the solver timeout of `turn.py` is 20 s).

Round 2 changes that the numbers above include: a wave with colours, clear-all or start/end first makes its own plan (40 % of the budget), then tries the typed floor 5+ with 90 % of what is left after the quarter for the total step (before: 30 %, too short for the recorded relic wave 1, where the policy ended with 2 first-batch and 5 total combos against 5 and 8 live; now 5 and 8); the total step keeps the first batch that the climb reached (`--first-combos=N+`; before: the arena board `u1` got 2 first-batch combos for 1 more total combo); the plan floor does not raise the first-batch ceiling.

Evidence through `turn.py` with an empty solver field (arena-1209 `u1`, `u2`, the real 8 s cap, limit 120, `arena.json` as now: `beam 800`, no `max-path`): `u1` 7 first-batch and 7 total combos in 60 moves (live 5 and 6, 29 moves; old default 2 and 6), `u2` 6 and 7 in 25 moves (live 5 and 7, 27 moves; old default 2 and 6). Before round 2 the arena template capped the route at 16 cells (`max-path 16`): `u1` 4 and 6 (old) or 5 and 6 (policy), `u2` 2 and 5 (old) or 4 and 6 (policy): below the live plans, because the live turns used 27 to 29 moves. The template no longer has `max-path`; the route limit of the drag profile applies (120 cells at fast-hold, 23 at conservative).

Puzzle (`--combo-policy auto`, 7+ tried first, then the old ladder): `b1w3` 3 combos (25 moves, 120 cells; 1 combo inside 23 cells, as the old ladder), `b2w3` 4 (as the old ladder), `b3w3` 5 (4 inside 23 cells), `w9plan` 7 in 30 moves (the old ladder gave 5 in 16). The policy is never below the old ladder. One more finding: an explicit `--first-combos 5+` gives 5 combos on `b2w3` (28 moves, 120 cells) where the stepping ladder stops at 4+. The ladder shares its time between the floors, and the second rung of 5+ needs more time than its share. If time allows, run an explicit `--first-combos 5+` on a puzzle wave after the policy gave 4.

## What the data does not show

- Damage is not measured. The benchmark counts combos. More combos give more damage only through the multipliers of the team.
- The skyfall combos are random. The count here is the combos of the board after the drag, without new runes. A route can give more combos in the game, and a new rune can join a group and make one combo fewer. The first batch is exact. The later batches are a lower bound in most cases.
- A long route is not played live. The longest live drags were 58 moves (relic wave 3). The policy gives 63 moves for 8+ and 81 for 9+ in the median with the 120-cell limit (about 3 s at 38 ms per cell over USB). The check of the schedule (`route_limit.check_schedule`) holds, but no live drag of 80 cells exists. Play the first long routes with care and read the result.
- Waves with `--stop-rows`, `--stop-cell`, `--enhanced-cell`, `--no-solvable` or `--shock-bases` count as plain for the table (their flags go into every step), and no recorded board has them: unmeasured, like start/end.
- Start/end waves: no recorded board (the turns were refused because of a special cell). The table for this kind is the same as for clear-all and is unproven. Sealed columns: no recorded board has them.
- 27 turns without a plain board are not in the data (enhanced or special runes). `--mark-cells` boards are plain boards for the solver.
- The numbers depend on the worker count (8 here; the tool uses a split of 15 on every machine since work order 134, before: one worker less than the number of cores) and on the work budget. A plan can differ with another count of workers. A constrained wave (colours, clear-all, start/end) needs about 1 million states for its typed 5+ step (relic wave 1: 2.7 to 3.3 s of the 8 s): on a slow or loaded machine that step is cut and the result is the wave's own plan, the old default. The wall time of the tool (8 s cap) is a second guard: on a slow machine the policy stops earlier and prints the best plan so far.
- `reachable` is what the search found inside the budget. It is a lower bound and not a proof, except when the log says `NOT_FOUND by count`.
- One team, one phone, ten sessions, mostly arena towers and one relic stage. Other stages can have other boards.

## Reproduce

```
cd C:\Projects\autospinner-wt\<order>
..\autospinner\.venv\Scripts\python.exe .agents\skills\tos-phone-tour\scripts\solver_bench.py list
...solver_bench.py run --out RESULTS.jsonl --targets floor,max,total,f5,f6,f7,f8,f9,auto
...solver_bench.py puzzle --out RESULTS.jsonl
...solver_bench.py report --out RESULTS.jsonl
node phone/test-combo-policy.js          # the policy on recorded boards (slow tier)
node phone/test-puzzle-policy.js         # the policy of puzzle mode (slow tier)
```
