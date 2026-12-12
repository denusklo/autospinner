"""Plan from one saved reference. Only the guarded Python executor can send the route."""
from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys
import time

import numpy as np

import drag
import route_limit
import turn


SETTLE_SECONDS = 0.800


def move_time_of(options):
    times = [s for s in options if s.startswith('--move-time-ms=')]
    if len(times) > 1:
        raise ValueError('Use --move-time-ms once.')
    return int(times[0].partition('=')[2]) if times else None


def route_flags(options, profile, sleep_ms=None):
    """Work order 59: OPTIONS without --move-time-ms, plus --max-moves N, the route limit in cells from the move time
    (--move-time-ms, default 5000) and the profile of the drag (route_limit.profile_for). The solver never returns a longer
    route; it escalates beam and max-path by itself inside that limit."""
    return [s for s in options if not s.startswith('--move-time-ms=')] + ['--max-moves=%d' % route_limit.max_moves(move_time_of(options), profile, sleep_ms)]


def run(folder, name, flags):
    if not folder.is_dir() or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,31}', name):
        raise ValueError('Expected a run directory and a simple spin name.')
    drag.touch_profile.selected()  # Refuse an invalid profile before device access.
    adb = drag.adb_command()
    drag.schedule_mode(adb)  # Refuse an invalid TOS_DRAG_SCHEDULE before device access.
    ref, plan = folder/(name+'.ref.raw'), folder/(name+'.log')
    dry = '--dry' in flags
    options = [s for s in flags if s != '--dry']
    profile = route_limit.profile_for(adb[-1])   # the profile that the drag will use for this device
    sleep_ms = route_limit.device_sleep_ms(adb, profile)   # device schedule (Wi-Fi): every sleep line costs overhead (review 59, M1)
    options = route_flags(options, profile, sleep_ms)
    expires = time.monotonic() + drag.ATTEMPT_SECONDS
    with plan.open('xb') as out:
        drag.capture_reference(adb, ref, expires)
        settled_at = time.monotonic() + SETTLE_SECONDS
        frame = drag.raw_frame(ref.read_bytes())
        # Work order 52: an enhanced rune that the one-frame reader calls X^ (confirmed by turn.enhanced_marks) is passed as
        # its base colour; a real shock or any other special cell is not, and the solver stops as before.
        enhanced, enhanced_lines = turn.enhanced_marks(frame)
        frozen, frozen_lines = turn.frozen_marks(frame)   # work order 73: frozen runes (look + the user's answer) go to the solver as `w#`
        shielded, shield_lines = turn.shield_marks(frame)   # work order 74: glass-shield runes (look + the user's answer) go to the solver as `d@`
        turn.require_shield_decision(shielded, options)   # work order 74: shields on the board and no --shield-rule: stop before the solver (plan_handoff:shield_decision)
        info, info_lines, info_kinds = turn.info_marks(frame)   # work order 77: partly iced runes and runes inside position brackets play as their colour (the user's answers are needed)
        with (folder/'actions.log').open('a', encoding='utf-8') as note:
            for line in enhanced_lines + frozen_lines + shield_lines + ['NOTE ' + n for n in info_lines]:
                print(datetime.now().astimezone().isoformat(), '|', name, '|', line, file=note)
        cmd = ['node', str(turn.PHONE/'autospin.js'), '--spin-frame', '--dry', '--raw-board-log',
               *turn.with_info_cells(turn.merge_mark_cells(options, {**enhanced, **frozen, **shielded}), info)]
        result = subprocess.run(cmd, input=turn.frame_input(frame), stdout=out, stderr=subprocess.STDOUT,
                                timeout=drag.timeout_for(drag.ATTEMPT_SECONDS, expires))
    if result.returncode:
        return 1  # No touch. Exit 3 is reserved for an uncertain Python drag.
    turn.check_position_cells(plan.read_text(encoding='utf-8-sig'), frame)   # work order 77 round 2: the reader and marks.py see the same bracket cells
    path, labels = turn.parse_plan(0, plan.read_text(encoding='utf-8-sig'), frozen=frozen, shielded=shielded)
    try:
        route_limit.check_schedule(path, profile, move_time_of(flags), sleep_ms)   # strict: a route that does not fit the move time is never sent
    except ValueError as e:
        raise turn.Stop(str(e)) from e
    for cell, colour in info.items():   # work order 77: the plan must play the cell as the colour that was read (the loop variable is not `name`: that is the move name)
        if labels[cell[1] * 6 + cell[0]] != colour:
            raise turn.Stop(f'plan_colour_differs_under_mark:{cell[0]},{cell[1]}')
    before = drag.board(frame)
    accepted = turn.ordinary(before, labels, turn.atlas(), {**{c: 'frozen' for c in frozen}, **{c: 'blessed' for c in shielded}}, soft=info_kinds)   # a frozen or shielded cell is judged by drag.execute_plan (PreTouch: answer + plan)
    with (folder/'actions.log').open('a', encoding='utf-8') as out:
        for line in accepted:   # one line per cell that was not pixel-identical, with the rule that accepted it
            print(datetime.now().astimezone().isoformat(), '|', name, '|', line, file=out)
    if dry:
        return 0
    def veto(live):
        # Only the exact board pixels already accepted by the solver and ordinary() can authorize DOWN.
        if not np.array_equal(before, drag.board(live)):
            raise drag.GuardRefusal('The ordinary board changed after planning. No touch.')

    # Count solver time, but not reference or final-frame transfer, toward the settle interval.
    remaining = settled_at - time.monotonic()
    if settled_at >= expires:
        raise drag.GuardRefusal('Insufficient time for a settled capture. No touch.')
    if remaining > 0:
        time.sleep(remaining)
    if not settled_at <= time.monotonic() < expires:
        raise drag.GuardRefusal('Final capture is outside the allowed interval. No touch.')
    return drag.execute_plan(adb, folder, ref, plan, path, before, frame_veto=veto, expires=expires)


if __name__ == '__main__':
    try:
        sys.exit(run(Path(sys.argv[1]), sys.argv[2], sys.argv[3:]))
    except (OSError, ValueError, turn.Stop, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr); sys.exit(1)
