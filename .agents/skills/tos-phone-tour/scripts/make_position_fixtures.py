"""Build phone/tools/fixtures/position-107/*.png: 90x90 crops of the two bracket cells (0,4 Water and 5,4 Dark) of 為歌姬獻上喝采 地獄級 W1, work order 107 (issue #8).

  python make_position_fixtures.py            needs the recordings of the main folder (read only)

The crops hold the rune, the badge and the four yellow corner blocks of one cell, nothing else (no HUD, no name, no number). Phases of the pulse: bright (cd110 reference), dim (the live capture
of the m150 send with the lowest badge vote, 0.58), and a png capture (m150.ref.png: the lowest symbol reading of all recorded W1 captures, similarity 0.86, margin 0.54).
"""
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import replay93

OUT = HERE.parents[3] / 'phone/tools/fixtures/position-107'
B = replay93.SHOTS / 'gods-night' / 'b'
CROPS = (
    ('w1-water-bright', 'cd110.ref.raw', (0, 4)),
    ('w1-water-dim', 'drag-gate-1797352653127941400.raw', (0, 4)),
    ('w1-water-png', 'm150.ref.png', (0, 4)),
    ('w1-dark-bright', 'cd90.ref.raw', (5, 4)),
    ('w1-dark-dim', 'drag-gate-1797352653127941400.raw', (5, 4)),
    ('w1-dark-png', 'm150.ref.png', (5, 4)),
)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, source, (x, y) in CROPS:
        cell = marks.cell_of(marks.board(replay93.frame_of(B / source)), x, y)
        cv2.imwrite(str(OUT / f'{name}.png'), cell)
        print(name, source, (x, y))


if __name__ == '__main__':
    main()
