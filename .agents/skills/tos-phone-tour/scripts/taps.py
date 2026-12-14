"""After-release taps on the team portraits (work order 88). No device access in this module.

The 心動值 teams launch a 攻略 hit by a tap on the glowing portrait of a member with 100 or more, AFTER the release, during the dissolve
(emulator, EMU-HEART-REPORT.md: a tap before the move opens the skill dialog; a tap after a move that dissolves nothing does nothing).
drag.py sends the taps in the SAME MaaTouch session as the move, after the UP packet (device schedule: the phone's own sleep lines
make the delay and the gaps; host schedule: the host sleeps between the writes, as it does for the move). No second adb call.

Options of the live drag (all optional; without taps nothing changes):
  --launch-slots 1,2,6          team slots whose portrait is tapped (the tool takes the points from the layout: geometry.json "portraits")
  --after-release-taps "x,y ..."  screen points instead of slots (at most 6; every point must be inside a portrait box)
  --tap-delay-ms N              from the UP to the first tap's DOWN (default 100: the launch window is very short)
  --tap-gap-ms N                from a tap's UP to the next DOWN (default 40; sequence mode)
  --tap-mode sequence|together  sequence: one contact, taps one after the other; together: one contact per portrait, all DOWN in one commit, all UP in one commit
  --tap-hold-ms N               DOWN to UP of one tap (default 60)
  --launch-min-groups N         the plan's first batch must have at least N groups (default 2: a longer dissolve window); with fewer
                                groups the drag is refused before any touch
Guards (all before the first touch): at most 6 taps; every point inside a portrait box (never the board, never a button); the plan must
state its first-batch groups (the `first=N` of its SOLVE line) and reach --launch-min-groups; the gate capture must show portrait art at
every point (portrait_check: a dialog, a dark screen or another scene refuses). The taps are never before the release packet (they are
written after it) and are never sent when the drag was refused (nothing is sent then).
"""
from dataclasses import dataclass
import json
import re

import touch_profile  # noqa: F401  (puts phone/tools on sys.path for layout)
import layout

MAX_TAPS = 6
# The launch window is very short (emulator, commander 2026-12-14: with 1 combo a tap 0.1 to 0.2 s after the release fired, 0.3 s and later did not; with 3 combos
# taps at 0.2 / 0.35 / 0.5 s fired all three once and only the first another time): early defaults, a small gap, and a mode with all contacts down together.
DELAY_MS, GAP_MS, HOLD_MS = 100, 40, 60
DELAY_RANGE, GAP_RANGE, HOLD_RANGE = (0, 3000), (10, 2000), (30, 200)
MODES = ('sequence', 'together')
MIN_GROUPS_DEFAULT = 2
# portrait_check: the patch around a tap point must show art (the std of the colours) and not be dark (a dialog dims the row, a result screen is black).
PATCH_HALF = 20            # in the 540x1170 gate frame (40x40 pixels = 80x80 screen pixels)
MIN_STD, MAX_DARK = 30.0, 0.10


class TapError(ValueError):
    """Bad tap options or a tap guard that refuses. No touch."""


@dataclass(frozen=True)
class TapSpec:
    points: tuple          # ((x, y), ...) screen points
    slots: tuple = ()      # the slots that they were derived from (empty for explicit points)
    delay_ms: int = DELAY_MS
    gap_ms: int = GAP_MS
    hold_ms: int = HOLD_MS
    min_groups: int = MIN_GROUPS_DEFAULT
    mode: str = 'sequence'  # sequence: one contact, one tap after the other; together: one contact per tap, all down in one commit, all up in one commit


def _int(value, name, low, high):
    if not re.fullmatch(r'[0-9]{1,5}', str(value)) or not low <= int(value) <= high:
        raise TapError(f'{name} must be a whole number {low} to {high}.')
    return int(value)


def validate_points(points):
    lay = layout.load()
    if not 1 <= len(points) <= MAX_TAPS:
        raise TapError(f'Use 1 to {MAX_TAPS} taps.')
    for x, y in points:
        if not lay.is_portrait_point(x, y):
            raise TapError(f'Tap point {x},{y} is not inside a portrait box (portrait row y {lay.portraits()["top"]} to '
                           f'{lay.portraits()["bottom"]}). Taps go to portraits only, never to the board or a button.')
    return tuple(points)


def take_options(args):
    """(remaining args, TapSpec or None). Raises TapError for a bad value."""
    names = ('--launch-slots', '--after-release-taps', '--tap-delay-ms', '--tap-gap-ms', '--tap-hold-ms', '--launch-min-groups', '--tap-mode')
    rest, found, i = [], {}, 0
    while i < len(args):
        a = args[i]
        if isinstance(a, str) and '=' in a and a.split('=', 1)[0] in names:   # --name=value (drag.main also gets Path objects from the tests)
            a, value = a.split('=', 1)
            if a in found:
                raise TapError(f'{a} needs one value, once.')
            found[a] = value
            i += 1
            continue
        if a in names:
            if a in found or i + 1 == len(args):
                raise TapError(f'{a} needs one value, once.')
            found[a] = args[i + 1]
            i += 2
            continue
        rest.append(a)
        i += 1
    if not found:
        return rest, None
    if '--launch-slots' in found and '--after-release-taps' in found:
        raise TapError('Use --launch-slots or --after-release-taps, not both.')
    lay = layout.load()
    slots = ()
    if '--launch-slots' in found:
        raw = found['--launch-slots']
        if not re.fullmatch(r'[1-6](,[1-6]){0,5}', raw) or len(set(raw.split(','))) != len(raw.split(',')):
            raise TapError('--launch-slots: team slots 1 to 6 joined by commas, each once (slot 6 is the ally).')
        slots = tuple(int(s) for s in raw.split(','))
        points = tuple(lay.portrait_center(s) for s in slots)
    elif '--after-release-taps' in found:
        parts = found['--after-release-taps'].split()
        if not parts or any(not re.fullmatch(r'[0-9]{1,4},[0-9]{1,4}', p) for p in parts):
            raise TapError('--after-release-taps: screen points "x,y x,y ..." (a quoted list).')
        points = tuple(tuple(int(v) for v in p.split(',')) for p in parts)
    else:
        raise TapError('Tap timing options need --launch-slots or --after-release-taps.')
    validate_points(points)
    mode = found.get('--tap-mode', 'sequence')
    if mode not in MODES:
        raise TapError('--tap-mode is sequence or together.')
    spec = TapSpec(points, slots,
                   _int(found.get('--tap-delay-ms', DELAY_MS), '--tap-delay-ms', *DELAY_RANGE),
                   _int(found.get('--tap-gap-ms', GAP_MS), '--tap-gap-ms', *GAP_RANGE),
                   _int(found.get('--tap-hold-ms', HOLD_MS), '--tap-hold-ms', *HOLD_RANGE),
                   _int(found.get('--launch-min-groups', MIN_GROUPS_DEFAULT), '--launch-min-groups', 1, 9),
                   mode)
    return rest, spec


def events(spec):
    """The tap events as (ms after the drag's UP, kind, points): sequence: DOWN of tap 1 at delay_ms, its UP hold_ms later, the next DOWN gap_ms
    after that UP; together: ONE DOWN of all points at delay_ms and ONE UP hold_ms later."""
    if spec.mode == 'together':
        return [(spec.delay_ms, 'd', tuple(spec.points)), (spec.delay_ms + spec.hold_ms, 'u', tuple(spec.points))]
    out, t = [], spec.delay_ms
    for point in spec.points:
        out.append((t, 'd', (point,)))
        t += spec.hold_ms
        out.append((t, 'u', (point,)))
        t += spec.gap_ms
    return out


def packets(spec):
    """The same as MaaTouch text: [(ms after the UP, bytes, kind, number of contacts)]. A packet ends with the commit line `c`.
    sequence: contact 0 each time. together: contacts 0 to n-1, every `d` line, then one `c`; later every `u` line, then one `c`."""
    out = []
    for t, kind, pts in events(spec):
        if spec.mode == 'together':
            body = ''.join((f'd {i} {x} {y} 100\n' if kind == 'd' else f'u {i}\n') for i, (x, y) in enumerate(pts))
        else:
            body = f'd 0 {pts[0][0]} {pts[0][1]} 100\n' if kind == 'd' else 'u 0\n'
        out.append((t, (body + 'c\n').encode(), kind, len(pts)))
    return out


def release_packet(spec):
    """What releases every contact of the taps (after a fault with a finger down)."""
    n = len(spec.points) if spec.mode == 'together' else 1
    return (''.join(f'u {i}\n' for i in range(n)) + 'c\n').encode()


def end_ms(spec):
    """ms after the drag's UP of the last tap's UP."""
    return events(spec)[-1][0]


def plan_groups(plan_text):
    """First-batch groups that the plan states: the `first=N` of the SOLVE line, else None."""
    found = re.findall(r'^\[TOS\] SOLVE .*?\bfirst=(\d+)\b', plan_text, re.M)
    return int(found[-1]) if len(found) == 1 else None


def check_plan(plan_text, spec):
    groups = plan_groups(plan_text)
    if groups is None:
        raise TapError('The plan does not state its first-batch groups (no single [TOS] SOLVE line with first=N): taps are refused. No touch.')
    if groups < spec.min_groups:
        raise TapError(f'The release board has {groups} group(s) in the first batch, --launch-min-groups wants {spec.min_groups} '
                       f'(the dissolve is the window for the taps; none dissolving means a tap does nothing). Taps refused. No touch.')
    return groups


def portrait_check(frame, points):
    """Gate frame (540x1170 BGR): every tap point must show portrait art. Raises TapError. Returns the measures."""
    import numpy as np
    out = []
    for x, y in points:
        cx, cy = x // 2, y // 2
        patch = frame[cy - PATCH_HALF:cy + PATCH_HALF, cx - PATCH_HALF:cx + PATCH_HALF].astype(float)
        if patch.size == 0:
            raise TapError(f'Tap point {x},{y} is outside the capture. No touch.')
        std = float(patch.reshape(-1, 3).std(axis=0).mean())
        dark = float((patch.max(axis=2) < 40).mean())
        out.append((x, y, round(std, 1), round(dark, 2)))
        if std < MIN_STD or dark > MAX_DARK:
            raise TapError(f'The screen shows no portrait at {x},{y} (colour spread {std:.1f}, dark share {dark:.2f}): a dialog, a dark screen or another scene. Taps refused. No touch.')
    return out


def describe(spec, plan_text=None, up_ms=None):
    """A JSON-able description for the dry mode. up_ms: the scheduled ms of the drag's UP after DOWN (None when not known)."""
    verdict, groups = 'allowed', None
    if plan_text is not None:
        try:
            groups = check_plan(plan_text, spec)
        except TapError as error:
            verdict = f'refused: {error}'
    ev = events(spec)
    return dict(slots=list(spec.slots), points=[list(p) for p in spec.points], delay_ms=spec.delay_ms, gap_ms=spec.gap_ms, hold_ms=spec.hold_ms,
                min_groups=spec.min_groups, mode=spec.mode, plan_first_batch_groups=groups, verdict=verdict,
                events_after_up_ms=[[t, k, [list(p) for p in pts]] for t, k, pts in ev],
                events_after_down_ms=None if up_ms is None else [[round(up_ms + t, 1), k, [list(p) for p in pts]] for t, k, pts in ev])


def dumps(value):
    return json.dumps(value, ensure_ascii=False)
