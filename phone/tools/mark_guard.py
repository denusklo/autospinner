"""The mark guard (work order 148, issue #125): a PROVISIONAL answer `normal` or `enhanced` counts only for a picture that shows a clean rune.

Why: a provisional answer `normal` says "nothing special is on this rune". Rule b of turn.ordinary (board_answers) and the store-wide cover (known_states.KnownStates.covered)
then accept the cell, and no reader looks at it again. A mark that no reader knows (a weathered rune: a white burst across the centre; a no-entry sign on Light; a burning glow)
was opened that way: the policy tests the COLOUR of the crop, not a mark. This module is the second witness. It reads pixels only. It never reads who wrote the record.

The decision behind round 2 (review 148, M1): a provisional answer never opens a cell that the cell check stops for a MARK when there is no answer. So the guard holds EVERY
mark test of rule a of turn.ordinary against the clean runes of the USER, and one test of its own. The tests of rule a, from the code (turn.tolerant_cell_match,
turn.edge_line_ok, turn.reader_flags), and where the guard has them:
  test of rule a                                                        round 1   now   in the guard
  strong pixels: at most 45 that differ by more than 80                 yes       yes   numbers (turn.within_limits)
  largest patch of strong pixels: at most 40                            yes       yes   numbers (turn.within_limits)
  longest line of strong pixels: at most 14                             yes       yes   numbers (turn.within_limits)
  bottom row: the band under the board, at most 140, 90 in one row      yes       yes   numbers (turn.within_band)
  edge line, strict form: at most 10 pixels over 8 in one edge line     no        yes   numbers (turn._edge_top, the same clean rune as the limits above)
  edge line, form for a shimmering board: at most 15 over 16, against   no        yes   judge (turn.edge_line_ok with shimmer, all clean runes of the colour)
    the NEAREST exemplar
  the reader (special_cells.inspect) does not flag the cell             no        yes   verdict (frame_flags: the frame of the question) and live (the live board)
  (not of rule a) faint pixels: at most 400 that differ by more than 40 yes       yes   numbers (MAX_FAINT, FAINT)
Rule a asks ONE of the two edge forms, by the number of inexact cells of the board, and none on a board that differs as a whole (21 cells or more). The guard asks both,
always: it cannot know the board that the answer will be used on.

The rule (verdict), in this order; every "no" is a refusal:
  1. The cell does not lie under a GO tag, an END mark, a Pandora skull, a no-entry sign or a lock glow (explained, by name: those marks have their own checks, and a
     provisional answer says nothing about them).
  2. The picture of the cell saved with the question (the 180x180 crop of the item, reduced to 90x90) looks like a CLEAN rune of the answered colour and state that the USER
     has confirmed (known_states.KnownStates.clean_exemplars: the user's own answers with that colour, exactly that state and the normal handling, without a conflict). "Looks
     like" (judge), after the best shift of up to 2 pixels (turn.cell_difference): ONE clean rune is inside the strong limits, the bottom band, the faint limit and the strict
     edge line at once; and the edge line of the shimmer form holds against the nearest clean rune.
  3. The reader of rule a does not flag the cell on the frame of the question, and that frame shows no puzzle outline (frame_flags: a node run, asked last and only for a
     picture that passed the pixels). The reader is asked as rule a asks it (the board alone, turn.embed_board). The stricter option: the exemptions that rule a has for a
     flag (the `$` of END sparks, the `+` of ice) are not taken over: a flagged cell is refused.
The marks that a reader of the tools knows AND that have a pixel mask in rule a are taken out before the comparison (explained):
  - the burst of a GO tag and the sparks of an END mark on the 8 neighbours (turn.spill_masks);
  - yellow position brackets on the cell, and their glow on the 8 neighbours (turn.soft_masks).
They are read from the frame saved with the question, by a pure picture reader (marks.analyse).
NOT taken out, so such a cell is refused (the stricter option; the reports of work order 148 have the counts): the team badge (rule d of turn.ordinary decides a badge cell
without any answer), a skull on a badge cell, a glass shield, ice, a sticky glow, and every mark that no reader knows.

The live part (live, round 2). The verdict is about the picture of the QUESTION. Rule b ties a saved answer to the live cell with the strong limits alone
(turn.answer_pixels), so a faint mark or an outline that came after the question would be opened by a verdict about another picture. For a provisional answer
board_answers.match asks `live`: the live cell must show the cell of the frame of the question (question_cell: in the form of the live board, not the crop) inside the strong
limits, the bottom band, the faint limit and the strict edge line, with no mask; and the reader of rule a must not flag the cell on the live board (turn.ordinary gives its
flags; a caller that does not ask the reader gets no provisional answer). An answer of the user is not touched by any of this.

No answer of the guard is a refusal: no clean rune of that colour and state, a crop or a frame that cannot be read, a reader that gives no usable answer, any exception.
A refused record is never an ANSWER (board_answers.recent, KnownStates: no rule b, no cover, no kind, no lookup). It stays a WITNESS (round 2, review 148 M2; the decision of
the commander as for order 145: a stop never removes a witness): in board_answers.recent it stays in the group of its cell, and a cell with a refused record takes no
provisional answer at all; in KnownStates the clash rule reads the tables as master had them (each provisional record is kept or dropped exactly as on master), pixels with a
refused record are covered by no provisional answer, and the handling of a refused record still votes in kind_handling. So what opens with the guard is a part of what
opens without it (test_mark_guard_subset.py; the report has the proof on 120 made stores). A user answer is never judged here.

Limits with the nearest recorded values (work order 148 round 2, replay of 2026-12-25 with the user's 55 clean pictures; the report has the tables and the rows). Plain
side: 5,670 cells of 189 recorded boards that were played, with the explained marks taken out (the guard opens 1,932 of them). Marked side: the 208 cells that the PC asked
about on 99 recorded frames, and the 46 cells of 10 recorded frames with a puzzle outline; for each cell the LEAST value over the clean runes of its colour.
  limit                         a plain rune that opens has at most   the nearest cells that are refused
  strong pixels 45 (rule a)     7                                     43 (a grid overlay on a Heart: inside), 95 (a puzzle outline), 162 (a dim board), 623 (weathered Water)
  patch 40 (rule a)             7                                     16 (the grid overlay: inside), 27 (a puzzle outline: inside), 69 (the dim board), 623 (weathered Water)
  line 14 (rule a)              7                                     14 (the dim board: at the limit), 23 (the grid overlay), 29 (weathered Water), 43 (a puzzle outline)
  faint pixels MAX_FAINT 400    34                                    275 (a puzzle outline: inside), 1,055 (an enhanced Wood), 1,168 (weathered Water), 1,737 (the dim board)
  edge line 10 (rule a, strict) 10 (at the limit)                     14, 23, 29, 29 (four PLAIN asked runes: the cost), 27 (weathered Water), 80 (the nearest puzzle outline)
No limit separates alone: each of the first four has a recorded marked cell inside it or at it, and 33 marked cells (a mark in the middle of the rune) are inside the edge
limit. Every recorded marked cell is outside at least two limits. Of the 46 recorded outline cells and the 199 asked cells that are not plain, none opens.

What the guard does NOT see (the floor, measured in round 2 on 12 plain recorded cells that open; opens of tries): a mark inside every limit at once. A white line of 14
pixels (36 of 36; 16 pixels: 10 of 36), a white hairline 40 long across the rune (12 of 12; 60 long: 2 of 12), a streak 3 wide and 60 long that is brighter by 60 (12 of
12), a dot of radius 3 (29 pixels: 36 of 36; radius 4: 8 of 36), a patch of 20 x 20 that is darker by 60 (12 of 12; 30 x 30: 0 of 12), a white digit with a stroke of one
pixel (36 of 36), a dotted outline of contrast 10 (11 of 12; contrast 12: 1 of 12; 14 and more: 0), a solid line round the cell of contrast 8 (8 of 12; 10 and more: 0).
Seen: a tint of the whole cell by 20 levels (0 of 12; by 8: 5 of 12), a white veil of 20 %, a bright corner. The crop of a review item is cut from the doubled frame, so a
dotted outline is seen a little later there: contrast 12 opens 9 of 12, 14 opens 5 of 12, 16 and more none. Beside GO and END the sparks rule of rule a (turn.spill_masks,
SPILL_MAX 450) takes a blob in the half that faces the mark for sparks: on 12 pairs of the three fixture boards a white disc of radius 4 opens 12 of 12, of radius 8 or 12
6 of 12, a green one 3 of 12, a red one of radius 12 none.

The cost (the owner is asked more often): the board behind a rune has two tones and the bottom row has its band, so a plain rune passes the strict edge line only against a
clean rune of the user from a cell of the same tone and the same look. Of the 5,670 plain cells the guard opens 34 % (round 1: 69 %; 1,951 cells fail the strict edge line
alone, 24 the shimmer form alone, the reader flags none of the cells whose pixels pass). Of the 9 plain asked cells that round 1 opened, 5 open. Each rune that the user
answers is the clean example for the next rune of that colour, tone and look.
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
_FLAGS = {}    # (frame path, time, size, outline scope) -> the cells that the reader of rule a flags on the frame
_LAST = []     # [key, picture] of the frame that was read last (the marks and the flags of one frame need one decode)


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
    """((strong pixels, largest patch, longest line), faint pixels, edge line, inside the limits) of the 90x90 CELL against the clean EXAMPLE. MASK: the explained pixels
    (turn.resolve_mask). EDGE LINE: the most pixels of one edge row or column (turn.EDGE_LINES) that differ by more than turn.CELL_WEAK: the number of the edge-line test of
    rule a in its strict form. INSIDE: every pixel limit holds against THIS example (the strong limits, the bottom band, the faint limit, the strict edge line)."""
    turn, _ = _tools()
    strong = turn.cell_strong_stats(cell, example, bottom, mask)
    diff = turn.cell_difference(cell, example)
    faint = diff > FAINT
    if bottom:
        faint[turn.CELL_BOTTOM_BAND:] = False
    own = turn.resolve_mask(mask, cell, example)
    if own is not None:
        faint[own] = False
    count = int(faint.sum())
    edge = turn._edge_top(diff, turn.CELL_WEAK, bottom, own)
    inside = (turn.within_limits(strong) and (not bottom or turn.within_band(cell, example, mask)) and count <= MAX_FAINT
              and edge <= turn.CELL_EDGE_LINE)
    return strong, count, edge, bool(inside)


def judge(cell, colour, state, clean, bottom=False, mask=None):
    """(True, '') when the 90x90 BGR CELL looks like one of the CLEAN runes ([(colour name, BGR crop 180x180 or 90x90)]) of COLOUR; else (False, reason). The reason has the numbers
    of the nearest clean rune. MASK: the pixels of the explained marks (a boolean 90x90 array, or a function of (cell, example)); BOTTOM: the cell is in the bottom row.
    Every pixel test of rule a is held (round 2): ONE clean rune must be inside the strong limits, the bottom band, the faint limit and the strict edge line at once; then the
    edge-line test for a shimmering board (turn.edge_line_ok with shimmer: the NEAREST clean rune) must pass too. Rule a asks one of the two edge forms, by the state of the
    board, and none on a board that differs as a whole; the guard asks both, always."""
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
    best, found = None, False
    for example in mine:
        strong, faint, edge, inside = numbers(cell, example, bottom, mask)
        if inside:
            found = True
            break
        key = (not (turn.within_limits(strong) and faint <= MAX_FAINT), strong[1], strong[0], faint, edge)
        if best is None or key < best[0]:
            best = key, strong, faint, edge
    if not found:
        _, (count, patch, line), faint, edge = best
        return False, (f'{NAME}: the picture is not a clean {state} {colour} rune: against the nearest of {len(mine)} clean runes that the user confirmed it has {count} strong '
                       f'pixels, a patch of {patch}, {line} in one line, {faint} faint pixels and {edge} weak pixels in one edge line (limits {turn.CELL_MAX_STRONG}, '
                       f'{turn.CELL_MAX_BLOB}, {turn.CELL_MAX_LINE}, {MAX_FAINT}, {turn.CELL_EDGE_LINE}); a mark that no reader explains can be on it')
    if not turn.edge_line_ok(cell, NAME, [(NAME, example) for example in mine], bottom=bottom, shimmer=True, mask=mask):
        return False, (f'{NAME}: the picture is not a clean {state} {colour} rune: an edge line stands out against the nearest of {len(mine)} clean runes that the user confirmed '
                       f'(the edge-line test of rule a for a shimmering board: more than {turn.CELL_EDGE_STRONG_LINE} pixels over {turn.CELL_EDGE_STRONG} in one edge line); '
                       f'an outline that no reader explains can be on it')
    return True, ''


def question_cell(path, col, row):
    """The 90x90 cell COL, ROW of the frame at PATH (the frame saved with a question) in the form of the LIVE board: turn.tiles of the 540x1170 picture (a full-size frame is
    halved as turn.py halves a capture). The crop of a review item is cut from the DOUBLED frame (rune_data.frame); reduced to 90 pixels again it differs from the cell of the
    capture by up to 12 weak pixels in one edge line with no change on the board at all, so the live part of the guard (live) compares with this picture, not with the crop.
    Raises OSError / ValueError when the frame cannot be read."""
    turn, _ = _tools()
    if not (0 <= col < 6 and 0 <= row < 5):
        raise ValueError('not a cell of the board')
    return turn.tiles(turn.drag.board(_half(path)[1]))[6 * row + col].copy()


def live(cell, question, bottom=False, flagged=None):
    """(True, '') when a PROVISIONAL answer may open the LIVE 90x90 cell: the cell shows the picture of the QUESTION (question_cell: the same cell of the frame that the answer
    was given for) inside every pixel limit of the guard (the strong limits, the bottom band, the faint limit, the strict edge line), and the reader of rule a does not flag
    the cell on the live board. Rule b ties a saved answer to the live cell with the strong limits alone (turn.answer_pixels); for a provisional answer that is not enough: a
    faint mark or an outline that came after the question would be opened by a verdict about another picture. No mask: a live cell with moving sparks is no proof.
    FLAGGED: a function without arguments that says if the reader flags this cell on the live board (the caller has the reader and its exemptions). None = the caller did
    not ask the reader: refused. Everything that cannot be compared is a refusal."""
    turn, _ = _tools()
    for picture in (cell, question):
        if picture is None or getattr(picture, 'shape', None) != (90, 90, 3) or picture.dtype != np.uint8:
            return False, f'{NAME}: the live cell cannot be compared with the picture of the question'
    (count, patch, line), faint, edge, inside = numbers(cell, question, bottom)
    if not inside:
        return False, (f'{NAME}: the live cell is not the picture that the provisional answer was given for: {count} strong pixels, a patch of {patch}, {line} in one line, '
                       f'{faint} faint pixels and {edge} weak pixels in one edge line (limits {turn.CELL_MAX_STRONG}, {turn.CELL_MAX_BLOB}, {turn.CELL_MAX_LINE}, {MAX_FAINT}, '
                       f'{turn.CELL_EDGE_LINE}); a mark can have come after the question')
    if flagged is None:
        return False, f'{NAME}: the reader was not asked about the live cell; a provisional answer never stands in for the reader'
    if flagged():
        return False, f'{NAME}: the reader flags the cell on the live board; a provisional answer never stands in for the reader'
    return True, ''


def _half(path):
    """((path, time, size), the 540x1170 picture) of the frame at PATH. Raises OSError / ValueError when it cannot be read or is no board frame."""
    stat = Path(path).stat()
    key = str(path), stat.st_mtime_ns, stat.st_size
    if _LAST and _LAST[0] == key:
        return key, _LAST[1]
    image = cv2.imread(str(path))
    if image is None or image.shape not in ((1170, 540, 3), (2340, 1080, 3)):
        raise ValueError(f'{Path(path).name} is not a board frame')
    half = cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA) if image.shape[0] == 2340 else image
    _LAST[:] = [key, half]
    return key, half


def frame_marks(path):
    """The marks of the frame at PATH as marks.analyse reads them (GO, END, skulls, no-entry signs, lock glows, position brackets), kept per (path, time, size). A pure picture
    reader: it reads no answer store (the guard runs inside the readers of the answers). Raises OSError / ValueError when the frame cannot be read."""
    _, marks = _tools()
    key = _half(path)[0]
    if key not in _FRAMES:
        _FRAMES[key] = marks.analyse(_half(path)[1])
    return _FRAMES[key]


def frame_flags(path):
    """{(col, row): label} of the cells that autospin's one-frame reader flags on the board of the frame at PATH (special_cells.inspect, the reader of rule a, asked as rule a
    asks it: the board alone, turn.embed_board), or the word 'puzzle' for a frame with a puzzle outline. Kept per (path, time, size, the outline scope). The reader is a node
    run that reads pixels only. Raises special_cells.Refused when the reader gives no usable answer, OSError / ValueError when the frame cannot be read."""
    turn, _ = _tools()
    import special_cells
    key = _half(path)[0] + (special_cells.OUTLINE_IGNORED is not None,)
    if key not in _FLAGS:
        found = special_cells.inspect(turn.embed_board(turn.drag.board(_half(path)[1])), detail=True)
        _FLAGS[key] = found if found == 'puzzle' else {(x, y): label for x, y, label in found or ()}
    return _FLAGS[key]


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
        fine, why = judge(cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA), record['base'], state, clean_of(state), bottom=row == 4, mask=mask)
        if not fine:
            return False, why
        # Round 2: the reader of rule a is a witness too; a provisional answer never stands in for it. It is asked last: a node run, only for a picture that passed the pixels.
        flags = frame_flags(meta['files']['pre'])
        if flags == 'puzzle':
            return False, f'{NAME}: the frame of the question shows a puzzle outline; a provisional answer says nothing about it'
        if (col, row) in flags:
            return False, (f'{NAME}: the reader flags the cell on the frame of the question ({flags[(col, row)]}); a provisional answer never stands in for the reader')
        return True, ''
    except Exception as error:   # the guard cannot compare: refused (it never fails open)
        return False, f'{NAME}: the picture cannot be compared ({type(error).__name__}: {str(error)[:120]})'


def counts(review, record, listed=()):
    """The word of the guard for the ASK FLOW (judge_store.decide; review 148, M3): (True, '') when the two readers of the gate can take the provisional RECORD as an answer
    as far as the guard goes; else (False, reason), so that the ask flow does not say "it counts" and the form stays with the user. Two parts:
      - verdict() says yes for RECORD;
      - verdict() says yes for every OTHER record of LISTED ([(item key, record)]: the provisional records that the policy lets count on this device, judge_store.listed)
        that is about THE SAME RUNE (judge_store.same_rune: the same cell on the same board; frames that cannot be compared count as the same) or has the same crop pixels
        (judge_store.same_input). This is the witness rule of the readers (a cell, or pixels, with a refused record take no provisional answer), seen from the store.
    What this function cannot know is the LIVE board (live): a mark that comes after the question, or a flag of the reader on the live board, still stops the cell at the
    turn. Every error is a refusal."""
    try:
        clean = Clean(review)
        fine, why = verdict(review, record, clean)
        if not fine:
            return False, why
        import judge_store
        for key, other in listed or ():
            if key == record['key']:
                continue
            if judge_store.same_rune(review, record['key'], key, unreadable=True) or judge_store.same_input(review, record['key'], key):
                fine, why = verdict(review, other, clean)
                if not fine:
                    return False, (f'{NAME}: another provisional answer about this rune (item {str(key)[:12]}) was refused, and a cell with a refused answer takes no '
                                   f'provisional answer at all: {why[len(NAME) + 2:] if why.startswith(NAME + ": ") else why}')
        return True, ''
    except Exception as error:   # the guard cannot run: the answer does not count
        return False, f'{NAME}: it cannot run ({type(error).__name__}: {str(error)[:120]})'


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
