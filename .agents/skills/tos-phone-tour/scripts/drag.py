"""Compare two boards offline, or send one guarded MaaTouch drag."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time
from datetime import datetime
from threading import Thread


MAATOUCH = 'CLASSPATH=/data/local/tmp/maatouch app_process / com.shxyke.MaaTouch.App'
HEADER_TIMEOUT = 5.0


def adb_command():
    serial = os.environ.get("TOS_SERIAL")
    if not serial:
        raise ValueError("Set TOS_SERIAL to the verified phone serial.")
    return ["adb", "-s", serial]


def device_ready(adb):
    power = sp.check_output(adb + ["shell", "dumpsys power"], timeout=15)
    if not re.search(rb"\bmWakefulness=Awake\b", power):
        raise ValueError("Phone is not awake. Do not unlock it.")
    focus = sp.check_output(adb + ["shell", "dumpsys window | grep mCurrentFocus"], timeout=15)
    if not re.search(rb"\scom\.madhead\.tos\.zh/", focus):
        raise ValueError("Game is not in the foreground.")


def image(png):
    import cv2
    import numpy as np
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG capture.")
    frame = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    if frame is None or frame.shape != (2340, 1080, 3):
        raise ValueError("Expected a full 1080x2340 capture.")
    return frame[1240:2140, :1080]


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


def changed_cells(reference, live, animated=()):
    import cv2
    delta = cv2.absdiff(reference, live)
    bad = []
    for y in range(5):
        for x in range(6):
            if (x, y) in animated:
                continue
            cell = delta[180*y:180*(y+1), 180*x:180*(x+1)]
            # The two archived captures of the same board had zero channel difference.
            if cell.any():
                bad.append((x, y))
    return bad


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
        raise ValueError('MaaTouch readiness header timed out. No touch.')
    if not ready:
        raise ValueError('Missing or invalid MaaTouch readiness header. No touch.')


@contextmanager
def maatouch_stream(adb):
    proc = sp.Popen(adb + ['shell', MAATOUCH], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0)
    try:
        wait_for_header(proc.stdout)
        yield proc.stdin
    except BaseException:
        if proc.poll() is None:
            proc.kill()
        raise
    finally:
        try:
            proc.stdin.close()
        finally:
            try:
                proc.wait(timeout=10)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            finally:
                proc.stdout.close()
    if proc.returncode != 0:
        raise ValueError('MaaTouch did not exit normally. Do not retry.')


def write_packet(stream, packet):
    if stream.write(packet) != len(packet):
        raise OSError('Incomplete MaaTouch write. Do not retry.')


def release_once(adb):
    # Only the fresh process reads the release file. Never store or replay a drag here.
    command = ('f=$(mktemp /data/local/tmp/tos-release.XXXXXX) || exit 1; '
               'trap \'rm -f "$f"\' EXIT; '
               'printf \'u 0\\nc\\n\' > "$f" && ' + MAATOUCH + ' < "$f"')
    try:
        sp.run(adb + ['shell', command], stdin=sp.DEVNULL, stdout=sp.DEVNULL, check=True, timeout=10)
    except (OSError, sp.SubprocessError) as error:
        raise OSError('One-shot release failed. Inspect the phone. Do not retry the drag.') from error


def send_once(adb, path, reference, gate, animated=()):
    coords = iter(checked_points(path, animated))
    x, y = next(coords)
    down = f"d 0 {x} {y} 100\nc\n".encode()
    png = None
    down_attempted = False
    try:
        with maatouch_stream(adb) as stream:
            device_ready(adb)
            # Count transfer and comparison time as part of the frame age.
            started = time.monotonic()
            png = sp.check_output(adb + ["exec-out", "screencap", "-p"], timeout=50)
            bad = changed_cells(reference, image(png), animated)
            if bad:
                raise ValueError(f"Board changed: {bad}. No touch.")
            if time.monotonic() - started > 1.0:
                raise ValueError("Capture is older than 1.0 s. No touch.")
            down_attempted = True  # A partial write can reach the phone.
            try:
                write_packet(stream, down)
                for x, y in coords:
                    time.sleep(0.015)
                    write_packet(stream, f"m 0 {x} {y} 100\nc\n".encode())
            finally:
                write_packet(stream, b"u 0\nc\n")
                time.sleep(0.3)
    finally:
        try:
            if down_attempted:
                release_once(adb)
        finally:
            if png is not None:
                with gate.open("xb") as out:
                    out.write(png)


def main(args):
    args, animated = take_animated_option(args)
    if args[:1] == ["--gate-test"]:
        if len(args) != 3:
            raise ValueError('Usage: drag.py --gate-test REF_PNG LIVE_PNG [--animated "c,r ..."]')
        reference, live = (image(Path(p).read_bytes()) for p in args[1:])
        bad = changed_cells(reference, live, animated)
        print(f"reject {bad}" if bad else "accept")
        return int(bool(bad))

    if args[:1] == ["--plan-test"]:
        if len(args) != 2:
            raise ValueError('Usage: drag.py --plan-test PLAN [--animated "c,r ..."]')
        checked_points(route(Path(args[1]).read_text(encoding="utf-8-sig")), animated)
        print("accept")
        return 0

    adb = adb_command()
    if len(args) != 3:
        raise ValueError('Usage: drag.py RUN_DIR REF_PNG PLAN [--animated "c,r ..."]')
    run, ref, plan = map(Path, args)
    path = route(plan.read_text(encoding="utf-8-sig"))
    reference = image(ref.read_bytes())
    if not reference.any():
        raise ValueError("Black reference board. No touch.")

    def log(message):
        with (run / 'actions.log').open('a', encoding='utf-8') as out:
            print(datetime.now().astimezone().isoformat(), '|', message, file=out)

    gate = run / f"drag-gate-{time.time_ns()}.png"
    listed = ' '.join(f'{x},{y}' for x, y in animated) or 'none'
    log(f"{gate.name} | {ref.name} | {plan.name} | animated={listed} | guard one drag from {path[0]}, {len(path)-1} moves")
    try:
        send_once(adb, path, reference, gate, animated)
    except (OSError, ValueError, sp.SubprocessError) as error:
        log(f"{gate.name} | {error} | do not retry")
        raise
    log("Drag sent. Inspect the result. Do not retry.")
    print("sent")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, sp.SubprocessError) as error:
        sys.exit(str(error))
