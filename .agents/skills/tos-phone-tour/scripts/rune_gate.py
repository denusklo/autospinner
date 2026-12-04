"""Experimental offline rune identity checks. The drag tool does not use these readings."""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np

MAX_DISTANCE = .85
MIN_MARGIN = .10
MAX_COARSE = 21.0     # Mean absolute BGR channel difference on a 6x6 area-downsampled cell.
QUIET_TILE = 6        # Maximum local channel difference outside supported animation regions.
GALLERY = Path(__file__).with_name('fixtures')/'rune-gate-v1.npz'
GALLERY_HASH = '1dc0859d335abe1bc9f438544779a88423dca8752f6f63d6ad16cd74f4779c8a'


# Center of the white weathered mark on Wood (5,1), arena-run-20261203-192938/fire-full.png.
# Use the least bright channel to retain the white mark across different base colors.
WEATHER_TEMPLATE = np.array([
    [18,12,11,12,5,3,23,22,3,13,42,7], [59,20,35,16,21,51,89,60,53,87,56,15],
    [43,88,94,97,112,115,197,199,212,118,66,62], [30,76,222,218,147,144,234,239,219,126,57,27],
    [45,78,191,243,207,227,247,224,113,77,42,35], [46,82,177,241,242,249,239,212,133,110,63,36],
    [40,35,28,181,248,249,220,188,125,59,46,34], [33,18,91,231,227,238,236,160,91,76,68,63],
    [28,70,220,215,108,136,183,226,185,160,122,89], [42,184,141,110,39,35,50,131,192,108,82,69],
    [83,131,83,78,56,51,29,20,94,155,76,59], [49,53,38,37,33,27,19,10,8,32,75,72],
], dtype=np.float32)
_WEATHER_UNIT = WEATHER_TEMPLATE - WEATHER_TEMPLATE.mean()
_WEATHER_UNIT /= np.linalg.norm(_WEATHER_UNIT)


def weather_score(cell):
    patch = cv2.resize(cell,(24,24),interpolation=cv2.INTER_AREA)[6:18,6:18].min(axis=2).astype(np.float32)
    patch -= patch.mean()
    return float(np.sum(_WEATHER_UNIT*patch) / max(float(np.linalg.norm(patch)),1e-8))


def descriptor(cell):
    # Frozen port of the cell baseline: HSV histogram and Sobel gradients on a 32x32 crop.
    small = cv2.resize(cell,(32,32),interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small,cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv],[0,1,2],None,[18,4,4],[0,180,0,256,0,256]).ravel()
    gray = cv2.cvtColor(small,cv2.COLOR_BGR2GRAY).astype(np.float32)
    dx,dy = cv2.Sobel(gray,-1,1,0),cv2.Sobel(gray,-1,0,1)
    mag,angle = cv2.cartToPolar(dx,dy,angleInDegrees=True)
    bins = (angle % 180 // 20).astype(int)
    shape = np.concatenate([np.bincount(bins[y:y+8,x:x+8].ravel(),mag[y:y+8,x:x+8].ravel(),minlength=9)
                            for y in range(0,32,8) for x in range(0,32,8)])
    patch = cv2.resize(cell,(8,8),interpolation=cv2.INTER_AREA)
    vec = np.r_[np.sqrt(hist/hist.sum()),shape/max(np.linalg.norm(shape),1e-8),patch.ravel()/1020.]
    return vec.astype(np.float32), bool(np.std(patch,axis=(0,1)).max()>=8.)


@lru_cache(maxsize=1)
def gallery():
    raw = GALLERY.read_bytes()
    if sha256(raw).hexdigest() != GALLERY_HASH:
        raise ValueError('Unexpected rune gate signatures. No touch.')
    with np.load(BytesIO(raw), allow_pickle=False) as model:
        labels=model['labels']
        return model['x'], labels, np.asarray([s.split(':')[0] for s in labels])


@dataclass
class Reading:
    label: str | None
    nearest: str
    readable_base: str | None
    distance: float
    margin: float
    coarse: np.ndarray
    textured: bool
    weather_score: float

    @property
    def weathered(self):
        if self.weather_score >= .85: return True
        if self.weather_score <= .65: return False
        return None  # Ambiguous mark: not evidence of absence.


def read(board):
    if board.shape not in ((450,540,3),(900,1080,3)) or board.dtype != np.uint8:
        raise ValueError('Unexpected board geometry or pixel format. No touch.')
    x, labels, bases = gallery()
    result = []
    for row in np.vsplit(board,5):
        for cell in np.hsplit(row,6):
            vec, textured = descriptor(cell)
            d = np.linalg.norm(x-vec,axis=1); i = int(d.argmin()); best = str(labels[i]); dist = float(d[i])
            margin = float(d[labels!=best].min())-dist
            base = str(bases[i])
            base_margin = float(d[bases!=base].min())-dist
            readable_base = base if textured and dist<=MAX_DISTANCE and base_margin>=MIN_MARGIN and base!='unknown' else None
            label = best if readable_base and margin>=MIN_MARGIN else None
            coarse = cv2.resize(cell,(6,6),interpolation=cv2.INTER_AREA).astype(np.int16)
            result.append(Reading(label,best,readable_base,dist,margin,coarse,textured,weather_score(cell)))
    return result


def uncertain_cells(ref, live):
    # Count distinct positions across both frames. A mask does not remove a position.
    def uncertain(r):
        return (not r.readable_base or not r.label or r.weathered is None or
                r.label.partition(':')[2] not in ('normal','locked','enhanced','weathered'))
    return [(i%6,i//6) for i,(a,b) in enumerate(zip(ref,live)) if uncertain(a) or uncertain(b)]


def board_limit(cells):
    if len(cells)>2: return f'{len(cells)} uncertain cells (maximum 2)'
    if len(cells)==2:
        (x,y),(u,v)=cells
        if abs(x-u)+abs(y-v)==1: return 'Orthogonally adjacent uncertain cells'
    return ''


def differences(ref, live, animated=()):
    if len(ref)!=30 or len(live)!=30: raise ValueError('Incomplete board readings. No touch.')
    uncertain = uncertain_cells(ref,live)
    if board_limit(uncertain): return uncertain
    bad = []; masked = set(animated)
    shocks = [(i%6,i//6) for i,(a,b) in enumerate(zip(ref,live)) if a.label and a.label==b.label and a.label.endswith(':shocked')]
    for i,(a,b) in enumerate(zip(ref,live)):
        col,row = i%6,i//6; cell=(col,row)
        delta = np.abs(a.coarse-b.coarse)
        if not a.textured or not b.textured or delta.mean()>MAX_COARSE:
            bad.append(cell); continue
        # This independent mark check applies even inside a mask or overlapping shock regions.
        if a.weathered is None or b.weathered is None or a.weathered != b.weathered:
            bad.append(cell); continue
        # Two effects can cover opposite edges of the same cell without sharing an edge.
        # Do not combine their exemptions. Every local tile must pass, even with a mask.
        hot = delta.max(axis=2)>QUIET_TILE
        if hot.any() and sum(max(abs(col-x),abs(row-y))<=1 for x,y in uncertain)>1:
            bad.append(cell); continue
        if cell in masked:
            # Never hide a readable label or a change between known opaque classes.
            if a.readable_base is not None or b.readable_base is not None or a.nearest != b.nearest:
                bad.append(cell)
            continue
        if a.label is None or a.label!=b.label:
            bad.append(cell); continue
        if a.label.split(':')[1] in ('locked','enhanced','shocked'):
            continue
        # Static runes and their edges have a tighter limit. Lightning from a *matched* shock
        # can extend into a neighboring cell. The whole-cell coarse test still applies there.
        if hot[2:4,2:4].any():  # A neighboring shock never exempts a quiet rune's center.
            bad.append(cell); continue
        for sx,sy in shocks:
            if abs(col-sx)<=1 and abs(row-sy)<=1:
                yy,xx=np.ogrid[:6,:6]
                near=(np.abs(col+(xx+.5)/6-sx-.5)<=1) & (np.abs(row+(yy+.5)/6-sy-.5)<=1)
                hot &= ~near
        if hot.any(): bad.append(cell)
    return bad


def refusal_details(ref, live, bad):
    if not bad: return ''
    reason = board_limit(uncertain_cells(ref,live))
    if reason: return reason + '. Plan manually or wait a turn'
    def name(r):
        return r.label or ((r.readable_base+':uncertain-overlay') if r.readable_base else 'unreadable-base')
    details=[]
    for x,y in bad[:6]:
        a,b=ref[6*y+x],live[6*y+x]
        details.append(f'{x},{y}: {name(a)} -> {name(b)}, weather={a.weather_score:.3f}->{b.weather_score:.3f}, coarse={np.abs(a.coarse-b.coarse).mean():.3f}')
    return '; '.join(details)


def layout_changed(ref, live, animated):
    # Rejection (e.g. unreadable pixels or a different sparkle phase) is not positive move evidence.
    if len(ref)!=30 or len(live)!=30: return False
    pairs=[(a.readable_base,b.readable_base) for i,(a,b) in enumerate(zip(ref,live)) if (i%6,i//6) not in animated]
    return all(a is not None and b is not None for a,b in pairs) and any(a!=b for a,b in pairs)
