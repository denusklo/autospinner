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

EXPECTED_STOPS = ('plan_handoff', 'stage_finished', 'battle_ended', 'max_turns')   # the only stops that a plan expects (review 65 H2)
ARENA_SESSIONS = ('arena-1209', 'arena-t1', 'sat-1212')   # recorded arena battles (sat-1212: its folders b1 to b5 are one battle each); the other sessions are weapon / relic stages (a PvE plan with wave references)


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


def plan_for(moves, waves, plan_dir, live_options=False):
    """A copy of plans/arena.json: waves with a recorded spin move are ordinary; the others stay agent. LIVE_OPTIONS False (default, work order 72):
    the solver fields stay EMPTY, as in the plan of a live session (an arena defender is not known before the battle): turn.py reads the
    defender's skill icon and adds the flags itself. True: the options of the last spin of the wave go into the plan (the old rig)."""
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
        if not spins:
            continue   # no spin move in this wave (a puzzle wave played by hand): stays agent
        solver, bad = {}, []
        for option in (spins[-1].options if live_options else []):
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


def no_time_cap(real_flags):
    """turn.solver_flags with `--search-ms=0` added: the solver's wall-clock cap (default 8000 ms) makes a plan depend on the machine, the
    state budget does not (review 65 H1). The work budget is rs.WORK_STATES (about the live cap of 8 s)."""
    def flags(*a, **k):
        return rs.solver_options(real_flags(*a, **k))
    return flags


def run_turns_main(args, dev, ctx, profile):
    """turn.main(args) against the fake phone. Returns (result dict or None, stderr text, ended text). Each search has 120 s: no `solver_timeout` from a loaded machine (issue #154: the saved loops of
    live_loops had the live limit of 20 s)."""
    import fake_device
    import turn
    out, err = io.StringIO(), io.StringIO()
    ended = ''
    flags_without_time_cap = no_time_cap(turn.solver_flags)
    from unittest.mock import patch
    with dev.installed(), fake_device.environment(ctx['serial'], profile=profile), patch.object(turn, 'solver_flags', flags_without_time_cap), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        import drag
        import touch_profile
        dev.transport = '%s profile=%s schedule=%s' % (ctx.get('transport', 'usb'), touch_profile.choose(ctx['serial']).name,
                                                          drag.schedule_mode(['adb', '-s', ctx['serial']]))
        try:
            code = turn.main([*args, '--solver-seconds', '120'])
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


def classify_stop(reason, sent, remaining, own_options, wave_options, live_exit=None):
    """Verdict and note for the stop of one turn.py segment. REMAINING: recorded moves left when the segment started; OWN_OPTIONS: the
    solver options of the live move at the scene where the stop happened; WAVE_OPTIONS: the options in the plan copy for that wave.
    Only a real handoff of the plan, a finished stage and the turn limit are expected. `recording ends` after every recorded move was
    played says nothing about what turn.py would do next; before that it means the recording lacks a frame. `solver_refused` is a
    refusal at a live-played move: WORSE-like (STOP), unless the live move used other options than the one set that a wave of a plan
    can have (then the replay cannot say)."""
    if reason.startswith('plan_handoff:defender_skill'):
        # Work order 72: turn.py read the defender's skill icon and stops before any touch (puzzle, start/end, time cut, unknown). It is a new,
        # correct stop of the rig, listed by the table (`defender_skill stops`): the operator takes this wave.
        return rs.SAME, 'defender_skill stop (work order 72): ' + reason[:160]
    if reason.startswith(EXPECTED_STOPS):
        return rs.SAME, 'expected stop'
    if reason.startswith('drag_uncertain_do_not_resend') and live_exit == 3 and sent > 0:
        # Work order 68: the live move ended exit 3 as well (the observation window expired with no stable changed board; the recording keeps
        # one last frame of it). Never resend is the right outcome on both sides: no evidence of a played move, a real unknown.
        return rs.SAME, 'the live move ended exit 3 too (window expired, uncertain): the same stop is right'
    if reason.startswith('recording ends'):
        if sent >= remaining:
            return rs.SAME, 'turn.py played all %d recorded moves of the segment; the recording ends there, so what it would do next is not shown' % remaining
        return rs.CANNOT, 'the recording lacks a frame that turn.py asked for'
    if reason.startswith('solver_timeout'):
        return rs.CANNOT, 'the solver hit the wall-clock guard of the replay (machine dependent), not its work budget'
    if reason.startswith('solver_refused') and own_options != wave_options:
        return rs.CANNOT, ('the live move at this scene used other solver options than the one set of its wave in the plan copy '
                           f'(live {own_options}, plan {wave_options})')
    return rs.STOP, 'unexpected stop'


def beyond_plan(wave, data):
    """True when the wave number of a recorded move is above the number of waves of the plan (a recording that mixes two battles, or
    more defenders than five): turn.py cannot be started on it, so the row is cannot-replay, not an unexpected stop."""
    return wave > len(data['waves'])


def stop_scene(moves, index, sent, reason=''):
    """Where a stop belongs: ('at', name) the scene where turn.py was before a touch, ('after', name) the move that was just sent for a
    `post_release:` stop (also behind `drag_uncertain_do_not_resend:`), or None after the last recorded move (review 65 round 2, L1)."""
    if 'post_release:' in reason and sent > 0:
        return 'after', moves[index + sent - 1][0].name
    at = index + sent
    return ('at', moves[at][0].name) if at < len(moves) else None


def own_options(turn_obj, stage_plan):
    """The solver options of a live spin move that a plan can express (the same filter as plan_for)."""
    out = {}
    for option in getattr(turn_obj, 'options', []):
        key, _, value = option[2:].partition('=')
        if key in stage_plan.FLAGS and re.fullmatch(stage_plan.FLAGS[key], value, re.ASCII):
            out[key] = value
    return out


def check_turn_plans(work, dev):
    """The constraints of the plan flags on every plan log that turn.py wrote (turn-NNN.log), and the touch stream against the route of
    each move that was sent (review 65 H2a). Returns the list of broken constraints."""
    broken = []
    sent = [d for d in dev.drags if d.events]
    k = 0
    for loop in sorted(work.glob('turn-loop-*')):
        jsonl = loop / 'turns.jsonl'
        if not jsonl.is_file():
            continue
        for line in jsonl.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            plan_log = loop / (str(record.get('image', ''))[:-4] + '.log')
            if 'flags' not in record or not plan_log.is_file() or not record.get('down_attempted'):
                continue   # only a plan that led to a touch: turn.py refused the others, and a refused plan (CLEAR_ALL ... MISS) is no result
            facts = rs.plan_facts(plan_log.read_text(encoding='utf-8-sig', errors='replace'))
            if not facts['solve'] or not facts['path']:
                continue
            for message in rs.constraints(record['flags'], facts):
                broken.append(f'{plan_log.name}: {message}')
            if k < len(sent):
                if sent[k].cells() != facts['path']:
                    broken.append(f'{plan_log.name}: the touch stream does not follow the route')
                k += 1
    return broken


def defender_readings(work):
    """{wave: reading dict} of every defender turn.py read in this segment (turns.jsonl `defender`, one per wave)."""
    out = {}
    for loop in sorted(work.glob('turn-loop-*')):
        jsonl = loop / 'turns.jsonl'
        if jsonl.is_file():
            for line in jsonl.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    record = json.loads(line)
                    if record.get('defender') and record.get('wave') is not None:
                        out.setdefault(int(record['wave']), record['defender'])
    return out


def work_budget_used(work):
    """True when a plan log that turn.py wrote in WORK says that the work budget ended the search (`stopped_by=states` of the ladder, or of the wide
    rungs after it: work order 128): not a proof that no plan exists (review 65 round 3, L3)."""
    for log in sorted(work.glob('turn-loop-*/turn-*.log')):
        used = rs.search_work(rs.plan_facts(log.read_text(encoding='utf-8-sig', errors='replace')))
        if used and used['stopped_by'] == 'states':
            return True
    return False


def mark_unstable(row, work):
    """Work order 128 (issue #78): a plan log in WORK whose solver was ended by its TIME cap (in the ladder or in a wide rung) makes the row
    cannot-replay, with the log named: another machine, or the same one when it is busy, gives another result. A WORSE row keeps its verdict (the
    note is still added). Returns True when a log was cut."""
    cut = []
    for log in sorted(work.glob('turn-loop-*/turn-*.log')):
        names = rs.plan_facts(log.read_text(encoding='utf-8-sig', errors='replace'))['cut_by_time']
        if names:
            cut.append(f'{log.name}: {rs.unstable_note(names)}')
    if cut:
        row.detail += cut
        if row.verdict != rs.WORSE:
            row.verdict = rs.CANNOT
    return bool(cut)


def play_battle(session, folder, number, battle, ctx, live_options=False):
    """Replay one battle with turn.py. Returns Row objects, one per segment (a run of waves between two stops)."""
    import fake_device
    import stage_plan
    rows = []
    moves = moves_of(folder, battle)
    if not moves:
        return rows
    waves = wave_numbers(folder, moves)
    with tempfile.TemporaryDirectory(prefix='replay-plan-', dir=ctx['work']) as plan_dir:
        plan, data, notes = plan_for(moves, waves, Path(plan_dir), live_options)
        modes = {w['wave']: w['mode'] for w in data['waves']}
        solver_of = {w['wave']: w['solver'] for w in data['waves']}
        scenes = [scene_of(folder, t, g) for t, g in moves]
        index = 0
        while index < len(moves):
            wave = waves[index]
            started = time.time()
            label = f'battle{number}:W{wave}'
            if beyond_plan(wave, data):
                rows.append(rs.Row(session, label, 'turn', 'played', '-', rs.CANNOT,
                                   [f'wave {wave} is above the {len(data["waves"])} waves of the plan: the recording mixes battles or has more defenders'])
                            )
                index += sum(1 for w in waves[index:] if w == wave)
                continue
            work = Path(tempfile.mkdtemp(prefix='replay-turn-', dir=ctx['work']))
            profile = None if ctx.get('transport') == 'wifi' else (moves[index][1].get('profile') or None)
            dev = fake_device.FakeDevice(scenes[index:], serial=ctx['serial'], advance_on_drag=True)
            args = [str(work), '--plan', str(plan), '--wave', str(wave), '--max-turns', '12', '--waves-read']   # work order 90: the plan lists the defenders as read in the preview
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
            row.detail = [getattr(dev, 'transport', '') or f'{ctx.get("transport", "usb")}']
            if modes.get(wave) != 'ordinary':
                row.now = 'plan_handoff'
                row.detail.append(f'turn.py run for real on this wave: stop {reason[:120]}; the plan copy says agent for W{wave} '
                                  f'(no spin move in it: {live_names} was sent by hand live)' + (f' ({notes[wave]})' if wave in notes else ''))
            else:
                row.detail.append(f'from {moves[index][0].name} (live: {live_names}); stop: {reason[:200]}')
                if wave in notes:
                    row.detail.append('plan copy: ' + notes[wave])
                row.detail += wave_lines
                if statuses:
                    row.detail.append('last ' + statuses[-1][:200])
            scene = stop_scene(moves, index, sent, reason)
            at = moves[index + sent][0] if index + sent < len(moves) else None
            live_exit = moves[index + sent - 1][1].get('exit') if sent > 0 else None   # how the move that turn.py sent last ended live
            verdict, note = classify_stop(reason, sent, len(moves) - index, own_options(at, stage_plan) if at else {}, solver_of.get(waves[min(index + sent, len(moves) - 1)], {}), live_exit)
            row.verdict = verdict
            if verdict == rs.STOP and reason.startswith('solver_refused') and work_budget_used(work):
                row.verdict = verdict = rs.CANNOT
                note = f'the replay stopped the search at its work budget ({rs.WORK_STATES} states), not a proof that no plan exists'
            if verdict != rs.SAME or not note.startswith('expected'):
                row.detail.append(note + (f' ({scene[0]} {scene[1]})' if scene else ' (after the last recorded move)'))
            import defender_eval
            asked_by_wave = defender_eval.asked_options(battle, moves, waves)
            combos_by_wave = {w: defender_eval.live_combos(folder, [t for (t, _), ww in zip(moves, waves) if ww == w]) for w in set(waves)}
            for w, d in sorted(defender_readings(work).items()):   # work order 72: what turn.py read, against what the live operator did on that wave
                import defender
                import defender_eval
                reading = defender.Reading(d['kind'], d['detail'], d['flags'], d['score'], d['rival'], d['template'],
                                           floor=int(d['detail']) if d['kind'] in ('combo_floor', 'combo_exact') else None)
                live = asked_by_wave.get(w)
                verdict_w, text_w = defender_eval.agree(reading, live or [], live is not None, combos_by_wave.get(w))
                row.detail.append(f'defender W{w}: {reading.label} flags {" ".join(reading.flags) or "none"}; live {" ".join(live) if live else "by hand"}: {verdict_w} ({text_w})')
                if verdict_w == 'LOOSER' and defender_eval.superseded(session, [t.name for (t, _), ww in zip(moves, waves) if ww == w]):
                    verdict_w = 'superseded'      # the live play was overruled by a later answer of the user (the gold cross of arena-1209)
                    row.detail[-1] += ' [superseded: ' + defender_eval.superseded(session, [t.name for (t, _), ww in zip(moves, waves) if ww == w]) + ']'
                if verdict_w == 'LOOSER':
                    row.verdict = rs.WORSE
                    row.detail.append(f'DEFENDER LOOSER: turn.py would play W{w} with less than the live operator asked for')
            broken = check_turn_plans(work, dev)
            if broken:
                row.verdict = rs.WORSE
                row.detail.append('CONSTRAINT BROKEN: ' + '; '.join(broken))
            mark_unstable(row, work)
            row.seconds = round(time.time() - started, 1)
            rows.append(row)
            # continue after the stop: at the scene that turn.py did not play (the operator takes over there)
            skip_wave = modes.get(wave) != 'ordinary' or (sent == 0 and reason.startswith('plan_handoff:defender_skill'))   # the operator takes the whole wave
            index += sum(1 for w in waves[index:] if w == wave) if skip_wave else max(sent, 1)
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
        plan = next((p for p in (folder / 'plan-b1.json', folder.parent / 'plan-b1.json', loop.parent / 'arena.json', loop.parent.parent / 'arena.json') if p.is_file()), None)
        name = loop.name[:18]
        ref_name = Path(str(record.get('wave_ref') or '').replace(chr(92), '/')).name
        if (loop / 'arena-start.png').is_file() and plan is not None:
            frames = [loop / 'arena-start.png', loop / 'turn-001.png']
            args = ['--plan', str(plan), '--wave', str(record.get('wave') or 1), '--max-turns', '1', '--waves-read']   # work order 80: the wave of the saved loop (sat-1212 loops of wave 2 to 5)
            import cv2
            import defender
            if defender.read(cv2.imread(str(loop / 'arena-start.png'))).kind == 'time_cut':
                # Work order 72: this defender has the hourglass (a shorter move time): turn.py stops unless the run declares the move time. The saved
                # loop is replayed to see whether today's turn.py still stops at the animated defender art, so the run types --time-cut-ms 4000.
                args += ['--time-cut-ms', '4000']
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
        elif reason.startswith('recording ends'):
            # The frames of the loop ran out: today's turn.py passed the check that stopped the live loop on these frames. It says nothing
            # else (no move was planned or sent).
            row.verdict = rs.PASSES
            row.detail = [f'live stopped at {live_reason}; today turn.py passes that check on these frames and then the recording ends']
        else:
            row.verdict = rs.SAME
            row.detail = [f'live stopped at {live_reason}; today it stops at {reason[:120]}']
        mark_unstable(row, work)
        row.seconds = round(time.time() - started, 1)
        rows.append(row)
    return rows


def run_turn(session, start=None, out=print, transport='usb', live_options=False):
    rs.use_main_folder_data()
    folder = rs.resolve(session)
    turns = rs.parse_actions(folder)
    rows = []
    with tempfile.TemporaryDirectory(prefix='replay-work-') as work:
        ctx = rs.make_context(session, work, transport)
        for row in live_loops(session, folder, ctx):
            rows.append(row)
            out(row.line())
        if not set(session.replace(chr(92), '/').rstrip('/').split('/')) & set(ARENA_SESSIONS):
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
            for row in play_battle(session, folder, number, battle, ctx, live_options):
                rows.append(row)
                out(row.line())
    return rows
