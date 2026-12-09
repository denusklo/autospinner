"""Enhanced runes (white sparkle) play as their base colour (user rule, 2026-12-09). Read-only helpers, no device access.

Why the colour was misread (work order 48, arena battle 5 wave 4, phone/screenshots/arena-t1/w4b5-now.png):
 1. autospin.js reads ONE frame (--turn-frame). Enhanced Dark has the mean colour (225,77,237): red and blue are over the
    glow threshold, so the cell is the electric candidate "Water^". The flicker test that rejects it needs several frames.
 2. The 1-NN classifier (phone/datasets/cells model) knows only 10 enhanced crops (light 5, heart 2, dark 2, fire 1,
    water 0, wood 0). It reads (5,1) as dark:enhanced (distance 0.28, right) but the enhanced Heart at (0,4) as
    light:enhanced (0.31 against heart:enhanced 0.56): its base colour for enhanced runes is unreliable, its VARIANT is not.
The mean colour of an enhanced rune sits on one of five signatures (autospin.js SIGNATURES, measured live), far from the
others and far from the electric arcs, so the base colour comes from it. A cell is accepted only if the classifier ALSO
calls it enhanced (not shocked or any other variant): that is the guard against a shock that looks like a bright rune.
"""
import math
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

ENHANCED_RGB = {'w': (118, 193, 239), 'f': (246, 101, 67), 'l': (241, 188, 51), 'd': (225, 77, 237),
                'h': (253, 183, 204), 'g': (31, 220, 41)}
# Work order 62: enhanced Wood was measured on the three user-answered crops (b1 0,0; v3after 2,2; c2aafter 0,1): (31,220,41)
# twice and (51,184,62) in another animation phase. A letter may have more than one signature.
MORE_RGB = {'g': ((51, 184, 62),)}
ELECTRIC_RGB = ((172, 248, 247), (191, 251, 250))
NAMES = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}
LETTER_OF = {v.lower(): k for k, v in NAMES.items()}
TOL = 30.0          # mean colour within this distance of the signature (work order 62: 15 -> 30; the enhanced Dark rows of relic-run w4 sit at 24-25 from the signature, the next signature is 82+ away)
MARGIN = 30.0       # the next enhanced signature is at least this much farther
MAX_CLASSIFIER_DISTANCE = 0.80  # 1-NN distance for "the classifier is sure it is an enhanced rune" (right cells: 0.08-0.31, the animated Dark rows of relic-run w4 0.65-0.70; work order 62 raised it from 0.45; every other glowing candidate of the saved boards is not read as enhanced at all, or at 1.13 and more: blessed shields)
PATCH_HALF, PATCH_STEP = 55, 5  # the patch of autospin.js cellStats on the 1080x2340 frame
DATA = Path(os.environ.get('TOS_CELLS_DATA') or Path(__file__).resolve().parents[1] / 'datasets' / 'cells')


def mean_rgb(full, x, y):
    """Mean (r, g, b) of the cell patch, the same measure as autospin.js. FULL is a 1080x2340 BGR frame."""
    cx, cy = 90 + 180 * x, 1330 + 180 * y
    p = full[cy - PATCH_HALF:cy + PATCH_HALF + 1:PATCH_STEP, cx - PATCH_HALF:cx + PATCH_HALF + 1:PATCH_STEP].reshape(-1, 3)
    b, g, r = p.mean(axis=0)
    return (float(r), float(g), float(b))


def glow_candidate(rgb):
    """autospin.js isElectricGlow: at least two channels near white. One frame cannot tell it from an enhanced rune."""
    return ((rgb[0] > 210) + (rgb[1] > 210) + (rgb[2] > 205)) >= 2


def colour_base(rgb):
    """Letter of the enhanced signature that RGB sits on, or None if it is not clearly one of them."""
    best = {}
    for letter, sig in ENHANCED_RGB.items():
        best[letter] = min(math.dist(rgb, s) for s in (sig, *MORE_RGB.get(letter, ())))
    ranked = sorted((d, letter) for letter, d in best.items())
    d, letter = ranked[0]
    if d > TOL or ranked[1][0] - d < MARGIN:
        return None
    if any(math.dist(rgb, e) <= d for e in ELECTRIC_RGB):
        return None
    return letter


@lru_cache(maxsize=4)
def _model(path, mtime):
    with np.load(path, allow_pickle=False) as m:
        return m['x'], [str(v) for v in m['base']], [str(v) for v in m['variant']]


def classifier_cell(full, x, y, data=None):
    """(base, variant, distance) of the nearest crop of the 1-NN cell classifier. Read-only: nothing is written."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import layout
    from model_store import rune_path
    from train_cell_classifier import features
    data = Path(data) if data else DATA
    path = rune_path(data)
    feats, bases, variants = _model(str(path), path.stat().st_mtime_ns)
    b = layout.load().board()
    cell = full[b['top'] + b['cell'] * y:b['top'] + b['cell'] * (y + 1), b['left'] + b['cell'] * x:b['left'] + b['cell'] * (x + 1)]
    d = np.linalg.norm(feats - features(cell), axis=1)
    i = int(d.argmin())
    return bases[i], variants[i], float(d[i])


def exemplar_distance(full, x, y, base, exemplars):
    """Distance of the cell to the nearest answered crop of enhanced runes of BASE (inf if there is none). EXEMPLARS:
    [(base, BGR 180x180 crop)] or a function that returns it (work order 62: a user answer teaches the kind)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import layout
    from train_cell_classifier import features
    if callable(exemplars):
        exemplars = exemplars()
    mine = [crop for b, crop in (exemplars or ()) if b == base]
    if not mine:
        return float('inf')
    b = layout.load().board()
    cell = full[b['top'] + b['cell'] * y:b['top'] + b['cell'] * (y + 1), b['left'] + b['cell'] * x:b['left'] + b['cell'] * (x + 1)]
    f = features(cell)
    return float(min(np.linalg.norm(f - features(crop)) for crop in mine))


def resolve(full, cells, data=None, colour=None, exemplars=None):
    """Judge CELLS [(x, y)] that a one-frame read called the electric candidate (autospin label Water^).

    FULL: 1080x2340 BGR frame for the classifier. COLOUR: the frame that autospin saw (nearest-neighbour enlargement of a
    half-size capture), for the mean colour; default FULL.

    Returns {(x, y): note} for every cell that is an enhanced rune with a confident base colour; note is a dict with
    letter, name, rgb, classifier (base, variant, distance). Cells that are not returned stay unknown or special.

    EXEMPLARS (work order 62): the cell classifier knows few enhanced crops (no Water, no Wood), so it calls the glowing
    enhanced Water of arena-1209 t4 and Wood of v3 "normal". The user answered those cells as enhanced: that teaches the kind.
    When the colour is on a signature and the classifier does not say enhanced, the cell is still accepted if its look is
    within MAX_CLASSIFIER_DISTANCE of an answered enhanced crop of the SAME base colour (classifier = ('answer', 'enhanced', d)).
    """
    accepted = {}
    for x, y in cells:
        rgb = mean_rgb(full if colour is None else colour, x, y)
        letter = colour_base(rgb)
        if letter is None:
            continue
        try:
            base, variant, distance = classifier_cell(full, x, y, data)
        except (OSError, ValueError, KeyError):
            continue   # no model: nobody confirms the variant, the cell stays unknown
        if variant != 'enhanced' or distance > MAX_CLASSIFIER_DISTANCE:
            # The answered crops may speak only where the classifier does not know the look: it says "normal" without being sure
            # (distance above the old limit 0.45; arena-1209 t4 Water and v3 Wood: 0.56). A special variant (shocked, locked, iced,
            # ...), a confident "normal" and an "enhanced" that is too far away are evidence against and are never overruled.
            unsure = variant == 'normal' and distance > 0.45
            taught = exemplar_distance(full, x, y, NAMES[letter].lower(), exemplars) if exemplars is not None and unsure else float('inf')
            if taught > MAX_CLASSIFIER_DISTANCE:
                continue
            base, variant, distance = NAMES[letter].lower(), 'enhanced', taught
            accepted_by = 'answer'
        else:
            accepted_by = 'classifier'
        accepted[(x, y)] = dict(letter=letter, name=NAMES[letter], rgb=tuple(round(v) for v in rgb),
                                classifier=(base, variant, round(distance, 3)), by=accepted_by,
                                overridden=LETTER_OF.get(base) != letter)
    return accepted


def describe(cell, note):
    x, y = cell
    text = (f'enhanced rune at {x},{y} plays as {note["name"]}: mean colour {note["rgb"]} sits on the enhanced '
            f'{note["name"]} signature; ' + (f'it looks like an enhanced {note["classifier"][0]} rune that the user answered '
            f'(distance {note["classifier"][2]})' if note.get('by') == 'answer' else
            f'classifier says {note["classifier"][0]}:{note["classifier"][1]} (distance {note["classifier"][2]})'))
    if note['overridden']:
        text += f'; the classifier base {note["classifier"][0]} is overridden by the colour signature'
    return text
