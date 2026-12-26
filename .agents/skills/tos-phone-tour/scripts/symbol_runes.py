"""Read a rune by its SYMBOL, not by its colour (work order 96, items 3 and 4; issues #65 and the badge follow-up). No device access.

Why: the six runes of the game have a symbol in the middle of the gem that does not depend on the colour: Light a cross, Wood leaves, Water a swirl (a drop), Dark a moon, Fire a flame,
Heart a heart. Under 幽閉空間 every rune is black and white (2026-12-17, 第二間章 第一話 BOSS: the reader called all 30 cells `Hurricane`, the commander read the boards by the symbols and
typed them); under a full dragon-enhanced glow all 30 cells are washed out; a Heart under a butterfly badge has a red glow at its bottom edge that splits the colour vote into Heart and Fire
(`Badge?Heart/Fire`, arena 2026-12-17). The symbol tells them apart.

How: the edge map of the centre of the cell (grey, 60x60 from the cell's pixels 15 to 75, the corner of the badge masked, Sobel magnitude, normalised by its 95th percentile, blurred with a
Gaussian of sigma 2, centred, L2-normalised) is compared by cosine with the same map of the labelled cells (`fixtures/symbols/bw-cells.npz`: the 90 cells of the three black-and-white boards of
2026-12-17, labelled by the operator and checked by the commander; and the colour cells of `phone/tools/fixtures/badge-runes/`: 206 cells, plain and with the eye or butterfly badge). The class is
the one with the best template; the margin is the best similarity minus the best of any other class. A reading is CONFIDENT when the best similarity is at least SIM_MIN (0.6) and the margin at
least MARGIN_MIN (0.25).

Measured (replay): black-and-white boards, leave one board out (templates from two boards, test on the third): 90 of 90 cells right, lowest similarity 0.69, lowest margin 0.60 (the third board is the
dragon-enhanced glowing one, 30 cells of Light and Heart, with faint outlines). Colour fixtures, leave one KIND out (templates from the black-and-white cells and two of the three kinds eye, butterfly,
plain): eye 96 of 96, butterfly 50 of 50, plain 60 of 60, lowest similarity 0.89, lowest margin 0.45. The two arena cells of 2026-12-17: Heart 0.93, margin 0.71. A cell of a menu screen: 0.11 to
0.29 (no reading). Colours without a black-and-white sample are read from the colour fixtures (Wood and Water are the closest pair: margin 0.02 to 0.08 with black-and-white templates only, 0.48 or
more with the colour templates).

Work order 103 (issue #65, round 2 of the symbol reader; see REPORT.md "Work order 103"): a CHECKED reading (`read_checked`) for the black-and-white board and for the dragon-glow board.
The plain reading (`read_symbol`: similarity 0.6, margin 0.25) is unchanged: the badge cells and the END cell use it as before. The board readers use the checked reading:
  1. stricter numbers (similarity 0.70, margin 0.40; the lowest reading that was RIGHT on the 90 labelled cells with the production templates: 0.78 and 0.48);
  2. Dark and Heart are named only when a second cue agrees: the left-right symmetry of the edge map (a heart is symmetric, a crescent moon is not; black-and-white cells and colour fixtures:
     Heart 0.57 to 0.85 on 62 cells, Dark at most 0.39 on 43 cells; work order 107 review: the Dark at 5,4 of 地獄級 W1 measures 0.41 and 0.42 on two captures, limit 0.46: the least room of the three limits). On a WASHED glow Dark the symmetry rises to 0.54 (no gap to the Heart minimum), so under the glow the rim hues are the
     second cue: a symbol-only Heart needs a rim with no Dark-band hue, a symbol-only Dark needs a Dark-band rim. A SHOCKED Dark (three recordings, 1,225 frames with the board at rest,
     `symbol_tables.py` table 6) is named by the plain symbol on 57 frames, 18 of them as Heart; the checked reading names it on 15, each time Dark. (Until 2026-12-27 this text said "Heart on
     252 of 257 frames": those frames came after the move, with a real Heart in the cell.) A shock stays a state of its own (the gate's lightning test names it; the black-and-white path
     explains only the labels that black and white makes);
  3. a PALE Water gem under the glow (the white wash hides the swirl and the hue) is named by its SILHOUETTE (a drop with a point at the top; IoU with the mean Water gem of the colour
     fixtures) AND the blue of its rim, both. A cell that reads nothing stays a question.
"""
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks

SIM_MIN = 0.6
MARGIN_MIN = 0.25
LETTER_NAME = {'l': 'Light', 'g': 'Wood', 'w': 'Water', 'd': 'Dark', 'f': 'Fire', 'h': 'Heart'}
NAME_LETTER = {v: k for k, v in LETTER_NAME.items()}
BW_CELLS = HERE / 'fixtures/symbols/bw-cells.npz'
DRAGON_BADGE = HERE / 'fixtures/symbols/dragon-badge.npz'
COLOUR_FIXTURES = HERE.parents[3] / 'phone/tools/fixtures/badge-runes'
_YY, _XX = np.mgrid[:60, :60]
_BADGE = np.hypot(_YY - 7, _XX - 53) <= 24
_CENTRE = np.hypot(_YY - 30, _XX - 30) <= 29
_MASK = _CENTRE & ~_BADGE
_templates = None


def crop(patch):
    """The 60x60 grey centre of a 90x90 cell (BGR or grey)."""
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY) if patch.ndim == 3 else patch
    return gray[15:75, 15:75]


def feature(centre):
    """The unit-length edge-map vector of a 60x60 grey centre."""
    c = cv2.GaussianBlur(centre.astype(np.float32), (0, 0), 1.0)
    mag = np.hypot(cv2.Sobel(c, cv2.CV_32F, 1, 0), cv2.Sobel(c, cv2.CV_32F, 0, 1))
    mag[~_MASK] = 0
    mag = np.clip(mag / (np.percentile(mag[_MASK], 95) + 1e-6), 0, 1.5)
    v = cv2.GaussianBlur(mag, (0, 0), 2.0)[_MASK]
    v = v - v.mean()
    return v / (np.linalg.norm(v) + 1e-9)


def templates():
    """[(feature, letter)] of the stored black-and-white cells and the colour fixtures (loaded once)."""
    global _templates
    if _templates is None:
        out = []
        if BW_CELLS.is_file():
            data = np.load(BW_CELLS)
            out += [(feature(c), str(l)) for c, l in zip(data['cells'], data['labels'])]
        names = {'light': 'l', 'wood': 'g', 'water': 'w', 'dark': 'd', 'fire': 'f', 'heart': 'h'}
        for path in sorted(COLOUR_FIXTURES.glob('*.png')):
            parts = path.stem.split('-')
            letter = names.get(parts[-2])
            if letter and parts[0] in ('badge', 'plain'):
                image = cv2.imread(str(path))
                if image is not None and image.shape == (90, 90, 3):
                    out.append((feature(crop(image)), letter))
        _templates = out
    return _templates


def classify_patch(patch):
    """(letter, similarity, margin, second letter) of a 90x90 cell; letter None when there are no templates."""
    t = templates()
    if not t:
        return None, 0.0, 0.0, None
    f = feature(crop(patch))
    best = {}
    for tf, letter in t:
        s = float(f @ tf)
        if s > best.get(letter, -9):
            best[letter] = s
    order = sorted(best, key=best.get, reverse=True)
    return order[0], best[order[0]], best[order[0]] - best[order[1]], order[1]


def read_symbol(frame, x, y):
    """(colour name or None, similarity, margin): the rune at (x, y) of a 540x1170 frame by its symbol. The colour is named only for a CONFIDENT reading (SIM_MIN, MARGIN_MIN)."""
    letter, sim, margin, _ = classify_patch(marks.cell_of(marks.board(frame), x, y))
    if letter and sim >= SIM_MIN and margin >= MARGIN_MIN:
        return LETTER_NAME[letter], round(sim, 2), round(margin, 2)
    return None, round(sim, 2), round(margin, 2)


# ------------------------------------------------------------------------------------------------ the checked reading (work order 103)
STRICT_SIM = 0.70      # black-and-white and glow boards: the lowest RIGHT reading of the 90 labelled cells with the production templates was 0.78 (and 0.48 margin); 0.6 is the old number
STRICT_MARGIN = 0.40
HEART_MIRROR_MIN = 0.50    # Heart: left-right symmetry of the edge map 0.57 to 0.85 on 62 cells (30 black-and-white, 32 colour); the glow board 0.68 to 0.81
DARK_MIRROR_MAX = 0.46     # Dark: at most 0.39 on 43 cells (9 black-and-white 0.09, 34 colour 0.36); a WASHED glow Dark 0.30 to 0.54 (see the docstring: the rim hues decide there)
RIM_PIXELS = 100           # the rim of a washed gem keeps this many saturated pixels (the pale Water gem of 12-17: 223)
RIM_SHARE = 0.85


def mirror_score(patch):
    """The left-right symmetry (correlation of the edge-magnitude map of the centre with its mirror image) of a 90x90 cell: a heart is symmetric (0.57 to 0.85), a crescent moon is not (at
    most 0.39); the other symbols are in between or below."""
    return mirror_of_centre(crop(patch))


def mirror_of_centre(centre):
    """mirror_score of the 60x60 grey centre of a cell (the stored black-and-white cells are centres)."""
    c = cv2.GaussianBlur(centre.astype(np.float32), (0, 0), 1.0)
    mag = np.hypot(cv2.Sobel(c, cv2.CV_32F, 1, 0), cv2.Sobel(c, cv2.CV_32F, 0, 1))
    reg = cv2.GaussianBlur(mag[18:58, 4:56], (0, 0), 1.5)
    a = reg - reg.mean()
    b = a[:, ::-1]
    return float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def pair_ok(name, mirror):
    """Dark and Heart are the pair that a washed or lit rune confuses (review 101): the symmetry must agree with the name. Every other name passes."""
    if name == 'Heart':
        return mirror >= HEART_MIRROR_MIN
    if name == 'Dark':
        return mirror <= DARK_MIRROR_MAX
    return True


def read_checked(frame, x, y):
    """(colour name or None, similarity, margin, why) of the rune at (x, y): the CHECKED symbol reading of the board readers (work order 103). A name needs similarity STRICT_SIM and margin
    STRICT_MARGIN AND, for Dark and Heart, the symmetry cue (pair_ok). `why` says what refused it: '' (named), 'weak' (numbers under the limits), 'pair' (the symmetry says the other one)."""
    patch = marks.cell_of(marks.board(frame), x, y)
    letter, sim, margin, _ = classify_patch(patch)
    if not letter or sim < STRICT_SIM or margin < STRICT_MARGIN:
        return None, round(sim, 2), round(margin, 2), 'weak'
    name = LETTER_NAME[letter]
    if not pair_ok(name, mirror_score(patch)):
        return None, round(sim, 2), round(margin, 2), 'pair'
    return name, round(sim, 2), round(margin, 2), ''


# ------------------------------------------------------------------------------------------------ black and white (幽閉空間)
MONO_COLOURED = 0.02   # a black-and-white rune has almost no coloured pixel (S >= 60 and V >= 15): measured 0.00 on the three boards; a colour rune has 0.3 and more
MONO_CELLS = 26        # a black-and-white board has at least this many grey cells


def is_grey(frame, x, y):
    """True when the cell has no colour: under MONO_COLOURED of the pixels of its disc (radius 36, the corner of a badge left out) are saturated and not black (S >= 60, V >= 15: a DIMMED or fading colour board keeps its saturation and is not grey: median coloured share 0.4 to 0.6 on the faded arena frames, at most 0.016 on the three black-and-white boards)."""
    cell = marks.cell_of(marks.board(frame), x, y)
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
    disc = (np.hypot(_Y90 - 45, _X90 - 45) <= 36) & ~(np.hypot(_Y90 - 22, _X90 - 68) <= 26)
    coloured = (hsv[..., 1] >= 60) & (hsv[..., 2] >= 15) & disc
    return float(coloured.sum()) / float(disc.sum()) < MONO_COLOURED


_Y90, _X90 = np.mgrid[:90, :90]


def monochrome_board(frame):
    """{(x, y): (colour name, similarity, margin) or (None, sim, margin)} of the 30 cells when the board is black and white (at least MONO_CELLS grey cells), else None. A cell that is
    not grey on such a board is read like the others; the caller judges `confident`."""
    grey = [(x, y) for y in range(5) for x in range(6) if is_grey(frame, x, y)]
    if len(grey) < MONO_CELLS:
        return None
    return {(x, y): read_checked(frame, x, y)[:3] for y in range(5) for x in range(6)}


# ------------------------------------------------------------------------------------------------ the dragon badge (龍族強化: 劍骨熔毀, 純真狩獵 ...)
DRAGON_MIN = 0.8
_badge_template = None


def dragon_template():
    global _badge_template
    if _badge_template is None:
        _badge_template = np.load(DRAGON_BADGE)['template'].astype(np.float32) if DRAGON_BADGE.is_file() else False
    return _badge_template


def dragon_score(frame, x, y):
    """The best normalised correlation of the grey badge patch (the upper right 46x46 pixels of the cell) with the emblem of the dragon badge (22x22); 0.0 without a template.
    Measured: the 30 cells of the colour board m1c 0.91 to 1.00, the 30 cells of the glowing black-and-white board b3c 0.97 to 1.00; the 214 cells of the eye, butterfly and plain fixtures at most 0.45
    (a 36x36 template that includes the disc and the ring reached 0.74 on the eye badge: the emblem alone separates)."""
    template = dragon_template()
    if template is False:
        return 0.0
    cell = cv2.cvtColor(marks.cell_of(marks.board(frame), x, y), cv2.COLOR_BGR2GRAY)
    patch = cell[0:46, 44:90].astype(np.float32)
    return float(cv2.matchTemplate(patch, template, cv2.TM_CCOEFF_NORMED).max())


def has_dragon_badge(frame, x, y):
    return dragon_score(frame, x, y) >= DRAGON_MIN


HUE_SHARE = 0.85
HUE_PIXELS = 900
_BADGE_DISC = np.hypot(_Y90 - 22, _X90 - 68) <= 26


def hue_vote(frame, x, y):
    """(colour name or None, share, pixels): the hue vote of the saturated pixels of the central disc WITHOUT the corner of the badge (the badge disc is dark and its gold ring is Light-coloured:
    marks.read_cell counted it and read the glowing Dark of story-1217 m1c at 5,1 only 0.75). A colour is named at HUE_SHARE (0.85) of the votes on at least HUE_PIXELS pixels."""
    hsv = cv2.cvtColor(marks.cell_of(marks.board(frame), x, y), cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    mask = (np.hypot(_Y90 - 45, _X90 - 45) <= 30) & (s >= 70) & (v >= 80) & ~_BADGE_DISC
    hues = h[mask]
    if len(hues) < HUE_PIXELS:
        return None, 0.0, len(hues)
    votes = {name: int(((hues >= low) & (hues <= high)).sum()) for name, low, high in marks._HUE_NAMES}
    votes['Fire'] = int(((hues <= 13) | (hues >= 177)).sum())
    best = max(votes, key=votes.get)
    share = votes[best] / len(hues)
    return (best if share >= HUE_SHARE else None), round(share, 2), len(hues)


HUE_ALONE_MEDIAN = (142, 153)   # a Dark named by the hue vote ALONE: the median hue of its saturated pixels sits in the middle of the Dark band (150 on the washed Dark of 12-17, 5,1 and 0,4 in every phase); a hue shift of +8 (a Heart-band reading) is no Dark
HUE_ALONE_HEART_MAX = 0.10      # and few pixels are in the Heart band (the real washed Dark: 0.04 to 0.06 at the edge of the gem; a hue shift of +8 puts most of them there)


def hue_alone_ok(frame, x, y, name):
    """Round 2 of work order 103 (review, Low): a colour named by the hue vote ALONE needs a second cue. Only a Dark can pass: its median hue lies inside HUE_ALONE_MEDIAN and the Heart band
    holds at most HUE_ALONE_HEART_MAX of the pixels (a Dark that the hue vote calls Heart, and a Heart by hue alone, is no answer: a Heart has the symbol). Every other colour passes."""
    if name == 'Heart':
        return False
    if name != 'Dark':
        return True
    hsv = cv2.cvtColor(marks.cell_of(marks.board(frame), x, y), cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    hues = h[(np.hypot(_Y90 - 45, _X90 - 45) <= 30) & (s >= 70) & (v >= 80) & ~_BADGE_DISC]
    if len(hues) == 0:
        return False
    return HUE_ALONE_MEDIAN[0] <= float(np.median(hues)) <= HUE_ALONE_MEDIAN[1] and float(((hues >= 157) | (hues <= 13)).mean()) <= HUE_ALONE_HEART_MAX


def rim_shares(frame, x, y, s_min=70):
    """(pixels, {'Water': share, 'Dark': share, 'Heart/Fire': share}) of the saturated pixels (S >= s_min = 70, V >= 80) of the central disc without the badge corner, by hue band: the RIM of a washed
    gem keeps its colour when the middle is white (the pale Water gem of 12-17: 223 pixels, hue 90 to 113, all Water). Work order 103."""
    hsv = cv2.cvtColor(marks.cell_of(marks.board(frame), x, y), cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    hues = h[(np.hypot(_Y90 - 45, _X90 - 45) <= 30) & (s >= s_min) & (v >= 80) & ~_BADGE_DISC]
    if len(hues) == 0:
        return 0, {}
    return len(hues), {'Water': float(((hues >= 89) & (hues <= 122)).mean()),
                       'Dark': float(((hues >= 123) & (hues <= 156)).mean()),
                       'Heart/Fire': float(((hues >= 157) | (hues <= 13)).mean())}


# ------------------------------------------------------------------------------------------------ the silhouette of a pale Water gem (work order 103)
SILHOUETTE_MIN = 0.88      # IoU with the mean Water gem: Water 0.90 to 0.97 (206 fixtures, template without the kind tested), every other colour at most 0.84
SILHOUETTE_MARGIN = 0.04   # and this much better than the best other colour
PALE_RIM_SATURATION = 50   # the rim of a washed Water gem: saturated pixels (S >= 50) in the Water hue band: 99 to 105 pixels at 94 to 100 percent on the board of 12-17 (the frame e2: 62, not enough)
PALE_RIM_PIXELS = 80
PALE_RIM_SHARE = 0.90
_GEM_V = 130
_silhouettes = None


def gem_mask(patch):
    """The gem body of a 90x90 cell as a 0/1 mask: bright pixels (V >= 130: the cell background is dark brown), closed and opened, the badge corner cleared. A glow or a white wash does not
    change the SHAPE of the gem."""
    v = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)[..., 2]
    m = (v >= _GEM_V).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    m[np.hypot(_Y90 - 22, _X90 - 68) <= 28] = 0
    return m.astype(np.float32)


def silhouettes():
    """{letter: mean gem mask (0/1) of the colour fixtures of that colour} (loaded once; plain, eye and butterfly cells)."""
    global _silhouettes
    if _silhouettes is None:
        names = {'light': 'l', 'wood': 'g', 'water': 'w', 'dark': 'd', 'fire': 'f', 'heart': 'h'}
        masks = {}
        for path in sorted(COLOUR_FIXTURES.glob('*.png')):
            parts = path.stem.split('-')
            letter = names.get(parts[-2])
            if letter and parts[0] in ('badge', 'plain'):
                image = cv2.imread(str(path))
                if image is not None and image.shape == (90, 90, 3):
                    masks.setdefault(letter, []).append(gem_mask(image))
        _silhouettes = {l: (np.mean(m, axis=0) > 0.5).astype(np.float32) for l, m in masks.items() if len(m) >= 10}
    return _silhouettes


def silhouette_read(frame, x, y):
    """(best letter or None, IoU with it, margin to the second) of the gem shape of the cell against the mean gems of the colour fixtures."""
    t = silhouettes()
    if len(t) < 6:
        return None, 0.0, 0.0
    m = gem_mask(marks.cell_of(marks.board(frame), x, y))
    score = {l: float((m * g).sum() / max(1.0, ((m + g) > 0).sum())) for l, g in t.items()}
    order = sorted(score, key=score.get, reverse=True)
    return order[0], score[order[0]], score[order[0]] - score[order[1]]


def pale_water(frame, x, y):
    """'Water' for a washed-out gem that has the SILHOUETTE of a Water gem (IoU >= SILHOUETTE_MIN, SILHOUETTE_MARGIN better than every other colour) AND whose rim is blue (PALE_RIM_PIXELS
    saturated pixels (PALE_RIM_*), PALE_RIM_SHARE of them in the Water hue band); else None. Both are needed: a shape alone is not a colour."""
    letter, iou, margin = silhouette_read(frame, x, y)
    if letter != 'w' or iou < SILHOUETTE_MIN or margin < SILHOUETTE_MARGIN:
        return None
    n, share = rim_shares(frame, x, y, s_min=PALE_RIM_SATURATION)
    if n < PALE_RIM_PIXELS or share.get('Water', 0.0) < PALE_RIM_SHARE:
        return None
    return 'Water'


def glow_evidence(frame, x, y):
    """(colour name or None, how) of a cell under the dragon glow by the PLAIN reading of work order 96: the symbol at similarity 0.6 and margin 0.25, else the hue vote, 'both' when they agree,
    (None, 'conflict') when two confident readings differ, (None, 'unreadable') when neither reads. It is the EVIDENCE that a typed letter is checked against (a typed letter that differs from
    it is refused: the stricter direction); a cell is ACCEPTED only by glow_cell."""
    symbol, _, _ = read_symbol(frame, x, y)
    hue, _, _ = hue_vote(frame, x, y)
    if symbol and hue and symbol != hue:
        return None, 'conflict'
    if symbol and hue:
        return symbol, 'both'
    if symbol:
        return symbol, 'symbol'
    if hue:
        return hue, 'hue'
    return None, 'unreadable'


def glow_cell(frame, x, y):
    """(colour name or None, how) of a cell under the glow of the dragon badge, ACCEPTED for the solver. Work order 103: the sources are the CHECKED symbol (read_checked), the plain symbol
    when the hue vote agrees, the hue vote (badge corner left out; at least 900 pixels and 85 percent) and, for a washed-out Water gem, the silhouette with the blue rim (pale_water).
      'both'       two sources agree (a hue vote and a symbol)
      'symbol'     the checked symbol alone; a Dark or Heart also needs the symmetry cue (read_checked) and its rim hues not to say the other (rim_shares: a Heart has no Dark-band rim, a Dark has one)
      'hue'        the hue vote alone (it needs 900 saturated pixels: only a gem that keeps its colour has them); only a Dark, with its median hue in the middle of the Dark band (hue_alone_ok)
      'silhouette' a pale Water gem: the drop silhouette and the blue rim
      (None, 'conflict') two confident sources differ; (None, 'pair') Dark or Heart and a second cue says no (also a Heart or an off-centre Dark by hue alone); (None, 'unreadable') nothing reads."""
    checked, _, _, why = read_checked(frame, x, y)
    loose, _, _ = read_symbol(frame, x, y)
    hue, _, _ = hue_vote(frame, x, y)
    symbol = checked or loose
    if symbol and hue and symbol != hue:
        return None, 'conflict'
    if symbol and hue:
        return symbol, 'both'
    if checked:
        if checked in ('Dark', 'Heart') and not is_grey(frame, x, y):   # a grey (black-and-white) cell has no rim hue to check
            n, share = rim_shares(frame, x, y)
            if n < RIM_PIXELS or (checked == 'Heart' and share['Dark'] > 0.10) or (checked == 'Dark' and share['Dark'] < RIM_SHARE):
                return None, 'pair'
        return checked, 'symbol'
    if why == 'pair':
        return None, 'pair'
    if hue:
        if not hue_alone_ok(frame, x, y, hue):
            return None, 'pair'
        return hue, 'hue'
    if loose is None and pale_water(frame, x, y):   # a cell whose plain symbol names a colour is not a pale Water (review 103, Low)
        return 'Water', 'silhouette'
    return None, 'unreadable'


def has_dragon_board(frame):
    return all(has_dragon_badge(frame, x, y) for y in range(5) for x in range(6))


def dragon_board(frame):
    """{(x, y): (colour name or None, how)} for a board whose cells ALL carry the dragon badge (the glow washes the colour out; see glow_cell, the ACCEPTED readings); None when not every cell
    has the badge."""
    if not has_dragon_board(frame):
        return None
    return {(x, y): glow_cell(frame, x, y) for y in range(5) for x in range(6)}


def dragon_readings(frame):
    """(accepted, evidence) of a dragon board in ONE pass (has_dragon_board once, glow_cell once per cell): the two dicts of dragon_board and dragon_evidence; (None, None) when the board is no
    dragon board. Review 103 (Low): the gate used to read every cell twice and test the badge three times."""
    if not has_dragon_board(frame):
        return None, None
    accepted, evidence = {}, {}
    for y in range(5):
        for x in range(6):
            name, how = glow_cell(frame, x, y)
            accepted[(x, y)] = (name, how)
            evidence[(x, y)] = (name, how) if name else glow_evidence(frame, x, y)
    return accepted, evidence


def dragon_evidence(frame):
    """{(x, y): (colour name or None, how)}: what a typed letter is checked against on a dragon board: the accepted reading where there is one, else the plain reading (glow_evidence); None
    when the board is no dragon board. A typed letter that differs from a name here is refused (work order 103: the stricter direction, and the Dark typed as Heart of 12-17 is caught)."""
    if not has_dragon_board(frame):
        return None
    out = {}
    for y in range(5):
        for x in range(6):
            name, how = glow_cell(frame, x, y)
            out[(x, y)] = (name, how) if name else glow_evidence(frame, x, y)
    return out


# ------------------------------------------------------------------------------------------------ the unsure badge cell (Badge?A/B)
def decide_badge(frame, cell, candidates):
    """The colour name of a refused or unsure badge cell when its SYMBOL names one of the two CANDIDATES (colour names, from `Badge?A/B`) with a confident reading; else None.
    A symbol that names a colour outside the candidates is a disagreement with the hue vote: None (the cell stays unsure)."""
    name, sim, margin = read_symbol(frame, *cell)
    return name if name in set(candidates) else None


def shock_refusal(frame, silhouette=None):
    """None, or why a black-and-white board (SILHOUETTE None) or a dragon board (SILHOUETTE: its pale Water cells) is refused for a cell that may be SHOCKED: the words of the gate
    (special_cells._shock_hand), of the tool path (turn.symbol_exempt) and of `describe`. A pale Water gem that its silhouette does not read trips the white-with-blue test too (the glow phase
    `e2` of 2026-12-17, cell 0,2): with no lightning on a dragon board the words ask for a new capture first (review 103, Low)."""
    lit = marks.halo_cells(frame)
    cells = lit | (marks.find_shocked(frame) - set(silhouette or ()))
    if not cells:
        return None
    where = ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))
    if silhouette is not None and not lit:
        return (f'cell(s) {where} look shocked (white with blue, but no lightning): a pale Water gem looks the same in some phases of the glow. Capture again 1 to 2 s later. '
                'If that capture says the same, or the enemy skill has 電擊: HAND, the commander reads the board')
    return (f'cell(s) {where} look shocked (lightning or white with blue arcs): a shocked rune cannot be read by its symbol and the reader gives it the label of the glow. '
            'HAND: the commander reads the board (a 電擊 in the enemy skill means the same)')


def describe(frame):
    """Lines that say what the symbol reader makes of a 540x1170 frame: 'black-and-white', 'dragon' or 'neither', then the 5 rows (a letter per cell; `-` no answer, `!` conflict, `p` the pair rule said no);
    a last line `the gate refuses the board: ...` when a cell may be shocked."""
    mono = monochrome_board(frame)
    if mono is not None:
        rows = [''.join(NAME_LETTER[mono[(x, y)][0]] if mono[(x, y)][0] else '-' for x in range(6)) for y in range(5)]
        why = shock_refusal(frame)
        return ['kind black-and-white', 'rows ' + ' '.join(rows), f'lowest similarity {min(v[1] for v in mono.values()):.2f}, lowest margin {min(v[2] for v in mono.values()):.2f}',
                'every cell reads' if all(v[0] for v in mono.values()) else 'NOT every cell reads: the board is refused'] + ([f'the gate refuses the board: {why}'] if why else [])
    glow = dragon_board(frame)
    if glow is not None:
        sign = {'conflict': '!', 'pair': 'p', 'unreadable': '-'}
        rows = [''.join(NAME_LETTER[glow[(x, y)][0]] if glow[(x, y)][0] else sign[glow[(x, y)][1]] for x in range(6)) for y in range(5)]
        silhouette = sorted(c for c, (n, how) in glow.items() if how == 'silhouette')
        why = shock_refusal(frame, silhouette)
        return ['kind dragon-enhanced (glow)', 'rows ' + ' '.join(rows), 'by silhouette (needs the typed board to agree): ' + (' '.join(f'{x},{y}' for x, y in silhouette) or 'none'),
                'every cell reads' if all(v[0] for v in glow.values()) else 'some cells do not read: the gate refuses the board. Capture again 1 to 2 s later'] + ([f'the gate refuses the board: {why}'] if why else [])
    return ['kind neither: this reader says nothing about the board']


if __name__ == '__main__':   # python symbol_runes.py FRAME [FRAME ...]  (reads only: no device, no write)
    import shock_colour
    for argument in sys.argv[1:]:
        print(argument)
        for line in describe(shock_colour.load(argument)):
            print('  ' + line)
