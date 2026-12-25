"""The mark guard (work order 148, issue #125): a PROVISIONAL answer `normal` or `enhanced` counts only for a picture that shows a clean rune.

Why: a provisional answer `normal` says "nothing special is on this rune". Rule b of turn.ordinary (board_answers) and the store-wide cover (known_states.KnownStates.covered)
then accept the cell, and no reader looks at it again. A mark that no reader knows (a weathered rune: a white burst across the centre; a no-entry sign on Light; a burning glow)
was opened that way: the policy tests the COLOUR of the crop, not a mark. This module is the second witness. It reads pixels only. It never reads who wrote the record.

The rule (verdict): the picture of the cell saved with the question (the 180x180 crop of the item) must look like a CLEAN rune of the answered colour and state that the USER
has confirmed (known_states.KnownStates.clean_exemplars: the user's own answers with that colour, exactly that state and the normal handling). "Looks like" has two limits, both
after the best shift of up to 2 pixels (turn.cell_difference):
  - the strong-pixel limits of rule a of turn.ordinary, unchanged (turn.within_limits: at most 45 pixels that differ by more than 80, no patch over 40, no line over 14; the bottom
    row of the board has the band rule of turn.within_band);
  - at most MAX_FAINT pixels that differ by more than FAINT. This sees a wide mark that is too faint for the strong limits (recorded: a grid overlay has 40 strong pixels and 1,874
    faint ones against the user's clean runes).
One clean rune inside both limits is enough. The marks that a reader of the tools knows AND that have a pixel mask in rule a are taken out before the comparison (explained):
  - the burst of a GO tag and the sparks of an END mark on the 8 neighbours (turn.spill_masks);
  - yellow position brackets on the cell, and their glow on the 8 neighbours (turn.soft_masks).
They are read from the frame saved with the question, by a pure picture reader (marks.analyse). A cell that itself lies under a GO tag, an END mark, a Pandora skull, a no-entry
sign or a lock glow is refused with that name: those marks have their own checks, and a provisional answer says nothing about them.
NOT taken out, so such a cell is refused (the stricter option; the report of work order 148 has the counts): the team badge (rule d of turn.ordinary decides a badge cell without
any answer), a skull on a badge cell, a glass shield, ice, a sticky glow, and every mark that no reader knows.

No answer of the guard is a refusal: no clean rune of that colour and state, a crop or a frame that cannot be read, a reader error, any exception.
A refused record counts NOWHERE (board_answers.recent drops it for rule b; KnownStates drops it for the cover, the kinds and the lookups). A user answer is never judged here.

Limits with the nearest recorded values (work order 148, replay of 2026-12-25; the report has the tables). Plain side: 5,490 cells of 183 recorded boards that were played, with
the explained marks taken out, and the 59 clean runes of the user each against the others. Marked side: the cells that the PC asked about on 99 recorded frames.
  limit                      a plain rune that opens has at most    the nearest marked cell that is refused
  strong pixels 45 (rule a)  24                                     40 (a grid overlay on a Heart: inside this limit), then 163 (a dim board), 622 (weathered Water)
  patch 40 (rule a)          10                                     15 (the grid overlay: inside this limit), then 71 (the dim board), 620 (weathered Water)
  line 14 (rule a)           7                                      14 (the dim board: at the limit), then 24 (the grid overlay), 28 (weathered Water)
  faint pixels MAX_FAINT 400 103                                    1,179 (weathered Water), then 1,769 (the dim board), 1,874 (the grid overlay)
The three limits of rule a are not new and each one alone has a recorded marked cell inside it; every recorded marked cell is outside at least two limits, and the faint limit
is the one with room on both sides. A mark with fewer than 400 faint pixels and inside the limits of rule a (a patch of 6 x 6 pixels, a thin line of 14) passes the guard. So
a provisional answer can stand in for what rule a has besides its pixel limits (the reader that flags no cell, the edge-line test); it never stands in for the pixel limits.
"""
from pathlib import Path
import sys

import cv2
import numpy as np

STATES = ('normal', 'enhanced')   # the answered states that this guard judges: a rune that plays as its colour, with nothing else on it
FAINT = 40                        # a pixel that differs by more than this (max over the channels, after the best shift) is a faint difference
MAX_FAINT = 400                   # more faint differences than this (of 8,100; the bottom band and the explained marks are left out) is no clean rune
NAME = 'mark guard'
UNDER = (('go', 'a GO tag'), ('end', 'an END mark'), ('skulls', 'a Pandora skull'), ('noentry', 'a no-entry sign'), ('locked', 'a lock glow'))

_FRAMES = {}   # (frame path, time, size) -> the marks of the frame (pure picture readers)


def _tools():
    """turn.py and marks.py (the skill scripts): the pixel rule of rule a and the picture readers. Imported late: they are heavy, and most processes never judge a record."""
    scripts = Path(__file__).resolve().parents[2] / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts'
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import marks
    import turn
    return turn, marks


def state_of(record):
    """'normal' or 'enhanced' when RECORD (base, states, ...) says that the rune is plain or enhanced and nothing else; None for every other answer (not judged here)."""
    import review_queue as q
    try:
        names = set(q.canonical_states(list(record.get('states') or ())))
    except (TypeError, AttributeError):
        return None
    if not names <= set(STATES):
        return None
    return 'enhanced' if 'enhanced' in names else 'normal'


def numbers(cell, example, bottom=False, mask=None):
    """((strong pixels, largest patch, longest line), faint pixels, inside the limits) of the 90x90 CELL against the clean EXAMPLE. MASK: the explained pixels (turn.resolve_mask)."""
    turn, _ = _tools()
    strong = turn.cell_strong_stats(cell, example, bottom, mask)
    faint = turn.cell_difference(cell, example) > FAINT
    if bottom:
        faint[turn.CELL_BOTTOM_BAND:] = False
    own = turn.resolve_mask(mask, cell, example)
    if own is not None:
        faint[own] = False
    count = int(faint.sum())
    inside = turn.within_limits(strong) and (not bottom or turn.within_band(cell, example, mask)) and count <= MAX_FAINT
    return strong, count, bool(inside)


def judge(cell, colour, state, clean, bottom=False, mask=None):
    """(True, '') when the 90x90 BGR CELL looks like one of the CLEAN runes ([(colour name, BGR crop 180x180 or 90x90)]) of COLOUR; else (False, reason). The reason has the numbers
    of the nearest clean rune. MASK: the pixels of the explained marks (a boolean 90x90 array, or a function of (cell, example)); BOTTOM: the cell is in the bottom row."""
    turn, _ = _tools()
    if cell is None or getattr(cell, 'shape', None) != (90, 90, 3) or cell.dtype != np.uint8:
        return False, f'{NAME}: the picture of the cell cannot be read'
    mine = []
    for base, crop in clean or ():
        if str(base).lower() != str(colour).lower() or crop is None:
            continue
        if crop.shape == (180, 180, 3):
            crop = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)   # as board_answers.match reduces a saved crop
        if crop.shape == (90, 90, 3) and crop.dtype == np.uint8:
            mine.append(crop)
    if not mine:
        return False, f'{NAME}: the user has confirmed no clean {state} {colour} rune, so there is nothing to compare the picture with'
    best = None
    for example in mine:
        strong, faint, inside = numbers(cell, example, bottom, mask)
        if inside:
            return True, ''
        key = (strong[1], strong[0], faint)
        if best is None or key < best[0]:
            best = key, strong, faint
    _, (count, patch, line), faint = best
    return False, (f'{NAME}: the picture is not a clean {state} {colour} rune: against the nearest of {len(mine)} clean runes that the user confirmed it has {count} strong '
                   f'pixels, a patch of {patch}, {line} in one line and {faint} faint pixels (limits {turn.CELL_MAX_STRONG}, {turn.CELL_MAX_BLOB}, {turn.CELL_MAX_LINE}, {MAX_FAINT}); '
                   f'a mark that no reader explains can be on it')


def frame_marks(path):
    """The marks of the frame at PATH as marks.analyse reads them (GO, END, skulls, no-entry signs, lock glows, position brackets), kept per (path, time, size). A pure picture
    reader: it reads no answer store (the guard runs inside the readers of the answers). Raises OSError / ValueError when the frame cannot be read."""
    _, marks = _tools()
    stat = Path(path).stat()
    key = str(path), stat.st_mtime_ns, stat.st_size
    if key not in _FRAMES:
        image = cv2.imread(str(path))
        if image is None or image.shape not in ((1170, 540, 3), (2340, 1080, 3)):
            raise ValueError(f'{Path(path).name} is not a board frame')
        half = cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA) if image.shape[0] == 2340 else image
        _FRAMES[key] = marks.analyse(half)
    return _FRAMES[key]


def explained(found, col, row):
    """(mask, '') for the cell COL, ROW of a frame with the marks FOUND (frame_marks): the pixels of the explained marks, or None when no such mark touches the cell.
    (None, reason) when the cell itself lies under a mark that has its own check."""
    turn, _ = _tools()
    cell = (col, row)
    for name, words in UNDER:
        value = getattr(found, name)
        if value and (tuple(value) == cell if name in ('go', 'end') else cell in {tuple(c) for c in value}):
            return None, f'{NAME}: the cell is under {words}; that mark has its own check, and a provisional answer says nothing about it'
    soft = {tuple(c): 'position' for c in found.position or ()}
    spill = {tuple(found.go): 'go', tuple(found.end): 'end'} if found.go and found.end else {}
    return turn.both_masks(turn.soft_masks(soft).get(cell), turn.spill_masks(spill).get(cell)), ''


def verdict(review, record, clean_of):
    """(True, '') when the provisional RECORD of the review folder REVIEW may count: the crop of its item passes `judge` against the clean runes CLEAN_OF(state) of its colour.
    (False, reason) otherwise, and for everything that cannot be compared. A record with another state than normal or enhanced is not judged: (True, ''); a record whose states
    cannot be read is refused."""
    states = record.get('states') if isinstance(record, dict) else None
    if not isinstance(states, (list, tuple)) or any(not isinstance(name, str) for name in states):
        return False, f'{NAME}: the record has no readable state'   # not "another state": a record that cannot be read never counts
    state = state_of(record)
    if state is None:
        return True, ''
    try:
        import review_queue as q
        review = Path(review)
        meta = q.item(review, record['key'])
        col, row = meta['col'], meta['row']
        if meta['kind'] != 'cells' or not (0 <= col < 6 and 0 <= row < 5):
            return False, f'{NAME}: the item is not a cell of the board'
        crop = cv2.imread(str(review / 'items' / record['key'] / 'crop.png'))
        if crop is None or crop.shape != (180, 180, 3):
            return False, f'{NAME}: the picture of the cell cannot be read'
        mask, why = explained(frame_marks(meta['files']['pre']), col, row)
        if why:
            return False, why
        return judge(cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA), record['base'], state, clean_of(state), bottom=row == 4, mask=mask)
    except Exception as error:   # the guard cannot compare: refused (it never fails open)
        return False, f'{NAME}: the picture cannot be compared ({type(error).__name__}: {str(error)[:120]})'


class Clean:
    """The clean runes of the user for one review folder, read once and only when a record must be judged: CLEAN(state) -> [(colour, crop)]. It reads the user's answers through
    known_states.KnownStates WITHOUT any provisional answer (a provisional answer is never an example)."""

    def __init__(self, review):
        self.review, self.rules = review, None

    def __call__(self, state):
        if self.rules is None:
            import known_states
            self.rules = known_states.user_only(self.review)
        return self.rules.clean_exemplars(state)


def line(record, why, cell=None):
    """The one line that says that a provisional record was refused (stderr, the notes of the gate)."""
    where = f' for cell {cell[0]},{cell[1]}' if cell else ''
    states = ';'.join(record.get('states') or ())
    return (f'PROVISIONAL answer {str(record.get("key"))[:12]} ({record.get("base")}:{states} by {record.get("who")}){where} REFUSED: {why}. '
            f'It counts nowhere; the cell is asked as an unknown rune')
