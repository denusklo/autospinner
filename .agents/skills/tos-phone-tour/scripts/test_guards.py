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


def touch_order(ref, run, age, fault=None, header='valid'):
    # Substitute every device operation, including screencap and MaaTouch.
    events = []
    png = ref.read_bytes()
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
        if args[-3:] != ['exec-out', 'screencap', '-p']:
            raise AssertionError(args)
        events.append('frame')
        return png

    with patch.object(drag.sp, 'Popen', side_effect=start), \
         patch.object(drag.sp, 'run', side_effect=one_shot), \
         patch.object(drag, 'HEADER_TIMEOUT', 0.1 if header == 'silent' else 5.0), \
         patch.object(drag, 'device_ready', side_effect=lambda adb: events.append('ready')), \
         patch.object(drag.sp, 'check_output', side_effect=capture), \
         patch.object(drag.time, 'monotonic', side_effect=[0, age]), patch.object(drag.time, 'sleep'):
        try:
            drag.send_once(adb, [(0, 0), (1, 0)], drag.image(png), run / f'gate-{age}-{fault}-{header}.png')
        except (ValueError, OSError) as error:
            reason = {'silent': 'header timed out', 'partial': 'invalid MaaTouch readiness header'}.get(header)
            if reason is None:
                reason = 'older than' if age > 1 else 'pipe error' if fault else None
            if reason is None or reason not in str(error):
                raise
        else:
            if age > 1 or fault or header != 'valid':
                raise AssertionError('Expected refusal or pipe error')
    expected = ['start']
    if header == 'valid':
        expected += ['header', 'ready', 'frame']
        if age <= 1:
            expected += ['d'] + ['m'] * ({'d': 0, 'm': 1}.get(fault, 10)) + ['u']
    if header != 'valid' or age > 1 or fault:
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


def spin_options(run):
    # Only dirname is available. The first device check returns a test sentinel instead of starting ADB.
    probe = '''
        tool=$(type -P dirname) || exit 98
        PATH=/no-tos-test-tools
        hash -p "$tool" dirname
        timeout() { printf 'offline device sentinel\\n' >&2; return 97; }
        source "$0"
    '''
    shell = which('bash')  # Use the Bash on PATH rather than the Windows system launcher.
    if shell is None:
        raise RuntimeError('Bash is required for the spin option test.')
    script = Path(__file__).resolve().with_name('spin.sh').as_posix()
    env = {**os.environ, 'TOS_SERIAL': 'offline-only', 'BASH_ENV': ''}
    def trial(args, code, reason):
        check = subprocess.run([shell, '--noprofile', '--norc', '-c', probe, script, '.', *args],
                               cwd=run, env=env, capture_output=True, text=True, timeout=10)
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


def main(ref, changed, log):
    cli(['--gate-test', ref, ref], 0, 'accept')
    cli(['--gate-test', ref, changed], 1, 'reject [')
    cli(['--plan-test', log], 1, 'MISS')
    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp)
        log_completion(run, log)
        spin_options(run)
        # Draw a four-pixel line on one edge of the first cell. Leave its center unchanged.
        full = cv2.imread(str(ref))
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
            touch_order(ref, run, 0.5, header=header)
        for age, fault in [(0.5, None), (1.01, None), (0.5, 'd'), (0.5, 'm'), (0.5, 'u')]:
            touch_order(ref, run, age, fault)
        print('Mock MaaTouch: missing headers refused before input; order and age checks passed.')
        print('Normal drag and persistent pipe faults: exactly one file-based release after touch-down, no replay.')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
