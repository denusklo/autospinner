"""The colour of a plain rune read from its pixels (work order 79). Read-only, no device access.

Why: on a real phone a judge answer may count only for the state `normal`, and only when the judge's colour agrees with what the reader sees in the
cell (judge-policy.json, `reader_colour`). This is the same hue rule as `marks.base_colour` of the tour scripts (median hue of the saturated, not too
bright pixels of the central disc; the portable scripts copy only some modules, so the rule is repeated here and a test compares both). It never
guesses: a cell without enough saturated pixels, or with a hue between the colours, has no colour (None) and so no agreement.
"""
import cv2
import numpy as np

CELL = 90
BANDS = (('light', 14, 36), ('wood', 37, 88), ('water', 89, 122), ('dark', 123, 156), ('heart', 157, 176))   # hue (OpenCV 0-179); fire wraps: <= 13 or >= 177
MIN_PIXELS = 150
_yy, _xx = np.mgrid[:CELL, :CELL]
_DISC = np.hypot(_yy - CELL / 2, _xx - CELL / 2) <= 30


def colour_of(cell):
    """'fire', 'water', 'wood', 'light', 'dark', 'heart' or None for a BGR cell (180x180 review crop or 90x90 cell)."""
    if cell is None or cell.ndim != 3 or cell.shape[2] != 3 or cell.shape[0] != cell.shape[1]:
        return None
    if cell.shape[0] != CELL:
        cell = cv2.resize(cell, (CELL, CELL), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    mask = _DISC & (s >= 70) & (v >= 80) & (v <= 235)
    if int(mask.sum()) < MIN_PIXELS:
        return None
    hue = int(np.median(h[mask]))
    for name, low, high in BANDS:
        if low <= hue <= high:
            return name
    return 'fire' if (hue <= 13 or hue >= 177) else None
