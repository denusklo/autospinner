"""Offline checks of drag.py and spin.sh through their command lines: a made-up board, a made-up device, a fake clock. test_tolerant_gate.py uses touch_case with recorded frames."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
from shutil import which
import struct
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
import drag


import special_cells
# This script uses synthetic frames and forbids external commands; the special-cell check has its own tests.
_real_pretouch = special_cells.PreTouch
special_cells.PreTouch = lambda path, **kw: _real_pretouch(path, **kw, inspector=lambda frame, timeout=10: None)

DISPLAY = b'Display: mDisplayId=0\r\n  init=1080x2340 440dpi cur=1080x2340 app=1080x2200\r\n'
RAW_COMMAND = ("sh -c 'echo $$; exec screenrecord --size 540x1170 --output-format=raw-frames --time-limit 1 - 2>/dev/null' | "
               "{ read -r recorder; head -c 1895400; kill -INT $recorder; } 2>/dev/null")
ADB = ['adb', '-s', 'offline-only']
PROBE = json.loads((Path(__file__).parent / 'fixtures/maatouch-probe-20261203.json').read_bytes())


def cli(args, expected, message):
    output = io.StringIO()
    with patch.object(drag.sp, 'Popen', side_effect=AssertionError('Unexpected external command')):
        try:
            with redirect_stdout(output), redirect_stderr(output):
                code = drag.main(args)
            text = output.getvalue().strip()
        except ValueError as error:
            code, text = 1, str(error)
    if code != expected or message not in text:
        raise AssertionError((args, code, text))


def fast_reference(ref, run):
    # Synthetic recorder payload. No archived screencap is a live raw reference.
    frame = cv2.resize(cv2.imread(str(ref)), (540, 1170), interpolation=cv2.INTER_NEAREST)
    raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
    source, png = run / 'reference.raw', run / 'reference.png'
    with patch.dict(os.environ, TOS_SERIAL=ADB[-1]), patch.object(drag, 'device_ready'), \
         patch.object(drag.sp, 'check_output') as read, patch.object(drag, 'take_frame', read):
        for output in (source, png):
            read.side_effect = [DISPLAY, raw]
            cli(['--capture-ref', output], 0, '')
            assert [c.args[0] for c in read.call_args_list] == [ADB + ['shell', 'dumpsys window displays'], ADB + ['exec-out', RAW_COMMAND]]
            read.reset_mock()
        for payload in (raw[:-1], raw + b'x', bytes(len(raw))):
            read.side_effect = [DISPLAY, payload]
            invalid = run / 'invalid.raw'
            cli(['--capture-ref', invalid], 1, 'raw RGB bytes' if len(payload) != len(raw) else 'Black reference')
            assert not invalid.exists()
        for geometry in (b'', DISPLAY.replace(b'cur=1080x2340', b'cur=2340x1080') + DISPLAY.replace(b'Id=0', b'Id=1')):
            read.side_effect = [geometry]
            cli(['--capture-ref', invalid], 1, 'Expected a current 1080x2340 primary display')
    assert source.read_bytes() == raw and (cv2.imread(str(png)) == frame).all()
    cli(['--gate-test', source, png], 0, 'accept')
    cli(['--gate-test', source, ref], 1, 'Capture sizes differ')
    return source, png


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        assert seconds >= 0
        self.now += seconds

    def time_ns(self):
        return 123

    @contextmanager
    def png_worker(self, max_workers):
        # Model a capture at submission. Its bytes or error arrive after the simulated transfer.
        assert max_workers in (1, 2)
        def submit(fn, *args):
            start = self.now; future = Mock()
            try:
                future.result.return_value = fn(*args)
            except (ValueError, subprocess.SubprocessError) as exc:
                future.result.side_effect = exc
            end, self.now = self.now, start
            future.done.side_effect = lambda: self.now >= end
            return future
        yield Mock(submit=submit)


def flip(raw, x, y):
    result = bytearray(raw)
    result[3 * (y * 540 + x)] ^= 1
    return bytes(result)


def replace_cell(raw, dst, source=None):
    frame = np.frombuffer(raw, np.uint8).reshape(1170,540,3).copy()
    def tile(at):
        x,y=at
        return frame[620+90*y:710+90*y,90*x:90*x+90]
    cell=tile(dst)
    if source is None:  # Textured but unreadable monochrome pattern, not a rune.
        cell[:]=(((np.indices((90,90))[0]//12)%2)*170+30)[:,:,None]
    else:
        cell[:]=tile(source).copy()
    return frame.tobytes()


def touch_case(ref, run, expected, *, mode='stable', age=0.5, header='valid', stream_exit=137,
               fault=None, wait_timeouts=0, pre_fault=None, gate_kind='exact', audit_fault=None, archived_gate=None,
               compare_seconds=0.0, archived_post=None, path=((0,0),(1,0)), mask=(), wifi=False, png_seconds=0.8, solver_lines=()):
    """Run the production CLI, including observation. All device I/O and elapsed time are fake. SOLVER_LINES: these lines of a solver log are in the plan too (a hand-typed plan has the path alone)."""
    folder = Path(tempfile.mkdtemp(dir=run))
    plan = folder / 'plan.txt'
    plan.write_text('PATH='+' '.join(f'{x},{y}' for x,y in path)+'\n'+''.join(line+'\n' for line in (*solver_lines, '[TOS] DRY_RUN=1') if solver_lines), encoding='utf-8')
    raw = ref.read_bytes()
    masked = replace_cell(raw,(4,1))  # Large change in one off-path cell.
    gate_raw = {'exact': raw, 'animated': masked, 'mismatch': replace_cell(raw,(5,4),(1,0)), 'short': raw[:-1]}[gate_kind]
    if archived_gate is not None: gate_raw = archived_gate
    if gate_kind == 'animated': mask=((4,1),)
    cmd = [folder, ref, plan] + (['--animated',' '.join(f'{x},{y}' for x,y in mask)] if mask else [])
    post_source = raw if gate_kind == 'short' else gate_raw  # A short gate must stop before observation.
    a, b = replace_cell(post_source,(0,0),(2,0)), replace_cell(post_source,(1,0),(2,0))
    outside = flip(gate_raw, 0, 619)
    masked_only = raw if gate_kind == 'animated' else gate_raw
    clock, events, packets, samples = Clock(), [], [], []
    adb = ['adb', '-s', '192.0.2.1:5555'] if wifi else ADB
    pngs = {}

    def screencap(data, native_flicker=False):
        key = data, native_flicker
        if key not in pngs:
            full = cv2.resize(drag.raw_frame(data), (1080,2340), interpolation=cv2.INTER_NEAREST)
            if native_flicker:
                full[1240,0,0] ^= 1  # Too small to survive averaging. Still breaks native stability.
            ok, png = cv2.imencode('.png', full)
            assert ok
            pngs[key] = png.tobytes()
        return pngs[key]

    released_at = None
    proc = Mock(returncode=None)
    stream_header = PROBE['stream']['stdout'].encode()
    lines = io.BytesIO(stream_header if header == 'valid' else stream_header.splitlines(keepends=True)[0])
    stop_read = Event()

    def start(args, **kw):
        assert args == adb + ['shell', drag.MAATOUCH] and kw['bufsize'] == 0
        events.append('start')
        return proc

    def read(size):
        if header == 'silent':
            stop_read.wait(2)
            return b''
        return lines.readline(size)

    def write(data):
        nonlocal released_at
        packets.append(data)
        if data.startswith(b'u'):
            assert data == b'u 0\nc\n'
            released_at = clock.now
        if chr(data[0]) == fault:
            raise BrokenPipeError('mock pipe error')
        return len(data)

    def wait(timeout):
        assert 0 < timeout <= 10
        events.append('wait')
        if events.count('wait') <= wait_timeouts:
            clock.sleep(timeout)
            raise subprocess.TimeoutExpired('mock MaaTouch', timeout)
        if mode == 'delayed-png' and released_at is not None:
            clock.sleep(.20)  # With the release wait, cleanup costs 0.50 s.
        proc.returncode = stream_exit
        events.append('reaped')
        stop_read.set()
        return proc.returncode

    proc.stdin.write.side_effect = write
    proc.stdout.readline.side_effect = read
    proc.stdin.close.side_effect = lambda: events.append('close')
    proc.wait.side_effect = wait
    proc.kill.side_effect = lambda: events.append('kill')

    def read_device(args, timeout):
        assert args[:3] == adb and timeout > 0
        if released_at is not None:
            assert events.index('close') < events.index('reaped')
            assert timeout <= released_at + drag.OBSERVE_MAX_SECONDS - clock.now + 1e-8
            state = mode
        else:
            phase = 'before-gate' if 'start' in events else 'before-stream'
            state = pre_fault[1] if pre_fault and phase == pre_fault[0] else 'ready'
        command = args[3:]
        if state == 'delayed-png' and command[0] == 'shell':
            clock.sleep(min(.03, timeout))  # Three calls per readiness check.
        if command == ['shell', 'dumpsys power']:
            return b'mWakefulness=Asleep' if state == 'asleep' else b'mWakefulness=Awake'
        if command == ['shell', 'dumpsys window | grep mCurrentFocus']:
            return b' other.app/' if state == 'background' else b' com.madhead.tos.zh/mock'
        if command == ['shell', 'dumpsys window displays']:
            return DISPLAY.replace(b'cur=1080x2340', b'cur=2340x1080') if state == 'rotated' else DISPLAY
        png_cmd = ['exec-out', 'screencap', '-p']
        if wifi and command == png_cmd and released_at is None:
            return screencap(a if mode == 'wrong-png-gate' else gate_raw)
        probe = command == ['exec-out', drag.BOARD_PROBE]
        if wifi and probe and released_at is None:
            return struct.pack('<IIII',1080,2340,1,1) + drag.png_board_digest(cv2.imdecode(np.frombuffer(screencap(gate_raw), np.uint8), cv2.IMREAD_COLOR))
        if wifi and released_at is not None:
            assert probe or command == png_cmd, args
        else:
            assert command == ['exec-out', RAW_COMMAND], args
        if released_at is None:
            events.append('gate'); clock.sleep(age); return gate_raw
        n = len(samples)
        samples.append(clock.now)
        duration = (0.05 if probe else png_seconds) if wifi else (1.5 if mode == 'slow-tail' and n == 1 else 0.12)
        if mode == 'timeout' or duration > timeout:
            clock.sleep(timeout)
            raise subprocess.TimeoutExpired('mock capture', timeout)
        if mode == 'late' and (not probe if wifi else n == 4):
            clock.sleep(timeout + 0.01)  # Otherwise stable, but the reply finishes too late.
        else:
            clock.sleep(duration)
        if wifi:
            data = {'short': a, 'native-flicker': a, 'stable': (gate_raw, b, a)[min(n, 2)],
                    'change-back': a if not n else gate_raw, 'masked-only': masked_only,
                    'unchanged': gate_raw, 'late': a, 'slow-png': a, 'mismatch-proof': a if probe else b,
                    'delayed-png': a if samples[-1] >= released_at + 1.50 else gate_raw}[mode]
            png = screencap(data, mode == 'native-flicker' and bool(n % 2))
            if probe:
                native = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
                rgba = cv2.cvtColor(native[1240:2140], cv2.COLOR_BGR2RGBA)
                return struct.pack('<IIII',1080,2340,1,1) + sha256(rgba).hexdigest().encode()
            return png[:-12] if mode == 'short' else png
        if archived_post is not None:
            return archived_post  # Repeat this independent saved frame after the mock release.
        if mode == 'stable':
            return (gate_raw, b, a)[min(n, 2)]
        if mode == 'change-back' or mode == 'slow-tail':
            return a if n < 2 else gate_raw
        if mode == 'unstable':
            return a if n % 2 else b
        if mode == 'masked-unstable':
            return flip(a, 360, 710) if n % 2 else a
        return {'unchanged': gate_raw, 'shimmer-only': raw, 'outside': outside, 'masked-only': masked_only, 'short': b'x',
                'black': bytes(len(raw)), 'late': a}[mode]

    log_count = 0
    real_open = Path.open

    def open_file(path, mode='r', *args, **kw):
        nonlocal log_count
        if path.name == 'actions.log' and mode == 'a':
            log_count += 1
            if audit_fault == 'log-unavailable' or (audit_fault, log_count) in [('initial-log', 1), ('age-log', 2), ('final-log', 3)]:
                raise OSError('mock actions.log error')
        if audit_fault == 'archive' and path.suffix == '.raw' and mode == 'xb':
            raise OSError('mock archive error')
        return real_open(path, mode, *args, **kw)

    compare = drag.compare_boards
    def timed_compare(*args):
        clock.sleep(compare_seconds); return compare(*args)
    out, err = io.StringIO(), io.StringIO()
    with patch.object(drag,'compare_boards',side_effect=timed_compare), patch.dict(os.environ, TOS_SERIAL=adb[-1], TOS_DRAG_OBSERVER='auto', TOS_DRAG_SCHEDULE='host'), patch.object(drag, 'time', clock), \
         patch.object(drag, 'ThreadPoolExecutor', clock.png_worker), \
         patch.object(drag, 'nonblocking_input'), patch.object(drag, 'require_quiet_pipe'), \
         patch.object(drag, 'HEADER_TIMEOUT', 0.05 if header == 'silent' else 5.0), \
         patch.object(drag.sp, 'Popen', side_effect=start) as popen, patch.object(drag.sp, 'check_output', side_effect=read_device), patch.object(drag, 'take_frame', read_device), \
         patch.object(drag.sp, 'run', side_effect=AssertionError('Unexpected extra process')) as extra, \
         patch.object(Path, 'open', open_file), redirect_stdout(out), redirect_stderr(err):
        code = drag.main(cmd)
    output = out.getvalue() + err.getvalue()
    assert code == expected, (code, expected, output, events, samples)
    assert 'AssertionError' not in output, output
    extra.assert_not_called()
    if pre_fault:
        reason = {'asleep': 'Phone is not awake', 'background': 'Game is not in the foreground',
                  'rotated': 'Expected a current 1080x2340 primary display'}[pre_fault[1]]
        assert reason in err.getvalue() and 'gate' not in events, (output, events)
    if pre_fault and pre_fault[0] == 'before-stream':
        popen.assert_not_called()
    else:
        popen.assert_called_once(); proc.stdout.close.assert_called_once()
        assert events.count('close') == 1 and events.count('wait') == (2 if wait_timeouts else 1)
    if wait_timeouts:
        assert events[:6] == ['start', 'gate', 'close', 'wait', 'kill', 'wait'], events
        if wait_timeouts == 2 or fault:
            assert not samples
        else:
            assert events[6:] == ['reaped'] and samples, (events, samples)
    if expected == 1:
        assert not packets and not samples
    else:
        x,y=path[0]
        assert packets[0] == f'd 0 {90+180*x} {1330+180*y} 100\nc\n'.encode() and packets[-1] == b'u 0\nc\n'
        assert all(re.fullmatch(rb'm 0 \d+ \d+ 100\nc\n', p) for p in packets[1:-1])
        assert len(packets) == 2 + {'d': 0, 'm': 1}.get(fault, 6 if wifi else 10), packets   # (the steps in one cell of the profile of the transport)
        if expected == 0:
            first_stable = 0 if archived_post is not None or mode == 'slow-png' else 2
            if mode == 'delayed-png':
                first_stable = next(i for i,t in enumerate(samples) if t >= released_at + 1.50)
            assert len(samples) >= 3 and samples[-1] - (samples[first_stable] + (0.05 if wifi else 0.12)) >= 1.0
        else:
            assert 'Inspect the phone. Never resend.' in err.getvalue()
        if mode != 'late':
            still = mode in ('unchanged', 'outside', 'masked-only', 'shimmer-only')   # a board that moves makes the window longer (work order 48)
            assert clock.now <= released_at + (drag.OBSERVE_SECONDS if still else drag.OBSERVE_MAX_SECONDS) + 1e-8
    audit_path = folder / 'actions.log'
    audit = audit_path.read_text(encoding='utf-8') if audit_path.exists() else ''
    if audit_fault != 'log-unavailable':
        assert f'exit={code} |' in audit, audit
        if wait_timeouts:
            assert 'stream_wait_timeout=True' in audit, audit
        if header == 'valid' and not pre_fault:
            assert f'capture_age_s={age+compare_seconds:.6f}' in audit and f'stream_exit={proc.returncode}' in audit
        if gate_kind == 'animated':
            assert '| animated=4,1 |' in audit
        if wifi:
            assert 'observer=png' in audit
    if header == 'valid' and not pre_fault and audit_fault != 'archive':
        assert (folder / 'drag-gate-123.raw').read_bytes() == gate_raw
    if expected == 0 and audit_fault != 'archive':
        assert (folder / 'drag-gate-123.post.raw').read_bytes() == (a if archived_post is None else archived_post)
    if audit_fault:
        assert 'Audit error:' in err.getvalue()
        assert ('Cannot record audit error' in output if audit_fault == 'log-unavailable' else 'Audit error:' in audit)


def closed_pipe_checks(ref, run):
    plan = run / 'pipe-plan.txt'
    plan.write_text('PATH=0,0 1,0\n', encoding='ascii')
    script_dir = Path(__file__).resolve().parent
    child = '''
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import drag, special_cells
_real = special_cells.PreTouch
special_cells.PreTouch = lambda path, **kw: _real(path, **kw, inspector=lambda frame, timeout=10: None)
code = int(sys.argv[2])
def fake_send(adb, path, reference, gate, attempt, animated, log, **kw):
    attempt.down = True
    attempt.confirmed = code == 0
with patch.object(drag, 'send_once', fake_send), patch.object(drag.sp, 'Popen', side_effect=AssertionError('no device')):
    sys.exit(drag.main(sys.argv[3:]))
'''
    for code in (0, 3):
        for unbuffered in (False, True):
            folder = Path(tempfile.mkdtemp(dir=run))
            reader, writer = os.pipe()
            os.close(reader)
            with os.fdopen(writer, 'wb') as sink:
                result = subprocess.run([sys.executable, '-B', *(['-u'] if unbuffered else []), '-c', child,
                                         str(script_dir), str(code), str(folder), str(ref.resolve()), str(plan)],
                                        stdout=sink if code == 0 else subprocess.PIPE,
                                        stderr=sink if code == 3 else subprocess.PIPE,
                                        env={**os.environ, 'TOS_SERIAL': 'offline-only'}, timeout=120)
            audit = (folder / 'actions.log').read_text(encoding='utf-8')
            assert result.returncode == code, (result, audit)
            assert f'exit={code} |' in audit and f'Audit error: Final status output for exit {code}' in audit
    print('Closed stdout/stderr: final process exits 0 and 3 preserved, buffered and unbuffered.')


def early_refusal_pipe_checks(log):
    # Use the real entry point and the archived MISS. --plan-test has no device operations.
    args = [str(Path(drag.__file__).resolve()), '--plan-test', str(log.resolve())]
    control = subprocess.run([sys.executable, '-B', *args], capture_output=True, timeout=120)
    assert control.returncode == 1 and b'Plan contains MISS. No touch.' in control.stderr, control
    for flags in ([], ['-u']):
        reader, writer = os.pipe()
        os.close(reader)
        with os.fdopen(writer, 'wb') as sink:
            result = subprocess.run([sys.executable, '-B', *flags, *args], stderr=sink, stdout=subprocess.PIPE, timeout=120)
        assert result.returncode == 1, (flags, result.returncode)
    print('Archived MISS: exit 1 with normal stderr and with a closed stderr pipe, buffered and unbuffered.')


def log_completion(run, log):
    plan = run / 'completion.log'
    prefix, result, _ = log.read_text(encoding='utf-8-sig').partition('[TOS] FIRST_WAVE_NO_RESULT=')
    assert result and '[TOS] PATH=' in prefix
    plan.write_text(prefix, encoding='utf-8')
    cli(['--plan-test', plan], 1, 'final [TOS] DRY_RUN=1')
    path = '[TOS] PATH=0,0 1,0\n'
    marker = '[TOS] DRY_RUN=1 (no touch sent)\n'
    for text in (marker + path, path + '[TOS] DRY_RUN=10\n', path + marker + 'later output\n'):
        plan.write_text(text, encoding='utf-8')
        cli(['--plan-test', plan], 1, 'final [TOS] DRY_RUN=1')
    for text in (path + marker + '\n', 'water first=5 path=0,0 1,0\n'):
        plan.write_text(text, encoding='utf-8')
        cli(['--plan-test', plan], 0, 'accept')
    for word in ('MISS', 'ABORT'):
        plan.write_text(path + marker + word, encoding='utf-8')
        cli(['--plan-test', plan], 1, word)
    for key in ('PATH', 'path'):
        plan.write_text(f'{key}=0,0 1,0\nFIRST_WAVE_NO_RESULT=Dark:0 ok\n', encoding='utf-8')
        cli(['--plan-test', plan], 0, 'accept')


def run_spin(run, args, stubs, *, script=None, **variables):
    # Do not expose ADB, Node, or FFmpeg to the wrapper, even if a mock is incomplete.
    setup = '''
        dir=$(type -P dirname) && clock=$(type -P date) && search=$(type -P grep) || exit 98
        PATH=/no-tos-test-tools
        hash -p "$dir" dirname; hash -p "$clock" date; hash -p "$search" grep
    '''
    shell = which('bash')
    if shell is None:
        raise RuntimeError('Bash is required for the spin option test.')
    script = (script or Path(__file__).resolve().with_name('spin.sh')).as_posix()
    env = {**os.environ, 'TOS_SERIAL': 'offline-only', 'BASH_ENV': '', **variables}
    return subprocess.run([shell, '--noprofile', '--norc', '-c', setup + stubs + '\nsource "$0"', script, '.', *args],
                          cwd=run, env=env, capture_output=True, text=True, timeout=120)


def spin_options(run):
    def trial(args, code, reason):
        check = run_spin(run, args, "timeout() { echo 'offline device sentinel' >&2; return 97; }")
        if (check.returncode != code or reason not in check.stderr or
                (code != 97 and 'offline device sentinel' in check.stderr)):
            raise AssertionError((args, check.returncode, check.stderr))

    for name in ('--dry', '--after-spin-kill', '', '.path', '_start', 'Turn', 'a'*33):
        trial([name], 1, 'Invalid spin name')
    for args in (['--check=1'], ['--confirm=true'], ['--check'], ['--confirm'], ['--rounds', '2'],
                 ['--rounds=1'], ['--board', 'x'], ['--dry', '--board=x'], ['--after-spin-kill'],
                 ['--restart'], ['--unknown'], ['--dry=true'], ['--no-final='], ['--dry', '1'], ['--']):
        trial(['probe', *args], 1, 'Unsupported spin option')
    for args in (['--first-combos=100'], ['--first-attr-combos', 'max'], ['--first-runes=1++'],
                 ['--first-wave-no=Water'], ['--clear-all=firebird'], ['--start', '6,0'], ['--end=2,5'],
                 ['--beam=1'], ['--beam', '10000'], ['--max-path=9.5'], ['--shock-bases=heart'],
                 ['--beam='], ['--beam', '--dry']):
        trial(['probe', *args], 1, 'Invalid value')
    for target in ('--first-combos', '--first-attr-combos', '--first-runes'):
        for zero in ('0', '00', '0+', '00+'):
            trial(['probe', target, zero], 1, 'Invalid value')
    trial(['probe', '--beam'], 1, 'Missing value')
    for combo in ('--first-combos', '--first-attr-combos'):
        trial(['probe', '--first-runes=12', combo, '3+'], 1, 'Cannot combine --first-runes')
        trial(['probe', combo + '=3+', '--first-runes', '12'], 1, 'Cannot combine --first-runes')
    for repeated in (['--first-wave-no=w', '--first-wave-no', 'f'], ['--end', '0,0', '--end=1,0'],
                     ['--beam', '100', '--beam=200'], ['--dry', '--dry'], ['--no-final', '--no-final']):
        trial(['probe', *repeated], 1, 'one comma list, e.g. --first-wave-no=w,f')
    trial(['turn-1', '--dry', '--first-combos=5+', '--first-attr-combos', '2+',
           '--first-wave-no', 'dark,heart', '--first-wave-have=w,f,g', '--start', '0,0', '--end=5,4',
           '--shock-bases', 'w,h', '--beam=100', '--max-path', '32', '--no-final'], 97, 'offline device sentinel')
    trial(['b2_1', '--first-combos', 'max', '--clear-all=water,fire'], 97, 'offline device sentinel')
    trial(['b2_2', '--first-runes=12', '--first-wave-no=w,f'], 97, 'offline device sentinel')
    print('Spin allowlist: invalid, duplicate, and conflicting options refused. Three valid commands reached the sentinel.')


def spin_outcomes(run):
    tools = run/'mock-tree/.agents/skills/tos-phone-tour/scripts'; tools.mkdir(parents=True)
    for filename in ('spin.sh', 'snap.sh'):
        (tools/filename).write_bytes(Path(__file__).with_name(filename).read_bytes())
    py = run/'mock-tree/.venv/bin/python'; py.parent.mkdir(parents=True)
    py.write_bytes(b'#!/bin/bash\n[[ $1 == -B && $2 == */spin_one.py ]] || exit 98\nprintf "%s\\n" "$@" > "$4.args"\nexit "$MOCK_RC"\n'); py.chmod(0o755)
    stubs = '''
        timeout() {
            case "$1:$2" in
                15:adb) case "${*:5}" in
                    'shell dumpsys power') echo mWakefulness=Awake ;;
                    'shell dumpsys window | grep mCurrentFocus') echo 'focus com.madhead.tos.zh/mock' ;;
                    *) return 98 ;;
                esac ;;
                50:adb) case ${MOCK_SNAP_ERROR:-} in
                    empty) return 0 ;; error) return 73 ;; *) printf 'mock capture' ;; esac ;;
                *) return 98 ;;
            esac
        }
        sleep() { :; }; ffmpeg() { : > "${!#}"; }
    '''
    for i, (options, expected) in enumerate([([],0), (['--dry'],0), (['--first-combos=3+'],1), ([],3)]):   # without a target of its own a wave gets the combo policy (work order 70)
        name = f'outcome-{i}'
        result = run_spin(run, [name, *options], stubs, script=tools/'spin.sh', MOCK_RC=str(expected))
        assert result.returncode == expected, (name, result.stderr)
        assert (run/f'{name}.args').read_text().splitlines()[2:] == ['.', name, *options, *([] if '--first-combos=3+' in options else ['--combo-policy=auto'])]
        assert (run/f'{name}.png').exists() == (expected == 0)
    for fault,code in [('error',73),('empty',1)]:
        name = 'snap-'+fault
        result = run_spin(run, [name], stubs, script=tools/'spin.sh', MOCK_RC='0', MOCK_SNAP_ERROR=fault)
        assert result.returncode == 0 and 'do not repeat' in result.stderr.lower(), (result.returncode,result.stderr)
        audit = (run/'actions.log').read_text()
        assert f'{name} | follow-up capture failed (exit {code}) | executor exit 0' in audit, audit
        assert audit.count(name+' | guarded spin exit') == 1 and name+'.png | captured' not in audit
    print('The wrapper preserved the touch result, including after a follow-up capture error.')


def movement_checks(ref, run):
    plan = run / 'step-plan.txt'
    offline = ['--plan-test', plan]
    live = [run, ref, plan]
    mask = ['--animated', '1,1']
    with patch.dict(os.environ, TOS_SERIAL='offline-only'), patch.object(drag, 'maatouch_stream') as stream:
        plan.write_text('PATH=0,1 1,0\n', encoding='utf-8')
        cli(offline, 1, 'orthogonal neighbor')
        for command in (offline, live):
            cli(command + mask, 1, 'orthogonal neighbor')
        plan.write_text('PATH=0,1 0,0 1,0\n', encoding='utf-8')
        cli(offline + mask, 0, 'accept')
        with patch.object(drag, 'points', return_value=((90, 1510), (180, 1420), (270, 1330))):
            for command in (offline, live):
                cli(command + mask, 1, 'Touch point (180, 1420) is in animated cell (1, 1)')
        stream.assert_not_called()


def animated_checks(ref, run):
    frame = cv2.imread(str(ref))
    frame[710:800,360:450] ^= 128  # Every pixel in the cell differs by more than 60.
    live = run / 'animated.png'
    assert cv2.imwrite(str(live), frame)
    gate = ['--gate-test', ref, live]
    option = ['--animated', '4,1']
    cli(gate, 1, 'reject [(4, 1)]')
    cli(gate + option, 0, 'accept')
    cli(['--gate-test', ref, ref, *option], 0, 'accept')
    frame[710:800,450:540] ^= 128
    assert cv2.imwrite(str(live), frame)
    cli(gate + option, 1, 'reject [(5, 1)]')
    plan = run / 'animated-plan.txt'
    plan.write_text('PATH=0,0 1,0 2,0\n', encoding='utf-8')
    cli(['--plan-test', plan, *option], 0, 'accept')
    with patch.dict(os.environ, TOS_SERIAL='offline-only'):
        command = [run, ref, plan]
        for cell in ('0,0', '1,0', '2,0'):
            cli(command + ['--animated', cell], 1, 'on the planned path')
        for value, error in (('0,1 1,1 2,1 3,1 4,1 5,1 0,2', '1 to 6'), ('', '1 to 6'),
                             ('4,1 4,1', 'Duplicate'), ('6,0', 'Invalid'), ('0,5', 'Invalid'), ('*', 'Invalid')):
            cli(command + ['--animated', value], 1, error)
        cli(command + option + option, 1, 'once')


class Guards(unittest.TestCase):
    """The checks of drag.py and spin.sh through their own command lines. Every device call is made up. Until issue #163 this file wanted three recorded files on its command line, so no tier ran it."""
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.run_dir = Path(folder.name)
        board = cv2.imread(str(Path(__file__).parent / 'fixtures' / 'turn-plain.png'))
        frame = np.full((2340, 1080, 3), 45, np.uint8)
        frame[1240:2140] = cv2.resize(board, (1080, 900), interpolation=cv2.INTER_NEAREST)
        cls.full, cls.ref, cls.changed, cls.log = frame, cls.run_dir / 'ref.png', cls.run_dir / 'changed.png', cls.run_dir / 'miss.log'
        assert cv2.imwrite(str(cls.ref), frame)
        other = frame.copy()
        other[1240:1420, :180], other[1240:1420, 180:360] = frame[1240:1420, 360:540], frame[1420:1600, 180:360]
        assert cv2.imwrite(str(cls.changed), other)
        cls.log.write_text('[TOS] PATH=0,0 1,0\n[TOS] FIRST_WAVE_NO_RESULT=Dark:3 MISS\n[TOS] DRY_RUN=1 (no touch sent)\n', encoding='utf-8')
        cls.raw, cls.png = fast_reference(cls.ref, cls.run_dir)

    def touch(self, *cases):
        """CASES: (the exit code, the options of touch_case)."""
        for expected, options in cases:
            with self.subTest(expected=expected, **options):
                touch_case(self.raw, self.run_dir, expected, **options)

    def test_the_dry_checks_of_a_plan_and_of_a_board(self):
        cli(['--gate-test', self.ref, self.ref], 0, 'accept')
        cli(['--gate-test', self.ref, self.changed], 1, 'reject [')
        cli(['--plan-test', self.log], 1, 'MISS')
        log_completion(self.run_dir, self.log)
        movement_checks(self.png, self.run_dir)
        animated_checks(self.png, self.run_dir)
        with patch.dict(os.environ, TOS_SERIAL='offline-only'):
            cli([self.run_dir, self.ref, self.run_dir / 'animated-plan.txt'], 1, '540x1170 capture from --capture-ref')

    def test_small_changes_inside_a_cell_and_at_its_edge_pass(self):
        for size in (164, 1):
            frame = self.full.copy()
            interior = frame[1248:1248+size, 8:8+size]
            if size == 1:
                interior[0, 0, 0] ^= 1
            else:
                interior[interior < 255] += 1
            fixture = self.run_dir / f'interior-{size}.png'
            assert cv2.imwrite(str(fixture), frame)
            cli(['--gate-test', self.ref, fixture], 0, 'accept')
        for side in ('top', 'bottom', 'left', 'right'):
            frame = self.full.copy()
            cell = frame[1240:1420, :180]
            band = {'top': cell[:4], 'bottom': cell[-4:], 'left': cell[:, :4], 'right': cell[:, -4:]}[side]
            band[:] = 255
            edge = self.run_dir / f'{side}.png'
            assert cv2.imwrite(str(edge), frame)
            cli(['--gate-test', self.ref, edge], 0, 'accept')  # Outside the full-size center patch.

    def test_a_closed_pipe_changes_no_exit_code(self):
        closed_pipe_checks(self.png, self.run_dir)
        early_refusal_pipe_checks(self.log)

    def test_the_options_of_spin_sh(self):
        spin_options(self.run_dir)

    def test_spin_sh_keeps_the_result_of_the_touch(self):
        spin_outcomes(self.run_dir)

    def test_before_the_touch(self):
        status = PROBE['stream']['exit']
        assert status == 137 and 'Ignore touch event' in PROBE['release']['stdout']
        self.touch(*((1, dict(header=header)) for header in ('silent', 'partial')), *((1, dict(gate_kind=kind)) for kind in ('mismatch', 'short')),
                   *((code, dict(age=age, stream_exit=status)) for age, code in ((2.9, 0), (3.0, 0), (3.1, 1))),
                   *((1, dict(pre_fault=(phase, state))) for phase in ('before-stream', 'before-gate') for state in ('asleep', 'background')), (1, dict(pre_fault=('before-gate', 'rotated'))))

    def test_faults_of_the_stream(self):
        self.touch(*((3, dict(fault=kind)) for kind in ('d', 'm', 'u')), (0, dict(wait_timeouts=1)), (3, dict(wait_timeouts=1, mode='unchanged')), (3, dict(wait_timeouts=2)), (3, dict(wait_timeouts=1, fault='u')),
                   *(case for status in (0, PROBE['stream']['exit'], 7) for case in ((0, dict(stream_exit=status)), (3, dict(stream_exit=status, mode='unchanged')))))

    def test_the_board_after_the_move(self):
        self.touch((0, dict(gate_kind='animated')), *((3, dict(gate_kind='animated', mode=mode)) for mode in ('masked-only', 'masked-unstable')),
                   *((3, dict(mode=mode)) for mode in ('unstable', 'change-back', 'outside', 'slow-tail', 'late', 'short', 'black', 'timeout', 'asleep', 'background')))

    def test_the_observer_of_the_transport(self):
        with patch.dict(os.environ, TOS_DRAG_OBSERVER='auto'):
            assert drag.post_observer(ADB) == 'raw'
            assert drag.post_observer(['adb', '-s', 'adb-test._adb-tls-connect._tcp.']) == 'png'
        with patch.dict(os.environ, TOS_DRAG_OBSERVER='png'):
            assert drag.post_observer(ADB) == 'png'
        self.touch((0, dict(wifi=True)), *((0, dict(mode=mode, wifi=True, png_seconds=5.9)) for mode in ('slow-png', 'delayed-png')), (3, dict(mode='mismatch-proof', wifi=True)),
                   (1, dict(wifi=True, mode='wrong-png-gate')), (3, dict(wifi=True, gate_kind='animated', mode='masked-only')),
                   *((3, dict(wifi=True, mode=mode)) for mode in ('unchanged', 'native-flicker', 'change-back', 'short', 'timeout', 'late', 'rotated')))

    def test_a_fault_of_the_log_changes_no_exit_code(self):
        self.touch(*((0, dict(audit_fault=fault)) for fault in ('archive', 'age-log', 'final-log', 'initial-log', 'log-unavailable')), (3, dict(mode='unchanged', audit_fault='log-unavailable')))


if __name__ == '__main__':
    unittest.main()
