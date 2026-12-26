"""Work order 104 round 2: small cell crops (90x90, the rune only: no HUD, no name, no number) of the recorded overlay boards, so that the core rules of overlay_read.py and of the
gate are tested without the recordings of the main folder. Run once with the main folder's recordings; the result is fixtures/overlay104/cells.npz (tracked)."""
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import overlay_read
import replay93

S = replay93.SHOTS
B = S / 'gods-night' / 'b'
OUT = HERE / 'fixtures' / 'overlay104' / 'cells.npz'


def cell(path, x, y):
    return np.ascontiguousarray(marks.cell_of(marks.board(replay93.frame_of(path)), x, y))


def main():
    grid = replay93.frame_of(B / 'cd368.ref.raw')
    out, names = [], []
    readings = overlay_read.read_board(grid)
    for letter in overlay_read.COLOURS:   # one plain rune of each colour under the grid, read by hue and symbol
        c = next(c for c in sorted(readings, key=lambda c: (c[1], c[0])) if readings[c].how == 'hue+symbol' and readings[c].letter == letter)
        out.append(cell(B / 'cd368.ref.raw', *c)); names.append('plain_' + letter)
    for name, path, xy in (('shield_ordinary', B / 'cd390.ref.raw', (2, 0)), ('shield_enhanced_heart', B / 'drag-gate-1797304565450606100.post.raw', (0, 0)),
                           ('noentry_water', S / 'preset-run' / 's4' / 'p2a.ref.raw', (5, 2)), ('frost_heart_symbol_a', B / 'cd375.ref.raw', (5, 2)), ('frost_heart_symbol_b', B / 'cd375.ref.raw', (3, 3)),
                           ('flames_hidden', B / 'cd391.ref.raw', (0, 2)), ('shocked_water', B / 'm32.ref.png', (4, 0))):   # `shocked_water` is a shocked LIGHT (review 104): the name in the file stays
        out.append(cell(path, *xy)); names.append(name)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, cells=np.stack(out), names=np.array(names))
    print(OUT, OUT.stat().st_size, names)


if __name__ == '__main__':
    main()
