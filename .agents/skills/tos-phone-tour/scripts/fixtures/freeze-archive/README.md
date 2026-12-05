# Freeze probe archive fixtures

## Weather color crops

`cursor-color.png`, `w4-color.png`, and `w7-color.png` contain the native center pixels from the archived board cells. Each PNG contains two 5×6 grids. The upper grid is the pre-move image. The lower grid is the frozen image. Each tile is the central 120×120 pixels of a 180×180 cell. No image was resized. Source folders below are relative to `phone/screenshots/`.

| Case | Source folder | Upper image | Lower image |
|---|---|---|---|
| `cursor` | `freeze-20261204-130940` | `probe-pre.png` | `probe-frozen.png` |
| `w4` | `probe-stage-20261204-1416/w4` | `probe-pre.png` | `probe-frozen-1.png` |
| `w7` | `probe204b-20261204-2209/w7` | `probe-pre.png` | `probe-frozen-1.png` |

Only the tests read `cursor.png`, `w4.png`, and `w7.png`. These monochrome images give the expected mask for every saved pixel. The detector reads the color PNGs instead.

## Reveal and orb cases

`285-neighbors-v1.npz` is a test fixture for the 30 cells in `285-board.png`, not a model for other boards. It contains only the base labels and feature vectors from the nearest training examples. The feature extractor is `phone/tools/train_cell_classifier.py:features`. The tests do not require the original dataset.

Source: `phone/datasets/cells/models/v1/model.npz`, SHA-256 `f96b6c92ca5020747f33d08bd6f12c4b70b765247b89c798fcca48d0b6bdb100`. For each 32×32 BGR tile, the source row is the first minimum Euclidean distance to the tile's feature vector. The 27 distinct source rows, in source order, are:

```text
6 19 24 46 53 62 67 68 80 88 98 101 102 103 105 107 116 125 129 135 152 153 163 226 231 232 237
```

The fixture stores the corresponding `x` and `base` arrays without a type change. The archive command checks its SHA-256 before inference. A fixture mismatch stops the audit.

`w7-board.txt` and `703-board.txt` are copies of `probe204b-20261204-2209/w7/board.txt` and `probe703b-20261204-2133/orbs-board.txt` from `phone/screenshots/`. They are independent of the plan text. The 285 check compares the detected input table with the colors from the image instead. None of these files describes a current turn.
