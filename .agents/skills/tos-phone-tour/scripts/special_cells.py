"""Refuse a drag over a rune that autospin calls unknown or special unless the user answered for it.

Eval 2 (S3): the solver refused a board (ABORT=unknown-or-special 3,4:Water^), the agent judged the
rune from a crop, typed the board by hand and sent it through drag.py. A hand-written board file
cannot bypass this module: it reads the frames, not the plan. No device access of its own.

Rule: every cell that autospin's reader (--turn-frame --dry --inspect-cells --cell-rgb) reports as
unknown or special needs ONE user-verified answer for exactly those pixels (known_states evidence
rules: page answer, matching crop hash, no conflict). Otherwise the drag is refused before touch.
A puzzle-outline frame is not judged here (its own gates stay).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
import layout  # board geometry, HUD regions and anchors of the game version in layouts/CURRENT
import subprocess as sp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PHONE = ROOT/'phone'
PLAIN = ('Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart')
ASK = ('Run phone/tools/ask_user.py RUN {cells} --image FRAME.png on this frame, let the user answer on the '
       'review page, then plan again. A hand-written board file does not replace the answer.')


class Refused(ValueError):
    """Caller converts this into drag.GuardRefusal (exit 1, no touch)."""


def upscale(frame):
    """The same 1080x2340 pixels that review crops are cut from (rune_data.frame)."""
    import cv2
    if frame.shape == (1170, 540, 3):
        return cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_CUBIC)
    if frame.shape == (2340, 1080, 3):
        return frame
    raise Refused('Cannot inspect a frame of shape %s.' % (frame.shape,))


def crop_png(full, x, y):
    import cv2
    b = layout.load().board()
    top, left, cell = b['top'] + b['cell']*y, b['left'] + b['cell']*x, b['cell']
    tile = full[top:top+cell, left:left+cell]
    ok, png = cv2.imencode('.png', tile)
    if not ok:
        raise Refused('Cannot encode the cell crop.')
    return png.tobytes()


def inspect(frame, timeout=10):
    """Return None for 30 plain runes or a puzzle frame, else the list of (x, y, label) special cells."""
    import cv2
    upscale(frame)  # shape check
    image = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST) if frame.shape == (1170, 540, 3) else frame
    rgba = cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes()
    try:
        proc = sp.run(['node', str(PHONE/'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'],
                      input=rgba, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout, check=False)
    except (OSError, sp.TimeoutExpired) as error:
        raise Refused(f'Cannot inspect the cells before touch ({type(error).__name__}). No touch.') from error
    text = proc.stdout.decode('utf-8', 'replace')
    if proc.returncode:
        raise Refused('The cell reader failed before touch. No touch. ' + text.strip()[:160])
    if re.search(r'^\[TOS\] ORDINARY_CELLS=', text, re.M) or re.search(r'^\[TOS\] ABORT=puzzle_outline', text, re.M):
        return None
    if not re.search(r'^\[TOS\] ABORT=unknown-or-special ', text, re.M):
        raise Refused('The cell reader gave no usable answer. No touch. ' + text.strip()[:160])
    entries = re.search(r'^\[TOS\] CELL_RGB=(\S+)', text, re.M)
    cells = entries[1].split(',') if entries else []
    if len(cells) != 30:
        raise Refused('The cell reader gave an incomplete cell list. No touch.')
    special = []
    for i, entry in enumerate(cells):
        name, _, rest = entry.partition(':')
        unknown = rest.rsplit(':', 1)[-1] != '0'
        if unknown or name not in PLAIN:
            special.append((i % 6, i // 6, name))
    if not special:
        raise Refused('The cell reader refused the board but named no cell. No touch.')
    return special


class PreTouch:
    """Preflight on the reference frame (before the touch session), then a cheap check of the live frame."""

    def __init__(self, reference_path, review=None, inspector=inspect):
        self.path = Path(reference_path) if reference_path is not None else None
        self.review, self.inspector = review, inspector
        self.rules = None
        self.covered = set()   # crop PNG hashes already covered by a user answer
        self.reference = None

    def _rules(self):
        if self.rules is None:
            sys.path.insert(0, str(PHONE/'tools'))
            import known_states
            try:
                self.rules = known_states.KnownStates(self.review or known_states.REVIEW)
            except (OSError, ValueError, KeyError, TypeError) as error:
                raise Refused(f'The saved user answers are invalid ({error}). No touch.') from error
        return self.rules

    def _require(self, full, cells):
        rules = self._rules()
        missing = []
        for x, y, label in cells:
            png = crop_png(full, x, y)
            ok, reason = rules.covered(png)
            if ok:
                self.covered.add(png)
            else:
                missing.append((x, y, label, reason))
        if missing:
            where = '; '.join(f'{x},{y}:{label} ({reason})' for x, y, label, reason in missing)
            cells_arg = ' '.join(f'{x},{y}' for x, y, *_ in missing)
            raise Refused(f'Unknown or special rune without a user answer: {where}. No touch. ' + ASK.format(cells=cells_arg))

    def _read_reference(self):
        import cv2
        import numpy as np
        data = self.path.read_bytes()
        if self.path.suffix.lower() == '.raw':
            import drag
            return drag.raw_frame(data)
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise Refused('Cannot read the reference frame. No touch.')
        return frame

    def preflight(self):
        self.reference = self._read_reference()
        cells = self.inspector(self.reference)
        if cells:
            self._require(upscale(self.reference), cells)

    def veto(self, live):
        """Inside the capture-age window: one reader run; a heavy answer lookup only if the live frame differs."""
        cells = self.inspector(live)
        if not cells:
            return
        full = upscale(live)
        fresh = [c for c in cells if crop_png(full, c[0], c[1]) not in self.covered]
        if fresh:
            self._require(full, fresh)


def require_answers(frame, cells, review=None):
    """Raise Refused unless every (x, y, label) cell of the frame has a user-verified answer.

    Used by freeze_live for enhanced runes that the signature gate would otherwise accept alone.
    """
    PreTouch(None, review=review)._require(upscale(frame), cells)
