"""Work order 166: make the two small fixtures of the skull rule (turn.skull_rule) from the recorded frames of the main folder. Read only there; no device. Crops of 90x90 pixels, no HUD.

    python make_wo166_fixtures.py [--out DIR]

  turn-enhanced.png       the six ENHANCED runes (w f g l d h) without a badge, a skull or the green grid. turn.enhanced_atlas compares a rune with a skull with them
  wo166/skull-runes.png   recorded runes with a Pandora skull, one beside the other, in the order of SKULLS: enhanced ones, ones with an eye badge, and ones with ANOTHER mark (the tests: these stop)
"""
import argparse
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import grid_board
import marks
import replay93

SHOTS = replay93.SHOTS
RUNS = 'tailscale-test-20261225/runs/'
ENHANCED = (('w', RUNS + '20261225-232710-6605/t014.ref.raw', (3, 3)), ('f', RUNS + '20261225-232710-6605/t009.ref.raw', (0, 0)), ('g', 'demo204-20261206-105627/drag-gate-1796526946020947900.raw', (3, 3)),
            ('l', 'gods-night/b/st12.ref.raw', (2, 2)), ('d', 'arena-t1/c3x.ref.raw', (4, 3)), ('h', RUNS + '20261225-232710-6605/t011.ref.raw', (5, 1)))
# (name, the colour of the rune as it was read by eye, the look, the frame, the cell). The look `enhanced` or `badge`: the planning side takes it; every other look has another mark: it stops.
SKULLS = (
    ('heart', 'h', 'enhanced', RUNS + '20261226-155227-4504/t002.ref.raw', (0, 0)),              # the battle of 2026-12-26; the reader says Heart+
    ('water', 'w', 'enhanced', RUNS + '20261226-160002-ba23/t007.ref.raw', (0, 2)),
    ('fire', 'f', 'enhanced', RUNS + '20261226-160807-7329/t004.ref.raw', (0, 3)),
    ('wood', 'g', 'enhanced', 'arena-task/run9/d2.ref.raw', (0, 0)),
    ('badge on an enhanced Water', 'w', 'badge', 'relic-run/drag-gate-1796840070309569400.raw', (0, 0)),
    ('badge on a plain Dark', 'd', 'badge', 'onward-20261206-015529/drag-gate-1796493991901786700.raw', (5, 3)),
    ('glass shield', 'd', 'shield and badge', 'onward-20261206-015529/b1-fresh.png', (5, 1)),
    ('lock glow', 'g', 'lock', 'arena-t1/v2.ref.raw', (0, 0)),
    ('lock glow, dimmer', 'g', 'lock', 'arena-t1/v2c.ref.raw', (0, 0)),
    ('ice', 'f', 'ice', 'relics-20261204-1121/rank1/drag-gate-1796357607807640300.raw', (5, 0)),
    ('weathered Light', 'l', 'weathered', 'relics-20261204-1121/rank1/drag-gate-1796358079307643400.raw', (0, 2)),
    ('weathered Water', 'w', 'weathered', 'stamina2-20261203-230904/drag-gate-1796311734909900700.raw', (5, 4)),
    ('thorn on a Light', 'l', 'thorn and badge', 'high2-20261206-022814/drag-gate-1796496939581248000.raw', (0, 4)),
    ('thorn on an enhanced Heart', 'h', 'thorn and badge', 'relic-run/drag-gate-1796841311648139700.raw', (0, 0)),
    ('dark screen', 'w', 'dim', 'demo204-20261206-105627/a2.png', (5, 1)),
)


def cell_of(name, cell):
    """The 90x90 picture of CELL on the recorded frame NAME, without the green grid when it is there."""
    data = (SHOTS / name).read_bytes()
    frame = drag.raw_frame(data) if name.endswith('.raw') else cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    frame = grid_board.look(frame).frame if grid_board.seen(frame) else frame
    return marks.cell_of(marks.board(frame), *cell).copy()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, default=HERE / 'fixtures')
    args = parser.parse_args(argv)
    if SHOTS is None:
        raise SystemExit('the recordings of the main folder are not here')
    (args.out / 'wo166').mkdir(parents=True, exist_ok=True)
    for name, cells in (('turn-enhanced.png', [cell_of(frame, cell) for _, frame, cell in ENHANCED]), ('wo166/skull-runes.png', [cell_of(frame, cell) for _, _, _, frame, cell in SKULLS])):
        cv2.imwrite(str(args.out / name), np.hstack(cells), [cv2.IMWRITE_PNG_COMPRESSION, 9])
        print(name, len(cells), 'cells')


if __name__ == '__main__':
    main()
