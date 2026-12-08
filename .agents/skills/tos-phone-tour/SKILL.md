---
name: tos-phone-tour
description: Guide a Tower of Saviors player through the Traditional Chinese Android game over Wi-Fi ADB. Use for city tours, main and side stories, 以諾時代, events, stage research, and authorized battles.
---

# Tower of Saviors phone tour

Git keeps the [verified labels](../../../phone/datasets/labelled/) and [stage plans](plans/SCHEMA.md). Full captures and model files stay local. Start each session from these files, not the previous chat.

## Safety card

1. **Approvals.** Stamina budgets, Magic Stones, purchases, summons and team changes need explicit user approval. A stamina budget never covers refills. Close paid offers with **X only**. For card transfer, sale, fusion or dismantling approve the exact cards and the exact operation ([backpack skill](../tos-backpack/SKILL.md)).
2. **Never withdraw** from an arena battle, even if a tool stops. Stop input and report.
3. **Never resend** a move or a release after an uncertain drag (exit 3, a timeout, a MaaTouch warning). Inspect the screen and the log first.
4. **Stop and ask** when a rune, card or state is uncertain: `phone/tools/ask_user.py` on the saved frame; the user answers on the review page, not in chat. `--wait` only while the game waits safely; never during a move timer or a freeze. A label or model guess never authorizes input. `drag.py` refuses (exit 1) any unknown or special rune without the user's answer for those pixels (`scripts/special_cells.py`); a hand-written board cannot bypass it.
5. **Freeze probe is PvE only.** Never in the arena or against other players.
6. **Game hang:** if the game hangs or loses its HUD or controls (no response, an unchanged screen for about 60 s, a stuck loading screen) you may restart it without asking: `adb -s SERIAL shell am force-stop com.madhead.tos.zh`, then `monkey -p com.madhead.tos.zh 1`. Inside a battle confirm with two captures 30 s apart. Never restart to escape a lost battle or retry a move. Log every restart.
7. **One agent on the phone.** One controller per run folder and per device. Pin every ADB command to the verified `TOS_SERIAL`. Never unlock the lock screen; ask the user.
8. **Before every 確定/OK/confirmation** scan a fresh full screenshot with `screen.py IMAGE --json` and inspect the image; OCR never authorizes a tap.

Enforced by code: see PHASE4-w1-pH.md in `docs/instruction-audit/`.

## Connect and record

1. Connect only to the identified phone (`adb devices -l`, `adb mdns services`); if unclear, ask. Do not scan the network. Direct Node commands also need `ANDROID_SERIAL`.
2. Use a new run folder under `phone/screenshots/` and a unique number per action. Keep captures local.
3. Inspect a fresh screenshot before each action; do not reuse coordinates from another run. Tap one visible control, log time, observation, intent, coordinates and result, and inspect before the next. After a timeout inspect first: the tap may have succeeded.

### Required OCR checks

- Use the repo `.venv` Python with [screen.py](scripts/screen.py) for stamina, timer, stones, coins, tickets, backpack usage, souls and selection counts. `null` means unknown, not zero. Neither `--json` nor `--live` sends input.
- Inspect the image even if `warnings` is `[]`; compare action, target, count and cost with the approval; scan again if the screen changes. `step.sh --scan-warnings` runs after the tap and does not replace the pre-confirm scan.
- Read card names on the detail screen. `ocr.py --expect` helps read a name; it is never a tap gate. A portrait or partial name is not identity.

## Navigate

Places and taps: [layouts/CURRENT](layouts/CURRENT) names the layout version; the data is in `layouts/VERSION/places.json` (name, tap, what opens, exit, risk). Coordinates are only where they were seen: read the label on a fresh screenshot first. Inspect; never start an unapproved fight.

- Distinguish free 劇情 from 戰鬥 and match the cost to the approval before battle. Do not assume main-story costs apply to 副線, 以諾時代 or events.
- 商店, 召喚, 隊伍, ≡ menu: inspect only. Do not change settings or claim rewards.
- Stamina recovers one point per eight minutes (2026-12-04). Arena tickets reset at noon.

## Research a stage

1. Match the live chapter, episode and difficulty to the [Traditional Chinese wiki](https://tos.fandom.com/zh/wiki/神魔之塔_繁中維基). A card label is not always the chapter title.
2. Use `api.php?action=parse&page=TITLE&prop=wikitext&format=json` (URL-encode UTF-8; plain HTML returned 403). In `{{關卡數據|...|es=N,M}}` read enemy skill IDs per wave; `{{雙血}}` means two boss bars. Read `敵人技能/N` with `prop=text`. Report cost, waves and skills; if sources disagree, stop and report.

## Battle

Before entry find or write a [stage plan](plans/SCHEMA.md), validate it, and compare cost, team, helper and wave rules with the live preview and the approval. A plan never authorizes a skill or a new entry. Use the [battle playbook](references/battle.md) (shield settings, guarded drags, `turn.py --plan`, freeze probe, arena, rune states). Keep `TOS_DRAG_PROFILE=conservative` unless the commander authorizes calibration.
