"""Read the 關卡資訊 panel of 戰鬥準備 (work order 92). No device access, no input: frames in, readings out.

The panel is ONE scrolling list inside 戰鬥準備 (there is no popup in game version 2026.701; the work order text spoke of enemy detail and
skill popups, the recorded frames show an inline list). Its parts, all found by pixels (milliseconds, no OCR):

  band      a wave header (WAVE n, BOSS, RANDOM): a bright 2-pixel rule across the panel and an arrow at the right (collapsed: a tall
            arrow, expanded: a wide arrow). Tap at (300, rule + 30).
  header    a skill row ([title], yellow text) or a phase row (第 n 階段, red text) with a white triangle at x 100 (collapsed: taller than wide,
            expanded: wider than tall). Tap at (300, row y).
  portrait  the enemy portraits of the open wave (a row at y 1190-1330, the selected one has a gold marker under it).

Text is read by the repository OCR (RapidOCR through `ocr`/`screen`, so the test cache works). The OCR cannot read three things in this font:
the arrow glyph ⇒ (it eats the next character), the character 敵 (it is never emitted: 敵人 comes out as 人) and a few look-alikes. The reader splits the leading
glyph of a text line before it reads the rest, and it keeps the raw text next to the repaired text with the list of repairs (`fixes`). Nothing is
guessed silently: see `known_text` for the rule that takes a known text.
"""
import difflib
import json
from pathlib import Path
import re
import sys
import unicodedata

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone' / 'tools'))
import layout  # noqa: E402

PANEL = (30, 985, 1040, 1958)      # x1, y1, x2, y2 of the scrolling list on a 1080x2340 frame
SAFE = (60, 1000, 1000, 1945)      # taps and swipes stay inside this box (never the right-edge arrow at x 1030, never the 確定 button)
TAB_Y = (922, 935)
BAND_X = (100, 1000)
PORTRAIT_Y = (1190, 1330)
HEADER_TAP_X = 300
BAND_TAP_X = 300
SIZE = (1080, 2340)


# ---------------------------------------------------------------------------------------------------------------- frames
def load(path):
    data = Path(path).read_bytes()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if frame is None:
        raise ValueError(f'Cannot decode {path}')
    return frame


def gray(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


# ---------------------------------------------------------------------------------------------------------------- screens
_ANCHORS = None


def anchors():
    global _ANCHORS
    if _ANCHORS is None:
        base = layout.LAYOUTS / layout.current_version() / 'stage_info'
        data = json.loads((base / 'anchors.json').read_text(encoding='utf-8'))
        _ANCHORS = []
        for a in data['anchors']:
            color = cv2.imread(str(base / Path(a['file']).name), cv2.IMREAD_COLOR)
            if color is None:
                raise ValueError(f'anchor image {a["file"]} missing')
            # work order 98: the template is turned to gray by the SAME function as the frame (`gray`). `IMREAD_GRAYSCALE` rounds a little differently: a still frame then
            # scored 0.95 against its own template on the flat dark parts of the banner.
            _ANCHORS.append(dict(a, image=gray(color)))
    return _ANCHORS


def match_anchor(frame, a):
    """{score, ratio, ok}: NCC of the anchor in its window, and the brightness ratio at the best place (a dialog dims the whole screen:
    NCC alone does not see a uniform dimming)."""
    t = a['image']
    h, w = t.shape
    m = a.get('margin', 0)
    mx, my = (m, m) if isinstance(m, int) else m   # work order 98: [mx, my] when the art moves up or down with the stage (the 確定 button sits 24 px higher on a stage with a turn limit)
    x1, y1 = max(0, a['x'] - mx), max(0, a['y'] - my)
    win = gray(frame)[y1:a['y'] + h + my, x1:a['x'] + w + mx]
    if win.shape[0] < h or win.shape[1] < w or float(win.std()) < 1:
        return dict(name=a['name'], score=0.0, ratio=0.0, ok=False)
    res = cv2.matchTemplate(win, t, cv2.TM_CCOEFF_NORMED)
    _, score, _, where = cv2.minMaxLoc(res)
    patch = win[where[1]:where[1] + h, where[0]:where[0] + w]
    ratio = float(patch.mean()) / max(1.0, float(t.mean()))
    return dict(name=a['name'], score=round(float(score), 3), ratio=round(ratio, 3),
                ok=bool(score >= a['min_score'] and 0.88 <= ratio <= 1.12))


def tab_state(frame):
    """'info' (關卡資訊 tab open: red), 'team' (隊伍資訊 tab open: blue) or None."""
    info = frame[TAB_Y[0]:TAB_Y[1], 600:900].reshape(-1, 3).mean(0)
    team = frame[TAB_Y[0]:TAB_Y[1], 80:480].reshape(-1, 3).mean(0)
    if info[2] > info[0] + 40 and info[2] > 90:
        return 'info'
    if team[0] > team[2] + 30 and team[0] > 90:
        return 'team'
    return None


def classify(frame):
    """(screen, why). Screens: wave_panel (戰鬥準備 with the 關卡資訊 list), overview (敵技總覽), team_tab (戰鬥準備, 隊伍資訊 open) and
    unknown (anything else: a stage list, a dialog, a refill offer, a battle, a half drawn screen). Pixel tests only."""
    if frame is None or frame.shape[:2] != (SIZE[1], SIZE[0]):
        return 'unknown', 'not a 1080x2340 frame'
    prep = [match_anchor(frame, a) for a in anchors() if a['screen'] == 'prep']
    roles = {a['name']: a.get('role', 'core') for a in anchors()}
    bad = [r['name'] for r in prep if not r['ok'] and roles[r['name']] == 'core']
    if bad:
        return 'unknown', 'not 戰鬥準備 (anchor ' + ', '.join(bad) + ')'
    # Work order 98: the ABILITY bar is not on every 戰鬥準備 (earlier days and some stages have none): without it the panel is taller (it ends near y 2080, not 1958) and the walk's
    # geometry (PANEL, INNER, the proof of the end of a list) was recorded only with the bar. The screen is 戰鬥準備, but this layout is refused with its own reason.
    # Issue #178: the bar holds the ABILITY items of the ACCOUNT, not of the stage: on 2026-12-14 the same stage with the same team has no bar at 18:00 (gods-run/84.png) and has it at 18:09 (gods-run/r5.png). Since
    # 2026-12-15 all 1,311 recorded pictures of real stages have it, and only the free custom stage has none. The present form of the list without the bar is on 3 pictures of ONE wave (high-stages/09, 14, s1/p5-before),
    # so nobody can prove there that the walk sees the last wave. It stays a stop until a whole list is recorded without the bar.
    no_layout = [r['name'] for r in prep if not r['ok'] and roles[r['name']] == 'layout']
    if no_layout:
        return 'unknown', '戰鬥準備 without the ABILITY bar (anchor ' + ', '.join(no_layout) + '): the layout of the panel is not the recorded one. The bar shows the ABILITY items of the account: are they switched off or over? Read this stage by hand, with a picture after each scroll of the wave list'
    tab = tab_state(frame)
    # Work order 98: the colour test alone passed a frame with a popup over the panel (the stage-skill tooltip does not dim the screen). The tab bar must also be the undisturbed tab bar (art of the whole bar).
    tabs = {a['name']: match_anchor(frame, a) for a in anchors() if a['screen'] == 'tab'}
    if tab == 'team' and tabs['tab_team']['ok']:
        return 'team_tab', '戰鬥準備, tab 隊伍資訊'
    if tab != 'info' or not tabs['tab_info']['ok']:
        why = '戰鬥準備 with no tab open (half drawn)' if tab is None else '戰鬥準備, but the tab bar is not the plain tab bar (a popup or a layer over it)'
        return 'unknown', why
    ov = [match_anchor(frame, a) for a in anchors() if a['screen'] == 'overview']
    if ov and all(r['ok'] for r in ov):
        return 'overview', '敵技總覽'
    return 'wave_panel', '戰鬥準備, tab 關卡資訊'


# ---------------------------------------------------------------------------------------------------------------- structure
def _comps(mask, x0, x1, y0, y1, min_area):
    sub = mask[y0:y1, x0:x1].astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(sub, 8)
    return [(int(st[i][0] + x0), int(st[i][1] + y0), int(st[i][2]), int(st[i][3]), int(st[i][4])) for i in range(1, n) if st[i][4] >= min_area]


def bands(frame):
    """Wave headers in view: [{y (rule row), expanded, tap:(x,y)}]. A rule without the arrow (the ornate border under a wave) is not a band."""
    g = gray(frame)
    seg = g[PANEL[1]:PANEL[3], BAND_X[0]:BAND_X[1]]
    frac = (seg > 170).mean(axis=1)
    ys = [PANEL[1] + i for i, v in enumerate(frac) if v > 0.6]
    groups = []
    for y in ys:
        if groups and y - groups[-1][-1] <= 3:
            groups[-1].append(y)
        else:
            groups.append([y])
    out = []
    for grp in groups:
        y = grp[0]
        sub = (g[y + 5:y + 65, 950:1015] > 150).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(sub, 8)
        kind = None
        for i in range(1, n):
            w, h, a = int(st[i][2]), int(st[i][3]), int(st[i][4])
            if a < 100:
                continue
            if w <= 12 and 24 <= h <= 36:
                kind = 'collapsed'
            elif 24 <= w <= 40 and h <= 12:
                kind = 'expanded'
        if kind:
            out.append(dict(y=y, expanded=kind == 'expanded', tap=(BAND_TAP_X, y + 30)))
    out += _clipped_open_band(g, [b['y'] for b in out])
    return out


ARROW_BELOW_RULE = 26      # px from the rule of a wave row to the top of its wide arrow (recorded: 995 -> 1021, 996 -> 1023)
LIST_TOP = 994             # the list scrolls under a fixed frame: a rule above this y is not drawn (recorded: the rule of WAVE 3 was hidden, its arrow showed 5 px higher than usual)


def _clipped_open_band(g, found):
    """Work order 97 (finding 1 of the first live run): an OPEN wave row that the game scrolled a few px too far up has its bright rule under the fixed frame of the list; its wide
    arrow at the right edge still shows. The row is then found by the arrow: [{y (the rule would be here), expanded: True, clipped: True, tap}]. Only an arrow whose rule would lie above the
    visible top of the list counts (arrow top y 1000 to 1019), and only when no rule was found within 12 px, so a wide shape lower in the list is never taken for a wave row."""
    sub = (g[PANEL[1]:PANEL[1] + 60, 950:1015] > 150).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(sub, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in st[i])
        top = PANEL[1] + y
        if a >= 100 and 24 <= w <= 40 and h <= 12 and 1000 <= top <= LIST_TOP + ARROW_BELOW_RULE - 1:
            rule = top - ARROW_BELOW_RULE
            if not any(abs(rule - f) <= 12 for f in found):
                out.append(dict(y=rule, expanded=True, tap=(BAND_TAP_X, rule + 30), clipped=True))
    return out


def _colour_counts(frame, y):
    seg = cv2.cvtColor(frame[max(0, y - 22):y + 22, 140:700], cv2.COLOR_BGR2HSV)
    h, s, v = seg[..., 0], seg[..., 1], seg[..., 2]
    yellow = int(((h >= 20) & (h <= 35) & (s > 150) & (v > 200)).sum())
    red = int((((h <= 6) | (h >= 172)) & (s > 150) & (v > 170)).sum())
    return yellow, red


def headers(frame):
    """Skill and phase rows in view: [{y, x, kind: skill|phase|other, expanded, tap}] top to bottom (white triangle at x 95-135; 165-190 for the skills of a bar)."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    bright = (hsv[..., 2] > 190) & (hsv[..., 1] < 60)
    out = []
    for x, y, w, h, a in _comps(bright, 80, 215, PANEL[1], PANEL[3], 150):
        if not (20 <= w <= 32 and 22 <= h <= 32) or a < 0.45 * w * h:   # a solid triangle, not a character of the text
            continue
        cy = y + h // 2
        yellow, red = _colour_counts(frame, cy)
        kind = 'skill' if yellow > max(60, red) else 'phase' if red > 60 else 'other'
        out.append(dict(y=cy, x=x, kind=kind, expanded=w > h, tap=(HEADER_TAP_X, cy)))
    return sorted(out, key=lambda r: r['y'])


def portraits(frame):
    """The enemy portraits of the open wave, left to right: [{cx, cy, x0, selected, cut}]. A portrait is a 164 px wide block of art; the icons of its
    skills sit in a narrow column to its right. The selected one has a gold marker (a small triangle) under it. `cut`: the block runs into the
    right edge (the row scrolls sideways: more enemies)."""
    top = next((b for b in bands(frame) if b['expanded'] and abs(b['y'] - 996) <= 12), None)
    dy = top['y'] - 996 if top else 0   # the wave row may sit a few px off its place: the rows of the portrait block move with it
    g = gray(frame).astype(np.float32)
    std = g[PORTRAIT_Y[0] + dy:PORTRAIT_Y[1] + dy, 40:1040].std(axis=0)

    def runs_of(mask, lo=0, hi=None):
        runs, s0 = [], None
        for i in range(lo, hi if hi is not None else len(mask)):
            if mask[i] and s0 is None:
                s0 = i
            if not mask[i] and s0 is not None:
                runs.append([s0 + 40, i + 40])
                s0 = None
        if s0 is not None:
            runs.append([s0 + 40, (hi if hi is not None else len(mask)) + 40])
        merged = []
        for a, b in runs:
            if merged and a - merged[-1][1] < 6:
                merged[-1][1] = b
            else:
                merged.append([a, b])
        return merged

    merged = []
    for a, b in runs_of(std > 12):   # low threshold: the dark art of some portraits has little contrast
        if b - a > 200:   # an icon column (or two) has joined the next portrait: look again at the stricter threshold inside the block
            merged += [r for r in runs_of(std > 22, a - 40, b - 40) if r[1] - r[0] >= 50] or [[a, b]]
        else:
            merged.append([a, b])
    out = []
    for a, b in merged:
        if b >= 1035 and b - a >= 12 and a > 700 and a + 164 > 1036:   # anything of a portrait that runs past the right edge (even a sliver): the row has more enemies
            out.append(dict(cx=a + 82, cy=1260, x0=a, selected=False, cut=True))
            continue
        if not 150 <= b - a <= 200:   # an icon column (about 50 px), or a block that is no portrait
            continue
        cx = a + 82
        patch = frame[1343 + dy:1370 + dy, max(0, cx - 25):cx + 25]
        bright = (patch.max(axis=2) > 120) if patch.size else np.zeros((1, 1), bool)
        selected = bool(bright.any())
        # the centre of the gold marker under the portrait: a stable anchor (the left edge of the art moves 2 to 3 px with the column threshold)
        mx = int(max(0, cx - 25) + np.where(bright.any(axis=0))[0].mean()) if selected else None
        out.append(dict(cx=cx, cy=1260, x0=a, selected=selected, cut=False, mx=mx))
    return out


def icon_count(frame, portrait=None):
    """The number of skill icons beside the selected portrait (two columns of up to three icons right of the portrait). An independent count of the
    skill rows of the bar: the walk compares the two. None when no portrait is selected."""
    if portrait is None:
        portrait = next((q for q in portraits(frame) if q['selected']), None)
    if portrait is None:
        return None
    anchor = portrait.get('mx') or portrait['cx']   # centre of the portrait; its right edge is 82 px further, the icons start 12 px after it
    xa, xb = anchor + 82 + 12, min(1040, anchor + 82 + 125)
    sub = frame[1165:1340, xa:xb].astype(np.int16)
    if sub.size == 0:
        return 0
    bg = np.median(sub.reshape(-1, 3), axis=0)
    mask = (np.abs(sub - bg).max(axis=2) > 45).astype(np.uint8)
    mask = cv2.dilate(mask, np.ones((7, 7), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(mask, 8)
    comps = sorted(((int(st[i][0]), int(st[i][1]), int(st[i][2]), int(st[i][3])) for i in range(1, n) if st[i][4] >= 700), key=lambda c: (c[0] // 30, c[1]))
    count = 0
    prev = None
    for x, y, w, h in comps:
        # an icon with a label under it (the `>=20 COM` icon) comes as two pieces, each shorter than an icon (about 50 px): one icon
        if prev and h < 40 and prev[3] < 40 and abs(x - prev[0]) <= 12 and 0 <= y - (prev[1] + prev[3]) <= 12:
            prev = None
            continue
        count += 1
        prev = (x, y, w, h)
    return count


def cut_below(frame):
    """Work order 97: the last view of a skill list is cut by the bottom of the panel (the box of the list is taller than what shows, the frame of the panel hides the last 40 px of the last row; recorded:
    every last view of the live run). True when text ink sits at the bottom of the visible list (y 1880 to 1924) and no closed bar row sits at the bottom (a bar row below the text means that the text above it is
    whole)."""
    g = gray(frame)[1880:1924, 100:880]   # the last text row may start only a few px above the frame of the panel at about y 1925
    if float((g > 150).mean()) < 0.03:
        return False
    return not any(h['kind'] == 'phase' and not h['expanded'] and h['y'] >= 1850 for h in headers(frame))   # a closed bar row at the bottom: the text above it is whole


def peek_inner(frame, shift):
    """The box of the skill list in a view after the wave list was scrolled up by `shift` px (work order 97, review 97 Medium). Its top moves up with the list. Its bottom must move up too: the closed
    wave rows (and their labels) that sit under the open wave are not rows of the list. The bottom is the first closed wave row under the list (when one is in view), at most the bottom of the
    box minus the scroll plus 40 px (the box is taller than what shows)."""
    bottom = min(INNER[3], INNER[3] - shift + 40)
    below = [b['y'] for b in bands(frame) if not b['expanded'] and b['y'] > 1100]
    if below:
        bottom = min(bottom, min(below) - 4)
    return (INNER[0], max(1000, INNER[1] - shift), INNER[2], bottom)


def view_equal(a, b, region=None, tol=0.002):
    """Two frames show the same thing: fewer than `tol` of the pixels of the region differ. Default: the stable part of the whole panel (the animated
    orb at the top right and the arrow at the right edge are left out). `region` = (x1, y1, x2, y2), for example INNER."""
    x1, y1, x2, y2 = region or (60, PANEL[1], 880, PANEL[3])
    return float((cv2.absdiff(gray(a)[y1:y2, x1:x2], gray(b)[y1:y2, x1:x2]) > 24).mean()) < tol


def shift(prev, cur, lo=2, hi=420, region=(100, 1510, 880, 1940)):
    """dy such that the content of `cur` is the content of `prev` moved UP by dy (a swipe up in the skill list), found by the best overlap (coarse search on a
    half size picture, then exact). None when no overlap matches well (a tap changed the content, or the shift is out of range)."""
    x1, y1, x2, y2 = region
    a = cv2.cvtColor(prev[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.int16)
    b = cv2.cvtColor(cur[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.int16)
    n = a.shape[0]
    top = min(hi, n - 60)
    a2, b2 = a[::2, ::2], b[::2, ::2]
    n2 = a2.shape[0]
    coarse = [(float(np.abs(a2[d:] - b2[:n2 - d]).mean()), d * 2) for d in range(max(1, lo // 2), top // 2)]
    if not coarse:
        return None
    _, c = min(coarse)
    best = (1e9, None)
    for dy in range(max(lo, c - 3), min(top, c + 4)):
        d = float(np.abs(a[dy:] - b[:n - dy]).mean())
        if d < best[0]:
            best = (d, dy)
    zero = float(np.abs(a - b).mean())
    if best[1] is None or best[0] > 12.0 or best[0] > 0.6 * zero:
        return None
    return best[1]


def shift_cost(prev, cur, dy, region=(100, 1510, 880, 1940)):
    """Mean absolute difference of the overlap of two views if the content moved up by `dy` (lower is better; None when the overlap is under 40 px). Work order 97: the cost of an
    expected scroll, to compare with the cost of the measured one."""
    x1, y1, x2, y2 = region
    a = cv2.cvtColor(prev[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.int16)
    b = cv2.cvtColor(cur[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.int16)
    n = a.shape[0]
    if dy < 0 or n - dy < 40:
        return None
    return float(np.abs(a[dy:] - b[:n - dy]).mean())


# ---------------------------------------------------------------------------------------------------------------- text
def _t2s():
    from opencc import OpenCC
    return OpenCC('t2s')


_T2S = None
_S2T = None


def t2s(text):
    global _T2S
    if _T2S is None:
        _T2S = _t2s()
    return _T2S.convert(text)


def norm(text):
    """Comparison key: width folded, simplified, no spaces, bullets, arrows or punctuation, the look-alikes of the OCR folded."""
    text = unicodedata.normalize('NFKC', text)
    text = text.replace('撃', '擊').replace('擎', '擊').replace('⇒', '').replace('→', '').replace('＞', '')
    text = t2s(text).casefold()
    return ''.join(c for c in text if c.isalnum() or c in '%≥≤')


def digits(text):
    return re.findall(r'\d+', unicodedata.normalize('NFKC', text))


MARKERS = '火水木光暗心'


def same_markers(a, b):
    """Two texts name the same numbers and the same rune colours (a 火 against a 水 is a different skill, whatever the rest says)."""
    from collections import Counter
    fa, fb = norm(a), norm(b)
    return digits(a) == digits(b) and Counter(c for c in fa if c in t2s(MARKERS)) == Counter(c for c in fb if c in t2s(MARKERS))


def similarity(a, b):
    na, nb = norm(a), norm(b)
    if not na and not nb:
        return 1.0
    return difflib.SequenceMatcher(None, na, nb, autojunk=False).ratio()


# look-alikes that the recogniser returns for real characters of this font (evidence: the hand reading diva/STAGE-INFO.md against the OCR of the same frames)
CONFUSIONS = {'撃': '擊', '擎': '擊', '壤': '壞'}


# simplified characters that the recogniser returns for a real traditional character of this game (each seen on a recorded frame; a table, not a converter: a
# converter turns a legal 后 into 後)
SIMPLIFIED = {'则': '則', '伤': '傷', '唤': '喚', '师': '師', '颠': '顛', '击': '擊', '护': '護', '坏': '壞', '圣': '壘',
              # work order 97, seen on the live run of 2026-12-18 (each is a character that the game never prints; 凈 is the form the OCR gives for 淨, as the operator's hand reading says)
              '属': '屬', '内': '內', '随': '隨', '凈': '淨', '减': '減', '时': '時'}
# 敵 is never emitted by the recogniser: 敵人 comes out as 人. Only the forms that the recorded frames show are repaired (人類, 機械人, 個人 stay).
ENEMY_FORMS = re.compile(r'(?<![敵])人(?=(?:承受|反擊|無視|不會|會|發動|根據|攻擊|生存|造成|額外|受到|首次|第\d))|(?<=對)人(?=造成)|(?<=擊中)人(?=[：:])|(?<=個)人(?=生存)|(?<=當)人(?=受)|(?<=直至)人(?=第)')


def repair(text):
    """(text, fixes): the repairs that are certain for this game's text, each one named in `fixes` (the raw text is kept next to it). 擎/撃 -> 擊, 壤 -> 壞,
    the table SIMPLIFIED, and 人 -> 敵人 in the forms of ENEMY_FORMS only."""
    fixes = []
    out = text
    for wrong, right in list(CONFUSIONS.items()) + list(SIMPLIFIED.items()):
        if wrong in out:
            out = out.replace(wrong, right)
            fixes.append(f'{wrong}->{right}')
    fixed = ENEMY_FORMS.sub('敵人', out)
    if fixed != out:
        fixes.append('人->敵人')
        out = fixed
    return out, fixes


def _s2t_char(c):
    global _S2T
    if _S2T is None:
        from opencc import OpenCC
        _S2T = OpenCC('s2t')
    return _S2T.convert(c)


def simplified_only(text):
    """Characters that only exist in the simplified script: the game never prints them (a misreading of the OCR)."""
    global _S2T
    if _S2T is None:
        from opencc import OpenCC
        _S2T = OpenCC('s2t')
    bad = []
    for c in text:
        if '\u4e00' <= c <= '\u9fff' and t2s(c) == c and _S2T.convert(c) != c:
            bad.append(c)
    return bad


NUMBER_UNITS = {'兆': 10 ** 12, '億': 10 ** 8, '萬': 10 ** 4}


def parse_number(text):
    """'2.59兆' -> (2590000000000, '2.59兆'); '276,535' -> 276535. None when it is not a number."""
    t = unicodedata.normalize('NFKC', text).replace(' ', '').replace(',', '')
    m = re.fullmatch(r'(\d+(?:\.\d+)?)([兆億萬]?)', t)
    if not m:
        return None
    value = float(m[1]) * NUMBER_UNITS.get(m[2], 1)
    return int(round(value))


# ---------------------------------------------------------------------------------------------------------------- OCR
def new_engine():
    """The repository OCR engine (RapidOCR through the `ocr` module, so the test cache replaces it)."""
    import ocr
    return ocr.RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)


class Raw:
    """One OCR box in frame coordinates."""
    __slots__ = ('text', 'score', 'x1', 'y1', 'x2', 'y2')

    def __init__(self, text, score, x1, y1, x2, y2):
        self.text, self.score, self.x1, self.y1, self.x2, self.y2 = text, float(score), int(x1), int(y1), int(x2), int(y2)

    @property
    def cy(self):
        return (self.y1 + self.y2) // 2

    def as_dict(self):
        return dict(text=self.text, score=round(self.score, 3), box=[self.x1, self.y1, self.x2, self.y2])


def ocr_region(engine, frame, x1, y1, x2, y2, pad=0):
    """OCR of one rectangle of the frame; boxes come back in frame coordinates, left to right then top to bottom."""
    crop = frame[y1:y2, x1:x2]
    if pad:
        crop = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    result, _ = engine(crop)
    out = []
    for quad, text, score in result or []:
        if not str(text).strip():
            continue
        xs, ys = [q[0] for q in quad], [q[1] for q in quad]
        out.append(Raw(str(text).strip(), score, x1 + min(xs) - pad, y1 + min(ys) - pad, x1 + max(xs) - pad, y1 + max(ys) - pad))
    return sorted(out, key=lambda r: (r.cy // 20, r.x1))


def rec_line(engine, frame, x1, y1, x2, y2):
    """Recognition only (no detection) of one text line: (text, score) or None. Fast (the detector upsizes a small crop a lot) and exact on one line."""
    crop = cv2.copyMakeBorder(frame[y1:y2, x1:x2], 6, 6, 10, 10, cv2.BORDER_REPLICATE)
    result, _ = engine(crop, use_det=False, use_cls=False, use_rec=True)
    if not result:
        return None
    text, score = result[0][0], result[0][1]
    return (str(text).strip(), float(score)) if str(text).strip() else None


def ocr_panel(engine, frame):
    return ocr_region(engine, frame, PANEL[0], PANEL[1], PANEL[2], PANEL[3])


def _first_runs(frame, raw, n=3):
    g = gray(frame)[max(0, raw.y1 - 2):raw.y2 + 3, max(100, raw.x1 - 8):raw.x2]
    ink = g > 150
    col = ink.any(axis=0)
    runs, s = [], None
    for i, v in enumerate(col):
        if v and s is None:
            s = i
        if not v and s is not None:
            runs.append((s, i))
            s = None
        if len(runs) >= n:
            break
    if s is not None and len(runs) < n:
        runs.append((s, len(col)))
    x0 = max(100, raw.x1 - 8)
    out = []
    for a, b in runs:
        sub = ink[:, a:b]
        ys = np.where(sub.any(axis=1))[0]
        out.append(dict(x1=x0 + a, x2=x0 + b, w=b - a, h=int(ys.max() - ys.min() + 1) if len(ys) else 0))
    return out


CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩'


def _ring_left_of(frame, raw):
    """A circled number (a ring of 34x34 px) just left of the text box: the recogniser leaves it out of the box."""
    x0 = max(100, raw.x1 - 52)
    g = gray(frame)[max(0, raw.y1 - 3):raw.y2 + 3, x0:max(x0 + 1, raw.x1 - 4)]
    if g.size == 0:
        return False
    ink = g > 150
    cols = np.where(ink.any(axis=0))[0]
    rows = np.where(ink.any(axis=1))[0]
    if len(cols) == 0 or len(rows) == 0:
        return False
    w, h = cols.max() - cols.min() + 1, rows.max() - rows.min() + 1
    sub = ink[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
    return 28 <= w <= 42 and 28 <= h <= 42 and 0.15 <= sub.mean() <= 0.5


def leading_glyph(frame, raw):
    """(glyph, rest_x): the bullet `•` (a small round dot, 9x10 px) or the arrow `⇒` (34x24 px) at the left of a text line, and where the text after it
    starts. (None, None) for a line without one. The text of a skill under a phase row is indented 70 px more, so the position says nothing: the shape does."""
    runs = _first_runs(frame, raw)
    ring = _ring_left_of(frame, raw)
    if ring:
        return 'ring', raw.x1
    if len(runs) < 2:
        return None, None
    first, nxt = runs[0], runs[1]
    if nxt['x1'] - first['x2'] < 6:
        return None, None
    if first['w'] <= 14 and first['h'] <= 14:
        return '•', nxt['x1']
    if 30 <= first['w'] <= 38 and 22 <= first['h'] <= 27 and nxt['x1'] - first['x2'] >= 8:
        return '⇒', nxt['x1']
    return None, None


class Line:
    __slots__ = ('y', 'x', 'text', 'raw', 'score', 'glyph', 'fixes', 'box')

    def __init__(self, y, x, text, raw, score, glyph, fixes, box):
        self.y, self.x, self.text, self.raw, self.score, self.glyph, self.fixes, self.box = y, x, text, raw, score, glyph, fixes, box

    def as_dict(self):
        return dict(y=self.y, text=self.text, raw=self.raw, score=round(self.score, 3), glyph=self.glyph, fixes=self.fixes, box=list(self.box))


def read_body_line(engine, frame, raw):
    """A text line of a skill: split the leading glyph, read the rest again, repair. The recogniser reads `⇒ 才` as one blob and loses the 才."""
    glyph, rest_x = leading_glyph(frame, raw)
    score, text, x = raw.score, raw.text, raw.x1
    if glyph is None and raw.text[:1] in CIRCLED:
        glyph, text = raw.text[0], raw.text[1:].lstrip()
        rest_x = None
    if glyph == 'ring':
        again = rec_line(engine, frame, raw.x1 - 4, max(0, raw.y1 - 3), min(PANEL[2], raw.x2 + 8), raw.y2 + 3)
        if again:
            text, score = again
        digit = rec_line(engine, frame, max(100, raw.x1 - 50), max(0, raw.y1 - 3), raw.x1 - 6, raw.y2 + 3)
        glyph = 'ring' + (digit[0] if digit and digit[0] else '')
    elif glyph and rest_x is not None:
        again = rec_line(engine, frame, max(100, rest_x - 6), max(0, raw.y1 - 3), min(PANEL[2], raw.x2 + 8), raw.y2 + 3)
        if again:
            text, score = again
            x = rest_x
    fixed, fixes = repair(text)
    return Line(raw.cy, x, fixed, raw.text, score, glyph, fixes, (raw.x1, raw.y1, raw.x2, raw.y2))


# ---------------------------------------------------------------------------------------------------------------- known skills
def load_known(*paths):
    """Known skill texts: [{title, text, source}] from JSON files. Formats: the seed list of this tool ([{title, text, source}]) and the wiki dump
    es.json ({id: {name, title?, effect}}, source 'wiki'). A later file does not replace an earlier entry of the same title and text."""
    out = []
    for path in paths:
        if not path:
            continue
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if isinstance(data, dict):
            for key, e in data.items():
                title = e.get('title')
                if title and e.get('effect'):
                    out.append(dict(title=title, text=re.sub(r'\s*/\s*/?\s*', ' ', e['effect']).strip(), source=f'wiki:{key}'))
        else:
            for e in data:
                out.append(dict(title=e['title'], text=e.get('text', ''), source=e.get('source', Path(path).name)))
    return out


def _title_core(title):
    return re.sub(r'[【】\[\]]', '', title)


# characters that the recogniser drops without a trace (a rare glyph); a known text may restore them, nothing else
DROPPABLE = '屬疊禦敵積擊才鎖繼'


def fold(text):
    """Comparison form for the known-text rule: width folded, no spaces, punctuation, bullets or arrows. The script is NOT folded (a simplified character is a difference)."""
    text = re.sub(r'(?<=\d)[,·](?=\d)', '.', unicodedata.normalize('NFKC', text))   # 1,5 and 1·5 are 1.5 (never 15)
    return ''.join(c for c in text if c.isalnum() or c in '%≥≤.+-<>=/')   # signs and the decimal point stay: 1.5 is not 15, CD+1 is not CD-1


def agrees(phone, known, limit=3):
    """True when the phone text IS the known text, or is the known text with at most `limit` characters of DROPPABLE missing. Any other difference (a substitution,
    an added character, a missing negation, number, unit, comparison or colour) is a difference: the phone text stays."""
    a, b = fold(phone), fold(known)
    if a == b:
        return True
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    dropped = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        if tag == 'insert' and all(c in DROPPABLE for c in b[j1:j2]):
            dropped += j2 - j1
            continue
        return False
    return dropped <= limit and same_markers(phone, known)


def find_known(title, known):
    """The known entries whose title IS the phone title (same rule as the text: equal, or with dropped glyphs, same digits and rune colours). ([], 0) when none.
    A different title of the same look (another colour, another number) never matches. Returns (entries, 1.0 or 0.0)."""
    core = _title_core(title)
    found = [e for e in known if agrees(core, _title_core(e['title'])) and digits(core) == digits(_title_core(e['title']))]
    if not found:
        return [], 0.0
    exact = [e for e in found if fold(_title_core(e['title'])) == fold(core)]
    return (exact or found), 1.0


def known_text(title, ocr_text, known):
    """The rule of the work order, strict: the title names known entries; the known text is TAKEN only when the phone text IS that text or lacks characters of
    DROPPABLE (`agrees`). Otherwise the phone text stays and the entry says `differs_from_known` with both texts. Returns dict(status: confirmed | differs | none,
    text, known, source, similarity, title)."""
    entries, _ = find_known(title, known)
    if not entries:
        return dict(status='none', text=ocr_text, known=None, source=None, similarity=0.0, title=None)
    scored = sorted(((similarity(ocr_text, e['text']), e) for e in entries), key=lambda t: -t[0])
    for sc, e in scored:
        if agrees(ocr_text, e['text']):
            return dict(status='confirmed', text=e['text'], known=e['text'], source=e['source'], similarity=round(sc, 3), title=e['title'])
    best, entry = scored[0]
    return dict(status='differs', text=ocr_text, known=[dict(text=e['text'], source=e['source'], similarity=round(sc, 3)) for sc, e in scored[:3]],
                source=entry['source'], similarity=round(best, 3), title=entry['title'])


# ---------------------------------------------------------------------------------------------------------------- one enemy section
INNER = (100, 1530, 1000, 1940)      # the skill list inside the open wave (it scrolls by itself; the wave header, portraits and numbers stay)
STICKY = (1380, 1500)                # name, CD and the three numbers of the enemy (y range at the top state of a wave)
LOW_SCORE = 0.85
CD_RE = re.compile(r'^CD\s*(\d+)\s*(\(\s*\d+\s*\))?$', re.I)


def parse_sticky(raws, frame=None):
    """Name, CD, HP, ATK, DEF from the OCR boxes of the fixed part (y 1380-1500) of one frame. Missing parts are None."""
    box = [r for r in raws if STICKY[0] <= r.cy <= STICKY[1]]
    out = dict(name=None, name_score=None, cd=None, hp=None, atk=None, defense=None, boxes=[r.as_dict() for r in box])
    out['icons'] = icon_count(frame) if frame is not None else None
    cd = next((r for r in box if r.x1 > 780 and CD_RE.match(r.text.replace(' ', ' ').strip())), None)
    if cd:
        m = CD_RE.match(cd.text.strip())
        out['cd'] = f'{m[1]}{m[2].replace(" ", "") if m[2] else ""}'
        names = [r for r in box if abs(r.cy - cd.cy) <= 22 and r.x2 < 800]
    else:
        names = [r for r in box if r.cy < STICKY[0] + 60 and r.x2 < 800]
    if names:
        out['name'] = ''.join(r.text for r in sorted(names, key=lambda r: r.x1))
        out['name_score'] = min(r.score for r in names)
    nums = [r for r in box if r.cy > (cd.cy + 30 if cd else STICKY[0] + 70) and parse_number(r.text) is not None]
    for r in nums:
        key = 'hp' if r.x1 < 420 else 'atk' if r.x1 < 700 else 'defense'
        if out[key] is None:
            out[key] = dict(text=r.text.replace(' ', ''), value=parse_number(r.text), score=round(r.score, 3))
    return out


def stats_agree(readings):
    """Combine the sticky readings of several captures: every field must agree (same parsed value). (merged, disagreements)."""
    merged, bad = {}, []
    icons = [r.get('icons') for r in readings if r.get('icons') is not None]
    merged['icons'] = icons[0] if icons and len(set(icons)) == 1 else None
    if icons and len(set(icons)) > 1:
        bad.append(f'icons: captures disagree {sorted(set(icons))}')
    for key in ('name', 'cd', 'hp', 'atk', 'defense'):
        vals = []
        for r in readings:
            v = r.get(key)
            if v is None:
                continue
            vals.append(v['value'] if isinstance(v, dict) else v)
        if key == 'name' and len(set(vals)) > 1 and len({norm(v) for v in vals}) == 1:
            # work order 97: the same name in two scripts (號 / 号, 宮 / 宫) is the same name: the traditional one stays (the game never prints a simplified-only character)
            best = min(dict.fromkeys(vals), key=lambda v: len(simplified_only(v)))
            vals = [best] * len(vals)
            readings = [dict(r, name=best) if r.get('name') is not None else r for r in readings]
        if not vals:
            merged[key] = None
            bad.append(f'{key}: not read')
        elif len(set(vals)) > 1 and key == 'name':
            # work order 97: two different readings of a NAME (not only another script): the reading with the better score stays, flagged (the numbers stay None: a wrong number is worse than none)
            best = max((r for r in readings if r.get('name') is not None), key=lambda r: r.get('name_score') or 0)
            merged[key] = best['name']
            bad.append(f'{key}: captures disagree {sorted(set(map(str, vals)))}; the better score is shown')
        elif len(set(vals)) > 1:
            merged[key] = None
            bad.append(f'{key}: captures disagree {sorted(set(map(str, vals)))}')
        elif len(vals) < 2:
            merged[key] = next((r[key] for r in readings if r.get(key) is not None))
            bad.append(f'{key}: read once')
        else:
            merged[key] = next((r[key] for r in readings if r.get(key) is not None))
    return merged, bad


def _subsequence(small, big):
    it = iter(big)
    return all(c in it for c in small)


def known_name(name, names):
    """(name, note, basis): the enemy name against the known names (hand readings). Basis, as for the skills: `known` = the phone name IS a known name (same after the script folding: 宫 and
    宮 are one name); `restored` = the phone name lacks at most two glyphs of exactly one known name that it is a part of (the OCR drops a rare glyph with a high score: 鳶一折紙 comes out as
    一折; NO drop list for names, so this is for the eye); `unverified` = no known name: the phone text stays (also when it is right: the OCR cannot tell). Review 97 Medium: only `known` is
    a name that needs no look. `names`: [{name, source}]."""
    if not name:
        return name, None, 'unverified'
    key = norm(name)
    exact = [n for n in names if norm(n['name']) == key]
    if exact:
        return exact[0]['name'], (None if exact[0]['name'] == name else f'name {name} -> {exact[0]["name"]} (script of the OCR)'), 'known'
    cands = [n for n in names if len(key) >= 2 and _subsequence(key, norm(n['name'])) and len(norm(n['name'])) - len(key) <= 2]
    if len(cands) == 1:
        return cands[0]['name'], f'name {name} -> {cands[0]["name"]} (the OCR dropped {len(norm(cands[0]["name"])) - len(key)} glyph(s); the known name contains what the phone read)', 'restored'
    bad = simplified_only(name)
    return name, (f'name {name}: no known name; simplified-only character(s) {"".join(bad)} left' if bad else f'name {name}: no known name'), 'unverified'


def load_names(path):
    """Known enemy names: [{name, source}] from a JSON list."""
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []


def one_bar(phases, skills, bar):
    """Work order 97 (finding 4 of the first live run): the skills of ONE bar are always the `skills` of that bar, where they were read from. The list of the first bar shows its row 第 1 階段
    above the skills (they came as the skills of that row); when bar 2 opens the list jumps and the row of bar 2 sits above the view (its skills came as plain skills). Both are the skills
    of the bar: the phase row stays as the label (and its note), its skills move."""
    if bar is None:
        return phases, skills
    moved = list(skills) + [s for p in phases for s in p['skills']]
    for p in phases:
        p['skills'] = []
    return phases, moved


class Item:
    """One row of the skill list in document coordinates: a header (skill | phase) or a text line."""
    __slots__ = ('doc_y', 'kind', 'text', 'line', 'score', 'edge', 'shot', 'x', 'expanded', 'tri_x', 'y', 'y1', 'y2', 'room')

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


def _yellow_row(frame, y):
    return _colour_counts(frame, y)[0] > 60


def frame_items(engine, frame, shot_index, offset, raws=None, inner=None):
    """The list rows that one frame shows, in document coordinates (offset = scroll of this frame against the first one). `inner`: the box of the list in THIS frame (work order 97: the view
    after a scroll of the wave list has the box higher up); default INNER."""
    inner = inner or INNER
    raws = raws if raws is not None else ocr_panel(engine, frame)
    hdr = headers(frame)
    hdr_y = {h['y'] for h in hdr}
    items, used = [], set()
    for h in hdr:
        if h['y'] < inner[1] - 10 or h['y'] > inner[3] + 10:
            continue
        parts = [r for r in raws if abs(r.cy - h['y']) <= 20 and r.x1 >= h['x'] + 20 and r.x1 < 950]
        if not parts:
            parts = []
        for r in parts:
            used.add(id(r))
        text = re.sub(r'STAT$', '', ''.join(r.text for r in sorted(parts, key=lambda r: r.x1)).strip())   # the label of the icon at the right edge
        score = min((r.score for r in parts), default=0.0)
        items.append(Item(doc_y=h['y'] + offset, y=h['y'], kind=h['kind'], text=text, score=score, expanded=h['expanded'], shot=shot_index,
                          tri_x=h['x'], x=min((r.x1 for r in parts), default=h['x'] + 40), edge=False, room=min(h['y'] - inner[1], inner[3] - h['y'])))
    body = [r for r in raws if id(r) not in used and r.cy >= inner[1] - 10 and r.cy <= inner[3] + 20 and r.x1 > 60]
    for r in sorted(body, key=lambda r: r.cy):
        if r.x1 > 880:   # an icon, a number tag, a stray glyph at the right edge
            continue
        edge = r.y1 < inner[1] - 2 or r.y2 > inner[3]
        # a title that wraps to a second row is yellow and has no triangle of its own
        if any(it.kind == 'skill' and 0 < r.cy - it.y < 80 and it.shot == shot_index for it in items) and _yellow_row(frame, r.cy) and not any(abs(r.cy - y) < 15 for y in hdr_y):
            owner = max((it for it in items if it.kind in ('skill', 'phase') and it.y < r.cy and it.shot == shot_index), key=lambda it: it.y)
            if r.cy - owner.y < 80:
                owner.text += r.text
                owner.score = min(owner.score, r.score)
                continue
        if r.text.strip() in ('', '▼', '▶'):
            continue
        line = None if edge else read_body_line(engine, frame, r)
        if line is None:
            line = Line(r.cy, r.x1, repair(r.text)[0], r.text, r.score, None, repair(r.text)[1], (r.x1, r.y1, r.x2, r.y2))
        items.append(Item(doc_y=r.cy + offset, y=r.cy, kind='line', text=line.text, line=line, score=line.score, edge=edge, shot=shot_index, x=line.x,
                          y1=r.y1, y2=r.y2, room=min(r.cy - inner[1], inner[3] - r.cy)))
    return sorted(items, key=lambda it: it.doc_y)


def merge_items(per_shot, tol=16):
    """Put the rows of all frames of one section into one list. Rows of two frames within `tol` px of document y are the same row; the frame where the
    row sits farthest from the box edge wins (a row at the edge is half drawn and misread). A header and a line never merge."""
    allit = [it for items in per_shot for it in items]
    allit.sort(key=lambda it: it.doc_y)
    groups = []
    for it in allit:
        for g in groups:
            if g[0].kind == it.kind and abs(g[0].doc_y - it.doc_y) <= tol and g[0].shot != it.shot:
                g.append(it)
                break
        else:
            groups.append([it])

    def room(it):
        return it.room if it.room is not None else min(it.y - INNER[1], INNER[3] - it.y)
    out = []
    for g in groups:
        best = max(g, key=lambda it: (not it.edge, room(it), it.score))
        out.append(best)
    return sorted(out, key=lambda it: it.doc_y)


def join_segments(lines):
    """Lines of one skill -> segments ['• text', '⇒ text', ...]. A line without a glyph continues the segment before it when that one has a glyph or
    does not end a sentence."""
    segs = []
    for ln in lines:
        glyph = ln.glyph
        text = ln.text.strip()
        if glyph:
            segs.append([glyph, text])
        elif segs and (segs[-1][0] or not re.search(r'[。）)」]$', segs[-1][1])):
            segs[-1][1] += ('' if re.match(r'[，。、）)」]', text) else ' ') + text
        else:
            segs.append([None, text])
    return segs


def split_badge(title):
    """(title, badge): the text after the closing bracket of the title is the label of the icon at the right edge of the row (`【≥30連擊盾】30`, `【凈世】STAT`), not a part of the title.
    Work order 97. A title without a closing bracket is returned as it is."""
    i = title.find('】')
    if i < 0:
        return title, ''
    return title[:i + 1], title[i + 1:].strip()


# misreadings of a whole title part that the recorded frames show (work order 97): 首 as 百, 態 as 熊. A title only: a text keeps what the phone read.
TITLE_FORMS = {'百攻CD': '首攻CD', '狀熊': '狀態'}


def clean_title(title):
    out = re.sub(r'\s+', '', title)
    for wrong, right in SIMPLIFIED.items():
        out = out.replace(wrong, right)
    for wrong, right in CONFUSIONS.items():
        out = out.replace(wrong, right)
    for c in simplified_only(out):
        out = out.replace(c, _s2t_char(c))
    for wrong, right in TITLE_FORMS.items():   # last: the OCR gave `状熊` (a simplified 状), which the steps above first turn into `狀熊`
        out = out.replace(wrong, right)
    return out


R_TOP, R_BOTTOM = 1480, 1958   # the rows of a skill crop stay inside the skill list (and its edge)


def number_rings(lines):
    """Circled numbers: the recogniser reads the ring badly (① comes back as ① or 1, ② as 2 or ?), and the rows of one skill are numbered in order. The k-th ring
    of the skill is the k-th circled number; a ring whose own reading is a different digit is named in the returned flags."""
    flags, k = [], 0
    for ln in lines:
        if ln.glyph and ln.glyph.startswith('ring'):
            read = ln.glyph[4:5]
            digit = CIRCLED.index(read) + 1 if read and read in CIRCLED else int(read) if read.isdigit() else None
            if digit is not None and digit != k + 1:
                flags.append(f'ring {k + 1} read as {read}')
            ln.glyph = CIRCLED[k] if k < len(CIRCLED) else '◦'
            k += 1
    return flags


def finish_skill(sk, known):
    """One skill of the document: the repaired OCR text, the known-text rule, confidence and flags."""
    lines = [it.line for it in sk['line_items']]
    ring_flags = number_rings(lines)
    segs = join_segments(lines)
    ocr_text = ' '.join((f'{g} ' if g else '') + t for g, t in segs).strip()
    title_raw, badge = split_badge(sk['title'])
    title = clean_title(title_raw)
    entries, _ = find_known(title, known)
    shown_title = title
    if entries:
        shown_title = entries[0]['title'] if len({e['title'] for e in entries}) == 1 else title
    kt = known_text(shown_title, ocr_text, known) if entries else dict(status='none', text=ocr_text, known=None, source=None, similarity=0.0, title=None)
    flags = []
    scores = [it.score for it in sk['line_items'] if not it.edge] or [0.0]
    low = [it for it in sk['line_items'] if it.score < LOW_SCORE and not it.edge]
    edge = [it for it in sk['line_items'] if it.edge]
    if sk['title_score'] < LOW_SCORE and kt['status'] == 'none':
        flags.append(f'title read with low confidence ({sk["title_score"]})')
    if not sk['expanded']:
        flags.append('the skill was not open (no text read)')
    elif not lines:
        flags.append('no text lines were read under the title')
    if low and kt['status'] != 'confirmed':
        flags.append(f'{len(low)} text line(s) with OCR confidence below {LOW_SCORE}')
    if edge and kt['status'] != 'confirmed':
        flags.append(f'{len(edge)} line(s) only half in view (box edge)')
    flags += ring_flags
    if sk.get('plain'):
        flags.append('a skill row without a title triangle (a plain text line with its own icon): read as a skill, check the crop')
    suspect = simplified_only(ocr_text)
    if suspect:
        flags.append('simplified-only characters left: ' + ''.join(suspect))
    fixes = sorted({f for ln in lines for f in ln.fixes})
    if kt['status'] == 'confirmed':
        basis, conf = 'confirmed_by_known', 'high'
    elif kt['status'] == 'differs':
        basis, conf = 'phone_ocr_differs_from_known', 'low'
        flags.append('differs_from_known')
    else:
        # the recogniser drops rare glyphs with a high line score (measured out of sample: a third of the new texts had a dropped or wrong glyph and no low score):
        # a text with no known partner is for the eye, always
        basis, conf = 'phone_ocr', 'unverified'
        flags.append('text not verified: no known text for this title; the OCR can drop a character without a low score')
    by_shot = {}
    for k, y in sk.get('marks', []):
        lo, hi = by_shot.get(k, (y, y))
        by_shot[k] = (min(lo, y), max(hi, y))
    regions = [dict(shot=k, y1=max(R_TOP, lo - 45), y2=min(R_BOTTOM, hi + 45)) for k, (lo, hi) in sorted(by_shot.items())]
    return dict(title=shown_title, title_ocr=title_raw, badge=badge, regions=regions, title_known=bool(entries), text=kt['text'], text_ocr=ocr_text, basis=basis, source='phone',
                confirmed_by=kt['source'] if kt['status'] == 'confirmed' else None, known=kt['known'] if kt['status'] == 'differs' else None,
                known_similarity=kt['similarity'], confidence=conf, min_line_score=round(min(scores), 3), fixes=fixes,
                lines=[dict(glyph=ln.glyph, text=ln.text, raw=ln.raw, score=round(ln.score, 3)) for ln in lines], flags=flags,
                needs_look=basis != 'confirmed_by_known' or bool(flags), expanded=sk['expanded'])


def skills_of(items, known):
    """Merged document rows -> (phases, top_skills, flags). `phases`: [{label, number, note, skills}]; skills of an enemy without phase rows are `top_skills`."""
    phases, current_phase, current, top, flags = [], None, None, [], []
    for it in items:
        if it.kind == 'phase':
            m = re.search(r'(\d)', unicodedata.normalize('NFKC', it.text))
            current_phase = dict(label=re.sub(r'\s+', '', it.text), number=int(m[1]) if m else len(phases) + 1, skills=[], note_items=[], expanded=it.expanded)
            phases.append(current_phase)
            current = None
        elif it.kind == 'skill':
            current = dict(title=re.sub(r'\s+', '', it.text), title_score=round(it.score, 3), expanded=it.expanded, line_items=[], tri_x=it.tri_x, marks=[(it.shot, it.y)])
            (current_phase['skills'] if current_phase else top).append(current)
        elif it.kind == 'line':
            left = current is not None and it.line.box[0] < current['tri_x'] - 5   # starts left of the rows' triangles: not text of the open skill
            if current_phase is not None and (current is None or left):
                current_phase['note_items'].append(it)
            elif current_phase is None and left:
                m = re.match(r'^([^：:]{1,12})[：:](.*)$', it.line.text.strip())
                if m:   # a skill row that has no triangle (`攻前盾：敵人無視...` with its own icon): a skill of its own
                    it.line.text = m[2].strip()
                    current = dict(title=f'【{m[1].strip()}】', title_score=round(it.score, 3), expanded=True, line_items=[it], tri_x=it.line.box[0] + 5, plain=True,
                                   marks=[(it.shot, it.y)])
                    top.append(current)
                elif current.get('plain'):
                    current['line_items'].append(it)
                    current['marks'].append((it.shot, it.y))
                else:
                    flags.append('note: ' + it.line.text.strip())   # a label under the list (a name): kept, not a skill
            elif current is not None:
                current['line_items'].append(it)
                current['marks'].append((it.shot, it.y))
            else:
                flags.append(f'text before the first header (document y {it.doc_y})')
    for ph in phases:
        segs = join_segments([it.line for it in ph['note_items']])
        ph['note'] = ' '.join((f'{g} ' if g else '') + t for g, t in segs).strip()
        ph['skills'] = [finish_skill(sk, known) for sk in ph['skills']]
        del ph['note_items']
    return phases, [finish_skill(sk, known) for sk in top], flags


def only_bar(phases, bar, flags):
    """A section is ONE bar: of the bar rows in its document keep the row of that bar (the row of the next bar, closed, sits at the end of the list and the closed
    row of an earlier bar above it). No bar rows (an enemy without bars): nothing to do."""
    if bar is None or not phases:
        return phases, flags
    keep = [p for p in phases if p['number'] == bar and p['skills'] or p['number'] == bar and p['expanded']]
    if not keep:
        keep = [p for p in phases if p['expanded']][:1]
        flags = flags + [f'bar {bar}: no bar row with that number was read; took the open one']
    if len(keep) > 1:
        flags = flags + [f'bar {bar}: {len(keep)} rows with that number; merged']
        first = keep[0]
        for p in keep[1:]:
            first['skills'] += p['skills']
        keep = [first]
    return keep, flags


NO_ICON_TITLES = ('首攻CD',)   # a skill row that has no icon beside the portrait (recorded: 【首攻 CD1】)


def icon_flags(icons, phases, skills):
    """Completeness check: the icons beside the portrait against the skill rows read for the bar (rows without an icon by nature are left out). A difference is a flag."""
    rows_all = list(skills) + [s for p in phases for s in p['skills']]
    rows = sum(1 for s in rows_all if not any(k in fold(s['title']) for k in NO_ICON_TITLES))
    if icons is None:
        return ['icons beside the portrait could not be counted']
    if icons != rows:
        return [f'{icons} skill icon(s) beside the portrait, {rows} skill row(s) read']
    return []
