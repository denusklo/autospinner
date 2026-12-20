"""Work order 104 (issue #57): replay the real sends of 2026-12-16 that needed the commander's board-comparison exception through today's `drag.py --overlay NAME` path.

Dry: no device, no adb. The recorded frames of the main folder are read only (phone/screenshots/gods-night/b). The path is the real one: `drag.execute_plan` runs with its own
PreTouch (the cell classifier of the main folder), its own overlay checks and its own `frame_veto`, and (round 3, review 104 Medium) the REAL `drag.send_once` up to the first
touch-down packet: only the device functions are stubs (a capture returns the recorded frame, the stream is a stub, the first packet that `send_once` would write raises a marker
and nothing is written), and `drag.time` has an INJECTED clock, so the capture age limit of `send_once` (3.0 s, never raised) judges the veto exactly as on the phone. The clock moves
by fixed amounts only: CAPTURE_COST_S for a capture and BOARD_COST_S for every board that the shield enumeration runs through `overlay_read.cascade_fast` (no wall clock: the result
does not depend on the speed of the machine). "accepted" in the table therefore means: the real send path would have written the touch-down, not only that the veto passed.
(`compare=False` keeps the old stub that runs the veto alone.)

    python replay104.py                 the table of the real sends (one line per send and frame)
    python replay104.py --sweep         the frames of the main folder that show an overlay (the picture test), to know that the list of sends is complete

Importable: `replay(send, lives=None, overlay=None, ...)` returns a Result.
"""
from collections import namedtuple
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import marks
import overlay_read
import replay93
import special_cells

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None

# The real sends of 2026-12-16 that landed with the commander's wrapper (exception move lines of gods-night/b/actions.log) and the live gate capture of each; exit = the gate exit then.
# (move, overlay, enemy, gate capture, exit of the real send)
SENDS = (
    ('m368', 'grid', '二人一體的暴風之舞 BOSS bar 2', 'drag-gate-1797414733094314500.raw', 0),
    ('m375', 'frost', '精靈之力的共鳴 W2 (frozen 2)', 'drag-gate-1797419580178694300.raw', 3),
    ('m376', 'frost', '精靈之力的共鳴 W2 (frozen 1)', 'drag-gate-1797419788990190400.raw', 0),
    ('m390', 'burn', '千變萬化的贋造魔女 W1', 'drag-gate-1797422859211123800.raw', 3),
    ('m391', 'burn', '千變萬化的贋造魔女 W1 move 2', 'drag-gate-1797423128246158300.raw', 0),
)
CAPTURE_COST_S = 0.3        # one capture and its transfer (a recorded one: 0.27 s, review 104)
BOARD_COST_S = 0.00019      # one board of the shield enumeration with the ORIGINAL `cascade` (3.1 s for the 16,176 boards of m390): a CONSERVATIVE cost, the new cascade_fast is about 5 times faster
Result = namedtuple('Result', 'code stage reason log verdicts')   # verdicts: [(frame name, 'ok' or refusal text)]


class Clock:
    """The injected clock of the replay: it moves only by the amounts that the stubs add (no wall clock)."""
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def counting(self, function, cost):
        def wrapper(*args, **kwargs):
            self.now += cost
            return function(*args, **kwargs)
        return wrapper


class _Time:
    """`drag.time` for the replay: monotonic is the injected clock, everything else is the real module."""
    def __init__(self, clock):
        self.monotonic = clock.monotonic

    def __getattr__(self, name):
        return getattr(time, name)


class WouldSend(BaseException):
    """Raised by the stub of `drag.write_packet`: `send_once` got through every check and would write the touch-down now. Nothing is written."""


class _Stream:
    returncode = None
    stdin = None

    def __init__(self):
        self.check_status = lambda: None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def make_real_send_once(clock, verdicts):
    """A function that runs the REAL `drag.send_once` on one recorded live frame with stubbed device functions and the injected clock; appends (name, 'ok') to VERDICTS when the touch-down
    would be written, and raises GuardRefusal with the real refusal text otherwise (the capture age included)."""
    import cv2
    real = drag.send_once

    def run(adb, path, reference, gate, name, frame, animated, log, frame_veto, ignore):
        raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()

        def capture(adb, deadline=None):
            clock.now += CAPTURE_COST_S
            return raw

        def write(stream, packet):
            raise WouldSend
        with patch.object(drag, 'time', _Time(clock)), patch.object(drag, 'device_ready'), patch.object(drag, 'capture_ready'), patch.object(drag, 'ensure_schedule', return_value=None), \
                patch.object(drag, 'capture_raw', capture), patch.object(drag, 'maatouch_stream', lambda adb, attempt: _Stream()), patch.object(drag, 'write_packet', write):
            try:
                real(adb, path, reference, gate, drag.Attempt(), animated, log, frame_veto=frame_veto, ignore=ignore)
            except WouldSend:
                verdicts.append((name, 'ok'))
    return run


def lives_of(ref, plan):
    """The kept live gate captures that the log names for the (reference, plan) pair (the 16 refused sends of m373 are 17 of them)."""
    out = []
    for line in (B / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines():
        m = re.match(r'\S+ \| (drag-gate-\d+\.raw) \| ' + re.escape(ref) + r' \| ' + re.escape(plan) + r' \|', line)
        if m and (B / m[1]).is_file():
            out.append(m[1])
    return out


def use_main_classifier():
    replay93.use_main_classifier()


def replay(move, overlay, lives=None, *, ref=None, plan_text=None, frames=None, ref_frame=None, compare=True, board_cost=None):
    """Run today's `drag.py RUN REF PLAN --overlay OVERLAY` decision for the recorded send MOVE.

    lives: names of the live captures in the run folder (default: the gate capture of the send in SENDS); frames: ready frames [(name, frame)] instead (a negative test);
    ref_frame: a frame instead of the reference file (a negative test); plan_text: a changed plan; compare=False: only the veto looks at the live frame (shows what the veto alone refuses; no capture age); board_cost: seconds of the injected clock per board of the shield enumeration (default BOARD_COST_S). Returns a Result: code 1 and stage 'gate' when the refusal came before the first
    live frame (the reference), else one verdict per live frame ('ok' = the stub would have sent)."""
    ref = ref or f'cd{move[1:]}.ref.raw'
    plan_name = f'{move}.plan'
    text = plan_text if plan_text is not None else (B / plan_name).read_text(encoding='utf-8', errors='replace')
    if frames is None:
        names = list(lives) if lives is not None else [next(g for m, _, _, g, _ in SENDS if m == move)]
        frames = [(n, replay93.frame_of(B / n)) for n in names]
    verdicts = []
    overlay_read._PASSED.clear()   # every replay starts like a new process: the gate frame pays for its own enumeration
    clock = Clock()
    real_send_once = make_real_send_once(clock, verdicts)

    def stub_send_once(adb, path, reference, gate, attempt, animated=(), log=print, frame_veto=None, ignore=(), **_):
        for number, (name, frame) in enumerate(frames):
            try:
                if compare:
                    real_send_once(adb, path, reference, gate.with_name(f'{gate.stem}-{number}.raw'), name, frame, animated, log, frame_veto, ignore)
                else:
                    if frame_veto is not None:
                        frame_veto(frame)
                    verdicts.append((name, 'ok'))
            except drag.GuardRefusal as refusal:
                verdicts.append((name, str(refusal)))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        plan = tmp / plan_name
        plan.write_text(text, encoding='utf-8')
        if ref_frame is not None:
            import cv2
            ref_path = tmp / 'ref.raw'
            ref_path.write_bytes(cv2.cvtColor(ref_frame, cv2.COLOR_BGR2RGB).tobytes())
        else:
            ref_path = B / ref
        path = drag.route(text)
        reference = drag.read_board(ref_path)
        with patch.object(drag, 'send_once', stub_send_once), patch.object(drag, 'touch_route_fits_move_time'), patch.object(overlay_read, 'cascade_fast', clock.counting(overlay_read.cascade_fast, BOARD_COST_S if board_cost is None else board_cost)), patch('sys.stderr'), patch('sys.stdout'):
            code = drag.execute_plan(('no-device',), tmp, ref_path, plan, path, reference, overlay=overlay)   # the stub never touches a device
        log = (tmp / 'actions.log').read_text(encoding='utf-8')
    reason = ''
    stage = 'live'
    if not verdicts:
        stage = 'gate'
        m = re.search(r'exit=1 \| Refused before touch\. (.*?) Inspect the phone', log, re.S)
        reason = m[1] if m else log.splitlines()[-1]
    return Result(code, stage, reason, log, verdicts)


def table(rows=SENDS):
    use_main_classifier()
    out = []
    for move, overlay, enemy, gate, exit_then in rows:
        result = replay(move, overlay)
        if result.stage == 'gate':
            out.append((move, overlay, 'REFUSED at the gate frame', result.reason))
        else:
            name, verdict = result.verdicts[0]
            out.append((move, overlay, 'accepted' if verdict == 'ok' else 'REFUSED on the live frame', '' if verdict == 'ok' else verdict))
    return out


def sweep(limit_s=165):
    """Every 540x1170 raw and every ref/full png of the main folder (not skill-task) with an overlay picture: (relative name, names)."""
    import time
    import cv2
    import numpy as np
    t0, found, n = time.time(), [], 0
    for p in SHOTS.rglob('*'):
        if 'skill-task-20261203' in p.parts:
            continue
        try:
            if p.suffix == '.raw' and p.stat().st_size == 1895400:
                f = cv2.cvtColor(np.frombuffer(p.read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
            elif p.name.endswith(('.ref.png', '.full.png')):
                f = cv2.imread(str(p))
                if f is None:
                    continue
                if f.shape[:2] == (2340, 1080):
                    f = cv2.resize(f, (540, 1170), interpolation=cv2.INTER_AREA)
                if f.shape[:2] != (1170, 540):
                    continue
            else:
                continue
            n += 1
            seen = marks.find_overlays(f)
            if seen:
                found.append((str(p.relative_to(SHOTS)), sorted(seen)))
        except (OSError, ValueError, cv2.error):
            continue
        if time.time() - t0 > limit_s:
            found.append(('TIMEOUT', [str(n)]))
            break
    return n, found


if __name__ == '__main__':
    if SHOTS is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    if sys.argv[1:] == ['--sweep']:
        n, found = sweep()
        print(f'{n} frames read')
        for name, seen in found:
            print(name.replace(os.sep, '/'), seen)
    else:
        for row in table():
            print(' | '.join(str(c)[:400] for c in row))
