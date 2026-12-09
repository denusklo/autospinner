"""Scan the ordinary backpack in one command, without a model in the loop (read-only).

Per slot: fresh grid, long-press only that portrait (900 ms), detail page, record through
inventory.record, BACK, grid check. The only inputs are that long-press, the scroll swipe inside the
grid and BACK. Any other screen, dialog or selection mode stops the run with no further input.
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


def utf8_console():
    """Make stdout and stderr UTF-8 whatever the console code page is (the 'charmap' failure class)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')


class ScanStop(Exception):
    """A guard refused to go on. No further input is sent."""


# ---------------------------------------------------------------- device

class Device:
    """Pinned ADB device. Every input is preceded by an awake and foreground check."""

    def __init__(self, serial=None):
        self.serial = serial or os.environ.get('TOS_SERIAL')
        if not self.serial:
            raise ScanStop('Set TOS_SERIAL to the verified USB phone serial.')
        self.adb = ['adb', '-s', self.serial]

    def run(self, *args, timeout=15):
        return subprocess.run(self.adb + list(args), capture_output=True, timeout=timeout, check=True).stdout

    def start_checks(self):
        inv.require_usb(self.adb)
        import drag
        drag.capture_ready(self.adb)

    def ready(self):
        out = self.run('shell', 'dumpsys power | grep mWakefulness; dumpsys window | grep mCurrentFocus', timeout=15)
        if not re.search(rb'\bmWakefulness=Awake\b', out):
            raise ScanStop('Phone is not awake. Do not unlock it.')
        if not PACKAGE_FOCUS.search(out):
            raise ScanStop('Game is not in the foreground.')

    def screencap(self):
        return self.run('exec-out', 'screencap', '-p', timeout=20)

    def longpress(self, x, y, ms):
        self.ready()
        self.run('shell', 'input', 'swipe', *map(str, (x, y, x, y, ms)), timeout=10 + ms / 1000)

    def swipe(self, x1, y1, x2, y2, ms):
        self.ready()
        self.run('shell', 'input', 'swipe', *map(str, (x1, y1, x2, y2, ms)), timeout=10 + ms / 1000)

    def back(self):
        self.ready()
        self.run('shell', 'input', 'keyevent', '4', timeout=10)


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


def crop_matches(frame, col, cy, crop):
    """The saved portrait of a recorded slot appears at its expected cell in this frame."""
    now = portraits.portrait(frame, col, 0, cy)
    score = float(cv2.matchTemplate(now, crop, cv2.TM_CCOEFF_NORMED)[0, 0])
    return score >= .9 or float(np.abs(now.astype(np.int16) - crop.astype(np.int16)).mean()) < 6


# ---------------------------------------------------------------- scanner

def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


class Scanner:
    def __init__(self, device, run, reader, *, recorder=inv.record, header=inv.header, fetch=False,
                 max_slots=None, sleep=time.sleep, say=None, clock=time.monotonic):
        self.dev, self.run, self.reader = device, Path(run), reader
        self.recorder, self.header, self.fetch, self.max_slots = recorder, header, fetch, max_slots
        self.sleep, self.clock = sleep, clock
        self.say = say or self._say
        self.attempted, self.crops, self.refused = set(), {}, []
        self.jobs, self.worker_error, self.worker, self.refused_streak = queue.Queue(), None, None, 0
        self.results = {}
        self.last_frame = None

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
        data = self.dev.screencap()
        frame = decode(data)
        if name:
            (self.run / name).write_bytes(data)
        self.last_frame = frame
        return frame, data

    def stop_with(self, message):
        name = f'stop-{datetime.now():%Y%m%d-%H%M%S}.png'
        if self.last_frame is not None:
            cv2.imwrite(str(self.run / name), self.last_frame)
        raise ScanStop(f'{message} (frame {name})')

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
                    result = self.recorder(self.run, slot, job['grid'], job['detail'], job['col'], job['row'],
                                           job['cy'], 'detail', self.reader, fetch=self.fetch)
                    self.results[slot] = result
                    self.refused_streak = 0
                except (ValueError, OSError) as exc:  # a refused pair is an unrecorded slot, not a crash
                    self.refused.append(slot)
                    self.results[slot] = None
                    self.say(f'slot {slot} refused by record: {exc}')
                    self.refused_streak += 1
                    streak = self.refused_streak
                    if streak >= 3:
                        self.worker_error = f'three refused slots in a row (last {slot}): {exc}'
                except BaseException as exc:  # noqa: BLE001 - report anything, never hide it
                    self.worker_error = f'{type(exc).__name__}: {exc}'
                    return
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def finish_worker(self):
        if self.worker:
            self.jobs.put(None)
            self.worker.join()

    # --- start / top
    def start(self):
        self.dev.start_checks()
        self.dev.ready()
        frame, _ = self.grab()
        if not is_grid(frame):
            self.stop_with('Not the ordinary backpack in normal mode (title or buttons differ)')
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
        free = shutil.disk_usage(self.run).free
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
            new, _ = self.grab()
            self.expect_grid(new)
            shift, _ = measure_shift(frame, new, forward=False, limit=1100)
            frame = new
            if shift <= 2:
                self.sleep(.4)
                again, _ = self.grab()
                self.expect_grid(again)
                if not same_list(frame, again):
                    frame = again
                    continue
                return frame
        self.stop_with('The list never reached the top')

    def expect_grid(self, frame):
        if not is_grid(frame):
            self.stop_with('Unexpected screen: not the ordinary backpack grid')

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
            out.append(dict(r, abs=int(k)))
        if offset == 0 and (not out or abs(out[0]['top'] - GEO['top_edge']) > 4):
            self.stop_with('The first row is not at the top edge of the list')
        return out

    def verify_overlap(self, frame, rows):
        """Recorded slots that are visible again must show their saved portrait at the expected cell."""
        checked = 0
        for r in rows:
            for col, cx in r['cells'].items():
                slot = 5 * r['abs'] + col + 1
                crop = self.crop_of(slot)
                if crop is None or not r['usable']:
                    continue
                if not crop_matches(frame, col, r['cy'], crop):
                    self.stop_with(f'Slot {slot} does not show its saved portrait: scroll position uncertain')
                checked += 1
        return checked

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

    # --- one slot
    def do_slot(self, frame, data, slot, col, cx, cy, row_index):
        self.check_worker()
        self.expect_grid(frame)  # no press unless the frame it is computed from passed the grid gate
        n = f's{slot:05d}'
        grid_name, detail_name = f'{n}-grid.png', f'{n}-detail.png'
        (self.run / grid_name).write_bytes(data)
        self.crops[slot] = portraits.portrait(frame, col, row_index, cy)
        self.action(grid_name, detail_name, f'input swipe {cx} {cy} {cx} {cy} {GEO["press_ms"]} (long press slot {slot})')
        self.dev.longpress(cx, cy, GEO['press_ms'])
        self.attempted.add(slot)
        detail = None
        for attempt in range(4):
            self.sleep(.3 if attempt == 0 else .4)
            shot, shot_data = self.grab()
            if is_detail(shot):
                detail = shot_data
                break
            if not is_grid(shot) or not same_list(shot, frame):
                self.stop_with(f'Slot {slot}: unexpected screen after the long press')
        if detail is None:
            self.stop_with(f'Slot {slot}: no card detail page after the long press')
        (self.run / detail_name).write_bytes(detail)
        self.jobs.put(dict(slot=slot, grid=grid_name, detail=detail_name, col=col, row=row_index, cy=cy))
        self.action(detail_name, 'grid', 'input keyevent 4 (BACK)')
        self.dev.back()
        for attempt in range(5):
            self.sleep(.35 if attempt == 0 else .45)
            new, new_data = self.grab()
            if is_grid(new) and same_list(new, frame):
                return new, new_data
            if not is_detail(new) and not is_grid(new):
                self.stop_with(f'Slot {slot}: unexpected screen after BACK')
        self.stop_with(f'Slot {slot}: the grid did not return after BACK (no second BACK is sent)')

    # --- scroll
    def scroll(self, frame, offset):
        self.check_worker()
        self.expect_grid(frame)  # the frame this swipe is computed from must be the verified grid
        self.action('grid', 'grid', f"input swipe {GEO['swipe_x']} {GEO['swipe_from_y']} {GEO['swipe_x']} {GEO['swipe_to_y']} (scroll)")
        self.dev.swipe(GEO['swipe_x'], GEO['swipe_from_y'], GEO['swipe_x'], GEO['swipe_to_y'], GEO['swipe_ms'])
        self.sleep(.7)
        new, data = self.grab()
        self.expect_grid(new)
        shift, votes = measure_shift(frame, new, forward=True)
        if shift <= 2:
            self.sleep(.5)
            new, data = self.grab()
            self.expect_grid(new)
            shift, votes = measure_shift(frame, new, forward=True)
        if shift > 1100:
            self.stop_with(f'Scroll moved {shift} px for a {GEO["swipe_from_y"] - GEO["swipe_to_y"]} px swipe')
        return new, data, shift

    # --- main
    def scan(self):
        t0 = self.clock()
        frame, anchor = self.start()
        self.say(f'backpack {anchor[0]} sorted by {anchor[1]}; {len(self.recorded)} slots already in the checkpoint')
        self.save_state(anchor=anchor, total=self.total)
        self.start_worker()
        try:
            frame = self.to_top(frame)
            data = None
            offset = 0
            new_count = 0
            while True:
                if data is None:
                    frame, data = self.grab()
                self.expect_grid(frame)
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
                        if self.max_slots is not None and new_count >= self.max_slots:
                            return self.finish(t0, new_count, 'max-slots reached')
                        row_index = round((r['cy'] - FIRST_Y) / GEO['row_pitch'])
                        frame, data = self.do_slot(frame, data, slot, col, cx, r['cy'], row_index)
                        new_count += 1
                        self.save_state(total=self.total, last_slot=slot, offset=offset, attempted=len(self.attempted),
                                        refused=self.refused, serial=self.dev.serial)
                        if new_count % 25 == 0:
                            self.progress(t0, new_count)
                if all(s in self.attempted or s in self.recorded for s in range(1, self.total + 1)):
                    return self.finish(t0, new_count, 'all slots handled')
                frame, data, shift = self.scroll(frame, offset)
                if shift <= 2:
                    missing = [s for s in range(1, self.total + 1) if s not in self.attempted and s not in self.recorded]
                    self.stop_with(f'End of the list but {len(missing)} slots are unscanned (first {missing[0]})')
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
        elapsed = self.clock() - t0
        done = [s for s, r in self.results.items() if r]
        pending = [s for s in done if self.results[s].get('status') == 'pending']
        self.say(f'DONE ({reason}): {count} new slots in {elapsed:.0f} s = {elapsed / max(count, 1):.1f} s per card; '
                 f'recorded {len(done)}, pending identity {len(pending)}, refused {len(self.refused)}')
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


def main(argv=None):
    utf8_console()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=inv._help('scan_backpack'))
    p.add_argument('run', type=Path, help='A new run directory, or an existing scan to resume.')
    p.add_argument('--max-slots', type=int, help='Scan only N new slots (a short live trial).')
    p.add_argument('--fetch', action='store_true', help='Fetch missing numbered wiki entries (network approval needed).')
    p.add_argument('--check', action='store_true', help='Send no input: checks, one capture, grid detection, count.')
    p.add_argument('--make-anchors', nargs=2, metavar=('GRID_PNG', 'DETAIL_PNG'), help='Re-cut anchors for a new game version.')
    a = p.parse_args(argv)
    if a.make_anchors:
        make_anchors(*map(Path, a.make_anchors))
        return 0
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
        device = Device()
        if a.check:
            print(json.dumps(check_only(device, reader), ensure_ascii=False))
            return 0
        scanner = Scanner(device, run, reader, fetch=a.fetch, max_slots=a.max_slots)
        result = scanner.scan()
        print(json.dumps(result, ensure_ascii=False))
        print(f'Next: inventory.py status {run}; inventory.py questions {run} (pending identities).')
        return 3 if result['refused'] else 0
    except (ScanStop, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    finally:
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    sys.exit(main())
