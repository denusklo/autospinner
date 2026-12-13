"""The QUANTITY SELECTOR that one tap on a material tile opens on the 強化合成 screen (game 2026.701, work order 82). READ-ONLY: no phone, no tap.

    growth_selector.py FRAME [FRAME ...] [--json]      find the selector on saved frames, read its count and the 強化詳情 panel under it

What the live frame proves (daji-level/08.png, 2026-12-13 23:26): one tap on tile 0,0 (Wood 6,000,000) opened five controls in ONE column
over the tile: CLEAR, -, a green count (1), +, MAX; the list and the panel are dimmed. The panel then reads Lv. MAX, "+ 10,170,000"
(6,000,000 x 1.5 x 1.13), 累計經驗值 8,000,000 Exp, 所需金幣 100.

Where the controls sit is a fixed offset from the TILE CENTRE (column centre, Exp text y + tile dy): points.json regions.selector. That is
proven for tile 0,0 only. For any other tile the same offsets are DERIVED: `find` does not trust them. It looks for the CLEAR and MAX
buttons anywhere in the list band (templates selector_*.png of the layout), requires them to stand in one column at the distance the
frame shows, then checks - and only then - the - and + buttons at the derived places. The tile the group belongs to is derived from
CLEAR; `read(.., tile=(col, exp_y))` refuses a selector that does not sit on the tile that was tapped. A selector at another place (a
layout that clamps or flips it near the edge) is NOT found, and the tool stops.

NOT proven (never tapped on the phone): +, -, CLEAR, MAX and the way to close the selector with the selection kept (points.json
selector_*). This module only locates them.
"""
import argparse
import json
from pathlib import Path
import re
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import growth_read as gr  # noqa: E402

POINTS = gr.POINTS
SEL = POINTS.regions['selector']
HALF = SEL['template_half']
SEARCH = SEL['search']
OFFSETS = {name: tuple(xy) for name, xy in SEL['offsets'].items()}
NAMES = ('clear', 'minus', 'plus', 'max')
TILE_DY = POINTS.regions['tile']['dy']


class NotSelector(ValueError):
    """The frame does not show the quantity selector on the tile that was asked for."""


_templates = {}


def templates():
    if not _templates:
        for name in NAMES:
            path = POINTS.path.parent / SEL['templates'][name]
            image = cv2.imread(str(path))
            if image is None or image.shape[:2] != (2 * HALF, 2 * HALF):
                raise NotSelector(f'{path}: not a {2 * HALF}x{2 * HALF} template')
            _templates[name] = image
    return _templates


def _best(image, name, box=None):
    """(score, x, y) of the best match of one template (centre in frame coordinates), over the search band or over `box` = (x1, y1, x2, y2)."""
    t = templates()[name]
    x1, y1, x2, y2 = box or (0, SEARCH['top'], image.shape[1], SEARCH['bottom'])
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(image.shape[1], x2), min(image.shape[0], y2)
    if x2 - x1 < 2 * HALF or y2 - y1 < 2 * HALF:
        return -1.0, 0, 0
    result = cv2.matchTemplate(image[y1:y2, x1:x2], t, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(result)
    return float(score), x1 + loc[0] + HALF, y1 + loc[1] + HALF


def find(image):
    """Locate the selector on a frame. Returns dict(found, reason, controls {name: (x, y, score)}, tile_centre (x, y), col).
    found is True only when all four buttons are there, in one column, at the offsets of regions.selector from one tile centre."""
    out = dict(found=False, reason='', controls={}, tile_centre=None, col=None)
    if image.shape[:2] != (2340, 1080):
        out['reason'] = f'not a 1080x2340 frame ({image.shape})'
        return out
    clear = _best(image, 'clear')
    mx = _best(image, 'max')
    out['controls'].update(clear=(clear[1], clear[2], clear[0]), max=(mx[1], mx[2], mx[0]))
    if clear[0] < SEARCH['anchor_min_score'] or mx[0] < SEARCH['anchor_min_score']:
        out['reason'] = f'no CLEAR / MAX buttons (best scores {clear[0]:.2f} / {mx[0]:.2f}, need {SEARCH["anchor_min_score"]})'
        return out
    slack = SEARCH['column_slack']
    dx = mx[1] - clear[1]
    dy = mx[2] - clear[2]
    want_dy = OFFSETS['max'][1] - OFFSETS['clear'][1]
    if abs(dx - (OFFSETS['max'][0] - OFFSETS['clear'][0])) > slack or abs(dy - want_dy) > slack:
        out['reason'] = f'CLEAR and MAX are not {want_dy} px apart in one column (they are {dx},{dy} apart)'
        return out
    centre = (clear[1] - OFFSETS['clear'][0], clear[2] - OFFSETS['clear'][1])
    for name in ('minus', 'plus'):
        ex, ey = centre[0] + OFFSETS[name][0], centre[1] + OFFSETS[name][1]
        s = SEARCH['local_slack']
        score, x, y = _best(image, name, (ex - s - HALF, ey - s - HALF, ex + s + HALF, ey + s + HALF))
        out['controls'][name] = (x, y, score)
        if score < SEARCH['local_min_score']:
            out['reason'] = f'the {name} button is not at the derived place {ex},{ey} (score {score:.2f})'
            return out
    out['controls'] = {n: (int(c[0]), int(c[1]), round(float(c[2]), 3)) for n, c in out['controls'].items()}
    out['tile_centre'] = centre
    cols = [(abs(gr.CENTERS[c] - centre[0]), c) for c in range(5)]
    dist, col = min(cols)
    out['col'] = col if dist <= SEARCH['column_slack'] else None
    out['found'] = True
    return out


def read_count(reader, image, centre):
    """The green count above the tile: the green pixels of the count box, enlarged, read by OCR (a lone 1 is lost on the raw crop). None when not readable."""
    cx = centre[0] + SEL['count']['offset'][0]
    cy = centre[1] + SEL['count']['offset'][1]
    hw, hh = SEL['count']['half']
    crop = image[max(0, cy - hh):cy + hh, max(0, cx - hw):cx + hw]
    if crop.size == 0:
        return None
    b, g, r = (crop[..., i].astype(int) for i in range(3))
    mask = ((g > 120) & (g > r + 50) & (g > b + 50)).astype(np.uint8) * 255
    if int((mask > 0).sum()) < 20:
        return None
    big = cv2.resize(255 - mask, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    big = cv2.cvtColor(cv2.copyMakeBorder(big, 30, 30, 60, 60, cv2.BORDER_CONSTANT, value=255), cv2.COLOR_GRAY2BGR)
    texts = [text.replace(' ', '') for text, score, _, _ in gr.screen.rows(reader, big) if score >= .8]
    return int(texts[0]) if len(texts) == 1 and re.fullmatch(r'\d{1,3}', texts[0]) else None


def read(reader, image, tile=None, name=''):
    """The selector of a frame: dict(tile_centre, col, controls, count, level, gain, cumulative_exp, fee, bonus_percent, _texts).
    `tile` = (col, exp_y) of the tile that was tapped: the selector must sit on it (tile_slack), else NotSelector."""
    found = find(image)
    if not found['found']:
        raise NotSelector(f'{name}: no quantity selector on this frame: {found["reason"]}')
    centre = found['tile_centre']
    if tile is not None:
        col, exp_y = tile
        want = (gr.CENTERS[col], exp_y + TILE_DY)
        slack = SEARCH['tile_slack']
        if abs(centre[0] - want[0]) > slack or abs(centre[1] - want[1]) > slack:
            raise NotSelector(f'{name}: the selector sits on the tile centred {centre[0]},{centre[1]}, the tile that was tapped is centred {want[0]},{want[1]}')
    panel = gr.read_panel(reader, image)
    return dict(tile_centre=centre, col=found['col'], controls=found['controls'], count=read_count(reader, image, centre),
                level=panel['level_shown'], gain=panel['gain'], cumulative_exp=panel['cumulative_exp'], fee=panel['fee'],
                bonus_percent=panel['bonus_percent'], skill_exp_to_max=panel['skill_exp_to_max'], _texts=panel['_texts'])


def text(r):
    shown = 'MAX' if r['level'] == 'MAX' else ('not readable' if r['level'] is None else str(r['level']))
    return (f'selector over the tile centred {r["tile_centre"][0]},{r["tile_centre"][1]} (column {r["col"]}); count {r["count"]}; '
            f'panel: level {shown}, + Exp {r["gain"]}, 累計經驗值 {r["cumulative_exp"]}, 所需金幣 {r["fee"]}, 強化經驗加成 {r["bonus_percent"]}')


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('frame', type=Path, nargs='+')
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    reader = gr.screen.engine()
    results, code = [], 0
    for path in a.frame:
        image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        try:
            r = read(reader, image, None, str(path))
            r.pop('_texts')
            results.append(dict(frame=str(path), **r))
        except NotSelector as exc:
            print(f'STOPPED: {exc}', file=sys.stderr)
            code = 2
    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            print(f'{r["frame"]}: {text(r)}')
    return code


if __name__ == '__main__':
    sys.exit(main())
