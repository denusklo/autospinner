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
  LOCKED   lock glow ("each locked rune cleared = team attack -20%"). Work order 175: read on each rune by itself, for all six
        colours, by the light that lies over the plain rune (rune_light.py); at least LOCK_MIN_RUNES on the board.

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
NOENTRY_WEAK = 0.75     # work order 127: the sign in its brighter phase (0.80 and 0.81 on the two recorded cells), accepted only with the context of find_noentry
NOENTRY_WEAK_CONTEXT = 3
# Issue #177: the ORANGE sign over a Light rune. The grey picture does not match it (score 0.24), so it has a picture of its own (fixtures/marks/noentry-light.png, from two cells of gods-night/b/m144). Measured on
# 5,940 recorded boards: 181 signed Light runes on 39 of them (each one looked at) score 0.980 to 0.998, with hue 15 or 16, saturation 210 to 219 and value 132 to 147; a plain Light rune scores 0.908 at most, with
# hue 22 or 23, also on a dimmed screen. No other cell is named.
ORANGE_MIN = 0.95
ORANGE_HUE, ORANGE_S, ORANGE_V = (13, 19), (200, 230), (120, 160)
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
        gray = name in ('go', 'noentry', 'noentry-light')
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


def _spark_hits(frame):
    """Work order 96: every red spark sliver of the board with the cells that it points at: [(pixels (n, 2) of x, y on the board, centroid (x, y), [cell indices 0..29])]."""
    b = board(frame)
    hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    red = (((h <= 8) | (h >= 170)) & (s >= 110) & (v >= 190)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(red, connectivity=8)
    centres = np.array([[x*90 + 45, y*90 + 45] for y in range(5) for x in range(6)], float)
    hits = []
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
        pointed = [int(k) for k in np.flatnonzero((radius >= SPARK_RADIUS[0]) & (radius <= SPARK_RADIUS[1]))
                   if abs(float(offsets[k] @ axis)) / radius[k] >= SPARK_COS and np.hypot(*(pts - centres[k]).T).min() >= SPARK_INNER]
        if pointed:
            hits.append((pts.astype(int), (float(mid[0]), float(mid[1])), pointed))
    return hits


def spark_scores(frame):
    """Per cell, the number of red sparks (slivers pointing at the cell centre). 5x6 array of ints."""
    out = np.zeros(30, int)
    for _, _, pointed in _spark_hits(frame):
        for k in pointed:
            out[k] += 1
    return out.reshape(5, 6)


# Work order 96 (item 2, issue #9 follow-up): the END sparks and what they touch. The sparks of the END cell spill over the border: the JS reader flags the neighbour `Light$` (its red-and-yellow
# test for the fire hazard `$` counts spark pixels on a Light rune), 2026-12-17: m5 `w2o` (END 1,4, neighbour 2,4), `w4i` (END 0,3, neighbour 0,2); on an enhanced rune the END cell itself reads no colour
# (`w4g`: END 2,0, enhanced Heart). The sparks are known pixels: the slivers that point at the END cell (the same ones that find the cell). They are painted out (inpaint, 2 px grown) and the
# cell is READ on the cleaned frame: the hue vote of read_cell for the neighbour, and for the END cell the same vote, else the symbol of the rune (review 96 round 1: the typed letter no
# longer names the colour; a pale enhanced Heart reads by its symbol).


def end_sparks(frame, end):
    """The sparks that belong to the END cell: [(pixels, centroid)] of the slivers pointing at it."""
    index = end[1]*6 + end[0]
    return [(pts, mid) for pts, mid, pointed in _spark_hits(frame) if index in pointed]


def spill_cells(frame, end):
    """The cells other than END that hold the centroid of at least one END spark (the cells that the sparks spill on)."""
    out = set()
    for _, (mx, my) in end_sparks(frame, end):
        cell = (int(mx // 90), int(my // 90))
        if cell != tuple(end) and 0 <= cell[0] < 6 and 0 <= cell[1] < 5:
            out.add(cell)
    return out


def clean_sparks(frame, end):
    """A copy of FRAME with the END sparks of the cell painted out (cv2.inpaint over the spark pixels grown by 2 px). Returns (clean frame, number of sparks)."""
    sparks = end_sparks(frame, end)
    if not sparks:
        return frame, 0
    mask = np.zeros(frame.shape[:2], np.uint8)
    for pts, _ in sparks:
        mask[620 + pts[:, 1], pts[:, 0]] = 255
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    return cv2.inpaint(frame, mask, 3, cv2.INPAINT_TELEA), len(sparks)


def end_neighbour_colour(frame, end, cell):
    """(colour name or None, share): the colour of a cell that the END sparks spill on, read on the frame with the sparks painted out (read_cell: 85 percent of the hue vote)."""
    clean, _ = clean_sparks(frame, end)
    return read_cell(clean, *cell)


def spill_red(frame, end, cell):
    """The share of CELL that is bright red (the spark colour) outside the END sparks (grown by 2 px). The sparks of END that spill on a neighbour leave 0.00 to 0.01; a fire-hazard
    cell has 0.06 and more, a Fire rune about 0.4."""
    hsv = cv2.cvtColor(cell_of(board(frame), *cell), cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((h <= 8) | (h >= 170)) & (s >= 110) & (v >= 190)
    mask = np.zeros(frame.shape[:2], np.uint8)
    for pts, _ in end_sparks(frame, end):
        mask[620 + pts[:, 1], pts[:, 0]] = 255
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    return float((red & ~(cell_of(mask[620:1070], *cell) > 0)).mean())


def end_colour(frame, end, letters=None, skull=False):
    """(colour name or None, how) of the END cell itself. The red sparks pull the median hue of base_colour (m400 of 2026-12-16: a Water rune read Light, 7 sparks; free-stage b_goend28: an
    enhanced Heart read Light on 8 frames and Water on 1), so the order is (review 96 round 1): the VOTE of read_cell on the frame with the sparks painted out ('cleaned'); the SYMBOL of the
    rune (symbol_runes, 'symbol'); a vote and a symbol that name different colours are NO ANSWER; only when neither reads, the old median hue ('hue'). There is no reading from the typed plan
    letter any more (round 1 removed it: a veto that cannot run must fail closed, and the typed letter alone proves nothing). (None, why) when nothing reads. LETTERS is kept for callers."""
    import symbol_runes
    clean, count = clean_sparks(frame, end)
    vote, _ = read_cell(clean, *end)
    symbol = symbol_runes.read_symbol(clean, *end)[0]
    if vote and symbol and vote != symbol:
        return None, f'conflict: the hue vote says {vote} and the symbol says {symbol}'
    if vote:
        return vote, 'cleaned'
    if symbol:
        return symbol, 'symbol'
    hue = base_colour(frame, *end, skull=skull)
    if hue:
        return hue, 'hue'
    return None, 'no colour can be read under the sparks (no hue vote, no symbol, no median hue)'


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


def noentry_scores(frame, picture='noentry'):
    tpl = template(picture)
    out = np.zeros((5, 6))
    for y in range(5):
        for x in range(6):
            value = cv2.cvtColor(cell_of(board(frame), x, y), cv2.COLOR_BGR2HSV)[..., 2]
            out[y, x] = float(cv2.matchTemplate(value, tpl, cv2.TM_CCOEFF_NORMED).max())
    return out


def find_noentry(frame):
    """{(x, y): base colour} of the runes under a no-entry sign ({} when none): the grey sign (Water was recorded), and the orange one over a Light rune (orange_signs). The base colour is the hue of
    the greyed rune; a cell whose colour is unreadable is left out (so its reader label still refuses). The callers play a colour only with the answer of the user for that colour."""
    stats = {(x, y): disc_stats(frame, x, y) for y in range(5) for x in range(6)}
    bright = sum(1 for _, s, v, _, _ in stats.values() if s >= 140 and v >= 170)
    if bright < NOENTRY_CONTEXT:
        return {}
    scores = noentry_scores(frame)
    found, weak = orange_signs(frame, stats), {}
    for (x, y), (_, s, v, _, _) in stats.items():
        if NOENTRY_S[0] <= s <= NOENTRY_S[1] and NOENTRY_V[0] <= v <= NOENTRY_V[1] and scores[y, x] >= NOENTRY_WEAK:
            colour = base_colour(frame, x, y)
            if colour:
                (found if scores[y, x] >= NOENTRY_MIN else weak)[(x, y)] = colour
    # Work order 127 (issue #6): ONE rune of a slashed colour can be in a brighter phase of the sign (preset-run/s4 p2a 5,2 and p2b 5,3: score 0.80 and 0.81, V 134 and 129 against 109 to 116 of the
    # other slashed Water runes of the same boards). It counts as slashed only when its dim look fits (the S and V limits above), its colour is a colour that already carries NOENTRY_WEAK_CONTEXT signs at
    # NOENTRY_MIN on this board, it is the only weak cell of that colour, and EVERY other rune of that colour on the board carries a sign at NOENTRY_MIN. Anything else stays unread (the callers stop).
    for cell, colour in weak.items():
        strong = {c for c, name in found.items() if name == colour}
        others = {(x, y) for y in range(5) for x in range(6) if (x, y) != cell and (x, y) not in strong and base_colour(frame, x, y) == colour}
        if len(strong) >= NOENTRY_WEAK_CONTEXT and sum(1 for name in weak.values() if name == colour) == 1 and not others:
            found[cell] = colour
    return found


def orange_signs(frame, stats):
    """{(x, y): 'Light'} of the Light runes under the orange no-entry sign (ORANGE_MIN). STATS: disc_stats of the 30 cells."""
    scores = noentry_scores(frame, 'noentry-light')
    return {(x, y): 'Light' for (x, y), (hue, s, v, _, _) in stats.items() if scores[y, x] >= ORANGE_MIN and all(low <= value <= high for value, (low, high) in ((hue, ORANGE_HUE), (s, ORANGE_S), (v, ORANGE_V)))}


def noentry_weak(frame):
    """{(x, y): score} of the cells that find_noentry accepts below NOENTRY_MIN (the brighter phase of the sign, work order 127): for the log line of the callers."""
    scores = noentry_scores(frame)
    return {cell: round(float(scores[cell[1], cell[0]]), 2) for cell, colour in find_noentry(frame).items() if NOENTRY_WEAK <= scores[cell[1], cell[0]] < NOENTRY_MIN}   # (an orange sign has 0.24 there)


# Work order 127 (the open point of work order 116): a rune under a 淨化印記 mark that ALSO carries a no-entry sign. The grey sign template (noentry_scores) is the picture of a dimmed Water rune under the sign
# and does not match the orange sign over a Light rune (gods-night/b c44-after.png, cells 3,0 4,0 2,2: score 0.24; under the mark its own picture reaches 0.69 only). What every recorded sign does is DIM the rune: the mean value of the central disc
# is 95 to 135 under the grey sign and 135 to 145 under the orange one, against 196 on the 46 recorded Light runes with the mark alone (daji-yizhuan) and 170 and more on a plain rune (the "bright rune"
# test of find_noentry). CLEAN_S and CLEAN_V are those bright limits: a rune under the mark that is below one of them is not a clean rune (a sign, a dim overlay or a pale rune): the gate refuses it by rule.
CLEAN_S = 140
CLEAN_V = 170
NOENTRY_ANY = 0.6   # the grey sign template on a marked rune: the recorded signs score 0.80 to 1.00, a rune without a sign 0.57 at most on the two slashed boards


def sign_over(frame, x, y):
    """Why the rune at (x, y) is not a CLEAN rune (a no-entry sign or another dim overlay lies over it), or None. Used for a rune under the 淨化印記 mark (work order 127)."""
    _, s, v, _, _ = disc_stats(frame, x, y)
    score = float(noentry_scores(frame)[y, x])
    if score >= NOENTRY_ANY:
        return f'the grey no-entry sign is on it (template score {score:.2f}, limit {NOENTRY_ANY})'
    if s < CLEAN_S or v < CLEAN_V:
        return (f'the rune is dimmed (disc saturation {s:.0f}, value {v:.0f}; a clean rune has at least {CLEAN_S} and {CLEAN_V}): a no-entry sign or another overlay lies over it '
                f'(the orange sign of gods-night/b c44-after.png measures value 135 to 145)')
    return None


# Work order 127 (issue #3): the STICKY look (a glow haze over the rune; a touch stops the move). state_kinds.hazy is the picture test (low saturation, a bright flat centre; no plain cell of 21,330
# passes it). Measured again on the recordings: 28 views of 6 sticky cells (relic-run of 2026-12-09: Water 2,3 and Heart 1,4; arena-1214 b4w5 Water 0,2 and Light 3,3, b5w5 Dark 2,1 and Heart 3,3) are
# all hazy and no other cell of those frames is. But a SHOCKED rune in its white phase is hazy too (arena-1214 a15b1w3 4,4, b1w4 5,0, b2w2 3,4): one capture cannot tell the two kinds, so the picture
# gives the POSITIONS and the kind must come from somewhere else (a user-answered exemplar that is close, or the operator's --sticky from the enemy text): see turn.sticky_marks.
# The colour under the glow: the centre is washed out (the median hue reader said Wood for a Heart on 3 of 3 views), the RING of the gem is not. sticky_colour names Water, Light or Dark when
# STICKY_RING_MIN of the saturated ring pixels are in that hue band (recorded: 0.92 to 1.00) and no confident symbol says another colour; Heart when the Heart band has STICKY_HEART_MIN, Heart and
# Fire band together STICKY_RING_MIN (a Heart rim reaches into the Fire band: recorded 0.87 to 1.00) AND the symbol reads Heart with confidence (a Fire rim under light can show Heart pink, so the ring
# alone never names Heart). Fire and Wood have NO recorded sticky sample: no answer (the callers stop by name).
# Work order 175 (issue #169): the haze is seen in some phases of the splash only (a sticky Light rune: 1 of 63 pictures), and in others the same rune looks like an enhanced one. The splash itself is seen in
# every phase: the plain rune lies whole below a light with hard edges (rune_light.py; 247 of 247 recorded pictures, also the one on which a new splash begins). So a sticky cell is one with the haze OR with
# the splash. The colour of a rune under the splash is the one of the saved rune that lies below it: Water and Light, the colours of the pictures of 2026-12-27 (242, three boards of the skill 黏腐之地).
# For every other colour nothing changed: the ring, and only with the haze.
STICKY_MAX = 6            # the most sticky cells a board may show (2 per wave were seen; 6 is the limit of unknown animation of drag.py --animated)
STICKY_RING_MIN = 0.85
STICKY_HEART_MIN = 0.25
STICKY_SAMPLED = ('Water', 'Light', 'Dark', 'Heart')
STICKY_WHOLE = ('Water', 'Light')   # the colours that `sticky_colour` reads from the rune below the splash


def splashed(frame):
    """{(x, y): rune_light.Look} of the cells that show the splash of a sticky rune (rune_light.py). Left out: beam rows; the GO cell (its white tag and green sparks are a light with hard edges too); and a
    board under an overlay that lays its own light on every rune (find_overlays: the white lines of the green grid)."""
    import rune_light   # it imports this module
    found = {cell: look for cell, look in rune_light.board_looks(frame).items() if look.kind == 'splash'}
    if found and find_overlays(frame):
        return {}
    if found:
        rows, go = _state_kinds().shot_rows(board(frame)), find_go(frame)
        found = {cell: look for cell, look in found.items() if cell[1] not in rows and cell != go}
    return found


def _state_kinds():
    import sys
    sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))
    import state_kinds
    return state_kinds


def sticky_look(frame):
    """{(x, y): (S, V, gradient)} of the cells with the look of a sticky rune, outside beam rows and glass shields: the glow haze (state_kinds.hazy) or the splash (`splashed`, work order 175). Positions only:
    a shocked rune in its white phase has the haze too."""
    state_kinds = _state_kinds()
    b = board(frame)
    rows, splash = state_kinds.shot_rows(b), splashed(frame)
    out = {}
    for y in range(5):
        for x in range(6):
            cell = cell_of(b, x, y)
            if (x, y) in splash or (y not in rows and state_kinds.hazy(cell) and state_kinds.blessed_score(cell) < state_kinds.BLESSED_MIN):
                out[(x, y)] = tuple(round(v) for v in state_kinds.haze(cell))
    return out


def sticky_colour(frame, x, y):
    """(colour name or None, text): the colour of the rune under a sticky glow. Under a splash (work order 175) the saved rune that lies whole below it, for the colours of STICKY_WHOLE; else, and only with the
    haze, the ring of the gem (see STICKY_RING_MIN). None = no answer, never a guess."""
    import symbol_runes
    look = splashed(frame).get((x, y))
    if look is not None and look.colour in STICKY_WHOLE:
        return look.colour, f'the saved {look.colour} rune lies whole below the splash ({look.under} pixels are darker, {look.second} for the nearest other colour)'
    if look is not None and not _state_kinds().hazy(cell_of(board(frame), x, y)):
        return None, f'a splash on a {look.colour} rune without the haze: no sticky {look.colour} rune was recorded in this phase'
    shares = ring_shares(frame, x, y)
    if shares is None:
        return None, 'the ring of the rune has too few saturated pixels'
    symbol, similarity, margin = symbol_runes.read_symbol(frame, x, y)
    text = ', '.join(f'{name} {shares[name]:.2f}' for name in sorted(LETTERS, key=lambda n: -shares[n])[:2]) + f'; symbol {symbol or "not confident"} {similarity}/{margin}'
    best = max(LETTERS, key=lambda n: shares[n])
    if shares['Heart'] >= STICKY_HEART_MIN and shares['Heart'] + shares['Fire'] >= STICKY_RING_MIN:
        if symbol == 'Heart':
            return 'Heart', 'ring ' + text
        return None, f'the ring is pink ({text}): Heart needs a confident Heart symbol, and a sticky Fire rune was never recorded'
    if best in ('Water', 'Light', 'Dark') and shares[best] >= STICKY_RING_MIN:
        if symbol not in (None, best):
            return None, f'the ring says {best} and the symbol says {symbol} ({text})'
        return best, 'ring ' + text
    if best in ('Fire', 'Wood') and shares[best] >= STICKY_RING_MIN:
        return None, f'the ring says {best} ({text}): no sticky {best} rune was ever recorded, so the reading is not proven'
    return None, f'the ring names no colour ({text})'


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


# Work order 96 (item 1, issue #64): the shocked rune WITHOUT the white wash. A shocked Wood (潛能解放, 2026-12-17) is a cyan-green gem with blue lightning around it: its white share is
# 0.06 to 0.20 (the limit above is 0.26) and the test above never saw it (6 references, 5 refusals "Named as shocked but not recognised ... white 0.07"). A shocked Heart showed the same
# on 6 of 14 captures (blue 0.06 to 0.09). What every shocked cell shows, in every capture, is the lightning: bright blue arcs (B >= 170, B - R >= 40, B - G >= 25, V >= 170) in the
# corner zone of the cell outside the rune body (distance from the centre 43 px or more) and in at least three of the four corners (distance 40 or more). Measured per 90x90 cell
# on 40 cell readings of the pot-1217 captures (Wood and Light 6 captures each, Heart and Light 14 each, in fact 1.4 s apart (file times, review 101); the boards w2b2 and w2b3 give the true colours): shocked cells arc
# share 0.16 to 0.47 (35 of 40 at 0.20 or more); 168 readings of the cells around them: 0 to 0.19 (two of them pass with the limit 0.15, none with 0.20). A cell that one capture misses is
# proven by the SERIES (shocked_series: half of 4 to 8 captures; Wood 5 of 6, Heart 12 of 14, Light 6 of 6 and 14 of 14). The strict
# test above stays the test for "a cell looks shocked and is not named" (a neighbour's spill must never name a cell); this halo test only helps a cell that the plan NAMES. Where it
# is wrong: a frost overlay (寒之氣) and the blue position frames of the corner cells have a blue haze in the corners too (96 cells on 30 frames of 諸神 read like it): the halo test
# is not used on a frame that shows the frost overlay, and a cell that only the halo test passes is said so in the note of the gate.
SHOCK_ARC_SHARE = 0.20
SHOCK_ARC_CORNER = 0.09
SHOCK_ARC_CORNERS = 3
_GY, _GX = np.mgrid[:90, :90]
_ZONE = np.hypot(_GY - 45, _GX - 45)
_QUADS = [(_GY < 45) & (_GX < 45), (_GY < 45) & (_GX >= 45), (_GY >= 45) & (_GX < 45), (_GY >= 45) & (_GX >= 45)]


def halo_scores(frame):
    """{(x, y): (arc share in the corner zone, number of corners with arcs)} of every cell: the lightning of a shocked rune, whatever the colour of the rune."""
    b = board(frame).astype(int)
    hsv = cv2.cvtColor(board(frame), cv2.COLOR_BGR2HSV).astype(int)
    arc = (b[..., 0] >= 170) & (b[..., 0] - b[..., 2] >= 40) & (b[..., 0] - b[..., 1] >= 25) & (hsv[..., 2] >= 170)
    out = {}
    for y in range(5):
        for x in range(6):
            cell = arc[90*y:90*y + 90, 90*x:90*x + 90]
            share = float(cell[_ZONE >= 43].mean())
            corners = sum(float(cell[(_ZONE >= 40) & q].mean()) >= SHOCK_ARC_CORNER for q in _QUADS)
            out[(x, y)] = (share, corners)
    return out


def halo_cells(frame):
    """The cells whose lightning shows (arc share and corners above), none on a frame with the frost overlay (blue haze in the corners)."""
    if 'frost' in find_overlays(frame):
        return set()
    return {cell for cell, (share, corners) in halo_scores(frame).items() if share >= SHOCK_ARC_SHARE and corners >= SHOCK_ARC_CORNERS}


def shocked_named(frame, cells, halo=False):
    """{cell: 'white' | 'halo'} for each of the NAMED cells that looks shocked on this frame. One frame: the white-with-blue-lightning test only. With halo=True (a capture of a SERIES, see
    shocked_series) a cell that fails it may pass by its lightning (halo_cells). Review 96 round 1 (M): a plain cell between shocked runes passes the lightning test on one frame (4,1 of
    gods-night/b c32: a glass Water between three shocked Lights, 0.31 in 4 corners), so one frame never proves a cell by its lightning alone."""
    strict = find_shocked(frame)
    lit = halo_cells(frame) if halo and any(c not in strict for c in cells) else set()
    return {c: ('white' if c in strict else 'halo') for c in cells if c in strict or c in lit}


def shocked_series(frames, cells, need=0.5):
    """Work order 96: the named cells over a SERIES of captures (6 to 8, one after the other: the pulse hides the white wash in some of them). A cell looks shocked in the series when
    it passes shocked_named(halo=True) on at least NEED of the captures (and on at least two). Returns {cell: (captures that passed, captures)}; the caller judges (a cell that passes in
    fewer than NEED of them is not proven)."""
    counts = {c: 0 for c in cells}
    for frame in frames:
        for c in shocked_named(frame, cells, halo=True):
            counts[c] += 1
    return {c: (counts[c], len(frames)) for c in cells}


def series_proven(result, need=0.5):
    """The cells of a shocked_series result that are proven: passed in at least `need` of the captures and in at least two."""
    return {c for c, (hit, total) in result.items() if total and hit >= 2 and hit / total >= need}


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


# Work order 93 (item 2): the three board overlays that animate and made the board comparison before the touch refuse 16 sends (frost, snow), 3 (burn) and 1 (grid) on 2026-12-16.
# Each test sees the overlay from a picture feature that the enemy text names; the operator passes the name (drag.py --overlay NAME) and the comparison is limited only when the
# test agrees on the frame. Calibration frames (gods-night/b, 2026-12-16; read only): frost 精靈之力的共鳴 W2 (m373, m376, cd373, cd375, cd376), burn 千變萬化的贋造魔女 W1 (m388 to m391,
# cd390, cd391), grid 結界地型 on 暴風 BOSS bar 2 (m366 to m368, cd368).
#   frost  the frost lies on the board edge as a pale blue haze with snow: the share of pixels H 85-115, S 15-110, V >= 190 in the 14 px strips at the left, right and top edge of the board.
#          Frost frames 0.08 to 0.45 on all three (the live captures of the sends: 0.08 is the lowest, cd376); any other frame of the run at most 0.03. FROST_EDGE = 0.06 on all 3 strips (the bottom strip is not used: the frost is thin there).
#   burn   flames on columns 0 and 5: per cell (the 74x74 centre) the share of flame pixels (H <= 24 or >= 172, S >= 130, V >= 140) is >= 0.25 AND the share of pixels with a strong
#          vertical or horizontal gradient of V is >= 0.20 (the flame texture; a plain Fire rune has the colour but a smooth body: 0.18; burn cells 0.21 to 0.29 over the pulse). Burn frames: 9 or 10 of the 10 cells of columns
#          0 and 5; BURN_CELLS = 8 of 10 and at most BURN_OTHER = 3 cells outside these two columns (a board of Fire runes has many flame-coloured cells but no texture).
#   grid   the green frame of 結界地型 on the board edge: the share of green pixels (H 45-90, S >= 90, V >= 60) in the 8 px strips at the right, top and bottom edge is 0.36 to 0.56 on the
#          grid frames; any other frame at most 0.04. GRID_EDGE = 0.2 on all three. The grid is dim (median V of the green pixels 90 to 119 on the 5 frames);
#          a green beam of 連環光牢 over the board (gods-night/b/m39) has the same green strips (0.20 to 0.37) but is bright (median V 145 to 152): GRID_VALUE = 130 refuses it.
#          Work order 166 (the owner's battle of 2026-12-26): the grid PULSES, and at the top of its pulse it is nearly as bright as that beam: median V 82 to 140 over the 135 still pictures of that
#          battle (21 more for each step of the phase). 15 of them are above GRID_VALUE, and there the grid was not seen: a refused Go, a board read WITH the haze. Above GRID_VALUE the green edge
#          alone tells nothing, so the wood between the runes must show the picture of the grid too (grid_board.on_wood): 0.95 to 0.98 of it does on these 15 pictures, and 0.20 at most on each of
#          the 59 recorded pictures with that beam (30,410 recorded pictures; no other green light had such an edge).
FROST_EDGE = 0.06
BURN_FLAME = 0.25
BURN_GRAD = 0.20
BURN_CELLS = 8
BURN_OTHER = 3
GRID_EDGE = 0.20
GRID_VALUE = 130
OVERLAYS = ('frost', 'burn', 'grid')


def overlay_scores(frame):
    """The numbers behind find_overlays: dict(frost=[left, right, top], burn=(cells in columns 0 and 5, cells elsewhere), grid=[right, top, bottom])."""
    b = board(frame)
    hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    pale = (h >= 85) & (h <= 115) & (s >= 15) & (s <= 110) & (v >= 190)
    frost = [float(pale[:, :14].mean()), float(pale[:, -14:].mean()), float(pale[:14, :].mean())]
    green = (h >= 45) & (h <= 90) & (s >= 90) & (v >= 60)
    strips = ((slice(None), slice(-8, None)), (slice(0, 8), slice(None)), (slice(-8, None), slice(None)))
    grid = [float(green[sl].mean()) for sl in strips]
    grid_value = max(float(np.median(v[sl][green[sl]])) if green[sl].any() else 255.0 for sl in strips)   # a glowing green BEAM (連環光牢, m39) is bright: 145 to 152
    flame = ((h <= 24) | (h >= 172)) & (s >= 130) & (v >= 140)
    vv = v.astype(np.float32)
    grad = np.hypot(cv2.Sobel(vv, cv2.CV_32F, 1, 0), cv2.Sobel(vv, cv2.CV_32F, 0, 1)) > 250
    edge, other = 0, 0
    for y in range(5):
        for x in range(6):
            sl = (slice(90*y + 8, 90*y + 82), slice(90*x + 8, 90*x + 82))
            if flame[sl].mean() >= BURN_FLAME and grad[sl].mean() >= BURN_GRAD:
                if x in (0, 5):
                    edge += 1
                else:
                    other += 1
    return dict(frost=frost, burn=(edge, other), grid=grid, grid_value=grid_value)


def find_overlays(frame):
    """The set of overlay names ('frost', 'burn', 'grid') whose picture test agrees on this 540x1170 frame."""
    scores = overlay_scores(frame)
    found = set()
    if min(scores['frost']) >= FROST_EDGE:
        found.add('frost')
    if scores['burn'][0] >= BURN_CELLS and scores['burn'][1] <= BURN_OTHER:
        found.add('burn')
    if min(scores['grid']) >= GRID_EDGE and (scores['grid_value'] <= GRID_VALUE or _grid_on_wood(frame)):
        found.add('grid')
    return found


def typed_overlays(frame):
    """find_overlays for a TYPED plan (`drag.py --overlay NAME`, work orders 93 and 104). Its rules for what the haze hides were measured on the grid up to GRID_VALUE, so a brighter grid is not in this set:
    there a real mark off the route passed (review 166, M3: 126 of 198 painted ones). A plan of spin_one.py (grid_board.PLANNED) takes the grid out of the picture and does not ask this."""
    found = find_overlays(frame)
    return found - {'grid'} if 'grid' in found and overlay_scores(frame)['grid_value'] > GRID_VALUE else found


def _grid_on_wood(frame):
    import grid_board   # it imports this module
    return grid_board.on_wood(frame)


# Work order 93 (item 2): a cell reader that SAYS when it cannot read. Under frost or burn the reader of the solver (phone/autospin.js) read Light as Water (frost, 2026-12-16) because
# it always names a colour. This one names a colour only when 85 % of the saturated pixels of the central disc (S >= 100, V >= 100, radius 30) fall into the hue range of ONE colour
# and at least 900 of them exist; otherwise it returns None for the cell. Measured against the boards that the commander typed and sent (gods-night/b, plan BOARD_ROW lines):
# frost m373: 20 cells agree, 1 disagrees at the limit 0.70 (a Dark rune tinted blue, 0.71; None at 0.75), 9 unreadable; frost cd375: 21 agree, 0 disagree, 9 unreadable;
# burn m390, cd390: 20 agree, 0 disagree, the 10 flame cells of columns 0 and 5 unreadable (Fire 0.46 to 0.66); grid m368, plain m372, m399: 30 of 30 agree.
# Review 93 round 1 (M): the first limits (0.75, 500) held by a hair: a Dark rune under frost voted Water with share 0.772 on 474 pixels (cell 5,4 of m373 to m376, 13 captures, all
# wrong, the pixel counts 306 to 712). Now 0.85 and 900 pixels (a third of the disc): none of the 13 reads; boards that read before still read (grid 30 of 30, burn 20 of 30).
CELL_READ_SHARE = 0.85
CELL_READ_MIN = 900
_HUE_NAMES = (('Light', 14, 36), ('Wood', 37, 88), ('Water', 89, 122), ('Dark', 123, 156), ('Heart', 157, 176))


def read_cell(frame, x, y):
    """(colour name or None, share): the colour of the rune at (x, y) when the hue vote is clear, else None."""
    hsv = cv2.cvtColor(cell_of(board(frame), x, y), cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    mask = _DISC & (s >= 100) & (v >= 100)
    if int(mask.sum()) < CELL_READ_MIN:
        return None, 0.0
    hues = h[mask]
    votes = {name: int(((hues >= low) & (hues <= high)).sum()) for name, low, high in _HUE_NAMES}
    votes['Fire'] = int(((hues <= 13) | (hues >= 177)).sum())
    best = max(votes, key=votes.get)
    share = votes[best] / len(hues)
    return (best, round(share, 2)) if share >= CELL_READ_SHARE else (None, round(share, 2))


# Work order 108 (issues #10, #40): the colour under a GO tag that nothing else reads. The tag is a white plate on the middle of the rune; the burst of green and yellow sparks round it makes the hue
# vote of the whole disc useless on a PALE enhanced rune (the enhanced Heart of team 1-28: the free stage b_goend28, GO 0,0: no hue vote, symbol hidden by the plate: 8 of 8 captures). The RING of
# the gem (radius 28 to 42 px, without the plate and without the eye badge) still shows the rim colour. Its saturated pixels (S 60, V 100) are counted per hue band. It is evidence FOR a colour only:
# the plan letter may stand under a GO tag that nothing reads (the rule of work order 89, a badge board) when the ring supports that colour with RING_SUPPORT_MIN of its pixels (and a Fire also
# has no Heart-band pixels: a Fire rim is 0.00 in the Heart band on 226 recorded Fire cells, a Heart rim is 0.42 or more on 254 Heart cells). Measured: 2,744 plain cells and 196 GO/END cells of
# the recordings (support of the plan colour 0.55 and more where the hue reads); the pale Heart under GO: Heart band 0.34 to 0.42, every wrong colour at most 0.17 (Light), Fire band 0.44 to 0.54
# but then the Heart band is not 0.
RING_PIXELS = 150
RING_SUPPORT_MIN = 0.25
RING_FIRE_HEART_MAX = 0.05
_RY, _RX = np.mgrid[:90, :90]
_RING = (np.hypot(_RY - 45, _RX - 45) >= 28) & (np.hypot(_RY - 45, _RX - 45) <= 42) & ~(np.hypot(_RY - 22, _RX - 68) <= 26) & ~((_RY >= 18) & (_RY <= 72) & (_RX >= 12) & (_RX <= 80))
_BANDS = {name: (low, high) for name, low, high in _HUE_NAMES}


def ring_shares(frame, x, y):
    """{colour name: share of the saturated ring pixels in that hue band, 'n': pixels} of the gem ring of cell (x, y), or None when fewer than RING_PIXELS pixels are saturated."""
    hsv = cv2.cvtColor(cell_of(board(frame), x, y), cv2.COLOR_BGR2HSV).astype(int)
    hues = hsv[..., 0][_RING & (hsv[..., 1] >= 60) & (hsv[..., 2] >= 100)]
    if len(hues) < RING_PIXELS:
        return None
    out = {name: float(((hues >= low) & (hues <= high)).sum() / len(hues)) for name, (low, high) in _BANDS.items()}
    out['Fire'] = float(((hues <= 13) | (hues >= 177)).sum() / len(hues))
    out['n'] = len(hues)
    return out


def ring_supports(frame, x, y, name):
    """(True | False, text): the ring of the gem supports the colour NAME (see RING_SUPPORT_MIN). Never a reading on its own: it can only agree or refuse."""
    shares = ring_shares(frame, x, y)
    if shares is None:
        return False, 'the ring of the rune has too few saturated pixels'
    if shares[name] < RING_SUPPORT_MIN:
        best = max((n for n in LETTERS), key=lambda n: shares[n])
        return False, f'the ring of the rune shows {best} ({shares[best]:.2f}) and {name} only {shares[name]:.2f} (needs {RING_SUPPORT_MIN})'
    # Review 108 round 1 (Low): the colour must also be the LARGEST band. A Heart rim reaches into the Fire band (pink 177 and more) and the other way round, so Heart and Fire are measured
    # against the four other bands; every other colour against all five others.
    rivals = [n for n in LETTERS if n != name and not (name in ('Heart', 'Fire') and n in ('Heart', 'Fire'))]
    stronger = max(rivals, key=lambda n: shares[n])
    if shares[stronger] > shares[name]:
        return False, f'the ring of the rune shows {stronger} ({shares[stronger]:.2f}) more than {name} ({shares[name]:.2f})'
    if name == 'Fire' and shares['Heart'] > RING_FIRE_HEART_MAX:
        return False, f'the ring of the rune has Heart pink ({shares["Heart"]:.2f} of its pixels), a Fire rim has none'
    return True, f'ring support {shares[name]:.2f}'


# Work order 110 (issues #10, #40): the colour under a GO tag READ from the ring when nothing else reads it. The pale enhanced Heart of team 1-28 under GO (free stage b_goend28, 8 of 8 captures) has no
# hue vote, no median hue and a symbol that the plate hides, and the one-frame reader says `Water^`: the tools stopped `mark_colour_unreadable`. The ring of the gem (ring_shares) names ONE colour here:
# HEART, when the Heart band holds at least GO_RING_HEART_MIN of the ring, Heart band and Fire band together (a Heart rim reaches into the Fire band) at least GO_RING_PINK_MIN, and no other band more than
# GO_RING_OTHER_MAX. It never names another colour. Measured on the recordings (the plain and GO/END cells of 55 references, known letters): no other colour reaches Heart 0.28 together with Heart+Fire
# 0.75 and the others below 0.20 (Dark has Heart 0.23 at most and Heart+Fire 0.28 at most; a plain Fire rim has Heart 0.00 on 226 recorded cells, but a Fire rune with lightning, shock or frost at the rim has Heart 0.34 to 0.47 and the ring then names Heart: see the fire-ring crops of the goend-110 fixtures; the Light rune under an END mark has Heart 0.46 only because the red sparks fall into the
# ring: END is read another way and this function is for GO), 253 of 254 Heart cells reach it; the pale Heart under GO: Heart 0.34 to 0.42, Heart+Fire 0.88 to 0.94, the others 0.17 at most. Thin
# evidence for the pale case: ONE recording (8 captures); the caller therefore asks the ring on several captures (turn.mark_info) and the veto reads it again (marked_board.colour_under). The ring is the only cue on
# its own path (the plate hides the symbol); the median hue and the hue vote read first, and (review 110 round 2) their colour needs ring support too (go_colour).
GO_RING_HEART_MIN = 0.28
GO_RING_PINK_MIN = 0.75
GO_RING_OTHER_MAX = 0.20


def go_ring_colour(frame, x, y):
    """('Heart' | None, text): the colour that the ring of the gem names under a GO tag (see GO_RING_HEART_MIN); None when it names none."""
    shares = ring_shares(frame, x, y)
    if shares is None:
        return None, 'the ring of the rune has too few saturated pixels'
    other = max(shares[n] for n in ('Light', 'Wood', 'Water', 'Dark'))
    if shares['Heart'] >= GO_RING_HEART_MIN and shares['Heart'] + shares['Fire'] >= GO_RING_PINK_MIN and other <= GO_RING_OTHER_MAX:
        return 'Heart', f'ring: Heart {shares["Heart"]:.2f}, Fire band {shares["Fire"]:.2f}, other {other:.2f}'
    return None, f'the ring does not name Heart (Heart {shares["Heart"]:.2f}, Fire band {shares["Fire"]:.2f}, other {other:.2f})'


def go_colour(frame, cell, skull=False):
    """(colour name or None, how) under the GO tag at CELL: the median hue outside the tag ('median'), else the hue vote ('vote'), else the ring ('ring': only Heart, see go_ring_colour).

    Work order 110 round 2 (review 110, Medium 1): a 'median' or 'vote' colour is an answer only when the ring of the gem SUPPORTS THAT colour too (ring_supports: the same test as the plan letter
    of a badge board has). On a pale Heart under GO the median reader sees only the green burst (83 to 104 pixels, hue 45 to 60: the Wood band), and a ring that names Heart against a median
    that says Wood, or a ring that is too thin to say anything, is NO ANSWER (how = 'ring_refuses ...'), never the median alone and never the ring against the median (the rule that end_colour
    has for a vote against the symbol). Measured: every recorded GO cell that the median reads has ring support for the same colour (review 110: 111 of 111). turn.mark_info and the veto
    (marked_board.colour_under) read through this function. The gate (special_cells.PreTouch._colour_agrees) has its own path, because it compares with the letter of the plan: it asks the same
    ring for a median or vote colour, but the ring alone never names a colour there. (None, how): the numbers of the ring."""
    name = base_colour(frame, *cell, tag=True, skull=skull)
    how = 'median'
    if name is None:
        name = read_cell(frame, *cell)[0]
        how = 'vote'
    if name is not None:
        supported, why = ring_supports(frame, *cell, name)
        if supported:
            return name, how
        return None, f'ring_refuses the {how} colour {name}: {why}'
    name, why = go_ring_colour(frame, *cell)
    return (name, 'ring') if name else (None, f'no median hue, no hue vote, and {why}')


def check_typed_board(frame, letters):
    """Compare the plan's (typed) board LETTERS {(x, y): letter} with every cell that read_cell can read on FRAME. Returns (agree, disagree, unreadable): the cells."""
    agree, disagree, unreadable = [], [], []
    for y in range(5):
        for x in range(6):
            colour, _ = read_cell(frame, x, y)
            if colour is None:
                unreadable.append((x, y))
            elif letters.get((x, y)) == LETTERS[colour]:
                agree.append((x, y))
            else:
                disagree.append((x, y))
    return agree, disagree, unreadable


# Work order 93 (item 3): the 起動浮標 (buoy) of 千變萬化的贋造魔女 W2: "each turn one member shows the buoy; you may only start on the marked position (the character rune)". On the screen
# it is a yellow rhombus (H 18-34, S >= 130, V >= 190) that sits on the top edge of the portrait of that member and bobs up and down (centre y 492 to 543 on the 540x1170 frame; it
# moves to another member each turn). One connected yellow blob in the band y 458 to 600 that is 33 to 38 px wide, 45 to 50 px high and 450 to 620 px in area, whose centre lies
# within 14 px of the centre of a portrait slot (x = 45 + 90 * (slot - 1)). Calibration: gods-night/b m392 and cd392 (slot 4), m393, cd393, m394, cd394, m396, cd396 (slot 6) and
# relic9/G5/b a391, a392, c2, c3, f2, sd1, w2b (slots 4 and 6): 11 positives; the 265 reference frames of gods-night/b and the 240 frames of relic9 (G5, S7, G8) give no other blob
# of this size (the nearest: 16x16 px gold icons and a 26x10 px bar). Whether the buoy is on THAT portrait is the whole point: find_buoy returns the slot number or None, and None
# when two blobs qualify.
# The board of a buoy move is DIMMED until the first touch (the runes are tinted dark: every cell's disc mean V is 101 to 160 on m392 to m396 and the G5 frames, against at least 196
# on every ordinary board; a dark screen is no board: no cell below 90). When the finger goes down on the portrait the board lights up (cr396.mp4, frame 6 of the 30 fps cut).
BUOY_SIZE = ((33, 38), (45, 50), (450, 620))
BUOY_SLOT_X = 14
BUOY_BAND = (458, 600)
BUOY_DIM = (90, 170)


def find_buoy(frame):
    """The slot (1 to 6) whose portrait shows the 起動浮標 (yellow rhombus), or None (none, or two blobs of the right size)."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    yellow = ((h >= 18) & (h <= 34) & (s >= 130) & (v >= 190)).astype(np.uint8)
    yellow[:BUOY_BAND[0]] = 0
    yellow[BUOY_BAND[1]:] = 0
    yellow = cv2.morphologyEx(yellow, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, _, stats, centres = cv2.connectedComponentsWithStats(yellow, connectivity=8)
    slots = []
    for i in range(1, count):
        width, height, area = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT], stats[i, cv2.CC_STAT_AREA]
        if not (BUOY_SIZE[0][0] <= width <= BUOY_SIZE[0][1] and BUOY_SIZE[1][0] <= height <= BUOY_SIZE[1][1] and BUOY_SIZE[2][0] <= area <= BUOY_SIZE[2][1]):
            continue
        slot = int(centres[i][0] // 90) + 1
        if 1 <= slot <= 6 and abs(centres[i][0] - (45 + 90*(slot - 1))) <= BUOY_SLOT_X:
            slots.append(slot)
    return slots[0] if len(slots) == 1 else None


def buoy_dimmed(frame):
    """True when the board is the dimmed board of a buoy move: every one of the 30 cells has a disc mean V between BUOY_DIM[0] and BUOY_DIM[1]."""
    hsv = cv2.cvtColor(board(frame), cv2.COLOR_BGR2HSV)
    for y in range(5):
        for x in range(6):
            mean = float(hsv[90*y:90*y + 90, 90*x:90*x + 90, 2][_DISC].mean())
            if not BUOY_DIM[0] <= mean <= BUOY_DIM[1]:
                return False
    return True


# Issue #94: on the free custom stage the buoy stands on a BOARD cell (指定位置出現『起動浮標』, 只能在指定起動浮標位置起手). That one rune is at full brightness, the 29 others have the dimmed look of a buoy
# move, and the same yellow rhombus bobs over the rune, up to half a cell above it. Measured on free-1218/e_buoy s1 to s8 (one board): the rune 211 to 219, the others 103 to 130, yellow pixels of the
# rhombus 131 to 402 (131 where it fades). For the STATUS line only: no tool plans or sends by it.
BUOY_CELL_YELLOW = 60


def buoy_cell(frame):
    """The (column, row) of the board cell that shows the 起動浮標, or None."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    bright = []
    for y in range(5):
        for x in range(6):
            mean = float(hsv[620 + 90*y:710 + 90*y, 90*x:90*x + 90, 2][_DISC].mean())
            if mean < BUOY_DIM[0]:
                return None
            if mean > BUOY_DIM[1]:
                bright.append((x, y))
    if len(bright) != 1:
        return None
    x, y = bright[0]
    h, s, v = (hsv[575 + 90*y:710 + 90*y, 90*x:90*x + 90, i].astype(int) for i in range(3))
    return bright[0] if ((h >= 18) & (h <= 34) & (s >= 130) & (v >= 190)).sum() >= BUOY_CELL_YELLOW else None


def find_locked(frame):
    """{(x, y): colour name} of the runes under the lock glow, {} when fewer than LOCK_MIN_RUNES show it. Work order 175: each cell by itself and for all six colours (rune_light.py: the plain rune lies whole
    below a smooth light); before, only a board on which every Wood rune glows was known. A cell that the reader cannot decide is not in the answer: it stays a rune that no rule knows, and the tools stop.
    A shocked rune has a smooth light too (find_shocked, halo_cells: no locked one passes them), and so has a board under an overlay (find_overlays): no such cell is called locked."""
    import rune_light   # it imports this module
    locked = {cell: look.colour for cell, look in rune_light.board_looks(frame).items() if look.kind == 'lock'}
    if len(locked) < LOCK_MIN_RUNES or find_overlays(frame):
        return {}
    shocked = find_shocked(frame) | halo_cells(frame)
    locked = {cell: name for cell, name in locked.items() if cell not in shocked}
    return locked if len(locked) >= LOCK_MIN_RUNES else {}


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
