"""Issue #93: the fixtures of the scene rule of the free custom stage (turn.preview_scene), from the recorded captures of the main folder.

    python make_preview_scene.py PAIRS.json     writes fixtures/issue93/enemies.png and pairs.json

enemies.png  four pieces of 540x1170 captures side by side, each the box turn.PREVIEW_ENEMY (240x205 px, the enemy and his HP bar; no number, no name): the planning picture and the picture before the touch of one
             recorded move, another enemy of the free stage, and an enemy that dissolves.
pairs.json   the recorded pairs (folder, planning picture, picture before the touch) on which the key of the free stage is bright on both, and one picture of each other look of the enemy.
             PAIRS.json: a list of [folder, planning picture, picture before the touch] below phone/screenshots; a pair without the bright key is left out.
"""
import json
from pathlib import Path
import sys

import cv2
import numpy as np

import replay133
import screen
import turn

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'fixtures' / 'issue93'
PIECES = ('dmg-1218/n9.ref.raw', 'dmg-1218/drag-gate-1797709501082375400.raw', 'bridge/20261225-150058-f4de/t020.ref.raw', 'gods-night/b/drag-gate-1797306454894168400.raw')
OTHERS = {'another enemy': ['bridge/20261225-150058-f4de/t020.ref.raw', 'session-20261225/1.11/new-enemy-t020.ref.raw', 'gods-night/b/drag-gate-1797306834788454200.raw'],
          'he dissolves': ['gods-night/b/drag-gate-1797306454894168400.raw']}
NO_MOVE = {'session-20261225/2.0/a1-end.png': 'the popup of the enemy (long press)', 'phone-heart/s0.png': 'a skill dialog', 'phone-heart/s1.png': 'the choice of a column', 'phone-heart/e0.png': 'the banner of a wave',
           'emulator/tour3/c29.png': 'the loading panel', 'gods-night/b/drag-gate-1797305185155155900.post.raw': 'GAME OVER'}


def picture(root, name):
    """A recorded capture as the tools see it (540x1170, BGR)."""
    if name.endswith('.raw'):
        return turn.drag.raw_frame((root / name).read_bytes())
    return cv2.resize(cv2.imread(str(root / name)), (540, 1170), interpolation=cv2.INTER_AREA)


def main():
    root = replay133.shots()
    y, Y, x, X = turn.PREVIEW_ENEMY
    FOLDER.mkdir(exist_ok=True)
    cv2.imwrite(str(FOLDER / 'enemies.png'), np.hstack([picture(root, name)[y:Y, x:X] for name in PIECES]), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    pairs = [p for p in json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')) if turn.preview_pair(picture(root, f'{p[0]}/{p[1]}'), picture(root, f'{p[0]}/{p[2]}'))]
    lines = ',\n'.join('  ' + json.dumps(p) for p in pairs)
    (FOLDER / 'pairs.json').write_text('{"pairs": [\n' + lines + '\n ],\n "others": ' + json.dumps(OTHERS) + ',\n "no_move": ' + json.dumps(NO_MOVE) + '}\n', encoding='utf-8', newline='\n')
    print(len(pairs), 'pairs')


if __name__ == '__main__':
    main()
