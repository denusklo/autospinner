"""Issue #95: make fixtures/turn-today.png, the six plain runes at each of the 30 places of the board as the game draws them today (turn.today_atlas), from the recorded recorder frames (`*.raw`) of the
main folder. Read only there; no device.

    python make_today_atlas.py [--out FILE]        writes the picture and prints how often each one was seen (about 40 s)

At one place the game draws a plain rune the same every time, so the picture that most boards show IS the plain rune: a mark, a glow or a moving frame is never the most common one. The colour of a cell is
the one of the nearest picture of turn.atlas (a cell that is far from all of them is no plain rune of this look). Two cells count as equal without the top row (the tip of the rune above reaches into it)
and, in the bottom row of the board, without the band (turn.CELL_BOTTOM_BAND), as in turn.as_today. Look at the 180 pictures before you use a new file: each must be a plain rune of its colour.
"""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import replay93
import turn

NEAR = 6   # mean difference of the 15x15 pictures: a plain rune of today is at most 4 from the nearest picture of turn.atlas, a dimmed, marked or badge rune 7 and more
NOT_PLAYED = ('fake', 'eval', 'emulator', 'skill-task', 'bridge')   # folders without frames of the phone


def small(cell):
    return cv2.resize(cell, (15, 15), interpolation=cv2.INTER_AREA).astype(np.int16).ravel()


def digest(pixels):
    return hashlib.md5(pixels.tobytes()).digest()


def collect(shots):
    """({(name, place): Counter of the digests of the compared pixels}, {that digest: Counter of the digests of the whole cells}, {that digest: cell}, the number of different boards)."""
    plain = [(name, small(cell)) for name, cell in turn.atlas()[:-6]]
    names, near = [name for name, _ in plain], np.array([picture for _, picture in plain])
    seen, whole, cells, boards, known = {}, {}, {}, set(), {}
    for folder in sorted(shots.iterdir()):
        for path in sorted(folder.rglob('*.raw')) if folder.is_dir() and not folder.name.startswith(NOT_PLAYED) else ():
            if path.stat().st_size != drag.RAW_BYTES:
                continue
            board = drag.board(drag.raw_frame(path.read_bytes()))
            if digest(board) in boards:
                continue
            boards.add(digest(board))
            for place, cell in enumerate(turn.tiles(board)):
                key = digest(cell)
                if key not in known:
                    far = np.abs(near - small(cell)).mean(1)
                    known[key] = names[int(far.argmin())] if far.min() < NEAR else None
                if known[key]:
                    part = digest(cell[1:turn.CELL_BOTTOM_BAND if place >= 24 else 90])
                    seen.setdefault((known[key], place), Counter())[part] += 1
                    whole.setdefault(part, Counter())[key] += 1
                    cells.setdefault(key, cell.copy())
    return seen, whole, cells, len(boards)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', type=Path, default=HERE / 'fixtures/turn-today.png')
    a = p.parse_args()
    seen, whole, cells, boards = collect(replay93.SHOTS)
    rows, alike = [], []
    for letter in 'wfgldh':
        row = []
        for place in range(30):
            counts = seen[turn.NAMES[letter], place]
            part, count = counts.most_common(1)[0]
            row.append(cells[whole[part].most_common(1)[0][0]])
            alike.append((count, sum(counts.values())))
        rows += [np.hstack(row[n:n + 6]) for n in range(0, 30, 6)]
    cv2.imwrite(str(a.out), np.vstack(rows), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    print(f'{boards} different boards, {sum(n for _, n in alike)} plain cells, {sum(n for n, _ in alike)} equal the picture of their colour and place; the least seen picture: {min(alike)[0]} times')


if __name__ == '__main__':
    main()
