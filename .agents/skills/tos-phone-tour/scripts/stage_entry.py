"""Enter a stage: one checked sequence from the stage row to the 確定 tap (work order 95, issue #63). Replaces the hand-made entry script of the stone run.

  stage_entry.py --out NEWDIR --stage NAME --stamina N --fee N --team ID --helper NAME[,NAME...] --members-by-eye (--plan PLAN | --no-sheet) [--level L] [--replay] [--dry] [--confirm]
                 [--serial S] [--prefer official,friend,guild] [--require-official] [--select-team X,Y] [--reading FILE] [--team-incomplete-ok] [--list-from-portrait]

START: the stage list (選擇關卡) with the row of the stage in view. One attempt = one new, EMPTY --out folder (no state of an earlier attempt is ever read; there is no resume). END: without --confirm on
戰鬥準備 with every check passed, last look included (`READY: all checks passed`, no 確定 tap); with --confirm the 確定 tap and the first wave of the battle. Every stop is ONE line
`STOP step N name: ...` with the screen, the frame and what was expected, a non-zero exit and no more input.

THE STEPS (in this order; the first thing that is not as expected stops the entry)
  0 plan    before any input: --members-by-eye is given (the tool never reads members 2 to 5), the team profile of --team loads, --plan loads, its `team_profile` is --team, its path names --stage (and --level),
            its cost is --stamina and --fee, and its play sheet is complete (`stage_plan.py check PLAN --entry` without the stage reading). --no-sheet (degraded mode) skips the plan and says NO SHEET.
  1 row     the stage name read by OCR reads as --stage (dropped glyphs are tolerated, also the last one except an element glyph; a substituted glyph reads only as a LISTED pair of ocr-confusions.json; two rows that read
            are ambiguous unless one is an exact read; no glyph is ever added), it reads as a name of the plan's path, the
            status is NEW (a CLEAR row needs --replay), the stamina of the row equals --stamina, the coin fee equals --fee (0: the row shows 戰鬥：N and --list-from-portrait says how the list was opened, see HIDDEN_FEE), the header coins and stamina are enough, nothing else is on
            the row (a lock or a note stops it; with --level L a text of the row equals L). --dry stops here: it reads the screen, sends NO input.
  2 tap     tap the row (600, row y). The next screen must be 戰鬥準備. A dialog (背包上限已滿, 體力不足 with refill offers, a network error, a purchase), the helper list or anything
            else stops at once: the dialog text is in the line, no tap follows (the incident of 2026-12-17: the old script tapped on over 背包上限已滿).
  3 team    on 戰鬥準備 (tab 隊伍資訊) `team_profile.compare_prep`: the team label (OCR), the leader skill name (OCR) and, where the profile lists leader cards, the leader portrait (picture match against the
            card gallery) must be those of the profile of --team (1-29 lists none: no picture test). The members 2 to 5 are NOT read: you look at them (--members-by-eye). A mismatch stops (the
            incident of 2026-12-17: the old script entered with the slot that the user had left). The team is NEVER switched unless --select-team X,Y (the point of the team icon in the strip row,
            read by eye) is given and the LABEL is wrong; the label is checked again after it.
  4 helper  tap the helper slot, read the list, find a row whose name is one of --helper (the official helper's name is its row text, a player's card by the portrait), best name first, then --prefer
            (default official, friend, guild), then the top-most; with --require-official only an official row and an official dialog (no UID) are acceptable. The FIRST page that has a listed helper
            decides; scroll at most 10 pages, each scroll must keep a row of the page before (else rows may be skipped: stop), the end is a list that did not move. Open the row: the DIALOG NAME decides
            (it must read one of --helper); 選擇; the slot of 戰鬥準備 must show the face of the dialog (picture match, 0.95 recorded, 0.66 at most for other slots). No listed helper stops with the names
            that are offered. The helper filter of the list is never touched. Give the full dialog name (公主 ‧ 夜刀神十香): a shorter text does not match it.
  5 info    the walk of stage_info.py (no --resume) on this same phone, read-only; its result is in DIR/stage-info/. A BLOCKING flag (exit 6) or any `needs_look` entry stops the entry: look at the crops
            (NEEDS-LOOK.md), correct a COPY of STAGE-INFO.json (needs_look and blocking empty; a cut wave: read it by hand, `stage_info.py --clear-block WAVE`), go back to the stage list by hand and start
            again in a NEW folder with --reading FILE (the walk is skipped; the file must be for this --stage).
  6 sheet   `stage_plan.py check PLAN --entry --stage-info STAGE-INFO.json` must say ENTRY OK.
  7 enter   the last look (OCR: team label, stage name flag, coins unchanged, helper face, no warning). READY ends here. With --confirm: two NEW equal captures that are 戰鬥準備 and have the same pixels as the
            last look, at most 1.2 s old at the moment of the input (work order 92): the 確定 tap, then two captures: the battle screen (the first wave) must come up. A dialog or anything else stops. The
            確定 tap is in ONE place of the code (`Entry.press_confirm`).
  8 log     DIR/entry.log (FLAGS, the lines, the SUMMARY: stage, level, team, helper and its mark, stamina and coins before, the cost, the sheet, the inputs), DIR/taps.log (every input of the entry: the SEND
            line before it, as in stage_info.py; the inputs of the walk are in DIR/stage-info/taps.log), DIR/frames/ (the frames of the decisions), DIR/entry.json (the state at the end, never read back).

HAND INPUTS: the tool has no way back (a key event or BACK can leave a paid state). After READY and after a stop in steps 5 to 7 the phone stays on 戰鬥準備; the ONE hand input that an attempt
still needs is the round back arrow left of the title 戰鬥準備 (about 108,293): capture before, one tap, capture after (the stage list with the same row). The tool prints that line itself (`HAND INPUT`).
Never tap 確定 by hand and never use enter.sh. Then start again in a NEW folder.

SAFETY: READ-ONLY until step 7 except the taps that open screens (the row, the helper slot, the helper row, 選擇). Every input goes through `Pilot` of stage_info.py (work order 92): a fresh stable capture
(two equal captures) on a known screen, the point inside the allowed box of that kind of input on that screen (`EntryGuard`), the target found again in that frame, the SEND line before the input. No
refill, no purchase, no stone, no team switch without the flag, no key event (BACK), no swipe except in the helper list. The serial is pinned (--serial or TOS_SERIAL).

EXIT: 0 READY or entered, 2 usage, 3 a check failed (screen, row, team, helper, dialog), 4 a screen that is never still or a limit, 5 phone not ready or adb failed, 6 the stage reading is blocked or
needs a look, 7 the play sheet is refused. REPLAY-PROVEN ONLY: not run on a phone before the first supervised live run (see REPORT, WO95).
"""
import argparse
import contextlib
import difflib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import time

import cv2
import numpy as np

import helper
import helptext
import screen as screen_reader
import stage_info as SI
import stage_plan
import stage_reader as R
import team_profile
from ocr import normalize

EXIT_OK, EXIT_USAGE, EXIT_STOP, EXIT_LIMIT, EXIT_NOT_READY, EXIT_READING, EXIT_SHEET = 0, 2, 3, 4, 5, 6, 7

HELPER_SLOT_TAP = (965, 560)          # the helper slot of 戰鬥準備 (the stone run: tap 965,560, then the list opens)
CONFIRM_TAP = (884, 2234)             # the 確定 button of 戰鬥準備
ROW_TAP_X = 600
TAB_TEAM_TAP = (280, 940)             # the tab 隊伍資訊
STILL_REGION = (60, 330, 1020, 1900)  # two captures are equal when this part of the screen is the same (not the HUD and its orb, not the BATTLE orb)
FACE_MIN = 0.85                       # the face of the helper dialog against the helper slot: 0.95 recorded (5 of 5), other slots 0.66 at most
MAX_SCROLLS = 10
BATTLE_HP = re.compile(r'\d{4,}\s*/\s*\d{4,}')
STA = re.compile(r'[體体]力\s*[:：]\s*(\d+)')
FEE = re.compile(r'所需.{0,2}金.{0,2}\s*[:：]\s*([\d,]+)')
BATTLES = re.compile(r'[戰战]?[鬥鬪斗門门]\s*[:：]\s*(\d{1,2})')   # 戰鬥：N, the number of battles (the OCR reads 門：5): it stands where the coin fee stands
HELPER_FACE_FILE = 'helper-face.png'
NETWORK = re.compile(r'[連连]接中|重新登入')   # issue #178: the dialog 與伺服器連接中斷 #3 with the one key 重新登入
NETWORK_WHY = ('network error. Recorded three times, each time directly after 確定 in the arena (2026-12-08 and 2026-12-15); 重新登入 went back to the city, the battle had not begun and no ticket was spent. '
               '重新登入 is the tap of the user; look at the stamina and the coins after it. Dialog: ')
HAND_BACK = ('HAND INPUT (the tool never sends it): to start again from the stage list, tap the round back arrow left of the title 戰鬥準備 ONCE (about 108,293), with a capture before (戰鬥準備 of the stage, '
             'no dialog) and a capture after (the stage list with the same row). A stage with a coin fee: this list shows 戰鬥：N in the place of the fee now, so tap its back arrow ONCE too and open the list again with its '
             'portrait. Never tap 確定 by hand, never use enter.sh, never tap in the lower third of 戰鬥準備. Then start again in a NEW folder.')
# Issue #178, from the 671 recorded stage lists (1,315 rows): the list of a fee stage shows its fee ONLY when it was opened with its portrait (遺跡特許). After the back arrow of 戰鬥準備, or 前往 of a task, the same rows show
# 戰鬥：N there (14 stages have both; the line did not change on any list that stayed open for 4 to 29 s). The game takes the fee all the same: 250,000 coins on 2026-12-13. So 戰鬥：N alone does not say that a stage is free.
HIDDEN_FEE = ('the row shows 戰鬥：{} in the place of a coin fee. A list that was opened with the back arrow of 戰鬥準備 or with 前往 of a task hides the fee, and the game takes it all the same. Go to the screen before the list '
              '(its back arrow), open the list with its portrait and look again')


def ROW_DROPS(stage):
    return max(2, len(normalize(stage)) // 3)


class Stop(SI.StopWalk):
    """The entry ends here: `code` is the exit code, `line` the one line."""


# ---------------------------------------------------------------------------------------------------------------- the guard
class EntryGuard:
    """Which input is allowed on which screen. Pure: the screen name and the point in, an error text or None out. Same shape as `stage_info.Guard` (the Pilot calls `guard.tap` and `guard.swipe`)."""
    BOX = {
        'stage_list': {'row': (300, 380, 900, 1780)},
        'prep_team': {'helper_slot': helper.HELPER_SLOT, 'confirm': (760, 2190, 1030, 2280), 'team_icon': (20, 820, 700, 890)},
        'prep_info': {'helper_slot': helper.HELPER_SLOT, 'confirm': (760, 2190, 1030, 2280), 'tab_team': (80, 915, 480, 965)},
        'helper_list': {'helper_row': (300, 200, 800, 2100)},
        'helper_dialog': {'select': (560, 1100, 800, 1800)},
    }
    SWIPE_BOX = {'helper_list': (60, 300, 1020, 2100)}
    MIN_SWIPE = 40

    @classmethod
    def tap(cls, screen, kind, x, y):
        boxes = cls.BOX.get(screen)
        if boxes is None:
            return f'screen is {screen}: no tap'
        if kind in boxes and SI._inside(x, y, boxes[kind]):
            return None
        return f'tap {kind} at {x},{y} is not allowed on {screen}'

    @classmethod
    def swipe(cls, screen, x1, y1, x2, y2):
        box = cls.SWIPE_BOX.get(screen)
        if box and all(SI._inside(x, y, box) for x, y in ((x1, y1), (x2, y2))) and abs(x1 - x2) + abs(y1 - y2) >= cls.MIN_SWIPE:
            return None
        return f'swipe {x1},{y1}->{x2},{y2} is not allowed on {screen}'


# ---------------------------------------------------------------------------------------------------------------- reading
class Eyes(helper.Reader):
    """The OCR of a frame, once per picture (a frame is read by the classifier, then by the step). Tests give a frame its boxes as `frame.meta` (no model, no real text of the game account)."""

    def __init__(self, gallery, engine=None):
        super().__init__(gallery)
        self._engine_override = engine
        self._memo = {}

    def ocr(self, frame, x=0, y=0):
        meta = getattr(frame, 'meta', None)
        if meta is not None and (x, y) == (0, 0):
            return [tuple(b) for b in meta]
        full = (x, y) == (0, 0) and frame.shape[:2] == (R.SIZE[1], R.SIZE[0])
        key = None
        if full:
            key = hashlib.md5(frame.tobytes()).hexdigest()
            if key in self._memo:
                return self._memo[key]
        if self._engine_override is not None:
            boxes = screen_reader.rows(self._engine_override, frame, x, y)
        else:
            boxes = super().ocr(frame, x, y)
        if key is not None:
            self._memo = {key: boxes}   # one picture at a time: the last one
        return boxes


def dialog_text(boxes):
    """The words of a dialog for the stop line (the lines in the middle of the screen, top to bottom)."""
    lines = [t.strip() for t, s, x, y in sorted(boxes, key=lambda b: (b[3], b[2])) if 450 <= y <= 1800 and t.strip()]
    return ' / '.join(lines[:7])


def classify_boxes(boxes, frame):
    """(screen, why) of a screen that is not 戰鬥準備 (that one is found by pixels, `stage_reader.classify`). Screens: stage_list, helper_list, helper_dialog, dialog, loading, battle, unknown."""
    kind = helper.classify(boxes)
    facts = screen_reader.parse(boxes, [], [])
    if kind == 'helper-dialog':
        return 'helper_dialog', '選擇戰友 card dialog'
    if any(NETWORK.search(t) for t, s, x, y in boxes):
        return 'dialog', NETWORK_WHY + (dialog_text(boxes) or 'no text read')
    if kind == 'dialog' or (kind != 'list' and (facts['warnings'] or '取消' in facts['buttons'])):
        return 'dialog', 'dialog: ' + (dialog_text(boxes) or 'no text read')
    if kind == 'list':
        diff = helper.chrome_diff(frame)
        if diff > helper.CHROME_MAX_DIFF:
            return 'unknown', f'words of the helper list, but the header and tab bar differ from the undimmed screen by {diff:.1f} (a layer over the list)'
        return 'helper_list', '選擇戰友 list'
    if any(re.search(r'選.{0,2}關卡', t) and y < 360 for t, s, x, y in boxes) and any(t.strip().upper() in ('NEW', 'CLEAR') for t, s, x, y in boxes):
        return 'stage_list', '選擇關卡 stage list'
    if any('正在前往' in t for t, s, x, y in boxes):
        return 'loading', 'loading screen (正在前往)'
    if any(BATTLE_HP.search(t) for t, s, x, y in boxes) and not facts['buttons']:
        return 'battle', 'battle screen (enemy HP bar)'
    return 'unknown', 'no known screen (' + ' | '.join(t for t, s, x, y in boxes[:5]) + ')'


def name_reads(text, wanted, drops=1):
    """The OCR text is the wanted name, or the wanted name with up to DROPS dropped glyphs (a subsequence that keeps the last glyph: the element or form is the part that tells names apart).
    A helper name allows one dropped glyph (a big font, read clean); a stage row allows a third of the name (the small font dropped 領 and 戰 of 引領英靈戰魂 on 2026-12-17) and the
    row must still be the only one in view that reads like it."""
    t, w = normalize(text or ''), normalize(wanted or '')
    if not t or not w:
        return False
    if t == w:
        return True
    if len(t) < max(3, len(w) - drops) or len(t) > len(w) + 1 or t[-1] != w[-1]:
        return False
    rest = iter(w)
    return all(ch in rest for ch in t)   # review 95 M5: dropped glyphs only; a substituted glyph (光 for 暗) is another name


# ---------------------------------------------------------------------------------------------------------------- the stage name of a row (work order 98)
CONFUSIONS_FILE = Path(__file__).resolve().parent / 'fixtures' / 'entry' / 'ocr-confusions.json'
SIBLING_LAST = '木水火光暗'    # stages of one family differ by the last glyph (the element): a name that ends in one of these must keep its last glyph
ROW_WEAK = 0.6                 # the match must score at least this (1 minus the cost over the length of the wanted name)
SUB_COST = 0.25                # a listed confusion costs this much of one glyph; a dropped glyph costs 1
_CONFUSIONS = None


def confusions():
    """{(glyph of the stage name in the folded form of `normalize`, the glyph that the OCR emits, AS THE OCR WROTE IT)} from fixtures/entry/ocr-confusions.json. Each entry names the frame that proves it (a test
    checks that the stored OCR boxes of that frame hold the read text). The read glyph is compared UNFOLDED: the OCR wrote the simplified 记, so the traditional 記 is not this confusion (`normalize` folds both
    to the same glyph). A substitution that is not listed does NOT read: it is another stage."""
    global _CONFUSIONS
    if _CONFUSIONS is None:
        data = json.loads(CONFUSIONS_FILE.read_text(encoding='utf-8'))
        _CONFUSIONS = {(normalize(e['wanted']), e['read']) for e in data['pairs']}
    return _CONFUSIONS


def _glyphs(text):
    """[(folded character, glyph as written, atomic)] of the text, the characters that `normalize` keeps (letters and digits). A glyph that folds to MORE than one character (Ⅱ Ⅲ Ⅳ, ⑩ to ⑳) gives
    one entry for each character, all with `atomic` True: such a glyph is one whole sign of the name, never dropped in part (review 98 round 2, finding 2: it was ignored on both sides, so
    試煉之塔Ⅲ was an exact read of 試煉之塔Ⅱ). A glyph that folds to nothing is not a glyph."""
    out = []
    for ch in text or '':
        n = normalize(ch)
        for c in n:
            out.append((c, ch, len(n) > 1))
    return out


def stage_match(text, wanted, keep_index=None):
    """How the OCR text of a row or of the flag reads as the wanted stage name: {drops, subs, score, last_dropped} or None. The text must come from the wanted name by DROPPED glyphs (any place, also the last
    one) and by LISTED confusions only (`confusions()`). **An inserted glyph never reads** (work order 98 review: with one insert a drop became a substitution and the flag of another stage passed before 確定;
    review 95 M5: a substituted glyph is another name). An unlisted substitution is another stage. At most ROW_DROPS(wanted) glyphs may be dropped, at least 3 must be read. A name that ends in an element glyph
    (SIBLING_LAST) must keep its last glyph: 遙古獸鳴‧木 and 遙古獸鳴‧水 are two stages. An atomic glyph (see `_glyphs`) is never dropped. KEEP_INDEX (work order 115): the glyph of the wanted
    name at this place (the index in the folded characters) may not be dropped in ANY path: the check of the flag after a row that lost its last glyph."""
    tg, wg = _glyphs(text), _glyphs(wanted)
    t, w = ''.join(g[0] for g in tg), ''.join(g[0] for g in wg)
    if len(t) < 3 or not w:
        return None
    pairs = confusions()
    n, m = len(w), len(t)
    inf = 1e9
    # cost[i][j]: the cheapest way for w[:i] to give t[:j]; steps: keep or listed substitution (diagonal), drop a glyph of w (down). No step adds a glyph.
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    how = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            c = cost[i][j]
            if c >= inf:
                continue
            if i < n and not wg[i][2] and i != keep_index and c + 1 < cost[i + 1][j]:
                cost[i + 1][j], how[i + 1][j] = c + 1, (i, j, 'drop')
            if i < n and j < m:
                if w[i] == t[j] and c < cost[i + 1][j + 1]:
                    cost[i + 1][j + 1], how[i + 1][j + 1] = c, (i, j, 'keep')
                elif not wg[i][2] and (w[i], tg[j][1]) in pairs and c + SUB_COST < cost[i + 1][j + 1]:
                    cost[i + 1][j + 1], how[i + 1][j + 1] = c + SUB_COST, (i, j, 'sub')
    if cost[n][m] >= inf:
        return None
    ops, i, j = [], n, m
    while (i, j) != (0, 0):
        pi, pj, op = how[i][j]
        ops.append((op, pi))
        i, j = pi, pj
    drops = [pi for op, pi in ops if op == 'drop']
    subs = sum(1 for op, pi in ops if op == 'sub')
    if len(drops) > ROW_DROPS(wanted):
        return None
    last_dropped = (n - 1) in drops
    if last_dropped and w[-1] in SIBLING_LAST:
        return None
    return dict(drops=len(drops), subs=subs, last_dropped=last_dropped, score=round(1 - (len(drops) + SUB_COST * subs) / n, 3))


def stage_reads(text, wanted):
    return stage_match(text, wanted) is not None


def flag_reads(text, stage, level=None, whole=False):
    """The stage name on the flag of 戰鬥準備, the last check before 確定. It is compared with the wanted stage name ONLY (never with the OCR text of the row): the same rule as a row (dropped glyphs, listed
    confusions, no inserted glyph). The flag may carry the level after the name: then the wanted text is `stage + level` (--level), the level glyphs are compared like the rest, and no glyph is ever added to a
    name that is not complete. WHOLE (the row lost the last glyph of the name): the flag must show that glyph in BOTH ways of reading it, also when it carries the level (review 98 round 2, finding 1:
    with --level the last glyph of the name was a middle glyph of `stage + level`, and a flag that lost it too passed)."""
    keep = len(_glyphs(stage)) - 1 if whole else None
    return stage_match(text, stage, keep) is not None or (bool(level) and stage_match(text, stage + level, keep) is not None)


def closeness(text, wanted):
    """Only for the stop line: how much two names look alike (0 to 1), whatever the rule says."""
    return round(difflib.SequenceMatcher(None, normalize(text or ''), normalize(wanted or '')).ratio(), 2)


def rank_rows(rows, wanted):
    """The rows of the screen that read as the wanted stage, best first: [(score, row, match)]; ties keep the order on the screen."""
    got = [(m['score'], r, m) for r in rows for m in [stage_match(r['name'], wanted)] if m]
    return sorted(got, key=lambda x: -x[0])


def judge_rows(rows, wanted):
    """(row, None) or (None, the reason with the names). Work order 98, review round 1: ONE row reads as the wanted name, or the best row is an EXACT read (no dropped glyph, no confusion) and no other row is. Two
    rows that read (a sibling that lost fewer glyphs than the wanted row) stop with both names, as master did."""
    ranked = rank_rows(rows, wanted)
    shown = ' | '.join(f'{r["name"]} (looks like it: {closeness(r["name"], wanted)})' for r in sorted(rows, key=lambda r: -closeness(r['name'], wanted))[:3]) or 'none'
    if not ranked:
        return None, f'no row reads as {wanted!r} (a dropped glyph and the listed OCR confusions read, another glyph is another stage; the rows in view, the closest first: {shown})'
    best = ranked[0]
    if best[0] < ROW_WEAK:
        return None, f'the best row {best[1]["name"]!r} reads as {wanted!r} only weakly (score {best[0]}, needs {ROW_WEAK})' + (f'; the second best is {ranked[1][1]["name"]!r} ({ranked[1][0]})' if len(ranked) > 1 else '')
    if len(ranked) > 1:
        exact = [x for x in ranked if x[2]['drops'] == 0 and x[2]['subs'] == 0]
        if len(exact) == 1:
            return exact[0][1], None
        return None, f'{len(ranked)} rows read as {wanted!r}: ' + ' | '.join(f'{x[1]["name"]!r} (score {x[0]})' for x in ranked) + ': ambiguous (a clear answer needs ONE row that reads, or one row that is an exact read)'
    return best[1], None


def read_rows(boxes):
    """The stage rows of the stage list: [{name, y, sta, fee, battles, status, extras}]. A row is anchored on its 體力 line (the name line is 70 px above); the band of a row is y-60 to y+110 around the name line.
    The third field of the 體力 line is the coin fee or 戰鬥：N (`battles`), never both (HIDDEN_FEE)."""
    rows = []
    for box in boxes:
        t, s, x, y = box
        m = STA.fullmatch(re.sub(r'\s', '', t))
        if not m or y < 420:
            continue
        names = [b for b in boxes if b[2] < 700 and b[2] > 250 and 35 <= y - b[3] <= 105 and not STA.search(b[0])]
        if not names:
            continue
        name = min(names, key=lambda b: abs(y - 70 - b[3]))
        ny = int(name[3])
        band = [b for b in boxes if ny - 60 <= b[3] < ny + 110]
        used = {id(name)}
        fee, status, battles = None, None, None
        for b in band:
            ft = FEE.fullmatch(re.sub(r'\s', '', b[0]))
            if ft and abs(b[3] - y) < 30:
                fee = int(ft.group(1).replace(',', ''))
                used.add(id(b))
            elif BATTLES.fullmatch(re.sub(r'\s', '', b[0])) and abs(b[3] - y) < 30 and 560 < b[2] < 800:
                battles = int(BATTLES.fullmatch(re.sub(r'\s', '', b[0]))[1])
                used.add(id(b))
            elif b[0].strip().upper() in ('NEW', 'CLEAR') and abs(b[3] - y) < 30 and b[2] > 800:
                status = b[0].strip().upper()
                used.add(id(b))
        used.add(id(box))
        extras = [b[0] for b in band if id(b) not in used]
        rows.append(dict(name=name[0], y=ny, sta=int(m.group(1)), fee=fee, status=status, extras=extras, fee_line=fee is not None, battles=battles))
    return rows


def header_facts(boxes):
    """Coins and stamina (current, max) of the header and the BATTLE orb of the stage list, or None."""
    f = screen_reader.parse(boxes, [], [])
    stamina = None
    if f['stamina']:
        cur, mx = f['stamina'].split('/')
        stamina = (int(cur), int(mx))
    return dict(coins=f['coins'], stamina=stamina, warnings=f['warnings'])


def dialog_reading(boxes):
    """The helper dialog without helper.read_dialog (it needs the LV label, which the OCR sometimes drops): (title, ly, select tap) from the fixed layout of the dialog."""
    ly = next((y for t, s, x, y in boxes if helper.n(t) == 'lv' and x < 500 and 700 < y < 1200), None)
    if ly is None:
        skill = next((y for t, s, x, y in boxes if helper.n(t) == 'skill' and x < 500 and 800 < y < 1300), None)
        ly = skill - 66 if skill else None
    ly = int(round(ly)) if ly is not None else None   # the OCR gives centres as floats
    lo, hi = (ly - 160, ly - 80) if ly else (780, 860)
    title = ' '.join(t for t, s, x, y in sorted(boxes, key=lambda b: b[2]) if lo <= y <= hi and x < 800).strip()
    button = next(((int(x), int(y)) for t, s, x, y in boxes if helper.n(t) in (helper.n('選擇'), helper.n('選')) and 560 <= x <= 800 and y > 1100), None)
    uid = any(helper.n(t).startswith('uid') for t, s, x, y in boxes)
    return dict(title=title, ly=ly, select=button, uid=uid)


def face_of(frame, ly):
    """The face of the helper in its dialog (native scale, the same scale as in the slot of 戰鬥準備)."""
    return frame[ly + 10:ly + 98, 174:270].copy()


def face_score(face, frame):
    """Best normalised correlation of the dialog face in the helper slot of 戰鬥準備 (scales 0.9 to 1.1). 0.95 on the recorded pairs; other slots 0.66 at most."""
    x1, y1, x2, y2 = helper.HELPER_SLOT
    slot = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    best = 0.0
    for sc in (0.9, 0.95, 1.0, 1.05, 1.1):
        t = cv2.cvtColor(cv2.resize(face, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_CUBIC), cv2.COLOR_BGR2GRAY)
        if t.shape[0] >= slot.shape[0] or t.shape[1] >= slot.shape[1]:
            continue
        best = max(best, float(cv2.matchTemplate(slot, t, cv2.TM_CCOEFF_NORMED).max()))
    return best


def a_require_official(a):
    return bool(a.require_official)


def names_of(row):
    return [x for x in (row.card_name, row.owner if row.mark == 'official' else '') if x]


# ---------------------------------------------------------------------------------------------------------------- the pilot
class EntryPilot(SI.Pilot):
    """`stage_info.Pilot` with the screens of the entry. Same capture rule (two equal captures), same SEND line before an input."""
    guard = EntryGuard
    max_age = 8.0    # the classifier reads the screen by OCR (seconds); the screens of the entry do not move by themselves, and a list that still flings fails the two equal captures
    send_age = 6.0   # review 95 M7: AFTER the `expect` read (OCR) the capture may be this old at the SEND; the 確定 tap runs with 1.2 s (`Entry.press_confirm`)

    stop_file = None    # work order 97 (review 97): the STOP file is a stage_info.py feature
    carry = False       # work order 97: the capture count of the entry stays as reviewed (review 95)
    fresh_tries = 2     # work order 97: the old rule of the entry (two looks); the retakes of stage_info are for the walk of the list

    unknown_retries = 3   # a screen that is still being drawn after a tap (black, half drawn, moving): look again, up to this many times, BEFORE any input follows
    unknown_wait = 2.0    # seconds between those looks

    def __init__(self, device, out_dir, eyes, sleep=time.sleep, **kw):
        super().__init__(device, out_dir, **kw)
        self.eyes = eyes
        self.sleep = sleep
        self.step, self.expected = 'start', 'a known screen'

    def look(self, tries=6, expect_known=True):
        for attempt in range(self.unknown_retries + 1):
            try:
                shot = super().look(tries, expect_known=False)
            except SI.StopWalk as stop:
                if stop.code != SI.EXIT_LIMIT or 'never still' not in stop.line or attempt == self.unknown_retries:
                    raise
                self.sleep(self.unknown_wait)
                continue
            if shot.screen != 'unknown' or attempt == self.unknown_retries:
                break
            self.sleep(self.unknown_wait)
        if shot.screen == 'unknown' and expect_known:
            self.stop_unknown(shot)
        return shot

    def classify(self, frame):
        if frame.shape[:2] != (R.SIZE[1], R.SIZE[0]):
            return 'unknown', 'not a 1080x2340 frame'
        kind, why = R.classify(frame)
        if kind == 'team_tab':
            return 'prep_team', why
        if kind == 'wave_panel':
            return 'prep_info', why
        if kind == 'overview':
            return 'unknown', '敵技總覽 (stage_info.py screen)'
        if 'without the ABILITY bar' in why:   # work order 98 (review, Low): the reason of the pixel classifier, not `no known screen (...)` from the OCR
            return 'unknown', why
        return classify_boxes(self.eyes.ocr(frame), frame)

    def equal(self, a, b):
        if R.view_equal(a, b, region=STILL_REGION, tol=0.003):
            return True
        try:   # the portraits and chips of the helper list animate: its own rule (work order 80)
            return helper.chrome_diff(a) <= helper.CHROME_MAX_DIFF and helper.chrome_diff(b) <= helper.CHROME_MAX_DIFF and helper.same_list(a, b)
        except helper.Stop:
            return False

    ROW_BAND = 200   # px: the band of the tapped row on the stage list may differ by this many pixels (more than 24 gray levels) between the frame that was read and the new frame

    def fast_check(self, looked_frame, new, looked=None, point=None):
        """Work order 98: the new capture shows the same screen as the frame that the OCR checks read (the pixels of the still region, or the rule of the helper list). Every input of the entry goes out on a NEW
        pair of equal captures that pass this check and are at most 1.2 s old (`Pilot._fast_frame`): the slow checks come first, the input last. Review round 1 (Low): on 戰鬥準備 the new frame is classified by
        its pixels too (16 ms, no OCR), and on the stage list the band of the tapped row (y -70 to +110 around the tap) may differ by ROW_BAND pixels at most (the still region allows 4,500)."""
        if not self.equal(looked_frame, new):
            return False
        if looked is not None and looked.screen in ('prep_team', 'prep_info'):
            kind = R.classify(new)[0]
            if kind != {'prep_team': 'team_tab', 'prep_info': 'wave_panel'}[looked.screen]:
                return False
        if looked is not None and looked.screen == 'stage_list' and point is not None:
            y1, y2 = max(0, point[1] - 70), min(R.SIZE[1], point[1] + 110)
            a, b = R.gray(looked_frame)[y1:y2, 60:1020], R.gray(new)[y1:y2, 60:1020]
            if int((cv2.absdiff(a, b) > 24).sum()) > self.ROW_BAND:
                return False
        return True

    def stop_unknown(self, shot):
        path = self.frames_dir / f'stop-{shot.id:03d}.png'
        cv2.imwrite(str(path), shot.frame)
        self.log.write(f'STOP unknown screen: {shot.why} | frame {path.name}\n')
        self.log.flush()
        raise Stop(EXIT_STOP, f'STOP step {self.step}: unknown screen ({shot.why}); expected {self.expected}; frame {path}; the last line of taps.log says whether an input was sent before it')

    def snap(self):
        """One capture and its screen, no stillness rule and no stop (after the 確定 tap the battle moves by itself)."""
        t = time.monotonic()
        frame = self._capture()
        screen, why = self.classify(frame)
        shot = SI.Shot(self._save(frame), frame, screen, why, t)
        self.last = shot
        self.keep(shot)
        return shot


# ---------------------------------------------------------------------------------------------------------------- the entry
class Entry:
    def __init__(self, a, pilot, eyes, walk=None, sleep=time.sleep, wait=None):
        self.a, self.p, self.eyes = a, pilot, eyes
        self.walk = walk or self.walk_stage_info
        self.sleep = sleep
        self.out = Path(a.out)
        self.wait = dict(row=5.0, slot=3.0, helper_row=2.5, select=3.0, swipe=1.2, tab=1.0, confirm=12.0, battle=5.0, team=3.0)
        self.wait.update(wait or {})
        self.state = {}
        self.confirm_sent = False
        self.sheet_stops = None
        self.sheet_text = 'NO SHEET'

    # ---- small things
    def say(self, text):
        print(text, flush=True)
        with (self.out / 'entry.log').open('a', encoding='utf-8') as f:
            f.write(f'{time.strftime("%H:%M:%S")} {text}\n')

    def at(self, number, name, expected):
        self.p.step, self.p.expected = f'{number} {name}', expected

    def stop(self, code, text, shot=None):
        frame = ''
        if shot is not None:
            frame = f'; frame {self.p.frames_dir / self.p.keep(shot)}'
        line = f'STOP step {self.p.step}: {text}{frame}'
        self.p.log.write(line + '\n')
        self.p.log.flush()
        raise Stop(code, line)

    def tap(self, kind, point, why, wait, expect=None, look_after=True):
        old, self.p.settle = self.p.settle, wait
        try:
            return self.p.tap(kind, point[0], point[1], why, expect=expect, look_after=look_after)
        finally:
            self.p.settle = old

    def swipe(self, spec, why, wait):
        old, self.p.settle = self.p.settle, wait
        try:
            return self.p.swipe(*spec, why)
        finally:
            self.p.settle = old

    def need(self, shot, kinds, what):
        """The screen of `shot` must be one of `kinds`; a dialog is named with its text."""
        if shot.screen in kinds:
            return
        self.stop(EXIT_STOP, f'screen is {shot.screen} ({shot.why}); expected {what}; no more input', shot)

    # ---- step 0
    def step0_plan(self):
        a = self.a
        self.at(0, 'plan', 'a loadable plan with a complete play sheet that is the plan of THIS stage')
        if not a.members_by_eye:   # review 95 M3: the tool reads the label, the leader skill and (where the profile has cards) the leader portrait; members 2 to 5 never
            self.stop(EXIT_USAGE, 'members 2 to 5 of the team are not read by this tool: look at the strip of 戰鬥準備 yourself and say so with --members-by-eye; no input was sent')
        try:   # review 95 L7: a missing or incomplete team profile costs no input
            team_profile.resolve(a.team, allow_incomplete=a.team_incomplete_ok)
        except team_profile.TeamError as error:
            self.stop(EXIT_STOP, f'team profile: {error}; no input was sent')
        if a.no_sheet:
            self.sheet_text = 'NO SHEET (--no-sheet: steps 0 and 6 were skipped; the stop rules of the plan and LESSONS.md apply)'
            self.say('NO SHEET: --no-sheet was given; the plan is not checked, the play sheet is not checked')
            return
        try:
            plan = stage_plan.load(stage_plan.resolve(a.plan))
        except (ValueError, OSError) as error:
            self.stop(EXIT_SHEET, f'plan {a.plan!r} does not load: {error}; no input was sent')
        if plan.get('team_profile') and plan['team_profile'] != a.team:
            self.stop(EXIT_SHEET, f'the plan {plan["id"]} is made for team {plan["team_profile"]}, not for --team {a.team}; no input was sent')
        # review 95 M6: the plan is bound to the stage: its path names the stage (and the level), its cost is the stamina and the fee of the command (which step 1 holds against the row)
        names = [normalize(x) for x in plan['path']]
        if normalize(a.stage) not in names:
            self.stop(EXIT_SHEET, f'the plan {plan["id"]} is for {" > ".join(plan["path"])}, not for the stage {a.stage!r}; no input was sent')
        if a.level and normalize(a.level) not in names:
            self.stop(EXIT_SHEET, f'the plan {plan["id"]} is for {" > ".join(plan["path"])}, not for the level {a.level!r}; no input was sent')
        if (plan['cost']['stamina'], plan['cost']['coins']) != (a.stamina, a.fee):
            self.stop(EXIT_SHEET, f'the plan {plan["id"]} costs stamina {plan["cost"]["stamina"]} and {plan["cost"]["coins"]} coins, the command says {a.stamina} and {a.fee}; no input was sent')
        self.plan = plan
        import play_sheet
        problems = play_sheet.entry_problems(plan, None)
        if problems:
            self.stop(EXIT_SHEET, f'the play sheet of {plan["id"]} is refused before any input ({len(problems)} problem(s)): ' + ' | '.join(problems[:4]) + (' | ...' if len(problems) > 4 else ''))
        self.sheet_stops = len(play_sheet.expected_stops(plan))

    # ---- step 1
    def step1_row(self, shot):
        a = self.a
        self.at(1, 'row', 'the 選擇關卡 stage list with the row of the stage')
        self.need(shot, ('stage_list',), 'the 選擇關卡 stage list')
        boxes = self.eyes.ocr(shot.frame)
        rows = read_rows(boxes)
        row, why = judge_rows(rows, a.stage)   # work order 98: one row reads, or one row is an exact read and no other row is
        if row is None:
            self.stop(EXIT_STOP, f'{why}; nothing was sent', shot)
        match = stage_match(row['name'], a.stage) or {}
        self.state['row_note'] = ' (the last glyph of the name was not read on the row: the flag of 戰鬥準備 must show it before 確定)' if match.get('last_dropped') else ''
        self.state['row_last_dropped'] = bool(match.get('last_dropped'))
        extras = list(row['extras'])
        if getattr(self, 'plan', None) is not None and not any(stage_reads(row['name'], x) for x in self.plan['path']):
            self.stop(EXIT_SHEET, f'the row {row["name"]!r} does not read as any name of the path of the plan {self.plan["id"]} ({" > ".join(self.plan["path"])}); nothing was sent', shot)
        if a.level:
            seen = [e for e in extras if normalize(a.level) == normalize(e)]
            if not seen:
                self.stop(EXIT_STOP, f'level {a.level!r} is not on the row of {row["name"]} (texts on the row: {" | ".join(extras) or "none"}); nothing was sent', shot)
            extras = [e for e in extras if e not in seen]
        if extras:
            self.stop(EXIT_STOP, f'the row of {row["name"]} is not read cleanly: unexpected text {" | ".join(extras)} (a lock or a note?); nothing was sent', shot)
        if row['status'] is None:
            self.stop(EXIT_STOP, f'the status (NEW or CLEAR) of the row {row["name"]} is not read; nothing was sent', shot)
        if row['status'] != 'NEW' and not (a.replay and row['status'] == 'CLEAR'):
            self.stop(EXIT_STOP, f'the row {row["name"]} is {row["status"]}, only NEW stages are entered ({"--replay allows a CLEAR row" if row["status"] == "CLEAR" else "unknown status"}); nothing was sent', shot)
        if row['sta'] != a.stamina:
            self.stop(EXIT_STOP, f'the row shows stamina {row["sta"]}, expected --stamina {a.stamina}; nothing was sent', shot)
        if not row['fee_line']:   # issue #178
            if row['battles'] is None:
                self.stop(EXIT_STOP, f'the row of {row["name"]} shows neither a coin fee nor 戰鬥：N: that field is not read; nothing was sent', shot)
            if a.fee:
                self.stop(EXIT_STOP, HIDDEN_FEE.format(row['battles']) + f' (expected --fee {a.fee}); nothing was sent', shot)
            if not a.list_from_portrait:
                self.stop(EXIT_STOP, HIDDEN_FEE.format(row['battles']) + '. Still 戰鬥：N there? Then the stage has no fee: run again with --list-from-portrait; nothing was sent', shot)
        shown = row['fee'] if row['fee_line'] else 0
        if shown != a.fee:
            self.stop(EXIT_STOP, f'the row shows a coin fee of {row["fee"] if row["fee_line"] else "none"}, expected --fee {a.fee}; nothing was sent', shot)
        head = header_facts(boxes)
        if head['stamina'] is None:
            self.stop(EXIT_STOP, 'the stamina of the BATTLE orb is not readable; nothing was sent', shot)
        if head['coins'] is None:
            self.stop(EXIT_STOP, 'the coins of the header are not readable; nothing was sent', shot)
        if head['stamina'][0] < a.stamina:
            self.stop(EXIT_STOP, f'not enough stamina: {head["stamina"][0]} of {head["stamina"][1]}, the stage needs {a.stamina} (no refill is ever offered by this tool); nothing was sent', shot)
        if head['coins'] < a.fee:
            self.stop(EXIT_STOP, f'not enough coins: {head["coins"]}, the fee is {a.fee}; nothing was sent', shot)
        self.state.update(row_name=row['name'], row_y=row['y'], status=row['status'], stamina_before=head['stamina'][0], stamina_max=head['stamina'][1], coins_before=head['coins'],
                          cost_stamina=a.stamina, cost_coins=a.fee)
        return row

    def row_still(self, row):
        """`expect` of the row tap: the same row reads the same in the fresh frame."""
        def check(frame):
            again = [r for r in read_rows(self.eyes.ocr(frame)) if stage_reads(r['name'], self.a.stage) and abs(r['y'] - row['y']) <= 6]
            return len(again) == 1 and again[0]['status'] == row['status'] and again[0]['sta'] == row['sta'] and again[0]['fee'] == row['fee'] and again[0]['battles'] == row['battles']
        return check

    # ---- step 2
    def step2_tap(self, row):
        self.at(2, 'row tap', '戰鬥準備')
        after = self.tap('row', (ROW_TAP_X, row['y']), f'stage row {row["name"]}', self.wait['row'], expect=self.row_still(row))
        self.need(after, ('prep_team', 'prep_info'), '戰鬥準備 after the row tap (a dialog, a refill offer or an error is a stop)')
        return after

    # ---- step 3
    def read_team(self, shot):
        return team_profile.observe_frame(shot.frame, self.eyes)

    def step3_team(self, shot):
        a = self.a
        self.at(3, 'team', f'戰鬥準備 of team {a.team} (label, leader skill, leader portrait)')
        try:
            profile = team_profile.resolve(a.team, allow_incomplete=a.team_incomplete_ok)
        except team_profile.TeamError as error:
            self.stop(EXIT_STOP, f'team profile: {error}', shot)
        if shot.screen == 'prep_info':   # the tab 關卡資訊 is open: the leader skill is on the tab 隊伍資訊 (a read-only tab)
            shot = self.tap('tab_team', TAB_TEAM_TAP, 'tab 隊伍資訊 (the leader skill is read there)', self.wait['tab'])
            self.need(shot, ('prep_team',), '戰鬥準備 with the tab 隊伍資訊')
        result = team_profile.check_observed(profile, self.read_team(shot))
        if not result['ok'] and a.select_team and result['checks'].get('label', ('ok',))[0] != 'ok':   # only a wrong label is a reason to switch
            x, y = a.select_team
            shot = self.tap('team_icon', (x, y), f'team icon of the strip (--select-team): the label is checked again after it', self.wait['team'])
            self.need(shot, ('prep_team',), '戰鬥準備 after the team switch')
            result = team_profile.check_observed(profile, self.read_team(shot))
            if not result['ok']:
                self.stop(EXIT_STOP, 'the team is still not ' + a.team + ' after --select-team: ' + self.refusal(result) + '; the switch was sent once and is NOT repeated', shot)
            self.say(f'TEAM switched with --select-team {x},{y} and verified: {a.team}')
        if not result['ok']:
            self.stop(EXIT_STOP, f'the team on the screen is not {a.team}: ' + self.refusal(result) + f' (no team is switched without --select-team X,Y)', shot)
        how = {'screen': 'screen (pixels)', 'label': 'label (OCR)', 'leader_skill': 'leader skill (OCR)', 'leader_portrait': 'leader portrait (picture)'}
        done = [f'{how.get(k, k)} {v}' for k, (v, m) in result['checks'].items()]
        self.say(f'TEAM {a.team} OK: ' + ', '.join(done) + '; members 2 to 5 are not read')
        self.keep(shot)
        return shot

    @staticmethod
    def refusal(result):
        return '; '.join(m for k, (v, m) in result['checks'].items() if v != 'ok') or 'refused'

    def keep(self, shot):
        return self.p.keep(shot)

    # ---- step 4
    def candidates(self, rows):
        out = []
        for row in rows:
            if not row.complete:
                continue
            if self.a.require_official and row.mark != 'official':   # review 95 M4: the only acceptable helper is the official one
                continue
            for i, wanted in enumerate(self.helpers):
                if any(name_reads(n, wanted) for n in names_of(row)):
                    out.append((i, self.prefer.index(row.mark) if row.mark in self.prefer else len(self.prefer), row.index, row))
                    break
        return [c[3] for c in sorted(out, key=lambda c: c[:3])]

    def offered(self, rows):
        parts = []
        for r in rows:
            nm = names_of(r) or ([r.owner] if r.owner else ['?'])
            parts.append(f'{r.mark}: {nm[0]}' + ('' if r.complete else ' (cut off)'))
        return '; '.join(parts) or 'no readable row'

    def step4_helper(self, shot):
        a = self.a
        self.helpers = [h.strip() for h in a.helper.split(',') if h.strip()]
        self.prefer = [x.strip() for x in a.prefer.split(',') if x.strip()]
        self.at(4, 'helper', 'the 選擇戰友 list')
        before = self.tap('helper_slot', HELPER_SLOT_TAP, 'helper slot of 戰鬥準備', self.wait['slot'])
        self.need(before, ('helper_list',), 'the 選擇戰友 list after the tap on the helper slot')
        seen, last_view = [], None
        for page in range(MAX_SCROLLS + 1):
            view = helper.read_view(before.frame, self.eyes)
            if view.kind != 'list':
                self.stop(EXIT_STOP, f'the helper list is not readable ({view.kind}: {view.detail})', before)
            if last_view is not None and not (helper.list_key(last_view) & helper.list_key(view)):
                self.stop(EXIT_STOP, 'the scroll of the helper list is not verified: no row of the page before is on the page after, so rows may have been skipped; nothing else was sent', before)
            last_view = view
            seen += [r for r in view.rows if r.complete]
            cands = self.candidates(view.rows)
            if cands:
                return self.open_row(before, cands[0], view)
            if page == MAX_SCROLLS:
                break
            self.keep(before)
            after = self.swipe(helper.SWIPE, f'scroll the helper list (page {page + 1})', self.wait['swipe'])
            self.need(after, ('helper_list',), 'the helper list after the scroll')
            if helper.same_list(before.frame, after.frame):   # the list did not move: this was the end
                break
            before = after
        names = []
        for r in seen:
            n = self.offered([r])
            if n not in names:
                names.append(n)
        self.stop(EXIT_STOP, f'no listed helper is one of {self.helpers}; the list offers: ' + '; '.join(names) + '; the operator or the commander decides; nothing else was sent', before)

    def row_is_here(self, frame, row):
        """`expect` of the helper row tap (review 95 N1): the fresh frame shows a helper ROW at the place where it was read: the same text on the name line (what was READ there: the name of a player, or the card
        name of an official helper; never the card that the gallery guessed) and a badge (官方, 公會成員, 朋友, Lv.) on the badge line. The card is decided later, by the name in the dialog."""
        boxes = self.eyes.ocr(frame)
        line = ' '.join(t for t, s, x, y in sorted(boxes, key=lambda b: b[2]) if abs(y - (row.y + helper.NAME_DY)) < 30 and 250 < x < 800 and y < helper.LIST_BOTTOM + 5).strip()
        same = line == row.owner or (bool(line) and bool(row.owner) and difflib.SequenceMatcher(None, line, row.owner).ratio() >= 0.9)
        badge = any(x >= 700 and abs(y - row.y) < 30 and (any(w in helper.n(t) for w in helper.BADGE_WORDS) or re.search(r'lv\.?\s*\d+', t, re.I)) for t, s, x, y in boxes)
        return same and badge

    def open_row(self, shot, row, view):
        self.at(4, 'helper', 'the dialog of the helper')
        shown = (names_of(row) or [row.owner])[0]

        def still(frame):
            return self.row_is_here(frame, row)
        dlg = self.tap('helper_row', row.tap, f'helper row {row.index}: {row.mark} {shown}', self.wait['helper_row'], expect=still)
        self.need(dlg, ('helper_dialog',), 'the helper dialog after the row tap (one tap was sent; the dialog may be open)')
        boxes = self.eyes.ocr(dlg.frame)
        d = dialog_reading(boxes)
        hit = next((w for w in self.helpers if name_reads(d['title'], w)), None)
        if hit is None:
            self.stop(EXIT_STOP, f'the dialog name {d["title"]!r} is not one of {self.helpers}; ONE tap was sent, the dialog may still be open, nothing else was sent', dlg)
        if a_require_official(self.a) and d['uid']:
            self.stop(EXIT_STOP, f'the dialog of {d["title"]!r} shows a player (UID), --require-official wants the official helper; ONE tap was sent, the dialog may still be open, nothing else was sent', dlg)
        if d['ly'] is None or d['select'] is None:
            self.stop(EXIT_STOP, f'the dialog of {d["title"]!r} has no readable 選擇 button or no face position; nothing else was sent', dlg)
        face = face_of(dlg.frame, d['ly'])
        cv2.imwrite(str(self.out / HELPER_FACE_FILE), face)
        self.keep(dlg)

        def same_dialog(frame):
            again = dialog_reading(self.eyes.ocr(frame))
            return name_reads(again['title'], hit) and again['select'] is not None and abs(again['select'][1] - d['select'][1]) <= 6
        prep = self.tap('select', d['select'], f'選擇 helper {d["title"]}', self.wait['select'], expect=same_dialog)
        self.need(prep, ('prep_team', 'prep_info'), '戰鬥準備 after 選擇')
        score = face_score(face, prep.frame)
        if score < FACE_MIN:
            self.stop(EXIT_STOP, f'the helper slot does not show the face of {d["title"]} (match {score:.2f}, needs {FACE_MIN}); 選擇 was sent once', prep)
        self.keep(prep)
        self.state.update(helper=d['title'], helper_mark='official' if not d['uid'] else 'player', helper_score=round(score, 3))
        self.say(f'HELPER {d["title"]} ({self.state["helper_mark"]}), slot face match {score:.2f}')
        return prep

    # ---- step 5
    def walk_stage_info(self, out_dir, stage):
        argv = ['--out', str(out_dir), '--stage', stage]
        if self.a.serial:
            argv += ['--serial', self.a.serial]
        argv += ['--capture', self.a.capture]
        # on the real phone stage_info.py opens its own AdbDevice of the same pinned serial (its tested timing: a gap between the two captures); a fake device is handed over
        return SI.main(argv, device=None if isinstance(self.p.dev, SI.AdbDevice) else self.p.dev)

    def load_reading(self, path):
        try:
            return json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except (OSError, ValueError) as error:
            self.stop(EXIT_USAGE, f'the stage reading {path} cannot be read: {error}')

    def step5_info(self):
        a = self.a
        self.at(5, 'stage info', 'a clean reading of the 關卡資訊 (no BLOCKING flag, no needs_look entry)')
        si_dir = self.out / 'stage-info'
        if a.reading:
            path = Path(a.reading)
            self.say(f'STAGE-INFO from the corrected file {path} (no walk)')
        else:
            code = self.walk(si_dir, a.stage)
            path = si_dir / 'STAGE-INFO.json'
            if code not in (SI.EXIT_OK, SI.EXIT_COUNT):
                self.stop({SI.EXIT_NOT_READY: EXIT_NOT_READY, SI.EXIT_LIMIT: EXIT_LIMIT}.get(code, EXIT_STOP),
                          f'the stage_info.py walk ended with exit {code} (3 unknown screen or refused input, 4 not converged, 5 phone); see {si_dir / "taps.log"}')
        info = self.load_reading(path)
        if info.get('stage') != a.stage:
            self.stop(EXIT_READING, f'the stage reading {path} is for {info.get("stage")!r}, not for {a.stage!r}')
        walk_blocks = [f for f in info.get('walk_flags', []) if f.startswith('BLOCKING')]
        if info.get('blocking') or walk_blocks:
            blocks = info.get('blocking') or walk_blocks
            self.stop(EXIT_READING, f'the stage reading is BLOCKING ({len(blocks)}): ' + ' | '.join(blocks[:3]) + f'; read the wave by hand, `stage_info.py --out DIR --clear-block WAVE` (no phone), leave 戰鬥準備 and start again with --reading FILE ({path})')
        looks = info.get('needs_look') or []
        if looks:
            self.stop(EXIT_READING, f'the stage reading has {len(looks)} entries that need a look (first: {looks[0].get("where")}: {looks[0].get("what")}); open NEEDS-LOOK.md and the crops in {path.parent}, '
                                    f'correct a COPY of STAGE-INFO.json by eye (needs_look and blocking empty), go back to the stage list by hand and start again with --reading FILE')
        if not info.get('waves'):
            self.stop(EXIT_READING, f'the stage reading {path} has no waves')
        if any(f.startswith('the block of') and 'is cleared' in f for f in info.get('walk_flags', [])):
            self.say('STAGE-INFO NOTE: a cleared block (the operator read a wave by hand): ' + ' | '.join(f for f in info['walk_flags'] if 'is cleared' in f))
        self.state['stage_info'] = str(path)
        self.say(f'STAGE-INFO {len(info["waves"])} wave(s), no flag, no entry to look at ({path})')
        return path

    # ---- step 6
    def step6_sheet(self, info_path):
        a = self.a
        self.at(6, 'sheet', 'ENTRY OK from stage_plan.py check --entry --stage-info')
        if a.no_sheet:
            return
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = stage_plan.sheet_main(['check', a.plan, '--entry', '--stage-info', str(info_path)])
        text = buf.getvalue()
        (self.out / 'sheet-check.txt').write_text(text, encoding='utf-8')
        if code != 0:
            lines = [l.strip() for l in text.splitlines() if l.strip().startswith('- ') or 'REFUSED' in l]
            self.stop(EXIT_SHEET, 'the play sheet is refused with the stage reading: ' + ' | '.join(lines[:5]) + (' | ...' if len(lines) > 5 else '') + f' (all: {self.out / "sheet-check.txt"})')
        ok = [l for l in text.splitlines() if l.startswith('ENTRY OK')]
        self.sheet_text = ok[0] if ok else 'ENTRY OK'
        self.say(self.sheet_text)

    # ---- step 7
    def prep_problems(self, frame):
        """What is not as expected on 戰鬥準備 right before 確定 (a fresh read): the team label, the stage name flag, the coins, a warning, the helper face."""
        a = self.a
        boxes = self.eyes.ocr(frame)
        problems = []
        label = team_profile.label_of(boxes)
        if label != a.team:
            problems.append(f'team label {label}, expected {a.team}')
        flag = [t for t, s, x, y in boxes if 2080 < y < 2170 and x < 700]
        # Work order 98 (review round 1, High): the flag is compared with the wanted name ONLY (never with the OCR text of the row), with no inserted glyph; if the row lost its last glyph the flag must show it
        whole = bool(self.state.get('row_last_dropped'))
        good = [t for t in flag if flag_reads(t, a.stage, a.level, whole)]
        if not good:
            problems.append(f'the stage name flag reads {flag}, expected {a.stage}' + (' (the row did not show the last glyph of the name: the flag must)' if whole else ''))
        facts = header_facts(boxes)
        if facts['coins'] != self.state['coins_before']:
            problems.append(f'coins {facts["coins"]}, at the row {self.state["coins_before"]} (they must not change before 確定)')
        if facts['warnings']:
            problems.append(f'warnings {facts["warnings"]}')
        face_file = self.out / HELPER_FACE_FILE
        face = cv2.imdecode(np.fromfile(str(face_file), np.uint8), cv2.IMREAD_COLOR) if face_file.is_file() else None
        score = face_score(face, frame) if face is not None else 0.0
        if score < FACE_MIN:
            problems.append(f'the helper slot does not show the helper (face match {score:.2f}, needs {FACE_MIN})')
        return problems

    def last_look(self):
        """The slow checks first (OCR of a fresh stable look). The 確定 tap then needs two NEW equal captures that equal this one in the pixels, inside 1.2 s (`press_confirm`)."""
        shot = self.p.look()
        self.need(shot, ('prep_team', 'prep_info'), '戰鬥準備 before 確定')
        problems = self.prep_problems(shot.frame)
        if problems:
            self.stop(EXIT_STOP, 'last look before 確定: ' + '; '.join(problems) + '; no 確定 was sent', shot)
        return shot

    @staticmethod
    def same_pixels(a, b):
        """The fast check at the moment of the tap (no OCR): the screen of 戰鬥準備 and the coins of the header are the same pixels as in the frame that the slow checks read."""
        return R.view_equal(a, b, region=(60, 330, 1020, 2300), tol=0.01) and R.view_equal(a, b, region=(700, 60, 950, 110), tol=0.002)

    def press_confirm(self, looked):
        """THE ONE PLACE of the 確定 tap. Reached only with --confirm, after every check. Review 95 M7: the OCR checks were made on `looked`; the tap goes out only on a NEW stable capture (two equal captures)
        that is 戰鬥準備 and has the same pixels as `looked`, and that is at most 1.2 s old at the SEND (the rule of work order 92)."""
        old = self.p.max_age, self.p.send_age
        self.p.max_age = self.p.send_age = SI.MAX_AGE
        try:
            return self.tap('confirm', CONFIRM_TAP, f'確定: enter {self.a.stage} (team {self.a.team}, helper {self.state.get("helper")})', self.wait['confirm'],
                            expect=lambda frame: self.same_pixels(looked.frame, frame), look_after=False)
        finally:
            self.p.max_age, self.p.send_age = old

    def step7_enter(self):
        a = self.a
        self.at(7, 'enter', 'the battle screen (the first wave)')
        looked = self.last_look()   # review 95 L5: READY includes the last look
        if not a.confirm:
            self.say('READY: all checks passed (no 確定 was tapped; add --confirm to enter); ' + self.sheet_text.split(':')[0])
            self.say(HAND_BACK)
            return None
        self.confirm_sent = True
        self.press_confirm(looked)
        for attempt in range(8):
            first = self.p.snap()
            second = self.p.snap()
            kinds = {first.screen, second.screen}
            if kinds == {'battle'}:
                self.say(f'BATTLE the first wave is on screen (frames {first.id}, {second.id})')
                return second
            bad = first if first.screen == 'dialog' else second
            if 'dialog' in kinds:
                self.stop(EXIT_STOP, f'a dialog after 確定: {bad.why}; no more input', bad)
            if kinds - {'battle', 'loading', 'unknown'}:   # a known screen that is not the battle (戰鬥準備 again: the tap did not take)
                self.stop(EXIT_STOP, f'after 確定 the screen is {first.screen} / {second.screen} ({second.why}), not the battle; no more input', second)
            self.sleep(self.wait['battle'])
        self.stop(EXIT_STOP, 'after 確定 the battle screen did not come up (loading or unknown screens only); no more input; look at the phone', self.p.last)

    # ---- the run
    def summary(self, entered):
        s, a = self.state, self.a
        text = (f'SUMMARY stage={a.stage} level={a.level or "-"} team={a.team} helper={s.get("helper", "-")} '
                f'stamina_before={s.get("stamina_before", "?")}/{s.get("stamina_max", "?")} cost_stamina={a.stamina} stamina_after={"not shown on the battle screen; expected " + str(s["stamina_before"] - a.stamina) if entered and "stamina_before" in s else "-"} '
                f'coins_before={s.get("coins_before", "?")} fee={a.fee} coins_after={"not shown on the battle screen; expected " + str(s["coins_before"] - a.fee) if entered and "coins_before" in s else "-"} '
                f'helper_mark={s.get("helper_mark", "-")} members_2_to_5=by_eye sheet={self.sheet_text}' + (f' expected_stops={self.sheet_stops}' if self.sheet_stops is not None else '') +
                f' inputs={self.p.actions} entered={"yes" if entered else "no"}')
        self.say(text)

    def save_state(self):
        (self.out / 'entry.json').write_text(json.dumps(dict(stage=self.a.stage, team=self.a.team, state=self.state), ensure_ascii=False, indent=1), encoding='utf-8')

    def run(self):
        a = self.a
        self.say('FLAGS ' + ' '.join(f'{k}={v}' for k, v in sorted(vars(a).items()) if k in ('team_incomplete_ok', 'replay', 'select_team', 'reading', 'no_sheet', 'list_from_portrait', 'confirm', 'dry', 'require_official', 'members_by_eye', 'prefer') and v))
        self.step0_plan()
        self.at(1, 'row', 'the 選擇關卡 stage list')
        shot = self.p.look()
        row = self.step1_row(shot)
        self.say(f'ROW {row["name"]} {row["status"]} stamina {row["sta"]} fee {row["fee"] if row["fee_line"] else "none"}{self.state.get("row_note", "")}; header coins {self.state["coins_before"]}, stamina {self.state["stamina_before"]}/{self.state["stamina_max"]}')
        if a.dry:
            self.say('DRY: the row and the plan are as expected; no input was sent')
            return EXIT_OK
        shot = self.step2_tap(row)
        self.save_state()
        shot = self.step3_team(shot)
        self.step4_helper(shot)
        self.save_state()
        info = self.step5_info()
        self.step6_sheet(info)
        self.save_state()
        entered = self.step7_enter() is not None
        if entered:
            self.state['entered'] = True
        self.save_state()
        self.summary(entered)
        return EXIT_OK


def parse_point(text):
    m = re.fullmatch(r'\s*(\d+)\s*,\s*(\d+)\s*', text)
    if not m:
        raise argparse.ArgumentTypeError('X,Y (two numbers)')
    return int(m[1]), int(m[2])


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.add_argument('--out', type=Path, required=True, help='run folder (frames, taps.log, entry.log, entry.json, stage-info/)')
    ap.add_argument('--stage', required=True, help='the name of the stage as the row shows it (the OCR may drop a glyph)')
    ap.add_argument('--level', help='the level text that must be on the row (for example "Lv. 1")')
    ap.add_argument('--stamina', type=int, required=True, help='the stamina cost on the row')
    ap.add_argument('--fee', type=int, required=True, help='the coin fee on the row (0 = no fee: only with --list-from-portrait)')
    ap.add_argument('--list-from-portrait', action='store_true', help='you opened this list with its portrait directly before this call, and the row still shows 戰鬥：N: only then does that line say that the stage has no fee')
    ap.add_argument('--team', required=True, help='team profile id (teams/ID.json), for example 1-28')
    ap.add_argument('--helper', required=True, help='dialog name(s) of the wanted helper, comma separated, best first (the full name: 公主 ‧ 夜刀神十香)')
    ap.add_argument('--prefer', default='official,friend,guild', help='order of the marks when several rows have the wanted name')
    ap.add_argument('--plan', help='stage plan id or path (its play sheet is checked)')
    ap.add_argument('--no-sheet', action='store_true', help='degraded mode for a stage without a sheet: steps 0 and 6 are skipped, the summary says NO SHEET')
    ap.add_argument('--team-incomplete-ok', action='store_true', help='the commander accepts a team profile whose text is not complete (as turn.py: unread rules may apply); the entry check itself reads only the label, the leader skill and the leader portrait')
    ap.add_argument('--replay', action='store_true', help='allow a CLEAR row (the default is only NEW stages)')
    ap.add_argument('--select-team', type=parse_point, metavar='X,Y', help='the point of the team icon in the strip row (read by eye); the only way a team is switched, and the label is checked again after it')
    ap.add_argument('--reading', type=Path, help='a corrected STAGE-INFO.json (needs_look and blocking empty) instead of the walk')
    ap.add_argument('--require-official', action='store_true', help='the official helper is the only acceptable one (a friend or guild copy of the card is never taken; the dialog must show no UID)')
    ap.add_argument('--members-by-eye', action='store_true', help='required: you looked at the team strip yourself (members 2 to 5 are not read by the tool)')
    ap.add_argument('--serial', help='phone serial (default: TOS_SERIAL)')
    ap.add_argument('--capture', choices=('png', 'raw'), default='png', help='work order 98: the kind of screenshot, for the whole run and for the stage reading inside it: png (default) or raw (about twice as fast over USB). Run `stage_info.py --probe` first: it says which one to use. Every input of the entry goes out on a new pair of captures that is at most 1.2 s old')
    ap.add_argument('--gallery', help='card gallery folder (default: the newest phone/datasets/cards-export-*)')
    ap.add_argument('--dry', action='store_true', help='read the stage list and the plan only; send no input at all')
    ap.add_argument('--confirm', action='store_true', help='tap 確定 after every check passed (without it the entry ends with READY)')
    return ap


def main(argv=None, device=None, eyes=None, walk=None, sleep=time.sleep, wait=None):
    helptext.utf8_streams()
    ap = build_parser()
    a = ap.parse_args(argv)
    if not a.no_sheet and not a.plan:
        ap.error('--plan PLAN (or --no-sheet, the degraded mode for a stage without a sheet)')
    marks = [x.strip() for x in a.prefer.split(',') if x.strip()]
    if not marks or any(x not in ('official', 'friend', 'guild') for x in marks):
        ap.error('--prefer takes official, friend, guild (comma list)')
    if not [h for h in a.helper.split(',') if h.strip()]:
        ap.error('--helper needs at least one dialog name')
    if a.dry and a.confirm:
        ap.error('--dry sends no input: not with --confirm')
    if a.out.exists() and any(a.out.iterdir()):   # review 95 M2: one attempt, one folder; no state of an earlier attempt is ever read
        ap.error(f'--out {a.out} is not empty: every attempt needs a new, empty folder')
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / 'frames').mkdir(exist_ok=True)
    pilot = None
    try:
        if eyes is None:
            eyes = Eyes(helper.Gallery.load(a.gallery))
        pilot = EntryPilot(device or SI.AdbDevice(a.serial, a.capture), a.out, eyes, sleep=sleep, settle=0.3, max_actions=40, gap=0.5 if device is None else 0)
        if device is not None:
            pilot.unknown_wait = 0.0
        entry = Entry(a, pilot, eyes, walk=walk, sleep=sleep, wait=wait)
        try:
            return entry.run()
        except Stop as stop:
            print(stop.line)
            with (a.out / 'entry.log').open('a', encoding='utf-8') as f:
                f.write(f'{time.strftime("%H:%M:%S")} {stop.line}\n')
            if pilot.actions and not entry.confirm_sent and re.match(r'STOP step [567] ', stop.line):   # the phone stays on 戰鬥準備: the only way back is the operator's one hand input
                print(HAND_BACK)
            entry.save_state()
            return stop.code
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, RuntimeError, cv2.error) as error:   # a reading that broke: stricter than a traceback, and nothing more is sent
            line = f'STOP step {pilot.step}: internal error {type(error).__name__}: {error}; the last line of taps.log says whether an input was sent before it; expected {pilot.expected}'
            print(line)
            with (a.out / 'entry.log').open('a', encoding='utf-8') as f:
                f.write(f'{time.strftime("%H:%M:%S")} {line}\n')
            entry.save_state()
            return EXIT_STOP
        except SI.StopWalk as stop:   # the Pilot's own stops (never still, a refused input, adb)
            line = f'STOP step {pilot.step}: ' + (stop.line[5:] if stop.line.startswith('STOP ') else stop.line) + f'; expected {pilot.expected}'
            print(line)
            if pilot.actions and not entry.confirm_sent and re.match(r'STOP step [567] ', line):
                print(HAND_BACK)
            with (a.out / 'entry.log').open('a', encoding='utf-8') as f:
                f.write(f'{time.strftime("%H:%M:%S")} {line}\n')
            entry.save_state()
            return {SI.EXIT_NOT_READY: EXIT_NOT_READY, SI.EXIT_LIMIT: EXIT_LIMIT}.get(stop.code, EXIT_STOP)
    except SI.StopWalk as stop:   # the phone is not ready
        print(stop.line)
        return {SI.EXIT_NOT_READY: EXIT_NOT_READY}.get(stop.code, EXIT_STOP)
    except helper.Stop as stop:
        print(f'STOP step 0 gallery: {stop.message}')
        return EXIT_STOP
    except ValueError as error:   # no serial, no adb
        print(f'STOP {error}')
        return EXIT_NOT_READY
    finally:
        if pilot is not None:
            pilot.close()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
