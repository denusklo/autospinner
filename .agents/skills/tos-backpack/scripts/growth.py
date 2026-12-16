"""Drive the 強化合成 screen (game 2026.700) of ONE approved plan UP TO the 確定 button and STOP there (work order 67).

    growth.py APPROVED.json RUN              live: grid -> target -> 強化合成 -> tab -> materials -> STOP before 確定
    growth.py APPROVED.json RUN --dry        read only: captures and reads, sends NO input
    growth.py --check-plan APPROVED.json     validate the plan file, no phone
    growth.py --where INVENTORY.csv --card-number N      where a card number sits in the backpack (slot, column, row, swipes); no phone
    growth.py --wrap READ.json PLAN.json --target-number N --cell COL,ROW --max-fee F --approved-by TEXT --out APPROVED.json

THE POINTS: every tap, swipe and forbidden zone of the route (backpack > card > card menu > 強化合成 > tab > 顯示所有 > tiles > STOP
before 確定, and the way out) is in ONE tracked table, layouts/<game version>/growth/points.json (growth_points.py prints it). This tool
takes its zones, fixed points and tile geometry from it, checks that the frame shows the screen of a point before it sends it, and
writes to RUN/actions.log one line per input (frame before | tap or longpress x,y | point NAME | why) and one line with the frame after
it. A game version without that file stops the tool. growth.py --where INVENTORY.csv --card-number N says where a card sits.

A plan may name a LEVEL WINDOW instead of the level cap (work order 81; growth_plan.py --target-level 90 makes it): plan.window
{target_level, level_min, level_max, exp_lo?, exp_hi?}. The Exp of the plan then stays below the Exp to the cap, and the
level is judged by the GAME: after the last unit is selected the tool reads the preview of the 強化詳情 panel (Lv.N/cap, Exp to
the cap, 所需金幣, the 強化經驗加成 line) and accepts only when the level the game shows is inside level_min..level_max. A level
outside, or a preview that cannot be read, stops the run with exit 6: NOTHING is deselected by guess, the selection stays on the
screen, final.png and the list of selected units are reported, 確定 is not pressed. A window plan never contains an item of
7,000,000 Exp or more. Without a window the plan must fill the level to the cap as before.

WORK ORDER 82 (first live use of 2026-12-13, game 2026.701):
 - The game opens 強化合成 on the 技能強化 tab every time. After EVERY tab tap, 顯示所有 tap and the opening of the screen the tool captures
   again (no input) until the wanted tab is lit AND the tile list has CHANGED to the list of it AND two reads in a row agree (wait_list; at most
   LIST_POLLS captures / LIST_MAX seconds, then it stops, exit 3, nothing tapped). It never reads a list 4 s after a tap and trusts it.
 - ONE TAP on a tile opens the QUANTITY SELECTOR over it (CLEAR, -, a green count, +, MAX; list and panel dimmed): a known screen (classify
   'selector', growth_selector.py). The tool reads the count and the panel (+ Exp, 累計經驗值, 所需金幣, Lv. MAX or the level), compares them with
   the plan and STOPS: how to close the selector with the selection kept was never observed (points.json selector_close), so nothing is tapped
   on it (+, -, CLEAR, MAX stay NOT PROVEN) and no second tile is tapped. Exit 7 = the first unit matched; exit 5 = it did not.
 - Exp per unit = tile value x row factor (plan.selection[].factor = attribute factor x (1 + bonus), see growth_plan.py; proven: false marks a guess).
   The window plan taps its SMALLEST item first. The panel + Exp must equal the plan within 1 percent; else the run stops (exit 5) and prints
   the MEASURED factor (re-plan with growth_plan.py --factor, or --factor-for ATTR=F). A plan with an UNPROVEN row runs only as the one-unit probe.
 - The fee ceiling (expect.max_fee, --max-fee) is compared with 所需金幣 of the panel (100 for one 6,000,000 item on 2026-12-13).
 - A window plan whose panel shows "Lv. MAX" (the level cap) while the window ends below the cap is refused: exit 6, the selector stays open.

THE USER PRESSES EVERY FINAL CONFIRM HIMSELF (docs/game/backlog.md, "User rules for cards"). This tool never taps 確定, never taps
填滿經驗值 (a plan with fill_exp is refused: the game would pick materials by itself, reserved ones too), never opens or
touches 分解 / 移至素材背包 / a sale. Every tap goes through one guard that allows only five kinds of tap (a portrait
cell of the grid, the 強化合成 card of the popup, a tab, the 顯示所有 box, a material tile) and refuses a point inside
the 確定 button (padded), the 填滿經驗值 button or the bottom bar (y > 1790).

APPROVED.json (made by --wrap from the growth_read.py --json read and the growth_plan.py --json plan of work order 64,
after the user approved the exact target and materials):
  approved {by, at}                 who approved and when (required)
  target {card_number, cell [col,row], attribute?, level?, max_level?, skill_level?, name?}
                                    card_number is read on the detail page (long-press) and must match; cell is the
                                    portrait on the grid on screen now: column 0..4, row = index among the grid rows
                                    that are visible (0 = top row). attribute/level/name are cross-checked.
  mode level | skill                tab of the screen (等級強化 / 技能強化)
  list {show_all, exp_to_max, skill_exp_to_max, bonus_percent}   state of the screen the plan was made from
  plan.window {target_level, level_min, level_max}   optional: a level window instead of the cap (see above)
  expect {max_fee, level_after?}    fee ceiling (required); level_after is compared when the panel shows it
  plan                              the growth_plan.py --json result: selection[{value, attribute, count, owned, tile
                                    [col,row], factor?, proven?}] (factor = Exp per unit / value, default plan.factor), need, factor, total, reserved. The first screen of the list only: the
                                    tool does not scroll.

Safety: every tap follows a fresh capture and a gate that recognises the screen (pixel anchors from the saved frames,
layouts/2026.700/growth and backpack). The target is verified by its card number on the detail page, and again by the
portrait on the grid before the tap and by attribute, level and Exp on the 強化合成 screen. Every material tile is read
(Exp value, attribute, owned count) and must equal the plan BEFORE it is tapped; after each tap the 強化詳情 panel must
show exactly the expected Exp (plan total x factor), the fee must stay within max_fee, no warning text may show, the
first tap on a tile must change that tile and no other tile may change. Any difference, a dialog over the screen, a warning, a reserved
or unplanned tile selected: the tool stops. WHAT A SECOND TAP ON A SELECTED TILE DOES IS NOT KNOWN (it may add a unit or remove the
unit): the tool never assumes both. Without --tap-rule a run taps each tile at most once and NEVER taps a tile again (no undo: a
stop after a tap leaves the selection, exit 5). --tap-rule add (a second tap adds a unit; counts above 1 allowed, no undo) and
--tap-rule toggle (a second tap removes the unit; counts must be 1, a stop undoes by tapping again, exit 4) are for an operator who has
SEEN it. Without --proven the run is a probe: ONE tile, ONE tap, then it reads what the tap did and stops (exit 7), nothing undone.
Before any input the installed game version (adb, read only) must equal the version of the points table, else exit 3.
The sha256 of the plan file is printed at the start and by --wrap.
It never repeats an input whose result it cannot see and sends nothing after a gate fails.

Run folder RUN (new or empty): the frame before every input (NNN-before.png), final.png, actions.log, growth.log.

Exit codes
  0  done: the plan is selected and verified, the 確定 button is NOT pressed (or --dry: everything read agrees)
  2  usage or plan file error (nothing sent)
  3  stopped, no material was tapped (a gate, identity, tile, count or screen check failed; --dry: a difference)
  4  stopped after a material tap; --tap-rule toggle only: every selected unit was undone and the panel is back at the start values
  7  probe done (one tile, one tap, nothing undone): the quantity selector is OPEN with the unit; growth.log and final.png say what the tap did
  6  window plan: every unit is selected and the Exp is as planned, but the level that the game shows is outside the window or not
     readable: the selection is LEFT on the screen on purpose (nothing is deselected by guess); see final.png
  5  stopped and a selection may be LEFT on the screen (no undo without --tap-rule toggle, undo failed, a dialog opened)
Exits 5, 6 and 7 leave a selection on the screen. Only the USER presses 確定; the operator touches nothing and reports (USER_ONLY below).
USB only unless --allow-wifi (pinned IPv4:port in TOS_SERIAL), the rules of scan_backpack.py.
"""
import argparse
import csv
import hashlib
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import time

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
GLOSSARY = ROOT / '.agents/skills/tos-team-glossary/scripts'
for _p in (str(GLOSSARY), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import growth_read as gr  # noqa: E402
import growth_selector as gs  # noqa: E402
import scan_backpack as sb  # noqa: E402  (Device, gates, grid detection; also puts phone/tools and the tour scripts on sys.path)
import inventory as inv  # noqa: E402
import layout  # noqa: E402
import screen  # noqa: E402
from ocr import normalize  # noqa: E402

GROWTH_ANCHORS = layout.load().dir / 'growth'
CENTERS = gr.CENTERS
BIG_ITEM = 7_000_000              # a window plan never selects an item worth this much or more
MAX_UNITS = 60                    # most single taps one plan may need
MAX_TAPS_DEFAULT = 60
TAP_RULES = ('add', 'toggle')
SETTLE_STEP, SETTLE_MAX = .6, 9.0  # seconds: capture-only wait for the panel to show the new numbers
SCREEN_STEP, SCREEN_MAX = .5, 12.0
LIST_STEP, LIST_MAX, LIST_POLLS = .6, 15.0, 24   # wait for the list of a tab / 顯示所有: seconds between captures, longest wait, most captures
PROBE_TOLERANCE = .01                            # probe: the panel Exp of the first unit may differ from the plan by this share, else stop (work order 82)
BANNER_STEP, BANNER_MAX = 1.0, 30.0

# ---- tap zones. A tap is allowed only for a point of points.json (layouts/<version>/growth), inside its zone, and never inside a
# forbidden zone. Nothing below is a coordinate of this file: every zone, fixed point and the tile geometry come from that table.
POINTS = gr.POINTS
TAP_ZONES = POINTS.zones                       # point name -> zone (cell, popup_fusion, tab_level, tab_skill, show_all, tile)
FORBIDDEN = POINTS.forbidden                   # 確定 button (padded), 填滿經驗值 button, bottom bar
TAB_POINTS = {'level': POINTS.xy('tab_level'), 'skill': POINTS.xy('tab_skill')}
SHOW_ALL_POINT = POINTS.xy('show_all')
FUSION_POINT = POINTS.xy('popup_fusion')
TILE_DY = POINTS.regions['tile']['dy']         # tile art centre above the Exp text
TILE_BOX = tuple(POINTS.regions['tile']['box'])  # tile (art and count bar) relative to (column centre, Exp text y)
TILE_PIXEL = 40                    # a pixel counts as changed above this channel difference
TILE_CHANGED_MIN = .004            # the tapped tile must change by at least this share of its pixels
TILE_OTHER_MAX = .002              # any other tile may change by at most this share
WARNING_WORDS = ('稀有', '最愛', '警告', '無法', '不足', '已達', '上限', '是否', '確認', '注意', '潛力', '錯誤', '失敗', '已滿', '購買')


class PlanError(ValueError):
    """The approved plan file is not usable. Nothing was sent."""


class Stop(Exception):
    """A check failed. No further input except the undo of a selection when `undo` is true."""

    def __init__(self, text, undo=False):
        super().__init__(text)
        self.undo = undo


USER_ONLY = ('Only the USER presses 確定 (and decides to leave this screen). The operator touches nothing (no tile, no 確定, no back arrow), '
             'takes a screenshot, reports to the user and waits. do NOT press 確定')


class ProbeDone(Stop):
    """The probe (one tile, one tap) is done. Nothing is undone: what a second tap does is not known."""

    def __init__(self, text):
        super().__init__(text, False)


class Hold(Stop):
    """Window plan: the selection is complete and as planned, but the game's preview level is not accepted. Nothing is undone."""

    def __init__(self, text):
        super().__init__(text, False)


# ---------------------------------------------------------------- plan file

def _box(value, name):
    if not (isinstance(value, list) and len(value) == 2 and all(isinstance(v, int) for v in value)):
        raise PlanError(f'{name} must be [col, row] of integers')
    return value


def load_window(window, mode, selection, total, factor):
    """The level window of a plan (work order 81): whole numbers, level tab only, no item of BIG_ITEM Exp or more."""
    if not isinstance(window, dict):
        raise PlanError('plan.window must be an object {target_level, level_min, level_max}')
    if mode != 'level':
        raise PlanError('a level window belongs to the level tab (mode level)')
    vals = {k: window.get(k) for k in ('target_level', 'level_min', 'level_max')}
    if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 2 for v in vals.values()):
        raise PlanError('plan.window needs whole numbers target_level, level_min and level_max (2 or more)')
    if not vals['level_min'] <= vals['target_level'] <= vals['level_max']:
        raise PlanError('plan.window must satisfy level_min <= target_level <= level_max')
    big = [s['value'] for s in selection if s['value'] >= BIG_ITEM]
    if big:
        raise PlanError(f'a window plan never uses an item of {BIG_ITEM:,} Exp or more (the selection has {big[0]:,})')
    out = dict(vals)
    for key in ('exp_lo', 'exp_hi'):                     # written by growth_plan.py: the plan file must agree with itself
        if window.get(key) is not None:
            if not isinstance(window[key], int):
                raise PlanError(f'plan.window.{key} must be a whole number')
            out[key] = window[key]
    got = round(sum(s['value'] * s['count'] * s.get('factor', factor) for s in selection))   # the Exp model of work order 82: a row may carry its own factor
    if 'exp_lo' in out and got < out['exp_lo']:
        raise PlanError(f'the selection gives {got:,} Exp, below the window ({out["exp_lo"]:,}..)')
    if 'exp_hi' in out and got > out['exp_hi']:
        raise PlanError(f'the selection gives {got:,} Exp, above the window (..{out["exp_hi"]:,})')
    if got <= 0:
        raise PlanError('the selection gives no Exp')
    return out


def load_plan(data):
    """Check an approved plan (dict) and return it normalised. PlanError on anything unusual."""
    if not isinstance(data, dict):
        raise PlanError('the plan file must be a JSON object')
    approved = data.get('approved')
    if not (isinstance(approved, dict) and approved.get('by') and approved.get('at')):
        raise PlanError('approved {by, at} is missing: the user must approve the exact target and materials first')
    target = data.get('target') or {}
    if not isinstance(target.get('card_number'), int) or target['card_number'] <= 0:
        raise PlanError('target.card_number (integer, read on the detail page) is missing')
    col, row = _box(target.get('cell'), 'target.cell')
    if not (0 <= col <= 4 and 0 <= row <= 6):
        raise PlanError('target.cell is outside the grid (col 0..4, visible row 0..6)')
    mode = data.get('mode')
    if mode not in ('level', 'skill'):
        raise PlanError('mode must be level or skill')
    if data.get('fill_exp') or (data.get('plan') or {}).get('fill_exp') or (data.get('expect') or {}).get('fill_exp'):
        raise PlanError('fill_exp is not supported: 填滿經驗值 lets the game choose materials, reserved ones included')
    plan = data.get('plan') or {}
    if plan.get('goal') != mode:
        raise PlanError(f'plan.goal {plan.get("goal")!r} differs from mode {mode!r}')
    if plan.get('reached') is not True:
        raise PlanError('the plan does not reach its goal (reached is not true)')
    selection = plan.get('selection') or []
    if not selection:
        raise PlanError('the plan selects nothing')
    factor = plan.get('factor', 1.0)
    if not isinstance(factor, (int, float)) or factor <= 0:
        raise PlanError('plan.factor must be a positive number')
    need = plan.get('need')
    if not isinstance(need, int) or need <= 0:
        raise PlanError('plan.need (Exp needed) is missing')
    units, clean = 0, []
    for s in selection:
        for key in ('value', 'count', 'owned', 'tile', 'attribute'):
            if s.get(key) is None:
                raise PlanError(f'a selection row has no {key}: {s}')
        c, r = _box(s['tile'], 'selection.tile')
        if not (isinstance(s['count'], int) and s['count'] >= 1) or not (isinstance(s['owned'], int) and s['count'] <= s['owned']):
            raise PlanError(f'selection {s["value"]}: count must be 1..owned')
        if not (0 <= c <= 4 and r >= 0):
            raise PlanError(f'selection tile {s["tile"]} is outside the list')
        row_factor = s.get('factor', factor)
        if not isinstance(row_factor, (int, float)) or isinstance(row_factor, bool) or row_factor <= 0:
            raise PlanError(f'selection {s["value"]}: factor must be a positive number')
        if s.get('proven') not in (None, True, False):
            raise PlanError(f'selection {s["value"]}: proven must be true, false or absent')
        units += s['count']
        clean.append(dict(value=int(s['value']), attribute=s['attribute'], count=s['count'], owned=s['owned'], tile=[c, r],
                          factor=float(row_factor), proven=s.get('proven')))
    if len({tuple(s['tile']) for s in clean}) != len(clean):
        raise PlanError('two selection rows share one tile')
    if units > MAX_UNITS or len(clean) > 50:
        raise PlanError(f'{units} single taps in {len(clean)} kinds: more than {MAX_UNITS} taps / 50 kinds; split the plan')
    for r in plan.get('reserved') or []:            # never plan more units of a tile than are left after the reservation
        if r.get('reserved'):
            for s in clean:
                if (s['value'], s['attribute']) == (r['value'], r.get('attribute')) and s['count'] > r['owned'] - r['reserved']:
                    raise PlanError(f'selection {s["value"]} {s["attribute"]}: {r["reserved"]} of {r["owned"]} units are reserved ({r.get("why")})')
    total = sum(s['value'] * s['count'] for s in clean)
    exp_total = sum(s['value'] * s['count'] * s['factor'] for s in clean)       # Exp the game should give: tile value x row factor (attribute x bonus)
    window = plan.get('window')
    if window is None:
        if round(exp_total) < need:
            raise PlanError(f'the selection gives {round(exp_total):,} Exp, less than the need {need:,}')
    else:
        window = load_window(window, mode, clean, total, factor)
    expect = data.get('expect') or {}
    if not isinstance(expect.get('max_fee'), int) or expect['max_fee'] < 0:
        raise PlanError('expect.max_fee (integer coins) is required')
    lst = data.get('list') or {}
    if not isinstance(lst.get('show_all'), bool):
        raise PlanError('list.show_all (true/false, the state of the screen the plan was made from) is required')
    return dict(approved=approved, target=dict(target, cell=[col, row]), mode=mode, list=lst, expect=expect,
                selection=clean, need=need, factor=float(factor), total=total, exp_total=exp_total, units=units, window=window,
                unproven=[s for s in clean if s['proven'] is False])


GRID_COLS, GRID_VISIBLE_ROWS, SWIPE_ROWS = 5, 6, 4    # grid columns; rows visible after the swipe to the top; rows one scroll swipe moves


def where(csv_path, number):
    """Places of card `number` in a scan's inventory.csv (columns slot, card_id): [(slot, col, absolute row, swipes, visible row)].
    The place moves when cards are added or removed: the csv is a dated snapshot and growth.py verifies the number on the detail page."""
    out = []
    with open(csv_path, encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            if re.sub(r'\D', '', row.get('card_id') or '') == str(number):
                slot = int(row['slot'])
                col, line = (slot - 1) % GRID_COLS, (slot - 1) // GRID_COLS
                swipes = max(0, -(-(line - (GRID_VISIBLE_ROWS - 1)) // SWIPE_ROWS))
                out.append((slot, col, line, swipes, line - swipes * SWIPE_ROWS))
    return out


def wrap(read, plan, target_number, cell, max_fee, approved_by, name=None, at=None):
    """The approved plan file from a growth_read.py read (dict) and a growth_plan.py result (dict)."""
    if isinstance(read, list):
        if len(read) != 1:
            raise PlanError('give the read of ONE frame')
        read = read[0]
    t = read['target']
    data = dict(
        format='growth-approved-1', approved=dict(by=approved_by, at=at or datetime.now().astimezone().isoformat(timespec='seconds')),
        target=dict(card_number=target_number, cell=cell, attribute=t.get('attribute'), level=t.get('level'), max_level=t.get('max_level'),
                    skill_level=t.get('skill_level'), max_skill_level=t.get('max_skill_level'), name=name),
        mode=plan['goal'],
        list=dict(show_all=read['show_all'], tab=read['tab'], exp_to_max=read['exp_to_max'], skill_exp_to_max=read['skill_exp_to_max'],
                  bonus_percent=read['bonus_percent'], fee=read['fee']),
        expect=dict(max_fee=max_fee), plan=plan)
    load_plan(data)
    return data


# ---------------------------------------------------------------- screens

def _anchor_meta(name):
    meta = json.loads((GROWTH_ANCHORS / 'anchors.json').read_text(encoding='utf-8'))['anchors'][name]
    return cv2.imread(str(GROWTH_ANCHORS / f'{name}.png')), meta


_anchors = {}


def anchor_same(frame, name, limit=6.0):
    """Pixel anchor of the growth folder (same test as scan_backpack._same: mean difference and bright-pixel level)."""
    if name not in _anchors:
        _anchors[name] = _anchor_meta(name)
    image, m = _anchors[name]
    part = frame[m['y']:m['y'] + m['h'], m['x']:m['x'] + m['w']]
    if float(np.abs(part.astype(np.int16) - image.astype(np.int16)).mean()) >= limit:
        return False
    bright = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) > 120
    if bright.any():
        return abs(float(part[bright].mean()) - float(image[bright].mean())) < 4.0
    return True


def classify(frame):
    """'popup' (card popup with 強化合成), 'grid' (ordinary backpack), 'detail', 'growth' (強化合成 screen), 'selector' (the quantity selector over a
    material tile, work order 82) or 'other'."""
    if anchor_same(frame, 'popup_fusion'):
        return 'popup'
    if sb.is_grid(frame):
        return 'grid'
    if sb.is_detail(frame):
        return 'detail'
    if all(anchor_same(frame, n) for n in ('growth_header', 'growth_panel', 'growth_hint')):
        return 'growth'
    if gs.find(frame)['found']:
        return 'selector'
    return 'other'


def inside(point, box):
    x, y = point
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def bad_texts(texts):
    """OCR texts that contain a warning word: any one of them stops the run."""
    return [t for t in texts if any(w in t for w in WARNING_WORDS)]


def tile_point(col, exp_y):
    return CENTERS[col], exp_y + TILE_DY


def tile_changed(before, after, col, exp_y):
    """Share of the tile's pixels that differ clearly between two frames."""
    cx = CENTERS[col]
    x1, y1, x2, y2 = cx + TILE_BOX[0], exp_y + TILE_BOX[1], cx + TILE_BOX[2], exp_y + TILE_BOX[3]
    if y1 < 0 or y2 > before.shape[0]:
        return 0.0
    diff = np.abs(before[y1:y2, x1:x2].astype(np.int16) - after[y1:y2, x1:x2].astype(np.int16)).max(2)
    return float((diff > TILE_PIXEL).mean())


def list_signature(r):
    """What the list shows: every tile as (tile, Exp value, colour, owned count). A list that has settled gives the same signature on two reads."""
    return tuple((tuple(m['tile']), m['value'], m['attribute'], m['owned']) for m in r['materials'])


# ---------------------------------------------------------------- guarded input

class Pad:
    """The only way to send input. Records every input; refuses a tap outside its zone or inside a forbidden zone."""

    def __init__(self, dev, dry=False, max_taps=MAX_TAPS_DEFAULT):
        self.dev, self.dry, self.max_taps = dev, dry, max_taps
        self.sent = []     # (kind, x, y, why)
        self.tile_taps = 0

    def check(self, kind, x, y, undo=False):
        """Raises Stop when the tap is not allowed. No side effect. The tap limit does not apply to the undo of a selection."""
        if self.dry:
            raise AssertionError('--dry must not send input')
        zone = TAP_ZONES.get(kind)
        if zone is None or not inside((x, y), zone):
            raise Stop(f'refused: a {kind} tap at {x},{y} is outside its zone {zone}')
        for name, box in FORBIDDEN.items():
            if inside((x, y), box):
                raise Stop(f'refused: the tap {x},{y} lies in the forbidden zone {name} {box}')
        if kind == 'tile' and self.tile_taps >= self.max_taps and not undo:
            raise Stop(f'refused: --max-taps {self.max_taps} reached')

    def tap(self, kind, x, y, why, undo=False):
        x, y = int(x), int(y)
        self.check(kind, x, y, undo)
        self.sent.append((kind, x, y, why))
        if kind == 'tile':
            self.tile_taps += 1      # counted before the input: an input that fails may still have arrived
        self.dev.tap(x, y)

    def longpress(self, kind, x, y, why, ms=900):
        x, y = int(x), int(y)
        self.check(kind, x, y)
        self.sent.append((kind, x, y, why))
        self.dev.longpress(x, y, ms)

    def back(self, why, kind='detail_back'):
        if self.dry:
            raise AssertionError('--dry must not send input')
        self.sent.append((kind, 0, 0, why))
        self.dev.back()


# ---------------------------------------------------------------- the run

class Growth:
    def __init__(self, dev, plan, run, reader=None, *, dry=False, max_taps=MAX_TAPS_DEFAULT, sleep=time.sleep, clock=time.monotonic,
                 say=None, read_fn=None, number_fn=None, popup_fn=None, tap_rule=None, version_fn=None, selector_fn=None):
        self.dev, self.plan, self.run, self.dry = dev, plan, Path(run), dry
        self.tap_rule = tap_rule
        self.version_fn = version_fn or (lambda: layout.detect_version(getattr(dev, 'serial', None)))
        self.reader = reader
        self.pad = Pad(dev, dry, max_taps)
        self.sleep, self.clock = sleep, clock
        self.read_fn = read_fn or (lambda image: gr.read_image(image, self.engine(), 'live'))
        self.number_fn = number_fn or (lambda image: inv.details(self.engine(), image, 'detail')['card_id'])
        self.popup_fn = popup_fn or (lambda image: inv.details(self.engine(), image, 'popup'))
        self.selector_fn = selector_fn or (lambda image, tile: gs.read(self.engine(), image, tile, 'live'))
        self.say = say or self._say
        self.n = 0
        self.raw = {}
        self.stack = []        # selected single units: dict(col, exp_y, value, stray)
        self.base = None       # the read at the start of the selection
        self.last_read = None  # the newest settled read
        self.number_seen = None  # card number read on the detail page of this run (digits)
        self.pending_after = None  # frame name of the last input, until the next frame is saved (its 'after' frame)

    # --- plumbing
    def engine(self):
        if self.reader is None:
            self.reader = screen.engine()
        return self.reader

    def _say(self, text):
        line = f'{datetime.now():%H:%M:%S} {text}'
        print(line, flush=True)
        with (self.run / 'growth.log').open('a', encoding='utf-8') as f:
            f.write(line + '\n')

    def log_action(self, frame_name, what):
        with (self.run / 'actions.log').open('a', encoding='utf-8') as f:
            f.write(f'{datetime.now().astimezone().isoformat(timespec="seconds")} | {frame_name} | {what}\n')

    def save(self, frame, name):
        """Write the frame; the bytes the phone sent when this frame came from a capture (no second encoding). A frame saved after an
        input is the 'after' frame of that input: actions.log names it."""
        path = self.run / name
        raw = self.raw.get(id(frame))
        with path.open('xb') as f:
            f.write(raw[1] if raw and raw[0] is frame else cv2.imencode('.png', frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes())
        if self.pending_after:
            self.log_action(self.pending_after, f'after: {name}')
            self.pending_after = None
        return name

    def close_log(self):
        if self.pending_after:
            self.log_action(self.pending_after, 'after: none (the run ended here; see growth.log)')
            self.pending_after = None

    def frame(self):
        data = self.dev.screencap()
        image = sb.decode(data)
        self.raw = {id(image): (image, data)}      # only the newest capture is kept
        return image

    def send(self, frame, kind, x, y, why, how='tap', undo=False):
        """Save the frame the input is based on, send the input through the guard, log it. `kind` is the NAME of a growth.py point of
        points.json; the frame must show the screen that point belongs to (the check made before the tap)."""
        point = POINTS.points.get(kind)
        if point is None or not point['driver'].startswith('growth.py'):
            raise Stop(f'refused: {kind!r} is not a growth.py point of points.json (layout {POINTS.version})')
        seen = classify(frame)
        if seen != point['screen']:
            raise Stop(f'refused: point {kind} belongs to the {point["screen"]} screen, the frame shows {seen}; no input sent')
        if how != 'back':
            self.pad.check(kind, int(x), int(y), undo)     # refuse before anything is logged or sent
        self.n += 1
        name = self.save(frame, f'{self.n:03}-before.png')
        self.log_action(name, f'{how} {x},{y} | point {kind} | {why}' if how != 'back' else f'back | point {kind} | {why}')
        self.pending_after = name
        if how == 'tap':
            self.pad.tap(kind, x, y, why, undo)
        elif how == 'longpress':
            self.pad.longpress(kind, x, y, why)
        else:
            self.pad.back(why, kind)

    def wait_for(self, kind, why, max_s=SCREEN_MAX):
        """Capture (no input) until the screen is `kind`; Stop when it does not show within max_s."""
        start, last = self.clock(), None
        while True:
            frame = self.frame()
            last = classify(frame)
            if last == kind:
                return frame
            if self.clock() - start > max_s:
                raise Stop(f'{why}: expected the {kind} screen, saw {last} after {max_s:g} s; no further input')
            self.sleep(SCREEN_STEP)

    def wait_any(self, kinds, why, max_s=SCREEN_MAX):
        """Capture (no input) until the screen is one of `kinds`; the frame and its kind. Stop when it does not show within max_s."""
        start = self.clock()
        while True:
            frame = self.frame()
            seen = classify(frame)
            if seen in kinds:
                return frame, seen
            if self.clock() - start > max_s:
                raise Stop(f'{why}: expected the {" or the ".join(kinds)} screen, saw {seen} after {max_s:g} s; no further input')
            self.sleep(SCREEN_STEP)

    def wait_list(self, what, tab=None, show_all=None, before=None):
        """Work order 82 (the tab race of 2026-12-13: 4 s after the tap on 等級強化 the tool still read the skill list and stopped). Capture and read
        (NO input) until the screen shows the wanted tab (lit) and the wanted 顯示所有 state AND the tile list has CHANGED to the list of it
        (it differs from `before`, the list before the tap) AND two reads in a row give the same list. Bounded by LIST_POLLS captures and LIST_MAX
        seconds: then Stop, nothing is tapped after it. The same wait follows 顯示所有 and the opening of the screen (before None = settled only)."""
        start, prev, polls = self.clock(), None, 0
        while True:
            frame = self.wait_for('growth', what)
            r = self.read(frame, what)
            self.last_read = r
            polls += 1
            sig = list_signature(r)
            problem = None
            if tab is not None and r['tab'] != tab:
                problem = f'the {tab} tab is not lit (the screen shows the {r["tab"]} tab)'
            elif show_all is not None and r['show_all'] != show_all:
                problem = f'顯示所有 is {"on" if r["show_all"] else "off"}, wanted {"on" if show_all else "off"}'
            elif before is not None and sig == before:
                problem = f'the tile list is still the list from before the tap ({len(sig)} tiles)'
            elif not sig:
                problem = 'the tile list is empty'
            if problem is None:
                if sig == prev:
                    return frame, r
                problem = 'the tile list was still changing between two captures'
                prev = sig
            else:
                prev = None
            if polls >= LIST_POLLS or self.clock() - start > LIST_MAX:
                raise Stop(f'{what}: after {polls} captures {problem}; no further input')
            self.sleep(LIST_STEP)

    # --- target
    def target_cell(self, frame):
        t = self.plan['target']
        col, row = t['cell']
        rows = sb.detect_grid(frame)
        if row >= len(rows) or not rows[row]['usable'] or col not in rows[row]['cells']:
            raise Stop(f'the target cell {col},{row} is not a usable portrait on this grid ({len(rows)} rows seen)')
        r = rows[row]
        return col, row, r['cells'][col], r['cy']

    def verify_number(self, frame):
        """Card number on the detail page, banner-free; BACK is sent only after it matched."""
        want = str(self.plan['target']['card_number'])
        got = self.number_fn(frame)
        got = re.sub(r'\D', '', str(got or ''))
        if got != want:
            raise Stop(f'the detail page shows card number {got or "unreadable"}, the plan needs {want}; no further input')
        self.number_seen = got
        return got

    def open_target(self, grid):
        col, row, cx, cy = self.target_cell(grid)
        crop = sb.portraits.portrait(grid, col, row, cy)
        self.send(grid, 'cell', cx, cy, f'long-press target cell {col},{row}', 'longpress')
        start = self.clock()
        while True:                                # detail page, without the chat ticker banner
            frame = self.wait_for('detail', 'after the long-press')
            if not sb.has_ticker(frame):
                break
            if self.clock() - start > BANNER_MAX:
                raise Stop('the chat banner does not clear; no BACK sent')
            self.sleep(BANNER_STEP)
        got = self.verify_number(frame)
        self.say(f'detail page verified: card number {got}')
        self.send(frame, 'detail_back', 0, 0, 'BACK from the verified detail page', 'back')
        grid2 = self.wait_for('grid', 'after BACK')
        if sb.chat_room(grid2) is not None:
            raise Stop('BACK opened the chat room; no further input')
        rows = sb.detect_grid(grid2)
        if row >= len(rows) or col not in rows[row]['cells'] or abs(rows[row]['cy'] - cy) > 3 or not sb.crop_matches(grid2, col, rows[row]['cy'], crop):
            raise Stop('the grid is not the same after BACK (the target portrait is not at its cell); no further input')
        cx2, cy2 = rows[row]['cells'][col], rows[row]['cy']
        self.send(grid2, 'cell', cx2, cy2, f'tap target cell {col},{row} (popup)')
        popup = self.wait_for('popup', 'after the tap on the target')
        info = self.popup_fn(popup)
        t = self.plan['target']
        self.check_popup_identity(info, t)
        if t.get('level') is not None and str(info.get('level', '')) != str(t['level']):
            raise Stop(f'the popup shows Lv {info.get("level")!r}, the plan says Lv {t["level"]}; no further input')
        self.say(f'popup of the target: {info.get("ocr_name")!r} Lv {info.get("level")}')
        self.send(popup, 'popup_fusion', *FUSION_POINT, 'tap 強化合成')
        return self.wait_for('growth', 'after 強化合成')

    def check_popup_identity(self, info, t):
        """The card NUMBER (detail page of this run) and the attribute decide, as in the scan tools (work order 81). A popup name that
        differs from the plan name (the OCR reads 染香狐·妲己 for 染香綺狐 ‧ 妲己) is only a note when the number was read and matches;
        it refuses when the number was not read in this run."""
        name = info.get('ocr_name', '')
        if t.get('name') and normalize(name) != normalize(t['name']):
            if self.number_seen != str(t['card_number']):
                raise Stop(f'the popup shows {name!r}, the plan names {t["name"]!r}, and the card number was not read in this run; no further input')
            self.say(f'NOTE: the popup shows {name!r}, the plan names {t["name"]!r}; the card number {self.number_seen} read on the detail page '
                     f'matches the plan: the number decides, the name is only noted')
        shown = info.get('attribute')
        if shown and t.get('attribute') and shown != t['attribute']:
            raise Stop(f'the popup shows attribute {shown!r}, the plan has {t["attribute"]!r}; no further input')

    # --- the 強化合成 screen
    def read(self, frame, what):
        try:
            r = self.read_fn(frame)
        except gr.NotGrowth as exc:
            raise Stop(f'{what}: {exc}') from exc
        return r

    def need_key(self):
        return 'exp_to_max' if self.plan['mode'] == 'level' else 'skill_exp_to_max'

    def check_target(self, r):
        """The screen belongs to the planned target and the planned goal: attribute, level, Exp to max, bonus."""
        t, lst = self.plan['target'], self.plan['list']
        tr = r['target']
        for key, live in (('attribute', tr['attribute']), ('level', tr['level']), ('max_level', tr['max_level']),
                          ('skill_level', tr['skill_level']), ('max_skill_level', tr['max_skill_level'])):
            if t.get(key) is not None and live != t[key]:
                raise Stop(f'target {key}: the screen shows {live!r}, the plan has {t[key]!r}')
        if r[self.need_key()] != self.plan['need']:
            raise Stop(f'{self.need_key()}: the screen shows {r[self.need_key()]!r}, the plan needs {self.plan["need"]:,}')
        if lst.get('bonus_percent') is not None and r['bonus_percent'] != lst['bonus_percent']:
            raise Stop(f'強化經驗加成: the screen shows {r["bonus_percent"]!r}, the plan was made at {lst["bonus_percent"]}')

    def prepare_list(self, frame, r):
        """Tab and 顯示所有 as the plan was made. Every change is WAITED for until the list has changed to the list of it (work order 82); returns the
        frame and read of the settled screen. The game opens 強化合成 on the 技能強化 tab every time."""
        mode, show = self.plan['mode'], self.plan['list']['show_all']
        for _ in range(3):
            if r['tab'] != mode:
                before = list_signature(r)
                self.send(frame, f'tab_{mode}', *TAB_POINTS[mode], f'tab {mode}')
                frame, r = self.wait_list('after the tab tap', tab=mode, before=before)
            elif r['show_all'] != show:
                before = list_signature(r)
                self.send(frame, 'show_all', *SHOW_ALL_POINT, f'顯示所有 {"on" if show else "off"}')
                frame, r = self.wait_list('after the 顯示所有 tap', tab=mode, show_all=show, before=before)
            else:
                break
        if r['tab'] != mode or r['show_all'] != show:
            raise Stop(f'the tab or 顯示所有 is not as planned (tab {r["tab"]}, show_all {r["show_all"]}); no further input')
        return frame, r

    def settle(self, done, what):
        """Capture and read (no input) until done(read); (frame, read, ok). A frame that is not the 強化合成 screen raises Stop."""
        start = self.clock()
        while True:
            frame = self.wait_for('growth', what)
            r = self.read(frame, what)
            self.last_read = r
            if done(r):
                return frame, r, True
            if self.clock() - start > SETTLE_MAX:
                return frame, r, False
            self.sleep(SETTLE_STEP)

    def check_tiles(self, r):
        """Every planned tile: same place, Exp value, attribute and owned count as in the plan, and readable."""
        live = {tuple(m['tile']): m for m in r['materials']}
        for s in self.plan['selection']:
            m = live.get(tuple(s['tile']))
            where = f'tile {s["tile"]} ({s["attribute"]} {s["value"]:,})'
            if m is None:
                raise Stop(f'{where}: no such tile on the screen (missing material or the list is scrolled); nothing selected')
            if m['value'] != s['value']:
                raise Stop(f'{where}: the screen shows Exp {m["value"]:,}; nothing selected')
            if m['attribute'] != s['attribute']:
                raise Stop(f'{where}: the screen shows attribute {m["attribute"]}; nothing selected')
            if m['owned'] is None:
                raise Stop(f'{where}: the owned count is unreadable; nothing selected')
            if m['owned'] != s['owned']:
                raise Stop(f'{where}: owned {m["owned"]}, the plan has {s["owned"]} (the count changed); nothing selected')
            if m['exp_y'] + TILE_DY > TAP_ZONES['tile'][3] or any(inside(tile_point(m['tile'][0], m['exp_y']), box) for box in FORBIDDEN.values()):
                raise Stop(f'{where}: the tile is under the 確定 button or the bottom bar; nothing selected')
        return live

    def expected_exp(self, exp_units):
        """The Exp to the cap that the panel should show after units that give `exp_units` Exp (tile value x the factor of its row)."""
        return max(0, self.base[self.need_key()] - round(exp_units))

    def after_tap_checks(self, before, after, r, tile, expected, strays):
        """Checks on a settled frame after one tap. Raises Stop(undo=True) on a difference."""
        if r['fee'] is None or r['fee'] > self.plan['expect']['max_fee']:
            raise Stop(f'fee {r["fee"]!r} is above the plan ceiling {self.plan["expect"]["max_fee"]}', True)
        warn = bad_texts(r.get('_texts', []))
        if warn:
            raise Stop(f'warning text on the screen: {warn}', True)
        if r[self.need_key()] != expected:
            raise Stop(f'{self.need_key()} after the tap is {r[self.need_key()]!r}, expected {expected:,}', True)
        if strays:
            raise Stop(f'another tile changed (not planned, maybe reserved): {strays}', True)

    def select(self, frame, r):
        """Tap every planned unit, one capture-read-check per tap. Returns the final (frame, read)."""
        self.base = r
        known = self.check_tiles(r)
        if r['fee'] is None or r['fee'] > self.plan['expect']['max_fee']:
            raise Stop(f'fee {r["fee"]!r} before any selection is above the plan ceiling {self.plan["expect"]["max_fee"]}')
        warn = bad_texts(r.get('_texts', []))
        if warn:
            raise Stop(f'warning text on the screen before any selection: {warn}')
        exp_sum = 0.0
        # Work order 82, probe order: a window plan taps its SMALLEST item first, so that the first unit teaches the real factor at the least cost
        rows = sorted(self.plan['selection'], key=lambda row: row['value'] * row['factor']) if self.plan['window'] else self.plan['selection']
        for s in rows:
            col, line = s['tile']
            for k in range(s['count']):
                m = {tuple(x['tile']): x for x in r['materials']}.get((col, line))
                if m is None and k > 0:
                    m = known[(col, line)]     # a selected tile may show a mark over its Exp text: its place is known from the first read
                if m is None or m['value'] != s['value'] or m['attribute'] != s['attribute']:
                    raise Stop(f'tile {s["tile"]}: not readable as {s["attribute"]} {s["value"]:,} before unit {k + 1}', bool(self.stack))
                if k == 0 and m['owned'] != s['owned']:
                    raise Stop(f'tile {s["tile"]}: owned count changed to {m["owned"]}', bool(self.stack))
                if self.pad.tile_taps >= self.pad.max_taps:
                    self.probe_done(frame, r)
                x, y = tile_point(col, m['exp_y'])
                exp_sum += s['value'] * s['factor']
                expected = self.expected_exp(exp_sum)
                self.send(frame, 'tile', x, y, f'select {s["attribute"]} {s["value"]:,} tile {col},{line} unit {k + 1}/{s["count"]}')
                prev = r
                try:
                    seen, frame2, r2 = self.settle_tile(expected)
                except Stop as exc:     # a dialog or another screen after the tap: the tap may have selected something
                    raise Stop(str(exc), False) from exc
                if seen == 'selector':  # game 2026.701: the tap opened the quantity selector (work order 82)
                    self.selector_step(frame2, s, col, line, m, k, exp_sum, rows)
                r = r2
                moved = r[self.need_key()] != prev[self.need_key()]
                strays = []
                for q in r['materials']:
                    if tuple(q['tile']) == (col, line):
                        continue
                    share = tile_changed(frame, frame2, q['tile'][0], q['exp_y'])
                    if share > TILE_OTHER_MAX:
                        strays.append((q['tile'], q['value'], round(share, 4)))
                own = tile_changed(frame, frame2, col, m['exp_y'])
                # Which tile took the unit: another tile that changed took it (the planned tile only when it also shows a mark on
                # its first unit); else the planned tile, when the panel moved or the tile changed.
                if (not strays and (moved or own >= TILE_CHANGED_MIN)) or (strays and k == 0 and own >= TILE_CHANGED_MIN):
                    self.stack.append(dict(col=col, exp_y=m['exp_y'], value=s['value'], stray=False))
                for q in strays:
                    qm = next(z for z in r['materials'] if tuple(z['tile']) == tuple(q[0]))
                    self.stack.append(dict(col=qm['tile'][0], exp_y=qm['exp_y'], value=qm['value'], stray=True))
                if not moved and expected != prev[self.need_key()]:
                    raise Stop(f'the Exp on the panel did not change after the tap (still {r[self.need_key()]:,}); the tap had no visible effect', True)
                self.after_tap_checks(frame, frame2, r, (col, line), expected, strays)
                if k == 0 and own < TILE_CHANGED_MIN:      # later units of a tile may show only a changed number: the panel decides
                    raise Stop(f'the tapped tile {col},{line} did not change on the screen (share {own:.4f}); the selection cannot be seen', True)
                self.say(f'selected {s["attribute"]} {s["value"]:,} tile {col},{line} unit {k + 1}/{s["count"]}: {self.need_key()} {r[self.need_key()]:,}, fee {r["fee"]}, '
                         f'level on the panel {r["target"]["level"]}')
                frame = frame2
        return frame, r

    def settle_tile(self, expected):
        """After a tile tap: capture (no input) until the quantity selector shows (-> 'selector', frame, None) or the growth screen shows the Exp to the
        cap that the plan expects (-> 'growth', frame, read; the old rule: the tap marks the tile and the panel changes). After SETTLE_MAX seconds on the
        growth screen the last read is returned for the old checks to judge; any other screen for SCREEN_MAX seconds is a Stop."""
        start, last, kind = self.clock(), None, None
        while True:
            frame = self.frame()
            kind = classify(frame)
            if kind == 'selector':
                return 'selector', frame, None
            if kind == 'growth':
                r = self.read(frame, 'after the tile tap')
                self.last_read = last = r
                if r[self.need_key()] == expected:
                    return 'growth', frame, r
            waited = self.clock() - start
            if last is not None and waited > SETTLE_MAX:
                return 'growth', frame, last
            if waited > SCREEN_MAX and last is None:
                raise Stop(f'after the tile tap: expected the growth screen or the quantity selector, saw {kind} after {SCREEN_MAX:g} s; no further input')
            self.sleep(SETTLE_STEP)

    def selector_step(self, frame, s, col, line, m, k, exp_sum, rows):
        """One tap on a tile opened the QUANTITY SELECTOR (work order 82, seen live 2026-12-13: CLEAR, -, a green count, +, MAX over the tile; the panel
        under it shows + Exp, 累計經驗值, 所需金幣). Read the count and the panel, check them against the plan, report, and STOP: how to close the
        selector with the selection kept was never observed (points.json selector_close), so nothing is tapped on it and no second tile is tapped.
        Always raises: ProbeDone (exit 7), Hold (exit 6: the level is outside the window, Lv. MAX included) or Stop (exit 5)."""
        self.save(frame, 'final.png')
        try:
            sel = self.selector_fn(frame, (col, m['exp_y']))
        except gs.NotSelector as exc:
            raise Stop(f'after the tile tap: {exc}') from exc
        units = k + 1
        t, w = self.plan['target'], self.plan['window']
        what = f'{s["attribute"]} {s["value"]:,} tile {col},{line}'
        count, gain, fee, level = sel['count'], sel['gain'], sel['fee'], sel['level']
        shown_level = 'not readable' if level is None else str(level)
        shown_gain = 'not readable' if gain is None else f'{gain:,}'
        self.say(f'SELECTOR on tile {col},{line} (centre {sel["tile_centre"][0]},{sel["tile_centre"][1]}): count {count}; panel: Lv. {shown_level}, + {shown_gain} Exp, '
                 f'累計經驗值 {"not readable" if sel["cumulative_exp"] is None else format(sel["cumulative_exp"], ",")}, 所需金幣 {fee}, 強化經驗加成 {sel["bonus_percent"]}; '
                 f'planned {exp_sum:,.0f} Exp for {units} unit(s) of {what}')
        hard, soft = [], []              # hard: the level is outside the window (exit 6); soft: the plan or the screen differs (exit 5)
        if count is None:
            soft.append('the count of the selector is not readable')
        elif count != units:
            soft.append(f'the selector shows count {count}, the plan has {units} unit(s) on this tile')
        measured = None
        if gain is None:
            soft.append('the "+ Exp" of the panel is not readable')
        else:
            measured = (gain - (exp_sum - s['value'] * s['factor'] * units)) / (s['value'] * units)
            if abs(gain - exp_sum) > PROBE_TOLERANCE * exp_sum:
                flag = f'--factor {measured:.4g}' if s['attribute'] == t.get('attribute') else f'--factor-for {s["attribute"]}={measured:.4g}'
                soft.append(f'FACTOR MISMATCH: the panel shows + {gain:,} Exp, the plan expects {exp_sum:,.0f} ({gain / exp_sum - 1:+.1%}, more than {PROBE_TOLERANCE:.0%}); '
                            f'MEASURED FACTOR {measured:.6g} for {s["attribute"]} {s["value"]:,} (the plan used {s["factor"]:g}). Plan again with {flag}; '
                            'do NOT continue on this plan')
        if fee is None:
            soft.append('所需金幣 is not readable on the panel')
        elif fee > self.plan['expect']['max_fee']:
            soft.append(f'fee {fee} on the panel is above the plan ceiling --max-fee {self.plan["expect"]["max_fee"]}')
        warn = bad_texts(sel.get('_texts', []))
        if warn:
            soft.append(f'warning text on the screen: {warn}')
        last_unit = units == s['count'] and s is rows[-1]
        if w:
            cap = self.base['target']['max_level']
            if level == 'MAX':
                if cap is None or w['level_max'] < cap:
                    hard.append(f'the panel shows Lv. MAX (the level cap{"" if cap is None else f" {cap}"}) with {units} unit(s) of {what}, outside the window '
                                f'Lv {w["level_min"]}..{w["level_max"]} (the window ends below the cap)')
            elif isinstance(level, int):
                if level > w['level_max']:
                    hard.append(f'the panel shows Lv {level}, above the window Lv {w["level_min"]}..{w["level_max"]}; more units only raise it')
                elif last_unit and level < w['level_min']:
                    hard.append(f'the game shows Lv {level} after the last unit, below the window Lv {w["level_min"]}..{w["level_max"]}')
            elif last_unit:
                hard.append('the level after the last unit cannot be read on the panel')
        self.stack.append(dict(col=col, exp_y=m['exp_y'], value=s['value'], stray=False))
        if soft or hard:
            if hard:
                raise Hold(f'{"; ".join(hard + soft)}. The selector is OPEN and NOTHING was tapped on it. Selected: {self.units_text_taken()}. final.png shows the screen. '
                           f'The 確定 button was NOT pressed. {USER_ONLY}')
            raise Stop('; '.join(soft))
        if w and last_unit:
            self.say(f'PREVIEW OK: the game shows Lv {shown_level}, inside the window Lv {w["level_min"]}..{w["level_max"]}')
        rest = sum(r_['count'] for r_ in rows) - units
        more = (f'{rest} more unit(s) of the plan are NOT selected: ' if rest else 'This was the last unit of the plan, but ') +             'the way to close the selector and keep the selection was never observed (points.json selector_close), so the tool taps nothing on it and no second tile'
        cumulative = 'not readable' if sel['cumulative_exp'] is None else f'{sel["cumulative_exp"]:,}'
        raise ProbeDone(f'PROBE DONE: one tap on {what} opened the quantity selector with count {count}; the panel shows + {gain:,} Exp (planned {exp_sum:,.0f}: '
                        f'measured factor {measured:.6g}, inside {PROBE_TOLERANCE:.0%}), Lv. {shown_level}, 累計經驗值 {cumulative}, 所需金幣 {fee} (ceiling '
                        f'{self.plan["expect"]["max_fee"]}). The selector is OPEN. {more}. NOT done: + - CLEAR MAX (never tapped). final.png shows the selector. {USER_ONLY}')

    def probe_done(self, frame, r):
        """--max-taps reached: save what the screen shows and stop. Nothing is undone: what a second tap does is not known."""
        self.save(frame, 'final.png')
        t = r['target']
        raise ProbeDone(f'PROBE DONE after {self.pad.tile_taps} tap(s) (--max-taps {self.pad.max_taps}): {self.units_text_taken()} selected; the panel shows '
                        f'{self.need_key()} {r[self.need_key()]:,} (start {self.base[self.need_key()]:,}), fee {r["fee"]}, level {t["level"]}/{t["max_level"]}, '
                        f'強化經驗加成 {r["bonus_percent"]}; final.png shows the tile mark. NOT learned: what a second tap on the same tile does, '
                        f'and whether a tap can be undone. Nothing was undone. {USER_ONLY}')

    def units_text_taken(self):
        return ', '.join(f'{u["value"]:,} (col {u["col"]})' for u in self.stack) or 'no unit'

    def unselect_all(self):
        """Tap the selected tiles again, last first, and check each step on the panel. True when the panel is back at the start."""
        frame = self.wait_for('growth', 'before the undo', max_s=SCREEN_MAX)
        r = self.read(frame, 'before the undo')
        while self.stack:
            u = self.stack[-1]
            x, y = tile_point(u['col'], u['exp_y'])
            self.send(frame, 'tile', x, y, f'undo: tap tile {u["col"]},{u["exp_y"]} again' + (' (stray)' if u['stray'] else ''), undo=True)
            prev = r
            frame, r, ok = self.settle(lambda q: q[self.need_key()] > prev[self.need_key()], 'after the undo tap')
            if not ok:
                raise Stop(f'the undo tap changed nothing on the panel (still {r[self.need_key()]:,})')
            self.stack.pop()
        return r[self.need_key()] == self.base[self.need_key()] and r['fee'] == self.base['fee']

    # --- modes
    def check_version(self):
        """The installed game (adb dumpsys, read only) must be the version of the points table: a new game version can move buttons that
        the pixel anchors do not see (顯示所有 moved in 2026.701 while the anchors still matched)."""
        got = self.version_fn()
        if got != POINTS.version:
            raise Stop(f'the installed game is {got!r}, the points table is for {POINTS.version}: no input sent. Run layout.py status --serial SERIAL '
                       'and tour the route again (growth/points.json)')
        self.say(f'game version {got} = points table {POINTS.version}')

    def go(self):
        self.check_version()
        frame = self.frame()
        kind = classify(frame)
        if self.dry:
            return self.dry_run(frame, kind)
        if kind != 'grid':
            raise Stop(f'start on the ordinary backpack grid (normal mode); this is the {kind} screen; no input sent')
        frame = self.open_target(frame)
        frame, r = self.wait_list('after opening the 強化合成 screen')       # settled: the list is the same on two reads
        self.check_target(r)
        frame, r = self.prepare_list(frame, r)
        self.check_target(r)
        frame, r = self.select(frame, r)
        self.finish(frame, r)

    def finish(self, frame, r):
        exp = self.expected_exp(self.plan['exp_total'])
        if r[self.need_key()] != exp:
            raise Stop(f'final {self.need_key()} {r[self.need_key()]!r}, expected {exp:,}', True)
        want = self.plan['expect'].get('level_after')
        if want is not None and r['target']['level'] is not None and r['target']['level'] != want:
            raise Stop(f'level on the panel {r["target"]["level"]}, the plan expects {want}', True)
        self.save(frame, 'final.png')
        if self.plan['window']:
            self.window_preview(r)
        t = self.plan['target']
        self.say(f'READY: card {t["card_number"]}, {self.plan["units"]} units in {len(self.plan["selection"])} kinds selected, '
                 f'{self.need_key()} {self.base[self.need_key()]:,} -> {r[self.need_key()]:,} (plan Exp {round(self.plan["exp_total"]):,}, tile values {self.plan["total"]:,}), '
                 f'fee {r["fee"]} (ceiling {self.plan["expect"]["max_fee"]}), level on the panel {r["target"]["level"]}/{r["target"]["max_level"]}')
        self.say('STOP: the 確定 button was NOT pressed. Read final.png; the user presses 確定 himself.')

    def units_text(self):
        rows = '; '.join(f'{s["count"]} x {s["attribute"]} {s["value"]:,} (tile {s["tile"][0]},{s["tile"][1]})' for s in self.plan['selection'])
        return f'{self.plan["units"]} units: {rows}'

    def window_preview(self, r):
        """Window plan (work order 81): the level comes from the GAME. Read the preview of the 強化詳情 panel after the last unit and
        accept only a level inside the window. Anything else raises Hold: nothing is deselected, the selection stays on the screen."""
        w, t = self.plan['window'], r['target']
        level, cap, left, fee, bonus = t['level'], t['max_level'], r[self.need_key()], r['fee'], r['bonus_percent']
        shown_bonus = f'+{bonus}%' if bonus is not None else 'not shown'
        shown_left = f'{left:,}' if left is not None else 'unreadable'
        self.say(f'PREVIEW: level after fusion {level}/{cap}, 距離升級至最大 {shown_left} Exp (start {self.base[self.need_key()]:,}), '
                 f'所需金幣 {fee}, 強化經驗加成 {shown_bonus} (at the start {self.base["bonus_percent"]}); '
                 f'window Lv {w["level_min"]}..{w["level_max"]} (target {w["target_level"]})')
        base_level = self.base['target']['level']
        base_cap = self.base['target']['max_level']
        problem = None
        if r.get('level_shown') == 'MAX' and level is None and (base_cap is None or w['level_max'] < base_cap):
            problem = (f'the panel shows Lv. MAX (the level cap {base_cap}), outside the window Lv {w["level_min"]}..{w["level_max"]} '
                       '(the window ends below the cap: the selection is too large)')
        elif level is None or cap is None or left is None or fee is None:
            problem = 'the preview cannot be read (level, Exp or coin cost missing)'
        elif cap != self.base['target']['max_level']:
            problem = f'the preview shows the level cap {cap}, the screen had {self.base["target"]["max_level"]}'
        elif not w['level_min'] <= level <= w['level_max']:
            problem = f'the game shows Lv {level} after fusion, outside the window Lv {w["level_min"]}..{w["level_max"]}'
            if level == base_level:
                problem += f' (the panel still shows the start level {base_level}: it may not show the level after fusion at all)'
        if problem:
            raise Hold(f'{problem}. NOTHING was deselected. Selected: {self.units_text()}. final.png shows the screen. '
                       f'The 確定 button was NOT pressed. {USER_ONLY}')
        self.say(f'PREVIEW OK: the game shows Lv {level}, inside the window Lv {w["level_min"]}..{w["level_max"]}')

    def dry_run(self, frame, kind):
        t = self.plan['target']
        self.say(f'DRY: screen is {kind}; no input will be sent')
        if kind == 'grid':
            col, row, cx, cy = self.target_cell(frame)
            self.say(f'DRY: target cell {col},{row} at {cx},{cy}; live: long-press, read the card number (must be {t["card_number"]}), BACK, tap, 強化合成, then the list; '
                     f'the number cannot be read without a long-press')
        elif kind == 'detail':
            got = self.verify_number(frame)
            self.say(f'DRY: detail page shows card number {got}: matches the plan')
        elif kind == 'popup':
            info = self.popup_fn(frame)
            self.say(f'DRY: popup of {info.get("ocr_name")!r} Lv {info.get("level")}; the card number is not on the popup')
            if t.get('name') and normalize(info.get('ocr_name', '')) != normalize(t['name']):
                raise Stop(f'DRY: the popup shows {info.get("ocr_name")!r}, the plan names {t["name"]!r}')
        elif kind == 'selector':
            sel = self.selector_fn(frame, None)
            shown = 'not readable' if sel['level'] is None else str(sel['level'])
            self.say(f'DRY: the quantity selector is open on the tile centred {sel["tile_centre"][0]},{sel["tile_centre"][1]}: count {sel["count"]}; panel Lv. {shown}, '
                     f'+ {sel["gain"]} Exp, 累計經驗值 {sel["cumulative_exp"]}, 所需金幣 {sel["fee"]} (ceiling {self.plan["expect"]["max_fee"]}); live, the tool stops on this screen')
        elif kind == 'growth':
            r = self.read(frame, 'the 強化合成 screen')
            self.check_target(r)
            if r['tab'] == self.plan['mode'] and r['show_all'] == self.plan['list']['show_all']:
                self.check_tiles(r)
                warn = bad_texts(r.get('_texts', []))
                if warn:
                    raise Stop(f'DRY: warning text on the screen: {warn}')
                if self.plan['window']:
                    w = self.plan['window']
                    self.say(f'DRY: window plan Lv {w["level_min"]}..{w["level_max"]} (target {w["target_level"]}): live, the level is read from the game preview after the last unit')
                self.say(f'DRY: the screen matches the plan: {len(self.plan["selection"])} tiles, {self.plan["units"]} taps; '
                         f'{self.need_key()} {r[self.need_key()]:,} would become {max(0, r[self.need_key()] - round(self.plan["exp_total"])):,}')
            else:
                self.say(f'DRY: tab {r["tab"]} / 顯示所有 {r["show_all"]} differ from the plan ({self.plan["mode"]} / {self.plan["list"]["show_all"]}); '
                         'live: the tool switches them, then reads the tiles')
        else:
            raise Stop(f'DRY: this screen is not recognised ({kind}); a dialog or another screen is open')
        self.say('DRY: done, nothing sent')


def run(plan, run_dir, dev, *, dry=False, max_taps=MAX_TAPS_DEFAULT, reader=None, plan_sha=None, **kw):
    """Returns (exit code, Growth). The exit codes are in the module docstring."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    if any(run_dir.iterdir()):
        raise PlanError(f'{run_dir} is not empty: use a new run folder')
    g = Growth(dev, plan, run_dir, reader, dry=dry, max_taps=max_taps, **kw)
    if g.tap_rule not in (None,) + TAP_RULES:
        raise PlanError(f'--tap-rule must be one of {TAP_RULES}')
    multi = [s for s in plan['selection'] if s['count'] > 1]
    if max_taps > 1 and multi and g.tap_rule != 'add':
        raise PlanError(f'tile {multi[0]["tile"]} needs {multi[0]["count"]} units: a second tap on a selected tile is needed, and what it does is not known '
                        '(it may remove the unit). Use a plan with one unit per tile, or --tap-rule add once someone has SEEN a second tap add a unit')
    if plan['unproven'] and max_taps > 1:
        raise PlanError('the plan has rows with an UNPROVEN Exp factor (' + ', '.join(f'{s["attribute"]} {s["value"]:,}' for s in plan['unproven'])
                        + '): it runs as the one-unit probe first (the panel must show the Exp before any further unit); plan again with --factor-for ATTR=F after it')
    try:
        if plan_sha:
            g.say(f'plan file sha256 {plan_sha} (compare it with the file you approved)')
        for s in plan['unproven']:
            g.say(f'UNPROVEN: the Exp factor of {s["attribute"]} {s["value"]:,} is a guess ({s["factor"]:g}); the first unit must show it on the panel')
        if not dry:
            dev.start_checks()
        g.go()
        return 0, g
    except Hold as exc:      # window plan, the game's preview level is not accepted: the selection stays as it is
        g.say(f'HOLD: {exc}')
        return 6, g
    except ProbeDone as exc:
        g.say(str(exc))
        return 7, g
    except (Stop, sb.ScanStop) as exc:
        g.say(f'STOPPED: {exc}')
        if g.pad.tile_taps == 0:
            g.say('no material was tapped: nothing is selected')
            return 3, g
        if getattr(exc, 'undo', False):
            if not g.stack:
                last, base = g.last_read, g.base
                if last is not None and base is not None and last[g.need_key()] == base[g.need_key()] and last['fee'] == base['fee']:
                    g.say('the last tap showed no selection and the panel shows the start values: nothing is selected')
                    return 4, g
                g.say('the panel does not show the start values after a tile tap')
                g.say(f'SELECTION MAY BE LEFT ON THE SCREEN. {USER_ONLY}')
                return 5, g
            if g.tap_rule != 'toggle':
                g.say('NO UNDO: what a second tap on a selected tile does is not known (it may add a unit), so the tool never taps a tile again '
                      '(--tap-rule toggle is for an operator who has seen a second tap remove the unit)')
            else:
                try:
                    if g.unselect_all():
                        g.say('UNDONE: every selected unit was tapped again; the panel is back at the start values; nothing is selected')
                        return 4, g
                    g.say('UNDO INCOMPLETE: the panel does not show the start values')
                except (Exception, KeyboardInterrupt) as exc2:
                    g.say(f'UNDO FAILED: {type(exc2).__name__}: {exc2}')
        g.say(f'SELECTION MAY BE LEFT ON THE SCREEN ({len(g.stack)} units known). {USER_ONLY}')
        return 5, g
    except (Exception, KeyboardInterrupt) as exc:     # any other error after the first input: never exit 2 ("nothing sent"), never a bare traceback
        g.say(f'ERROR {type(exc).__name__}: {exc}')
        if g.pad.tile_taps == 0:
            g.say('no material was tapped: nothing is selected')
            return 3, g
        g.say(f'SELECTION MAY BE LEFT ON THE SCREEN ({len(g.stack)} units known, maybe more). {USER_ONLY}')
        return 5, g
    finally:
        g.close_log()


def main(argv=None):
    sb.utf8_console()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('plan', type=Path, nargs='?', help='approved plan file (APPROVED.json)')
    p.add_argument('run', type=Path, nargs='?', help='new run folder (frames, actions.log)')
    p.add_argument('--dry', action='store_true', help='read only: capture and read, send no input')
    p.add_argument('--check-plan', type=Path, metavar='APPROVED.json', help='validate a plan file and print its taps; no phone')
    p.add_argument('--where', type=Path, metavar='INVENTORY.csv', help='with --card-number: where the card sits in the backpack of that scan (no phone)')
    p.add_argument('--wrap', nargs=2, type=Path, metavar=('READ.json', 'PLAN.json'), help='make the approved plan file from a read and a plan')
    p.add_argument('--target-number', '--card-number', dest='target_number', type=int, help='card number (wrap, where)')
    p.add_argument('--cell', help='COL,ROW of the target portrait on the grid on screen')
    p.add_argument('--max-fee', type=int, default=0, help='fee ceiling in coins (default 0)')
    p.add_argument('--approved-by', help='who approved the exact cards and operation, with the date')
    p.add_argument('--name', help='card name to cross-check on the popup')
    p.add_argument('--out', type=Path)
    p.add_argument('--max-taps', type=int, help='most material taps; default 1 (the probe: ONE tile, ONE tap, read, stop, exit 7, nothing undone)')
    p.add_argument('--proven', action='store_true', help=f'allow the full plan (up to {MAX_TAPS_DEFAULT} taps) once a probe run has shown what ONE tap does (mark, Exp, level)')
    p.add_argument('--tap-rule', choices=TAP_RULES, help='what a SECOND tap on a selected tile does, only when someone has SEEN it: add (adds a unit: counts above 1 allowed, '
                   'no undo) or toggle (removes the unit: counts must be 1, a stop undoes by tapping again). Not given = unknown: one tap per tile, never a tap again')
    p.add_argument('--allow-wifi', action='store_true')
    p.add_argument('--wifi-capture-limit', type=float, default=sb.WIFI_CAPTURE_LIMIT)
    a = p.parse_args(argv)
    try:
        if a.wrap:
            if not (a.target_number and a.cell and a.approved_by and a.out):
                p.error('--wrap needs --target-number, --cell, --approved-by and --out')
            col, row = (int(v) for v in a.cell.split(','))
            data = wrap(json.loads(a.wrap[0].read_text(encoding='utf-8')), json.loads(a.wrap[1].read_text(encoding='utf-8')),
                        a.target_number, [col, row], a.max_fee, a.approved_by, a.name)
            with a.out.open('x', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            print(f'wrote {a.out}; sha256 {hashlib.sha256(a.out.read_bytes()).hexdigest()} (the user compares this with what he approved)')
            return 0
        if a.where:
            if not a.target_number:
                p.error('--where needs --card-number')
            hits = where(a.where, a.target_number)
            if not hits:
                print(f'card {a.target_number} is not in {a.where} (a dated snapshot): scan the backpack again or ask the user', file=sys.stderr)
                return 3
            for slot, col, line, swipes, visible in hits:
                print(f'card {a.target_number}: slot {slot}, column {col}, absolute row {line}: swipe to the top, then {swipes} scroll swipe(s) '
                      f'(grid_scroll); then target.cell = [{col}, {visible}] (visible row {visible}, 0 = the top row on screen)')
            if len(hits) > 1:
                print(f'{len(hits)} copies: use the copy the user approved; the tool checks only the number')
            print('this place is from a dated snapshot: growth.py verifies the number on the detail page and stops on another card')
            return 0
        if a.check_plan:
            plan = load_plan(json.loads(a.check_plan.read_text(encoding='utf-8')))
            if plan['window']:
                w = plan['window']
                print(f'window plan: Lv {w["level_min"]}..{w["level_max"]} (target {w["target_level"]}); the preview of the game must show a level inside it')
            print(f'plan ok: card {plan["target"]["card_number"]} cell {plan["target"]["cell"]}, mode {plan["mode"]}, need {plan["need"]:,}, '
                  f'{plan["units"]} taps in {len(plan["selection"])} kinds, tile values {plan["total"]:,}, Exp expected {round(plan["exp_total"]):,}, max fee {plan["expect"]["max_fee"]}')
            for s in plan['selection']:
                mark = '  UNPROVEN factor' if s['proven'] is False else ('' if s['proven'] else '  (factor not marked proven)')
                print(f'  {s["count"]} x {s["attribute"]} {s["value"]:,} tile {s["tile"]} (owned {s["owned"]}) x {s["factor"]:g} = {round(s["value"] * s["factor"]):,} Exp each{mark}')
            if plan['unproven']:
                print('UNPROVEN: the plan runs only as the one-unit probe; the panel must show the Exp before anything else')
            return 0
        if not (a.plan and a.run):
            p.error('give APPROVED.json and RUN (or --check-plan / --wrap)')
        plan = load_plan(json.loads(a.plan.read_text(encoding='utf-8')))
        dev = sb.Device(allow_wifi=a.allow_wifi, capture_limit=a.wifi_capture_limit)
        taps = a.max_taps if a.max_taps is not None else (MAX_TAPS_DEFAULT if a.proven else 1)
        code, _ = run(plan, a.run, dev, dry=a.dry, max_taps=taps, plan_sha=hashlib.sha256(a.plan.read_bytes()).hexdigest(), tap_rule=a.tap_rule)
        return code
    except (PlanError, OSError, ValueError, KeyError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    except sb.ScanStop as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 3


if __name__ == '__main__':
    sys.exit(main())
