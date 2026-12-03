"""Offline checks. Usage: test_guards.py REF_PNG CHANGED_PNG REJECTED_LOG"""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
from shutil import which
import subprocess
import sys
import tempfile
from threading import Event
from unittest.mock import Mock, patch

import cv2
import drag


def cli(args, expected, message):
    output = io.StringIO()
    with patch.object(drag.sp, 'Popen', side_effect=AssertionError('Unexpected external command')):
        try:
            with redirect_stdout(output):
                code = drag.main(args)
            text = output.getvalue().strip()
        except ValueError as error:
            code, text = 1, str(error)
    if code != expected or message not in text:
        raise AssertionError((args, code, text))
    print(f'{args[0]}: {text} (exit {code})')


DISPLAY = b'Display: mDisplayId=0\r\n  init=1080x2340 440dpi cur=1080x2340 app=1080x2200\r\n'
RAW_COMMAND = 'screenrecord --size 540x1170 --output-format=raw-frames --time-limit 1 - 2>/dev/null | head -c 1895400'


def fast_reference(ref, run):
    # Synthetic recorder payload. No archived screencap is a live raw reference.
    frame = cv2.resize(cv2.imread(str(ref)), (540, 1170), interpolation=cv2.INTER_NEAREST)
    raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
    adb = ['adb', '-s', 'offline-only']
    source = run / 'reference.raw'
    png = run / 'reference.png'
    with patch.dict(os.environ, TOS_SERIAL=adb[-1]), patch.object(drag, 'device_ready'), \
         patch.object(drag.sp, 'check_output') as read:
        for output in (source, png):
            read.side_effect = [DISPLAY, raw]
            cli(['--capture-ref', output], 0, '')
            assert [c.args[0] for c in read.call_args_list] == [adb + ['shell', 'dumpsys window displays'], adb + ['exec-out', RAW_COMMAND]]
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


def touch_order(ref, run, age, fault=None, header='valid', mismatch=False, short=False):
    # Substitute every device operation, including raw capture and MaaTouch.
    events, audit = [], []
    raw = bytearray(ref.read_bytes())
    if mismatch:
        raw[3 * (1069 * 540 + 539)] ^= 1  # Last board pixel, on the bottom and right edges of (5,4).
    if short:
        del raw[-1]
    proc = Mock(returncode=0)
    adb = ['adb', '-s', 'offline-only']
    stop_read = Event()
    caps = b'^ 10 1080 2340 255\r\n'
    lines = io.BytesIO(caps + (b'$ 42\r\n' if header == 'valid' else b''))
    broken = False

    def start(args, **kw):
        if args != adb + ['shell', drag.MAATOUCH] or kw.get('stdout') != drag.sp.PIPE:
            raise AssertionError(args)
        events.append('start')
        return proc

    def read_header(size):
        if header == 'silent':
            # Simulate a live process with no output until the timeout kills it.
            stop_read.wait(2)
            return b''
        line = lines.readline(size)
        if line.startswith(b'$'):
            events.append('header')
        return line

    def kill():
        events.append('kill')
        stop_read.set()

    def one_shot(args, **kw):
        if args[:-1] != adb + ['shell'] or not kw.get('check') or not kw.get('timeout'):
            raise AssertionError(args)
        cmd = args[-1]
        if 'mktemp ' not in cmd or not cmd.endswith('printf \'u 0\\nc\\n\' > "$f" && ' + drag.MAATOUCH + ' < "$f"'):
            raise AssertionError(cmd)
        events.append('release-file')

    def write(data):
        nonlocal broken
        command = chr(data[0])
        events.append(command)
        if command == 'd':
            assert data == b'd 0 90 1330 100\nc\n'  # Touch coordinates stay in device pixels.
        if broken or command == fault:
            broken = True
            raise BrokenPipeError('Simulated persistent pipe error')
        return len(data)

    proc.stdout.readline.side_effect = read_header
    proc.poll.return_value = None
    proc.kill.side_effect = kill
    proc.stdin.write.side_effect = write
    proc.stdin.close.side_effect = lambda: events.append('close')
    proc.wait.side_effect = lambda **kw: events.append('wait')
    def capture(args, **kw):
        if args == adb + ['shell', 'dumpsys window displays']:
            events.append('size')
            return DISPLAY
        if args != adb + ['exec-out', RAW_COMMAND] or not kw.get('timeout'):
            raise AssertionError(args)
        events.append('frame')
        return bytes(raw)

    clock = iter((0, age))

    def now():
        events.append('clock')
        return next(clock)

    with patch.object(drag.sp, 'Popen', side_effect=start), \
         patch.object(drag.sp, 'run', side_effect=one_shot), \
         patch.object(drag, 'HEADER_TIMEOUT', 0.1 if header == 'silent' else 5.0), \
         patch.object(drag, 'device_ready', side_effect=lambda adb: events.append('ready')), \
         patch.object(drag.sp, 'check_output', side_effect=capture), \
         patch.object(drag.time, 'monotonic', side_effect=now), patch.object(drag.time, 'sleep'):
        gate = run / f'gate-{age}-{fault}-{header}-{mismatch}-{short}.raw'
        try:
            drag.send_once(adb, [(0, 0), (1, 0)], drag.read_board(ref), gate, log=audit.append)
        except (ValueError, OSError) as error:
            reason = {'silent': 'header timed out', 'partial': 'invalid MaaTouch readiness header'}.get(header)
            if reason is None:
                reason = ('raw RGB bytes' if short else 'Board changed: [(5, 4)]' if mismatch else
                          'exceeds 3.0 s' if age > 3.0 else 'pipe error' if fault else None)
            if reason is None or reason not in str(error):
                raise
        else:
            if age > 3.0 or fault or header != 'valid' or mismatch or short:
                raise AssertionError('Expected refusal or pipe error')
    expected = ['start']
    if header == 'valid':
        expected += ['header', 'ready', 'size', 'clock', 'frame', 'clock']
        assert gate.read_bytes() == raw
        assert audit == [f'{gate.name} | capture_age_s={age:.6f} | down_attempted={age <= 3.0 and not mismatch and not short}']
        if age <= 3.0 and not mismatch and not short:
            expected += ['d'] + ['m'] * ({'d': 0, 'm': 1}.get(fault, 10)) + ['u']
    else:
        assert not gate.exists() and not audit
    if header != 'valid' or age > 3.0 or fault or mismatch or short:
        expected.append('kill')
    expected += ['close', 'wait']
    if 'd' in expected:
        expected.append('release-file')
    if events != expected:
        raise AssertionError((expected, events))
    proc.stdout.close.assert_called_once()


def log_completion(run, log):
    plan = run / 'completion.log'
    prefix, result, _ = log.read_text(encoding='utf-8-sig').partition('[TOS] FIRST_WAVE_NO_RESULT=')
    if not result or '[TOS] PATH=' not in prefix:
        raise AssertionError('Expected the Episode 9 path before its result.')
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


def run_spin(run, args, stubs, **variables):
    # Do not expose ADB, Node, or FFmpeg to the wrapper, even if a mock is incomplete.
    setup = '''
        dir=$(type -P dirname) && clock=$(type -P date) && search=$(type -P grep) || exit 98
        PATH=/no-tos-test-tools
        hash -p "$dir" dirname; hash -p "$clock" date; hash -p "$search" grep
    '''
    shell = which('bash')  # Use the Bash on PATH rather than the Windows system launcher.
    if shell is None:
        raise RuntimeError('Bash is required for the spin option test.')
    script = Path(__file__).resolve().with_name('spin.sh').as_posix()
    env = {**os.environ, 'TOS_SERIAL': 'offline-only', 'BASH_ENV': '', **variables}
    return subprocess.run([shell, '--noprofile', '--norc', '-c', setup + stubs + '\nsource "$0"', script, '.', *args],
                          cwd=run, env=env, capture_output=True, text=True, timeout=10)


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
                 ['--first-wave-no=Water'], ['--first-wave-have=w,,f'], ['--clear-all=firebird'],
                 ['--start', '6,0'], ['--end=2,5'], ['--beam=1'], ['--beam', '10000'],
                 ['--max-path=9.5'], ['--shock-bases=heart'], ['--beam='], ['--beam', '--dry']):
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
    stubs = '''
        timeout() {
            case "$1:$2" in
                180:node) printf '%s' "$MOCK_LOG"; return "$MOCK_RC" ;;
                15:adb) case "${*:5}" in
                    'shell dumpsys power') echo mWakefulness=Awake ;;
                    'shell dumpsys window | grep mCurrentFocus') echo 'focus com.madhead.tos.zh/mock' ;;
                    *) return 98 ;;
                esac ;;
                50:adb) printf 'mock capture' ;;
                *) return 98 ;;
            esac
        }
        sleep() { :; }; ffmpeg() { : > "${!#}"; }
    '''
    done = '[TOS] SPIN=done points=40\r\n'
    dry = '[TOS] DRY_RUN=1 (no touch sent)\n'
    abort = '[TOS] ABORT=first-combos (no touch sent)\n'
    for i, (options, log, solver_rc, expected) in enumerate((
            ([], done, 0, 0), (['--dry'], dry, 0, 0), ([], abort + done, 0, 1),
            (['--dry'], abort + dry, 0, 1), ([], '', 0, 1), ([], dry, 0, 1),
            ([], '[TOS] SPIN=done-not-complete\n', 0, 1), ([], done, 37, 37))):
        name = f'outcome-{i}'
        result = run_spin(run, [name, *options], stubs, MOCK_LOG=log, MOCK_RC=str(solver_rc))
        if result.returncode != expected or (run / f'{name}.log').read_bytes() != log.encode():
            raise AssertionError((name, expected, result.returncode, result.stderr))
    print('Mock solver: live and dry success, ABORT, missing live marker, and solver error passed.')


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

        # The orthogonal detour stays outside (1,1). Inject a bad intermediate pixel independently.
        plan.write_text('PATH=0,1 0,0 1,0\n', encoding='utf-8')
        cli(offline + mask, 0, 'accept')
        with patch.object(drag, 'points', return_value=((90, 1510), (180, 1420), (270, 1330))):
            for command in (offline, live):
                cli(command + mask, 1, 'Touch point (180, 1420) is in animated cell (1, 1)')
        stream.assert_not_called()


def animated_checks(ref, run):
    frame = cv2.imread(str(ref))
    frame[710:800, 360:450] ^= 1  # All of (4,1), including its edges.
    live = run / 'animated.png'
    if not cv2.imwrite(str(live), frame):
        raise OSError('Cannot save the animated fixture.')
    gate = ['--gate-test', ref, live]
    option = ['--animated', '4,1']
    cli(gate, 1, 'reject [(4, 1)]')
    cli(gate + option, 0, 'accept')
    cli(gate + ['--animated', '0,1 1,1 2,1 3,1 4,1 5,1'], 0, 'accept')
    listed_only = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
    frame[710, 450, 0] ^= 1  # One channel at the first pixel of (5,1).
    if not cv2.imwrite(str(live), frame):
        raise OSError('Cannot save the neighbor fixture.')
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
        # Exercise the live CLI and its audit log with a mock stream and capture.
        with patch.object(drag, 'maatouch_stream') as stream, patch.object(drag, 'device_ready'), \
             patch.object(drag.sp, 'check_output', side_effect=[DISPLAY, listed_only]), patch.object(drag, 'release_once') as release, \
             patch.object(drag.time, 'sleep'), patch.object(drag.time, 'monotonic', side_effect=[0, 0.1]):
            stream.return_value.__enter__.return_value = io.BytesIO()
            cli(command + ['--animated', '4,1 3,2'], 0, 'sent')
            release.assert_called_once()
        audit = (run / 'actions.log').read_text(encoding='utf-8')
        assert ' | animated=4,1 3,2 | ' in audit and 'capture_age_s=0.100000 | down_attempted=True' in audit


def main(ref, changed, log):
    cli(['--gate-test', ref, ref], 0, 'accept')
    cli(['--gate-test', ref, changed], 1, 'reject [')
    cli(['--plan-test', log], 1, 'MISS')
    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp)
        log_completion(run, log)
        raw, png = fast_reference(ref, run)
        movement_checks(png, run)
        animated_checks(png, run)
        with patch.dict(os.environ, TOS_SERIAL='offline-only'):
            cli([run, ref, run / 'animated-plan.txt'], 1, '540x1170 capture from --capture-ref')
        spin_options(run)
        spin_outcomes(run)
        full = cv2.imread(str(ref))
        for size in (164, 1):
            frame = full.copy()
            interior = frame[1248:1248+size, 8:8+size]
            if size == 1:
                interior[0, 0, 0] ^= 1  # One level in one channel.
            else:
                interior[interior < 255] += 1  # Do not wrap saturated channels to zero.
            fixture = run / f'interior-{size}.png'
            if not cv2.imwrite(str(fixture), frame):
                raise OSError('Cannot save the temporary fixture.')
            cli(['--gate-test', ref, fixture], 1, 'reject [(0, 0)]')
        # Draw a four-pixel line on one edge of the first cell. Leave its center unchanged.
        for side in ('top', 'bottom', 'left', 'right'):
            frame = full.copy()
            cell = frame[1240:1420, :180]
            band = {'top': cell[:4], 'bottom': cell[-4:], 'left': cell[:, :4], 'right': cell[:, -4:]}[side]
            band[:] = 255
            edge = run / f'{side}.png'
            if not cv2.imwrite(str(edge), frame):
                raise OSError('Cannot save the temporary fixture.')
            cli(['--gate-test', ref, edge], 1, 'reject [(0, 0)]')
        plan = run / 'plan.txt'
        for marker in ('MISS', 'ABORT'):
            plan.write_text(f'PATH=0,0 1,0\n{marker}\n', encoding='utf-8')
            cli(['--plan-test', plan], 1, marker)
        for key in ('PATH', 'path'):
            plan.write_text(f'{key}=0,0 1,0\nFIRST_WAVE_NO_RESULT=Dark:0 ok\n', encoding='utf-8')
            cli(['--plan-test', plan], 0, 'accept')
        for header in ('silent', 'partial'):
            touch_order(raw, run, 0.5, header=header)
        for age, fault in [(2.9, None), (3.0, None), (3.1, None), (0.5, 'd'), (0.5, 'm'), (0.5, 'u')]:
            touch_order(raw, run, age, fault)
        touch_order(raw, run, 2.9, mismatch=True)
        touch_order(raw, run, 2.9, short=True)
        print('Mock raw gate: 2.9 and 3.0 s accepted; 3.1 s, a changed edge pixel, and a short frame refused.')
        print('Mock MaaTouch: missing headers refused before input; order and age log checks passed.')
        print('Normal drag and persistent pipe faults: exactly one file-based release after touch-down, no replay.')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
