"""The selection prompt (work order 118, issue #13): the game waits for the choice of a skill, not for a move. Reads one frame; no device, no input, no clock.

After 確定 of some skills the board stays bright and the game waits for a tap: one column (華生 靈魂重生, 柯南道爾 惡意感知), five columns (士道 聖潔約會; a repeated column counts) or one rune
(十香 鏖殺公). The screen shows a gold frame round EVERY cell with a red gem at every corner of the cells, and a pointing hand; the chosen columns get a white border on top.

What is read: the red gem at the 20 inner corners of the 6x5 board. The hand is NOT the sign: it moves over the board, and a GO/END board shows a hint hand too. The outline of a shape shield
(指定形狀盾) has the SAME frame and gems, but only round the cells of the shape. Measured on 22,778 recorded frames (gems counted = corners with 6 to 70 red pixels in the 15x15 window):
166 frames with an open prompt show 16 to 20 gems (16 when fog lies over a row), shape outlines at most 8, other boards at most 4, no board between 9 and 15. So:

  open    13 gems or more
  maybe   9 to 12 gems: no recorded board looks like this; it is a stop too (a prompt under an effect, or a shape larger than any recorded one)
  None    8 or fewer

What a wrong input costs. Phone-proven (2026-12-13): one tap on the pointing hand of 靈魂重生 was taken as the choice of that column and swapped the leader; the team lost its leader skill until a second cast.
By the skill texts and 25 and more casts: 鏖殺公 turns the whole board into the colour of the tapped rune (EP 100 is spent), and 聖潔約會 counts every tap as one of its five columns. Nobody has recorded a DRAG
on this screen: it is not known if the game takes the touch-down as the choice, so the tools never send one.
"""
from collections import namedtuple

import numpy as np

import drag

OPEN_GEMS, MAYBE_GEMS = 13, 9
GEM_PIXELS = (6, 70)        # red pixels of one gem in the window (a whole gem 42 to 53, a gem beside a white column border 9 to 32; a red surface has more)
HALF, DOWN = 7, -2          # the window reaches HALF px round the corner; the gem sits 2 px above the cell edge (540x1170 frame)
Reading = namedtuple('Reading', 'state gems')


def corners(frame):
    """The red pixels at the 20 inner corners, row by row, of a 540x1170 or 1080x2340 frame."""
    if frame.shape[:2] == (2340, 1080):
        import cv2
        frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    if frame.shape != (1170, 540, 3):
        raise ValueError('Expected a 540x1170 or 1080x2340 capture.')
    top, cell = drag.BOARD_TOP // 2, drag.CELL // 2
    out = []
    for row in range(1, 5):
        for col in range(1, 6):
            y, x = top + cell * row + DOWN, cell * col
            window = frame[y - HALF:y + HALF + 1, x - HALF:x + HALF + 1].astype(np.int16)
            out.append(int(((window[..., 2] > 150) & (window[..., 1] < 90) & (window[..., 0] < 90)).sum()))
    return out


def read(frame):
    """Reading(state, gems) of one frame: state `open`, `maybe` or None."""
    gems = sum(GEM_PIXELS[0] <= n <= GEM_PIXELS[1] for n in corners(frame))
    return Reading('open' if gems >= OPEN_GEMS else 'maybe' if gems >= MAYBE_GEMS else None, gems)


def problem(frame):
    """The text of the stop when FRAME shows a selection prompt (or may show one), else None. The first word is the reason."""
    seen = read(frame)
    if seen.state is None:
        return None
    if seen.state == 'maybe':
        return (f'selection_prompt_maybe: the gold frame with a red gem stands at {seen.gems} of the 20 inner corners of the board: more than any recorded shape outline (8), fewer than any recorded selection '
                'prompt (16). Nothing is planned or sent. Look at a full-size capture; capture again; HAND if it stays')
    return (f'selection_prompt: the game waits for the choice of a skill (gold frame with a red gem at {seen.gems} of the 20 inner corners, a pointing hand): NOT for a move. Nothing is planned or sent. '
            'A touch here is taken as the choice: on 2026-12-13 one tap on the hand swapped the leader and the team lost its leader skill. Make the taps that the skill asks for '
            '(teams/ID.json, `needs`: 靈魂重生 and 惡意感知 ONE column, 聖潔約會 FIVE columns, 鏖殺公 ONE rune), capture, and run this command again when the hand and the gold frame are gone')
