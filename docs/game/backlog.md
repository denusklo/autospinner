# Backlog: what is built, what is proven, what is open

State on 2026-12-10, after work orders 46 to 66. Each item has a state, its evidence and what is needed to close it. Evidence under `phone/screenshots/` is local (not in Git); work orders, reports and review findings are in `phone/screenshots/skill-task-20261203/` (`TASK-<n>.md`, `REPORT.md` section "Work order <n>", `REVIEW-<n>-FINDINGS*.md`). If a folder is missing, reproduce the case.

States: **PROVEN LIVE** = ran on the phone and the result was checked. **BUILT** = committed and merged with tests (an independent review where named), never run live as it is now. **OPEN** = not built. "Replayed" = run on saved frames or boards in a test, no phone.

Rules that stay: PvE-only freezing, no refills or purchases, summons only by the user, never withdraw, never resend an uncertain drag, one agent on the phone, builders work in a worktree. See the safety card in `.agents/skills/tos-phone-tour/SKILL.md`.

## A. Tools for live play

### A1. Start/end marks (始終盾: GO on the start rune, red spikes on the end rune)

- **State: BUILT, not proven live.** Recognition of `go` and `end`, the `drag.py` rule (start on GO, end on END, anything else refuses) and `turn.py` setting `--start/--end` each turn: work orders 42 and 44, commit `66a0056` (2026-12-09). Work order 62 also accepts a Pandora skull mark that is off the route and out of the first batch. Replayed on the frames of `phone/screenshots/arena-t1/` (`w5.png`, `f1b.png`, `b-now.png`).
- **History.** The battle of 2026-12-09 was won by a one-move exception that skipped the per-pixel answer for the two user-confirmed cells (script `arena-t1/exception_move.py`; do not reuse it).
- **To close.** The first live battle with a GO/END shield through `turn.py` plays it without a stop.

### A1b. Rune-attached marks: no-entry sign (grey ⊘) and lock glow

- **State: BUILT, not proven live.** `marks.py` reads the no-entry sign (seen on Water) and the lock glow (seen on Wood); the solver has `--no-solvable` and `--avoid-clear`; `turn.py` and `special_cells.py` use them: work order 44, `66a0056`. Evidence: `arena-t1/r-u1.png`, `u3-plan.log`, `v2-now.png`, `v2-plan-d.log`.
- **Open Mediums of review 44** (`REVIEW-44-FINDINGS.md`, not rechecked in work order 66): the sign rule accepts `FIRST_WAVE_NO=` alone as proof although cascades can still clear the blocked colour; a plan with `locked_cleared` above 0 (each locked rune cleared costs 20 % attack) is accepted without a limit or a user choice.
- **Rule from the user (2026-12-09).** When the enemy skill text explains a mark and the commander has checked the screenshot, the commander may send the move with the per-pixel answer check skipped for the marked cells only, and tells the user afterwards. Executors do not do this themselves. It also covers states the user has confirmed before (enhanced; now read by `enhanced.py`, work order 48). The rule ends when A1 and A1b are proven live.
- **To close.** A live battle with a no-entry sign and one with a lock glow; decide the two Mediums.

### A2. Ordinary-cell gate after a reinstall (`turn.py ordinary()`)

- **State: version of work order 42 PROVEN LIVE** (battles 4 and 5 of 2026-12-09, no false refusal of plain runes). The later versions are BUILT and replayed: work orders 48 (enhanced runes as base colour), 52 (per-cell rules, bottom band, answer rule), 57 (shimmering boards, answers while the board is unchanged), 62 (animated states by kind). Tests: `test_replay_52.py`, `test_kinds_62.py`, `test_turn.py`.
- **Accepted risk** (review 52 Medium): the bottom-row band limits are loose (140 strong pixels, 90 in one row); a wrong refusal is possible, a wrong acceptance was not found.
- **To close.** The arena test of `phone/screenshots/arena-task/ARENA-1210-PLAN.md` runs without a false refusal of plain runes. Work order 65 (replay rig: `fake_device.py`, `replay_session.py`, findings in `REPLAY-FINDINGS.md`; branch `wo/wo65`, built, not proven live, not on master at the time of this merge) replays the recorded battles through the real tools.

### A2b. Five-colour shield (`--first-wave-have` with three or more colours)

- **State: BUILT, replayed, not proven live.** `HaveSearch` in `algorithm.js`, used by `autospin.js`; too few runes of a colour: `ABORT=first-wave-have-too-few`, exit 4. Work order 47 (merges `812037b`, `9db4d86`). Work bound is a count of states, not a clock. Tests: `phone/test-have-search.js` (slow), `phone/test-have-toofew.js`. The wave of 2026-12-09 was won by a hand-made search before this existed (`arena-t1/five.js`, `c2-board.txt`, `c3-board.txt`).
- **To close.** The next five-colour shield wave finds a plan with the tool.

### A3. After-drag check reported "uncertain" (exit 3) on almost every drag

- **State: BUILT, not proven live.** The observation window grows while the board moves and a cut capture is an expired window (work order 48, `b977ab7`); Wi-Fi window with a grace for a late capture (work order 58); exit 0 on the killing turn when a result screen or a verified next wave follows (work order 63, `7a4fb6f`). "Never resend" is unchanged.
- **Evidence.** 24 of 33 uncertain drags in `arena-t1/actions.log` were `TimeoutExpired` of a few ms; `test_drag_observe.py`, `test_wo63.py`.
- **To close.** Count exit 0 and exit 3 over one live arena battle: exit 3 only where the board really did not change.

### A4. `turn.py --plan` across waves

- **State: BUILT, replayed, not proven live.** One run goes on across ordinary waves when the identity check passes (PvE wave book; arena `arena_next_wave`); it stops with `plan_handoff:..` for agent, puzzle and freeze waves; one STATUS line per move and one `WAVE n/total cleared|stopped` line per wave (work order 63).
- **Limits.** An arena defender whose HP bar is hidden by effects (arena-1209 wave 4) has no readable bar, so the loop stops there. A plan's `max-path` is also a hard cap of the route (review 59 Medium 2, a decision for the user: `plans/arena.json` has `max-path` 16, the ladder can then only widen the beam).
- **To close.** One live arena battle in one `turn.py` run; the replay rig of work order 65 (built, see A2) shows where it stops.
- **Replay, 2026-12-11 (work order 68).** Unexpected stops over the recorded arena battles fell from 20 of 30 turns to 1 of 24 (arena-1209) and from 26 of 39 to 2 of 35 (arena-t1). Tables: REPORT.md "Work order 68".

### A9. Offline test beds and arena automation (work orders 65, 68 to 72)

- **State: BUILT, replayed, not proven live.** `replay_session.py` and `fake_session.py` play recorded sessions through the real tools with no phone.
- **State: BUILT, replayed, not proven live.** `defender.py` reads the arena defender's skill icon; `turn.py` adds the shield's solver flags or stops before the first move.
- **State: BUILT, replayed, not proven live.** `--combo-policy auto` is the default of ordinary waves (benchmark and policy: [combo-policy.md](combo-policy.md)).
- **To close.** One live arena day with `turn.py --plan`: compare the stops and the combos with the replay tables in REPORT.md (work orders 68, 70, 72).

### A5. Helper selection tool

- **State: BUILT (work order 71), not proven live.** `helper.py read | select | preset` (`help/helper.txt`): `read` lists the helpers of a saved or live frame (row, owner, mark official / friend / guild, owner level, card by portrait match against the scan crops, CD, skill chip); `select RUN --card 2860 [--owner NAME] [--prefer ...]` taps the wanted row once, confirms the helper dialog (portrait, title, owner, warning scan), taps 選擇 once, confirms the helper slot of 戰鬥準備 from a fresh frame, scrolls the list when the card is not on the page (bounded, each scroll verified), and exits with 2 (not found) or 3 (uncertain) without a further tap; it never presses 確定. `preset` reads the tab bar and the strip.
- **Tested** on the recorded screens with a fake phone (`test_helper.py`: first in the list, further down, absent, 希望吞蝕 ‧ 潘朵拉 against 冥界指揮官 ‧ 潘朵拉, a dialog over the list, wrong dialog, wrong preparation screen). **Not seen live:** the swipe distance and fling of the list (the order used 1260 px and the page moved about 1740 px; the tool uses 1000 px and needs one row of overlap), the +5 / +10 友情點數 marks as guild / friend, and the 預設隊伍 tab (no frame exists).
- **To close.** One live `select --card 2860` before a relic entry (over USB, the frames in the run folder); then `enter.sh` as before.

### A6. Drag speed and the route limit

- **State.** `fast-hold` over USB: **PROVEN LIVE** (17 of 17 scored turns matched on 2026-12-09). Over Wi-Fi: `fast-hold` matched 1 of 2. `wifi-hold` and the device-side drag schedule (the phone sleeps between the packets; self-test before the first drag; host fallback): **BUILT, not proven live** (work order 58, `1baea4a`).
- **Also BUILT** (work orders 59, 61): the route limit from move time and profile (23 cells conservative, 120 fast-hold, 48 wifi-hold; the device schedule counts the sleeps) and the escalating solver ladder.
- **Open.** Calibrate the freeze-probe move-time budget (it refused good routes: "needs 4.9 s, 3.2 s left") from `phone/screenshots/demo204-20261206-105627/` and `demo703-20261206-125309/`; whether MaaTouch delivers identical MOVE events separately (`help/drag.txt`).
- **To close.** A live Wi-Fi drag with `wifi-hold` (the first one is the test); then raise combo targets and measure.

### A7. STATUS line (one line per move, read by code)

- **State: BUILT, replayed, not proven live.** `status.py` and `turn.py`: wave, HP, enemy HP and CD, board, screen, changed, `combos_planned`, marks (work orders 56, 63). **`combos_seen` (work order 66):** the highest number of the gold combo counter (`combo.py`, templates cut from the recorded turns; no new dependency) on the frames of the post-drag sequence, else `?`. Offline: `combo_video.py VIDEO --plan-log LOG`, `combo_accuracy.py` (table in `REPORT.md`, work order 66).
- **Open.** A counter of three digits and the steps of 7 with Pandora's box (6 more combos per combo) are not in any recording: the layout of three digits is an assumption (tested on a synthetic frame only).
- **To close.** A live `turn.py` turn prints `combos_seen=<n>` that matches the screen; a recording with the box on.

### A8. Solver features of the relic run (work orders 59, 61)

- **State: BUILT, replayed, not proven live.** Cells where the route may end (touch-ends: bar 2 of 多重分裂), exact first-batch rune count (`ExactRunesSearch`), enhanced-rune targets, own escalation of beam and path inside a work budget, puzzle combo-floor ladder. Tests: `phone/test-touch-ends.js`, `test-relic-61.js`, `test-ladder.js`.
- **To close.** The next relic or puzzle wave plays with them.

## B. User-facing tools

### B1. In-pane question tool and learning from answers

- **State: PROVEN LIVE** (the user answered a question in the pane on 2026-12-09, wood + locked) and the form was reworked after his feedback (work orders 43c, 50, 53: pictures without terminal image support, narrow panes). Learning is BUILT: `learn.py` imports an answer, refits and promotes only without regression; answers for new states train (work orders 43, 45); a hold added after training refits automatically (work order 49); a held answer opens no rule (work order 62).
- **Held answers** (`phone/tools/learn-hold.json`; the user corrects them in the form): `7b59316b` and `c3eaf4af` (GO cell of `arena-t1/w5.png` and `f2.png`: a pink Heart behind the GO tag was answered `light:go`), `248964e1` (`arena-task/run10/b1.png` cell 1,4: answered Water, plain Wood). The later question items for the animated GO/END cells of `arena-t1` (`f1b.png`, `f2.png`) are obsolete: do not train on them.
- **Note.** A pi session must start in `C:\Projects\autospinner` to load the extension, and needs `/reload` after an update.

### B2. Card inventory scan and card tools

- **State.** The full read-only scan of 908 slots: **PROVEN LIVE** (`phone/screenshots/cards-20261209-1041-scanA`). Identity rules (work orders 46 to 54: number first, title and skin checks, number-and-attributes now needs the space read) are BUILT.
- **Also BUILT, not proven live** (work order 64): the update scan `scan_backpack.py --update`, `growth_read.py` and `growth_plan.py` (no input), `dismantle_candidates.py` (information only): BUILT in work order 64, not proven live. The local card list is about 49 cards out of date (backpack 876/915 on 2026-12-10).
- **Also BUILT, not proven live** (work order 67): `growth.py` (tos-backpack) drives 強化合成 from an approved plan file up to the 確定 button and stops (the user presses every final confirm, section F); `--dry` reads only; the selection by tile tap was never recorded, so the first live use is `--max-taps 1` (one tap, check, undo). Plan for 淪喪於光芒 地獄級 with team 1-27: [relic-dark-plan.md](relic-dark-plan.md) (three waves unlikely, four uncertain); run sheet `phone/screenshots/arena-task/SATURDAY-RUN-SHEET.md`.
- **Open.** Scrolling in `growth.py` (the plan must use the first screen of the list). Team analysis against stage requirements (`phone/screenshots/arena-task/TEAM-ANALYSIS-REPORT.md`); demo runs with a weaker team (user idea: a defensive 蒼璧 team) to prove skills 204 and 703.
- **To close.** A live update scan; then one `growth.py --max-taps 1` run.

### B3. Rune state examples and rules (user answers 2026-12-09, work order 50; facts in [rune-states.md](rune-states.md))

- **State: OPEN** (collection and decisions).
- **Clean hurricane example.** The saved example also carries thorn. Collect a hurricane cell without thorn.
- **Frozen levels.** Collect one example per level (1, 2, 3); which look is which level is not known. Until then training keeps one class `frozen`. Settled by the user on 2026-12-12 (work order 73, [rune-states.md](rune-states.md)): a frozen rune can be moved, never dissolves, and blocks a line it sits in. The look: only the FULL ice crystal is frozen; a partly iced rune is ICED (user labels fire:iced and heart:iced, 2026-12-06), so `turn-frozen-skull.png` is an iced example. BUILT in work order 73: solver (`#`, optional `#1` to `#3`, `FROZEN_RESULT`), recogniser kind `frozen`, pre-touch rule, `turn.py` / `spin_one.py` pass the cell. Open: the base colour under the crystal is not read (turn.py passes the placeholder `w#`; it matters for a later thaw, and `--clear-all` stops when a frozen rune is on the board); no user answer for the state `frozen` exists yet (the first drag over a frozen cell asks once; handling "may be moved, does not dissolve"); not proven live.
- **Race rune examples.** Only the elf mark (妖精類) exists; collect 神族, 魔族, 人類, 獸類, 龍類, 機械族. Training keeps one class `race_mark`; the race is only stored in `extra`.
- **Question-mark rune.** No example yet (`hidden`); a real crop verified by the user is needed.
- **Extra details unused.** `extra` (frozen level, race) is stored and shown in a correction; no reader, solver or classifier uses it.

### B4. Animated states by kind (work order 62)

- **State: BUILT, replayed, not proven live.** States `sticky`, `blessed`, `shot`; `state_kinds.py`; `special_cells.PreTouch` accepts a cell of a known kind when a user answer for the state exists and the plan obeys its handling. Work order 74: one answer for the state `blessed` (an old answer `shield` counts), handling normal, and the plan log must name the decision of the wave (`SHIELD_RESULT ... rule R ok`). Tests: `test_kinds_62.py` (the frames of the relic run).
- **Open.** (a) Ask the user once for `blessed`, `shot` and `thorn` (no answer exists). (b) `autospin.js` does not know sticky or shot cells: a hand plan that ends on one must print `[TOS] STOP_END_OK=x,y`, and the `turn.py` arena loop still stops on such cells. (c) CLOSED by the user on 2026-12-12 (work order 74): `shield` and `blessed` are ONE state, a glass shield (加護); the enemy skill of the wave decides whether the plan clears all, keeps at least N, or clears none of them (`--shield-rule`, [rune-states.md](rune-states.md)). (d) Seen on one or two colours only: other colours are refused until answered. (e) Work order 74 (glass shield, built, replayed, not proven live): `clear_all` is solved by the beam search only (`DoraSolver` steers like `--clear-all`; the coverage planner `TargetPlanner` does not know the demand), so a hard board may need the escalation ladder or a wider beam; an arena defender icon is not mapped to a shield rule (shielded runes in the arena always stop with `plan_handoff:shield_decision` until the plan names the decision); a shielded rune that is also enhanced or frozen is not modelled; the old `shield` name has no stored answer, so nothing needed migrating.

## C. Evaluation and housekeeping

- **C2. Eval sandbox isolation: BUILT (work order 66), not proven in a real eval run.** With `TOS_EVAL_SANDBOX` set, `review_queue.store()` refuses the real review store of the checkout and of the main folder (the one function that resolves a review folder for writing: `change`, `feedback.record`, `ask_user.ask`, `pane_answer.save`, `labelled.py save`), and `review_queue.guard_data()` refuses the real datasets folders (labelled data and model store; also the one `TOS_CELLS_DATA` names) in `labelled.put`, `learn.learn`, `learn.withdraw_rows`, `retrain.publish`, `set_active`, `extra_save`, `pane_answer.save`. `run-tests.js` sets it for every test. Test: `phone/tools/test_review_sandbox.py`.
  **To close:** every eval runner sources `docs/instruction-audit/eval-sandbox.sh` before it starts an agent and gives the run its own review folder. The old kits `phone/screenshots/eval-kit*` are untracked evidence and were not edited.
- **C5. Low and Medium review findings** of work orders 46 to 64: table in `REPORT.md`, work order 66 (fixed, not worth it, or needs the phone). New findings are batched into the next order that touches the area.
- **Wait-for-file extension** (`.pi/extensions/wait-for-file`, user-approved 2026-12-09): BUILT (work orders 55, 64, 66). Open: one live check of the `read` override in a pi session (review 55, L4).
- **Tests.** Fast tier about 40 to 65 s, full tier about 190 to 290 s for about 88 files. After a solver or reader change run `node docs/shared-harness/regen-test-caches.js`. In a worktree run the tests with the main folder venv first in PATH (`run-tests.js` does the rest).

## D. Enemy mechanics (rule side BUILT in work order 75, no reader, NOT proven live; plans in [mechanics-plan.md](mechanics-plan.md))

Plan field `mechanics` per wave (`stage_plan.py --help`, `turn.py --help` ENEMY MECHANICS OF A WAVE); no field, no change. No saved frame shows any of the five mechanics, so NO on-screen reader exists: the operator gives the on-screen values for one move with `turn.py --mech-read` (without them `plan_handoff:<mechanic>:read`). Example plans: `phone/screenshots/skill-task-20261203/wo75-plans/`.

- a: 寒、雷、炎、陰、陽之氣. BUILT (rule side): solver target `--colour-runes=<mark colour>,<min(layers, marked)>` (first batch), thunder needs `survival` + `survives=yes`, flame stops while layers > 0. Reader: no. Not proven live. First live test (陰 stage 弗栗多 W3): the marked runes are really ALL runes of the paired colour (the count read equals the board count), and the layer numeral falls by the marked runes cleared, with the aura gone at turn END.
- b + d: 脈流狀態 (WS10922-10927) and the required flow (ES7935-7940). BUILT (rule side, no solver change): `mechanics.flow_plan` checks planned casts (white is neutral, other flows allow their attribute only), `required` stops a drag that would deal no damage. Reader: no (`--mech-read flow=`). Not proven live. First live test: the scene panel (SKI1598) before and after one cast matches `flow_after` (WS10924/10925/10926 from a non-white flow are inferred, not quoted).
- c: 符石佑律 (ES7920-7926). BUILT as an ESTIMATE only: `plan_rule=replace(...second_batch_est=N)` assumes the emptied top cells fill with the colour; the solver and the route do not change; random (7926) gives none. Reader: no. Not proven live. First live test (欺凌 W1, 7924 Dark): which cells were replaced by what, and whether the estimate holds.
- e: L 字限盾 (ES7279-7296). BUILT: solver target `--l-groups=N[,c]` (`phone/mech-search.js`: a first-batch group that is exactly two arms of 3 runes sharing the elbow, 4 rotations; replayed twice, in Node and in Python). Reader: not needed (the board reader is enough). Not proven live. First live test (石碇岩 W2): the damage of the first move (1 = the shield was not met: is the L only 3+3 arms?).
- f: 靈罩. BUILT: counter rule in STATUS `plan_rule=spirit(...forecast=N)` (`min(99, layers + earned) - attacks x drain`, stops at 0 or less) and solver target `--squares=K,c` (an exact first-batch KxK square). Reader: no (`--mech-read layers=,attacks=`). Not proven live. First live test (a 靈罩塔 stage when one is open): the counter before the move, after the gain and after each attack.

### D2. Open builder items of 2026-12-13 (work order 83; facts in [enemy-skills.md](enemy-skills.md), [preset-teams.md](preset-teams.md), [rune-states.md](rune-states.md), [cards.md](cards.md))

All OPEN unless marked. One line each.

- **Selection-prompt state.** After 華生 靈魂重生, 柯南道爾 惡意感知 or 士道 聖潔約會 the game waits for column taps (pointing hand, grid lines, STATUS `board=special:puzzle`). The number of taps depends on the skill: 華生 靈魂重生 and 柯南道爾 惡意感知 need ONE column tap; 士道 聖潔約會 needs FIVE column taps (a repeat of a column was accepted). The prompt is over only when the hand and the grid lines are gone. `turn.py` and `spin.sh` should detect it, stop, and not plan a move.
- **Fog state.** Reader kind `fog@c,r`, a user answer for a hidden cell, no `special` spill over neighbours, `autospin.js --check` must not wait for a board that never settles. Frames: `phone/screenshots/emulator/fog/state-library/`.
- **Two-bar boss HP.** `status.py` reads `enemy_hp` from the wrong bar (100 percent while one bar was at 12 percent; `wave` stays `?`). The relic bosses 恩莉兒, 撒達 and 崇宮真那 have two bars.
- **Wi-Fi drag exit 3.** Over Wi-Fi every drag gave exit 3 although the move went out, and capture age 3.2 to 5 s refused drags before touch; USB had neither (SAT, SUN). Relates to A3 and A6.
- **Shape plus start/end.** `--puzzle` refuses a board with GO/END, so a shape wave with 起結有序 (撒達 bar 2 without 莫里亞蒂) cannot be planned.
- **Touch-conversion rule in the solver (partly there).** What exists: `autospin.js --convert TYPE:N` (the first N runes the finger TOUCHES turn into TYPE; the picked-up rune keeps its type; `--convert TYPE:max` converts the whole path), documented in the header of `phone/autospin.js` and used for hand runs with `--rearrange --convert wood:N` ([relic-dark-plan.md](relic-dark-plan.md)). Not tried live for P2. For 十香 `--convert dark:10` with a Dark start models the core. Still missing: the start type taken from the start rune (the flag needs a fixed TYPE), touched runes become enhanced race runes, the bonus (≥10 runes cleared = ATK x10 and +10 combos) and the +10 s move time, and the gate for eye-badge runes (next item).
- **Eye-badge kind at the gate: DONE in work order 85 (replay-proven, not phone-proven).** Kind `race_badge`: one reader (`phone/badge-runes.js`), the rule as data (`phone/tools/known-kinds.json`), pre-touch, `turn.ordinary` rule d and STATUS `badge:N`; see [rune-states.md](rune-states.md). Still open: the touch-conversion model of P2 (touched runes become enhanced race runes) is not in the solver; a badge that is half hidden by fog stays refused.
- **no_solvable reaching the solver: still OPEN (work order 85 left it refused on purpose).** The answer for Water is stored; the reader label of the cell (`Fire#`) still aborts the plan (`ABORT=unknown-or-special`). Reason and the three parts of a safe fix: [rune-states.md](rune-states.md), Slashed Water.
- **Free-text state name: DONE in work order 86 (replay-proven).** A new state name that is no plain identifier, or has the handling unknown, is held: stored, not trained, no example, no gate rule; listed by `learn.py status`; the pane form says so before it stores ([rune-states.md](rune-states.md), Work order 86).
- **Scan resume.** `scan_backpack.py --update` stopped on stale files of refused slots (s00132, s00134, s00136, s00138) and a resume failed on `File already exists`; slot 508 has no decision; slots 111 and 133 are still pending; the update is INCOMPLETE (SUN).
- **淨化印記 mark.** No kind and no reader; the first live use needed hand moves.
- **WO82** (merged into master; the recipe is in the backpack skill): level-up tool fixes from the first live use (tab race after 等級強化, the quantity selector, the 1.5 x 1.13 factor and the fee (card Lv x 100 x number of materials; samples 100 and 45,500); [cards.md](cards.md)).

## E. Game state and tasks (2026-12-10; the user decides spending)

- **回鍋任務.** 多重分裂 地獄級 cleared (高階 task row done) with team 1-26. Open in 高階: 淪喪於光芒 地獄級 (team 1-27 is saved; the stage plan and run sheet are in work order 67), the stamina bar, summons (the user does them by hand; agents never summon; the two "complete all tasks" rows cannot clear without them). Arena: rank Platinum, 5 free battles per day.
- **Stamina spending is on hold** (user, 2026-12-08). Limited-time stages come first when it is released: `phone/screenshots/arena-task/LIMITED-STAGES.md`. Best value: the 7 限時合作龍刻武裝 stages (25 stamina each, a 龍刻 weapon of choice on first clear, until 01-03). The collaboration fight stages need 1e12+ damage per turn: not possible with current teams.
- **Backpack.** At 915 the arena and stages refuse entry. The user approved moving low-value cards to the material backpack (not dismantling): `phone/screenshots/arena-task/MATERIAL-MOVE-REPORT.md`. New cards need a new approval with the exact cards.
- **Guild keys.** The 布蘭克之匙 cap is 500; above it the guild mission screen is blocked (733 on 2026-12-08 after a 250-key reward). Before guild missions spend about 250 keys in the 公會鎖匙商店 on 鬼魅萬年靈魂石 (keys only; user-approved). 靈魂的獻祭 missions may use one 鬼魅萬年靈魂石 each.
- **Account.** UID 727248745, bound to Google and Facebook; the user logs in with Facebook. The arena failed to load after the 2026.700 update (card 2860); a reinstall on 2026-12-09 fixed it.
- **Next on the phone.** The arena test of `ARENA-1210-PLAN.md` (Sonnet against Haiku as operator, seconds per turn); read the 預設隊伍 tab before a relic entry; 淪喪於光芒 over USB; an update scan; a live `wifi-hold` drag.
- **Decisions waiting for the user.** The `max-path` cap of arena plans (A4); correct the three held answers (B1).

## F. User rules for cards (2026-12-09)

- **The user presses the final confirm himself** for every dismantle (分解), sale and feed (強化合成): the agent prepares the selection, stops at the preview or confirm dialog with it open, reports target, materials, experience, level after, fee or coins, and waits. The agent never presses that last 確定. For 強化合成 `growth.py` does the preparation and refuses every tap in the 確定 and 填滿經驗值 zones.
- **Never merge duplicate cards into each other** (user: "never B"): extra copies of a card stay as separate cards unless the user names the exact cards and the operation.
- **Feeding material cards (強化素材) into a card needs a plan first**: for each material its real use from the wiki (experience, skill level, evolution or other), the receiving card, experience gained, level reached and coin cost; then the user's approval of the exact cards.
- 移至素材背包 accepts only cards the game lists as movable (Dual Max / Skill Lv. Max): the 14 強化素材 cards of the 2026-12-09 scan are not movable.

## G. Done (history; no action left)

- **C0, C1 builders in worktrees, safe cleanup:** `docs/shared-harness/worktree.js create|check|merge|remove` (work order 49; link check before a merge added in work order 66).
- **C3 test cache could hide a broken solver:** the cache key covers the load graph and the layout data (work order 49); strict caches, virtual clocks and a work clock for search budgets (work order 60).
- **C4 package list:** `requirements.txt`, rebuild line in `AGENTS.md`.
- **One-command read-only backpack scan, resume, chat-ticker handling, Wi-Fi gate:** work orders 46, 46b, 46c, 49.
- **Wave identity robust to animated defender art, puzzle combo-floor ladder:** work order 56.
- **Review 60 M1** (`board_answers.recent` frame check had no test): test added in work order 66.

- **Level up a card to a level window (work order 81, user 2026-12-13: "till 90, +- 5 level")**: `growth_plan.py --target-level 90` picks the items from the cached wiki Exp curve (`exp_curves.json`); `growth.py` accepts only a level that the game preview shows inside the window (exit 6 otherwise, nothing deselected); card number decides identity, a different popup name is only a note. All tap and swipe points of the route are in one table per game version, `.agents/skills/tos-phone-tour/layouts/2026.701/growth/points.json` (recipe 'Level up a card' in the backpack skill). The preview on a FILLED live fusion screen is not yet phone-proven; the material list scroll swipe is not recorded.
- **Level-up tool after the first live use (work order 82, 2026-12-13)**: the game opens 強化合成 on the 技能強化 tab and the list follows the tab tap late (the tool now waits for the changed list); one tap on a tile opens a QUANTITY SELECTOR (CLEAR, -, count, +, MAX) with the 強化詳情 panel under it (Lv. MAX, + Exp, 累計經驗值, 所需金幣); Exp per unit = tile value x 1.5 (same colour, proven once) x (1 + 強化經驗加成 read from the screen), another colour is UNPROVEN; the fee was 100 for one 6,000,000 item (rule since read: card Lv x 100 x number of materials, wiki text, matches 100 and 45,500; [cards.md](cards.md)). Replay-proven on the recorded frames; NOT phone-proven: + - CLEAR MAX, closing the selector, a panel below the cap. See the REPORT of work order 82.

- **古神遺跡 (user rule 2026-12-13)**: "only the new from [古神遺跡] where complete will got stone. not new one should not be complete again." Play only relic stages that are not yet cleared (first clear gives a Magic Stone); never replay a cleared one.
