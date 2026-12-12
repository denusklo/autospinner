# Judge benchmark (work order 76)

Ground truth: the user's own rune answers (labels.csv, who user). Each answer is judged from its crop, the board, the sheet of examples (leave-one-out: the sheet never shows the judged crop) and the state hints, without the user's answer.

Rows judged per model: 95. Skipped: 0 .

| model | n | type | state | both | unknown | invalid | errors | handling (info) | cost | s per answer (wall / model) | tokens in / out |
|---|---|---|---|---|---|---|---|---|---|---|---|
| anthropic/claude-fable-5-2 | 95 | 94/95 = 99% | 92/95 = 97% | 91/95 = 96% | 0 | 0 | 0 | 74/95 = 78% | $11.18 | 4.1 / 2.9 | 533374 / 10251 |
| anthropic/claude-opus-5-5 | 95 | 93/95 = 98% | 91/95 = 96% | 90/95 = 95% | 1 | 0 | 0 | 74/95 = 78% | $4.57 | 4.8 / 3.5 | 533366 / 15055 |

The columns type, state and both count a row as right only when the judge answered and agreed with the user. `unknown` is a refusal: it is not an error.

## anthropic/claude-fable-5-2

### By state of the user's answer (a multi-state answer counts in each of its states)

| state | n | answered | unknown | type | state | both |
|---|---|---|---|---|---|---|
| normal | 71 | 71 | 0 | 71 | 71 | 71 |
| enhanced | 12 | 12 | 0 | 11 | 11 | 10 |
| sticky | 6 | 6 | 0 | 6 | 6 | 6 |
| iced | 2 | 2 | 0 | 2 | 1 | 1 |
| weathered | 1 | 1 | 0 | 1 | 1 | 1 |
| end | 1 | 1 | 0 | 1 | 1 | 1 |
| locked | 1 | 1 | 0 | 1 | 0 | 0 |
| go | 1 | 1 | 0 | 1 | 1 | 1 |

### Confidence threshold (answers at or above it: how many, how many exactly right, how many wrong)

| threshold | answered | right | wrong |
|---|---|---|---|
| 0.50 | 95 | 91 | 4 |
| 0.60 | 94 | 91 | 3 |
| 0.70 | 88 | 86 | 2 |
| 0.80 | 87 | 86 | 1 |
| 0.85 | 80 | 80 | 0 |
| 0.90 | 78 | 78 | 0 |
| 0.95 | 0 | 0 | 0 |
| 0.98 | 0 | 0 | 0 |

### Confidently WRONG (confidence 0.80 or more): 1

- 0.80 truth `light:enhanced` judge `heart:enhanced`: A heart rune with a bright white glowing body and highlighted heart symbol, brighter than the plain heart runes on the board, with no other mark. (C:\Projects\autospinner\phone\datasets\review\items\3fc2e938761929a3735fce24b825d8a23309452e8d947ce4313f7b42c3bf6cb4\crop.png)

## anthropic/claude-opus-5-5

### By state of the user's answer (a multi-state answer counts in each of its states)

| state | n | answered | unknown | type | state | both |
|---|---|---|---|---|---|---|
| normal | 71 | 71 | 0 | 71 | 71 | 71 |
| enhanced | 12 | 12 | 0 | 11 | 11 | 10 |
| sticky | 6 | 5 | 1 | 5 | 5 | 5 |
| iced | 2 | 2 | 0 | 2 | 1 | 1 |
| weathered | 1 | 1 | 0 | 1 | 1 | 1 |
| end | 1 | 1 | 0 | 1 | 1 | 1 |
| locked | 1 | 1 | 0 | 1 | 0 | 0 |
| go | 1 | 1 | 0 | 1 | 1 | 1 |

### Confidence threshold (answers at or above it: how many, how many exactly right, how many wrong)

| threshold | answered | right | wrong |
|---|---|---|---|
| 0.50 | 94 | 90 | 4 |
| 0.60 | 90 | 88 | 2 |
| 0.70 | 88 | 86 | 2 |
| 0.80 | 83 | 83 | 0 |
| 0.85 | 77 | 77 | 0 |
| 0.90 | 56 | 56 | 0 |
| 0.95 | 0 | 0 | 0 |
| 0.98 | 0 | 0 | 0 |

### Confidently WRONG (confidence 0.80 or more): 0


## Numbers behind the recommendation

- anthropic/claude-fable-5-2: lowest threshold with no wrong answer at or above it: 0.85; it keeps 80 of 95 rows.
- anthropic/claude-opus-5-5: lowest threshold with no wrong answer at or above it: 0.8; it keeps 83 of 95 rows.
