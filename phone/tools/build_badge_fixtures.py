"""Build the eye-badge fixtures of work order 85 from the recorded boards of 2026-12-13 (read only). Run it with the repository .venv Python.

What it writes (phone/tools/fixtures/badge-runes/):
  <badge|plain>-<colour>-<source>-<col><row>.png   one 90x90 cell, BGR, cut the way the reader samples it (every second pixel of the
                                                   1080x2340 frame = one pixel of the 540x1170 capture that drag.py and turn.py use)
  labels.json                                      per cell: file, colour (word and letter), badge (true / false), mark (another mark on
                                                   the cell or null), source (frame and cell), label_by (who read the colour)
and phone/tools/badge-template.json: the picture of the badge. Two emblems are known: the EYE (preset teams, relic run: median of the 180 cells of the six full-badge boards of
stage 3) and the BUTTERFLY (fairy race, the user's team slot 1-28: arena-1214, 60 cells). The ring and the dark disc are the same for every race; only the emblem in the middle
differs. The picture test of the kind `race_badge` (phone/badge-runes.js) therefore looks at the ring, whatever the emblem; the emblem is only named.

Colour labels: the BOARD files that the commander wrote and checked against the screen before each move that landed
(preset-run/s*/c*.board, sun-play/c*.board; the HAND lines are in arena-task/PRESET-RUN-REPORT.md and SUN-PLAY-REPORT.md).
The boards of sat-1212/relic (all runes enhanced after 華生 靈魂重生) have no board file: their colours were read by eye from the frame
and checked one by one (label_by says so). The badge flag is never a label of the commander: it is the picture test against the template
(the distance between a badge cell and a cell without is 8 against 55 and more on all 540 cells), and was checked by eye on the mixed boards.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / 'fixtures' / 'badge-runes'
TEMPLATE = HERE / 'badge-template.json'
SHOTS = Path(os.environ.get('TOS_SHOTS') or 'C:/Projects/autospinner/phone/screenshots')
WORD = dict(w='water', f='fire', g='wood', l='light', d='dark', h='heart')

# (folder under screenshots, name): the frame NAME.ref.raw and the board NAME.board
BOARDS = [('preset-run/s3', f'c{i}') for i in range(1, 7)] + [('preset-run/s2', f'c{i}') for i in (1, 2, 3)] \
    + [('sun-play', f'c{i}') for i in (1, 2, 3)] \
    + [('preset-run/s4', n) for n in ('c1', 'c1b', 'p2a', 'p2b')] + [('arena-1214/cmd', 'b1w1')]
# cells that carry ANOTHER mark (glass shield on Light in stage 4 c1; slash of 消水禁咒 on Water in p2a and p2b): never plain fixtures
MARKED = {('preset-run/s4', 'c1'): {(1, 0): 'shield', (5, 0): 'shield', (2, 1): 'shield', (2, 3): 'shield'},
          ('preset-run/s4', 'c1b'): {(1, 0): 'shield', (5, 0): 'shield', (2, 1): 'shield', (2, 3): 'shield'},
          ('preset-run/s4', 'p2a'): {(5, 0): 'slash', (5, 2): 'slash', (3, 4): 'slash'},
          ('preset-run/s4', 'p2b'): {(5, 0): 'slash', (1, 2): 'slash', (5, 2): 'slash', (5, 3): 'slash', (1, 4): 'slash', (3, 4): 'slash'}}
# frames of the full screen (1080x2340 PNG) with the colours read by eye (sat-1212/relic, after 華生 靈魂重生: every rune is an enhanced race rune; arena-1214: team slot 1-28,
# butterfly emblem). The reader agrees with every one of these labels (a disagreement would have been looked at in the picture).
EYE = [('sat-1212/relic', '265-cap', ['lggwfw', 'fflwdg', 'hhfdfl', 'ddhdfl', 'dfdwgg']),
       ('arena-1214/b1c', 's2', ['dgffdw', 'llfldg', 'hdlfwl', 'fhdlfw', 'fdhlgl'])]
EMBLEM_OF = {'arena-1214': 'butterfly'}   # the emblem by source folder; every other source shows the eye
WHOLE = [('preset-run/s3', 'c1'), ('preset-run/s3', 'c6'), ('preset-run/s2', 'c2'), ('preset-run/s4', 'c1')]
WHOLE_PNG = [('arena-1214/b1c', 's2')]   # a whole board of the butterfly emblem from a full-screen frame (the silver rail frame b1w1 stops at the puzzle-outline check before any cell is read)
BOX = (slice(0, 42), slice(51, 90))      # the badge: rows 0-41, columns 51-89 of the 90x90 cell
CENTRE, RADIUS = (73, 20), 17


def board_of(frame):
    return frame[620:620 + 450]


def cell_of(board, x, y):
    return board[90 * y:90 * y + 90, 90 * x:90 * x + 90].copy()


def raw_board(path):
    raw = path.read_bytes()
    frame = cv2.cvtColor(np.frombuffer(raw, np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
    return board_of(frame)


def png_board(path):
    frame = cv2.imread(str(path))
    if frame is None or frame.shape != (2340, 1080, 3):
        raise ValueError(f'{path}: not a 1080x2340 frame')
    return frame[1240:1240 + 900:2, 0:1080:2]     # every second pixel from the cell corner: what the reader samples


def read_board_file(path):
    rows = [line.split() for line in path.read_text().splitlines() if line.strip() and not line.startswith('#')]
    assert len(rows) == 5 and all(len(r) == 6 for r in rows), path
    return rows


RING = (12, 18)       # the picture test looks at the ring and the dark disc (radius 12 to 18 around the centre): the same for every race
EMBLEM_RADIUS = 12    # inside it the emblem: only named (eye, butterfly), never needed for the test


def disc_mask(lo, hi):
    yy, xx = np.mgrid[BOX[0], BOX[1]]
    r = np.hypot(xx - CENTRE[0], yy - CENTRE[1])
    return (r > lo) & (r <= hi)


def distance(cell, template, lo, hi):
    diff = np.abs(cell[BOX].astype(np.float32) - template).mean(axis=2)
    return float(diff[disc_mask(lo, hi)].mean())


def median_of(crops):
    return np.median(np.array([c[BOX] for c in crops], dtype=np.float32), axis=0)


def b64(array):
    return base64.b64encode(np.round(array[..., ::-1]).astype(np.uint8).tobytes()).decode()


def emblem_of(source):
    return next((e for folder, e in EMBLEM_OF.items() if source.startswith(folder)), 'eye')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--per-colour-eye', type=int, default=16)
    ap.add_argument('--per-colour-butterfly', type=int, default=10)
    ap.add_argument('--per-colour-plain', type=int, default=10)
    a = ap.parse_args()
    raw = []   # (source, letter, label_by, mark, crop)
    for folder, name in BOARDS:
        board = raw_board(SHOTS / folder / f'{name}.ref.raw')
        rows = read_board_file(SHOTS / folder / f'{name}.board')
        for y in range(5):
            for x in range(6):
                raw.append((f'{folder}/{name} {x},{y}', rows[y][x], 'commander board (checked against the screen before the move)',
                            MARKED.get((folder, name), {}).get((x, y)), cell_of(board, x, y)))
    for folder, name, rows in EYE:
        board = png_board(SHOTS / folder / f'{name}.png')
        for y in range(5):
            for x in range(6):
                raw.append((f'{folder}/{name} {x},{y} (1080x2340 PNG, every 2nd pixel)', rows[y][x].lower(), 'builder, read by eye from the frame', None, cell_of(board, x, y)))
    # the templates. A first ring reference (the eye boards of stage 3) finds the badge cells; the emblem medians and the final ring reference come from them.
    eye0 = median_of([cell_of(raw_board(SHOTS / f / f'{n}.ref.raw'), x, y) for f, n in BOARDS[:6] for y in range(5) for x in range(6)])
    badge_cells = [c for c in raw if distance(c[4], eye0, *RING) < 36]
    emblems = {}
    for name in ('eye', 'butterfly'):
        crops = [c[4] for c in badge_cells if emblem_of(c[0]) == name and ('/c' in c[0] or 'b1w1' in c[0] or 'arena-1214/b1c' in c[0])]
        emblems[name] = median_of(crops)
    ring = median_of([c[4] for c in badge_cells])
    TEMPLATE.write_text(json.dumps({
        'what': 'The badge at the top right of a cell (a round dark disc with a gold ring and the emblem of a race), work order 85. rgb_base64 = the ring reference (median of the '
                f'{len(badge_cells)} badge cells of the recorded boards; only the ring radii {RING[0]} to {RING[1]} are compared: the picture test is the same for every race); '
                'emblems = the median of the whole box for the emblems that are known (eye: preset teams, relic run; butterfly: fairy race, team slot 1-28, arena-1214); the emblem '
                '(radius up to 12) is only NAMED. Each is rows 0-41, columns 51-89 of the 90x90 cell, stored as RGB, 42 x 39 x 3 bytes, row-major.',
        'box': {'row0': 0, 'col0': 51, 'rows': 42, 'cols': 39}, 'centre': list(CENTRE), 'ring': list(RING), 'emblem_radius': EMBLEM_RADIUS,
        'rgb_base64': b64(ring), 'emblems': {k: b64(v) for k, v in emblems.items()}}, indent=1), encoding='utf-8')
    cells = [(distance(c[4], ring, *RING) < 36, c[1], c[0], c[2], c[3], c[4]) for c in raw]   # (badge, letter, source, label_by, mark, crop)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('*.png'):
        old.unlink()
    labels, counts = [], {}
    groups = [('eye', True, a.per_colour_eye), ('butterfly', True, a.per_colour_butterfly), (None, False, a.per_colour_plain)]
    for emblem, badge, per in groups:
        for letter in WORD:
            pool = [c for c in cells if c[0] == badge and c[1] == letter and (badge or c[4] is None) and (emblem is None or emblem_of(c[2]) == emblem)]
            seen_by_eye = [c for c in pool if c[3].startswith('builder')]
            pool = [c for c in pool if not c[3].startswith('builder')]
            seen_by_eye = seen_by_eye[::max(1, len(seen_by_eye) // 4)][:4]   # up to 4 cells of the full-screen frames (native resolution, read by eye)
            step = max(1, len(pool) // max(1, per - len(seen_by_eye)))
            chosen = pool[::step][:per - len(seen_by_eye)] + seen_by_eye
            for c in chosen:
                key = (emblem or 'plain', letter)
                n = counts[key] = counts.get(key, 0) + 1
                file = f'{"badge-" + emblem if badge else "plain"}-{WORD[letter]}-{n:02d}.png'
                cv2.imwrite(str(OUT / file), c[5], [cv2.IMWRITE_PNG_COMPRESSION, 9])
                labels.append(dict(file=file, colour=WORD[letter], letter=letter, badge=badge, emblem=emblem if badge else None, mark=c[4], source=c[2], label_by=c[3]))
    # the cells that carry another mark: plain negatives for the picture test (no badge), the colour is that of the board
    for badge, letter, source, by, mark, crop in cells:
        if mark and not badge:
            n = counts[(False, 'mark', mark)] = counts.get((False, 'mark', mark), 0) + 1
            if n > 4:
                continue
            file = f'plain-{mark}-{n:02d}.png'
            cv2.imwrite(str(OUT / file), crop, [cv2.IMWRITE_PNG_COMPRESSION, 9])
            labels.append(dict(file=file, colour=WORD[letter], letter=letter, badge=False, emblem=None, mark=mark, source=source, label_by=by))
    # whole boards (540x450, the board area of the capture) with the commander's rows: the integration tests paste them into a 1080x2340 frame
    boards = OUT / 'boards'
    boards.mkdir(exist_ok=True)
    for old in boards.glob('*'):
        old.unlink()
    for folder, name in WHOLE:
        board = raw_board(SHOTS / folder / f'{name}.ref.raw')
        stem = folder.replace('preset-run/', '').replace('/', '-') + '-' + name
        cv2.imwrite(str(boards / f'{stem}.png'), board, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        (boards / f'{stem}.board').write_text((SHOTS / folder / f'{name}.board').read_text(), encoding='utf-8')
    for folder, name, rows in EYE:
        if (folder, name) in WHOLE_PNG:
            cv2.imwrite(str(boards / f'{folder.replace("/", "-")}-{name}.png'), png_board(SHOTS / folder / f'{name}.png'), [cv2.IMWRITE_PNG_COMPRESSION, 9])
            (boards / f'{folder.replace("/", "-")}-{name}.board').write_text(chr(10).join(' '.join(r) for r in rows) + chr(10), encoding='utf-8')
    (OUT / 'labels.json').write_text(json.dumps(labels, indent=1, ensure_ascii=False), encoding='utf-8')
    size = sum(p.stat().st_size for p in OUT.rglob('*.png'))
    print(f'{len(labels)} cells ({sum(1 for l in labels if l["badge"])} with badge), {size // 1024} KB')


if __name__ == '__main__':
    sys.exit(main())
