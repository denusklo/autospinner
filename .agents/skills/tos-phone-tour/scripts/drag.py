"""Compare two boards offline, or send one guarded MaaTouch drag."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import time
from datetime import datetime
from threading import Thread
import json
import adb_seam   # work order 69: the one seam that decides which adb is started (the real one, or the fake phone)
import helptext
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
import plan_replay   # work order 173: the board that the finger leaves when runes turn on its way
import layout  # board geometry, HUD regions and anchors of the game version in layouts/CURRENT
import route_limit   # work order 88: the exact schedule of a touch route against the move time
import special_cells
import taps as tap_tools   # work order 88: after-release taps on the team portraits
import touch_profile
from touch_profile import points
from zlib import crc32


MAATOUCH = 'CLASSPATH=/data/local/tmp/maatouch app_process / com.shxyke.MaaTouch.App'
# Work order 58: device schedule. Every packet of a drag is written to the phone one by one with a host sleep in
# between. Over Wi-Fi each packet is its own message on a link that can stall and then deliver a burst, so the spacing
# that arrives is not the spacing that was sent (and a rest before UP can be eaten by a late MOVE). In the device mode the
# phone itself waits: the host sends the packets with "s<seconds>" lines in between, and this loop on the phone sleeps and
# passes every other line to MaaTouch. The host stays LEAD_S ahead of the phone, so a stall shorter than LEAD_S changes
# nothing. USB keeps the host schedule (17 of 17 turns). Lines are data for echo and sleep only: d, m, u, c and s.
# The loop also tracks the contact: d sets t, u clears it. When its input ends (the host, the link or adb died) while t is
# still set, it sends one u 0 and c itself, so a half-sent schedule never leaves the pointer down (review 58, M3).
PACER_LOOP = ('{ t=0; while IFS= read -r l; do case $l in s*) sleep ${l#s};; *) case $l in d*) t=1;; u*) t=0;; esac; '
              'echo $l;; esac; done; [ $t = 1 ] && echo u 0 && echo c; }')
PACER = PACER_LOOP + ' | ' + MAATOUCH
# --pacer-test: the same loop in front of a sink that stamps every line with the phone's clock. No MaaTouch, no input.
PACER_SINK = 'while IFS= read -r l; do echo $l $(date +%s%N); done'

LEAD_S = 0.30            # how far ahead of the phone's schedule the host keeps the packets
CHUNK_MS = 80            # one write carries about this much of the schedule
DEVICE_SLACK_S = 0.003   # per sleep line when no measurement exists (tests); the self-test below measures it
# Review 58, M1: before the first touch of a process over Wi-Fi the phone's sleep loop is timed with dummy lines (about
# 1 s, no MaaTouch, no touch). PACER_CHECK_PAUSE_MS is above the cost of the sink's own date call, so a sleep that is
# rejected (no wait at all) cannot pass. The loop passes when its median gap is at least 0.9 x the pause and it adds at
# most half of the profile's pause to each pause. In auto mode a failed check falls back to the host schedule (reason in
# actions.log); with TOS_DRAG_SCHEDULE=device it refuses (no touch).
PACER_CHECK_PAUSE_MS = 30
PACER_CHECK_LINES = 30
MAX_DEVICE_DRAG_S = 5.0  # a device drag (plan + measured overhead per sleep) longer than the 5 s move time is refused
CHECKED = {}             # tuple(adb) -> ('device', overhead_ms) or ('host', reason): one self-test per process and serial
CAPTURE_GRACE = 1.5      # a capture that starts inside the window may take this many times its measured duration
CAPTURE_GRACE_PLUS = 1.0 # plus this many seconds
HEADER_TIMEOUT = 5.0
ATTEMPT_SECONDS = 180.0
MAX_PACKET_GAP = 1.0
MAX_CAPTURE_AGE = 3.0
CAPTURE_TRIES = 3   # work order 80: gate captures before a too old one refuses the move (one capture and two fresh ones; every one must pass every check)
OBSERVE_SECONDS = 8.0
# Work order 48 (backlog A3): the combo animation after the release can outlast the fixed window (arena logs: 5 to 11 s of
# drag, one sample per 0.7 s). While the board keeps moving the window grows, never beyond OBSERVE_MAX_SECONDS from the
# release. A board that never changed still ends the window after OBSERVE_SECONDS (exit 3).
ACTIVITY_SECONDS = 6.0
OBSERVE_MAX_SECONDS = 30.0
STABLE_SECONDS = 1.0
if adb_seam.active():
    # Work order 69, fake phone only: every adb call is the start of a process (0.2 to 2 s on a busy machine), not a USB round trip. The
    # limits that count seconds of phone latency are widened, so that the speed of the machine cannot make a drag fail. The checks
    # themselves (board comparison, one touch, never resend) are the same.
    HEADER_TIMEOUT, MAX_CAPTURE_AGE = 30.0, 15.0
    OBSERVE_SECONDS, ACTIVITY_SECONDS, OBSERVE_MAX_SECONDS = 20.0, 15.0, 60.0
RAW_WIDTH, RAW_HEIGHT = 540, 1170
RAW_BYTES = RAW_WIDTH * RAW_HEIGHT * 3
PATCH = 90
CHANNEL_DELTA = 60
MAX_CHANGED_PIXELS = PATCH * PATCH // 4
RAW_COMMAND = (f'screenrecord --size {RAW_WIDTH}x{RAW_HEIGHT} --output-format=raw-frames '
               f'--time-limit 1 - 2>/dev/null | head -c {RAW_BYTES}')
# Issue #98: the recorder sees only at its next frame that nobody reads any more. On a still screen the line above took 0.5 to 6 s for one picture, and that time counted in the age rule. FRAME_COMMAND
# gives its reader the process ID of the recorder (`exec` keeps the ID of the shell), and the reader stops exactly that recorder when it has the bytes (SIGINT: what Ctrl+C is for screenrecord).
# NOT proven on the phone. RAW_COMMAND stays: recorder_sample uses it, and a test of the app reads it here (HelperTest.kt).
FRAME_COMMAND = "sh -c 'echo $$; exec {}' | {{ read -r recorder; {}; kill -INT $recorder; }} 2>/dev/null".format(*RAW_COMMAND.split(' | '))


class GuardRefusal(ValueError):
    """A safety check refused input. Capture and decode errors are not refusals."""


class ObservationExpired(ValueError):
    """The observation window ended without confirmation, not because capture failed."""


def adb_command():
    if adb_seam.active():   # TOS_FAKE_SESSION: the fake phone, never a real device (a real TOS_SERIAL is ignored and a line says so)
        adb_seam.note_tool()
        return adb_seam.command()
    serial = os.environ.get("TOS_SERIAL")
    if not serial:
        raise ValueError("Set TOS_SERIAL to the verified phone serial.")
    return adb_seam.command(serial)


def timeout_for(limit, deadline):
    if deadline is None:
        return limit
    left = deadline - time.monotonic()
    if left <= 0:
        raise ObservationExpired('Screen observation window expired.')
    return min(limit, left)


def device_ready(adb, deadline=None):
    power = sp.check_output(adb + ["shell", "dumpsys power"], timeout=timeout_for(15, deadline))
    if not re.search(rb"\bmWakefulness=Awake\b", power):
        raise GuardRefusal("Phone is not awake. Do not unlock it.")
    focus = sp.check_output(adb + ["shell", "dumpsys window | grep mCurrentFocus"], timeout=timeout_for(15, deadline))
    if not re.search(rb"\scom\.madhead\.tos\.zh/", focus):
        raise GuardRefusal("Game is not in the foreground.")


def capture_ready(adb, deadline=None):
    device_ready(adb, deadline)
    # The recorder's fixed output size cannot establish the device coordinate system.
    displays = sp.check_output(adb + ['shell', 'dumpsys window displays'], timeout=timeout_for(15, deadline))
    sections = re.split(rb'(?m)^\s*Display: mDisplayId=(\d+)\b', displays)
    primary = [text for number, text in zip(sections[1::2], sections[2::2]) if number == b'0']
    if len(primary) != 1 or re.findall(rb'\bcur=(\d+x\d+)\b', primary[0]) != [b'1080x2340']:
        raise GuardRefusal('Expected a current 1080x2340 primary display.')


def raw_frame(raw):
    import cv2
    import numpy as np
    if len(raw) != RAW_BYTES:
        raise ValueError(f'Expected {RAW_BYTES} raw RGB bytes, got {len(raw)}.')
    rgb = np.frombuffer(raw, np.uint8).reshape(RAW_HEIGHT, RAW_WIDTH, 3)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def take_frame(command, timeout):
    """The bytes of one frame from the output of COMMAND, as soon as the last one is there. sp.check_output also waited for the end of the line on the phone (issue #98). The child that was started here
    (the adb client, by its handle) is ended on every way out; FRAME_COMMAND stops the recorder on the phone. As before: fewer bytes come back as they are (raw_frame refuses them), a line that ends with an
    error raises CalledProcessError, and TimeoutExpired after TIMEOUT seconds."""
    with sp.Popen(command, stdout=sp.PIPE) as child:
        got = []
        reader = Thread(target=lambda: got.append(child.stdout.read(RAW_BYTES)), daemon=True)
        reader.start()
        try:
            reader.join(timeout)
            if not got:
                raise sp.TimeoutExpired(command, timeout)
            if len(got[0]) < RAW_BYTES and child.wait(timeout):
                raise sp.CalledProcessError(child.returncode, command, got[0])
            return got[0]
        finally:
            child.kill()
            reader.join()   # the end of the child ends its output: nothing reads the pipe when it is closed


def capture_raw(adb, deadline=None):
    limit = timeout_for(30, deadline)
    if adb_seam.active():   # the launcher of the fake phone ends by itself, and it writes its state after the frame
        return sp.check_output(adb + ['exec-out', FRAME_COMMAND], timeout=limit)
    return take_frame(adb + ['exec-out', FRAME_COMMAND], limit)


def post_observer(adb):
    mode = os.environ.get('TOS_DRAG_OBSERVER', 'auto')
    if mode not in ('auto', 'raw', 'png'):
        raise ValueError('Use auto, raw, or png for TOS_DRAG_OBSERVER.')
    if mode == 'auto':
        return 'png' if touch_profile.is_wifi(adb[-1]) else 'raw'
    return mode


def schedule_mode(adb):
    """host: the host sleeps between packets. device: the phone sleeps (see PACER). auto: device over Wi-Fi."""
    mode = os.environ.get('TOS_DRAG_SCHEDULE', 'auto')
    if mode not in ('auto', 'host', 'device'):
        raise ValueError('Use auto, host, or device for TOS_DRAG_SCHEDULE.')
    if mode == 'auto':
        if CHECKED.get(tuple(adb), ('device',))[0] == 'host':
            return 'host'   # the self-test of the phone's sleep loop failed
        return 'device' if touch_profile.is_wifi(adb[-1]) else 'host'
    return mode


def ensure_schedule(adb, profile, limit):
    """Time the phone's sleep loop once per process and serial before the first touch of a device schedule (M1).
    Returns the measured overhead in ms per sleep, or None for the host schedule. Raises GuardRefusal in the explicit
    device mode when the loop is too slow or does not wait."""
    if schedule_mode(adb) != 'device':
        return None
    key = tuple(adb)
    if key not in CHECKED:
        try:
            if time.monotonic() + 30 >= limit:
                raise GuardRefusal('Insufficient time for the pacer self-test. No touch.')
            stats = pacer_test(adb + ['shell', PACER_LOOP + ' | ' + PACER_SINK], PACER_CHECK_PAUSE_MS, PACER_CHECK_LINES)
            overhead = stats['overhead_ms_median']
            if stats['gap_ms_median'] < 0.9 * PACER_CHECK_PAUSE_MS:
                raise ValueError(f"the phone's sleep does not wait (median gap {stats['gap_ms_median']} ms for "
                                 f"{PACER_CHECK_PAUSE_MS} ms)")
            CHECKED[key] = ('device', max(0.0, overhead))
        except (ValueError, OSError, sp.SubprocessError) as error:
            CHECKED[key] = ('host', f'pacer self-test failed: {error}')
    mode, value = CHECKED[key]
    explicit = os.environ.get('TOS_DRAG_SCHEDULE', 'auto') == 'device'
    if mode == 'device' and value > profile.pause_ms / 2:
        mode, value = 'host', (f'the phone adds {value} ms to each pause, more than half of the {profile.pause_ms} ms '
                               f'of {profile.name}')
        CHECKED[key] = (mode, value)
    if mode == 'host':
        if explicit:
            raise GuardRefusal(f'Device schedule refused: {value}. Use TOS_DRAG_SCHEDULE=host. No touch.')
        return None
    return value


def maatouch_command(adb):
    return PACER if schedule_mode(adb) == 'device' else MAATOUCH


def complete_png(data):
    """Require one static image. OpenCV can ignore data after the first image."""
    off = 8
    buf = memoryview(data)
    while off + 12 <= len(data):
        size, kind = struct.unpack_from('>I4s', data, off)
        end = off + size + 12
        if end > len(data) or crc32(buf[off+4:end-4]) != struct.unpack_from('>I', data, end-4)[0]:
            return False
        if kind == b'IEND':
            return size == 0 and end == len(data)
        if (kind == b'IHDR' and off != 8) or kind in (b'acTL', b'fcTL', b'fdAT'):
            return False
        off = end
    return False


def capture_png(adb, deadline):
    import cv2
    import numpy as np
    data = sp.check_output(adb + ['exec-out', 'screencap', '-p'], timeout=timeout_for(8, deadline))
    if (not data.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR') or
            data[16:24] != struct.pack('>II', 1080, 2340) or data[24:26] not in (b'\x08\x02', b'\x08\x06') or
            not complete_png(data)):
        raise ValueError('Expected a complete native 1080x2340 RGB screencap PNG.')
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None or frame.shape != (2340, 1080, 3):
        raise ValueError('Incomplete screencap PNG.')
    return frame


# Each command owns its scratch directory, never a touch stream or a prior sample.
SAMPLE_FILE = '''set -e
umask 077
d=$(mktemp -d /data/local/tmp/tos-observe-XXXXXXXX)
f=$d/frame
trap 'rm -f "$f" "$d/board"; rmdir "$d"' 0
trap 'exit 1' HUP INT TERM
'''
SCREEN_W, SCREEN_H = layout.load().screen
BOARD_TOP, BOARD_BOTTOM = layout.load().board_rows()
BOARD_HEIGHT = BOARD_BOTTOM - BOARD_TOP
BOARD_LEFT, CELL = layout.load().board()['left'], layout.load().board()['cell']
NATIVE_BYTES = 1080 * 2340 * 4
BOARD_PROBE = SAMPLE_FILE + f'''timeout 4 screencap > "$f"
n=$(wc -c < "$f")
[ "$n" -eq {NATIVE_BYTES + 16} ] || exit 1
tail -c {(SCREEN_H-BOARD_TOP)*SCREEN_W*4} "$f" | head -c {BOARD_HEIGHT*SCREEN_W*4} > "$d/board"
[ "$(wc -c < "$d/board")" -eq {BOARD_HEIGHT*SCREEN_W*4} ] || exit 1
sum=$(sha256sum < "$d/board")
head -c 16 "$f"
printf '%s' "${{sum%% *}}"
'''


def native_board_digest(adb, deadline):
    data = sp.check_output(adb + ['exec-out', BOARD_PROBE], timeout=timeout_for(8, deadline))
    # Pin the 16-byte Android layout: width, height, RGBA_8888, sRGB. Never infer it from a short frame.
    if data[:16] != struct.pack('<IIII', 1080, 2340, 1, 1) or not re.fullmatch(rb'[0-9a-f]{64}', data[16:]):
        raise ValueError('Invalid native board digest.')
    return data[16:]


def recorder_sample(adb, deadline, previous):
    if not previous:
        return capture_raw(adb, deadline)
    # Only an identical FULL frame can use the short reply. A HUD-only change needs new pixels.
    digest = sha256(previous).hexdigest()
    command = SAMPLE_FILE + f'''{RAW_COMMAND} > "$f"
[ "$(wc -c < "$f")" -eq {RAW_BYTES} ] || exit 1
sum=$(sha256sum < "$f")
if [ "${{sum%% *}}" = {digest} ]; then printf '=%s' "${{sum%% *}}"; else printf F; cat "$f"; fi
'''
    data = sp.check_output(adb + ['exec-out', command], timeout=timeout_for(8, deadline))
    if data == b'=' + digest.encode('ascii'):
        return previous
    if len(data) != RAW_BYTES + 1 or data[:1] != b'F':
        raise ValueError('Incomplete recorder sample.')
    return data[1:]


def fast_png(frame):
    import cv2
    return cv2.resize(frame, (RAW_WIDTH, RAW_HEIGHT), interpolation=cv2.INTER_AREA)


def board(frame, archive=False):
    if frame is not None and frame.shape == (RAW_HEIGHT, RAW_WIDTH, 3):
        return frame[BOARD_TOP // 2:BOARD_BOTTOM // 2, :]
    if archive and frame is not None and frame.shape == (2340, 1080, 3):
        return frame[BOARD_TOP:BOARD_BOTTOM, :]
    raise ValueError('Expected a 540x1170 capture from --capture-ref. No touch.')


def read_board(path, archive=False):
    import cv2
    import numpy as np
    data = path.read_bytes()
    if path.suffix.lower() == '.raw':
        return board(raw_frame(data))
    if path.suffix.lower() != '.png' or not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Expected a raw RGB capture or lossless PNG.')
    return board(cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR), archive)


def reference_frame(path):
    """The whole 540x1170 frame of a reference file: a raw RGB capture or a lossless PNG (what read_board accepts)."""
    import cv2
    import numpy as np
    path = Path(path)
    data = path.read_bytes()
    if path.suffix.lower() == '.raw':
        return raw_frame(data)
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data.startswith(b'\x89PNG\r\n\x1a\n') else None
    if frame is None or frame.shape != (RAW_HEIGHT, RAW_WIDTH, 3):
        raise ValueError('Expected a raw RGB capture or lossless PNG.')
    return frame


def no_selection_prompt(frame):
    """Work order 126 (issue #13, the open hole of review 118): GuardRefusal when FRAME shows a selection prompt (selection_prompt.py: the game waits for the choice of a skill, not for a
    move), with the reason of work order 118 (`selection_prompt: ...` or `selection_prompt_maybe: ...`). Every send goes through it: the reference of a plan (execute_plan: also a typed
    plan of `drag.py RUN REF PLAN`, which no other tool has checked) and every capture before the touch (send_once), before the board comparison. Reads one frame; no touch."""
    import selection_prompt
    why = selection_prompt.problem(frame)
    if why:
        raise GuardRefusal(why)


def capture_reference(adb, out, deadline=None):
    import cv2
    if out.suffix.lower() not in ('.raw', '.png'):
        raise ValueError('Use --capture-ref OUT.raw or OUT.png.')
    capture_ready(adb, deadline)
    raw = capture_raw(adb, deadline)
    frame = raw_frame(raw)
    if not board(frame).any():
        raise ValueError('Black reference board. No touch.')
    if out.suffix.lower() == '.png':
        ok, png = cv2.imencode('.png', frame)
        if not ok:
            raise ValueError('Cannot encode the reference PNG.')
        raw = png.tobytes()
    with out.open('xb') as dest:
        dest.write(raw)


USAGE = '''usage: drag.py RUN_DIR FAST_REF PLAN [--animated "c,r ..."] [--shocked "c,r ..."] [--shocked-series "REF REF ..."] [--overlay frost|burn|grid] [--start-portrait N] [--allow-kind purify_mark --allow-cells C,R+C,R]   one guarded drag, sent at most once
       drag.py --capture-ref OUT.png|OUT.raw                   save the 540x1170 gate reference (no touch)
       drag.py --plan-test PLAN [--animated ...]               check a dry solver log, and that its PATH leads to its BOARD_AFTER_ROW (no input)
       drag.py --gate-test REF LIVE_FRAME [--animated ...]     compare two saved boards (no input)
       drag.py --route-timing PLAN [--observed-board ROWS.txt] scheduled delays and release layout (no input)
       drag.py RUN_DIR FAST_REF PLAN --launch-slots 1,2,6 [--tap-delay-ms 60] [--tap-gap-ms 250] [--launch-min-groups 2]   the same drag, then portrait taps in the same stream
       drag.py --tap-test PLAN --launch-slots 1,2,6 [...]      print the planned taps and the guard verdict (no input)
       drag.py --pacer-test [PAUSE_MS [COUNT]]                 time the phone's sleep loop with dummy lines (no touch, no MaaTouch)

Exit codes of the live drag: 0 a changed board stayed stable (not proof that every move reached the game);
1 stopped before touch-down (a guard refused; read the message, do not bypass it); 5 MOVE TOO LONG with taps (the real drag was above the move time minus the guard: taps dropped, the game may have ended the move early; look at the phone); 4 STUCK POINTER after taps (dumpsys input lists a touching pointer: all input may be blocked, STOP, reboot the phone, send nothing more); 3 touch-down was attempted but
dispatch, release or observation was inconclusive: inspect the phone and actions.log, never resend the drag or the
release. The observation after the release lasts 8 s and grows by up to 6 s after each board movement (at most 30 s), so
a long combo animation is waited for, and a Wi-Fi capture that started inside the window may finish after it; a board that
never changes still ends with exit 3, unless the last frame shows the move was played (work order 63: the result screen, the
VICTORY banner, a new wave banner or a new enemy line-up: exit 0 and the reason). The touch profile defaults by transport:
USB fast-hold (17 of 17 turns matched), Wi-Fi wifi-hold (fast-hold over Wi-Fi: 1 of 2). An unknown or special rune needs the user's answer first (special_cells.py): run
phone/tools/ask_user.py on the frame.
'''


def take_animated_option(args):
    if '--animated' not in args:
        return args, ()
    i = args.index('--animated')
    if args.count('--animated') != 1 or i + 1 == len(args):
        raise ValueError('Use --animated once with one quoted list of cells.')
    tokens = str(args[i + 1]).split()
    if not 1 <= len(tokens) <= 6:
        raise ValueError('List 1 to 6 animated cells.')
    if not all(re.fullmatch(r'[0-5],[0-4]', token) for token in tokens):
        raise ValueError('Invalid animated cell. Use column,row, from 0,0 to 5,4.')
    if len(set(tokens)) != len(tokens):
        raise ValueError('Duplicate animated cell.')
    cells = tuple(tuple(map(int, token.split(','))) for token in tokens)
    return args[:i] + args[i + 2:], cells


SHOCKED_MAX = 12   # work order 89: the most shocked cells a plan may name (8 were seen: 諸神 W2). Unknown animation (--animated) stays at 6.


def take_shocked_option(args):
    """--shocked "c,r ..." (work order 89): 1 to SHOCKED_MAX cells that the enemy skill (電擊) shocks. Each must look shocked on the frame (special_cells.PreTouch.shocked),
    the route may enter none, and the board comparison leaves them out (they flicker). Returns (args without the option, cells)."""
    if '--shocked' not in args:
        return args, ()
    i = args.index('--shocked')
    if args.count('--shocked') != 1 or i + 1 == len(args):
        raise ValueError('Use --shocked once with one quoted list of cells.')
    tokens = str(args[i + 1]).split()
    if not 1 <= len(tokens) <= SHOCKED_MAX:
        raise ValueError(f'List 1 to {SHOCKED_MAX} shocked cells.')
    if not all(re.fullmatch(r'[0-5],[0-4]', token) for token in tokens):
        raise ValueError('Invalid shocked cell. Use column,row, from 0,0 to 5,4.')
    if len(set(tokens)) != len(tokens):
        raise ValueError('Duplicate shocked cell.')
    return args[:i] + args[i + 2:], tuple(tuple(map(int, token.split(','))) for token in tokens)


def take_shocked_series_option(args):
    """--shocked-series "REF REF ..." (work order 96): 4 to 8 more captures of the same board (`--capture-ref OUT.raw`, one after the other, no touch) that prove the cells named by --shocked
    when one capture hides the lightning or the wash. Needs --shocked. Returns (args without the option, list of frames' paths)."""
    if '--shocked-series' not in args:
        return args, ()
    i = args.index('--shocked-series')
    if args.count('--shocked-series') != 1 or i + 1 == len(args):
        raise ValueError('Use --shocked-series once with one quoted list of capture files.')
    paths = str(args[i + 1]).split()
    if not 4 <= len(paths) <= 8:
        raise ValueError('List 4 to 8 captures for --shocked-series (6 to 8 are asked for, one after the other).')
    for name in paths:
        if not Path(name).is_file():
            raise ValueError(f'No such capture: {name}')
    return args[:i] + args[i + 2:], tuple(paths)


def check_series_fresh(run, ref, paths):
    """Review 96 round 1 (M), fails closed: the captures of --shocked-series must be taken in THIS run: inside the run folder, not older than the reference capture minus 10 minutes, newer than the end
    of the last move of the run (the newest `.post.raw`), and not in the future. A file that fails is a ValueError (no touch). The board itself is compared by the gate (PreTouch._series_on_this_board)."""
    run = Path(run).resolve()
    newest_move = max([p.stat().st_mtime for p in run.glob('*.post.raw')] or [0.0])
    ref_time = Path(ref).stat().st_mtime if Path(ref).is_file() else None
    now = time.time()
    for name in paths:
        path = Path(name).resolve()
        if run not in path.parents:
            raise ValueError(f'Shocked series: {name} is not in the run folder {run}. Take the series in this run. No touch.')
        when = path.stat().st_mtime
        if when <= newest_move:
            raise ValueError(f'Shocked series: {name} is older than the last move of this run. Take the series again after the last move. No touch.')
        if ref_time is not None and when < ref_time - 600:
            raise ValueError(f'Shocked series: {name} is more than 10 minutes older than the reference capture. No touch.')
        if when > now + 5:
            raise ValueError(f'Shocked series: {name} has a time in the future. No touch.')


def load_series(paths):
    """The captures of --shocked-series as 540x1170 BGR frames."""
    import shock_colour
    return tuple(shock_colour.load(p) for p in paths)


def take_start_portrait_option(args):
    """--start-portrait N (work order 93): the move starts with the finger DOWN ON THE PORTRAIT of team slot N (1 to 6; the 起動浮標 of 千變萬化的贋造魔女 W2: the user: "drag from that
    角色, the rune dragged follows the card type"), goes straight down into the top cell of column N-1 and then follows the plan path, which must start at that cell. Returns
    (args without the option, N or None). The gate checks, on the reference and on every live frame, that the buoy mark is on THAT portrait and that the board is the dimmed board
    of a buoy move; the plan must carry START_PORTRAIT=N and START_PORTRAIT_RESULT ... ok (autospin.js --touch-route --start-portrait N --portrait-colour L)."""
    if '--start-portrait' not in args:
        return args, None
    i = args.index('--start-portrait')
    if args.count('--start-portrait') != 1 or i + 1 == len(args) or not re.fullmatch(r'[1-6]', str(args[i + 1])):
        raise ValueError('Use --start-portrait once with the team slot 1 to 6.')
    return args[:i] + args[i + 2:], int(args[i + 1])


PORTRAIT_LEAD_STEPS = (0, 35, 70, 105, 140)   # the finger goes straight down from the portrait in 35 px steps (the proven sends m392 slot 4 and m396 slot 6 of 2026-12-16: y 1090 to 1230)


def PORTRAIT_X(slot):
    """Screen x of the portrait of team SLOT; it is also the x of the board column SLOT-1 (the layout says so: portraits.centers_x)."""
    return layout.load().portrait_center(slot)[0]


def portrait_lead(slot):
    """The points of the finger from the portrait of SLOT down to the top of the board (native coordinates, from the layout)."""
    x, y = layout.load().portrait_center(slot)
    return tuple((x, y + step) for step in PORTRAIT_LEAD_STEPS)


def start_portrait_plan(text, slot, path):
    """The plan of a portrait start: the path starts on the top cell of column SLOT-1, the plan says START_PORTRAIT=SLOT and its result is ok. GuardRefusal otherwise."""
    if tuple(path[0]) != (slot - 1, 0):
        raise GuardRefusal(f'The plan starts at {tuple(path[0])}, not at the top cell {(slot - 1, 0)} of the column of slot {slot}. No touch.')
    said = re.search(r'^\[TOS\] START_PORTRAIT=(\d) ', text or '', re.M)
    if said is None or int(said[1]) != slot:
        raise GuardRefusal(f'The plan has no START_PORTRAIT={slot} line: plan again with autospin.js --touch-route --start-portrait {slot} --portrait-colour L (the card type). No touch.')
    if not re.search(r'^\[TOS\] START_PORTRAIT_RESULT=.* ok$', text, re.M):
        raise GuardRefusal('The plan does not say START_PORTRAIT_RESULT ... ok (the start cell and the held rune must stay out of the first batch). No touch.')
    batch = special_cells.first_batch(text)   # review 93 round 1 (L): the gate looks itself, it does not trust the RESULT line alone
    if batch is None:
        raise GuardRefusal('The plan has no FIRST_WAVE_CLEARED line: the first batch cannot be checked against the start cell and the held rune. No touch.')
    held = [tuple(c) for c in (path[0], path[-1]) if tuple(c) in batch]
    if held:
        raise GuardRefusal(f'The start cell or the cell where the held rune lands {held[0]} is in the first batch (FIRST_WAVE_CLEARED). No touch.')


ALLOW_KINDS = ('purify_mark',)   # work order 116 round 2: the one blocked state that the exception rule for marks may open for a typed plan (never fog, never a dark board)


def take_allow_option(args):
    """--allow-kind purify_mark --allow-cells C,R+C,R (work order 116 round 2): the commander's exception rule for marks (docs/game/backlog.md) for the 淨化印記 mark, for ONE typed plan.
    Both options or none. The cells must be exactly the cells that the reader marks on the reference and on the live frame (special_cells.PreTouch). Returns (args without them, cells)."""
    found = {}
    for name in ('--allow-kind', '--allow-cells'):
        if name in args:
            i = args.index(name)
            if args.count(name) != 1 or i + 1 == len(args):
                raise ValueError(f'Use {name} once with one value. No touch.')
            found[name] = str(args[i + 1])
            args = args[:i] + args[i + 2:]
    if not found:
        return args, ()
    if len(found) != 2:
        raise ValueError('Use --allow-kind and --allow-cells together. No touch.')
    if found['--allow-kind'] not in ALLOW_KINDS:
        raise ValueError(f'--allow-kind {found["--allow-kind"]!r} is not allowed. Known: ' + ', '.join(ALLOW_KINDS) + '. No touch.')
    if not re.fullmatch(r'[0-5],[0-4](\+[0-5],[0-4]){0,29}', found['--allow-cells']):
        raise ValueError('--allow-cells needs the marked cells as C,R+C,R (column 0 to 5, row 0 to 4). No touch.')
    cells = tuple(tuple(map(int, token.split(','))) for token in found['--allow-cells'].split('+'))
    if len(set(cells)) != len(cells):
        raise ValueError('Duplicate cell in --allow-cells. No touch.')
    return args, cells


OVERLAY_NAMES = ('frost', 'burn', 'grid')


def take_overlay_option(args):
    """--overlay NAME (work order 93): the enemy text of the wave names a board overlay that animates (frost: 寒之氣, burn: 灼熱地型, grid: 結界地型). When the picture test of
    marks.py sees that overlay on the gate frame, the board comparison before the touch covers only the cells of the route and of the first batch (the rest is logged as ignored).
    An unknown name is refused. Returns (args without the option, name or None)."""
    if '--overlay' not in args:
        return args, None
    i = args.index('--overlay')
    if args.count('--overlay') != 1 or i + 1 == len(args):
        raise ValueError('Use --overlay once with one name: ' + ', '.join(OVERLAY_NAMES) + '.')
    name = str(args[i + 1])
    if name not in OVERLAY_NAMES:
        raise ValueError(f'Unknown overlay {name!r}. Known: ' + ', '.join(OVERLAY_NAMES) + '. No touch.')
    return args[:i] + args[i + 2:], name


def overlay_compare_cells(plan_text, path):
    """The cells that the comparison keeps with an overlay: the cells of the route and the cells of the first batch (FIRST_WAVE_CLEARED). None when the plan does not
    name the first batch (then nothing is limited: as without the flag)."""
    batch = special_cells.first_batch(plan_text)
    if batch is None or not batch:
        return None
    return set(path) | batch


OVERLAY_READABLE_MIN = 12   # the cells that the typed board is checked against: fewer than this and the typed board has no proof (the overlay hides too much)


def overlay_board_check(frame, plan_text, keep=None):
    """Work order 93 (item 2), work order 104: with a limited comparison the typed (planned) board must still agree with every cell that CAN be read on the frame. A cell is read by the
    hue vote or by the symbol (overlay_read.read_cell; two readings that differ are a conflict, no reading). A disagreement, a kept cell (route or first batch) that cannot be read, too few
    readable cells, or a plan without a board refuses (GuardRefusal). The cells outside the route and the first batch that cannot be read are UNVERIFIED: overlay_read.exposure says what
    they may cost, and a send whose rule could break is refused. Returns a log line."""
    import overlay_read
    letters = special_cells.plan_letters(plan_text)
    if not letters:
        raise GuardRefusal('An overlay move needs the plan board (BOARD_ROW lines) to check against the frame. No touch.')
    small = small_frame(frame)
    readings = overlay_read.read_board(small)
    agree, disagree, unreadable, conflicts = overlay_read.check_typed_board(small, letters, readings)
    cells = lambda group: ' '.join(f'{x},{y}' for x, y in sorted(group, key=lambda c: (c[1], c[0])))   # noqa: E731
    if disagree:
        raise GuardRefusal('The plan board differs from the frame on cell(s) the reader can read: ' + '; '.join(
            f'{x},{y} plan {letters[x, y]}, frame {readings[x, y].letter} ({readings[x, y].how}: {readings[x, y].note})' for x, y in sorted(disagree, key=lambda c: (c[1], c[0]))) + '. No touch.')
    hidden = sorted((c for c in (keep or ()) if c in set(unreadable) | set(conflicts)), key=lambda c: (c[1], c[0]))   # review 93 round 1 (H): a cell of the route or the first batch that cannot be read proves nothing
    if hidden:
        raise GuardRefusal('A cell of the route or of the first batch is hidden by the overlay and cannot be read: ' + cells(hidden)
                           + (' (two readings differ: ' + '; '.join(f'{x},{y} {readings[x, y].note}' for x, y in hidden if readings[x, y].how == 'conflict') + ')' if any(readings[c].how == 'conflict' for c in hidden) else '')
                           + '. The typed letter would stand unchecked. No touch.')
    if len(agree) < OVERLAY_READABLE_MIN:
        raise GuardRefusal(f'Only {len(agree)} of 30 cells can be read under the overlay (at least {OVERLAY_READABLE_MIN} are needed to check the plan board). No touch.')
    unverified = (set(unreadable) | set(conflicts)) - set(keep or ())
    risk = overlay_read.exposure(plan_text, route(plan_text), unverified)
    if risk.refused:
        raise GuardRefusal('Unverified cells outside the route and the first batch could break the plan: ' + risk.why + '. No touch.')
    by_symbol = sorted(c for c in agree if readings[c].how == 'symbol')
    return (f'plan board agrees with {len(agree)} readable cells ({len(by_symbol)} by the symbol alone' + (': ' + cells(by_symbol) if by_symbol else '') + f'); cannot read: {cells(set(unreadable) | set(conflicts)) or "none"}; '
            + risk.why)


def small_frame(frame):
    """The 540x1170 frame of a full frame (a native 1080x2340 PNG is scaled down; marks.py reads 540x1170)."""
    import cv2
    return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame


def overlay_ignored(frame, name, plan_text, path):
    """(cells to leave out of the comparison, log line). The picture test must see NAME on FRAME (a 540x1170 frame) and the plan must name its first batch; else (set(), line
    that says why the comparison stays as it is)."""
    import marks
    seen = marks.typed_overlays(small_frame(frame))
    if name not in seen:
        return set(), f'overlay {name}: not recognised on the gate frame (pictures seen: {", ".join(sorted(seen)) or "none"}); the board comparison stays on all cells'
    keep = overlay_compare_cells(plan_text, path)
    if keep is None:
        return set(), f'overlay {name}: the plan names no first batch (FIRST_WAVE_CLEARED); the board comparison stays on all cells'
    ignored = {(x, y) for y in range(5) for x in range(6)} - keep
    cells = lambda group: ' '.join(f'{x},{y}' for x, y in sorted(group, key=lambda c: (c[1], c[0])))   # noqa: E731
    return ignored, (f'overlay {name} recognised on the gate frame: the board comparison covers the route and the first batch only; compared {cells(keep)}; '
                     f'ignored {cells(ignored) or "none"}')


def check_steps(path):
    if any(abs(a-c) + abs(b-d) != 1 for (a, b), (c, d) in zip(path, path[1:])):
        raise ValueError('Each move must go to an orthogonal neighbor. No touch.')


def patch_counts(reference, live):
    """Count changed pixels in the central 90x90 capture pixels of each cell."""
    import cv2
    import numpy as np
    if reference.shape != live.shape:
        raise ValueError('Capture sizes differ. Do not resize the reference. No touch.')
    if reference.shape not in ((450,540,3),(900,1080,3)) or any(b.dtype != np.uint8 for b in (reference,live)):
        raise ValueError('Unexpected board geometry or pixel format.')
    if any(not np.any(b != b[0,0]) for b in (reference,live)):
        raise GuardRefusal('Uniform board region. No usable comparison.')
    size = reference.shape[1] // 6
    start = (size - PATCH) // 2
    crop = slice(start, start + PATCH)
    diff = cv2.absdiff(reference, live).reshape(5, size, 6, size, 3)
    hot = (diff[:,crop,:,crop,:] > CHANNEL_DELTA).any(axis=4)
    return hot.sum(axis=(1,3))


def compare_boards(reference, live, animated=()):
    counts = patch_counts(reference, live)
    bad = [(x,y) for y in range(5) for x in range(6) if (x,y) not in animated and counts[y,x] > MAX_CHANGED_PIXELS]
    detail = ', '.join(f'{x},{y}: {counts[y,x]}/{PATCH*PATCH}' for x,y in bad)
    return bad, detail


def changed_cells(reference, live, animated=()):
    return compare_boards(reference, live, animated)[0]


def route(text):
    marker = re.search(r"MISS|ABORT", text, re.I)
    if marker:
        raise ValueError(f"Plan contains {marker[0].upper()}. No touch.")
    lines = text.rstrip().splitlines()
    if '[TOS]' in text and lines[-1].strip() not in (
        '[TOS] DRY_RUN=1', '[TOS] DRY_RUN=1 (no touch sent)'
    ):
        raise ValueError('Autospin log lacks the final [TOS] DRY_RUN=1 marker. No touch.')
    for line in lines:
        if re.search(r"\b\w+_RESULT\b", line, re.I) and not re.search(r"(?:=|\s)ok\s*$", line, re.I):
            raise ValueError("A solver result does not say ok. No touch.")
    rows = re.findall(r"\bpath=([^\r\n]*)", text, re.I)
    if len(rows) != 1:
        raise ValueError("Expected one path= or PATH= in the plan.")
    cells = rows[0].split()
    if len(cells) < 2 or not all(re.fullmatch(r"[0-5],[0-4]", cell) for cell in cells):
        raise ValueError("Invalid board path.")
    path = [tuple(map(int, cell.split(","))) for cell in cells]
    check_steps(path)
    return path


def release_rows(text, path):
    """Predict the layout that the finger leaves, before any matches dissolve or new runes fall: the swaps of PATH, and the runes that turn on its way when the plan log TEXT says so (work order 173, 轉化)."""
    rows = re.findall(r'^\[TOS\] BOARD_ROW(\d+)=(.*)$', text, re.M)
    colors = dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h')
    if [k for k, _ in rows] != list('01234'):
        return None
    grid = [[colors.get(c) for c in row.strip().split(',')] for _,row in rows]
    if any(len(row) != 6 or not all(row) for row in grid): return None
    after = plan_replay.moved({(x,y): grid[y][x] for y in range(5) for x in range(6)}, path, plan_replay.turns(text))
    return [''.join(after[x,y] for x in range(6)) for y in range(5)]


def checked_points(path, animated, profile=touch_profile.CONSERVATIVE, lead=()):
    check_steps(path)
    for cell in path:
        if cell in animated:
            raise ValueError(f'Animated cell {cell} is on the planned path. No touch.')
    coords = tuple(points(path, profile))
    if animated:
        for x, y in coords:
            # The board origin and cell size come from the layout. Each cell includes its top and left edges.
            cell = ((x - BOARD_LEFT) // CELL, (y - BOARD_TOP) // CELL)
            if cell in animated:
                raise ValueError(f'Touch point {(x, y)} is in animated cell {cell}. No touch.')
    return tuple(lead) + coords


def wait_for_header(stdout):
    # Windows pipes do not support select(). Only this reader can block on stdout.
    ready = False

    def read_header():
        nonlocal ready
        try:
            caps = re.fullmatch(rb'\^ (\d+) 1080 2340 (\d+)\r?\n', stdout.readline(1024))
            if not caps or int(caps[1]) < 1 or int(caps[2]) < 100:
                return
            ready = bool(re.fullmatch(rb'\$ [1-9]\d*\r?\n', stdout.readline(1024)))
        except (OSError, ValueError):
            return  # Cleanup can close the pipe after a timeout.

    reader = Thread(target=read_header, daemon=True)
    reader.start()
    reader.join(HEADER_TIMEOUT)
    if reader.is_alive():
        raise GuardRefusal('MaaTouch readiness header timed out. No touch.')
    if not ready:
        raise GuardRefusal('Missing or invalid MaaTouch readiness header. No touch.')


def nonblocking_input(pipe):
    """Never wait for the receiver to make room. A short write is an uncertain outcome."""
    if os.name != 'nt':
        os.set_blocking(pipe.fileno(), False)
        return
    # Python 3.10 on Windows cannot use os.set_blocking on a pipe.
    import ctypes
    from ctypes import wintypes
    import msvcrt
    set_mode = ctypes.WinDLL('kernel32', use_last_error=True).SetNamedPipeHandleState
    word = wintypes.DWORD
    set_mode.argtypes = [wintypes.HANDLE, *([ctypes.POINTER(word)] * 3)]
    set_mode.restype = wintypes.BOOL
    if not set_mode(msvcrt.get_osfhandle(pipe.fileno()), ctypes.byref(word(1)), None, None):  # PIPE_NOWAIT
        raise ctypes.WinError(ctypes.get_last_error())


@lru_cache(maxsize=1)
def windows_peek():
    import ctypes
    from ctypes import wintypes
    peek = ctypes.WinDLL('kernel32', use_last_error=True).PeekNamedPipe
    peek.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                     ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
    peek.restype = wintypes.BOOL
    return peek


def require_quiet_pipe(pipe, *, expect_eof=False):
    """Require silence while open and an empty EOF after cleanup. Never discard a warning byte."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        import msvcrt
        count = wintypes.DWORD()
        ok = windows_peek()(msvcrt.get_osfhandle(pipe.fileno()), None, 0, None, ctypes.byref(count), None)
        if ok and not count.value and not expect_eof:
            return
        if not ok and expect_eof and ctypes.get_last_error() == 109:  # ERROR_BROKEN_PIPE
            return
    else:
        import select
        readable = bool(select.select([pipe], [], [], 0)[0])
        if not readable and not expect_eof:
            return
        if readable and expect_eof and pipe.read(1) == b'':  # Only reader, unbuffered pipe.
            return
    raise GuardRefusal('Unexpected MaaTouch output or pipe state after the PID. Do not resend.')


@contextmanager
def maatouch_stream(adb, attempt):
    proc = sp.Popen(adb + ['shell', maatouch_command(adb)], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0)
    try:
        try:
            nonblocking_input(proc.stdin)
            wait_for_header(proc.stdout)
            proc.check_status = lambda: require_quiet_pipe(proc.stdout)
            yield proc
            proc.check_status()  # EOF is not normal until we close stdin.
        finally:
            try:
                proc.stdin.close()
            finally:
                try:
                    proc.wait(timeout=3)
                except sp.TimeoutExpired:
                    attempt.stream_wait_timeout = True
                    proc.kill()  # Only the owned ADB client. Never open another stream.
                    proc.wait(timeout=2)
        require_quiet_pipe(proc.stdout, expect_eof=True)  # A warning can arrive in response to UP or close.
    finally:
        proc.stdout.close()


class TurnStream:
    """One lazy, pinned stream for one turn loop. Never reconnect or send input on close."""
    def __init__(self, adb):
        self.stack = ExitStack()
        self.adb = tuple(adb)
        self.proc = self.last = None
        self.closed = False
        self.cleanup = Attempt()

    def close(self):
        if self.closed: return
        self.closed = True
        self.stack.close()

    def finish(self):
        issue = None
        try:
            if self.proc is not None and not self.closed: self.check()
        except (ValueError, OSError, KeyboardInterrupt) as e:
            issue = str(e) or type(e).__name__
        finally:
            try:
                self.close()
            except (ValueError, OSError, sp.SubprocessError, KeyboardInterrupt) as e:
                issue = f'MaaTouch cleanup: {type(e).__name__}: {e}'
        if self.cleanup.stream_wait_timeout: return 'MaaTouch cleanup timed out.'
        return issue

    def check(self):
        if self.closed or self.proc.poll() is not None:
            raise GuardRefusal('MaaTouch closed. Do not reconnect.')
        self.proc.check_status()

    @contextmanager
    def borrow(self, adb, attempt):
        if self.closed or tuple(adb) != self.adb or (self.last is not None and not self.last.confirmed):
            raise GuardRefusal('Cannot reuse an uncertain or different touch session.')
        self.last = attempt
        if self.proc is None:
            self.proc = self.stack.enter_context(maatouch_stream(adb, self.cleanup))
        try:
            self.check()
            yield self.proc
        except BaseException:
            self.close()  # Do not keep an uncertain contact open during post-turn inspection.
            raise


def write_packet(stream, packet):
    if stream.write(packet) != len(packet):
        raise OSError('Incomplete MaaTouch write. Do not retry.')


def pacer_stats(stamps, pause_ms):
    """stamps: the phone's clock (ns) for each dummy line. Gaps between lines against the scheduled pause."""
    gaps = sorted((b - a) / 1e6 for a, b in zip(stamps, stamps[1:]))
    if not gaps:
        raise ValueError('Too few stamped lines.')
    median = gaps[len(gaps) // 2]
    return dict(lines=len(stamps), pause_ms=pause_ms, gap_ms_min=round(gaps[0], 1), gap_ms_median=round(median, 1),
                gap_ms_p90=round(gaps[int(len(gaps) * 0.9)], 1), gap_ms_max=round(gaps[-1], 1),
                overhead_ms_median=round(median - pause_ms, 1))


def pacer_test(argv, pause_ms, count, timeout=30):
    """Send COUNT dummy lines with a pause line between each, all in one write, to the phone's sleep loop and read the
    lines back with the phone's own time stamps. Shows what the loop adds to each pause (DEVICE_SLACK_S). It sends no
    touch: MaaTouch is not started."""
    data = b''.join(f's{pause_ms / 1000:.3f}\nm 0 0 0 100\n'.encode() for _ in range(count))
    done = sp.run(argv, input=data, stdout=sp.PIPE, timeout=timeout)
    stamps = []
    for line in done.stdout.decode('ascii', 'replace').splitlines():
        parts = line.split()
        if len(parts) == 6 and parts[:5] == ['m', '0', '0', '0', '100'] and parts[5].isdigit():
            stamps.append(int(parts[5]))
    if len(stamps) != count:
        raise ValueError(f'Expected {count} stamped lines, got {len(stamps)} (exit {done.returncode}).')
    return pacer_stats(stamps, pause_ms)


@dataclass
class DevicePlan:
    chunks: list         # [(due_ms, bytes)]
    end_ms: float        # the last event of the schedule (the UP, or the UP of the last tap), ms after DOWN
    sleeps: int          # sleep lines of the whole schedule
    up_ms: float         # the UP of the drag itself
    up_chunk: int        # index of the chunk that holds that UP
    up_sleeps: int       # sleep lines up to and including that UP


def device_plan(coords, profile):
    """The device schedule of the drag: a DevicePlan. (Taps are NOT part of it: they are refused on the device schedule, see send_once.)"""
    chunks, previous, sleeps = [], 0, 0
    events = [(t, touch_profile.packet(kind, x, y), kind == 'u') for t, kind, x, y in touch_profile.timeline(coords, profile)]
    up_ms = events[-1][0]
    up_chunk = up_sleeps = None
    for t, data, is_up in events:
        line = b''
        if t > previous:
            line = f's{(t - previous) / 1000:.3f}\n'.encode()
            sleeps += 1
        if not chunks or previous - chunks[-1][0] >= CHUNK_MS:
            chunks.append([previous, b''])
        chunks[-1][1] += line + data
        previous = t
        if up_chunk is None and is_up:
            up_chunk, up_sleeps = len(chunks) - 1, sleeps
    return DevicePlan([(due, data) for due, data in chunks], previous, sleeps, up_ms, up_chunk, up_sleeps)


def device_chunks(coords, profile):
    """The device schedule as ([(due_ms, bytes)], end_ms, sleeps). A chunk holds about CHUNK_MS of the drag: the packets
    and, in front of each, the "s<seconds>" line for the wait before it. due_ms is when the phone starts to run the chunk
    (ms after DOWN). end_ms is the UP (ms after DOWN). sleeps is the number of sleep lines."""
    plan = device_plan(coords, profile)
    return plan.chunks, plan.end_ms, plan.sleeps


@dataclass
class Attempt:
    down: bool = False
    confirmed: bool = False
    stream_wait_timeout: bool = False
    samples: int = 0
    saw_change: bool = False
    stable_s: float = 0.0
    down_to_up_ms: float = None
    last_raw: bytes = b''
    observer: str = 'raw'
    schedule: str = 'host'   # who waits between the packets: host or device
    release_scheduled: bool = False   # the UP is part of the device schedule already written
    overhead_ms: float = None   # measured cost of one sleep on the phone (device schedule), None on the host schedule
    capture_s: float = None   # measured duration of the biggest capture of this transport (PNG before the drag, transfers)
    hard_deadline: float = None   # the observation window may grow up to here while the board moves (None: fixed window)
    window_end: float = None   # end of the observation window when the observer last looked (it can grow)

    up_at: float = None   # work order 88 (taps): when the drag's own UP was written (device schedule: planned); None without taps
    tap_down: bool = False   # a tap's DOWN was written and its UP not yet
    taps_done: int = 0   # taps whose UP was written (host) or scheduled (device)
    tap_contact: int = None   # the contact of the tap that is down (host schedule)
    pointer_checked: bool = False   # dumpsys input was read after the taps
    pointer_unknown: str = None   # why the pointer state could not be judged (said on stderr and in the final message)
    taps_dropped: int = 0   # taps that were not sent because they were late (never sent late)
    overrun_ms: float = None   # the real time from DOWN to UP when it was above the move time minus the guard: the game may have ended the move itself
    dialog: bool = False   # no portrait row after the taps: a skill dialog may be open
    launch: dict = None   # work order 89: what the portraits say after the move (taps.launch_result): launched, still_charged, charged_now; never a reason to retry
    stuck: list = None   # the touching pointers that dumpsys input still showed after the taps (exit code 4)
    end_reason: str = None   # work order 63: why the release counts as played although the board never settled (end_reason())

    def exit_code(self):
        if self.stuck:
            return 4
        if self.overrun_ms is not None and self.down:
            return 5
        if not self.down:
            return 1
        return 0 if self.confirmed else 3


def end_reason(before_raw, after_raw, reader=None):
    """Work order 63. Positive evidence from the LAST frame seen after a release that the move was played, although the
    board never settled because the screen went on (arena t6 and u4: the killing turn ended exit 3 although the release
    frames matched). Returns the reason text, or None (no evidence: the outcome stays uncertain).

    Evidence is only: the result screen (Complete, title 戰鬥結算), the loading screen 正在結算戰利品 (work order 68), the VICTORY banner, the counter banner of a new wave
    (`Battle n/m`), or a battle screen whose enemy line-up is not the one of the frame before the move and whose bars are
    all full (a new wave: `wave_changed=yes` of wave_change.judge_frames, the ONE wave signal of the tools; work order 126: before, enemy.changed, which read the lower bar
    of a two-bar enemy only). A dialog, a warning, a dimmed screen without text or a screen that cannot be read is
    no evidence. BEFORE_RAW is the gate frame (the full frame before the touch), AFTER_RAW the last frame after the release.
    Both are raw frames of the recorder. Reads only."""
    import screen
    import status
    import turn
    import wave_change
    after = raw_frame(after_raw)
    data = turn.scan(after, reader or screen.engine())
    state = status.screen_state(data)
    if state == 'result':
        return 'result screen after the release (%s)' % ('戰鬥結算' if data.get('result_title') else 'Complete')
    if data.get('settling') and state == 'other':   # work order 68 (C3): the dark loading screen after the last kill
        return 'loading screen 正在結算戰利品 after the release (the battle has ended)'
    if state == 'dialog' or state == '?':
        return None
    if data.get('victory'):   # the HP strip stays readable behind the banner
        return 'VICTORY banner after the release'
    if data.get('transition') and status.counter_of(data):
        return 'new wave banner after the release (Battle %d/%d)' % status.counter_of(data)
    if state == 'battle' and wave_change.judge_frames(raw_frame(before_raw), after).changed == 'yes':
        return 'a new enemy line-up after the release (new wave)'
    return None


# Work order 96 (item 5, issue #66): about half of the drags of 2026-12-17 ended exit 3 (ObservationExpired) although the move had landed: the 異空轉生 stage (one card, every rune carries all
# attribute effects) dissolves and refills the board for 15 to 25 s, so the board never held still for STABLE_SECONDS and no result screen or new wave followed (24 of 24 uncertain drags of
# yz-1217 and 1 of pot-1217 were that; the commander looked at the phone each time and the turn had been played: the HP and the board had moved). The cases: the observation saw the board
# CHANGE and go on changing (samples 11 to 20, changed=True, stable_s=0 in every audit line), the window ended during a capture (20 of 25), with no stable board (4) or by the screen check (1),
# and the last frame differs from the gate frame in 15 to 29 of the 30 cells. A touch that did not play leaves the board as it was; only a played move makes a dissolve. So a last frame that
# (a) is a battle screen (not a dialog, not a dimmed or unreadable screen), (b) differs from the frame before the move in at least DISSOLVE_MIN_CELLS cells (tolerant compare, the named animated
# cells left out) and (c) came from an observation that saw the change and no stable board over at least DISSOLVE_MIN_SAMPLES samples is positive evidence that the move was played: exit 0
# with the reason, the same way as the evidence of work order 63. Nothing else changes: a board that changed in a few cells, a screen that cannot be read, a dialog and a window with
# fewer samples stay exit 3 (the true unknown), and no path of the tool ever resends a move.
DISSOLVE_MIN_CELLS = 12
DISSOLVE_MIN_SAMPLES = 6


def dissolve_reason(before_raw, after_raw, attempt, animated=(), reader=None):
    """The reason text when the last frame after the release shows a dissolve in progress (see above), else None. BEFORE_RAW is the gate frame, AFTER_RAW the last frame after the release.
    Reads only."""
    if not (attempt.saw_change and attempt.samples >= DISSOLVE_MIN_SAMPLES and attempt.stable_s < STABLE_SECONDS):
        return None
    import screen
    import status
    import turn
    before, after = raw_frame(before_raw), raw_frame(after_raw)
    import marks
    if marks.find_overlays(before):   # review 96 round 1 (L): an overlay (frost, burn, grid) changes cells without a move
        return None
    try:
        changed = changed_cells(board(before), board(after), animated)
    except GuardRefusal:   # a uniform board (a black screen) cannot be compared: no evidence
        return None
    if len(changed) < DISSOLVE_MIN_CELLS:
        return None
    if status.screen_state(turn.scan(after, reader or screen.engine())) != 'battle':
        return None
    return (f'the board differs from the frame before the move in {len(changed)} of 30 cells and was still changing when the window ended '
            f'({attempt.samples} samples, no stable board): a dissolve and refill in progress')


def png_board_digest(native):
    import cv2
    rgba = cv2.cvtColor(board(native, archive=True), cv2.COLOR_BGR2RGBA)
    return sha256(rgba).hexdigest().encode('ascii')


def capture_grace(attempt):
    """Seconds a capture may take after it started inside the window. Work order 58: over Wi-Fi a PNG transfer takes 4 to
    6 s (arena-1209: capture age 1.8 s against 0.45 s over USB), and the one that shows the final board can only start
    when the board has stopped, which can be late in the window. Without a measured capture there is no grace."""
    return CAPTURE_GRACE * attempt.capture_s + CAPTURE_GRACE_PLUS if attempt.capture_s else 0.0


def observe_png(adb, gate_board, png_before, animated, attempt, deadline, native_before, hard_deadline=None):
    """Transfer PNGs while fresh native probes measure board stability.

    A PNG transfer is slow on Wi-Fi. When the native board changes again while a transfer is still running,
    a second transfer starts at once (at most two run) and the result for the older board is dropped
    without resetting the stability of the newer board.

    A transfer that started inside the window may finish after it (capture_grace): the window then stays open for that
    transfer and for the native probes that measure the stability of its board, but never beyond the hard limit and
    never for a transfer that starts after the window. A transfer that does not finish in time is an expired window.
    """
    import cv2
    previous = verified = rejected = None
    since = 0.0
    seen = {}        # native digest -> time it was first seen
    transfers = []   # [future, digest of the board when the transfer started, time it started, last time it may end]
    cap = hard_deadline if hard_deadline is not None else float('inf')

    def stop_at():   # end of the window, or of the last transfer of the current board that started inside it
        return max([deadline] + [t[3] for t in transfers if t[1] == previous])   # a stale board cannot be confirmed

    with ThreadPoolExecutor(max_workers=2) as worker:
        while time.monotonic() < stop_at():
            stop = stop_at()
            attempt.window_end = max(attempt.window_end or 0, stop)
            capture_ready(adb, stop)
            started = time.monotonic()
            digest = native_board_digest(adb, stop)
            received = time.monotonic()
            if received >= stop:
                break
            attempt.samples += 1
            seen.setdefault(digest, received)
            if digest != previous:
                if previous is not None and hard_deadline is not None and attempt.saw_change and digest != native_before:
                    deadline = min(hard_deadline, max(deadline, received + ACTIVITY_SECONDS))  # still animating
                    attempt.window_end = max(attempt.window_end or 0, stop_at())
                previous, since, verified = digest, received, None
            # Lower bound between two native captures, not the duration of the download.
            attempt.stable_s = max(0.0, started - since) if digest != native_before else 0.0
            for transfer in [t for t in transfers if t[0].done()]:
                transfers.remove(transfer)
                try:
                    native = transfer[0].result()
                except (ValueError, OSError, sp.SubprocessError):
                    if transfer[1] != digest:
                        continue  # An obsolete transfer failed. The newer board has its own transfer.
                    raise
                took = time.monotonic() - transfer[2]
                if attempt.capture_s is None or took > attempt.capture_s:
                    attempt.capture_s = took  # measured in this observation: the next transfer gets its grace
                attempt.samples += 1
                fast = fast_png(native)
                png_digest = png_board_digest(native)
                if png_digest != digest and seen.get(png_digest, received) < since:
                    continue  # The board it saw was replaced before the current one appeared: obsolete.
                attempt.last_raw = cv2.cvtColor(fast, cv2.COLOR_BGR2RGB).tobytes()
                if png_digest != digest:
                    # The PNG saw another board. Its capture time within the transfer is unknown.
                    previous = verified = None
                    attempt.stable_s = 0.0
                elif digest != native_before:
                    current = board(fast)
                    changed = set(changed_cells(gate_board, current, animated))
                    if changed.intersection(changed_cells(png_before, current, animated)):
                        verified = digest
                        attempt.saw_change = True
                    else:
                        rejected = digest
            if time.monotonic() >= stop:   # stop was taken before a finished transfer left the list
                break
            if digest == verified and attempt.stable_s >= STABLE_SECONDS:
                attempt.confirmed = True
                return
            if (previous is not None and digest not in (native_before, rejected, verified)
                    and time.monotonic() < deadline  # a transfer may start only inside the window
                    and len(transfers) < 2 and all(t[1] != digest for t in transfers)):
                capture_ready(adb, deadline)
                begin = time.monotonic()
                limit = min(cap, max(deadline, begin + capture_grace(attempt)))
                transfers.append([worker.submit(capture_png, adb, limit), digest, begin, limit])
                attempt.window_end = max(attempt.window_end or 0, stop_at())
            time.sleep(min(0.20, max(0, stop_at() - time.monotonic())))
    raise ObservationExpired('No stable changed board within the observation window.')


def observe_board(adb, gate_board, animated, attempt, deadline, post_sample=None, *, png_before=None, native_before=None):
    """Wait for a changed, stable board. A subprocess cut short by the end of the window is an expired window,
    not a failure of the capture (24 of 33 uncertain drags in arena-t1 ended as TimeoutExpired of a few ms)."""
    attempt.window_end = deadline
    try:
        return _observe_board(adb, gate_board, animated, attempt, deadline, post_sample, png_before=png_before,
                              native_before=native_before, hard_deadline=attempt.hard_deadline)
    except sp.TimeoutExpired as error:
        if time.monotonic() >= attempt.window_end - 0.5:
            raise ObservationExpired('The observation window ended during a capture.') from error
        raise


def _observe_board(adb, gate_board, animated, attempt, deadline, post_sample, *, png_before, native_before, hard_deadline):
    import numpy as np
    if png_before is not None and post_sample is None:
        return observe_png(adb, gate_board, png_before, animated, attempt, deadline, native_before, hard_deadline)
    compact = png_before is not None
    candidate = candidate_digest = None
    since = None
    last_board = None
    while time.monotonic() < deadline:
        capture_ready(adb, deadline)
        started = time.monotonic()
        raw = recorder_sample(adb, deadline, attempt.last_raw) if compact else capture_raw(adb, deadline)
        current = board(raw_frame(raw))
        if time.monotonic() >= deadline:
            break  # A late frame cannot supply observation evidence.
        if post_sample is not None:
            post_sample(raw)  # Retain the full frame for inspection, not just its board crop.
        attempt.samples += 1
        attempt.last_raw = raw
        changed = set(changed_cells(gate_board, current, animated))
        digest = None
        if compact:
            # The recorder supplies the scene. A separate native probe can only veto confirmation.
            capture_ready(adb, deadline)
            digest = native_board_digest(adb, deadline)
            changed.intersection_update(changed_cells(png_before, current, animated))
            if digest == native_before:
                changed.clear()
        attempt.saw_change |= bool(changed)
        # Only a board that already differs from the gate counts, and only a real change between two frames (tolerant
        # compare): shimmer or noise on an unchanged board must not hold the window open.
        if (last_board is not None and hard_deadline is not None and changed
                and changed_cells(last_board, current, animated)):
            deadline = min(hard_deadline, max(deadline, time.monotonic() + ACTIVITY_SECONDS))  # still animating
            attempt.window_end = deadline
        last_board = current
        attempt.stable_s = 0.0
        if not changed:
            candidate = None  # A transient change followed by the original board is not confirmation.
        elif candidate is None or digest != candidate_digest or not np.array_equal(candidate, current):
            candidate, candidate_digest = current, digest
            since = time.monotonic()  # End of the first capture, not the start of its transfer.
        else:
            attempt.stable_s = started - since  # Lower bound on the separation of two fresh frames.
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if attempt.stable_s >= STABLE_SECONDS:
            attempt.confirmed = True
            return
        time.sleep(min(0.20, remaining))
    raise ObservationExpired('No stable changed board within the observation window.')


def emit(stream, message):
    """Report a status without changing the touch outcome, including at interpreter shutdown."""
    if stream is None:
        return 'stream unavailable'
    try:
        print(message, file=stream, flush=True)
    except (OSError, ValueError) as error:
        # CPython retries buffered output at shutdown and can replace the exit code with 120.
        if stream is sys.__stdout__ or stream is sys.__stderr__:
            try:
                fd = stream.fileno()
                with open(os.devnull, 'wb') as sink:
                    os.dup2(sink.fileno(), fd)
            except (OSError, ValueError):
                pass
        return str(error) or type(error).__name__
    return None


def audit_warning(log, message):
    message = f'Audit error: {message}'
    emit(sys.stderr, message)
    try:
        log(message)
    except (OSError, ValueError) as error:
        emit(sys.stderr, f'Cannot record audit error in actions.log: {error}')


def record(log, message):
    try:
        log(message)
    except (OSError, ValueError) as error:
        audit_warning(log, f'actions.log: {error} | {message}')


class StuckPointer(RuntimeError):
    """`dumpsys input` lists a touching pointer after the taps: Android may block ALL input (the emulator needed a reboot). Exit code 4."""


class TapDialog(RuntimeError):
    """After the taps the screen shows no portrait row: a skill dialog may be open (a tap came late or early) or the wave ended. Exit code 3."""


REBOOT = 'REBOOT the phone or the emulator (on the emulator only a reboot cleared the pointer; a restart of the game did not)'


def read_touching_pointers(adb, deadline=None):
    """The pointer state of `adb shell dumpsys input`: (state, pointers) with state 'ok' (no touching pointer), 'stuck' (pointers listed) or 'unknown'."""
    out = sp.check_output(adb + ['shell', 'dumpsys', 'input'], timeout=timeout_for(15, deadline), stderr=sp.STDOUT)
    return tap_tools.pointer_state(out.decode('utf-8', 'replace'))


def check_pointers(adb, attempt, limit, log, gate):
    """After the stream is closed: no pointer may be touching. A stuck pointer sets attempt.stuck and raises StuckPointer. A state that cannot be
    judged is said on stderr and in the final message (never silent)."""
    attempt.pointer_checked = True
    try:
        state, pointers = read_touching_pointers(adb, limit)
    except (OSError, ValueError, sp.SubprocessError) as error:
        state, pointers = 'unknown', None
        why = f'dumpsys input could not be read ({type(error).__name__}: {error})'
    else:
        why = 'dumpsys input does not positively show an empty touch state (no `TouchStates: <no displays touched>` line, no `touchingPointers=[]`) and shows no pointer'
    if state == 'stuck':
        attempt.stuck = pointers
        record(log, f'{gate.name} | STUCK POINTER: dumpsys input lists touching pointers {pointers} after the taps')
        raise StuckPointer(f'STUCK POINTER: dumpsys input lists touching pointers {pointers} after the taps. Android may block ALL input now. STOP: send nothing more, '
                           f'{REBOOT}, and report this.')
    if state == 'unknown':
        attempt.pointer_unknown = why
        record(log, f'{gate.name} | pointer check: {why}; the pointer state is UNKNOWN: look at the phone before any further input')
        emit(sys.stderr, f'POINTER STATE UNKNOWN after the taps: {why}. Do ONE plain read-only tap test before any further input: touch the enemy picture (no button) with a finger; '
                          'with Show Touches on a dot follows the finger and the game reacts. If not, REBOOT.')
    else:
        record(log, f'{gate.name} | pointer check: no touching pointer after the taps')
    return state


def send_once(adb, path, reference, gate, attempt, animated=(), log=print, frame_veto=None, post_sample=None,
              *, session=None, profile=None, expires=None, taps=None, ignore=(), start_portrait=None):
    limit = expires if expires is not None else time.monotonic() + ATTEMPT_SECONDS
    profile = profile or touch_profile.choose(adb[-1])
    why = profile.why or 'given by the caller'   # (not inside the f-string below: nested quotes need Python 3.12)
    schedule_mode(adb)   # an invalid TOS_DRAG_SCHEDULE refuses before any device access
    all_points = checked_points(path, animated, profile, lead=portrait_lead(start_portrait) if start_portrait else ())   # work order 93: the finger comes from the portrait
    coords = iter(all_points)
    x, y = next(coords)
    down = f"d 0 {x} {y} 100\nc\n".encode()
    raw = age = proc = None
    observation = {}
    attempt.observer = post_observer(adb)
    if attempt.observer == 'png' and post_sample is not None:
        attempt.observer = 'recorder-callback'  # Its scene and tile references are recorder pixels.
    adb_seam.mark('drag-begin')   # fake phone only (work order 69): the next capture is the gate capture
    try:
        device_ready(adb, limit)
        overhead = ensure_schedule(adb, profile, limit)   # before the stream: its command depends on the result
        attempt.schedule = schedule_mode(adb)
        attempt.overhead_ms = overhead
        if taps is not None and not isinstance(taps, tap_tools.TapSpec):
            raise GuardRefusal('Taps must be a taps.TapSpec. No touch.')
        if taps is not None and (touch_profile.is_wifi(adb[-1]) or attempt.schedule == 'device'):
            # H1 of the review: on the device schedule a tap's DOWN and UP are in different host writes and no layer releases the tap contact after a fault
            raise GuardRefusal('Taps are refused over Wi-Fi and on the device schedule (TOS_DRAG_SCHEDULE=device): a fault could leave a tap contact down. '
                               'Use USB and the host schedule. No touch.')
        if taps is not None:
            tap_tools.validate_points(taps.points)   # portrait boxes only, 1 to 6 taps (again here: a caller can build a TapSpec by hand)
            tap_tools.validate_timing(taps)
            try:   # THE HARD RULE: never more than one contact down at the same time (the whole stream: the drag, then the taps)
                tap_tools.check_single_contact(b''.join(touch_profile.packet(kind, x, y) for _, kind, x, y in touch_profile.timeline(all_points, profile))
                                               + b''.join(d for _, d, _, _ in tap_tools.packets(taps)))
            except tap_tools.TapError as error:
                raise GuardRefusal(str(error)) from error
        if attempt.schedule == 'device':
            dplan = device_plan(all_points, profile)
            device_plan_ = (dplan.chunks, dplan.end_ms, dplan.sleeps)
            slack = (DEVICE_SLACK_S if overhead is None else overhead / 1000)
            planned = dplan.up_ms / 1000 + dplan.up_sleeps * slack
            if planned > MAX_DEVICE_DRAG_S:
                raise GuardRefusal(f'Device schedule would run {planned:.2f} s ({dplan.up_sleeps} sleeps), longer than the '
                                   f'{MAX_DEVICE_DRAG_S:.0f} s move time. Use a shorter route. No touch.')
        if time.monotonic() + HEADER_TIMEOUT >= limit:
            raise GuardRefusal('Insufficient time for the touch stream. No touch.')
        with (session.borrow(adb, attempt) if session else maatouch_stream(adb, attempt)) as proc:
            if attempt.observer in ('png', 'recorder-callback'):
                capture_ready(adb, limit)
                asked = time.monotonic()
                png = capture_png(adb, min(limit, time.monotonic() + OBSERVE_SECONDS))
                attempt.capture_s = time.monotonic() - asked   # what a capture costs over this transport
                observation['png_before'] = board(fast_png(png))
                capture_ready(adb, limit)
                observation['native_before'] = native_board_digest(adb, min(limit, time.monotonic() + OBSERVE_SECONDS))
            check_status = session.check if session else proc.check_status
            # Work order 80: a gate capture that took too long (sat-1212: one capture of 4.4 s among 0.5 to 1.5 s, a USB or machine hiccup) is not a reason to give up the
            # move: nothing was touched, so a FRESH gate capture is taken and judged by every check again (board equal to the reference, the caller's veto, status, age).
            # The veto is not weakened: an old capture is never used, and the third too old capture still refuses.
            for tries in range(1, CAPTURE_TRIES + 1):
                capture_ready(adb, limit)
                started = time.monotonic()
                try:
                    raw = capture_raw(adb, limit)
                    captured_at = time.monotonic()
                    frame = raw_frame(raw)
                    no_selection_prompt(frame)   # work order 126: before the comparison, so that the refusal names the prompt (a hand that moved made the comparison refuse first)
                    before = board(frame)
                    # Work order 93: IGNORE = cells that a recognised overlay animates; only the pre-touch comparison leaves them out (the route never enters one of them).
                    bad, detail = compare_boards(reference, before, (*animated, *ignore))
                    if observation and not bad:
                        bad, detail = compare_boards(observation['png_before'], before, (*animated, *ignore))
                    if frame_veto is not None and not bad:
                        frame_veto(frame)  # An extra refusal only, inside the existing capture-age limit.
                finally:
                    # Include transfer, decode, and comparison. Defer all disk I/O until after release.
                    age = time.monotonic() - started
                if bad:
                    raise GuardRefusal(f'Board comparison refused {bad}. {detail}. No touch.')
                if taps is not None:
                    try:
                        tap_tools.portrait_check(frame, taps.points)   # a portrait must be under every tap point (a dialog or a dark screen is not)
                    except tap_tools.TapError as error:
                        raise GuardRefusal(str(error)) from error
                checked_at = time.monotonic()
                check_status()
                down_at = time.monotonic()
                age = down_at - started  # Include the stream status check before the first packet.
                if age <= MAX_CAPTURE_AGE:
                    break
                phases = f'capture and transfer {captured_at - started:.2f} s, decode, compare and veto {checked_at - captured_at:.2f} s, status {down_at - checked_at:.2f} s'
                if tries == CAPTURE_TRIES or time.monotonic() + HEADER_TIMEOUT >= limit:
                    raise GuardRefusal(f'Capture age {age:.6f} s exceeds {MAX_CAPTURE_AGE:.1f} s. No touch.' + (f' ({tries} gate captures, every one too old; last: {phases})' if tries > 1 else f' ({phases})'))
                record(log, f'{gate.name} | gate capture {tries} was {age:.3f} s old (limit {MAX_CAPTURE_AGE:.1f} s; {phases}): nothing was touched, a fresh gate capture follows')
            if down_at >= limit:
                raise GuardRefusal('Live attempt expired. No touch.')
            packet_limit = min(limit, down_at + MAX_PACKET_GAP)
            attempt.down = True  # A partial write can reach the phone.
            try:
                if attempt.schedule == 'device':
                    chunks, end_ms, sleeps = device_plan_
                    for index, (due_ms, data) in enumerate(chunks):
                        wait = down_at + due_ms / 1000 - LEAD_S - time.monotonic()
                        if wait > 0:
                            time.sleep(wait)
                        if due_ms:
                            check_status()  # Never send another chunk after a protocol warning.
                        now = time.monotonic()
                        if due_ms and now >= packet_limit:
                            raise TimeoutError('Movement deadline expired. No further MOVE.')
                        packet_limit = min(limit, now + MAX_PACKET_GAP)
                        if index == dplan.up_chunk:
                            # The UP is in the last chunk, on the phone's clock. From here it may be sent
                            # (also by a write that fails half way): never write a second one. The phone's loop releases
                            # a contact that is still down when its input ends (M3).
                            attempt.release_scheduled = True
                        write_packet(proc.stdin, data)
                    time.sleep(max(0.0, down_at + end_ms / 1000 + sleeps * slack - time.monotonic()))
                else:
                    write_packet(proc.stdin, down)
                    for x, y in coords:
                        time.sleep(profile.pause_ms / 1000)
                        check_status()  # Never send another MOVE after a protocol warning.
                        now = time.monotonic()
                        if now >= packet_limit:
                            raise TimeoutError('Movement deadline expired. No further MOVE.')
                        packet_limit = min(limit, now + MAX_PACKET_GAP)
                        write_packet(proc.stdin, f"m 0 {x} {y} 100\nc\n".encode())
                    if profile.end_rest_ms:
                        time.sleep(profile.end_rest_ms / 1000)  # Rest on the last cell, then UP.
                    if taps is not None:
                        # The drag's UP, then the taps in the same stream; the host times them as it times the move (host schedule).
                        write_packet(proc.stdin, b'u 0\nc\n')
                        attempt.release_scheduled = True
                        attempt.up_at = time.monotonic()
                        real_ms = (attempt.up_at - down_at) * 1000
                        if real_ms > route_limit.DEFAULT_MOVE_TIME_MS - tap_tools.MOVE_TIME_GUARD_MS:
                            # M1 of review round 3: the drag took (almost) the whole move time, so the game may have ended the move itself at a cell that is not in the plan:
                            # the release board is not the planned one, the group count of the plan means nothing, and the taps would come after the real release.
                            attempt.overrun_ms = round(real_ms, 1)
                            attempt.taps_dropped = len(taps.points)
                            record(log, f'{gate.name} | TAPS DROPPED: the drag took {real_ms:.0f} ms from DOWN to UP, more than the move time {route_limit.DEFAULT_MOVE_TIME_MS} ms '
                                        f'minus {tap_tools.MOVE_TIME_GUARD_MS} ms: the game may have ended the move itself; no tap was sent')
                            emit(sys.stderr, f'MOVE TOO LONG: the drag took {real_ms:.0f} ms; the game may have ended the move early. TAPS DROPPED (none sent). '
                                             'Look at the phone and compare the board with BOARD_AFTER_ROW; plan again with fewer steps.')
                        sent = 0
                        for t_ms, data, kind, contact in (() if attempt.overrun_ms is not None else tap_tools.packets(taps)):
                            due = attempt.up_at + t_ms / 1000   # absolute: sleeps do not add up
                            wait = due - time.monotonic()
                            if wait > 0:
                                time.sleep(wait)
                            check_status()   # Never send another tap after a protocol warning.
                            if kind == 'd':
                                if time.monotonic() - due > tap_tools.LATE_S:
                                    # M3 of the review: a tap that is late is DROPPED, never sent (after the window it opens the skill dialog). The later taps go too.
                                    attempt.taps_dropped = len(taps.points) - sent
                                    record(log, f'{gate.name} | TAPS DROPPED: tap {sent + 1} was {time.monotonic() - due:.3f} s late (limit {tap_tools.LATE_S} s); {attempt.taps_dropped} tap(s) not sent')
                                    emit(sys.stderr, f'TAPS DROPPED: {attempt.taps_dropped} of {len(taps.points)} launch tap(s) were not sent because they were late. Look at the phone.')
                                    break
                                attempt.tap_down, attempt.tap_contact = True, contact   # before the write: a write that fails half way can still have put a finger down
                            write_packet(proc.stdin, data)
                            if kind == 'u':
                                attempt.tap_down = False
                                attempt.taps_done += 1
                                sent += 1
            finally:
                if not attempt.release_scheduled:
                    write_packet(proc.stdin, b'u 0\nc\n')  # One nonblocking release attempt even after a fault.
                elif attempt.tap_down:
                    write_packet(proc.stdin, tap_tools.release_packet(attempt.tap_contact))  # the finger of a tap is still down
                released_at = time.monotonic()
                deadline = min(limit, released_at + OBSERVE_SECONDS)
                attempt.hard_deadline = min(limit, released_at + OBSERVE_MAX_SECONDS)
                attempt.down_to_up_ms = round(((attempt.up_at or released_at) - down_at) * 1000, 3)
                time.sleep(tap_tools.CLOSE_WAIT_S if taps is not None else 0.3)  # Let the receiver process the release (and the last tap) before EOF. Not confirmation.
            if (attempt.up_at or released_at) >= packet_limit and attempt.schedule != 'device':  # Includes the last move and UP.
                raise TimeoutError('Release missed the movement deadline. Do not resend.')
        if taps is not None:
            check_pointers(adb, attempt, limit, log, gate)   # a stuck pointer stops everything: exit 4, no observation, no next input
            now_ = time.monotonic()   # the read of dumpsys must not eat the observation window
            deadline = min(limit, now_ + OBSERVE_SECONDS)
            attempt.hard_deadline = min(limit, now_ + OBSERVE_MAX_SECONDS)
        if session: session.check()
        observe_board(adb, before, animated, attempt, deadline, post_sample, **observation)
        if session:
            try:
                session.check()
            except (GuardRefusal, OSError, KeyboardInterrupt):
                attempt.confirmed = False
                raise
        if taps is not None and attempt.confirmed:
            # M5 of the review: the board observation cannot see a skill dialog (it covers board rows 0 to 2 and the board stays stable). The portrait row can:
            try:
                after = raw_frame(capture_raw(adb, limit))
                tap_tools.portrait_check(after, taps.points)
                attempt.launch = tap_tools.launch_result(taps.slots, after)   # work order 89: the picture says which portraits still glow
            except (tap_tools.TapError, OSError, ValueError, sp.SubprocessError) as error:
                attempt.confirmed, attempt.dialog = False, True
                record(log, f'{gate.name} | after the taps no portrait row is visible ({error}): a skill dialog may be open')
                raise TapDialog('After the taps the screen shows no portrait row: a skill dialog may be open (a tap came late or early) or the wave ended. LOOK AT THE PHONE: '
                                'press 取消 if a dialog is open; never tap again; never resend.') from error
    finally:
        adb_seam.mark('drag-end')   # fake phone only: the drag and its observation are over
        if taps is not None and attempt.down and not attempt.pointer_checked:
            try:   # a fault during the taps: still look for a stuck pointer
                check_pointers(adb, attempt, limit, log, gate)
            except StuckPointer:
                pass   # attempt.stuck is set: exit code 4
        if attempt.stream_wait_timeout:
            record(log, f'{gate.name} | stream_wait_timeout=True | First wait exceeded 3 seconds.')
        if age is not None:
            up_note = ''
            if attempt.schedule == 'host' and CHECKED.get(tuple(adb), ('',))[0] == 'host':
                up_note = f' (fallback to the host schedule: {CHECKED[tuple(adb)][1]})'   # review 58 L1: say why, once the self-test decided
            if attempt.schedule == 'device':   # the UP time is the host's estimate (plan + measured sleep cost), not an event
                up_note = f' (up_confirmed=False, overhead_ms={attempt.overhead_ms}, queued_on_phone_up_to_s={LEAD_S + CHUNK_MS / 1000})'
            record(log, f'{gate.name} | capture_age_s={age:.6f} | down_attempted={attempt.down} '
                        f'| profile={profile.name} | profile_why={why} | schedule={attempt.schedule}{up_note} | stream_exit={proc.returncode} | observer={attempt.observer} | samples={attempt.samples} '
                        f'changed={attempt.saw_change} stable_s={attempt.stable_s:.6f} | down_to_up_ms={attempt.down_to_up_ms}'
                        + ('' if taps is None else f' | taps={attempt.taps_done}/{len(taps.points)} slots={list(taps.slots)} points={[list(p) for p in taps.points]} '
                           f'delay_ms={taps.delay_ms} gap_ms={taps.gap_ms} hold_ms={taps.hold_ms} min_groups={taps.min_groups} one_contact_at_a_time pointer_checked={attempt.pointer_checked} pointer_unknown={attempt.pointer_unknown} stuck={attempt.stuck} taps_dropped={attempt.taps_dropped} dialog={attempt.dialog} (after the UP, same stream)')
                        + tap_tools.launch_text(attempt.launch))
        for dest, data in ((gate, raw), (gate.with_suffix('.post.raw'), attempt.last_raw)):
            if data:
                try:
                    with dest.open('xb') as out:
                        if out.write(data) != len(data):
                            raise OSError('Incomplete frame archive')
                except (OSError, ValueError) as error:
                    audit_warning(log, f'{dest.name}: {error}')


def main(args):
    if args[:1] in (['--help'], ['-h']):
        print(USAGE + '\n' + helptext.text('drag'))
        return 0
    if args[:1] == ['--capture-ref']:
        if len(args) != 2:
            raise ValueError('Usage: drag.py --capture-ref OUT.raw|OUT.png')
        capture_reference(adb_command(), Path(args[1]))
        return 0
    args, animated = take_animated_option(args)
    args, shocked = take_shocked_option(args)
    args, series_paths = take_shocked_series_option(args)
    if series_paths and not shocked:
        raise ValueError('--shocked-series proves the cells of --shocked: name them. No touch.')
    args, overlay = take_overlay_option(args)
    args, start_portrait = take_start_portrait_option(args)
    args, allow_marks = take_allow_option(args)
    if allow_marks and args[:1] and args[0].startswith('--'):
        raise ValueError('--allow-kind belongs to the live drag only (RUN FAST_REF PLAN); a dry mode would ignore it. No touch.')
    if allow_marks and (overlay or start_portrait or set(allow_marks) & set(animated + shocked)):
        raise ValueError('--allow-kind does not go with --overlay or --start-portrait, and a cell of --allow-cells is not --animated or --shocked (no such board was recorded). No touch.')
    if (overlay or start_portrait or series_paths) and args[:1] in (['--tap-test'], ['--gate-test'], ['--route-timing'], ['--plan-test'], ['--pacer-test'], ['--capture-ref']):
        raise ValueError('--overlay, --start-portrait and --shocked-series belong to the live drag only (RUN FAST_REF PLAN); this dry mode would ignore them. No touch.')   # review 93 round 1 (L)
    if animated and shocked:
        raise ValueError('Use --animated (unknown animation) or --shocked (the picture proves it), not both: up to 18 cells would be out of the board comparison.')
    if set(animated) & set(shocked):
        raise ValueError('A cell is either --animated or --shocked.')
    animated = animated + shocked   # the route avoids them and the board comparison leaves them out; --shocked is also proven by the picture
    if args[:1] == ['--tap-test']:
        rest, spec = tap_tools.take_options(args[1:])
        if spec is None or len(rest) != 1:
            raise ValueError('Usage: drag.py --tap-test PLAN --launch-slots 1,2,6 | --after-release-taps "x,y ..." [--tap-delay-ms N] [--tap-gap-ms N] [--tap-hold-ms N] [--launch-min-groups N]')
        text = Path(rest[0]).read_text(encoding='utf-8-sig')
        route_cells = route(text)
        chosen = touch_profile.choose(adb_seam.serial_in_use(os.environ.get('TOS_SERIAL')))
        coords = checked_points(route_cells, animated, chosen)
        up_ms = (len(coords) - 1) * chosen.pause_ms + chosen.end_rest_ms
        info = tap_tools.describe(spec, text, up_ms)
        try:
            info['route_schedule_ms'] = touch_route_fits_move_time(['dry'], route_cells, chosen)
        except GuardRefusal as refusal:
            info['verdict'] = f'refused: {refusal}'
        info.update(profile=chosen.name, drag_up_ms_after_down=up_ms, taps_total_ms_after_down=round(up_ms + tap_tools.end_ms(spec), 1),
                    portraits_checked_on_the_gate_frame='at the live drag only (portrait_check)')
        print(tap_tools.dumps(info))
        return 0 if info['verdict'] == 'allowed' else 1
    taps = None
    if args[:1] not in (['--gate-test'], ['--route-timing'], ['--pacer-test'], ['--plan-test'], ['--capture-ref']):
        args, taps = tap_tools.take_options(args)
    if args[:1] == ["--gate-test"]:
        if len(args) != 3:
            raise ValueError('Usage: drag.py --gate-test REFERENCE LIVE_FRAME [--animated "c,r ..."]')
        reference, live = (read_board(Path(p), archive=True) for p in args[1:])
        bad, detail = compare_boards(reference, live, animated)
        print(f'reject {bad}: {detail}' if bad else 'accept')
        return int(bool(bad))

    if args[:1] == ['--route-timing']:
        if len(args) != 2 and not (len(args) == 4 and args[2] == '--observed-board'):
            raise ValueError('Usage: drag.py --route-timing PLAN [--observed-board ROWS.txt]')
        text = Path(args[1]).read_text(encoding='utf-8-sig'); path = route(text)
        predicted = release_rows(text, path); match = None
        if len(args) == 4:
            rows = Path(args[3]).read_text(encoding='utf-8-sig').splitlines()
            if predicted is None or len(rows) != 5 or any(not re.fullmatch('[wfgldh]{6}', row) for row in rows):
                raise ValueError('Comparison requires all 30 ordinary colors in the plan and observed release board.')
            match = predicted == rows
        chosen = touch_profile.choose(adb_seam.serial_in_use(os.environ.get('TOS_SERIAL')))
        for p in dict.fromkeys((*touch_profile.PROFILES, chosen)):
            moves = len(checked_points(path, animated, p)) - 1
            print(json.dumps(dict(profile=p.name, cell_moves=len(path)-1, move_packets=moves,
                                  total_packets=moves+2, scheduled_ms=moves*p.pause_ms + p.end_rest_ms,
                                  selected=p == chosen, why=chosen.why if p == chosen else None,
                                  schedule=schedule_mode(adb_seam.command(os.environ['TOS_SERIAL']))
                                  if os.environ.get('TOS_SERIAL') else None,
                                  predicted_release_rows=predicted, observed_match=match)))
        return 2 if match is False else 0
    if args[:1] == ['--pacer-test']:
        pause = int(args[1]) if len(args) > 1 else 12
        count = int(args[2]) if len(args) > 2 else 60
        if len(args) > 3 or not (5 <= pause <= 30 and 10 <= count <= 200):
            raise ValueError('Usage: drag.py --pacer-test [PAUSE_MS 5..30 [COUNT 10..200]]')
        print(json.dumps(pacer_test(adb_command() + ['shell', PACER_LOOP + ' | ' + PACER_SINK], pause, count)))
        return 0
    if args[:1] == ["--plan-test"]:
        if len(args) != 2:
            raise ValueError('Usage: drag.py --plan-test PLAN [--animated "c,r ..."]')
        text = Path(args[1]).read_text(encoding='utf-8-sig')
        path = route(text)
        problem = plan_replay.leads(text, path)   # issue #163
        if problem:
            raise ValueError(f'{problem}. No touch.')
        checked_points(path, animated)
        print("accept")
        return 0

    adb = adb_command()
    if len(args) != 3:
        raise ValueError('Usage: drag.py RUN_DIR FAST_REF PLAN [--animated "c,r ..."]')
    run, ref, plan = map(Path, args)
    path = route(plan.read_text(encoding="utf-8-sig"))
    reference = read_board(ref)
    if not reference.any():
        raise ValueError("Black reference board. No touch.")
    if series_paths:
        check_series_fresh(run, ref, series_paths)

    import wave_change   # issue #83: this move can end the wave too. A run folder with a wave state gets the mark that spin.sh sets for its own moves
    state = wave_change.load_state(run)
    if state is not None:
        wave_change.mark_touch(run)
    code = execute_plan(adb, run, ref, plan, path, reference, animated, taps=taps, shocked=shocked, overlay=overlay, start_portrait=start_portrait, shocked_series=load_series(series_paths) if series_paths else (), allow_marks=allow_marks)
    if state is not None and code == 1:   # refused before the touch: nothing was played
        wave_change.undo_touch(run, state)
    elif state is not None:
        emit(sys.stderr if code else sys.stdout, f'WAVE_STATE this move is open in the run folder: in the arena spin.sh refuses the next move until `status.py --capture --run {run} --ref {ref}` judged the screen after it.')
    return code


def touch_route_fits_move_time(adb, path, profile=None):
    """A touch route (a plan with TOUCH_ lines) or a plan with taps must fit the move time on the EXACT schedule of the touch profile (route_limit.check_schedule,
    the base move time of 5 s: no bonus is known). Otherwise GuardRefusal before any touch: the game would end the move at an unplanned cell, so the release board is not the
    planned one and every demand of the plan is open, and the taps would come after the window."""
    profile = profile or touch_profile.choose(adb[-1])
    try:
        return tap_tools.touch_schedule(path, profile)[0]   # planned ms + 0.85 ms per packet (phone data) + the fixed margin (review round 3, M1)
    except ValueError as error:
        raise GuardRefusal(f'{error}. A touch route or a plan with taps must fit the move time ({route_limit.DEFAULT_MOVE_TIME_MS} ms, no bonus assumed) with the exact '
                           'schedule of the touch profile: plan again with a smaller --touch-steps. No touch.') from error


def execute_plan(adb, run, ref, plan, path, reference, animated=(), *, frame_veto=None, expires=None, taps=None, shocked=(), overlay=None, start_portrait=None, shocked_series=(), allow_marks=()):
    def log(message):
        with (run / 'actions.log').open('a', encoding='utf-8') as out:
            print(datetime.now().astimezone().isoformat(), '|', message, file=out)

    gate = run / f"drag-gate-{time.time_ns()}.raw"
    listed = ' '.join(f'{x},{y}' for x, y in animated) or 'none'
    record(log, f"{gate.name} | {ref.name} | {plan.name} | animated={listed} | guard one drag from {path[0]}, {len(path)-1} moves")
    excepted = '+'.join(f'{x},{y}' for x, y in sorted(allow_marks, key=lambda c: (c[1], c[0])))
    if excepted:   # work order 116 round 2: every use is logged, also one that the gate then refuses (the exit line follows)
        record(log, f'{gate.name} | exception move | purify_mark | {excepted}')
    attempt = Attempt()
    detail = ''
    try:
        # Work order 126: before any reader. A typed plan on an open prompt was sent (4 starts on 2026-12-13; only the moved hand stopped them).
        # A reference file that cannot be read is not judged here: the reader below (PreTouch) reads the same file and refuses it, and send_once checks every capture before the touch.
        try:
            seen = reference_frame(ref)
        except (OSError, ValueError):
            seen = None
        if seen is not None:
            no_selection_prompt(seen)
        # Unknown or special runes need the user's answer; a hand-written board cannot replace it.
        try:
            plan_text = plan.read_text(encoding='utf-8-sig')
        except OSError:
            plan_text = ''
        if taps is not None:   # work order 88: the plan must reach --launch-min-groups first-batch groups, else no touch at all
            try:
                tap_tools.check_plan(plan_text, taps)
            except tap_tools.TapError as error:
                raise GuardRefusal(str(error)) from error
        if taps is not None or re.search(r'^\[TOS\] TOUCH_', plan_text, re.M):
            touch_route_fits_move_time(adb, path)   # H2 of the review: a longer route would be cut by the game at an unplanned cell
        if start_portrait:
            start_portrait_plan(plan_text, start_portrait, path)   # before any frame is read: the plan must be a portrait-start plan
            record(log, f'{gate.name} | start on the portrait of slot {start_portrait}: touch-down at x={PORTRAIT_X(start_portrait)}, straight down into {tuple(path[0])}, then the plan path')
        keep = overlay_compare_cells(plan_text, path) if overlay else None
        pre = special_cells.PreTouch(ref, route=path, plan_text=plan_text, shocked=shocked, start_portrait=start_portrait, overlay=overlay if keep else None, overlay_keep=keep, shocked_series=shocked_series, allow_marks=allow_marks)
        try:
            pre.preflight()
        except special_cells.Refused as refusal:
            raise GuardRefusal(str(refusal)) from refusal
        for note in pre.notes:   # one line per enhanced rune that plays as its base colour
            record(log, f'{gate.name} | {note}')
        ignore = set()
        if overlay:
            ignore, line = overlay_ignored(pre.reference, overlay, plan_text, path)
            record(log, f'{gate.name} | {line}')
            if ignore:
                record(log, f'{gate.name} | overlay {overlay}: ' + overlay_board_check(pre.reference, plan_text, keep))

        def veto(live):
            if frame_veto is not None:
                frame_veto(live)
            if ignore:
                import marks
                if overlay not in marks.typed_overlays(small_frame(live)):
                    raise GuardRefusal(f'The overlay {overlay} is no longer recognised on the live frame, so the limited board comparison does not apply. No touch.')
                record(log, f'{gate.name} | live frame, overlay {overlay}: ' + overlay_board_check(live, plan_text, keep))   # work order 104: every live frame's reading and risk line is logged
            seen = len(pre.notes)
            try:
                pre.veto(live)
            except special_cells.Refused as refusal:
                raise GuardRefusal(str(refusal)) from refusal
            finally:
                for note in pre.notes[seen:]:
                    record(log, f'{gate.name} | live frame: {note}')
        send_once(adb, path, reference, gate, attempt, animated, log, frame_veto=veto, expires=expires, taps=taps, ignore=tuple(sorted(ignore)), start_portrait=start_portrait)
    except (Exception, KeyboardInterrupt) as error:
        detail = f' {type(error).__name__}: {error}'.rstrip('.') + '.'
    ended = None
    if attempt.down and not attempt.confirmed and 'ObservationExpired' in detail:
        # The board never settled: it may be because the wave or the battle ended. Read the last frame (no touch).
        try:
            ended = end_reason(gate.read_bytes(), attempt.last_raw) if attempt.last_raw and gate.is_file() else None
        except (Exception, KeyboardInterrupt) as error:   # a failed read leaves the outcome uncertain (exit 3)
            audit_warning(log, f'{gate.name}: end evidence not read: {type(error).__name__}: {error}')
        if not ended:
            try:   # work order 96: a dissolve in progress is evidence too (the board kept changing; a touch that did not play leaves the board as it was)
                ended = dissolve_reason(gate.read_bytes(), attempt.last_raw, attempt, tuple(animated)) if attempt.last_raw and gate.is_file() else None
            except (Exception, KeyboardInterrupt) as error:
                audit_warning(log, f'{gate.name}: dissolve evidence not read: {type(error).__name__}: {error}')
        if ended:
            attempt.confirmed = True
            attempt.end_reason = ended
    code = attempt.exit_code()
    state = {0: 'Changed board remained stable; screen check passed.', 1: 'Refused before touch.',
             3: 'Touch-down attempted; drag outcome uncertain.',
             4: f'STUCK POINTER after the taps: all input may be blocked. STOP and report; {REBOOT}.',
             5: 'MOVE TOO LONG: the drag took (almost) the whole move time, the game may have ended the move early and the taps were dropped. Look at the phone and compare the board with BOARD_AFTER_ROW.'}[code]
    if ended:
        state, detail = f'The move was played: {ended}. The board did not settle because the screen went on.', ''
    launched = tap_tools.launch_text(attempt.launch, expected=attempt.taps_done > 0)   # issue #38: ` unsure` when taps were sent and the picture does not decide
    note = f' LAUNCH{launched} (portrait glow picture test, not the tap stream; no retry by the tool)' if launched else ''
    if excepted and attempt.down:
        note += f' EXCEPTION MOVE purify_mark at {excepted}: tell the user.'
    message = f'{state}{detail}{note} Inspect the phone. Never resend. screen_confirmed={attempt.confirmed}'
    record(log, f'{gate.name} | exit={code} | {message}')
    issue = emit(sys.stderr if code else sys.stdout, message)
    if issue is not None:
        audit_warning(log, f'Final status output for exit {code}: {issue}')
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, sp.SubprocessError) as error:
        emit(sys.stderr, str(error))
        sys.exit(1)
