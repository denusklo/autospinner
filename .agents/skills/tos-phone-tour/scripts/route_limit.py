"""Route limit in cells for a move time and the touch profile of the drag (work order 59). No device access.

The solver never returns a route longer than this limit (autospin.js --max-moves N). The limit is a WORST CASE: it assumes
a turn on every cell, so a route of exactly the limit is scheduled inside the move time whatever its shape. Per cell the
finger sends `steps` packets, `pause_ms` apart; a turn adds `dwell` packets; the last cell is held `end_hold` packets and
(wo58 profiles) rests `end_rest_ms` before UP. MARGIN_MS is left for the host (USB drags ran 29 to 136 ms over the schedule).
The exact schedule of the real route is checked as well (`check_schedule`): a plan above the limit is refused, never sent.
"""
import touch_profile

DEFAULT_MOVE_TIME_MS = 5000   # the game's move time when the plan does not name another one
MARGIN_MS = 150


def profile_for(serial=None):
    """The profile that drag.py uses for this device. With work order 58 that is touch_profile.choose(serial) (USB fast-hold,
    Wi-Fi wifi-hold, TOS_DRAG_PROFILE wins); before it, touch_profile.selected(). The limit must use the same profile as the drag."""
    choose = getattr(touch_profile, 'choose', None)
    return choose(serial) if choose is not None else touch_profile.selected()


def ms_per_cell(profile):
    return profile.pause_ms * (profile.steps + profile.dwell)


def fixed_ms(profile):
    return profile.end_hold * profile.pause_ms + getattr(profile, 'end_rest_ms', 0)


def max_moves(move_time_ms, profile):
    """Most cells of a route that fits MOVE_TIME_MS (default 5000) in the worst case with PROFILE, MARGIN_MS spare."""
    time_ms = DEFAULT_MOVE_TIME_MS if move_time_ms is None else move_time_ms
    if type(time_ms) is not int or not 1000 <= time_ms <= 60000:
        raise ValueError('Invalid move time: use 1000 to 60000 ms.')
    return min(999, max(1, int((time_ms - MARGIN_MS - fixed_ms(profile)) // ms_per_cell(profile))))


def scheduled_ms(path, profile):
    """Time from DOWN to UP that the schedule of PATH (cells) needs: one pause per MOVE packet, plus the end rest."""
    packets = len(list(touch_profile.points(path, profile))) - 1
    return packets * profile.pause_ms + getattr(profile, 'end_rest_ms', 0)


def check_schedule(path, profile, move_time_ms):
    """The scheduled ms of PATH. Raises ValueError when it is above the move time minus MARGIN_MS."""
    time_ms = DEFAULT_MOVE_TIME_MS if move_time_ms is None else move_time_ms
    need = scheduled_ms(path, profile)
    if need > time_ms - MARGIN_MS:
        raise ValueError(f'route_too_slow:{need} ms scheduled for {len(path) - 1} moves with {profile.name}, move time {time_ms} ms minus {MARGIN_MS} ms spare')
    return need
