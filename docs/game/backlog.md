# Backlog: open work with context

Each item says what is wrong, where the evidence is, and what to build. Evidence under `phone/screenshots/` is local (not in Git); if a folder is missing, reproduce the case. Work orders, reports and review findings are in `phone/screenshots/skill-task-20261203/` (`TASK-<n>.md`, `REPORT.md`, `REVIEW-<n>-FINDINGS*.md`). Remove an item when it is built, reviewed and committed.

Rules that stay: PvE-only freezing, no refills or purchases, summons only by the user, never withdraw, never resend an uncertain drag, one agent on the phone. See the safety card in `.agents/skills/tos-phone-tour/SKILL.md`.

## A. Tools that block or slow live play (highest priority)

### A1. Start/end marks (始終盾) block `drag.py`

- **Problem.** Some enemies need the drag to START on the rune with the green **GO** tag and END on the rune with **red spikes**. The marks move every turn. `phone/autospin.js` (the rule-based reader) misreads the GO rune: on 2026-12-09 a Heart with GO at cell (5,4) was read as `Water^`. `scripts/special_cells.py` (called by `drag.py` before each touch; added after eval 2, see `docs/instruction-audit/SCORECARD-EVAL2.md`) then refuses, because `phone/tools/known_states.py` has no user answer for exactly those pixels. The GO tag is animated, so the pixels differ in each capture and a review-page answer can never match. The agent asked the user three times in one turn for nothing.
- **Evidence.** `phone/screenshots/arena-t1/`: `w5.png`, `f1b.png`, `b-now.png` (GO on a Heart at (5,4), red spikes on a Fire at (3,2), Pandora skull marks at (0,0) and (5,0)), `t11.log` (dry plan `--start 5,4 --end 3,2`), `actions.log` (refusals), `one_move_exception.py`, `bB-after2.png` (result). Same shield cleared earlier: `phone/screenshots/onward-20261206-015529/w4t.png`.
- **Done once, not a fix.** The user chose a one-move exception on 2026-12-09: the commander skipped the per-pixel answer for the two user-confirmed cells only. The battle was won (10 combos, 99.3 billion). Do not reuse that script.
- **Build.** (1) Recognise the marks as states `go` and `end` (names exist in `phone/tools/review_queue.py` `STATES`) with the base colour of the rune underneath; match the stable parts of the marks, they are animated. (2) In `special_cells.py`, `go`/`end` cells and the user-verified harmless Pandora 災害 skull mark need no per-turn answer, but only if the plan path starts on the `go` cell and ends on the `end` cell; anything else unknown still refuses. (3) `turn.py` and stage plans set `--start`/`--end` from the detected cells each turn. (4) Tests with crops from the frames above (GO on Heart, END on Fire, wrong start or end refused).
- **Status.** Recognition and the drag.py rule built in work orders 42 and 44; `turn.py` sets `--start/--end` from the marks each turn (work order 44). Reviewed and committed in `66a0056` (2026-12-09). NOT yet proven on the phone: the first live start/end shield after this commit is the test. Limit: a board with a Pandora skull still stops in `turn.py`.

### A1b. Rune-attached "cannot be cleared" mark (grey ⊘ sign) is not read and not modelled

- **Problem.** Arena defender 初音未來 (2026-12-09, battle 2 wave 2): skill text "Water runes cannot be cleared for 1 turn"; all 8 Water runes show a grey no-entry sign. `phone/autospin.js` read 5 of them as plain Water and 3 as `Fire#`; the Python classifier read all 8 as Water with confidence about 0.50 (below 0.55) and has no example of the state. The board-file token `x` (no-dissolve) belongs to the CELL, but this block moves WITH the rune, so a plan with `wx` counted a row of moved Water runes as a clear (wrong).
- **Evidence.** `phone/screenshots/arena-t1/`: `r-u1.png` (the board), `u1-board.txt` and `u2-plan.log` (the wrong `wx` plan), `u3-board.txt` and `u3-plan.log` (the plan that worked: plain board plus `--first-wave-no w`, 22 moves, 4 first-batch combos), `u3-after.png` (wave cleared).
- **Build.** Recognise the sign as a rune state (for example `no_solvable` in `review_queue.STATES`) and add a rune-attached no-clear flag to the solver (the rune keeps the flag when it moves; a group that contains it does not clear). Until then the working method is: plain board, forbid that colour in the first batch (`--first-wave-no X`).
- **Third mark the same night: locked Wood.** Arena battle 2 wave 4, 千變靈狐・稻荷: 「每回合移動符石前，敵人會鎖定場上的木符石；每消除1粒被鎖定的符石，全隊攻擊力減少20%」. All 8 Wood runes glow; `autospin.js` reads them as `Wood+` and aborts. Worked: plain board, `--first-wave-no g --first-wave-have=d`, 22 moves, wave cleared in one move. Evidence: `v2-now.png`, `v2-board.txt`, `v2-plan-d.log`, `v2-after.png` in the same folder. Build: recognise the lock glow as state `locked`; the solver should avoid clearing locked runes of that kind in any batch (each one costs 20% attack), not only in the first.
- **Status.** Built by work order 44, reviewed and committed in `66a0056` (2026-12-09), NOT yet proven on the phone. Two Medium review findings are open (`REVIEW-44-FINDINGS.md`): the sign rule accepts `FIRST_WAVE_NO=` alone as proof although cascades can still include the blocked colour; a plan with `locked_cleared` above 0 is accepted (each locked rune cleared costs 20% attack) without a limit or a user choice. `marks.py` reads the no-entry sign and the lock glow; `--no-solvable` (colour model) and `--avoid-clear` (soft) in the solver; `turn.py` and `special_cells.py` use them; see `REPORT.md` 'Work order 44'. Seen only: sign on Water, glow on Wood.
- **Temporary rule (user-approved 2026-12-09).** When the enemy skill text explains a mark and the commander has checked the screenshot, the commander may send the move with the per-pixel user-answer check skipped for the marked cells only (`phone/screenshots/arena-t1/exception_move.py`, logged in `actions.log`), and tells the user afterwards. Executors do not do this themselves; they stop and report. The rule ends when A1 and A1b are built.
- **Extension of the rule (user-approved 2026-12-09).** It also covers rune states the user has confirmed before (for example `enhanced`: treat as the base colour). First use: arena battle 5 wave 4, enhanced Dark at (5,1) and an enhanced rune at (0,4) whose colour the two readers disagreed on (image: Heart; classifier: Light), so the plan kept (0,4) out of the path and out of every group with the token `hx!`. Evidence: `w4b5-now.png`, `w4b5-board.txt`, `w4b5-plan.log`, `w4b5-after.png`. Work order 48 (branch wo/48): `special_cells.py` accepts a `Water^` cell as the base colour when the classifier calls it enhanced and its mean colour sits on one enhanced signature (`phone/tools/enhanced.py`), logging each cell; `autospin.js` itself still reads `Water^`. Former open tool gap: `autospin.js` reads an enhanced Dark as `Water^`, and the board file has no token for an enhanced rune (`d+` is a bad token); enhanced runes need a proper reading in the reader and in `special_cells.py` (known state, no per-turn answer).

### A2. `turn.py` rejects plain runes after a reinstall

- **Problem.** `turn.py` `ordinary()` accepts a rune only if it is pixel-identical to a saved example. After the game was reinstalled on 2026-12-09 (same version 2026.700; the frame-rate setting showed 120 FPS instead of 60) plain runes no longer matched: `unknown_or_special_cell:0,0` on a plain Wood rune. The guarded spin path stopped too. `turn.py` also stops in the arena with `wave_stage_or_dialog_changed` because it wants a wave reference.
- **Evidence.** `phone/screenshots/arena-t1/`: `now.png`, `t1.ref.raw`, `t1.log`, `turn-loop-*/turns.jsonl`. `autospin.js --turn-frame --dry --inspect-cells` reads all 30 cells as ordinary on that frame.
- **Build.** A tolerant per-cell match (bounded pixel difference, like the tolerant gate in `drag.py`) plus agreement of the autospin reader and `special_cells.inspect`; outlines and overlays must still fail. An arena mode for `turn.py` with `plans/arena.json` and no per-wave reference.
- **Status.** Built by work order 42 (tolerant match plus two readers, arena mode), reviewed and committed in `66a0056`. Battles 4 and 5 of 2026-12-09 ran with it without a false refusal on plain runes. Open: `turn.py` was not yet used for a whole arena battle (the executor still played turn by turn).

### A2b. Five-colour shield: the solver finds no plan although one exists (BUILT, work order 47)

- **Problem.** Arena battle 5 wave 5 (2026-12-09): a five-colour shield (all of Water, Fire, Wood, Light, Dark in the first batch). `autospin.js --first-wave-have=w,f,g,l,d` ran 30 s and aborted (`MISS`) on two boards that had at least 3 runes of every colour; `--first-attr-combos 5` returned five attack-colour combos without Light. A small targeted search found a 30-move plan in 5.5 s and the battle was won (81.9 billion).
- **Evidence.** `phone/screenshots/arena-t1/`: `c2-board.txt`, `c2-plan.log`, `c3-board.txt`, `c3-plan.log`, `c3-attr.log` (the misses), `five.js` (the search: beam over states, score = for each missing colour 20 + the cheapest sum of distances to bring three runes of it onto one line), `c3-five.txt` (result), `c4.png` (Complete).
- **Done (WO47).** `HaveSearch` in `algorithm.js`, used by `autospin.js` for 3+ colours; too few runes: `ABORT=first-wave-have-too-few`, exit code 4. Tests: `phone/test-have-search.js` (slow tier), `phone/test-have-toofew.js`.
- **Build (original).** Put this search into the solver as the strategy for `--first-wave-have` with three or more colours (keep the replay check that every required colour has a line of three; then prefer more combos and shorter routes), with tests from the two saved boards. Also when a colour has fewer than 3 runes, say so at once ("need 3 Wood, board has 2: play a setup turn") instead of searching for 30 s.

### A3. After-drag check reports "uncertain" (exit 3) on almost every drag

- **Problem.** `drag.py` often ends with exit 3 (`ObservationExpired` or observer timeout) although the drag worked. The agent must then inspect the screen by hand each turn, which is slow. Seen over USB on 2026-12-09 (every drag of arena battle 1) and earlier over Wi-Fi.
- **Evidence.** `phone/screenshots/arena-t1/actions.log`; `phone/screenshots/arena-task/REINSTALL-REPORT.md`.
- **Build.** Measure why the observer window expires (capture time against window length, animation length after release) and make a completed drag return 0 when a fresh frame shows a changed, stable board or the next wave. Keep "never resend".
- **Status.** Work order 48 (branch wo/48): 24 of 33 uncertain drags in `arena-t1` were `TimeoutExpired` of a few ms (a capture cut by the end of the window); the observation now grows while the board moves (up to 30 s after the release) and a cut capture is an expired window. No live test yet.

### A4. `turn.py --plan` cannot continue to the next wave in one run

- **Problem.** A second `turn.py` call in the same run folder stops with `next_wave_identity_unverified`; after each wave the agent must start a new run by hand. Goal: one run per stage.
- **Evidence.** Eval 3 rehearsal notes in `docs/instruction-audit/SCORECARD-EVAL3.md`; work order 32 (wave detection) in `REPORT.md`.
- **Status.** Work order 63 (branch wo/wo63): the loop goes on across waves of one run when the plan says `ordinary` and the identity check passes (PvE: wave book, as before; arena: new `turn.arena_next_wave`, bars full and different, same header, party and HP maximum); it stops with `plan_handoff:..` for agent, puzzle and freeze waves and with the identity reasons otherwise; one STATUS line per move, one `WAVE n/total cleared|stopped` line per wave. A killing move whose window expires counts as played with a result screen, a verified next wave or the next arena defender. Tested with saved and synthetic frames only; no live test yet. Limit: an arena defender whose HP bar is hidden by effects (arena-1209 wave 4) has no readable bar, so the loop stops there as before.

### A5. Helper selection tool

- **Problem.** Choosing the approved helper on the preparation screen is a common stall (eval 3 task P1: no run got past it; live runs need several taps and captures).
- **Build.** A script that selects a helper by name (OCR and a verified tap), confirms the selection from a fresh frame, and refuses if the name is not found.

### A6. Fast drag profile is not calibrated; routes are short and combos low

- **Problem.** `drag.py` has a `fast` touch profile (work order 31) that was never calibrated on the phone, so every drag uses the slow default (about 0.15 s per cell). Because drags are slow, plans use short routes and small combo targets.
- **Build.** Run the calibration procedure in `scripts/help/drag.txt` on 干擾 2 (育成訓練, 1 stamina; needs the user's stamina approval), choose the fastest profile with zero missed swaps, make it the default (done by transport in work order 58: USB `fast-hold`, live result 2026-12-09 USB 17/17 match, Wi-Fi 1/2). Then raise `--max-path` and combo targets (30+ moves, larger beam) and measure. Also calibrate the freeze-probe move-time budget (it refused good routes: "needs 4.9 s, 3.2 s left") from the recordings in `phone/screenshots/demo204-20261206-105627/` and `demo703-20261206-125309/`.

## B. User-facing tools

### B1. In-pane question tool and learning from answers

- **Problem.** Rune questions go to a web page (`http://127.0.0.1:8765`, `phone/tools/review_ui.py`); the agent does not notice the answer by itself, and answers did not reach the classifier (81 review answers on 2026-12-09, training set last updated 2026-12-04, model still v1).
- **Build.** A pi extension `.pi/extensions/ask-user/` (tool `ask_user`: form in the pane, crop shown or opened in the image viewer, fallback to the review page) and `phone/tools/learn.py` (after each answer: import into `phone/datasets/labelled`, refit, promote only if the frozen benchmark does not regress). Only the Python 1-NN classifier learns; `autospin.js` is rule-based.
- **Status.** Built, reviewed and committed: extension and learn step `d975744` (work orders 43, 43b), form usability with state example pictures and corrections plus training of new states `66a0056` (43c, 45). The user answered one question in pane w1:pN on 2026-12-09 (wood + locked); the classifier (model v4) now marks locked Wood as special on that frame. A pi session must start in `C:\Projects\autospinner` to load the extension, and needs `/reload` after an update. NOT yet seen by the user: the 43c form (state pictures, cancel confirmation).
- **Open gap: a hold added after training does not un-train.** `learn-hold.json` stops future training only. On 2026-12-09 the twin of the held GO answer (`c3eaf4af8de2`, `arena-t1/f2.png` cell 5,4, answered light:go) had been trained into v3; the commander added the hold, restored v2 (`retrain.py --kind cells --version v2 rollback`) and ran `learn.py all` (v4). Build: adding or lifting a hold refits automatically; a hold also covers the same visual cell on other frames (twin questions).
- **Answers for new states do not train yet (found 2026-12-09, work order 45, pane w1:pH).** `phone/tools/retrain.py` (about line 251) skips every label whose class is not already in the frozen benchmark, and `rune_data.VARIANTS` lists only normal, enhanced, shocked, no_dissolve and fog_unknown. The user's first pane answer (wood + locked, review item `24844c66ff73…`, frame `phone/screenshots/arena-t1/v2-now.png` cell 0,1) was stored and imported but not trained (`fit` printed "unsupported class or missing slot"). Build: user-verified new classes become trainable, consumers treat unknown variants as special, and the learn report says per answer whether it was trained. See `TASK-45.md`.
- **Form usability (work order 43c, pane w1:pC).** First real use on 2026-12-09: no label when the new-state text box opens, Esc cancels the whole question without confirmation, the long states list hides `locked`, and a cell from an earlier multi-cell question cannot be asked again (so no corrections in the pane). See `TASK-43c.md`.
- **Bad label to hold.** Review item `7b59316bd19e7829bca90f9a91911a31a50b17ea42658bd3b0f41a9d0df3b6f6` (the GO cell of `phone/screenshots/arena-t1/w5.png`) is saved as type `light`, state `go`; the crop shows a pink Heart behind the GO tag. Do not train on it until the user corrects it. The later question items for the animated GO/END cells of `arena-t1` (frames `f1b.png`, `f2.png`) are obsolete: close them, do not train on them. On 2026-12-09 the queue had 88 items, 2 unanswered.

### B2. Card inventory scan and team analysis

- **Problem.** All "team cannot clear it" verdicts looked only at team 1-1. The full backpack (about 908 cards) was never scanned: the scan stopped three times (USB check, name question, then a `charmap` console encoding error in the driver on 2026-12-09 with 0 cards recorded).
- **Build.** Fix the encoding error, run the read-only scan by card number (`.agents/skills/tos-team-glossary`, `inventory.py --help`), then match cards against stage requirements. Preparation by the researcher: `phone/screenshots/arena-task/TEAM-ANALYSIS-PREP.md` (if present). Known owned cards outside team 1-1: 卿雲護庇・蒼璧 (No. 2306, Lv 99), 假面騎士Decade (No. 2704, Lv 99), 天空之神・舒 (No. 216, Lv 69).
- **Then.** Demo runs with a weaker team (user idea: a defensive 蒼璧 team) to prove skills 204 and 703 several times per entry.

### B2. Rune state examples and rules (user answers 2026-12-09, work order 50; facts in [rune-states.md](rune-states.md))

- **Clean hurricane example.** The saved example also carries thorn (the two overlap on that rune). Collect a hurricane cell without thorn.
- **Frozen levels.** (a) Collect one example per frozen level (level 1, 2, 3; each has its own shape and colour). Until then training keeps one class `frozen`; the chosen level is only stored in `extra`. (b) Solver: a frozen cell is a no-dissolve cell for as many turns as its level (the level drops by one after each turn). **Open question for the user (do not guess): may a frozen rune be moved (dragged over, swapped) while it cannot be dissolved, or does it stay fixed?**
- **Race rune examples.** We only have the elf mark (妖精類). Collect one example for each of 神族, 魔族, 人類, 獸類, 龍類, 機械族. Training keeps one class `race_mark`; the race is stored in `extra` only.
- **Question-mark rune.** No example yet: a real crop, verified by the user, is needed (`hidden`).
- **Extra details are not used yet.** `extra` (frozen level, race) is stored with the answer and shown again in a correction; no reader, solver or classifier uses it.

### B3. Animated states by kind (work order 62)
Built: `sticky`, `blessed`, `shot` states; `phone/tools/state_kinds.py` recogniser; `special_cells.PreTouch` accepts a cell of a known kind when a user answer for the state exists and the plan obeys its handling. Open: (a) ask the user once for `blessed`, `shot` and `thorn` (no answer exists); (b) the solver (autospin.js) does not know sticky or shot cells: a hand plan that ends on one must print `[TOS] STOP_END_OK=x,y`, and `turn.py` (the arena loop) still stops on such cells because it gates before it plans; (c) the old state `shield` and `blessed` show the same picture: ask the user whether they are one state; (d) sticky, blessed and shot were seen on one colour or two each (water and heart, dark): other colours are refused until the user answers once.

## C. Evaluation and housekeeping tools

- **C0. Move the builders to separate worktrees (user rule 2026-12-09, in `AGENTS.md` "Builders work in a separate copy").** On 2026-12-09 the builders of work orders 43c (w1:pC), 44 (w1:pB) and 45 (w1:pH) still edit the main folder while the phone operator plays from it; a half-built locked-rune rule made `test_tolerant_gate.py` fail and could refuse a live move. These three finish in place (moving them mid-work risks losing edits); every later work order starts in a worktree. Needed once: a small script that creates the worktree, checks that no junction or symlink leaves it, and a merge step for the commander.
- **C1. Safe worktree cleanup.** On 2026-12-08 `git worktree remove --force` followed a junction that an eval agent had made to the main `.venv` and emptied it (rebuilt with Python 3.12; all tests pass). Build a cleanup script that refuses to delete through junctions or symlinks that leave the worktree, and forbid such links in eval runs.
- **C2. Eval sandbox isolation.** Eval agents wrote `ask_user.py` questions into the real review queue (4 items removed on 2026-12-08). Eval runners must give each run its own review folder.
- **C3. Test cache can hide a broken solver (Medium finding, review of work order 39).** `.agents/skills/tos-phone-tour/scripts/subprocess_cache.py` `key()` hashes the content of `phone/autospin.js` but not the files it loads (`algorithm.js`, `phone/parallel.js`, `phone/puzzle-*.js`) nor the Python modules the shadow reader imports. A change in those files still hits the saved output in `fixtures/freeze-live/subprocess-cache.json`, so `test_freeze_live.py` can pass on a broken solver. Fix: add a digest of those dependency files to the key (for comparison, `test_turn.py` `code_hash()` already hashes `autospin.js`, `parallel.js` and `algorithm.js`), regenerate with `regen_subprocess_cache.py`, and prove it: a one-line change in `algorithm.js` must give a cache miss with `FREEZE_CACHE=strict`. Do this only when no other agent is editing `phone/` or the skill scripts: a first attempt on 2026-12-09 was reverted because the cache went stale while two agents were editing. Keep the digest narrow (solver files, the shadow reader and its model), not every file in `phone/tools`. Other open Medium findings of the test-speed orders: see the latest `REVIEW-40-FINDINGS*.md` and `REVIEW-41-FINDINGS*.md` (1 and 2 items).
- **C4. No tracked list of Python packages.** The repo `.venv` was rebuilt by hand on 2026-12-08 (Python 3.12: `numpy`, `opencv-python`, `pillow`, `rapidocr_onnxruntime`, `opencc-python-reimplemented`). Add a tracked `requirements.txt` with pinned versions (`.venv/Scripts/python -m pip freeze`) and one line in `AGENTS.md` on how to rebuild the environment.
- **C5. Low findings.** Most accepted work orders carry Low findings (2 to 6 each) in their latest `REVIEW-<n>-FINDINGS*.md`. Batch them when the area is touched next.

## D. Enemy mechanics (research done, not implemented; plans in [mechanics-plan.md](mechanics-plan.md))

- a: 寒、雷、炎、陰、陽之氣 (enemy layers and marked runes)
- b: 脈流狀態 (scene rule that limits active skills)
- c: 符石佑律 (what replaces exploded or removed runes). First test: 第四間章 眾生貪婪 › 第六話 欺凌 W1.
- e: L 字限盾 (≥3 groups), not three outlined puzzles. First test: 石碇岩 W2.
- f: 靈罩 (earn a player layer, then account for enemy attacks)

## E. Game tasks (state on 2026-12-09; the user decides spending)

- **回鍋任務** (about 26 days left). 初階 and 簽到: all CLEAR. Open in 中階: stamina 2,000 (about 1,250), summons 5 (1/5). Open in 高階: stamina 3,000, arena 20 (10/20 before 2026-12-09; 5 free battles per day), summons 10 (1/10), relics 多重分裂 and 淪喪於光芒 地獄級 (need shock, Ignite, enhanced Dragon runes or far more damage than team 1-1 has; wait for B2). Summons: the user does them by hand; agents never summon. The two "complete all tasks" rows cannot clear without the summons.
- **Stamina spending is on hold** (user, 2026-12-08). Limited-time stages come first when it is released: research in `phone/screenshots/arena-task/LIMITED-STAGES.md`. Best value: the 7 限時合作龍刻武裝 stages (25 stamina each, first clear gives one 龍刻 weapon of choice, enemies 1M HP without skills, until 01-03). The collaboration fight stages need 1e12+ damage per turn: not possible with current teams.
- **Backpack.** The ordinary backpack was 908/915 on 2026-12-07 and every battle adds drops; at 915 the arena and stages refuse entry. The user approved moving low-value cards to the material backpack (not dismantling): see `phone/screenshots/arena-task/MATERIAL-MOVE-REPORT.md` for the cards moved. New cards need a new approval with the exact cards.
- **Guild keys.** The 布蘭克之匙 cap is 500; above it the guild mission screen is blocked. On 2026-12-08 the balance was 733 after the 250-key task reward. Before guild missions, spend about 250 keys in the 公會鎖匙商店 on 鬼魅萬年靈魂石 (keys only; user-approved pattern). 靈魂的獻祭 missions may use one 鬼魅萬年靈魂石 each (user-approved).
- **Arena.** After the 2026.700 update the arena failed to load ("與伺服器連接中斷 #3", an asset-bundle exception for card 2860); a reinstall on 2026-12-09 fixed it. Account: UID 727248745, bound to Google and Facebook; the user logs in with Facebook.

## F. User rules for cards (2026-12-09)

- **The user presses the final confirm himself** for every dismantle (分解), sale and feed (強化合成): the agent prepares the selection, stops at the preview or confirm dialog with it open, reports target, materials, experience, level after, fee or coins, and waits. The agent never presses that last 確定.
- **Never merge duplicate cards into each other** (user: "never B"): extra copies of a card stay as separate cards unless the user names the exact cards and the operation.
- **Feeding material cards (強化素材) into a card needs a plan first**: for each material its real use from the wiki (experience, skill level, evolution or other), the receiving card, experience gained, level reached and coin cost; then the user's approval of the exact cards.
- 移至素材背包 accepts only cards the game lists as movable (Dual Max / Skill Lv. Max): the 14 強化素材 cards of the 2026-12-09 scan are not movable.

## G. State on 2026-12-10 (after work orders 46 to 64)

- **Game.** 多重分裂 地獄級 cleared (高階 task row done) with team 1-26. Open in 高階: 淪喪於光芒 地獄級 (team 1-27 is saved), the stamina bar, summons.
- **Game.** Arena rank is Platinum. Backpack was 876/915. The local card list is about 49 cards out of date.
- **Merged, not proven on the phone.** `turn.py` across ordinary waves; STATUS with wave and enemy HP; exit 0 on the killing turn.
- **Merged, not proven on the phone.** Animated states by kind (sticky, blessed, shot, enhanced); the unreadable-mark rule; the answer store that skips one bad entry.
- **Merged, not proven on the phone.** Solver: touch-ends-move cells, exact first-batch count, enhanced targets, own escalation of beam and path.
- **Merged, not proven on the phone.** `wifi-hold` and the device-side drag schedule; `scan_backpack.py --update`; `growth_read.py` and `growth_plan.py` (no input).
- **Proven on the phone.** `fast-hold` over USB: 17 of 17 scored turns matched. Over Wi-Fi: 1 miss in 2, so `wifi-hold` needs a live sample.
- **Next on the phone.** The arena test of `phone/screenshots/arena-task/ARENA-1210-PLAN.md` (Sonnet against Haiku as operator, seconds per turn).
- **Next on the phone.** Read the 預設隊伍 tab before a relic entry; then 淪喪於光芒 over USB; then an update scan.
- **Open Mediums.** Review 60 M1 (`board_answers.py` frame check wording and test); review 62 and 64 leftovers are fixed. Review 55 M4 is fixed.
- **Open, not built.** A tapping tool for card growth (the user presses every final confirm); helper selection (A5); a combo counter reader for STATUS.
- **Tests.** Full check about 190 to 260 s for 86 files; fast tier about 40 s. After a solver or reader change run `node docs/shared-harness/regen-test-caches.js`.
