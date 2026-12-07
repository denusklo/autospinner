# City map and other places

Layouts change with each game version and season. Read the current label and screenshot; do not tap a remembered coordinate. Old coordinate tables were removed (see git history before this audit). Version 2026.700 moved the city shortcuts.

## Hazards by place

- **City:** BATTLE on the bottom bar returns to the city. The 交錯命途 center item control replaces BATTLE; do not tap it. The collaboration PV icon leaves the game (use Android BACK and inspect again). 時光旅塔 claims completed tasks on entry. 元素連鎖 and 額外任務 start fights or spend stamina; inspect only.
- **召喚 / 商店:** summons and purchases need explicit approval. One 魔法石封印 costs 5 Magic Stones, ten cost 50. Close paid offers with **X only**; never tap 購買.
- **隊伍:** inspect only; each team change needs approval.
- **≡ menu, settings, friends, mail, guild:** inspect and close. Do not press 刷新, 領取, 自動領取, 更改公會代表, batch deletion, friend requests, unlock, gift or resource controls.
- **First login of the day:** inspect each notice before using its control; never apply the sequence as a tap batch. Close 瘋頭月禮包 with **X only**. Do not open 前往連結 or 官方網站.
- **回鍋任務 (returning-player tasks):** tasks include stamina, summons and hell stages. A task is not approval to spend stamina or summon.
- **返回選單** may not respond during the result animation or a level-up screen: capture, and retry once only after the control is visible again.
- **靈魂之日** rewards max-level soul cards. Check backpack space before another entry; those cards are dismantle candidates only after exact-card approval.

## Read screen text

Use `screen.py IMAGE --json` with the repository `.venv` Python. OCR is required for stamina, its timer, stones, coins, tickets, backpack usage, souls and selection counts; `null` means unknown. Use cropped OCR for other visible numbers: `scripts/ocr.py IMAGE --json [--region x1,y1,x2,y2]`.

Before **every confirmation**, scan a fresh full screenshot, inspect it even if `warnings` is `[]`, compare action, target and cost with the user's approval, and stop on any warning, mismatch or unreadable value. OCR never authorizes a tap; the after-tap scan cannot replace this check.

`ocr.py --expect TEXT` is for read-only name or label checks; never use its exit code as a tap gate. OCR confuses similar characters (隊/隧, 選/遥, 潛/潜). If a required label is missing (exit 1), stop and inspect the image.

For a 分解 dialog, scan for `稀有` and `潛力`: a match means stop and ask the user, and no match does **not** mean safe. Inspect the full dialog and portraits, and require approval for the exact cards.

## Notes

- Stamina recovers one point per eight minutes (2026-12-04 reading). Arena tickets reset at noon ([arena](arena.md)).
- Story and event costs change; see the [dated stage records](stages.md) before budgeting a battle. Observed 以諾塔 and second-seal stages were beyond the observed team; inspect live stats first.
- Read the live preview for 副線 and 以諾時代 routes; their later routes and costs are not verified. 劇情 stages are free and give +10 stamina.
