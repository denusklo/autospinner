"""Enemy HP bars and enemy identity of one native battle frame (work order 63). Reads only; no device, no input.

The settled battle screen shows no wave counter (the counter is a banner at the start of a wave). What it shows for each
enemy is an HP bar under the sprite. Its frame (three rows, in the 540x1170 frame) is the same UI asset on every stage
seen so far (relic stages, arena), so it is found by that frame; the fill (saturated, left aligned) against the dark track
gives the percentage. The bars (count, place, width) and the enemy picture tell whether the enemy changed since an earlier
frame of the same battle. A field that cannot be read is None; nothing is guessed.

A boss with two HP bars (work order 117, issue #19) shows them one above the other, with the same ends. The UPPER bar is the active one: it falls,
and it goes away when it is empty; the lower bar is full until then. `hp_bars` reads the LOWER bar only (it gives the place of an enemy);
`upper_bar` reads the other one. `hp_stack` (work order 126, issue #80) gives EVERY bar of every enemy: the wave signal (wave_change.py) reads it. `hp_text` is the text for a person: it takes the bars
that bar_ends.py completes from their two gold ends (behind a ring or a glow), and it says `?` for an enemy with three bars, whose third bar nothing reads.
One enemy with three bars is recorded (gods-night/b, m41 to m43); `hp_stack` does not see the third one.

A bright effect over a bar can leave only a PIECE of it for `hp_bars` (the glow looks like a cap). A percentage of a piece is wrong, and it can look
like a dying enemy, so `hp_stack` has a number only between the two real ornaments of the bar, else `?` (review 117). One exception for the lower bar:
a piece that is full up to the real right end is `100%`.
"""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

# (row, RGB) of the bar frame in a 540x1170 frame; the fill rows are 447 to 450.
FRAME_ROWS = ((445, (93, 91, 64)), (446, (70, 70, 47)), (453, (138, 128, 82)))
FILL_ROWS = slice(447, 451)
TOLERANCES = (14, 45)       # strict first; the looser one only when the strict frame finds no bar (bright effects behind the bar)
MIN_BAR = 40                # px (540 wide frame)
LOOSE_MIN_BAR = 150         # the loose frame match is accepted for one long bar only
EDGE_SHIFT = 5              # px: two bars of two frames are the same bar if their ends differ by at most this
ART = slice(150, 440)       # rows of the enemy sprite area (above the bars, below the HUD)
ART_GRID = (27, 14)
# Review 63 M2: the mean change of the grid sat on the noise (real defender changes 13.6 to 25.4, same enemy up to 7, a mean is
# diluted by the unchanged background). The share of grid cells that changed by more than CELL_LEVEL is not: measured on the 41
# saved post-drag pairs and the saved moves, real defender changes 0.296 to 0.418, the same enemy 0.0 to 0.135 (two idle
# relic enemies). In between the answer is unknown (None, printed `?`), never `same`.
CELL_LEVEL = 25             # max channel change of one grid cell
NEW_SHARE = 0.25            # at least this share of the cells changed: another enemy
SAME_SHARE = 0.15           # at most this share: the same enemy
CAP_REACH = (3, 14)         # px outside a bar end in which its ornament cap must be (review 63 M1)
CAP_RIGHT_FREE = 450        # a bar that ends here or farther right may be hidden by the box at the right (no right cap needed)
# Review 117: the gold ornaments at the two ends of a bar, a UI asset like the frame. fixtures/enemy/bar-caps.png holds the median of the saved frames: the upper bar
# over the lower one, 14 px left of the bar start beside 13 px right of its end, 13 rows each; alpha 0 = a pixel that differs with the bar width (not compared).
BAR_CAPS = Path(__file__).resolve().parent/'fixtures/enemy/bar-caps.png'
CAP_ROWS = {'upper': 426, 'lower': 443}   # first row of the ornament window
CAP_LEFT, CAP_HEIGHT = 14, 13
CAP_SHIFT = 2               # px that a bar end can lie beside its ornament
CAP_LEVEL = 40              # max channel difference of a pixel that matches
CAP_SHARE = 0.6             # share of the compared pixels that must match
# Work order 117: the frame of the upper bar of a two-bar boss. It is 33 native px above the lower one, an odd number, so in the 540x1170 frame its rows have other
# colours than FRAME_ROWS. Measured on 13,590 saved frames (2,394 bars): the share of the bar's columns that match strictly is .99 to 1.00 on the 175 frames with two bars
# and at most .02 on the others, except .29 on one picture that was saved again; that picture and frames of a lossy video are `?`
# (loose share .83 and more). A bar alone reaches a loose share of .78 at most (review 117).
UPPER_ROWS = ((429, (138, 138, 95)), (437, (138, 128, 83)))
UPPER_FILL = slice(431, 435)
UPPER_SHARE = 0.97          # strict share: the upper bar is there
UPPER_NONE = 0.8            # loose share under this and no ornament of an upper bar: there is no upper bar; else it is not readable (`?`)
UPPER_RUN = 8               # px of the strict frame of an upper bar outside the ends of the lower one: the lower one is a piece
FRESH_PCT = 95              # a new wave starts with full bars; a bar below this is a damaged enemy, never a new one


def small_frame(frame):
    if frame.shape == (1170, 540, 3):
        return frame
    if frame.shape == (2340, 1080, 3):
        return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    raise ValueError('Expected a 540x1170 or 1080x2340 capture.')


def _runs(mask):
    out, x = [], 0
    while x < len(mask):
        if mask[x]:
            e = x
            while e < len(mask) and mask[e]:
                e += 1
            out.append((x, e))
            x = e
        else:
            x += 1
    return out


def _cap(rgb, x, side):
    """True if the ornament cap of a bar frame is next to the bar end X: a pale, hardly saturated pixel (cream, 150+ bright, all
    channels 95+, spread <= 75) 3 to 14 px outside, in a row of the fill. A bar cut by a damage banner or by numbers ends in fill
    or in the banner, never in a cap."""
    lo, hi = CAP_REACH
    xs = range(x - hi, x - lo + 1) if side < 0 else range(x + lo - 1, x + hi)
    for px in xs:
        if 0 <= px < rgb.shape[1]:
            r = rgb[449, px]
            if r.min() >= 95 and r.max() >= 150 and r.max() - r.min() <= 75:
                return True
    return False


def hp_bars(frame):
    """[(x0, x1, percent)] of the enemy HP bars, left to right (percent 0 to 100), [] when none is found."""
    small = small_frame(frame)
    rgb = small[..., ::-1].astype(int)
    hsv = cv2.cvtColor(small[FILL_ROWS], cv2.COLOR_BGR2HSV).astype(int)
    fill = (hsv[..., 1] > 120) & (hsv[..., 2] > 100)
    column = fill.mean(axis=0) > 0.6
    for tolerance in TOLERANCES:
        ok = np.ones(small.shape[1], bool)
        for row, colour in FRAME_ROWS:
            ok &= np.abs(rgb[row] - np.array(colour)).max(axis=1) <= tolerance
        bars = []
        for x0, x1 in _runs(ok):
            if x1 - x0 < MIN_BAR:
                continue
            # Review 63 M1: a bar partly hidden by the damage banner is a fragment (a short run, a percentage of the fragment).
            # Only a bar with its own left cap, and its right cap (except under the box at the right), is a bar.
            if not _cap(rgb, x0, -1) or (x1 < CAP_RIGHT_FREE and not _cap(rgb, x1, 1)):
                continue
            seen = np.flatnonzero(column[x0:x1])
            filled = int(seen.max()) + 1 if len(seen) else 0
            bars.append((x0, x1, round(100 * filled / (x1 - x0))))
        if tolerance == TOLERANCES[0] and bars:
            return bars
        if tolerance != TOLERANCES[0] and len(bars) == 1 and bars[0][1] - bars[0][0] >= LOOSE_MIN_BAR:
            return bars   # a loose match of several pieces is an effect over the bar, not a reading
    return []


@lru_cache(maxsize=None)
def _ornament(bar, side):
    """(colours, compared pixels) of the ornament at the left (SIDE -1) or right (1) end of the 'upper' or 'lower' bar."""
    image = cv2.imread(str(BAR_CAPS), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise FileNotFoundError(BAR_CAPS)
    image = image[:CAP_HEIGHT] if bar == 'upper' else image[CAP_HEIGHT:]
    image = image[:, :CAP_LEFT] if side < 0 else image[:, CAP_LEFT:]
    return image[..., :3].astype(int), image[..., 3] > 0


def _real_end(small, x, side, bar):
    """True if the gold ornament of the BAR ('upper' or 'lower') is at the bar end X. A glow over the bar is not an ornament (`_cap` can take it for one)."""
    colours, compared = _ornament(bar, side)
    top, width = CAP_ROWS[bar], colours.shape[1]
    start = x - width if side < 0 else x
    for left in range(start - CAP_SHIFT, start + CAP_SHIFT + 1):
        if left < 0 or left + width > small.shape[1]:
            continue
        window = small[top:top + CAP_HEIGHT, left:left + width].astype(int)
        if (np.abs(window - colours).max(axis=2)[compared] <= CAP_LEVEL).mean() >= CAP_SHARE:
            return True
    return False


def whole_bar(frame, x0, x1):
    """True if X0 to X1 is the whole lower bar: both ornaments are there (the right one can be under the box at the right)."""
    small = small_frame(frame)
    return _real_end(small, x0, -1, 'lower') and (x1 >= CAP_RIGHT_FREE or _real_end(small, x1, 1, 'lower'))


def upper_bar(frame, x0, x1):
    """The active upper bar of a two-bar boss above the bar X0 to X1: its percentage, None when there is none, '?' when something is there that is not readable.
    A number needs the whole bar: both bars have their own ornaments at the same two ends, and the frame of the upper bar does not go on outside them."""
    small = small_frame(frame)
    rgb = small[..., ::-1].astype(int)
    strict, loose = (np.all([np.abs(rgb[row] - np.array(colour)).max(axis=1) <= tolerance for row, colour in UPPER_ROWS], axis=0) for tolerance in TOLERANCES)
    ends = [_real_end(small, x0, -1, 'upper'), _real_end(small, x1, 1, 'upper')]
    if strict[x0:x1].mean() < UPPER_SHARE:
        return None if loose[x0:x1].mean() < UPPER_NONE and not any(ends) else '?'
    outside = any(b - a >= UPPER_RUN for part in (strict[:max(0, x0 - EDGE_SHIFT)], strict[x1 + EDGE_SHIFT:]) for a, b in _runs(part))
    if outside or not all(ends) or not whole_bar(small, x0, x1):
        return '?'
    hsv = cv2.cvtColor(small[UPPER_FILL, x0:x1], cv2.COLOR_BGR2HSV).astype(int)
    seen = np.flatnonzero(((hsv[..., 1] > 120) & (hsv[..., 2] > 100)).mean(axis=0) > 0.6)
    return round(100 * (int(seen.max()) + 1) / (x1 - x0)) if len(seen) else 0


def hp_stack(frame):
    """Work order 126: every HP bar of every enemy, left to right: [(x0, x1, lower, upper)]. X0, X1: the ends of the lower bar (hp_bars). LOWER: its percentage, or '?' when only a
    piece of it is seen (an effect over the bar). UPPER: None when the enemy has ONE bar; else the percentage of the active upper bar, or '?' when something is there that is not readable.
    [] when no bar is found. The number of bars of an enemy is 1 (UPPER is None) or 2."""
    small = small_frame(frame)
    out = []
    for x0, x1, percent in hp_bars(small):
        # the fill starts at the left, so a piece that is full up to the real right end proves a full bar
        lower = percent if whole_bar(small, x0, x1) or (percent == 100 and _real_end(small, x1, 1, 'lower')) else '?'
        out.append((x0, x1, lower, upper_bar(small, x0, x1)))
    return out


def active(lower, upper):
    """The bar of one enemy that falls now: the upper one when there is one (a number or '?'), else the lower one."""
    return lower if upper is None else upper


def text_of(bars):
    """BARS (`hp_stack`, bar_ends.read) as text, one entry for each enemy: `100%,40%`, `12%+100%` = the active upper bar and the next one, `?` = a bar without a reading. None without a bar."""
    show = lambda value: '?' if value == '?' else f'{value}%'   # noqa: E731
    return ','.join(show(lower) if upper is None else f'{show(upper)}+{show(lower)}' for _, _, lower, upper in bars) or None


def hp_text(frame):
    """'100%,40%' (one entry for each enemy, left to right) or None when no bar is readable. An enemy with two bars is `ACTIVE+NEXT`:
    `12%+100%` = the active (upper) bar has 12 percent and a full bar follows. `?` = that bar is not readable, also when only a piece of it is seen, and when a THIRD bar stands above the two.
    For a person (STATUS enemy_hp=, a log). Issue #80: the bars are completed from their two gold ends (bar_ends.read), so a ring or a glow in front of a bar does not hide it. The wave signal reads
    `hp_stack` alone and still says that it cannot read such a bar: with the better reading its gate would let more moves go on."""
    import bar_ends   # it uses this module
    full = [bar[:2] for bar in hp_stack(frame) if bar[2] == 100]   # also a piece: the fill up to the real right end proves a full bar, when something hides the left end
    return text_of([(x0, x1, 100 if lower == '?' and any(x0 < a and b <= x1 + EDGE_SHIFT for a, b in full) else lower, upper) for x0, x1, lower, upper in bar_ends.read(frame)])


def _art(frame):
    return cv2.resize(small_frame(frame)[ART], ART_GRID, interpolation=cv2.INTER_AREA).astype(float)


def picture_change(before, after):
    """Share (0 to 1) of the grid cells of the enemy picture whose colour changed by more than CELL_LEVEL."""
    return float((np.abs(_art(before) - _art(after)).max(axis=2) > CELL_LEVEL).mean())


def changed(before, after):
    """'new' (another enemy line-up than in BEFORE), 'same' or None (unknown: a bar is not readable).

    NO TOOL READS THIS ANY MORE (work order 126): the one wave signal is wave_change.judge, which reads every bar (this function reads the lower bar of a two-bar enemy only, so a damaged
    two-bar boss behind an effect is `new` here). It stays for the tests that compare the two answers.

    new   a bar of AFTER has no bar of BEFORE at its place, or the same bars show a clearly different picture; and every
          bar of AFTER is full (a damaged enemy is never a new one)
    same  every bar of AFTER is a bar of BEFORE (one enemy less: it was killed) and the picture is the same
    None  also when the picture changed by a share between SAME_SHARE and NEW_SHARE (unknown). A bar cut by a damage banner is
          no bar at all (hp_bars needs both caps), so a fragment never reaches this comparison.
    """
    old, now = hp_bars(before), hp_bars(after)
    if not old or not now:
        return None
    unmatched = [b for b in now if not any(abs(b[0] - o[0]) <= EDGE_SHIFT and abs(b[1] - o[1]) <= EDGE_SHIFT for o in old)]
    fresh = all(p >= FRESH_PCT for _, _, p in now)
    if unmatched:
        return 'new' if fresh else None
    if len(now) < len(old):
        return 'same'   # one enemy less: it was killed (its picture changes, so it is not compared)
    share = picture_change(before, after)
    if len(now) == len(old) and fresh and share >= NEW_SHARE:
        return 'new'
    return 'same' if share <= SAME_SHARE else None
