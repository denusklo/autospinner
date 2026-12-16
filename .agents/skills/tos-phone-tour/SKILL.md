---
name: tos-phone-tour
description: Guide a Tower of Saviors player through the Traditional Chinese Android game over Wi-Fi ADB. Use for city tours, main and side stories, 以諾時代, events, stage research, and authorized battles.
---

# Tower of Saviors phone tour

Procedures live in the tools: run a command with `--help` before you use it (paths under `scripts/`). Offline commands need no phone. At session start run `phone/tools/layout.py status --serial $TOS_SERIAL` (add `--frame` with a fresh screenshot): stale or unknown means no saved taps; do the re-tour in its `--help`.

## Safety card

1. **Approvals.** Stamina budgets, Magic Stones, purchases, summons and team changes need explicit user approval. A stamina budget never covers refills. Close paid offers with **X only**. For card transfer, sale, fusion or dismantling approve the exact cards and the exact operation ([backpack skill](../tos-backpack/SKILL.md)).
2. **Never withdraw** from an arena battle, even if a tool stops. Stop input and report.
3. **Never resend** a move or a release after an uncertain drag (exit 3, a timeout, a MaaTouch warning). Inspect the screen and the log first.
4. **Stop and ask** when a rune, card or state is uncertain: the pi tool `ask_user` (saved frame + cell or `decision`) shows it in the pane and stores the user's answer; without a UI `phone/tools/ask_user.py` queues it for the review page. Never answer from chat. `--wait` only while the game waits safely; never during a move timer or a freeze. A label or model guess never authorizes input. The judge mode (off, first, after:N) comes from `phone/tools/judge-policy.json` for the device class of the device that gets the input (emulator and fake phone: first; phone: after:90); on the emulator pass `serial` (for example `emulator-5554`) to the pi tool or `--serial` to `ask_user.py`, else the question is treated as a phone question. `ASK_USER_JUDGE` overrides the policy only when it is set in the environment of the pi process itself, not in your bash shell; the form footer and the stderr line `Judge mode:` say which mode is in force. A PROVISIONAL judge answer (`ask_user.py --wait` exit 3) is a model guess, not the user's answer: act on it only where the pre-touch check accepts it (policy per device class; on a real phone only a plain `normal` rune whose colour the reader confirms), never report it as the user's answer, and ask the user to confirm it later (`ask_user` cell `confirm`). On a phone never run `pane_answer.py judge` or `judge.py ask --store` yourself (a stored `normal` answer counts at once, without the form and the 90 s). Never run `confirm` (`ask_user.py confirm`, `pane_answer.py confirm`) yourself, never call the review page `/confirm`, and never write `correct` for the user: only the user turns a judge answer into their answer. `drag.py` refuses (exit 1) any unknown or special rune without the user's answer for those pixels (`scripts/special_cells.py`); a hand-written board cannot bypass it.
5. **Freeze probe is PvE only.** Never in the arena or against other players. It plans only plain runes; an unknown or special rune, even an enhanced-looking one, needs the user's answer.
6. **Game hang:** if the game hangs or loses its HUD or controls (no response, an unchanged screen for about 60 s, a stuck loading screen) you may restart it without asking: `adb -s SERIAL shell am force-stop com.madhead.tos.zh`, then `monkey -p com.madhead.tos.zh 1`. Inside a battle confirm with two captures 30 s apart. Never restart to escape a lost battle or retry a move. Log every restart.
7. **One agent on the phone.** One controller per run folder and per device. Pin every ADB command to the verified `TOS_SERIAL`. Never unlock the lock screen; ask the user.
8. **Before every 確定/OK/confirmation** scan a fresh full screenshot with `screen.py IMAGE --json` and inspect the image; OCR never authorizes a tap.

Enforced by code: see PHASE4-w1-pH.md in `docs/instruction-audit/`. **Before a battle read [LESSONS.md](LESSONS.md)** (team text, selection prompt, survival loop, video, questions, hand-off line). **Before entry: the team profile** `teams/ID.json` (`$S/team_profile.py show ID`; no profile or `text_complete: false` = read the team text in full first and write the profile: recipe in LESSONS.md lesson 9).

## Index: task -> command -> read `--help`

| Task | Command (from the repo root; `S=.agents/skills/tos-phone-tour/scripts`) |
|---|---|
| Connect, capture, tap once, prepare and enter a battle | `$S/snap.sh`, `$S/step.sh`, `$S/prep.sh`, `$S/enter.sh` |
| Read a screen (stamina, counts, warnings) | `$S/screen.py`, `$S/ocr.py` |
| Helper list: read the helpers, select the approved one by card number (2860 Pandora) and confirm it; never presses 確定 | `$S/helper.py` |
| Layout of the game version (taps, board geometry, anchors); check, table, re-tour | `phone/tools/layout.py`; data in `layouts/CURRENT` -> `layouts/<version>/places.md` |
| Research a stage, write and validate a stage plan; the team profile (leader, team text, board rules, ignores, actives; pre-entry check of 戰鬥準備; `--team ID`) | `$S/stage_plan.py`, `$S/wave_id.py`, `$S/team_profile.py` |
| Play a verified wave of a plan (the stage-plan workflow; lessons of the live runs: [LESSONS.md](LESSONS.md)) | `$S/turn.py --plan PLAN` |
| One approved ordinary turn, shield settings; prints one `STATUS` line: read a picture only when it shows special, dialog, other, `?` in a field you need, or HP below the plan's stop level; arena (work order 90): `--arena --defender NAME`, the read step `status.py --capture --run DIR --defender NAME` after `wave_changed=yes\|unsure`, defender list `plans/arena/defenders.json` | `$S/spin.sh`, `$S/status.py` |
| Maximum combo of a recorded turn from its video, combo counter of a frame (offline) | `$S/combo_video.py`, `$S/combo.py` |
| Guarded drag, plan from a full PNG, calibration; 心動值 touch route and portrait taps after the release ([touch-route.md](../../../docs/game/touch-route.md), `drag.py --help` TAPS) | `$S/drag.py`, `$S/touch_budget.py` |
| Replay a recorded session offline (same / better / WORSE per turn), or play one battle on a fake phone with the normal commands (model comparison, no device); benchmark the solver on every recorded board (default combo policy: `spin.sh` and `turn.py` pass `--combo-policy=auto` unless you type a target, see `docs/game/combo-policy.md`) | `$S/replay_session.py SESSION [--tool spin or turn]`; `$S/fake_session.py start SESSION --battle N --state DIR` (operator brief: scripts/help/fake-operator-brief.md); `$S/solver_bench.py list or run or report`; arena defender icons (`turn.py` reads the skill icon, `docs/game/defender-icons.md`): `$S/defender_eval.py table or loo` |
| Enemy skills that show only after the move starts (PvE only) | `$S/freeze_live.py` |
| Read the 關卡資訊 of a stage before entry: every wave, enemy, bar (階段) and skill text, read-only, with a list of what needs the eye; dry mode on saved frames (recipe: Read the stage info) | `$S/stage_info.py` (`--help`), `$S/stage_reader.py` |
| Unknown rune, card or decision: pi tool `ask_user` in the pane (review page as fallback); saved rules; learning | `phone/tools/ask_user.py`, `phone/tools/known_states.py`, `phone/tools/learn.py` |
| Backpack and card operations | the `tos-backpack` skill |
| Card inventory, glossary, teams | the `tos-team-glossary` skill |

## Read the stage info

`stage_info.py` reads the 關卡資訊 of a stage on the phone (work order 92), faster and more exact than the wiki. It taps only inside the 關卡資訊 list of 戰鬥準備, never 確定, and stops on every other screen without a tap. Replay-proven only until the first supervised live run (see REPORT WO92).

1. Open the stage by hand up to 戰鬥準備 (tap the difficulty row; if the helper list, a refill offer or any dialog shows, deal with it first: the tool refuses those screens). Do not press 確定. The tab 關卡資訊 may be open or not.
2. Pin the serial. First run, supervised: watch every tap. `TOS_SERIAL=SERIAL .venv/Scripts/python $S/stage_info.py --out phone/screenshots/RUN/si --stage "NAME" [--wiki phone/screenshots/arena-task/relic9-wiki/es.json]`. Dry check on saved frames: `$S/stage_info.py --dry FRAME...` (prints the screen and the first input; no phone).
3. Read `STAGE-INFO.md` (table per wave, enemy, bar), then `NEEDS-LOOK.md`: open the crops listed there with the eye; do not trust a flagged line. A skill text is `confirmed_by_known` only when the phone OCR agrees with a known text (hand reading, glossary, wiki) above 0.85 and with the same numbers; otherwise the OCR text stays (`phone_ocr`, or `phone_ocr_differs_from_known` with both texts). Numbers come from two captures and must agree.
4. A stop (exit 3 unknown screen, 4 limit) saves `progress.json`: fix the screen by hand, then `--resume` with the same `--out`.
5. Still needs the eye: a rare glyph that the OCR drops (屬, 疊, 禦, 敵: the tool repairs 敵 and reports every repair in `fixes`), a bar or enemy flagged `icons`, a scroll that could not be measured, a portrait row that scrolls sideways (unproven on the phone), the battle itself (a skill that shows only after the move, [LESSONS](LESSONS.md) 12).

