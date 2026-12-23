"""Build the fixtures of work order 119 from the recorded runs of the main folder (read only): python make_wo119_fixtures.py [--shots DIR]

fixtures/wo119/outline/  the seven outline sends of 2026-12-14 (six waves; team 1-28). Two crops of each reference frame (540x1170): NAME.png is the board with its border (rows
                         619 to 1077) and NAME-icon.png is the icon slot and the strip at the left edge (rows 225 to 399, columns 0 to 199). No HP, no names, no other HUD.
                         `manifest.json`: the rows that the commander typed, the plan that was sent and its options, the result.
No device access.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag  # noqa: E402

OUT = HERE / 'fixtures' / 'wo119' / 'outline'
BOARD = (619, 1078)          # rows of the board crop in the 540x1170 frame
ICON = (225, 400, 0, 200)    # rows and columns of the icon crop
SENDS = {
    # name: (wave, defender, variant, colour of the shape, solver options that give the same plan, what the outline reader says, result)
    'b1w1': ('night battle 1 wave 1', '林黛玉', 'loose', 'Fire', ['--first-combos=5+', '--max-moves=30'], 'complete', 'dead'),
    'b4w1': ('night battle 4 wave 1', '洛基', 'loose', 'Light', ['--first-combos=6', '--max-moves=32'], 'complete', 'dead'),
    'b5w1': ('night battle 5 wave 1', '洛基', 'loose', 'Light', ['--first-combos=7', '--max-moves=32'], 'complete', 'dead'),
    'c1w5b': ('afternoon battle 1 wave 5, move 1', '雲陽', 'strict', 'Wood', ['--first-combos=6', '--max-moves=32'], 'uncertain', 'no damage'),
    'c1w5c': ('afternoon battle 1 wave 5, move 2', '雲陽', 'strict', 'Wood', ['--total-combos=7+', '--max-moves=32'], 'uncertain', 'dead'),
    'c3w3': ('afternoon battle 3 wave 3', '渡我被身子', 'loose', 'Dark', ['--first-combos=6', '--max-moves=32'], 'complete', 'dead'),
    'c5w5': ('afternoon battle 5 wave 5', '姬臣', 'strict', 'Light', ['--total-combos=7+', '--max-moves=32'], 'uncertain', 'dead'),
}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--shots', type=Path, default=Path(os.environ.get('TOS_SHOTS') or Path('C:/Projects/autospinner/phone/screenshots')))
    cmd = p.parse_args().shots / 'arena-1214' / 'cmd'
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, (wave, defender, variant, colour, options, seen, result) in SENDS.items():
        frame = drag.raw_frame((cmd / f'{name}.ref.raw').read_bytes())
        cv2.imwrite(str(OUT / f'{name}.png'), frame[BOARD[0]:BOARD[1]])
        cv2.imwrite(str(OUT / f'{name}-icon.png'), frame[ICON[0]:ICON[1], ICON[2]:ICON[3]])
        plan = (cmd / f'{name}.txt').read_text(encoding='utf-8', errors='replace')
        line = lambda key: re.search(rf'^\[TOS\] {key}=(.*)$', plan, re.M)[1].strip()   # noqa: E731
        first, combos = map(int, re.search(r'^\[TOS\] SOLVE .*?\bfirst=(\d+) .*?\bcombos=(\d+)', plan, re.M).groups())
        manifest[name] = dict(wave=wave, defender=defender, variant=variant, shape_colour=colour, options=options, seen=seen, result=result, first=first, combos=combos,
                              board=[''.join(r.split()) for r in (cmd / f'{name}.board').read_text(encoding='utf-8').splitlines() if r.strip()],
                              path=line('PATH'), first_wave_cleared=line('FIRST_WAVE_CLEARED'), after=[line(f'BOARD_AFTER_ROW{y}') for y in range(5)],
                              source=f'phone/screenshots/arena-1214/cmd/{name}.ref.raw (+ .board, .txt, -after.png)')
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    print('written', OUT)


if __name__ == '__main__':
    main()
