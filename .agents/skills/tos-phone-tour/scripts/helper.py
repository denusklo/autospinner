"""Read the helper list of 戰鬥準備 and select an approved helper (work order 71). See help/helper.txt (`helper.py --help`).

  helper.py read FRAME            list the helpers on a saved frame (no input);  read --live RUN_DIR  captures the screen first
  helper.py select RUN --card N   open the wanted helper (row tap, then 選擇) and confirm it on the next frames; never presses 確定
  helper.py preset FRAME          read-only: the tab bar and team strip of 戰鬥準備 (the 預設隊伍 tab)

Row geometry, the portrait template and the dialog layout are those of layout 2026.700 (1080x2340). Cards are identified by a portrait
match against the scan crops (cards-export-*/crops): the art is cut at its native scale, so a normalized cross-correlation of the
top of the interior crop at a fixed offset is enough. OCR reads the owner name, the badge (官方戰友 / 朋友 / 公會成員) and the card
name of an official helper. Unknown stays unknown: a row with no confident portrait match has no card.
"""
import argparse
import csv
from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adb_seam  # noqa: E402  (work order 69: the one seam that decides which adb is started)
import helptext  # noqa: E402
import screen  # noqa: E402
from ocr import contains, normalize  # noqa: E402

REPO = HERE.parents[3]
W, H = 1080, 2340

# ---- layout 2026.700, native pixels ----------------------------------------------------------------------------------------
PITCH = 210.9                  # distance of two list rows
LIST_TOP, LIST_BOTTOM = 170, 2140   # the rows live between the header and the tab bar (選擇戰友 / 招募傭兵)
NAME_DY, CHIP_DY, ART_DY, MAX_DY = 48, 120, 25, 163   # offsets from the y of the badge text (官方戰友, 朋友 Lv. N, 公會成員 Lv. N)
TAP_X = 540                    # a row is tapped on its name line, between the name and the badge
ART_X = 63                     # left edge of the 116 px interior crop in a list row
FACE = (slice(0, 62), slice(10, 106))   # the part of a scan crop that is matched (the overlay 使用中 sits below it)
MARGIN = 8                     # search margin of the portrait window
MATCH_MIN, MATCH_GAP = 0.80, 0.10   # a portrait is a candidate from 0.80 on; it is NAMED only as an exact copy (EXACT_MIN) with a lead of 0.10 over the best OTHER card (known cards 0.93 to 0.99, others <= 0.58)
# Work order 86 (C): another FORM of the same character looks almost like the scan crop (arena 12-14: the guild helper 染香仙韻 ‧ 妲己 No. 2962 scored 0.86 in the list and
# 0.88 in its dialog against the scan crop of 染香綺狐 ‧ 妲己 No. 2770, which was the only 妲己 of the gallery). A score between MATCH_MIN and EXACT_MIN is NEVER a name: the row is
# `near` (candidates are reported, no card is named) and only the dialog name decides. The same holds when another card of the same CHARACTER (the text after the dot of the
# name) scores within FAMILY_CLOSE of the best.
EXACT_MIN = 0.90
FAMILY_CLOSE = 0.25
DIALOG_ART_X, DIALOG_ART_DY = 174, 6   # helper dialog: face template at (174, y of the LV line + 6)
HELPER_SLOT = (889, 450, 1075, 606)    # the art sits at y 504 with the tab bar (relic stages) and at y 470 without it (arena)    # 戰鬥準備: the helper slot is the right-most slot of the team strip
# the leader slot and the helper slot show the art at native scale; the four middle slots are smaller (scale unverified): not read
STRIP_SLOTS = {0: (20, 450, 230, 606), 5: HELPER_SLOT}
TABS = {'my': (340, 386, 540, 444), 'preset': (546, 386, 752, 444)}   # 我的隊伍 / 預設隊伍 (layout 2026.700, version with the tab bar)
SWIPE = (540, 1800, 540, 800, 800)     # x1 y1 x2 y2 duration ms: one list page less than the list height, slow (little fling)
MAX_SCROLLS = 6
TAP_MAX_Y = 2100               # the band below holds the tab bar (招募傭兵) and the 確定 / entry button: this tool never taps there

# ---- exit codes ------------------------------------------------------------------------------------------------------------
OK, REFUSED, NOT_FOUND, UNCERTAIN, DEVICE = 0, 1, 2, 3, 4


class Stop(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


# ---- gallery of known portraits --------------------------------------------------------------------------------------------
def main_folder():
    done = subprocess.run(['git', '-C', str(REPO), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    return Path(done.stdout.strip()).parent if done.returncode == 0 and done.stdout.strip() else REPO


def default_gallery_dir():
    env = os.environ.get('TOS_CARDS_EXPORT')
    if env:
        return Path(env)
    for base in dict.fromkeys([REPO, main_folder()]):
        found = sorted((base / 'phone' / 'datasets').glob('cards-export-*/inventory.csv'))
        if found:
            return found[-1].parent
    raise Stop(REFUSED, 'No card gallery: set TOS_CARDS_EXPORT or --gallery DIR (a folder with inventory.csv and crops/, e.g. phone/datasets/cards-export-20261209).')


def character_of(name):
    """The character of a card name: the text after the last dot (染香綺狐 ‧ 妲己 -> 妲己; 情深狐思 ‧ 蘇妲己 is another character), normalized. '' when the name has no dot."""
    parts = re.split(r'[‧·・•]', name or '')
    return normalize(parts[-1]) if len(parts) > 1 else ''


@dataclass
class Identity:
    """What the portrait window says. kind: exact (a card is named) | near (candidates, no name) | none. CARD only for exact. NEAR: [(card id, name, score)] of the
    candidates (score from MATCH_MIN, or a close family member) for kind near. SCORE/SECOND: the best score and the best of another card."""
    kind: str
    card: str
    score: float
    second: float
    near: list = field(default_factory=list)

    def ids(self):
        return {self.card} if self.card else {c for c, _, _ in self.near}

    def key(self):
        return ('exact', self.card) if self.card else ('near', tuple(sorted(c for c, _, _ in self.near)))


class Gallery:
    """Face templates of the scan crops. A card may have several crops; the best score counts."""

    def __init__(self, entries, source=''):
        self.entries = entries     # (card_id, name, template)
        self.source = source
        self.names = {}
        for cid, name, _ in entries:
            self.names.setdefault(cid, name)

    @classmethod
    def load(cls, folder=None):
        folder = Path(folder) if folder else default_gallery_dir()
        table = folder / 'inventory.csv'
        if not table.is_file():
            raise Stop(REFUSED, f'No gallery table {table}.')
        entries = []
        with table.open(encoding='utf-8', newline='') as handle:
            for row in csv.DictReader(handle):
                cid, crop = (row.get('card_id') or '').strip(), (row.get('crop') or '').strip()
                if not cid or not crop:
                    continue
                image = cv2.imdecode(np.fromfile(str(folder / crop), np.uint8), cv2.IMREAD_COLOR) if (folder / crop).is_file() else None
                if image is None or image.shape != (116, 116, 3):
                    continue
                entries.append((cid, row.get('name', ''), np.ascontiguousarray(image[FACE])))
        if not entries:
            raise Stop(REFUSED, f'The gallery {folder} has no usable crop.')
        return cls(entries, str(folder))

    def scores(self, window):
        """card id -> best normalized correlation of any crop of that card inside the window (scale 1)."""
        best = {}
        th, tw = FACE[0].stop, FACE[1].stop - FACE[1].start
        if window is None or window.shape[0] < th or window.shape[1] < tw:
            return best
        for cid, _, tpl in self.entries:
            score = float(cv2.matchTemplate(window, tpl, cv2.TM_CCOEFF_NORMED).max())
            if score > best.get(cid, -1.0):
                best[cid] = score
        return best

    def identify_ext(self, window, exact_min=None):
        """Identity of the portrait window (work order 86). A card is NAMED only when the portrait is an exact copy of its scan crop: score from EXACT_MIN, MATCH_GAP over
        the best other card, and no other card of the same character within FAMILY_CLOSE. A score from MATCH_MIN that is not that is `near`: the candidates are listed and
        nothing is named (another form of the character may be showing)."""
        ranked = sorted(self.scores(window).items(), key=lambda item: -item[1])
        if not ranked:
            return Identity('none', None, 0.0, 0.0)
        top = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        score, second = round(top[1], 3), round(second, 3)
        if top[1] < MATCH_MIN:
            return Identity('none', None, score, second)
        character = character_of(self.names.get(top[0], ''))
        family = bool(character) and any(character_of(self.names.get(cid, '')) == character and sc >= top[1] - FAMILY_CLOSE for cid, sc in ranked[1:])
        if top[1] >= (EXACT_MIN if exact_min is None else exact_min) and top[1] - second >= MATCH_GAP and not family:
            return Identity('exact', top[0], score, second)
        near = [(cid, self.names.get(cid, ''), round(sc, 3)) for cid, sc in ranked[:4]
                if sc >= MATCH_MIN or (sc >= top[1] - FAMILY_CLOSE and character_of(self.names.get(cid, '')) == character and character)]
        return Identity('near', None, score, second, near)

    def identify(self, window):
        """(card id or None, best score, best score of another card). The card only for an exact copy (identify_ext); a near portrait names nothing."""
        ident = self.identify_ext(window)
        return ident.card, ident.score, ident.second

    def card_for_name(self, text, *, strict=True):
        """Card ids whose name equals the OCR text (edit distance of at most a fifth of the name)."""
        target = normalize(text)
        if len(target) < 2:
            return []
        return sorted({cid for cid, name in self.names.items() if similar(target, normalize(name))})


def similar(a, b):
    """Edit distance of a and b is at most len(b) // 5 (the rule of ocr.contains, but on the whole string)."""
    if not a or not b:
        return False
    budget = len(b) // 5
    if abs(len(a) - len(b)) > budget:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (ca != cb)))
        prev = row
    return prev[-1] <= budget


def title_reads(title, name):
    """The OCR title is the card name, or the card name with dropped characters (a subsequence of at least half of the name, 3 characters or more)."""
    t, target = normalize(title), normalize(name)
    if similar(t, target):
        return True
    if len(t) < max(3, (len(target) + 1) // 2):   # at least half of the name
        return False
    it = iter(target)
    return all(ch in it for ch in t)


def title_exact(title, name):
    """Work order 86: the dialog title IS the card name (normalized text equal). Another form of the same character differs by a few characters, which no edit-distance
    tolerance can tell from OCR noise: for a card that the portrait only suggested (near) the name must read exactly."""
    t, target = normalize(title), normalize(name)
    return bool(t) and t == target


def window_at(frame, x, y, width=96, height=62, margin=MARGIN):
    """The frame part that holds a template of width x height whose top left corner is expected at (x, y)."""
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(0, x - margin), max(0, y - margin)
    x1, y1 = min(W, x + width + margin), min(H, y + height + margin)
    if y + height > H or x + width > W:
        return None
    return frame[y0:y1, x0:x1]


# ---- reading one frame -----------------------------------------------------------------------------------------------------
@dataclass
class Row:
    index: int
    y: int                     # y of the badge text
    complete: bool             # the whole row (name line and chip line) is inside the list area
    owner: str                 # owner name text (the card name for an official helper)
    mark: str                  # official | friend | guild | unknown
    mark_source: str           # badge | points | none
    badge: str = ''
    owner_level: int = None
    cd: str = ''
    max_mark: str = ''
    skill: str = ''
    chip: str = ''
    card: str = None           # card id when the portrait is an exact copy
    card_name: str = ''
    via: str = 'unknown'       # portrait | portrait+name | portrait~ (near: candidates only) | name | conflict | unknown
    score: float = 0.0
    second: float = 0.0
    name_cards: list = field(default_factory=list)
    near: list = field(default_factory=list)   # work order 86: [(card id, name, score)] when the portrait is close to a card but not an exact copy
    note: str = ''

    @property
    def tap(self):
        return TAP_X, int(round(self.y + NAME_DY + 2))

    def eligible(self, card):
        return self.card == card and self.complete and self.via in ('portrait', 'portrait+name')

    def near_to(self, card):
        """The portrait is close to CARD but not an exact copy (another form of the character may be showing): the dialog name must decide."""
        return self.complete and self.via == 'portrait~' and any(c == card for c, _, _ in self.near)

    def as_dict(self):
        d = dict(row=self.index, y=self.y, complete=self.complete, owner=self.owner, mark=self.mark, mark_source=self.mark_source, owner_level=self.owner_level,
                 cd=self.cd, max=self.max_mark, skill=self.skill, chip=self.chip, card=self.card, card_name=self.card_name, via=self.via,
                 score=self.score, second=self.second, tap=list(self.tap))
        if self.near:
            d['near'] = [dict(card=c, name=n_, score=sc) for c, n_, sc in self.near]
        if self.note:
            d['note'] = self.note
        return d

    def line(self):
        card = f'card={self.card} {self.card_name}' if self.card else 'card=unknown'
        if self.near:
            card += ' NOT NAMED by portrait alone, near [' + '; '.join(f'{c} {n_} {sc:.2f}' for c, n_, sc in self.near) + ']: the dialog name decides'
        lvl = f' lv={self.owner_level}' if self.owner_level is not None else ''
        extra = ''.join(f' {k}={v}' for k, v in (('cd', self.cd), ('max', self.max_mark), ('skill', self.skill), ('chip', self.chip)) if v)
        note = f' [{self.note}]' if self.note else ''
        part = '' if self.complete else ' PARTIAL'
        return (f'ROW {self.index} y={self.y}{part} {self.mark}{"(" + self.mark_source + ")" if self.mark_source == "points" else ""}{lvl} '
                f'owner={self.owner!r} {card} via={self.via} score={self.score:.2f}/{self.second:.2f}{extra}{note}')


@dataclass
class Dialog:
    title: str
    level: int
    skill_level: int
    owner: str
    owner_level: int
    skill_line: str
    card: str
    card_name: str
    score: float
    second: float
    title_cards: list
    select_tap: tuple
    uid: str = ''
    near: list = field(default_factory=list)   # work order 86: [(card id, name, score)] when the portrait is near a card but not an exact copy (card is then None)

    @property
    def mark(self):
        return 'official' if not self.owner else 'player'

    def as_dict(self):
        return dict(title=self.title, level=self.level, skill_level=self.skill_level, owner=self.owner, owner_level=self.owner_level,
                    skill_line=self.skill_line, card=self.card, card_name=self.card_name, score=self.score, second=self.second,
                    select_tap=list(self.select_tap) if self.select_tap else None, uid=self.uid,
                    near=[dict(card=c, name=n_, score=sc) for c, n_, sc in self.near], title_cards=list(self.title_cards))


@dataclass
class Prep:
    title_seen: bool
    team_label: str
    tabs: dict
    slots: list
    helper: dict


@dataclass
class View:
    kind: str                  # list | helper-dialog | dialog | prep | unknown
    boxes: list
    frame: np.ndarray
    warnings: object = 'unscanned'
    rows: list = field(default_factory=list)
    dialog: Dialog = None
    prep: Prep = None
    detail: str = ''

    def texts(self, y1, y2, x1=0, x2=W):
        return [t for t, s, x, y in self.boxes if y1 <= y <= y2 and x1 <= x <= x2]


def to_native(frame):
    if frame is None:
        raise Stop(DEVICE, 'No frame.')
    h, w = frame.shape[:2]
    if abs(w / h - W / H) > .002:
        raise Stop(DEVICE, f'Expected an uncropped portrait screenshot (1080:2340), got {w}x{h}.')
    if (w, h) != (W, H):
        frame = screen.native_frame.to_native(frame, (W, H))   # work order 134
    return frame


def load_png(path):
    data = Path(path).read_bytes()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if frame is None:
        raise Stop(DEVICE, f'Cannot decode {path}')
    return to_native(frame)


class Reader:
    """OCR engine and gallery; one per process."""
    _engine = None

    def __init__(self, gallery):
        self.gallery = gallery

    def ocr(self, frame, x=0, y=0):
        if Reader._engine is None:
            Reader._engine = screen.engine()
        return screen.rows(Reader._engine, frame, x, y)

    def warnings(self, frame, full):
        """The advisory warning scan of step.sh --scan-warnings (screen.py --warnings-only): the same parse on the same pixels."""
        regions = [self.ocr(frame[y1:y2, x1:x2], x1, y1) for x1, y1, x2, y2 in screen.CROPS.values()]
        return screen.parse(full, *regions)['warnings']


def n(text):
    return normalize(text)


def find(boxes, predicate):
    return [b for b in boxes if predicate(*b)]


def classify(boxes):
    """list | helper-dialog | dialog | prep | unknown, from OCR boxes (text, score, x, y). Strict: the tab bar of the list is required."""
    norm = [(n(t), x, y) for t, s, x, y in boxes]
    personal = any(contains(t, n('個人紀錄')) and y > 1000 for t, x, y in norm)
    uid = any(t.startswith('uid') for t, x, y in norm)
    button = any(t in (n('選擇'), n('選')) and 560 <= x <= 800 and y > 1100 for t, x, y in norm)
    if (personal or uid) and button:
        return 'helper-dialog'
    modal = any(t in (n('確定'), n('取消')) and 700 <= y <= 2000 for t, x, y in norm)
    if modal:
        return 'dialog'
    tabbar = any(contains(t, n('招募')) and y > 2200 for t, x, y in norm)
    header = any(('友' in t or '推' in t) and y < 160 for t, x, y in norm)
    if tabbar and header:
        return 'list'
    # the title 戰鬥準備 is a decorated text that the OCR often misses: the 確定 button and the team label of the strip identify the screen
    label = any('队伍' in t and re.search(r'\d', t) and 380 < y < 470 and x < 400 for t, x, y in norm)
    if label and any(t == n('確定') and y > 2100 and 700 < x < 1060 for t, x, y in norm):
        return 'prep'
    return 'unknown'


def read_badge(text):
    t = n(text)
    level = re.search(r'lv(\d+)', t)
    level = int(level.group(1)) if level else None
    if '官方' in t:
        return 'official', 'badge', level
    if '公会' in t or '成员' in t:
        return 'guild', 'badge', level
    if '朋友' in t:
        return 'friend', 'badge', level
    points = re.search(r'\+?(\d+)友情', t)
    if points:
        return {'10': 'friend', '5': 'guild'}.get(points.group(1), 'unknown'), 'points', level
    return 'unknown', 'none', level


BADGE_WORDS = tuple(n(w) for w in ('官方', '公會', '成員', '朋友', '友情'))


def read_list(boxes, frame, gallery):
    anchors = []
    for t, s, x, y in sorted(boxes, key=lambda b: b[3]):
        if x >= 700 and LIST_TOP < y < LIST_BOTTOM + 40 and (any(w in n(t) for w in BADGE_WORDS) or re.search(r'lv\.?\s*\d+', t, re.I)):
            if anchors and abs(anchors[-1][0] - y) < 40:
                anchors[-1][1].append(t)
            else:
                anchors.append([y, [t]])
    if not anchors:
        return []
    first = anchors[0][0]
    # one common phase: rows sit PITCH apart, the badge y of every row is first + k * PITCH
    ks = [round((a[0] - first) / PITCH) for a in anchors]
    phase = float(np.median([a[0] - k * PITCH for a, k in zip(anchors, ks)]))
    by_k = {k: a[1] for a, k in zip(anchors, ks)}
    k0 = min(ks)
    while phase + (k0 - 1) * PITCH > LIST_TOP + 10:
        k0 -= 1
    rows = []
    k = k0
    while phase + k * PITCH < LIST_BOTTOM + 25:
        b = phase + k * PITCH
        if b > LIST_TOP:
            rows.append((k, b))
        k += 1
    out = []
    for i, (k, b) in enumerate(rows):
        badge = ' '.join(by_k.get(k, []))
        mark, source, level = read_badge(badge)
        name = ' '.join(t for t, s, x, y in sorted(boxes, key=lambda bx: bx[2]) if abs(y - (b + NAME_DY)) < 30 and 250 < x < 800 and y < LIST_BOTTOM + 5)
        chips = [(x, t) for t, s, x, y in boxes if abs(y - (b + CHIP_DY)) < 30 and x >= 300]
        left = ' '.join(t for x, t in sorted(chips) if x < 600)
        right = ' '.join(t for x, t in sorted(chips) if x >= 600)
        cd = ' '.join(t for t, s, x, y in boxes if abs(y - (b + CHIP_DY)) < 30 and x < 260)
        mx = ' '.join(t for t, s, x, y in sorted(boxes, key=lambda bx: bx[2]) if abs(y - (b + MAX_DY)) < 30 and x < 330 and y < LIST_BOTTOM + 5)
        complete = b - 25 >= LIST_TOP and b + 130 <= LIST_BOTTOM
        row = Row(index=i, y=int(round(b)), complete=complete, owner=name.strip(), mark=mark, mark_source=source, badge=badge, owner_level=level,
                  cd=re.sub(r'\s+', '', cd), max_mark=mx.strip(), skill=left.strip(), chip=right.strip())
        window = window_at(frame, ART_X + FACE[1].start, int(round(b)) + ART_DY)
        ident = gallery.identify_ext(window)
        card, row.score, row.second = ident.card, ident.score, ident.second
        if mark == 'official' and name:
            row.name_cards = gallery.card_for_name(name)
        if ident.kind == 'near':
            row.near, row.via = ident.near, 'portrait~'
            row.note = 'near: the portrait is not an exact copy of a scan crop, so no card is named (another form of the character may be showing); the dialog name decides'
        elif card and row.name_cards and card not in row.name_cards:
            row.via, row.note = 'conflict', f'the name reads {row.name_cards} but the portrait is {card}'
        elif card:
            row.card, row.card_name = card, gallery.names.get(card, '')
            row.via = 'portrait+name' if card in row.name_cards else 'portrait'
        elif row.name_cards:
            row.via, row.note = 'name', f'the name reads {row.name_cards}; no confident portrait'
        out.append(row)
    return out


def read_dialog(boxes, frame, gallery):
    lv = [b for b in boxes if n(b[0]) == 'lv' and b[2] < 500 and 700 < b[3] < 1200]
    if not lv:
        return None
    ly = lv[0][3]
    near = lambda dy, x1=0, x2=W, tol=30: [(t, s, x, y) for t, s, x, y in sorted(boxes, key=lambda bx: bx[2]) if abs(y - (ly + dy)) < tol and x1 <= x <= x2]
    title = ' '.join(t for t, *_ in near(-121, 0, 800, 40)).strip()
    num = lambda dy: next((int(re.sub(r'\D', '', t)) for t, s, x, y in near(dy, 520, 700) if re.sub(r'\D', '', t)), None)
    owner_level = next((int(m.group(1)) for t, s, x, y in near(306, 700, W, 40) if (m := re.search(r'(\d+)', t))), None)
    owner = ' '.join(t for t, s, x, y in near(306, 0, 700, 40) if owner_level is not None).strip()
    skill_line = ' '.join(t for t, s, x, y in near(214, 0, W, 35)).strip()
    uid = next((t for t, s, x, y in boxes if n(t).startswith('uid')), '')
    button = next(((x, y) for t, s, x, y in boxes if n(t) in (n('選擇'), n('選')) and 560 <= x <= 800 and y > ly + 400), None)
    window = window_at(frame, DIALOG_ART_X, ly + DIALOG_ART_DY)
    # the dialog art is at another scale (a known card scores 0.91, another form of the character 0.88): the NAME decides here. The portrait names a card only when the
    # title reads that card's name; else the card is not named and the portrait's candidates are listed
    ident = gallery.identify_ext(window, exact_min=MATCH_MIN)
    card, score, second = ident.card, ident.score, ident.second
    tc = gallery.card_for_name(title)
    candidates = ident.near if ident.kind == 'near' else []
    if card and not title_reads(title, gallery.names.get(card, '')):
        candidates = [(card, gallery.names.get(card, ''), score)] + [x for x in ident.near if x[0] != card]
        card = None
    return Dialog(title=title, level=num(0), skill_level=num(70), owner=owner, owner_level=owner_level, skill_line=skill_line, card=card,
                  card_name=gallery.names.get(card, '') if card else '', score=score, second=second, title_cards=tc, near=candidates,
                  select_tap=(int(button[0]), int(button[1])) if button else None, uid=uid)   # work order 80: the label of the button (the tile is tapped where the user tapped it: 2860 in 5 of 5 battles)


def tab_state(frame):
    """Which of the two tabs of the team strip is lit (the 我的隊伍 tab is blue and bright when active). Only the first case was recorded."""
    out = {}
    for name, (x1, y1, x2, y2) in TABS.items():
        patch = frame[y1:y2, x1:x2].astype(np.float32)
        b, g, r = patch[..., 0], patch[..., 1], patch[..., 2]
        out[name] = round(float(np.mean(b - r)), 1)   # blue minus red: the lit tab is blue
    return out


def read_prep(boxes, frame, gallery):
    norm = [(n(t), x, y) for t, s, x, y in boxes]
    label = ' '.join(t for t, s, x, y in sorted(boxes, key=lambda b: b[2]) if 380 < y < 470 and x < 340 and re.search(r'\d', t))
    bar = any(contains(t, n('我的隊伍')) and 380 < y < 470 for t, x, y in norm) or any('设' in t or '設' in t for t, x, y in norm if 380 < y < 470)
    lit = tab_state(frame) if bar else {}
    slots = []
    for i, (x1, y1, x2, y2) in STRIP_SLOTS.items():
        # Review 86 round 2 (Medium): the strip scale is another one (a known card scores 0.90 to 0.91, another form of the character 0.89): no score separates them, so a slot
        # NEVER names a card by portrait. It lists the candidate(s) (`near`); the name comes from the dialog of the same run (select checks the candidates against it).
        ident = gallery.identify_ext(frame[y1:y2, x1:x2], exact_min=MATCH_MIN)
        cands = ident.near if ident.kind == 'near' else ([(ident.card, gallery.names.get(ident.card, ''), ident.score)] if ident.card else [])
        slots.append(dict(slot=i, card=None, name='', score=ident.score, second=ident.second, near=[dict(card=c, name=n_, score=sc) for c, n_, sc in cands]))
    helper = slots[-1]   # slot 5
    return Prep(title_seen=True, team_label=label.strip(), tabs=dict(bar=bar, blue=lit), slots=slots, helper=helper)


CHROME_MAX_DIFF = 4.0          # recorded list frames differ from the reference by 0.0 (the header and the tab bar never change); a dim by 55 % gives 17


def chrome_reference():
    path = HERE.parent / 'layouts' / (HERE.parent / 'layouts' / 'CURRENT').read_text(encoding='utf-8').strip() / 'helper-list-chrome.png'
    image = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR) if path.is_file() else None
    if image is None or image.shape != (CHROME_TOP + CHROME_BOTTOM, W, 3):
        raise Stop(REFUSED, f'The reference of the list header and tab bar is missing or wrong: {path}. Nothing was tapped.')
    return image


CHROME_TOP, CHROME_BOTTOM = 160, 180   # header band y 0..160 and tab bar y 2160..2340 of the list screen


def chrome_diff(frame):
    """Mean absolute difference of the header band and the tab bar (選擇戰友 / 招募傭兵) to the recorded, undimmed list screen.
    A dimmed screen (a popup layer over the list) is far from it, whatever words the OCR still reads."""
    ref = chrome_reference()
    part = np.vstack([frame[:CHROME_TOP], frame[H - CHROME_BOTTOM:]])
    return float(np.mean(cv2.absdiff(part, ref)))


def read_view(frame, reader, *, with_warnings=False):
    boxes = reader.ocr(frame)
    kind = classify(boxes)
    view = View(kind=kind, boxes=boxes, frame=frame)
    if kind == 'list':
        diff = chrome_diff(frame)
        if diff > CHROME_MAX_DIFF:
            view.kind, view.detail = 'unknown', f'the words read like the helper list but the header and tab bar differ from the undimmed screen by {diff:.1f} (a dimmed layer or a popup over the list)'
            return view
        view.rows = read_list(boxes, frame, reader.gallery)
        if not view.rows:
            view.detail = 'the list screen shows no helper row'
    elif kind == 'helper-dialog':
        view.dialog = read_dialog(boxes, frame, reader.gallery)
    elif kind == 'prep':
        view.prep = read_prep(boxes, frame, reader.gallery)
    if with_warnings:
        view.warnings = reader.warnings(frame, boxes)
    return view


# ---- the phone ------------------------------------------------------------------------------------------------------------
class Phone:
    """Everything that touches adb: one place, pinned to TOS_SERIAL, written to actions.log like step.sh."""

    def __init__(self, run_dir, serial=None):
        self.run = Path(run_dir)
        self.serial = serial or os.environ.get('TOS_SERIAL')
        if not self.serial:
            raise Stop(DEVICE, 'Set TOS_SERIAL to the verified phone serial.')
        if not self.run.is_dir():
            raise Stop(REFUSED, f'RUN is not an existing directory: {self.run}')
        self.adb = adb_seam.command(self.serial)
        self.number = 1
        while list(self.run.glob(f'helper-{self.number:02d}-*')):
            self.number += 1
        self.seq = 0
        self.taps = []
        self.swipes = []

    def record(self, message):
        stamp = datetime.fromtimestamp(time.time()).astimezone().isoformat(timespec='seconds')
        with (self.run / 'actions.log').open('a', encoding='utf-8') as out:
            out.write(f'{stamp} | {message}\n')

    def ready(self):
        try:
            power = subprocess.check_output(self.adb + ['shell', 'dumpsys power'], timeout=15)
            if not re.search(rb'mWakefulness=Awake(\s|$)', power):
                raise Stop(DEVICE, 'Phone is not awake. Do not unlock it.')
            focus = subprocess.check_output(self.adb + ['shell', 'dumpsys window | grep mCurrentFocus'], timeout=15)
            if not re.search(rb'\scom\.madhead\.tos\.zh/', focus):
                raise Stop(DEVICE, 'Game is not in the foreground.')
        except (subprocess.SubprocessError, OSError) as error:
            raise Stop(DEVICE, f'Device check failed: {error}')

    def capture(self, tag):
        """A full PNG of the screen into the run folder (never overwrites); returns (path, frame)."""
        self.ready()
        self.seq += 1
        path = self.run / f'helper-{self.number:02d}-{self.seq:02d}-{tag}.png'
        try:
            data = subprocess.check_output(self.adb + ['exec-out', 'screencap', '-p'], timeout=50)
        except (subprocess.SubprocessError, OSError) as error:
            raise Stop(DEVICE, f'Capture failed: {error}')
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
        if frame is None:
            raise Stop(DEVICE, 'Empty or undecodable capture.')
        with path.open('xb') as out:
            out.write(data)
        return path, to_native(frame)

    def tap(self, x, y, label, *, before):
        if not (0 <= x < W and 0 <= y < TAP_MAX_Y):
            raise Stop(REFUSED, f'Tap position {x},{y} is outside the allowed area (y below {TAP_MAX_Y} is the tab bar and the 確定 button). Nothing was tapped.')
        self.ready()
        self.record(f'{before.name} | tap {x},{y} | {label}')
        self.taps.append((x, y))
        try:
            subprocess.check_output(self.adb + ['shell', 'input', 'tap', str(x), str(y)], timeout=15)
        except (subprocess.SubprocessError, OSError) as error:
            raise Stop(UNCERTAIN, f'The tap at {x},{y} ({label}) may or may not have arrived ({error}). Never repeat it: inspect the screen.')
        time.sleep(1.5)

    def swipe(self, label, *, before):
        x1, y1, x2, y2, ms = SWIPE
        self.ready()
        self.record(f'{before.name} | swipe {x1},{y1} to {x2},{y2} over {ms} ms | {label}')
        self.swipes.append(SWIPE)
        try:
            subprocess.check_output(self.adb + ['shell', 'input', 'swipe', *map(str, SWIPE)], timeout=15)
        except (subprocess.SubprocessError, OSError) as error:
            raise Stop(UNCERTAIN, f'The swipe may or may not have arrived ({error}). Inspect the screen.')
        time.sleep(2.0)   # the list settles


# ---- commands --------------------------------------------------------------------------------------------------------------
def say(*parts):
    print(*parts, flush=True)


def describe(view, gallery):
    say(f'SCREEN={view.kind}' + (f' ({view.detail})' if view.detail else ''))
    if view.kind == 'list':
        for row in view.rows:
            say(row.line())
        say(f'ROWS={len(view.rows)} gallery={gallery.source or "inline"} ({len(gallery.names)} cards)')
    elif view.kind == 'helper-dialog' and view.dialog:
        d = view.dialog
        say(f'DIALOG title={d.title!r} lv={d.level} skill={d.skill_level} owner={d.owner!r} owner_lv={d.owner_level} {d.mark} '
            f'card={d.card or "unknown"} {d.card_name} score={d.score:.2f}/{d.second:.2f} title_cards={d.title_cards} select_tap={d.select_tap}')
        if d.near:
            say('DIALOG_NEAR=' + '; '.join(f'{c} {n_} {sc:.2f}' for c, n_, sc in d.near)
                + f': the portrait is close to these cards but not an exact copy, so no card is named. The title {d.title!r} decides: '
                + ('it reads ' + ', '.join(d.title_cards) if d.title_cards else 'it reads no card of the gallery (another form of the character?)'))
    elif view.kind == 'prep' and view.prep:
        say(f'PREP team={view.prep.team_label!r} helper={view.prep.helper}')


def view_json(view):
    out = dict(screen=view.kind, detail=view.detail)
    if view.kind == 'list':
        out['rows'] = [r.as_dict() for r in view.rows]
    if view.dialog:
        out['dialog'] = view.dialog.as_dict()
    if view.prep:
        out['prep'] = dict(team=view.prep.team_label, tabs=view.prep.tabs, slots=view.prep.slots, helper=view.prep.helper)
    return out


def cmd_read(a, gallery):
    if a.live:
        phone = Phone(a.frame)
        path, frame = phone.capture('read')
        phone.record(f'{path.name} | helper.py read (no input)')
    else:
        path = Path(a.frame)
        frame = load_png(path)
    view = read_view(frame, Reader(gallery), with_warnings=a.warnings)
    if a.json:
        out = view_json(view)
        out['frame'] = str(path)
        if a.warnings:
            out['warnings'] = view.warnings
        say(json.dumps(out, ensure_ascii=False))
    else:
        say(f'FRAME={path}')
        describe(view, gallery)
        if a.warnings:
            say('WARNINGS=' + json.dumps(view.warnings, ensure_ascii=False))
    return OK if view.kind != 'unknown' else REFUSED


def cmd_preset(a, gallery):
    frame = load_png(a.frame)
    view = read_view(frame, Reader(gallery))
    if view.kind != 'prep':
        say(f'SCREEN={view.kind}: not 戰鬥準備. Nothing to report.')
        return REFUSED
    p = view.prep
    say('SCREEN=prep')
    say(f'TEAM={p.team_label!r}')
    if not p.tabs['bar']:
        say('TABS=none: this preparation screen has no 我的隊伍 / 預設隊伍 tab bar (the arena version).')
    else:
        blue = p.tabs['blue']
        my, preset = blue.get('my', 0), blue.get('preset', 0)
        lit = 'my' if my - preset > 25 else 'preset' if preset - my > 25 else 'unknown'
        say(f'TABS=bar present; blue my={my} preset={preset}; lit={lit}')
        if lit == 'my':
            say('PRESET=the frame shows the 我的隊伍 tab, so what 預設隊伍 offers is NOT visible here. No saved frame shows that tab '
                '(the user pointed to it on 2026-12-10): the content is unrecorded. Open the tab with one tap, capture, and run this command on that frame.')
        elif lit == 'preset':
            say('PRESET=the 預設隊伍 tab is lit. Its content has never been recorded, so only the team strip below is read; the layout of the tab itself is unverified.')
        else:
            say('PRESET=cannot tell which tab is lit (a tab state that was never recorded). Nothing is reported about the content.')
    say('SLOTS 1 to 4: not read (their portraits are smaller than the native scale of the match; unverified)')
    for slot in p.slots:
        who = ('NOT NAMED by portrait alone, near [' + '; '.join(f'{x["card"]} {x["name"]}' for x in slot['near']) + ']: the dialog decides') if slot['near'] else 'unknown or empty'
        say(f'SLOT {slot["slot"]}{" (helper)" if slot["slot"] == 5 else ""}: {who} score={slot["score"]:.2f}/{slot["second"]:.2f}')
    return OK


def parse_prefer(text):
    order = [w.strip() for w in text.split(',') if w.strip()]
    bad = [w for w in order if w not in ('official', 'friend', 'guild')]
    if bad or not order:
        raise Stop(REFUSED, f'--prefer takes official, friend, guild (comma list), got {text!r}.')
    return order


def owner_matches(row_or_dialog_owner, mark, wanted):
    if wanted is None:
        return True
    if n(wanted) == n('official'):
        return mark == 'official'
    return bool(row_or_dialog_owner) and contains(n(row_or_dialog_owner), n(wanted))


def rank(row, prefer):
    return (prefer.index(row.mark) if row.mark in prefer else len(prefer), row.index)


def list_key(view):
    """What one list page shows, to find the same rows after a scroll."""
    return {(n(r.owner), n(r.badge)) for r in view.rows if r.owner or r.badge}


SAME_LIST_DIFF = 12.0     # work order 80: the portraits and chips of the list animate (two captures of a resting list differ by 5.1 and 5.2 on average; the old limit was 1.5)
SAME_LIST_SHIFT = 1.0     # px: a list that moves by 3 px already shifts by 3.0 (phase correlation), and its mean difference rises to 24 or more
SAME_LIST_PEAK = 0.3      # the correlation peak of two captures of one list is 0.79; of two different screens much lower


def list_shift(a, b):
    """(dx, dy, peak) of the list area of frame B against frame A by phase correlation: the shift in pixels and how sharp the match is."""
    ga = cv2.cvtColor(a[LIST_TOP:LIST_BOTTOM], cv2.COLOR_BGR2GRAY).astype(np.float32)
    gb = cv2.cvtColor(b[LIST_TOP:LIST_BOTTOM], cv2.COLOR_BGR2GRAY).astype(np.float32)
    (dx, dy), peak = cv2.phaseCorrelate(ga, gb, cv2.createHanningWindow((ga.shape[1], ga.shape[0]), cv2.CV_32F))
    return float(dx), float(dy), float(peak)


def same_list(a, b):
    """The list area of two frames is the same picture: nothing moved (end of the list, no fling) although the portraits and chips animate. Work order 80:
    the mean difference alone refused a resting list twice (5.2 against 1.5); now the shift of the rows is measured (it must be under a pixel) and the
    difference may be that of an animation (under SAME_LIST_DIFF); a covered or dimmed list is also stopped by chrome_diff."""
    pa, pb = a[LIST_TOP:LIST_BOTTOM], b[LIST_TOP:LIST_BOTTOM]
    if float(np.mean(cv2.absdiff(pa, pb))) >= SAME_LIST_DIFF:
        return False
    dx, dy, peak = list_shift(a, b)
    return peak >= SAME_LIST_PEAK and abs(dx) < SAME_LIST_SHIFT and abs(dy) < SAME_LIST_SHIFT


SAME_ROW_DIFF = 13.0      # review 80 round 1 (M2): the chosen row band (badge y - 25 to + 130) of two captures of a resting list differs by 10.2 at most (recorded 0.0 to 10.2); another helper in it by 16 or more


def same_row(first, second, row, gallery):
    """The chosen ROW is still the same helper on the second capture: the row band differs by an animation at most (SAME_ROW_DIFF) and the portrait at the same
    place is the same card by the gallery (the first capture is the one that was read; the second capture is only compared by same_list, which an average over
    the whole list cannot see a changed row in: 1 to 3 rows with another helper passed it)."""
    y0, y1 = max(LIST_TOP, row.y - 25), min(LIST_BOTTOM, row.y + 130)
    if float(np.mean(cv2.absdiff(first[y0:y1], second[y0:y1]))) >= SAME_ROW_DIFF:
        return False
    window = window_at(second, ART_X + FACE[1].start, row.y + ART_DY)
    if row.card is not None:
        card, _, _ = gallery.identify(window)
        return card == row.card
    ident = gallery.identify_ext(window)   # a row that was only NEAR a card: the same candidates on the second capture
    return ident.card is None and {c for c, _, _ in ident.near} == {c for c, _, _ in row.near}


def need_list(view, path):
    if view.kind != 'list':
        raise Stop(REFUSED, f'The screen is {view.kind}, not the helper list (選擇戰友). Nothing was tapped. Frame: {path}')
    if not view.rows:
        raise Stop(REFUSED, f'The helper list shows no readable row. Nothing was tapped. Frame: {path}')


def cmd_select(a, gallery):
    """After the first tap every failure is exit 3 (uncertain): the phone may have changed, never repeat the tap blindly."""
    state = {}
    try:
        return select_body(a, gallery, state)
    except Stop as stop:
        phone = state.get('phone')
        if phone and phone.taps and stop.code != UNCERTAIN:
            raise Stop(UNCERTAIN, f'TAPPED {len(phone.taps)} time(s) before this problem; do not repeat the tap, inspect the screen and the saved frames. {stop.message}')
        raise
    except (OSError, ValueError, cv2.error) as error:
        phone = state.get('phone')
        if phone and phone.taps:
            raise Stop(UNCERTAIN, f'TAPPED {len(phone.taps)} time(s) before this error ({error}); do not repeat the tap, inspect the screen.')
        raise


def select_body(a, gallery, state):
    if a.card not in gallery.names:
        raise Stop(REFUSED, f'Card {a.card} is not in the gallery {gallery.source}: there is no portrait to match. Nothing was tapped.')
    prefer = parse_prefer(a.prefer)
    want_name = gallery.names[a.card]
    reader = Reader(gallery)
    phone = state['phone'] = Phone(a.run)
    if a.max_scrolls < 0 or a.max_scrolls > MAX_SCROLLS:
        raise Stop(REFUSED, f'--max-scrolls is 0 to {MAX_SCROLLS}.')

    path, frame = phone.capture('list')
    view = read_view(frame, reader)
    need_list(view, path)
    scrolls = 0
    while True:
        say(f'LIST page {scrolls}: {path.name}: {len(view.rows)} rows')
        for row in view.rows:
            say('  ' + row.line())
        pool = [r for r in view.rows if r.eligible(a.card) and owner_matches(r.owner, r.mark, a.owner)]
        near_rows = [r for r in view.rows if r.near_to(a.card) and owner_matches(r.owner, r.mark, a.owner)]
        for r in near_rows:
            say(f'  row {r.index} is NEAR card {a.card} {want_name} (score {r.score:.2f}) but not an exact copy: another form of the character may be showing; '
                + ('--allow-near: its dialog will be opened and the name must read exactly' if a.allow_near else 'not tapped (add --allow-near to open its dialog: the name there must then read exactly)'))
        if not pool and near_rows and a.allow_near:
            pool = near_rows
        partial = [r for r in view.rows if r.card == a.card and not r.complete]
        if pool:
            break
        if partial:
            say(f'  row {partial[0].index} shows {want_name} but is cut off by the screen edge: scrolling on to see it whole')
        if scrolls >= a.max_scrolls:
            raise Stop(NOT_FOUND, f'NOT FOUND: card {a.card} {want_name}' + (f' of owner {a.owner!r}' if a.owner else '') + ('' if not near_rows else ' (a NEAR row was seen: not named by portrait alone, see --allow-near)') +
                       f' is not on the {scrolls + 1} list page(s) read. Nothing was tapped except the list scroll ({len(phone.swipes)} swipes). Last frame: {path}')
        # scroll one page, verify, read again
        before_view, before_frame, before_path = view, frame, path
        phone.swipe(f'scroll the helper list (page {scrolls + 1})', before=path)
        path, frame = phone.capture(f'list-scroll{scrolls + 1}')
        phone.record(f'{path.name} | captured after swipe')
        view = read_view(frame, reader)
        if view.kind != 'list':
            raise Stop(UNCERTAIN, f'After the scroll the screen is {view.kind}, not the list. Nothing else was tapped. Frame: {path}')
        if same_list(before_frame, frame):
            raise Stop(NOT_FOUND, f'NOT FOUND: card {a.card} {want_name} is not on the list (the end was reached after {scrolls + 1} pages; the last scroll moved nothing). Frame: {path}')
        if not view.rows:
            raise Stop(UNCERTAIN, f'After the scroll no helper row is readable. Nothing else was tapped. Frame: {path}')
        if not (list_key(before_view) & list_key(view)):
            raise Stop(UNCERTAIN, f'The scroll is not verified: no row of the page before is on the page after, so rows may have been skipped. '
                                  f'Nothing else was tapped. Frames: {before_path} {path}')
        scrolls += 1

    row = sorted(pool, key=lambda r: rank(r, prefer))[0]
    near_row = row.via == 'portrait~'
    say(f'CHOSEN row {row.index} {row.mark} owner={row.owner!r} card={row.card if not near_row else "(near " + a.card + ")"} {row.card_name} score={row.score:.2f} tap={row.tap}')

    # the list must be the same picture right before the tap (a fling may still run), else the position is stale
    again_path, again = phone.capture('list-again')
    if not same_list(frame, again) or chrome_diff(again) > CHROME_MAX_DIFF:
        raise Stop(REFUSED, f'The list moved or was covered (dimmed, popup) between the read and the tap. Nothing was tapped. Frames: {path} {again_path}')
    if not same_row(frame, again, row, gallery):
        raise Stop(REFUSED, f'The chosen row {row.index} shows another helper (or another picture) on the second capture. Nothing was tapped. Frames: {path} {again_path}')
    phone.tap(*row.tap, f'helper row {row.index}: {row.mark} {row.owner} = card {row.card or "(near " + a.card + ")"} {row.card_name or want_name} (portrait {row.score:.2f}{", NEAR: the dialog name decides" if near_row else ""})', before=again_path)
    dpath, dframe = phone.capture('dialog')
    phone.record(f'{dpath.name} | captured after tap')
    dview = read_view(dframe, reader, with_warnings=True)
    if dview.kind != 'helper-dialog' or dview.dialog is None:
        raise Stop(UNCERTAIN, f'TAPPED ONE ROW; the next screen is {dview.kind}, not the helper dialog. Nothing else was tapped. Do not repeat the tap: inspect {dpath}')
    d = dview.dialog
    say(f'DIALOG title={d.title!r} lv={d.level} skill={d.skill_level} owner={d.owner!r} owner_lv={d.owner_level} {d.mark} card={d.card} {d.card_name} score={d.score:.2f}/{d.second:.2f}')
    problems = []
    if dview.warnings is None or dview.warnings:
        problems.append(f'warnings {dview.warnings}')
    if near_row:
        # work order 86: the row was only NEAR the card; the dialog name must read the card name EXACTLY (another form differs by a few characters)
        if d.card not in (None, a.card):
            problems.append(f'the portrait is {d.card} (score {d.score:.2f}/{d.second:.2f}), not {a.card}')
        elif d.card is None and not any(c == a.card for c, _, _ in d.near):
            problems.append(f'the portrait is not even near {a.card} (score {d.score:.2f}/{d.second:.2f})')
        if not title_exact(d.title, want_name):
            problems.append(f'the title {d.title!r} does not read {want_name!r} exactly (portrait near {[f"{c} {n_} {sc:.2f}" for c, n_, sc in d.near]}: this may be another form of the character)')
    else:
        if d.card != a.card:
            problems.append(f'the portrait is {d.card or "unknown"} (score {d.score:.2f}/{d.second:.2f}), not {a.card}')
        if not title_reads(d.title, want_name):
            problems.append(f'the title {d.title!r} does not read {want_name!r}')

    if a.owner and not owner_matches(d.owner, d.mark, a.owner):
        problems.append(f'the owner {d.owner or "official"!r} is not {a.owner!r}')
    if d.mark != ('official' if row.mark == 'official' else 'player'):
        problems.append(f'the dialog shows an {d.mark} helper, the row said {row.mark}')
    if not d.select_tap:
        problems.append('the 選擇 button was not found')
    if problems:
        raise Stop(UNCERTAIN, 'TAPPED ONE ROW; the dialog does not confirm the wanted helper: ' + '; '.join(problems) +
                   f'. Nothing else was tapped (the dialog may still be open). Frame: {dpath}')
    phone.tap(*d.select_tap, f'選擇 helper: {d.owner or "official"} card {d.card} {d.card_name}', before=dpath)
    ppath, pframe = phone.capture('prep')
    phone.record(f'{ppath.name} | captured after tap')
    pview = read_view(pframe, reader, with_warnings=True)
    if pview.kind != 'prep' or pview.prep is None:
        raise Stop(UNCERTAIN, f'TAPPED 選擇; the next screen is {pview.kind}, not 戰鬥準備. Nothing else was tapped. Inspect {ppath}')
    helper = pview.prep.helper
    problems = []
    if pview.warnings is None or pview.warnings:
        problems.append(f'warnings {pview.warnings}')
    # the strip names nothing; the dialog of this run has confirmed the name, the slot must only be near the same card
    if not any(x['card'] == a.card for x in helper['near']):
        problems.append(f'the helper slot is not near card {a.card} ({[x["card"] for x in helper["near"]] or "an unknown or empty slot"}, score {helper["score"]:.2f}/{helper["second"]:.2f})')
    if problems:
        raise Stop(UNCERTAIN, 'TAPPED 選擇; the preparation screen does not confirm the helper: ' + '; '.join(problems) + f'. Inspect {ppath}')
    say(f'HELPER_SELECTED card={a.card} name={want_name} owner={d.owner or "official"} mark={d.mark} row={row.index} dialog_score={d.score:.2f} slot_score={helper["score"]:.2f} '
        f'taps={len(phone.taps)} scrolls={len(phone.swipes)} frame={ppath.name}')
    say('NEXT: this tool never presses 確定. Check stage, difficulty, cost and the approvals, then enter.sh.')
    return OK


class Parser(argparse.ArgumentParser):
    def error(self, message):   # usage errors are exit 1 (refused), not 2 (not found)
        self.print_usage(sys.stderr)
        print(f'{self.prog}: error: {message}', file=sys.stderr)
        sys.exit(REFUSED)


def main(argv=None):
    p = Parser(description=__doc__, epilog=helptext.text('helper'), formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('read', help='list the helpers on a frame (no input)')
    r.add_argument('frame', help='a saved full PNG, or with --live the run folder')
    r.add_argument('--live', action='store_true', help='capture the screen into the run folder first (adb screencap; no input)')
    r.add_argument('--json', action='store_true')
    r.add_argument('--warnings', action='store_true', help='also run the warning scan of step.sh')
    s = sub.add_parser('select', help='open and select a helper, confirm it from fresh frames')
    s.add_argument('run', help='existing run folder (captures and actions.log)')
    s.add_argument('--card', required=True, help='card number, e.g. 2860 (希望吞蝕 ‧ 潘朵拉)')
    s.add_argument('--owner', help='owner name of the helper (text match), or "official"')
    s.add_argument('--prefer', default='official,friend,guild', help='order of the marks (default official,friend,guild)')
    s.add_argument('--max-scrolls', type=int, default=3, help=f'list pages to scroll at most (0 to {MAX_SCROLLS}, default 3)')
    s.add_argument('--allow-near', action='store_true', help='work order 86: also open a row whose portrait is only NEAR the card (not an exact copy: another form of the character may be showing); the dialog name must then read the card name exactly')
    t = sub.add_parser('preset', help='read-only report of the 戰鬥準備 tab bar and team strip')
    t.add_argument('frame')
    for q in (r, s, t):
        q.add_argument('--gallery', help='folder with inventory.csv and crops/ (default: newest phone/datasets/cards-export-*)')
    a = p.parse_args(argv)
    try:
        gallery = Gallery.load(a.gallery)
        return {'read': cmd_read, 'select': cmd_select, 'preset': cmd_preset}[a.cmd](a, gallery)
    except Stop as stop:
        print(stop.message, file=sys.stderr, flush=True)
        return stop.code


if __name__ == '__main__':
    helptext.utf8_streams()
    try:
        sys.exit(main())
    except (OSError, ValueError, cv2.error) as error:
        print(error, file=sys.stderr)
        sys.exit(DEVICE)
