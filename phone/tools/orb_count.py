"""Count the white combo orbs (光球, skill 703) on a frozen PvE frame. Offline; no device, no solver.

The orbs are white discs with a clover ornament, a fixed size (about 58 px across) on the enemy area (rows about
150-1250 of the 1080 x 2340 frame). They are found by masked template matching (TM_CCOEFF_NORMED, disc mask) with a
template that is the median of twelve labelled orbs (fixtures/orbs/orb-template.png). The smaller status icon under
"CD" (about 40 px) matches far below the threshold and is not counted.

Independent evidence for the COMPLETE set: skill 703 places the orbs on a ring with equal angular gaps (the labelled
frames: 3, 4 and 5 orbs on the same circle of radius 203 around (539, 605), gaps of exactly 120, 90 and 72 degrees).
A count is confident only if the orbs fit such a ring (3 to 5 orbs, equal gaps, equal radii); a missing or covered
orb breaks the pattern and makes the frame unsure.

The detector REFUSES when it is not sure: any match between the clear-reject score and the accept score, a count
above 5, a small gap between the weakest orb and the strongest non-orb, or a frame of the wrong size.
Result: dict(count, confidence, confident, boxes, reason, ...). Shadow use: log it, never act on it.

usage: orb_count.py FRAME.png [--json]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / 'fixtures' / 'orbs' / 'orb-template.png'
FRAME_SHAPE = (2340, 1080)
ROW0, ROW1 = 150, 1250      # the enemy area
R = 32                      # template half size; orbs are about 58 px across
MASK_R = 28
ACCEPT = 0.68               # a match at or above this is an orb (true orbs 0.72-0.93 in the labelled frames)
AMBIGUOUS = 0.45            # a match between AMBIGUOUS and ACCEPT makes the frame unsure (background: <= 0.34)
LOW = 0.20                  # smallest match that is looked at
NMS = 20                    # two matches closer than this are one orb (a single orb has no second peak
                            # this far out; orbs 54 px apart are two orbs)
OVERLAP = 58                # two orbs closer than their diameter overlap: the count is unsure
MAX_COUNT = 5               # skill 703 asks for 3, 4 or 5
MIN_GAP = 0.30              # weakest orb minus strongest non-orb
RING_GAP_TOL = 4.0          # degrees: allowed deviation of each angular gap from 360 / N
RING_RADIUS_TOL = 0.03      # allowed deviation of each radius from the mean (fraction)
RING_RADIUS = (120.0, 320.0)  # plausible ring radius in pixels (labelled frames: 203)
MIN_GAP_EMPTY = 0.25        # the same for a frame without orbs: accept threshold minus the strongest match
_cache = {}


def _template():
    if 'tpl' not in _cache:
        tpl = cv2.imread(str(TEMPLATE), cv2.IMREAD_GRAYSCALE)
        if tpl is None or tpl.shape != (2 * R, 2 * R):
            raise FileNotFoundError(f'orb template missing or wrong size: {TEMPLATE}')
        yy, xx = np.mgrid[-R:R, -R:R]
        _cache['tpl'] = tpl
        _cache['mask'] = ((xx ** 2 + yy ** 2) <= MASK_R ** 2).astype(np.uint8) * 255
    return _cache['tpl'], _cache['mask']


def matches(img):
    """All matches (score, x, y) of the orb template on the enemy area, strongest first, centres in frame pixels."""
    tpl, mask = _template()
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    res = cv2.matchTemplate(gray[ROW0:ROW1], tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
    res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)
    out = []
    for _ in range(16):
        _, best, _, loc = cv2.minMaxLoc(res)
        if best < LOW:
            break
        out.append((float(best), loc[0] + R, loc[1] + ROW0 + R))
        cv2.circle(res, (loc[0], loc[1]), NMS, -1.0, -1)  # a disc, not a square: 27 px diagonal is a second peak
    return out


def ring_fit(centres):
    """Fit a circle to the orb centres and test equal angular gaps and equal radii. Returns (ok, text)."""
    n = len(centres)
    if n < 3:
        return False, f'{n} orb(s): no complete ring'
    pts = np.array(centres, float)
    a = np.c_[2 * pts, np.ones(n)]
    sol = np.linalg.lstsq(a, (pts ** 2).sum(1), rcond=None)[0]
    cx, cy = sol[0], sol[1]
    radii = [math.hypot(x - cx, y - cy) for x, y in centres]
    mean = sum(radii) / n
    angles = sorted(math.degrees(math.atan2(y - cy, x - cx)) % 360 for x, y in centres)
    gaps = [(angles[(i + 1) % n] - angles[i]) % 360 for i in range(n)]
    ok = (RING_RADIUS[0] <= mean <= RING_RADIUS[1]
          and all(abs(r - mean) <= RING_RADIUS_TOL * mean for r in radii)
          and all(abs(g - 360.0 / n) <= RING_GAP_TOL for g in gaps))
    return ok, f'ring of {n}: centre ({cx:.0f},{cy:.0f}), radius {mean:.0f}, gaps {[round(g) for g in gaps]}'


def count_orbs(img):
    """Count the orbs on a BGR frame. Returns a dict; 'confident' is False whenever the detector is unsure."""
    out = dict(count=None, confidence=0.0, confident=False, boxes=[], reason=None, margin=None,
               best_rejected=None, thresholds=dict(accept=ACCEPT, ambiguous=AMBIGUOUS))
    if img is None or img.shape[:2] != FRAME_SHAPE:
        out['reason'] = 'not a 1080 x 2340 frame'
        return out
    found = matches(img)
    orbs = [m for m in found if m[0] >= ACCEPT]
    ambiguous = [m for m in found if AMBIGUOUS <= m[0] < ACCEPT]
    rejected = [m for m in found if m[0] < ACCEPT]
    best_rejected = max((m[0] for m in rejected), default=LOW)
    out.update(count=len(orbs), best_rejected=round(best_rejected, 3),
               boxes=[dict(x=m[1] - 29, y=m[2] - 29, w=58, h=58, score=round(m[0], 3)) for m in orbs])
    weakest = min((m[0] for m in orbs), default=ACCEPT)
    gap = weakest - best_rejected
    out['margin'] = round(gap, 3)
    out['confidence'] = round(max(0.0, min(1.0, gap / 0.5)), 3)
    close = [(a, b) for i, a in enumerate(orbs) for b in orbs[i + 1:]
             if ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** .5 < OVERLAP]
    if close:
        out['reason'] = f'{len(close)} pair(s) of orbs closer than {OVERLAP} px: overlapping orbs, the count is unsure'
    elif ambiguous:
        out['reason'] = f'{len(ambiguous)} match(es) between {AMBIGUOUS} and {ACCEPT}: ' + \
            ', '.join(f'{m[0]:.2f} at ({m[1]},{m[2]})' for m in ambiguous[:3])
    elif len(orbs) > MAX_COUNT:
        out['reason'] = f'more than {MAX_COUNT} orbs'
    elif orbs and not ring_fit([(m[1], m[2]) for m in orbs])[0]:
        out['reason'] = 'the orbs do not form a complete ring with equal gaps (an orb may be hidden or missing): ' + \
            ring_fit([(m[1], m[2]) for m in orbs])[1]
    elif gap < (MIN_GAP if orbs else MIN_GAP_EMPTY):
        need = MIN_GAP if orbs else MIN_GAP_EMPTY
        out['reason'] = f'gap {gap:.2f} between the weakest orb and the strongest non-orb is below {need}'
    else:
        out['confident'] = True
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('frame', type=Path)
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    res = count_orbs(cv2.imread(str(a.frame)))
    if a.json:
        print(json.dumps(res, indent=1))
    else:
        print(f"orbs: {res['count']} confident={res['confident']} confidence={res['confidence']}"
              + (f" ({res['reason']})" if res['reason'] else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
