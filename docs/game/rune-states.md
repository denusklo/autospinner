# Rune states: facts from the user

Source for the texts in the pane form and on the review page: `phone/tools/state_examples.py` (hints, titles, captions). This file keeps the facts and who gave them. Answers of the user on 2026-12-09 (work order 50, Addendum 3) after looking at the saved example pictures (`phone/tools/fixtures/review-states`).

- **States can stack.** One rune can carry several states at once; tick every state the rune shows. "normal" means no state: it is dropped when another state is ticked.
- **Hurricane.** The saved picture is right, but it ALSO shows thorn, because hurricane and thorn were on the rune at the same time and overlap. Caption: "example also carries thorn". A clean hurricane example is still needed.
- **Puzzle outline.** The saved picture is acceptable. A puzzle is not about one rune: the outline spans several cells. Tick this state for a cell inside the outlined shape; the shape is read from the whole board.
- **Iced and Frozen are different states.**
  - ICED: the rune CAN be dissolved.
  - FROZEN: the rune CANNOT be dissolved. It has 3 levels; each level has a different shape and colour. After each turn the level drops by one, so the rune can be dissolved only after 3 turns (from level 3).
  - The form offers an optional frozen level (level 1 / 2 / 3 / not sure), stored with the answer in the column `extra`. Training keeps ONE class `frozen` until examples of each level exist.
- **Briar.** The mark of briar is the dark faded ring. The elf mark in the corner of the saved example is a different attribute: a race rune (種族符石).
- **Race rune (種族符石), state `race_mark`.** Every race has its own race rune mark: 神族, 魔族, 人類, 獸類, 龍類, 妖精類, 機械族. We only have an example for the elf mark (妖精類). The form offers an optional race (or "not sure"), stored in `extra`; training keeps ONE class `race_mark`.
  - Old labels: `elf_mark` stays a valid stored state and is not rewritten. Read it as `race_mark` with race 妖精類 (`review_queue.legacy_view`; the form opens an old `elf_mark` answer that way; the elf example picture shows under Race rune).
- **Black and white (黑白符石), state `monochrome`.** The colour is gone but the symbol is visible: the rune type is read from the symbol.
- **Hidden (question mark).** The type cannot be known: the answer is type unknown; a route may only guess. There is no example picture until a real question-mark crop is verified by the user.

- **A touch ends the move (shot rows, sticky runes; relic 多重分裂, 2026-12-10, work order 61).** A cell the finger touches ends the move at once, and the swap that entered it counts. The solver flag `TOUCH_ENDS` (board suffix `s`, `--stop-rows`, `--stop-cell`) lets a route END on such a cell and never pass through or start on one. Relic wave 6 bar 2 needed exactly 23 runes: 22 is the most inside rows 1 to 3, 23 comes only from a last step into a shot cell.
- **Enhanced runes (white sparkle).** They play as their colour; the mark belongs to the rune and travels with it. The reader knows enhanced Water, Fire, Light, Dark and Heart by colour signature, never enhanced Wood (mark it by hand: `--enhanced-cell`). Enemy skill 3233 wants an enhanced rune of each of the five colours in the first batch: `--first-wave-have-enhanced`.

Open work for these facts: [backlog.md](backlog.md), entry B2.
