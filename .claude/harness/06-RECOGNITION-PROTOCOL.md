# 06 — Recognition calibration checklist (compact)

> Use when the user reports an unrecognized, misread or new-constraint pattern on the board (new overlay, marker, status). Full earlier text: `git show de39f8f:.claude/harness/06-RECOGNITION-PROTOCOL.md`. Pixel facts and signatures live in `phone/autospin.js`; static checks in `phone/test-signatures.js`.

## 1. Capture and inspect first

- Take screenshots with PowerShell or Node, not Git Bash (path mangling of `/sdcard/...`; `MSYS_NO_PATHCONV=1` if Bash is unavoidable).
- View the full board, then crop and upscale the cell (`Image.NEAREST`). Overlay a labeled grid before reading coordinates; eyeballed coordinates are off by 10–50 px.

## 2. Ask the user before writing recognition code

- Positional (cells) or type-wide (one element)? Hard block or bad consequence? May the cell be touched or dragged through? May it appear anywhere or only in fixed cells? Stage-wide constant or per-cell?
- For a stage-wide constant, ask once and add a CLI override instead of per-cell pixel guessing. Get real answers before calibration.

## 3. Ground truth

- Label samples only from user-confirmed coordinates and values. Accumulate labels across boards; never overwrite a table from one board (a positional overlay hides different runes each spin).
- If pixel math and your visual read disagree, ask. An icon-shape inference is weaker than a confirmation; mark it so in the comment.

## 4. Measure

- Try several sampling regions (whole cell, narrow patch, corners). If none separates two types, it is a sensor limit: say so, offer an override, do not keep tuning.
- Capture the same state twice, minutes apart, to check brightness invariance. Raw RGB and chromaticity can differ; use what is stable.
- A threshold within about 10% of the true-positive cluster is a knife-edge. Scan all 30 cells and keep margin on both sides. After any signature change, re-check the whole board, not only the reported cell.
- Refuse unknown variants and print the measured value; never ship a guessed constant.

## 5. Overlap and solver wiring

- Test whether the new overlay can co-occur with existing ones on one cell, and set an explicit priority. Classification goes through `classifyBoardCell` only.
- Positional never-dissolve: `CELL_FLAGS`. Type-wide: `noSolvableTypes` / `firstWaveNoTypes`. Per-rune status that moves with the rune needs an in-band board value. Confirm the model with a cascade test, not a first-wave `--dry` solve.

## 6. Drag fidelity

- A verified plan does not guarantee the physical drag. The held rune trails the finger. If a live failure contradicts a verified plan, suspect execution (dwell at turns) before the solver. Agree with the user whether touching the cell is forbidden or only the outcome.

## 7. Verify and record

- Run `node --check phone/autospin.js`, `node verify.js` and `node phone/test-signatures.js`. Rebuild the board and path through `BoardSimulator.resolve` independently. Run live `--check` or `--dry` at least twice to confirm stability.
- Record new facts in PROJECT-FACTS (next `P{n}`) and any costly pitfall as one LESSONS line as you go.
- If a live trace looks impossible (a value set then absent), suspect the logging: write to one file, not mixed stdout and stderr.
