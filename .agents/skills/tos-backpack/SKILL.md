---
name: tos-backpack
description: Inspect the Tower of Saviors backpack and audit inventory duplicates. Use for backpack, inventory, duplicates, transfer, dismantle, fusion, 背包, or 分解 requests. Card operations require exact-card approval.
---

# Tower of Saviors backpack

Use the [phone tour connection and capture rules](../tos-phone-tour/SKILL.md#connect-and-record). From the normal bottom bar, tap 背包 (271,2196). Confirm the title 召喚獸背包. Record the soul count, usage, and capacity. Distinguish 切換背包, 移至素材背包 (900,1889), and 分解封印卡 (900,2060).

## Audit duplicates without changing inventory

1. Start in the ordinary backpack, outside transfer or dismantle mode. Record the sort order.
2. Use matching portraits to find candidates only. Open each candidate from a distinct slot. Compare the card number if available. Otherwise compare the exact name, form, portrait, and details.
3. For each copy, record its slot, level, skill level, team use, favorite status, and screenshot references. The detail controls show current status: 加入最愛 / 移除最愛 and 加入置頂 / 移除置頂. Do not toggle them.
4. Overlap rows when you scroll. Do not count the same slot twice. Report the inspected range and minimum confirmed count. Do not describe a partial scan as a full audit.
5. Keep favorites, pinned cards, in-use copies, and variants by default. Do not change locks or teams. A duplicate is not a recommendation to remove a card.

The full scan at `phone/screenshots/full-scan-20261201-031312/` includes `scan.py`, `detail.py`, `groups.py`, and `verified-duplicates.csv`. Of 131 duplicate copies, 120 were favorites. This historical count does not describe the current backpack.

## Select the correct operation

- **移至素材背包:** Only material-type cards appear. Ordinary duplicate characters are not eligible. Two Lv 15 cards appeared on 2026-12-02. The transfer control stays disabled until selection. Do not assume a transfer is reversible.
- **分解封印卡:** Favorites are hidden. An absent card is not proof that the backpack lacks that copy. Each tap toggles selection. A numbered badge marks a selected card. The bottom of the screen shows souls and coins.
- **Fusion or sale:** Controls and costs: not verified. Do not substitute transfer or dismantling.

## Verify each selected copy

1. Obtain explicit approval for the **exact cards and operation** before transfer, fusion, sale, or dismantling. Approval for one operation does not authorize another.
2. In the dismantle grid, use portrait crops from scan frames to locate candidates. Observed cell centers: x = 116,327,538,749,960 and y = 552 + 209*row. Match against the current screen.
3. Before selection, long-press each candidate for 900 ms. Read the name, Lv x/max, skill name, CD, and SLv. If 下載更新檔 opens, wait for the download. Then inspect the card again.
4. Use Android BACK to close the detail screen without changing the selection. If identical details do not distinguish the approved copy, stop. Do not substitute a similar copy.
5. Before confirmation, compare the selected count and portraits with the approved list. For dismantling, inspect the displayed yield. One Lv 1 card showed 50 souls and 400 coins. Eight Lv 1 cards showed 250 souls and 22,400 coins. Do not extrapolate from these samples.
6. 分解 (888,2059) opens the confirmation dialog with the selected portraits. **If `分解內容包含稀有或有潛力的封印卡` appears, stop and ask the user.** Prior approval does not clear this warning. Stop also for an unexpected warning, a currency charge, or a different selection.
7. Distinguish 確定 (335,1452) from 取消 (745,1452). Confirm only the approved selection with no unresolved warning. Capture the receipt and inventory count afterward. Record the actual change.

Example: On 2026-12-03, dismantling eight approved cards changed usage from 904/905 to 896/905. Souls increased from 40,802 to 41,052.
