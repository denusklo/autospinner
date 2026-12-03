# Battle playbook

## Prepare one battle

1. Match the stage, difficulty, cost, and enemy skills to the live preview and wiki. Confirm the user's stamina approval.
2. Inspect the current team. The observed team was 1-1 with Pandora as leader. Do not change teams without explicit approval.
3. From the stage list, tap the verified stage (525,483). On the next screen, tap the ally slot (962,558).
4. In 選擇戰友, inspect the first helper (512,260). Confirm the official helper 希望吞蝕・潘朵拉. Tap 選擇 (678,1392).
5. On 戰鬥準備, open 關卡資訊 (792,941). Inspect each wave's enemies: HP, attack, defense, CD, and skills. Compare these values with the wiki for the same stage and difficulty. Evidence: `phone/screenshots/soul-20261203-130721/info.jpg`.
6. Inspect the final preview and remaining stamina. Only then tap 確定 (889,2234). Capture the first wave.

Use a new run folder for each battle. The [live scripts](../scripts/) require `TOS_SERIAL`. Offline tests and OCR do not access the phone. Use Bash, ADB, FFmpeg, Node, and Python with NumPy and OpenCV. For the historical prep coordinates, compare each control with a fresh full-size screenshot first.

- `snap.sh RUN_DIR NAME`: save a full PNG. For a fast navigation preview, use `fast.py OUT.jpg`.
- `step.sh RUN_DIR N X Y LABEL`: capture before and after one tap. Use a unique action number and describe the visible control. Inspect the result and record the observation in `actions.log`.
- `prep.sh RUN_DIR`: one tap per call, in the order above. Inspect each result before the next call. If a control moved, stop. Do not advance on the basis of filenames alone.
- `enter.sh RUN_DIR`: use only at the approved 確定 screen. This separate action spends stamina.
- `spin.sh RUN_DIR NAME [options]`: use for one ordinary turn on a verified board. It sets `--step-ms 12`. Inspect the solver log and result image. The wrapper returns a nonzero status for `ABORT`, even when the solver exits 0. A live turn also requires a `[TOS] SPIN=done` line. A dry run does not require that line. A missing marker does not prove that the phone received no input. Do not repeat the move.

### Check the preparation screen with OCR

From the repository root, use this example for the archived Episode 4 preparation screen:

```bash
image=phone/screenshots/enota4-20261203-001504/p4-after.png
.venv/Scripts/python .agents/skills/tos-phone-tour/scripts/ocr.py "$image" --expect '隊伍資訊' --expect '關卡資訊' --expect '第四話 莫名的危機'
```

For a new check, use a fresh capture and the expected stage name. If any label is missing, stop. Read the title 戰鬥準備 visually: OCR misses it in this example. Inspect the stage, difficulty, cost, and any warning in the full image. Stop at a warning. Do not use a text match as permission to enter. See [screen text and warnings](places.md#read-screen-text) for cropped checks and OCR errors.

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
6. Only for the approved turn, use `python drag.py RUN_DIR FAST_REF PLAN` from the scripts directory. Confirm that the board accepts input. The script waits up to five seconds for both MaaTouch header lines (`^` and `$`). It checks power, foreground, and the current 1080x2340 primary display. The script opens one MaaTouch stream. It does not request an acknowledgment. Before touch-down, it captures one fresh frame with the same raw recorder as the reference. The board starts at `(0,620)` in this frame. Each cell is 90x90 pixels. Except for [explicit animated cells](#animated-cells), every channel must match, including the cell edges. Touch coordinates stay in full device pixels. The three-second limit starts **before capture** and ends immediately before the first touch-down write. It includes transfer, decoding, and comparison. See `capture_age_s` and `down_attempted` in `actions.log`. If the frame is too old or any guard refuses, stop. Never withdraw from an arena battle to clear a refusal.
7. Send the accepted path only once. The script attempts `u 0` and `c` once on the same stream, including after a write error. It allows 0.3 seconds for the release, closes stdin, and waits with a timeout. There is no separate release file, second injector, or replay.
8. Read the screen check. The script uses fresh 540x1170 frames for up to eight seconds from the release write. The board must differ from the actual pre-drag frame outside any listed animated cells. The **entire** changed board region must then match across samples at least one second apart. A change during that interval restarts the timer. Transfer time alone does not count. A return to the original board resets the check. Continuous animation can prevent confirmation. Do not enlarge the mask or repeat the drag.

| Live `drag.py` exit | What it means | What to do |
|---|---|---|
| `0` | A changed board region remained stable in the captured samples. | Inspect the result. This does not prove that every move reached the game or that the battle was won. |
| `1` | The script stopped before it attempted touch-down. | Stop and inspect the refusal. Do not bypass the guard. |
| `3` | Touch-down was attempted. Dispatch, release, or screen observation was inconclusive. | Inspect the phone and `actions.log`. Never resend the drag or the release. |

The stream exit status is diagnostic only. Status 137 can accompany either a changed, stable board or an unchanged board. If the first wait times out, the script records `stream_wait_timeout=True` and stops only the local ADB client. After a complete release write and successful cleanup, it uses the remaining observation time. It does not start a new eight-second window. Incomplete writes or unsuccessful cleanup after touch-down give exit `3`. `actions.log` records the stream status, sample count, observed change, and stable interval. `drag-gate-*.raw` stores the pre-drag frame; the matching `.post.raw` stores the last usable post-release frame, if available. Archive, log, and status-output errors do not change the touch outcome. The recorded arena drag produced seven combos despite an error from the old tool. See `phone/screenshots/arena-task/LIVE-ISSUES.md`.

**Installed injector, 2026-12-03:** In three live no-touch trials, MaaTouch printed `^ 10 1080 2340 255` and `$ 255`. Neither `c` alone nor a tagged 50 ms wait followed by `c` produced a response. All three streams printed `Killed` on stderr and exited 137 after stdin closed. Each separate `u 0` / `c` file produced `Ignore touch event, it was generated for a different device size` and exit 137. None confirmed a release. These observations explain why the guard uses screen evidence instead of acknowledgments or a second injector. The [probe log](../../../../phone/screenshots/skill-task-20261203/maatouch-probe/actions.log) records commands and timings. No live drag was attempted.

The measured noise floor was **0 levels per 8-bit color channel**. The archived `pz.png` and `drag-gate.png` in `phone/screenshots/enota4-20261203-001504/` were separate captures with identical board pixels. Pixels outside the board differed. Do not increase the tolerance for animation.

Offline checks: `python drag.py --gate-test FAST_REF LIVE_FRAME` compares the reference with the saved `drag-gate-*.raw`. It also accepts two archived 1080x2340 PNGs for offline comparison only. Do not mix capture sizes. It prints `accept` or `reject` with the affected cells. `python drag.py --plan-test PLAN` checks a complete solver log without sending input. Use `python test_guards.py REF_PNG CHANGED_PNG REJECTED_LOG` for the regression tests. Supply `pz.png`, `after-pz.png`, and the Episode 9 `bd.log`. None of these checks use ADB.

## Animated cells

Use the exact comparison first. At the 黃金之日 精英級 boss, the animated shocked Heart at `1,1` caused a refusal. See `boss.txt`, `bd.log`, and `actions.log` in `phone/screenshots/gold-20261203-134922/`.

1. Inspect the reference and a fresh full PNG. Identify the animation and confirm the same board, rune types, and effects. Candidates include shocked (`^`) or shattered (`x!`) cells, fog, bubbles, and sparkling enhanced runes. If the contents or effect of a cell are unclear, stop.
2. Name each animated cell in the board file used for the plan. Use its zero-based `column,row` and its effect. A separate comment line such as `# 1,1 shocked Heart` can identify the cell. Keep the correct rune and overlay in the grid. `drag.py` does not read the board file. Compare it with the explicit list yourself.
3. List at most six distinct cells. The path must avoid every listed cell, including its start and end. For the example, use `python drag.py --plan-test PLAN --animated "1,1"` and `python drag.py --gate-test FAST_REF LIVE_FRAME --animated "1,1"`. Use the coordinates from the current board, not from the example.
4. For an approved drag, use `python drag.py RUN_DIR FAST_REF PLAN --animated "1,1"`. For multiple cells, use one quoted list with spaces between coordinates. The script records the list in `actions.log`. It skips each listed cell, including its edges. Every unlisted pixel on the board must still match. If another cell differs, stop. Do not expand the list to clear a refusal.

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
