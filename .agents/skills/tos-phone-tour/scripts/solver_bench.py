"""Solver benchmark on the recorded boards (work order 70). See help/bench.txt (`solver_bench.py --help`).

Every recorded board that has a plan log (the sessions of replay_session.py) is solved again by today's solver with the constraints of its
wave and several combo targets, under the route limit of fast-hold and of conservative, on a FIXED work budget (states, no wall-clock cap;
puzzle boards on the work clock of work order 60). The result is a table that is the same on every run of one worker count. No phone, no adb.
"""
import argparse
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))

import helptext
import replay_session as rs
import route_limit
import touch_profile

PHONE = HERE.parents[3] / 'phone'   # `--phone DIR` runs another copy of phone/ (a snapshot, so that the code can change during a long run)
LETTERS = 'wfgldh'
LIVE_SPLIT = 15              # the split that spin.sh and turn.py run with: the default of autospin.js (phone/parallel.js DEFAULT_SPLIT, work order 134; before: cores - 1)
WORKERS = 8                  # beam shards: a state count depends on it (replay_session says the same); 8 is the same on every machine
STATES = 4000000             # autospin.js DEFAULT_SEARCH_STATES; no wall-clock cap (--search-ms=0)
LIMITS = {'fast-hold': touch_profile.FAST_HOLD, 'conservative': touch_profile.CONSERVATIVE}
FLOORS = ('f5', 'f6', 'f7', 'f8', 'f9')   # explicit first-batch floors N+ (the ladder of work order 59 runs inside the limit)
CAP_MS = 8000                # autospin.js DEFAULT_SEARCH_MS: the wall-clock cap that spin.sh and turn.py really run with (review 70 round 1, M1)
TARGETS = ('floor', 'max', 'total') + FLOORS + ('auto', 'autocap')
KINDS = ('plain', 'colour shield', 'clear-all', 'start/end', 'exact count', 'puzzle')
NOT_CONSTRAINTS = ('--dry', '--first-combos', '--beam', '--max-path', '--move-time-ms')   # the floor and the pins are not wave constraints


def move_limits(move_time_ms=None):
    """{name: route limit in cells} for the move time (default 5000 ms), host schedule, the worst case of route_limit.py."""
    return {name: route_limit.max_moves(move_time_ms, profile) for name, profile in LIMITS.items()}


# ---- the recorded boards -----------------------------------------------------------------------------------------------------------
def read_plan(folder, turn):
    path = folder / (turn.plan or '')
    return path.read_text(encoding='utf-8-sig', errors='replace') if turn.plan and path.is_file() else None


def sealed_columns(text):
    m = re.search(r'SEALED_COLS=\[([\d,]*)\]', text)
    return [int(x) for x in m[1].split(',') if x] if m else []


def kind_of(options, floor_exact):
    keys = {o[2:].split('=', 1)[0] for o in options if o.startswith('--')}
    if 'clear-all' in keys:
        return 'clear-all'
    if keys & {'start', 'end'}:
        return 'start/end'
    if keys & {'first-wave-have', 'first-wave-no', 'first-wave-have-enhanced'}:
        return 'colour shield'
    if floor_exact:
        return 'exact count'
    return 'plain'


def live_record(turn, facts, state, text=''):
    """What the live run had for this turn. `valid`: the plan log is a complete plan (DRY_RUN=1, no abort, no NOT_FOUND): a refused turn can
    still have a valid plan (the cell gate refused it), a dry-fail turn has none (the solver missed its floor); first/combos/moves are then None."""
    solve = facts['solve'] if facts else {}
    valid = 'DRY_RUN=1' in text and not re.search(r'ABORT=|NOT_FOUND', text)
    solve = solve if valid else {}
    return dict(turn=turn.name, state=state, valid=valid, first=int(solve['first']) if 'first' in solve else None,
                combos=int(solve['combos']) if 'combos' in solve else None, moves=int(solve['moves']) if 'moves' in solve else None,
                floor=next((o[len('--first-combos='):] for o in turn.options if o.startswith('--first-combos=')), ''))


def collect(sessions=None, only=None):
    """The boards of the recorded sessions, one entry per (board, wave constraints, exact or minimum floor). A turn counts when its plan
    log has the five BOARD_ROW lines of six plain colours (a refused special cell has no board). The live row is the played turn of the
    group if there is one, else the turn with the highest first-batch count."""
    rs.use_main_folder_data()
    groups = collections.OrderedDict()
    skipped = collections.Counter()
    for session in sessions or rs.SESSIONS:
        folder = rs.resolve(session)
        for turn in rs.parse_actions(folder):
            if turn.kind != 'spin':
                continue
            text = read_plan(folder, turn)
            if text is None:
                skipped['no plan log'] += 1
                continue
            facts = rs.plan_facts(text)
            rows = facts['rows']
            if rows is None or any(rs.LETTER.get(c) is None for row in rows for c in row):
                skipped['no plain board in the log (refused as a special cell)'] += 1
                continue
            constraints = tuple(sorted(o for o in turn.options if not o.startswith(NOT_CONSTRAINTS)))
            floor = next((o for o in turn.options if o.startswith('--first-combos=')), '')
            exact = bool(floor) and not floor.endswith(('+', 'max'))
            key = (tuple(map(tuple, rows)), constraints, floor if exact else '')
            group = groups.setdefault(key, dict(session=session, rows=rows, constraints=list(constraints), exact=floor if exact else '',
                                                sealed=sealed_columns(text), turns=[], live=[]))
            state = rs.live_state(turn)
            group['turns'].append(turn.name)
            group['live'].append((state, live_record(turn, facts, state, text), facts))
    boards = []
    for number, group in enumerate(groups.values(), 1):
        played = [x for x in group['live'] if x[0] in ('played', 'uncertain') and x[1]['valid']]
        found = [x for x in group['live'] if x[1]['valid'] and x[1]['first'] is not None]
        pick = (played[-1] if played else max(found, key=lambda x: x[1]['first']) if found else group['live'][-1])
        board = dict(id=f'{group["session"].replace("arena-task/", "")}:{group["turns"][0]}', session=group['session'], rows=group['rows'],
                     sealed=group['sealed'], constraints=group['constraints'], exact=group['exact'], turns=group['turns'],
                     kind=kind_of(group['constraints'], group['exact']), live=pick[1])
        board['live']['floors_tried'] = sorted({r[1]['floor'] for r in group['live'] if r[1]['floor']})
        board['live']['floor_flag'] = f'--first-combos={board["live"]["floor"]}' if board['live']['floor'] else ''
        boards.append(board)
    if only:
        boards = [b for b in boards if any(o in b['id'] or o in b['turns'] for o in only)]
    return boards, skipped


# ---- running the solver -----------------------------------------------------------------------------------------------------------
def board_text(board):
    thorn = set(board['sealed'])
    return '\n'.join(' '.join(rs.LETTER[c] + ('*' if x in thorn else '') for x, c in enumerate(row)) for row in board['rows']) + '\n'


def target_flags(board, target):
    """The flags of one target: the wave's constraints plus the combo target. floor = what the live run asked; max = --first-combos=max;
    total = --total-combos=max (an exact first-batch count of the wave stays); auto = the combo policy decides (no explicit target)."""
    flags = list(board['constraints'])
    if target == 'floor':
        flags += [board['live']['floor_flag']] if board['live'].get('floor_flag') else []   # exact `N` and `max` stay as they were typed
    elif target in FLOORS:
        flags += [f'--first-combos={target[1:]}+']
    elif target == 'max':
        flags += ['--first-combos=max']
    elif target == 'total':
        flags += ([f'--first-combos={board["exact"].split("=", 1)[1]}'] if board['exact'] else []) + ['--total-combos=max']
    elif target in ('auto', 'autocap'):   # autocap = the same flags, run with the real wall cap and the real worker count (see bench_board)
        flags += [f'--first-combos={board["exact"].split("=", 1)[1]}'] if board['exact'] else []
        flags += ['--combo-policy=auto']
    return flags


def solver_command(board_file, flags, limit, workers=WORKERS, states=STATES, search_ms=0):
    return ['node', str(PHONE / 'autospin.js'), '--dry', '--board', str(board_file), '--raw-board-log', '--work-log', f'--search-ms={search_ms}',
            f'--search-states={states}', f'--workers={workers}', f'--max-moves={limit}', *flags]


def parse_run(text):
    """Numbers of one solver output: status found | not-found | abort, first, combos, moves, states, ms, path, the reason line."""
    out = dict(status='found', first=None, combos=None, moves=None, states=None, ms=None, path=None, reason='')
    solve = re.search(r'^\[TOS\] SOLVE ms=(\d+) .* moves=(\d+) first=(\d+) .* combos=(\d+)', text, re.M)
    if solve:
        out.update(ms=int(solve[1]), moves=int(solve[2]), first=int(solve[3]), combos=int(solve[4]))
    work = re.search(r'^\[TOS\] SEARCH_WORK states=(\d+)', text, re.M)
    if work:
        out['states'] = int(work[1])
    path = re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)
    if path:
        out['path'] = [tuple(map(int, c.split(','))) for c in path[1].split()]
    abort = re.search(r'^\[TOS\] (ABORT=[^\n]{0,160}|NOT_FOUND[^\n]{0,160}|ERROR=[^\n]{0,160})', text, re.M)
    if 'DRY_RUN=1' not in text or abort:
        out['status'] = 'not-found' if re.search(r'NOT_FOUND|ABORT=(first-combos|total-combos|clear-all|first-wave|start-end)', text) else 'abort'
        out['reason'] = abort[1] if abort else 'no DRY_RUN line'
    out['policy'] = re.findall(r'^\[TOS\] (POLICY [^\n]*)$', text, re.M)
    return out


def run_solver(board, flags, limit, workers=WORKERS, states=STATES, timeout=600, search_ms=0):
    with tempfile.TemporaryDirectory(prefix='bench-') as tmp:
        file = Path(tmp) / 'board.txt'
        file.write_text(board_text(board), encoding='utf-8')
        started = time.time()
        proc = subprocess.run(solver_command(file, flags, limit, workers, states, search_ms), capture_output=True, text=True, encoding='utf-8',
                              errors='replace', timeout=timeout)
        seconds = round(time.time() - started, 2)
    text = proc.stdout + proc.stderr
    result = parse_run(text)
    result['seconds'] = seconds
    result['text'] = text
    return result


def replay_many(jobs):
    """Independent replay of (rows, path, sealed) jobs by BoardSimulator (phone/bench-replay.js): [{first, total}]."""
    if not jobs:
        return []
    proc = subprocess.run(['node', str(PHONE / 'bench-replay.js')], input=json.dumps(jobs), capture_output=True, text=True, timeout=300)
    if proc.returncode:
        raise RuntimeError('bench-replay.js failed: ' + proc.stderr[:300])
    return json.loads(proc.stdout)


def types_of(board):
    return [[LETTERS.index(rs.LETTER[c]) for c in row] for row in board['rows']]


def check_result(board, flags, result, live_facts=None):
    """Do the constraints hold? Work order 65 constraints() (flags of the wave, first-batch re-simulation on the BOARD_ROW colours) plus a
    fresh BoardSimulator replay of the route for the first-batch and the total combos (sealed columns included). Returns a list of problems."""
    if result['status'] != 'found' or not result['path']:
        return []
    text = result['text']
    facts = rs.plan_facts(text)
    problems = [p for p in rs.constraints(flags, facts, live_facts) if not (board['sealed'] and p.startswith('re-simulation'))]
    if len(result['path']) - 1 != result['moves']:
        problems.append('PATH length differs from SOLVE moves')
    return problems


def attach_replay(board, rows):
    """Add the fresh simulation to every found row of BOARD: rows is a list of dicts of results; adds `replay_first`, `replay_total`."""
    idx = [i for i, r in enumerate(rows) if r.get('path')]
    sim = replay_many([dict(rows=types_of(board), path=rows[i]['path'], sealed=board['sealed']) for i in idx])
    for i, s in zip(idx, sim):
        rows[i]['replay_first'], rows[i]['replay_total'] = s.get('first'), s.get('total')
        if s.get('first') != rows[i]['first'] or s.get('total') != rows[i]['combos']:
            rows[i].setdefault('problems', []).append(f'replay: first {s.get("first")} total {s.get("total")} against solver {rows[i]["first"]}/{rows[i]["combos"]}')


def bench_board(board, targets, limits, workers=WORKERS, states=STATES, out=None):
    rows = []
    live_facts = dict(solve={k: str(v) for k, v in (('first', board['live'].get('first')),) if v is not None}) if board['live'].get('first') else None
    missed = set()   # (limit, floor) pairs after the first floor that was not found: a higher floor is then not run (marked not-run)
    for target in targets:
        if (target == 'max' or target in FLOORS) and board['exact']:
            continue
        for limit_name, limit in limits.items():
            flags = target_flags(board, target)
            if target in FLOORS and limit_name in missed:
                rows.append(dict(board=board['id'], kind=board['kind'], target=target, limit=limit_name, max_moves=limit, flags=flags, status='not-run',
                                 first=None, combos=None, moves=None, states=None, ms=None, seconds=0, reason='a lower floor was not found under this limit',
                                 path=None, problems=[], policy=[]))
                continue
            capped = target == 'autocap'   # the real default of the tool: 8 s wall cap, 15 shards. NOT repeatable (the time cap depends on the machine and its load)
            result = run_solver(board, flags, limit, LIVE_SPLIT if capped else workers, states, search_ms=CAP_MS if capped else 0)
            if target in FLOORS and result['status'] != 'found':
                missed.add(limit_name)
            problems = check_result(board, flags, result, None)   # `max` against the live first batch is a finding (report table 4), not a broken constraint
            row = dict(board=board['id'], kind=board['kind'], target=target, limit=limit_name, max_moves=limit, flags=flags,
                       status=result['status'], first=result['first'], combos=result['combos'], moves=result['moves'], states=result['states'],
                       ms=result['ms'], seconds=result['seconds'], reason=result['reason'], path=result['path'], problems=problems,
                       policy=result.get('policy', []))
            rows.append(row)
    attach_replay(board, rows)
    for row in rows:
        row['holds'] = not row.get('problems')
        if out is not None:
            out.write(json.dumps(row, ensure_ascii=False) + '\n')
            out.flush()
    return rows


# ---- puzzle boards (puzzle-mode.js, work clock) ---------------------------------------------------------------------------------------
PUZZLES = (('arena-1209', 'b1w3', 'b1w3.plan'), ('arena-1209', 'b2w3', 'b2w3.plan'), ('arena-1209', 'b3w3', 'b3w3.plan'),
           ('relic-run', 'w9plan', 'w9plan.log'))


def puzzle_boards():
    """The recorded puzzle waves: the gate frame of the guarded drag (the board the live run planned on) and the manual mask of its plan."""
    rs.use_main_folder_data()
    out = []
    for session, name, plan in PUZZLES:
        folder = rs.resolve(session)
        turns = {t.name: t for t in rs.parse_actions(folder)}
        turn = turns.get(name)
        gate = (turn.gate or turn.manual) if turn else None
        text = (folder / plan).read_text(encoding='utf-8-sig', errors='replace')
        mask = re.search(r'PUZZLE_MASK=([\d,;]+)', text)
        live = re.search(r'PUZZLE_PLAN=(\w+) first=(\d+) moves=(\d+)', text)
        moves = (gate or {}).get('moves')
        rows = rs.plan_facts(text)['rows']
        types = [LETTERS.index(rs.LETTER[c]) for row in rows for c in row] if rows else None   # a plan log with a board: the types come from it
        out.append(dict(id=f'{session}:{name}', kind='puzzle', frame=folder / gate['id'] if gate else None, mask=mask[1] if mask else None, types=types,
                        live=dict(state=rs.live_state(turn) if turn else '?', first=int(live[2]) if live else None, moves=moves or (int(live[3]) if live else None))))
    return out


def puzzle_png(board, directory):
    import cv2
    import numpy as np
    import fake_device
    raw = fake_device.raw_bytes(board['frame'])
    rgb = np.frombuffer(raw, np.uint8).reshape(1170, 540, 3)
    big = cv2.resize(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), (1080, 2340), interpolation=cv2.INTER_NEAREST)   # the same reduction turn.frame_input undoes
    path = Path(directory) / (board['id'].replace(':', '-').replace('/', '-') + '.png')
    cv2.imwrite(str(path), big)
    return path


def puzzle_flags(target):
    """floor 3+/5+/7+ = one explicit floor (the ladder of the puzzle mode runs inside the move limit); default = no floor (5+, 4+, 3+, 1+);
    policy = `--combo-policy auto` (7+ above the plan floor 5+, then the same steps down)."""
    return [] if target == 'default' else ['--combo-policy', 'auto'] if target == 'policy' else ['--first-combos', target]


def run_puzzle(board, png, target, limit, timeout=900, extra=()):
    """One puzzle search. A board with `types` (30 colours from the BOARD_ROW lines of its plan log) goes through phone/bench-puzzle.js; the others
    through the command line with the reduced gate frame as a PNG. EXTRA: more flags (for example --combo-policy auto)."""
    flags = ['--max-moves', str(limit), *puzzle_flags(target), *extra]
    env = dict(os.environ, ANDROID_SERIAL='bench')
    started = time.time()
    if board.get('types'):
        proc = subprocess.run(['node', str(PHONE / 'bench-puzzle.js')], input=json.dumps(dict(types=board['types'], mask=board['mask'], flags=flags)),
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, env=env)
    else:
        cmd = ['node', '-r', str(PHONE / 'work-clock-preload.js'), str(PHONE / 'autospin.js'), '--puzzle', board['mask'], '--puzzle-image', str(png),
               '--dry', *flags]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, env=env)
    text = proc.stdout + proc.stderr
    plan = re.search(r'PUZZLE_PLAN=(\w+) first=(\d+) moves=(\d+) path=(.*)', text)
    clock = re.search(r'work_clock_ms=(\d+)', text)
    floor = re.search(r'PUZZLE_FLOOR=(\S+)', text)
    return dict(board=board['id'], kind='puzzle', target=target, limit_cells=limit, status='found' if plan else 'not-found',
                combos=int(plan[2]) if plan else None, moves=int(plan[3]) if plan else None, work_ms=int(clock[1]) if clock else None,
                floor=floor[1] if floor else '', seconds=round(time.time() - started, 2),
                reason='' if plan else (re.search(r'(NOT_FOUND[^\n]*|ERROR=[^\n]*)', text) or [''])[0][:200],
                path=[tuple(map(int, c.split(','))) for c in plan[4].split()] if plan else None)


# ---- the report -------------------------------------------------------------------------------------------------------------------
def pct(n, d):
    return f'{n} of {d}' if d else '-'


def median(values):
    values = sorted(v for v in values if v is not None)
    return values[len(values) // 2] if values else None


def distribution(counts, total):
    return ' '.join(f'{k}:{counts[k]}' for k in sorted(counts)) if total else '-'


def best_of(rows, field):
    values = [r[field] for r in rows if r['status'] == 'found' and r[field] is not None]
    return max(values) if values else None


def report(boards, rows, puzzles=(), skipped=None, limits=None):
    """Markdown tables from the result rows (see help/bench.txt for what each table says)."""
    by_board = collections.defaultdict(list)
    for r in rows:
        by_board[r['board']].append(r)
    info = {b['id']: b for b in boards}
    limits = limits or move_limits()
    lines = [f'## Solver benchmark: {len(by_board)} recorded boards, route limits {", ".join(f"{k} {v}" for k, v in limits.items())} cells, '
             f'work budget {STATES} states, workers {WORKERS}, no time cap', '']
    if skipped:
        lines.append('Turns left out: ' + '; '.join(f'{v} {k}' for k, v in skipped.items()) + '.')
        lines.append('')
    # table 1: live against now, first batch and total
    lines += ['### 1. First-batch and total combos: live against now', '',
              'Live = the played turn of the board, else the turn with the highest first batch. Now = best plan of any target under the limit '
              '(first batch: the `max` target and the floor; total: the `total` target and the others).', '',
              '| | live | now fast-hold | now conservative |', '|---|---|---|---|']
    live_first = collections.Counter(info[b]['live']['first'] for b in by_board if info[b]['live']['first'] is not None)
    live_total = collections.Counter(info[b]['live']['combos'] for b in by_board if info[b]['live']['combos'] is not None)
    now_first = {l: collections.Counter() for l in limits}
    now_total = {l: collections.Counter() for l in limits}
    for b, rs_ in by_board.items():
        for l in limits:
            sub = [r for r in rs_ if r['limit'] == l]
            f, t = best_of(sub, 'first'), best_of(sub, 'combos')
            if f is not None:
                now_first[l][f] += 1
            if t is not None:
                now_total[l][t] += 1
    names = list(limits)
    lines.append(f'| first batch (combos:boards) | {distribution(live_first, len(live_first))} | {distribution(now_first[names[0]], 1)} | {distribution(now_first[names[1]], 1)} |')
    lines.append(f'| total (combos:boards) | {distribution(live_total, len(live_total))} | {distribution(now_total[names[0]], 1)} | {distribution(now_total[names[1]], 1)} |')
    lines.append('')
    # table 2: reachability
    lines += ['### 2. How often is N+ reachable (best plan found inside the budget, a lower bound: not found is not proof)', '',
              '| wave kind | boards | limit | first 5+ | first 7+ | first 9+ | total 5+ | total 7+ | total 9+ |', '|---|---|---|---|---|---|---|---|---|']
    for kind in KINDS[:-1]:
        ids = [b for b in by_board if info[b]['kind'] == kind]
        if not ids:
            continue
        for l in limits:
            f = [best_of([r for r in by_board[b] if r['limit'] == l], 'first') or 0 for b in ids]
            t = [best_of([r for r in by_board[b] if r['limit'] == l], 'combos') or 0 for b in ids]
            lines.append(f'| {kind} | {len(ids)} | {l} | ' + ' | '.join(pct(sum(1 for v in f if v >= n), len(ids)) for n in (5, 7, 9)) + ' | '
                         + ' | '.join(pct(sum(1 for v in t if v >= n), len(ids)) for n in (5, 7, 9)) + ' |')
    allids = list(by_board)
    for l in limits:
        f = [best_of([r for r in by_board[b] if r['limit'] == l], 'first') or 0 for b in allids]
        t = [best_of([r for r in by_board[b] if r['limit'] == l], 'combos') or 0 for b in allids]
        lines.append(f'| all | {len(allids)} | {l} | ' + ' | '.join(pct(sum(1 for v in f if v >= n), len(allids)) for n in (5, 7, 9)) + ' | '
                     + ' | '.join(pct(sum(1 for v in t if v >= n), len(allids)) for n in (5, 7, 9)) + ' |')
    lines.append('')
    # table 3: cost
    lines += ['### 3. Cost: route length and search work (median over the boards where the target was found)', '',
              '| target | limit | found | median first | median total | median moves | median states | max states | median seconds here |', '|---|---|---|---|---|---|---|---|---|']
    for target in TARGETS:
        for l in limits:
            sub = [r for r in rows if r['target'] == target and r['limit'] == l]
            if not sub:
                continue
            ok = [r for r in sub if r['status'] == 'found']
            lines.append(f'| {target} | {l} | {len(ok)} of {len(sub)} | {median([r["first"] for r in ok])} | {median([r["combos"] for r in ok])} | '
                         f'{median([r["moves"] for r in ok])} | {median([r["states"] for r in ok])} | {max([r["states"] or 0 for r in ok], default=None)} | {median([r["seconds"] for r in ok])} |')
    lines.append('')
    # table 4: constraints
    real = [r for r in rows if r['status'] != 'not-run']
    broken = [r for r in real if r.get('problems')]
    lines += ['### 4. Constraints', '', f'{len(real)} solver runs, {sum(1 for r in real if r["status"] == "found")} with a plan; the constraints of the wave (colours, '
              f'clear-all, start/end, exact count, the first-batch re-simulation of work order 65 and a fresh BoardSimulator replay of the first-batch and total count) hold in '
              f'{sum(1 for r in real if r["status"] == "found" and not r.get("problems"))} of them; broken: {len(broken)}.']
    for r in broken[:20]:
        lines.append(f'- {r["board"]} {r["target"]} {r["limit"]}: ' + '; '.join(r['problems']))
    below = []
    for b in allids:
        live_first = info[b]['live']['first']
        for r in by_board[b]:
            if r['target'] == 'max' and r['status'] == 'found' and live_first and r['first'] is not None and r['first'] < live_first:
                below.append((b, r['limit']))
    tried = sum(1 for r in real if r['target'] == 'max' and r['status'] == 'found')
    lines += ['', f'The `max` target (`--first-combos=max`) gives FEWER first-batch combos than the live plan in {len(below)} of its {tried} plans: it has no ladder '
              '(table 3 shows no states for it) and is weaker than a floor. The policy does not use it.', '']
    # table 5: boards where a higher floor exists but the recorded/default target misses it
    lines += ['### 5. Boards where a higher floor exists than the live floor or the default search gives', '',
              '| board | kind | live (floor, first, total, moves) | default search now (fast-hold) first/total | best first (target) | best total | higher floor missed by |',
              '|---|---|---|---|---|---|---|']
    named = 0
    for b in allids:
        i = info[b]
        l0 = names[0]
        sub = [r for r in by_board[b] if r['limit'] == l0]
        floor = next((r for r in sub if r['target'] == 'floor'), None)
        best_f = max((r for r in sub if r['status'] == 'found' and r['first'] is not None), key=lambda r: (r['first'], r['combos']), default=None)
        best_t = max((r for r in sub if r['status'] == 'found' and r['combos'] is not None), key=lambda r: (r['combos'], -r['moves']), default=None)
        live_f = i['live']['first'] or 0
        live_t = i['live']['combos'] or 0
        gain_f = (best_f['first'] if best_f else 0) - live_f
        gain_t = (best_t['combos'] if best_t else 0) - live_t
        if gain_f >= 1 or gain_t >= 2:
            why = []
            if floor and floor['status'] == 'found' and floor['first'] is not None and best_f and best_f['first'] > floor['first']:
                why.append(f'floor target stops at first {floor["first"]} (a plan with {best_f["first"]} exists: {best_f["target"]})')
            elif floor and floor['status'] != 'found':
                why.append(f'floor target {floor["status"]}')
            else:
                why.append('no floor in the live call' if not i['live']['floor'] else f'the live floor {i["live"]["floor"]} is below what exists')
            named += 1
            lines.append(f'| {b} | {i["kind"]} | {i["live"]["floor"] or "-"}, {live_f or "-"}, {live_t or "-"}, {i["live"]["moves"] or "-"} | '
                         f'{floor["first"] if floor and floor["first"] is not None else "-"}/{floor["combos"] if floor and floor["combos"] is not None else "-"} | '
                         f'{best_f["first"] if best_f else "-"} ({best_f["target"] if best_f else "-"}) | {best_t["combos"] if best_t else "-"} | {"; ".join(why)} |')
    lines.append('')
    lines.append(f'{named} of {len(allids)} boards have a plan with at least one more first-batch combo, or two more total combos, than the live run.')
    lines.append('')
    for tname, label in (('auto', 'work budget only, no time cap (repeatable)'), ('autocap', 'with the 8 s wall cap and 15 workers, as spin.sh and turn.py run it (machine dependent)')):
        autos = [r for r in rows if r['target'] == tname]
        if autos:
            lines += ['### 7. The combo policy (`--combo-policy=auto`, no explicit target) against the live plan: ' + label, '',
                      'Compared only where the live route fits the limit (a live plan of 29 moves cannot be matched inside 23 cells: that is the limit, not the policy). '
                      '"better" = more total combos, or as many and more first-batch combos; "worse" = fewer total combos or (as many and fewer first-batch combos).', '',
                      '| limit | boards with a plan now | live route fits | better | same | worse | no plan now | median states | max states | median seconds here | constraints hold |', '|---|---|---|---|---|---|---|---|---|---|---|']
            worse_names = []
            for l in limits:
                sub = [r for r in autos if r['limit'] == l]
                ok = [r for r in sub if r['status'] == 'found']
                better = same = worse = fits = 0
                for r in ok:
                    lv = info[r['board']]['live']
                    if not lv['valid'] or lv['first'] is None or lv['moves'] is None or lv['moves'] > limits[l]:
                        continue
                    fits += 1
                    a, b = (r['combos'], r['first']), (lv['combos'], lv['first'])
                    if a > b:
                        better += 1
                    elif a == b:
                        same += 1
                    else:
                        worse += 1
                        worse_names.append(f'{r["board"]} {l}: now {r["first"]}/{r["combos"]} live {lv["first"]}/{lv["combos"]}')
                lines.append(f'| {l} | {len(ok)} of {len(sub)} | {fits} | {better} | {same} | {worse} | {len(sub) - len(ok)} | {median([r["states"] for r in ok])} | '
                             f'{max([r["states"] or 0 for r in ok], default=None)} | {median([r["seconds"] for r in ok])} | {sum(1 for r in ok if not r.get("problems"))} of {len(ok)} |')
            lines.append('')
            if worse_names:
                lines += ['Worse than the live plan (the live route fits the limit):'] + [f'- {n}' for n in worse_names] + ['']
            lines += ['By wave kind (policy first/total median against the best of all other targets, same limit):', '',
                      '| kind | limit | boards | policy median first | policy median total | best-other median first | best-other median total | policy below best-other total | policy equal or above |', '|---|---|---|---|---|---|---|---|---|']
            for kind in KINDS[:-1]:
                for l in limits:
                    ids = [b for b in by_board if info[b]['kind'] == kind]
                    pair = []
                    for b in ids:
                        a = next((r for r in by_board[b] if r['target'] == tname and r['limit'] == l and r['status'] == 'found'), None)
                        others = [r for r in by_board[b] if r['target'] not in ('auto', 'autocap') and r['limit'] == l and r['status'] == 'found']
                        if a and others:
                            pair.append((a, max(others, key=lambda r: (r['combos'], r['first']))))
                    if pair:
                        lines.append(f'| {kind} | {l} | {len(pair)} | {median([a["first"] for a, o in pair])} | {median([a["combos"] for a, o in pair])} | {median([o["first"] for a, o in pair])} | '
                                     f'{median([o["combos"] for a, o in pair])} | {sum(1 for a, o in pair if a["combos"] < o["combos"])} | {sum(1 for a, o in pair if a["combos"] >= o["combos"])} |')
            lines.append('')
    if puzzles:
        lines += ['### 6. Puzzle waves (work clock, mask of the recorded plan)', '', '| board | live (first, moves) | target | limit | combos | moves | work ms | floor reached |', '|---|---|---|---|---|---|---|---|']
        for r in puzzles:
            live = r.get('live') or {}
            lines.append(f'| {r["board"]} | {live.get("first")}, {live.get("moves")} | {r["target"]} | {r["limit_cells"]} | {r["combos"] or "-"} | {r["moves"] or "-"} | {r["work_ms"]} | {r["floor"] or r["reason"][:60]} |')
        lines.append('')
    return '\n'.join(lines)


def load_rows(path):
    return [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]


def merge_rows(paths):
    """The rows of several result files; a (board, target, limit) that two files hold counts once (the first file wins)."""
    seen, out = set(), []
    for path in paths:
        for r in load_rows(path):
            key = (r['board'], r['target'], r.get('limit', r.get('limit_cells')))
            if key not in seen:
                seen.add(key)
                r['problems'] = [x for x in r.get('problems', []) if not x.startswith('--first-combos=max:')]   # a first version of the tool counted this finding as a broken constraint
                r['holds'] = not r['problems']
                out.append(r)
    return out


# ---- command line -------------------------------------------------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, epilog=helptext.text('bench'), formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('command', choices=['list', 'run', 'puzzle', 'report'], help='list the boards; run the solver on them; puzzle: the puzzle waves; report: tables from a result file')
    p.add_argument('--out', type=Path, nargs='+', help='result file (JSON lines). run and puzzle append to the first one and skip what it already holds; report merges several')
    p.add_argument('--only', metavar='ID,ID', help='boards by id (session:first-turn) or turn name')
    p.add_argument('--targets', default='floor,max,total', help='comma list of floor, max, total, f5 f6 f7 f8 f9 (first-batch floor N+), auto (default floor,max,total)')
    p.add_argument('--move-time-ms', type=int, default=None, help='move time for the two route limits (default 5000)')
    p.add_argument('--workers', type=int, default=WORKERS, help=f'solver workers (default {WORKERS}: the numbers depend on it)')
    p.add_argument('--limits', metavar='NAME,NAME', help='only these route limits: fast-hold, conservative (default both)')
    p.add_argument('--share', type=Path, nargs='*', default=[], help='result files of other runs on the same targets: their rows count as done (read again before every board), so several runs split the work')
    p.add_argument('--reverse', action='store_true', help='run the boards from the last to the first (two runs can share the work; reports merge the files)')
    p.add_argument('--phone', type=Path, help='another copy of the phone/ folder (autospin.js, ../algorithm.js): a snapshot for a long run')
    a = p.parse_args(argv)
    if a.phone:
        global PHONE
        PHONE = a.phone.resolve()
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    boards, skipped = collect(only=a.only.split(',') if a.only else None)
    limits = move_limits(a.move_time_ms)
    if a.limits:
        limits = {k: v for k, v in limits.items() if k in a.limits.split(',')}
    if a.command == 'list':
        for b in boards:
            print(f'{b["id"]:<22} {b["kind"]:<14} live={b["live"]["state"]:<9} first={b["live"]["first"]} total={b["live"]["combos"]} moves={b["live"]["moves"]} '
                  f'floor={b["live"]["floor"] or "-"} turns={len(b["turns"])} {" ".join(b["constraints"])}')
        print(f'{len(boards)} boards; left out: {dict(skipped)}')
        return 0
    if a.command == 'report':
        rows = merge_rows(a.out)
        puzzles = [r for r in rows if r.get('kind') == 'puzzle']
        print(report(boards, [r for r in rows if r.get('kind') != 'puzzle'], puzzles, skipped, limits))
        return 0
    if not a.out:
        p.error('--out FILE is needed')
    target_file = a.out[0]
    done = {(r['board'], r['target'], r.get('limit', r.get('limit_cells'))) for r in load_rows(target_file)} if target_file.is_file() else set()
    with target_file.open('a', encoding='utf-8') as out:
        if a.command == 'run':
            for b in (reversed(boards) if a.reverse else boards):
                others = {(r['board'], r['target'], r.get('limit', r.get('limit_cells'))) for f in a.share if f.is_file() for r in load_rows(f)}
                todo = [t for t in a.targets.split(',') if any((b['id'], t, l) not in done and (b['id'], t, l) not in others for l in limits)]
                if not todo:
                    continue
                for row in bench_board(b, todo, limits, a.workers, STATES, out):
                    print(f'{row["board"]:<22} {row["target"]:<6} {row["limit"]:<12} {row["status"]:<9} first={row["first"]} total={row["combos"]} moves={row["moves"]} '
                          f'states={row["states"]} {row["seconds"]}s {"OK" if row["holds"] else "BROKEN: " + "; ".join(row["problems"])}', flush=True)
        else:
            with tempfile.TemporaryDirectory(prefix='bench-puzzle-') as tmp:
                for b in puzzle_boards():
                    png = None if b.get('types') else puzzle_png(b, tmp)
                    for l_name, l in limits.items():
                        for target in ('default', 'policy', '3+', '5+', '7+'):
                            if (b['id'], target, l_name) in done:
                                continue
                            row = run_puzzle(b, png, target, l)
                            row['limit'] = l_name
                            row['live'] = b['live']
                            out.write(json.dumps(row, ensure_ascii=False) + '\n')
                            out.flush()
                            print(f'{row["board"]:<22} {target:<8} {l_name:<12} {row["status"]:<9} combos={row["combos"]} moves={row["moves"]} work_ms={row["work_ms"]} {row["floor"]}', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
