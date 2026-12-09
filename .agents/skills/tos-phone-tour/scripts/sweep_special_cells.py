"""Sweep (work order 52 review): saved special runes (frozen, locked, shocked, iced, weathered, GO/END, skull, no-entry, Pandora,
enhanced, ...) placed at several board cells with every colour label. Prints every tile that turn.ordinary() accepts.
Usage: python sweep_special_cells.py [--review DIR] [--shots DIR]   (read-only, offline; the reader runs only for tiles that pass the pixel rules)"""
import argparse
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

import drag
import marks
import turn

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
NORMAL = {'normal', 'enhanced'}
# Saved frames with a real effect at one cell (frozen, locked, shocked, puzzle, ...): the same list as test_turn.
EFFECT_CELLS = (('enota3-20261202-234518/boss', 1, 2), ('arena-run-20261203-192938/fire-full', 5, 1),
                ('relics-20261204-1121/rank1/t2', 0, 0), ('celestial-20261204-0735/locks-ref', 0, 0),
                ('enota9-20261203-114650/boss', 3, 2), ('enota7-20261203-112122/boss', 1, 1),
                ('enota6-20261203-101435/boss', 1, 1), ('enota4-20261203-001504/pz', 4, 1))


def tiles_of_frame(path):
    """Every 90x90 tile of a board frame (540x450, 540x1170 or 1080x2340 PNG) that is not an exact gallery tile."""
    image = cv2.imread(str(path))
    if image is None:
        return []
    if image.shape == (450, 540, 3):
        board = image
    elif image.shape == (1170, 540, 3):
        board = drag.board(image)
    elif image.shape == (2340, 1080, 3):
        board = drag.board(cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA))
    else:
        return []
    return [(f'{path.name}#{i%6},{i//6}', t) for i, t in enumerate(turn.tiles(board))]


def crop_tiles(root, rows):
    out = []
    for r in rows:
        img = cv2.imread(str(root / r['crop']))
        if img is not None and img.shape == (180, 180, 3):
            out.append((f"{r['type']}:{r['state']}", cv2.resize(img, (90, 90), interpolation=cv2.INTER_AREA)))
    return out


def collect(review, shots):
    out = []
    lab = ROOT / 'phone/datasets/labelled'
    with open(lab / 'labels.csv', encoding='utf-8', newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['type'] != 'portrait' and r['state'] not in NORMAL]
    out += crop_tiles(lab, rows)
    if review and (review / 'labels.csv').is_file():
        with open(review / 'labels.csv', encoding='utf-8-sig', newline='') as f:
            reviewed = list(csv.DictReader(f))
        for r in reviewed:
            if r.get('source') == 'user' and r.get('base') and r.get('state') and r['state'] not in NORMAL:
                p = review / 'items' / r['id'] / 'crop.png'
                img = cv2.imread(str(p))
                if img is not None and img.shape == (180, 180, 3):
                    out.append((f"review {r['label']}", cv2.resize(img, (90, 90), interpolation=cv2.INTER_AREA)))
    out += [(f's3-special-water#{c}', t) for c, t in [(27, tiles_of_frame(HERE / 'fixtures/s3-special-water.png')[27][1])]]
    for p in sorted((HERE / 'fixtures/marks').glob('*-board.png')):
        image = cv2.imread(str(p))
        if image is None:
            continue
        marked = {}
        try:
            frame = turn.embed_board(image) if image.shape == (450, 540, 3) else image
            found = marks.analyse(frame)
            marked = {c: n for n, group in (('go', [found.go] if found.go else []), ('end', [found.end] if found.end else []),
                                            ('skull', list(found.skulls)), ('noentry', list(found.noentry)), ('locked', list(found.locked)))
                      for c in group}
        except Exception as error:   # a fixture that marks.py cannot read is reported, not skipped silently
            print('marks fixture', p.name, error)
        board = image if image.shape == (450, 540, 3) else drag.board(image)
        cells = turn.tiles(board)
        out += [(f'{p.name} {n} {c[0]},{c[1]}', cells[6 * c[1] + c[0]]) for c, n in marked.items()]
    for p in (HERE / 'fixtures/turn-frozen-skull.png', HERE / 'fixtures/turn-pandora-light.png'):
        img = cv2.imread(str(p))
        if img is not None and img.shape[:2] == (90, 90):
            out.append((p.name, img))
    other = cv2.imread(str(HERE / 'fixtures/turn-pandora-other.png'))
    if other is not None:
        out += [(f'pandora-other#{k}', c) for k, c in enumerate(np.hsplit(other, 5))]
    if shots:
        for stem, x, y in EFFECT_CELLS:
            tiles = tiles_of_frame(shots / (stem + '.png'))
            if tiles:
                out.append((f'{stem} {x},{y}', tiles[6 * y + x][1]))
    return out


def base_board():
    board = cv2.imread(str(HERE / 'fixtures/turn-plain.png'))   # 30 exact gallery tiles
    gallery = turn.atlas()
    return board, gallery


def shimmer_base(shots):
    """Work order 62 (review 57): the real shimmering board arena-1209/z1d (18 inexact plain cells: the shimmer branch of the
    edge-line guard) and the colour labels of the reader. Returns (board, labels) or None when the frame is not there."""
    import subprocess
    path = Path(shots) / 'arena-1209' / 'z1d.ref.raw'
    if not path.is_file():
        return None
    frame = drag.raw_frame(path.read_bytes())
    marks_, _ = turn.enhanced_marks(frame, answers=[])
    result = subprocess.run(['node', str(turn.PHONE / 'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', '--first-combos=5+',
                             *turn.merge_mark_cells([], marks_)], input=turn.frame_input(frame), capture_output=True, timeout=120)
    _, labels = turn.parse_plan(result.returncode, result.stdout.decode('utf-8-sig'))
    return drag.board(frame).copy(), list(labels)


def sweep(review=None, shots=None, positions=(0, 29), limit=40, log=print, base=None, select=None):
    """Bounded sweep: the first LIMIT special tiles (real labelled crops first; None = all), each at POSITIONS, with its own
    colour (labelled ones) or Water and Heart. Returns (checked, accepted); ACCEPTED lists tiles that ordinary() takes as
    ordinary on rule a alone (no answer, no enhanced rule): there must be none. BASE: (board, labels) to put the tiles on
    instead of the 30 exact tiles (shimmer_base: a board that already has 18 inexact cells). SELECT: a function of the source name;
    only the tiles it accepts are swept (before LIMIT is applied)."""
    board, gallery = base_board()
    labels = [turn.NAMES[k] for k in turn.PLAIN]
    if base is not None:
        board, labels = base[0].copy(), list(base[1])
    exact = lambda t: any(np.array_equal(t, e) for _, e in gallery)
    checked, accepted = 0, []
    for source, tile in [c for c in collect(review, shots) if not exact(c[1]) and (select is None or select(c[0]))][:limit]:
        own = source.split(':')[0].capitalize()
        for pos in positions:
            for colour in ([own] if own in {b for b, _ in gallery} else ['Water', 'Heart']):
                checked += 1
                live = board.copy()
                turn.tiles(live)[pos][:] = tile
                tl = list(labels); tl[pos] = colour
                try:
                    notes = turn.ordinary(live, tl, gallery, answers=[])
                except turn.Stop:
                    continue
                accepted.append((source, pos, colour, notes[0] if notes else ''))
                log(f'ACCEPTED {source} at {pos%6},{pos//6} as {colour}')
    return checked, accepted


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--review', type=Path); ap.add_argument('--shots', type=Path)
    ap.add_argument('--shimmer', action='store_true', help='put the tiles on the shimmering board arena-1209/z1d (18 inexact cells; needs --shots)')
    ap.add_argument('--all', action='store_true', help='every collected tile, not the first 40')
    a = ap.parse_args()
    from unittest.mock import patch
    with patch.object(turn, 'enhanced_letters', return_value={}):
        base = shimmer_base(a.shots) if a.shimmer and a.shots else None
        checked, accepted = sweep(a.review, a.shots, limit=None if a.all else 40, base=base)
    for row in accepted:
        print('ACCEPTED', row)
    print(f'checked {checked} tile/position/colour cases, accepted as ordinary: {len(accepted)}')
