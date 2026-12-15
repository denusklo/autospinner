"""Build the fixtures of work order 90 from the recorded runs of the main folder (read only): python make_wo90_fixtures.py [--shots DIR]

fixtures/wo90/outline/   the reference frames of the six outline moves that the commander sent by hand on 2026-12-15 (arena battles 3, 4, 6, 7, 8, 9: 洛基 Light shape twice,
                         木法沙 Wood shape four times) as PNG, with the board rows that the commander typed (`.board`) and the plan log of the move (`.plan.txt`).
fixtures/wo90/wave/      `fingerprints.json`: the wave_change fingerprints (bars, enemy picture grid, counter crop) of recorded frames of the arena (arena-1215) and of a
                         stage with several bars (gods-night/b), each with the frame it came from and the label that the run gave it (which wave and bar it showed),
                         and four crops of the enemy panel (the rows 100 to 470 of the frame) for the end-to-end test of `fingerprint`.
No device access.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag  # noqa: E402
import screen  # noqa: E402
import wave_change  # noqa: E402

OUT = HERE / 'fixtures' / 'wo90'

OUTLINE = {
    # name: (folder under arena-1215/cmd, the defender, the text variant, what the run says)
    'b3w2': ('洛基', 'loose', '12-15 battle 3 wave 2, Light shape, side mark 6 COM (4 turns); outline complete (ABORT=puzzle_outline)'),
    'b4w2': ('洛基', 'loose', '12-15 battle 4 wave 2, Light shape, side mark 6 COM; outline complete'),
    'b6w1': ('木法沙', 'strict', '12-15 battle 6 wave 1, Wood shape; ABORT=puzzle_outline_uncertain'),
    'b7w1': ('木法沙', 'strict', '12-15 battle 7 wave 1, Wood shape; ABORT=puzzle_outline cells=4,10,16,22,28'),
    'b8w1': ('木法沙', 'strict', '12-15 battle 8 wave 1, Wood shape; the outline reads as ambiguous (puzzle_outline_uncertain)'),
    'b9w1': ('木法沙', 'strict', '12-15 battle 9 wave 1, Wood shape; the outline reads as ambiguous'),
    'b10w1': ('木法沙', 'strict', '12-15 battle 10 wave 1 (the seventh send): the outline reads as ambiguous AND the cell 3,2 is a badge of unsure colour (Badge?Heart/Light): the tool REFUSES this board, the commander typed the cell by eye'),
}

# (label, path under the shots folder, what the frame shows)
ARENA = [
    ('a-b3w1', 'arena-1215/b3/w1a.ref.raw', 'battle 3 wave 1 (鐵拐李), before its move'),
    ('a-b3w2', 'arena-1215/cmd/b3w2.ref.raw', 'battle 3 wave 2 (洛基), before its move'),
    ('a-b3w3', 'arena-1215/b3/w3a.ref.raw', 'battle 3 wave 3, before its move'),
    ('a-b3w4', 'arena-1215/b3/w4a.ref.raw', 'battle 3 wave 4, before its move'),
    ('a-b3w5', 'arena-1215/b3/w5a.ref.raw', 'battle 3 wave 5, before its move'),
    ('a-b6w1', 'arena-1215/cmd/b6w1.ref.raw', 'battle 6 wave 1 (木法沙)'),
    ('a-b6w2', 'arena-1215/b6/w2a.ref.raw', 'battle 6 wave 2 (毛倡妓)'),
    ('a-b6w5a', 'arena-1215/b6/w5a.ref.raw', 'battle 6 wave 5 (小桃), move 1'),
    ('a-b6w5b', 'arena-1215/b6/w5b.ref.raw', 'battle 6 wave 5, move 2 (the counter went down: the same enemy)'),
    ('a-b5w1e', 'arena-1215/b5/w1e.ref.raw', 'battle 5 wave 1 (莫比烏斯), the last move'),
    ('a-b5w2a', 'arena-1215/b5/w2a.ref.raw', 'battle 5 wave 2, move 1'),
    ('a-b5w2b', 'arena-1215/b5/w2b.ref.raw', 'battle 5 wave 2, move 2 (this move killed wave 2)'),
    ('a-b5w2c', 'arena-1215/b5/w2c.ref.raw', 'battle 5 wave 3 (the move that was sent without reading the wave)'),
    ('a-b5w2d', 'arena-1215/b5/w2d.ref.raw', 'battle 5 wave 3, the next move (same wave 3)'),
    ('a-b8w5a', 'arena-1215/b8/w5a.ref.raw', 'battle 8 wave 5 (小桃), move 1'),
    ('a-b8w5b', 'arena-1215/b8/w5ap.ref.raw', 'battle 8 wave 5, move 2'),
    ('a-b8w5c', 'arena-1215/b8/w5b.ref.raw', 'battle 8 wave 5, move 3'),
    ('a-b7w4a', 'arena-1215/b7/w4a.ref.raw', 'battle 7 wave 4 (肯), move 1: the bar is not readable (a glow over it)'),
    ('a-b7w4p', 'arena-1215/b7/w4ap.ref.raw', 'battle 7 wave 4, move 2'),
]
GODS = [(f'g-m{n}', f'gods-night/b/m{n}.ref.png', t) for n, t in [
    (31, 'wave 1 (two enemies)'), (33, 'wave 2'), (34, 'wave 3 bar 1'), (36, 'wave 3 bar 2 (the same enemy, a second bar)'), (37, 'wave 4 (three enemies)'),
    (39, 'wave 6 bar 1'), (40, 'wave 6 bar 2 (the same enemy)'), (41, 'wave 7 (two enemies)'), (42, 'wave 8'), (43, 'wave 9 bar 1')]]
CROPS = ['a-b3w1', 'a-b3w2', 'a-b6w5a', 'a-b6w5b']
# the icon of 毛倡妓 (a move-time rule) reads clear_all:l; the true 全消光盾 of the same tower family does not read at all: the enemy panel (rows 100 to 470) of the W2 frames
ICONS = [('mao-b6w2', 'arena-1215/b6/w2a.ref.raw'), ('mao-b10w2', 'arena-1215/b10/w2a.ref.raw'), ('lightshield-b2w2', 'arena-1215/b2/w2a.ref.raw')]


def load(shots, rel):
    path = shots / rel
    if path.suffix == '.raw':
        return drag.raw_frame(path.read_bytes())
    return screen.read_frame(path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--shots', type=Path, default=Path(os.environ.get('TOS_SHOTS') or Path('C:/Projects/autospinner/phone/screenshots')))
    a = p.parse_args()
    (OUT / 'outline').mkdir(parents=True, exist_ok=True)
    (OUT / 'wave').mkdir(parents=True, exist_ok=True)
    manifest = {}
    cmd = a.shots / 'arena-1215' / 'cmd'
    for name, (defender, variant, note) in OUTLINE.items():
        frame = drag.raw_frame((cmd / f'{name}.ref.raw').read_bytes())
        cv2.imwrite(str(OUT / 'outline' / f'{name}.png'), frame)
        (OUT / 'outline' / f'{name}.board').write_text((cmd / f'{name}.board').read_text(encoding='utf-8'), encoding='utf-8')
        (OUT / 'outline' / f'{name}.plan.txt').write_text((cmd / f'{name}.txt').read_text(encoding='utf-8', errors='replace'), encoding='utf-8')
        manifest[name] = dict(defender=defender, variant=variant, note=note, source=f'phone/screenshots/arena-1215/cmd/{name}.ref.raw (+ .board, .txt)')
    # a shocked rune (the Dark rune at 4,4 of arena battle 1 wave 3, 12-15, 米基利) for the negative test "an outline plus a shocked rune": the 90x90 cell cut from the reference frame of the hand send
    shocked = drag.raw_frame((a.shots / 'arena-1214' / 'cmd' / 'a15b1w3.ref.raw').read_bytes())
    top = drag.BOARD_TOP // 2
    cv2.imwrite(str(OUT / 'outline' / 'shocked-cell.png'), shocked[top + 90 * 4:top + 90 * 5, 90 * 4:90 * 5])
    (OUT / 'outline' / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    prints, frames = {}, {}
    for label, rel, what in ARENA + GODS:
        frame = load(a.shots, rel)
        prints[label] = dict(source='phone/screenshots/' + rel, shows=what, fingerprint=wave_change.fingerprint(frame))
        frames[label] = frame
    for label in CROPS:
        cv2.imwrite(str(OUT / 'wave' / f'{label}.png'), frames[label][100:470])
    (OUT / 'review').mkdir(exist_ok=True)   # review 90 round 1: a strict shape (弦力熊 ‧ 雲陽) with the side mark of 7 combos; its icon reads unknown with no flags
    cv2.imwrite(str(OUT / 'review' / 'c1w5.png'), drag.raw_frame((a.shots / 'arena-1214' / 'cmd' / 'c1w5.ref.raw').read_bytes()))
    (OUT / 'shocked').mkdir(exist_ok=True)   # item 4: the two hand sends of 12-15 with a shocked Dark rune (battle 1 wave 3 at 4,4; battle 2 wave 3 at 4,2) and the commander's routes
    gates = {'a15b1w3': 'drag-gate-1797335160243909400.raw', 'a15b2w3': 'drag-gate-1797336275213687000.raw'}   # the gate captures of the two sends: the shock look is bright enough there (0.31, 0.26), on the reference frames it is not (0.22, 0.25)
    for label in ('a15b1w3', 'a15b2w3'):
        cv2.imwrite(str(OUT / 'shocked' / f'{label}-gate.png'), drag.raw_frame((a.shots / 'arena-1214' / 'cmd' / gates[label]).read_bytes()))
        cv2.imwrite(str(OUT / 'shocked' / f'{label}.png'), drag.raw_frame((a.shots / 'arena-1214' / 'cmd' / f'{label}.ref.raw').read_bytes()))
        (OUT / 'shocked' / f'{label}.route.txt').write_text((a.shots / 'arena-1214' / 'cmd' / f'{label}.txt').read_text(encoding='utf-8'), encoding='utf-8')
    (OUT / 'defender').mkdir(exist_ok=True)
    for label, rel in ICONS:
        cv2.imwrite(str(OUT / 'defender' / f'{label}.png'), load(a.shots, rel)[100:470])
    (OUT / 'wave' / 'fingerprints.json').write_text(json.dumps(prints, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('written', OUT)


if __name__ == '__main__':
    main()
