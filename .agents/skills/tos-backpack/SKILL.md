---
name: tos-backpack
description: Inspect the Tower of Saviors backpack and audit inventory duplicates. Use for backpack, inventory, duplicates, transfer, dismantle, fusion, 背包, or 分解 requests. Card operations require exact-card approval.
---

# Tower of Saviors backpack

Use the [phone tour connection and capture rules](../tos-phone-tour/SKILL.md#connect-and-record). Open 背包 from the bottom bar and confirm the title 召喚獸背包. Read souls, usage and capacity with `screen.py IMAGE --json`; follow the [required OCR checks](../tos-phone-tour/SKILL.md#required-ocr-checks). Read button labels on screen: 切換背包, 移至素材背包 and 分解封印卡 are different operations. Coordinates move; use the live screen.

## Audit duplicates without changing inventory

1. Start in the ordinary backpack, outside transfer or dismantle mode. Record the sort order.
2. Portrait matches only find candidates. Open each candidate from its own slot and compare the card number, or else the exact name, form, portrait and details.
3. Per copy record slot, level, skill level, team use, favorite and pin status, and screenshot references. Never toggle favorite or pin.
4. Overlap rows when scrolling and never count a slot twice. Report the inspected range and the minimum confirmed count. A partial scan is not a full audit.
5. Keep favorites, pinned cards, in-use copies and variants by default. A duplicate is not a recommendation to remove a card.

## Label portraits without selecting cards

If a card identity or state is uncertain, stop and ask: `phone/tools/ask_user.py RUN --card COL,ROW --slot SLOT` with the saved grid and detail. A name is not approval to keep or dismantle a card. Procedure: [feedback loop](../tos-phone-tour/references/feedback-loop.md).

1. Start from a fresh full grid with no selection. Columns and rows start at zero; slot numbers are one-based inventory slots, not visible rows. Skip clipped portraits; measure the real centre after a scroll.
2. Long-press **one** portrait for 900 ms. Never tap to select. Save the detail image. Stop if the screen or selection changes.
3. Read name, No. and Lv with OCR and compare with the image. A missing number is unknown; `MAX` alone is not a numeric level; a popup shows no card number.
4. Press Android BACK once and check that the selection is unchanged. Never transfer, dismantle or confirm in this pass. Capture a new grid before the next card.
5. Record pairs for `phone/tools/build_portrait_dataset.py --pairs` (columns in its `--help`). Only a visually verified name goes in `verified_name`. An unverified OCR name stays out of the gallery.

`phone/tools/match_portrait.py` gives only a candidate name, never identity, ownership or permission to select. Always verify on the detail screen.

## Select the correct operation

- **移至素材背包:** only material-type cards; ordinary duplicates are not eligible. Do not assume a transfer is reversible.
- **分解封印卡:** favorites are hidden, so an absent card does not prove the copy is missing. Taps toggle selection.
- **Fusion or sale:** controls and costs not verified. Do not substitute transfer or dismantling.

## Verify each selected copy

1. Get explicit approval for the **exact cards and operation** before transfer, fusion, sale or dismantling. Approval for one operation does not cover another.
2. Locate candidates with portrait crops, then long-press each for 900 ms and read the exact name on the detail screen (OCR reads, never authorizes). Record Lv, skill, CD and SLv. Stop if the name is uncertain. If 下載更新檔 opens, wait, then inspect again.
3. Close the detail with BACK. If the details do not separate the approved copy from a similar one, stop; never substitute.
4. Compare the selected count and portrait badges with the approved list. Inspect the displayed yield; do not extrapolate from earlier samples.
5. 分解 opens a confirmation dialog. **The rarity dialog shows only flagged portraits, not the whole selection.** If `分解內容包含稀有或有潛力的封印卡` appears, stop and ask the user; earlier approval does not clear it. Also stop for any unexpected warning, currency charge or different selection.
6. Before **every confirmation** scan the fresh full dialog with `screen.py IMAGE --json` and inspect the image: question, count, portraits, yields, button. An empty warning list is not proof of safety. OCR never authorizes a tap. After an approved action capture the receipt and read the new inventory count.

A full backpack can block battle entry. Cancel the entry. Do not buy space, transfer or dismantle to continue without separate approval.
