"""Build phone/tools/fixtures/goend-108/*.png: the BOARD (540x450, the runes only: no HUD, no name, no number) of recorded GO/END captures, work order 108 (issues #10, #9, #40).

  python make_wo108_fixtures.py            needs the recordings of the main folder (read only)

Pairs (planning capture "a", capture before the touch "b" of the same send) and single captures:
  arena-c5w2   2026-12-14 15:00 arena battle 5 wave 2: butterfly badges, GO 2,2 (Light), END 4,3 (Fire), an enhanced Heart at 4,4 next to END (the gate refused the live capture: the badge reading changed)
  arena-c2w3   the reference of 14:08 (GO 0,4, END 3,0, an enhanced Heart at 4,0 next to END: the gate refused the reference)
  free-b28     free stage (召喚師自設關卡), team 1-28, butterfly badges: GO 0,0 on an enhanced Heart, END 5,4 on an enhanced Heart (two captures 0.25 s apart)
"""
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import replay93

OUT = HERE.parents[3] / 'phone/tools/fixtures/goend-108'
S = replay93.SHOTS
CROPS = (
    ('arena-c5w2-a', 'arena-1214/cmd/c5w2.ref.raw'), ('arena-c5w2-b', 'arena-1214/cmd/drag-gate-1797231625749268300.raw'),
    ('arena-c2w3-a', 'arena-1214/cmd/c2w3.ref.raw'),
    ('free-b28-a', 'free-1218/b_goend28/s1.png'), ('free-b28-b', 'free-1218/b_goend28/s2.png'),
)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, source in CROPS:
        frame = replay93.frame_of(S / source)
        if frame.shape[:2] == (2340, 1080):
            frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(OUT / f'{name}.png'), marks.board(frame), [cv2.IMWRITE_PNG_COMPRESSION, 9])
        print(name, source)


if __name__ == '__main__':
    main()
