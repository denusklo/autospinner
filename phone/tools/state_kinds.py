"""Recognise animated rune states by KIND, not by identical pixels (work order 62). Read-only, no device access.

Why: the glow of a sticky rune, the shield of a blessed (加護) rune and the beam over a shot row animate, so no two frames
show the same pixels and a per-pixel user answer ("no unique user answer for these pixels") can never match twice. The
user's answer for ONE such cell names the KIND. This module says, for a frame, which cells show which kind:

  sticky   glow haze over the symbol (a touch stops the move). Cell level: low saturation and a bright, flat centre
           (`haze`), the cell is not in a beam row and not a shield, and its look is close to an exemplar of sticky
           (the crops of the user's answers, plus the saved examples in fixtures/state-kinds).
  blessed  the glass shield sprite (加護; work order 74: ONE state with the old `shield`, user 2026-12-12 "the 2 shield are the same"). Cell level: the pale rim of the shield matches the template that is the
           median of the saved blessed crops (rim pixels outside the central symbol), and no pale pixels lie off the rim.
  frozen   (work order 73) the FULL ice crystal: white and deep-blue ice shards over the whole cell with a dark-blue rim; only a faint
           tint of the rune colour shows through (a frozen rune: it can be moved, it never dissolves, it blocks a line; user, 2026-12-09
           and 2026-12-12). The look does not animate. NOT frozen: a PARTLY iced rune (ice shards over the lower half, the coloured top
           of the rune still clear): the user labelled those cells `iced` (fire:iced and heart:iced, relics-20261204-1121/rank1/t2.png,
           2026-12-06, handling must clear), and an iced rune CAN be dissolved. Cell level, five numbers: on the lower LEFT part of the cell
           (rows 50-84, columns 8-45) the share of ice pixels (`ice`: S <= 110, V >= 170, B >= R-5), of blue shard pixels (`shard`:
           H 112-135, S >= 150, V >= 140), of deep-blue pixels (`deep`: H 112-135, S >= 190) and the mean Sobel gradient (`mag`: the
           shards make a very busy texture); and on the UPPER part (rows 6-33, columns 22-67) the share of ice pixels (`top`): a full
           crystal covers it (0.43-0.65), a partly iced rune does not (0.03-0.28).
  iced     (work order 77) the PARTLY iced rune: the same lower-part look as frozen (ice over the lower two thirds of the cell) but the upper
           part shows the rune (top < 0.36). User, 2026-12-12, shown the emulator frame fz01.png (six Light runes in the test stage, skill 凍結之光):
           "six Light runes with white ice crystals over the lower two-thirds, the yellow top still visible; the skill text says Light runes first
           become 凍結 and at the end of the turn get 冰封. My reading: this look is 凍結 = your 'iced' (can still dissolve); 冰封 is 'frozen'."
           User: "correct". So `iced` (凍結) dissolves like any rune and becomes `frozen` (冰封) at the end of the turn when it was not dissolved.
           Numbers: ice 0.48, shard 0.07-0.08, deep 0.07, texture 207-208, top 0.08 on all six fz01 cells (the saved crop iced-light.png of the
           phone has the same numbers: 0.47, 0.08, 0.07, 206, 0.08); the seven older crops (iced-*.png) pass the same lower limits with top
           0.03-0.28. Round 2 (review 77): a cell is CLEARLY iced only when every lower number is on the right side of its limit, `top` is at most 0.30 (ICED_TOP_MAX),
           the ice share of the middle rows 20-30 is at most 0.22 (iced 0.00-0.14, crystals 0.38-0.84) and the rune-colour share of the top region is at least 0.40
           (iced 0.45-0.89 over all base colours: Heart 0.51-0.58 with the pale pink counted, Water 0.45-0.49; crystals 0.14-0.39; work order 79). A cell with the lower look that is neither clearly iced nor clearly frozen (top 0.30 to 0.36, a dimmed crystal, a
           blend) is `unclear_ice`: confident, and every caller refuses it (turn.iced_cells, PreTouch._iced, STATUS `ice?@c,r`): a thawing frozen rune must never play
           as a plain rune. Frozen levels 2 and 1 were never captured.
  shot     a beam: a band of near-white lines that spans the whole board width (>= BEAM_FRACTION of every line, at least
           BEAM_LINES lines), with a green glow on both sides. Every cell of the row(s) it covers is a shot cell.

All numbers below were measured on the saved boards of 2026-12-09 and 2026-12-10 (arena-t1, arena-1209, relic-run:
711 boards, 21,330 cells; `python state_kinds.py --measure DIR...` prints them again). They are limits with a margin, not
fitted to the single best sample.

  sticky   20 sticky cells (2 cells x 10 frames, other animation phases): S_core 19-94 (limit 115), V_core 236-254 (limit
           230), grad_core 44-85 (limit 95), distance to an answered exemplar 0.37-0.58 (limit 0.70). Plain boards: no cell
           passes the haze limits (0 of 21,330 outside beam rows and outside the known sticky cells; the beam rows and the
           blessed shields are removed first). Look-alikes: enhanced Dark S_core 89+, GO tag grad_core 210+, blessed grad 78+.
  blessed  151 blessed cells: rim score 0.92-1.00 (partly covered or washed cells 0.59-0.77); the best other cell
           scores 0.52 (a faded heart). Limit BLESSED_MIN = 0.70.
  frozen   9364 saved frames (every png and raw frame of phone/screenshots, the fixtures and datasets that is a 1170x540 or 2340x1080
           board frame: 280,920 cells): 97 distinct looks pass the lower-part limits; 64 of them are partly iced runes (top 0.03-0.28,
           rejected by `top`), 32 are full crystals (top 0.43-0.65, every colour tint), one is a cell of a non-battle screen (title text over
           the board area). Limits with a margin: ice >= 0.28 (real 0.31-0.71), shard >= 0.03 (0.04-0.25), deep >= 0.03 (0.04-0.34),
           mag 175-230 (186-215), top >= 0.36 (the gap between partly iced and full is 0.28 to 0.43). Plain boards of 2026-12-09 and 12-10 (arena-1209, arena-t1, relic-run, relic-usb, relic-20261208:
           1,201 frames, 36,030 cells): 0 hits. No label of a level exists, so the level is not read.
  shot     13 beam frames: band lines 38-51 and 397-412 (fraction 0.99); no other board has a line above 0.66.
           Limit BEAM_FRACTION = 0.90.

Work order 116: three kinds that STOP every plan (BLOCK_KINDS). No user answer opens them: special_cells.PreTouch refuses the board and names the cells
(one named override for purify_mark: drag.py --allow-kind).
  fogged       (迷霧 / 霧化) a grey cloud over the whole cell; the rune is not visible. Owner decision 2026-12-22: the tools stop on any fog until samples
               of the handling exist. Cell level: neutral grey share of the inner square (`grey`), of the border (`border`), share of saturated and of dark
               pixels, mean value. Measured with the sampling of the node reader (round 2): phone fog (撒達 row fog, enota9) value 131.1-165.3, emulator 迷霧
               141.8-158.7, grey 0.86-1.00, border 0.61-0.99. A hurricane passes the grey tests on many cells but its value is 101-120 (limit 125).
  unclear_fog  the same grey look with one number outside the limits of fog (UNCLEAR_FOG) and not in a hurricane column (hurricane_columns): no rune is read. Real cells: fog
               under the pointing hand of a selection prompt (grey 0.54-0.58). Black-and-white boards stay out (border at most 0.26).
  purify_mark  (淨化印記, bosses with 陰之氣) a pale coin with a gold rim at the top right of a rune. 63 cells of two phone waves: pale disc 0.79-0.87,
               gold rim 0.57-0.76. No other cell of a battle board has both above the limits. Only the mark on Light was seen; the test does not use the colour of the rune.
phone/autospin.js has the same tests with the same limits (FOG, UNCLEAR_FOG, PURIFY); test_wo116_kinds.py compares the numbers and the readings.

Anything that stays below a limit is "unknown look": the caller refuses and asks the user.
"""
from collections import namedtuple
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / 'fixtures' / 'state-kinds'
KINDS = ('sticky', 'blessed', 'shot', 'frozen')   # the kinds with exemplar crops; `iced` (work order 77) is read by numbers only, like `frozen`
BLOCK_KINDS = ('fogged', 'unclear_fog', 'purify_mark')   # work order 116: no plan on a board with such a cell, whatever an answer says
RECOGNISED_STATES = KINDS + ('iced',) + BLOCK_KINDS   # work order 84: every state name that recognise() can report as a confident kind (the tests take the list from here)
STOP_KINDS = ('sticky', 'shot')        # a touch stops the move: the route must not pass through the cell
CELL = 90                              # a cell of the 540x1170 frame
BOARD_TOP, BOARD_ROWS, BOARD_COLS = 620, 5, 6

BEAM_FRACTION = 0.90                   # share of one pixel line that is near white (V >= 235, S <= 90)
BEAM_LINES = 6                         # consecutive lines
BEAM_GLOW = 0.30                       # share of luminous coloured pixels in the 10 lines on each side of the band
BEAM_GLOW_HUE = (30, 75)
HAZE_S, HAZE_V, HAZE_GRAD = 115, 230, 95
STICKY_DISTANCE = 0.70                 # feature distance to the nearest sticky exemplar
BLESSED_MIN = 0.70
FROZEN_BAND = (slice(50, 85), slice(8, 46))   # rows 50-84, columns 8-45 of the 90x90 cell
FROZEN_TOP = (slice(6, 34), slice(22, 68))    # rows 6-33, columns 22-67: a full crystal covers it, a partly iced rune shows its colour here
FROZEN_ICE, FROZEN_SHARD, FROZEN_DEEP, FROZEN_MAG, FROZEN_TOP_ICE = 0.28, 0.03, 0.03, (175.0, 230.0), 0.36
ICED_TOP_MAX = 0.30                    # work order 77 round 2: iced needs `top` at or below this (measured iced 0.03-0.28; the frozen limit is 0.36: the gap is an uncertain zone that refuses)
ICED_MID = (slice(20, 31), slice(10, 80))   # rows 20-30: an iced rune shows its colour here (ice 0.00-0.14 on the 13 crops); a crystal is ice here (0.38-0.84 on the 6 frozen crops)
ICED_MID_MAX = 0.22
ICED_COLOUR_MIN = 0.40                 # share of rune-colour pixels (S >= 100, V >= 100, not ice, not blue shards; plus the pale pink of a Heart, see ICED_PALE) in the top region. Work order 79 (review 77 M2), measured on 79 real iced cells (t2.png and its relatives, the post frame, p0.png, fz01.png) and the 13 crops: iced Heart 0.51-0.58, Water 0.45-0.49 (the lowest), Light 0.61-0.63, Dark 0.64-0.67, Wood 0.69-0.71, Fire 0.84-0.89; the six crystals 0.14-0.39. Every iced base colour is at least 12 % above the limit
ICED_PALE = (157, 176, 70, 240)        # work order 79: the pale pink of a Heart (hue 157-176, S 70-99, V >= 240; real iced Hearts: 15 % of the top region, V 249-255) counts as rune colour. With S >= 100 only, the real iced Hearts measured 0.38-0.42 = ON the limit and two read unclear_ice. A plain S >= 70 would move the blend boundary (a crystal with 20 % iced rune reads iced); this gate does not (35 %, as before). No crystal has such a pixel
# Work order 116: the limits of fogged and purify_mark (the same numbers as FOG, UNCLEAR_FOG and PURIFY in phone/autospin.js).
FOG = dict(grey=0.80, border=0.50, saturated=0.05, dark=0.02, value=125)
UNCLEAR_FOG = dict(grey=0.45, border=0.45, saturated=0.15, dark=0.25, value=0)
PURIFY = dict(pale=0.60, gold=0.40)
RIM_RADIUS = 28                        # the rim is looked for outside the central symbol

Seen = namedtuple('Seen', 'state score confident detail')


def to_board(frame):
    """The 450x540 board of a 1170x540 or 2340x1080 frame (or the board itself)."""
    if frame.shape == (BOARD_ROWS * CELL, BOARD_COLS * CELL, 3):
        return frame
    if frame.shape == (2340, 1080, 3):
        frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    if frame.shape != (1170, 540, 3):
        raise ValueError(f'Cannot read a board from a frame of shape {frame.shape}.')
    return frame[BOARD_TOP:BOARD_TOP + BOARD_ROWS * CELL]


def tile(board, x, y):
    return board[CELL * y:CELL * (y + 1), CELL * x:CELL * (x + 1)]


_yy, _xx = np.mgrid[:CELL, :CELL]
_RADIUS = np.hypot(_yy - CELL / 2, _xx - CELL / 2)
_CORE = _RADIUS <= 20
_RING = _RADIUS >= RIM_RADIUS


def small(crop):
    """A 90x90 cell from a 180x180 review crop (or a cell that is 90 already)."""
    if crop.shape[:2] == (CELL, CELL):
        return crop
    return cv2.resize(crop, (CELL, CELL), interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------- shot rows

def _runs(flags):
    out, i = [], 0
    while i < len(flags):
        if flags[i]:
            j = i
            while j + 1 < len(flags) and flags[j + 1]:
                j += 1
            out.append((i, j))
            i = j + 1
        else:
            i += 1
    return out


def beam_bands(board):
    """[(first line, last line)] of the beams on the board (full-width near-white bands with a green glow)."""
    hsv = cv2.cvtColor(board, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    white = ((v >= 235) & (s <= 90)).mean(1)
    bands = []
    for first, last in _runs(white >= BEAM_FRACTION):
        if last - first + 1 < BEAM_LINES:
            continue
        glow = []
        for lo, hi in ((first - 10, first - 1), (last + 1, last + 10)):
            seg = slice(max(lo, 0), min(hi + 1, board.shape[0]))
            lit = (v[seg] >= 150) & (s[seg] >= 70)
            hue = h[seg][lit]
            ok = hue.size and BEAM_GLOW_HUE[0] <= np.median(hue) <= BEAM_GLOW_HUE[1]
            glow.append(float(lit.mean()) if ok else 0.0)
        if min(glow) >= BEAM_GLOW:
            bands.append((first, last))
    return bands


def shot_rows(board):
    """{row: score} of the rows that a beam covers. A band on the edge of two rows covers both (strict)."""
    rows = {}
    for first, last in beam_bands(board):
        for row in range(first // CELL, last // CELL + 1):
            rows[row] = 1.0
    return rows


# ---------------------------------------------------------------- blessed (加護 shield)

def _pale(cell):
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
    return (hsv[..., 1] <= 110) & (hsv[..., 2] >= 190)


_template = {}


def rim_template():
    """(rim, wide): the shield rim mask (pixels that >= 80% of the saved blessed crops show pale, outside the symbol)
    and the same mask dilated (pale pixels outside `wide` are not part of a shield)."""
    if 'rim' not in _template:
        crops = sorted(FIXTURES.glob('blessed-*.png'))
        if not crops:
            raise FileNotFoundError('fixtures/state-kinds/blessed-*.png')
        masks = [_pale(small(cv2.imread(str(p)))) for p in crops]
        rim = (np.mean(masks, axis=0) >= 0.8) & _RING
        _template['rim'] = rim
        _template['wide'] = cv2.dilate(rim.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    return _template['rim'], _template['wide']


def blessed_score(cell):
    """Share of the rim that is pale, minus three times the share of pale pixels off the rim (1.0 = a shield)."""
    rim, wide = rim_template()
    pale = _pale(cell) & _RING
    return float((pale & rim).sum() / rim.sum() - 3 * (pale & ~wide).sum() / (_RING & ~wide).sum())


# ---------------------------------------------------------------- sticky (glow haze)

def haze(cell):
    """(mean S, mean V, mean gradient) of the central disc: a glow lifts V, lowers S and washes out the symbol."""
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
    gray = cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY).astype(np.float32)
    magnitude = np.hypot(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    return float(hsv[..., 1][_CORE].mean()), float(hsv[..., 2][_CORE].mean()), float(magnitude[_CORE].mean())


def hazy(cell):
    s, v, g = haze(cell)
    return s <= HAZE_S and v >= HAZE_V and g <= HAZE_GRAD


# ---------------------------------------------------------------- frozen (full ice crystal)

def frozen_numbers(cell):
    """(ice, shard, deep, mag, top) of a 90x90 cell: the first four of the lower left part, top of the upper part (see the module docstring)."""
    band = cell[FROZEN_BAND]
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)[FROZEN_BAND]
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    b, r = band[..., 0].astype(int), band[..., 2].astype(int)
    gray = cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY).astype(np.float32)
    magnitude = np.hypot(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))[FROZEN_BAND]
    ice = (s <= 110) & (v >= 170) & (b >= r - 5)
    blue = (h >= 112) & (h <= 135)
    top_hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)[FROZEN_TOP]
    top_part = cell[FROZEN_TOP]
    top = (top_hsv[..., 1] <= 110) & (top_hsv[..., 2] >= 170) & (top_part[..., 0].astype(int) >= top_part[..., 2].astype(int) - 5)
    return float(ice.mean()), float((blue & (s >= 150) & (v >= 140)).mean()), float((blue & (s >= 190)).mean()), float(magnitude.mean()), float(top.mean())


def frozen_score(cell):
    """(score, numbers): SCORE is the smallest margin to a limit (>= 1.0 = frozen: every number is on the right side of its limit)."""
    ice, shard, deep, mag, top = numbers = frozen_numbers(cell)
    lo, hi = FROZEN_MAG
    score = min(ice / FROZEN_ICE, shard / FROZEN_SHARD, deep / FROZEN_DEEP, mag / lo, hi / max(mag, 1e-6), top / FROZEN_TOP_ICE)
    return score, numbers


def iced_mid(cell):
    """Share of ice pixels in the middle rows 20-30 of a 90x90 cell (an iced rune shows its colour there, a crystal is ice)."""
    band = cell[ICED_MID]
    hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV).astype(int)
    ice = (hsv[..., 1] <= 110) & (hsv[..., 2] >= 170) & (band[..., 0].astype(int) >= band[..., 2].astype(int) - 5)
    return float(ice.mean())


def iced_colour(cell):
    """Share of rune-colour pixels (S >= 100 or the pale pink of ICED_PALE, V >= 100, no ice, no blue shard) in the top region rows 6-33, columns 22-67."""
    part = cell[FROZEN_TOP]
    hsv = cv2.cvtColor(part, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    ice = (s <= 110) & (v >= 170) & (part[..., 0].astype(int) >= part[..., 2].astype(int) - 5)
    blue = (h >= 112) & (h <= 135) & (s >= 150)
    low, high, sat, bright = ICED_PALE
    pale = (h >= low) & (h <= high) & (s >= sat) & (v >= bright)
    return float((((s >= 100) | pale) & (v >= 100) & ~ice & ~blue).mean())


def iced_score(cell):
    """(score, numbers): SCORE is the smallest margin to a limit of the LOWER part (ice, shard, deep, texture) and, for the upper part, the margin of
    `top` BELOW ICED_TOP_MAX, of the ice share of the middle rows BELOW ICED_MID_MAX and of the rune-colour share of the top ABOVE ICED_COLOUR_MIN (>= 1.0 = clearly iced: the same lower look as a frozen rune,
    the rune still shows on top). A look between the iced and the frozen limit (top 0.30 to 0.36, or a crystal-like middle) is NOT clearly iced and not
    clearly frozen: `unclear_ice` refuses it (work order 77 round 2). The numbers are the five of frozen_numbers."""
    ice, shard, deep, mag, top = numbers = frozen_numbers(cell)
    lo, hi = FROZEN_MAG
    lower = min(ice / FROZEN_ICE, shard / FROZEN_SHARD, deep / FROZEN_DEEP, mag / lo, hi / max(mag, 1e-6))
    return min(lower, ICED_TOP_MAX / max(top, 1e-6), ICED_MID_MAX / max(iced_mid(cell), 1e-6), iced_colour(cell) / ICED_COLOUR_MIN), numbers


def lower_look(cell):
    """True when the lower part has the ice look of frozen and iced (every lower number on the right side of its limit)."""
    ice, shard, deep, mag, top = frozen_numbers(cell)
    lo, hi = FROZEN_MAG
    return min(ice / FROZEN_ICE, shard / FROZEN_SHARD, deep / FROZEN_DEEP, mag / lo, hi / max(mag, 1e-6)) >= 1.0


def ice_look(cell):
    """The ice reading of one 90x90 cell: 'frozen', 'unclear_ice', 'iced' or None (work order 79: the same order of the three tests as in
    recognise(); the tests that sweep many looks call it without the rest of the board)."""
    frozen, _ = frozen_score(cell)
    if frozen >= 1.0:
        return 'frozen'
    iced = iced_score(cell)[0]
    if iced < 1.0 and lower_look(cell):
        return 'unclear_ice'
    return 'iced' if iced >= 1.0 else None


def is_iced(cell):
    return iced_score(small(cell))[0] >= 1.0


def is_frozen(cell):
    return frozen_score(small(cell))[0] >= 1.0


# ---------------------------------------------------------------- fogged and purify_mark (work order 116)

_INNER = (abs(_yy - 45) <= 35) & (abs(_xx - 45) <= 35)
_BORDER = (abs(_yy - 45) > 36) | (abs(_xx - 45) > 36)
_COIN = np.hypot(_yy - 22, _xx - 75)
_COIN_DISC, _COIN_RIM = _COIN <= 9, (_COIN >= 10) & (_COIN <= 14)


def fog_numbers(cell):
    """(grey, border, saturated, dark, value) of a 90x90 cell (see the module docstring)."""
    c = cell.astype(int)
    high, spread, mean = c.max(2), c.max(2) - c.min(2), c.sum(2) / 3
    grey = (spread < 28) & (mean > 85) & (mean < 230)
    return (float(grey[_INNER].mean()), float(grey[_BORDER].mean()), float((spread > 80)[_INNER].mean()), float((mean < 40)[_INNER].mean()), float(high[_INNER].mean()))


def fog_look(cell, numbers=None):
    """'fogged', 'unclear_fog' (the grey look, one number outside the limits of fog; blocked_cells leaves out a hurricane column) or None. NUMBERS: fog_numbers(cell) when known."""
    grey, border, saturated, dark, value = numbers or fog_numbers(cell)
    for name, limit in (('fogged', FOG), ('unclear_fog', UNCLEAR_FOG)):
        if grey >= limit['grey'] and border >= limit['border'] and saturated <= limit['saturated'] and dark <= limit['dark'] and value >= limit['value']:
            return name
    return None


def is_fogged(cell):
    return fog_look(cell) == 'fogged'


def hurricane_columns(board, numbers=None):
    """The columns that phone/autospin.js names as a hurricane (detectHurricaneColumns): a grey whirl on at least 3 of the 5 cells, fog cells not counted."""
    numbers = numbers or board_fog_numbers(board)
    whirl = {cell for cell, n in numbers.items() if n[0] > 0.20 and n[2] < 0.10 and fog_look(None, n) != 'fogged'}
    return {x for x in range(BOARD_COLS) if sum((x, y) in whirl for y in range(BOARD_ROWS)) >= 3}


def board_fog_numbers(board):
    return {(x, y): fog_numbers(tile(board, x, y)) for y in range(BOARD_ROWS) for x in range(BOARD_COLS)}


def purify_numbers(cell):
    """(pale, gold): the pale share of the coin disc and the gold share of its rim at the top right of a 90x90 cell."""
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return float(((v >= 185) & (s <= 80))[_COIN_DISC].mean()), float(((h >= 10) & (h <= 36) & (s >= 70) & (v >= 110))[_COIN_RIM].mean())


def has_purify_mark(cell):
    pale, gold = purify_numbers(cell)
    return pale >= PURIFY['pale'] and gold >= PURIFY['gold']


def blocked_cells(frame):
    """{(x, y): 'fogged', 'unclear_fog' or 'purify_mark'}: the cells of FRAME that stop every plan."""
    board = to_board(frame)
    numbers = board_fog_numbers(board)
    whirl = hurricane_columns(board, numbers)
    out = {}
    for y in range(BOARD_ROWS):
        for x in range(BOARD_COLS):
            cell = tile(board, x, y)
            look = fog_look(cell, numbers[(x, y)])
            if look and not (look == 'unclear_fog' and x in whirl):
                out[(x, y)] = look
            elif has_purify_mark(cell):
                out[(x, y)] = 'purify_mark'
    return out


def _features(cell):
    from train_cell_classifier import features   # lazy: the portable readers copy only some modules
    return features(cv2.resize(cell, (180, 180), interpolation=cv2.INTER_CUBIC))


class Exemplars:
    """Crops of the kinds: the saved examples (fixtures/state-kinds/<state>-*.png) and the crops of the user's answers.

    A user answer of state S for one cell teaches the KIND S: its crop becomes an exemplar of S (known_states.KnownStates
    .exemplars). The same kind in another animation phase is then recognised."""

    def __init__(self, extra=None, fixtures=True):
        """EXTRA: {state: [crop]} or a function that returns it (called when the first distance is asked: reading the
        saved answers costs a second, and most frames have no hazy cell)."""
        self.crops = {}
        for state in (KINDS if fixtures else ()):
            for path in sorted(FIXTURES.glob(state + '-*.png')):
                image = cv2.imread(str(path))
                if image is not None:
                    self.crops.setdefault(state, []).append(small(image))
        self._extra = extra
        self._features = {}

    def _load(self):
        extra, self._extra = self._extra, None
        if callable(extra):
            extra = extra()
        for state, images in (extra or {}).items():
            for image in images:
                self.crops.setdefault(state, []).append(small(image))
        self._features = {}

    def distance(self, state, cell):
        """Distance of CELL to the nearest exemplar of STATE (inf when there is none)."""
        if self._extra is not None:
            self._load()
        if state not in self._features:
            self._features[state] = [_features(c) for c in self.crops.get(state, [])]
        mine = self._features[state]
        if not mine:
            return float('inf')
        f = _features(cell)
        return float(min(np.linalg.norm(f - m) for m in mine))


# ---------------------------------------------------------------- the frame

Recognised = namedtuple('Recognised', 'cells shot_rows')


def recognise(frame, exemplars=None):
    """What kinds does FRAME show? -> Recognised(cells={(x, y): [Seen]}, shot_rows={row: score}).

    A shot row gives every cell of the row the state shot. Blessed and sticky are judged per cell; a cell in a beam row
    is not judged for them (the beam washes it out; the route must avoid the row anyway). A frozen cell (full ice crystal) is judged on
    every cell outside a beam row; it does not look like a blessed shield or a glow. A partly iced cell (work order 77, state iced) is judged first
    among the rest: it has the lower look of frozen, so it can not be a shield or a glow."""
    board = to_board(frame)
    exemplars = exemplars or Exemplars()
    rows = shot_rows(board)
    blocked = blocked_cells(board)
    cells = {}
    for y in range(BOARD_ROWS):
        for x in range(BOARD_COLS):
            cell = tile(board, x, y)
            seen = []
            if blocked.get((x, y)) in ('fogged', 'unclear_fog'):   # work order 116: nothing else can be read under the cloud
                cells[(x, y)] = [Seen(blocked[(x, y)], 1.0, True, 'fog: grey %.2f, border %.2f, saturated %.2f, dark %.2f, value %.0f' % fog_numbers(cell))]
                continue
            if blocked.get((x, y)) == 'purify_mark':
                seen.append(Seen('purify_mark', 1.0, True, 'purify mark: pale coin %.2f, gold rim %.2f' % purify_numbers(cell)))
            if y in rows:
                seen.append(Seen('shot', rows[y], True, f'beam over row {y}'))
            else:
                score = blessed_score(cell)
                frozen, numbers = frozen_score(cell)
                iced = iced_score(cell)
                if frozen >= 1.0:
                    seen.append(Seen('frozen', frozen, True, 'ice crystal: ice %.2f, shard %.2f, deep %.2f, texture %.0f, top %.2f' % numbers))
                elif iced[0] < 1.0 and lower_look(cell):   # work order 77 round 2: ice that is neither clearly iced nor clearly frozen refuses
                    seen.append(Seen('unclear_ice', iced[0], True, 'ice look between iced and frozen (top %.2f, middle ice %.2f): not clearly iced, not clearly frozen' % (iced[1][4], iced_mid(cell))))
                elif iced[0] >= 1.0:   # work order 77: the partly iced rune (凍結): the same lower look, the rune still shows on top
                    seen.append(Seen('iced', iced[0], True, 'partly iced: ice %.2f, shard %.2f, deep %.2f, texture %.0f, top %.2f' % iced[1]))
                elif score >= BLESSED_MIN:
                    seen.append(Seen('blessed', score, True, f'shield rim score {score:.2f}'))
                elif hazy(cell):
                    s, v, g = haze(cell)
                    distance = exemplars.distance('sticky', cell)
                    seen.append(Seen('sticky', distance, distance <= STICKY_DISTANCE,
                                     f'glow haze (S {s:.0f}, V {v:.0f}, gradient {g:.0f}), look distance {distance:.2f} to a sticky example'))
            if seen:
                cells[(x, y)] = seen
    return Recognised(cells, rows)


def measure(folders, out=print):
    """Count what recognise() says on the saved boards (the false-positive measurement of this module's docstring)."""
    import collections
    sys.path.insert(0, str(HERE))
    total, counts, examples = 0, collections.Counter(), collections.defaultdict(list)
    exemplars = Exemplars()
    for folder in folders:
        for path in sorted(Path(folder).glob('*')):
            if path.suffix.lower() not in ('.png', '.raw'):
                continue
            if path.suffix.lower() == '.raw':
                raw = path.read_bytes()
                if len(raw) != 1170 * 540 * 3:
                    continue
                frame = cv2.cvtColor(np.frombuffer(raw, np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
            else:
                frame = cv2.imread(str(path))
                if frame is None or frame.shape not in ((1170, 540, 3), (2340, 1080, 3)):
                    continue
            total += 1
            for cell, seen in recognise(frame, exemplars).cells.items():
                for s in seen:
                    key = (s.state, 'confident' if s.confident else 'unsure')
                    counts[key] += 1
                    if len(examples[key]) < 5:
                        examples[key].append(f'{path.name}:{cell[0]},{cell[1]}')
    out(f'{total} frames')
    for key, n in sorted(counts.items()):
        out(f'{key[0]:8} {key[1]:9} {n:5} cells   e.g. {" ".join(examples[key])}')
    return counts


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == '--measure':
        measure(sys.argv[2:])
    else:
        print(__doc__)
