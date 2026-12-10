"""Digit reader for the owned count under a material tile of the 強化合成 screen (read-only, no phone).

The OCR model reads this small font unreliably (a lone 9 as 6, a 1 with a foot as nothing), so counts are read by
template matching: the number is cut into glyphs (ink columns), every glyph is scaled to a 20x24 canvas and compared
with the ten templates in growth_digits.png (a 10-cell sprite sheet). A glyph is accepted only with a correlation of
at least MIN_SCORE and a clear margin over the second best digit; otherwise the count is null (never a guess).

Rebuild the templates from saved frames (labels come from OCR of counts of 2 or 3 digits whose glyph count matches):
    growth_digits.py --build OUT.png FRAME [FRAME ...]
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
SHEET = HERE / 'growth_digits.png'
CELL = (24, 20)            # canvas height, width of one glyph
MIN_SCORE, MARGIN = .80, .04
INK = .45                  # share of the glyph's brightest value that counts as ink


def runs(ink):
    """[(start, end)] of consecutive True columns."""
    out, start = [], None
    for x, on in enumerate(list(ink) + [False]):
        if on and start is None:
            start = x
        elif not on and start is not None:
            out.append((start, x))
            start = None
    return out


def canvas(glyph):
    """The glyph (gray crop, ink bright) scaled to height CELL[0] and centred on a CELL canvas, values 0..1."""
    g = glyph.astype(np.float32)
    g = (g - g.min()) / max(float(g.max() - g.min()), 1.0)
    rows, cols = np.where(g > INK)
    if not len(rows):
        return None
    g = g[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
    scale = CELL[0] / g.shape[0]
    width = max(1, int(round(g.shape[1] * scale)))
    if width > CELL[1]:
        return None
    g = cv2.resize(g, (width, CELL[0]), interpolation=cv2.INTER_AREA)
    out = np.zeros(CELL, np.float32)
    left = (CELL[1] - width) // 2
    out[:, left:left + width] = g
    return out


def glyphs(group):
    """Glyph canvases of a number crop (gray, ink bright), left to right; None when it does not split into clean glyphs."""
    top = float(group.max())
    if top < 60:
        return None
    cols = runs((group > INK * top).sum(0) >= 1)
    found = []
    for a, b in cols:
        rows = np.where((group[:, a:b] > INK * top).any(1))[0]
        if b - a < 3 and len(rows) < 8:
            continue                                   # a speck
        c = canvas(group[rows.min():rows.max() + 1, a:b])
        if c is None:
            return None
        found.append(c)
    return found or None


def load(path=SHEET):
    """[(digit, template)]: the ten digits first, then variants of a digit (a narrow 1 without a foot, a thin 7)."""
    sheet = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    labels = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    if sheet is None or sheet.shape != (CELL[0], CELL[1] * len(labels)) or labels[:10] != list(range(10)):
        raise ValueError(f'{path}: not a digit sheet')
    return [(d, sheet[:, i * CELL[1]:(i + 1) * CELL[1]].astype(np.float32) / 255) for i, d in enumerate(labels)]


_cache = {}


def templates():
    if 'sheet' not in _cache:
        _cache['sheet'] = load()
    return _cache['sheet']


def score(a, b):
    a, b = a - a.mean(), b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d else 0.0


def classify(canvas_):
    """(digit, score) or None when the best digit is weak or not clearly better than the second."""
    best = {}
    for digit, template in templates():
        best[digit] = max(best.get(digit, -1.0), score(canvas_, template))
    ranked = sorted(((v, d) for d, v in best.items()), reverse=True)   # the best template of every digit
    (top, digit), (second, _) = ranked[0], ranked[1]
    return (digit, top) if top >= MIN_SCORE and top - second >= MARGIN else None


def read_number(group):
    """int of the number crop, or None."""
    found = glyphs(group)
    if not found or len(found) > 4:
        return None
    digits = []
    for c in found:
        got = classify(c)
        if got is None:
            return None
        digits.append(str(got[0]))
    return int(''.join(digits))


def build(out, samples):
    """samples: [(gray crop, text)]; text of 2 or 3 digits = mean templates; one digit = a variant cell (added only when
    the templates so far cannot read it; check the label by eye). Writes the sprite sheet OUT and OUT.json (the digit of every cell)."""
    out = Path(out)
    sums = [np.zeros(CELL, np.float32) for _ in range(10)]
    n = [0] * 10
    for group, text in samples:
        found = glyphs(group)
        if found and len(text) > 1 and len(found) == len(text):
            for c, ch in zip(found, text):
                sums[int(ch)] += c
                n[int(ch)] += 1
    missing = [d for d in range(10) if not n[d]]
    if missing:
        raise ValueError(f'no sample for the digits {missing}')
    cells = [(d, s / k) for d, (s, k) in enumerate(zip(sums, n))]
    _cache['sheet'] = cells
    for group, text in samples:
        found = glyphs(group)
        if found and len(text) == 1 and len(found) == 1 and classify(found[0]) is None:   # only a glyph the templates cannot read
            cells.append((int(text), found[0]))
            _cache['sheet'] = cells
    cv2.imwrite(str(out), np.hstack([(c * 255).astype(np.uint8) for _, c in cells]))
    out.with_suffix('.json').write_text(json.dumps([d for d, _ in cells]), encoding='utf-8')
    _cache.clear()
    return n, len(cells) - 10


if __name__ == '__main__':
    import argparse
    import re
    sys.path.insert(0, str(HERE))
    import growth_read as gr
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('frame', type=Path, nargs='+')
    a = p.parse_args()
    reader = gr.screen.engine()
    samples = []
    for path in a.frame:
        image = cv2.imread(str(path))
        band = image[gr.LIST_TOP:gr.LIST_BOTTOM]
        for text, sc, x, y in gr.screen.rows(reader, band, 0, gr.LIST_TOP):
            col = min(range(5), key=lambda c: abs(gr.CENTERS[c] - x))
            if sc >= .85 and abs(gr.CENTERS[col] - x) <= 16 and gr.EXP.fullmatch(text.replace(' ', '')):
                got = gr.count_digits(image, gr.CENTERS[col], int(round(y)))
                if got is None:
                    continue
                crop = got[0]
                big = 255 - cv2.normalize(cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC), None, 0, 255, cv2.NORM_MINMAX)
                big = cv2.cvtColor(cv2.copyMakeBorder(big, 40, 40, 120, 120, cv2.BORDER_CONSTANT, value=255), cv2.COLOR_GRAY2BGR)
                found = [t.replace(' ', '') for t, s, _, _ in gr.screen.rows(reader, big) if s >= .9]
                if len(found) == 1 and re.fullmatch(r'\d{2,3}', found[0]):
                    samples.append((crop, found[0]))
                elif not found:   # a lone glyph: the label is what the OCR reads three times in a row
                    gray = 255 - cv2.normalize(cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC), None, 0, 255, cv2.NORM_MINMAX)
                    gap = np.full((gray.shape[0], 24), 255, np.uint8)
                    three = cv2.cvtColor(cv2.copyMakeBorder(np.hstack([gray, gap, gray, gap, gray]), 40, 40, 120, 120, cv2.BORDER_CONSTANT, value=255), cv2.COLOR_GRAY2BGR)
                    text = ''.join(t.replace(' ', '') for t, s, _, _ in gr.screen.rows(reader, three) if s >= .9)
                    if len(text) == 3 and len(set(text)) == 1 and text.isdigit():
                        samples.append((crop, text[0]))
    print('samples', len(samples), 'per digit', build(a.build, samples))
