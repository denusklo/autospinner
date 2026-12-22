"""Work order 108 (issues #10, #9, #40): compare two captures of a board with a GO tag and an END mark.

The GO tag and the END sparks animate: the burst around GO and the red sparks around END differ on every capture, so the exact pixel comparison of `spin_one.veto` and `turn.py`
(`np.array_equal(planning board, live board)`) refused every such board (work order 80: "the boards of two captures are never identical"; `test_wo80_rig.py`). This module is the
comparison that covers what does not animate:

  1. OUTSIDE the halo of the two mark cells the two boards must be EQUAL, pixel for pixel (the same strict test as on an ordinary board).
     The halo is the rectangle of a mark cell grown by HALO pixels. Measured on the 57 recorded GO/END sends (planning capture against the capture before the touch, 540x450 board,
     any change of any channel): the farthest changed pixel is 46 px from the rectangle of GO or END (thousands of pixels inside the burst, none outside the halo of 52 px).
  2. INSIDE the halo, outside the two mark cells (the parts of the neighbours that the burst and the sparks reach): every cell may have at most NEIGHBOUR_HOT_MAX pixels that
     changed by more than CHANNEL_DELTA (the number of the drag.py comparison; recorded neighbours: at most 797, p99 611; the limit of `drag.compare_boards` is 2025), AND the hue vote of
     the live capture (marks.read_cell, 85 percent of the saturated pixels) must not name another colour than the plan's letter for that cell. A wrong rune pasted into a neighbour
     changes 2,500 to 6,000 pixels of the cell and fails the first test; one that the sparks hide in part still fails the second or the exact comparison of the far side of the cell.
  3. The two MARK CELLS are no part of the pixel comparison (the tag and the sparks are on them). They are judged by their MARKS: the live capture must show the GO tag at the planned
     GO cell and the END sparks at the planned END cell (marks.find_go, marks.find_end: the same tests as the gate), and the colour under each mark, read on the live capture with the
     SAME reader as on the planning capture (GO: marks.go_colour (the median hue outside the tag, the hue vote, the ring); END: marks.end_colour), must be the colour that the planning capture read. A rune that
     was swapped under a mark between the captures fails here. A mark colour that the live capture cannot read refuses: capture again.

`check` returns None (the board is the same as far as this comparison can tell) or ONE line that names what differs. No device, no clock, no disk.
NOT covered: another mark (no-entry sign, lock glow, skull) on the board: the caller uses the exact comparison then.
"""
import numpy as np

import marks

HALO = 52                  # px around the rectangle of GO and of END (the burst and the sparks reach 46 px on the recorded sends)
NEIGHBOUR_HOT_MAX = 1200   # pixels of a neighbour cell that changed by more than CHANNEL_DELTA (recorded: 797 at most; drag.compare_boards allows 2025)
CHANNEL_DELTA = 60         # the same number as drag.CHANNEL_DELTA
CELL = 90


def halo_mask(route, shape=(450, 540)):
    """Boolean array of the board: True inside the halo of the GO or the END cell (the rectangle of the cell grown by HALO)."""
    height, width = shape
    mask = np.zeros(shape, bool)
    for x, y in route:
        mask[max(0, y * CELL - HALO):min(height, y * CELL + CELL + HALO), max(0, x * CELL - HALO):min(width, x * CELL + CELL + HALO)] = True
    return mask


def go_end_only(marked, shocked=()):
    """(GO cell, END cell) when MARKED (the turn.mark_info result of the planning capture) holds a GO tag and an END mark and NOTHING else that the exact comparison must keep (no shocked cell, no
    no-entry sign, no lock glow, no position bracket, no ice; a skull stops earlier, in turn.ordinary, and is never in `exempt`; frozen and glass-shield cells do not animate: they are compared exactly outside the halo), else None: the caller then keeps the exact comparison, which refuses a GO/END board as before."""
    route = (marked or {}).get('route')
    if not route or shocked:
        return None
    if set(marked.get('exempt') or {}) - set(route) or marked.get('locked') or marked.get('blocked') or marked.get('plain') or marked.get('soft'):
        return None
    return tuple(tuple(c) for c in route)


def colour_under(frame, kind, cell):
    """The colour name under the mark, read as turn.mark_info reads it on the planning capture: GO: the median hue outside the tag, else the hue vote; END: the vote with the sparks painted out, then the symbol."""
    if kind == 'go':
        return marks.go_colour(frame, cell)[0]   # median hue, else hue vote, else (work order 110) the ring: the same reading as turn.mark_info
    return marks.end_colour(frame, cell)[0]


def check(planning, live_frame, route, exempt=None, labels=None):
    """None when the live capture shows the board of the planning capture, else the reason (one line).

    planning: the board of the planning capture (450x540x3, drag.board); live_frame: the whole live capture (1170x540x3); route: (GO cell, END cell);
    exempt: {cell: colour name} as read under the marks on the planning capture (turn.mark_info; both callers pass the GO and the END cell; a mark cell that is NOT in it is not compared for its colour, silently); labels: the 30 colour names of the plan's board (index y*6+x) or None."""
    go, end = (tuple(route[0]), tuple(route[1]))
    live = marks.board(live_frame)
    if planning.shape != live.shape:
        return f'the two captures differ in size ({planning.shape} and {live.shape})'
    seen_go, seen_end = marks.find_go(live_frame), marks.find_end(live_frame)
    if seen_go != go:
        return f'the GO tag is {"not on the live capture" if seen_go is None else f"at {seen_go}"} but the plan starts at {go}'
    if seen_end != end:
        return f'the END mark is {"not on the live capture (the sparks animate: capture again)" if seen_end is None else f"at {seen_end}"} but the plan ends at {end}'
    mask = halo_mask((go, end), planning.shape[:2])
    outside = (planning != live).any(axis=2) & ~mask
    if outside.any():
        cells = sorted({(int(x) // CELL, int(y) // CELL) for y, x in zip(*np.nonzero(outside))}, key=lambda c: (c[1], c[0]))
        return (f'the board changed outside the GO and END marks: {int(outside.sum())} pixels in the cells ' + ' '.join(f'{x},{y}' for x, y in cells[:6])
                + ' (the burst and the sparks reach at most %d px from the marked cells)' % HALO)
    hot = (np.abs(planning.astype(np.int16) - live.astype(np.int16)).max(axis=2) > CHANNEL_DELTA)
    for y in range(5):
        for x in range(6):
            if (x, y) in (go, end) or not mask[y * CELL:y * CELL + CELL, x * CELL:x * CELL + CELL].any():
                continue
            count = int(hot[y * CELL:y * CELL + CELL, x * CELL:x * CELL + CELL].sum())
            if count > NEIGHBOUR_HOT_MAX:
                return f'the cell {x},{y} next to a mark changed in {count} pixels (limit {NEIGHBOUR_HOT_MAX}): another rune'
            if labels is not None:
                colour, _ = marks.read_cell(live_frame, x, y)
                if colour is not None and labels[y * 6 + x] != colour:
                    return f'the cell {x},{y} next to a mark reads {colour} on the live capture but the plan has {labels[y * 6 + x]}'
    for kind, cell in (('go', go), ('end', end)):
        want = (exempt or {}).get(cell)
        if want is None:
            continue
        got = colour_under(live_frame, kind, cell)
        if got != want:
            return (f'the colour under the {kind.upper()} mark at {cell} reads {got or "nothing"} on the live capture but {want} on the planning capture '
                    + ('(capture again)' if got is None else ''))
    return None
