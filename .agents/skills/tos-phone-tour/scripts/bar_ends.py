"""Work order 130 (issues #82, #80): the enemy HP bars read from their two ends, where enemy.hp_stack finds no whole bar. The service of the app uses it in stages, for its wave answer and its texts
(bridge/wave_look.py, bridge/rules.py), and the tools use it for the text of a person (enemy.hp_text: `enemy_hp=` of the STATUS line).

enemy.hp_bars finds a bar by the three thin rows of its frame. A shield ring in front of the enemy, a glow or a circle that flies past changes the colour of these rows, and the bar is lost for the whole
wave although everybody can see it: 117 of the 793 recorded moves had no bar on the planning frame AND on the capture before the touch. What the ring does not cover are the two gold ornaments at the ends of
the bar. They are pictures of the game that never change (enemy.BAR_CAPS holds them, enemy._real_end compares them), and a bar has exactly these two. Between them the fill has a colour and a shade of
its own, and the empty part is dark (`_percent`).

Strict: an ornament without its partner, an edge of the fill that something hides, one ornament of an upper bar without the other: no reading. Measured on 3,518 recorded captures (REPORT, work order 130):
on the 2,554 on which the tools read whole bars it has the same ones, except on 3 that show the enemy with three bars (`?` here). On 23 more the tools had only a piece of a bar, or one of two bars, and
this reader has the whole ones; on 510 the tools had no bar or a `?`, and this reader has every bar. Two bosses behind a ring over 24 and 25 moves: 100, 91, 85, 80 ... 8 percent and 100, 95, 79, 74 ... 1 percent, never higher.
The wave signal of the tools (wave_change.fingerprint) still reads enemy.hp_stack alone: with these bars its gate in the arena would let more moves go on (issue #80).

Work order 167 (issue #146), the LIMITS of a bar (`seen`, `_limits`): how far the fill goes at least and at most, in columns, from the part of the bar that is free. A sign that turns in front of the
enemy hides the edge of the fill on some captures, and the arc of a shield ring hides it on every capture while the edge stands behind it: there `_percent` has no number, and the free part still says
that the bar is below full, or lower than before. Nothing is guessed: a limit needs columns that show the fill, or the empty track inside its gold frame. Measured: REPORT, work order 167.
"""
from collections import namedtuple
from math import ceil, floor

import cv2
import numpy as np

import enemy

FOUND = 0.75                    # share of the pixels of an ornament that match: 0.89 to 1.00 on the recorded bars; next to one it falls below 0.6 within 3 columns
COLOURED = 45                   # difference between the strongest and the weakest colour channel: the fill has more, also under a white ring; grey and black have less
EDGE = 3                        # columns on each side of the edge of the fill that must be clear
NARROW = 2                      # percent of the bar: when the two limits are not farther apart, their middle is a number (it errs by 1 percent at most, as the rounding does)
REST = 2                        # percent: a rest of HP that has fewer than EDGE columns on a narrow bar
# the rows of the fill, a row of the gold frame above them and one below them
BARS = dict(lower=(enemy.FILL_ROWS, enemy.FRAME_ROWS[0][0], enemy.FRAME_ROWS[2][0]), upper=(enemy.UPPER_FILL, *(row for row, _ in enemy.UPPER_ROWS)))
Look = namedtuple('Look', 'level colour fill empty tinted')   # what the columns of a bar show (`_look`)
BEHIND = 4                      # the fill of a full bar goes on for 4 columns behind X1, up to the ornament: a bar at 99 percent shows five empty columns there and not one
THIRD_TOP = enemy.CAP_ROWS['lower'] - 33   # an enemy with three bars (gods-night/b, m43): the third one has the ornaments of an upper bar here. The bars are 33 rows of the screen apart, 16.5 of this frame


def _shares(strip, side, bar):
    """The share of matching ornament pixels for each place of the ornament in STRIP (its 13 rows, some columns). SIDE -1: the left end of a bar, 1: the right one."""
    colours, compared = enemy._ornament(bar, side)
    rows, columns = np.nonzero(compared)
    places = np.arange(strip.shape[1] - colours.shape[1] + 1)
    seen = strip.astype(np.int16)[rows[:, None], columns[:, None] + places]          # pixel of the ornament, place, channel
    return (np.abs(seen - colours[rows, columns][:, None]).max(axis=2) <= enemy.CAP_LEVEL).mean(axis=0)


def _ends(small, side):
    """The columns where a lower bar starts (SIDE -1) or ends (SIDE 1): the best place of each group."""
    top, out = enemy.CAP_ROWS['lower'], []
    share = _shares(small[top:top + enemy.CAP_HEIGHT], side, 'lower')
    columns = np.flatnonzero(share >= FOUND)
    for group in np.split(columns, np.flatnonzero(np.diff(columns) > 3) + 1) if len(columns) else ():
        out.append(int(group[np.argmax(share[group])]) + (enemy.CAP_LEFT if side < 0 else 0))
    return out


def _has_end(small, x, side, bar, top):
    """True when the ornament of BAR stands in the rows from TOP at the end X of a bar (a few columns beside it)."""
    width = enemy._ornament(bar, side)[0].shape[1]
    first = x - (width if side < 0 else 0) - enemy.CAP_SHIFT
    strip = small[top:top + enemy.CAP_HEIGHT, max(0, first):first + width + 2 * enemy.CAP_SHIFT]
    return strip.shape[1] >= width and _shares(strip, side, bar).max() >= FOUND


def _look(small, x0, x1, rows):
    """What each column of the bar X0 to X1 shows: its brightness, its colour, and if it is `fill`, `empty` or `tinted`.

    The left end of the bar shows the fill: its hue, its brightness, and its shade (one of the four rows is bright, one is dark; nothing that flies in front of the bar has this shade). A column is `fill`
    when it has all three, `empty` when it is dark, `tinted` when it has the hue without the shade and is darker than the fill (a circle in the colour of the fill in front of the empty track has 0.50 to
    0.86 of the brightness; white in front of the fill makes it brighter: 0.98 and more). Everything else (a white ring, a circle in another colour) is something in front of the bar and says nothing.
    FILL, EMPTY and TINTED are None when the left end does not show the fill (an empty bar, or something in front of the end)."""
    part = small[rows, x0:x1].astype(float)
    column = np.median(part, axis=0)
    level, colour = column.max(axis=1), column.max(axis=1) - column.min(axis=1)
    head = np.flatnonzero((colour[:10] >= 60) & (level[:10] >= 130))
    if not len(head) or head[0] > 2:
        return Look(level, colour, None, None, None)
    hue = cv2.cvtColor(column.round().astype(np.uint8)[None], cv2.COLOR_BGR2HSV)[0, :, 0].astype(int) * 2
    shades, usual = np.median(part[:, head], axis=1), np.median(level[head])
    channel = int(np.argmax(shades.max(axis=0) - shades.min(axis=0)))
    bright, dark = int(np.argmax(shades[:, channel])), int(np.argmin(shades[:, channel]))
    depth, step = shades[bright, channel] - shades[dark, channel], part[bright, :, channel] - part[dark, :, channel]
    turned = np.abs((hue - int(np.median(hue[head])) + 180) % 360 - 180)
    hued = (colour >= COLOURED) & (turned <= 20)
    fill = hued & (level >= 0.6 * usual) & (step >= 0.4 * depth) & (depth >= 30)
    return Look(level, colour, fill, level <= 0.5 * usual, hued & ~fill & (level < 0.9 * usual))


def _percent(small, x0, x1, rows):
    """How far the fill goes from X0 to X1, in percent, or '?'. The edge of the fill is certain only when the last columns before it are fill and the first ones behind it are empty, and no empty column
    stands left of it (`_look`)."""
    level, colour, fill, empty, _ = _look(small, x0, x1, rows)
    if fill is None:   # no fill at the left end: an empty bar, or something in front of the end
        return 0 if ((level <= 110) & (colour < COLOURED)).all() else '?'
    if not fill.any():
        return '?'
    cut = int(np.flatnonzero(fill)[-1]) + 1
    sure = fill[max(0, cut - EDGE):cut].all() and empty[cut + 1:cut + 1 + EDGE].all() and not empty[:cut].any()   # the column at the edge is a mixture
    return round(100 * cut / len(fill)) if sure else '?'


def _limits(small, x0, x1, bar):
    """Work order 167: (LOW, HIGH) of BAR ('lower' or 'upper') between X0 and X1, in columns from X0: its fill goes at least to LOW and not past HIGH. None when nobody can say it. Both can lie BEHIND X1:
    a full bar ends there.

    LOW is the end of the last EDGE columns side by side that are fill (`_look`), in front of the first EDGE columns that are dark or only tinted: behind those the rim of a circle in the colour of the
    fill can look like fill (yz-1217, a green circle in front of a green bar). HIGH is the start of the first EDGE columns side by side that are the empty track, or the end of the bar when none is seen:
    a HIGH below the width is a bar that is SURELY below full. Dark is not enough for the track: the pale gold frame must stand above and below the column, lighter than the track, and yellow. So
    something dark in front of a full bar is no empty track, and behind a white ring (it makes the track and the frame lighter together) the track is still seen. An empty track left of a fill is a
    contradiction: no answer."""
    rows, above, below = BARS[bar]
    width, stop = x1 - x0, min(x1 + BEHIND, small.shape[1])
    level, colour, fill, empty, tinted = _look(small, x0, stop, rows)
    if fill is None:
        return None
    above, below = (small[row, x0:stop].astype(int) for row in (above, below))
    track = empty & (colour < COLOURED) & (above.max(axis=1) - level >= 25) & (below.max(axis=1) - level >= 50) & (below[:, 2] - below[:, 0] >= 15)
    track[width:] |= empty[width:] & (colour[width:] < COLOURED) & track[width - 1]   # behind X1 the ornament stands in the rows of the frame: the track goes on there when it was seen up to X1
    runs = lambda mask: [run for run in enemy._runs(mask) if run[1] - run[0] >= EDGE]   # noqa: E731
    gone, end = runs(track), min([run[0] for run in runs(empty | tinted)], default=stop)
    full = [run for run in runs(fill) if run[0] < end]
    if not full or (gone and runs(fill)[-1][1] > gone[0][0]):
        return None
    return full[-1][1], gone[0][0] if gone else stop - x0


def _upper(small, x0, x1):
    """The upper bar above the bar X0 to X1 as enemy.upper_bar says it (None: there is none), and where that is `?`: its percentage from its own two ornaments."""
    ends = lambda bar, top: [_has_end(small, x, side, bar, top) for x, side in ((x0, -1), (x1, 1))]   # noqa: E731
    if any(ends('upper', THIRD_TOP) + ends('lower', THIRD_TOP)):
        return '?'          # a third bar is the active one, and nothing here reads it
    said = enemy.upper_bar(small, x0, x1)
    return _percent(small, x0, x1, enemy.UPPER_FILL) if said == '?' and all(ends('upper', enemy.CAP_ROWS['upper'])) else said


def stack(frame):
    """[(x0, x1, lower, upper)] of every enemy, left to right, in the form of enemy.hp_stack. None when the ornaments are not pairs (a bar that goes under the box at the right, an end that is hidden)."""
    small = enemy.small_frame(frame)
    left, right = (_ends(small, side) for side in (-1, 1))
    if len(left) != len(right) or any(b - a < enemy.MIN_BAR for a, b in zip(left, right)) or any(b >= a for b, a in zip(right, left[1:])):
        return None
    return [(x0, x1, _percent(small, x0, x1, enemy.FILL_ROWS), _upper(small, x0, x1)) for x0, x1 in zip(left, right)]


def _agreed(said, own):
    """One number of the tools (SAID) and of this reader (OWN) for the same bar: a `?` of the tools takes the own one; two different numbers, or one bar against two, are no reading."""
    if said == own or said == '?':
        return own
    return said if '?' != own is not None is not said and abs(said - own) <= 1 else '?'


def _active_limits(small, bar, said):
    """The limits of the ACTIVE bar of the enemy BAR (x0, x1, lower, upper: a whole bar), or None. SAID: the number that the tools have for this active bar, or '?'. Two readers that do not agree have
    no limits, as they have no number (`_agreed`). A rest of one or two columns is no run of EDGE columns: a number of REST percent or less without own limits has the limits of its rounding."""
    x0, x1, lower, upper = bar
    if upper is not None and (lower == '?' or any(_has_end(small, x, side, name, THIRD_TOP) for name in ('upper', 'lower') for x, side in ((x0, -1), (x1, 1)))):
        return None         # two bars and one of them is not readable, or a third bar is the active one
    if upper == '?' and not all(_has_end(small, x, side, 'upper', enemy.CAP_ROWS['upper']) for x, side in ((x0, -1), (x1, 1))):
        return None
    own, width = _limits(small, x0, x1, 'lower' if upper is None else 'upper'), x1 - x0
    if said == '?':
        return own
    if own is None:
        return (max(0, ceil((said - 0.5) * width / 100)), floor((said + 0.5) * width / 100) + 1) if said <= REST else None
    return own if min(own[0], width) - 1 <= (said + 0.5) * width / 100 and (said - 0.5) * width / 100 <= own[1] + 1 else None


def seen(frame, arena=False):
    """[(x0, x1, lower, upper, limits)]: every enemy HP bar of FRAME, left to right.

    LOWER and UPPER are the reading of the tools (enemy.hp_stack), completed from the ends when these have every bar that the tools saw (or saw a piece of). Where both have a number for one bar and the
    numbers differ, the bar is `?`. A drawn ring does that: one gold column of the right end inside the bar makes it `100%` for the tools. No recorded capture does.
    LIMITS (work order 167) are those of the active bar, (low, high) in columns from X0, or None (`_active_limits`). They can give a number to an active bar that has none (`_numbered`).
    ARENA: the reading of the tools alone, and no limits. There the next move is opened by the run state of the tools (wave_change.update), and that state must not say less than the service."""
    small = enemy.small_frame(frame)
    tools = [(int(x0), int(x1), lower, upper) for x0, x1, lower, upper in enemy.hp_stack(small)]
    if arena:
        return [(*bar, None) for bar in tools]
    ends = stack(small)
    inside = lambda piece, bar: bar[0] - enemy.EDGE_SHIFT <= piece[0] and piece[1] <= bar[1] + enemy.EDGE_SHIFT   # noqa: E731
    if not ends or not all(any(inside(piece, bar) for bar in ends) for piece in tools):
        return [(*bar, None if '?' in bar[2:] else _active_limits(small, bar, enemy.active(*bar[2:]))) for bar in tools]   # a piece of a bar has no limits either
    out = []
    for x0, x1, lower, upper in ends:
        whole = next((bar for bar in tools if abs(bar[0] - x0) <= enemy.CAP_SHIFT and abs(bar[1] - x1) <= enemy.CAP_SHIFT), None)
        bar = (*whole[:2], _agreed(whole[2], lower), _agreed(whole[3], upper)) if whole else (x0, x1, lower, upper)   # a piece of a bar has no number of its own
        limits = None if whole and (whole[3] is None) != (upper is None) else _active_limits(small, bar, enemy.active(*(whole or bar)[2:]))   # None: one bar for the one reader, two for the other
        out.append((*_numbered(bar, limits), limits))
    return out


def _numbered(bar, limits):
    """BAR (x0, x1, lower, upper) with a number for its active bar when that has none and its LIMITS give one: the fill is seen at the very end (100), or the edge of the fill stands between two columns
    that are 2 percent of the bar apart or less (NARROW)."""
    x0, x1, lower, upper = bar
    width = x1 - x0
    if enemy.active(lower, upper) != '?' or limits is None or limits[0] < width and (limits[1] >= width or 100 * (limits[1] - limits[0]) > NARROW * width):
        return bar
    number = 100 if limits[0] >= width else min(99, max(1, round(50 * sum(limits) / width)))
    return (x0, x1, number, upper) if upper is None else (x0, x1, lower, number)


def read(frame, arena=False):
    """Every enemy HP bar of FRAME, [(x0, x1, lower, upper)] in the form of enemy.hp_stack: `seen` without the limits."""
    return [bar[:4] for bar in seen(frame, arena)]
