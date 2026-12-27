"""Work order 130: do the chest count and the coin count at the top left of a stage show the same digits on two frames?

The wave signal of the tools (wave_change.py) compares the picture around these two numbers: a clear difference is `the counter stepped`, the sign of a killed enemy when the bars and the enemy picture
say nothing. But the numbers have no background of their own: clouds, rays, flying books and the sky move behind them. On the recorded pairs of two captures of ONE still screen the picture there
changed clearly on 30 of 542, and on none of them a digit was another one. This module looks at the digits alone. They are drawn over the scene, always at the same place, and without any
transparency: the same digit has the same pixels. The service takes its answer for that one question, if a count stepped (issue #90: wave_look.judge_frames).

An arena battle shows other numbers there, and a practice stage none: the answer is None. No text reader; about 1 ms.
"""
import cv2
import numpy as np

import enemy

ROWS = slice(102, 130)                 # of the 540x1170 frame
CHESTS, COINS = slice(34, 64), slice(96, 190)   # the columns of the white number (chests) and of the yellow one (coins); the picture of a coin is between them
TOP, HIGH, WIDE = (108, 110), (15, 17), (4, 12)   # the box of a digit: its first row, its height, its width
MOVED = 40                             # change of a colour channel that makes a pixel another one (the recorder changes a still pixel by 1 or 2)
ZERO_AT, ZERO_HOLE = (101, 103), 9     # the first column of the first digit (102 on 183 recorded frames), and the least height of the hole of a 0 (measured 10; 7 and less for each other digit)
SAME = 4                               # pixels of the digits that may differ: measured 0 for equal numbers, 60 and more for two different ones (REPORT, work order 130)


def _digits(part, white):
    """The pixels of the digits in PART (rows ROWS, some columns; BGR as int), or None without one: parts in the colour of the digits with the box of a digit. A cloud or a ray of the same colour has another box."""
    blue, green, red = part[..., 0], part[..., 1], part[..., 2]
    fill = (part.min(axis=2) >= 165) & (part.max(axis=2) - part.min(axis=2) <= 30) if white else (red >= 200) & (green >= 150) & (blue <= 120) & (red - blue >= 110) & (red >= green - 5)
    count, labels, boxes, _ = cv2.connectedComponentsWithStats(fill.astype(np.uint8), connectivity=8)
    good = [i for i in range(1, count) if TOP[0] <= boxes[i][1] + ROWS.start <= TOP[1] and HIGH[0] <= boxes[i][3] <= HIGH[1] and WIDE[0] <= boxes[i][2] <= WIDE[1]]
    return np.isin(labels, good) if good else None


def collected(frame):
    """True when the coin count of FRAME has more than one digit: this battle has given coins, and a battle begins with 0. (On the recorded stages the first enemy gives 125 or more.) False: one digit, or
    no count that can be read. For ONE question only (wave_look.another_enemy)."""
    digits = _digits(enemy.small_frame(frame)[ROWS][:, COINS].astype(int), False)
    return digits is not None and cv2.connectedComponents(digits.astype(np.uint8), connectivity=8)[0] > 2   # the first part is what is no digit


def begins(frame):
    """True when the coin count of FRAME is 0: ONE digit, at the place of the first one, with the high hole of a 0 (10 rows; the holes of 4, 6, 8 and 9 have 7 at most). False: another count, or none that can
    be read. A battle begins with 0 coins, and the count never falls inside a battle (work order 171, twos.py). A number above 0 does not begin with a 0, so a digit that something hides makes no 0 of it."""
    digits = _digits(enemy.small_frame(frame)[ROWS][:, COINS].astype(int), False)
    if digits is None:
        return False
    count, _, boxes, _ = cv2.connectedComponentsWithStats(digits.astype(np.uint8), connectivity=8)
    if count != 2 or not ZERO_AT[0] <= boxes[1][0] + COINS.start <= ZERO_AT[1]:
        return False
    x, y, wide, high, _ = boxes[1]
    ground = np.pad(1 - digits[y:y + high, x:x + wide].astype(np.uint8), 1, constant_values=1)   # the picture around the digit is the first part, a hole in it another one
    holes = cv2.connectedComponentsWithStats(ground, connectivity=4)[2][2:]
    return len(holes) == 1 and bool(holes[0][3] >= ZERO_HOLE)


def same(before, after):
    """True: both numbers have the same digits on the two frames. False: a digit is another one. None: a number cannot be read on one of them."""
    one, two = (enemy.small_frame(frame)[ROWS].astype(int) for frame in (before, after))
    moved = 0
    for columns, white in ((CHESTS, True), (COINS, False)):
        a, b = one[:, columns], two[:, columns]
        first, second = _digits(a, white), _digits(b, white)
        if first is None or second is None:
            return None
        moved += int((np.abs(a - b).max(axis=2)[first | second] > MOVED).sum())
    return moved <= SAME
