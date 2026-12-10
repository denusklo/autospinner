"""turn.py end to end on recorded arena battles (work order 65, point 4). Used by `replay_session.py --tool turn`.

A recorded battle becomes a list of scenes, one per move that was really sent (a guarded spin, or a drag.py run with a recorded
plan): the planning frame before the move, the gate frame, the last frame after the release. The fake phone serves them in order and
advances to the next scene after every drag, whatever route turn.py chose (the route may differ from the live one). turn.py runs the
way the next live session will run it: `turn.py RUN --plan PLAN --wave N --max-turns M` with a copy of plans/arena.json whose waves are
`ordinary` (with the solver options of the recorded move of that wave) or `agent` (the wave was played by hand or with options that a
plan cannot say: puzzle waves). A wave of mode agent stops the loop (plan_handoff), as it does live; the replay then starts again at
the next ordinary wave, like the operator does.

The live turn.py loops that are saved (`turn-loop-*` folders with arena-start.png and turn-001.png) are replayed as they were: only
the frames that turn.py saw then.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import time

import replay_session as rs

EXPECTED_STOPS = ('plan_handoff', 'stage_finished', 'max_turns', 'unknown_or_special_cell', 'post_release:unknown_or_special_cell',
                  'solver_refused')   # a wave of a plan has ONE set of options; a turn of that wave that needed other floors stops for the agent
ARENA_SESSIONS = ('arena-1209', 'arena-t1')   # recorded arena battles; the other sessions are weapon / relic stages (a PvE plan with wave references)


def split_battles(folder, turns):
    """Turns of one battle each. A new battle starts at a tap that enters it (confirm-enter, enter battle, tap to enter)."""
    marks = []
    for number, raw in enumerate((folder / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines()):
        if re.search(r'\| (?:confirm-enter|tap to enter)\b|enter battle', raw):
            marks.append(number)
    battles, current, k = [], [], 0
    for t in turns:
        while k < len(marks) and marks[k] < t.order:
            if current:
                battles.append(current)
                current = []
            k += 1
        current.append(t)
    if current:
        battles.append(current)
    return battles


def moves_of(folder, battle):
    """The moves that were really sent, in order: (turn, gate record). A spin that was refused and then sent by hand counts once."""
    out = []
    for t in battle:
        gate = t.gate if (t.kind == 'drag' or (t.gate and t.live_exit in (0, 3))) else t.manual
        if gate is None and t.manual:
            gate = t.manual
        if gate is None or gate.get('exit') not in (0, 3):
            continue
        gid = gate['id']
        if not (folder / gid).is_file() or not (folder / gid.replace('.raw', '.post.raw')).is_file():
            continue
        ref = folder / t.ref
        if not ref.is_file():
            continue
        t.folder = folder
        out.append((t, gate))
    return out


def scene_of(folder, t, gate):
    import fake_device
    gid = gate['id']
    return fake_device.Scene(t.name, pre=[folder / t.ref], gate=folder / gid, post=folder / gid.replace('.raw', '.post.raw'),
                             post_mode='ends' if gate.get('exit') == 3 else 'stable')


def wave_numbers(folder, moves):
    """Wave number of each move: the enemy panel of the planning frame is another picture than that of the move before (the edge rule
    turn.py uses inside a defender, turn.arena_panel_unchanged) -> the next defender. (enemy.changed is not used: it needs readable full
    HP bars and says nothing about a damaged defender.)"""
    import drag
    import fake_device
    import turn
    waves, wave, previous = [], 1, None
    for t, _ in moves:
        frame = drag.raw_frame(fake_device.raw_bytes(folder / t.ref))
        if previous is not None and not turn.arena_panel_unchanged('enemy', previous[120:503], frame[120:503]):
            wave += 1
        waves.append(wave)
        previous = frame
    return waves


def plan_for(moves, waves, plan_dir):
    """A copy of plans/arena.json: waves with a recorded spin move are ordinary with its options; the others stay agent."""
    base = json.loads((rs.HERE.parent / 'plans' / 'arena.json').read_text(encoding='utf-8'))
    import stage_plan
    base['id'] = 'arena-replay'
    base['defaults'] = {'max-path': '16', 'beam': '800'}
    by_wave = {}
    for (t, _), w in zip(moves, waves):
        by_wave.setdefault(w, []).append(t)
    notes = {}
    for wave in base['waves']:
        n = wave['wave']
        wave['min_hp_percent'] = 40
        mine = by_wave.get(n, [])
        spins = [t for t in mine if t.kind == 'spin']
        if not mine or len(spins) != len(mine):
            continue   # no move, or played by hand (puzzle wave): stays agent
        solver, bad = {}, []
        for option in spins[-1].options:
            key, _, value = option[2:].partition('=')
            if option == '--dry':
                continue
            if key in stage_plan.FLAGS and re.fullmatch(stage_plan.FLAGS[key], value, re.ASCII):
                solver[key] = value
            else:
                bad.append(option)
        if bad:
            notes[n] = 'option not expressible in a plan: ' + ' '.join(bad)
            continue
        # The template caps every route at 16 cells; a wave that needed a longer route live gets that route length as its max-path, as an
        # operator who copies the template for this tower would write it (a plan's max-path caps the route).
        live_moves = 0
        text = (spins[-1].folder / spins[-1].plan) if getattr(spins[-1], 'folder', None) else None
        if text is not None and text.is_file():
            solve = rs.plan_facts(text.read_text(encoding='utf-8-sig', errors='replace'))['solve']
            live_moves = int(solve.get('moves', 0) or 0)
        if live_moves > int(base['defaults']['max-path']) and 'max-path' not in solver:
            solver['max-path'] = str(live_moves)
            notes[n] = f'max-path raised to {live_moves} (the live route had that many moves)'
        wave['mode'], wave['solver'] = 'ordinary', solver
    path = plan_dir / 'arena-replay.json'
    path.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding='utf-8')
    stage_plan.load(path)   # the copy must pass the same validation as a live plan
    return path, base, notes


def run_turns_main(args, dev, ctx, profile):
    """turn.main(args) against the fake phone. Returns (result dict or None, stderr text, ended text)."""
    import fake_device
    import turn
    out, err = io.StringIO(), io.StringIO()
    ended = ''
    with dev.installed(), fake_device.environment(ctx['serial'], profile=profile), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = turn.main(args)
        except fake_device.RecordingEnded as error:
            code, ended = None, str(error).replace('RECORDING ENDS: ', 'recording ends: ')
    result = None
    for line in reversed(out.getvalue().splitlines()):
        try:
            result = json.loads(line)
            break
        except ValueError:
            continue
    return result, err.getvalue(), ended


def reason_of(result, ended):
    if result is None:
        return ended or 'no result'
    return str(result.get('reason'))


def expected(reason):
    return reason.startswith(EXPECTED_STOPS) or reason.startswith('recording ends')


def play_battle(session, folder, number, battle, ctx):
    """Replay one battle with turn.py. Returns Row objects, one per segment (a run of waves between two handoffs)."""
    import fake_device
    rows = []
    moves = moves_of(folder, battle)
    if not moves:
        return rows
    waves = wave_numbers(folder, moves)
    with tempfile.TemporaryDirectory(prefix='replay-plan-', dir=ctx['work']) as plan_dir:
        plan, data, notes = plan_for(moves, waves, Path(plan_dir))
        modes = {w['wave']: w['mode'] for w in data['waves']}
        scenes = [scene_of(folder, t, g) for t, g in moves]
        index = 0
        while index < len(moves):
            wave = waves[index]
            started = time.time()
            label = f'battle{number}:W{wave}'
            if modes.get(wave) != 'ordinary':
                # turn.py refuses to start on an agent wave (plan_handoff): this is the expected stop; the move was played by hand live.
                rows.append(rs.Row(session, label, 'turn', 'played', 'plan_handoff', rs.SAME,
                                   [f'{moves[index][0].name} was sent by hand live ({moves[index][0].kind}); the plan says agent for W{wave}'
                                    + (f' ({notes[wave]})' if wave in notes else '')]))
                index += 1
                continue
            work = Path(tempfile.mkdtemp(prefix='replay-turn-', dir=ctx['work']))
            profile = (moves[index][1].get('profile')) or None
            dev = fake_device.FakeDevice(scenes[index:], serial=ctx['serial'], advance_on_drag=True)
            args = [str(work), '--plan', str(plan), '--wave', str(wave), '--max-turns', '12']
            try:
                result, text, ended = run_turns_main(args, dev, ctx, profile)
            except Exception as error:
                rows.append(rs.Row(session, label, 'turn', 'played', '-', rs.CANNOT, [f'{type(error).__name__}: {error}']))
                index += 1
                continue
            sent = len([d for d in dev.drags if d.events])
            reason = reason_of(result, ended)
            wave_lines = [l for l in text.splitlines() if l.startswith('WAVE ')]
            statuses = [l for l in text.splitlines() if l.startswith('STATUS')]
            covered = moves[index:index + max(sent, 1)]
            live_names = ' '.join(t.name for t, _ in covered)
            row = rs.Row(session, label, 'turn', 'played', f'sent {sent}', rs.SAME)
            row.detail = [f'from {moves[index][0].name} ({live_names}); stop: {reason[:200]}']
            if wave in notes:
                row.detail.append('plan copy: ' + notes[wave])
            row.detail += [w for w in wave_lines]
            if statuses:
                row.detail.append('last ' + statuses[-1][:200])
            if not expected(reason):
                # live: the move at the scene where turn.py stopped was played (the scenes are only the sent moves)
                stop_scene = moves[min(index + sent, len(moves) - 1)][0]
                row.verdict = rs.STOP
                row.detail.append(f'UNEXPECTED STOP before {stop_scene.name}, which was sent live')
            row.seconds = round(time.time() - started, 1)
            rows.append(row)
            # restart after the stop: at the scene that turn.py did not play (the operator takes over there)
            index += max(sent, 1)
    return rows


def live_loops(session, folder, ctx):
    """The saved live turn.py loops of this session, replayed with exactly the frames that turn.py saw (arena-start.png, turn-001.png)."""
    import fake_device
    rows = []
    for loop in sorted(folder.rglob('turn-loop-*')):
        if not (loop / 'turns.jsonl').is_file() or not (loop / 'turn-001.png').is_file():
            continue
        lines = [json.loads(l) for l in (loop / 'turns.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
        final = lines[-1]
        live_reason = final.get('reason') or ''
        record = lines[0]
        plan = next((p for p in (folder / 'plan-b1.json', folder.parent / 'plan-b1.json') if p.is_file()), None)
        name = loop.name[:18]
        ref_name = Path(str(record.get('wave_ref') or '').replace(chr(92), '/')).name
        if (loop / 'arena-start.png').is_file() and plan is not None:
            frames = [loop / 'arena-start.png', loop / 'turn-001.png']
            args = ['--plan', str(plan), '--wave', '1', '--max-turns', '1']
        elif record.get('wave_ref') not in (None, 'None') and (folder / ref_name).is_file():
            # a loop without a plan: turn.py RUN --wave-ref REF --first-combos ... (the flags are in turns.jsonl)
            frames = [loop / 'turn-001.png']
            args = ['--wave-ref', str(folder / ref_name), *(record.get('flags') or []), '--max-turns', '1']
        else:
            rows.append(rs.Row(session, name, 'loop', f'stop {live_reason}', '-', rs.CANNOT,
                               ['neither the plan nor the wave reference of this live loop was saved with it']))
            continue
        scene = fake_device.Scene('turn-001', pre=frames, gate=None, post=None, repeat_pre=False)
        dev = fake_device.FakeDevice([scene], serial=ctx['serial'], advance_on_drag=True)
        work = Path(tempfile.mkdtemp(prefix='replay-loop-', dir=ctx['work']))
        started = time.time()
        result, text, ended = run_turns_main([str(work), *args], dev, ctx, record.get('touch_profile'))
        reason = reason_of(result, ended)
        row = rs.Row(session, name, 'loop', f'stop {live_reason}', f'stop {reason[:60]}', rs.SAME)
        if live_reason == reason:
            row.detail = ['same stop as live']
        elif reason.startswith('recording ends') or (result and result.get('down_attempted') is not None and reason.startswith('plan_handoff')):
            row.verdict = rs.BETTER
            row.detail = [f'live stopped at {live_reason}; today it goes past that check (and reaches: {reason[:120]})']
        elif live_reason and not reason.startswith(('arena_defender_changed', 'wave_stage_or_dialog_changed', 'hp_hud_changed')):
            row.verdict = rs.BETTER
            row.detail = [f'live stopped at {live_reason}; today: {reason[:120]}']
        else:
            row.verdict = rs.SAME
            row.detail = [f'live stopped at {live_reason}; today it still stops on these frames, at {reason[:120]}']
        row.seconds = round(time.time() - started, 1)
        rows.append(row)
    return rows


def run_turn(session, start=None, out=print):
    rs.use_main_folder_data()
    folder = rs.resolve(session)
    turns = rs.parse_actions(folder)
    rows = []
    with tempfile.TemporaryDirectory(prefix='replay-work-') as work:
        ctx = rs.make_context(session, work)
        for row in live_loops(session, folder, ctx):
            rows.append(row)
            out(row.line())
        if session.replace(chr(92), '/').rstrip('/').split('/')[-1] not in ARENA_SESSIONS:
            row = rs.Row(session, 'battles', 'turn', '-', '-', rs.CANNOT,
                         ['not an arena session: turn.py needs a PvE plan with verified wave references for this stage; battles not replayed'])
            rows.append(row)
            out(row.line())
            return rows
        begun = start is None
        for number, battle in enumerate(split_battles(folder, turns), 1):
            begun = begun or any(t.name == start for t in battle)
            if not begun:
                continue
            for row in play_battle(session, folder, number, battle, ctx):
                rows.append(row)
                out(row.line())
    return rows
