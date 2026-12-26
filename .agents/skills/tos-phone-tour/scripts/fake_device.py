"""Fake phone for the replay rig (work order 65). No real device, no real adb, no input.

It sits on the adb command seam that the tools already use in their tests: `subprocess.check_output(['adb', '-s', SERIAL, ...])`
(capture_ready, capture_png, native_board_digest), `drag.take_frame` (drag.capture_raw) and the MaaTouch stream (`drag.maatouch_stream`). It serves the
frames that a recorded session saved, in order, and records every touch packet. It never makes a frame up:

  * a planning capture gets the recorded reference frame of the turn (NAME.ref.raw);
  * the capture inside the guarded drag, before touch-down, gets the recorded gate frame (drag-gate-ID.raw);
  * after the release the recorded post frame (drag-gate-ID.post.raw) is served; the recording keeps only the LAST sample, so the
    observation shows a stable changed board (post_mode "stable", the live drag ended exit 0) or the same single frame and then the end
    of the window (post_mode "ends", the live drag ended exit 3: the board never settled);
  * after the drag the next recorded scene follows (battle mode) or the follow-up frame NAME.png (single turn mode);
  * a frame that the recording does not have stops the run with the line `RECORDING ENDS: ...` (RecordingEnded is a BaseException,
    so that no tool turns it into an ordinary refusal).

The clock is fake too (FakeClock): a capture costs CAPTURE_S, `time.sleep` only moves the clock; nothing waits. The node solver
and the OCR model run for real (they are the code under test).
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

RAW_W, RAW_H = 540, 1170
RAW_BYTES = RAW_W * RAW_H * 3
CAPTURE_S = 0.45        # what a raw capture costs on the fake phone (live: capture_age_s 0.42 to 0.53 over USB)
QUERY_S = 0.02          # a dumpsys query
OK_PACER = dict(lines=30, pause_ms=30, gap_ms_min=31.0, gap_ms_median=33.0, gap_ms_p90=35.0, gap_ms_max=40.0, overhead_ms_median=3.0)


class RecordingEnded(BaseException):
    """The tool asked for a frame (or a command) that the recorded session does not have. Not an Exception on purpose."""


class FakeClock:
    """The time module as far as the tools use it: monotonic, time, time_ns, perf_counter and sleep. sleep() moves the clock."""
    def __init__(self, start=100000.0, wall=1796900000.0):
        self.now = start
        self.wall = wall - start
        self._ns = 0

    def monotonic(self):
        return self.now

    perf_counter = monotonic

    def time(self):
        return self.now + self.wall

    def time_ns(self):
        self._ns += 1   # two calls never give the same name to a drag-gate file
        return int(self.time() * 1e9) + self._ns

    def sleep(self, seconds):
        if seconds > 0:
            self.now += seconds


def raw_bytes(source):
    """540x1170 RGB bytes of a frame source: bytes, a .raw file, or a .png (540x1170 or native 1080x2340, reduced like status.small_frame)."""
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:
        path = Path(source)
        if path.suffix.lower() == '.raw':
            data = path.read_bytes()
        else:
            import cv2
            import numpy as np
            image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError(f'cannot decode {path}')
            if image.shape == (2340, 1080, 3):
                image = cv2.resize(image, (RAW_W, RAW_H), interpolation=cv2.INTER_AREA)
            if image.shape != (RAW_H, RAW_W, 3):
                raise ValueError(f'{path.name}: unexpected size {image.shape}')
            data = cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()
    if len(data) != RAW_BYTES:
        raise ValueError(f'expected {RAW_BYTES} raw RGB bytes, got {len(data)}')
    return data


@dataclass
class Scene:
    """What one recorded turn offers. Each frame is a path or bytes; None = the recording has none."""
    name: str
    pre: list                      # planning captures (a list: they are served in order; the last one stays; see repeat_pre)
    gate: object = None            # the capture inside the drag, before touch-down
    post: object = None            # the last capture after the release
    post_mode: str = 'stable'      # 'stable' (live exit 0) or 'ends' (live exit 3)
    after: object = None           # follow-up frame (NAME.png) for the STATUS capture
    repeat_pre: bool = True        # False: a planning capture beyond the list is a missing frame (a recorded turn.py loop)
    note: str = ''


@dataclass
class Drag:
    scene: str
    events: list = field(default_factory=list)   # (phone seconds, 'd'|'m'|'u', x, y)
    writes: int = 0

    def cells(self):
        """Board cells that the finger visited, in order (consecutive duplicates dropped)."""
        import drag
        out = []
        for _, kind, x, y in self.events:
            if kind == 'u':
                continue
            cell = ((x - drag.BOARD_LEFT) // drag.CELL, (y - drag.BOARD_TOP) // drag.CELL)
            if not out or out[-1] != cell:
                out.append(cell)
        return out

    def seconds(self):
        down = next((t for t, k, *_ in self.events if k == 'd'), None)
        up = next((t for t, k, *_ in reversed(self.events) if k == 'u'), None)
        return None if down is None or up is None else round(up - down, 3)


class Stream:
    """The MaaTouch stream of one drag: records the packets; the pacer lines (s<seconds>) move the phone's own clock."""
    returncode = 137   # what the killed adb client reports live

    def __init__(self, device):
        self.device = device
        self.stdin = self

    def write(self, data):
        dev = self.device
        dev.current.writes += 1
        for line in bytes(data).decode('ascii', 'replace').splitlines():
            if not line:
                continue
            now = dev.clock.now
            at = now if dev.phone_t is None else max(dev.phone_t, now)   # the phone reads a line when it has one
            if line[0] == 's':
                dev.phone_t = at + float(line[1:])   # the phone's own sleep (device schedule)
                continue
            parts = line.split()
            kind = parts[0]
            if kind == 'c':
                continue
            if kind not in ('d', 'm', 'u'):
                raise RecordingEnded(f'RECORDING ENDS: the touch stream got an unknown line {line!r}')
            x, y = (int(parts[2]), int(parts[3])) if kind in ('d', 'm') else (0, 0)
            dev.current.events.append((round(at, 4), kind, x, y))
            if dev.phone_t is not None:
                dev.phone_t = at
            if kind == 'd':
                dev.down = True
            elif kind == 'u':
                dev.released = True
        return len(data)

    def close(self):
        pass

    def flush(self):
        pass

    def check_status(self):
        pass

    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


class FakeDevice:
    def __init__(self, scenes, *, serial='FAKE0001', clock=None, advance_on_drag=True, battery=80, awake=True, foreground=True):
        self.scenes = list(scenes)
        self.serial = serial
        self.clock = clock or FakeClock()
        self.advance_on_drag = advance_on_drag
        self.battery = battery
        self.awake = awake
        self.foreground = foreground
        self.index = 0
        self.pre_taken = 0
        self.in_send = self.down = self.released = False
        self.post_taken = 0
        self.phone_t = None
        self.after_view = False
        self.current = None
        self.drags = []           # one Drag per touch stream use
        self.queries = {}         # command -> count
        self.served = []          # (kind, scene name) of every frame handed out
        self.cache = {}

    # ---- frame choice -------------------------------------------------------------------------------------------------
    @property
    def scene(self):
        if self.index >= len(self.scenes):
            raise RecordingEnded(f'RECORDING ENDS: the tool asked for another frame after the last recorded scene ({self.scenes[-1].name if self.scenes else "none"})')
        return self.scenes[self.index]

    def _frame(self, source, what):
        if source is None:
            raise RecordingEnded(f'RECORDING ENDS: scene {self.scene.name} has no recorded {what} frame')
        key = source if isinstance(source, (bytes, str)) else str(source)
        if key not in self.cache:
            self.cache[key] = raw_bytes(source)
        return self.cache[key]

    def capture(self):
        """The raw 540x1170 RGB bytes that `screenrecord ... raw-frames` returns now (drag.take_frame)."""
        scene = self.scene
        self.clock.sleep(CAPTURE_S)
        if self.in_send:
            if not self.down:
                self.served.append(('gate', scene.name))
                return self._frame(scene.gate, 'gate (drag-gate)')
            self.post_taken += 1
            self.served.append(('post', scene.name))
            data = self._frame(scene.post, 'post-release (drag-gate post)')
            if scene.post_mode == 'ends' and self.post_taken > 1:
                self.clock.sleep(10000.0)   # the board never settled live: the window is over before a second frame comes
            return data
        if self.after_view and scene.after is not None:
            self.served.append(('after', scene.name))
            return self._frame(scene.after, 'follow-up')
        if self.after_view:
            raise RecordingEnded(f'RECORDING ENDS: scene {scene.name} has no recorded follow-up frame')
        pre = scene.pre
        if not pre:
            raise RecordingEnded(f'RECORDING ENDS: scene {scene.name} has no planning frame')
        if self.pre_taken >= len(pre):
            if not scene.repeat_pre:
                raise RecordingEnded(f'RECORDING ENDS: the tool took planning frame {self.pre_taken + 1} of scene {scene.name}, the recording has {len(pre)}')
            slot = len(pre) - 1
        else:
            slot = self.pre_taken
        self.pre_taken += 1
        self.served.append((f'pre{slot + 1}', scene.name))
        return self._frame(pre[slot], 'planning')

    def show_after(self):
        self.after_view = True

    # ---- the adb seam -------------------------------------------------------------------------------------------------
    def adb(self, cmd, **kw):
        """check_output of an adb command line. Unknown commands stop the run: the fake never answers a question it was not built for."""
        import drag
        rest = list(cmd[1:])
        if rest[:1] == ['-s']:
            if rest[1] != self.serial:
                raise RecordingEnded(f'RECORDING ENDS: adb was pinned to {rest[1]!r}, the fake phone is {self.serial!r}')
            rest = rest[2:]
        key = ' '.join(rest)[:80]
        self.queries[key] = self.queries.get(key, 0) + 1
        self.clock.sleep(QUERY_S)
        if rest == ['shell', 'dumpsys power']:
            return b'  mWakefulness=Awake\n' if self.awake else b'  mWakefulness=Asleep\n'
        if rest == ['shell', 'dumpsys window | grep mCurrentFocus']:
            return (b'  mCurrentFocus=Window{1a2b3c u0 com.madhead.tos.zh/com.madhead.tos.MainActivity}\n' if self.foreground
                    else b'  mCurrentFocus=Window{1a2b3c u0 com.android.launcher/.Launcher}\n')
        if rest == ['shell', 'dumpsys window displays']:
            return (b'  Display: mDisplayId=0\n    init=1080x2340 440dpi cur=1080x2340 app=1080x2220 rng=1080x1010-2220x2150\n')
        if rest == ['shell', 'dumpsys battery']:
            return f'Current Battery Service state:\n  AC powered: false\n  USB powered: true\n  level: {self.battery}\n'.encode()
        if rest == ['exec-out', drag.FRAME_COMMAND]:
            return self.capture()
        raise RecordingEnded(f'RECORDING ENDS: the fake phone has no answer for the adb command {rest!r} '
                             '(the PNG observer and the native digest probe are not replayed; the rig forces the raw observer)')

    # ---- the touch stream ---------------------------------------------------------------------------------------------
    @contextmanager
    def stream(self, adb, attempt):
        yield Stream(self)

    def begin_drag(self):
        self.in_send = True
        self.down = self.released = False
        self.post_taken = 0
        self.phone_t = None
        self.current = Drag(self.scene.name)
        self.drags.append(self.current)

    def end_drag(self):
        touched = self.down
        self.in_send = self.down = False
        if touched and self.advance_on_drag:
            self.index += 1
            self.pre_taken = 0
            self.after_view = False
        self.current = None

    # ---- install ------------------------------------------------------------------------------------------------------
    @contextmanager
    def installed(self):
        """Patch the adb seam, the MaaTouch stream, the clock and the self-test of the phone's sleep loop. Never a real adb."""
        import drag
        import spin_one
        import status
        import turn
        real_check_output = subprocess.check_output
        real_popen = subprocess.Popen

        def check_output(cmd, *args, **kw):
            if isinstance(cmd, (list, tuple)) and cmd and str(cmd[0]) == 'adb':
                return self.adb(cmd, **kw)
            return real_check_output(cmd, *args, **kw)

        def popen(cmd, *args, **kw):
            if isinstance(cmd, (list, tuple)) and cmd and str(cmd[0]) == 'adb':
                raise RecordingEnded(f'RECORDING ENDS: an adb process was started directly: {list(cmd)[:6]}')
            return real_popen(cmd, *args, **kw)

        real_send = drag.send_once

        def send_once(*args, **kw):
            self.begin_drag()
            try:
                return real_send(*args, **kw)
            finally:
                self.end_drag()

        with patch.object(subprocess, 'check_output', check_output), patch.object(subprocess, 'Popen', popen), patch.object(drag, 'take_frame', lambda cmd, timeout: self.adb(cmd)), \
                patch.object(drag, 'maatouch_stream', self.stream), patch.object(drag, 'send_once', send_once), \
                patch.object(drag, 'pacer_test', lambda *a, **k: dict(OK_PACER)), \
                patch.object(drag, 'time', self.clock), patch.object(spin_one, 'time', self.clock), patch.object(turn, 'time', self.clock):
            drag.CHECKED.clear()
            try:
                yield self
            finally:
                drag.CHECKED.clear()


def env_for(serial, *, profile=None, schedule=None):
    """Environment of one replayed turn: the pinned serial, the recorded profile and schedule, and the raw observer (the only one
    that the recording supports: it keeps the last raw sample, not the PNG transfers). The eval marker (work order 66) is on: a replay
    writes nothing into the real data, also when it is started by hand (issue #106: the rows of shadow.jsonl)."""
    env = {'TOS_SERIAL': serial, 'TOS_DRAG_OBSERVER': 'raw', 'TOS_EVAL_SANDBOX': '1'}
    if profile:
        env['TOS_DRAG_PROFILE'] = profile
    if schedule:
        env['TOS_DRAG_SCHEDULE'] = schedule
    return env


@contextmanager
def environment(serial, *, profile=None, schedule=None):
    drop = {k: v for k, v in os.environ.items() if k not in ('TOS_DRAG_PROFILE', 'TOS_DRAG_SCHEDULE', 'TOS_DRAG_OBSERVER', 'TOS_WAVE')}
    drop.update(env_for(serial, profile=profile, schedule=schedule))
    with patch.dict(os.environ, drop, clear=True):
        yield


if __name__ == '__main__':
    print(__doc__)
