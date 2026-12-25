#!/usr/bin/env python
"""A stand-in for the adb executable: an interactive fake phone that lives across processes (work order 69).

Every tool of the phone skill starts it instead of `adb` while the environment variable TOS_FAKE_SESSION is set (see adb_seam.py). It
NEVER starts the real adb and never reaches a device. The state lives in the folder TOS_FAKE_STATE (made by `fake_session.py start`):
the recorded scenes (session.json), the position in the recording (state.json), the touch log (touch.jsonl), the call log (adb.jsonl)
and a lock, so that two commands cannot interleave.

Answers (what fake_device.py answers in the replay rig, plus the forms that the shell tools use):
  devices, get-state, get-serialno, get-devpath, wait-for-device, start-server
  shell dumpsys power | window | window displays | battery | `window | grep mCurrentFocus`; shell wm size
  exec-out screencap -p            the PNG (1080x2340) of the frame that the phone shows now
  exec-out screenrecord ... raw-frames ...   the raw 540x1170 RGB frame (the gate capture and the post-release samples included)
  shell screenrecord [opts] /sdcard/X.mp4    a no-op that leaves a small file; pull and rm work on those files
  shell input tap | swipe | keyevent | text  logged; a tap on the recorded button of a result or dialog moves on; refused after the end
  shell MaaTouch (and the device-side pacer loop, and the pacer self-test)   the touch stream: d, m, u lines are logged
  fake-note NAME, fake-mark NAME   calls of the tools themselves (see adb_seam.py), not of a real adb
Anything else is refused with a clear line (exit 1) and logged: the fake phone never answers a question it was not built for.

THE RECORDING CANNOT SHOW ANOTHER OUTCOME. A drag moves the phone to the post-release frame of the recorded turn and then to the next
recorded planning frame, WHATEVER route was sent. A tap elsewhere changes nothing. When the recording ends, screencap shows the last
frame and every input is refused.
"""
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

RAW_W, RAW_H = 540, 1170
RAW_BYTES = RAW_W * RAW_H * 3
NATIVE = (1080, 2340)
TAP_TOLERANCE = 60             # a tap within this many pixels (each axis) of the recorded point counts as that button (review 69: a live button is often small)
POST_IDLE_S = 8.0              # a post-release window that nobody ends by `drag-end` is over after this many idle seconds
BLOCK_S = float(os.environ.get('TOS_FAKE_BLOCK_S') or 60)   # a capture that the live window never got back (a recorded exit 3) hangs this long
MAATOUCH_MARK = 'com.shxyke.MaaTouch.App'
PACER_MARK = '{ t=0; while'
SINK_MARK = 'date +%s%N'
SERIAL = 'FAKE0001'
NOTE = ('FAKE PHONE: this is a recording, not a phone. A drag moves to the post-release frame of the recorded turn and then to the next '
        'recorded planning frame, WHATEVER route you send (the recording cannot show another outcome). A tap elsewhere changes nothing. '
        'When the recording ends, every input is refused.')


class Refusal(Exception):
    """The fake phone refuses a call. The message is printed, exit 1."""


class Lock:
    """One lock for the state folder: an exclusive file. Held only while the state is read and written, never while a stream is open."""
    def __init__(self, path, timeout=30.0, stale=60.0):
        self.path, self.timeout, self.stale, self.fd = Path(path), timeout, stale, None

    def __enter__(self):
        end = time.monotonic() + self.timeout
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, str(os.getpid()).encode())
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > self.stale:
                        self.path.unlink()
                        continue
                except OSError:   # the holder has it open (Windows) or it just went: look again after a short wait, never a busy loop
                    time.sleep(0.01)
                    continue
                if time.monotonic() > end:
                    raise Refusal(f'the state lock {self.path} stayed busy for {self.timeout:g} s')
                time.sleep(0.01)

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            try:
                if self.path.read_text() == str(os.getpid()):   # only our own lock: a waiter may have broken an old one and made its own
                    self.path.unlink()
            except OSError:
                pass


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + f'.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)


def append_line(path, record):
    with open(path, 'a', encoding='utf-8') as out:
        out.write(json.dumps(record, ensure_ascii=False) + '\n')


class Out:
    """What a call answers: bytes now, a frame to convert (after the lock is released), a stream to serve, or a hang."""
    def __init__(self, kind, payload=b''):
        self.kind, self.payload = kind, payload


class Phone:
    def __init__(self, folder, session, state):
        self.folder, self.session, self.st = Path(folder), session, state
        self.result, self.note = 'ok', ''
        self.notice = ''   # a line for the operator on stderr (an upscaled picture)

    # ---- position -------------------------------------------------------------------------------------------------------
    @property
    def scenes(self):
        return self.session['scenes']

    @property
    def taps(self):
        return self.session['taps']

    def in_scenes(self):
        return self.st['step'] < len(self.scenes)

    def scene(self):
        return self.scenes[self.st['step']] if self.in_scenes() else None

    def scene_name(self):
        scene = self.scene()
        if scene:
            return scene['name']
        return 'end' if self.ended() else 'tail'

    def ended(self):
        return not self.in_scenes() and self.st['tap'] >= len(self.taps)

    def advance(self, why=''):
        """The drag of this scene is over: the phone shows the next recorded planning frame (or the end screens)."""
        self.st['step'] += 1
        self.st['phase'] = 'pre'
        self.st['post_n'] = 0
        self.note = (self.note + ' ' + why).strip()

    def current_frame(self):
        scene = self.scene()
        if scene is not None:
            phase = self.st['phase']
            source = {'pre': scene['pre'], 'gate': scene.get('gate') or scene['pre'], 'down': scene.get('gate') or scene['pre'],
                      'post': scene.get('post') or scene['pre']}[phase]
            return source
        k = self.st['tap']
        if k == 0:
            return self.session['tail_view']
        return self.taps[k - 1]['after']

    def refuse_if_ended(self, what):
        if self.ended():
            raise Refusal(f'the recording has ended (the last frame is {Path(self.current_frame()).name}). {what} is refused: no input is possible. '
                          'Stop and report; nothing more can be played.')

    # ---- the calls ------------------------------------------------------------------------------------------------------
    def dispatch(self, args):
        if not args:
            raise Refusal('no adb command given')
        cmd, rest = args[0], args[1:]
        if cmd == 'fake-note':
            self.note = 'tool run: ' + ' '.join(rest)
            return Out('note')
        if cmd == 'fake-mark':
            return self.mark(rest[0] if rest else '')
        if cmd == 'devices':
            return Out('bytes', f'List of devices attached\n{SERIAL}\tdevice\n\n'.encode())
        if cmd == 'get-state':
            return Out('bytes', b'device\n')
        if cmd == 'get-serialno':
            return Out('bytes', f'{SERIAL}\n'.encode())
        if cmd == 'get-devpath':
            return Out('bytes', b'usb:1-1\n')
        if cmd in ('wait-for-device', 'start-server'):
            return Out('bytes', b'')
        if cmd in ('shell', 'exec-out'):
            return self.shell(' '.join(rest))
        if cmd == 'pull':
            return self.pull(rest)
        raise Refusal(f'the fake phone has no answer for `adb {cmd} ...` (a recording answers only what the tools of the skill ask; '
                      'connect, kill-server, push, install and the like are not part of it)')

    def shell(self, text):
        text = ' '.join(text.split())
        if text == 'dumpsys power':
            return Out('bytes', b'  mWakefulness=Awake\n')
        if text == 'dumpsys window | grep mCurrentFocus':
            return Out('bytes', b'  mCurrentFocus=Window{1a2b3c u0 com.madhead.tos.zh/com.madhead.tos.MainActivity}\n')
        if text == 'dumpsys window displays':
            return Out('bytes', b'  Display: mDisplayId=0\n    init=1080x2340 440dpi cur=1080x2340 app=1080x2220 rng=1080x1010-2220x2150\n')
        if text == 'dumpsys battery':
            return Out('bytes', b'Current Battery Service state:\n  AC powered: false\n  USB powered: true\n  level: 80\n')
        if text == 'wm size':
            return Out('bytes', b'Physical size: 1080x2340\n')
        if text == 'screencap -p':
            return self.capture('png')
        if text.startswith('screenrecord'):
            if 'raw-frames' in text and 'mktemp' not in text:
                return self.capture('raw')
            return self.screenrecord(text)
        if 'screenrecord --size' in text and 'raw-frames' in text and 'mktemp' not in text:
            return self.capture('raw')
        if 'mktemp' in text or text.startswith('screencap'):
            raise Refusal('the fake phone does not replay the PNG observer, the native board digest or the compact recorder sample '
                          '(set TOS_DRAG_OBSERVER=raw; `fake_session.py start` prints it)')
        m = re.fullmatch(r'input (?:touchscreen )?(tap|swipe|keyevent|text|press|roll|draganddrop)(?: (.*))?', text)
        if m:
            return self.send_input(m[1], (m[2] or '').split())
        if SINK_MARK in text and text.startswith(PACER_MARK):   # the pacer self-test: no MaaTouch, no touch
            self.note = 'pacer self-test'
            return Out('stream', 'sink')
        if MAATOUCH_MARK in text or text.startswith(PACER_MARK):
            self.refuse_if_ended('Opening the touch stream')
            self.note = 'touch stream opened' + (' (device schedule)' if PACER_MARK in text else '')
            return Out('stream', 'pacer' if text.startswith(PACER_MARK) else 'maatouch')
        m = re.fullmatch(r'rm(?: -\w+)* (\S+)', text)
        if m:
            target = self.device_path(m[1])
            if target.is_file():
                target.unlink()
            return Out('bytes', b'')
        raise Refusal(f'the fake phone has no answer for the adb shell command {text[:120]!r}')

    def device_path(self, remote):
        if '..' in remote.split('/') or not remote.startswith('/'):
            raise Refusal(f'the fake phone takes only absolute device paths, not {remote!r}')
        return self.folder / 'device-fs' / remote.lstrip('/')

    def screenrecord(self, text):
        paths = [w for w in text.split()[1:] if w.startswith('/')]
        if not paths:
            raise Refusal('screenrecord on the fake phone needs a device path such as /sdcard/x.mp4 (it records nothing)')
        target = self.device_path(paths[-1])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'FAKE-SCREENRECORD: no video was recorded; the phone is a recording.\n')
        self.note = f'screenrecord is a no-op, left {paths[-1]}'
        return Out('bytes', b'')

    def pull(self, rest):
        if not rest or len(rest) > 2:
            raise Refusal('usage: adb pull REMOTE [LOCAL]')
        source = self.device_path(rest[0])
        if not source.is_file():
            raise Refusal(f"adb: error: failed to stat remote object '{rest[0]}': No such file or directory")
        dest = Path(rest[1] if len(rest) == 2 else Path(rest[0]).name)
        if dest.is_dir():
            dest = dest / source.name
        dest.write_bytes(source.read_bytes())
        return Out('bytes', f'{rest[0]}: 1 file pulled, 0 skipped.\n'.encode())

    # ---- frames ---------------------------------------------------------------------------------------------------------
    def capture(self, form):
        st = self.st
        if st['phase'] == 'post' and (form == 'png' or time.time() - st.get('post_t', 0) > POST_IDLE_S):
            self.advance('the post-release window ended')
        scene = self.scene()
        if st['phase'] == 'post':
            st['post_n'] += 1
            st['post_t'] = time.time()
            if scene.get('post_mode') == 'ends' and st['post_n'] > 1:
                self.note = 'recorded exit 3: the board never settled; this capture hangs like the live window'
                return Out('block')
        self.note = f'{self.scene_name()} {st["phase"]}'
        source = self.current_frame()
        if form == 'png' and st['phase'] == 'pre' and scene is not None and scene.get('pre_full'):
            source = scene['pre_full']   # the full native capture of that moment that the recording holds
            self.note += f' (full capture of that moment: {Path(source).name})'
        elif form == 'png' and not is_native_png(source):
            self.note += f' (upscaled from {Path(source).name}: the recording has no full capture of this moment)'
            self.notice = f'this picture is UPSCALED from the saved {Path(source).name} (the recording has no full 1080x2340 capture of this moment): it is blurrier than a live capture'
        return Out('frame-' + form, source)

    # ---- drags (marks of the tools, and the stream lines) -----------------------------------------------------------------
    def mark(self, name):
        st = self.st
        if name == 'drag-begin':
            if st['phase'] == 'post':
                self.advance('the drag before had no end mark')
            if self.in_scenes() and st['phase'] == 'pre':
                st['phase'] = 'gate'
            self.note = f'drag begins at {self.scene_name()}'
        elif name == 'drag-end':
            if st['phase'] == 'gate':
                st['phase'] = 'pre'
                self.note = 'drag ended before touch-down (refused by a guard): the scene stays'
            elif st['phase'] in ('down', 'post'):
                self.advance('drag over: next recorded planning frame')
            else:
                self.note = 'drag-end with no drag'
        else:
            raise Refusal(f'unknown mark {name!r}')
        return Out('bytes', b'')

    def touch(self, kind, x=0, y=0, src='stream'):
        """A d, m or u line of the touch stream (called with the lock held for d and u)."""
        st = self.st
        if kind == 'd':
            if st['phase'] == 'post':
                self.advance('the drag before had no end mark')
            self.refuse_if_ended('A touch-down')
            st['phase'] = 'down'
        elif kind == 'u' and st['phase'] == 'down':
            st['phase'] = 'post'
            st['post_n'] = 0
            st['post_t'] = time.time()
        record = dict(t=time.time(), kind=kind, x=x, y=y, step=st['step'], scene=self.scene_name(), src=src)
        append_line(self.folder / 'touch.jsonl', record)
        return record

    # ---- input ----------------------------------------------------------------------------------------------------------
    def send_input(self, kind, nums):
        self.refuse_if_ended(f'`input {kind}`')
        st = self.st
        coords = [int(n) for n in nums if re.fullmatch(r'-?\d+', n)]
        record = dict(t=time.time(), kind=kind, args=nums, step=st['step'], scene=self.scene_name(), src='input')
        if kind == 'tap' and len(coords) >= 2:
            record['x'], record['y'] = coords[:2]
        append_line(self.folder / 'touch.jsonl', record)
        if st['phase'] == 'post':
            self.advance('an input ended the post-release window')
        if kind == 'tap' and len(coords) >= 2 and not self.in_scenes():
            tap = self.taps[st['tap']]
            if abs(coords[0] - tap['x']) <= TAP_TOLERANCE and abs(coords[1] - tap['y']) <= TAP_TOLERANCE:
                st['tap'] += 1
                self.note = f'tap {coords[0]},{coords[1]} hit the recorded button "{tap["label"]}" ({tap["x"]},{tap["y"]}): the next recorded screen'
                return Out('bytes', b'')
        self.result = 'noeffect'
        self.note = f'`input {kind} {" ".join(nums)}` is logged and changes nothing (no recorded scene for it here)'
        return Out('bytes', b'')


# ---- frames out ------------------------------------------------------------------------------------------------------------------
def cache_path(folder, source, form):
    stat = Path(source).stat()
    key = hashlib.sha1(f'{Path(source).resolve()}|{stat.st_size}|{stat.st_mtime_ns}'.encode()).hexdigest()[:20]
    return Path(folder) / 'cache' / f'{key}.{form}'


def cached(folder, source, form, build):
    target = cache_path(folder, source, form)
    if target.is_file():
        return target.read_bytes()
    data = build()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + f'.{os.getpid()}.tmp')
    tmp.write_bytes(data)
    os.replace(tmp, target)
    return data


def raw_of(folder, source):
    """540x1170 RGB bytes of a recorded frame (a .raw file as it is, a PNG reduced like status.small_frame)."""
    path = Path(source)
    if path.suffix.lower() == '.raw':
        data = path.read_bytes()
        if len(data) != RAW_BYTES:
            raise Refusal(f'{path.name}: expected {RAW_BYTES} raw RGB bytes, got {len(data)}')
        return data

    def build():
        import cv2
        import numpy as np
        image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise Refusal(f'cannot decode {path}')
        if image.shape != (RAW_H, RAW_W, 3):   # never refuse a capture because of the stored size
            image = cv2.resize(image, (RAW_W, RAW_H), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()
    return cached(folder, path, 'raw', build)


def is_native_png(source):
    """True for a PNG file whose header says 1080x2340."""
    import struct
    path = Path(source)
    if path.suffix.lower() != '.png':
        return False
    with open(path, 'rb') as f:
        head = f.read(24)
    return head.startswith(b'\x89PNG\r\n\x1a\n') and head[16:24] == struct.pack('>II', *NATIVE)


def png_of(folder, source):
    """A native 1080x2340 PNG of a recorded frame: a native PNG as it is; any other frame (a raw frame, a 540x1170 reference PNG) enlarged.
    A capture is never refused because of the stored size."""
    path = Path(source)
    if is_native_png(path):
        return path.read_bytes()

    def build():
        import cv2
        import numpy as np
        rgb = np.frombuffer(raw_of(folder, path), np.uint8).reshape(RAW_H, RAW_W, 3)   # for a PNG that is not native this reads it and reduces it first
        tools = str(Path(__file__).resolve().parents[4] / 'phone' / 'tools')
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import native_frame   # work order 134: the fake phone shows the same pixels on every machine
        big = native_frame.to_native(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), NATIVE)
        ok, png = cv2.imencode('.png', big, [cv2.IMWRITE_PNG_COMPRESSION, 3])
        if not ok:
            raise Refusal('cannot encode the frame as PNG')
        return png.tobytes()
    return cached(folder, path, 'png', build)


def say(text):
    sys.stderr.write(text + '\n')
    sys.stderr.flush()


# ---- the touch stream --------------------------------------------------------------------------------------------------------------
def serve_stream(folder, mode):
    """The MaaTouch stream (or the device-side pacer loop in front of it, or the pacer self-test). Lines: d/m/u/c, and `s<seconds>` in
    pacer mode. The header is what MaaTouch prints; after it nothing is printed (a byte on stdout is a protocol warning for drag.py)."""
    out, inp = sys.stdout.buffer, sys.stdin.buffer
    if mode == 'sink':   # the pacer self-test: every line comes back with the phone's clock, nothing is touched
        for raw in iter(inp.readline, b''):
            line = raw.decode('ascii', 'replace').strip()
            if not line:
                continue
            if line[0] == 's':
                time.sleep(float(line[1:]))
                continue
            out.write(f'{line} {time.time_ns()}\n'.encode())
            out.flush()
        return 0
    out.write(b'^ 10 1080 2340 255\n$ 4242\n')
    out.flush()
    down = False
    where = dict(step=-1, scene='')   # the scene of the last touch-down (a move line needs no state read: no race with a writer)
    for raw in iter(inp.readline, b''):
        line = raw.decode('ascii', 'replace').strip()
        if not line:
            continue
        if mode == 'pacer' and line[0] == 's':
            time.sleep(float(line[1:]))
            continue
        parts = line.split()
        kind = parts[0]
        if kind == 'c':
            continue
        if kind not in ('d', 'm', 'u'):
            say(f'FAKE PHONE: the touch stream got an unknown line {line!r}')
            return 1
        x, y = (int(parts[2]), int(parts[3])) if kind in ('d', 'm') and len(parts) >= 4 else (0, 0)
        try:
            if kind == 'm':
                append_line(Path(folder) / 'touch.jsonl', dict(t=time.time(), kind='m', x=x, y=y, step=where['step'], scene=where['scene'], src='stream'))
            else:
                with Lock(Path(folder) / 'lock'):
                    phone = Phone(folder, read_json(Path(folder) / 'session.json'), read_json(Path(folder) / 'state.json'))
                    phone.touch(kind, x, y)
                    if kind == 'd':
                        where.update(step=phone.st['step'], scene=phone.scene_name())
                    phone.st['scene'] = phone.scene_name()
                    write_json(Path(folder) / 'state.json', phone.st)
        except Refusal as error:
            say(f'FAKE PHONE: {error}')
            return 1
        down = kind == 'd' or (down and kind != 'u')
    if mode == 'pacer' and down:   # the phone's loop releases a contact that is still down when its input ends
        with Lock(Path(folder) / 'lock'):
            phone = Phone(folder, read_json(Path(folder) / 'session.json'), read_json(Path(folder) / 'state.json'))
            phone.touch('u')
            write_json(Path(folder) / 'state.json', phone.st)
    return 0


# ---- main --------------------------------------------------------------------------------------------------------------------------
def kind_of(args):
    text = ' '.join(args)
    if args[:1] == ['fake-note']:
        return 'note'
    if args[:1] == ['fake-mark']:
        return 'mark'
    if 'screencap -p' in text:
        return 'capture-png'
    if 'raw-frames' in text:
        return 'capture-raw'
    if 'dumpsys' in text or 'wm size' in text or args[:1] in (['devices'], ['get-state'], ['get-serialno'], ['get-devpath']):
        return 'query'
    if ' input ' in ' ' + text:
        return 'input'
    if MAATOUCH_MARK in text or PACER_MARK in text:
        return 'stream'
    if 'screenrecord' in text:
        return 'screenrecord'
    return 'other'


def main(argv):
    folder = os.environ.get('TOS_FAKE_STATE', '').strip()
    if not folder or not (Path(folder) / 'session.json').is_file():
        say('FAKE PHONE: TOS_FAKE_STATE does not name a prepared state folder. Run `fake_session.py start SESSION --battle N --state DIR` '
            'and export the lines that it prints. This launcher never starts the real adb.')
        return 2
    folder = Path(folder)
    args = list(argv)
    pinned = None
    while args and args[0] in ('-s', '-d', '-e', '-t'):
        if args[0] in ('-s', '-t') and len(args) > 1:
            pinned = args[1] if args[0] == '-s' else pinned
            args = args[2:]
        else:
            args = args[1:]
    body = list(args)
    out = None
    error = None
    frame = None
    with Lock(folder / 'lock'):
        session = read_json(folder / 'session.json')
        state = read_json(folder / 'state.json')
        phone = Phone(folder, session, state)
        step_before = state['step']
        first = not state.get('noted') and args[:1] not in (['fake-note'], ['fake-mark'])
        try:
            if pinned is not None and pinned != SERIAL:
                raise Refusal(f'adb was pinned to {pinned!r}; the fake phone is {SERIAL!r}')
            out = phone.dispatch(args)
        except Refusal as refusal:
            error = str(refusal)
            phone.result = 'refused'
            phone.note = error
        state['noted'] = state.get('noted') or first
        state['scene'] = phone.scene_name()
        write_json(folder / 'state.json', state)
        event = dict(t=time.time(), ev='adb', cmd=os.environ.get('TOS_FAKE_CMD') or None, argv=body[:8] if len(' '.join(body)) < 300 else body[:2] + ['...'],
                     kind=kind_of(body), result=phone.result,
                     step=state['step'] if kind_of(body).startswith('capture') else step_before, scene=phone.scene_name(), phase=state['phase'],
                     note=phone.note, pid=os.getpid())
        if error is None and out is not None and out.kind.startswith('frame-'):
            event['frame'] = Path(out.payload).name
        append_line(folder / 'adb.jsonl', event)
    if first:
        say(NOTE)
    if phone.notice and error is None:
        say('FAKE PHONE: ' + phone.notice)
    elif not os.environ.get('TOS_FAKE_CMD') and args[:1] not in (['fake-note'], ['fake-mark']):
        say(f'FAKE PHONE: recorded battle {session["session"]}, not a real phone.')   # review 69 M1: a raw adb says it on EVERY call
    if error is not None:
        say(f'FAKE PHONE: {error}')
        return 1
    if out.kind == 'bytes':
        sys.stdout.buffer.write(out.payload)
        sys.stdout.buffer.flush()
    elif out.kind == 'note':
        pass
    elif out.kind in ('frame-raw', 'frame-png'):
        try:
            data = raw_of(folder, out.payload) if out.kind == 'frame-raw' else png_of(folder, out.payload)
        except Refusal as refusal:
            say(f'FAKE PHONE: {refusal}')
            return 1
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    elif out.kind == 'block':
        time.sleep(BLOCK_S)
        say('FAKE PHONE: the capture of a recorded exit-3 window was never answered (as live).')
        return 1
    elif out.kind == 'stream':
        return serve_stream(folder, out.payload)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        sys.exit(1)
    except Refusal as refusal:
        say(f'FAKE PHONE: {refusal}')
        sys.exit(1)
