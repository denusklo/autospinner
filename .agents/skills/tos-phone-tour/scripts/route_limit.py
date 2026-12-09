"""Route limit in cells for a move time and the touch profile of the drag (work order 59). No device access.

The solver never returns a route longer than this limit (autospin.js --max-moves N). The limit is a WORST CASE: it assumes
a turn on every cell, so a route of exactly the limit is scheduled inside the move time whatever its shape. Per cell the
finger sends `steps` packets, `pause_ms` apart; a turn adds `dwell` packets; the last cell is held `end_hold` packets and
(wo58 profiles) rests `end_rest_ms` before UP. MARGIN_MS is left for the host (USB drags ran 29 to 136 ms over the schedule).
The exact schedule of the real route is checked as well (`check_schedule`): a plan above the limit is refused, never sent.

Device schedule (Wi-Fi, or TOS_DRAG_SCHEDULE=device; review 59, M1): the phone sleeps between the packets and every sleep line costs
a little more than asked. drag.py adds the measured overhead of each sleep to the schedule and refuses a drag above MAX_DEVICE_DRAG_S
(5 s, whatever the move time). The functions take SLEEP_MS, the overhead per sleep, for that case (None = host schedule): the limit
and the check then count one sleep per packet plus the end rest, so that a route inside the limit is never refused by the drag.
`device_sleep_ms(adb, profile)` gives the value: the measured overhead when the self-test of this process ran, else the worst value
that drag.py still accepts (half of the pause of the profile).
"""
import touch_profile

DEFAULT_MOVE_TIME_MS = 5000   # the game's move time when the plan does not name another one
MARGIN_MS = 150
MAX_DEVICE_DRAG_MS = 5000   # = drag.MAX_DEVICE_DRAG_S * 1000 (test_ladder asserts it)


def device_sleep_ms(adb, profile):
    """Overhead in ms of one sleep on the phone for the device schedule of ADB, or None when the drag uses the host schedule.
    Measured value if drag.ensure_schedule ran in this process; else the worst value that it still accepts (pause_ms / 2).
    A measured value above that makes drag.py fall back to the host schedule, so None is returned too."""
    import drag   # lazy: route_limit stays importable without the drag module
    if drag.schedule_mode(adb) != 'device':
        return None
    checked = drag.CHECKED.get(tuple(adb))
    if checked is not None and checked[0] == 'device':
        return None if checked[1] > profile.pause_ms / 2 else float(checked[1])
    return profile.pause_ms / 2


def limit_ms(move_time_ms, sleep_ms=None):
    """Time that a route may need: the move time minus MARGIN_MS; on the device schedule also not above MAX_DEVICE_DRAG_MS."""
    time_ms = DEFAULT_MOVE_TIME_MS if move_time_ms is None else move_time_ms
    return time_ms - MARGIN_MS if sleep_ms is None else min(time_ms - MARGIN_MS, MAX_DEVICE_DRAG_MS)


def profile_for(serial=None):
    """The profile that drag.py uses for this device. With work order 58 that is touch_profile.choose(serial) (USB fast-hold,
    Wi-Fi wifi-hold, TOS_DRAG_PROFILE wins); before it, touch_profile.selected(). The limit must use the same profile as the drag."""
    choose = getattr(touch_profile, 'choose', None)
    return choose(serial) if choose is not None else touch_profile.selected()


def ms_per_cell(profile, sleep_ms=None):
    """Worst case per cell: steps + dwell packets, each one pause (and, on the device schedule, one sleep overhead) apart."""
    return (profile.pause_ms + (sleep_ms or 0)) * (profile.steps + profile.dwell)


def fixed_ms(profile, sleep_ms=None):
    """The end hold packets and the end rest (the rest is one more sleep line on the device schedule)."""
    rest = getattr(profile, 'end_rest_ms', 0)
    extra = (sleep_ms or 0)
    return profile.end_hold * (profile.pause_ms + extra) + rest + (extra if rest > 0 else 0)


def max_moves(move_time_ms, profile, sleep_ms=None):
    """Most cells of a route that fits MOVE_TIME_MS (default 5000) in the worst case with PROFILE, MARGIN_MS spare.
    SLEEP_MS: overhead per sleep of the device schedule (None = host schedule); the device schedule also stays inside
    MAX_DEVICE_DRAG_MS (see limit_ms)."""
    time_ms = DEFAULT_MOVE_TIME_MS if move_time_ms is None else move_time_ms
    if type(time_ms) is not int or not 1000 <= time_ms <= 60000:
        raise ValueError('Invalid move time: use 1000 to 60000 ms.')
    room = limit_ms(time_ms, sleep_ms) - fixed_ms(profile, sleep_ms)
    return min(999, max(1, int(room // ms_per_cell(profile, sleep_ms))))


def sleeps_of(path, profile):
    """Sleep lines of the device schedule of PATH: one per MOVE packet and one for the end rest (drag.device_chunks)."""
    packets = len(list(touch_profile.points(path, profile))) - 1
    return packets + (1 if getattr(profile, 'end_rest_ms', 0) > 0 else 0)


def scheduled_ms(path, profile, sleep_ms=None):
    """Time from DOWN to UP that the schedule of PATH (cells) needs: one pause per MOVE packet, plus the end rest; on the
    device schedule plus the overhead of every sleep line."""
    packets = len(list(touch_profile.points(path, profile))) - 1
    need = packets * profile.pause_ms + getattr(profile, 'end_rest_ms', 0)
    if sleep_ms is not None:
        need += sleeps_of(path, profile) * sleep_ms
    return round(need, 1) if sleep_ms is not None else need


def check_schedule(path, profile, move_time_ms, sleep_ms=None):
    """The scheduled ms of PATH. Raises ValueError when it is above the move time minus MARGIN_MS (device schedule: also above
    MAX_DEVICE_DRAG_MS, which drag.py refuses)."""
    time_ms = DEFAULT_MOVE_TIME_MS if move_time_ms is None else move_time_ms
    need = scheduled_ms(path, profile, sleep_ms)
    top = limit_ms(time_ms, sleep_ms)
    if need > top:
        where = '' if sleep_ms is None else f' (device schedule, {sleep_ms:g} ms per sleep)'
        raise ValueError(f'route_too_slow:{need} ms scheduled for {len(path) - 1} moves with {profile.name}{where}, move time {time_ms} ms minus {MARGIN_MS} ms spare')
    return need
