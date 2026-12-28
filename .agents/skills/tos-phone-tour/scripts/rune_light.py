"""Work order 175 (issues #168 and #169): the light that the game lays over a rune. A picture reader, no device access.

Two enemy skills lay a light on a rune, and the light moves, so no two pictures of such a rune are equal and no saved picture of it can be compared:
  lock     弱化符石 (a locked rune; each one that clears takes a part of the team attack away): a soft glow with sparkles that drift over it and over its neighbours
  splash   黏腐之地, 黏附 (a sticky rune; a touch on it ends the move): a splash of green slime with a hot middle. It comes again every 10 to 15 s and fades in between

WHAT ALL PICTURES HAVE IN COMMON: BOTH LIGHTS ONLY ADD. The plain rune lies below, whole: no pixel is darker than the same pixel of the saved plain rune. So the picture itself says which rune it is
(`under`), and that no mark lies on it that is darker somewhere: a skull, a sign, ice, a badge, another rune, the white symbol of an enhanced rune make pixels darker, and then this reader names nothing. A mark
that only adds light is NOT seen (the gold outline of a shape reads as a lock on 262 of 385 locked runes, review 175, L1). What is left when the
saved rune is taken off is the light, and its texture says which of the two it is: the glow of a lock is smooth, the slime has hard edges (`grain`).

Measured on 1,094 pictures of cells (recorded 2026-12-04, 2026-12-09 and 2026-12-27, of the recorder and of phone pictures that were made smaller): 852 locked runes of all six colours, 247 sticky ones
(Light, Water, Heart), and the plain and enhanced runes beside them. The columns: a plain rune (also one with the sparkles of a neighbour on it), a locked one, a sticky one, an enhanced one:
  under    pixels darker than the saved plain rune of its colour by more than 12 levels                0 to 29     0 to 29      0 to 5       29 to 1,680
  second   the same against the nearest other colour                                                   784         131          344          236        and more
  white    pixels darker than the saved ENHANCED rune of its colour by more than 25 levels             1,600       130          476 and more 0
  bare     share of the gem that shows no light                                                        0.95        0.01 to 0.19 0.07 to 0.51 0.07 to 0.35
  middle   median light of the gem, in levels                                                          0           26 to 87     3 to 83      18 to 74
  grain    texture of the green light, as a share of the light: GRAIN below has the numbers of each colour
"""
from collections import OrderedDict, namedtuple
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
COLOURS = ('Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart')   # the columns of the fixture (make_wo175_fixtures.py)
DARKER, UNDER_MAX = 12, 40       # a plain rune lies below the picture: at most UNDER_MAX of its 8,100 pixels are darker than the saved ones by more than DARKER levels (recorded: 29 at most)
WHITER, WHITE_MIN = 25, 65       # and it is no enhanced rune: at least WHITE_MIN pixels are darker than the saved enhanced rune by more than WHITER levels (recorded: 130 and more, beside a skull 81; an enhanced rune: 3 at most)
LIGHT = 4                        # a pixel with at most this many levels more than the saved rune shows no light
PLAIN_BARE = 0.90                # from this share of the gem without light on it is a plain rune, at most with a few sparkles of a neighbour
LOCK_BARE, LOCK_MIDDLE = 0.30, (22, 100)   # the glow of a lock covers the whole gem (recorded: 0.24 at most) and is neither faint nor a flash of the screen (recorded: 25 to 87 levels)
SPLASH_BARE = 0.65               # the slime covers a part of it (recorded: 0.51 at most, in the one picture of 2026-12-27 on which a new splash begins)
# The texture (`grain`): how far each pixel of the green light is from its neighbours (above NOISE, the difference of two captures of one plain rune), as a share of the light: colour -> (a lock has at most,
# a splash has at least); between the two nothing is named.
# The colour of the light on the dark pixels (the wood, the symbol): its blue part and its red part, each as a share of the green one: colour -> (lowest and highest blue, lowest and highest red) of a lock.
# With fewer than TINT_MIN such pixels (12 of 1,197 locked runes: Heart and Fire) it says nothing. It keeps out the glass of 加護 (blue 1.4 and more on a Wood rune) and the flames of 灼熱地型 (blue 0.1 at
# most). The slime of a splash is green: neither part is more than SPLASH_TINT (lightning, 電擊, is blue).
# Recorded; in brackets, for the colours on which the splash was never recorded, the light of the 242 recorded ones laid on the saved rune (test_wo175_light.py):
#              grain: lock    splash           lock: blue     red            splash: blue   red
#   Water      0.022 - 0.073  0.097 - 0.424    0.65 - 1.00    0.25 - 0.95    0.12 - 0.44    0.12 - 0.97
#   Fire       0.016 - 0.033  (0.112 - 0.184)  0.36 - 1.59    0.80 - 1.91
#   Wood       0.026 - 0.106  (0.180 - 0.469)  0.33 - 0.79    0.30 - 0.71    (beside a skull 0.136; the splash without the picture on which it begins)
#   Light      0.024 - 0.073  0.275 - 1.045    0.53 - 0.78    0.57 - 0.94    0.20 - 0.57    0.11 - 0.30
#   Dark       0.017 - 0.053  (0.092 - 0.180)  1.04 - 4.43    0.82 - 2.02
#   Heart      0.019 - 0.058  0.123 - 0.210    0.72 - 7.73    0.27 - 2.52    0.22 - 0.56    0.40 - 0.64
NOISE = 1.0
GRAIN = dict(Water=(0.080, 0.090), Fire=(0.060, 0.090), Wood=(0.140, 0.155), Light=(0.090, 0.120), Dark=(0.065, 0.085), Heart=(0.075, 0.100))
TINT = dict(Water=(0.50, 1.25, 0.18, 1.20), Fire=(0.28, 2.00, 0.62, 2.40), Wood=(0.25, 1.00, 0.22, 0.90), Light=(0.42, 1.00, 0.45, 1.20), Dark=(0.80, 5.50, 0.65, 2.50), Heart=(0.55, 10.0, 0.15, 3.20))
TINT_MIN = 60
SPLASH_TINT = 1.0
# A rune that is locked AND sticky (review 175, M1; never recorded). Both lights only add, so the picture of such a rune is the sum of the two. The sum is stronger, and `grain` is a share of the light: so it looked
# smooth, the rune read as a lock alone, and a route could go through it (29 of 217 composed boards had a path, 21 of them through the rune). ROUGH asks the same texture in LEVELS, for the blue, the green and the
# red part of the light, over the pixels where the saved rune has room for it (ROOM). A lock has at most these values: the largest of 1,202 recorded ones and 1 percent (Water) or 3 percent more. Of 17,280 sums of a
# recorded lock and a recorded splash 1,624 read as a lock without this limit; the nearest one is 2.8 percent (Water), 6 (Wood), 10 (Light) and 22 percent (Heart) above the largest recorded lock.
ROUGH = dict(Water=(5.71, 3.57, 5.32), Fire=(5.10, 2.90, 6.60), Wood=(5.15, 3.94, 5.25), Light=(5.52, 3.98, 6.15), Dark=(6.30, 3.33, 6.84), Heart=(6.09, 3.67, 8.37))
ROOM = 130, 245                  # the highest value of the saved rune at a pixel, and the highest one of the picture
ROOM_MIN, ROOM_LIGHT = 200, 6.0   # pixels with room for green light, and the mean light on them: with less the texture says nothing about a lock (recorded: a Wood rune beside a skull has 400 pixels, the
#                                  least light is 8.1 levels; the light of a faint splash laid on a Wood rune has 1.9 there, because it does not reach the wood around the gem)
GLASS = 0.50                     # the rim score of a glass shield (state_kinds.blessed_score) from which a smooth light is glass and no lock (recorded: a lock 0.47 at most, a shield 0.54 and more)
_Y, _X = np.mgrid[:90, :90]
_FAR = np.hypot(_Y - 45, _X - 45)
BOTTOM = _Y >= 80                # the rows of a cell of the bottom row into which the frame of the board reaches
_NEAR = np.ones((3, 3), np.uint8)

Saved = namedtuple('Saved', 'low high middle white gem green dim')   # LOW, HIGH: the lowest and the highest value of each pixel of the plain rune over its saved pictures and the pixels beside it
Look = namedtuple('Look', 'kind colour under second white bare middle grain blue red')   # KIND: 'plain', 'lock', 'splash', 'light' (a light on a plain rune that is none of the two, or not surely); None: this reader says nothing


@lru_cache(maxsize=1)
def saved():
    """{colour: Saved} from fixtures/light/saved-runes.png."""
    image = cv2.imread(str(HERE / 'fixtures' / 'light' / 'saved-runes.png'))
    if image is None or image.shape != (450, 540, 3):
        raise FileNotFoundError('fixtures/light/saved-runes.png')
    out = {}
    for x, colour in enumerate(COLOURS):
        low, high, middle, white = image[:, 90 * x:90 * x + 90].reshape(5, 90, 90, 3).copy()[:4]
        inside = lambda mask: cv2.erode(mask.astype(np.uint8), _NEAR) > 0   # noqa: E731
        out[colour] = Saved(low, high, middle, white,
                            gem=inside(low.max(2) >= 90) & (high.min(2) <= 225) & (_FAR <= 42),   # the gem without its white edges, which can show no light
                            green=inside(high[..., 1] <= 130) & (_FAR <= 44),                      # where the green channel has room for light
                            dim=(high.max(2) <= 120) & (_FAR <= 44))                               # where all three have it: the wood, the symbol
    return out


@lru_cache(maxsize=1)
def skull():
    """The mask of the part of a cell that a Pandora skull covers (turn.skull_mask)."""
    saved()   # it says when the fixture is missing
    return cv2.imread(str(HERE / 'fixtures' / 'light' / 'saved-runes.png'))[360:450, :90, 0] > 0


@lru_cache(maxsize=1)
def _state_kinds():
    sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))
    import state_kinds
    return state_kinds


def _most(first, second):
    """The largest difference of the three channels where FIRST is brighter than SECOND (0 where it is not)."""
    b, g, r = cv2.split(cv2.subtract(first, second))
    return cv2.max(cv2.max(b, g), r)


def _rough(cell, rune, shown):
    """(blue, green, red): how far each pixel of the light is from its neighbours, in levels: the mean over the pixels of the gem where RUNE has room for light in this channel (ROOM); 0 with too few of them."""
    light = cell.astype(np.float32) - rune.middle
    far, room = np.abs(light - cv2.GaussianBlur(light, (0, 0), 1.2)), (rune.high <= ROOM[0]) & (cell <= ROOM[1]) & (shown & (_FAR <= 44))[..., None]
    return tuple(float(far[..., n][room[..., n]].mean()) if int(room[..., n].sum()) >= TINT_MIN else 0.0 for n in range(3))


def look(cell, hidden=None):
    """The Look of the 90x90 picture CELL. HIDDEN: a mask of the pixels that say nothing (the frame below the bottom row, a Pandora skull)."""
    runes = saved()
    shown = np.ones((90, 90), bool) if hidden is None else ~hidden
    darker = sorted((int(((_most(rune.low, cell) > DARKER) & shown).sum()), colour) for colour, rune in runes.items())
    (under, colour), (second, _) = darker[:2]
    if under > UNDER_MAX or second <= UNDER_MAX:
        return Look(None, None, under, second, None, None, None, None, None, None)
    rune = runes[colour]
    most, gem = _most(cell, rune.high), rune.gem & shown
    bare, middle = float((most[gem] <= LIGHT).mean()), float(np.median(most[gem]))
    white = int(((_most(rune.white, cell) > WHITER) & shown).sum())
    if bare >= PLAIN_BARE:
        return Look('plain', colour, under, second, white, bare, middle, None, None, None)
    if white < WHITE_MIN:   # as bright as the enhanced rune (Light and Fire: it is nowhere darker than the plain one)
        return Look(None, None, under, second, white, bare, middle, None, None, None)
    green = cell[..., 1].astype(np.float32) - rune.middle[..., 1]
    room = rune.green & shown & (cell[..., 1] <= 245)
    if int(room.sum()) < ROOM_MIN:
        return Look('light', colour, under, second, white, bare, middle, None, None, None)
    texture, mean = float(np.abs(green - cv2.GaussianBlur(green, (0, 0), 1.2))[room].mean()), float(green[room].mean())
    grain = max(texture - NOISE, 0.0) / max(mean, 2.0)
    dark = rune.dim & shown & (most >= 10) & (most <= 140)
    b, g, r = cv2.subtract(cell, rune.high)[dark].sum(axis=0, dtype=float)
    blue, red = (float(part / max(g, 1.0)) for part in (b, r))
    (smooth, rough), (low_blue, high_blue, low_red, high_red) = GRAIN[colour], TINT[colour]
    kind = 'light'
    if (grain <= smooth and mean >= ROOM_LIGHT and bare <= LOCK_BARE and LOCK_MIDDLE[0] <= middle <= LOCK_MIDDLE[1] and (int(dark.sum()) < TINT_MIN or low_blue <= blue <= high_blue and low_red <= red <= high_red)
            and _state_kinds().blessed_score(cell) < GLASS and all(seen <= most for seen, most in zip(_rough(cell, rune, shown), ROUGH[colour], strict=True))):
        kind = 'lock'
    elif grain >= rough and bare <= SPLASH_BARE and max(blue, red) <= SPLASH_TINT:
        kind = 'splash'
    return Look(kind, colour, under, second, white, bare, middle, grain, blue, red)


LIT = ('lock', 'splash', 'light')   # a plain rune lies whole below the picture and a light lies over it: it is no enhanced rune, whatever its mean colour says


_BOARDS = OrderedDict()   # digest of the board -> its looks (the tools read one picture many times)


def board_looks(frame):
    """{(x, y): Look} of the 30 cells of FRAME (1170x540). A cell on which no rune lies whole is read again beside a Pandora skull when there is one: the skull is harmless, and the rune may still be locked."""
    import marks   # it imports this module
    board = marks.board(frame)
    key = sha256(np.ascontiguousarray(board)).digest()
    if key not in _BOARDS:
        out = {}
        for y in range(5):
            for x in range(6):
                cell, hidden = marks.cell_of(board, x, y), BOTTOM if y == 4 else None
                out[x, y] = look(cell, hidden)
                if out[x, y].kind is None and marks.has_skull(frame, x, y):
                    out[x, y] = look(cell, skull() if hidden is None else skull() | hidden)
        _BOARDS[key] = out
        while len(_BOARDS) > 8:
            _BOARDS.popitem(last=False)
    _BOARDS.move_to_end(key)
    return dict(_BOARDS[key])


def lit(frame):
    """The cells of FRAME that show a plain rune with a light over it (LIT). The enhanced runes are found by their mean colour (phone/tools/enhanced.py), and the light of a sticky rune gives a plain one the
    same: a sticky Light rune was planned as an enhanced one, with the route through it (issue #169). turn.py and special_cells.py leave these cells out of the enhanced ones."""
    return {cell for cell, look in board_looks(frame).items() if look.kind in LIT}
