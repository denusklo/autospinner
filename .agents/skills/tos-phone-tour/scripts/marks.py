"""Recognise the 始終盾 start and end marks (GO tag, red-spike END) and the Pandora skull on a 540x1170 frame.

Why: autospin reads the cell under a GO tag as an electric candidate (`Water^`) and the user cannot answer per
pixel, because the marks move every turn. special_cells accepts these marks as KNOWN states (review_queue states
`go` and `end`; the Pandora 災害 skull is already user-verified as harmless) but only when the plan starts on the GO
cell and ends on the END cell. No device access.

Calibration (phone/screenshots, 300 unique boards without marks plus the four boards that have a GO tag):
  GO    white "GO" glyph template (fixtures/marks/go.png), best normalized correlation inside a cell:
        GO cells 0.89 to 1.00; every other cell of 300 boards at most 0.36. Limit GO_MIN = 0.6.
  END   narrow bright-red runs on a ring around the rune (spikes); the END cell must have at least END_MIN runs and
        END_RATIO times more than any other cell. END cells 7, 12, 10 runs, the best other cell 4. END is only
        looked for after a GO tag was found, so a false END cannot arise alone.
  skull grey skull template in the lower-right corner of a cell (fixtures/marks/skull.png): 0.89 to 1.00,
        limit SKULL_MIN = 0.8.

Work order 44 (review_queue states `no_solvable` and `locked`):
  NOENTRY  grey no-entry sign on a rune ("this colour cannot be cleared this turn"). The sign greys and dims the
        whole rune: disc mean S 86-100 and V 109-117 (a plain rune has S >= 154 and V >= 181), and the V channel
        correlates 0.97-1.00 with the template fixtures/marks/noentry.png (the 8 Water cells of arena-t1 r-u1; a plain
        board 0.57 at most; a screen that a dialog dims has dim runes everywhere and is not accepted: at least
        NOENTRY_CONTEXT other cells must be bright). Only a Water rune with the sign has been seen; any other
        colour has no template, so it is not recognised (the reader then still refuses).
  LOCKED   lock glow on every rune of one colour ("each locked rune cleared = team attack -20%"). The glow lifts
        the Wood rune to disc mean V >= LOCK_V (v2-now: 217-249; plain Wood at most 208 outside lock frames) with
        no white symbol (an enhanced rune has white symbol pixels). It is accepted only if ALL Wood runes of the
        board glow and there are at least LOCK_MIN_RUNES of them (the lock covers every rune of the colour). The glow
        pulses: a board at the dim end of the pulse is not recognised and then refuses (safe side). Only Wood
        was seen; no other colour is recognised.
"""
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
GO_MIN = 0.6
SKULL_MIN = 0.8
END_MIN = 6
END_RATIO = 1.4
NOENTRY_MIN = 0.9
NOENTRY_S = (70, 125)
NOENTRY_V = (95, 135)
NOENTRY_CONTEXT = 8
LOCK_V = 210
LOCK_VHI = 0.5
LOCK_WHITE_MAX = 0.02
LOCK_MIN_RUNES = 3
LETTERS = {'Water': 'w', 'Fire': 'f', 'Wood': 'g', 'Light': 'l', 'Dark': 'd', 'Heart': 'h'}
_ANGLES = np.deg2rad(np.arange(0, 360, 3))
_templates = {}


def template(name):
    if name not in _templates:
        gray = name in ('go', 'noentry')
        image = cv2.imread(str(HERE/'fixtures/marks'/f'{name}.png'), cv2.IMREAD_GRAYSCALE if gray else cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(f'fixtures/marks/{name}.png')
        _templates[name] = image if gray else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return _templates[name]


def board(frame):
    if frame.shape != (1170, 540, 3):
        raise ValueError('Expected a 540x1170 frame.')
    return frame[620:1070]


def cell_of(b, x, y):
    return b[90*y:90*y+90, 90*x:90*x+90]


def go_scores(frame):
    b = board(frame)
    tpl = template('go')
    out = np.zeros((5, 6))
    for y in range(5):
        for x in range(6):
            hsv = cv2.cvtColor(cell_of(b, x, y), cv2.COLOR_BGR2HSV)
            white = ((hsv[..., 1] < 40) & (hsv[..., 2] > 235)).astype(np.uint8) * 255
            out[y, x] = float(cv2.matchTemplate(white, tpl, cv2.TM_CCOEFF_NORMED).max())
    return out


def find_go(frame):
    """(x, y) of the GO tag or None. Two tags are not expected: refuse by returning None."""
    scores = go_scores(frame)
    hits = np.argwhere(scores >= GO_MIN)
    if len(hits) != 1:
        return None
    y, x = hits[0]
    return int(x), int(y)


def spike_runs(frame):
    """Per cell, the number of narrow bright-red runs on a ring around the cell centre (radius 43 to 52 px)."""
    b = board(frame)
    hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    red = ((h <= 8) | (h >= 172)) & (s >= 110) & (v >= 190)
    pad = 60
    padded = np.pad(red, pad)
    out = np.zeros((5, 6), int)
    for y in range(5):
        for x in range(6):
            cy, cx = y*90 + 45 + pad, x*90 + 45 + pad
            ring = np.zeros(len(_ANGLES), bool)
            for r in (43, 46, 49, 52):
                ys = (cy + r*np.sin(_ANGLES)).round().astype(int)
                xs = (cx + r*np.cos(_ANGLES)).round().astype(int)
                ring |= padded[ys, xs]
            if ring.all() or not ring.any():
                continue
            rolled = np.roll(ring, -int(np.flatnonzero(~ring)[0]))
            d = np.diff(np.concatenate([[0], rolled.astype(int), [0]]))
            starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
            out[y, x] = int(((ends - starts) <= 4).sum())
    return out


def find_end(frame):
    runs = spike_runs(frame)
    order = np.argsort(runs, axis=None)[::-1]
    best, second = int(runs.flat[order[0]]), int(runs.flat[order[1]])
    if best < END_MIN or best < END_RATIO * max(second, 1):
        return None
    y, x = np.unravel_index(order[0], runs.shape)
    return int(x), int(y)


def has_skull(frame, x, y):
    corner = cv2.cvtColor(cell_of(board(frame), x, y)[30:90, 30:90], cv2.COLOR_BGR2GRAY)
    return float(cv2.matchTemplate(corner, template('skull'), cv2.TM_CCOEFF_NORMED).max()) >= SKULL_MIN


def base_colour(frame, x, y, skull=False, tag=False, glow=False):
    """Base colour name of the rune from its uncovered part: the median hue of saturated, not-too-bright pixels
    of the central disc, without the skull corner and without white or spike pixels."""
    c = cell_of(board(frame), x, y).copy()
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    yy, xx = np.mgrid[:90, :90]
    mask = (np.hypot(yy - 45, xx - 45) <= 30) & (s >= 70) & (v >= 80) & (v <= (255 if glow else 235))
    if skull:
        mask &= ~((yy >= 40) & (xx >= 45))
    if tag:
        mask &= ~((yy >= 18) & (yy <= 72) & (xx >= 12) & (xx <= 80) & (s < 120))
    if int(mask.sum()) < 150:
        return None
    hue = int(np.median(h[mask]))
    for name, (low, high) in (('Light', (14, 36)), ('Wood', (37, 88)), ('Water', (89, 122)), ('Dark', (123, 156)), ('Heart', (157, 176))):
        if low <= hue <= high:
            return name
    return 'Fire' if (hue <= 13 or hue >= 177) else None


_yy, _xx = np.mgrid[:90, :90]
_DISC = np.hypot(_yy - 45, _xx - 45) <= 30


def disc_stats(frame, x, y):
    """(median hue of saturated disc pixels or -1, mean S, mean V, share of V > 235, share of white-ish pixels)."""
    hsv = cv2.cvtColor(cell_of(board(frame), x, y), cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = (hsv[..., i][_DISC] for i in range(3))
    sat = s >= 70
    hue = int(np.median(h[sat])) if sat.sum() >= 150 else -1
    return hue, float(s.mean()), float(v.mean()), float((v > 235).mean()), float(((s < 60) & (v > 220)).mean())


def noentry_scores(frame):
    tpl = template('noentry')
    out = np.zeros((5, 6))
    for y in range(5):
        for x in range(6):
            value = cv2.cvtColor(cell_of(board(frame), x, y), cv2.COLOR_BGR2HSV)[..., 2]
            out[y, x] = float(cv2.matchTemplate(value, tpl, cv2.TM_CCOEFF_NORMED).max())
    return out


def find_noentry(frame):
    """{(x, y): base colour} of the runes under a grey no-entry sign ({} when none). The base colour is the hue of
    the greyed rune; a cell whose colour is unreadable is left out (so its reader label still refuses)."""
    stats = {(x, y): disc_stats(frame, x, y) for y in range(5) for x in range(6)}
    bright = sum(1 for _, s, v, _, _ in stats.values() if s >= 140 and v >= 170)
    if bright < NOENTRY_CONTEXT:
        return {}
    scores = noentry_scores(frame)
    found = {}
    for (x, y), (_, s, v, _, _) in stats.items():
        if NOENTRY_S[0] <= s <= NOENTRY_S[1] and NOENTRY_V[0] <= v <= NOENTRY_V[1] and scores[y, x] >= NOENTRY_MIN:
            colour = base_colour(frame, x, y)
            if colour:
                found[(x, y)] = colour
    return found


def find_locked(frame):
    """{(x, y): 'Wood'} when every Wood rune of the board glows (at least LOCK_MIN_RUNES of them), else {}."""
    wood, glowing = [], []
    for y in range(5):
        for x in range(6):
            hue, s, v, vhi, white = disc_stats(frame, x, y)
            if 37 <= hue <= 88:
                wood.append((x, y))
                if v >= LOCK_V and vhi >= LOCK_VHI and white <= LOCK_WHITE_MAX:
                    glowing.append((x, y))
    if len(wood) >= LOCK_MIN_RUNES and len(glowing) == len(wood):
        return {cell: 'Wood' for cell in glowing}
    return {}


class Marks:
    """What analyse() found. go and end are (x, y) or None; skulls is a set of (x, y); noentry and locked map
    (x, y) to the base colour name of the rune under the sign or glow."""
    def __init__(self, go, end, skulls, noentry=None, locked=None):
        self.go, self.end, self.skulls = go, end, skulls
        self.noentry, self.locked = noentry or {}, locked or {}

    def explained(self):
        """Every cell that a known mark explains."""
        cells = set(self.skulls) | set(self.noentry) | set(self.locked)
        return cells | {c for c in (self.go, self.end) if c}


def analyse(frame):
    go = find_go(frame)
    end = find_end(frame) if go else None
    skulls = {(x, y) for y in range(5) for x in range(6) if has_skull(frame, x, y)}
    return Marks(go, end, skulls, find_noentry(frame), find_locked(frame))
