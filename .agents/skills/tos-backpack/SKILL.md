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

## Level up a card (強化合成, 等級強化; `B=.agents/skills/tos-backpack/scripts`)
Every tap and swipe point of the route (name, screen, check) is in `layouts/<version>/growth/points.json`; `$B/growth_points.py` prints it. `growth.py` sends only those points, never 確定, and writes point, coordinates and both frames of each input to `RUN/actions.log`. Get the user's approval of the exact card, the items and the level (full or window) first. What you see on the phone (live 2026-12-13): the game opens 強化合成 on the 技能強化 tab EVERY time, and the list follows a tab tap late (the tool waits until the tab is lit AND the list has changed). ONE tap on a material tile opens a quantity selector over the tile: CLEAR, -, a green count (1), +, MAX, the list dimmed; the 強化詳情 panel under it then shows Lv. MAX or the level, `+ N` Exp of the selection, 累計經驗值 and 所需金幣 (a fee: 100 for one 6,000,000 item). The Exp of a unit is NOT the number under the tile: tile value x 1.5 (same colour as the card; another colour is unknown) x (1 + 強化經驗加成 of the screen).
1. Find the card by number: `$B/growth.py --where phone/datasets/cards/inventory.csv --card-number N` (slot, column, row, scroll swipes; a dated snapshot, the tool checks the number). By hand: `backpack_open`, `grid_to_top`, `grid_scroll`, tap the card (`cell`), `popup_fusion`; read only, tap no tile; save a frame.
2. Read it: `$B/growth_read.py FRAME --json > READ.json` (tab 等級強化, 顯示所有 OFF: the card colour only, the 6,000,000 items on the first screen; with it ON the list is longer than the screen and only its top is read). The screen opens on 技能強化: wait for the list of 等級強化 before you save the frame. A frame with the selector open is read by `$B/growth_selector.py FRAME`.
3. Plan: `$B/growth_plan.py READ.json --json > PLAN.json` fills the level. A window ("about Lv 90, 85 to 95"): add `--target-level 90 --level-min 85 --level-max 95`: never an item of 7,000,000 Exp or more, never a skill item, no duplicate card as material; the Exp per unit uses the model above (bonus read from the screen), the item choice uses the cached wiki Exp curve (`exp_curves.json`), the game panel decides. Items of another colour are not planned (UNPROVEN; `--allow-other-attribute` plans them as a guess that runs only as the one-unit probe). After a probe that reports a MEASURED factor: plan again with `--factor F` (card colour) or `--factor-for ATTR=F`.
4. Wrap and show the user the plan and its sha256: `$B/growth.py --wrap READ.json PLAN.json --target-number N --cell COL,ROW --max-fee F --approved-by "user DATE" --out APPROVED.json`; then `$B/growth.py --check-plan APPROVED.json`. `--max-fee` is compared with 所需金幣 of the panel after the first tap (the empty screen shows 0), so do not set it to 0. Fee = card Lv x 100 x number of materials (wiki text; both phone samples agree: Lv 1 x 100 x 1 = 100, Lv 91 x 100 x 5 = 45,500; [cards.md](../../../docs/game/cards.md)).
5. `$B/growth.py APPROVED.json RUN --dry`, then live in a new RUN (it first compares the installed game version with the points table; run `phone/tools/layout.py status --serial S` too). The run is the probe: it taps the SMALLEST planned item once (a window plan), reads the selector (count must be 1) and the panel, compares + Exp with the plan (more than 1 percent apart = stop, exit 5, it prints the measured factor: plan again, never continue), checks the fee, refuses Lv. MAX for a window below the cap (exit 6), and stops with the selector OPEN (exit 7). It taps nothing on the selector: +, -, CLEAR, MAX and the way to close it (`selector_close`) are NOT PROVEN (points.json selector_*). `--proven` and `--tap-rule add|toggle` belong to the older rule where a tap marks the tile; use them only after someone SAW a second tap and the closing of the selector.
6. Exit 0 = selected and verified (window: PREVIEW OK), 確定 not pressed. Exit 5, 6 (the game shows a level outside the window, Lv. MAX included, or none) and 7 leave a selection (or the open selector) on the screen. Only the USER presses 確定 and decides to leave: the operator touches nothing, takes a screenshot, reports to the user and waits (`RUN/final.png`, growth.log); `growth_back_arrow` only when the user says (CLEAR of the selector sits over it). Never tap tiles by hand.
7. After: read the card popup (Lv) and the receipt. 異空轉生, 素材替代, 異力轉換: [cards.md](../../../docs/game/cards.md); the user presses every final 確定 (the one exception of 2026-12-13 covered one card and one option); never press 素材替代 or 異力轉換 without approval. 技能強化: the `--goal skill` plan and mode skill are built, but `tab_skill` was never driven live: not ready for use.

## Index: task -> command -> read `--help`

| Task | Command |
|---|---|
| Read souls, usage, counts, warnings | `$S/screen.py` |
| Record a verified portrait pair | `phone/tools/build_portrait_dataset.py` |
| Candidate name for a portrait (never identity) | `phone/tools/match_portrait.py` |
| Ask the user about a card | `phone/tools/ask_user.py` |
| Read a 強化合成 material screen from a saved frame (no taps) | `.agents/skills/tos-backpack/scripts/growth_read.py FRAME [--json]` |
| Plan the least-waste material selection without reserved materials, or a level window (the user presses the final 確定) | `.agents/skills/tos-backpack/scripts/growth_plan.py READ.json [--target-level 90]` |
| Drive 強化合成 from an approved plan file up to the 確定 button and stop (the user presses it); `--dry` only reads; `--wrap` makes the plan file; `--where` finds the card | `.agents/skills/tos-backpack/scripts/growth.py APPROVED.json RUN [--dry]` |
| Information list: low-rarity cards of a scan that look safe / keep / unknown (wiki, team tags; no phone, no approval) | `.agents/skills/tos-backpack/scripts/dismantle_candidates.py --cache DIR --out MD` |
