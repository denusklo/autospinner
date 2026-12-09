"""Touch geometry and scheduled delays. No device access."""
from dataclasses import dataclass, field, replace
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
import layout  # board geometry, HUD regions and anchors of the game version in layouts/CURRENT


@dataclass(frozen=True)
class Profile:
    name: str
    steps: int
    pause_ms: int
    dwell: int
    end_hold: int = 0  # extra repeats of the final cell centre before UP (each waits pause_ms)
    end_rest_ms: int = 0  # one rest on the final cell between the last MOVE and UP (no extra packets)
    why: str = field(default='', compare=False)  # how the profile was chosen (log text, not part of the schedule)

    def __post_init__(self):
        if (any(type(n) is not int for n in (self.steps, self.pause_ms, self.dwell, self.end_hold, self.end_rest_ms)) or
                not (3 <= self.steps <= 16 and 5 <= self.pause_ms <= 30 and 0 <= self.dwell <= 8 and 0 <= self.end_hold <= 12
                     and 0 <= self.end_rest_ms <= 400)):
            raise ValueError('Invalid touch profile: use 3 to 16 points, 5 to 30 ms and 0 to 8 dwell points.')


CONSERVATIVE = Profile('conservative', 10, 15, 4)
FAST = Profile('fast', 4, 8, 1)
# fast plus a rest on the final cell before UP. Live data 2026-12-09 (WEAPONS-ARENA-REPORT, Fast drag calibration):
# fast has 8 ms between packets and sends UP right after the last MOVE (measured down_to_up 28-52 ms above the
# schedule, so the last cell rest is about 0 ms in fast and conservative alike). The screen runs at 60 Hz (16.7 ms
# per frame, e2.mp4), so a last MOVE that is followed at once by UP can share one game frame with UP: in run10 e2
# only that last swap (2,0 -> 1,0) was lost, the 19 earlier ones were applied. 6 repeats x 8 ms = 48 ms = about
# 3 frames on the last cell. No start hold: no first-swap loss in 5 fast turns, the data shows no need.
FAST_HOLD = Profile('fast-hold', 4, 8, 1, 6)
# Work order 58. Live result 2026-12-09 (ARENA-1209-REPORT): fast-hold over USB 17 turns, 17 matches, 0 misses; over Wi-Fi
# 2 scored turns, 1 miss (c3a), and the host-side schedule was on time in both (down_to_up over the schedule: Wi-Fi
# +39 to +45 ms in 3 drags, USB median +45 ms, 29 to 136 ms in 17 drags). So the host did not make the miss; the arrival of the packets on the phone could.
# This candidate keeps the route between fast-hold and conservative (cell crossing 6 x 12 = 72 ms against 32 ms and
# 150 ms; each step is 30 px, not 45 px, so a delay of d ms moves the finger by 2.5 px/ms, not 5.6 px/ms) and rests
# 200 ms on the last cell before UP (about 12 frames of 16.7 ms; fast-hold has 48 ms). 200 ms is the middle of the
# 150 to 250 ms range of the order: longer than the usual Wi-Fi delay burst, still a small part of a turn. A candidate:
# it needs a live sample over Wi-Fi. It is not a measured safe speed.
WIFI_HOLD = Profile('wifi-hold', 6, 12, 2, 0, 200)
PROFILES = (CONSERVATIVE, FAST, FAST_HOLD, WIFI_HOLD)
USAGE = ('Invalid TOS_DRAG_PROFILE. Use conservative, fast, fast-hold, wifi-hold, '
         'or custom:steps:pause_ms:dwell.')

USB_SERIAL = re.compile(r'[A-Za-z0-9]+')


def is_wifi(serial):
    """Wi-Fi ADB: IP:port, host:port, or an mDNS name. Same rule as the post-drag observer."""
    return bool(serial) and bool(re.search(r':\d+$|_adb-tls-connect\._tcp\.?$', serial))


def named(name):
    for profile in PROFILES:
        if name == profile.name:
            return profile
    m = re.fullmatch(r'custom:([1-9][0-9]?):([1-9][0-9]?):([0-9])', name)
    if m:
        return Profile(name, *map(int, m.groups()))
    raise ValueError(USAGE)


def selected():
    """The profile of TOS_DRAG_PROFILE, else conservative. Tools with their own timing (freeze guard) use this."""
    if 'TOS_DRAG_PROFILE' in os.environ:
        name = os.environ['TOS_DRAG_PROFILE']
        return replace(named(name), why=f'TOS_DRAG_PROFILE={name} (explicit)')
    return replace(CONSERVATIVE, why='default conservative (TOS_DRAG_PROFILE not set)')


def choose(serial):
    """Profile for one drag. An explicit TOS_DRAG_PROFILE always wins. Otherwise USB serial: fast-hold,
    Wi-Fi serial (IP:port): wifi-hold, anything else: conservative. The profile carries the reason in .why."""
    if 'TOS_DRAG_PROFILE' in os.environ:
        return selected()
    if not serial:
        return replace(CONSERVATIVE, why='default conservative (no serial, transport unknown)')
    if is_wifi(serial):
        return replace(WIFI_HOLD, why=f'default for Wi-Fi serial {serial} (wifi-hold, candidate: needs a live sample)')
    if USB_SERIAL.fullmatch(serial) and not serial.startswith('emulator'):
        return replace(FAST_HOLD, why=f'default for USB serial {serial} (fast-hold: 17 of 17 turns over USB, 2026-12-09)')
    return replace(CONSERVATIVE, why=f'default conservative (serial {serial} is neither USB nor Wi-Fi)')


def points(path, profile=CONSERVATIVE):
    cell = layout.load().board()['cell']
    previous = None
    for (x, y), (u, v) in zip(path, path[1:]):
        direction = (u-x, v-y)
        if previous is not None and previous != direction:
            for _ in range(profile.dwell):
                yield layout.cell_center(x, y)
        for j in range(profile.steps):
            distance = (cell*j + profile.steps//2) // profile.steps
            cx, cy = layout.cell_center(x, y)
            yield cx+distance*(u-x), cy+distance*(v-y)
        previous = direction
    for _ in range(1 + profile.end_hold):
        yield layout.cell_center(*path[-1])


def timeline(coords, profile):
    """DOWN, MOVEs and UP of one drag as (ms after DOWN, kind, x, y). MOVE n is pause_ms after MOVE n-1; UP follows the
    last MOVE by end_rest_ms (at once when it is 0). The host sleeps these gaps one by one (USB), or the phone does
    (device schedule, drag.py)."""
    coords = list(coords)
    events = [(0, 'd', *coords[0])]
    for n, (x, y) in enumerate(coords[1:], 1):
        events.append((n * profile.pause_ms, 'm', x, y))
    events.append((events[-1][0] + profile.end_rest_ms, 'u', None, None))
    return events


def packet(kind, x=None, y=None):
    if kind == 'u':
        return b'u 0\nc\n'
    return f'{kind} 0 {x} {y} 100\nc\n'.encode()


def end_ms(profile):
    """Fixed time after the last cell centre is first reached, before UP: the repeats (end_hold x pause_ms) and the rest.
    A route limit for a move time must subtract this (work order 59 max_moves: review 58, M2)."""
    return profile.end_hold * profile.pause_ms + profile.end_rest_ms
