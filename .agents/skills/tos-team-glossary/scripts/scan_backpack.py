"""Scan the ordinary backpack in one command, without a model in the loop (read-only).

Per slot: fresh grid, long-press only that portrait (900 ms), detail page, record through
inventory.record, BACK, grid check. The only inputs are that long-press, the scroll swipe inside the
grid and BACK, plus ONE recovery input: if a BACK opened the chat room (官方頻道), one tap on the X of
that chat room (position from the matched anchor). A chat ticker banner on a detail page is waited out
with no input before BACK. Any other screen, dialog or selection mode stops the run with no further input.
USB only, unless --allow-wifi (pinned IPv4:port in TOS_SERIAL): then every adb call has a timeout, a lost connection,
an adb timeout or a capture slower than --wifi-capture-limit stops the run before the next input, and an input is
never sent again.
"""
import argparse
import functools
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import inventory as inv  # noqa: E402  (also puts phone/tools and the phone-tour scripts on sys.path)
import layout  # noqa: E402
import build_portrait_dataset as portraits  # noqa: E402

PACKAGE_FOCUS = re.compile(rb'\scom\.madhead\.tos\.zh/')
GEO = layout.load().geometry['backpack_scan']
CENTERS = layout.load().geometry['inventory_grid']['centers_x']
FIRST_Y = layout.load().geometry['inventory_grid']['first_row_y']
ANCHORS = layout.load().dir / 'backpack'
FULL = (2340, 1080, 3)
STATE = 'scan_state.json'
WAIT_STEP, WAIT_MAX = 2, 60  # seconds: bounded wait for a dialog to go, capture only
FAST_STEP, FAST_SPAN = .4, 2.0  # seconds: after BACK the first capture can show the closing animation; re-check fast first
WIFI_CAPTURE_LIMIT = 5.0  # seconds: --allow-wifi stops the run when one capture takes longer
OCTET = r'(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)'
PORT = r'(?:6553[0-5]|655[0-2]\d|65[0-4]\d{2}|6[0-4]\d{3}|[1-5]\d{4}|[1-9]\d{0,3})'
WIFI_SERIAL = re.compile(rf'(?:{OCTET}\.){{3}}{OCTET}:{PORT}')
BANNER_STEP, BANNER_MAX = 1, 30  # seconds: bounded wait for the chat ticker banner to go, capture only
RECOVER_SLOT, RECOVER_RUN = 1, 3  # chat-room recoveries (one X tap each) allowed per slot and per run
SLOT_FILE = re.compile(r's(\d{5})-(?:grid|detail)\.png')   # the two captures of one opened slot
# Work order 117 (issue #34): the left card frame of some portraits scores just under the .75 limit of detect_grid at every frame of one scroll position, so the cell was
# never pressed (live 2026-12-13: slot 508). Measured on 2,789 usable rows of two real scans: 16 rows miss exactly ONE cell; its score at the lattice position is .701 to .749, 0 to
# 2 px from the place. A cell is recovered only when it is the one missing cell of a full usable row, so its place and its slot number are fixed by its four neighbours.
WEAK_EDGE, WEAK_EDGE_PX = .68, 4
COPY_REFUSAL = 'already belongs to another slot'   # the text of inventory.record for a detail capture that another slot owns (work order 128, issue #81)
STALE_DIR = 'stale'   # work order 117 (issue #34): captures of an earlier run that no checkpoint row owns are moved here, never deleted


def utf8_console():
    """Make stdout and stderr UTF-8 whatever the console code page is (the 'charmap' failure class)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')


class ScanStop(Exception):
    """A guard refused to go on. No further input is sent."""


# ---------------------------------------------------------------- device

class Device:
    """Pinned ADB device. Every input is preceded by an awake and foreground check.

    USB only, unless allow_wifi (flag --allow-wifi): then the pinned serial must be an IPv4:port, every adb call
    has a timeout, a lost connection, a timeout or a capture slower than capture_limit seconds raises ScanStop
    (no further input; an input is NEVER sent again), and the transport is stated in the log."""

    def __init__(self, serial=None, allow_wifi=False, capture_limit=WIFI_CAPTURE_LIMIT, clock=time.monotonic):
        self.serial = serial or os.environ.get('TOS_SERIAL')
        self.allow_wifi, self.capture_limit, self.clock = allow_wifi, capture_limit, clock
        self.transport_note = self.frame_time = None
        if not self.serial:
            raise ScanStop('Set TOS_SERIAL to the verified Wi-Fi phone IP:port.' if allow_wifi
                           else 'Set TOS_SERIAL to the verified USB phone serial.')
        if allow_wifi and not WIFI_SERIAL.fullmatch(self.serial):
            raise ScanStop(f'--allow-wifi needs a pinned IPv4:port serial in TOS_SERIAL, not {self.serial!r}.')
        import adb_seam   # work order 69: the one seam that decides which adb is started
        self.adb = adb_seam.command(self.serial)

    def run(self, *args, timeout=15):
        if not self.allow_wifi:
            return subprocess.run(self.adb + list(args), capture_output=True, timeout=timeout, check=True).stdout
        what = ' '.join(args[:3])
        maybe = ('an input may or may not have arrived; it is not sent again; no further input' if args[:2] == ('shell', 'input')
                 else 'no input was sent by this call; no further input')
        try:
            return subprocess.run(self.adb + list(args), capture_output=True, timeout=timeout, check=True).stdout
        except subprocess.TimeoutExpired:
            raise ScanStop(f'Wi-Fi: adb call timed out after {timeout:g} s ({what}); {maybe}') from None
        except (subprocess.CalledProcessError, OSError) as exc:
            raise ScanStop(f'Wi-Fi: connection lost or adb call failed ({what}): {exc}; {maybe}') from None

    def start_checks(self):
        if not self.allow_wifi:
            inv.require_usb(self.adb)
        else:
            self.wifi_checks()
        import drag
        drag.capture_ready(self.adb)

    def wifi_checks(self):
        """The pinned IP:port must be listed by adb as a ready device; nothing else is chosen for us."""
        try:
            import adb_seam
            listing = subprocess.run(adb_seam.program() + ['devices'], capture_output=True, timeout=10, check=True).stdout
        except (subprocess.SubprocessError, OSError) as exc:
            raise ScanStop(f'Wi-Fi: adb devices failed: {exc}') from None
        states = {m.group(1).decode(): m.group(2).decode() for m in re.finditer(rb'(?m)^(\S+)\t(\S+)\s*$', listing)}
        if states.get(self.serial) != 'device':
            raise ScanStop(f'Wi-Fi: {self.serial} is {states.get(self.serial, "not listed")} in adb devices (needs: device).')
        if self.run('get-state', timeout=10).strip() != b'device':
            raise ScanStop(f'Wi-Fi: {self.serial} is not in state device.')
        model = self.run('shell', 'getprop ro.product.model; getprop ro.serialno', timeout=10).decode('utf-8', 'replace').split()
        self.transport_note = (f'transport: Wi-Fi {self.serial} (--allow-wifi; model/hardware serial {" ".join(model) or "unknown"}); '
                               f'adb timeouts on, capture limit {self.capture_limit:g} s, a lost connection stops the run, no input is repeated')

    def ready(self):
        t = self.clock()
        out = self.run('shell', 'dumpsys power | grep mWakefulness; dumpsys window | grep mCurrentFocus', timeout=15)
        if self.allow_wifi and self.clock() - t > self.capture_limit:
            raise ScanStop(f'Wi-Fi: the awake/foreground check took {self.clock() - t:.1f} s (limit {self.capture_limit:g} s); no input sent')
        if not re.search(rb'\bmWakefulness=Awake\b', out):
            raise ScanStop('Phone is not awake. Do not unlock it.')
        if not PACKAGE_FOCUS.search(out):
            raise ScanStop('Game is not in the foreground.')

    def gate(self):
        """Before every input: awake and foreground check. Over Wi-Fi the frame the input was decided on must also be
        fresh: the capture started at most 2 x capture_limit seconds ago, else no input is sent."""
        self.ready()
        if self.allow_wifi and self.frame_time is None:   # no capture yet: nothing the input could be based on
            raise ScanStop('Wi-Fi: no screen was captured yet, so no input is based on a fresh frame; no input sent')
        if self.allow_wifi and self.clock() - self.frame_time > 2 * self.capture_limit:
            raise ScanStop(f'Wi-Fi: the screen the input is based on is {self.clock() - self.frame_time:.1f} s old '
                           f'(limit {2 * self.capture_limit:g} s); no input sent')

    def screencap(self):
        if not self.allow_wifi:
            return self.run('exec-out', 'screencap', '-p', timeout=20)
        t = self.frame_time = self.clock()
        data = self.run('exec-out', 'screencap', '-p', timeout=2 * self.capture_limit)
        took = self.clock() - t
        if took > self.capture_limit:   # a slow link: the picture may be stale by the time it is judged
            raise ScanStop(f'Wi-Fi: capture took {took:.1f} s (limit {self.capture_limit:g} s); stopping before the next input')
        return data

    def longpress(self, x, y, ms):
        self.gate()
        self.run('shell', 'input', 'swipe', *map(str, (x, y, x, y, ms)), timeout=10 + ms / 1000)

    def swipe(self, x1, y1, x2, y2, ms):
        self.gate()
        self.run('shell', 'input', 'swipe', *map(str, (x1, y1, x2, y2, ms)), timeout=10 + ms / 1000)

    def back(self):
        self.gate()
        self.run('shell', 'input', 'keyevent', '4', timeout=10)

    def tap(self, x, y):
        """Only used for the X of the chat room that a BACK opened (see Scanner.recover_chat)."""
        self.gate()
        self.run('shell', 'input', 'tap', str(int(x)), str(int(y)), timeout=10)


# ---------------------------------------------------------------- vision

def decode(data):
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if image is None or image.shape != FULL or not data.startswith(b'\x89PNG'):
        raise ScanStop('Not a full 1080x2340 PNG from the phone.')
    return image


@functools.lru_cache(maxsize=None)
def _anchor(name):
    meta = json.loads((ANCHORS / 'anchors.json').read_text(encoding='utf-8'))['anchors'][name]
    return cv2.imread(str(ANCHORS / f'{name}.png')), meta


@functools.lru_cache(maxsize=None)
def _edge(name):
    return cv2.cvtColor(cv2.imread(str(ANCHORS / f'{name}.png')), cv2.COLOR_BGR2GRAY)


def _same(frame, name, limit=6.0):
    image, m = _anchor(name)
    part = frame[m['y']:m['y'] + m['h'], m['x']:m['x'] + m['w']]
    if float(np.abs(part.astype(np.int16) - image.astype(np.int16)).mean()) >= limit:
        return False
    # Absolute brightness of the bright pixels (text, frames): a dimmed or overlaid screen fails even
    # when its mean difference is small.
    bright = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) > 120
    if bright.any() and name != 'detail_tabs':  # the tab bar changes with the card's skills
        return abs(float(part[bright].mean()) - float(image[bright].mean())) < 4.0
    return True


TICKER = ('ticker_icon', 'ticker_x')   # the chat ticker banner across the top of a detail page
CHAT = ('chat_menu', 'chat_gear', 'chat_x')  # the title bar of the chat room 官方頻道
TICKER_LIMIT, CHAT_LIMIT = 22.0, 22.0


@functools.lru_cache(maxsize=None)
def _ticker(name):
    meta = json.loads((ANCHORS / 'ticker.json').read_text(encoding='utf-8'))['anchors'][name]
    image = cv2.imread(str(ANCHORS / f'{name}.png'))
    # Round buttons: compare only inside the ellipse, the corners show whatever is behind them.
    mask = np.zeros(image.shape[:2], np.uint8)
    cv2.ellipse(mask, (meta['w'] // 2, meta['h'] // 2), (meta['w'] // 2 - 4, meta['h'] // 2 - 4), 0, 0, 360, 255, -1)
    if name in ('ticker_icon', 'chat_menu'):
        mask[:] = 255
    return image.astype(np.float32), meta, (cv2.merge([mask] * 3) > 0).astype(np.float32)


def find_anchor(frame, name, margin=40):
    """Best match of a top-strip anchor near its saved place: (rms difference, centre x, centre y)."""
    image, m, mask = _ticker(name)
    x0, y0 = max(0, m['x'] - margin), max(0, m['y'] - margin)
    area = frame[y0:m['y'] + m['h'] + margin, x0:min(frame.shape[1], m['x'] + m['w'] + margin)]
    if area.shape[0] < image.shape[0] or area.shape[1] < image.shape[1]:   # frame too small for the anchor: no match
        return 1e9, x0, y0
    res = cv2.matchTemplate(area.astype(np.float32), image, cv2.TM_SQDIFF, mask=mask)
    low, _, loc, _ = cv2.minMaxLoc(res)
    rms = (max(low, 0) / (float(mask.sum()))) ** .5
    return rms, x0 + loc[0] + m['w'] // 2, y0 + loc[1] + m['h'] // 2


def has_ticker(frame):
    """The chat ticker banner (chat icon at the left, X at the right on a light bar) covers the top strip."""
    return all(find_anchor(frame, n, 4)[0] < TICKER_LIMIT for n in TICKER)


def chat_room(frame):
    """The chat room title bar (menu, gear and X, mutually consistent): returns the X centre (x, y), else None."""
    found = [find_anchor(frame, n) for n in CHAT]
    if any(f[0] >= CHAT_LIMIT for f in found):
        return None
    shifts = [(f[1] - (_ticker(n)[1]['x'] + _ticker(n)[1]['w'] // 2), f[2] - (_ticker(n)[1]['y'] + _ticker(n)[1]['h'] // 2))
              for n, f in zip(CHAT, found)]
    if max(v for pair in zip(*shifts) for v in (max(pair) - min(pair),)) > 6:
        return None
    return found[2][1], found[2][2]


def is_grid(frame):
    """The ordinary backpack in normal mode: title and the left button are pixel-identical."""
    return _same(frame, 'grid_title') and _same(frame, 'grid_buttons')


def is_detail(frame):
    """A full card detail page: the stat labels and the skill tab bar are present."""
    return all(_same(frame, n, 10.0) for n in ('detail_hp', 'detail_atk', 'detail_tabs'))


def same_list(a, b, limit=6.0):
    y1, y2 = GEO['top_edge'], 1800
    return float(np.abs(a[y1:y2].astype(np.int16) - b[y1:y2].astype(np.int16)).mean()) < limit


def _peaks(result, threshold, suppress):
    result = result.copy()
    found = []
    while True:
        _, score, _, (x, y) = cv2.minMaxLoc(result)
        if score < threshold:
            return found
        found.append((x, y, float(score)))
        result[max(0, y - suppress):y + suppress, max(0, x - suppress):x + suppress] = -1


def _cluster(values, tolerance):
    groups = []
    for v in sorted(values):
        if groups and v - groups[-1][-1] <= tolerance:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [int(round(np.mean(g))) for g in groups]


def detect_grid(frame):
    """Find the portrait grid in a frame from the card frames (never from assumed positions).

    Returns rows [{top, cy, cells: {col: cx}, usable}] for rows whose top edge is fully visible, in
    the lattice of the majority of rows (the '+' tile and header lines are dropped)."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    top_t, left_t = _edge('edge_top'), _edge('edge_left')
    base, pitch = GEO['top_edge'], GEO['row_pitch']
    y0 = base - 20
    tops = _cluster([y + y0 for _, y, _ in _peaks(cv2.matchTemplate(gray[y0:2000], top_t, cv2.TM_CCOEFF_NORMED), .8, 3)], 4)
    tops = [t for t in tops if t >= base - 4]
    if not tops:
        return []
    # Majority lattice: tops that agree on (top mod pitch).
    phases = [t % pitch for t in tops]
    best = max(phases, key=lambda p: sum(min((q - p) % pitch, (p - q) % pitch) <= 4 for q in phases))
    tops = [t for t in tops if min((t % pitch - best) % pitch, (best - t % pitch) % pitch) <= 4]
    rows = []
    for t in tops:
        band = gray[t + 25:t + 95]
        lefts = [x for x, _, _ in _peaks(cv2.matchTemplate(band, left_t, cv2.TM_CCOEFF_NORMED), .75, 40)]
        cells = {}
        for x in lefts:
            cx = x + GEO['centre_dx']
            col = min(range(5), key=lambda c: abs(CENTERS[c] - cx))
            if abs(CENTERS[col] - cx) <= GEO['col_tolerance']:
                cells.setdefault(col, cx)
        cy = t + GEO['centre_dy']
        rows.append(dict(top=t, cy=cy, cells=dict(sorted(cells.items())),
                         usable=GEO['centre_y_min'] <= cy <= GEO['centre_y_max']))
    return rows


def edge_at(frame, top, col):
    """(score, centre x) of the left card frame within WEAK_EDGE_PX of the lattice position of column COL in the row whose top edge is TOP."""
    band = cv2.cvtColor(frame[top + 25:top + 95], cv2.COLOR_BGR2GRAY)
    scores = cv2.matchTemplate(band, _edge('edge_left'), cv2.TM_CCOEFF_NORMED).max(axis=0)
    x = CENTERS[col] - GEO['centre_dx']
    lo = max(0, x - WEAK_EDGE_PX)
    window = scores[lo:x + WEAK_EDGE_PX + 1]
    best = int(window.argmax())
    return float(window[best]), lo + best + GEO['centre_dx']


def measure_shift(prev, new, forward, limit=1000):
    """How far the list moved between two grid frames. Positive = content moved up (forward scroll).

    Strips of every column at three heights vote for a shift. A row of identical cards makes shifts of
    one row pitch equally good for one strip, but not for strips at other heights; when two shifts stay
    plausible the result is ambiguous and the scan stops. Returns (shift, support)."""
    a, b = (prev, new) if forward else (new, prev)  # template from the frame where it lies higher
    ga, gb = (cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in (a, b))
    h = 110
    pairs = []  # one list of candidate shifts per (column, height) strip
    for y0 in (520, 729, 938):
        for cx in CENTERS:
            template = gb[y0:y0 + h, cx - 60:cx + 60]
            if float(template.std()) < 3:
                continue
            window = ga[y0:min(y0 + h + limit, 1800), cx - 60:cx + 60]
            if window.shape[0] < h:
                continue
            found = [y for _, y, _ in _peaks(cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED), .85, 20)[:8]]
            pairs.append(found)
    candidates = []
    for d in sorted({y for found in pairs for y in found}):
        support = sum(any(abs(y - d) <= 2 for y in found) for found in pairs)
        if support >= 3 and not any(abs(d - c) <= 2 for c, _ in candidates):
            candidates.append((d, support))
    if not candidates:
        raise ScanStop('Scroll continuity lost: no shift is supported by three portrait strips.')
    candidates.sort(key=lambda c: -c[1])
    if len(candidates) > 1 and candidates[0][1] < 2 * candidates[1][1]:
        raise ScanStop(f'Scroll shift is ambiguous (identical rows?): {candidates[:3]}.')
    return candidates[0][0], candidates[0][1]


# Portrait continuity. Live cards animate (the 代表 / 使用中 tag shimmers, some art breathes) and the list
# can rest 1-3 px away from where the saved crop was cut, so a pixel-exact or whole-crop correlation
# check fails on an unchanged grid (live trial 2026-12-09). The check blurs both crops (sigma 2), looks
# for the best position inside a small window, and counts the share of pixels that still differ by more
# than PIXEL_DIFF. Same card: about 0.01 of the pixels. Any other card: 0.44 or more (fixtures: the
# five saved crops against all five cells of the live frame).
PIXEL_DIFF = 40
MAX_DIFF_FRACTION = .15
MAX_MEAN_DIFF = 25.0
SEARCH_Y, SEARCH_X = 8, 4
MAX_SHIFT_SPREAD = 3  # the matching slots of one frame must agree on the list offset (px)
MIN_AGREE = 3
MAX_CHECKED = 10


def _blur(image):
    return cv2.GaussianBlur(image, (0, 0), 2).astype(np.int16)


def crop_score(frame, col, cy, crop, hint=(0, 0)):
    """Best (differing fraction, mean difference, dy, dx) of a saved portrait near its expected cell."""
    saved = _blur(crop)
    half = crop.shape[0] // 2
    x0, y0 = portraits.center(col, 0, cy)
    order = [hint, (0, 0)] + [(dy, dx) for dy in range(-SEARCH_Y, SEARCH_Y + 1) for dx in range(-SEARCH_X, SEARCH_X + 1)]
    best = None
    for dy, dx in order:
        x, y = x0 + dx, y0 + dy
        if y - half < 0 or x - half < 0 or y + half > frame.shape[0] or x + half > frame.shape[1]:
            continue
        gap = np.abs(_blur(frame[y - half:y + half, x - half:x + half]) - saved)
        diff = np.maximum(np.maximum(gap[..., 0], gap[..., 1]), gap[..., 2])   # gap.max(2), 20 times faster (work order 60)
        score = (float((diff > PIXEL_DIFF).mean()), float(diff.mean()), dy, dx)
        if best is None or score < best:
            best = score
        if score[0] <= MAX_DIFF_FRACTION / 3 and score[1] < MAX_MEAN_DIFF / 2:
            break  # a clear match, no need to search on
    return best


def crop_ok(score):
    return score is not None and score[0] <= MAX_DIFF_FRACTION and score[1] < MAX_MEAN_DIFF


def crop_matches(frame, col, cy, crop, hint=(0, 0)):
    """The saved portrait of a recorded slot appears at its expected cell (small shift allowed)."""
    return crop_ok(crop_score(frame, col, cy, crop, hint))


# ---------------------------------------------------------------- scanner

def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def real_free_space(path):
    """Free bytes of the disk that holds path (the live reading; tests inject another one)."""
    return shutil.disk_usage(path).free


class Scanner:
    def __init__(self, device, run, reader, *, recorder=inv.record, header=inv.header, fetch=False,
                 max_slots=None, sleep=time.sleep, say=None, clock=time.monotonic, debug=False, resolver=inv.resolve,
                 free_space=None):
        # free_space(path) -> free bytes of the disk of path. Work order 106: a seam for the tests; the live default is the real reading.
        self.free_space = free_space or real_free_space
        self.dev, self.run, self.reader = device, Path(run), reader
        self.recorder, self.header, self.fetch, self.max_slots = recorder, header, fetch, max_slots
        self.sleep, self.clock, self.debug, self.resolver = sleep, clock, debug, resolver
        self.timings, self.record_seconds, self.recoveries = [], {}, 0
        self.say = say or self._say
        self.attempted, self.crops, self.refused = set(), {}, []
        self.jobs, self.worker_error, self.worker, self.refused_streak = queue.Queue(), None, None, 0
        self.results = {}
        self.last_frame = None
        self.stale, self.undetected, self.stale_dir = {}, {}, None
        self.copies = {}   # {slot: slot of the recorded card that it copies}; set by the worker thread

    # --- logging
    def _say(self, text):
        line = f'{datetime.now():%H:%M:%S} {text}'
        print(line, flush=True)
        with (self.run / 'scan.log').open('a', encoding='utf-8') as f:
            f.write(line + '\n')

    def action(self, before, after, what):
        with (self.run / 'actions.log').open('a', encoding='utf-8') as f:
            f.write(f'{stamp()} | {before} -> {after} | {what}\n')

    # --- state
    def state(self):
        path = self.run / STATE
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

    def save_state(self, **fields):
        data = self.state() | fields | dict(updated=stamp())
        tmp = self.run / (STATE + '.tmp')
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        os.replace(tmp, self.run / STATE)

    # --- capture
    def grab(self, name=None):
        if name and (self.run / name).exists():   # work order 62: a capture never replaces a saved frame
            raise ScanStop(f'File already exists: {self.run / name}')
        data = self.dev.screencap()
        frame = decode(data)
        if name:
            with (self.run / name).open('xb') as dest:
                dest.write(data)
        self.last_frame = frame
        return frame, data

    def stop_with(self, message):
        name = f'stop-{datetime.now():%Y%m%d-%H%M%S}.png'
        if self.last_frame is not None and not (self.run / name).exists():   # work order 62: never over an existing capture
            cv2.imwrite(str(self.run / name), self.last_frame)
        raise ScanStop(f'{message} (frame {name})')

    def refusal_handled(self, slot, job, exc):
        """True when the refusal of one opened slot has a decision of its own. Runs in the worker thread. Work order 128 (issue #81): a second copy
        of a card can show the same detail page byte for byte; inventory.record refuses it, and the full scan records it as a row of its own slot
        (record_copy). Every other refusal, and an equal page without the equal portrait, stays a refusal. The update scan has its own decision."""
        if COPY_REFUSAL not in str(exc):
            return False
        try:
            row = self.record_copy(slot, job)
        except (OSError, ValueError, KeyError) as why:
            self.say(f'slot {slot}: same detail page as another slot, but not recorded as a copy: {why}')
            return False
        like = int(row['copy_of'])
        self.copies[slot] = like
        self.results[slot] = row
        self.say(f'slot {slot}: same detail page and same portrait as slot {like}: recorded as a copy with its own row')
        return True

    def record_copy(self, slot, job):
        """Write the row of a copy: the row that inventory.record makes, read from the slot's OWN captures, plus `copy_of`. Every check of record before the
        refusal has passed (column, free cell, count and sort of the list). The portrait must match the saved portrait of the one recorded card with this
        page (the tolerant compare of the overlap check), and the evidence of that card must be unchanged. Raises ValueError otherwise; sends no input."""
        key, grid, detail = str(slot), self.run / job['grid'], self.run / job['detail']
        hashes = [inv.digest(p.read_bytes()) for p in (grid, detail)]
        state = inv.load(self.run)
        rows = state['rows']
        owners = [r for k, r in rows.items() if r.get('detail_sha256') == hashes[1] and not r.get('copy_of')]
        if key in rows or len(owners) != 1:
            raise ValueError(f'{len(owners)} recorded cards have this page' if key not in rows else 'the slot already has a row')
        like = owners[0]
        saved = cv2.imdecode(np.frombuffer(inv.evidence(self.run, like), np.uint8), cv2.IMREAD_COLOR)
        frame = inv.screen.read_frame(grid)
        if saved is None or not crop_ok(crop_score(frame, job['col'], job['cy'], saved)):
            raise ValueError(f'the portrait differs from slot {like["slot"]}')
        values = inv.details(self.reader, inv.screen.read_frame(detail), 'detail')
        accepted, reason = inv.identify(values, inv.NUMBER_CACHE, False)
        ok, png = cv2.imencode('.png', portraits.portrait(frame, job['col'], job['row'], job['cy']))
        if not ok:
            raise ValueError('Cannot encode portrait.')
        crop = f'crops/{inv.digest(png.tobytes())}.png'
        inv.atomic(self.run / crop, png.tobytes())
        row = dict(snapshot=state['snapshot'], slot=key, grid=job['grid'], detail=job['detail'], col=job['col'], row=job['row'], center_y=job['cy'],
                   layout='detail', grid_sha256=hashes[0], detail_sha256=hashes[1], crop=crop,
                   key=[*hashes, job['col'], job['row'], job['cy'], 'detail'], **values, portrait_name='', distance=None, name='', status='pending',
                   source='', reason=reason, copy_of=like['slot']) | accepted
        if [inv.digest(p.read_bytes()) for p in (grid, detail)] != hashes:
            raise ValueError('Capture changed during inspection.')
        rows[key] = row
        inv.store(self.run, state)
        return row

    # --- stale captures of an earlier run (work order 117, issue #34)
    def find_stale(self, rows):
        """{slot: [file names]} of slot captures in the run directory that no checkpoint row owns: the captures of a slot that
        an earlier run opened but did not record (refused, or the run ended first). Read only."""
        owned = {row.get(field) for row in rows.values() for field in ('grid', 'detail')}
        found = {}
        for path in sorted(self.run.iterdir()):
            m = SLOT_FILE.fullmatch(path.name)
            if m and path.is_file() and path.name not in owned and int(m.group(1)) not in rows:
                found.setdefault(int(m.group(1)), []).append(path.name)
        return found

    def retire_stale(self, slot):
        """Before the slot is opened again: move its stale captures of an earlier run into stale/STAMP/ (a rename: the evidence stays,
        nothing is deleted or replaced). Only files that find_stale listed at the start of THIS run move; any other existing file
        still stops the run (a capture never replaces a saved frame, work order 62)."""
        names = self.stale.pop(slot, [])
        if not names:
            return
        if self.stale_dir is None:   # one folder per run; a folder of an earlier run is never reused
            base, stem, n = self.run / STALE_DIR, f'{datetime.now():%Y%m%d-%H%M%S}', 0
            while (base / (stem if not n else f'{stem}-{n}')).exists():
                n += 1
            self.stale_dir = base / (stem if not n else f'{stem}-{n}')
            self.stale_dir.mkdir(parents=True)
        dest = self.stale_dir
        for name in names:
            if (dest / name).exists():
                raise ScanStop(f'File already exists: {dest / name}')
            os.replace(self.run / name, dest / name)
        self.say(f'slot {slot}: {len(names)} capture(s) of an earlier run have no record; moved to {STALE_DIR}/{dest.name}/ (kept), the slot is opened again')
        self.action('grid', 'grid', f'stale captures of slot {slot} moved to {STALE_DIR}/{dest.name}/ (no input)')

    def check_worker(self):
        if self.worker_error:
            raise ScanStop(f'Recording failed: {self.worker_error}')

    # --- recording worker (OCR runs while the phone moves on)
    def start_worker(self):
        def work():
            while True:
                job = self.jobs.get()
                if job is None:
                    return
                slot = job['slot']
                try:
                    started = self.clock()
                    # No wiki request inside the scan: an unknown number stays pending and is resolved after the
                    # last slot (resolve_pending), so a slow wiki never delays the queue or the phone.
                    result = self.recorder(self.run, slot, job['grid'], job['detail'], job['col'], job['row'],
                                           job['cy'], 'detail', self.reader, fetch=False)
                    self.record_seconds[slot] = self.clock() - started
                    self.results[slot] = result
                    self.refused_streak = 0
                except (ValueError, OSError) as exc:  # a refused pair is an unrecorded slot, not a crash
                    if self.refusal_handled(slot, job, exc):   # work orders 117 and 128: a decided refusal (a copy) is no refusal
                        self.refused_streak = 0
                        continue
                    self.refused.append(slot)
                    self.results[slot] = None
                    self.say(f'slot {slot} refused by record: {exc}')
                    self.refused_streak += 1
                    streak = self.refused_streak
                    if streak >= 3:
                        self.worker_error = f'three refused slots in a row (last {slot}): {exc}'

        def guarded():
            try:
                work()
            except BaseException as exc:  # noqa: BLE001 - report anything, never hide it (issue #111: also an error in the handler of a refusal)
                self.worker_error = f'{type(exc).__name__}: {exc}'
        self.worker = threading.Thread(target=guarded, daemon=True)
        self.worker.start()

    def finish_worker(self):
        if self.worker:
            self.jobs.put(None)
            self.worker.join()
            self.worker = None

    def resolve_pending(self):
        """With --fetch: after the phone loop, one pass of read-only wiki lookups over the pending slots."""
        if not self.fetch:
            return
        try:
            out = self.resolver(self.run, fetch=True)
            self.say(f'wiki lookup after the scan: resolved {out["resolved"]}, still pending {len(out["still_pending"])}')
        except (ValueError, OSError) as exc:
            self.say(f'wiki lookup after the scan failed: {exc}; resolve later with inventory.py resolve')

    def timing_report(self):
        rows = [t for t in self.timings if t.get('grid') is not None]
        if not rows:
            return
        keys = ('press', 'detail', 'back', 'grid')
        avg = {k: sum(t[k] for t in rows) / len(rows) for k in keys}
        rec = list(self.record_seconds.values())
        line = ', '.join(f'{k} {avg[k]:.2f}' for k in keys)
        self.say(f'average per slot over {len(rows)} slots (s): {line}, loop total {sum(avg.values()):.2f}; '
                 f'record (worker, in parallel) {sum(rec) / len(rec) if rec else 0:.2f}')

    # --- start / top
    def start(self):
        self.dev.start_checks()
        if getattr(self.dev, 'transport_note', None):
            self.say(self.dev.transport_note)
        self.dev.ready()
        frame, data = self.grab()
        if not is_grid(frame):
            got = self.wait_for(is_grid, 'start')
            if got is None:
                self.stop_with('Not the ordinary backpack in normal mode (title or buttons differ)')
            frame, data = got
        try:
            anchor = self.header(self.reader, frame)
        except ValueError as exc:
            self.stop_with(f'Header unreadable: {exc}')
        self.total = int(anchor[0].split('/')[0])
        # Resume: the list must still be the one the checkpoint describes (count and sort order).
        state, saved = self.state(), inv.load(self.run)
        for old in (state.get('anchor'), saved.get('anchor')):
            if old and list(old[:2]) != list(anchor[:2]):
                self.stop_with(f'The backpack changed since the checkpoint: now {anchor[:2]}, saved {old[:2]}. Start a new run directory')
        rows = {int(k): v for k, v in saved['rows'].items()}
        self.recorded = rows
        self.stale = self.find_stale(rows)
        if self.stale:
            self.say(f'{len(self.stale)} slot(s) have captures of an earlier run but no record (first {min(self.stale)}); '
                     f'each is moved to {STALE_DIR}/ when its slot is opened again')
        free = self.free_space(self.run)
        if free < 6 * 2 ** 30:
            raise ScanStop(f'Only {free // 2 ** 20} MB free; a full scan keeps about 3.5 GB of frames.')
        return frame, anchor

    def to_top(self, frame):
        """Swipe down inside the grid until the list stops moving. Returns the frame at the top."""
        for _ in range(120):
            self.check_worker()
            self.dev.swipe(GEO['swipe_x'], GEO['swipe_to_y'], GEO['swipe_x'], GEO['swipe_from_y'], GEO['swipe_ms'])
            self.action('grid', 'grid', f"input swipe {GEO['swipe_x']} {GEO['swipe_to_y']} {GEO['swipe_x']} {GEO['swipe_from_y']} (to top)")
            self.sleep(.7)
            new, new_data = self.grab()
            new, _ = self.settle_grid(new, new_data, 'to top')
            shift, _ = measure_shift(frame, new, forward=False, limit=1100)
            frame = new
            if shift <= 2:
                self.sleep(.4)
                again, again_data = self.grab()
                again, _ = self.settle_grid(again, again_data, 'to top')
                if not same_list(frame, again):
                    frame = again
                    continue
                return frame
        self.stop_with('The list never reached the top')

    def expect_grid(self, frame):
        if not is_grid(frame):
            self.stop_with('Unexpected screen: not the ordinary backpack grid')

    def wait_for(self, ok, what, fast=0):
        """The gate failed. Send NO input (a game dialog such as the data download is never tapped):
        capture again every WAIT_STEP s for up to WAIT_MAX s and return (frame, data) when the expected
        screen is back, or None. fast: the first `fast` seconds are re-checked every FAST_STEP s instead
        (a screen that is only changing, e.g. the closing animation after BACK); the WAIT_MAX bound is the same."""
        self.say(f'{what}: unexpected screen, waiting up to {WAIT_MAX} s without any input')
        waited = 0.0
        while waited < WAIT_MAX - 1e-9:
            step = min(FAST_STEP if waited < fast - 1e-9 else WAIT_STEP, WAIT_MAX - waited)
            self.check_worker()
            self.sleep(step)
            waited = round(waited + step, 3)
            frame, data = self.grab()
            if ok(frame):
                self.say(f'{what}: expected screen is back after about {waited:g} s; going on')
                self.action('wait', 'back', f'no input; waited about {waited:g} s')
                return frame, data
        return None

    def settle_grid(self, frame, data, what):
        """The grid frame, after a bounded wait when a dialog covers it (else stop as before)."""
        if is_grid(frame):
            return frame, data
        got = self.wait_for(is_grid, what)
        if got is None:
            self.stop_with(f'Unexpected screen: not the ordinary backpack grid (waited {WAIT_MAX} s)')
        return got

    # --- geometry
    def rows_of(self, frame, offset):
        rows = detect_grid(frame)
        pitch = GEO['row_pitch']
        out = []
        for r in rows:
            value = r['top'] + offset - GEO['top_edge']
            k = round(value / pitch)
            drift = value - k * pitch
            if abs(drift) > 12:
                self.stop_with(f"Row {r['top']} does not fit the grid lattice at offset {offset} (drift {drift})")
            expected = min(5, self.total - 5 * k)
            if expected <= 0:
                continue
            if r['usable'] and len(r['cells']) < min(expected, 4):
                self.stop_with(f"Row {k + 1}: found {len(r['cells'])} portraits, expected {expected}")
            if r['usable']:
                r = self.weak_cell(frame, r, k, expected)
            out.append(dict(r, abs=int(k)))
        if offset == 0 and (not out or abs(out[0]['top'] - GEO['top_edge']) > 4):
            self.stop_with('The first row is not at the top edge of the list')
        return out

    def weak_cell(self, frame, row, k, expected):
        """Work order 117: ROW with its one missing cell added when a weaker card frame is at the lattice position (see WEAK_EDGE). A cell that stays missing is not
        pressed; its slot is remembered in self.undetected and the frame is kept, so that the stop at the end of the list can name it."""
        missing = [col for col in range(expected) if col not in row['cells']]
        if len(missing) == 1 and expected == 5:
            score, cx = edge_at(frame, row['top'], missing[0])
            if score >= WEAK_EDGE:
                self.undetected.pop(5 * k + missing[0] + 1, None)
                return dict(row, cells=dict(sorted({**row['cells'], missing[0]: cx}.items())))
        for col in missing:
            slot = 5 * k + col + 1
            if slot not in self.undetected:
                name = f'cell-{slot:05d}.png'
                self.undetected[slot] = name
                if not (self.run / name).exists():
                    cv2.imwrite(str(self.run / name), frame)
        return row

    def verify_overlap(self, frame, rows):
        """Recorded slots that are visible again must show their saved portraits at the expected cells.

        Animated overlays are tolerated (see crop_score), but never decided by one slot: with up to two
        slots all must match; with more, at least MIN_AGREE and 75 % must match, and the matching slots
        must agree on one small list offset. A really different card fails."""
        found = []
        for r in rows:
            for col, cx in r['cells'].items():
                slot = 5 * r['abs'] + col + 1
                crop = self.crop_of(slot)
                if crop is not None and r['usable']:
                    found.append((slot, col, r['cy'], crop))
        if len(found) > MAX_CHECKED:
            found = [found[i * len(found) // MAX_CHECKED] for i in range(MAX_CHECKED)]
        good, bad, hint = [], [], (0, 0)
        for slot, col, cy, crop in found:
            score = crop_score(frame, col, cy, crop, hint)
            if crop_ok(score):
                good.append((slot, score[2], score[3]))
                hint = (score[2], score[3])
            else:
                bad.append(slot)
        n = len(found)
        shifts = [(dy, dx) for _, dy, dx in good]
        spread = max([max(v) - min(v) for v in zip(*shifts)] or [0])
        if n and ((n <= 2 and bad) or (n > 2 and (len(good) < MIN_AGREE or len(good) * 4 < n * 3))):
            self.stop_with(f'Slot {(bad or [found[0][0]])[0]} does not show its saved portrait: scroll position uncertain '
                           f'({len(good)} of {n} checked slots match; not matching: {bad})')
        if spread > MAX_SHIFT_SPREAD:
            self.stop_with(f'The saved portraits match at different list offsets ({shifts}): scroll position uncertain')
        return len(good)

    def crop_of(self, slot):
        if slot in self.crops:
            return self.crops[slot]
        row = self.recorded.get(slot)
        if row and row.get('crop'):
            path = self.run / row['crop']
            if path.is_file():
                self.crops[slot] = cv2.imread(str(path))
                return self.crops[slot]
        return None

    def write_new(self, name, data):
        try:
            with (self.run / name).open('xb') as dest:
                dest.write(data)
        except FileExistsError:
            raise ScanStop(f'File already exists: {self.run / name}') from None

    # --- one slot
    def do_slot(self, frame, data, slot, col, cx, cy, row_index):
        self.check_worker()
        self.expect_grid(frame)  # no press unless the frame it is computed from passed the grid gate
        n = f's{slot:05d}'
        grid_name, detail_name = f'{n}-grid.png', f'{n}-detail.png'
        self.retire_stale(slot)   # work order 117: an unrecorded slot of an earlier run is opened again; its old captures are kept aside
        self.write_new(grid_name, data)   # work order 62 round 2: a capture never replaces a saved frame
        self.crops[slot] = portraits.portrait(frame, col, row_index, cy)
        self.action(grid_name, detail_name, f'input swipe {cx} {cy} {cx} {cy} {GEO["press_ms"]} (long press slot {slot})')
        timing = dict(slot=slot, press=None, detail=None, back=None, grid=None)
        t = self.clock()
        self.dev.longpress(cx, cy, GEO['press_ms'])
        timing['press'] = self.clock() - t
        self.attempted.add(slot)
        t = self.clock()
        detail = None
        for attempt in range(4):
            if attempt:
                self.sleep(.4)  # the first capture needs no sleep: the gate below tells a late page
            shot, shot_data = self.grab()
            if is_detail(shot):
                detail = shot, shot_data
                break
            if not is_grid(shot) or not same_list(shot, frame):
                got = self.wait_for(lambda f: is_detail(f) or (is_grid(f) and same_list(f, frame)),
                                    f'Slot {slot} after the long press')
                if got is None:
                    self.stop_with(f'Slot {slot}: unexpected screen after the long press')
                shot, shot_data = got
                if is_detail(shot):
                    detail = shot, shot_data
                    break
        if detail is None:
            self.stop_with(f'Slot {slot}: no card detail page after the long press')
        detail = self.clear_ticker(*detail, f'Slot {slot}')  # banner-free frame, no input while it shows
        timing['detail'] = self.clock() - t
        self.write_new(detail_name, detail[1])
        self.jobs.put(dict(slot=slot, grid=grid_name, detail=detail_name, col=col, row=row_index, cy=cy))
        result = self.leave_detail(slot, frame, detail_name, timing)
        self.timings.append(timing)
        if self.debug:
            self.say(f'slot {slot} time (s): ' + ', '.join(f'{k} {timing[k]:.2f}' for k in ('press', 'detail', 'back', 'grid')))
        return result

    def clear_ticker(self, shot, data, what):
        """The chat ticker banner is on the detail page: send NO input, capture every BANNER_STEP s for up to
        BANNER_MAX s and return the first banner-free detail frame (frame, data); else stop."""
        if not has_ticker(shot):
            return shot, data
        self.say(f'{what}: chat ticker banner on the detail page, waiting up to {BANNER_MAX} s without any input')
        for i in range(int(BANNER_MAX // BANNER_STEP)):
            self.check_worker()
            self.sleep(BANNER_STEP)
            shot, data = self.grab()
            if is_detail(shot) and not has_ticker(shot):
                self.say(f'{what}: banner gone after about {i + 1} s; going on')
                self.action('banner', 'detail', f'no input; waited about {i + 1} s')
                return shot, data
        self.stop_with(f'{what}: the chat ticker banner did not clear in {BANNER_MAX} s (no BACK is sent)')

    def leave_detail(self, slot, frame, detail_name, timing):
        """BACK from a banner-free detail page; returns the grid (frame, data). If the BACK opened the chat room,
        the one recovery input is a tap on its X; then the gates tell the detail page from the grid."""
        recovered = 0
        while True:
            self.action(detail_name, 'grid', 'input keyevent 4 (BACK)')
            t = self.clock()
            self.dev.back()
            timing['back'] = (timing['back'] or 0) + self.clock() - t
            t = self.clock()
            state = self.after_back(slot, frame)
            if state[0] == 'grid':
                timing['grid'] = (timing['grid'] or 0) + self.clock() - t
                return state[1], state[2]
            # the chat room is showing (state[1] is its X centre)
            if recovered >= RECOVER_SLOT or self.recoveries >= RECOVER_RUN:
                self.stop_with(f'Slot {slot}: the chat room opened again ({recovered} recovery in this slot, '
                               f'{self.recoveries} in this run); no further input')
            recovered += 1
            self.recoveries += 1
            x, y = state[1]
            self.say(f'Slot {slot}: BACK opened the chat room; recovery {self.recoveries}/{RECOVER_RUN}: one tap on its X at {x},{y}')
            self.action('chat room', 'detail or grid', f'input tap {x} {y} (X of the chat room, recovery {self.recoveries})')
            self.dev.tap(x, y)
            got = self.after_tap(slot, frame)
            if got[0] == 'grid':
                timing['grid'] = (timing['grid'] or 0) + self.clock() - t
                return got[1], got[2]
            # the detail page is back: step 1 again (banner wait), then BACK once more
            self.clear_ticker(got[1], got[2], f'Slot {slot}')

    def after_back(self, slot, frame):
        """Capture until the state is clear: ('grid', frame, data), ('chat', (x, y)) or stop."""
        for attempt in range(5):
            if attempt:
                self.sleep(.45)
            new, new_data = self.grab()
            if is_grid(new) and same_list(new, frame):
                return 'grid', new, new_data
            at = chat_room(new)
            if at:
                return 'chat', at
            if not is_detail(new) and not is_grid(new):
                got = self.wait_for(lambda f: (is_grid(f) and same_list(f, frame)) or chat_room(f) is not None,
                                    f'Slot {slot} after BACK', fast=FAST_SPAN)
                if got is None:
                    self.stop_with(f'Slot {slot}: unexpected screen after BACK')
                at = chat_room(got[0])
                return ('chat', at) if at else ('grid', got[0], got[1])
        self.stop_with(f'Slot {slot}: the grid did not return after BACK (no second BACK is sent)')

    def after_tap(self, slot, frame):
        """After the X tap: ('grid', frame, data) or ('detail', frame, data); the chat room again, or anything
        else, stops (no second tap)."""
        for attempt in range(5):
            if attempt:
                self.sleep(.45)
            new, new_data = self.grab()
            if is_grid(new) and same_list(new, frame):
                return 'grid', new, new_data
            if is_detail(new):
                return 'detail', new, new_data
            if chat_room(new) is None and not is_grid(new):
                got = self.wait_for(lambda f: (is_grid(f) and same_list(f, frame)) or is_detail(f),
                                    f'Slot {slot} after the chat room X')
                if got is None:
                    self.stop_with(f'Slot {slot}: unexpected screen after the chat room X')
                return ('grid' if is_grid(got[0]) else 'detail'), got[0], got[1]
        self.stop_with(f'Slot {slot}: neither the detail page nor the grid after the chat room X (no second tap)')

    def end_of_list_stop(self, missing, what):
        """The list ended and the slots MISSING have no decision. Name the cells that the grid detection never found (work order 117, issue #34)."""
        hidden = [slot for slot in missing if slot in self.undetected]
        why = ''
        if hidden:
            why = (f'. The grid detection did not find the cell of slot(s) {hidden[:8]}, so they were never pressed: '
                   f'look at {", ".join(self.undetected[slot] for slot in hidden[:8])}')
        self.stop_with(f'End of the list but {len(missing)} slots {what} (first {missing[0] if missing else "?"}){why}')

    # --- scroll
    def scroll(self, frame, offset):
        self.check_worker()
        self.expect_grid(frame)  # the frame this swipe is computed from must be the verified grid
        self.action('grid', 'grid', f"input swipe {GEO['swipe_x']} {GEO['swipe_from_y']} {GEO['swipe_x']} {GEO['swipe_to_y']} (scroll)")
        self.dev.swipe(GEO['swipe_x'], GEO['swipe_from_y'], GEO['swipe_x'], GEO['swipe_to_y'], GEO['swipe_ms'])
        self.sleep(.7)
        new, data = self.settle_grid(*self.grab(), 'after scroll')
        shift, votes = measure_shift(frame, new, forward=True)
        if shift <= 2:
            self.sleep(.5)
            new, data = self.settle_grid(*self.grab(), 'after scroll')
            shift, votes = measure_shift(frame, new, forward=True)
        if shift > 1100:
            self.stop_with(f'Scroll moved {shift} px for a {GEO["swipe_from_y"] - GEO["swipe_to_y"]} px swipe')
        return new, data, shift

    # --- main
    def scan(self):
        t0 = self.clock()
        self.t0, self.new_count = t0, 0
        try:
            return self._scan(t0)
        except ScanStop as stop:
            self.say(f'STOP: {stop}')   # work order 117: the log of the live run of 2026-12-13 did not say why it stopped
            self.report_early_stop(t0)
            raise

    def report_early_stop(self, t0):
        """A run that stops early still reports the measured seconds per card."""
        self.finish_worker()
        count = self.new_count
        elapsed = self.clock() - t0
        per = round(elapsed / count, 1) if count else None
        self.timing_report()
        self.say(f'STOPPED EARLY: {count} new slots in {elapsed:.0f} s = '
                 f'{f"{per} s per card" if per is not None else "no card finished, no seconds per card"}')
        self.save_state(stopped_after_slots=count, seconds_per_card=per)

    def _scan(self, t0):
        frame, anchor = self.start()
        self.say(f'backpack {anchor[0]} sorted by {anchor[1]}; {len(self.recorded)} slots already in the checkpoint; '
                 f'wiki fetch {"ON (read-only wiki requests)" if self.fetch else "OFF (cache only; resolve later with inventory.py resolve)"}')
        self.save_state(anchor=anchor, total=self.total)
        self.start_worker()
        try:
            frame = self.to_top(frame)
            data = None
            offset = 0
            while True:
                if data is None:
                    frame, data = self.grab()
                frame, data = self.settle_grid(frame, data, 'scan')
                rows = self.rows_of(frame, offset)
                # Every frame: saved portraits (this run and the checkpoint) must sit at their slot numbers.
                self.verify_overlap(frame, rows)
                for r in rows:
                    if not r['usable']:
                        continue
                    for col, cx in r['cells'].items():
                        slot = 5 * r['abs'] + col + 1
                        if slot > self.total or slot in self.recorded or slot in self.attempted:
                            continue
                        if self.max_slots is not None and self.new_count >= self.max_slots:
                            return self.finish(t0, self.new_count, 'max-slots reached')
                        row_index = round((r['cy'] - FIRST_Y) / GEO['row_pitch'])
                        frame, data = self.do_slot(frame, data, slot, col, cx, r['cy'], row_index)
                        self.new_count += 1
                        self.save_state(total=self.total, last_slot=slot, offset=offset, attempted=len(self.attempted),
                                        refused=self.refused, serial=self.dev.serial,
                                        transport='wifi' if getattr(self.dev, 'allow_wifi', False) else 'usb')
                        if self.new_count % 25 == 0:
                            self.progress(t0, self.new_count)
                if all(s in self.attempted or s in self.recorded for s in range(1, self.total + 1)):
                    return self.finish(t0, self.new_count, 'all slots handled')
                frame, data, shift = self.scroll(frame, offset)
                if shift <= 2:
                    missing = [s for s in range(1, self.total + 1) if s not in self.attempted and s not in self.recorded]
                    self.end_of_list_stop(missing, 'are unscanned')
                if shift < 500:
                    # A short move is legal only at the end of the list: the next swipe must not move.
                    frame, data, more = self.scroll(frame, offset + shift)
                    if more > 2:
                        self.stop_with(f'Short scroll ({shift} px) but the list moved again ({more} px): shift unreliable')
                offset += shift
                self.save_state(offset=offset)
        finally:
            self.finish_worker()

    def progress(self, t0, count):
        elapsed = self.clock() - t0
        left = self.total - len(self.attempted | set(self.recorded))
        self.say(f'{len(self.attempted | set(self.recorded))}/{self.total} slots; {count} new; '
                 f'{elapsed / max(count, 1):.1f} s per card; about {left * elapsed / max(count, 1) / 60:.0f} min left; '
                 f'refused {len(self.refused)}')

    def finish(self, t0, count, reason):
        self.finish_worker()
        self.check_worker()   # issue #111: the last slots are recorded after the last look of the loop; an error there is no DONE
        self.timing_report()
        elapsed = self.clock() - t0  # the phone loop only; the wiki pass below is not part of it
        self.resolve_pending()
        done = [s for s, r in self.results.items() if r]
        pending = [s for s in done if self.results[s].get('status') == 'pending']
        self.say(f'DONE ({reason}): {count} new slots in {elapsed:.0f} s = {elapsed / max(count, 1):.1f} s per card; '
                 f'recorded {len(done)}, pending identity {len(pending)}, refused {len(self.refused)}'
                 + (f', copies with the same detail page {len(self.copies)}' if self.copies else ''))
        self.save_state(total=self.total, finished=reason, refused=self.refused, seconds_per_card=round(elapsed / max(count, 1), 2))
        return dict(new=count, recorded=len(done), pending=len(pending), refused=list(self.refused),
                    seconds_per_card=round(elapsed / max(count, 1), 2), reason=reason)


def make_anchors(grid_png, detail_png):
    """Re-cut the anchor images from a saved normal grid and a saved full detail (new game version)."""
    g, d = cv2.imread(str(grid_png)), cv2.imread(str(detail_png))
    meta = json.loads((ANCHORS / 'anchors.json').read_text(encoding='utf-8'))
    for name, m in meta['anchors'].items():
        image = d if name.startswith('detail') else g
        cv2.imwrite(str(ANCHORS / f'{name}.png'), image[m['y']:m['y'] + m['h'], m['x']:m['x'] + m['w']])
    _anchor.cache_clear()
    _edge.cache_clear()
    print('Anchors rewritten; check them against the frames before a scan.')


def check_only(device, reader):
    """No input: ready checks, one capture, grid detection and the header count."""
    device.start_checks()
    device.ready()
    frame = decode(device.screencap())
    info = dict(grid=is_grid(frame), detail=is_detail(frame))
    if info['grid']:
        info['header'] = inv.header(reader, frame)
        info['rows'] = [dict(top=r['top'], cells=len(r['cells']), usable=r['usable']) for r in detect_grid(frame)]
    return info


def update_main(a):
    """scan_backpack.py --update RUN_OLD RUN_NEW [--sort-check] (see update_scan.py)."""
    import update_scan
    old, run = (path.resolve() for path in a.update)
    if a.run is not None:
        print('STOPPED: with --update give only RUN_OLD RUN_NEW.', file=sys.stderr)
        return 2
    if old == run or run.is_relative_to(old) or old.is_relative_to(run):
        print('STOPPED: RUN_NEW must be a different directory than RUN_OLD, not inside it and not around it.', file=sys.stderr)
        return 2
    lock = run / '.inventory.lock'
    locked = False
    try:
        index = update_scan.OldIndex(old, allow_pending=a.allow_pending_old)
        reader = inv.screen.engine()
        device = Device(allow_wifi=a.allow_wifi, capture_limit=a.wifi_capture_limit)
        if a.sort_check:   # no input and nothing written
            info = check_only(device, reader)
            if not info.get('grid'):
                print('STOPPED: not the ordinary backpack grid.', file=sys.stderr)
                return 2
            why = update_scan.sort_difference(index.anchor, info['header'])
            print(json.dumps(dict(sort_now=info['header'][1:], sort_old=(index.anchor or [])[1:], same=not why, difference=why), ensure_ascii=False))
            return 2 if why else 0
        if a.check:
            print(json.dumps(check_only(device, reader), ensure_ascii=False))
            return 0
        run.mkdir(parents=True, exist_ok=True)
        try:
            with lock.open('x', encoding='utf-8'):
                locked = True
        except FileExistsError:
            print(f'{lock} exists: another operator is active, or a stale lock after a crash (remove only after checking).')
            return 2
        scanner = update_scan.UpdateScanner(device, run, reader, index, allow_sort_change=a.allow_sort_change,
                                            fetch=a.fetch, max_slots=a.max_slots, debug=a.debug)
        result = scanner.scan()
        print(json.dumps(result, ensure_ascii=False))
        print(f'Next: inventory.py resolve {run} [--fetch] (pending identities, no phone); update.json in {run}; '
              f'export: update_scan.py export {old} {run} DEST.')
        return 3 if result['refused'] or not result['update']['complete'] else 0
    except (ScanStop, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    finally:
        if locked:
            lock.unlink(missing_ok=True)


def main(argv=None):
    utf8_console()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=inv._help('scan_backpack'))
    p.add_argument('run', type=Path, nargs='?', help='A new run directory, or an existing scan to resume (not with --update).')
    p.add_argument('--max-slots', type=int, help='Scan only N new slots (a short live trial).')
    p.add_argument('--fetch', action='store_true', help='Fetch missing numbered wiki entries during the scan (read-only wiki requests; default OFF = cache only, '
                   'pending slots are resolved later with: inventory.py resolve RUN --fetch).')
    p.add_argument('--debug', action='store_true', help='Log the time breakdown of every slot (press, detail, BACK, grid).')
    p.add_argument('--allow-wifi', action='store_true', help='Allow a Wi-Fi ADB phone (TOS_SERIAL must be its pinned IPv4:port). Default: USB only. '
                   'Every adb call has a timeout; a lost connection or a capture slower than --wifi-capture-limit stops the run before the next input; no input is repeated.')
    p.add_argument('--wifi-capture-limit', type=lambda v: float(v) if 0 < float(v) <= 30 else p.error('--wifi-capture-limit must be above 0 and at most 30 s'), default=WIFI_CAPTURE_LIMIT, metavar='SEC', help='With --allow-wifi: stop when one capture takes longer (default %(default)s).')
    p.add_argument('--update', nargs=2, type=Path, metavar=('RUN_OLD', 'RUN_NEW'), help='Update scan: walk the grid once, compare every portrait with the saved crops of RUN_OLD '
                   '(read-only) and open only the cards that are new; results in RUN_NEW (update.json). See the help text.')
    p.add_argument('--sort-check', action='store_true', help='With --update: send no input; read the sort label and compare it with RUN_OLD (exit 0 same, 2 different).')
    p.add_argument('--allow-sort-change', action='store_true', help='With --update: go on although the sort differs from RUN_OLD.')
    p.add_argument('--allow-pending-old', action='store_true', help='With --update: accept unresolved rows in RUN_OLD (default: refuse).')
    p.add_argument('--check', action='store_true', help='Send no input: checks, one capture, grid detection, count.')
    p.add_argument('--make-anchors', nargs=2, metavar=('GRID_PNG', 'DETAIL_PNG'), help='Re-cut anchors for a new game version.')
    a = p.parse_args(argv)
    if a.make_anchors:
        make_anchors(*map(Path, a.make_anchors))
        return 0
    if a.update:
        return update_main(a)
    if a.sort_check or a.allow_sort_change or a.allow_pending_old:
        p.error('--sort-check, --allow-sort-change and --allow-pending-old need --update RUN_OLD RUN_NEW')
    if a.run is None:
        p.error('RUN is required (or use --update RUN_OLD RUN_NEW)')
    run = a.run.resolve()
    run.mkdir(parents=True, exist_ok=True)
    lock = run / '.inventory.lock'
    try:
        with lock.open('x', encoding='utf-8'):
            pass
    except FileExistsError:
        print(f'{lock} exists: another operator is active, or a stale lock after a crash (remove only after checking).')
        return 2
    try:
        reader = inv.screen.engine()
        device = Device(allow_wifi=a.allow_wifi, capture_limit=a.wifi_capture_limit)
        if a.check:
            print(json.dumps(check_only(device, reader), ensure_ascii=False))
            return 0
        scanner = Scanner(device, run, reader, fetch=a.fetch, max_slots=a.max_slots, debug=a.debug)
        result = scanner.scan()
        print(json.dumps(result, ensure_ascii=False))
        print(f'Next: inventory.py resolve {run} [--fetch] (pending identities, no phone); inventory.py status {run}; inventory.py questions {run}.')
        return 3 if result['refused'] else 0
    except (ScanStop, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    finally:
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    sys.exit(main())
