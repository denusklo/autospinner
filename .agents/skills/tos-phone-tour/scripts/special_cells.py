"""Refuse a drag over a rune that autospin calls unknown or special unless the user answered for it.

Eval 2 (S3): the solver refused a board (ABORT=unknown-or-special 3,4:Water^), the agent judged the
rune from a crop, typed the board by hand and sent it through drag.py. A hand-written board file
cannot bypass this module: it reads the frames, not the plan. No device access of its own.

Rule: every cell that autospin's reader (--turn-frame --dry --inspect-cells --cell-rgb) reports as
unknown or special needs ONE user-verified answer for exactly those pixels (known_states evidence
rules: page answer, matching crop hash, no conflict). Otherwise the drag is refused before touch.
A puzzle-outline frame is not judged here (its own gates stay).

Known marks (marks.py): the GO tag and the red-spike END mark of a 始終盾 move every turn, so no per-pixel answer
can exist. A cell under such a mark needs no answer, but ONLY when the plan starts on the GO cell and ends on the
END cell and (if the plan carries its board) the plan's letters at those cells equal the colours seen under the
marks. The Pandora skull (user-verified harmless) is accepted the same way on a cell whose plan letter equals the
colour seen. Anything else unknown still needs a user answer.

Work order 50: a black-and-white rune (state monochrome) shows its symbol, so a user answer that names the type covers it like
any other. A question-mark rune (state hidden) has the type unknown; an answer without a colour never covers it: the drag is refused.

Work order 44: a rune under the grey no-entry sign (state no_solvable) is accepted when the plan log shows the colour as
blocked (NO_SOLVABLE= for every batch, or FIRST_WAVE_NO=) AND the first-batch cells it clears, read from
BOARD_AFTER_ROW and FIRST_WAVE_CLEARED, hold none of that colour. A rune under the lock glow (state locked) is accepted
when the plan log reports AVOID_CLEAR_RESULT (the predicted count of locked runes cleared, which the commander reads).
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


def plan_letters(text):
    """{(x, y): letter} from the BOARD_ROW lines of a plan log, or {} when the plan carries no board."""
    names = {'Water': 'w', 'Fire': 'f', 'Wood': 'g', 'Light': 'l', 'Dark': 'd', 'Heart': 'h'}
    rows = {}
    for m in re.finditer(r'^\[TOS\] BOARD_ROW([0-4])=(.*)$', text or '', re.M):
        cells = [names.get(c.strip().rstrip('!^%+').split(':')[0]) for c in m[2].split(',')]
        if len(cells) == 6 and all(cells):
            rows[int(m[1])] = cells
    if len(rows) != 5:
        return {}
    return {(x, y): rows[y][x] for y in range(5) for x in range(6)}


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


def inspect(frame, timeout=10, detail=False):
    """Return None for 30 plain runes or a puzzle frame, else the list of (x, y, label) special cells.
    With detail=True a puzzle-outline frame returns the string 'puzzle' (work order 56: the STATUS line must not call it ordinary)."""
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
    if detail and re.search(r'^\[TOS\] ABORT=puzzle_outline', text, re.M):
        return 'puzzle'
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

    def __init__(self, reference_path, review=None, inspector=inspect, route=None, plan_text=''):
        self.path = Path(reference_path) if reference_path is not None else None
        self.review, self.inspector = review, inspector
        self.route = [tuple(p) for p in route] if route else None   # the plan's cells, start first
        self.plan_text = plan_text or ''
        self.letters = plan_letters(plan_text)
        self.rules = None
        self.covered = set()   # crop PNG hashes already covered by a user answer
        self.reference = None
        self._flagged = []
        self.notes = []        # one line per enhanced rune that was accepted as its base colour (the caller logs them)
        self.enhanced_data = None   # directory of the cell classifier; None = the default one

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

    def known_marks(self, frame, cells):
        """Drop the cells explained by a GO tag or a Pandora skull; raise Refused if the plan does not fit them."""
        import marks
        found = marks.analyse(frame)
        self._flagged = cells
        flagged = {(x, y) for x, y, _ in cells}
        known = set()
        if found.go:
            if not self.route:
                raise Refused('A GO mark is on the board but no plan route was given. No touch.')
            if found.end is None:
                raise Refused(f'GO mark at {found.go} but no END mark was recognised. No touch.')
            if self.route[0] != found.go or self.route[-1] != found.end:
                raise Refused(f'The plan runs {self.route[0]} to {self.route[-1]}; the GO mark is at {found.go} and the '
                              f'END mark at {found.end}. No touch.')
            for cell, tag in ((found.go, True), (found.end, False)):
                self._colour_agrees(frame, cell, tag=tag)
            known |= {found.go, found.end}
        for cell in flagged & found.skulls:
            self._colour_agrees(frame, cell, skull=True)
            known.add(cell)
        known |= self._enhanced(frame, flagged)
        known |= self._rune_states(frame, found, flagged)   # only cells the reader refused need explaining (a frame the reader accepts is unchanged)
        return [c for c in cells if (c[0], c[1]) not in known]

    def _enhanced(self, frame, flagged):
        """Work order 48: a cell that one frame reads as the electric candidate Water^ is an enhanced rune when the
        classifier calls it enhanced and its mean colour sits on one enhanced signature (enhanced.resolve). It plays as
        that base colour; no per-cell user answer. A different colour in the plan is refused, an uncertain colour stays
        unknown (the user is asked as before)."""
        sys.path.insert(0, str(PHONE/'tools'))
        import enhanced   # lazy: the portable archive reader copies only some modules
        labels = {(x, y): label for x, y, label in self._flagged}
        candidates = [c for c in sorted(flagged) if labels.get(c) == 'Water^']
        if not candidates:
            return set()
        import cv2
        native = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST) if frame.shape == (1170, 540, 3) else frame
        accepted = enhanced.resolve(upscale(frame), candidates, self.enhanced_data, colour=native)
        for cell, note in accepted.items():
            planned = self.letters.get(cell)
            if planned is not None and planned != note['letter']:
                raise Refused(f'The plan has {planned} at {cell} but the enhanced rune there is {note["name"]}. No touch.')
            line = enhanced.describe(cell, note)
            if line not in self.notes:
                self.notes.append(line)
        return set(accepted)

    def _rune_states(self, frame, found, flagged):
        """Work order 44: cells under a no-entry sign (state no_solvable) or a lock glow (state locked) need no per-pixel
        answer when the plan obeys the rule of the state. The plan text is the proof, not the caller's word."""
        known = set()
        if found.noentry and flagged & set(found.noentry):
            colours = sorted(set(found.noentry.values()))
            text = self.plan_text or ''
            marker = re.search(r'^\[TOS\] (?:NO_SOLVABLE|FIRST_WAVE_NO)=(\S+)', text, re.M)
            named = marker[1].split(',') if marker else []
            if any(c not in named for c in colours):
                raise Refused(f'A no-entry sign blocks {",".join(colours)}: the plan must carry NO_SOLVABLE= or FIRST_WAVE_NO= for it. No touch.')
            after = {}
            for m in re.finditer(r'^\[TOS\] BOARD_AFTER_ROW([0-4])=(.*)$', text, re.M):
                for x, v in enumerate(m[2].split(',')):
                    after[(x, int(m[1]))] = v.strip().rstrip('!^%+&$*#~')
            first = re.search(r'^\[TOS\] FIRST_WAVE_CLEARED=(.*)$', text, re.M)
            if len(after) != 30 or first is None:
                raise Refused('The plan log lacks BOARD_AFTER_ROW or FIRST_WAVE_CLEARED, so a blocked rune in the first batch cannot be excluded. No touch.')
            for p in first[1].split():
                x, y = map(int, p.split(','))
                if after[(x, y)] in colours:
                    raise Refused(f'The plan clears a blocked {after[(x, y)]} rune in the first batch at {x},{y}. No touch.')
            for cell in set(found.noentry) & flagged:
                self._colour_agrees(frame, cell)
                known.add(cell)
        if found.locked and flagged & set(found.locked):
            if not re.search(r'^\[TOS\] AVOID_CLEAR_RESULT=\S+ locked_cleared=\d+ ', self.plan_text or '', re.M):
                raise Refused('Locked runes are on the board: the plan must avoid clearing them (--avoid-clear) and report the count '
                              '(AVOID_CLEAR_RESULT). No touch.')
            for cell in set(found.locked) & flagged:
                self._colour_agrees(frame, cell, glow=True)
                known.add(cell)
        return known

    def _colour_agrees(self, frame, cell, tag=False, skull=False, glow=False):
        import marks
        seen = marks.base_colour(frame, *cell, skull=skull or cell in marks.analyse(frame).skulls, tag=tag, glow=glow)
        if seen is None:
            raise Refused(f'The colour under the mark at {cell} is not readable. No touch.')
        planned = self.letters.get(cell)
        if planned is not None and planned != marks.LETTERS[seen]:
            raise Refused(f'The plan has {planned} at {cell} but the rune under the mark is {seen}. No touch.')

    def preflight(self):
        self.reference = self._read_reference()
        cells = self.inspector(self.reference)
        if cells:
            cells = self.known_marks(self.reference, cells)
        if cells:
            self._require(upscale(self.reference), cells)
        elif self.route is not None:
            self.known_marks(self.reference, [])   # a GO frame without flagged cells still checks start and end

    def veto(self, live):
        """Inside the capture-age window: one reader run; a heavy answer lookup only if the live frame differs."""
        cells = self.inspector(live)
        if cells:
            cells = self.known_marks(live, cells)
        elif self.route is not None:
            self.known_marks(live, [])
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
