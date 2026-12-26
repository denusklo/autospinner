"""Work order 164 (issue #145): a board under the green grid 結界地型 ("6x5 個位置出現結界地型": a green glow on the edge of the board and thin white lines over all 30 cells). No device access.

The grid is ONE picture that the game lays over the board, and it pulses: its opacity goes up and down, nothing else of it changes. So a picture of such a board is, for each pixel and channel,

    seen = rune * (1 - G / WHITE) + L         L = L0 + phase * (L1 - L0),  G = the green channel of L

with ONE number, the `phase`, for the whole board. L0 and L1 are the light of the grid at the phases 0 and 1 (fixtures/grid/light-0.png and light-1.png). make_wo164_grid.py measured them on 46 recorded
pictures of 13 boards of two days (2026-12-16 and the owner's battles of 2026-12-26), over the whole pulse (work order 166; ten pictures up to phase 0.99 were not enough: at the brightest moment a white line was
up to 44 levels off). The grid was the same picture each time, and in a battle of 2026-12-01 that it never saw.
The wood of the board between the runes is known (fixtures/grid/wood.png), so the phase is read there, and `look` then takes the grid OUT of the picture.

What is left is the board as the game draws it without the grid. Every reader and every rule of the tools judges THAT picture, as on any other board: the node reader, the comparison of each cell with the
saved runes (turn.ordinary), the marks, the states, the gate (special_cells.PreTouch). Nothing is taken for "the grid" by a name or by a score: a flag that the haze made is gone, a real mark is still there
(taking the grid out can only make a difference stronger: each pixel is divided by a number below 1). Measured on these pictures (test_wo164_replay.py, test_wo166_replay.py): each of the 1,168 plain runes
matches a saved one (at most 13 strong pixels, the limit is 45), also with a light that was measured without its board (`make_wo164_grid.py --without BOARD`). The node reader flags one of them on one picture
(with the grid it flags 5 to 12 cells): `Light$` at 5,3, a fire share of 0.1803 with the limit 0.18 (spin_one.grid_doubt).

It refuses, never guesses: the grid is not on the picture (marks.find_overlays), the phase is outside PHASES, or the grid does not explain the wood between the runes (FIT_SHARE).
"""
from collections import OrderedDict, namedtuple
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np

import marks
import overlay_read

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'fixtures' / 'grid'
NAME = 'grid'                # the name of marks.find_overlays and of `drag.py --overlay`
TEXT = '結界地型'
PHASES = (-1.0, 2.0)         # the whole pulse: -0.73 to 1.82 on the 135 still pictures of the battle of 2026-12-26 (work order 166). A board without the grid reads about -3.4
FIT_OFF = 8                  # levels that a wood pixel may differ from the model (recorded: 99 percent of them at most 3.6 on a board without a skull)
FIT_SHARE = 0.85             # share of the wood pixels within FIT_OFF (recorded: 0.999 without a skull, 0.969 with two skulls, 0.957 with two skulls and the red frame of our app; without the grid 0.82 at most)
SEEN_SHARE = 0.40            # the same share for `on_wood`: is this the grid at all? 30,410 recorded pictures: 0.59 and more where the grid lies on the board, also while runes dissolve or behind a dialog; 0.21 at most on every other picture with a phase inside PHASES
WHITE = 251.0                # the strongest channel of the light of the grid where it covers a rune whole (fitted: 250 to 252 leave the least difference, about 1 level)
SLOPE_MIN = 0.35             # a rune pixel keeps at least this share of its light (999 of 1,000 pixels keep 0.48 and more at the brightest recorded phase); it bounds what one level of noise can become
PULSE_OFF = 40               # levels that a pixel of the live picture may lie outside the pulse of the planning picture (see `check`: recorded 28.5 at most, 31.1 with a light that never saw the board)
CELL = 90


class Unexplained(ValueError):
    """The picture is no board under the grid that this file can read. The callers stop."""


class Planned(str):
    """The value of `overlay` of drag.execute_plan and PreTouch for a move that was PLANNED on the board without the grid (spin_one.py). It is the name `grid`, so everything that asks for the name
    works; special_cells.PreTouch takes the grid out of the reference and of every live picture before it reads them, instead of the rules of `drag.py --overlay grid` (a typed plan: unchanged). drag.py
    then sees no grid on the reference of the gate, so its own comparison leaves no cell out; its log line shows this text."""
    def __str__(self):
        return 'grid (taken out of the picture before any reader, grid_board.py)'


PLANNED = Planned(NAME)
Look = namedtuple('Look', 'phase share frame')   # phase of the pulse, share of the wood that the grid explains, the frame with the grid taken out of its board


@lru_cache(maxsize=1)
def _picture():
    """(L0, L1 - L0, wood, mask of the wood pixels) as float32."""
    def read(name, flag):
        image = cv2.imread(str(FOLDER / name), flag)
        if image is None or image.shape[:2] != (450, 540):
            raise FileNotFoundError(f'fixtures/grid/{name}')
        return image
    low, high = (read(f'light-{n}.png', cv2.IMREAD_COLOR).astype(np.float32) for n in (0, 1))
    wood = read('wood.png', cv2.IMREAD_UNCHANGED)
    return low, high - low, wood[..., :3].astype(np.float32), wood[..., 3] > 0


def _layer(phase):
    """(share of the rune that stays, light of the grid) of every pixel at PHASE."""
    low, step, _, _ = _picture()
    light = np.clip(low + phase * step, 0, 255)
    return np.maximum(1 - light[..., 1:2] / WHITE, SLOPE_MIN), light


def seen(frame):
    """True when the picture test of marks.py sees the green grid on FRAME (540x1170): its green edge, and where that is as bright as another green light also the wood (`on_wood`)."""
    return NAME in marks.find_overlays(frame)


def on_wood(frame):
    """True when the wood between the runes of FRAME shows the picture of the grid at a phase of its pulse. For marks.find_overlays, which asks it only where the green edge is too bright to tell the grid
    from a beam. It says that the grid is there, not that the board can be read: `look` wants FIT_SHARE and a phase of the recorded pulse (a grid brighter than any recorded one is seen here, and stops there)."""
    phase, share = _phase(marks.board(frame))
    return phase >= PHASES[0] and share >= SEEN_SHARE


def _phase(board):
    """(phase, share of the wood pixels that the grid explains at that phase): a least-squares fit that leaves out what does not fit (a skull, a badge or a spark over the wood)."""
    low, step, wood, mask = _picture()
    base, slope = (wood * (1 - low[..., 1:2] / WHITE) + low)[mask], (step - wood * step[..., 1:2] / WHITE)[mask]
    off, weight = board[mask].astype(np.float32) - base, np.ones(int(mask.sum()), np.float32)
    phase = 0.0
    for _ in range(8):
        phase = float((weight[:, None] * off * slope).sum() / (weight[:, None] * slope * slope).sum())
        rest = np.abs(off - phase * slope).max(axis=1)
        weight = (rest <= max(6.0, 2 * float(np.median(rest)))).astype(np.float32)
    return phase, float((rest <= FIT_OFF).mean())


_LOOKS = OrderedDict()


def look(frame):
    """The Look of FRAME (540x1170), or Unexplained with the reason. The frame of a Look is a copy: only the board differs."""
    if getattr(frame, 'shape', None) != (1170, 540, 3):
        raise Unexplained('the picture is no 540x1170 frame of the recorder')
    key = sha256(np.ascontiguousarray(frame)).digest()
    if key not in _LOOKS:
        if not seen(frame):
            raise Unexplained('the green grid is not on this picture')
        board = marks.board(frame)
        phase, share = _phase(board)
        if not PHASES[0] <= phase <= PHASES[1]:
            raise Unexplained(f'the grid fades in or out (phase {phase:.2f}, the pulse of the recorded grid is -0.73 to 1.82)')
        if share < FIT_SHARE:
            raise Unexplained(f'the grid explains only {share:.0%} of the wood between the runes (at least {FIT_SHARE:.0%}): something else lies over the board')
        stays, light = _layer(phase)
        out = frame.copy()
        out[620:1070] = np.clip((board - light) / stays, 0, 255).round().astype(np.uint8)
        _LOOKS[key] = Look(phase, share, out)
        while len(_LOOKS) > 6:
            _LOOKS.popitem(last=False)
    _LOOKS.move_to_end(key)
    found = _LOOKS[key]
    return found._replace(frame=found.frame.copy())


def lay(frame, phase):
    """The inverse of `look`: FRAME (a board WITHOUT the grid) with the grid at PHASE laid over its board. For tests and tables: a recorded plain board becomes a grid board."""
    stays, light = _layer(phase)
    out = frame.copy()
    out[620:1070] = np.clip(marks.board(frame) * stays + light, 0, 255).round().astype(np.uint8)
    return out


def _where(cells):
    return ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))


def unread(frame, labels=None, own=(), skulls=()):
    """None, or one line that names the cells of FRAME (the grid taken out) that are not read. Each cell is read by the hue of the rune AND by its symbol (overlay_read.read_cell), and both must name one
    colour. A cell of OWN has a look with a colour rule of its own (an enhanced rune, an eye badge: a pale rune has no hue vote): one confident reading is enough there. A cell of SKULLS is read beside
    the skull (marks.base_colour with skull=True), and no confident reading may name another colour. Two readings that differ are never a reading.
    LABELS: the 30 colour names of the plan (index y*6+x): each cell must read as its colour. Without LABELS (before the search) only what no rule can read is named."""
    out = []
    for (x, y), found in overlay_read.read_board(frame).items():
        want = marks.LETTERS[labels[y * 6 + x]] if labels is not None else None
        letter, enough = found.letter, found.how == 'hue+symbol' or (x, y) in own
        if (x, y) in skulls and found.how != 'conflict':
            beside = marks.base_colour(frame, x, y, skull=True)
            beside = marks.LETTERS[beside] if beside else None
            letter, enough = (beside, True) if letter in (None, beside) else (None, False)
        if letter is None or (labels is not None and (letter != want or not enough)):
            out.append(f'{x},{y} (' + (f'the plan has {want}, ' if want else '') + f'the picture {letter or "nothing sure"}: {found.note})')
    return '; '.join(out) or None


def check(planning, live):
    """None when the LIVE frame shows the board of the PLANNING frame (both with the grid, 540x1170) and differs from it by no more than the pulse, else the reason (one line).

    Between two pictures of one board only the phase changes, so each pixel of the live board is known: the planning pixel with the grid taken out and laid on again at the phase of the live picture. A
    picture that lies ABOVE the grid (a skull, a badge) does not pulse: there the pixel stays as it was. So a live pixel must lie between these two values, PULSE_OFF levels more or less, in every
    channel, and NO pixel may lie outside. Recorded: 28.5 levels at most over the 204 pairs of recorder pictures of one board, which differ by up to 66 levels from each other (native captures made smaller here:
    32.5 at most); with a light that was measured WITHOUT the board 31.1 (36.5). Two neighbours of different colours that change places put at least 8,700 pixels outside (508 cases)."""
    try:
        first, now = look(planning), look(live)
    except Unexplained as error:
        return str(error)
    before, after = marks.board(planning).astype(np.float32), marks.board(live).astype(np.float32)
    (stays, light), (stays_now, light_now) = _layer(first.phase), _layer(now.phase)
    pulsed = (before - light) / stays * stays_now + light_now
    off = np.maximum(np.minimum(before, pulsed) - after, after - np.maximum(before, pulsed)).max(axis=2) > PULSE_OFF
    if off.any():
        cells = [(x, y) for y in range(5) for x in range(6) if off[CELL * y:CELL * (y + 1), CELL * x:CELL * (x + 1)].any()]
        return (f'{int(off.sum())} pixels changed by more than the pulse of the grid explains, in the cells ' + ' '.join(f'{x},{y}' for x, y in cells[:8]) + (' ...' if len(cells) > 8 else ''))
    return None
