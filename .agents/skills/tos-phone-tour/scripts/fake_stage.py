"""A stand-in for the 關卡資訊 panel of 戰鬥準備 (work order 92): a small game model that draws frames with the SAME pixel structure that `stage_reader` looks for
(wave rows with a rule and an arrow, portraits with a gold marker, skill rows with a white triangle and yellow or red text, an inner skill list that scrolls by
itself) and answers taps and swipes like the recorded frames show. No text is drawn: the rows of a frame carry their text in `frame.meta` (what an OCR would return),
so a test can run the walker, the stitching and the assembly end to end, without a phone and without a font.

What it models (all seen in the recorded frames of 2026-12-16, relic9/ and diva/hl/):
  - the wave list is a list: a tap on a wave row opens that wave (one at a time) and brings it to the top (the band at y 996);
  - the open wave shows the portraits of its enemies (a tap selects one; more than 4 scroll sideways), then the fixed block (name, CD, numbers) and the skill list;
  - the skill list scrolls by itself (a swipe that starts inside it); a swipe elsewhere scrolls the wave list;
  - a skill row opens and closes by a tap (rows below move); a bar row (第 n 階段) opens one bar: the others close and the list jumps so that the row is at the top;
  - frames: 1080x2340, anchors of 戰鬥準備 pasted on black, tab 關卡資訊 red.
It logs every tap and swipe (`events`), and counts taps on anything else than the panel (`bad_taps`: must stay empty).
"""
from dataclasses import dataclass, field
from pathlib import Path
import sys

import cv2
import numpy as np

import stage_reader as R

HERE = Path(__file__).resolve().parent
TOP = 996
BLOCK = 1050            # height of an open wave from its rule to the next rule
ROW = 105               # wave row pitch
INNER_TOP, INNER_BOTTOM = 1510, 1946
SKILL_ROW, LINE_H, GAP = 95, 50, 38
LIST_TOP = 994


class SimFrame(np.ndarray):
    meta = None


@dataclass
class SSkill:
    title: str
    lines: list          # text lines (already with glyph markers), each one row
    glyphs: list = None


@dataclass
class SBar:
    name: str = None
    hp: str = '1 兆'
    atk: str = '1,000'
    defense: str = '2,000'
    skills: list = field(default_factory=list)
    note: str = ''


@dataclass
class SEnemy:
    name: str
    cd: str = '1'
    bars: list = field(default_factory=list)     # one bar = no 階段 rows; several = 第 n 階段 rows


@dataclass
class SWave:
    label: str
    enemies: list = field(default_factory=list)


class FakeStage:
    def __init__(self, waves, opened=0, start_screen='wave_panel', phase_jump=True, inner_gain=1.043, box_extra=40, open_at=996):
        self.waves = waves
        self.screen = start_screen
        self.open_wave = opened          # index or None
        self.outer = 0                   # scroll of the wave list in px (0 = first row at the top)
        self.selected = {}               # wave index -> enemy index
        self.hscroll = {}                # wave index -> px
        self.inner = {}                  # (wave, enemy) -> scroll px
        self.open_bar = {}               # (wave, enemy) -> bar index or None (None: all bar rows closed)
        self.open_skills = set()         # (wave, enemy, bar, skill)
        self.events, self.bad_taps, self.captures = [], [], 0
        self.phase_jump = phase_jump
        self.open_at = open_at            # where the open wave row lands after a tap: 996 as recorded, or 990 (WAVE 3 of the live run: its rule hid under the frame of the list; work order 97)
        self.box_extra = box_extra        # px of the box of the skill list that lie BELOW what shows: the frame of the panel hides the last 40 px of the last row (recorded, work order 97); the wave list scrolled up shows them
        self.inner_gain = inner_gain      # px that the skill list scrolls per px of swipe: 1.043 as measured on the phone (work order 97; the first stand-in had 0.58, a guess)
        self.dialog = False
        self._canvas = {}

    # ------------------------------------------------------------------ layout
    def _wave_y(self):
        """(y of the rule of every wave row, in list order) for the current outer scroll."""
        ys, y = [], TOP - self.outer
        for i, _ in enumerate(self.waves):
            ys.append(y)
            y += BLOCK if i == self.open_wave else ROW
        return ys

    def _content_y(self, i):
        y = 0
        for k in range(i):
            y += BLOCK if k == self.open_wave else ROW
        return y

    def _max_outer(self):
        total = sum(BLOCK if i == self.open_wave else ROW for i in range(len(self.waves)))
        return max(0, total - 929)   # the closing ornament of the list ends at y 1925, as recorded

    def _enemy(self, wi=None):
        wi = self.open_wave if wi is None else wi
        w = self.waves[wi]
        return w.enemies[self.selected.get(wi, 0)]

    def _rows(self, wi):
        """The rows of the skill list of the selected enemy: [(kind, height, payload)] top to bottom, document coordinates from 0."""
        e = self._enemy(wi)
        ei = self.selected.get(wi, 0)
        rows = []
        if len(e.bars) > 1:
            cur = self.open_bar.get((wi, ei))
            for bi, bar in enumerate(e.bars):
                rows.append(('phase', SKILL_ROW, (bi, bar)))
                if cur == bi:
                    rows += self._skill_rows(wi, ei, bi, bar, nested=True)
        else:
            rows += self._skill_rows(wi, ei, 0, e.bars[0], nested=False)
        return rows

    def _skill_rows(self, wi, ei, bi, bar, nested):
        rows = []
        for si, sk in enumerate(bar.skills):
            opened = (wi, ei, bi, si) in self.open_skills
            h = SKILL_ROW + ((60 - SKILL_ROW + LINE_H * len(sk.lines) + GAP - 50 + 50) if opened else 0)
            rows.append(('skill', SKILL_ROW if not opened else 60 + LINE_H * len(sk.lines) + GAP, (bi, si, sk, opened, nested)))
        if nested and bar.note:
            rows.append(('note', LINE_H + 20, (bi, bar.note)))
        return rows

    def _inner_height(self, wi):
        return sum(h for _, h, _ in self._rows(wi))

    def _max_inner(self, wi):
        # the list ends 8 px above the bottom of its box (the gap after the last row is not part of the list): the last text line then sits half under the frame of the panel
        rows = self._rows(wi)
        gap = GAP if rows and rows[-1][0] == 'skill' and rows[-1][2][3] else 0   # the gap after an open skill is not part of the list; a bar row at the end has none
        return max(0, self._inner_height(wi) - gap - (INNER_BOTTOM + self.box_extra - INNER_TOP) + 8)

    # ------------------------------------------------------------------ frames
    def canvas(self, tab='info'):
        if tab in self._canvas:
            return self._canvas[tab].copy()
        img = np.zeros((2340, 1080, 3), np.uint8)
        for a in R.anchors():
            if a['screen'] in ('prep',) or (a['screen'] == 'overview' and tab == 'overview'):
                h, w = a['image'].shape
                img[a['y']:a['y'] + h, a['x']:a['x'] + w] = a['image'][..., None]
        if tab in ('info', 'overview'):
            img[R.TAB_Y[0] - 4:R.TAB_Y[1] + 4, 560:1020] = (53, 54, 118)
            img[R.TAB_Y[0] - 4:R.TAB_Y[1] + 4, 60:520] = (39, 40, 41)
        else:
            img[R.TAB_Y[0] - 4:R.TAB_Y[1] + 4, 60:520] = (116, 88, 51)
            img[R.TAB_Y[0] - 4:R.TAB_Y[1] + 4, 560:1020] = (41, 42, 43)
        for a in R.anchors():   # work order 98: the art of the tab bar of the open tab (the classifier checks it, not only the colour)
            if a['name'] == ('tab_info' if tab in ('info', 'overview') else 'tab_team'):
                h, w = a['image'].shape
                img[a['y']:a['y'] + h, a['x']:a['x'] + w] = a['image'][..., None]
        self._canvas[tab] = img
        return img.copy()

    def capture(self):
        self.captures += 1
        key = (len(self.events), self.screen, self.open_wave, self.outer)
        if getattr(self, '_last_key', None) == key:   # nothing happened since the last capture: the same picture (the panel is still)
            return self._last_frame
        frame = self._capture()
        self._last_key, self._last_frame = key, frame
        return frame

    def _capture(self):
        if self.screen == 'dialog':
            img = self.canvas('info') // 2
            frame = img.view(SimFrame)
            frame.meta = dict(rows=[], bands={}, phases={})
            return frame
        if self.screen == 'team_tab':
            frame = self.canvas('team').view(SimFrame)
            frame.meta = dict(rows=[], bands={}, phases={})
            return frame
        if self.screen == 'levels':
            frame = np.full((2340, 1080, 3), 70, np.uint8).view(SimFrame)
            frame.meta = dict(rows=[], bands={}, phases={})
            return frame
        img = self.canvas('info')
        meta = dict(rows=[], bands={}, phases={}, sticky=None, selected=None)
        clip = np.zeros(img.shape[:2], bool)
        clip[R.PANEL[1]:R.PANEL[3], R.PANEL[0]:R.PANEL[2]] = True
        img[clip] = (40, 40, 45)
        ys = self._wave_y()
        for i, w in enumerate(self.waves):
            y = ys[i]
            if y + (BLOCK if i == self.open_wave else ROW) < R.PANEL[1] + 5 or y > R.PANEL[3] - 70:   # a block that reaches into the panel shows (work order 97: the open wave scrolled up by a little)
                continue
            if y >= LIST_TOP:   # the list scrolls under a fixed frame: a rule above this y is not drawn (recorded)
                self._rect(img, 100, y, 1000, y + 2, (195, 195, 195))             # the rule
            self._rect(img, 100, y + 3, 1000, y + 60, (55, 55, 60))
            if i == self.open_wave:
                self._rect(img, 975, y + 26, 1006, y + 34, (240, 240, 240))       # a wide arrow (its top 26 px under the rule, as recorded)
            else:
                self._rect(img, 984, y + 15, 991, y + 45, (240, 240, 240))        # a tall arrow
            meta['bands'][y] = w.label
            if i == self.open_wave:
                self._draw_wave(img, meta, i, y)
        end = ys[-1] + (BLOCK if len(self.waves) - 1 == self.open_wave else ROW)
        if R.PANEL[1] <= end <= R.PANEL[3] - 20:   # the ornament that closes the list: a rule and an arrow-like mark, no label
            self._rect(img, 100, end, 1000, end + 2, (195, 195, 195))
            self._rect(img, 975, end + 26, 1006, end + 34, (240, 240, 240))
        base = self.canvas('info')   # the panel clips everything: nothing of an open wave that is scrolled far down shows over the buttons under the panel (work order 97)
        img[:R.PANEL[1]] = base[:R.PANEL[1]]
        img[R.PANEL[3]:] = base[R.PANEL[3]:]
        out = img.view(SimFrame)
        out.meta = meta
        return out

    @staticmethod
    def _rect(img, x1, y1, x2, y2, colour, clip=None):
        lo, hi = clip or (R.PANEL[1], R.PANEL[3])
        y1c, y2c = max(R.PANEL[1], lo, y1), min(R.PANEL[3], hi, y2)
        if y2c > y1c:
            img[y1c:y2c, x1:x2] = colour

    def _draw_wave(self, img, meta, wi, y):
        w = self.waves[wi]
        # portraits
        hs = self.hscroll.get(wi, 0)
        sel = self.selected.get(wi, 0)
        rng = np.random.RandomState(7)
        for k, e in enumerate(w.enemies):
            x0 = 66 + 293 * k - hs
            if x0 + 164 < 40 or x0 > 1040:
                continue
            x1, x2 = max(40, x0), min(1040, x0 + 164)
            art = np.random.RandomState(100 + k).randint(30, 220, (140, 164, 3)).astype(np.uint8)
            img[y + 200:y + 340, x1:x2] = art[:, x1 - x0:x2 - x0]
            if k == sel:
                cx = x0 + 82
                pts = np.array([[cx - 22, y + 347], [cx + 22, y + 347], [cx, y + 374]], np.int32)
                cv2.fillPoly(img, [pts], (190, 215, 235))
        e = self._enemy(wi)
        ei = self.selected.get(wi, 0)
        cur_bar = self.open_bar.get((wi, ei)) if len(e.bars) > 1 else 0
        bar = e.bars[cur_bar] if cur_bar is not None else e.bars[0]
        shown = bar
        meta['sticky'] = dict(name=e.name, cd=e.cd, hp=shown.hp, atk=shown.atk, defense=shown.defense)
        meta['selected'] = ei
        # the icons of the skills of the shown bar: two columns of up to three right of the selected portrait
        sx = 66 + 293 * sel - hs + 164
        for n, _ in enumerate(shown.skills):
            col, row = divmod(n, 3)
            ix, iy = sx + 14 + col * 58, y + 195 + row * 56
            img[iy:iy + 44, ix:ix + 44] = (60 + 30 * n, 160 - 20 * n, 200 - 10 * n)
        # fixed block (name, CD and numbers: textured grey, as the live panel is, so that the scroll of the wave list can be measured on it)
        noise = np.random.RandomState(11).randint(40, 120, (90, 940)).astype(np.uint8)
        self._rect(img, 60, y + 380, 1000, y + 470, (20, 20, 20))
        if R.PANEL[1] <= y + 380 and y + 470 <= R.PANEL[3]:
            img[y + 380:y + 470, 60:1000] = noise[..., None]
        self._rect(img, 60, y + 470, 1000, y + 500, (20, 20, 20))
        # inner list
        scroll = self.inner.get((wi, ei), 0)
        doc = 0
        for kind, h, pay in self._rows(wi):
            top = INNER_TOP - scroll + doc + y - TOP
            self._draw_row(img, meta, kind, top, h, pay, y)
            doc += h

    def _draw_row(self, img, meta, kind, top, h, pay, wy):
        lo, hi = INNER_TOP + (wy - TOP), INNER_BOTTOM + self.box_extra + (wy - TOP)
        lo, hi = max(lo, R.PANEL[1]), min(hi, INNER_BOTTOM)   # what shows: the panel clips the box at the top and at the bottom (work order 97: the box is taller than what shows)
        mid = top + 45
        if kind in ('phase', 'skill'):
            if kind == 'phase':
                bi, bar = pay
                opened = self.open_bar.get((self.open_wave, self.selected.get(self.open_wave, 0))) == bi
                nested, title, colour, tx = False, f'第{bi + 1}階段', (0, 0, 255), 100
            else:
                bi, si, sk, opened, nested = pay
                title, colour, tx = sk.title, (0, 235, 255), (170 if nested else 100)
            if lo - 40 <= mid <= hi + 40:   # a row that is cut by the box edge is drawn cut, as the game does
                top_t = mid - (13 if opened else 14)
                self._rect(img, tx, top_t, tx + (28 if opened else 24), top_t + (26 if opened else 29), (240, 240, 240), clip=(lo, hi))
                self._rect(img, tx + 45, mid - 15, tx + 45 + 420, mid + 15, colour, clip=(lo, hi))
            if lo - 20 <= mid <= hi + 20:
                complete = lo <= mid - 20 and mid + 20 <= hi
                meta['rows'].append(dict(kind=kind, y=mid, text=title, x=tx + 45, expanded=bool(opened), edge=not complete,
                                         bar=(pay[0] if kind == 'phase' else None), nested=nested, tri_x=tx))
                if kind == 'phase':
                    meta['phases'][mid] = pay[0] + 1
            if kind == 'skill' and opened:
                sk = pay[2]
                for n, text in enumerate(sk.lines):
                    ly = top + 60 + LINE_H * n + 14
                    self._line(img, meta, ly, text, pay[4], lo, hi, sk.glyphs[n] if sk.glyphs else None)
        elif kind == 'note':
            self._line(img, meta, top + 25, pay[1], False, lo, hi, None, note=True)

    def _line(self, img, meta, y, text, nested, lo, hi, glyph, note=False):
        x = 147 if note else (218 if nested else 148)
        complete = lo <= y - 20 and y + 20 <= hi
        if lo - 25 <= y <= hi + 25:
            self._rect(img, x, y - 14, x + 20 + 14 * len(text), y + 14, (235, 235, 235), clip=(lo, hi))
            meta['rows'].append(dict(kind='line', y=y, text=text, x=x, edge=not complete, glyph=glyph, note=note))

    # ------------------------------------------------------------------ input
    def tap(self, x, y):
        self.events.append(('tap', x, y))
        if self.screen == 'team_tab':
            if 560 <= x <= 1020 and 925 <= y <= 965:
                self.screen = 'wave_panel'
            return
        if self.screen != 'wave_panel':
            self.bad_taps.append((x, y, self.screen))
            return
        if not (60 <= x <= 1000 and 1000 <= y <= 1945):
            self.bad_taps.append((x, y, 'outside the panel'))
            return
        ys = self._wave_y()
        for i, wy in enumerate(ys):
            if wy <= y <= wy + 60 and i != self.open_wave:
                self.outer_to_open(i)
                return
        if self.open_wave is None:
            return
        wi = self.open_wave
        wy = ys[wi]
        if wy + 190 <= y <= wy + 350:   # portraits
            hs = self.hscroll.get(wi, 0)
            for k in range(len(self.waves[wi].enemies)):
                x0 = 66 + 293 * k - hs
                if x0 <= x <= x0 + 164 and k != self.selected.get(wi, 0):
                    self.selected[wi] = k
                    self.inner[(wi, k)] = 0
                    return
            return
        if y >= INNER_TOP + (wy - TOP) and y <= INNER_BOTTOM + (wy - TOP):
            ei = self.selected.get(wi, 0)
            scroll = self.inner.get((wi, ei), 0)
            doc = 0
            for kind, h, pay in self._rows(wi):
                top = INNER_TOP - scroll + doc + (wy - TOP)
                mid = top + 45
                if kind in ('phase', 'skill') and abs(y - mid) <= 40 and top + 90 > INNER_TOP + (wy - TOP) - 0 and mid + 15 <= INNER_BOTTOM + (wy - TOP):
                    if kind == 'phase':
                        bi = pay[0]
                        self.open_bar[(wi, ei)] = bi
                        for key in [k for k in self.open_skills if k[:2] == (wi, ei)]:
                            pass
                        if self.phase_jump:
                            self.inner[(wi, ei)] = bi * SKILL_ROW
                        return
                    bi, si, sk, opened, nested = pay
                    key = (wi, ei, bi, si)
                    if key in self.open_skills:
                        self.open_skills.discard(key)
                    else:
                        self.open_skills.add(key)
                    self.inner[(wi, ei)] = min(self.inner.get((wi, ei), 0), self._max_inner(wi))
                    return
                doc += h

    def outer_to_open(self, i):
        self.open_wave = i
        self.outer = self._content_y(i) + (TOP - self.open_at)
        self.outer = min(self.outer, 10 ** 6)

    def swipe(self, x1, y1, x2, y2, ms):
        self.events.append(('swipe', x1, y1, x2, y2))
        if self.screen != 'wave_panel':
            self.bad_taps.append((x1, y1, 'swipe on ' + self.screen))
            return
        dy = y1 - y2
        if self.open_wave is not None:
            wy = self._wave_y()[self.open_wave]
            ei = self.selected.get(self.open_wave, 0)
            if INNER_TOP + (wy - TOP) <= y1 <= INNER_BOTTOM + (wy - TOP):
                key = (self.open_wave, ei)
                self.inner[key] = int(min(max(0, self.inner.get(key, 0) + dy * self.inner_gain), self._max_inner(self.open_wave)))
                return
            if wy + 190 <= y1 <= wy + 350 and abs(x1 - x2) > abs(y1 - y2):
                n = len(self.waves[self.open_wave].enemies)
                limit = max(0, 66 + 293 * n - 1040)
                self.hscroll[self.open_wave] = int(min(max(0, self.hscroll.get(self.open_wave, 0) + (x1 - x2) * 0.9), limit))
                return
        self.outer = int(min(max(0, self.outer + dy * 0.9), self._max_outer()))

    # ------------------------------------------------------------------ the OCR stand-in
    def truth(self):
        """Every skill of the stage in reading order: [(wave label, enemy name, bar index, title, [lines])]."""
        out = []
        for w in self.waves:
            for e in w.enemies:
                for bi, bar in enumerate(e.bars):
                    for sk in bar.skills:
                        out.append((w.label, e.name, bi, sk.title, list(sk.lines)))
        return out
