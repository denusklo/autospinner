"""Touch geometry and scheduled delays. No device access."""
from dataclasses import dataclass
import os
import re


@dataclass(frozen=True)
class Profile:
    name: str
    steps: int
    pause_ms: int
    dwell: int

    def __post_init__(self):
        if (any(type(n) is not int for n in (self.steps, self.pause_ms, self.dwell)) or
                not (3 <= self.steps <= 16 and 5 <= self.pause_ms <= 30 and 0 <= self.dwell <= 8)):
            raise ValueError('Invalid touch profile: use 3 to 16 points, 5 to 30 ms and 0 to 8 dwell points.')


CONSERVATIVE = Profile('conservative', 10, 15, 4)
FAST = Profile('fast', 4, 8, 1)


def selected():
    name = os.environ.get('TOS_DRAG_PROFILE', 'conservative')
    for profile in (CONSERVATIVE, FAST):
        if name == profile.name:
            return profile
    m = re.fullmatch(r'custom:([1-9][0-9]?):([1-9][0-9]?):([0-9])', name)
    if m:
        return Profile(name, *map(int, m.groups()))
    raise ValueError('Invalid TOS_DRAG_PROFILE. Use conservative, fast, or custom:steps:pause_ms:dwell.')


def points(path, profile=CONSERVATIVE):
    previous = None
    for (x, y), (u, v) in zip(path, path[1:]):
        direction = (u-x, v-y)
        if previous is not None and previous != direction:
            for _ in range(profile.dwell):
                yield 90+180*x, 1330+180*y
        for j in range(profile.steps):
            distance = (180*j + profile.steps//2) // profile.steps
            yield 90+180*x+distance*(u-x), 1330+180*y+distance*(v-y)
        previous = direction
    yield 90+180*path[-1][0], 1330+180*path[-1][1]
