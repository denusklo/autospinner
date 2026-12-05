# Battle playbook

## Prepare one battle

1. Match the stage, difficulty, cost, and enemy skills to the live preview and wiki. Confirm the user's stamina approval.
2. Inspect the current team. The observed team was 1-1 with Pandora as leader. Do not change teams without explicit approval.
3. From the stage list, tap the verified stage (525,483). On the next screen, tap the ally slot (962,558).
4. In 選擇戰友, inspect the first helper (512,260). Confirm the official helper 希望吞蝕・潘朵拉. Tap 選擇 (678,1392).
5. On 戰鬥準備, open 關卡資訊 (792,941). Inspect each wave's enemies: HP, attack, defense, CD, and skills. Compare these values with the wiki for the same stage and difficulty. Evidence: `phone/screenshots/soul-20261203-130721/info.jpg`.
6. Read stamina with `screen.py` on a screen that shows BATTLE. Before 確定, scan the preparation screen and inspect it as specified below. Capture the first wave after approved entry.

Use a new run folder for each battle. The [live scripts](../scripts/) require `TOS_SERIAL`. Offline tests and OCR on saved images do not access the phone. Use Bash, ADB, FFmpeg, Node, and Python with NumPy and OpenCV. For the historical prep coordinates, compare each control with a fresh full-size screenshot first.

- `snap.sh RUN_DIR NAME`: save a full PNG. For a fast navigation preview, use `fast.py OUT.jpg`.
- `step.sh RUN_DIR N X Y LABEL [--scan-warnings]`: capture the screen, check the foreground, tap once, and capture the result. The optional scan prints `WARNINGS=...` from the after-PNG. It cannot send input or change the tap result. Inspect the image and record the observation in `actions.log`.
- `prep.sh RUN_DIR`: one tap per call, in the order above. Inspect each result before the next call. If a control moved, stop. Do not advance on the basis of filenames alone.
- `enter.sh RUN_DIR`: this separate action taps once at (889,2234) and spends stamina. It does not read the stage title. First compare the stage, difficulty, cost, and visible 確定 at that location with the approval.
- `spin.sh RUN_DIR NAME [options]`: use for one ordinary turn on a verified board. It sets `--step-ms 12`. Inspect the solver log and result image. The wrapper returns a nonzero status for `ABORT`, even when the solver exits 0. A live turn also requires a `[TOS] SPIN=done` line. A dry run does not require that line. A missing marker does not prove that the phone received no input. Do not repeat the move.

### Check the preparation screen with OCR

Use OCR for stamina, its timer, stones, coins, tickets, backpack usage, souls, and selection counts. Before **every confirm**, scan a fresh full screenshot with `screen.py IMAGE --json`. Inspect the image and compare the visible labels and costs with the user's approval. For any warning, mismatch, or unreadable required value, stop and inspect the image. If the screen changes, repeat both checks. OCR never authorizes a tap.

Use `ocr.py --expect` only to read a name or label. This archived Episode 4 example sends no input:

```bash
image=phone/screenshots/enota4-20261203-001504/p4-after.png
.venv/Scripts/python .agents/skills/tos-phone-tour/scripts/ocr.py "$image" --expect '隊伍資訊' --expect '關卡資訊' --expect '第四話 莫名的危機'
```

OCR missed the heading 戰鬥準備 in this example. Never connect the OCR exit code to a tap command. See [screen text and warnings](places.md#read-screen-text) for cropped readings.

### What the OCR measurements show

- **Recorded phone observations ([OCR-LIVE.md](../../../../phone/screenshots/arena-task/OCR-LIVE.md)):** Full-screen OCR took 1.859 to 3.180 s, excluding capture. It read 907/905 slots, 41,282 souls, and the selection count of 1. The cropped name check read 銀曉信徒 in 1.766 s, including startup. OCR did not identify the selected portrait or establish that a button was disabled. Two dialog scans omitted 選 from `分解已選定的 1 張封印卡？`. The former exact-text gate refused the confirm. No confirm tap occurred.
- **Offline benchmark ([45 archived PNGs](../../../../phone/screenshots/skill-task-20261203/OCR-BENCH.md)):** Median 1.73 s per image, excluding capture and startup. Exact readings: stamina 7/7, timer 2/2, tickets 13/13, backpack 2/2, coins 7/7, stones 19/21. Buttons scored 20/22 and titles only 1/4. One recorded card-name fragment matched. All 11 labeled warning checks matched. False warnings: 購買 0/4, 稀有/潛力 0/1, 魔法石 0/1. These denominators cover only the named categories. Neither measurement establishes tap safety.

### Compare each captured battle board (shadow only)

Use `shadow_board.py` on **every saved battle board**, including boards captured during an approved live turn. Use the repository `.venv` from the root. The tool reads a full 1080x2340 PNG or a 540x1170 capture. It sends no input. Inspect the image first: the tool cannot distinguish a board from a dialog or a moving board.

```bash
.venv/Scripts/python -B phone/tools/shadow_board.py "$PNG" --board "$BOARD" --recognizer-log "$LOG"
```

Both comparison arguments are optional. Give only references for the **same board before the move**. The parser accepts one `BOARD — DETECTED` table or one raw `BOARD_ROW0` to `BOARD_ROW4` block. It does not use a simulated result. Use a capture log, not a solver plan. The shadow tool refuses logs with solver or board-file markers. An unmarked rune supplies only its base. `^` means shocked and `%` means no dissolve. Unsupported overlays and combinations stay unscored. Inspect their saved crops. A hidden placeholder is not a verified color.

The output gives 30 predictions and a similarity score, not a probability. `phone/datasets/cells/shadow.jsonl` records the image hash, model hash, comparisons, and any disagreement crops. A training frame is not an accuracy test. **The classifier never decides a move.** If readings disagree, inspect the full PNG and retain the crop for labeling. Prefer the [verified board-file procedure](#plan-from-a-full-png) for that turn. If the board or effect is uncertain, stop. Never turn predictions into solver input or bypass a drag guard.

**Ask when unsure:** Stop moving if a rune or overlay is uncertain, or a new state appears. Use `phone/tools/ask_user.py RUN CELL... --image FRAME.png` on the saved screen. Show the question to the user and wait. Record each user-confirmed new state here as a scoped rule before using it in a plan. Include its handling and evidence ID. If handling is unknown, do not guess. A label never authorizes a move.

Use the [offline feedback loop and human review page](feedback-loop.md) after each session. Review disagreements, unknowns, and outcome flags. The older `train_cell_classifier.py --append` builds a legacy baseline, not a promoted version. Use `retrain.py` for versioned updates against the fixed holdout. Neither model supplies solver input.

### Later OCR observations (2026-12-04)

In ten card details, OCR gave only two complete names after script normalization. It read the selection count of ten but could not associate that count with the four visible warning portraits. On the relic collection page, OCR read 31/275 as backpack usage. On the Celestial receipt it flagged `獲贈1粒魔法石`: a gift, not a cost. Read the title and field label on the image. A total coin balance is not the battle reward. [Local measurements](../../../../phone/screenshots/arena-task/OCR-LIVE.md).

## Fast turn loop

Use `turn.py` only inside an approved battle, on a researched ordinary wave. Do not start it on a shield that needs a special route, a skill, a hidden rune type, or 潘朵拉盒子. It never enters or leaves a stage. No OCR reading, model prediction, or previous turn grants approval.

At wave setup, identify the stage, difficulty, enemy, and phase. Save one native fast PNG with `drag.py --capture-ref` and verify the wave on that image. Keep this reference for the entire invocation. Do not use a resized screenshot. Choose flags for **this wave only**. The reference identifies the expected scene by its pixels, not by a persistent wave number. Visually identical phases are not distinguishable. If the phase is ambiguous, handle it outside the loop.

From the repository root, for example:

```bash
# Set TOS_SERIAL only after identifying the device. The usual USB serial is d6c36aba.
py=.venv/Scripts/python
tools=.agents/skills/tos-phone-tour/scripts
"$py" -B "$tools/turn.py" "$RUN_DIR" --wave-ref "$WAVE_PNG" \
  --first-combos 5+ --first-wave-no l --max-turns 4 --min-hp-percent 60
```

Use each option only once. A duplicate wave reference or stop limit refuses the command before device access. The turn limit defaults to one. The default HP floor is 50%. Unknown HP stops the loop. Enemy CD readings are advisory unless you specify both `--stop-cd N` and `--enemy-count N_ENEMIES`. With that limit, an incomplete reading or a CD at or below the limit stops the loop. `--solver-seconds` sets the dry solver timeout (default 20). The supported solver options are the five first-batch targets, `--clear-all`, `--beam`, and `--max-path` listed below. With an explicit `--max-path N`, the loop counts moves in the final route. If there are more than N moves, it stops before opening the touch stream. Do not supply live, manual board, mask, or skill options.

Each turn uses a serial-pinned fast capture, a full warning scan, and one dry plan from that capture. A separate shadow reading records evidence only. Each complete tile must match a verified example of its color pixel for pixel. This rejects unfamiliar artwork and faint non-gold outlines that an average or a color threshold can miss. The dry solver also uses the puzzle detector before ordinary recognition. Only a frame without detected outline edges can continue. A closed, partial, or ambiguous outline stops the loop regardless of the pixel difference from a plain cell.

The gallery includes two complete boards from native 540×1170 captures: `relics-20261204-1121/rank1/w5-ref.png` and `relics-20261204-1121/arena/light2-ref.png`. A separate Water example comes from `stamina2-20261203-230904/w4a-ref.png`, cell `(5,2)`. Its top edge differs from the arena Water example. Each example must still match the entire tile. The gallery also contains Pandora-marked tiles of all six colors. No part of the corner mark is masked. An ice-covered skull or an unverified tile still stops the loop. The following reference cells use `column,row` coordinates under `phone/screenshots/`:

| Marked rune | Source PNG and cell |
|---|---|
| Water | `celestial-local-20261204-0919/w4/ref.png` `(0,1)` |
| Fire, Heart | `relics-20261204-1121/rank1/w8-ref.png` `(0,2)`, `(5,1)` respectively |
| Wood | `relics-20261204-1121/rank1/w5-ref.png` `(5,3)` |
| Light | `relics-20261204-1121/rank1/t1.png` `(0,2)`. This frame also supplies the plain tile gallery. |
| Dark | `relics-20261204-1121/rank1/w4-ref.png` `(0,0)` |

The loop identifies a move by two ordered lists: the 30 rune colors in row order and the route coordinates. It sends a given route at most once for that layout. A different layout can use the same route. Before touch-down, a refusal stops the loop without recording the move as attempted. After touch-down, even an uncertain drag counts as an attempt. Use one controller at a time and keep the same `RUN_DIR` for the battle. On a later invocation, the loop reads the saved plans and touch outcomes from that directory. If the loop cannot list the battle directory or read a prior turn audit, it stops before touch. Inspect the audit rather than retrying the route.

The loop sends the verified plan through `drag.py`. At planning time, it compares the scene with the approved wave reference. Before touch-down, it compares the scene with the planning frame. Both comparisons require exact scene pixels or verified idle animation. The enemy or party panel can change if both complete panel images belong to the same reviewed animation group in `scripts/fixtures/turn-idle.json`. The party panel includes rows 593 to 595, above the HP bar. There are no ignored pixels. A new prompt inside an animated panel still stops the loop. The current group covers three archived phases of the arena Light encounter, not all idle animations. An unrecognized phase requires handoff. The loop never learns a new phase from the device.

The first HP strip must match the approved reference. After release, HP can change without a wave change. The new reading must meet the HP floor and have the same maximum HP. The pixels must match a verified HP strip or the changed digits must match glyphs from the original counter. All other changed pixels cause a handoff. OCR alone cannot approve the change. Before touch, the entire HP strip must still match the planning frame exactly.

After release, an enemy CD can change at the same position without a wave change. Both complete counter images must match verified examples of the respective readings. The rest of the enemy panel must still match the reference or verified idle animation. `scripts/fixtures/turn-cd.png` contains 51×25 crops from `relics-20261204-1121/rank1/{w5-ref,t1,w5turn,w4-ref}.png`. An unknown change requires handoff, even when `--stop-cd` is absent. A configured CD limit still applies. The pre-touch check does not permit a new counter value.

Any OCR reading containing `Battle` stops the loop, even with an unreadable counter. The pre-touch gate still requires an exact board match. The two samples must be at least one second apart. The existing three-second capture-age limit includes this comparison.

After release, the observer stores each distinct frame once and records the order in which screens appeared, including returns to earlier frames. A stable pixel change can confirm the drag, but it does not prove the rune layout changed. The loop recognizes the final post-release layout and compares its colors with the pre-move layout. If they match, it stops with exit `2` and `board unchanged after move`. A change in artwork alone does not count. The same comparison applies to the next planning frame and the turn-limit frame. Each retained battle screen must pass the puzzle detector, the cell detector, and the whole-tile gallery. Even one frozen tile, wave banner, or unknown state stops the loop, regardless of later samples. A receipt must be the last observed state for a successful finish. On an apparent receipt, additional OCR strips look for prompts that the full-screen scan can miss. A dialog over a readable receipt still requires handoff. A retry dialog (`重試`), level-up panel (`LEVEL UP!`), or summoner reward panel (`獲得召喚師`) takes precedence over Complete. The loop does not tap these panels or claim rewards. A return to battle after a receipt also requires handoff. Missing samples or more than 12 distinct frames stop the loop. For a complete set of samples, the loop stops inspection at the first unsafe screen. It records the sample number and reason in `turns.jsonl` and saves the screen in `*.post-event.png` when available. Do not loosen the checks or add a mask to continue.

| Exit | Meaning and next action |
|---|---|
| `0` | The screen shows Complete and the return control, with no battle HP. A story receipt also needs the reward field. An arena receipt needs the arena heading, total score label and value, and arena HP label. The loop sends no input on either receipt. |
| `2` | Read the JSON `reason`. Stops include sleep, lost focus, a warning or dialog, low or unknown HP, a CD limit, a changed wave or stage, and the turn limit. An unknown or special cell, unsettled board, solver timeout, `MISS`, `ABORT`, invalid plan, missing final dry marker, or drag refusal also stops the loop. |
| `1` | A configuration, capture, solver process, or file error stopped the loop. A short frame or recorder timeout before touch-down returns `1`. After touch-down, an unconfirmed drag returns `2` instead. Inspect the evidence before any further action. |

The final JSON gives the path to `turns.jsonl`. Each line includes the turn, step times, readings, and outcome. The same folder contains the reference for each plan, the complete solver log when available, and the drag evidence. `sent` counts only drags with a confirmed screen change. An unchanged recognized layout still stops the loop. Check `down_attempted` even when `sent` is zero. If a log write fails after touch-down, the loop stops with exit `2`. Read `screen_confirmed` to distinguish a stable changed board from an uncertain drag. If `turns.jsonl` is unavailable, look in `actions.log`. If standard output is unavailable, look at standard error. A missing record does not mean no touch occurred. **Never resend the move or release after an uncertain drag.**

On handoff, inspect a fresh screen, the stopped turn, and the approval. Handle special turns with the visual checks in [Plan from a full PNG](#plan-from-a-full-png). Never withdraw or tap a dialog to clear a refusal. At the turn limit, the loop examines the final board without planning a move. The wave reference identifies the expected scene only. A refusal does not retire the reference or reserve the board. If the wave changes, inspect it and select a verified reference and flags for that wave. The 15 to 25 second goal per turn has no live timing verification.

## Freeze probe

Some enemy skills show information only after the move starts: weathering (185, 204), question-mark runes (285, 問號珠) and the required first-batch combo count (703, 光球 on the enemy). `scripts/freeze_live.py` touches the start cell, steps one cell, holds the rune and pauses the game process (`su kill -STOP`). It then reads the frozen screen, plans from the held cell, resumes the game (`kill -CONT`) and finishes the route. The move timer does not run while the process is paused.

**PvE only.** The tool refuses before touch unless the idle frame shows the PvE gold coin icon at the top left. Arena battles show a trophy and score there, so they are refused. A second check on the frozen frame releases in place. Do not use the tool in the arena or in any battle against other players. The user authorized the process pause for PvE on the user's own rooted phone; a normal battle approval also needs the stage approval.

From the repository root in Git Bash, with `TOS_SERIAL` set to the verified phone:

```bash
live=.agents/skills/tos-phone-tour/scripts/freeze_live.py
.venv/Scripts/python -B "$live" weather --run RUN_DIR --start 5,0 --step 4,0 --record -- --first-combos 4+ --beam 800 --max-path 30
.venv/Scripts/python -B "$live" reveal  --run RUN_DIR --start 2,2 --step 3,2 --record -- --first-combos 3+ --beam 600 --max-path 30
.venv/Scripts/python -B "$live" orbs    --run RUN_DIR --start 2,2 --step 3,2 --record -- --beam 600 --max-path 30
```

- **weather:** compares white crack pixels per cell between the idle and frozen frames. Cells that are already weathered before the step (skill 185) and every new weathered cell become untouchable (`!`) in the plan; the route never enters it. The frozen board must agree with the idle board after the step, else release in place. Live result: 進入桃山的契機 高級 W7 (204), mark at (5,1), 138 billion damage.
- **reveal:** reads all 30 runes on the frozen frame. Ordinary cells need confidence of at least 0.55. The held cell and the finger cell above it need hue agreement. One unknown cell means release in place. Live result: 干擾 2 W3 (285), 28-move route, boss killed.
- **orbs:** plans exactly 3, 4 and 5 first-batch combos while frozen, then waits for the agent until the deadline. The log line `write the orb count (3, 4 or 5) to …` names a new answer file for this attempt. Open `RUN_DIR/frozen.png`, count the white 光球 on the enemy (not the small skill icon under CD) and write the number to that file. No valid answer means release in place. Live result: 後有追兵 高級 W4 (703), 3 orbs, 208 billion damage.

Choose `--start` and `--step` as two neighbour cells on the board (columns 0–5, rows 0–4) that are not weathered, locked or sealed on the idle board. In weather and orbs modes the two runes must have different colours; otherwise a missed step could not be detected, and the tool refuses. After `--`, only offline solver options are allowed: `--first-combos` (not in orbs mode), `--first-attr-combos`, `--first-runes` (not together with `--first-combos` or `--first-attr-combos`, as in spin.sh), `--beam`, `--max-path`, `--first-wave-no`, `--first-wave-have`, `--clear-all` and `--shock-bases`, each once. `--first-runes` is refused together with `--first-combos` or `--first-attr-combos` (as in spin.sh) and always in orbs mode (that mode adds its own `--first-combos`). The tool refuses everything else before touch.

Safety: every ADB call is pinned to the serial. Before touch, the tool checks that the screen is awake, the game is focused and there is exactly one game process. MaaTouch must send a valid header (`^` with at least one contact, the 1080 × 2340 screen and a pressure of at least 100, then `$` with a positive number) within 6 s. Directly before the touch it checks the process again and takes a second PNG: each of the 30 cells must be unchanged and the coin icon present, and the capture must be at most 3 s old. Only ordinary and **enhanced** (white sparkle) runes are planned: the shadow reader's `enhanced` variant counts as its base colour (hue and confidence rules unchanged); a shocked, locked or other variant rune makes the board unknown. A second, independent reader (`autospin.js --turn-frame --dry --inspect-cells`) must also see 30 ordinary runes that match the board reading. In one frame autospin reads an enhanced rune as the electric candidate `Water^` and aborts, so for the cells that the shadow reader called enhanced the tool asks autospin for the per-cell colours (`--inspect-cells --cell-rgb`, accepted by autospin only together with `--turn-frame --dry --inspect-cells`; otherwise, and in any other spelling such as `--cell-rgb=true`, `--cell_rgb` or a repeat, it is rejected before any device access) and refuses at once if autospin marked any cell unknown (the output carries the unknown flag of every cell); it accepts that candidate only if the cell's mean colour sits within 15 on the enhanced signature of the same colour (and nearer to it than to the electric colours); every other cell must still be an ordinary rune (no enhanced Wood signature is known, so enhanced Wood is refused); locked, shocked or puzzle cells refuse the probe before touch. In reveal mode the idle board is hidden and exempt, but the frozen reveal frame must pass the same reader and agree with the shadow reading on all 30 cells (the held cell and the finger cell above it also need hue agreement) before a route is planned. Captures use PNG `screencap`, because `screenrecord` produces no frames while the game is paused.

STOP and CONT must be confirmed by the device. **The phone-side guard is armed and confirmed before STOP**: the tool pushes `/data/local/tmp/freeze-guard.sh` before DOWN (refuses if that fails) and starts a background job `sh freeze-guard.sh run PID SECONDS` (PID kept in `/data/local/tmp/freeze-guard-PID.pid`). **One touch session per game process:** before DOWN the tool reserves the PID on the phone (`reserve`, an atomic `mkdir /data/local/tmp/freeze-session-PID`, separate from the timer lock) and keeps it through UP; a second run gets `BUSY_SESSION`, is refused and sends zero packets. The host saves the reservation token before the request; an uncertain reply (timeout) is undone with that token, and if that fails the tool refuses and names `rm -rf /data/local/tmp/freeze-session-PID`. The phone answers `RESERVED` only if the owner token file was written and read back (else `RESERVE_FAIL`, undone) and `RELEASED` only if the directory is gone (else `RELEASE_FAIL`, exit 3). The reservation is released after UP; if the host dies, clear a stale one by hand (`rm -rf /data/local/tmp/freeze-session-PID`). **Strict rule: the tool refuses before touch while any guard, lock holder, active attempt or stopped game exists for the game process** (`check` verb; the phone must report `IDLE`), and `arm` itself is refused (`GUARD_BUSY`) while another attempt is active, so a second run can never cancel the only timer of a stopped game. Each arm has a token that keeps its terminal state (`expired:TOKEN` after the timer, `off:TOKEN` after CONT or disarm); CONT is acknowledged only for the active token or the same attempt's own terminal state, otherwise `NOT_OWNER`. If the timer cannot start (`GUARD_FAIL`), the attempt is cleared under the lock, so no active token stays behind. Legacy terminal values `off` / `expired` (without a token, from an older script) count as idle only when no guard is alive and the game is not stopped, and never acknowledge a CONT. STOP, CONT, the timer's CONT, arm and disarm all run through this script under an exclusive `flock` on the phone (taken as `{ flock -x 9; ...; } 9>FILE`, because Android's sh closes a plain `exec 9>FILE` fd before flock starts). The kernel releases that lock when its last holder exits, even if it dies; a live slow holder keeps it and nobody breaks in. A lock error stops the command (`LOCK_FAIL`): nothing is signalled without the lock, and the timer retries. So the phone orders STOP against expiry for the same attempt: the timer sends CONT only for a current token and then marks it expired; a STOP with an expired, replaced or cancelled token is refused (`EXPIRED`); CONT needs the attempt's own token (`NOT_OWNER` with another attempt current: the game stays stopped and the newer guard stays armed) and cancels the token and the timer only after a successful CONT, so a STOP that arrives late cannot pause the game again. Disarm needs the attempt's own token (`NOT_OWNER` leaves a newer guard alone). The job sends CONT after the limit plus 1 s, even if the PC hangs or the ADB session ends after STOP. Arming first removes any older guard for the same PID. If the phone does not confirm the guard, the game is not paused and the finger is released in place (exit 4). After a confirmed STOP and a confirmed CONT the tool disarms the guard. If CONT is not confirmed, the guard stays as the last resort. The time from DOWN to a confirmed guard, and to a confirmed STOP, must be at most 3 s (the STOP request gets the real time left as its timeout; with less than 0.05 s left no STOP is sent): a late guard is disarmed and the finger is released in place (the guard is disarmed after UP, never before: the finger goes up right after CONT); a late STOP confirmation means resume and release at once, with no capture, no planning and no orb-answer wait. A guard-arm timeout is exit 4. A **turn budget** (`--move-budget`, must be finite and positive; default 5 s, the base move time: give the real move time of the current team and stage) of running game time from DOWN to the last move covers the time before STOP, the CONT attempts and every packet (estimated 0.02 s each): a route that cannot finish is not started, and a route that overruns stops (UP, exit 3). The budget is checked before and after each sleep and after each write, the last one included. At the default 5 s the long routes (about 357 packets, 5.4 s of sleep alone) are not started, so raise `--move-budget` to the real limit first. CONT has one budget of three attempts for all paths, also after Ctrl+C; an interrupted CONT cancels the route. The tool runs in one thread. One deadline starts just before STOP: 20 s (60 s in orbs mode). While the game is paused, every capture, reading and plan gets a timeout no longer than the time left; a reading or plan that does not finish in time means no route. After the deadline, the tool resumes the game and lifts the finger in place. The route is sent only after a confirmed CONT and a new focus and process check. Every touch packet is written completely; a partial write is completed (the same packet, never a replay), and a refused write stops the touch with exit 3. A message from MaaTouch after its header also gives exit 3. After CONT the route is refused (only UP, exit 3) if the time since CONT is above 2.5 s (the clock starts before the first CONT attempt) or any gap between two move packets, including the write time, is above 0.5 s (host stall; the game move timer keeps running). Routes longer than the requested `--max-path` (or 34 moves) are rejected. MaaTouch messages are read before DOWN and before every move. The last status check comes right before the first DOWN write, which does not check again. A rejection before DOWN sends no touch packet at all (exit 1); after DOWN it stops all moves and releases once (exit 3). A solver run must end with exit 0 and the dry-run marker. A capture timeout while the game is paused means release in place (exit 4). CONT, finger release, closing the touch stream and the recorder each get their own cleanup step, also after errors and Ctrl+C. In weather and orbs modes, the frozen board must match the idle board with the two stepped runes swapped; a weathered cell may read as unknown but not as another rune. The held cell and the finger cell above it always need hue agreement. `--record` must start the recorder before the touch and prove it is alive (its command line names our unique file), else the tool refuses. An unreadable process identity at cleanup counts as unknown and keeps the phone copy; any recorder cleanup error, an interrupt in the recorder delay, or a saved video whose phone copy could not be removed gives exit 3. It records to a unique file on the phone and stops only that recorder (checked by its file name). It saves `RUN_DIR/probe.mp4` and deletes the phone copy only after a confirmed recorder exit and a successful pull (else exit 3 and the phone path is logged); the video holds still while the game is paused.

MaaTouch ends with exit code 137 (it kills itself, adb prints `Killed`) after the tool closes its stdin; this normal end counts as success once UP is confirmed and only if the process was still alive before the close, no EOF or message was already in its status stream before the close, and the stream reached EOF after it (an earlier exit is exit 3; UP is never resent), any other code is uncertain. Exit codes: `0` route sent; `1` refused before touch; `3` error or unconfirmed cleanup after touch, inspect the screen and never resend; `4` released in place after one step (the turn is used, no route). Never retry a probe on the same turn. Ctrl+C after DOWN also gives exit 3.

`scripts/freeze_probe.py --archive` audits the saved evidence of the first live tests. It does not touch the device.

## Allowed spin options

Use an existing `RUN_DIR`. Start `NAME` with a lowercase ASCII letter or digit. After that, use only lowercase ASCII letters, digits, `_`, or `-`. The maximum length is 32 characters. An option cannot serve as the name.

Only `--dry` and `--no-final` are switches. Use each as an exact token without a value. For the options below, use `--option VALUE` or `--option=VALUE`. Do not add spaces inside a value. Use each option only once, including switches. For several rune types, use one comma list, for example `--first-wave-no=w,f`.

Do not combine `--first-runes` with `--first-combos` or `--first-attr-combos`. A rune target does not enforce the combo target. The script refuses both combinations before device access.

| Option | Accepted value |
|---|---|
| `--first-combos` | A positive target from 1 to 99 with an optional final `+`, or `max`. |
| `--first-attr-combos`, `--first-runes` | A positive target from 1 to 99 with an optional final `+`. The solver treats zero as no target. |
| `--first-wave-no`, `--first-wave-have`, `--clear-all` | A comma-separated list of letters (`w`, `f`, `g`, `l`, `d`, `h`) or full names (`water`, `fire`, `wood`, `light`, `dark`, `heart`). Use one notation per list. |
| `--start`, `--end` | `c,r`: one column digit from 0 to 5 and one row digit from 0 to 4. |
| `--beam` | Two to four digits. |
| `--max-path` | One or two digits. |
| `--shock-bases` | One or more letters from `w`, `f`, `g`, `l`, `d`, `h`, separated by commas. No full names. |

The script refuses all other input before device access. This includes `--rounds`, `--check`, `--confirm`, `--after-spin-kill`, and `--board`, even with `--dry`. For a board file, use the separate [dry-run and guarded drag procedure](#plan-from-a-full-png).

## Match the skill to the solver setting

`X` means the specified rune type. Pandora needs at least five total combos for the large multiplier. Cascades count for the leader, but not for first-batch conditions.

| Enemy skill | Setting or action |
|---|---|
| 反首消X符石盾 / 連擊零化【X】 | `--first-wave-no X` prevents a first-batch match of X. |
| 三屬盾 / 五屬盾 | Use `--first-wave-have=w,f,g` or `--first-wave-have=w,f,g,l,d`. Match the listed colors in the same first batch. |
| 累積 N X 符石盾 | Use `--clear-all X` each turn. Remove `--first-combos` while the shield prevents damage. With fewer than three X runes, play for combos to refill the board. Inspect the remaining count after each turn. |
| 固定 N 連擊盾 / ≥N Combo | Use `--first-combos N` for exactly N. Use `--first-combos N+` for at least N. |
| Enemy skill 581 | On the enemy attack turn, fewer than seven **total** combos costs 100% HP. This is not a seven-first-batch shield. With 潘朵拉盒子, three inner groups predict 21 counted combos. See the [dated team skills and clear](stages.md). |
| 首消全X盾 | Use `--clear-all X` to clear every X in the first batch. |
| 十字盾 | Use `--puzzle cross --dry`. A Heart cross satisfies the cross shield. Evidence: `phone/screenshots/enota5-20261203-100740/after-cross.jpg`. |
| 十字盾【≥1組X】 | Use `--puzzle cross --puzzle-type X --dry`. Specify the required color. |
| 拼圖盾 + 首殺盾 | Use `--puzzle auto --dry` for the fixed outline. Compare the detected mask with the screenshot. Plan with the verified mask, color, and `--first-combos 5+`. |
| 泡沫符石 (6951) | Mark each bubble with `x!` in the board file. Use the [first-wave neighbor check](#bubble-runes) before a guarded drag. |
| 電擊 N 顆 | Use a board file with `^` on each shocked cell. Avoid those cells along the route and clear them with a match. |
| 碎裂 | Use a board file with `x!` on each shattered position. Do not touch or dissolve those cells. Expect fewer first-batch combos. |
| 始終盾 / 指定起點終點 | Use `--start c,r --end c,r` with the visible start and end cells. |

## Plan from a full PNG

1. **Before planning**, capture the gate reference: `python drag.py --capture-ref "$FAST_REF"` (from the scripts directory). Use a new `.png` path in the run folder. This saves the first 540x1170 RGB frame as a lossless PNG. `.raw` saves the same bytes without a header. This command sends no touch. Inspect the reference and plan from that board. Do not replace it after planning.
   - For `--board`, read the cells and effects from the reference. Stop if any cell is unclear.
   - The puzzle image reader requires 1080x2340. From the same reference PNG, make a separate planning image: `ffmpeg -n -i "$FAST_REF" -vf scale=1080:2340:flags=neighbor -frames:v 1 "$REF_PNG"`. Enlargement adds no detail. If you need a full screencap to read an outline, check all cells, overlays, and the outline against the gate reference. Stop if you cannot establish a match. Never use the enlarged image, a separate screencap, or a preview JPG as `FAST_REF`.
2. For a fixed outline, use `node phone/autospin.js --puzzle auto --puzzle-image "$REF_PNG" --dry`. Compare `PUZZLE_MASK` with the outline. The observed mask was L-shaped.
3. If a specific color and five combos are necessary, use `--puzzle "$MASK" --puzzle-type "$COLOR" --first-combos 5+` with the same image and `--dry`. For a cross, substitute `--puzzle cross`. **Puzzle and cross CLI modes stay `--dry` only.**
4. For an uncertain puzzle cell, use the [puzzle fallback](#non-gold-outlines-and-uncertain-puzzle-cells). For ordinary board recognition, inspect a zoomed crop of each uncertain cell. Transcribe the base type and overlays from the PNG. Use `node phone/autospin.js --board "$BOARD" --dry` with the required shield settings. Do not guess a base type. Examples: `phone/screenshots/enota3-20261202-234518/boss-board.txt` and `phone/screenshots/enota6-20261203-101435/board.txt`.
5. Save the complete solver output as `PLAN`. For a `[TOS]` log, require `[TOS] DRY_RUN=1` on the last nonblank line. The marker can include `(no touch sent)`. If the marker is missing, reject the log even if it contains a path. A standalone plan such as `water first=N path=...` does not require this marker. Read every `*_RESULT` line. Send only when all say `ok`. Reject the entire log if any line contains `MISS` or `ABORT`, even after a valid `PATH=` line. Do not extract the path to bypass a refusal. Require a successful dry run and a single route. Inspect its start, path, shield condition, and combo count. For the fixed-outline example, see `phone/screenshots/enota4-20261203-001504/pz5-water.log`.
6. **Before every send, visually compare a fresh screen with the planning reference and the complete dry plan.** Inspect all 30 rune types, overlays, start, route, and masked cells, including their neighbors. Confirm that the board accepts input. If any detail differs or cannot be read, stop. Neither the pixel gate nor a shadow prediction establishes identity. Only for the approved turn, use `python drag.py RUN_DIR FAST_REF PLAN` from the scripts directory. The script waits up to five seconds for both MaaTouch header lines (`^` and `$`). It checks power, foreground, and the current 1080x2340 primary display. The script opens one MaaTouch stream. It does not request an acknowledgment. Before touch-down, it captures one fresh frame with the same raw recorder as the reference. The board starts at `(0,620)` in this frame. Each cell is 90x90 pixels. The gate compares pixels in each cell. It skips only the [off-path animation cells](#animated-cells) that you list. Touch coordinates stay in full device pixels. The three-second limit starts **before capture** and ends immediately before the first touch-down write. It includes transfer, decoding, and comparison. See `capture_age_s` and `down_attempted` in `actions.log`. If the frame is too old or any guard refuses, stop. Never withdraw from an arena battle to clear a refusal.
7. Send the accepted path only once. The script attempts `u 0` and `c` once on the same stream, including after a write error. It allows 0.3 seconds for the release, closes stdin, and waits with a timeout. There is no separate release file, second injector, or replay.
8. Read the screen check. The script uses fresh 540x1170 frames for up to eight seconds from the release write. At least one unmasked cell must exceed the pixel limit relative to the actual gate frame. A small shimmer or a masked-only change does not count. A large visual change is not proof of a rune swap. The **entire** changed board must then match pixel for pixel across samples at least one second apart. A change during that interval restarts the timer. Transfer time alone does not count. A return to the original board resets the check. Continuous animation can prevent confirmation. Do not enlarge the mask or repeat the drag.

| Live `drag.py` exit | What it means | What to do |
|---|---|---|
| `0` | A changed board region remained stable in the captured samples. | Inspect the result. This does not prove that every move reached the game or that the battle was won. |
| `1` | The script stopped before it attempted touch-down. | Stop and inspect the refusal. Do not bypass the guard. |
| `3` | Touch-down was attempted. Dispatch, release, or screen observation was inconclusive. | Inspect the phone and `actions.log`. Never resend the drag or the release. |

The stream exit status is diagnostic only. Status 137 can accompany either a changed, stable board or an unchanged board. If the first wait times out, the script records `stream_wait_timeout=True` and stops only the local ADB client. After a complete release write and successful cleanup, it uses the remaining observation time. It does not start a new eight-second window. Incomplete writes or unsuccessful cleanup after touch-down give exit `3`. `actions.log` records the stream status, sample count, observed change, and stable interval. `drag-gate-*.raw` stores the pre-drag frame; the matching `.post.raw` stores the last usable post-release frame, if available. Archive, log, and status-output errors do not change the touch outcome. The recorded arena drag produced seven combos despite an error from the old tool. See `phone/screenshots/arena-task/LIVE-ISSUES.md`.

**Installed injector, 2026-12-03:** In three live no-touch trials, MaaTouch printed `^ 10 1080 2340 255` and `$ 255`. Neither `c` alone nor a tagged 50 ms wait followed by `c` produced a response. All three streams printed `Killed` on stderr and exited 137 after stdin closed. Each separate `u 0` / `c` file produced `Ignore touch event, it was generated for a different device size` and exit 137. None confirmed a release. These observations explain why the guard uses screen evidence instead of acknowledgments or a second injector. The [probe log](../../../../phone/screenshots/skill-task-20261203/maatouch-probe/actions.log) records commands and timings. No live drag was attempted.

**What the gate measures:** It samples the central 90×90 **capture pixels** of each cell. This covers the entire 90×90 fast cell. In a full-size archived PNG, it covers the central quarter of a 180×180 cell. The gate never resizes or mixes captures. A pixel counts if any absolute BGR channel difference exceeds 60. A cell counts if more than 2,025 of its 8,100 pixels change (over 25%). Exactly 60 or exactly 25% does not exceed the corresponding limit. One changed unmasked cell refuses the drag. The gate does not use a rune classifier.

**Known gap:** Adjacent animated cells can hide a swap or a small overlay change. Masked cells are not compared. Even in an unmasked cell, a corner mark can change too few pixels to count. A passing gate cannot replace the visual check before every send. If you cannot distinguish the runes or effects, plan manually or wait a turn. Do not add masks to clear a refusal.

| Archived pair | Largest unmasked changed fraction | Result against 25% |
|---|---:|---|
| Celestial locks, fast reference and raw gate | 17.469% | Accept all 30, no mask |
| Gold boss, full PNGs, `--animated "1,1"` | 0.012% | Accept. Without the mask the shocked Heart reached 27.815%. |
| Episode 4, `pz.png` vs `drag-gate.png` | 0% | Accept |
| Episode 4, `pz.png` vs `after-pz.png` | 100% | Refuse, 19 cells above 25% |
| Celestial-local, eight full-size reference/gate pairs | 21.840% | Accept all eight with the recorded masks |

**Live record, not a new live test:** The [Celestial-local log](../../../../phone/screenshots/celestial-local-20261204-0919/actions.log) records eight sends in 天體運行的規律 and the Complete screen. The operator inspected each board. Only wave 3 used masks, at `(3,1)` and `(0,2)`. That run used the full-size local PNG tool, not this fast-capture implementation. In offline replay, all eight post-move images differed from their own references. They are not unchanged-board controls.

The [recorded Celestial attempt](../../../../phone/screenshots/celestial-20261204-0735/actions.log) refused before touch-down. Passing the archived pair does not establish the current board, authorize a drag, or confirm a live result.

Offline checks: `python drag.py --gate-test FAST_REF LIVE_FRAME` compares the reference with the saved `drag-gate-*.raw`. It also accepts two archived 1080x2340 PNGs for offline comparison only. Do not mix capture sizes. It prints `accept` or `reject` with the affected cells. `python drag.py --plan-test PLAN` checks a complete solver log without sending input. Use `python test_tolerant_gate.py` for the archived animation, threshold, and swap tests. `rune_gate.py` is an unused experiment, not an alternative dispatch path. Use `python test_guards.py REF_PNG CHANGED_PNG REJECTED_LOG` for the other guard tests. Supply `pz.png`, `after-pz.png`, and the Episode 9 `bd.log`. None of these checks use ADB.

### 瘋拆禮物夜, wave 3: 凍結圍城 (491)

On December 4, 2026, the user identified the ice in the [first-turn frame](../../../../phone/screenshots/relics-20261204-1121/rank1/t2.png). On this turn, all 30 runes can match. Use their base colors in the dry plan. Clear as many ice-covered runes as possible on the freeze turn. Each ice-covered rune that remains cannot match for the next three turns. Do not apply the first-turn rule to a later turn without examining the new board.

The user also identified the purple skull at `(5,0)` as the Pandora team's 災害 position mark. Treat a rune with this Pandora mark as its normal color. The skull itself does not prevent contact or a match. If ice or another effect is also present, apply its rule separately. [User question and cell IDs](../../../../phone/datasets/review/questions/question-45f35b5c79e648c5555cc88d.md): `(5,0)` for ice with the skull and `(0,0)` for ice alone.

## Animated cells

Start with no mask. Ordinary lock shimmer passed the archived lock test without one. The archived 黃金之日 精英級 shocked Heart at `1,1` needs a mask for that pair.

1. Identify each animation visually and verify its base, effect, and solver representation. If you cannot establish the board state, stop.
2. Name each animated cell in the board file used for the plan. Use its zero-based `column,row` and its effect. A separate comment line such as `# 1,1 shocked Heart` can identify the cell. Keep the correct rune and overlay in the grid. `drag.py` does not read the board file. Compare it with the explicit list yourself.
3. List at most six distinct animated cells. Visually inspect the boundaries between adjacent effects. The path must avoid every listed cell, including its start and end. Use `--plan-test` and `--gate-test` with the same quoted list. Take the coordinates from the current board.
4. For an approved drag, use `python drag.py RUN_DIR FAST_REF PLAN --animated "1,1"`. For multiple cells, use one quoted list with spaces between coordinates. The script records the list in `actions.log`. The gate skips the listed positions, not their neighbors. Whole-board stability after release still includes them. If the gate refuses, stop.

## Bubble runes

A bubble prevents dissolution, conversion, and explosion of its rune. A clear directly above, below, left, or right frees the bubble. A diagonal clear does not count. If any bubble remains, team attack is zero.

1. From the reference PNG, mark each bubble cell with `x!` in the `--board` file.
2. Use `--dry` with several `--beam` and `--max-path` settings. For each candidate, inspect `FIRST_WAVE_CLEARED`.
3. For **each** bubble, require at least one of its four direct neighbors in that list. Discard the route if any bubble lacks a cleared neighbor.
4. Use one guarded drag for the accepted route. Episode 7 ended in victory after one boss move: `phone/screenshots/enota7-20261203-112122/b1.jpg`.

## Non-gold outlines and uncertain puzzle cells

- **Outline error:** On the thin dotted outline in Episode 7, `--puzzle auto --dry` reported `Puzzle outline border is partial or ambiguous`. Read the mask from the current PNG. If the frame is unclear, stop. The manual mask for that column was `--puzzle '1,0;1,1;1,2;1,3;1,4'`. Use the same `--puzzle-image` and `--dry` options. Do not reuse the example mask for another outline.
- **Cell error:** Image mode refused an “uncertain or modified” cell. The rune at `0,2` was enhanced. Transcribe the base types of all 30 cells from the PNG in row order. If a type or an overlay's effect on the route is unclear, stop.
- **Offline route search:** `planPuzzle` alone found no route for this board. Use the A* rune mover in `phone/screenshots/enota7-20261203-112122/line-run.py` as a reference. Set the start cells and goal mask from the current board. Extend the base route with random adjacent moves. Accept only a route that `verifyPuzzle(types, mask, path, {type})` in `phone/puzzle-route.js` confirms. Inspect the first-batch combo count before a guarded drag. The verified Water line gave five first-batch combos in 44 moves (`verified.log` in the same folder).

## After the result

At level 400 to 401, the level-up screen intercepted taps on 返回選單. Capture the screen. Retry once only after the level-up screen closes and 返回選單 is visible again. Stamina was above the cap and did not increase. Read the actual stamina before the next budget decision.

## Phone and tool hazards

- Before every action batch, require `mWakefulness=Awake` and the game in the foreground. A sleeping phone can return a black image, all `Wood!`, or “did not settle.” Never unlock the secure lock screen. Ask the user. The previous `stay_on_while_plugged_in = 7` setting does not prove the phone is awake.
- A full PNG over Wi-Fi can take about 30 seconds. A 540x1170 raw screenrecord frame takes about two seconds. Use the 450-pixel-wide JPG for navigation only.
- In Git Bash, use `MSYS_NO_PATHCONV=1` for `adb pull` with `/sdcard/...`. Avoid escaped Windows paths in `node -e`. One such command created a stray file.
- Enhanced (sparkling) runes can prevent the board from settling. Use the last complete set of settle rows or read all 30 cells from a full PNG. Match the rows and overlays to the current PNG. If any cell is unclear, stop. Use `--board "$BOARD" --dry`, inspect the complete plan, then use the [guarded drag procedure](#plan-from-a-full-png) for the approved turn.
- On slow Wi-Fi, `adb pull` of the raw capture can fail even when PNG screencap works. Use a full PNG for inspection only. If the fast reference or gate capture fails, stop. Do not substitute a resized screencap or a preview JPG. Examples: `phone/screenshots/soul-20261203-130721/u1-read.log` and `u1-ref.png`.
- On animated boards, `--check` or settle can take more than 60 seconds. Use `timeout`. Inspect the log and a new screen before any further action.
