"""Work order 118: the fixtures of the selection prompt and of the arena mark, from the recorded frames of the main folder.

    python make_wo118_fixtures.py        writes fixtures/wo118/corners.png, corners.json and arena-mark.png

corners.png: one row per frame, the 20 inner corners of the board side by side, 19x19 px each at 540x1170 (no HUD, no name, no number). `paint(frame, name)` puts the corners of a recorded frame on
another board, so a test can show a selection prompt (or the border of a shape) without a recording. arena-mark.png: the gold arms at the top left of an arena battle, 28x26 px, without the number.
"""
import json
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'fixtures' / 'wo118'
R = 9
OPEN = ['gods-night/sd1.png', 'gods-night/sd5.png', 'phone-heart/s5.png', 'relic9/G5/b/c2.png', 'gods-night/pc/w7e.png', 'gods-night/pc/w9g.png', 'gods-night/pc/k06.png', 'preset-run/s3/shido/07-before.png',
        'preset-run/s3/shido/08-before.png', 'sat-1212/344-after.png', 'sat-1212/352-before.png', 'diva/h6/b03.png', 'emulator/heart/k5.png']
NOT = ['gods-night/sd6.png', 'relic9/G8/b/g5.png', 'relic9/G8/b/z3.png', 'sat-1212/352-after.png', 'emulator/heart/c12.png',           # after the choice: no prompt
       'arena-1217/b4/w2.png', 'arena-1217/b5/w2.png', 'arena-1214/b1c/s0.png', 'arena-1215/b6/w1a.ref.raw', 'arena-1215/b3/w2a.ref.raw',   # the border of a shape shield (gold with gems, or silver)
       'sat-1212/097-cap.png', 'yz-1217/a1.png', 'relic-run/013.png', 'relic9/S7/b/d4.png']                                              # plain boards with the most red at the corners; the grid terrain


def points():
    import drag
    top, cell = drag.BOARD_TOP // 2, drag.CELL // 2
    return [(cell * c, top + cell * r) for r in range(1, 5) for c in range(1, 6)]


def paint(frame, name='gods-night/sd1.png'):
    """A copy of FRAME (540x1170) with the corners of the recorded frame NAME."""
    rows = json.loads((FOLDER / 'corners.json').read_text(encoding='utf-8'))
    sheet = cv2.imread(str(FOLDER / 'corners.png'))
    n, out, size = rows['open' if name in rows['open'] else 'not'].index(name) + (0 if name in rows['open'] else len(rows['open'])), frame.copy(), 2 * R + 1
    for i, (x, y) in enumerate(points()):
        w = min(x + R + 1, 540) - (x - R)
        out[y - R:y + R + 1, x - R:x - R + w] = sheet[n * size:(n + 1) * size, i * size:i * size + w]
    return out


def main():
    import replay118
    import wave_change
    size = 2 * R + 1
    names = OPEN + NOT
    sheet = np.zeros((len(names) * size, 20 * size, 3), np.uint8)
    for n, name in enumerate(names):
        frame = replay118.small(name)
        for i, (x, y) in enumerate(points()):
            sheet[n * size:(n + 1) * size, i * size:(i + 1) * size] = frame[y - R:y + R + 1, x - R:x + R + 1]
    FOLDER.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(FOLDER / 'corners.png'), sheet, [cv2.IMWRITE_PNG_COMPRESSION, 9])
    (FOLDER / 'corners.json').write_text(json.dumps(dict(open=OPEN, **{'not': NOT}), indent=0) + '\n', encoding='utf-8', newline='\n')
    cv2.imwrite(str(FOLDER / 'arena-mark.png'), replay118.small('arena-1217/b4/w2.png')[wave_change.ARENA_AT])


if __name__ == '__main__':
    sys.path.insert(0, str(HERE))
    main()
