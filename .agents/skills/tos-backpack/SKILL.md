---
name: tos-backpack
description: Inspect the Tower of Saviors backpack and audit inventory duplicates. Use for backpack, inventory, duplicates, transfer, dismantle, fusion, 背包, or 分解 requests. Card operations require exact-card approval.
---

# Tower of Saviors backpack

Use the [phone tour connection and capture rules](../tos-phone-tour/SKILL.md#connect-and-record). From the normal bottom bar, tap 背包 (271,2196). Confirm the title 召喚獸背包. Use `screen.py IMAGE --json` to read souls, backpack usage, and capacity. Use OCR for selection counts and yields, not manual transcription. For other resources, follow the [required OCR checks](../tos-phone-tour/SKILL.md#required-ocr-checks). Distinguish 切換背包, 移至素材背包 (900,1889), and 分解封印卡 (900,2060).

## Audit duplicates without changing inventory

1. Start in the ordinary backpack, outside transfer or dismantle mode. Record the sort order.
2. Use matching portraits to find candidates only. Open each candidate from a distinct slot. Compare the card number if available. Otherwise compare the exact name, form, portrait, and details.
3. For each copy, record its slot, level, skill level, team use, favorite status, and screenshot references. The detail controls show current status: 加入最愛 / 移除最愛 and 加入置頂 / 移除置頂. Do not toggle them.
4. Overlap rows when you scroll. Do not count the same slot twice. Report the inspected range and minimum confirmed count. Do not describe a partial scan as a full audit.
5. Keep favorites, pinned cards, in-use copies, and variants by default. Do not change locks or teams. A duplicate is not a recommendation to remove a card.

The full scan at `phone/screenshots/full-scan-20261201-031312/` includes `scan.py`, `detail.py`, `groups.py`, and `verified-duplicates.csv`. Of 131 duplicate copies, 120 were favorites. This historical count does not describe the current backpack.

## Label portraits without selecting cards

**Agent brief:** If the card identity or state is uncertain, stop. Do not select a copy. Use `phone/tools/ask_user.py RUN --card COL,ROW --slot SLOT` with the saved grid and detail. Show the user the highlighted portrait and ask for the name. Wait for the answer. Use the [local human review page and feedback procedure](../tos-phone-tour/references/feedback-loop.md) after the session. A name is not approval to keep or dismantle a card.

Use this pass only for an approved inspection. The offline tools never operate the phone. Do not use a short tap to identify a card.

1. Start with a fresh, full 1080x2340 grid image and no selected cards. Record the run, frame, column, row, and visible portrait. Columns and rows start at zero. On the unscrolled grid, x is 116, 327, 538, 749, or 960. The row center is y = 552 + 209 × row. After a scroll, measure the actual center in that image. Skip clipped portraits.
2. Long-press **one** visible portrait for 900 ms. Never tap to select it. Save its detail image. If the screen or selection changes unexpectedly, stop.
3. Read the name, No., and Lv with OCR. Compare each reading with the detail image. Record what the image shows. A missing number is unknown. `MAX` alone does not establish the numeric level. A backpack popup does not show the card number.
4. Use Android BACK once. Inspect the grid and make sure the selection has not changed. Never transfer, dismantle, or confirm during this pass. Capture a new grid before inspecting another card. In the [ten-card record](../../../phone/screenshots/cards2-20261204-0316/actions.log), hold to inspected return took 21 to 41 seconds per card (median 22). Allow more time for scrolling or uncertain text.
5. Record each pair in a CSV with `grid,detail,col,row,slot,layout,center_y,verified_name,source`. Record the verified inventory slot (one-based), not the visible row number. If you cannot establish the slot, keep the pair out of training. Use paths relative to the CSV. Set `layout` to `detail` or `popup`. Leave `center_y` empty for the unscrolled grid. Supply `verified_name` only after a visual comparison. Cite the evidence in `source`. An unverified OCR name stays out of the matcher gallery.

From the repository root:

```bash
# CSV example for a verified sixth slot: grid.png,detail.png,0,1,6,detail,,銀曉信徒,inspection.txt
.venv/Scripts/python -B phone/tools/build_portrait_dataset.py --pairs pairs.csv --pass-id RUN_ID
.venv/Scripts/python -B phone/tools/match_portrait.py GRID.png --cell COL ROW
```

For a scrolled grid, add `--center-y Y`. For a saved 116x116 interior crop, omit `--cell`. Raw pairs stay under `phone/datasets/portraits/`. Only verified labels and their small interior crops belong in `phone/datasets/labelled/`. The nearest-neighbor matcher returns `unknown` above distance 0.45 or for tied, different labels. Even a close match is only a candidate name. It cannot distinguish two copies of the same card, establish ownership, or authorize selection. Always use the detail screen to verify identity.

## Select the correct operation

- **移至素材背包:** Only material-type cards appear. Ordinary duplicate characters are not eligible. Two Lv 15 cards appeared on 2026-12-02. The transfer control stays disabled until selection. Do not assume a transfer is reversible.
- **分解封印卡:** Favorites are hidden. An absent card is not proof that the backpack lacks that copy. Each tap toggles selection. A numbered badge marks a selected card. The bottom of the screen shows souls and coins.
- **Fusion or sale:** Controls and costs: not verified. Do not substitute transfer or dismantling.

## Verify each selected copy

1. Obtain explicit approval for the **exact cards and operation** before transfer, fusion, sale, or dismantling. Approval for one operation does not authorize another.
2. In the dismantle grid, use portrait crops from scan frames to locate candidates. Observed cell centers: x = 116,327,538,749,960 and y = 552 + 209*row. Match against the current screen.
3. Before selection, long-press each candidate for 900 ms. Read the exact card name with OCR on the detail screen. Use `screen.py` or cropped `ocr.py --expect` to read the name, never to authorize input. Record Lv x/max, skill name, CD, and SLv. Stop if the exact name is uncertain. If 下載更新檔 opens, wait for the download. Then inspect the card again.
4. Use Android BACK to close the detail screen without changing the selection. If identical details do not distinguish the approved copy, stop. Do not substitute a similar copy.
5. Read the selected count with OCR. Compare the count and the visible portrait badges with the approved list. For dismantling, inspect the displayed yield. One Lv 1 card showed 50 souls and 400 coins. Eight Lv 1 cards showed 250 souls and 22,400 coins. Do not extrapolate from these samples.
6. 分解 (888,2059) opens the confirmation dialog. **The rarity dialog shows only flagged portraits, not the full selection.** Compare its total with the grid badges and the exact approved list. **If `分解內容包含稀有或有潛力的封印卡` appears, stop and ask the user.** Prior approval does not clear this warning. Stop also for an unexpected warning, a currency charge, or a different selection.
7. Distinguish 確定 (335,1452) from 取消 (745,1452). Before **every confirmation**, scan the fresh full dialog with `screen.py IMAGE --json`. Inspect the question, count, portraits, yields, and button in that image. For any warning, mismatch, or unreadable count, stop and inspect the image. OCR never authorizes a tap. An empty warning list does not establish safety. If the dialog changes, repeat both checks. After an approved action, capture the receipt and read the new inventory count with OCR.

On 2026-12-03, dismantling eight approved cards changed usage from 904/905 to 896/905. Souls increased from 40,802 to 41,052.

**2026-12-04 materials:** The max-level 貝貝豬 and 蘊魔晶寵 did not appear in 移至素材背包. Of the two operations inspected, only dismantling was available for those copies. A batch with four 貝貝豬, five 蘊魔晶寵, and one 銀曉信徒 triggered the rarity warning. The dialog counted ten but showed only the four flagged 貝貝豬. This does not establish that 蘊魔晶寵 alone triggers the warning. Only separate approval for that exact warning and selection permitted confirmation. [Transfer list](../../../phone/screenshots/cards-ocr-20261204-0302/02-transfer-after.jpg), [warning and receipt](../../../phone/screenshots/arena-task/CARDS-2-REPORT.md). Evidence can be local-only.

A full backpack can block battle entry: the game refused a World I repeat at 907/905. Cancel the entry. Do not buy space, transfer, or dismantle cards to continue without separate approval.
