"""Compare two boards offline, or send one guarded MaaTouch drag."""
from contextlib import contextmanager
from dataclasses import dataclass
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
from zlib import crc32


MAATOUCH = 'CLASSPATH=/data/local/tmp/maatouch app_process / com.shxyke.MaaTouch.App'
HEADER_TIMEOUT = 5.0
MAX_CAPTURE_AGE = 3.0
OBSERVE_SECONDS = 8.0
STABLE_SECONDS = 1.0
RAW_WIDTH, RAW_HEIGHT = 540, 1170
RAW_BYTES = RAW_WIDTH * RAW_HEIGHT * 3
PATCH = 90
CHANNEL_DELTA = 60
MAX_CHANGED_PIXELS = PATCH * PATCH // 4
RAW_COMMAND = (f'screenrecord --size {RAW_WIDTH}x{RAW_HEIGHT} --output-format=raw-frames '
               f'--time-limit 1 - 2>/dev/null | head -c {RAW_BYTES}')


class GuardRefusal(ValueError):
    """A safety check refused input. Capture and decode errors are not refusals."""


class ObservationExpired(ValueError):
    """The observation window ended without confirmation, not because capture failed."""


def adb_command():
    serial = os.environ.get("TOS_SERIAL")
    if not serial:
        raise ValueError("Set TOS_SERIAL to the verified phone serial.")
    return ["adb", "-s", serial]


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


def capture_raw(adb, deadline=None):
    return sp.check_output(adb + ['exec-out', RAW_COMMAND], timeout=timeout_for(30, deadline))


def post_observer(adb):
    mode = os.environ.get('TOS_DRAG_OBSERVER', 'auto')
    if mode not in ('auto', 'raw', 'png'):
        raise ValueError('Use auto, raw, or png for TOS_DRAG_OBSERVER.')
    if mode == 'auto':
        serial = adb[-1]
        return 'png' if re.search(r':\d+$|_adb-tls-connect\._tcp\.?$', serial) else 'raw'
    return mode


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
NATIVE_BYTES = 1080 * 2340 * 4
BOARD_PROBE = SAMPLE_FILE + f'''timeout 4 screencap > "$f"
n=$(wc -c < "$f")
[ "$n" -eq {NATIVE_BYTES + 16} ] || exit 1
tail -c {(2340-1240)*1080*4} "$f" | head -c {900*1080*4} > "$d/board"
[ "$(wc -c < "$d/board")" -eq {900*1080*4} ] || exit 1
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
        return frame[620:1070, :]
    if archive and frame is not None and frame.shape == (2340, 1080, 3):
        return frame[1240:2140, :]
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


def capture_reference(adb, out):
    import cv2
    if out.suffix.lower() not in ('.raw', '.png'):
        raise ValueError('Use --capture-ref OUT.raw or OUT.png.')
    capture_ready(adb)
    raw = capture_raw(adb)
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


def points(path):
    previous = None
    for (x, y), (u, v) in zip(path, path[1:]):
        direction = (u-x, v-y)
        if previous is not None and previous != direction:
            for _ in range(4):
                yield 90+180*x, 1330+180*y
        for j in range(10):
            yield 90+180*x+18*j*(u-x), 1330+180*y+18*j*(v-y)
        previous = direction
    yield 90+180*path[-1][0], 1330+180*path[-1][1]


def checked_points(path, animated):
    check_steps(path)
    for cell in path:
        if cell in animated:
            raise ValueError(f'Animated cell {cell} is on the planned path. No touch.')
    coords = tuple(points(path))
    if animated:
        for x, y in coords:
            # The board starts at (0,1240). Each 180-pixel cell includes its top and left edges.
            cell = (x // 180, (y - 1240) // 180)
            if cell in animated:
                raise ValueError(f'Touch point {(x, y)} is in animated cell {cell}. No touch.')
    return coords


def wait_for_header(stdout):
    # Windows pipes do not support select(). Only this reader can block on stdout.
    ready = False

    def read_header():
        nonlocal ready
        caps = False
        try:
            for _ in range(64):
                line = stdout.readline(1024)
                if not line.endswith(b'\n'):
                    return
                line = line.strip()
                if line.startswith(b'^'):
                    caps = bool(re.fullmatch(rb'\^(?:\s+\d+){4}', line))
                    if not caps:
                        return
                elif line.startswith(b'$'):
                    ready = caps and bool(re.fullmatch(rb'\$\s+\d+', line))
                    return
        except (OSError, ValueError):
            return  # Cleanup can close the pipe after a timeout.

    reader = Thread(target=read_header, daemon=True)
    reader.start()
    reader.join(HEADER_TIMEOUT)
    if reader.is_alive():
        raise GuardRefusal('MaaTouch readiness header timed out. No touch.')
    if not ready:
        raise GuardRefusal('Missing or invalid MaaTouch readiness header. No touch.')


@contextmanager
def maatouch_stream(adb, attempt):
    proc = sp.Popen(adb + ['shell', MAATOUCH], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0)
    try:
        wait_for_header(proc.stdout)
        yield proc
    finally:
        try:
            proc.stdin.close()
        finally:
            try:
                proc.wait(timeout=3)
            except sp.TimeoutExpired:
                attempt.stream_wait_timeout = True
                proc.kill()  # Only this ADB client. Do not open another touch stream.
                proc.wait(timeout=2)  # Continue only if cleanup succeeds. Keep the original deadline.
            finally:
                proc.stdout.close()


def write_packet(stream, packet):
    if stream.write(packet) != len(packet):
        raise OSError('Incomplete MaaTouch write. Do not retry.')


@dataclass
class Attempt:
    down: bool = False
    confirmed: bool = False
    stream_wait_timeout: bool = False
    samples: int = 0
    saw_change: bool = False
    stable_s: float = 0.0
    last_raw: bytes = b''
    observer: str = 'raw'

    def exit_code(self):
        if not self.down:
            return 1
        return 0 if self.confirmed else 3


def png_board_digest(native):
    import cv2
    rgba = cv2.cvtColor(board(native, archive=True), cv2.COLOR_BGR2RGBA)
    return sha256(rgba).hexdigest().encode('ascii')


def observe_png(adb, gate_board, png_before, animated, attempt, deadline, native_before):
    """Compare native board digests before spending the budget on one full PNG."""
    import cv2
    previous = None
    rejected = native_before  # Do not transfer the unchanged gate board over a slow link.
    since = 0.0
    while time.monotonic() < deadline:
        capture_ready(adb, deadline)
        started = time.monotonic()
        if previous is not None and previous != rejected and started - since >= STABLE_SECONDS:
            native = capture_png(adb, deadline)
            if time.monotonic() >= deadline:
                break
            attempt.samples += 1
            fast = fast_png(native)
            attempt.last_raw = cv2.cvtColor(fast, cv2.COLOR_BGR2RGB).tobytes()
            if png_board_digest(native) != previous:
                previous = None  # The board changed before the PNG. Start a new interval.
            else:
                current = board(fast)
                changed = set(changed_cells(gate_board, current, animated))
                changed.intersection_update(changed_cells(png_before, current, animated))
                if changed and time.monotonic() < deadline:
                    attempt.saw_change = attempt.confirmed = True
                    attempt.stable_s = started - since
                    return
                rejected = previous  # No unmasked change for these exact native pixels.
        else:
            digest = native_board_digest(adb, deadline)
            received = time.monotonic()
            if received >= deadline:
                break
            attempt.samples += 1
            if digest != previous:
                previous, since = digest, received
                attempt.stable_s = 0.0
        time.sleep(min(0.20, max(0, deadline - time.monotonic())))
    raise ObservationExpired('No stable changed board within the observation window.')


def observe_board(adb, gate_board, animated, attempt, deadline, post_sample=None, *, png_before=None, native_before=None):
    import numpy as np
    if png_before is not None and post_sample is None:
        return observe_png(adb, gate_board, png_before, animated, attempt, deadline, native_before)
    compact = png_before is not None
    candidate = candidate_digest = None
    since = None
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


def send_once(adb, path, reference, gate, attempt, animated=(), log=print, frame_veto=None, post_sample=None):
    coords = iter(checked_points(path, animated))
    x, y = next(coords)
    down = f"d 0 {x} {y} 100\nc\n".encode()
    raw = age = proc = None
    observation = {}
    attempt.observer = post_observer(adb)
    if attempt.observer == 'png' and post_sample is not None:
        attempt.observer = 'recorder-callback'  # Its scene and tile references are recorder pixels.
    try:
        device_ready(adb)
        with maatouch_stream(adb, attempt) as proc:
            if attempt.observer in ('png', 'recorder-callback'):
                capture_ready(adb)
                png = capture_png(adb, time.monotonic() + OBSERVE_SECONDS)
                observation['png_before'] = board(fast_png(png))
                capture_ready(adb)
                observation['native_before'] = native_board_digest(adb, time.monotonic() + OBSERVE_SECONDS)
            capture_ready(adb)
            started = time.monotonic()
            try:
                raw = capture_raw(adb)
                frame = raw_frame(raw)
                before = board(frame)
                bad, detail = compare_boards(reference, before, animated)
                if observation and not bad:
                    bad, detail = compare_boards(observation['png_before'], before, animated)
                if frame_veto is not None and not bad:
                    frame_veto(frame)  # An extra refusal only, inside the existing capture-age limit.
            finally:
                # Include transfer, decode, and comparison. Defer all disk I/O until after release.
                age = time.monotonic() - started
            if bad:
                raise GuardRefusal(f'Board comparison refused {bad}. {detail}. No touch.')
            if age > MAX_CAPTURE_AGE:
                raise GuardRefusal(f'Capture age {age:.6f} s exceeds {MAX_CAPTURE_AGE:.1f} s. No touch.')
            attempt.down = True  # A partial write can reach the phone.
            try:
                write_packet(proc.stdin, down)
                for x, y in coords:
                    time.sleep(0.015)
                    write_packet(proc.stdin, f"m 0 {x} {y} 100\nc\n".encode())
            finally:
                write_packet(proc.stdin, b'u 0\nc\n')  # Exactly one release attempt, on this stream only.
                deadline = time.monotonic() + OBSERVE_SECONDS
                time.sleep(0.3)  # Let the receiver process the release before EOF. This is not confirmation.
        observe_board(adb, before, animated, attempt, deadline, post_sample, **observation)
    finally:
        if attempt.stream_wait_timeout:
            record(log, f'{gate.name} | stream_wait_timeout=True | First wait exceeded 3 seconds.')
        if age is not None:
            record(log, f'{gate.name} | capture_age_s={age:.6f} | down_attempted={attempt.down} '
                        f'| stream_exit={proc.returncode} | observer={attempt.observer} | samples={attempt.samples} '
                        f'changed={attempt.saw_change} stable_s={attempt.stable_s:.6f}')
        for dest, data in ((gate, raw), (gate.with_suffix('.post.raw'), attempt.last_raw)):
            if data:
                try:
                    with dest.open('xb') as out:
                        if out.write(data) != len(data):
                            raise OSError('Incomplete frame archive')
                except (OSError, ValueError) as error:
                    audit_warning(log, f'{dest.name}: {error}')


def main(args):
    if args[:1] == ['--capture-ref']:
        if len(args) != 2:
            raise ValueError('Usage: drag.py --capture-ref OUT.raw|OUT.png')
        capture_reference(adb_command(), Path(args[1]))
        return 0
    args, animated = take_animated_option(args)
    if args[:1] == ["--gate-test"]:
        if len(args) != 3:
            raise ValueError('Usage: drag.py --gate-test REFERENCE LIVE_FRAME [--animated "c,r ..."]')
        reference, live = (read_board(Path(p), archive=True) for p in args[1:])
        bad, detail = compare_boards(reference, live, animated)
        print(f'reject {bad}: {detail}' if bad else 'accept')
        return int(bool(bad))

    if args[:1] == ["--plan-test"]:
        if len(args) != 2:
            raise ValueError('Usage: drag.py --plan-test PLAN [--animated "c,r ..."]')
        checked_points(route(Path(args[1]).read_text(encoding="utf-8-sig")), animated)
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

    def log(message):
        with (run / 'actions.log').open('a', encoding='utf-8') as out:
            print(datetime.now().astimezone().isoformat(), '|', message, file=out)

    gate = run / f"drag-gate-{time.time_ns()}.raw"
    listed = ' '.join(f'{x},{y}' for x, y in animated) or 'none'
    record(log, f"{gate.name} | {ref.name} | {plan.name} | animated={listed} | guard one drag from {path[0]}, {len(path)-1} moves")
    attempt = Attempt()
    detail = ''
    try:
        send_once(adb, path, reference, gate, attempt, animated, log)
    except (Exception, KeyboardInterrupt) as error:
        detail = f' {type(error).__name__}: {error}'.rstrip('.') + '.'
    code = attempt.exit_code()
    state = {0: 'Changed board remained stable; screen check passed.', 1: 'Refused before touch.',
             3: 'Touch-down attempted; drag outcome uncertain.'}[code]
    message = f'{state}{detail} Inspect the phone. Never resend. screen_confirmed={attempt.confirmed}'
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
