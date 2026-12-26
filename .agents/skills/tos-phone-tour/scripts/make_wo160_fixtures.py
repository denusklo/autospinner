"""Work order 160: cut the fixtures of test_wo160_owner.py from the recordings of the main folder (local, git-ignored). Single cells of 90x90 pixels only: no HUD, no names, no numbers.

    python make_wo160_fixtures.py        writes fixtures/wo160/cells.png (one strip) and cells.json, looks.png and frozen.png with frozen.json (tracked; run it again only when a source frame is replaced)

looks.png is no test picture alone: owner_cells.look_of reads it (the looks that are known as harmless; one row for each look, the columns w f g l d h).

fixtures/wo160/truth.json is no output of this script: it is the truth of the 99 recorded planning frames of order 136 (61 boards), typed by eye in work order 160 (see replay160.py).
"""
import json
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE / 'fixtures' / 'wo160'
G = 'gods-night/b'
# name -> (file of the main folder, cell, the letter that I see, the mark on it that I see)
CELLS = {
    'weathered-water': ('arena-run-20261203-193524/b4/fire-ref.png', (5, 2), 'w', 'weathered'),
    'weathered-wood': ('arena-run-20261203-192938/fire-ref.png', (5, 1), 'g', 'weathered'),
    'weathered-dark': ('relics-20261204-1121/rank1/w7-ref.png', (2, 0), 'd', 'weathered'),
    'weathered-heart': ('stamina2-20261203-230904/w2a-ref.png', (4, 2), 'h', 'weathered'),
    'skull-water': ('relic-run/w49.ref.raw', (0, 0), 'w', 'skull'),
    'skull-heart': ('relic-run/w6a.ref.raw', (0, 0), 'h', 'skull'),
    'glass-heart': (f'{G}/m51.ref.png', (2, 2), 'h', 'shield'),
    'curse-dark': (f'{G}/cd303.ref.raw', (2, 0), 'd', 'curse'),
    'fire-dark': (f'{G}/cd390.ref.raw', (0, 0), 'd', 'fire'),
    'bomb-dark': (f'{G}/st10.ref.raw', (2, 1), 'd', 'bomb'),
    'thorn-water': ('high2-20261206-022814/w6.png', (0, 0), 'w', 'thorn'),
    'frozen': ('relics-20261204-1121/rank1/w4-ref.png', (1, 2), '?', 'frozen'),
    'noentry-light': (f'{G}/cd144.ref.raw', (1, 0), 'l', 'no-entry sign (orange)'),
    'glow-light': ('high2-20261206-022814/afterw2.png', (4, 1), 'l', 'a burning glow'),
    'badge-heart': ('arena-1217/b1/w1.ref.raw', (2, 1), 'h', ''),
    'dragon-water': (f'{G}/st6.ref.raw', (1, 4), 'w', ''),
}

# the looks that play as their colour, each without a badge: one recorded cell for each look and colour covers all the others (owner_cells.look_of has the numbers)
LOOKS = {
    'plain': dict(w=('arena-run-20261203-192938/fire-ref.png', (4, 2)), f=('arena-run-20261203-192938/fire-ref.png', (3, 3)), g=('arena-run-20261203-193524/b3/fire-ref.png', (3, 2)),
                  l=('arena-run-20261203-193524/b3/fire-ref.png', (2, 2)), d=('arena-run-20261203-192938/fire-ref.png', (4, 4)), h=('arena-run-20261203-192938/fire-ref.png', (1, 4))),
    'enhanced': dict(w=('arena-t1/g3.ref.raw', (2, 1)), f=('arena-run-20261203-192938/fire-ref.png', (0, 2)), g=('arena-run-20261203-193524/b4/fire-ref.png', (3, 1)),
                     l=('relics-20261204-1121/rank1/w4-ref.png', (3, 0)), d=(f'{G}/st6.ref.raw', (4, 4)), h=(f'{G}/m90.ref.png', (2, 0))),
    'weathered': dict(w=('stamina2-20261203-230904/w2a-ref.png', (0, 4)), f=('relics-20261204-1121/rank1/w7-ref.png', (5, 0)), g=('arena-run-20261203-192938/fire-ref.png', (5, 1)),
                      l=('stamina2-20261203-230904/w2a-ref.png', (4, 4)), d=('relics-20261204-1121/rank1/w7-ref.png', (2, 0)), h=('stamina2-20261203-230904/w2a-ref.png', (1, 4))),
}
# every recorded frozen rune (the crystal is blue and white, or pink: a Heart): file -> {cell: its colour, from the typed plans and the logs of the runs}
FROZEN = {
    'stamina2-20261203-230904/all7a-ref.png': {(1, 2): 'h', (1, 3): 'h', (2, 3): 'h', (3, 3): 'h', (5, 3): 'h', (0, 4): 'h'},
    'stamina2-20261203-230904/bar2turn1-ref.png': {(1, 2): 'h', (1, 3): 'h', (2, 3): 'h', (3, 3): 'h', (5, 3): 'h', (0, 4): 'h'},
    'pandora-20261204-002729/box1-ref.png': {(1, 2): 'h', (1, 3): 'h', (2, 3): 'h', (3, 3): 'h', (5, 3): 'h', (0, 4): 'h'},
    'relics-20261204-1121/rank1/w4-ref.png': {(1, 2): 'd', (1, 3): 'h', (5, 3): 'g', (0, 4): 'h', (1, 4): 'w', (3, 4): 'l', (4, 4): 'f', (5, 4): 'l'},
    'stamina2-20261203-230904/bar1turn1-ref.png': {(1, 0): 'h', (2, 0): 'h', (5, 0): 'h', (1, 1): 'h', (3, 2): 'h', (0, 4): 'h'},
}


def cut(shots, path, cell):
    import replay93
    frame, (x, y) = replay93.frame_of(shots / path), cell
    frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame
    return frame[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90]


def main():
    import replay93
    shots = replay93.SHOTS
    if shots is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    OUT.mkdir(parents=True, exist_ok=True)
    strip, meta = [], []
    for name, (path, (x, y), letter, mark) in CELLS.items():
        strip.append(cut(shots, path, (x, y)))
        meta.append(dict(name=name, letter=letter, mark=mark, source=f'{path} {x},{y}'))
    cv2.imwrite(str(OUT / 'cells.png'), np.hstack(strip))
    (OUT / 'cells.json').write_text('[\n' + ',\n'.join(json.dumps(m) for m in meta) + '\n]\n', encoding='utf-8')
    cv2.imwrite(str(OUT / 'looks.png'), np.vstack([np.hstack([cut(shots, *row[letter]) for letter in 'wfgldh']) for row in LOOKS.values()]))
    kept, told = [], []   # the same pixels are kept once
    for path, cells in FROZEN.items():
        for cell, letter in cells.items():
            picture = cut(shots, path, cell)
            same = next((n for n, other in enumerate(kept) if np.array_equal(picture, other)), None)
            if same is None:
                kept.append(picture)
            told.append(dict(picture=len(kept) - 1 if same is None else same, letter=letter, source=f'{path} {cell[0]},{cell[1]}'))
    cv2.imwrite(str(OUT / 'frozen.png'), np.hstack(kept))
    (OUT / 'frozen.json').write_text('[\n' + ',\n'.join(json.dumps(m) for m in told) + '\n]\n', encoding='utf-8')
    print(f'{len(strip)} cells, {len(LOOKS) * 6} looks and {len(kept)} pictures of {len(told)} frozen runes written to {OUT}')


if __name__ == '__main__':
    main()
