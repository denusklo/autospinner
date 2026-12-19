"""Test support of work order 95: a fake phone for `stage_entry.py` that serves RECORDED frames (the stone run of 2026-12-17) and answers taps and swipes by rules. No device, no adb, no OCR model.

The pixels of a frame come from the local archive (TOS_SHOTS, the main folder's phone/screenshots; the tests skip without it). The words come from fixtures/entry/boxes.json (made by
make_entry_fixtures.py: the OCR boxes without the account and the other players) and are given to the frame as `frame.meta`, which `stage_entry.Eyes` reads instead of running the model.

The fake never makes a frame up: a screen is a list of recorded frames, an input moves to the next screen only where a rule says so (a tap inside a box, a swipe in a box), every other input is
logged as `stray` and changes nothing. `inputs` lists every tap and swipe in the order they arrived (the tests count them: zero inputs after a dialog).
"""
import json
import os
from pathlib import Path

import cv2
import numpy as np

import make_entry_fixtures as MF

HERE = Path(__file__).resolve().parent
BOXES = HERE / 'fixtures' / 'entry' / 'boxes.json'
ROOT = HERE.parents[3]


def shots_dir():
    base = os.environ.get('TOS_SHOTS')
    if base:
        return Path(base)
    try:
        return MF.default_shots()
    except Exception:   # no git, no main folder
        return ROOT / 'phone' / 'screenshots'


def have_archive():
    d = shots_dir() / 'stone-run'
    return d.is_dir() and all((d / rel).is_file() for rel in MF.FRAMES.values())


class MetaFrame(np.ndarray):
    meta = None


_BOXES = None
_IMAGES = {}


def load_frame(name, boxes=None):
    """The recorded frame NAME (a key of make_entry_fixtures.FRAMES) with its sanitized OCR boxes as `.meta`. BOXES overrides the boxes (a test that changes a number or a word).
    The decoded picture is kept for the next test (the fake phone only ever copies it)."""
    global _BOXES
    if _BOXES is None:
        _BOXES = json.loads(BOXES.read_text(encoding='utf-8'))
    if name not in _IMAGES:
        data = (shots_dir() / 'stone-run' / MF.FRAMES[name]).read_bytes()
        _IMAGES[name] = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    frame = _IMAGES[name].view(MetaFrame)
    frame.meta = [list(b) for b in (boxes if boxes is not None else _BOXES[name]['boxes'])]
    return frame


def edit(name, replace):
    """The boxes of frame NAME with texts replaced: REPLACE is {old text: new text} (exact match of a box)."""
    global _BOXES
    if _BOXES is None:
        _BOXES = json.loads(BOXES.read_text(encoding='utf-8'))
    out = []
    for text, score, x, y in _BOXES[name]['boxes']:
        out.append([replace.get(text, text), score, x, y])
    return out


class FakePhone:
    """The device of the entry: `capture()`, `tap(x, y)`, `swipe(x1, y1, x2, y2, ms)` (the interface of stage_info.AdbDevice).

    screens: {name: [frame, ...]}: the frames of a screen in order. A swipe rule with `advance=True` moves to the next frame of the SAME screen (a list that scrolls; the last one stays).
    A screen with `autoplay=True` shows the next frame at every capture (a loading screen that becomes the battle).
    rules: add(screen, kind, box, to, when=None): kind 'tap' or 'swipe'; a tap whose point is inside BOX moves to the screen TO (None: stays and advances the frame).
    """

    def __init__(self, screens, start, autoplay=()):
        self.screens = screens
        self.now = start
        self.idx = {k: 0 for k in screens}
        self.autoplay = set(autoplay)
        self.rules = []
        self.inputs, self.stray, self.captures = [], [], 0
        self.log = []

    def add(self, screen, kind, box, to, when=None, advance=False):
        self.rules.append(dict(screen=screen, kind=kind, box=box, to=to, when=when, advance=advance))
        return self

    def goto(self, screen):
        self.now = screen
        self.idx.setdefault(screen, 0)

    @property
    def frame_index(self):
        return self.idx[self.now]

    def capture(self):
        self.captures += 1
        frames = self.screens[self.now]
        i = min(self.idx[self.now], len(frames) - 1)
        out = frames[i].copy().view(MetaFrame)
        out.meta = frames[i].meta
        if self.now in self.autoplay and self.idx[self.now] < len(frames) - 1:
            self.idx[self.now] += 1
        return out

    def _apply(self, kind, x, y):
        for r in self.rules:
            if r['screen'] != self.now or r['kind'] != kind:
                continue
            x1, y1, x2, y2 = r['box']
            if not (x1 <= x <= x2 and y1 <= y <= y2):
                continue
            if r['when'] is not None and not r['when'](self):
                continue
            if r['advance']:
                self.idx[self.now] = min(self.idx[self.now] + 1, len(self.screens[self.now]) - 1)
            if r['to'] is not None:
                self.goto(r['to'])
            self.log.append(f'{kind} {x},{y}: {r["screen"]} -> {self.now}')
            return True
        return False

    def tap(self, x, y):
        self.inputs.append(('tap', x, y))
        if not self._apply('tap', x, y):
            self.stray.append(('tap', x, y, self.now))

    def swipe(self, x1, y1, x2, y2, ms):
        self.inputs.append(('swipe', x1, y1, x2, y2))
        if not self._apply('swipe', x1, y1):
            self.stray.append(('swipe', x1, y1, self.now))


# ---- the stone run on the fake phone ------------------------------------------------------------------------------------------------------------------------
ROW_WOOD = (300, 1000, 900, 1160)      # the 木 row (NEW) of the stage list: its name line is at y 1062
ROW_WATER = (300, 1590, 900, 1750)     # the 水 row (NEW)
ROW_DARK = (300, 430, 900, 590)        # the 暗 row (CLEAR)
SLOT = (889, 450, 1075, 606)
LIST_ALL = (60, 300, 1020, 2100)
OFFICIAL_ROWS = (300, 1100, 800, 1500)   # the two official 十香 rows of the page s5 (badge y 1111 and 1322)
SELECT = (560, 1440, 800, 1580)
CONFIRM = (760, 2190, 1030, 2280)
TEAM_ICON = (20, 820, 700, 890)


def stone_run(row=ROW_WOOD, after_row='prep_1_29', pages=('helper_s4', 'helper_s5', 'helper_s6'), after_confirm=('loading', 'battle', 'battle', 'battle', 'battle'), dialog='helper_dialog',
              prep_after_select='prep_helper'):
    """The recorded path of the 木 run (team 1-29, official 十香): list -> row -> 戰鬥準備 -> helper list (pages scroll) -> dialog -> 戰鬥準備 with the helper -> (the stage reading) -> 確定 -> battle."""
    screens = {
        'stage_list': [load_frame('stage_list')],
        'prep': [load_frame(after_row)],
        'helper': [load_frame(p) for p in pages],
        'dialog': [load_frame(dialog)],
        'prep_helper': [load_frame(prep_after_select)],
        'prep_info': [load_frame('prep_info')],
        'after': [load_frame(n) for n in after_confirm],
    }
    phone = FakePhone(screens, 'stage_list', autoplay=('after',))
    phone.add('stage_list', 'tap', row, 'prep')
    phone.add('prep', 'tap', SLOT, 'helper')
    phone.add('helper', 'swipe', LIST_ALL, None, advance=True)
    phone.add('helper', 'tap', OFFICIAL_ROWS, 'dialog', when=lambda p: p.frame_index == 1)
    phone.add('dialog', 'tap', SELECT, 'prep_helper')
    phone.add('prep_helper', 'tap', CONFIRM, 'after')
    phone.add('prep_info', 'tap', CONFIRM, 'after')
    phone.add('prep_info', 'tap', (80, 915, 480, 965), 'prep_helper')   # the tab 隊伍資訊
    return phone


# ---- a manual check with the REAL OCR (not a test: the OCR cache must not hold the names of other players, issue #62) ---------------------------------------------------
def real_ocr_run(confirm=True):
    """The good path of the stone run on the fake phone with frames WITHOUT the fixture boxes: the real OCR model and the real card gallery read the recorded pixels (about 30 s). Prints the lines and the inputs.
    Start: `python entry_support.py --real-ocr`."""
    import tempfile

    import helper
    import stage_entry as SE
    import stage_plan as sp

    plain = load_frame

    def no_meta(name, boxes=None):
        f = plain(name, boxes)
        f.meta = None
        return f
    globals()['load_frame'] = no_meta
    try:
        phone = stone_run()
    finally:
        globals()['load_frame'] = plain
    plan = json.loads((sp.PLANS / 'diva-hell.json').read_text(encoding='utf-8-sig'))
    out = Path(tempfile.mkdtemp(prefix='stage-entry-real-ocr-'))

    def walk(out_dir, stage):   # the stage_info.py walk has its own tests: a clean reading stands in
        rows = [dict(label='RANDOM' if n == 1 else 'BOSS' if n == len(plan['waves']) else f'WAVE {n}', enemies=[dict(bars=[dict(skills=[])])]) for n in range(1, len(plan['waves']) + 1)]
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        (Path(out_dir) / 'STAGE-INFO.json').write_text(json.dumps(dict(stage=stage, waves=rows, needs_look=[], blocking=[]), ensure_ascii=False), encoding='utf-8')
        phone.goto('prep_info')
        return 0
    zero = dict(row=0, slot=0, helper_row=0, select=0, swipe=0, tab=0, confirm=0, battle=0, team=0)
    bound = dict(plan, path=['心動之約', '古神遺跡', '遙古獸鳴‧木'], cost=dict(stamina=15, coins=200000, tickets=0))   # the plan is bound to the stage (review 95 M6): a copy with its path and cost
    plan_file = out / 'bound-plan.json'
    plan_file.write_text(json.dumps(bound, ensure_ascii=False), encoding='utf-8')
    out = out / 'run'
    argv = ['--out', str(out), '--stage', '遙古獸鳴‧木', '--stamina', '15', '--fee', '200000', '--team', '1-29', '--helper', HELPER_NAME, '--plan', str(plan_file), '--team-incomplete-ok', '--members-by-eye']
    code = SE.main(argv + (['--confirm'] if confirm else []), device=phone, eyes=SE.Eyes(helper.Gallery.load(None)), walk=walk, sleep=lambda s: None, wait=zero)
    print('exit', code, 'inputs', phone.inputs, 'stray', phone.stray, 'out', out)
    return code


HELPER_NAME = '公主 ‧ 夜刀神十香'

if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    if '--real-ocr' in sys.argv:
        sys.exit(real_ocr_run())
    print(__doc__)
