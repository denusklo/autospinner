---
name: tos-phone-tour
description: Guide a Tower of Saviors player through the Traditional Chinese Android game over Wi-Fi ADB. Use for city tours, main and side stories, 以諾時代, events, stage research, and authorized battles.
---

# Tower of Saviors phone tour

Git preserves the [stage records](references/stages.md), [arena rules](references/arena.md), and [verified labels and small crops](../../../phone/datasets/labelled/) after commit. Full captures, review notes, and model files stay local. Evidence links to these files can be local-only. An agent session is not an archive. Start each new session from the references, not the previous chat.

## Connect and record

1. Use `adb devices -l` and `adb mdns services`. Connect only to the identified phone. If its identity is unclear, ask. Do not scan the network.
2. Set `TOS_SERIAL` to the verified serial. Pin each ADB command with `adb -s "$TOS_SERIAL"`. For direct Node commands, also set `export ANDROID_SERIAL="$TOS_SERIAL"`.
3. Before **every action batch**, use `adb -s "$TOS_SERIAL" shell dumpsys power`. Continue only with `mWakefulness=Awake` and `com.madhead.tos.zh` in the foreground. Never unlock the secure lock screen. Ask the user to unlock it.
4. Create a new local run folder under `phone/screenshots/`. Give each action a unique sequence number. Capture the full screen with `adb -s "$TOS_SERIAL" exec-out screencap -p` and a binary-safe redirect. Keep the captures and logs local by default.
5. Inspect a fresh screenshot. Identify the Chinese title and visible control. Scale preview coordinates to the original screen size. Do not reuse coordinates from another run without a fresh inspection.
6. Tap one visible control. Record the time, observation, intended action, coordinates, and actual result. Inspect the result before the next action. After a timeout, inspect the screen and log first. The tap can succeed before the timeout.

### Required OCR checks

- Use the repository `.venv` Python with [screen.py](scripts/screen.py). Use OCR for stamina, its timer, Magic Stones, coins, arena tickets, backpack usage, souls, and selection counts. Save the reading from `screen.py IMAGE --json` with the full image. `null` means unknown, not zero.
- **Before every 確定, OK, or other confirmation**, scan a fresh full screenshot with `screen.py IMAGE --json`. During approved phone use, `screen.py --live --run-dir RUN_DIR --json` saves a fresh PNG and its readings. Neither mode sends input.
- Inspect the image even if `warnings` is `[]`. Compare the visible action, target, count, and cost with the user's approval. If there is a warning, a mismatch, or an unreadable value, stop and inspect the image. Do not tap while a discrepancy remains. If the screen changes, repeat the scan and visual check.
- OCR never authorizes or triggers a tap. Use `step.sh RUN_DIR N X Y LABEL` only for an independently approved action. The optional `--scan-warnings` prints warnings **after** that tap. It does not replace the pre-confirm scan. If a tap or capture gives an error, inspect the phone. Do not repeat the tap.
- Read each card name on its detail screen. For names, use `card_name` or [cropped OCR](references/places.md#read-screen-text). `ocr.py --expect` helps read a name. It is never a tap gate. A portrait or partial name cannot establish identity.

## Navigate

Use the [city map, event tabs, and story routes](references/places.md). The Back control can return to the city.

- **主線故事:** Open 新故事. Distinguish free 劇情 from 戰鬥. Match the cost to the approval before battle.
- **副線:** Use the 副線 control in 新故事. Inspect the stage and cost before entry.
- **以諾時代:** Use the 以諾時代 control in 新故事. Do not assume main-story costs apply.
- **活動:** Open the applicable tab. Inspect the event and cost. Do not start an unapproved fight.
- **City places:** Use the map for exits and risks. 時光旅塔 can claim rewards on entry. The PV icon leaves the game.
- **商店:** Inspect the shop only. Each purchase requires explicit approval.
- **召喚:** Inspect the banner only. Each summon requires explicit approval, even with a ticket.
- **隊伍:** Inspect the current team. Each team change requires explicit approval.
- **≡ menu:** Inspect the labels. Close with ≡. Do not change settings or claim rewards during an inspection.

For inventory and duplicate checks, use the [backpack skill](../tos-backpack/SKILL.md).

## Research a stage

1. Match the live chapter, episode, and difficulty to the [Traditional Chinese wiki](https://tos.fandom.com/zh/wiki/神魔之塔_繁中維基). The card label is not necessarily the chapter title. For example, 倨傲貫穿 links to 第一間章 眾生傲慢.
2. Request `https://tos.fandom.com/zh/api.php?action=parse&page=<chapter title>&prop=wikitext&format=json`. URL-encode the title as UTF-8. Plain page HTML returned HTTP 403.
3. In `{{關卡數據|...|es=N,M}}`, read the enemy skill IDs for each wave. `stage=` identifies a wave. `{{雙血}}` identifies two boss HP bars.
4. Request `敵人技能/<N>` with `prop=text`. Read 維基通稱 and 技能描述 for each ID. Report the verified cost, waves, and skills. If the sources disagree, stop and report the difference.

**Game hang or odd behaviour (user rule, 2026-12-07):** If the game hangs, loses its HUD or controls, or behaves oddly (no response to a normal tap, a screen that does not change for about 60 s, a stuck loading screen), you may close and restart it without asking: `adb -s SERIAL shell am force-stop com.madhead.tos.zh`, then `adb -s SERIAL shell monkey -p com.madhead.tos.zh 1`. Pass login and free notices, then capture and check where the game resumed. Inside a battle, first confirm the hang with two captures 30 s apart; after the restart, record whether the battle resumed. Never restart to escape a lost battle or to retry a move. Log every restart with the reason.

## Battle and approval

Before entry, find or write a [stage plan](plans/SCHEMA.md). Validate it and compare its cost, team, helper, and wave rules with the live preview and the user's approval. In battle, use [`turn.py --plan` on a verified wave](references/battle.md#play-a-stage-plan). The agent handles stops, not each ordinary turn. A plan never authorizes a skill or a new entry.

Use the [battle playbook](references/battle.md) for helper selection, shield settings, and guarded drags. Inspect the stage preview before spending stamina. For enemy skills that show only after the move starts (weathering 185/204, 問號珠 285, 光球 703), use the PvE-only [freeze probe](references/battle.md#freeze-probe). Add `--demo` to prove 204 or 703 repeatedly without killing the enemy (see [demo mode](references/battle.md#demo-mode)). Never use it in the arena.

Use `spin.sh` for one approved ordinary drag or `turn.py` for a verified wave. Both use the guarded Python executor, not Node live input. Keep `TOS_DRAG_PROFILE=conservative` unless the commander authorizes [profile calibration](references/battle.md#touch-profiles-and-calibration). Use `drag.py --route-timing PLAN` offline to compare scheduled delays. `spin.sh` waits at least 800 ms from receipt of the reference before the final capture. A changed board blocks DOWN. A MaaTouch warning invalidates the drag, even if the board changes. A follow-up screenshot error does not cancel a confirmed drag. Never repeat a move to recover a screenshot or an uncertain result.

**Agent brief:** If a rune, portrait, or new state is uncertain, stop moving and ask the user. Use `phone/tools/ask_user.py` on the saved frame. Send the review-page link for that item. The user answers on the page, not in chat. For a decision rather than a label, use `--question` with one location. When the game waits safely (a menu, a result screen, between waves with no timer), add `--wait [--timeout SEC]`: the tool then waits for the user's answer on the page and prints it as JSON (exit 0); on exit 2 (timeout) report that the user has not answered and stop; exit 1 is an error. `ask_user.py wait QUESTION` waits for an existing question. Never wait during a running move timer or a freeze. Only the user's own answer counts, never an automatic label. Follow the [review procedure](references/feedback-loop.md). A label does not authorize input.

- Accept a user limit such as “battles until stamina ≈ N.” Record the authorized stages and limit. Compare the next cost with the remaining budget before each entry. Stop if the limit is unclear or the next entry would cross it.
- Without a budget, obtain approval for the specific fight. A stamina budget does not authorize refills or other spending.
- Magic Stones, purchases, summons, and team changes always require explicit approval. Close paid offers with **X only**.
