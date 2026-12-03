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

Puzzle mode supports `--first-combos N+`, `--beam`, `--max-path` and `--dry`. It rejects other options rather than silently ignoring constraints. A missing or ambiguous outline, uncertain or unsupported rune overlay, or failed search produces no route. Do not use a saved path after the board changes. A failed bounded search is not proof that the puzzle is impossible. Other resolutions, outline styles, and live timing need separate evidence.
