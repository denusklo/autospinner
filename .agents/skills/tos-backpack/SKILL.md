---
name: tos-backpack
description: Inspect the Tower of Saviors backpack and audit inventory duplicates. Use for backpack, inventory, duplicates, transfer, dismantle, fusion, 背包, or 分解 requests. Card operations require exact-card approval.
---

# Tower of Saviors backpack

Procedures (audit duplicates, label portraits, verify each selected copy) are in the tools' help: `S=.agents/skills/tos-phone-tour/scripts`, then `$S/screen.py --help`, `phone/tools/build_portrait_dataset.py --help`. Connection and capture rules: `$S/snap.sh --help`.

## Safety card

1. Inspect first. Start in the ordinary backpack, outside transfer or dismantle mode. Never toggle favorite or pin. A duplicate is not a recommendation to remove a card; keep favorites, pinned cards, in-use copies and variants by default.
2. Identity comes from the detail screen (card number, else exact name, form, details), never from a portrait match or OCR alone. Long-press **one** portrait for 900 ms; never short-tap. If identity or state is uncertain, stop and ask: `phone/tools/ask_user.py RUN --card COL,ROW --slot SLOT`. A name is not approval to keep or dismantle.
3. Get explicit approval for the **exact cards and operation** (transfer, sale, fusion, dismantle). Approval for one operation does not cover another. Never substitute a similar copy. Fusion and sale controls are not verified: do not substitute transfer or dismantling. Card growth (強化合成) runs only through `growth.py` from a plan file the user approved; it never taps 確定, the user does.
4. If `分解內容包含稀有或有潛力的封印卡` appears, stop and ask the user, even after earlier approval. Also stop for any unexpected warning, currency charge or different selection. The rarity dialog shows only flagged portraits, not the whole selection.
5. Before **every confirmation** scan the fresh full dialog with `screen.py IMAGE --json` and inspect the image (count, portraits, yields, button); an empty warning list is not proof of safety. OCR never authorizes a tap. After an approved action read the receipt and the new inventory count.
6. A full backpack can block battle entry: cancel. Do not buy space, transfer or dismantle to continue without separate approval.

## Index: task -> command -> read `--help`

| Task | Command |
|---|---|
| Read souls, usage, counts, warnings | `$S/screen.py` |
| Record a verified portrait pair | `phone/tools/build_portrait_dataset.py` |
| Candidate name for a portrait (never identity) | `phone/tools/match_portrait.py` |
| Ask the user about a card | `phone/tools/ask_user.py` |
| Read a 強化合成 material screen from a saved frame (no taps) | `.agents/skills/tos-backpack/scripts/growth_read.py FRAME [--json]` |
| Plan the least-waste material selection without reserved materials (the user presses the final 確定) | `.agents/skills/tos-backpack/scripts/growth_plan.py READ.json` |
| Drive 強化合成 from an approved plan file up to the 確定 button and stop (the user presses it); `--dry` only reads; `--wrap` makes the plan file | `.agents/skills/tos-backpack/scripts/growth.py APPROVED.json RUN [--dry]` |
| Information list: low-rarity cards of a scan that look safe / keep / unknown (wiki, team tags; no phone, no approval) | `.agents/skills/tos-backpack/scripts/dismantle_candidates.py --cache DIR --out MD` |
