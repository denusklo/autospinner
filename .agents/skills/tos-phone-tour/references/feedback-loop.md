# Review saved recognition evidence

**If a rune, card, or effect is uncertain, stop input and ask the user.** Do not advance the turn to obtain a label. A model, an outcome and a human identity label give no permission to drag, select or dismantle.

## After a session

Use the repository Python from the repository root; these tools read saved files only.

1. `phone/tools/retrain.py init`, then `phone/tools/feedback.py RUN` to collect a saved run (see each tool's `--help` for run-folder file names and CSV columns).
2. `phone/tools/review_ui.py`, then open `http://127.0.0.1:8765/`. Compare the highlighted screen with the enlarged crop, and save, skip or go back. Restart the server (Ctrl+C, start again) after a code change; reloading the browser does not replace it.
3. `phone/tools/retrain.py fit`. Read the counts and class regressions. A rejected candidate does not change `ACTIVE`; roll back with `retrain.py rollback --kind K --version vN`. Never change the holdout pin to admit a candidate.

Evidence rules:

- Supply a recognizer log from the same pre-move image (not a `--board` plan) and a post frame from the same executed turn. Use `phase=first` only for a visually identified first-batch counter. A combo-count difference flags the **batch**, not a cell. Missing or conflicting OCR means unknown.
- OCR alone does not admit a portrait name. An independently reviewed detail name can corroborate OCR; a disagreement goes to review.
- Only the user enters an answer, on the page. Do not transcribe chat or edit `review/labels.csv` to close a question. Only a user's answer counts: an automatic label, model label, chat entry or answer to an older prompt never does.
- Manual agent labels need `source=visual`, an explicit `base:variant` or exact card name, and an existing evidence file. `source=outcome` also needs a verified first-batch counter and an independent complete cell annotation. A single model guess never gives a label. Unknown names and unsupported states stay in review.
- Use `ask_user.py` to create questions; the user answers on the page. `--wait` rules: see the [phone tour skill](../SKILL.md#battle-and-approval). Wait exit codes: 0 answered, 2 timeout (report and stop, never guess), 1 error.

## Rune states

Select at least one state and every mark you can verify.

- **Briar** (dark rose fixed to the tile): the route can cross it but not end on it. **Thorn (sealed column)** is the black fence. Select both when both appear.
- **Shocked** is one state. **Iced** is the matchable first turn of skill 491; **Frozen** is the later ice shell. Earlier user answers also used `frozen` for the first turn; do not rewrite them or infer the turn from color.
- **Burning** marks the fire trail. **Fiery no-clear position** (`edgeNoClear`) and the prohibition ring (`noSolvable`) are different effects. **Shield** and **Curse** travel with the rune. A **Hurricane** covers a column.
- The Elf emblem, Pandora 災害 skull, GO and end markers and the puzzle outline are selectable marks. A question mark hides the base. A disguised rune imitates another color and needs independent evidence. These choices record observations, not solver commands.
- Handling rules: **normal**, **clear only if useful**, **must clear**, **must not clear**, **do not touch**, **unknown**. A new item has no default.
- When the user confirms a **new state**, the commander adds a scoped rule to `battle.md` before planning around it (name, appearance, cells, handling, item ID, evidence; `review_ui.py --rules` lists the names). If handling is unknown, ask first.

## Use a saved rule for one cell

`phone/tools/known_states.py` reads the local review answers and portable labels. It does not recognize a new mark or authorize a drag. Use it before planning, not after an uncertain move.

- A disguised rune can have exactly Fire's pixels. `--crop CELL.png` alone always stops. Only if independent evidence (current skills, active effects, earlier waves) excludes disguise for **this cell**, add `--disguise-ruled-out`, which records your conclusion. Supply the whole 180x180 cell; never mask or resize it.
- With independent evidence for the base and **all** states, use `--cell BASE STATES` (quote combined states). Do not omit a second effect or use a model guess.
- Callers import `KnownStates` once per board and use `lookup` / `lookup_crop`; stop on any error; reload after a user correction. Use a rule's `token` only if the wave plan permits the state and every other skill requirement. Exit 1 or a null token means stop; keep the image and ask on the page.
- Conflicts mean stop: equal-time disagreements, different labels for identical pixels, or conflicting handling for one base and state set. Portable runes need `rune-page-verified`; do not retag the CSV.
- With ordinary handling an enhanced rune, Elf emblem or Pandora skull keeps its base color. `do not touch` (`!`) forbids pickup and swap but permits matches; use it only for ordinary states and weathering (`w!`). Shattered, shocked and frozen cells and combinations such as `frozen;weathered` stop. Never infer a rule for another color or turn `must clear` into ordinary handling.

## Drag confirmation and models

`drag.py` chooses PNG or raw observation by serial type (`TOS_DRAG_OBSERVER`). Never change the method to retry an uncertain drag. On exit `3` stop and inspect; never resend the move or the release.

Models are advisory. Offline scores do not show they beat the recognizer live, and a model never authorizes a tap. Confirmed OCR substitutions go to `scripts/ocr_corrections.tsv` with a source; keep raw OCR text intact. Public labels hold game text only; quoted answers, remarks, full frames and local paths stay in the ignored queue.
