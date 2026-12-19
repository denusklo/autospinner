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
    return {(x, y): read_symbol(frame, x, y) for y in range(5) for x in range(6)}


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


def glow_cell(frame, x, y):
    """(colour name or None, how) of a cell under the glow of the dragon badge: the symbol when confident, else the hue vote (badge corner left out) when confident, 'both' when they agree and
    (None, 'conflict') when two confident readings differ; (None, 'unreadable') when neither reads (a pale Water gem: the white wash hides the swirl and the hue)."""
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


def dragon_board(frame):
    """{(x, y): (colour name or None, how)} for a board whose cells ALL carry the dragon badge (the glow washes the colour out; see glow_cell); None when not every cell has the badge."""
    for y in range(5):
        for x in range(6):
            if not has_dragon_badge(frame, x, y):
                return None
    return {(x, y): glow_cell(frame, x, y) for y in range(5) for x in range(6)}


# ------------------------------------------------------------------------------------------------ the unsure badge cell (Badge?A/B)
def decide_badge(frame, cell, candidates):
    """The colour name of a refused or unsure badge cell when its SYMBOL names one of the two CANDIDATES (colour names, from `Badge?A/B`) with a confident reading; else None.
    A symbol that names a colour outside the candidates is a disagreement with the hue vote: None (the cell stays unsure)."""
    name, sim, margin = read_symbol(frame, *cell)
    return name if name in set(candidates) else None
