"""Read a Tower of Saviors screenshot. This tool never sends input."""
import argparse
import helptext
import json
from functools import lru_cache
from pathlib import Path
import re
import sys
import time
import unicodedata
from uuid import uuid4

import cv2
import numpy as np
from ocr import RapidOCR, corrected, normalize
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
import layout  # board geometry, HUD regions and anchors of the game version in layouts/CURRENT
import native_frame  # work order 134: the enlarged half-size frame has the same pixels on every machine

WARN = ('稀有', '潛力', '魔法石', '購買', '確定購買', '背包已滿', '背包上限已滿', '空間不足', '失敗', '撤退', '放棄')
BUTTONS = ('確定', '取消', '返回選單', '戰鬥準備', '隊伍資訊', '關卡資訊', '初階', '中階', '高階', '詳情', '分解', '挑戰競技場')
WARNING_KEYS = tuple(map(normalize, WARN))
# Coordinates below use the 1080x2340 device frame, including for scaled captures.
_LAYOUT = layout.load()   # HUD regions of the game version in layouts/CURRENT (geometry.json)
HUD = _LAYOUT.region
CROPS = {'bar': HUD('crop_bar'), 'battle': HUD('crop_battle')}

# Work order 133: the key 離開預覽 (leave the preview) at the top left of the battle screen of the free custom stage (召喚師自設關卡, preview). OCR reads `離開预` there, and 離開 is also a word of a dialog.
# Measured on the 23,983 recorded full-size frames (`replay133.py keys`): 1,415 show the key, always at the same pixels (correlation with the saved picture 0.986 or more; every other frame 0.290 or less). It
# has two looks:
#   lit  (1,115 frames; mean gray 93 on 1,112 of them): the game waits for the input of the player. The HP number is visible on all of them, no selection prompt is open on any, and OCR reads no word of a
#        dialog on the 648 that it was asked about.
#   dim  (300 frames; mean 47, half as bright, on 290 of them): the game does NOT take a move: a skill dialog, the choice of a skill, the loading panel, the banner of a wave, the drag and the dissolve,
#        GAME OVER; the 10 others are the fade between the two looks and a dimmed screen.
PREVIEW_KEY = Path(__file__).resolve().parent / 'fixtures' / 'wo133' / 'preview-key.png'
PREVIEW_AT = (48, 113, 114, 133)       # x1, y1, x2, y2 of its four characters in the 540x1170 frame
PREVIEW_MATCH = 0.95                   # correlation (it does not see the brightness)
PREVIEW_LIT = (0.96, 1.04), (0.94, 1.06)   # mean and contrast against the lit key (recorded: 0.98 to 1.00 and 1.00 to 1.04; the fade 0.94, the dim key 0.50)
PREVIEW_LABEL = (130, 230, 195, 260)   # the centre of its OCR label in the 1080x2340 frame (recorded: 161 to 162, 245)


@lru_cache(maxsize=1)
def _preview_picture():
    picture = cv2.imread(str(PREVIEW_KEY), cv2.IMREAD_GRAYSCALE)
    if picture is None:
        raise ValueError(f'The picture {PREVIEW_KEY.name} is missing or unreadable.')
    return picture


def preview_key(frame):
    """The key 離開預覽 on FRAME (540x1170 or 1080x2340): `lit`, `dim` or None (not there, moved, covered or blurred). Reads pixels at ONE place; no text, no input."""
    small = frame if frame.shape[:2] == (1170, 540) else cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    x1, y1, x2, y2 = PREVIEW_AT
    key, seen = _preview_picture(), cv2.cvtColor(small[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    if float(seen.std()) < 1 or float(cv2.matchTemplate(seen, key, cv2.TM_CCOEFF_NORMED)[0, 0]) < PREVIEW_MATCH:
        return None
    share = float(seen.mean() / key.mean()), float(seen.std() / key.std())
    return 'lit' if all(low <= s <= high for s, (low, high) in zip(share, PREVIEW_LIT)) else 'dim'


def preview_label(text, x, y):
    """True for the OCR label of the key itself: its first characters and its place (X, Y: the centre in the 1080x2340 frame). A label with more text, or anywhere else, is not the key."""
    x1, y1, x2, y2 = PREVIEW_LABEL
    text = normalize(text)
    return x1 <= x <= x2 and y1 <= y <= y2 and text.startswith(normalize('離開預')) and len(text) <= 4


def engine():
    return RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)


def read_frame(path):
    data = path.read_bytes()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if frame is None:
        raise ValueError(f'Cannot decode {path}')
    return frame


CARD_KEYS = (100, 2190, 730, 2280)   # the page of a card: its keys 主動技 隊長技 隊伍技 at the bottom, the centres of their OCR labels in the 1080x2340 frame (recorded: x 166, 414 and 662, y 2234)


def card_keys(full):
    """True when FULL (rows) has the keys of the page of a card. The leader skill tab has no badge SLv, only these keys tell the page there (issue #152). OCR reads 隊長技 as 隧長技 and can miss a dim key, so two labels of
    three characters that end with 技, at the place of the keys, are enough."""
    x1, y1, x2, y2 = CARD_KEYS
    return sum(bool(s >= .70 and x1 < x < x2 and y1 < y < y2 and re.fullmatch('..技', normalize(t))) for t, s, x, y in full) >= 2


def rows(reader, image, x=0, y=0):
    result, _ = reader(image)
    readings = []
    for quad, text, score in result or []:
        if text.strip():
            xs, ys = zip(*quad)
            readings.append((text.strip(), float(score), x + (min(xs)+max(xs))/2, y + (min(ys)+max(ys))/2))
    return readings


def parse(full, hud, battle):
    def values(source, bounds, pattern, compact=True):
        x1, y1, x2, y2 = bounds
        for text, score, x, y in source:
            if score >= .70 and x1 <= x <= x2 and y1 <= y <= y2:
                text = unicodedata.normalize('NFKC', text).strip()
                match = re.fullmatch(pattern, re.sub(r'\s+', '', text) if compact else text)
                if match:
                    yield match[1]

    def unique(items):
        items = set(items)
        return items.pop() if len(items) == 1 else None

    def number(value):
        return int(value.replace(',', '')) if value is not None else None

    def caption(bounds):
        x1, y1, x2, y2 = bounds
        labels = [(x, t) for t, s, x, y in full if x1 <= x <= x2 and y1 <= y <= y2
                  and s >= .70 and re.search('[\u3400-\u9fff]', t)]
        return corrected(' '.join(t for _, t in sorted(labels))) or None

    top = hud + full
    tickets = unique(s.replace(' ', '') for s in values(top, HUD('tickets'),
                     r'([0-5] */ *5)(?: +[10|](?: +[10|])*)?', compact=False))
    if tickets:
        stones = unique(values(top, HUD('arena_stones'), r'(\d{1,6})'))
        coins = None
    else:
        coins = unique(values(top, HUD('coins'), r'(\d{1,3}(?:,\d{3})+|\d+)'))
        stones = unique(values(top, HUD('stones'), r'(\d{1,6})')) if coins is not None else None
    foot = battle + full
    is_battle = any(normalize(t) == 'battle' and HUD('battle_label')[0] < x < HUD('battle_label')[2] and HUD('battle_label')[1] < y < HUD('battle_label')[3] for t, _, x, y in foot)
    stamina = unique(values(foot, HUD('stamina'), r'(\d{1,5}/[1-9]\d{0,4})')) if is_battle else None
    timer = unique(values(foot, HUD('timer'), r'(\d{1,2}:[0-5]\d)')) if stamina else None
    lines = list(dict.fromkeys(t for t, _, _, _ in full + hud + battle))
    norm = [normalize(t) for t in lines]
    # An unreadable full frame is not a negative warning scan, even if a HUD crop contains digits.
    warnings = [t for t, line in zip(lines, norm) if any(w in line for w in WARNING_KEYS)] or ([] if full else None)
    buttons = [b for b in BUTTONS if normalize(b) in norm]
    title = caption(HUD('title'))
    card_name = caption(HUD('card_name')) if any('生命力' in t for t in norm) and (any('slv' in t for t in norm) or card_keys(full)) else None
    pack = souls = None
    if any('背包' in line or '分解封印卡' in line for line in norm):
        pack = unique(values(full, HUD('pack_count'), r'(\d+/[1-9]\d*)'))
    if pack and normalize(title or '') in {normalize('召喚獸背包'),normalize('分解封印卡')}:
        souls = number(unique(values(full, HUD('souls'), r'(\d{1,3}(?:,\d{3})+|\d+)')))
    if any('背包' in line and ('满' in line or '不足' in line) for line in norm):
        modal = sorted((x, t) for t, s, x, y in full if s >= .70 and 390 <= x <= 690 and 980 <= y <= 1070)
        text = ''.join(t.replace(' ', '') for _, t in modal)
        pack = text if re.fullmatch(r'\d+/[1-9]\d*', text) else pack
    counts = list(values(full, HUD('dismantle_button_count'), r'分解\((\d+)\)'))
    counts.extend(values(full, HUD('dismantle_dialog_count'), r'分解[^\d]*(\d+)[張张]封印卡[?？]?'))
    return dict(title=title, stamina=stamina, regen_timer=timer, magic_stones=number(stones), coins=number(coins),
                arena_tickets=tickets, backpack=pack, souls=souls, selection_count=number(unique(counts)),
                card_name=card_name, warnings=warnings, buttons=buttons)


def inspect(frame, reader):
    start = time.perf_counter()
    h, w = frame.shape[:2]
    if abs(w / h - 1080 / 2340) > .002:
        raise ValueError('Expected an uncropped portrait screenshot (1080:2340).')
    if (w, h) != (1080, 2340):
        frame = native_frame.to_native(frame)   # work order 134: a 540x1170 frame gets the reference pixels; other sizes as before
    full = rows(reader, frame)
    split = time.perf_counter()
    regions = [rows(reader, frame[y:Y, x:X], x, y) for x, y, X, Y in CROPS.values()]
    result = parse(full, *regions)
    end = time.perf_counter()
    result['timings_s'] = dict(full=round(split-start, 3), hud_and_parse=round(end-split, 3), ocr=round(end-start, 3))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(epilog=helptext.text('phone+backpack'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('image', type=Path, nargs='?')
    source.add_argument('--live', action='store_true')
    parser.add_argument('--run-dir', type=Path, help='Existing directory for the live PNG and JSON.')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--json', action='store_true')
    output.add_argument('--warnings-only', action='store_true', help='Print only the advisory WARNINGS line.')
    a = parser.parse_args(argv)
    if a.live != (a.run_dir is not None) or (a.live and not a.run_dir.is_dir()):
        parser.error('Use --live with --run-dir EXISTING_DIRECTORY.')
    start = time.perf_counter()
    path = a.image
    if a.live:
        from drag import adb_command, capture_ready, capture_raw, raw_frame
        adb = adb_command()
        capture_ready(adb)
        frame = raw_frame(capture_raw(adb))
        path = a.run_dir / f'screen-{uuid4().hex}.png'
        ok, png = cv2.imencode('.png', frame)
        if not ok:
            raise ValueError('Cannot encode the capture.')
        with path.open('xb') as out:
            out.write(png.tobytes())
    else:
        frame = read_frame(path)
    loaded = time.perf_counter()
    reader = engine()
    ready = time.perf_counter()
    result = inspect(frame, reader)
    result['image'] = str(path)
    result['timings_s'].update(load_or_capture=round(loaded-start, 3), init=round(ready-loaded, 3),
                               total=round(time.perf_counter()-start, 3))
    blob = json.dumps(result, ensure_ascii=False)
    if a.live:
        with path.with_suffix('.json').open('x', encoding='utf-8') as out:
            out.write(blob + '\n')
    if a.warnings_only:
        print('WARNINGS=' + json.dumps(result['warnings'], ensure_ascii=False))
    elif a.json:
        print(blob)
    else:
        for k, v in result.items():
            print(f'{k.upper()}={json.dumps(v, ensure_ascii=False)}')
    return 2 if result['warnings'] is None else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    try:
        sys.exit(main())
    except (OSError, ValueError, cv2.error, RuntimeError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
