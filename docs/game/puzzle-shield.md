# Exact puzzle shields

Code is the source for options and limits: `phone/puzzle-mode.js` (flags and defaults), `phone/puzzle-route.js` (search and `verifyPuzzle`), `phone/puzzle-outline.js` (outline reader), and their `phone/test-puzzle-*.js` tests. Run `node phone/autospin.js --puzzle auto --puzzle-image PNG --dry --first-combos 5+` for a no-touch preview; compare `PUZZLE_MASK` with the visible outline. Puzzle mode always needs `--dry`.

Rules the code cannot enforce:

- `--puzzle cross` is for a `十字盾` that needs a first-batch five-rune plus anywhere. It does not look for an outline or detect the enemy skill. `--first-combos 5+` is a minimum; it does not guarantee an *exactly five combos* shield on a different enemy.
- `auto` reads only the calibrated gold outline, one closed unbranched outline, for the Mi 9T Pro at 1080×2340. Other outline colors exist. A missed border does not mean there is no shield: give manually verified coordinates. Manual mode trusts them; it does not check that the game drew that outline.
- Before any live touch, verify that input is ready immediately before touch-down. An uncertain outline or unsupported overlay gives no route. Never reuse a saved path after the board changes.
- `need 5 Dark, board has 4: play a setup turn` means too few runes; more search time cannot fix it and the tool does not play the setup turn. `within budget` means no verified route was found, not that none exists. The planner keeps the shortest verified route it finds, not a proven shortest one.
