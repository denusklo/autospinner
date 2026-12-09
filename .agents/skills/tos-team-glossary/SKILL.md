---
name: tos-team-glossary
description: Inspect an ordinary Tower of Saviors backpack, identify distinct owned copies, and build a card glossary and team candidates. Use for inventory scans, 隊伍, leader skills, or a low-damage demo team. Never change inventory or equip a team.
---

# Card inventory and team glossary

Procedures (whole-backpack scan, one copy at a time, identity, answers, export, glossary, teams) are in the tools' help: `S=.agents/skills/tos-team-glossary/scripts`, then `$S/scan_backpack.py --help` or `$S/inventory.py --help`. [inventory.csv](../../../phone/datasets/cards/inventory.csv) is a **dated snapshot**, not current ownership.

## Safety card

1. Read-only. Never change the sort or inventory; never enter selection, transfer, fusion or dismantle mode; never press 強化, 進化, 合成, 轉移, 分解, a favorite toggle or any confirmation on a detail page. Never equip a team. No command here equips a team or starts a battle.
2. One operator, a verified **USB** `TOS_SERIAL`, a new run directory, the game in front. Never unlock the phone; never fall back to a wireless device. After a timeout inspect again; never repeat an uncertain input.
3. `scan_backpack.py` does 3 and the BACK step itself and stops on any other screen. Its inputs are exactly: the long-press of one portrait, the scroll swipe inside the grid, BACK, and ONE recovery input: a tap on the X of the chat room 官方頻道 (position from the matched anchor; at most 1 per slot and 3 per run) when a BACK opened that chat room because a chat ticker banner covered the detail page. A banner is waited out with no input (up to 30 s). By hand: long-press **only** the chosen portrait for 900 ms; record the **one-based absolute slot**. If identical rows stop a unique alignment, stop. Never infer a slot or an identity from a portrait match. Prefer the full detail page for the card number.
4. Only the user's page answer confirms a name. Never let a wiki value resolve an unreadable portrait or a team change. `--fetch` contacts the wiki: only with network approval.
5. Exports are immutable and from one scan; never merge slots across dates. Keep full images, account identifiers and answers local.
6. Do not infer a card's effect from its name. A team recommendation is not approval to equip. Team screens: inspect only; never press replace, copy, delete, share or save.

## Index: task -> command -> read `--help`

| Task | Command |
|---|---|
| Scan the whole backpack in one command (trial, resume) | `$S/scan_backpack.py` |
| Capture, record, questions, answers, review, export | `$S/inventory.py` |
| Team screen and team candidates | `$S/teams.py` |
| Card glossary from an export | `$S/glossary.py` |
| Historical popups archive | `$S/archive_sample.py` |
