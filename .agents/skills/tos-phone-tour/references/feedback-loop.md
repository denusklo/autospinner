# Review saved recognition evidence

**If a rune, card, or effect is uncertain, stop input and ask the user.** Do not advance the turn to obtain a label. A model, an outcome, and a human identity label give no permission to drag, select, or dismantle.

## After a session

From the repository root, use the repository Python. These tools use saved files only.

1. Initialize or verify the fixed test sets: `.venv/Scripts/python -B phone/tools/retrain.py init`.
2. Collect a saved run: `.venv/Scripts/python -B phone/tools/feedback.py RUN`.
3. Start `.venv/Scripts/python -B phone/tools/review_ui.py`. Open **http://127.0.0.1:8765/**. Compare the highlighted screen with the enlarged crop. For a portrait, inspect the detail image when available. Save the answer, skip it, or go back. Stop the server with Ctrl+C.
4. Fit both candidates: `.venv/Scripts/python -B phone/tools/retrain.py fit`. Read the counts and any class regressions. A rejected candidate does not change `ACTIVE`.

**After a code change, restart `review_ui.py` and reload the page.** In the terminal that owns the server, press Ctrl+C. Start the command in step 3 again. On December 6, 2026, an old server still served radio buttons. The current rune form shows checkboxes, including **Briar**. Reloading the browser alone does not replace the server process.

The page serves one item at a time. Questions come first. Trusted automatic labels that have no other flags supply up to two spot checks per turn or portrait pass. Selection uses a repeatable hash sample. An item can have several observations. Repeating collection with the same inputs and model preserves the existing answer.

### Inputs and flags

- **Turns:** Under `RUN`, the collector finds `ref.png` or `NAME-ref.png` and same-directory companions `board.txt`, `recognizer.log`, `plan.log`, and `post.png` or `after.png` with the same prefix. For other names, supply `RUN/feedback-turns.csv`. Columns: `pre,post,plan,board,recognizer,board_evidence,phase`. Only `pre` is mandatory. Supply `plan` and `post` together. Paths are relative to `RUN`. Use a post frame from the same executed turn, never another dry plan. Use `phase=first` only for a visually identified first-batch counter.
- **Independent readings:** Supply a recognizer log from the same pre-move image, not a plan made with `--board`. For `board_evidence`, cite a file that records the agent's visual check of this board. A board disagreement supplies a correction only for the fields that the agent verified. Plain solver tokens usually give no variant. Leave partial labels in review until a person supplies the missing field.
- **Outcome:** The collector compares the predicted first and total combo counts with the post-frame counter. Without a verified first-batch frame, it compares against the predicted total and records the phase as unspecified. Gravity, refills, cascades, and incomplete animation can change the count or layout. A difference between predicted clears and post-frame colors flags the **batch**, not a particular wrong cell. Missing or conflicting OCR means unknown.
- **Portraits:** Use a saved pass with an existing portrait manifest, or supply `RUN/feedback-portraits.csv`. Columns: `grid,detail,col,row,slot,center_y,layout,verified_name,source`. Supply a verified one-based inventory slot. Supply the grid and detail from the same copy and pass. Test-only pairs stay in evaluation. A saved OCR name requires the original detail hash. For older manifests, the collector reads the current detail again. Use `detail` or `popup` for `layout`. Supply the observed `center_y` after scrolling. OCR alone does not admit a name. An exact, independently reviewed detail name can corroborate OCR. A disagreement or an unknown suggestion goes to review.
- Each flagged item has a `crop.png` and immutable `item.json` under `phone/datasets/review/items/ID/`. These hold the coordinates, image references, predictions, and reason. Rune similarity below 0.70 triggers review. It is not a probability. No collector writes to the original archive.

### Ask the user, then record the answer

For example, `ask_user.py RUN 1,2 3,4 --image turn-ref.png` creates two rune questions. `ask_user.py RUN --card 0,1 --image grid.png --detail detail.png --slot 6` creates a card question. Use the same repository Python and `phone/tools/` prefix as above. The tool prints a Markdown path under `review/questions/`, then exits. Show the screen and crop to the user. Wait for an answer. It does not capture a screen, serve a page, or send game input.

Compare the rune with the examples. Select at least one state and all other marks you can verify. For each sample, the latest valid user answer takes priority over older answers and automatic labels. If two user answers disagree at the same time, the page uses neither. The page compares local crop pixels with the hash in the original review item. If no verified crop is available, the page uses a saved example or shows **No example yet**. Select **New** for an unlisted mark and enter its name without a semicolon.

If the form lists a record ID for repair, inspect that record and its source image. A malformed chat answer does not stop review of other items. Do not use a changed crop as evidence.

- **Briar** is a dark rose fixed to the tile. The route can cross it but cannot end on it. **Thorn (sealed column)** is the black fence. Select both when both appear.
- **Shocked (electric)** is one state, not two. **Iced** is the matchable first turn of skill 491. **Frozen** covers the later ice shell. Earlier user answers also used `frozen` for the first turn. Do not rewrite them or infer the turn from a color.
- **Burning** marks the fire trail. **Fiery no-clear position** (`edgeNoClear` in autospin) and the prohibition ring (`noSolvable`) are different effects. **Shield** and **Curse** travel with the rune. A **Hurricane** covers a column.
- The Elf emblem, Pandora 災害 skull, GO and end markers, and puzzle outline are selectable marks. A question mark hides the base. A disguised rune imitates another color and requires independent evidence. These choices record observations, not solver commands.

Read the current skill text. Choose one handling rule for the rune: **normal (no special rule)**, **clear only if useful**, **must clear**, **must not clear**, **do not touch**, or **unknown**. There is no default. When you reopen an answer, the page shows the previous rule but does not select it. Select a rule before each save. Skip leaves the answer unchanged.

The UI records the item ID, label, handling, remarks, `who=user`, and UTC time in `review/labels.csv`. For a chat answer, the commander can transcribe the same fields: use `source=user-chat`, `who=user`, an ISO timestamp, the source image path in `evidence`, and the quoted answer in `remarks`. Use an absolute evidence path or a path relative to the review directory. For a rune, both the page and the importer require the recorded pre-move image. If a different screenshot replaces that file, its SHA-256 hash no longer matches the review item. The page flags the local answer, and the importer refuses it, even if the crop is unchanged. Keep the exact base and handling. In both label sheets, the `state` field lists the states in checkbox order, separated by semicolons, for example `enhanced;frozen`. A single state keeps its original format. Combined labels stay available for review and offline import. The current single-state classifier does not train on them. The card form asks only for a name.

For manual agent labels use `source=visual`, an explicit `base:variant` or exact card name, and an existing evidence file path (absolute or relative to `review/`). `source=outcome` also requires a matching verified first-batch counter and an independent, complete cell annotation. A single model guess never supplies a label. Unknown names or unsupported human states stay in review. They do not become normal runes.

When the user confirms a **new state**, the commander must add a scoped rule to `battle.md` before planning around it. Record the name, appearance, applicable cells, handling, item ID, and user evidence. If handling is unknown, ask before proceeding. The UI does not silently change the playbook. The `--rules` option of `review_ui.py` lists confirmed new state names for this step.

### Portable labels

`phone/datasets/labelled/labels.csv` names one small PNG per verified sample. Identical PNGs share a file. The source is `user-verified`, `outcome-verified`, or `ocr-detail-verified`. A hash identifies each source frame without a private path. The time records the user answer, the observed outcome, or the import of an OCR detail. Public remarks identify the grid position. Quoted answers, free-text remarks, full frames, model guesses, and local paths stay in the ignored queue. Enter only game text in the public name and state fields.

The review page reads portable answers. Save writes only to `review/labels.csv`. To publish one verified answer offline, use `phone/tools/labelled.py save --id ID`. For the same sample, the newest user verification takes precedence, even if only its time changed. `unknown` alone is not a verified portrait name. `retrain.py fit` imports eligible queue answers before it reads the portable crops. An outcome requires independent cell evidence, not just a victory or a combo count. The two Celestial shock crops have [cell-specific visual evidence](../../../../phone/screenshots/celestial-local-20261204-0919/actions.log) and a wave clear. Other legacy visual board labels are not user answers. Do not relabel them as such.

Use `phone/tools/labelled.py import-reviewed` with the repository Python to import matching portrait details. This requires the local archive. The saved visual name and both OCR readings must agree exactly. Use `phone/tools/labelled.py check` to validate the CSV and PNGs without the archive. It warns above 50 MB (50,000,000 bytes). Neither command commits files. A clone can read the verified labels without the review queue. Versioned model training still requires the local fixed benchmark.

### Promotion and rollback

Each dataset has its own `models/vN/` and `models/ACTIVE`. The v1 baseline uses reviewed references outside the fixed evaluation set. It is not the old model fitted on all data. The holdout pin is in `phone/tools/fixtures/feedback-holdout-v1.json`. Never change it to admit a candidate. A changed pin or evidence file stops the update.

For runes, the test set holds out entire runs. For portraits, training excludes held grid images, details, slots, and exact crop pixels. A candidate must retain overall accuracy and accuracy for every represented class. Rune scores include base, variant, and joint class. New classes without test support stay in review. A correction replaces the same observation in the candidate, not in the active model. Conflicting labels on identical pixels from independent observations stop the fit. A tie can promote. To roll back, use `retrain.py rollback --kind cells --version vN`, or specify `portraits`. Prior model versions remain on disk.

The models remain advisory. Offline scores are not evidence that they beat the recognizer on live boards. A separate labeled live comparison and approval are necessary to change their role. Never use a model to authorize a tap. Confirmed OCR substitutions belong in `scripts/ocr_corrections.tsv` with a source. Keep raw OCR text intact.
