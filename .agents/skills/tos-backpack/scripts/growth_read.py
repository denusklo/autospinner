"""Read one 強化合成 screen (material selection, game 2026.700) from a saved frame. READ-ONLY: no phone, no tap.

    growth_read.py FRAME [FRAME ...] [--json] [--save-crop PNG]

Prints: tab (等級強化 level / 技能強化 skill), 顯示所有 on or off, the target card (attribute, level, skill level,
portrait digest; the name is NOT on this screen), 距離升級至最大 (level Exp), 距離升級至技能最大 (skill Exp), 強化經驗加成,
所需金幣 and the material list (attribute, Exp value under the tile, owned count). A count that cannot be read (hidden
by the 確定 button, a bad OCR read) is `null`, never a guess. Only tiles whose Exp text is visible are listed; tiles cut at
the list edge are not. With 顯示所有 off the game lists only owned materials of one attribute: the list is then a subset.
Several frames are read one by one and NOT merged (a scroll position can show the same rows again): the planner only
accepts one frame per list.

Each tile also carries `exp_y`, the y of its Exp text (growth.py taps the tile art 90 px above it). The result of read_image
holds two private keys, `_crop` (target portrait) and `_texts` (every OCR text of the list band and the panel, for the
warning scan of growth.py); callers drop them before they write JSON.

A SELECTION changes the panel (work order 82, seen on the frame of the quantity selector): level_shown ("MAX" or a level), gain (the "+ N" Exp
of the selection), cumulative_exp (累計經驗值) and exp_to_max null. growth_selector.py reads the selector itself (count, tile).

Geometry: 2026.700, 1080x2340 frames (columns as the card grid). Positions are found from the text, not assumed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / '.agents/skills/tos-phone-tour/scripts'))
sys.path.insert(0, str(ROOT / 'phone/tools'))
import growth_digits  # noqa: E402
import growth_points  # noqa: E402
import screen  # noqa: E402
from ocr import normalize  # noqa: E402

CENTERS = (116, 327, 538, 749, 960)
SIZE = (2340, 1080)
LIST_TOP, LIST_BOTTOM = 480, 1890      # material list band; the detail panel starts below
PANEL_TOP = 1900
POINTS = growth_points.load()          # the places of the screen come from layouts/<version>/growth/points.json (work order 81)
TABS = {'level': POINTS.zones['tab_level'], 'skill': POINTS.zones['tab_skill']}
TARGET_THUMB = (35, 1990, 190, 2150)   # x1, y1, x2, y2 of the target card in the detail panel
TARGET_ICON = (38, 1995, 85, 2040)
ATTRIBUTES = {'火': 7, '光': 23, '木': 48, '水': 105, '暗': 143}   # OpenCV hue of the attribute corner icon
HUE_TOLERANCE = 12
TILE_ICON = (-82, -165, -35, -122)     # corner icon of a tile, relative to (column centre, Exp text y)
COUNT_BOX = (20, -52, 100, -20)        # owned count, relative to (column centre, Exp text y)
MIN_SCORE = .85
CONFIRM = POINTS.confirm                # the 確定 button covers tiles at the bottom right
EXP = re.compile(r'\d{3,3}|\d{1,3}(?:,\d{3})+')


class NotGrowth(ValueError):
    """The frame is not the 強化合成 material screen."""


def number(text):
    text = text.replace(' ', '').replace('，', ',')
    return int(text.replace(',', '')) if re.fullmatch(r'\d{1,3}(?:,\d{3})+|\d+', text) else None


def corner_attribute(image, box):
    """Attribute from the hue of the corner icon: 火 水 木 光 暗, or None."""
    x1, y1, x2, y2 = box
    if y1 < 0 or x1 < 0 or y2 > image.shape[0] or x2 > image.shape[1]:
        return None
    hsv = cv2.cvtColor(image[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    mask = (s > 90) & (v > 70)
    if mask.sum() < 30:
        return None
    hist = np.bincount(h[mask], minlength=180)
    smooth = np.convolve(np.r_[hist[-6:], hist, hist[:6]], np.ones(7), 'same')[6:-6]
    hue = int(np.argmax(smooth))
    best = min(ATTRIBUTES, key=lambda a: min(abs(hue - ATTRIBUTES[a]), 180 - abs(hue - ATTRIBUTES[a])))
    return best if min(abs(hue - ATTRIBUTES[best]), 180 - abs(hue - ATTRIBUTES[best])) <= HUE_TOLERANCE else None


def active_tab(image):
    """'level' or 'skill': the lit tab button is much brighter than the other."""
    light = {}
    for name, (x1, y1, x2, y2) in TABS.items():
        light[name] = float(cv2.cvtColor(image[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)[..., 2].mean())
    if abs(light['level'] - light['skill']) < 20:
        raise NotGrowth(f'the two tab buttons look alike ({light}): not the 強化合成 material screen')
    return max(light, key=light.get)


def show_all_box(image):
    """Inner box of the 顯示所有 check box. Game 2026.701 put a refresh button right of it and moved the button left; the frames of
    2026.700 (run18) have the old place. The variants are in points.json; a variant with `detect` must match its marker first."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    for v in POINTS.regions['show_all_checkbox']:
        d = v.get('detect')
        if d is None:
            return v['inner']
        x1, y1, x2, y2 = d['box']
        if int((gray[y1:y2, x1:x2] > d['gray_above']).sum()) >= d['pixels_at_least']:
            return v['inner']
    raise NotGrowth('no known place of the 顯示所有 check box')


def show_all(image):
    x1, y1, x2, y2 = show_all_box(image)
    gray = cv2.cvtColor(image[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    return int((gray > 140).sum()) > 30


def read_panel(reader, image):
    """Detail panel at the bottom: bonus, fee, levels, Exp to max. With a SELECTION the panel looks different (work order 82, seen on
    daji-level/08.png): the level row reads "Lv. MAX" (level_shown), the bar shows "+ N" (gain, Exp of the selection), the Exp line is
    累計經驗值 (cumulative_exp) and exp_to_max stays None."""
    rows = screen.rows(reader, image[PANEL_TOP:], 0, PANEL_TOP)
    texts = [text for text, _, _, _ in rows]
    out = dict(bonus_percent=None, fee=None, level=None, max_level=None, skill_level=None, max_skill_level=None,
               exp_to_max=None, skill_exp_to_max=None, level_shown=None, gain=None, cumulative_exp=None)
    exps, levels, labels = [], [], []
    for text, score, x, y in rows:
        compact = re.sub(r'\s+', '', text)
        key = normalize(text)
        if score >= .8 and y < PANEL_TOP + 100 and x < 700 and (m := re.search(r'\+(\d{1,4})%', compact)):
            out['bonus_percent'] = int(m[1])
        elif score >= .8 and y < PANEL_TOP + 100 and x > 700 and '所需' in key.replace('须', '需') + text:
            m = re.search(r'(\d[\d,]*)$', text.replace(' ', ''))
            out['fee'] = number(m[1]) if m else None
        elif score >= .8 and (m := re.fullmatch(r'(S?)Lv\.?(\d{1,3})/(\d{1,3})', compact, re.I)):
            levels.append((y, bool(m[1]), int(m[2]), int(m[3])))
        elif score >= .8 and x > 250 and y < PANEL_TOP + 140 and re.fullmatch(r'Lv\.?MAX', compact, re.I):
            out['level_shown'] = 'MAX'                      # work order 82: the panel of a selection shows "Lv. MAX" when the Exp reaches the cap (seen)
        elif score >= .8 and x > 250 and y < PANEL_TOP + 140 and (m := re.fullmatch(r'Lv\.?(\d{1,3})', compact, re.I)):
            out['level_shown'] = int(m[1])                  # a level below the cap without "/cap": DERIVED from the MAX line, NOT seen on a frame
        elif score >= .8 and x > 500 and y < PANEL_TOP + 140 and (m := re.fullmatch(r'\+(\d[\d,]*)', compact)):
            out['gain'] = number(m[1])                      # the "+ Exp" on the level bar of a selection (seen: +10,170,000)
        elif score >= .8 and (m := re.fullmatch(r'([\d,]+)Exp', compact, re.I)):
            exps.append((y, number(m[1])))
        labels.append(key)
    levels.sort()
    exps.sort()
    for _, skill, now, top in levels:
        out['skill_level' if skill else 'level'], out['max_skill_level' if skill else 'max_level'] = now, top
    if out['level_shown'] == 'MAX' or out['gain'] is not None:      # a bare "Lv.NN" alone is no sign of a selection (the OCR may split Lv.1 and /99)
        # A SELECTION is shown: the first Exp line is 累計經驗值 (Exp after the selection), not 距離升級至最大 (it was 8,000,000 = the Exp to the cap
        # by chance on the card of 2026-12-13); the second line is the skill Exp.
        if exps:
            out['cumulative_exp'] = exps[0][1]
        if len(exps) >= 2:
            out['skill_exp_to_max'] = exps[1][1]
    elif len(exps) == 2:
        out['exp_to_max'], out['skill_exp_to_max'] = exps[0][1], exps[1][1]
    elif exps:
        out['exp_unclear'] = [e for _, e in exps]
    out['_texts'] = texts
    return out


ICON_GAP = 11        # px: a wider gap separates the pack icon from the number. On the recorded screens digits are 3 to 8 px apart, and the icon 15 to 20 px (issue #35: with 7 a 12 was read as 2)


def count_digits(image, cx, ey):
    """The crop of the owned number only: ink columns of the count bar, the right-most group (the pack icon sits
    about 15 px left of it, and moves left with a longer number). Returns (crop, width) or None."""
    x1, y1, x2, y2 = cx - 6, ey + COUNT_BOX[1] + 2, cx + 77, ey + COUNT_BOX[3] - 2   # the tile frame is at about cx + 82
    if y1 < LIST_TOP or y2 > LIST_BOTTOM or x2 > image.shape[1]:
        return None
    gray = cv2.cvtColor(image[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    top = int(gray.max())
    if top < 60:
        return None
    ink = (gray > .6 * top).sum(0) >= 2
    runs, start = [], None
    for x, on in enumerate(list(ink) + [False]):
        if on and start is None:
            start = x
        elif not on and start is not None:
            runs.append([start, x])
            start = None
    if not runs:
        return None
    group = [runs[-1]]
    for run in reversed(runs[:-1]):
        if group[0][0] - run[1] > ICON_GAP:
            break
        group.insert(0, run)
    left, right = group[0][0], group[-1][1]
    return gray[:, max(0, left - 3):right + 3], right - left


def read_count(image, cx, ey):
    """Owned count of one tile by template matching of its glyphs (growth_digits.py); None when unreadable."""
    x1, y1, x2, y2 = cx - 6, ey + COUNT_BOX[1], cx + 80, ey + COUNT_BOX[3]
    if x2 > CONFIRM[0] and y2 > CONFIRM[1] and x1 < CONFIRM[2] and y1 < CONFIRM[3]:
        return None   # hidden by the 確定 button
    got = count_digits(image, cx, ey)
    return None if got is None else growth_digits.read_number(got[0])


def read_missing_exp(reader, image, col, y):
    """Exp text of a tile on a known list line that the OCR of the whole band did not return (long numbers are cut into pieces there).
    Only when the tile art is there (an empty place at the end of the list is flat); the crop around the text is read alone. None when
    nothing readable is there: the tile is then not listed, never guessed."""
    cx = CENTERS[col]
    if y - 175 < LIST_TOP or y + 30 > LIST_BOTTOM:
        return None
    if float(image[y - 175:y - 20, cx - 80:cx + 80].std()) < 25:
        return None
    for text, score, _, _ in screen.rows(reader, image[y - 30:y + 30, cx - 90:cx + 90]):
        compact = text.replace(' ', '')
        if score >= MIN_SCORE and EXP.fullmatch(compact):
            return number(compact)
    return None


def read_materials(reader, image):
    """[{tile: [col, row], attribute, value, owned, owned_read}], row 0 = the first row visible."""
    band = image[LIST_TOP:LIST_BOTTOM]
    all_rows = screen.rows(reader, band, 0, LIST_TOP)
    rows = [r for r in all_rows if r[1] >= MIN_SCORE]
    exps = []
    for text, score, x, y in rows:
        compact = text.replace(' ', '')
        col = min(range(5), key=lambda c: abs(CENTERS[c] - x))
        if abs(CENTERS[col] - x) <= 16 and EXP.fullmatch(compact) and y >= LIST_TOP + 150 and y <= LIST_BOTTOM - 15:
            exps.append((int(round(y)), col, number(compact)))
    lines = sorted({y for y, _, _ in exps})
    merged = []                               # rows whose Exp text y differs by a pixel or two are one line
    for y in lines:
        if merged and y - merged[-1] <= 8:
            continue
        merged.append(y)
    have = {(next(i for i, m in enumerate(merged) if abs(m - y) <= 8), col) for y, col, _ in exps}
    for line, y in enumerate(merged):          # a tile whose Exp text the full-band OCR lost (11,111,111 of 2026-12-13): read its own crop
        for col in range(5):
            if (line, col) in have:
                continue
            value = read_missing_exp(reader, image, col, y)
            if value is not None:
                exps.append((y, col, value))
    tiles = []
    for y, col, value in sorted(exps):
        line = next(i for i, m in enumerate(merged) if abs(m - y) <= 8)
        owned = read_count(image, CENTERS[col], y)
        cx = CENTERS[col]
        tiles.append(dict(tile=[col, line], exp_y=y, attribute=corner_attribute(image, (cx + TILE_ICON[0], y + TILE_ICON[1], cx + TILE_ICON[2], y + TILE_ICON[3])),
                          value=value, owned=owned, owned_read='glyphs' if owned is not None else None))
    return sorted(tiles, key=lambda t: (t['tile'][1], t['tile'][0])), [text for text, _, _, _ in all_rows]


def read_image(image, reader, name=''):
    if image.shape != (*SIZE, 3):
        raise NotGrowth(f'{name}: expected a full 1080x2340 frame, got {image.shape}')
    tab = active_tab(image)
    panel = read_panel(reader, image)
    panel_texts = panel.pop('_texts')
    if panel['exp_to_max'] is None and panel['level'] is None and panel['level_shown'] is None and panel['gain'] is None:
        raise NotGrowth(f'{name}: the 強化詳情 panel (levels and Exp to max) is not readable: not the 強化合成 material screen')
    x1, y1, x2, y2 = TARGET_THUMB
    ok, png = cv2.imencode('.png', image[y1:y2, x1:x2])
    warnings = []
    tiles, list_texts = read_materials(reader, image)
    if any(t['owned'] is None for t in tiles):
        warnings.append(f'{sum(t["owned"] is None for t in tiles)} owned counts unreadable (null)')
    if any(t['attribute'] is None for t in tiles):
        warnings.append(f'{sum(t["attribute"] is None for t in tiles)} tile attributes unreadable (null)')
    if not show_all(image):
        warnings.append('顯示所有 is off: the list holds only the owned materials the game shows for this card (a subset)')
    else:
        warnings.append('顯示所有 is on: the list is longer than one screen and this frame shows only part of it (the 6,000,000 items of the card colour sit further down, '
                        'and only the first screen can be tapped by growth.py); plan from the list with 顯示所有 off, or scroll and read every frame')
    return dict(frame=name, tab=tab, show_all=show_all(image),
                target=dict(attribute=corner_attribute(image, TARGET_ICON), level=panel['level'], max_level=panel['max_level'],
                            skill_level=panel['skill_level'], max_skill_level=panel['max_skill_level'],
                            portrait_sha256=hashlib.sha256(png.tobytes()).hexdigest(), name=None),
                exp_to_max=panel['exp_to_max'], skill_exp_to_max=panel['skill_exp_to_max'],
                bonus_percent=panel['bonus_percent'], fee=panel['fee'], level_shown=panel['level_shown'], gain=panel['gain'],
                cumulative_exp=panel['cumulative_exp'], materials=tiles, warnings=warnings,
                _crop=image[y1:y2, x1:x2], _texts=list_texts + panel_texts)


def read_frame(path, reader=None):
    path = Path(path)
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise NotGrowth(f'{path}: cannot decode')
    return read_image(image, reader or screen.engine(), str(path))


def text(r):
    t = r['target']
    names = {'level': '等級強化', 'skill': '技能強化'}
    lines = [f'frame: {r["frame"]}', f'tab: {names[r["tab"]]} ({r["tab"]}); 顯示所有 {"on" if r["show_all"] else "off"}',
             f'target: attribute {t["attribute"]}, Lv {t["level"]}/{t["max_level"]}, skill Lv {t["skill_level"]}/{t["max_skill_level"]}, '
             f'portrait {t["portrait_sha256"][:12]} (the card name is not on this screen)',
             f'距離升級至最大: {r["exp_to_max"]} Exp; 距離升級至技能最大: {r["skill_exp_to_max"]} Exp',
             f'強化經驗加成: +{r["bonus_percent"]}%; 所需金幣: {r["fee"]}', f'materials: {len(r["materials"])}']
    for m in r['materials']:
        lines.append(f'  row {m["tile"][1]} col {m["tile"][0]}: {m["attribute"] or "?"} value {m["value"]:,} owned {"?" if m["owned"] is None else m["owned"]}')
    lines += [f'WARNING: {w}' for w in r['warnings']]
    return '\n'.join(lines)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('frame', type=Path, nargs='+')
    p.add_argument('--json', action='store_true', help='Print JSON (one object per frame, in a list).')
    p.add_argument('--save-crop', type=Path, help='Write the portrait crop of the target card (one frame only; never overwrites).')
    a = p.parse_args(argv)
    if a.save_crop and len(a.frame) != 1:
        p.error('--save-crop needs exactly one frame')
    reader = screen.engine()
    results = []
    try:
        for path in a.frame:
            r = read_frame(path, reader)
            crop = r.pop('_crop')
            r.pop('_texts', None)
            if a.save_crop:
                with a.save_crop.open('xb') as f:
                    f.write(cv2.imencode('.png', crop)[1].tobytes())
            results.append(r)
    except (NotGrowth, OSError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(results, ensure_ascii=False, indent=1) if a.json else '\n\n'.join(map(text, results)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
