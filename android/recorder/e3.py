"""Test E3 of the phone app (issue #82): the installed touch tool and our root helper play the same golden lists into the recorder screen, on an EMULATOR only.

    python android/recorder/e3.py touch   --serial emulator-5570 --maatouch FILE [--plans 24] [--rounds 1] [--out DIR]
    python android/recorder/e3.py capture --serial emulator-5570 [--runs 10]
    python android/recorder/e3.py app     --serial emulator-5570 [--runs 10]
    python android/recorder/e3.py group   --serial emulator-5570

touch: every field of every event must be equal, and the down time of every event is the time of the DOWN; the times are a table for each list (planned, helper, tool) and a distribution of the gaps, with the mean and the sum. capture: the frame of the helper against the shell line of drag.py on a still screen, byte for byte, and the
time of both. app: the app side (RootHelper) in a process of its own starts the helper, captures and plays; then this process dies in the middle of a touch, and the finger must still go up (this proves the UP for a
CLOSED PIPE only: the helper is not in a group of an app here). group: the recorder app starts the helper as its own child; the check of RootHelper must refuse it, and a force stop must end every child of the app. The emulator needs Android 10, 1080x2340, and both debug APKs (this script installs them). The helper runs as the shell user here, which may inject and record as root may; the start with `su` is not tested.
A serial that is not `emulator-N` is refused before the first adb command.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import struct
import subprocess as sp
import sys
import time

ANDROID = Path(__file__).resolve().parents[1]
ROOT = ANDROID.parent
sys.path.insert(0, str(ROOT / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts'))
APP, SCREEN = 'dev.autospinner.client', 'dev.autospinner.recorder'
FILES = f'/sdcard/Android/data/{SCREEN}/files'
AREA = '90 1330 990 2050'
OWN = ('kind', 'time', 'since_down')   # the time, and `h`: Android gave this event to the screen together with the next one. `down_time` checks the two times by themselves.


def fine_timer(port):
    """Windows 11 gives a process without a window a timer of 8 to 16 ms, and then every sleep inside the emulator is that much too long. This asks Windows to keep the fine timer for this one emulator."""
    if os.name != 'nt':
        return
    import ctypes
    from ctypes import wintypes

    class State(ctypes.Structure):
        _fields_ = [(name, wintypes.ULONG) for name in ('version', 'control', 'state')]
    query = f"Get-CimInstance Win32_Process | Where-Object {{ $_.Name -like 'qemu-system*' -and $_.CommandLine -like '*-port {port}*' }} | ForEach-Object {{ $_.ProcessId }}"
    kernel = ctypes.WinDLL('kernel32')
    kernel.OpenProcess.restype = wintypes.HANDLE
    for pid in sp.run(['powershell.exe', '-NoProfile', '-Command', query], stdout=sp.PIPE, text=True, check=True).stdout.split():
        state = State(1, 4, 0)   # PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION: off
        done = kernel.SetProcessInformation(wintypes.HANDLE(kernel.OpenProcess(0x0200, False, int(pid))), 4, ctypes.byref(state), ctypes.sizeof(state))
        print('fine timer for the emulator process:', bool(done))


class Emulator:
    def __init__(self, serial):
        if not re.fullmatch(r'emulator-\d+', serial):
            raise SystemExit('Only an emulator serial (emulator-N): never the phone.')
        adb = Path(os.environ['ANDROID_HOME']) / 'platform-tools' / 'adb'
        self.adb = [str(adb), '-s', serial]
        fine_timer(serial.split('-')[1])

    def run(self, *args, **more):
        return sp.run(self.adb + list(args), check=True, stdout=sp.PIPE, timeout=120, **more).stdout

    def shell(self, text):
        return self.run('shell', text).decode('utf-8', 'replace').strip()

    def open(self, command):
        return sp.Popen(self.adb + ['shell', command], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0)

    def install(self):
        for name, apk in (('app', 'app-debug.apk'), ('recorder', 'recorder-debug.apk')):
            self.run('install', '-r', str(ANDROID / name / 'build' / 'outputs' / 'apk' / 'debug' / apk))
        # A new emulator shows "Viewing full screen" above the first full screen app. That window sets flag 1 (window is obscured) in every touch event of both sides.
        self.shell('settings put secure immersive_mode_confirmations confirmed')
        self.shell(f'am force-stop {SCREEN}')

    def screen(self, name, moving=False):
        self.shell(f'am start -W -n {SCREEN}/.RecorderActivity -e name {name} --ez moving {str(moving).lower()}')
        time.sleep(1.5)


class Helper:
    """The real helper process, over the pipe of adb."""

    def __init__(self, emulator):
        path = emulator.shell(f'pm path {APP}').removeprefix('package:')
        begin = time.monotonic()
        self.proc = emulator.open(f"CLASSPATH='{path}' exec app_process / {APP}.root.Helper")
        self.data, self.held = bytearray(), b''
        self.hello, self.start_s = self.line(), time.monotonic() - begin

    def read(self, size):
        """SIZE bytes of the helper. `adb shell` on Windows writes CR LF for each LF: the CR before each LF is taken out again."""
        while len(self.data) < size:
            part = self.proc.stdout.read(1 << 20)
            if not part:
                raise EOFError(f'the helper has ended after {bytes(self.data[:200])!r}')
            if os.name == 'nt':
                part, self.held = self.held + part, b''
                if part.endswith(b'\r'):   # its LF can be in the next part
                    part, self.held = part[:-1], b'\r'
                part = part.replace(b'\r\n', b'\n')
            self.data += part
        out, self.data = bytes(self.data[:size]), self.data[size:]
        return out

    def line(self):
        out = b''
        while not out.endswith(b'\n'):
            out += self.read(1)
        return out.decode().rstrip()

    def ask(self, text):
        self.proc.stdin.write(text.encode() + b'\n')
        return self.line()

    def capture(self, limit_ms=2500):
        answer = self.ask(f'capture {limit_ms}')
        if not answer.startswith('frame '):
            return answer, None, None, b''
        head = self.read(16)
        stamp, number, size = struct.unpack('>qii', head)
        return answer, stamp, number, self.read(size)

    def play(self, events):
        """The answer line: `sent` or `late` with DOWN_MS UP_MS PLANNED_MS REAL_US LATEST_US SHORTEST_US LONGEST_US, or `not WHY`, or `fault WHY`."""
        now_ms = 10 ** 12   # no limit for the DOWN here
        return self.ask(f'play {now_ms} {AREA} ' + ','.join(f'{ms} u' if kind == 'u' else f'{ms} {kind} {x} {y}' for ms, kind, x, y in events))

    def quit(self):
        self.proc.stdin.write(b'quit\n')
        return self.proc.wait(10)


def touch_tool(emulator, plan):
    """As drag.py over USB: the recorded packets, and the pause of the list before each packet."""
    import drag
    proc = emulator.open(drag.MAATOUCH)
    try:
        lines = [proc.stdout.readline(), proc.stdout.readline()]
        if not lines[0].startswith(b'^ 10 1080 2340') or not lines[1].startswith(b'$'):
            raise SystemExit(f'another header of the touch tool: {lines}')
        packets = re.findall(r'[dmu] [\d ]+\nc\n', plan['packets'])
        assert len(packets) == len(plan['events'])
        before = 0
        for packet, (ms, *_) in zip(packets, plan['events']):
            if ms > before:
                time.sleep((ms - before) / 1000)
            before = ms
            proc.stdin.write(packet.encode())
        time.sleep(0.3)
    finally:
        proc.stdin.close()
        proc.wait(10)
        proc.stdout.close()


def recorded(emulator, name, play):
    """(the events that the screen got, the answer of PLAY)."""
    emulator.shell(f'rm -f {FILES}/{name}.tsv')
    emulator.screen(name)
    answer = play()
    for _ in range(40):
        text = emulator.shell(f'cat {FILES}/{name}.tsv 2>/dev/null || true')
        if text:
            break
        time.sleep(0.1)
    rows = [line.split('\t') for line in text.splitlines()]
    return [dict(zip(rows[0], row)) for row in rows[1:]], answer


def spread(values):
    v = sorted(values)
    return (f'n {len(v)}, min {v[0]:.2f}, median {statistics.median(v):.2f}, mean {statistics.mean(v):.2f}, sum {sum(v):.0f}, 90 % {v[int(len(v) * .9)]:.2f}, 99 % {v[int(len(v) * .99)]:.2f}, '
            f'max {v[-1]:.2f}')


def down_time(rows):
    """Why the down time of these events is wrong, or None: the DOWN has its own time as its down time, and every later event has the same down time."""
    if not rows:
        return 'no events'
    if rows[0]['since_down'] != '0':
        return f"the DOWN is {rows[0]['since_down']} ms after its down time"
    downs = {int(r['time']) - int(r['since_down']) for r in rows}
    return None if len(downs) == 1 else f'{len(downs)} down times in one touch'


def touch(a):
    emulator = Emulator(a.serial)
    emulator.install()
    emulator.run('push', a.maatouch, '/data/local/tmp/maatouch')
    print('touch tool sha256', hashlib.sha256(Path(a.maatouch).read_bytes()).hexdigest()[:16])
    plans = json.loads((ROOT / 'bridge' / 'golden' / 'touch-events.json').read_text(encoding='utf-8'))['plans'][:a.plans]
    helper = Helper(emulator)
    print(f'{helper.hello}; start {helper.start_s:.2f} s')
    bad, events, seen = set(), 0, {}
    gaps = dict(tool=[], helper=[])
    longer = dict(tool=[], helper=[])
    inside, table, answers = [], [], {}
    for turn in range(a.rounds):
        for i, plan in enumerate(plans):
            both = {}
            ways = [('tool', lambda: touch_tool(emulator, plan)), ('helper', lambda: helper.play(plan['events']))]
            for who, play in ways if (i + turn) % 2 else ways[::-1]:
                rows, answer = recorded(emulator, f'{who}-{turn}-{i}', play)
                both[who] = rows
                when = [int(r['time']) for r in rows]
                gaps[who] += [q - p for p, q in zip(when[:-1], when[1:-1])]   # without the UP: it follows the last MOVE at once
                longer[who].append((when[-1] - when[0] - plan['ms']) / (len(plan['events']) - 2) if when else float('nan'))
                wrong = down_time(rows)
                if wrong:
                    bad.add((turn, plan['name']))
                    print(plan['name'], who, 'DOWN TIME:', wrong)
                if who == 'helper':
                    said = answer
                    word = answer.split()[0]
                    answers[word] = answers.get(word, 0) + 1
                    if word not in ('sent', 'late'):   # late: the whole list went in, but not on time (a busy PC): the events are compared, and the table says it
                        bad.add((turn, plan['name']))
                        print('helper:', answer)
                    else:
                        inside.append([int(n) for n in answer.split()[1:]])
                if a.out:
                    Path(a.out).mkdir(parents=True, exist_ok=True)
                    (Path(a.out) / f'{who}-{turn}-{i}.json').write_text(json.dumps(rows), encoding='utf-8')
            real = {who: int(rows[-1]['time']) - int(rows[0]['time']) if rows else -1 for who, rows in both.items()}
            mine = inside[-1] if said.split()[0] in ('sent', 'late') else None
            table.append((plan['name'], len(plan['events']), plan['ms'], mine[3] / 1000 if mine else float('nan'), real['helper'], real['tool'], mine[4] / 1000 if mine else float('nan'), said.split()[0]))
            events += len(plan['events'])
            wanted = [({'d': '0', 'm': '2', 'u': '1'}[k], x, y) for _, k, x, y in plan['events']]
            for who, rows in both.items():
                points = [(r['action'], float(r['x']), float(r['y'])) for r in rows]
                if len(points) != len(wanted) or any(p[0] != w[0] or (w[1] is not None and p[1:] != (w[1], w[2])) for p, w in zip(points, wanted)):
                    bad.add((turn, plan['name']))
                    print(plan['name'], who, f'not the list: {len(points)} events for {len(wanted)}')
            one, two = ([{k: v for k, v in r.items() if k not in OWN} for r in both[w]] for w in ('tool', 'helper'))
            if one != two:
                bad.add((turn, plan['name']))
                print(plan['name'], 'DIFFERENT', next(((p, q) for p, q in zip(one, two) if p != q), (len(one), len(two))))
            for who, rows in both.items():
                for r in rows:
                    for k, v in r.items():
                        if k not in ('time', 'since_down', 'x', 'y'):
                            seen.setdefault(k, {}).setdefault(who, set()).add(v)
    print(f'lists {len(plans) * a.rounds}, events {events} each, lists that are not equal: {len(bad)}')
    print('| Field | Touch tool | Helper |\n|---|---|---|')
    for k, v in seen.items():
        print(f"| {k} | {' '.join(sorted(v['tool']))} | {' '.join(sorted(v['helper']))} |")
    for who in gaps:
        print(f'gap before a MOVE, ms, {who}: {spread(gaps[who])}; more than planned for each event: {spread(longer[who])}')
        print('  whole ms:', dict(sorted((g, gaps[who].count(g)) for g in set(gaps[who]))))
    print('helper answers:', answers)
    print('| List | Events | Planned ms | Helper ms (its clock, before the DOWN to after the UP) | Helper ms (event times) | Tool ms (event times) | Helper: latest event, ms | Helper says |\n|---|---|---|---|---|---|---|---|')
    for name, count, planned, own, helper_ms, tool_ms, latest, word in table:
        print(f'| {name} | {count} | {planned} | {own:.1f} | {helper_ms} | {tool_ms} | {latest:.2f} | {word} |')
    print(f'| SUM | {sum(t[1] for t in table)} | {sum(t[2] for t in table)} | {sum(t[3] for t in table):.1f} | {sum(t[4] for t in table)} | {sum(t[5] for t in table)} | max {max(t[6] for t in table):.2f} | |')
    if inside:
        print('helper, its own clock: real minus planned for each list, ms:', spread([n[3] / 1000 - n[2] for n in inside]), '| latest event, ms:', spread([n[4] / 1000 for n in inside]),
              '| shortest gap of a list, ms:', spread([n[5] / 1000 for n in inside]), '| longest gap of a list, ms:', spread([n[6] / 1000 for n in inside]))
    print('helper ended with', helper.quit())
    return 1 if bad else 0


def tool_capture(emulator, raw_command, bytes_, wait_s=0.0):
    """(picture, seconds to the last byte of the picture, did the shell line end by itself in WAIT_S). On a still screen it ends only when the screen changes, so the screen is then drawn again."""
    begin = time.monotonic()
    proc = sp.Popen(emulator.adb + ['exec-out', raw_command], stdout=sp.PIPE, bufsize=0)
    data = bytearray()
    while len(data) < bytes_:
        part = proc.stdout.read(bytes_ - len(data))
        if not part:
            break
        data += part
    took = time.monotonic() - begin
    try:
        proc.wait(wait_s)
        return bytes(data), took, True
    except sp.TimeoutExpired:
        for _ in range(5):
            emulator.shell(f'am start -n {SCREEN}/.RecorderActivity -e name capture')
            try:
                proc.wait(2)
                break
            except sp.TimeoutExpired:
                continue
        return bytes(data), took, False
    finally:
        proc.stdout.close()


def capture(a):
    import drag
    emulator = Emulator(a.serial)
    emulator.install()
    helper = Helper(emulator)
    print(helper.hello)
    for moving in (False, True):
        emulator.screen('capture', moving)
        time.sleep(3)
        tool, ours, tool_s, ours_s, state_s = [], [], [], [], []
        for _ in range(a.runs):
            t = time.monotonic()
            answer, stamp, number, data = helper.capture()
            ours_s.append(time.monotonic() - t)
            ours.append(data)
            t = time.monotonic()
            helper.ask('check')
            state_s.append(time.monotonic() - t)
            if not moving:
                data, took, ended = tool_capture(emulator, drag.RAW_COMMAND, drag.RAW_BYTES, 5.0 if len(tool) < 2 else 0.0)
                tool.append(data)
                tool_s.append(took)
                if len(tool) <= 2:
                    print('  shell line of drag.py on the still screen: ended by itself in 5 s after the picture:', ended)
                time.sleep(0.5)
        print(f'moving {moving}: last answer `{answer}` stamp {stamp} number {number}; sizes {sorted(set(map(len, ours)))}')
        print('  helper, capture with the state, s:', spread(ours_s), '| state alone:', spread(state_s))
        if tool:
            print('  shell line of drag.py, to the last byte of the picture, s:', spread(tool_s))
            print('  different pictures: helper', len(set(ours)), 'tool', len(set(tool)), 'together', len(set(ours + tool)))
        print('  recorders left:', emulator.shell('ps -A | grep -c screenrecord || true'))
    print('helper ended with', helper.quit())


def app(a):
    """The production RootHelper against the production helper. Only `su` is another command: this image has no root, so Probe puts `uid 0` into the first line (its own launch command)."""
    emulator = Emulator(a.serial)
    emulator.install()
    helper, probe = (emulator.shell(f'pm path {name}').removeprefix('package:') for name in (APP, SCREEN))
    plans = json.loads((ROOT / 'bridge' / 'golden' / 'touch-events.json').read_text(encoding='utf-8'))['plans']
    plan = next(p for p in plans if p['ms'] > 1000)
    events = ','.join(f'{ms} u' if kind == 'u' else f'{ms} {kind} {x} {y}' for ms, kind, x, y in plan['events'])
    bad = 0
    for mode in ('no-root', 'all', 'die'):
        def play(mode=mode):
            return emulator.shell(f"CLASSPATH='{probe}' app_process / {SCREEN}.Probe '{helper}' {mode} {a.runs} '{events}' 2>&1; true")
        rows, answer = recorded(emulator, f'app-{mode}', play)
        print(f'--- {mode}\n{answer}')
        if mode == 'die':
            print('(the app side ended itself: for the helper this is a closed pipe. It is NOT a force stop: the helper is a child of the shell here, outside every group of an app)')
        points = [(int(r['action']), float(r['x']), float(r['y'])) for r in rows]
        if mode == 'no-root':
            good = not rows
        else:
            good = len(points) == len(plan['events']) and points[-1][0] == 1 and points[1:-1] == [(2, x, y) for _, _, x, y in plan['events'][1:-1]]
        time.sleep(1)
        left = emulator.shell("ps -A -o NAME,ARGS | grep -E 'app_process|screenrecord' | grep -v grep || true")
        print(f"events on the screen {len(points)} of {len(plan['events'])}, {'right' if good else 'WRONG'}; processes left: {left or 'none'}")
        bad += not good or bool(left)
    return 1 if bad else 0


def group(a):
    """What a force stop does to a helper that is a child of the app. Only the recorder app is stopped by force; no helper touches here."""
    emulator = Emulator(a.serial)
    emulator.install()
    helper = emulator.shell(f'pm path {APP}').removeprefix('package:')
    emulator.shell(f'rm -f {FILES}/group.txt')
    emulator.shell(f"am start -W -n {SCREEN}/.RecorderActivity -e name group -e group '{helper}'")
    for _ in range(100):
        text = emulator.shell(f'cat {FILES}/group.txt 2>/dev/null || true')
        if text:
            break
        time.sleep(0.2)
    print(text or 'NO ANSWER of the recorder app')
    find = "ps -A -o PID,PPID,USER,ARGS | grep -E 'sleep 600|app_process / dev.autospinner' | grep -v grep || true"
    before = emulator.shell(find)
    print('children of the app before the force stop:\n' + (before or 'none'))
    emulator.shell(f'am force-stop {SCREEN}')
    time.sleep(0.5)
    after = emulator.shell(find)
    print('0.5 s after `am force-stop`:', after or 'none')
    outside = Helper(emulator)
    print('for comparison, the helper as a child of the adb shell:', outside.hello, '|', outside.ask('where'))
    outside.quit()
    good = 'the check for that child: it is a child of the app; by its groups alone: it is in a control group of the app' in text and 'sleep 600' in before and not after
    print('RIGHT' if good else 'WRONG')
    return 0 if good else 1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('test', choices=('touch', 'capture', 'app', 'group'))
    p.add_argument('--serial', required=True)
    p.add_argument('--maatouch')
    p.add_argument('--plans', type=int, default=24)
    p.add_argument('--rounds', type=int, default=1)
    p.add_argument('--runs', type=int, default=10)
    p.add_argument('--out')
    a = p.parse_args()
    if a.test == 'touch' and not a.maatouch:
        p.error('--maatouch FILE: a copy of the installed touch tool')
    return globals()[a.test](a)


if __name__ == '__main__':
    sys.exit(main())
