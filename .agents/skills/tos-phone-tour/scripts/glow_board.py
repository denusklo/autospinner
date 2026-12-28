"""Work order 175 (issues #168 and #169): compare two captures of a board on which a LIGHT moves: the glow of LOCKED runes (弱化符石) or the slime on STICKY ones (黏腐之地, 黏附). No device, no clock, no disk.

The light of such a rune never stands still, and it reaches over the border into the cells beside it. So two captures of one still board are never equal: `np.array_equal` (`spin_one.veto`, `turn.py`) refused
each board with a locked rune, and a right plan could never play. On a board with sticky runes the comparison was the wide one of `drag.py` (2,025 pixels of each cell). This module is the comparison for both.
It leaves out the light and nothing else: a pixel that the light does not reach is equal, as on every board, and nearer at most as much changes as on the recorded pairs of still boards.

`check`: a board with locked runes.
  1. THE RUNES. Each of the 30 cells is read again on the live capture (rune_light.py). A locked cell of the plan must be locked there too, and its rune must have the colour of the plan. No other cell may
     be locked. A cell that is a plain rune on the planning capture must be the same plain rune.
     So a locked rune of another colour, one without its glow, a new one, one less and two cells that changed places are refused.
  2. THE PIXELS of every cell that is not locked. The farther from a locked cell, the less may change (QUIET, STILL); near it at most as many pixels as on the recorded pairs (SPARKLES).
  A locked cell itself is judged by point 1 alone (its pixels: `drag.compare_boards`, at most 2,025 that changed by more than 60, stays as it is). Point 1 is strict: the plain rune must lie below the light
  whole, so a mark on it that is darker somewhere (a skull, a sign, ice, a badge) is another picture there.
  NOT seen (review 175, L1): a mark that only ADDS light. The gold outline of a shape, laid on 385 recorded locked runes, still reads as `locked` on 262. On the live capture the gate of drag.py stops when the
  node reader is sure of an outline (special_cells.PreTouch.known_marks); the fast loop of turn.py does not ask that reader again there.
`check_sticky`: a board with sticky runes. Point 2 alone (SLIME_QUIET, SLIME): `special_cells.PreTouch._sticky` reads the runes under the slime again on the live capture (the same cells, the same colours).
After each of the two the gate judges the live capture with all its rules (special_cells.PreTouch.veto).

Measured. Locked, 82 pairs of 4 still boards (2026-12-27: six locked Wood runes, 8 phone pictures and 5 of the recorder; 20 locked runes of five colours, 4 pictures; 2026-12-09: eight locked Wood runes, 2 and
3 pictures; 2026-12-04: seven locked runes of five colours, 8 and 4 pictures, which were not used to choose the limits): the farthest pixel that changed at all is 47 px from the nearest locked cell, the
farthest that changed by more than 4 levels 26 px. In one cell beside locked ones at most 352 pixels changed by more than 16 levels and 147 by more than 60 (a cell between four locked ones; beside two or
three: 336 and 98). Sticky, 2,681 pairs of 5 still boards (2026-12-27: one Light rune, 53 pictures of the recorder and 10 of the phone; three Water runes, 50 and 8; 2026-12-09 and 2026-12-14: a Water and a
Heart rune, and two arena boards, 5 pairs): the farthest pixel that changed is 17 px from the nearest sticky cell, and in one cell at most 126 pixels changed by more than 16 levels and 47 by more than 60.
Another rune in such a cell changes 2,500 pixels and more.
NOT covered: locked runes and another mark on one board (`only`): the caller keeps the exact comparison, which refuses such a board as before.
"""
import cv2
import numpy as np

import marks
import rune_light

CELL = 90
QUIET = 48                    # px from the nearest locked cell: from here on no pixel may change (recorded: 47)
STILL, FAINT = 27, 4          # px, levels: from STILL on no pixel may change by more than FAINT (recorded: more than 4 levels up to 26 px)
SPARKLES = {16: 352, 60: 147}   # nearer than STILL: levels -> the most pixels of one cell that may change by more (the largest numbers of the recorded pairs)
SLIME_QUIET = 18              # the same for a sticky cell: from here on no pixel may change (recorded: 17)
SLIME = {16: 126, 60: 47}     # and nearer (the largest numbers of the recorded pairs)


def only(marked, *others):
    """{cell: colour name} of the locked runes when MARKED (the turn.mark_info result of the planning capture) holds locked runes and NOTHING else that no board with locked runes was recorded with (a GO or
    END mark, a no-entry sign, brackets, ice, a rune that only its symbol names), and OTHERS (frozen, shielded, shocked, sticky cells) are all empty. Else None: the caller keeps the exact comparison."""
    locked = {tuple(cell) for cell in (marked or {}).get('locked') or ()}
    if not locked or any(others) or marked.get('route') or marked.get('blocked') or marked.get('plain') or marked.get('soft') or set(marked.get('exempt') or {}) != locked:
        return None
    return {cell: marked['exempt'][cell] for cell in locked}


def distance(cells):
    """For each pixel of the board how many pixels it is from the nearest cell of CELLS, along a row, a column or a diagonal (0 inside one)."""
    outside = np.ones((5 * CELL, 6 * CELL), np.uint8)
    for x, y in cells:
        outside[y * CELL:y * CELL + CELL, x * CELL:x * CELL + CELL] = 0
    return cv2.distanceTransform(outside, cv2.DIST_C, 3)


def _text(cells):
    return ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))


def _moved(planning_frame, live_frame, cells, kind, quiet, still, faint, most):
    """None when no pixel outside CELLS (the ones with the light, KIND in words) changed more than their light can change it, else the reason."""
    far, change = distance(cells), cv2.absdiff(marks.board(planning_frame), marks.board(live_frame)).max(axis=2)
    moved = ((far >= quiet) & (change > 0)) | ((far >= still) & (change > faint))
    if moved.any():
        return f'{int(moved.sum())} pixels changed that no light of a {kind} rune reaches, in the cells {_text({(int(x) // CELL, int(y) // CELL) for y, x in zip(*np.nonzero(moved))})}'
    for y in range(5):
        for x in range(6):
            if (x, y) in cells:
                continue
            part = change[y * CELL:y * CELL + CELL, x * CELL:x * CELL + CELL]
            for levels, limit in most.items():
                count = int((part > levels).sum())
                if count > limit:
                    return f'the cell {x},{y} beside a {kind} rune changed too much: {count} pixels by more than {levels} levels (at most {limit}). Capture again'
    return None


def check(planning_frame, live_frame, locked, labels):
    """None when the live capture shows the board of the planning capture, else the reason (one line). Both are whole captures (1170x540x3); LOCKED: {cell: colour name} as `only` gives it; LABELS: the 30
    colour names of the plan's board (index y*6+x)."""
    now = marks.find_locked(live_frame)
    gone, new = set(locked) - set(now), set(now) - set(locked)
    if gone or new:
        return ('the locked runes are not the ones of the plan: ' + '; '.join(text for text in ((f'{_text(gone)} without the lock glow' if gone else ''), (f'{_text(new)} with a lock glow that is new' if new else '')) if text)
                + ' on the live capture')
    for x, y in sorted(locked, key=lambda c: (c[1], c[0])):
        if not locked[x, y] == labels[6 * y + x] == now[x, y]:
            return f'the locked rune {x},{y} is {now[x, y]} on the live capture, {locked[x, y]} on the planning capture, and the plan has {labels[6 * y + x]}'
    before, after = rune_light.board_looks(planning_frame), rune_light.board_looks(live_frame)
    other = [cell for cell in before if cell not in locked and (before[cell].kind, before[cell].colour) != (after[cell].kind, after[cell].colour)]
    if other:
        return 'not the same rune on both captures: ' + '; '.join(f'{x},{y} ({before[x, y].kind or "no plain rune"} {before[x, y].colour or ""}, now {after[x, y].kind or "no plain rune"} {after[x, y].colour or ""})'
                                                                  for x, y in sorted(other, key=lambda c: (c[1], c[0])))
    return _moved(planning_frame, live_frame, locked, 'locked', QUIET, STILL, FAINT, SPARKLES)


def check_sticky(planning_frame, live_frame, sticky):
    """None when nothing but the slime on the cells STICKY and its light beside them differs between the two captures, else the reason (one line)."""
    return _moved(planning_frame, live_frame, sticky, 'sticky', SLIME_QUIET, SLIME_QUIET, 0, SLIME)
