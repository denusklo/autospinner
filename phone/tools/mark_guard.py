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
  edge line, strict form: at most 10 pixels over 8 in one edge line     no        yes*  numbers (turn._edge_top, the same clean rune as the limits above)
  edge line, form for a shimmering board: at most 15 over 16, against   no        yes*  judge (turn.edge_line_ok with shimmer, all clean runes of the colour)
    the NEAREST exemplar
  the reader (special_cells.inspect) does not flag the cell             no        yes   verdict (frame_flags: the frame of the question) and live (the live board)
  (not of rule a) faint pixels: at most 400 that differ by more than 40 yes       yes   numbers (MAX_FAINT, FAINT)
(* work order 155: where the board of the answer is known, the edge form that rule a asks on THAT board; see the next paragraph.)
Rule a asks ONE of the two edge forms, by the number of inexact cells of the board, and none on a board that differs as a whole (21 cells or more).

The edge form of the board (work order 155, issue #135; review 148 round 2, R2-M1). Round 2 asked BOTH edge forms always. On most boards of a real phone the render differs
from the gallery of rule a in every cell, rule a asks no edge form there, and the guard refused a plain rune for a test that the cell check itself does not ask on that board.
Now the guard asks the edge form that rule a asks for THE BOARD OF THE ANSWER, where that board is known (the argument `edge` of judge, verdict and live), wherever it
compares a cell with a CLEAN rune (the comparison of the live cell with the question has the strict line on every board: see "The live part"):
  edge       the board                                              the edge tests of the guard                          who gives it
  'none'     differs as a whole (turn.ordinary: whole_board)        none                                                 rule b: turn.ordinary, from its own count
  'shimmer'  12 inexact cells or more (turn.CELL_SHIMMER_MIN)       the form for a shimmering board                      rule b: turn.ordinary
  'strict'   fewer than 12 inexact cells                            BOTH forms (the stricter option: rule a asks the     rule b: turn.ordinary
                                                                    strict form alone there)
  None       not known                                              BOTH forms, as in round 2                            the cover (KnownStates), the 10-minute window of
                                                                                                                         board_answers.recent, every other caller
Every other value is read as None. The strong limits, the bottom band, the faint limit, the reader as a witness, the live part and the witness rules do not depend on it.
The sentence of round 2, for each board: a provisional answer opens no cell that the mark tests of rule a stop on THAT board, with the clean runes of the user as the
gallery. (The first round of work order 155 did not keep it: see "The live cell itself".) What opens on a board that differs as a whole and did not open before is a rune
with a faint line along its edge (a rune on the other tone of the board; a faint outline): rule a itself takes such a cell there with no answer when its gallery has the look
of the rune (the floor of rule a, not a new hole). The ask flow (counts, for judge_store.decide) has no live board: it takes the edge form from the frame of the question
(board_form), on the strict side.

The rule (verdict), in this order; every "no" is a refusal:
  1. The cell does not lie under a GO tag, an END mark, a Pandora skull, a no-entry sign or a lock glow (explained, by name: those marks have their own checks, and a
     provisional answer says nothing about them).
  2. The picture of the cell saved with the question (the 180x180 crop of the item, reduced to 90x90) looks like a CLEAN rune of the answered colour and state that the USER
     has confirmed (known_states.KnownStates.clean_exemplars: the user's own answers with that colour, exactly that state and the normal handling, without a conflict). "Looks
     like" (judge), after the best shift of up to 2 pixels (turn.cell_difference): ONE clean rune is inside the strong limits, the bottom band, the faint limit and the strict
     edge line at once; and the edge line of the shimmer form holds against the nearest clean rune. (Work order 155: the two edge tests as the table above says for the
     state of the board of the answer; with no state both.)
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
flags; a caller that does not ask the reader gets no provisional answer).
The strict edge line holds here on EVERY board (work order 155 round 3; review 155 round 2, M1). The rounds 1 and 2 of that order asked the form of the board in this step
too. Then an answer for a plain rune hid a thin frame that came after it: on a board that differs as a whole 50 of 54 such cases opened. The two pictures show the same rune
on the same board, so the line is nearly free: of 527 recorded pairs of one board 15,651 of 15,660 plain cells hold it, and so does each cell of 1,712 of 1,736 pairs of a
full-size question picture and a capture. One recorded day is different: on 2026-12-08 the phone halved its picture with another filter (1 3 3 1, not the mean of 2 x 2), and 81 of
270 cells fail it against a full-size question picture. Then only a question about a half-size capture helps (judge.md, "The price of the strict line").
An answer of the USER is not judged by the guard: no clean rune, no reader. But his word stands for the picture that he saw. So the same comparison with the picture of the
question (same_picture, the first half of this part) holds for his answers too (work order 155 round 3; review 155 round 2, M2; the decision of the commander). Until then rule b
tied his answer to the live cell with the strong limits alone, and it hid a thin frame or a tint that came after it. The report has each recorded use of such an answer.

The live cell itself (work order 155 round 2; review 155, H1). Until then the guard compared the question with a clean rune, and the live cell with the question. Two kinds of
marks passed that way although rule a stops them: a thin outline (the crop of an item is softer than the capture: a line of one pixel keeps about 88 % of its contrast, a dot
77 %), and a mark that is brighter at the turn than at the question. Now the live cell, in the size in which rule a judges it, must hold every limit against the NEAREST clean
rune of the user (judge_cell; Clean.live has the clean runes in that size), with the edge form of its board and without the pixels that rule a leaves out for this cell (its
mask: GO and END sparks, brackets). The ask flow asks the same of the cell of the question (asked, in counts).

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

After work order 155 (replay of 2026-12-26; the tables and the rows are in its report): with the edge form of the board, of 11,310 cells of 377 recorded played boards (374
differ as a whole, 3 shimmer, none is strict) the guard opens 7,659 (67.7 %; with both forms always: 3,770, 33.3 %), and 7 of the 9 plain asked cells. Of the 199 asked
cells that are not plain and the 46 outline cells, none passes the strong limits, the band and the faint limit, so none opens on any board state. The numbers of the two
tables above are the numbers with both edge forms (a board with fewer than 12 inexact cells, and every place where the board is not known). The comparison of the live cell
itself (round 2) closes none of the 7,659 cells. Of 2,400 made outlines (contrast 8 to 150) on recorded boards rule a stops 1,439 with no answer; a provisional answer opened
239 of them before round 2 and opens 13 now, each one at the threshold of a test (contrast 78 to 80 on a board that differs as a whole, 9 to 22 on a shimmering board).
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
BOARDS = dict(none='it differs from the gallery of the cell check as a whole', shimmer='it shimmers')   # work order 155: the words for a board state in a reason

_FRAMES = {}   # (frame path, time, size) -> the marks of the frame (pure picture readers)
_FLAGS = {}    # (frame path, time, size, outline scope) -> the cells that the reader of rule a flags on the frame
_LAST = []     # [key, picture] of the frame that was read last (the marks and the flags of one frame need one decode)
_FORMS = {}    # (frame path, time, size, outline scope) -> the edge form of the frame for the ask flow (board_form)
_GALLERY = []  # the exemplars of the gallery of rule a (turn.atlas), read once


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


def edge_form(edge):
    """The edge form that the guard asks for a board state EDGE: 'none' or 'shimmer' as given (the words of turn.ordinary for a board that differs as a whole and for a
    shimmering board); everything else ('strict', None, a value that this module does not know) is 'both': the strict form AND the form for a shimmering board."""
    return edge if isinstance(edge, str) and edge in ('none', 'shimmer') else 'both'


def numbers(cell, example, bottom=False, mask=None, edge=None):
    """((strong pixels, largest patch, longest line), faint pixels, edge line, inside the limits) of the 90x90 CELL against the clean EXAMPLE. MASK: the explained pixels
    (turn.resolve_mask). EDGE LINE: the most pixels of one edge row or column (turn.EDGE_LINES) that differ by more than turn.CELL_WEAK: the number of the edge-line test of
    rule a in its strict form. INSIDE: every pixel limit holds against THIS example (the strong limits, the bottom band, the faint limit, the strict edge line).
    EDGE (work order 155): the board state (edge_form). Only for 'none' and 'shimmer' the strict edge line is not a part of INSIDE: rule a does not ask it on such a board."""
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
    line = turn._edge_top(diff, turn.CELL_WEAK, bottom, own)
    inside = (turn.within_limits(strong) and (not bottom or turn.within_band(cell, example, mask)) and count <= MAX_FAINT
              and (edge_form(edge) != 'both' or line <= turn.CELL_EDGE_LINE))
    return strong, count, line, bool(inside)


def weak_pixels(cell, example, bottom=False, mask=None):
    """How far the 90x90 CELL is from the clean EXAMPLE: the pixels that differ by more than turn.CELL_WEAK, without the bottom band and the explained marks. turn.edge_line_ok
    selects the NEAREST exemplar by the same count."""
    turn, _ = _tools()
    weak = turn.cell_difference(cell, example) > turn.CELL_WEAK
    if bottom:
        weak[turn.CELL_BOTTOM_BAND:] = False
    own = turn.resolve_mask(mask, cell, example)
    if own is not None:
        weak[own] = False
    return int(weak.sum())


def judge(cell, colour, state, clean, bottom=False, mask=None, edge=None, shown='the picture', which=''):
    """(True, '') when the 90x90 BGR CELL looks like one of the CLEAN runes ([(colour name, BGR crop 180x180 or 90x90)]) of COLOUR; else (False, reason). The reason has the numbers
    of the nearest clean rune. MASK: the pixels of the explained marks (a boolean 90x90 array, or a function of (cell, example)); BOTTOM: the cell is in the bottom row.
    Every pixel test of rule a is held (round 2): ONE clean rune must be inside the strong limits, the bottom band, the faint limit and the strict edge line at once; then the
    edge-line test for a shimmering board (turn.edge_line_ok with shimmer: the NEAREST clean rune) must pass too. Rule a asks one of the two edge forms, by the state of the
    board, and none on a board that differs as a whole.
    EDGE (work order 155): the state of the board of the answer, as turn.ordinary gives it (edge_form). 'none': no edge test (ONE clean rune inside the strong limits, the
    bottom band and the faint limit). 'shimmer': these, and the edge-line test for a shimmering board. Everything else, also None (the board is not known): both edge
    forms, as before work order 155.
    SHOWN, WHICH: the words for the picture and for the clean runes in a reason (judge_cell)."""
    turn, _ = _tools()
    form = edge_form(edge)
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
    which = which or f'the nearest of {len(mine)} clean runes that the user confirmed'
    best, found = None, False
    for example in mine:
        strong, faint, weak, inside = numbers(cell, example, bottom, mask, form)
        if inside:
            found = True
            break
        key = (not (turn.within_limits(strong) and faint <= MAX_FAINT), strong[1], strong[0], faint, weak)
        if best is None or key < best[0]:
            best = key, strong, faint, weak
    if not found:
        _, (count, patch, line), faint, weak = best
        asked = f'limits {turn.CELL_MAX_STRONG}, {turn.CELL_MAX_BLOB}, {turn.CELL_MAX_LINE}, {MAX_FAINT}, {turn.CELL_EDGE_LINE}' if form == 'both' else (
            f'limits {turn.CELL_MAX_STRONG}, {turn.CELL_MAX_BLOB}, {turn.CELL_MAX_LINE}, {MAX_FAINT}; the strict edge line is not asked on this board: {BOARDS[form]}')
        return False, (f'{NAME}: {shown} is not a clean {state} {colour} rune: against {which} it has {count} strong '
                       f'pixels, a patch of {patch}, {line} in one line, {faint} faint pixels and {weak} weak pixels in one edge line ({asked}); '
                       f'a mark that no reader explains can be on it')
    if form != 'none' and not turn.edge_line_ok(cell, NAME, [(NAME, example) for example in mine], bottom=bottom, shimmer=True, mask=mask):
        return False, (f'{NAME}: {shown} is not a clean {state} {colour} rune: an edge line stands out against {which} '
                       f'(the edge-line test of rule a for a shimmering board: more than {turn.CELL_EDGE_STRONG_LINE} pixels over {turn.CELL_EDGE_STRONG} in one edge line); '
                       f'an outline that no reader explains can be on it')
    return True, ''


def judge_cell(cell, colour, state, runes, bottom=False, mask=None, edge=None, shown='the cell'):
    """(True, '') when the 90x90 CELL of a BOARD looks like the NEAREST of the clean RUNES of COLOUR; else (False, reason). Work order 155 round 2 (review 155, H1), for the live
    cell (live) and for the cell of a question (asked). RUNES: [(colour, pictures)], each clean rune of the user with its one or two pictures (Clean.live). The nearest rune is
    the one with the fewest weak pixels (weak_pixels: the count by which turn.edge_line_ok selects its exemplar). Its pictures are the gallery for `judge`, with the edge form
    EDGE and the MASK of rule a. So a cell that passes also passes the pixel tests that rule a asks on such a board with the clean runes of the user as its gallery. A farther
    rune does not count, because it can hide a mark: a clean rune from the other tone of the board is brighter along its whole edge, and against it a line of contrast 88 stays
    under the strong threshold of 80."""
    mine = [pictures for base, pictures in runes or () if str(base).lower() == str(colour).lower() and len(pictures)]
    if not mine:
        return judge(cell, colour, state, [], shown=shown)
    if cell is None or getattr(cell, 'shape', None) != (90, 90, 3) or cell.dtype != np.uint8:
        return False, f'{NAME}: {shown} cannot be read'
    pictures = min(mine, key=lambda pictures: min(weak_pixels(cell, picture, bottom, mask) for picture in pictures))
    return judge(cell, colour, state, [(colour, picture) for picture in pictures], bottom, mask, edge, shown, f'the nearest of {len(mine)} clean runes that the user confirmed')


def question_cell(path, col, row):
    """The 90x90 cell COL, ROW of the frame at PATH (the frame saved with a question) in the form of the LIVE board: turn.tiles of the 540x1170 picture (a full-size frame is
    halved as turn.py halves a capture). The crop of a review item is cut from the DOUBLED frame (rune_data.frame); reduced to 90 pixels again it differs from the cell of the
    capture by up to 12 weak pixels in one edge line with no change on the board at all, so the live part of the guard (live) compares with this picture, not with the crop.
    Raises OSError / ValueError when the frame cannot be read."""
    turn, _ = _tools()
    if not (0 <= col < 6 and 0 <= row < 5):
        raise ValueError('not a cell of the board')
    return turn.tiles(turn.drag.board(_half(path)[1]))[6 * row + col].copy()


def same_picture(cell, question, bottom=False, user=False):
    """(True, '') when the LIVE 90x90 cell shows the picture of the QUESTION (question_cell: the same cell of the frame that the answer was given for) inside every pixel limit of
    the guard: the strong limits, the bottom band, the faint limit and the strict edge line. Else (False, reason): a mark can have come after the answer. Rule b ties a saved
    answer to the live cell with the strong limits alone (turn.answer_pixels), and they do not see a faint mark or an outline.
    Asked for EVERY saved answer that rule b uses: a provisional one (live), and (USER; work order 155 round 3; review 155 round 2, M2) an answer that the user gave himself
    (board_answers.match). His word stands for the picture that he saw. It is not judged: no clean rune is asked for, and no reader.
    The strict edge line is asked on EVERY board (work order 155 round 3; review 155 round 2, M1). The softer forms of rule a exist because a board can have another render or
    another tone than the gallery. Here the two pictures show the same rune on the same board, so that reason does not exist. In the rounds 1 and 2 this step had the form of
    the board: on a board that differs as a whole a thin frame of 9 to 79 levels that came after the question was hidden by the answer. (Against ONE picture the strict form
    holds the form for a shimmering board too: a pixel over 16 is a pixel over 8, and the limit 10 is under 15.)
    No mask: a live cell with moving sparks is no proof. A picture that cannot be compared is a refusal."""
    turn, _ = _tools()
    given, since = ('the user answered', 'the answer of the user') if user else ('the provisional answer was given for', 'the question')
    for picture in (cell, question):
        if picture is None or getattr(picture, 'shape', None) != (90, 90, 3) or picture.dtype != np.uint8:
            return False, 'the live cell cannot be compared with the picture of the question'
    (count, patch, line), faint, weak, inside = numbers(cell, question, bottom, None, None)   # no board state: the strict edge line on EVERY board
    if inside:
        return True, ''
    return False, (f'the live cell is not the picture that {given}: {count} strong pixels, a patch of {patch}, {line} in one line, {faint} faint pixels and {weak} weak pixels '
                   f'in one edge line (limits {turn.CELL_MAX_STRONG}, {turn.CELL_MAX_BLOB}, {turn.CELL_MAX_LINE}, {MAX_FAINT}, {turn.CELL_EDGE_LINE}); a mark can have come after {since}')


def live(cell, question, bottom=False, flagged=None, edge=None, rune=None, mask=None):
    """(True, '') when a PROVISIONAL answer may open the LIVE 90x90 cell: the cell shows the picture of the QUESTION (same_picture: every pixel limit of the guard, the strict edge
    line on every board), and the reader of rule a does not flag the cell on the live board, and the cell looks like a clean rune of the user.
    FLAGGED: a function without arguments that says if the reader flags this cell on the live board (the caller has the reader and its exemptions). None = the caller did
    not ask the reader: refused. Everything that cannot be compared is a refusal.
    EDGE (work order 155): the state of the live board, as turn.ordinary gives it (edge_form), for the comparison with the CLEAN rune (RUNE) only.
    RUNE (work order 155 round 2; review 155, H1): what the answer says and what the cell must look like: (colour, state, the clean runes of the user for that state in the
    size of the live board: Clean.live). The LIVE cell itself must look like the nearest of them (judge_cell), with the edge form of this board. None = the caller did not give
    the clean runes: refused. MASK: the pixels that rule a leaves out for this cell (GO and END sparks, brackets), for this comparison only. This is asked last."""
    fine, why = same_picture(cell, question, bottom)
    if not fine:
        return False, f'{NAME}: {why}'
    if flagged is None:
        return False, f'{NAME}: the reader was not asked about the live cell; a provisional answer never stands in for the reader'
    if flagged():
        return False, f'{NAME}: the reader flags the cell on the live board; a provisional answer never stands in for the reader'
    if rune is None:
        return False, f'{NAME}: the live cell was not compared with a clean rune of the user; the picture of the question alone opens nothing'
    colour, state, clean = rune
    return judge_cell(cell, colour, state, clean, bottom, mask, edge, 'the live cell')


def asked(review, record, clean, edge=None):
    """The ask flow (counts; work order 155 round 2): (True, '') when the CELL of the frame of the question, in the size of the live board (question_cell), is a clean rune as
    `live` asks it of a live cell: judge_cell against the clean runes of the user (CLEAN: a Clean), with the edge form EDGE and with the marks of the frame taken out.
    `verdict` judges the crop of the item. That crop is softer than the capture: a line of one pixel keeps about 88 % of its contrast there, a dot 77 %. So a thin outline can
    pass `verdict`, and rule b then stops on the live cell. A record with another state than normal or enhanced is not judged. Raises when the frame cannot be read."""
    import review_queue as q
    state = state_of(record)
    if state is None:
        return True, ''
    meta = q.item(Path(review), record['key'])
    path, col, row = meta['files']['pre'], meta['col'], meta['row']
    mask, why = explained(frame_marks(path), col, row)
    if why:
        return False, why
    return judge_cell(question_cell(path, col, row), record['base'], state, clean.live(state), row == 4, mask, edge, 'the cell of the question, in the size of the live board,')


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


def board_form(path):
    """The edge form for the frame at PATH (the frame saved with a question), for the ASK FLOW (counts): 'none', 'shimmer' or 'strict', as edge_form reads them. The ask
    flow has no live board and no plan, so it cannot ask turn.ordinary; this function reads pixels only, and it is never LOOSER than rule a is on the same frame:
      - a cell is INEXACT when it is not pixel-identical with any exemplar of the gallery of rule a (turn.atlas). Rule a compares with the exemplars of the label only,
        and leaves its exempt cells out; whatever the labels and the exempt cells are, the count here is at most `inexact + exempt` of rule a;
      - 'none' when turn.CELL_GLOBAL_MIN cells or more are inexact: then rule a has `whole_board` on this frame (its test is inexact >= CELL_GLOBAL_MIN - exempt);
      - 'shimmer' when turn.CELL_SHIMMER_MIN or more of the inexact cells are not cells that a turn may leave out as exempt: the cells under a mark with its own check
        (UNDER), the cells that judge_store.skipped_cells names (picture readers only: marks, sticky, shot, shield, crystal, iced, and the neighbours of GO and END) and
        the cells that the reader of rule a flags (frame_flags). These three are read only when the answer depends on them;
      - else 'strict' (both edge forms), also for a frame with a puzzle outline.
    One exception (work order 160; review 155 round 2, L3): a cell that the owner SET in the app is an inexact cell of the frame, and rule a counts it on no side of its limits.
    This function does not know the set cells, so it counts them. Then the ask flow can say "it counts" where the turn asks a stricter form: it ends in a stop, never in a touch.
    The same holds for the look of rule a with the runes of today (issue #95, turn.stands_out): it is not asked here, and no provisional answer opens a cell that it stops.
    Kept per (path, time, size, the outline scope). Raises OSError / ValueError / special_cells.Refused when the frame or its marks cannot be read (the caller then asks
    both forms)."""
    turn, _ = _tools()
    import special_cells
    key, half = _half(path)
    key += (special_cells.OUTLINE_IGNORED is not None,)
    if key not in _FORMS:
        if not _GALLERY:
            _GALLERY[:] = [example for _, example in turn.atlas()]
        cells = turn.tiles(turn.drag.board(half))
        inexact = {(n % 6, n // 6) for n, cell in enumerate(cells) if not any(np.array_equal(cell, example) for example in _GALLERY)}
        if len(inexact) >= turn.CELL_GLOBAL_MIN:
            form = 'none'
        elif len(inexact) < turn.CELL_SHIMMER_MIN:
            form = 'strict'
        else:
            import judge_store
            found, flags = frame_marks(path), frame_flags(path)
            left_out = set(judge_store.skipped_cells(path)) | (set() if flags == 'puzzle' else set(flags))
            for name, _ in UNDER:
                value = getattr(found, name)
                left_out |= ({tuple(value)} if name in ('go', 'end') else {tuple(c) for c in value}) if value else set()
            form = 'shimmer' if flags != 'puzzle' and len(inexact - left_out) >= turn.CELL_SHIMMER_MIN else 'strict'
        _FORMS[key] = form
    return _FORMS[key]


def verdict(review, record, clean_of, edge=None):
    """(True, '') when the provisional RECORD of the review folder REVIEW may count: the crop of its item passes `judge` against the clean runes CLEAN_OF(state) of its colour.
    (False, reason) otherwise, and for everything that cannot be compared. A record with another state than normal or enhanced is not judged: (True, ''); a record whose states
    cannot be read is refused.
    EDGE (work order 155): the state of the board that the answer is used on, as turn.ordinary gives it (edge_form): the edge form that rule a asks on THAT board. None
    (the default: the board is not known) asks both edge forms."""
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
        fine, why = judge(cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA), record['base'], state, clean_of(state), bottom=row == 4, mask=mask, edge=edge)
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
    as far as the guard goes; else (False, reason), so that the ask flow does not say "it counts" and the form stays with the user. Three parts:
      - verdict() says yes for RECORD;
      - asked() says yes for RECORD (work order 155 round 2): the cell of the question looks like the nearest clean rune, as rule b asks it of the live cell;
      - verdict() says yes for every OTHER record of LISTED ([(item key, record)]: the provisional records that the policy lets count on this device, judge_store.listed)
        that is about THE SAME RUNE (judge_store.same_rune: the same cell on the same board; frames that cannot be compared count as the same) or has the same crop pixels
        (judge_store.same_input). This is the witness rule of the readers (a cell, or pixels, with a refused record take no provisional answer), seen from the store.
    What this function cannot know is the LIVE board (live): a mark that comes after the question, or a flag of the reader on the live board, still stops the cell at the
    turn. Every error is a refusal.
    Work order 155: the ask flow says what RULE B says for the board of the question. So RECORD, and each other record about the same rune (rule b judges the answers of
    one cell of one board together; a frame that cannot be compared is not "the same board" for this), is judged with the edge form of the frame of the question of RECORD (board_form: pixels only, never looser than rule a on that frame;
    a frame whose form cannot be read asks both forms). A record that only has the same crop pixels (another board: the witness rule of the cover) is judged with both
    forms, as the cover does it. What the ask flow cannot know here either: the state of the LIVE board. When the live board has fewer inexact cells than the frame of
    the question, the turn asks a stricter edge form and can still stop on the cell."""
    try:
        clean = Clean(review)
        edge = question_form(review, record)
        fine, why = verdict(review, record, clean, edge)
        if fine:
            fine, why = asked(review, record, clean, edge)
        if not fine:
            return False, why
        import judge_store
        for key, other in listed or ():
            if key == record['key']:
                continue
            rune = judge_store.same_rune(review, record['key'], key)   # the same cell of the same board, compared: rule b of that board judges both with one edge form
            if rune or judge_store.same_rune(review, record['key'], key, unreadable=True) or judge_store.same_input(review, record['key'], key):
                fine, why = verdict(review, other, clean, edge if rune else None)
                if not fine:
                    return False, (f'{NAME}: another provisional answer about this rune (item {str(key)[:12]}) was refused, and a cell with a refused answer takes no '
                                   f'provisional answer at all: {why[len(NAME) + 2:] if why.startswith(NAME + ": ") else why}')
        return True, ''
    except Exception as error:   # the guard cannot run: the answer does not count
        return False, f'{NAME}: it cannot run ({type(error).__name__}: {str(error)[:120]})'


def question_form(review, record):
    """The edge form for the board of the question of RECORD (board_form of the frame saved with its item), or None (both forms) when the record is not about a cell of a
    board or the frame cannot be read. Never an error: the caller asks both forms then, and verdict says why a record cannot be compared."""
    try:
        import review_queue as q
        meta = q.item(Path(review), record['key'])
        return board_form(meta['files']['pre']) if meta['kind'] == 'cells' else None
    except Exception:
        return None


class Clean:
    """The clean runes of the user for one review folder, read once and only when a record must be judged: CLEAN(state) -> [(colour, crop)]. It reads the user's answers through
    known_states.KnownStates WITHOUT any provisional answer (a provisional answer is never an example). CLEAN.live(state) -> the same runes for a cell of a board."""

    def __init__(self, review):
        self.review, self.rules, self.cells = review, None, {}

    def read(self):
        if self.rules is None:
            import known_states
            self.rules = known_states.user_only(self.review)
        return self.rules

    def __call__(self, state):
        return self.read().clean_exemplars(state)

    def live(self, state):
        """[(colour, pictures)] for a cell in the size of the live board (judge_cell; work order 155 round 2): the 90x90 pictures of each clean rune. The first one is its reduced
        crop. The crop of an item is cut from the DOUBLED frame, so for a half-size frame the reduced crop is softer than the capture: up to 14 weak pixels in one edge line with
        no change at all. Such a rune has a second picture: its cell on the frame that the answer cites (question_cell). For a full-size frame the two are equal."""
        if state not in self.cells:
            out = []
            for colour, crop, place in self.read().clean_places(state):
                small, cell = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA), _cell_of(place)
                out.append((colour, (small,) if cell is None or np.array_equal(cell, small) else (small, cell)))
            self.cells[state] = out
        return self.cells[state]


def _cell_of(place):
    """The cell of a clean rune on the frame of its answer, in the form of the live board, or None: no local item, a full-size frame (the reduced crop is that cell), a frame
    that cannot be read or that is no longer the frame of the answer (the hash of the cell, board_answers.pre_cell_hash). PLACE: see known_states.KnownStates.clean_places."""
    if place is None:
        return None
    pixels, path, col, row = place
    _tools()
    import board_answers
    try:
        with open(path, 'rb') as file:
            head = file.read(24)
        if head[16:24] != (540).to_bytes(4, 'big') + (1170).to_bytes(4, 'big') or board_answers.pre_cell_hash(Path(path), 6 * row + col) != pixels:
            return None
        return question_cell(path, col, row)
    except (OSError, ValueError, IndexError, cv2.error):
        return None


def line(record, why, cell=None):
    """The one line that says that a provisional record was refused (stderr, the notes of the gate)."""
    where = f' for cell {cell[0]},{cell[1]}' if cell else ''
    states = ';'.join(record.get('states') or ())
    return (f'PROVISIONAL answer {str(record.get("key"))[:12]} ({record.get("base")}:{states} by {record.get("who")}){where} REFUSED: {why}. '
            f'It counts nowhere; the cell is asked as an unknown rune')
