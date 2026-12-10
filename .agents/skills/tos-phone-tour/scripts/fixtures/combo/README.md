# Combo counter fixtures (work order 66)

`digit-*.png`: grey templates of one settled digit of the gold combo counter (`combo.py`). `make_combo_templates.py` cuts them again from the recorded turns (`--check` compares). Each one is a crop of the counter area (frame 540x1170, x 170 to 540, y 900 to 1070):

| template | source (under `phone/screenshots`) | frame |
|---|---|---|
| 0, 1 (tens digit) | `arena-1209/v1.mp4` | 669 |
| 1b (single 1) | `arena-1209/c2b.mp4` | 998 |
| 2, 3 | `arena-1209/u4.mp4` | 691, 709 |
| 4, 5, 6, 7, 8, 9 | `arena-1209/u3.mp4`, `t5.mp4`, `v4.mp4`, `t6.mp4`, `y6.mp4`, `u1.mp4` | 632, 658, 789, 728, 619, 589 |
| 3b, 4b | `20260711-224316_after-spin.png`, `20260711-231911_after-spin.png` | full-size captures |
| 6b, 7b | `relics-20261204-1121/rank1/w4-observed.png`, `arena-run-20261203-193524/b3/wood-post.png` | full-size captures |

`b` = a second look of the same digit (the first look of a digit drops in and tilts for about 10 frames; a crisp capture of a settled digit scores higher).

`frames/`: counter areas that the tests read. `v<N>-...png` shows the number N, `none-...png` shows no counter. Sources: `arena-1209/u4.mp4`, `v1.mp4`, `y2.mp4`, `c2b.mp4` (other frames than the templates, except the `real` ones) and the four full-size captures above.
