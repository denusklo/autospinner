"""Work orders 120 and 122: the transport of the phone tools replaced by frames that came over HTTP. No adb, no touch.

The tools (spin_one.py, drag.py) are used as they are. This module replaces only what talks to a phone:
  a capture           the frame that the app sent (drag.capture_raw, turn.more_frames)
  the touch stream    nothing: the first packet that drag.send_once would write raises `Go`, so `Go` means that every check has passed
  the clock of drag   the clock of the service (clock.py) plus the age of the frame, so the 3 s limit of drag.send_once judges the real age (FrameClock)
  node                nodepool.Pool (the same script, arguments and output)
  adb                 refused: no code in this process can start it
`device_ready` and `capture_ready` are answered by the app (it reads the same facts on the phone); core.py refuses before the tools run
when a fact is missing or wrong. One call at a time: core.py holds a lock.
"""
import contextlib
import copy
import io
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts'
for _p in (ROOT / 'phone' / 'tools', SCRIPTS, Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import adb_seam  # noqa: E402
import answers  # noqa: E402
import board_answers  # noqa: E402
import board_pane  # noqa: E402
import clock as clocks  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import known_states  # noqa: E402
import layout  # noqa: E402
import marks  # noqa: E402
import memory  # noqa: E402
import nodepool  # noqa: E402
import numpy as np  # noqa: E402
import special_cells  # noqa: E402
import selection_prompt  # noqa: E402
import spin_one  # noqa: E402
import state_kinds  # noqa: E402
import status  # noqa: E402
import symbol_runes  # noqa: E402
import turn  # noqa: E402

SERIAL = 'BRIDGE'       # no device: `phone` (the strict class) for the judge policy
PROFILE = 'fast-hold'   # named here, never chosen from a serial: the route limit, the schedule check and the event list use it. The phone makes the pauses itself.
SCREENCAP = struct.pack('<IIII', 1080, 2340, 1, 1)   # the head of a raw `screencap` file: width, height, RGBA, sRGB (drag.native_board_digest)
MAX_FRAME = len(SCREENCAP) + 1080 * 2340 * 4         # the largest frame that is accepted: a raw `screencap` file
SIZES = ((540, 1170), (1080, 2340))


class BadFrame(ValueError):
    """The bytes are no frame that the tools can read."""


class FramesNeeded(BaseException):
    """The tools want further captures of the same board (GO and END marks)."""


class Go(BaseException):
    """drag.send_once passed every check and would write the touch-down now."""


class GateReached(BaseException):
    """The early check of a plan came to the live capture: everything before it passed."""


class NoDevice(RuntimeError):
    pass


def decode(data):
    """(raw RGB bytes 540x1170, BGR frame, kind) of the bytes of one frame. Kinds: raw (540x1170 RGB, as `screenrecord` gives it), screencap (a raw `screencap` file), png540,
    png1080. A native frame is made smaller as the tools do it (drag.fast_png). The size of a PNG is read from its header before it is decoded."""
    if len(data) > MAX_FRAME:
        raise BadFrame('the frame is too large')
    if len(data) == drag.RAW_BYTES:
        frame = drag.raw_frame(data)
        kind, raw = 'raw', bytes(data)
    elif len(data) == MAX_FRAME and data[:16] == SCREENCAP:
        frame = drag.fast_png(cv2.cvtColor(np.frombuffer(data, np.uint8, offset=16).reshape(2340, 1080, 4), cv2.COLOR_RGBA2BGR))
        kind, raw = 'screencap', cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
    elif data[:8] == b'\x89PNG\r\n\x1a\n' and data[8:16] == b'\x00\x00\x00\rIHDR' and len(data) > 33:
        size = struct.unpack('>II', data[16:24])
        if size not in SIZES or data[24:26] not in (b'\x08\x02', b'\x08\x06') or not drag.complete_png(data):
            raise BadFrame('a PNG must be one complete 8 bit RGB image of 540x1170 or 1080x2340')
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None or frame.shape != (size[1], size[0], 3):
            raise BadFrame('the PNG cannot be decoded')
        kind = f'png{size[0]}'
        if size[0] == 1080:
            frame = drag.fast_png(frame)
        raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
    else:
        raise BadFrame(f'expected {drag.RAW_BYTES} raw RGB bytes (540x1170), a raw screencap file of {MAX_FRAME} bytes, or a PNG')
    board = drag.board(frame)
    if not np.any(board != board[0, 0]):
        raise BadFrame('the board area of the frame is one flat colour')
    return raw, frame, kind


def screen_state(frame, data):
    """The screen of FRAME as status.build names it (DATA: turn.scan): battle, dialog, result, other or ?. status.py has these lines inside `build` only."""
    state = status.screen_state(data)
    return 'other' if state == 'battle' and status.board_dim(frame) and not selection_prompt.read(frame).state else state


class FrameClock:
    """`drag.time` for one call. START: the time of the service (CLOCK, clock.py) before which the frame cannot have been taken. The clock jumps by the age of the frame at the
    capture, so drag.send_once measures: age of the frame when it is asked for, plus every check after it."""

    def __init__(self, start, stamp, clock):
        self.start, self.stamp, self.clock, self.offset = start, stamp, clock, 0.0

    def __getattr__(self, name):
        return getattr(time, name)

    def monotonic(self):
        return self.clock.monotonic() + self.offset

    def time_ns(self):
        return self.stamp        # the name of the gate file is known to the caller

    def sleep(self, seconds):
        pass

    def captured(self):
        self.offset = max(0.0, self.clock.monotonic() - self.start)


class PlanClock:
    """`spin_one.time` and `drag.time` for one plan: the clock of the service. The wait of 0.8 s between the planning capture and the gate capture is kept by the ticket of the confirm (core.py), so it is
    not slept here."""
    def __init__(self, clock):
        self.clock, self.offset = clock, 0.0

    def __getattr__(self, name):
        return getattr(time, name)

    def monotonic(self):
        return self.clock.monotonic() + self.offset

    def sleep(self, seconds):
        self.offset += max(0.0, seconds)


class _Stream:
    returncode = stdin = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def check_status(self):
        pass


class Seam:
    def __init__(self, warm=True, clock=None):
        if adb_seam.active():
            raise RuntimeError('TOS_FAKE_SESSION is set: the limits of the tools are wider then. Start the bridge without it.')
        self.pool = nodepool.Pool(warm=warm)
        self.service_clock = clock or clocks.Steady()   # the clock of the service: every rule about an age or a time limit
        self.frames, self.gate, self.clock = [], None, None
        self.answers = answers.Store()
        self.memory = memory.Memory()           # a reader is asked once for the same pixels
        self.notes = board_pane.Notes()         # work order 161: what the tools read of the planning frame, for the field `reading`
        self.kept, self.reused = None, False    # of the last `execute`
        self.version = None                     # of the layout: the tools read its file for every point of a route, here once for each `plan` and `execute`
        self.undo = []
        self.execute_plan = drag.execute_plan   # the real one: `plan` puts its own function in its place for the time of spin_one.run

    # ---- install ------------------------------------------------------------------------------------------------------------------
    def _set(self, owner, name, value):
        self.undo.append((owner, name, getattr(owner, name)))
        setattr(owner, name, value)

    def install(self):
        self.env = {k: os.environ.get(k) for k in ('TOS_SERIAL', 'TOS_DRAG_OBSERVER', 'TOS_DRAG_SCHEDULE', 'TOS_DRAG_PROFILE')}
        os.environ.update(TOS_SERIAL=SERIAL, TOS_DRAG_OBSERVER='raw', TOS_DRAG_SCHEDULE='host', TOS_DRAG_PROFILE=PROFILE)
        real_run, real_popen = subprocess.run, subprocess.Popen

        def refuse_adb(cmd):
            text = cmd if isinstance(cmd, str) else ' '.join(map(str, cmd[:2]))
            if 'adb' in Path(text.split(' ')[0]).name.lower() or 'fake_adb' in text:
                raise NoDevice('the bridge never starts adb')

        def run(cmd, *args, **kw):
            if nodepool.is_autospin(cmd):
                if not {'--dry'} <= set(cmd) or not {'--turn-frame', '--spin-frame'} & set(cmd):
                    raise NoDevice('the bridge runs autospin.js on a frame from its input only')
                return self.pool.run(cmd, *args, **kw)
            refuse_adb(cmd)
            return real_run(cmd, *args, **kw)

        def popen(cmd, *args, **kw):
            refuse_adb(cmd)
            return real_popen(cmd, *args, **kw)

        def nothing(*_args, **_kw):
            return None

        def go(_stream, _packet):
            raise Go

        self._set(subprocess, 'run', run)
        self._set(subprocess, 'Popen', popen)
        self._set(board_answers, 'same_board', self.answers.same_board)
        self._set(known_states, 'KnownStates', self.answers.KnownStates)
        self._set(drag, 'capture_raw', self._capture)
        self._set(drag, 'capture_ready', nothing)
        self._set(drag, 'device_ready', nothing)
        self._set(drag, 'maatouch_stream', lambda _adb, _attempt: _Stream())
        self._set(drag, 'write_packet', go)
        self.memory.install(self._set)
        self.notes.install(self._set)
        read_version = layout.current_version

        def current_version():
            self.version = self.version or read_version()
            return self.version
        self._set(layout, 'current_version', current_version)
        self._set(turn, 'more_frames', lambda _adb: [drag.raw_frame(self._capture()) for _ in range(turn.MORE_FRAMES)])
        return self

    def close(self):
        while self.undo:
            setattr(*self.undo.pop())
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.pool.close()

    # ---- the frames ---------------------------------------------------------------------------------------------------------------
    def _capture(self, _adb=None, _deadline=None):
        if self.gate is not None:
            if self.gate == 'early':
                raise GateReached
            raw, self.gate = self.gate, b''
            if not raw:   # drag.send_once wants a fresh gate capture only when this one was too old
                raise drag.GuardRefusal(f'Capture age exceeds {drag.MAX_CAPTURE_AGE:.1f} s: the frame was too old when the checks ended. Capture again. No touch')
            self.clock.captured()
            return raw
        if not self.frames:
            raise FramesNeeded
        return self.frames.pop(0)

    def _beside(self, frame):
        """The readings of the gate check that need only the planning frame, while the search runs in its own process. The check itself comes after the search, because it judges the path; it then finds
        these answers in the memory. A fault here changes nothing: the check reads again."""
        small = turn.embed_board(drag.board(frame))   # turn.ordinary reads the board alone
        for call in (lambda: special_cells.inspect(frame), lambda: special_cells.inspect(small), lambda: marks.analyse(frame), lambda: marks.analyse(small), lambda: state_kinds.recognise(frame),
                     lambda: state_kinds.blocked_cells(frame), lambda: marks.find_bloodbath(frame), lambda: symbol_runes.monochrome_board(frame)):
            with contextlib.suppress(Exception):
                call()

    # ---- the two uses of the tools -------------------------------------------------------------------------------------------------
    def plan(self, folder, name, options, frames, on_plan, owner_cells=None, until=None):
        """spin_one.run on FRAMES (raw bytes; the first is the reference, the others are further captures of the same board). ON_PLAN(call) runs in the place of
        drag.execute_plan and returns its code. Returns (exit code, printed text). turn.Stop, ValueError and FramesNeeded go to the caller.
        OWNER_CELLS (work order 161): the runes that the owner set in the app, {(column, row): (letter, touch)}, for this one plan. Without them the call is the one of before.
        UNTIL (work order 166): the time of the service at which the last search of a climb must have ended (spin_one.SEARCH_UNTIL). core.py gives both BY NAME: each of the two orders had made its own the
        sixth parameter, and one in the place of the other is no error at the call."""
        if until is not None and not isinstance(until, (int, float)) or owner_cells is not None and not isinstance(owner_cells, dict):
            raise TypeError(f'Seam.plan: owner_cells is a dict of cells and until a time, not {type(owner_cells).__name__} and {type(until).__name__}')
        self.frames, self.gate, self.version = list(frames), None, None
        self.notes.clear()
        out, before = io.StringIO(), (drag.execute_plan, spin_one.time, drag.time, spin_one.SEARCH_UNTIL)

        def execute_plan(adb, run, ref, plan, path, reference, **kw):
            return on_plan(dict(adb=adb, run=run, ref=ref, plan=plan, path=path, reference=reference, **kw))
        drag.execute_plan = execute_plan
        spin_one.time = drag.time = PlanClock(self.service_clock)   # one clock: spin_one sets the end of the plan, drag counts the time that is left
        spin_one.SEARCH_UNTIL = until
        self.pool.beside = lambda: self._beside(drag.raw_frame(frames[0]))
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = spin_one.run(folder, name, list(options), **(dict(owner_cells=dict(owner_cells)) if owner_cells else {}))
        finally:
            drag.execute_plan, spin_one.time, drag.time, spin_one.SEARCH_UNTIL = before
            self.pool.beside = None
            self.frames = []
        return code, out.getvalue()

    def execute(self, call, raw, start, stamp, run=None, same=False):
        """The real drag.execute_plan of the planned CALL with the live frame RAW (None: the early check, which ends at the live capture).
        Returns ('go', age in seconds) or ('refused', text).

        drag.py judges the planning frame (PreTouch.preflight) BEFORE it takes the live capture, so that this time is not in the age of the capture. Here the early check has done it:
        the confirm goes on with a copy of that PreTouch, and judges the live frame (veto). When a saved answer changed since then, the planning frame is judged again.

        SAME: the live frame has the pixels of the planning frame wherever PreTouch.veto reads the board (gate_area.py), and that check has passed on the planning frame. Then its answer is used again; the
        rest of execute_plan runs on the live frame as always: the comparison of the boards, the selection prompt, the mark of a portrait start, the age, the end of the plan. `reused` says that it was so;
        with a changed answer file it is not."""
        call = dict(call)
        call.pop('passed', None)
        self.reused, self.version = False, None
        outline = call.pop('outline', None)     # of spin_one.run, which has ended at the confirm: the reader must read a board with an outline as it did for the plan
        # Work order 138, point 8 (review 127 round 2): the declared sticky cells of the move, {cell: colour}. spin_one.run sets special_cells.STICKY_DECLARED for its move and clears it at its end,
        # and PreTouch reads it when it is made. A confirm makes a new PreTouch when an answer file changed since the plan: without the cells it judged a sticky board as one without them.
        sticky = call.pop('sticky', None)
        # Work order 161: the runes that the owner set for this plan, in the same way: spin_one.run holds them in special_cells.OWNER_CELLS for the time of its move, and PreTouch reads them when it is made
        # (the early check, and a confirm after a change of an answer file).
        owner = call.pop('owner_cells', None)
        early, kept = raw is None, call.pop('kept', None)
        if run is not None:
            call['run'] = run
        self.gate, self.clock = 'early' if early else raw, FrameClock(start, stamp, self.service_clock)
        args = [call.pop(k) for k in ('adb', 'run', 'ref', 'plan', 'path', 'reference')]
        out, before, make = io.StringIO(), drag.time, special_cells.PreTouch
        self.kept, files = None, self.answers.files(Path(known_states.REVIEW)) if early or kept else None   # before the check: a change during it counts

        def pre_touch(*a, **kw):
            if kept is not None and kept['made'] == (a, kw) and kept['files'] == files:
                pre = self._again(kept['pre'])
                if same:
                    self.reused, pre.veto = True, pre._buoy
                return pre
            pre = make(*a, **kw)
            self.kept = dict(made=(a, kw), pre=pre, files=files)
            return pre
        drag.time, special_cells.PreTouch, declared, owned = self.clock, pre_touch, special_cells.STICKY_DECLARED, special_cells.OWNER_CELLS
        if sticky is not None:
            special_cells.STICKY_DECLARED = dict(sticky)
        special_cells.OWNER_CELLS = dict(owner) if owner else None   # always set: a live frame of a plan without set cells is judged without them, whatever stood there
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), special_cells.outline_scope(outline):
                self.execute_plan(*args, **call)
        except (Go, GateReached):
            return 'go', self.service_clock.monotonic() - start
        finally:
            drag.time, special_cells.PreTouch, self.gate, special_cells.STICKY_DECLARED, special_cells.OWNER_CELLS = before, make, None, declared, owned
        text = out.getvalue().strip()
        return 'refused', text.removeprefix('Refused before touch. ').split(' Inspect the phone.')[0] or 'the gate refused without a text'

    @staticmethod
    def _again(pre):
        """A copy of PRE as it was after its preflight: each live frame is judged with what the planning frame gave, never with what another live frame gave."""
        out = copy.copy(pre)
        for name, value in vars(pre).items():
            if isinstance(value, (set, dict, list)):
                setattr(out, name, copy.deepcopy(value))
        if pre.rules is not None:
            out.rules = copy.copy(pre.rules)
            out.rules._notify = out._note
        out.preflight = lambda: None
        return out


def warm_up():
    """Load what the first request would load: the OCR engine, the galleries, the saved answers, one reading."""
    import screen
    turn.atlas()
    blank = np.zeros((1170, 540, 3), np.uint8)
    blank[620:1070] = np.random.default_rng(1).integers(0, 255, (450, 540, 3), np.uint8)
    for call in (lambda: special_cells.inspect(blank), lambda: turn.enhanced_marks(blank), lambda: turn.info_marks(blank), lambda: turn.shield_marks(blank), lambda: known_states.KnownStates(known_states.REVIEW),
                 lambda: board_answers.recent(board=list(np.zeros((30, 90, 90, 3), np.uint8)), similar=lambda *_: False)):
        try:
            call()
        except (ValueError, OSError, turn.Stop, cv2.error):
            pass   # the picture is noise: only the loading counts
    reader = screen.engine()
    turn.scan(np.zeros((1170, 540, 3), np.uint8), reader)
    return reader
