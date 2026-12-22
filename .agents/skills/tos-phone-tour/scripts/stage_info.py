"""Read the 關卡資訊 of a stage: every wave, every enemy, every bar (階段), every skill text, from the phone (work order 92).

  stage_info.py --out DIR [--serial S] [--known FILE] [--wiki es.json] [--resume] [--max-waves N] [--stage NAME]   walk the phone and read
  stage_info.py --dry FRAME [FRAME ...] [--json]                                                                  no phone: what would the walk do on these frames
  stage_info.py --probe [--serial S]                                                                              work order 98, NO input: the screen with the score of every anchor, 10 captures of each kind, READY or NOT READY

START: the operator opens 戰鬥準備 of the stage (from the stage list: tap the difficulty row; the helper list and the refill offer are NOT handled: the tool
stops on them). The tab 關卡資訊 may be open or not (the tool taps the tab). It ends on the same screen; 確定 is never tapped.

READ-ONLY BY CONSTRUCTION (`Guard`): every tap and every swipe goes through `Pilot`. Before it, a fresh stable capture is classified by pictures (`stage_reader.classify`:
戰鬥準備 with the 關卡資訊 list / 敵技總覽 / 戰鬥準備 with the 隊伍資訊 tab; anything else is `unknown`). The point must lie inside the allowed box of THAT kind of input on THAT screen: a row of the list at x 280-320, a portrait at
y 1240-1280 (both inside y 1000-1945; never the 確定 button, the orb, the arrow at the right edge or a tab), the tab 關卡資訊 on the team tab, the back arrow on 敵技總覽. The
check uses a fresh stable capture taken directly before the input (no reuse; with the option --carry-witness the last capture of the look before it is the first of the pair, see `Pilot.look`), the target (row, wave row, portrait) must be found in THAT frame, and the input is written to
taps.log BEFORE it is sent (`SEND ...`). A swipe shorter than 40 px is refused (it would be a tap). An unknown
screen (stage list, helper list, a dialog, a refill offer, a battle) ends the run with exit 3, one line and NO tap. The game is a 1080x2340 panel: another size also stops.

WALK. The panel is one list. A wave row (WAVE n, BOSS, RANDOM) opens one wave (one at a time). The open wave shows its enemies as portraits (tap one to select it), the name,
CD and three numbers of the selected enemy, and below them the skill list that scrolls by itself. Every skill row is opened (tap the row, lowest first), the list is
scrolled until two captures are equal, a phase row (第 n 階段) opens one bar (its own numbers and skills) and the rows of the next bar come after it. Taps are made one at a time
and a capture follows each (wait for a stable frame, no long fixed sleeps). Texts are read from the FINAL view of each scroll position (all rows open), stitched by the measured
scroll. The OCR runs in a second thread while the walk goes on. Numbers are read from at least two captures and must agree.

RESUME AND BLOCKS (work order 94, issue 50): a wave whose portrait row is cut (more than 3 enemies) is BLOCKING until the operator reads it by hand. The block is read back from progress.json on
--resume (exit 6, the warning on top of STAGE-INFO.md and in STAGE-INFO.json `blocking`); `--clear-block WAVE --out DIR` (no phone) clears it after the hand reading and writes the outputs again.

STOPS (work order 97): every stop writes STAGE-INFO.json and STAGE-INFO.md for the waves that are read, marked INCOMPLETE (the wave where it stopped, why; the wave that was being read as PARTIAL), exit code not 0;
`--resume` goes on with the waves that are missing. A capture that is older than MAX_AGE (1.2 s) is thrown away and taken again (FRESH_TRIES = 5 in a row) before any input. A file STOP in --out ends the walk before the next input.
The inner swipe is 300 px (a full swipe scrolls about 313 px); the last row of a list, cut by the frame of the panel, is read from a view after the wave list was scrolled up (`peek_below`, `restore_top`).

EXIT: 0 done, 2 usage, 3 stopped on an unknown screen or a refused input (see the last line of taps.log: an input is logged BEFORE it is sent), 4 the walk did not converge
(limit reached, a screen that is never still, a wave row that cannot be read), 5 phone not ready or adb failed, 6 waves can be missing (a row seen and not read, the end of the list not proven, --max-waves reached, a count that differs from --expect-waves), 7 the STOP file of the operator or an error of the tool (work order 97).
Output (in --out): STAGE-INFO.json, STAGE-INFO.md, NEEDS-LOOK.md (crops of what needs the eye), WIKI-DIFF.md (with --wiki), taps.log, frames/, crops/.
"""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

import cv2
import numpy as np

import helptext
import stage_reader as R

HERE = Path(__file__).resolve().parent
SEED = HERE / 'stage_skills.json'
NAMES = HERE / 'stage_names.json'   # work order 97: known enemy names (hand readings)
EXIT_OK, EXIT_USAGE, EXIT_UNKNOWN, EXIT_LIMIT, EXIT_NOT_READY, EXIT_COUNT, EXIT_ERROR = 0, 2, 3, 4, 5, 6, 7   # 7 (work order 97): the STOP file of the operator, or an error of the tool itself

TAB_INFO = (560, 925, 1020, 965)         # the tab 關卡資訊 (only tapped on the team tab)
OVERVIEW_OUT = (14, 1450, 60, 1490)      # the back arrow of 敵技總覽
BAND_TOP = 996                           # y of the rule of the open wave when it sits at the top of the list
# Work order 97: the live run showed that a swipe of 400 px scrolls the skill list by about 417 px (6 pairs of recorded views: 416 to 419), and the window that measures the scroll is 430 px
# high: two views then overlap by about 12 px and the scroll could not be measured on 10 of 14 sections (the text of two skills ran together). A swipe of 300 px scrolls about 313 px: the
# views overlap by about 100 px, and a row that is cut at the edge of one view shows whole in the next.
INNER_SWIPE = (540, 1900, 540, 1600, 600)
SCROLL_GAIN = 1.043
OUTER_START = 1290


class StopWalk(Exception):
    """The walk ends here. `code` is the exit code, `line` the one line that says why."""

    def __init__(self, code, line):
        super().__init__(line)
        self.code, self.line = code, line


# ---------------------------------------------------------------------------------------------------------------- the guard
def _inside(x, y, box):
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


class Guard:
    """The one place that decides whether an input is allowed. Pure: screen name and points in, an error text or None out. Every kind of input has its own small box
    (a row tap: x 280-320; a portrait tap: y 1240-1280), so the rest of the list, the orb at the top right and every button stay out of reach."""

    BOX = {'header': (280, 1000, 320, 1945), 'band': (280, 1000, 320, 1945), 'portrait': (60, 1240, 1000, 1280)}
    SWIPE_BOX = (60, 1000, 1000, 1945)
    OVERVIEW_LIST = (60, 1060, 1000, 1940)
    MIN_SWIPE = 40   # a shorter swipe is a tap or a long press

    @classmethod
    def tap(cls, screen, kind, x, y):
        if screen == 'wave_panel':
            if kind in cls.BOX and _inside(x, y, cls.BOX[kind]):
                return None
        elif screen == 'team_tab':
            if kind == 'tab_info' and _inside(x, y, TAB_INFO):
                return None
        elif screen == 'overview':
            if kind == 'overview_out' and _inside(x, y, OVERVIEW_OUT):
                return None
        else:
            return f'screen is {screen}: no tap'
        return f'tap {kind} at {x},{y} is not allowed on {screen}'

    @classmethod
    def swipe(cls, screen, x1, y1, x2, y2):
        box = cls.SWIPE_BOX if screen == 'wave_panel' else cls.OVERVIEW_LIST if screen == 'overview' else None
        if box and all(_inside(x, y, box) for x, y in ((x1, y1), (x2, y2))) and abs(x1 - x2) + abs(y1 - y2) >= cls.MIN_SWIPE:
            return None
        return f'swipe {x1},{y1}->{x2},{y2} is not allowed on {screen}'


# ---------------------------------------------------------------------------------------------------------------- devices
def decode_raw(data, size=(1080, 2340)):
    """`adb exec-out screencap` (no -p): a header of 12 bytes (width, height, format; 16 bytes with the colour space on Android 10 and later; unsigned 32 bit, little endian), then
    width x height x 4 bytes RGBA (format 1). The frame as BGR, or None when the size, the format or the length is not what a 1080x2340 screen gives (the caller stops)."""
    for head in (16, 12):
        if len(data) != head + size[0] * size[1] * 4:
            continue
        w, h, fmt = (int.from_bytes(data[i:i + 4], 'little') for i in (0, 4, 8))
        if (w, h, fmt) != (size[0], size[1], 1):
            return None
        rgba = np.frombuffer(data, np.uint8, offset=head).reshape(h, w, 4)
        return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)
    return None


AGE_MARGIN = 0.25   # work order 98: the probe says a capture kind is fast enough when its slowest capture plus this margin (the classification and the send) is within MAX_AGE. Advice only: the rule of the walk is MAX_AGE alone
BANDS = 6           # the probe tells where on the screen two captures of the same moment differ (6 horizontal bands)


def _band_share(a, b, thr=8):
    """The share (percent) of the pixels that differ by more than `thr` in each of BANDS horizontal bands of the frame, and over all of it."""
    d = (cv2.absdiff(a, b) > thr).any(axis=2)
    h = d.shape[0] // BANDS
    return round(float(d.mean()) * 100, 3), [round(float(d[i * h:(i + 1) * h].mean()) * 100, 2) for i in range(BANDS)]


def probe_kinds(device, say=print, n=10, clock=None):
    """Work order 98, no input. n captures of each kind (png and raw), taken ALTERNATELY (png, raw, png, raw, ...) so that both kinds see the same screen at nearly the same time. For each kind: the seconds
    of every capture, and how many of the n-1 pairs of consecutive captures are 'the same picture' by the rule of the walk (`R.view_equal`, the stable part of the panel, fewer than 0.3 % of the pixels
    differ by more than 24 gray levels). Then the cross-kind diagnosis: the last png frame against the raw frame taken right after it (share of the pixels that differ by more than 8 over the whole
    frame and in 6 horizontal bands, the mean signed colour offset), next to the same measure between two frames of ONE kind: a difference that sits in one band (the HUD orb, the ability bar)
    is an animation, a difference that sits everywhere is the format. The walk never compares frames of two kinds. Returns a dict."""
    clock = clock or time.monotonic   # looked up at the call: a test replaces `time`
    times, still, last, prev = {'png': [], 'raw': []}, {'png': 0, 'raw': 0}, {}, {}
    pairs, errors = {'png': 0, 'raw': 0}, {}
    for _ in range(n):
        for mode in ('png', 'raw'):
            if mode in errors:
                continue
            t = clock()
            try:
                frame = device.capture(mode)
            except StopWalk as stop:   # review round 1 (Low): a raw capture that does not decode does not end the probe before png is judged
                errors[mode] = stop.line
                continue
            times[mode].append(round(clock() - t, 2))
            if mode in prev:
                pairs[mode] += 1
                if R.view_equal(prev[mode], frame, tol=0.003):
                    still[mode] += 1
            prev[mode] = last[mode] = frame
    for mode in ('png', 'raw'):
        if mode in errors:
            say(f'capture {mode}: FAILED: {errors[mode]}')
            continue
        say(f'capture {mode}: {times[mode]} s (min {min(times[mode]):.2f}, mean {sum(times[mode]) / n:.2f}, max {max(times[mode]):.2f}); '
            f'{still[mode]} of {pairs[mode]} pairs of consecutive captures are the same picture (the walk rule)')
    if errors:
        return dict(times=times, still=still, pairs=pairs, last=last, errors=errors, cross=None)
    whole, bands = _band_share(last['png'], last['raw'])
    sign = (last['raw'].astype(np.int16) - last['png'].astype(np.int16))[R.PANEL[1]:R.PANEL[3], 60:880].reshape(-1, 3).mean(axis=0)
    say(f'last png frame against the raw frame taken right after it: {whole} % of all pixels differ by more than 8; per band (top to bottom) {bands} %; '
        f'mean colour offset raw minus png in the panel (B, G, R): {[round(float(v), 2) for v in sign]}')
    ok_panel = R.view_equal(last['png'], last['raw'], tol=0.003)
    say(f'  in the part of the panel that the walk compares: {"the same picture" if ok_panel else "NOT the same picture"} (the walk never compares a png frame with a raw frame)')
    return dict(times=times, still=still, pairs=pairs, last=last, errors={}, cross=dict(whole=whole, bands=bands, offset=[float(v) for v in sign], same_panel=ok_panel))


def anchor_lines(frame):
    """Lines for the probe: the screen and the score of every anchor on this frame."""
    screen, why = R.classify(frame)
    lines = [f'screen: {screen} ({why})', f'tab (colour): {R.tab_state(frame)}']
    for a in R.anchors():
        m = R.match_anchor(frame, a)
        lines.append(f'  anchor {a["name"]:<15} score {m["score"]:.3f} (needs {a["min_score"]})  brightness ratio {m["ratio"]:.2f} (needs 0.88 to 1.12)  {"ok" if m["ok"] else "NO"}   [{a.get("role", "core")}]')
    return screen, why, lines


def probe(device, say=print, n=10, clock=None):
    """Work order 98: ONE read-only command to run first on the phone (`stage_info.py --probe`). It prints the screen that it sees with the score of every anchor, the capture times and the equality of
    consecutive captures of each kind, the cross-kind diagnosis, and one last line: `READY: ...` (and which --capture to use) or `NOT READY: <every reason>`, so that a stop like the one of 2026-12-20
    (an anchor of 0.838) costs ten seconds and not a session. Sends no input. Returns (ready, kind or None, reasons)."""
    data = probe_kinds(device, say, n, clock)
    reasons, usable = [], {}
    shown = False
    for mode in ('png', 'raw'):
        if mode in data['errors']:
            usable[mode] = [f'the capture failed: {data["errors"][mode]}']
            say(f'kind {mode}: NOT usable: ' + usable[mode][0])
            continue
        frame = data['last'][mode]
        screen, why, lines = anchor_lines(frame)
        if not shown:
            for line in lines:
                say(line)
            shown = True
        elif 'png' in data['last'] and screen != R.classify(data['last']['png'])[0]:
            say(f'raw frame: screen {screen} ({why}) but the png frame says {R.classify(data["last"]["png"])[0]}: the anchors do not read a raw frame as a png frame')
        why_not = []
        if mode == 'raw' and data['cross'] is None:   # review 98 round 2, finding 3 (work order 115): no png result, so raw was never compared with png: raw is NOT usable
            why_not.append('raw was not compared with png (the png capture failed), so it is not known that the anchors and the equality rule read a raw frame like a png frame')
        elif mode == 'raw' and not data['cross']['same_panel']:
            why_not.append('the raw frame and the png frame of the same moment are NOT the same picture in the part of the panel that the walk compares: the limits of the anchors and of the equality rule were measured on png')
        if screen not in ('wave_panel', 'team_tab', 'overview'):
            why_not.append(f'the screen is not one that the walk starts on ({why})')
        slow = max(data['times'][mode])
        if slow + AGE_MARGIN > MAX_AGE:
            why_not.append(f'the slowest capture took {slow:.2f} s: with {AGE_MARGIN} s for the classification and the send it is over the age limit of {MAX_AGE} s, so every input would be retaken')
        if data['still'][mode] < data['pairs'][mode]:
            why_not.append(f'only {data["still"][mode]} of {data["pairs"][mode]} pairs of consecutive captures are the same picture: the screen moves (animation, a popup) or the kind is noisy')
        usable[mode] = why_not
        say(f'kind {mode}: ' + ('usable' if not why_not else 'NOT usable: ' + '; '.join(why_not)))
    kind = next((m for m in ('png', 'raw') if not usable[m]), None)
    if kind:
        say(f'READY: use {"the default (--capture png)" if kind == "png" else "--capture raw"} (this probe ran on 戰鬥準備: stage_entry.py starts on the stage list, give it the same --capture)')
        return True, kind, []
    reasons = [f'{m}: ' + '; '.join(usable[m]) for m in ('png', 'raw')]
    say('NOT READY: ' + ' | '.join(reasons))
    return False, None, reasons


def probe_capture(device, say=print, n=5, clock=None):
    """The probe of work order 97 (`--probe-capture`): the capture part only. Work order 98: the comparison is the one of `probe_kinds` (the old one compared the whole frame of a png capture with a raw capture that was
    taken seven seconds later, and counted an animation as a difference of the format). Returns {mode: [seconds]}."""
    return probe_kinds(device, say, n, clock)['times']


class AdbDevice:
    """The phone over adb (pinned serial through the seam of work order 69: a fake session never reaches a real device)."""

    def __init__(self, serial=None, capture='png'):
        from drag import adb_command, capture_ready
        self.mode = capture
        if serial:
            os.environ['TOS_SERIAL'] = serial
        self.adb = adb_command()
        try:
            capture_ready(self.adb)
        except Exception as error:   # not awake, game not in front, wrong size
            raise StopWalk(EXIT_NOT_READY, f'phone not ready: {error}') from error

    def _run(self, args, timeout):
        try:
            return subprocess.run(self.adb + args, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise StopWalk(EXIT_NOT_READY, f'STOP adb timed out ({" ".join(args[:3])}); the last input may or may not have arrived: look at the phone') from error
        except OSError as error:   # work order 98: adb itself could not be started
            raise StopWalk(EXIT_NOT_READY, f'STOP adb could not be run ({" ".join(args[:3])}): {error}; the last input may or may not have arrived: look at the phone') from error

    @property
    def kind(self):
        """The kind of picture that `capture()` gives: 'png' or 'raw'. A walk uses ONE kind (`Pilot` checks it on every capture)."""
        return self.mode

    def capture(self, mode=None):
        mode = mode or self.mode
        if mode == 'raw':   # work order 97: no PNG step on the phone (the phone's CPU is most of the 1 s of a capture); a wrong size or format is an error; raw against png was never measured on the phone (`--probe` does it)
            data = self._run(['exec-out', 'screencap'], 30).stdout
            frame = decode_raw(data)
            if frame is None:
                raise StopWalk(EXIT_NOT_READY, f'the raw screenshot has an unknown format ({len(data)} bytes): use --capture png')
            return frame
        data = self._run(['exec-out', 'screencap', '-p'], 30).stdout
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
        if frame is None:
            raise StopWalk(EXIT_NOT_READY, 'no picture from the phone')
        return frame

    def _input(self, args):
        """Work order 98: any failure of an input (adb exits with an error, times out, the USB drops: `device not found`) says that the input MAY HAVE BEEN SENT. The live run of 2026-12-20 lost the USB
        link during a tap and the tap landed. The tool never sends it again: the caller (`Pilot`) writes the line to taps.log and stops."""
        run = self._run(['shell', 'input'] + args, 15)
        if run.returncode != 0:
            text = (run.stderr or b'').decode('utf-8', 'replace').strip().splitlines()
            raise StopWalk(EXIT_NOT_READY, f'STOP adb input {args[0]} failed (exit {run.returncode}{": " + text[-1] if text else ""}); the input MAY HAVE BEEN SENT: inspect the phone')

    def tap(self, x, y):
        self._input(['tap', str(x), str(y)])

    def swipe(self, x1, y1, x2, y2, ms):
        self._input(['swipe', str(x1), str(y1), str(x2), str(y2), str(ms)])


def want_header(y):
    """The row at y is a closed skill or bar row in the frame (checked in the fresh frame before a tap)."""
    return lambda f: any(h['kind'] in ('skill', 'phase') and not h['expanded'] and abs(h['y'] - y) <= 8 for h in R.headers(f))


def want_band(y):
    return lambda f: any(not b['expanded'] and abs(b['tap'][1] - y) <= 8 for b in R.bands(f))


def want_portrait(x):
    return lambda f: any(not q['cut'] and abs(q['cx'] - x) <= 10 for q in R.portraits(f))


class Shot:
    __slots__ = ('id', 'frame', 'screen', 'why', 't')

    def __init__(self, id, frame, screen, why, t=0.0):
        self.id, self.frame, self.screen, self.why, self.t = id, frame, screen, why, t   # t: when the last screenshot of this look STARTED (time.monotonic)


FRESH_TRIES = 5     # work order 97: a capture that is too old is thrown away and taken again, up to this many times in a row, BEFORE any input
WITNESS_AGE = 3.0   # work order 97: the last capture of a look can be the first of the pair of the next look (no input in between) when it is at most this many seconds old
MAX_AGE = 1.2   # seconds from the start of the screenshot that an input is checked against to the moment it is sent (stage_entry.py, work order 95, sets its own: its classifier reads the screen by OCR)


class Pilot:
    """Capture, classify, guard, send, log. Nothing else sends input. Strict rules: the frame that an input is checked against is a fresh stable capture taken directly
    before it (no reuse of an older one; the proposal `carry` of work order 97 is the one exception: it is off by default, and with it a capture that was thrown away as too old is the first frame of the next pair, the frame of the input is always the NEW capture); the target of a tap is found again in THAT frame; the input is written to taps.log BEFORE it is sent.

    Work order 95: `stage_entry.py` reuses this class and changes only what it must, through four small hooks: `guard` (the class with the allowed boxes), `classify` (the screens it knows),
    `equal` (when two captures show the same screen) and `max_age`. Nothing else sends input there."""
    guard = Guard
    max_age = MAX_AGE
    stop_file = 'STOP'   # work order 97: a file of this name in the run folder ends the walk before the next input (`stage_entry.EntryPilot` has none: its exits are the ones of ENTER-A-STAGE.md)
    fresh_tries = FRESH_TRIES   # work order 97: see `_fresh`
    carry = False   # work order 97: see `look`. OFF by default: the rule of review 92 is two fresh captures before every input; `--carry-witness` turns the proposal on (the reviewer decides)
    fast_check = None   # work order 98: a hook for tools whose classifier is slow (the entry reads the screen by OCR): `fast_check(looked_frame, new_frame, looked_shot, point)` -> the new frame shows the same screen as the frame that the slow checks read (`point`: where a tap goes, or None).
                        # Set it and EVERY input goes out on a NEW pair of equal captures that are checked by pixels only and are at most `fast_age` old at the SEND, after the slow checks (the rule of work order 92 for every input, not only 確定)
    fast_age = MAX_AGE
    send_age = MAX_AGE   # work order 95: the capture must be at most this many seconds old at the moment of the SEND (checked AFTER `expect`, which may read the frame slowly). Work order 97 (review 97): the walk sets it too; a late frame is retaken like an old one

    def classify(self, frame):
        return R.classify(frame)

    def equal(self, a, b):
        return R.view_equal(a, b, tol=0.003)

    def __init__(self, device, out_dir, settle=0.3, max_actions=600, say=print, keep_all=False, gap=0.12, fast=False, carry=None):
        self.dev, self.out, self.settle, self.max_actions, self.say, self.keep_all, self.gap = device, Path(out_dir), settle, max_actions, say, keep_all, gap
        if carry is not None:
            self.carry = carry
        self.fast = fast   # one capture per look (no second capture to prove the frame is still): only after supervised runs showed that the panel is still after `settle`
        self.actions = 0
        self.frames_dir = self.out / 'frames'
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.log = open(self.out / 'taps.log', 'a', encoding='utf-8')
        # a resumed run goes on after the last frame number on disk: no frame of an earlier run is ever taken for a new one
        used = [int(m[1]) for f in self.frames_dir.iterdir() for m in [re.match(r'^(?:stop-)?(\d+)\.png$', f.name)] if m]
        self.counter = max(used, default=0)
        self.last = None
        self._witness = None   # (frame, start time) of the last capture, valid until an input is sent
        self.retakes = 0       # work order 97: captures thrown away because they were too old
        self._kind = None      # work order 98: the kind of capture ('png' or 'raw') of this walk: one kind for both captures of a pair and for the classification
        self.unseen = None     # work order 98: the input whose result was not captured yet (a capture that fails after it must say so)

    def close(self):
        self.log.close()

    def _save(self, frame):
        self.counter += 1
        return self.counter

    def look(self, tries=6, expect_known=True):
        """A stable capture (two captures in a row show the same panel; a panel that never gets still in `tries` captures ends the walk) and its screen. Stops on an
        unknown screen."""
        prev, frame, t, still = None, None, 0.0, self.fast
        if self.carry and not self.fast and self._witness is not None and time.monotonic() - self._witness[1] <= WITNESS_AGE:
            # Work order 97 (speed): no input was sent since the last capture, so that capture is the first of the pair: ONE new capture proves that the panel is still. The frame that an input
            # is checked against is still the NEW capture (its own age counts), never the witness.
            prev = self._witness[0]
        for _ in range(1 if self.fast else tries):
            t = time.monotonic()
            frame = self._capture()
            self._witness = (frame, t)
            if prev is not None and self.equal(prev, frame):
                still = True
                break
            prev = frame
            time.sleep(self.gap)
        if not still:
            self.log.write(f'STOP the screen is never still ({tries} captures differ)\n')
            self.log.flush()
            raise StopWalk(EXIT_LIMIT, f'STOP the screen is never still ({tries} captures differ): animation, a popup or a slow phone; the last line of taps.log says what was sent')
        screen, why = self.classify(frame)
        shot = Shot(self._save(frame), frame, screen, why, t)
        self.last = shot
        if expect_known and screen == 'unknown':
            self.stop_unknown(shot)
        return shot

    def _capture(self):
        """ONE capture of the walk's kind. Work order 98: (1) the kind is the same for the whole walk (a device that changes its kind ends the walk: a png frame and a raw frame are never compared, the anchors and
        the equality rule were measured on one kind); (2) a capture that fails after an input says that the input WAS sent and that nobody knows the screen."""
        try:
            frame = self.dev.capture()
        except StopWalk as stop:
            if self.unseen:
                self.log.write(f'INPUT RESULT UNKNOWN: the capture after {self.unseen} failed: {stop.line}\n')
                self.log.flush()
                raise StopWalk(stop.code, f'{stop.line}; the input {self.unseen} WAS SENT before this capture and its result is not known: inspect the phone; the tool does NOT repeat it') from stop
            raise
        self.unseen = None
        kind = getattr(self.dev, 'kind', None)
        if self._kind is None:
            self._kind = kind
        elif kind != self._kind:
            self.log.write(f'STOP the capture kind changed from {self._kind} to {kind}\n')
            self.log.flush()
            raise StopWalk(EXIT_ERROR, f'STOP the capture kind changed from {self._kind} to {kind} inside one walk: frames of two kinds are never compared; nothing was sent')
        return frame

    def _deliver(self, name, *args):
        """THE place where an input leaves the tool (a tap or a swipe; there is no key). Work order 98: if adb fails in the middle of it, or anything else does, the input MAY HAVE BEEN SENT: the line
        `INPUT UNCERTAIN` goes to taps.log, the walk stops, and the input is NEVER repeated (no retry, no resend: the USB link of the second live run dropped during a tap and the tap landed)."""
        what = f'{name} ' + ','.join(str(a) for a in args)
        try:
            getattr(self.dev, name)(*args)
        except StopWalk as stop:
            self._uncertain(what, stop.line, stop.code)
        except (Exception, KeyboardInterrupt) as error:   # any failure of the transport, and Ctrl+C in the middle of an input: it may have been sent
            self._uncertain(what, f'{type(error).__name__}: {error}' if str(error) else type(error).__name__, EXIT_NOT_READY)
        self.unseen = what

    def _uncertain(self, what, why, code):
        self.log.write(f'INPUT UNCERTAIN {what}: {why}; it may or may not have reached the phone; NOT repeated\n')
        self.log.flush()
        raise StopWalk(EXIT_NOT_READY, f'STOP the input {what} may have been sent ({why}): inspect the phone; the tool does NOT repeat it and does not go on by itself')

    def _fast(self):
        return self.fast_check is not None and self.max_age > self.fast_age

    def _fast_frame(self, looked, point=None):
        """Work order 98 (`fast_check`): after the slow checks, TWO NEW captures that are equal (by the equality rule of the tool) and that show the same screen as `looked` (by `fast_check`), the second one at most
        `fast_age` old at the moment of the SEND. Returns (shot, None) or (None, the reason); a pair that is too old is taken again, up to `fresh_tries` pairs. No OCR here: a capture of the phone costs
        about 0.5 s (raw) to 1.3 s (png), an OCR of a screen costs seconds, and the age of the frame under an input is counted from its capture."""
        for attempt in range(1, self.fresh_tries + 1):
            prev, still = None, False
            for _ in range(3):
                t = time.monotonic()
                frame = self._capture()
                self._witness = (frame, t)
                if prev is not None and self.equal(prev, frame):
                    still = True
                    break
                prev = frame
                time.sleep(self.gap)
            if not still:
                return None, 'the screen is not still between the checks and the input (3 captures differ): nothing was sent'
            if not self.fast_check(looked.frame, frame, looked, point):
                return None, 'the screen is not the one that the checks read any more (the pixels changed since): nothing was sent'
            shot = Shot(self._save(frame), frame, looked.screen, looked.why, t)
            age = time.monotonic() - t
            if age <= self.fast_age:
                return shot, None
            self.retakes += 1
            self.log.write(f'RETAKE fast frame {shot.id} was {age:.2f} s old (limit {self.fast_age} s): thrown away, taken again ({attempt}/{self.fresh_tries}); nothing was sent\n')
            self.log.flush()
        return None, f'a capture takes longer than {self.fast_age} s ({self.fresh_tries} pairs in a row, each one thrown away): the input would go out on an old frame; nothing was sent (a faster kind: --capture raw)'

    def stop_unknown(self, shot):
        path = self.frames_dir / f'stop-{shot.id:03d}.png'
        cv2.imwrite(str(path), shot.frame)
        self.log.write(f'STOP unknown screen: {shot.why} | frame {path.name}\n')
        self.log.flush()
        raise StopWalk(EXIT_UNKNOWN, f'STOP unknown screen ({shot.why}); frame {path}; the last line of taps.log says whether an input was sent before it')

    def keep_stop(self, shot):
        """Work order 97: the frame at a stop that is not an unknown screen (evidence for a replay). Returns the file name."""
        path = self.frames_dir / f'stop-{shot.id:03d}.png'
        cv2.imwrite(str(path), shot.frame)
        self.log.write(f'STOP frame kept: {path.name}\n')
        self.log.flush()
        return path.name

    def keep(self, shot):
        """Write the frame of this shot to frames/ (evidence). Returns the file name."""
        name = f'{shot.id:03d}.png'
        path = self.frames_dir / name
        if not path.exists():
            cv2.imwrite(str(path), shot.frame)
        return name

    def _budget(self):
        if self.stop_file and (self.out / self.stop_file).exists():   # work order 97: the operator's STOP file ends the walk before the next input (the outputs are written, exit 7)
            self.log.write('STOP the file STOP exists in the run folder: nothing was sent\n')
            self.log.flush()
            raise StopWalk(EXIT_ERROR, 'STOP the file STOP exists in the run folder (the operator asked to stop): nothing was sent')
        self.actions += 1
        if self.actions > self.max_actions:
            raise StopWalk(EXIT_LIMIT, f'STOP action limit {self.max_actions} reached (the walk does not converge)')

    def _fresh(self):
        """A fresh stable capture that is still young when the input goes out (age counted from the start of its last screenshot). Work order 97: a capture that is too old is
        THROWN AWAY and a new one is taken (a fresh pair), up to `fresh_tries` times in a row. All of this happens BEFORE the input: no input is ever sent on an old frame. The
        walk ends only when every try was too old (the phone or the cable is slow): exit 4, nothing sent, and the outputs of the waves that were read are written."""
        for attempt in range(1, self.fresh_tries + 1):
            shot = self.look()
            age = time.monotonic() - shot.t
            if age <= self.max_age:
                return shot
            self.retakes += 1
            self.log.write(f'RETAKE frame {shot.id} was {age:.2f} s old (limit {self.max_age} s): thrown away, taken again ({attempt}/{self.fresh_tries}); nothing was sent\n')
            self.log.flush()
        self.log.write(f'STOP {self.fresh_tries} captures in a row took longer than {self.max_age} s: nothing was sent\n')
        self.log.flush()
        raise StopWalk(EXIT_LIMIT, f'STOP a capture takes longer than {self.max_age} s ({self.fresh_tries} captures in a row, each one thrown away and taken again): the check of an input would be on an old frame; nothing was sent (a faster kind: --capture raw; `--probe` measures both)')

    def _late(self, fresh):
        """A message when the frame is older than `send_age` NOW (after the guard and `expect`: the last check before the SEND line), else None."""
        age = time.monotonic() - fresh.t
        if self.send_age is not None and age > self.send_age:
            return f'the frame is {age:.1f} s old at the moment of the input (limit {self.send_age} s)'
        return None

    def _retake_late(self, fresh, late, attempt):
        self.retakes += 1
        self.log.write(f'RETAKE frame {fresh.id}: {late}: thrown away, taken again ({attempt}/{self.fresh_tries}); nothing was sent\n')
        self.log.flush()

    def tap(self, kind, x, y, why, expect=None, look_after=True):
        """Tap after a fresh capture on a known screen. The point must be allowed on THAT screen, and `expect(frame)` (the target is at the tap point in THAT frame)
        must hold: else the walk stops and nothing is sent. Returns the next stable shot (`look_after=False`, work order 95: None; the screen after the tap is not still,
        for example a battle that starts: the caller looks itself)."""
        self._budget()
        for attempt in range(1, self.fresh_tries + 1):
            fresh = self._fresh()
            error = self.guard.tap(fresh.screen, kind, x, y)
            if error is None and expect is not None and not expect(fresh.frame):
                error = f'the {kind} at {x},{y} is not in the fresh frame (the screen moved since it was read)'
            late = self._late(fresh)
            if error is None and late and attempt < self.fresh_tries:
                self._retake_late(fresh, late, attempt)
                continue
            if error is None and late:
                error = late
            if error is None and self._fast():
                fresh, error = self._fast_frame(fresh, (x, y))   # the new pair; the guard and `expect` held for the frame that it equals
            break
        if error:
            self.log.write(f'REFUSED {error} | {why} | frame {fresh.id if fresh else "-"}\n')
            self.log.flush()
            raise StopWalk(EXIT_UNKNOWN, f'STOP guard refused: {error}; nothing was sent')
        self.log.write(f'SEND tap {x},{y} | {fresh.screen} {kind}: {why} | frame {fresh.id}, {time.monotonic() - fresh.t:.2f} s old\n')
        self.log.flush()
        self._witness = None   # an input changes the screen: the next look needs its own pair
        self._deliver('tap', x, y)
        time.sleep(self.settle)
        if not look_after:
            self.log.write(f'{x},{y} | {fresh.screen} {kind}: {why} | frame {fresh.id} -> (not looked at by the tool; the caller captures)\n')
            self.log.flush()
            return None
        after = self.look()
        self.log.write(f'{x},{y} | {fresh.screen} {kind}: {why} | frame {fresh.id} -> {after.id}\n')
        self.log.flush()
        return after

    def swipe(self, x1, y1, x2, y2, ms, why):
        self._budget()
        for attempt in range(1, self.fresh_tries + 1):
            fresh = self._fresh()
            error = self.guard.swipe(fresh.screen, x1, y1, x2, y2)
            late = self._late(fresh)
            if error is None and late and attempt < self.fresh_tries:
                self._retake_late(fresh, late, attempt)
                continue
            if error is None and late:
                error = late
            if error is None and self._fast():
                fresh, error = self._fast_frame(fresh, None)
            break
        if error:
            self.log.write(f'REFUSED {error} | {why} | frame {fresh.id if fresh else "-"}\n')
            self.log.flush()
            raise StopWalk(EXIT_UNKNOWN, f'STOP guard refused: {error}; nothing was sent')
        self.log.write(f'SEND swipe {x1},{y1}->{x2},{y2} | {fresh.screen}: {why} | frame {fresh.id}, {time.monotonic() - fresh.t:.2f} s old\n')
        self.log.flush()
        self._witness = None
        self._deliver('swipe', x1, y1, x2, y2, ms)
        time.sleep(self.settle)   # `adb shell input swipe` returns when the gesture is over
        after = self.look()
        self.log.write(f'swipe {x1},{y1}->{x2},{y2} | {fresh.screen}: {why} | frame {fresh.id} -> {after.id}\n')
        self.log.flush()
        return after


# ---------------------------------------------------------------------------------------------------------------- the reader (OCR)
class Reader:
    """OCR side. `band_label` and `phase_number` are small reads in the walk thread; the section reading runs in a second thread."""

    def __init__(self, known, engine_factory=None, names=None):
        self.known = known
        self.names = list(names) if names is not None else R.load_names(NAMES)
        self._factory = engine_factory or R.new_engine
        self._local = threading.local()
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)

    def engine(self):
        if getattr(self._local, 'engine', None) is None:
            self._local.engine = self._factory()
        return self._local.engine

    def band_label(self, frame, y):
        got = R.rec_line(self.engine(), frame, 115, y + 10, 340, y + 56)
        text = (got[0] if got else '').upper().replace(' ', '')
        text = text.replace('0', 'O') if text.startswith('B') else text
        if re.match(r'^B[O0]SS?$', text) or text.startswith('BO'):
            return 'BOSS'
        m = re.search(r'WAVE(\d+)', text)
        if m:
            return f'WAVE {m[1]}'
        if text.startswith('RANDOM') or text.startswith('RAND'):
            return 'RANDOM'
        return text or '?'

    def phase_number(self, frame, y):
        got = R.rec_line(self.engine(), frame, 130, y - 24, 420, y + 24)
        m = re.search(r'(\d)', got[0]) if got else None
        return int(m[1]) if m else None

    def submit(self, fn, *args):
        return self.pool.submit(fn, *args)

    def read_section(self, section, frames):
        """Section: {shots:[{id, offset}], sticky:[ids], ...}; frames: id -> frame. Returns the reading of one bar of one enemy."""
        eng = self.engine()
        per_shot, sticky = [], []
        for k, sh in enumerate(section['shots']):
            frame = frames[sh['id']]
            raws = R.ocr_panel(eng, frame)
            per_shot.append(R.frame_items(eng, frame, k, sh['offset'], raws, sh.get('inner')))
        for sid in section['sticky']:
            frame = frames[sid]
            sticky.append(R.parse_sticky(R.ocr_panel(eng, frame), frame))
        stats, bad = R.stats_agree(sticky)
        merged = R.merge_items(per_shot)
        phases, skills, flags = R.skills_of(merged, self.known)
        phases, flags = R.only_bar(phases, section.get('bar'), flags)
        phases, skills = R.one_bar(phases, skills, section.get('bar'))
        notes = [f[6:] for f in flags if f.startswith('note: ')]
        flags = [f for f in flags if not f.startswith('note: ')]
        flags = flags + R.icon_flags(stats.get('icons'), phases, skills)
        stats['name'], name_note, stats['name_basis'] = R.known_name(stats.get('name'), self.names)
        if name_note:
            notes.append(name_note)
        if stats['name_basis'] == 'restored':
            flags.append('restored name: needs a look (' + name_note + ')')
        elif stats['name_basis'] == 'unverified' and stats['name']:
            flags.append('unverified name: needs a look (no known name for it; the OCR can drop a glyph with a high score)')
        return dict(stats=stats, stats_flags=bad, phases=phases, skills=skills, flags=flags, notes=notes, rows=len(merged))


# ---------------------------------------------------------------------------------------------------------------- the walk
class Walker:
    def __init__(self, pilot, reader, out_dir, resume=False, max_waves=40, say=print, expect_waves=None):
        self.p, self.r, self.out, self.say = pilot, reader, Path(out_dir), say
        self.resume, self.max_waves, self.expect_waves = resume, max_waves, expect_waves
        self.frames = {}          # id -> frame, for the reading thread
        self.futures = []
        self.waves = []
        self.flags = []
        self.blocking = []     # reasons why waves can be missing: the walk then ends with exit 6, never 0
        self.labels_seen = set()
        self.expected_dy = round(SCROLL_GAIN * abs(INNER_SWIPE[1] - INNER_SWIPE[3]))   # how far a full inner swipe scrolls the list (measured live, work order 97)
        self.typical_dy = self.expected_dy   # the largest scroll measured so far
        self.where = 'before the first wave'
        self.opened_label = None  # work order 97 (review 97 High): the wave that THIS walk opened by a tap (its skill list is at its top); any other open wave may be half read
        self.shifted = 0          # work order 97: px that the wave list was scrolled up to show the last rows whole (see `peek_below`)
        self.done = set()
        self.cleared = []        # work order 94 (issue 50): the waves whose block the operator cleared after reading them by hand (--clear-block)
        self.t_start = time.perf_counter()
        self.timings = []
        self.partial = None       # work order 97: the wave that is being read (a stop writes it as PARTIAL)
        self.stage_names = []
        if resume and (self.out / 'progress.json').exists():
            prog = json.loads((self.out / 'progress.json').read_text(encoding='utf-8'))
            self.waves = prog['waves']
            self.done = {w['label'] for w in self.waves}
            self.cleared = list(prog.get('cleared', []))
            for label in self.cleared:   # review 94 M: the trace of a clear stays in the notes of every later output
                self.flags.append(f'the block of {label} was cleared: the operator read this wave by hand (the enemies beyond the cut portrait row are NOT in the table)')
            self.say(f'resume: {len(self.done)} wave(s) already read: {", ".join(sorted(self.done))}')
            for text in wave_blocks(self.waves, self.cleared):
                # Work order 94 (issue 50): a wave whose portrait row was cut stays BLOCKING after a restart (the block is read back from the waves of progress.json, which carry
                # the flag): the exit code is 6 and STAGE-INFO.md keeps the warning until the operator has read that wave by hand and clears it (--clear-block).
                self.blocking.append(text)
                self.flags.append('BLOCKING: ' + text + ' (kept from the earlier run: progress.json)')
                self.say('FLAG BLOCKING (kept): ' + text)

    # -- helpers
    def _keep(self, shot):
        self.p.keep(shot)
        self.frames[shot.id] = shot.frame
        return shot.id

    def _note(self, text):
        self.flags.append(text)
        self.say('FLAG ' + text)

    def _block(self, text):
        """A reason why a wave may be missing: written as a flag and ends the walk with exit 6."""
        self.blocking.append(text)
        self._note('BLOCKING: ' + text)

    def enter(self):
        shot = self.p.look()
        if shot.screen == 'team_tab':
            self.say('team tab open: tapping the tab 關卡資訊')
            shot = self.p.tap('tab_info', 800, 945, 'open the tab 關卡資訊', expect=lambda f: R.tab_state(f) == 'team')
        if shot.screen == 'overview':
            shot = self.p.tap('overview_out', 30, 1470, 'back from 敵技總覽')
        if shot.screen != 'wave_panel':
            raise StopWalk(EXIT_UNKNOWN, f'STOP expected the 關卡資訊 list, found {shot.screen}')
        return shot

    def swipe_inner(self, why='scroll the skill list'):
        x1, y1, x2, y2, ms = INNER_SWIPE
        return self.p.swipe(x1, y1, x2, y2, ms, why)

    def swipe_outer(self, shot, down=False, start=None):
        """Scroll the list of waves. Start on a collapsed wave row when one is in view (it never holds a skill list), else on the portrait row of the open wave at the top."""
        bs = [b for b in R.bands(shot.frame) if not b['expanded']]
        y0 = (max(b['y'] for b in bs) + 30) if bs else OUTER_START
        y0 = min(max(y0, 1100), 1920)   # at least 90 px of swipe
        if start is not None and not down:
            y0 = start
        if down:
            y1 = start if start is not None else min(y0, 1300)
            return self.p.swipe(540, y1, 540, y1 + 500, 600, 'scroll the wave list down')
        return self.p.swipe(540, y0, 540, max(1010, y0 - 600), 600, 'scroll the wave list')

    OUTER_ALTS = (1100, 1700, 1900)   # other starts of a swipe up on the wave list (an open wave may hold its skill list under 1290)
    TOP_STARTS = (1290, 1060)   # where a swipe down starts when no closed wave row is in view: the portrait row of an open wave, or the strip above its skill list

    def outer_to_top(self):
        """Scroll the wave list to its top and PROVE it: a swipe down that moves nothing is the top only when a wave row sits at y 996. A start with the open wave above the view
        (its skill list under the first start point) is tried from the other start points; when no swipe moves the list and no row is at 996 the walk stops (exit 4): no reading
        starts in the middle of the list."""
        shot = self.p.look()
        for _ in range(12):
            moved = False
            starts = [None] + [y for y in self.TOP_STARTS]
            for start in starts:
                nxt = self.swipe_outer(shot, down=True, start=start)
                if not R.view_equal(shot.frame, nxt.frame):
                    shot, moved = nxt, True
                    break
                shot = nxt
                if self.row_at_top(shot):
                    # one swipe that moves nothing may be a lost input or a start in a list that does not scroll: ask once more from the wave row itself
                    again = self.swipe_outer(shot, down=True, start=1030)
                    if R.view_equal(shot.frame, again.frame):
                        return again
                    shot, moved = again, True
                    break
            if not moved:
                raise StopWalk(EXIT_LIMIT, 'STOP the wave list cannot be scrolled to its top (no swipe moves it and no wave row is at the top): nothing is read; scroll it to the top by hand')
        raise StopWalk(EXIT_LIMIT, 'STOP the top of the wave list was not reached after 12 swipes')

    @staticmethod
    def row_at_top(shot):
        return any(abs(b['y'] - BAND_TOP) <= 10 for b in R.bands(shot.frame))

    def end_proven(self, shot):
        """The last view of the wave list is the END: the ornament that closes the list is in view (a rule that is no wave row: it reads as nothing, low in the panel), or the
        list is short and a further row would show (every row closed and 170 px free under the last one)."""
        bs = R.bands(shot.frame)
        if any(b['expanded'] and 1915 <= b['y'] <= 1935 and self.r.band_label(shot.frame, b['y']) == '?' for b in bs):
            return True
        return bool(bs) and all(not b['expanded'] for b in bs) and max(b['y'] for b in bs) + 170 <= 1940

    # -- waves
    def top_band(self, shot):
        return next((b for b in R.bands(shot.frame) if b['expanded'] and abs(b['y'] - BAND_TOP) <= 10), None)

    def run(self):
        self.enter()
        self.outer_to_top()
        count = 0
        while count < self.max_waves:
            shot = self.p.last   # the look that ended the last input (planning only: every input takes its own fresh capture)
            top = self.top_band(shot)
            label = self.r.band_label(shot.frame, top['y']) if top is not None else None
            if label == '?':
                label = None   # the ornament at the end of a list looks like a wave row and reads as nothing: not a wave
            if label is not None:
                self.labels_seen.add(label)
                if label not in self.done:
                    t0 = time.perf_counter()
                    self.read_wave(label, shot)
                    self.done.add(label)
                    self.timings.append((label, round(time.perf_counter() - t0, 1)))
                    self.save_progress(final=False)
                    count += 1
            if self.open_next_band(self.p.last) is None:
                break
        else:
            self._block(f'stopped at the limit of {self.max_waves} waves (--max-waves): the rest of the list was not read')
        missing = sorted(self.labels_seen - self.done)
        if missing:
            self._block('wave rows seen but not read: ' + ', '.join(missing))
        if not self.end_proven(self.p.last):
            self._block('the end of the wave list is not proven (no closing ornament and no free space under the last row in the last view): a swipe that does not scroll looks the same')
        numbers = sorted({int(m[1]) for w in self.waves for m in [re.match(r'WAVE (\d+)$', w['label'])] if m})
        if numbers and numbers != list(range(numbers[0], numbers[-1] + 1)):
            # NOT blocking: a stage with a RANDOM row shows only its fixed waves (WAVE 1, WAVE 3, BOSS, RANDOM are recorded lists)
            self._note(f'the WAVE numbers read skip some numbers: {numbers} (normal on a stage with a RANDOM row)')
        if self.expect_waves is not None and len(self.waves) != self.expect_waves:
            self._block(f'{len(self.waves)} wave row(s) read, {self.expect_waves} expected (--expect-waves counts the ROWS of the wave list; a RANDOM row is one row)')
        self._note(f'{len(self.waves)} wave row(s) read; rows seen: {", ".join(sorted(self.labels_seen))}')
        self.finish()

    def open_next_band(self, shot):
        """Open the next wave row that is not read yet (scrolling the list when needed). The shot of the open wave, or None at the end of the list."""
        for _ in range(14):
            for b in sorted(R.bands(shot.frame), key=lambda b: b['y']):
                if b['expanded']:   # a wave that is open and not read (a stopped walk): bring it to the top
                    label = self.r.band_label(shot.frame, b['y'])
                    if label == '?':
                        if 1915 <= b['y'] <= 1935:   # the closing ornament of the list
                            continue
                        raise StopWalk(EXIT_LIMIT, f'STOP an open wave row (y {b["y"]}) could not be read and it is not the closing ornament: look at the screen')
                    self.labels_seen.add(label)
                    if label not in self.done:
                        shot = self.bring_to_top(shot)
                        if self.top_band(shot) is not None:
                            return shot
                        raise StopWalk(EXIT_LIMIT, f'STOP the open wave {label} could not be brought to the top (it is not read yet): scroll the list by hand and resume')
                    continue
                label = self.r.band_label(shot.frame, b['y'])
                if label == '?':
                    raise StopWalk(EXIT_LIMIT, 'STOP a closed wave row whose label could not be read: a wave may be missed; look at the screen')
                self.labels_seen.add(label)
                if label in self.done:
                    continue
                self.say(f'opening {label}')
                self.where = f'opening {label}'
                self.opened_label = label
                shot = self.bring_to_top(self.p.tap('band', b['tap'][0], b['tap'][1], f'open {label}', expect=want_band(b['tap'][1])))
                if self.top_band(shot) is None:   # work order 97: look once more (the list may still have been moving) before the walk ends; the frame is kept as evidence
                    time.sleep(self.p.settle)
                    shot = self.bring_to_top(self.p.look())
                if self.top_band(shot) is None:
                    name = self.p.keep_stop(shot)
                    raise StopWalk(EXIT_LIMIT, f'STOP {label} did not open at the top of the list (frame {name}; bands seen: {[(x["y"], x["expanded"]) for x in R.bands(shot.frame)]})')
                return shot
            nxt = self.swipe_outer(shot)
            if R.view_equal(shot.frame, nxt.frame) and not self.end_proven(nxt):
                # nothing moved and this is not the end: the swipe may have started inside the skill list of the open wave. Try the other start points.
                for start in self.OUTER_ALTS:
                    nxt = self.swipe_outer(shot, start=start)
                    if not R.view_equal(shot.frame, nxt.frame):
                        break
            if R.view_equal(shot.frame, nxt.frame):
                return None   # the caller asks end_proven(): without proof the walk ends with exit 6
            shot = nxt
        raise StopWalk(EXIT_LIMIT, 'STOP no further wave row found after 14 scrolls')

    def bring_to_top(self, shot):
        """Scroll the wave list until the open wave row sits at y 996 (+-10). A swipe of less than 40 px is a tap on the row, so a small step is made as a larger
        step and a correction."""
        for _ in range(5):
            top = next((x for x in R.bands(shot.frame) if x['expanded']), None)
            if top is None or abs(top['y'] - BAND_TOP) <= 10:
                return shot
            dy = top['y'] - BAND_TOP
            if dy < 0 and -dy < Guard.MIN_SWIPE:   # at most a few px above the top (the panel starts at 985): near enough
                return shot
            move = dy if dy >= Guard.MIN_SWIPE else (-60 if dy > 0 else dy)   # a small step: first 60 px the other way, the next round is then a swipe of dy + 60
            y0 = min(1850, max(1100, top['y'] + 30))   # start on the wave row region: it never holds a skill list
            shot = self.p.swipe(540, y0, 540, y0 - move, 600, 'bring the open wave to the top')
        return shot

    def read_wave(self, label, shot):
        wave = dict(label=label, index=len(self.waves) + 1, enemies=[], flags=[])
        self.partial = wave   # work order 97: a stop writes what this wave has so far (INCOMPLETE)
        self.say(f'{label}: reading')
        self.where = label
        self.shifted = 0
        n_blocks = len(self.blocking)
        fresh = self.opened_label == label   # a wave that we opened has its list at the top; a wave that was found open (a restart after a stop, or the first wave) may be anywhere in it
        self.opened_label = None
        self._keep(shot)
        enemy_idx = 0
        done_abs = set()
        while True:
            ports = R.portraits(shot.frame)
            if not ports:
                wave['flags'].append('no portrait found (the enemy row did not show)')
                self._block(f'{label}: no portrait found (the enemy row did not show): the wave is NOT read')
                break
            if any(q['cut'] for q in ports) and not wave.get('more_portraits'):
                # HONEST, not clever: a portrait that runs past the right edge means more enemies than the row shows. The tool does not scroll the row (a scroll measure can be wrong
                # by a pitch when the portraits look alike, and a swipe can fail silently). It reads the enemies that are in view and ends non-zero: the rest is read by hand.
                wave['more_portraits'] = True
                msg = f'{label}: the portrait row shows more enemies than are in view (a portrait is cut at the right edge); the enemies beyond the edge are NOT read: read this wave by hand'
                wave['flags'].append(msg)
                self._block(msg)
            targets = [q for q in ports if not q['cut'] and q['cx'] <= 1000 and round(q['cx'] / 60) not in done_abs]
            if not targets:
                break
            q = targets[0]
            if not q['selected']:
                shot = self.p.tap('portrait', q['cx'], q['cy'], f'select enemy {enemy_idx + 1}', expect=want_portrait(q['cx']))
                now = [x for x in R.portraits(shot.frame) if x['selected']]
                if not now or abs(now[0]['cx'] - q['cx']) > 40:
                    wave['flags'].append(f'enemy {enemy_idx + 1}: the selection marker did not move')
            done_abs.add(round(q['cx'] / 60))
            shot = self.list_at_top(shot, force=not fresh and enemy_idx == 0)
            enemy = self.read_enemy(label, enemy_idx, shot, wave)
            enemy_idx += 1
            more = any(not x['cut'] and x['cx'] <= 1000 and round(x['cx'] / 60) not in done_abs for x in ports)
            if not more:
                break
            shot = self.restore_top() if self.shifted else self.p.last
        wave['enemy_count'] = len(wave['enemies'])
        wave['blocks'] = list(self.blocking[n_blocks:])   # kept in progress.json: a restart does not forget why this wave may be incomplete
        self.waves.append(wave)
        self.partial = None

    def list_at_top(self, shot, force=False):
        """The skill list of the selected enemy starts at its top (its first row where the first row of a fresh wave is). If it does not, scroll it back. `force` (work order 97, review 97 High):
        a wave that was found open is put back to its top by the swipe that proves it (two equal views), not by the place of the first row (a row at y 1551 to 1566 passed for the top)."""
        if force:
            return self.to_wave_top(shot)
        hs = [h for h in R.headers(shot.frame) if R.INNER[1] <= h['y'] <= R.INNER[3]]
        if hs and hs[0]['y'] <= 1580:
            return shot
        return self.to_wave_top(shot)

    def to_wave_top(self, shot):
        """Back to the top state of the open wave (band at the top, skill list at its top): scroll the skill list down until two captures are equal."""
        shot = self.p.last
        for _ in range(12):
            nxt = self.p.swipe(540, 1560, 540, 1900, 600, 'skill list back to the top')
            if R.view_equal(shot.frame, nxt.frame, R.INNER):
                return nxt
            shot = nxt
        return shot

    # -- one enemy
    def read_enemy(self, label, idx, shot, wave):
        enemy = dict(index=idx + 1, bars=[], flags=[])
        wave['enemies'].append(enemy)   # at once: a stop keeps the bars that are read
        self.say(f'  {label} enemy {idx + 1}')
        hs = [h for h in R.headers(shot.frame) if h['kind'] == 'phase' and R.INNER[1] <= h['y'] <= R.INNER[3]]
        if not hs:
            sec = self.read_section(label, idx, None, shot)
            enemy['bars'].append(sec)
        else:
            number = 1
            seen = set()
            rows_at_start = len(hs)
            while number is not None and number not in seen and len(seen) < 6:
                seen.add(number)
                shot = self.open_phase(self.p.last, number)   # the look of the last input (the rows moved while the last bar was read: not the frame of before it)
                if shot is None:
                    enemy['flags'].append(f'bar {number}: its row was not found')
                    self._block(f'{label}: enemy {idx + 1}: the row of bar {number} was not found: the bars of this enemy are NOT all read')
                    break
                # only the LAST bar shows the wave list scrolled (a closed bar row follows the others: the next bar is opened from the same place, as in the live run)
                sec = self.read_section(label, idx, number, shot, peek=number >= rows_at_start)
                enemy['bars'].append(sec)
                if self.shifted and self.phase_visible(self.p.last, number + 1):
                    self.restore_top()   # the next bar row is in view only because the wave list was scrolled: put it back, the row is opened from its own place
                number = number + 1 if self.phase_visible(self.p.last, number + 1) else None
            rest = self.closed_bar_rows(self.p.last)
            unread = [n for n in rest if n is None or n not in seen]
            if unread:
                enemy['flags'].append(f'a closed bar row is still in view that was not read (number {unread}): the bars of this enemy may be incomplete')
                self._block(f'{label}: enemy {idx + 1}: a closed bar row is still in view that was not read (number {unread}): the bars of this enemy are NOT all read')
            if len(enemy['bars']) < rows_at_start:
                enemy['flags'].append(f'{rows_at_start} bar row(s) were shown at the start, {len(enemy["bars"])} bar(s) read')
                self._block(f'{label}: enemy {idx + 1}: {rows_at_start} bar row(s) were shown at the start, {len(enemy["bars"])} bar(s) read: the bars of this enemy are NOT all read')
        return enemy

    def closed_bar_rows(self, shot):
        return [self.r.phase_number(shot.frame, h['y']) for h in R.headers(shot.frame)
                if h['kind'] == 'phase' and not h['expanded'] and R.INNER[1] <= h['y'] <= R.INNER[3]]

    def phase_visible(self, shot, number):
        for h in R.headers(shot.frame):
            if h['kind'] == 'phase' and not h['expanded'] and self.r.phase_number(shot.frame, h['y']) == number:
                return True
        return False

    def open_phase(self, shot, number):
        """Open the row of bar `number` (it may be below: scroll the skill list)."""
        last = None
        for _ in range(10):
            for h in R.headers(shot.frame):
                if h['kind'] != 'phase' or h['y'] < R.INNER[1] or h['y'] > R.INNER[3]:
                    continue
                n = self.r.phase_number(shot.frame, h['y'])
                if n == number:
                    if h['expanded']:
                        return shot
                    return self.p.tap('header', h['tap'][0], h['tap'][1], f'open bar {number}', expect=want_header(h['tap'][1]))
            if last is not None and R.view_equal(last.frame, shot.frame, R.INNER):
                return None
            last = shot
            shot = self.swipe_inner('look for the row of bar %d' % number)
        return None

    # -- one section: the skill list of one bar (or of an enemy without bars)
    def read_section(self, label, idx, number, shot, peek=True):
        section = dict(label=label, enemy=idx + 1, bar=number, shots=[], sticky=[], flags=[])
        cur = shot
        offset = 0
        tried = {}
        sticky = [self._keep(cur)]
        guard_loops = 0
        while guard_loops < 60:
            guard_loops += 1
            hs = [h for h in R.headers(cur.frame) if R.INNER[1] <= h['y'] <= R.INNER[3]]
            coll = [h for h in hs if h['kind'] == 'skill' and not h['expanded']]
            coll = [h for h in coll if tried.get((offset, h['y']), 0) < 2]
            if coll:
                h = max(coll, key=lambda h: h['y'])
                tried[(offset, h['y'])] = tried.get((offset, h['y']), 0) + 1
                cur = self.p.tap('header', h['tap'][0], h['tap'][1], f'open skill row ({label} enemy {idx + 1}' + (f' bar {number})' if number else ')'), expect=want_header(h['tap'][1]))
                continue
            if len(sticky) < 2:
                if cur.id == sticky[0]:   # no tap yet: this is the same capture, take a second one for the numbers
                    cur = self.p.look()
                sticky.append(self._keep(cur))
            sid = self._keep(cur)
            section['shots'].append(dict(id=sid, offset=offset))
            before = cur
            cur = self.swipe_inner()
            if R.view_equal(before.frame, cur.frame, R.INNER):
                break
            dy = self.scroll_between(before.frame, cur.frame)
            if dy is None:
                # not measurable (a short overlap): the scroll that a full swipe makes (measured live), flagged
                section['flags'].append(f'frame {cur.id}: the scroll could not be measured; the known scroll of a swipe ({self.expected_dy} px) was used: check the text of this part')
                dy = self.expected_dy
            elif dy < 0.6 * self.typical_dy:
                # the list moved much less than a full swipe: it hit its end with this swipe (the frame after it is the last view). Spares the extra swipe
                # that proves the end by two equal captures; the last view is read like any other.
                offset += dy
                if [h for h in R.headers(cur.frame) if R.INNER[1] <= h['y'] <= R.INNER[3] and h['kind'] == 'skill' and not h['expanded']]:
                    # work order 97: a row that came into view is still closed: opening it makes the list longer, so this was not the end. The loop opens it and scrolls on; the end is then
                    # proven by a swipe that moves nothing.
                    continue
                section['shots'].append(dict(id=self._keep(cur), offset=offset))
                break
            else:
                self.typical_dy = max(self.typical_dy, dy)
            offset += dy
        else:
            section['flags'].append('the skill list did not end after 60 steps')
        if peek:
            self.peek_below(section)
        if len(sticky) < 2:
            sticky.append(self._keep(self.p.look()))
        section['sticky'] = sticky[:3]
        need = {sh['id'] for sh in section['shots']} | set(section['sticky'])
        sub = {i: self.frames[i] for i in need}
        for i in need:   # the reading thread holds what it needs; the rest of the run does not keep 7 MB per frame in memory
            self.frames.pop(i, None)
        fut = self.r.submit(self.r.read_section, section, sub)
        section['future'] = fut
        self.futures.append(section)
        self.say(f'    read: {len(section["shots"])} view(s)')
        return section

    def scroll_between(self, before, cur):
        """How far the skill list scrolled between two views: measured (`R.shift`), None when it cannot be measured. A measured scroll that is far from what a full swipe makes is either the end
        of the list (a short scroll) or a periodic text that fooled the measure (lines every 50 px). Then the rows decide: the scroll (the measured one or one near a full swipe) under which more
        rows of the first view (the triangles of the skill and bar rows) are found again in the second view. Without a difference the measured scroll stays."""
        measured = R.shift(before, cur)
        if measured is None or abs(measured - self.expected_dy) <= 0.12 * self.expected_dy:
            return measured
        rows_a = [h['y'] for h in R.headers(before) if R.INNER[1] <= h['y'] <= R.INNER[3]]
        rows_b = [h['y'] for h in R.headers(cur) if R.INNER[1] <= h['y'] <= R.INNER[3]]

        def found(dy):   # the share of the rows of the first view that stay inside the box and are found again in the second view (None: no row to compare)
            seen = [y - dy for y in rows_a if y - dy >= R.INNER[1]]
            return sum(1 for y in seen if any(abs(y - z) <= 4 for z in rows_b)) / len(seen) if seen else None
        best = max(range(self.expected_dy - 4, self.expected_dy + 5), key=lambda d: found(d) or 0)
        fb, fm = found(best), found(measured)
        if fb is not None and fm is not None and fb != fm:
            return best if fb > fm else measured
        return measured   # no difference between the rows: the measured scroll stays (a text that repeats with the period of the swipe cannot be told from the scroll; real lists do not)

    PEEK_SWIPE = (540, 1290, 540, 1010, 600)   # the swipe that scrolls the WAVE list (it starts on the portrait row, as `swipe_outer` does)

    def peek_below(self, section):
        """Work order 97 (finding in the live frames: every last row of a skill list was read half cut). At the end of the list the frame of the panel hides the last 40 px of its last row (the
        box of the list is taller than what shows). Scrolling the WAVE list up a little shows the whole row: one more view of the section, its rows placed by the measured scroll. The wave list
        stays scrolled (`self.shifted`): `read_wave` scrolls it back when another enemy of the wave is still to be read."""
        if not section['shots']:
            return
        last = section['shots'][-1]
        before = self.p.last
        if not R.cut_below(before.frame):
            return
        x1, y1, x2, y2, ms = self.PEEK_SWIPE
        after = self.p.swipe(x1, y1, x2, y2, ms, 'wave list up: show the last rows whole')
        if R.view_equal(before.frame, after.frame):   # nothing moved (the end of the wave list): nothing new to read
            return
        shift = R.shift(before.frame, after.frame, lo=8, hi=420, region=(100, 1030, 880, 1890))   # lo 8: the last row of the whole list moves only the 40 px that the panel hides
        if shift is None:
            shift = round(0.9 * abs(y1 - y2))
            section['flags'].append(f'frame {after.id}: the scroll of the wave list could not be measured; {shift} px was used for the last rows: check them')
        self.shifted += shift
        inner = R.peek_inner(after.frame, shift)
        section['shots'].append(dict(id=self._keep(after), offset=last['offset'] + shift, inner=inner))

    def restore_top(self):
        """Scroll the wave list back down by what `peek_below` scrolled, until the open wave row is at the top again (the portrait row shows). At most three swipes."""
        x1, y1, x2, y2, ms = self.PEEK_SWIPE
        shot = self.p.last
        for _ in range(3):
            # the open wave row is in view again (a row that reads as a wave label: the closing ornament of the list also looks like an open row and reads as nothing): `bring_to_top` sets the exact place
            if any(x['expanded'] and self.r.band_label(shot.frame, x['y']) != '?' for x in R.bands(shot.frame)):
                break
            step = min(abs(y1 - y2), max(60, round(self.shifted / 0.9)))
            shot = self.p.swipe(x1, y2, x2, y2 + step, ms, 'wave list back down')
            self.shifted = max(0, self.shifted - round(0.9 * step))
        shot = self.bring_to_top(shot)
        if self.top_band(shot) is None:
            name = self.p.keep_stop(shot)
            raise StopWalk(EXIT_LIMIT, f'STOP the open wave did not come back to the top of the list after the last rows were shown (frame {name}): scroll the list by hand and use --resume')
        self.shifted = 0
        return shot

    def settle_view(self, shot):
        """The last view of a list after a short scroll: open every row that this view shows (a row that came into view with the last swipe) and capture again."""
        for _ in range(8):
            hs = [h for h in R.headers(shot.frame) if R.INNER[1] <= h['y'] <= R.INNER[3] and h['kind'] == 'skill' and not h['expanded']]
            if not hs:
                return shot
            h = max(hs, key=lambda h: h['y'])
            shot = self.p.tap('header', h['tap'][0], h['tap'][1], 'open skill row (last view)', expect=want_header(h['tap'][1]))
        return shot

    # -- results
    def wave_ready(self, wave):
        return all('result' in s or 'shots' not in s or s['future'].done() for e in wave['enemies'] for s in e['bars'])

    def save_progress(self, final=True, partial=False):
        """progress.json: the waves that are read. final=False never waits for the OCR thread (the waves still being read are saved by the next call). partial=True (a stop, work order 97)
        also writes the wave that was being read under `partial`: it is for the outputs of the stop only, a resume reads that wave again."""
        data = [self.resolve_wave(w) for w in self.waves if final or self.wave_ready(w)]
        out = dict(waves=data, cleared=self.cleared)
        if partial and self.partial is not None:
            out['partial'] = self.resolve_partial()
        (self.out / 'progress.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')

    def resolve_partial(self):
        wave = self.resolve_wave(self.partial)
        wave['partial'] = True
        wave['enemy_count'] = len(wave['enemies'])
        return wave

    def stopped_waves(self):
        """The waves of a stop (work order 97): every wave that is read, and the wave that was being read (PARTIAL: only the bars that were finished)."""
        waves = [self.resolve_wave(w) for w in self.waves]
        if self.partial is not None:
            waves.append(self.resolve_partial())
        return waves

    def resolve_wave(self, wave):
        out = dict(wave)
        out['enemies'] = []
        for e in wave['enemies']:
            ee = dict(e)
            ee['bars'] = [self.resolve_section(s) for s in e['bars']]
            out['enemies'].append(ee)
        return out

    def resolve_section(self, s):
        if 'result' in s:
            return s['result']
        if 'shots' not in s:   # a bar that was read before (progress.json)
            return s
        fut = s.get('future')
        try:
            res = fut.result() if fut else None
        except Exception as error:   # work order 97: the OCR of one bar failed: the bar stays in the outputs, flagged
            s['flags'].append(f'the OCR of this bar failed: {type(error).__name__}: {error}')
            res = None
        bar = dict(bar=s['bar'], frames=[f'{x["id"]:03d}.png' for x in s['shots']], sticky_frames=[f'{x:03d}.png' for x in s['sticky']], flags=list(s['flags']))
        if res:
            st = res['stats']
            bar.update(hp=st['hp'], atk=st['atk'], defense=st['defense'], cd=st['cd'], name=st['name'], name_basis=st.get('name_basis'), stats_flags=res['stats_flags'],
                       label=res['phases'][0]['label'] if res['phases'] else (f'第{s["bar"]}階段' if s.get('bar') else None), phases=res['phases'], skills=res['skills'], notes=res.get('notes', []), flags=bar['flags'] + res['flags'])
        s['result'] = bar
        return bar

    def finish(self):
        self.save_progress()


# ---------------------------------------------------------------------------------------------------------------- dry mode
def describe_next(frame):
    """What the walk would do first on this frame: (screen, why, action text). No device."""
    screen, why = R.classify(frame)
    if screen == 'unknown':
        return screen, why, 'STOP: unknown screen, no tap'
    if screen == 'team_tab':
        err = Guard.tap(screen, 'tab_info', 800, 945)
        return screen, why, f'tap tab 關卡資訊 at 800,945 ({"allowed" if err is None else err})'
    if screen == 'overview':
        return screen, why, 'tap the back arrow at 30,1470 (allowed)'
    hs = [h for h in R.headers(frame) if R.INNER[1] <= h['y'] <= R.INNER[3]]
    coll = [h for h in hs if h['kind'] == 'skill' and not h['expanded']]
    if coll:
        h = max(coll, key=lambda h: h['y'])
        return screen, why, f'tap skill row at {h["tap"][0]},{h["tap"][1]} (lowest closed row of {len(coll)}; Guard: {Guard.tap(screen, "header", *h["tap"]) or "allowed"})'
    ph = [h for h in hs if h['kind'] == 'phase' and not h['expanded']]
    if ph:
        h = min(ph, key=lambda h: h['y'])
        return screen, why, f'tap bar row at {h["tap"][0]},{h["tap"][1]} (Guard: {Guard.tap(screen, "header", *h["tap"]) or "allowed"})'
    bs = [b for b in R.bands(frame) if not b['expanded']]
    if bs and not any(b['expanded'] for b in R.bands(frame)):
        b = min(bs, key=lambda b: b['y'])
        return screen, why, f'tap wave row at {b["tap"][0]},{b["tap"][1]}'
    return screen, why, f'swipe the skill list ({INNER_SWIPE[0]},{INNER_SWIPE[1]} -> {INNER_SWIPE[2]},{INNER_SWIPE[3]})'


# ---------------------------------------------------------------------------------------------------------------- output
def money(v):
    return v['text'] if isinstance(v, dict) and v else '?'


def build_json(stage, waves):
    return dict(stage=stage, tool='stage_info.py (work order 92)', game_layout=R.layout.current_version(), waves=waves)


def needs_look(waves):
    out = []
    for w in waves:
        for e in w['enemies']:
            for b in e['bars']:
                base = f'{w["label"]} enemy {e["index"]}' + (f' bar {b["bar"]}' if b.get('bar') else '')
                for why in b.get('stats_flags', []):
                    if 'read once' in why or 'not read' in why or 'disagree' in why:
                        out.append(dict(where=base, what='numbers: ' + why, kind='stats', frames=b.get('sticky_frames'), crop=b.get('crop')))
                for f in b.get('flags', []):
                    out.append(dict(where=base, what=f, kind='bar', frames=b.get('frames'), crop=b.get('crop')))
                for ph in b.get('phases') or []:
                    for sk in ph['skills']:
                        if sk['needs_look']:
                            out.append(dict(where=base, what=f'{sk["title"]}: ' + '; '.join(sk['flags']), kind='skill', title=sk['title'], frames=b.get('frames'), crop=sk.get('crop')))
                for sk in b.get('skills') or []:
                    if sk['needs_look']:
                        out.append(dict(where=base, what=f'{sk["title"]}: ' + '; '.join(sk['flags']), kind='skill', title=sk['title'], frames=b.get('frames'), crop=sk.get('crop')))
            for f in e.get('flags', []):
                out.append(dict(where=f'{w["label"]} enemy {e["index"]}', what=f, kind='enemy', frames=None))
        for f in w.get('flags', []):
            out.append(dict(where=w['label'], what=f, kind='wave', frames=None))
    return out


CUT_ROW = 'the portrait row shows more enemies than are in view'


def wave_blocks(waves, cleared=()):
    """The blocks of the waves of a walk that stay until the operator reads the wave by hand (work order 94, issue 50): a wave with a cut portrait row (more_portraits) that is not cleared.
    The text is the flag of the wave, so that a progress.json of an older run (which has no list of blocks) gives the same answer."""
    out = []
    for w in waves:
        if w['label'] in cleared:
            continue
        if w.get('blocks'):   # work order 97: every block of the wave (a cut row, a bar row not found, a closed bar row not read, no portrait)
            out += list(w['blocks'])
        elif w.get('more_portraits'):
            out += [f for f in w.get('flags', []) if f.startswith(w['label'] + ': ') and CUT_ROW in f] or [f"{w['label']}: {CUT_ROW}; the enemies beyond the edge are NOT read: read this wave by hand"]
    return out


def markdown(stage, waves, flags, blocking=(), incomplete=None):
    lines = [f'# {stage}: stage info (read from the phone by stage_info.py, work order 92)', '']
    if incomplete:
        read = ', '.join(w['label'] for w in waves if not w.get('partial')) or 'none'
        part = [w['label'] for w in waves if w.get('partial')]
        lines += [f'> **INCOMPLETE (the walk STOPPED, exit {incomplete["code"]}): this reading is NOT complete.** It stopped at **{incomplete["wave"]}**: {incomplete["why"]}',
                  f'> - waves read in full: {read}' + (f'; wave read in part (the bars that were finished): {", ".join(part)}' if part else ''),
                  '> - continue with `--resume` and the same `--out` (the waves above are not read again); do not plan a battle from this file.', '']
    if blocking:
        lines += ['> **BLOCKING (the tool ends with exit 6): this reading is NOT complete.** Do not plan from it until every point is settled:'] + [f'> - {b}' for b in blocking] + ['']
    lines += ['| Wave | Enemy | Bar | CD | HP | ATK | DEF | Check | Skills (title: text) |', '|---|---|---|---|---|---|---|---|---|']
    for w in waves:
        for e in w['enemies']:
            for b in e['bars']:
                skills = []
                for ph in b.get('phases') or []:
                    if ph.get('note'):
                        skills.append(f'[{ph["label"]}] {ph["note"]}')
                    skills += [fmt_skill(s) for s in ph['skills']]
                skills += [fmt_skill(s) for s in b.get('skills') or []]
                lines.append(f'| {w["label"]}{" (PARTIAL)" if w.get("partial") else ""} | {b.get("name") or "?"}{" [" + b["name_basis"] + " name]" if b.get("name_basis") in ("restored", "unverified") else ""} | {b.get("bar") or "-"} | {b.get("cd") or "?"} | {money(b.get("hp"))} | {money(b.get("atk"))} | '
                             f'{money(b.get("defense"))} | {bar_mark(b)} | {"; ".join(skills) or "-"} |')
    lines += ['', '`?` = not read; `[verified]` = the phone OCR agrees with a known text (or only lacks a dropped glyph of a short list); `[unverified]` = no known text: the OCR can drop a character with a high score, look at the crop; `[differs]` = a known text for this title differs; `[check]` = other flags (NEEDS-LOOK.md). The Check column says CHECK when the numbers of the bar were read once or disagree, or the walk flagged the bar.']
    if flags:
        lines += ['', '## Walk notes'] + [f'- {f}' for f in flags]
    return '\n'.join(lines) + '\n'


def bar_mark(b):
    """`CHECK` when the numbers of the bar are read once or disagree, or the walk flagged the bar (the bar may hold the numbers or skills of another bar)."""
    bad = [x for x in b.get('stats_flags', []) if 'read once' in x or 'not read' in x or 'disagree' in x]
    return 'CHECK' if bad or b.get('flags') else 'ok'


def fmt_skill(s):
    mark = ' [differs]' if s['basis'] == 'phone_ocr_differs_from_known' else ' [verified]' if s['basis'] == 'confirmed_by_known' and not s['needs_look'] else ' [unverified]' if s['basis'] == 'phone_ocr' else ' [check]'
    return f'{s["title"]}「{s["text"]}」{mark}'


def known_for_diff(path):
    return R.load_known(path)


def _all_skills(bar):
    return [s for ph in bar.get('phases') or [] for s in ph['skills']] + list(bar.get('skills') or [])


def _num(v):
    return v.get('value') if isinstance(v, dict) else v


def wiki_diff(waves, wiki_path):
    """Phone against a wiki file (WIKI-DIFF.md). Two formats:
      - the skill dump `es.json` ({id: {title, effect}}): per skill of the stage, same / different text / not in the dump (`added`). A global dump cannot say what is
        missing, and it has no numbers.
      - a stage file {"waves": [{"label", "enemies": [{"name", "bars": [{"hp", "atk", "def", "skills": [{"title", "text"}]}]}]}]}: also `missing` (on the wiki, not on the
        phone) and `different` numbers (hp, atk, def as numbers or text like 2.59兆)."""
    data = json.loads(Path(wiki_path).read_text(encoding='utf-8'))
    out = ['# Phone against wiki', '']
    same, added, different, missing = 0, [], [], []
    if isinstance(data, dict) and 'waves' in data:
        wk = {w['label'].replace(' ', '').upper(): w for w in data['waves']}
        seen = set()
        for w in waves:
            key = w['label'].replace(' ', '').upper()
            ww = wk.get(key)
            if ww is None:
                added.append(f'{w["label"]}: the wave is not in the wiki file')
                continue
            seen.add(key)
            for ei, e in enumerate(w['enemies']):
                we = ww['enemies'][ei] if ei < len(ww['enemies']) else None
                for bi, b in enumerate(e['bars']):
                    where = f'{w["label"]} enemy {e["index"]}' + (f' bar {b["bar"]}' if b.get('bar') else '')
                    wb = (we['bars'][bi] if we and bi < len(we['bars']) else None)
                    if wb is None:
                        added.append(f'{where}: not in the wiki file')
                        continue
                    for field, key2 in (('hp', 'hp'), ('atk', 'atk'), ('defense', 'def')):
                        pv, wv = _num(b.get(field)), wb.get(key2)
                        wvn = R.parse_number(str(wv)) if wv is not None else None
                        if wv is not None and pv != wvn:
                            different.append(f'{where}: {field} phone {money(b.get(field))} / wiki {wv}')
                    ph_sk = _all_skills(b)
                    wiki_sk = wb.get('skills', [])
                    for s in ph_sk:
                        m = next((x for x in wiki_sk if R.similarity(_title(x), s['title']) >= 0.8 and R.digits(_title(x)) == R.digits(s['title'])), None)
                        if m is None:
                            added.append(f'{where}: {s["title"]} (not on the wiki)')
                        elif R.agrees(s['text'], m.get('text', '')):
                            same += 1
                        else:
                            different.append(f'{where}: {s["title"]}: phone 「{s["text"]}」 / wiki 「{m.get("text", "")}」')
                    for x in wiki_sk:
                        if not any(R.similarity(_title(x), s['title']) >= 0.8 and R.digits(_title(x)) == R.digits(s['title']) for s in ph_sk):
                            missing.append(f'{where}: {_title(x)} (on the wiki, not read on the phone)')
        for key, ww in wk.items():
            if key not in seen:
                missing.append(f'{ww["label"]}: the wave is on the wiki, not on the phone')
    else:
        wiki = R.load_known(wiki_path)
        for w in waves:
            for e in w['enemies']:
                for b in e['bars']:
                    where = f'{w["label"]} enemy {e["index"]}' + (f' bar {b["bar"]}' if b.get('bar') else '')
                    for s in _all_skills(b):
                        entries, _ = R.find_known(s['title'], wiki)
                        if not entries:
                            added.append(f'{where}: {s["title"]} (not in the wiki dump)')
                            continue
                        best = max(R.similarity(s['text'], x['text']) for x in entries)
                        if any(R.agrees(s['text'], x['text']) for x in entries):
                            same += 1
                        else:
                            different.append(f'{where}: {s["title"]}: phone 「{s["text"]}」 / wiki 「{entries[0]["text"]}」 (similarity {best:.2f})')
    out += [f'- same: {same}', f'- added (on the phone only): {len(added)}', f'- missing (on the wiki only): {len(missing)}', f'- different: {len(different)}', '']
    out += ['## Added'] + [f'- {a}' for a in added] + ['', '## Missing'] + [f'- {m}' for m in missing] + ['', '## Different'] + [f'- {d}' for d in different]
    return chr(10).join(out) + chr(10)


def _title(x):
    t = x.get('title', '')
    return t if t.startswith('【') else f'【{t}】'


def _slug(text):
    return re.sub(r'[^0-9A-Za-z]+', '-', text).strip('-')[:40] or 'x'   # ASCII only: cv2.imwrite cannot write a CJK path on Windows (it returns False)


def _write_png(path, image):
    ok, buf = cv2.imencode('.png', image)
    if not ok:
        raise ValueError(f'cannot encode {path}')
    Path(path).write_bytes(buf.tobytes())


def write_crops(out_dir, waves):
    """One crop per entry for the eye, written into the entry (`crop`, a path under the run folder). A skill: its own rows, cut from the view(s) in which the rows were read
    (`regions`: view number, y range; several views are stacked). A bar: the portrait block and the numbers of its first capture."""
    out = Path(out_dir)
    (out / 'crops').mkdir(exist_ok=True)
    made = []
    for w in waves:
        for e in w['enemies']:
            for b in e['bars']:
                tag = f'{_slug(w["label"])}-e{e["index"]}-b{b.get("bar") or 1}'
                frames = b.get('frames') or []
                for i, sk in enumerate([s for ph in b.get('phases') or [] for s in ph['skills']] + list(b.get('skills') or []), 1):
                    if not sk.get('needs_look'):
                        continue
                    parts = []
                    for r in sk.get('regions') or []:
                        if r['shot'] < len(frames) and (out / 'frames' / frames[r['shot']]).exists():
                            img = cv2.imread(str(out / 'frames' / frames[r['shot']]))
                            parts.append(img[r['y1']:r['y2'], 40:1040])
                    if not parts:
                        continue
                    name = f'crops/{tag}-s{i}.png'
                    _write_png(out / name, np.vstack(parts) if len(parts) > 1 else parts[0])
                    sk['crop'] = name
                    made.append(name)
                sticky = b.get('sticky_frames') or []
                if sticky and (out / 'frames' / sticky[0]).exists() and (b.get('flags') or [x for x in b.get('stats_flags', []) if 'read once' in x or 'disagree' in x or 'not read' in x]):
                    name = f'crops/{tag}-numbers.png'
                    _write_png(out / name, cv2.imread(str(out / 'frames' / sticky[0]))[1150:1520, 40:1040])
                    b['crop'] = name
                    made.append(name)
    return made


def write_outputs(out_dir, stage, waves, flags, wiki=None, blocking=(), incomplete=None):
    out = Path(out_dir)
    write_crops(out, waves)   # first: the crop path is written into the entries that needs_look() lists
    data = build_json(stage, waves)
    look = needs_look(waves)
    data['needs_look'] = look
    data['walk_flags'] = flags
    blocking = list(blocking)
    if incomplete:   # work order 97: a stop. `blocking` carries it too, so that the play sheet refuses the file (play_sheet.reading_problems) without a new rule
        data['incomplete'] = dict(incomplete, waves_read=[w['label'] for w in waves if not w.get('partial')], partial=[w['label'] for w in waves if w.get('partial')])
        blocking = blocking + [f'INCOMPLETE: the walk stopped at {incomplete["wave"]} (exit {incomplete["code"]}): {incomplete["why"]}']
    data['blocking'] = list(blocking)   # work order 94: the reasons why the reading may be incomplete (exit 6); read back by --resume (the cut rows) and by --clear-block
    (out / 'STAGE-INFO.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'STAGE-INFO.md').write_text(markdown(stage, waves, flags, blocking[:-1] if incomplete else blocking, incomplete), encoding='utf-8')
    lines = ['# Needs a look', ''] + [f'- {i["where"]}: {i["what"]}' + (f' (crop {i["crop"]})' if i.get('crop') else '') for i in look]
    (out / 'NEEDS-LOOK.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if wiki:
        (out / 'WIKI-DIFF.md').write_text(wiki_diff(waves, wiki), encoding='utf-8')
    return look


# ---------------------------------------------------------------------------------------------------------------- CLI
def clear_block(out_dir, label, stage, wiki=None):
    """Work order 94 (issue 50), no phone: the operator read the wave LABEL by hand. Its block is cleared in progress.json (`cleared`) and the outputs are written again; the exit code is 6
    while any other block stays (STAGE-INFO.json `blocking`), else 0."""
    out = Path(out_dir)
    try:
        prog = json.loads((out / 'progress.json').read_text(encoding='utf-8'))
        data = json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        print(f'STOP --clear-block needs progress.json and STAGE-INFO.json of an earlier walk in {out}')
        return EXIT_USAGE
    if label not in {w['label'] for w in prog['waves']} or not wave_blocks([w for w in prog['waves'] if w['label'] == label]):
        print(f'STOP no block for the wave {label}: nothing to clear (waves with a block: {", ".join(sorted({w["label"] for w in prog["waves"] if wave_blocks([w], prog.get("cleared", []))})) or "none"})')
        return EXIT_USAGE
    prog['cleared'] = sorted(set(prog.get('cleared', [])) | {label})
    (out / 'progress.json').write_text(json.dumps(prog, ensure_ascii=False, indent=1), encoding='utf-8')
    if 'blocking' in data:
        remaining = [b for b in data['blocking'] if not b.startswith(label + ': ')]
    else:   # an STAGE-INFO.json of an older walk has no list: the blocks are the BLOCKING lines of the walk notes (review 94 Low)
        remaining = [f[len('BLOCKING: '):] for f in data.get('walk_flags', []) if f.startswith('BLOCKING: ') and not f.startswith('BLOCKING: ' + label + ': ')]
    flags = [f for f in data.get('walk_flags', []) if not (f.startswith('BLOCKING: ' + label + ': '))]
    flags.append(f'the block of {label} is cleared: the operator read this wave by hand')
    waves = list(prog['waves']) + ([prog['partial']] if prog.get('partial') else [])
    incomplete = data.get('incomplete')
    remaining = [b for b in remaining if not (incomplete and b.startswith('INCOMPLETE: '))]   # write_outputs adds it again
    write_outputs(out, data.get('stage') or stage, waves, flags, wiki, remaining, incomplete and {k: incomplete[k] for k in ('wave', 'why', 'code')})
    if remaining or incomplete:
        print('STOP-FLAGS (exit 6): ' + ' | '.join(remaining + (['INCOMPLETE: the walk stopped at ' + incomplete['wave']] if incomplete else [])))
        return EXIT_COUNT
    print(f'the block of {label} is cleared; no other block stays')
    return EXIT_OK


def stopped(walker, pilot, a, code, line):
    """Work order 97: EVERY stop (age rule, unknown screen, STOP file, an error) writes STAGE-INFO.json and STAGE-INFO.md for the waves that are read, marked INCOMPLETE with the wave
    where the walk stopped and why. The exit code is the code of the stop (never 0). A resume (`--resume`, same --out) goes on with the waves that are missing."""
    pilot.close()
    print(line)
    try:
        walker.save_progress(partial=True)
        waves = walker.stopped_waves()
        where = walker.partial['label'] if walker.partial is not None else walker.where
        write_outputs(a.out, a.stage, waves, walker.flags, a.wiki, walker.blocking, dict(wave=where, why=line, code=code))
        print(f'INCOMPLETE: STAGE-INFO.md and STAGE-INFO.json written for {sum(1 for w in waves if not w.get("partial"))} wave(s) read in full'
              f'{" and " + walker.partial["label"] + " in part" if walker.partial is not None else ""}; stopped at {where}; continue with --resume')
    except Exception as error:   # the exit code of the stop stays
        print(f'WARNING: the outputs of the stop could not be written: {type(error).__name__}: {error}')
    return code


def main(argv=None, device=None, reader=None):
    helptext.utf8_streams()   # CJK text on a cp1252 console must never end the walk
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.add_argument('--out', type=Path, help='run folder (frames, logs, results)')
    ap.add_argument('--serial', help='phone serial (default: TOS_SERIAL)')
    ap.add_argument('--known', action='append', default=[], help='extra known skill texts (JSON: seed list or wiki dump)')
    ap.add_argument('--wiki', type=Path, help='wiki dump (es.json) to compare with: WIKI-DIFF.md')
    ap.add_argument('--resume', action='store_true', help='continue a stopped walk in --out (waves in progress.json are not read again; the wave where it stopped is read again from its start). Work order 97: every stop writes STAGE-INFO.md marked INCOMPLETE; this is the way to finish it')
    ap.add_argument('--capture', choices=('png', 'raw'), default='png', help='work order 97: how the screenshot is taken: png (adb screencap -p, the default, about 1 s over USB) or raw (screencap without the PNG step: about twice as fast; raw against png was NEVER measured on the phone: run --probe first, it says whether to use it)')
    ap.add_argument('--probe', action='store_true', help='work order 98, no input: the screen that the tool sees with the score of every anchor, 10 captures of each kind (seconds, equal pairs), and READY (which --capture to use) or NOT READY with every reason. Run it first')
    ap.add_argument('--probe-capture', action='store_true', help='work order 97: no input. Take 5 screenshots of each kind (png and raw), print the seconds of each and whether the frames are equal, then end')
    ap.add_argument('--clear-block', metavar='WAVE', help='work order 94: no phone. The wave WAVE (for example RANDOM) was read BY HAND (its enemies beyond the cut row): clear its block in --out and write the outputs again. Exit 6 while another block stays')
    ap.add_argument('--max-waves', type=int, default=40)
    ap.add_argument('--expect-waves', type=int, help='optional: the number of ROWS of the wave list that you count by eye (a RANDOM row is one row; not the battle count). The tool also counts its own: every row it sees must be read and the end of the list must be proven; else exit 6')
    ap.add_argument('--settle', type=float, default=0.3, help='seconds to wait after an input before the capture')
    ap.add_argument('--carry-witness', action='store_true', help='work order 97 (a PROPOSAL for the reviewer, off by default): when no input was sent since the last capture, that capture is the first of the next pair, so a look before an input takes ONE new capture instead of two (the frame that the input is checked against is still the new one, with its own age). The stability test is the same: two equal captures')
    ap.add_argument('--max-actions', type=int, default=600, help='stop after this many inputs (the walk does not converge)')
    ap.add_argument('--fast', action='store_true', help='one capture per look instead of two equal ones (faster, trusts --settle; use after a supervised run)')
    ap.add_argument('--stage', default='stage', help='name of the stage for the output')
    ap.add_argument('--dry', nargs='+', type=Path, metavar='FRAME', help='no phone: classify these frames and print the first input the walk would make')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.dry:
        rows = []
        for p in a.dry:
            screen, why, action = describe_next(R.load(p))
            rows.append(dict(frame=str(p), screen=screen, why=why, action=action))
            if not a.json:
                print(f'{p}: {screen} ({why}) -> {action}')
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
        return EXIT_OK
    if a.out is None and not a.probe_capture and not a.probe:
        ap.error('--out DIR is required (or --dry FRAME...)')
    if a.clear_block:
        return clear_block(a.out, a.clear_block, a.stage, a.wiki)
    if a.probe or a.probe_capture:
        try:
            if a.probe:
                ready = probe(device or AdbDevice(a.serial))[0]
                return EXIT_OK if ready else EXIT_UNKNOWN
            probe_capture(device or AdbDevice(a.serial))
        except StopWalk as stop:
            print(stop.line)
            return stop.code
        except ValueError as error:   # no serial, no adb (review round 1, Low: it was a traceback)
            print(f'STOP {error}')
            return EXIT_NOT_READY
        return EXIT_OK
    a.out.mkdir(parents=True, exist_ok=True)
    known = R.load_known(SEED, *a.known)   # the wiki is compared with (--wiki), never a source of text
    reader = reader or Reader(known)
    try:
        pilot = Pilot(device or AdbDevice(a.serial, a.capture), a.out, settle=a.settle, gap=0.12 if device is None else 0, fast=a.fast, max_actions=a.max_actions, carry=a.carry_witness or None)
        walker = Walker(pilot, reader, a.out, resume=a.resume, max_waves=a.max_waves, expect_waves=a.expect_waves)
        t0 = time.perf_counter()
        try:
            walker.run()
        except StopWalk as stop:
            return stopped(walker, pilot, a, stop.code, stop.line)
        except KeyboardInterrupt:
            return stopped(walker, pilot, a, EXIT_ERROR, 'STOP interrupted by the operator (Ctrl+C)')
        except Exception as error:   # work order 97: an error of the tool itself does not lose what was read
            import traceback
            traceback.print_exc()
            return stopped(walker, pilot, a, EXIT_ERROR, f'STOP error of the tool: {type(error).__name__}: {error}')
        pilot.close()
        waves = [walker.resolve_wave(w) for w in walker.waves]
        look = write_outputs(a.out, a.stage, waves, walker.flags, a.wiki, walker.blocking)
        total = time.perf_counter() - t0
        print(f'{len(waves)} wave(s), {sum(len(w["enemies"]) for w in waves)} enemy row(s), {len(look)} item(s) need a look; {total:.0f} s '
              f'({walker.p.actions} inputs); timings per wave: {walker.timings}')
        if walker.blocking:
            print('STOP-FLAGS (exit 6): ' + ' | '.join(walker.blocking))
            return EXIT_COUNT
        return EXIT_OK
    except StopWalk as stop:
        print(stop.line)
        return stop.code
    except ValueError as error:   # no serial set, no adb
        print(f'STOP {error}')
        return EXIT_NOT_READY


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
