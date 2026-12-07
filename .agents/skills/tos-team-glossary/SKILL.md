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
5. Prefer a full detail page (`--layout detail`). The card number is in the footer. It must be one centered, positive number of up to six digits. A popup (`--layout popup`) has no number. Do not substitute HP, level, or a portrait label.
6. Save the pair with `record`. A valid pair returns exit `0`, including a `pending` slot. Continue to the next copy. If the frame or layout is invalid, `record` refuses the pair. Inspect the screen before any further input.
7. From a recognized detail screen, use Android BACK once. Save and inspect the resulting grid. Make sure the selection, pack count, sort arrow, and visible slot still agree. Capture a new grid for the next copy. If a capture or input times out, inspect again. Never repeat an uncertain input.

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
"$PY" -B "$S/inventory.py" record "$RUN" 1 0001-grid.png 0001-detail.png 0 0 --layout detail
"$PY" -B "$S/inventory.py" status "$RUN"
```

For a scrolled row, supply `--center-y Y` in **1080×2340** pixels. Never use a clipped portrait. Record the actual slot, not `1 + col + 5*row` on a scrolled screen.

### Identify by card number

`record` reads `phone/datasets/cards/wiki-by-number/NUMBER.json` first. On an authorized online pass, add `--fetch` to `record`. On a cache miss, it requests the numbered 圖鑑 template from the Chinese Fandom wiki, not the OCR name. It caches an entry only if the card table contains the requested number. Without `--fetch`, the scan never contacts the wiki. A cold offline cache cannot identify new numbers.

The OCR title must match the wiki name after normalization, with at most one edit per four wiki characters and two edits total. Digits and form symbols must stay the same. The detail attribute and race must both match. The scanner recognizes the five archived attribute badges. On agreement it uses the wiki name, attribute, race, and rarity. It keeps the observed copy stats. `--portrait` adds a reading from the grid for comparison only.

An unreadable number, an unavailable wiki entry, or missing or conflicting identity evidence leaves the name blank. Continue the scan. The `questions` command retries the local cache before it posts a question. For an authorized online batch, use `questions "$RUN" --fetch` to fetch missing entries first. You can also repeat `record` on the identical pair before publication. Use `--fetch` only with network approval. An identical replay also supports the old slot 1 checkpoint. Do not replace either image.

### Answers, restart and export

At a break or at the end of the scan, publish the pending slots as one review batch. If the scan stops early, use the same commands after restart:

```bash
"$PY" -B "$S/inventory.py" questions "$RUN"
# The user opens the pending cards at http://127.0.0.1:8765 and saves each exact name.
"$PY" -B "$S/inventory.py" answers "$RUN"
"$PY" -B "$S/inventory.py" status "$RUN"
```

`questions` uses `ask_user.py` and the main `phone/datasets/review` queue. Repeating the command does not add another question for a saved slot. `answers` imports only a user label for that slot and its saved images. An unanswered slot or `unknown` stays pending. A name answer does not confirm the number unless the cached wiki name agrees. Otherwise the journal keeps the OCR number as evidence, and the export leaves `card_id` blank. See `status.pending` for the reason and `status.questions` for the review links.

After a user revises a saved name on the **Answered** page, use `answers RUN` again before export. A newer name replaces the earlier name for the same slot and images. A newer `unknown` removes the name and returns the slot to pending. On correction or reconfirmation, `answers` retries the saved OCR number against the local cache. A slot-bound number correction takes precedence over OCR. Neither number is confirmed unless the cached name matches the page name after normalization. For each unnoted trait, `answers` restores the original reading only if it matches the cached trait. Export to a new directory. Earlier exports do not change.

For an older run with questions in `RUN/review`, use `questions RUN` before you open the existing link. This registers the original item in the main queue. Names come from the page, not notes. If the user enters `unknown`, `answers RUN` leaves the slot pending.

A page answer confirms the name only. For an identified number, the observed race and attribute must each match the wiki record. If the rarity reading is blank, the scanner uses the cached rarity for the confirmed ID and name. A slot-bound rarity note takes precedence. A disputed race or attribute stays blank in the CSV. Without a matching wiki record, unconfirmed fields stay blank. `status.metadata_review` lists the fields by slot. A metadata note can resolve them separately. A new name import keeps a field confirmed by a note for the same slot and detail.

Before export, the scanner compares imported page names and save times with the current queue. If they differ, export stops before it writes files. For an older page import without a metadata check, save the name on the page again before you use `answers RUN`.

Use `review` only to correct metadata for an identified card. Inspect the saved detail first. Write a UTF-8 note inside `RUN` for one slot. Include the slot, the exact detail hash, and one line per correction. For example, if the detail shows five marks:

```text
slot=1
detail_sha256=exact hash printed by record
rarity=5
```

Use `review RUN 1 note.txt --field 'rarity=5'`. Do not include a name or repeat a field. You can add one `source=...` line. Do not use the wiki maximum level or minimum CD as the current value for a copy.

If the slot is `agreed`, any `card_id` note returns it to `pending`. The note stays with the slot, but the previous wiki entry no longer identifies the copy. Use `questions RUN`, inspect the saved evidence, and enter the name on the page. Then use `answers RUN`.

If you add a `card_id` note after a page answer, `review` compares the number with the local cache before it saves the checkpoint. The cached name must match the imported name. Without a match, the CSV leaves the ID blank. The note stays in the journal. An unconfirmed race or attribute stays blank unless its original reading matches the cached trait. A separate page save is not necessary. If export reports an unchecked number note from an older checkpoint, apply the number correction again.

**If the noted number has no cached entry:** `cache-number RUN SLOT` reads only the local cache. With separate network approval, add `--fetch`. This command requests only the number in the latest slot-bound number note. It does not change the page answer or the checkpoint. For an answered slot with a number-only note, use these commands:

```bash
# Authorized online pass only. Here 1 is the slot, not the card number.
"$PY" -B "$S/inventory.py" cache-number "$RUN" 1 --fetch
# Offline again. Use the saved note for this slot. Export to a new directory.
"$PY" -B "$S/inventory.py" review "$RUN" 1 number.txt --field 'card_id=2704'
"$PY" -B "$S/inventory.py" export "$RUN" "$RUN/export-after-number"
```

`progress.json` stores a unique scan ID. Keep older checkpoints without an ID for reference and start a new scan. An identical pair for the same slot is safe to process again. A changed pair, changed count/sort, or duplicate cell stops the scan. Another slot cannot reuse a detail under a new filename or the same grid cell with a slightly different center. After an interruption, run `status`; inspect the physical phone and establish the same row and neighbors before continuing. Otherwise start a new snapshot. If a process died with `.inventory.lock` present, confirm that no operator is active before removing only that stale lock. Do not edit the journal or replace a capture.

```bash
"$PY" -B "$S/inventory.py" export "$RUN" "$RUN/export"
"$PY" -B "$S/teams.py" screen "$RUN/team-1-1.png"
"$PY" -B "$S/teams.py" candidate "$RUN/export/inventory.csv" demo
"$PY" -B "$S/teams.py" candidate "$RUN/export/inventory.csv" dragon
"$PY" -B "$S/glossary.py" "$RUN/export/inventory.csv" "$RUN/wiki-cache" "$RUN/glossary.md"
```

Export writes one CSV row per slot and content-addressed 116×116 crops. Paths to full captures are relative to `RUN`. `status.next_unscanned` is the next missing capture. `next_unresolved` also includes pending names. Neither field establishes the physical grid position. A partial export is useful, but is not a complete account. Before publishing to `phone/datasets/cards/`, preserve the old CSV and crops as a separate snapshot. Do not merge slots across dates. An export is immutable, including the historical CSV without a scan ID. Only an identical export can use the same destination again. After a new slot or answer, export to a new directory. A matching directory name does not establish scan identity. Keep the full images, account identifiers, and answers local.

The glossary uses only its cache unless you add `--fetch`. Fetch only during an authorized **online wiki** pass. Glossary exit `2` means at least one slot or wiki field needs review. The output lists unresolved slots without candidate names. The team builder also returns `2` when it cannot propose five supported copies. Inspect unknowns and publish reviewed per-card facts to [glossary.md](references/glossary.md). Publish observed teams and separate candidate lists to [teams.md](references/teams.md). No command equips a team or starts a battle.

## Offline checks

From the repository root, use `"$PY" -B -m unittest discover -s "$S" -p 'test_*.py' -v`. The tests use saved frames, private queues, and temporary wiki caches. Slot 1 uses the original No. 2704 grid and detail, plus a test wiki response. No. 2372 uses archived wiki text. `archive_sample.py NEW_PARENT NEW_OUTPUT` records seven historical popups. All lack numbers. The original published example is unchanged.
