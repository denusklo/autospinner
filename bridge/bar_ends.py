"""Work order 130 (issues #82, #80): the enemy HP bars read from their two ends. The service uses it where the reader of the tools finds no whole bar.

enemy.hp_bars finds a bar by the three thin rows of its frame. A shield ring in front of the enemy, a glow or a circle that flies past changes the colour of these rows, and the bar is lost for the whole
wave although everybody can see it: 117 of the 793 recorded moves had no bar on the planning frame AND on the capture before the touch. What the ring does not cover are the two gold ornaments at the ends of
the bar. They are pictures of the game that never change (enemy.BAR_CAPS holds them, enemy._real_end compares them), and a bar has exactly these two. Between them the fill has a colour and a shade of
its own, and the empty part is dark (`_percent`).

Strict: an ornament without its partner, an edge of the fill that something hides, one ornament of an upper bar without the other: no reading. Measured on 3,518 recorded captures (REPORT, work order 130):
on the 2,554 on which the tools read whole bars it has the same ones, except on 3 that show the enemy with three bars (`?` here). On 23 more the tools had only a piece of a bar, or one of two bars, and
this reader has the whole ones; on 510 the tools had no bar or a `?`, and this reader has every bar. Two bosses behind a ring over 24 and 25 moves: 100, 91, 85, 80 ... 8 percent and 100, 95, 79, 74 ... 1 percent, never higher.
The place of this reader is enemy.hp_bars (new issue of work order 130): when the tools read so, this file goes.
"""
import cv2
import numpy as np

import enemy

FOUND = 0.75                    # share of the pixels of an ornament that match: 0.89 to 1.00 on the recorded bars; next to one it falls below 0.6 within 3 columns
COLOURED = 45                   # difference between the strongest and the weakest colour channel: the fill has more, also under a white ring; grey and black have less
EDGE = 3                        # columns on each side of the edge of the fill that must be clear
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


def _percent(small, x0, x1, rows):
    """How far the fill goes from X0 to X1, in percent, or '?'.

    The left end of the bar shows the fill: its hue, its brightness, and its shade (one of the four rows is bright, one is dark; nothing that flies in front of the bar has this shade). A column is `fill`
    when it has all three, `empty` when it is dark. Everything else (a white ring, a circle in another colour) is something in front of the bar and says nothing. The edge of the fill is certain only when
    the last columns before it are fill and the first ones behind it are empty, and no empty column stands left of it."""
    part = small[rows, x0:x1].astype(float)
    column = np.median(part, axis=0)
    level, colour = column.max(axis=1), column.max(axis=1) - column.min(axis=1)
    head = np.flatnonzero((colour[:10] >= 60) & (level[:10] >= 130))
    if not len(head) or head[0] > 2:   # no fill at the left end: an empty bar, or something in front of the end
        return 0 if ((level <= 110) & (colour < COLOURED)).all() else '?'
    hue = cv2.cvtColor(column.round().astype(np.uint8)[None], cv2.COLOR_BGR2HSV)[0, :, 0].astype(int) * 2
    shades, usual = np.median(part[:, head], axis=1), np.median(level[head])
    channel = int(np.argmax(shades.max(axis=0) - shades.min(axis=0)))
    bright, dark = int(np.argmax(shades[:, channel])), int(np.argmin(shades[:, channel]))
    depth, step = shades[bright, channel] - shades[dark, channel], part[bright, :, channel] - part[dark, :, channel]
    turned = np.abs((hue - int(np.median(hue[head])) + 180) % 360 - 180)
    fill = (colour >= COLOURED) & (turned <= 20) & (level >= 0.6 * usual) & (step >= 0.4 * depth)
    empty = level <= 0.5 * usual
    if depth < 30 or not fill.any():
        return '?'
    cut = int(np.flatnonzero(fill)[-1]) + 1
    sure = fill[max(0, cut - EDGE):cut].all() and empty[cut + 1:cut + 1 + EDGE].all() and not empty[:cut].any()   # the column at the edge is a mixture
    return round(100 * cut / len(fill)) if sure else '?'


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


def read(frame, arena=False):
    """Every enemy HP bar of FRAME: the reading of the tools (enemy.hp_stack), completed from the ends when these have every bar that the tools saw (or saw a piece of).
    Where both have a number for one bar and the numbers differ, the bar is `?`. A drawn ring does that: one gold column of the right end inside the bar makes it `100%` for the tools. No recorded capture does.
    ARENA: the reading of the tools alone. There the next move is opened by the run state of the tools (wave_change.update), and that state must not say less than the answer of the service."""
    small = enemy.small_frame(frame)
    tools = [(int(x0), int(x1), lower, upper) for x0, x1, lower, upper in enemy.hp_stack(small)]
    ends = None if arena else stack(small)
    inside = lambda piece, bar: bar[0] - enemy.EDGE_SHIFT <= piece[0] and piece[1] <= bar[1] + enemy.EDGE_SHIFT   # noqa: E731
    if not ends or not all(any(inside(piece, bar) for bar in ends) for piece in tools):
        return tools
    out = []
    for x0, x1, lower, upper in ends:
        whole = next((bar for bar in tools if abs(bar[0] - x0) <= enemy.CAP_SHIFT and abs(bar[1] - x1) <= enemy.CAP_SHIFT), None)
        out.append((*whole[:2], _agreed(whole[2], lower), _agreed(whole[3], upper)) if whole else (x0, x1, lower, upper))   # a piece of a bar has no number of its own
    return out
