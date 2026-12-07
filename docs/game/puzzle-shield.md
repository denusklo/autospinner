# Exact puzzle shields

For a `十字盾` that requires a first-batch five-rune plus anywhere, use `node phone/autospin.js --puzzle cross --dry`. The planner searches the 12 possible centers and verifies the exact matched cells. It does not look for an outline or detect the enemy skill. Use the same `--puzzle-image` and `--puzzle-type` options as below. `--first-combos 5+` sets a minimum; it does not guarantee an *exactly five combos* shield on a different enemy.

For a fixed-position puzzle shield, `auto` currently recognizes only the calibrated gold outline. Other outline colors exist. Use manually verified coordinates for an unsupported style; failure to detect a border does not mean there is no shield.

Use `--puzzle auto` for a single outlined match on a normal 6×5 board. It reads the gold grid edges and requires one closed, unbranched outline. Coordinates are zero-based from the top left. This version is calibrated for the Mi 9T Pro at 1080×2340.

Start with a no-touch preview. A saved full-resolution PNG uses FFmpeg from PATH; this command does not need ADB:

```powershell
node phone/autospin.js --puzzle auto --puzzle-image path/to/boss.png --dry --first-combos 5+
```

For a live preview, set `ANDROID_SERIAL` to the verified phone and omit `--puzzle-image`. Compare `PUZZLE_MASK` to the visible outline. `PUZZLE_PLAN` gives the start cell and each subsequent cell in drag order. This mode requires `--dry` even on the phone and cannot send a touch. Automatic execution needs a verified input-ready check immediately before touch-down.

To supply the cells yourself, replace `auto` with a quoted list such as `"4,2;4,3;2,4;3,4;4,4"`. Manual mode trusts those coordinates; it does not verify that the game drew that outline. Use `--puzzle-type light` if the stage requires Light. Otherwise the planner can use any available type. The route must produce a first-batch group at the requested cells with no orthogonally adjacent rune of the same type outside it.

### Search limits and results

Puzzle mode ranks routes in two ways. One search favors matches already on the outline and useful combos. The other assigns a different rune to each outline cell and favors short distances. It also penalizes runes of that color immediately outside the outline. Neither score proves a match. `verifyPuzzle` replays each candidate before the planner can return it.

- `--max-path` limits the number of swaps (default 30, maximum 60). `--beam` limits the states kept at each depth in each search (default 700, maximum 4000).
- `--time-ms` sets the planning budget in milliseconds (default 10000, range 1 to 60000). Both strategies, all candidate colors, and all cross centers share it. This budget does not include capture or image decoding.
- The planner keeps the shortest verified route it finds within those limits. It does not prove that the route is the shortest possible. With beam 700, the two saved W7 Dark T boards took 21 and 24 swaps. Their boards and masks are in `phone/fixtures/puzzle-route/dark-t.json`.
- `need 5 Dark, board has 4: play a setup turn` means there are too few Dark runes for this turn. More search time cannot fix that shortage. The message does not execute a setup turn. By contrast, `within budget` means the planner found no verified route, not that none exists.

Puzzle mode still requires `--dry`. An uncertain outline or unsupported overlay produces no route. Do not use a saved path after the board changes.
