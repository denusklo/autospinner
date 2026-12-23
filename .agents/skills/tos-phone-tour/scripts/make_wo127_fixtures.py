"""Work order 127: cut the fixtures of test_wo127.py from the recordings of the main folder (local, git-ignored). Boards only (450x540, no HUD, no names, no numbers) and single cells.

    python make_wo127_fixtures.py        writes fixtures/wo127/*.png (the files are tracked; run it again only when a source frame is replaced)

Sources (phone/screenshots of the main folder):
  sticky-b4w5                      arena-1214/cmd/b4w5.ref.raw: sticky Water 0,2 and sticky Light 3,3 on a butterfly-badge board (逐日旅程 夸父, 2026-12-14)
  sticky-b5w5 / sticky-b5w5-gate   arena-1214/cmd/b5w5.ref.raw and the capture before the touch: sticky Dark 2,1 and sticky Heart 3,3
  sticky-relic                     relic-run/w2a.ref.raw: sticky Water 2,3 and sticky Heart 1,4 on plain runes (2026-12-09, the frames of the user's answers)
  shocked-a15b1w3-gate             arena-1214/cmd, the capture before the touch of a15b1w3: a shocked Dark at 4,4 (hazy like a sticky rune)
  slash-p2a / slash-p2b            preset-run/s4/p2a.ref.raw and p2b.ref.raw: every Water rune under the grey no-entry sign (消水禁咒), one of them in the brighter phase (5,2 and 5,3)
  glass-cd399                      gods-night/b/cd399.ref.raw: GO on a glass Wood at 3,4, END on a glass Wood at 5,3, a red spark on the Fire rune above END
  sign-cells                       six cells side by side (540x90): the three Light runes under the 淨化印記 mark AND an orange no-entry sign (gods-night/b/c44-after.png 3,0 4,0 2,2) and three Light
                                   runes with the mark alone (daji-yizhuan/c1.ref.raw, its first three marked cells)
"""
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE / 'fixtures' / 'wo127'


def main():
    import marks
    import replay93
    shots = replay93.SHOTS
    if shots is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    OUT.mkdir(parents=True, exist_ok=True)

    def small(path):
        frame = replay93.frame_of(shots / path)
        return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame

    boards = {'sticky-b4w5': 'arena-1214/cmd/b4w5.ref.raw', 'sticky-b5w5': 'arena-1214/cmd/b5w5.ref.raw',
              'sticky-b5w5-gate': 'arena-1214/cmd/drag-gate-1797193496276238000.raw', 'sticky-relic': 'relic-run/w2a.ref.raw', 'shocked-a15b1w3-gate': 'arena-1214/cmd/drag-gate-1797335160243909400.raw',
              'slash-p2a': 'preset-run/s4/p2a.ref.raw', 'slash-p2b': 'preset-run/s4/p2b.ref.raw', 'glass-cd399': 'gods-night/b/cd399.ref.raw'}
    for name, path in boards.items():
        cv2.imwrite(str(OUT / f'{name}-board.png'), marks.board(small(path)))
    signed = small('gods-night/b/c44-after.png')
    clean = small('daji-yizhuan/c1.ref.raw')
    sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))
    import state_kinds
    marked = sorted(c for c, k in state_kinds.blocked_cells(clean).items() if k == 'purify_mark')[:3]
    cells = [marks.cell_of(marks.board(signed), *c) for c in ((3, 0), (4, 0), (2, 2))] + [marks.cell_of(marks.board(clean), *c) for c in marked]
    cv2.imwrite(str(OUT / 'sign-cells.png'), np.hstack(cells))
    for path in sorted(OUT.glob('*.png')):
        print(path.name, path.stat().st_size)


if __name__ == '__main__':
    main()
