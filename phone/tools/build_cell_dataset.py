"""Build an offline dataset from local 1080x2340 PNGs. Use the repository venv and Node 22.13+."""
import os
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import cv2
import layout

BOARD = layout.load().board()   # origin and cell size from layouts/CURRENT
ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
OUTPUT = ROOT / 'phone/datasets/cells'
EP13 = 'ep13-20261201-151947'
BASE = dict(zip('wfgldh', ('water', 'fire', 'wood', 'light', 'dark', 'heart')))
# The board files give base types, not enhancement flags. The coordinate sets below
# identify the bright enhanced glyphs in these particular PNGs (column, row).
PAIRS = [
    ('enota3-20261202-234518', 'boss', 'boss-board', set()),
    ('enota6-20261203-101435', 'boss', 'board', set()),
    ('enota7-20261203-112122', 'boss', 'boss', {(0, 2)}),
    ('enota8-20261203-113338', 'boss', 'boss', {(0, 2)}),
    ('enota9-20261203-114650', 'boss', 'boss', set()),
    ('soul-20261203-130721', 'u1-ref', 'u1-board', {(1, 0), (3, 2)}),
    ('gold-20261203-134922', 'boss', 'boss', {(4, 0)}),
    # These are the inputs BEFORE each turn. The same-name spin PNG is its result.
    # The 30 visible bases match each transcription, including the green grid on boss1.
    (EP13, 'reinspect', 'refill-board', {(1, 0)}),
    (EP13, 'refill1', 'five', {(5, 1)}),
    (EP13, 'five', 'nolight', {(5, 1), (1, 4)}),
    (EP13, 'boss1', 'six', {(5, 4)}),
]
# Visually clean first-wave frames. The recognizer supplies base types, not ground truth.
CLEAN = [('enota1-20261202-230752', 'w1'), ('enota2-20261202-232203', 'w1')]

# Reuse the strict types callback that autospin gives to puzzle-mode. Replace only
# the puzzle consumer in this short-lived process. No solver, capture, or ADB call.
READ_TYPES = """
const buf = require('node:fs').readFileSync(0);
if (buf.length !== 1080 * 2340 * 4) throw Error('Incomplete archived RGBA frame');
require('./phone/puzzle-mode').runPuzzle = (_, io) => {
  const types = io.types({buf, off: 0, w: 1080, h: 2340});
  process.stdout.write(JSON.stringify(types));
};
process.argv = ['node', 'autospin.js', '--puzzle', 'cross', '--dry'];
require('./phone/autospin');
"""


def clean_types(frame):
    raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGBA).tobytes()
    # Node can read the repository. It cannot start a child process or write files.
    result = subprocess.run(['node', '--permission', '--allow-fs-read=.', '-e', READ_TYPES], cwd=ROOT,
                            input=raw, capture_output=True, timeout=20)
    if result.returncode:
        raise ValueError('Clean frame refused: ' + result.stderr.decode(errors='replace').strip())
    types = json.loads(result.stdout)
    if len(types) != 30 or any(type(t) is not int or not 0 <= t < 6 for t in types):
        raise ValueError('Invalid recognizer output.')
    return ['wfgldh'[t] for t in types]


def board_tokens(path):
    rows = [re.split(r'[\s,]+', line.strip()) for line in path.read_text(encoding='utf-8-sig').splitlines()
            if line.strip() and not line.lstrip().startswith('#')]
    if len(rows) != 5 or any(len(row) != 6 for row in rows):
        raise ValueError(f'Expected five rows of six tokens: {path}')
    return [token for row in rows for token in row]


def label(run, token, enhanced):
    match = re.fullmatch(r'([wfgldh])(\^|x!?|!)?', token)
    if not match:
        raise ValueError(f'Unsupported board token: {token}')
    base, flag = match.groups()
    if flag == '!' and run.startswith('enota9-'):
        return 'unknown', 'fog_unknown'  # Dark is a solver placeholder under this fog.
    if flag in ('x', 'x!'):
        # Shattered cells have no visible base. Bubble cells still show their base.
        return ('unknown' if run.startswith('enota6-') else BASE[base]), 'no_dissolve'
    if flag == '!' or (flag and enhanced):
        raise ValueError(f'Unverified variant: {token}')
    return BASE[base], 'shocked' if flag == '^' else 'enhanced' if enhanced else 'normal'


def main():
    records = []
    for run, stem, board, bright in PAIRS + [(r, s, None, set()) for r, s in CLEAN]:
        directory = ARCHIVE / run
        png = directory / (stem + '.png')
        frame = cv2.imread(str(png))
        if frame is None or frame.shape != (2340, 1080, 3):
            raise ValueError(f'Expected a full screen: {png}')
        board_file = directory / (board + '.txt') if board else None
        tokens = board_tokens(board_file) if board_file else clean_types(frame)
        frame_hash = sha256(png.read_bytes()).hexdigest()
        label_hash = sha256((board_file or ROOT / 'phone/autospin.js').read_bytes()).hexdigest()
        dest = OUTPUT / run / stem
        dest.mkdir(parents=True, exist_ok=True)
        for k, token in enumerate(tokens):
            c, r = k % 6, k // 6
            base, variant = label(run, token, (c, r) in bright)
            y, x = BOARD['top'] + BOARD['cell']*r, BOARD['left'] + BOARD['cell']*c
            cell = frame[y:y+BOARD['cell'], x:x+BOARD['cell']]
            crop = dest / f'{c}-{r}.png'
            if not cv2.imwrite(str(crop), cell):
                raise OSError(f'Cannot save {crop}')
            records.append(dict(run=run, frame=png.name, board=board_file.name if board_file else '',
                                source='verified' if board_file else 'recognizer', col=c, row=r, token=token,
                                base=base, variant=variant, crop=crop.relative_to(OUTPUT).as_posix(),
                                frame_sha256=frame_hash, label_sha256=label_hash))
        print(f'{run}/{stem}: 30 cells ({records[-1]["source"]})')
    manifest = OUTPUT / 'manifest.csv'
    with manifest.with_suffix('.tmp').open('w', encoding='utf-8', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    manifest.with_suffix('.tmp').replace(manifest)
    print(f'{len(records)} cells: {manifest}')


if __name__ == '__main__':
    main()
