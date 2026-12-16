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

Work order 77 (user, 2026-12-12, shown the picture p01.png of emulator tour 2; the skill 符石轉光 says "at the end of the turn every rune of
the same kind as the runes at the specified positions becomes Light"):
  POSITION yellow corner brackets around a cell: "the brackets mark those specified positions and are only information; the runes inside
        play normally" (user: "correct"). Four olive-yellow blocks (RGB about 175,168,13, 15 px on the 540x1170 frame) sit on the corners
        of the cell. A corner patch of 12x12 px (2 px in from the cell corner) is yellow when 60 % of its pixels pass H 22-38, S >= 170, V >= 120;
        the cell has a bracket when 3 of its 4 corner patches are yellow (the bottom ones can fade). p01.png: both bracket cells 0.82-0.90 on
        all four corners, the cells next to them at most 0.18 on two; no other cell of the saved boards (see test_wo77.py). The rune inside is
        read like the rune under a skull (base colour of the disc). phone/puzzle-outline.js has the same test (detectBrackets) so that the
        puzzle-outline detector does not take the glow lines of a bracket for an outline.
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
POSITION_SHARE = 0.6
POSITION_CORNERS = 3
# Work order 89: the brackets PULSE. At the dim end of the pulse the two bottom corners fade (0.14 to 0.48 of the patch, phone frames of 2026-12-15, 為歌姬獻上喝采 W1
# m90) while the two top corners stay (0.82 to 0.92). That is a bracket too: both top patches at POSITION_DIM_TOP or more and the two bottom patches together at
# POSITION_DIM_BOTTOM or more. Over the 1,696 saved 540x1170 frames of the main folder this fires on the two dim frames of m90 and on no other frame.
POSITION_DIM_TOP = 0.75
POSITION_DIM_BOTTOM = 0.4
POSITION_PATCH = 12
POSITION_INSET = 2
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


# Work order 93 (item 1): the END mark seen from the red sparks alone. The ring test above counts narrow runs on one circle (radius 43 to 52) and misses the sparks of 2026-12-16
# when they are few or lie over a neighbour (m355 on a Light rune: 5 runs, m399 on a glass rune: 8 runs but 6 on the neighbour, m158 and m400: 4 and 5 runs). The sparks are bright
# red SLIVERS that point away from the rune: a connected red component (area 6 to 600 px, length at least 2 times its width) whose long axis points at the cell centre (cosine at
# least SPARK_COS), whose centroid is 30 to 70 px from that centre and which does not come nearer than 26 px to it (a Fire rune, a flame badge, a burn overlay and a heart are
# blobs or sit inside the disc). The sparks of a neighbour that spill over the border point at THEIR centre, so they count for the END cell, not for the neighbour (m400: END 7,
# the neighbour 2). Measured on the 22 frames of 諸神 (b/) with a GO tag and a known END: END cell 4 to 16 sparks, the best other cell 1 to 4; on the 208 frames without a GO tag
# (frost, burn, grid, shocked, flame badges, the 虛之印記 flower, GO sparks) no frame has a best cell above 6 and every one of those has a second cell at the same count (a tie).
SPARK_MIN = 4
SPARK_COS = 0.85
SPARK_ELONG = 2.0
SPARK_AREA = (6, 600)
SPARK_RADIUS = (30, 70)
SPARK_INNER = 26


def spark_scores(frame):
    """Per cell, the number of red sparks (slivers pointing at the cell centre). 5x6 array of ints."""
    b = board(frame)
    hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    red = (((h <= 8) | (h >= 170)) & (s >= 110) & (v >= 190)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(red, connectivity=8)
    centres = np.array([[x*90 + 45, y*90 + 45] for y in range(5) for x in range(6)], float)
    out = np.zeros(30, int)
    for i in range(1, count):
        if not SPARK_AREA[0] <= stats[i, cv2.CC_STAT_AREA] <= SPARK_AREA[1]:
            continue
        ys, xs = np.nonzero(labels[stats[i, cv2.CC_STAT_TOP]:stats[i, cv2.CC_STAT_TOP] + stats[i, cv2.CC_STAT_HEIGHT],
                                   stats[i, cv2.CC_STAT_LEFT]:stats[i, cv2.CC_STAT_LEFT] + stats[i, cv2.CC_STAT_WIDTH]] == i)
        pts = np.stack([xs + stats[i, cv2.CC_STAT_LEFT], ys + stats[i, cv2.CC_STAT_TOP]], 1).astype(float)
        mid = pts.mean(0)
        weights, vectors = np.linalg.eigh(np.cov((pts - mid).T))
        if weights[1] < 1e-6 or np.sqrt(weights[1] / max(weights[0], 1e-3)) < SPARK_ELONG:
            continue
        axis = vectors[:, 1]
        offsets = mid - centres
        radius = np.hypot(offsets[:, 0], offsets[:, 1])
        for k in np.flatnonzero((radius >= SPARK_RADIUS[0]) & (radius <= SPARK_RADIUS[1])):
            if abs(float(offsets[k] @ axis)) / radius[k] >= SPARK_COS and np.hypot(*(pts - centres[k]).T).min() >= SPARK_INNER:
                out[k] += 1
    return out.reshape(5, 6)


def find_end(frame):
    """(x, y) of the END mark or None. The sparks test (spark_scores) decides: at least SPARK_MIN sparks, at least 2 more than any other cell and at least twice
    as many. The ring test of work order 44 is the second opinion for a frame that the sparks test does not decide; when both name a cell they must name the same one."""
    sparks = spark_scores(frame)
    order = np.argsort(sparks, axis=None)[::-1]
    best, second = int(sparks.flat[order[0]]), int(sparks.flat[order[1]])
    by_sparks = None
    if best >= SPARK_MIN and best >= second + 2 and best >= 2*second:
        y, x = np.unravel_index(order[0], sparks.shape)
        by_sparks = (int(x), int(y))
    runs = spike_runs(frame)
    order = np.argsort(runs, axis=None)[::-1]
    best, second = int(runs.flat[order[0]]), int(runs.flat[order[1]])
    by_ring = None
    if best >= END_MIN and best >= END_RATIO * max(second, 1):
        y, x = np.unravel_index(order[0], runs.shape)
        by_ring = (int(x), int(y))
    if by_sparks and by_ring and by_sparks != by_ring:
        return None
    return by_sparks or by_ring


def skull_score(frame, x, y):
    corner = cv2.cvtColor(cell_of(board(frame), x, y)[30:90, 30:90], cv2.COLOR_BGR2GRAY)
    return float(cv2.matchTemplate(corner, template('skull'), cv2.TM_CCOEFF_NORMED).max())


def has_skull(frame, x, y):
    return skull_score(frame, x, y) >= SKULL_MIN


# Work order 77 round 2: the lower-right corner block of a position bracket covers part of a Pandora skull (real skull 0.94 plain, 0.73 with a block painted over it);
# inside brackets a skull is looked for with this lower limit (measured: no rune without a skull scores above 0.44 on p01, the two phone frames with brackets and the plain boards).
SKULL_IN_BRACKET_MIN = 0.55


def skull_in_bracket(frame, x, y):
    return skull_score(frame, x, y) >= SKULL_IN_BRACKET_MIN


def base_colour(frame, x, y, skull=False, tag=False, glow=False, iced=False):
    """Base colour name of the rune from its uncovered part: the median hue of saturated, not-too-bright pixels
    of the central disc, without the skull corner and without white or spike pixels. ICED (work order 77): a partly iced rune shows only
    its top; the ice crystals (white and deep blue shards) cover the lower part and would pull the hue to blue, so only the rows 0-38 of the cell count
    (the top of the cell: fz01.png of the emulator, six Light runes, and the saved iced crops of five colours read right; see test_wo77.py)."""
    c = cell_of(board(frame), x, y).copy()
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    yy, xx = np.mgrid[:90, :90]
    mask = (np.hypot(yy - 45, xx - 45) <= 30) & (s >= 70) & (v >= 80) & (v <= (255 if glow else 235))
    if skull:
        mask &= ~((yy >= 40) & (xx >= 45))
    if iced:
        # Work order 77 round 2: only rune colour counts, never the ice (white crystal pixels, blue shards): a hue read from ice would be a made-up colour.
        ice = (s <= 110) & (v >= 170) & (c[..., 0].astype(int) >= c[..., 2].astype(int) - 5)
        shard = (h >= 112) & (h <= 135) & (s >= 150)
        mask &= (yy <= 38) & ~ice & ~shard & (s >= 100)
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


def position_cells(frame):
    """The set of (x, y) cells with yellow corner brackets (work order 77), {} when none."""
    b = board(frame)
    hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV).astype(int)
    yellow = (hsv[..., 0] >= 22) & (hsv[..., 0] <= 38) & (hsv[..., 1] >= 170) & (hsv[..., 2] >= 120)
    last = 90 - POSITION_INSET - POSITION_PATCH
    found = set()
    for y in range(5):
        for x in range(6):
            corners, share = 0, {}
            for oy in (POSITION_INSET, last):
                for ox in (POSITION_INSET, last):
                    patch = yellow[90*y + oy:90*y + oy + POSITION_PATCH, 90*x + ox:90*x + ox + POSITION_PATCH]
                    share[oy, ox] = float(patch.mean())
                    corners += share[oy, ox] >= POSITION_SHARE
            top = min(share[POSITION_INSET, POSITION_INSET], share[POSITION_INSET, last])
            bottom = share[last, POSITION_INSET] + share[last, last]
            if corners >= POSITION_CORNERS or (top >= POSITION_DIM_TOP and bottom >= POSITION_DIM_BOTTOM):
                found.add((x, y))
    return found


def find_position(frame):
    """{(x, y): base colour name or None} of the runes inside yellow position brackets (information only: they play as that colour)."""
    return {cell: base_colour(frame, *cell) for cell in sorted(position_cells(frame), key=lambda c: (c[1], c[0]))}


# Work order 89: a SHOCKED rune (電擊, 諸神 W2: 8 Light runes; arena defenders 波羅斯 and 琳叩斯): a rune turned white with blue lightning round it. Measured per 90x90 cell of
# the 540x1170 frame: WHITE = share of pixels with S < 50 and V > 215, BLUE = share with H 100-130, S >= 80, V >= 190. The 8 shocked cells of gods-night/b/m32.ref.png and
# the single shocked cells of arena-1214/b1c/s6.png (5,0), arena-1214b/b2/w2a.png (3,4) and arena-1214c/b3/w4-x.png (0,4) measure WHITE 0.28-0.47, BLUE 0.11-0.28;
# no other cell of these four frames has WHITE >= 0.26 together with BLUE >= 0.10 (the nearest: WHITE 0.26 with BLUE 0.001, a plain enhanced Light rune; WHITE 0.17 with BLUE 0.26,
# a glass shield). The lightning flickers: the same cell measured 0.28 in one gate capture and 0.43 in the next, so the limits sit below the lowest positive.
# Review 89 round 2 (M3): a Water rune under a white 連環光牢 beam (gods-night/b/m39: white 0.26-0.27, blue 0.080-0.082) and one inside a white puzzle outline (gods-night/pc/t1c, w9g:
# white 0.22-0.25, blue 0.34) read as shocked with the first limits (0.22 and 0.08); with 0.26 and 0.10 none of the beam, outline and static frames of the phone folders listed in the
# tests does, and the 11 shocked cells above keep their margin (lowest positive: white 0.279, blue 0.113).
SHOCK_WHITE = 0.26
SHOCK_BLUE = 0.10


def shock_scores(frame):
    """{(x, y): (white share, blue share)} of every cell of the board."""
    b = board(frame)
    hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    white = (s < 50) & (v > 215)
    blue = (h >= 100) & (h <= 130) & (s >= 80) & (v >= 190)
    out = {}
    for y in range(5):
        for x in range(6):
            sl = (slice(90*y, 90*y + 90), slice(90*x, 90*x + 90))
            out[(x, y)] = (float(white[sl].mean()), float(blue[sl].mean()))
    return out


def find_shocked(frame):
    """The set of (x, y) cells that look shocked (white with blue lightning). A frame in the middle of a dissolve or a flash can read like it: the caller names the cells and
    judges the rest (special_cells.PreTouch.shocked); this reading alone opens nothing."""
    return {cell for cell, (white, blue) in shock_scores(frame).items() if white >= SHOCK_WHITE and blue >= SHOCK_BLUE}


# Work order 89 (item 7): the 血浴地型 overlay (諸神 W7: 30 cells; the enemy skill: ending the move on one sets our attack to 0). A dim red tint lies over EVERY cell and the reader
# gets the colours wrong under it (m41: Wood and Water! on a board that was all Water). Measured per 90x90 cell: RED = share of pixels with R > 1.5 G + 8, R > 1.5 B + 8, 35 < R < 150
# (the tint is dim; a Fire rune is bright). gods-night/b/c41.ref.raw: every cell 0.30 to 0.60; over the 1,719 saved frames the third smallest cell of any other frame is 0.05 at most.
# The state is NAMED so that the hand-off is one line; the runes under it are NOT read (the reader is not confident on the fixture frames), the gate keeps refusing.
BLOODBATH_CELL = 0.20
BLOODBATH_CELLS = 28


def bloodbath_shares(frame):
    """The RED share of each of the 30 cells (row by row)."""
    b = board(frame).astype(float)
    r, g, bl = b[..., 2], b[..., 1], b[..., 0]
    red = (r > 1.5 * g + 8) & (r > 1.5 * bl + 8) & (r > 35) & (r < 150)
    return [float(red[90*y:90*y + 90, 90*x:90*x + 90].mean()) for y in range(5) for x in range(6)]


def find_bloodbath(frame):
    """True when at least BLOODBATH_CELLS of the 30 cells carry the dim red overlay of 血浴地型 (the whole board)."""
    return sum(share >= BLOODBATH_CELL for share in bloodbath_shares(frame)) >= BLOODBATH_CELLS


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
    (x, y) to the base colour name of the rune under the sign or glow; position maps (x, y) to the base colour of the rune inside yellow brackets."""
    def __init__(self, go, end, skulls, noentry=None, locked=None, position=None):
        self.go, self.end, self.skulls = go, end, skulls
        self.noentry, self.locked = noentry or {}, locked or {}
        self.position = position or {}   # work order 77: yellow position brackets, {(x, y): base colour or None}

    def explained(self):
        """Every cell that a known mark explains."""
        cells = set(self.skulls) | set(self.noentry) | set(self.locked) | set(self.position)
        return cells | {c for c in (self.go, self.end) if c}


class RouteIssue(Exception):
    """The GO and END marks of several captures do not make one route (work order 80)."""


def read_route(frames):
    """Work order 80: (go, end) read over several captures of one board. The END mark's red sparks animate and one capture can miss them (sat-1212: 2 of 36
    captures), so a mark seen in ANY capture counts. GO and END must each be seen at least once (END is only looked for in a capture that shows the GO tag, as in
    analyse), and a mark never in two places: two cells for GO or two for END raise RouteIssue. Returns (None, None) when no capture shows a GO tag;
    (go, None) when GO was seen and END never (the caller refuses)."""
    gos, ends = set(), set()
    for frame in frames:
        go = find_go(frame)
        if go is None:
            continue
        gos.add(go)
        end = find_end(frame)
        if end is not None:
            ends.add(end)
    if len(gos) > 1:
        raise RouteIssue(f'start_end_marks_moved:go_in_{len(gos)}_places:' + '+'.join(f'{x},{y}' for x, y in sorted(gos)))
    if len(ends) > 1:
        raise RouteIssue(f'start_end_marks_moved:end_in_{len(ends)}_places:' + '+'.join(f'{x},{y}' for x, y in sorted(ends)))
    return (next(iter(gos)) if gos else None), (next(iter(ends)) if ends else None)


def analyse(frame, route=None):
    """ROUTE: (go, end) read over several captures (read_route); the other marks are read from FRAME alone."""
    go = find_go(frame) if route is None else route[0]
    end = (find_end(frame) if go else None) if route is None else route[1]
    skulls = {(x, y) for y in range(5) for x in range(6) if has_skull(frame, x, y)}
    return Marks(go, end, skulls, find_noentry(frame), find_locked(frame), find_position(frame))
