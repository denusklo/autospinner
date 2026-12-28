"""Test an enemy skill fast in the 召喚師自設關卡 creator (issue #31). EMULATOR ONLY: any serial that is not emulator-NNNN is refused before the first call.

usage (repo root, .venv python; CS = .agents/skills/tos-phone-tour/scripts/custom_stage.py):
  custom_stage.py open                                   city -> creator page -> editor of slot 01
  custom_stage.py set-skill "迷霧" [--detail "10 個位置"] [--wave N]
                                                         replace ALL enemy skills of wave N (default 1) with the named one,
                                                         then save the stage
  custom_stage.py play                                   save if needed, 進入預覽, 確定 -> board on screen (frame board-*.png). From a 戰鬥準備 that it did not open itself: only the one of the free preview
  custom_stage.py leave                                  board -> 離開預覽 -> editor
  custom_stage.py editor                                 picker / 敵人設定 -> back to the editor
  custom_stage.py go "迷霧" [--detail ...] [--wave N]     set-skill + play, prints the total seconds
  custom_stage.py list-skills [--refresh]                print the cached list (local: DATA/fog/skill-list.md); --refresh reads the whole
                                                         picker again (all groups, all icons, every variant; about 30 min)
options: --serial emulator-5554 (default: ANDROID_SERIAL / TOS_SERIAL / emulator-5554), --run DIR (frames + actions.log)
DATA (the cached list, the runs) is phone/screenshots/emulator of this folder (git-ignored).

Rules built in: every tap follows a fresh capture whose OCR (or the tile template / slot pixels) shows the expected label or
state at that place; otherwise the command stops (exit 2) and names the frame. One tap per check. No input to any other device.
The skill name goes into the picker search through the Windows clipboard (the emulator shares it) and KEYCODE_PASTE.
The keyboard is closed with its own OK key before the results are read, in both forms: the big one (OK at y 1426) and the floating bar (y 2194).
Names: the reader loses parts of two names (錮縛 is read as 鋼, 縛 or 鋼縛; 防禦盾 as 防盾), so the cached list has them wrong. NAME_READS knows both: a name from the list works.
The search gets the part before the dash or the number (the game writes 【錮縛 - 技能】, 【光以外弱攻 25%】); the variant is then picked by its whole name and --detail.
Names that the search does not find (seen: 隱) stop with a message; use list-skills to find the group, then set it by hand.
Costs nothing: preview (進入預覽) and saving a slot are free; this tool never presses 發佈 (publish).
Proven live on the emulator on 2026-12-13 and 2026-12-14 (open, set-skill with the floating bar, play, leave, list-skills). NOT proven live: the big keyboard and the names, replayed on the
recorded screens only (test_custom_stage.py).
"""
import argparse, datetime, json, os, re, subprocess as sp, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from opencc import OpenCC  # noqa: E402
from rapidocr_onnxruntime import RapidOCR  # noqa: E402
import adb_seam  # noqa: E402
import ocr as tos_ocr  # noqa: E402  (normalize: NFKC, corrections, t2s, casefold)

DATA = HERE.parents[3] / 'phone' / 'screenshots' / 'emulator'
DEFAULT_RUN = DATA / 'fog' / 'cs-run'
CACHE = DATA / 'fog' / 'skill-list.md'
TILE = HERE / 'fixtures' / 'custom-stage' / 'tile-template.png'   # the empty frame of an icon of the picker
S2T = OpenCC('s2t')
ENV = dict(os.environ, MSYS_NO_PATHCONV='1')
ENGINE = None
T0 = time.time()


class Stop(Exception):
    pass


# ---------------------------------------------------------------- device
class Dev:
    def __init__(self, serial, run):
        if not re.fullmatch(r'emulator-\d+', serial or ''):
            raise SystemExit(f'refused: serial {serial!r} is not an emulator (emulator-NNNN only)')
        self.serial, self.run = serial, Path(run)
        self.run.mkdir(parents=True, exist_ok=True)
        self.n = 0
        self.adb = [*adb_seam.program(), '-s', serial]

    def log(self, msg):
        line = f'{datetime.datetime.now().astimezone().isoformat(timespec="seconds")} | +{time.time() - T0:6.1f}s | {msg}'
        print(line, flush=True)
        with open(self.run / 'actions.log', 'a', encoding='utf-8') as f:
            f.write(line + '\n')

    def cap(self, tag='f'):
        self.n += 1
        path = self.run / f'{datetime.datetime.now():%H%M%S}-{self.n:03d}-{tag}.png'
        data = sp.run(self.adb + ['exec-out', 'screencap', '-p'], capture_output=True, env=ENV, timeout=40).stdout
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
        if img is None or img.shape[:2] != (2340, 1080):
            raise Stop(f'capture failed or wrong size ({None if img is None else img.shape})')
        path.write_bytes(data)
        return Frame(path, img)

    def tap(self, x, y, why):
        self.log(f'tap {x},{y} | {why}')
        sp.run(self.adb + ['shell', 'input', 'tap', str(x), str(y)], env=ENV, timeout=20)

    def swipe(self, x1, y1, x2, y2, ms, why):
        self.log(f'swipe {x1},{y1}->{x2},{y2} {ms}ms | {why}')
        sp.run(self.adb + ['shell', 'input', 'swipe', str(x1), str(y1), str(x2), str(y2), str(ms)], env=ENV, timeout=30)

    def key(self, code, why):
        self.log(f'keyevent {code} | {why}')
        sp.run(self.adb + ['shell', 'input', 'keyevent', str(code)], env=ENV, timeout=20)


def set_clipboard(text):
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', suffix='.txt', delete=False) as f:
        f.write(text)
        name = f.name
    try:
        sp.run(['powershell', '-NoProfile', '-Command',
                f"Set-Clipboard -Value (Get-Content -Raw -Encoding UTF8 '{name}')"], check=True, timeout=30)
    finally:
        os.unlink(name)


# ---------------------------------------------------------------- reading
# OCR slips of the game font seen on this list (simplified, after tos_ocr.normalize): 霧 read as 霖 or 露
OCR_ALIAS = str.maketrans({'霖': '雾', '露': '雾'})


# A name of the game: how the reader gives its first word. All 33 names of the list with 鋼, 縛 or 鋼縛 in front stand under one icon; 防盾 is no name of the game (its search is empty).
NAME_READS = {'錮縛': ('鋼縛', '縛', '鋼', '錮'), '防禦盾': ('防盾',)}


def norm(text):
    return tos_ocr.normalize(text).translate(OCR_ALIAS)


def norm_name(text):
    """norm of a skill name, with the one spelling of NAME_READS."""
    n = norm(text)
    if re.match(r'[【\s]*[-－]', text):   # the whole first word is lost: seen for 錮縛 only, 4 of its 40 variants (a long dash is the 一 of 一步一傷)
        return norm('錮縛') + n
    for true, reads in NAME_READS.items():
        first = next((w for w in map(norm, (true, *reads)) if n.startswith(w)), None)
        if first:
            return norm(true) + n[len(first):]
    return n


def known(name):
    """The reader's slip of this name is in NAME_READS: then the name must fit as a whole, because one character can be another skill (錮縛 - 技能, 錮縛 - 木技能)."""
    return norm_name(name).startswith(tuple(map(norm, NAME_READS)))


def search_text(name):
    """What the search of the picker gets for the skill NAME: the true name up to its dash or its number. The list has `鋼縛-技能` and `防盾50%`, the game `錮縛 - 技能` and `防禦盾 50%`."""
    first = re.split(r'\s*[-－–—\d]', name.strip())[0].strip() or name.strip()
    for true, reads in NAME_READS.items():
        for read in reads:
            if first.startswith(read) and not first.startswith(true):
                return true + first[len(read):]
    return first


def detail_in(detail, text):
    """Fuzzy text match, but every number of the detail must appear as that exact number."""
    nums = re.findall(r'\d+', detail)
    have = re.findall(r'\d+', norm(text))
    return all(n in have for n in nums) and fuzzy_in(re.sub(r'\d+', '', detail), re.sub(r'\d+', '', text))


def fuzzy_in(target, line):
    t, l = norm(target), norm(line)
    if not t:
        return False
    if t in l:
        return True
    budget = max(1, len(t) // 4) if len(t) >= 3 else 0
    if not budget or len(l) + budget < len(t):
        return False
    prev = [0] * (len(l) + 1)
    for i, a in enumerate(t, 1):
        row = [i]
        for j, b in enumerate(l, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (a != b)))
        prev = row
    return min(prev) <= budget


class Frame:
    def __init__(self, path, img):
        self.path, self.img = path, img
        self._boxes = None
        self._regions = {}

    @property
    def boxes(self):
        global ENGINE
        if self._boxes is None:
            if ENGINE is None:
                ENGINE = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)
            res, _ = ENGINE(self.img)
            self._boxes = []
            for quad, text, score in (res or []):
                xs, ys = [p[0] for p in quad], [p[1] for p in quad]
                self._boxes.append(dict(text=text, x=(min(xs) + max(xs)) / 2, y=(min(ys) + max(ys)) / 2,
                                        x1=min(xs), y1=min(ys), x2=max(xs), y2=max(ys), score=float(score)))
        return self._boxes

    def region_boxes(self, region):
        """OCR of one crop (much faster than the whole frame on a busy PC); boxes in screen coordinates."""
        global ENGINE
        if self._boxes is not None:
            return [b for b in self._boxes if region[0] <= b['x'] <= region[2] and region[1] <= b['y'] <= region[3]]
        key = tuple(region)
        if key not in self._regions:
            if ENGINE is None:
                ENGINE = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)
            x1, y1, x2, y2 = region
            res, _ = ENGINE(self.img[y1:y2, x1:x2])
            out = []
            for quad, text, score in (res or []):
                xs, ys = [p[0] + x1 for p in quad], [p[1] + y1 for p in quad]
                out.append(dict(text=text, x=(min(xs) + max(xs)) / 2, y=(min(ys) + max(ys)) / 2,
                                x1=min(xs), y1=min(ys), x2=max(xs), y2=max(ys), score=float(score)))
            self._regions[key] = out
        return self._regions[key]

    def find(self, label, region=None):
        """Box whose text holds `label` (fuzzy; a tuple = any of them) with its centre inside region (x1,y1,x2,y2)."""
        if isinstance(label, tuple):
            return next((b for l in label for b in [self.find(l, region)] if b), None)
        for b in (self.region_boxes(region) if region else self.boxes):
            if fuzzy_in(label, b['text']):
                return b
        return None

    def gray(self):
        return cv2.cvtColor(self.img, cv2.COLOR_BGR2GRAY)


STATES = {  # all labels must be present; a tuple = any one of them (OCR slips)
    'board': [('離開預覽', '離開'), '重置技能'],
    'battle_prep': [('戰鬥準備', '關卡資訊', 'DEFAULT TEAM'), '確定'],
    'saved': ['存檔成功'],
    'enemy': ['PHASE', ('攻擊力', '生命力', '技能CD', '複製至剪貼板')],
    'picker': [('技能名稱', '選擇敵人技能', '擇敵人技能')],
    'editor': ['角色剪貼板', '另存新檔'],
    'slot_dialog': ['開始編輯'],
    'creator': ['創作者頁'],
    'hall': ['自設關卡', ('瀏覽關卡', '召喚師訓練所')],
    'events': ['大型活動', '古神遺跡'],
    'event_map': ['古神遺跡', '活動技能'],
    'city': ['心動之約', 'BATTLE'],
}


FAST = {  # the states the tool waits for, each label checked in its own small crop
    'board': [(('離開預覽', '離開'), (0, 180, 340, 320)), ('重置技能', (280, 2120, 800, 2260))],
    'battle_prep': [(('關卡資訊', '戰鬥準備', 'DEFAULT TEAM'), (0, 180, 1080, 1100)), ('確定', (680, 2150, 1080, 2320))],
    'saved': [('存檔成功', (250, 1120, 830, 1280))],
    'enemy': [('PHASE', (20, 380, 320, 1340)), (('攻擊力', '生命力', '技能CD'), (80, 760, 420, 1950))],
    'picker': [(('技能名稱', '選擇敵人技能', '擇敵人技能', '選人技能'), (0, 300, 1080, 1360))],
    'editor': [('角色剪貼板', (20, 1580, 460, 1690)), ('另存新檔', (500, 1770, 820, 1870))],
}


# Issue #203 (review of group H, L2): the 戰鬥準備 of a REAL stage has the same title, the same tabs and the same 確定, and there 確定 starts the battle and takes stamina. The one of the free preview has the label
# DEFAULT TEAM over the team and no name on the black flag beside 確定. Both are asked: a story stage with a fixed team has DEFAULT TEAM too (story-1217/s10.png). Measured on the flag: 2,057 recorded pictures of real stages have 1,009 pixels or more over gray 90 there, the 155 pictures of the free
# stage of the phone and the 40 previews of the emulator have 80 at most.
FLAG = (150, 2098, 560, 2134)   # x1, y1, x2, y2 on the 1080x2340 screen
FLAG_NAME = 300


def is_preview(fr):
    """True when the 戰鬥準備 on FR is the one of the free preview: DEFAULT TEAM, and no name of a stage on the flag. Any doubt is False."""
    if fr.img is None or fr.img.shape[:2] != (2340, 1080) or not fr.find('DEFAULT TEAM', (0, 180, 1080, 1100)):
        return False
    x1, y1, x2, y2 = FLAG
    return int((cv2.cvtColor(fr.img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY) > 90).sum()) <= FLAG_NAME


def is_state(fr, name):
    if name not in FAST:
        return state_of(fr) == name
    if name == 'picker' and fr.find('PHASE', (20, 380, 320, 1340)):
        return False   # 敵人設定 also shows "敵人技能"
    if not all(fr.find(l, r) for l, r in FAST[name]):
        return False
    return not fr.find(('載入中', '保持網絡'), (60, 880, 1020, 1300))   # loading dialog over the screen


def state_of(fr):
    for name, labels in STATES.items():
        if all(any(fr.find(x) for x in (l if isinstance(l, tuple) else (l,))) for l in labels):
            return name
    return 'unknown'


def wait_state(dev, want, timeout, tag):
    """Capture until the screen is in one of the states `want`. Returns the frame."""
    want = [want] if isinstance(want, str) else want
    end = time.time() + timeout
    while True:
        fr = dev.cap(tag)
        if any(is_state(fr, w) for w in want):
            return fr
        if time.time() > end:
            raise Stop(f'expected {want}, saw {state_of(fr)} ({fr.path.name})')
        time.sleep(1.0)


def tap_label(dev, fr, label, region, xy=None, why=''):
    b = fr.find(label, region)
    if not b:
        raise Stop(f'label {label!r} not found in {region} on {fr.path.name}; no tap')
    x, y = xy if xy else (int(b['x']), int(b['y']))
    dev.tap(x, y, f'{why or label} (OCR "{b["text"]}" at {int(b["x"])},{int(b["y"])})')


# ---------------------------------------------------------------- tiles (picker grid / list icons)
_TILE = None


def tile_template():
    global _TILE
    if _TILE is None:
        t = cv2.imread(str(TILE), cv2.IMREAD_GRAYSCALE)
        if t is None:
            raise Stop(f'{TILE.name} missing')
        m = np.full_like(t, 255)
        m[14:-14, 14:-14] = 0
        _TILE = (t, m)
    return _TILE


def find_tiles(fr, thr=0.97, xs=(103, 314, 525, 736, 947)):
    t, m = tile_template()
    h, w = t.shape
    r = cv2.matchTemplate(fr.gray(), t, cv2.TM_CCORR_NORMED, mask=m)
    r = np.nan_to_num(r)
    out = []
    while True:
        _, mx, _, (x, y) = cv2.minMaxLoc(r)
        if mx < thr:
            break
        cx, cy = x + w // 2, y + h // 2
        if any(abs(cx - c) < 25 for c in xs):
            out.append((cx, cy))
        r[max(0, y - 60):y + 60, max(0, x - 60):x + 60] = 0
    return sorted(out, key=lambda p: (p[1], p[0]))


def list_cards(fr):
    return find_tiles(fr, thr=0.93, xs=(138,))


# ---------------------------------------------------------------- editor helpers
PICKER_TITLE = ('選擇敵人技能', '選人技能', '擇敵人技')


def title_y(fr, label):
    labels = PICKER_TITLE if label == '選擇敵人技能' else (label,)
    b = None
    for region in ((200, 300, 880, 430), (200, 1130, 880, 1260), (200, 150, 880, 1400)):  # expanded, collapsed, moving
        b = next((b for l in labels for b in [fr.find(l, region)] if b), None)
        if b:
            break
    if not b:
        raise Stop(f'title {label!r} not found on {fr.path.name}')
    return int(b['y'])


def expanded(dev, fr, label, state):
    """Panel 敵人設定 / 選擇敵人技能: make sure it is expanded (title near the top). Returns (frame, title_y)."""
    ty = title_y(fr, label)
    if ty > 900:
        dev.tap(540, ty - 87, f'expand panel ({label} at y {ty})')
        last = None
        for _ in range(8):
            time.sleep(0.5)
            fr = wait_state(dev, state, 10, 'expand')
            ty = title_y(fr, label)
            if ty < 400 and last is not None and abs(ty - last) <= 4:
                break   # expanded and no longer moving
            last = ty
        else:
            raise Stop(f'panel did not expand ({fr.path.name})')
    elif ty > 400:
        raise Stop(f'panel title at y {ty}: moving? ({fr.path.name})')
    return fr, ty


SLOT_X = (353, 478, 602, 727, 852)


def slot_filled(fr, ty):
    g = fr.gray().astype(float)
    y = ty + 316
    return [g[y - 40:y + 40, x - 40:x + 40].mean() > 30 for x in SLOT_X]


def read_wave(fr):
    line = ' '.join(b['text'] for b in sorted(fr.region_boxes((300, 200, 800, 290)), key=lambda b: b['x']))
    m = re.search(r'WAVE\s*(\d)\s*/\s*(\d)', line.upper())
    if not m:
        raise Stop(f'cannot read WAVE n/m on {fr.path.name}')
    return int(m[1]), int(m[2])


def save(dev, fr):
    if not fr.find('尚有未儲存的變更', (0, 1700, 700, 1900)):
        dev.log('save: nothing to save (no 尚有未儲存的變更)')
        return fr
    tap_label(dev, fr, ('儲存', '存'), (700, 1760, 1060, 1880), why='儲存')
    fr = wait_state(dev, 'saved', 20, 'saved')
    tap_label(dev, fr, '確定', (300, 1260, 780, 1420), why='確定 after 存檔成功')
    end = time.time() + 20
    while True:   # the 存檔成功 dialog fades out over the editor: wait until it is gone
        fr = wait_state(dev, 'editor', 15, 'editor')
        if not is_state(fr, 'saved'):
            break
        if time.time() > end:
            raise Stop(f'存檔成功 dialog does not close ({fr.path.name})')
        time.sleep(0.5)
    if fr.find('尚有未儲存的變更', (0, 1700, 700, 1900)):
        raise Stop(f'still unsaved after save ({fr.path.name})')
    dev.log('saved (存檔成功)')
    return fr


# ---------------------------------------------------------------- commands
def cmd_open(dev, a):
    fr = dev.cap('open')
    st = state_of(fr)
    dev.log(f'open: start state {st}')
    steps = [  # state, label, region, tap point (None = label centre), next state(s), wait
        ('city', '心動之約', (380, 1690, 760, 1860), (562, 1778), 'event_map', 25),
        ('event_map', '古神遺跡', (0, 2150, 280, 2340), (108, 2236), 'events', 25),
        ('events', '大型活動', (250, 580, 540, 700), (390, 636), 'events_big', 15),
        ('events_big', '召喚師自設關卡', (250, 1570, 830, 1710), (540, 1640), 'hall', 25),
        ('hall', '自設關卡', (20, 1900, 340, 2000), (180, 1850), 'creator', 25),
        ('creator', '存檔', (40, 700, 220, 900), (600, 830), 'slot_dialog', 15),
        ('slot_dialog', '開始編輯', (150, 1370, 500, 1480), (331, 1423), 'editor', 30),
    ]
    order = [s[0] for s in steps]
    if st == 'editor':
        dev.log('open: already in the editor')
        return fr
    if st == 'events' and fr.find('召喚師自設關卡'):
        st = 'events_big'
    if st not in order:
        raise Stop(f'open: start screen {st} is not on the route ({fr.path.name}); go to the city first')
    for state, label, region, xy, nxt, wait in steps[order.index(st):]:
        end = time.time() + 15
        while not fr.find(label, region) and time.time() < end:   # the page may still be drawing
            time.sleep(1.0)
            fr = dev.cap(state)
        tap_label(dev, fr, label, region, xy, why=f'{state}: {label}')
        if nxt == 'events_big':
            end = time.time() + wait
            while True:
                time.sleep(1.5)
                fr = dev.cap('events')
                if fr.find('召喚師自設關卡', (250, 1570, 830, 1710)):
                    break
                if time.time() > end:
                    raise Stop(f'大型活動 list not shown ({fr.path.name})')
        else:
            time.sleep(1.5)
            fr = wait_state(dev, nxt, wait, nxt)
    dev.log('open: editor of slot 01 is on screen')
    return fr


def goto_wave(dev, fr, wave):
    for _ in range(8):
        n, total = read_wave(fr)
        if not 1 <= wave <= total:
            raise Stop(f'wave {wave} not in 1..{total}')
        if n == wave:
            return fr
        x = 300 if n > wave else 735
        dev.tap(x, 250, f'wave arrow ({n} -> {wave}, WAVE seen on {fr.path.name})')
        time.sleep(1.0)
        fr = wait_state(dev, 'editor', 10, 'wave')
    raise Stop('could not reach the wave')


def open_enemy(dev, fr):
    if not fr.find('CD', (300, 380, 780, 560)):
        raise Stop(f'no enemy CD label above the centre enemy on {fr.path.name}')
    dev.tap(540, 720, 'centre enemy (CD label seen)')
    time.sleep(0.8)
    return stable_panel(dev, wait_state(dev, 'enemy', 10, 'enemy'), '敵人設定', 'enemy')


REST_Y = (352, 365, 1183, 1198)   # title y of the expanded / collapsed panels (enemy, picker) at rest


def stable_panel(dev, fr, label, state):
    """The panel (collapsed or expanded) must stand still: the title at the same y on two captures."""
    ty = title_y(fr, label)
    if any(abs(ty - rest) <= 6 for rest in REST_Y):
        return fr, ty   # at a rest position: the slide-in moves only one way, so it has arrived
    for _ in range(6):
        time.sleep(0.4)
        fr2 = wait_state(dev, state, 10, state)
        ty2 = title_y(fr2, label)
        if abs(ty2 - ty) <= 4:
            return fr2, ty2
        fr, ty = fr2, ty2
    raise Stop(f'panel still moving ({fr.path.name})')


def popup_name(fr, slot_y):
    """The 【name】 line of a skill detail popup under a slot (crop OCR)."""
    boxes = fr.region_boxes((30, slot_y + 40, 720, slot_y + 330))
    b = next((b for b in boxes if '【' in b['text'] or '】' in b['text']), None)
    desc = ' '.join(S2T.convert(x['text']) for x in boxes if b and 0 < x['y'] - b['y'] < 200)
    return b, desc


def clear_slots(dev, fr, ty):
    for _ in range(6):
        filled = slot_filled(fr, ty)
        if not any(filled):
            return fr
        i = filled.index(True)
        x, y = SLOT_X[i], ty + 316
        dev.tap(x, y, f'skill slot {i + 1} (filled by pixels)')
        time.sleep(0.8)
        fr = dev.cap('slot')
        b, _ = popup_name(fr, y)
        if not b:
            raise Stop(f'skill detail of slot {i + 1} not shown ({fr.path.name})')
        dev.log(f'removing slot {i + 1}: {b["text"]}')
        # the trash icon sits above the slot; check it by pixels (round, light rim) before the tap
        g = fr.gray().astype(float)
        if g[y - 127 - 25:y - 127 + 25, x - 25:x + 25].mean() < 40:
            raise Stop(f'trash icon not seen above slot {i + 1} ({fr.path.name})')
        dev.tap(x, y - 127, f'trash of slot {i + 1}')
        time.sleep(0.6)
        fr = wait_state(dev, 'enemy', 10, 'enemy')
        ty = title_y(fr, '敵人設定')
    raise Stop('slots did not clear')


def parse_list(fr, final=False):
    """Entries (name, desc, y, x) of the variant list on screen, top to bottom, read by card geometry: every card has an
    icon tile at x 138 (template); its name line is about 54 px above the icon centre, its description runs down to the
    next card's name. A card without a visible icon, or the last card whose end is not on screen (unless `final`), is
    left out (it is read on another scroll position)."""
    cards = [y for _, y in list_cards(fr)]
    boxes = sorted([b for b in fr.boxes if b['x1'] > 230 and 450 < b['y'] < 2200], key=lambda b: (b['y'], b['x']))
    out = []
    for i, cy in enumerate(cards):
        top = cy - 95
        end = cards[i + 1] - 95 if i + 1 < len(cards) else 2200
        name = [b for b in boxes if top <= b['y'] < cy - 20]
        # a name line of a card whose icon is not detected (cut at the screen edge) also ends the description
        nxt = [b['y'] for b in boxes if cy - 20 <= b['y'] < end and b['text'].lstrip().startswith('【')]
        end = min([end] + nxt)
        desc = [b for b in boxes if cy - 20 <= b['y'] < end]
        if not name:
            continue
        if i + 1 == len(cards) and not final and (not desc or desc[-1]['y'] > 2080):
            continue
        n = name[0]
        text = ' '.join(S2T.convert(b['text']) for b in desc).replace('•', '').replace('·', '').strip()
        out.append(dict(name=S2T.convert(n['text']).strip('【】[] '), desc=text, y=int(n['y']), x=int(n['x'])))
    return out


def name_match(target, name):
    """Exact name, or the name with a variant suffix (凍結之光 matches 凍結之光 - 符石轉光). OCR slips: 1 char per 4."""
    t, n = norm_name(target), norm_name(name)
    if n == t or n.startswith(t):
        return True
    return not known(target) and len(t) >= 4 and fuzzy_in(target, name[:len(target) + 1]) and abs(len(n) - len(t)) <= 1


def settle(dev, fr, tag):
    """Capture again until the panel content stands still (same strip on two captures) or 5 tries."""
    for _ in range(5):
        time.sleep(0.4)
        nf = dev.cap(tag)
        sh = strip_shift(fr, nf)
        if sh is not None and abs(sh) <= 2 and np.abs(fr.gray()[600:2100:8, ::8].astype(int)
                                                    - nf.gray()[600:2100:8, ::8].astype(int)).mean() < 4:
            return nf
        fr = nf
    return fr


def list_top(dev, fr, ty=365):
    """A variant list can open at the scroll position of the list before: fling it to the top until it stops moving.
    The fling starts inside the panel (ty = title y of the picker)."""
    for _ in range(6):
        dev.swipe(540, ty + 330, 540, 2150, 150, 'variant list to the top')
        time.sleep(0.8)
        nf = dev.cap('list')
        sh = strip_shift(fr, nf)
        fr = nf
        if sh is not None and abs(sh) < 15:
            break
    return fr


def scroll_list(dev, why, dist=600):
    dev.swipe(540, 1900, 540, 1900 - dist, 1200 + dist, why)
    time.sleep(1.2)


def pick_from_list(dev, fr, name, detail):
    seen, final = [], False   # the end of the list is known only when a scroll no longer moves it
    for page in range(30):
        entries = parse_list(fr, final=final)
        for e in entries:
            if not any(norm(e['name'] + e['desc']) == norm(n + d) for n, d in seen):
                seen.append((e['name'], e['desc']))
        match = [e for e in entries if name_match(name, e['name'])]
        if detail:
            match = [e for e in match if detail_in(detail, e['desc'])]
        if match and not detail:
            variants = {norm(n + d): (n, d) for n, d in seen if name_match(name, n)}
            if len(variants) > 1:
                raise Stop('several variants: ' + ' | '.join(f'{n}: {d}' for n, d in variants.values()) +
                           ' -> give --detail TEXT')
        visible = [e for e in match if 450 < e['y'] < 2050]
        if visible:
            e = visible[0]
            dev.tap(e['x'], e['y'] + 40, f'list entry 【{e["name"]}】 {e["desc"]} (OCR on {fr.path.name})')
            return e
        if final:
            break
        prev = fr
        scroll_list(dev, 'variant list down')
        fr = dev.cap('list')
        sh = strip_shift(prev, fr)
        final = sh is not None and sh < 15
    raise Stop(f'skill {name!r} {detail or ""} not in the list; seen: ' + ' | '.join(f'{n}: {d}' for n, d in seen))


KEYBOARD_OK = ((850, 1340, 1080, 1500), (850, 2100, 1080, 2290))   # the OK key: of the big keyboard, of the floating bar


def keyboard_ok(fr):
    """The OK key of the keyboard on the screen, or None: no keyboard is open."""
    return next((b for b in (fr.find('OK', region) for region in KEYBOARD_OK) if b), None)


def close_keyboard(dev, fr, tag):
    """The keyboard covers the results of the search and the panel: close it with its OK key. Returns a frame without it."""
    for _ in range(3):
        ok = keyboard_ok(fr)
        if not ok:
            return fr
        dev.tap(int(ok['x']), int(ok['y']), 'keyboard OK (close the keyboard)')
        time.sleep(1.2)
        fr = dev.cap(tag)
    if keyboard_ok(fr):
        raise Stop(f'the keyboard does not close ({fr.path.name})')
    return fr


def to_editor(dev, fr):
    """From the picker or 敵人設定 (a skill detail may be open) back to the editor; checked by OCR each step."""
    for _ in range(5):
        fr = close_keyboard(dev, fr, 'back')
        st = next((x for x in ('editor', 'enemy', 'picker') if is_state(fr, x)), 'unknown')
        if st == 'editor':
            return fr
        if st == 'picker':
            ty = title_y(fr, '選擇敵人技能')
        elif st == 'enemy':
            ty = title_y(fr, '敵人設定')
            if any('【' in b['text'] for b in fr.boxes):
                dev.tap(900, ty + 700, 'close a skill detail (empty panel area)')
                time.sleep(1.2)
                fr = dev.cap('back')
                continue
        else:
            raise Stop(f'cannot go back to the editor from this screen ({fr.path.name})')
        dev.tap(67, ty - 15, f'back arrow ({st})')
        time.sleep(1.2)
        fr = dev.cap('back')
    return fr


def cmd_set_skill(dev, a, fr=None):
    t = time.time()
    fr = fr or dev.cap('set')
    if not is_state(fr, 'editor'):
        fr = to_editor(dev, fr)
    if not is_state(fr, 'editor'):
        raise Stop(f'set-skill needs the editor on screen (saw {state_of(fr)}, {fr.path.name}); run open')
    fr = goto_wave(dev, fr, a.wave)
    fr, ty = open_enemy(dev, fr)
    fr = clear_slots(dev, fr, ty)
    ty = title_y(fr, '敵人設定')
    if any(slot_filled(fr, ty)):
        raise Stop('a slot is still filled')
    dev.tap(SLOT_X[0], ty + 316, 'empty skill slot 1 (pixels: empty)')
    time.sleep(0.6)
    fr = wait_state(dev, 'picker', 10, 'picker')
    fr, ty = stable_panel(dev, fr, '選擇敵人技能', 'picker')
    sy = ty + 98
    dev.tap(845, sy, 'clear search (x)')
    time.sleep(0.6)
    text = search_text(a.name)
    set_clipboard(text)
    dev.tap(400, sy, 'search box')
    time.sleep(1.5)
    dev.key(279, f'paste "{text}"')
    time.sleep(0.5)
    fr = dev.cap('paste')
    region = (120, sy - 60, 900, sy + 60)
    if fr.find(text, region):
        dev.log('search box shows the name (OCR)')
    elif fr.find(text, (0, 2110, 850, 2290)):
        dev.log('keyboard input line shows the name (OCR; the floating keyboard bar covers the search box)')
    elif len(norm(text)) < 3 and not fr.find('技能名稱', region) and \
            any(region[0] <= b['x'] <= region[2] and region[1] <= b['y'] <= region[3] for b in fr.boxes):
        dev.log('search box holds text, placeholder gone (short name: OCR cannot confirm the characters)')
    else:
        raise Stop(f'search box does not show {text!r} ({fr.path.name})')
    closed = close_keyboard(dev, fr, 'results')
    fr = dev.cap('results') if closed is fr else closed
    cards = list_cards(fr)
    if not cards:
        tiles = [p for p in find_tiles(fr) if p[1] > sy + 60]
        if not tiles:
            empty = ' (the game says that the list is empty)' if fr.find('此列表沒有內容', (250, 1500, 830, 2000)) else ''
            raise Stop(f'search {text!r}: no result{empty} ({fr.path.name})')
        dev.tap(*tiles[0], f'result icon 1 of {len(tiles)} (tile template)')
        time.sleep(1.5)
        fr = dev.cap('list')
    if len(list_cards(fr)) >= (4 if ty < 900 else 3):
        fr = list_top(dev, fr, ty)
    e = pick_from_list(dev, fr, a.name, a.detail)
    time.sleep(1.2)
    fr = wait_state(dev, 'enemy', 10, 'enemy')
    ty = title_y(fr, '敵人設定')
    if not slot_filled(fr, ty)[0]:
        raise Stop(f'slot 1 still empty after the pick ({fr.path.name})')
    dev.tap(SLOT_X[0], ty + 316, 'slot 1: show the detail to verify')
    time.sleep(0.8)
    fr = dev.cap('verify')
    b, desc = popup_name(fr, ty + 316)
    if not b or not (name_match(a.name, b['text']) or not known(a.name) and fuzzy_in(a.name, b['text'])) or (a.detail and not detail_in(a.detail, desc)):
        raise Stop(f'slot 1 shows {b and b["text"]!r} {desc!r}, not {a.name!r} {a.detail or ""} ({fr.path.name})')
    dev.log(f'slot 1 = {S2T.convert(b["text"])} {desc}')
    dev.tap(900, ty + 700, 'close the detail (empty panel area)')
    time.sleep(0.8)
    fr = wait_state(dev, 'enemy', 10, 'enemy')
    ty = title_y(fr, '敵人設定')
    dev.tap(67, ty - 15, 'back arrow of 敵人設定')
    time.sleep(1.0)
    fr = wait_state(dev, 'editor', 10, 'editor')
    if not a.no_save:
        fr = save(dev, fr)
    dev.log(f'set-skill done in {time.time() - t:.1f}s')
    return fr


def cmd_play(dev, a, fr=None):
    t = time.time()
    fr = fr or dev.cap('play')
    st = next((x for x in ('editor', 'board', 'battle_prep') if is_state(fr, x)), None)
    if st == 'board':
        dev.log('play: board already on screen')
        return fr
    if st is None:
        raise Stop(f'play needs the editor (saw {state_of(fr)}, {fr.path.name})')
    if st == 'battle_prep' and not is_preview(fr):   # issue #203: this command did not open it, so it can be the one of a real stage
        raise Stop(f'this 戰鬥準備 is not the one of the free preview (DEFAULT TEAM and an empty flag): on a real stage 確定 starts the battle and takes stamina. No tap. Go back by hand, then `open` and `play` ({fr.path.name})')
    if st == 'editor':
        if not a.no_save:
            fr = save(dev, fr)
        tap_label(dev, fr, '進入', (0, 180, 320, 320), (144, 252), why='進入預覽')
        time.sleep(3)
        fr = wait_state(dev, 'battle_prep', 40, 'prep')
    tap_label(dev, fr, '確定', (700, 2150, 1060, 2320), why='確定 on 戰鬥準備 (preview, no cost)')
    time.sleep(8)
    fr = wait_state(dev, 'board', 120, 'board')
    out = dev.run / f'board-{datetime.datetime.now():%H%M%S}.png'
    out.write_bytes(fr.path.read_bytes())
    dev.log(f'play: board on screen in {time.time() - t:.1f}s -> {out.name}')
    return fr


def cmd_leave(dev, a, fr=None):
    fr = fr or dev.cap('leave')
    if not is_state(fr, 'board'):
        raise Stop(f'leave needs the preview board (saw {state_of(fr)}, {fr.path.name})')
    tap_label(dev, fr, '離開', (0, 180, 320, 320), (130, 240), why='離開預覽')
    time.sleep(3)
    fr = wait_state(dev, 'editor', 60, 'editor')
    dev.log('leave: editor on screen')
    return fr


def cmd_go(dev, a):
    t = time.time()
    fr = dev.cap('go')
    if is_state(fr, 'board'):
        fr = cmd_leave(dev, a, fr)
    fr = cmd_set_skill(dev, a, fr)
    cmd_play(dev, a, fr)
    dev.log(f'GO "{a.name}" {a.detail or ""}: {time.time() - t:.1f}s from request to board')


# ---------------------------------------------------------------- list-skills
def strip_shift(prev, cur):
    """Vertical scroll in px between two grid frames (content moved up by the result)."""
    a = prev.gray()[1700:1900, 0:1080]   # inside the list in both panel sizes
    r = cv2.matchTemplate(cur.gray()[400:2200, 0:1080], a, cv2.TM_CCOEFF_NORMED)
    _, mx, _, (x, y) = cv2.minMaxLoc(r)
    return (1700 - (400 + y)) if mx > 0.9 else None


def headers(fr):
    return [(int(b['y']), S2T.convert(b['text'])) for b in fr.boxes
            if 380 < b['x'] < 700 and b['x2'] - b['x1'] < 400 and not re.search(r'[0-9A-Za-z]', b['text'])
            and len(b['text']) <= 6 and b['y'] > 420]


def merged(entries):
    """One row per variant: OCR reads of the same card on two scroll positions differ a little; keep the longer."""
    import difflib
    out = []
    for n, d in entries:
        for i, (n2, d2) in enumerate(out):
            if norm(n) == norm(n2) and re.findall(r'\d+', d) == re.findall(r'\d+', d2) and difflib.SequenceMatcher(None, norm(d), norm(d2)).ratio() > 0.85:
                if len(d) > len(d2):
                    out[i] = (n, d)
                break
        else:
            out.append((n, d))
    return out


MD_FIX = {'隻能': '只能', '撃': '擊', '攻擎': '攻擊', '連擎': '連擊', '反擎': '反擊', '雾': '霧'}  # OCR / s2t slips


def fix_text(t):
    for a, b in MD_FIX.items():
        t = t.replace(a, b)
    return t


def write_md(data):
    lines = ['# Enemy skill list of the 召喚師自設關卡 creator (選擇敵人技能)', '',
             f'Read {datetime.date.today()} on the emulator by `custom_stage.py list-skills --refresh`: every icon of the '
             'grid tapped, its variant list read by OCR (RapidOCR; simplified output converted with OpenCC s2t). OCR '
             'slips stay in the text: the game font often loses 敵 (read "對人造成傷害" = 對敵人造成傷害) and reads 霧 as 霖; '
             f'fixed in the table only: {", ".join(a + " > " + b for a, b in MD_FIX.items())}; '
             'check the frame before you trust a word. One row per variant; `icon` = grid position (x, y from the top '
             'of the grid; the order of the picker).', '',
             '| Group | Icon | Name | Description | Frame |', '|---|---|---|---|---|']
    total = 0
    for d in data:
        rows = merged(d['entries']) or [('?', 'no entry read')]
        total += len(rows)
        grp = {'人效果': '敵人效果', '符石狀': '符石狀態', '視覺阻': '視覺阻礙'}.get(d['group'], d['group'])
        grp = grp.replace('狀熊', '狀態')
        for n, desc in rows:
            lines.append(f"| {grp} | {d['icon']} | {fix_text(n)} | {fix_text(desc).replace('|', '/')} | {d['frame']} |")
    lines[2] += f' Total: {total} variants of {len(data)} icons.'
    old = CACHE.read_text(encoding='utf-8') if CACHE.exists() else ''
    keep = old[old.find('## Search 霧'):] if '## Search 霧' in old else ''
    CACHE.write_text(chr(10).join(lines) + chr(10) * 2 + keep, encoding='utf-8')


def cmd_list(dev, a):
    if a.from_json:
        write_md(json.loads(Path(a.from_json).read_text(encoding='utf-8')))
        dev.log(f'skill-list.md rebuilt from {a.from_json}')
        return
    if not a.refresh:
        if CACHE.exists():
            print(CACHE.read_text(encoding='utf-8'))
            return
        raise Stop(f'no cache {CACHE}; use --refresh')
    fr = dev.cap('list')
    if state_of(fr) in ('editor', 'enemy'):
        if state_of(fr) == 'editor':
            fr, ty = open_enemy(dev, fr)
        else:
            fr, ty = expanded(dev, fr, '敵人設定', 'enemy')
        # a skill in a slot hides every skill that is 不相容 with it (the icon only shows a red note): clear them
        fr = clear_slots(dev, fr, ty)
        ty = title_y(fr, '敵人設定')
        filled = slot_filled(fr, ty)
        if all(filled):
            raise Stop('no empty skill slot to open the picker')
        i = filled.index(False)
        dev.tap(SLOT_X[i], ty + 316, f'empty slot {i + 1} opens the picker (nothing is picked)')
        time.sleep(1)
        fr = wait_state(dev, 'picker', 10, 'picker')
    if state_of(fr) != 'picker':
        raise Stop(f'list-skills needs the editor or the picker ({fr.path.name})')
    fr, ty = expanded(dev, fr, '選擇敵人技能', 'picker')
    if not find_tiles(fr) and list_cards(fr):
        dev.tap(67, ty - 17, 'variant list open: back to the grid')
        time.sleep(1.2)
        fr = dev.cap('grid')
    sy = ty + 98
    dev.tap(845, sy, 'clear search (x)')
    time.sleep(0.8)
    for _ in range(4):
        dev.swipe(540, 700, 540, 2100, 200, 'grid to top')
    time.sleep(1.5)
    fr = settle(dev, dev.cap('grid'), 'grid')
    top, bottom = sy + 120, 2150
    offset, done, group, rows = 0, set(), '?', []
    data = []
    jpath = dev.run / 'skill-list.json'
    if a.resume and jpath.exists():
        data = json.loads(jpath.read_text(encoding='utf-8'))
        for d in data:
            x, y = map(int, d['icon'].split(','))
            done.add((x, round(y / 40)))
        dev.log(f'resume: {len(data)} icons already read ({jpath})')
    for page in range(40):
        hs = headers(fr)
        tiles = [p for p in find_tiles(fr) if top <= p[1] - 85 and p[1] + 85 <= bottom]
        for (x, y) in tiles:
            key = (x, round((y + offset) / 40))
            if key in done or any(k[0] == x and abs(k[1] - key[1]) <= 1 for k in done):
                continue
            done.add(key)
            g = [h for h in hs if h[0] < y]
            grp = g[-1][1] if g else group
            before = fr
            dev.tap(x, y, f'icon at {x},{y} (abs {y + offset}) group {grp}')
            time.sleep(1.3)
            lf = settle(dev, dev.cap('icon'), 'icon')
            if not list_cards(lf):
                note = ' '.join(S2T.convert(b['text']) for b in lf.region_boxes((0, 300, 1080, 2200))
                                if '相容' in b['text'] or '無法' in b['text'] or '无法' in b['text'])
                data.append(dict(group=grp, icon=f'{x},{y + offset}', frame=lf.path.name,
                                 entries=[('(no list)', note or 'the icon opened no list')]))
                jpath.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
                dev.log(f'icon {grp} {x},{y + offset}: no list ({note})')
                fr = settle(dev, lf, 'grid')
                continue
            lf = settle(dev, list_top(dev, lf), 'icon')
            seen = []
            for _ in range(30):
                short = len(list_cards(lf)) < 4
                new = [e for e in parse_list(lf, final=short)
                       if not any(norm(e['name'] + e['desc']) == norm(n + d) for n, d in seen)]
                seen += [(e['name'], e['desc']) for e in new]
                if short:
                    break
                prev_l = lf
                scroll_list(dev, 'variant list down', 1050)   # the big panel: about 1700 px of list, keep 650 overlap
                lf = dev.cap('icon')
                sh = strip_shift(prev_l, lf)
                if sh is not None and sh < 15:   # end of the list: read the last card too
                    seen += [(e['name'], e['desc']) for e in parse_list(lf, final=True)
                             if not any(norm(e['name'] + e['desc']) == norm(n + d) for n, d in seen)]
                    break
            data.append(dict(group=grp, icon=f'{x},{y + offset}', frame=lf.path.name, entries=seen))
            jpath.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
            dev.log(f'icon {grp} {x},{y + offset}: ' + ' | '.join(n for n, _ in seen))
            ty2 = title_y(lf, '選擇敵人技能')
            dev.tap(67, ty2 - 17, 'back to the grid')
            time.sleep(1.2)
            fr = settle(dev, dev.cap('grid'), 'grid')
            if not find_tiles(fr):
                raise Stop(f'grid not back ({fr.path.name})')
            moved = strip_shift(before, fr)
            if moved is None or abs(moved) > 3:
                raise Stop(f'the grid moved while a list was open ({moved}); resume with --resume ({fr.path.name})')
        if hs:
            group = hs[-1][1]
        prev = fr
        dev.swipe(540, 1800, 540, 1200, 1500, 'grid down (slow)')
        time.sleep(1.2)
        fr = settle(dev, dev.cap('grid'), 'grid')
        sh = strip_shift(prev, fr)
        dev.log(f'grid shift {sh}')
        if sh is None:
            raise Stop(f'cannot measure the grid scroll ({fr.path.name})')
        if sh < 15:
            break
        offset += sh
    (dev.run / 'skill-list.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    write_md(data)
    dev.log(f'list-skills: {sum(len(d["entries"]) for d in data)} variants of {len(data)} icons -> {CACHE}')
    ty = title_y(fr, '選擇敵人技能')
    dev.tap(67, ty - 17, 'leave the picker (back)')
    time.sleep(1)
    fr = wait_state(dev, 'enemy', 10, 'enemy')
    ty = title_y(fr, '敵人設定')
    dev.tap(67, ty - 15, 'back to the editor')
    time.sleep(1)
    wait_state(dev, 'editor', 10, 'editor')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['open', 'set-skill', 'play', 'leave', 'go', 'list-skills', 'editor'])
    ap.add_argument('name', nargs='?')
    ap.add_argument('--detail')
    ap.add_argument('--wave', type=int, default=1)
    ap.add_argument('--refresh', action='store_true')
    ap.add_argument('--no-save', action='store_true', help='set-skill / play / go: do not save the slot (preview of unsaved edits)')
    ap.add_argument('--resume', action='store_true', help='list-skills --refresh: skip the icons already in RUN/skill-list.json')
    ap.add_argument('--from-json', help='list-skills: rebuild skill-list.md from this skill-list.json (no device input)')
    ap.add_argument('--serial', default=os.environ.get('ANDROID_SERIAL') or os.environ.get('TOS_SERIAL') or 'emulator-5554')
    ap.add_argument('--run', default=str(DEFAULT_RUN))
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf-8', errors='replace')
    a = ap.parse_args()
    dev = Dev(a.serial, a.run)
    import threading

    def warm():   # load the OCR model while the first capture runs
        global ENGINE
        if ENGINE is None:
            ENGINE = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)
    warmer = threading.Thread(target=warm, daemon=True)
    warmer.start()
    _cap = dev.cap

    def cap_after_warm(tag='f'):
        fr = _cap(tag)
        warmer.join()
        return fr
    dev.cap = cap_after_warm
    if a.cmd in ('set-skill', 'go') and not a.name:
        ap.error('skill name required')
    fn = {'open': cmd_open, 'set-skill': cmd_set_skill, 'play': cmd_play, 'leave': cmd_leave, 'go': cmd_go,
          'list-skills': cmd_list, 'editor': lambda dev, a: to_editor(dev, dev.cap('editor'))}[a.cmd]
    dev.log(f'=== {a.cmd} {a.name or ""} {a.detail or ""} wave={a.wave} serial={a.serial}')
    try:
        fn(dev, a)
    except Stop as e:
        dev.log(f'STOP: {e}')
        return 2
    dev.log(f'=== {a.cmd} ok, {time.time() - T0:.1f}s')
    return 0


if __name__ == '__main__':
    sys.exit(main())
