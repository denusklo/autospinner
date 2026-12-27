"""Replay a recorded session through today's tools, offline (work order 65). See help/replay.txt (`replay_session.py --help`).

For every recorded turn the REAL pipeline runs against the fake phone of fake_device.py: capture, readers, special_cells and state
kinds, the node solver with the recorded options, the pre-touch checks, the drag schedule, the post-drag observation and the STATUS
line. The result is compared with what happened live. No phone, no adb, no touch: the touch stream is a recorder.
"""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))

import helptext
import plan_replay
import shield_counts

LETTER = dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h')
SESSIONS = ['arena-1209', 'arena-task/run7', 'arena-task/run8', 'arena-task/run9', 'arena-task/run10', 'arena-task/run11',
            'arena-task/run12', 'arena-task/run13', 'relic-run', 'arena-t1',
            'sat-1212/b1', 'sat-1212/b2', 'sat-1212/b3', 'sat-1212/b4', 'sat-1212/b5']   # sat-1212: the five arena battles of 2026-12-12/13 (work order 80)
BETTER, WORSE, SAME, CANNOT = 'better', 'WORSE', 'same', 'cannot-replay'
LATER = 'with-more-work'   # found only with more solver work than the time cap of the live tool allows (review 65 round 2, H1): LIVE_CAP
LIVE_CAP = {False: '8 s cap', True: '13 s cap (8 s of the ladder and 5 s of the wide rungs)'}   # issue #78: key = the wide rungs ran. DEFAULT_SEARCH_MS and WIDE_EXTRA_MS of phone/autospin.js
PASSES = 'passes-check'   # turn mode: a saved live loop that stopped at a check; today's turn.py passes it on those frames
STOP = 'UNEXPECTED-STOP'   # turn mode only: turn.py stopped where the live move was sent, for a reason a plan does not expect


# ---- where the recorded data lives ---------------------------------------------------------------------------------------------
def main_folder():
    """The repository's main folder (a builder worktree reads recorded data from there, read only)."""
    root = HERE.parents[3]
    done = subprocess.run(['git', '-C', str(root), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                          capture_output=True, text=True)
    if done.returncode != 0:
        return root
    return Path(done.stdout.strip()).parent


def data_root():
    env = os.environ.get('TOS_SHOTS')
    if env:
        return Path(env)
    local = HERE.parents[3] / 'phone' / 'screenshots'
    return local if local.is_dir() else main_folder() / 'phone' / 'screenshots'


def use_main_folder_data():
    """In a builder worktree the answer store and the cell model are read from the main folder (as run-tests.js does)."""
    main = main_folder()
    if main != HERE.parents[3]:
        os.environ.setdefault('TOS_CELLS_DATA', str(main / 'phone' / 'datasets' / 'cells'))
        os.environ.setdefault('TOS_REVIEW', str(main / 'phone' / 'datasets' / 'review'))
        os.environ.setdefault('TOS_SHOTS', str(main / 'phone' / 'screenshots'))


def resolve(session):
    path = Path(session)
    if not path.is_absolute():
        path = data_root() / session
    if not (path / 'actions.log').is_file():
        raise ValueError(f'No actions.log in {path}. Name a recorded session folder, e.g. arena-1209.')
    return path


# ---- parsing the recorded actions.log -------------------------------------------------------------------------------------------
@dataclass
class Turn:
    name: str
    kind: str = 'spin'                  # spin | drag (a drag.py run with a recorded plan)
    options: list = field(default_factory=list)
    dry: bool = False
    ts: str = ''
    live_exit: int = None               # exit of the guarded spin line (spin) or of the drag (drag)
    gate: dict = None                   # the guarded drag of this turn: id, ref, plan, exit, message, profile, schedule, samples
    manual: dict = None                 # a drag.py run that the commander sent after the spin was refused
    status: str = None                  # the recorded STATUS line
    live_notes: list = field(default_factory=list)
    plan: str = None                    # plan log file name
    ref: str = None                     # reference frame file name
    animated: str = 'none'
    order: int = 0


def tokens(text):
    """`--a=1 --b 2 --dry` as a list of `--key=value` strings (spin.sh did the same)."""
    parts, out = text.split(), []
    i = 0
    while i < len(parts):
        part = parts[i]
        if part.startswith('--') and '=' not in part and i + 1 < len(parts) and not parts[i + 1].startswith('--'):
            out.append(f'{part}={parts[i + 1]}')
            i += 2
        else:
            out.append(part)
            i += 1
    return out


def parse_actions(folder):
    """The turns of a session in recorded order, from its actions.log (the only record of every command and its exit)."""
    turns, by_name, gates = [], {}, {}
    last_gate = None
    for number, raw in enumerate((folder / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines()):
        parts = [p.strip() for p in raw.split(' | ')]
        if len(parts) < 3:
            continue
        ts, second, rest = parts[0], parts[1], parts[2:]
        if second.startswith('drag-gate-'):
            gate = gates.setdefault(second, dict(id=second, line=number))
            body = ' | '.join(rest)
            if rest[0].endswith(('.raw', '.png')) and len(rest) >= 3 and rest[1].endswith(('.log', '.plan')):
                gate.update(ref=rest[0], plan=rest[1], ts=ts, animated=rest[2].replace('animated=', ''))
                m = re.search(r'from \((\d+), (\d+)\), (\d+) moves', body)
                if m:
                    gate['moves'] = int(m[3])
                gate['started'] = number
            elif 'capture_age_s=' in body:
                for key, pattern in (('profile', r'profile=([\w:-]+)'), ('schedule', r'schedule=(host|device)'),
                                     ('observer', r'observer=([\w-]+)'), ('samples', r'samples=(\d+)'),
                                     ('stable_s', r'stable_s=([\d.]+)'), ('down_to_up_ms', r'down_to_up_ms=([\d.]+)')):
                    m = re.search(pattern, body)
                    if m:
                        gate[key] = m[1]
            elif rest[0].startswith('exit='):
                gate['exit'] = int(rest[0][5:])
                gate['message'] = ' | '.join(rest[1:])
                gate['ended'] = number
            elif 'cell ' in body or 'enhanced rune' in body or 'live frame' in body:
                gate.setdefault('notes', []).append(body)
            last_gate = gate
            continue
        name = second
        body = ' | '.join(rest)
        if name == 'exception move':   # the commander's script played this move with cells of the guard skipped
            if last_gate is not None and 'exit' not in last_gate:
                last_gate['exception'] = body[:200]
            continue
        m = re.match(r'guarded spin (?!exit)(.*)$', rest[0])
        if m and len(rest) >= 2 and rest[1].endswith('.log'):
            t = Turn(name=name, options=tokens(m[1]), ts=ts, plan=rest[1], ref=f'{name}.ref.raw', order=number)
            t.dry = '--dry' in t.options
            by_name[name] = t
            turns.append(t)
            continue
        m = re.match(r'guarded spin exit (\d+)', rest[0])
        if m and name in by_name:
            by_name[name].live_exit = int(m[1])
            by_name[name].exit_line = number
            continue
        if rest[0].startswith('STATUS') and name in by_name:
            by_name[name].status = rest[0]
            continue
        if name in by_name and (rest[0].startswith('cell ') or rest[0].startswith('enhanced rune')):
            by_name[name].live_notes.append(rest[0])
    # attach guarded drags to their spin turn; the rest are drag.py runs with a recorded plan
    attached = set()
    for gate in gates.values():
        if 'ref' not in gate:
            continue
        stem = gate['ref'][:-len('.ref.raw')] if gate['ref'].endswith('.ref.raw') else None
        t = by_name.get(stem) if stem else None
        if t is not None and gate['plan'] == t.plan:
            attached.add(gate['id'])
            if gate['started'] > getattr(t, 'exit_line', 10 ** 9):
                t.manual = gate   # sent by hand with drag.py after the spin was refused
            elif t.gate is None or t.gate.get('exit', 9) != 0:
                t.gate = gate
    for gate in gates.values():
        if 'ref' in gate and gate['id'] not in attached:
            t = Turn(name=Path(gate['plan']).stem, kind='drag', ts=gate.get('ts', ''), plan=gate['plan'], ref=gate['ref'],
                     gate=gate, live_exit=gate.get('exit'), animated=gate.get('animated', 'none'), order=gate['started'])
            turns.append(t)
    turns.sort(key=lambda t: t.order)
    seen = {}
    for t in turns:   # one drag.py run per gate record: the same plan can be sent (and refused) several times
        if t.kind == 'drag':
            seen[t.name] = seen.get(t.name, 0) + 1
            if seen[t.name] > 1:
                t.name = f'{t.name}#{seen[t.name]}'
    return turns


def live_state(t):
    """What happened live: played | uncertain | refused | exception | dry-ok | dry-fail | unknown. `exception`: the commander's script
    sent the move with some cells of the guard skipped; the guard itself did not accept it (counts as refused)."""
    if t.kind == 'drag':
        e = t.gate.get('exit') if t.gate else None
        if t.gate and t.gate.get('exception'):
            return 'exception'
        return {0: 'played', 3: 'uncertain', 1: 'refused'}.get(e, 'unknown')
    if t.dry:
        return {0: 'dry-ok', 1: 'dry-fail'}.get(t.live_exit, 'unknown')
    if t.gate is not None and t.live_exit is not None:
        return {0: 'played', 3: 'uncertain', 1: 'refused'}.get(t.gate.get('exit', t.live_exit), 'unknown')
    return {0: 'played', 1: 'refused', 3: 'uncertain'}.get(t.live_exit, 'unknown')


# ---- plan facts and the constraints a wave needed ---------------------------------------------------------------------------------
def plan_facts(text):
    facts = dict(solve={}, path=None, results={}, cleared=None, not_found='NOT_FOUND' in text, rows=None)
    m = re.search(r'^\[TOS\] SOLVE (.*)$', text, re.M)
    if m:
        facts['solve'] = dict(tok.split('=', 1) for tok in m[1].split() if '=' in tok)
    m = re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)
    if m:
        facts['path'] = [tuple(map(int, c.split(','))) for c in m[1].split()]
    for key, value in re.findall(r'^\[TOS\] ([A-Z_]+_RESULT)=(.*)$', text, re.M):
        facts['results'][key] = value.strip()
    m = re.search(r'^\[TOS\] CLEAR_ALL=(.*)$', text, re.M)
    facts['clear_all'] = m[1].strip() if m else None
    # Work order 128 (issue #78): the wide rungs of the solver (work order 112) run after the ladder and have a line of their own, WIDE_WORK. The time cap can end either.
    # Issue #155, L6: so have the two searches with a time limit of their own (phone/search-limit.js): the L groups and the shape.
    facts['cut_by_time'] = [name for name in ('LADDER_WORK', 'WIDE_WORK', 'L_GROUPS_WORK', 'SHAPE_GROUPS_WORK', 'SHAPE_WORK') if re.search(rf'{name} .*stopped_by=time', text)]
    facts['stopped_by_time'] = bool(facts['cut_by_time'])
    m = re.search(r'^\[TOS\] LADDER_WORK states=(\d+) of (\d+) ms=(\d+)(?: stopped_by=(\w+))?', text, re.M)
    m2 = re.search(r'^\[TOS\] WORKERS=(\d+)', text, re.M)
    facts['workers'] = int(m2[1]) if m2 else None
    facts['ladder'] = dict(states=int(m[1]), budget=int(m[2]), ms=int(m[3]), stopped_by=m[4]) if m else None
    m = re.search(r'^\[TOS\] WIDE_WORK states=(\d+) of (\d+) ms=(\d+)(?: stopped_by=(\w+))?', text, re.M)
    facts['wide'] = dict(states=int(m[1]), budget=int(m[2]), ms=int(m[3]), stopped_by=m[4]) if m else None
    m = re.search(r'^\[TOS\] FIRST_WAVE_CLEARED=(.*)$', text, re.M)
    if m:
        facts['cleared'] = [tuple(map(int, c.split(','))) for c in m[1].split()]
    rows = re.findall(r'^\[TOS\] BOARD_ROW(\d+)=(.*)$', text, re.M)
    if len(rows) == 5:
        facts['rows'] = [r.split(',') for _, r in rows]
    facts['twos'], facts['twos_when'] = plan_replay.twos(text), plan_replay.kind(text)   # work order 168: the colours that clear in twos (2消), and in which batches
    facts['turns'] = plan_replay.turns(text)   # work order 173: so many moves turn the entered rune into the type of the start rune
    facts['log'] = text   # work order 179: for the demands of a shield (shield_counts.judged)
    facts['kept'] = plan_replay.kept(text)   # work order 170: the colours that no batch clears (--keep), and what the second count says about them (None: they stay)
    facts['kept_problem'] = plan_replay.keeps(text, facts['kept'], facts['twos'], facts['twos_when']) if facts['kept'] and facts['solve'] else None
    return facts


def search_work(facts):
    """The work of the whole search of a plan log: the ladder plus the wide rungs that ran after it (they share the work budget, so the states add up), or None without
    a ladder. `stopped_by` is that of the LAST part that ran: a budget that ended a wide rung is not in the LADDER_WORK line (work order 128)."""
    ladder, wide = facts['ladder'], facts['wide']
    if not ladder or not wide:
        return ladder
    return dict(states=ladder['states'] + wide['states'], budget=wide['budget'], ms=ladder['ms'] + wide['ms'], stopped_by=wide['stopped_by'])


def unstable_note(cut):
    """Text for a row whose solver was ended by its time cap. CUT: the names of the work lines that say so."""
    where = ' and '.join(f'{name} stopped_by=time' for name in cut)
    return (f'unstable: the solver stopped at its time cap ({where}{"; the cap ended the wide rungs" if "WIDE_WORK" in cut else ""}); '
            'the result depends on the machine')


def target(value):
    """`5+` -> (5, True) at least, `5` -> (5, False) exactly, anything else None."""
    m = re.fullmatch(r'(\d+)(\+?)', value)
    return (int(m[1]), bool(m[2])) if m else None


def simulate_first_batch(facts):
    """Independent count of the first batch (work order 65, review 65 M2): swap along the route on the BOARD_ROW colours, find every
    run of three or more in a line (of two or more for a colour of facts['twos'] that clears in twos in the first batch, work order 168), count the connected same-colour groups. Only for a board of six plain colours. Returns
    (combos, matched cells) or None. On the 159 recorded plain-board plan logs it equals the solver's `first` and FIRST_WAVE_CLEARED."""
    rows, path = facts.get('rows'), facts.get('path')
    if rows is None or not path:
        return None
    grid = [[LETTER.get(c) for c in row] for row in rows]
    if any(c is None for row in grid for c in row):
        return None
    start = grid[path[0][1]][path[0][0]]
    for step, ((x, y), (u, v)) in enumerate(zip(path, path[1:]), 1):
        if step <= facts.get('turns', 0):   # work order 173: the first runes that the finger enters turn into the type of the start rune
            grid[v][u] = start
        grid[y][x], grid[v][u] = grid[v][u], grid[y][x]
    matched, two = set(), plan_replay.twos_in(1, facts.get('twos') or '', facts.get('twos_when') or 'all')
    for y in range(5):
        for x in range(6):
            c = grid[y][x]
            n = plan_replay.need(c, two)
            if x + n <= 6 and all(grid[y][x + i] == c for i in range(n)):
                matched |= {(x + i, y) for i in range(n)}
            if y + n <= 5 and all(grid[y + i][x] == c for i in range(n)):
                matched |= {(x, y + i) for i in range(n)}
    seen, combos = set(), 0
    for cell in sorted(matched):
        if cell in seen:
            continue
        combos += 1
        todo = [cell]
        seen.add(cell)
        while todo:
            x, y = todo.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (x + dx, y + dy)
                if q in matched and q not in seen and grid[q[1]][q[0]] == grid[y][x]:
                    seen.add(q)
                    todo.append(q)
    return combos, matched


def result_ok(text):
    return text is not None and text.split()[-1:] == ['ok']


def self_check(facts):
    """What a plan log says about itself, for a plan that has no recorded options (a drag.py plan): no MISS / ABORT, every
    RESULT line and CLEAR_ALL line says ok, and the independent first-batch count agrees with the solver."""
    broken = []
    for key, value in facts['results'].items():
        if not result_ok(value):
            broken.append(f'{key} is {value!r}')
    if facts.get('clear_all') is not None and not result_ok(facts['clear_all']):
        broken.append(f'CLEAR_ALL is {facts["clear_all"]!r}')
    solve = facts['solve']
    sim = simulate_first_batch(facts) if solve else None
    if sim is not None and 'first' in solve:
        if sim[0] != int(solve['first']):
            broken.append(f're-simulation counts {sim[0]} first-batch combos, the solver says {solve["first"]}')
        if facts['cleared'] and set(facts['cleared']) != sim[1]:
            broken.append('re-simulation: the cells of the first batch differ from FIRST_WAVE_CLEARED')
    return broken


def constraints(options, facts, live_facts=None):
    """What the options demanded of the plan, checked on the plan's own facts and on an independent re-simulation of the first batch.
    LIVE_FACTS: the plan log of the live run, for `--first-combos=max` (today's first batch must not be smaller). Returns the list of
    broken constraints. Not checked: --max-path (the first search only, the ladder goes further), --shock-bases, --enhanced-cell."""
    broken, solve, path = [], facts['solve'], facts['path']
    if not solve or path is None:
        return ['no plan']
    flags = dict(o[2:].split('=', 1) for o in options if o.startswith('--') and '=' in o)
    for flag, field_ in (('first-combos', 'first'), ('first-attr-combos', 'firstAttr'), ('first-runes', 'firstRunes')):
        want = target(flags.get(flag, ''))
        if want and field_ in solve:
            have = int(solve[field_])
            if (have < want[0]) if want[1] else (have != want[0]):
                broken.append(f'--{flag}={flags[flag]} but {field_}={have}')
    if flags.get('first-combos') == 'max' and live_facts and live_facts['solve'].get('first') and solve.get('first'):
        if int(solve['first']) < int(live_facts['solve']['first']):
            broken.append(f'--first-combos=max: first={solve["first"]} today, {live_facts["solve"]["first"]} live')
    for flag, key in (('first-wave-have', 'FIRST_WAVE_HAVE_RESULT'), ('first-wave-no', 'FIRST_WAVE_NO_RESULT'),
                      ('first-wave-have-enhanced', 'FIRST_WAVE_HAVE_ENHANCED_RESULT'), ('avoid-clear', 'AVOID_CLEAR_RESULT'),
                      ('no-solvable', 'NO_SOLVABLE_RESULT')):
        if flag in flags:
            result = facts['results'].get(key)
            if not result_ok(result):
                broken.append(f'--{flag}={flags[flag]} but {key} is {result!r}')
    asked, counted = (plan_replay.letters(flags.get('2-match')), flags.get('2-match-when', 'all')), (facts.get('twos') or '', facts.get('twos_when') or 'all')
    if (set(asked[0]), asked[1]) != (set(counted[0]), counted[1]):   # work order 168: else the count below is the count of another rule
        broken.append(f'--2-match={flags.get("2-match")} (in {asked[1]}) but the plan clears in twos: {counted[0] or "none"} (in {counted[1]})')
    if 'convert' in flags or facts.get('turns'):   # work order 173
        result = facts['results'].get('CONVERT_RESULT')
        if flags.get('convert') != f'start:{facts.get("turns")}' or not result_ok(result):
            broken.append(f'--convert={flags.get("convert")} but the plan turns {facts.get("turns") or "no"} rune(s), and CONVERT_RESULT is {result!r}')
    if 'keep' in flags and not (flags.get('overlay') and set(plan_replay.letters(flags['keep'])) <= {LETTER.get(c.partition(':')[0]) for c in (facts['results'].get('FIRST_WAVE_NO_RESULT') or '').split(' ')[0].split(',')}):
        # work order 170. (Under the green grid only the first batch clears: spin_one.py asks the solver for that batch, and the line FIRST_WAVE_NO_RESULT is judged with the others)
        result = facts['results'].get('KEEP_RESULT')
        if not result_ok(result) or set(plan_replay.letters(flags['keep'])) != set(facts.get('kept') or '') or facts.get('kept_problem'):
            broken.append(f'--keep={flags["keep"]} but KEEP_RESULT is {result!r}' + (f', and the second count says: {facts["kept_problem"]}' if facts.get('kept_problem') else ''))
    demands = shield_counts.first_batch(options) if flags.get('overlay') else options   # work order 179
    problem, judged = shield_counts.judged(demands, facts.get('log') or '')
    broken += ([f'the demand of a shield cannot be counted: {problem}'] if problem and shield_counts.asked(options) else []) + [f'{words}, by the second count' for met, words, same in judged if not (met and same)]
    if 'clear-all' in flags and not result_ok(facts.get('clear_all')):
        broken.append(f'--clear-all={flags["clear-all"]} but CLEAR_ALL is {facts.get("clear_all")!r}')
    for flag, index in (('start', 0), ('end', -1)):
        if flag in flags and tuple(map(int, flags[flag].split(','))) != path[index]:
            broken.append(f'--{flag}={flags[flag]} but the route {"starts" if index == 0 else "ends"} on {path[index][0]},{path[index][1]}')
    stops = set()
    if 'stop-cell' in flags:
        stops |= {tuple(map(int, c.split(','))) for c in flags['stop-cell'].split('+')}
    if 'stop-rows' in flags:
        stops |= {(x, int(r)) for r in flags['stop-rows'].split(',') for x in range(6)}
    if stops:
        bad = [c for c in path[:-1] if c in stops]
        if bad:
            broken.append('the route starts on or passes through cell(s) that must only end the move: ' + ' '.join(f'{x},{y}' for x, y in dict.fromkeys(bad)))
    if 'no-end-cell' in flags:   # work order 105: the route may not END on these cells
        no_end = {tuple(map(int, c.split(','))) for c in flags['no-end-cell'].split('+')}
        if len(path) > 0 and path[-1] in no_end:
            broken.append(f'--no-end-cell={flags["no-end-cell"]} but the route ends on {path[-1][0]},{path[-1][1]}')
    broken += [b for b in self_check(facts) if b.startswith('re-simulation')]
    return broken


# ---- the predicted release rows against the recorded release frame ------------------------------------------------------------------
MONTAGE_CELL, MONTAGE_TOP = 60, 67       # f_NAME_rel.png (rel.py): three 360x387 frames, the board at y 67..367, 60 px per cell


def release_score(montage, ref_frame, facts, path):
    """Colour of each of the 30 cells in the three frames of a release montage against the rows that drag.release_rows predicts
    after the swaps of PATH (before the matches dissolve). Cell colours are classified by the nearest of six prototypes: the mean
    colour of the centre of the cells of the reference board with that colour (same renderer, other scale). A dissolving or hidden
    cell may read wrong, so the best of the three frames counts. Returns (matching cells, readable cells, best frame) or None."""
    import cv2
    import numpy as np
    import drag
    rows = facts.get('rows')
    if rows is None or not path:
        return None
    letters = [[LETTER.get(c) for c in row] for row in rows]
    if any(c is None for row in letters for c in row):
        return None
    after = plan_replay.moved({(x, y): c for y, row in enumerate(letters) for x, c in enumerate(row)}, path, facts.get('turns', 0))   # (with the runes that turn on the way, work order 173)
    image = cv2.imread(str(montage))
    if image is None or image.shape != (387, 1080, 3):
        return None
    board = drag.board(ref_frame)
    size = board.shape[1] // 6
    sums = {}
    for r in range(5):
        for c in range(6):
            tile = board[r * size:(r + 1) * size, c * size:(c + 1) * size]
            sums.setdefault(letters[r][c], []).append(tile[size // 3:2 * size // 3, size // 3:2 * size // 3].reshape(-1, 3).mean(axis=0))
    protos = {k: np.median(np.array(v), axis=0) for k, v in sums.items()}
    best = None
    for k in range(3):
        match = readable = 0
        for r in range(5):
            for c in range(6):
                x0, y0 = k * 360 + c * MONTAGE_CELL, MONTAGE_TOP + r * MONTAGE_CELL
                mean = image[y0 + 20:y0 + 40, x0 + 20:x0 + 40].reshape(-1, 3).mean(axis=0)
                name, dist = min(((n, float(np.linalg.norm(mean - p))) for n, p in protos.items()), key=lambda t: t[1])
                if dist > 70:
                    continue
                readable += 1
                match += name == after[c, r]
        if best is None or match > best[0]:
            best = (match, readable, k + 1)
    return best


# ---- the result of one replayed turn --------------------------------------------------------------------------------------------
@dataclass
class Row:
    session: str
    name: str
    kind: str
    live: str
    now: str = ''
    verdict: str = ''
    detail: list = field(default_factory=list)
    seconds: float = 0.0
    workers: int = None   # solver workers of the plan log (WORKERS=N): the numbers of a row depend on it
    rules: str = ''      # cell-gate rules that accepted inexact cells today (a, b = saved user answer, c = enhanced rune)

    def shown_verdict(self):
        return self.verdict + (f'[{self.rules}]' if self.rules and self.verdict == BETTER else '')

    def line(self):
        return f'{self.name:<22} {self.kind:<5} live={self.live:<9} now={self.now:<14} {self.shown_verdict():<18} ' + '; '.join(self.detail)


def rule_letters(notes):
    return sorted({m[1] for n in notes for m in [re.search(r'rule ([abc])\b', n)] if m})


def neighbour_profile(turns, index):
    """Profile of the nearest recorded drag (a dry turn has none): the profile that the session used at that time."""
    order = sorted(range(len(turns)), key=lambda j: abs(j - index))
    for j in order:
        gate = turns[j].gate or turns[j].manual
        if gate and gate.get('profile'):
            return gate['profile']
    return None


WORK_STATES = 1000000   # solver work of one replayed turn: the careful end of what the live 8 s cap allows (0.6 million states on a busy machine, about 2.3 million on the idle 16-core PC)
FULL_STATES = 4000000   # autospin.js DEFAULT_SEARCH_STATES: the budget of the real tool without a time cap (`--search-ms=0`)


def solver_options(options, states=WORK_STATES):
    """The recorded options plus a fixed WORK budget and no wall-clock cap (`--search-ms=0`). The live tool stops at 8 s of wall clock
    (`--search-ms`, default 8000), which is a different amount of work on every machine; the replay stops at a number of states, so a row
    is the same on every run of one machine (the beam is split into 15 shards on every machine since work order 134; before: cores - 1, and another core count gave other numbers). WORK_STATES stands for the live cap. A plan that needs more work is found by a second run with the full
    budget (states=None) and the row says `with-more-work` (review 65 round 2, H1)."""
    out = list(options)
    if not any(o.startswith('--search-ms=') for o in out):
        out.append('--search-ms=0')
    if states and not any(o.startswith('--search-states=') for o in out):
        out.append(f'--search-states={states}')
    return out


def run_pipeline(t, folder, ctx, profile, states=WORK_STATES):
    """Run today's tool for one turn against a fake phone. Returns (code, reason text, device, tmp dir, notes, plan text)."""
    import drag
    import fake_device
    import spin_one
    import turn as turn_mod

    def src(file_name):
        path = folder / file_name
        return path if path.is_file() else None

    ref = src(t.ref)
    gate_id = t.gate['id'] if t.gate else (t.manual['id'] if t.manual else None)
    gate = src(gate_id) if gate_id else None
    gate_note = ''
    if gate is None:
        # No guarded drag was recorded for this turn (it was refused or dry live). If today's tool gets as far as the touch, the
        # reference frame (same board, a moment earlier) stands in for the gate capture; the row says so.
        gate, gate_note = ref, 'gate frame = reference frame (no drag was recorded)'
    post = src(gate_id.replace('.raw', '.post.raw')) if gate_id else None
    after = src(f'{t.name}.png')
    if ref is None:
        raise fake_device.RecordingEnded(f'RECORDING ENDS: the reference frame {t.ref} was not saved')
    live = live_state(t)
    scene = fake_device.Scene(t.name, pre=[ref], gate=gate, post=post, after=after,
                              post_mode='ends' if (t.gate or t.manual or {}).get('exit') == 3 else 'stable')
    dev = fake_device.FakeDevice([scene], advance_on_drag=False, serial=ctx['serial'])
    tmp = Path(tempfile.mkdtemp(prefix=f'replay-{t.name}-', dir=ctx['work']))
    out, err = io.StringIO(), io.StringIO()
    schedule = (t.gate or t.manual or {}).get('schedule') if ctx.get('transport', 'usb') == 'usb' else None
    code, reason, ended = None, '', ''
    with dev.installed(), fake_device.environment(ctx['serial'], profile=profile, schedule=schedule), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            import touch_profile
            dev.transport = '%s profile=%s schedule=%s' % (ctx.get('transport', 'usb'), touch_profile.choose(ctx['serial']).name,
                                                              drag.schedule_mode(dev_adb(ctx)))
            if t.kind == 'spin':
                try:
                    # The solver's wall-clock cap (autospin.js --search-ms, default 8000) makes a result depend on the machine; the state
                    # budget does not. The replay runs without the time cap (review 65 H1).
                    import wave_change
                    wave_change.mark_read(tmp, 'replay')   # work order 118: the gate of the first arena wave asks the operator for a read; the live operator of the recording had made it
                    code = spin_one.run(tmp, t.name, solver_options(t.options, states))
                except (OSError, ValueError, turn_mod.Stop, subprocess.SubprocessError) as error:
                    code, reason = 1, str(error)
            else:
                plan_path = tmp / t.plan
                plan_path.write_text((folder / t.plan).read_text(encoding='utf-8-sig'), encoding='utf-8')
                ref_path = folder / t.ref
                try:
                    path = drag.route(plan_path.read_text(encoding='utf-8-sig'))
                    reference = drag.read_board(ref_path)
                    animated = tuple(tuple(map(int, c.split(','))) for c in t.animated.split()) if t.animated != 'none' else ()
                    code = drag.execute_plan(dev_adb(ctx), tmp, ref_path, plan_path, path, reference, animated)
                except (OSError, ValueError) as error:
                    code, reason = 1, str(error)
        except fake_device.RecordingEnded as error:
            if not any(d.events for d in dev.drags):
                raise
            # Every check before the touch passed and the fake phone took the touch; only the frames after the release are missing.
            code, reason, ended = 'accepted', '', str(error).replace('RECORDING ENDS: ', 'recording ends: ')
        finally:
            dev.show_after()
    text = (err.getvalue() + out.getvalue()).strip()
    log = tmp / 'actions.log'
    notes = []
    if log.is_file():
        for line in log.read_text(encoding='utf-8', errors='replace').splitlines():
            if 'accepted by rule' in line or 'enhanced rune at' in line:
                notes.append(line.split(' | ', 2)[-1])
            m = re.search(r'exit=\d+ \| (.*)$', line)
            if m and not reason:
                reason = m[1]
    if not reason:
        reason = text.splitlines()[-1] if text else ''
    plan_log = tmp / (f'{t.name}.log' if t.kind == 'spin' else t.plan)
    plan_text = plan_log.read_text(encoding='utf-8-sig', errors='replace') if plan_log.is_file() else ''
    extra = [gate_note] if gate_note and any(d.events for d in dev.drags) else []
    if ended:
        extra.append(ended)
    dev.extra = extra
    return code, reason, dev, tmp, notes, plan_text, text


def dev_adb(ctx):
    return ['adb', '-s', ctx['serial']]


def status_of(t, folder, ctx, dev, tmp, profile):
    """STATUS line of the follow-up frame, read the way spin.sh reads it (status.py --capture with --ref and --plan-log)."""
    import fake_device
    import status
    after = folder / f'{t.name}.png'
    if not after.is_file():
        return None
    out = io.StringIO()
    args = ['--capture', '--ref', str(folder / t.ref), '--plan-log', str(tmp / f'{t.name}.log')]
    with dev.installed(), fake_device.environment(ctx['serial'], profile=profile), contextlib.redirect_stdout(out):
        dev.show_after()
        try:
            status.main(args)
        except Exception as error:
            return f'STATUS error={type(error).__name__}: {error}'
    lines = [l for l in out.getvalue().splitlines() if l.startswith('STATUS')]
    return lines[-1] if lines else None


FIELD = re.compile(r'(\w+)=(\S+(?: \(\d+%\))?)')


def status_diff(old, new):
    """Fields where the recorded STATUS line says something and the line of today says another thing."""
    a, b = dict(FIELD.findall(old)), dict(FIELD.findall(new))
    out = []
    for key in sorted(a.keys() & b.keys()):
        if key in ('combos_seen', 'wave') or a[key] == b[key] or a[key] == '?':
            continue
        out.append(f'{key}: {a[key]} -> {b[key]}')
    return out


def live_refusal(t, old_text):
    """Why the live run refused this turn, as far as the recording tells: (class, text). The refusal text of spin_one went to stderr and
    is not in actions.log, so a spin turn whose solver finished (`DRY_RUN=1` in its log) was refused by the cell gate or the route
    check after it."""
    if t.kind == 'drag':
        gate = t.gate or {}
        return 'guard', (gate.get('message') or '')[:150]
    m = re.search(r'^\[TOS\] (.*(?:ABORT|INFEASIBLE|NOT_FOUND|MISS).*)$', old_text or '', re.M)
    if m:
        return 'solver', m[1][:150]
    if old_text and 'DRY_RUN=1' in old_text:
        return 'cell gate or route check', 'the plan was complete; the refusal text is not recorded'
    return 'unknown', ''


def full_failed_note(ladder):
    """Text for a row whose full-budget second run found no plan either (review 65 round 3, L2)."""
    return (f'the full run (default budget of {ladder["budget"]} states, no time cap) also found no plan: {ladder["states"]} states, '
            f'{ladder["ms"]} ms here')


def stand_in_note(dev, why):
    """The live cause of a refusal that is an animation (sticky glow, `Source frame changed`, an unanswered `Water^`) cannot be replayed
    on the stand-in frame (review 65 round 3, L4)."""
    if gate_stand_in(dev) and re.search(r'Source frame changed|animat|user answer', why or '', re.I):
        return ['the live cause (the animated sticky glow) cannot be replayed on the stand-in frame: accepted proves only that the answers match a still frame']
    return []


def gate_stand_in(dev):
    """True when the reference frame stood in for the gate frame of this replay (no drag was recorded)."""
    return any('gate frame = reference frame' in note for note in getattr(dev, 'extra', []))


def answer_store_refusal(text):
    """True when the live refusal text is about the saved user answers (review 65 round 2, L2)."""
    return bool(re.search(r'saved user answers|no user answer|user answer', text or '', re.I))


def replay_turn(t, folder, turns, index, ctx):
    started = time.time()
    row = Row(ctx['session'], t.name, t.kind, live_state(t))
    transport = ctx.get('transport', 'usb')
    profile = ctx.get('profile') or (None if transport == 'wifi' else ((t.gate or t.manual or {}).get('profile') or neighbour_profile(turns, index)))
    try:
        import fake_device
        code, reason, dev, tmp, notes, plan_text, text = run_pipeline(t, folder, ctx, profile)
        more_work = full_failed = None
        first_facts = plan_facts(plan_text) if plan_text else None
        first_work = search_work(first_facts) if first_facts else None
        if t.kind == 'spin' and code == 1 and first_work and first_work['stopped_by'] == 'states':
            # The work budget ended the search. The live tool would have stopped at its time cap too; with the full budget the plan may exist.
            again = run_pipeline(t, folder, ctx, profile, states=None)
            if again[0] in (0, 3, 'accepted'):
                more_work = first_work
                code, reason, dev, tmp, notes, plan_text, text = again
            else:
                full_failed = search_work(plan_facts(again[5]))
    except Exception as error:
        row.now, row.verdict, row.detail = '-', CANNOT, [f'{type(error).__name__}: {error}']
        return row
    except BaseException as error:   # RecordingEnded: the recording has no such frame
        if type(error).__name__ != 'RecordingEnded':
            raise
        row.now, row.verdict, row.detail = '-', CANNOT, [str(error).replace('RECORDING ENDS: ', 'recording ends: ')]
        return row
    now = {0: 'played', 3: 'uncertain', 1: 'refused', 'accepted': 'accepted'}.get(code, f'exit{code}')
    if t.dry and code == 0:
        now = 'dry-ok'
    elif t.dry and code == 1:
        now = 'dry-fail'
    row.now = now
    drags = [d for d in dev.drags if d.events]
    facts_now = plan_facts(plan_text) if plan_text else None
    old_log = folder / (t.plan or '')
    old_text = old_log.read_text(encoding='utf-8-sig', errors='replace') if t.plan and old_log.is_file() else None
    facts_old = plan_facts(old_text) if old_text else None
    live = row.live
    ok_live = live in ('played', 'dry-ok', 'uncertain')
    ok_now = now in ('played', 'dry-ok', 'uncertain', 'accepted')
    detail = row.detail
    detail.append(getattr(dev, 'transport', '?'))
    work_now = search_work(facts_now) if facts_now else None
    if work_now:
        detail.append(f'solver states={work_now["states"]} of {work_now["budget"]} ({work_now["ms"]} ms here, workers={facts_now["workers"]})'
                      + (' with the wide rungs' if facts_now['wide'] else ''))
    if facts_now:
        row.workers = facts_now['workers']
    if notes:
        letters = rule_letters(notes)
        row.rules = '+'.join(letters)
        detail.append(f'{len(notes)} inexact cell(s) accepted, rules {"+".join(letters) or "(enhanced rune note)"}')
    if t.kind == 'spin' and facts_now and facts_now['solve']:
        s, o = facts_now['solve'], (facts_old or {}).get('solve') or {}
        detail.append('plan first=%s combos=%s moves=%s' % (s.get('first'), s.get('combos'), s.get('moves'))
                      + (' (live %s/%s/%s)' % (o.get('first'), o.get('combos'), o.get('moves')) if o else ''))
        if facts_old and facts_old['path'] and facts_now['path']:
            detail.append('route ' + ('same' if facts_old['path'] == facts_now['path'] else 'differs'))
    broken = []
    if facts_now and code in (0, 3, 'accepted'):
        broken = constraints(t.options, facts_now, facts_old) if t.kind == 'spin' else self_check(facts_now)
    detail.extend(dev.extra)
    if drags:
        d = drags[-1]
        if facts_now and facts_now['path'] and d.cells() != facts_now['path']:
            broken.append(f'the touch stream visited {len(d.cells())} cells, the plan has {len(facts_now["path"])}: drag schedule does not follow the route')
        detail.append(f'touch {len(d.cells())} cells {d.seconds()} s')
        if facts_old and facts_old['path'] and facts_now and facts_now['path'] and facts_old['path'] != facts_now['path'] and (t.gate or t.manual):
            detail.append('the post frame served after this touch is from the LIVE route: the exit code is no evidence about the route of today')
    montage = folder / f'f_{t.name}_rel.png'
    if t.kind == 'spin' and montage.is_file() and facts_old and facts_old['path'] and (folder / t.ref).is_file():
        import drag
        score = release_score(montage, drag.raw_frame(fake_device.raw_bytes(folder / t.ref)), facts_old, facts_old['path'])
        if score:
            share = score[0] / max(1, score[1])
            detail.append(f'release (recorded plan, montage frame {score[2]}) {score[0]}/{score[1]} cells ' + ('match' if share >= 0.9 else 'DISAGREE (live miss?)')
                          + ('' if facts_now and facts_now['path'] == facts_old['path'] else ', route differs now'))
    if t.kind == 'spin' and facts_old and facts_old['path'] and now in ('refused', 'dry-fail'):
        detail.extend(route_limit_note(ctx, profile, len(facts_old['path']) - 1))
    if row.live != 'refused' and code == 1 and not t.dry:
        detail.append('refused: ' + reason[:150])
    elif code == 1 or now == 'dry-fail':
        detail.append('reason: ' + reason[:150])
    # verdict
    if facts_now and facts_now.get('stopped_by_time'):
        row.verdict = CANNOT
        detail.append(unstable_note(facts_now['cut_by_time']))
    elif broken:
        row.verdict = WORSE
        detail.append('CONSTRAINT BROKEN: ' + '; '.join(broken))
    elif ok_live and ok_now:
        row.verdict = BETTER if (live == 'uncertain' and now == 'played') else SAME
        if row.verdict == BETTER:
            detail.append('the live drag ended exit 3 (window expired), now the end of the move is read from the last frame')
    elif ok_live and not ok_now:
        row.verdict = WORSE
        detail.append(f'live it was {live}')
    elif not ok_live and ok_now:
        row.verdict = BETTER
        kind, why = live_refusal(t, old_text)
        if live == 'exception':
            detail.append("needed the commander's exception live (cells of the guard skipped)")
        else:
            detail.append(f'was refused live [{kind}: {why}]' + (' (the commander then sent it by hand)' if t.manual else ''))
        detail.extend(stand_in_note(dev, why))
        if 'b' in row.rules or 'c' in row.rules or answer_store_refusal(why):
            detail.append('saved user answers or the enhanced rule may be what changed, not the tool')
    elif live == 'exception':
        row.verdict = SAME
        detail.append("the live move was an exception (the commander's script skipped cells of the guard); the guard refuses it today as it did then")
    elif live == 'unknown':
        row.verdict = CANNOT
        detail.append('the live outcome is not recorded')
    else:
        row.verdict = SAME
    if t.status and code == 0:
        try:
            line = status_of(t, folder, ctx, dev, tmp, profile)
        except BaseException as error:
            if type(error).__name__ != 'RecordingEnded':
                raise
            line = None
            detail.append('STATUS not replayed: ' + str(error))
        if line:
            diff = status_diff(t.status, line)
            # The follow-up frame NAME.png was saved about 9 s before the live STATUS capture, so a field may differ by the moment
            # (animation, a dim banner): a note, never a verdict.
            detail.append('STATUS same' if not diff else 'STATUS note (frame NAME.png is ~9 s older than the live capture): ' + ', '.join(diff))
    if full_failed:
        detail.append(full_failed_note(full_failed))
    if more_work and row.verdict in (SAME, BETTER):
        row.verdict = LATER
        used = work_now['states'] if work_now else '?'
        cap = LIVE_CAP[bool(facts_now and facts_now['wide'])]
        detail.append(f'found only with more work than the live tool does in its {cap}: {more_work["states"]} states ran out the work budget of '
                      f'{more_work["budget"]}, the full run needed {used} states and {work_now["ms"] if work_now else "?"} ms here (not '
                      'counted as better). The live tool finds it if this cap allows that much work on its machine; add --search-ms=0 to the spin options to be sure')
    row.seconds = round(time.time() - started, 1)
    return row


def route_limit_note(ctx, profile, moves_live):
    """`by design` note when today's route limit for the profile in use is below the length of the live route."""
    import drag
    import fake_device
    import route_limit
    import touch_profile
    with fake_device.environment(ctx['serial'], profile=profile, schedule=None):
        chosen = touch_profile.choose(ctx['serial'])
        sleep_ms = route_limit.device_sleep_ms(['adb', '-s', ctx['serial']], chosen)   # the device schedule (Wi-Fi) counts the sleep overhead
        try:
            limit = route_limit.max_moves(None, chosen, sleep_ms)
        except ValueError:
            return []
        schedule = drag.schedule_mode(['adb', '-s', ctx['serial']])
    if moves_live > limit:
        return [f'by design: the live route had {moves_live} moves, today the route limit for {chosen.name} ({schedule} schedule) and a 5 s move time is {limit} '
                '(a margin of work order 59, not an observed fault: the live move worked)']
    return []


# ---- the table ---------------------------------------------------------------------------------------------------------------
def summary(rows):
    counts = {}
    for r in rows:
        key = 'stop?' if r.verdict == STOP else 'passes' if r.verdict == PASSES else 'more-work' if r.verdict == LATER else r.verdict
        counts[key] = counts.get(key, 0) + 1
    return counts


def better_breakdown(rows):
    """`better` rows by what happened today: played (a recorded drag followed), accepted (every check before the touch passed, a
    stand-in gate frame, no frame after), dry (a dry run found a plan), other."""
    out = {}
    for r in rows:
        if r.verdict == BETTER:
            key = {'played': 'played', 'uncertain': 'played', 'accepted': 'accepted (stand-in gate frame)', 'dry-ok': 'dry run'}.get(r.now, 'other')
            out[key] = out.get(key, 0) + 1
    return out


def table(all_rows):
    """Summary table of several sessions: {session: [Row]}."""
    every = [r for rows in all_rows.values() for r in rows]
    heads = ['same', 'better', 'WORSE', 'cannot-replay'] + (['stop?'] if any(r.verdict == STOP for r in every) else []) \
        + (['passes'] if any(r.verdict == PASSES for r in every) else []) \
        + (['more-work'] if any(r.verdict == LATER for r in every) else [])
    lines = [f'{"session":<20}{"turns":>6}' + ''.join(f'{h:>14}' for h in heads)]
    total = {h: 0 for h in heads}
    n = 0
    for session, rows in all_rows.items():
        c = summary(rows)
        lines.append(f'{session:<20}{len(rows):>6}' + ''.join(f'{c.get(h, 0):>14}' for h in heads))
        n += len(rows)
        for h in heads:
            total[h] += c.get(h, 0)
    lines.append(f'{"all":<20}{n:>6}' + ''.join(f'{total[h]:>14}' for h in heads))
    workers = sorted({r.workers for r in every if r.workers})
    if workers:
        lines.append('solver workers: ' + ', '.join(map(str, workers)) + ' (the split of the search: state counts, plans and the number of with-more-work rows change with it; 15 on every machine since work order 134)')
    by_exit3 = sum(1 for r in every if r.verdict == SAME and any('ended exit 3 too' in d for d in (r.detail if isinstance(r.detail, list) else [str(r.detail)])))
    if by_exit3:   # review 68 L6: these rows show no evidence about the code after the move
        lines.append(f'same only because the live move ended exit 3 too: {by_exit3} (an uncertain drag; no evidence about the code after the move)')
    breakdown = better_breakdown(every)
    if breakdown:
        lines.append('better: ' + ', '.join(f'{v} {k}' for k, v in breakdown.items()))
    stops = [f'{r.session} {r.name}' for r in every if any('defender_skill stop' in d for d in (r.detail if isinstance(r.detail, list) else [str(r.detail)]))]
    if stops:   # work order 72: the new stops of the defender reader, never counted as unexpected
        lines.append(f'defender_skill stops (turn.py reads the skill icon and stops before any touch): {len(stops)}: ' + ', '.join(stops))
    return '\n'.join(lines)


SERIALS = dict(usb='FAKE0001', wifi='192.0.2.3:5555')


def make_context(session, work, transport='usb'):
    """TRANSPORT usb: a USB serial, the recorded profile and schedule (fast-hold, host). wifi: a Wi-Fi serial, today's default profile for
    it (wifi-hold) and the device schedule (the sleep overhead counted in the route limit). The observer is raw in both: the PNG
    transfers of the Wi-Fi turns were not saved."""
    return dict(session=session, serial=SERIALS[transport], work=work, profile=None, transport=transport)


def run_spin(session, start=None, only=None, ctx=None, out=print, transport='usb'):
    folder = resolve(session)
    turns = parse_actions(folder)
    rows, begun = [], start is None
    with tempfile.TemporaryDirectory(prefix='replay-work-') as work:
        ctx = ctx or make_context(session, work, transport)
        ctx['work'] = ctx.get('work') or work
        ctx['session'] = session
        for index, t in enumerate(turns):
            if not begun:
                begun = t.name == start
            if not begun or (only and t.name not in only):
                continue
            row = replay_turn(t, folder, turns, index, ctx)
            rows.append(row)
            out(row.line())
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, epilog=helptext.text('replay'), formatter_class=argparse.RawDescriptionHelpFormatter,
                                allow_abbrev=False)
    p.add_argument('session', nargs='?', help='recorded session folder (under phone/screenshots, or a path), e.g. arena-1209')
    p.add_argument('--from', dest='start', metavar='NAME', help='start at this turn')
    p.add_argument('--only', metavar='NAME,NAME', help='replay only these turns (--tool spin only; turn mode takes --from)')
    p.add_argument('--tool', choices=['spin', 'turn'], default='spin', help='spin: every recorded turn alone; turn: whole battles with turn.py --plan')
    p.add_argument('--all', action='store_true', help='every session of the work order, one summary table')
    p.add_argument('--transport', choices=['usb', 'wifi'], default='usb', help='usb: recorded profile, host schedule (default). wifi: Wi-Fi serial, wifi-hold, device schedule')
    p.add_argument('--plan-solver', choices=['empty', 'live'], default='empty',
                   help='turn mode: the solver fields of the plan copy. empty (default, work order 72): empty, turn.py reads the defender icon and adds the flags itself. live: the options of the recorded spin (the old rig)')
    p.add_argument('--list', action='store_true', help='list the recorded turns and exit')
    p.add_argument('--json', type=Path, help='write the rows as JSON')
    a = p.parse_args(argv)
    if a.only and a.tool == 'turn':
        p.error('--only works with --tool spin; turn mode takes --from (it plays whole battles)')   # review 68 L7
    use_main_folder_data()
    sessions = SESSIONS if a.all else [a.session] if a.session else None
    if not sessions:
        p.error('Give SESSION or --all.')
    if a.list:
        for t in parse_actions(resolve(sessions[0])):
            print(t.name, t.kind, 'live=' + live_state(t), ' '.join(t.options))
        return 0
    everything = {}
    for session in sessions:
        print(f'== {session} ({a.tool})')
        if a.tool == 'turn':
            import turn_replay
            everything[session] = turn_replay.run_turn(session, start=a.start, transport=a.transport, live_options=a.plan_solver == 'live')
        else:
            everything[session] = run_spin(session, start=a.start, only=set(a.only.split(',')) if a.only else None, transport=a.transport)
        print(table({session: everything[session]}))
    if len(sessions) > 1:
        print(table(everything))
    if a.json:
        a.json.write_text(json.dumps({s: [r.__dict__ for r in rows] for s, rows in everything.items()}, indent=1, ensure_ascii=False), encoding='utf-8')
    return 1 if any(r.verdict == WORSE for rows in everything.values() for r in rows) else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
