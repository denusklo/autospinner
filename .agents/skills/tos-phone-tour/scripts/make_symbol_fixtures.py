"""Build fixtures/symbols/bw-cells.npz, dragon-badge.npz and (work order 103) glow-cells.npz from the recorded boards of 2026-12-17 (work order 96, items 3 and 4). Needs the main folder's phone/screenshots (TOS_SHOTS).

  python make_symbol_fixtures.py            writes both files

bw-cells.npz: the 60x60 grey centres of the 90 cells of three black-and-white boards (幽閉空間, 第二間章 第一話 BOSS 比夫隆; the operator typed them, the commander checked every cell on a
full-size capture): story-1217 b1.ref.png (b1.board), b2.png (b2.board), b3c.png (b3.board: after 劍骨熔毀, dragon-enhanced, glowing, Light and Heart only); `board` says which board a cell came from.
dragon-badge.npz: the emblem of the dragon badge (a white dragon head on a dark disc with a gold ring, upper right of each cell of a dragon-enhanced rune), the inner 22x22 grey pixels, from m1c.png cell 1,0 (the colour board
after 純真狩獵).
"""
import os
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import shock_colour
import symbol_runes

SHOTS = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots')
S = SHOTS / 'story-1217'
BOARDS = (('b1', 'b1.ref.png', 'b1.board'), ('b2', 'b2.png', 'b2.board'), ('b3', 'b3c.png', 'b3.board'))


def board_rows(path):
    return [line.split() for line in path.read_text().splitlines() if line.strip()][:5]


def main():
    cells, labels, boards = [], [], []
    for name, image, board in BOARDS:
        frame = shock_colour.load(S / image)
        rows = board_rows(S / board)
        for y in range(5):
            for x in range(6):
                cells.append(symbol_runes.crop(marks.cell_of(marks.board(frame), x, y)))
                labels.append(rows[y][x])
                boards.append(name)
    out = HERE / 'fixtures/symbols'
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / 'bw-cells.npz', cells=np.array(cells, np.uint8), labels=np.array(labels), board=np.array(boards))
    m1c = shock_colour.load(S / 'm1c.png')
    gray = cv2.cvtColor(marks.cell_of(marks.board(m1c), 1, 0), cv2.COLOR_BGR2GRAY)
    np.savez_compressed(out / 'dragon-badge.npz', template=gray[12:34, 58:80].astype(np.uint8))
    # work order 103: the glow boards, 90x90 colour cells of three captures of the fixed board of 12-17 (three glow phases: m1c, m1.ref.raw, e2; 30 cells each) and two cells of the Light/Heart board
    # (b5.ref.png: a Light and a Heart); round 2: the Dark at 0,4 of o24.ref.png (a position bracket on a glow Dark: the plain symbol names Dark, the pair rule says no), labelled by the typed boards that the commander checked (m1i.board; the Light/Heart board: columns 0 and 5 Light, columns 1 to 4 Heart, b3.board)
    glow, glabels, gnames, gx, gy = [], [], [], [], []
    fixed, lh = board_rows(S / 'm1i.board'), board_rows(S / 'b3.board')
    for name, image, rows, only in (('m1c', 'm1c.png', fixed, None), ('m1', 'm1.ref.raw', fixed, None), ('e2', 'e2.png', fixed, None), ('b5', 'b5.ref.png', lh, {(0, 0), (1, 0)}), ('o24', 'o24.ref.png', fixed, {(0, 4)})):
        frame = shock_colour.load(S / image)
        for y in range(5):
            for x in range(6):
                if only is not None and (x, y) not in only:
                    continue
                glow.append(marks.cell_of(marks.board(frame), x, y))
                glabels.append(rows[y][x])
                gnames.append(name)
                gx.append(x)
                gy.append(y)
    np.savez_compressed(out / 'glow-cells.npz', cells=np.array(glow, np.uint8), labels=np.array(glabels), board=np.array(gnames), x=np.array(gx), y=np.array(gy))
    print('written', out)


if __name__ == '__main__':
    main()
