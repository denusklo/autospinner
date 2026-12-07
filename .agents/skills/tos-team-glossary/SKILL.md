---
name: tos-team-glossary
description: Inspect an ordinary Tower of Saviors backpack, identify distinct owned copies, and build a card glossary and team candidates. Use for inventory scans, 隊伍, leader skills, or a low-damage demo team. Never change inventory or equip a team.
---

# Card inventory and team glossary

[inventory.csv](../../../phone/datasets/cards/inventory.csv) is a **dated snapshot**, not current ownership. A fresh full scan belongs to the authorized phone operator. Command details: `scripts/inventory.py --help`, `teams.py`, `glossary.py` and `test_*.py`.

## Capture one copy at a time

1. Follow the [phone access rules](../tos-phone-tour/SKILL.md#connect-and-record) and the [backpack inspection rules](../tos-backpack/SKILL.md). One operator, a verified **USB** `TOS_SERIAL`, a new run directory, the game in front. Never unlock the phone; never fall back to a wireless device.
2. Open the normal 召喚獸背包. Record time, sort label, arrow direction, count, account and absence of filters. Do not change the sort or inventory, and never enter selection, transfer, fusion or dismantle mode.
3. Start at the top and record the **one-based absolute slot** (not the row number). Scroll with an overlapping row and compare several portraits. If identical rows prevent a unique alignment, stop. Never infer a slot from the nearest portrait match.
4. Save the fresh grid. Long-press **only that portrait**, in place, for 900 ms (never a short tap) and save the detail image. Do not touch any control on the detail page: never 強化, 進化, 合成, 轉移, 分解, a favorite toggle or a confirmation.
5. Prefer the full detail page (`--layout detail`): the card number is in the footer. A popup (`--layout popup`) has no number. Never substitute HP, level or a portrait label for the number.
6. Save the pair with `inventory.py record`. If it refuses the pair, inspect the screen before any further input.
7. Use Android BACK once, inspect the grid, check selection, count, sort and slot agree, and capture a new grid for the next copy. After a timeout, inspect again; never repeat an uncertain input.

`inventory.py capture` is the only device command in the scripts. It pins ADB, checks USB, focus and display, and sends no input. The operator navigates and logs each step with its before and after image. For a scrolled row supply `--center-y` in 1080x2340 pixels; never use a clipped portrait.

### Identity, answers, export

- A card is identified by its number through the wiki cache; the OCR name is only checked against it. `--fetch` contacts the wiki: use it only with network approval on an authorized online pass. Never let a wiki value resolve an unreadable portrait or a team change.
- A blank name is fine. Publish pending slots as one review batch with `questions RUN`; the user saves each exact name on the page at `http://127.0.0.1:8765`, then `answers RUN` imports it. A page answer confirms the name only. Disputed race, attribute or rarity stays blank in the CSV; use `review` only to correct metadata of an identified card from the saved detail, never the wiki maximum level or CD.
- Exports are immutable: export to a new directory after each new slot or answer, never merge slots across dates, and preserve the old CSV and crops before publishing to `phone/datasets/cards/`. A partial export is not a complete account. Keep full images, account identifiers and answers local.
- After an interruption run `status`, inspect the physical phone and re-establish the same row and neighbors, or start a new snapshot. A stale `.inventory.lock` may be removed only after confirming no operator is active. Never edit the journal or replace a capture.
- The team builder and glossary exit `2` when something needs review. No command equips a team or starts a battle.

## Glossary and teams

- Do not infer a card's effect from its name. When source and image disagree, keep them separate. A missing team-skill section means unknown; a variant, a redirect to another name or a conflicting number needs review. Never apply another form's skills.
- Team screens: open 隊伍 only for an approved inspection; never press replace, copy, delete, share or save. `teams.py screen` reads numbers only; bind names to a verified card detail or mark them unknown and ask. A helper is not an inventory slot. An old screenshot is never the current team.
- Candidates (`teams.py candidate`) are a relative comparison within one snapshot, not proof of low damage or enough defense. Use one snapshot only, exclude unresolved names, materials and helpers, and never substitute a similar name (蒼璧 is not 蒼壁). A recommendation is not approval to equip.

## Offline checks

`"$PY" -B -m unittest discover -s .agents/skills/tos-team-glossary/scripts -p 'test_*.py' -v`. The tests use saved frames, private queues and temporary wiki caches.
