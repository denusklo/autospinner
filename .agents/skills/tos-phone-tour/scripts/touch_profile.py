"""Touch geometry and scheduled delays. No device access."""
from dataclasses import dataclass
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

    def __post_init__(self):
        if (any(type(n) is not int for n in (self.steps, self.pause_ms, self.dwell, self.end_hold)) or
                not (3 <= self.steps <= 16 and 5 <= self.pause_ms <= 30 and 0 <= self.dwell <= 8 and 0 <= self.end_hold <= 12)):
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


# Work order 59: the route limit in cells for a move time. The solver must never return a route that the drag cannot finish.
# Per cell the finger sends `steps` packets, `pause_ms` apart; a turn of direction adds `dwell` packets. An ordinary route
# turns on about 71% of its cells (measured on 191 saved arena plan logs with 10 or more moves: 3520 turns in 4979 cell pairs),
# and the last cell is held `end_hold` packets before UP.
# conservative: 15 * (10 + 4 * 0.71) = 192 ms per cell; fast-hold: 8 * (4 + 1 * 0.71) = 38 ms per cell (+ 48 ms end hold).
DEFAULT_MOVE_TIME_MS = 5000   # the game's move time when the plan does not name another one
TURN_SHARE = 0.71


def ms_per_cell(profile):
    return profile.pause_ms * (profile.steps + profile.dwell * TURN_SHARE)


def max_moves(move_time_ms=None, profile=None):
    """Most cells a route may have so that the scheduled drag fits MOVE_TIME_MS (default 5000) with PROFILE (default: selected)."""
    profile = profile or selected()
    time_ms = DEFAULT_MOVE_TIME_MS if move_time_ms is None else move_time_ms
    if type(time_ms) is not int or not 1000 <= time_ms <= 60000:
        raise ValueError('Invalid move time: use 1000 to 60000 ms.')
    return min(999, max(1, int((time_ms - profile.end_hold * profile.pause_ms) // ms_per_cell(profile))))


def selected():
    name = os.environ.get('TOS_DRAG_PROFILE', 'conservative')
    for profile in (CONSERVATIVE, FAST, FAST_HOLD):
        if name == profile.name:
            return profile
    m = re.fullmatch(r'custom:([1-9][0-9]?):([1-9][0-9]?):([0-9])', name)
    if m:
        return Profile(name, *map(int, m.groups()))
    raise ValueError('Invalid TOS_DRAG_PROFILE. Use conservative, fast, fast-hold, or custom:steps:pause_ms:dwell.')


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
