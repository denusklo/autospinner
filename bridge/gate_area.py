"""Work order 122: which pixels the check of the live frame reads, so that its answer for the planning frame can stand for a live frame with the same pixels ("same pixels, same verdict").

All numbers are rows of the 540x1170 frame; every check may use all 540 columns. test_gate_area.py proves the table on the code: a check that reads one row outside its entry fails there.

    check of the live frame                                            rows         on a live frame with the same board pixels
    drag.compare_boards, spin_one veto (every board pixel equal)       620..1069    runs
    turn.no_selection_prompt                                           620..1069    runs
    PreTouch._buoy: the mark of a portrait start (find_buoy)           458..599     runs
    PreTouch._buoy: the dimmed board                                   620..1069    runs
    PreTouch._board_state: fog, purify mark, dark board, bloodbath     620..1069    the answer for the planning frame
    PreTouch.inspector: the cell reader in node (autospin.js)          615..1069    the answer for the planning frame
    PreTouch.known_marks: marks.py, state_kinds.py, symbol_runes.py    620..1069    the answer for the planning frame
    enhanced runes, saved answers for one cell (cubic upscale)         618..1071    the answer for the planning frame
    drag.send_once: age of the frame, end of the plan                  no pixel     runs

The shape outline of the node reader starts 5 rows above the board, and the cubic upscale reads two rows below it; so READ has them. The wave rules of auto-wave (enemy, HP bars) are no part of this check: core.py runs them on every live frame.
"""
import numpy as np

BOARD = (620, 1070)         # first row, first row after it
BUOY = (458, 600)
READ = (615, 1072)          # what the parts read whose answer is used again


def same(planning, live):
    """True when every pixel that the parts "the answer for the planning frame" read is equal in the two 540x1170 frames."""
    return planning.shape == live.shape == (1170, 540, 3) and np.array_equal(planning[slice(*READ)], live[slice(*READ)])
