"""Plan from one saved reference. Only the guarded Python executor can send the route."""
from datetime import datetime
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
import sys
import time

import numpy as np

import drag
import glow_board
import grid_board
import marked_board
import owner_cells as owner_rules
import route_limit
import outline_play
import plan_replay
import shape_groups
import shield_counts
import special_cells
import team_profile
import turn
import turned_runes
import wave_change


SETTLE_SECONDS = 0.800


def move_time_of(options):
    times = [s for s in options if s.startswith('--move-time-ms=')]
    if len(times) > 1:
        raise ValueError('Use --move-time-ms once.')
    return int(times[0].partition('=')[2]) if times else None


def route_flags(options, profile, sleep_ms=None, cap=None):
    """Work order 59: OPTIONS without --move-time-ms, plus --max-moves N, the route limit in cells from the move time
    (--move-time-ms, default 5000) and the profile of the drag (route_limit.profile_for). The solver never returns a longer
    route; it escalates beam and max-path by itself inside that limit. CAP (work order 87: the route limit of a team profile)
    can only make it smaller."""
    room = route_limit.max_moves(move_time_of(options), profile, sleep_ms)
    typed = [int(s.partition('=')[2]) for s in options if s.startswith('--max-moves=')]   # work order 89: the operator's own cap of the route in cells; it never raises the room and pins no search
    if len(typed) > 1:
        raise ValueError('Use --max-moves once.')
    caps = [c for c in [cap, *typed] if c]
    rest = [s for s in options if not s.startswith(('--move-time-ms=', '--max-moves='))]
    return rest + ['--max-moves=%d' % (min(room, *caps) if caps else room)]


def apply_team(flags):
    """Work order 87: FLAGS with `--team=ID` / `--team-incomplete-ok` taken out and the team profile applied: default solver flags and the move time of
    the team (both only where the operator typed nothing), `--combo-policy=off` when the profile says so. Returns (flags, profile or None, cap, line).
    A stub and an incomplete profile (without --team-incomplete-ok) raise team_profile.TeamError (a ValueError) BEFORE any device access."""
    ids = [s.partition('=')[2] for s in flags if s.startswith('--team=')]
    ok = '--team-incomplete-ok' in flags
    rest = [s for s in flags if not s.startswith('--team=') and s != '--team-incomplete-ok']
    if len(ids) > 1: raise ValueError('Use --team once.')
    if not ids:
        if ok: raise ValueError('--team-incomplete-ok needs --team ID.')
        return rest, None, None, None
    profile = team_profile.for_tools(ids[0], ok)
    typed = {s.partition('=')[0] for s in rest}
    add = [f'--{k}={v}' for k, v in team_profile.merge_flags(profile, dict.fromkeys(t[2:] for t in typed)).items()]
    if team_profile.move_time_ms(profile) and '--move-time-ms' not in typed: add.append(f'--move-time-ms={team_profile.move_time_ms(profile)}')
    if profile['defaults']['combo_policy'] == 'off':
        rest = [s for s in rest if not s.startswith('--combo-policy=')]
        add.append('--combo-policy=off')
    return rest + add, profile, team_profile.route_limit(profile), team_profile.team_line(profile)


def take_arena(flags):
    """Work order 90: the arena options of spin.sh taken out of FLAGS (they are no solver flags): `--defender=NAME` (the defender the operator read; a name or key of
    defender_list.py list, or `unlisted`), `--arena`, `--use-team-ignores`. Returns (rest, dict(defender, arena, use_ignores))."""
    names = [s.partition('=')[2] for s in flags if s.startswith('--defender=')]
    if len(names) > 1: raise ValueError('Use --defender once.')
    rest = [s for s in flags if not s.startswith('--defender=') and s not in ('--arena', '--use-team-ignores')]
    return rest, dict(defender=names[0] if names else None, arena='--arena' in flags or bool(names), use_ignores='--use-team-ignores' in flags)


def take_sticky(flags):
    """Work order 127 (issue #3): `--sticky` taken out of FLAGS (it is no solver flag): the operator read in the enemy text that the wave has STICKY positions. Returns (rest, True | False)."""
    return [s for s in flags if s != '--sticky'], '--sticky' in flags


def named_defender(name, typed=()):
    """Work order 90: the entry of the defender list for the NAME the operator typed (printed as the next instruction). A name that no entry has is a ValueError
    (before any device access); an entry with the route `stop` or `hand` stops the tool (turn.Stop) with its reason. Work order 127 round 2: so does an entry that lists an option of the
    tools (the sticky defender: `--sticky`) that is not in TYPED, the options of this move. Returns the entry, or None for `unlisted`."""
    import defender_list
    lines, entry, _ = defender_list.next_lines(None, name)
    for text in lines:
        print(text, flush=True)
    stop = defender_list.stop_text(entry, typed)
    if stop:
        raise turn.Stop(stop)
    return entry


def start_end_marks(frame, options, adb, start_end_named=False):
    """Work order 80: spin.sh reads and PLANS a start/end wave (始終盾). Work order 108 replaced the exact comparison before the touch (review 80 round 1: the boards of two captures are never identical) by marked_board.check; work order 110 closed the planning stops at the neighbours of the marks and at a pale Heart under GO (replay-proven only, see replay110.py). When the frame shows a GO tag, the marks are read over three captures (turn.mark_info:
    a mark seen in any capture counts, GO and END each at least once, never in two places) and the flags --start and --end (and the cells under the marks)
    come from them. A typed --start / --end is allowed only when it names the same cells. Returns dict(options, exempt, marked): MARKED is the mark_info
    result (or None when there is no GO tag), EXEMPT the cells under the GO and END tags with the colour that was read under them."""
    import marks
    if marks.find_go(frame) is None:
        if start_end_named:   # work order 108: the operator named the defender 起結有序 (its text demands start on GO and end on END) and no capture shows a GO tag: never planned as an ordinary board
            raise turn.Stop('start_end_marks_not_seen: the defender text is 起結有序 (start on GO, end on END) but the board shows no GO tag; look at the frame (a dialog, an effect) and capture again, or HAND')
        if not (marks.find_noentry(frame) or marks.find_locked(frame)):
            return dict(options=options, exempt={}, marked=None)   # no mark; typed --start / --end on a board that shows none: the solver decides (as before)
        # Work order 127 (issue #6): a no-entry sign (消水禁咒) or a lock glow without a GO tag: spin.sh passes the marks to the solver as turn.py does (turn.mark_info: --no-solvable for the colour under
        # the sign, only with the user's answer for that colour and only when every rune of the colour carries the sign; --avoid-clear for locked runes). Before, only GO and END boards did.
        marked = turn.mark_info(frame, options)
        turn.free_of_locks(frame, marked, options)   # work order 175
        flags = [f for f in marked['flags'] if not f.startswith('--mark-cells=')]
        return dict(options=options + flags, exempt={c: n for c, n in marked['exempt'].items()}, marked=marked)
    typed = {o.partition('=')[0]: o.partition('=')[2] for o in options if o.startswith(('--start=', '--end='))}
    rest = [o for o in options if o not in [f'{k}={v}' for k, v in typed.items()]]
    marked = turn.mark_info(frame, rest, more=lambda: turn.more_frames(adb))
    if marked['route'] is None:
        raise turn.Stop('go_mark_without_end_mark')
    (gx, gy), (ex, ey) = marked['route']
    for key, want in (('--start', f'{gx},{gy}'), ('--end', f'{ex},{ey}')):
        if key in typed and typed[key] != want:
            raise turn.Stop(f'typed_{key[2:]}_differs_from_the_mark:{typed[key]} typed, {want} on the screen')
    flags = [f for f in marked['flags'] if not f.startswith('--mark-cells=')]
    return dict(options=rest + flags, exempt={c: n for c, n in marked['exempt'].items()}, marked=marked)


def outline_decision(team, arena, frame):
    """Work order 90 (item 1): (Decision or None). The outline of a shape shield is played as an ordinary board only with --team and --use-team-ignores and a defender that is the
    shape rule (the operator's --defender NAME, or the greyed plate of the icon): outline_play.decide. `--use-team-ignores` without a team is a ValueError (before the capture)."""
    if arena['use_ignores'] and team is None:
        raise ValueError('--use-team-ignores needs a team profile (--team ID).')
    if not arena['use_ignores']:
        return None
    import defender
    reading = defender.read(frame)
    decision, why = outline_play.decide(team, True, reading, arena['defender'], frame)
    if decision is None:
        print('OUTLINE not ignored: ' + why, flush=True)
    return decision


def outline_options(options, outline):
    """Review 90 round 1: the options of a move on an outline board. `--dissolve-later` (a shocked rune) is refused: an outline and a shocked rune are two opened refusals and no
    evidence exists for the pair (the outline must be the ONLY special thing). The flags of the icon reading (the side mark of at least N combos gives --total-combos=N+) are merged
    into the options: the plan must meet them (the solver aborts below the floor). Without a decision the options stay as they are."""
    if not outline:
        return options
    if any(o.startswith('--dissolve-later=') for o in options):
        raise turn.Stop('outline_with_shocked_rune: --dissolve-later on a board with an outline: the outline must be the ONLY special thing; the commander plays this wave')
    if outline.flags:
        import defender
        try:
            return defender.merge_flags(options, SimpleNamespace(flags=outline.flags))
        except defender.Conflict as error:
            raise turn.Stop(f'plan_handoff:defender_skill_conflict:outline: {error}') from error
    return options


def shocked_marks(options, frame):
    """Work order 90 (item 4): the shocked runes of a --dissolve-later move (電擊 + 首批消除X: 米基利, 琳叩斯, 波羅斯). The operator names the cell(s) with --dissolve-later C,R and the colour X with
    --first-wave-no X (exactly ONE colour). Each named cell must LOOK shocked on the frame (marks.find_shocked: white with blue lightning, the picture proves it), else the move is refused.
    Returns ({cell: colour name}, [cells]); ({}, []) without --dissolve-later. The cell plays as that colour (the reader calls a shocked rune `Water^` and stops on it); the route never
    enters it (the search of --dissolve-later keeps it out) and the gate (PreTouch.shocked) checks that again. Replay-proven on arena-1214/cmd/a15b1w3 and a15b2w3, not phone-proven."""
    import marks
    cells = [tuple(map(int, c.split(','))) for o in options if o.startswith('--dissolve-later=') for c in o.partition('=')[2].split('+')]
    if not cells:
        return {}, []
    colours = [c for o in options if o.startswith('--first-wave-no=') for c in o.partition('=')[2].split(',')]
    if len(colours) != 1:
        raise turn.Stop('shocked_colour: a shocked rune is read as ONE colour: give --first-wave-no with exactly one colour letter (the colour that the enemy shocks), for example --first-wave-no=d')
    seen = marks.find_shocked(frame)
    named = marks.shocked_named(frame, list(cells))   # one frame: the white test only (review 96 round 1: the lightning needs a series)
    lacking = [c for c in cells if c not in named]
    if lacking:
        scores = marks.shock_scores(frame)
        raise turn.Stop('shocked_not_seen: ' + ' '.join(f'{x},{y}' for x, y in lacking) + ' does not look shocked on this capture ('
                        + '; '.join(f'white {scores[c][0]:.2f}, blue {scores[c][1]:.2f}' for c in lacking) + f'; the limits are white {marks.SHOCK_WHITE}, blue {marks.SHOCK_BLUE}). The sparks have phases: '
                        'capture again (run the same command again, no move was sent); name only a rune that the picture shows shocked, else HAND')
    unnamed = sorted(seen - set(cells), key=lambda c: (c[1], c[0]))
    if unnamed:
        raise turn.Stop('shocked_unnamed: ' + ' '.join(f'{x},{y}' for x, y in unnamed) + ' also looks shocked: name every shocked rune with --dissolve-later C,R+C,R')
    return {c: turn.NAMES[colours[0]] for c in cells}, cells


def take_shocked_series(flags):
    """Work order 101: `--shocked-series=P1,P2,...` (4 to 8 captures of THIS board, taken with `drag.py --capture-ref OUT.raw` one after the other, no touch) taken out of FLAGS (it is no solver
    flag). The files are checked before any device access. Returns (rest, tuple of paths)."""
    given = [s for s in flags if s.startswith('--shocked-series=')]
    rest = [s for s in flags if not s.startswith('--shocked-series=')]
    if not given:
        return rest, ()
    if len(given) > 1:
        raise ValueError('Use --shocked-series once.')
    paths = [p for p in given[0].partition('=')[2].split(',') if p]
    if not 4 <= len(paths) <= 8:
        raise ValueError('List 4 to 8 captures for --shocked-series (6 to 8 are asked for, one after the other, of the same board).')
    for path in paths:
        if not Path(path).is_file():
            raise ValueError(f'No such capture: {path}')
    if len({str(Path(p).resolve()).lower() for p in paths}) != len(paths):
        raise ValueError('--shocked-series names the same file twice: a series is captures taken one after the other (one capture never proves a cell by its lightning).')
    import hashlib
    sums = [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths]
    if len(set(sums)) != len(sums):
        raise ValueError('--shocked-series holds two captures with the same bytes: a series is captures taken one after the other.')
    return rest, tuple(paths)


def _cells_text(cells):
    return ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))


def shocked_with_series(options, frame, series):
    """Work order 101 (issue #64): the shocked runes of the board from a SERIES of captures (shock_colour.look_series: lightning on half of the captures, pulse), and the colour under each of them
    (shock_colour.read_series: the minimum image of the series). Returns (options, {cell: colour name}, [cells], [log lines]).
    Without a series this is shocked_marks and nothing else changes. With a series (review 101: the tool names a cell itself only on evidence of its own, see shock_colour.look_series):
      * a cell that may be shocked (`maybe`: lightning once, a white-test hit, or a pulse) and is not proven stops the move (`shocked_maybe`): a touch on a shocked rune ends the move;
      * a proven shocked cell that is not named with --dissolve-later stops it when --dissolve-later is used (`shocked_unnamed`), as before;
      * --dissolve-later C,R with --first-wave-no X: a named cell must be proven by the series or by the white test of the frame; the colour stays the one of the enemy text X, and a
        CONFIDENT series colour that differs from X stops the move (`shocked_colour_differs`); no answer from the series keeps X;
      * without --dissolve-later every proven shocked cell plays as the colour that the series reads (a cell without a confident colour stops the move: `shocked_colour_unreadable`, the
        refusal of before), and `--stop-cell` keeps the route from passing through or starting on it. Work order 105 (issue #73): `--no-end-cell` on the same cells keeps the route from ENDING on it
        too, so the planner finds a plan that never touches a shocked rune (or says `ABORT=no-end-cell-route`); `plan_shocked_cell` stays as the second guard.
    Replay-proven only (recorded series), not phone-proven."""
    import shock_colour
    if not series:
        colours, cells = shocked_marks(options, frame)
        return options, colours, cells, []
    looks = shock_colour.look_series(series)
    proven = {c for c, look in looks.items() if look['state'] == 'shocked'}
    maybe = {c for c, look in looks.items() if look['state'] == 'maybe'}
    named = [tuple(map(int, c.split(','))) for o in options if o.startswith('--dissolve-later=') for c in o.partition('=')[2].split('+')]
    lines = [f'SHOCK_SERIES {len(series)} captures: shocked {_cells_text(proven) or "none"}; maybe {_cells_text(maybe) or "none"}']
    import marks
    seen = marks.find_shocked(frame)
    looks = {**{c: {'hits': 0, 'captures': len(series), 'white': 0, 'pulse': 0.0} for c in seen}, **looks}
    unproven = sorted((maybe | (seen - proven)) - set(named) - proven, key=lambda c: (c[1], c[0]))
    if unproven:
        raise turn.Stop('shocked_maybe: ' + _cells_text(unproven) + ' may be shocked (' + '; '.join(
            f"{x},{y} lightning {looks[(x, y)]['hits']}/{looks[(x, y)]['captures']}, white {looks[(x, y)]['white']}, pulse {looks[(x, y)]['pulse']}" for x, y in unproven)
            + '): not proven and not cleared, a touch on a shocked rune ends the move. Take the series again; if the picture shows a plain rune, HAND')
    if named:
        colours = [c for o in options if o.startswith('--first-wave-no=') for c in o.partition('=')[2].split(',')]
        if len(colours) != 1:
            raise turn.Stop('shocked_colour: a shocked rune is read as ONE colour: give --first-wave-no with exactly one colour letter (the colour that the enemy shocks), for example --first-wave-no=d')
        lacking = [c for c in named if c not in proven and c not in seen]
        if lacking:
            raise turn.Stop('shocked_not_seen: ' + _cells_text(lacking) + ' is not proven shocked by the series (' + '; '.join(
                f"{x},{y} lightning {looks[(x, y)]['hits']}/{looks[(x, y)]['captures']}, pulse {looks[(x, y)]['pulse']}" for x, y in lacking) + ') nor by the white test of this capture; name only a rune that the picture shows shocked, else HAND')
        unnamed = sorted((proven | seen) - set(named), key=lambda c: (c[1], c[0]))
        if unnamed:
            raise turn.Stop('shocked_unnamed: ' + _cells_text(unnamed) + ' also looks shocked: name every shocked rune with --dissolve-later C,R+C,R')
        wanted = turn.NAMES[colours[0]]
        for cell in named:
            reading = shock_colour.read_series(series, cell)
            if reading['colour'] and reading['colour'] != wanted:
                raise turn.Stop(f"shocked_colour_differs: {cell[0]},{cell[1]} reads {reading['colour']} from the series (confidence {reading['confidence']}), the enemy text and --first-wave-no say {wanted}: look at the picture, HAND")
            lines.append(f"SHOCK_COLOUR {cell[0]},{cell[1]} " + (f"{wanted} confirmed by the series (stability {reading['stability']})" if reading['colour'] else f"{wanted} from the enemy text (the series has no answer: {reading['reason'][:90]})"))
        lines.append('SHOCK_COLOUR_SOURCE: the colour of the named cells is the one of the enemy text (--first-wave-no); the series only checks it')
        return options, {c: wanted for c in named}, named, lines
    cells = sorted(proven, key=lambda c: (c[1], c[0]))
    if not cells:
        return options, {}, [], lines + ['SHOCK_SERIES no shocked rune on the board']
    out, unreadable = {}, []
    for cell in cells:
        reading = shock_colour.read_series(series, cell)
        if reading['colour']:
            out[cell] = reading['colour']
            lines.append(f"SHOCK_COLOUR {cell[0]},{cell[1]} {reading['colour']} (stability {reading['stability']}, symbol {reading['symbol']} {reading['similarity']}/{reading['margin']}, ring {reading['ring']})")
        else:
            unreadable.append(f"{cell[0]},{cell[1]} ({reading['reason'][:110]})")
    if unreadable:
        raise turn.Stop('shocked_colour_unreadable: ' + '; '.join(unreadable) + '. The colour under a shock is not guessed: read the cell by eye from a series, then HAND')
    lines.append('SHOCK_COLOUR_SOURCE: NO enemy text on this path (no --dissolve-later): the colour of every shocked cell comes from the series ALONE. COMPARE each colour with the skill colour by eye '
                 'before the first live use and on every wave with a first-batch rule use --dissolve-later C,R --first-wave-no X instead (the series then only checks X)')
    typed = [c for o in options if o.startswith('--stop-cell=') for c in o.partition('=')[2].split('+')]
    stop = '+'.join(dict.fromkeys(typed + [f'{x},{y}' for x, y in cells]))
    typed_no_end = [c for o in options if o.startswith('--no-end-cell=') for c in o.partition('=')[2].split('+')]
    no_end = '+'.join(dict.fromkeys(typed_no_end + [f'{x},{y}' for x, y in cells]))   # work order 105: the route may not END on a shocked cell either: it never enters one
    return [o for o in options if not o.startswith(('--stop-cell=', '--no-end-cell='))] + [f'--stop-cell={stop}', f'--no-end-cell={no_end}'], out, cells, lines


def shocked_plan_check(shocked_colours, labels, path):
    """The plan plays each shocked rune as the colour that was named and the route never ENTERS it. --stop-cell alone does NOT keep the route from ENDING on such a cell (autospin.js: "The route may
    END on such a cell (the swap counts)"; review 101: 8 of 24 dry plans on the labelled boards). Since work order 105 (issue #73) shocked_with_series also passes `--no-end-cell` for these cells, so the
    planner never ends there. This check stays as the SECOND guard: a route (from the planner, from a hand-made plan or from a future change) that touches a shocked cell stops BEFORE any touch
    with `plan_shocked_cell:C,R` (the gate would refuse too). Run again with another target or `--max-moves` (a different plan), or HAND."""
    for cell, colour in shocked_colours.items():
        if labels[cell[1] * 6 + cell[0]] != colour or cell in path:
            raise turn.Stop(f'plan_shocked_cell:{cell[0]},{cell[1]}')


def series_on_this_board(frame, series, cells):
    """Review 101 (Low): a dry run must not describe another board. Every capture equals the reference frame on every cell that is not a shocked cell (the tolerant compare of the gate,
    PreTouch._series_on_this_board); else a Stop before the solver. Fails closed."""
    import cv2
    small = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame
    for number, capture in enumerate(series, 1):
        try:
            changed = drag.changed_cells(drag.board(small), drag.board(capture), tuple(cells))
        except (ValueError, drag.GuardRefusal) as error:
            raise turn.Stop(f'shocked_series_other_board: capture {number} cannot be compared with the reference ({error})') from error
        if changed:
            raise turn.Stop(f'shocked_series_other_board: capture {number} of {len(series)} differs from the reference on cells that are not shocked (' + _cells_text(changed)
                            + '): the series is not of this board. Take it again after the last move')


def outline_series_check(outline, cells):
    """Review 101 (M): the refusal of review 90 round 1 (an outline and a shocked rune are two opened refusals; the outline must be the ONLY special thing) holds for the cells that the
    series names too, not only for --dissolve-later."""
    if outline and cells:
        raise turn.Stop('outline_with_shocked_rune: shocked runes (' + _cells_text(cells) + ') on a board with an outline: the outline must be the ONLY special thing; the commander plays this wave')


def shocked_mark_conflicts(cells, marked):
    """Review 101 (M): a cell that the series names must not replace an earlier mark (the shield `@`, an enhanced, frozen or position cell, a GO/END cell): `--mark-cells` keeps one entry
    per cell. Returns nothing or raises a Stop `shocked_under_mark`."""
    both = sorted((set(cells) & set(marked)), key=lambda c: (c[1], c[0]))
    if both:
        raise turn.Stop('shocked_under_mark: ' + _cells_text(both) + ' is also read as a marked rune (shield, enhanced, frozen, position, GO/END): a shocked rune under another mark is not covered by any evidence. HAND')


def read_pending(folder, arena):
    """Work order 90 (item 2): in an arena run a move needs the operator's reading of the defender that is on the screen: after a wave change (wave_changed=yes or unsure), after a touch whose frame
    was not judged, and (work order 118, the default) on the FIRST wave of the battle. The read is a step of its own: `status.py --capture --run DIR --defender NAME` (or unlisted). A --defender on the
    move itself never clears it (review 90 round 1: a fixed command line would pass every wave). Without the read the tool stops with `read_defender` before the solver and before any touch. The state
    is only checked in arena mode: the same folder may hold other runs. Arena mode: --arena, --defender, or the arena mark on the captured frame (arena_default). The state file is not the
    only witness: capture_gate compares the planning capture with the last judged frame of the folder (work order 126)."""
    if not arena['arena']:
        return
    why = wave_change.unread(folder)
    if why:
        raise turn.Stop('read_defender: ' + wave_change.unread_line(why))


def arena_default(folder, arena, frame):
    """Work order 118 (issue #39, owner decision 14): the wave gate is the default in the arena, not an option. When neither --arena nor --defender was typed and FRAME shows the arena mark, the
    run is an arena run from here on: the same check as with --arena, on the capture and before the solver."""
    if arena['arena'] or not wave_change.arena_seen(frame):
        return
    arena['arena'] = True
    print('ARENA seen on the capture: the wave gate applies (the default; --arena is not necessary)', flush=True)
    read_pending(folder, arena)


def capture_gate(folder, arena, frame):
    """The wave gate on the planning capture FRAME, before any reader and before the solver. First arena_default (the arena is seen on the frame). Then, in an arena run, work order 126
    (issue #83): the capture against the last judged frame of the run folder (wave_change.capture_check). The state file knows only the moves of spin.sh, turn.py and drag.py; a wave that was
    ended by hand is seen here, on the picture, and the move stops with `read_defender` (11 of 92 recorded wave changes passed before)."""
    arena_default(folder, arena, frame)
    if not arena['arena']:
        return
    why = wave_change.capture_check(folder, frame)
    if why:
        raise turn.Stop('read_defender: ' + wave_change.capture_line(why))


def owner_planned(frame, outline):
    """Work order 160: the runes that the owner set in the app (special_cells.OWNER_CELLS), judged on the planning capture before the search as the gate judges them before the touch. Returns
    ({cell: owner_cells.Look}, {cell: the plain label of the node reader, or None}); a Stop `owner_cell_mark:C,R NAME` when the word of the owner does not cover what the readers see there. ({}, {})
    without a set cell, and on a board where the solver stops by itself (fog, 淨化印記, a dark board, the outline of a shape)."""
    owner = special_cells.OWNER_CELLS
    if not owner:
        return {}, {}
    if outline:   # review 90 round 1: a board with an outline that the team ignores is one opened refusal; no evidence exists for a second one on it
        raise turn.Stop('owner_cell_mark:' + owner_rules.text(owner) + ' outline: runes that the owner set on a board with the outline of a shape that the team ignores: the outline must be the ONLY special thing; play this turn by hand')
    try:
        looks = special_cells.owner_look(frame)
    except special_cells.Refused as error:
        raise turn.Stop(str(error)) from error
    plain = special_cells.plain_labels(frame)
    return looks, {cell: plain.get(cell) for cell in owner}


def run(folder, name, flags, owner_cells=None):
    """Plan and send ONE move (see _run). Work order 90: the outline scope of special_cells ends with the move (work order 127: the declared sticky cells too).
    OWNER_CELLS (work order 160, issue #144): the runes that the owner set in the app, {(column, row): (letter, may the route touch it)} (owner_cells.py). Only the service of the app gives them, by this
    argument: no option, no environment variable and no file does. Without them every plan and every stop is as before."""
    try:
        special_cells.OWNER_CELLS = owner_rules.checked(owner_cells) or None
    except ValueError as error:
        raise turn.Stop(str(error)) from error
    try:
        return _run(folder, name, flags)
    finally:
        special_cells.OUTLINE_IGNORED = None
        special_cells.STICKY_DECLARED = None
        special_cells.OWNER_CELLS = None


# ---- work order 164 (issue #145): a board under the green grid 結界地型 --------------------------------------------------------------
def take_grid(frame, owner=()):
    """(the frame that every reader gets, the grid_board.Look or None) of a planning capture. With the green grid on the board (the picture test of marks.py) the readers, the solver and the cell check
    get the board with the grid taken out, and nothing of them changes: a flag that only the haze made is gone, a real mark is still there and stops as on any board. A grid that the picture does not
    explain stops here (`grid_unreadable`); so does a cell that neither the hue nor the symbol reads, or that the two read as different colours (`grid_cell_unread`, before the search).
    OWNER (work orders 160 and 164 on one board): the runes that the owner set in the app are one more special thing under the grid, so they stop first (`grid_with_mark`), also when the PC cannot read one of
    them. His word is about the pixels of one picture, and the grid pulses: no two pictures of such a board have the same pixels, and no board with both was recorded."""
    if not grid_board.seen(frame):
        return frame, None
    grid_alone(True, runes_that_the_owner_set=owner)
    try:
        found = grid_board.look(frame)
    except grid_board.Unexplained as error:
        raise turn.Stop(f'grid_unreadable: the green grid ({grid_board.TEXT}) is on the board, but {error}. Capture again, else HAND') from error
    import marks
    here = marks.analyse(found.frame)
    grid_alone(found, a_GO_tag=[here.go] if here.go else [], runes_with_the_no_entry_sign=here.noentry, locked_runes=here.locked, position_brackets=here.position)
    bad = grid_board.unread(found.frame, skulls=skulls_of(frame))
    if bad:
        raise turn.Stop(f'grid_cell_unread: under the green grid ({grid_board.TEXT}) a rune is not read: {bad}. Capture again (the grid pulses), else HAND')
    return found.frame, found


def skulls_of(raw):
    """The cells with a Pandora skull on the capture as it came (a skull lies ABOVE the green grid, so it is looked for before the grid is taken out)."""
    import marks
    return set(marks.analyse(raw).skulls)


def keep_pictures(name, accepted, dead):
    """Issue #160 (review 166, L2): no recording has an enhanced Light or Dark rune with a Pandora skull, and the tools play it as its colour. The run folder keeps both pictures of each move; this line of the log
    (and of the output) names them for the first real case. ACCEPTED: the lines of turn.ordinary. DEAD: the cells with a skull. [] when the board has no such rune."""
    cells = [m[1] for m in (re.match(r'cell (\d,\d) (?:Light|Dark): .*\benhanced\b', line) for line in accepted) if m and tuple(map(int, m[1].split(','))) in dead]
    return [f'KEEP_PICTURES {" ".join(cells)}: an enhanced Light or Dark rune with a Pandora skull was never recorded: keep {name}.ref.raw and the drag-gate-*.raw of this move (issue #160)'] if cells else []


def grid_doubt(raw):
    """[(x, y, label)]: the cells of RAW, a capture under the green grid, that the cell reader flags although the rune without the grid IS a saved plain one of that colour (the limits of rule a). The haze does not
    come off to the last level, so a number of the reader that lies near its limit can cross it at ONE phase of the pulse (review 166, M1: `Light$`, a fire share of 0.1803, limit 0.18, on one of the 36 pictures of the
    battle). It explains nothing and passes nothing: the flag stops the board as before. The service asks for another picture, which is judged from zero. [] without the grid or when a reader says nothing."""
    try:
        clean, grid = take_grid(raw)
        flagged = special_cells.inspect(clean) if grid else None
    except (turn.Stop, special_cells.Refused):
        return []
    tiles = turn.tiles(drag.board(clean)) if flagged else []
    return [(x, y, label) for x, y, label in flagged or [] for name in [re.match('[A-Za-z]*', label)[0]] if name in turn.LETTER and turn.tolerant_cell_match(tiles[6 * y + x], name, turn.atlas(), bottom=y == 4)]


def grid_alone(grid, **special):
    """Raise a Stop when a grid board has another special thing (SPECIAL: name -> cells or anything that is true): no board with both was recorded. A Pandora skull, an enhanced rune and an eye badge
    are no such thing: the owner's boards of 2026-12-26 have them."""
    named = [f'{name.replace("_", " ")}' + (f' at {_cells_text(cells)}' if isinstance(cells, (dict, set, list, tuple)) else '') for name, cells in special.items() if cells]
    if grid and named:
        raise turn.Stop('grid_with_mark: under the green grid (' + grid_board.TEXT + ') there is also: ' + '; '.join(named) + '. No board with both was recorded. HAND')


def grid_cells(grid, frame, raw, labels, accepted):
    """The last look at the planning picture of a grid board (FRAME: without the grid; RAW: as it came): each of the 30 cells reads, by hue and symbol, as the colour that the plan has (LABELS).
    ACCEPTED: the lines of turn.ordinary; a cell that passed as an enhanced rune or an eye badge (rule c or d) has a colour rule of its own, so one confident reading is enough there.
    Returns dict(own, skulls) for the check of the live picture; a Stop names the cells."""
    own = {tuple(map(int, m[1].split(','))) for m in (re.match(r'cell (\d,\d) .* accepted by rule [cd] ', line) for line in accepted) if m}
    rule = dict(own=own, skulls=skulls_of(raw))
    bad = grid_board.unread(frame, labels, **rule)
    if bad:
        raise turn.Stop(f'grid_cell_unread: under the green grid ({grid_board.TEXT}) the picture does not say what the plan has: {bad}. Capture again, else HAND')
    return rule


def grid_changed(raw, live, labels, rule):
    """None when the LIVE capture shows the board of the planning capture RAW (both with the grid), else one line: no pixel outside the pulse of the grid (grid_board.check), and all 30 cells read again as
    the colours of the plan."""
    problem = grid_board.check(raw, live)
    if problem:
        return problem
    bad = grid_board.unread(grid_board.look(live).frame, labels, **rule)
    return f'not read as the plan has them: {bad}' if bad else None


# Point 3 and point 6 of the order: under the grid only the FIRST batch clears (the enemy text: 地型內只能首批消除符石), so a later batch of a plan is worth nothing.
FIRST_BATCH_LINE = 'Grid: only the first batch clears.'
GRID_UNSEEN_LINE = 'The PC sees no green grid on this board.'
TWOS_LATER_LINE = 'Grid: no batch after the first one clears, so 2消 "not 1st" never counts here.'   # work order 168
SEARCH_S = 26.0        # the ONE time limit of all searches of a climb together: the search that runs at its end is ended too
SEARCH_LEAST_S = 2.0   # no search of a higher floor starts with less time than this
SEARCH_UNTIL = None    # the service sets it for a plan call (bridge/seam.py): the time (time.monotonic) at which the last search of the CALL has ended, the ones of its second pass included. The app waits 41 s


def take_overlay(flags):
    """`--overlay=grid` taken out of FLAGS (it is no solver flag): the word of the user that the enemy text of this wave names 結界地型. Returns (rest, True | False). The picture test sees the grid by
    itself: this option is for a board on which it does not."""
    given = [s.partition('=')[2] for s in flags if s.partition('=')[0] == '--overlay']
    if len(given) > 1 or any(name != grid_board.NAME for name in given):
        raise ValueError(f'Use --overlay once with the name {grid_board.NAME} ({grid_board.TEXT}).')
    return [s for s in flags if s.partition('=')[0] != '--overlay'], bool(given)


def first_batch_options(options):
    """(options, floor, lines) for a wave in which only the first batch clears. A floor of the whole move (--total-combos=N+) is a floor of the first batch; without a combo rule, and with `max`, the most
    first-batch combos are searched (`first_batch_search`), and the combo policy, which ranks the whole move, goes. FLOOR: None = search the options as they are (an exact or a typed first-batch target, a
    mechanic target: --l-groups and the others speak of the first batch already); a number = climb from this floor of the user (0: no floor of the user)."""
    typed = {o.partition('=')[0]: o.partition('=')[2] for o in options}
    if {'--l-groups', '--shape-groups', '--squares', '--colour-runes'} & set(typed):
        return options, None, [FIRST_BATCH_LINE]
    total, first = typed.get('--total-combos'), typed.get('--first-combos')
    rest = [o for o in options if o.partition('=')[0] not in ('--total-combos', '--combo-policy', '--first-combos')]
    least = max([0] + [int(v[:-1]) for v in (total, first) if v and v.endswith('+')])
    lines = [FIRST_BATCH_LINE + (f' The floor of {total} combos for the whole move is judged by the first batch.' if total and total != 'max' else '')]
    if '--first-runes' in typed:   # solved without a combo target (spin.sh refuses the pair)
        if least:
            raise turn.Stop(f'grid_first_batch: only the first batch clears, and --first-runes cannot go with the floor of {least} combos. Take one of the two rules')
        return rest, None, lines
    if first and first != 'max' and not first.endswith('+'):   # exactly N in the first batch
        if least > int(first):
            raise turn.Stop(f'grid_first_batch: only the first batch clears, so exactly {first} combos in it cannot meet the floor of {least}')
        return rest + [f'--first-combos={first}'], None, lines
    if total != 'max' and first != 'max' and least:
        return rest + [f'--first-combos={least}+'], None, lines
    return rest, least, lines


def first_batch_search(solve, floor, until, wish=False):
    """The plan with the most first-batch combos that a climb finds before the time UNTIL (time.monotonic). SOLVE(options, seconds) runs the solver once with more options, for SECONDS at most, and returns
    the finished process (its output as bytes); subprocess.TimeoutExpired when the time ended it. FLOOR: the floor of the user (never undercut), or 0.

    The rules of the wave ALONE come first (work order 166; with FLOOR: that floor), then upward: one more than the last plan has, until no path meets it, every rune that can form a group is used, or
    the time is over. So a wave whose rules cost the whole search gets its path at once, and a wave without a path costs ONE search (before: the floors 5, 4 and 3 came first and cost the whole budget
    each, 44.5 s with the second pass of the service). A higher floor that the time ends takes nothing away: the best plan so far is played. A first search that the time ends raises TimeoutExpired.
    WISH (work order 170): the wave has a wish (--prefer). The climb knows nothing of it, so it takes no longer. After it ONE more search looks for a plan with more of the wished runes (its worth rungs alone,
    with the floor of the user), and that plan is taken when it is worth more: fewer combos and more of these runes can be the better plan (plan_replay.wish_worth).
    Returns (the process of the best plan, or of the only try; one line)."""
    best, got, said, everywhere, more = None, floor - 1, [], [(x, y) for y in range(5) for x in range(6)], ['--worth-rungs=off'] if wish else []
    while True:
        left = until - time.monotonic()
        if best is not None and left < SEARCH_LEAST_S:
            said.append('then the time was over')
            break
        least = got + 1
        try:
            done = solve([f'--first-combos={least}+', *more] if least else more, max(left, SEARCH_LEAST_S))
        except subprocess.TimeoutExpired:
            if best is None:
                raise
            said.append(f'{least}+ not found in the time')
            break
        text = (done.stdout or b'').decode('utf-8', 'replace')
        try:
            turn.parse_plan(done.returncode, text, frozen=everywhere, shielded=everywhere)
            got = int(re.search(r'^\[TOS\] SOLVE .*\bfirst=(\d+)', text, re.M)[1])
        except (turn.Stop, RuntimeError, TypeError):
            if best is None:
                best = done
                said.append(f'{least}+ has no plan' if least else 'no plan')
            else:
                said.append(f'{least}+ is not possible' if 'NOT_FOUND by count' in text else f'{least}+ not found' + (' in the time' if 'stopped_by=time' in text else ''))
            break
        said.append(f'{least}+ gave {got}' if least else f'the rules alone gave {got}')
        best, worth, letters = done, got + plan_replay.wish_worth(text), list(special_cells.plan_letters(text).values())
        two = plan_replay.twos_in(1, plan_replay.twos(text), plan_replay.kind(text))   # work order 168: a colour that clears in twos in the first batch makes a combo of two runes
        room = re.search(r'^\[TOS\] CONVERT_ROOM=first:(\d+) ', text, re.M)   # work order 173: with turned runes the numbers of the board of now say nothing, and the solver has counted them
        if letters and got >= (int(room[1]) if room else sum(letters.count(c) // plan_replay.need(c, two) for c in set(letters))):
            said.append('every group of the board')
            break
    if wish and got >= max(floor, 0) and until - time.monotonic() >= SEARCH_LEAST_S:   # (without a plan of the climb there is nothing to improve)
        try:
            done = solve([*([f'--first-combos={floor}+'] if floor else []), '--worth-rungs=only'], until - time.monotonic())
            text = (done.stdout or b'').decode('utf-8', 'replace')
            turn.parse_plan(done.returncode, text, frozen=everywhere, shielded=everywhere)
            first = int(re.search(r'^\[TOS\] SOLVE .*\bfirst=(\d+)', text, re.M)[1])
            if first + plan_replay.wish_worth(text) > worth:
                best = done
                said.append(f'the path with {first} clears more of the wished runes')
        except (subprocess.TimeoutExpired, turn.Stop, RuntimeError, TypeError):
            pass   # a wish: the plan of the climb stays
    return best, 'Grid: the most first-batch combos: ' + ', '.join(said)


def two_match_counted(options, text):
    """Work order 168 (2消, `--2-match` and `--2-match-when`): the finished plan of the log TEXT is counted again by code that is not the solver (plan_replay.check: the board after the path, the cells and the combos of the first
    batch, the combos of all batches). A difference is a Stop before any touch: what counts as a clear decides what is played. Without the option nothing is asked: each plan goes on as before."""
    want, when = ([o.partition('=')[2] for o in options if o.startswith(name)] for name in ('--2-match=', '--2-match-when='))
    if not want and not when and not plan_replay.twos(text):
        return
    problem = plan_replay.check(text, plan_replay.letters(','.join(want)), *when)
    if problem:
        raise turn.Stop(f'two_match_count: the plan with 2消 is counted in two ways, and they differ: {problem}')


def kept_colours(options):
    """The colours of `--keep` in OPTIONS (work order 170), as letters; '' without it."""
    return plan_replay.letters(','.join(o.partition('=')[2] for o in options if o.startswith('--keep=')))


def keep_first_batch(options):
    """Work order 170: OPTIONS for a wave in which only the first batch clears (the green grid). A kept colour then has to stay out of the first batch only: `--keep=f` goes into `--first-wave-no`, with the
    colours that are there already. All six colours stay as they are: then no rune can clear, and the solver says it at once."""
    keep = kept_colours(options)
    if len(keep) in (0, 6):
        return options
    no = plan_replay.letters(','.join(o.partition('=')[2] for o in options if o.startswith('--first-wave-no=')))
    return [o for o in options if o.partition('=')[0] not in ('--keep', '--first-wave-no')] + ['--first-wave-no=' + ','.join(dict.fromkeys(no + keep))]


def keep_counted(keep, options, text, only_first=False):
    """Work order 170 (`--keep`): the finished plan of the log TEXT is counted again by code that is not the solver (plan_replay.keeps). KEEP: the colours that the wave keeps, as letters. A kept rune that
    clears in any batch, a plan that clears nothing, or numbers that differ are a Stop before any touch. ONLY_FIRST: the green grid, where no batch after the first one clears. Without the option nothing is asked."""
    if not keep and not plan_replay.kept(text):
        return
    two, when = ([o.partition('=')[2] for o in options if o.startswith(name)] for name in ('--2-match=', '--2-match-when='))
    two, when = plan_replay.letters(','.join(two)), (when or ['all'])[0]
    problem = plan_replay.keeps(text, keep, two, when, first_only=only_first)
    if problem == plan_replay.NOTHING:   # only under the grid: the solver was asked for a first batch without these colours, and a path that clears nothing is such a one. The solver's own words for it
        no = plan_replay.letters(','.join(o.partition('=')[2] for o in options if o.startswith(('--first-wave-no=', '--no-solvable='))))
        proven = not plan_replay.turns(text) and not plan_replay.left_to_clear(text, keep + no, two, when)   # (work order 173: a turned rune makes more of a type, so the runes of the board prove nothing then)
        raise turn.Stop('solver_refused:[TOS] ABORT=keep' + ('-too-few beside the kept runes no type has runes enough for a combo of the first batch' if proven else ' nothing clears in this move') + ' (no touch sent)')
    if problem:
        raise turn.Stop(f'keep_count: the wave keeps {",".join(keep) or "no colour"}, and the second count of the plan does not: {problem}')


def prefer_first_batch(options):
    """Work order 170 (`--prefer`): under the green grid only the runes of the first batch count for the wish."""
    return options + ['--prefer-when=first'] if any(o.startswith('--prefer=') for o in options) else options


def prefer_counted(options, text):
    """Work order 170 (`--prefer`): the numbers of the line PREFER_RESULT of the plan log TEXT, counted again by code that is not the solver (plan_replay.prefers). A difference is a Stop before any touch: the owner
    reads them. What the plan clears is never a reason to refuse it: a wish. Without the option nothing is asked."""
    types = plan_replay.letters(','.join(o.partition('=')[2] for o in options if o.startswith('--prefer=')))
    if not types and plan_replay.wished(text) is None:
        return
    two, when = ([o.partition('=')[2] for o in options if o.startswith(name)] for name in ('--2-match=', '--2-match-when='))
    problem = plan_replay.prefers(text, types, plan_replay.letters(','.join(two)), *(when or ['all']), first_only='--prefer-when=first' in options)
    if problem:
        raise turn.Stop(f'prefer_count: the runes that the plan clears are counted in two ways, and they differ: {problem}')


def _run(folder, name, flags):
    if not folder.is_dir() or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,31}', name):
        raise ValueError('Expected a run directory and a simple spin name.')
    flags, arena = take_arena(flags)   # work order 90: before any device access
    flags, series_paths = take_shocked_series(flags)   # work order 101: before any device access
    flags, sticky_declared = take_sticky(flags)   # work order 127: before any device access
    flags, only_first = take_overlay(flags)   # work order 164: before any device access
    if sticky_declared and (series_paths or any(s.startswith('--dissolve-later=') for s in flags)):
        raise ValueError('--sticky and --dissolve-later / --shocked-series are two kinds of stop cells: no board with both was recorded. Use one.')
    entry = named_defender(arena['defender'], ('--sticky',) if sticky_declared else ()) if arena['defender'] else None
    read_pending(folder, arena)
    flags, team, team_cap, team_line = apply_team(flags)   # work order 87: before any device access
    drag.touch_profile.selected()  # Refuse an invalid profile before device access.
    adb = drag.adb_command()
    drag.schedule_mode(adb)  # Refuse an invalid TOS_DRAG_SCHEDULE before device access.
    ref, plan = folder/(name+'.ref.raw'), folder/(name+'.log')
    dry = '--dry' in flags
    options = [s for s in flags if s != '--dry']
    profile = route_limit.profile_for(adb[-1])   # the profile that the drag will use for this device
    sleep_ms = route_limit.device_sleep_ms(adb, profile)   # device schedule (Wi-Fi): every sleep line costs overhead (review 59, M1)
    options = route_flags(options, profile, sleep_ms, team_cap)
    if team_line:   # work order 87: ONE TEAM line in the output and in actions.log
        print(team_line, flush=True)
        with (folder/'actions.log').open('a', encoding='utf-8') as note:
            print(datetime.now().astimezone().isoformat(), '|', name, '|', team_line, file=note)
    expires = time.monotonic() + drag.ATTEMPT_SECONDS
    with plan.open('xb') as out:
        drag.capture_reference(adb, ref, expires)
        settled_at = time.monotonic() + SETTLE_SECONDS
        frame = drag.raw_frame(ref.read_bytes())
        turn.no_selection_prompt(frame)   # work order 118 (issue #13): the game waits for the choice of a skill: before any reader, any decision and any plan
        capture_gate(folder, arena, frame)   # work orders 118 and 126: the arena default, then the capture against the last judged frame
        owner = special_cells.OWNER_CELLS or {}   # work order 160: the runes that the owner set in the app
        raw, (frame, grid) = frame, take_grid(frame, owner)   # work order 164: every reader below, the solver and turn.ordinary see the board WITHOUT the green grid; RAW is the capture as it came
        only_first = only_first or grid is not None
        outline = outline_decision(team, arena, frame)   # work order 90: before the reader runs
        special_cells.OUTLINE_IGNORED = outline
        options = outline_options(options, outline)
        owner_looks, owner_plain = owner_planned(frame, outline)
        if owner:
            out.write((owner_rules.line(owner) + '\n').encode('utf-8'))   # the first line of the plan log, before the solver writes
            out.flush()
        # Work order 52: an enhanced rune that the one-frame reader calls X^ (confirmed by turn.enhanced_marks) is passed as
        # its base colour; a real shock or any other special cell is not, and the solver stops as before.
        enhanced, enhanced_lines = turn.enhanced_marks(frame)
        dead = skulls_of(raw)
        glowing, glow_lines = turn.skull_marks(frame, dead)   # work order 166: an enhanced rune with a Pandora skull that the reader flags (`Heart+`)
        enhanced, enhanced_lines = {**glowing, **enhanced}, enhanced_lines + glow_lines
        enhanced = {cell: letter for cell, letter in enhanced.items() if cell not in owner}   # work order 160: the colour of the owner replaces it, and the log says so (OWNER_CELL)
        enhanced_lines = [line for line in enhanced_lines if not line.startswith(tuple(f'cell {x},{y}:' for x, y in owner))]
        frozen, frozen_lines = turn.frozen_marks(frame)   # work order 73: frozen runes (look + the user's answer) go to the solver as `w#`
        shielded, shield_lines = turn.shield_marks(frame)   # work order 74: glass-shield runes (look + the user's answer) go to the solver as `d@`
        grid_alone(grid, frozen_runes=frozen, shielded_runes=shielded, a_shape_outline=outline)
        turn.require_shield_decision(shielded, options)   # work order 74: shields on the board and no --shield-rule: stop before the solver (plan_handoff:shield_decision)
        route_marked = start_end_marks(frame, options, adb, start_end_named=bool(entry) and entry.get('key') == 'start-end')   # work order 80: the GO and END marks (over three captures), flags and exempt cells
        options = route_marked['options']
        series = ()
        if series_paths:   # work order 101: the captures must be of THIS run, after the last move (the gate compares the board again: PreTouch._series_on_this_board)
            drag.check_series_fresh(folder, ref, series_paths)
            series = drag.load_series(series_paths)
        options, shocked_colours, shocked, shock_lines = shocked_with_series(options, frame, series)   # work order 90 (item 4) and 101: before the reader runs; a shocked rune plays as its colour
        if series:
            outline_series_check(outline, shocked)
            shocked_mark_conflicts(shocked, {**enhanced, **frozen, **shielded, **route_marked['exempt']})
            series_on_this_board(frame, series, shocked)
        # Work order 127 (issue #3): sticky cells (the glow haze; --sticky from the enemy text, or a look that the user answered): each plays as the colour of its gem ring and the route never enters it
        sticky, sticky_lines = turn.sticky_marks(frame, sticky_declared, skip=shocked, must=True)   # round 2: --sticky is typed for this one move: a capture without a hazy cell stops (sticky_declared_not_seen)
        if sticky:
            if shocked:
                raise turn.Stop('sticky_with_shocked: sticky cells (' + _cells_text(sticky) + ') and shocked cells on one board: no such board was recorded. HAND')
            if outline:
                raise turn.Stop('outline_with_sticky_rune: sticky cells (' + _cells_text(sticky) + ') on a board with an outline: the outline must be the ONLY special thing; the commander plays this wave')
            both = sorted(set(sticky) & set({**enhanced, **frozen, **shielded, **route_marked['exempt']}), key=lambda c: (c[1], c[0]))
            if both:
                raise turn.Stop('sticky_under_mark: ' + _cells_text(both) + ' is also read as a marked rune (shield, enhanced, frozen, GO/END): a sticky rune under another mark is not covered by any evidence. HAND')
            turn.sticky_without_locks(sticky, route_marked['marked'])   # work order 175
            options = turn.sticky_flags(options, sticky) + turn.lit_flag(sticky)   # (issue #207)
            special_cells.STICKY_DECLARED = dict(sticky)   # the gate of the send (PreTouch._sticky) judges exactly these cells on every capture; run() clears it
        if set(owner) & {*shocked, *sticky}:   # a cell that the operator named as shocked or that a declared glow covers has its own rules
            raise turn.Stop('owner_cell_mark:' + owner_rules.text(set(owner) & {*shocked, *sticky}) + ' glow: a rune that the owner set is a shocked or a sticky rune of this move')
        options = turn.sticky_flags(options, owner_rules.untouched(owner))   # work order 160: the route never enters a set cell that it must not touch (nothing changes without one)
        shock_lines = shock_lines + sticky_lines
        for line in shock_lines:
            print(line, flush=True)
        info, info_lines, info_kinds = turn.info_marks(frame, owner=owner)   # work order 77: partly iced runes and runes inside position brackets play as their colour (the user's answers are needed)
        if series:
            shocked_mark_conflicts(shocked, info)   # review 101: a cell that the series names keeps no mark of another reader
        grid_alone(grid, shocked_runes=shocked, sticky_runes=sticky, iced_runes=info)
        if set(sticky) & set(info):
            raise turn.Stop('sticky_under_mark: ' + _cells_text(set(sticky) & set(info)) + ' is also an iced rune or inside position brackets: not covered by any evidence. HAND')
        turning, unturned = turned_runes.asked(options), []   # work order 173: the first N touched runes turn. The turning moves keep out of every rune that is not surely a plain one, and the solver gets the list
        if turning:
            if outline:
                raise turn.Stop('turned_with_outline: runes that turn on a board with an outline that the team ignores: the outline must be the ONLY special thing; play this turn by hand')
            unturned = turned_runes.still(frame, [*owner, *enhanced, *dead, *frozen, *shielded, *route_marked['exempt'], *shocked, *sticky, *info], kept_colours(options) if only_first else '')
            options = options + turned_runes.flag(unturned)
        options = shield_counts.bright(options, frame, [*owner, *frozen, *shielded, *route_marked['exempt'], *shocked, *sticky, *info], enhanced)   # work order 179: the enhanced runes, for a wave that asks for them
        grid_lines, floor, keep = [], None, kept_colours(options)
        if only_first:   # work order 164: a later batch clears nothing
            options = shield_counts.first_batch(options)   # work order 179: the runes and the combos of a shield count in the first batch too
            options, floor, grid_lines = first_batch_options(prefer_first_batch(keep_first_batch(options)))
            grid_lines += [TWOS_LATER_LINE] if '--2-match-when=later' in options else []
            grid_lines += [] if grid else [GRID_UNSEEN_LINE]
        under_marks = turn.shield_under_marks(shielded, route_marked['exempt'])   # work order 127 (issue #79): a glass rune under GO or END keeps its shield mark (`g@`): the plan then lists it in SHIELD_CELLS
        with (folder/'actions.log').open('a', encoding='utf-8') as note:
            for line in enhanced_lines + frozen_lines + shield_lines + shock_lines + ['NOTE ' + n for n in info_lines] + (owner_rules.log_lines(owner, owner_looks, owner_plain) if owner_looks else []) + grid_lines:
                print(datetime.now().astimezone().isoformat(), '|', name, '|', line, file=note)
        cmd = ['node', str(turn.PHONE/'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', *([outline_play.NODE_FLAG] if outline else []),
               *turn.with_info_cells(turn.merge_mark_cells(options, {**enhanced, **frozen, **shielded}), {**under_marks, **info, **shocked_colours, **sticky, **owner_rules.colours(owner)})]
        if floor is None:
            result = subprocess.run(cmd, input=turn.frame_input(frame), stdout=out, stderr=subprocess.STDOUT,
                                    timeout=drag.timeout_for(drag.ATTEMPT_SECONDS, expires))
        else:   # work order 164: the most first-batch combos; the log of the move is the one of the plan that is played
            picture = turn.frame_input(frame)
            until = min(expires, time.monotonic() + SEARCH_S if SEARCH_UNTIL is None else SEARCH_UNTIL)
            result, line = first_batch_search(lambda more, seconds: subprocess.run([*cmd, *more], input=picture, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=seconds), floor, until, wish=any(o.startswith('--prefer=') for o in options))
            out.write(result.stdout or b'')
            print(line, flush=True)
            with (folder/'actions.log').open('a', encoding='utf-8') as note:
                print(datetime.now().astimezone().isoformat(), '|', name, '|', line, file=note)
    if result.returncode:
        return 1  # No touch. Exit 3 is reserved for an uncertain Python drag.
    if outline:   # work order 90: the log line names the decision; a border that the evidence does not cover stops here (before any touch)
        seen = outline_play.outline_seen(plan.read_text(encoding='utf-8-sig'))
        outline.check(seen)
        if seen:
            line = outline.line(seen)
            print(line, flush=True)
            with (folder/'actions.log').open('a', encoding='utf-8') as note:
                print(datetime.now().astimezone().isoformat(), '|', name, '|', line, file=note)
    turn.check_position_cells(plan.read_text(encoding='utf-8-sig'), frame)   # work order 77 round 2: the reader and marks.py see the same bracket cells
    path, labels = turn.parse_plan(0, plan.read_text(encoding='utf-8-sig'), frozen=frozen, shielded=shielded)
    if set(owner_looks) != set(owner):   # work order 160: the reader stopped on the whole board, so the set cells were not judged; then the solver has stopped too, and no plan comes here
        raise turn.Stop('owner_cell_board: a plan came for a board on which the runes that the owner set were not judged')
    two_match_counted(options, plan.read_text(encoding='utf-8-sig'))   # work order 168: a plan with 2消 is counted again before it goes on
    keep_counted(keep, options, plan.read_text(encoding='utf-8-sig'), only_first)   # work order 170: so is a plan of a wave that keeps rune types
    prefer_counted(options, plan.read_text(encoding='utf-8-sig'))   # and one of a wave that wants many runes of some types
    turned_runes.counted(options, plan.read_text(encoding='utf-8-sig'), unturned, keep)   # work order 173: and one in which runes turn
    shape_groups.counted(options, plan.read_text(encoding='utf-8-sig'))   # work order 177: and one for the shapes L, T and +
    shield_counts.counted(options, plan.read_text(encoding='utf-8-sig'))   # work order 179: and one for the shields that count runes, groups or combos
    try:
        route_limit.check_schedule(path, profile, move_time_of(flags), sleep_ms)   # strict: a route that does not fit the move time is never sent
    except ValueError as e:
        raise turn.Stop(str(e)) from e
    if route_marked['marked']:
        turn.check_marked_plan(owner_rules.without(route_marked['marked'], owner), path, labels, plan.read_text(encoding='utf-8-sig'), {})   # work order 80: the route runs from GO to END, the colours under the marks are the plan's
    for cell, colour in info.items():   # work order 77: the plan must play the cell as the colour that was read (the loop variable is not `name`: that is the move name)
        if labels[cell[1] * 6 + cell[0]] != colour:
            raise turn.Stop(f'plan_colour_differs_under_mark:{cell[0]},{cell[1]}')
    shocked_plan_check(shocked_colours, labels, path)
    turn.sticky_plan_check(sticky, labels, path)   # work order 127: the second guard behind --stop-cell and --no-end-cell
    problem = owner_rules.plan_problem(owner, labels, path)   # work order 160: the same second guard for the set cells
    if problem:
        raise turn.Stop(problem)
    before = drag.board(frame)
    accepted = turn.ordinary(before, labels, turn.atlas(), {**route_marked['exempt'], **shocked_colours, **sticky, **{c: 'frozen' for c in frozen}, **{c: 'blessed' for c in shielded}}, soft=info_kinds,
                             spill=turn.spill_of(route_marked['marked'], shocked), dead=dead, owner=owner_plain, locked=(route_marked['marked'] or {}).get('locked', ()))   # a frozen or shielded cell is judged by drag.execute_plan (PreTouch: answer + plan)
    turned_runes.looked_at(options, path, accepted)   # work order 173
    grid_rule = grid_cells(grid, frame, raw, labels, accepted) if grid else None
    keep_lines = keep_pictures(name, accepted, dead)
    for line in keep_lines:
        print(line, flush=True)
    accepted = accepted + keep_lines
    if grid:
        accepted = [f'GRID {grid_board.TEXT}: taken out of the picture (phase {grid.phase:.2f}, it explains {grid.share:.0%} of the wood between the runes); all 30 cells read by hue and symbol as the plan has them'] + accepted
    with (folder/'actions.log').open('a', encoding='utf-8') as out:
        for line in accepted:   # one line per cell that was not pixel-identical, with the rule that accepted it
            print(datetime.now().astimezone().isoformat(), '|', name, '|', line, file=out)
    if dry:
        return 0
    animated = tuple(shocked) + tuple(sorted(sticky, key=lambda c: (c[1], c[0])))   # work order 127: the sticky cells flicker like the shocked ones
    go_end = marked_board.go_end_only(route_marked['marked'], animated)   # work order 108: a board with GO and END and nothing else special
    locked = None if grid or outline else glow_board.only(route_marked['marked'], animated, frozen, shielded)   # work order 175: a board with locked runes and nothing else special

    def veto(live):
        turn.no_selection_prompt(live, drag.GuardRefusal)   # work order 118: the comparisons below leave cells out on some boards; the prompt is refused on every one
        # Only the exact board pixels already accepted by the solver and ordinary() can authorize DOWN.
        if grid:   # work order 164: the grid pulses, so two captures of one board are never equal: no pixel outside the pulse, and every cell read again (PreTouch.veto judges the marks after this)
            problem = grid_changed(raw, live, labels, grid_rule)
            if problem:
                raise drag.GuardRefusal(f'The grid board changed after planning: {problem}. No touch.')
        elif go_end:   # work order 108: the GO burst and the END sparks animate (two captures are never equal): equal outside the marks, the cells next to them and the colours under the marks judged (marked_board.py)
            problem = marked_board.check(before, live, go_end, route_marked['exempt'], labels)
            if problem:
                raise drag.GuardRefusal(f'The GO/END board changed after planning: {problem}. No touch.')
        elif locked:   # work order 175 (issue #168): the glow of the locked runes moves (two captures are never equal): every rune read again, and no pixel changed that the glow does not reach (glow_board.py)
            problem = glow_board.check(frame, live, locked, labels)
            if problem:
                raise drag.GuardRefusal(f'The locked board changed after planning: {problem}. No touch.')
        elif sticky:   # work order 175 (issue #169): the slime moves on the sticky runes and a little beside them; every other pixel is equal (PreTouch._sticky reads the runes below it again and proves that the route avoids them)
            problem = glow_board.check_sticky(frame, live, sticky)
            if problem:
                raise drag.GuardRefusal(f'The sticky board changed after planning: {problem}. No touch.')
        elif animated:   # the shocked cells flicker: they are left out of the comparison (PreTouch._shocked proves the look again and that the route avoids them)
            if drag.changed_cells(before, drag.board(live), animated):
                raise drag.GuardRefusal('The ordinary board changed after planning. No touch.')
        elif not np.array_equal(before, drag.board(live)):
            raise drag.GuardRefusal('The ordinary board changed after planning. No touch.')

    # Count solver time, but not reference or final-frame transfer, toward the settle interval.
    remaining = settled_at - time.monotonic()
    if settled_at >= expires:
        raise drag.GuardRefusal('Insufficient time for a settled capture. No touch.')
    if remaining > 0:
        time.sleep(remaining)
    if not settled_at <= time.monotonic() < expires:
        raise drag.GuardRefusal('Final capture is outside the allowed interval. No touch.')
    if arena['arena']:   # review 90 round 1 (High): from here on the wave may change; only a frame after the move that is judged `no` (status.py) clears it
        wave_change.mark_touch(folder)
    code = drag.execute_plan(adb, folder, ref, plan, path, drag.board(raw), animated=animated, frame_veto=veto, expires=expires, shocked=tuple(shocked), shocked_series=series,
                             **(dict(overlay=grid_board.PLANNED) if grid else {}))   # work order 164: the gate takes the grid out of every picture that it reads
    if arena['arena'] and code == 1:   # refused before the touch: nothing happened
        wave_change.clear_touch(folder)
    return code


if __name__ == '__main__':
    try:
        sys.exit(run(Path(sys.argv[1]), sys.argv[2], sys.argv[3:]))
    except (OSError, ValueError, turn.Stop, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr); sys.exit(1)
