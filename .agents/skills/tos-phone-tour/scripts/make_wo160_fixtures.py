"""Work order 160: cut the fixtures of test_wo160_owner.py from the recordings of the main folder (local, git-ignored). Single cells of 90x90 pixels only: no HUD, no names, no numbers.

    python make_wo160_fixtures.py        writes fixtures/wo160/cells.png (one strip) and cells.json (tracked; run it again only when a source frame is replaced)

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


def main():
    import replay93
    shots = replay93.SHOTS
    if shots is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    OUT.mkdir(parents=True, exist_ok=True)
    strip, meta = [], []
    for name, (path, (x, y), letter, mark) in CELLS.items():
        frame = replay93.frame_of(shots / path)
        frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame
        strip.append(frame[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90])
        meta.append(dict(name=name, letter=letter, mark=mark, source=f'{path} {x},{y}'))
    cv2.imwrite(str(OUT / 'cells.png'), np.hstack(strip))
    (OUT / 'cells.json').write_text('[\n' + ',\n'.join(json.dumps(m) for m in meta) + '\n]\n', encoding='utf-8')
    print(f'{len(strip)} cells written to {OUT}')


if __name__ == '__main__':
    main()
