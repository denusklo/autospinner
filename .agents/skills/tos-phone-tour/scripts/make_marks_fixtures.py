"""Regenerate the small fixtures of work order 42 from the saved screenshots (needs phone/screenshots).

fixtures/marks/w5-board.png, w4t-board.png   board rows of two 始終盾 frames (GO, END, Pandora skulls)
fixtures/arena-t1-board.png (+ labels)        board of the new install (arena-t1, after the reinstall)
fixtures/arena-scene/*.png                    6x6 block means of the enemy and party panels (same defender, new install;
                                              two different defenders, old install)
Run:  .venv/Scripts/python .agents/skills/tos-phone-tour/scripts/make_marks_fixtures.py
"""
import glob
import re
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag  # noqa: E402
import turn  # noqa: E402

SHOTS = HERE.parents[3]/'phone/screenshots'


def load(path):
    image = cv2.imread(str(path))
    return cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA) if image.shape[:2] == (2340, 1080) else image


def save(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    assert cv2.imwrite(str(path), image, [cv2.IMWRITE_PNG_COMPRESSION, 9])


def blocks(panel, k=6):
    h, w = panel.shape[0]//k*k, panel.shape[1]//k*k
    return cv2.resize(panel[:h, :w], (w//k, h//k), interpolation=cv2.INTER_AREA)


def main():
    save(HERE/'fixtures/marks/w5-board.png', load(SHOTS/'arena-t1/w5.png')[620:1070])
    save(HERE/'fixtures/marks/w4t-board.png', load(SHOTS/'onward-20261206-015529/w4t.png')[620:1070])
    arena = SHOTS/'arena-t1'
    frame = drag.raw_frame((arena/'t1.ref.raw').read_bytes())
    save(HERE/'fixtures/arena-t1-board.png', drag.board(frame))
    labels = []
    for line in (arena/'t1.log').read_text().splitlines():
        m = re.match(r'\[TOS\] BOARD_ROW\d=(.*)', line)
        if m:
            labels += m[1].split(',')
    (HERE/'fixtures/arena-t1-labels.txt').write_text(' '.join(labels) + '\n')
    same = (turn.read_ref(arena/'w1-ref.png'), turn.screen.read_frame(Path(glob.glob(str(arena/'turn-loop-*/turn-001.png'))[0])))
    old = SHOTS/'arena-dec07-0052'
    other = [load(sorted(glob.glob(str(old/b/'t*-ref.png')))[0]) for b in ('b2', 'b4')]
    for name, frames in (('same-a', same[0]), ('same-b', same[1]), ('other-a', other[0]), ('other-b', other[1])):
        save(HERE/'fixtures/arena-scene'/f'{name}-enemy.png', blocks(frames[120:503]))
        save(HERE/'fixtures/arena-scene'/f'{name}-party.png', blocks(frames[503:596]))


def main44():
    """Work order 44: no-entry sign (r-u1), lock glow (v2-now), GO/END frame b-now, and the no-entry V template."""
    arena = SHOTS/'arena-t1'
    for name, src in (('r-u1', 'r-u1.png'), ('v2', 'v2-now.png'), ('b-now', 'b-now.png')):
        save(HERE/'fixtures/marks'/f'{name}-board.png', load(arena/src)[620:1070])
    b = load(arena/'r-u1.png')[620:1070]
    cells = [cv2.cvtColor(b[90*y:90*y+90, 90*x:90*x+90], cv2.COLOR_BGR2HSV)[..., 2] for x, y in
             [(2, 0), (3, 1), (4, 1), (2, 2), (0, 3), (5, 3), (2, 4), (3, 4)]]
    save(HERE/'fixtures/marks/noentry.png', np.median(np.stack(cells), axis=0).astype(np.uint8)[10:80, 10:80])


if __name__ == '__main__':
    main44() if sys.argv[1:] == ['44'] else main()
