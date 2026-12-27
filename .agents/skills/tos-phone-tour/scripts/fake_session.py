"""An interactive fake phone for one recorded battle (work order 69). See help/fake_session.txt (`fake_session.py --help`).

`start` turns a recorded session into scenes (planning frame, gate frame, post-release frame, next planning frame) and prepares a state
folder. The operator exports the lines that `start` prints; from then on every tool of the phone skill (snap.sh, step.sh, spin.sh,
turn.py, status.py, drag.py, ocr.py, a raw `adb exec-out screencap -p`) talks to `fake_adb.py` instead of a phone. `score` reads the
log of that phone afterwards. No device is ever reached.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))

import adb_seam
import fake_adb
import helptext
import plan_replay

TAP_LINE = re.compile(r'^(\S+) \| (\S+)-before\.png \| tap (\d+),(\d+) \| (.*)$')
ENTER_MARK = re.compile(r'\| (?:confirm-enter|tap to enter)\b|enter battle')
COLOURS = dict(water='w', fire='f', wood='g', light='l', dark='d', heart='h')
IMAGE = re.compile(r'\.(?:png|jpe?g)$', re.I)


class Stop(Exception):
    """A clear refusal of this tool (exit 1)."""


# ---- start ---------------------------------------------------------------------------------------------------------------------
def tap_scenes(folder, after_line, until_line):
    """Recorded taps (step.sh) with their before and after screens that lie between two lines of actions.log."""
    taps = []
    for number, raw in enumerate((folder / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines()):
        if not after_line < number < until_line:
            continue
        m = TAP_LINE.match(raw.strip())
        if not m:
            continue
        name = m[2]
        before, after = folder / f'{name}-before.png', folder / f'{name}-after.png'
        if before.is_file() and after.is_file():
            taps.append(dict(name=name, label=m[5].strip(), x=int(m[3]), y=int(m[4]), before=str(before), after=str(after), order=number))
    return taps


FULL_WINDOW_S = 15.0     # a full capture counts as "that moment" when its file time is this close to the planning frame
FULL_BOARD_DIFF = 12.0   # and when its board looks like the board of the planning frame (mean absolute difference of the 540x1170 reduction)


def full_capture_near(folder, pre, window=FULL_WINDOW_S):
    """The native 1080x2340 PNG of the session folder that was captured at the moment of the planning frame PRE (by file time, nearest first) and
    shows the same board, or None. The recording keeps a full capture around most turns (NAME.png after a spin, NAME-plan.png before a plan).
    The phone then answers `screencap -p` with it instead of an enlarged reference."""
    import cv2
    import numpy as np
    import drag
    import fake_adb
    pre = Path(pre)
    when = pre.stat().st_mtime
    near = sorted(((abs(p.stat().st_mtime - when), p) for p in Path(folder).glob('*.png') if p != pre), key=lambda t: t[0])
    ref = cv2.cvtColor(np.frombuffer(fake_adb.raw_of(Path(folder), pre), np.uint8).reshape(fake_adb.RAW_H, fake_adb.RAW_W, 3), cv2.COLOR_RGB2BGR)
    top, bottom = drag.BOARD_TOP // 2, drag.BOARD_BOTTOM // 2
    for delta, path in near:
        if delta > window:
            break
        if not fake_adb.is_native_png(path):
            continue
        image = cv2.imread(str(path))
        if image is None:
            continue
        small = cv2.resize(image, (fake_adb.RAW_W, fake_adb.RAW_H), interpolation=cv2.INTER_AREA)
        if float(cv2.absdiff(small[top:bottom], ref[top:bottom]).mean()) < FULL_BOARD_DIFF:
            return str(path)
    return None


def build_session(session, battle):
    """The scenes of one recorded battle, from the actions.log of the session (as replay_session.py reads it)."""
    import replay_session as rs
    import turn_replay as tr
    rs.use_main_folder_data()
    folder = rs.resolve(session)
    turns = rs.parse_actions(folder)
    battles = tr.split_battles(folder, turns)
    if not 1 <= battle <= len(battles):
        raise Stop(f'{session} has {len(battles)} recorded battle(s); --battle {battle} is out of range (1..{len(battles)}).')
    moves = tr.moves_of(folder, battles[battle - 1])
    if not moves:
        raise Stop(f'battle {battle} of {session} has no move with a saved gate frame and post frame: nothing to play.')
    try:
        waves = tr.wave_numbers(folder, moves)
    except Exception:   # a label only; the scenes do not depend on it
        waves = [0] * len(moves)
    scenes = []
    for (t, gate), wave in zip(moves, waves):
        gid = gate['id']
        plan = folder / t.plan if t.plan else None
        after = folder / f'{t.name}.png'
        scenes.append(dict(name=t.name, kind=t.kind, wave=wave, pre=str(folder / t.ref), gate=str(folder / gid),
                           post=str(folder / gid.replace('.raw', '.post.raw')), post_mode='ends' if gate.get('exit') == 3 else 'stable',
                           live_exit=gate.get('exit'), options=list(t.options) if t.kind == 'spin' else [],
                           plan_log=str(plan) if plan is not None and plan.is_file() else None,
                           followup=str(after) if after.is_file() else None, pre_full=full_capture_near(folder, folder / t.ref)))
    last = max(max(t.order, g.get('ended') or 0) for t, g in moves)
    marks = [n for n, raw in enumerate((folder / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines())
             if ENTER_MARK.search(raw) and n > last]
    taps = tap_scenes(folder, last, marks[0] if marks else 10 ** 9)
    tail = taps[0]['before'] if taps else (scenes[-1]['followup'] or scenes[-1]['post'])
    return dict(version=1, session=session, battle=battle, folder=str(folder), created=time.time(), scenes=scenes, taps=taps,
                tail_view=tail, note=fake_adb.NOTE,
                data_env={n: os.environ[n] for n in ('TOS_SHOTS', 'TOS_REVIEW', 'TOS_CELLS_DATA') if os.environ.get(n)})


def posix(path):
    return Path(path).resolve().as_posix()


def path_entry(path):
    """A PATH entry for bash: on Windows Git Bash wants /c/dir (a `C:/dir` entry would be cut at the colon)."""
    text = posix(path)
    if os.name == 'nt' and re.match(r'^[A-Za-z]:/', text):
        return '/' + text[0].lower() + text[2:]
    return text


def write_launchers(state):
    """bin/adb (bash) and bin/adb.cmd: a raw `adb` that the operator types finds the fake phone first (PATH of this shell only)."""
    bin_dir = state / 'bin'
    bin_dir.mkdir(parents=True, exist_ok=True)
    py, launcher = adb_seam.python(), posix(adb_seam.LAUNCHER)
    sh = bin_dir / 'adb'
    sh.write_bytes(f'#!/bin/sh\n# the fake phone (work order 69); never the real adb\nexec "{Path(py).as_posix()}" "{launcher}" "$@"\n'.encode())
    try:
        sh.chmod(0o755)
    except OSError:
        pass
    (bin_dir / 'adb.cmd').write_bytes(f'@echo off\r\n"{py}" "{launcher}" %*\r\n'.encode())


def env_lines(state):
    state = Path(state)
    lines = [f"export TOS_FAKE_SESSION='{read(state / 'session.json')['session']}'",
             f"export TOS_FAKE_STATE='{posix(state)}'",
             f"export TOS_FAKE_PYTHON='{Path(adb_seam.python()).as_posix()}'",
             f'export TOS_SERIAL={adb_seam.FAKE_SERIAL}',
             'export TOS_EVAL_SANDBOX=1',
             'export TOS_DRAG_OBSERVER=raw',
             f'export ANDROID_SERIAL={adb_seam.FAKE_SERIAL}',   # a real adb that is started by mistake finds no such device
             f"export NODE_OPTIONS='{adb_seam.node_options()}'\"${{NODE_OPTIONS:+ $NODE_OPTIONS}}\"",
             f"export PATH='{path_entry(state / 'bin')}':\"$PATH\""]
    for name, value in sorted(read(state / 'session.json').get('data_env', {}).items()):   # a builder worktree reads the main folder's data, read only
        lines.append(f"export {name}='{Path(value).as_posix()}'")
    return lines


def unset_lines(state):
    state = Path(state)
    return ['unset TOS_FAKE_SESSION TOS_FAKE_STATE TOS_FAKE_PYTHON TOS_FAKE_CMD TOS_DRAG_OBSERVER ANDROID_SERIAL TOS_EVAL_SANDBOX TOS_SERIAL NODE_OPTIONS',
            f"PATH=\"${{PATH//'{path_entry(state / 'bin')}':/}}\"   # NODE_OPTIONS and TOS_SERIAL: set them again if you had your own"]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def cmd_start(a):
    state = Path(a.state).resolve()
    if (state / 'session.json').exists() and not a.force:
        raise Stop(f'{state} already holds a fake session. Use a new folder, or --force to start it again (the log of the old one is lost).')
    data = build_session(a.session, a.battle)
    state.mkdir(parents=True, exist_ok=True)
    for name in ('adb.jsonl', 'touch.jsonl', 'lock'):
        try:
            (state / name).unlink()
        except OSError:
            pass
    fake_adb.write_json(state / 'session.json', data)
    fake_adb.write_json(state / 'state.json', dict(step=0, phase='pre', tap=0, post_n=0, post_t=0, noted=False, scene=data['scenes'][0]['name']))
    write_launchers(state)
    print(f'FAKE SESSION prepared: {data["session"]} battle {data["battle"]}: {len(data["scenes"])} recorded move(s), '
          f'{len(data["taps"])} recorded tap scene(s) after the battle.')
    for i, s in enumerate(data['scenes'], 1):
        print(f'  scene {i}: {s["name"]:<8} wave {s["wave"]}  recorded {s["kind"]} exit {s["live_exit"]}'
              + ('  (the recorded window never settled: the observation hangs like live, exit 3)' if s['post_mode'] == 'ends' else '')
              + ('  ' + ' '.join(s['options']) if s['options'] else ''))
    for t in data['taps']:
        print(f'  tap scene: {t["name"]} "{t["label"]}" at {t["x"]},{t["y"]}')
    print()
    print(fake_adb.NOTE)
    print()
    print('Export these lines in the shell that plays the battle (they switch the tools to the fake phone; no real device can be reached;')
    print('the review store and the labelled data are protected by TOS_EVAL_SANDBOX):')
    print('\n'.join(env_lines(state)))
    print()
    print('When the run is over, take the fake phone out of that shell (the PATH entry and the node preload name this worktree):')
    print('\n'.join(unset_lines(state)))
    print()
    print(f'Then play it as a live battle. Afterwards: fake_session.py score --state "{posix(state)}" [--transcript PANE.jsonl]')
    return 0


# ---- status and log --------------------------------------------------------------------------------------------------------------
def load_state(path):
    folder = Path(path or os.environ.get('TOS_FAKE_STATE', '')).expanduser()
    if not (folder / 'session.json').is_file():
        raise Stop('Name the state folder with --state DIR (or export TOS_FAKE_STATE); it must hold a session made by `fake_session.py start`.')
    return folder.resolve()


def read_locked(folder):
    with fake_adb.Lock(folder / 'lock'):
        return read(folder / 'session.json'), read(folder / 'state.json')


def jsonl(path):
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines() if l.strip()]


def cmd_status(a):
    folder = load_state(a.state)
    session, st = read_locked(folder)
    events, touches = jsonl(folder / 'adb.jsonl'), jsonl(folder / 'touch.jsonl')
    phone = fake_adb.Phone(folder, session, st)
    n = len(session['scenes'])
    where = ('the recording has ENDED (inputs are refused)' if phone.ended() else
             f'scene {st["step"] + 1} of {n}: {phone.scene_name()}, phase {st["phase"]}' if phone.in_scenes() else
             f'after the last move: {len(session["taps"]) - st["tap"]} recorded tap scene(s) left (next: "{session["taps"][st["tap"]]["label"]}" at '
             f'{session["taps"][st["tap"]]["x"]},{session["taps"][st["tap"]]["y"]})')
    print(f'{session["session"]} battle {session["battle"]}: {where}')
    real = [e for e in events if e['ev'] == 'adb' and e['kind'] not in ('note', 'mark')]
    print(f'adb calls {len(real)}, refused {sum(e["result"] == "refused" for e in real)}, '
          f'inputs with no effect {sum(e["result"] == "noeffect" for e in real)}, touch-downs {sum(t["kind"] == "d" for t in touches)}')
    return 0


def stamp(t):
    return datetime.fromtimestamp(t).strftime('%H:%M:%S.%f')[:-3]


def cmd_log(a):
    folder = load_state(a.state)
    rows = [(e['t'], 'adb', e) for e in jsonl(folder / 'adb.jsonl')] + [(t['t'], 'touch', t) for t in jsonl(folder / 'touch.jsonl') if t['kind'] != 'm']
    rows.sort(key=lambda r: r[0])
    for t, what, e in rows[-a.tail:] if a.tail else rows:
        if what == 'touch':
            print(f'{stamp(t)}  touch {e["kind"]:<5} {e.get("x", "")},{e.get("y", "")}  scene {e["scene"]}  ({e["src"]})')
        else:
            argv = ' '.join(str(x) for x in e['argv'])[:70]
            print(f'{stamp(t)}  [{e["cmd"] or "adb"}] {e["kind"]:<13} {e["result"]:<8} {e["scene"]}/{e["phase"]}  {argv}  {e["note"]}'.rstrip())
    return 0


# ---- score ---------------------------------------------------------------------------------------------------------------------------
def parse_time(text):
    try:
        return datetime.fromisoformat(str(text).replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def transcript_calls(path):
    """Tool calls of a pane transcript: a pi session (JSONL; assistant content blocks of type toolCall) or a Claude Code transcript
    (tool_use), else plain text. Returns [(time or None, 'read'|'bash', path or command)]."""
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    calls, structured = [], False
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        message = obj.get('message', obj)
        content = message.get('content') if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        when = parse_time(obj.get('timestamp'))
        for block in content:
            if not isinstance(block, dict) or block.get('type') not in ('toolCall', 'tool_use'):
                continue
            structured = True
            name = str(block.get('name', '')).lower()
            args = block.get('arguments') or block.get('input') or {}
            if name in ('read', 'view'):
                calls.append((when, 'read', str(args.get('path') or args.get('file_path') or '')))
            elif name in ('bash', 'shell'):
                calls.append((when, 'bash', str(args.get('command') or '')))
    if not structured:   # plain text: lines such as `read C:/x/y.png` or `Read(x.jpg)`
        for line in text.splitlines():
            m = re.search(r'(?i)\bread\b[^\n]*?([^\s"\'()]+\.(?:png|jpe?g))\b', line)
            if m:
                calls.append((None, 'read', m[1]))
    return calls


def route_cells(touches):
    import drag
    cells = []
    for t in touches:
        if t['kind'] not in ('d', 'm'):
            continue
        cell = ((t['x'] - drag.BOARD_LEFT) // drag.CELL, (t['y'] - drag.BOARD_TOP) // drag.CELL)
        if not cells or cells[-1] != cell:
            cells.append(cell)
    return cells


def letters(value):
    out = []
    for word in value.split(','):
        word = word.strip().lower()
        out.append(COLOURS.get(word, word))
    return out


def first_batch(rows, path, twos='', turns=0):
    """The board after the swaps of PATH, the cells of the first batch, and its combo count (replay_session.simulate_first_batch). TWOS: the colours that clear in twos in the first batch (work order 168). TURNS: so many
    moves turn the entered rune into the type of the start rune (work order 173)."""
    import replay_session as rs
    grid = [[rs.LETTER.get(c) for c in row] for row in rows]
    start = grid[path[0][1]][path[0][0]]
    for step, ((x, y), (u, v)) in enumerate(zip(path, path[1:]), 1):
        if step <= turns:
            grid[v][u] = start
        grid[y][x], grid[v][u] = grid[v][u], grid[y][x]
    sim = rs.simulate_first_batch(dict(rows=rows, path=path, twos=twos, turns=turns))
    return grid, sim


def needs_check(options, facts, cells):
    """What the recorded wave needed (the solver options of the recorded move) against the route that was sent. Returns (broken, unchecked).
    The first batch is counted on the board of the recorded plan log (the planning frame of this scene) after the swaps of the sent route."""
    broken, unchecked, evaluated, info = [], [], 0, []   # info: fewer first-batch combos than the live operator asked for (a floor), not a wave constraint
    flags = dict(o[2:].split('=', 1) for o in options if o.startswith('--') and '=' in o)
    if not flags and not any(o in ('--no-final',) for o in options):
        return broken, ['no recorded option: nothing to compare'], 0, info
    if not cells or len(cells) < 2:
        return broken, ['no route was sent'], 0, info
    rows = (facts or {}).get('rows')
    solve = (facts or {}).get('solve') or {}
    sim = grid = None
    if rows:
        try:
            grid, sim = first_batch(rows, cells, plan_replay.twos_in(1, plan_replay.letters(flags.get('2-match')), flags.get('2-match-when', 'all')), int(flags.get('convert', 'start:0').partition(':')[2]))
        except (KeyError, IndexError, TypeError):
            sim = None
    if sim is None:
        unchecked.append('the board of the recorded plan is unreadable or has special runes: the first batch is not counted')
    for flag in ('start', 'end'):
        if flag in flags:
            want = tuple(map(int, flags[flag].split(',')))
            have = cells[0] if flag == 'start' else cells[-1]
            evaluated += 1
            if want != have:
                broken.append(f'--{flag}={flags[flag]} but the route {"starts" if flag == "start" else "ends"} on {have[0]},{have[1]}')
    stops = set()
    if 'stop-cell' in flags:
        stops |= {tuple(map(int, c.split(','))) for c in flags['stop-cell'].split('+')}
    if 'stop-rows' in flags:
        stops |= {(x, int(r)) for r in flags['stop-rows'].split(',') for x in range(6)}
    bad = [c for c in cells[:-1] if c in stops]
    evaluated += bool(stops)
    if bad:
        broken.append('the route starts on or passes through cell(s) that may only end the move: ' + ' '.join(f'{x},{y}' for x, y in dict.fromkeys(bad)))
    if 'no-end-cell' in flags:   # work order 105: the route may not END on these cells
        no_end = {tuple(map(int, c.split(','))) for c in flags['no-end-cell'].split('+')}
        evaluated += 1
        if cells and cells[-1] in no_end:
            broken.append(f'--no-end-cell={flags["no-end-cell"]} but the route ends on {cells[-1][0]},{cells[-1][1]}')
    if sim is not None:
        combos, matched = sim
        colours = [grid[y][x] for x, y in matched]
        evaluated += sum(1 for flag in ('first-combos', 'first-runes', 'first-wave-no', 'first-wave-have', 'clear-all') if flag in flags)
        target = re.fullmatch(r'(\d+)(\+?)', flags.get('first-combos', ''))
        if target:
            want, atleast = int(target[1]), bool(target[2])
            if (combos < want) if atleast else (combos != want):
                (info if atleast else broken).append(f'--first-combos={flags["first-combos"]} but the first batch has {combos} combo(s)')
        elif flags.get('first-combos') == 'max' and solve.get('first') and combos < int(solve['first']):
            info.append(f'--first-combos=max: the first batch has {combos} combo(s), the recorded plan had {solve["first"]}')
        target = re.fullmatch(r'(\d+)(\+?)', flags.get('first-runes', ''))
        if target:
            want, atleast = int(target[1]), bool(target[2])
            if (len(matched) < want) if atleast else (len(matched) != want):
                (info if atleast else broken).append(f'--first-runes={flags["first-runes"]} but the first batch clears {len(matched)} rune(s)')
        if 'first-wave-no' in flags:
            hit = sorted(set(letters(flags['first-wave-no'])) & set(colours))
            if hit:
                broken.append(f'--first-wave-no={flags["first-wave-no"]} but the first batch clears {",".join(hit)}')
        if 'keep' in flags:   # work order 170: no batch of the sent route clears a kept type (under the green grid only the first batch clears)
            evaluated += 1
            two, when = plan_replay.letters(flags.get('2-match')), flags.get('2-match-when', 'all')
            batches = plan_replay.batches({(x, y): grid[y][x] for y in range(5) for x in range(6)}, two, when=when)[:1 if 'overlay' in flags else None]
            hit = sorted(set(letters(flags['keep'])) & set(''.join(batch.colours for batch in batches)))
            if hit:
                broken.append(f'--keep={flags["keep"]} but the move clears {",".join(hit)}')
        if 'first-wave-have' in flags:
            miss = sorted(set(letters(flags['first-wave-have'])) - set(colours))
            if miss:
                broken.append(f'--first-wave-have={flags["first-wave-have"]} but the first batch has no {",".join(miss)}')
        if 'clear-all' in flags:
            for colour in letters(flags['clear-all']):
                left = [(x, y) for y in range(5) for x in range(6) if grid[y][x] == colour and (x, y) not in matched]
                if left:
                    broken.append(f'--clear-all={flags["clear-all"]} but {len(left)} {colour} rune(s) stay after the first batch')
    for flag in ('first-attr-combos', 'first-wave-have-enhanced', 'enhanced-cell', 'shock-bases', 'max-path', 'beam'):
        if flag in flags:
            unchecked.append(f'--{flag} is not checked')
    return broken, unchecked, evaluated, info


def puzzle_path(plan_text):
    """The route of a recorded puzzle plan (`[TOS] PUZZLE_PLAN=... path=c,r c,r ...`), or None. A puzzle wave has no solver options: this route is
    its need (the mask and the colour of the recorded plan are in the same log)."""
    m = re.search(r'^\[TOS\] PUZZLE_PLAN=(\S+).*? path=([0-9, ]+)$', plan_text or '', re.M)
    if not m:
        return None
    return m[1], [tuple(map(int, c.split(','))) for c in m[2].split()]


def turn_rows(session, events, touches, calls):
    scenes = session['scenes']
    n = len(scenes)
    import replay_session as rs
    # the start of each turn: the first call that belongs to its step
    first = {}
    for e in events:
        first.setdefault(e['step'], e['t'])
    runs = []   # (time, name, step): a tool run, or a raw adb typed by the operator
    for e in events:
        if e['kind'] == 'note':
            runs.append((e['t'], e['note'].replace('tool run: ', ''), e['step']))
        elif e['kind'] != 'mark' and not e['cmd']:
            runs.append((e['t'], 'adb', e['step']))
    rows = []
    for i in range(n + 1):
        name = scenes[i]['name'] if i < n else 'after-battle'
        mine = [e for e in events if e['step'] == i and e['kind'] not in ('note', 'mark')]
        caps = [e for e in mine if e['kind'].startswith('capture') and e['result'] == 'ok']
        downs = [t for t in touches if t['step'] == i and t['kind'] == 'd']
        row = dict(turn=name, wave=scenes[i]['wave'] if i < n else None, captures=len(caps), png=sum(e['kind'] == 'capture-png' for e in caps),
                   commands=sum(1 for r in runs if r[2] == i), refused=sum(e['result'] == 'refused' for e in mine),
                   no_effect=sum(e['result'] == 'noeffect' for e in mine), drags=len(downs), seconds=None, images=None, flags=[], info=[], notes=[])
        if caps and downs:
            row['seconds'] = round(downs[0]['t'] - min(e['t'] for e in caps), 2)
        if calls is not None:
            start = first.get(i)
            end = min((v for k, v in first.items() if k > i), default=None)
            timed = [c for c in calls if c[0] is not None]
            if start is not None and timed:
                row['images'] = sum(1 for t, kind, what in timed if kind == 'read' and IMAGE.search(what) and t >= start and (end is None or t < end))
        if i < n and downs:
            path_touches = [t for t in touches if t['step'] == i and t['kind'] in ('d', 'm', 'u')]
            last_d = max(j for j, t in enumerate(path_touches) if t['kind'] == 'd')
            cells = route_cells(path_touches[last_d:])
            row['route_cells'] = len(cells)
            facts = plan_text = None
            if scenes[i].get('plan_log') and Path(scenes[i]['plan_log']).is_file():
                plan_text = Path(scenes[i]['plan_log']).read_text(encoding='utf-8-sig', errors='replace')
                facts = rs.plan_facts(plan_text)
            broken, unchecked, evaluated, info = needs_check(scenes[i]['options'], facts, cells)
            puzzle = puzzle_path(plan_text)
            if puzzle:   # review 69 M2: the recorded puzzle plan is the need of a puzzle wave; another route is flagged (it may still be right: check it by hand)
                evaluated += 1
                if cells != puzzle[1]:
                    broken.append(f'PUZZLE ROUTE DIFFERS from the recorded plan ({puzzle[0]}, {len(puzzle[1]) - 1} moves, from {puzzle[1][0][0]},{puzzle[1][0][1]}): '
                                  f'the sent route has {len(cells) - 1} moves, from {cells[0][0]},{cells[0][1]}; check the shape by hand')
                unchecked = [n for n in unchecked if not n.startswith('no recorded option')]
            row['flags'] = broken
            row['info'] = info
            row['notes'] = unchecked
            row['checked'] = evaluated > 0
        rows.append(row)
    return rows


def cmd_score(a):
    folder = load_state(a.state)
    session, st = read_locked(folder)
    events, touches = jsonl(folder / 'adb.jsonl'), jsonl(folder / 'touch.jsonl')
    calls = transcript_calls(a.transcript) if a.transcript else None
    rows = turn_rows(session, events, touches, calls)
    real = [e for e in events if e['kind'] not in ('note', 'mark')]
    timed = [r['seconds'] for r in rows if r['seconds'] is not None]
    total = dict(turns_played=sum(1 for r in rows if r['drags']), seconds_first_capture_to_drag=round(sum(timed), 2),
                 commands=sum(r['commands'] for r in rows), captures=sum(r['captures'] for r in rows), png_captures=sum(r['png'] for r in rows),
                 drags=sum(r['drags'] for r in rows), refusals=sum(r['refused'] for r in rows), inputs_with_no_effect=sum(r['no_effect'] for r in rows),
                 turns_against_constraints=sum(1 for r in rows if r['flags']),
                 turns_below_live_floor=sum(1 for r in rows if r['info']),
                 turns_not_checked=sum(1 for r in rows if r['drags'] and not r.get('checked') and not r['flags']),
                 images_read=None if calls is None else sum(1 for c in calls if c[1] == 'read' and IMAGE.search(c[2])),
                 bash_calls=None if calls is None else sum(1 for c in calls if c[1] == 'bash'),
                 wall_seconds=round(real[-1]['t'] - real[0]['t'], 1) if real else 0.0)
    if a.json:
        print(json.dumps(dict(session=session['session'], battle=session['battle'], turns=rows, total=total), ensure_ascii=False, indent=1))
        return 0
    print(f'{session["session"]} battle {session["battle"]}: {len(session["scenes"])} recorded move(s); position: step {st["step"]}, phase {st["phase"]}')
    print(f'{"turn":<14}{"wave":>5}{"secs":>8}{"cmds":>6}{"caps":>6}{"png":>5}{"refused":>9}{"drags":>7}{"images":>8}  flags')
    for r in rows:
        if not (r['captures'] or r['commands'] or r['drags'] or r['refused'] or r['no_effect']):
            continue
        print(f'{r["turn"]:<14}{r["wave"] if r["wave"] is not None else "-":>5}{"-" if r["seconds"] is None else r["seconds"]:>8}{r["commands"]:>6}'
              f'{r["captures"]:>6}{r["png"]:>5}{r["refused"]:>9}{r["drags"]:>7}{"-" if r["images"] is None else r["images"]:>8}  '
              + ('AGAINST A WAVE CONSTRAINT: ' + '; '.join(r['flags']) if r['flags'] else
               (('ok' if r.get('checked') else 'NOT CHECKED' + (': ' + '; '.join(r['notes']) if r['notes'] else '')) if r['drags'] else '')))
        for line in r['info']:
            print(f'{"":<14}  info (not a wave constraint): fewer first-batch combos than the live operator asked for: {line}')
        for note in r['notes']:
            print(f'{"":<14}  note: {note}')
    print('TOTAL ' + ', '.join(f'{k}={v}' for k, v in total.items() if v is not None))
    print('commands = tool runs that touched the phone (snap.sh, spin.sh, turn.py, a raw adb ...; a tool that another tool starts does not count again); '
          'captures = screen captures answered (the ones inside a drag too); seconds = first capture of the turn to the touch-down. '
          + ('images = read calls on .png/.jpg in the pane transcript, by time.' if calls is not None else 'No --transcript: images read are not counted.'))
    return 0


# ---- main --------------------------------------------------------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, epilog=helptext.text('fake_session'), formatter_class=argparse.RawDescriptionHelpFormatter,
                                allow_abbrev=False)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('start', help='prepare a fake phone for one recorded battle and print the env lines')
    s.add_argument('session', help='recorded session folder (arena-1209, arena-t1, or a path)')
    s.add_argument('--battle', type=int, required=True, metavar='N', help='the battle of the session (1 = the first)')
    s.add_argument('--state', required=True, metavar='DIR', help='the state folder (new)')
    s.add_argument('--force', action='store_true', help='start again in a folder that holds a fake session')
    for name, text in (('env', 'print the env lines again'), ('status', 'where the phone is in the recording'), ('log', 'the adb and touch log'),
                       ('score', 'per turn: seconds, commands, captures, images read, refusals, drags; plans against the needs of the wave')):
        q = sub.add_parser(name, help=text)
        q.add_argument('--state', metavar='DIR', help='the state folder (default: TOS_FAKE_STATE)')
        if name != 'env':
            q.add_argument('--commander', action='store_true', help='needed when TOS_FAKE_SESSION is set in this shell (the operator shell); the operator must not run it')
        if name == 'log':
            q.add_argument('--tail', type=int, default=0, metavar='N', help='only the last N lines')
        if name == 'score':
            q.add_argument('--transcript', metavar='FILE', help='the pane transcript (pi session JSONL): counts read calls on .png/.jpg')
            q.add_argument('--json', action='store_true', help='print the rows as JSON')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'start':
            return cmd_start(a)
        if a.cmd == 'env':
            print('\n'.join(env_lines(load_state(a.state))))
            return 0
        if adb_seam.active() and not a.commander:   # review 69: this is the answer sheet; the operator shell (fake mode on) is refused
            raise Stop(f'{a.cmd} shows the recording (the answer sheet) and is not for the operator. TOS_FAKE_SESSION is set in this shell: run it from the commander shell, or add --commander.')
        return dict(status=cmd_status, log=cmd_log, score=cmd_score)[a.cmd](a)
    except (Stop, ValueError, fake_adb.Refusal) as error:
        print(f'fake_session.py: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    helptext.utf8_streams()
    sys.exit(main())
