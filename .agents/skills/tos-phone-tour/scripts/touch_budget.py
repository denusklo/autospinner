"""Route budget for a touch route (work order 88). No device, no ADB. All numbers come from route_limit.py and touch_profile.py (work orders 58 and 59).

  touch_budget.py [--move-time-ms N] [--profile NAME|auto] [--serial S] [--plan PLAN]

Prints, for every touch profile, the most cells that a route can have in the WORST case (a turn on every cell, route_limit.max_moves), the same
for a route that is a vertical run up and down one column (a turn every few cells: the shape of a touch route, checked with the exact schedule of
route_limit.check_schedule), and the flags for `node phone/autospin.js --touch-route`. With --plan PLAN it also checks the exact schedule of the
route in a plan log (the same check as turn.py makes).

The move time is 5000 ms (route_limit.DEFAULT_MOVE_TIME_MS) unless --move-time-ms says another one. No move-time bonus is known: the leader skill
and the team skill of team 1-29 (phone/screenshots/gods/TEAM-1-29.md) name none, so the base move time is assumed. The 14 to 18 s moves of the
video team have an unknown source and are NOT used.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import route_limit
import taps
import touch_profile


def column_run(n):
    """A route of N cells (N moves) that runs up and down column 0 (rows 0 to 4): the shape of a touch route."""
    path, y, d = [(0, 0)], 0, 1
    for _ in range(n):
        if not 0 <= y + d <= 4:
            d = -d
        y += d
        path.append((0, y))
    return path


def column_capacity(profile, move_time_ms):
    """The most moves of a column run that drag.py accepts for a touch route: the exact schedule plus the margin of taps.touch_schedule (150 ms + 0.85 ms per packet,
    phone data). The time grows with the number of moves, so a binary search."""
    def fits(n):
        try:
            taps.touch_schedule(column_run(n), profile, move_time_ms)
            return True
        except ValueError:
            return False
    lo = route_limit.max_moves(move_time_ms, profile)   # the worst case of route_limit is a good start: it fits (checked below)
    if not fits(lo):
        lo = 0
    hi = min(1000, int(route_limit.limit_ms(move_time_ms) // (profile.steps * profile.pause_ms)) + 2)
    while fits(hi):
        hi *= 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if fits(mid):
            lo = mid
        else:
            hi = mid
    return lo


def plan_path(text):
    rows = re.findall(r"\bpath=([^\r\n]*)", text, re.I)
    if len(rows) != 1:
        raise ValueError('Expected one PATH= in the plan.')
    return [tuple(map(int, c.split(','))) for c in rows[0].split()]


def table(move_time_ms, chosen):
    out = []
    for p in dict.fromkeys((*touch_profile.PROFILES, chosen)):
        worst = route_limit.max_moves(move_time_ms, p)
        out.append(dict(profile=p.name, selected=p == chosen, why=chosen.why if p == chosen else None,
                        move_time_ms=move_time_ms, limit_ms=route_limit.limit_ms(move_time_ms),
                        ms_per_cell_worst=route_limit.ms_per_cell(p), fixed_ms=route_limit.fixed_ms(p),
                        max_moves_worst_case=worst, max_moves_column_run=column_capacity(p, move_time_ms)))
    return out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--move-time-ms', type=int, default=route_limit.DEFAULT_MOVE_TIME_MS)
    ap.add_argument('--profile', default='auto', help='a profile name, or auto (TOS_DRAG_PROFILE, else the transport of --serial / TOS_SERIAL)')
    ap.add_argument('--serial', default=os.environ.get('TOS_SERIAL'))
    ap.add_argument('--plan')
    ap.add_argument('--steps', type=int, help='check a --touch-steps number: exit 2 when a column run of that many cells is above the move time')
    a = ap.parse_args(argv)
    if a.profile == 'auto':
        chosen = touch_profile.choose(a.serial)
    else:
        chosen = touch_profile.replace(touch_profile.named(a.profile), why=f'--profile {a.profile} (explicit)')
    if a.steps is not None:
        try:
            need, packets, margin, top = taps.touch_schedule(column_run(a.steps), chosen, a.move_time_ms)
            fits = True
        except ValueError as error:
            fits, need, packets, margin, top = False, route_limit.scheduled_ms(column_run(a.steps), chosen), None, None, str(error)
        print(json.dumps(dict(steps=a.steps, column_run_planned_ms=need, packets=packets, margin_ms=margin, limit=top, fits=fits, profile=chosen.name, rule='planned + 150 ms + 0.85 ms per packet (phone data)')))
        return 0 if fits else 2
    rows = table(a.move_time_ms, chosen)
    for r in rows:
        print(json.dumps(r))
    sel = next(r for r in rows if r['selected'])
    source = (f"drag.py route_limit.max_moves({a.move_time_ms} ms, {chosen.name}) = {sel['max_moves_worst_case']} cells, worst case "
              f"(a turn on every cell; margin {route_limit.MARGIN_MS} ms); profile {chosen.why}; move time {a.move_time_ms} ms is the base time "
              f"(no bonus is written in the team text)")
    print('TOUCH_BUDGET_FLAGS=' + f'--touch-budget={sel["max_moves_worst_case"]} --touch-budget-source={shlex.quote(source)}')
    print(f"NOTE the exact schedule of a column run allows {sel['max_moves_column_run']} cells; to use more than the worst case give a larger --touch-budget. "
          f"drag.py refuses (exit 1, no touch) a touch plan (TOUCH_ lines) or a plan with taps whose exact schedule is above the move time, so a --touch-steps larger than that is not sent")
    if a.plan:
        path = plan_path(Path(a.plan).read_text(encoding='utf-8-sig'))
        try:
            need, packets, margin, top = taps.touch_schedule(path, chosen, a.move_time_ms)
            fits = True
        except ValueError as error:
            fits, need, packets, margin, top = False, route_limit.scheduled_ms(path, chosen), None, None, str(error)
        print(json.dumps(dict(plan=a.plan, cell_moves=len(path) - 1, scheduled_ms=need, packets=packets, margin_ms=margin, limit=top, fits=fits, profile=chosen.name)))
        return 0 if fits else 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
