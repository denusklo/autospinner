"""Combo counter reader (work order 66): the number that the game shows during the dissolve.

During the dissolve the game draws a gold counter ("7 Combo!!", with "+150%" above it) at a fixed place at the bottom right
of the board (540x1170 frame: digits at x 255 to 350, y 970 to 1040). Each new combo shows its digit by dropping in and settling;
the last digit stays on screen for about 2 seconds, then it fades. After the settle the counter is gone: a frame that was
captured late holds nothing, and the reader then says None.

Reader: the counter area is cut from the frame (grey), the digit templates (fixtures/combo, cut from recorded turns by
make_combo_templates.py) are matched at three scales (normalised correlation; OpenCV only, no new dependency), and the matches
are read left to right. A digit counts at a score of 0.80 or more (the best score on 2,346 frames without a counter was 0.67; of
9,016 saved captures the only 10 frames that reach 0.72 are real counters). The units digit must sit in its slot, a tens digit
about 38 px to its left, a hundreds digit again 38 px further (no recording has three digits yet). Anything else is None: the reader never guesses a number.

  python combo.py FRAME.png [...]     print `COMBO value=<n or ?> score=<s>` for each frame; raw frames (.raw) work too
Use from code: read(frame) -> Reading or None; seen(frames) -> the highest number on any frame (or None).
The counter is a lower bound of the real combos of a move: only the frames that were captured count.
"""
from dataclasses import dataclass
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / 'fixtures' / 'combo'
DEFAULT_SHOTS = str(HERE.parents[3] / 'phone' / 'screenshots')
ROI = (170, 900, 540, 1070)          # x0, y0, x1, y1 of the counter area in a 540x1170 frame
SEARCH = (55, 30, 200, 165)          # x0, y0, x1, y1 inside the ROI where a digit can be (it drops in from the top right)
SCALES = (0.9, 1.0, 1.1)
THRESHOLD = 0.80
PREFILTER = 0.55                     # at the plain scale; the best score of a frame without a counter is 0.72 over all scales
UNITS_X = (150, 186)                 # centre x of the units digit inside the ROI (settled 163 to 169; 180 while it drops in)
GAP = (26, 52)                       # distance from a digit to the digit on its right (settled: 38); numbers grow to the left
NAMES = ('0', '1', '1b', '2', '3', '3b', '4', '4b', '5', '6', '6b', '7', '7b', '8', '9')   # b: a second look of the same digit


@dataclass(frozen=True)
class Reading:
    value: int
    score: float        # the weakest digit score
    digits: str


def roi_of(frame):
    """The grey counter area of a 540x1170 (or 1080x2340) BGR frame."""
    if frame.shape[:2] == (2340, 1080):
        frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    if frame.shape[:2] != (1170, 540):
        raise ValueError('Expected a 540x1170 or 1080x2340 frame.')
    x0, y0, x1, y1 = ROI
    area = frame[y0:y1, x0:x1]
    return cv2.cvtColor(area, cv2.COLOR_BGR2GRAY) if area.ndim == 3 else area


_loaded = {}


def templates():
    """{name: [(scale, grey template)]}; a missing file is an error, never a silent gap."""
    if not _loaded:
        for name in NAMES:
            path = TEMPLATES / f'digit-{name}.png'
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                raise FileNotFoundError(path)
            _loaded[name] = [(s, cv2.resize(image, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)) for s in SCALES]
    return _loaded


def candidates(area, quick=False):
    """Best match per digit in the search window: [(score, digit, centre x, centre y)], best first.
    QUICK: when no digit reaches PREFILTER at the plain scale, stop there (a frame without a counter costs a third); a counter
    that is mid-animation at another scale is then read on a later frame."""
    x0, y0, x1, y1 = SEARCH
    window = area[y0:y1, x0:x1]
    found = []
    if quick:
        top = max(float(cv2.matchTemplate(window, scaled[1][1], cv2.TM_CCOEFF_NORMED).max()) for scaled in templates().values())
        if top < PREFILTER:
            return [(top, '?', 0, 0)]
    for name, scaled in templates().items():
        best = (-1.0, 0, 0)
        for scale, template in scaled:
            result = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
            _, score, _, at = cv2.minMaxLoc(result)
            if score > best[0]:
                best = (float(score), at[0] + x0 + template.shape[1] // 2, at[1] + y0 + template.shape[0] // 2)
        found.append((best[0], name[0], best[1], best[2]))
    return sorted(found, reverse=True)


def read_area(area):
    """Reading of one counter area, or None when no number is on it (or it cannot be read with certainty)."""
    keep = []
    for score, digit, x, y in candidates(area, quick=True):
        if score >= THRESHOLD and all(abs(x - k[2]) >= 20 for k in keep):
            keep.append((score, digit, x, y))
    keep.sort(key=lambda k: k[2])
    if not keep or len(keep) > 3:
        return None
    if not UNITS_X[0] <= keep[-1][2] <= UNITS_X[1]:
        return None
    if any(not GAP[0] <= right[2] - left[2] <= GAP[1] for left, right in zip(keep, keep[1:])) or keep[0][1] == '0' and len(keep) > 1:
        return None
    digits = ''.join(k[1] for k in keep)
    if int(digits) < 1:
        return None
    return Reading(int(digits), round(min(k[0] for k in keep), 3), digits)


def read(frame):
    return read_area(roi_of(frame))


def seen(frames):
    """The highest number on any of the frames (BGR arrays), or None when no frame shows a counter."""
    values = []
    for frame in frames:
        try:
            reading = read(frame)
        except ValueError:
            continue        # not a 540x1170 capture: no counter
        if reading is not None:
            values.append(reading.value)
    return max(values) if values else None


def load(path):
    path = Path(path)
    if path.suffix.lower() == '.raw':
        import drag
        return drag.raw_frame(path.read_bytes())
    frame = cv2.imread(str(path))
    if frame is None:
        raise ValueError(f'cannot read {path}')
    return frame


def main(argv=None):
    paths = list(sys.argv[1:] if argv is None else argv)
    if not paths or paths[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if paths else 2
    for path in paths:
        reading = read(load(path))
        print(f'COMBO value={reading.value if reading else "?"} score={reading.score if reading else "-"} file={path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
