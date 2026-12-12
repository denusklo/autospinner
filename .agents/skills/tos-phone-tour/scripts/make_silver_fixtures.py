"""Work order 80: cut the pixels that phone/puzzle-outline.js reads for the SILVER rail from recorded 1080x2340 captures into
phone/fixtures/puzzle-outline/silver-rgb.json (read by phone/test-puzzle-outline.js; the test needs no recording).

Usage: make_silver_fixtures.py [--shots PATH]     (the recordings are read from the main folder, read only)

The coordinates are the ones that silverOutline reads (puzzle-outline.js): for the 5 inner horizontal border lines and the 6 columns, the 4 anchors
(x + 40, 60, 120, 140) and the 21 pixels across the line (y - 10 .. y + 10); for the 7 vertical lines and the 5 rows, the 4 anchors (y + 40, ...) and the
21 pixels across (x - 10 .. x + 10, only those inside the screen). The lower border of the board is not read (it is the metal frame of the board).
"""
import argparse
import base64
import json
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[3] / 'phone' / 'fixtures' / 'puzzle-outline' / 'silver-rgb.json'
BOARD_TOP, CELL, ANCHORS, HALF = 1240, 180, (40, 60, 120, 140), 10
ROWS, COLUMNS = 5, 6

# name -> (frame under the recordings, expected mask as (column, row) cells or None for `no outline`, why)
CASES = {
    'sat-b1w3-skull-corner': ('sat-1212/b1/w3-full.png', [(3, 2), (3, 3), (3, 4), (4, 4), (5, 4)], 'battle 1 wave 3: five cells, the shape touches the bottom and the right border; a Pandora skull lies over the corner'),
    'sat-b2w4-top': ('sat-1212/b2/w4-full.png', [(1, 0), (2, 0), (3, 0), (0, 1), (1, 1), (2, 1)], 'battle 2 wave 4: six cells along the top border'),
    'sat-b4w5-row': ('sat-1212/b4/w5-full.png', [(c, 0) for c in range(6)], 'battle 4 wave 5: the whole top row (the rail runs along the screen borders)'),
    'arena1209-b1w3-skull-corner': ('arena-1209/t3.png', [(3, 1), (4, 1), (5, 1), (5, 2), (5, 3)], 'arena-1209 battle 1 wave 3: five cells at the right border, a skull in the corner'),
    'arena1209-b2w3': ('arena-1209/u2.png', [(4, 1), (2, 2), (3, 2), (4, 2), (4, 3)], 'arena-1209 battle 2 wave 3'),
    'arena1209-b3w3': ('arena-1209/v2.png', [(2, 0), (2, 1), (3, 1), (4, 1), (2, 2)], 'arena-1209 battle 3 wave 3'),
    'dec07-b3-row': ('arena-dec07-0052/b3/t4-puzzle.png', [(c, 0) for c in range(6)], '高階 arena, battle 3: the top row'),
    'dec07-b4': ('arena-dec07-0052/b4/t4-puzzle.png', [(4, 0), (4, 1), (2, 2), (3, 2), (4, 2)], '高階 arena, battle 4'),
    'negative-sat-b3w1': ('sat-1212/109-cap.png', None, 'a plain wave'),
    'negative-pandora-ice': ('pandora-20261204-002729/start.png', None, 'iced runes (white and silver crystals) over the board'),
    'negative-editor-screen': ('emulator/tour2/h05.png', None, 'the stage editor: UI frames with 5 silver edges'),
}


def coordinates():
    points = []
    for row_edge in range(ROWS):
        y = BOARD_TOP + row_edge * CELL
        for column in range(COLUMNS):
            for anchor in ANCHORS:
                points += [(column * CELL + anchor, y + k) for k in range(-HALF, HALF + 1)]
    for row in range(ROWS):
        y = BOARD_TOP + row * CELL
        for column_edge in range(COLUMNS + 1):
            for anchor in ANCHORS:
                points += [(column_edge * CELL + k, y + anchor) for k in range(-HALF, HALF + 1) if 0 <= column_edge * CELL + k < 1080]
    return points


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--shots')
    a = p.parse_args(argv)
    import replay_session as rs
    root = Path(a.shots) if a.shots else (rs.use_main_folder_data() or rs.data_root())
    points = coordinates()
    cases = []
    for name, (rel, mask, why) in CASES.items():
        image = cv2.imread(str(root / rel), cv2.IMREAD_COLOR)
        if image is None or image.shape[:2] != (2340, 1080):
            raise SystemExit(f'{name}: {rel} is not a 1080x2340 capture')
        rgb = bytes(v for x, y in points for v in image[y, x][::-1])
        cases.append(dict(name=name, source=rel, why=why, expected=None if mask is None else sorted(c[1] * COLUMNS + c[0] for c in mask),
                          rgb=base64.b64encode(rgb).decode()))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(version=1, points=len(points), cases=cases), ensure_ascii=False), encoding='utf-8')
    print(f'{len(cases)} cases, {len(points)} points each, {OUT.stat().st_size} bytes: {OUT}')


if __name__ == '__main__':
    main()
