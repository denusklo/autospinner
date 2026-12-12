# Judge model: it answers rune questions first, the user confirms later (work order 76)

Why: the operator stops at every `ask_user` question until the user answers. When the user is away, the run stalls for hours (arena battle 5 stayed open three hours on 2026-12-09). User request, 2026-12-12: "instead of waiting for my answer, can we have an agent (opus 5.5 or fable 5.2) to answer? then ask me correct or not?"

## What it is

- A judge model reads the rune from the crop, the whole board (the rune boxed in red), the sheet of all types and states with their names (`state_examples.py --sheet`), the state hints and, when given, the enemy skill text. It answers JSON: type, states, handling, confidence 0 to 1, a reason of one sentence, or `unknown`. `unknown` is the right answer when the picture does not decide it. It must never infer an answer from what would be convenient for the move. Code: `phone/tools/judge.py` (a headless `pi -p --mode json --no-tools` call per question).
- Its answer is **PROVISIONAL**. It is stored in `review/provisional.jsonl` (`judge_store.py`), never in `labels.csv`. Every reader that trains or teaches (`learn.py`, `labelled.persist`, `retrain.py`, `state_examples.py`, the exemplars of `known_states.py`) reads `labels.csv` and takes rows with `who == user`. None of them opens the provisional file (`test_judge.Wiring` checks this). So a provisional answer never trains the classifier and is never an exemplar, by construction and not by a hold list. `who` is `judge:<model>`; confidence and reason are stored with it.
- A decision, a card name and a rune question with a free text are never judged (stricter than the work order asked: a judge decision would bypass the policy below). `judge.py ask --question` exists but is advisory only and is never stored.

## Modes (work order 79: the policy file decides per device class; the environment overrides)

Which mode is in force (`off | first | after:SECONDS`):

1. the `--judge` option of `ask_user.py`;
2. else the environment variable `ASK_USER_JUDGE`, when it is set (not empty) **in the process that asks**: for the pi tool this is the pi process. The shell of an operator is another process: an `export ASK_USER_JUDGE=first` there never reached the pi tool (EMU-TOUR3, 2026-12-12: the form was shown to an absent user);
3. else `mode` of the device class in `phone/tools/judge-policy.json`: **fake and emulator `first`, phone `after:90`** (a class without `mode`, a broken file: `off`).

The device class follows the device that gets the input, the same rule as the pre-touch policy: the pi tool takes the optional parameter `serial` (pass `emulator-5554` when you work on the emulator), `ask_user.py` takes `--serial`; else `TOS_SERIAL` of the process; `TOS_FAKE_SESSION` is the fake phone; no serial is a phone; a serial that differs from `TOS_SERIAL` is a phone. The form's last line and the stderr line of `ask_user.py` (`Judge mode: first (emulator class; ...)`) say which mode is in force and why; the `provisional` JSON and the text for the operator carry the same line. `python phone/tools/judge_policy.py --mode [--class C] [--serial S]` and `pane_answer.py judge-mode [--serial S]` print it. The mode never changes what counts (that is `use` / `models` / `states` of the same file).


| value | pi tool `ask_user` | `ask_user.py --wait` |
|---|---|---|
| `off` | the form, as before | as before |
| `first` | the judge answers at once; when the answer COUNTS on this device (see below) no form is shown. A judge `unknown`, or an answer that does not count (a real phone, a low confidence, another model), is stored for the user to confirm and the form is shown (as today). | the judge answers at once; JSON `status: provisional`, exit **3** |
| `after:N` | the form with an IDLE timer: the first key press of the user stops it for good (a half-filled form is never taken away); when nobody touched the form in N seconds, the judge answers. A judge `unknown` or a non-counting answer shows the form again, without a timer. | waits N seconds, then the judge; `unknown` goes on waiting for the rest of `--timeout` (exit 2 at the end) |

A wrong value in the option or in the environment means `off` with a warning (no fall back to the policy). `off` switches only the ask flow: `judge.py ask --store` and `pane_answer.py judge` still store provisional answers, and stored ones keep counting wherever the policy says so: on the emulator and the fake phone, and on the real phone for a plain `normal` answer with the right colour. The form-first rule of `after:90` belongs to the ask flow, not to the gate: on a phone never run `pane_answer.py judge` or `judge.py ask --store` yourself (SKILL rule 4); only `use: false` in the policy stops stored answers from counting on the phone. The model is `ASK_USER_JUDGE_MODEL` (default `anthropic/claude-opus-5-5`). `ask_user` has an optional `enemy_skill` text for the wave. The tool text for the operator says PROVISIONAL, says that it is not the user's answer, and says what the policy lets it do.

## What a provisional answer may open

`phone/tools/judge-policy.json`, read by the pre-touch checks (`known_states.KnownStates` for `special_cells.PreTouch` and `turn.py`, and `board_answers.recent`):

- Device class: `fake` (TOS_FAKE_SESSION), `emulator` (serial `emulator-N`), `phone` (everything else, also when no device is known).
- Only the models listed under `models` in the policy may count, each with its own threshold (both benchmarked models, **0.85**); an answer of any other model never counts (round 2).
- `fake` and `emulator`: a provisional answer of a listed model at or above its threshold counts like a user answer. `phone`: **since 2026-12-12 only the state `normal`** (see "The judge on the real phone" below). One switch (`phone.use`), set by the commander after the user approved it, and then only for the states in `phone.states` and only with the colour check (`phone.reader_colour`); `use: true` without a list or without the colour check is refused.
- A judge `unknown`, a type `unknown` (without the state hidden), a confidence below the threshold, a status `wrong` / `confirmed`, a broken or unreadable policy file: nothing counts (fails closed). A user answer for the same cell always wins, in any order of time: for the same crop pixels, for the same cell later than the judge answered, and (work order 79 round 3, strict) for the same cell of the same run folder with any pixels, whatever the kind of the user's row (rune answer of any state or handling, held, free text); a held user answer blocks the cell for the judge too. A `wrong` verdict stops every record for the same rune (same pixels, or same cell of the same run, same type and states). The judge is not asked in these cases (no model call): the form stays with the user.
- A provisional answer opens rules and covers cells. It never teaches: its crop is not an exemplar. It never changes what the user's answers say: a provisional answer that disagrees with a saved answer (the same pixels with another type or states, the same type and states with another handling) or with an earlier provisional one is dropped with one line (round 2).
- The device class follows the device that gets the input: the serial given to the tool (`freeze_live.py --serial`) or else `TOS_SERIAL`; `ANDROID_SERIAL` is not read; a given serial that differs from `TOS_SERIAL` is a phone; no serial is a phone. Limit: adb names any device on a local port 5555 to 5585 `emulator-N`, so a real phone behind a localhost tunnel would count as an emulator.
- Every use prints one line (`PROVISIONAL judge answer used (<class>): item ... confidence ... NOT confirmed by the user; ...`), is added to `pre.notes` (so `actions.log` has it) and is logged in `review/provisional-use.jsonl` with the run folder and the turn (`TOS_JUDGE_RUN` / `TOS_JUDGE_TURN`, set by `turn.py`; the reference frame in `drag.py`). Under the eval marker the log goes to the temp folder (`tos-judge-provisional-use.jsonl`), because the real store is not written.

## The user confirms

- pi tool: `ask_user` with `cell: "confirm"` (no frame): each provisional answer with its picture (inline image or half blocks): `c` correct, `w` wrong (then the normal form), `s` skip, `o` open the crop, Esc stop.
- Terminal: `python phone/tools/ask_user.py confirm` (the crop is drawn in block characters, `phone/tools/blocks.py`); `--list` prints JSON; `--key ID --verdict wrong|skip --stamp TIME [--base --states --handling]` does one without a terminal. **Correct exists only in the terminal dialog, and only on a real terminal** (not a pipe); no flag turns a judge answer into the user's answer. In the pane, `c` and `w` need Enter as a second step; `pane_answer.py confirm --verdict correct` needs `--channel pane|page|terminal` (written into the remark) and the stamp. An agent never runs `confirm` itself (SKILL.md); this cannot be enforced against a shell, so the channel in the remark is the trace.
- A verdict is about the answer the user saw: it carries the record `stamp` (its time); a record that changed meanwhile (another model, another enemy skill text) is refused. Every confirm view shows the text the judge was told (the enemy skill text, or "only the pictures and the fixed rules").
- Review page: `http://127.0.0.1:8765/provisional` (the link "Judge answers to confirm (N)" is in every page; the item page shows a banner).
- **Correct** becomes a user answer through `pane_answer.save` (`human_label`, then `learn.py`): it trains now. **Wrong** is final (round 2): the item takes no new provisional answer, not from the judge and not from its cache (`rejected`), and the confirm flow in the pane shows the normal form with the judge off. It stops the answer at once and writes every move that used it (run folder, turn, time) to `review/provisional-flagged.jsonl`; read it with `python phone/tools/judge.py flagged`. Then the normal form follows. A user answer given in any other way settles the provisional answer too (`review_queue.human_label` calls `judge_store.reconcile`): same answer = confirmed, another = wrong (and flagged).
- `python phone/tools/judge.py pending` lists what waits. `python phone/tools/judge_policy.py --class phone` shows the effective policy.

## Benchmark (the user's own answers as ground truth)

95 rune answers of the user (`labels.csv`, `who == user`; the work order said about 130; held rows: 0, quarantined rows: 0, changed frames: 0). Each was judged from its crop, the board, the leave-one-out sheet (the sheet never shows the judged crop, and the saved example of the archive is left out when its pixels are the same) and the hints. The full report with all numbers is [judge-benchmark.md](judge-benchmark.md); results and every raw reply are in `phone/tools/fixtures/judge-benchmark/` (re-run: `python phone/tools/judge.py benchmark --review <main>/phone/datasets/review --models anthropic/claude-opus-5-5 anthropic/claude-fable-5-2`; the answers are cached per model and crop hash, so a repeat costs nothing).

| | claude-opus-5-5 | claude-fable-5-2 |
|---|---|---|
| type right | 93 / 95 | 94 / 95 |
| states right | 91 / 95 | 92 / 95 |
| both right | **90 / 95** | **91 / 95** |
| `unknown` | 1 | 0 |
| wrong with confidence 0.80 or more | **0** | 1 (0.80) |
| lowest threshold with no wrong answer at or above it | 0.80 (83 answered) | 0.85 (80 answered) |
| cost, tokens in (with cache) / out | $4.57, 533,366 / 15,055 | $11.18, 533,374 / 10,251 |
| per answer | $0.048, 4.8 s wall (3.5 s model) | $0.118, 4.1 s wall (2.9 s model) |

By state (user's answer; both models): `normal` 71 of 71 right; `enhanced` 10 of 12; `sticky` 5 of 6 (opus, one `unknown`) and 6 of 6 (fable); `iced` 1 of 2; `weathered`, `end`, `go` 1 of 1; `locked` 0 of 1. No special rune (24 rows) was ever called `normal` by either model. Handling agrees on 74 of 95: every difference is a row where the user's old answer said handling `unknown` for a plain rune (informational; it is not scored).

The misses (5 rows): two rows where both models also saw a purple Pandora skull (`disaster_mark`) that the user's answer does not list (the crop shows it: probably an incomplete answer); one row labelled `light:enhanced` that shows a heart (both models say heart); one `locked` wood rune (n = 1, both models fail); one sticky heart that opus refused (`unknown`). I did not change the user's answers: the numbers above count these rows as the judge's errors.

Limits of the benchmark (review round 1): the leave-one-out works on exact pixels, so a near-identical crop of the same rune from a neighbouring frame can still be the sheet example for its state; the sheet also shows the tiles `New`, `Shield (old label)` and `Elf mark`, which the prompt does not offer (the `New` tile is a crop of the user's free-text sticky answers), and its state examples come from the user's other answers, also later ones; the threshold was chosen on the same 95 rows; a state without any example is never tested. Rows with the same pixels were sometimes asked twice (3 workers, no lock per crop): the report's cost misses about one call per model (about $0.05 and $0.12), no right/wrong count changes, and the cache holds the later reply. The numbers were not recomputed after the round 2 fixes (they do not touch the prompt, the pictures or the cache).

### Recommendation

- **Model: `claude-opus-5-5`, threshold 0.85.** It is as good as fable on this set (90 vs 91 of 95), 2.4 times cheaper, and had no wrong answer at 0.80 or more. Fable had one confident wrong answer (0.80). At 0.85 opus answers 77 of 95 rows, all right. The policy file uses 0.85 (one step above the first threshold without a wrong answer, as a margin).
- **Emulator and fake phone: use it.** Counts at 0.85 and above.
- **Real phone: the state `normal` only (user approval 2026-12-12, see below).** The benchmark view that led to this:  Neither model is good enough for `enhanced` (2 of 12 wrong), `iced`, `locked` (1 of 2 and 0 of 1) and the others have fewer than 10 samples (`sticky` 6, the rest 1 or 2): no result about them is evidence. Only `normal` has the numbers (71 of 71 right at every threshold, both models; no special rune was called normal). With 71 clean rows the 95 % upper bound of the error rate is still about 4 % (3 / 71), and the benchmark rows are the plain runes of the first sessions: an easy sample. The commander switched it on for `normal` after the user's approval; the rest of this paragraph is the reason why nothing else may be.
- The benchmark is small and dominated by `normal`. More user answers for the rare states (and the three doubtful rows above) would change the numbers: re-run the benchmark after.

## The judge on the real phone (work order 79 addendum, user approval 2026-12-12)

User, 2026-12-12: **"can we make judge online for real phone also?"** The commander's decision inside the design of work order 76 (one switch, only the states that the benchmark shows safe): `phone: {"use": true, "states": ["normal"], "mode": "after:90", "reader_colour": true}` in `judge-policy.json`. `emulator` and `fake` are unchanged. `normal` is the only state with a benchmark: 71 of 71 right (95 % upper bound of the error about 4 %), no special rune was ever called normal. Every other state waits for the user as before.

- **Ask mode `after:90`.** The pane form is shown first; the first key press of the user stops the timer for good (a half-filled form is never taken away); after 90 idle seconds the judge answers. `ask_user.py --wait` waits 90 s, then asks the judge. A judge `unknown` or an answer that does not count shows the form again without a timer.
- **What counts on the phone.** ALL of: the model is listed; the confidence is at or above its threshold (0.85); the state is exactly `normal` (no other state, no combination); the rune type is one of the six colours and the handling is `normal (no special rule)`; and the colour of the judge is the colour that the reader sees in the cell (`phone/tools/cell_colour.py`, the hue rule of `marks.base_colour`: on the 71 benchmark rows with the state normal it agrees 71 of 71). Another colour, or a cell in which the reader sees no clear colour: it does not count, the answer is stored for confirmation, and the form stays. `judge_store.decide` applies the policy and the colour check in one place for the pre-touch checks, for `board_answers.recent` and for the verdict of the ask flow (so a form is never dismissed for an answer that the pre-touch would refuse).
- **Everything else waits for the user**: enhanced, iced, frozen, sticky, shield (blessed), shot, marks, position, weathered, locked, hidden and any other state, `unknown`, a decision, a card name, a question with a text. The judge answer is only stored for his confirmation. The tests pin this for every state of `review_queue.STATES` (`test_judge_79_phone.py`).
- **Trace of every use on the phone.** Each use prints `PROVISIONAL judge answer used (phone): ...`, is added to the notes of the pre-touch (`actions.log` of the turn: `drag.py` writes `pre.notes`) or to the cell rules of the turn (rule b), and is appended to `review/provisional-use.jsonl` with the run and the turn. The STATUS line of a turn that used n answers ends with `judge_used=n`. `python phone/tools/judge.py pending` lists the answers that wait for the user, each with the number of moves that used it; when the user says `wrong`, `python phone/tools/judge.py flagged` lists the moves to look at (run, turn, time).
- To switch it off again: set `phone` to `{"use": false, "mode": "off"}`.

**Round 3 (review 79 round 2).** The rule "the user's answer wins" no longer depends on the crop pixels or on the order of time: `judge_store.cell_of` (run folder, column, row) names the same cell of the same run, and `pixel_block`, `provisional_entries`, `usable`, `siblings` and `reconcile` use it next to the pixels (a second capture of a board usually has other pixels). `reconcile` settles its own record first, confirms a sibling with the same answer (it leaves `pending`), and a use is flagged once. Only items of kind `cells` count (a card name at a grid position says nothing about a rune cell).

**Round 2 (review 79 round 1).** The user's verdict settles the RUNE, not one capture of it. (M1) `judge_store.provisional_entries` (the one entry of `known_states` and `board_answers.recent`) leaves out, with one line, a provisional answer when the user answered the same crop pixels or the same cell later than the judge answered, in ANY way (any state, any handling, also on hold); `reconcile` settles the records of other items with the same pixels and another answer as `wrong`. (M2) `mark_wrong` also stops the sibling records (same pixels, same type and states) and flags their uses; `usable()` leaves a record out when a `wrong` record with the same pixels, type and states exists. (L4) `ask_user.py --wait` with `after:N` asks the judge only after the full N seconds; a shorter `--timeout` ends in exit 2 without a judge. Known limit (review 79 L1): the pre-touch gate `covered` reads crop pixels without an age limit, so a provisional `normal` answer also covers identical pixels in a later board until the user settles it. Number behind the approval (review 79 L9): 71 of 71 `normal` rows are right (95 % upper bound of the error about 4 %); the error that could cause a wrong move is the other direction, a SPECIAL rune called `normal` at 0.85 or more: 0 of 24 special rows, 95 % upper bound about 12 %, and on the phone a question is asked mostly for cells that the reader flagged.

## Work order 79: follow-ups of the first emulator use

**Where a provisional answer is read (the ONE gate).** Every check "is there an answer for this state" goes through `known_states.KnownStates` (`kind_handling`, `covered`, `lookup`) or `board_answers.recent`; both take a provisional answer only through `judge_store.current` -> `judge_policy.decide` (device class, model, threshold). Before work order 79 the two checks `iced_answered` and `position_answered` (`PreTouch._user_kind_handling`) built `KnownStates(provisional=None)`: on the emulator a counting answer for `position` still ended in `position_answer_missing` (EMU-TOUR3). Now:

| Check | Called from | Reads |
|---|---|---|
| `special_cells.position_answered(review, serial)` | `turn.require_answered('position')`, `turn.info_marks` | `PreTouch(...)._user_kind_handling` = `KnownStates.kind_handling('position')` (gate; was: user only) |
| `special_cells.iced_answered(review, serial)` | `turn.require_answered('iced')`, `turn.iced_cells` | the same, state `iced` (gate; was: user only) |
| `special_cells.frozen_answered(review, serial)` | `turn.frozen_marks` | the same, state `frozen` (gate; was already) |
| `special_cells.blessed_answered(review, serial)` | `turn.shield_marks` | the same, state `blessed` (gate; was already) |
| `PreTouch._kind_answer(state, ...)` | sticky, shot (stop cells), frozen, blessed, thorn in `PreTouch.preflight` | `KnownStates.kind_handling` (gate) |
| `PreTouch._iced`, `PreTouch._position` | the pre-touch | `_user_kind_handling` (gate, as above) |
| `PreTouch._require` (cells the reader calls unknown or special; enhanced runes of `freeze_live`) | `drag.py`, `freeze_live.py --serial` | `KnownStates.covered` (gate) |
| `turn.ordinary` rule b, `turn.enhanced_marks` | the turn | `board_answers.recent` / `match` (gate) |
| exemplars of the kinds and of enhanced runes | `state_kinds.Exemplars`, `enhanced.py` | `KnownStates.exemplars*`: the user's crops only, **never** a provisional answer (it never teaches) |

On a real phone only a plain `normal` answer with the right colour can count (see above); every other check reads the user's answers only. The module functions take an optional `serial`; without it the class comes from `TOS_SERIAL`, as before. Test: `test_judge_79.OneGate` (every check, every class, below the threshold, another model, a wrong answer).

**Review 76 round 2, M1 (fixed).** `judge_store.pixel_block` reads the PIXELS, not only the item: (a) the user answered another item with the same crop pixels: that answer covers them and the judge is not asked (no model call); (b) the user called an answer wrong for an item with the same crop pixels: the same type and states do not come back from the cache for a new item (`rejected`; another answer is allowed). `judge_store.put` refuses both.

**Review 76 round 2, M2 (fixed).** (a) A provisional answer for another type with another handling for the same single state (not `normal`) is dropped with the usual line, also against a provisional answer accepted earlier; the user's kind stays and the text no longer blames the user's answers. (b) `board_answers.recent`: for a cell with a user answer and a provisional answer (another capture of the unchanged board is another item) the user's answer is kept and the provisional one is dropped, with one line when it disagrees.

## Files

`judge.py` (prompt, pi call, cache, benchmark, CLI), `judge_store.py` (provisional store, uses, flagged list, reconcile), `judge_policy.py` and `judge-policy.json`, `blocks.py` (block pictures), `pane_answer.py judge|pending|confirm`, `ask_user.py` (modes, `confirm`), `.pi/extensions/ask-user` (modes, confirm view), `review_ui.py` (`/provisional`), tests `test_judge.py`, `test-logic.js`, `test-form.js`.
