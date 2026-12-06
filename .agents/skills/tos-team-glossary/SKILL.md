---
name: tos-team-glossary
description: Inspect an ordinary Tower of Saviors backpack, identify distinct owned copies, and build a card glossary and team candidates. Use for inventory scans, 隊伍, leader skills, or a low-damage demo team. Never change inventory or equip a team.
---

# Card inventory and team glossary

Use [inventory.csv](../../../phone/datasets/cards/inventory.csv) for a **dated snapshot**, not a promise of current ownership. The shipped example has six agreed identities and one unanswered question. See the [card glossary](references/glossary.md) and [team reference](references/teams.md). A fresh full scan belongs to the authorized phone operator.

## Capture one copy at a time

1. Follow the [phone access rules](../tos-phone-tour/SKILL.md#connect-and-record) and the [backpack inspection rules](../tos-backpack/SKILL.md). Use one operator, a verified **USB** `TOS_SERIAL`, and a new run directory. Keep the phone awake with the game in front. Never unlock it. Never switch to a wireless device if USB verification stops.
2. Open the normal 召喚獸背包. Inspect the whole screen. Record the time, sort label, arrow direction, count, account, and absence of filters in a local note. Do not change sort or inventory during the pass. Do not enter selection, transfer, fusion, or dismantle mode.
3. Start at the top. Record the **one-based absolute slot**. Columns and visible rows start at zero. The slot is not the row number. Scroll with an overlapping row, and compare several portraits and their order. If identical rows prevent a unique alignment, stop. Never infer a slot from the nearest portrait match.
4. Save the fresh grid PNG. Inspect the portrait and its full-size center. Long-press **only that portrait**, in place, for 900 ms. Do not use a short tap. Save the resulting detail PNG. Do not open any control on the detail page. In particular, never press 強化, 進化, 合成, 轉移, 分解, a favorite toggle, or a confirmation.
5. Inspect the title and visible stats. Use `record` below on this pair. Use `--layout popup` for a backpack popup. Use `--layout detail` for a full card detail page. Record unreadable text as unknown. A popup has no card number. Do not read an HP value as a number for the card. Full details also support two verified attribute icons (光, 暗) and the three- or five-mark rarity patterns. Confirm them on the image. Other icon patterns remain unknown.
6. If the detail image or layout is invalid, `record` refuses it without saving a slot. Inspect the screen before obtaining the correct detail. On a name question (exit `2`), stop input. Give the user the generated `review/questions/*.md`, the detail image, and the OCR and portrait readings. Wait for the exact name. Do not use a wiki search, a fuzzy name, or the nearest portrait to answer for the user.
7. From an identified detail only, use Android BACK once. Save and inspect the resulting grid. Make sure the selection, pack count, sort arrow, and visible slot still agree. Capture a new grid for the next copy. If a capture or input times out, inspect again. Never repeat an uncertain input.

### Commands for the phone operator

From the repository root in Git Bash, set these variables. The `capture` subcommand is the only device command in the scripts. It pins ADB, checks USB, focus and display, and saves a new PNG without input. The operator controls navigation separately. Log each navigation with its before/after image.

```bash
PY=.venv/Scripts/python
S=.agents/skills/tos-team-glossary/scripts
RUN=phone/screenshots/cards-$(date +%Y%m%d-%H%M%S)
mkdir "$RUN"
# Set TOS_SERIAL to the authorized USB serial first. Example for slot 1 at the top:
"$PY" -B "$S/inventory.py" capture "$RUN/0001-grid.png"
# Inspect the fresh screen. Long-press the observed portrait, then capture its detail.
"$PY" -B "$S/inventory.py" capture "$RUN/0001-detail.png"
"$PY" -B "$S/inventory.py" record "$RUN" 1 0001-grid.png 0001-detail.png 0 0 --layout popup
"$PY" -B "$S/inventory.py" status "$RUN"
```

For a scrolled row, supply `--center-y Y` in **1080×2340** pixels. Never use a clipped portrait. Record the actual slot, not `1 + col + 5*row` on a scrolled screen. The matcher reads only the grid interior. OCR reads the detail, not the portrait. Their normalized names must agree. If the local model has no verified examples, the result is a question, not a new label.

### Answers, restart and export

Use a new UTF-8 note inside `RUN` for **one slot only**. Each nonblank line must have one unique `field=value` binding. Do not combine answers or repeat a field, even with the same value. Include these lines for a name question:

```text
slot=1
detail_sha256=exact hash printed by record
name=exact full name from the user
```

If the user answers `unknown`, keep the question open. The `review` command refuses that answer without changing the checkpoint. The glossary and team builder exclude unnamed cards, including `unknown` in an older export.

For unreadable fields or icon-only attributes, inspect the full detail. Add one `field=value` line per correction and, optionally, one `source=...` line. Supply each correction once with `--field`. Acceptable fields include `level`, `skill_level`, `card_id`, `attribute`, `race`, and `rarity`. Do not use wiki max level or minimum CD as a copy's current value. Use `review RUN SLOT note.txt --answer-name 'exact name'`. Add `--field 'rarity=5'` only if the evidence shows five marks. For metadata on an agreed identity, omit `--answer-name`.

`progress.json` stores a unique scan ID. Keep older checkpoints without an ID for reference and start a new scan. An identical pair for the same slot is safe to process again. A changed pair, changed count/sort, or duplicate cell stops the scan. Another slot cannot reuse a detail under a new filename or the same grid cell with a slightly different center. After an interruption, run `status`; inspect the physical phone and establish the same row and neighbors before continuing. Otherwise start a new snapshot. If a process died with `.inventory.lock` present, confirm that no operator is active before removing only that stale lock. Do not edit the journal or replace a capture.

```bash
"$PY" -B "$S/inventory.py" export "$RUN" "$RUN/export"
"$PY" -B "$S/teams.py" screen "$RUN/team-1-1.png"
"$PY" -B "$S/teams.py" candidate "$RUN/export/inventory.csv" demo
"$PY" -B "$S/teams.py" candidate "$RUN/export/inventory.csv" dragon
"$PY" -B "$S/glossary.py" "$RUN/export/inventory.csv" "$RUN/wiki-cache" "$RUN/glossary.md"
```

Export writes one CSV row per slot and content-addressed 116×116 crops. Paths to full captures are relative to `RUN`. `status` reports the next unresolved slot and missing metadata. A partial export is useful, but is not a complete account. Before publishing to `phone/datasets/cards/`, preserve the old CSV and crops as a separate snapshot. Do not merge slots across dates. An export is immutable, including the historical CSV without a scan ID. Only an identical export can use the same destination again. After a new slot or answer, export to a new directory. A matching directory name does not establish scan identity. Keep the full images, account identifiers, and answers local.

The glossary uses only its cache unless you add `--fetch`. Fetch only during an authorized **online wiki** pass. Glossary exit `2` means at least one slot or wiki field needs review. The output lists unresolved slots without candidate names. The team builder also returns `2` when it cannot propose five supported copies. Inspect unknowns and publish reviewed per-card facts to [glossary.md](references/glossary.md). Publish observed teams and separate candidate lists to [teams.md](references/teams.md). No command equips a team or starts a battle.

## Offline checks

`test_glossary.py -v` uses the saved `full-scan-20261201-031312`, `cards2-20261204-0316`, `cards-ocr-20261204-0302`, `drops-20261204-0128`, and `nav-1796035058-team.jpg` evidence. Use the repository Python with `-B`. `archive_sample.py NEW_PARENT NEW_OUTPUT` reproduces the historical example with the local verified portrait model. The program stops at the first question. It never imports executable navigation scripts from an archive.
