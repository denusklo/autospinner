# Judge model: it answers rune questions first, the user confirms later (work order 76)

Why: the operator stops at every `ask_user` question until the user answers. When the user is away, the run stalls for hours (arena battle 5 stayed open three hours on 2026-12-09). User request, 2026-12-12: "instead of waiting for my answer, can we have an agent (opus 5.5 or fable 5.2) to answer? then ask me correct or not?"

## What it is

- A judge model reads the rune from the crop, the whole board (the rune boxed in red), the sheet of all types and states with their names (`state_examples.py --sheet`), the state hints and, when given, the enemy skill text. It answers JSON: type, states, handling, confidence 0 to 1, a reason of one sentence, or `unknown`. `unknown` is the right answer when the picture does not decide it. It must never infer an answer from what would be convenient for the move. Code: `phone/tools/judge.py` (a headless `pi -p --mode json --no-tools` call per question).
- Its answer is **PROVISIONAL**. It is stored in `review/provisional.jsonl` (`judge_store.py`), never in `labels.csv`. Every reader that trains or teaches (`learn.py`, `labelled.persist`, `retrain.py`, `state_examples.py`, the exemplars of `known_states.py`) reads `labels.csv` and takes rows with `who == user`. None of them opens the provisional file (`test_judge.Wiring` checks this). So a provisional answer never trains the classifier and is never an exemplar, by construction and not by a hold list. `who` is `judge:<model>`; confidence and reason are stored with it.
- A decision, a card name and a rune question with a free text are never judged (stricter than the work order asked: a judge decision would bypass the policy below). `judge.py ask --question` exists but is advisory only and is never stored.

## Modes (environment `ASK_USER_JUDGE`, default `off`)

| value | pi tool `ask_user` | `ask_user.py --wait` |
|---|---|---|
| `off` | the form, as before | as before |
| `first` | the judge answers at once; no form is shown. A judge `unknown` shows the form (as today). | the judge answers at once; JSON `status: provisional`, exit **3** |
| `after:N` | the form for N seconds; when nobody answers, the judge answers. A judge `unknown` shows the form again, without a timer. | waits N seconds, then the judge; `unknown` goes on waiting for the rest of `--timeout` (exit 2 at the end) |

A wrong value means `off` with a warning. The model is `ASK_USER_JUDGE_MODEL` (default `anthropic/claude-opus-5-5`). `ask_user` has an optional `enemy_skill` text for the wave. The tool text for the operator says PROVISIONAL, says that it is not the user's answer, and says what the policy lets it do.

## What a provisional answer may open

`phone/tools/judge-policy.json`, read by the pre-touch checks (`known_states.KnownStates` for `special_cells.PreTouch` and `turn.py`, and `board_answers.recent`):

- Device class: `fake` (TOS_FAKE_SESSION), `emulator` (serial `emulator-N`), `phone` (everything else, also when no device is known).
- `fake` and `emulator`: a provisional answer at or above the threshold (**0.85**) counts like a user answer. `phone`: **default none**. One switch (`phone.use`), set by the commander after the user approved it, and then only for the states in `phone.states`. The benchmark shows only **`normal`** as safe (see below); `use: true` without a list is refused.
- A judge `unknown`, a type `unknown` (without the state hidden), a confidence below the threshold, a status `wrong` / `confirmed`, a broken or unreadable policy file: nothing counts (fails closed). A user answer for the same cell always wins; a held user answer blocks the cell for the judge too.
- A provisional answer opens rules and covers cells. It never teaches: its crop is not an exemplar.
- Every use prints one line (`PROVISIONAL judge answer used (<class>): item ... confidence ... NOT confirmed by the user; ...`), is added to `pre.notes` (so `actions.log` has it) and is logged in `review/provisional-use.jsonl` with the run folder and the turn (`TOS_JUDGE_RUN` / `TOS_JUDGE_TURN`, set by `turn.py`; the reference frame in `drag.py`). Under the eval marker the log goes to the temp folder (`tos-judge-provisional-use.jsonl`), because the real store is not written.

## The user confirms

- pi tool: `ask_user` with `cell: "confirm"` (no frame): each provisional answer with its picture (inline image or half blocks): `c` correct, `w` wrong (then the normal form), `s` skip, `o` open the crop, Esc stop.
- Terminal: `python phone/tools/ask_user.py confirm` (the crop is drawn in block characters, `phone/tools/blocks.py`); `--list` prints JSON; `--key ID --verdict correct|wrong|skip [--base --states --handling]` does one without a terminal.
- Review page: `http://127.0.0.1:8765/provisional` (the link "Judge answers to confirm (N)" is in every page; the item page shows a banner).
- **Correct** becomes a user answer through `pane_answer.save` (`human_label`, then `learn.py`): it trains now. **Wrong** stops the answer at once and writes every move that used it (run folder, turn, time) to `review/provisional-flagged.jsonl`; read it with `python phone/tools/judge.py flagged`. Then the normal form follows. A user answer given in any other way settles the provisional answer too (`review_queue.human_label` calls `judge_store.reconcile`): same answer = confirmed, another = wrong (and flagged).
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

### Recommendation

- **Model: `claude-opus-5-5`, threshold 0.85.** It is as good as fable on this set (90 vs 91 of 95), 2.4 times cheaper, and had no wrong answer at 0.80 or more. Fable had one confident wrong answer (0.80). At 0.85 opus answers 77 of 95 rows, all right. The policy file uses 0.85 (one step above the first threshold without a wrong answer, as a margin).
- **Emulator and fake phone: use it.** Counts at 0.85 and above.
- **Real phone: not for any state yet.** Neither model is good enough for `enhanced` (2 of 12 wrong), `iced`, `locked` (1 of 2 and 0 of 1) and the others have fewer than 10 samples (`sticky` 6, the rest 1 or 2): no result about them is evidence. Only `normal` has the numbers (71 of 71 right at every threshold, both models; no special rune was called normal). With 71 clean rows the 95 % upper bound of the error rate is still about 4 % (3 / 71), and the benchmark rows are the plain runes of the first sessions: an easy sample. So the switch stays off. If the user approves it, set `classes.phone` to `{"use": true, "states": ["normal"]}` and nothing else.
- The benchmark is small and dominated by `normal`. More user answers for the rare states (and the three doubtful rows above) would change the numbers: re-run the benchmark after.

## Files

`judge.py` (prompt, pi call, cache, benchmark, CLI), `judge_store.py` (provisional store, uses, flagged list, reconcile), `judge_policy.py` and `judge-policy.json`, `blocks.py` (block pictures), `pane_answer.py judge|pending|confirm`, `ask_user.py` (modes, `confirm`), `.pi/extensions/ask-user` (modes, confirm view), `review_ui.py` (`/provisional`), tests `test_judge.py`, `test-logic.js`, `test-form.js`.
