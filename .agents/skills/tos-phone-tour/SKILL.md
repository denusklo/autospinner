---
name: tos-phone-tour
description: Guide a Tower of Saviors player through the Traditional Chinese Android game over Wi-Fi ADB. Use for city tours, main and side stories, 以諾時代, events, stage research, and authorized battles.
---

# Tower of Saviors phone tour

Git keeps the [stage records](references/stages.md), [arena rules](references/arena.md) and [verified labels](../../../phone/datasets/labelled/). Full captures, review notes and model files stay local. Start each session from the references, not the previous chat.

## Connect and record

1. Connect only to the identified phone (`adb devices -l`, `adb mdns services`). If its identity is unclear, ask. Do not scan the network.
2. Set `TOS_SERIAL` to the verified serial and pin every ADB command with `adb -s "$TOS_SERIAL"`. Direct Node commands also need `ANDROID_SERIAL`. The scripts check wake state and foreground (`snap.sh`). Never unlock the secure lock screen; ask the user.
3. Use a new run folder under `phone/screenshots/`, a unique number per action, and keep captures local.
4. Inspect a fresh screenshot before each action. Read the Chinese title and visible control. Do not reuse coordinates from another run.
5. Tap one visible control. Log time, observation, intent, coordinates and result, and inspect before the next action. After a timeout, inspect the screen and log first: the tap may have succeeded. Do not repeat it.

### Required OCR checks

- Use the repository `.venv` Python with [screen.py](scripts/screen.py) for stamina, timer, Magic Stones, coins, tickets, backpack usage, souls and selection counts. `null` means unknown, not zero. Neither `screen.py IMAGE --json` nor `--live` sends input.
- **Before every 確定, OK or other confirmation**, scan a fresh full screenshot, then inspect the image even if `warnings` is `[]`. Compare the visible action, target, count and cost with the user's approval. On a warning, mismatch or unreadable value, stop and inspect. If the screen changes, scan again.
- OCR never authorizes a tap. `step.sh RUN_DIR N X Y LABEL` is only for an independently approved action; `--scan-warnings` runs after the tap and does not replace the scan above. After a tap or capture error, inspect the phone.
- Read each card name on its detail screen (`card_name` or [cropped OCR](references/places.md#read-screen-text)). `ocr.py --expect` helps read a name; it is never a tap gate. A portrait or partial name is not identity.

## Navigate

Use the [city map, event tabs and story routes](references/places.md). Always inspect; never start an unapproved fight.

- **主線故事 / 副線 / 以諾時代 / 活動:** distinguish free 劇情 from 戰鬥; match cost to approval before battle; do not assume main-story costs apply to other routes.
- **商店 / 召喚 / 隊伍:** inspect only. Each purchase, summon (even with a ticket) and team change needs explicit approval.
- **≡ menu:** inspect labels and close with ≡. Do not change settings or claim rewards.
- 時光旅塔 can claim rewards on entry. The PV icon leaves the game.

Inventory and duplicates: [backpack skill](../tos-backpack/SKILL.md).

## Research a stage

1. Match the live chapter, episode and difficulty to the [Traditional Chinese wiki](https://tos.fandom.com/zh/wiki/神魔之塔_繁中維基). A card label is not always the chapter title (倨傲貫穿 links to 第一間章 眾生傲慢).
2. Use `api.php?action=parse&page=TITLE&prop=wikitext&format=json` (URL-encode the title as UTF-8; plain page HTML returned HTTP 403). In `{{關卡數據|...|es=N,M}}` read the enemy skill IDs per wave (`stage=`); `{{雙血}}` means two boss bars.
3. Request `敵人技能/N` with `prop=text` and read 維基通稱 and 技能描述. Report cost, waves and skills. If sources disagree, stop and report.

**Game hang (user rule, 2026-12-07):** if the game hangs or loses its HUD or controls (no response to a normal tap, an unchanged screen for about 60 s, a stuck loading screen), you may close and restart it without asking: `adb -s SERIAL shell am force-stop com.madhead.tos.zh`, then `adb -s SERIAL shell monkey -p com.madhead.tos.zh 1`. Pass login and free notices, then check where the game resumed. In a battle, confirm the hang with two captures 30 s apart and record whether the battle resumed. Never restart to escape a lost battle or retry a move. Log each restart with its reason.

## Battle and approval

Before entry, find or write a [stage plan](plans/SCHEMA.md), validate it, and compare cost, team, helper and wave rules with the live preview and the approval. A plan never authorizes a skill or a new entry. Play a verified wave with [`turn.py --plan`](references/battle.md#play-a-stage-plan); the agent handles stops, not each ordinary turn.

Use the [battle playbook](references/battle.md) for helper, shield settings and guarded drags, and inspect the preview before spending stamina. Enemy skills that only show after the move starts (185/204, 285, 703) use the PvE-only [freeze probe](references/battle.md#freeze-probe) and its [demo mode](references/battle.md#demo-mode). **Never use it in the arena.**

`spin.sh` (one approved drag) and `turn.py` (a verified wave) use the guarded Python executor. Keep `TOS_DRAG_PROFILE=conservative` unless the commander authorizes [calibration](references/battle.md#touch-profiles-and-calibration). Never repeat a move to recover a screenshot or an uncertain result.

**Agent brief:** if a rune, portrait or state is uncertain, stop moving and ask with `phone/tools/ask_user.py` on the saved frame. The user answers on the review page, not in chat; follow the [review procedure](references/feedback-loop.md). Use `--wait` only while the game waits safely (a menu, a result screen, between waves with no timer), never during a move timer or freeze. On exit 2 report that the user has not answered and stop. A label never authorizes input.

- A user stamina limit ("battles until stamina about N"): record the stages and limit, compare the next cost before each entry, and stop if the limit is unclear or would be crossed. Without a budget, get approval per fight. A stamina budget does not authorize refills.
- Magic Stones, purchases, summons and team changes always need explicit approval. Close paid offers with **X only**.
