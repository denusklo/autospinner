"""After-release taps on the team portraits (work order 88). No device access in this module.

The 心動值 teams launch a 攻略 hit by a tap on the glowing portrait of a member with 100 or more, AFTER the release, during the dissolve
(emulator, EMU-HEART-REPORT.md: a tap before the move opens the skill dialog; a tap after a move that dissolves nothing does nothing).
drag.py sends the taps in the SAME MaaTouch session as the move, after the UP packet, on the HOST schedule over USB only (the host sleeps between the writes, as it does for
the move). No second adb call. Taps are REFUSED over Wi-Fi and on the device schedule (review H1: a tap's DOWN and UP would be in different host writes and no layer releases
the tap contact after a fault). A tap that is more than 100 ms late is DROPPED, never sent (review M3). After the taps the portrait row must still be visible, else exit 3 (M5).

THE MEASURED RULE (emulator numbers, "Window test with in-stream taps" and a second take; NOT measured on the phone):
  the drag's `u 0` and its commit; wait 60 ms; then ONE tap per charged portrait, 250 ms apart from start to start
  (`d <n> x y 50`, commit, 30 ms, `u <n>`, commit; a tap of its own contact number 1, 2, ...); wait about 300 ms after the last UP, then close the stream.
  Gaps: 100, 200, 250 and 350 ms fired 3 of 3; 110 ms fired only 1 of 3 in the second take; 40 ms did not fire. Not working: a tap in the release
  commit (D = 0); simultaneous contacts (only the first fires). The window: with a 1-group move the last tap must START within about 600 ms (2 taps
  at 250 ms); 3 taps need a plan of 3 or more groups (the window is longer with cascades: about 1000 ms). Those limits are PARAMETERS (see below).
HARD RULE: NEVER more than one contact down at the same time. Simultaneous contacts left a pointer stuck in the Android InputDispatcher
("Invalid DOWN event - pointers already down"): ALL input was blocked until a reboot. There is no mode for simultaneous taps; `check_single_contact`
refuses any stream with two contacts down, and drag.py checks the stream before the first touch and `dumpsys input` for a stuck pointer after the move.

Options of the live drag (all optional; without taps nothing changes):
  --launch-slots 1,2,6          team slots whose portrait is tapped (the tool takes the points from the layout: geometry.json "portraits")
  --after-release-taps "x,y ..."  screen points instead of slots (at most 6; every point must be inside a portrait box)
  --tap-delay-ms N              from the UP to the first tap's DOWN (default 60)
  --tap-gap-ms N                from the DOWN of a tap to the DOWN of the next (default 250; 100 to 350: 40 ms did not fire, 110 ms fired 1 of 3 once)
  --tap-hold-ms N               DOWN to UP of one tap (default 30)
  --launch-min-groups N         the plan's first batch must have at least N groups (default 2); with fewer groups the drag is refused before any touch
  window limits (emulator numbers, parameters): --tap-window-ms N (default 600: the last tap must start within N ms after the release for a plan with fewer
                                than --tap-cascade-groups groups), --tap-short-max N (default 2: most taps for such a plan), --tap-cascade-groups N (default 3),
                                --tap-window-cascade-ms N (default 1000: the last tap start for a plan with that many groups or more)
Guards (all before the first touch): at most 6 taps; every point inside a portrait box (never the board, never a button); the plan must state its
first-batch groups (the `first=N` of its SOLVE line) and reach --launch-min-groups; the taps must fit the window (last tap start <= 600 ms and at most 2
taps for a plan of 1 or 2 groups; <= 1000 ms and up to 6 taps for 3 or more groups); the gate capture must show portrait art at every point (portrait_check); the
stream must never have two contacts down. The taps are written after the UP and never when the drag was refused.
"""
from dataclasses import dataclass
import json
import re

import numpy as np

import route_limit
import touch_profile
import layout

MAX_TAPS = 6
# The window limits are EMULATOR numbers (commander, 2026-12-14): with a 1-group move the last tap had to start within about 600 ms (2 taps); 3 taps needed a plan
# of 3 or more groups (the window is longer with cascades). They are parameters of the live drag (--tap-window-ms ...), not facts about the phone.
WINDOW_MS = 600            # the last tap must START within this many ms after the release (plans with fewer than CASCADE_GROUPS groups)
SHORT_MAX_TAPS = 2         # most taps for such a plan
CASCADE_GROUPS = 3         # groups from which the window is the longer one and up to MAX_TAPS taps are allowed
CASCADE_WINDOW_MS = 1000   # the last tap start for a plan with CASCADE_GROUPS or more groups
# ABSOLUTE caps (review M4): no option can open the window past them (emulator numbers, kept stricter than the parameters' defaults allow to grow)
ABS_LAST_START_MS = 1000   # no tap DOWN later than this after the release, whatever the flags
ABS_SHORT_WINDOW_MS = 600  # --tap-window-ms may only lower the window of a plan with fewer groups
ABS_SHORT_MAX_TAPS = 3     # --tap-short-max may raise the taps of such a plan to 3 at most
ABS_MIN_CASCADE_GROUPS = 2 # --tap-cascade-groups may not go below 2
LATE_S = 0.1              # a tap DOWN that goes out more than this after its time is dropped, never sent (after the window it opens the skill dialog)
CLOSE_WAIT_S = 0.3         # wait after the last UP before the stream is closed (the emulator trial)
TAP_PRESSURE = 50          # the pressure of the measured stream lines (`d 1 90 1090 50`)
DELAY_MS, GAP_MS, HOLD_MS = 60, 250, 30
DELAY_RANGE, GAP_RANGE, HOLD_RANGE = (30, 300), (100, 350), (20, 100)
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
    window_ms: int = WINDOW_MS
    short_max_taps: int = SHORT_MAX_TAPS
    cascade_groups: int = CASCADE_GROUPS
    cascade_window_ms: int = CASCADE_WINDOW_MS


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


def last_start_ms(spec):
    """ms after the release at which the DOWN of the last tap goes out."""
    return spec.delay_ms + (len(spec.points) - 1) * spec.gap_ms


def validate_timing(spec):
    """The taps of one spec never overlap (each tap is up before the next goes down) and the last one starts inside the longest window (any plan)."""
    if spec.gap_ms < spec.hold_ms + 20:
        raise TapError(f'--tap-gap-ms {spec.gap_ms} is too short for a hold of {spec.hold_ms} ms: every tap must be up before the next one goes down.')
    if last_start_ms(spec) > ABS_LAST_START_MS:
        raise TapError(f'The last tap would start {last_start_ms(spec)} ms after the release; no flag opens the window past {ABS_LAST_START_MS} ms (emulator number). Taps refused.')
    if spec.window_ms > ABS_SHORT_WINDOW_MS or spec.cascade_window_ms > ABS_LAST_START_MS or spec.short_max_taps > ABS_SHORT_MAX_TAPS or spec.cascade_groups < ABS_MIN_CASCADE_GROUPS:
        raise TapError('A window limit is above its absolute cap (window <= 600 ms, cascade window <= 1000 ms, short max <= 3 taps, cascade groups >= 2). Taps refused.')


def take_options(args):
    """(remaining args, TapSpec or None). Raises TapError for a bad value."""
    names = ('--launch-slots', '--after-release-taps', '--tap-delay-ms', '--tap-gap-ms', '--tap-hold-ms', '--launch-min-groups',
             '--tap-window-ms', '--tap-short-max', '--tap-cascade-groups', '--tap-window-cascade-ms')
    rest, found, i = [], {}, 0
    while i < len(args):
        a = args[i]
        if isinstance(a, str) and a == '--tap-mode' or isinstance(a, str) and a.startswith('--tap-mode='):
            raise TapError('There is no --tap-mode: taps are always one after the other. Simultaneous contacts are forbidden (a pointer stuck in the InputDispatcher blocked all input).')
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
    if len(set(points)) != len(points):
        raise TapError('The same portrait point is given twice: one launch tap per member.')
    spec = TapSpec(points, slots,
                   _int(found.get('--tap-delay-ms', DELAY_MS), '--tap-delay-ms', *DELAY_RANGE),
                   _int(found.get('--tap-gap-ms', GAP_MS), '--tap-gap-ms', *GAP_RANGE),
                   _int(found.get('--tap-hold-ms', HOLD_MS), '--tap-hold-ms', *HOLD_RANGE),
                   _int(found.get('--launch-min-groups', MIN_GROUPS_DEFAULT), '--launch-min-groups', 1, 9),
                   _int(found.get('--tap-window-ms', WINDOW_MS), '--tap-window-ms', 100, ABS_SHORT_WINDOW_MS),
                   _int(found.get('--tap-short-max', SHORT_MAX_TAPS), '--tap-short-max', 1, ABS_SHORT_MAX_TAPS),
                   _int(found.get('--tap-cascade-groups', CASCADE_GROUPS), '--tap-cascade-groups', ABS_MIN_CASCADE_GROUPS, 9),
                   _int(found.get('--tap-window-cascade-ms', CASCADE_WINDOW_MS), '--tap-window-cascade-ms', 100, ABS_LAST_START_MS))
    validate_timing(spec)
    return rest, spec


def events(spec):
    """The tap events as (ms after the drag's UP, kind, point, contact): tap n goes DOWN at delay_ms + n x gap_ms and UP hold_ms later;
    contact numbers 1, 2, ... (the drag has contact 0); one tap is up before the next goes down."""
    out = []
    for n, point in enumerate(spec.points):
        t = spec.delay_ms + n * spec.gap_ms
        out.append((t, 'd', point, n + 1))
        out.append((t + spec.hold_ms, 'u', point, n + 1))
    return out


def packets(spec):
    """The same as MaaTouch text: [(ms after the UP, bytes, kind, contact)], each packet with its commit line `c`:
    `d <n> x y 50` + commit, then `u <n>` + commit (the lines of the measured stream)."""
    return [(t, (f'd {c} {p[0]} {p[1]} {TAP_PRESSURE}\nc\n' if kind == 'd' else f'u {c}\nc\n').encode(), kind, c) for t, kind, p, c in events(spec)]


def release_packet(contact):
    """What releases the contact of a tap whose finger may be down (after a fault)."""
    return f'u {contact}\nc\n'.encode()


def end_ms(spec):
    """ms after the drag's UP of the last tap's UP."""
    return events(spec)[-1][0]


def check_single_contact(stream):
    """THE HARD RULE: never more than one contact down at the same time. STREAM: MaaTouch text (bytes or str; `s<seconds>` sleep lines
    are skipped). Raises TapError at the first `d` while a contact is down, and at an unmatched `u`. Returns the number of DOWN lines."""
    text = stream.decode('ascii', 'replace') if isinstance(stream, (bytes, bytearray)) else stream
    down, downs = set(), 0
    for number, line in enumerate(text.splitlines(), 1):
        parts = line.split()
        if not parts or parts[0] in ('c', 'w') or parts[0].startswith('s'):
            continue
        if parts[0] == 'd' and len(parts) >= 2:
            if down:
                raise TapError(f'More than one contact would be down at the same time (line {number}: {line!r}, contact(s) {sorted(down)} still down). '
                               'Forbidden: a pointer stuck in the Android InputDispatcher blocked all input until a reboot. No touch.')
            down.add(parts[1]); downs += 1
        elif parts[0] == 'u' and len(parts) >= 2:
            if parts[1] not in down:
                raise TapError(f'Release of contact {parts[1]} that is not down (line {number}). No touch.')
            down.discard(parts[1])
    if down:
        raise TapError(f'The stream ends with contact(s) {sorted(down)} still down. No touch.')
    return downs


def plan_groups(plan_text):
    """First-batch groups that the plan states: the `first=N` of the SOLVE line, else None."""
    found = re.findall(r'^\[TOS\] SOLVE .*?\bfirst=(\d+)\b', plan_text, re.M)
    return int(found[-1]) if len(found) == 1 else None


def check_window(spec, groups):
    """The taps must fit the window of the plan (EMULATOR numbers, parameters of the spec): a plan with fewer than cascade_groups groups gets at most
    short_max_taps taps (2) and the last tap must start within window_ms (600); a plan with cascade_groups or more groups (3) gets up to 6 taps and the
    last tap must start within cascade_window_ms (1000: cascades make the window longer)."""
    n = len(spec.points)
    if groups >= spec.cascade_groups:
        limit, most = spec.cascade_window_ms, MAX_TAPS
    else:
        limit, most = spec.window_ms, spec.short_max_taps
    if n > most:
        raise TapError(f'{n} taps need a plan of {spec.cascade_groups} or more groups (this one has {groups}: at most {most} taps; emulator numbers). Taps refused. No touch.')
    if last_start_ms(spec) > limit:
        raise TapError(f'The last of {n} taps would start {last_start_ms(spec)} ms after the release; the window for a plan of {groups} group(s) is about {limit} ms '
                       f'(emulator number). Lower --tap-gap-ms or the number of taps. Taps refused. No touch.')


def check_plan(plan_text, spec):
    groups = plan_groups(plan_text)
    if groups is None:
        raise TapError('The plan does not state its first-batch groups (no single [TOS] SOLVE line with first=N): taps are refused. No touch.')
    if groups < spec.min_groups:
        raise TapError(f'The release board has {groups} group(s) in the first batch, --launch-min-groups wants {spec.min_groups} '
                       f'(the dissolve is the window for the taps; none dissolving means a tap does nothing). Taps refused. No touch.')
    check_window(spec, groups)
    return groups


# Work order 89 (item 8): which portraits still glow after the move. A member with 心動值 100 or more shows a red glow: a red frame and a red aura ABOVE the portrait
# (and a sword icon). Measured on the 540x1170 frame as the share of "red" pixels (R >= 70, R >= 1.6 G, R >= 1.4 B) in the band y 488-512 above the portrait of the slot:
# the three attackers (slots 1, 2, 6) read 0.23 to 0.59 when they glow on the dark background of 地獄級 and 諸神, and 0.10 to 0.24 on the BRIGHT background of the free custom
# stage (gods-night/m51..m75 after frames); a dark portrait reads 0.00 to 0.01 on both (review 89 round 2, H2: the first limit 0.12 sat inside the bright-background glow values).
# Over the 549 readings of slots 1, 2, 6 on the saved PNG frames of gods-night no value lies between 0.02 and 0.10. That holds for the PNG frames only (review 89 round 3, L4): the raw POST captures
# of m63 and m64 read 0.095 and 0.081 on slot 2 and the dark top of m34 (post) reads 0.018 on all three slots, so the real margins are 0.021 above GLOW_MIN and 0.002 below DARK_MAX (the sweep of 504
# frames and 1,512 readings found none between 0.02 and 0.06 and two between 0.06 and 0.10). A value in the gap is an error on the safe side: UNSURE. So: at GLOW_MIN or more = glowing, at DARK_MAX or less = dark,
# in between = UNSURE and the launch result is None (look at the phone). Slot 3 (琴里, red hair) reads 0.14 to 0.15 all the time: it is no attacker and is never looked at.
# The test reads the PICTURE: the tap stream cannot tell whether a launch fired (地獄級 W6 m98: taps=3/3 logged, banner 200兆, slot 2 still glowing).
GLOW_BAND = (488, 512)
GLOW_MIN = 0.06
DARK_MAX = 0.02
ATTACKER_SLOTS = (1, 2, 6)


def glow_shares(frame):
    """{slot: share of red pixels above the portrait} for the six slots of a 540x1170 BGR frame."""
    if getattr(frame, 'shape', None) != (1170, 540, 3):
        raise ValueError('The glow test reads a 540x1170 BGR battle frame.')
    band = frame[GLOW_BAND[0]:GLOW_BAND[1]].astype(int)
    b, g, r = band[..., 0], band[..., 1], band[..., 2]
    red = (r >= 70) & (r >= 1.6 * g) & (r >= 1.4 * b)
    out = {}
    for slot in range(1, 7):
        centre = 45 + 90 * (slot - 1)
        out[slot] = round(float(red[:, max(centre - 45, 0):min(centre + 45, 540)].mean()), 3)
    return out


# Work order 94 (item 1, issue #17): 十香 (slot 6, the official 公主 ‧ 夜刀神十香 as the ally) does NOT glow red-orange only. Measured on the 394 usable frames of gods-night (the after frames
# and the reference frames of 2026-12-14 to 2026-12-16; main folder, read only): her portrait has THREE looks and no value between them.
#   plain          no glow: the band above the portrait and the portrait ring have no red and little purple (under 100 hearts).
#   red-orange     the same aura and frame as 四糸乃 (100 to about 200 hearts).
#   pink-purple    a violet frame and a violet aura with sparkles, a heart outline above (about 200 hearts and more; it looks the same up to the cap 1000).
# The old reader looked for RED only: it read the purple look as "not charged" (m159, m178, m218, m198: the operator lost the count) and the red look as charged. The new reader asks for
# red OR purple, in the band above the portrait AND on the ring of the portrait (both must agree), says `not_charged` only when BOTH are plain and `unknown` for everything between.
# Evidence: the 396 usable frames split into 187 charged, 205 not_charged and 4 unknown (m34-after, the m35 reference frame and the m81 reference frame (an info popup): a dim row; m386-after: the VICTORY screen); none lies between the looks; against the recorded moves (launch of slot 6 and the operator's counts): every reference frame after
# a launch of 十香 is not_charged, every reference frame before one is charged; run 5 to 7: est 63 to 69 = not_charged, est 93 to 108 = charged (the count undercounts, see the profile).
# The pictures do NOT show 最後之劍 (hearts 1000 or more): the purple look is the same from about 200 to the cap. The sure source for that is the dialog of 十香 (the skill title is white
# when enabled, grey when not). A frame that has no portrait art (a dark or blank capture) or a row that a dialog dims (the gear menu: brightness 19 to 48 against 130 and more; 60 recorded dialog
# frames gave 55 unknown and 5 not_charged BEFORE the brightness limit: a dimmed row read as plain, a false `not_charged`) is `unknown`, never `not_charged`.
# charged means the gauge is 100 or more, NOT that a launch will land: m385 (共鳴 BOSS) showed her charged (red before, purple after) and nothing fired; slot 2 did nothing too.
TOHKA_SLOT = 6
TOHKA_BOX = (452, 538, 512, 590)      # x0, x1, y0, y1 of the portrait of slot 6 on the 540x1170 frame
TOHKA_BAND = (488, 512, 450, 540)     # y0, y1, x0, x1 of the aura band above it
TOHKA_RING = 6                        # pixels of the ring of the portrait
TOHKA_RED_BAND, TOHKA_RED_RING = 0.10, 0.15          # at or above both: the red-orange look
TOHKA_PURPLE_BAND, TOHKA_PURPLE_RING = 0.30, 0.28    # at or above both: the pink-purple look
TOHKA_PLAIN = dict(band_red=0.03, ring_red=0.05, band_pur=0.20, ring_pur=0.24)   # at or below ALL: plain. Recorded plain frames: 0.00, 0.03, 0.14, 0.20 (ring_pur up to 0.20 with a buff icon)
TOHKA_MIN_ART = 25.0                  # colour spread of the portrait: a blank or dark frame has none (the capture of a move in flight is black)
TOHKA_MIN_BRIGHT = 120.0              # mean brightness (max channel) of the portrait: a dialog (the gear menu, a skill dialog) dims the row to 19-48, an info popup over the row (m81) reads 101; battle frames read 130 or more. A dimmed row hides the glow: unknown


def tohka_shares(frame):
    """The measures of the portrait of slot 6 on a 540x1170 BGR frame: band_red, band_pur (the aura above), ring_red, ring_pur (the ring of the portrait), art (colour spread)."""
    if getattr(frame, 'shape', None) != (1170, 540, 3):
        raise ValueError('The reader of slot 6 needs a 540x1170 BGR battle frame.')
    x0, x1, y0, y1 = TOHKA_BOX
    box = frame[y0:y1, x0:x1].astype(int)
    b, g, r = box[..., 0], box[..., 1], box[..., 2]
    ring = np.zeros(box.shape[:2], bool)
    ring[:TOHKA_RING, :] = ring[-TOHKA_RING:, :] = ring[:, :TOHKA_RING] = ring[:, -TOHKA_RING:] = True
    red = (r >= 120) & (r >= 1.5 * g) & (r >= 1.3 * b)
    pur = (b >= 90) & (r >= 70) & (g < 0.8 * b) & (g < 0.9 * r)
    by0, by1, bx0, bx1 = TOHKA_BAND
    band = frame[by0:by1, bx0:bx1].astype(int)
    bb, bg, br = band[..., 0], band[..., 1], band[..., 2]
    return dict(band_red=round(float(((br >= 70) & (br >= 1.6 * bg) & (br >= 1.4 * bb)).mean()), 3),
                band_pur=round(float(((bb >= 90) & (br >= 70) & (bg < 0.8 * bb) & (bg < 0.9 * br)).mean()), 3),
                ring_red=round(float(red[ring].mean()), 3), ring_pur=round(float(pur[ring].mean()), 3),
                art=round(float(box.reshape(-1, 3).std(axis=0).mean()), 1), bright=round(float(box.max(axis=2).mean()), 1))


def tohka_state(frame):
    """'charged' (the red-orange or the pink-purple look: 100 hearts or more), 'not_charged' (plain) or 'unknown' (between, or no portrait art). A frame that cannot be read gives 'unknown'.
    Never says 最後之劍: only the dialog of 十香 does."""
    try:
        m = tohka_shares(frame)
    except (ValueError, IndexError, TypeError):
        return 'unknown'
    if m['art'] < TOHKA_MIN_ART or m['bright'] < TOHKA_MIN_BRIGHT:
        return 'unknown'                           # no art (a blank frame) or a row dimmed by a dialog: the glow cannot be judged
    if (m['band_red'] >= TOHKA_RED_BAND and m['ring_red'] >= TOHKA_RED_RING) or (m['band_pur'] >= TOHKA_PURPLE_BAND and m['ring_pur'] >= TOHKA_PURPLE_RING):
        return 'charged'
    if all(m[k] <= v for k, v in TOHKA_PLAIN.items()):
        return 'not_charged'
    return 'unknown'


def glowing_slots(frame, slots=ATTACKER_SLOTS):
    """The attacker slots whose portrait glows (sorted). Slots 1 and 2: the red glow share. Slot 6 (十香): tohka_state == 'charged' (red or purple look)."""
    shares = glow_shares(frame)
    out = [slot for slot in sorted(slots) if slot != TOHKA_SLOT and shares[slot] >= GLOW_MIN]
    if TOHKA_SLOT in slots and tohka_state(frame) == 'charged':
        out.append(TOHKA_SLOT)
    return sorted(out)


def unsure_slots(frame, slots=ATTACKER_SLOTS):
    """The attacker slots (1 and 2) whose share lies between the dark and the glow limit (the picture does not decide). Slot 6 has its own `unknown_slots`."""
    shares = glow_shares(frame)
    return [slot for slot in sorted(slots) if slot != TOHKA_SLOT and DARK_MAX < shares[slot] < GLOW_MIN]


def unknown_slots(frame, slots=ATTACKER_SLOTS):
    """[6] when slot 6 is asked for and tohka_state says unknown (work order 94): neither charged nor not charged. The operator then counts steps (and the count undercounts)."""
    return [TOHKA_SLOT] if TOHKA_SLOT in slots and tohka_state(frame) == 'unknown' else []


def launch_result(planned, frame):
    """What the picture says after the move: {'launched': n, 'planned': m, 'still_charged': [slots], 'charged_now': [slots]} and, only when non-empty, 'unknown': [6].
    still_charged = the PLANNED slots that still glow (the launch did not fire or did not reset the member); charged_now = every attacker slot that glows.
    launched = planned minus still_charged minus unknown (a planned slot 6 that the picture cannot read is not counted as launched: a wrong 'launched' is worse than none).
    Never raises: a frame that cannot be read gives None. The tool never retries a tap on this result."""
    try:
        if unsure_slots(frame):
            return None   # review 89 round 2 (H2): a share between the limits is no answer; a wrong 'launched' is worse than none
        now = glowing_slots(frame)
        still = [slot for slot in sorted(planned) if slot in now]
        unknown = [slot for slot in sorted(planned) if slot in unknown_slots(frame)]
        out = {'launched': len(planned) - len(still) - len(unknown), 'planned': len(planned), 'still_charged': still, 'charged_now': now}
        if unknown:
            out['unknown'] = unknown
        return out
    except (ValueError, IndexError, TypeError):
        return None


def launch_text(result, expected=False):
    """One log fragment, or '' when there is no result. EXPECTED (work order 115, review 89 round 3 L3): the move had taps, so a launch result was due; no result then is printed as ` unsure`
    (the operator can tell "the picture did not decide" from "nothing to report"). The caller that sends taps passes `expected=True`; the default keeps the old text."""
    if not result:
        return ' unsure' if expected else ''
    unknown = f" unknown={result['unknown']}" if result.get('unknown') else ''   # work order 94: slot 6 that the picture cannot read
    return f" launched={result['launched']}/{result['planned']} still_charged={result['still_charged']} charged_now={result['charged_now']}{unknown}"


def portrait_check(frame, points):
    """Gate frame (540x1170 BGR): every tap point must show portrait art. Raises TapError. Returns the measures."""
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


STUCK = re.compile(r'touchingPointers\s*=\s*\[([^\]]*)\]')
POINTER_IDS = re.compile(r'pointerIds\s*=\s*0x([0-9a-fA-F]+)')
EMPTY_TOUCH_STATES = re.compile(r'^\s*TouchStates:\s*<no displays touched>\s*$', re.M)   # the line of the phone's dump at rest (Input Dispatcher State)
LAST_TOUCH = re.compile(r'Last (Raw|Cooked) Touch:\s*pointerCount=(\d+)')                   # the touch mapper lines of the phone's dump (Input Manager State)
DOWN_STATE = re.compile(r'^(?=.*\bdown=true\b)(?=.*\bdeviceId=).*$', re.M)                      # a TouchState that lists a display that is touched


def pointer_state(dumpsys_text):
    """What `dumpsys input` says about touching pointers: (state, pointers).
    'stuck': a known pattern says a pointer is down: `touchingPointers=[Pointer(id=2)]` (the emulator incident), `pointerIds=0x<not zero>`, a TouchState line with
    `down=true`, or `Last Raw/Cooked Touch: pointerCount=<not zero>` (the touch mapper of the phone after the last event).
    'ok': ONLY when the text POSITIVELY shows an empty touch state, in a format that has been seen: the line `TouchStates: <no displays touched>` (the dump of the USB test phone
    at rest, serial not written, fixtures/dumpsys-input-rest-usb.txt) or an explicit `touchingPointers=[]`. No stuck pattern may be present.
    'unknown': everything else (an empty text, an error text, a header only, a format that has not been seen). It is REPORTED, not taken as healthy: the operator
    then does one plain read-only tap test: touch the enemy picture (no button) with a finger; with Show Touches on a dot follows the finger and the game reacts."""
    text = dumpsys_text or ''
    pointers = []
    for chunk in STUCK.findall(text):
        pointers += [item.strip() for item in re.findall(r'Pointer\([^)]*\)|\d+', chunk) if item.strip()]
    pointers += [f'pointerIds=0x{h}' for h in POINTER_IDS.findall(text) if int(h, 16) != 0]
    pointers += [f'Last {kind} Touch pointerCount={n}' for kind, n in LAST_TOUCH.findall(text) if int(n) != 0]
    pointers += [line.strip()[:80] for line in DOWN_STATE.findall(text)]
    if pointers:
        return 'stuck', pointers
    if EMPTY_TOUCH_STATES.search(text) or STUCK.search(text):
        return 'ok', []
    return 'unknown', None


# ---- the move time of a touch route (review round 3, M1)
HOST_MS_PER_PACKET = 0.85   # host cost of one packet on top of the planned schedule. PHONE data (USB, fast-hold, host schedule, PHONE-HEART-REPORT / phone-heart/b/actions.log):
#   real minus planned: +317 ms at 515 packets (r120), +239 (r120 column 5), +227 (c015), +219 (c016), +139 (r60), +108 (r30): 0.44 to 0.81 ms per packet. 0.85 is the stricter end.
MOVE_TIME_GUARD_MS = route_limit.MARGIN_MS   # the real drag must end this long before the move time, or the game may have ended the move itself: the taps are dropped


def touch_margin_ms(packets):
    """The margin that a touch route needs under the move time: the fixed margin of route_limit (150 ms) plus HOST_MS_PER_PACKET for every packet."""
    return route_limit.MARGIN_MS + HOST_MS_PER_PACKET * packets


def touch_schedule(path, profile, move_time_ms=route_limit.DEFAULT_MOVE_TIME_MS):
    """(planned ms, packets, margin ms, limit ms) of a touch route on the host schedule. Raises ValueError `route_too_slow` when planned + margin is above the move time."""
    packets = len(list(touch_profile.points(path, profile))) - 1
    planned = packets * profile.pause_ms + getattr(profile, 'end_rest_ms', 0)   # = route_limit.scheduled_ms(path, profile) without a second pass over the points
    margin = touch_margin_ms(packets)
    limit = move_time_ms - margin
    if planned > limit:
        raise ValueError(f'route_too_slow:{planned} ms planned for {len(path) - 1} moves with {profile.name} and {packets} packets; the host adds about {HOST_MS_PER_PACKET} ms per packet '
                         f'(phone data), so {move_time_ms} ms minus {margin:.0f} ms = {limit:.0f} ms is the limit')
    return planned, packets, margin, limit


def describe(spec, plan_text=None, up_ms=None):
    """A JSON-able description for the dry mode. up_ms: the scheduled ms of the drag's UP after DOWN (None when not known)."""
    verdict, groups = 'allowed', None
    if plan_text is not None:
        try:
            groups = check_plan(plan_text, spec)
        except TapError as error:
            verdict = f'refused: {error}'
    ev = events(spec)
    stream = ''.join(f's{(t - p) / 1000:.3f}\n' + d.decode() for (t, d, _, _), p in zip(packets(spec), [0] + [t for t, *_ in packets(spec)][:-1]))
    return dict(slots=list(spec.slots), points=[list(p) for p in spec.points], delay_ms=spec.delay_ms, gap_ms=spec.gap_ms, hold_ms=spec.hold_ms,
                min_groups=spec.min_groups, window_ms=spec.window_ms, short_max_taps=spec.short_max_taps, cascade_groups=spec.cascade_groups, cascade_window_ms=spec.cascade_window_ms,
                last_tap_start_ms=last_start_ms(spec), limits_are='emulator numbers', plan_first_batch_groups=groups, verdict=verdict,
                close_wait_ms=int(CLOSE_WAIT_S * 1000), one_contact_at_a_time=check_single_contact('d 0 0 0 100\nc\nu 0\nc\n' + stream) == 1 + len(spec.points),
                events_after_up_ms=[[t, k, list(p), c] for t, k, p, c in ev],
                events_after_down_ms=None if up_ms is None else [[round(up_ms + t, 1), k, list(p), c] for t, k, p, c in ev],
                stream_after_up=stream.splitlines())


def dumps(value):
    return json.dumps(value, ensure_ascii=False)
