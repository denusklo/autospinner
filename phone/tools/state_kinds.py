"""Recognise animated rune states by KIND, not by identical pixels (work order 62). Read-only, no device access.

Why: the glow of a sticky rune, the shield of a blessed (加護) rune and the beam over a shot row animate, so no two frames
show the same pixels and a per-pixel user answer ("no unique user answer for these pixels") can never match twice. The
user's answer for ONE such cell names the KIND. This module says, for a frame, which cells show which kind:

  sticky   glow haze over the symbol (a touch stops the move). Cell level: low saturation and a bright, flat centre
           (`haze`), the cell is not in a beam row and not a shield, and its look is close to an exemplar of sticky
           (the crops of the user's answers, plus the saved examples in fixtures/state-kinds).
  blessed  the glass shield sprite (加護). Cell level: the pale rim of the shield matches the template that is the
           median of the saved blessed crops (rim pixels outside the central symbol), and no pale pixels lie off the rim.
  shot     a beam: a band of near-white lines that spans the whole board width (>= BEAM_FRACTION of every line, at least
           BEAM_LINES lines), with a green glow on both sides. Every cell of the row(s) it covers is a shot cell.

All numbers below were measured on the saved boards of 2026-12-09 and 2026-12-10 (arena-t1, arena-1209, relic-run:
711 boards, 21,330 cells; `python state_kinds.py --measure DIR...` prints them again). They are limits with a margin, not
fitted to the single best sample.

  sticky   20 sticky cells (2 cells x 10 frames, other animation phases): S_core 19-94 (limit 115), V_core 236-254 (limit
           230), grad_core 44-85 (limit 95), distance to an answered exemplar 0.37-0.58 (limit 0.70). Plain boards: no cell
           passes the haze limits (0 of 21,330 outside beam rows and outside the known sticky cells; the beam rows and the
           blessed shields are removed first). Look-alikes: enhanced Dark S_core 89+, GO tag grad_core 210+, blessed grad 78+.
  blessed  151 blessed cells: rim score 0.92-1.00 (partly covered or washed cells 0.59-0.77); the best other cell
           scores 0.52 (a faded heart). Limit BLESSED_MIN = 0.70.
  shot     13 beam frames: band lines 38-51 and 397-412 (fraction 0.99); no other board has a line above 0.66.
           Limit BEAM_FRACTION = 0.90.

Anything that stays below a limit is "unknown look": the caller refuses and asks the user.
"""
from collections import namedtuple
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / 'fixtures' / 'state-kinds'
KINDS = ('sticky', 'blessed', 'shot')
STOP_KINDS = ('sticky', 'shot')        # a touch stops the move: the route must not pass through the cell
CELL = 90                              # a cell of the 540x1170 frame
BOARD_TOP, BOARD_ROWS, BOARD_COLS = 620, 5, 6

BEAM_FRACTION = 0.90                   # share of one pixel line that is near white (V >= 235, S <= 90)
BEAM_LINES = 6                         # consecutive lines
BEAM_GLOW = 0.30                       # share of luminous coloured pixels in the 10 lines on each side of the band
BEAM_GLOW_HUE = (30, 75)
HAZE_S, HAZE_V, HAZE_GRAD = 115, 230, 95
STICKY_DISTANCE = 0.70                 # feature distance to the nearest sticky exemplar
BLESSED_MIN = 0.70
RIM_RADIUS = 28                        # the rim is looked for outside the central symbol

Seen = namedtuple('Seen', 'state score confident detail')


def to_board(frame):
    """The 450x540 board of a 1170x540 or 2340x1080 frame (or the board itself)."""
    if frame.shape == (BOARD_ROWS * CELL, BOARD_COLS * CELL, 3):
        return frame
    if frame.shape == (2340, 1080, 3):
        frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    if frame.shape != (1170, 540, 3):
        raise ValueError(f'Cannot read a board from a frame of shape {frame.shape}.')
    return frame[BOARD_TOP:BOARD_TOP + BOARD_ROWS * CELL]


def tile(board, x, y):
    return board[CELL * y:CELL * (y + 1), CELL * x:CELL * (x + 1)]


_yy, _xx = np.mgrid[:CELL, :CELL]
_RADIUS = np.hypot(_yy - CELL / 2, _xx - CELL / 2)
_CORE = _RADIUS <= 20
_RING = _RADIUS >= RIM_RADIUS


def small(crop):
    """A 90x90 cell from a 180x180 review crop (or a cell that is 90 already)."""
    if crop.shape[:2] == (CELL, CELL):
        return crop
    return cv2.resize(crop, (CELL, CELL), interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------- shot rows

def _runs(flags):
    out, i = [], 0
    while i < len(flags):
        if flags[i]:
            j = i
            while j + 1 < len(flags) and flags[j + 1]:
                j += 1
            out.append((i, j))
            i = j + 1
        else:
            i += 1
    return out


def beam_bands(board):
    """[(first line, last line)] of the beams on the board (full-width near-white bands with a green glow)."""
    hsv = cv2.cvtColor(board, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    white = ((v >= 235) & (s <= 90)).mean(1)
    bands = []
    for first, last in _runs(white >= BEAM_FRACTION):
        if last - first + 1 < BEAM_LINES:
            continue
        glow = []
        for lo, hi in ((first - 10, first - 1), (last + 1, last + 10)):
            seg = slice(max(lo, 0), min(hi + 1, board.shape[0]))
            lit = (v[seg] >= 150) & (s[seg] >= 70)
            hue = h[seg][lit]
            ok = hue.size and BEAM_GLOW_HUE[0] <= np.median(hue) <= BEAM_GLOW_HUE[1]
            glow.append(float(lit.mean()) if ok else 0.0)
        if min(glow) >= BEAM_GLOW:
            bands.append((first, last))
    return bands


def shot_rows(board):
    """{row: score} of the rows that a beam covers. A band on the edge of two rows covers both (strict)."""
    rows = {}
    for first, last in beam_bands(board):
        for row in range(first // CELL, last // CELL + 1):
            rows[row] = 1.0
    return rows


# ---------------------------------------------------------------- blessed (加護 shield)

def _pale(cell):
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
    return (hsv[..., 1] <= 110) & (hsv[..., 2] >= 190)


_template = {}


def rim_template():
    """(rim, wide): the shield rim mask (pixels that >= 80% of the saved blessed crops show pale, outside the symbol)
    and the same mask dilated (pale pixels outside `wide` are not part of a shield)."""
    if 'rim' not in _template:
        crops = sorted(FIXTURES.glob('blessed-*.png'))
        if not crops:
            raise FileNotFoundError('fixtures/state-kinds/blessed-*.png')
        masks = [_pale(small(cv2.imread(str(p)))) for p in crops]
        rim = (np.mean(masks, axis=0) >= 0.8) & _RING
        _template['rim'] = rim
        _template['wide'] = cv2.dilate(rim.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    return _template['rim'], _template['wide']


def blessed_score(cell):
    """Share of the rim that is pale, minus three times the share of pale pixels off the rim (1.0 = a shield)."""
    rim, wide = rim_template()
    pale = _pale(cell) & _RING
    return float((pale & rim).sum() / rim.sum() - 3 * (pale & ~wide).sum() / (_RING & ~wide).sum())


# ---------------------------------------------------------------- sticky (glow haze)

def haze(cell):
    """(mean S, mean V, mean gradient) of the central disc: a glow lifts V, lowers S and washes out the symbol."""
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
    gray = cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY).astype(np.float32)
    magnitude = np.hypot(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    return float(hsv[..., 1][_CORE].mean()), float(hsv[..., 2][_CORE].mean()), float(magnitude[_CORE].mean())


def hazy(cell):
    s, v, g = haze(cell)
    return s <= HAZE_S and v >= HAZE_V and g <= HAZE_GRAD


def _features(cell):
    from train_cell_classifier import features   # lazy: the portable readers copy only some modules
    return features(cv2.resize(cell, (180, 180), interpolation=cv2.INTER_CUBIC))


class Exemplars:
    """Crops of the kinds: the saved examples (fixtures/state-kinds/<state>-*.png) and the crops of the user's answers.

    A user answer of state S for one cell teaches the KIND S: its crop becomes an exemplar of S (known_states.KnownStates
    .exemplars). The same kind in another animation phase is then recognised."""

    def __init__(self, extra=None, fixtures=True):
        """EXTRA: {state: [crop]} or a function that returns it (called when the first distance is asked: reading the
        saved answers costs a second, and most frames have no hazy cell)."""
        self.crops = {}
        for state in (KINDS if fixtures else ()):
            for path in sorted(FIXTURES.glob(state + '-*.png')):
                image = cv2.imread(str(path))
                if image is not None:
                    self.crops.setdefault(state, []).append(small(image))
        self._extra = extra
        self._features = {}

    def _load(self):
        extra, self._extra = self._extra, None
        if callable(extra):
            extra = extra()
        for state, images in (extra or {}).items():
            for image in images:
                self.crops.setdefault(state, []).append(small(image))
        self._features = {}

    def distance(self, state, cell):
        """Distance of CELL to the nearest exemplar of STATE (inf when there is none)."""
        if self._extra is not None:
            self._load()
        if state not in self._features:
            self._features[state] = [_features(c) for c in self.crops.get(state, [])]
        mine = self._features[state]
        if not mine:
            return float('inf')
        f = _features(cell)
        return float(min(np.linalg.norm(f - m) for m in mine))


# ---------------------------------------------------------------- the frame

Recognised = namedtuple('Recognised', 'cells shot_rows')


def recognise(frame, exemplars=None):
    """What kinds does FRAME show? -> Recognised(cells={(x, y): [Seen]}, shot_rows={row: score}).

    A shot row gives every cell of the row the state shot. Blessed and sticky are judged per cell; a cell in a beam row
    is not judged for them (the beam washes it out; the route must avoid the row anyway)."""
    board = to_board(frame)
    exemplars = exemplars or Exemplars()
    rows = shot_rows(board)
    cells = {}
    for y in range(BOARD_ROWS):
        for x in range(BOARD_COLS):
            cell = tile(board, x, y)
            seen = []
            if y in rows:
                seen.append(Seen('shot', rows[y], True, f'beam over row {y}'))
            else:
                score = blessed_score(cell)
                if score >= BLESSED_MIN:
                    seen.append(Seen('blessed', score, True, f'shield rim score {score:.2f}'))
                elif hazy(cell):
                    s, v, g = haze(cell)
                    distance = exemplars.distance('sticky', cell)
                    seen.append(Seen('sticky', distance, distance <= STICKY_DISTANCE,
                                     f'glow haze (S {s:.0f}, V {v:.0f}, gradient {g:.0f}), look distance {distance:.2f} to a sticky example'))
            if seen:
                cells[(x, y)] = seen
    return Recognised(cells, rows)


def measure(folders, out=print):
    """Count what recognise() says on the saved boards (the false-positive measurement of this module's docstring)."""
    import collections
    sys.path.insert(0, str(HERE))
    total, counts, examples = 0, collections.Counter(), collections.defaultdict(list)
    exemplars = Exemplars()
    for folder in folders:
        for path in sorted(Path(folder).glob('*')):
            if path.suffix.lower() not in ('.png', '.raw'):
                continue
            if path.suffix.lower() == '.raw':
                raw = path.read_bytes()
                if len(raw) != 1170 * 540 * 3:
                    continue
                frame = cv2.cvtColor(np.frombuffer(raw, np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
            else:
                frame = cv2.imread(str(path))
                if frame is None or frame.shape not in ((1170, 540, 3), (2340, 1080, 3)):
                    continue
            total += 1
            for cell, seen in recognise(frame, exemplars).cells.items():
                for s in seen:
                    key = (s.state, 'confident' if s.confident else 'unsure')
                    counts[key] += 1
                    if len(examples[key]) < 5:
                        examples[key].append(f'{path.name}:{cell[0]},{cell[1]}')
    out(f'{total} frames')
    for key, n in sorted(counts.items()):
        out(f'{key[0]:8} {key[1]:9} {n:5} cells   e.g. {" ".join(examples[key])}')
    return counts


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == '--measure':
        measure(sys.argv[2:])
    else:
        print(__doc__)
